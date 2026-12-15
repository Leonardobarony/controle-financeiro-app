"""Onde ficam os dados do usuário (fora da pasta do código e do Git)."""
from __future__ import annotations

import os
from pathlib import Path

RAIZ_CODIGO = Path(__file__).resolve().parent.parent
WEB = Path(__file__).resolve().parent / "web"


_conta: str | None = None


def pasta_raiz() -> Path:
    r"""%LOCALAPPDATA%\ControleFinanceiro, ou a pasta da variável CF_DADOS (testes). Guarda o
    usuarios.json, o app.log e as pastas de cada conta."""
    alvo = os.environ.get("CF_DADOS")
    if alvo:
        p = Path(alvo)
    else:
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        p = Path(base) / "ControleFinanceiro"
    p.mkdir(parents=True, exist_ok=True)
    return p


def arquivo_usuarios() -> Path:
    return pasta_raiz() / "usuarios.json"


def definir_conta(conta_id: str | None) -> None:
    """Conta que entrou no app (None ao sair). Daqui em diante o banco e os backups são os dela."""
    global _conta
    _conta = conta_id


def conta_ativa() -> str | None:
    return _conta


def pasta_dados() -> Path:
    """Pasta dos dados de quem está usando o app: usuarios\\<id> dentro da raiz.

    Enquanto não existe nenhuma conta (usuarios.json), vale a raiz, como antes das contas. Depois que
    existem contas, sem ninguém logado não há pasta de dados: nunca cai no banco de outra pessoa."""
    raiz = pasta_raiz()
    if _conta:
        p = raiz / "usuarios" / _conta
        p.mkdir(parents=True, exist_ok=True)
        return p
    if (raiz / "usuarios.json").exists():
        raise RuntimeError("Nenhuma conta entrou no app.")
    return raiz


def arquivo_banco() -> Path:
    return pasta_dados() / "controle_financeiro.db"


def pasta_backups() -> Path:
    p = pasta_dados() / "backups"
    p.mkdir(parents=True, exist_ok=True)
    return p
