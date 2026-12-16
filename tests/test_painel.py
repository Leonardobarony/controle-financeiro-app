"""Estilo de vida por categoria (gasto automático, limite, alertas, média) e Início."""
from datetime import date

import pytest

from app import mes as m, painel
from tests.test_orcamento import novo_item


@pytest.fixture
def base(con):
    c = con.execute("INSERT INTO cartoes (nome, dia_fechamento, dia_vencimento) VALUES ('Cartao A', 3, 10)").lastrowid
    ids = {
        "cartao": c,
        "mercado": novo_item(con, "Mercado", "estilo_vida", ["500"] * 12, forma_pagamento="cartao", cartao_id=c),
        "lazer": novo_item(con, "Lazer", "estilo_vida", ["100"] * 12, forma_pagamento="cartao", cartao_id=c),
        "futebol": novo_item(con, "Futebol", "estilo_vida", ["60"] * 12, dia_vencimento=20, forma_pagamento="pix"),
        "renda": novo_item(con, "Renda", "receitas", ["2000"] * 12, dia_vencimento=5),
        "reserva": novo_item(con, "Reserva", "investimentos", ["300"] * 12, dia_vencimento=6, forma_pagamento="debito"),
        "agua": novo_item(con, "Agua", "essencial", ["80"] * 12, dia_vencimento=12, forma_pagamento="boleto"),
    }
    fid = con.execute("INSERT INTO faturas (cartao_id, ano, mes, vencimento, fechamento, total_cents, fonte) "
                      "VALUES (?, 2030, 3, '2030-03-10', '2030-03-03', 0, 'importacao')", (c,)).lastrowid
    compras = [("2030-02-04", "Super", 30000, "Mercado"), ("2030-02-12", "Feira", 12000, "Mercado"),
               ("2030-02-13", "Bar", 9000, "Restaurantes"), ("2030-02-20", "Cinema", 2500, "Restaurantes"),
               ("2030-02-21", "Farmacia", 4000, "Saude"), ("2030-02-22", "Taxa", 999, "Tarifas")]
    for i, (d, desc, v, cat) in enumerate(compras):
        con.execute("INSERT INTO compras (fatura_id, cartao_id, data, descricao, valor_cents, categoria, origem_id) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)", (fid, c, d, desc, v, cat, f"t{i}"))
    con.execute("UPDATE faturas SET total_cents = (SELECT SUM(valor_cents) FROM compras) WHERE id = ?", (fid,))
    return ids


def test_inicio(con, base):
    hoje = date(2030, 3, 8)
    v = m.ver_mes(con, 2030, 3)
    renda = v["receitas"][0]
    m.atualizar_linha(con, renda["id"], "pago", "2030-03-05", None)
    reserva = next(c for c in v["contas"] if c["nome"] == "Reserva")
    m.atualizar_linha(con, reserva["id"], "pago", "2030-03-06", 35000)
    i = painel.inicio(con, hoje)
    assert [p["nome"] for p in i["proximas"]] == ["Cartao A", "Agua"]   # dia 10 (cartão) e 12; Futebol (20) fica fora
    assert [a["nome"] for a in i["atrasadas"]] == ["Reserva", "Agua", "Futebol"]  # fevereiro, ainda a pagar
    assert i["investido_ano"] == 35000
    assert i["investimentos_orcados_ano"] == 12 * 30000
    assert i["sobra_prevista"] == 200000 - (8000 + 6000 + 35000 + 58499)  # reserva pela quantia paga, cartão pelo realizado
    assert i["sobra_realizada"] == 200000 - 35000


# ---------------------------------------------------------------- Estilo de vida por categoria
def _categorizar(con, base):
    from app import categorias
    comida = categorias.criar(con, "Comida")
    esporte = categorias.criar(con, "Esporte")
    for item, cat in (("mercado", comida), ("lazer", comida), ("futebol", esporte)):
        con.execute("UPDATE itens SET categoria_id = ? WHERE id = ?", (cat, base[item]))
    return comida, esporte


def _compra(con, base, mes, reais, categoria="Comida", ano=2030):
    """Compra na fatura que vence em mes/ano (cria a fatura se preciso)."""
    f = con.execute("SELECT id FROM faturas WHERE cartao_id = ? AND ano = ? AND mes = ?", (base["cartao"], ano, mes)).fetchone()
    fid = f["id"] if f else con.execute(
        "INSERT INTO faturas (cartao_id, ano, mes, total_cents, fonte) VALUES (?, ?, ?, 0, 'importacao')",
        (base["cartao"], ano, mes)).lastrowid
    n = con.execute("SELECT COUNT(*) FROM compras").fetchone()[0]
    con.execute("INSERT INTO compras (fatura_id, cartao_id, data, descricao, valor_cents, categoria, origem_id) "
                "VALUES (?, ?, ?, 'x', ?, ?, ?)", (fid, base["cartao"], f"{ano}-{mes:02d}-01", reais * 100, categoria, f"n{n}"))


def _cats(con, ano=2030, mes=3):
    return {c["categoria"]: c for c in painel.estilo_de_vida(con, ano, mes)["categorias"]}


def test_gasto_vem_das_compras_e_contas_pagas(con, base):
    _categorizar(con, base)
    _compra(con, base, 3, 420)                             # Comida: Mercado 500 + Lazer 100 = 600
    _compra(con, base, 3, 90)
    _compra(con, base, 4, 999)                             # outro mês de vencimento: fora
    conta = next(c for c in m.ver_mes(con, 2030, 3)["contas"] if c["nome"] == "Futebol")
    assert _cats(con)["Esporte"]["gasto"] == 0             # a pagar não é gasto
    m.atualizar_linha(con, conta["id"], "pago", "2030-03-20", 5000)
    e = painel.estilo_de_vida(con, 2030, 3)
    r = {c["categoria"]: c for c in e["categorias"]}
    comida = r["Comida"]
    assert (comida["limite"], comida["gasto"], comida["saldo"]) == (60000, 51000, 9000)
    assert (comida["pct"], comida["alerta"]) == (85.0, "80")
    assert [i["nome"] for i in comida["itens"]] == ["Lazer", "Mercado"]
    assert r["Esporte"]["gasto"] == 5000 and r["Esporte"]["alerta"] == "80"
    assert (e["total_limite"], e["total_gasto"]) == (66000, 56000)


def test_compra_sem_categoria_fica_fora_e_e_informada(con, base):
    _categorizar(con, base)
    _compra(con, base, 3, 30, categoria=None)
    e = painel.estilo_de_vida(con, 2030, 3)
    assert e["total_gasto"] == 0 and e["sem_categoria_cartao"] == 3000


def test_lancamento_antigo_so_conta_fora_do_cartao_e_do_semanal(con, base):
    _, esporte = _categorizar(con, base)
    passeio = novo_item(con, "Passeio", "estilo_vida", ["50"] * 12, forma_pagamento="pix", aparece_semanal=False,
                        categoria_id=esporte)
    for item in (passeio, base["mercado"]):
        con.execute("INSERT INTO gastos_semana (item_id, ano, mes, semana, valor_cents) VALUES (?, 2030, 3, 1, 7000)", (item,))
    r = _cats(con)
    assert r["Esporte"]["gasto"] == 7000 and r["Comida"]["gasto"] == 0


def test_gasto_sem_limite_no_mes(con, base):
    from app import orcamento as orc
    _categorizar(con, base)
    orc.gravar_valor(con, base["mercado"], 2030, 3, 0)
    orc.gravar_valor(con, base["lazer"], 2030, 3, 0)
    _compra(con, base, 3, 10)
    comida = _cats(con)["Comida"]
    assert (comida["pct"], comida["alerta"]) == (None, "100")


def test_media_dos_tres_meses_anteriores(con, base):
    _categorizar(con, base)
    _compra(con, base, 12, 300, ano=2029)
    _compra(con, base, 1, 450)
    # fevereiro sem compra de Comida: não entra na média (só meses com gasto)
    _compra(con, base, 3, 440)
    comida = _cats(con)["Comida"]
    assert (comida["media_anterior"], comida["meses_media"]) == (round((30000 + 45000) / 2), 2)
    assert comida["acima_da_media"] is True                # 440 > 375 x 1,10
    con.execute("UPDATE compras SET valor_cents = 40000 WHERE valor_cents = 44000")
    assert _cats(con)["Comida"]["acima_da_media"] is False  # 400 < 412,5
    esporte = _cats(con)["Esporte"]
    assert esporte["media_anterior"] is None and esporte["acima_da_media"] is False   # sem histórico


def test_itens_sem_categoria_ficam_juntos_e_no_fim(con, base):
    _categorizar(con, base)
    novo_item(con, "Hobby", "estilo_vida", ["80"] * 12, forma_pagamento="pix")
    assert list(_cats(con)) == ["Comida", "Esporte", "Sem categoria"]


def test_inicio_lista_categorias_em_alerta(con, base):
    _categorizar(con, base)
    _compra(con, base, 3, 500)
    i = painel.inicio(con, date(2030, 3, 10), 2030, 3)
    assert [(c["categoria"], c["alerta"]) for c in i["estilo_categorias_acima"]] == [("Comida", "80")]


def test_inicio_paga_e_desfaz_pelas_linhas_das_listas(con, base):
    hoje = date(2030, 3, 8)
    i = painel.inicio(con, hoje)
    fatura = next(x for x in i["proximas"] if x["grupo"] == "cartao")
    conta = next(x for x in i["proximas"] if x["grupo"] != "cartao")
    onde = (fatura["cartao_id"], fatura["ano"], fatura["mes"])
    assert onde[1:] == (2030, 3)

    m.atualizar_linha(con, conta["id"], "pago", hoje.isoformat(), None)
    m.atualizar_cartao(con, *onde, "pago", hoje.isoformat(), None, hoje=hoje)
    pago = painel.inicio(con, hoje)
    assert [p["nome"] for p in pago["proximas"]] == []
    assert pago["total_em_aberto"] == i["total_em_aberto"] - conta["valor_previsto_cents"] - fatura["valor_previsto_cents"]

    m.atualizar_linha(con, conta["id"], "a_pagar", None, None)
    m.atualizar_cartao(con, *onde, "a_pagar", None, None)
    assert painel.inicio(con, hoje)["proximas"] == i["proximas"]
