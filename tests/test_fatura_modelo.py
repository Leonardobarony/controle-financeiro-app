"""Modelo de Excel da fatura: um arquivo por cartão, vários meses numa carga só."""
import base64
import io
from datetime import datetime

import openpyxl
import pytest

from app import api_importar_fatura as aif
from app import fatura_modelo as fm
from app.api import ErroUsuario
from tests.test_fatura_manual import cartao, compra, lancar, totais, ver  # noqa: F401  (fixture)
from tests.test_importar_fatura import arquivo


def preencher(con, cartao, tmp_path, *linhas):
    """Baixa o modelo do cartão, escreve as linhas e devolve o corpo do envio."""
    nome = con.execute("SELECT nome FROM cartoes WHERE id = ?", (cartao,)).fetchone()[0]
    caminho = fm.gerar_modelo(nome, tmp_path / "modelo.xlsx")
    wb = openpyxl.load_workbook(caminho)
    ws = wb["Compras"]
    for i, linha in enumerate(linhas, 2):
        for j, v in enumerate(linha, 1):
            ws.cell(i, j).value = v
    buf = io.BytesIO()
    wb.save(buf)
    return {"cartao_id": cartao, "arquivo": arquivo("modelo.xlsx", buf.getvalue())}


#          fatura     data     descrição   parcela  categoria  valor
MERCADO = ("03/2030", "20/02", "Mercado", None, "Mercado", 150)
LOJA = ("03/2030", "22/02", "Loja", "1/3", None, "40,00")
FARMACIA = ("04/2030", "15/03", "Farmacia", None, "Saude", 60.5)


def test_modelo_vazio_e_reconhecido_e_nao_traz_exemplos(con, cartao, tmp_path):
    corpo = preencher(con, cartao, tmp_path)
    r = aif.ler(con, {}, corpo)
    assert r["modelo"] is True and r["outro_cartao"] is None
    assert aif.previa(con, {}, corpo)["linhas"] == []


def test_carga_de_varios_meses_com_parcelas(con, cartao, tmp_path):
    corpo = preencher(con, cartao, tmp_path, MERCADO, LOJA, FARMACIA)
    p = aif.previa(con, {}, corpo)
    assert (p["novas"], p["parcelas_futuras"], p["duplicadas"], p["ignoradas"]) == (3, 2, 0, 0)
    assert p["total_novas"] == 15000 + 4000 + 6050
    assert [(f["ano"], f["mes"], f["antes"], f["depois"]) for f in p["faturas"]] == \
        [(2030, 3, 0, 19000), (2030, 4, 0, 10050), (2030, 5, 0, 4000)]
    assert totais(con, cartao) == {}                       # a prévia não grava
    aif.confirmar(con, {}, corpo)
    assert totais(con, cartao) == {(2030, 3): 19000, (2030, 4): 10050, (2030, 5): 4000}
    assert [c["data"] for c in ver(con, cartao, 2030, 3)["compras"]] == ["2030-02-20", "2030-02-22"]


def test_importar_de_novo_nao_duplica(con, cartao, tmp_path):
    corpo = preencher(con, cartao, tmp_path, MERCADO, LOJA, FARMACIA)
    aif.confirmar(con, {}, corpo)
    r = aif.confirmar(con, {}, corpo)
    assert (r["novas"], r["duplicadas"], r["parcelas_futuras"]) == (0, 3, 0)
    assert sum(totais(con, cartao).values()) == 19000 + 10050 + 4000


def test_duas_compras_iguais_no_arquivo_entram_as_duas(con, cartao, tmp_path):
    corpo = preencher(con, cartao, tmp_path, LOJA, LOJA)
    aif.confirmar(con, {}, corpo)
    assert totais(con, cartao) == {(2030, 3): 8000, (2030, 4): 8000, (2030, 5): 8000}


@pytest.mark.parametrize("ordem", [1, -1])
def test_parcela_seguinte_escrita_no_arquivo_nao_conta_duas_vezes(con, cartao, tmp_path, ordem):
    segunda = ("04/2030", "22/02", "Loja", "2/3", None, 40)
    aif.confirmar(con, {}, preencher(con, cartao, tmp_path, *[LOJA, segunda][::ordem]))
    assert totais(con, cartao) == {(2030, 3): 4000, (2030, 4): 4000, (2030, 5): 4000}


def test_o_que_ja_foi_digitado_nao_se_repete(con, cartao, tmp_path):
    lancar(con, cartao, compra("Loja", parcela="2/3"), ano=2030, mes=4)   # cria abril e maio
    segunda = ("04/2030", "22/02", "Loja", "2/3", None, 40)
    aif.confirmar(con, {}, preencher(con, cartao, tmp_path, LOJA, segunda))
    assert totais(con, cartao) == {(2030, 3): 4000, (2030, 4): 4000, (2030, 5): 4000}


def test_linhas_com_erro_ficam_de_fora_com_o_numero_da_linha(con, cartao, tmp_path):
    corpo = preencher(con, cartao, tmp_path,
                      MERCADO,
                      (None, "20/02", "Sem fatura", None, None, 1),
                      ("13/2030", "20/02", "Mes ruim", None, None, 1),
                      (None, None, None, None, None, None),
                      ("03/2030", "31/02", "Data ruim", None, None, 1),
                      ("03/2030", "20/02", "Parcela ruim", "5/3", None, 1),
                      ("03/2030", "20/02", "Sem valor", None, None, None))
    p = aif.previa(con, {}, corpo)
    ruins = {l["idx"]: l["erro"] for l in p["linhas"] if l["status"] == "ignorada"}
    assert sorted(ruins) == [3, 4, 6, 7, 8]
    assert "fatura" in ruins[3].lower() and "data" in ruins[6] and "parcela" in ruins[7] and "valor" in ruins[8]
    assert p["novas"] == 1


def test_celulas_que_o_excel_converteu_em_data(con, cartao, tmp_path):
    corpo = preencher(con, cartao, tmp_path, (datetime(2030, 3, 1), datetime(2030, 2, 5), "Cinema", None, None, 30))
    aif.confirmar(con, {}, corpo)
    assert ver(con, cartao, 2030, 3)["compras"][0]["data"] == "2030-02-05"


def test_deixar_linha_de_fora(con, cartao, tmp_path):
    corpo = preencher(con, cartao, tmp_path, MERCADO, LOJA)
    aif.confirmar(con, {}, {**corpo, "excluir": [3]})
    assert totais(con, cartao) == {(2030, 3): 15000}


def test_avisa_quando_o_modelo_e_de_outro_cartao(con, cartao, tmp_path):
    corpo = preencher(con, cartao, tmp_path, MERCADO)
    con.execute("UPDATE cartoes SET nome = 'Outro Nome' WHERE id = ?", (cartao,))
    assert aif.ler(con, {}, corpo)["outro_cartao"] == "Cartao Digitado"


def test_cartao_do_organizze_e_recusado(con, cartao, tmp_path):
    corpo = preencher(con, cartao, tmp_path, MERCADO)
    con.execute("UPDATE cartoes SET fonte = 'organizze'")
    for rota in (aif.ler, aif.previa, aif.confirmar):
        with pytest.raises(ErroUsuario):
            rota(con, {}, corpo)


def test_planilha_comum_continua_no_fluxo_de_colunas(con, cartao):
    wb = openpyxl.Workbook()
    wb.active.append(["Data", "Descrição", "Valor"])
    wb.active.append(["05/02/2030", "X", 1])
    buf = io.BytesIO()
    wb.save(buf)
    r = aif.ler(con, {}, {"cartao_id": cartao, "arquivo": arquivo("banco.xlsx", buf.getvalue())})
    assert "modelo" not in r and r["cabecalho"] == ["Data", "Descrição", "Valor"]


def test_baixar_salva_um_arquivo_por_cartao(con, cartao, tmp_path, monkeypatch):
    monkeypatch.setattr("app.backup._pasta_saida", lambda: tmp_path)
    con.execute("UPDATE cartoes SET nome = 'Cartao/Teste: 1'")
    r = aif.baixar_modelo(con, {}, {"cartao_id": cartao})
    assert r["arquivo"].endswith(".xlsx") and "Cartao-Teste- 1" in r["arquivo"]
    assert openpyxl.load_workbook(r["arquivo"]).sheetnames == ["Compras", "Como preencher"]


def test_segunda_compra_igual_acrescentada_leva_todas_as_parcelas(con, cartao, tmp_path):
    aif.confirmar(con, {}, preencher(con, cartao, tmp_path, LOJA))
    r = aif.confirmar(con, {}, preencher(con, cartao, tmp_path, LOJA, LOJA))
    assert (r["novas"], r["duplicadas"], r["parcelas_futuras"]) == (1, 1, 2)
    assert totais(con, cartao) == {(2030, 3): 8000, (2030, 4): 8000, (2030, 5): 8000}


def test_parcela_que_ja_estava_na_fatura_completa_as_seguintes(con, cartao, tmp_path):
    # a 1/3 veio do arquivo do banco, que não cria as próximas
    csv = "Data;Descrição;Valor;Parcela\n22/02/2030;Loja;40,00;1/3\n".encode()
    mapa = {"col_data": "Data", "col_descricao": "Descrição", "col_valor": "Valor", "col_parcela": "Parcela"}
    aif.confirmar(con, {}, {"cartao_id": cartao, "arquivo": arquivo("f.csv", csv), "ano": 2030, "mes": 3, "mapa": mapa})
    r = aif.confirmar(con, {}, preencher(con, cartao, tmp_path, LOJA))
    assert (r["novas"], r["duplicadas"], r["parcelas_futuras"]) == (0, 1, 2)
    assert totais(con, cartao) == {(2030, 3): 4000, (2030, 4): 4000, (2030, 5): 4000}


def test_linha_coberta_pela_parcela_anterior_nao_aparece_como_ja_lancada(con, cartao, tmp_path):
    segunda = ("04/2030", "22/02", "Loja", "2/3", None, 40)
    p = aif.previa(con, {}, preencher(con, cartao, tmp_path, LOJA, segunda))
    assert [l["status"] for l in p["linhas"]] == ["nova", "incluida"]
    assert (p["novas"], p["incluidas"], p["duplicadas"], p["parcelas_futuras"]) == (1, 1, 0, 2)


@pytest.mark.parametrize("data", [datetime(2030, 12, 20), "20/12/2030"])
def test_data_depois_do_mes_da_fatura_e_apontada(con, cartao, tmp_path, data):
    p = aif.previa(con, {}, preencher(con, cartao, tmp_path, ("01/2030", data, "Ano errado", None, None, 1)))
    assert p["linhas"][0]["status"] == "ignorada" and "ano" in p["linhas"][0]["erro"]


def test_modelo_formata_a_coluna_de_data_inteira_como_texto(tmp_path):
    ws = openpyxl.load_workbook(fm.gerar_modelo("X", tmp_path / "m.xlsx"))["Compras"]
    assert [ws.column_dimensions[c].number_format for c in "ABD"] == ["@", "@", "@"]


def preencher_parcela_data(con, cartao, tmp_path, valor: datetime, formato: str):
    """Como o Excel grava "1/3" digitado numa célula que não está como texto."""
    corpo = preencher(con, cartao, tmp_path, ("03/2030", "20/02", "Loja", None, None, 40))
    wb = openpyxl.load_workbook(io.BytesIO(base64.b64decode(corpo["arquivo"]["b64"])))
    celula = wb["Compras"]["D2"]
    celula.value, celula.number_format = valor, formato
    buf = io.BytesIO()
    wb.save(buf)
    return {**corpo, "arquivo": arquivo("modelo.xlsx", buf.getvalue())}


@pytest.mark.parametrize("valor, formato, parcela", [
    (datetime(2026, 3, 1), "d-mmm", "1/3"),          # Excel em português: dia 1 de março
    (datetime(2026, 1, 3), "mm-dd-yy", "1/3"),       # Excel em inglês: 3 de janeiro
    (datetime(2026, 10, 3), "dd/mm/yyyy", "3/10"),
    (datetime(2026, 12, 10), "[$-416]d\\-mmm;@", "10/12"),
])
def test_parcela_que_o_excel_virou_data_e_lida_de_volta(con, cartao, tmp_path, valor, formato, parcela):
    p = aif.previa(con, {}, preencher_parcela_data(con, cartao, tmp_path, valor, formato))
    assert (p["linhas"][0]["status"], p["linhas"][0]["parcela"]) == ("nova", parcela)


@pytest.mark.parametrize("formato", ["mmm-yy", "[$-416]mmm\\-yy;@"])
def test_parcela_que_virou_mes_e_ano_nao_e_adivinhada(con, cartao, tmp_path, formato):
    # "3/26" vira março de 2026: pelo dia 1 pareceria 1/3
    p = aif.previa(con, {}, preencher_parcela_data(con, cartao, tmp_path, datetime(2026, 3, 1), formato))
    assert p["linhas"][0]["status"] == "ignorada" and "parcela" in p["linhas"][0]["erro"]


@pytest.mark.parametrize("celula, parcelas", [
    (None, [None]), (1, [None]), ("1", [None]), (3, ["1/3", "2/3", "3/3"]), (3.0, ["1/3", "2/3", "3/3"]),
    (" 3 ", ["1/3", "2/3", "3/3"]), ("2/3", ["2/3", "3/3"]),
])
def test_coluna_parcelas_aceita_a_quantidade(con, cartao, tmp_path, celula, parcelas):
    aif.confirmar(con, {}, preencher(con, cartao, tmp_path, ("03/2030", "20/02", "Loja", celula, None, 40)))
    assert [r[0] for r in con.execute("SELECT parcela FROM compras ORDER BY fatura_id")] == parcelas
    assert set(totais(con, cartao).values()) == {4000}    # o valor é o de cada parcela


@pytest.mark.parametrize("celula", [0, -2, 2.5, 100, "dez"])
def test_quantidade_de_parcelas_invalida(con, cartao, tmp_path, celula):
    p = aif.previa(con, {}, preencher(con, cartao, tmp_path, ("03/2030", "20/02", "Loja", celula, None, 40)))
    assert p["linhas"][0]["status"] == "ignorada" and "parcela" in p["linhas"][0]["erro"].lower()


@pytest.mark.parametrize("mostrado, quantidade", [
    (datetime(1900, 1, 10), 10), (datetime(1900, 1, 31), 31), (datetime(1900, 2, 5), 36), (datetime(1900, 3, 12), 72),
])
def test_numero_digitado_em_celula_que_ficou_como_data(con, cartao, tmp_path, mostrado, quantidade):
    # numa célula com formato de data, a quantidade aparece como um dia de 1900
    p = aif.previa(con, {}, preencher_parcela_data(con, cartao, tmp_path, mostrado, "d-mmm"))
    assert p["linhas"][0]["parcela"] == f"1/{quantidade}"


@pytest.mark.parametrize("texto, parcela", [("03", "1/3"), ("01", None)])
def test_quantidade_com_zero_a_esquerda(con, cartao, tmp_path, texto, parcela):
    p = aif.previa(con, {}, preencher(con, cartao, tmp_path, ("03/2030", "20/02", "Loja", texto, None, 40)))
    assert (p["linhas"][0]["status"], p["linhas"][0]["parcela"]) == ("nova", parcela)


def test_modelo_antigo_com_a_coluna_parcela_continua_valendo(con, cartao, tmp_path):
    corpo = preencher(con, cartao, tmp_path, LOJA)
    wb = openpyxl.load_workbook(io.BytesIO(base64.b64decode(corpo["arquivo"]["b64"])))
    assert wb["Compras"]["D1"].value == "Parcelas"
    wb["Compras"]["D1"] = "Parcela"
    buf = io.BytesIO()
    wb.save(buf)
    assert aif.ler(con, {}, {**corpo, "arquivo": arquivo("antigo.xlsx", buf.getvalue())})["modelo"] is True
