"""Onde ficam os dados do usuário (fora da pasta do código e do Git)."""
from __future__ import annotations

import os
from pathlib import Path

RAIZ_CODIGO = Path(__file__).resolve().parent.parent
WEB = Path(__file__).resolve().parent / "web"


def pasta_dados() -> Path:
    r"""%LOCALAPPDATA%\ControleFinanceiro, ou a pasta da variável CF_DADOS (testes)."""
    alvo = os.environ.get("CF_DADOS")
    if alvo:
        p = Path(alvo)
    else:
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        p = Path(base) / "ControleFinanceiro"
    p.mkdir(parents=True, exist_ok=True)
    return p


def arquivo_banco() -> Path:
    return pasta_dados() / "controle_financeiro.db"


def pasta_backups() -> Path:
    p = pasta_dados() / "backups"
    p.mkdir(parents=True, exist_ok=True)
    return p
