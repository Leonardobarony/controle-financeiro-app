"""Item com "Valor vem da fatura do cartão": mostra só as faturas, sem edição (PRD B4)."""
import pytest

from app import api, api_orcamento as ao, importar_planilha as imp, mes as m, modelo_planilha
from app import orcamento as orc
from app.api import ErroUsuario
from tests.test_orcamento import novo_item


def cartao(con, nome="Cartao K", ativo=1):
    return con.execute("INSERT INTO cartoes (nome, ativo) VALUES (?, ?)", (nome, ativo)).lastrowid


def fatura(con, cartao_id, mes, total, ano=2030):
    con.execute("INSERT INTO faturas (cartao_id, ano, mes, total_cents, fonte, fechamento, atualizado_em) "
                "VALUES (?, ?, ?, ?, 'organizze', '2099-01-01', '2030-01-05 14:48:00')", (cartao_id, ano, mes, total))


def ligado(con, valores=("1111",) * 12, **extra):
    """Item pago no cartão com o valor vindo da fatura dele, com faturas (ainda abertas) de fev a mai."""
    k = cartao(con)
    for mes, total in ((2, 20000), (3, 30000), (4, 40000), (5, 50000)):
        fatura(con, k, mes, total)
    iid = novo_item(con, "Fatura K", "essencial", list(valores), forma_pagamento="cartao", cartao_id=k,
                    valor_de_fatura_cartao_id=k, **extra)
    return k, iid


def do_ano(con, iid, ano=2030):
    return next(i for i in orc.itens_do_ano(con, ano) if i["id"] == iid)


ESPERADO = [0, 20000, 30000, 40000, 50000] + [0] * 7


def test_mostra_as_faturas_mesmo_abertas_e_zero_nos_outros_meses(con):
    _, iid = ligado(con)
    it = do_ano(con, iid)
    assert it["valores"] == ESPERADO and it["total"] == 140000
    assert [f is not None for f in it["faturas"]] == [v > 0 for v in ESPERADO]
    assert it["faturas"][1] == {"fonte": "organizze", "atualizado_em": "2030-01-05 14:48:00"}
    assert orc.totais(orc.itens_do_ano(con, 2030))["gastos"] == ESPERADO
    assert [orc.valor(con, iid, 2030, mm) for mm in range(1, 13)] == ESPERADO


def test_fatura_zerada_conta_como_sem_fatura(con):
    k, iid = ligado(con)
    fatura(con, k, 6, 0)
    assert do_ano(con, iid)["faturas"][5] is None


def test_fatura_atualizada_aparece_na_hora(con):
    k, iid = ligado(con)
    con.execute("UPDATE faturas SET total_cents = 999 WHERE cartao_id = ? AND mes = 2", (k,))
    assert do_ano(con, iid)["valores"][1] == 999


def test_digitado_fica_guardado_e_volta_ao_tirar_o_vinculo(con):
    k, iid = ligado(con)
    assert orc.valor_digitado(con, iid, 2030, 2) == 111100
    ao.salvar_item(con, {}, {"id": iid, "nome": "Fatura K", "grupo": "essencial",
                             "forma_pagamento": "cartao", "cartao_id": k})
    it = do_ano(con, iid)
    assert it["valores"] == [111100] * 12 and it["faturas"] is None


def test_celula_copiar_e_reajustar_sao_recusados(con):
    _, iid = ligado(con)
    base = {"item_id": iid, "ano": 2030, "mes": 2}
    for rota, corpo in ((ao.salvar_valor, {**base, "valor": "1"}), (ao.copiar_valor, base),
                        (ao.reajustar_valor, {**base, "tipo": "valor", "valor": "1"})):
        with pytest.raises(ErroUsuario, match="vêm das faturas"):
            rota(con, {}, corpo)
    assert orc.valor_digitado(con, iid, 2030, 2) == 111100


def test_orcado_do_cartao_no_semanal_igual_a_celula(con):
    k, iid = ligado(con)
    for mes, esperado, realizado in ((3, 30000, 30000), (7, 0, None)):
        c = next(c for c in m.ver_mes(con, 2030, mes)["cartoes"] if c["cartao_id"] == k)
        assert (c["orcado"], c["realizado"]) == (esperado, realizado)


def test_item_pago_fora_do_cartao_gera_conta_com_o_valor_da_fatura(con):
    k = cartao(con, "Cartao Outra Pessoa", ativo=0)
    fatura(con, k, 3, 30000)
    novo_item(con, "Pix fatura", "essencial", ["1111"] * 12, dia_vencimento=10, forma_pagamento="pix",
              valor_de_fatura_cartao_id=k)
    assert [c["valor_previsto_cents"] for c in m.ver_mes(con, 2030, 3)["contas"]] == [30000]
    assert m.ver_mes(con, 2030, 4)["contas"] == []


def test_criar_ano_seguinte_copia_o_digitado_e_nao_a_fatura(con):
    _, iid = ligado(con)
    orc.criar_ano_seguinte(con, 2030)
    assert orc.valor_digitado(con, iid, 2031, 2) == 111100
    assert do_ano(con, iid, 2031)["valores"] == [0] * 12


def test_exportar_leva_os_valores_das_faturas(con, tmp_path):
    import openpyxl
    ligado(con)
    modelo_planilha.exportar(con, 2030, False, tmp_path / "m.xlsx")
    ws = openpyxl.load_workbook(tmp_path / "m.xlsx")["Orçamento_2030"]
    linha = next(r for r in ws.iter_rows(values_only=True) if r[0] == "Fatura K")
    assert list(linha[1:6]) == [None, 200, 300, 400, 500]


def test_importar_ignora_os_valores_e_avisa(con, planilha):
    imp.importar(con, planilha)
    iid = con.execute("SELECT id FROM itens WHERE nome = 'Cartao Banco X'").fetchone()[0]
    k = cartao(con, "Cartao Z", ativo=0)
    fatura(con, k, 3, 30000)
    con.execute("UPDATE itens SET valor_de_fatura_cartao_id = ? WHERE id = ?", (k, iid))
    con.execute("UPDATE orcamento SET valor_cents = 77 WHERE item_id = ?", (iid,))
    rel = imp.importar(con, planilha)
    assert orc.valor_digitado(con, iid, 2030, 3) == 77 and orc.valor(con, iid, 2030, 3) == 30000
    assert "Cartao Banco X: valores ignorados, vêm da fatura do cartão." in rel["avisos"]
    total = next(i for i in api.revisao(con, {}, None)["itens"] if i["id"] == iid)["total_ano_cents"]
    assert total == 30000


def test_fatura_com_credito_conta_como_sem_fatura(con):
    k, iid = ligado(con)
    fatura(con, k, 6, -5000)
    assert do_ano(con, iid)["faturas"][5] is None
    assert do_ano(con, iid)["valores"][5] == 0 and orc.valor(con, iid, 2030, 6) == 0


def test_receita_nunca_fica_ligada_a_fatura(con):
    k = cartao(con, "Cartao Antigo", ativo=0)
    fatura(con, k, 3, 30000)
    iid = novo_item(con, "Renda", "receitas", ["1000"] * 12, valor_de_fatura_cartao_id=k)
    assert con.execute("SELECT valor_de_fatura_cartao_id FROM itens WHERE id = ?", (iid,)).fetchone()[0] is None
    assert orc.valor(con, iid, 2030, 3) == 100000


def test_importacao_nao_aponta_diferenca_em_item_ligado(con, planilha):
    imp.importar(con, planilha)
    iid = con.execute("SELECT id FROM itens WHERE nome = 'Cartao Banco X'").fetchone()[0]
    con.execute("UPDATE itens SET valor_de_fatura_cartao_id = ? WHERE id = ?", (cartao(con, "Cartao Z", ativo=0), iid))
    con.execute("UPDATE orcamento SET valor_cents = 77 WHERE item_id = ?", (iid,))
    rel = imp.importar(con, planilha)
    assert not any("Cartao Banco X" in d for d in rel["diferencas"])
