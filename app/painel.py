"""Tela 3 (Estilo de vida) e Tela 4 (Início)."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from app import categorias as cats
from app import mes as m
from app import orcamento as orc

# ---------------------------------------------------------------- Estilo de vida do mês
def estilo_de_vida(con: sqlite3.Connection, ano: int, mes: int) -> dict:
    """Por categoria dos itens de Estilo de vida: limite (orçamento do mês), gasto (ver `_gasto_categorias`),
    saldo, % usado e alerta (80% e 100%)."""
    itens = [it for it in con.execute("SELECT * FROM itens WHERE grupo = 'estilo_vida' ORDER BY id").fetchall()
             if orc.soma_no_mes(it, ano, mes)]
    itens.sort(key=lambda it: orc.chave_item(it["nome"]))
    nome_cat = {r["id"]: r["nome"] for r in con.execute("SELECT id, nome FROM categorias")}
    linhas = [{"item_id": it["id"], "nome": it["nome"], "categoria": nome_cat.get(it["categoria_id"], cats.SEM_CATEGORIA),
               "limite": orc.valor(con, it["id"], ano, mes)} for it in itens]
    categorias = resumo_categorias(con, ano, mes, linhas)
    sem = con.execute("SELECT COALESCE(SUM(c.valor_cents), 0) FROM compras c JOIN faturas f ON f.id = c.fatura_id "
                      "WHERE f.ano = ? AND f.mes = ? AND c.categoria IS NULL", (ano, mes)).fetchone()[0]
    return {"ano": ano, "mes": mes, "itens": linhas, "categorias": categorias, "sem_categoria_cartao": sem,
            "total_limite": sum(c["limite"] for c in categorias), "total_gasto": sum(c["gasto"] for c in categorias)}


def _gasto_categorias(con: sqlite3.Connection, ano: int, mes: int) -> dict[str, int]:
    """Gasto do mês por nome de categoria: compras das faturas que vencem no mês (de qualquer cartão), contas
    pagas de itens de Estilo de vida e os lançamentos semanais antigos dos itens fora do cartão e do Controle
    Semanal. Compra sem categoria não entra. Mesmas fontes do Realizado das Análises."""
    total: dict[str, int] = {}

    def somar(nome: str, v: int) -> None:
        total[nome] = total.get(nome, 0) + v

    for r in con.execute("SELECT c.categoria cat, SUM(c.valor_cents) v FROM compras c JOIN faturas f ON f.id = c.fatura_id "
                         "WHERE f.ano = ? AND f.mes = ? AND c.categoria IS NOT NULL GROUP BY c.categoria", (ano, mes)):
        somar(r["cat"], r["v"])
    for r in con.execute(
            "SELECT c.*, k.nome cat FROM contas_mes c LEFT JOIN itens i ON i.id = c.item_id "
            "LEFT JOIN categorias k ON k.id = i.categoria_id WHERE c.ano = ? AND c.mes = ? AND c.status = 'pago' "
            "AND c.tipo = 'conta' AND COALESCE(i.grupo, c.grupo_item) = 'estilo_vida'", (ano, mes)):
        somar(r["cat"] or cats.SEM_CATEGORIA,
              m.valor_efetivo(r["status"], r["valor_previsto_cents"], r["valor_pago_cents"]))
    for r in con.execute(
            "SELECT k.nome cat, SUM(g.valor_cents) v FROM gastos_semana g JOIN itens i ON i.id = g.item_id "
            "LEFT JOIN categorias k ON k.id = i.categoria_id WHERE g.ano = ? AND g.mes = ? AND i.grupo = 'estilo_vida' "
            "AND i.aparece_semanal = 0 AND i.forma_pagamento IS NOT 'cartao' GROUP BY k.nome", (ano, mes)):
        somar(r["cat"] or cats.SEM_CATEGORIA, r["v"])
    return total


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


def resumo_categorias(con: sqlite3.Connection, ano: int, mes: int, linhas: list[dict]) -> list[dict]:
    """Orçado (soma dos limites) x gasto por categoria, alerta 80/100% e comparação com a média dos 3 meses
    anteriores que tiveram gasto na categoria."""
    grupos: dict[str, dict] = {}
    for l in linhas:
        g = grupos.setdefault(l["categoria"], {"categoria": l["categoria"], "limite": 0, "itens": []})
        g["limite"] += l["limite"]
        g["itens"].append({"nome": l["nome"], "limite": l["limite"]})
    gastos = _gasto_categorias(con, ano, mes)
    anteriores = [_gasto_categorias(con, a, mm) for a, mm in _meses_anteriores(ano, mes, MESES_DA_MEDIA)]
    saida = []
    for g in grupos.values():
        g["gasto"] = gastos.get(g["categoria"], 0)
        g["saldo"] = g["limite"] - g["gasto"]
        g["pct"] = round(g["gasto"] * 100 / g["limite"], 1) if g["limite"] > 0 else None
        g["alerta"] = _alerta(g["gasto"], g["limite"])
        vals = [p[g["categoria"]] for p in anteriores if p.get(g["categoria"], 0) > 0]
        g["media_anterior"] = round(sum(vals) / len(vals)) if vals else None
        g["meses_media"] = len(vals)
        g["acima_da_media"] = bool(g["media_anterior"] and g["gasto"] > 0 and
                                   g["gasto"] * 100 > g["media_anterior"] * (100 + FOLGA_MEDIA_PCT))
        saida.append(g)
    return sorted(saida, key=lambda g: (g["categoria"] == cats.SEM_CATEGORIA, orc.chave_item(g["categoria"])))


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
        linha = {"nome": c["nome"], "grupo": "cartao", "vencimento": c["vencimento"], "valor_previsto_cents": c["efetivo"],
                 "cartao_id": c["cartao_id"], "ano": ano, "mes": mes}  # o que o botão Pagar precisa
        if h <= c["vencimento"] <= limite:
            proximas.append(linha)
        elif c["vencimento"] < h:
            atrasadas.append(linha)
    proximas.sort(key=lambda x: x["vencimento"])
    categorias_acima = [c for c in estilo_de_vida(con, ano, mes)["categorias"] if c["alerta"]]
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
            "estilo_categorias_acima": categorias_acima, "investido_ano": investido, "investimentos_orcados_ano": orcado_inv,
            }
