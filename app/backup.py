"""Backup diário do banco (mantém os 30 últimos), cópias antes de importar (Desfazer) e Excel."""
from __future__ import annotations

import json
import os
import sqlite3
import traceback
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path

from app.caminhos import arquivo_banco, pasta_backups, pasta_dados
from app.db import MIGRACOES, NOMES_GRUPOS, Transacao, migrar
from app import orcamento as orc

MANTER = 30
MANTER_IMPORTACOES = 5
MANTER_EXTRA = 7
CHAVE_EXTRA = "pasta_backup_extra"
PADRAO_BACKUP = "controle_financeiro_????-??-??.db"


def backup_diario(con: sqlite3.Connection, pasta: Path | None = None, hoje: date | None = None) -> Path | None:
    """Cria controle_financeiro_AAAA-MM-DD.db se ainda não existe o de hoje. Apaga os mais antigos que 30."""
    pasta = pasta or pasta_backups()
    pasta.mkdir(parents=True, exist_ok=True)
    hoje = hoje or date.today()
    alvo = pasta / f"controle_financeiro_{hoje.isoformat()}.db"
    criado = None
    if not alvo.exists():
        _copiar(con, alvo)
        criado = alvo
    antigos = sorted(pasta.glob("controle_financeiro_????-??-??.db"))
    for p in antigos[:-MANTER]:
        p.unlink(missing_ok=True)
    return criado


def _copiar(con: sqlite3.Connection, alvo: Path) -> None:
    """Cópia consistente do banco aberto. Só aparece com o nome final quando está completa."""
    tmp = alvo.with_name(alvo.name + ".tmp")
    destino = sqlite3.connect(str(tmp))
    try:
        con.backup(destino)
    finally:
        destino.close()
    os.replace(tmp, alvo)


# ---------------------------------------------------------------- cópias das importações (Desfazer)
# Para cada importação: <id>.db (banco de antes), <id>.json (dados da lista) e, depois de desfeita,
# <id>.refazer (banco de antes de desfazer). Ficam fora do banco para sobreviver à restauração.
def pasta_importacoes() -> Path:
    p = pasta_backups() / "importacoes"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _agora() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _gravar_registro(ident: str, dados: dict) -> None:
    alvo = pasta_importacoes() / f"{ident}.json"
    tmp = alvo.with_name(alvo.name + ".tmp")
    tmp.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, alvo)


def _apagar(*arquivos: Path) -> None:
    """Limpeza: arquivo em uso (antivírus, sincronização) fica para depois, sem derrubar nada."""
    for p in arquivos:
        try:
            p.unlink(missing_ok=True)
        except OSError:
            traceback.print_exc()


def _apagar_importacao(ident: str) -> None:
    pasta = pasta_importacoes()
    _apagar(*(pasta / f"{ident}{s}" for s in (".json", ".db", ".refazer")))


@contextmanager
def importacao_reversivel(con: sqlite3.Connection, arquivo: str, ano: int):
    """Abre a transação da importação e copia o banco de antes. A cópia é feita já com a gravação
    bloqueada: nada de outra parte do app entra entre a cópia e a importação. Se a importação falhar,
    a cópia é descartada. Entrega um dict que, na saída, ganha "aviso" se não der para desfazer."""
    situacao: dict = {}
    ident = f"importacao_{datetime.now():%Y%m%d-%H%M%S-%f}"
    copia = pasta_importacoes() / f"{ident}.db"
    try:
        with Transacao(con):
            leitura = sqlite3.connect(con.execute("PRAGMA database_list").fetchone()["file"])
            try:
                _copiar(leitura, copia)  # outra conexão: lê o que já está gravado
            finally:
                leitura.close()
            yield situacao
    except BaseException:
        _apagar(copia)
        raise
    # daqui em diante a importação já está gravada: nenhuma falha pode virar erro dela
    anteriores = listar_importacoes()
    try:
        _gravar_registro(ident, {"feito_em": _agora(), "arquivo": arquivo, "ano": ano, "desfeita": False})
    except OSError:
        traceback.print_exc()
        _apagar(copia)
        situacao["aviso"] = ("A planilha foi importada, mas a cópia de segurança não pôde ser registrada: "
                             "não vai ser possível desfazer esta importação.")
        return
    # depois de importar de novo, as desfeitas não podem mais ser refeitas: saem para não ocupar vaga
    for r in anteriores:
        if r["desfeita"]:
            _apagar_importacao(r["id"])
    for r in listar_importacoes()[MANTER_IMPORTACOES:]:
        _apagar_importacao(r["id"])


def _ler_registro(p: Path) -> dict | None:
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        d["feito_em"], d["arquivo"], d["ano"], d["desfeita"]
    except (OSError, ValueError, KeyError, TypeError):
        traceback.print_exc()
        return None
    return {"id": p.stem, **d}


def listar_importacoes() -> list[dict]:
    """Mais recente primeiro. Desfazer vale para a primeira ainda não desfeita. Refazer, para a
    última que foi desfeita (a mais antiga da sequência de desfeitas do topo)."""
    pasta = pasta_importacoes()
    regs = [r for p in sorted(pasta.glob("importacao_*.json"), reverse=True) if (r := _ler_registro(p))]
    desfazer = next((r for r in regs if not r["desfeita"]), None)
    refazer = None
    for r in regs:
        if not r["desfeita"]:
            break
        if (pasta / f"{r['id']}.refazer").exists():
            refazer = r
    for r in regs:
        r["pode_desfazer"] = r is desfazer
        r["pode_refazer"] = r is refazer
    return regs


def _registro(ident: str, permissao: str, erro: str) -> dict:
    r = next((r for r in listar_importacoes() if r["id"] == ident), None)
    if r is None or not r[permissao]:
        raise ValueError(erro)
    return {k: v for k, v in r.items() if k not in ("id", "pode_desfazer", "pode_refazer")}


def _restaurar(con: sqlite3.Connection, copia: Path) -> None:
    """Substitui o conteúdo do banco aberto pelo da cópia (de uma vez: ou volta tudo, ou nada)."""
    origem = sqlite3.connect(str(copia))
    try:
        origem.backup(con)
    finally:
        origem.close()
    migrar(con)  # cópia feita por uma versão anterior do app


def _exigir_copia(copia: Path) -> None:
    if not copia.exists():
        raise ValueError("A cópia de segurança dessa importação não está mais na pasta de backups.")


def desfazer_importacao(con: sqlite3.Connection, ident: str) -> None:
    dados = _registro(ident, "pode_desfazer", "Só dá para desfazer a importação mais recente.")
    pasta = pasta_importacoes()
    _exigir_copia(pasta / f"{ident}.db")
    _copiar(con, pasta / f"{ident}.refazer")
    _restaurar(con, pasta / f"{ident}.db")
    _gravar_registro(ident, {**dados, "desfeita": True, "desfeita_em": _agora()})


def refazer_importacao(con: sqlite3.Connection, ident: str) -> None:
    dados = _registro(ident, "pode_refazer", "Essa importação não pode mais ser refeita.")
    pasta = pasta_importacoes()
    _exigir_copia(pasta / f"{ident}.refazer")
    _restaurar(con, pasta / f"{ident}.refazer")
    _gravar_registro(ident, {**dados, "desfeita": False})
    (pasta / f"{ident}.refazer").unlink(missing_ok=True)


# ---------------------------------------------------------------- pasta extra (ex.: OneDrive) e restauração
# O banco nunca sai de %LOCALAPPDATA%: para a pasta extra vai só a cópia pronta (arquivo fechado),
# com os 7 últimos dias. A pasta local continua com os 30 de sempre.
def _config(con: sqlite3.Connection, chave: str) -> str | None:
    r = con.execute("SELECT valor FROM config WHERE chave = ?", (chave,)).fetchone()
    return r["valor"] if r else None


def _gravar_config(con: sqlite3.Connection, chave: str, valor: str | None) -> None:
    if valor is None:
        con.execute("DELETE FROM config WHERE chave = ?", (chave,))
    else:
        con.execute("INSERT INTO config (chave, valor) VALUES (?, ?) ON CONFLICT (chave) DO UPDATE SET valor = excluded.valor",
                    (chave, valor))


def pasta_extra(con: sqlite3.Connection) -> Path | None:
    v = _config(con, CHAVE_EXTRA)
    return Path(v) if v else None


def definir_pasta_extra(con: sqlite3.Connection, caminho: str | None) -> None:
    """Guarda a pasta (ou desliga, com vazio). Testa gravando uma cópia já agora."""
    caminho = (caminho or "").strip().strip('"')
    if not caminho:
        _gravar_config(con, CHAVE_EXTRA, None)
        _gravar_config(con, "backup_extra_ultimo", None)
        return
    pasta = Path(caminho)
    if not pasta.is_absolute():
        raise ValueError("Informe o caminho completo da pasta (ex.: C:\\Users\\...\\OneDrive\\Backups).")
    if pasta.resolve() == pasta_backups().resolve() or pasta.resolve() == pasta_dados().resolve():
        raise ValueError("Escolha uma pasta diferente da pasta de dados do app.")
    try:
        pasta.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise ValueError(f"Não foi possível usar essa pasta: {e.strerror or e}") from e
    anterior = _config(con, CHAVE_EXTRA)
    _gravar_config(con, CHAVE_EXTRA, str(pasta))
    try:
        backup_extra(con, forcar=True)
    except ValueError:
        _gravar_config(con, CHAVE_EXTRA, anterior)  # pasta que não grava não fica salva
        raise


def backup_extra(con: sqlite3.Connection, hoje: date | None = None, forcar: bool = False) -> Path | None:
    """Copia o banco para a pasta extra (um arquivo por dia) e mantém só os 7 últimos.
    Sem pasta configurada não faz nada. Falha (pasta sumiu, sem espaço) levanta ValueError com a mensagem."""
    pasta = pasta_extra(con)
    if pasta is None:
        return None
    hoje = hoje or date.today()
    alvo = pasta / f"controle_financeiro_{hoje.isoformat()}.db"
    if alvo.exists() and not forcar:
        return None
    try:
        pasta.mkdir(parents=True, exist_ok=True)
        _copiar(con, alvo)
        for p in sorted(pasta.glob(PADRAO_BACKUP))[:-MANTER_EXTRA]:
            _apagar(p)
    except (OSError, sqlite3.Error) as e:
        raise ValueError(f"Não foi possível gravar na pasta de backup extra: {getattr(e, 'strerror', None) or e}") from e
    _gravar_config(con, "backup_extra_ultimo", _agora())
    return alvo


def listar_backups(pasta: Path) -> list[dict]:
    """Backups diários de uma pasta, do mais recente para o mais antigo."""
    out = []
    for p in sorted(pasta.glob(PADRAO_BACKUP), reverse=True):
        st = p.stat()
        out.append({"nome": p.name, "data": p.name[20:30], "bytes": st.st_size})
    return out


def _validar_banco(arq: Path) -> None:
    """O arquivo precisa ser um banco do app, íntegro e de versão que esta instalação entende."""
    try:
        c = sqlite3.connect(arq.resolve().as_uri() + "?mode=ro", uri=True)
        try:
            if c.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("O arquivo de backup está danificado.")
            tabelas = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            if not {"itens", "config", "orcamento"} <= tabelas:
                raise ValueError("Esse arquivo não é um backup do Controle Financeiro.")
            if c.execute("PRAGMA user_version").fetchone()[0] > len(MIGRACOES):
                raise ValueError("Esse backup é de uma versão mais nova do app. Atualize o app antes de restaurar.")
        finally:
            c.close()
    except sqlite3.DatabaseError as e:
        raise ValueError("Esse arquivo não é um backup do Controle Financeiro.") from e


def restaurar_backup(con: sqlite3.Connection, arquivo: Path) -> Path:
    """Troca o banco atual pelo do backup. Antes, guarda uma cópia do atual (devolvida) para poder voltar.
    A pasta extra configurada neste computador é mantida."""
    if not arquivo.is_file():
        raise ValueError("Backup não encontrado.")
    _validar_banco(arquivo)
    segura = pasta_backups() / f"antes_de_restaurar_{datetime.now():%Y-%m-%d_%H%M%S_%f}.db"
    _copiar(con, segura)
    extra = _config(con, CHAVE_EXTRA)
    _restaurar(con, arquivo)
    for velha in sorted(pasta_backups().glob("antes_de_restaurar_*.db"))[:-MANTER_IMPORTACOES]:
        _apagar(velha)
    _gravar_config(con, CHAVE_EXTRA, extra)
    _gravar_config(con, "backup_extra_ultimo", None)
    return segura


# ---------------------------------------------------------------- ajuste único dos itens sem início
def ajustar_inicio_dos_itens(con: sqlite3.Connection) -> tuple[Path | None, list[dict]]:
    """Grava o início nos itens de orc.itens_sem_inicio, uma vez só, com cópia do banco antes.
    Devolve (cópia, itens ajustados). Rodar só depois de o usuário conferir a lista."""
    chave = "ajuste_inicio_itens"
    if con.execute("SELECT 1 FROM config WHERE chave = ?", (chave,)).fetchone():
        return None, []
    copia = pasta_backups() / f"antes_do_ajuste_de_inicio_{datetime.now():%Y-%m-%d_%H%M%S}.db"
    _copiar(con, copia)
    with Transacao(con):
        itens = orc.itens_sem_inicio(con)
        for it in itens:
            con.execute("UPDATE itens SET inicio = ? WHERE id = ?", (it["inicio"], it["id"]))
        con.execute("INSERT INTO config (chave, valor) VALUES (?, ?)", (chave, _agora()))
    return copia, itens


# ---------------------------------------------------------------- antes de excluir um item
def copiar_antes_de_excluir(con: sqlite3.Connection) -> Path:
    alvo = pasta_backups() / f"antes_de_excluir_{datetime.now():%Y-%m-%d_%H%M%S_%f}.db"
    _copiar(con, alvo)
    return alvo


# ---------------------------------------------------------------- Excel
def _pasta_saida() -> Path:
    for nome in ("Downloads", "Documents"):
        p = Path.home() / nome
        if p.is_dir():
            return p
    return Path.home()


def exportar_excel(con: sqlite3.Connection, destino: Path | None = None) -> Path:
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    moeda = '"R$" #,##0.00;[Red]-"R$" #,##0.00'
    negrito = Font(bold=True)
    faixa = PatternFill("solid", fgColor="E6EFE9")
    meses = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]

    anos = [r[0] for r in con.execute("SELECT DISTINCT ano FROM orcamento ORDER BY ano")]
    for ano in anos:
        ws = wb.create_sheet(f"Orçamento_{ano}")
        itens = orc.itens_do_ano(con, ano)
        t = orc.totais(itens)
        ws.append([f"ORÇAMENTO {ano}"] + meses + ["Ano"])
        for c in ws[1]:
            c.font = negrito
        for rot, vals, tot in (("Receita", t["receita"], t["ano"]["receita"]), ("Gastos Total", t["gastos"], t["ano"]["gastos"]),
                               ("Sobra Mensal", t["sobra"], t["ano"]["sobra"])):
            ws.append([rot] + [v / 100 for v in vals] + [tot / 100])
            ws.cell(ws.max_row, 1).font = negrito
        for grupo, nome in NOMES_GRUPOS.items():
            ws.append([])
            ws.append([nome.upper()] + [v / 100 for v in t["grupos"][grupo]] + [t["ano"][grupo] / 100])
            for c in ws[ws.max_row]:
                c.font = negrito
                c.fill = faixa
            for it in (i for i in itens if i["grupo"] == grupo):
                ws.append([it["nome"] + ("" if it["ativo"] else " (desativado)")] + [v / 100 for v in it["efetivos"]] + [sum(it["efetivos"]) / 100])
        for row in ws.iter_rows(min_row=2, min_col=2):
            for c in row:
                c.number_format = moeda
        ws.column_dimensions["A"].width = 38
        for j in range(2, 15):
            ws.column_dimensions[get_column_letter(j)].width = 13
        ws.freeze_panes = "B2"

    def tabela(nome, cab, linhas, moedas=()):
        ws = wb.create_sheet(nome)
        ws.append(cab)
        for c in ws[1]:
            c.font = negrito
            c.alignment = Alignment(wrap_text=True)
        for l in linhas:
            ws.append(list(l))
        for j in moedas:
            for (c,) in ws.iter_rows(min_row=2, min_col=j, max_col=j):
                c.number_format = moeda
        for j in range(1, len(cab) + 1):
            ws.column_dimensions[get_column_letter(j)].width = 18
        ws.freeze_panes = "A2"

    status = {"a_pagar": "A pagar", "pago": "Pago", "nao_se_aplica": "Não se aplica"}
    tabela("Contas e receitas", ["Ano", "Mês", "Tipo", "Grupo", "Item", "Parcela", "Vencimento", "Valor previsto",
                                 "Status", "Pago em", "Valor pago"],
           ((r["ano"], r["mes"], "Receita" if r["tipo"] == "receita" else "Conta", NOMES_GRUPOS[r["grupo"]], r["nome"],
             r["parcela"] + 1, r["vencimento"], r["valor_previsto_cents"] / 100, status[r["status"]], r["data_pagamento"],
             None if r["valor_pago_cents"] is None else r["valor_pago_cents"] / 100)
            for r in con.execute("SELECT c.*, COALESCE(i.nome, c.nome_item) nome, COALESCE(i.grupo, c.grupo_item) grupo "
                                 "FROM contas_mes c LEFT JOIN itens i ON i.id = c.item_id ORDER BY c.ano, c.mes, c.vencimento")), moedas=(8, 11))
    tabela("Faturas", ["Cartão", "Ano", "Mês", "Vencimento", "Fechamento", "Total", "Fonte"],
           ((r["nome"], r["ano"], r["mes"], r["vencimento"], r["fechamento"], r["total_cents"] / 100,
             "Organizze" if r["fonte"] == "organizze" else "Importação")
            for r in con.execute("SELECT f.*, c.nome FROM faturas f JOIN cartoes c ON c.id = f.cartao_id ORDER BY f.ano, f.mes, c.nome")),
           moedas=(6,))
    tabela("Compras", ["Cartão", "Fatura (ano-mês)", "Data", "Descrição", "Parcela", "Categoria", "Valor"],
           ((r["nome"], f"{r['ano']}-{r['mes']:02d}", r["data"], r["descricao"], r["parcela"], r["categoria"], r["valor_cents"] / 100)
            for r in con.execute("SELECT co.*, c.nome, f.ano, f.mes FROM compras co JOIN faturas f ON f.id = co.fatura_id "
                                 "JOIN cartoes c ON c.id = co.cartao_id ORDER BY f.ano, f.mes, co.data")), moedas=(7,))
    if not wb.sheetnames:
        wb.create_sheet("Vazio")

    destino = destino or _pasta_saida() / f"Controle Financeiro {datetime.now():%Y-%m-%d %H%M}.xlsx"
    wb.save(destino)
    return destino


def caminho_banco() -> Path:
    return arquivo_banco()
