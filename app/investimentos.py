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


def _salvo(con, item_id: int) -> dict:
    """Taxa, saldo e meta guardados do item. "inicial" é o nome antigo do saldo."""
    r = con.execute("SELECT valor FROM config WHERE chave = ?", (f"simulacao:{item_id}",)).fetchone()
    d = json.loads(r[0]) if r else {}
    if "inicial" in d:
        d["saldo"] = d.pop("inicial")
    return d


def _gravar(con, item_id: int, dados: dict) -> None:
    con.execute("INSERT INTO config (chave, valor) VALUES (?, ?) ON CONFLICT (chave) DO UPDATE SET valor = excluded.valor",
                (f"simulacao:{item_id}", json.dumps(dados)))


def _pago(con, item_id: int) -> int:
    """Total já marcado como pago no Controle Semanal para o item."""
    return con.execute("SELECT COALESCE(SUM(COALESCE(valor_pago_cents, valor_previsto_cents)), 0) FROM contas_mes "
                       "WHERE item_id = ? AND status = 'pago'", (item_id,)).fetchone()[0]


def _guardado(con, item_id: int, salvo: dict) -> int:
    """Saldo informado mais o que foi pago depois dele ("base" é o total pago quando o saldo foi informado)."""
    return max(0, salvo.get("saldo", 0) + _pago(con, item_id) - salvo.get("base", 0))


def guardar_taxa(con, item_id: int, taxa: str, tipo: str) -> None:
    _gravar(con, item_id, {**_salvo(con, item_id), "taxa": taxa, "tipo": tipo})


def salvar_meta(con, item_id: int, meta: int, prazo: str | None, saldo: int, taxa: str, tipo: str) -> None:
    if not any(i["id"] == item_id for i in _itens(con)):
        raise ValueError("Item de investimento não encontrado.")
    if meta < 0 or saldo < 0:
        raise ValueError("Os valores não podem ser negativos.")
    if taxa:
        _taxa_mensal(taxa, tipo)
    _gravar(con, item_id, {"saldo": saldo, "base": _pago(con, item_id), "taxa": taxa or None, "tipo": tipo,
                           "meta": meta or None, "prazo": prazo if meta else None})


def _situacao(con, item_id: int, salvo: dict, guardado: int, hoje: date) -> dict:
    """{situacao, previsao "AAAA-MM" ou None, extra = aporte a mais por mês para cumprir o prazo}."""
    meta, prazo = salvo.get("meta"), salvo.get("prazo")
    r = {"situacao": "sem_meta", "previsao": None, "extra": None}
    if not meta:
        return r
    if guardado >= meta:
        return {**r, "situacao": "atingida"}
    try:
        aportes = aportes_do_orcamento(con, item_id, MAX_MESES, hoje)[0]
    except ValueError:  # orçamento sem nenhum valor
        total = hoje.year * 12 + hoje.month - 1
        aportes = [(n // 12, n % 12 + 1, 0) for n in range(total, total + MAX_MESES)]
    j = _taxa_mensal(salvo["taxa"], salvo.get("tipo", "anual")) if salvo.get("taxa") else 0.0
    saldo, ate_o_prazo, meses = float(guardado), float(guardado), 0
    for ano, mes, aporte in aportes:
        saldo += saldo * j + aporte
        if prazo and f"{ano:04d}-{mes:02d}" <= prazo:
            ate_o_prazo, meses = saldo, meses + 1
        if round(saldo) >= meta:
            r["previsao"] = f"{ano:04d}-{mes:02d}"
            break
    if not prazo:
        r["situacao"] = "sem_prazo" if r["previsao"] else "nao_alcanca"
    elif prazo < f"{hoje.year:04d}-{hoje.month:02d}":
        r["situacao"] = "vencido"
    elif r["previsao"] and r["previsao"] <= prazo:
        r["situacao"] = "no_caminho"
    else:
        # o que cada R$ 1 a mais por mês vira até o prazo
        fator = ((1 + j) ** meses - 1) / j if j and meses else meses
        r.update(situacao="faltam", extra=math.ceil((meta - ate_o_prazo) / (fator or 1) - 1e-6))
    return r


def listar(con: sqlite3.Connection, hoje: date | None = None) -> list[dict]:
    """Itens de investimento com taxa, já guardado, meta e a situação dela."""
    hoje = hoje or date.today()
    saida = []
    for it in _itens(con):
        salvo = _salvo(con, it["id"])
        guardado = _guardado(con, it["id"], salvo)
        saida.append({"id": it["id"], "nome": it["nome"], "taxa": salvo.get("taxa"), "tipo": salvo.get("tipo", "anual"),
                      "guardado": guardado, "meta": salvo.get("meta"), "prazo": salvo.get("prazo"),
                      **_situacao(con, it["id"], salvo, guardado, hoje)})
    return saida


def comparar(con, meses: int, hoje: date | None = None) -> dict:
    """Um investimento por linha, no mesmo período: já guardado, aportes do orçamento e a taxa de cada um."""
    itens, repetido = [], None
    for it in _itens(con):
        salvo = _salvo(con, it["id"])
        guardado = _guardado(con, it["id"], salvo)
        calendario, rep = aportes_do_orcamento(con, it["id"], meses, hoje)
        r = simular(guardado, [v for _, _, v in calendario], salvo.get("taxa") or "0", salvo.get("tipo", "anual"))
        repetido = repetido or rep
        itens.append({"id": it["id"], "nome": it["nome"], "guardado": guardado, "taxa": salvo.get("taxa"),
                      "tipo": salvo.get("tipo", "anual"), "investido": r["investido"], "juros": r["juros"],
                      "final": r["final"]})
    total = {c: sum(i[c] for i in itens) for c in ("guardado", "investido", "juros", "final")}
    return {"itens": itens, "total": total, "repetido": repetido}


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
    pagos = {(r[0], r[1], r[2]): r[3] for r in con.execute(
        "SELECT ano, mes, item_id, SUM(valor_previsto_cents) FROM contas_mes WHERE status = 'pago' "
        "AND item_id IS NOT NULL GROUP BY ano, mes, item_id")}
    saida, repetido = [], None
    for _ in range(meses):
        total = 0
        for it in itens:
            if not orc.soma_no_mes(it, ano, mes):
                continue
            previsto = repetir[it["id"]] if ano > ultimo else orc.valor(con, it["id"], ano, mes)
            total += max(0, previsto - pagos.get((ano, mes, it["id"]), 0))
        if ano > ultimo and repetido is None:
            repetido = (ano, mes)
        saida.append((ano, mes, total))
        ano, mes = (ano + 1, 1) if mes == 12 else (ano, mes + 1)
    return saida, repetido
