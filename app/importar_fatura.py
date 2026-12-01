"""Importação da fatura do cartão a partir de CSV ou XLSX (para quem não usa o Organizze).

Fluxo: ler o arquivo -> mapear colunas -> prévia -> confirmar. O mapeamento pode ser salvo por
banco (perfil). Compras já importadas não se repetem: a chave é data + descrição + valor +
parcela (+ quantas vezes a mesma compra aparece no arquivo).
"""
from __future__ import annotations

import calendar
import csv
import hashlib
import io
import json
import re
import sqlite3
from datetime import date, datetime, timedelta

from app.db import Transacao
from app.dinheiro import para_centavos
from app.texto import normalizar


class ErroArquivo(Exception):
    pass


# ---------------------------------------------------------------- leitura do arquivo
def _ler_csv(dados: bytes) -> list[list[str]]:
    for cod in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            texto = dados.decode(cod)
            break
        except UnicodeDecodeError:
            continue
    amostra = texto[:5000]
    try:
        dialeto = csv.Sniffer().sniff(amostra, delimiters=";,\t|")
        sep = dialeto.delimiter
    except csv.Error:
        sep = ";" if amostra.count(";") >= amostra.count(",") else ","
    return [[c.strip() for c in linha] for linha in csv.reader(io.StringIO(texto), delimiter=sep)]


def _ler_xlsx(dados: bytes, aba: str | None) -> tuple[list[list], list[str]]:
    import openpyxl
    try:
        wb = openpyxl.load_workbook(io.BytesIO(dados), data_only=True, read_only=True)
    except Exception as e:
        raise ErroArquivo(f"Não consegui abrir a planilha: {e}") from e
    abas = wb.sheetnames
    ws = wb[aba] if aba in abas else wb[abas[0]]
    linhas = [[("" if v is None else v) for v in row] for row in ws.iter_rows(values_only=True)]
    return linhas, abas


def ler_tabela(nome: str, dados: bytes, aba: str | None = None) -> dict:
    """{'abas', 'aba', 'cabecalho', 'linhas'} com a linha de cabeçalho detectada."""
    if not dados:
        raise ErroArquivo("Arquivo vazio.")
    ext = nome.lower().rsplit(".", 1)[-1] if "." in nome else ""
    abas: list[str] = []
    if ext in ("xlsx", "xlsm"):
        linhas, abas = _ler_xlsx(dados, aba)
    elif ext in ("csv", "txt"):
        linhas = _ler_csv(dados)
    else:
        raise ErroArquivo("Use um arquivo .csv ou .xlsx.")
    linhas = [l for l in linhas if any(str(c).strip() for c in l)]
    if not linhas:
        raise ErroArquivo("O arquivo não tem linhas.")
    # cabeçalho: a primeira linha (entre as 20 primeiras) com 2+ textos e sem cara de dado
    idx = 0
    for i, l in enumerate(linhas[:20]):
        textos = [c for c in l if isinstance(c, str) and c.strip() and not re.fullmatch(r"[\d\s.,/R$()+-]+", c.strip())]
        if len(textos) >= 2:
            idx = i
            break
    largura = max(len(l) for l in linhas)
    cab = [str(c).strip() or f"Coluna {j + 1}" for j, c in enumerate(linhas[idx] + [""] * (largura - len(linhas[idx])))]
    # nomes repetidos ganham sufixo
    vistos: dict[str, int] = {}
    for j, c in enumerate(cab):
        if c in vistos:
            vistos[c] += 1
            cab[j] = f"{c} ({vistos[c]})"
        else:
            vistos[c] = 1
    corpo = [l + [""] * (largura - len(l)) for l in linhas[idx + 1:]]
    return {"abas": abas, "aba": aba or (abas[0] if abas else None), "cabecalho": cab, "linhas": corpo}


def sugerir_mapa(cabecalho: list[str]) -> dict:
    def achar(*chaves):
        for c in cabecalho:
            n = normalizar(c)
            if any(k in n for k in chaves):
                return c
        return None
    return {"col_data": achar("data", "date"), "col_descricao": achar("descri", "lancamento", "estabelecimento", "historico", "title"),
            "col_valor": achar("valor", "amount", "r$", "quantia"), "col_parcela": achar("parcela", "installment"),
            "col_categoria": achar("categoria", "category"), "sinal": "positivo", "formato_data": "auto"}


# ---------------------------------------------------------------- interpretação das linhas
RE_PARCELA = re.compile(r"(?:parc(?:ela)?\.?\s*)?\b(\d{1,2})\s*(?:/|de)\s*(\d{1,2})\b", re.I)


def ler_parcela(texto: object) -> str | None:
    """'3/10', '03/10', 'Parcela 3 de 10' -> '3/10'. 1/1 e textos sem parcela -> None."""
    if texto in (None, ""):
        return None
    m = RE_PARCELA.search(str(texto))
    if not m:
        return None
    a, b = int(m.group(1)), int(m.group(2))
    if b <= 1 or a < 1 or a > b:
        return None
    return f"{a}/{b}"


def ler_data(v: object, formato: str, ano_ref: int, mes_ref: int) -> date:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, (int, float)) and 20000 < v < 80000:  # número de série do Excel
        return date(1899, 12, 30) + timedelta(days=int(v))
    t = str(v).strip()
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})(?:[ T].*)?", t)
    if m and formato in ("auto", "ymd"):
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    m = re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})(?:[/.-](\d{2,4}))?(?:\s.*)?", t)
    if m:
        a, b, c = int(m.group(1)), int(m.group(2)), m.group(3)
        dia, mes = (b, a) if formato == "mdy" else (a, b)
        if c is None:  # sem ano: a compra é do ano da fatura, ou do anterior se o mês for depois
            ano = ano_ref if mes <= mes_ref else ano_ref - 1
        else:
            ano = int(c) + (2000 if len(c) == 2 else 0)
        return date(ano, mes, dia)
    raise ValueError(f"data inválida: {t!r}")


def chave_compra(data: date, descricao: str, valor: int, parcela: str | None, ocorrencia: int) -> str:
    base = f"{data.isoformat()}|{normalizar(descricao)}|{valor}|{parcela or ''}|{ocorrencia}"
    return "imp:" + hashlib.sha1(base.encode("utf-8")).hexdigest()[:20]


def interpretar(tabela: dict, mapa: dict, ano: int, mes: int) -> list[dict]:
    cab = tabela["cabecalho"]

    def col(nome):
        if not nome:
            return None
        if nome not in cab:
            raise ErroArquivo(f"A coluna {nome!r} não existe neste arquivo.")
        return cab.index(nome)

    cd, cdesc, cv = col(mapa.get("col_data")), col(mapa.get("col_descricao")), col(mapa.get("col_valor"))
    if cd is None or cdesc is None or cv is None:
        raise ErroArquivo("Escolha as colunas de data, descrição e valor.")
    cp, cc = col(mapa.get("col_parcela")), col(mapa.get("col_categoria"))
    inverter = mapa.get("sinal") == "negativo"
    formato = mapa.get("formato_data") or "auto"

    saida, vistos = [], {}
    for i, l in enumerate(tabela["linhas"]):
        item = {"idx": i, "status": "nova", "erro": None}
        try:
            bruto_v = l[cv]
            if bruto_v in ("", None):
                raise ValueError("sem valor")
            valor = para_centavos(bruto_v)
            if inverter:
                valor = -valor
            data = ler_data(l[cd], formato, ano, mes)
            desc = str(l[cdesc]).strip()
            parcela = ler_parcela(l[cp]) if cp is not None else ler_parcela(desc)
            base = (data, normalizar(desc), valor, parcela)
            vistos[base] = vistos.get(base, 0) + 1
            item.update(data=data.isoformat(), descricao=desc, valor_cents=valor, parcela=parcela,
                        categoria=(str(l[cc]).strip() or None) if cc is not None else None,
                        chave=chave_compra(data, desc, valor, parcela, vistos[base]),
                        sugerir_excluir=valor < 0 and "pagamento" in normalizar(desc))
        except (ValueError, TypeError, IndexError) as e:
            item.update(status="ignorada", erro=str(e), bruto=[str(c) for c in l])
        saida.append(item)
    return saida


# ---------------------------------------------------------------- prévia e gravação
def _datas_fatura(cartao, ano: int, mes: int) -> tuple[str | None, str | None]:
    def no_mes(a, m, d):
        return date(a, m, min(d, calendar.monthrange(a, m)[1])).isoformat()
    venc = no_mes(ano, mes, cartao["dia_vencimento"]) if cartao["dia_vencimento"] else None
    fech = None
    if cartao["dia_fechamento"]:
        a, m = ano, mes
        if cartao["dia_vencimento"] and cartao["dia_vencimento"] <= cartao["dia_fechamento"]:
            a, m = (ano - 1, 12) if mes == 1 else (ano, mes - 1)
        fech = no_mes(a, m, cartao["dia_fechamento"])
    return venc, fech


def previa(con: sqlite3.Connection, cartao_id: int, ano: int, mes: int, linhas: list[dict],
           excluir: set[int]) -> dict:
    existentes = {r[0] for r in con.execute("SELECT origem_id FROM compras WHERE cartao_id = ?", (cartao_id,))}
    novas = 0
    total_novas = 0
    for l in linhas:
        if l["status"] == "ignorada":
            continue
        if l["idx"] in excluir:
            l["status"] = "excluida"
        elif l["chave"] in existentes:
            l["status"] = "duplicada"
        else:
            novas += 1
            total_novas += l["valor_cents"]
    atual = con.execute("SELECT total_cents FROM faturas WHERE cartao_id = ? AND ano = ? AND mes = ?",
                        (cartao_id, ano, mes)).fetchone()
    total_atual = atual[0] if atual else 0
    return {"linhas": linhas, "novas": novas, "total_novas": total_novas,
            "duplicadas": sum(1 for l in linhas if l["status"] == "duplicada"),
            "ignoradas": sum(1 for l in linhas if l["status"] == "ignorada"),
            "excluidas": sum(1 for l in linhas if l["status"] == "excluida"),
            "total_fatura_atual": total_atual, "total_fatura_depois": total_atual + total_novas}


def confirmar(con: sqlite3.Connection, cartao_id: int, ano: int, mes: int, linhas: list[dict],
              excluir: set[int]) -> dict:
    p = previa(con, cartao_id, ano, mes, linhas, excluir)
    cartao = con.execute("SELECT * FROM cartoes WHERE id = ?", (cartao_id,)).fetchone()
    venc, fech = _datas_fatura(cartao, ano, mes)
    with Transacao(con):
        con.execute("INSERT INTO faturas (cartao_id, ano, mes, vencimento, fechamento, total_cents, fonte) "
                    "VALUES (?, ?, ?, ?, ?, 0, 'importacao') ON CONFLICT (cartao_id, ano, mes) DO NOTHING",
                    (cartao_id, ano, mes, venc, fech))
        fid = con.execute("SELECT id FROM faturas WHERE cartao_id = ? AND ano = ? AND mes = ?",
                          (cartao_id, ano, mes)).fetchone()[0]
        for l in p["linhas"]:
            if l["status"] != "nova":
                continue
            con.execute("INSERT INTO compras (fatura_id, cartao_id, data, descricao, valor_cents, parcela, categoria, "
                        "origem_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (cartao_id, origem_id) DO NOTHING",
                        (fid, cartao_id, l["data"], l["descricao"], l["valor_cents"], l["parcela"], l["categoria"],
                         l["chave"]))
        total = con.execute("SELECT COALESCE(SUM(valor_cents), 0) FROM compras WHERE fatura_id = ?", (fid,)).fetchone()[0]
        con.execute("UPDATE faturas SET total_cents = ?, atualizado_em = datetime('now', 'localtime') WHERE id = ?",
                    (total, fid))
        from app.orcamento import aplicar_valores_de_fatura
        aplicar_valores_de_fatura(con)
    p["total_fatura_depois"] = total
    return p


# ---------------------------------------------------------------- perfis (mapeamento por banco)
def perfis(con) -> dict[str, dict]:
    return {r["chave"][len("perfil_fatura:"):]: json.loads(r["valor"]) for r in con.execute(
        "SELECT * FROM config WHERE chave LIKE 'perfil_fatura:%' ORDER BY chave")}


def salvar_perfil(con, nome: str, mapa: dict) -> None:
    campos = ("col_data", "col_descricao", "col_valor", "col_parcela", "col_categoria", "sinal", "formato_data", "aba")
    con.execute("INSERT INTO config (chave, valor) VALUES (?, ?) ON CONFLICT (chave) DO UPDATE SET valor = excluded.valor",
                (f"perfil_fatura:{nome.strip()}", json.dumps({k: mapa.get(k) for k in campos}, ensure_ascii=False)))
