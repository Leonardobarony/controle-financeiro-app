"use strict";
// Aba "Digitar à mão" da janela da fatura: para o banco que não gera CSV nem Excel.
// Compra parcelada vai sozinha para as faturas dos meses seguintes; "fixa" repete todo mês.

// linhas digitadas e não salvas, por cartão: fechar a janela sem querer não joga o trabalho fora
const RASCUNHOS = new Map();
// coluna Parcelas: "3/10", nada ou a marca da despesa fixa
const marcaParcela = (p) => (p === "fixa" ? '<span class="etiqueta org" title="Despesa fixa: repete todo mês">fixa</span>' : esc(p || ""));

function montarManual(box, dlg, cartaoId, aoGravar) {
  const vazia = () => ({ data: "", descricao: "", parcela: "", categoria: "", valor: "" });
  // novas: linhas ainda não salvas (sobrevivem à troca de mês e à edição de outra linha)
  if (!RASCUNHOS.has(cartaoId)) RASCUNHOS.set(cartaoId, [vazia()]);
  const st = { d: null, novas: RASCUNHOS.get(cartaoId), editando: null, excluindo: null };

  // só para o total e o aviso de repetida na tela; quem converte de verdade é o servidor
  const centavos = (t) => {
    let s = String(t).replace(/R\$|\s/g, "").replace("−", "-");
    if (s.includes(",")) s = s.replace(/\./g, "").replace(",", ".");
    else if (/^-?[1-9]\d{0,2}(\.\d{3})+$/.test(s)) s = s.replace(/\./g, "");
    return Math.round(Number(s) * 100) || 0;
  };
  const igual = (a, b) => a.trim().toLocaleLowerCase("pt-BR") === b.trim().toLocaleLowerCase("pt-BR");
  // como a compra ficaria gravada: "10" -> "1/10", "03/10" -> "3/10", "1" ou vazio -> à vista
  const parcelaLimpa = (t) => {
    if (t.trim().toLowerCase() === "fixa") return "fixa";
    const [a, b] = t.split("/").map((x) => +x.trim());
    return b === undefined ? (a > 1 ? `1/${a}` : "") : b > 1 ? `${a}/${b}` : "";
  };

  function repetida(n) {
    const v = centavos(n.valor);
    if (!v || !n.descricao.trim()) return false;
    const [dia, mes] = n.data.split(/[/.-]/).map(Number);
    const parcela = parcelaLimpa(n.parcela);
    return st.d.compras.some((c) => c.valor_cents === v && igual(c.descricao, n.descricao) && (parcela // fixa: a data não conta
      ? c.parcela === parcela
      : !c.parcela && +c.data.slice(8) === dia && +c.data.slice(5, 7) === mes));
  }
  const avisoRepetida = (n) => (repetida(n) ? '<span class="etiqueta sug" title="Já há uma compra igual nesta fatura. Se forem duas compras, pode salvar.">repetida?</span>' : "");

  const campos = (v, parcelaFixa) => `
    <td><input name="data" value="${esc(v.data)}" placeholder="dd/mm" aria-label="Data" class="m-data" inputmode="numeric"></td>
    <td><input name="descricao" value="${esc(v.descricao)}" placeholder="ex.: Mercado" aria-label="Descrição" class="m-desc"></td>
    <td>${parcelaFixa === undefined
      ? `<input name="parcela" value="${esc(v.parcela)}" placeholder="1" aria-label="Quantidade de parcelas" title="Em quantas vezes. À vista: deixe vazio. Já vinha sendo paga: 3/10. Todo mês: fixa" class="m-parc">`
      : `<span class="muted">${marcaParcela(parcelaFixa)}</span>`}</td>
    <td><input name="categoria" value="${esc(v.categoria)}" placeholder="opcional" aria-label="Categoria (opcional)" class="m-cat" list="manCategorias"></td>
    <td class="num"><input name="valor" value="${esc(v.valor)}" placeholder="0,00" aria-label="Valor" class="m-valor" inputmode="decimal"></td>`;

  // os botões de editar/excluir em andamento vão numa linha própria, para caberem na janela
  const linhaAcao = (c, botoes) => `<tr data-id="${c.id}" class="m-confirma"><td colspan="6" class="m-acoes">${botoes}
    <button type="button" class="texto" data-cancelar>Cancelar</button></td></tr>`;

  function linhaSalva(c) {
    if (st.editando?.id === c.id) {
      return `<tr data-id="${c.id}" class="m-editando">${campos(st.editando, c.parcela || "")}<td></td></tr>${linhaAcao(c, `
        <button type="button" data-gravar="uma">${c.tem_seguintes ? "Salvar só esta" : "Salvar compra"}</button>
        ${c.tem_seguintes ? '<button type="button" data-gravar="seguintes">Salvar esta e as próximas</button>' : ""}`)}`;
    }
    const excluindo = st.excluindo === c.id;
    const acoes = st.d.editavel && !excluindo
      ? `<button type="button" class="texto mini" data-editar aria-label="Editar ${esc(c.descricao)}">editar</button>
         <button type="button" class="perigo mini" data-excluir aria-label="Excluir ${esc(c.descricao)}">excluir</button>` : "";
    return `<tr data-id="${c.id}"><td>${dataBR(c.data)}</td><td>${esc(c.descricao)}</td><td>${marcaParcela(c.parcela)}</td>
      <td>${esc(c.categoria || "")}</td><td class="num ${c.valor_cents < 0 ? "neg" : ""}">${fmt(c.valor_cents)}</td><td class="m-acoes">${acoes}</td></tr>${excluindo ? linhaAcao(c, `
      <span class="m-pergunta">Excluir ${esc(c.descricao)}?</span>
      <button type="button" class="perigo cheio" data-apagar="uma">${c.tem_seguintes ? "Excluir só esta" : "Excluir"}</button>
      ${c.tem_seguintes ? '<button type="button" class="perigo" data-apagar="seguintes">Excluir esta e as próximas</button>' : ""}`) : ""}`;
  }

  const linhaNova = (n, i) => `<tr data-nova="${i}" class="m-nova">${campos(n)}<td class="m-acoes">
    <span data-repetida>${avisoRepetida(n)}</span>
    <button type="button" class="texto mini" data-remover aria-label="Remover esta linha" title="Remover esta linha">✕</button></td></tr>`;

  const preenchidas = () => st.novas.filter((n) => Object.values(n).some((v) => v.trim()));

  function somar() {
    const soma = preenchidas().reduce((t, n) => t + centavos(n.valor), 0);
    $("#manTotais", box).innerHTML = `Fatura lançada: <b>${fmt(st.d.total) || "—"}</b>${soma ? ` · com as novas: <b>${fmt(st.d.total + soma)}</b>` : ""}`;
    $("#manSalvar", box).disabled = !preenchidas().length;
  }

  function desenhar() {
    const d = st.d;
    const podeLancar = d.editavel;
    box.innerHTML = `
      <div class="linha-campos"><label class="campo">Fatura que vence em${navMes(d.ano, d.mes, { id: "manual" })}</label></div>
      <datalist id="manCategorias">${d.categorias.map((c) => `<option value="${esc(c)}">`).join("")}</datalist>
      <div class="tabela rolagem curta"><table class="manual">
        <thead><tr><th>Data</th><th>Descrição</th><th>Parcelas</th><th>Categoria</th><th class="num">Valor</th><th></th></tr></thead>
        <tbody>${d.compras.map(linhaSalva).join("")}${podeLancar ? st.novas.map(linhaNova).join("") : ""}
          ${!d.compras.length && !podeLancar ? '<tr><td colspan="6" class="vazio-linha">Nenhuma compra nesta fatura.</td></tr>' : ""}</tbody>
      </table></div>
      ${podeLancar ? `<div class="linha-campos"><button type="button" id="manMais">+ nova linha</button></div>
        <p class="muted">Compra parcelada: em Parcelas escreva em quantas vezes (ex.: 10) e o valor <b>de cada parcela</b>; as próximas entram sozinhas nos meses seguintes. Se já vinha sendo paga, escreva 3/10. Despesa que se repete todo mês: escreva <b>fixa</b>. Estorno leva valor negativo.</p>` : ""}
      <div class="acoes fim"><span id="manTotais" class="a-esquerda"></span><button type="button" id="manFechar">Fechar</button>
        <button type="button" class="primario" id="manSalvar" ${podeLancar ? "" : "hidden"}>Salvar compras</button></div>`;
    somar();
  }

  async function carregar(ano, mes) {
    try {
      st.d = await api(`/api/compras/manual?cartao_id=${cartaoId}${ano ? `&ano=${ano}&mes=${mes}` : ""}`);
      st.editando = st.excluindo = null;
      desenhar();
    } catch (e) { avisar(e.message, true); }
  }

  const focar = (i) => $(`tr[data-nova="${i}"] [name=data]`, box)?.focus();
  function maisUma() {
    st.novas.push(vazia());
    desenhar();
    focar(st.novas.length - 1);
  }

  let gravando = false; // Enter repetido não grava duas vezes
  async function enviar(rota, json, mensagem) {
    if (gravando) return false;
    gravando = true;
    try {
      const r = await api(rota, { json });
      aoGravar();
      avisar(mensagem(r));
      return true;
    } catch (e) {
      // "Linha N: ..." aponta a linha nova; sem isso, é a compra em edição
      const n = /^Linha (\d+)/.exec(e.message);
      erroNoCampo($(n ? `tr[data-nova="${n[1] - 1}"]` : "tr.m-editando", box), e.message,
        [[/(^|: )categoria/i, "[name=categoria]"], [/(^|: )data/i, "[name=data]"], [/descrição/i, "[name=descricao]"],
          [/(^|: )valor/i, "[name=valor]"], [/(^|: )parcelas/i, "[name=parcela]"]]);
      return false;
    }
    finally { gravando = false; }
  }

  async function salvarNovas() {
    if (!preenchidas().length) return;
    // vão todas, com as em branco: o "Linha N" do erro bate com a tela
    const ok = await enviar("/api/compras/lancar", { cartao_id: cartaoId, ano: st.d.ano, mes: st.d.mes, linhas: st.novas }, (r) => {
      const mesAno = (m) => `${NOMES_MES[m.mes - 1].slice(0, 3).toLowerCase()}/${m.ano}`;
      return `${r.novas === 1 ? "1 compra lançada" : `${r.novas} compras lançadas`}.${r.parcelas_ate ? ` Parcelas lançadas até ${mesAno(r.parcelas_ate)}.` : ""}${r.fixas_ate ? ` Despesa fixa lançada até ${mesAno(r.fixas_ate)}; os próximos meses entram sozinhos.` : ""}`;
    });
    if (!ok) return;
    st.novas.splice(0, st.novas.length, vazia());
    await carregar(st.d.ano, st.d.mes);
    focar(0);
  }

  const ehFixa = (id) => st.d.compras.find((c) => c.id === id)?.parcela === "fixa";

  async function salvarEdicao(seguintes) {
    const todas = ehFixa(st.editando.id) ? "Despesa fixa atualizada deste mês em diante." : "Parcelas atualizadas.";
    const ok = await enviar("/api/compras/editar", { ...st.editando, seguintes },
      () => (seguintes ? todas : "Compra atualizada."));
    if (ok) carregar(st.d.ano, st.d.mes);
  }

  box.addEventListener("mudames", (e) => carregar(e.detail.ano, e.detail.mes));
  box.addEventListener("input", (e) => {
    const tr = e.target.closest("tr");
    if (!tr || !e.target.name) return;
    if (tr.dataset.nova === undefined) { st.editando[e.target.name] = e.target.value; return; }
    const n = st.novas[+tr.dataset.nova];
    n[e.target.name] = e.target.value;
    $("[data-repetida]", tr).innerHTML = avisoRepetida(n);
    somar();
  });
  // ao sair da descrição de uma linha nova, a categoria da última compra igual entra no campo vazio
  box.addEventListener("focusout", async (e) => {
    if (e.target.name !== "descricao") return;
    const n = st.novas[+e.target.closest("tr")?.dataset.nova];
    if (!n || n.categoria || !n.descricao.trim()) return;
    try {
      const { categoria } = await api(`/api/compras/sugestao?descricao=${encodeURIComponent(n.descricao)}`);
      if (!categoria || n.categoria || !st.novas.includes(n)) return;
      n.categoria = categoria;
      const campo = $(`tr[data-nova="${st.novas.indexOf(n)}"] [name=categoria]`, box);
      if (campo) campo.value = categoria;
    } catch (err) { avisar(err.message, true); }
  });
  box.addEventListener("keydown", (e) => {
    if (e.key !== "Enter" || e.target.tagName !== "INPUT" || !e.target.name) return;
    e.preventDefault();
    const tr = e.target.closest("tr");
    if (tr.dataset.nova === undefined) return salvarEdicao(false);
    const i = +tr.dataset.nova;
    if (i === st.novas.length - 1) maisUma(); else focar(i + 1);
  });
  box.addEventListener("click", async (e) => {
    const b = e.target.closest("button");
    if (!b || b.closest(".nav-mes")) return;
    const tr = b.closest("tr");
    const id = +tr?.dataset.id;
    if (b.id === "manFechar") return dlg.close();
    if (b.id === "manMais") return maisUma();
    if (b.id === "manSalvar") return salvarNovas();
    if (b.matches("[data-remover]")) {
      st.novas.splice(+tr.dataset.nova, 1);
      if (!st.novas.length) st.novas.push(vazia());
      return desenhar();
    }
    if (b.matches("[data-editar]")) {
      const c = st.d.compras.find((x) => x.id === id);
      st.excluindo = null;
      st.editando = { id, data: dataBR(c.data), descricao: c.descricao, categoria: c.categoria || "", valor: numBR(c.valor_cents) };
      desenhar();
      return $("tr.m-editando [name=descricao]", box).focus();
    }
    if (b.matches("[data-excluir]")) { st.editando = null; st.excluindo = id; return desenhar(); }
    if (b.matches("[data-cancelar]")) { st.editando = st.excluindo = null; return desenhar(); }
    if (b.dataset.gravar) return salvarEdicao(b.dataset.gravar === "seguintes");
    if (b.dataset.apagar) {
      const seguintes = b.dataset.apagar === "seguintes";
      const todas = ehFixa(id) ? "Despesa fixa encerrada." : "Parcelas excluídas.";
      const ok = await enviar("/api/compras/excluir", { id, seguintes }, () => (seguintes ? todas : "Compra excluída."));
      if (ok) carregar(st.d.ano, st.d.mes);
    }
  });

  carregar();
}
