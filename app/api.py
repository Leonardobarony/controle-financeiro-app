"""Rotas da API JSON. Cada função recebe (con, params, corpo) e devolve algo serializável."""
from __future__ import annotations

import json
import sqlite3
import tempfile
from pathlib import Path

from app import backup
from app import importar_planilha as imp
from app import orcamento as orc
from app.db import FORMAS, GRUPOS, NOMES_GRUPOS, Transacao


class ErroUsuario(Exception):
    """Erro explicável ao usuário (vira HTTP 400 com a mensagem)."""


ROTAS: dict = {}
PUBLICAS: set = set()  # rotas que respondem sem ninguém ter entrado (e sem abrir o banco)


def rota(metodo: str, caminho: str, publica: bool = False):
    def reg(f):
        ROTAS[(metodo, caminho)] = f
        if publica:
            PUBLICAS.add((metodo, caminho))
        return f
    return reg


def _linhas(cur) -> list[dict]:
    return [dict(r) for r in cur.fetchall()]


def _dia(v, campo: str) -> int | None:
    if v in (None, ""):
        return None
    try:
        d = int(v)
    except (TypeError, ValueError):
        raise ErroUsuario(f"{campo}: informe um dia entre 1 e 31.")
    if not 1 <= d <= 31:
        raise ErroUsuario(f"{campo}: informe um dia entre 1 e 31.")
    return d


# ---------------------------------------------------------------- estado geral
@rota("GET", "/api/estado")
def estado(con, params, corpo):
    n_itens = con.execute("SELECT COUNT(*) FROM itens").fetchone()[0]
    anos = [r[0] for r in con.execute("SELECT DISTINCT ano FROM orcamento ORDER BY ano")]
    pendentes = con.execute(
        "SELECT COUNT(*) FROM itens WHERE ativo = 1 AND grupo != 'receitas' AND forma_pagamento IS NULL").fetchone()[0]
    return {"itens": n_itens, "anos": anos, "formas_pendentes": pendentes,
            "grupos": [{"codigo": g, "nome": NOMES_GRUPOS[g]} for g in GRUPOS]}


# ---------------------------------------------------------------- cartões
@rota("GET", "/api/cartoes")
def listar_cartoes(con, params, corpo):
    return _linhas(con.execute("SELECT * FROM cartoes ORDER BY ativo DESC, ordem, id"))


@rota("GET", "/api/cartoes/organizze")
def listar_cartoes_organizze(con, params, corpo):
    from app import faturas
    return faturas.cartoes_remotos(con)


@rota("POST", "/api/cartoes/salvar")
def salvar_cartao(con, params, c):
    nome = (c.get("nome") or "").strip()
    if not nome:
        raise ErroUsuario("Informe o nome do cartão.")
    fonte = c.get("fonte") or "organizze"
    if fonte not in ("organizze", "importacao"):
        raise ErroUsuario("Fonte inválida.")
    valores = (nome, _dia(c.get("dia_fechamento"), "Dia de fechamento"),
               _dia(c.get("dia_vencimento"), "Dia de vencimento"), fonte, 1 if c.get("ativo", True) else 0)
    lim_txt = c.get("limite")
    limite = None
    if lim_txt not in (None, ""):
        from app.dinheiro import para_centavos
        try:
            limite = para_centavos(lim_txt)
        except ValueError:
            raise ErroUsuario("Limite inválido. Ex.: 5.000,00")
    org = c.get("organizze_id")
    org = int(org) if org not in (None, "") else None
    try:
        with Transacao(con):
            if c.get("id"):
                antes = con.execute("SELECT organizze_id FROM cartoes WHERE id = ?", (int(c["id"]),)).fetchone()
                if org is None and antes is not None:
                    org = antes["organizze_id"]  # "automático"/lista vazia: mantém a ligação que já existe
                con.execute("UPDATE cartoes SET nome=?, dia_fechamento=?, dia_vencimento=?, fonte=?, ativo=?, "
                            "organizze_id=? WHERE id=?", (*valores, org, int(c["id"])))
                if "limite" in c:  # digitado: manual; vazio: volta a vir do Organizze
                    con.execute("UPDATE cartoes SET limite_cents = COALESCE(?, limite_cents), limite_manual = ? "
                                "WHERE id = ?", (limite, 1 if limite is not None else 0, int(c["id"])))
                if antes is not None and antes["organizze_id"] != org:
                    # vínculo trocado: as faturas antigas eram de outro cartão; voltam na próxima atualização
                    con.execute("DELETE FROM faturas WHERE cartao_id = ? AND fonte = 'organizze'", (int(c["id"]),))
                    con.execute("DELETE FROM config WHERE chave = 'organizze_ultima'")
            else:
                ordem = con.execute("SELECT COALESCE(MAX(ordem), -1) + 1 FROM cartoes").fetchone()[0]
                con.execute("INSERT INTO cartoes (nome, dia_fechamento, dia_vencimento, fonte, ativo, ordem, "
                            "limite_cents, limite_manual) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                            (*valores, ordem, limite, 1 if limite is not None else 0))
    except sqlite3.IntegrityError:
        raise ErroUsuario(f"Já existe um cartão chamado {nome!r}.")
    return listar_cartoes(con, None, None)


def _cartao_existente(con, valor) -> sqlite3.Row:
    try:
        cartao = con.execute("SELECT * FROM cartoes WHERE id = ?", (int(valor),)).fetchone()
    except (TypeError, ValueError):
        cartao = None
    if cartao is None:
        raise ErroUsuario("Cartão não encontrado.")
    return cartao


@rota("GET", "/api/cartoes/uso")
def uso_cartao(con, params, c):
    """O que está ligado ao cartão, para a confirmação de exclusão."""
    cartao = _cartao_existente(con, (params or {}).get("id"))
    cid = cartao["id"]
    itens = [r["nome"] for r in con.execute(
        "SELECT nome FROM itens WHERE cartao_id = ? OR valor_de_fatura_cartao_id = ?", (cid, cid))]
    contar = lambda tabela: con.execute(f"SELECT COUNT(*) FROM {tabela} WHERE cartao_id = ?", (cid,)).fetchone()[0]
    return {"nome": cartao["nome"], "itens": sorted(itens, key=orc.chave_item),
            "faturas": contar("faturas"), "compras": contar("compras")}


@rota("POST", "/api/cartoes/excluir")
def excluir_cartao(con, params, c):
    """Definitivo: leva junto faturas, compras e pagamentos do cartão. Item do orçamento que ainda
    usa o cartão bloqueia, para não ficar sem forma de pagamento sem a pessoa saber."""
    cid = _cartao_existente(con, c.get("id"))["id"]
    itens = uso_cartao(con, {"id": cid}, None)["itens"]
    if itens:
        raise ErroUsuario(f"Há itens do orçamento neste cartão: {', '.join(itens)}. "
                          "Troque a forma de pagamento deles antes de excluir.")
    backup.copiar_antes_de_excluir(con)
    with Transacao(con):
        con.execute("DELETE FROM cartoes WHERE id = ?", (cid,))  # faturas, compras e pagamentos saem em cascata
        con.execute("DELETE FROM config WHERE chave = ?", (f"perfil_cartao:{cid}",))
    return listar_cartoes(con, None, None)


# ---------------------------------------------------------------- importação da planilha
@rota("POST", "/api/importar/planilha")
def importar_planilha(con, params, corpo):
    dados = (corpo or {}).get("bytes") or b""
    if not dados:
        raise ErroUsuario("Escolha o arquivo .xlsx da planilha.")
    nome = Path((corpo or {}).get("nome") or "planilha.xlsx").name
    with tempfile.TemporaryDirectory() as tmp:
        arq = Path(tmp) / nome
        arq.write_bytes(dados)
        try:
            return imp.importar(con, arq)
        except imp.ErroImportacao as e:
            raise ErroUsuario(str(e))


@rota("POST", "/api/importar/planilha/previa")
def previa_planilha(con, params, corpo):
    """Lê a planilha e mostra o que a importação faria. Não grava nada."""
    dados = (corpo or {}).get("bytes") or b""
    if not dados:
        raise ErroUsuario("Escolha o arquivo .xlsx da planilha.")
    nome = Path((corpo or {}).get("nome") or "planilha.xlsx").name
    with tempfile.TemporaryDirectory() as tmp:
        arq = Path(tmp) / nome
        arq.write_bytes(dados)
        try:
            return imp.previa(con, arq)
        except imp.ErroImportacao as e:
            raise ErroUsuario(str(e))


@rota("GET", "/api/importacoes")
def importacoes_recentes(con, params, corpo):
    return backup.listar_importacoes()


def _voltar(con, corpo, acao):
    try:
        acao(con, str((corpo or {}).get("id") or ""))
    except ValueError as e:
        raise ErroUsuario(str(e))
    return backup.listar_importacoes()


@rota("POST", "/api/importacoes/desfazer")
def desfazer_importacao(con, params, corpo):
    return _voltar(con, corpo, backup.desfazer_importacao)


@rota("POST", "/api/importacoes/refazer")
def refazer_importacao(con, params, corpo):
    return _voltar(con, corpo, backup.refazer_importacao)


# ---------------------------------------------------------------- revisão (forma de pagamento)
@rota("GET", "/api/revisao")
def revisao(con, params, corpo):
    ult = con.execute("SELECT * FROM importacoes WHERE tipo = 'planilha' ORDER BY id DESC LIMIT 1").fetchone()
    relatorio = json.loads(ult["relatorio"]) if ult else None
    ano = relatorio["ano"] if relatorio else None
    cartoes = con.execute("SELECT * FROM cartoes WHERE ativo = 1 ORDER BY ordem, id").fetchall()
    itens = []
    for it in sorted(con.execute("SELECT * FROM itens ORDER BY id"),
                     key=lambda i: (GRUPOS.index(i["grupo"]), orc.chave_item(i["nome"]))):
        d = dict(it)
        d["grupo_nome"] = NOMES_GRUPOS[it["grupo"]]
        d["parcelas"] = _linhas(con.execute(
            "SELECT dia, valor_cents, percentual_bp FROM item_parcelas WHERE item_id = ? ORDER BY ordem", (it["id"],)))
        d["total_ano_cents"] = sum(orc.valores_do_ano(con, it, ano)) if ano else 0
        sf, sc = imp.sugestao_forma(it, cartoes)
        d["sugestao_forma"], d["sugestao_cartao_id"] = sf, sc
        itens.append(d)
    return {"relatorio": relatorio, "importado_em": ult["feito_em"] if ult else None,
            "itens": itens, "cartoes": [dict(c) for c in cartoes]}


@rota("POST", "/api/revisao/salvar")
def salvar_revisao(con, params, corpo):
    itens = (corpo or {}).get("itens") or []
    cartoes = {r[0] for r in con.execute("SELECT id FROM cartoes")}
    with Transacao(con):
        for x in itens:
            forma = x.get("forma") or None
            cartao = x.get("cartao_id") or None
            if forma is not None and forma not in FORMAS:
                raise ErroUsuario(f"Forma de pagamento inválida: {forma}")
            if forma == "cartao":
                if cartao is None or int(cartao) not in cartoes:
                    raise ErroUsuario("Escolha o cartão de cada item pago no cartão.")
                cartao = int(cartao)
            else:
                cartao = None
            con.execute("UPDATE itens SET forma_pagamento = ?, cartao_id = ? WHERE id = ?",
                        (forma, cartao, int(x["id"])))
        from app.orcamento import cartoes_com_dupla_contagem
        # só os cartões escolhidos nesta revisão (um conflito antigo de outro cartão não trava a tela)
        escolhidos = {int(x["cartao_id"]) for x in itens if x.get("forma") == "cartao" and x.get("cartao_id")}
        dupla = cartoes_com_dupla_contagem(con, escolhidos)
        if dupla:  # a exceção desfaz a transação inteira
            d = dupla[0]
            raise ErroUsuario(f"O cartão {d['cartao']} tem o item \"{d['item']}\" com o valor vindo da fatura "
                              f"inteira; \"{d['outro']}\" pago nesse cartão contaria duas vezes. "
                              f"Escolha outra forma de pagamento para ele.")
    return {"ok": True, "salvos": len(itens)}
