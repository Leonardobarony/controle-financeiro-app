"""Banco SQLite local: conexão e migrações (PRAGMA user_version)."""
from __future__ import annotations

import sqlite3
from pathlib import Path

from app.caminhos import arquivo_banco

GRUPOS = ("receitas", "essencial", "estilo_vida", "investimentos")
NOMES_GRUPOS = {
    "receitas": "Receitas",
    "essencial": "Essencial",
    "estilo_vida": "Estilo de Vida",
    "investimentos": "Investimentos",
}
FORMAS = ("boleto", "pix", "debito", "cartao")
FORMAS_RECEBIMENTO = ("pix", "transferencia", "deposito", "dinheiro", "outro")

MIGRACOES: list[str] = [
    # 1: estrutura do orçamento
    """
    CREATE TABLE config (
        chave TEXT PRIMARY KEY,
        valor TEXT
    );

    CREATE TABLE cartoes (
        id INTEGER PRIMARY KEY,
        nome TEXT NOT NULL UNIQUE,
        dia_fechamento INTEGER CHECK (dia_fechamento IS NULL OR dia_fechamento BETWEEN 1 AND 31),
        dia_vencimento INTEGER CHECK (dia_vencimento IS NULL OR dia_vencimento BETWEEN 1 AND 31),
        fonte TEXT NOT NULL DEFAULT 'organizze' CHECK (fonte IN ('organizze', 'importacao')),
        organizze_id INTEGER,
        ativo INTEGER NOT NULL DEFAULT 1,
        ordem INTEGER NOT NULL DEFAULT 0
    );

    CREATE TABLE itens (
        id INTEGER PRIMARY KEY,
        nome TEXT NOT NULL,
        grupo TEXT NOT NULL CHECK (grupo IN ('receitas', 'essencial', 'estilo_vida', 'investimentos')),
        ordem INTEGER NOT NULL DEFAULT 0,
        ativo INTEGER NOT NULL DEFAULT 1,
        dia_vencimento INTEGER CHECK (dia_vencimento IS NULL OR dia_vencimento BETWEEN 1 AND 31),
        forma_pagamento TEXT CHECK (forma_pagamento IS NULL OR forma_pagamento IN ('boleto', 'pix', 'debito', 'cartao')),
        cartao_id INTEGER REFERENCES cartoes(id),
        inicio TEXT CHECK (inicio IS NULL OR inicio GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]'),
        fim TEXT CHECK (fim IS NULL OR fim GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]'),
        origem TEXT,
        criado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
        CHECK ((forma_pagamento IS 'cartao' AND cartao_id IS NOT NULL)
            OR (forma_pagamento IS NOT 'cartao' AND cartao_id IS NULL))
    );
    CREATE INDEX itens_grupo ON itens(grupo, ordem);

    -- Divisão do item em parcelas dentro do mês (ex.: 650 no dia 5 + restante no dia 20).
    -- valor_cents NULL = o que sobrar do valor do mês.
    CREATE TABLE item_parcelas (
        id INTEGER PRIMARY KEY,
        item_id INTEGER NOT NULL REFERENCES itens(id) ON DELETE CASCADE,
        ordem INTEGER NOT NULL,
        dia INTEGER NOT NULL CHECK (dia BETWEEN 1 AND 31),
        valor_cents INTEGER CHECK (valor_cents IS NULL OR valor_cents >= 0),
        UNIQUE (item_id, ordem)
    );

    CREATE TABLE orcamento (
        item_id INTEGER NOT NULL REFERENCES itens(id) ON DELETE CASCADE,
        ano INTEGER NOT NULL,
        mes INTEGER NOT NULL CHECK (mes BETWEEN 1 AND 12),
        valor_cents INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (item_id, ano, mes)
    );

    CREATE TABLE importacoes (
        id INTEGER PRIMARY KEY,
        tipo TEXT NOT NULL,
        arquivo TEXT,
        feito_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
        relatorio TEXT
    );
    """,
    # 2: parcelas em percentual (ex.: salário 50% dia 5 + restante dia 20) e forma de recebimento das receitas
    """
    ALTER TABLE item_parcelas ADD COLUMN percentual_bp INTEGER
        CHECK (percentual_bp IS NULL OR percentual_bp BETWEEN 0 AND 10000);
    ALTER TABLE itens ADD COLUMN forma_recebimento TEXT
        CHECK (forma_recebimento IS NULL OR forma_recebimento IN ('pix', 'transferencia', 'deposito', 'dinheiro', 'outro'));
    """,
    # 3: Controle Semanal (contas e receitas do mês, status dos cartões) e exceção de data por mês
    """
    -- Num mês específico o item cai inteiro num dia só (ex.: salário de janeiro todo no dia 5).
    CREATE TABLE excecoes_mes (
        item_id INTEGER NOT NULL REFERENCES itens(id) ON DELETE CASCADE,
        ano INTEGER NOT NULL,
        mes INTEGER NOT NULL CHECK (mes BETWEEN 1 AND 12),
        dia INTEGER NOT NULL CHECK (dia BETWEEN 1 AND 31),
        PRIMARY KEY (item_id, ano, mes)
    );

    -- Contas e receitas geradas do orçamento para cada mês (uma linha por parcela).
    CREATE TABLE contas_mes (
        id INTEGER PRIMARY KEY,
        ano INTEGER NOT NULL,
        mes INTEGER NOT NULL CHECK (mes BETWEEN 1 AND 12),
        item_id INTEGER NOT NULL REFERENCES itens(id) ON DELETE CASCADE,
        parcela INTEGER NOT NULL DEFAULT 0,
        tipo TEXT NOT NULL CHECK (tipo IN ('conta', 'receita')),
        valor_previsto_cents INTEGER NOT NULL,
        vencimento TEXT,
        vencimento_manual INTEGER NOT NULL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'a_pagar' CHECK (status IN ('a_pagar', 'pago', 'nao_se_aplica')),
        data_pagamento TEXT,
        valor_pago_cents INTEGER,
        UNIQUE (ano, mes, item_id, parcela)
    );
    CREATE INDEX contas_mes_mes ON contas_mes(ano, mes);

    -- Status do pagamento da fatura de cada cartão no mês.
    CREATE TABLE cartoes_mes (
        cartao_id INTEGER NOT NULL REFERENCES cartoes(id) ON DELETE CASCADE,
        ano INTEGER NOT NULL,
        mes INTEGER NOT NULL CHECK (mes BETWEEN 1 AND 12),
        status TEXT NOT NULL DEFAULT 'a_pagar' CHECK (status IN ('a_pagar', 'pago', 'nao_se_aplica')),
        data_pagamento TEXT,
        valor_pago_cents INTEGER,
        PRIMARY KEY (cartao_id, ano, mes)
    );
    """,
    # 4: faturas e compras dos cartões (Organizze ou importação de arquivo)
    """
    -- Uma fatura por cartão e mês de VENCIMENTO. total_cents positivo = valor a pagar.
    CREATE TABLE faturas (
        id INTEGER PRIMARY KEY,
        cartao_id INTEGER NOT NULL REFERENCES cartoes(id) ON DELETE CASCADE,
        ano INTEGER NOT NULL,
        mes INTEGER NOT NULL CHECK (mes BETWEEN 1 AND 12),
        vencimento TEXT,
        inicio TEXT,
        fechamento TEXT,
        total_cents INTEGER NOT NULL DEFAULT 0,
        fonte TEXT NOT NULL CHECK (fonte IN ('organizze', 'importacao')),
        organizze_id INTEGER,
        atualizado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
        UNIQUE (cartao_id, ano, mes)
    );

    -- Compras de cada fatura. valor_cents positivo = gasto, negativo = estorno ou crédito.
    CREATE TABLE compras (
        id INTEGER PRIMARY KEY,
        fatura_id INTEGER NOT NULL REFERENCES faturas(id) ON DELETE CASCADE,
        cartao_id INTEGER NOT NULL REFERENCES cartoes(id) ON DELETE CASCADE,
        data TEXT NOT NULL,
        descricao TEXT NOT NULL,
        valor_cents INTEGER NOT NULL,
        parcela TEXT,
        categoria TEXT,
        origem_id TEXT NOT NULL,
        UNIQUE (cartao_id, origem_id)
    );
    CREATE INDEX compras_fatura ON compras(fatura_id);
    """,
    # 5: ligação categoria (Organizze ou arquivo importado) -> item de Estilo de Vida
    """
    CREATE TABLE categoria_item (
        categoria TEXT PRIMARY KEY,
        item_id INTEGER REFERENCES itens(id) ON DELETE SET NULL,
        ignorar INTEGER NOT NULL DEFAULT 0
    );
    """,
    # 6: item pode ficar fora do Controle Semanal; gasto de Estilo de Vida lançado à mão por semana
    """
    ALTER TABLE itens ADD COLUMN aparece_semanal INTEGER NOT NULL DEFAULT 1;

    -- Semana 1 = dias 1 a 7, 2 = 8 a 14, 3 = 15 a 21, 4 = 22 a 28, 5 = 29 em diante.
    CREATE TABLE gastos_semana (
        item_id INTEGER NOT NULL REFERENCES itens(id) ON DELETE CASCADE,
        ano INTEGER NOT NULL,
        mes INTEGER NOT NULL CHECK (mes BETWEEN 1 AND 12),
        semana INTEGER NOT NULL CHECK (semana BETWEEN 1 AND 5),
        valor_cents INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (item_id, ano, mes, semana)
    );
    """,
    # 7: limite do cartão (vem do Organizze; se digitado à mão, fica o manual)
    """
    ALTER TABLE cartoes ADD COLUMN limite_cents INTEGER;
    ALTER TABLE cartoes ADD COLUMN limite_manual INTEGER NOT NULL DEFAULT 0;
    """,
    # 8: lançamentos da conta corrente e orçamentos por categoria do Organizze (para as Análises)
    """
    CREATE TABLE lancamentos_conta (
        organizze_id INTEGER PRIMARY KEY,
        data TEXT NOT NULL,
        descricao TEXT NOT NULL,
        valor_cents INTEGER NOT NULL,
        categoria TEXT,
        categoria_principal TEXT,
        pago INTEGER NOT NULL DEFAULT 0,
        pagamento_fatura INTEGER NOT NULL DEFAULT 0,
        transferencia INTEGER NOT NULL DEFAULT 0,
        parcela TEXT
    );
    CREATE INDEX lancamentos_conta_data ON lancamentos_conta(data);

    CREATE TABLE orcamentos_org (
        ano INTEGER NOT NULL,
        mes INTEGER NOT NULL,
        categoria TEXT NOT NULL,
        valor_cents INTEGER NOT NULL,
        PRIMARY KEY (ano, mes, categoria)
    );
    """,
    # 9: item com o valor vindo da fatura de um cartão (ex.: pagar por Pix a fatura de outra pessoa)
    """
    ALTER TABLE itens ADD COLUMN valor_de_fatura_cartao_id INTEGER REFERENCES cartoes(id);
    ALTER TABLE orcamento ADD COLUMN fonte TEXT;
    """,
    # 10: data própria de desativação, e contas pagas que sobrevivem à exclusão do item
    """
    ALTER TABLE itens ADD COLUMN desativado_de TEXT
        CHECK (desativado_de IS NULL OR desativado_de GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]');
    -- antes, desativar gravava o fim: o item continua somando exatamente até ele
    UPDATE itens SET desativado_de = strftime('%Y-%m', fim || '-01', '+1 month') WHERE ativo = 0 AND fim IS NOT NULL;

    -- nome_item, grupo_item e forma_item só são preenchidos quando o item é excluído (item_id fica NULL)
    CREATE TABLE contas_mes_nova (
        id INTEGER PRIMARY KEY,
        ano INTEGER NOT NULL,
        mes INTEGER NOT NULL CHECK (mes BETWEEN 1 AND 12),
        item_id INTEGER REFERENCES itens(id) ON DELETE CASCADE,
        parcela INTEGER NOT NULL DEFAULT 0,
        tipo TEXT NOT NULL CHECK (tipo IN ('conta', 'receita')),
        valor_previsto_cents INTEGER NOT NULL,
        vencimento TEXT,
        vencimento_manual INTEGER NOT NULL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'a_pagar' CHECK (status IN ('a_pagar', 'pago', 'nao_se_aplica')),
        data_pagamento TEXT,
        valor_pago_cents INTEGER,
        nome_item TEXT,
        grupo_item TEXT,
        forma_item TEXT,
        UNIQUE (ano, mes, item_id, parcela)
    );
    INSERT INTO contas_mes_nova (id, ano, mes, item_id, parcela, tipo, valor_previsto_cents, vencimento,
        vencimento_manual, status, data_pagamento, valor_pago_cents)
        SELECT id, ano, mes, item_id, parcela, tipo, valor_previsto_cents, vencimento,
        vencimento_manual, status, data_pagamento, valor_pago_cents FROM contas_mes;
    DROP TABLE contas_mes;
    ALTER TABLE contas_mes_nova RENAME TO contas_mes;
    CREATE INDEX contas_mes_mes ON contas_mes(ano, mes);
    """,
    # 11: despesa fixa no cartão. As compras de cada mês têm parcela = 'fixa' e origem_id = man:<serie>:<n>
    """
    -- chave = o que foi lançado da primeira vez (não muda): impede que reimportar o arquivo duplique
    -- ou reative. deslocamento = meses entre a data da compra e a fatura. ultimo = último mês já criado.
    CREATE TABLE despesas_fixas (
        id INTEGER PRIMARY KEY,
        cartao_id INTEGER NOT NULL REFERENCES cartoes(id) ON DELETE CASCADE,
        serie TEXT NOT NULL UNIQUE,
        chave TEXT NOT NULL,
        descricao TEXT NOT NULL,
        valor_cents INTEGER NOT NULL,
        categoria TEXT,
        dia INTEGER NOT NULL CHECK (dia BETWEEN 1 AND 31),
        deslocamento INTEGER NOT NULL,
        inicio TEXT NOT NULL,
        ultimo TEXT NOT NULL,
        encerrada INTEGER NOT NULL DEFAULT 0
    );
    """,
    # 12: categorias próprias. Cada item do orçamento pode ficar numa categoria. A categoria que vem no
    # arquivo do banco (categoria_item) passa a ser ligada a uma categoria nossa
    """
    CREATE TABLE categorias (
        id INTEGER PRIMARY KEY,
        nome TEXT NOT NULL UNIQUE COLLATE NOCASE,
        ordem INTEGER NOT NULL DEFAULT 0
    );
    ALTER TABLE itens ADD COLUMN categoria_id INTEGER REFERENCES categorias(id) ON DELETE SET NULL;
    ALTER TABLE categoria_item ADD COLUMN categoria_id INTEGER REFERENCES categorias(id) ON DELETE SET NULL;
    """,
    # 13: o app não usa mais o Organizze. Cartões e faturas antigos passam a ser de importação e a data da
    # última sincronização sai. As tabelas lancamentos_conta e orcamentos_org ficam, sem uso
    """
    UPDATE cartoes SET fonte = 'importacao', organizze_id = NULL;
    UPDATE faturas SET fonte = 'importacao';
    DELETE FROM config WHERE chave = 'organizze_ultima';
    """,
    # 14: a categoria da compra passa a ser o nome de uma categoria do app. O De-Para (categoria_item) é
    # aplicado nas compras e nas despesas fixas e a tabela sai. Categoria sem ligação ou ignorada fica vazia
    """
    UPDATE compras SET categoria = (SELECT c.nome FROM categoria_item ci JOIN categorias c ON c.id = ci.categoria_id
        WHERE ci.categoria = compras.categoria AND ci.ignorar = 0)
        WHERE categoria IN (SELECT categoria FROM categoria_item);
    UPDATE despesas_fixas SET categoria = (SELECT c.nome FROM categoria_item ci JOIN categorias c ON c.id = ci.categoria_id
        WHERE ci.categoria = despesas_fixas.categoria AND ci.ignorar = 0)
        WHERE categoria IN (SELECT categoria FROM categoria_item);
    UPDATE compras SET categoria = NULL WHERE categoria IS NOT NULL AND categoria NOT IN (SELECT nome FROM categorias);
    UPDATE despesas_fixas SET categoria = NULL WHERE categoria IS NOT NULL AND categoria NOT IN (SELECT nome FROM categorias);
    DROP TABLE categoria_item;
    """,
]


def conectar(caminho: Path | str | None = None, compartilhar: bool = False) -> sqlite3.Connection:
    """`compartilhar=True` (servidor): outra thread pode fechar a conexão, ao excluir uma conta."""
    con = sqlite3.connect(str(caminho or arquivo_banco()), timeout=10, isolation_level=None,
                          check_same_thread=not compartilhar)
    try:
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        con.execute("PRAGMA journal_mode = WAL")
        migrar(con)
    except Exception:
        con.close()  # não deixa o arquivo preso por uma conexão que ninguém vai usar
        raise
    return con


def migrar(con: sqlite3.Connection) -> None:
    versao = con.execute("PRAGMA user_version").fetchone()[0]
    for numero, sql in enumerate(MIGRACOES[versao:], start=versao + 1):
        con.execute("BEGIN")
        try:
            for comando in _comandos(sql):
                con.execute(comando)
            con.execute(f"PRAGMA user_version = {numero}")
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise


def _comandos(sql: str) -> list[str]:
    """Separa o script em comandos (os scripts de migração não têm ';' dentro de textos)."""
    sem_comentarios = "\n".join(l for l in sql.splitlines() if not l.strip().startswith("--"))
    return [c.strip() for c in sem_comentarios.split(";") if c.strip()]


class Transacao:
    """with Transacao(con): ...  -> BEGIN/COMMIT ou ROLLBACK."""

    def __init__(self, con: sqlite3.Connection):
        self.con = con

    def __enter__(self):
        self.con.execute("BEGIN IMMEDIATE")
        return self.con

    def __exit__(self, tipo, *_):
        self.con.execute("ROLLBACK" if tipo else "COMMIT")
        return False
