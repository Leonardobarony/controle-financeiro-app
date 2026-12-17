"use strict";
// Tela 1: Orçamento anual (grade igual à planilha, edição na célula, cadastro de itens).
const MESES = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"];
const FORMAS_REC = { pix: "Pix", transferencia: "Transferência", deposito: "Depósito", dinheiro: "Dinheiro", outro: "Outro" };
const numBR = (c) => (c === null || c === undefined ? "" : (c / 100).toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
// célula só de leitura: zero vira "—" e negativo leva "−" (campos de digitação continuam com numBR)
const celBR = (c) => (c === null || c === undefined ? "" : !c ? "—" : (c < 0 ? "−" : "") + numBR(Math.abs(c)));
const clsNum = (c) => (c === 0 ? "zero" : c < 0 ? "neg" : "");
const pctTxt = (p) => (p === null || p === undefined ? "—" : `${p.toLocaleString("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 }).replace("-", "−")}%`);

let ORC = null; // último estado carregado
// Filtro e grupos recolhidos valem só enquanto se está na tela (nada é guardado): trocar de ano ou
// recarregar mantém; sair para outra tela volta para Todos e grupos abertos.
const VISTA = { filtro: "todos", recolhidos: new Set() };
window.addEventListener("hashchange", () => {
  if (location.hash.startsWith("#orcamento")) return;
  VISTA.filtro = "todos";
  VISTA.recolhidos.clear();
});

PAGINAS.orcamento = async (el) => {
  let ano = new URLSearchParams(location.hash.split("?")[1] || "").get("ano");
  if (ano) { const f = FILTRO.get(); FILTRO.set(ano, f && f.ano === +ano ? f.mes : null); }
  else ano = mesPadrao().ano;
  ORC = await api(`/api/orcamento?ano=${ano}`);
  desenharOrcamento(el);
};

function linhaTotais(rotulo, valores, total, classe = "", fmtFn = celBR) {
  const cls = (v) => (typeof v === "number" && fmtFn === celBR ? clsNum(v) : "");
  return `<tr class="${classe}"><th class="rot">${rotulo}</th>${valores.map((v) =>
    `<td class="num ${cls(v)}">${fmtFn(v)}</td>`).join("")}
    <td class="num tot ${cls(total)}">${total === null ? "" : fmtFn(total)}</td></tr>`;
}

function blocoTotais() {
  const t = ORC.totais;
  const pctAno = (g) => (t.ano.receita ? Math.round(t.ano[g] * 1000 / t.ano.receita) / 10 : null);
  return `
    ${linhaTotais("Receita", t.receita, t.ano.receita)}
    ${linhaTotais("Gastos Total", t.gastos, t.ano.gastos)}
    ${linhaTotais("Sobra Mensal", t.sobra, t.ano.sobra, "sobra")}
    ${linhaTotais("Essencial / receita", t.percentual.essencial, pctAno("essencial"), "pct", pctTxt)}
    ${linhaTotais("Estilo de Vida / receita", t.percentual.estilo_vida, pctAno("estilo_vida"), "pct", pctTxt)}
    ${linhaTotais("Investimentos / receita", t.percentual.investimentos, pctAno("investimentos"), "pct", pctTxt)}`;
}

function formaTexto(it) {
  if (it.grupo === "receitas") return it.forma_recebimento ? FORMAS_REC[it.forma_recebimento] : "";
  if (it.forma_pagamento === "cartao") return it.cartao_nome || "Cartão";
  return FORMAS[it.forma_pagamento] || "";
}

// Mês de um item ligado a um cartão: só mostra a fatura, nunca é editável.
function celulaFatura(it, valor, i) {
  const quando = `${String(i + 1).padStart(2, "0")}/${ORC.ano}`;
  const f = it.faturas[i];
  if (!f) return `<td class="num do-org sem-fatura" title="Sem fatura para ${quando} ainda.">—</td>`;
  const titulo = `Fatura de ${quando} – ${it.fatura_cartao_nome || ""} – atualizada em ${quandoBR(f.atualizado_em.replace(" ", "T"))}`;
  return `<td class="num do-org" title="${esc(titulo)}">${celBR(valor)}</td>`;
}

const mesAnoCurto = (chave) => `${MESES[+chave.slice(5) - 1].toLowerCase()}/${chave.slice(0, 4)}`;

// Item desativado: valores só para consulta. Os meses anteriores à desativação ainda somam.
function celulaInativa(it, valor, i) {
  const titulo = it.soma[i] ? `Desativado a partir de ${mesAnoCurto(it.desativado_de)}: este mês ainda soma.`
    : "Item desativado: não entra nos totais.";
  return `<td class="num ${it.soma[i] ? "" : "nao-soma"}" title="${titulo}">${valor ? celBR(valor) : ""}</td>`;
}

function linhaItem(it) {
  const cls = it.ativo ? "" : "desativado";
  const celulas = it.valores.map((v, i) => {
    if (!it.no_periodo[i]) return `<td class="cel fora" title="Fora do período do item">${!it.faturas && v ? celBR(v) : ""}</td>`;
    if (!it.ativo) return celulaInativa(it, v, i);
    if (it.faturas) return celulaFatura(it, v, i);
    return `<td class="cel"><input data-item="${it.id}" data-mes="${i + 1}" value="${v ? numBR(v) : ""}" placeholder="—" inputmode="decimal" aria-label="${esc(it.nome)}, ${MESES[i]}"></td>`;
  }).join("");
  const forma = formaTexto(it);
  return `<tr class="item ${cls}" data-id="${it.id}">
    <th class="rot"><div class="nome-item">
      <a href="#" data-editar="${it.id}" title="${esc(it.nome)}">${esc(it.nome)}</a>
      ${forma ? `<span class="etiqueta" title="${esc(forma)}">${esc(forma)}</span>` : it.grupo !== "receitas" ? '<span class="etiqueta sug">sem forma</span>' : ""}
      ${it.ativo ? "" : '<span class="etiqueta">desativado</span>'}
      ${!it.aparece_semanal && it.forma_pagamento !== "cartao" ? '<span class="etiqueta" title="Não aparece no Controle Semanal">fora do semanal</span>' : ""}
      ${it.valor_de_fatura_cartao_id ? `<span class="etiqueta org" title="Valor vem da fatura deste cartão">fatura ${esc(it.fatura_cartao_nome || "")}</span>` : ""}
    </div></th>${celulas}<td class="num tot ${clsNum(it.total)}" data-total="${it.id}">${celBR(it.total)}</td></tr>`;
}

function desenharOrcamento(el) {
  const { ano, anos, grupos } = ORC;
  const cab = `<tr><th class="rot">Item</th>${MESES.map((m) => `<th class="num">${m}</th>`).join("")}<th class="num">Total</th></tr>`;
  const celGrupo = (g) => ORC.totais.grupos[g].map((v) => `<td class="num ${clsNum(v)}" data-gtot="${g}">${celBR(v)}</td>`).join("")
    + `<td class="num tot ${clsNum(ORC.totais.ano[g])}" data-gtot-ano="${g}">${celBR(ORC.totais.ano[g])}</td>`;
  const vazio = (g) => `<tr class="item sem-itens"><th class="rot vazio-linha">Nenhum item em ${esc(g.nome)}.
    <button type="button" class="texto mini" data-novo="${g.codigo}">Novo item</button></th><td colspan="13"></td></tr>`;
  const corpo = grupos.map((g) => `
    <tbody data-grupo="${g.codigo}">
      <tr class="grupo"><th class="rot"><div class="nome-item">
        <button type="button" class="titulo-grupo" data-recolher="${g.codigo}" aria-expanded="true"><span class="seta" aria-hidden="true">▾</span>${esc(g.nome)}<span class="qtd">${g.itens.length}</span></button>
        <button type="button" class="mini" data-novo="${g.codigo}">+ item</button></div></th>
        ${celGrupo(g.codigo)}</tr>
      ${g.itens.map(linhaItem).join("") || vazio(g)}
    </tbody>`).join("");
  el.innerHTML = `
    <div class="cabecalho">
      <div class="titulo-ajuda"><h1>Orçamento anual</h1>
        <button type="button" class="ajuda-q" popovertarget="ajudaOrc" aria-label="Como usar esta tela">?</button>
        <div id="ajudaOrc" class="balao" popover>Clique no nome do item para editar. Valores: digite e tecle Enter. Células em azul vêm das faturas.</div></div>
      <div class="acoes">
        ${navMes(ano, 1, { id: "orcAno", soAno: true })}
        <a class="botao" href="#exportar"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v12M7 10l5 5 5-5M4 21h16"/></svg>Exportar</a>
        <button type="button" id="btNovoAno" title="Copia os valores de ${ano}">Criar ${ano + 1}</button>
        <button type="button" class="primario" id="btNovo" title="Ctrl+N"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg>Novo item</button>
      </div>
    </div>
    <div id="kpis">${kpis(ORC.totais)}</div>
    <div class="filtros">
      <div class="filtro-grupos chips unico" role="group" aria-label="Mostrar grupo">
        ${[{ codigo: "todos", nome: "Todos" }, ...grupos].map((g) => `<button type="button" class="chip" data-filtro="${g.codigo}">${g.codigo === "todos" ? "" : `<i class="g" data-grupo="${g.codigo}"></i>`}${esc(g.nome)}</button>`).join("")}
      </div>
      <div class="legenda"><span><i class="sw-mes"></i>Mês atual</span><span><i class="sw-org"></i>Vem da fatura</span></div>
    </div>
    <div class="grade-wrap"><table class="grade" id="grade">
      <thead>${cab}</thead>
      <tbody id="totais">${blocoTotais()}</tbody>
      ${corpo}
    </table></div>
    <dialog id="dlg" class="gaveta" aria-label="Editar item"></dialog>`;
  aplicarVista(el);
  marcarMesAtual(el);
  ligarGrade(el);
}

// O filtro e o recolhimento só escondem linhas: totais e cartões continuam com o ano inteiro.
function aplicarVista(el) {
  el.querySelectorAll("[data-filtro]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.filtro === VISTA.filtro));
  $("#grade", el).classList.toggle("filtrada", VISTA.filtro !== "todos"); // com filtro, dos totais fica só a sobra
  el.querySelectorAll("#grade tbody[data-grupo]").forEach((tb) => {
    const g = tb.dataset.grupo;
    const aberto = !VISTA.recolhidos.has(g);
    tb.hidden = VISTA.filtro !== "todos" && VISTA.filtro !== g;
    tb.classList.toggle("recolhido", !aberto);
    const b = $("[data-recolher]", tb);
    b.setAttribute("aria-expanded", aberto);
    $(".seta", b).textContent = aberto ? "▾" : "▸";
  });
}

function kpis(t) {
  const s = t.ano;
  const parte = (v) => (s.receita ? Math.round(v * 1000 / s.receita) / 10 : null);
  const daReceita = (v) => (s.receita ? `${pctTxt(parte(v))} da receita` : "Sem receita no ano");
  const vermelhos = t.sobra.filter((v) => v < 0).length;
  return fecho([
    { rot: "Receita do ano", val: fmtKpi(s.receita), det: `média de ${fmt(Math.round(s.receita / 12))} por mês` },
    { rot: "Gastos do ano", val: fmtKpi(s.gastos), det: `${daReceita(s.gastos)}, com investimentos` },
    { rot: "Sobra do ano", val: fmtKpi(s.sobra), neg: s.sobra < 0,
      det: `${daReceita(s.sobra)}; ${vermelhos ? `${vermelhos} ${vermelhos === 1 ? "mês" : "meses"} no vermelho` : "nenhum mês no vermelho"}` },
  ], ["−", "="], [{ rot: "Investimentos", grupo: "investimentos", val: fmtKpi(s.investimentos), det: daReceita(s.investimentos) }]);
}

// Atualiza só os totais, sem redesenhar as células (não perde o foco de digitação).
function atualizarTotais(el, dados) {
  ORC = dados;
  $("#totais", el).innerHTML = blocoTotais();
  marcarMesAtual(el);
  $("#kpis", el).innerHTML = kpis(dados.totais);
  const por = (td, v) => {
    td.textContent = celBR(v);
    td.classList.toggle("zero", v === 0);
    td.classList.toggle("neg", v < 0);
  };
  for (const g of dados.grupos) {
    el.querySelectorAll(`[data-gtot="${g.codigo}"]`).forEach((td, i) => por(td, dados.totais.grupos[g.codigo][i]));
    por($(`[data-gtot-ano="${g.codigo}"]`, el), dados.totais.ano[g.codigo]);
    for (const it of g.itens) {
      const td = $(`[data-total="${it.id}"]`, el);
      if (td) por(td, it.total);
      it.valores.forEach((v, i) => {
        const inp = $(`input[data-item="${it.id}"][data-mes="${i + 1}"]`, el);
        if (inp && inp !== document.activeElement) inp.value = v ? numBR(v) : "";
      });
    }
  }
}

// Coluna do mês de hoje realçada (só no ano corrente), como um marcador na planilha.
function marcarMesAtual(el) {
  const grade = $("#grade", el);
  const cab = grade && grade.tHead;
  if (cab) grade.style.setProperty("--cab-grade", `${cab.getBoundingClientRect().height}px`); // a sobra fica logo abaixo do cabeçalho
  el.querySelectorAll("#grade .mes-atual").forEach((c) => c.classList.remove("mes-atual")); // janela aberta na virada do mês
  const hoje = new Date();
  if (ORC.ano !== hoje.getFullYear()) return;
  const col = hoje.getMonth() + 2; // 1ª coluna é o nome do item
  el.querySelectorAll(`#grade tr:not(.sem-itens) > :nth-child(${col})`).forEach((c) => c.classList.add("mes-atual"));
}

function itemPorId(id) {
  for (const g of ORC.grupos) for (const it of g.itens) if (it.id === +id) return it;
  return null;
}

function ligarGrade(el) {
  if (!el._navLigado) {
    el._navLigado = true;
    el.addEventListener("mudames", (e) => e.detail.id === "orcAno" && (location.hash = `#orcamento?ano=${e.detail.ano}`));
  }
  $("#btNovo", el).onclick = () => abrirEditor(el, null, VISTA.filtro === "todos" ? "essencial" : VISTA.filtro);
  $("#btNovoAno", el).onclick = async () => {
    if (!(await confirmar({ titulo: `Criar o orçamento de ${ORC.ano + 1}?`, acao: `Criar ${ORC.ano + 1}`,
      texto: `Os valores de ${ORC.ano} são copiados para ${ORC.ano + 1}.` }))) return;
    try {
      const r = await api("/api/orcamento/novo_ano", { json: { ano: ORC.ano } });
      avisar(`${plural(r.copiados, "item copiado", "itens copiados")} para ${ORC.ano + 1}.`);
      location.hash = `#orcamento?ano=${ORC.ano + 1}`;
    } catch (e) { avisar(e.message, true); }
  };

  $(".filtro-grupos", el).onclick = (e) => {
    const b = e.target.closest("[data-filtro]");
    if (!b) return;
    VISTA.filtro = b.dataset.filtro;
    aplicarVista(el);
    $(".grade-wrap", el).scrollTop = 0;
  };

  const grade = $("#grade", el);
  grade.addEventListener("focusin", (e) => { if (e.target.matches("input[data-item]")) { e.target.dataset.antes = e.target.value; e.target.select(); } });
  grade.addEventListener("change", async (e) => {
    const inp = e.target;
    if (!inp.matches("input[data-item]")) return;
    try {
      const dados = await api("/api/orcamento/valor", { json: { item_id: +inp.dataset.item, mes: +inp.dataset.mes, ano: ORC.ano, valor: inp.value } });
      const it = dados.grupos.flatMap((g) => g.itens).find((x) => x.id === +inp.dataset.item);
      const v = it ? it.valores[+inp.dataset.mes - 1] : 0;
      inp.value = v ? numBR(v) : "";
      inp.dataset.antes = inp.value;
      atualizarTotais(el, dados);
    } catch (err) {
      avisar(err.message, true);
      inp.value = inp.dataset.antes || "";
    }
  });
  grade.addEventListener("keydown", (e) => {
    const inp = e.target;
    if (!inp.matches("input[data-item]")) return;
    if (e.key === "Escape") { inp.value = inp.dataset.antes || ""; inp.blur(); }
    if (e.key === "Enter" || e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      // só os campos visíveis (grupo filtrado ou recolhido fica de fora)
      const todos = [...grade.querySelectorAll(`input[data-mes="${inp.dataset.mes}"]`)].filter((x) => x.offsetParent);
      const prox = todos[todos.indexOf(inp) + (e.key === "ArrowUp" ? -1 : 1)];
      if (prox) prox.focus(); else inp.blur();
    }
  });
  grade.addEventListener("click", (e) => {
    const t = e.target.closest("[data-recolher]");
    if (t) {
      const g = t.dataset.recolher;
      if (!VISTA.recolhidos.delete(g)) VISTA.recolhidos.add(g);
      return aplicarVista(el);
    }
    const b = e.target.closest("[data-editar],[data-novo]");
    if (!b) return;
    e.preventDefault();
    if (b.dataset.editar) return abrirEditor(el, itemPorId(b.dataset.editar));
    abrirEditor(el, null, b.dataset.novo);
  });
}

// ------------------------------------------------------------ editor de item (gaveta lateral)
function linhaParcela(p = {}) {
  let tipo = "restante", valor = "";
  if (p.valor_cents !== null && p.valor_cents !== undefined) { tipo = "valor"; valor = numBR(p.valor_cents); }
  else if (p.percentual_bp !== null && p.percentual_bp !== undefined) { tipo = "percentual"; valor = (p.percentual_bp / 100).toLocaleString("pt-BR"); }
  return `<div class="parcela">
    <label class="campo">Dia<input type="number" min="1" max="31" name="p_dia" value="${p.dia ?? ""}"></label>
    <label class="campo">Quanto<select name="p_tipo">
      <option value="valor" ${tipo === "valor" ? "selected" : ""}>valor fixo (R$)</option>
      <option value="percentual" ${tipo === "percentual" ? "selected" : ""}>percentual (%)</option>
      <option value="restante" ${tipo === "restante" ? "selected" : ""}>o restante do mês</option>
    </select></label>
    <label class="campo">Valor<input name="p_valor" value="${esc(valor)}" class="larg-p" ${tipo === "restante" ? "disabled" : ""}></label>
    <button type="button" class="texto mini" data-remover>remover</button></div>`;
}

const listaExcecoes = (it) => (it.excecoes || []).map((x) => `<li>${MESES[x.mes - 1]}/${x.ano}: tudo no dia ${x.dia}
  <button type="button" class="texto mini" data-rem-exc="${x.ano}-${x.mes}">remover</button></li>`).join("") || '<li class="muted">nenhuma</li>';

function abrirEditor(el, it, grupoNovo) {
  const dlg = $("#dlg", el);
  const novo = !it;
  const g = it ? it.grupo : grupoNovo;
  const receita = (grupo) => grupo === "receitas";
  const nomeGrupo = (codigo) => ORC.grupos.find((x) => x.codigo === codigo).nome;
  const cartoes = ORC.cartoes;
  // o cartão já ligado continua na lista mesmo desativado: senão, salvar desfaria o vínculo sem querer
  const cartoesFatura = it && it.valor_de_fatura_cartao_id && !cartoes.some((c) => c.id === it.valor_de_fatura_cartao_id)
    ? [...cartoes, { id: it.valor_de_fatura_cartao_id, nome: it.fatura_cartao_nome }] : cartoes;
  const formaAtual = it ? (it.forma_pagamento === "cartao" ? `cartao:${it.cartao_id}` : it.forma_pagamento || "") : "";
  const parcelas = it && it.parcelas.length ? it.parcelas : [];
  const hoje = new Date();
  // "desativar a partir de": no desativado, o que está gravado. No ativo, a sugestão é o mês seguinte ao de
  // hoje; vendo um ano futuro, janeiro dele; nunca antes do início
  const seguinte = new Date(hoje.getFullYear(), hoje.getMonth() + 1, 1);
  const proximoMes = `${seguinte.getFullYear()}-${String(seguinte.getMonth() + 1).padStart(2, "0")}`;
  const sugestao = [proximoMes, `${ORC.ano}-01`, it?.inicio || ""].sort()[2];
  const desativarDe = it && !it.ativo ? it.desativado_de || "" : sugestao;
  const mesesNoPeriodo = novo ? 0 : it.no_periodo.filter(Boolean).length;
  const valorTexto = (i) => (it && it.valores[i] ? numBR(it.valores[i]) : "");

  dlg.innerHTML = `<form novalidate>
    <div class="g-cab">
      <div class="g-grupo">${esc(nomeGrupo(g))}</div>
      <h2>${novo ? "Novo item" : esc(it.nome)}</h2>
      ${novo ? "" : `<div class="muted">Total em ${ORC.ano}: <b>${fmt(it.total)}</b>; ${mesesNoPeriodo} ${mesesNoPeriodo === 1 ? "mês" : "meses"} no período</div>`}
      <div class="g-abas" role="tablist">
        <button type="button" role="tab" data-aba="geral" aria-selected="true">Geral e valores</button>
        <button type="button" role="tab" data-aba="divisao" aria-selected="false">Divisão no mês</button>
      </div>
    </div>

    <div class="g-corpo">
    <section data-painel="geral">
      <label class="campo">Nome<input name="nome" value="${esc(it ? it.nome : "")}" required></label>
      <div class="dupla">
        <label class="campo">Grupo<select name="grupo">${ORC.grupos.map((x) => `<option value="${x.codigo}" ${x.codigo === g ? "selected" : ""}>${esc(x.nome)}</option>`).join("")}</select></label>
        <label class="campo"><span data-rotulo-venc>${receita(g) ? "Dia do recebimento" : "Dia do vencimento"}</span><input type="number" min="1" max="31" name="dia_vencimento" value="${it && !parcelas.length ? it.dia_vencimento ?? "" : ""}"></label>
      </div>
      <label class="campo">Categoria<select name="categoria_id"><option value="">Sem categoria</option>${(ORC.categorias || []).map((x) => `<option value="${x.id}" ${it && it.categoria_id === x.id ? "selected" : ""}>${esc(x.nome)}</option>`).join("")}</select></label>
      <div class="dupla">
        <label class="campo" data-so-gasto ${receita(g) ? "hidden" : ""}>Forma de pagamento<select name="forma">
          <option value="">— escolher —</option>
          ${Object.entries(FORMAS).map(([v, t]) => `<option value="${v}" ${formaAtual === v ? "selected" : ""}>${t}</option>`).join("")}
          ${cartoes.map((c) => `<option value="cartao:${c.id}" ${formaAtual === `cartao:${c.id}` ? "selected" : ""}>Cartão: ${esc(c.nome)}</option>`).join("")}
        </select></label>
        <label class="campo" data-so-receita ${receita(g) ? "" : "hidden"}>Forma de recebimento<select name="forma_recebimento">
          <option value="">— escolher —</option>
          ${Object.entries(FORMAS_REC).map(([v, t]) => `<option value="${v}" ${it && it.forma_recebimento === v ? "selected" : ""}>${t}</option>`).join("")}
        </select></label>
        <label class="campo" data-so-gasto ${receita(g) ? "hidden" : ""}>Valor vem da fatura do cartão<select name="valor_fatura">
          <option value="">— não (digitado) —</option>
          ${cartoesFatura.map((c) => `<option value="${c.id}" ${it && it.valor_de_fatura_cartao_id === c.id ? "selected" : ""}>${esc(c.nome)}</option>`).join("")}
        </select></label>
      </div>
      <label class="aparece"><input type="checkbox" name="aparece_semanal" ${!it || it.aparece_semanal ? "checked" : ""}>
        Aparece no Controle Semanal</label>
      <p class="muted" data-aviso-cartao hidden>Pago no cartão: entra só na fatura do cartão, nunca como conta separada.</p>

      <fieldset><legend>Período</legend>
        <div class="linha-campos">
          <label class="campo">Início${navMes(novo ? ORC.ano : it.inicio ? +it.inicio.slice(0, 4) : null, novo ? 1 : it.inicio ? +it.inicio.slice(5) : null, { id: "inicio", opcional: true, nome: "inicio" })}</label>
          <label class="campo">Fim${navMes(it?.fim ? +it.fim.slice(0, 4) : null, it?.fim ? +it.fim.slice(5) : null, { id: "fim", opcional: true, nome: "fim" })}</label>
          <label class="campo">ou nº de meses<input type="number" min="1" name="meses" placeholder="—"></label>
        </div>
        <p class="muted">Vazio = sem limite. Fora do período o valor não conta nos totais nem gera conta no mês.</p>
      </fieldset>

      <p class="muted" data-valores-fatura hidden></p>
      <fieldset data-valores><legend>Valores de ${ORC.ano} (R$)</legend>
        <div class="meses">${MESES.map((m, i) => `<label class="campo">${m}<input name="v_${i + 1}" data-mes="${i + 1}" value="${valorTexto(i)}" placeholder="—" inputmode="decimal"></label>`).join("")}</div>
        <div class="linha-campos"><button type="button" id="btRepetir"></button></div>
        ${novo ? "" : `
        <div class="linha-campos">
          <label class="campo">A partir de<select name="acao_mes">${MESES.map((m, i) => `<option value="${i + 1}">${m}</option>`).join("")}</select></label>
          <label class="campo">Reajustar<select name="reaj_tipo"><option value="percentual">em %</option><option value="valor">para um valor novo (R$)</option></select></label>
          <label class="campo">Quanto<input name="reaj_valor" placeholder="ex.: 5 ou 1.234,56" class="larg-m"></label>
          <button type="button" id="btReajustar">Reajustar</button>
        </div>`}
      </fieldset>

      ${novo ? "" : `
      <fieldset><legend>Situação</legend>
        <label><input type="checkbox" name="ativo" ${it.ativo ? "checked" : ""}> ativo</label>
        <p class="muted" data-dica-ativo>Desmarque para o item parar de somar sem apagar o histórico.${!it.ativo && it.fim
          ? ` O <b>Fim</b> em Período (${mesAnoCurto(it.fim)}) continua valendo: limpe-o para o item somar depois disso.` : ""}</p>
        <div data-desativacao>
          <label class="campo">Ao desativar, a partir de${navMes(desativarDe ? +desativarDe.slice(0, 4) : null, desativarDe ? +desativarDe.slice(5) : null, { id: "desativar", nome: "desativar_a_partir", opcional: true, livre: true })}</label>
          <p class="muted">Deste mês em diante o item aparece em cinza e não soma. Os meses anteriores continuam somando. Vazio: não soma em nenhum mês.</p>
        </div>
      </fieldset>`}
    </section>

    <section data-painel="divisao" hidden>
      <p class="muted">Divida o valor em várias datas no mês (ex.: 50% no dia 5 e o restante no dia 20). Com parcelas, o dia único é ignorado.</p>
      <div id="parcelas">${parcelas.map(linhaParcela).join("")}</div>
      <button type="button" class="mini" id="btParcela">+ data no mês</button>
      ${novo ? "" : `
      <div class="excecoes">
        <p><b>Exceção num mês específico</b> <span class="muted">(naquele mês o valor cai inteiro num dia só; salva na hora)</span></p>
        <ul class="lista" id="listaExc">${listaExcecoes(it)}</ul>
        <div class="linha-campos">
          <label class="campo">Mês${navMes(ORC.ano, 1, { id: "excecao", nome: "exc_mes" })}</label>
          <label class="campo">Dia<input type="number" min="1" max="31" name="exc_dia"></label>
          <button type="button" id="btExc">Adicionar exceção</button>
        </div>
      </div>`}
    </section>
    </div>

    ${novo ? "" : `
    <div class="confirmar-exclusao" data-confirmar hidden>
      <p><b>Excluir ${esc(it.nome)} de todos os anos?</b> Os valores do orçamento e as contas ainda não pagas deste item serão apagados. Isso não pode ser desfeito.</p>
      <p class="muted">As contas já pagas continuam no Controle Semanal.${it.grupo === "estilo_vida"
        ? " Os gastos por semana lançados nele em Estilo de Vida também serão apagados." : ""}</p>
      <div class="acoes fim">
        <button type="button" id="btNaoExcluir">Cancelar</button>
        <button type="button" class="perigo cheio" id="btSimExcluir">Excluir</button>
      </div>
    </div>`}
    <div class="g-rod">
      <p class="g-erro" role="alert" id="erroItem" hidden></p>
      <div class="g-pergunta" data-descartar hidden>
        <p><b>Descartar alterações?</b> O que você mudou neste item não foi salvo.</p>
        <div class="acoes fim">
          <button type="button" id="btContinuar">Continuar editando</button>
          <button type="button" class="perigo" id="btDescartar">Descartar</button>
        </div>
      </div>
      <div data-rodape>
        <div class="acoes fim">
          ${novo ? "" : '<button type="button" class="perigo a-esquerda" id="btExcluir">Excluir item</button>'}
          <button type="button" id="btCancelar">Cancelar</button>
          <button type="button" class="primario" id="btSalvarItem">Salvar</button>
        </div>
        <div class="dica"><kbd>Esc</kbd> fecha, <kbd>Ctrl</kbd>+<kbd>S</kbd> salva</div>
      </div>
    </div>
  </form>`;

  const f = $("form", dlg);
  f.onsubmit = (e) => e.preventDefault();
  const q = (sel) => dlg.querySelector(sel);
  const campoMes = [...dlg.querySelectorAll(".meses input")];
  const originais = campoMes.map((x) => x.value);
  let mesFoco = 0; // nenhum mês escolhido ainda

  // os valores só podem ser digitados em item ativo e sem ligação (salva ou marcada agora) com fatura
  const digitavel = () => !(!receita(f.grupo.value) && f.valor_fatura.value) && !it?.valor_de_fatura_cartao_id && (novo || !!it.ativo);

  function corpo() {
    const forma = f.forma.value;
    const c = {
      id: it ? it.id : null, nome: f.nome.value, grupo: f.grupo.value,
      dia_vencimento: f.dia_vencimento.value,
      parcelas: [...dlg.querySelectorAll(".parcela")].map((p) => ({
        dia: p.querySelector("[name=p_dia]").value, tipo: p.querySelector("[name=p_tipo]").value, valor: p.querySelector("[name=p_valor]").value })),
      inicio: f.inicio.value, fim: f.fim.value, meses: f.meses.value,
      forma_pagamento: forma.startsWith("cartao:") ? "cartao" : forma, cartao_id: forma.startsWith("cartao:") ? +forma.slice(7) : null,
      forma_recebimento: f.forma_recebimento.value,
      aparece_semanal: f.aparece_semanal.checked,
      categoria_id: f.categoria_id.value || null,
      valor_de_fatura_cartao_id: f.valor_fatura.value || null,
      ano_tela: ORC.ano,
      ativo: novo ? true : f.ativo.checked, ...(novo ? {} : { desativar_a_partir: f.desativar_a_partir.value }),
    };
    // vai só o mês que mudou (null = não mexer); apagar um valor grava zero
    const valores = campoMes.map((x, i) => (x.disabled || x.value === originais[i] ? null : x.value.trim() || "0"));
    if (digitavel() && valores.some((v) => v !== null)) Object.assign(c, { ano: ORC.ano, valores });
    return c;
  }

  // ---------------- abas
  const mostrarAba = (aba) => {
    dlg.querySelectorAll("[data-aba]").forEach((b) => b.setAttribute("aria-selected", b.dataset.aba === aba));
    dlg.querySelectorAll("[data-painel]").forEach((s) => (s.hidden = s.dataset.painel !== aba));
  };
  dlg.querySelectorAll("[data-aba]").forEach((b) => (b.onclick = () => mostrarAba(b.dataset.aba)));
  dlg.querySelectorAll("[data-painel]").forEach((p) => { p.id = `aba-${p.dataset.painel}`; p.setAttribute("role", "tabpanel"); });
  dlg.querySelectorAll('[role="tab"]').forEach((b) => b.setAttribute("aria-controls", `aba-${b.dataset.aba}`));

  // o erro fica no rodapé e o campo a que ele se refere é marcado e recebe o foco
  const limparErro = () => {
    $("#erroItem", dlg).hidden = true;
    dlg.querySelectorAll("[aria-invalid]").forEach((c) => { c.removeAttribute("aria-invalid"); c.removeAttribute("aria-describedby"); });
  };
  const mostrarErro = (msg) => {
    limparErro();
    const p = $("#erroItem", dlg);
    p.textContent = msg;
    p.hidden = false;
    const alvo = [[/nome/i, "[name=nome]"], [/parcela|restante|100%/i, "#parcelas input"], [/cartão da fatura|fatura/i, "[name=valor_fatura]"],
      [/cartão|forma de pagamento/i, "[name=forma]"], [/recebimento/i, "[name=forma_recebimento]"], [/categoria/i, "[name=categoria_id]"],
      [/dia do vencimento|dia do recebimento/i, "[name=dia_vencimento]"]].find(([re]) => re.test(msg));
    const campo = alvo && $(alvo[1], dlg);
    if (!campo) return;
    mostrarAba(campo.closest("[data-painel]").dataset.painel);
    campo.setAttribute("aria-invalid", "true");
    campo.setAttribute("aria-describedby", "erroItem");
    campo.focus();
  };
  f.addEventListener("input", limparErro);

  // ---------------- campos que dependem uns dos outros
  const ajustarGrupo = () => {
    const r = receita(f.grupo.value);
    dlg.querySelectorAll("[data-so-gasto]").forEach((x) => (x.hidden = r));
    q("[data-so-receita]").hidden = !r;
    q("[data-rotulo-venc]").textContent = r ? "Dia do recebimento" : "Dia do vencimento";
    q(".g-grupo").textContent = nomeGrupo(f.grupo.value);
  };
  const ajustarAparece = () => {
    const cartao = !receita(f.grupo.value) && f.forma.value.startsWith("cartao:");
    f.aparece_semanal.disabled = cartao;
    if (cartao) f.aparece_semanal.checked = false;
    q("[data-aviso-cartao]").hidden = !cartao;
  };
  const ajustarValores = () => {
    const pode = digitavel();
    q("[data-valores]").hidden = !pode;
    const aviso = q("[data-valores-fatura]");
    aviso.hidden = pode;
    aviso.textContent = !receita(f.grupo.value) && f.valor_fatura.value ? "Os valores vêm das faturas do cartão."
      : it?.valor_de_fatura_cartao_id ? "Salve o item para voltar a usar os valores digitados."
      : "Item desativado: reative e salve para mudar os valores.";
  };
  const rotuloRepetir = () => {
    // sem um mês preenchido e dentro do período, repetir apagaria os meses seguintes
    const origem = campoMes[mesFoco - 1];
    $("#btRepetir", dlg).textContent = origem ? `Repetir ${MESES[mesFoco - 1]} nos meses seguintes` : "Repetir nos meses seguintes";
    $("#btRepetir", dlg).disabled = !origem || origem.disabled || !origem.value.trim() || mesFoco === 12;
    $("#btRepetir", dlg).title = origem ? "" : "Clique num mês preenchido para escolher o valor";
  };
  // mês fora do período fica travado (o fim também pode vir do número de meses)
  const ajustarPeriodo = () => {
    const inicio = f.inicio.value;
    let fim = f.fim.value;
    if (inicio && +f.meses.value >= 1) {
      const n = +inicio.slice(0, 4) * 12 + +inicio.slice(5) - 1 + +f.meses.value - 1;
      fim = `${Math.floor(n / 12)}-${String(n % 12 + 1).padStart(2, "0")}`;
    }
    campoMes.forEach((x, i) => {
      const k = `${ORC.ano}-${String(i + 1).padStart(2, "0")}`;
      x.disabled = (!!inicio && k < inicio) || (!!fim && k > fim);
    });
    rotuloRepetir();
  };
  f.grupo.addEventListener("change", () => { ajustarGrupo(); ajustarAparece(); ajustarValores(); });
  f.forma.addEventListener("change", ajustarAparece);
  f.valor_fatura.addEventListener("change", ajustarValores);
  f.meses.addEventListener("input", ajustarPeriodo);
  f.addEventListener("mudames", ajustarPeriodo);
  campoMes.forEach((x) => {
    x.addEventListener("focus", () => { mesFoco = +x.dataset.mes; rotuloRepetir(); });
    x.addEventListener("input", rotuloRepetir);
  });
  $("#btRepetir", dlg).onclick = () => {
    campoMes.slice(mesFoco).filter((x) => !x.disabled).forEach((x) => (x.value = campoMes[mesFoco - 1].value));
  };
  ajustarValores();
  ajustarAparece();
  ajustarPeriodo();

  $("#btParcela", dlg).onclick = () => {
    const box = $("#parcelas", dlg);
    if (!box.children.length && f.dia_vencimento.value) box.insertAdjacentHTML("beforeend", linhaParcela({ dia: f.dia_vencimento.value, percentual_bp: 5000 }));
    box.insertAdjacentHTML("beforeend", linhaParcela({}));
  };
  f.addEventListener("change", (e) => {
    if (e.target.name === "p_tipo") e.target.closest(".parcela").querySelector("[name=p_valor]").disabled = e.target.value === "restante";
  });

  const recarregar = async () => { ORC = await api(`/api/orcamento?ano=${ORC.ano}`); desenharOrcamento(el); };

  // ---------------- fechar (com alteração não salva, pergunta antes)
  let inicial = "";
  const alterado = () => JSON.stringify(corpo()) !== inicial;
  const rodape = (modo) => { // "normal", "descartar" ou "excluir"
    q("[data-rodape]").hidden = modo !== "normal";
    q("[data-descartar]").hidden = modo !== "descartar";
    if (!novo) q("[data-confirmar]").hidden = modo !== "excluir";
    q(".g-rod").hidden = modo === "excluir";
  };
  // quem salva ou exclui já recarrega
  const sair = () => dlg.close();
  const fechar = () => {
    // com uma pergunta aberta, Esc volta para a edição
    if (!q("[data-descartar]").hidden || (!novo && !q("[data-confirmar]").hidden)) return rodape("normal");
    if (!alterado()) return sair();
    rodape("descartar");
    $("#btContinuar", dlg).focus();
  };
  $("#btCancelar", dlg).onclick = fechar;
  $("#btContinuar", dlg).onclick = () => rodape("normal");
  $("#btDescartar", dlg).onclick = () => sair();
  dlg.onkeydown = (e) => { if (e.key === "Escape") { e.preventDefault(); fechar(); } };
  dlg.oncancel = (e) => { e.preventDefault(); fechar(); };

  f.addEventListener("click", async (e) => {
    if (e.target.matches("[data-remover]")) return e.target.closest(".parcela").remove();
    if (e.target.matches("[data-rem-exc]")) {
      const [a, m] = e.target.dataset.remExc.split("-");
      excecao(+a, +m, null);
    }
  });
  // a exceção é salva na hora, sem fechar a gaveta (o resto do que foi digitado continua)
  const excecao = async (ano, mes, dia) => {
    try {
      await api("/api/itens/excecao", { json: { item_id: it.id, ano, mes, dia } });
      atualizarTotais(el, await api(`/api/orcamento?ano=${ORC.ano}`));
      it = itemPorId(it.id);
      $("#listaExc", dlg).innerHTML = listaExcecoes(it);
      avisar(dia ? "Exceção salva." : "Exceção removida.");
    } catch (e) { avisar(e.message, true); }
  };

  if (!novo) {
    const ajustarSituacao = () => {
      q("[data-desativacao]").hidden = f.ativo.checked;
      q("[data-dica-ativo]").hidden = !f.ativo.checked;
    };
    f.ativo.addEventListener("change", ajustarSituacao);
    ajustarSituacao();
    $("#btExcluir", dlg).onclick = () => { rodape("excluir"); $("#btNaoExcluir", dlg).focus(); };
    $("#btNaoExcluir", dlg).onclick = () => { rodape("normal"); $("#btExcluir", dlg).focus(); };
    $("#btSimExcluir", dlg).onclick = async (ev) => {
      ev.target.disabled = true;
      try {
        const r = await api("/api/itens/excluir", { json: { id: it.id } });
        dlg.close();
        avisar(`${r.nome} excluído.`);
        recarregar();
      } catch (e) { ev.target.disabled = false; avisar(e.message, true); }
    };
    $("#btExc", dlg).onclick = () => {
      if (!f.exc_dia.value) return avisar("Informe o dia da exceção.", true);
      const [ea, em] = f.exc_mes.value.split("-");
      excecao(+ea, +em, +f.exc_dia.value);
    };
    $("#btReajustar", dlg).onclick = async () => {
      // o reajuste vale sobre o que está salvo e fecha a gaveta
      if (alterado()) return avisar("Salve o item antes de reajustar.", true);
      try {
        await api("/api/orcamento/reajustar", { json: { item_id: it.id, ano: ORC.ano, mes: +f.acao_mes.value, tipo: f.reaj_tipo.value, valor: f.reaj_valor.value } });
        const mes = MESES[f.acao_mes.value - 1];
        dlg.close();
        avisar(`Reajustado a partir de ${mes}.`);
        recarregar();
      } catch (e) { avisar(e.message, true); }
    };
  }

  $("#btSalvarItem", dlg).onclick = async (ev) => {
    const botao = ev.currentTarget;
    const dados = corpo();
    limparErro();
    botao.disabled = true;
    try {
      const r = await api("/api/itens/salvar", { json: dados });
      dlg.close();
      avisar(r.aviso || "Item salvo.", false, r.aviso ? "info" : "sucesso");
      // o item salvo tem de aparecer: abre o grupo dele e, se o filtro era de outro, passa para ele
      VISTA.recolhidos.delete(dados.grupo);
      if (VISTA.filtro !== "todos") VISTA.filtro = dados.grupo;
      await recarregar();
      const linha = $(`#grade tr.item[data-id="${r.id}"]`, el);
      if (linha) { linha.scrollIntoView({ block: "nearest" }); linha.classList.add("salvo"); }
    } catch (e) { botao.disabled = false; mostrarErro(e.message); }
  };

  inicial = JSON.stringify(corpo());
  dlg.showModal();
  f.nome.focus();
}

// Ctrl+S salva a gaveta aberta; Ctrl+N cria um item.
document.addEventListener("keydown", (e) => {
  if (!e.ctrlKey || e.altKey || !location.hash.startsWith("#orcamento")) return;
  const tecla = e.key.toLowerCase();
  if (tecla !== "s" && tecla !== "n") return;
  e.preventDefault();
  const gaveta = document.querySelector("#dlg.gaveta[open]");
  if (tecla === "s" && gaveta && !gaveta.querySelector("[data-rodape]").hidden) gaveta.querySelector("#btSalvarItem").click();
  if (tecla === "n" && !document.querySelector("dialog[open]")) document.querySelector("#btNovo")?.click();
});
