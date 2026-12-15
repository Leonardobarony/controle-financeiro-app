"""Despesa fixa no cartão: lançada uma vez, aparece todo mês até ser encerrada."""
import json
import urllib.request
from datetime import date

import pytest

from app import analises as an
from app import api_importar_fatura as aif
from app import fatura_modelo as fm
from app import importar_fatura as imp
from app import mes as m
from app.api import ErroUsuario
from tests.test_fatura_manual import cartao, compra, editar, totais, ver  # noqa: F401  (fixture)
from tests.test_fatura_modelo import linha, preencher
from tests.test_importar_fatura import arquivo

HOJE = date(2030, 3, 15)  # 12 meses à frente: até 03/2031


def dados_cartao(con, cid):
    return con.execute("SELECT * FROM cartoes WHERE id = ?", (cid,)).fetchone()


def fixa(con, cid, descricao="Assinatura", valor="40,00", data="10/02", ano=2030, mes=3, hoje=HOJE):
    return imp.lancar_manual(con, dados_cartao(con, cid), ano, mes,
                             [compra(descricao, valor, data=data, parcela="fixa")], hoje=hoje)


def meses(con, cid):
    return sorted(totais(con, cid))


def compras(con):
    return [dict(r) for r in con.execute(
        "SELECT c.*, f.ano, f.mes FROM compras c JOIN faturas f ON f.id = c.fatura_id ORDER BY f.ano, f.mes, c.id")]


def do_mes(con, ano, mes):
    return next(c for c in compras(con) if (c["ano"], c["mes"]) == (ano, mes))


def test_fixa_vai_ate_12_meses_a_frente(con, cartao):
    r = fixa(con, cartao)
    assert r["novas"] == 1 and r["fixas_ate"] == {"ano": 2031, "mes": 3}
    assert meses(con, cartao)[0] == (2030, 3) and meses(con, cartao)[-1] == (2031, 3)
    assert len(meses(con, cartao)) == 13 and set(totais(con, cartao).values()) == {4000}
    assert {c["parcela"] for c in compras(con)} == {"fixa"}
    assert m.ver_mes(con, 2031, 3)["cartoes"][0]["realizado"] == 4000


def test_fatura_alem_do_horizonte_recebe_so_o_mes_informado(con, cartao):
    fixa(con, cartao, ano=2032, mes=1)
    assert meses(con, cartao) == [(2032, 1)]


def test_o_tempo_passa_e_os_meses_sao_completados(con, cartao):
    fixa(con, cartao)
    imp.completar_fixas(con, hoje=date(2030, 4, 1))
    assert len(meses(con, cartao)) == 14 and meses(con, cartao)[-1] == (2031, 4)
    imp.completar_fixas(con, hoje=date(2030, 4, 30))      # repetir não duplica
    assert len(compras(con)) == 14


def test_a_data_acompanha_o_mes_e_dia_31_vira_o_ultimo_dia(con, cartao):
    fixa(con, cartao, data="31/12", ano=2030, mes=1, hoje=date(2030, 1, 1))
    assert [c["data"] for c in compras(con)][:4] == ["2029-12-31", "2030-01-31", "2030-02-28", "2030-03-31"]


def test_excluir_so_esta_nao_recria(con, cartao):
    fixa(con, cartao)
    aif.excluir(con, {}, {"id": do_mes(con, 2030, 5)["id"]})
    imp.completar_fixas(con, hoje=date(2030, 6, 1))
    assert (2030, 5) not in meses(con, cartao) and meses(con, cartao)[-1] == (2031, 6)


def test_excluir_o_ultimo_mes_so_ele_nao_recria(con, cartao):
    fixa(con, cartao)
    aif.excluir(con, {}, {"id": do_mes(con, 2031, 3)["id"]})
    imp.completar_fixas(con, hoje=HOJE)
    assert meses(con, cartao)[-1] == (2031, 2)


def test_excluir_esta_e_as_proximas_encerra(con, cartao):
    fixa(con, cartao)
    aif.excluir(con, {}, {"id": do_mes(con, 2030, 6)["id"], "seguintes": True})
    imp.completar_fixas(con, hoje=date(2032, 1, 1))
    assert meses(con, cartao) == [(2030, 3), (2030, 4), (2030, 5)]


def test_ate_o_ultimo_mes_gerado_oferece_esta_e_as_proximas(con, cartao):
    fixa(con, cartao)
    assert ver(con, cartao, 2031, 3)["compras"][0]["tem_seguintes"] is True
    aif.excluir(con, {}, {"id": do_mes(con, 2031, 3)["id"], "seguintes": True})
    imp.completar_fixas(con, hoje=date(2030, 8, 1))
    assert meses(con, cartao)[-1] == (2031, 2)


def test_salvar_esta_e_as_proximas_vale_para_os_meses_novos(con, cartao):
    fixa(con, cartao)
    editar(con, do_mes(con, 2030, 5)["id"], seguintes=True, valor="55,00", descricao="Assinatura Plus",
           data="12/04/2030")
    imp.completar_fixas(con, hoje=date(2030, 5, 1))
    t = totais(con, cartao)
    assert (t[(2030, 4)], t[(2030, 5)], t[(2031, 3)], t[(2031, 5)]) == (4000, 5500, 5500, 5500)
    assert [do_mes(con, *am)["data"] for am in [(2030, 5), (2030, 6), (2031, 5)]] == \
        ["2030-04-12", "2030-05-12", "2031-04-12"]
    assert do_mes(con, 2031, 5)["descricao"] == "Assinatura Plus"


def test_salvar_so_esta_nao_afeta_os_outros(con, cartao):
    fixa(con, cartao)
    editar(con, do_mes(con, 2030, 5)["id"], valor="55,00")
    imp.completar_fixas(con, hoje=date(2030, 4, 1))
    t = totais(con, cartao)
    assert (t[(2030, 4)], t[(2030, 5)], t[(2030, 6)], t[(2031, 4)]) == (4000, 5500, 4000, 4000)


def test_cartao_que_passa_para_o_organizze_para_de_criar(con, cartao):
    fixa(con, cartao)
    con.execute("UPDATE cartoes SET fonte = 'organizze'")
    imp.completar_fixas(con, hoje=date(2031, 1, 1))
    assert meses(con, cartao)[-1] == (2031, 3)


def test_excluir_o_cartao_apaga_as_fixas(con, cartao):
    fixa(con, cartao)
    con.execute("DELETE FROM itens")
    con.execute("DELETE FROM cartoes WHERE id = ?", (cartao,))
    assert con.execute("SELECT COUNT(*) FROM despesas_fixas").fetchone()[0] == 0


def test_fixa_e_recorrente_nas_analises():
    assert an.tipo_compra("fixa") == "recorrente"


def test_digitar_fixa_em_maiuscula(con, cartao):
    imp.lancar_manual(con, dados_cartao(con, cartao), 2030, 3, [compra(parcela=" Fixa ")], hoje=HOJE)
    assert len(compras(con)) == 13


def test_digitar_continua_aceitando_vazio_e_3_de_10(con, cartao):
    r = imp.lancar_manual(con, dados_cartao(con, cartao), 2030, 3, [compra(), compra(parcela="3/10")], hoje=HOJE)
    assert r["fixas_ate"] is None and len(compras(con)) == 9


# ---------------------------------------------------------------- modelo de Excel
def enviar(con, cid, tmp_path, *linhas, gravar=True, hoje=HOJE):
    corpo = preencher(con, cid, tmp_path, *linhas)
    modelo = fm.abrir_modelo(*aif._arquivo(corpo))
    return (fm.confirmar if gravar else fm.previa)(con, dados_cartao(con, cid), modelo, set(), hoje=hoje)


FIXA = linha(descricao="Assinatura", parcelas="fixa")


@pytest.mark.parametrize("escrito", ["fixa", "FIXA", " Fixa "])
def test_modelo_aceita_fixa(con, cartao, tmp_path, escrito):
    r = enviar(con, cartao, tmp_path, linha(parcelas=escrito))
    assert (r["erros"], r["novas"], r["fixas_futuras"], r["parcelas_futuras"]) == ([], 1, 12, 0)
    assert len(compras(con)) == 13


def test_previa_da_fixa_mostra_as_faturas_sem_gravar(con, cartao, tmp_path):
    p = enviar(con, cartao, tmp_path, FIXA, gravar=False)
    assert p["linhas"][0]["parcela"] == "fixa" and len(p["faturas"]) == 13
    assert totais(con, cartao) == {}


def test_importar_a_fixa_de_novo_nao_duplica(con, cartao, tmp_path):
    enviar(con, cartao, tmp_path, FIXA)
    r = enviar(con, cartao, tmp_path, FIXA)
    assert (r["novas"], r["duplicadas"], r["fixas_futuras"]) == (0, 1, 0)
    assert len(compras(con)) == 13


def test_reimportar_com_o_mes_seguinte_na_fatura_nao_duplica(con, cartao, tmp_path):
    enviar(con, cartao, tmp_path, FIXA)
    r = enviar(con, cartao, tmp_path, linha(fatura="04_2030", descricao="Assinatura", parcelas="fixa"))
    assert (r["novas"], r["duplicadas"]) == (0, 1)


def test_reimportar_nao_recria_mes_excluido(con, cartao, tmp_path):
    enviar(con, cartao, tmp_path, FIXA)
    aif.excluir(con, {}, {"id": do_mes(con, 2030, 3)["id"]})
    r = enviar(con, cartao, tmp_path, FIXA)
    assert r["novas"] == 0 and (2030, 3) not in meses(con, cartao)


def test_reimportar_nao_reativa_fixa_encerrada(con, cartao, tmp_path):
    enviar(con, cartao, tmp_path, FIXA)
    aif.excluir(con, {}, {"id": do_mes(con, 2030, 3)["id"], "seguintes": True})
    r = enviar(con, cartao, tmp_path, FIXA)
    assert (r["novas"], r["duplicadas"]) == (0, 1) and compras(con) == []


def test_reimportar_depois_de_mudar_o_preco_nao_duplica(con, cartao, tmp_path):
    enviar(con, cartao, tmp_path, FIXA)
    editar(con, do_mes(con, 2030, 3)["id"], seguintes=True, valor="55,00")
    assert enviar(con, cartao, tmp_path, FIXA)["novas"] == 0


def test_duas_fixas_iguais_no_arquivo_entram_as_duas(con, cartao, tmp_path):
    enviar(con, cartao, tmp_path, FIXA, FIXA)
    assert totais(con, cartao)[(2030, 3)] == 8000
    r = enviar(con, cartao, tmp_path, FIXA, FIXA)
    assert (r["novas"], r["duplicadas"]) == (0, 2)


# ---------------------------------------------------------------- arquivo do banco
def previa_banco(con, cid, linhas, mes=4):
    csv = ("Data;Descrição;Valor\n" + linhas).encode()
    mapa = {"col_data": "Data", "col_descricao": "Descrição", "col_valor": "Valor"}
    corpo = {"cartao_id": cid, "arquivo": arquivo("f.csv", csv), "ano": 2030, "mes": mes, "mapa": mapa}
    return [l["status"] for l in aif.previa(con, {}, corpo)["linhas"]], corpo


def test_arquivo_do_banco_nao_duplica_a_cobranca_da_fixa(con, cartao):
    fixa(con, cartao)
    status, corpo = previa_banco(con, cartao, "13/03/2030;ASSINATURA;40,00\n14/03/2030;Assinatura;40,00\n"
                                               "13/03/2030;Assinatura;41,00\n")
    assert status == ["duplicada", "nova", "nova"]   # uma fixa cobre uma cobrança de mesmo texto e valor
    aif.confirmar(con, {}, corpo)
    assert totais(con, cartao)[(2030, 4)] == 4000 + 4000 + 4100


def test_fixa_nao_duplica_cobranca_que_ja_veio_do_banco(con, cartao):
    _, corpo = previa_banco(con, cartao, "13/03/2030;Assinatura;40,00\n")
    aif.confirmar(con, {}, corpo)
    fixa(con, cartao)
    assert totais(con, cartao)[(2030, 4)] == 4000 and totais(con, cartao)[(2030, 5)] == 4000
    assert len(compras(con)) == 13


# ---------------------------------------------------------------- o app completa sozinho
def test_qualquer_tela_completa_os_meses(con, cartao, tmp_path, monkeypatch):
    from app import servidor
    from app.db import conectar

    fixa(con, cartao, ano=2020, mes=1, data="10/01/2020", hoje=date(2018, 1, 1))  # só o mês informado
    assert len(compras(con)) == 1
    monkeypatch.setattr(servidor, "_con", lambda: conectar(tmp_path / "teste.db"))  # na thread do pedido
    srv = servidor.iniciar(porta=0, backup=False, login=False)
    try:
        url = f"http://127.0.0.1:{srv.server_address[1]}/api/estado"
        with urllib.request.urlopen(url) as r:
            json.load(r)
    finally:
        srv.shutdown()
        srv.server_close()
    assert len(compras(con)) > 12


def test_linha_invalida_na_tela_nao_grava_a_fixa(con, cartao):
    with pytest.raises(ErroUsuario):
        aif.lancar(con, {}, {"cartao_id": cartao, "ano": 2030, "mes": 3,
                             "linhas": [compra(parcela="fixa"), compra(valor="")]})
    assert totais(con, cartao) == {}
    assert con.execute("SELECT COUNT(*) FROM despesas_fixas").fetchone()[0] == 0
