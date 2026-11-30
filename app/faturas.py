"""Faturas dos cartões: mês da fatura e sincronização com o Organizze (só leitura)."""
from __future__ import annotations

import calendar
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime

from app.db import Transacao
from app.texto import normalizar, palavras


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


# ---------------------------------------------------------------- Organizze
def _casar_cartao(cartao, remotos: list[dict]) -> dict | None:
    if cartao["organizze_id"]:
        for r in remotos:
            if r["id"] == cartao["organizze_id"]:
                return r
    alvo = normalizar(cartao["nome"])
    for r in remotos:
        if normalizar(r["name"]) == alvo:
            return r
    p = palavras(cartao["nome"]) - {"cartao", "de", "credito"}
    pontos = sorted(((len(p & palavras(r["name"])), r) for r in remotos if not r.get("archived")),
                    key=lambda x: -x[0])
    if pontos and pontos[0][0] > 0 and (len(pontos) == 1 or pontos[0][0] > pontos[1][0]):
        return pontos[0][1]
    return None


def _nome_categoria(cats: dict[int, dict], cid) -> str:
    c = cats.get(cid)
    return c["name"] if c else "Sem categoria"


def periodo_sincronizacao(con: sqlite3.Connection, hoje: date | None = None) -> tuple[str, str]:
    """Do início do ano mais antigo do orçamento (ou do ano atual) até 12 meses à frente."""
    hoje = hoje or date.today()
    anos = [r[0] for r in con.execute("SELECT DISTINCT ano FROM orcamento")] or [hoje.year]
    ini = date(min(min(anos), hoje.year), 1, 1)
    fim_total = hoje.year * 12 + hoje.month - 1 + 12
    fim = date(fim_total // 12, fim_total % 12 + 1, 1)
    fim = date(fim.year, fim.month, calendar.monthrange(fim.year, fim.month)[1])
    return ini.isoformat(), fim.isoformat()


def sincronizar(con: sqlite3.Connection, api, hoje: date | None = None) -> dict:
    """Busca cartões, categorias, faturas e compras. Substitui as faturas dos cartões com fonte Organizze."""
    rel = {"cartoes": [], "sem_par": [], "faturas": 0, "compras": 0, "avisos": []}
    remotos = api.cartoes() or []
    guardar_cartoes_remotos(con, remotos)
    cats = {c["id"]: c for c in (api.categorias() or [])}
    inicio, fim = periodo_sincronizacao(con, hoje)
    rel["periodo"] = [inicio, fim]

    locais = con.execute("SELECT * FROM cartoes WHERE ativo = 1 AND fonte = 'organizze'").fetchall()
    pares = []
    for c in locais:
        r = _casar_cartao(c, remotos)
        if r is None:
            rel["sem_par"].append(c["nome"])
            continue
        pares.append((c, r))

    def buscar(par):
        c, r = par
        faturas = [f for f in (api.faturas(r["id"], inicio, fim) or []) if inicio <= f["date"] <= fim]
        com_detalhe = []
        for f in faturas:
            det = api.fatura(r["id"], f["id"]) if f.get("amount_cents") or f.get("balance_cents") else {"transactions": []}
            com_detalhe.append((f, (det or {}).get("transactions") or []))
        return c, r, com_detalhe

    with ThreadPoolExecutor(max_workers=3) as ex:
        resultados = list(ex.map(buscar, pares))

    with Transacao(con):
        for c, r, faturas in resultados:
            con.execute("UPDATE cartoes SET organizze_id = ?, dia_fechamento = COALESCE(dia_fechamento, ?), "
                        "dia_vencimento = COALESCE(dia_vencimento, ?), "
                        "limite_cents = CASE WHEN limite_manual = 1 THEN limite_cents ELSE ? END WHERE id = ?",
                        (r["id"], r.get("closing_day"), r.get("due_day"), r.get("limit_cents") or None, c["id"]))
            rel["cartoes"].append(f"{c['nome']} = {r['name']} ({len(faturas)} faturas)")
            for f, transacoes in faturas:
                venc = f["date"]
                ano, mes = int(venc[:4]), int(venc[5:7])
                total = -int(f.get("amount_cents") or 0)
                con.execute(
                    "INSERT INTO faturas (cartao_id, ano, mes, vencimento, inicio, fechamento, total_cents, fonte, "
                    "organizze_id, atualizado_em) VALUES (?, ?, ?, ?, ?, ?, ?, 'organizze', ?, datetime('now', 'localtime')) "
                    "ON CONFLICT (cartao_id, ano, mes) DO UPDATE SET vencimento = excluded.vencimento, "
                    "inicio = excluded.inicio, fechamento = excluded.fechamento, total_cents = excluded.total_cents, "
                    "fonte = 'organizze', organizze_id = excluded.organizze_id, atualizado_em = excluded.atualizado_em",
                    (c["id"], ano, mes, venc, f.get("starting_date"), f.get("closing_date"), total, f["id"]))
                fid = con.execute("SELECT id FROM faturas WHERE cartao_id = ? AND ano = ? AND mes = ?",
                                  (c["id"], ano, mes)).fetchone()[0]
                con.execute("DELETE FROM compras WHERE fatura_id = ?", (fid,))
                for t in transacoes:
                    if not t.get("amount_cents"):
                        continue
                    n = t.get("total_installments") or 1
                    parcela = f"{t.get('installment') or 1}/{n}" if n > 1 else None
                    con.execute(
                        "INSERT INTO compras (fatura_id, cartao_id, data, descricao, valor_cents, parcela, categoria, "
                        "origem_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (cartao_id, origem_id) DO UPDATE SET "
                        "fatura_id = excluded.fatura_id, data = excluded.data, descricao = excluded.descricao, "
                        "valor_cents = excluded.valor_cents, parcela = excluded.parcela, categoria = excluded.categoria",
                        (fid, c["id"], t["date"], t.get("description") or "", -int(t["amount_cents"]), parcela,
                         _nome_categoria(cats, t.get("category_id")), f"org:{t['id']}"))
                    rel["compras"] += 1
                rel["faturas"] += 1
        con.execute("INSERT INTO config (chave, valor) VALUES ('organizze_ultima', ?) "
                    "ON CONFLICT (chave) DO UPDATE SET valor = excluded.valor",
                    (datetime.now().isoformat(timespec="seconds"),))
    return rel


def guardar_cartoes_remotos(con, remotos: list[dict]) -> None:
    lista = [{"id": r["id"], "nome": r["name"], "fechamento": r.get("closing_day"), "vencimento": r.get("due_day")}
             for r in remotos if not r.get("archived")]
    con.execute("INSERT INTO config (chave, valor) VALUES ('organizze_cartoes', ?) "
                "ON CONFLICT (chave) DO UPDATE SET valor = excluded.valor", (json.dumps(lista, ensure_ascii=False),))


def cartoes_remotos(con) -> list[dict]:
    r = con.execute("SELECT valor FROM config WHERE chave = 'organizze_cartoes'").fetchone()
    return json.loads(r[0]) if r else []


def ultima_atualizacao(con) -> str | None:
    r = con.execute("SELECT valor FROM config WHERE chave = 'organizze_ultima'").fetchone()
    return r[0] if r else None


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
