"use strict";
// Tela Análises: as análises do dashboard original sobre os dados do app (cálculo no servidor, desenho aqui).
// Filtros próprios desta tela (como no dashboard original): Ano, Mês, Categoria. Não usa o filtro global.
const AN = { dados: null, aba: "cartoes", ano: null, mesN: "", cat: "", off: new Set(), busca: "",
  get mes() { return this.ano && this.mesN ? `${this.ano}-${this.mesN}` : ""; } };
const MES3 = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
const rotM = (k) => `${MES3[+k.slice(5) - 1]}/${k.slice(2, 4)}`;
const rotML = (k) => `${NOMES_MES[+k.slice(5) - 1]}/${k.slice(0, 4)}`;
const somaA = (a, f) => a.reduce((s, x) => s + f(x), 0);
const curtoBR = (c) => { const v = c / 100, a = Math.abs(v); return (v < 0 ? "−" : "") + "R$ " + (a >= 1000 ? (a / 1000).toLocaleString("pt-BR", { maximumFractionDigits: 1 }) + " mil" : a.toFixed(0)); };
const pctBR = (p) => (p === null || p === undefined || !isFinite(p) ? "—" : `${p.toLocaleString("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 })}%`);
// Ano que a tela abre filtrado: o atual, se tiver dados no período; senão o próximo com dados (ou o último).
function anoPadrao(D, hoje = new Date()) {
  const anos = [...new Set(D.periodo.meses.map((m) => m.slice(0, 4)))];
  const comDados = new Set([
    ...D.mensal.filter((r) => r.receita || r.despesa).map((r) => r.mes.slice(0, 4)),
    ...D.tabela_cartoes.filter((l) => Object.values(l.cartoes).some((c) => c.valor)).map((l) => l.mes.slice(0, 4)),
  ]);
  const atual = String(hoje.getFullYear());
  const com = anos.filter((a) => comDados.has(a));
  if (com.includes(atual)) return atual;
  return com.find((a) => a > atual) || com[com.length - 1] || (anos.includes(atual) ? atual : "");
}
const VAZIO_AN = '<p class="vazio">Nada neste filtro.</p>';

// ---------------------------------------------------------------- SVG
const SW = 960, SH = 280, PL = 66, PR = 14, PT = 14, PB = 36;
function escalaAN(lo, hi) {
  lo = Math.min(lo, 0); hi = Math.max(hi, 0); if (hi === lo) hi = lo + 1;
  const bruto = (hi - lo) / 5, mag = 10 ** Math.floor(Math.log10(bruto));
  const passo = [1, 2, 2.5, 5, 10].map((p) => p * mag).find((p) => p >= bruto);
  const a = Math.floor(lo / passo) * passo, b = Math.ceil(hi / passo) * passo, t = [];
  for (let v = a; v <= b + 1e-9; v += passo) t.push(v);
  return { lo: a, hi: b, ticks: t };
}
function molduraAN(meses, lo, hi) {
  const e = escalaAN(lo, hi), ph = SH - PT - PB, slot = (SW - PL - PR) / Math.max(meses.length, 1);
  const y = (v) => PT + ph * (e.hi - v) / (e.hi - e.lo), x = (i) => PL + slot * (i + 0.5);
  let s = "";
  e.ticks.forEach((t) => { s += `<line class="${Math.abs(t) < 1e-9 ? "base" : "gr"}" x1="${PL}" x2="${SW - PR}" y1="${y(t)}" y2="${y(t)}"/><text class="tk" x="${PL - 8}" y="${y(t) + 4}" text-anchor="end">${esc(curtoBR(t))}</text>`; });
  meses.forEach((m, i) => { s += `<text class="tk" x="${x(i)}" y="${SH - PB + 18}" text-anchor="middle">${rotM(m)}</text>`; });
  return { x, y, slot, s };
}
const svgAN = (s, lbl) => `<svg class="graf" viewBox="0 0 ${SW} ${SH}" role="img" aria-label="${esc(lbl)}">${s}</svg>`;
const hitAN = (f, i, tip, m) => `<rect class="hit" x="${f.x(i) - f.slot / 2}" y="${PT}" width="${f.slot}" height="${SH - PT - PB}" data-tip="${esc(tip)}" data-mes="${m}"><title>${esc(tip.replaceAll("|", "\n"))}</title></rect>`;

function graficoEmpilhado(meses, series, lbl) {
  const tot = meses.map((m) => somaA(series, (s) => Math.max(s.valores[m] || 0, 0)));
  if (!meses.length || Math.max(...tot) <= 0) return VAZIO_AN;
  const f = molduraAN(meses, 0, Math.max(...tot)), bw = Math.max(4, Math.min(34, f.slot * 0.6));
  let b = "", h = "";
  meses.forEach((m, i) => {
    let acc = 0; const partes = [];
    series.forEach((s) => {
      const v = s.valores[m] || 0; if (v <= 0) return;
      b += `<rect class="${s.cls}" x="${f.x(i) - bw / 2}" y="${f.y(acc + v)}" width="${bw}" height="${Math.max(f.y(acc) - f.y(acc + v) - 1, 0.5)}" rx="1"/>`;
      acc += v; partes.push(`${s.nome}: ${fmt(v)}`);
    });
    h += hitAN(f, i, `${rotML(m)}|${partes.join("|")}|Total: ${fmt(tot[i])}`, m);
  });
  return svgAN(f.s + b + h, lbl);
}
const corSerie = (i) => `s${(i % 6) + 1}`;
const legenda = (itens) => `<div class="legenda">${itens.map(([n, cls]) => `<span><i class="${cls}"></i>${esc(n)}</span>`).join("")}</div>`;

// ---------------------------------------------------------------- página
PAGINAS.analises = async (el) => {
  const q = new URLSearchParams(location.hash.split("?")[1] || "");
  const h = new Date();
  // Período fixo como o dashboard original: do mês atual até dez de (ano atual + 2).
  const inicio = `${h.getFullYear()}-${String(h.getMonth() + 1).padStart(2, "0")}`;
  const meses = (h.getFullYear() + 2) * 12 + 12 - (h.getFullYear() * 12 + h.getMonth() + 1) + 1;
  const base = q.get("base") || "previsto";
  AN.aba = q.get("aba") || AN.aba;
  AN.dados = await api(`/api/analises?inicio=${inicio}&meses=${meses}&base=${base}`);
  if (AN.ano === null) AN.ano = anoPadrao(AN.dados); // "Todos" escolhido na lista continua valendo enquanto o app está aberto
  const anos = []; for (let a = h.getFullYear() - 2; a <= h.getFullYear() + 2; a++) anos.push(a);
  const ir = (mud) => {
    const p = new URLSearchParams({ base, aba: AN.aba, ...mud });
    location.hash = `#analises?${p}`;
  };
  el.innerHTML = `
    <div class="cabecalho">
      <div><h1>Análises</h1><p class="sub">De ${rotML(AN.dados.periodo.inicio)} a ${rotML(AN.dados.periodo.fim)} · base <b>${base === "previsto" ? "Previsto (orçamento)" : "Realizado"}</b></p></div>
    </div>
    <nav class="abas" role="tablist">
      <button role="tab" data-aba="geral" aria-selected="${AN.aba === "geral"}">Análise geral</button>
      <button role="tab" data-aba="cartoes" aria-selected="${AN.aba === "cartoes"}">Cartões</button>
    </nav>
    <div class="filtros-an">
      <label>Ano <select id="anAno"></select></label>
      <label>Mês <select id="anMesN"></select></label>
      <label>Categoria <select id="anCat"></select></label>
      <div class="chips" id="anChips"></div>
      <button id="anLimpar">Limpar filtros</button>
      <div class="seg empurra" role="group" aria-label="Base dos números">
        <button data-base="previsto" aria-pressed="${base === "previsto"}" title="O seu orçamento">Previsto</button>
        <button data-base="realizado" aria-pressed="${base === "realizado"}" title="Organizze">Realizado</button>
      </div>
      <button id="anExportar">Exportar para Excel</button>
    </div>
    <section class="regua-box"><div class="regua-cab"><b id="reguaTit"></b> <span class="muted" id="reguaSub"></span></div><div class="regua" id="anRegua"></div></section>
    <div id="anCorpo"></div>`;
  // trocar a base redesenha a tela inteira: guarda onde a página estava para voltar ao mesmo ponto
  el.querySelectorAll("[data-base]").forEach((b) => (b.onclick = () => { AN.rolagem = document.querySelector("main").scrollTop; ir({ base: b.dataset.base }); }));
  el.querySelectorAll("[data-aba]").forEach((b) => (b.onclick = () => { AN.aba = b.dataset.aba; ir({ aba: AN.aba }); }));
  const fixarMes = (m) => { if (m) { AN.ano = m.slice(0, 4); AN.mesN = m.slice(5); } else { AN.mesN = ""; } };
  $("#anAno", el).onchange = (e) => { AN.ano = e.target.value; desenharAN(el); };
  $("#anMesN", el).onchange = (e) => { AN.mesN = e.target.value; desenharAN(el); };
  $("#anCat", el).onchange = (e) => { AN.cat = e.target.value; desenharAN(el); };
  $("#anExportar", el).onclick = async () => {
    try {
      const r = await api("/api/analises/exportar", { json: { inicio, meses, base } });
      avisar(`Excel salvo em ${r.arquivo}`);
      api("/api/abrir_pasta", { json: { qual: "exportacao" } }).catch(() => {});
    } catch (err) { avisar(err.message, true); }
  };
  $("#anLimpar", el).onclick = () => { AN.ano = anoPadrao(AN.dados); AN.mesN = ""; AN.cat = ""; AN.off.clear(); AN.busca = ""; desenharAN(el); };
  el.addEventListener("click", (e) => {
    const chip = e.target.closest("[data-chip]");
    if (chip) { const c = chip.dataset.chip; AN.off.has(c) ? AN.off.delete(c) : AN.off.add(c); desenharAN(el); return; }
    const rg = e.target.closest("[data-rmes]");
    if (rg) { fixarMes(AN.mes === rg.dataset.rmes ? "" : rg.dataset.rmes); desenharAN(el); return; }
    const r = e.target.closest("[data-mes]");
    if (r && r.closest("svg")) { fixarMes(AN.mes === r.dataset.mes ? "" : r.dataset.mes); desenharAN(el); }
  });
  desenharAN(el);
  if (AN.rolagem != null) { document.querySelector("main").scrollTop = AN.rolagem; AN.rolagem = null; }
};

const noMes = (m) => (!AN.ano || m.slice(0, 4) === AN.ano) && (!AN.mesN || m.slice(5) === AN.mesN);
const naCat = (c) => !AN.cat || c === AN.cat;

function desenharFiltros(el, D) {
  const anos = [...new Set(D.periodo.meses.map((m) => m.slice(0, 4)))];
  $("#anAno", el).innerHTML = `<option value="">Todos</option>${anos.map((a) => `<option ${a === AN.ano ? "selected" : ""}>${a}</option>`).join("")}`;
  $("#anMesN", el).innerHTML = `<option value="">Todos</option>${NOMES_MES.map((n, i) => { const v = String(i + 1).padStart(2, "0"); return `<option value="${v}" ${v === AN.mesN ? "selected" : ""}>${n}</option>`; }).join("")}`;
  const cats = [...new Set([...D.lancamentos.map((x) => x.categoria), ...D.compras.map((x) => x.categoria)])].sort((a, b) => a.localeCompare(b, "pt-BR"));
  if (AN.cat && !cats.includes(AN.cat)) AN.cat = "";
  $("#anCat", el).innerHTML = `<option value="">Todas</option>${cats.map((c) => `<option ${c === AN.cat ? "selected" : ""}>${esc(c)}</option>`).join("")}`;
}

function desenharAN(el) {
  const D = AN.dados;
  $("#anChips", el).innerHTML = AN.aba === "cartoes" ? D.cartoes.map((c, i) =>
    `<button class="chip" data-chip="${esc(c)}" aria-pressed="${!AN.off.has(c)}"><i class="${corSerie(i)}"></i>${esc(c)}</button>`).join("") : "";
  desenharFiltros(el, D);
  regua(el, D);
  const corpo = $("#anCorpo", el);
  if (AN.aba === "cartoes") corpo.innerHTML = abaCartoes(D);
  else corpo.innerHTML = abaGeral(D);
  if (AN.aba === "geral") {
    corpo.querySelectorAll("[data-item]").forEach((r) => {
      r.onclick = () => detalheItem(corpo, r.dataset.item);
      r.onkeydown = (e) => { if (e.key === "Enter") detalheItem(corpo, r.dataset.item); };
    });
    corpo.querySelectorAll("[data-cat]").forEach((r) => {
      r.onclick = () => detalheCategoria(corpo, r.dataset.cat);
      r.onkeydown = (e) => { if (e.key === "Enter") detalheCategoria(corpo, r.dataset.cat); };
    });
    corpo.querySelectorAll("details").forEach((det) => {
      if (det.querySelector("#anLig")) det.addEventListener("toggle", () => det.open && carregarLigacoes(corpo));
    });
  }
  const busca = $("#anBusca", corpo);
  if (busca) busca.oninput = (e) => { AN.busca = e.target.value; $("#anCompras", corpo).innerHTML = tabelaCompras(D); };
}

// ---------------------------------------------------------------- aba Cartões
function abaCartoes(D) {
  const on = D.cartoes.filter((c) => !AN.off.has(c));
  const linhas = D.tabela_cartoes.filter((l) => noMes(l.mes));
  const meses = linhas.map((l) => l.mes);
  const totalMes = (l) => somaA(on, (c) => l.cartoes[c]?.valor || 0);
  const total = somaA(linhas, totalMes);
  const compras = D.compras.filter((c) => noMes(c.mes) && !AN.off.has(c.cartao) && naCat(c.categoria));
  const tipos = { recorrente: 0, parcelada: 0, avulsa: 0 };
  compras.forEach((c) => (tipos[c.tipo] += c.valor));
  const totCompras = tipos.recorrente + tipos.parcelada + tipos.avulsa;
  const alertas = D.alertas.filter((a) => a.tipo === "cartao" && noMes(a.mes) && !AN.off.has(a.cartao));
  const maior = linhas.length ? linhas.reduce((a, b) => (totalMes(b) > totalMes(a) ? b : a)) : null;
  const kpis = `<div class="cartoes-resumo">
    <div class="kpi"><div class="rot">Faturas no filtro</div><div class="val">${fmtKpi(total)}</div><div class="det">${plural(linhas.length, "mês", "meses")} · média ${fmt(linhas.length ? Math.round(total / linhas.length) : 0)}</div></div>
    <div class="kpi"><div class="rot">Maior mês</div><div class="val">${maior ? fmtKpi(totalMes(maior)) : "—"}</div><div class="det">${maior ? rotML(maior.mes) : ""}</div></div>
    <div class="kpi"><div class="rot">Já comprometido (recorrente + parcelado)</div><div class="val">${pctBR(totCompras ? (tipos.recorrente + tipos.parcelada) * 100 / totCompras : null)}</div><div class="det">${fmt(tipos.recorrente + tipos.parcelada)} das compras</div></div>
    <div class="kpi"><div class="rot">Alertas de cartão</div><div class="val ${alertas.length ? "neg" : ""}">${alertas.length}</div></div>
  </div>`;

  const series = on.map((c) => ({ nome: c, cls: corSerie(D.cartoes.indexOf(c)), valores: Object.fromEntries(linhas.map((l) => [l.mes, l.cartoes[c]?.valor || 0])) }));
  const tiposSeries = [["Recorrente/assinatura", "t1", "recorrente"], ["Parcelada", "t2", "parcelada"], ["Avulsa", "t3", "avulsa"]].map(([nome, cls, k]) => ({
    nome, cls, valores: Object.fromEntries(meses.map((m) => [m, somaA(compras.filter((c) => c.mes === m && c.tipo === k), (c) => c.valor)])) }));

  // Cartão × mês
  const cel = (x) => {
    if (!x) return "<td></td>";
    const marcas = [x.divergente ? '<span class="etiqueta erro" title="Soma das compras diferente da fatura">≠ compras</span>' : "",
      x.acima_limite ? '<span class="etiqueta erro">acima do limite</span>' : x.uso_pct >= 90 ? '<span class="etiqueta sug">≥ 90%</span>' : "",
      x.previa ? '<span class="etiqueta">prévia</span>' : "", x.fatura === null ? '<span class="etiqueta" title="Sem fatura: valor orçado">orçado</span>' : ""].join(" ");
    return `<td class="num"><div>${fmt(x.valor)}</div><div class="mini-info">${x.uso_pct !== null ? `${pctBR(x.uso_pct)} do limite · ` : ""}orç. ${fmt(x.orcado)} ${marcas}</div></td>`;
  };
  const tabCM = linhas.length ? `<table><thead><tr><th>Mês</th>${on.map((c) => `<th class="num">${esc(c)}</th>`).join("")}<th class="num">Total</th></tr></thead>
    <tbody>${linhas.map((l) => `<tr><td>${rotML(l.mes)}</td>${on.map((c) => cel(l.cartoes[c])).join("")}<td class="num"><b>${fmt(totalMes(l))}</b></td></tr>`).join("")}</tbody></table>` : VAZIO_AN;

  // Por cartão e categoria
  const cats = {};
  compras.forEach((c) => { const k = c.categoria; (cats[k] ||= { total: 0 })[c.cartao] = ((cats[k] || {})[c.cartao] || 0) + c.valor; cats[k].total += c.valor; });
  const catLinhas = Object.entries(cats).sort((a, b) => b[1].total - a[1].total);
  const tabCat = catLinhas.length ? `<table><thead><tr><th>Categoria</th>${on.map((c) => `<th class="num">${esc(c)}</th>`).join("")}<th class="num">Total</th><th class="num">%</th></tr></thead>
    <tbody>${catLinhas.map(([cat, v]) => `<tr><td>${esc(cat)}</td>${on.map((c) => `<td class="num">${v[c] ? fmt(v[c]) : ""}</td>`).join("")}<td class="num"><b>${fmt(v.total)}</b></td><td class="num">${pctBR(totCompras ? v.total * 100 / totCompras : null)}</td></tr>`).join("")}</tbody></table>` : VAZIO_AN;

  return `${kpis}
    <section class="painel"><h2>Faturas por cartão</h2><p class="sub">${D.base === "realizado" ? "Faturas reais (Organizze ou importadas). Mês sem fatura fica zerado." : "Orçado de cada cartão: soma dos itens do orçamento pagos nele."} Clique num mês para filtrar.</p>
      ${legenda(series.map((s) => [s.nome, s.cls]))}${graficoEmpilhado(meses, series, "Faturas por cartão e mês")}</section>
    <section class="painel"><h2>Composição das faturas</h2><p class="sub">Quanto das compras já está comprometido com recorrências/assinaturas e parcelados.</p>
      ${legenda(tiposSeries.map((s) => [s.nome, s.cls]))}${graficoEmpilhado(meses, tiposSeries, "Composição das faturas")}</section>
    <section class="painel"><h2>Cartão × mês</h2><div class="rolagem">${tabCM}</div>
      <p class="muted">"≠ compras": a soma das compras difere da fatura em mais de R$ 1,00. Limite: em Cartões (vem do Organizze ou digitado).</p></section>
    <section class="painel"><h2>Por cartão e categoria</h2><div class="rolagem">${tabCat}</div></section>
    <section class="painel"><h2>Compras</h2><input type="search" id="anBusca" placeholder="Buscar descrição ou categoria…" value="${esc(AN.busca)}" class="busca">
      <div class="rolagem" id="anCompras">${tabelaCompras(D)}</div></section>
    <section class="painel"><h2>Alertas de cartões</h2>${alertas.length ? `<ul class="lista">${alertas.map((a) => `<li>${esc(a.texto)}</li>`).join("")}</ul>` : '<p class="muted">Nenhum alerta no filtro.</p>'}</section>`;
}

function tabelaCompras(D) {
  const b = AN.busca.trim().toLowerCase();
  const l = D.compras.filter((c) => noMes(c.mes) && !AN.off.has(c.cartao) && naCat(c.categoria) && (!b || `${c.descricao} ${c.categoria}`.toLowerCase().includes(b)))
    .sort((a, c) => a.mes.localeCompare(c.mes) || c.valor - a.valor);
  if (!l.length) return VAZIO_AN;
  const lim = 500;
  return `<table><thead><tr><th>Fatura</th><th>Data</th><th>Descrição</th><th>Cartão</th><th>Categoria</th><th>Parcela</th><th>Tipo</th><th class="num">Valor</th></tr></thead>
    <tbody>${l.slice(0, lim).map((c) => `<tr><td>${rotM(c.mes)}</td><td>${dataBR(c.data)}</td><td>${esc(c.descricao)}</td><td>${esc(c.cartao)}</td><td>${esc(c.categoria)}</td><td>${esc(c.parcela || "")}</td><td class="muted">${c.tipo}</td><td class="num ${c.valor < 0 ? "neg" : ""}">${fmt(c.valor)}</td></tr>`).join("")}</tbody>
    <tfoot><tr><td colspan="7">${plural(l.length, "compra", "compras")}${l.length > lim ? ` (mostrando ${lim})` : ""}</td><td class="num"><b>${fmt(somaA(l, (c) => c.valor))}</b></td></tr></tfoot></table>`;
}

// ---------------------------------------------------------------- aba Análise geral
// Igual ao dashboard original: barra de Receita, barra de Despesa e linha do Resultado do mês.
const fmtSinal = (c) => (c > 0 ? "+" : "") + fmt(c);
function graficoReceitaDespesa(rows) {
  if (!rows.length) return VAZIO_AN;
  const vals = rows.flatMap((r) => [r.receita, r.despesa, r.resultado, 0]);
  const f = molduraAN(rows.map((r) => r.mes), Math.min(...vals), Math.max(...vals));
  const bw = Math.max(3, Math.min(18, f.slot * 0.32));
  let b = "", h = "";
  const pts = [];
  rows.forEach((r, i) => {
    b += `<rect class="rec" x="${f.x(i) - bw - 1}" y="${f.y(r.receita)}" width="${bw}" height="${Math.max(f.y(0) - f.y(r.receita), 0.5)}" rx="1"/>`;
    b += `<rect class="desp" x="${f.x(i) + 1}" y="${f.y(r.despesa)}" width="${bw}" height="${Math.max(f.y(0) - f.y(r.despesa), 0.5)}" rx="1"/>`;
    pts.push([f.x(i), f.y(r.resultado), r.resultado < 0]);
    h += hitAN(f, i, `${rotML(r.mes)}|Receita: ${fmt(r.receita)}|Despesa: ${fmt(r.despesa)}|Resultado: ${fmtSinal(r.resultado)}${r.resultado < 0 ? " (negativo)" : ""}`, r.mes);
  });
  const ln = `<path class="linha" d="M${pts.map((p) => `${p[0]},${p[1]}`).join(" L")}"/>` + pts.map((p) => `<circle class="ponto${p[2] ? " neg" : ""}" cx="${p[0]}" cy="${p[1]}" r="4"/>`).join("");
  return svgAN(f.s + b + ln + h, "Receita e despesa por mês");
}

function abaGeral(D) {
  const rows = D.mensal.filter((r) => noMes(r.mes));
  const n = rows.length;
  const T = (k) => somaA(rows, (r) => r[k]);
  const rec = T("receita"), desp = T("despesa"), cons = T("consumo") + T("faturas"), inv = T("investimentos"), res = rec - desp;
  const nNeg = rows.filter((r) => r.resultado < 0).length;
  const real = D.base === "realizado";
  const kpis = `<div class="cartoes-resumo">
    <div class="kpi"><div class="rot">Receita</div><div class="val">${fmtKpi(rec)}</div><div class="det">média ${fmt(n ? Math.round(rec / n) : 0)}/mês</div></div>
    <div class="kpi"><div class="rot">Despesa</div><div class="val">${fmtKpi(desp)}</div><div class="det">consumo e faturas ${fmt(cons)}; investimentos ${fmt(inv)}</div></div>
    <div class="kpi principal"><div class="rot">Resultado</div><div class="val ${res < 0 ? "neg" : ""}">${fmtSinal(res).replace(/R\$\s?/, "<small>R$</small>")}</div><div class="det">média ${fmtSinal(n ? Math.round(res / n) : 0)}/mês; ${nNeg ? `${plural(nNeg, "mês negativo", "meses negativos")}` : "nenhum mês negativo"}</div></div>
    <div class="kpi"><div class="rot">Taxa de poupança</div><div class="val">${pctBR(rec ? (rec - cons) * 100 / rec : null)}</div><div class="det">(receita − consumo − faturas) ÷ receita</div></div>
  </div>
  <p class="muted">${real ? "Realizado = Organizze: lançamentos da conta corrente (inclusive os futuros já lançados) e faturas dos cartões."
    : "Previsto = o seu orçamento, cada item onde é pago: no cartão entra em Faturas; fora do cartão, em Consumo ou Investimentos."}</p>`;

  const tabMensal = rows.length ? `<table><thead><tr><th>Mês</th><th class="num">Receita</th><th class="num">Consumo (conta)</th><th class="num">Faturas</th><th class="num">Investimentos</th><th class="num">Despesa total</th><th class="num">Resultado</th><th class="num">Acumulado*</th><th class="num">Poupança</th></tr></thead>
    <tbody>${rows.map((r) => `<tr><td>${rotML(r.mes)}</td><td class="num">${fmt(r.receita)}</td><td class="num">${fmt(r.consumo)}</td><td class="num">${fmt(r.faturas)}</td><td class="num">${fmt(r.investimentos)}</td>
      <td class="num">${fmt(r.despesa)}</td><td class="num ${r.resultado < 0 ? "neg" : ""}">${fmtSinal(r.resultado)}</td><td class="num ${r.acumulado < 0 ? "neg" : ""}">${fmtSinal(r.acumulado)}</td><td class="num">${pctBR(r.poupanca_pct)}</td></tr>`).join("")}</tbody>
    <tfoot><tr><td><b>Total (${n} meses)</b></td><td class="num"><b>${fmt(rec)}</b></td><td class="num"><b>${fmt(T("consumo"))}</b></td><td class="num"><b>${fmt(T("faturas"))}</b></td><td class="num"><b>${fmt(inv)}</b></td>
      <td class="num"><b>${fmt(desp)}</b></td><td class="num"><b>${fmtSinal(res)}</b></td><td class="num"><b>${n ? fmtSinal(rows[n - 1].acumulado) : ""}</b></td><td class="num"><b>${pctBR(rec ? (rec - cons) * 100 / rec : null)}</b></td></tr></tfoot></table>` : VAZIO_AN;

  const alertas = D.alertas.filter((a) => a.mes === null || noMes(a.mes));
  const blocoCat = real && !D.tem_organizze
    ? `<div class="painel alerta">Para ver o Realizado, configure o Organizze em <a href="#config">Configurações</a> e clique em <b>Atualizar do Organizze</b>.</div>`
    : `<div class="grade-inicio">
      <section class="painel"><h2>Maiores categorias de consumo</h2><p class="sub">${real ? "Conta corrente e compras de cartão no filtro, sem investimentos (Organizze)." : "Itens do orçamento no filtro, sem investimentos, com a cor de onde cada um é pago."} Passe o mouse para ver; clique para listar.</p>${rankingCategorias(D)}</section>
      <section class="painel"><h2>Orçamento × planejado</h2><p class="sub">Orçamento da categoria no Organizze × planejado (conta + compras de cartão da categoria no Organizze), somando os meses do filtro.</p><div class="rolagem">${D.tem_organizze ? tabelaOrcOrg(D) : '<p class="muted">Atualize do Organizze para ver.</p>'}</div></section>
    </div>
    <section class="painel" id="anCatDet" hidden></section>`;
  return `${kpis}
    <section class="painel"><h2>Receita × despesa por mês</h2><p class="sub">Despesa = consumo da conta + investimentos + faturas dos cartões. A linha é o resultado do mês. Clique num mês para filtrá-lo.</p>
      ${legenda([["Receita", "rec"], ["Despesa", "desp"], ["Resultado (ponto vermelho = negativo)", "leg-linha"]])}${graficoReceitaDespesa(rows)}</section>
    ${blocoCat}
    <section class="painel"><h2>Tabela mensal</h2><div class="rolagem">${tabMensal}</div><p class="muted">* Acumulado desde o primeiro mês do período (${rotML(D.periodo.inicio)}).</p></section>
    <section class="painel"><h2>Alertas do período</h2>${alertas.length ? `<ul class="lista">${alertas.map((a) => `<li>${esc(a.texto)}</li>`).join("")}</ul>` : '<p class="muted">Nenhum alerta.</p>'}</section>`;
}

// Alerta só onde há gasto de verdade: acima do orçado (contas pagas ou lançamento manual) ou 80% no manual.
function alertaItem(x, u, real) {
  if (!real || u === null) return null;
  const temReal = x.fontes.has("contas") || x.fontes.has("manual");
  if (temReal && u > 100) return "100";
  if (x.fontes.has("manual") && u >= 80) return "80";
  return null;
}

function detalheItem(el, id) {
  const D = AN.dados;
  const l = D.itens.filter((x) => String(x.item_id) === String(id) && noMes(x.mes));
  const box = $("#anItemDet", el);
  if (!l.length) { box.hidden = true; return; }
  const fonte = { contas: "Controle Semanal", manual: "manual", estimado: "orçado (cartão)", orcado: "orçado" };
  box.hidden = false;
  box.innerHTML = `<div class="cabecalho"><h2>${esc(l[0].nome)} mês a mês</h2><button id="anFecharDet">Fechar</button></div>
    <table><thead><tr><th>Mês</th><th class="num">Orçado</th><th class="num">${D.base === "realizado" ? "Realizado" : "Previsto"}</th><th>Fonte</th><th class="num">Manual</th><th class="num">Cartão</th></tr></thead>
    <tbody>${l.map((x) => `<tr><td>${rotML(x.mes)}</td><td class="num">${fmt(x.orcado)}</td><td class="num">${fmt(x.valor)}</td><td class="muted">${fonte[x.fonte]}</td><td class="num">${x.manual !== null ? fmt(x.manual) : ""}</td><td class="num">${x.cartao !== null ? fmt(x.cartao) : ""}</td></tr>`).join("")}</tbody></table>`;
  $("#anFecharDet", box).onclick = () => (box.hidden = true);
  box.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

async function carregarLigacoes(el) {
  const box = $("#anLig", el);
  if (!box) return;
  const lig = await api("/api/ligacoes");
  if (!lig.categorias.length) { box.innerHTML = '<p class="muted">Ainda não há compras de cartão.</p>'; return; }
  const ops = (atual) => `<option value="">—</option>${lig.itens.map((i) => `<option value="${i.id}" ${i.id === atual ? "selected" : ""}>${esc(i.nome)}</option>`).join("")}`;
  box.innerHTML = `<table><thead><tr><th>Categoria</th><th class="num">Total</th><th>Item de Estilo de Vida</th><th>Ignorar</th></tr></thead><tbody>
    ${lig.categorias.map((c) => `<tr data-cat="${esc(c.categoria)}"><td>${esc(c.categoria)}</td><td class="num">${fmt(c.total)}</td><td><select name="item">${ops(c.item_id)}</select></td><td><input type="checkbox" name="ignorar" ${c.ignorar ? "checked" : ""}></td></tr>`).join("")}
    </tbody></table><div class="acoes"><button class="primario" id="anLigSalvar">Salvar ligações</button></div>`;
  $("#anLigSalvar", box).onclick = async () => {
    const ligacoes = [...box.querySelectorAll("tr[data-cat]")].map((tr) => ({ categoria: tr.dataset.cat, item_id: tr.querySelector("[name=item]").value || null, ignorar: tr.querySelector("[name=ignorar]").checked }));
    try { await api("/api/ligacoes/salvar", { json: { ligacoes } }); avisar("Ligações salvas."); abrir(); } catch (e) { avisar(e.message, true); }
  };
}


// ---------------------------------------------------------------- régua de meses
function regua(el, D) {
  const geral = AN.aba === "geral";
  const on = D.cartoes.filter((c) => !AN.off.has(c));
  const pontos = D.periodo.meses.filter((m) => !AN.ano || m.slice(0, 4) === AN.ano).map((m) => {
    if (geral) {
      const r = D.mensal.find((x) => x.mes === m);
      const v = r ? r.resultado : 0;
      return { m, v, alerta: v < 0, txt: v < 0 ? "sobra negativa" : "" };
    }
    const l = D.tabela_cartoes.find((x) => x.mes === m);
    const v = l ? somaA(on, (c) => l.cartoes[c]?.valor || 0) : 0;
    const altos = l ? on.filter((c) => (l.cartoes[c]?.uso_pct || 0) >= 90) : [];
    return { m, v, alerta: altos.length > 0, marca: altos.length ? "≥ 90%" : "", txt: altos.length ? `≥ 90% do limite: ${altos.join(", ")}` : "" };
  });
  // sem nenhum valor no período a faixa só repete "R$ 0": fica escondida
  $("#anRegua", el).closest(".regua-box").hidden = pontos.every((p) => !p.v);
  $("#reguaTit", el).textContent = geral ? "Sobra mês a mês" : "Faturas mês a mês";
  $("#reguaSub", el).textContent = geral ? "vermelho = mês negativo. Clique num mês para filtrar; de novo para ver todos."
    : "vermelho = cartão a partir de 90% do limite. Clique num mês para filtrar.";
  const lo = Math.min(0, ...pontos.map((p) => p.v)), hi = Math.max(0, ...pontos.map((p) => p.v)), amp = (hi - lo) || 1;
  const zero = 100 * hi / amp;
  $("#anRegua", el).innerHTML = pontos.map((p) => {
    const topo = p.v >= 0 ? 100 * (hi - p.v) / amp : zero, alt = Math.max(100 * Math.abs(p.v) / amp, p.v ? 2 : 0);
    return `<button class="rg${p.alerta ? " alerta" : ""}${(AN.ano || AN.mesN) && !noMes(p.m) ? " fora" : ""}" data-rmes="${p.m}" aria-pressed="${AN.mes === p.m}"
      title="${esc(rotML(p.m))}: ${esc(fmt(p.v))}${p.txt ? ` (${esc(p.txt)})` : ""}">
      <span class="rg-mes">${rotM(p.m)}</span>
      <span class="rg-area"><span class="rg-zero" style="top:${zero}%"></span><span class="rg-bar${p.v < 0 ? " neg" : ""}" style="top:${topo}%;height:${alt}%"></span></span>
      <span class="rg-val">${esc(curtoBR(p.v))}</span>${p.marca ? `<span class="rg-marca">${p.marca}</span>` : ""}</button>`;
  }).join("");
}


// ---------------------------------------------------------------- Organizze: categorias e orçamento × planejado
const ORIGEM_CONTA = "Conta corrente";
// D.cartoes só traz os ativos: cartão desativado (ou item sem cartão) é uma origem à parte, com cor neutra.
const corOrigem = (D, o) => (o === ORIGEM_CONTA ? "s-conta" : D.cartoes.includes(o) ? corSerie(D.cartoes.indexOf(o)) : "s-outro");
const origensDe = (D, presentes) => {
  const conhecidas = [ORIGEM_CONTA, ...D.cartoes];
  return [...conhecidas, ...[...new Set(presentes)].filter((o) => !conhecidas.includes(o)).sort((a, b) => a.localeCompare(b, "pt-BR"))];
};

function agruparCategorias(D) {
  const r = {};
  D.lancamentos.filter((x) => noMes(x.mes) && naCat(x.categoria)).forEach((x) => {
    const k = r[x.categoria] ||= { nome: x.categoria, valor: 0, origem: {}, itens: [] };
    k.valor += x.valor; k.origem[x.origem] = (k.origem[x.origem] || 0) + x.valor; k.itens.push(x);
  });
  return Object.values(r).filter((c) => c.valor > 0).sort((a, b) => b.valor - a.valor);
}

// Dica rica igual à do dashboard original: total, % do consumo, origens e principais lançamentos.
const TIPS_CAT = {};
function tipCategoria(D, c, totalConsumo) {
  const MAX = 25;
  const desc = {};
  c.itens.forEach((x) => { const k = x.descricao + "\u0000" + x.origem; const d = desc[k] ||= { descricao: x.descricao, origem: x.origem, v: 0, n: 0 }; d.v += x.valor; d.n++; });
  const ds = Object.values(desc).sort((a, b) => b.v - a.v);
  const origens = origensDe(D, Object.keys(c.origem)).filter((o) => c.origem[o]);
  const resto = ds.length > MAX ? `<tr><td class="muted" colspan="2">+${ds.length - MAX} descrições (${fmt(somaA(ds.slice(MAX), (d) => d.v))}); clique para ver todas</td></tr>` : "";
  return `<b>${esc(c.nome)}: ${fmt(c.valor)}</b>
    <div class="tip-mut">${pctBR(totalConsumo ? c.valor * 100 / totalConsumo : null)} do consumo, ${c.itens.length} lançamentos</div>
    <div class="tip-origens">${origens.map((o) => `<span><i class="sw ${corOrigem(D, o)}"></i>${esc(o)} ${fmt(c.origem[o])}</span>`).join("")}</div>
    <table class="tip-tab">${ds.slice(0, MAX).map((d) => `<tr><td><i class="sw ${corOrigem(D, d.origem)}"></i>${esc(d.descricao)}${d.n > 1 ? ` <span class="tip-mut">×${d.n}</span>` : ""}</td><td>${fmt(d.v)}</td></tr>`).join("")}${resto}</table>`;
}

function mostrarTip(alvo, html) {
  let t = document.getElementById("anTip");
  if (!t) { t = document.createElement("div"); t.id = "anTip"; t.setAttribute("role", "tooltip"); document.body.appendChild(t); }
  if (!html) { t.style.display = "none"; return; }
  t.innerHTML = html;
  t.style.display = "block";
  const r = alvo.getBoundingClientRect(), w = t.offsetWidth, h = t.offsetHeight;
  let x = r.left + r.width * 0.45, y = r.bottom + 6;
  if (x + w > innerWidth - 8) x = innerWidth - w - 8;
  if (y + h > innerHeight - 8) y = Math.max(8, r.top - h - 6);
  t.style.left = `${x}px`; t.style.top = `${y}px`;
}
document.addEventListener("mouseover", (e) => {
  const r = e.target.closest("[data-tipcat]");
  mostrarTip(r, r ? TIPS_CAT[r.dataset.tipcat] : null);
});
document.addEventListener("focusin", (e) => {
  const r = e.target.closest("[data-tipcat]");
  if (r) mostrarTip(r, TIPS_CAT[r.dataset.tipcat]);
});
document.addEventListener("focusout", () => mostrarTip(null, null));
window.addEventListener("hashchange", () => mostrarTip(null, null));

function rankingCategorias(D) {
  const cats = agruparCategorias(D);
  if (!cats.length) return VAZIO_AN;
  const max = cats[0].valor, total = somaA(cats, (c) => c.valor);
  const origens = origensDe(D, cats.flatMap((c) => Object.keys(c.origem)));
  return `${legenda(origens.filter((o) => cats.some((c) => c.origem[o])).map((o) => [o, corOrigem(D, o)]))}
    <div class="rank">${cats.slice(0, 12).map((c) => {
      const dica = `${c.nome}: ${fmt(c.valor)} (${pctBR(c.valor * 100 / total)} do consumo, ${c.itens.length} lançamentos)\n` +
        origens.filter((o) => c.origem[o]).map((o) => `${o}: ${fmt(c.origem[o])}`).join("\n");
      TIPS_CAT[c.nome] = tipCategoria(D, c, total);
      return `<div class="rank-row" tabindex="0" role="button" data-cat="${esc(c.nome)}" data-tipcat="${esc(c.nome)}" aria-label="${esc(dica)}">
        <span class="rank-lbl">${esc(c.nome)}</span>
        <span class="rank-bar rank-multi">${origens.filter((o) => c.origem[o] > 0).map((o) => `<i class="${corOrigem(D, o)}" style="width:${100 * c.origem[o] / max}%"></i>`).join("")}</span>
        <span class="rank-val">${fmt(c.valor)}</span></div>`;
    }).join("")}</div>`;
}

function tabelaOrcOrg(D) {
  const o = {};
  D.orcamento_org.filter((x) => noMes(x.mes) && naCat(x.categoria)).forEach((x) => {
    const k = o[x.categoria] ||= { c: x.categoria, o: 0, p: 0 };
    k.o += x.orcado; k.p += x.planejado;
  });
  const l = Object.values(o).map((k) => ({ ...k, u: k.o ? k.p * 100 / k.o : null })).sort((a, b) => (b.u || 0) - (a.u || 0));
  if (!l.length) return '<p class="muted">Nenhum orçamento por categoria no Organizze para este período.</p>';
  const icone = (u) => (u > 100 ? '<span class="neg">✗</span>' : u > 80 ? '<span class="alerta-txt">!</span>' : '<span class="ok-txt">✓</span>');
  const to = somaA(l, (k) => k.o), tp = somaA(l, (k) => k.p);
  return `<table><thead><tr><th>Categoria</th><th class="num">Orçado</th><th class="num">Planejado</th><th>Uso</th><th class="num">%</th></tr></thead>
    <tbody>${l.map((k) => `<tr data-cat="${esc(k.c)}" class="clicavel"><td>${esc(k.c)}</td><td class="num">${fmt(k.o)}</td><td class="num">${fmt(k.p)}</td>
      <td class="col-barra">${barra(k.u, k.u > 100 ? "100" : k.u > 80 ? "80" : null)}</td><td class="num ${k.u > 100 ? "neg" : ""}">${icone(k.u)} ${pctBR(k.u)}</td></tr>`).join("")}</tbody>
    <tfoot><tr><td><b>Total</b></td><td class="num"><b>${fmt(to)}</b></td><td class="num"><b>${fmt(tp)}</b></td><td></td><td class="num"><b>${pctBR(to ? tp * 100 / to : null)}</b></td></tr></tfoot></table>`;
}

function detalheCategoria(el, cat) {
  const D = AN.dados;
  const l = D.lancamentos.filter((x) => x.categoria === cat && noMes(x.mes)).sort((a, b) => a.mes.localeCompare(b.mes) || b.valor - a.valor);
  const box = $("#anCatDet", el);
  box.hidden = false;
  box.innerHTML = `<div class="cabecalho"><h2>Lançamentos de ${esc(cat)}</h2><button id="anFecharCat">Fechar lista</button></div>
    <p class="sub">${l.length} lançamentos no filtro (conta corrente + compras de cartão).</p>
    <div class="rolagem"><table><thead><tr><th>Mês</th><th>Data</th><th>Descrição</th><th>Origem</th><th>Parcela</th><th class="num">Valor</th></tr></thead>
    <tbody>${l.map((x) => `<tr><td>${rotM(x.mes)}</td><td>${dataBR(x.data)}</td><td>${esc(x.descricao)}</td><td><i class="sw ${corOrigem(D, x.origem)}"></i> ${esc(x.origem)}</td><td>${esc(x.parcela || "")}</td><td class="num">${fmt(x.valor)}</td></tr>`).join("")}</tbody>
    <tfoot><tr><td colspan="5"><b>Total (${l.length})</b></td><td class="num"><b>${fmt(somaA(l, (x) => x.valor))}</b></td></tr></tfoot></table></div>`;
  $("#anFecharCat", box).onclick = () => (box.hidden = true);
  box.scrollIntoView({ behavior: "smooth", block: "nearest" });
}
