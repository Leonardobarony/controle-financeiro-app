"""Importação inicial da planilha "Controle Financeiro" (.xlsx).

Lê a aba Orçamento_AAAA (itens, grupos, 12 meses) e a aba Controle Semanal
(dias de vencimento e divisão em parcelas). Pode ser rodada de novo: itens já
importados (mesmo grupo + nome) são atualizados, não duplicados, e a forma de
pagamento escolhida na revisão é mantida.

Uso: python -m app.importar_planilha CAMINHO.xlsx [--cartoes "Cartão A;Cartão B"]
"""
from __future__ import annotations

import argparse
import ast
import json
import operator
import re
import sqlite3
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import openpyxl

from app import orcamento
from app.backup import importacao_reversivel
from app.db import GRUPOS, NOMES_GRUPOS, conectar
from app.dinheiro import formatar, para_centavos
from app.modelo_planilha import aplicar_extras, chave_extra, importar_cartoes
from app.texto import normalizar, palavras

ROTULO_GRUPO = {normalizar(v): k for k, v in NOMES_GRUPOS.items()}
MESES_ABREV = {"jan": 1, "fev": 2, "mar": 3, "abr": 4, "mai": 5, "jun": 6,
               "jul": 7, "ago": 8, "set": 9, "out": 10, "nov": 11, "dez": 12}


class ErroImportacao(Exception):
    pass


# ---------------------------------------------------------------- fórmulas
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}


def avaliar_formula(formula: str) -> Decimal | None:
    """Avalia fórmulas só com números e + - * / ( ), ex.: '=2132.34+225.6'.
    Devolve None se houver referência a célula ou função (aí vale o valor salvo pelo Excel)."""
    expr = formula.lstrip("=").strip()
    try:
        arvore = ast.parse(expr, mode="eval")
    except SyntaxError:
        return None

    def ev(n: ast.AST) -> Decimal:
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            return Decimal(repr(n.value))
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            v = ev(n.operand)
            return -v if isinstance(n.op, ast.USub) else v
        raise ValueError("expressão não suportada")

    try:
        return ev(arvore)
    except (ValueError, ArithmeticError):
        return None


# ---------------------------------------------------------------- leitura
@dataclass
class ItemLido:
    grupo: str
    nome: str
    linha: int
    valores: dict[int, int] = field(default_factory=dict)  # mês -> centavos
    extras: dict[str, object] = field(default_factory=dict)  # colunas do modelo padrão (vencimento, forma...)


@dataclass
class LinhaSemanal:
    grupo_rotulo: str
    descricao: str
    valor_cents: int
    dia: int | None
    linha: int


def _valor_celula(formula_val, cache_val, ref: str, rel: dict) -> int | None:
    if formula_val is None or (isinstance(formula_val, str) and not formula_val.strip()):
        return None
    if isinstance(formula_val, (int, float)) and not isinstance(formula_val, bool):
        return para_centavos(formula_val)
    if isinstance(formula_val, str) and formula_val.startswith("="):
        d = avaliar_formula(formula_val)
        if d is None and isinstance(cache_val, (int, float)) and not isinstance(cache_val, bool):
            d = Decimal(repr(cache_val))
        if d is None:
            rel["avisos"].append(f"{ref}: fórmula {formula_val} sem valor calculado; ficou R$ 0,00.")
            return 0
        cents = para_centavos(d)
        rel["formulas"].append(f"{ref}: {formula_val} = {formatar(cents)}")
        return cents
    try:
        return para_centavos(str(formula_val))
    except ValueError:
        rel["avisos"].append(f"{ref}: texto {formula_val!r} não é valor; ignorado.")
        return None


def _achar_aba(wb, *prefixos: str):
    for ws in wb.worksheets:
        n = normalizar(ws.title)
        if any(n.startswith(p) for p in prefixos):
            return ws
    return None


def ler_orcamento(wb_f, wb_v, rel: dict) -> tuple[int, list[ItemLido]]:
    ws = _achar_aba(wb_f, "orcamento")
    if ws is None:
        raise ErroImportacao("Não achei a aba de orçamento (nome começando com 'Orçamento').")
    wsv = wb_v[ws.title]

    # Linha de cabeçalho: a primeira com pelo menos 6 datas.
    cab_linha, col_mes, ano, col_extra = None, {}, None, {}
    for row in ws.iter_rows(min_row=1, max_row=30):
        datas = {c.column: c.value for c in row if isinstance(c.value, (datetime, date))}
        if len(datas) >= 6:
            cab_linha = row[0].row
            col_mes = {col: d.month for col, d in datas.items()}
            col_extra = {c.column: k for c in row if isinstance(c.value, str) and (k := chave_extra(c.value))}
            anos = [d.year for d in datas.values()]
            ano = max(set(anos), key=anos.count)
            break
    if cab_linha is None:
        raise ErroImportacao("Não achei a linha com os meses (jan a dez, como datas) na aba de orçamento.")
    rel["aba_orcamento"] = ws.title

    itens: list[ItemLido] = []
    grupo = None
    for row in ws.iter_rows(min_row=cab_linha + 1):
        rotulo = row[0].value
        if rotulo is None or not str(rotulo).strip():
            continue
        rotulo = str(rotulo).strip()
        n = normalizar(rotulo)
        tem_valor = any(c.value is not None and c.column in col_mes for c in row[1:])
        if rotulo.isupper() and (n in ROTULO_GRUPO or not tem_valor or n.startswith(("sobra", "total"))):
            # cabeçalho de seção (RECEITAS, ESSENCIAL...) ou fim (SOBRA MENSAL); "IPVA" com valores é item
            grupo = ROTULO_GRUPO.get(n)
            continue
        if grupo is None:
            continue
        if n in ROTULO_GRUPO or "/receita" in n or n.startswith(("total", "sobra")):
            continue  # linhas de soma e de percentual
        item = ItemLido(grupo=grupo, nome=rotulo, linha=row[0].row)
        for c in row[1:]:
            if c.value is None:
                continue
            ref = f"{ws.title}!{c.coordinate}"
            if c.column in col_extra:
                cache = wsv[c.coordinate].value
                item.extras[col_extra[c.column]] = cache if isinstance(c.value, str) and c.value.startswith("=") else c.value
                continue
            if c.column not in col_mes:
                rel["avisos"].append(f"{ref}: valor {c.value!r} fora das colunas de meses ({rotulo}); ignorado.")
                continue
            v = _valor_celula(c.value, wsv[c.coordinate].value, ref, rel)
            if v is not None:
                item.valores[col_mes[c.column]] = v
        itens.append(item)
    if not itens:
        raise ErroImportacao("A aba de orçamento não tem itens nas seções RECEITAS/ESSENCIAL/ESTILO DE VIDA/INVESTIMENTOS.")
    return ano, itens


def ler_semanal(wb_f, wb_v, rel: dict) -> tuple[int | None, list[LinhaSemanal]]:
    ws = _achar_aba(wb_f, "controle semanal")
    if ws is None:
        rel["avisos"].append("Aba 'Controle Semanal' não encontrada: itens ficam sem dia de vencimento.")
        return None, []
    wsv = wb_v[ws.title]
    rel["aba_semanal"] = ws.title

    mes_ref = None
    cab = None
    for row in ws.iter_rows(min_row=1, max_row=15):
        for c in row:
            if isinstance(c.value, str) and mes_ref is None:
                m = re.search(r"\b(jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez)\s*/?\s*(\d{2})\b",
                              normalizar(c.value))
                if m:
                    mes_ref = MESES_ABREV[m.group(1)]
        nomes = {normalizar(c.value): c.column for c in row if isinstance(c.value, str)}
        if "descricao" in nomes and "vencimento" in nomes:
            cab = (row[0].row, nomes)
            break
    if cab is None:
        rel["avisos"].append("Aba 'Controle Semanal' sem cabeçalho Descrição/Vencimento: ignorada.")
        return mes_ref, []
    linha_cab, nomes = cab
    col_desc, col_venc = nomes["descricao"], nomes["vencimento"]
    col_valor = nomes.get("valor", col_desc + 1)

    linhas: list[LinhaSemanal] = []
    for row in ws.iter_rows(min_row=linha_cab + 1):
        g = row[0].value
        if g is None or not str(g).strip():
            if linhas:
                break  # fim do bloco de contas
            continue
        if normalizar(g) == "total":
            break
        desc = row[col_desc - 1].value
        if desc is None:
            continue
        cel_v = row[col_valor - 1]
        valor = _valor_celula(cel_v.value, wsv[cel_v.coordinate].value, f"{ws.title}!{cel_v.coordinate}", rel) or 0
        dia = row[col_venc - 1].value
        try:
            dia = int(dia) if dia is not None else None
            if dia is not None and not 1 <= dia <= 31:
                dia = None
        except (TypeError, ValueError):
            dia = None
        linhas.append(LinhaSemanal(str(g).strip(), str(desc).strip(), valor, dia, row[0].row))
    return mes_ref, linhas


# ---------------------------------------------------------------- gravação
def _casar(nome: str, candidatos: list[sqlite3.Row]) -> sqlite3.Row | None:
    alvo = normalizar(nome)
    for c in candidatos:
        if normalizar(c["nome"]) == alvo:
            return c
    contem = [c for c in candidatos if alvo and (alvo in normalizar(c["nome"]) or normalizar(c["nome"]) in alvo)]
    return contem[0] if len(contem) == 1 else None


def casar_cartao(texto: str, cartoes: list[sqlite3.Row]) -> sqlite3.Row | None:
    p = palavras(texto) - {"cartao", "de", "credito", "fatura"}
    melhores = sorted(((len(p & palavras(c["nome"])), c) for c in cartoes), key=lambda x: -x[0])
    if melhores and melhores[0][0] > 0 and (len(melhores) == 1 or melhores[0][0] > melhores[1][0]):
        return melhores[0][1]
    return None


def importar(con: sqlite3.Connection, caminho: Path | str, cartoes_iniciais: list[str] | None = None) -> dict:
    caminho = Path(caminho)
    if not caminho.exists():
        raise ErroImportacao(f"Arquivo não encontrado: {caminho}")
    rel: dict = {"arquivo": caminho.name, "avisos": [], "formulas": [], "criados": [], "atualizados": [],
                 "vencimentos": [], "sem_vencimento": [], "nao_encontrados": [], "diferencas": [],
                 "cartoes_criados": [], "cartoes_semanal": []}
    try:
        wb_f = openpyxl.load_workbook(caminho, data_only=False)
        wb_v = openpyxl.load_workbook(caminho, data_only=True)
    except Exception as e:  # arquivo corrompido, não é xlsx...
        raise ErroImportacao(f"Não consegui abrir a planilha: {e}") from e
    ano, itens = ler_orcamento(wb_f, wb_v, rel)
    mes_ref, linhas = ler_semanal(wb_f, wb_v, rel)
    if any(it.extras for it in itens):  # modelo padrão: vencimentos vêm das colunas extras
        rel["avisos"] = [a for a in rel["avisos"] if "Controle Semanal" not in a]
    rel["ano"] = ano
    rel["mes_semanal"] = mes_ref

    with importacao_reversivel(con, caminho.name, ano) as copia:
        for i, nome in enumerate(cartoes_iniciais or []):
            nome = nome.strip()
            if nome and not con.execute("SELECT 1 FROM cartoes WHERE nome = ?", (nome,)).fetchone():
                con.execute("INSERT INTO cartoes (nome, ordem, fonte) VALUES (?, ?, 'importacao')", (nome, i))
                rel["cartoes_criados"].append(nome)

        importar_cartoes(con, wb_v, rel)  # aba "Cartões" do modelo padrão (se existir)

        # Itens e valores mensais
        ordem_grupo: dict[str, int] = {}
        # Item novo só ganha Início se já há orçamento de um ano anterior, onde ele não deve aparecer.
        inicio_novo = (f"{ano}-01" if con.execute("SELECT 1 FROM orcamento WHERE ano < ?", (ano,)).fetchone()
                       else None)
        for it in itens:
            existentes = con.execute("SELECT * FROM itens WHERE grupo = ?", (it.grupo,)).fetchall()
            atual = next((e for e in existentes if normalizar(e["nome"]) == normalizar(it.nome)), None)
            ordem = ordem_grupo.get(it.grupo, 0)
            ordem_grupo[it.grupo] = ordem + 1
            if atual is None:
                cur = con.execute("INSERT INTO itens (nome, grupo, ordem, origem, inicio) "
                                  "VALUES (?, ?, ?, 'planilha', ?)", (it.nome, it.grupo, ordem, inicio_novo))
                item_id = cur.lastrowid
                rel["criados"].append(it.nome)
            else:
                item_id = atual["id"]
                rel["atualizados"].append(it.nome)
            ligado = atual is not None and atual["valor_de_fatura_cartao_id"] is not None
            if ligado:
                rel["avisos"].append(f"{it.nome}: valores ignorados, vêm da fatura do cartão.")
            for mes in range(1, 13):  # no item ligado, só garante o mês no ano (o digitado não muda)
                con.execute(
                    "INSERT INTO orcamento (item_id, ano, mes, valor_cents) VALUES (?, ?, ?, ?) ON CONFLICT "
                    "(item_id, ano, mes) DO " + ("NOTHING" if ligado else "UPDATE SET valor_cents = excluded.valor_cents"),
                    (item_id, ano, mes, 0 if ligado else it.valores.get(mes, 0)))
            if it.extras:
                aplicar_extras(con, item_id, it.grupo, it.extras, rel, it.nome)
            if atual is None and not (it.extras or {}).get("inicio"):  # o Fim da planilha vem antes do padrão
                con.execute("UPDATE itens SET inicio = NULL WHERE id = ? AND fim < inicio", (item_id,))
            gravado = con.execute("SELECT inicio, fim, ativo, desativado_de FROM itens WHERE id = ?", (item_id,)).fetchone()
            if not ligado and any(it.valores.values()) and not orcamento.item_vale_no_ano(gravado, ano):
                rel["avisos"].append(
                    f"{it.nome}: o período do item não inclui {ano}, então os valores não aparecem nesse ano.")

        # Vencimentos e parcelas (aba Controle Semanal)
        todos = con.execute("SELECT * FROM itens").fetchall()
        cartoes = con.execute("SELECT * FROM cartoes").fetchall()
        por_item: dict[int, list[LinhaSemanal]] = {}
        for ln in linhas:
            rot = normalizar(ln.grupo_rotulo)
            if rot.startswith("cartao"):
                c = casar_cartao(ln.descricao, cartoes)
                rel["cartoes_semanal"].append(
                    f"{ln.descricao} (dia {ln.dia}) -> " + (c["nome"] if c else "nenhum cartão cadastrado parecido"))
                if c is not None and ln.dia and c["dia_vencimento"] is None:
                    con.execute("UPDATE cartoes SET dia_vencimento = ? WHERE id = ?", (ln.dia, c["id"]))
                continue
            if rot.startswith("receb"):
                alvo = _casar(ln.descricao, [t for t in todos if t["grupo"] == "receitas"])
            else:
                grupo = ROTULO_GRUPO.get(rot)
                base = re.sub(r"_(\d{1,2})$", "", ln.descricao).strip()
                cands = [t for t in todos if t["grupo"] == grupo]
                alvo = _casar(base, cands) or next((t for t in todos if normalizar(t["nome"]) == normalizar(base)), None)
            if alvo is None:
                rel["nao_encontrados"].append(f"{ln.grupo_rotulo} · {ln.descricao}")
                continue
            por_item.setdefault(alvo["id"], []).append(ln)

        valores_ref = {}
        if mes_ref:
            valores_ref = {r["item_id"]: r["valor_cents"] for r in con.execute(
                "SELECT item_id, valor_cents FROM orcamento WHERE ano = ? AND mes = ?", (ano, mes_ref))}

        nomes = {t["id"]: t["nome"] for t in todos}
        ligados = {t["id"] for t in todos if t["valor_de_fatura_cartao_id"] is not None}
        for item_id, lns in por_item.items():
            lns = sorted(lns, key=lambda x: (x.dia or 99, x.linha))
            dias = [x.dia for x in lns if x.dia]
            con.execute("DELETE FROM item_parcelas WHERE item_id = ?", (item_id,))
            if not dias:
                continue
            con.execute("UPDATE itens SET dia_vencimento = ? WHERE id = ?", (dias[0], item_id))
            if len(lns) > 1:
                for ordem, x in enumerate(lns):
                    ultimo = ordem == len(lns) - 1
                    con.execute("INSERT INTO item_parcelas (item_id, ordem, dia, valor_cents) VALUES (?, ?, ?, ?)",
                                (item_id, ordem, x.dia or dias[-1], None if ultimo else abs(x.valor_cents)))
                partes = " + ".join(f"{formatar(abs(x.valor_cents))} no dia {x.dia}" for x in lns[:-1])
                rel["vencimentos"].append(f"{nomes[item_id]}: {partes} + restante no dia {lns[-1].dia}")
            else:
                rel["vencimentos"].append(f"{nomes[item_id]}: dia {dias[0]}")
            soma = sum(abs(x.valor_cents) for x in lns)
            orc = valores_ref.get(item_id)
            if mes_ref and item_id not in ligados and orc is not None and soma and soma != orc:
                rel["diferencas"].append(
                    f"{nomes[item_id]}: {formatar(soma)} na aba semanal × {formatar(orc)} no orçamento "
                    f"de {mes_ref:02d}/{ano} (vale o orçamento)")

        for t in con.execute("SELECT * FROM itens WHERE dia_vencimento IS NULL ORDER BY grupo, ordem"):
            rel["sem_vencimento"].append(f"{NOMES_GRUPOS[t['grupo']]} · {t['nome']}")

        rel["resumo"] = resumo(con, ano)
        con.execute("INSERT INTO importacoes (tipo, arquivo, relatorio) VALUES ('planilha', ?, ?)",
                    (caminho.name, json.dumps(rel, ensure_ascii=False)))
    if "aviso" in copia:
        rel["avisos"].append(copia["aviso"])
        rel["sem_desfazer"] = copia["aviso"]
    return rel


def resumo(con: sqlite3.Connection, ano: int) -> dict:
    out = {}
    for g in GRUPOS:
        itens = con.execute("SELECT * FROM itens WHERE grupo = ?", (g,)).fetchall()
        total = sum(sum(orcamento.valores_do_ano(con, i, ano)) for i in itens)
        out[g] = {"itens": len(itens), "total_ano_cents": total, "total_ano": formatar(total)}
    return out


def _anos_no_texto(texto: object) -> set[int]:
    return {int(x) for x in re.findall(r"(?<!\d)(20\d\d)(?!\d)", str(texto or ""))}


def previa(con: sqlite3.Connection, caminho: Path | str) -> dict:
    """O que a importação faria, sem gravar nada: ano de destino, conferência do ano com a aba e o
    título, resumo por grupo (antes × depois), lista de alterações e alertas."""
    caminho = Path(caminho)
    rel: dict = {"avisos": [], "formulas": []}
    try:
        wb_f = openpyxl.load_workbook(caminho, data_only=False)
        wb_v = openpyxl.load_workbook(caminho, data_only=True)
    except Exception as e:
        raise ErroImportacao(f"Não consegui abrir a planilha: {e}") from e
    ano, itens = ler_orcamento(wb_f, wb_v, rel)
    ws = _achar_aba(wb_f, "orcamento")
    titulo = ws["A1"].value
    anos_texto = {"aba": sorted(_anos_no_texto(ws.title)), "titulo": sorted(_anos_no_texto(titulo))}
    divergente = sorted((set(anos_texto["aba"]) | set(anos_texto["titulo"])) - {ano})
    existe = con.execute("SELECT 1 FROM orcamento WHERE ano = ? LIMIT 1", (ano,)).fetchone() is not None

    cartoes_app = {normalizar(r["nome"]) for r in con.execute("SELECT nome FROM cartoes")}
    ws_c = next((w for w in wb_v.worksheets if normalizar(w.title).startswith("cartoes")), None)
    if ws_c is not None:
        cartoes_app |= {normalizar(r[0].value) for r in ws_c.iter_rows(min_row=2) if r and r[0].value}

    alertas: list[str] = []
    bloqueios: list[str] = []
    grupos = {g: {"nome": NOMES_GRUPOS[g], "novos": 0, "alterados": 0, "iguais": 0, "so_no_app": 0,
                  "antes_cents": 0, "depois_cents": 0} for g in GRUPOS}
    alteracoes: list[dict] = []
    vistos: dict[tuple, int] = {}
    tem_anterior = con.execute("SELECT 1 FROM orcamento WHERE ano < ?", (ano,)).fetchone() is not None
    casados: set[int] = set()
    for it in itens:
        chave = (it.grupo, normalizar(it.nome))
        vistos[chave] = vistos.get(chave, 0) + 1
        if vistos[chave] == 2:
            bloqueios.append(f"“{it.nome}” aparece mais de uma vez em {NOMES_GRUPOS[it.grupo]} na planilha. "
                             "Junte ou renomeie as linhas e envie de novo.")
        cands = [e for e in con.execute("SELECT * FROM itens WHERE grupo = ?", (it.grupo,))
                 if normalizar(e["nome"]) == chave[1]]
        if len(cands) > 1 and vistos[chave] == 1:
            bloqueios.append(f"Há {len(cands)} itens chamados “{it.nome}” em {NOMES_GRUPOS[it.grupo]} no app: "
                             "não dá para saber qual atualizar. Exclua ou renomeie o repetido em Orçamento anual.")
        novos = [it.valores.get(m, 0) for m in range(1, 13)]
        g = grupos[it.grupo]
        nome_cartao = (it.extras or {}).get("cartao")
        if nome_cartao and normalizar(nome_cartao) not in cartoes_app:
            alertas.append(f"{it.nome}: o cartão “{nome_cartao}” não existe no app nem na aba Cartões da planilha.")
        if not cands:
            g["novos"] += 1
            g["depois_cents"] += sum(novos)
            alteracoes.append({"item": it.nome, "grupo": NOMES_GRUPOS[it.grupo], "tipo": "novo",
                               "detalhe": f"total do ano {formatar(sum(novos))}"})
            continue
        atual = cands[0]
        casados.add(atual["id"])
        vale = orcamento.item_vale_no_ano(atual, ano) if existe else True
        if atual["valor_de_fatura_cartao_id"] is not None:  # os valores vêm da fatura: a planilha não muda
            g["iguais"] += 1
            continue
        antes = orcamento.valores_do_ano(con, atual, ano)
        g["antes_cents"] += sum(antes) if vale else 0
        g["depois_cents"] += sum(novos) if vale else 0
        if any(novos) and not vale:
            alertas.append(f"{it.nome}: o período do item não inclui {ano}, então os valores não vão aparecer nesse ano.")
        dif = [m for m in range(12) if antes[m] != novos[m]]
        if dif:
            g["alterados"] += 1
            nomes_m = ", ".join(f"{list(MESES_ABREV)[m]}: {formatar(antes[m])} → {formatar(novos[m])}" for m in dif[:6])
            alteracoes.append({"item": it.nome, "grupo": NOMES_GRUPOS[it.grupo], "tipo": "alterado",
                               "detalhe": nomes_m + (f" e mais {len(dif) - 6} {"mês" if len(dif) - 6 == 1 else "meses"}" if len(dif) > 6 else "")})
        else:
            g["iguais"] += 1
    # itens do app que valem no ano e não vieram na planilha: ficam como estão
    for e in con.execute("SELECT * FROM itens"):
        if e["id"] in casados or not orcamento.item_vale_no_ano(e, ano):
            continue
        g = grupos[e["grupo"]]
        g["so_no_app"] += 1
        g["antes_cents"] += sum(orcamento.valores_do_ano(con, e, ano))
        g["depois_cents"] += sum(orcamento.valores_do_ano(con, e, ano))
    for g in grupos.values():
        g["antes"], g["depois"] = formatar(g["antes_cents"]), formatar(g["depois_cents"])
    def sobra(chave):
        return grupos["receitas"][chave] - sum(grupos[x][chave] for x in GRUPOS if x != "receitas")
    return {"arquivo": caminho.name, "ano": ano, "ano_existe": existe, "anos_aba_titulo": anos_texto,
            "divergente": divergente, "aba": ws.title, "titulo": str(titulo or ""),
            "grupos": [{"codigo": k, **v} for k, v in grupos.items()],
            "sobra_antes_cents": sobra("antes_cents"), "sobra_depois_cents": sobra("depois_cents"),
            "alteracoes": alteracoes, "alertas": alertas + rel["avisos"], "bloqueios": bloqueios,
            "ano_anterior_existe": tem_anterior}


def sugestao_forma(item: sqlite3.Row | dict, cartoes: list) -> tuple[str | None, int | None]:
    """Sugestão para a tela de revisão (só pré-preenche; quem decide é o usuário)."""
    if item["grupo"] == "receitas":
        return None, None
    if "cartao" in palavras(item["nome"]) and cartoes:
        c = casar_cartao(item["nome"], cartoes) or cartoes[0]
        return "cartao", c["id"]
    if item["grupo"] == "estilo_vida" and item["dia_vencimento"] is None and cartoes:
        return "cartao", cartoes[0]["id"]
    return "boleto", None


def imprimir(rel: dict) -> None:
    print(f"Importado: {rel['arquivo']} (orçamento {rel['ano']})")
    for g, r in rel["resumo"].items():
        print(f"  {NOMES_GRUPOS[g]:<15} {r['itens']:>3} itens  {r['total_ano']:>16} no ano")
    print(f"  Itens novos: {len(rel['criados'])} · atualizados: {len(rel['atualizados'])}")
    for chave, titulo in (("cartoes_criados", "Cartões criados"), ("formulas", "Fórmulas convertidas"),
                          ("vencimentos", "Vencimentos"), ("sem_vencimento", "Sem vencimento"),
                          ("cartoes_semanal", "Linhas de cartão na aba semanal"),
                          ("nao_encontrados", "Linhas da aba semanal sem item"),
                          ("diferencas", "Diferenças"), ("avisos", "Avisos")):
        if rel.get(chave):
            print(f"\n{titulo}:")
            for x in rel[chave]:
                print("  -", x)


def main() -> None:
    ap = argparse.ArgumentParser(description="Importa a planilha Controle Financeiro para o banco local.")
    ap.add_argument("arquivo")
    ap.add_argument("--cartoes", default="", help="nomes dos cartões iniciais separados por ';'")
    a = ap.parse_args()
    con = conectar()
    try:
        rel = importar(con, a.arquivo, [c for c in a.cartoes.split(";") if c.strip()])
    except ErroImportacao as e:
        raise SystemExit(f"Erro: {e}")
    imprimir(rel)


if __name__ == "__main__":
    main()
