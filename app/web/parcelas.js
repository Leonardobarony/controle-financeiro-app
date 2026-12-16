"use strict";
// Parcelas: o que já está comprometido nas próximas faturas (só consulta).

// o cartão escolhido vale enquanto o app estiver aberto, como os filtros das Análises
let CARTAO_PARCELAS = "";

PAGINAS.parcelas = async (el) => {
  let d = await api(`/api/parcelas?cartao=${CARTAO_PARCELAS}`);
  // o cartão filtrado pode não ter mais nada a vencer (fatura paga): volta para todos
  if (CARTAO_PARCELAS && !d.cartoes.some((c) => String(c.id) === CARTAO_PARCELAS)) {
    CARTAO_PARCELAS = "";
    d = await api("/api/parcelas");
  }
  const mesAno = (ano, mes) => `${NOMES_MES[mes - 1].slice(0, 3).toLowerCase()}/${ano}`;
  const cabecalho = `<div class="cabecalho"><div><h1>Parcelas</h1><p class="sub">O que já está comprometido nas faturas do mês atual em diante. Fatura marcada como paga não entra.</p></div></div>
    ${d.cartoes.length ? `<div class="filtros-an">
      <label>Cartão <select id="parCartao"><option value="">Todos</option>${d.cartoes.map((c) => `<option value="${c.id}" ${String(c.id) === CARTAO_PARCELAS ? "selected" : ""}>${esc(c.nome)}</option>`).join("")}</select></label>
      <button type="button" id="parLimpar">Limpar filtros</button></div>` : ""}`;
  const filtrar = async (cartao) => {
    CARTAO_PARCELAS = cartao;
    try { await PAGINAS.parcelas(el); } catch (e) { avisar(e.message, true); }
  };
  // propriedades, não addEventListener: a tela se redesenha no mesmo elemento
  el.onchange = (e) => { if (e.target.id === "parCartao") filtrar(e.target.value); };
  el.onclick = (e) => { if (e.target.id === "parLimpar") filtrar(""); };
  if (!d.compras.length) {
    el.innerHTML = `${cabecalho}<div class="painel vazio">Nenhuma parcela a vencer. Elas aparecem quando você lança uma compra parcelada na fatura de um cartão. <a href="#cartoes">Ir para Cartões</a></div>`;
    return;
  }
  const linhaMes = (rotulo, campo, classe = "") => `<tr class="${classe}"><th>${rotulo}</th>${d.meses.map((m) => `<td class="num">${fmt(m[campo])}</td>`).join("")}</tr>`;
  el.innerHTML = `${cabecalho}
    <h2>Comprometido por mês</h2>
    <div class="tabela" style="overflow-x:auto"><table>
      <thead><tr><th></th>${d.meses.map((m) => `<th class="num">${mesAno(m.ano, m.mes)}</th>`).join("")}</tr></thead>
      <tbody>${linhaMes("Parcelas", "parcelas")}${linhaMes("Despesas fixas", "fixas")}${linhaMes("Total", "total", "grupo")}</tbody>
    </table></div>
    <h2>Parcelamentos</h2>
    <div class="tabela"><table>
      <thead><tr><th>Compra</th><th>Cartão</th><th>Parcela</th><th class="num">Valor</th><th class="num">Falta pagar</th><th>Termina em</th></tr></thead>
      <tbody>${d.compras.map((c) => `<tr><td>${esc(c.descricao)}${c.incompleta ? ' <span class="etiqueta sug" title="Há parcelas que ainda não foram lançadas nas faturas: o valor que falta é maior.">incompleta</span>' : ""}</td>
        <td>${esc(c.cartao)}</td><td>${c.atual} de ${c.de}</td><td class="num">${fmt(c.valor_cents)}</td><td class="num">${fmt(c.falta_cents)}</td><td>${mesAno(c.ano_fim, c.mes_fim)}</td></tr>`).join("")}</tbody>
    </table></div>`;
};
