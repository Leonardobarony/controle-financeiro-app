"use strict";
// Tela Exportar planilha: modelo padrão de orçamento (vazio ou com o orçamento atual) e Ajuda.
PAGINAS.exportar = async (el) => {
  const p = mesPadrao();
  el.innerHTML = `<h1>Exportar planilha</h1>
    <p class="sub">Gera uma planilha .xlsx no formato padrão do app. Preencha no Excel e importe em <a href="#importar">Importar planilha</a>.</p>
    <div class="painel">
      <div class="linha-campos"><label class="campo">Ano do orçamento${navMes(p.ano, 1, { id: "expAno", soAno: true })}</label></div>
      <div class="cartoes-resumo respiro-topo">
        <div class="kpi"><div class="rot">Para quem vai começar do zero</div>
          <p>Modelo vazio, com as seções, os meses, a aba de cartões e as listas para escolher.</p>
          <button id="btVazio"></button></div>
        <div class="kpi"><div class="rot">Para editar o seu orçamento no Excel</div>
          <p>O orçamento do ano já preenchido (itens, valores, vencimentos, parcelas, formas de pagamento e cartões).</p>
          <button class="primario" id="btMeu"></button>
          <p id="dicaMeu" class="muted" hidden></p></div>
      </div>
      <p id="resExp" class="muted"></p>
    </div>
    <div class="painel"><h2>O que tem na planilha</h2><ul class="lista">
      <li><b>Leia-me</b>: como preencher, com exemplos.</li>
      <li><b>Cartões</b>: nome, dia de fechamento, dia de vencimento, fonte (Organizze ou Importação) e limite.</li>
      <li><b>Orçamento_AAAA</b>: seções RECEITAS, ESSENCIAL, ESTILO DE VIDA e INVESTIMENTOS; Jan a Dez (com o ano, ex.: jan/2027); e depois de Dez:
        Dia de vencimento, Parcelas no mês (ex.: <code>5: 650; 20: restante</code> ou <code>5: 50%; 20: restante</code>), Forma de pagamento,
        Cartão, Forma de recebimento, Aparece no Controle Semanal (Sim/Não), Início e Fim (ex.: 03/2027).</li>
      <li>Importar de novo não duplica: item com o mesmo nome no mesmo grupo é atualizado. Célula vazia nas colunas extras não muda nada.</li>
    </ul></div>`;
  let ano = p.ano;
  let existentes = [];
  try { existentes = (await api("/api/estado")).anos || []; } catch { /* sem servidor */ }
  // Os botões dizem o ano; sem orçamento nesse ano, exportar daria uma planilha vazia.
  const rotular = () => {
    const existe = existentes.includes(ano);
    $("#btVazio", el).textContent = `Baixar modelo vazio de ${ano}`;
    $("#btMeu", el).textContent = `Exportar meu orçamento de ${ano}`;
    $("#btMeu", el).disabled = !existe;
    const dica = $("#dicaMeu", el);
    dica.hidden = existe;
    dica.innerHTML = existe ? "" : `${ano} ainda não existe. Crie em <a href="#orcamento?ano=${ano - 1}">Orçamento anual</a> (botão “Criar ${ano}”, a partir de ${ano - 1}).`;
  };
  rotular();
  el.addEventListener("mudames", (e) => { if (e.detail.id === "expAno") { ano = e.detail.ano; rotular(); } });
  const gerar = async (vazio) => {
    try {
      const r = await api("/api/exportar_modelo", { json: { ano, vazio } });
      $("#resExp", el).innerHTML = `Salvo em <code>${esc(r.arquivo)}</code> <button class="mini" id="btPasta">abrir pasta</button>`;
      $("#btPasta", el).onclick = () => api("/api/abrir_pasta", { json: { qual: "exportacao" } });
      avisar("Planilha gerada.");
    } catch (e) { avisar(e.message, true); }
  };
  $("#btVazio", el).onclick = () => gerar(true);
  $("#btMeu", el).onclick = () => gerar(false);
};

PAGINAS.ajuda = async (el) => {
  el.innerHTML = `<iframe src="/guia.html" title="Como usar o Controle Financeiro" class="guia-frame"></iframe>`;
};
