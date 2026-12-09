"""Importação da fatura do cartão a partir de CSV ou XLSX (para quem não usa o Organizze).

Fluxo: ler o arquivo -> mapear colunas -> prévia -> confirmar. O mapeamento pode ser salvo por
banco (perfil). Compras já importadas não se repetem: a chave é data + descrição + valor +
parcela (+ quantas vezes a mesma compra aparece no arquivo).

Também há o lançamento à mão (para o banco que não gera arquivo): a compra parcelada vai para as
faturas dos meses seguintes. A origem "man:<série>:<n>" liga as parcelas de uma mesma compra.
"""
from __future__ import annotations

import calendar
import csv
import hashlib
import io
import json
import re
import sqlite3
import uuid
from collections import Counter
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


def _chave_digitada(data: str, descricao: str, valor: int, parcela: str | None) -> tuple:
    """Para reconhecer no arquivo uma compra digitada. Parcelada: a data não conta (cada banco usa uma)
    e o "2/3" que o banco escreve na descrição é ignorado."""
    if parcela:
        descricao = RE_PARCELA.sub(" ", descricao)
    texto = " ".join(re.sub(r"[\W_]+", " ", normalizar(descricao)).split())
    return None if parcela else data, texto, valor, parcela


def previa(con: sqlite3.Connection, cartao_id: int, ano: int, mes: int, linhas: list[dict],
           excluir: set[int]) -> dict:
    existentes = {r[0] for r in con.execute("SELECT origem_id FROM compras WHERE cartao_id = ?", (cartao_id,))}
    # compra já digitada nesta fatura: o arquivo não a repete (cada digitada cobre uma linha)
    digitadas = Counter(
        _chave_digitada(r["data"], r["descricao"], r["valor_cents"], r["parcela"]) for r in con.execute(
            "SELECT c.* FROM compras c JOIN faturas f ON f.id = c.fatura_id WHERE c.cartao_id = ? AND f.ano = ? "
            "AND f.mes = ? AND c.origem_id LIKE 'man:%'", (cartao_id, ano, mes)))
    novas = 0
    total_novas = 0
    for l in linhas:
        if l["status"] == "ignorada":
            continue
        if l["idx"] in excluir:
            l["status"] = "excluida"
        elif l["chave"] in existentes:
            l["status"] = "duplicada"
        elif digitadas[chave := _chave_digitada(l["data"], l["descricao"], l["valor_cents"], l["parcela"])] > 0:
            digitadas[chave] -= 1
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


def _garantir_fatura(con, cartao, ano: int, mes: int) -> sqlite3.Row:
    """A fatura do cartão no mês, criada vazia se ainda não existir."""
    venc, fech = _datas_fatura(cartao, ano, mes)
    con.execute("INSERT INTO faturas (cartao_id, ano, mes, vencimento, fechamento, total_cents, fonte) "
                "VALUES (?, ?, ?, ?, ?, 0, 'importacao') ON CONFLICT (cartao_id, ano, mes) DO NOTHING",
                (cartao["id"], ano, mes, venc, fech))
    return con.execute("SELECT * FROM faturas WHERE cartao_id = ? AND ano = ? AND mes = ?",
                       (cartao["id"], ano, mes)).fetchone()


def _assumir(con, fatura_id: int) -> None:
    """Fatura sincronizada antes de o cartão deixar o Organizze: ao ser alterada à mão, passa a ser digitada."""
    con.execute("UPDATE faturas SET fonte = 'importacao' WHERE id = ?", (fatura_id,))


def _recalcular(con, fatura_id: int) -> int:
    total = con.execute("SELECT COALESCE(SUM(valor_cents), 0) FROM compras WHERE fatura_id = ?",
                        (fatura_id,)).fetchone()[0]
    con.execute("UPDATE faturas SET total_cents = ?, atualizado_em = datetime('now', 'localtime') WHERE id = ?",
                (total, fatura_id))
    return total


def confirmar(con: sqlite3.Connection, cartao_id: int, ano: int, mes: int, linhas: list[dict],
              excluir: set[int]) -> dict:
    p = previa(con, cartao_id, ano, mes, linhas, excluir)
    cartao = con.execute("SELECT * FROM cartoes WHERE id = ?", (cartao_id,)).fetchone()
    with Transacao(con):
        fid = _garantir_fatura(con, cartao, ano, mes)["id"]
        for l in p["linhas"]:
            if l["status"] != "nova":
                continue
            con.execute("INSERT INTO compras (fatura_id, cartao_id, data, descricao, valor_cents, parcela, categoria, "
                        "origem_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (cartao_id, origem_id) DO NOTHING",
                        (fid, cartao_id, l["data"], l["descricao"], l["valor_cents"], l["parcela"], l["categoria"],
                         l["chave"]))
        total = _recalcular(con, fid)
    p["total_fatura_depois"] = total
    return p


# ---------------------------------------------------------------- lançamento à mão
RE_PARCELA_DIGITADA = re.compile(r"(\d{1,2})\s*/\s*(\d{1,2})")


def _campos(d: dict, ano: int, mes: int) -> dict:
    """Valida o que foi digitado: data, descrição, valor (texto em reais) e categoria."""
    try:
        data = ler_data(d.get("data") or "", "auto", ano, mes)
    except ValueError:
        raise ErroArquivo("data inválida. Ex.: 05/03")
    descricao = str(d.get("descricao") or "").strip()
    if not descricao:
        raise ErroArquivo("escreva a descrição.")
    try:
        valor = para_centavos(str(d.get("valor") or ""))
    except ValueError:
        valor = 0
    if not valor:
        raise ErroArquivo("valor inválido. Ex.: 150,00")
    return {"data": data.isoformat(), "descricao": descricao, "valor_cents": valor,
            "categoria": str(d.get("categoria") or "").strip() or None}


def _parcela_digitada(texto: object) -> tuple[int, int]:
    """(parcela desta fatura, total). Quantidade de parcelas: '10' -> (1, 10). Compra que já vinha
    sendo paga: '3/10' -> (3, 10). Vazio ou '1' -> (1, 1), à vista."""
    t = "" if texto is None else str(texto).strip()
    if not t:
        return 1, 1
    if re.fullmatch(r"0?[1-9]|[1-9]\d", t):
        return 1, int(t)
    m = RE_PARCELA_DIGITADA.fullmatch(t)
    if not m or not 1 <= int(m.group(1)) <= int(m.group(2)):
        raise ErroArquivo("parcelas: escreva em quantas vezes, ex.: 10")
    return int(m.group(1)), int(m.group(2))


def _mais_meses(ano: int, mes: int, n: int) -> tuple[int, int]:
    t = ano * 12 + mes - 1 + n
    return t // 12, t % 12 + 1


def lancar_manual(con, cartao, ano: int, mes: int, linhas: list[dict]) -> dict:
    """Grava as compras digitadas na fatura do mês. Parcelada: também as parcelas que faltam, uma em
    cada fatura seguinte. Tudo ou nada: valida todas as linhas antes de gravar."""
    if cartao["fonte"] != "importacao":
        raise ErroArquivo("Este cartão vem do Organizze. Para digitar, mude a fonte dele em Cartões.")
    if not linhas:
        raise ErroArquivo("Preencha pelo menos uma compra.")
    prontas = []
    for i, d in enumerate(linhas, 1):
        if not any(str(v or "").strip() for v in d.values()):
            continue  # linha em branco na tela: não grava, mas conta na numeração
        try:
            prontas.append((_campos(d, ano, mes), *_parcela_digitada(d.get("parcela"))))
        except ErroArquivo as e:
            raise ErroArquivo(f"Linha {i}: {e}") from e
    if not prontas:
        raise ErroArquivo("Preencha pelo menos uma compra.")

    ultimo = 0
    with Transacao(con):
        for c, atual, de in prontas:
            serie = f"man:{uuid.uuid4().hex}"
            ultimo = max(ultimo, de - atual)
            for n in range(atual, de + 1):
                f = _garantir_fatura(con, cartao, *_mais_meses(ano, mes, n - atual))
                _assumir(con, f["id"])
                con.execute("INSERT INTO compras (fatura_id, cartao_id, data, descricao, valor_cents, parcela, "
                            "categoria, origem_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                            (f["id"], cartao["id"], c["data"], c["descricao"], c["valor_cents"],
                             f"{n}/{de}" if de > 1 else None, c["categoria"], f"{serie}:{n}" if de > 1 else serie))
                _recalcular(con, f["id"])
    ate = _mais_meses(ano, mes, ultimo)
    return {"novas": len(prontas), "parcelas_ate": {"ano": ate[0], "mes": ate[1]} if ultimo else None}


def _compra_editavel(con, compra_id: int) -> sqlite3.Row:
    c = con.execute("SELECT c.*, f.ano, f.mes, k.fonte FROM compras c JOIN faturas f ON f.id = c.fatura_id "
                    "JOIN cartoes k ON k.id = c.cartao_id WHERE c.id = ?", (compra_id,)).fetchone()
    if c is None:
        raise ErroArquivo("Compra não encontrada.")
    if c["fonte"] != "importacao":
        raise ErroArquivo("Compras do Organizze são alteradas no Organizze.")
    return c


def parcelas_seguintes(con, compra) -> list[sqlite3.Row]:
    """As próximas parcelas da mesma compra digitada (vazio se à vista ou vinda de arquivo)."""
    partes = compra["origem_id"].split(":")
    if partes[0] != "man" or len(partes) != 3:
        return []
    return [r for r in con.execute("SELECT * FROM compras WHERE cartao_id = ? AND origem_id LIKE ?",
                                   (compra["cartao_id"], f"man:{partes[1]}:%"))
            if int(r["origem_id"].split(":")[2]) > int(partes[2])]


def editar_compra(con, compra_id: int, dados: dict, seguintes: bool = False) -> None:
    """O número da parcela não muda. seguintes=True leva a mudança às próximas parcelas."""
    with Transacao(con):
        compra = _compra_editavel(con, compra_id)
        c = _campos(dados, compra["ano"], compra["mes"])
        for alvo in [compra, *(parcelas_seguintes(con, compra) if seguintes else [])]:
            con.execute("UPDATE compras SET data = ?, descricao = ?, valor_cents = ?, categoria = ? WHERE id = ?",
                        (c["data"], c["descricao"], c["valor_cents"], c["categoria"], alvo["id"]))
            _assumir(con, alvo["fatura_id"])
            _recalcular(con, alvo["fatura_id"])


def excluir_compra(con, compra_id: int, seguintes: bool = False) -> None:
    """A fatura que fica sem nenhuma compra é apagada (o mês volta a ficar sem dados)."""
    with Transacao(con):
        compra = _compra_editavel(con, compra_id)
        for alvo in [compra, *(parcelas_seguintes(con, compra) if seguintes else [])]:
            con.execute("DELETE FROM compras WHERE id = ?", (alvo["id"],))
            _assumir(con, alvo["fatura_id"])
            if con.execute("SELECT 1 FROM compras WHERE fatura_id = ?", (alvo["fatura_id"],)).fetchone():
                _recalcular(con, alvo["fatura_id"])
            else:
                con.execute("DELETE FROM faturas WHERE id = ?", (alvo["fatura_id"],))


# ---------------------------------------------------------------- perfis (mapeamento por banco)
def perfis(con) -> dict[str, dict]:
    return {r["chave"][len("perfil_fatura:"):]: json.loads(r["valor"]) for r in con.execute(
        "SELECT * FROM config WHERE chave LIKE 'perfil_fatura:%' ORDER BY chave")}


def salvar_perfil(con, nome: str, mapa: dict) -> None:
    campos = ("col_data", "col_descricao", "col_valor", "col_parcela", "col_categoria", "sinal", "formato_data", "aba")
    con.execute("INSERT INTO config (chave, valor) VALUES (?, ?) ON CONFLICT (chave) DO UPDATE SET valor = excluded.valor",
                (f"perfil_fatura:{nome.strip()}", json.dumps({k: mapa.get(k) for k in campos}, ensure_ascii=False)))
