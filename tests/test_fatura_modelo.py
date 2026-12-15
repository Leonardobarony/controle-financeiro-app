"""Modelo de Excel da fatura: um formato por coluna, e um erro bloqueia a carga inteira."""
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


#          fatura     data                  descrição   parcelas  categoria  valor
MERCADO = ("03_2030", datetime(2030, 2, 20), "Mercado", 1, "Mercado", 150)
LOJA = ("03_2030", datetime(2030, 2, 22), "Loja", 3, None, 40)
FARMACIA = ("04_2030", datetime(2030, 3, 15), "Farmacia", 1, "Saude", 60.5)


def linha(fatura="03_2030", data=datetime(2030, 2, 20), descricao="Loja", parcelas=1, categoria=None, valor=40):
    return fatura, data, descricao, parcelas, categoria, valor


def erros(con, cartao, tmp_path, *linhas):
    return aif.previa(con, {}, preencher(con, cartao, tmp_path, *linhas))["erros"]


def test_modelo_vazio_e_reconhecido_e_nao_traz_exemplos(con, cartao, tmp_path):
    corpo = preencher(con, cartao, tmp_path)
    r = aif.ler(con, {}, corpo)
    assert r["modelo"] is True and r["outro_cartao"] is None
    assert aif.previa(con, {}, corpo)["linhas"] == []


def test_carga_de_varios_meses_com_parcelas(con, cartao, tmp_path):
    corpo = preencher(con, cartao, tmp_path, MERCADO, LOJA, FARMACIA)
    p = aif.previa(con, {}, corpo)
    assert (p["novas"], p["parcelas_futuras"], p["duplicadas"], p["erros"]) == (3, 2, 0, [])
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


def test_deixar_linha_de_fora(con, cartao, tmp_path):
    corpo = preencher(con, cartao, tmp_path, MERCADO, LOJA)
    aif.confirmar(con, {}, {**corpo, "excluir": [3]})
    assert totais(con, cartao) == {(2030, 3): 15000}


def test_avisa_quando_o_modelo_e_de_outro_cartao(con, cartao, tmp_path):
    corpo = preencher(con, cartao, tmp_path, MERCADO)
    con.execute("UPDATE cartoes SET nome = 'Outro Nome' WHERE id = ?", (cartao,))
    assert aif.ler(con, {}, corpo)["outro_cartao"] == "Cartao Digitado"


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
    assert openpyxl.load_workbook(r["arquivo"]).sheetnames == ["Compras", "Categorias", "Como preencher"]


def test_segunda_compra_igual_acrescentada_leva_todas_as_parcelas(con, cartao, tmp_path):
    aif.confirmar(con, {}, preencher(con, cartao, tmp_path, LOJA))
    r = aif.confirmar(con, {}, preencher(con, cartao, tmp_path, LOJA, LOJA))
    assert (r["novas"], r["duplicadas"], r["parcelas_futuras"]) == (1, 1, 2)
    assert totais(con, cartao) == {(2030, 3): 8000, (2030, 4): 8000, (2030, 5): 8000}


def test_parcela_que_ja_estava_na_fatura_completa_as_seguintes(con, cartao, tmp_path):
    # a 1/3 veio do arquivo do banco, que já criou as próximas
    csv = "Data;Descrição;Valor;Parcela\n22/02/2030;Loja;40,00;1/3\n".encode()
    mapa = {"col_data": "Data", "col_descricao": "Descrição", "col_valor": "Valor", "col_parcela": "Parcela"}
    aif.confirmar(con, {}, {"cartao_id": cartao, "arquivo": arquivo("f.csv", csv), "ano": 2030, "mes": 3, "mapa": mapa})
    r = aif.confirmar(con, {}, preencher(con, cartao, tmp_path, LOJA))
    assert (r["novas"], r["duplicadas"], r["parcelas_futuras"]) == (0, 1, 0)
    assert totais(con, cartao) == {(2030, 3): 4000, (2030, 4): 4000, (2030, 5): 4000}


def test_o_que_ja_foi_digitado_nao_se_repete(con, cartao, tmp_path):
    lancar(con, cartao, compra("Loja", parcela="3", data="22/02"))
    r = aif.confirmar(con, {}, preencher(con, cartao, tmp_path, LOJA))
    assert (r["novas"], r["duplicadas"], r["parcelas_futuras"]) == (0, 1, 0)
    assert totais(con, cartao) == {(2030, 3): 4000, (2030, 4): 4000, (2030, 5): 4000}


@pytest.mark.parametrize("fatura", ["12/2029", "1_2030", "13_2029", "2029-12", "12_29", datetime(2029, 12, 1)])
def test_fatura_so_no_formato_mm_aaaa(con, cartao, tmp_path, fatura):
    e = erros(con, cartao, tmp_path, linha(fatura=fatura, data=datetime(2029, 11, 20)))
    assert len(e) == 1 and e[0].startswith("Linha 2: Fatura") and "Escreva" in e[0]


@pytest.mark.parametrize("fatura, sugerido", [
    ("12/2029", "12_2029"), ("1_2030", "01_2030"), (datetime(2029, 12, 1), "12_2029"),
])
def test_erro_de_fatura_sugere_como_escrever(con, cartao, tmp_path, fatura, sugerido):
    e = erros(con, cartao, tmp_path, linha(fatura=fatura, data=datetime(2029, 11, 20)))
    assert f"Escreva como {sugerido}." in e[0]


@pytest.mark.parametrize("data", ["20/02/2030", "20/02", 20, datetime(1900, 1, 5), None])
def test_data_so_como_celula_de_data(con, cartao, tmp_path, data):
    e = erros(con, cartao, tmp_path, linha(data=data))
    assert len(e) == 1 and e[0].startswith("Linha 2: Data")


def test_data_depois_do_mes_da_fatura(con, cartao, tmp_path):
    corpo = preencher(con, cartao, tmp_path, linha(fatura="01_2030", data=datetime(2030, 12, 20)))
    e = aif.previa(con, {}, {**corpo, "modo_fatura": "coluna"})["erros"]
    assert len(e) == 1 and "depois do mês da fatura" in e[0] and "ano" in e[0]


@pytest.mark.parametrize("descricao", [None, "   "])
def test_descricao_obrigatoria(con, cartao, tmp_path, descricao):
    e = erros(con, cartao, tmp_path, linha(descricao=descricao))
    assert len(e) == 1 and e[0].startswith("Linha 2: Descrição")


@pytest.mark.parametrize("parcelas", [0, -2, 2.5, 100, "2,5", "11/03", "3_10", "dez", datetime(2030, 3, 1)])
def test_parcelas_so_numero_inteiro_ou_fixa(con, cartao, tmp_path, parcelas):
    e = erros(con, cartao, tmp_path, linha(parcelas=parcelas))
    assert len(e) == 1 and e[0].startswith("Linha 2: Parcelas")
    assert "Texto" in e[0] or "Escreva a quantidade" in e[0]


@pytest.mark.parametrize("celula, parcelas", [
    (1, [None]), ("1", [None]), (3, ["1/3", "2/3", "3/3"]), (3.0, ["1/3", "2/3", "3/3"]),
    (" 3 ", ["1/3", "2/3", "3/3"]), ("03", ["1/3", "2/3", "3/3"]),
])
def test_coluna_parcelas_aceita_a_quantidade(con, cartao, tmp_path, celula, parcelas):
    aif.confirmar(con, {}, preencher(con, cartao, tmp_path, linha(parcelas=celula)))
    assert [r[0] for r in con.execute("SELECT parcela FROM compras ORDER BY fatura_id")] == parcelas
    assert set(totais(con, cartao).values()) == {4000}    # o valor é o de cada parcela


@pytest.mark.parametrize("valor", [None, 0, 0.001, "40,00", "abc", True])
def test_valor_so_numero_diferente_de_zero(con, cartao, tmp_path, valor):
    e = erros(con, cartao, tmp_path, linha(valor=valor))
    assert len(e) == 1 and e[0].startswith("Linha 2: Valor")


def test_valor_negativo_e_estorno(con, cartao, tmp_path):
    aif.confirmar(con, {}, preencher(con, cartao, tmp_path, linha(valor=-10.5)))
    assert totais(con, cartao) == {(2030, 3): -1050}


def test_uma_linha_errada_nao_grava_nenhuma(con, cartao, tmp_path):
    corpo = preencher(con, cartao, tmp_path, MERCADO, linha(fatura="03/2030"), (None,) * 6,
                      LOJA, linha(parcelas="dez", valor=None), FARMACIA)
    p = aif.previa(con, {}, corpo)
    assert [e.split(":")[0] for e in p["erros"]] == ["Linha 3", "Linha 6", "Linha 6"]  # todos de uma vez
    assert p["novas"] == 0 and p["linhas"] == [] and p["faturas"] == []
    with pytest.raises(ErroUsuario) as e:
        aif.confirmar(con, {}, corpo)
    texto = str(e.value)
    assert texto.startswith("Nada foi importado. Corrija o arquivo e envie de novo.")
    assert 'Linha 3: Fatura "03/2030" inválida. Escreva como 03_2030.' in texto and "Linha 6: Parcelas" in texto
    assert totais(con, cartao) == {}


def test_deixar_de_fora_nao_esconde_o_erro(con, cartao, tmp_path):
    corpo = preencher(con, cartao, tmp_path, MERCADO, linha(valor=None))
    with pytest.raises(ErroUsuario):
        aif.confirmar(con, {}, {**corpo, "excluir": [3]})
    assert totais(con, cartao) == {}


def regravar(corpo, mudar):
    wb = openpyxl.load_workbook(io.BytesIO(base64.b64decode(corpo["arquivo"]["b64"])))
    mudar(wb["Compras"])
    buf = io.BytesIO()
    wb.save(buf)
    return {**corpo, "arquivo": arquivo("antigo.xlsx", buf.getvalue())}


def test_modelo_antigo_e_reconhecido_e_sugere_baixar_o_novo(con, cartao, tmp_path):
    def antigo(ws):  # no modelo antigo a coluna Data era texto e o título podia ser "Parcela"
        ws["D1"] = "Parcela"
        ws["B2"].number_format = "@"

    corpo = regravar(preencher(con, cartao, tmp_path, linha(fatura="03/2030", data="20/02")), antigo)
    assert aif.ler(con, {}, corpo)["modelo"] is True
    assert aif.previa(con, {}, corpo)["modelo_antigo"] is True
    with pytest.raises(ErroUsuario) as e:
        aif.confirmar(con, {}, corpo)
    assert "Baixe o modelo novo" in str(e.value)


def test_modelo_antigo_salvo_pelo_excel_tambem_e_reconhecido(con, cartao, tmp_path):
    def salvo_pelo_excel(ws):  # o Excel junta A e B numa faixa só: o formato da coluna B some, o da célula fica
        del ws.column_dimensions["B"]
        for n in range(2, 501):
            ws[f"B{n}"].number_format = "@"
        ws["B2"] = "20/02"

    corpo = regravar(preencher(con, cartao, tmp_path, linha()), salvo_pelo_excel)
    assert aif.previa(con, {}, corpo)["modelo_antigo"] is True


def test_modelo_novo_com_erro_nao_fala_em_modelo_antigo(con, cartao, tmp_path):
    corpo = preencher(con, cartao, tmp_path, linha(valor=None))
    assert aif.previa(con, {}, corpo)["modelo_antigo"] is False


def test_modelo_formata_data_como_data_e_fatura_como_texto(tmp_path):
    ws = openpyxl.load_workbook(fm.gerar_modelo("X", tmp_path / "m.xlsx"))["Compras"]
    assert [ws.column_dimensions[c].number_format for c in "ABD"] == ["@", "dd/mm/yyyy", "@"]
    assert [ws[c].number_format for c in ("A500", "B500", "D500")] == ["@", "dd/mm/yyyy", "@"]


def test_os_exemplos_do_modelo_importam_sem_erro(con, cartao, tmp_path):
    ajuda = openpyxl.load_workbook(fm.gerar_modelo("X", tmp_path / "m.xlsx"))["Como preencher"]
    linhas = [[c.value for c in r] for r in ajuda.iter_rows(max_col=6)]
    exemplos = linhas[linhas.index(fm.COLUNAS) + 1:]
    assert sorted(str(e[3]) for e in exemplos) == ["1", "10", "fixa"]  # à vista, parcelada e fixa
    p = aif.previa(con, {}, preencher(con, cartao, tmp_path, *exemplos))
    assert p["erros"] == [] and p["novas"] == 3


def test_categoria_fora_do_cadastro_barra_a_carga(con, cartao, tmp_path):
    corpo = preencher(con, cartao, tmp_path, MERCADO, linha(categoria="Inventada"))
    p = aif.previa(con, {}, corpo)
    assert len(p["erros"]) == 1 and p["erros"][0].startswith('Linha 3: Categoria "Inventada" não existe no app')
    assert "Mercado" in p["erros"][0] and p["novas"] == 0
    with pytest.raises(ErroUsuario):
        aif.confirmar(con, {}, corpo)
    assert con.execute("SELECT COUNT(*) FROM compras").fetchone()[0] == 0


def test_categoria_grava_o_nome_cadastrado(con, cartao, tmp_path):
    aif.confirmar(con, {}, preencher(con, cartao, tmp_path, linha(categoria="  MERCADO ")))
    assert con.execute("SELECT categoria FROM compras").fetchone()[0] == "Mercado"


def test_modelo_baixado_traz_a_lista_de_categorias(con, cartao, tmp_path):
    caminho = fm.gerar_modelo("Cartao X", tmp_path / "m.xlsx", ["Casa", "Mercado"])
    wb = openpyxl.load_workbook(caminho)
    assert [c.value for c in wb["Categorias"]["A"]] == ["Casa", "Mercado"] and wb["Categorias"].sheet_state == "hidden"
    validacoes = wb["Compras"].data_validations.dataValidation
    assert len(validacoes) == 1 and "E2" in str(validacoes[0].sqref) and "Categorias!" in validacoes[0].formula1
