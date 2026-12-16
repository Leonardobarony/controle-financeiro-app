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


def item_vale_no_ano(item, ano: int) -> bool:
    """O item aparece no ano? Regra única para grade, criar ano e exportações: o período tem algum mês
    nele e, se desativado a partir de uma data, o ano não é posterior ao da desativação."""
    inicio, fim = item["inicio"], item["fim"]
    if not item["ativo"] and item["desativado_de"] and ano > int(item["desativado_de"][:4]):
        return False
    return (not inicio or inicio <= chave_mes(ano, 12)) and (not fim or fim >= chave_mes(ano, 1))


def periodo_que_soma(item) -> tuple[str | None, str | None] | None:
    """(início, fim) dos meses em que o item entra nas contas; None = em nenhum.
    Desativado soma só antes da data de desativação, e sem data não soma nada."""
    inicio, fim = item["inicio"], item["fim"]
    if not item["ativo"]:
        if not item["desativado_de"]:
            return None
        ultimo = mes_anterior(item["desativado_de"])
        fim = min(fim, ultimo) if fim else ultimo
        if inicio and fim < inicio:
            return None
    return inicio, fim


def soma_no_mes(item, ano: int, mes: int) -> bool:
    """O valor do item entra nos totais, no Controle Semanal e nas Análises deste mês?"""
    periodo = periodo_que_soma(item)
    return periodo is not None and no_periodo({"inicio": periodo[0], "fim": periodo[1]}, ano, mes)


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
    """Itens que aparecem no ano, com os 12 valores ("efetivos" = só o que soma).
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
        if not item_vale_no_ano(it, ano):
            continue
        cartao = it["valor_de_fatura_cartao_id"]
        faturas = None
        if cartao is None:
            vals = _digitados(con, it["id"], ano)
        else:
            do_cartao = faturas_do_ano(con, cartao, ano)
            vals = [f["total_cents"] if f else 0 for f in do_cartao]
            faturas = [f and {"fonte": f["fonte"], "atualizado_em": f["atualizado_em"]} for f in do_cartao]
        vale = [no_periodo(it, ano, m) for m in range(1, 13)]
        soma = [soma_no_mes(it, ano, m) for m in range(1, 13)]
        efetivos = [v if ok else 0 for v, ok in zip(vals, soma)]
        # a linha mostra o total do item mesmo quando não soma, só para consulta
        total = sum(v for v, ok in zip(vals, vale) if ok)
        # desativado sem data e sem valor no ano: some daqui se há uma linha dele em outro ano
        if not it["ativo"] and not it["desativado_de"] and not total and con.execute(
                "SELECT 1 FROM orcamento WHERE item_id = ? AND valor_cents != 0", (it["id"],)).fetchone():
            continue
        d = dict(it)
        d.update(valores=vals, no_periodo=vale, soma=soma, efetivos=efetivos, total=total,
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
    if con.execute("SELECT 1 FROM itens WHERE id = ? AND ativo = 0", (item_id,)).fetchone():
        raise ValueError("Item desativado: reative o item para mudar os valores.")
    if con.execute("SELECT 1 FROM itens WHERE id = ? AND valor_de_fatura_cartao_id IS NOT NULL",
                   (item_id,)).fetchone():
        raise ValueError("Os valores deste item vêm das faturas do cartão: não dá para digitar.")


# ---------------------------------------------------------------- item "fatura do cartão" (sem dupla contagem)
# Um item pago no cartão X com o valor vindo da fatura de X já representa a fatura inteira: outro item
# pago em X que some no mesmo período contaria de novo no orçado do cartão (mes.orcado_cartao).
def _cruzam(p, q) -> bool:
    return (p is not None and q is not None
            and (not p[0] or not q[1] or p[0] <= q[1]) and (not q[0] or not p[1] or q[0] <= p[1]))


def conflitos_fatura(con, cartao_id: int, item_id: int | None, inicio, fim, e_fatura: bool) -> list[str]:
    """Nomes dos itens que contariam duas vezes com este item (id, período que soma) pago no cartão.
    e_fatura: este item é a "fatura do cartão" -> conflita com qualquer outro pago no cartão;
    senão -> conflita com um item "fatura do cartão" desse cartão."""
    filtro = "" if e_fatura else "AND valor_de_fatura_cartao_id = cartao_id"
    outros = con.execute(f"SELECT * FROM itens WHERE forma_pagamento = 'cartao' AND cartao_id = ? AND id <> ? "
                         f"{filtro} ORDER BY nome", (cartao_id, item_id or -1))
    meu = (inicio or None, fim or None)
    return [b["nome"] for b in outros if _cruzam(meu, periodo_que_soma(b))]


def cartoes_com_dupla_contagem(con, cartoes: set[int] | None = None) -> list[dict]:
    """Pares (cartão, item fatura, outro item) que hoje contariam duas vezes; só dos cartões pedidos."""
    nomes = dict(con.execute("SELECT id, nome FROM cartoes").fetchall())
    itens = con.execute("SELECT * FROM itens WHERE forma_pagamento = 'cartao' ORDER BY nome").fetchall()
    pares = [{"cartao_id": a["cartao_id"], "cartao": nomes[a["cartao_id"]], "item": a["nome"], "outro": b["nome"]}
             for a in itens if a["valor_de_fatura_cartao_id"] == a["cartao_id"]
             for b in itens if b["cartao_id"] == a["cartao_id"] and b["id"] != a["id"]
             and _cruzam(periodo_que_soma(a), periodo_que_soma(b))]
    pares.sort(key=lambda p: (p["cartao"], p["outro"]))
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
    """Copia para `ano + 1` os itens que somam nele, só nos meses em que somam.
    Devolve quantos itens copiou."""
    novo = ano + 1
    if con.execute("SELECT 1 FROM orcamento WHERE ano = ? AND valor_cents != 0 LIMIT 1", (novo,)).fetchone():
        raise ValueError(f"O orçamento de {novo} já tem valores.")
    n = 0
    with Transacao(con):
        for it in con.execute("SELECT * FROM itens").fetchall():
            if not any(soma_no_mes(it, novo, m) for m in range(1, 13)):
                continue
            for r in con.execute("SELECT mes, valor_cents FROM orcamento WHERE item_id = ? AND ano = ?",
                                 (it["id"], ano)).fetchall():
                if soma_no_mes(it, novo, r["mes"]):
                    gravar_valor(con, it["id"], novo, r["mes"], r["valor_cents"])
            n += 1
    return n


# ---------------------------------------------------------------- ajuste único: itens sem início
def itens_sem_inicio(con) -> list[dict]:
    """Itens sem início cujo primeiro valor digitado é de um ano depois do primeiro do orçamento (foram
    criados depois e hoje aparecem nos anos anteriores). Só lista: não grava nada."""
    primeiro = con.execute("SELECT MIN(ano) FROM orcamento").fetchone()[0]
    return [{"id": r["id"], "nome": r["nome"], "grupo": r["grupo"], "inicio": r["novo_inicio"]} for r in con.execute(
        "SELECT i.id, i.nome, i.grupo, printf('%04d-%02d', MIN(o.ano * 100 + o.mes) / 100, "
        "MIN(o.ano * 100 + o.mes) % 100) novo_inicio FROM itens i JOIN orcamento o ON o.item_id = i.id "
        "AND o.valor_cents != 0 WHERE i.inicio IS NULL AND i.valor_de_fatura_cartao_id IS NULL "
        "GROUP BY i.id HAVING MIN(o.ano) > ? AND (i.fim IS NULL OR i.fim >= novo_inicio) ORDER BY i.nome", (primeiro,))]


# ---------------------------------------------------------------- excluir item
def excluir_item(con, item_id: int) -> None:
    """Apaga o item de todos os anos (valores, parcelas, exceções e contas não pagas). As contas pagas
    ficam como histórico, sem vínculo. Cartões, faturas e compras não são tocados."""
    with Transacao(con):
        it = con.execute("SELECT * FROM itens WHERE id = ?", (item_id,)).fetchone()
        if it is None:
            raise ValueError("Item não encontrado.")
        forma = it["forma_recebimento"] if it["grupo"] == "receitas" else it["forma_pagamento"]
        con.execute("UPDATE contas_mes SET item_id = NULL, nome_item = ?, grupo_item = ?, forma_item = ? "
                    "WHERE item_id = ? AND status = 'pago'", (it["nome"], it["grupo"], forma, item_id))
        con.execute("DELETE FROM itens WHERE id = ?", (item_id,))  # o resto sai em cascata
        # meta e saldo de investimento: o id pode ser reaproveitado por um item novo
        con.execute("DELETE FROM config WHERE chave = ?", (f"simulacao:{item_id}",))


def nome_grupo(g: str) -> str:
    return NOMES_GRUPOS[g]
