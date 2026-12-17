"use strict";
// Assistente de lançamentos: prompt pronto (com o cartão e as categorias do app) para colar no agente de IA.
PAGINAS.prompt = async (el) => {
  const cartoes = (await api("/api/cartoes")).filter((c) => c.ativo);
  if (!cartoes.length) {
    el.innerHTML = `<h1>Assistente de lançamentos</h1>
      <p class="sub">Cadastre um cartão em <a href="#cartoes">Cartões</a> para gerar o texto do assistente.</p>`;
    return;
  }
  el.innerHTML = `<h1>Assistente de lançamentos</h1>
    <p class="sub">Um texto pronto para colar no seu assistente de IA (Claude, ChatGPT…). Ele transforma prints e cupons das suas compras numa planilha que você importa aqui, sem digitar.</p>
    <div class="painel">
      <ol class="passos">
        <li>Escolha o cartão e clique em <b>Copiar texto</b>.</li>
        <li>Cole no seu assistente, no começo de uma conversa nova, e mande as compras (prints, cupons ou texto).</li>
        <li>Peça <b>EXPORTAR PLANILHA</b> e importe o arquivo em <a href="#cartoes">Cartões</a> &gt; <i>Lançar fatura</i> &gt; <i>Importar arquivo</i>.</li>
      </ol>
      <div class="linha-campos">
        <label class="campo">Cartão<select id="pmtCartao">${cartoes.map((c) => `<option value="${c.id}">${esc(c.nome)}</option>`).join("")}</select></label>
        <button class="primario" id="pmtCopiar" type="button">Copiar texto</button>
        <button id="pmtModelo" type="button">Baixar modelo de Excel do cartão</button>
      </div>
      <p id="pmtAviso" class="neg" hidden>As categorias mudaram desde a última cópia. Copie o texto de novo e cole no seu assistente.</p>
      <p class="muted" id="pmtInfo"></p>
      <textarea id="pmtTexto" readonly rows="18" class="larg-g" aria-label="Texto do assistente"></textarea>
      <p class="muted">As categorias vêm de <a href="#config">Configurações</a>. Crie ou renomeie lá e volte aqui: o texto já sai atualizado. A planilha só é aceita com categorias cadastradas.</p>
    </div>`;
  const sel = $("#pmtCartao", el);
  let atual = null;
  async function carregar() {
    try {
      atual = await api(`/api/prompt?cartao_id=${sel.value}`);
      $("#pmtTexto", el).value = atual.texto;
      $("#pmtAviso", el).hidden = !atual.mudou;
      $("#pmtInfo", el).textContent = `${plural(atual.categorias.length, "categoria", "categorias")} no texto.`;
    } catch (e) { falhaDeQuadro($("#pmtInfo", el), e.message, carregar); }
  }
  sel.onchange = carregar;
  await carregar();
  $("#pmtCopiar", el).onclick = async () => {
    if (!atual) return;
    try {
      await navigator.clipboard.writeText(atual.texto);
    } catch {
      $("#pmtTexto", el).select();  // sem permissão da área de transferência: o texto fica selecionado
      avisar("Selecionei o texto: use Ctrl+C.", true);
      return;
    }
    await api("/api/prompt/copiado", { json: {} }).catch(() => {});
    $("#pmtAviso", el).hidden = true;
    avisar("Texto copiado.");
  };
  $("#pmtModelo", el).onclick = async () => {
    try {
      const r = await api("/api/fatura_modelo/baixar", { json: { cartao_id: +sel.value } });
      avisar(`Modelo salvo em ${r.arquivo}`);
    } catch (e) { avisar(e.message, true); }
  };
};
