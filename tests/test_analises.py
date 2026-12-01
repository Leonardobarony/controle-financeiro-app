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


def test_realizado_vem_do_organizze(con, base):
    con.executemany("INSERT INTO lancamentos_conta VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", [
        (1, "2030-03-05", "Salario", 150000, "Salario", "Receitas", 1, 0, 0, None),
        (2, "2030-03-10", "Agua", -11000, "Casa", "Casa", 0, 0, 0, None),          # futuro/não pago também conta
        (3, "2030-03-12", "Aporte", -40000, "Reserva", "Investimentos", 1, 0, 0, None),
        (4, "2030-03-10", "Pagto fatura", -48000, None, None, 1, 1, 0, None),   # pagamento de fatura: fora
        (5, "2030-03-15", "Transf", -5000, None, None, 1, 0, 1, None),          # transferência: fora
        (6, "2030-04-01", "Outro mes", -999, "Casa", "Casa", 1, 0, 0, None),
    ])
    r = an.calcular(con, "2030-03", 1, "realizado")
    mar = r["mensal"][0]
    assert (mar["receita"], mar["consumo"], mar["investimentos"], mar["faturas"]) == (150000, 11000, 40000, 48000)
    assert mar["resultado"] == 150000 - (11000 + 40000 + 48000)
    assert mar["poupanca_pct"] == round((150000 - 11000 - 48000) * 100 / 150000, 1)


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


def test_categorias_e_orcamento_do_organizze(con, base):
    from app import faturas
    from tests.test_faturas import APIFalsa
    api_f = APIFalsa()
    api_f.cartoes = lambda: []
    api_f.categorias = lambda: [{"id": 1, "name": "Mercado"}, {"id": 2, "name": "Educacao"},
                                {"id": 9, "name": "Investimentos"}, {"id": 10, "name": "Poupanca", "parent_id": 9}]
    api_f.transacoes = lambda ini, fim: [
        {"id": 1, "date": "2030-03-05", "description": "Feira", "amount_cents": -8000, "category_id": 1, "paid": True},
        {"id": 2, "date": "2030-03-07", "description": "Curso", "amount_cents": -50000, "category_id": 2, "paid": False},
        {"id": 3, "date": "2030-03-08", "description": "Aporte", "amount_cents": -30000, "category_id": 10},
        {"id": 4, "date": "2030-03-10", "description": "Pagto fatura", "amount_cents": -48000, "paid_credit_card_id": 7},
        {"id": 5, "date": "2030-03-11", "description": "Transf", "amount_cents": -1000, "oposite_transaction_id": 99},
        {"id": 6, "date": "2030-03-12", "description": "Salario", "amount_cents": 200000, "category_id": 1},
        {"id": 7, "date": "2030-03-13", "description": "Compra cartao", "amount_cents": -999, "credit_card_id": 5},
    ] if ini.startswith("2030-03") else []
    api_f.orcamentos = lambda ano: [
        {"date": "2030-03-01", "category_id": 1, "activity_type": 0, "amount_in_cents": 60000},
        {"date": "2030-03-01", "category_id": 2, "activity_type": 0, "amount_in_cents": 10000},
        {"date": "2030-03-01", "category_id": 1, "activity_type": 1, "amount_in_cents": 99999},  # receita: fora
    ] if ano == 2030 else []
    faturas.sincronizar(con, api_f, hoje=date(2030, 3, 2))
    r = an.calcular(con, "2030-03", 1, "realizado")
    conta = [x for x in r["lancamentos"] if x["origem"] == "Conta corrente"]
    assert sorted((x["descricao"], x["valor"]) for x in conta) == [("Curso", 50000), ("Feira", 8000)]
    cartao = [x for x in r["lancamentos"] if x["origem"] == "Cartao A"]
    assert sum(x["valor"] for x in cartao) == 47000               # compras da fatura de março
    orc = {o["categoria"]: o for o in r["orcamento_org"]}
    assert (orc["Mercado"]["orcado"], orc["Mercado"]["planejado"]) == (60000, 8000 + 30000)  # conta + cartão
    assert (orc["Educacao"]["orcado"], orc["Educacao"]["planejado"]) == (10000, 50000)
    assert r["tem_organizze"] is True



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
