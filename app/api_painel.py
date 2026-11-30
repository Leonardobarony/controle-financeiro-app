"""Rotas de Estilo de vida e Início."""
from __future__ import annotations

from datetime import date

from app import painel
from app.api import ErroUsuario, rota
from app.api_orcamento import _int, _mes
from app.db import Transacao


@rota("GET", "/api/estilo")
def ver_estilo(con, params, c):
    p = params or {}
    hoje = date.today()
    return painel.estilo_de_vida(con, _int(p.get("ano") or hoje.year, "Ano"), _mes(p.get("mes") or hoje.month))


@rota("GET", "/api/ligacoes")
def ver_ligacoes(con, params, c):
    return painel.ligacoes(con)


@rota("POST", "/api/ligacoes/salvar")
def salvar_ligacoes(con, params, c):
    itens_ok = {r[0] for r in con.execute("SELECT id FROM itens WHERE grupo = 'estilo_vida'")}
    with Transacao(con):
        for x in (c or {}).get("ligacoes") or []:
            cat = (x.get("categoria") or "").strip()
            if not cat:
                continue
            item = x.get("item_id") or None
            if item is not None:
                item = int(item)
                if item not in itens_ok:
                    raise ErroUsuario("Escolha um item de Estilo de vida.")
            painel.salvar_ligacao(con, cat, item, bool(x.get("ignorar")))
    return painel.ligacoes(con)


@rota("GET", "/api/inicio")
def ver_inicio(con, params, c):
    return painel.inicio(con)
