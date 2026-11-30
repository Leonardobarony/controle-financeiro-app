"""Mês da fatura e sincronização com o Organizze (API falsa, dados fictícios)."""
from datetime import date

import pytest

from app import faturas, mes as m
from tests.test_orcamento import novo_item


@pytest.mark.parametrize("compra, fech, venc, esperado", [
    (date(2030, 3, 2), 3, 10, (2030, 3)),    # antes do fechamento: vence no mesmo mês
    (date(2030, 3, 3), 3, 10, (2030, 3)),    # no dia do fechamento ainda entra
    (date(2030, 3, 4), 3, 10, (2030, 4)),    # depois do fechamento: próxima
    (date(2030, 3, 6), 6, 12, (2030, 3)),
    (date(2030, 3, 7), 6, 12, (2030, 4)),
    (date(2030, 3, 20), 25, 5, (2030, 4)),   # vencimento antes do fechamento: mês seguinte
    (date(2030, 3, 26), 25, 5, (2030, 5)),
    (date(2030, 12, 10), 3, 10, (2031, 1)),  # virada de ano
    (date(2030, 2, 28), 30, 8, (2030, 3)),   # fechamento 30 em fevereiro = último dia
])
def test_mes_da_fatura(compra, fech, venc, esperado):
    assert faturas.mes_da_fatura(compra, fech, venc) == esperado


class APIFalsa:
    def __init__(self):
        self.chamadas = []
        self.inv = {
            101: [  # cartão remoto 101
                {"id": 1, "date": "2030-03-10", "starting_date": "2030-02-04", "closing_date": "2030-03-03",
                 "amount_cents": -35000, "balance_cents": -35000},
                {"id": 2, "date": "2030-04-10", "starting_date": "2030-03-04", "closing_date": "2030-04-03",
                 "amount_cents": -5000, "balance_cents": -5000},
                {"id": 3, "date": "2035-01-10", "closing_date": "2035-01-03", "amount_cents": -1, "balance_cents": -1},
            ],
        }
        self.det = {
            1: [{"id": 11, "date": "2030-02-10", "description": "Mercado X", "amount_cents": -20000,
                 "category_id": 7, "total_installments": 1, "installment": 1},
                {"id": 12, "date": "2030-02-15", "description": "Loja Y", "amount_cents": -18000,
                 "category_id": 8, "total_installments": 3, "installment": 2},
                {"id": 13, "date": "2030-02-20", "description": "Estorno", "amount_cents": 3000, "category_id": 8},
                {"id": 14, "date": "2030-02-21", "description": "Zero", "amount_cents": 0}],
            2: [{"id": 21, "date": "2030-03-10", "description": "Padaria", "amount_cents": -5000, "category_id": 99}],
        }

    def cartoes(self):
        return [{"id": 101, "name": "Banco Alfa Platinum", "closing_day": 3, "due_day": 10},
                {"id": 202, "name": "Outro Banco", "closing_day": 6, "due_day": 12, "archived": True}]

    def categorias(self):
        return [{"id": 7, "name": "Mercado"}, {"id": 8, "name": "Compras"}]

    def faturas(self, cid, ini, fim):
        self.chamadas.append(("faturas", cid, ini, fim))
        return self.inv.get(cid, [])

    def fatura(self, cid, fid):
        return {"transactions": self.det.get(fid, [])}


@pytest.fixture
def cartoes(con):
    a = con.execute("INSERT INTO cartoes (nome) VALUES ('Cartao Alfa')").lastrowid
    b = con.execute("INSERT INTO cartoes (nome, fonte) VALUES ('Cartao Importado', 'importacao')").lastrowid
    c = con.execute("INSERT INTO cartoes (nome) VALUES ('Cartao Sem Par')").lastrowid
    novo_item(con, "Renda", "receitas", ["1000"] * 12, dia_vencimento=5)
    novo_item(con, "Mercado", "estilo_vida", ["300"] * 12, forma_pagamento="cartao", cartao_id=a)
    return {"alfa": a, "imp": b, "sem": c}


def test_sincronizar(con, cartoes):
    api = APIFalsa()
    rel = faturas.sincronizar(con, api, hoje=date(2030, 3, 2))
    assert rel["sem_par"] == ["Cartao Sem Par"]           # cartão de importação nem é procurado
    assert rel["faturas"] == 2 and rel["compras"] == 4    # fatura fora do período e compra zerada ficam de fora
    alfa = con.execute("SELECT * FROM cartoes WHERE id = ?", (cartoes["alfa"],)).fetchone()
    assert (alfa["organizze_id"], alfa["dia_fechamento"], alfa["dia_vencimento"]) == (101, 3, 10)
    f = con.execute("SELECT * FROM faturas WHERE cartao_id = ? AND ano = 2030 AND mes = 3", (cartoes["alfa"],)).fetchone()
    assert f["total_cents"] == 35000 and f["fechamento"] == "2030-03-03"
    det = faturas.compras_da_fatura(con, cartoes["alfa"], 2030, 3)
    cats = {g["categoria"]: g["total"] for g in det["categorias"]}
    assert cats == {"Mercado": 20000, "Compras": 18000 - 3000}
    loja = next(c for g in det["categorias"] for c in g["compras"] if c["descricao"] == "Loja Y")
    assert loja["parcela"] == "2/3"
    abril = faturas.compras_da_fatura(con, cartoes["alfa"], 2030, 4)
    assert abril["categorias"][0]["categoria"] == "Sem categoria"   # categoria desconhecida


def test_sincronizar_de_novo_nao_duplica(con, cartoes):
    api = APIFalsa()
    faturas.sincronizar(con, api, hoje=date(2030, 3, 2))
    api.det[1] = api.det[1][:1]               # uma compra sumiu no Organizze
    api.inv[101][0]["amount_cents"] = -20000
    faturas.sincronizar(con, api, hoje=date(2030, 3, 2))
    assert con.execute("SELECT COUNT(*) FROM faturas").fetchone()[0] == 2
    assert con.execute("SELECT COUNT(*) FROM compras").fetchone()[0] == 2
    assert faturas.ultima_atualizacao(con) is not None


def test_realizado_e_previa_no_controle_semanal(con, cartoes):
    faturas.sincronizar(con, APIFalsa(), hoje=date(2030, 3, 2))
    v = m.ver_mes(con, 2030, 3)
    alfa = next(c for c in v["cartoes"] if c["nome"] == "Cartao Alfa")
    assert (alfa["orcado"], alfa["realizado"], alfa["diferenca"]) == (30000, 35000, 5000)
    assert alfa["diferenca_pct"] == 16.7
    assert alfa["previa"] is (date.today().isoformat() <= "2030-03-03")  # aberta até o fechamento
    assert alfa["efetivo"] == 35000                # com fatura, o realizado substitui o orçado
    sem = next(c for c in v["cartoes"] if c["nome"] == "Cartao Sem Par")
    assert sem["realizado"] is None and sem["efetivo"] == 0


def test_fatura_fechada():
    assert m.fatura_fechada("2030-03-03", date(2030, 3, 3)) is False
    assert m.fatura_fechada("2030-03-03", date(2030, 3, 4)) is True
    assert m.fatura_fechada(None, date(2030, 3, 4)) is False


def test_periodo_de_sincronizacao(con):
    novo_item(con, "X", "essencial", ["1"], ano=2027)
    assert faturas.periodo_sincronizacao(con, date(2026, 11, 30)) == ("2026-01-01", "2027-12-31")
    assert faturas.periodo_sincronizacao(con, date(2027, 6, 10)) == ("2027-01-01", "2028-06-30")


def test_vinculo_com_cartao_do_organizze(con, cartoes):
    from app import api
    api_falsa = APIFalsa()
    faturas.sincronizar(con, api_falsa, hoje=date(2030, 3, 2))
    assert [r["nome"] for r in faturas.cartoes_remotos(con)] == ["Banco Alfa Platinum"]   # arquivado fica de fora
    # renomear não troca o vínculo
    api.salvar_cartao(con, {}, {"id": cartoes["alfa"], "nome": "Outro nome", "fonte": "organizze", "organizze_id": 101})
    assert con.execute("SELECT COUNT(*) FROM faturas WHERE cartao_id = ?", (cartoes["alfa"],)).fetchone()[0] == 2
    # trocar o vínculo apaga as faturas antigas desse cartão (voltam na próxima atualização)
    api.salvar_cartao(con, {}, {"id": cartoes["alfa"], "nome": "Outro nome", "fonte": "organizze", "organizze_id": 202})
    assert con.execute("SELECT COUNT(*) FROM faturas WHERE cartao_id = ?", (cartoes["alfa"],)).fetchone()[0] == 0
    faturas.sincronizar(con, api_falsa, hoje=date(2030, 3, 2))
    assert con.execute("SELECT organizze_id FROM cartoes WHERE id = ?", (cartoes["alfa"],)).fetchone()[0] == 202


def test_salvar_cartao_sem_escolher_mantem_ligacao(con, cartoes):
    from app import api
    faturas.sincronizar(con, APIFalsa(), hoje=date(2030, 3, 2))
    api.salvar_cartao(con, {}, {"id": cartoes["alfa"], "nome": "Novo nome", "fonte": "organizze", "organizze_id": ""})
    assert con.execute("SELECT organizze_id FROM cartoes WHERE id = ?", (cartoes["alfa"],)).fetchone()[0] == 101
    assert con.execute("SELECT COUNT(*) FROM faturas WHERE cartao_id = ?", (cartoes["alfa"],)).fetchone()[0] == 2
