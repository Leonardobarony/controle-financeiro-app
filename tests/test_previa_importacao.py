"""Prévia da importação de planilha: mostra o ano e o que muda, sem gravar nada."""
import openpyxl
import pytest

from app import api, importar_planilha as imp
from tests.conftest import criar_planilha


def foto(con) -> list[str]:
    return list(con.iterdump())


def test_previa_nao_grava_nada(con, planilha):
    antes = foto(con)
    r = imp.previa(con, planilha)
    assert foto(con) == antes
    assert r["ano"] == 2030 and not r["ano_existe"]


def test_previa_do_ano_novo_conta_tudo_como_novo(con, planilha):
    r = imp.previa(con, planilha)
    por = {g["codigo"]: g for g in r["grupos"]}
    assert por["receitas"]["novos"] == 2 and por["receitas"]["alterados"] == 0
    assert por["receitas"]["antes_cents"] == 0 and por["receitas"]["depois_cents"] == 12 * 105050
    assert r["sobra_antes_cents"] == 0 and r["sobra_depois_cents"] != 0
    assert r["divergente"] == [] and r["bloqueios"] == []


def test_previa_depois_de_importar_mostra_ano_existente_e_so_o_que_mudou(con, tmp_path, planilha):
    imp.importar(con, planilha)
    outra = criar_planilha(tmp_path / "outra.xlsx", valor_item_a=999.0)
    r = imp.previa(con, outra)
    assert r["ano_existe"]
    alterados = [a["item"] for a in r["alteracoes"] if a["tipo"] == "alterado"]
    assert alterados == ["Conta Agua"]
    ess = next(g for g in r["grupos"] if g["codigo"] == "essencial")
    assert ess["alterados"] == 1 and ess["novos"] == 0
    assert ess["depois_cents"] - ess["antes_cents"] == 12 * (99900 - 10000)


def test_previa_avisa_quando_aba_e_titulo_dizem_outro_ano(con, planilha):
    wb = openpyxl.load_workbook(planilha)
    ws = wb["Orçamento_2030"]
    ws.title = "Orçamento_2031"
    ws["A1"] = "PLANILHA DE ORÇAMENTOS - 2031"
    wb.save(planilha)
    r = imp.previa(con, planilha)
    assert r["ano"] == 2030 and r["divergente"] == [2031]


def test_previa_bloqueia_nome_repetido_na_planilha(con, planilha):
    wb = openpyxl.load_workbook(planilha)
    ws = wb["Orçamento_2030"]
    ws["A21"] = "Conta Agua"
    wb.save(planilha)
    r = imp.previa(con, planilha)
    assert any("mais de uma vez" in b for b in r["bloqueios"])


def test_rota_da_previa_nao_grava(con, planilha):
    antes = foto(con)
    r = api.previa_planilha(con, {}, {"bytes": planilha.read_bytes(), "nome": "p.xlsx"})
    assert r["ano"] == 2030 and foto(con) == antes
    with pytest.raises(api.ErroUsuario):
        api.previa_planilha(con, {}, {})
