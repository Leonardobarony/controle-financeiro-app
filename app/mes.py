"""Controle Semanal: geração do mês a partir do orçamento, cartões, quinzenas e resumo.

Regras:
- Cada item de Essencial, Estilo de vida e Investimentos pago FORA do cartão vira uma conta por
  parcela; cada receita vira uma linha de recebimento por parcela.
- Item pago no cartão nunca vira conta: entra só no ORÇADO do cartão (sem dupla contagem).
- Gerar de novo atualiza valor e vencimento das linhas ainda "a pagar" e apaga as que deixaram
  de existir. Linhas pagas ou "não se aplica" não mudam.
"""
from __future__ import annotations

import calendar
import sqlite3
from datetime import date

from app import orcamento as orc
from app.db import NOMES_GRUPOS, Transacao
from app.texto import chave_alfabetica

GRUPOS_CONTA = ("essencial", "estilo_vida", "investimentos")


def data_no_mes(ano: int, mes: int, dia: int | None) -> str | None:
    """Dia 31 em fevereiro vira o último dia do mês."""
    if not dia:
        return None
    return date(ano, mes, min(dia, calendar.monthrange(ano, mes)[1])).isoformat()


def _parcelas_do_item(con, it, ano: int, mes: int, valor: int) -> list[tuple[int | None, int]]:
    exc = con.execute("SELECT dia FROM excecoes_mes WHERE item_id = ? AND ano = ? AND mes = ?",
                      (it["id"], ano, mes)).fetchone()
    if exc:
        return [(exc["dia"], valor)] if valor else []
    parcelas = con.execute("SELECT * FROM item_parcelas WHERE item_id = ? ORDER BY ordem", (it["id"],)).fetchall()
    return orc.dividir(valor, parcelas, it["dia_vencimento"])


def gerar_mes(con: sqlite3.Connection, ano: int, mes: int) -> None:
    with Transacao(con):
        for it in con.execute("SELECT * FROM itens").fetchall():
            receita = it["grupo"] == "receitas"
            esperado: dict[int, tuple[int | None, int]] = {}
            # cartão: entra só na fatura; "aparece no Controle Semanal = não": fica de fora
            if it["aparece_semanal"] and (receita or it["forma_pagamento"] != "cartao"):
                valor = orc.valor(con, it["id"], ano, mes) if orc.soma_no_mes(it, ano, mes) else 0
                esperado = dict(enumerate(_parcelas_do_item(con, it, ano, mes, valor)))
            existentes = {r["parcela"]: r for r in con.execute(
                "SELECT * FROM contas_mes WHERE ano = ? AND mes = ? AND item_id = ?", (ano, mes, it["id"]))}
            for idx, (dia, valor) in esperado.items():
                venc = data_no_mes(ano, mes, dia)
                r = existentes.get(idx)
                if r is None:
                    con.execute("INSERT INTO contas_mes (ano, mes, item_id, parcela, tipo, valor_previsto_cents, "
                                "vencimento) VALUES (?, ?, ?, ?, ?, ?, ?)",
                                (ano, mes, it["id"], idx, "receita" if receita else "conta", valor, venc))
                elif r["status"] == "a_pagar":
                    con.execute("UPDATE contas_mes SET valor_previsto_cents = ?, tipo = ?, "
                                "vencimento = CASE WHEN vencimento_manual THEN vencimento ELSE ? END WHERE id = ?",
                                (valor, "receita" if receita else "conta", venc, r["id"]))
            for idx, r in existentes.items():
                if idx not in esperado and r["status"] == "a_pagar":
                    con.execute("DELETE FROM contas_mes WHERE id = ?", (r["id"],))


# ---------------------------------------------------------------- valores
def valor_efetivo(status: str, previsto: int, pago: int | None) -> int:
    if status == "nao_se_aplica":
        return 0
    if status == "pago":
        return previsto if pago is None else pago
    return previsto


def fatura_realizada(con, cartao_id: int, ano: int, mes: int, hoje: date | None = None) -> tuple[int | None, bool]:
    """(total da fatura que vence neste mês, é prévia?). Sem dados -> (None, False).
    A fonte (Organizze ou importação) entra nas etapas 4 e 5."""
    tem = con.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'faturas'").fetchone()
    if not tem:
        return None, False
    r = con.execute("SELECT total_cents, fechamento FROM faturas WHERE cartao_id = ? AND ano = ? AND mes = ?",
                    (cartao_id, ano, mes)).fetchone()
    if r is None:
        return None, False
    return r["total_cents"], not fatura_fechada(r["fechamento"], hoje)


def fatura_fechada(fechamento: str | None, hoje: date | None = None) -> bool:
    """A fatura fecha no dia do fechamento (compras desse dia ainda entram); depois dele está fechada."""
    if not fechamento:
        return False
    return (hoje or date.today()).isoformat() > fechamento


def importada_aberta(con, cartao_id: int, ano: int, mes: int, hoje: date | None = None) -> bool:
    """Fatura digitada ou importada de arquivo que ainda vai receber compras: até o fechamento ou,
    sem dia de fechamento, até o vencimento (sem os dois, até o fim do mês)."""
    r = con.execute("SELECT k.fonte, f.fechamento, f.vencimento FROM faturas f JOIN cartoes k ON k.id = f.cartao_id "
                    "WHERE f.cartao_id = ? AND f.ano = ? AND f.mes = ?", (cartao_id, ano, mes)).fetchone()
    if r is None or r["fonte"] != "importacao":
        return False
    return not fatura_fechada(r["fechamento"] or r["vencimento"] or data_no_mes(ano, mes, 31), hoje)


def orcado_cartao(con, cartao_id: int, ano: int, mes: int) -> int:
    total = 0
    for it in con.execute("SELECT * FROM itens WHERE forma_pagamento = 'cartao' AND cartao_id = ?",
                          (cartao_id,)).fetchall():
        if orc.soma_no_mes(it, ano, mes):
            total += orc.valor(con, it["id"], ano, mes)
    return total


def _quinzena(venc: str | None) -> int:
    return 1 if venc is None or int(venc[8:10]) <= 15 else 2


def _por_data_e_nome(linha: dict) -> tuple:
    """Vencimento mais cedo primeiro (sem vencimento no fim) e, na mesma data, o nome."""
    return linha["vencimento"] or "9999", chave_alfabetica(linha["nome"])


# ---------------------------------------------------------------- visão do mês
def ver_mes(con: sqlite3.Connection, ano: int, mes: int, hoje: date | None = None) -> dict:
    gerar_mes(con, ano, mes)
    linhas = []
    for r in con.execute(
            "SELECT c.*, COALESCE(i.nome, c.nome_item) nome, COALESCE(i.grupo, c.grupo_item) grupo, "
            "COALESCE(i.forma_pagamento, c.forma_item) forma_pagamento, "
            "COALESCE(i.forma_recebimento, c.forma_item) forma_recebimento, "
            "(SELECT COUNT(*) FROM contas_mes x WHERE x.ano = c.ano AND x.mes = c.mes AND x.item_id = c.item_id) n_parc "
            "FROM contas_mes c LEFT JOIN itens i ON i.id = c.item_id WHERE c.ano = ? AND c.mes = ? "
            "ORDER BY c.parcela, c.id", (ano, mes)):
        d = dict(r)
        d["grupo_nome"] = NOMES_GRUPOS[r["grupo"]]
        d["efetivo"] = valor_efetivo(r["status"], r["valor_previsto_cents"], r["valor_pago_cents"])
        d["quinzena"] = _quinzena(r["vencimento"])
        linhas.append(d)
    contas = sorted((l for l in linhas if l["tipo"] == "conta"), key=_por_data_e_nome)
    receitas = sorted((l for l in linhas if l["tipo"] == "receita"), key=_por_data_e_nome)

    cartoes = []
    for c in con.execute("SELECT * FROM cartoes WHERE ativo = 1 ORDER BY ordem, id").fetchall():
        orcado = orcado_cartao(con, c["id"], ano, mes)
        realizado, previa = fatura_realizada(con, c["id"], ano, mes, hoje)
        st = con.execute("SELECT * FROM cartoes_mes WHERE cartao_id = ? AND ano = ? AND mes = ?",
                         (c["id"], ano, mes)).fetchone()
        status = st["status"] if st else "a_pagar"
        base = realizado if realizado is not None else orcado
        # fatura digitada/importada ainda aberta: o que falta lançar não vira sobra
        conta_orcado = realizado is not None and orcado > realizado and importada_aberta(con, c["id"], ano, mes, hoje)
        if conta_orcado:
            base = orcado
        dif = None if realizado is None else realizado - orcado
        venc = data_no_mes(ano, mes, c["dia_vencimento"])
        cartoes.append({
            "cartao_id": c["id"], "nome": c["nome"], "fonte": c["fonte"], "vencimento": venc,
            "orcado": orcado, "realizado": realizado, "previa": previa, "diferenca": dif,
            "conta_orcado": conta_orcado and status == "a_pagar",
            "diferenca_pct": None if dif is None or not orcado else round(dif * 100 / orcado, 1),
            "status": status, "data_pagamento": st["data_pagamento"] if st else None,
            "valor_pago_cents": st["valor_pago_cents"] if st else None,
            "efetivo": valor_efetivo(status, base, st["valor_pago_cents"] if st else None),
            "quinzena": _quinzena(venc),
        })
    cartoes.sort(key=_por_data_e_nome)

    # Quinzenas: vencimentos até o dia 15 e depois do dia 15 x receitas de cada quinzena.
    quinzenas = []
    for q in (1, 2):
        rec = [r for r in receitas if r["quinzena"] == q]
        pag = [x for x in contas + cartoes if x["quinzena"] == q]
        rec_prev = sum(r["efetivo"] for r in rec)
        rec_receb = sum(r["efetivo"] for r in rec if r["status"] == "pago")
        pag_prev = sum(x["efetivo"] for x in pag)
        pag_pago = sum(x["efetivo"] for x in pag if x["status"] == "pago")
        quinzenas.append({"quinzena": q, "receitas_previstas": rec_prev, "receitas_recebidas": rec_receb,
                          "pagamentos_previstos": pag_prev, "pagamentos_pagos": pag_pago,
                          "saldo_previsto": rec_prev - pag_prev, "saldo_realizado": rec_receb - pag_pago})
    mes_total = {k: sum(q[k] for q in quinzenas) for k in quinzenas[0] if k != "quinzena"}

    por_grupo = {g: sum(c["efetivo"] for c in contas if c["grupo"] == g) for g in GRUPOS_CONTA}
    por_cartao = {c["nome"]: c["efetivo"] for c in cartoes}
    pagaveis = contas + cartoes
    resumo = {
        "por_grupo": por_grupo, "por_cartao": por_cartao,
        "total_a_pagar": sum(x["efetivo"] for x in pagaveis),
        "total_pago": sum(x["efetivo"] for x in pagaveis if x["status"] == "pago"),
        "total_em_aberto": sum(x["efetivo"] for x in pagaveis if x["status"] == "a_pagar"),
        "receitas_previstas": mes_total["receitas_previstas"],
        "receitas_recebidas": mes_total["receitas_recebidas"],
        "sobra_prevista": mes_total["saldo_previsto"],
        "sobra_realizada": mes_total["saldo_realizado"],
        "sem_forma": sum(1 for c in contas if c["forma_pagamento"] is None),
    }
    return {"ano": ano, "mes": mes, "contas": contas, "receitas": receitas, "cartoes": cartoes,
            "quinzenas": quinzenas, "mes_total": mes_total, "resumo": resumo}


# ---------------------------------------------------------------- alterações
def atualizar_linha(con, linha_id: int, status: str, data_pagamento: str | None, valor_pago: int | None,
                    vencimento: str | None = None, mudar_vencimento: bool = False) -> None:
    r = con.execute("SELECT * FROM contas_mes WHERE id = ?", (linha_id,)).fetchone()
    if r is None:
        raise ValueError("Linha não encontrada.")
    if r["item_id"] is None and status != "pago":
        raise ValueError("Esta conta é o histórico de um item excluído: ela continua como paga.")
    if status == "pago":
        data_pagamento = data_pagamento or date.today().isoformat()
        valor_pago = r["valor_previsto_cents"] if valor_pago is None else valor_pago
    else:
        data_pagamento, valor_pago = None, None
    with Transacao(con):
        con.execute("UPDATE contas_mes SET status = ?, data_pagamento = ?, valor_pago_cents = ? WHERE id = ?",
                    (status, data_pagamento, valor_pago, linha_id))
        if mudar_vencimento:
            con.execute("UPDATE contas_mes SET vencimento = ?, vencimento_manual = ? WHERE id = ?",
                        (vencimento, 1 if vencimento else 0, linha_id))


def atualizar_cartao(con, cartao_id: int, ano: int, mes: int, status: str, data_pagamento: str | None,
                     valor_pago: int | None, hoje: date | None = None) -> None:
    if status == "pago":
        data_pagamento = data_pagamento or date.today().isoformat()
        if valor_pago is None:
            # o mesmo valor que a tela mostra como "a pagar"
            realizado, _ = fatura_realizada(con, cartao_id, ano, mes)
            orcado = orcado_cartao(con, cartao_id, ano, mes)
            usa_orcado = realizado is None or (orcado > realizado and importada_aberta(con, cartao_id, ano, mes, hoje))
            valor_pago = orcado if usa_orcado else realizado
    else:
        data_pagamento, valor_pago = None, None
    with Transacao(con):
        con.execute("INSERT INTO cartoes_mes (cartao_id, ano, mes, status, data_pagamento, valor_pago_cents) "
                    "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (cartao_id, ano, mes) DO UPDATE SET "
                    "status = excluded.status, data_pagamento = excluded.data_pagamento, "
                    "valor_pago_cents = excluded.valor_pago_cents",
                    (cartao_id, ano, mes, status, data_pagamento, valor_pago))
