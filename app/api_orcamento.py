"""Rotas do Orçamento anual e do cadastro de itens."""
from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation

from app import backup, categorias
from app import orcamento as orc
from app.api import ErroUsuario, _dia, rota
from app.db import FORMAS, FORMAS_RECEBIMENTO, GRUPOS, NOMES_GRUPOS, Transacao
from app.dinheiro import para_centavos


MESES_CURTOS = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")


def _int(v, campo: str) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        raise ErroUsuario(f"{campo} inválido.")


def _mes(v) -> int:
    m = _int(v, "Mês")
    if not 1 <= m <= 12:
        raise ErroUsuario("Mês inválido.")
    return m


def _centavos(v, campo: str = "Valor") -> int:
    try:
        return para_centavos(v)
    except ValueError:
        raise ErroUsuario(f"{campo}: valor inválido ({v!r}). Use, por exemplo, 1.234,56.")


def _percentual(v, campo: str) -> Decimal:
    try:
        return Decimal(str(v).replace(",", ".").replace("%", "").strip())
    except InvalidOperation:
        raise ErroUsuario(f"{campo} inválido. Ex.: 5 ou -2,5.")


def _chave(v, campo: str) -> str | None:
    if not v:
        return None
    v = str(v).strip()
    if len(v) != 7 or v[4] != "-" or not (v[:4].isdigit() and v[5:].isdigit()) or not 1 <= int(v[5:]) <= 12:
        raise ErroUsuario(f"{campo}: use o formato AAAA-MM.")
    return v


def _digitavel(con, item_id: int) -> None:
    try:
        orc.exigir_digitavel(con, item_id)
    except ValueError as e:
        raise ErroUsuario(str(e))


@rota("GET", "/api/orcamento")
def ver_orcamento(con, params, corpo):
    anos = [r[0] for r in con.execute("SELECT DISTINCT ano FROM orcamento ORDER BY ano")]
    ano = _int((params or {}).get("ano") or (anos[-1] if anos else date.today().year), "Ano")
    itens = orc.itens_do_ano(con, ano)
    cartoes = {c["id"]: c["nome"] for c in con.execute("SELECT id, nome FROM cartoes")}
    for it in itens:
        it["cartao_nome"] = cartoes.get(it["cartao_id"])
        it["fatura_cartao_nome"] = cartoes.get(it["valor_de_fatura_cartao_id"])
    grupos = [{"codigo": g, "nome": NOMES_GRUPOS[g], "itens": [i for i in itens if i["grupo"] == g]}
              for g in GRUPOS]
    return {"ano": ano, "anos": sorted(set(anos) | {ano}), "grupos": grupos, "totais": orc.totais(itens),
            "categorias": categorias.listar(con),
            "cartoes": [dict(c) for c in con.execute(
                "SELECT id, nome FROM cartoes WHERE ativo = 1 ORDER BY ordem, id")]}


@rota("POST", "/api/orcamento/valor")
def salvar_valor(con, params, c):
    ano, mes = _int(c.get("ano"), "Ano"), _mes(c.get("mes"))
    item_id, v = _int(c.get("item_id"), "Item"), _centavos(c.get("valor"))
    with Transacao(con):
        _digitavel(con, item_id)
        orc.gravar_valor(con, item_id, ano, mes, v)
    return ver_orcamento(con, {"ano": ano}, None)


@rota("POST", "/api/orcamento/copiar")
def copiar_valor(con, params, c):
    ano = _int(c.get("ano"), "Ano")
    item_id = _int(c.get("item_id"), "Item")
    _digitavel(con, item_id)
    orc.copiar_para_seguintes(con, item_id, ano, _mes(c.get("mes")))
    return ver_orcamento(con, {"ano": ano}, None)


@rota("POST", "/api/orcamento/reajustar")
def reajustar_valor(con, params, c):
    ano = _int(c.get("ano"), "Ano")
    item_id, mes = _int(c.get("item_id"), "Item"), _mes(c.get("mes"))
    _digitavel(con, item_id)
    if c.get("tipo") == "percentual":
        orc.reajustar(con, item_id, ano, mes, percentual=_percentual(c.get("valor"), "Percentual"))
    else:
        orc.reajustar(con, item_id, ano, mes, novo_valor=_centavos(c.get("valor")))
    return ver_orcamento(con, {"ano": ano}, None)


@rota("POST", "/api/orcamento/novo_ano")
def novo_ano(con, params, c):
    ano = _int(c.get("ano"), "Ano")
    try:
        n = orc.criar_ano_seguinte(con, ano)
    except ValueError as e:
        raise ErroUsuario(str(e))
    r = ver_orcamento(con, {"ano": ano + 1}, None)
    r["copiados"] = n
    return r


def _ler_parcelas(lista) -> list[tuple[int, int | None, int | None]]:
    parcelas, restantes = [], 0
    for i, p in enumerate(lista or []):
        dia = _dia(p.get("dia"), f"Dia da parcela {i + 1}")
        if dia is None:
            raise ErroUsuario(f"Informe o dia da parcela {i + 1}.")
        tipo = p.get("tipo") or "restante"
        if tipo == "valor":
            parcelas.append((dia, _centavos(p.get("valor"), f"Valor da parcela {i + 1}"), None))
        elif tipo == "percentual":
            pct = _percentual(p.get("valor"), f"Percentual da parcela {i + 1}")
            if not 0 < pct <= 100:
                raise ErroUsuario(f"Percentual da parcela {i + 1} deve estar entre 0 e 100.")
            parcelas.append((dia, None, int(pct * 100)))
        else:
            restantes += 1
            parcelas.append((dia, None, None))
    if restantes > 1:
        raise ErroUsuario("Só uma parcela pode ser o restante do mês.")
    return parcelas


def _conferir_cartao_com_item_de_fatura(con, atual, forma, cartao, vf, situacao) -> None:
    """Sem dupla contagem (ver orcamento.conflitos_fatura). Só confere quando forma, cartão, ligação
    ou o período que soma mudam: um item antigo continua editável."""
    periodo = orc.periodo_que_soma(situacao)
    if forma != "cartao" or cartao is None or periodo is None:  # o que não soma não conta duas vezes
        return
    if atual is not None and (atual["forma_pagamento"], atual["cartao_id"], atual["valor_de_fatura_cartao_id"],
                              orc.periodo_que_soma(atual)) == (forma, cartao, vf, periodo):
        return
    inicio, fim = periodo
    nome = con.execute("SELECT nome FROM cartoes WHERE id = ?", (cartao,)).fetchone()["nome"]
    item_id = atual["id"] if atual is not None else None
    if vf == cartao:  # este item passa a ser "a fatura do cartão": não pode haver outros pagos nele
        outros = orc.conflitos_fatura(con, cartao, item_id, inicio, fim, e_fatura=True)
        if outros:
            lista = ", ".join(outros[:5]) + ("…" if len(outros) > 5 else "")
            raise ErroUsuario(f"O cartão {nome} já tem itens pagos nele no mesmo período ({lista}). Com o valor "
                              f"vindo da fatura, este item já representa a fatura inteira e esses itens contariam "
                              f"duas vezes. Mude a forma de pagamento deles ou encerre o período deles antes.")
    else:  # item comum pago no cartão: não pode haver um item "fatura do cartão" no mesmo período
        fat = orc.conflitos_fatura(con, cartao, item_id, inicio, fim, e_fatura=False)
        if fat:
            raise ErroUsuario(f"O item \"{fat[0]}\" já representa a fatura inteira do cartão {nome} "
                              f"(valor vem da fatura). Um item pago nesse cartão no mesmo período seria contado duas vezes.")


def _mes_ano(chave: str) -> str:
    return f"{MESES_CURTOS[int(chave[5:]) - 1]}/{chave[:4]}"


def _aviso_fora_do_ano(con, item_id: int, nome: str, situacao: dict, ano: int) -> str | None:
    """Mensagem para quando o item salvo deixa de aparecer no ano que está na tela."""
    if orc.item_vale_no_ano(situacao, ano):
        return None
    inicio, fim, desde = situacao["inicio"], situacao["fim"], situacao["desativado_de"]
    if inicio and inicio > orc.chave_mes(ano, 12):
        return f"{nome} começa em {_mes_ano(inicio)} e não faz parte de {ano}."
    if desde and ano > int(desde[:4]):
        aviso, ultimo = f"{nome} está desativado desde {_mes_ano(desde)} e não faz parte de {ano}.", int(desde[:4])
    else:
        aviso, ultimo = f"{nome} termina em {_mes_ano(fim)} e não faz parte de {ano}.", int(fim[:4])
    if (con.execute("SELECT 1 FROM orcamento WHERE ano = ?", (ultimo,)).fetchone()
            and any(i["id"] == item_id for i in orc.itens_do_ano(con, ultimo))):
        aviso += f" Continua no orçamento de {ultimo}."
    return aviso


@rota("POST", "/api/itens/excluir")
def excluir_item(con, params, c):
    item_id = _int(c.get("id"), "Item")
    it = con.execute("SELECT nome FROM itens WHERE id = ?", (item_id,)).fetchone()
    if it is None:
        raise ErroUsuario("Item não encontrado.")
    backup.copiar_antes_de_excluir(con)
    orc.excluir_item(con, item_id)
    return {"nome": it["nome"]}


@rota("POST", "/api/itens/salvar")
def salvar_item(con, params, c):
    nome = (c.get("nome") or "").strip()
    if not nome:
        raise ErroUsuario("Informe o nome do item.")
    grupo = c.get("grupo")
    if grupo not in GRUPOS:
        raise ErroUsuario("Grupo inválido.")
    item_id = c.get("id")
    atual = con.execute("SELECT * FROM itens WHERE id = ?", (int(item_id),)).fetchone() if item_id else None
    if item_id and atual is None:
        raise ErroUsuario("Item não encontrado.")

    parcelas = _ler_parcelas(c.get("parcelas"))
    dia_venc = parcelas[0][0] if parcelas else _dia(c.get("dia_vencimento"), "Dia de vencimento")
    if len(parcelas) == 1:
        parcelas = []  # um dia só: basta o dia de vencimento

    inicio = _chave(c.get("inicio"), "Início")
    fim = _chave(c.get("fim"), "Fim")
    if c.get("meses"):
        n = _int(c.get("meses"), "Número de meses")
        if n < 1 or not inicio:
            raise ErroUsuario("Para usar número de meses, informe o início e um número a partir de 1.")
        fim = orc.somar_meses(inicio, n - 1)
    ativo = bool(c.get("ativo", True))
    if inicio and fim and fim < inicio:
        raise ErroUsuario("O fim do período vem antes do início.")
    # Situação: a data de desativação é própria e não mexe no período. Reativar a apaga.
    desativado_de = None
    if not ativo:
        if "desativar_a_partir" in c:
            desativado_de = _chave(c.get("desativar_a_partir"), "Desativar a partir de")
        elif atual is not None:
            desativado_de = atual["desativado_de"]
        if desativado_de and inicio and desativado_de < inicio:
            raise ErroUsuario(f"{nome} começa em {_mes_ano(inicio)}: a desativação não pode ser antes disso.")
    situacao = {"inicio": inicio, "fim": fim, "ativo": ativo, "desativado_de": desativado_de}

    forma, cartao, receb = None, None, None
    if grupo == "receitas":
        receb = c.get("forma_recebimento") or None
        if receb is not None and receb not in FORMAS_RECEBIMENTO:
            raise ErroUsuario("Forma de recebimento inválida.")
    else:
        forma = c.get("forma_pagamento") or None
        if forma is not None and forma not in FORMAS:
            raise ErroUsuario("Forma de pagamento inválida.")
        if forma == "cartao":
            cartao = c.get("cartao_id")
            if not cartao or not con.execute("SELECT 1 FROM cartoes WHERE id = ?", (int(cartao),)).fetchone():
                raise ErroUsuario("Escolha o cartão.")
            cartao = int(cartao)

    aparece = 0 if c.get("aparece_semanal") is False else 1
    if "categoria_id" in c:
        categoria = None if c["categoria_id"] in (None, "") else _int(c["categoria_id"], "Categoria")
        if categoria is not None and not con.execute("SELECT 1 FROM categorias WHERE id = ?", (categoria,)).fetchone():
            raise ErroUsuario("Categoria não encontrada.")
    else:
        categoria = atual["categoria_id"] if atual is not None else None
    vf = None if grupo == "receitas" else c.get("valor_de_fatura_cartao_id") or None
    if vf is not None:
        vf = _int(vf, "Cartão da fatura")
        k = con.execute("SELECT nome, ativo FROM cartoes WHERE id = ?", (vf,)).fetchone()
        if k is None:
            raise ErroUsuario("Cartão da fatura não encontrado.")
        # Sem dupla contagem: a fatura de um cartão ativo já entra na sobra pelo próprio cartão.
        # Só confere quando a ligação ou a forma mudam: item antigo continua editável (renomear, desativar).
        mudou = atual is None or (atual["valor_de_fatura_cartao_id"], atual["forma_pagamento"],
                                  atual["cartao_id"]) != (vf, forma, cartao)
        if mudou and k["ativo"] and not (forma == "cartao" and cartao == vf):
            raise ErroUsuario(f"A fatura do cartão {k['nome']} já entra no orçamento pelo cartão. "
                              f"Para o valor vir dessa fatura, a forma de pagamento do item precisa ser o cartão {k['nome']}.")

    with Transacao(con):
        _conferir_cartao_com_item_de_fatura(con, atual, forma, cartao, vf, situacao)  # dentro do lock
        if atual is None:
            ordem = con.execute("SELECT COALESCE(MAX(ordem), -1) + 1 FROM itens WHERE grupo = ?",
                                (grupo,)).fetchone()[0]
            item_id = con.execute(
                "INSERT INTO itens (nome, grupo, ordem, ativo, dia_vencimento, forma_pagamento, cartao_id, "
                "forma_recebimento, inicio, fim, origem, aparece_semanal, desativado_de, categoria_id) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'app', ?, ?, ?)",
                (nome, grupo, ordem, int(ativo), dia_venc, forma, cartao, receb, inicio, fim, aparece,
                 desativado_de, categoria)).lastrowid
        else:
            ordem = atual["ordem"]
            if grupo != atual["grupo"]:
                ordem = con.execute("SELECT COALESCE(MAX(ordem), -1) + 1 FROM itens WHERE grupo = ?",
                                    (grupo,)).fetchone()[0]
            con.execute(
                "UPDATE itens SET nome=?, grupo=?, ordem=?, ativo=?, dia_vencimento=?, forma_pagamento=?, "
                "cartao_id=?, forma_recebimento=?, inicio=?, fim=?, aparece_semanal=?, desativado_de=?, "
                "categoria_id=? WHERE id=?",
                (nome, grupo, ordem, int(ativo), dia_venc, forma, cartao, receb, inicio, fim, aparece,
                 desativado_de, categoria, int(item_id)))
        con.execute("UPDATE itens SET valor_de_fatura_cartao_id = ? WHERE id = ?", (vf, int(item_id)))
        con.execute("DELETE FROM item_parcelas WHERE item_id = ?", (int(item_id),))
        for i, (dia, v, pct) in enumerate(parcelas):
            con.execute("INSERT INTO item_parcelas (item_id, ordem, dia, valor_cents, percentual_bp) "
                        "VALUES (?, ?, ?, ?, ?)", (int(item_id), i, dia, v, pct))
        ano = c.get("ano")
        valores = c.get("valores")  # opcional, para item novo já com os 12 meses
        if ano and isinstance(valores, list):
            for m, v in enumerate(valores[:12], start=1):
                if v not in (None, ""):
                    orc.gravar_valor(con, int(item_id), int(ano), m, _centavos(v))
    resposta = {"id": int(item_id)}
    if c.get("ano_tela"):
        aviso = _aviso_fora_do_ano(con, int(item_id), nome, situacao, _int(c.get("ano_tela"), "Ano"))
        if aviso:
            resposta["aviso"] = aviso
    return resposta
