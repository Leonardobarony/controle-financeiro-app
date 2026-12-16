"""Página Parcelas: compras parceladas que ainda vão vencer, pelas faturas já lançadas."""
from __future__ import annotations

import sqlite3
from datetime import date

from app.texto import normalizar


def _a_vencer(con, hoje: date) -> list[sqlite3.Row]:
    """Parcelas e despesas fixas das faturas do mês atual em diante que não foram marcadas como pagas
    (nem "não se aplica"). Vale para todos os cartões: desativar não quita a dívida."""
    return con.execute(
        "SELECT c.descricao, c.valor_cents, c.parcela, c.origem_id, f.cartao_id, f.ano, f.mes, k.nome AS cartao "
        "FROM compras c JOIN faturas f ON f.id = c.fatura_id JOIN cartoes k ON k.id = f.cartao_id "
        "LEFT JOIN cartoes_mes p ON p.cartao_id = f.cartao_id AND p.ano = f.ano AND p.mes = f.mes "
        "WHERE c.parcela IS NOT NULL AND f.ano * 12 + f.mes >= ? AND COALESCE(p.status, 'a_pagar') = 'a_pagar' "
        "ORDER BY f.ano, f.mes, c.id", (hoje.year * 12 + hoje.month,)).fetchall()


def _serie(origem: str) -> str:
    """"man:<série>:<n>" liga as parcelas; qualquer outra origem é uma compra sozinha."""
    return origem.rsplit(":", 1)[0] if origem.startswith("man:") and origem.count(":") == 2 else origem


def resumo(con: sqlite3.Connection, hoje: date | None = None, cartao_id: int | None = None) -> dict:
    """Todos os cartões, ou só `cartao_id`. `cartoes` lista os que têm algo a vencer, para o filtro."""
    hoje = hoje or date.today()
    linhas = _a_vencer(con, hoje)
    nomes = {r["cartao_id"]: r["cartao"] for r in linhas}
    cartoes = [{"id": i, "nome": n} for i, n in sorted(nomes.items(), key=lambda x: normalizar(x[1]))]
    if cartao_id is not None:
        linhas = [r for r in linhas if r["cartao_id"] == cartao_id]
    series: dict = {}
    for r in linhas:
        if r["parcela"] != "fixa":
            series.setdefault((r["cartao_id"], _serie(r["origem_id"])), []).append(r)
    compras = []
    for rs in series.values():
        proxima, ultima = rs[0], rs[-1]
        atual, de = map(int, proxima["parcela"].split("/"))
        compras.append({"descricao": proxima["descricao"], "cartao": proxima["cartao"], "atual": atual, "de": de,
                        "valor_cents": proxima["valor_cents"], "falta_cents": sum(r["valor_cents"] for r in rs),
                        "ano_fim": ultima["ano"], "mes_fim": ultima["mes"],
                        "incompleta": int(ultima["parcela"].split("/")[0]) < de})
    compras.sort(key=lambda c: (c["ano_fim"], c["mes_fim"], normalizar(c["descricao"])))
    meses = []
    if compras:  # do mês atual até a última parcela
        ano, mes = hoje.year, hoje.month
        while (ano, mes) <= (compras[-1]["ano_fim"], compras[-1]["mes_fim"]):
            do_mes = [r for r in linhas if (r["ano"], r["mes"]) == (ano, mes)]
            fixas = sum(r["valor_cents"] for r in do_mes if r["parcela"] == "fixa")
            total = sum(r["valor_cents"] for r in do_mes)
            meses.append({"ano": ano, "mes": mes, "parcelas": total - fixas, "fixas": fixas, "total": total})
            ano, mes = (ano + 1, 1) if mes == 12 else (ano, mes + 1)
    return {"meses": meses, "compras": compras, "cartoes": cartoes}
