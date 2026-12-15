"""Contas de quem usa o app neste PC: nome, e-mail e senha (offline, sem serviço de terceiros).

Cada conta tem o próprio banco e os próprios backups em `usuarios\\<id>`. O arquivo `usuarios.json`
guarda só nome, e-mail, se é a conta do dono e o hash da senha (scrypt com sal): nunca a senha.
A primeira conta é a do dono; se já havia um banco de antes das contas, ele passa para ela.
O e-mail não é verificado (o app é offline): quem protege os dados é a senha.
"""
from __future__ import annotations

import hmac
import json
import os
import re
import secrets
import shutil
import sqlite3
import threading
from datetime import datetime
from hashlib import scrypt
from pathlib import Path

from app import caminhos

SENHA_MIN = 8
NOME_MIN, NOME_MAX = 2, 60
_N, _R, _P = 2 ** 14, 8, 1  # custo do scrypt (~50 ms)
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_trava = threading.RLock()
ENTROU = threading.Event()  # acorda o backup diário quando alguém entra
AO_EXCLUIR: list = []  # funções chamadas com o id da conta, antes de mover a pasta dela (fecham conexões)


def normalizar_email(email: str) -> str:
    return (email or "").strip().lower()


# ---------------------------------------------------------------- arquivo
def _ler() -> list[dict]:
    arq = caminhos.arquivo_usuarios()
    if not arq.exists():
        return []
    return json.loads(arq.read_text(encoding="utf-8")).get("contas", [])


def _gravar(contas: list[dict]) -> None:
    arq = caminhos.arquivo_usuarios()
    tmp = arq.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({"versao": 1, "contas": contas}, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, arq)


def _hash(senha: str, sal: bytes) -> bytes:
    return scrypt(senha.encode("utf-8"), salt=sal, n=_N, r=_R, p=_P, dklen=32)


def _publica(c: dict) -> dict:
    return {"id": c["id"], "nome": c["nome"], "email": c["email"], "dono": bool(c["dono"])}


# ---------------------------------------------------------------- consultas
def existe_alguma() -> bool:
    return bool(_ler())


def listar() -> list[dict]:
    return [_publica(c) for c in _ler()]


def obter(conta_id: str) -> dict | None:
    return next((_publica(c) for c in _ler() if c["id"] == conta_id), None)


def tem_banco_antigo() -> bool:
    """Há um banco de antes das contas na raiz (e ainda nenhuma conta)?"""
    return not existe_alguma() and (caminhos.pasta_raiz() / "controle_financeiro.db").exists()


# ---------------------------------------------------------------- validação
def _validar(nome: str, email: str, senha: str, contas: list[dict]) -> tuple[str, str]:
    nome = " ".join((nome or "").split())
    email = normalizar_email(email)
    if not NOME_MIN <= len(nome) <= NOME_MAX:
        raise ValueError(f"Informe o nome da pessoa (de {NOME_MIN} a {NOME_MAX} letras).")
    if not _EMAIL.match(email):
        raise ValueError("Informe um e-mail válido.")
    if any(c["email"] == email for c in contas):
        raise ValueError("Já existe uma conta com esse e-mail.")
    _validar_senha(senha)
    return nome, email


def _validar_senha(senha: str) -> None:
    if len(senha or "") < SENHA_MIN:
        raise ValueError(f"A senha precisa ter pelo menos {SENHA_MIN} caracteres.")


def _nova(nome: str, email: str, senha: str, dono: bool) -> dict:
    sal = secrets.token_bytes(16)
    return {"id": secrets.token_hex(4), "nome": nome, "email": email, "dono": dono,
            "sal": sal.hex(), "hash": _hash(senha, sal).hex(), "scrypt": [_N, _R, _P]}


# ---------------------------------------------------------------- cadastro
def cadastrar_dono(nome: str, email: str, senha: str) -> dict:
    """Primeira conta do app. Se havia banco de antes das contas, ele vira o dela (copiado e conferido)."""
    with _trava:
        if _ler():
            raise ValueError("O app já tem contas: entre com a sua.")
        nome, email = _validar(nome, email, senha, [])
        conta = _nova(nome, email, senha, True)
        destino = caminhos.pasta_raiz() / "usuarios" / conta["id"]
        try:
            migrou = _migrar_banco_antigo(destino)
            _gravar([conta])  # por último: se algo falhar antes, o app continua como estava
        except Exception:
            shutil.rmtree(destino, ignore_errors=True)
            raise
        if migrou:
            _guardar_original(migrou)
        return _publica(conta)


def cadastrar(nome: str, email: str, senha: str) -> dict:
    """Mais uma pessoa (quem chama é o dono: a rota confere)."""
    with _trava:
        contas = _ler()
        nome, email = _validar(nome, email, senha, contas)
        conta = _nova(nome, email, senha, False)
        contas.append(conta)
        _gravar(contas)
        return _publica(conta)


def verificar(email: str, senha: str) -> dict:
    """Conta que bate com e-mail e senha. A mensagem é a mesma para e-mail inexistente e senha errada."""
    email = normalizar_email(email)
    conta = next((c for c in _ler() if c["email"] == email), None)
    sal = bytes.fromhex(conta["sal"]) if conta else b"\0" * 16
    calculado = _hash(senha or "", sal)  # gasta o mesmo tempo mesmo sem conta
    if not conta or not hmac.compare_digest(calculado, bytes.fromhex(conta["hash"])):
        raise ValueError("E-mail ou senha incorretos.")
    return _publica(conta)


def trocar_senha(conta_id: str, atual: str, nova: str) -> None:
    with _trava:
        contas = _ler()
        conta = next((c for c in contas if c["id"] == conta_id), None)
        if not conta:
            raise ValueError("Conta não encontrada.")
        if not hmac.compare_digest(_hash(atual or "", bytes.fromhex(conta["sal"])), bytes.fromhex(conta["hash"])):
            raise ValueError("A senha atual não confere.")
        _validar_senha(nova)
        sal = secrets.token_bytes(16)
        conta["sal"], conta["hash"], conta["scrypt"] = sal.hex(), _hash(nova, sal).hex(), [_N, _R, _P]
        _gravar(contas)


def excluir(alvo_id: str, quem_id: str, senha: str, email_digitado: str) -> None:
    """Exclui uma conta. O dono exclui qualquer outra; cada pessoa exclui a própria; a do dono não sai.
    Exige a senha de quem pede e o e-mail da conta digitado. A pasta da conta não é apagada: vai para
    `usuarios_excluidos`, de onde o dono pode recuperar (ou apagar) à mão."""
    with _trava:
        contas = _ler()
        quem = next((c for c in contas if c["id"] == quem_id), None)
        alvo = next((c for c in contas if c["id"] == alvo_id), None)
        if not quem or not alvo:
            raise ValueError("Conta não encontrada.")
        if alvo["dono"]:
            raise ValueError("A conta do dono não pode ser excluída.")
        if alvo["id"] != quem["id"] and not quem["dono"]:
            raise ValueError("Só o dono do app pode excluir a conta de outra pessoa.")
        if not hmac.compare_digest(_hash(senha or "", bytes.fromhex(quem["sal"])), bytes.fromhex(quem["hash"])):
            raise ValueError("A sua senha não confere.")
        if normalizar_email(email_digitado) != alvo["email"]:
            raise ValueError("Digite o e-mail da conta para confirmar a exclusão.")
        for f in AO_EXCLUIR:
            f(alvo["id"])
        raiz = caminhos.pasta_raiz()
        pasta = raiz / "usuarios" / alvo["id"]
        guardada = raiz / "usuarios_excluidos" / f"{alvo['id']}_{datetime.now():%Y-%m-%d_%H%M%S}"
        if pasta.exists():
            guardada.parent.mkdir(parents=True, exist_ok=True)
            try:
                shutil.move(str(pasta), str(guardada))
            except OSError:
                shutil.rmtree(guardada, ignore_errors=True)  # sobra de uma cópia pela metade
                raise ValueError("Não consegui separar os dados da conta (arquivo em uso). Feche e abra o app e tente de novo.")
        try:
            _gravar([c for c in contas if c["id"] != alvo["id"]])
        except Exception:
            if guardada.exists():
                shutil.move(str(guardada), str(pasta))
            raise


# ---------------------------------------------------------------- migração do banco de antes das contas
def _arquivos_antigos(raiz: Path) -> list[Path]:
    return [p for p in (raiz / "controle_financeiro.db", raiz / "controle_financeiro.db-wal",
                        raiz / "controle_financeiro.db-shm", raiz / "backups") if p.exists()]


def _migrar_banco_antigo(destino: Path) -> list[Path] | None:
    """Copia o banco e os backups de antes das contas para `destino` e confere a cópia.
    Devolve os originais (para guardar depois) ou None se não havia banco antigo."""
    raiz = caminhos.pasta_raiz()
    antigo = raiz / "controle_financeiro.db"
    if not antigo.exists():
        destino.mkdir(parents=True, exist_ok=True)
        return None
    destino.mkdir(parents=True, exist_ok=True)
    origem = sqlite3.connect(f"file:{antigo.as_posix()}?mode=ro", uri=True)
    copia = sqlite3.connect(str(destino / "controle_financeiro.db"))
    try:
        origem.backup(copia)  # cópia consistente, mesmo com o banco em uso
        tabelas_o = origem.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
        tabelas_c = copia.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
        ok = copia.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        origem.close()
        copia.close()
    if ok != "ok" or tabelas_o != tabelas_c:
        raise ValueError("A cópia do banco antigo não passou na conferência. Nada foi alterado.")
    if (raiz / "backups").exists():
        shutil.copytree(raiz / "backups", destino / "backups", dirs_exist_ok=True)
    return _arquivos_antigos(raiz)


def _guardar_original(arquivos: list[Path]) -> None:
    """Move os originais para `antes_de_usuarios`: o banco da raiz não pode mais ser usado por engano."""
    raiz = caminhos.pasta_raiz()
    guarda = raiz / "antes_de_usuarios" / f"{datetime.now():%Y-%m-%d_%H%M%S}"
    guarda.mkdir(parents=True, exist_ok=True)
    for p in arquivos:
        try:
            shutil.move(str(p), str(guarda / p.name))
        except OSError:  # arquivo em uso: a cópia já está conferida, o original fica onde está
            pass
