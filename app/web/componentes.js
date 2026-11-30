"use strict";
// Componente único de mês/ano, igual ao do Controle Semanal: ◀ [mês] [ano] ▶
//
// navMes(ano, mes, { id, opcional, soAno, nome }) devolve o HTML.
//  - id:       identifica o seletor; a mudança dispara o evento "mudames" (detail: {id, ano, mes, valor}).
//  - opcional: permite ficar vazio ("—"), para campos de formulário sem valor (ex.: período sem fim).
//  - soAno:    só ◀ [ano] ▶ (ex.: Orçamento anual).
//  - nome:     cria um <input type="hidden" name=nome> com "AAAA-MM" (ou "") para formulários.
// Datas com dia usam sempre <input type="date">, que abre o mesmo calendário em todo o app.

function navMes(ano, mes, { id = "nav", opcional = false, soAno = false, nome = "" } = {}) {
  const vazio = opcional && !ano;
  const a = vazio ? new Date().getFullYear() : +ano;
  const anos = [];
  for (let x = a - 4; x <= a + 4; x++) anos.push(x);
  const valor = vazio ? "" : soAno ? String(a) : `${a}-${String(mes).padStart(2, "0")}`;
  return `<div class="nav-mes" data-nav="${esc(id)}" data-opcional="${opcional ? 1 : 0}" data-so-ano="${soAno ? 1 : 0}">
    <button type="button" data-passo="-1" title="${soAno ? "Ano anterior" : "Mês anterior"}">◀</button>
    ${soAno ? "" : `<select data-parte="mes" aria-label="Mês">${opcional ? `<option value="" ${vazio ? "selected" : ""}>—</option>` : ""}${NOMES_MES.map((n, i) => `<option value="${i + 1}" ${!vazio && i + 1 === +mes ? "selected" : ""}>${n}</option>`).join("")}</select>`}
    <select data-parte="ano" aria-label="Ano">${opcional && !soAno ? `<option value="" ${vazio ? "selected" : ""}>—</option>` : ""}${anos.map((x) => `<option ${!vazio && x === a ? "selected" : ""}>${x}</option>`).join("")}</select>
    <button type="button" data-passo="1" title="${soAno ? "Próximo ano" : "Próximo mês"}">▶</button>
    ${nome ? `<input type="hidden" name="${esc(nome)}" value="${valor}">` : ""}
  </div>`;
}

function _definirNav(box, ano, mes) {
  const soAno = box.dataset.soAno === "1";
  const html = navMes(ano, mes, { id: box.dataset.nav, opcional: box.dataset.opcional === "1", soAno,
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
