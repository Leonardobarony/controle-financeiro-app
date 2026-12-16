"""Página Investimentos: simulação de juros compostos, livre ou a partir do orçamento."""
from datetime import date

import pytest

from app import api_painel as ap
from app import investimentos as inv
from app import mes as m
from app import orcamento as orc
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


def item_salvo(con, iid):
    return next(i for i in inv.listar(con, HOJE) if i["id"] == iid)


def meta(con, iid, **extra):
    ap.salvar_meta(con, {}, {"id": iid, "meta": "", "prazo": "", "saldo": "0", "taxa": "", "tipo": "anual", **extra})
    return item_salvo(con, iid)


def pagar(con, iid, mes_, status="pago"):
    m.ver_mes(con, 2030, mes_)
    for r in con.execute("SELECT id FROM contas_mes WHERE item_id = ? AND ano = 2030 AND mes = ?", (iid, mes_)).fetchall():
        m.atualizar_linha(con, r["id"], status, None, None)


def test_simular_guarda_a_taxa_mas_nao_o_valor_inicial(con):
    iid = novo_item(con, "Reserva", "investimentos", ["100"] * 12)
    assert ap.simular_investimento(con, {}, corpo())["final"] == 1387616
    assert item_salvo(con, iid)["taxa"] is None
    r = ap.simular_investimento(con, {}, corpo(origem=str(iid), inicial="2.500,00", taxa="10"))
    assert r["linhas"][0]["ano"] == 2030 and r["linhas"][0]["aporte"] == 10000
    assert (item_salvo(con, iid)["taxa"], item_salvo(con, iid)["guardado"]) == ("10", 0)


def test_ja_guardado_soma_so_o_pago_depois_do_saldo_informado(con):
    iid = novo_item(con, "Reserva", "investimentos", ["100"] * 12)
    pagar(con, iid, 1)
    assert meta(con, iid, saldo="1.000,00")["guardado"] == 100000
    pagar(con, iid, 2)
    assert item_salvo(con, iid)["guardado"] == 110000
    pagar(con, iid, 2, "a_pagar")
    assert item_salvo(con, iid)["guardado"] == 100000


def test_aporte_pago_no_mes_nao_entra_de_novo_na_previsao(con):
    iid = novo_item(con, "Reserva", "investimentos", ["100"] * 12)
    pagar(con, iid, 3)
    assert [a[2] for a in inv.aportes_do_orcamento(con, iid, 2, HOJE)[0]] == [0, 10000]


def test_situacao_da_meta(con):
    iid = novo_item(con, "Reserva", "investimentos", ["100"] * 12)
    x = meta(con, iid, meta="1.000,00")
    assert (x["situacao"], x["previsao"]) == ("sem_prazo", "2030-12")
    assert meta(con, iid, meta="1.000,00", prazo="2030-12")["situacao"] == "no_caminho"
    x = meta(con, iid, meta="1.000,00", prazo="2030-07")  # mar..jul = 5 aportes, faltam 500
    assert (x["situacao"], x["extra"]) == ("faltam", 10000)
    assert meta(con, iid, meta="1.000,00", prazo="2030-02")["situacao"] == "vencido"
    assert meta(con, iid, meta="1.000,00", saldo="1.000,00")["situacao"] == "atingida"
    assert meta(con, iid, meta="999.999.999,00")["situacao"] == "nao_alcanca"
    assert meta(con, iid)["situacao"] == "sem_meta"


def test_extra_por_mes_considera_os_juros(con):
    iid = novo_item(con, "Reserva", "investimentos", ["0"] * 12)
    x = meta(con, iid, meta="1.000,00", prazo="2030-04", taxa="1", tipo="mensal")
    assert x["extra"] == 49752  # 2 aportes: 1000 / 2,01, arredondado para cima


def test_valor_inicial_antigo_vira_saldo_e_excluir_item_apaga_a_meta(con):
    iid = novo_item(con, "Reserva", "investimentos", ["100"] * 12)
    con.execute("INSERT INTO config (chave, valor) VALUES (?, ?)",
                (f"simulacao:{iid}", '{"inicial": 7000, "taxa": "5", "tipo": "anual"}'))
    assert item_salvo(con, iid)["guardado"] == 7000
    orc.excluir_item(con, iid)
    assert con.execute("SELECT COUNT(*) FROM config WHERE chave LIKE 'simulacao:%'").fetchone()[0] == 0


@pytest.mark.parametrize("extra", [{"meta": "-1"}, {"saldo": "abc"}, {"prazo": "2030-13"}, {"taxa": "x"}, {"id": 999}])
def test_meta_invalida(con, extra):
    iid = novo_item(con, "Reserva", "investimentos", ["100"] * 12)
    with pytest.raises(ErroUsuario):
        ap.salvar_meta(con, {}, {"id": iid, "meta": "10", "prazo": "", "saldo": "0", "taxa": "", "tipo": "anual", **extra})


@pytest.mark.parametrize("extra", [{"taxa": "abc"}, {"taxa": "-1"}, {"periodo": "0"}, {"periodo": "61"},
                                   {"inicial": "-5"}, {"origem": "999"}])
def test_entradas_invalidas(con, extra):
    with pytest.raises(ErroUsuario):
        ap.simular_investimento(con, {}, corpo(**extra))


def test_comparativo_por_investimento_usa_guardado_taxa_e_aportes_de_cada_um(con):
    a = novo_item(con, "Reserva", "investimentos", ["100"] * 12)
    novo_item(con, "Previdencia", "investimentos", ["50"] * 12)
    meta(con, a, saldo="1.000,00", taxa="1", tipo="mensal")
    r = inv.comparar(con, 2, HOJE)
    assert [(x["nome"], x["guardado"], x["taxa"], x["investido"], x["juros"], x["final"]) for x in r["itens"]] == [
        ("Previdencia", 0, None, 10000, 0, 10000), ("Reserva", 100000, "1", 120000, 2110, 122110)]
    assert r["total"] == {"guardado": 100000, "investido": 130000, "juros": 2110, "final": 132110}
    assert r["repetido"] is None


@pytest.mark.parametrize("periodo", ["0", "61", "abc"])
def test_comparativo_periodo_invalido(con, periodo):
    novo_item(con, "Reserva", "investimentos", ["100"] * 12)
    with pytest.raises(ErroUsuario):
        ap.comparar_investimentos(con, {"periodo": periodo, "unidade": "anos"}, None)
