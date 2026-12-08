"""Cópia de segurança antes de cada importação de planilha, Desfazer e Refazer."""
import sqlite3
from pathlib import Path

import pytest

from app import api, backup, importar_planilha as imp
from tests.conftest import criar_planilha
from tests.test_orcamento import novo_item


def foto(con) -> list[str]:
    """Todo o conteúdo do banco, para comparar estados."""
    return list(con.iterdump())


def plan(tmp_path, nome, valor):
    return criar_planilha(tmp_path / nome, valor_item_a=valor)


def test_importacao_aparece_nas_recentes_com_arquivo_e_ano(con, planilha):
    imp.importar(con, planilha)
    [r] = backup.listar_importacoes()
    assert (r["arquivo"], r["ano"]) == ("planilha_teste.xlsx", 2030)
    assert r["feito_em"] and r["pode_desfazer"] and not r["desfeita"] and not r["pode_refazer"]


def test_desfazer_volta_o_banco_inteiro_inclusive_o_feito_depois(con, tmp_path):
    imp.importar(con, plan(tmp_path, "um.xlsx", 100))
    antes = foto(con)
    imp.importar(con, plan(tmp_path, "dois.xlsx", 999))
    novo_item(con, "Criado depois", "essencial", ["1"])
    backup.desfazer_importacao(con, backup.listar_importacoes()[0]["id"])
    assert foto(con) == antes
    topo = backup.listar_importacoes()[0]
    assert topo["desfeita"] and topo["pode_refazer"] and not topo["pode_desfazer"]


def test_refazer_devolve_o_estado_de_antes_de_desfazer(con, planilha):
    imp.importar(con, planilha)
    depois = foto(con)
    ident = backup.listar_importacoes()[0]["id"]
    backup.desfazer_importacao(con, ident)
    backup.refazer_importacao(con, ident)
    assert foto(con) == depois
    [r] = backup.listar_importacoes()
    assert r["pode_desfazer"] and not r["desfeita"]


def test_desfazer_so_na_mais_recente_e_depois_na_anterior(con, tmp_path):
    vazio = foto(con)
    imp.importar(con, plan(tmp_path, "um.xlsx", 100))
    imp.importar(con, plan(tmp_path, "dois.xlsx", 999))
    nova, velha = backup.listar_importacoes()
    assert (nova["arquivo"], velha["arquivo"]) == ("dois.xlsx", "um.xlsx")
    with pytest.raises(ValueError):
        backup.desfazer_importacao(con, velha["id"])
    backup.desfazer_importacao(con, nova["id"])
    backup.desfazer_importacao(con, velha["id"])
    assert foto(con) == vazio
    # refazer segue a ordem inversa: a última desfeita volta primeiro
    nova, velha = backup.listar_importacoes()
    assert velha["pode_refazer"] and not nova["pode_refazer"]
    backup.refazer_importacao(con, velha["id"])
    assert backup.listar_importacoes()[0]["pode_refazer"]


def test_importar_de_novo_tira_a_desfeita_da_lista(con, tmp_path):
    imp.importar(con, plan(tmp_path, "um.xlsx", 100))
    imp.importar(con, plan(tmp_path, "dois.xlsx", 200))
    desfeita = backup.listar_importacoes()[0]["id"]
    backup.desfazer_importacao(con, desfeita)
    imp.importar(con, plan(tmp_path, "tres.xlsx", 300))
    assert [r["arquivo"] for r in backup.listar_importacoes()] == ["tres.xlsx", "um.xlsx"]
    assert sorted(p.suffix for p in backup.pasta_importacoes().iterdir()) == [".db", ".db", ".json", ".json"]
    with pytest.raises(ValueError):
        backup.refazer_importacao(con, desfeita)


def test_desfeitas_nao_ocupam_as_vagas_das_copias_uteis(con, tmp_path):
    imp.importar(con, plan(tmp_path, "boa.xlsx", 100))
    for n in range(5):
        imp.importar(con, plan(tmp_path, f"erro{n}.xlsx", 200 + n))
        backup.desfazer_importacao(con, backup.listar_importacoes()[0]["id"])
    imp.importar(con, plan(tmp_path, "final.xlsx", 300))
    assert [r["arquivo"] for r in backup.listar_importacoes()] == ["final.xlsx", "boa.xlsx"]


def test_a_copia_e_feita_com_a_gravacao_bloqueada(con, planilha, monkeypatch):
    """Nada pode ser gravado por outra parte do app entre a cópia e a importação."""
    original = backup._copiar
    banco = con.execute("PRAGMA database_list").fetchone()["file"]
    visto = []

    def copiar(origem, alvo):
        outra = sqlite3.connect(banco, timeout=0)
        try:
            outra.execute("BEGIN IMMEDIATE")
            outra.execute("ROLLBACK")
            visto.append("livre")
        except sqlite3.OperationalError:
            visto.append("bloqueado")
        finally:
            outra.close()
        original(origem, alvo)

    monkeypatch.setattr(backup, "_copiar", copiar)
    imp.importar(con, planilha)
    assert visto == ["bloqueado"]


def test_falha_ao_registrar_nao_vira_erro_numa_importacao_ja_gravada(con, planilha, monkeypatch):
    def disco_cheio(*a):
        raise OSError("disco cheio")
    monkeypatch.setattr(backup, "_gravar_registro", disco_cheio)
    rel = imp.importar(con, planilha)
    assert con.execute("SELECT COUNT(*) FROM itens").fetchone()[0]
    assert any("não vai ser possível desfazer" in a for a in rel["avisos"])
    assert list(backup.pasta_importacoes().iterdir()) == []


def test_falha_ao_apagar_copia_antiga_nao_derruba_a_importacao(con, tmp_path, monkeypatch):
    for n in range(5):
        imp.importar(con, plan(tmp_path, f"p{n}.xlsx", 100 + n))
    original = Path.unlink

    def em_uso(self, *a, **k):
        if self.suffix == ".db" and self.parent == backup.pasta_importacoes():
            raise PermissionError("arquivo em uso")
        return original(self, *a, **k)

    monkeypatch.setattr(Path, "unlink", em_uso)
    imp.importar(con, plan(tmp_path, "p5.xlsx", 200))
    assert backup.listar_importacoes()[0]["arquivo"] == "p5.xlsx"


def test_registro_ilegivel_e_ignorado_na_lista(con, planilha):
    imp.importar(con, planilha)
    (backup.pasta_importacoes() / "importacao_99999999-000000-000000.json").write_text("", encoding="utf-8")
    [r] = backup.listar_importacoes()
    assert r["arquivo"] == "planilha_teste.xlsx" and r["pode_desfazer"]


def test_guarda_so_as_cinco_ultimas(con, tmp_path):
    for n in range(7):
        imp.importar(con, plan(tmp_path, f"p{n}.xlsx", 100 + n))
    assert [r["arquivo"] for r in backup.listar_importacoes()] == [f"p{n}.xlsx" for n in (6, 5, 4, 3, 2)]
    assert len(list(backup.pasta_importacoes().glob("*.db"))) == 5


def test_importacao_que_falha_nao_deixa_copia(con, planilha, monkeypatch):
    def quebrar(*a, **k):
        raise RuntimeError("falha no meio da gravação")
    monkeypatch.setattr(imp, "resumo", quebrar)
    antes = foto(con)
    with pytest.raises(RuntimeError):
        imp.importar(con, planilha)
    assert foto(con) == antes
    assert backup.listar_importacoes() == []
    assert list(backup.pasta_importacoes().glob("*.db")) == []


def test_copia_apagada_nao_altera_o_banco(con, planilha):
    imp.importar(con, planilha)
    depois = foto(con)
    ident = backup.listar_importacoes()[0]["id"]
    (backup.pasta_importacoes() / f"{ident}.db").unlink()
    with pytest.raises(ValueError):
        backup.desfazer_importacao(con, ident)
    assert foto(con) == depois


def test_rotas_listam_e_desfazem(con, planilha):
    antes = foto(con)
    imp.importar(con, planilha)
    [r] = api.ROTAS[("GET", "/api/importacoes")](con, {}, None)
    assert api.ROTAS[("POST", "/api/importacoes/desfazer")](con, {}, {"id": r["id"]})[0]["desfeita"]
    assert foto(con) == antes
    assert not api.ROTAS[("POST", "/api/importacoes/refazer")](con, {}, {"id": r["id"]})[0]["desfeita"]
    with pytest.raises(api.ErroUsuario):
        api.ROTAS[("POST", "/api/importacoes/desfazer")](con, {}, {"id": "../fora"})
