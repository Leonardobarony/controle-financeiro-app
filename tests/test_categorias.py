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


def test_listar_traz_os_itens_de_cada_categoria(con):
    cid = categorias.criar(con, "Mercado")
    novo_item(con, "Padaria", "estilo_vida", categoria_id=cid)
    novo_item(con, "Feira", "essencial", categoria_id=cid)
    assert categorias.listar(con)[0]["itens"] == 2
    assert [(i["nome"], i["grupo"], i["desativado"]) for i in categorias.listar(con)[0]["lista"]] == [
        ("Feira", "Essencial", False), ("Padaria", "Estilo de Vida", False)]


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


# ---------------------------------------------------------------- categoria da compra = nome da categoria do app
def _compra(con, categoria):
    cid = con.execute("INSERT INTO cartoes (nome, fonte) VALUES ('Cartao Alfa', 'importacao')").lastrowid
    fid = con.execute("INSERT INTO faturas (cartao_id, ano, mes, total_cents, fonte) VALUES (?, 2030, 3, 100, 'importacao')",
                      (cid,)).lastrowid
    con.execute("INSERT INTO compras (fatura_id, cartao_id, data, descricao, valor_cents, categoria, origem_id) "
                "VALUES (?, ?, '2030-03-01', 'X', 100, ?, 'o1')", (fid, cid, categoria))
    con.execute("INSERT INTO despesas_fixas (cartao_id, serie, chave, descricao, valor_cents, categoria, dia, deslocamento, "
                "inicio, ultimo) VALUES (?, 's', 'c', 'X', 100, ?, 1, 0, '2030-03', '2030-03')", (cid, categoria))


def test_renomear_categoria_atualiza_compras_e_fixas(con):
    cid = categorias.criar(con, "Mercado")
    _compra(con, "Mercado")
    categorias.renomear(con, cid, "Supermercado")
    assert con.execute("SELECT categoria FROM compras").fetchone()[0] == "Supermercado"
    assert con.execute("SELECT categoria FROM despesas_fixas").fetchone()[0] == "Supermercado"


def test_excluir_categoria_zera_a_das_compras(con):
    cid = categorias.criar(con, "Mercado")
    _compra(con, "Mercado")
    categorias.excluir(con, cid)
    assert con.execute("SELECT categoria FROM compras").fetchone()[0] is None
    assert con.execute("SELECT categoria FROM despesas_fixas").fetchone()[0] is None


def test_resolver_ignora_acento_e_caixa(con):
    categorias.criar(con, "Saúde")
    assert categorias.resolver(con, " saude ") == "Saúde"
    assert categorias.resolver(con, "Outra") is None and categorias.resolver(con, "") is None


def test_migracao_14_aplica_o_de_para_nas_compras(tmp_path):
    from app import db
    con = db.conectar(tmp_path / "m.db")
    con.execute("PRAGMA user_version = 13")
    con.execute("CREATE TABLE categoria_item (categoria TEXT PRIMARY KEY, item_id INTEGER, ignorar INTEGER NOT NULL DEFAULT 0, "
                "categoria_id INTEGER)")
    cid = categorias.criar(con, "Casa")
    con.execute("INSERT INTO categoria_item (categoria, categoria_id) VALUES ('Moradia', ?)", (cid,))
    con.execute("INSERT INTO categoria_item (categoria, ignorar) VALUES ('Tarifa', 1)")
    for i, cat in enumerate(("Moradia", "Tarifa", "Sem ligacao", "Casa")):
        _compra_simples(con, i, cat)
    con.close()
    con = db.conectar(tmp_path / "m.db")
    assert [r[0] for r in con.execute("SELECT categoria FROM compras ORDER BY id")] == ["Casa", None, None, "Casa"]
    assert con.execute("SELECT COUNT(*) FROM sqlite_master WHERE name = 'categoria_item'").fetchone()[0] == 0


def _compra_simples(con, i, categoria):
    if i == 0:
        con.execute("INSERT INTO cartoes (nome, fonte) VALUES ('Cartao Alfa', 'importacao')")
        con.execute("INSERT INTO faturas (cartao_id, ano, mes, total_cents, fonte) VALUES (1, 2030, 3, 100, 'importacao')")
    con.execute("INSERT INTO compras (fatura_id, cartao_id, data, descricao, valor_cents, categoria, origem_id) "
                "VALUES (1, 1, '2030-03-01', 'X', 100, ?, ?)", (categoria, f"o{i}"))
