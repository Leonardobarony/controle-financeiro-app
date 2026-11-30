from datetime import date, timedelta

import openpyxl

from app import backup, mes as m
from tests.test_orcamento import novo_item


def test_backup_diario_mantem_30(con, tmp_path):
    novo_item(con, "A", "essencial", ["10"])
    pasta = tmp_path / "bk"
    d0 = date(2030, 1, 1)
    for i in range(35):
        backup.backup_diario(con, pasta, d0 + timedelta(days=i))
    arquivos = sorted(p.name for p in pasta.glob("*.db"))
    assert len(arquivos) == 30
    assert arquivos[0] == "controle_financeiro_2030-01-06.db"
    assert backup.backup_diario(con, pasta, d0 + timedelta(days=34)) is None  # já existe o de hoje
    import sqlite3
    c = sqlite3.connect(str(pasta / arquivos[-1]))
    assert c.execute("SELECT nome FROM itens").fetchone()[0] == "A"
    c.close()


def test_exportar_excel(con, tmp_path):
    novo_item(con, "Renda", "receitas", ["1000"] * 12, dia_vencimento=5)
    novo_item(con, "Aluguel", "essencial", ["400,50"] * 12, dia_vencimento=10, forma_pagamento="boleto")
    m.ver_mes(con, 2030, 1)
    arq = backup.exportar_excel(con, tmp_path / "x.xlsx")
    wb = openpyxl.load_workbook(arq)
    assert wb.sheetnames == ["Orçamento_2030", "Contas e receitas", "Faturas", "Compras"]
    ws = wb["Orçamento_2030"]
    assert ws["A4"].value == "Sobra Mensal" and ws["B4"].value == 599.5
    assert wb["Contas e receitas"].max_row == 3
