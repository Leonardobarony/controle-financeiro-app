"""Preferência de tema (claro ou escuro) guardada no banco da conta."""
import pytest

from app import api
from app.api import ROTAS, ErroUsuario


def test_tema_comeca_claro_e_guarda_a_escolha(con):
    ler, gravar = ROTAS[("GET", "/api/tema")], ROTAS[("POST", "/api/tema")]
    assert ler(con, {}, None) == {"tema": "claro"}
    assert gravar(con, {}, {"tema": "escuro"}) == {"tema": "escuro"}
    assert ler(con, {}, None) == {"tema": "escuro"}
    gravar(con, {}, {"tema": "claro"})
    assert ler(con, {}, None) == {"tema": "claro"}


def test_tema_desconhecido_e_recusado(con):
    with pytest.raises(ErroUsuario):
        ROTAS[("POST", "/api/tema")](con, {}, {"tema": "rosa"})
    assert ("GET", "/api/tema") not in api.PUBLICAS  # só depois de entrar
