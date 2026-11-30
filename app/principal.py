"""Ponto de entrada do app: sobe o servidor local e abre a janela própria (pywebview).

Uso: python -m app.principal [--navegador]
"""
from __future__ import annotations

import argparse
import logging
import sys
import threading
import webbrowser

from app.servidor import HOST, iniciar


def _registrar_log() -> None:
    """No executável sem console não há stdout/stderr: erros vão para app.log na pasta de dados."""
    if sys.stderr is None or sys.stdout is None or getattr(sys, "frozen", False):
        from app.caminhos import pasta_dados
        arq = open(pasta_dados() / "app.log", "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = arq
        logging.basicConfig(stream=arq, level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
        logging.info("abrindo o app")


def main() -> None:
    _registrar_log()
    ap = argparse.ArgumentParser(description="Controle Financeiro")
    ap.add_argument("--navegador", action="store_true", help="abre no navegador em vez da janela própria")
    a = ap.parse_args()
    srv = iniciar()
    url = f"http://{HOST}:{srv.server_address[1]}/"
    if not a.navegador:
        try:
            import webview
        except ImportError:
            a.navegador = True
        else:
            logging.info("servidor em %s", url)
            webview.create_window("Controle Financeiro", url, width=1360, height=860, min_size=(1000, 640))
            webview.start()
            logging.info("janela fechada")
            return
    print(f"Controle Financeiro em {url}  (Ctrl+C para sair)")
    webbrowser.open(url)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
