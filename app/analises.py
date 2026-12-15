"""Tela Análises: as análises do dashboard original, recalculadas sobre os dados do app.

Regras (reescritas a partir do dashboard do organizze-app, que é só consultado):
- Sem dupla contagem: despesa = consumo da conta + investimentos + faturas dos cartões. Compras de
  cartão só detalham os cartões; nunca somam de novo na despesa.
- Compras agrupadas pelo mês da fatura (vencimento).
- Tipo da compra pela parcela: sem parcela ou 1/1 = avulsa; até 48 = parcelada; acima de 48 ou despesa fixa = recorrente.
- % de poupança = (receita - consumo - faturas) / receita; investimento conta como poupança.
- Divergência quando |soma das compras - fatura registrada| > R$ 1,00.
- Base "previsto" = orçamento do app, cada item lançado onde é pago (cartão -> faturas; fora -> consumo
  ou investimentos). Base "realizado" = o que o app sabe que aconteceu: receitas recebidas e contas pagas
  no Controle Semanal (item fora do semanal e fora do cartão conta pelo gasto lançado no Estilo de Vida)
  + faturas dos cartões. Item pago no cartão nunca soma por item: já está na fatura.
- Categorias: as do app (`categorias`, ligadas aos itens). Compra de cartão entra pela ligação da categoria
  do arquivo do banco (`categoria_item`); sem ligação, "Sem categoria".
Tudo em centavos.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from app import mes as m
from app import orcamento as orc
from app import categorias as cats
from app.db import NOMES_GRUPOS

TOL_DIVERGENCIA = 100  # centavos
GRUPOS_DESPESA = ("essencial", "estilo_vida", "investimentos")
SEM_CATEGORIA_BANCO = "Sem categoria"  # como painel.ligacoes chama a compra sem categoria no arquivo


def tipo_compra(parcela: str | None) -> str:
    if parcela == "fixa":
        return "recorrente"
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


# ---------------------------------------------------------------- bases
def _previsto_mes(con, itens, nome_cartao: dict, a: int, mm: int, k: str, nome_cat: dict) -> tuple[dict, list[dict]]:
    """Orçamento do mês, cada item lançado onde é pago: no cartão -> Faturas; fora -> Consumo ou Investimentos."""
    tot = {"receita": 0, "consumo": 0, "investimentos": 0, "faturas": 0}
    lanc = []
    for it in itens:
        if not orc.soma_no_mes(it, a, mm):
            continue
        v = orc.valor(con, it["id"], a, mm)
        if not v:
            continue
        if it["grupo"] == "receitas":
            tot["receita"] += v
            continue
        no_cartao = it["forma_pagamento"] == "cartao"
        if no_cartao:
            tot["faturas"] += v
        elif it["grupo"] == "investimentos":
            tot["investimentos"] += v
        else:
            tot["consumo"] += v
        if it["grupo"] != "investimentos":
            lanc.append({"mes": k, "data": None, "descricao": it["nome"],
                         "categoria": nome_cat.get(it["categoria_id"], cats.SEM_CATEGORIA), "valor": v,
                         "parcela": None, "origem": nome_cartao.get(it["cartao_id"], "Cartão") if no_cartao else "Conta corrente",
                         "grupo": NOMES_GRUPOS[it["grupo"]]})
    return tot, lanc


def _realizado_mes(con, a: int, mm: int, k: str, nome_cat: dict, ligacao: dict) -> tuple[dict, list[dict]]:
    """O que o app sabe que aconteceu no mês, mais os lançamentos que detalham o consumo por categoria."""
    tot = {"receita": 0, "consumo": 0, "investimentos": 0, "faturas": 0}
    lanc = []
    sem = cats.SEM_CATEGORIA
    for r in con.execute(
            "SELECT c.*, COALESCE(i.nome, c.nome_item) nome, COALESCE(i.grupo, c.grupo_item) grupo_do, i.categoria_id cat "
            "FROM contas_mes c LEFT JOIN itens i ON i.id = c.item_id "
            "WHERE c.ano = ? AND c.mes = ? AND c.status = 'pago'", (a, mm)):
        v = m.valor_efetivo(r["status"], r["valor_previsto_cents"], r["valor_pago_cents"])
        if r["tipo"] == "receita" or r["grupo_do"] == "receitas":
            tot["receita"] += v
        elif r["grupo_do"] == "investimentos":
            tot["investimentos"] += v
            # fora do ranking de consumo, mas entra no Orçamento x realizado da categoria
            lanc.append({"mes": k, "data": r["data_pagamento"] or r["vencimento"], "descricao": r["nome"] or "Conta",
                         "categoria": nome_cat.get(r["cat"], sem), "valor": v, "parcela": None,
                         "origem": "Conta corrente", "grupo": NOMES_GRUPOS.get(r["grupo_do"], ""), "investimento": True})
        else:
            tot["consumo"] += v
            lanc.append({"mes": k, "data": r["data_pagamento"] or r["vencimento"], "descricao": r["nome"] or "Conta",
                         "categoria": nome_cat.get(r["cat"], sem), "valor": v, "parcela": None,
                         "origem": "Conta corrente", "grupo": NOMES_GRUPOS.get(r["grupo_do"], "")})
    # item de Estilo de vida fora do Controle Semanal e fora do cartão: vale o gasto lançado à mão
    for r in con.execute(
            "SELECT i.nome, i.categoria_id cat, SUM(g.valor_cents) v FROM gastos_semana g JOIN itens i ON i.id = g.item_id "
            "WHERE g.ano = ? AND g.mes = ? AND i.aparece_semanal = 0 AND i.forma_pagamento IS NOT 'cartao' "
            "AND i.grupo NOT IN ('receitas', 'investimentos') GROUP BY i.id HAVING v > 0", (a, mm)):
        tot["consumo"] += r["v"]
        lanc.append({"mes": k, "data": None, "descricao": r["nome"], "categoria": nome_cat.get(r["cat"], sem),
                     "valor": r["v"], "parcela": None, "origem": "Conta corrente", "grupo": ""})
    tot["faturas"] = con.execute("SELECT COALESCE(SUM(total_cents), 0) FROM faturas WHERE ano = ? AND mes = ?",
                                 (a, mm)).fetchone()[0]
    for r in con.execute("SELECT c.*, k.nome cartao FROM compras c JOIN faturas f ON f.id = c.fatura_id "
                         "JOIN cartoes k ON k.id = c.cartao_id WHERE f.ano = ? AND f.mes = ?", (a, mm)):
        cid, ignorar = ligacao.get(r["categoria"] or SEM_CATEGORIA_BANCO, (None, False))
        if ignorar:
            continue
        lanc.append({"mes": k, "data": r["data"], "descricao": r["descricao"], "categoria": nome_cat.get(cid, sem),
                     "valor": r["valor_cents"], "parcela": r["parcela"], "origem": r["cartao"], "grupo": ""})
    return tot, lanc


def _orcado_categorias(con, itens, a: int, mm: int, k: str, nome_cat: dict) -> dict:
    """Orçado do mês por categoria: todos os itens de despesa (essencial, estilo de vida e investimentos),
    cartão inclusive, como o Realizado da categoria (que também traz o que foi investido)."""
    saida: dict[str, int] = {}
    for it in itens:
        if it["grupo"] not in GRUPOS_DESPESA or not orc.soma_no_mes(it, a, mm):
            continue
        v = orc.valor(con, it["id"], a, mm)
        if v:
            nome = nome_cat.get(it["categoria_id"], cats.SEM_CATEGORIA)
            saida[nome] = saida.get(nome, 0) + v
    return saida


# ---------------------------------------------------------------- cálculo principal
def calcular(con: sqlite3.Connection, inicio: str, n_meses: int = 13, base: str = "previsto",
             hoje: date | None = None) -> dict:
    """base "previsto" = orçamento do app; base "realizado" = o que foi pago/recebido no app + faturas."""
    if base not in ("previsto", "realizado"):
        raise ValueError("base inválida")
    hoje = hoje or date.today()
    periodo = meses_do_periodo(inicio, n_meses)
    chaves = [_chave(a, mm) for a, mm in periodo]
    cartoes = [dict(c) for c in con.execute("SELECT * FROM cartoes WHERE ativo = 1 ORDER BY ordem, id")]
    nome_cartao = {c["id"]: c["nome"] for c in con.execute("SELECT id, nome FROM cartoes")}
    itens = con.execute("SELECT * FROM itens").fetchall()
    nome_cat = {r["id"]: r["nome"] for r in con.execute("SELECT id, nome FROM categorias")}
    ligacao = {r["categoria"]: (r["categoria_id"], bool(r["ignorar"])) for r in con.execute("SELECT * FROM categoria_item")}

    mensal, tabela_cartoes, compras, alertas, lanc_prev, lanc_real, orc_cat = [], [], [], [], [], [], []
    acumulado = 0

    def alerta(mes_k, texto, tipo="geral", cartao=None):
        alertas.append({"mes": mes_k, "tipo": tipo, "cartao": cartao, "texto": texto})

    for (a, mm), k in zip(periodo, chaves):
        real_tot, real_l = _realizado_mes(con, a, mm, k, nome_cat, ligacao)
        lanc_real.extend(real_l)
        for nome, v in _orcado_categorias(con, itens, a, mm, k, nome_cat).items():
            orc_cat.append({"mes": k, "categoria": nome, "orcado": v})
        if base == "previsto":
            tot, l = _previsto_mes(con, itens, nome_cartao, a, mm, k, nome_cat)
            lanc_prev.extend(l)
        else:
            tot = real_tot
        despesa = tot["consumo"] + tot["investimentos"] + tot["faturas"]
        resultado = tot["receita"] - despesa
        acumulado += resultado
        mensal.append({"mes": k, **tot, "despesa": despesa, "resultado": resultado, "acumulado": acumulado,
                       "poupanca_pct": poupanca_pct(tot["receita"], tot["consumo"], tot["faturas"])})
        if resultado < 0:
            alerta(k, f"Resultado negativo em {_rot(k)}: {_brl(resultado)}")

        # ---------------- cartões
        linha = {"mes": k, "cartoes": {}, "total": 0, "tipos": {"recorrente": 0, "parcelada": 0, "avulsa": 0}}
        for c in cartoes:
            cid = c["id"]
            orcado = m.orcado_cartao(con, cid, a, mm)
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
            # Previsto: o orçado do cartão. Realizado: a fatura real (sem fatura = 0).
            valor = orcado if base == "previsto" else (fatura or 0)
            lim = c["limite_cents"]
            uso = round(valor * 100 / lim, 1) if lim else None
            div = fatura is not None and soma_compras is not None and abs(fatura - soma_compras) > TOL_DIVERGENCIA
            acima = bool(lim) and valor > lim
            previa = f is not None and not m.fatura_fechada(f["fechamento"], hoje)
            linha["cartoes"][c["nome"]] = {
                "cartao_id": cid, "fatura": fatura, "compras": soma_compras, "orcado": orcado, "valor": valor,
                "limite": lim, "uso_pct": uso, "divergente": div, "acima_limite": acima, "previa": previa,
                "diferenca_orcado": None if fatura is None else fatura - orcado}
            linha["total"] += valor
            if div:
                alerta(k, f"{c['nome']} {_rot(k)}: compras {_brl(soma_compras)} × fatura {_brl(fatura)}", "cartao", c["nome"])
            if acima:
                alerta(k, f"{c['nome']} {_rot(k)}: {_brl(valor)} acima do limite {_brl(lim)}", "cartao", c["nome"])
            elif uso is not None and uso >= 90:
                alerta(k, f"{c['nome']} {_rot(k)}: fatura {_brl(valor)} usa {uso:.0f}% do limite {_brl(lim)}",
                       "cartao", c["nome"])
        tabela_cartoes.append(linha)

    def janela(rows):
        rec = sum(r["receita"] for r in rows)
        desp = sum(r["despesa"] for r in rows)
        cons = sum(r["consumo"] + r["faturas"] for r in rows)
        return {"meses": len(rows), "receita": rec, "despesa": desp, "resultado": rec - desp,
                "poupanca_pct": round((rec - cons) * 100 / rec, 1) if rec else None}

    # o KPI do mês é sempre o 1º mês escolhido, mesmo vazio (antes do filtro abaixo)
    kpi_mes = janela(mensal[:1])

    # Meses sem nenhum dado (tudo zero) não aparecem: nem na régua, nem nos gráficos, nem nas médias.
    def tem_dados(i):
        r, c = mensal[i], tabela_cartoes[i]
        # só o que a base mostra: no Previsto, fatura real de um mês fora do orçamento não conta
        return any(r[x] for x in ("receita", "consumo", "investimentos", "faturas")) or any(
            v["valor"] for v in c["cartoes"].values())
    manter = [i for i in range(len(chaves)) if tem_dados(i)] or list(range(len(chaves)))
    mensal = [mensal[i] for i in manter]
    tabela_cartoes = [tabela_cartoes[i] for i in manter]
    chaves = [chaves[i] for i in manter]
    validos = set(chaves)
    alertas = [a for a in alertas if a["mes"] is None or a["mes"] in validos]
    compras = [c for c in compras if c["mes"] in validos]

    lancamentos = lanc_prev if base == "previsto" else lanc_real  # previsto: itens, com a origem onde são pagos
    lancamentos = [x for x in lancamentos if x["mes"] in validos and not x.get("investimento")]  # ranking: sem investimentos
    realizado: dict[tuple, int] = {}
    for x in lanc_real:
        realizado[(x["mes"], x["categoria"])] = realizado.get((x["mes"], x["categoria"]), 0) + x["valor"]
    por_cat = {(x["mes"], x["categoria"]): x["orcado"] for x in orc_cat}
    categorias_orc = [{"mes": k, "categoria": c, "orcado": por_cat.get((k, c), 0), "realizado": realizado.get((k, c), 0)}
                      for k, c in sorted(set(por_cat) | set(realizado)) if k in validos]

    return {"base": base, "hoje": hoje.isoformat(),
            "periodo": {"inicio": chaves[0], "fim": chaves[-1], "meses": chaves},
            "kpis": {"mes": kpi_mes, "periodo": janela(mensal)},
            "mensal": mensal, "cartoes": [c["nome"] for c in cartoes],
            "tabela_cartoes": tabela_cartoes, "compras": compras, "alertas": alertas,
            "lancamentos": lancamentos, "categorias_orc": categorias_orc}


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
    aba(f"Mensal ({base})", ["Mês", "Receita", "Consumo (conta)", "Faturas", "Investimentos", "Despesa total",
                             "Resultado", "Acumulado", "Poupança %"],
        ((r["mes"], r["receita"] / 100, r["consumo"] / 100, r["faturas"] / 100, r["investimentos"] / 100,
          r["despesa"] / 100, r["resultado"] / 100, r["acumulado"] / 100, r["poupanca_pct"]) for r in dados["mensal"]),
        range(2, 9))
    aba("Lançamentos", ["Mês", "Data", "Descrição", "Categoria", "Origem", "Valor"],
        ((x["mes"], x["data"], x["descricao"], x["categoria"], x["origem"], x["valor"] / 100) for x in dados["lancamentos"]),
        (6,))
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
