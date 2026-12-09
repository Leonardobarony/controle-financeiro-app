"""Excluir cartão: apaga faturas e compras, com backup antes; bloqueia se um item ainda o usa."""
import pytest

from app import api, backup
from app import mes as m
from app.api import ErroUsuario
from tests.test_orcamento import novo_item


@pytest.fixture
def cartao(con):
    cid = con.execute("INSERT INTO cartoes (nome, fonte) VALUES ('Cartao Velho', 'importacao')").lastrowid
    fid = con.execute("INSERT INTO faturas (cartao_id, ano, mes, total_cents, fonte) "
                      "VALUES (?, 2030, 3, 1000, 'importacao')", (cid,)).lastrowid
    con.execute("INSERT INTO compras (fatura_id, cartao_id, data, descricao, valor_cents, origem_id) "
                "VALUES (?, ?, '2030-03-01', 'Teste', 1000, 'x')", (fid, cid))
    m.atualizar_cartao(con, cid, 2030, 3, "pago", "2030-03-05", None)
    con.execute("INSERT INTO config (chave, valor) VALUES (?, 'Banco')", (f"perfil_cartao:{cid}",))
    return cid


def contar(con, tabela):
    return con.execute(f"SELECT COUNT(*) FROM {tabela}").fetchone()[0]


def test_uso_mostra_o_que_sera_apagado(con, cartao):
    assert api.uso_cartao(con, {"id": str(cartao)}, None) == \
        {"nome": "Cartao Velho", "itens": [], "faturas": 1, "compras": 1}


def test_excluir_apaga_tudo_do_cartao_e_faz_backup(con, cartao):
    outro = con.execute("INSERT INTO cartoes (nome) VALUES ('Fica')").lastrowid
    cartoes = api.excluir_cartao(con, {}, {"id": cartao})
    assert [c["id"] for c in cartoes] == [outro]
    assert [contar(con, t) for t in ("faturas", "compras", "cartoes_mes")] == [0, 0, 0]
    assert not con.execute("SELECT 1 FROM config WHERE chave LIKE 'perfil_cartao:%'").fetchone()
    assert list(backup.pasta_backups().glob("antes_de_excluir_*.db"))


@pytest.mark.parametrize("ligacao", ["forma_pagamento", "valor_da_fatura"])
def test_item_que_usa_o_cartao_bloqueia(con, cartao, ligacao):
    extra = {"forma_pagamento": "cartao", "cartao_id": cartao}
    if ligacao == "valor_da_fatura":
        extra["valor_de_fatura_cartao_id"] = cartao
    novo_item(con, "Mercado", "estilo_vida", **extra)
    assert api.uso_cartao(con, {"id": cartao}, None)["itens"] == ["Mercado"]
    with pytest.raises(ErroUsuario) as e:
        api.excluir_cartao(con, {}, {"id": cartao})
    assert "Mercado" in str(e.value)
    assert contar(con, "cartoes") == 1 and contar(con, "compras") == 1


def test_cartao_inexistente(con):
    with pytest.raises(ErroUsuario):
        api.excluir_cartao(con, {}, {"id": 99})
    with pytest.raises(ErroUsuario):
        api.excluir_cartao(con, {}, {})
