"use strict";
// Investimentos: juros compostos, com valores digitados ou tirados do orçamento.

// o que foi digitado vale enquanto o app estiver aberto
const INVEST = { origem: "livre", inicial: "", mensal: "", taxa: "", tipo: "anual", periodo: "12", unidade: "meses", aba: "grafico" };

function graficoInvest(linhas) {
  const L = 900, A = 260, E = 90, B = 24, T = 10;
  const max = Math.max(1, ...linhas.map((l) => l.acumulado));
  const x = (i) => E + (linhas.length === 1 ? 0 : (i * (L - E - 10)) / (linhas.length - 1));
  const y = (v) => T + (A - T - B) * (1 - v / max);
  const curva = (campo, cor) => `<polyline fill="none" stroke="${cor}" stroke-width="2.5" points="${linhas.map((l, i) => `${x(i)},${y(l[campo])}`).join(" ")}"/>`;
  const marcas = [0, 0.25, 0.5, 0.75, 1].map((f) => `<line x1="${E}" x2="${L - 10}" y1="${y(max * f)}" y2="${y(max * f)}" stroke="var(--linha)"/>
    <text x="${E - 8}" y="${y(max * f) + 4}" text-anchor="end" font-size="11" fill="var(--suave)">${f ? fmt(Math.round(max * f)) : "R$ 0"}</text>`).join("");
  return `<div class="painel"><p class="sub"><span style="color:var(--ouro)">■</span> Total acumulado &nbsp; <span style="color:var(--marinho-800)">■</span> Valor investido</p>
    <svg viewBox="0 0 ${L} ${A}" width="100%" role="img" aria-label="Evolução do valor investido e do total acumulado">${marcas}
      ${curva("investido", "var(--marinho-800)")}${curva("acumulado", "var(--ouro)")}
      <text x="${E}" y="${A - 4}" font-size="11" fill="var(--suave)">${linhas[0].rotulo}</text>
      <text x="${L - 10}" y="${A - 4}" text-anchor="end" font-size="11" fill="var(--suave)">${linhas.at(-1).rotulo}</text></svg></div>`;
}

PAGINAS.investimentos = async (el) => {
  const { itens } = await api("/api/investimentos");
  if (!["livre", "todos"].includes(INVEST.origem) && !itens.some((i) => String(i.id) === INVEST.origem)) INVEST.origem = "livre";
  const opcoes = (lista, atual) => lista.map(([v, t]) => `<option value="${v}" ${v === atual ? "selected" : ""}>${esc(t)}</option>`).join("");
  const campo = (rotulo, nome, extra = "") => `<label class="campo">${rotulo}<input name="${nome}" value="${esc(INVEST[nome])}" inputmode="decimal" ${extra}></label>`;
  const mesAno = (l) => (l.ano ? `${NOMES_MES[l.mes - 1].slice(0, 3).toLowerCase()}/${l.ano}` : `mês ${l.n}`);
  let resultado = null;

  const desenharResultado = () => {
    const saida = $("#invSaida", el);
    if (!resultado) { saida.innerHTML = ""; return; }
    const r = resultado;
    const linhas = r.linhas.map((l) => ({ ...l, rotulo: mesAno(l) }));
    saida.innerHTML = `
      <div class="cartoes-resumo">
        <div class="kpi principal"><div class="rot">Valor total final</div><div class="val">${fmtKpi(r.final)}</div></div>
        <div class="kpi"><div class="rot">Valor total investido</div><div class="val">${fmtKpi(r.investido)}</div></div>
        <div class="kpi"><div class="rot">Total em juros</div><div class="val">${fmtKpi(r.juros)}</div></div>
      </div>
      ${r.repetido ? `<p class="painel alerta">O orçamento não vai até o fim do período: de ${mesAno(r.repetido)} em diante repeti o último valor preenchido.</p>` : ""}
      <p class="muted">Valores brutos: sem imposto de renda nem inflação.</p>
      <nav class="abas" role="tablist">${[["grafico", "Gráfico"], ["tabela", "Tabela mês a mês"]].map(([v, t]) => `<button type="button" role="tab" data-ver="${v}" aria-selected="${INVEST.aba === v}">${t}</button>`).join("")}</nav>
      ${INVEST.aba === "grafico" ? graficoInvest(linhas) : `<div class="tabela rolagem"><table>
        <thead><tr><th>Mês</th><th class="num">Aporte</th><th class="num">Juros</th><th class="num">Total investido</th><th class="num">Total de juros</th><th class="num">Total acumulado</th></tr></thead>
        <tbody>${linhas.map((l) => `<tr><td>${l.rotulo}</td><td class="num">${fmt(l.aporte)}</td><td class="num">${fmt(l.juros)}</td><td class="num">${fmt(l.investido)}</td><td class="num">${fmt(l.juros_total)}</td><td class="num">${fmt(l.acumulado)}</td></tr>`).join("")}</tbody></table></div>`}`;
  };

  const desenhar = () => {
    const livre = INVEST.origem === "livre";
    el.innerHTML = `
      <div class="cabecalho"><div><h1>Investimentos</h1><p class="sub">Quanto você terá no fim do período, com juros compostos.</p></div></div>
      <form class="painel" id="invForm" novalidate>
        <div class="linha-campos">
          <label class="campo">Partir de<select name="origem">${opcoes([["livre", "Simulação livre"], ...(itens.length ? [["todos", "Todos os investimentos do orçamento"]] : []), ...itens.map((i) => [String(i.id), i.nome])], INVEST.origem)}</select></label>
          ${campo("Valor inicial (R$)", "inicial", 'placeholder="0,00"')}
          ${livre ? campo("Valor mensal (R$)", "mensal", 'placeholder="0,00"') : '<label class="campo">Valor mensal<input value="vem do Orçamento" disabled></label>'}
        </div>
        <div class="linha-campos">
          ${campo("Taxa de juros (%)", "taxa", 'placeholder="13,75"')}
          <label class="campo">Taxa<select name="tipo">${opcoes([["anual", "anual"], ["mensal", "mensal"]], INVEST.tipo)}</select></label>
          ${campo("Período", "periodo")}
          <label class="campo">Em<select name="unidade">${opcoes([["meses", "meses"], ["anos", "anos"]], INVEST.unidade)}</select></label>
        </div>
        <div class="linha-campos"><button class="primario">Calcular</button><button type="button" data-limpar>Limpar</button>
          ${livre || INVEST.origem === "todos" ? "" : '<span class="muted">O valor inicial e a taxa deste item ficam guardados.</span>'}</div>
      </form>
      <div id="invSaida"></div>`;
    desenharResultado();
  };

  // ao escolher um item, vem o que foi guardado dele; em "todos", a soma dos valores iniciais
  const escolher = (origem) => {
    INVEST.origem = origem;
    const item = itens.find((i) => String(i.id) === origem);
    if (item) Object.assign(INVEST, { inicial: item.inicial === null ? "" : numBR(item.inicial), taxa: item.taxa || INVEST.taxa, tipo: item.taxa ? item.tipo : INVEST.tipo });
    if (origem === "todos") {
      const soma = itens.reduce((t, i) => t + (i.inicial || 0), 0);
      INVEST.inicial = soma ? numBR(soma) : "";
    }
    resultado = null;
    desenhar();
  };

  el.oninput = (e) => { if (e.target.name && e.target.name !== "origem") INVEST[e.target.name] = e.target.value; };
  el.onchange = (e) => {
    if (e.target.name === "origem") escolher(e.target.value);
    else if (e.target.name) INVEST[e.target.name] = e.target.value;
  };
  el.onsubmit = async (e) => {
    e.preventDefault();
    try {
      resultado = await api("/api/investimentos/simular", { json: { ...INVEST } });
      const item = itens.find((i) => String(i.id) === INVEST.origem);
      if (item) Object.assign(item, { inicial: resultado.inicial, taxa: INVEST.taxa, tipo: INVEST.tipo });
      desenharResultado();
    } catch (err) { resultado = null; desenharResultado(); avisar(err.message, true); }
  };
  el.onclick = (e) => {
    const aba = e.target.closest("[data-ver]");
    if (aba) { INVEST.aba = aba.dataset.ver; desenharResultado(); return; }
    if (e.target.closest("[data-limpar]")) {
      Object.assign(INVEST, { inicial: "", mensal: "", taxa: "", tipo: "anual", periodo: "12", unidade: "meses" });
      escolher("livre");
    }
  };
  desenhar();
};
