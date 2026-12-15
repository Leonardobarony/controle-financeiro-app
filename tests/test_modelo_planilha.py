"""Modelo padrão de planilha: exportar (vazio e preenchido) e importar de volta sem perder nem duplicar."""
import openpyxl
import pytest

from app import modelo_planilha as mp
from app.db import conectar
from app.importar_planilha import importar
from tests.test_orcamento import novo_item


def _estado(con):
    itens = {}
    for r in con.execute("SELECT * FROM itens ORDER BY grupo, nome"):
        ps = [tuple(x) for x in con.execute("SELECT dia, valor_cents, percentual_bp FROM item_parcelas WHERE item_id = ? ORDER BY ordem", (r["id"],))]
        vals = [x[0] for x in con.execute("SELECT valor_cents FROM orcamento WHERE item_id = ? AND ano = 2030 ORDER BY mes", (r["id"],))]
        cartao = con.execute("SELECT nome FROM cartoes WHERE id = ?", (r["cartao_id"],)).fetchone() if r["cartao_id"] else None
        itens[(r["grupo"], r["nome"])] = (r["dia_vencimento"], r["forma_pagamento"], cartao[0] if cartao else None,
                                          r["forma_recebimento"], r["aparece_semanal"], r["inicio"], r["fim"], ps, vals)
    cartoes = [tuple(r) for r in con.execute("SELECT nome, dia_fechamento, dia_vencimento, fonte, limite_cents FROM cartoes ORDER BY nome")]
    return itens, cartoes


@pytest.fixture
def origem(con):
    c = con.execute("INSERT INTO cartoes (nome, dia_fechamento, dia_vencimento, fonte, limite_cents, limite_manual) "
                    "VALUES ('Cartao Teste', 3, 10, 'importacao', 500000, 1)").lastrowid
    novo_item(con, "Renda", "receitas", ["1000"] * 12, forma_recebimento="pix",
              parcelas=[{"dia": 5, "tipo": "percentual", "valor": "50"}, {"dia": 20, "tipo": "restante"}])
    novo_item(con, "Aluguel", "essencial", ["300,50"] * 12, dia_vencimento=10, forma_pagamento="boleto")
    novo_item(con, "Pensao", "essencial", ["135"] * 12, forma_pagamento="pix",
              parcelas=[{"dia": 5, "tipo": "valor", "valor": "65"}, {"dia": 20, "tipo": "restante"}])
    novo_item(con, "Mercado", "estilo_vida", ["200"] * 12, forma_pagamento="cartao", cartao_id=c)
    novo_item(con, "Curso", "essencial", ["90"] * 12, dia_vencimento=15, forma_pagamento="debito",
              inicio="2030-03", fim="2030-08", aparece_semanal=False)
    novo_item(con, "Reserva", "investimentos", ["100"] * 12, dia_vencimento=21, forma_pagamento="pix")
    return con


def test_exportar_e_importar_de_volta(origem, tmp_path):
    arq = mp.exportar(origem, 2030, False, tmp_path / "modelo.xlsx")
    wb = openpyxl.load_workbook(arq)
    assert wb.sheetnames == ["Leia-me", "Cartões", "Orçamento_2030"]
    novo = conectar(tmp_path / "novo.db")
    rel = importar(novo, arq)
    assert not [a for a in rel["avisos"]], rel["avisos"]
    assert _estado(novo) == _estado(origem)
    # importar de novo no mesmo banco não duplica nem muda
    antes = _estado(novo)
    importar(novo, arq)
    assert _estado(novo) == antes
    novo.close()


def test_modelo_vazio_preenchido_a_mao(con, tmp_path):
    arq = mp.exportar(con, 2031, True, tmp_path / "vazio.xlsx")
    wb = openpyxl.load_workbook(arq)
    wc, wo = wb["Cartões"], wb["Orçamento_2031"]
    wc.append(["Cartao Novo", 6, 12, "Organizze", "2.500,00"])
    linha = {r[0].value: r[0].row for r in wo.iter_rows(min_col=1, max_col=1) if r[0].value}
    def escrever(sec, valores):
        r = linha[sec] + 1
        for j, v in enumerate(valores, start=1):
            wo.cell(r, j, v)
    escrever("RECEITAS", ["Salario", *([5000] * 12), None, "5: 50%; 20: restante", None, None, "Transferência"])
    escrever("ESSENCIAL", ["Escola", *([800] * 12), 7, None, "Boleto", None, None, "Não", "02/2031", "11/2031"])
    escrever("ESTILO DE VIDA", ["Lazer", *(["=100+50"] + [150] * 11), None, None, "Cartão", "Cartao Novo"])
    wb.save(arq)
    rel = importar(con, arq)
    assert rel["ano"] == 2031 and rel["cartoes_criados"] == ["Cartao Novo"]
    it = {r["nome"]: r for r in con.execute("SELECT * FROM itens")}
    assert it["Escola"]["dia_vencimento"] == 7 and it["Escola"]["forma_pagamento"] == "boleto"
    assert (it["Escola"]["aparece_semanal"], it["Escola"]["inicio"], it["Escola"]["fim"]) == (0, "2031-02", "2031-11")
    assert it["Salario"]["forma_recebimento"] == "transferencia"
    assert [tuple(x) for x in con.execute("SELECT dia, valor_cents, percentual_bp FROM item_parcelas WHERE item_id = ?", (it["Salario"]["id"],))] == [(5, None, 5000), (20, None, None)]
    lazer = it["Lazer"]
    assert lazer["forma_pagamento"] == "cartao"
    assert con.execute("SELECT valor_cents FROM orcamento WHERE item_id = ? AND mes = 1", (lazer["id"],)).fetchone()[0] == 15000
    c = con.execute("SELECT * FROM cartoes WHERE nome = 'Cartao Novo'").fetchone()
    assert (c["dia_fechamento"], c["dia_vencimento"], c["limite_cents"]) == (6, 12, 250000)


def test_campos_invalidos_viram_aviso(con, tmp_path):
    arq = mp.exportar(con, 2031, True, tmp_path / "v.xlsx")
    wb = openpyxl.load_workbook(arq)
    wo = wb["Orçamento_2031"]
    r = next(c.row for (c,) in wo.iter_rows(min_col=1, max_col=1) if c.value == "ESSENCIAL") + 1
    for j, v in enumerate(["Conta", 10, *([None] * 11), 45, "x", "Cheque", None, None, "Talvez", "13/2031"], start=1):
        wo.cell(r, j, v)
    wb.save(arq)
    rel = importar(con, arq)
    assert len(rel["avisos"]) == 5
    assert con.execute("SELECT forma_pagamento FROM itens WHERE nome = 'Conta'").fetchone()[0] is None


@pytest.mark.parametrize("txt, esperado", [
    ("5: 650; 20: restante", [(5, 65000, None), (20, None, None)]),
    ("5: 50%; 20: restante", [(5, None, 5000), (20, None, None)]),
    ("dia 10 - 1.234,56", [(10, 123456, None)]),
])
def test_ler_parcelas(txt, esperado):
    assert mp.ler_parcelas(txt) == esperado


def test_modelo_traz_o_ano_no_cabecalho_dos_meses_e_no_leia_me(con, tmp_path):
    arq = mp.exportar(con, 2031, True, tmp_path / "vazio.xlsx")
    wb = openpyxl.load_workbook(arq)
    wo = wb["Orçamento_2031"]
    assert wo["A1"].value.endswith("2031")
    assert [wo.cell(3, j).value.year for j in range(2, 14)] == [2031] * 12
    assert wo.cell(3, 2).number_format == "mmm/yyyy"
    texto = " ".join(str(c.value) for row in wb["Leia-me"].iter_rows() for c in row if c.value)
    assert "O ano do orçamento é o das datas do cabeçalho" in texto
