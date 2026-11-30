"use strict";
// Tela Análises: as análises do dashboard original sobre os dados do app (cálculo no servidor, desenho aqui).
const AN = { dados: null, aba: "cartoes", mes: "", off: new Set(), busca: "" };
const MES3 = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
const rotM = (k) => `${MES3[+k.slice(5) - 1]}/${k.slice(2, 4)}`;
const rotML = (k) => `${NOMES_MES[+k.slice(5) - 1]}/${k.slice(0, 4)}`;
const somaA = (a, f) => a.reduce((s, x) => s + f(x), 0);
const curtoBR = (c) => { const v = c / 100, a = Math.abs(v); return (v < 0 ? "-" : "") + "R$ " + (a >= 1000 ? (a / 1000).toLocaleString("pt-BR", { maximumFractionDigits: 1 }) + " mil" : a.toFixed(0)); };
const pctBR = (p) => (p === null || p === undefined || !isFinite(p) ? "—" : `${p.toLocaleString("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 })}%`);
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
  const inicio = q.get("inicio") || `${h.getFullYear()}-${String(h.getMonth() + 1).padStart(2, "0")}`;
  const meses = +(q.get("meses") || 13);
  const base = q.get("base") || "previsto";
  AN.aba = q.get("aba") || AN.aba;
  AN.dados = await api(`/api/analises?inicio=${inicio}&meses=${meses}&base=${base}`);
  const anos = []; for (let a = h.getFullYear() - 2; a <= h.getFullYear() + 2; a++) anos.push(a);
  const ir = (mud) => {
    const p = new URLSearchParams({ inicio, meses, base, aba: AN.aba, ...mud });
    location.hash = `#analises?${p}`;
  };
  el.innerHTML = `
    <div class="cabecalho">
      <div><h1>Análises</h1><p class="sub">De ${rotML(AN.dados.periodo.inicio)} a ${rotML(AN.dados.periodo.fim)} · base <b>${base === "previsto" ? "Previsto (orçamento)" : "Realizado"}</b></p></div>
      <div class="acoes">
        <label class="campo">Início<input type="month" id="anIni" value="${inicio}"></label>
        <label class="campo">Meses<select id="anMeses">${[6, 12, 13, 18, 24].map((n) => `<option ${n === meses ? "selected" : ""}>${n}</option>`).join("")}</select></label>
        <div class="seg" role="group" aria-label="Base dos números">
          <button data-base="previsto" aria-pressed="${base === "previsto"}">Previsto</button>
          <button data-base="realizado" aria-pressed="${base === "realizado"}">Realizado</button>
        </div>
      </div>
    </div>
    <nav class="abas" role="tablist">
      <button role="tab" data-aba="geral" aria-selected="${AN.aba === "geral"}">Análise geral</button>
      <button role="tab" data-aba="cartoes" aria-selected="${AN.aba === "cartoes"}">Cartões</button>
    </nav>
    <div class="filtros-an">
      <label>Mês <select id="anMes"><option value="">todos os meses</option>${AN.dados.periodo.meses.map((m) => `<option value="${m}" ${m === AN.mes ? "selected" : ""}>${rotML(m)}</option>`).join("")}</select></label>
      <div class="chips" id="anChips"></div>
      <button id="anLimpar">Limpar filtros</button>
    </div>
    <div id="anCorpo"></div>`;
  $("#anIni", el).onchange = (e) => e.target.value && ir({ inicio: e.target.value });
  $("#anMeses", el).onchange = (e) => ir({ meses: e.target.value });
  el.querySelectorAll("[data-base]").forEach((b) => (b.onclick = () => ir({ base: b.dataset.base })));
  el.querySelectorAll("[data-aba]").forEach((b) => (b.onclick = () => { AN.aba = b.dataset.aba; ir({ aba: AN.aba }); }));
  $("#anMes", el).onchange = (e) => { AN.mes = e.target.value; desenharAN(el); };
  $("#anLimpar", el).onclick = () => { AN.mes = ""; AN.off.clear(); AN.busca = ""; $("#anMes", el).value = ""; desenharAN(el); };
  el.addEventListener("click", (e) => {
    const chip = e.target.closest("[data-chip]");
    if (chip) { const c = chip.dataset.chip; AN.off.has(c) ? AN.off.delete(c) : AN.off.add(c); desenharAN(el); return; }
    const r = e.target.closest("[data-mes]");
    if (r && r.closest("svg")) { AN.mes = AN.mes === r.dataset.mes ? "" : r.dataset.mes; $("#anMes", el).value = AN.mes; desenharAN(el); }
  });
  desenharAN(el);
};

const noMes = (m) => !AN.mes || m === AN.mes;

function desenharAN(el) {
  const D = AN.dados;
  $("#anChips", el).innerHTML = AN.aba === "cartoes" ? D.cartoes.map((c, i) =>
    `<button class="chip" data-chip="${esc(c)}" aria-pressed="${!AN.off.has(c)}"><i class="${corSerie(i)}"></i>${esc(c)}</button>`).join("") : "";
  const corpo = $("#anCorpo", el);
  if (AN.aba === "cartoes") corpo.innerHTML = abaCartoes(D);
  else corpo.innerHTML = typeof abaGeral === "function" ? abaGeral(D) : '<div class="painel vazio">A aba Análise geral chega na próxima etapa.</div>';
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
  const compras = D.compras.filter((c) => noMes(c.mes) && !AN.off.has(c.cartao));
  const tipos = { recorrente: 0, parcelada: 0, avulsa: 0 };
  compras.forEach((c) => (tipos[c.tipo] += c.valor));
  const totCompras = tipos.recorrente + tipos.parcelada + tipos.avulsa;
  const alertas = D.alertas.filter((a) => a.tipo === "cartao" && noMes(a.mes) && !AN.off.has(a.cartao));
  const maior = linhas.length ? linhas.reduce((a, b) => (totalMes(b) > totalMes(a) ? b : a)) : null;
  const kpis = `<div class="cartoes-resumo">
    <div class="kpi"><div class="rot">Faturas no filtro</div><div class="val">${fmt(total)}</div><div class="rot">${linhas.length} mês(es) · média ${fmt(linhas.length ? Math.round(total / linhas.length) : 0)}</div></div>
    <div class="kpi"><div class="rot">Maior mês</div><div class="val">${maior ? fmt(totalMes(maior)) : "—"}</div><div class="rot">${maior ? rotML(maior.mes) : ""}</div></div>
    <div class="kpi"><div class="rot">Já comprometido (recorrente + parcelado)</div><div class="val">${pctBR(totCompras ? (tipos.recorrente + tipos.parcelada) * 100 / totCompras : null)}</div><div class="rot">${fmt(tipos.recorrente + tipos.parcelada)} das compras</div></div>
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
    <section class="painel"><h2>Faturas por cartão</h2><p class="sub">Fatura real quando existe; senão, o orçado. Clique num mês para filtrar.</p>
      ${legenda(series.map((s) => [s.nome, s.cls]))}${graficoEmpilhado(meses, series, "Faturas por cartão e mês")}</section>
    <section class="painel"><h2>Composição das faturas</h2><p class="sub">Quanto das compras já está comprometido com recorrências/assinaturas e parcelados.</p>
      ${legenda(tiposSeries.map((s) => [s.nome, s.cls]))}${graficoEmpilhado(meses, tiposSeries, "Composição das faturas")}</section>
    <section class="painel"><h2>Cartão × mês</h2><div class="rolagem">${tabCM}</div>
      <p class="muted">"≠ compras": a soma das compras difere da fatura em mais de R$ 1,00. Limite: em Cartões (vem do Organizze ou digitado).</p></section>
    <section class="painel"><h2>Por cartão e categoria</h2><div class="rolagem">${tabCat}</div></section>
    <section class="painel"><h2>Compras</h2><input type="search" id="anBusca" placeholder="Buscar descrição ou categoria…" value="${esc(AN.busca)}" style="width:min(380px,100%)">
      <div class="rolagem" id="anCompras">${tabelaCompras(D)}</div></section>
    <section class="painel"><h2>Alertas de cartões</h2>${alertas.length ? `<ul class="lista">${alertas.map((a) => `<li>${esc(a.texto)}</li>`).join("")}</ul>` : '<p class="muted">Nenhum alerta no filtro.</p>'}</section>`;
}

function tabelaCompras(D) {
  const b = AN.busca.trim().toLowerCase();
  const l = D.compras.filter((c) => noMes(c.mes) && !AN.off.has(c.cartao) && (!b || `${c.descricao} ${c.categoria}`.toLowerCase().includes(b)))
    .sort((a, c) => a.mes.localeCompare(c.mes) || c.valor - a.valor);
  if (!l.length) return VAZIO_AN;
  const lim = 500;
  return `<table><thead><tr><th>Fatura</th><th>Data</th><th>Descrição</th><th>Cartão</th><th>Categoria</th><th>Parcela</th><th>Tipo</th><th class="num">Valor</th></tr></thead>
    <tbody>${l.slice(0, lim).map((c) => `<tr><td>${rotM(c.mes)}</td><td>${dataBR(c.data)}</td><td>${esc(c.descricao)}</td><td>${esc(c.cartao)}</td><td>${esc(c.categoria)}</td><td>${esc(c.parcela || "")}</td><td class="muted">${c.tipo}</td><td class="num ${c.valor < 0 ? "neg" : ""}">${fmt(c.valor)}</td></tr>`).join("")}</tbody>
    <tfoot><tr><td colspan="7">${l.length} compra(s)${l.length > lim ? ` (mostrando ${lim})` : ""}</td><td class="num"><b>${fmt(somaA(l, (c) => c.valor))}</b></td></tr></tfoot></table>`;
}
