"""Modelo de Excel da fatura: um arquivo por cartão, para lançar vários meses numa carga só.

Cada coluna tem um formato só, e um erro que seja bloqueia a carga inteira. Parcelada vai também
para as faturas seguintes, como na digitação; "fixa" cria uma despesa fixa. Importar de novo não
duplica: o que já está na fatura é reconhecido.
"""
from __future__ import annotations

import io
import re
import uuid
from collections import Counter
from datetime import date, datetime
from pathlib import Path

from app import categorias as cats
from app import importar_fatura as imp
from app.db import Transacao
from app.dinheiro import para_centavos
from app.faturas import mes_da_fatura
from app.texto import normalizar

ABA = "Compras"
COLUNAS = ["Fatura", "Data", "Descrição", "Parcelas", "Categoria", "Valor"]
LARGURAS = (12, 12, 40, 10, 20, 14)
FORMATO_DATA = "dd/mm/yyyy"
FORMATO_VALOR = "#,##0.00"
NADA_IMPORTADO = "Nada foi importado. Corrija o arquivo e envie de novo."
MODELO_ANTIGO = "Este arquivo é do modelo antigo. Baixe o modelo novo e copie as compras para ele."


def gerar_modelo(nome_cartao: str, destino: Path, categorias: list[str] | tuple = ()) -> Path:
    """Modelo do cartão. A coluna Categoria aceita só as categorias do app (lista suspensa no Excel)."""
    import openpyxl
    from openpyxl.styles import Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation

    wb = openpyxl.Workbook()
    wb.properties.subject = nome_cartao  # para avisar se o arquivo for enviado em outro cartão
    ws = wb.active
    ws.title = ABA
    ws.append(COLUNAS)
    for c in ws[1]:
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="E6EFE9")
    for letra, largura in zip("ABCDEF", LARGURAS):
        ws.column_dimensions[letra].width = largura
    # Fatura e Parcelas como texto, senão o Excel transforma o que é digitado em data
    for letra, formato in {"A": "@", "B": FORMATO_DATA, "D": "@", "F": FORMATO_VALOR}.items():
        ws.column_dimensions[letra].number_format = formato  # a coluna toda: vale depois da linha 500
        for linha in range(2, 501):
            ws[f"{letra}{linha}"].number_format = formato
    ws.freeze_panes = "A2"
    if categorias:
        lista = wb.create_sheet("Categorias")
        for nome in categorias:
            lista.append([nome])
        lista.sheet_state = "hidden"
        lista.column_dimensions["A"].width = 30
        validacao = DataValidation(type="list", formula1=f"=Categorias!$A$1:$A${len(categorias)}", allow_blank=True)
        validacao.errorTitle = "Categoria"
        validacao.error = "Escolha uma categoria da lista. Para criar outra, use Configurações > Categorias no app."
        ws.add_data_validation(validacao)
        validacao.add("E2:E1000")

    ajuda = wb.create_sheet("Como preencher")
    for letra, largura in zip("ABCDEF", LARGURAS):
        ajuda.column_dimensions[letra].width = largura
    for texto in (
        f"Fatura do cartão: {nome_cartao}",
        "Preencha a aba Compras, uma compra por linha. Pode misturar vários meses.",
        "Se uma linha estiver errada, nada é importado: o app diz o que corrigir.",
        "",
        "Fatura: opcional. O app calcula pela data e pelo fechamento do cartão. Se preencher, é o mês em que",
        "    a fatura VENCE: 12_2026, 01_2027. Na prévia dá para escolher usar esta coluna.",
        "Data: dia da compra, como data do Excel: 20/11/2026.",
        "Descrição: obrigatória.",
        "Parcelas: vazio ou 1 é à vista.",
        "    Parcelada: a quantidade (10 cria de 1/10 a 10/10, uma em cada fatura).",
        "    Compra que já vinha sendo paga: a parcela atual e o total (2/10).",
        "    fixa: repete todo mês, até você encerrar no app.",
        "Categoria: opcional. Só vale uma categoria já cadastrada no app (lista suspensa nesta coluna):",
        *(f"    {nome}" for nome in categorias),
        "Valor: só o número, o de CADA parcela. Estorno leva sinal de menos.",
        "",
        "Depois, no app: Lançar fatura > Importar arquivo.",
        "",
        "Exemplos (só para consulta, esta aba não é importada):",
    ):
        ajuda.append([texto])
    ajuda["A1"].font = Font(bold=True)
    ajuda.append(COLUNAS)
    for c in ajuda[ajuda.max_row]:
        c.font = Font(bold=True)
    for exemplo in (("12_2026", datetime(2026, 11, 20), "Mercado", 1, categorias[0] if categorias else "", 150),
                    ("12_2026", datetime(2026, 11, 22), "Loja", 10, "", 40),
                    ("12_2026", datetime(2026, 11, 10), "Streaming", "fixa", categorias[-1] if categorias else "", 29.9)):
        ajuda.append(exemplo)
        ajuda.cell(ajuda.max_row, 2).number_format = FORMATO_DATA
        ajuda.cell(ajuda.max_row, 6).number_format = FORMATO_VALOR
    wb.save(destino)
    return destino


def abrir_modelo(nome_arquivo: str, dados: bytes) -> dict | None:
    """{'cartao': nome gravado no modelo, 'antigo': bool, 'linhas': [(nº da linha no Excel, valores)]}.
    None se o arquivo não é o modelo (segue o fluxo de mapear colunas)."""
    import openpyxl

    if not nome_arquivo.lower().endswith((".xlsx", ".xlsm")):
        return None
    try:
        wb = openpyxl.load_workbook(io.BytesIO(dados), data_only=True)
    except Exception:
        return None  # o fluxo comum explica o erro
    if ABA not in wb.sheetnames:
        return None
    ws = wb[ABA]
    linhas = ws.iter_rows(max_col=len(COLUNAS))
    titulos = [normalizar(str(c.value or "")) for c in next(linhas, ())]
    # no modelo antigo a coluna Data era texto, e o título da quarta podia ser "Parcela". Olha a célula
    # e não a coluna: ao salvar, o Excel junta A e B numa faixa só
    antigo = "parcela" in titulos or ws["B2"].number_format == "@"
    if ["parcelas" if t == "parcela" else t for t in titulos] != [normalizar(c) for c in COLUNAS]:
        return None
    saida = []
    for i, celulas in enumerate(linhas, 2):
        valores = tuple(imp.valor_celula(c) for c in celulas)
        valores += (None,) * (len(COLUNAS) - len(valores))
        if not all(_vazio(x) for x in valores):
            saida.append((i, valores))
    return {"cartao": wb.properties.subject, "antigo": antigo, "linhas": saida}


# ---------------------------------------------------------------- leitura de cada coluna
# Cada leitor devolve o valor ou levanta ErroArquivo com a frase que vai para a tela.
def _vazio(v: object) -> bool:
    return v is None or (isinstance(v, str) and not v.strip())


def _mostrar(v: object) -> str:
    if isinstance(v, date):
        return v.strftime("%d/%m/%Y")
    return str(v).strip()


def _fatura(v: object) -> tuple[int, int] | None:
    """None quando vazia: o mês é calculado pelo fechamento."""
    if _vazio(v):
        return None
    t = v.strip() if isinstance(v, str) else ""
    if m := re.fullmatch(r"(0[1-9]|1[0-2])_(20\d\d)", t):
        return int(m.group(2)), int(m.group(1))
    # sugere a forma certa quando dá para entender o que a pessoa quis dizer
    certo = None
    if isinstance(v, date):
        certo = f"{v.month:02d}_{v.year}"
    elif (m := re.fullmatch(r"(\d{1,2})\s*[/_.-]\s*(20\d\d)", t)) and 1 <= int(m.group(1)) <= 12:
        certo = f"{int(m.group(1)):02d}_{m.group(2)}"
    como = f"Escreva como {certo}." if certo else "Escreva o mês e o ano, como 12_2026."
    raise imp.ErroArquivo(f'Fatura "{_mostrar(v)}" inválida. {como}')


def _data(v: object) -> date:
    # ano antes de 2000: um número solto numa célula de data vira um dia de 1900
    if isinstance(v, datetime) and v.year >= 2000:
        return v.date()
    if _vazio(v):
        raise imp.ErroArquivo("Data vazia. Escreva a data da compra, como 20/11/2026.")
    raise imp.ErroArquivo(f'Data "{_mostrar(v)}" inválida. Digite como data do Excel, como 20/11/2026.')


def _descricao(v: object) -> str:
    if _vazio(v):
        raise imp.ErroArquivo("Descrição vazia. Escreva o que foi comprado.")
    return _mostrar(v)


def _parcelas(v: object) -> tuple[int, int] | str:
    """(parcela desta fatura, total) ou "fixa"."""
    if isinstance(v, str) and v.strip().lower() == "fixa":
        return "fixa"
    try:
        return imp.ler_coluna_parcelas(v)
    except imp.ErroArquivo:
        if isinstance(v, date):
            como = "O Excel transformou em data: formate a coluna como Texto."
        else:
            como = "Escreva a quantidade (10), a parcela atual e o total (2/10) ou fixa."
        raise imp.ErroArquivo(f'Parcelas "{_mostrar(v)}" inválida. {como}')


def _categoria(v: object) -> str | None:
    return None if _vazio(v) else _mostrar(v)


def _valor(v: object) -> int:
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        if centavos := para_centavos(float(v)):
            return centavos
    if _vazio(v):
        raise imp.ErroArquivo("Valor vazio. Escreva o valor, como 150,00.")
    raise imp.ErroArquivo(f'Valor "{_mostrar(v)}" inválido. Escreva só o número, diferente de zero.')


def _interpretar(numero: int, valores: tuple) -> tuple[dict | None, list[str]]:
    """(linha pronta, []) ou (None, todos os erros da linha)."""
    erros, lido = [], []
    for leitor, v in zip((_fatura, _data, _descricao, _parcelas, _categoria, _valor), valores):
        try:
            lido.append(leitor(v))
        except imp.ErroArquivo as e:
            lido.append(None)
            erros.append(f"Linha {numero}: {e}")
    fatura, data, descricao, parcelas, categoria, valor = lido
    if erros:
        return None, erros
    fixa = parcelas == "fixa"
    atual, de = (1, 1) if fixa else parcelas
    return {"idx": numero, "status": "nova", "coluna": fatura, "data": data.isoformat(), "descricao": descricao,
            "categoria": categoria, "valor_cents": valor, "fixa": fixa, "atual": atual, "de": de,
            "parcela": "fixa" if fixa else f"{atual}/{de}" if de > 1 else None}, []


def _definir_meses(cartao, linhas: list[dict], modo: str, atual: tuple[int, int] | None,
                   lancadas: list[dict]) -> tuple[dict, list]:
    """Põe ano e mes em cada linha. Pelo fechamento: a compra vai para a fatura da sua data, e a parcela
    em andamento (2ª em diante) para a fatura atual do arquivo, porque o banco costuma repetir nela a
    data da compra original. modo "coluna" respeita a coluna Fatura. Devolve (resumo da escolha, erros)."""
    fech, venc = cartao["dia_fechamento"], cartao["dia_vencimento"]
    pode = bool(fech and venc)
    modo = "coluna" if modo == "coluna" or not pode else "fechamento"

    def pela_data(l):
        return mes_da_fatura(date.fromisoformat(l["data"]), fech, venc)

    if pode and linhas and atual is None:
        atual = imp.fatura_deduzida(lancadas, linhas, pela_data(max(linhas, key=lambda l: l["data"])))
    erros, divergentes = [], 0
    for l in linhas:
        calculado = (pela_data(l) if l["atual"] == 1 else atual) if pode else None
        coluna = l.pop("coluna")
        divergentes += bool(coluna and calculado and coluna != calculado)
        usa_coluna = modo == "coluna" and coluna is not None
        mes = coluna if usa_coluna else calculado
        if mes is None:
            erros.append(f"Linha {l['idx']}: Fatura vazia. Escreva como 12_2026 ou cadastre o dia de "
                         "fechamento e o de vencimento do cartão em Cartões.")
            continue
        data = date.fromisoformat(l["data"])
        if usa_coluna and (data.year, data.month) > mes:
            erros.append(f"Linha {l['idx']}: Data {_mostrar(data)} é depois do mês da fatura "
                         f"({mes[1]:02d}_{mes[0]}). Confira o ano.")
        l["ano"], l["mes"] = mes
    escolha = {"modo_fatura": modo, "pode_calcular": pode, "divergentes": divergentes,
               "fatura_atual": {"ano": atual[0], "mes": atual[1]} if atual else None}
    return escolha, erros


# ---------------------------------------------------------------- prévia e gravação
def _planejar(con, cartao, modelo: dict, excluir: set[int], hoje: date | None, modo: str,
              atual: tuple[int, int] | None, incluir: set[int],
              categorias: dict[int, str] | None = None) -> tuple[list, list, list, dict]:
    """(linhas com o status, o que será gravado como (ano, mes, linha, nº da parcela, série), erros,
    escolha do mês). Com qualquer erro não há linhas nem nada a gravar."""
    lidas = [_interpretar(n, v) for n, v in modelo["linhas"]]
    erros = [e for _, da_linha in lidas for e in da_linha]
    linhas = [l for l, _ in lidas if l]
    for l in linhas:  # a categoria precisa existir no app; grava o nome como está cadastrado
        if l["categoria"] is None:
            continue
        oficial = cats.resolver(con, l["categoria"])
        if oficial is None:
            erros.append(f'Linha {l["idx"]}: ' + imp.mensagem_categoria(con, l["categoria"]))
        else:
            l["categoria"] = oficial
    if not erros:
        imp.aplicar_categorias(con, linhas, categorias, planilha=True)
    lancadas = imp.parcelas_lancadas(con, cartao["id"])
    escolha, sem_mes = _definir_meses(cartao, linhas, modo, atual, lancadas)
    erros = sorted(erros + sem_mes, key=lambda e: int(e.split()[1].rstrip(":")))
    if erros:
        return [], [], erros, escolha

    def chave(ano, mes, l, parcela):
        # à vista é reconhecida em qualquer fatura (trocar o modo do mês não lança duas vezes)
        onde = (ano, mes) if parcela else (None, None)
        return *onde, imp._chave_digitada(l["data"], l["descricao"], l["valor_cents"], parcela)

    na_fatura = Counter(
        chave(r["ano"], r["mes"], r, r["parcela"])
        for r in con.execute("SELECT c.*, f.ano, f.mes FROM compras c JOIN faturas f ON f.id = c.fatura_id "
                             "WHERE c.cartao_id = ?", (cartao["id"],)))
    reservadas: Counter = Counter()  # parcelas seguintes que já pertencem a uma linha anterior
    fixas_usadas: set[int] = set()
    fixas_novas: Counter = Counter()
    gravar = []
    ordenadas = sorted(linhas, key=lambda x: (x["ano"], x["mes"], x["idx"]))
    # parceladas: primeiro o que já está lançado exatamente, depois o que só parece
    parceladas = [l for l in ordenadas if not l["fixa"] and l["de"] > 1]
    exatas = Counter((r["ano"], r["mes"], imp._chave_digitada(r["data"], r["descricao"], r["valor_cents"], r["parcela"]))
                     for r in lancadas)
    reconhecidas, candidatas = [], []
    for l in parceladas:
        k = chave(l["ano"], l["mes"], l, l["parcela"])
        if exatas[k] > 0:
            exatas[k] -= 1
            reconhecidas.append(l)
        elif l["idx"] not in excluir and l["idx"] not in incluir:
            candidatas.append(l)
    imp.marcar_parecidas(lancadas, reconhecidas, candidatas)
    for l in ordenadas:
        if l["status"] == "parecida":
            continue  # não grava nem projeta: só se a pessoa marcar
        if l["idx"] in excluir:
            l["status"] = "excluida"
            continue
        if l["fixa"]:
            existente = imp.fixa_existente(con, cartao["id"], l["ano"], l["mes"], l["descricao"], l["valor_cents"],
                                           fixas_usadas)
            if existente is not None:
                fixas_usadas.add(existente)
                l["status"] = "duplicada"
                continue
            igual = (imp._texto(l["descricao"]), l["valor_cents"])
            ordem = imp.fixas_iguais(con, cartao["id"], l["descricao"], l["valor_cents"]) + fixas_novas[igual]
            fixas_novas[igual] += 1
            gravar += [(a, m, l, None, None) for a, m in imp.meses_da_fixa((l["ano"], l["mes"]), hoje)
                       if not imp.veio_do_banco(con, cartao["id"], a, m, l["descricao"], l["valor_cents"], ordem)]
            continue
        serie = f"man:{uuid.uuid4().hex}"
        k = chave(l["ano"], l["mes"], l, l["parcela"])
        if na_fatura[k] > 0:
            na_fatura[k] -= 1
            l["status"] = "duplicada"  # mas as parcelas seguintes que faltarem ainda são criadas
        else:
            gravar.append((l["ano"], l["mes"], l, l["atual"], serie))
        gravar += [(a, m, l, n, serie) for a, m, n in imp.seguintes(
            na_fatura, reservadas, lambda a, m, parcela: chave(a, m, l, parcela), l["ano"], l["mes"],
            l["atual"], l["de"])]
    return linhas, gravar, [], escolha


def _total_depois(con, cartao_id: int, escolha: dict, gravar: list[tuple]) -> int | None:
    """Como fica a fatura atual do arquivo, para conferir com o total do banco."""
    if not escolha["fatura_atual"]:
        return None
    ano, mes = escolha["fatura_atual"]["ano"], escolha["fatura_atual"]["mes"]
    r = con.execute("SELECT total_cents FROM faturas WHERE cartao_id = ? AND ano = ? AND mes = ?",
                    (cartao_id, ano, mes)).fetchone()
    return (r[0] if r else 0) + sum(l["valor_cents"] for a, m, l, _, _ in gravar if (a, m) == (ano, mes))


def _resumo(con, cartao_id: int, modelo: dict, linhas: list[dict], gravar: list[tuple], erros: list[str],
            escolha: dict) -> dict:
    meses = imp.por_mes(con, cartao_id, [
        (ano, mes, l["descricao"], "fixa" if l["fixa"] else f"{n}/{l['de']}" if l["de"] > 1 else None, l["valor_cents"])
        for ano, mes, l, n, _ in gravar])
    futuras = [l for ano, mes, l, _, _ in gravar if (ano, mes) != (l["ano"], l["mes"])]
    contar = lambda status: sum(1 for l in linhas if l["status"] == status)
    return {"linhas": linhas, "erros": erros, "modelo_antigo": bool(erros) and modelo["antigo"],
            "novas": contar("nova"), "duplicadas": contar("duplicada"), "excluidas": contar("excluida"),
            "parecidas": contar("parecida"), "total_atual_depois": _total_depois(con, cartao_id, escolha, gravar),
            "parcelas_futuras": sum(1 for l in futuras if not l["fixa"]),
            "fixas_futuras": sum(1 for l in futuras if l["fixa"]),
            "total_novas": sum(l["valor_cents"] for l in linhas if l["status"] == "nova"),
            "meses": meses, "faturas": [{k: m[k] for k in ("ano", "mes", "antes", "depois")} for m in meses], **escolha}


def previa(con, cartao, modelo: dict, excluir: set[int], hoje: date | None = None, modo: str = "fechamento",
           atual: tuple[int, int] | None = None, incluir: set[int] = frozenset(),
           categorias: dict[int, str] | None = None) -> dict:
    return _resumo(con, cartao["id"], modelo,
                   *_planejar(con, cartao, modelo, excluir, hoje, modo, atual, incluir, categorias))


def confirmar(con, cartao, modelo: dict, excluir: set[int], hoje: date | None = None, modo: str = "fechamento",
              atual: tuple[int, int] | None = None, incluir: set[int] = frozenset(),
              categorias: dict[int, str] | None = None) -> dict:
    with Transacao(con):
        linhas, gravar, erros, escolha = _planejar(con, cartao, modelo, excluir, hoje, modo, atual, incluir,
                                                   categorias)
        if erros:
            antigo = [MODELO_ANTIGO] if modelo["antigo"] else []
            raise imp.ErroArquivo("\n".join([NADA_IMPORTADO, *erros, *antigo]))
        resumo = _resumo(con, cartao["id"], modelo, linhas, gravar, erros, escolha)
        for ano, mes, l, n, serie in gravar:
            if l["fixa"]:
                continue
            parcelada = l["de"] > 1
            imp._gravar_compra(con, cartao, ano, mes, l, f"{n}/{l['de']}" if parcelada else None,
                               f"{serie}:{n}" if parcelada else serie)
        for l in sorted(linhas, key=lambda x: (x["ano"], x["mes"], x["idx"])):
            if l["fixa"] and l["status"] == "nova":
                imp.criar_fixa(con, cartao, l["ano"], l["mes"], l, hoje)
    return resumo
