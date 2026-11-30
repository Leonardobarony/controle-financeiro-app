"use strict";
// Tela 2: Controle Semanal (mês) — contas, receitas, cartões, quinzenas e resumo.
const NOMES_MES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"];
const STATUS_CONTA = { a_pagar: "A pagar", pago: "Pago", nao_se_aplica: "Não se aplica" };
const STATUS_RECEITA = { a_pagar: "A receber", pago: "Recebido", nao_se_aplica: "Não se aplica" };
const dataBR = (iso) => (iso ? iso.split("-").reverse().join("/") : "");
const hojeISO = () => new Date().toISOString().slice(0, 10);

PAGINAS.semanal = async (el) => {
  const q = new URLSearchParams(location.hash.split("?")[1] || "");
  const h = new Date();
  const ano = +(q.get("ano") || h.getFullYear());
  const mes = +(q.get("mes") || h.getMonth() + 1);
  const dados = await api(`/api/mes?ano=${ano}&mes=${mes}`);
  desenharMes(el, dados);
};

function irMes(ano, mes) {
  if (mes < 1) { ano--; mes = 12; }
  if (mes > 12) { ano++; mes = 1; }
  location.hash = `#semanal?ano=${ano}&mes=${mes}`;
}

function seletorStatus(rotulos, atual) {
  return `<select name="status" class="st st-${atual}">${Object.entries(rotulos).map(([v, t]) =>
    `<option value="${v}" ${v === atual ? "selected" : ""}>${t}</option>`).join("")}</select>`;
}

function linhaPagavel(l, receita = false) {
  const atrasada = l.status === "a_pagar" && l.vencimento && l.vencimento < hojeISO();
  const parc = l.n_parc > 1 ? ` <span class="muted">(${l.parcela + 1}/${l.n_parc})</span>` : "";
  const forma = receita ? (FORMAS_REC[l.forma_recebimento] || "") : (FORMAS[l.forma_pagamento] || '<span class="etiqueta sug">sem forma</span>');
  return `<tr data-linha="${l.id}" class="${atrasada ? "atrasada" : ""} ${l.status !== "a_pagar" ? "fechada" : ""}">
    <td><input type="date" name="vencimento" value="${l.vencimento || ""}" title="${l.vencimento_manual ? "Data alterada à mão" : "Data do orçamento"}">${l.vencimento_manual ? ' <span class="etiqueta">manual</span>' : ""}</td>
    ${receita ? "" : `<td class="muted">${esc(l.grupo_nome)}</td>`}
    <td>${esc(l.nome)}${parc}${atrasada ? ' <span class="etiqueta erro">atrasada</span>' : ""}</td>
    <td class="muted">${forma}</td>
    <td class="num">${fmt(l.valor_previsto_cents)}</td>
    <td>${seletorStatus(receita ? STATUS_RECEITA : STATUS_CONTA, l.status)}</td>
    <td><input type="date" name="data_pagamento" value="${l.data_pagamento || ""}" ${l.status === "pago" ? "" : "disabled"}></td>
    <td><input name="valor_pago" class="valor" value="${l.valor_pago_cents !== null ? numBR(l.valor_pago_cents) : ""}" ${l.status === "pago" ? "" : "disabled"}></td>
  </tr>`;
}

function linhaCartao(c) {
  const real = c.realizado === null ? '<span class="muted">sem dados</span>'
    : `${fmt(c.realizado)}${c.previa ? ' <span class="etiqueta sug" title="A fatura ainda não fechou">prévia</span>' : ""}`;
  const dif = c.diferenca === null ? "" : `<span class="${c.diferenca > 0 ? "neg" : ""}">${fmt(c.diferenca)}</span>`;
  const pct = c.diferenca_pct === null ? "" : `<span class="${c.diferenca_pct > 0 ? "neg" : ""}">${c.diferenca_pct.toLocaleString("pt-BR")}%</span>`;
  return `<tr data-cartao="${c.cartao_id}" class="${c.status !== "a_pagar" ? "fechada" : ""}">
    <td>${dataBR(c.vencimento) || '<span class="muted">sem dia</span>'}</td>
    <td><a href="#" data-compras="${c.cartao_id}">${esc(c.nome)}</a>
      <button class="mini" data-importar="${c.cartao_id}" data-nome="${esc(c.nome)}" title="Importar fatura (CSV ou XLSX)">importar</button></td>
    <td class="num">${fmt(c.orcado)}</td><td class="num">${real}</td><td class="num">${dif}</td><td class="num">${pct}</td>
    <td>${seletorStatus(STATUS_CONTA, c.status)}</td>
    <td><input type="date" name="data_pagamento" value="${c.data_pagamento || ""}" ${c.status === "pago" ? "" : "disabled"}></td>
    <td><input name="valor_pago" class="valor" value="${c.valor_pago_cents !== null ? numBR(c.valor_pago_cents) : ""}" ${c.status === "pago" ? "" : "disabled"}></td>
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
        <button id="mesAnt" title="Mês anterior">◀</button>
        <select id="selMes">${NOMES_MES.map((n, i) => `<option value="${i + 1}" ${i + 1 === d.mes ? "selected" : ""}>${n}</option>`).join("")}</select>
        <select id="selAno">${anos.map((a) => `<option ${a === d.ano ? "selected" : ""}>${a}</option>`).join("")}</select>
        <button id="mesProx" title="Próximo mês">▶</button>
      </div>
    </div>
    ${r.sem_forma ? `<div class="painel alerta">${r.sem_forma} conta(s) sem forma de pagamento. Defina em <a href="#importar">Importar planilha</a> ou no <a href="#orcamento">Orçamento</a>: itens de cartão não devem aparecer aqui.</div>` : ""}
    <div class="cartoes-resumo">
      <div class="kpi"><div class="rot">Receitas previstas</div><div class="val">${fmt(r.receitas_previstas)}</div><div class="rot">recebido ${fmt(r.receitas_recebidas)}</div></div>
      <div class="kpi"><div class="rot">Total a pagar</div><div class="val">${fmt(r.total_a_pagar)}</div><div class="rot">pago ${fmt(r.total_pago)}</div></div>
      <div class="kpi"><div class="rot">Em aberto</div><div class="val">${fmt(r.total_em_aberto)}</div></div>
      <div class="kpi"><div class="rot">Sobra prevista</div><div class="val ${r.sobra_prevista < 0 ? "neg" : ""}">${fmt(r.sobra_prevista)}</div></div>
      <div class="kpi"><div class="rot">Sobra realizada (até agora)</div><div class="val ${r.sobra_realizada < 0 ? "neg" : ""}">${fmt(r.sobra_realizada)}</div></div>
    </div>

    <h2>Quinzenas</h2>
    <div class="tabela"><table>
      <thead><tr><th></th><th class="num">Receitas previstas</th><th class="num">Recebidas</th><th class="num">Pagamentos previstos</th><th class="num">Pagos</th><th class="num">Saldo previsto</th><th class="num">Saldo realizado</th></tr></thead>
      <tbody>${linhaQ("Até o dia 15", q[0])}${linhaQ("Depois do dia 15", q[1])}${linhaQ("Mês", d.mes_total).replace("<tr>", '<tr class="grupo">')}</tbody>
    </table></div>

    <h2>Receitas</h2>
    <div class="tabela"><table class="mes">
      <thead><tr><th>Data</th><th>Receita</th><th>Forma</th><th class="num">Valor</th><th>Status</th><th>Recebido em</th><th>Valor recebido</th></tr></thead>
      <tbody>${d.receitas.map((l) => linhaPagavel(l, true)).join("") || '<tr><td colspan="7" class="muted">Nenhuma receita neste mês.</td></tr>'}</tbody>
    </table></div>

    <h2>Contas</h2>
    <div class="tabela"><table class="mes">
      <thead><tr><th>Vencimento</th><th>Grupo</th><th>Conta</th><th>Forma</th><th class="num">Valor</th><th>Status</th><th>Pago em</th><th>Valor pago</th></tr></thead>
      <tbody>${d.contas.map((l) => linhaPagavel(l)).join("") || '<tr><td colspan="8" class="muted">Nenhuma conta neste mês.</td></tr>'}</tbody>
    </table></div>

    <h2>Cartões</h2>
    <div class="tabela"><table class="mes">
      <thead><tr><th>Vencimento</th><th>Cartão</th><th class="num">Orçado</th><th class="num">Realizado</th><th class="num">Diferença</th><th class="num">%</th><th>Status</th><th>Pago em</th><th>Valor pago</th></tr></thead>
      <tbody>${d.cartoes.map(linhaCartao).join("") || '<tr><td colspan="9" class="muted">Nenhum cartão ativo.</td></tr>'}</tbody>
    </table></div>
    <p class="muted">Orçado = soma dos itens do orçamento pagos nesse cartão, de qualquer grupo. Realizado = fatura que vence neste mês (vem do Organizze ou da importação de fatura).</p>

    <h2>Resumo</h2>
    <div class="cartoes-resumo">
      ${Object.entries(r.por_grupo).map(([g, v]) => `<div class="kpi"><div class="rot">Contas · ${{ essencial: "Essencial", estilo_vida: "Estilo de vida", investimentos: "Investimentos" }[g]}</div><div class="val">${fmt(v)}</div></div>`).join("")}
      ${Object.entries(r.por_cartao).map(([n, v]) => `<div class="kpi"><div class="rot">Cartão · ${esc(n)}</div><div class="val">${fmt(v)}</div></div>`).join("")}
    </div>`;

  $("#mesAnt", el).onclick = () => irMes(d.ano, d.mes - 1);
  $("#mesProx", el).onclick = () => irMes(d.ano, d.mes + 1);
  $("#selMes", el).onchange = (e) => irMes(d.ano, +e.target.value);
  $("#selAno", el).onchange = (e) => irMes(+e.target.value, d.mes);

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
      const y = document.querySelector("main").scrollTop;
      desenharMes(el, novo);
      document.querySelector("main").scrollTop = y;
    } catch (err) { avisar(err.message, true); }
  };
}
