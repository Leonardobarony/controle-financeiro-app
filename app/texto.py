"""Utilidades de texto: normalização para comparar nomes."""
from __future__ import annotations

import re
import unicodedata


def normalizar(texto: object) -> str:
    """'  Conta  ÁGUA ' -> 'conta agua' (sem acento, minúsculas, espaços simples)."""
    if texto is None:
        return ""
    t = unicodedata.normalize("NFKD", str(texto))
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"\s+", " ", t).strip().casefold()
    return t


def palavras(texto: object) -> set[str]:
    return {p for p in re.split(r"[^a-z0-9]+", normalizar(texto)) if p}
