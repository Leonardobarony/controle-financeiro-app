"""Categorias próprias: o usuário cria e liga cada item do orçamento a uma.

Itens sem categoria entram como "Sem categoria" nas análises. Excluir a categoria só solta os itens
(`ON DELETE SET NULL`); nada do orçamento se perde.
"""
from __future__ import annotations

import sqlite3

from app.db import NOMES_GRUPOS
from app.texto import normalizar

SEM_CATEGORIA = "Sem categoria"


def _nome(nome: object) -> str:
    n = " ".join(str(nome or "").split())
    if not n:
        raise ValueError("Informe o nome da categoria.")
    if len(n) > 40:
        raise ValueError("O nome da categoria pode ter até 40 caracteres.")
    if normalizar(n) == normalizar(SEM_CATEGORIA):
        raise ValueError(f"“{SEM_CATEGORIA}” é o que aparece para os itens sem categoria: escolha outro nome.")
    return n


def _repetido(con, nome: str, ignorar_id: int | None = None) -> bool:
    alvo = normalizar(nome)
    return any(normalizar(r["nome"]) == alvo and r["id"] != ignorar_id
               for r in con.execute("SELECT id, nome FROM categorias"))


def listar(con: sqlite3.Connection) -> list[dict]:
    """Categorias em ordem alfabética (sem acento/maiúsculas), com os itens de cada uma."""
    itens: dict[int, list[dict]] = {}
    for r in con.execute("SELECT categoria_id, nome, grupo, ativo FROM itens WHERE categoria_id IS NOT NULL"):
        itens.setdefault(r["categoria_id"], []).append(
            {"nome": r["nome"], "grupo": NOMES_GRUPOS[r["grupo"]], "desativado": not r["ativo"]})
    cats = [{"id": r["id"], "nome": r["nome"], "itens": len(itens.get(r["id"], [])),
             "lista": sorted(itens.get(r["id"], []), key=lambda i: (normalizar(i["nome"]), i["grupo"]))}
            for r in con.execute("SELECT id, nome FROM categorias")]
    return sorted(cats, key=lambda c: (normalizar(c["nome"]), c["nome"]))


def criar(con, nome: object) -> int:
    n = _nome(nome)
    if _repetido(con, n):
        raise ValueError(f"Já existe uma categoria chamada {n}.")
    ordem = con.execute("SELECT COALESCE(MAX(ordem), -1) + 1 FROM categorias").fetchone()[0]
    return con.execute("INSERT INTO categorias (nome, ordem) VALUES (?, ?)", (n, ordem)).lastrowid


def renomear(con, categoria_id: int, nome: object) -> None:
    n = _nome(nome)
    if con.execute("SELECT 1 FROM categorias WHERE id = ?", (categoria_id,)).fetchone() is None:
        raise ValueError("Categoria não encontrada.")
    if _repetido(con, n, categoria_id):
        raise ValueError(f"Já existe uma categoria chamada {n}.")
    antigo = con.execute("SELECT nome FROM categorias WHERE id = ?", (categoria_id,)).fetchone()["nome"]
    con.execute("UPDATE categorias SET nome = ? WHERE id = ?", (n, categoria_id))
    for tabela in ("compras", "despesas_fixas"):  # a compra guarda o nome da categoria
        con.execute(f"UPDATE {tabela} SET categoria = ? WHERE categoria = ?", (n, antigo))


def excluir(con, categoria_id: int) -> int:
    """Devolve quantos itens ficaram sem categoria."""
    if con.execute("SELECT 1 FROM categorias WHERE id = ?", (categoria_id,)).fetchone() is None:
        raise ValueError("Categoria não encontrada.")
    soltos = con.execute("SELECT COUNT(*) FROM itens WHERE categoria_id = ?", (categoria_id,)).fetchone()[0]
    nome = con.execute("SELECT nome FROM categorias WHERE id = ?", (categoria_id,)).fetchone()["nome"]
    for tabela in ("compras", "despesas_fixas"):
        con.execute(f"UPDATE {tabela} SET categoria = NULL WHERE categoria = ?", (nome,))
    con.execute("DELETE FROM categorias WHERE id = ?", (categoria_id,))
    return soltos


def nome_do_item(con, item_id: int | None, categoria_id: int | None = None) -> str:
    """Nome da categoria do item, ou "Sem categoria"."""
    if categoria_id is None and item_id is not None:
        r = con.execute("SELECT categoria_id FROM itens WHERE id = ?", (item_id,)).fetchone()
        categoria_id = r["categoria_id"] if r else None
    if categoria_id is None:
        return SEM_CATEGORIA
    r = con.execute("SELECT nome FROM categorias WHERE id = ?", (categoria_id,)).fetchone()
    return r["nome"] if r else SEM_CATEGORIA


def resolver(con, texto: object) -> str | None:
    """Nome oficial da categoria que o texto designa (sem acento/maiúsculas), ou None se não existe ou vazio."""
    alvo = normalizar(texto)
    if not alvo:
        return None
    for r in con.execute("SELECT nome FROM categorias"):
        if normalizar(r["nome"]) == alvo:
            return r["nome"]
    return None


def nomes(con) -> list[str]:
    return [c["nome"] for c in listar(con)]
