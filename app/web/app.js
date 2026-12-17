"use strict";
// ------------------------------------------------------------ utilidades
const $ = (sel, raiz = document) => raiz.querySelector(sel);
const brl = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });
// Um formato só no app: R$ 1.234,56, negativo −R$ 1.234,56 e zero como "—".
// (campos de digitação usam numBR, com "-" comum, que o servidor entende)
const fmt = (c) => {
  if (c === null || c === undefined) return "";
  if (!c) return "—";
  return (c < 0 ? "−" : "") + brl.format(Math.abs(c) / 100).replace(/\s/g, " ");
};
// nos cartões de resumo o "R$" fica menor
const fmtKpi = (c) => fmt(c).replace(/R\$\s?/, "<small>R$</small>");
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
// "1 item" / "2 itens"
const plural = (n, um, varios) => `${n} ${n === 1 ? um : varios}`;
const FORMAS = { boleto: "Boleto", pix: "Pix", debito: "Débito" };

// Uma ação por vez: o botão que pediu fica "ocupado" até o servidor responder.
document.addEventListener("click", (e) => {
  if (e.target.closest?.('button[aria-busy="true"]')) { e.preventDefault(); e.stopImmediatePropagation(); }
}, true);

async function api(caminho, opcoes = {}) {
  const foco = document.activeElement;
  const botao = opcoes.json === undefined && !opcoes.arquivo ? null
    : foco?.closest?.("button") || foco?.form?.querySelector("[type=submit], button.primario");
  if (!botao) return pedir(caminho, opcoes);
  botao.setAttribute("aria-busy", "true");
  try { return await pedir(caminho, opcoes); } finally { botao.removeAttribute("aria-busy"); }
}

async function pedir(caminho, { json, arquivo } = {}) {
  const opc = { headers: { "X-Token": window.CF_TOKEN } };
  if (json !== undefined) {
    opc.method = "POST";
    opc.headers["Content-Type"] = "application/json";
    opc.body = JSON.stringify(json);
  } else if (arquivo) {
    opc.method = "POST";
    opc.headers["Content-Type"] = "application/octet-stream";
    opc.headers["X-Arquivo"] = encodeURIComponent(arquivo.name);
    opc.body = await arquivo.arrayBuffer();
  }
  let r;
  try { r = await fetch(caminho, opc); } catch { throw new Error("O app não respondeu. Feche e abra de novo."); }
  const dados = await r.json().catch(() => ({ erro: `Erro ${r.status}` }));
  if (r.status === 401 && dados.login && typeof USUARIO !== "undefined" && USUARIO) { sessionStorage.clear(); location.reload(); } // estava logado e a sessão acabou
  if (!r.ok) throw new Error(dados.erro || `Erro ${r.status}`);
  return dados;
}

let tempoAviso;

// Um diálogo modal deixa inerte tudo o que está fora dele: o aviso vai para dentro enquanto ele estiver aberto.
// A referência fica guardada: se um diálogo se redesenhar com o aviso dentro, ele é recolocado no próximo uso.
const AVISO = $("#aviso");
function porAviso(destino) {
  if (AVISO.parentElement === destino) return;
  const visivel = AVISO.matches(":popover-open");
  destino.append(AVISO);
  if (visivel) AVISO.showPopover();
}
document.addEventListener("close", (e) => { if (e.target.contains(AVISO)) porAviso(document.body); }, true);
// tipo: "sucesso" ou "info". Erro fica na tela até ser fechado. popover: aparece por cima dos diálogos.
function avisar(msg, erro = false, tipo = "sucesso") {
  const el = AVISO;
  el.className = `aviso ${erro ? "erro" : tipo}`;
  el.textContent = "";
  el.append(Object.assign(document.createElement("span"), { textContent: msg }));
  if (erro) el.append(Object.assign(document.createElement("button"), { type: "button", textContent: "Fechar", onclick: () => el.hidePopover() }));
  if (el.matches(":popover-open")) el.hidePopover();
  porAviso($("dialog[open]") || document.body);
  el.showPopover();
  clearTimeout(tempoAviso);
  if (!erro) tempoAviso = setTimeout(() => el.hidePopover(), Math.max(4000, msg.length * 70));  // aviso longo fica mais tempo
}

// Pergunta antes de agir. Resolve true só no botão da ação; Esc e "Cancelar" respondem false.
// O foco começa em "Cancelar": Enter sem ler não apaga nada.
function confirmar({ titulo, texto, acao, perigo = false }) {
  const dlg = $("#dlgConfirma");
  dlg.innerHTML = `<div class="dlg-corpo">
      <h2 id="cfTitulo">${esc(titulo)}</h2>
      <p id="cfTexto">${esc(texto)}</p>
      <div class="acoes fim"><button type="button" data-r="nao">Cancelar</button>
        <button type="button" data-r="sim" class="${perigo ? "perigo cheio" : "primario"}">${esc(acao)}</button></div></div>`;
  dlg.returnValue = "";
  dlg.querySelectorAll("[data-r]").forEach((b) => b.onclick = () => dlg.close(b.dataset.r));
  dlg.showModal();
  $('[data-r="nao"]', dlg).focus();
  return new Promise((ok) => dlg.addEventListener("close", () => ok(dlg.returnValue === "sim"), { once: true }));
}

async function atualizarSelo() {
  try {
    const e = await api("/api/estado");
    guardarAnos(e.anos); // importar planilha ou criar ano muda o período padrão sem reabrir o app
    const s = $("#pendentes");
    s.hidden = !e.formas_pendentes;
    s.textContent = e.formas_pendentes;
    s.title = `${plural(e.formas_pendentes, "item", "itens")} sem forma de pagamento`;
  } catch { /* sem servidor */ }
}

// ------------------------------------------------------------ páginas
const PAGINAS = {};

const emBreve = (titulo, etapa) => async (el) => {
  el.innerHTML = `<h1>${titulo}</h1><div class="painel vazio">Esta tela chega na etapa ${etapa}.</div>`;
};

// ---------- Cartões
PAGINAS.cartoes = async (el) => {
  const cartoes = await api("/api/cartoes");
  const rotulo = (c, campo) => `${campo} ${c.id ? `do cartão ${esc(c.nome)}` : "do cartão novo"}`;
  // cada cartão é um <tbody> de uma linha só; as ações ficam numa coluna presa à direita
  const linha = (c) => `
    <tbody data-id="${c.id ?? ""}"><tr${c.id ? "" : ' class="cartao-novo"'}>
      <td><input name="ativo" type="checkbox" role="switch" class="chave" aria-label="${c.id ? `Cartão ${esc(c.nome)} ativo` : "Cartão novo ativo"}" ${c.ativo !== 0 ? "checked" : ""}></td>
      <td><input name="nome" value="${esc(c.nome)}" placeholder="Nome do cartão" aria-label="${rotulo(c, "Nome")}">${c.id && c.ativo ? `<small class="uso-cartao" data-uso="${c.id}" data-limite="${c.limite_cents || 0}"></small>` : ""}</td>
      <td><input name="dia_fechamento" aria-label="${rotulo(c, "Dia de fechamento")}" type="number" min="1" max="31" value="${c.dia_fechamento ?? ""}"></td>
      <td><input name="dia_vencimento" aria-label="${rotulo(c, "Dia de vencimento")}" type="number" min="1" max="31" value="${c.dia_vencimento ?? ""}"></td>
      <td><input name="limite" aria-label="${rotulo(c, "Limite em reais")}" value="${c.limite_cents ? (c.limite_cents / 100).toLocaleString("pt-BR", { minimumFractionDigits: 2 }) : ""}" placeholder="digite" title="Limite do cartão, em reais"></td>
      <td class="col-acoes"><div class="botoes-cartao"><button data-salvar disabled>${c.id ? "Salvar" : "Cadastrar cartão"}</button>${c.id ? `
        <button data-importar="${c.id}" data-nome="${esc(c.nome)}" title="Importar o arquivo da fatura ou digitar as compras">Lançar fatura</button>
        <button type="button" class="mais" popovertarget="menuCartao${c.id}" style="anchor-name: --cartao${c.id}" aria-label="Mais ações do cartão ${esc(c.nome)}" title="Mais ações">⋯</button>
        <div id="menuCartao${c.id}" class="menu-cartao" popover style="position-anchor: --cartao${c.id}">
          <button class="perigo" data-excluir="${c.id}" popovertarget="menuCartao${c.id}" popovertargetaction="hide" aria-label="Excluir o cartão ${esc(c.nome)}">Excluir cartão</button>
        </div>` : ""}</div></td>
    </tr></tbody>`;
  el.innerHTML = `<h1>Cartões</h1>
    <p class="sub">Os cartões entram no orçamento e na sobra do mês. Dia de fechamento e vencimento definem o mês da fatura.</p>
    <div class="tabela cartoes"><table>
      <thead><tr><th>Ativo</th><th>Nome</th><th title="Dia de fechamento">Fech.</th><th title="Dia de vencimento">Venc.</th><th title="Limite em reais">Limite</th><th class="col-acoes">Ações</th></tr></thead>
      ${cartoes.map(linha).join("")}${linha({ nome: "", ativo: 1 })}
    </table></div>
    <p class="muted">A última linha em branco serve para cadastrar um cartão novo. As faturas vêm do arquivo do banco
      (ou das compras digitadas) em Lançar fatura. Para só esconder um cartão sem perder o histórico, desligue "Ativo" e salve, em vez de excluir.</p>`;
  // fatura sugerida (a próxima em aberto) e quanto ela usa do limite; chega depois da tela
  el.querySelectorAll("[data-uso]").forEach(async (alvo) => {
    try {
      const f = await api(`/api/compras/manual?cartao_id=${alvo.dataset.uso}`);
      const total = f.compras.reduce((t, c) => t + c.valor_cents, 0), limite = +alvo.dataset.limite;
      alvo.textContent = `Fatura de ${NOMES_MES[f.mes - 1].slice(0, 3).toLowerCase()}/${f.ano}: ${total ? fmt(total) : "sem compras"}`
        + (limite && total ? ` · ${Math.round(total * 100 / limite)}% do limite` : "");
    } catch { /* a linha continua sem o resumo */ }
  });
  // "Salvar" só vale (e só fica dourado) na linha que mudou
  const campos = (tb) => [...tb.querySelectorAll("input[name]")];
  const mudou = (tb) => campos(tb).some((i) => (i.type === "checkbox" ? i.checked !== i.defaultChecked : i.value !== i.defaultValue));
  const marcar = (tb) => {
    const b = $("[data-salvar]", tb), sim = mudou(tb);
    b.disabled = !sim;
    b.classList.toggle("primario", sim);
  };
  el.oninput = el.onchange = (ev) => { const tb = ev.target.closest("tbody[data-id]"); if (tb) marcar(tb); };
  el.addEventListener("click", async (ev) => {
    if (ev.target.matches("[data-importar]")) return abrirImportacao(+ev.target.dataset.importar, ev.target.dataset.nome);
    if (ev.target.matches("[data-excluir]")) return confirmarExclusaoCartao(+ev.target.dataset.excluir);
    if (!ev.target.matches("[data-salvar]")) return;
    const cartao = ev.target.closest("tbody");
    const v = (n) => cartao.querySelector(`[name=${n}]`);
    try {
      await api("/api/cartoes/salvar", { json: {
        id: cartao.dataset.id || null, nome: v("nome").value, dia_fechamento: v("dia_fechamento").value,
        dia_vencimento: v("dia_vencimento").value, ativo: v("ativo").checked, limite: v("limite").value } });
      // redesenha sem perder o que foi digitado nas outras linhas
      const outras = [...el.querySelectorAll("tbody[data-id]")].filter((tb) => tb !== cartao && mudou(tb))
        .map((tb) => [tb.dataset.id, campos(tb).map((i) => [i.name, i.type === "checkbox" ? i.checked : i.value])]);
      await abrir();
      for (const [id, valores] of outras) {
        const tb = document.querySelector(`#conteudo tbody[data-id="${id}"]`);
        if (!tb) continue;
        for (const [nome, v] of valores) { const i = tb.querySelector(`[name=${nome}]`); if (i.type === "checkbox") i.checked = v; else i.value = v; }
        tb.dispatchEvent(new Event("input", { bubbles: true }));
      }
      avisar("Cartão salvo.");
    } catch (e) {
      erroNoCampo(cartao, e.message, [[/nome|chamado/i, "[name=nome]"], [/fechamento/i, "[name=dia_fechamento]"],
        [/vencimento/i, "[name=dia_vencimento]"], [/limite/i, "[name=limite]"]]);
    }
  });
};

async function confirmarExclusaoCartao(id) {
  const dlg = $("#dlgGlobal");
  let u;
  try { u = await api(`/api/cartoes/uso?id=${id}`); } catch (e) { return avisar(e.message, true); }
  const n = (q, um, varios) => `${q} ${q === 1 ? um : varios}`;
  dlg.innerHTML = `<div class="dlg-corpo">
    <h2>Excluir o cartão ${esc(u.nome)}?</h2>
    ${u.itens.length
      ? `<p>Ainda não dá para excluir: estes itens do orçamento usam este cartão.</p>
         <ul class="lista">${u.itens.map((i) => `<li>${esc(i)}</li>`).join("")}</ul>
         <p>Troque a forma de pagamento deles no <a href="#orcamento" data-ir>Orçamento</a> e volte aqui.</p>`
      : `<p>Serão apagados o cartão, ${n(u.faturas, "fatura", "faturas")} e ${n(u.compras, "compra", "compras")}. Não dá para desfazer pela tela (o app guarda um backup antes).</p>
         <p class="muted">Para só esconder o cartão e manter o histórico, cancele, desligue "Ativo" e salve.</p>`}
    <div class="acoes fim"><button id="excCancelar">${u.itens.length ? "Fechar" : "Cancelar"}</button>
      ${u.itens.length ? "" : '<button class="perigo cheio" id="excOk">Excluir cartão</button>'}</div></div>`;
  dlg.showModal();
  $("#excCancelar", dlg).onclick = () => dlg.close();
  const ir = $("[data-ir]", dlg);
  if (ir) ir.onclick = () => dlg.close();
  const ok = $("#excOk", dlg);
  if (ok) ok.onclick = async () => {
    ok.disabled = true;
    try {
      await api("/api/cartoes/excluir", { json: { id } });
      RASCUNHOS.delete(id); // o número do cartão pode ser reaproveitado por um novo
      dlg.close();
      avisar("Cartão excluído.");
      abrir();
    } catch (e) { ok.disabled = false; avisar(e.message, true); }
  };
}

// ---------- Importar planilha + revisão
function relatorioHTML(r, quando) {
  if (!r) return "";
  const lista = (titulo, xs, aberto = false) => xs && xs.length
    ? `<details ${aberto ? "open" : ""}><summary>${titulo} (${xs.length})</summary><ul class="lista">${xs.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></details>` : "";
  const grupos = Object.entries(r.resumo || {}).map(([g, v]) =>
    `<div class="kpi"><div class="rot">${esc({ receitas: "Receitas", essencial: "Essencial", estilo_vida: "Estilo de Vida", investimentos: "Investimentos" }[g])} · ${plural(v.itens, "item", "itens")}</div><div class="val">${fmtKpi(v.total_ano_cents)}</div><div class="det">total em ${r.ano}</div></div>`).join("");
  return `<div class="painel">
    <b>Última importação:</b> ${esc(r.arquivo)} · orçamento ${r.ano} <span class="muted">(${quando ? quandoBR(quando.replace(" ", "T")) : ""})</span>
    <div class="cartoes-resumo respiro-topo">${grupos}</div>
    <p>${plural(r.criados.length, "item novo", "itens novos")}, ${plural(r.atualizados.length, "atualizado", "atualizados")}.</p>
    ${lista("Fórmulas convertidas", r.formulas, true)}
    ${lista("Vencimentos e parcelas lidos da aba semanal", r.vencimentos)}
    ${lista("Itens sem dia de vencimento", r.sem_vencimento)}
    ${lista("Linhas de cartão da aba semanal", r.cartoes_semanal, true)}
    ${lista("Linhas da aba semanal sem item correspondente", r.nao_encontrados, true)}
    ${lista("Diferenças entre a aba semanal e o orçamento", r.diferencas, true)}
    ${lista("Avisos", r.avisos, true)}
  </div>`;
}

// Cada importação guarda uma cópia do banco de antes; Desfazer volta o banco inteiro para ela.
function recentesHTML(lista) {
  if (!lista.length) return "";
  const linha = (r) => `<tr>
      <td>${quandoBR(r.feito_em)}</td><td>${esc(r.arquivo)}</td><td>${r.ano}</td>
      <td>${r.desfeita ? '<span class="etiqueta sug">desfeita</span>' : ""}</td>
      <td>${r.pode_desfazer ? `<button data-voltar="desfazer" data-id="${esc(r.id)}">Desfazer</button>` : ""}
        ${r.pode_refazer ? `<button data-voltar="refazer" data-id="${esc(r.id)}">Refazer</button>` : ""}</td></tr>`;
  return `<h2>Importações recentes</h2>
    <p class="muted">Desfazer volta o app ao estado de antes da importação. Ficam guardadas as 5 últimas.</p>
    <div class="tabela"><table>
      <thead><tr><th>Importada em</th><th>Arquivo</th><th>Orçamento</th><th></th><th></th></tr></thead>
      <tbody>${lista.map(linha).join("")}</tbody>
    </table></div>`;
}

async function voltarImportacao(acao, r) {
  const desfazer = acao === "desfazer";
  const ok = await confirmar(desfazer ? {
    titulo: "Desfazer a importação?", acao: "Desfazer importação", perigo: true,
    texto: `O app volta ao estado de ${quandoBR(r.feito_em)}, antes de importar "${r.arquivo}".\n\n` +
      "Orçamento, Controle Semanal, cartões, faturas e compras voltam juntos. QUALQUER alteração feita depois da importação também será desfeita.",
  } : {
    titulo: "Refazer a importação?", acao: "Refazer importação", perigo: true,
    texto: `O app volta ao estado de ${quandoBR(r.desfeita_em)}, antes de você desfazer "${r.arquivo}".\n\nAlterações feitas depois disso serão perdidas.`,
  });
  if (!ok) return;
  try {
    await api(`/api/importacoes/${acao}`, { json: { id: r.id } });
    await atualizarAnoMin();
    avisar(`${acao === "desfazer" ? "Importação desfeita" : "Importação refeita"}. As faturas voltaram junto.`);
    abrir();
  } catch (e) { avisar(e.message, true); }
}

// importar, desfazer e refazer podem mudar o primeiro ano do orçamento
// Prévia da importação de planilha: o ano de destino, o que muda e os alertas, antes de gravar.
function previaHTML(pv) {
  const ano = pv.ano;
  const situacao = pv.ano_existe
    ? `Já existe um orçamento de ${ano}: os itens dele vão ser atualizados.`
    : `Vai criar o orçamento de ${ano}.`;
  const diverge = pv.divergente.length
    ? `<div class="painel perigo"><b>Atenção:</b> a aba (“${esc(pv.aba)}”) e o título dizem ${esc(pv.divergente.join(" e "))}, mas os meses da planilha são de ${ano}.
        Os dados vão para <b>${ano}</b>${pv.ano_existe ? ` e vão substituir o orçamento de ${ano}` : ""}. Para fazer outro ano, cancele,
        crie o ano em Orçamento anual (botão de criar o ano seguinte), exporte de novo e importe essa planilha.</div>` : "";
  const bloqueios = pv.bloqueios.length
    ? `<div class="painel perigo"><b>Corrija antes de importar:</b><ul class="lista">${pv.bloqueios.map((b) => `<li>${esc(b)}</li>`).join("")}</ul></div>` : "";
  const alertas = pv.alertas.length
    ? `<div class="painel alerta"><b>Alertas</b><ul class="lista">${pv.alertas.map((b) => `<li>${esc(b)}</li>`).join("")}</ul></div>` : "";
  const linhas = pv.grupos.map((g) => `<tr><td>${esc(g.nome)}</td>
      <td class="num">${g.novos}</td><td class="num">${g.alterados}</td><td class="num">${g.iguais}</td><td class="num">${g.so_no_app}</td>
      <td class="num">${fmt(g.antes_cents)}</td><td class="num">${fmt(g.depois_cents)}</td></tr>`).join("");
  const lista = pv.alteracoes.length
    ? `<details><summary>Lista de alterações (${pv.alteracoes.length})</summary><ul class="lista">${pv.alteracoes.map((a) =>
        `<li><b>${esc(a.item)}</b> (${esc(a.grupo)}), ${a.tipo === "novo" ? "novo" : "alterado"}: ${esc(a.detalhe)}</li>`).join("")}</ul></details>`
    : "<p class=\"muted\">Nenhum item muda.</p>";
  return `<div class="painel">
    <h2>Esta planilha vai carregar o orçamento de ${ano}</h2>
    <p>${situacao}</p>
    ${diverge}${bloqueios}${alertas}
    <div class="tabela"><table>
      <thead><tr><th>Grupo</th><th class="num">Novos</th><th class="num">Alterados</th><th class="num">Sem mudança</th><th class="num">Só no app</th>
        <th class="num">Total de ${ano} antes</th><th class="num">Total de ${ano} depois</th></tr></thead>
      <tbody>${linhas}</tbody>
      <tfoot><tr><td colspan="5"><b>Sobra do ano</b></td><td class="num"><b>${fmt(pv.sobra_antes_cents)}</b></td><td class="num"><b>${fmt(pv.sobra_depois_cents)}</b></td></tr></tfoot>
    </table></div>
    ${lista}
    <p class="muted">Só o ano ${ano} é alterado. Depois de importar, dá para desfazer em “Importações recentes”.</p>
    <div class="acoes fim">
      <button id="btCancelarPrevia">Cancelar</button>
      ${pv.bloqueios.length ? "" : `<button class="primario" id="btConfirmarPrevia">${pv.divergente.length ? `Confirmar e gravar em ${ano}` : "Confirmar importação"}</button>`}
    </div>
  </div>`;
}

async function atualizarAnoMin() {
  const { anos } = await api("/api/estado");
  ANO_MIN = anos.length ? Math.min(...anos) : null;
}

function opcoesForma(cartoes, forma, cartaoId) {
  const atual = forma === "cartao" ? `cartao:${cartaoId}` : forma || "";
  const ops = [["", "— escolher —"], ...Object.entries(FORMAS), ...cartoes.map((c) => [`cartao:${c.id}`, `Cartão: ${c.nome}`])];
  return ops.map(([v, t]) => `<option value="${v}" ${v === atual ? "selected" : ""}>${esc(t)}</option>`).join("");
}

function parcelaTexto(p) {
  if (p.valor_cents !== null && p.valor_cents !== undefined) return fmt(p.valor_cents);
  if (p.percentual_bp !== null && p.percentual_bp !== undefined) return `${(p.percentual_bp / 100).toLocaleString("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 })}%`;
  return "restante";
}

function vencimentoTexto(it) {
  if (it.parcelas && it.parcelas.length > 1) {
    return it.parcelas.map((p) => `${parcelaTexto(p)} dia ${p.dia}`).join(" + ");
  }
  return it.dia_vencimento ? `dia ${it.dia_vencimento}` : `<span class="muted">—</span>`;
}

PAGINAS.importar = async (el) => {
  const [rv, recentes] = await Promise.all([api("/api/revisao"), api("/api/importacoes").catch(() => [])]);
  const semCartao = !rv.cartoes.length;
  // um só botão dourado: salvar a revisão enquanto há sugestão por salvar; senão, importar
  const aRevisar = rv.itens.some((it) => it.grupo !== "receitas" && !it.forma_pagamento);
  let grupoAtual = null;
  const linhas = rv.itens.map((it) => {
    let cab = "";
    if (it.grupo !== grupoAtual) {
      grupoAtual = it.grupo;
      cab = `<tr class="grupo"><td colspan="5">${esc(it.grupo_nome)}</td></tr>`;
    }
    if (it.grupo === "receitas") {
      return cab + `<tr><td>${esc(it.nome)}</td><td>${vencimentoTexto(it)}</td><td class="num">${fmt(it.total_ano_cents)}</td><td class="muted">recebimento (não se aplica)</td><td></td></tr>`;
    }
    const salvo = !!it.forma_pagamento;
    const forma = salvo ? it.forma_pagamento : it.sugestao_forma;
    const cartao = salvo ? it.cartao_id : it.sugestao_cartao_id;
    return cab + `<tr data-id="${it.id}" data-salvo="${salvo ? 1 : 0}">
      <td>${esc(it.nome)}</td><td>${vencimentoTexto(it)}</td><td class="num">${fmt(it.total_ano_cents)}</td>
      <td><select name="forma" aria-label="Forma de pagamento de ${esc(it.nome)}">${opcoesForma(rv.cartoes, forma, cartao)}</select></td>
      <td>${salvo ? '<span class="etiqueta ok">salvo</span>' : '<span class="etiqueta sug">sugestão</span>'}</td></tr>`;
  }).join("");

  el.innerHTML = `<h1>Importar planilha</h1>
    <p class="sub">Lê as abas Orçamento_AAAA e Controle Semanal (planilha original) ou o modelo padrão de <a href="#exportar">Exportar planilha</a> (com cartões e formas de pagamento). Pode importar de novo: itens já existentes são atualizados, não duplicados; as formas de pagamento salvas só mudam se a planilha trouxer outra.</p>
    ${semCartao ? '<div class="painel">Cadastre os cartões antes (menu <a href="#cartoes">Cartões</a>) para poder escolhê-los como forma de pagamento.</div>' : ""}
    <div class="painel acoes">
      <input type="file" id="arq" aria-label="Arquivo da planilha" accept=".xlsx,.xlsm">
      <button class="${aRevisar ? "" : "primario"}" id="btImportar">Importar</button>
    </div>
    <div id="previaImp" hidden></div>
    ${recentesHTML(recentes)}
    ${relatorioHTML(rv.relatorio, rv.importado_em)}
    ${rv.itens.length ? `
      <h2>Revisão: forma de pagamento de cada item</h2>
      <p class="muted">Itens pagos no cartão entram no ORÇADO desse cartão e não viram conta separada no Controle Semanal.
        As linhas marcadas como <span class="etiqueta sug">sugestão</span> ainda não foram salvas.</p>
      <div class="acoes"><button class="${aRevisar ? "primario" : ""}" id="btSalvar">Salvar formas de pagamento</button></div>
      <div class="tabela"><table>
        <thead><tr><th>Item</th><th>Vencimento</th><th class="num">Total no ano</th><th>Forma de pagamento</th><th></th></tr></thead>
        <tbody>${linhas}</tbody>
      </table></div>` : ""}`;

  el.querySelectorAll("[data-voltar]").forEach((b) => {
    b.onclick = () => voltarImportacao(b.dataset.voltar, recentes.find((r) => r.id === b.dataset.id));
  });
  const gravar = async (f) => {
    try {
      const r = await api("/api/importar/planilha", { arquivo: f });
      await atualizarAnoMin();
      avisar(r.sem_desfazer || `Planilha importada em ${r.ano}.`, !!r.sem_desfazer);
      abrir();
    } catch (e) { avisar(e.message, true); }
  };
  // Importar só lê a planilha e mostra a prévia; quem grava é o botão Confirmar.
  $("#btImportar", el).onclick = async () => {
    const f = $("#arq", el).files[0];
    if (!f) return erroNoCampo(el, "Escolha o arquivo .xlsx.", [[/./, "#arq"]]);
    try {
      const pv = await api("/api/importar/planilha/previa", { arquivo: f });
      const caixa = $("#previaImp", el);
      caixa.innerHTML = previaHTML(pv);
      caixa.hidden = false;
      caixa.scrollIntoView({ block: "nearest" });
      $("#btCancelarPrevia", caixa).onclick = () => { caixa.hidden = true; caixa.innerHTML = ""; };
      const ok = $("#btConfirmarPrevia", caixa);
      if (ok) ok.onclick = () => { ok.disabled = true; gravar(f); };
    } catch (e) { avisar(e.message, true); }
  };
  const bt = $("#btSalvar", el);
  if (bt) bt.onclick = async () => {
    const itens = [...el.querySelectorAll("tr[data-id]")].map((tr) => {
      const v = tr.querySelector("select").value;
      return v.startsWith("cartao:") ? { id: +tr.dataset.id, forma: "cartao", cartao_id: +v.slice(7) }
                                     : { id: +tr.dataset.id, forma: v || null, cartao_id: null };
    });
    try {
      const r = await api("/api/revisao/salvar", { json: { itens } });
      avisar(`${plural(r.salvos, "item salvo", "itens salvos")}.`);
      abrir();
    } catch (e) {
      // o item citado na mensagem; sem nome, o primeiro que está sem escolha
      const linhas = [...el.querySelectorAll("tr[data-id]")];
      const citado = linhas.find((tr) => e.message.includes(`"${tr.cells[0].textContent}"`)) || linhas.find((tr) => !tr.querySelector("select").value);
      erroNoCampo(el, e.message, [[/./, citado?.querySelector("select")]]);
    }
  };
};

// ------------------------------------------------------------ navegação
async function abrir() {
  if (!(await window.CF_SESSAO)) return; // sem entrar, só a tela de entrada
  if (window.CF_PRONTO) await window.CF_PRONTO;
  const pag = (location.hash || "#inicio").slice(1).split(/[/?]/)[0];
  document.querySelectorAll("#menu a").forEach((a) => {
    const aqui = a.dataset.pag === pag;
    a.classList.toggle("ativo", aqui);
    if (aqui) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
    if (aqui) document.title = `${[...a.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join("").trim()} · Controle Financeiro`;
  });
  const antigo = $("#conteudo");
  const el = antigo.cloneNode(false); // descarta listeners da página anterior
  porAviso(document.body); // se o aviso estiver num diálogo da tela anterior, não vai embora junto
  antigo.replaceWith(el);
  el.dataset.pag = PAGINAS[pag] ? pag : "inicio";
  el.tabIndex = -1;
  // só quando muda de tela: trocar o mês na mesma tela não pode tirar o foco do seletor
  if (antigo.dataset.pag && antigo.dataset.pag !== el.dataset.pag) el.focus({ preventScroll: true });
  el.innerHTML = '<div class="esqueleto" aria-label="Carregando"><i></i><i></i><i></i><i></i><i></i></div>';
  try {
    await (PAGINAS[pag] || PAGINAS.inicio)(el);
  } catch (e) {
    el.innerHTML = `<div class="painel vazio erro-carga">Não consegui carregar: ${esc(e.message)}
      <div class="acoes"><button type="button" id="btTentar">Tentar de novo</button></div></div>`;
    $("#btTentar", el).onclick = abrir;
  }
  atualizarSelo();
}
window.addEventListener("hashchange", abrir);
$("#pular").onclick = () => $("#conteudo").focus();

// ------------------------------------------------------------ atalhos de teclado
// Alt+1…5 troca de tela; Ctrl+←/→ volta ou avança o mês (ou ano). Ctrl+N e Ctrl+S ficam no Orçamento.
const TELAS_ATALHO = ["inicio", "orcamento", "semanal", "estilo", "analises"];
document.addEventListener("keydown", (e) => {
  if (document.querySelector("dialog[open]")) return;
  if (e.altKey && !e.ctrlKey && TELAS_ATALHO[+e.key - 1]) {
    e.preventDefault();
    location.hash = `#${TELAS_ATALHO[+e.key - 1]}`;
  }
  // dentro de um campo, Ctrl+seta continua pulando palavras
  if (e.ctrlKey && !e.altKey && (e.key === "ArrowLeft" || e.key === "ArrowRight") && !e.target.closest("input,select,textarea")) {
    const b = document.querySelector(`#conteudo .nav-mes [data-passo="${e.key === "ArrowLeft" ? -1 : 1}"]`);
    if (b) { e.preventDefault(); b.click(); }
  }
});
window.addEventListener("DOMContentLoaded", abrir); // depois de carregar os scripts das telas
