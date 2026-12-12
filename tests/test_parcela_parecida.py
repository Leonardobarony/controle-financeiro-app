"""Cargas dos meses seguintes: parcela já lançada não entra de novo. A fatura atual é deduzida pelas
parcelas e o que só parece repetido fica de fora até a pessoa marcar. Tudo fictício (ano 2030)."""
from datetime import datetime

import pytest

from app import api_importar_fatura as aif
from tests.test_fatura_manual import cartao, totais  # noqa: F401  (fixture: fecha 3, vence 10)
from tests.test_fatura_modelo import linha, preencher
from tests.test_importar_fatura import arquivo

COMPRA = datetime(2030, 1, 20)  # a data que o arquivo repete nas parcelas em andamento


def parc(parcelas, descricao="Loja Parcelada", valor=50, data=COMPRA):
    return linha(fatura=None, data=data, descricao=descricao, parcelas=parcelas, valor=valor)


def carga(con, cartao, tmp_path, *linhas, **kw):
    return aif.previa(con, {}, {**preencher(con, cartao, tmp_path, *linhas), **kw})


def lancar(con, cartao, tmp_path, *linhas, **kw):
    return aif.confirmar(con, {}, {**preencher(con, cartao, tmp_path, *linhas), **kw})


@pytest.fixture
def fevereiro(con, cartao, tmp_path):
    """2/6 lançada na fatura de fevereiro (e 3/6 a 6/6 de março a junho)."""
    lancar(con, cartao, tmp_path, parc("2/6"), fatura_atual="2030-02")
    return totais(con, cartao)


def status(p):
    return [l["status"] for l in p["linhas"]]


def test_arquivo_so_com_parcelas_deduz_a_fatura_atual(con, cartao, tmp_path, fevereiro):
    p = carga(con, cartao, tmp_path, parc("3/6"))
    assert p["fatura_atual"] == {"ano": 2030, "mes": 3}
    assert (status(p), p["parcelas_futuras"]) == (["duplicada"], 0)


def test_data_de_compra_diferente_continua_reconhecida(con, cartao, tmp_path, fevereiro):
    assert status(carga(con, cartao, tmp_path, parc("3/6", data=datetime(2030, 3, 1)))) == ["duplicada"]


@pytest.mark.parametrize("mudanca", [{"descricao": "Loja Parcela"}, {"valor": 50.01}])
def test_descricao_ou_centavo_diferente_fica_de_fora(con, cartao, tmp_path, fevereiro, mudanca):
    corpo = preencher(con, cartao, tmp_path, parc("3/6", **mudanca))
    p = aif.previa(con, {}, corpo)
    assert (status(p), p["novas"], p["parcelas_futuras"], p["parecidas"]) == (["parecida"], 0, 0, 1)
    assert p["linhas"][0]["parece"] == {"ano": 2030, "mes": 3, "descricao": "Loja Parcelada", "parcela": "3/6",
                                        "valor_cents": 5000}
    aif.confirmar(con, {}, corpo)
    assert totais(con, cartao) == fevereiro


def test_fatura_atual_errada_nao_lanca_de_novo(con, cartao, tmp_path, fevereiro):
    p = carga(con, cartao, tmp_path, parc("2/6"), fatura_atual="2030-04")
    assert (status(p), p["parecidas"], p["linhas"][0]["parece"]["mes"]) == (["parecida"], 1, 2)


def test_quem_marca_a_parecida_importa(con, cartao, tmp_path, fevereiro):
    corpo = preencher(con, cartao, tmp_path, parc("3/6", "Outra Loja"))
    idx = aif.previa(con, {}, corpo)["linhas"][0]["idx"]
    p = aif.previa(con, {}, {**corpo, "incluir": [idx]})
    assert (status(p), p["parcelas_futuras"]) == (["nova"], 3)
    aif.confirmar(con, {}, {**corpo, "incluir": [idx]})
    assert totais(con, cartao)[(2030, 3)] == 10000


def test_primeira_parcela_de_compra_repetida_em_outro_mes_e_nova(con, cartao, tmp_path):
    lancar(con, cartao, tmp_path, parc("1/3", data=datetime(2030, 2, 1)))
    assert status(carga(con, cartao, tmp_path, parc("1/3", data=datetime(2030, 3, 1)))) == ["nova"]


def test_compra_nova_parcelada_junto_das_antigas(con, cartao, tmp_path, fevereiro):
    p = carga(con, cartao, tmp_path, parc("3/6"), parc("1/4", "Otica", 30, datetime(2030, 2, 20)))
    assert sorted(status(p)) == ["duplicada", "nova"] and p["parecidas"] == 0


def test_cada_lancamento_so_explica_uma_linha(con, cartao, tmp_path, fevereiro):
    p = carga(con, cartao, tmp_path, parc("3/6"), parc("3/6", "Outra Loja"), fatura_atual="2030-03")
    assert sorted(status(p)) == ["duplicada", "nova"]


def test_total_da_fatura_atual_na_previa(con, cartao, tmp_path, fevereiro):
    p = carga(con, cartao, tmp_path, parc("3/6"), linha(fatura=None, data=datetime(2030, 2, 25), descricao="Mercado", valor=20))
    assert p["total_atual_depois"] == 7000


def test_arquivo_do_banco_tambem_separa_a_parecida(con, cartao):
    mapa = {"col_data": "Data", "col_descricao": "Descricao", "col_valor": "Valor", "col_parcela": "Parcela",
            "sinal": "positivo", "formato_data": "auto"}

    def corpo(descricao, atual, mes, **kw):
        csv = f"Data;Descricao;Valor;Parcela\n20/01/2030;{descricao};50,00;{atual}/6\n".encode()
        return {"cartao_id": cartao, "ano": 2030, "mes": mes, "mapa": mapa, "arquivo": arquivo("f.csv", csv), **kw}

    aif.confirmar(con, {}, corpo("Loja Parcelada", 2, 2))
    antes = totais(con, cartao)
    p = aif.previa(con, {}, corpo("Loja Parcela", 3, 3))
    assert (status(p), p["novas"], p["parcelas_futuras"], p["parecidas"]) == (["parecida"], 0, 0, 1)
    aif.confirmar(con, {}, corpo("Loja Parcela", 3, 3))
    assert totais(con, cartao) == antes
    assert aif.previa(con, {}, corpo("Loja Parcela", 3, 3, incluir=[p["linhas"][0]["idx"]]))["novas"] == 1
