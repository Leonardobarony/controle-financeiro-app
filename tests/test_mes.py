"""Controle Semanal: geração do mês, dupla contagem, quinzenas, sobra, status e exceção de data."""
import pytest

from app import api_mes, mes as m
from app import orcamento as orc
from app.api import ErroUsuario
from tests.test_orcamento import novo_item


@pytest.fixture
def base(con):
    """Orçamento fictício de 2030."""
    c1 = con.execute("INSERT INTO cartoes (nome, dia_vencimento) VALUES ('Cartao A', 12)").lastrowid
    c2 = con.execute("INSERT INTO cartoes (nome, dia_vencimento) VALUES ('Cartao B', 25)").lastrowid
    ids = {
        "renda": novo_item(con, "Renda", "receitas", ["1000"] * 12,
                           parcelas=[{"dia": 5, "tipo": "percentual", "valor": "50"}, {"dia": 20, "tipo": "restante"}]),
        "extra": novo_item(con, "Receber de terceiro", "receitas", ["50"] * 12, dia_vencimento=11),
        "aluguel": novo_item(con, "Aluguel", "essencial", ["300"] * 12, dia_vencimento=10, forma_pagamento="boleto"),
        "pensao": novo_item(con, "Pensao", "essencial", ["135"] * 12, forma_pagamento="pix",
                            parcelas=[{"dia": 5, "tipo": "valor", "valor": "65"}, {"dia": 20, "tipo": "restante"}]),
        "fatura_velha": novo_item(con, "Parcelas antigas", "essencial", ["80"] * 12,
                                  forma_pagamento="cartao", cartao_id=c1),
        "mercado": novo_item(con, "Mercado", "estilo_vida", ["200"] * 12, forma_pagamento="cartao", cartao_id=c1),
        "lazer": novo_item(con, "Lazer", "estilo_vida", ["40"] * 12, forma_pagamento="cartao", cartao_id=c2),
        "futebol": novo_item(con, "Futebol", "estilo_vida", ["30"] * 12, dia_vencimento=18, forma_pagamento="pix"),
        "reserva": novo_item(con, "Reserva", "investimentos", ["100"] * 12, dia_vencimento=21, forma_pagamento="debito"),
    }
    return {"c1": c1, "c2": c2, **ids}


def nomes(linhas):
    return sorted({l["nome"] for l in linhas})


def test_geracao_do_mes(con, base):
    v = m.ver_mes(con, 2030, 3)
    assert nomes(v["contas"]) == ["Aluguel", "Futebol", "Pensao", "Reserva"]
    pensao = [(c["vencimento"], c["valor_previsto_cents"]) for c in v["contas"] if c["nome"] == "Pensao"]
    assert pensao == [("2030-03-05", 6500), ("2030-03-20", 7000)]
    renda = [(r["vencimento"], r["valor_previsto_cents"]) for r in v["receitas"] if r["nome"] == "Renda"]
    assert renda == [("2030-03-05", 50000), ("2030-03-20", 50000)]


def test_sem_dupla_contagem(con, base):
    v = m.ver_mes(con, 2030, 3)
    assert not {"Mercado", "Lazer", "Parcelas antigas"} & set(nomes(v["contas"]))
    orcado = {c["nome"]: c["orcado"] for c in v["cartoes"]}
    assert orcado == {"Cartao A": 8000 + 20000, "Cartao B": 4000}   # itens de qualquer grupo
    # mudar a forma para cartão tira a conta do mês (enquanto não paga)
    con.execute("UPDATE itens SET forma_pagamento = 'cartao', cartao_id = ? WHERE id = ?", (base["c2"], base["aluguel"]))
    v = m.ver_mes(con, 2030, 3)
    assert "Aluguel" not in nomes(v["contas"])
    assert {c["nome"]: c["orcado"] for c in v["cartoes"]}["Cartao B"] == 4000 + 30000


def test_sobra_prevista_do_mes_igual_ao_orcamento(con, base):
    v = m.ver_mes(con, 2030, 3)
    t = orc.totais(orc.itens_do_ano(con, 2030))
    assert v["resumo"]["sobra_prevista"] == t["sobra"][2]


def test_item_novo_aparece_sozinho_e_mudanca_atualiza_nao_pagas(con, base):
    m.ver_mes(con, 2030, 3)
    novo_item(con, "Internet", "essencial", ["99,90"] * 12, dia_vencimento=15, forma_pagamento="boleto")
    v = m.ver_mes(con, 2030, 3)
    assert "Internet" in nomes(v["contas"])
    aluguel = next(c for c in v["contas"] if c["nome"] == "Aluguel")
    m.atualizar_linha(con, aluguel["id"], "pago", "2030-03-09", None)
    orc.gravar_valor(con, base["aluguel"], 2030, 3, 35000)
    orc.gravar_valor(con, base["futebol"], 2030, 3, 4500)
    v = m.ver_mes(con, 2030, 3)
    a = next(c for c in v["contas"] if c["nome"] == "Aluguel")
    f = next(c for c in v["contas"] if c["nome"] == "Futebol")
    assert (a["status"], a["valor_previsto_cents"], a["valor_pago_cents"]) == ("pago", 30000, 30000)  # paga: não muda
    assert f["valor_previsto_cents"] == 4500                                                          # aberta: atualiza


def test_valor_zerado_ou_fora_do_periodo_some(con, base):
    orc.gravar_valor(con, base["futebol"], 2030, 4, 0)
    con.execute("UPDATE itens SET fim = '2030-03' WHERE id = ?", (base["reserva"],))
    v = m.ver_mes(con, 2030, 4)
    assert "Futebol" not in nomes(v["contas"]) and "Reserva" not in nomes(v["contas"])


def test_quinzenas(con, base):
    v = m.ver_mes(con, 2030, 3)
    q1, q2 = v["quinzenas"]
    # até dia 15: aluguel 300 (10), pensão 65 (5), cartão A 280 (12) | receitas: 500 (5) + 50 (11)
    assert q1["pagamentos_previstos"] == 30000 + 6500 + 28000
    assert q1["receitas_previstas"] == 50000 + 5000
    # depois do dia 15: pensão 70 (20), futebol 30 (18), reserva 100 (21), cartão B 40 (25) | receita 500 (20)
    assert q2["pagamentos_previstos"] == 7000 + 3000 + 10000 + 4000
    assert q2["receitas_previstas"] == 50000
    assert q1["saldo_previsto"] == 55000 - 64500
    assert v["mes_total"]["saldo_previsto"] == q1["saldo_previsto"] + q2["saldo_previsto"]
    # recebido/pago entram no realizado
    r = next(x for x in v["receitas"] if x["vencimento"] == "2030-03-05")
    m.atualizar_linha(con, r["id"], "pago", "2030-03-05", None)
    m.atualizar_cartao(con, base["c1"], 2030, 3, "pago", "2030-03-12", 27000)
    v = m.ver_mes(con, 2030, 3)
    assert v["quinzenas"][0]["receitas_recebidas"] == 50000
    assert v["quinzenas"][0]["pagamentos_pagos"] == 27000
    assert v["quinzenas"][0]["saldo_realizado"] == 23000


def test_dia_31_em_fevereiro_e_item_sem_dia(con, base):
    novo_item(con, "Taxa", "essencial", ["10"] * 12, dia_vencimento=31, forma_pagamento="boleto")
    novo_item(con, "Sem dia", "essencial", ["10"] * 12, forma_pagamento="boleto")
    v = m.ver_mes(con, 2030, 2)
    assert next(c for c in v["contas"] if c["nome"] == "Taxa")["vencimento"] == "2030-02-28"
    sem = next(c for c in v["contas"] if c["nome"] == "Sem dia")
    assert sem["vencimento"] is None and sem["quinzena"] == 1


def test_status_e_resumo(con, base):
    v = m.ver_mes(con, 2030, 3)
    linhas = {c["nome"] + str(c["parcela"]): c for c in v["contas"]}
    m.atualizar_linha(con, linhas["Aluguel0"]["id"], "pago", None, 29000)
    m.atualizar_linha(con, linhas["Futebol0"]["id"], "nao_se_aplica", None, None)
    v = m.ver_mes(con, 2030, 3)
    r = v["resumo"]
    assert r["por_grupo"] == {"essencial": 29000 + 13500, "estilo_vida": 0, "investimentos": 10000}
    assert r["por_cartao"] == {"Cartao A": 28000, "Cartao B": 4000}
    assert r["total_pago"] == 29000
    assert r["total_a_pagar"] == 29000 + 13500 + 10000 + 28000 + 4000
    assert r["total_em_aberto"] == r["total_a_pagar"] - 29000
    # voltar para "a pagar" limpa data e valor pagos
    m.atualizar_linha(con, linhas["Aluguel0"]["id"], "a_pagar", "2030-03-01", 1)
    a = con.execute("SELECT * FROM contas_mes WHERE id = ?", (linhas["Aluguel0"]["id"],)).fetchone()
    assert (a["data_pagamento"], a["valor_pago_cents"]) == (None, None)


def test_vencimento_manual_nao_e_sobrescrito(con, base):
    v = m.ver_mes(con, 2030, 3)
    a = next(c for c in v["contas"] if c["nome"] == "Aluguel")
    api_mes.salvar_conta(con, {}, {"id": a["id"], "status": "a_pagar", "vencimento": "2030-03-14"})
    orc.gravar_valor(con, base["aluguel"], 2030, 3, 31000)
    a = next(c for c in m.ver_mes(con, 2030, 3)["contas"] if c["nome"] == "Aluguel")
    assert (a["vencimento"], a["valor_previsto_cents"]) == ("2030-03-14", 31000)


def test_excecao_de_data_no_mes(con, base):
    api_mes.salvar_excecao(con, {}, {"item_id": base["renda"], "ano": 2030, "mes": 1, "dia": 5})
    jan = [(r["vencimento"], r["valor_previsto_cents"]) for r in m.ver_mes(con, 2030, 1)["receitas"] if r["nome"] == "Renda"]
    fev = [(r["vencimento"], r["valor_previsto_cents"]) for r in m.ver_mes(con, 2030, 2)["receitas"] if r["nome"] == "Renda"]
    assert jan == [("2030-01-05", 100000)]
    assert fev == [("2030-02-05", 50000), ("2030-02-20", 50000)]
    api_mes.salvar_excecao(con, {}, {"item_id": base["renda"], "ano": 2030, "mes": 1, "dia": ""})
    jan = [r["vencimento"] for r in m.ver_mes(con, 2030, 1)["receitas"] if r["nome"] == "Renda"]
    assert jan == ["2030-01-05", "2030-01-20"]


def test_validacoes_da_api(con, base):
    v = m.ver_mes(con, 2030, 3)
    with pytest.raises(ErroUsuario):
        api_mes.salvar_conta(con, {}, {"id": v["contas"][0]["id"], "status": "quitado"})
    with pytest.raises(ErroUsuario):
        api_mes.salvar_conta(con, {}, {"id": v["contas"][0]["id"], "status": "pago", "data_pagamento": "31/02"})


def test_aparece_no_controle_semanal(con, base):
    from app import api_orcamento as ao
    ao.salvar_item(con, {}, {"id": base["reserva"], "nome": "Reserva", "grupo": "investimentos", "dia_vencimento": 21,
                             "forma_pagamento": "debito", "aparece_semanal": False})
    ao.salvar_item(con, {}, {"id": base["extra"], "nome": "Receber de terceiro", "grupo": "receitas",
                             "dia_vencimento": 11, "aparece_semanal": False})
    v = m.ver_mes(con, 2030, 3)
    assert "Reserva" not in nomes(v["contas"])
    assert "Receber de terceiro" not in nomes(v["receitas"])
    ao.salvar_item(con, {}, {"id": base["reserva"], "nome": "Reserva", "grupo": "investimentos", "dia_vencimento": 21,
                             "forma_pagamento": "debito"})
    assert "Reserva" in nomes(m.ver_mes(con, 2030, 3)["contas"])   # padrão: aparece


# ---------------------------------------------------------------- ordem das contas e quinzenas
def test_contas_por_data_e_depois_por_nome(con):
    for nome, dia in (("zinco", 5), ("Água", 5), ("Beta", 5), ("Outros", 5), ("Primeiro", 2), ("Sem dia", None)):
        novo_item(con, nome, "essencial" if nome != "Beta" else "investimentos", ["10"] * 12,
                  dia_vencimento=dia, forma_pagamento="pix")
    contas = m.ver_mes(con, 2030, 3)["contas"]
    assert [c["nome"] for c in contas] == ["Primeiro", "Água", "Beta", "Outros", "zinco", "Sem dia"]


def test_cartoes_por_data_e_depois_por_nome(con):
    for nome, dia in (("Zeta", 8), ("Sem dia", None), ("Ômega", 8), ("Delta", 3)):
        con.execute("INSERT INTO cartoes (nome, dia_vencimento) VALUES (?, ?)", (nome, dia))
    assert [c["nome"] for c in m.ver_mes(con, 2030, 3)["cartoes"]] == ["Delta", "Ômega", "Zeta", "Sem dia"]


def test_dia_15_na_primeira_quinzena_e_16_na_segunda(con):
    novo_item(con, "No quinze", "essencial", ["10"] * 12, dia_vencimento=15, forma_pagamento="pix")
    novo_item(con, "No dezesseis", "essencial", ["20"] * 12, dia_vencimento=16, forma_pagamento="pix")
    con.execute("INSERT INTO cartoes (nome, dia_vencimento) VALUES ('Cartao A', 20)")
    v = m.ver_mes(con, 2030, 3)
    assert {c["nome"]: c["quinzena"] for c in v["contas"]} == {"No quinze": 1, "No dezesseis": 2}
    assert [q["pagamentos_previstos"] for q in v["quinzenas"]] == [1000, 2000]

