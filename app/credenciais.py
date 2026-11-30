"""E-mail e token do Organizze no Gerenciador de Credenciais do Windows (via keyring).

Nunca no banco, no código ou no Git.
"""
from __future__ import annotations

import keyring
from keyring.errors import KeyringError, PasswordDeleteError

SERVICO = "ControleFinanceiro.Organizze"


def ler() -> tuple[str, str]:
    """(email, token); vazios se não configurado."""
    try:
        return keyring.get_password(SERVICO, "email") or "", keyring.get_password(SERVICO, "token") or ""
    except KeyringError:
        return "", ""


def salvar(email: str, token: str | None) -> None:
    keyring.set_password(SERVICO, "email", email)
    if token:
        keyring.set_password(SERVICO, "token", token)


def remover() -> None:
    for chave in ("email", "token"):
        try:
            keyring.delete_password(SERVICO, chave)
        except PasswordDeleteError:
            pass
