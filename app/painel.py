"""Tela 3 (Estilo de vida) e Tela 4 (Início)."""
from __future__ import annotations

import calendar
import sqlite3
from datetime import date, timedelta

from app import mes as m
from app import orcamento as orc

SEM_CATEGORIA = "Sem categoria"


# ---------------------------------------------------------------- ligação categoria do banco -> categoria nossa
def ligacoes(con: sqlite3.Connection) -> dict:
    """Categorias vistas nas compras (arquivo do banco) com a ligação atual a uma categoria do app.
    'nova' = ainda sem decisão."""
    mapa = {r["categoria"]: dict(r) for r in con.execute("SELECT * FROM categoria_item")}
    cats = []
    for r in con.execute("SELECT COALESCE(categoria, ?) cat, COUNT(*) n, SUM(valor_cents) total, MAX(data) ultima "
                         "FROM compras GROUP BY cat ORDER BY cat", (SEM_CATEGORIA,)):
        lig = mapa.get(r["cat"])
        cats.append({"categoria": r["cat"], "compras": r["n"], "total": r["total"], "ultima": r["ultima"],
                     "categoria_id": lig["categoria_id"] if lig else None, "ignorar": bool(lig and lig["ignorar"]),
                     "nova": lig is None})
    from app import categorias as nossas
    return {"categorias": cats, "nossas": nossas.listar(con), "novas": sum(1 for c in cats if c["nova"])}


def salvar_ligacao(con, categoria: str, categoria_id: int | None, ignorar: bool) -> None:
    con.execute("INSERT INTO categoria_item (categoria, categoria_id, ignorar) VALUES (?, ?, ?) "
                "ON CONFLICT (categoria) DO UPDATE SET categoria_id = excluded.categoria_id, ignorar = excluded.ignorar",
                (categoria, categoria_id, int(ignorar)))


# ---------------------------------------------------------------- Estilo de vida do mês
def _semana(d: date) -> date:
    return d - timedelta(days=d.weekday())  # segunda-feira


SEMANAS = ((1, 1, 7), (2, 8, 14), (3, 15, 21), (4, 22, 28), (5, 29, 31))


def estilo_de_vida(con: sqlite3.Connection, ano: int, mes: int, hoje: date | None = None) -> dict:
    """Por item de Estilo de vida: limite (orçamento do mês), gasto lançado à mão por semana,
    saldo, % usado e alerta (80% e 100%). Não usa os dados do cartão."""
    itens = [it for it in con.execute("SELECT * FROM itens WHERE grupo = 'estilo_vida' ORDER BY id").fetchall()
             if orc.soma_no_mes(it, ano, mes)]
    itens.sort(key=lambda it: orc.chave_item(it["nome"]))
    lanc: dict[int, dict[int, int]] = {}
    for r in con.execute("SELECT * FROM gastos_semana WHERE ano = ? AND mes = ?", (ano, mes)):
        lanc.setdefault(r["item_id"], {})[r["semana"]] = r["valor_cents"]
    ultimo = calendar.monthrange(ano, mes)[1]
    semanas = [{"semana": n, "inicio": ini, "fim": min(fim, ultimo)} for n, ini, fim in SEMANAS if ini <= ultimo]
    from app import categorias as nossas
    nome_cat = {r["id"]: r["nome"] for r in con.execute("SELECT id, nome FROM categorias")}
    saida = []
    for it in itens:
        vals = {s["semana"]: lanc.get(it["id"], {}).get(s["semana"], 0) for s in semanas}
        l = {"item_id": it["id"], "nome": it["nome"], "forma_pagamento": it["forma_pagamento"],
             "categoria_id": it["categoria_id"], "categoria": nome_cat.get(it["categoria_id"], nossas.SEM_CATEGORIA),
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
            "total_limite": sum(l["limite"] for l in saida), "total_gasto": sum(l["gasto"] for l in saida),
            "categorias": resumo_categorias(con, ano, mes, saida, hoje)}


MESES_DA_MEDIA = 3
FOLGA_MEDIA_PCT = 10  # só destaca quando passa da média em pelo menos isto


def _alerta(gasto: int, limite: int) -> str | None:
    if limite <= 0:
        return "100" if gasto > 0 else None  # gasto sem limite no orçamento
    pct = gasto * 100 / limite
    return "100" if pct >= 100 else "80" if pct >= 80 else None


def _meses_anteriores(ano: int, mes: int, n: int) -> list[tuple[int, int]]:
    t = ano * 12 + mes - 1
    return [((t - i) // 12, (t - i) % 12 + 1) for i in range(1, n + 1)]


def resumo_categorias(con: sqlite3.Connection, ano: int, mes: int, linhas: list[dict],
                      hoje: date | None = None) -> list[dict]:
    """Estilo de vida por categoria: orçado (soma dos limites) x gasto lançado, alerta 80/100%, ritmo do
    mês (só no mês corrente) e comparação com a média dos 3 meses anteriores que tiveram gasto na categoria."""
    hoje = hoje or date.today()
    grupos: dict[str, dict] = {}
    for l in linhas:
        g = grupos.setdefault(l["categoria"], {"categoria": l["categoria"], "categoria_id": l["categoria_id"],
                                               "limite": 0, "gasto": 0, "itens": 0})
        g["limite"] += l["limite"]
        g["gasto"] += l["gasto"]
        g["itens"] += 1
    # gasto lançado nos meses anteriores, por categoria (inclui item que já saiu do orçamento)
    anteriores = _meses_anteriores(ano, mes, MESES_DA_MEDIA)
    por_mes: dict[tuple, int] = {}
    for a, mm in anteriores:
        for r in con.execute("SELECT i.categoria_id cat, SUM(g.valor_cents) v FROM gastos_semana g "
                             "JOIN itens i ON i.id = g.item_id WHERE g.ano = ? AND g.mes = ? AND i.grupo = 'estilo_vida' "
                             "GROUP BY i.categoria_id", (a, mm)):
            if r["v"] and r["v"] > 0:
                por_mes[(a, mm, r["cat"])] = r["v"]
    corrente = (ano, mes) == (hoje.year, hoje.month)
    dias_mes = calendar.monthrange(ano, mes)[1]
    saida = []
    for g in grupos.values():
        g["saldo"] = g["limite"] - g["gasto"]
        g["pct"] = round(g["gasto"] * 100 / g["limite"], 1) if g["limite"] > 0 else None
        g["alerta"] = _alerta(g["gasto"], g["limite"])
        # ritmo: só no mês corrente, com gasto e limite, e só quando ainda não estourou
        g["projecao"] = None
        if corrente and g["gasto"] > 0 and g["limite"] > 0 and g["alerta"] != "100":
            proj = round(g["gasto"] / hoje.day * dias_mes)
            g["projecao"] = proj if proj > g["limite"] else None
        vals = [por_mes[(a, mm, g["categoria_id"])] for a, mm in anteriores if (a, mm, g["categoria_id"]) in por_mes]
        g["media_anterior"] = round(sum(vals) / len(vals)) if vals else None
        g["meses_media"] = len(vals)
        # no mês corrente compara o ritmo (projeção) quando houver, senão o gasto até agora
        ref = g["projecao"] if g["projecao"] else g["gasto"]
        g["acima_da_media"] = bool(g["media_anterior"] and g["gasto"] > 0 and
                                   ref * 100 > g["media_anterior"] * (100 + FOLGA_MEDIA_PCT))
        saida.append(g)
    return sorted(saida, key=lambda g: (g["categoria"] == "Sem categoria", orc.chave_item(g["categoria"])))


def lancar_gasto(con, item_id: int, ano: int, mes: int, semana: int, valor_cents: int) -> None:
    con.execute("INSERT INTO gastos_semana (item_id, ano, mes, semana, valor_cents) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT (item_id, ano, mes, semana) DO UPDATE SET valor_cents = excluded.valor_cents",
                (item_id, ano, mes, semana, valor_cents))


# ---------------------------------------------------------------- Início
def inicio(con: sqlite3.Connection, hoje: date | None = None, ano: int | None = None, mes: int | None = None) -> dict:
    """KPIs do mês escolhido (padrão: o mês de hoje); atrasadas e próximos 7 dias sempre a partir de hoje."""
    hoje = hoje or date.today()
    ano, mes = ano or hoje.year, mes or hoje.month
    atual = m.ver_mes(con, ano, mes, hoje=hoje)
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
    estilo = estilo_de_vida(con, ano, mes, hoje)
    acima = [l for l in estilo["itens"] if l["alerta"]]
    categorias_acima = [c for c in estilo["categorias"] if c["alerta"] or c["projecao"]]
    investido = 0
    for r in con.execute("SELECT c.* FROM contas_mes c LEFT JOIN itens i ON i.id = c.item_id WHERE c.ano = ? "
                         "AND COALESCE(i.grupo, c.grupo_item) = 'investimentos' AND c.status = 'pago'", (ano,)):
        investido += m.valor_efetivo(r["status"], r["valor_previsto_cents"], r["valor_pago_cents"])
    orcado_inv = orc.totais(orc.itens_do_ano(con, ano))["ano"]["investimentos"]
    return {"ano": ano, "mes": mes, "hoje": h,
            "sobra_prevista": atual["resumo"]["sobra_prevista"], "sobra_realizada": atual["resumo"]["sobra_realizada"],
            "receitas_previstas": atual["resumo"]["receitas_previstas"], "receitas_recebidas": atual["resumo"]["receitas_recebidas"],
            "total_em_aberto": atual["resumo"]["total_em_aberto"],
            "proximas": proximas, "atrasadas": atrasadas, "cartoes": atual["cartoes"],
            "estilo_acima": acima, "estilo_categorias_acima": categorias_acima, "investido_ano": investido, "investimentos_orcados_ano": orcado_inv,
            }
