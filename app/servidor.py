"""Servidor local (127.0.0.1) que entrega a interface HTML/JS e a API JSON.

Proteções (as mesmas ideias do organizze-app): Host precisa ser local, toda chamada
que altera dados (POST) exige o X-Token aleatório criado a cada abertura, respostas
grandes vão em gzip.
"""
from __future__ import annotations

import gzip
import json
import mimetypes
import secrets
import socket
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

from app import api, api_importar_fatura, api_mes, api_orcamento, api_organizze, api_painel  # noqa: F401  (rotas)
from app.caminhos import WEB
from app.db import conectar
from app.importar_fatura import completar_fixas

HOST = "127.0.0.1"
PORTA_PADRAO = 8502
TOKEN = secrets.token_urlsafe(24)
_local = threading.local()


def _con():
    if getattr(_local, "con", None) is None:
        _local.con = conectar()
    return _local.con


class Manipulador(BaseHTTPRequestHandler):
    server_version = "ControleFinanceiro"
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):  # silencioso
        pass

    # ---------------- respostas
    def _enviar(self, status: int, corpo: bytes, tipo: str) -> None:
        if len(corpo) > 1024 and "gzip" in (self.headers.get("Accept-Encoding") or ""):
            corpo = gzip.compress(corpo, 6)
            self.send_response(status)
            self.send_header("Content-Encoding", "gzip")
        else:
            self.send_response(status)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(corpo)

    def _json(self, status: int, dados) -> None:
        self._enviar(status, json.dumps(dados, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _host_ok(self) -> bool:
        porta = self.server.server_address[1]
        return self.headers.get("Host") in (f"127.0.0.1:{porta}", f"localhost:{porta}")

    # ---------------- GET
    def do_GET(self):
        if not self._host_ok():
            return self._json(403, {"erro": "Host não permitido"})
        url = urlparse(self.path)
        if url.path.startswith("/api/"):
            return self._api("GET", url)
        caminho = "index.html" if url.path in ("/", "") else url.path.lstrip("/")
        arq = (WEB / caminho).resolve()
        if WEB.resolve() not in arq.parents or not arq.is_file():
            return self._json(404, {"erro": "não encontrado"})
        corpo = arq.read_bytes()
        if arq.name == "index.html":
            corpo = corpo.replace(b"{{TOKEN}}", TOKEN.encode())
        tipo = mimetypes.guess_type(arq.name)[0] or "application/octet-stream"
        if tipo.startswith("text/") or tipo.endswith("javascript"):
            tipo += "; charset=utf-8"
        self._enviar(200, corpo, tipo)

    # ---------------- POST
    def do_POST(self):
        if not self._host_ok():
            return self._json(403, {"erro": "Host não permitido"})
        if self.headers.get("X-Token") != TOKEN:
            return self._json(403, {"erro": "Token inválido: recarregue a página."})
        origem = self.headers.get("Origin")
        porta = self.server.server_address[1]
        if origem and origem not in (f"http://127.0.0.1:{porta}", f"http://localhost:{porta}"):
            return self._json(403, {"erro": "Origem não permitida"})
        self._api("POST", urlparse(self.path))

    def _api(self, metodo: str, url) -> None:
        rota = api.ROTAS.get((metodo, url.path))
        if rota is None:
            return self._json(404, {"erro": f"rota desconhecida: {url.path}"})
        params = {k: v[-1] for k, v in parse_qs(url.query).items()}
        corpo = None
        if metodo == "POST":
            n = int(self.headers.get("Content-Length") or 0)
            bruto = self.rfile.read(n) if n else b""
            if (self.headers.get("Content-Type") or "").startswith("application/json"):
                corpo = json.loads(bruto or b"null")
            else:
                corpo = {"bytes": bruto, "nome": unquote(self.headers.get("X-Arquivo", ""))}
        try:
            con = _con()
            completar_fixas(con)  # antes de qualquer tela, para nenhuma mostrar mês faltando
            self._json(200, rota(con, params, corpo))
        except api.ErroUsuario as e:
            self._json(400, {"erro": str(e)})
        except Exception as e:  # erro inesperado: mostra a mensagem, registra o detalhe
            traceback.print_exc()
            self._json(500, {"erro": f"Erro inesperado: {e}"})


class Servidor(ThreadingHTTPServer):
    allow_reuse_address = False
    daemon_threads = True

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def _backups_diarios() -> None:
    """Backup ao abrir e, com o app aberto, uma verificação por hora (cria só um por dia)."""
    from app.backup import backup_diario, backup_extra
    while True:
        con = None
        try:
            con = conectar()
            try:
                backup_diario(con)
            finally:  # falha no local não impede o extra
                backup_extra(con)
        except Exception:  # backup nunca derruba o app (pasta extra offline inclusive)
            traceback.print_exc()
        finally:
            if con is not None:
                con.close()
        threading.Event().wait(3600)


def iniciar(porta: int = PORTA_PADRAO, backup: bool = True) -> Servidor:
    """Sobe o servidor numa thread. Se a porta estiver ocupada, usa uma porta livre."""
    if backup:
        threading.Thread(target=_backups_diarios, daemon=True).start()
    try:
        srv = Servidor((HOST, porta), Manipulador)
    except OSError:
        srv = Servidor((HOST, 0), Manipulador)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


if __name__ == "__main__":
    s = iniciar()
    print(f"Controle Financeiro em http://{HOST}:{s.server_address[1]}  (Ctrl+C para sair)")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
