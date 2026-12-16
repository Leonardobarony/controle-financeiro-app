"""Importação da fatura do cartão a partir de CSV ou XLSX e fatura digitada à mão.

Fluxo: ler o arquivo -> mapear colunas -> prévia -> confirmar. O mapeamento pode ser salvo por
banco (perfil). Compras já importadas não se repetem: a chave é data + descrição + valor +
parcela (+ quantas vezes a mesma compra aparece no arquivo).

Também há o lançamento à mão (para o banco que não gera arquivo): a compra parcelada vai para as
faturas dos meses seguintes. A origem "man:<série>:<n>" liga as parcelas de uma mesma compra.

Despesa fixa (tabela despesas_fixas): vira uma compra por mês, com parcela 'fixa', até
MESES_A_FRENTE do mês atual. completar_fixas cria os meses que forem faltando.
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

from app import categorias as cats
from app.db import Transacao
from app.dinheiro import para_centavos
from app.texto import normalizar


class ErroArquivo(Exception):
    pass


class DiaMes(datetime):
    """Célula de data cujo formato não mostra o ano: foi digitado algo como 05/06."""


def valor_celula(c) -> object:
    v = c.value
    if v is None:
        return None
    if isinstance(v, datetime) and "y" not in re.sub(r'"[^"]*"|\[[^\]]*\]', "", c.number_format).lower():
        return DiaMes(v.year, v.month, v.day)
    return v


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
    linhas = [[("" if (v := valor_celula(c)) is None else v) for c in row] for row in ws.iter_rows()]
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


RE_PARCELA_COLUNA = re.compile(r"(?:parc(?:ela)?\.?\s*)?(\d{1,2})\s*(?:/|de)\s*(\d{1,2})", re.I)
SEM_PARCELA = ("", "-", "unica", "a vista", "avista")


def ler_coluna_parcelas(v: object) -> tuple[int, int]:
    """(parcela desta fatura, total) do que está na coluna Parcelas. Vazio ou 1: à vista.
    '4' ou '4x': em 4 vezes, a primeira agora. '2/6' ou '2 de 6': da 2ª até a 6ª."""
    erro = ErroArquivo(f'Parcelas "{v}" inválida. Escreva um número inteiro (10) ou a parcela atual e o total (2/10).')
    if v is None:
        return 1, 1
    if isinstance(v, DiaMes):
        a, b = v.day, v.month
    elif isinstance(v, (datetime, date)):
        raise ErroArquivo(f'Parcelas virou data no Excel ({v:%m/%Y}). Formate a coluna como Texto e digite de novo.')
    elif isinstance(v, (int, float)) and not isinstance(v, bool):
        if v != int(v):
            raise erro
        a, b = 1, int(v)
    else:
        t = normalizar(str(v))
        if t in SEM_PARCELA:
            return 1, 1
        if m := re.fullmatch(r"(\d{1,2})\s*x?", t):
            a, b = 1, int(m.group(1))
        elif m := RE_PARCELA_COLUNA.fullmatch(t):
            a, b = int(m.group(1)), int(m.group(2))
        else:
            raise erro
    if not 1 <= a <= b <= 99:
        raise erro
    return a, b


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
            parcela, aviso = None, None
            if cp is None:
                parcela = ler_parcela(desc)
            else:
                try:
                    atual, de = ler_coluna_parcelas(l[cp])
                    parcela = f"{atual}/{de}" if de > 1 else None
                except ErroArquivo:
                    aviso = f'Parcela "{l[cp]}" não entendida: entra como à vista.'
            base = (data, normalizar(desc), valor, parcela)
            vistos[base] = vistos.get(base, 0) + 1
            item.update(data=data.isoformat(), descricao=desc, valor_cents=valor, parcela=parcela, aviso=aviso,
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


def _texto(descricao: str) -> str:
    """Descrição para comparar: sem acento, maiúsculas nem pontuação."""
    return " ".join(re.sub(r"[\W_]+", " ", normalizar(descricao)).split())


def _chave_digitada(data: str, descricao: str, valor: int, parcela: str | None) -> tuple:
    """Para reconhecer no arquivo uma compra digitada. Parcelada: a data não conta (cada banco usa uma)
    e o "2/3" que o banco escreve na descrição é ignorado."""
    if parcela:
        descricao = RE_PARCELA.sub(" ", descricao)
    return None if parcela else data, _texto(descricao), valor, parcela


# ---------------------------------------------------------------- parcela já lançada ou parecida
# A série de uma parcelada é descrição + valor + total de parcelas + mês da 1ª parcela. A data da compra
# fica de fora porque o banco pode mudá-la. O que foge um pouco disso é "parecida": não entra sozinha.
TOLERANCIA_CENTS = 5


def parcelas_lancadas(con, cartao_id: int) -> list[dict]:
    return [dict(r) for r in con.execute(
        "SELECT f.ano, f.mes, c.data, c.descricao, c.valor_cents, c.parcela FROM compras c "
        "JOIN faturas f ON f.id = c.fatura_id WHERE c.cartao_id = ? AND c.parcela IS NOT NULL AND c.parcela != 'fixa'",
        (cartao_id,))]


def _nome(descricao: str) -> str:
    return _texto(RE_PARCELA.sub(" ", descricao))


def fatura_deduzida(lancadas: list[dict], linhas: list[dict], minima: tuple[int, int]) -> tuple[int, int]:
    """A fatura do arquivo pelas parcelas a partir da 2ª que já estão lançadas: o mês mais votado, com a
    descrição igual valendo antes de só o valor. Nunca antes de `minima` (a da compra mais recente), para
    uma série antiga de mesmo valor não puxar o arquivo para o passado."""
    por_nome, por_valor = Counter(), Counter()
    for l in linhas:
        if l["atual"] < 2:
            continue
        iguais = [r for r in lancadas if r["parcela"] == f"{l['atual']}/{l['de']}"
                  and abs(r["valor_cents"] - l["valor_cents"]) <= TOLERANCIA_CENTS and (r["ano"], r["mes"]) >= minima]
        por_valor.update({(r["ano"], r["mes"]) for r in iguais})
        por_nome.update({(r["ano"], r["mes"]) for r in iguais if _nome(r["descricao"]) == _nome(l["descricao"])})
    votos = por_nome or por_valor
    return max(votos, key=lambda m: (votos[m], m)) if votos else minima


def marcar_parecidas(lancadas: list[dict], reconhecidas: list[dict], novas: list[dict]) -> None:
    """Muda para "parecida" (com l["parece"]) as parceladas novas que parecem já lançadas. As linhas
    levam ano, mes, data, descricao, valor_cents e parcela. Cada lançamento explica uma linha só, e os
    reconhecimentos exatos são reservados antes."""
    livres = list(lancadas)

    def tirar(condicao) -> dict | None:
        achado = next((r for r in livres if condicao(r)), None)
        if achado:
            livres.remove(achado)
        return achado

    for l in reconhecidas:
        def igual(r, l=l):
            return (r["parcela"], r["valor_cents"], _nome(r["descricao"])) == \
                (l["parcela"], l["valor_cents"], _nome(l["descricao"]))
        tirar(lambda r: igual(r) and (r["ano"], r["mes"]) == (l["ano"], l["mes"])) or tirar(igual)

    for l in novas:
        def parece(r, l=l):
            if r["parcela"] != l["parcela"]:
                return False
            # 1ª parcela com outra data é uma compra nova, mesmo que igual a uma anterior
            if l["parcela"].startswith("1/") and r["data"] != l["data"]:
                return False
            mesmo_nome = _nome(r["descricao"]) == _nome(l["descricao"])
            diferenca = abs(r["valor_cents"] - l["valor_cents"])
            if (r["ano"], r["mes"]) != (l["ano"], l["mes"]):
                return mesmo_nome and not diferenca
            return not diferenca or (mesmo_nome and diferenca <= TOLERANCIA_CENTS)
        if achado := tirar(parece):
            l["status"] = "parecida"
            l["parece"] = {k: achado[k] for k in ("ano", "mes", "descricao", "parcela", "valor_cents")}


def _classificar(con: sqlite3.Connection, cartao_id: int, ano: int, mes: int, linhas: list[dict],
                 excluir: set[int], incluir: set[int] = frozenset()) -> dict:
    existentes = {r[0] for r in con.execute("SELECT origem_id FROM compras WHERE cartao_id = ?", (cartao_id,))}
    # compra já digitada nesta fatura: o arquivo não a repete (cada digitada cobre uma linha)
    digitadas = Counter(
        _chave_digitada(r["data"], r["descricao"], r["valor_cents"], r["parcela"]) for r in con.execute(
            "SELECT c.* FROM compras c JOIN faturas f ON f.id = c.fatura_id WHERE c.cartao_id = ? AND f.ano = ? "
            "AND f.mes = ? AND c.origem_id LIKE 'man:%'", (cartao_id, ano, mes)))
    # a cobrança de uma despesa fixa também: basta o mesmo texto e valor (a data muda de banco para banco)
    fixas = Counter(
        (_texto(r["descricao"]), r["valor_cents"]) for r in con.execute(
            "SELECT c.* FROM compras c JOIN faturas f ON f.id = c.fatura_id WHERE c.cartao_id = ? AND f.ano = ? "
            "AND f.mes = ? AND c.parcela = 'fixa'", (cartao_id, ano, mes)))
    for l in linhas:
        if l["status"] == "ignorada":
            continue
        if l["idx"] in excluir:
            l["status"] = "excluida"
        elif l["chave"] in existentes or (
                l["parcela"] and f"{_serie(l['chave'])}:{l['parcela'].split('/')[0]}" in existentes):
            l["status"] = "duplicada"
        elif digitadas[chave := _chave_digitada(l["data"], l["descricao"], l["valor_cents"], l["parcela"])] > 0:
            digitadas[chave] -= 1
            l["status"] = "duplicada"
        elif fixas[cobranca := (_texto(l["descricao"]), l["valor_cents"])] > 0:
            fixas[cobranca] -= 1
            l["status"] = "duplicada"
    parceladas = [{**l, "ano": ano, "mes": mes, "linha": l} for l in linhas
                  if l["status"] != "ignorada" and l["parcela"] not in (None, "fixa")]
    candidatas = [p for p in parceladas if p["status"] == "nova" and p["idx"] not in incluir]
    marcar_parecidas(parcelas_lancadas(con, cartao_id),
                     [p for p in parceladas if p["status"] == "duplicada"], candidatas)
    for p in candidatas:
        if p["status"] == "parecida":
            p["linha"].update(status="parecida", parece=p["parece"])
    novas = sum(1 for l in linhas if l["status"] == "nova")
    total_novas = sum(l["valor_cents"] for l in linhas if l["status"] == "nova")
    atual = con.execute("SELECT total_cents FROM faturas WHERE cartao_id = ? AND ano = ? AND mes = ?",
                        (cartao_id, ano, mes)).fetchone()
    total_atual = atual[0] if atual else 0
    return {"linhas": linhas, "novas": novas, "total_novas": total_novas,
            "duplicadas": sum(1 for l in linhas if l["status"] == "duplicada"),
            "ignoradas": sum(1 for l in linhas if l["status"] == "ignorada"),
            "excluidas": sum(1 for l in linhas if l["status"] == "excluida"),
            "parecidas": sum(1 for l in linhas if l["status"] == "parecida"),
            "total_fatura_atual": total_atual, "total_fatura_depois": total_atual + total_novas}


def _serie(chave: str) -> str:
    """Série das parcelas de uma linha do arquivo. Vem da chave dela ("imp:<hex>"), para o mesmo arquivo
    ser reconhecido mesmo se for enviado de novo em outro mês."""
    return "man:" + chave.split(":", 1)[1]


def seguintes(na_fatura: Counter, reservadas: Counter, chave, ano: int, mes: int, atual: int, de: int):
    """(ano, mês, nº) das parcelas depois desta que ainda não estão nas faturas. na_fatura conta o que já
    existe; reservadas, o que já pertence a uma linha anterior do mesmo arquivo."""
    for n in range(atual + 1, de + 1):
        a, m = _mais_meses(ano, mes, n - atual)
        k = chave(a, m, f"{n}/{de}")
        if na_fatura[k] <= reservadas[k]:
            na_fatura[k] += 1
            yield a, m, n
        reservadas[k] += 1


def por_mes(con, cartao_id: int, lancamentos: list[tuple]) -> list[dict]:
    """O que entra em cada fatura, para a prévia. lancamentos = (ano, mes, descricao, parcela, valor)."""
    antes = {(r["ano"], r["mes"]): r["total_cents"]
             for r in con.execute("SELECT * FROM faturas WHERE cartao_id = ?", (cartao_id,))}
    meses: dict = {}
    for ano, mes, descricao, parcela, valor in lancamentos:
        meses.setdefault((ano, mes), []).append({"descricao": descricao, "parcela": parcela, "valor_cents": valor})
    return [{"ano": a, "mes": m, "antes": antes.get((a, m), 0),
             "depois": antes.get((a, m), 0) + sum(i["valor_cents"] for i in itens), "itens": itens}
            for (a, m), itens in sorted(meses.items())]


# ---------------------------------------------------------------- categoria pela descrição
def historico_categorias(con) -> dict[str, str]:
    """{descrição comparável: categoria}, de todos os cartões. Vale a da compra com a data mais recente."""
    historico = {_nome(r["descricao"]): r["categoria"] for r in con.execute(
        "SELECT descricao, categoria FROM compras WHERE categoria IS NOT NULL ORDER BY data, id")}
    historico.pop("", None)  # descrição só com pontuação não identifica nada
    return historico


def sugerir(con, descricao: str) -> str | None:
    return historico_categorias(con).get(_nome(descricao))


def aplicar_categorias(con, linhas: list[dict], escolhas: dict[int, str] | None, planilha: bool) -> None:
    """Define l["categoria"] e l["sugerida"]. Quem vence: o que foi escolhido na tela, depois o histórico,
    depois o arquivo do banco. No modelo de Excel (`planilha`), o que está escrito vence o histórico.
    A categoria escolhida numa linha vale para as de mesma descrição que não foram mexidas; "" deixa
    só aquela linha sem categoria."""
    escolhas = escolhas or {}
    oficiais = {}
    for idx, texto in escolhas.items():
        oficiais[idx] = cats.resolver(con, texto)
        if texto and oficiais[idx] is None:
            raise ErroArquivo(mensagem_categoria(con, texto))
    validas = [l for l in linhas if l.get("status") != "ignorada"]
    # "sem categoria" vale só para a linha em que foi escolhida
    por_nome = {_nome(l["descricao"]): oficiais[l["idx"]] for l in validas if oficiais.get(l["idx"])}
    por_nome.pop("", None)
    historico = historico_categorias(con)
    for l in validas:
        nome, arquivo = _nome(l["descricao"]), cats.resolver(con, l.get("categoria"))
        l["sugerida"] = False
        if l["idx"] in oficiais:
            l["categoria"] = oficiais[l["idx"]]
        elif planilha and arquivo:
            l["categoria"] = arquivo
        elif nome in por_nome:
            l["categoria"] = por_nome[nome]
        elif nome in historico:
            l["categoria"], l["sugerida"] = historico[nome], True
        else:
            l["categoria"] = arquivo


def _planejar_banco(con, cartao_id: int, ano: int, mes: int, linhas: list[dict], excluir: set[int],
                    projetar: bool, incluir: set[int] = frozenset(),
                    categorias: dict[int, str] | None = None) -> tuple[dict, list]:
    """(prévia, parcelas dos próximos meses como (ano, mes, linha, nº, total))."""
    aplicar_categorias(con, linhas, categorias, planilha=False)
    p = _classificar(con, cartao_id, ano, mes, linhas, excluir, incluir)
    cartao = con.execute("SELECT * FROM cartoes WHERE id = ?", (cartao_id,)).fetchone()
    futuras = []
    if projetar:
        def chave(a, m, l, parcela):
            return a, m, _chave_digitada(l["data"], l["descricao"], l["valor_cents"], parcela)

        na_fatura = Counter(
            (r["ano"], r["mes"], _chave_digitada(r["data"], r["descricao"], r["valor_cents"], r["parcela"]))
            for r in con.execute("SELECT c.*, f.ano, f.mes FROM compras c JOIN faturas f ON f.id = c.fatura_id "
                                 "WHERE c.cartao_id = ?", (cartao_id,)))
        reservadas: Counter = Counter()
        for l in p["linhas"]:
            if l["status"] in ("nova", "duplicada") and l["parcela"] not in (None, "fixa"):
                # "já importada" que está em outra fatura: as parcelas dela partem de lá, não daqui
                if l["status"] == "duplicada" and not na_fatura[chave(ano, mes, l, l["parcela"])]:
                    continue
                atual, de = map(int, l["parcela"].split("/"))
                futuras += [(a, m, l, n, de) for a, m, n in seguintes(
                    na_fatura, reservadas, lambda a, m, parc: chave(a, m, l, parc), ano, mes, atual, de)]
    entra = [(ano, mes, l["descricao"], l["parcela"], l["valor_cents"]) for l in p["linhas"] if l["status"] == "nova"]
    entra += [(a, m, l["descricao"], f"{n}/{de}", l["valor_cents"]) for a, m, l, n, de in futuras]
    p["parcelas_futuras"] = len(futuras)
    p["meses"] = por_mes(con, cartao_id, entra)
    return p, futuras


def previa(con: sqlite3.Connection, cartao_id: int, ano: int, mes: int, linhas: list[dict],
           excluir: set[int], projetar: bool = True, incluir: set[int] = frozenset(),
           categorias: dict[int, str] | None = None) -> dict:
    return _planejar_banco(con, cartao_id, ano, mes, linhas, excluir, projetar, incluir, categorias)[0]


def _garantir_fatura(con, cartao, ano: int, mes: int) -> sqlite3.Row:
    """A fatura do cartão no mês, criada vazia se ainda não existir."""
    venc, fech = _datas_fatura(cartao, ano, mes)
    con.execute("INSERT INTO faturas (cartao_id, ano, mes, vencimento, fechamento, total_cents, fonte) "
                "VALUES (?, ?, ?, ?, ?, 0, 'importacao') ON CONFLICT (cartao_id, ano, mes) DO NOTHING",
                (cartao["id"], ano, mes, venc, fech))
    return con.execute("SELECT * FROM faturas WHERE cartao_id = ? AND ano = ? AND mes = ?",
                       (cartao["id"], ano, mes)).fetchone()


def _assumir(con, fatura_id: int) -> None:
    """Fatura que veio de uma sincronização antiga: ao ser alterada à mão, passa a ser digitada."""
    con.execute("UPDATE faturas SET fonte = 'importacao' WHERE id = ?", (fatura_id,))


def _recalcular(con, fatura_id: int) -> int:
    total = con.execute("SELECT COALESCE(SUM(valor_cents), 0) FROM compras WHERE fatura_id = ?",
                        (fatura_id,)).fetchone()[0]
    con.execute("UPDATE faturas SET total_cents = ?, atualizado_em = datetime('now', 'localtime') WHERE id = ?",
                (total, fatura_id))
    return total


def _gravar_compra(con, cartao, ano: int, mes: int, l: dict, parcela: str | None, origem: str) -> None:
    f = _garantir_fatura(con, cartao, ano, mes)
    _assumir(con, f["id"])
    con.execute("INSERT INTO compras (fatura_id, cartao_id, data, descricao, valor_cents, parcela, categoria, "
                "origem_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (cartao_id, origem_id) DO NOTHING",
                (f["id"], cartao["id"], l["data"], l["descricao"], l["valor_cents"], parcela, l["categoria"], origem))
    _recalcular(con, f["id"])


def confirmar(con: sqlite3.Connection, cartao_id: int, ano: int, mes: int, linhas: list[dict],
              excluir: set[int], projetar: bool = True, incluir: set[int] = frozenset(),
              categorias: dict[int, str] | None = None) -> dict:
    cartao = con.execute("SELECT * FROM cartoes WHERE id = ?", (cartao_id,)).fetchone()
    with Transacao(con):
        p, futuras = _planejar_banco(con, cartao_id, ano, mes, linhas, excluir, projetar, incluir, categorias)
        fid = _garantir_fatura(con, cartao, ano, mes)["id"]
        # a parcelada que se projeta usa a origem "man:<série>:<n>", que liga as parcelas
        series = {l["idx"]: _serie(l["chave"]) for _, _, l, _, _ in futuras}
        for l in p["linhas"]:
            if l["status"] != "nova":
                continue
            serie = series.get(l["idx"])
            origem = f"{serie}:{l['parcela'].split('/')[0]}" if serie else l["chave"]
            _gravar_compra(con, cartao, ano, mes, l, l["parcela"], origem)
        for a, m, l, n, de in futuras:
            _gravar_compra(con, cartao, a, m, l, f"{n}/{de}", f"{series[l['idx']]}:{n}")
        p["total_fatura_depois"] = _recalcular(con, fid)
    return p


# ---------------------------------------------------------------- lançamento à mão
RE_PARCELA_DIGITADA = re.compile(r"(\d{1,2})\s*/\s*(\d{1,2})")


def mensagem_categoria(con, texto: str) -> str:
    """Frase de erro para uma categoria que não está cadastrada no app."""
    existentes = cats.nomes(con)
    uso = f"Use uma destas: {', '.join(existentes)}." if existentes else "Cadastre-a em Configurações > Categorias."
    return f'Categoria "{texto}" não existe no app. {uso}'


def _campos(con, d: dict, ano: int, mes: int) -> dict:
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
    categoria = str(d.get("categoria") or "").strip() or None
    if categoria is not None:
        oficial = cats.resolver(con, categoria)
        if oficial is None:
            raise ErroArquivo(mensagem_categoria(con, categoria))
        categoria = oficial
    return {"data": data.isoformat(), "descricao": descricao, "valor_cents": valor, "categoria": categoria}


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


# ---------------------------------------------------------------- despesa fixa
MESES_A_FRENTE = 12


def _chave_mes(ano: int, mes: int) -> str:
    return f"{ano:04d}-{mes:02d}"


def _dia_e_deslocamento(data: str, ano: int, mes: int) -> tuple[int, int]:
    d = date.fromisoformat(data)
    return d.day, (d.year * 12 + d.month) - (ano * 12 + mes)


def _data_fixa(ano: int, mes: int, dia: int, deslocamento: int) -> str:
    """A data da compra no mês: dia 31 em mês curto vira o último dia."""
    a, m = _mais_meses(ano, mes, deslocamento)
    return date(a, m, min(dia, calendar.monthrange(a, m)[1])).isoformat()


def meses_da_fixa(inicio: tuple[int, int], hoje: date | None = None) -> list[tuple[int, int]]:
    """Da fatura informada até MESES_A_FRENTE do mês atual (no mínimo a informada)."""
    hoje = hoje or date.today()
    fim = max(inicio, _mais_meses(hoje.year, hoje.month, MESES_A_FRENTE))
    n = (fim[0] - inicio[0]) * 12 + fim[1] - inicio[1]
    return [_mais_meses(*inicio, i) for i in range(n + 1)]


def veio_do_banco(con, cartao_id: int, ano: int, mes: int, descricao: str, valor: int, ordem: int = 0) -> bool:
    """A cobrança da fixa já está na fatura por um arquivo do banco? ordem = quantas fixas iguais
    vêm antes desta (cada cobrança do arquivo cobre uma só)."""
    achadas = sum(1 for r in con.execute(
        "SELECT c.descricao FROM compras c JOIN faturas f ON f.id = c.fatura_id WHERE c.cartao_id = ? AND f.ano = ? "
        "AND f.mes = ? AND c.valor_cents = ? AND c.origem_id NOT LIKE 'man:%'", (cartao_id, ano, mes, valor))
        if _texto(r["descricao"]) == _texto(descricao))
    return achadas > ordem


def fixas_iguais(con, cartao_id: int, descricao: str, valor: int, antes_de: int | None = None) -> int:
    return sum(1 for r in con.execute(
        "SELECT id, descricao FROM despesas_fixas WHERE cartao_id = ? AND valor_cents = ?", (cartao_id, valor))
        if _texto(r["descricao"]) == _texto(descricao) and (antes_de is None or r["id"] < antes_de))


def _chave_fixa(ano: int, mes: int, descricao: str, valor: int) -> str:
    return f"{_chave_mes(ano, mes)}|{_texto(descricao)}|{valor}"


def fixa_existente(con, cartao_id: int, ano: int, mes: int, descricao: str, valor: int, usadas: set) -> int | None:
    """Despesa fixa já cadastrada que corresponde a uma linha do arquivo: a que nasceu assim (mesmo
    que depois tenha mudado de preço ou sido encerrada) ou a que já tem essa cobrança na fatura."""
    for r in con.execute("SELECT id FROM despesas_fixas WHERE cartao_id = ? AND chave = ? ORDER BY id",
                         (cartao_id, _chave_fixa(ano, mes, descricao, valor))):
        if r["id"] not in usadas:
            return r["id"]
    na_fatura = con.execute(
        "SELECT c.descricao, x.id FROM compras c JOIN faturas f ON f.id = c.fatura_id "
        "JOIN despesas_fixas x ON x.cartao_id = c.cartao_id AND c.origem_id LIKE 'man:' || x.serie || ':%' "
        "WHERE c.cartao_id = ? AND f.ano = ? AND f.mes = ? AND c.valor_cents = ? ORDER BY x.id",
        (cartao_id, ano, mes, valor))
    return next((r["id"] for r in na_fatura
                 if r["id"] not in usadas and _texto(r["descricao"]) == _texto(descricao)), None)


def _lancar_mes(con, cartao, fixa, ano: int, mes: int) -> None:
    ordem = fixas_iguais(con, cartao["id"], fixa["descricao"], fixa["valor_cents"], fixa["id"])
    if veio_do_banco(con, cartao["id"], ano, mes, fixa["descricao"], fixa["valor_cents"], ordem):
        return
    inicio = int(fixa["inicio"][:4]), int(fixa["inicio"][5:7])
    n = (ano - inicio[0]) * 12 + mes - inicio[1] + 1
    f = _garantir_fatura(con, cartao, ano, mes)
    _assumir(con, f["id"])
    con.execute("INSERT INTO compras (fatura_id, cartao_id, data, descricao, valor_cents, parcela, categoria, "
                "origem_id) VALUES (?, ?, ?, ?, ?, 'fixa', ?, ?)",
                (f["id"], cartao["id"], _data_fixa(ano, mes, fixa["dia"], fixa["deslocamento"]), fixa["descricao"],
                 fixa["valor_cents"], fixa["categoria"], f"man:{fixa['serie']}:{n}"))
    _recalcular(con, f["id"])


def criar_fixa(con, cartao, ano: int, mes: int, c: dict, hoje: date | None = None) -> tuple[int, int]:
    """Cadastra a despesa e cria os meses. Devolve o último mês. Chame dentro de uma Transacao."""
    meses = meses_da_fixa((ano, mes), hoje)
    dia, deslocamento = _dia_e_deslocamento(c["data"], ano, mes)
    fid = con.execute(
        "INSERT INTO despesas_fixas (cartao_id, serie, chave, descricao, valor_cents, categoria, dia, deslocamento, "
        "inicio, ultimo) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (cartao["id"], uuid.uuid4().hex, _chave_fixa(ano, mes, c["descricao"], c["valor_cents"]), c["descricao"],
         c["valor_cents"], c["categoria"], dia, deslocamento, _chave_mes(ano, mes), _chave_mes(*meses[-1]))).lastrowid
    fixa = con.execute("SELECT * FROM despesas_fixas WHERE id = ?", (fid,)).fetchone()
    for a, m in meses:
        _lancar_mes(con, cartao, fixa, a, m)
    return meses[-1]


def completar_fixas(con, hoje: date | None = None) -> None:
    """Cria os meses que faltam para cada fixa ativa chegar a MESES_A_FRENTE. Só vai além do último
    mês já criado: o que foi excluído não volta."""
    hoje = hoje or date.today()
    alvo = _chave_mes(*_mais_meses(hoje.year, hoje.month, MESES_A_FRENTE))
    atrasadas = ("SELECT x.* FROM despesas_fixas x JOIN cartoes k ON k.id = x.cartao_id "
                 "WHERE x.encerrada = 0 AND x.ultimo < ? ORDER BY x.id")
    if con.execute(atrasadas, (alvo,)).fetchone() is None:  # o caso comum: não abre transação
        return
    with Transacao(con):
        for fixa in con.execute(atrasadas, (alvo,)).fetchall():
            cartao = con.execute("SELECT * FROM cartoes WHERE id = ?", (fixa["cartao_id"],)).fetchone()
            ano, mes = _mais_meses(int(fixa["ultimo"][:4]), int(fixa["ultimo"][5:7]), 1)
            while _chave_mes(ano, mes) <= alvo:
                _lancar_mes(con, cartao, fixa, ano, mes)
                ano, mes = _mais_meses(ano, mes, 1)
            con.execute("UPDATE despesas_fixas SET ultimo = ? WHERE id = ?", (alvo, fixa["id"]))


# ---------------------------------------------------------------- gravação do que foi digitado
def lancar_manual(con, cartao, ano: int, mes: int, linhas: list[dict], hoje: date | None = None) -> dict:
    """Grava as compras digitadas na fatura do mês. Parcelada: também as parcelas que faltam, uma em
    cada fatura seguinte. "fixa" em parcelas cria uma despesa fixa. Tudo ou nada: valida todas as
    linhas antes de gravar."""
    if not linhas:
        raise ErroArquivo("Preencha pelo menos uma compra.")
    prontas = []
    for i, d in enumerate(linhas, 1):
        if not any(str(v or "").strip() for v in d.values()):
            continue  # linha em branco na tela: não grava, mas conta na numeração
        try:
            fixa = str(d.get("parcela") or "").strip().lower() == "fixa"
            prontas.append((_campos(con, d, ano, mes), *((None, None) if fixa else _parcela_digitada(d.get("parcela")))))
        except ErroArquivo as e:
            raise ErroArquivo(f"Linha {i}: {e}") from e
    if not prontas:
        raise ErroArquivo("Preencha pelo menos uma compra.")

    ultimo = 0
    fixas_ate = None
    with Transacao(con):
        for c, atual, de in prontas:
            if de is None:
                fixas_ate = criar_fixa(con, cartao, ano, mes, c, hoje)
                continue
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
    return {"novas": len(prontas), "parcelas_ate": {"ano": ate[0], "mes": ate[1]} if ultimo else None,
            "fixas_ate": {"ano": fixas_ate[0], "mes": fixas_ate[1]} if fixas_ate else None}


def _compra_editavel(con, compra_id: int) -> sqlite3.Row:
    c = con.execute("SELECT c.*, f.ano, f.mes FROM compras c JOIN faturas f ON f.id = c.fatura_id "
                    "WHERE c.id = ?", (compra_id,)).fetchone()
    if c is None:
        raise ErroArquivo("Compra não encontrada.")
    return c


def parcelas_seguintes(con, compra) -> list[sqlite3.Row]:
    """As próximas parcelas (ou meses da despesa fixa) da mesma compra digitada; vazio se à vista ou
    vinda de arquivo."""
    partes = compra["origem_id"].split(":")
    if partes[0] != "man" or len(partes) != 3:
        return []
    return [r for r in con.execute("SELECT * FROM compras WHERE cartao_id = ? AND origem_id LIKE ?",
                                   (compra["cartao_id"], f"man:{partes[1]}:%"))
            if int(r["origem_id"].split(":")[2]) > int(partes[2])]


def editar_compra(con, compra_id: int, dados: dict, seguintes: bool = False) -> None:
    """O número da parcela não muda. seguintes=True leva a mudança às próximas parcelas e, na despesa
    fixa, também aos meses que ainda serão criados."""
    with Transacao(con):
        compra = _compra_editavel(con, compra_id)
        c = _campos(con, dados, compra["ano"], compra["mes"])
        fixa = compra["parcela"] == "fixa"
        dia, deslocamento = _dia_e_deslocamento(c["data"], compra["ano"], compra["mes"])
        if fixa and seguintes:
            con.execute("UPDATE despesas_fixas SET descricao = ?, valor_cents = ?, categoria = ?, dia = ?, "
                        "deslocamento = ? WHERE cartao_id = ? AND serie = ?",
                        (c["descricao"], c["valor_cents"], c["categoria"], dia, deslocamento, compra["cartao_id"],
                         compra["origem_id"].split(":")[1]))
        for alvo in [compra, *(parcelas_seguintes(con, compra) if seguintes else [])]:
            data = c["data"]
            if fixa and alvo["id"] != compra["id"]:  # cada mês da fixa tem a sua data
                f = con.execute("SELECT ano, mes FROM faturas WHERE id = ?", (alvo["fatura_id"],)).fetchone()
                data = _data_fixa(f["ano"], f["mes"], dia, deslocamento)
            con.execute("UPDATE compras SET data = ?, descricao = ?, valor_cents = ?, categoria = ? WHERE id = ?",
                        (data, c["descricao"], c["valor_cents"], c["categoria"], alvo["id"]))
            _assumir(con, alvo["fatura_id"])
            _recalcular(con, alvo["fatura_id"])


def excluir_compra(con, compra_id: int, seguintes: bool = False) -> None:
    """A fatura que fica sem nenhuma compra é apagada (o mês volta a ficar sem dados). Na despesa
    fixa, excluir "esta e as próximas" encerra; excluir só um mês não o recria."""
    with Transacao(con):
        compra = _compra_editavel(con, compra_id)
        if compra["parcela"] == "fixa" and seguintes:
            con.execute("UPDATE despesas_fixas SET encerrada = 1 WHERE cartao_id = ? AND serie = ?",
                        (compra["cartao_id"], compra["origem_id"].split(":")[1]))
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
