"""Fatura digitada à mão: lançar, parcelas nos meses seguintes, editar, excluir e sobra."""
from datetime import date

import pytest

from app import api_importar_fatura as aif
from app import mes as m
from app.api import ErroUsuario
from tests.test_importar_fatura import arquivo
from tests.test_orcamento import novo_item


@pytest.fixture
def cartao(con):
    cid = con.execute("INSERT INTO cartoes (nome, fonte, dia_fechamento, dia_vencimento) "
                      "VALUES ('Cartao Digitado', 'importacao', 3, 10)").lastrowid
    novo_item(con, "Gastos", "estilo_vida", ["500"] * 12, forma_pagamento="cartao", cartao_id=cid)
    return cid


def compra(descricao="Loja Teste", valor="40,00", data="03/02", parcela="", categoria=""):
    return {"data": data, "descricao": descricao, "valor": valor, "parcela": parcela, "categoria": categoria}


def lancar(con, cartao, *linhas, ano=2030, mes=3):
    return aif.lancar(con, {}, {"cartao_id": cartao, "ano": ano, "mes": mes, "linhas": list(linhas)})


def ver(con, cartao, ano=2030, mes=3):
    return aif.manual(con, {"cartao_id": cartao, "ano": ano, "mes": mes}, None)


def totais(con, cartao):
    return {(r["ano"], r["mes"]): r["total_cents"]
            for r in con.execute("SELECT * FROM faturas WHERE cartao_id = ?", (cartao,))}


def test_lancar_cria_fatura_e_aparece_no_controle_semanal(con, cartao):
    r = lancar(con, cartao, compra("Mercado", "150,00", categoria="Mercado"), compra("Estorno", "-10,00"))
    assert r["novas"] == 2 and r["parcelas_ate"] is None
    f = con.execute("SELECT * FROM faturas WHERE cartao_id = ?", (cartao,)).fetchone()
    assert (f["fonte"], f["vencimento"], f["fechamento"], f["total_cents"]) == \
        ("importacao", "2030-03-10", "2030-03-03", 14000)
    assert m.ver_mes(con, 2030, 3)["cartoes"][0]["realizado"] == 14000
    v = ver(con, cartao)
    assert v["total"] == 14000 and v["categorias"] == ["Mercado"]
    assert [c["data"] for c in v["compras"]] == ["2030-02-03", "2030-02-03"]


def test_data_sem_ano_depois_do_mes_da_fatura_e_do_ano_anterior(con, cartao):
    lancar(con, cartao, compra(data="20/12"), ano=2030, mes=1)
    assert ver(con, cartao, 2030, 1)["compras"][0]["data"] == "2029-12-20"


def test_compras_iguais_sao_ambas_gravadas(con, cartao):
    lancar(con, cartao, compra(), compra())
    lancar(con, cartao, compra())
    assert totais(con, cartao) == {(2030, 3): 12000}


def test_parcelas_vao_para_os_meses_seguintes_virando_o_ano(con, cartao):
    r = lancar(con, cartao, compra(parcela="1/3"), ano=2030, mes=11)
    assert r["parcelas_ate"] == {"ano": 2031, "mes": 1}
    assert totais(con, cartao) == {(2030, 11): 4000, (2030, 12): 4000, (2031, 1): 4000}
    c = ver(con, cartao, 2031, 1)["compras"][0]
    assert (c["parcela"], c["descricao"]) == ("3/3", "Loja Teste")


def test_quantidade_de_parcelas_na_digitacao(con, cartao):
    lancar(con, cartao, compra(parcela="3"))
    assert [r[0] for r in con.execute("SELECT parcela FROM compras ORDER BY fatura_id")] == ["1/3", "2/3", "3/3"]


def test_parcela_do_meio_cria_so_as_que_faltam(con, cartao):
    lancar(con, cartao, compra(parcela="3/10"))
    assert len(totais(con, cartao)) == 8
    assert [r[0] for r in con.execute("SELECT parcela FROM compras ORDER BY id")] == \
        [f"{n}/10" for n in range(3, 11)]


@pytest.mark.parametrize("ruim, trecho", [
    (compra(data="31/02"), "data"), (compra(data=""), "data"), (compra(descricao="  "), "descri"),
    (compra(valor=""), "valor"), (compra(valor="abc"), "valor"), (compra(valor="0"), "valor"),
    (compra(parcela="abc"), "parcela"), (compra(parcela="4/3"), "parcela"), (compra(parcela="0"), "parcela"),
])
def test_linha_invalida_nao_grava_nada(con, cartao, ruim, trecho):
    with pytest.raises(ErroUsuario) as e:
        lancar(con, cartao, compra(), ruim)
    assert "Linha 2" in str(e.value) and trecho in str(e.value).lower()
    assert totais(con, cartao) == {}


def test_sem_linhas(con, cartao):
    with pytest.raises(ErroUsuario):
        lancar(con, cartao)


def editar(con, cid, seguintes=False, **dados):
    base = dict(con.execute("SELECT * FROM compras WHERE id = ?", (cid,)).fetchone())
    corpo = {"id": cid, "data": base["data"], "descricao": base["descricao"], "categoria": base["categoria"],
             "valor": f"{base['valor_cents'] / 100:.2f}".replace(".", ","), "seguintes": seguintes}
    return aif.editar(con, {}, {**corpo, **dados})


def ids(con):
    return [r[0] for r in con.execute("SELECT id FROM compras ORDER BY fatura_id, id")]


def test_editar_so_esta_ou_esta_e_as_proximas(con, cartao):
    lancar(con, cartao, compra(parcela="1/3"))
    _, segunda, terceira = ids(con)
    editar(con, segunda, valor="50,00")
    assert list(totais(con, cartao).values()) == [4000, 5000, 4000]
    editar(con, segunda, seguintes=True, valor="60,00", descricao="Loja Nova")
    assert list(totais(con, cartao).values()) == [4000, 6000, 6000]
    r = con.execute("SELECT descricao, parcela FROM compras WHERE id = ?", (terceira,)).fetchone()
    assert (r["descricao"], r["parcela"]) == ("Loja Nova", "3/3")


def test_excluir_so_esta_ou_esta_e_as_proximas(con, cartao):
    lancar(con, cartao, compra(parcela="1/4"))
    lancar(con, cartao, compra("Outra", parcela="1/4"))
    do_abril = [r["id"] for r in ver(con, cartao, 2030, 4)["compras"] if r["descricao"] == "Loja Teste"]
    aif.excluir(con, {}, {"id": do_abril[0]})
    assert totais(con, cartao)[(2030, 4)] == 4000
    do_maio = [r["id"] for r in ver(con, cartao, 2030, 5)["compras"] if r["descricao"] == "Loja Teste"]
    aif.excluir(con, {}, {"id": do_maio[0], "seguintes": True})
    assert totais(con, cartao) == {(2030, 3): 8000, (2030, 4): 4000, (2030, 5): 4000, (2030, 6): 4000}


def test_excluir_a_ultima_compra_apaga_a_fatura(con, cartao):
    lancar(con, cartao, compra())
    aif.excluir(con, {}, {"id": ids(con)[0]})
    assert totais(con, cartao) == {}
    assert m.ver_mes(con, 2030, 3)["cartoes"][0]["realizado"] is None


def test_tem_seguintes(con, cartao):
    lancar(con, cartao, compra(parcela="1/2"), compra("Avista"))
    marcas = {c["descricao"]: c["tem_seguintes"] for c in ver(con, cartao)["compras"]}
    assert marcas == {"Loja Teste": True, "Avista": False}
    assert ver(con, cartao, 2030, 4)["compras"][0]["tem_seguintes"] is False


def test_cartao_organizze_e_recusado(con, cartao):
    lancar(con, cartao, compra())
    con.execute("UPDATE cartoes SET fonte = 'organizze'")
    with pytest.raises(ErroUsuario):
        lancar(con, cartao, compra())
    with pytest.raises(ErroUsuario):
        aif.excluir(con, {}, {"id": ids(con)[0]})
    with pytest.raises(ErroUsuario):
        editar(con, ids(con)[0], valor="1,00")
    v = ver(con, cartao)
    assert (v["fonte"], v["editavel"]) == ("organizze", False)


def test_cartao_que_saiu_do_organizze_aceita_digitar_nos_meses_sincronizados(con, cartao):
    lancar(con, cartao, compra(parcela="1/2"))
    con.execute("UPDATE faturas SET fonte = 'organizze'")   # sincronizadas antes de trocar a fonte
    assert ver(con, cartao)["editavel"] is True
    lancar(con, cartao, compra("Nova"))
    assert totais(con, cartao) == {(2030, 3): 8000, (2030, 4): 4000}
    assert con.execute("SELECT fonte FROM faturas WHERE mes = 3").fetchone()[0] == "importacao"
    do_abril = ver(con, cartao, 2030, 4)["compras"][0]["id"]
    editar(con, do_abril, valor="41,00")
    assert con.execute("SELECT fonte FROM faturas WHERE mes = 4").fetchone()[0] == "importacao"


def test_linhas_em_branco_sao_puladas_sem_mudar_a_numeracao(con, cartao):
    branco = compra("", "", "")
    with pytest.raises(ErroUsuario) as e:
        lancar(con, cartao, branco, compra(), compra(data="31/02"))
    assert "Linha 3" in str(e.value)
    assert lancar(con, cartao, branco, compra())["novas"] == 1
    with pytest.raises(ErroUsuario):
        lancar(con, cartao, branco)


def test_mes_sugerido_quando_nao_informado(con, cartao):
    v = aif.manual(con, {"cartao_id": cartao}, None)
    assert v["ano"] and 1 <= v["mes"] <= 12


def test_arquivo_com_parcela_ja_digitada_nao_duplica(con, cartao):
    lancar(con, cartao, compra(parcela="1/3"))
    csv = "Data;Descrição;Valor;Parcela\n05/03/2030;Loja Teste;40,00;2/3\n05/03/2030;Loja Teste;40,00;2/3\n".encode()
    mapa = {"col_data": "Data", "col_descricao": "Descrição", "col_valor": "Valor", "col_parcela": "Parcela"}
    p = aif.previa(con, {}, {"cartao_id": cartao, "arquivo": arquivo("f.csv", csv), "ano": 2030, "mes": 4,
                             "mapa": mapa})
    # uma digitada cobre uma linha do arquivo; a segunda é outra compra
    assert [l["status"] for l in p["linhas"]] == ["duplicada", "nova"]


def previa_csv(con, cartao, linhas, mes):
    csv = ("Data;Descrição;Valor\n" + linhas).encode()
    mapa = {"col_data": "Data", "col_descricao": "Descrição", "col_valor": "Valor"}
    p = aif.previa(con, {}, {"cartao_id": cartao, "arquivo": arquivo("f.csv", csv), "ano": 2030, "mes": mes,
                             "mapa": mapa})
    return [l["status"] for l in p["linhas"]]


@pytest.mark.parametrize("no_arquivo", ["Loja Teste 2/3", "LOJA TESTE - Parcela 2 de 3", "Loja Teste (02/03)"])
def test_parcela_escrita_na_descricao_do_arquivo_nao_duplica(con, cartao, no_arquivo):
    lancar(con, cartao, compra(parcela="1/3"))
    assert previa_csv(con, cartao, f"05/03/2030;{no_arquivo};40,00\n", 4) == ["duplicada"]


def test_compra_a_vista_digitada_nao_duplica_com_o_arquivo(con, cartao):
    lancar(con, cartao, compra("Mercado", "150,00", data="05/02"))
    linhas = "05/02/2030;Mercado;150,00\n06/02/2030;Mercado;150,00\n"
    assert previa_csv(con, cartao, linhas, 3) == ["duplicada", "nova"]


def sobra_do_cartao(con, hoje):
    c = m.ver_mes(con, 2030, 3, hoje=hoje)["cartoes"][0]
    return c["realizado"], c["efetivo"], c["conta_orcado"]


def test_fatura_aberta_conta_o_maior_entre_orcado_e_lancado(con, cartao):
    lancar(con, cartao, compra())
    assert sobra_do_cartao(con, date(2030, 3, 3)) == (4000, 50000, True)     # aberta: orçado
    assert sobra_do_cartao(con, date(2030, 3, 4)) == (4000, 4000, False)     # fechada: a fatura
    lancar(con, cartao, compra(valor="600,00"))
    assert sobra_do_cartao(con, date(2030, 3, 1)) == (64000, 64000, False)


def test_sem_dia_de_fechamento_vale_o_vencimento(con, cartao):
    con.execute("UPDATE cartoes SET dia_fechamento = NULL")
    lancar(con, cartao, compra())
    assert sobra_do_cartao(con, date(2030, 3, 10))[1] == 50000
    assert sobra_do_cartao(con, date(2030, 3, 11))[1] == 4000


def test_fatura_do_organizze_nao_muda(con, cartao):
    lancar(con, cartao, compra())
    con.execute("UPDATE faturas SET fonte = 'organizze'")
    con.execute("UPDATE cartoes SET fonte = 'organizze'")
    assert sobra_do_cartao(con, date(2030, 3, 1)) == (4000, 4000, False)


def test_marcar_como_paga_a_fatura_aberta_usa_o_valor_mostrado(con, cartao):
    lancar(con, cartao, compra())
    m.atualizar_cartao(con, cartao, 2030, 3, "pago", "2030-03-01", None, hoje=date(2030, 3, 1))
    assert sobra_do_cartao(con, date(2030, 3, 1))[1] == 50000
