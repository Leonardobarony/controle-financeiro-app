"""Cada orçamento anual mostra só os itens que valem naquele ano."""
import openpyxl
import pytest

from app import api_orcamento as ao, backup, importar_planilha as imp, modelo_planilha
from app import orcamento as orc
from tests.test_orcamento import novo_item


def nomes(con, ano):
    return [i["nome"] for i in orc.itens_do_ano(con, ano)]


@pytest.mark.parametrize("inicio, fim, em2030, em2031", [
    ("2030-02", "2030-10", True, False),
    (None, "2030-02", True, False),
    ("2030-01", "2030-12", True, False),
    ("2031-01", None, False, True),
    (None, None, True, True),
    (None, "2030-05", True, False),       # desativado a partir de jun/2030
    ("2030-12", "2031-01", True, True),
])
def test_regra_do_periodo(inicio, fim, em2030, em2031):
    item = {"inicio": inicio, "fim": fim, "ativo": 1, "desativado_de": None}
    assert (orc.item_vale_no_ano(item, 2030), orc.item_vale_no_ano(item, 2031)) == (em2030, em2031)


def test_grade_so_com_os_itens_do_ano_sem_mudar_os_totais(con):
    novo_item(con, "Sempre", "essencial", ["10"] * 12)
    novo_item(con, "So 2030", "essencial", ["20"] * 12, inicio="2030-02", fim="2030-10")
    novo_item(con, "Desde 2031", "essencial", ["30"] * 12, inicio="2031-01")
    assert nomes(con, 2030) == ["Sempre", "So 2030"]
    assert nomes(con, 2031) == ["Desde 2031", "Sempre"]
    assert orc.totais(orc.itens_do_ano(con, 2030))["ano"]["essencial"] == 12 * 1000 + 9 * 2000


def desativar(con, item_id, a_partir, **extra):
    return ao.salvar_item(con, {}, {"id": item_id, "nome": "Alvo", "grupo": "essencial", "ativo": False,
                                    "desativar_a_partir": a_partir, **extra})


def test_salvar_avisa_quando_o_item_sai_do_ano_da_tela(con):
    iid = novo_item(con, "Alvo", "essencial", ["10"] * 12)
    corpo = {"id": iid, "nome": "Alvo", "grupo": "essencial", "ano_tela": 2031}
    r = ao.salvar_item(con, {}, {**corpo, "fim": "2030-10"})
    assert r["aviso"] == "Alvo termina em out/2030 e não faz parte de 2031. Continua no orçamento de 2030."
    r = ao.salvar_item(con, {}, {**corpo, "inicio": "2032-03"})
    assert r["aviso"] == "Alvo começa em mar/2032 e não faz parte de 2031."
    assert "aviso" not in ao.salvar_item(con, {}, corpo)
    # o ano em que o item termina não tem orçamento: não promete que ele está lá
    r = ao.salvar_item(con, {}, {**corpo, "fim": "2029-06"})
    assert r["aviso"] == "Alvo termina em jun/2029 e não faz parte de 2031."


def test_criar_ano_leva_so_os_itens_e_meses_que_valem(con):
    sempre = novo_item(con, "Sempre", "essencial", ["10"] * 12)
    acaba = novo_item(con, "Acaba em 2030", "essencial", ["20"] * 12, fim="2030-10")
    parcial = novo_item(con, "Vai ate marco", "essencial", ["30"] * 12, fim="2031-03")
    assert orc.criar_ano_seguinte(con, 2030) == 2
    assert [orc.valor_digitado(con, sempre, 2031, m) for m in (1, 12)] == [1000, 1000]
    assert con.execute("SELECT COUNT(*) FROM orcamento WHERE item_id = ? AND ano = 2031", (acaba,)).fetchone()[0] == 0
    assert [orc.valor_digitado(con, parcial, 2031, m) for m in (3, 4)] == [3000, 0]
    assert nomes(con, 2031) == ["Sempre", "Vai ate marco"]


def test_criar_ano_leva_item_desativado_que_ainda_vale_no_ano_novo(con):
    iid = novo_item(con, "Alvo", "essencial", ["10"] * 12)
    desativar(con, iid, "2031-06")
    orc.criar_ano_seguinte(con, 2030)
    assert [orc.valor_digitado(con, iid, 2031, m) for m in (5, 6)] == [1000, 0]


def test_exportar_so_os_itens_do_ano(con, tmp_path):
    novo_item(con, "Sempre", "essencial", ["10"] * 12)
    novo_item(con, "Desde 2031", "essencial", ["30"] * 12, inicio="2031-01")
    for caminho in (modelo_planilha.exportar(con, 2030, False, tmp_path / "modelo.xlsx"),
                    backup.exportar_excel(con, tmp_path / "tudo.xlsx")):
        coluna = [c.value for c in openpyxl.load_workbook(caminho)["Orçamento_2030"]["A"]]
        assert "Sempre" in coluna and "Desde 2031" not in coluna


def test_item_novo_da_planilha_de_ano_posterior_comeca_em_janeiro_dele(con, planilha):
    antigo = novo_item(con, "Conta Agua", "essencial", ["1"] * 12, ano=2029)  # já existe: não muda
    imp.importar(con, planilha)
    inicio = dict(con.execute("SELECT nome, inicio FROM itens").fetchall())
    assert inicio["Mercado"] == "2030-01"
    assert con.execute("SELECT inicio FROM itens WHERE id = ?", (antigo,)).fetchone()[0] is None


def test_primeiro_ano_importado_nao_limita_os_itens(con, planilha):
    """Sem orçamento anterior não há de onde escondê-los, e importar um ano antigo depois funciona."""
    imp.importar(con, planilha)
    assert con.execute("SELECT COUNT(*) FROM itens WHERE inicio IS NOT NULL").fetchone()[0] == 0


def test_trava_de_dupla_contagem_considera_o_inicio_do_item_novo(con, tmp_path):
    k = con.execute("INSERT INTO cartoes (nome, fonte) VALUES ('Cartao Teste', 'importacao')").lastrowid
    novo_item(con, "Compra", "essencial", ["1"] * 12, forma_pagamento="cartao", cartao_id=k)
    arq = modelo_planilha.exportar(con, 2030, False, tmp_path / "m.xlsx")
    con.execute("DELETE FROM orcamento")
    con.execute("DELETE FROM itens")
    novo_item(con, "Fatura", "essencial", ["1"] * 12, ano=2029, fim="2029-12",
              forma_pagamento="cartao", cartao_id=k, valor_de_fatura_cartao_id=k)
    rel = imp.importar(con, arq)
    assert not [a for a in rel["avisos"] if "duas vezes" in a]
    assert con.execute("SELECT cartao_id, inicio FROM itens WHERE nome = 'Compra'").fetchone()[:] == (k, "2030-01")


# ---------------------------------------------------------------- ajuste dos dados que já existem
def cenario_antigo(con):
    novo_item(con, "Desde sempre", "essencial", ["10"] * 12)
    novo_item(con, "Sem valores", "essencial")
    novo_item(con, "Com inicio", "essencial", ["10"] * 12, ano=2031, inicio="2031-01")
    return novo_item(con, "Criado depois", "essencial", ["0", "0", "50"], ano=2031)


def test_lista_os_itens_que_vao_ganhar_inicio_sem_gravar(con):
    iid = cenario_antigo(con)
    antes = list(con.iterdump())
    assert orc.itens_sem_inicio(con) == [{"id": iid, "nome": "Criado depois", "grupo": "essencial",
                                          "inicio": "2031-03"}]
    assert list(con.iterdump()) == antes


def test_ajuste_copia_o_banco_grava_uma_vez_e_nao_apaga_valores(con):
    iid = cenario_antigo(con)
    valores = con.execute("SELECT COUNT(*), SUM(valor_cents) FROM orcamento").fetchone()[:]
    copia, ajustados = backup.ajustar_inicio_dos_itens(con)
    assert copia.is_file() and [a["id"] for a in ajustados] == [iid]
    assert con.execute("SELECT inicio FROM itens WHERE id = ?", (iid,)).fetchone()[0] == "2031-03"
    assert "Criado depois" not in nomes(con, 2030)
    assert con.execute("SELECT COUNT(*), SUM(valor_cents) FROM orcamento").fetchone()[:] == valores
    con.execute("UPDATE itens SET inicio = NULL WHERE id = ?", (iid,))
    assert backup.ajustar_inicio_dos_itens(con) == (None, [])  # roda uma vez só


def test_lista_inclui_item_criado_depois_que_ja_tem_fim(con):
    novo_item(con, "Desde sempre", "essencial", ["10"] * 12)
    iid = novo_item(con, "Curto", "essencial", ["50"], ano=2031, fim="2031-06")
    assert [(i["id"], i["inicio"]) for i in orc.itens_sem_inicio(con)] == [(iid, "2031-01")]


def test_importacao_avisa_valores_em_ano_fora_do_periodo(con, planilha):
    novo_item(con, "Conta Agua", "essencial", inicio="2031-01", ano=2031)
    rel = imp.importar(con, planilha)
    assert "Conta Agua: o período do item não inclui 2030, então os valores não aparecem nesse ano." in rel["avisos"]
