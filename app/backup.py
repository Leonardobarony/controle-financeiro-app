"""Backup diário do banco (mantém os 30 últimos) e exportação para Excel."""
from __future__ import annotations

import os
import sqlite3
from datetime import date, datetime
from pathlib import Path

from app.caminhos import arquivo_banco, pasta_backups
from app.db import NOMES_GRUPOS
from app import orcamento as orc

MANTER = 30


def backup_diario(con: sqlite3.Connection, pasta: Path | None = None, hoje: date | None = None) -> Path | None:
    """Cria controle_financeiro_AAAA-MM-DD.db se ainda não existe o de hoje. Apaga os mais antigos que 30."""
    pasta = pasta or pasta_backups()
    pasta.mkdir(parents=True, exist_ok=True)
    hoje = hoje or date.today()
    alvo = pasta / f"controle_financeiro_{hoje.isoformat()}.db"
    criado = None
    if not alvo.exists():
        tmp = alvo.with_suffix(".tmp")
        destino = sqlite3.connect(str(tmp))
        try:
            con.backup(destino)
        finally:
            destino.close()
        os.replace(tmp, alvo)
        criado = alvo
    antigos = sorted(pasta.glob("controle_financeiro_????-??-??.db"))
    for p in antigos[:-MANTER]:
        p.unlink(missing_ok=True)
    return criado


# ---------------------------------------------------------------- Excel
def _pasta_saida() -> Path:
    for nome in ("Downloads", "Documents"):
        p = Path.home() / nome
        if p.is_dir():
            return p
    return Path.home()


def exportar_excel(con: sqlite3.Connection, destino: Path | None = None) -> Path:
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    moeda = '"R$" #,##0.00;[Red]-"R$" #,##0.00'
    negrito = Font(bold=True)
    faixa = PatternFill("solid", fgColor="E6EFE9")
    meses = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]

    anos = [r[0] for r in con.execute("SELECT DISTINCT ano FROM orcamento ORDER BY ano")]
    for ano in anos:
        ws = wb.create_sheet(f"Orçamento_{ano}")
        itens = orc.itens_do_ano(con, ano)
        t = orc.totais(itens)
        ws.append([f"ORÇAMENTO {ano}"] + meses + ["Ano"])
        for c in ws[1]:
            c.font = negrito
        for rot, vals, tot in (("Receita", t["receita"], t["ano"]["receita"]), ("Gastos Total", t["gastos"], t["ano"]["gastos"]),
                               ("Sobra Mensal", t["sobra"], t["ano"]["sobra"])):
            ws.append([rot] + [v / 100 for v in vals] + [tot / 100])
            ws.cell(ws.max_row, 1).font = negrito
        for grupo, nome in NOMES_GRUPOS.items():
            ws.append([])
            ws.append([nome.upper()] + [v / 100 for v in t["grupos"][grupo]] + [t["ano"][grupo] / 100])
            for c in ws[ws.max_row]:
                c.font = negrito
                c.fill = faixa
            for it in (i for i in itens if i["grupo"] == grupo):
                ws.append([it["nome"] + ("" if it["ativo"] else " (desativado)")] + [v / 100 for v in it["efetivos"]] + [it["total"] / 100])
        for row in ws.iter_rows(min_row=2, min_col=2):
            for c in row:
                c.number_format = moeda
        ws.column_dimensions["A"].width = 38
        for j in range(2, 15):
            ws.column_dimensions[get_column_letter(j)].width = 13
        ws.freeze_panes = "B2"

    def tabela(nome, cab, linhas, moedas=()):
        ws = wb.create_sheet(nome)
        ws.append(cab)
        for c in ws[1]:
            c.font = negrito
            c.alignment = Alignment(wrap_text=True)
        for l in linhas:
            ws.append(list(l))
        for j in moedas:
            for (c,) in ws.iter_rows(min_row=2, min_col=j, max_col=j):
                c.number_format = moeda
        for j in range(1, len(cab) + 1):
            ws.column_dimensions[get_column_letter(j)].width = 18
        ws.freeze_panes = "A2"

    status = {"a_pagar": "A pagar", "pago": "Pago", "nao_se_aplica": "Não se aplica"}
    tabela("Contas e receitas", ["Ano", "Mês", "Tipo", "Grupo", "Item", "Parcela", "Vencimento", "Valor previsto",
                                 "Status", "Pago em", "Valor pago"],
           ((r["ano"], r["mes"], "Receita" if r["tipo"] == "receita" else "Conta", NOMES_GRUPOS[r["grupo"]], r["nome"],
             r["parcela"] + 1, r["vencimento"], r["valor_previsto_cents"] / 100, status[r["status"]], r["data_pagamento"],
             None if r["valor_pago_cents"] is None else r["valor_pago_cents"] / 100)
            for r in con.execute("SELECT c.*, i.nome, i.grupo FROM contas_mes c JOIN itens i ON i.id = c.item_id "
                                 "ORDER BY c.ano, c.mes, c.vencimento")), moedas=(8, 11))
    tabela("Faturas", ["Cartão", "Ano", "Mês", "Vencimento", "Fechamento", "Total", "Fonte"],
           ((r["nome"], r["ano"], r["mes"], r["vencimento"], r["fechamento"], r["total_cents"] / 100,
             "Organizze" if r["fonte"] == "organizze" else "Importação")
            for r in con.execute("SELECT f.*, c.nome FROM faturas f JOIN cartoes c ON c.id = f.cartao_id ORDER BY f.ano, f.mes, c.nome")),
           moedas=(6,))
    tabela("Compras", ["Cartão", "Fatura (ano-mês)", "Data", "Descrição", "Parcela", "Categoria", "Valor"],
           ((r["nome"], f"{r['ano']}-{r['mes']:02d}", r["data"], r["descricao"], r["parcela"], r["categoria"], r["valor_cents"] / 100)
            for r in con.execute("SELECT co.*, c.nome, f.ano, f.mes FROM compras co JOIN faturas f ON f.id = co.fatura_id "
                                 "JOIN cartoes c ON c.id = co.cartao_id ORDER BY f.ano, f.mes, co.data")), moedas=(7,))
    if not wb.sheetnames:
        wb.create_sheet("Vazio")

    destino = destino or _pasta_saida() / f"Controle Financeiro {datetime.now():%Y-%m-%d %H%M}.xlsx"
    wb.save(destino)
    return destino


def caminho_banco() -> Path:
    return arquivo_banco()
