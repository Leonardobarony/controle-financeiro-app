"""Contas de quem usa o app: cadastro, entrada, isolamento dos dados e migração do banco antigo."""
from __future__ import annotations

import json
import sqlite3

import pytest

from app import api, api_usuarios, caminhos, usuarios
from app.api import ErroUsuario
from app.db import conectar


@pytest.fixture(autouse=True)
def pasta(tmp_path, monkeypatch):
    monkeypatch.setenv("CF_DADOS", str(tmp_path))
    caminhos.definir_conta(None)
    yield tmp_path
    caminhos.definir_conta(None)


def post(rota, corpo=None):
    return api.ROTAS[("POST", rota)](None, {}, corpo or {})


def dono():
    return post("/api/dono", {"nome": "Pessoa A", "email": "A@Exemplo.test", "senha": "senha-forte-1"})


def criar_banco_antigo(raiz):
    con = conectar(raiz / "controle_financeiro.db")
    con.execute("INSERT INTO itens(nome, grupo) VALUES ('Item antigo', 'essencial')")
    con.close()
    (raiz / "backups").mkdir()
    (raiz / "backups" / "controle_financeiro_2030-01-01.db").write_bytes(b"x")


def test_primeira_abertura_pede_o_cadastro_do_dono(pasta):
    s = api.ROTAS[("GET", "/api/sessao")](None, {}, None)
    assert s["primeira_abertura"] and s["usuario"] is None and not s["banco_antigo"]


def test_dono_cadastrado_entra_e_a_senha_nao_fica_no_arquivo(pasta):
    u = dono()
    assert u["dono"] and u["email"] == "a@exemplo.test" and caminhos.conta_ativa() == u["id"]
    texto = (pasta / "usuarios.json").read_text(encoding="utf-8")
    assert "senha-forte-1" not in texto and json.loads(texto)["contas"][0]["hash"]


def test_so_a_primeira_conta_e_do_dono_e_depois_so_o_dono_cadastra(pasta):
    dono()
    with pytest.raises(ErroUsuario):
        post("/api/dono", {"nome": "Pessoa B", "email": "b@exemplo.test", "senha": "outra-senha-1"})
    b = post("/api/usuarios/cadastrar", {"nome": "Pessoa B", "email": "b@exemplo.test", "senha": "outra-senha-1"})
    assert not b["dono"]
    post("/api/entrar", {"email": "b@exemplo.test", "senha": "outra-senha-1"})
    with pytest.raises(ErroUsuario):
        post("/api/usuarios/cadastrar", {"nome": "Pessoa C", "email": "c@exemplo.test", "senha": "outra-senha-1"})


def test_validacoes_de_nome_email_e_senha(pasta):
    for corpo in ({"nome": "A", "email": "a@exemplo.test", "senha": "12345678"},
                  {"nome": "Pessoa", "email": "sem-arroba", "senha": "12345678"},
                  {"nome": "Pessoa", "email": "a@exemplo.test", "senha": "curta"}):
        with pytest.raises(ErroUsuario):
            post("/api/dono", corpo)
    assert not usuarios.existe_alguma()
    dono()
    with pytest.raises(ErroUsuario, match="e-mail"):  # repetido, sem diferenciar maiúsculas
        post("/api/usuarios/cadastrar", {"nome": "Outra", "email": "a@EXEMPLO.test", "senha": "12345678"})
    ok = post("/api/usuarios/cadastrar", {"nome": "Pessoa A", "email": "outro@exemplo.test", "senha": "12345678"})
    assert ok["nome"] == "Pessoa A"  # nome repetido é aceito


def test_entrar_erra_com_a_mesma_mensagem_para_email_e_senha(pasta):
    dono()
    post("/api/sair")
    msgs = set()
    for corpo in ({"email": "a@exemplo.test", "senha": "errada-errada"}, {"email": "nao@exemplo.test", "senha": "12345678"}):
        with pytest.raises(ErroUsuario) as e:
            post("/api/entrar", corpo)
        msgs.add(str(e.value))
    assert msgs == {"E-mail ou senha incorretos."} and caminhos.conta_ativa() is None
    assert post("/api/entrar", {"email": " A@exemplo.test ", "senha": "senha-forte-1"})["nome"] == "Pessoa A"


def test_mesma_senha_gera_hashes_diferentes(pasta):
    dono()
    post("/api/usuarios/cadastrar", {"nome": "Pessoa B", "email": "b@exemplo.test", "senha": "senha-forte-1"})
    c = json.loads((pasta / "usuarios.json").read_text(encoding="utf-8"))["contas"]
    assert c[0]["hash"] != c[1]["hash"] and c[0]["sal"] != c[1]["sal"]


def test_trocar_a_senha_exige_a_atual(pasta):
    dono()
    with pytest.raises(ErroUsuario, match="atual"):
        post("/api/usuarios/senha", {"atual": "errada-errada", "nova": "nova-senha-1"})
    with pytest.raises(ErroUsuario, match="8"):
        post("/api/usuarios/senha", {"atual": "senha-forte-1", "nova": "curta"})
    post("/api/usuarios/senha", {"atual": "senha-forte-1", "nova": "nova-senha-1"})
    post("/api/sair")
    with pytest.raises(ErroUsuario):
        post("/api/entrar", {"email": "a@exemplo.test", "senha": "senha-forte-1"})
    post("/api/entrar", {"email": "a@exemplo.test", "senha": "nova-senha-1"})


def test_cada_conta_tem_o_proprio_banco_e_backups(pasta):
    a = dono()
    conectar().execute("INSERT INTO itens(nome, grupo) VALUES ('Só da A', 'essencial')")
    pasta_a = caminhos.pasta_dados()
    b = post("/api/usuarios/cadastrar", {"nome": "Pessoa B", "email": "b@exemplo.test", "senha": "12345678"})
    post("/api/sair")
    post("/api/entrar", {"email": "b@exemplo.test", "senha": "12345678"})
    assert caminhos.pasta_dados() != pasta_a
    assert caminhos.pasta_dados().name == b["id"] and pasta_a.name == a["id"]
    assert conectar().execute("SELECT COUNT(*) FROM itens").fetchone()[0] == 0
    assert caminhos.pasta_backups().parent == caminhos.pasta_dados()
    post("/api/sair")
    post("/api/entrar", {"email": "a@exemplo.test", "senha": "senha-forte-1"})
    assert conectar().execute("SELECT nome FROM itens").fetchone()[0] == "Só da A"


def test_com_contas_e_sem_ninguem_logado_nao_ha_banco(pasta):
    dono()
    post("/api/sair")
    with pytest.raises(RuntimeError):
        caminhos.arquivo_banco()


def test_banco_antigo_vira_o_do_dono_e_o_original_e_guardado(pasta):
    criar_banco_antigo(pasta)
    assert api.ROTAS[("GET", "/api/sessao")](None, {}, None)["banco_antigo"]
    u = dono()
    assert conectar().execute("SELECT nome FROM itens").fetchone()[0] == "Item antigo"
    assert (caminhos.pasta_backups() / "controle_financeiro_2030-01-01.db").exists()
    assert caminhos.pasta_dados() == pasta / "usuarios" / u["id"]
    assert not (pasta / "controle_financeiro.db").exists() and not (pasta / "backups").exists()
    guardado = list((pasta / "antes_de_usuarios").glob("*/controle_financeiro.db"))
    assert len(guardado) == 1
    assert sqlite3.connect(guardado[0]).execute("SELECT nome FROM itens").fetchone()[0] == "Item antigo"


def test_falha_na_migracao_deixa_tudo_como_estava(pasta, monkeypatch):
    criar_banco_antigo(pasta)
    monkeypatch.setattr(usuarios, "_gravar", lambda contas: (_ for _ in ()).throw(OSError("disco cheio")))
    with pytest.raises(OSError):
        dono()
    assert (pasta / "controle_financeiro.db").exists() and (pasta / "backups").exists()
    assert not (pasta / "usuarios.json").exists() and not (pasta / "usuarios").exists() or not any((pasta / "usuarios").iterdir())
    assert caminhos.pasta_dados() == pasta  # sem contas, o app continua como antes


def test_sem_banco_antigo_o_dono_comeca_com_banco_novo(pasta):
    dono()
    assert conectar().execute("SELECT COUNT(*) FROM itens").fetchone()[0] == 0


def test_rotas_exigem_entrar_exceto_as_publicas(pasta):
    publicas = {r for (m, r) in api.PUBLICAS}
    assert publicas == {"/api/sessao", "/api/dono", "/api/entrar", "/api/recuperar"}
    from app import servidor
    srv = servidor.iniciar(porta=0, backup=False)
    try:
        import urllib.error
        import urllib.request
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(base + "/api/estado")
        assert e.value.code == 401
        with urllib.request.urlopen(base + "/api/sessao") as r:
            assert json.load(r)["primeira_abertura"] is True
    finally:
        srv.shutdown()
        srv.server_close()


def test_so_o_dono_ve_a_lista(pasta):
    dono()
    assert len(api.ROTAS[("GET", "/api/usuarios")](None, {}, None)) == 1
    post("/api/usuarios/cadastrar", {"nome": "Pessoa B", "email": "b@exemplo.test", "senha": "12345678"})
    post("/api/sair")
    post("/api/entrar", {"email": "b@exemplo.test", "senha": "12345678"})
    with pytest.raises(ErroUsuario):
        api.ROTAS[("GET", "/api/usuarios")](None, {}, None)


# ---------------------------------------------------------------- excluir conta
def inserir_item(nome):
    c = conectar()
    c.execute("INSERT INTO itens(nome, grupo) VALUES (?, 'essencial')", (nome,))
    c.close()  # conexão aberta trava a pasta no Windows


def nome_do_item():
    c = conectar()
    try:
        return c.execute("SELECT nome FROM itens").fetchone()[0]
    finally:
        c.close()


def duas_contas():
    a = dono()
    b = post("/api/usuarios/cadastrar", {"nome": "Pessoa B", "email": "b@exemplo.test", "senha": "outra-senha-1"})
    inserir_item("Só da A")
    post("/api/sair")
    post("/api/entrar", {"email": "b@exemplo.test", "senha": "outra-senha-1"})
    inserir_item("Só da B")
    post("/api/sair")
    return a, b


def test_dono_exclui_outra_conta_e_os_dados_dela_ficam_guardados(pasta):
    a, b = duas_contas()
    post("/api/entrar", {"email": "a@exemplo.test", "senha": "senha-forte-1"})
    r = post("/api/usuarios/excluir", {"id": b["id"], "senha": "senha-forte-1", "email": "B@exemplo.test"})
    assert r == {"ok": True, "saiu": False}
    assert [u["email"] for u in usuarios.listar()] == ["a@exemplo.test"]
    assert not (pasta / "usuarios" / b["id"]).exists()
    guardado = list((pasta / "usuarios_excluidos").glob(f"{b['id']}_*/controle_financeiro.db"))
    assert len(guardado) == 1
    assert sqlite3.connect(guardado[0]).execute("SELECT nome FROM itens").fetchone()[0] == "Só da B"
    assert nome_do_item() == "Só da A"  # a do dono segue intacta
    post("/api/sair")
    with pytest.raises(ErroUsuario):
        post("/api/entrar", {"email": "b@exemplo.test", "senha": "outra-senha-1"})


def test_pessoa_exclui_a_propria_conta_e_sai(pasta):
    a, b = duas_contas()
    post("/api/entrar", {"email": "b@exemplo.test", "senha": "outra-senha-1"})
    r = post("/api/usuarios/excluir", {"senha": "outra-senha-1", "email": "b@exemplo.test"})
    assert r["saiu"] is True and caminhos.conta_ativa() is None
    assert [u["email"] for u in usuarios.listar()] == ["a@exemplo.test"]


def test_exclusao_exige_senha_e_email_certos(pasta):
    a, b = duas_contas()
    post("/api/entrar", {"email": "a@exemplo.test", "senha": "senha-forte-1"})
    with pytest.raises(ErroUsuario, match="senha"):
        post("/api/usuarios/excluir", {"id": b["id"], "senha": "errada-errada", "email": "b@exemplo.test"})
    with pytest.raises(ErroUsuario, match="e-mail"):
        post("/api/usuarios/excluir", {"id": b["id"], "senha": "senha-forte-1", "email": "outro@exemplo.test"})
    assert len(usuarios.listar()) == 2 and (pasta / "usuarios" / b["id"]).exists()


def test_a_conta_do_dono_nao_pode_ser_excluida_e_pessoa_nao_exclui_outra(pasta):
    a, b = duas_contas()
    post("/api/entrar", {"email": "a@exemplo.test", "senha": "senha-forte-1"})
    with pytest.raises(ErroUsuario, match="dono"):
        post("/api/usuarios/excluir", {"id": a["id"], "senha": "senha-forte-1", "email": "a@exemplo.test"})
    post("/api/sair")
    post("/api/entrar", {"email": "b@exemplo.test", "senha": "outra-senha-1"})
    with pytest.raises(ErroUsuario, match="dono"):
        post("/api/usuarios/excluir", {"id": a["id"], "senha": "outra-senha-1", "email": "a@exemplo.test"})
    assert len(usuarios.listar()) == 2


def test_excluir_fecha_as_conexoes_abertas_da_conta(pasta):
    a, b = duas_contas()
    post("/api/entrar", {"email": "a@exemplo.test", "senha": "senha-forte-1"})
    chamadas = []
    usuarios.AO_EXCLUIR.append(chamadas.append)
    try:
        post("/api/usuarios/excluir", {"id": b["id"], "senha": "senha-forte-1", "email": "b@exemplo.test"})
    finally:
        usuarios.AO_EXCLUIR.remove(chamadas.append)
    assert chamadas == [b["id"]]


def test_conexoes_do_servidor_sao_fechadas_ao_excluir(pasta):
    from app import servidor
    a, b = duas_contas()
    post("/api/entrar", {"email": "b@exemplo.test", "senha": "outra-senha-1"})
    con = servidor._con()  # conexão do servidor com o banco da B, aberta
    con.execute("SELECT 1")
    post("/api/sair")
    post("/api/entrar", {"email": "a@exemplo.test", "senha": "senha-forte-1"})
    post("/api/usuarios/excluir", {"id": b["id"], "senha": "senha-forte-1", "email": "b@exemplo.test"})
    with pytest.raises(sqlite3.ProgrammingError):
        con.execute("SELECT 1")  # fechada: o arquivo pôde ser movido
    assert not (pasta / "usuarios" / b["id"]).exists()


def test_tela_de_entrada_lista_as_contas_sem_senha_e_so_quando_ninguem_entrou(pasta):
    dono()
    post("/api/usuarios/cadastrar", {"nome": "Pessoa B", "email": "b@exemplo.test", "senha": "outra-senha-1"})
    assert api.ROTAS[("GET", "/api/sessao")](None, {}, None)["contas"] == []  # logado: nada a escolher
    post("/api/sair")
    s = api.ROTAS[("GET", "/api/sessao")](None, {}, None)
    assert [c["email"] for c in s["contas"]] == ["a@exemplo.test", "b@exemplo.test"]
    assert all(set(c) == {"id", "nome", "email", "dono"} for c in s["contas"])
    assert "hash" not in json.dumps(s) and "sal" not in json.dumps(s)


def test_entrar_ja_deixa_o_banco_da_conta_criado_e_migrado(pasta):
    u = dono()
    post("/api/usuarios/cadastrar", {"nome": "Pessoa B", "email": "b@exemplo.test", "senha": "outra-senha-1"})
    post("/api/sair")
    post("/api/entrar", {"email": "b@exemplo.test", "senha": "outra-senha-1"})
    banco = caminhos.arquivo_banco()
    assert banco.exists()  # antes de qualquer chamada da tela
    c = sqlite3.connect(banco)
    assert c.execute("PRAGMA user_version").fetchone()[0] > 0
    c.close()


def test_conectar_que_falha_nao_deixa_o_arquivo_preso(pasta, monkeypatch):
    from app import db
    monkeypatch.setattr(db, "migrar", lambda con: (_ for _ in ()).throw(RuntimeError("falha")))
    alvo = pasta / "preso.db"
    with pytest.raises(RuntimeError):
        db.conectar(alvo)
    alvo.unlink()  # no Windows, falha se a conexão ficou aberta
    assert not alvo.exists()


# ---------------------------------------------------------------- fase 2: tentativas, código e redefinição
@pytest.fixture
def relogio(monkeypatch):
    t = {"agora": 1_000_000.0}
    monkeypatch.setattr(usuarios, "_agora", lambda: t["agora"])
    return t


def errar(email="a@exemplo.test", vezes=1):
    for _ in range(vezes):
        with pytest.raises(ErroUsuario):
            post("/api/entrar", {"email": email, "senha": "errada-errada"})


def test_cinco_erros_bloqueiam_a_conta_com_espera_crescente(pasta, relogio):
    dono()
    post("/api/sair")
    errar(vezes=5)
    with pytest.raises(ErroUsuario, match="Tente de novo em 30 s"):
        post("/api/entrar", {"email": "a@exemplo.test", "senha": "senha-forte-1"})  # nem a senha certa entra
    relogio["agora"] += 31
    errar()  # 6º erro: espera dobra
    with pytest.raises(ErroUsuario, match="60 s"):
        post("/api/entrar", {"email": "a@exemplo.test", "senha": "senha-forte-1"})
    relogio["agora"] += 61
    assert post("/api/entrar", {"email": "a@exemplo.test", "senha": "senha-forte-1"})["nome"] == "Pessoa A"
    post("/api/sair")
    errar(vezes=4)  # o acerto zerou a contagem
    assert post("/api/entrar", {"email": "a@exemplo.test", "senha": "senha-forte-1"})


def test_bloqueio_de_uma_conta_nao_trava_as_outras_e_sobrevive_ao_reinicio(pasta, relogio):
    dono()
    post("/api/usuarios/cadastrar", {"nome": "Pessoa B", "email": "b@exemplo.test", "senha": "outra-senha-1"})
    post("/api/sair")
    errar("b@exemplo.test", 5)
    assert post("/api/entrar", {"email": "a@exemplo.test", "senha": "senha-forte-1"})  # outra conta segue livre
    post("/api/sair")
    caminhos.definir_conta(None)  # "fechar e abrir o app": o estado está no arquivo, não na memória
    with pytest.raises(ErroUsuario, match="Muitas tentativas"):
        post("/api/entrar", {"email": "b@exemplo.test", "senha": "outra-senha-1"})


def test_a_espera_tem_teto(pasta, relogio):
    dono()
    post("/api/sair")
    for _ in range(12):
        relogio["agora"] += 10_000
        errar()
    conta = json.loads((pasta / "usuarios.json").read_text(encoding="utf-8"))["contas"][0]
    assert conta["bloqueado_ate"] - relogio["agora"] == usuarios.ESPERA_MAX


def test_senha_errada_ao_trocar_ou_excluir_tambem_conta(pasta, relogio):
    dono()
    for _ in range(5):
        with pytest.raises(ErroUsuario):
            post("/api/usuarios/senha", {"atual": "errada-errada", "nova": "nova-senha-1"})
    with pytest.raises(ErroUsuario, match="Muitas tentativas"):
        post("/api/usuarios/senha", {"atual": "senha-forte-1", "nova": "nova-senha-1"})


def test_dono_recebe_codigo_de_recuperacao_so_o_hash_fica_guardado(pasta):
    r = dono()
    codigo = r["codigo_recuperacao"]
    assert len(codigo.replace("-", "")) == 16 and codigo.count("-") == 3
    texto = (pasta / "usuarios.json").read_text(encoding="utf-8")
    assert codigo not in texto and codigo.replace("-", "") not in texto
    assert api.ROTAS[("GET", "/api/sessao")](None, {}, None)["usuario"]["tem_codigo"] is True


def test_dono_esqueceu_a_senha_recupera_com_o_codigo_e_ganha_outro(pasta):
    codigo = dono()["codigo_recuperacao"]
    post("/api/sair")
    r = post("/api/recuperar", {"email": "a@exemplo.test", "codigo": codigo.lower().replace("-", " "), "nova": "senha-nova-99"})
    novo = r["codigo_recuperacao"]
    assert novo != codigo
    with pytest.raises(ErroUsuario):
        post("/api/entrar", {"email": "a@exemplo.test", "senha": "senha-forte-1"})
    assert post("/api/entrar", {"email": "a@exemplo.test", "senha": "senha-nova-99"})["dono"]
    post("/api/sair")
    with pytest.raises(ErroUsuario, match="código"):  # o código usado não vale mais
        post("/api/recuperar", {"email": "a@exemplo.test", "codigo": codigo, "nova": "outra-qualquer-1"})
    post("/api/recuperar", {"email": "a@exemplo.test", "codigo": novo, "nova": "mais-uma-senha-1"})


def test_codigo_errado_conta_tentativa_e_senha_nova_precisa_ser_valida(pasta, relogio):
    codigo = dono()["codigo_recuperacao"]
    post("/api/sair")
    with pytest.raises(ErroUsuario, match="8"):
        post("/api/recuperar", {"email": "a@exemplo.test", "codigo": codigo, "nova": "curta"})
    for _ in range(5):
        with pytest.raises(ErroUsuario):
            post("/api/recuperar", {"email": "a@exemplo.test", "codigo": "AAAA-AAAA-AAAA-AAAA", "nova": "senha-nova-99"})
    with pytest.raises(ErroUsuario, match="Muitas tentativas"):
        post("/api/recuperar", {"email": "a@exemplo.test", "codigo": codigo, "nova": "senha-nova-99"})


def test_recuperar_so_vale_para_o_dono(pasta):
    dono()
    post("/api/usuarios/cadastrar", {"nome": "Pessoa B", "email": "b@exemplo.test", "senha": "outra-senha-1"})
    post("/api/sair")
    with pytest.raises(ErroUsuario, match="código"):
        post("/api/recuperar", {"email": "b@exemplo.test", "codigo": "AAAA-AAAA-AAAA-AAAA", "nova": "senha-nova-99"})


def test_gerar_novo_codigo_exige_a_senha_e_invalida_o_anterior(pasta):
    antigo = dono()["codigo_recuperacao"]
    with pytest.raises(ErroUsuario, match="senha"):
        post("/api/usuarios/codigo", {"senha": "errada-errada"})
    novo = post("/api/usuarios/codigo", {"senha": "senha-forte-1"})["codigo_recuperacao"]
    post("/api/sair")
    with pytest.raises(ErroUsuario, match="código"):
        post("/api/recuperar", {"email": "a@exemplo.test", "codigo": antigo, "nova": "senha-nova-99"})
    post("/api/recuperar", {"email": "a@exemplo.test", "codigo": novo, "nova": "senha-nova-99"})


def test_gerar_codigo_so_para_o_dono(pasta):
    dono()
    post("/api/usuarios/cadastrar", {"nome": "Pessoa B", "email": "b@exemplo.test", "senha": "outra-senha-1"})
    post("/api/sair")
    post("/api/entrar", {"email": "b@exemplo.test", "senha": "outra-senha-1"})
    with pytest.raises(ErroUsuario, match="dono"):
        post("/api/usuarios/codigo", {"senha": "outra-senha-1"})


def test_dono_redefine_a_senha_de_outra_pessoa_e_ela_escolhe_a_sua(pasta, relogio):
    dono()
    b = post("/api/usuarios/cadastrar", {"nome": "Pessoa B", "email": "b@exemplo.test", "senha": "outra-senha-1"})
    post("/api/sair")
    errar("b@exemplo.test", 5)  # bloqueada: a redefinição também libera
    post("/api/entrar", {"email": "a@exemplo.test", "senha": "senha-forte-1"})
    with pytest.raises(ErroUsuario, match="senha"):
        post("/api/usuarios/redefinir", {"id": b["id"], "senha": "errada-errada", "nova": "provisoria-1"})
    post("/api/usuarios/redefinir", {"id": b["id"], "senha": "senha-forte-1", "nova": "provisoria-1"})
    post("/api/sair")
    with pytest.raises(ErroUsuario):
        post("/api/entrar", {"email": "b@exemplo.test", "senha": "outra-senha-1"})  # a antiga não vale
    u = post("/api/entrar", {"email": "b@exemplo.test", "senha": "provisoria-1"})
    assert u["trocar_senha"] is True
    post("/api/usuarios/nova_senha", {"nova": "a-minha-senha-1"})
    post("/api/sair")
    assert post("/api/entrar", {"email": "b@exemplo.test", "senha": "a-minha-senha-1"})["trocar_senha"] is False
    with pytest.raises(ErroUsuario):  # sem senha provisória, a rota não vale
        post("/api/usuarios/nova_senha", {"nova": "qualquer-coisa-1"})


def test_so_o_dono_redefine_e_a_senha_do_dono_nao_e_redefinida_por_aqui(pasta):
    a = dono()
    b = post("/api/usuarios/cadastrar", {"nome": "Pessoa B", "email": "b@exemplo.test", "senha": "outra-senha-1"})
    with pytest.raises(ErroUsuario, match="dono"):
        post("/api/usuarios/redefinir", {"id": a["id"], "senha": "senha-forte-1", "nova": "provisoria-1"})
    post("/api/sair")
    post("/api/entrar", {"email": "b@exemplo.test", "senha": "outra-senha-1"})
    with pytest.raises(ErroUsuario, match="dono"):
        post("/api/usuarios/redefinir", {"id": b["id"], "senha": "outra-senha-1", "nova": "provisoria-1"})


def test_arquivo_de_contas_nao_guarda_senha_nem_codigo_em_texto(pasta, relogio):
    codigo = dono()["codigo_recuperacao"]
    errar(vezes=0)
    texto = (pasta / "usuarios.json").read_text(encoding="utf-8")
    for segredo in ("senha-forte-1", codigo, codigo.replace("-", "")):
        assert segredo not in texto
