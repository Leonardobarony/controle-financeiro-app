"use strict";
// Tela 3: Estilo de Vida (cartões) e Tela 4: Início.

function barra(pct, alerta) {
  const w = Math.min(100, Math.max(0, pct || 0));
  return `<div class="barra"><div class="barra-in ${alerta === "100" ? "b100" : alerta === "80" ? "b80" : ""}" style="width:${w}%"></div></div>`;
}

// ---------- Estilo de Vida (lançamento manual por semana; não usa os dados do cartão)
function pctTexto(l) {
  return l.pct === null ? (l.gasto > 0 ? "sem limite" : "—") : `${l.pct.toLocaleString("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 })}%`;
}
function alertaTxt(l) {
  return l.alerta === "100" ? '<span class="etiqueta erro">estourou</span>' : l.alerta === "80" ? '<span class="etiqueta sug">80%</span>' : "";
}
function barraItem(l) {
  return `<div class="pct-linha">${barra(l.pct === null && l.gasto > 0 ? 100 : l.pct, l.alerta)}<span>${pctTexto(l)}</span></div>`;
}

// Avisos de uma categoria do Estilo de Vida: estourou, 80%, ritmo do mês e comparação com a média.
function avisosCategoria(c) {
  const a = [];
  if (c.alerta === "100") a.push('<span class="etiqueta erro">estourou</span>');
  else if (c.alerta === "80") a.push('<span class="etiqueta sug">80%</span>');
  if (c.projecao) a.push(`<span class="etiqueta sug" title="Gasto até hoje ÷ dias decorridos × dias do mês">no ritmo atual termina em ${esc(fmt(c.projecao))}, acima do limite de ${esc(fmt(c.limite))}</span>`);
  if (c.acima_da_media) a.push(`<span class="etiqueta sug">acima da média de ${esc(plural(c.meses_media, "mês", "meses"))}</span>`);
  return a.join(" ");
}
function tabelaCategorias(cats) {
  if (!cats.length) return "";
  return `<h2 class="sub-titulo">Por categoria</h2>
    <div class="grade-wrap"><table class="grade estilo"><thead><tr><th class="rot">Categoria</th><th class="num">Limite</th><th class="num">Gasto</th><th class="num">Saldo</th>
      <th class="col-barra">% usado</th><th class="num" title="Média dos até 3 meses anteriores que tiveram gasto na categoria">Média anterior</th><th>Aviso</th></tr></thead>
      <tbody>${cats.map((c) => `<tr><th class="rot">${esc(c.categoria)} <span class="muted">${esc(plural(c.itens, "item", "itens"))}</span></th>
        <td class="num">${fmt(c.limite)}</td><td class="num">${fmt(c.gasto)}</td><td class="num ${c.saldo < 0 ? "neg" : ""}">${fmt(c.saldo)}</td>
        <td>${barraItem(c)}</td><td class="num">${c.media_anterior === null ? '<span class="muted">—</span>' : fmt(c.media_anterior)}</td><td>${avisosCategoria(c)}</td></tr>`).join("")}</tbody></table></div>`;
}

PAGINAS.estilo = async (el) => {
  const q = new URLSearchParams(location.hash.split("?")[1] || "");
  const p = mesPadrao();
  const ano = +(q.get("ano") || p.ano);
  const mes = +(q.get("mes") || p.mes);
  if (q.get("ano")) FILTRO.set(ano, mes);
  const ir = (a, m) => { if (m < 1) { a--; m = 12; } if (m > 12) { a++; m = 1; } location.hash = `#estilo?ano=${a}&mes=${m}`; };
  let e = await api(`/api/estilo?ano=${ano}&mes=${mes}`);
  const mm = String(mes).padStart(2, "0");
  const dd = (n) => String(n).padStart(2, "0");
  const linha = (l) => `<tr data-item="${l.item_id}">
    <th class="rot">${esc(l.nome)} <span data-alerta>${alertaTxt(l)}</span></th>
    <td class="num">${fmt(l.limite)}</td>
    ${e.semanas.map((s) => `<td class="cel"><input data-semana="${s.semana}" value="${l.semanas[s.semana] ? numBR(l.semanas[s.semana]) : ""}" inputmode="decimal"></td>`).join("")}
    <td class="num" data-gasto></td><td class="num" data-saldo></td><td data-pct></td></tr>`;
  el.innerHTML = `
    <div class="cabecalho">
      <div><h1>Estilo de Vida</h1><p class="sub">Lance quanto gastou em cada item, semana a semana. O limite vem do orçamento do mês.</p></div>
      <div class="acoes">${navMes(ano, mes, { id: "estilo" })}</div>
    </div>
    <div class="cartoes-resumo" id="kpisEstilo"></div>
    <div id="resumoCategorias"></div>
    <div class="grade-wrap"><table class="grade estilo">
      <thead><tr><th class="rot">Item</th><th class="num">Limite</th>
        ${e.semanas.map((s) => `<th class="num">Semana ${s.semana}<br><span class="muted">${dd(s.inicio)}–${dd(s.fim)}/${mm}</span></th>`).join("")}
        <th class="num">Gasto</th><th class="num">Saldo</th><th class="col-barra">% usado</th></tr></thead>
      <tbody>${e.itens.map(linha).join("") || `<tr><td colspan="9" class="vazio-linha">Nenhum item de Estilo de Vida neste mês. <a href="#orcamento">Cadastrar no Orçamento</a></td></tr>`}
        <tr class="grupo"><th class="rot">Total</th><td class="num" id="totLim"></td>
        ${e.semanas.map((s) => `<td class="num" data-tot-semana="${s.semana}"></td>`).join("")}<td class="num" id="totGasto"></td><td class="num" id="totSaldo"></td><td></td></tr>
      </tbody>
    </table></div>
    <p class="muted">Digite o valor e tecle Enter (Enter desce para o próximo item). Semana 1 = dias 1 a 7, semana 2 = 8 a 14, e assim por diante.</p>`;

  function totais() {
    const s = e.total_limite - e.total_gasto;
    $("#kpisEstilo", el).innerHTML = `
      <div class="kpi"><div class="rot">Limite do mês</div><div class="val">${fmtKpi(e.total_limite)}</div></div>
      <div class="kpi"><div class="rot">Gasto lançado</div><div class="val">${fmtKpi(e.total_gasto)}</div></div>
      <div class="kpi principal"><div class="rot">Saldo</div><div class="val ${s < 0 ? "neg" : ""}">${fmtKpi(s)}</div></div>
      <div class="kpi"><div class="rot">Itens acima de 80%</div><div class="val">${e.itens.filter((l) => l.alerta).length}</div></div>`;
    $("#resumoCategorias", el).innerHTML = tabelaCategorias(e.categorias);
    $("#totLim", el).textContent = fmt(e.total_limite);
    $("#totGasto", el).textContent = fmt(e.total_gasto);
    $("#totSaldo", el).textContent = fmt(s);
    $("#totSaldo", el).className = `num ${s < 0 ? "neg" : ""}`;
    e.semanas.forEach((x) => ($(`[data-tot-semana="${x.semana}"]`, el).textContent = fmt(e.por_semana[x.semana])));
    for (const l of e.itens) {
      const tr = $(`tr[data-item="${l.item_id}"]`, el);
      if (!tr) continue;
      $("[data-gasto]", tr).textContent = fmt(l.gasto);
      $("[data-saldo]", tr).textContent = fmt(l.saldo);
      $("[data-saldo]", tr).className = `num ${l.saldo < 0 ? "neg" : ""}`;
      $("[data-pct]", tr).innerHTML = barraItem(l);
      $("[data-alerta]", tr).innerHTML = alertaTxt(l);
    }
  }
  totais();
  el.addEventListener("mudames", (ev) => ev.detail.id === "estilo" && ir(ev.detail.ano, ev.detail.mes));
  const tab = $("table.estilo", el);
  tab.addEventListener("focusin", (ev) => { if (ev.target.matches("input[data-semana]")) { ev.target.dataset.antes = ev.target.value; ev.target.select(); } });
  tab.addEventListener("change", async (ev) => {
    const inp = ev.target;
    if (!inp.matches("input[data-semana]")) return;
    const id = +inp.closest("tr").dataset.item;
    try {
      e = await api("/api/estilo/gasto", { json: { item_id: id, ano, mes, semana: +inp.dataset.semana, valor: inp.value } });
      const l = e.itens.find((x) => x.item_id === id);
      const v = l ? l.semanas[inp.dataset.semana] : 0;
      inp.value = v ? numBR(v) : "";
      totais();
    } catch (err) { avisar(err.message, true); inp.value = inp.dataset.antes || ""; }
  });
  tab.addEventListener("keydown", (ev) => {
    const inp = ev.target;
    if (!inp.matches("input[data-semana]")) return;
    if (ev.key === "Escape") { inp.value = inp.dataset.antes || ""; inp.blur(); }
    if (ev.key === "Enter" || ev.key === "ArrowDown" || ev.key === "ArrowUp") {
      ev.preventDefault();
      const todos = [...tab.querySelectorAll(`input[data-semana="${inp.dataset.semana}"]`)];
      const prox = todos[todos.indexOf(inp) + (ev.key === "ArrowUp" ? -1 : 1)];
      if (prox) prox.focus(); else inp.blur();
    }
  });
};

// ---------- Início
PAGINAS.inicio = async (el) => {
  const e = await api("/api/estado");
  if (!e.itens) {
    el.innerHTML = `<div class="cabecalho"><div><h1>Bem-vindo ao Controle Financeiro</h1>
      <p class="sub">Tudo fica guardado só neste computador. Para começar:</p></div>${chipUsuario()}</div>
      <div class="painel"><ol class="passos">
        <li><b>Cadastre seus cartões</b> de crédito (nome, dia de fechamento e de vencimento). <a href="#cartoes">Ir para Cartões</a></li>
        <li><b>Monte o orçamento:</b> importe a sua planilha "Controle Financeiro" (abas Orçamento_AAAA e Controle Semanal)
          <a href="#importar">Importar planilha</a>, ou crie os itens do zero com "Novo item". <a href="#orcamento">Abrir Orçamento</a></li>
        <li><b>Faturas dos cartões:</b> se você usa o Organizze, informe o e-mail e o token em <a href="#config">Configurações</a>;
          se não usa, importe o arquivo da fatura (CSV ou XLSX) em cada cartão.</li>
      </ol></div>`;
    ligarChip(el);
    return;
  }
  const pm = mesPadrao();
  const d = await api(`/api/inicio?ano=${pm.ano}&mes=${pm.mes}`);
  const lista = (xs, vazio) => xs.length ? `<table><tbody>${xs.map((x) => `<tr><td>${dataBR(x.vencimento)}</td><td>${esc(x.nome)}${x.grupo === "cartao" ? ' <span class="etiqueta">fatura</span>' : ""}</td><td class="num">${fmt(x.valor_previsto_cents)}</td></tr>`).join("")}</tbody></table>` : `<p class="muted">${vazio}</p>`;
  const pctInv = d.investimentos_orcados_ano ? Math.round(d.investido_ano * 1000 / d.investimentos_orcados_ano) / 10 : null;
  el.innerHTML = `
    <div class="cabecalho"><div><h1>Início</h1><p class="sub">${NOMES_MES[d.mes - 1]} de ${d.ano}${e.formas_pendentes ? ` · <a href="#importar">${plural(e.formas_pendentes, "item", "itens")} sem forma de pagamento</a>` : ""}</p></div>${chipUsuario()}</div>
    <div class="cartoes-resumo">
      <div class="kpi principal"><div class="rot">Sobra prevista do mês</div><div class="val ${d.sobra_prevista < 0 ? "neg" : ""}">${fmtKpi(d.sobra_prevista)}</div></div>
      <div class="kpi"><div class="rot">Sobra realizada (até agora)</div><div class="val ${d.sobra_realizada < 0 ? "neg" : ""}">${fmtKpi(d.sobra_realizada)}</div><div class="det">recebido ${fmt(d.receitas_recebidas)} de ${fmt(d.receitas_previstas)}</div></div>
      <div class="kpi"><div class="rot">Em aberto no mês</div><div class="val">${fmtKpi(d.total_em_aberto)}</div></div>
      <div class="kpi" data-grupo="investimentos"><div class="rot">Investido em ${d.ano}</div><div class="val">${fmtKpi(d.investido_ano)}</div><div class="det">${pctInv === null ? "" : `${pctInv.toLocaleString("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 })}% de ${fmt(d.investimentos_orcados_ano)} orçados`}</div></div>
    </div>
    <div class="grade-inicio">
      <div class="painel ${d.atrasadas.length ? "alerta" : ""}"><h2>Atrasadas</h2>${lista(d.atrasadas, "Nenhuma conta atrasada.")}</div>
      <div class="painel"><h2>Próximos 7 dias</h2>${lista(d.proximas, "Nada vence nos próximos 7 dias.")}</div>
      <div class="painel"><h2>Faturas dos cartões</h2>
        <table><thead><tr><th>Cartão</th><th class="num">Orçado</th><th class="num">Realizado</th><th class="num">Diferença</th></tr></thead><tbody>
        ${d.cartoes.map((c) => `<tr><td>${esc(c.nome)}${c.previa ? ' <span class="etiqueta sug">prévia</span>' : ""}</td><td class="num">${fmt(c.orcado)}</td>
          <td class="num">${c.realizado === null ? '<span class="muted">sem dados</span>' : fmt(c.realizado)}</td>
          <td class="num ${c.diferenca > 0 ? "neg" : ""}">${c.diferenca === null ? "" : fmt(c.diferenca)}</td></tr>`).join("")}</tbody></table></div>
      <div class="painel"><h2>Estilo de Vida acima de 80%</h2>
        ${d.estilo_acima.length ? `<table><tbody>${d.estilo_acima.map((l) => `<tr><td>${esc(l.nome)}</td><td class="col-barra">${barra(l.pct === null ? 100 : l.pct, l.alerta)}</td><td class="num ${l.alerta === "100" ? "neg" : ""}">${l.pct === null ? "sem limite" : `${l.pct.toLocaleString("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 })}%`}</td><td class="num">${fmt(l.gasto)} de ${fmt(l.limite)}</td></tr>`).join("")}</tbody></table>`
          : '<p class="muted">Todos os itens abaixo de 80% do limite.</p>'}
        ${d.estilo_categorias_acima.length ? `<h3>Por categoria</h3><table><tbody>${d.estilo_categorias_acima.map((c) => `<tr><td>${esc(c.categoria)}</td><td class="num">${fmt(c.gasto)} de ${fmt(c.limite)}</td><td>${avisosCategoria(c)}</td></tr>`).join("")}</tbody></table>` : ""}</div>
    </div>`;
  ligarChip(el);
};
