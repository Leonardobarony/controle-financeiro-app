"""Modelo de Excel da fatura: um arquivo por cartão, para lançar vários meses numa carga só.

Cada linha diz em qual fatura entra. Parcelada vai também para as faturas seguintes, como na
digitação. Importar de novo não duplica: o que já está na fatura é reconhecido.
"""
from __future__ import annotations

import io
import re
import uuid
from collections import Counter
from datetime import date
from pathlib import Path

from app import importar_fatura as imp
from app.db import Transacao
from app.texto import normalizar

ABA = "Compras"
COLUNAS = ["Fatura", "Data", "Descrição", "Parcelas", "Categoria", "Valor"]


def gerar_modelo(nome_cartao: str, destino: Path) -> Path:
    import openpyxl
    from openpyxl.styles import Font, PatternFill

    wb = openpyxl.Workbook()
    wb.properties.subject = nome_cartao  # para avisar se o arquivo for enviado em outro cartão
    ws = wb.active
    ws.title = ABA
    ws.append(COLUNAS)
    for c in ws[1]:
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="E6EFE9")
    for letra, largura in zip("ABCDEF", (12, 12, 40, 10, 20, 14)):
        ws.column_dimensions[letra].width = largura
    for letra in "ABD":  # a coluna toda: vale também depois da linha 500
        ws.column_dimensions[letra].number_format = "@"
    for linha in range(2, 501):
        for col in (1, 2, 4):  # como texto, senão o Excel transforma "1/3" e "12/2026" em data
            ws.cell(linha, col).number_format = "@"
        ws.cell(linha, 6).number_format = "#,##0.00"
    ws.freeze_panes = "A2"

    ajuda = wb.create_sheet("Como preencher")
    ajuda.column_dimensions["A"].width = 12
    ajuda.column_dimensions["B"].width = 12
    ajuda.column_dimensions["C"].width = 40
    ajuda.column_dimensions["E"].width = 20
    for texto in (
        f"Fatura do cartão: {nome_cartao}",
        "Preencha a aba Compras, uma compra por linha. Pode misturar vários meses.",
        "Fatura: mês em que a fatura VENCE, ex.: 12/2026.",
        "Data: dia da compra, ex.: 20/11.",
        "Parcelas: em quantas vezes, ex.: 10. À vista, deixe vazio ou escreva 1. As próximas entram sozinhas.",
        "Valor: o valor de CADA parcela (10 parcelas de 40: escreva 10 e 40). Estorno leva sinal de menos.",
        "Compra que já vinha sendo paga: escreva em qual parcela está e o total, ex.: 3/10.",
        "Categoria é opcional. Depois, no app: Lançar fatura > Importar arquivo.",
        "",
        "Exemplo (só para consulta, esta aba não é importada):",
    ):
        ajuda.append([texto])
    ajuda["A1"].font = Font(bold=True)
    for linha in (COLUNAS, ["12/2026", "20/11", "Mercado", "", "Mercado", 150], ["12/2026", "22/11", "Loja", 10, "", 40],
                  ["01/2027", "15/12", "Farmácia", "", "Saúde", 60]):
        ajuda.append(linha)
    wb.save(destino)
    return destino


def abrir_modelo(nome_arquivo: str, dados: bytes) -> dict | None:
    """{'cartao': nome gravado no modelo, 'linhas': [(nº da linha no Excel, valores)]}.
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
    linhas = wb[ABA].iter_rows(max_col=len(COLUNAS))
    cabecalho = [c.value for c in next(linhas, ())]
    titulos = ["parcelas" if (t := normalizar(str(c or ""))) == "parcela" else t for c in cabecalho]  # modelo antigo
    if titulos != [normalizar(c) for c in COLUNAS]:
        return None
    saida = []
    for i, celulas in enumerate(linhas, 2):
        valores = [c.value for c in celulas]
        valores += [None] * (len(COLUNAS) - len(valores))
        if not any(str(x or "").strip() for x in valores):
            continue
        if isinstance(valores[3], date):
            valores[3] = _parcela_que_virou_data(valores[3], celulas[3].number_format)
        saida.append((i, tuple(valores)))
    return {"cartao": wb.properties.subject, "linhas": saida}


def _parcela_que_virou_data(v: date, formato: str) -> str | date:
    """Fora de uma célula de texto (ou ao colar), o Excel transforma "1/3" na data 1º de março.
    Como a parcela atual nunca passa do total, o menor número é a parcela e o maior é o total
    (vale para o Excel em português e em inglês). Se ele leu como mês/ano ("3/26"), não há como
    saber o que foi digitado: devolve a data, que vira erro na prévia."""
    if v.year == 1900:  # não é data: é a quantidade (36) numa célula com formato de data (05/02/1900)
        dia = date(v.year, v.month, v.day)
        return str((dia - date(1899, 12, 31 if dia < date(1900, 3, 1) else 30)).days)
    sem_enfeites = re.sub(r'\[[^\]]*\]|"[^"]*"', "", formato or "").lower()
    if "d" not in sem_enfeites:
        return v
    return f"{min(v.day, v.month)}/{max(v.day, v.month)}"


def _fatura(v: object) -> tuple[int, int]:
    if isinstance(v, date):  # o Excel transformou em data
        return v.year, v.month
    t = str(v or "").strip()
    m = re.fullmatch(r"(\d{1,2})\s*/\s*(\d{2}|\d{4})", t)
    if m:
        mes, ano = int(m.group(1)), int(m.group(2)) + (2000 if len(m.group(2)) == 2 else 0)
    elif m := re.fullmatch(r"(\d{4})-(\d{1,2})", t):
        ano, mes = int(m.group(1)), int(m.group(2))
    else:
        raise imp.ErroArquivo("preencha a Fatura com mês/ano, ex.: 12/2026.")
    if not 1 <= mes <= 12 or not 2000 <= ano <= 2100:
        raise imp.ErroArquivo("preencha a Fatura com mês/ano, ex.: 12/2026.")
    return ano, mes


def _interpretar(numero: int, valores: tuple) -> dict:
    fatura, data, descricao, parcela, categoria, valor = valores
    try:
        ano, mes = _fatura(fatura)
        if isinstance(parcela, date):
            raise imp.ErroArquivo("parcelas: o Excel virou data. Escreva só a quantidade, ex.: 10")
        if isinstance(parcela, float) and parcela.is_integer():
            parcela = int(parcela)
        atual, de = imp._parcela_digitada(parcela)
        if isinstance(data, date):
            data = data.strftime("%Y-%m-%d")
        if isinstance(valor, (int, float)):
            valor = f"{valor:.2f}".replace(".", ",")
        c = imp._campos({"data": data, "descricao": descricao, "valor": valor, "categoria": categoria}, ano, mes)
        if c["data"][:7] > f"{ano:04d}-{mes:02d}":  # o Excel completa "20/12" com o ano corrente
            raise imp.ErroArquivo("a data da compra é depois do mês da fatura. Confira o ano.")
    except imp.ErroArquivo as e:
        return {"idx": numero, "status": "ignorada", "erro": str(e),
                "bruto": [str(x) for x in valores if x not in (None, "")]}
    return {"idx": numero, "status": "nova", "erro": None, "ano": ano, "mes": mes, "atual": atual, "de": de,
            "parcela": f"{atual}/{de}" if de > 1 else None, **c}


def _planejar(con, cartao, modelo: dict, excluir: set[int]) -> tuple[list[dict], list[tuple]]:
    """(linhas com o status, compras a gravar como (ano, mes, linha, nº da parcela, série))."""
    if cartao["fonte"] != "importacao":
        raise imp.ErroArquivo("Este cartão vem do Organizze. Para usar o modelo, mude a fonte dele em Cartões.")
    linhas = [_interpretar(n, v) for n, v in modelo["linhas"]]

    def chave(ano, mes, l, parcela):
        return ano, mes, imp._chave_digitada(l["data"], l["descricao"], l["valor_cents"], parcela)

    na_fatura = Counter(
        (r["ano"], r["mes"], imp._chave_digitada(r["data"], r["descricao"], r["valor_cents"], r["parcela"]))
        for r in con.execute("SELECT c.*, f.ano, f.mes FROM compras c JOIN faturas f ON f.id = c.fatura_id "
                             "WHERE c.cartao_id = ?", (cartao["id"],)))
    reservadas: Counter = Counter()  # parcelas seguintes que já pertencem a uma linha anterior
    geradas: Counter = Counter()     # das reservadas, as que este arquivo vai criar
    gravar = []
    # por mês e parcela: a 1/3 gera a 2/3 antes de chegar uma linha que também a traga
    for l in sorted((x for x in linhas if x["status"] == "nova"), key=lambda x: (x["ano"], x["mes"], x["atual"], x["idx"])):
        k = chave(l["ano"], l["mes"], l, l["parcela"])
        if l["idx"] in excluir:
            l["status"] = "excluida"
            continue
        if reservadas[k] > 0:  # continuação de uma linha anterior, que já cuidou das próximas
            reservadas[k] -= 1
            na_fatura[k] -= 1
            l["status"] = "incluida" if geradas[k] > 0 else "duplicada"
            geradas[k] -= 1
            continue
        serie = f"man:{uuid.uuid4().hex}"
        if na_fatura[k] > 0:
            na_fatura[k] -= 1
            l["status"] = "duplicada"  # mas as parcelas seguintes que faltarem ainda são criadas
        else:
            gravar.append((l["ano"], l["mes"], l, l["atual"], serie))
        for n in range(l["atual"] + 1, l["de"] + 1):
            ano, mes = imp._mais_meses(l["ano"], l["mes"], n - l["atual"])
            k = chave(ano, mes, l, f"{n}/{l['de']}")
            if na_fatura[k] <= reservadas[k]:
                na_fatura[k] += 1
                geradas[k] += 1
                gravar.append((ano, mes, l, n, serie))
            reservadas[k] += 1
    return linhas, gravar


def _resumo(con, cartao_id: int, linhas: list[dict], gravar: list[tuple]) -> dict:
    antes = {(r["ano"], r["mes"]): r["total_cents"]
             for r in con.execute("SELECT * FROM faturas WHERE cartao_id = ?", (cartao_id,))}
    soma: Counter = Counter()
    for ano, mes, l, _, _ in gravar:
        soma[ano, mes] += l["valor_cents"]
    contar = lambda status: sum(1 for l in linhas if l["status"] == status)
    novas = contar("nova")
    return {"linhas": linhas, "novas": novas, "parcelas_futuras": len(gravar) - novas, "incluidas": contar("incluida"),
            "total_novas": sum(l["valor_cents"] for l in linhas if l["status"] == "nova"),
            "duplicadas": contar("duplicada"), "ignoradas": contar("ignorada"), "excluidas": contar("excluida"),
            "faturas": [{"ano": a, "mes": m, "antes": antes.get((a, m), 0), "depois": antes.get((a, m), 0) + v}
                        for (a, m), v in sorted(soma.items())]}


def previa(con, cartao, modelo: dict, excluir: set[int]) -> dict:
    return _resumo(con, cartao["id"], *_planejar(con, cartao, modelo, excluir))


def confirmar(con, cartao, modelo: dict, excluir: set[int]) -> dict:
    with Transacao(con):
        linhas, gravar = _planejar(con, cartao, modelo, excluir)
        resumo = _resumo(con, cartao["id"], linhas, gravar)
        for ano, mes, l, n, serie in gravar:
            f = imp._garantir_fatura(con, cartao, ano, mes)
            imp._assumir(con, f["id"])
            parcelada = l["de"] > 1
            con.execute("INSERT INTO compras (fatura_id, cartao_id, data, descricao, valor_cents, parcela, categoria, "
                        "origem_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (f["id"], cartao["id"], l["data"], l["descricao"], l["valor_cents"],
                         f"{n}/{l['de']}" if parcelada else None, l["categoria"], f"{serie}:{n}" if parcelada else serie))
            imp._recalcular(con, f["id"])
    return resumo
