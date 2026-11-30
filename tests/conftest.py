"""Fixtures dos testes. Tudo aqui é fictício: nenhum nome ou valor real."""
from __future__ import annotations

from datetime import datetime

import openpyxl
import pytest

from app.db import conectar


@pytest.fixture
def con(tmp_path, monkeypatch):
    monkeypatch.setenv("CF_DADOS", str(tmp_path))
    c = conectar(tmp_path / "teste.db")
    yield c
    c.close()


def criar_planilha(caminho, *, valor_item_a=100.0, com_semanal=True):
    """Planilha no mesmo formato da original, com dados inventados."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Orçamento_2030"
    ws["A1"] = "PLANILHA DE ORÇAMENTOS - 2030"
    ws["A3"] = "RECEITAS"
    for m in range(1, 13):
        ws.cell(row=3, column=m + 1, value=datetime(2030, m, 1))
    ws["A4"], ws["B4"] = "Ganhos Total", "=B9"
    ws["A5"], ws["B5"] = "Gastos Total", "=SUM(B15+B30+B40)"
    ws["A6"], ws["B6"] = "Sobra Mensal", "=B4-B5"

    ws["A8"] = "RECEITAS"
    ws["A9"], ws["B9"] = "Receitas", "=SUM(B10:B11)"
    linhas = {
        10: ("Renda Alfa", [1000] * 12),
        11: ("Receber Fulano", [50.5] * 12),
    }
    ws["A14"] = "ESSENCIAL"
    ws["A15"], ws["B15"] = "Essencial", "=SUM(B17:B21)"
    ws["A16"], ws["B16"] = "Essencial/Receita", "=IFERROR(B15/B4,\"\")"
    linhas.update({
        17: ("Conta Agua", [valor_item_a] * 12),
        18: ("Pensao Teste", [300] + [700] * 11),
        19: ("TAXA ANUAL", [40, 40, 40]),          # item em maiúsculas com valores
        20: ("Cartao Banco X", ["=10.5+2.25"] + [12.75] * 11),
        21: ("Sem Valores", []),
    })
    ws["A29"] = "ESTILO DE VIDA"
    ws["A30"], ws["B30"] = "Estilo de vida", "=SUM(B32:B33)"
    linhas.update({32: ("Mercado", [200] * 12), 33: ("Lazer", [None, 80, 80])})
    ws["A39"] = "INVESTIMENTOS"
    ws["A40"], ws["B40"] = "Investimentos", "=SUM(B42:B42)"
    linhas.update({42: ("Reserva", [100] * 12)})
    ws["A45"], ws["B45"] = "SOBRA MENSAL", "=B4-B15-B30-B40"
    ws["N17"] = "=12*100"  # fora das colunas de meses
    for r, (nome, vals) in linhas.items():
        ws.cell(row=r, column=1, value=nome)
        for i, v in enumerate(vals):
            if v is not None:
                ws.cell(row=r, column=i + 2, value=v)

    if com_semanal:
        s = wb.create_sheet("Controle Semanal - model")
        s["A1"] = "CONTROLE SEMANAL"
        s["A2"] = "PAGAMENTO DE CONTAS  - MAR30"
        for col, t in zip("ABCDE", ("Status", "Descrição", "Valor", "Vencimento", "Status")):
            s[f"{col}3"] = t
        dados = [
            ("Essencial", "Conta Agua", valor_item_a, 10),
            ("Essencial", "Pensao Teste_5", 300, 5),
            ("Essencial", "Pensao Teste_20", 400, 20),
            ("Essencial", "Cartao Banco X", 12.75, 8),
            ("Investimentos", "Reserva", 100, 25),
            ("Cartão", "Cartão Banco Y", 99, 12),
            ("Receber ", "Fulano", -50.5, 11),
            ("Essencial", "Item Inexistente", 1, 3),
        ]
        for i, (g, d, v, dia) in enumerate(dados, start=4):
            s.cell(row=i, column=1, value=g)
            s.cell(row=i, column=2, value=d)
            s.cell(row=i, column=3, value=v)
            s.cell(row=i, column=4, value=dia)
            s.cell(row=i, column=5, value="A Pagar")
        s.cell(row=4 + len(dados), column=1, value="Total")
    wb.save(caminho)
    return caminho


@pytest.fixture
def planilha(tmp_path):
    return criar_planilha(tmp_path / "planilha_teste.xlsx")
