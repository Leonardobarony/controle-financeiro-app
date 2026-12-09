"""Rotas de Estilo de Vida e Início."""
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


@rota("POST", "/api/estilo/gasto")
def lancar_gasto(con, params, c):
    from app.api_orcamento import _centavos
    item = con.execute("SELECT * FROM itens WHERE id = ? AND grupo = 'estilo_vida'", (_int(c.get("item_id"), "Item"),)).fetchone()
    if item is None:
        raise ErroUsuario("Item de Estilo de Vida não encontrado.")
    semana = _int(c.get("semana"), "Semana")
    if not 1 <= semana <= 5:
        raise ErroUsuario("Semana inválida.")
    ano, mes = _int(c.get("ano"), "Ano"), _mes(c.get("mes"))
    with Transacao(con):
        painel.lancar_gasto(con, item["id"], ano, mes, semana, _centavos(c.get("valor"), "Gasto"))
    return painel.estilo_de_vida(con, ano, mes)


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
                    raise ErroUsuario("Escolha um item de Estilo de Vida.")
            painel.salvar_ligacao(con, cat, item, bool(x.get("ignorar")))
    return painel.ligacoes(con)


@rota("GET", "/api/inicio")
def ver_inicio(con, params, c):
    p = params or {}
    ano = _int(p["ano"], "Ano") if p.get("ano") else None
    mes = _mes(p["mes"]) if p.get("mes") else None
    return painel.inicio(con, ano=ano, mes=mes)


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
    from app import backup
    from app.caminhos import arquivo_banco, pasta_backups
    bks = sorted(pasta_backups().glob("controle_financeiro_????-??-??.db"))
    extra = backup.pasta_extra(con)
    existe, qtd = False, 0
    try:  # pasta offline (OneDrive, pendrive) não pode derrubar a tela
        existe = bool(extra and extra.is_dir())
        qtd = len(backup.listar_backups(extra)) if existe else 0
    except OSError:
        existe, qtd = False, 0
    return {"banco": str(arquivo_banco()), "backups": str(pasta_backups()), "qtd_backups": len(bks),
            "ultimo_backup": bks[-1].name[20:30] if bks else None,
            "extra": {"pasta": str(extra) if extra else None, "existe": existe,
                      "ultimo": backup._config(con, "backup_extra_ultimo"),
                      "manter": backup.MANTER_EXTRA,
                      "qtd": qtd}}


def _erro(f, *a, **k):
    try:
        return f(*a, **k)
    except ValueError as e:
        raise ErroUsuario(str(e))


@rota("POST", "/api/backup_extra/pasta")
def backup_extra_pasta(con, params, c):
    """Define (ou, com caminho vazio, desliga) a pasta extra e já grava uma cópia nela."""
    from app import backup
    _erro(backup.definir_pasta_extra, con, (c or {}).get("caminho"))
    return {"ok": True}


@rota("POST", "/api/backup_extra/agora")
def backup_extra_agora(con, params, c):
    from app import backup
    if backup.pasta_extra(con) is None:
        raise ErroUsuario("Escolha primeiro a pasta de backup extra.")
    _erro(backup.backup_extra, con, forcar=True)
    return {"ok": True}


@rota("POST", "/api/backup_extra/escolher")
def backup_extra_escolher(con, params, c):
    """Janela de escolher pasta (só na janela do app; no navegador, digite o caminho)."""
    try:
        import webview
        janelas = webview.windows
    except ImportError:
        janelas = []
    if not janelas:
        raise ErroUsuario("Escolher pasta só funciona na janela do app. Digite o caminho completo.")
    r = janelas[0].create_file_dialog(getattr(getattr(webview, "FileDialog", None), "FOLDER", None) or webview.FOLDER_DIALOG)
    return {"caminho": r[0] if r else None}


@rota("POST", "/api/restaurar/listar")
def restaurar_listar(con, params, c):
    from pathlib import Path
    from app import backup
    caminho = ((c or {}).get("pasta") or "").strip().strip('"')
    if not caminho or not Path(caminho).is_dir():
        raise ErroUsuario("Pasta não encontrada.")
    return backup.listar_backups(Path(caminho))


@rota("POST", "/api/restaurar")
def restaurar(con, params, c):
    from pathlib import Path
    from app import backup
    pasta, nome = Path(((c or {}).get("pasta") or "").strip().strip('"')), (c or {}).get("nome") or ""
    if not pasta.is_absolute() or not pasta.is_dir():
        raise ErroUsuario("Pasta não encontrada.")
    if not Path(nome).match("controle_financeiro_????-??-??.db") or Path(nome).name != nome:
        raise ErroUsuario("Backup inválido.")
    segura = _erro(backup.restaurar_backup, con, pasta / nome)
    return {"copia_de_seguranca": str(segura)}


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


# ---------------------------------------------------------------- Análises
@rota("GET", "/api/analises")
def ver_analises(con, params, c):
    from app import analises
    p = params or {}
    hoje = date.today()
    inicio = p.get("inicio") or f"{hoje.year:04d}-{hoje.month:02d}"
    if len(inicio) != 7 or inicio[4] != "-":
        raise ErroUsuario("Início inválido (AAAA-MM).")
    n = _int(p.get("meses") or 13, "Meses")
    if not 1 <= n <= 36:
        raise ErroUsuario("Escolha de 1 a 36 meses.")
    try:
        return analises.calcular(con, inicio, n, p.get("base") or "previsto")
    except ValueError as e:
        raise ErroUsuario(str(e))


@rota("POST", "/api/analises/exportar")
def exportar_analises(con, params, c):
    from datetime import datetime
    from app import analises, backup
    dados = ver_analises(con, {k: str(v) for k, v in (c or {}).items() if v is not None}, None)
    destino = backup._pasta_saida() / f"Análises {dados['periodo']['inicio']} a {dados['periodo']['fim']} {datetime.now():%Y-%m-%d %H%M}.xlsx"
    analises.exportar_excel(dados, destino)
    _ULTIMA_EXPORTACAO["pasta"] = str(destino.parent)
    return {"arquivo": str(destino)}


# ---------------------------------------------------------------- modelo de planilha (Exportar planilha)
@rota("POST", "/api/exportar_modelo")
def exportar_modelo(con, params, c):
    from datetime import datetime
    from app import backup, modelo_planilha
    c = c or {}
    ano = _int(c.get("ano") or date.today().year, "Ano")
    vazio = bool(c.get("vazio"))
    nome = f"Modelo de orçamento {ano}.xlsx" if vazio else f"Orçamento {ano} para editar {datetime.now():%Y-%m-%d %H%M}.xlsx"
    destino = modelo_planilha.exportar(con, ano, vazio, backup._pasta_saida() / nome)
    _ULTIMA_EXPORTACAO["pasta"] = str(destino.parent)
    return {"arquivo": str(destino)}
