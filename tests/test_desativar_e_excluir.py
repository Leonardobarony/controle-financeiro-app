"""Desativar (aparece em cinza, não soma) e excluir item."""
from datetime import date

import openpyxl
import pytest

from app import analises, api_orcamento as ao, backup, importar_planilha as imp, mes, modelo_planilha, painel
from app import orcamento as orc
from app.api import ErroUsuario
from app.caminhos import pasta_backups
from app.db import MIGRACOES, conectar, migrar
from tests.test_orcamento import novo_item


def do_ano(con, iid, ano=2030):
    return next((i for i in orc.itens_do_ano(con, ano) if i["id"] == iid), None)


def essencial(con, ano=2030):
    return orc.totais(orc.itens_do_ano(con, ano))["grupos"]["essencial"]


def linha(con, iid):
    return con.execute("SELECT * FROM itens WHERE id = ?", (iid,)).fetchone()


def salvar(con, iid, **campos):
    corpo = {"id": iid, "nome": "Alvo", "grupo": "essencial", "forma_pagamento": "pix", "dia_vencimento": 10,
             **campos}
    return ao.salvar_item(con, {}, corpo)


def alvo(con, **extra):
    return novo_item(con, "Alvo", "essencial", ["100"] * 12, forma_pagamento="pix", dia_vencimento=10, **extra)


# ---------------------------------------------------------------- C2: situação
def test_desativar_grava_o_mes_e_o_ano_escolhidos_sem_mexer_no_fim(con):
    iid = alvo(con, inicio="2030-01")
    salvar(con, iid, inicio="2030-01", ativo=False, desativar_a_partir="2030-05")
    r = linha(con, iid)
    assert (r["ativo"], r["desativado_de"], r["fim"]) == (0, "2030-05", None)
    assert do_ano(con, iid)["soma"] == [True] * 4 + [False] * 8
    assert essencial(con) == [10000] * 4 + [0] * 8
    assert do_ano(con, iid, 2031) is None
    # salvar de novo muda a data para a nova escolha
    salvar(con, iid, inicio="2030-01", ativo=False, desativar_a_partir="2030-03")
    assert linha(con, iid)["desativado_de"] == "2030-03"


def test_salvar_desativado_sem_enviar_a_data_mantem_a_gravada(con):
    iid = alvo(con)
    salvar(con, iid, ativo=False, desativar_a_partir="2030-05")
    salvar(con, iid, ativo=False)
    assert linha(con, iid)["desativado_de"] == "2030-05"


def test_desativar_antes_do_inicio_da_erro_e_nao_salva(con):
    iid = alvo(con, inicio="2030-03")
    with pytest.raises(ErroUsuario, match="começa em mar/2030"):
        salvar(con, iid, inicio="2030-03", ativo=False, desativar_a_partir="2030-02")
    assert linha(con, iid)["ativo"] == 1 and linha(con, iid)["desativado_de"] is None


def test_reativar_apaga_a_data_de_desativacao(con):
    iid = alvo(con)
    salvar(con, iid, ativo=False, desativar_a_partir="2030-05")
    salvar(con, iid, ativo=True, desativar_a_partir="2030-05")
    assert linha(con, iid)["desativado_de"] is None
    assert essencial(con) == [10000] * 12


# ---------------------------------------------------------------- C4: aparece em cinza e não soma
def test_desativado_sem_data_aparece_mas_nao_soma_nada(con):
    outro = novo_item(con, "Fica", "essencial", ["1"] * 12)
    iid = alvo(con)
    salvar(con, iid, ativo=False, desativar_a_partir="")
    it = do_ano(con, iid)
    assert it["valores"][0] == 10000 and it["total"] == 120000  # só para consulta
    assert it["efetivos"] == [0] * 12 and not any(it["soma"])
    assert essencial(con) == [100] * 12 and do_ano(con, outro)
    salvar(con, iid, ativo=True)
    assert essencial(con) == [10100] * 12


def test_desativado_desde_o_primeiro_mes_continua_na_grade_do_ano(con):
    iid = novo_item(con, "Alvo", "essencial", inicio="2030-01")
    salvar(con, iid, inicio="2030-01", ativo=False, desativar_a_partir="2030-01")
    assert do_ano(con, iid) is not None and do_ano(con, iid, 2031) is None


def test_desativado_nao_entra_no_semanal_nem_nas_analises_nem_no_cartao(con):
    k = con.execute("INSERT INTO cartoes (nome, fonte) VALUES ('Cartao T', 'importacao')").lastrowid
    iid = alvo(con)
    nocartao = novo_item(con, "Compra", "essencial", ["50"] * 12, forma_pagamento="cartao", cartao_id=k)
    mes.ver_mes(con, 2030, 1)  # conta gerada antes de desativar
    salvar(con, iid, ativo=False, desativar_a_partir="2030-01")
    salvar(con, nocartao, nome="Compra", forma_pagamento="cartao", cartao_id=k, ativo=False,
           desativar_a_partir="2030-01")
    visao = mes.ver_mes(con, 2030, 1)
    assert visao["contas"] == [] and visao["cartoes"][0]["orcado"] == 0
    assert visao["resumo"]["total_a_pagar"] == 0
    r = analises.calcular(con, "2030-01", 1, "previsto", hoje=date(2030, 1, 5))
    assert r["mensal"][0]["despesa"] == 0


def test_estilo_de_vida_ignora_o_desativado(con):
    iid = novo_item(con, "Lazer", "estilo_vida", ["100"] * 12)
    ao.salvar_item(con, {}, {"id": iid, "nome": "Lazer", "grupo": "estilo_vida", "ativo": False,
                             "desativar_a_partir": "2030-02"})
    assert [l["item_id"] for l in painel.estilo_de_vida(con, 2030, 1)["itens"]] == [iid]
    assert painel.estilo_de_vida(con, 2030, 2)["itens"] == []


@pytest.mark.parametrize("chamada, extra", [
    (ao.salvar_valor, {"mes": 1, "valor": "5"}),
    (ao.copiar_valor, {"mes": 1}),
    (ao.reajustar_valor, {"mes": 1, "tipo": "valor", "valor": "5"}),
])
def test_valores_do_desativado_sao_somente_leitura(con, chamada, extra):
    iid = alvo(con)
    salvar(con, iid, ativo=False, desativar_a_partir="2030-05")
    with pytest.raises(ErroUsuario, match="reative"):
        chamada(con, {}, {"item_id": iid, "ano": 2030, **extra})
    assert orc.valor_digitado(con, iid, 2030, 1) == 10000


def test_planilha_leva_a_situacao_e_a_importacao_respeita(con, tmp_path):
    iid = alvo(con)
    salvar(con, iid, ativo=False, desativar_a_partir="2030-05")
    arq = modelo_planilha.exportar(con, 2030, False, tmp_path / "m.xlsx")
    ws = openpyxl.load_workbook(arq)["Orçamento_2030"]
    cab = [c.value for c in ws[3]]
    celulas = next(r for r in ws.iter_rows(values_only=True) if r[0] == "Alvo")
    assert celulas[cab.index("Ativo")] == "Não"
    novo = conectar(tmp_path / "novo.db")
    imp.importar(novo, arq)
    assert novo.execute("SELECT ativo, desativado_de FROM itens WHERE nome = 'Alvo'").fetchone()[:] == (0, "2030-05")
    novo.close()
    salvar(con, iid, ativo=True)
    imp.importar(con, arq)  # a planilha diz "Não"
    assert linha(con, iid)["ativo"] == 0 and linha(con, iid)["desativado_de"] == "2030-05"


def test_migracao_converte_os_desativados_antigos_sem_mudar_o_que_somam(tmp_path):
    antigo = conectar(tmp_path / "v.db")
    antigo.close()
    import sqlite3
    con = sqlite3.connect(str(tmp_path / "antes.db"), isolation_level=None)
    con.row_factory = sqlite3.Row
    todas, MIGRACOES[:] = MIGRACOES[:], MIGRACOES[:9]
    try:
        migrar(con)
    finally:
        MIGRACOES[:] = todas
    con.execute("INSERT INTO itens (id, nome, grupo, ativo, fim) VALUES (1, 'A', 'essencial', 0, '2030-12')")
    con.execute("INSERT INTO itens (id, nome, grupo, ativo) VALUES (2, 'B', 'essencial', 0)")
    con.execute("INSERT INTO contas_mes (ano, mes, item_id, tipo, valor_previsto_cents, status) "
                "VALUES (2030, 1, 1, 'conta', 500, 'pago')")
    migrar(con)
    assert [tuple(r) for r in con.execute("SELECT desativado_de, fim FROM itens ORDER BY id")] == [
        ("2031-01", "2030-12"), (None, None)]
    assert con.execute("SELECT COUNT(*), SUM(valor_previsto_cents) FROM contas_mes").fetchone()[:] == (1, 500)
    con.close()


# ---------------------------------------------------------------- C3: excluir
def test_excluir_apaga_de_todos_os_anos_com_copia_antes(con):
    outro = novo_item(con, "Fica", "essencial", ["1"] * 12)
    iid = alvo(con, parcelas=[{"dia": 5, "tipo": "percentual", "valor": "50"}, {"dia": 20, "tipo": "restante"}])
    orc.criar_ano_seguinte(con, 2030)
    con.execute("INSERT INTO excecoes_mes (item_id, ano, mes, dia) VALUES (?, 2030, 1, 3)", (iid,))
    assert ao.excluir_item(con, {}, {"id": iid}) == {"nome": "Alvo"}
    for tabela in ("orcamento", "item_parcelas", "excecoes_mes"):
        assert con.execute(f"SELECT COUNT(*) FROM {tabela} WHERE item_id = ?", (iid,)).fetchone()[0] == 0
    assert linha(con, iid) is None and linha(con, outro)
    assert essencial(con) == [100] * 12 and essencial(con, 2031) == [100] * 12
    copia, = pasta_backups().glob("antes_de_excluir_*.db")
    anterior = conectar(copia)
    assert anterior.execute("SELECT nome FROM itens WHERE id = ?", (iid,)).fetchone()[0] == "Alvo"
    anterior.close()


def test_excluir_mantem_as_contas_pagas_como_historico(con):
    iid = alvo(con)
    visao = mes.ver_mes(con, 2030, 1)
    mes.atualizar_linha(con, visao["contas"][0]["id"], "pago", "2030-01-10", 9000)
    mes.ver_mes(con, 2030, 2)  # fica a pagar
    ao.excluir_item(con, {}, {"id": iid})
    jan = mes.ver_mes(con, 2030, 1)
    assert [(c["nome"], c["grupo"], c["efetivo"], c["status"]) for c in jan["contas"]] == [
        ("Alvo", "essencial", 9000, "pago")]
    assert jan["resumo"]["total_pago"] == 9000
    assert mes.ver_mes(con, 2030, 2)["contas"] == []
    # um item novo que reaproveite o número não herda o histórico
    novo_item(con, "Outro nome", "essencial")
    assert [c["nome"] for c in mes.ver_mes(con, 2030, 1)["contas"]] == ["Alvo"]
    with pytest.raises(ErroUsuario, match="excluído"):
        from app import api_mes
        api_mes.salvar_conta(con, {}, {"id": jan["contas"][0]["id"], "status": "a_pagar"})
    arq = backup.exportar_excel(con, pasta_backups() / "tudo.xlsx")
    assert "Alvo" in [r[4] for r in openpyxl.load_workbook(arq)["Contas e receitas"].iter_rows(values_only=True)]


def test_investido_no_ano_conta_o_historico_de_item_excluido(con):
    iid = novo_item(con, "Aplicacao", "investimentos", ["100"] * 12, forma_pagamento="pix", dia_vencimento=5)
    mes.atualizar_linha(con, mes.ver_mes(con, 2030, 1)["contas"][0]["id"], "pago", "2030-01-05", None)
    ao.excluir_item(con, {}, {"id": iid})
    assert painel.inicio(con, date(2030, 1, 20))["investido_ano"] == 10000


def test_excluir_item_de_fatura_nao_toca_no_cartao(con):
    k = con.execute("INSERT INTO cartoes (nome, fonte) VALUES ('Cartao T', 'importacao')").lastrowid
    f = con.execute("INSERT INTO faturas (cartao_id, ano, mes, total_cents, fonte) "
                    "VALUES (?, 2030, 1, 700, 'importacao')", (k,)).lastrowid
    con.execute("INSERT INTO compras (fatura_id, cartao_id, data, descricao, valor_cents, origem_id) "
                "VALUES (?, ?, '2030-01-02', 'Loja', 700, 'x')", (f, k))
    iid = novo_item(con, "Fatura", "essencial", forma_pagamento="cartao", cartao_id=k, valor_de_fatura_cartao_id=k)
    ao.excluir_item(con, {}, {"id": iid})
    contagem = [con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("cartoes", "faturas", "compras")]
    assert contagem == [1, 1, 1]


def test_excluir_item_que_nao_existe(con):
    with pytest.raises(ErroUsuario, match="não encontrado"):
        ao.excluir_item(con, {}, {"id": 999})


def test_desativado_sem_data_e_sem_valores_continua_alcancavel(con):
    iid = novo_item(con, "Alvo", "essencial")
    salvar(con, iid, ativo=False, desativar_a_partir="")
    assert do_ano(con, iid) is not None


def planilha_com(con, tmp_path, nome, **colunas):
    """Exporta o modelo e troca colunas extras da linha do item."""
    arq = modelo_planilha.exportar(con, 2030, False, tmp_path / "m.xlsx")
    wb = openpyxl.load_workbook(arq)
    ws = wb["Orçamento_2030"]
    cab = [c.value for c in ws[3]]
    linha_ws = next(r for r in range(4, ws.max_row + 1) if ws.cell(r, 1).value == nome)
    for titulo, valor in colunas.items():
        ws.cell(linha_ws, cab.index(titulo) + 1).value = valor
    wb.save(arq)
    return arq


@pytest.mark.parametrize("data", ["13/2030", "marco 30", "02/2030"])
def test_planilha_com_data_ruim_nao_desativa(con, tmp_path, data):
    iid = alvo(con, inicio="2030-03")
    rel = imp.importar(con, planilha_com(con, tmp_path, "Alvo", **{
        "Ativo": "Não", "Desativado a partir de (mês/ano)": data}))
    assert any(a.startswith("Alvo:") for a in rel["avisos"])
    assert linha(con, iid)["ativo"] == 1 and linha(con, iid)["desativado_de"] is None


def test_planilha_nao_reativa_item_que_contaria_duas_vezes(con, tmp_path):
    k = con.execute("INSERT INTO cartoes (nome, fonte) VALUES ('Cartao T', 'importacao')").lastrowid
    antigo = novo_item(con, "Antigo", "essencial", ["1"] * 12, forma_pagamento="cartao", cartao_id=k, ativo=False)
    novo_item(con, "Fatura", "essencial", ["1"] * 12, forma_pagamento="cartao", cartao_id=k,
              valor_de_fatura_cartao_id=k)
    rel = imp.importar(con, planilha_com(con, tmp_path, "Antigo", **{"Ativo": "Sim"}))
    assert any("duas vezes" in a and "continua desativado" in a for a in rel["avisos"])
    assert linha(con, antigo)["ativo"] == 0


def test_planilha_sem_mudanca_nao_acusa_dupla_contagem_do_desativado(con, tmp_path):
    k = con.execute("INSERT INTO cartoes (nome, fonte) VALUES ('Cartao T', 'importacao')").lastrowid
    novo_item(con, "Antigo", "essencial", ["1"] * 12, forma_pagamento="cartao", cartao_id=k, ativo=False)
    novo_item(con, "Fatura", "essencial", ["1"] * 12, forma_pagamento="cartao", cartao_id=k,
              valor_de_fatura_cartao_id=k)
    rel = imp.importar(con, modelo_planilha.exportar(con, 2030, False, tmp_path / "m.xlsx"))
    assert not [a for a in rel["avisos"] if a.startswith("Antigo:") and "duas vezes" in a]


def test_desativado_sem_data_nao_aparece_em_ano_sem_valores_se_tem_valores_em_outro(con):
    iid = novo_item(con, "Alvo", "essencial", ["10"], ano=2031)
    novo_item(con, "Fica", "essencial", ["1"] * 12)
    salvar(con, iid, ativo=False, desativar_a_partir="")
    assert do_ano(con, iid, 2030) is None and do_ano(con, iid, 2031) is not None
