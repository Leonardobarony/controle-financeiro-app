"""Rotas do Assistente de lançamentos (prompt para o agente de IA)."""
from __future__ import annotations

from app import prompt_assistente
from app.api import ErroUsuario, rota
from app.api_orcamento import _int


@rota("GET", "/api/prompt")
def ver_prompt(con, params, c):
    try:
        return prompt_assistente.gerar(con, _int((params or {}).get("cartao_id"), "Cartão"))
    except ValueError as e:
        raise ErroUsuario(str(e))


@rota("POST", "/api/prompt/copiado")
def prompt_copiado(con, params, c):
    prompt_assistente.marcar_copiado(con)
    return {"ok": True}
