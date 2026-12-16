"""Página Investimentos: simulação de juros compostos, livre ou a partir do orçamento."""
from datetime import date

import pytest

from app import api_painel as ap
from app import investimentos as inv
from app.api import ErroUsuario
from tests.test_orcamento import novo_item

HOJE = date(2030, 3, 15)


def test_mesma_conta_da_calculadora_de_referencia(con):
    r = inv.simular(100000, [100000] * 12, "13,75", "anual")
    assert (r["final"], r["investido"], r["juros"]) == (1387616, 1300000, 87616)
    assert [(x["n"], x["juros"], x["investido"], x["acumulado"]) for x in r["linhas"][:2]] == [
        (1, 1079, 200000, 201079), (2, 2170, 300000, 303250)]


def test_taxa_mensal_e_sem_juros(con):
    assert inv.simular(500000, [0] * 12, "1", "mensal")["final"] == 563413
    assert inv.simular(0, [100] * 3, "0", "anual")["final"] == 300


def test_aportes_vem_do_orcamento_do_mes_atual_e_repetem_depois_do_ultimo_ano(con):
    iid = novo_item(con, "Reserva", "investimentos", ["100"] * 11 + ["0"])
    aportes, repetido = inv.aportes_do_orcamento(con, iid, 12, HOJE)
    assert [a[2] for a in aportes] == [10000] * 9 + [0, 10000, 10000]  # mar..dez, depois jan e fev de 2031
    assert [a[:2] for a in (aportes[0], aportes[-1])] == [(2030, 3), (2031, 2)]
    assert repetido == (2031, 1)


def test_orcamento_que_comeca_no_futuro_parte_de_janeiro_e_todos_soma(con):
    a = novo_item(con, "Reserva", "investimentos", ["100"] * 12)
    novo_item(con, "Previdencia", "investimentos", ["50"] * 12)
    novo_item(con, "Aluguel", "essencial", ["900"] * 12)
    aportes, repetido = inv.aportes_do_orcamento(con, None, 2, date(2029, 11, 1))
    assert (aportes, repetido) == ([(2030, 1, 15000), (2030, 2, 15000)], None)
    assert [x[2] for x in inv.aportes_do_orcamento(con, a, 1, HOJE)[0]] == [10000]


def test_item_com_fim_nao_e_repetido_depois_dele(con):
    iid = novo_item(con, "Curso", "investimentos", ["10"] * 12, fim="2030-04")
    assert [a[2] for a in inv.aportes_do_orcamento(con, iid, 4, HOJE)[0]] == [1000, 1000, 0, 0]


def corpo(**extra):
    return {"origem": "livre", "inicial": "1.000,00", "mensal": "1.000,00", "taxa": "13,75", "tipo": "anual",
            "periodo": "1", "unidade": "anos", **extra}


def test_rota_livre_nao_guarda_e_item_guarda_inicial_e_taxa(con):
    iid = novo_item(con, "Reserva", "investimentos", ["100"] * 12)
    assert ap.simular_investimento(con, {}, corpo())["final"] == 1387616
    assert ap.investimentos(con, {}, None)["itens"] == [
        {"id": iid, "nome": "Reserva", "inicial": None, "taxa": None, "tipo": "anual"}]
    r = ap.simular_investimento(con, {}, corpo(origem=str(iid), inicial="2.500,00", taxa="10"))
    assert r["linhas"][0]["ano"] == 2030 and r["linhas"][0]["aporte"] == 10000
    assert ap.investimentos(con, {}, None)["itens"][0] == {
        "id": iid, "nome": "Reserva", "inicial": 250000, "taxa": "10", "tipo": "anual"}


@pytest.mark.parametrize("extra", [{"taxa": "abc"}, {"taxa": "-1"}, {"periodo": "0"}, {"periodo": "61"},
                                   {"inicial": "-5"}, {"origem": "999"}])
def test_entradas_invalidas(con, extra):
    with pytest.raises(ErroUsuario):
        ap.simular_investimento(con, {}, corpo(**extra))
