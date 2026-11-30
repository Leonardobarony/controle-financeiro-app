"""Rotas de Configurações (credenciais do Organizze) e da atualização das faturas."""
from __future__ import annotations

import threading
from datetime import date

from app import credenciais, faturas
from app.api import ErroUsuario, rota
from app.api_orcamento import _int, _mes
from app.organizze_api import ErroOrganizze, OrganizzeAPI

_trava = threading.Lock()


def _api() -> OrganizzeAPI:
    email, token = credenciais.ler()
    if not email or not token:
        raise ErroUsuario("Configure o e-mail e o token do Organizze em Configurações.")
    return OrganizzeAPI(email, token)


@rota("GET", "/api/organizze/estado")
def estado(con, params, corpo):
    email, token = credenciais.ler()
    ultima = faturas.ultima_atualizacao(con)
    usa = con.execute("SELECT COUNT(*) FROM cartoes WHERE ativo = 1 AND fonte = 'organizze'").fetchone()[0]
    configurado = bool(email and token)
    return {"configurado": configurado, "email": email, "tem_token": bool(token), "ultima": ultima,
            "cartoes_organizze": usa,
            "precisa_atualizar": configurado and usa > 0 and (not ultima or ultima[:10] != date.today().isoformat())}


@rota("POST", "/api/organizze/credenciais")
def salvar_credenciais(con, params, c):
    email = (c.get("email") or "").strip()
    token = (c.get("token") or "").strip()
    if "@" not in email:
        raise ErroUsuario("Informe o e-mail da conta do Organizze.")
    if not token and not credenciais.ler()[1]:
        raise ErroUsuario("Informe o token da API do Organizze.")
    credenciais.salvar(email, token or None)
    return estado(con, None, None)


@rota("POST", "/api/organizze/remover")
def remover_credenciais(con, params, c):
    credenciais.remover()
    return estado(con, None, None)


@rota("POST", "/api/organizze/testar")
def testar(con, params, c):
    try:
        remotos = _api().cartoes() or []
    except ErroOrganizze as e:
        raise ErroUsuario(str(e))
    locais = con.execute("SELECT * FROM cartoes WHERE ativo = 1 AND fonte = 'organizze'").fetchall()
    pares = []
    for l in locais:
        r = faturas._casar_cartao(l, remotos)
        pares.append({"local": l["nome"], "organizze": r["name"] if r else None})
    return {"ok": True, "cartoes_organizze": [r["name"] for r in remotos if not r.get("archived")], "pares": pares}


@rota("POST", "/api/organizze/atualizar")
def atualizar(con, params, c):
    if not _trava.acquire(blocking=False):
        raise ErroUsuario("Já há uma atualização em andamento.")
    try:
        return faturas.sincronizar(con, _api())
    except ErroOrganizze as e:
        raise ErroUsuario(str(e))
    finally:
        _trava.release()


@rota("GET", "/api/fatura")
def ver_fatura(con, params, c):
    p = params or {}
    return faturas.compras_da_fatura(con, _int(p.get("cartao_id"), "Cartão"), _int(p.get("ano"), "Ano"),
                                     _mes(p.get("mes")))
