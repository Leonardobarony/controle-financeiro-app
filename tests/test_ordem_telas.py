"""Ordem alfabética nas telas fora do Orçamento: Estilo de vida, revisão da importação e Receitas."""
from app import api, mes as m, painel
from tests.test_orcamento import novo_item

NOMES = ("zebra", "Outros", "Água", "beta")
ESPERADA = ["Água", "beta", "zebra", "Outros"]


def criar(con, grupo, **extra):
    for nome in NOMES:
        novo_item(con, nome, grupo, ["10"] * 12, **extra)


def test_estilo_de_vida_em_ordem_alfabetica(con):
    criar(con, "estilo_vida")
    assert [i["nome"] for i in painel.estilo_de_vida(con, 2030, 3)["itens"]] == ESPERADA


def test_ligacao_de_categorias_ativos_primeiro_e_em_ordem_alfabetica(con):
    criar(con, "estilo_vida")
    novo_item(con, "Antigo", "estilo_vida", ativo=False)
    assert [i["nome"] for i in painel.ligacoes(con)["itens"]] == ESPERADA + ["Antigo"]


def test_revisao_da_importacao_por_grupo_e_nome(con):
    criar(con, "essencial")
    novo_item(con, "Renda", "receitas")
    assert [i["nome"] for i in api.revisao(con, {}, None)["itens"]] == ["Renda"] + ESPERADA


def test_receitas_do_semanal_por_data_e_depois_por_nome(con):
    criar(con, "receitas", dia_vencimento=10)
    novo_item(con, "Primeira", "receitas", ["10"] * 12, dia_vencimento=2)
    novo_item(con, "Sem dia", "receitas", ["10"] * 12)
    nomes = [r["nome"] for r in m.ver_mes(con, 2030, 3)["receitas"]]
    # como nas Contas: no mesmo dia vale só o nome ("Outros" não vai para o fim)
    assert nomes == ["Primeira", "Água", "beta", "Outros", "zebra", "Sem dia"]
