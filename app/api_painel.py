"""Rotas de Estilo de Vida e Início."""
from __future__ import annotations

import re
from datetime import date

from app import investimentos as inv
from app import painel, parcelas
from app.api import ErroUsuario, rota
from app.api_orcamento import _centavos, _int, _mes


@rota("GET", "/api/estilo")
def ver_estilo(con, params, c):
    p = params or {}
    hoje = date.today()
    return painel.estilo_de_vida(con, _int(p.get("ano") or hoje.year, "Ano"), _mes(p.get("mes") or hoje.month))


@rota("GET", "/api/inicio")
def ver_inicio(con, params, c):
    p = params or {}
    ano = _int(p["ano"], "Ano") if p.get("ano") else None
    mes = _mes(p["mes"]) if p.get("mes") else None
    return painel.inicio(con, ano=ano, mes=mes)


@rota("GET", "/api/investimentos")
def investimentos(con, params, c):
    return {"itens": inv.listar(con)}


def _meses(periodo, unidade) -> int:
    n = _int(periodo, "Período")
    meses = n * 12 if unidade == "anos" else n
    if not 1 <= meses <= inv.MAX_MESES:
        raise ErroUsuario("O período vai de 1 mês a 50 anos.")
    return meses


@rota("GET", "/api/investimentos/comparar")
def comparar_investimentos(con, params, c):
    meses = _meses((params or {}).get("periodo"), (params or {}).get("unidade"))
    try:
        r = inv.comparar(con, meses)
    except ValueError as e:
        raise ErroUsuario(str(e))
    return {**r, "repetido": r["repetido"] and {"ano": r["repetido"][0], "mes": r["repetido"][1]}}


@rota("POST", "/api/investimentos/simular")
def simular_investimento(con, params, c):
    """{origem: "livre" | "todos" | id do item, inicial, mensal, taxa, tipo, periodo, unidade}."""
    meses = _meses(c.get("periodo"), c.get("unidade"))
    inicial = _centavos(c.get("inicial") or "0", "Valor inicial")
    origem = str(c.get("origem") or "livre")
    item_id = None if origem in ("livre", "todos") else _int(origem, "Item")
    calendario, repetido = [], None
    try:
        if origem == "livre":
            aportes = [_centavos(c.get("mensal") or "0", "Valor mensal")] * meses
        else:
            calendario, repetido = inv.aportes_do_orcamento(con, item_id, meses)
            aportes = [v for _, _, v in calendario]
        if inicial < 0 or min(aportes) < 0:
            raise ValueError("Os valores não podem ser negativos.")
        taxa, tipo = str(c.get("taxa") or ""), c.get("tipo") or "anual"
        r = inv.simular(inicial, aportes, taxa, tipo)
    except ValueError as e:
        raise ErroUsuario(str(e))
    for linha, (ano, mes, _) in zip(r["linhas"], calendario):
        linha.update(ano=ano, mes=mes)
    if item_id is not None:
        inv.guardar_taxa(con, item_id, taxa.strip(), tipo)
    return {**r, "repetido": repetido and {"ano": repetido[0], "mes": repetido[1]}}


@rota("POST", "/api/investimentos/meta")
def salvar_meta(con, params, c):
    """{id, meta, prazo "AAAA-MM", saldo, taxa, tipo}. Meta vazia apaga a meta e o prazo."""
    prazo = str(c.get("prazo") or "") or None
    if prazo and not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", prazo):
        raise ErroUsuario("Prazo: informe mês e ano.")
    try:
        inv.salvar_meta(con, _int(c.get("id"), "Item"), _centavos(c.get("meta") or "0", "Meta"), prazo,
                        _centavos(c.get("saldo") or "0", "Já guardado"), str(c.get("taxa") or "").strip(),
                        c.get("tipo") or "anual")
    except ValueError as e:
        raise ErroUsuario(str(e))
    return {"ok": True}


@rota("GET", "/api/parcelas")
def ver_parcelas(con, params, c):
    cartao = (params or {}).get("cartao")
    return parcelas.resumo(con, cartao_id=_int(cartao, "Cartão") if cartao else None)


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
    if not 1 <= n <= 48:
        raise ErroUsuario("Escolha de 1 a 48 meses.")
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
