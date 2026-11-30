"""Ponto de entrada do app: sobe o servidor local e abre a janela própria (pywebview).

Uso: python -m app.principal [--navegador]
"""
from __future__ import annotations

import argparse
import threading
import webbrowser

from app.servidor import HOST, iniciar


def main() -> None:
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
            webview.create_window("Controle Financeiro", url, width=1360, height=860, min_size=(1000, 640))
            webview.start()
            return
    print(f"Controle Financeiro em {url}  (Ctrl+C para sair)")
    webbrowser.open(url)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
