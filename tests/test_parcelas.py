"""Página Parcelas: o que já está comprometido nas próximas faturas."""
from datetime import date

import pytest

from app import mes as m
from app import parcelas

HOJE = date(2030, 3, 15)


def novo_cartao(con, nome, ativo=1):
    return con.execute("INSERT INTO cartoes (nome, fonte, ativo) VALUES (?, 'importacao', ?)", (nome, ativo)).lastrowid


def compra(con, cartao, mes, descricao, valor, parcela, origem):
    con.execute("INSERT INTO faturas (cartao_id, ano, mes, total_cents, fonte) VALUES (?, 2030, ?, 0, 'importacao') "
                "ON CONFLICT (cartao_id, ano, mes) DO NOTHING", (cartao, mes))
    fid = con.execute("SELECT id FROM faturas WHERE cartao_id = ? AND mes = ?", (cartao, mes)).fetchone()[0]
    con.execute("INSERT INTO compras (fatura_id, cartao_id, data, descricao, valor_cents, parcela, origem_id) "
                "VALUES (?, ?, '2030-01-02', ?, ?, ?, ?)", (fid, cartao, descricao, valor, parcela, origem))


def serie(con, cartao, descricao, valor, de, primeiro_mes, ident):
    for n in range(1, de + 1):
        compra(con, cartao, primeiro_mes + n - 1, descricao, valor, f"{n}/{de}", f"man:{ident}:{n}")


@pytest.fixture
def cartao(con):
    return novo_cartao(con, "Cartao A")


def test_uma_linha_por_parcelamento_a_partir_do_mes_atual(con, cartao):
    serie(con, cartao, "Geladeira", 400, 5, 2, "g")   # fevereiro a junho
    serie(con, cartao, "Curso", 200, 2, 3, "c")       # março e abril
    r = parcelas.resumo(con, HOJE)
    assert r["compras"] == [
        {"descricao": "Curso", "cartao": "Cartao A", "atual": 1, "de": 2, "valor_cents": 200, "falta_cents": 400,
         "ano_fim": 2030, "mes_fim": 4, "incompleta": False},
        {"descricao": "Geladeira", "cartao": "Cartao A", "atual": 2, "de": 5, "valor_cents": 400, "falta_cents": 1600,
         "ano_fim": 2030, "mes_fim": 6, "incompleta": False}]
    assert [(x["mes"], x["parcelas"], x["total"]) for x in r["meses"]] == [(3, 600, 600), (4, 600, 600), (5, 400, 400), (6, 400, 400)]


def test_fatura_marcada_como_paga_nao_conta(con, cartao):
    serie(con, cartao, "Curso", 200, 2, 3, "c")
    m.atualizar_cartao(con, cartao, 2030, 3, "pago", "2030-03-10", 200)
    r = parcelas.resumo(con, HOJE)
    assert (r["compras"][0]["atual"], r["compras"][0]["falta_cents"]) == (2, 200)
    assert [x["parcelas"] for x in r["meses"]] == [0, 200]


def test_despesa_fixa_so_na_linha_do_mes_e_cartao_desativado_entra(con, cartao):
    velho = novo_cartao(con, "Cartao Velho", ativo=0)
    serie(con, velho, "Sofa", 300, 2, 3, "s")
    for mes in (3, 4, 9):
        compra(con, cartao, mes, "Streaming", 50, "fixa", f"man:f:{mes}")
    r = parcelas.resumo(con, HOJE)
    assert [c["descricao"] for c in r["compras"]] == ["Sofa"]
    assert [(x["mes"], x["fixas"], x["total"]) for x in r["meses"]] == [(3, 50, 350), (4, 50, 350)]


def test_parcelas_nao_lancadas_marcam_a_linha_e_iguais_nao_se_misturam(con, cartao):
    compra(con, cartao, 3, "Tenis", 100, "3/10", "imp:aaa")
    compra(con, cartao, 3, "Tenis", 100, "3/10", "imp:bbb")
    r = parcelas.resumo(con, HOJE)
    assert [(c["atual"], c["falta_cents"], c["incompleta"]) for c in r["compras"]] == [(3, 100, True)] * 2


def test_sem_parcelas_nao_ha_meses(con, cartao):
    compra(con, cartao, 3, "Streaming", 50, "fixa", "man:f:1")
    r = parcelas.resumo(con, HOJE)
    assert (r["meses"], r["compras"]) == ([], [])


def test_filtro_por_cartao(con, cartao):
    outro = novo_cartao(con, "Cartao B")
    serie(con, cartao, "Curso", 200, 2, 3, "c")     # março e abril
    serie(con, outro, "Sofa", 300, 4, 3, "s")       # março a junho
    compra(con, outro, 3, "Streaming", 50, "fixa", "man:f:3")
    todos = parcelas.resumo(con, HOJE)
    assert todos["cartoes"] == [{"id": cartao, "nome": "Cartao A"}, {"id": outro, "nome": "Cartao B"}]
    assert [c["descricao"] for c in todos["compras"]] == ["Curso", "Sofa"]
    r = parcelas.resumo(con, HOJE, cartao)
    assert [c["descricao"] for c in r["compras"]] == ["Curso"]
    assert [(x["mes"], x["total"]) for x in r["meses"]] == [(3, 200), (4, 200)]  # acaba na última dele
    assert r["cartoes"] == todos["cartoes"]  # o filtro continua oferecendo os dois
