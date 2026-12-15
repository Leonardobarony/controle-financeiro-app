"""Tela Análises: regras do dashboard original recalculadas em centavos (dados fictícios)."""
from datetime import date

import pytest

from app import analises as an
from app import api, mes as m
from app.api import ErroUsuario
from tests.test_orcamento import novo_item


@pytest.mark.parametrize("parcela, tipo", [
    (None, "avulsa"), ("", "avulsa"), ("1/1", "avulsa"), ("2/10", "parcelada"), ("48/48", "parcelada"),
    ("30/120", "recorrente"), ("x/y", "avulsa"),
])
def test_tipo_compra(parcela, tipo):
    assert an.tipo_compra(parcela) == tipo


def test_poupanca():
    assert an.poupanca_pct(100000, 30000, 20000) == 50.0
    assert an.poupanca_pct(0, 1, 1) is None


def test_meses_do_periodo():
    assert an.meses_do_periodo("2030-11", 3) == [(2030, 11), (2030, 12), (2031, 1)]


@pytest.fixture
def base(con):
    c = con.execute("INSERT INTO cartoes (nome, dia_fechamento, dia_vencimento, limite_cents) "
                    "VALUES ('Cartao A', 3, 10, 50000)").lastrowid
    ids = {
        "cartao": c,
        "renda": novo_item(con, "Renda", "receitas", ["2000"] * 12, dia_vencimento=5),
        "agua": novo_item(con, "Agua", "essencial", ["100"] * 12, dia_vencimento=12, forma_pagamento="boleto"),
        "futebol": novo_item(con, "Futebol", "estilo_vida", ["60"] * 12, dia_vencimento=20, forma_pagamento="pix"),
        "mercado": novo_item(con, "Mercado", "estilo_vida", ["400"] * 12, forma_pagamento="cartao", cartao_id=c),
        "reserva": novo_item(con, "Reserva", "investimentos", ["300"] * 12, dia_vencimento=6, forma_pagamento="debito"),
    }
    # fatura de março/2030 com compras que somam R$ 470,00, mas total registrado R$ 480,00 (divergência)
    fid = con.execute("INSERT INTO faturas (cartao_id, ano, mes, vencimento, fechamento, total_cents, fonte) "
                      "VALUES (?, 2030, 3, '2030-03-10', '2030-03-03', 48000, 'organizze')", (c,)).lastrowid
    for i, (d, desc, v, par, cat) in enumerate([("2030-02-05", "Super", 30000, None, "Mercado"),
                                                 ("2030-02-09", "Loja", 12000, "2/10", "Casa"),
                                                 ("2030-02-12", "Streaming", 5000, "5/200", "Assinaturas")]):
        con.execute("INSERT INTO compras (fatura_id, cartao_id, data, descricao, valor_cents, parcela, categoria, origem_id) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (fid, c, d, desc, v, par, cat, f"t{i}"))
    return ids


def test_previsto_cada_item_onde_e_pago(con, base):
    r = an.calcular(con, "2030-03", 2, "previsto")
    mar = r["mensal"][0]
    assert mar["receita"] == 200000
    # consumo = Agua (boleto) + Futebol (pix); Mercado (cartão) vai para faturas; Reserva = investimentos
    assert (mar["consumo"], mar["faturas"], mar["investimentos"]) == (10000 + 6000, 40000, 30000)
    assert mar["despesa"] == 86000 and mar["resultado"] == 200000 - 86000
    assert mar["poupanca_pct"] == round((200000 - 16000 - 40000) * 100 / 200000, 1)
    assert r["mensal"][1]["acumulado"] == 2 * (200000 - 86000)
    from app import orcamento as orc
    assert mar["resultado"] == orc.totais(orc.itens_do_ano(con, 2030))["sobra"][2]  # bate com o orçamento
    origem = {x["descricao"]: x["origem"] for x in r["lancamentos"] if x["mes"] == "2030-03"}
    assert origem == {"Agua": "Conta corrente", "Futebol": "Conta corrente", "Mercado": "Cartao A"}  # sem investimentos


def _pagar(con, item_id, valor, ano=2030, mes=3):
    m.gerar_mes(con, ano, mes)
    con.execute("UPDATE contas_mes SET status = 'pago', valor_pago_cents = ?, data_pagamento = ? "
                "WHERE item_id = ? AND ano = ? AND mes = ?", (valor, f"{ano}-{mes:02d}-10", item_id, ano, mes))


def test_realizado_vem_do_proprio_app(con, base):
    _pagar(con, base["renda"], 150000)       # recebida com valor diferente do previsto
    _pagar(con, base["agua"], 11000)
    _pagar(con, base["reserva"], 40000)      # investimento pago
    # Futebol continua "a pagar": não conta. Mercado é do cartão: o gasto lançado à mão não soma de novo.
    from app import painel
    painel.lancar_gasto(con, base["mercado"], 2030, 3, 1, 20000)
    # item fora do Controle Semanal e fora do cartão: vale o gasto lançado
    passeio = novo_item(con, "Passeio", "estilo_vida", ["50"] * 12, forma_pagamento="pix", aparece_semanal=False)
    painel.lancar_gasto(con, passeio, 2030, 3, 2, 7000)
    r = an.calcular(con, "2030-03", 1, "realizado")
    mar = r["mensal"][0]
    assert (mar["receita"], mar["consumo"], mar["investimentos"], mar["faturas"]) == (150000, 11000 + 7000, 40000, 48000)
    assert mar["resultado"] == 150000 - (18000 + 40000 + 48000)
    assert mar["poupanca_pct"] == round((150000 - 18000 - 48000) * 100 / 150000, 1)


def test_realizado_sem_nada_pago_fica_vazio(con, base):
    r = an.calcular(con, "2030-05", 1, "realizado")   # nenhuma conta marcada, sem fatura em maio
    assert r["periodo"]["meses"] == ["2030-05"]
    assert (r["mensal"][0]["receita"], r["mensal"][0]["consumo"], r["mensal"][0]["faturas"]) == (0, 0, 0)
    assert r["lancamentos"] == []


def test_tabela_de_cartoes_tipos_limite_e_divergencia(con, base):
    r = an.calcular(con, "2030-03", 1, "realizado")
    linha = r["tabela_cartoes"][0]
    c = linha["cartoes"]["Cartao A"]
    assert (c["fatura"], c["compras"], c["orcado"], c["valor"]) == (48000, 47000, 40000, 48000)
    assert c["divergente"] is True and c["uso_pct"] == 96.0 and c["acima_limite"] is False
    assert c["diferenca_orcado"] == 8000
    assert linha["tipos"] == {"recorrente": 5000, "parcelada": 12000, "avulsa": 30000}
    textos = [a["texto"] for a in r["alertas"] if a["tipo"] == "cartao"]
    assert any("× fatura" in t for t in textos) and any("96% do limite" in t for t in textos)
    assert {x["tipo"] for x in r["compras"]} == {"avulsa", "parcelada", "recorrente"}


def test_acima_do_limite(con, base):
    con.execute("UPDATE cartoes SET limite_cents = 40000 WHERE id = ?", (base["cartao"],))
    r = an.calcular(con, "2030-03", 1, "realizado")
    assert r["tabela_cartoes"][0]["cartoes"]["Cartao A"]["acima_limite"] is True
    assert any("acima do limite" in a["texto"] for a in r["alertas"])


def test_cartoes_previsto_usa_orcado_e_realizado_a_fatura(con, base):
    prev = an.calcular(con, "2030-03", 2, "previsto")["tabela_cartoes"]
    real = an.calcular(con, "2030-03", 2, "realizado")["tabela_cartoes"]
    assert prev[0]["cartoes"]["Cartao A"]["valor"] == 40000      # orçado, mesmo havendo fatura
    assert real[0]["cartoes"]["Cartao A"]["valor"] == 48000      # fatura real
    assert len(real) == 1                                        # abril: sem fatura nem lançamentos, some


def test_resultado_negativo_vira_alerta(con, base):
    novo_item(con, "Grande", "essencial", ["5000"] * 12, dia_vencimento=15, forma_pagamento="boleto")
    r = an.calcular(con, "2030-03", 1, "previsto")
    assert r["mensal"][0]["resultado"] < 0
    assert any("Resultado negativo" in a["texto"] for a in r["alertas"])


def test_limite_do_cartao_manual_e_organizze(con):
    from tests.test_faturas import APIFalsa
    from app import faturas
    cid = con.execute("INSERT INTO cartoes (nome) VALUES ('Cartao Alfa')").lastrowid
    api_f = APIFalsa()
    api_f.cartoes = lambda: [{"id": 101, "name": "Banco Alfa Platinum", "closing_day": 3, "due_day": 10, "limit_cents": 700000}]
    faturas.sincronizar(con, api_f, hoje=date(2030, 3, 2))
    assert con.execute("SELECT limite_cents FROM cartoes WHERE id = ?", (cid,)).fetchone()[0] == 700000
    api.salvar_cartao(con, {}, {"id": cid, "nome": "Cartao Alfa", "fonte": "organizze", "limite": "5.000,00"})
    faturas.sincronizar(con, api_f, hoje=date(2030, 3, 2))
    assert con.execute("SELECT limite_cents, limite_manual FROM cartoes WHERE id = ?", (cid,)).fetchone()[:] == (500000, 1)
    api.salvar_cartao(con, {}, {"id": cid, "nome": "Cartao Alfa", "fonte": "organizze", "limite": ""})
    faturas.sincronizar(con, api_f, hoje=date(2030, 3, 2))
    assert con.execute("SELECT limite_cents FROM cartoes WHERE id = ?", (cid,)).fetchone()[0] == 700000
    with pytest.raises(ErroUsuario):
        api.salvar_cartao(con, {}, {"id": cid, "nome": "Cartao Alfa", "fonte": "organizze", "limite": "abc"})


def test_exportar_excel_das_analises(con, base, tmp_path):
    import openpyxl
    dados = an.calcular(con, "2030-03", 2, "realizado")
    arq = tmp_path / "a.xlsx"
    an.exportar_excel(dados, arq)
    wb = openpyxl.load_workbook(arq)
    assert wb.sheetnames == ["Mensal (Realizado)", "Lançamentos", "Cartão x mês", "Compras", "Alertas"]
    assert wb["Mensal (Realizado)"]["D2"].value == 480.0  # faturas de março
    assert wb["Compras"].max_row == 4


def test_categorias_do_app_orcado_x_realizado(con, base):
    from app import categorias, painel
    casa, lazer, mercado = (categorias.criar(con, n) for n in ("Casa", "Lazer", "Mercado"))
    ligar = lambda item, cat: con.execute("UPDATE itens SET categoria_id = ? WHERE id = ?", (cat, item))
    ligar(base["agua"], casa); ligar(base["futebol"], lazer); ligar(base["mercado"], mercado)
    passeio = novo_item(con, "Passeio", "estilo_vida", ["50"] * 12, forma_pagamento="pix", aparece_semanal=False,
                        categoria_id=lazer)
    painel.lancar_gasto(con, passeio, 2030, 3, 2, 7000)
    _pagar(con, base["agua"], 11000)
    # categoria que vem no arquivo do banco: ligada a uma nossa, a outra ignorada, a terceira sem ligação
    for cat_banco, cid, ign in (("Mercado", mercado, 0), ("Casa", casa, 0), ("Assinaturas", None, 1)):
        con.execute("INSERT INTO categoria_item (categoria, categoria_id, ignorar) VALUES (?, ?, ?)", (cat_banco, cid, ign))
    con.execute("INSERT INTO compras (fatura_id, cartao_id, data, descricao, valor_cents, categoria, origem_id) "
                "SELECT id, cartao_id, '2030-02-20', 'Avulsa', 1000, NULL, 'zz' FROM faturas WHERE mes = 3")
    r = an.calcular(con, "2030-03", 1, "realizado")
    cat = {x["categoria"]: x for x in r["categorias_orc"]}
    assert (cat["Casa"]["orcado"], cat["Casa"]["realizado"]) == (10000, 11000 + 12000)       # conta paga + compra ligada
    assert (cat["Mercado"]["orcado"], cat["Mercado"]["realizado"]) == (40000, 30000)         # orçado do cartão x compra
    assert (cat["Lazer"]["orcado"], cat["Lazer"]["realizado"]) == (6000 + 5000, 7000)        # Futebol + Passeio
    assert cat["Sem categoria"]["realizado"] == 1000 and "Assinaturas" not in cat            # ignorada nem aparece
    assert {x["categoria"] for x in r["lancamentos"]} == {"Casa", "Mercado", "Lazer", "Sem categoria"}
    prev = an.calcular(con, "2030-03", 1, "previsto")  # previsto: ranking por categoria, itens como descrição
    assert {(x["categoria"], x["descricao"]) for x in prev["lancamentos"]} == {
        ("Casa", "Agua"), ("Lazer", "Futebol"), ("Lazer", "Passeio"), ("Mercado", "Mercado")}
    assert {x["categoria"]: x["realizado"] for x in prev["categorias_orc"]} == {x["categoria"]: x["realizado"] for x in r["categorias_orc"]}


def test_meses_sem_dados_nao_aparecem(con, base):
    from app import orcamento as orc
    for mm in (5, 6):
        for it in con.execute("SELECT id FROM itens").fetchall():
            orc.gravar_valor(con, it["id"], 2030, mm, 0)
    r = an.calcular(con, "2030-03", 6, "previsto")
    assert r["periodo"]["meses"] == ["2030-03", "2030-04", "2030-07", "2030-08"]
    assert [x["mes"] for x in r["mensal"]] == r["periodo"]["meses"]
    assert len(r["tabela_cartoes"]) == 4 and r["kpis"]["periodo"]["meses"] == 4



def test_previsto_ignora_meses_que_so_tem_fatura_real(con, base):
    from app import orcamento as orc
    for it in con.execute("SELECT id FROM itens").fetchall():
        orc.gravar_valor(con, it["id"], 2030, 3, 0)   # março sem orçamento, mas com fatura real (fixture)
    r = an.calcular(con, "2030-03", 2, "previsto")
    assert r["periodo"]["meses"] == ["2030-04"]
    assert r["compras"] == []                         # compras de março somem junto com o mês
    assert r["kpis"]["mes"]["receita"] == 0           # KPI do mês continua sendo março (vazio), não abril
    real = an.calcular(con, "2030-03", 2, "realizado")
    assert real["periodo"]["meses"] == ["2030-03"]
    assert {c["mes"] for c in real["compras"]} == {"2030-03"}


def test_investimentos_entram_no_orcado_x_realizado_mas_nao_no_ranking(con, base):
    from app import categorias
    inv = categorias.criar(con, "Investimentos")
    con.execute("UPDATE itens SET categoria_id = ? WHERE id = ?", (inv, base["reserva"]))
    con.execute("INSERT INTO categoria_item (categoria, categoria_id) VALUES ('Aplicacao', ?)", (inv,))
    _pagar(con, base["reserva"], 35000)
    con.execute("INSERT INTO compras (fatura_id, cartao_id, data, descricao, valor_cents, categoria, origem_id) "
                "SELECT id, cartao_id, '2030-02-20', 'Capitalizacao', 7751, 'Aplicacao', 'cap' FROM faturas WHERE mes = 3")
    r = an.calcular(con, "2030-03", 1, "realizado")
    cat = {x["categoria"]: x for x in r["categorias_orc"]}
    assert (cat["Investimentos"]["orcado"], cat["Investimentos"]["realizado"]) == (30000, 35000 + 7751)  # conta paga + cartão
    assert "Reserva" not in {x["descricao"] for x in r["lancamentos"]}      # investimento pago não vai para o ranking
    assert r["mensal"][0]["investimentos"] == 35000                         # e o total de investimentos não mudou
