"""Mês da fatura pelo fechamento, coluna Parcelas em vários formatos e próximos meses na prévia."""
import io
from datetime import datetime

import openpyxl
import pytest

from app import api_importar_fatura as aif
from app import importar_fatura as imp
from tests.test_fatura_manual import cartao, ids, totais, ver  # noqa: F401  (fixture: fecha 3, vence 10)
from tests.test_fatura_modelo import erros, linha, preencher
from tests.test_importar_fatura import arquivo

# compra de 05/02 é depois do fechamento de 03/02: vence em março
ANDAMENTO = linha(fatura=None, data=datetime(2029, 8, 1), descricao="Curso", parcelas="02/04", valor=30)
NOVA = linha(fatura=None, data=datetime(2030, 2, 5), descricao="Mercado", valor=100)


@pytest.mark.parametrize("data, mes", [
    (datetime(2030, 2, 2), (2030, 2)), (datetime(2030, 2, 3), (2030, 2)), (datetime(2030, 2, 4), (2030, 3)),
    (datetime(2029, 12, 20), (2030, 1)),
])
def test_mes_vem_da_data_e_do_fechamento(con, cartao, tmp_path, data, mes):
    aif.confirmar(con, {}, preencher(con, cartao, tmp_path, linha(fatura=None, data=data)))
    assert list(totais(con, cartao)) == [mes]


def test_por_padrao_a_coluna_fatura_nao_manda_e_a_previa_avisa(con, cartao, tmp_path):
    corpo = preencher(con, cartao, tmp_path, linha(fatura="02_2030", data=datetime(2030, 2, 5)))
    p = aif.previa(con, {}, corpo)
    assert (p["modo_fatura"], p["divergentes"], p["erros"]) == ("fechamento", 1, [])
    aif.confirmar(con, {}, corpo)
    assert list(totais(con, cartao)) == [(2030, 3)]


def test_opcao_de_usar_a_coluna_fatura(con, cartao, tmp_path):
    corpo = preencher(con, cartao, tmp_path, linha(fatura="02_2030", data=datetime(2030, 2, 5)))
    aif.confirmar(con, {}, {**corpo, "modo_fatura": "coluna"})
    assert list(totais(con, cartao)) == [(2030, 2)]
    # importar de novo pelo fechamento não lança a mesma compra em outro mês
    r = aif.confirmar(con, {}, corpo)
    assert (r["novas"], r["duplicadas"]) == (0, 1)
    assert list(totais(con, cartao)) == [(2030, 2)]


def test_parcela_em_andamento_vai_para_a_fatura_atual_do_arquivo(con, cartao, tmp_path):
    corpo = preencher(con, cartao, tmp_path, ANDAMENTO, NOVA)
    p = aif.previa(con, {}, corpo)
    assert p["fatura_atual"] == {"ano": 2030, "mes": 3}
    aif.confirmar(con, {}, corpo)
    assert totais(con, cartao) == {(2030, 3): 13000, (2030, 4): 3000, (2030, 5): 3000}
    assert [c["parcela"] for c in ver(con, cartao, 2030, 3)["compras"]] == ["2/4", None]


def test_fatura_atual_pode_ser_trocada(con, cartao, tmp_path):
    corpo = preencher(con, cartao, tmp_path, ANDAMENTO, NOVA)
    aif.confirmar(con, {}, {**corpo, "fatura_atual": "2030-04"})
    assert totais(con, cartao) == {(2030, 3): 10000, (2030, 4): 3000, (2030, 5): 3000, (2030, 6): 3000}


def test_cartao_sem_dias_usa_a_coluna_e_exige_o_que_faltar(con, cartao, tmp_path):
    con.execute("UPDATE cartoes SET dia_fechamento = NULL")
    e = erros(con, cartao, tmp_path, linha(fatura=None))
    assert len(e) == 1 and e[0].startswith("Linha 2: Fatura vazia") and "fechamento" in e[0]
    aif.confirmar(con, {}, preencher(con, cartao, tmp_path, linha(fatura="07_2030")))
    assert list(totais(con, cartao)) == [(2030, 7)]


def test_previa_mostra_o_que_entra_em_cada_mes(con, cartao, tmp_path):
    p = aif.previa(con, {}, preencher(con, cartao, tmp_path, ANDAMENTO, NOVA))
    assert [(m["mes"], m["antes"], m["depois"], [i["parcela"] for i in m["itens"]]) for m in p["meses"]] == \
        [(3, 0, 13000, ["2/4", None]), (4, 0, 3000, ["3/4"]), (5, 0, 3000, ["4/4"])]


@pytest.mark.parametrize("texto, esperado", [
    (None, (1, 1)), ("", (1, 1)), (1, (1, 1)), ("1/1", (1, 1)), ("única", (1, 1)), ("-", (1, 1)),
    (4, (1, 4)), (4.0, (1, 4)), ("4", (1, 4)), ("4x", (1, 4)), ("1/12", (1, 12)), ("05/06", (5, 6)),
    ("3 de 10", (3, 10)), ("Parcela 3 de 10", (3, 10)), ("PARC. 02/04", (2, 4)),
])
def test_formas_aceitas_na_coluna_parcelas(texto, esperado):
    assert imp.ler_coluna_parcelas(texto) == esperado


@pytest.mark.parametrize("texto", [0, -2, 2.5, 100, "2,5", "3_10", "dez", "11/03", datetime(2030, 3, 1)])
def test_formas_recusadas_na_coluna_parcelas(texto):
    with pytest.raises(imp.ErroArquivo):
        imp.ler_coluna_parcelas(texto)


def test_parcela_que_o_excel_transformou_em_data(con, cartao, tmp_path):
    corpo = preencher(con, cartao, tmp_path, linha())
    wb = openpyxl.load_workbook(io.BytesIO(__import__("base64").b64decode(corpo["arquivo"]["b64"])))
    wb["Compras"]["D2"].value = datetime(2030, 6, 5)     # digitou 05/06
    wb["Compras"]["D2"].number_format = "d-mmm"
    buf = io.BytesIO()
    wb.save(buf)
    p = aif.previa(con, {}, {**corpo, "arquivo": arquivo("m.xlsx", buf.getvalue())})
    assert p["erros"] == [] and p["linhas"][0]["parcela"] == "5/6"


# ---------------------------------------------------------------- arquivo do banco (mapear colunas)
MAPA = {"col_data": "Data", "col_descricao": "Descrição", "col_valor": "Valor", "col_parcela": "Parcelas"}


def banco(cartao, linhas, mes=3, **extra):
    csv = ("Data;Descrição;Valor;Parcelas\n" + linhas).encode()
    return {"cartao_id": cartao, "arquivo": arquivo("f.csv", csv), "ano": 2030, "mes": mes, "mapa": MAPA, **extra}


ARQUIVO = "22/02/2030;Loja;40,00;3\n23/02/2030;Curso;30,00;02/03\n24/02/2030;Mercado;100,00;\n"


def test_banco_cria_as_parcelas_nos_meses_seguintes(con, cartao):
    p = aif.previa(con, {}, banco(cartao, ARQUIVO))
    assert [l["parcela"] for l in p["linhas"]] == ["1/3", "2/3", None]
    assert p["parcelas_futuras"] == 3
    assert [(m["mes"], m["depois"]) for m in p["meses"]] == [(3, 17000), (4, 7000), (5, 4000)]
    assert totais(con, cartao) == {}
    aif.confirmar(con, {}, banco(cartao, ARQUIVO))
    assert totais(con, cartao) == {(2030, 3): 17000, (2030, 4): 7000, (2030, 5): 4000}
    assert ver(con, cartao)["compras"][0]["tem_seguintes"] is True


def test_banco_reimportar_e_importar_o_mes_seguinte_nao_duplica(con, cartao):
    aif.confirmar(con, {}, banco(cartao, ARQUIVO))
    r = aif.confirmar(con, {}, banco(cartao, ARQUIVO))
    assert (r["novas"], r["duplicadas"], r["parcelas_futuras"]) == (0, 3, 0)
    r = aif.confirmar(con, {}, banco(cartao, "22/02/2030;Loja;40,00;2/3\n23/02/2030;Curso;30,00;3/3\n", mes=4))
    assert (r["novas"], r["duplicadas"], r["parcelas_futuras"]) == (0, 2, 0)
    assert totais(con, cartao) == {(2030, 3): 17000, (2030, 4): 7000, (2030, 5): 4000}


def test_banco_sem_lancar_os_proximos_meses(con, cartao):
    aif.confirmar(con, {}, banco(cartao, ARQUIVO, projetar=False))
    assert totais(con, cartao) == {(2030, 3): 17000}


def test_banco_parcela_nao_entendida_entra_a_vista_com_aviso(con, cartao):
    l = aif.previa(con, {}, banco(cartao, "22/02/2030;Loja;40,00;abc\n"))["linhas"][0]
    assert l["status"] == "nova" and l["parcela"] is None and "abc" in l["aviso"]


def test_banco_reimportar_escolhendo_outro_mes_nao_recria_as_parcelas(con, cartao):
    aif.confirmar(con, {}, banco(cartao, ARQUIVO))
    antes = totais(con, cartao)
    r = aif.confirmar(con, {}, banco(cartao, "23/02/2030;Curso;30,00;02/03\n", mes=6))
    assert (r["novas"], r["duplicadas"], r["parcelas_futuras"]) == (0, 1, 0)
    assert {k: v for k, v in totais(con, cartao).items() if v} == antes
