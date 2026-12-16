"""Categoria sugerida pela descrição da compra."""
import base64
from datetime import datetime

import pytest

from app import api_importar_fatura as api
from app import categorias, fatura_modelo
from app import importar_fatura as imp

MAPA = {"col_data": "Data", "col_descricao": "Descricao", "col_valor": "Valor", "col_categoria": "Categoria"}


@pytest.fixture
def cartao(con):
    for nome in ("Mercado", "Lazer", "Casa"):
        categorias.criar(con, nome)
    cid = con.execute("INSERT INTO cartoes (nome, fonte, dia_fechamento, dia_vencimento) "
                      "VALUES ('Cartao T', 'importacao', 3, 10)").lastrowid
    return con.execute("SELECT * FROM cartoes WHERE id = ?", (cid,)).fetchone()


def linhas(*compras):
    """compras = (descricao, categoria no arquivo)."""
    tabela = {"cabecalho": ["Data", "Descricao", "Valor", "Categoria"],
              "linhas": [["05/03/2030", d, "10,00", c] for d, c in compras]}
    return imp.interpretar(tabela, MAPA, 2030, 3)


def historico(con, cartao, descricao, categoria, data="2030-01-05"):
    imp._gravar_compra(con, cartao, 2030, 1, {"data": data, "descricao": descricao, "valor_cents": 500,
                                              "categoria": categoria}, None, f"man:{descricao}:{data}")


def cats_de(p):
    return [(l["categoria"], l["sugerida"]) for l in p["linhas"]]


def gravadas(con):
    return [r[0] for r in con.execute("SELECT categoria FROM compras WHERE origem_id LIKE 'imp:%' ORDER BY descricao")]


def test_sugere_a_categoria_da_compra_mais_recente(con, cartao):
    historico(con, cartao, "Padaria Sol", "Lazer", "2030-01-02")
    historico(con, cartao, "PADARIA SOL", "Mercado", "2030-01-20")
    p = imp.previa(con, cartao["id"], 2030, 3, linhas(("padaria  sól", ""), ("Loja Nova", "")), set())
    assert cats_de(p) == [("Mercado", True), (None, False)]


def test_parcela_na_descricao_nao_conta_e_descricao_vazia_nao_casa(con, cartao):
    historico(con, cartao, "Loja", "Casa")
    historico(con, cartao, "***", "Lazer")
    assert imp.sugerir(con, "LOJA 2/3") == "Casa"
    assert imp.sugerir(con, "---") is None


def test_historico_vence_o_arquivo_do_banco_e_a_escolha_vence_tudo(con, cartao):
    historico(con, cartao, "Padaria", "Mercado")
    arquivo = [("Padaria", "Lazer"), ("Cinema", "Lazer")]
    p = imp.previa(con, cartao["id"], 2030, 3, linhas(*arquivo), set())
    assert cats_de(p) == [("Mercado", True), ("Lazer", False)]
    p = imp.previa(con, cartao["id"], 2030, 3, linhas(*arquivo), set(), categorias={0: "casa"})
    assert cats_de(p) == [("Casa", False), ("Lazer", False)]


def test_escolha_vale_para_as_linhas_iguais_que_nao_foram_mexidas(con, cartao):
    arquivo = [("Feira", ""), ("Feira", ""), ("Feira", "")]
    imp.confirmar(con, cartao["id"], 2030, 3, linhas(*arquivo), set(), categorias={0: "Mercado", 2: ""})
    assert gravadas(con) == ["Mercado", "Mercado", None]


def test_nenhuma_grava_sem_categoria_e_reimportar_nao_duplica(con, cartao):
    historico(con, cartao, "Padaria", "Mercado")
    imp.confirmar(con, cartao["id"], 2030, 3, linhas(("Padaria", "")), set(), categorias={0: ""})
    assert gravadas(con) == [None]
    r = imp.confirmar(con, cartao["id"], 2030, 3, linhas(("Padaria", "")), set(), categorias={0: "Casa"})
    assert (r["novas"], gravadas(con)) == (0, [None])


def test_escolha_que_nao_existe_nao_grava_nada(con, cartao):
    with pytest.raises(imp.ErroArquivo):
        imp.confirmar(con, cartao["id"], 2030, 3, linhas(("Feira", "")), set(), categorias={0: "Inventada"})
    assert gravadas(con) == []


def test_parcelas_seguintes_herdam(con, cartao):
    historico(con, cartao, "Loja", "Casa")
    imp.confirmar(con, cartao["id"], 2030, 3, linhas(("Loja 1/3", "")), set())
    assert [r[0] for r in con.execute("SELECT categoria FROM compras WHERE data = '2030-03-05'")] == ["Casa"] * 3


def modelo(*compras):
    """compras = (descricao, categoria na planilha)."""
    return {"antigo": False, "cartao": "Cartao T",
            "linhas": [(n, [None, datetime(2030, 3, 2), d, 1, c, 10]) for n, (d, c) in enumerate(compras, start=2)]}


def test_no_modelo_a_planilha_vence_o_historico(con, cartao):
    historico(con, cartao, "Padaria", "Mercado")
    m = modelo(("Padaria", "Lazer"), ("Padaria", None))
    assert cats_de(fatura_modelo.previa(con, cartao, m, set())) == [("Lazer", False), ("Mercado", True)]
    fatura_modelo.confirmar(con, cartao, m, set(), categorias={3: "Casa"})
    assert sorted(r[0] for r in con.execute("SELECT categoria FROM compras WHERE data = '2030-03-02'")) == ["Casa", "Lazer"]


def test_rotas_recebem_a_escolha_e_dao_a_sugestao(con, cartao):
    historico(con, cartao, "Padaria", "Mercado")
    csv = "Data;Descricao;Valor\n05/03/2030;Padaria;10,00\n".encode()
    corpo = {"cartao_id": cartao["id"], "ano": 2030, "mes": 3, "mapa": MAPA | {"col_categoria": None},
             "arquivo": {"nome": "f.csv", "b64": base64.b64encode(csv).decode()}}
    p = api.previa(con, {}, corpo)
    assert (p["linhas"][0]["categoria"], p["categorias"]) == ("Mercado", ["Casa", "Lazer", "Mercado"])
    api.confirmar(con, {}, corpo | {"categorias": {"0": "Lazer"}})  # no JSON a chave é texto
    assert gravadas(con) == ["Lazer"]
    assert api.sugestao(con, {"descricao": "PADARIA"}, None) == {"categoria": "Lazer"}
    assert api.sugestao(con, {}, None) == {"categoria": None}
