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
  const marcas = [0, 0.25, 0.5, 0.75, 1].map((f) => `<line x1="${E}" x2="${L - 10}" y1="${y(max * f)}" y2="${y(max * f)}" stroke="var(--cor-linha)"/>
    <text x="${E - 8}" y="${y(max * f) + 4}" text-anchor="end" font-size="11" fill="var(--cor-texto-suave)">${f ? fmt(Math.round(max * f)) : "R$ 0"}</text>`).join("");
  return `<div class="painel"><p class="sub"><span class="cor-s2">■</span> Total acumulado &nbsp; <span class="cor-s1">■</span> Valor investido. Passe o mouse no gráfico para ver o mês.</p>
    <svg viewBox="0 0 ${L} ${A}" width="100%" role="img" aria-label="Evolução do valor investido e do total acumulado">${marcas}
      ${curva("investido", "var(--cor-serie-1)")}${curva("acumulado", "var(--cor-serie-2)")}
      ${linhas.map((l, i) => `<rect class="inv-hit" x="${x(i) - (L - E - 10) / linhas.length / 2}" y="${T}" width="${(L - E - 10) / linhas.length}" height="${A - T - B}"><title>${esc(l.rotulo)}&#10;Total acumulado: ${esc(fmt(l.acumulado))}&#10;Valor investido: ${esc(fmt(l.investido))}</title></rect>`).join("")}
      <text x="${E}" y="${A - 4}" font-size="11" fill="var(--cor-texto-suave)">${linhas[0].rotulo}</text>
      <text x="${L - 10}" y="${A - 4}" text-anchor="end" font-size="11" fill="var(--cor-texto-suave)">${linhas.at(-1).rotulo}</text></svg></div>`;
}

const mesAnoBR = (s) => `${NOMES_MES[+s.slice(5) - 1].slice(0, 3).toLowerCase()}/${s.slice(0, 4)}`;

function situacaoMeta(i) {
  return { atingida: "Meta atingida", no_caminho: "No caminho", faltam: `Faltam ${fmt(i.extra)} por mês`,
    vencido: "Prazo vencido", nao_alcanca: "Não alcança com estes aportes", sem_prazo: "Sem prazo" }[i.situacao] || "—";
}

// quadro Metas: uma linha por item; a linha em edição ganha o formulário embaixo
function quadroMetas(itens, editando) {
  if (!itens.length) return "";
  const linha = (i) => {
    const pct = i.meta ? Math.min(100, Math.floor((i.guardado * 100) / i.meta)) : null;
    const previsao = i.situacao === "atingida" ? "atingida" : i.previsao ? mesAnoBR(i.previsao) : "—";
    return `<tr><td>${esc(i.nome)}</td><td class="num">${i.meta ? fmt(i.meta) : "—"}</td>
      <td class="num">${fmt(i.guardado)}</td><td>${pct === null ? "—" : `<progress max="100" value="${pct}"></progress> ${pct}%`}</td>
      <td>${previsao}</td><td>${i.prazo ? mesAnoBR(i.prazo) : "—"}</td><td>${situacaoMeta(i)}${i.meta && !i.taxa ? ' <span class="muted">(sem juros)</span>' : ""}</td>
      <td><button type="button" class="mini" data-meta="${i.id}">${i.meta ? "Editar" : "Definir meta"}</button></td></tr>
      ${editando !== i.id ? "" : `<tr><td colspan="8"><form id="metaForm" data-id="${i.id}" novalidate><div class="linha-campos">
        <label class="campo">Meta (R$)<input name="meta" value="${i.meta ? numBR(i.meta) : ""}" inputmode="decimal"></label>
        <label class="campo">Prazo (opcional)<input type="month" name="prazo" value="${i.prazo || ""}"></label>
        <label class="campo">Já guardado hoje (R$)<input name="saldo" value="${numBR(i.guardado)}" inputmode="decimal"></label>
        <label class="campo">Taxa de juros (%)<input name="taxa" value="${esc(i.taxa || "")}" inputmode="decimal"></label>
        <label class="campo">Juros<select name="tipo">${[["anual", "ao ano"], ["mensal", "ao mês"]].map(([v, t]) => `<option value="${v}" ${v === i.tipo ? "selected" : ""}>${t}</option>`).join("")}</select></label>
        <button class="primario">Salvar</button><button type="button" data-meta="">Cancelar</button></div></form></td></tr>`}`;
  };
  return `<div class="painel"><h2>Metas</h2>
    <p class="muted">"Já guardado" é o saldo informado mais os aportes marcados como pagos no Controle Semanal depois dele.</p>
    <div class="tabela rolagem"><table><thead><tr><th>Item</th><th class="num">Meta</th><th class="num">Já guardado</th><th>Progresso</th><th>Previsão</th><th>Prazo</th><th>Situação</th><th></th></tr></thead>
    <tbody>${itens.map(linha).join("")}</tbody></table></div></div>`;
}

const COMPARAR = { periodo: "12", unidade: "meses" };

// quadro "Por investimento": cada item no mesmo período, com o guardado e a taxa dele
function quadroPorItem() {
  return `<div class="painel"><h2>Por investimento</h2>
    <form id="compForm" class="linha-campos" novalidate>
      <label class="campo">Período<input name="periodo" value="${esc(COMPARAR.periodo)}" inputmode="numeric"></label>
      <label class="campo">Em<select name="unidade">${["meses", "anos"].map((u) => `<option ${u === COMPARAR.unidade ? "selected" : ""}>${u}</option>`).join("")}</select></label>
      <button>Atualizar</button></form>
    <div id="compSaida"></div></div>`;
}

function tabelaPorItem(r) {
  const taxa = (i) => (i.taxa ? `${esc(i.taxa)}% ${i.tipo === "mensal" ? "ao mês" : "ao ano"}` : "sem taxa");
  const nums = (i) => `<td class="num">${fmt(i.investido)}</td><td class="num">${fmt(i.juros)}</td><td class="num"><b>${fmt(i.final)}</b></td>`;
  return `${r.repetido ? `<p class="muted">De ${mesAnoBR(`${r.repetido.ano}-${String(r.repetido.mes).padStart(2, "0")}`)} em diante o último valor do orçamento se repete.</p>` : ""}
    <div class="tabela rolagem"><table><thead><tr><th>Item</th><th class="num">Já guardado</th><th>Juros</th><th class="num">Total investido</th><th class="num">Total em juros</th><th class="num">Total final</th></tr></thead>
    <tbody>${r.itens.map((i) => `<tr><td>${esc(i.nome)}</td><td class="num">${fmt(i.guardado)}</td><td>${taxa(i)}</td>${nums(i)}</tr>`).join("")}
    <tr><th>Total</th><th class="num">${fmt(r.total.guardado)}</th><th></th>${nums(r.total)}</tr></tbody></table></div>`;
}

PAGINAS.investimentos = async (el) => {
  let { itens } = await api("/api/investimentos");
  let editando = null;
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
      ${fecho([
        { rot: "Valor total investido", val: fmtKpi(r.investido) },
        { rot: "Total em juros", val: fmtKpi(r.juros) },
        { rot: "Valor total final", val: fmtKpi(r.final) },
      ], ["+", "="])}
      ${r.repetido ? `<p class="painel alerta">O orçamento não vai até o fim do período: de ${mesAno(r.repetido)} em diante repeti o último valor preenchido.</p>` : ""}
      <p class="muted">Valores brutos: sem imposto de renda nem inflação.</p>
      <div class="abas" role="tablist">${[["grafico", "Gráfico"], ["tabela", "Tabela mês a mês"]].map(([v, t]) => `<button type="button" role="tab" id="invAba-${v}" aria-controls="invPainel" data-ver="${v}" aria-selected="${INVEST.aba === v}">${t}</button>`).join("")}</div>
      <div id="invPainel" role="tabpanel" aria-labelledby="invAba-${INVEST.aba}">
      ${INVEST.aba === "grafico" ? graficoInvest(linhas) : `<div class="tabela rolagem"><table>
        <thead><tr><th>Mês</th><th class="num">Aporte</th><th class="num">Juros</th><th class="num">Total investido</th><th class="num">Total de juros</th><th class="num">Total acumulado</th></tr></thead>
        <tbody>${linhas.map((l) => `<tr><td>${l.rotulo}</td><td class="num">${fmt(l.aporte)}</td><td class="num">${fmt(l.juros)}</td><td class="num">${fmt(l.investido)}</td><td class="num">${fmt(l.juros_total)}</td><td class="num">${fmt(l.acumulado)}</td></tr>`).join("")}</tbody></table></div>`}</div>`;
  };

  const desenhar = () => {
    const livre = INVEST.origem === "livre";
    el.innerHTML = `
      <div class="cabecalho"><div><h1>Investimentos</h1><p class="sub">Quanto você terá no fim do período, com juros compostos.</p></div></div>
      ${quadroMetas(itens, editando)}
      ${itens.length ? quadroPorItem() : ""}
      <form class="painel" id="invForm" novalidate>
        <h2>Simulação</h2>
        <div class="linha-campos">
          <label class="campo">Partir de<select name="origem">${opcoes([["livre", "Simulação livre"], ...(itens.length ? [["todos", "Todos os investimentos do orçamento"]] : []), ...itens.map((i) => [String(i.id), i.nome])], INVEST.origem)}</select></label>
          ${campo("Valor inicial (R$)", "inicial", 'placeholder="0,00"')}
          ${livre ? campo("Valor mensal (R$)", "mensal", 'placeholder="0,00"') : '<label class="campo">Valor mensal<input value="vem do Orçamento" disabled></label>'}
        </div>
        <div class="linha-campos">
          ${campo("Taxa de juros (%)", "taxa", 'placeholder="13,75"')}
          <label class="campo">Juros<select name="tipo">${opcoes([["anual", "ao ano"], ["mensal", "ao mês"]], INVEST.tipo)}</select></label>
          ${campo("Período", "periodo")}
          <label class="campo">Em<select name="unidade">${opcoes([["meses", "meses"], ["anos", "anos"]], INVEST.unidade)}</select></label>
        </div>
        <div class="linha-campos"><button class="primario">Calcular</button><button type="button" data-limpar>Limpar</button>
          ${livre || INVEST.origem === "todos" ? "" : '<span class="muted">A taxa deste item fica guardada. O saldo se informa em Metas.</span>'}</div>
      </form>
      <div id="invSaida"></div>`;
    desenharResultado();
    if (itens.length) comparar();
  };

  const comparar = async () => {
    try {
      const r = await api(`/api/investimentos/comparar?${new URLSearchParams(COMPARAR)}`);
      const saida = $("#compSaida", el);
      if (saida) saida.innerHTML = tabelaPorItem(r);
    } catch (err) { const saida = $("#compSaida", el); if (saida) saida.innerHTML = ""; avisar(err.message, true); }
  };

  // ao escolher um item, vem o que foi guardado dele; em "todos", a soma dos valores iniciais
  const escolher = (origem) => {
    INVEST.origem = origem;
    const item = itens.find((i) => String(i.id) === origem);
    if (item) Object.assign(INVEST, { inicial: item.guardado ? numBR(item.guardado) : "", taxa: item.taxa || INVEST.taxa, tipo: item.taxa ? item.tipo : INVEST.tipo });
    if (origem === "todos") {
      const soma = itens.reduce((t, i) => t + i.guardado, 0);
      INVEST.inicial = soma ? numBR(soma) : "";
    }
    resultado = null;
    desenhar();
  };

  el.oninput = (e) => { if (e.target.closest("#invForm") && e.target.name !== "origem") INVEST[e.target.name] = e.target.value; };
  el.onchange = (e) => {
    if (e.target.closest("#compForm")) { Object.assign(COMPARAR, Object.fromEntries(new FormData(e.target.form))); comparar(); return; }
    if (!e.target.closest("#invForm")) return;
    if (e.target.name === "origem") redesenhar(() => escolher(e.target.value), () => '#invForm [name="origem"]');
    else if (e.target.name) INVEST[e.target.name] = e.target.value;
  };
  el.onsubmit = async (e) => {
    e.preventDefault();
    if (e.target.id === "compForm") { Object.assign(COMPARAR, Object.fromEntries(new FormData(e.target))); comparar(); return; }
    if (e.target.id === "metaForm") {
      try {
        await api("/api/investimentos/meta", { json: { ...Object.fromEntries(new FormData(e.target)), id: +e.target.dataset.id } });
        ({ itens } = await api("/api/investimentos"));
        const salvo = editando;
        editando = null;
        redesenhar(() => escolher(INVEST.origem), () => null);
        $(`[data-meta="${salvo}"]`, el)?.focus({ preventScroll: true });
      } catch (err) {
        erroNoCampo($("#metaForm", el), err.message, [[/^meta/i, "[name=meta]"], [/já guardado/i, "[name=saldo]"],
          [/prazo/i, "[name^=prazo]"], [/taxa anual ou mensal/i, "[name=tipo]"], [/taxa/i, "[name=taxa]"]]);
      }
      return;
    }
    try {
      resultado = await api("/api/investimentos/simular", { json: { ...INVEST } });
      const item = itens.find((i) => String(i.id) === INVEST.origem);
      if (item) Object.assign(item, { taxa: INVEST.taxa, tipo: INVEST.tipo });
      desenharResultado();
    } catch (err) {
      resultado = null; desenharResultado();
      erroNoCampo($("#invForm", el), err.message, [[/valor inicial/i, "[name=inicial]"], [/valor mensal/i, "[name=mensal]"],
        [/taxa anual ou mensal/i, "[name=tipo]"], [/período|grande demais/i, "[name=periodo]"], [/taxa/i, "[name=taxa]"]]);
    }
  };
  el.onclick = (e) => {
    const botao = e.target.closest("[data-meta]");
    if (botao) {
      const antes = editando;
      editando = +botao.dataset.meta || null;
      redesenhar(desenhar, () => null);
      // abre: vai para o campo da meta; fecha: volta ao botão que abriu
      $(editando ? "#metaForm [name=meta]" : `[data-meta="${antes}"]`, el)?.focus({ preventScroll: true });
      return;
    }
    const aba = e.target.closest("[data-ver]");
    if (aba) { INVEST.aba = aba.dataset.ver; desenharResultado(); $(`[data-ver="${INVEST.aba}"]`, el).focus({ preventScroll: true }); return; }
    if (e.target.closest("[data-limpar]")) {
      Object.assign(INVEST, { inicial: "", mensal: "", taxa: "", tipo: "anual", periodo: "12", unidade: "meses" });
      escolher("livre");
    }
  };
  escolher(INVEST.origem);
};
