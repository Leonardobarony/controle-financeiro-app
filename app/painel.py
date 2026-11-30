"""Tela 3 (Estilo de vida) e Tela 4 (Início)."""
from __future__ import annotations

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
    itens = [dict(r) for r in con.execute(
        "SELECT id, nome, ativo FROM itens WHERE grupo = 'estilo_vida' ORDER BY ativo DESC, ordem, id")]
    return {"categorias": cats, "itens": itens, "novas": sum(1 for c in cats if c["nova"])}


def salvar_ligacao(con, categoria: str, item_id: int | None, ignorar: bool) -> None:
    con.execute("INSERT INTO categoria_item (categoria, item_id, ignorar) VALUES (?, ?, ?) "
                "ON CONFLICT (categoria) DO UPDATE SET item_id = excluded.item_id, ignorar = excluded.ignorar",
                (categoria, item_id, int(ignorar)))


# ---------------------------------------------------------------- Estilo de vida do mês
def _semana(d: date) -> date:
    return d - timedelta(days=d.weekday())  # segunda-feira


def estilo_de_vida(con: sqlite3.Connection, ano: int, mes: int) -> dict:
    """Por item: limite (orçamento do mês), gasto (compras da fatura deste mês ligadas ao item +
    contas pagas do item fora do cartão), saldo, % usado, alerta e gasto por semana da compra."""
    mapa = {r["categoria"]: r for r in con.execute("SELECT * FROM categoria_item")}
    itens = [it for it in con.execute("SELECT * FROM itens WHERE grupo = 'estilo_vida' ORDER BY ordem, id").fetchall()
             if orc.no_periodo(it, ano, mes)]
    linhas = {it["id"]: {"item_id": it["id"], "nome": it["nome"], "forma_pagamento": it["forma_pagamento"],
                         "limite": orc.valor(con, it["id"], ano, mes), "gasto": 0, "semanas": {}, "compras": 0}
              for it in itens}
    sem_ligacao = {"total": 0, "categorias": {}}
    semanas: set[date] = set()
    for c in con.execute("SELECT c.* FROM compras c JOIN faturas f ON f.id = c.fatura_id WHERE f.ano = ? AND f.mes = ?",
                         (ano, mes)):
        cat = c["categoria"] or SEM_CATEGORIA
        lig = mapa.get(cat)
        if lig is not None and lig["ignorar"]:
            continue
        if lig is None or lig["item_id"] not in linhas:
            sem_ligacao["total"] += c["valor_cents"]
            sem_ligacao["categorias"][cat] = sem_ligacao["categorias"].get(cat, 0) + c["valor_cents"]
            continue
        l = linhas[lig["item_id"]]
        l["gasto"] += c["valor_cents"]
        l["compras"] += 1
        s = _semana(date.fromisoformat(c["data"]))
        semanas.add(s)
        l["semanas"][s.isoformat()] = l["semanas"].get(s.isoformat(), 0) + c["valor_cents"]
    # itens pagos fora do cartão (ex.: Pix): o gasto é o que foi pago no Controle Semanal
    m.gerar_mes(con, ano, mes)
    for r in con.execute("SELECT item_id, status, valor_previsto_cents, valor_pago_cents, data_pagamento FROM contas_mes "
                         "WHERE ano = ? AND mes = ? AND tipo = 'conta' AND status = 'pago'", (ano, mes)):
        if r["item_id"] in linhas:
            v = m.valor_efetivo(r["status"], r["valor_previsto_cents"], r["valor_pago_cents"])
            l = linhas[r["item_id"]]
            l["gasto"] += v
            if r["data_pagamento"]:
                s = _semana(date.fromisoformat(r["data_pagamento"]))
                semanas.add(s)
                l["semanas"][s.isoformat()] = l["semanas"].get(s.isoformat(), 0) + v
    saida = []
    for l in linhas.values():
        l["saldo"] = l["limite"] - l["gasto"]
        l["pct"] = round(l["gasto"] * 100 / l["limite"], 1) if l["limite"] > 0 else None
        if l["pct"] is None:
            l["alerta"] = "100" if l["gasto"] > 0 else None  # gasto sem limite no orçamento
        else:
            l["alerta"] = "100" if l["pct"] >= 100 else "80" if l["pct"] >= 80 else None
        saida.append(l)
    tot_lim = sum(l["limite"] for l in saida)
    tot_gasto = sum(l["gasto"] for l in saida)
    return {"ano": ano, "mes": mes, "itens": saida, "semanas": sorted(s.isoformat() for s in semanas),
            "sem_ligacao": sem_ligacao, "total_limite": tot_lim, "total_gasto": tot_gasto,
            "categorias_novas": ligacoes(con)["novas"]}


# ---------------------------------------------------------------- Início
def inicio(con: sqlite3.Connection, hoje: date | None = None) -> dict:
    hoje = hoje or date.today()
    ano, mes = hoje.year, hoje.month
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
            "categorias_novas": estilo["categorias_novas"]}
