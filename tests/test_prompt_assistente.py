"""Texto do assistente de lançamentos: cartão e categorias do app (dados fictícios)."""
import pytest

from app import api_prompt, categorias, prompt_assistente
from app.api import ErroUsuario


@pytest.fixture
def cartao(con):
    return con.execute("INSERT INTO cartoes (nome, dia_fechamento, dia_vencimento, fonte) "
                       "VALUES ('Cartao Alfa', 3, 10, 'importacao')").lastrowid


def test_texto_traz_cartao_dias_e_categorias(con, cartao):
    categorias.criar(con, "Mercado")
    categorias.criar(con, "Lazer")
    r = prompt_assistente.gerar(con, cartao)
    assert "Cartao Alfa" in r["texto"] and "dia 3 e vence no dia 10" in r["texto"]
    assert "- Lazer\n- Mercado" in r["texto"] and r["categorias"] == ["Lazer", "Mercado"]
    assert "@" not in r["texto"]  # nenhum marcador ficou sem preencher


def test_criar_ou_renomear_categoria_muda_o_texto(con, cartao):
    cid = categorias.criar(con, "Mercado")
    assert "- Mercado" in prompt_assistente.gerar(con, cartao)["texto"]
    categorias.renomear(con, cid, "Supermercado")
    texto = prompt_assistente.gerar(con, cartao)["texto"]
    assert "- Supermercado" in texto and "- Mercado\n" not in texto


def test_aviso_de_categorias_mudaram_depois_da_copia(con, cartao):
    categorias.criar(con, "Mercado")
    assert prompt_assistente.gerar(con, cartao)["mudou"] is False      # nunca copiou: nada a avisar
    api_prompt.prompt_copiado(con, {}, {})
    assert prompt_assistente.gerar(con, cartao)["mudou"] is False
    categorias.criar(con, "Lazer")
    assert prompt_assistente.gerar(con, cartao)["mudou"] is True
    api_prompt.prompt_copiado(con, {}, {})
    assert prompt_assistente.gerar(con, cartao)["mudou"] is False


def test_sem_categorias_e_cartao_sem_dias(con):
    cid = con.execute("INSERT INTO cartoes (nome, fonte) VALUES ('Cartao Beta', 'importacao')").lastrowid
    texto = api_prompt.ver_prompt(con, {"cartao_id": str(cid)}, None)["texto"]
    assert "nenhuma categoria cadastrada" in texto and "[DIA DO FECHAMENTO]" in texto


def test_cartao_inexistente(con):
    with pytest.raises(ErroUsuario):
        api_prompt.ver_prompt(con, {"cartao_id": "999"}, None)
