"""Rotas da importação de fatura (CSV/XLSX) por cartão."""
from __future__ import annotations

import base64
from datetime import date

from app import faturas
from app import importar_fatura as imp
from app.api import ErroUsuario, rota
from app.api_orcamento import _int, _mes


def _tabela(c: dict) -> dict:
    arq = c.get("arquivo") or {}
    try:
        dados = base64.b64decode(arq.get("b64") or "")
    except ValueError:
        raise ErroUsuario("Arquivo inválido.")
    try:
        return imp.ler_tabela(arq.get("nome") or "", dados, (c.get("mapa") or {}).get("aba") or c.get("aba"))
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
    t = _tabela(c)
    cartao = _cartao(con, c)
    ano, mes = _mes_sugerido(cartao)
    perfis = imp.perfis(con)
    ultimo = con.execute("SELECT valor FROM config WHERE chave = ?", (f"perfil_cartao:{cartao['id']}",)).fetchone()
    perfil = ultimo[0] if ultimo and ultimo[0] in perfis else None
    mapa = perfis[perfil] if perfil else imp.sugerir_mapa(t["cabecalho"])
    mapa = {k: (v if not str(k).startswith("col_") or v in t["cabecalho"] else None) for k, v in mapa.items()}
    return {"abas": t["abas"], "aba": t["aba"], "cabecalho": t["cabecalho"], "amostra": [[str(x) for x in l] for l in t["linhas"][:8]],
            "total_linhas": len(t["linhas"]), "mapa": mapa, "perfis": list(perfis), "perfil": perfil,
            "ano": ano, "mes": mes}


def _processar(con, c, gravar: bool):
    t = _tabela(c)
    cartao = _cartao(con, c)
    ano, mes = _int(c.get("ano"), "Ano"), _mes(c.get("mes"))
    try:
        linhas = imp.interpretar(t, c.get("mapa") or {}, ano, mes)
    except imp.ErroArquivo as e:
        raise ErroUsuario(str(e))
    excluir = {int(i) for i in c.get("excluir") or []}
    if c.get("auto_excluir"):
        excluir |= {l["idx"] for l in linhas if l.get("sugerir_excluir")}
    if gravar:
        r = imp.confirmar(con, cartao["id"], ano, mes, linhas, excluir)
        nome = (c.get("salvar_perfil") or "").strip()
        if nome:
            imp.salvar_perfil(con, nome, c.get("mapa") or {})
            con.execute("INSERT INTO config (chave, valor) VALUES (?, ?) ON CONFLICT (chave) DO UPDATE SET valor = excluded.valor",
                        (f"perfil_cartao:{cartao['id']}", nome))
        return r
    return imp.previa(con, cartao["id"], ano, mes, linhas, excluir)


@rota("POST", "/api/fatura_import/previa")
def previa(con, params, c):
    return _processar(con, c, gravar=False)


@rota("POST", "/api/fatura_import/confirmar")
def confirmar(con, params, c):
    return _processar(con, c, gravar=True)


@rota("GET", "/api/fatura_import/perfis")
def listar_perfis(con, params, c):
    return imp.perfis(con)
