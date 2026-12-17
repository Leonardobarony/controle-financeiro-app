"use strict";
// Tela 2: Controle Semanal (mês) — contas, receitas, cartões, quinzenas e resumo.
const STATUS_CONTA = { a_pagar: "A pagar", pago: "Pago", nao_se_aplica: "Não se aplica" };
const STATUS_RECEITA = { a_pagar: "A receber", pago: "Recebido", nao_se_aplica: "Não se aplica" };
const dataBR = (iso) => (iso ? iso.split("-").reverse().join("/") : "");
// data local: toISOString() é UTC e depois das 21h já devolvia o dia seguinte
const hojeISO = () => { const d = new Date(); return [d.getFullYear(), d.getMonth() + 1, d.getDate()].map((n) => String(n).padStart(2, "0")).join("-"); };

PAGINAS.semanal = async (el) => {
  const q = new URLSearchParams(location.hash.split("?")[1] || "");
  const p = mesPadrao();
  const ano = +(q.get("ano") || p.ano);
  const mes = +(q.get("mes") || p.mes);
  if (q.get("ano")) FILTRO.set(ano, mes);
  const dados = await api(`/api/mes?ano=${ano}&mes=${mes}`);
  desenharMes(el, dados);
};

function irMes(ano, mes) {
  if (mes < 1) { ano--; mes = 12; }
  if (mes > 12) { ano++; mes = 1; }
  location.hash = `#semanal?ano=${ano}&mes=${mes}`;
}

// Parece uma etiqueta e abre a lista ao clicar. Em atraso, "a pagar" aparece como Atrasada.
function seletorStatus(rotulos, atual, atrasada = false) {
  return `<select name="status" class="st st-${atrasada ? "atrasado" : atual}" aria-label="Status">${Object.entries(rotulos).map(([v, t]) =>
    `<option value="${v}" ${v === atual ? "selected" : ""}>${atrasada && v === "a_pagar" ? "Atrasada" : t}</option>`).join("")}</select>`;
}

function linhaPagavel(l, receita = false, classe = "") {
  const atrasada = l.status === "a_pagar" && l.vencimento && l.vencimento < hojeISO();
  const parc = l.n_parc > 1 ? ` <span class="muted">(${l.parcela + 1}/${l.n_parc})</span>` : "";
  const forma = receita ? (FORMAS_REC[l.forma_recebimento] || "") : (FORMAS[l.forma_pagamento] || '<span class="etiqueta sug">sem forma</span>');
  return `<tr data-linha="${l.id}" class="${classe} ${atrasada ? "atrasada" : ""} ${l.status !== "a_pagar" ? "fechada" : ""}">
    <td><input type="date" name="vencimento" aria-label="Vencimento de ${esc(l.nome)}" value="${l.vencimento || ""}" title="${l.vencimento_manual ? "Data alterada à mão" : "Data do orçamento"}">${l.vencimento_manual ? ' <span class="etiqueta">manual</span>' : ""}</td>
    ${receita ? "" : `<td class="muted">${esc(l.grupo_nome)}</td>`}
    <td>${esc(l.nome)}${parc}</td>
    <td class="muted">${forma}</td>
    <td class="num">${fmt(l.valor_previsto_cents)}</td>
    <td>${seletorStatus(receita ? STATUS_RECEITA : STATUS_CONTA, l.status, atrasada)}</td>
    <td><input type="date" name="data_pagamento" aria-label="${receita ? "Recebido em" : "Pago em"}: ${esc(l.nome)}" value="${l.data_pagamento || ""}" ${l.status === "pago" ? "" : "disabled"}></td>
    <td><input name="valor_pago" aria-label="${receita ? "Valor recebido" : "Valor pago"}: ${esc(l.nome)}" class="valor" value="${l.valor_pago_cents !== null ? numBR(l.valor_pago_cents) : ""}" ${l.status === "pago" ? "" : "disabled"}></td>
  </tr>`;
}

// Contas separadas por quinzena (já vêm ordenadas por data e nome). O total do subtítulo é o mesmo
// "Pagamentos previstos" da tabela Quinzenas: inclui os cartões e, na 1ª, o que não tem vencimento.
function linhasContas(d) {
  const secao = (titulo, contas, q, classe = "") => {
    if (!contas.length) return "";
    const inclui = [];
    if (q && d.cartoes.some((c) => c.quinzena === q && c.efetivo)) inclui.push("cartões");
    if (q === 1 && d.contas.some((c) => !c.vencimento && c.efetivo)) inclui.push("contas sem vencimento");
    return `<tr class="grupo ${classe}"><td colspan="4">${titulo}${inclui.length ? ` <span class="nota">total inclui ${inclui.join(" e ")}</span>` : ""}</td>
      <td class="num">${q ? fmt(d.quinzenas[q - 1].pagamentos_previstos) : ""}</td><td colspan="3"></td></tr>
      ${contas.map((l) => linhaPagavel(l, false, classe)).join("")}`;
  };
  const com = d.contas.filter((c) => c.vencimento);
  return secao("Até o dia 15", com.filter((c) => c.quinzena === 1), 1)
    + secao("Depois do dia 15", com.filter((c) => c.quinzena === 2), 2, "q2")
    + secao("Sem vencimento", d.contas.filter((c) => !c.vencimento), 0);
}

function linhaCartao(c) {
  const real = c.realizado === null ? '<span class="muted">sem dados</span>'
    : `${fmt(c.realizado)}${c.previa ? ' <span class="etiqueta sug" title="A fatura ainda não fechou">prévia</span>' : ""}`;
  const peloOrcado = c.conta_orcado
    ? '<br><span class="muted" title="A fatura ainda está aberta: a sobra conta o orçado, que é maior que o lançado.">sobra usa o orçado</span>' : "";
  const dif = c.diferenca === null ? "" : `<span class="${c.diferenca > 0 ? "neg" : ""}">${fmt(c.diferenca)}</span>`;
  const pct = c.diferenca_pct === null ? "" : `<span class="${c.diferenca_pct > 0 ? "neg" : ""}">${c.diferenca_pct.toLocaleString("pt-BR")}%</span>`;
  return `<tr data-cartao="${c.cartao_id}" class="${c.status !== "a_pagar" ? "fechada" : ""}">
    <td>${dataBR(c.vencimento) || '<span class="muted">sem dia</span>'}</td>
    <td><a href="#" data-compras="${c.cartao_id}">${esc(c.nome)}</a>
      <button class="mini" data-importar="${c.cartao_id}" data-nome="${esc(c.nome)}" title="Importar o arquivo da fatura ou digitar as compras">lançar fatura</button></td>
    <td class="num">${fmt(c.orcado)}</td><td class="num">${real}${peloOrcado}</td><td class="num">${dif}</td><td class="num">${pct}</td>
    <td>${seletorStatus(STATUS_CONTA, c.status)}</td>
    <td><input type="date" name="data_pagamento" aria-label="Pago em: ${esc(c.nome)}" value="${c.data_pagamento || ""}" ${c.status === "pago" ? "" : "disabled"}></td>
    <td><input name="valor_pago" aria-label="Valor pago: ${esc(c.nome)}" class="valor" value="${c.valor_pago_cents !== null ? numBR(c.valor_pago_cents) : ""}" ${c.status === "pago" ? "" : "disabled"}></td>
  </tr>`;
}

function desenharMes(el, d) {
  const r = d.resumo;
  const q = d.quinzenas;
  const linhaQ = (rot, x) => `<tr><th>${rot}</th>
    <td class="num">${fmt(x.receitas_previstas)}</td><td class="num">${fmt(x.receitas_recebidas)}</td>
    <td class="num">${fmt(x.pagamentos_previstos)}</td><td class="num">${fmt(x.pagamentos_pagos)}</td>
    <td class="num ${x.saldo_previsto < 0 ? "neg" : ""}"><b>${fmt(x.saldo_previsto)}</b></td>
    <td class="num ${x.saldo_realizado < 0 ? "neg" : ""}">${fmt(x.saldo_realizado)}</td></tr>`;
  const anos = [];
  for (let a = d.ano - 2; a <= d.ano + 2; a++) anos.push(a);
  el.innerHTML = `
    <div class="cabecalho">
      <div><h1>Controle Semanal</h1><p class="sub">Gerado do orçamento. Itens pagos no cartão entram só na linha do cartão.</p></div>
      <div class="acoes">
        ${navMes(d.ano, d.mes, { id: "semanal" })}
      </div>
    </div>
    ${r.sem_forma ? `<div class="painel alerta">${plural(r.sem_forma, "conta", "contas")} sem forma de pagamento. Defina em <a href="#importar">Importar planilha</a> ou no <a href="#orcamento">Orçamento</a>: itens de cartão não devem aparecer aqui.</div>` : ""}
    ${fecho([
      { rot: "Receitas previstas", val: fmtKpi(r.receitas_previstas), det: `recebido ${fmt(r.receitas_recebidas)}` },
      { rot: "Pagamentos previstos", val: fmtKpi(r.total_a_pagar), det: `pago ${fmt(r.total_pago)}` },
      { rot: "Sobra prevista", val: fmtKpi(r.sobra_prevista), neg: r.sobra_prevista < 0, det: `até agora ${fmt(r.sobra_realizada)}` },
    ], ["−", "="], [{ rot: "Em aberto", val: fmtKpi(r.total_em_aberto) }])}

    <h2>Quinzenas</h2>
    <div class="tabela"><table>
      <thead><tr><th></th><th class="num">Receitas previstas</th><th class="num">Recebidas</th><th class="num">Pagamentos previstos</th><th class="num">Pagos</th><th class="num">Saldo previsto</th><th class="num">Saldo realizado</th></tr></thead>
      <tbody>${linhaQ("Até o dia 15", q[0])}${linhaQ("Depois do dia 15", q[1])}${linhaQ("Mês", d.mes_total).replace("<tr>", '<tr class="grupo">')}</tbody>
    </table></div>

    <h2>Receitas</h2>
    <div class="tabela"><table class="mes">
      <thead><tr><th>Data</th><th>Receita</th><th>Forma</th><th class="num">Valor</th><th>Status</th><th>Recebido em</th><th>Valor recebido</th></tr></thead>
      <tbody>${d.receitas.map((l) => linhaPagavel(l, true)).join("") || '<tr><td colspan="7" class="vazio-linha">Nenhuma receita neste mês. <a href="#orcamento">Cadastrar no Orçamento</a></td></tr>'}</tbody>
    </table></div>

    <h2>Contas</h2>
    <div class="tabela"><table class="mes">
      <thead><tr><th>Vencimento</th><th>Grupo</th><th>Conta</th><th>Forma</th><th class="num">Valor</th><th>Status</th><th>Pago em</th><th>Valor pago</th></tr></thead>
      <tbody>${linhasContas(d) || '<tr><td colspan="8" class="vazio-linha">Nenhuma conta neste mês. <a href="#orcamento">Cadastrar no Orçamento</a></td></tr>'}</tbody>
    </table></div>

    <h2>Cartões</h2>
    <div class="tabela"><table class="mes">
      <thead><tr><th>Vencimento</th><th>Cartão</th><th class="num">Orçado</th><th class="num">Realizado</th><th class="num">Diferença</th><th class="num">%</th><th>Status</th><th>Pago em</th><th>Valor pago</th></tr></thead>
      <tbody>${d.cartoes.map(linhaCartao).join("") || '<tr><td colspan="9" class="vazio-linha">Nenhum cartão ativo. <a href="#cartoes">Cadastrar cartão</a></td></tr>'}</tbody>
    </table></div>
    <p class="muted">Orçado = soma dos itens do orçamento pagos nesse cartão, de qualquer grupo. Realizado = fatura que vence neste mês (vem de arquivo do banco ou digitada). Fatura digitada ou importada ainda aberta conta o maior entre orçado e realizado.</p>

    <h2>Resumo</h2>
    <div class="cartoes-resumo">
      ${Object.entries(r.por_grupo).map(([g, v]) => `<div class="kpi" data-grupo="${g}"><div class="rot">Contas · ${{ essencial: "Essencial", estilo_vida: "Estilo de Vida", investimentos: "Investimentos" }[g]}</div><div class="val">${fmtKpi(v)}</div></div>`).join("")}
      ${Object.entries(r.por_cartao).map(([n, v]) => `<div class="kpi"><div class="rot">Cartão · ${esc(n)}</div><div class="val">${fmtKpi(v)}</div></div>`).join("")}
    </div>`;

  if (!el._navLigado) {
    el._navLigado = true;
    el.addEventListener("mudames", (e) => e.detail.id === "semanal" && irMes(e.detail.ano, e.detail.mes));
  }

  el.onclick = (e) => {
    const imp = e.target.closest("[data-importar]");
    if (imp) return abrirImportacao(+imp.dataset.importar, imp.dataset.nome, () => abrir());
    const a = e.target.closest("[data-compras]");
    if (!a) return;
    e.preventDefault();
    abrirCompras(+a.dataset.compras, d.ano, d.mes, a.textContent);
  };
  el.onchange = async (e) => {
    const tr = e.target.closest("tr[data-linha],tr[data-cartao]");
    if (!tr) return;
    const v = (n) => tr.querySelector(`[name=${n}]`);
    const status = v("status").value;
    const corpo = { status };
    if (e.target.name === "status" && status === "pago") {
      corpo.data_pagamento = hojeISO(); // valor pago: o previsto (servidor)
    } else if (status === "pago") {
      corpo.data_pagamento = v("data_pagamento").value;
      corpo.valor_pago = v("valor_pago").value;
    }
    try {
      let novo;
      if (tr.dataset.linha) {
        corpo.id = +tr.dataset.linha;
        if (e.target.name === "vencimento") corpo.vencimento = e.target.value;
        novo = await api("/api/mes/conta", { json: corpo });
      } else {
        Object.assign(corpo, { cartao_id: +tr.dataset.cartao, ano: d.ano, mes: d.mes });
        novo = await api("/api/mes/cartao", { json: corpo });
      }
      redesenhar(() => desenharMes(el, novo), (a) => {
        const l = a.closest("tr[data-linha],tr[data-cartao]");
        if (!l || !a.name) return null;
        return `#conteudo tr[data-${l.dataset.linha ? `linha="${l.dataset.linha}"` : `cartao="${l.dataset.cartao}"`}] [name="${a.name}"]`;
      });
    } catch (err) { erroNoCampo(tr, err.message, [[/./, e.target]]); }
  };
}
