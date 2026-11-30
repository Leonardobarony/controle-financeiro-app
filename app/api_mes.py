"""Rotas do Controle Semanal (mês) e das exceções de data por mês."""
from __future__ import annotations

from datetime import date

from app import mes as m
from app.api import ErroUsuario, _dia, rota
from app.api_orcamento import _centavos, _int, _mes
from app.db import Transacao

STATUS = ("a_pagar", "pago", "nao_se_aplica")


def _data(v, campo: str) -> str | None:
    if not v:
        return None
    try:
        return date.fromisoformat(str(v)).isoformat()
    except ValueError:
        raise ErroUsuario(f"{campo}: data inválida.")


def _status(v) -> str:
    if v not in STATUS:
        raise ErroUsuario("Status inválido.")
    return v


@rota("GET", "/api/mes")
def ver_mes(con, params, corpo):
    hoje = date.today()
    ano = _int((params or {}).get("ano") or hoje.year, "Ano")
    mes = _mes((params or {}).get("mes") or hoje.month)
    return m.ver_mes(con, ano, mes)


@rota("POST", "/api/mes/conta")
def salvar_conta(con, params, c):
    valor_pago = c.get("valor_pago")
    try:
        m.atualizar_linha(con, _int(c.get("id"), "Linha"), _status(c.get("status")),
                          _data(c.get("data_pagamento"), "Data do pagamento"),
                          None if valor_pago in (None, "") else _centavos(valor_pago, "Valor pago"),
                          vencimento=_data(c.get("vencimento"), "Vencimento"),
                          mudar_vencimento="vencimento" in c)
    except ValueError as e:
        raise ErroUsuario(str(e))
    r = con.execute("SELECT ano, mes FROM contas_mes WHERE id = ?", (int(c["id"]),)).fetchone()
    return m.ver_mes(con, r["ano"], r["mes"])


@rota("POST", "/api/mes/cartao")
def salvar_cartao_mes(con, params, c):
    ano, mes = _int(c.get("ano"), "Ano"), _mes(c.get("mes"))
    valor_pago = c.get("valor_pago")
    m.atualizar_cartao(con, _int(c.get("cartao_id"), "Cartão"), ano, mes, _status(c.get("status")),
                       _data(c.get("data_pagamento"), "Data do pagamento"),
                       None if valor_pago in (None, "") else _centavos(valor_pago, "Valor pago"))
    return m.ver_mes(con, ano, mes)


@rota("POST", "/api/itens/excecao")
def salvar_excecao(con, params, c):
    """{item_id, ano, mes, dia}: no mês, o item cai inteiro nesse dia. dia vazio remove a exceção."""
    item_id, ano, mes = _int(c.get("item_id"), "Item"), _int(c.get("ano"), "Ano"), _mes(c.get("mes"))
    dia = _dia(c.get("dia"), "Dia")
    with Transacao(con):
        if dia is None:
            con.execute("DELETE FROM excecoes_mes WHERE item_id = ? AND ano = ? AND mes = ?", (item_id, ano, mes))
        else:
            con.execute("INSERT INTO excecoes_mes (item_id, ano, mes, dia) VALUES (?, ?, ?, ?) "
                        "ON CONFLICT (item_id, ano, mes) DO UPDATE SET dia = excluded.dia", (item_id, ano, mes, dia))
    return {"ok": True}
