"use strict";
// Tela 3: Estilo de vida (cartões) e Tela 4: Início.

function barra(pct, alerta) {
  const w = Math.min(100, Math.max(0, pct || 0));
  return `<div class="barra"><div class="barra-in ${alerta === "100" ? "b100" : alerta === "80" ? "b80" : ""}" style="width:${w}%"></div></div>`;
}

// ---------- Estilo de vida
PAGINAS.estilo = async (el) => {
  const q = new URLSearchParams(location.hash.split("?")[1] || "");
  const h = new Date();
  const ano = +(q.get("ano") || h.getFullYear());
  const mes = +(q.get("mes") || h.getMonth() + 1);
  const [e, lig] = await Promise.all([api(`/api/estilo?ano=${ano}&mes=${mes}`), api("/api/ligacoes")]);
  const ir = (a, m) => { if (m < 1) { a--; m = 12; } if (m > 12) { a++; m = 1; } location.hash = `#estilo?ano=${a}&mes=${m}`; };
  const semanas = e.semanas;
  const semTxt = (s) => { const d = new Date(s + "T12:00"); const f = new Date(d); f.setDate(d.getDate() + 6);
    return `${String(d.getDate()).padStart(2, "0")}/${String(d.getMonth() + 1).padStart(2, "0")}–${String(f.getDate()).padStart(2, "0")}/${String(f.getMonth() + 1).padStart(2, "0")}`; };
  const opcoesItens = (atual) => `<option value="">— escolher —</option>${lig.itens.map((i) => `<option value="${i.id}" ${i.id === atual ? "selected" : ""}>${esc(i.nome)}${i.ativo ? "" : " (desativado)"}</option>`).join("")}`;
  el.innerHTML = `
    <div class="cabecalho">
      <div><h1>Estilo de vida</h1><p class="sub">Gasto pelo mês da fatura. Compras entram pelo item ligado à categoria; itens pagos fora do cartão contam o que foi pago no Controle Semanal.</p></div>
      <div class="acoes"><button id="ant">◀</button><b>${NOMES_MES[mes - 1]} ${ano}</b><button id="prox">▶</button></div>
    </div>
    ${lig.novas ? `<div class="painel alerta"><b>${lig.novas} categoria(s) nova(s) sem ligação.</b> Classifique abaixo para o gasto entrar no item certo.</div>` : ""}
    <div class="cartoes-resumo">
      <div class="kpi"><div class="rot">Limite do mês</div><div class="val">${fmt(e.total_limite)}</div></div>
      <div class="kpi"><div class="rot">Gasto</div><div class="val">${fmt(e.total_gasto)}</div></div>
      <div class="kpi"><div class="rot">Saldo</div><div class="val ${e.total_limite - e.total_gasto < 0 ? "neg" : ""}">${fmt(e.total_limite - e.total_gasto)}</div></div>
      <div class="kpi"><div class="rot">Compras sem ligação</div><div class="val">${fmt(e.sem_ligacao.total)}</div></div>
    </div>
    <div class="tabela"><table>
      <thead><tr><th>Item</th><th class="num">Limite</th><th class="num">Gasto</th><th class="num">Saldo</th><th style="width:180px">% usado</th>
        ${semanas.map((s) => `<th class="num">Semana ${semTxt(s)}</th>`).join("")}</tr></thead>
      <tbody>${e.itens.map((l) => `<tr>
        <td>${esc(l.nome)} ${l.alerta === "100" ? '<span class="etiqueta erro">estourou</span>' : l.alerta === "80" ? '<span class="etiqueta sug">80%</span>' : ""}</td>
        <td class="num">${fmt(l.limite)}</td><td class="num">${fmt(l.gasto)}</td>
        <td class="num ${l.saldo < 0 ? "neg" : ""}">${fmt(l.saldo)}</td>
        <td><div class="pct-linha">${barra(l.pct === null && l.gasto > 0 ? 100 : l.pct, l.alerta)}<span>${l.pct === null ? (l.gasto > 0 ? "sem limite" : "—") : `${l.pct.toLocaleString("pt-BR")}%`}</span></div></td>
        ${semanas.map((s) => `<td class="num">${l.semanas[s] ? fmt(l.semanas[s]) : ""}</td>`).join("")}</tr>`).join("")}</tbody>
    </table></div>
    ${Object.keys(e.sem_ligacao.categorias).length ? `<p class="muted">Sem ligação neste mês: ${Object.entries(e.sem_ligacao.categorias).map(([c, v]) => `${esc(c)} ${fmt(v)}`).join(" · ")}</p>` : ""}

    <h2>Ligação: categoria → item do orçamento</h2>
    <p class="muted">Categorias do Organizze ou dos arquivos importados. "Ignorar" tira a categoria do Estilo de vida (ex.: tarifas, parcelas de itens do Essencial).</p>
    ${lig.categorias.length ? `<div class="acoes"><button class="primario" id="btLig">Salvar ligações</button></div>
    <div class="tabela"><table>
      <thead><tr><th>Categoria</th><th class="num">Compras</th><th class="num">Total (todas as faturas)</th><th>Item de Estilo de vida</th><th>Ignorar</th></tr></thead>
      <tbody>${lig.categorias.map((c) => `<tr class="${c.nova ? "nova" : ""}" data-cat="${esc(c.categoria)}">
        <td>${esc(c.categoria)} ${c.nova ? '<span class="etiqueta sug">nova</span>' : ""}</td><td class="num">${c.compras}</td><td class="num">${fmt(c.total)}</td>
        <td><select name="item">${opcoesItens(c.item_id)}</select></td>
        <td><input type="checkbox" name="ignorar" ${c.ignorar ? "checked" : ""}></td></tr>`).join("")}</tbody>
    </table></div>` : '<div class="painel vazio">Ainda não há compras. Atualize do Organizze ou importe uma fatura.</div>'}`;
  $("#ant", el).onclick = () => ir(ano, mes - 1);
  $("#prox", el).onclick = () => ir(ano, mes + 1);
  const bt = $("#btLig", el);
  if (bt) bt.onclick = async () => {
    const ligacoes = [...el.querySelectorAll("tr[data-cat]")].map((tr) => ({
      categoria: tr.dataset.cat, item_id: tr.querySelector("[name=item]").value || null, ignorar: tr.querySelector("[name=ignorar]").checked }));
    try { await api("/api/ligacoes/salvar", { json: { ligacoes } }); avisar("Ligações salvas."); abrir(); }
    catch (err) { avisar(err.message, true); }
  };
};

// ---------- Início
PAGINAS.inicio = async (el) => {
  const e = await api("/api/estado");
  if (!e.itens) {
    el.innerHTML = `<h1>Bem-vindo ao Controle Financeiro</h1>
      <p class="sub">Tudo fica guardado só neste computador. Para começar:</p>
      <div class="painel"><ol class="passos">
        <li><b>Cadastre seus cartões</b> de crédito (nome, dia de fechamento e de vencimento). <a href="#cartoes">Ir para Cartões</a></li>
        <li><b>Monte o orçamento:</b> importe a sua planilha "Controle Financeiro" (abas Orçamento_AAAA e Controle Semanal)
          <a href="#importar">Importar planilha</a>, ou crie os itens do zero com "+ item" em cada grupo. <a href="#orcamento">Abrir Orçamento</a></li>
        <li><b>Faturas dos cartões:</b> se você usa o Organizze, informe o e-mail e o token em <a href="#config">Configurações</a>;
          se não usa, importe o arquivo da fatura (CSV ou XLSX) em cada cartão.</li>
      </ol></div>`;
    return;
  }
  const d = await api("/api/inicio");
  const lista = (xs, vazio) => xs.length ? `<table><tbody>${xs.map((x) => `<tr><td>${dataBR(x.vencimento)}</td><td>${esc(x.nome)}${x.grupo === "cartao" ? ' <span class="etiqueta">fatura</span>' : ""}</td><td class="num">${fmt(x.valor_previsto_cents)}</td></tr>`).join("")}</tbody></table>` : `<p class="muted">${vazio}</p>`;
  const pctInv = d.investimentos_orcados_ano ? Math.round(d.investido_ano * 1000 / d.investimentos_orcados_ano) / 10 : null;
  el.innerHTML = `
    <h1>Início</h1><p class="sub">${NOMES_MES[d.mes - 1]} de ${d.ano}${e.formas_pendentes ? ` · <a href="#importar">${e.formas_pendentes} itens sem forma de pagamento</a>` : ""}${d.categorias_novas ? ` · <a href="#estilo">${d.categorias_novas} categoria(s) nova(s) para classificar</a>` : ""}</p>
    <div class="cartoes-resumo">
      <div class="kpi"><div class="rot">Sobra prevista do mês</div><div class="val ${d.sobra_prevista < 0 ? "neg" : ""}">${fmt(d.sobra_prevista)}</div></div>
      <div class="kpi"><div class="rot">Sobra realizada (até agora)</div><div class="val ${d.sobra_realizada < 0 ? "neg" : ""}">${fmt(d.sobra_realizada)}</div><div class="rot">recebido ${fmt(d.receitas_recebidas)} de ${fmt(d.receitas_previstas)}</div></div>
      <div class="kpi"><div class="rot">Em aberto no mês</div><div class="val">${fmt(d.total_em_aberto)}</div></div>
      <div class="kpi"><div class="rot">Investido em ${d.ano}</div><div class="val">${fmt(d.investido_ano)}</div><div class="rot">${pctInv === null ? "" : `${pctInv.toLocaleString("pt-BR")}% de ${fmt(d.investimentos_orcados_ano)} orçados`}</div></div>
    </div>
    <div class="grade-inicio">
      <div class="painel ${d.atrasadas.length ? "alerta" : ""}"><h2>Atrasadas</h2>${lista(d.atrasadas, "Nenhuma conta atrasada.")}</div>
      <div class="painel"><h2>Próximos 7 dias</h2>${lista(d.proximas, "Nada vence nos próximos 7 dias.")}</div>
      <div class="painel"><h2>Faturas dos cartões</h2>
        <table><thead><tr><th>Cartão</th><th class="num">Orçado</th><th class="num">Realizado</th><th class="num">Diferença</th></tr></thead><tbody>
        ${d.cartoes.map((c) => `<tr><td>${esc(c.nome)}${c.previa ? ' <span class="etiqueta sug">prévia</span>' : ""}</td><td class="num">${fmt(c.orcado)}</td>
          <td class="num">${c.realizado === null ? '<span class="muted">sem dados</span>' : fmt(c.realizado)}</td>
          <td class="num ${c.diferenca > 0 ? "neg" : ""}">${c.diferenca === null ? "" : fmt(c.diferenca)}</td></tr>`).join("")}</tbody></table></div>
      <div class="painel"><h2>Estilo de vida acima de 80%</h2>
        ${d.estilo_acima.length ? `<table><tbody>${d.estilo_acima.map((l) => `<tr><td>${esc(l.nome)}</td><td style="width:140px">${barra(l.pct === null ? 100 : l.pct, l.alerta)}</td><td class="num ${l.alerta === "100" ? "neg" : ""}">${l.pct === null ? "sem limite" : `${l.pct.toLocaleString("pt-BR")}%`}</td><td class="num">${fmt(l.gasto)} de ${fmt(l.limite)}</td></tr>`).join("")}</tbody></table>`
          : '<p class="muted">Todos os itens abaixo de 80% do limite.</p>'}</div>
    </div>`;
};
