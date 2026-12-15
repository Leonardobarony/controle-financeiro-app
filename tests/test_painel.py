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
    from app import categorias
    mercado, lazer = categorias.criar(con, "Mercado"), categorias.criar(con, "Lazer")
    assert [c["nome"] for c in lig["nossas"]] == []
    api_painel.salvar_ligacoes(con, {}, {"ligacoes": [
        {"categoria": "Mercado", "categoria_id": mercado},
        {"categoria": "Restaurantes", "categoria_id": lazer},
        {"categoria": "Tarifas", "ignorar": True}]})
    depois = painel.ligacoes(con)
    assert depois["novas"] == 1
    assert {c["categoria"]: c["categoria_id"] for c in depois["categorias"]}["Restaurantes"] == lazer
    with pytest.raises(ErroUsuario):
        api_painel.salvar_ligacoes(con, {}, {"ligacoes": [{"categoria": "Saude", "categoria_id": 999}]})


def test_estilo_manual_por_semana(con, base):
    e = painel.estilo_de_vida(con, 2030, 3)
    assert [x["semana"] for x in e["semanas"]] == [1, 2, 3, 4, 5]
    assert e["semanas"][-1] == {"semana": 5, "inicio": 29, "fim": 31}
    assert all(l["gasto"] == 0 for l in e["itens"])           # não puxa nada do cartão
    api_painel.lancar_gasto(con, {}, {"item_id": base["mercado"], "ano": 2030, "mes": 3, "semana": 1, "valor": "250"})
    api_painel.lancar_gasto(con, {}, {"item_id": base["mercado"], "ano": 2030, "mes": 3, "semana": 2, "valor": "170,00"})
    api_painel.lancar_gasto(con, {}, {"item_id": base["lazer"], "ano": 2030, "mes": 3, "semana": 4, "valor": "115"})
    api_painel.lancar_gasto(con, {}, {"item_id": base["futebol"], "ano": 2030, "mes": 3, "semana": 3, "valor": "50"})
    e = painel.estilo_de_vida(con, 2030, 3)
    it = {l["nome"]: l for l in e["itens"]}
    assert (it["Mercado"]["limite"], it["Mercado"]["gasto"], it["Mercado"]["saldo"]) == (50000, 42000, 8000)
    assert (it["Mercado"]["pct"], it["Mercado"]["alerta"]) == (84.0, "80")
    assert it["Mercado"]["semanas"] == {1: 25000, 2: 17000, 3: 0, 4: 0, 5: 0}
    assert (it["Lazer"]["pct"], it["Lazer"]["alerta"]) == (115.0, "100")
    assert (it["Futebol"]["gasto"], it["Futebol"]["alerta"]) == (5000, "80")
    assert e["por_semana"][1] == 25000 and e["total_gasto"] == 42000 + 11500 + 5000
    # editar a mesma semana troca o valor
    api_painel.lancar_gasto(con, {}, {"item_id": base["mercado"], "ano": 2030, "mes": 3, "semana": 1, "valor": "100"})
    mercado = next(l for l in painel.estilo_de_vida(con, 2030, 3)["itens"] if l["nome"] == "Mercado")
    assert mercado["gasto"] == 27000
    # fevereiro tem só 4 semanas
    assert len(painel.estilo_de_vida(con, 2030, 2)["semanas"]) == 4
    with pytest.raises(ErroUsuario):
        api_painel.lancar_gasto(con, {}, {"item_id": base["renda"], "ano": 2030, "mes": 3, "semana": 1, "valor": "1"})
    with pytest.raises(ErroUsuario):
        api_painel.lancar_gasto(con, {}, {"item_id": base["mercado"], "ano": 2030, "mes": 3, "semana": 6, "valor": "1"})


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
    painel.lancar_gasto(con, base["mercado"], 2030, 3, 1, 1000)
    it = {l["nome"]: l for l in painel.estilo_de_vida(con, 2030, 3)["itens"]}
    assert (it["Mercado"]["pct"], it["Mercado"]["alerta"]) == (None, "100")
    assert (it["Lazer"]["pct"], it["Lazer"]["alerta"]) == (0.0, None)


# ---------------------------------------------------------------- Estilo de vida por categoria
def _categorizar(con, base):
    from app import categorias
    comida = categorias.criar(con, "Comida")
    esporte = categorias.criar(con, "Esporte")
    for item, cat in (("mercado", comida), ("lazer", comida), ("futebol", esporte)):
        con.execute("UPDATE itens SET categoria_id = ? WHERE id = ?", (cat, base[item]))
    return comida, esporte


def _gasto(con, item, mes, semana, valor, ano=2030):
    api_painel.lancar_gasto(con, {}, {"item_id": item, "ano": ano, "mes": mes, "semana": semana, "valor": valor})


def test_resumo_por_categoria_soma_itens_e_alerta(con, base):
    _categorizar(con, base)
    _gasto(con, base["mercado"], 3, 1, "420")      # Mercado 500 + Lazer 100 = 600 de limite em Comida
    _gasto(con, base["lazer"], 3, 2, "90")
    r = {c["categoria"]: c for c in painel.estilo_de_vida(con, 2030, 3, hoje=date(2030, 4, 15))["categorias"]}
    comida = r["Comida"]
    assert (comida["limite"], comida["gasto"], comida["saldo"], comida["itens"]) == (60000, 51000, 9000, 2)
    assert (comida["pct"], comida["alerta"]) == (85.0, "80")
    assert r["Esporte"]["gasto"] == 0 and r["Esporte"]["alerta"] is None
    assert comida["projecao"] is None                # mês passado: sem ritmo


def test_ritmo_so_no_mes_corrente_e_so_se_vai_estourar(con, base):
    _categorizar(con, base)
    _gasto(con, base["mercado"], 3, 1, "200")      # 200 em 10 dias de 31: ritmo 620 > limite 600
    e = painel.estilo_de_vida(con, 2030, 3, hoje=date(2030, 3, 10))
    comida = next(c for c in e["categorias"] if c["categoria"] == "Comida")
    assert comida["alerta"] is None and comida["projecao"] == 62000
    cedo = painel.estilo_de_vida(con, 2030, 3, hoje=date(2030, 3, 20))   # 200 em 20 dias: 310 < 600
    assert next(c for c in cedo["categorias"] if c["categoria"] == "Comida")["projecao"] is None
    futuro = painel.estilo_de_vida(con, 2030, 3, hoje=date(2030, 2, 10))  # mês que ainda não é o corrente
    assert next(c for c in futuro["categorias"] if c["categoria"] == "Comida")["projecao"] is None
    _gasto(con, base["mercado"], 3, 2, "450")      # já passou de 100%: o alerta vale, sem projeção
    estourou = painel.estilo_de_vida(con, 2030, 3, hoje=date(2030, 3, 10))
    comida = next(c for c in estourou["categorias"] if c["categoria"] == "Comida")
    assert comida["alerta"] == "100" and comida["projecao"] is None


def test_media_dos_tres_meses_anteriores(con, base):
    _categorizar(con, base)
    _gasto(con, base["mercado"], 12, 1, "300", ano=2029)   # dez/2029
    _gasto(con, base["mercado"], 1, 1, "400")              # jan/2030
    _gasto(con, base["lazer"], 1, 2, "50")                 # jan/2030: Comida = 450
    # fevereiro sem gasto: não entra na média (só meses com gasto)
    _gasto(con, base["mercado"], 3, 1, "440")
    e = painel.estilo_de_vida(con, 2030, 3, hoje=date(2030, 4, 1))
    comida = next(c for c in e["categorias"] if c["categoria"] == "Comida")
    assert (comida["media_anterior"], comida["meses_media"]) == (round((30000 + 45000) / 2), 2)
    assert comida["acima_da_media"] is True                # 440 > 375 x 1,10
    _gasto(con, base["mercado"], 3, 1, "400")
    e = painel.estilo_de_vida(con, 2030, 3, hoje=date(2030, 4, 1))
    assert next(c for c in e["categorias"] if c["categoria"] == "Comida")["acima_da_media"] is False  # 400 < 412,5
    esporte = next(c for c in e["categorias"] if c["categoria"] == "Esporte")
    assert esporte["media_anterior"] is None and esporte["acima_da_media"] is False   # sem histórico: nada a comparar


def test_itens_sem_categoria_ficam_juntos_e_no_fim(con, base):
    _categorizar(con, base)
    from app import orcamento as orc
    novo = novo_item(con, "Hobby", "estilo_vida", ["80"] * 12, forma_pagamento="pix")
    _gasto(con, novo, 3, 1, "10")
    nomes = [c["categoria"] for c in painel.estilo_de_vida(con, 2030, 3, hoje=date(2030, 4, 1))["categorias"]]
    assert nomes == ["Comida", "Esporte", "Sem categoria"]


def test_inicio_lista_categorias_em_alerta_e_no_ritmo(con, base):
    _categorizar(con, base)
    _gasto(con, base["mercado"], 3, 1, "200")
    i = painel.inicio(con, date(2030, 3, 10), 2030, 3)
    assert [(c["categoria"], c["projecao"]) for c in i["estilo_categorias_acima"]] == [("Comida", 62000)]
