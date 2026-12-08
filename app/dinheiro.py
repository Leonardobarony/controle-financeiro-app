"""Dinheiro em centavos (inteiros). Conversão só na entrada e na exibição."""
from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation


def para_centavos(valor: object) -> int:
    """Converte número (int/float/Decimal) ou texto pt-BR/en ('1.234,56', '1234.56', 'R$ 10') em centavos."""
    if valor is None or valor == "":
        return 0
    if isinstance(valor, bool):
        raise ValueError("valor inválido")
    if isinstance(valor, int):
        return valor * 100
    if isinstance(valor, float):
        d = Decimal(repr(valor))
    elif isinstance(valor, Decimal):
        d = valor
    else:
        d = _texto_para_decimal(str(valor))
    return int((d * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _texto_para_decimal(texto: str) -> Decimal:
    t = texto.strip().replace("\u2212", "-").replace("R$", "").replace(" ", "").replace(" ", "")
    negativo = False
    if t.startswith("(") and t.endswith(")"):
        negativo, t = True, t[1:-1]
    if t.endswith("-"):
        negativo, t = True, t[:-1]
    if t.startswith("-"):
        negativo, t = not negativo, t[1:]
    if t.startswith("+"):
        t = t[1:]
    if "," in t and "." in t:
        # o separador que aparece por último é o decimal
        if t.rfind(",") > t.rfind("."):
            t = t.replace(".", "").replace(",", ".")
        else:
            t = t.replace(",", "")
    elif "," in t:
        t = t.replace(",", ".")
    elif t.count(".") > 1 or re.fullmatch(r"[1-9]\d{0,2}\.\d{3}", t):
        # sem vírgula, "3.000" é três mil (milhar do pt-BR) e não 3,00
        t = t.replace(".", "")
    try:
        d = Decimal(t)
    except InvalidOperation as e:
        raise ValueError(f"valor inválido: {texto!r}") from e
    return -d if negativo else d


def formatar(centavos: int | None, simbolo: bool = True) -> str:
    """12345678 -> 'R$ 123.456,78'; negativos com '-' antes do símbolo."""
    if centavos is None:
        return ""
    sinal = "-" if centavos < 0 else ""
    c = abs(int(centavos))
    reais, cent = divmod(c, 100)
    inteiro = f"{reais:,}".replace(",", ".")
    texto = f"{inteiro},{cent:02d}"
    return f"{sinal}R$ {texto}" if simbolo else f"{sinal}{texto}"
