"""Rotas de entrada e de contas: quem está usando o app, entrar, sair, cadastrar e trocar a senha."""
from __future__ import annotations

from app import caminhos, usuarios
from app.api import ErroUsuario, rota


def _quem() -> dict | None:
    cid = caminhos.conta_ativa()
    return usuarios.obter(cid) if cid else None


def _dono() -> dict:
    u = _quem()
    if not u:
        raise ErroUsuario("Entre com a sua conta.")
    if not u["dono"]:
        raise ErroUsuario("Só o dono do app pode fazer isso.")
    return u


def _entrar_como(u: dict) -> dict:
    caminhos.definir_conta(u["id"])
    # cria e migra o banco da conta agora, uma vez: a tela faz várias chamadas ao mesmo tempo
    # e, num banco novo, elas disputariam a criação das tabelas
    from app.db import conectar
    conectar().close()
    usuarios.ENTROU.set()
    return u


@rota("GET", "/api/sessao", publica=True)
def sessao(con, params, corpo):
    u = _quem()
    # a tela de entrada mostra quem pode entrar (nome e e-mail, nunca a senha): uso doméstico, no mesmo PC
    return {"usuario": u, "contas": [] if u else [{k: c[k] for k in ("id", "nome", "email", "dono")} for c in usuarios.listar()],
            "primeira_abertura": not usuarios.existe_alguma(),
            "banco_antigo": usuarios.tem_banco_antigo(), "senha_min": usuarios.SENHA_MIN}


@rota("POST", "/api/dono", publica=True)
def cadastrar_dono(con, params, c):
    try:
        u = usuarios.cadastrar_dono(c.get("nome"), c.get("email"), c.get("senha"))
    except ValueError as e:
        raise ErroUsuario(str(e))
    codigo = u.pop("codigo_recuperacao")
    return {**_entrar_como(u), "codigo_recuperacao": codigo}


@rota("POST", "/api/recuperar", publica=True)
def recuperar(con, params, c):
    try:
        codigo = usuarios.recuperar_dono(c.get("email"), c.get("codigo"), c.get("nova"))
    except ValueError as e:
        raise ErroUsuario(str(e))
    return {"ok": True, "codigo_recuperacao": codigo}


@rota("POST", "/api/entrar", publica=True)
def entrar(con, params, c):
    try:
        u = usuarios.verificar(c.get("email"), c.get("senha"))
    except ValueError as e:
        raise ErroUsuario(str(e))
    return _entrar_como(u)


@rota("POST", "/api/sair")
def sair(con, params, corpo):
    caminhos.definir_conta(None)
    return {"ok": True}


@rota("GET", "/api/usuarios")
def listar(con, params, corpo):
    _dono()
    return usuarios.listar()


@rota("POST", "/api/usuarios/cadastrar")
def cadastrar(con, params, c):
    _dono()
    try:
        return usuarios.cadastrar(c.get("nome"), c.get("email"), c.get("senha"))
    except ValueError as e:
        raise ErroUsuario(str(e))


@rota("POST", "/api/usuarios/senha")
def trocar_senha(con, params, c):
    u = _quem()
    if not u:
        raise ErroUsuario("Entre com a sua conta.")
    try:
        usuarios.trocar_senha(u["id"], c.get("atual"), c.get("nova"))
    except ValueError as e:
        raise ErroUsuario(str(e))
    return {"ok": True}


@rota("POST", "/api/usuarios/excluir")
def excluir(con, params, c):
    u = _quem()
    if not u:
        raise ErroUsuario("Entre com a sua conta.")
    alvo = c.get("id") or u["id"]
    try:
        usuarios.excluir(alvo, u["id"], c.get("senha"), c.get("email"))
    except ValueError as e:
        raise ErroUsuario(str(e))
    saiu = alvo == u["id"]
    if saiu:
        caminhos.definir_conta(None)
    return {"ok": True, "saiu": saiu}


@rota("POST", "/api/usuarios/codigo")
def gerar_codigo(con, params, c):
    u = _quem()
    if not u:
        raise ErroUsuario("Entre com a sua conta.")
    try:
        return {"codigo_recuperacao": usuarios.gerar_codigo(u["id"], c.get("senha"))}
    except ValueError as e:
        raise ErroUsuario(str(e))


@rota("POST", "/api/usuarios/redefinir")
def redefinir(con, params, c):
    u = _quem()
    if not u:
        raise ErroUsuario("Entre com a sua conta.")
    try:
        usuarios.redefinir(c.get("id"), u["id"], c.get("senha"), c.get("nova"))
    except ValueError as e:
        raise ErroUsuario(str(e))
    return {"ok": True}


@rota("POST", "/api/usuarios/nova_senha")
def nova_senha(con, params, c):
    u = _quem()
    if not u:
        raise ErroUsuario("Entre com a sua conta.")
    try:
        usuarios.definir_nova_senha(u["id"], c.get("nova"))
    except ValueError as e:
        raise ErroUsuario(str(e))
    return {"ok": True}
