"""Modelo padrão de planilha de orçamento: exportar (vazio ou com o orçamento atual) e as regras
para ler as colunas extras na importação (cartões, vencimento, parcelas, forma de pagamento...).

O modelo tem as abas "Leia-me", "Cartões" e "Orçamento_AAAA" (mesmo formato da planilha original,
com colunas extras depois de Dez). Importa pela tela Importar planilha.
"""
from __future__ import annotations

import re
import sqlite3
from datetime import date, datetime
from pathlib import Path

from app import categorias
from app import orcamento as orc
from app.db import GRUPOS, NOMES_GRUPOS
from app.dinheiro import formatar, para_centavos
from app.texto import normalizar

MESES = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
MESES_TXT = {m.lower(): i + 1 for i, m in enumerate(MESES)}
SECOES = {"receitas": "RECEITAS", "essencial": "ESSENCIAL", "estilo_vida": "ESTILO DE VIDA", "investimentos": "INVESTIMENTOS"}

# colunas extras: título no modelo -> chave
EXTRAS = [
    ("Dia de vencimento", "dia"),
    ("Parcelas no mês", "parcelas"),
    ("Forma de pagamento", "forma"),
    ("Cartão", "cartao"),
    ("Forma de recebimento", "recebimento"),
    ("Aparece no Controle Semanal", "aparece"),
    ("Início (mês/ano)", "inicio"),
    ("Fim (mês/ano)", "fim"),
    ("Ativo", "ativo"),
    ("Desativado a partir de (mês/ano)", "desativado_de"),
    ("Categoria", "categoria"),
]
FORMAS_TXT = {"boleto": "boleto", "pix": "pix", "debito": "debito", "cartao": "cartao", "cartao de credito": "cartao"}
FORMAS_ROT = {"boleto": "Boleto", "pix": "Pix", "debito": "Débito", "cartao": "Cartão"}
RECEB_TXT = {"pix": "pix", "transferencia": "transferencia", "ted": "transferencia", "deposito": "deposito",
             "dinheiro": "dinheiro", "outro": "outro"}
RECEB_ROT = {"pix": "Pix", "transferencia": "Transferência", "deposito": "Depósito", "dinheiro": "Dinheiro", "outro": "Outro"}


def chave_extra(cabecalho: object) -> str | None:
    n = normalizar(cabecalho)
    for titulo, chave in EXTRAS:
        t = normalizar(titulo)
        if n == t or n.startswith(t.split(" (")[0]):
            return chave
    return None


# ---------------------------------------------------------------- leitura das colunas extras
class ErroCampo(ValueError):
    pass


def ler_dia(v) -> int | None:
    if v in (None, ""):
        return None
    try:
        d = int(float(str(v).replace(",", ".")))
    except ValueError:
        raise ErroCampo(f"dia inválido: {v!r}")
    if not 1 <= d <= 31:
        raise ErroCampo(f"dia inválido: {v!r}")
    return d


def ler_parcelas(v) -> list[tuple[int, int | None, int | None]]:
    """'5: 650; 20: restante' ou '5: 50%; 20: restante' -> [(dia, centavos|None, bp|None)]."""
    if v in (None, ""):
        return []
    partes = [p.strip() for p in re.split(r"[;\n]", str(v)) if p.strip()]
    saida = []
    for p in partes:
        m = re.fullmatch(r"(?:dia\s*)?(\d{1,2})\s*[:=\-]\s*(.+)", p, re.I)
        if not m:
            raise ErroCampo(f"parcela inválida: {p!r} (use dia: valor, ex.: 5: 650)")
        dia = ler_dia(m.group(1))
        txt = m.group(2).strip()
        if normalizar(txt) in ("restante", "resto", "o restante"):
            saida.append((dia, None, None))
        elif txt.endswith("%"):
            pct = float(txt[:-1].replace(",", "."))
            if not 0 < pct <= 100:
                raise ErroCampo(f"percentual inválido: {p!r}")
            saida.append((dia, None, int(round(pct * 100))))
        else:
            try:
                saida.append((dia, para_centavos(txt), None))
            except ValueError:
                raise ErroCampo(f"valor inválido na parcela {p!r}")
    if sum(1 for _, v_, p_ in saida if v_ is None and p_ is None) > 1:
        raise ErroCampo("só uma parcela pode ser o restante")
    return saida


def ler_mes_ano(v) -> str | None:
    r = _ler_mes_ano(v)
    if r is not None and not 1 <= int(r[5:7]) <= 12:
        raise ErroCampo(f"mês/ano inválido: {v!r} (use 2027-03 ou 03/2027)")
    return r


def _ler_mes_ano(v) -> str | None:
    if v in (None, ""):
        return None
    if isinstance(v, (datetime, date)):
        return f"{v.year:04d}-{v.month:02d}"
    t = normalizar(v)
    m = re.fullmatch(r"(\d{4})-(\d{1,2})(?:-\d{1,2})?", t)
    if m:
        return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}"
    m = re.fullmatch(r"(\d{1,2})/(\d{4})", t)
    if m:
        return f"{int(m.group(2)):04d}-{int(m.group(1)):02d}"
    m = re.fullmatch(r"([a-z]{3})[a-z]*\s*[/ -]\s*(\d{4})", t)
    if m and m.group(1) in MESES_TXT:
        return f"{int(m.group(2)):04d}-{MESES_TXT[m.group(1)]:02d}"
    raise ErroCampo(f"mês/ano inválido: {v!r} (use 2027-03 ou 03/2027)")


def ler_sim_nao(v) -> int | None:
    if v in (None, ""):
        return None
    n = normalizar(v)
    if n in ("sim", "s", "yes", "1", "true", "verdadeiro"):
        return 1
    if n in ("nao", "n", "no", "0", "false", "falso"):
        return 0
    raise ErroCampo(f"use Sim ou Não: {v!r}")


def aplicar_extras(con: sqlite3.Connection, item_id: int, grupo: str, extras: dict, rel: dict, nome: str) -> None:
    """Grava as colunas extras do modelo no item. Célula vazia = não muda nada."""
    def aviso(txt):
        rel["avisos"].append(f"{nome}: {txt}")

    try:
        dia = ler_dia(extras.get("dia"))
        if dia is not None:
            con.execute("UPDATE itens SET dia_vencimento = ? WHERE id = ?", (dia, item_id))
    except ErroCampo as e:
        aviso(str(e))
    if extras.get("parcelas") not in (None, ""):
        try:
            ps = ler_parcelas(extras["parcelas"])
            con.execute("DELETE FROM item_parcelas WHERE item_id = ?", (item_id,))
            if len(ps) > 1:
                for i, (d, v, p) in enumerate(ps):
                    con.execute("INSERT INTO item_parcelas (item_id, ordem, dia, valor_cents, percentual_bp) "
                                "VALUES (?, ?, ?, ?, ?)", (item_id, i, d, v, p))
            if ps:
                con.execute("UPDATE itens SET dia_vencimento = ? WHERE id = ?", (ps[0][0], item_id))
        except ErroCampo as e:
            aviso(str(e))
    if grupo == "receitas":
        r = extras.get("recebimento")
        if r not in (None, ""):
            codigo = RECEB_TXT.get(normalizar(r))
            if codigo:
                con.execute("UPDATE itens SET forma_recebimento = ? WHERE id = ?", (codigo, item_id))
            else:
                aviso(f"forma de recebimento desconhecida: {r!r}")
    else:
        f = extras.get("forma")
        if f not in (None, ""):
            codigo = FORMAS_TXT.get(normalizar(f))
            if codigo is None:
                aviso(f"forma de pagamento desconhecida: {f!r} (use Boleto, Pix, Débito ou Cartão)")
            elif codigo == "cartao":
                nome_c = extras.get("cartao")
                c = None
                if nome_c not in (None, ""):
                    c = next((x for x in con.execute("SELECT * FROM cartoes")
                              if normalizar(x["nome"]) == normalizar(nome_c)), None)
                it = con.execute("SELECT * FROM itens WHERE id = ?", (item_id,)).fetchone()
                periodo = orc.periodo_que_soma(it)  # o que não soma não conta duas vezes
                fat = [] if c is None or periodo is None else orc.conflitos_fatura(
                    con, c["id"], item_id, *periodo, e_fatura=it["valor_de_fatura_cartao_id"] == c["id"])
                if c is None:
                    aviso(f"forma Cartão sem um cartão cadastrado válido ({nome_c!r}); forma não alterada")
                elif fat:
                    aviso(f"cartão {c['nome']} já tem o valor da fatura inteira em \"{fat[0]}\"; "
                          f"pagar este item nele contaria duas vezes; forma não alterada")
                else:
                    con.execute("UPDATE itens SET forma_pagamento = 'cartao', cartao_id = ? WHERE id = ?", (c["id"], item_id))
            else:
                con.execute("UPDATE itens SET forma_pagamento = ?, cartao_id = NULL WHERE id = ?", (codigo, item_id))
    cat = extras.get("categoria")
    if cat not in (None, ""):
        try:
            nome_cat = " ".join(str(cat).split())
            achada = next((x for x in con.execute("SELECT id, nome FROM categorias")
                           if normalizar(x["nome"]) == normalizar(nome_cat)), None)
            cat_id = achada["id"] if achada else categorias.criar(con, nome_cat)  # categoria nova na planilha
            con.execute("UPDATE itens SET categoria_id = ? WHERE id = ?", (cat_id, item_id))
        except ValueError as e:
            aviso(f"categoria: {e}")
    try:
        ap = ler_sim_nao(extras.get("aparece"))
        if ap is not None:
            con.execute("UPDATE itens SET aparece_semanal = ? WHERE id = ?", (ap, item_id))
    except ErroCampo as e:
        aviso(str(e))
    for campo in ("inicio", "fim"):
        try:
            v = ler_mes_ano(extras.get(campo))
            if v is not None:
                con.execute(f"UPDATE itens SET {campo} = ? WHERE id = ?", (v, item_id))
        except ErroCampo as e:
            aviso(str(e))
    try:
        _aplicar_situacao(con, item_id, extras)
    except ErroCampo as e:
        aviso(str(e))


def _aplicar_situacao(con: sqlite3.Connection, item_id: int, extras: dict) -> None:
    """Colunas Ativo e "Desativado a partir de". Qualquer problema deixa o item como estava."""
    ativo = ler_sim_nao(extras.get("ativo"))
    if ativo is None:
        return
    it = con.execute("SELECT * FROM itens WHERE id = ?", (item_id,)).fetchone()
    if ativo == 0:
        desde = ler_mes_ano(extras.get("desativado_de")) or it["desativado_de"]
        if desde and it["inicio"] and desde < it["inicio"]:
            raise ErroCampo("a desativação não pode ser antes do início; o item não foi desativado")
        con.execute("UPDATE itens SET ativo = 0, desativado_de = ? WHERE id = ?", (desde, item_id))
        return
    if not it["ativo"] and it["forma_pagamento"] == "cartao":
        outros = orc.conflitos_fatura(con, it["cartao_id"], item_id, it["inicio"], it["fim"],
                                      e_fatura=it["valor_de_fatura_cartao_id"] == it["cartao_id"])
        if outros:
            raise ErroCampo(f"reativar contaria duas vezes com \"{outros[0]}\" no cartão; o item continua desativado")
    con.execute("UPDATE itens SET ativo = 1, desativado_de = NULL WHERE id = ?", (item_id,))


def importar_cartoes(con: sqlite3.Connection, wb, rel: dict) -> None:
    """Aba 'Cartões' do modelo: cria ou atualiza os cartões pelo nome."""
    ws = next((w for w in wb.worksheets if normalizar(w.title).startswith("cartoes")), None)
    if ws is None:
        return
    cab = {}
    for c in next(ws.iter_rows(min_row=1, max_row=1)):
        n = normalizar(c.value)
        if n.startswith("nome"):
            cab["nome"] = c.column
        elif "fechamento" in n:
            cab["fech"] = c.column
        elif "vencimento" in n:
            cab["venc"] = c.column
        elif n.startswith("fonte"):
            cab["fonte"] = c.column
        elif n.startswith("limite"):
            cab["limite"] = c.column
    if "nome" not in cab:
        rel["avisos"].append("Aba Cartões sem a coluna Nome: ignorada.")
        return
    existentes = {normalizar(r["nome"]): r for r in con.execute("SELECT * FROM cartoes")}
    for row in ws.iter_rows(min_row=2):
        def val(k):
            return row[cab[k] - 1].value if k in cab and cab[k] - 1 < len(row) else None
        nome = str(val("nome") or "").strip()
        if not nome:
            continue
        try:
            fech, venc = ler_dia(val("fech")), ler_dia(val("venc"))
        except ErroCampo as e:
            rel["avisos"].append(f"Cartão {nome}: {e}")
            fech = venc = None
        fonte = "importacao" if normalizar(val("fonte")).startswith("import") else "organizze"
        limite = None
        if val("limite") not in (None, ""):
            try:
                limite = para_centavos(val("limite"))
            except ValueError:
                rel["avisos"].append(f"Cartão {nome}: limite inválido")
        atual = existentes.get(normalizar(nome))
        if atual is None:
            ordem = con.execute("SELECT COALESCE(MAX(ordem), -1) + 1 FROM cartoes").fetchone()[0]
            con.execute("INSERT INTO cartoes (nome, dia_fechamento, dia_vencimento, fonte, ordem, limite_cents, limite_manual) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?)", (nome, fech, venc, fonte, ordem, limite, 1 if limite else 0))
            rel["cartoes_criados"].append(nome)
        else:
            con.execute("UPDATE cartoes SET dia_fechamento = COALESCE(?, dia_fechamento), "
                        "dia_vencimento = COALESCE(?, dia_vencimento), fonte = ?, "
                        "limite_cents = COALESCE(?, limite_cents), limite_manual = CASE WHEN ? IS NULL THEN limite_manual ELSE 1 END "
                        "WHERE id = ?", (fech, venc, fonte, limite, limite, atual["id"]))
            rel.setdefault("cartoes_atualizados", []).append(nome)


# ---------------------------------------------------------------- exportação
def _texto_parcelas(parcelas: list[dict]) -> str:
    partes = []
    for p in parcelas:
        if p["valor_cents"] is not None:
            v = formatar(p["valor_cents"], simbolo=False)
        elif p["percentual_bp"] is not None:
            v = f"{p['percentual_bp'] / 100:g}%".replace(".", ",")
        else:
            v = "restante"
        partes.append(f"{p['dia']}: {v}")
    return "; ".join(partes)


def exportar(con: sqlite3.Connection, ano: int, vazio: bool, destino: Path) -> Path:
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation

    wb = openpyxl.Workbook()
    negrito = Font(bold=True)
    faixa = PatternFill("solid", fgColor="E6EFE9")
    cab_fill = PatternFill("solid", fgColor="1F7A5A")
    branco = Font(bold=True, color="FFFFFF")

    # ---- Leia-me
    ws = wb.active
    ws.title = "Leia-me"
    linhas = [
        ("COMO PREENCHER ESTA PLANILHA", True),
        ("", False),
        ("1. Aba Cartões: uma linha por cartão de crédito (nome, dia de fechamento, dia de vencimento, fonte e limite).", False),
        ("   Fonte: Organizze (as faturas vêm do Organizze) ou Importação (você importa o arquivo da fatura).", False),
        (f"2. Aba Orçamento_{ano}: um item por linha, dentro da seção certa (RECEITAS, ESSENCIAL, ESTILO DE VIDA, INVESTIMENTOS).", False),
        ("   Não apague as linhas das seções nem a linha de cabeçalho com os meses. Pode inserir linhas novas dentro de cada seção.", False),
        ("   Jan a Dez: o valor do item em cada mês (ex.: 1500 ou 1.500,00). Pode usar conta, ex.: =1200+300.", False),
        ("   Dia de vencimento: dia do mês em que a conta vence ou a receita cai (1 a 31).", False),
        ("   Parcelas no mês: quando o valor é dividido em datas. Ex.: 5: 650; 20: restante   ou   5: 50%; 20: restante", False),
        ("   Forma de pagamento: Boleto, Pix, Débito ou Cartão. Se for Cartão, escolha o cartão na coluna Cartão.", False),
        ("      Item pago no cartão entra no ORÇADO do cartão e não vira conta separada no Controle Semanal.", False),
        ("   Forma de recebimento (só receitas): Pix, Transferência, Depósito, Dinheiro ou Outro.", False),
        ("   Aparece no Controle Semanal: Sim (padrão) ou Não.", False),
        ("   Categoria: o tema do item (ex.: Mercado). Se a categoria ainda não existe no app, ela é criada na importação.", False),
        ("   Início e Fim: mês/ano em que o item começa e termina (ex.: 03/2027). Vazio = sem limite.", False),
        ("   Ativo: Não = item desativado (aparece em cinza e não soma). Desativado a partir de: o primeiro mês que deixa de somar (vazio = não soma em nenhum).", False),
        ("   O ano do orçamento é o das datas do cabeçalho dos meses (jan/AAAA a dez/AAAA). Para fazer o ano seguinte,", False),
        ("   crie o ano no app (Orçamento anual > Criar ano seguinte) e exporte de novo. Não basta renomear a aba nem o título.", False),
        ("3. Salve e importe no app: menu Importar planilha > escolher o arquivo > Importar.", False),
        ("   Importar de novo não duplica: itens com o mesmo nome no mesmo grupo são atualizados. Célula vazia nas colunas extras não muda nada.", False),
    ]
    for t, b in linhas:
        ws.append([t])
        if b:
            ws.cell(ws.max_row, 1).font = Font(bold=True, size=14)
    ws.column_dimensions["A"].width = 130

    # ---- Cartões
    wc = wb.create_sheet("Cartões")
    wc.append(["Nome", "Dia de fechamento", "Dia de vencimento", "Fonte (Organizze ou Importação)", "Limite (R$)"])
    for c in wc[1]:
        c.font, c.fill = branco, cab_fill
    if not vazio:
        for r in con.execute("SELECT * FROM cartoes WHERE ativo = 1 ORDER BY ordem, id"):
            wc.append([r["nome"], r["dia_fechamento"], r["dia_vencimento"],
                       "Importação" if r["fonte"] == "importacao" else "Organizze",
                       (r["limite_cents"] / 100) if r["limite_cents"] else None])
    dv_fonte = DataValidation(type="list", formula1='"Organizze,Importação"', allow_blank=True)
    wc.add_data_validation(dv_fonte)
    dv_fonte.add("D2:D60")
    for col, w in zip("ABCDE", (32, 18, 18, 30, 16)):
        wc.column_dimensions[col].width = w
    for (cel,) in wc.iter_rows(min_row=2, max_row=60, min_col=5, max_col=5):
        cel.number_format = "#,##0.00"

    # ---- Orçamento
    wo = wb.create_sheet(f"Orçamento_{ano}")
    wo["A1"] = f"PLANILHA DE ORÇAMENTOS - {ano}"
    wo["A1"].font = Font(bold=True, size=14)
    cab = ["Item"] + [datetime(ano, m, 1) for m in range(1, 13)] + [t for t, _ in EXTRAS]
    wo.append([])
    wo.append(cab)
    for c in wo[3]:
        c.font, c.fill = branco, cab_fill
        c.alignment = Alignment(wrap_text=True, vertical="center")
    for j in range(2, 14):
        wo.cell(3, j).number_format = "mmm/yyyy"
    itens = [] if vazio else orc.itens_do_ano(con, ano)
    cartoes = {r["id"]: r["nome"] for r in con.execute("SELECT id, nome FROM cartoes")}
    nomes_cat = {r["id"]: r["nome"] for r in con.execute("SELECT id, nome FROM categorias")}
    for g in GRUPOS:
        wo.append([SECOES[g]])
        for c in wo[wo.max_row]:
            c.font, c.fill = negrito, faixa
        do_grupo = [i for i in itens if i["grupo"] == g]
        for it in do_grupo:
            if it["grupo"] == "receitas":
                forma, cartao, receb = None, None, RECEB_ROT.get(it["forma_recebimento"])
            else:
                forma, receb = FORMAS_ROT.get(it["forma_pagamento"]), None
                cartao = cartoes.get(it["cartao_id"]) if it["forma_pagamento"] == "cartao" else None
            wo.append([it["nome"]] + [v / 100 if v else None for v in it["valores"]] + [
                None if it["parcelas"] else it["dia_vencimento"],
                _texto_parcelas(it["parcelas"]) if it["parcelas"] else None,
                forma, cartao, receb, "Sim" if it["aparece_semanal"] else "Não",
                it["inicio"], it["fim"], "Sim" if it["ativo"] else "Não",
                None if it["ativo"] else it["desativado_de"],
                nomes_cat.get(it["categoria_id"])])
        for _ in range(3 if do_grupo else 8):  # linhas livres para preencher
            wo.append([])
        wo.append([])
    ultima = wo.max_row
    for row in wo.iter_rows(min_row=4, max_row=ultima, min_col=2, max_col=13):
        for c in row:
            c.number_format = "#,##0.00"
    col = {chave: 14 + i for i, (_, chave) in enumerate(EXTRAS)}
    letra = {k: get_column_letter(v) for k, v in col.items()}
    validacoes = [
        ("forma", '"Boleto,Pix,Débito,Cartão"'),
        ("cartao", "='Cartões'!$A$2:$A$60"),
        ("recebimento", '"Pix,Transferência,Depósito,Dinheiro,Outro"'),
        ("aparece", '"Sim,Não"'),
        ("ativo", '"Sim,Não"'),
    ]
    for chave, formula in validacoes:
        dv = DataValidation(type="list", formula1=formula, allow_blank=True)
        wo.add_data_validation(dv)
        dv.add(f"{letra[chave]}4:{letra[chave]}{ultima + 60}")
    wo.column_dimensions["A"].width = 34
    for j in range(2, 14):
        wo.column_dimensions[get_column_letter(j)].width = 11
    for k, w in (("dia", 12), ("parcelas", 26), ("forma", 18), ("cartao", 24), ("recebimento", 18),
                 ("aparece", 16), ("inicio", 14), ("fim", 14), ("ativo", 8), ("desativado_de", 24), ("categoria", 22)):
        wo.column_dimensions[letra[k]].width = w
    wo.row_dimensions[3].height = 32
    wo.freeze_panes = "B4"
    wb.active = wb.index(wo)
    wb.save(destino)
    return destino
