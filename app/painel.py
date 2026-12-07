"""Tela 3 (Estilo de vida) e Tela 4 (Início)."""
from __future__ import annotations

import calendar
import sqlite3
from datetime import date, timedelta

from app import mes as m
from app import orcamento as orc

SEM_CATEGORIA = "Sem categoria"


# ---------------------------------------------------------------- ligação categoria -> item
def ligacoes(con: sqlite3.Connection) -> dict:
    """Categorias vistas nas compras com a ligação atual. 'nova' = ainda sem decisão."""
    mapa = {r["categoria"]: dict(r) for r in con.execute("SELECT * FROM categoria_item")}
    cats = []
    for r in con.execute("SELECT COALESCE(categoria, ?) cat, COUNT(*) n, SUM(valor_cents) total, MAX(data) ultima "
                         "FROM compras GROUP BY cat ORDER BY cat", (SEM_CATEGORIA,)):
        lig = mapa.get(r["cat"])
        cats.append({"categoria": r["cat"], "compras": r["n"], "total": r["total"], "ultima": r["ultima"],
                     "item_id": lig["item_id"] if lig else None, "ignorar": bool(lig and lig["ignorar"]),
                     "nova": lig is None})
    itens = sorted((dict(r) for r in con.execute(
        "SELECT id, nome, ativo FROM itens WHERE grupo = 'estilo_vida' ORDER BY id")),
        key=lambda i: (not i["ativo"], orc.chave_item(i["nome"])))
    return {"categorias": cats, "itens": itens, "novas": sum(1 for c in cats if c["nova"])}


def salvar_ligacao(con, categoria: str, item_id: int | None, ignorar: bool) -> None:
    con.execute("INSERT INTO categoria_item (categoria, item_id, ignorar) VALUES (?, ?, ?) "
                "ON CONFLICT (categoria) DO UPDATE SET item_id = excluded.item_id, ignorar = excluded.ignorar",
                (categoria, item_id, int(ignorar)))


# ---------------------------------------------------------------- Estilo de vida do mês
def _semana(d: date) -> date:
    return d - timedelta(days=d.weekday())  # segunda-feira


SEMANAS = ((1, 1, 7), (2, 8, 14), (3, 15, 21), (4, 22, 28), (5, 29, 31))


def estilo_de_vida(con: sqlite3.Connection, ano: int, mes: int) -> dict:
    """Por item de Estilo de vida: limite (orçamento do mês), gasto lançado à mão por semana,
    saldo, % usado e alerta (80% e 100%). Não usa os dados do cartão."""
    itens = [it for it in con.execute("SELECT * FROM itens WHERE grupo = 'estilo_vida' ORDER BY id").fetchall()
             if orc.no_periodo(it, ano, mes) and (it["ativo"] or orc.valor(con, it["id"], ano, mes))]
    itens.sort(key=lambda it: orc.chave_item(it["nome"]))
    lanc: dict[int, dict[int, int]] = {}
    for r in con.execute("SELECT * FROM gastos_semana WHERE ano = ? AND mes = ?", (ano, mes)):
        lanc.setdefault(r["item_id"], {})[r["semana"]] = r["valor_cents"]
    ultimo = calendar.monthrange(ano, mes)[1]
    semanas = [{"semana": n, "inicio": ini, "fim": min(fim, ultimo)} for n, ini, fim in SEMANAS if ini <= ultimo]
    saida = []
    for it in itens:
        vals = {s["semana"]: lanc.get(it["id"], {}).get(s["semana"], 0) for s in semanas}
        l = {"item_id": it["id"], "nome": it["nome"], "forma_pagamento": it["forma_pagamento"],
             "limite": orc.valor(con, it["id"], ano, mes), "semanas": vals, "gasto": sum(vals.values())}
        l["saldo"] = l["limite"] - l["gasto"]
        l["pct"] = round(l["gasto"] * 100 / l["limite"], 1) if l["limite"] > 0 else None
        if l["pct"] is None:
            l["alerta"] = "100" if l["gasto"] > 0 else None  # gasto sem limite no orçamento
        else:
            l["alerta"] = "100" if l["pct"] >= 100 else "80" if l["pct"] >= 80 else None
        saida.append(l)
    por_semana = {s["semana"]: sum(l["semanas"][s["semana"]] for l in saida) for s in semanas}
    return {"ano": ano, "mes": mes, "itens": saida, "semanas": semanas, "por_semana": por_semana,
            "total_limite": sum(l["limite"] for l in saida), "total_gasto": sum(l["gasto"] for l in saida)}


def lancar_gasto(con, item_id: int, ano: int, mes: int, semana: int, valor_cents: int) -> None:
    con.execute("INSERT INTO gastos_semana (item_id, ano, mes, semana, valor_cents) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT (item_id, ano, mes, semana) DO UPDATE SET valor_cents = excluded.valor_cents",
                (item_id, ano, mes, semana, valor_cents))


# ---------------------------------------------------------------- Início
def inicio(con: sqlite3.Connection, hoje: date | None = None, ano: int | None = None, mes: int | None = None) -> dict:
    """KPIs do mês escolhido (padrão: o mês de hoje); atrasadas e próximos 7 dias sempre a partir de hoje."""
    hoje = hoje or date.today()
    ano, mes = ano or hoje.year, mes or hoje.month
    atual = m.ver_mes(con, ano, mes)
    # garante as linhas dos meses vizinhos (atrasadas do mês passado, próximos 7 dias do próximo)
    ant = (ano - 1, 12) if mes == 1 else (ano, mes - 1)
    prox = (ano + 1, 1) if mes == 12 else (ano, mes + 1)
    for a, mm in (ant, prox):
        m.gerar_mes(con, a, mm)
    limite = (hoje + timedelta(days=7)).isoformat()
    h = hoje.isoformat()
    base = ("SELECT c.*, i.nome, i.grupo FROM contas_mes c JOIN itens i ON i.id = c.item_id "
            "WHERE c.tipo = 'conta' AND c.status = 'a_pagar' AND c.vencimento IS NOT NULL ")
    proximas = [dict(r) for r in con.execute(base + "AND c.vencimento >= ? AND c.vencimento <= ? ORDER BY c.vencimento", (h, limite))]
    atrasadas = [dict(r) for r in con.execute(base + "AND c.vencimento < ? AND (c.ano * 12 + c.mes) >= ? ORDER BY c.vencimento",
                                              (h, ant[0] * 12 + ant[1]))]
    # cartões vencendo nos próximos 7 dias ou atrasados entram nas listas também
    for c in atual["cartoes"]:
        if c["status"] != "a_pagar" or not c["vencimento"] or c["efetivo"] <= 0:
            continue
        linha = {"nome": c["nome"], "grupo": "cartao", "vencimento": c["vencimento"], "valor_previsto_cents": c["efetivo"]}
        if h <= c["vencimento"] <= limite:
            proximas.append(linha)
        elif c["vencimento"] < h:
            atrasadas.append(linha)
    proximas.sort(key=lambda x: x["vencimento"])
    estilo = estilo_de_vida(con, ano, mes)
    acima = [l for l in estilo["itens"] if l["alerta"]]
    investido = 0
    for r in con.execute("SELECT c.* FROM contas_mes c JOIN itens i ON i.id = c.item_id WHERE c.ano = ? "
                         "AND i.grupo = 'investimentos' AND c.status = 'pago'", (ano,)):
        investido += m.valor_efetivo(r["status"], r["valor_previsto_cents"], r["valor_pago_cents"])
    orcado_inv = orc.totais(orc.itens_do_ano(con, ano))["ano"]["investimentos"]
    return {"ano": ano, "mes": mes, "hoje": h,
            "sobra_prevista": atual["resumo"]["sobra_prevista"], "sobra_realizada": atual["resumo"]["sobra_realizada"],
            "receitas_previstas": atual["resumo"]["receitas_previstas"], "receitas_recebidas": atual["resumo"]["receitas_recebidas"],
            "total_em_aberto": atual["resumo"]["total_em_aberto"],
            "proximas": proximas, "atrasadas": atrasadas, "cartoes": atual["cartoes"],
            "estilo_acima": acima, "investido_ano": investido, "investimentos_orcados_ano": orcado_inv,
            }
