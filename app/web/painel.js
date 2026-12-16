"use strict";
// Tela 3: Estilo de Vida (cartões) e Tela 4: Início.

function barra(pct, alerta) {
  const w = Math.min(100, Math.max(0, pct || 0));
  return `<div class="barra"><div class="barra-in ${alerta === "100" ? "b100" : alerta === "80" ? "b80" : ""}" style="width:${w}%"></div></div>`;
}

// ---------- Estilo de Vida por categoria (gasto automático: faturas do mês e contas pagas)
function pctTexto(l) {
  return l.pct === null ? (l.gasto > 0 ? "sem limite" : "—") : `${l.pct.toLocaleString("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 })}%`;
}
function barraItem(l) {
  return `<div class="pct-linha">${barra(l.pct === null && l.gasto > 0 ? 100 : l.pct, l.alerta)}<span>${pctTexto(l)}</span></div>`;
}

// Avisos de uma categoria do Estilo de Vida: estourou, 80% e comparação com a média.
function avisosCategoria(c) {
  const a = [];
  if (c.alerta === "100") a.push('<span class="etiqueta erro">estourou</span>');
  else if (c.alerta === "80") a.push('<span class="etiqueta sug">80%</span>');
  if (c.acima_da_media) a.push(`<span class="etiqueta sug">acima da média de ${esc(plural(c.meses_media, "mês", "meses"))}</span>`);
  return a.join(" ");
}
function tabelaCategorias(cats) {
  const itens = (c) => esc(c.itens.map((i) => `${i.nome}: ${fmt(i.limite)}`).join("\n"));
  return `<div class="grade-wrap"><table class="grade estilo"><thead><tr><th class="rot">Categoria</th><th class="num">Limite</th><th class="num">Gasto</th><th class="num">Saldo</th>
      <th class="col-barra">% usado</th><th class="num" title="Média dos até 3 meses anteriores que tiveram gasto na categoria">Média anterior</th><th>Aviso</th></tr></thead>
      <tbody>${cats.map((c, n) => `<tr><th class="rot"><button type="button" class="abre" data-abre="${n}" aria-expanded="false" aria-label="Itens de ${esc(c.categoria)}">+</button> ${esc(c.categoria)} <span class="muted dica-itens" tabindex="0" title="${itens(c)}">${esc(plural(c.itens.length, "item", "itens"))}</span></th>
        <td class="num">${fmt(c.limite)}</td><td class="num">${fmt(c.gasto)}</td><td class="num ${c.saldo < 0 ? "neg" : ""}">${fmt(c.saldo)}</td>
        <td>${barraItem(c)}</td><td class="num">${c.media_anterior === null ? '<span class="muted">—</span>' : fmt(c.media_anterior)}</td><td>${avisosCategoria(c)}</td></tr>${c.itens.map((i) => `<tr class="sub-item" data-de="${n}" hidden><th class="rot">${esc(i.nome)}</th><td class="num">${fmt(i.limite)}</td><td colspan="5"></td></tr>`).join("")}`).join("")
        || '<tr><td colspan="7" class="vazio-linha">Nenhum item de Estilo de Vida neste mês. <a href="#orcamento">Cadastrar no Orçamento</a></td></tr>'}</tbody></table></div>`;
}

PAGINAS.estilo = async (el) => {
  const q = new URLSearchParams(location.hash.split("?")[1] || "");
  const p = mesPadrao();
  const ano = +(q.get("ano") || p.ano);
  const mes = +(q.get("mes") || p.mes);
  if (q.get("ano")) FILTRO.set(ano, mes);
  const ir = (a, m) => { if (m < 1) { a--; m = 12; } if (m > 12) { a++; m = 1; } location.hash = `#estilo?ano=${a}&mes=${m}`; };
  const e = await api(`/api/estilo?ano=${ano}&mes=${mes}`);
  const s = e.total_limite - e.total_gasto;
  el.innerHTML = `
    <div class="cabecalho">
      <div><h1>Estilo de Vida</h1><p class="sub">O limite vem do orçamento do mês. O gasto soma sozinho as faturas que vencem no mês e as contas pagas, por categoria.</p></div>
      <div class="acoes">${navMes(ano, mes, { id: "estilo" })}</div>
    </div>
    <div class="cartoes-resumo">
      <div class="kpi"><div class="rot">Limite do mês</div><div class="val">${fmtKpi(e.total_limite)}</div></div>
      <div class="kpi"><div class="rot">Gasto do mês</div><div class="val">${fmtKpi(e.total_gasto)}</div></div>
      <div class="kpi principal"><div class="rot">Saldo</div><div class="val ${s < 0 ? "neg" : ""}">${fmtKpi(s)}</div></div>
      <div class="kpi"><div class="rot">Categorias acima de 80%</div><div class="val">${e.categorias.filter((c) => c.alerta).length}</div></div>
    </div>
    ${tabelaCategorias(e.categorias)}
    ${e.sem_categoria_cartao ? `<p class="muted">${fmt(e.sem_categoria_cartao)} em compras sem categoria nas faturas deste mês não entram aqui.</p>` : ""}
    <p class="muted">Use o + para ver os itens de cada categoria, com o limite de cada um. O gasto é somado só na categoria.</p>`;
  el.addEventListener("click", (ev) => {
    const b = ev.target.closest("button[data-abre]");
    if (!b) return;
    const abrir = b.getAttribute("aria-expanded") !== "true";
    b.setAttribute("aria-expanded", abrir);
    b.textContent = abrir ? "−" : "+";
    el.querySelectorAll(`tr[data-de="${b.dataset.abre}"]`).forEach((tr) => (tr.hidden = !abrir));
  });
  el.addEventListener("mudames", (ev) => ev.detail.id === "estilo" && ir(ev.detail.ano, ev.detail.mes));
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
        <li><b>Faturas dos cartões:</b> importe o arquivo da fatura (CSV ou XLSX) ou digite as compras, em cada cartão.</li>
      </ol></div>`;
    ligarChip(el);
    return;
  }
  const pm = mesPadrao();
  const buscar = () => api(`/api/inicio?ano=${pm.ano}&mes=${pm.mes}`);
  // o que foi pago aqui continua na lista, com Desfazer, até sair da tela
  const pagas = new Map();
  const chave = (x) => (x.cartao_id ? `k${x.cartao_id}` : `c${x.id}`);
  let d;
  const desenhar = () => {
    const lista = (nome, vazio) => {
      const xs = [...d[nome], ...[...pagas.values()].filter((p) => p.lista === nome).map((p) => p.linha)]
        .sort((a, b) => a.vencimento.localeCompare(b.vencimento));
      if (!xs.length) return `<p class="muted">${vazio}</p>`;
      return `<table><tbody>${xs.map((x) => {
        const paga = pagas.has(chave(x));
        return `<tr><td>${dataBR(x.vencimento)}</td><td>${esc(x.nome)}${x.grupo === "cartao" ? ' <span class="etiqueta">fatura</span>' : ""}</td><td class="num">${fmt(x.valor_previsto_cents)}</td>
          <td class="num">${paga ? '<span class="muted">Pago</span> ' : ""}<button type="button" class="mini" data-pagar="${chave(x)}" data-lista="${nome}">${paga ? "Desfazer" : "Pagar"}</button></td></tr>`;
      }).join("")}</tbody></table>`;
    };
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
        <div class="painel ${d.atrasadas.length ? "alerta" : ""}"><h2>Atrasadas</h2>${lista("atrasadas", "Nenhuma conta atrasada.")}</div>
        <div class="painel"><h2>Próximos 7 dias</h2>${lista("proximas", "Nada vence nos próximos 7 dias.")}</div>
        <div class="painel"><h2>Faturas dos cartões</h2>
          <table><thead><tr><th>Cartão</th><th class="num">Orçado</th><th class="num">Realizado</th><th class="num">Diferença</th></tr></thead><tbody>
          ${d.cartoes.map((c) => `<tr><td>${esc(c.nome)}${c.previa ? ' <span class="etiqueta sug">prévia</span>' : ""}</td><td class="num">${fmt(c.orcado)}</td>
            <td class="num">${c.realizado === null ? '<span class="muted">sem dados</span>' : fmt(c.realizado)}</td>
            <td class="num ${c.diferenca > 0 ? "neg" : ""}">${c.diferenca === null ? "" : fmt(c.diferenca)}</td></tr>`).join("")}</tbody></table></div>
        <div class="painel"><h2>Estilo de Vida acima de 80%</h2>
          ${d.estilo_categorias_acima.length ? `<table><tbody>${d.estilo_categorias_acima.map((c) => `<tr><td>${esc(c.categoria)}</td><td class="col-barra">${barra(c.pct === null ? 100 : c.pct, c.alerta)}</td><td class="num ${c.alerta === "100" ? "neg" : ""}">${pctTexto(c)}</td><td class="num">${fmt(c.gasto)} de ${fmt(c.limite)}</td></tr>`).join("")}</tbody></table>`
            : '<p class="muted">Todas as categorias abaixo de 80% do limite.</p>'}</div>
      </div>`;
    ligarChip(el);
  };
  el.addEventListener("click", async (ev) => {
    const b = ev.target.closest("button[data-pagar]");
    if (!b) return;
    const k = b.dataset.pagar;
    const feita = pagas.get(k);
    const linha = feita ? feita.linha : d[b.dataset.lista].find((x) => chave(x) === k);
    const corpo = feita ? { status: "a_pagar" } : { status: "pago", data_pagamento: hojeISO() }; // valor pago: o previsto
    if (linha.cartao_id) Object.assign(corpo, { cartao_id: linha.cartao_id, ano: linha.ano, mes: linha.mes });
    else corpo.id = linha.id;
    b.disabled = true;
    try {
      await api(linha.cartao_id ? "/api/mes/cartao" : "/api/mes/conta", { json: corpo });
      if (feita) pagas.delete(k);
      else pagas.set(k, { lista: b.dataset.lista, linha });
      d = await buscar();
      const y = document.querySelector("main").scrollTop;
      desenhar();
      document.querySelector("main").scrollTop = y;
    } catch (err) { b.disabled = false; avisar(err.message, true); }
  });
  d = await buscar();
  desenhar();
};
