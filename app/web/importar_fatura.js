"use strict";
// Importar fatura (CSV ou XLSX) de um cartão: arquivo -> mapeamento -> prévia -> confirmar.

function lerBase64(arquivo) {
  return new Promise((ok, erro) => {
    const r = new FileReader();
    r.onload = () => ok(String(r.result).split(",", 2)[1] || "");
    r.onerror = () => erro(new Error("Não consegui ler o arquivo."));
    r.readAsDataURL(arquivo);
  });
}

async function abrirImportacao(cartaoId, nomeCartao, aoTerminar) {
  const dlg = $("#dlgGlobal");
  const st = { arquivo: null, leitura: null, excluir: new Set(), primeiraPrevia: true };
  dlg.innerHTML = `<div class="dlg-corpo importacao">
    <h2 style="margin-top:0">Importar fatura · ${esc(nomeCartao)}</h2>
    <div class="linha-campos"><input type="file" id="impArq" accept=".csv,.xlsx,.xlsm,.txt"><span id="impAbas"></span></div>
    <div id="impMapa"></div>
    <div id="impPrevia"></div>
    <div class="acoes fim"><button id="impFechar">Fechar</button>
      <button id="impVer" disabled>Ver prévia</button>
      <button class="primario" id="impOk" disabled>Confirmar importação</button></div>
  </div>`;
  dlg.showModal();
  $("#impFechar", dlg).onclick = () => dlg.close();

  const sel = (nome, atual, opcional) => `<select name="${nome}">${opcional ? '<option value="">— nenhuma —</option>' : '<option value="">— escolher —</option>'}
    ${st.leitura.cabecalho.map((c) => `<option ${c === atual ? "selected" : ""}>${esc(c)}</option>`).join("")}</select>`;

  function mapaAtual() {
    const f = $("#impMapa", dlg);
    const v = (n) => f.querySelector(`[name=${n}]`)?.value || null;
    return {
      aba: st.leitura.aba, col_data: v("col_data"), col_descricao: v("col_descricao"), col_valor: v("col_valor"),
      col_parcela: v("col_parcela"), col_categoria: v("col_categoria"),
      sinal: f.querySelector("[name=sinal]:checked")?.value || "positivo", formato_data: v("formato_data") || "auto",
    };
  }

  function desenharMapa(mapa) {
    const L = st.leitura;
    $("#impAbas", dlg).innerHTML = L.abas.length > 1 ? `<label class="campo">Aba<select id="impAba">${L.abas.map((a) => `<option ${a === L.aba ? "selected" : ""}>${esc(a)}</option>`).join("")}</select></label>` : "";
    if ($("#impAba", dlg)) $("#impAba", dlg).onchange = (e) => ler(e.target.value);
    $("#impMapa", dlg).innerHTML = `
      <fieldset><legend>Colunas (${L.total_linhas} linhas no arquivo)</legend>
        ${L.perfis.length ? `<div class="linha-campos"><label class="campo">Usar mapeamento salvo<select id="impPerfil"><option value="">—</option>${L.perfis.map((p) => `<option ${p === L.perfil ? "selected" : ""}>${esc(p)}</option>`).join("")}</select></label></div>` : ""}
        <div class="linha-campos">
          <label class="campo">Data${sel("col_data", mapa.col_data)}</label>
          <label class="campo">Descrição${sel("col_descricao", mapa.col_descricao)}</label>
          <label class="campo">Valor${sel("col_valor", mapa.col_valor)}</label>
          <label class="campo">Parcela (opcional)${sel("col_parcela", mapa.col_parcela, true)}</label>
          <label class="campo">Categoria (opcional)${sel("col_categoria", mapa.col_categoria, true)}</label>
        </div>
        <div class="linha-campos">
          <span class="campo">No arquivo, as compras aparecem
            <span><label><input type="radio" name="sinal" value="positivo" ${mapa.sinal !== "negativo" ? "checked" : ""}> positivas</label>
            <label><input type="radio" name="sinal" value="negativo" ${mapa.sinal === "negativo" ? "checked" : ""}> negativas</label></span></span>
          <label class="campo">Datas<select name="formato_data">
            <option value="auto" ${mapa.formato_data === "auto" ? "selected" : ""}>automático (dd/mm/aaaa ou aaaa-mm-dd)</option>
            <option value="mdy" ${mapa.formato_data === "mdy" ? "selected" : ""}>mm/dd/aaaa</option></select></label>
          <label class="campo">Fatura que vence em<select name="mes">${NOMES_MES.map((n, i) => `<option value="${i + 1}" ${i + 1 === L.mes ? "selected" : ""}>${n}</option>`).join("")}</select></label>
          <label class="campo">Ano<input type="number" name="ano" value="${L.ano}" style="width:80px"></label>
        </div>
        <p class="muted">Sem coluna de parcela, o app procura "3/10" na descrição. Compras já importadas (mesma data, descrição, valor e parcela) não se repetem.</p>
      </fieldset>
      <details><summary>Primeiras linhas do arquivo</summary><div class="tabela"><table><thead><tr>${L.cabecalho.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead>
        <tbody>${L.amostra.map((l) => `<tr>${l.map((c) => `<td>${esc(c)}</td>`).join("")}</tr>`).join("")}</tbody></table></div></details>`;
    const p = $("#impPerfil", dlg);
    if (p) p.onchange = async () => {
      if (!p.value) return;
      const perfis = await api("/api/fatura_import/perfis");
      st.leitura.perfil = p.value;
      desenharMapa({ ...mapaAtual(), ...perfis[p.value] });
    };
    $("#impMapa", dlg).onchange = (e) => { if (e.target.id !== "impPerfil") { $("#impOk", dlg).disabled = true; } };
    $("#impVer", dlg).disabled = false;
  }

  function corpo(extra = {}) {
    const f = $("#impMapa", dlg);
    return { cartao_id: cartaoId, arquivo: st.arquivo, mapa: mapaAtual(), ano: +f.querySelector("[name=ano]").value,
      mes: +f.querySelector("[name=mes]").value, excluir: [...st.excluir], auto_excluir: st.primeiraPrevia, ...extra };
  }

  async function ler(aba) {
    try {
      st.leitura = await api("/api/fatura_import/ler", { json: { cartao_id: cartaoId, arquivo: st.arquivo, aba } });
      st.excluir = new Set(); st.primeiraPrevia = true;
      $("#impPrevia", dlg).innerHTML = "";
      desenharMapa(st.leitura.mapa);
    } catch (e) { avisar(e.message, true); }
  }

  $("#impArq", dlg).onchange = async (e) => {
    const f = e.target.files[0];
    if (!f) return;
    st.arquivo = { nome: f.name, b64: await lerBase64(f) };
    ler(null);
  };

  const ROT = { nova: '<span class="etiqueta ok">nova</span>', duplicada: '<span class="etiqueta">já importada</span>',
    ignorada: '<span class="etiqueta erro">ignorada</span>', excluida: '<span class="etiqueta sug">fora</span>' };

  async function verPrevia() {
    try {
      const p = await api("/api/fatura_import/previa", { json: corpo() });
      if (st.primeiraPrevia) { p.linhas.filter((l) => l.status === "excluida").forEach((l) => st.excluir.add(l.idx)); st.primeiraPrevia = false; }
      $("#impPrevia", dlg).innerHTML = `
        <h3>Prévia</h3>
        <p><b>${p.novas}</b> compras novas somando <b>${fmt(p.total_novas)}</b> · ${p.duplicadas} já importadas · ${p.ignoradas} ignoradas · ${p.excluidas} deixadas de fora.
          Fatura: ${fmt(p.total_fatura_atual)} → <b>${fmt(p.total_fatura_depois)}</b>.</p>
        <div class="tabela" style="max-height:320px;overflow:auto"><table><thead><tr><th>Importar</th><th>Data</th><th>Descrição</th><th>Parcela</th><th>Categoria</th><th class="num">Valor</th><th></th></tr></thead>
        <tbody>${p.linhas.map((l) => l.status === "ignorada"
          ? `<tr class="fechada"><td></td><td colspan="5">${esc((l.bruto || []).join(" · "))} <span class="muted">(${esc(l.erro)})</span></td><td>${ROT.ignorada}</td></tr>`
          : `<tr class="${l.status === "nova" ? "" : "fechada"}"><td><input type="checkbox" data-idx="${l.idx}" ${st.excluir.has(l.idx) ? "" : "checked"} ${l.status === "duplicada" ? "disabled" : ""}></td>
             <td>${dataBR(l.data)}</td><td>${esc(l.descricao)}</td><td>${esc(l.parcela || "")}</td><td>${esc(l.categoria || "")}</td>
             <td class="num ${l.valor_cents < 0 ? "neg" : ""}">${fmt(l.valor_cents)}</td><td>${ROT[l.status]}</td></tr>`).join("")}</tbody></table></div>
        <div class="linha-campos"><label class="campo">Salvar este mapeamento como (nome do banco)<input id="impNomePerfil" value="${esc(st.leitura.perfil || "")}" placeholder="ex.: Banco X" style="width:220px"></label></div>`;
      $("#impPrevia", dlg).onchange = (e) => {
        if (!e.target.matches("[data-idx]")) return;
        const i = +e.target.dataset.idx;
        if (e.target.checked) st.excluir.delete(i); else st.excluir.add(i);
        verPrevia();
      };
      $("#impOk", dlg).disabled = p.novas === 0;
    } catch (e) { avisar(e.message, true); }
  }
  $("#impVer", dlg).onclick = verPrevia;
  $("#impOk", dlg).onclick = async () => {
    try {
      const r = await api("/api/fatura_import/confirmar", { json: corpo({ salvar_perfil: $("#impNomePerfil", dlg)?.value || "" }) });
      avisar(`${r.novas} compras importadas. Fatura: ${fmt(r.total_fatura_depois)}.`);
      dlg.close();
      if (aoTerminar) aoTerminar();
    } catch (e) { avisar(e.message, true); }
  };
}
