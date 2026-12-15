"""Rotas das categorias próprias (Configurações e cadastro do item)."""
from __future__ import annotations

from app import categorias
from app.api import ErroUsuario, rota
from app.api_orcamento import _int


def _regra(f, *a):
    try:
        return f(*a)
    except ValueError as e:
        raise ErroUsuario(str(e))


def estado(con) -> dict:
    return {"categorias": categorias.listar(con)}


@rota("GET", "/api/categorias")
def ver_categorias(con, params, c):
    return estado(con)


@rota("POST", "/api/categorias/salvar")
def salvar_categoria(con, params, c):
    cid = c.get("id")
    if cid in (None, ""):
        _regra(categorias.criar, con, c.get("nome"))
    else:
        _regra(categorias.renomear, con, _int(cid, "Categoria"), c.get("nome"))
    return estado(con)


@rota("POST", "/api/categorias/excluir")
def excluir_categoria(con, params, c):
    soltos = _regra(categorias.excluir, con, _int(c.get("id"), "Categoria"))
    return {**estado(con), "soltos": soltos}
