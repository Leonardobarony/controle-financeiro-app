"""Estilo de vida (ligação de categorias, limite, alertas, semanas) e Início."""
from datetime import date

import pytest

from app import api_painel, mes as m, painel
from app.api import ErroUsuario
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


def test_categorias_novas_aparecem_para_classificar(con, base):
    lig = painel.ligacoes(con)
    assert lig["novas"] == 4
    assert {c["categoria"] for c in lig["categorias"] if c["nova"]} == {"Mercado", "Restaurantes", "Saude", "Tarifas"}
    api_painel.salvar_ligacoes(con, {}, {"ligacoes": [
        {"categoria": "Mercado", "item_id": base["mercado"]},
        {"categoria": "Restaurantes", "item_id": base["lazer"]},
        {"categoria": "Tarifas", "ignorar": True}]})
    assert painel.ligacoes(con)["novas"] == 1
    with pytest.raises(ErroUsuario):
        api_painel.salvar_ligacoes(con, {}, {"ligacoes": [{"categoria": "Saude", "item_id": base["renda"]}]})


def test_limite_gasto_alertas_e_semanas(con, base):
    api_painel.salvar_ligacoes(con, {}, {"ligacoes": [
        {"categoria": "Mercado", "item_id": base["mercado"]},
        {"categoria": "Restaurantes", "item_id": base["lazer"]},
        {"categoria": "Tarifas", "ignorar": True}]})
    v = m.ver_mes(con, 2030, 3)
    fut = next(c for c in v["contas"] if c["nome"] == "Futebol")
    m.atualizar_linha(con, fut["id"], "pago", "2030-03-20", 5000)
    e = painel.estilo_de_vida(con, 2030, 3)
    it = {l["nome"]: l for l in e["itens"]}
    assert (it["Mercado"]["limite"], it["Mercado"]["gasto"], it["Mercado"]["saldo"]) == (50000, 42000, 8000)
    assert (it["Mercado"]["pct"], it["Mercado"]["alerta"]) == (84.0, "80")
    assert (it["Lazer"]["gasto"], it["Lazer"]["pct"], it["Lazer"]["alerta"]) == (11500, 115.0, "100")
    assert (it["Futebol"]["gasto"], it["Futebol"]["alerta"]) == (5000, "80")       # 83,3%: pago por Pix
    assert it["Mercado"]["semanas"] == {"2030-02-04": 30000, "2030-02-11": 12000}  # segunda-feira da semana da compra
    assert e["sem_ligacao"]["categorias"] == {"Saude": 4000}                        # Tarifas foi ignorada
    assert e["total_limite"] == 66000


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


def test_gasto_sem_limite_no_mes(con, base):
    from app import orcamento as orc
    orc.gravar_valor(con, base["mercado"], 2030, 3, 0)
    api_painel.salvar_ligacoes(con, {}, {"ligacoes": [{"categoria": "Mercado", "item_id": base["mercado"]}]})
    it = {l["nome"]: l for l in painel.estilo_de_vida(con, 2030, 3)["itens"]}
    assert (it["Mercado"]["pct"], it["Mercado"]["alerta"]) == (None, "100")
    assert (it["Lazer"]["pct"], it["Lazer"]["alerta"]) == (0.0, None)
