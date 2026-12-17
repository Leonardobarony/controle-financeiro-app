// Configurações > Categorias: criar, renomear, excluir. Itens do orçamento e compras dos cartões usam estes nomes.
async function painelCategorias(el) {
  const caixa = el.querySelector("#painelCategorias");
  if (!caixa) return;
  const d = await api("/api/categorias");
  caixa.innerHTML = `<h2>Categorias</h2>
    <p class="muted">Crie os temas dos seus gastos (Mercado, Lazer, Transporte…) e, no cadastro de cada item do Orçamento anual, escolha a categoria dele. As Análises e o Estilo de Vida somam por categoria. Item sem categoria aparece como “Sem categoria”.</p>
    ${d.categorias.length ? `<div class="tabela"><table><thead><tr><th>Categoria</th><th class="num">Itens</th><th class="col-acoes"></th></tr></thead><tbody>
      ${d.categorias.map((c) => `<tr data-id="${c.id}"><td><input name="nome" value="${esc(c.nome)}" maxlength="40" aria-label="Nome da categoria"></td>
        <td class="num">${c.itens ? `<span class="dica-itens" tabindex="0" title="${esc(c.lista.map((i) => `${i.nome} · ${i.grupo}${i.desativado ? " (desativado)" : ""}`).join("\n"))}">${c.itens}</span>` : 0}</td>
        <td class="col-acoes"><button type="button" class="mini" data-salvar>Renomear</button> <button type="button" class="mini perigo" data-excluir>Excluir</button></td></tr>`).join("")}
    </tbody></table></div>` : '<p class="muted">Nenhuma categoria ainda.</p>'}
    <form class="linha-campos" id="formCategoria" novalidate>
      <label class="campo">Nova categoria<input id="catNome" maxlength="40" autocomplete="off"></label>
      <button class="primario" type="submit">Criar</button>
    </form>`;
  const recarregar = () => painelCategorias(el).catch((er) => avisar(er.message, true));
  $("#formCategoria", caixa).onsubmit = async (ev) => {
    ev.preventDefault();
    try { await api("/api/categorias/salvar", { json: { nome: $("#catNome", caixa).value } }); avisar("Categoria criada."); recarregar(); }
    catch (e) { erroNoCampo(caixa, e.message, [[/nome|chamada|aparece/i, "#catNome"]]); }
  };
  caixa.querySelectorAll("tr[data-id]").forEach((tr) => {
    const id = +tr.dataset.id;
    $("[data-salvar]", tr).onclick = async () => {
      try { await api("/api/categorias/salvar", { json: { id, nome: $("[name=nome]", tr).value } }); avisar("Categoria renomeada."); recarregar(); }
      catch (e) { erroNoCampo(tr, e.message, [[/nome|chamada|aparece/i, "[name=nome]"]]); }
    };
    $("[data-excluir]", tr).onclick = async () => {
      const c = d.categorias.find((x) => x.id === id);
      if (!(await confirmar({ titulo: `Excluir a categoria “${c.nome}”?`, acao: "Excluir categoria", perigo: true,
        texto: c.itens ? `${plural(c.itens, "item fica", "itens ficam")} sem categoria.` : "Nenhum item usa esta categoria." }))) return;
      try { await api("/api/categorias/excluir", { json: { id } }); avisar("Categoria excluída."); recarregar(); }
      catch (e) { avisar(e.message, true); }
    };
  });
}
