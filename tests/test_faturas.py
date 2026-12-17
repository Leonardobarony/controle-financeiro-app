"""Mês da fatura, compras da fatura e o cartão no Controle Semanal (dados fictícios)."""
from datetime import date

import pytest

from app import api_importar_fatura  # noqa: F401  (registra as rotas)
from app import faturas, mes as m
from app.api import ROTAS, ErroUsuario
from tests.test_orcamento import novo_item


@pytest.mark.parametrize("compra, fech, venc, esperado", [
    (date(2030, 3, 2), 3, 10, (2030, 3)),    # antes do fechamento: vence no mesmo mês
    (date(2030, 3, 3), 3, 10, (2030, 3)),    # no dia do fechamento ainda entra
    (date(2030, 3, 4), 3, 10, (2030, 4)),    # depois do fechamento: próxima
    (date(2030, 3, 6), 6, 12, (2030, 3)),
    (date(2030, 3, 7), 6, 12, (2030, 4)),
    (date(2030, 3, 20), 25, 5, (2030, 4)),   # vencimento antes do fechamento: mês seguinte
    (date(2030, 3, 26), 25, 5, (2030, 5)),
    (date(2030, 12, 10), 3, 10, (2031, 1)),  # virada de ano
    (date(2030, 2, 28), 30, 8, (2030, 3)),   # fechamento 30 em fevereiro = último dia
])
def test_mes_da_fatura(compra, fech, venc, esperado):
    assert faturas.mes_da_fatura(compra, fech, venc) == esperado


@pytest.fixture
def cartoes(con):
    a = con.execute("INSERT INTO cartoes (nome, dia_fechamento, dia_vencimento, fonte) "
                    "VALUES ('Cartao Alfa', 3, 10, 'importacao')").lastrowid
    c = con.execute("INSERT INTO cartoes (nome, fonte) VALUES ('Cartao Sem Fatura', 'importacao')").lastrowid
    novo_item(con, "Renda", "receitas", ["1000"] * 12, dia_vencimento=5)
    novo_item(con, "Mercado", "estilo_vida", ["300"] * 12, forma_pagamento="cartao", cartao_id=a)
    fid = con.execute("INSERT INTO faturas (cartao_id, ano, mes, vencimento, fechamento, total_cents, fonte) "
                      "VALUES (?, 2030, 3, '2030-03-10', '2030-03-03', 35000, 'importacao')", (a,)).lastrowid
    for i, (d, desc, v, par, cat) in enumerate([("2030-02-10", "Mercado X", 20000, None, "Mercado"),
                                                 ("2030-02-15", "Loja Y", 18000, "2/3", "Compras"),
                                                 ("2030-02-20", "Estorno", -3000, None, "Compras")]):
        con.execute("INSERT INTO compras (fatura_id, cartao_id, data, descricao, valor_cents, parcela, categoria, origem_id) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (fid, a, d, desc, v, par, cat, f"t{i}"))
    return {"alfa": a, "sem": c}


def test_compras_da_fatura_por_categoria(con, cartoes):
    det = faturas.compras_da_fatura(con, cartoes["alfa"], 2030, 3)
    assert det["fatura"]["total_cents"] == 35000
    assert {g["categoria"]: g["total"] for g in det["categorias"]} == {"Mercado": 20000, "Compras": 15000}
    loja = next(c for g in det["categorias"] for c in g["compras"] if c["descricao"] == "Loja Y")
    assert loja["parcela"] == "2/3"
    assert faturas.compras_da_fatura(con, cartoes["alfa"], 2030, 4) == {"fatura": None, "categorias": []}


def test_realizado_e_previa_no_controle_semanal(con, cartoes):
    v = m.ver_mes(con, 2030, 3)
    alfa = next(c for c in v["cartoes"] if c["nome"] == "Cartao Alfa")
    assert (alfa["orcado"], alfa["realizado"], alfa["diferenca"]) == (30000, 35000, 5000)
    assert alfa["diferenca_pct"] == 16.7
    assert alfa["efetivo"] == 35000                # com fatura, o realizado substitui o orçado
    sem = next(c for c in v["cartoes"] if c["nome"] == "Cartao Sem Fatura")
    assert sem["realizado"] is None and sem["efetivo"] == 0


def test_fatura_fechada():
    assert m.fatura_fechada("2030-03-03", date(2030, 3, 3)) is False
    assert m.fatura_fechada("2030-03-03", date(2030, 3, 4)) is True
    assert m.fatura_fechada(None, date(2030, 3, 4)) is False


def test_migracao_tira_o_organizze_dos_cartoes_e_faturas(tmp_path):
    from app import db
    con = db.conectar(tmp_path / "m.db")
    con.execute("PRAGMA user_version = 12")  # o banco como estava antes de a migração 13 existir
    con.execute("CREATE TABLE IF NOT EXISTS categoria_item (categoria TEXT PRIMARY KEY, item_id INTEGER, ignorar INTEGER NOT NULL DEFAULT 0, categoria_id INTEGER)")
    con.execute("INSERT INTO cartoes (nome, fonte, organizze_id) VALUES ('Cartao Alfa', 'organizze', 101)")
    con.execute("INSERT INTO faturas (cartao_id, ano, mes, total_cents, fonte) VALUES (1, 2030, 3, 100, 'organizze')")
    con.execute("INSERT INTO config (chave, valor) VALUES ('organizze_ultima', '2030-03-02T10:00:00')")
    con.close()
    con = db.conectar(tmp_path / "m.db")
    assert con.execute("SELECT fonte, organizze_id FROM cartoes").fetchone()[:] == ("importacao", None)
    assert con.execute("SELECT fonte, total_cents FROM faturas").fetchone()[:] == ("importacao", 100)
    assert con.execute("SELECT COUNT(*) FROM config WHERE chave = 'organizze_ultima'").fetchone()[0] == 0


def test_rota_das_compras_da_fatura(con, cartoes):
    """O clique no nome do cartão, no Controle Semanal, chama GET /api/fatura."""
    ver = ROTAS[("GET", "/api/fatura")]
    det = ver(con, {"cartao_id": str(cartoes["alfa"]), "ano": "2030", "mes": "3"}, None)
    assert det["fatura"]["total_cents"] == 35000
    assert [g["categoria"] for g in det["categorias"]] == ["Mercado", "Compras"]
    with pytest.raises(ErroUsuario):
        ver(con, {"cartao_id": str(cartoes["alfa"]), "ano": "2030", "mes": "13"}, None)
