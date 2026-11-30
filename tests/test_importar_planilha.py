import pytest

from app import api
from app.importar_planilha import ErroImportacao, importar
from tests.conftest import criar_planilha


def _item(con, nome):
    return con.execute("SELECT * FROM itens WHERE nome = ?", (nome,)).fetchone()


def _valores(con, nome, ano=2030):
    return [r[0] for r in con.execute(
        "SELECT valor_cents FROM orcamento o JOIN itens i ON i.id = o.item_id WHERE i.nome = ? AND ano = ? ORDER BY mes",
        (nome, ano))]


def test_grupos_itens_e_valores(con, planilha):
    rel = importar(con, planilha, ["Banco X", "Banco Y"])
    assert rel["ano"] == 2030
    grupos = {r["nome"]: r["grupo"] for r in con.execute("SELECT nome, grupo FROM itens")}
    assert grupos == {
        "Renda Alfa": "receitas", "Receber Fulano": "receitas",
        "Conta Agua": "essencial", "Pensao Teste": "essencial", "TAXA ANUAL": "essencial",
        "Cartao Banco X": "essencial", "Sem Valores": "essencial",
        "Mercado": "estilo_vida", "Lazer": "estilo_vida", "Reserva": "investimentos",
    }
    assert _valores(con, "Receber Fulano") == [5050] * 12
    assert _valores(con, "TAXA ANUAL") == [4000] * 3 + [0] * 9
    assert _valores(con, "Lazer") == [0, 8000, 8000] + [0] * 9
    assert _valores(con, "Sem Valores") == [0] * 12


def test_formula_entra_com_valor_calculado(con, planilha):
    rel = importar(con, planilha)
    assert _valores(con, "Cartao Banco X")[0] == 1275
    assert any("=10.5+2.25" in f for f in rel["formulas"])


def test_valor_fora_dos_meses_vira_aviso(con, planilha):
    rel = importar(con, planilha)
    assert any("N17" in a for a in rel["avisos"])


def test_vencimentos_e_parcelas(con, planilha):
    rel = importar(con, planilha, ["Banco X", "Banco Y"])
    assert _item(con, "Conta Agua")["dia_vencimento"] == 10
    assert _item(con, "Reserva")["dia_vencimento"] == 25
    assert _item(con, "Receber Fulano")["dia_vencimento"] == 11  # linha "Receber" casa com a receita
    pensao = _item(con, "Pensao Teste")
    parcelas = [tuple(r) for r in con.execute(
        "SELECT dia, valor_cents FROM item_parcelas WHERE item_id = ? ORDER BY ordem", (pensao["id"],))]
    assert parcelas == [(5, 30000), (20, None)]  # 300 fixo + restante
    assert pensao["dia_vencimento"] == 5
    # linha de cartão define o vencimento do cartão, não vira item
    assert con.execute("SELECT dia_vencimento FROM cartoes WHERE nome = 'Banco Y'").fetchone()[0] == 12
    assert any("Item Inexistente" in x for x in rel["nao_encontrados"])
    assert any("Mercado" in x for x in rel["sem_vencimento"])
    # aba semanal de MAR: pensão 300+400 = 700 = orçamento de março -> sem diferença
    assert not any("Pensao" in d for d in rel["diferencas"])


def test_reimportar_nao_duplica_e_mantem_forma(con, tmp_path):
    arq = criar_planilha(tmp_path / "a.xlsx")
    importar(con, arq, ["Banco X"])
    n = con.execute("SELECT COUNT(*) FROM itens").fetchone()[0]
    cartao = con.execute("SELECT id FROM cartoes").fetchone()[0]
    agua = _item(con, "Conta Agua")["id"]
    api.salvar_revisao(con, {}, {"itens": [{"id": agua, "forma": "cartao", "cartao_id": cartao}]})

    arq2 = criar_planilha(tmp_path / "b.xlsx", valor_item_a=150)
    rel = importar(con, arq2, ["Banco X"])
    assert con.execute("SELECT COUNT(*) FROM itens").fetchone()[0] == n
    assert con.execute("SELECT COUNT(*) FROM cartoes").fetchone()[0] == 1
    assert rel["criados"] == [] and len(rel["atualizados"]) == n
    assert _valores(con, "Conta Agua") == [15000] * 12
    it = _item(con, "Conta Agua")
    assert (it["forma_pagamento"], it["cartao_id"]) == ("cartao", cartao)
    assert con.execute("SELECT COUNT(*) FROM item_parcelas").fetchone()[0] == 2


def test_sem_aba_semanal(con, tmp_path):
    rel = importar(con, criar_planilha(tmp_path / "s.xlsx", com_semanal=False))
    assert any("Controle Semanal" in a for a in rel["avisos"])
    assert con.execute("SELECT COUNT(*) FROM itens WHERE dia_vencimento IS NOT NULL").fetchone()[0] == 0


def test_arquivo_invalido(con, tmp_path):
    ruim = tmp_path / "ruim.xlsx"
    ruim.write_text("não é planilha")
    with pytest.raises(ErroImportacao):
        importar(con, ruim)


def test_revisao_exige_cartao_valido(con, planilha):
    importar(con, planilha)
    agua = _item(con, "Conta Agua")["id"]
    with pytest.raises(api.ErroUsuario):
        api.salvar_revisao(con, {}, {"itens": [{"id": agua, "forma": "cartao", "cartao_id": 999}]})
    api.salvar_revisao(con, {}, {"itens": [{"id": agua, "forma": "pix", "cartao_id": 5}]})
    it = _item(con, "Conta Agua")
    assert (it["forma_pagamento"], it["cartao_id"]) == ("pix", None)


def test_sugestoes_da_revisao(con, planilha):
    importar(con, planilha, ["Banco X", "Banco Y"])
    rv = {i["nome"]: i for i in api.revisao(con, {}, None)["itens"]}
    ids = {c["nome"]: c["id"] for c in api.listar_cartoes(con, {}, None)}
    assert rv["Cartao Banco X"]["sugestao_forma"] == "cartao"
    assert rv["Cartao Banco X"]["sugestao_cartao_id"] == ids["Banco X"]
    assert rv["Mercado"]["sugestao_forma"] == "cartao"      # estilo de vida sem vencimento
    assert rv["Conta Agua"]["sugestao_forma"] == "boleto"
    assert rv["Renda Alfa"]["sugestao_forma"] is None
    assert rv["Conta Agua"]["total_ano_cents"] == 12 * 10000
