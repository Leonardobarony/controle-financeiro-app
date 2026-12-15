"""Faturas dos cartões: mês da fatura e leitura das compras de uma fatura."""
from __future__ import annotations

import calendar
import sqlite3
from datetime import date


# ---------------------------------------------------------------- mês da fatura
def mes_da_fatura(data_compra: date, dia_fechamento: int, dia_vencimento: int) -> tuple[int, int]:
    """(ano, mês do VENCIMENTO) da fatura em que a compra entra.

    A fatura fecha no dia do fechamento (compras desse dia ainda entram nela). O vencimento é no
    mesmo mês do fechamento quando o dia de vencimento vem depois do fechamento; senão, no mês seguinte.
    """
    ultimo = calendar.monthrange(data_compra.year, data_compra.month)[1]
    fecha_neste = data_compra.day <= min(dia_fechamento, ultimo)
    total = data_compra.year * 12 + data_compra.month - 1 + (0 if fecha_neste else 1)
    if dia_vencimento <= dia_fechamento:
        total += 1
    return total // 12, total % 12 + 1


def compras_da_fatura(con, cartao_id: int, ano: int, mes: int) -> dict:
    f = con.execute("SELECT * FROM faturas WHERE cartao_id = ? AND ano = ? AND mes = ?",
                    (cartao_id, ano, mes)).fetchone()
    if f is None:
        return {"fatura": None, "categorias": []}
    grupos: dict[str, dict] = {}
    for c in con.execute("SELECT * FROM compras WHERE fatura_id = ? ORDER BY data, id", (f["id"],)):
        g = grupos.setdefault(c["categoria"] or "Sem categoria", {"categoria": c["categoria"] or "Sem categoria",
                                                                    "total": 0, "compras": []})
        g["total"] += c["valor_cents"]
        g["compras"].append(dict(c))
    return {"fatura": dict(f), "categorias": sorted(grupos.values(), key=lambda g: -g["total"])}
