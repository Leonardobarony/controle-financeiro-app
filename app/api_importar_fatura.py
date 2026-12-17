"""Rotas da fatura por cartão: importação de arquivo (CSV/XLSX) e lançamento à mão."""
from __future__ import annotations

import base64
import re
from datetime import date, datetime

from app import backup, fatura_modelo, faturas
from app import categorias as cats
from app import importar_fatura as imp
from app.api import ErroUsuario, rota
from app.api_orcamento import _int, _mes


def _arquivo(c: dict) -> tuple[str, bytes]:
    arq = c.get("arquivo") or {}
    try:
        return arq.get("nome") or "", base64.b64decode(arq.get("b64") or "")
    except ValueError:
        raise ErroUsuario("Arquivo inválido.")


def _tabela(c: dict) -> dict:
    nome, dados = _arquivo(c)
    try:
        return imp.ler_tabela(nome, dados, (c.get("mapa") or {}).get("aba") or c.get("aba"))
    except imp.ErroArquivo as e:
        raise ErroUsuario(str(e))


def _cartao(con, c):
    cartao = con.execute("SELECT * FROM cartoes WHERE id = ?", (_int(c.get("cartao_id"), "Cartão"),)).fetchone()
    if cartao is None:
        raise ErroUsuario("Escolha o cartão.")
    return cartao


def _mes_sugerido(cartao, hoje: date | None = None) -> tuple[int, int]:
    """A fatura que fechou por último (a que normalmente se importa)."""
    hoje = hoje or date.today()
    if not cartao["dia_fechamento"] or not cartao["dia_vencimento"]:
        return hoje.year, hoje.month
    a, m = faturas.mes_da_fatura(hoje, cartao["dia_fechamento"], cartao["dia_vencimento"])
    return (a - 1, 12) if m == 1 else (a, m - 1)


@rota("POST", "/api/fatura_import/ler")
def ler(con, params, c):
    cartao = _cartao(con, c)
    modelo = fatura_modelo.abrir_modelo(*_arquivo(c))
    if modelo:  # o modelo do app não precisa mapear colunas nem escolher o mês
        _manual(fatura_modelo.previa, con, cartao, modelo, set())
        outro = modelo["cartao"] if modelo["cartao"] != cartao["nome"] else None
        return {"modelo": True, "outro_cartao": outro}
    t = _tabela(c)
    ano, mes = _mes_sugerido(cartao)
    perfis = imp.perfis(con)
    ultimo = con.execute("SELECT valor FROM config WHERE chave = ?", (f"perfil_cartao:{cartao['id']}",)).fetchone()
    perfil = ultimo[0] if ultimo and ultimo[0] in perfis else None
    mapa = perfis[perfil] if perfil else imp.sugerir_mapa(t["cabecalho"])
    mapa = {k: (v if not str(k).startswith("col_") or v in t["cabecalho"] else None) for k, v in mapa.items()}
    return {"abas": t["abas"], "aba": t["aba"], "cabecalho": t["cabecalho"], "amostra": [[str(x) for x in l] for l in t["linhas"][:8]],
            "total_linhas": len(t["linhas"]), "mapa": mapa, "perfis": list(perfis), "perfil": perfil,
            "ano": ano, "mes": mes}


def _escolhas(c: dict) -> dict[int, str]:
    """{linha: categoria escolhida na prévia}. No JSON a chave chega como texto."""
    return {_int(k, "Linha"): str(v or "") for k, v in (c.get("categorias") or {}).items()}


def _processar(con, c, gravar: bool):
    cartao = _cartao(con, c)
    modelo = fatura_modelo.abrir_modelo(*_arquivo(c))
    incluir = {int(i) for i in c.get("incluir") or []}  # parecidas que a pessoa marcou
    if modelo:
        excluir = {int(i) for i in c.get("excluir") or []}
        atual = None
        if c.get("fatura_atual"):
            ano, _, mes = str(c["fatura_atual"]).partition("-")
            atual = _int(ano, "Ano"), _mes(mes)
        return _manual(fatura_modelo.confirmar if gravar else fatura_modelo.previa, con, cartao, modelo, excluir,
                       None, c.get("modo_fatura") or "fechamento", atual, incluir, _escolhas(c))
    t = _tabela(c)
    ano, mes = _int(c.get("ano"), "Ano"), _mes(c.get("mes"))
    try:
        linhas = imp.interpretar(t, c.get("mapa") or {}, ano, mes)
    except imp.ErroArquivo as e:
        raise ErroUsuario(str(e))
    excluir = {int(i) for i in c.get("excluir") or []}
    projetar = bool(c.get("projetar", True))
    if c.get("auto_excluir"):
        excluir |= {l["idx"] for l in linhas if l.get("sugerir_excluir")}
    if gravar:
        r = _manual(imp.confirmar, con, cartao["id"], ano, mes, linhas, excluir, projetar, incluir, _escolhas(c))
        nome = (c.get("salvar_perfil") or "").strip()
        if nome:
            imp.salvar_perfil(con, nome, c.get("mapa") or {})
            con.execute("INSERT INTO config (chave, valor) VALUES (?, ?) ON CONFLICT (chave) DO UPDATE SET valor = excluded.valor",
                        (f"perfil_cartao:{cartao['id']}", nome))
        return r
    return _manual(imp.previa, con, cartao["id"], ano, mes, linhas, excluir, projetar, incluir, _escolhas(c))


@rota("POST", "/api/fatura_import/previa")
def previa(con, params, c):
    return {**_processar(con, c, gravar=False), "categorias": cats.nomes(con)}


@rota("POST", "/api/fatura_import/confirmar")
def confirmar(con, params, c):
    return _processar(con, c, gravar=True)


def _manual(funcao, *args):
    try:
        return funcao(*args)
    except imp.ErroArquivo as e:
        raise ErroUsuario(str(e))


@rota("POST", "/api/fatura_modelo/baixar")
def baixar_modelo(con, params, c):
    from app.api_painel import _ULTIMA_EXPORTACAO
    nome = _cartao(con, c)["nome"]
    seguro = re.sub(r'[\\/:*?"<>|]', "-", nome)
    # com data e hora: baixar de novo não apaga um arquivo já preenchido
    destino = backup._pasta_saida() / f"Fatura {seguro} {datetime.now():%Y-%m-%d %H%M%S}.xlsx"
    try:
        fatura_modelo.gerar_modelo(nome, destino, cats.nomes(con))
    except OSError as e:
        raise ErroUsuario(f"Não consegui salvar o modelo: {e}")
    _ULTIMA_EXPORTACAO["pasta"] = str(destino.parent)
    return {"arquivo": str(destino)}


@rota("GET", "/api/fatura")
def ver_fatura(con, params, c):
    """Compras de uma fatura, por categoria: o clique no cartão do Controle Semanal."""
    p = params or {}
    return faturas.compras_da_fatura(con, _cartao(con, p)["id"], _int(p.get("ano"), "Ano"), _mes(p.get("mes")))


@rota("GET", "/api/compras/manual")
def manual(con, params, c):
    p = params or {}
    cartao = _cartao(con, p)
    ano, mes = (_int(p["ano"], "Ano"), _mes(p.get("mes"))) if p.get("ano") else _mes_sugerido(cartao)
    f = faturas.compras_da_fatura(con, cartao["id"], ano, mes)
    compras = sorted((x for g in f["categorias"] for x in g["compras"]), key=lambda x: (x["data"], x["id"]))
    for x in compras:
        # a despesa fixa sempre oferece "esta e as próximas": é como se encerra, até no último mês criado
        x["tem_seguintes"] = x["parcela"] == "fixa" or bool(imp.parcelas_seguintes(con, x))
    categorias = cats.nomes(con)
    return {"ano": ano, "mes": mes, "editavel": True, "compras": compras,
            "total": f["fatura"]["total_cents"] if f["fatura"] else 0, "categorias": categorias}


@rota("GET", "/api/compras/sugestao")
def sugestao(con, params, c):
    return {"categoria": imp.sugerir(con, (params or {}).get("descricao") or "")}


@rota("POST", "/api/compras/lancar")
def lancar(con, params, c):
    return _manual(imp.lancar_manual, con, _cartao(con, c), _int(c.get("ano"), "Ano"), _mes(c.get("mes")),
                   c.get("linhas") or [])


@rota("POST", "/api/compras/editar")
def editar(con, params, c):
    _manual(imp.editar_compra, con, _int(c.get("id"), "Compra"), c, bool(c.get("seguintes")))
    return {"ok": True}


@rota("POST", "/api/compras/excluir")
def excluir(con, params, c):
    _manual(imp.excluir_compra, con, _int(c.get("id"), "Compra"), bool(c.get("seguintes")))
    return {"ok": True}


@rota("GET", "/api/fatura_import/perfis")
def listar_perfis(con, params, c):
    return imp.perfis(con)
