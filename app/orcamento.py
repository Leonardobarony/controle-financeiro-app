"""Regras do orçamento anual: período do item, divisão em parcelas e totais do mês."""
from __future__ import annotations

import sqlite3
from decimal import ROUND_HALF_UP, Decimal

from app.db import GRUPOS, NOMES_GRUPOS, Transacao
from app.texto import chave_alfabetica, normalizar

GASTOS = ("essencial", "estilo_vida", "investimentos")


def chave_mes(ano: int, mes: int) -> str:
    return f"{ano:04d}-{mes:02d}"


def mes_anterior(chave: str) -> str:
    ano, mes = int(chave[:4]), int(chave[5:7])
    return chave_mes(ano - 1, 12) if mes == 1 else chave_mes(ano, mes - 1)


def somar_meses(chave: str, n: int) -> str:
    ano, mes = int(chave[:4]), int(chave[5:7])
    total = ano * 12 + (mes - 1) + n
    return chave_mes(total // 12, total % 12 + 1)


def no_periodo(item, ano: int, mes: int) -> bool:
    """O item vale nesse mês? (início/fim inclusivos; vazio = sem limite)."""
    k = chave_mes(ano, mes)
    return (not item["inicio"] or item["inicio"] <= k) and (not item["fim"] or k <= item["fim"])


def dividir(valor_cents: int, parcelas: list, dia_padrao: int | None) -> list[tuple[int | None, int]]:
    """Divide o valor do mês nas parcelas do item -> [(dia, centavos)].

    Cada parcela tem valor fixo (valor_cents), percentual (percentual_bp, 5000 = 50%) ou nenhum dos
    dois (= o restante). Parcelas fixas/percentuais nunca passam do que sobra; o que sobrar sem uma
    parcela "restante" vai para a última. Parcelas zeradas somem (ex.: mês com valor menor).
    """
    if not parcelas:
        return [(dia_padrao, valor_cents)] if valor_cents else []
    sinal = -1 if valor_cents < 0 else 1
    total = abs(valor_cents)
    restante = total
    partes: list[list] = []
    idx_resto = None
    for p in parcelas:
        fixo, pct = p["valor_cents"], p["percentual_bp"] if "percentual_bp" in p.keys() else None
        if fixo is None and pct is None:
            idx_resto = len(partes)
            partes.append([p["dia"], 0])
            continue
        if fixo is not None:
            v = fixo
        else:
            v = int((Decimal(total) * pct / 10000).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        v = max(0, min(v, restante))
        restante -= v
        partes.append([p["dia"], v])
    if restante:
        partes[idx_resto if idx_resto is not None else -1][1] += restante
    return [(d, sinal * v) for d, v in partes if v]


def chave_item(nome: str) -> tuple:
    """Ordem dos itens nas telas: alfabética, com o item chamado exatamente "Outros" por último."""
    return normalizar(nome) == "outros", chave_alfabetica(nome)


# ---------------------------------------------------------------- item com o valor vindo da fatura
# O valor não é gravado no orçamento: é lido das faturas a cada consulta. Os valores digitados ficam
# guardados e voltam a valer se o vínculo for desfeito.
def faturas_do_ano(con, cartao_id: int, ano: int) -> list[dict | None]:
    """Fatura que vence em cada mês (aberta, futura ou fechada). Sem valor a pagar (zerada ou com
    crédito) conta como não existir."""
    meses: list[dict | None] = [None] * 12
    for f in con.execute("SELECT mes, total_cents, fonte, atualizado_em FROM faturas "
                         "WHERE cartao_id = ? AND ano = ? AND total_cents > 0", (cartao_id, ano)):
        meses[f["mes"] - 1] = dict(f)
    return meses


def _digitados(con, item_id: int, ano: int) -> list[int]:
    vals = [0] * 12
    for r in con.execute("SELECT mes, valor_cents FROM orcamento WHERE item_id = ? AND ano = ?", (item_id, ano)):
        vals[r["mes"] - 1] = r["valor_cents"]
    return vals


def valores_do_ano(con, item, ano: int) -> list[int]:
    """Os 12 valores que valem para o item no ano (sem olhar o período)."""
    cartao = item["valor_de_fatura_cartao_id"]
    if cartao is None:
        return _digitados(con, item["id"], ano)
    return [f["total_cents"] if f else 0 for f in faturas_do_ano(con, cartao, ano)]


# ---------------------------------------------------------------- leitura do ano
def itens_do_ano(con: sqlite3.Connection, ano: int) -> list[dict]:
    """Itens com os 12 valores do ano. Itens desativados só aparecem se tiverem valor no ano.
    Ordem (tela e exportações): grupo, nome em ordem alfabética e o item "Outros" por último.
    "faturas" é None nos itens digitados; nos ligados a um cartão, o que há em cada mês."""
    parcelas: dict[int, list[dict]] = {}
    for r in con.execute("SELECT * FROM item_parcelas ORDER BY item_id, ordem"):
        parcelas.setdefault(r["item_id"], []).append(
            {"dia": r["dia"], "valor_cents": r["valor_cents"], "percentual_bp": r["percentual_bp"]})
    excecoes: dict[int, list[dict]] = {}
    for r in con.execute("SELECT * FROM excecoes_mes ORDER BY ano, mes"):
        excecoes.setdefault(r["item_id"], []).append({"ano": r["ano"], "mes": r["mes"], "dia": r["dia"]})
    saida = []
    ordem_grupo = {g: i for i, g in enumerate(GRUPOS)}
    for it in con.execute("SELECT * FROM itens").fetchall():
        cartao = it["valor_de_fatura_cartao_id"]
        faturas = None
        if cartao is None:
            vals = _digitados(con, it["id"], ano)
        else:
            do_cartao = faturas_do_ano(con, cartao, ano)
            vals = [f["total_cents"] if f else 0 for f in do_cartao]
            faturas = [f and {"fonte": f["fonte"], "atualizado_em": f["atualizado_em"]} for f in do_cartao]
        vale = [no_periodo(it, ano, m) for m in range(1, 13)]
        efetivos = [v if ok else 0 for v, ok in zip(vals, vale)]
        if not it["ativo"] and not any(efetivos):
            continue
        d = dict(it)
        d.update(valores=vals, no_periodo=vale, efetivos=efetivos, total=sum(efetivos),
                 parcelas=parcelas.get(it["id"], []), excecoes=excecoes.get(it["id"], []), faturas=faturas)
        saida.append(d)
    saida.sort(key=lambda d: (ordem_grupo[d["grupo"]], chave_item(d["nome"]), d["id"]))
    return saida


def totais(itens: list[dict]) -> dict:
    """Totais mensais: receita, cada grupo, gastos (Essencial + Estilo de vida + Investimentos),
    sobra e % de cada grupo sobre a receita (None quando a receita é zero)."""
    por = {g: [0] * 12 for g in GRUPOS}
    for it in itens:
        for i, v in enumerate(it["efetivos"]):
            por[it["grupo"]][i] += v
    receita = por["receitas"]
    gastos = [sum(por[g][i] for g in GASTOS) for i in range(12)]
    sobra = [receita[i] - gastos[i] for i in range(12)]
    pct = {g: [round(por[g][i] * 100 / receita[i], 1) if receita[i] else None for i in range(12)] for g in GASTOS}
    return {"receita": receita, "grupos": por, "gastos": gastos, "sobra": sobra, "percentual": pct,
            "ano": {"receita": sum(receita), "gastos": sum(gastos), "sobra": sum(sobra),
                    **{g: sum(por[g]) for g in GRUPOS}}}


# ---------------------------------------------------------------- alterações de valores
def gravar_valor(con, item_id: int, ano: int, mes: int, valor_cents: int) -> None:
    """Valor digitado (ou vindo de planilha)."""
    con.execute("INSERT INTO orcamento (item_id, ano, mes, valor_cents) VALUES (?, ?, ?, ?) "
                "ON CONFLICT (item_id, ano, mes) DO UPDATE SET valor_cents = excluded.valor_cents, fonte = NULL",
                (item_id, ano, mes, valor_cents))


def exigir_digitavel(con, item_id: int) -> None:
    if con.execute("SELECT 1 FROM itens WHERE id = ? AND valor_de_fatura_cartao_id IS NOT NULL",
                   (item_id,)).fetchone():
        raise ValueError("Os valores deste item vêm das faturas do cartão no Organizze: não dá para digitar.")


# ---------------------------------------------------------------- item "fatura do cartão" (sem dupla contagem)
# Um item pago no cartão X com o valor vindo da fatura de X já representa a fatura inteira: outro item
# pago em X no mesmo período seria somado de novo no orçado do cartão (mes.orcado_cartao soma por
# período, esteja o item ativo ou não).
_CRUZA = ("(a.inicio IS NULL OR b.fim IS NULL OR a.inicio <= b.fim) AND "
          "(b.inicio IS NULL OR a.fim IS NULL OR b.inicio <= a.fim)")


def conflitos_fatura(con, cartao_id: int, item_id: int | None, inicio, fim, e_fatura: bool) -> list[str]:
    """Nomes dos itens que contariam duas vezes com este item (id, período) pago no cartão.
    e_fatura: este item é a "fatura do cartão" -> conflita com qualquer outro pago no cartão;
    senão -> conflita com um item "fatura do cartão" desse cartão."""
    filtro = "" if e_fatura else "AND b.valor_de_fatura_cartao_id = b.cartao_id"
    sql = (f"SELECT b.nome FROM (SELECT ? inicio, ? fim) a, itens b WHERE b.forma_pagamento = 'cartao' "
           f"AND b.cartao_id = ? AND b.id <> ? {filtro} AND {_CRUZA} ORDER BY b.nome")
    return [r[0] for r in con.execute(sql, (inicio or None, fim or None, cartao_id, item_id or -1))]


def cartoes_com_dupla_contagem(con, cartoes: set[int] | None = None) -> list[dict]:
    """Pares (cartão, item fatura, outro item) que hoje contariam duas vezes; só dos cartões pedidos."""
    pares = [dict(r) for r in con.execute(
        "SELECT a.cartao_id, k.nome cartao, a.nome item, b.nome outro FROM itens a "
        "JOIN cartoes k ON k.id = a.cartao_id JOIN itens b ON b.forma_pagamento = 'cartao' "
        "AND b.cartao_id = a.cartao_id AND b.id <> a.id "
        f"WHERE a.forma_pagamento = 'cartao' AND a.valor_de_fatura_cartao_id = a.cartao_id AND {_CRUZA} "
        "ORDER BY k.nome, b.nome")]
    return [p for p in pares if cartoes is None or p["cartao_id"] in cartoes]


def valor_digitado(con, item_id: int, ano: int, mes: int) -> int:
    r = con.execute("SELECT valor_cents FROM orcamento WHERE item_id = ? AND ano = ? AND mes = ?",
                    (item_id, ano, mes)).fetchone()
    return r[0] if r else 0


def valor(con, item_id: int, ano: int, mes: int) -> int:
    """O que vale no mês: o digitado ou, no item ligado a um cartão, a fatura que vence no mês."""
    it = con.execute("SELECT valor_de_fatura_cartao_id FROM itens WHERE id = ?", (item_id,)).fetchone()
    if it is None or it[0] is None:
        return valor_digitado(con, item_id, ano, mes)
    f = faturas_do_ano(con, it[0], ano)[mes - 1]
    return f["total_cents"] if f else 0


def copiar_para_seguintes(con, item_id: int, ano: int, mes: int) -> None:
    exigir_digitavel(con, item_id)
    v = valor_digitado(con, item_id, ano, mes)
    with Transacao(con):
        for m in range(mes + 1, 13):
            gravar_valor(con, item_id, ano, m, v)


def reajustar(con, item_id: int, ano: int, mes: int, *, percentual: Decimal | None = None,
              novo_valor: int | None = None) -> None:
    """A partir do mês (inclusive) até dezembro: aplica um percentual sobre o valor de cada mês
    ou troca todos por um valor novo."""
    if (percentual is None) == (novo_valor is None):
        raise ValueError("informe percentual ou novo valor")
    exigir_digitavel(con, item_id)
    with Transacao(con):
        for m in range(mes, 13):
            if novo_valor is not None:
                v = novo_valor
            else:
                atual = valor_digitado(con, item_id, ano, m)
                v = int((Decimal(atual) * (1 + percentual / 100)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
            gravar_valor(con, item_id, ano, m, v)


def criar_ano_seguinte(con, ano: int) -> int:
    """Copia os 12 valores de cada item ativo de `ano` para `ano + 1`. Devolve quantos itens copiou."""
    novo = ano + 1
    if con.execute("SELECT 1 FROM orcamento WHERE ano = ? AND valor_cents != 0 LIMIT 1", (novo,)).fetchone():
        raise ValueError(f"O orçamento de {novo} já tem valores.")
    n = 0
    with Transacao(con):
        for it in con.execute("SELECT id FROM itens WHERE ativo = 1").fetchall():
            for r in con.execute("SELECT mes, valor_cents FROM orcamento WHERE item_id = ? AND ano = ?",
                                 (it["id"], ano)).fetchall():
                gravar_valor(con, it["id"], novo, r["mes"], r["valor_cents"])
            n += 1
    return n


def nome_grupo(g: str) -> str:
    return NOMES_GRUPOS[g]
