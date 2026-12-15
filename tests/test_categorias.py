"""Categorias próprias: criar, renomear, excluir, ligar itens e levar a categoria na planilha modelo."""
import pytest

from app import api_categorias as ac
from app import categorias, modelo_planilha as mp
from app.api import ErroUsuario
from app.db import conectar
from app.importar_planilha import importar
from tests.test_orcamento import novo_item


def _cat(con, item_id):
    return categorias.nome_do_item(con, item_id)


def test_criar_renomear_listar_em_ordem_sem_acento(con):
    categorias.criar(con, "  Mercado ")
    categorias.criar(con, "Água e luz")
    categorias.criar(con, "lazer")
    assert [c["nome"] for c in categorias.listar(con)] == ["Água e luz", "lazer", "Mercado"]
    cid = categorias.listar(con)[2]["id"]
    categorias.renomear(con, cid, "Supermercado")
    assert "Supermercado" in [c["nome"] for c in categorias.listar(con)]


def test_nome_vazio_repetido_e_reservado(con):
    categorias.criar(con, "Mercado")
    for ruim in ("", "   ", "mercado", "MERCADO", "Sem categoria", "sem  categoria", "x" * 41):
        with pytest.raises(ValueError):
            categorias.criar(con, ruim)
    outra = categorias.criar(con, "Lazer")
    with pytest.raises(ValueError):
        categorias.renomear(con, outra, "mercado")
    categorias.renomear(con, outra, "LAZER")  # mesmo nome, outra grafia da própria categoria


def test_ligar_item_no_salvar_e_manter_ao_editar_sem_o_campo(con):
    cid = categorias.criar(con, "Mercado")
    item = novo_item(con, "Feira", "estilo_vida", ["100"], categoria_id=cid)
    assert _cat(con, item) == "Mercado"
    from app import api_orcamento as ao
    ao.salvar_item(con, {}, {"id": item, "nome": "Feira livre", "grupo": "estilo_vida"})
    assert _cat(con, item) == "Mercado"  # sem o campo, a categoria não muda
    ao.salvar_item(con, {}, {"id": item, "nome": "Feira livre", "grupo": "estilo_vida", "categoria_id": None})
    assert _cat(con, item) == "Sem categoria"
    with pytest.raises(ErroUsuario):
        ao.salvar_item(con, {}, {"id": item, "nome": "Feira livre", "grupo": "estilo_vida", "categoria_id": 999})


def test_excluir_categoria_solta_os_itens_sem_perder_o_orcamento(con):
    cid = categorias.criar(con, "Mercado")
    a = novo_item(con, "Feira", "estilo_vida", ["100"] * 12, categoria_id=cid)
    b = novo_item(con, "Padaria", "estilo_vida", ["50"] * 12, categoria_id=cid)
    assert categorias.listar(con)[0]["itens"] == 2
    assert categorias.excluir(con, cid) == 2
    assert categorias.listar(con) == []
    assert _cat(con, a) == _cat(con, b) == "Sem categoria"
    assert con.execute("SELECT COUNT(*) FROM orcamento").fetchone()[0] == 24


def test_rotas_devolvem_erro_de_usuario(con):
    ac.salvar_categoria(con, {}, {"nome": "Mercado"})
    with pytest.raises(ErroUsuario):
        ac.salvar_categoria(con, {}, {"nome": "mercado"})
    with pytest.raises(ErroUsuario):
        ac.excluir_categoria(con, {}, {"id": 999})


def test_migracao_12_nao_mexe_nos_itens_antigos(tmp_path):
    con = conectar(tmp_path / "antigo.db")
    try:
        con.execute("PRAGMA user_version = 11")  # o que já existia continua valendo
        con.execute("INSERT INTO itens (nome, grupo) VALUES ('Aluguel', 'essencial')")
        assert con.execute("SELECT categoria_id FROM itens").fetchone()[0] is None
    finally:
        con.close()


def test_planilha_modelo_leva_e_cria_a_categoria(con, tmp_path):
    cid = categorias.criar(con, "Mercado")
    novo_item(con, "Feira", "estilo_vida", ["100"] * 12, categoria_id=cid)
    novo_item(con, "Aluguel", "essencial", ["300"] * 12)
    arq = mp.exportar(con, 2030, False, tmp_path / "modelo.xlsx")
    novo = conectar(tmp_path / "novo.db")
    try:
        importar(novo, arq)
        assert {r["nome"]: r["categoria"] for r in novo.execute(
            "SELECT i.nome, c.nome categoria FROM itens i LEFT JOIN categorias c ON c.id = i.categoria_id")} == {
            "Feira": "Mercado", "Aluguel": None}
        importar(novo, arq)  # importar de novo não duplica a categoria
        assert [c["nome"] for c in categorias.listar(novo)] == ["Mercado"]
    finally:
        novo.close()
