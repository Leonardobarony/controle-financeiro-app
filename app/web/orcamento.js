"use strict";
// Tela 1: Orçamento anual (grade igual à planilha, edição na célula, cadastro de itens).
const MESES = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"];
const FORMAS_REC = { pix: "Pix", transferencia: "Transferência", deposito: "Depósito", dinheiro: "Dinheiro", outro: "Outro" };
const numBR = (c) => (c === null || c === undefined ? "" : (c / 100).toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
const pctTxt = (p) => (p === null || p === undefined ? "—" : `${p.toLocaleString("pt-BR", { maximumFractionDigits: 1 })}%`);

let ORC = null; // último estado carregado
// Filtro e grupos recolhidos valem só enquanto se está na tela (nada é guardado): trocar de ano ou
// atualizar do Organizze mantém; sair para outra tela volta para Todos e grupos abertos.
const VISTA = { filtro: "todos", recolhidos: new Set() };
window.addEventListener("hashchange", () => {
  if (location.hash.startsWith("#orcamento")) return;
  VISTA.filtro = "todos";
  VISTA.recolhidos.clear();
});

PAGINAS.orcamento = async (el) => {
  let ano = new URLSearchParams(location.hash.split("?")[1] || "").get("ano");
  if (ano) { const f = FILTRO.get(); FILTRO.set(ano, f && f.ano === +ano ? f.mes : null); }
  else if (FILTRO.get()) ano = mesPadrao().ano;
  ORC = await api(`/api/orcamento${ano ? `?ano=${ano}` : ""}`);
  desenharOrcamento(el);
};

function linhaTotais(rotulo, valores, total, classe = "", fmtFn = numBR) {
  return `<tr class="${classe}"><th class="rot">${rotulo}</th>${valores.map((v) =>
    `<td class="num ${typeof v === "number" && v < 0 && fmtFn === numBR ? "neg" : ""}">${fmtFn(v)}</td>`).join("")}
    <td class="num tot ${typeof total === "number" && total < 0 ? "neg" : ""}">${total === null ? "" : fmtFn(total)}</td></tr>`;
}

function blocoTotais() {
  const t = ORC.totais;
  const pctAno = (g) => (t.ano.receita ? Math.round(t.ano[g] * 1000 / t.ano.receita) / 10 : null);
  return `
    ${linhaTotais("Receita", t.receita, t.ano.receita)}
    ${linhaTotais("Gastos Total", t.gastos, t.ano.gastos)}
    ${linhaTotais("Sobra Mensal", t.sobra, t.ano.sobra, "sobra")}
    ${linhaTotais("Essencial / receita", t.percentual.essencial, pctAno("essencial"), "pct", pctTxt)}
    ${linhaTotais("Estilo de vida / receita", t.percentual.estilo_vida, pctAno("estilo_vida"), "pct", pctTxt)}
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
  if (!f) return `<td class="num do-org sem-fatura" title="Sem fatura do Organizze para ${quando} ainda.">—</td>`;
  const origem = f.fonte === "importacao" ? "importação de fatura" : "Organizze";
  const titulo = `Fatura de ${quando} – ${it.fatura_cartao_nome || ""} – ${origem}, atualizada em ${quandoBR(f.atualizado_em.replace(" ", "T"))}`;
  return `<td class="num do-org" title="${esc(titulo)}"><span class="marca-org" aria-hidden="true">↻</span>${numBR(valor)}</td>`;
}

const mesAnoCurto = (chave) => `${MESES[+chave.slice(5) - 1].toLowerCase()}/${chave.slice(0, 4)}`;

// Item desativado: valores só para consulta. Os meses anteriores à desativação ainda somam.
function celulaInativa(it, valor, i) {
  const titulo = it.soma[i] ? `Desativado a partir de ${mesAnoCurto(it.desativado_de)}: este mês ainda soma.`
    : "Item desativado: não entra nos totais.";
  return `<td class="num ${it.soma[i] ? "" : "nao-soma"}" title="${titulo}">${valor ? numBR(valor) : ""}</td>`;
}

function linhaItem(it) {
  const cls = it.ativo ? "" : "desativado";
  const celulas = it.valores.map((v, i) => {
    if (!it.no_periodo[i]) return `<td class="cel fora" title="Fora do período do item">${!it.faturas && v ? numBR(v) : ""}</td>`;
    if (!it.ativo) return celulaInativa(it, v, i);
    if (it.faturas) return celulaFatura(it, v, i);
    return `<td class="cel"><input data-item="${it.id}" data-mes="${i + 1}" value="${v ? numBR(v) : ""}" inputmode="decimal"></td>`;
  }).join("");
  const forma = formaTexto(it);
  return `<tr class="item ${cls}" data-id="${it.id}">
    <th class="rot"><div class="nome-item">
      <a href="#" data-editar="${it.id}">${esc(it.nome)}</a>
      ${forma ? `<span class="etiqueta">${esc(forma)}</span>` : it.grupo !== "receitas" ? '<span class="etiqueta sug">sem forma</span>' : ""}
      ${it.ativo ? "" : '<span class="etiqueta">desativado</span>'}
      ${!it.aparece_semanal && it.forma_pagamento !== "cartao" ? '<span class="etiqueta" title="Não aparece no Controle Semanal">fora do semanal</span>' : ""}
      ${it.valor_de_fatura_cartao_id ? `<span class="etiqueta ok" title="Valor vem da fatura deste cartão no Organizze">fatura ${esc(it.fatura_cartao_nome || "")}</span>` : ""}
    </div></th>${celulas}<td class="num tot" data-total="${it.id}">${numBR(it.total)}</td></tr>`;
}

function desenharOrcamento(el) {
  const { ano, anos, grupos } = ORC;
  const cab = `<tr><th class="rot"></th>${MESES.map((m) => `<th class="num">${m}</th>`).join("")}<th class="num">Ano</th></tr>`;
  const corpo = grupos.map((g) => `
    <tbody data-grupo="${g.codigo}">
      <tr class="grupo"><th class="rot"><div class="nome-item">
        <button type="button" class="titulo-grupo" data-recolher="${g.codigo}" aria-expanded="true"><span class="seta" aria-hidden="true">▾</span>${esc(g.nome)}</button>
        <button class="mini" data-novo="${g.codigo}">+ item</button></div></th>
        ${ORC.totais.grupos[g.codigo].map((v) => `<td class="num" data-gtot="${g.codigo}">${numBR(v)}</td>`).join("")}
        <td class="num tot" data-gtot-ano="${g.codigo}">${numBR(ORC.totais.ano[g.codigo])}</td></tr>
      ${g.itens.map(linhaItem).join("")}
    </tbody>`).join("");
  const s = ORC.totais.ano;
  el.innerHTML = `
    <div class="cabecalho">
      <div><h1>Orçamento ${ano}</h1><p class="sub">Clique no nome do item para editar. Valores: digite e tecle Enter. Os marcados com ↻ vêm das faturas.</p></div>
      <div class="acoes">
        ${navMes(ano, 1, { id: "orcAno", soAno: true })}
        <button id="btNovoAno">Criar ${ano + 1} a partir de ${ano}</button>
      </div>
    </div>
    <div class="cartoes-resumo" id="kpis">${kpis(s)}</div>
    <div class="filtro-grupos chips unico" role="group" aria-label="Mostrar grupo">
      ${[{ codigo: "todos", nome: "Todos" }, ...grupos].map((g) => `<button type="button" class="chip" data-filtro="${g.codigo}">${esc(g.nome)}</button>`).join("")}
    </div>
    <div class="grade-wrap"><table class="grade" id="grade">
      <thead>${cab}</thead>
      <tbody id="totais">${blocoTotais()}</tbody>
      ${corpo}
    </table></div>
    <dialog id="dlg"></dialog>`;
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

function kpis(s) {
  const pct = (g) => (s.receita ? ` · ${pctTxt(Math.round(s[g] * 1000 / s.receita) / 10)}` : "");
  return `
    <div class="kpi"><div class="rot">Receita no ano</div><div class="val">${fmt(s.receita)}</div></div>
    <div class="kpi"><div class="rot">Gastos no ano</div><div class="val">${fmt(s.gastos)}</div></div>
    <div class="kpi principal"><div class="rot">Sobra no ano</div><div class="val ${s.sobra < 0 ? "neg" : ""}">${fmt(s.sobra)}</div></div>
    <div class="kpi"><div class="rot">Essencial${pct("essencial")}</div><div class="val">${fmt(s.essencial)}</div></div>
    <div class="kpi"><div class="rot">Estilo de vida${pct("estilo_vida")}</div><div class="val">${fmt(s.estilo_vida)}</div></div>
    <div class="kpi"><div class="rot">Investimentos${pct("investimentos")}</div><div class="val">${fmt(s.investimentos)}</div></div>`;
}

// Atualiza só os totais, sem redesenhar as células (não perde o foco de digitação).
function atualizarTotais(el, dados) {
  ORC = dados;
  $("#totais", el).innerHTML = blocoTotais();
  marcarMesAtual(el);
  $("#kpis", el).innerHTML = kpis(dados.totais.ano);
  for (const g of dados.grupos) {
    el.querySelectorAll(`[data-gtot="${g.codigo}"]`).forEach((td, i) => (td.textContent = numBR(dados.totais.grupos[g.codigo][i])));
    $(`[data-gtot-ano="${g.codigo}"]`, el).textContent = numBR(dados.totais.ano[g.codigo]);
    for (const it of g.itens) {
      const td = $(`[data-total="${it.id}"]`, el);
      if (td) td.textContent = numBR(it.total);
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
  el.querySelectorAll(`#grade tr > :nth-child(${col})`).forEach((c) => c.classList.add("mes-atual"));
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
  $("#btNovoAno", el).onclick = async () => {
    if (!confirm(`Criar o orçamento de ${ORC.ano + 1} copiando os valores de ${ORC.ano}?`)) return;
    try {
      const r = await api("/api/orcamento/novo_ano", { json: { ano: ORC.ano } });
      avisar(`${r.copiados} itens copiados para ${ORC.ano + 1}.`);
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

// ------------------------------------------------------------ editor de item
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
    <button type="button" class="mini" data-remover>remover</button></div>`;
}

function abrirEditor(el, it, grupoNovo) {
  const dlg = $("#dlg", el);
  const novo = !it;
  const g = it ? it.grupo : grupoNovo;
  const receita = (grupo) => grupo === "receitas";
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
  const mesAtual = `${hoje.getFullYear()}-${String(hoje.getMonth() + 1).padStart(2, "0")}`;
  dlg.innerHTML = `<form method="dialog" class="editor">
    <h2>${novo ? "Novo item" : "Editar item"}</h2>
    <div class="linha-campos">
      <label class="campo largo">Nome<input name="nome" value="${esc(it ? it.nome : "")}" required></label>
      <label class="campo">Grupo<select name="grupo">${ORC.grupos.map((x) => `<option value="${x.codigo}" ${x.codigo === g ? "selected" : ""}>${esc(x.nome)}</option>`).join("")}</select></label>
    </div>

    <fieldset><legend data-rotulo-venc>${receita(g) ? "Recebimento" : "Vencimento"}</legend>
      <div class="linha-campos">
        <label class="campo">Dia (um só)<input type="number" min="1" max="31" name="dia_vencimento" value="${it && !parcelas.length ? it.dia_vencimento ?? "" : ""}"></label>
        <label class="campo" data-so-gasto ${receita(g) ? "hidden" : ""}>Forma de pagamento<select name="forma">
          <option value="">— escolher —</option>
          ${Object.entries(FORMAS).map(([v, t]) => `<option value="${v}" ${formaAtual === v ? "selected" : ""}>${t}</option>`).join("")}
          ${cartoes.map((c) => `<option value="cartao:${c.id}" ${formaAtual === `cartao:${c.id}` ? "selected" : ""}>Cartão: ${esc(c.nome)}</option>`).join("")}
        </select></label>
        <label class="campo" data-so-receita ${receita(g) ? "" : "hidden"}>Forma de recebimento<select name="forma_recebimento">
          <option value="">— escolher —</option>
          ${Object.entries(FORMAS_REC).map(([v, t]) => `<option value="${v}" ${it && it.forma_recebimento === v ? "selected" : ""}>${t}</option>`).join("")}
        </select></label>
      </div>
      <label class="campo" data-so-gasto ${receita(g) ? "hidden" : ""}>Valor vem da fatura do cartão<select name="valor_fatura">
        <option value="">— não (valores digitados) —</option>
        ${cartoesFatura.map((c) => `<option value="${c.id}" ${it && it.valor_de_fatura_cartao_id === c.id ? "selected" : ""}>${esc(c.nome)}</option>`).join("")}
      </select></label>
      <label class="aparece"><input type="checkbox" name="aparece_semanal" ${!it || it.aparece_semanal ? "checked" : ""}>
        Aparece no Controle Semanal</label>
      <span class="muted" data-aviso-cartao hidden>Pago no cartão: entra só na fatura do cartão, nunca como conta separada.</span>
      <p class="muted">Ou divida em várias datas no mês (ex.: 50% no dia 5 e o restante no dia 20). Com parcelas, o dia único é ignorado.</p>
      <div id="parcelas">${parcelas.map(linhaParcela).join("")}</div>
      <button type="button" class="mini" id="btParcela">+ data no mês</button>
      ${novo ? "" : `
      <div class="excecoes">
        <p><b>Exceção num mês específico</b> <span class="muted">(naquele mês o valor cai inteiro num dia só)</span></p>
        <ul class="lista" id="listaExc">${(it.excecoes || []).map((x) => `<li>${MESES[x.mes - 1]}/${x.ano}: tudo no dia ${x.dia}
          <button type="button" class="mini" data-rem-exc="${x.ano}-${x.mes}">remover</button></li>`).join("") || '<li class="muted">nenhuma</li>'}</ul>
        <div class="linha-campos">
          <label class="campo">Mês${navMes(ORC.ano, 1, { id: "excecao", nome: "exc_mes" })}</label>
          <label class="campo">Dia<input type="number" min="1" max="31" name="exc_dia"></label>
          <button type="button" id="btExc">Adicionar exceção</button>
        </div>
      </div>`}
    </fieldset>

    <fieldset><legend>Período</legend>
      <div class="linha-campos">
        <label class="campo">Início${navMes(novo ? ORC.ano : it.inicio ? +it.inicio.slice(0, 4) : null, novo ? 1 : it.inicio ? +it.inicio.slice(5) : null, { id: "inicio", opcional: true, nome: "inicio" })}</label>
        <label class="campo">Fim${navMes(it?.fim ? +it.fim.slice(0, 4) : null, it?.fim ? +it.fim.slice(5) : null, { id: "fim", opcional: true, nome: "fim" })}</label>
        <label class="campo">ou nº de meses<input type="number" min="1" name="meses" placeholder="—"></label>
      </div>
      <p class="muted">Vazio = sem limite. Fora do período o valor não conta nos totais nem gera conta no mês.</p>
    </fieldset>

    ${novo ? "" : `
    <p class="muted" data-valores-fatura hidden></p>
    <fieldset data-valores><legend>Valores de ${ORC.ano}</legend>
      <div class="linha-campos">
        <label class="campo">Mês<select name="acao_mes">${MESES.map((m, i) => `<option value="${i + 1}">${m}</option>`).join("")}</select></label>
        <button type="button" id="btCopiar">Copiar valor para os meses seguintes</button>
      </div>
      <div class="linha-campos">
        <label class="campo">Reajustar a partir do mês<select name="reaj_tipo"><option value="percentual">em %</option><option value="valor">para um valor novo (R$)</option></select></label>
        <label class="campo">Quanto<input name="reaj_valor" placeholder="ex.: 5 ou 1.234,56" class="larg-m"></label>
        <button type="button" id="btReajustar">Reajustar</button>
      </div>
    </fieldset>

    <fieldset><legend>Situação</legend>
      <label><input type="checkbox" name="ativo" ${it.ativo ? "checked" : ""}> ativo</label>
      <p class="muted" data-dica-ativo>Desmarque para o item parar de somar sem apagar o histórico.${!it.ativo && it.fim
        ? ` O <b>Fim</b> em Período (${mesAnoCurto(it.fim)}) continua valendo: limpe-o para o item somar depois disso.` : ""}</p>
      <div data-desativacao>
        <label class="campo">Ao desativar, a partir de${navMes(desativarDe ? +desativarDe.slice(0, 4) : null, desativarDe ? +desativarDe.slice(5) : null, { id: "desativar", nome: "desativar_a_partir", opcional: true, livre: true })}</label>
        <p class="muted">Deste mês em diante o item aparece em cinza e não soma. Os meses anteriores continuam somando. Vazio: não soma em nenhum mês.</p>
      </div>
    </fieldset>`}

    <div class="acoes fim" data-rodape>
      ${novo ? "" : '<button type="button" class="perigo a-esquerda" id="btExcluir">Excluir item</button>'}
      <button value="cancelar" formnovalidate>Cancelar</button>
      <button class="primario" id="btSalvarItem" value="salvar">Salvar</button>
    </div>
    ${novo ? "" : `
    <div class="confirmar-exclusao" data-confirmar hidden>
      <p><b>Excluir ${esc(it.nome)} de todos os anos?</b> Os valores do orçamento e as contas ainda não pagas deste item serão apagados. Isso não pode ser desfeito.</p>
      <p class="muted">As contas já pagas continuam no Controle Semanal.${it.grupo === "estilo_vida"
        ? " Os gastos por semana lançados nele em Estilo de vida também serão apagados." : ""}</p>
      <div class="acoes fim">
        <button type="button" id="btNaoExcluir">Cancelar</button>
        <button type="button" class="perigo cheio" id="btSimExcluir">Excluir</button>
      </div>
    </div>`}
  </form>`;
  const f = $("form", dlg);
  f.grupo.onchange = () => {
    const r = receita(f.grupo.value);
    dlg.querySelectorAll("[data-so-gasto]").forEach((x) => (x.hidden = r));
    dlg.querySelector("[data-so-receita]").hidden = !r;
    dlg.querySelector("[data-rotulo-venc]").textContent = r ? "Recebimento" : "Vencimento";
  };
  const ajustarAparece = () => {
    const cartao = !receita(f.grupo.value) && f.forma.value.startsWith("cartao:");
    f.aparece_semanal.disabled = cartao;
    if (cartao) f.aparece_semanal.checked = false;
    dlg.querySelector("[data-aviso-cartao]").hidden = !cartao;
  };
  const ajustarValores = () => {
    if (novo) return;
    const marcado = !receita(f.grupo.value) && !!f.valor_fatura.value;
    const salvo = !!it.valor_de_fatura_cartao_id; // copiar e reajustar valem pelo que está salvo
    const parado = !it.ativo;
    dlg.querySelector("[data-valores]").hidden = marcado || salvo || parado;
    const aviso = dlg.querySelector("[data-valores-fatura]");
    aviso.hidden = !(marcado || salvo || parado);
    aviso.textContent = marcado ? "Os valores vêm das faturas do cartão no Organizze."
      : salvo ? "Salve o item para voltar a usar os valores digitados."
      : "Item desativado: reative e salve para mudar os valores.";
  };
  f.valor_fatura.addEventListener("change", ajustarValores);
  f.grupo.addEventListener("change", ajustarValores);
  ajustarValores();
  f.forma.addEventListener("change", ajustarAparece);
  f.grupo.addEventListener("change", ajustarAparece);
  ajustarAparece();
  $("#btParcela", dlg).onclick = () => {
    const box = $("#parcelas", dlg);
    if (!box.children.length && f.dia_vencimento.value) box.insertAdjacentHTML("beforeend", linhaParcela({ dia: f.dia_vencimento.value, percentual_bp: 5000 }));
    box.insertAdjacentHTML("beforeend", linhaParcela({}));
  };
  dlg.addEventListener("click", (e) => { if (e.target.matches("[data-remover]")) e.target.closest(".parcela").remove(); });
  dlg.addEventListener("change", (e) => {
    if (e.target.name === "p_tipo") e.target.closest(".parcela").querySelector("[name=p_valor]").disabled = e.target.value === "restante";
  });

  const recarregar = async () => { ORC = await api(`/api/orcamento?ano=${ORC.ano}`); desenharOrcamento(el); };
  if (!novo) {
    const ajustarSituacao = () => {
      dlg.querySelector("[data-desativacao]").hidden = f.ativo.checked;
      dlg.querySelector("[data-dica-ativo]").hidden = !f.ativo.checked;
    };
    f.ativo.addEventListener("change", ajustarSituacao);
    ajustarSituacao();
    const confirmar = (sim) => {
      dlg.querySelector("[data-confirmar]").hidden = !sim;
      dlg.querySelector("[data-rodape]").hidden = sim;
      $(sim ? "#btNaoExcluir" : "#btExcluir", dlg).focus();
    };
    $("#btExcluir", dlg).onclick = () => confirmar(true);
    $("#btNaoExcluir", dlg).onclick = () => confirmar(false);
    $("#btSimExcluir", dlg).onclick = async (ev) => {
      ev.target.disabled = true;
      try {
        const r = await api("/api/itens/excluir", { json: { id: it.id } });
        dlg.close();
        avisar(`${r.nome} excluído.`);
        recarregar();
      } catch (e) { ev.target.disabled = false; avisar(e.message, true); }
    };
    const excecao = async (ano, mes, dia) => {
      try {
        await api("/api/itens/excecao", { json: { item_id: it.id, ano, mes, dia } });
        avisar(dia ? "Exceção salva." : "Exceção removida.");
        dlg.close(); await recarregar(); abrirEditor(el, itemPorId(it.id));
      } catch (e) { avisar(e.message, true); }
    };
    $("#btExc", dlg).onclick = () => {
      if (!f.exc_dia.value) return avisar("Informe o dia da exceção.", true);
      const [ea, em] = f.exc_mes.value.split("-");
      excecao(+ea, +em, +f.exc_dia.value);
    };
    dlg.querySelectorAll("[data-rem-exc]").forEach((b) => (b.onclick = () => {
      const [a, m] = b.dataset.remExc.split("-");
      excecao(+a, +m, null);
    }));
    $("#btCopiar", dlg).onclick = async () => {
      try {
        await api("/api/orcamento/copiar", { json: { item_id: it.id, ano: ORC.ano, mes: +f.acao_mes.value } });
        avisar(`Valor de ${MESES[f.acao_mes.value - 1]} copiado para os meses seguintes.`);
        dlg.close(); recarregar();
      } catch (e) { avisar(e.message, true); }
    };
    $("#btReajustar", dlg).onclick = async () => {
      try {
        await api("/api/orcamento/reajustar", { json: { item_id: it.id, ano: ORC.ano, mes: +f.acao_mes.value, tipo: f.reaj_tipo.value, valor: f.reaj_valor.value } });
        avisar(`Reajustado a partir de ${MESES[f.acao_mes.value - 1]}.`);
        dlg.close(); recarregar();
      } catch (e) { avisar(e.message, true); }
    };
  }
  $("#btSalvarItem", dlg).onclick = async (ev) => {
    ev.preventDefault();
    const forma = f.forma.value;
    const corpo = {
      id: it ? it.id : null, nome: f.nome.value, grupo: f.grupo.value,
      dia_vencimento: f.dia_vencimento.value,
      parcelas: [...dlg.querySelectorAll(".parcela")].map((p) => ({
        dia: p.querySelector("[name=p_dia]").value, tipo: p.querySelector("[name=p_tipo]").value, valor: p.querySelector("[name=p_valor]").value })),
      inicio: f.inicio.value, fim: f.fim.value, meses: f.meses.value,
      forma_pagamento: forma.startsWith("cartao:") ? "cartao" : forma, cartao_id: forma.startsWith("cartao:") ? +forma.slice(7) : null,
      forma_recebimento: f.forma_recebimento.value,
      aparece_semanal: f.aparece_semanal.checked,
      valor_de_fatura_cartao_id: f.valor_fatura.value || null,
      ano_tela: ORC.ano,
      ativo: novo ? true : f.ativo.checked, ...(novo ? {} : { desativar_a_partir: f.desativar_a_partir.value }),
    };
    try {
      const r = await api("/api/itens/salvar", { json: corpo });
      avisar(r.aviso || "Item salvo.");
      dlg.close();
      // o item salvo tem de aparecer: abre o grupo dele e, se o filtro era de outro, passa para ele
      VISTA.recolhidos.delete(corpo.grupo);
      if (VISTA.filtro !== "todos") VISTA.filtro = corpo.grupo;
      recarregar();
    } catch (e) { avisar(e.message, true); }
  };
  dlg.showModal();
  f.nome.focus();
}
