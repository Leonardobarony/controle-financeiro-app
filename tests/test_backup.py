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


def test_backup_extra_mantem_7_e_nao_mexe_nos_30_locais(con, tmp_path):
    novo_item(con, "A", "essencial", ["10"])
    extra = tmp_path / "onedrive"
    assert backup.backup_extra(con) is None  # sem pasta configurada
    backup.definir_pasta_extra(con, str(extra))
    d0 = date(2030, 1, 1)
    for i in range(10):
        backup.backup_extra(con, d0 + timedelta(days=i))
    nomes = sorted(p.name for p in extra.glob("*.db"))
    assert len(nomes) == 7 and nomes[-1] == "controle_financeiro_2030-01-10.db"
    assert backup.backup_extra(con, d0 + timedelta(days=9)) is None  # já tem o do dia
    assert not list(extra.glob("*.tmp"))
    backup.definir_pasta_extra(con, "")
    assert backup.pasta_extra(con) is None


def test_backup_extra_pasta_invalida(con, tmp_path):
    import pytest
    with pytest.raises(ValueError):
        backup.definir_pasta_extra(con, "relativa")
    with pytest.raises(ValueError):
        backup.definir_pasta_extra(con, str(backup.pasta_backups()))
    arq = tmp_path / "arq"
    arq.write_text("x")
    with pytest.raises(ValueError):
        backup.definir_pasta_extra(con, str(arq / "sub"))


def test_restaurar_backup_volta_dados_guarda_copia_e_mantem_pasta(con, tmp_path):
    import pytest
    novo_item(con, "Antes", "essencial", ["10"])
    extra = tmp_path / "onedrive"
    backup.definir_pasta_extra(con, str(extra))
    bk = next(extra.glob("*.db"))
    novo_item(con, "Depois", "essencial", ["20"])
    segura = backup.restaurar_backup(con, bk)
    assert [r["nome"] for r in con.execute("SELECT nome FROM itens")] == ["Antes"]
    assert backup.pasta_extra(con) == extra
    import sqlite3
    c = sqlite3.connect(str(segura))
    assert c.execute("SELECT COUNT(*) FROM itens").fetchone()[0] == 2
    c.close()
    lixo = tmp_path / "lixo.db"
    lixo.write_text("não é banco")
    with pytest.raises(ValueError):
        backup.restaurar_backup(con, lixo)
    assert [r["nome"] for r in con.execute("SELECT nome FROM itens")] == ["Antes"]


def test_pasta_extra_sem_gravar_nao_fica_salva_e_caminho_com_cerquilha(con, tmp_path):
    import pytest
    bloqueio = tmp_path / "arq"
    bloqueio.write_text("x")
    with pytest.raises(ValueError):
        backup.definir_pasta_extra(con, str(bloqueio / "sub"))
    assert backup.pasta_extra(con) is None
    extra = tmp_path / "Backup #1"
    backup.definir_pasta_extra(con, str(extra))
    backup.restaurar_backup(con, next(extra.glob("*.db")))
