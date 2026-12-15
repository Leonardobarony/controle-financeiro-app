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
import time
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
    return {"id": c["id"], "nome": c["nome"], "email": c["email"], "dono": bool(c["dono"]),
            "trocar_senha": bool(c.get("provisoria")),
            "tem_codigo": bool(c.get("recuperacao")) if c["dono"] else None}


# ---------------------------------------------------------------- limite de tentativas
FALHAS_ATE_BLOQUEAR = 5   # erros seguidos de senha numa conta
ESPERA_BASE, ESPERA_MAX = 30, 900  # segundos: 30, 60, 120... até 15 minutos


def _agora() -> float:
    return time.time()


def _restante(conta: dict) -> int:
    return max(0, int(conta.get("bloqueado_ate", 0) - _agora() + 0.999))


def _texto_espera(seg: int) -> str:
    return f"{seg} s" if seg < 90 else f"{(seg + 59) // 60} min"


def _checar_bloqueio(conta: dict) -> None:
    seg = _restante(conta)
    if seg:
        raise ValueError(f"Muitas tentativas erradas. Tente de novo em {_texto_espera(seg)}.")


def _falhou(contas: list[dict], conta: dict, msg: str) -> None:
    """Conta o erro (guardado no arquivo: fechar o app não zera) e levanta a mensagem, ou o bloqueio."""
    conta["falhas"] = conta.get("falhas", 0) + 1
    if conta["falhas"] >= FALHAS_ATE_BLOQUEAR:
        espera = min(ESPERA_BASE * 2 ** (conta["falhas"] - FALHAS_ATE_BLOQUEAR), ESPERA_MAX)
        conta["bloqueado_ate"] = _agora() + espera
    _gravar(contas)
    _checar_bloqueio(conta)
    raise ValueError(msg)


def _zerar_falhas(contas: list[dict], conta: dict) -> None:
    if conta.get("falhas") or conta.get("bloqueado_ate"):
        conta["falhas"], conta["bloqueado_ate"] = 0, 0
        _gravar(contas)


def _conferir(contas: list[dict], conta: dict, senha: str, msg: str) -> None:
    """Senha de uma conta existente, respeitando e contando as tentativas."""
    _checar_bloqueio(conta)
    if not hmac.compare_digest(_hash(senha or "", bytes.fromhex(conta["sal"])), bytes.fromhex(conta["hash"])):
        _falhou(contas, conta, msg)
    _zerar_falhas(contas, conta)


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


def _definir_senha(conta: dict, senha: str) -> None:
    sal = secrets.token_bytes(16)
    conta["sal"], conta["hash"], conta["scrypt"] = sal.hex(), _hash(senha, sal).hex(), [_N, _R, _P]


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
        codigo = _sortear_codigo(conta)
        destino = caminhos.pasta_raiz() / "usuarios" / conta["id"]
        try:
            migrou = _migrar_banco_antigo(destino)
            _gravar([conta])  # por último: se algo falhar antes, o app continua como estava
        except Exception:
            shutil.rmtree(destino, ignore_errors=True)
            raise
        if migrou:
            _guardar_original(migrou)
        return {**_publica(conta), "codigo_recuperacao": codigo}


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
    with _trava:
        contas = _ler()
        email = normalizar_email(email)
        conta = next((c for c in contas if c["email"] == email), None)
        if not conta:
            _hash(senha or "", b"\0" * 16)  # gasta o mesmo tempo mesmo sem conta
            raise ValueError("E-mail ou senha incorretos.")
        _conferir(contas, conta, senha, "E-mail ou senha incorretos.")
        return _publica(conta)


def trocar_senha(conta_id: str, atual: str, nova: str) -> None:
    with _trava:
        contas = _ler()
        conta = next((c for c in contas if c["id"] == conta_id), None)
        if not conta:
            raise ValueError("Conta não encontrada.")
        _conferir(contas, conta, atual, "A senha atual não confere.")
        _validar_senha(nova)
        _definir_senha(conta, nova)
        conta["provisoria"] = False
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
        _conferir(contas, quem, senha, "A sua senha não confere.")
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


# ---------------------------------------------------------------- redefinir senha e código de recuperação
_ALFABETO = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sem 0/O, 1/I: o código é copiado à mão


def _normalizar_codigo(codigo: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (codigo or "").upper())


def _sortear_codigo(conta: dict) -> str:
    """Código novo para o dono (16 caracteres). Fica só o hash; o texto aparece uma única vez."""
    puro = "".join(secrets.choice(_ALFABETO) for _ in range(16))
    sal = secrets.token_bytes(16)
    conta["recuperacao"] = {"sal": sal.hex(), "hash": _hash(puro, sal).hex(),
                            "em": datetime.now().isoformat(timespec="minutes")}
    return "-".join(puro[i:i + 4] for i in range(0, 16, 4))


def gerar_codigo(conta_id: str, senha: str) -> str:
    """Novo código de recuperação do dono (o anterior deixa de valer)."""
    with _trava:
        contas = _ler()
        conta = next((c for c in contas if c["id"] == conta_id), None)
        if not conta or not conta["dono"]:
            raise ValueError("Só o dono do app tem código de recuperação.")
        _conferir(contas, conta, senha, "A sua senha não confere.")
        codigo = _sortear_codigo(conta)
        _gravar(contas)
        return codigo


def recuperar_dono(email: str, codigo: str, nova: str) -> str:
    """Dono que esqueceu a senha: define uma nova com o código de recuperação. O código usado deixa de
    valer e um novo é devolvido (mostrado uma vez). Os erros contam para o limite de tentativas."""
    with _trava:
        contas = _ler()
        conta = next((c for c in contas if c["email"] == normalizar_email(email) and c["dono"]), None)
        if not conta or not conta.get("recuperacao"):
            raise ValueError("Este código de recuperação não confere.")
        _checar_bloqueio(conta)
        rec = conta["recuperacao"]
        if not hmac.compare_digest(_hash(_normalizar_codigo(codigo), bytes.fromhex(rec["sal"])), bytes.fromhex(rec["hash"])):
            _falhou(contas, conta, "Este código de recuperação não confere.")
        _validar_senha(nova)
        _definir_senha(conta, nova)
        conta["provisoria"] = False
        conta["falhas"], conta["bloqueado_ate"] = 0, 0
        novo = _sortear_codigo(conta)
        _gravar(contas)
        return novo


def redefinir(alvo_id: str, quem_id: str, senha_do_dono: str, provisoria: str) -> None:
    """O dono define uma senha provisória para outra pessoa (esqueceu a dela). No próximo acesso a pessoa
    escolhe a sua; o dono nunca vê a senha antiga. Também libera a conta se estiver bloqueada."""
    with _trava:
        contas = _ler()
        quem = next((c for c in contas if c["id"] == quem_id), None)
        alvo = next((c for c in contas if c["id"] == alvo_id), None)
        if not quem or not alvo:
            raise ValueError("Conta não encontrada.")
        if not quem["dono"]:
            raise ValueError("Só o dono do app pode redefinir a senha de outra pessoa.")
        if alvo["dono"]:
            raise ValueError("A senha do dono se troca em Trocar a minha senha ou pelo código de recuperação.")
        _conferir(contas, quem, senha_do_dono, "A sua senha não confere.")
        _validar_senha(provisoria)
        _definir_senha(alvo, provisoria)
        alvo["provisoria"] = True
        alvo["falhas"], alvo["bloqueado_ate"] = 0, 0
        _gravar(contas)


def definir_nova_senha(conta_id: str, nova: str) -> None:
    """Depois de uma redefinição pelo dono: a pessoa, já dentro, escolhe a senha dela."""
    with _trava:
        contas = _ler()
        conta = next((c for c in contas if c["id"] == conta_id), None)
        if not conta or not conta.get("provisoria"):
            raise ValueError("Não há senha provisória para trocar.")
        _validar_senha(nova)
        _definir_senha(conta, nova)
        conta["provisoria"] = False
        _gravar(contas)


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
