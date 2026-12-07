"""Regras do orçamento anual: sobra, %, período, parcelas, copiar/reajustar, ano seguinte, itens livres."""
from decimal import Decimal

import openpyxl
import pytest

from app import api_orcamento as ao
from app import backup, modelo_planilha
from app import orcamento as orc
from app.api import ErroUsuario


def novo_item(con, nome, grupo, valores=None, ano=2030, **extra):
    corpo = {"nome": nome, "grupo": grupo, "ano": ano, "valores": valores or [], **extra}
    return ao.salvar_item(con, {}, corpo)["id"]


def tot(con, ano=2030):
    return orc.totais(orc.itens_do_ano(con, ano))


# ---------------------------------------------------------------- sobra e percentuais
def test_sobra_e_percentuais(con):
    novo_item(con, "Renda", "receitas", ["1.000,00"] * 12)
    novo_item(con, "Aluguel", "essencial", ["400"] * 12)
    novo_item(con, "Lazer", "estilo_vida", ["100,50"] * 12)
    novo_item(con, "Poupanca", "investimentos", ["200"] * 12)
    t = tot(con)
    assert t["receita"][0] == 100000
    assert t["gastos"][0] == 40000 + 10050 + 20000
    assert t["sobra"][0] == 100000 - 70050
    assert t["percentual"]["essencial"][0] == 40.0
    assert t["percentual"]["estilo_vida"][0] == 10.1  # 10,05% arredondado
    assert t["ano"]["sobra"] == 12 * 29950


def test_sobra_negativa_e_receita_zero(con):
    novo_item(con, "Aluguel", "essencial", ["500"])
    t = tot(con)
    assert t["sobra"][0] == -50000
    assert t["percentual"]["essencial"][0] is None  # sem receita não há %


def test_cartao_conta_na_sobra(con):
    cartao = con.execute("INSERT INTO cartoes (nome) VALUES ('Cartao Teste')").lastrowid
    novo_item(con, "Renda", "receitas", ["1000"])
    novo_item(con, "Fatura antiga", "essencial", ["300"], forma_pagamento="cartao", cartao_id=cartao)
    assert tot(con)["sobra"][0] == 70000


# ---------------------------------------------------------------- período
def test_periodo_limita_os_meses(con):
    novo_item(con, "Curso", "essencial", ["100"] * 12, inicio="2030-03", meses=4)
    it = con.execute("SELECT * FROM itens WHERE nome = 'Curso'").fetchone()
    assert (it["inicio"], it["fim"]) == ("2030-03", "2030-06")
    t = tot(con)
    assert t["grupos"]["essencial"] == [0, 0, 10000, 10000, 10000, 10000, 0, 0, 0, 0, 0, 0]


def test_periodo_invalido(con):
    with pytest.raises(ErroUsuario):
        novo_item(con, "X", "essencial", inicio="2030-05", fim="2030-02")
    with pytest.raises(ErroUsuario):
        novo_item(con, "X", "essencial", meses=3)  # nº de meses sem início


def test_periodo_que_cruza_o_ano(con):
    novo_item(con, "Y", "essencial", ["10"] * 12, inicio="2029-11", meses=4)  # nov/29 a fev/30
    assert tot(con)["grupos"]["essencial"][:3] == [1000, 1000, 0]


# ---------------------------------------------------------------- parcelas no mês
def P(dia, valor=None, pct=None):
    return {"dia": dia, "valor_cents": valor, "percentual_bp": pct}


def test_dividir_fixo_mais_restante():
    assert orc.dividir(135000, [P(5, 65000), P(20)], 5) == [(5, 65000), (20, 70000)]


def test_dividir_mes_com_valor_menor_que_a_parcela_fixa():
    assert orc.dividir(65000, [P(5, 65000), P(20)], 5) == [(5, 65000)]
    assert orc.dividir(40000, [P(5, 65000), P(20)], 5) == [(5, 40000)]


def test_dividir_percentual():
    assert orc.dividir(1500001, [P(5, pct=5000), P(20)], 5) == [(5, 750001), (20, 750000)]
    # percentuais sem "restante": a sobra de arredondamento vai para a última
    assert orc.dividir(1001, [P(5, pct=3333), P(15, pct=3333), P(25, pct=3334)], 5) == [(5, 334), (15, 334), (25, 333)]


def test_dividir_sem_parcelas_e_zero():
    assert orc.dividir(1000, [], 10) == [(10, 1000)]
    assert orc.dividir(0, [], 10) == []
    assert sum(v for _, v in orc.dividir(98765, [P(1, 100), P(2, pct=2500), P(3)], 1)) == 98765


def test_salvar_item_com_parcelas_e_recebimento(con):
    iid = novo_item(con, "Renda", "receitas", parcelas=[{"dia": 5, "tipo": "percentual", "valor": "50"},
                                                         {"dia": 20, "tipo": "restante"}],
                    forma_recebimento="transferencia")
    it = con.execute("SELECT * FROM itens WHERE id = ?", (iid,)).fetchone()
    assert it["dia_vencimento"] == 5 and it["forma_recebimento"] == "transferencia" and it["forma_pagamento"] is None
    ps = [tuple(r) for r in con.execute("SELECT dia, valor_cents, percentual_bp FROM item_parcelas WHERE item_id = ?", (iid,))]
    assert ps == [(5, None, 5000), (20, None, None)]
    # voltar para um dia só remove as parcelas
    ao.salvar_item(con, {}, {"id": iid, "nome": "Renda", "grupo": "receitas", "dia_vencimento": 10})
    assert con.execute("SELECT COUNT(*) FROM item_parcelas WHERE item_id = ?", (iid,)).fetchone()[0] == 0


def test_parcelas_invalidas(con):
    with pytest.raises(ErroUsuario):
        novo_item(con, "X", "essencial", parcelas=[{"dia": 5, "tipo": "restante"}, {"dia": 9, "tipo": "restante"}])
    with pytest.raises(ErroUsuario):
        novo_item(con, "X", "essencial", parcelas=[{"dia": 40, "tipo": "valor", "valor": "1"}])
    with pytest.raises(ErroUsuario):
        novo_item(con, "X", "essencial", parcelas=[{"dia": 4, "tipo": "percentual", "valor": "150"}])


# ---------------------------------------------------------------- ações nos valores
def test_copiar_para_os_meses_seguintes(con):
    iid = novo_item(con, "A", "essencial", ["1", "2", "3", "4"])
    orc.copiar_para_seguintes(con, iid, 2030, 3)
    assert [orc.valor(con, iid, 2030, m) for m in range(1, 13)] == [100, 200] + [300] * 10


def test_reajustar_percentual_e_valor(con):
    iid = novo_item(con, "A", "essencial", ["100"] * 12)
    orc.reajustar(con, iid, 2030, 7, percentual=Decimal("5"))
    assert orc.valor(con, iid, 2030, 6) == 10000 and orc.valor(con, iid, 2030, 7) == 10500
    orc.reajustar(con, iid, 2030, 11, novo_valor=12345)
    assert [orc.valor(con, iid, 2030, m) for m in (10, 11, 12)] == [10500, 12345, 12345]


def test_criar_ano_seguinte(con):
    a = novo_item(con, "A", "essencial", ["10", "20"])
    b = novo_item(con, "B", "essencial", ["5"])
    ao.salvar_item(con, {}, {"id": b, "nome": "B", "grupo": "essencial", "ativo": False})
    assert orc.criar_ano_seguinte(con, 2030) == 1  # só itens ativos
    assert orc.valor(con, a, 2031, 2) == 2000 and orc.valor(con, b, 2031, 1) == 0
    with pytest.raises(ValueError):
        orc.criar_ano_seguinte(con, 2030)  # 2031 já tem valores


# ---------------------------------------------------------------- itens livres
def test_renomear_e_mover_de_grupo(con):
    a = novo_item(con, "A", "essencial", ["10"])
    novo_item(con, "C", "estilo_vida", ["30"])
    ao.salvar_item(con, {}, {"id": a, "nome": "A renomeado", "grupo": "estilo_vida"})
    it = con.execute("SELECT * FROM itens WHERE id = ?", (a,)).fetchone()
    assert it["nome"] == "A renomeado" and it["grupo"] == "estilo_vida"
    assert orc.valor(con, a, 2030, 1) == 1000  # histórico acompanha o item
    assert tot(con)["grupos"]["estilo_vida"][0] == 4000


def nomes_do_grupo(con, grupo="essencial"):
    tela = ao.ver_orcamento(con, {"ano": 2030}, None)
    return [i["nome"] for g in tela["grupos"] if g["codigo"] == grupo for i in g["itens"]]


def test_ordem_alfabetica_ignora_acentos_e_maiusculas(con):
    for nome in ("zebra", "Água mineral", "agua", "Beta_extra", "Beta", "Beta casa", "ÉGUA"):
        novo_item(con, nome, "essencial", ["1"])
    assert nomes_do_grupo(con) == ["agua", "Água mineral", "Beta", "Beta casa", "Beta_extra", "ÉGUA", "zebra"]


def test_outros_fica_por_ultimo_so_com_o_nome_exato(con):
    for nome in ("Seguro", "  OUTROS ", "Imposto", "Outros gastos", "Convênio"):
        novo_item(con, nome, "essencial", ["1"])
    novo_item(con, "Zelador", "essencial", ["1"])
    assert nomes_do_grupo(con) == ["Convênio", "Imposto", "Outros gastos", "Seguro", "Zelador", "OUTROS"]


def test_item_renomeado_muda_de_posicao(con):
    a = novo_item(con, "Alfa", "essencial", ["1"])
    novo_item(con, "Meio", "essencial", ["1"])
    ao.salvar_item(con, {}, {"id": a, "nome": "Zulu", "grupo": "essencial"})
    assert nomes_do_grupo(con) == ["Meio", "Zulu"]


def test_exportacoes_em_excel_na_mesma_ordem(con, tmp_path):
    for nome in ("Outros", "Beta", "álamo"):
        novo_item(con, nome, "essencial", ["1"])
    for gerar, arquivo in ((backup.exportar_excel, "a.xlsx"),
                           (lambda c, d: modelo_planilha.exportar(c, 2030, False, d), "b.xlsx")):
        gerar(con, tmp_path / arquivo)
        ws = openpyxl.load_workbook(tmp_path / arquivo)["Orçamento_2030"]
        coluna = [c.value for c in ws["A"] if c.value in ("Outros", "Beta", "álamo")]
        assert coluna == ["álamo", "Beta", "Outros"]


def test_desativar_mantem_historico(con):
    a = novo_item(con, "A", "essencial", ["10"] * 12)
    ao.salvar_item(con, {}, {"id": a, "nome": "A", "grupo": "essencial", "ativo": False,
                             "desativar_a_partir": "2030-05"})
    it = con.execute("SELECT * FROM itens WHERE id = ?", (a,)).fetchone()
    assert it["ativo"] == 0 and it["fim"] == "2030-04"
    assert tot(con)["grupos"]["essencial"] == [1000] * 4 + [0] * 8
    assert orc.valor(con, a, 2030, 8) == 1000  # valores não foram apagados
    assert [i["nome"] for i in orc.itens_do_ano(con, 2030)] == ["A"]   # ainda aparece em 2030
    assert orc.itens_do_ano(con, 2031) == []                            # e some dos anos seguintes


def test_forma_de_pagamento_no_cadastro(con):
    with pytest.raises(ErroUsuario):
        novo_item(con, "X", "essencial", forma_pagamento="cartao", cartao_id=999)
    iid = novo_item(con, "X", "essencial", forma_pagamento="pix", forma_recebimento="pix")
    it = con.execute("SELECT * FROM itens WHERE id = ?", (iid,)).fetchone()
    assert (it["forma_pagamento"], it["forma_recebimento"]) == ("pix", None)


def test_valor_invalido_na_celula(con):
    iid = novo_item(con, "A", "essencial")
    with pytest.raises(ErroUsuario):
        ao.salvar_valor(con, {}, {"item_id": iid, "ano": 2030, "mes": 1, "valor": "abc"})
    r = ao.salvar_valor(con, {}, {"item_id": iid, "ano": 2030, "mes": 1, "valor": "1.234,56"})
    assert r["totais"]["grupos"]["essencial"][0] == 123456


def test_valor_vem_da_fatura_do_cartao(con):
    from datetime import date
    from app import faturas
    from tests.test_faturas import APIFalsa
    # cartão desativado: a fatura não entra na sobra pelo cartão, só pelo item (sem dupla contagem)
    mae = con.execute("INSERT INTO cartoes (nome, fonte, ativo) VALUES ('Cartao Outra Pessoa', 'importacao', 0)").lastrowid
    iid = novo_item(con, "Fatura de outra pessoa", "essencial", ["999"] * 12, dia_vencimento=10, forma_pagamento="pix")
    # ligar: os meses com fatura recebem o total; os outros ficam como estavam
    con.execute("INSERT INTO faturas (cartao_id, ano, mes, total_cents, fonte) VALUES (?, 2030, 3, 123456, 'importacao')", (mae,))
    ao.salvar_item(con, {}, {"id": iid, "nome": "Fatura de outra pessoa", "grupo": "essencial", "dia_vencimento": 10,
                             "forma_pagamento": "pix", "valor_de_fatura_cartao_id": mae})
    assert orc.valor(con, iid, 2030, 3) == 123456 and orc.valor(con, iid, 2030, 4) == 99900
    it = next(i for i in orc.itens_do_ano(con, 2030) if i["id"] == iid)
    assert it["fontes"][2] == "organizze" and it["fontes"][3] is None
    # a forma continua Pix: no Previsto entra uma vez só (consumo), o cartão não tem orçado
    assert it["forma_pagamento"] == "pix"
    # atualização do Organizze troca o que foi digitado no mês com fatura
    ao.salvar_valor(con, {}, {"item_id": iid, "ano": 2030, "mes": 3, "valor": "1"})
    assert orc.valor(con, iid, 2030, 3) == 100
    faturas.sincronizar(con, APIFalsa(), hoje=date(2030, 3, 2))   # a atualização reaplica as faturas
    assert orc.valor(con, iid, 2030, 3) == 123456
    # tirar a ligação: valores ficam, mas deixam de ser "do Organizze"
    ao.salvar_item(con, {}, {"id": iid, "nome": "Fatura de outra pessoa", "grupo": "essencial", "dia_vencimento": 10,
                             "forma_pagamento": "pix"})
    con.execute("UPDATE faturas SET total_cents = 1 WHERE cartao_id = ?", (mae,))
    orc.aplicar_valores_de_fatura(con)
    assert orc.valor(con, iid, 2030, 3) == 123456
    assert next(i for i in orc.itens_do_ano(con, 2030) if i["id"] == iid)["fontes"][2] is None


def _fatura(con, cartao, mes, total, fechamento, fonte="organizze"):
    con.execute("INSERT INTO faturas (cartao_id, ano, mes, fechamento, total_cents, fonte) VALUES (?, 2030, ?, ?, ?, ?)",
                (cartao, mes, fechamento, total, fonte))


def test_fatura_so_fechada_e_positiva_substitui_o_orcado(con):
    from datetime import date
    k = con.execute("INSERT INTO cartoes (nome) VALUES ('Cartao K')").lastrowid
    iid = novo_item(con, "Fatura K", "essencial", ["1500"] * 12, forma_pagamento="cartao", cartao_id=k)
    _fatura(con, k, 3, 200000, "2030-03-03")   # fechada
    _fatura(con, k, 4, 8000, "2030-04-03")     # aberta (prévia)
    _fatura(con, k, 5, 0, "2030-05-03")        # futura, zerada
    _fatura(con, k, 6, -5000, "2030-02-03")    # crédito
    con.execute("UPDATE itens SET valor_de_fatura_cartao_id = ? WHERE id = ?", (k, iid))
    hoje = date(2030, 3, 20)
    assert orc.aplicar_valores_de_fatura(con, hoje=hoje) == 1
    assert [orc.valor(con, iid, 2030, mm) for mm in (3, 4, 5, 6)] == [200000, 150000, 150000, 150000]
    assert orc.aplicar_valores_de_fatura(con, hoje=hoje) == 0          # nada mudou: conta zero
    assert orc.aplicar_valores_de_fatura(con, hoje=date(2030, 4, 4)) == 1   # abril fechou
    assert orc.valor(con, iid, 2030, 4) == 8000


def test_item_novo_ligado_fica_com_a_fatura_fechada(con):
    k = con.execute("INSERT INTO cartoes (nome) VALUES ('Cartao K')").lastrowid
    _fatura(con, k, 3, 123456, "2020-01-01")
    iid = novo_item(con, "Fatura K", "essencial", ["500"] * 12, forma_pagamento="cartao", cartao_id=k,
                    valor_de_fatura_cartao_id=k)
    assert orc.valor(con, iid, 2030, 3) == 123456 and orc.valor(con, iid, 2030, 4) == 50000
    assert next(i for i in orc.itens_do_ano(con, 2030) if i["id"] == iid)["fontes"][2] == "organizze"


def test_ligar_fatura_de_cartao_ativo_sem_pagar_nele_e_recusado(con):
    k = con.execute("INSERT INTO cartoes (nome) VALUES ('Cartao K')").lastrowid
    outro = con.execute("INSERT INTO cartoes (nome) VALUES ('Cartao J')").lastrowid
    with pytest.raises(ErroUsuario, match="já entra no orçamento"):
        novo_item(con, "Pix fatura", "essencial", ["1"] * 12, forma_pagamento="pix", valor_de_fatura_cartao_id=k)
    with pytest.raises(ErroUsuario, match="já entra no orçamento"):
        novo_item(con, "Outro", "essencial", ["1"] * 12, forma_pagamento="cartao", cartao_id=outro,
                  valor_de_fatura_cartao_id=k)
    with pytest.raises(ErroUsuario):
        novo_item(con, "Id ruim", "essencial", forma_pagamento="pix", valor_de_fatura_cartao_id="abc")


def test_trocar_o_cartao_ligado_limpa_a_marca_do_antigo(con):
    a = con.execute("INSERT INTO cartoes (nome, ativo) VALUES ('Cartao A', 0)").lastrowid
    b = con.execute("INSERT INTO cartoes (nome, ativo) VALUES ('Cartao B', 0)").lastrowid
    _fatura(con, a, 1, 1000, "2020-01-01")
    _fatura(con, b, 3, 3000, "2020-01-01")
    corpo = {"nome": "Fatura", "grupo": "essencial", "forma_pagamento": "pix"}
    iid = novo_item(con, valores=["9"] * 12, valor_de_fatura_cartao_id=a, **corpo)
    ao.salvar_item(con, {}, {"id": iid, **corpo, "valor_de_fatura_cartao_id": b})
    fontes = next(i for i in orc.itens_do_ano(con, 2030) if i["id"] == iid)["fontes"]
    assert fontes[0] is None and fontes[2] == "organizze"
    assert orc.valor(con, iid, 2030, 1) == 1000   # o valor fica; só deixa de ser "do Organizze"


def test_marca_antiga_de_fatura_aberta_e_removida_e_organizze_sem_fechamento(con):
    from datetime import date
    k = con.execute("INSERT INTO cartoes (nome) VALUES ('Cartao K')").lastrowid
    iid = novo_item(con, "Fatura K", "essencial", ["1500"] * 12, forma_pagamento="cartao", cartao_id=k)
    con.execute("UPDATE itens SET valor_de_fatura_cartao_id = ? WHERE id = ?", (k, iid))
    _fatura(con, k, 4, 8000, "2030-04-03")                  # aberta, gravada pela versão antiga
    orc.gravar_valor(con, iid, 2030, 4, 8000, "organizze")
    con.execute("INSERT INTO faturas (cartao_id, ano, mes, vencimento, total_cents, fonte) "
                "VALUES (?, 2030, 2, '2030-02-10', 7000, 'organizze')", (k,))   # sem fechamento, já venceu
    assert orc.aplicar_valores_de_fatura(con, hoje=date(2030, 3, 20)) == 2
    fontes = next(i for i in orc.itens_do_ano(con, 2030) if i["id"] == iid)["fontes"]
    assert fontes[3] is None and orc.valor(con, iid, 2030, 4) == 8000   # perde a marca, valor fica para revisar
    assert fontes[1] == "organizze" and orc.valor(con, iid, 2030, 2) == 7000


def test_item_antigo_ligado_continua_editavel(con):
    k = con.execute("INSERT INTO cartoes (nome) VALUES ('Cartao K')").lastrowid
    iid = novo_item(con, "Pix fatura", "essencial", ["1"] * 12, forma_pagamento="pix")
    con.execute("UPDATE itens SET valor_de_fatura_cartao_id = ? WHERE id = ?", (k, iid))  # ligado na versão antiga
    ao.salvar_item(con, {}, {"id": iid, "nome": "Pix fatura (renomeado)", "grupo": "essencial",
                             "forma_pagamento": "pix", "valor_de_fatura_cartao_id": k})
    assert con.execute("SELECT nome FROM itens WHERE id = ?", (iid,)).fetchone()[0] == "Pix fatura (renomeado)"


def test_cartao_com_item_fatura_nao_aceita_outros_itens(con):
    k = con.execute("INSERT INTO cartoes (nome) VALUES ('Cartao K')").lastrowid
    fat = novo_item(con, "Fatura K", "essencial", ["1500"] * 12, forma_pagamento="cartao", cartao_id=k,
                    valor_de_fatura_cartao_id=k)
    # item comum pago no mesmo cartão: recusado
    with pytest.raises(ErroUsuario, match="representa a fatura inteira"):
        novo_item(con, "Mercado", "estilo_vida", ["400"] * 12, forma_pagamento="cartao", cartao_id=k)
    # desativado sem fim continua somando no orçado do cartão: também recusado
    with pytest.raises(ErroUsuario, match="representa a fatura inteira"):
        novo_item(con, "Antigo", "estilo_vida", ["1"] * 12, forma_pagamento="cartao", cartao_id=k, ativo=False)
    # o próprio item fatura continua editável
    ao.salvar_item(con, {}, {"id": fat, "nome": "Fatura K (renomeada)", "grupo": "essencial",
                             "forma_pagamento": "cartao", "cartao_id": k, "valor_de_fatura_cartao_id": k})
    # ligar a fatura num cartão que já tem itens pagos: recusado
    j = con.execute("INSERT INTO cartoes (nome) VALUES ('Cartao J')").lastrowid
    novo_item(con, "Feira", "estilo_vida", ["50"] * 12, forma_pagamento="cartao", cartao_id=j)
    with pytest.raises(ErroUsuario, match="já tem itens pagos nele"):
        novo_item(con, "Fatura J", "essencial", ["1"] * 12, forma_pagamento="cartao", cartao_id=j,
                  valor_de_fatura_cartao_id=j)


def test_revisao_da_forma_tambem_tem_a_trava(con):
    from app import api
    k = con.execute("INSERT INTO cartoes (nome) VALUES ('Cartao K')").lastrowid
    novo_item(con, "Fatura K", "essencial", ["1500"] * 12, forma_pagamento="cartao", cartao_id=k,
              valor_de_fatura_cartao_id=k)
    outro = novo_item(con, "Mercado", "estilo_vida", ["400"] * 12, forma_pagamento="pix")
    with pytest.raises(ErroUsuario, match="contaria duas vezes"):
        api.salvar_revisao(con, {}, {"itens": [{"id": outro, "forma": "cartao", "cartao_id": k}]})
    assert con.execute("SELECT forma_pagamento FROM itens WHERE id = ?", (outro,)).fetchone()[0] == "pix"


def test_trava_so_vale_no_mesmo_periodo(con):
    j = con.execute("INSERT INTO cartoes (nome) VALUES ('Cartao J')").lastrowid
    novo_item(con, "Parcela TV", "essencial", ["100"] * 6, forma_pagamento="cartao", cartao_id=j,
              inicio="2029-01", fim="2029-12")
    fat = novo_item(con, "Fatura J", "essencial", ["1"] * 12, forma_pagamento="cartao", cartao_id=j,
                    valor_de_fatura_cartao_id=j, inicio="2030-01")          # não cruza: aceito
    with pytest.raises(ErroUsuario, match="mesmo período"):
        ao.salvar_item(con, {}, {"id": fat, "nome": "Fatura J", "grupo": "essencial", "forma_pagamento": "cartao",
                                 "cartao_id": j, "valor_de_fatura_cartao_id": j, "inicio": "2029-06"})


def test_revisao_nao_trava_por_conflito_antigo_de_outro_cartao(con):
    from app import api
    k = con.execute("INSERT INTO cartoes (nome) VALUES ('Cartao K')").lastrowid
    f = novo_item(con, "Fatura K", "essencial", ["1"] * 12, forma_pagamento="cartao", cartao_id=k)
    novo_item(con, "Mercado", "estilo_vida", ["1"] * 12, forma_pagamento="cartao", cartao_id=k)
    con.execute("UPDATE itens SET valor_de_fatura_cartao_id = ? WHERE id = ?", (k, f))   # conflito de versão antiga
    agua = novo_item(con, "Agua", "essencial", ["1"] * 12, forma_pagamento="boleto")
    api.salvar_revisao(con, {}, {"itens": [{"id": agua, "forma": "pix"}]})
    assert con.execute("SELECT forma_pagamento FROM itens WHERE id = ?", (agua,)).fetchone()[0] == "pix"
