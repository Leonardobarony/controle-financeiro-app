"""Página Investimentos: juros compostos, com valores digitados ou tirados do orçamento."""
from __future__ import annotations

import json
import math
import sqlite3
from datetime import date
from decimal import Decimal, InvalidOperation

from app import orcamento as orc

MAX_MESES = 600


def _taxa_mensal(taxa: str, tipo: str) -> float:
    try:
        t = Decimal(str(taxa).replace("%", "").replace(",", ".").strip())
    except InvalidOperation:
        raise ValueError("Informe a taxa de juros. Ex.: 13,75.")
    if not t.is_finite() or not 0 <= t <= 1000:
        raise ValueError("A taxa de juros precisa estar entre 0 e 1000%.")
    if tipo not in ("anual", "mensal"):
        raise ValueError("Escolha taxa anual ou mensal.")
    return float(t) / 100 if tipo == "mensal" else (1 + float(t) / 100) ** (1 / 12) - 1


def simular(inicial: int, aportes: list[int], taxa: str, tipo: str) -> dict:
    """Valores em centavos. O juro do mês incide sobre o saldo anterior e o aporte entra no fim do mês."""
    j = _taxa_mensal(taxa, tipo)
    saldo, investido, linhas = float(inicial), inicial, []
    for n, aporte in enumerate(aportes, start=1):
        juros = saldo * j
        saldo += juros + aporte
        investido += aporte
        if not math.isfinite(saldo) or saldo > 1e17:
            raise ValueError("Com essa taxa e esse período o valor fica grande demais. Diminua um dos dois.")
        acumulado = round(saldo)
        linhas.append({"n": n, "aporte": aporte, "juros": round(juros), "investido": investido,
                       "juros_total": acumulado - investido, "acumulado": acumulado})
    final = round(saldo)
    return {"linhas": linhas, "final": final, "investido": investido, "juros": final - investido}


def _itens(con) -> list:
    rows = con.execute("SELECT * FROM itens WHERE grupo = 'investimentos'").fetchall()
    return sorted(rows, key=lambda i: orc.chave_item(i["nome"]))


def listar(con: sqlite3.Connection) -> list[dict]:
    """Itens de investimento com o valor inicial e a taxa guardados na última simulação de cada um."""
    saida = []
    for it in _itens(con):
        r = con.execute("SELECT valor FROM config WHERE chave = ?", (f"simulacao:{it['id']}",)).fetchone()
        salvo = json.loads(r[0]) if r else {}
        saida.append({"id": it["id"], "nome": it["nome"], "inicial": salvo.get("inicial"),
                      "taxa": salvo.get("taxa"), "tipo": salvo.get("tipo", "anual")})
    return saida


def guardar(con, item_id: int, inicial: int, taxa: str, tipo: str) -> None:
    con.execute("INSERT INTO config (chave, valor) VALUES (?, ?) ON CONFLICT (chave) DO UPDATE SET valor = excluded.valor",
                (f"simulacao:{item_id}", json.dumps({"inicial": inicial, "taxa": taxa, "tipo": tipo})))


def aportes_do_orcamento(con, item_id: int | None, meses: int,
                         hoje: date | None = None) -> tuple[list[tuple[int, int, int]], tuple[int, int] | None]:
    """([(ano, mês, centavos)], primeiro mês repetido ou None). item_id None soma todos os investimentos.
    Começa no mês atual, ou em janeiro do primeiro ano do orçamento se ele ainda não começou. Depois do
    último ano do orçamento vale o último valor preenchido dele, enquanto o item ainda somar."""
    hoje = hoje or date.today()
    itens = [i for i in _itens(con) if item_id is None or i["id"] == item_id]
    if not itens:
        raise ValueError("Item de investimento não encontrado." if item_id else
                         "Não há itens de Investimentos no orçamento.")
    primeiro, ultimo = con.execute("SELECT MIN(ano), MAX(ano) FROM orcamento").fetchone()
    if primeiro is None:
        raise ValueError("O orçamento ainda não tem valores.")
    ano, mes = max((hoje.year, hoje.month), (primeiro, 1))
    repetir = {}
    for it in itens:
        preenchidos = [v for v in orc.valores_do_ano(con, it, ultimo) if v]
        repetir[it["id"]] = preenchidos[-1] if preenchidos else 0
    saida, repetido = [], None
    for _ in range(meses):
        total = 0
        for it in itens:
            if not orc.soma_no_mes(it, ano, mes):
                continue
            total += repetir[it["id"]] if ano > ultimo else orc.valor(con, it["id"], ano, mes)
        if ano > ultimo and repetido is None:
            repetido = (ano, mes)
        saida.append((ano, mes, total))
        ano, mes = (ano + 1, 1) if mes == 12 else (ano, mes + 1)
    return saida, repetido
