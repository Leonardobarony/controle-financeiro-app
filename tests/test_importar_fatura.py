"""Importação de fatura CSV/XLSX: mapeamento, sinal, parcelas, prévia e sem duplicar."""
import base64
import io
from datetime import date, datetime

import openpyxl
import pytest

from app import api_importar_fatura as aif
from app import importar_fatura as imp
from app import mes as m
from app.api import ErroUsuario
from tests.test_orcamento import novo_item

CSV = """Extrato do cartão;;;
Data;Lançamento;Valor;Parcela
05/02/2030;Mercado Teste;-120,50;
06/02/2030;Loja Teste;-300,00;3/10
06/02/2030;Loja Teste;-300,00;3/10
07/02/2030;Estorno Teste;45,00;
08/02/2030;Pagamento efetuado;1.000,00;
;linha sem valor;;
""".encode("cp1252")


def arquivo(nome, dados):
    return {"nome": nome, "b64": base64.b64encode(dados).decode()}


MAPA = {"col_data": "Data", "col_descricao": "Lançamento", "col_valor": "Valor", "col_parcela": "Parcela",
        "sinal": "negativo", "formato_data": "auto"}


@pytest.fixture
def cartao(con):
    cid = con.execute("INSERT INTO cartoes (nome, fonte, dia_fechamento, dia_vencimento) "
                      "VALUES ('Cartao Arquivo', 'importacao', 3, 10)").lastrowid
    novo_item(con, "Gastos", "estilo_vida", ["500"] * 12, forma_pagamento="cartao", cartao_id=cid)
    return cid


def corpo(cartao, dados=CSV, nome="fatura.csv", **extra):
    return {"cartao_id": cartao, "arquivo": arquivo(nome, dados), "ano": 2030, "mes": 3, "mapa": MAPA, **extra}


def test_ler_csv_detecta_cabecalho_e_sugere_mapa(con, cartao):
    r = aif.ler(con, {}, {"cartao_id": cartao, "arquivo": arquivo("f.csv", CSV)})
    assert r["cabecalho"] == ["Data", "Lançamento", "Valor", "Parcela"]
    assert r["total_linhas"] == 6
    assert (r["mapa"]["col_data"], r["mapa"]["col_descricao"], r["mapa"]["col_valor"], r["mapa"]["col_parcela"]) == \
        ("Data", "Lançamento", "Valor", "Parcela")


def test_previa_sinal_parcela_e_exclusao_de_pagamento(con, cartao):
    p = aif.previa(con, {}, corpo(cartao, auto_excluir=True))
    linhas = p["linhas"]
    assert [l["valor_cents"] for l in linhas[:5]] == [12050, 30000, 30000, -4500, -100000]
    assert linhas[1]["parcela"] == "3/10"
    assert linhas[4]["status"] == "excluida"           # pagamento da fatura não é compra
    assert linhas[5]["status"] == "ignorada"
    assert p["novas"] == 4 and p["total_novas"] == 12050 + 30000 + 30000 - 4500


def test_confirmar_nao_duplica_e_entra_no_controle_semanal(con, cartao):
    r = aif.confirmar(con, {}, corpo(cartao, auto_excluir=True, salvar_perfil="Banco Teste"))
    assert r["total_fatura_depois"] == 67550
    f = con.execute("SELECT * FROM faturas WHERE cartao_id = ?", (cartao,)).fetchone()
    assert (f["ano"], f["mes"], f["fonte"], f["vencimento"], f["fechamento"]) == (2030, 3, "importacao", "2030-03-10", "2030-03-03")
    # importar o mesmo arquivo de novo: tudo duplicado, nada muda
    r2 = aif.confirmar(con, {}, corpo(cartao, auto_excluir=True))
    assert r2["novas"] == 0 and r2["duplicadas"] == 4
    na_fatura = "SELECT COUNT(*) FROM compras c JOIN faturas f ON f.id = c.fatura_id WHERE f.mes = 3"
    assert con.execute(na_fatura).fetchone()[0] == 4   # as duas "Loja Teste" iguais ficam
    assert con.execute("SELECT COUNT(*) FROM compras").fetchone()[0] == 4 + 2 * 7   # cada 3/10 vai até a 10/10
    v = m.ver_mes(con, 2030, 3)
    c = v["cartoes"][0]
    assert (c["orcado"], c["realizado"]) == (50000, 67550)
    # perfil salvo e lembrado para o cartão
    r3 = aif.ler(con, {}, {"cartao_id": cartao, "arquivo": arquivo("f.csv", CSV)})
    assert r3["perfil"] == "Banco Teste" and r3["mapa"]["sinal"] == "negativo"


def test_xlsx_com_datas_e_sem_ano(con, cartao):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Data", "Descrição", "Valor (R$)", "Categoria"])
    ws.append([datetime(2030, 2, 10), "Farmacia Teste", 35.9, "Saúde"])
    ws.append(["15/02", "Padaria Teste PARC 02/04", 12, "Mercado"])
    ws.append(["20/12", "Compra de dezembro", 10, ""])
    buf = io.BytesIO()
    wb.save(buf)
    mapa = {"col_data": "Data", "col_descricao": "Descrição", "col_valor": "Valor (R$)", "col_categoria": "Categoria",
            "sinal": "positivo"}
    from app import categorias
    categorias.criar(con, "Saúde")  # "Mercado" não existe no app: a categoria do arquivo do banco é descartada
    p = aif.previa(con, {}, {"cartao_id": cartao, "arquivo": arquivo("f.xlsx", buf.getvalue()), "ano": 2030, "mes": 3, "mapa": mapa})
    l = p["linhas"]
    assert (l[0]["data"], l[0]["valor_cents"], l[0]["categoria"]) == ("2030-02-10", 3590, "Saúde")
    assert l[1]["categoria"] is None
    assert (l[1]["data"], l[1]["parcela"]) == ("2030-02-15", "2/4")      # parcela lida da descrição
    assert l[2]["data"] == "2029-12-20"                                   # sem ano: mês depois da fatura = ano anterior


@pytest.mark.parametrize("txt, esperado", [
    ("3/10", "3/10"), ("03/10", "3/10"), ("Parcela 3 de 10", "3/10"), ("PARC 02/04", "2/4"),
    ("1/1", None), ("", None), ("Mercado", None), ("11/03", None),
])
def test_ler_parcela(txt, esperado):
    assert imp.ler_parcela(txt) == esperado


def test_erros(con, cartao):
    with pytest.raises(ErroUsuario):
        aif.ler(con, {}, {"cartao_id": cartao, "arquivo": arquivo("f.pdf", b"x")})
    with pytest.raises(ErroUsuario):
        aif.previa(con, {}, corpo(cartao, mapa={"col_data": "Data"}))
    with pytest.raises(ErroUsuario):
        aif.previa(con, {}, corpo(cartao, mapa={**MAPA, "col_valor": "Inexistente"}))


def test_mes_sugerido():
    c = {"dia_fechamento": 3, "dia_vencimento": 10}
    assert aif._mes_sugerido(c, date(2030, 3, 5)) == (2030, 3)     # fechou dia 3, vence dia 10
    assert aif._mes_sugerido(c, date(2030, 1, 2)) == (2029, 12)
