"""Rotas de Estilo de vida e Início."""
from __future__ import annotations

from datetime import date

from app import painel
from app.api import ErroUsuario, rota
from app.api_orcamento import _int, _mes
from app.db import Transacao


@rota("GET", "/api/estilo")
def ver_estilo(con, params, c):
    p = params or {}
    hoje = date.today()
    return painel.estilo_de_vida(con, _int(p.get("ano") or hoje.year, "Ano"), _mes(p.get("mes") or hoje.month))


@rota("GET", "/api/ligacoes")
def ver_ligacoes(con, params, c):
    return painel.ligacoes(con)


@rota("POST", "/api/ligacoes/salvar")
def salvar_ligacoes(con, params, c):
    itens_ok = {r[0] for r in con.execute("SELECT id FROM itens WHERE grupo = 'estilo_vida'")}
    with Transacao(con):
        for x in (c or {}).get("ligacoes") or []:
            cat = (x.get("categoria") or "").strip()
            if not cat:
                continue
            item = x.get("item_id") or None
            if item is not None:
                item = int(item)
                if item not in itens_ok:
                    raise ErroUsuario("Escolha um item de Estilo de vida.")
            painel.salvar_ligacao(con, cat, item, bool(x.get("ignorar")))
    return painel.ligacoes(con)


@rota("GET", "/api/inicio")
def ver_inicio(con, params, c):
    return painel.inicio(con)


# ---------------------------------------------------------------- backup e exportação
@rota("POST", "/api/exportar")
def exportar(con, params, c):
    from app import backup
    arq = backup.exportar_excel(con)
    _ULTIMA_EXPORTACAO["pasta"] = str(arq.parent)
    return {"arquivo": str(arq)}


_ULTIMA_EXPORTACAO: dict = {}


@rota("GET", "/api/dados_info")
def dados_info(con, params, c):
    from app.caminhos import arquivo_banco, pasta_backups
    bks = sorted(pasta_backups().glob("controle_financeiro_????-??-??.db"))
    return {"banco": str(arquivo_banco()), "backups": str(pasta_backups()), "qtd_backups": len(bks),
            "ultimo_backup": bks[-1].name[20:30] if bks else None}


@rota("POST", "/api/abrir_pasta")
def abrir_pasta(con, params, c):
    """Abre no Explorer só pastas conhecidas do app (nunca um caminho vindo da página)."""
    import os
    from app.caminhos import pasta_backups, pasta_dados
    qual = (c or {}).get("qual")
    pastas = {"backups": pasta_backups(), "dados": pasta_dados()}
    if qual == "exportacao" and _ULTIMA_EXPORTACAO.get("pasta"):
        pastas["exportacao"] = _ULTIMA_EXPORTACAO["pasta"]
    if qual not in pastas:
        raise ErroUsuario("Pasta desconhecida.")
    os.startfile(str(pastas[qual]))  # noqa: S606 (só Windows)
    return {"ok": True}
