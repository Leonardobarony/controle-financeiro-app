from decimal import Decimal

import pytest

from app.dinheiro import formatar, para_centavos
from app.importar_planilha import avaliar_formula


@pytest.mark.parametrize("entrada, esperado", [
    (0, 0), (12, 1200), (12.5, 1250), (0.1 + 0.2, 30), (2357.94, 235794),
    ("1.234,56", 123456), ("1234.56", 123456), ("R$ 1.234,56", 123456), ("-77,64", -7764),
    ("(10,00)", -1000), ("10,00-", -1000), ("1,234.56", 123456), ("1.234.567", 123456700),
    (Decimal("10.005"), 1001), (None, 0), ("", 0),
])
def test_para_centavos(entrada, esperado):
    assert para_centavos(entrada) == esperado


def test_para_centavos_invalido():
    with pytest.raises(ValueError):
        para_centavos("abc")


@pytest.mark.parametrize("c, txt", [
    (0, "R$ 0,00"), (5, "R$ 0,05"), (123456, "R$ 1.234,56"), (-34541, "-R$ 345,41"), (100000000, "R$ 1.000.000,00"),
])
def test_formatar(c, txt):
    assert formatar(c) == txt


def test_formula_com_numeros():
    assert avaliar_formula("=10.5+2.25") == Decimal("12.75")
    assert avaliar_formula("=(3-1)*2/4") == Decimal("1")
    assert avaliar_formula("=-5+1") == Decimal("-4")


@pytest.mark.parametrize("f", ["=B9", "=SUM(B1:B3)", "=B4-B5", "=__import__('os')", "=1/0"])
def test_formula_com_referencia_ou_invalida_devolve_none(f):
    assert avaliar_formula(f) is None


def test_para_centavos_sinal_copiado_da_tela():
    assert para_centavos("\u2212R$ 50,00") == -5000


@pytest.mark.parametrize("entrada, esperado", [
    # ponto seguido de três dígitos, sem vírgula, é separador de milhar
    ("3.000", 300000), ("1.234", 123400), ("R$ 12.500", 1250000), ("-3.000", -300000), ("100.000", 10000000),
    # o ponto continua decimal nos outros casos
    ("3.00", 300), ("3.5", 350), ("0.500", 50), ("1234.567", 123457), ("1.2345", 123),
])
def test_para_centavos_ponto_de_milhar(entrada, esperado):
    assert para_centavos(entrada) == esperado
