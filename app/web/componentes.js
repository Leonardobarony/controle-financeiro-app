"use strict";
// ---------------------------------------------------------------- filtro global de mês/ano
// O mês/ano escolhido numa tela vale para todas enquanto o app estiver aberto: ao reabrir, volta ao período atual.
// "limpar" limpa para todas.
// ANO_MIN e ANO_MAX = primeiro e último ano com orçamento. Nada antes do primeiro aparece nos seletores,
// e o período padrão fica sempre entre os dois.
let ANO_MIN = null;
let ANO_MAX = null;
function guardarAnos(anos) {
  ANO_MIN = anos.length ? Math.min(...anos) : null;
  ANO_MAX = anos.length ? Math.max(...anos) : null;
}
localStorage.removeItem("cf_filtro"); // versões anteriores guardavam o filtro depois de fechar
// aqui, e não numa tela: o filtro global usa os nomes antes de os scripts das telas terminarem de carregar
const NOMES_MES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"];
const FILTRO = {
  get() { try { return JSON.parse(sessionStorage.getItem("cf_filtro") || "null"); } catch { return null; } },
  set(ano, mes) { sessionStorage.setItem("cf_filtro", JSON.stringify({ ano: +ano, mes: mes ? +mes : null })); mostrarFiltro(); },
  limpar() { sessionStorage.removeItem("cf_filtro"); mostrarFiltro(); },
};
window.CF_PRONTO = (async () => {
  if (!(await window.CF_SESSAO)) return; // sem entrar, nada de dados
  try { guardarAnos((await api("/api/estado")).anos); } catch { /* sem servidor */ }
  mostrarFiltro();
})();

/** Período padrão de qualquer tela: o filtro global; senão o mês atual. Antes do 1º ano do orçamento,
 *  janeiro dele; sem filtro e depois do último ano, dezembro do último. */
function mesPadrao() {
  const f = FILTRO.get();
  const h = new Date();
  let ano = f?.ano || h.getFullYear(), mes = f?.mes || (f?.ano ? 1 : h.getMonth() + 1);
  if (ANO_MIN && ano < ANO_MIN) { ano = ANO_MIN; mes = 1; }
  else if (!f && ANO_MAX && ano > ANO_MAX) { ano = ANO_MAX; mes = 12; }
  return { ano, mes };
}

function mostrarFiltro() {
  const box = document.querySelector("#filtroGlobal");
  if (!box) return;
  const f = FILTRO.get();
  box.hidden = !f;
  if (f) box.innerHTML = `Filtro: <b>${f.mes ? `${NOMES_MES[f.mes - 1]}/${f.ano}` : f.ano}</b> <button id="btLimparGlobal" title="Limpar o filtro de todas as telas">limpar</button>`;
  const b = document.querySelector("#btLimparGlobal");
  if (b) b.onclick = () => {
    FILTRO.limpar();
    // o ano no endereço gravaria o filtro de novo: volta para o endereço sem período
    const periodo = location.hash.match(/^#(orcamento|semanal|estilo)\?/);
    if (periodo) location.hash = `#${periodo[1]}`;
    else abrir();
  };
}

// Redesenha uma parte da tela sem perder o lugar: a rolagem e o foco voltam para onde estavam.
// seletor(el) devolve um seletor CSS que reencontra o elemento focado depois do redesenho.
function redesenhar(desenhar, seletor) {
  const main = document.querySelector("main"), y = main.scrollTop, ativo = document.activeElement;
  const volta = ativo && main.contains(ativo) ? seletor(ativo) : null;
  desenhar();
  main.scrollTop = y;
  if (volta) document.querySelector(volta)?.focus({ preventScroll: true });
}

// Abas (role="tab"): as setas, Home e End trocam de aba, como se espera de um grupo de abas.
document.addEventListener("keydown", (e) => {
  const aba = e.target.closest?.('[role="tab"]');
  if (!aba || !["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) return;
  const abas = [...aba.closest('[role="tablist"]').querySelectorAll('[role="tab"]')];
  const i = { ArrowLeft: abas.indexOf(aba) - 1, ArrowRight: abas.indexOf(aba) + 1, Home: 0, End: abas.length - 1 }[e.key];
  const nova = abas[(i + abas.length) % abas.length];
  e.preventDefault();
  const nome = nova.textContent;
  nova.click();
  // a tela pode se redesenhar depois (busca os dados de novo): espera a aba antiga sair e foca a nova pelo texto
  let tentativas = 0;
  const focar = () => {
    if (nova.isConnected) nova.focus();
    else [...document.querySelectorAll('[role="tab"]')].find((b) => b.textContent === nome)?.focus();
    if (++tentativas < 10) setTimeout(() => (document.activeElement?.textContent === nome && document.activeElement.isConnected ? null : focar()), 60);
  };
  focar();
});

// ---------------------------------------------------------------- faixa de fecho
// A conta da tela feita à vista: termos, operadores e resultado, em uma faixa só. Ao lado, o que não
// entra na conta. Termo: { rot, val (HTML), det, neg, grupo }. ops tem um sinal entre cada par de termos.
function fecho(termos, ops, lados = []) {
  const bloco = (t, classe = "") => `<div class="t ${classe}" ${t.grupo ? `data-grupo="${t.grupo}"` : ""}>
    <span class="rot">${t.rot}</span><span class="val ${t.neg ? "neg" : ""}">${t.val}</span>${t.det ? `<span class="det">${t.det}</span>` : ""}</div>`;
  const conta = termos.map((t, i) => (i ? `<span class="op" aria-hidden="true">${ops[i - 1]}</span>` : "") + bloco(t, i === termos.length - 1 ? "res" : "")).join("");
  return `<div class="fecho">${conta}${lados.map((l, i) => bloco(l, i ? "lado" : "lado primeiro")).join("")}</div>`;
}

// Componente único de mês/ano, igual ao do Controle Semanal: ◀ [mês] [ano] ▶
//
// navMes(ano, mes, { id, opcional, soAno, nome }) devolve o HTML.
//  - id:       identifica o seletor; a mudança dispara o evento "mudames" (detail: {id, ano, mes, valor}).
//  - opcional: permite ficar vazio ("—"), para campos de formulário sem valor (ex.: período sem fim).
//  - soAno:    só ◀ [ano] ▶ (ex.: Orçamento anual).
//  - nome:     cria um <input type="hidden" name=nome> com "AAAA-MM" (ou "") para formulários.
// Datas com dia usam sempre <input type="date">, que abre o mesmo calendário em todo o app.

function navMes(ano, mes, { id = "nav", opcional = false, soAno = false, nome = "", livre = false } = {}) {
  const vazio = opcional && !ano;
  const a = vazio ? new Date().getFullYear() : +ano;
  const anos = [];
  for (let x = Math.max(a - 4, livre ? -Infinity : ANO_MIN || -Infinity); x <= a + 4; x++) anos.push(x);
  const valor = vazio ? "" : soAno ? String(a) : `${a}-${String(mes).padStart(2, "0")}`;
  return `<div class="nav-mes" data-nav="${esc(id)}" data-opcional="${opcional ? 1 : 0}" data-so-ano="${soAno ? 1 : 0}" data-livre="${livre ? 1 : 0}">
    <button type="button" data-passo="-1" title="${soAno ? "Ano anterior" : "Mês anterior"}">◀</button>
    ${soAno ? "" : `<select data-parte="mes" aria-label="Mês">${opcional ? `<option value="" ${vazio ? "selected" : ""}>—</option>` : ""}${NOMES_MES.map((n, i) => `<option value="${i + 1}" ${!vazio && i + 1 === +mes ? "selected" : ""}>${n}</option>`).join("")}</select>`}
    <select data-parte="ano" aria-label="Ano">${opcional && !soAno ? `<option value="" ${vazio ? "selected" : ""}>—</option>` : ""}${anos.map((x) => `<option ${!vazio && x === a ? "selected" : ""}>${x}</option>`).join("")}</select>
    <button type="button" data-passo="1" title="${soAno ? "Próximo ano" : "Próximo mês"}">▶</button>
    ${nome ? `<input type="hidden" name="${esc(nome)}" value="${valor}">` : ""}
  </div>`;
}

function _definirNav(box, ano, mes) {
  const soAno = box.dataset.soAno === "1";
  const html = navMes(ano, mes, { id: box.dataset.nav, opcional: box.dataset.opcional === "1", soAno, livre: box.dataset.livre === "1",
    nome: box.querySelector("input[type=hidden]")?.name || "" });
  const tmp = document.createElement("div");
  tmp.innerHTML = html;
  const novo = tmp.firstElementChild;
  box.replaceWith(novo);
  const valor = !ano ? "" : soAno ? String(ano) : `${ano}-${String(mes).padStart(2, "0")}`;
  novo.dispatchEvent(new CustomEvent("mudames", { bubbles: true, detail: { id: novo.dataset.nav, ano: ano || null, mes: mes || null, valor } }));
  return novo;
}

document.addEventListener("click", (e) => {
  const b = e.target.closest(".nav-mes [data-passo]");
  if (!b) return;
  const box = b.closest(".nav-mes");
  const passo = +b.dataset.passo;
  const selA = box.querySelector("[data-parte=ano]"), selM = box.querySelector("[data-parte=mes]");
  const hoje = new Date();
  let ano = +selA.value || hoje.getFullYear();
  let mes = selM ? (+selM.value || hoje.getMonth() + 1) : 1;
  if (box.dataset.soAno === "1") ano += passo;
  else if (selA.value && selM.value) { const t = ano * 12 + mes - 1 + passo; ano = Math.floor(t / 12); mes = (t % 12) + 1; }
  if (ANO_MIN && ano < ANO_MIN && box.dataset.livre !== "1") return; // nada antes do primeiro ano do orçamento
  _definirNav(box, ano, mes);
});

document.addEventListener("change", (e) => {
  const sel = e.target.closest(".nav-mes select");
  if (!sel) return;
  e.stopPropagation();
  const box = sel.closest(".nav-mes");
  const selA = box.querySelector("[data-parte=ano]"), selM = box.querySelector("[data-parte=mes]");
  if (box.dataset.opcional === "1" && box.dataset.soAno !== "1" && (!selA.value || !selM.value)) {
    // escolheu "—": o campo fica vazio; se estava vazio e escolheu só um dos dois, completa com o mês/ano atual
    if (sel.value === "") return _definirNav(box, null, null);
    const hoje = new Date();
    return _definirNav(box, +selA.value || hoje.getFullYear(), +selM.value || hoje.getMonth() + 1);
  }
  _definirNav(box, +selA.value, selM ? +selM.value : 1);
}, true);

// Erro de formulário junto do campo: marca, escreve logo abaixo e leva o foco; some ao mexer nele.
// `regras`: [[expressão na mensagem, seletor ou elemento]]. Sem campo que combine, cai no aviso.
let seqErro = 0;
function erroNoCampo(raiz, msg, regras) {
  const regra = regras.find(([re]) => re.test(msg));
  const campo = regra && (typeof regra[1] === "string" ? raiz?.querySelector(regra[1]) : regra[1]);
  raiz?.querySelectorAll("[aria-invalid]").forEach((c) => c.limparErro?.());
  if (!campo) return avisar(msg, true);
  campo.limparErro?.();
  const p = Object.assign(document.createElement("span"), { className: "erro-campo", id: `erroCampo${++seqErro}`, textContent: msg });
  p.setAttribute("role", "alert");
  // o texto do erro entra dentro do <label>: fixa o nome do campo antes, para não mudar
  const rotulo = !campo.getAttribute("aria-label") && campo.labels?.[0];
  if (rotulo) campo.setAttribute("aria-label", rotulo.firstChild.textContent.trim());
  (campo.closest(".senha-box") || campo).after(p);
  campo.setAttribute("aria-invalid", "true");
  campo.setAttribute("aria-describedby", p.id);
  campo.limparErro = () => {
    p.remove();
    ["aria-invalid", "aria-describedby", ...(rotulo ? ["aria-label"] : [])].forEach((a) => campo.removeAttribute(a));
    ["input", "change"].forEach((e) => campo.removeEventListener(e, campo.limparErro));
    campo.limparErro = null;
  };
  ["input", "change"].forEach((e) => campo.addEventListener(e, campo.limparErro));
  campo.focus();
}

// Todo diálogo de #dlgGlobal ganha o título ligado e um × no canto (menos o que é obrigatório responder).
new MutationObserver(() => {
  const dlg = $("#dlgGlobal"), titulo = $("h1, h2", dlg);
  if (!titulo) return;
  titulo.id ||= "dlgTitulo";
  dlg.setAttribute("aria-labelledby", titulo.id);
  const obrigatorio = $("[data-obrigatorio]", dlg), x = $(".dlg-x", dlg);
  if (obrigatorio) x?.remove();
  else if (!x) {
    const b = Object.assign(document.createElement("button"), { type: "button", className: "dlg-x", textContent: "×", onclick: () => dlg.close() });
    b.setAttribute("aria-label", "Fechar");
    dlg.append(b);
  }
}).observe($("#dlgGlobal"), { childList: true, subtree: true });

// Um quadro da tela não carregou: diz o motivo no lugar dele e oferece tentar de novo.
function falhaDeQuadro(alvo, msg, tentar) {
  if (!alvo) return;
  alvo.innerHTML = `<p class="neg" role="alert">${esc(msg)}</p><button type="button">Tentar de novo</button>`;
  alvo.querySelector("button").onclick = tentar;
}
