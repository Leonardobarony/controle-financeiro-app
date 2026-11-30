"""Tela Análises: as análises do dashboard original, recalculadas sobre os dados do app.

Regras (reescritas a partir do dashboard do organizze-app, que é só consultado):
- Sem dupla contagem: despesa = contas (Essencial, Estilo de vida, Investimentos) + faturas dos
  cartões. Compras de cartão só detalham os cartões; nunca somam de novo na despesa.
- Compras agrupadas pelo mês da fatura (vencimento).
- Tipo da compra pela parcela: sem parcela ou 1/1 = avulsa; até 48 = parcelada; acima de 48 = recorrente.
- % de poupança = (receita - consumo - faturas) / receita; investimento conta como poupança.
- Divergência quando |soma das compras - fatura registrada| > R$ 1,00.
- Base "previsto" = orçamento; base "realizado" = o que foi recebido/pago e as faturas reais, e o
  previsto para o que ainda está em aberto (mês "aberto").
Tudo em centavos.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from app import mes as m
from app import orcamento as orc
from app.db import NOMES_GRUPOS

TOL_DIVERGENCIA = 100  # centavos
GRUPOS_DESPESA = ("essencial", "estilo_vida", "investimentos")


def tipo_compra(parcela: str | None) -> str:
    if not parcela or "/" not in parcela:
        return "avulsa"
    try:
        total = int(parcela.split("/")[1])
    except ValueError:
        return "avulsa"
    if total <= 1:
        return "avulsa"
    return "recorrente" if total > 48 else "parcelada"


def poupanca_pct(receita: int, consumo: int, faturas: int) -> float | None:
    if not receita:
        return None
    return round((receita - consumo - faturas) * 100 / receita, 1)


def meses_do_periodo(inicio: str, n: int) -> list[tuple[int, int]]:
    a, mm = int(inicio[:4]), int(inicio[5:7])
    saida = []
    for i in range(n):
        t = a * 12 + mm - 1 + i
        saida.append((t // 12, t % 12 + 1))
    return saida


def _chave(a: int, mm: int) -> str:
    return f"{a:04d}-{mm:02d}"


def _previsto(linha: dict) -> int:
    return 0 if linha["status"] == "nao_se_aplica" else linha["valor_previsto_cents"]


# ---------------------------------------------------------------- cálculo principal
def calcular(con: sqlite3.Connection, inicio: str, n_meses: int = 13, base: str = "previsto",
             hoje: date | None = None) -> dict:
    if base not in ("previsto", "realizado"):
        raise ValueError("base inválida")
    hoje = hoje or date.today()
    periodo = meses_do_periodo(inicio, n_meses)
    cartoes = [dict(c) for c in con.execute("SELECT * FROM cartoes WHERE ativo = 1 ORDER BY ordem, id")]
    nome_cartao = {c["id"]: c["nome"] for c in cartoes}
    ligacao = {r["categoria"]: r["item_id"] for r in con.execute(
        "SELECT * FROM categoria_item WHERE item_id IS NOT NULL AND ignorar = 0")}
    itens_db = {r["id"]: r for r in con.execute("SELECT * FROM itens")}

    mensal, itens_mes, tabela_cartoes, compras, alertas = [], [], [], [], []
    acumulado = 0

    def alerta(mes_k, texto, tipo="geral", cartao=None):
        alertas.append({"mes": mes_k, "tipo": tipo, "cartao": cartao, "texto": texto})

    for a, mm in periodo:
        k = _chave(a, mm)
        v = m.ver_mes(con, a, mm)
        # ---------------- receita e contas
        if base == "previsto":
            receita = sum(_previsto(r) for r in v["receitas"])
            por_grupo = {g: sum(_previsto(c) for c in v["contas"] if c["grupo"] == g) for g in GRUPOS_DESPESA}
            faturas = sum(c["orcado"] for c in v["cartoes"])
            aberto = False
        else:
            receita = sum(r["efetivo"] for r in v["receitas"])
            por_grupo = {g: sum(c["efetivo"] for c in v["contas"] if c["grupo"] == g) for g in GRUPOS_DESPESA}
            faturas = sum(c["efetivo"] for c in v["cartoes"])
            aberto = (any(x["status"] == "a_pagar" for x in v["contas"] + v["receitas"] + v["cartoes"])
                      or any(c["realizado"] is None or c["previa"] for c in v["cartoes"] if c["orcado"]))
        consumo = por_grupo["essencial"] + por_grupo["estilo_vida"]
        despesa = consumo + por_grupo["investimentos"] + faturas
        resultado = receita - despesa
        acumulado += resultado
        mensal.append({"mes": k, "receita": receita, **por_grupo, "consumo": consumo, "faturas": faturas,
                       "despesa": despesa, "resultado": resultado, "acumulado": acumulado,
                       "poupanca_pct": poupanca_pct(receita, consumo, faturas), "aberto": aberto})
        if resultado < 0:
            alerta(k, f"Sobra negativa em {_rot(k)}: {_brl(resultado)}")

        # ---------------- itens do orçamento (ranking e orçamento x realizado)
        contas_item: dict[int, int] = {}
        for c in v["contas"]:
            contas_item[c["item_id"]] = contas_item.get(c["item_id"], 0) + (
                _previsto(c) if base == "previsto" else c["efetivo"])
        manual = {r["item_id"]: r["total"] for r in con.execute(
            "SELECT item_id, SUM(valor_cents) total FROM gastos_semana WHERE ano = ? AND mes = ? GROUP BY item_id",
            (a, mm))}
        cartao_item: dict[int, int] = {}
        for r in con.execute("SELECT c.categoria, SUM(c.valor_cents) total FROM compras c JOIN faturas f "
                             "ON f.id = c.fatura_id WHERE f.ano = ? AND f.mes = ? GROUP BY c.categoria", (a, mm)):
            iid = ligacao.get(r["categoria"] or "Sem categoria")
            if iid:
                cartao_item[iid] = cartao_item.get(iid, 0) + r["total"]
        for iid, it in itens_db.items():
            if it["grupo"] == "receitas" or not orc.no_periodo(it, a, mm):
                continue
            orcado = orc.valor(con, iid, a, mm)
            no_cartao = it["forma_pagamento"] == "cartao"
            if iid in contas_item:
                real, fonte = contas_item[iid], "contas"
            elif base == "realizado" and it["grupo"] == "estilo_vida" and manual.get(iid):
                real, fonte = manual[iid], "manual"
            else:
                real, fonte = orcado, ("estimado" if no_cartao else "orcado")
            if not orcado and not real and not manual.get(iid) and not cartao_item.get(iid):
                continue
            itens_mes.append({"mes": k, "item_id": iid, "nome": it["nome"], "grupo": it["grupo"],
                              "grupo_nome": NOMES_GRUPOS[it["grupo"]],
                              "origem": nome_cartao.get(it["cartao_id"], "Cartão") if no_cartao else "Contas",
                              "orcado": orcado, "valor": real, "fonte": fonte,
                              "manual": manual.get(iid), "cartao": cartao_item.get(iid)})

        # ---------------- cartões
        linha = {"mes": k, "cartoes": {}, "total": 0, "tipos": {"recorrente": 0, "parcelada": 0, "avulsa": 0}}
        for c in v["cartoes"]:
            cid = c["cartao_id"]
            f = con.execute("SELECT * FROM faturas WHERE cartao_id = ? AND ano = ? AND mes = ?", (cid, a, mm)).fetchone()
            soma_compras = None
            if f is not None:
                soma_compras = 0
                for cp in con.execute("SELECT * FROM compras WHERE fatura_id = ? ORDER BY data, id", (f["id"],)):
                    tipo = tipo_compra(cp["parcela"])
                    soma_compras += cp["valor_cents"]
                    linha["tipos"][tipo] += cp["valor_cents"]
                    compras.append({"mes": k, "cartao": c["nome"], "data": cp["data"], "descricao": cp["descricao"],
                                    "categoria": cp["categoria"] or "Sem categoria", "valor": cp["valor_cents"],
                                    "parcela": cp["parcela"], "tipo": tipo})
            fatura = f["total_cents"] if f is not None else None
            # Previsto: fatura real quando existe, senão o orçado. Realizado: só a fatura real (sem fatura = 0).
            valor = fatura if fatura is not None else (c["orcado"] if base == "previsto" else 0)
            lim = next((x["limite_cents"] for x in cartoes if x["id"] == cid), None)
            uso = round(valor * 100 / lim, 1) if lim and valor is not None else None
            div = fatura is not None and soma_compras is not None and abs(fatura - soma_compras) > TOL_DIVERGENCIA
            acima = bool(lim) and valor > lim
            linha["cartoes"][c["nome"]] = {
                "cartao_id": cid, "fatura": fatura, "compras": soma_compras, "orcado": c["orcado"], "valor": valor,
                "limite": lim, "uso_pct": uso, "divergente": div, "acima_limite": acima, "previa": c["previa"],
                "diferenca_orcado": None if fatura is None else fatura - c["orcado"]}
            linha["total"] += valor or 0
            if div:
                alerta(k, f"{c['nome']} {_rot(k)}: compras {_brl(soma_compras)} × fatura {_brl(fatura)}", "cartao", c["nome"])
            if acima:
                alerta(k, f"{c['nome']} {_rot(k)}: {_brl(valor)} acima do limite {_brl(lim)}", "cartao", c["nome"])
            elif uso is not None and uso >= 90:
                alerta(k, f"{c['nome']} {_rot(k)}: fatura {_brl(valor)} usa {uso:.0f}% do limite {_brl(lim)}",
                       "cartao", c["nome"])
        tabela_cartoes.append(linha)

    # itens acima do orçado (soma do período por item)
    soma_item: dict[int, dict] = {}
    for x in itens_mes:
        s = soma_item.setdefault(x["item_id"], {"nome": x["nome"], "orcado": 0, "valor": 0, "fontes": set()})
        s["orcado"] += x["orcado"]
        s["valor"] += x["valor"]
        s["fontes"].add(x["fonte"])
    if base == "realizado":
        for s in soma_item.values():
            if s["orcado"] and s["valor"] > s["orcado"] and s["fontes"] & {"contas", "manual"}:
                alerta(None, f"{s['nome']}: {_brl(s['valor'])} acima do orçado {_brl(s['orcado'])} no período")

    org = categorias_organizze(con, [_chave(a, mm) for a, mm in periodo])

    def janela(rows):
        rec = sum(r["receita"] for r in rows)
        desp = sum(r["despesa"] for r in rows)
        cons = sum(r["consumo"] + r["faturas"] for r in rows)
        return {"meses": len(rows), "receita": rec, "despesa": desp, "resultado": rec - desp,
                "poupanca_pct": round((rec - cons) * 100 / rec, 1) if rec else None}

    return {"base": base, "hoje": hoje.isoformat(),
            "periodo": {"inicio": _chave(*periodo[0]), "fim": _chave(*periodo[-1]), "meses": [_chave(*p) for p in periodo]},
            "kpis": {"mes": janela(mensal[:1]), "periodo": janela(mensal)},
            "mensal": mensal, "itens": itens_mes, "cartoes": [c["nome"] for c in cartoes],
            "tabela_cartoes": tabela_cartoes, "compras": compras, "alertas": alertas, **org}


# ---------------------------------------------------------------- Organizze: categorias e orçamentos
def categorias_organizze(con, meses: list[str]) -> dict:
    """Como no dashboard original: consumo = despesas da conta corrente (sem investimentos, sem
    pagamento de fatura e sem transferência) + compras de cartão, por categoria e mês da fatura.
    Orçamento x planejado = orçamento da categoria no Organizze x esse consumo."""
    conjunto = set(meses)
    lanc = []
    ini, fim = meses[0] + "-01", meses[-1] + "-31"
    for r in con.execute("SELECT * FROM lancamentos_conta WHERE data BETWEEN ? AND ?", (ini, fim)):
        if r["valor_cents"] >= 0 or r["pagamento_fatura"] or r["transferencia"]:
            continue
        if (r["categoria_principal"] or "") == "Investimentos" or (r["categoria"] or "") == "Investimentos":
            continue
        lanc.append({"mes": r["data"][:7], "data": r["data"], "descricao": r["descricao"],
                     "categoria": r["categoria"] or "Sem categoria", "valor": -r["valor_cents"],
                     "parcela": r["parcela"], "origem": "Conta corrente"})
    for r in con.execute("SELECT c.*, f.ano, f.mes, k.nome cartao FROM compras c JOIN faturas f ON f.id = c.fatura_id "
                         "JOIN cartoes k ON k.id = c.cartao_id"):
        k = f"{r['ano']:04d}-{r['mes']:02d}"
        if k in conjunto:
            lanc.append({"mes": k, "data": r["data"], "descricao": r["descricao"],
                         "categoria": r["categoria"] or "Sem categoria", "valor": r["valor_cents"],
                         "parcela": r["parcela"], "origem": r["cartao"]})
    planejado: dict[tuple, int] = {}
    for x in lanc:
        planejado[(x["mes"], x["categoria"])] = planejado.get((x["mes"], x["categoria"]), 0) + x["valor"]
    orcamento = []
    for r in con.execute("SELECT * FROM orcamentos_org ORDER BY ano, mes, categoria"):
        k = f"{r['ano']:04d}-{r['mes']:02d}"
        if k in conjunto:
            orcamento.append({"mes": k, "categoria": r["categoria"], "orcado": r["valor_cents"],
                              "planejado": planejado.get((k, r["categoria"]), 0)})
    tem = con.execute("SELECT 1 FROM lancamentos_conta LIMIT 1").fetchone() is not None
    return {"lancamentos": lanc, "orcamento_org": orcamento, "tem_organizze": tem or bool(orcamento)}


# ---------------------------------------------------------------- textos
_MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def _rot(k: str) -> str:
    return f"{_MESES[int(k[5:7]) - 1]}/{k[:4]}"


def _brl(c: int) -> str:
    from app.dinheiro import formatar
    return formatar(c)


# ---------------------------------------------------------------- Excel
def exportar_excel(dados: dict, destino) -> None:
    import openpyxl
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter

    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    moeda = '"R$" #,##0.00;[Red]-"R$" #,##0.00'

    def aba(nome, cab, linhas, moedas):
        ws = wb.create_sheet(nome)
        ws.append(cab)
        for c in ws[1]:
            c.font = Font(bold=True)
        for l in linhas:
            ws.append(list(l))
        for j in moedas:
            for (c,) in ws.iter_rows(min_row=2, min_col=j, max_col=j):
                c.number_format = moeda
        for j in range(1, len(cab) + 1):
            ws.column_dimensions[get_column_letter(j)].width = 18 if j > 1 else 22
        ws.freeze_panes = "A2"

    base = "Previsto" if dados["base"] == "previsto" else "Realizado"
    aba(f"Mensal ({base})", ["Mês", "Receita", "Essencial", "Estilo de vida", "Investimentos", "Faturas", "Despesa",
                             "Sobra", "Sobra acumulada", "Poupança %", "Em aberto"],
        ((r["mes"], r["receita"] / 100, r["essencial"] / 100, r["estilo_vida"] / 100, r["investimentos"] / 100,
          r["faturas"] / 100, r["despesa"] / 100, r["resultado"] / 100, r["acumulado"] / 100, r["poupanca_pct"],
          "sim" if r["aberto"] else "") for r in dados["mensal"]), range(2, 10))
    aba("Itens", ["Mês", "Item", "Grupo", "Origem", "Orçado", base, "Fonte", "Manual", "Cartão"],
        ((x["mes"], x["nome"], x["grupo_nome"], x["origem"], x["orcado"] / 100, x["valor"] / 100, x["fonte"],
          None if x["manual"] is None else x["manual"] / 100, None if x["cartao"] is None else x["cartao"] / 100)
         for x in dados["itens"]), (5, 6, 8, 9))
    linhas = []
    for l in dados["tabela_cartoes"]:
        for nome, c in l["cartoes"].items():
            linhas.append((l["mes"], nome, None if c["fatura"] is None else c["fatura"] / 100,
                           None if c["compras"] is None else c["compras"] / 100, c["orcado"] / 100,
                           None if c["limite"] is None else c["limite"] / 100, c["uso_pct"],
                           "sim" if c["divergente"] else "", "sim" if c["previa"] else ""))
    aba("Cartão x mês", ["Mês", "Cartão", "Fatura", "Soma das compras", "Orçado", "Limite", "Uso do limite %",
                         "Divergência", "Prévia"], linhas, (3, 4, 5, 6))
    aba("Compras", ["Fatura", "Cartão", "Data", "Descrição", "Categoria", "Parcela", "Tipo", "Valor"],
        ((c["mes"], c["cartao"], c["data"], c["descricao"], c["categoria"], c["parcela"], c["tipo"], c["valor"] / 100)
         for c in dados["compras"]), (8,))
    aba("Alertas", ["Mês", "Tipo", "Alerta"], ((a["mes"], a["tipo"], a["texto"]) for a in dados["alertas"]), ())
    wb.save(destino)
