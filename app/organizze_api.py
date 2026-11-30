"""Cliente da API REST v2 do Organizze, SOMENTE LEITURA.

Adaptado de uma cópia de organizze-app/app/organizze_api.py: as credenciais vêm do Gerenciador
de Credenciais do Windows (app/credenciais.py) e os métodos de escrita foram removidos.
Regras da API: Basic auth (e-mail + token), User-Agent obrigatório (senão 400),
/transactions corta em 500 itens sem avisar (buscar mês a mês), valores em *_cents.
"""
from __future__ import annotations

from typing import Any

import requests

BASE = "https://api.organizze.com.br/rest/v2"


class ErroOrganizze(Exception):
    """Erro da API já explicado em português."""


class OrganizzeAPI:
    def __init__(self, email: str, token: str, timeout: int = 30):
        if not email or not token:
            raise ErroOrganizze("Configure o e-mail e o token do Organizze em Configurações.")
        self.sessao = requests.Session()
        self.sessao.auth = (email, token)
        self.sessao.headers.update({"User-Agent": f"ControleFinanceiro ({email})"})
        self.timeout = timeout

    def get(self, caminho: str, **params: Any) -> Any:
        try:
            r = self.sessao.get(BASE + caminho, timeout=self.timeout,
                                params={k: v for k, v in params.items() if v is not None})
        except requests.RequestException as e:
            raise ErroOrganizze(f"Sem conexão com a API do Organizze ({e.__class__.__name__}). "
                                "Verifique a internet e tente de novo.") from e
        if r.status_code == 401:
            raise ErroOrganizze("Não autorizado (401): confira o e-mail e o token em Configurações. Se precisar, "
                                "gere um token novo em app.organizze.com.br/configuracoes/api-keys.")
        if r.status_code == 404:
            raise ErroOrganizze(f"Não encontrado (404): {caminho}")
        if r.status_code >= 400:
            raise ErroOrganizze(f"Erro {r.status_code} da API do Organizze em {caminho}: {r.text[:200]}")
        return r.json() if r.content else None

    # ---------- leitura
    def cartoes(self) -> list[dict]:
        return self.get("/credit_cards")

    def categorias(self) -> list[dict]:
        return self.get("/categories")

    def faturas(self, cartao_id: int, inicio: str | None = None, fim: str | None = None) -> list[dict]:
        return self.get(f"/credit_cards/{cartao_id}/invoices", start_date=inicio, end_date=fim)

    def fatura(self, cartao_id: int, fatura_id: int) -> dict:
        return self.get(f"/credit_cards/{cartao_id}/invoices/{fatura_id}")

    def orcamentos(self, ano: int) -> list[dict]:
        return self.get(f"/budgets/{ano}")

    def transacoes(self, inicio: str, fim: str) -> list[dict]:
        """Atenção: corta em 500 itens. Chame mês a mês."""
        return self.get("/transactions", start_date=inicio, end_date=fim)
