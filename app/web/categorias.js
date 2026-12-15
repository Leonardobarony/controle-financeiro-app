// Configurações > Categorias: criar, renomear, excluir e ligar os itens do orçamento a elas.
async function painelCategorias(el) {
  const caixa = el.querySelector("#painelCategorias");
  if (!caixa) return;
  const d = await api("/api/categorias");
  caixa.innerHTML = `<h2>Categorias</h2>
    <p class="muted">Crie os temas dos seus gastos (Mercado, Lazer, Transporte…) e, no cadastro de cada item do Orçamento anual, escolha a categoria dele. As Análises e o Estilo de Vida somam por categoria. Item sem categoria aparece como “Sem categoria”.</p>
    ${d.categorias.length ? `<div class="tabela"><table><thead><tr><th>Categoria</th><th class="num">Itens</th><th class="col-acoes"></th></tr></thead><tbody>
      ${d.categorias.map((c) => `<tr data-id="${c.id}"><td><input name="nome" value="${esc(c.nome)}" maxlength="40" aria-label="Nome da categoria"></td>
        <td class="num">${c.itens}</td>
        <td class="col-acoes"><button type="button" class="mini" data-salvar>Renomear</button> <button type="button" class="mini perigo" data-excluir>Excluir</button></td></tr>`).join("")}
    </tbody></table></div>` : '<p class="muted">Nenhuma categoria ainda.</p>'}
    <form class="linha-campos" id="formCategoria" novalidate>
      <label class="campo">Nova categoria<input id="catNome" maxlength="40" autocomplete="off"></label>
      <button class="primario" type="submit">Criar</button>
    </form>
    <div id="ligacoesBanco"></div>`;
  ligacoesDoBanco($("#ligacoesBanco", caixa), d.categorias);
  const recarregar = () => painelCategorias(el).catch((er) => avisar(er.message, true));
  $("#formCategoria", caixa).onsubmit = async (ev) => {
    ev.preventDefault();
    try { await api("/api/categorias/salvar", { json: { nome: $("#catNome", caixa).value } }); avisar("Categoria criada."); recarregar(); }
    catch (e) { avisar(e.message, true); }
  };
  caixa.querySelectorAll("tr[data-id]").forEach((tr) => {
    const id = +tr.dataset.id;
    $("[data-salvar]", tr).onclick = async () => {
      try { await api("/api/categorias/salvar", { json: { id, nome: $("[name=nome]", tr).value } }); avisar("Categoria renomeada."); recarregar(); }
      catch (e) { avisar(e.message, true); }
    };
    $("[data-excluir]", tr).onclick = async () => {
      const c = d.categorias.find((x) => x.id === id);
      if (!confirm(`Excluir a categoria “${c.nome}”?${c.itens ? ` ${plural(c.itens, "item fica", "itens ficam")} sem categoria.` : ""}`)) return;
      try { await api("/api/categorias/excluir", { json: { id } }); avisar("Categoria excluída."); recarregar(); }
      catch (e) { avisar(e.message, true); }
    };
  });
}

// Categoria que vem no arquivo do banco -> categoria do app (as Análises usam para somar as compras do cartão).
async function ligacoesDoBanco(box, nossas) {
  const lig = await api("/api/ligacoes");
  if (!lig.categorias.length) return;
  const ops = (atual) => `<option value="">Sem categoria</option>${nossas.map((c) => `<option value="${c.id}" ${c.id === atual ? "selected" : ""}>${esc(c.nome)}</option>`).join("")}`;
  box.innerHTML = `<h3>Categorias do arquivo do banco${lig.novas ? ` <span class="etiqueta sug">${esc(plural(lig.novas, "nova", "novas"))}</span>` : ""}</h3>
    <p class="muted">As compras dos cartões trazem a categoria do banco. Escolha a categoria do app de cada uma para as Análises somarem as compras por categoria. “Ignorar” tira a categoria das análises (por exemplo, tarifas).</p>
    <div class="tabela"><table><thead><tr><th>Categoria do banco</th><th class="num">Compras</th><th class="num">Total</th><th>Categoria do app</th><th>Ignorar</th></tr></thead><tbody>
      ${lig.categorias.map((c) => `<tr data-cat="${esc(c.categoria)}"><td>${esc(c.categoria)}</td><td class="num">${c.compras}</td><td class="num">${fmt(c.total)}</td>
        <td><select name="destino" aria-label="Categoria do app para ${esc(c.categoria)}">${ops(c.categoria_id)}</select></td>
        <td><input type="checkbox" name="ignorar" ${c.ignorar ? "checked" : ""} aria-label="Ignorar ${esc(c.categoria)}"></td></tr>`).join("")}
    </tbody></table></div>
    <div class="acoes"><button class="primario" id="btSalvarLigacoes">Salvar ligações</button></div>`;
  $("#btSalvarLigacoes", box).onclick = async () => {
    const ligacoes = [...box.querySelectorAll("tr[data-cat]")].map((tr) => ({
      categoria: tr.dataset.cat, categoria_id: tr.querySelector("[name=destino]").value || null, ignorar: tr.querySelector("[name=ignorar]").checked }));
    try { await api("/api/ligacoes/salvar", { json: { ligacoes } }); avisar("Ligações salvas."); ligacoesDoBanco(box, nossas); }
    catch (e) { avisar(e.message, true); }
  };
}
