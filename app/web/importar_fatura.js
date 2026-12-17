"use strict";
// Fatura de um cartão. Aba Arquivo (CSV ou XLSX): arquivo -> mapeamento -> prévia -> confirmar.
// Aba Digitar à mão: fatura_manual.js.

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
  // modo e atual: como o modelo define o mês de cada compra (null = o app calcula a fatura atual)
  const st = { arquivo: null, leitura: null, excluir: new Set(), primeiraPrevia: true, modo: "fechamento", atual: null,
    incluir: new Set(), totalBanco: "", // incluir: parecidas marcadas; totalBanco: o que foi digitado
    categorias: {} }; // categoria escolhida na prévia, por linha
  dlg.innerHTML = `<div class="dlg-corpo importacao">
    <h2>Fatura · ${esc(nomeCartao)}</h2>
    <div class="abas" role="tablist">
      <button type="button" role="tab" data-aba="arquivo" aria-controls="abaArquivo" aria-selected="true">Importar arquivo</button>
      <button type="button" role="tab" data-aba="manual" aria-controls="abaManual" aria-selected="false">Digitar à mão</button>
    </div>
    <div id="abaArquivo" role="tabpanel">
    <p class="muted">Arquivo CSV ou Excel baixado do banco. Se o banco não gera, preencha o nosso modelo (aceita vários meses de uma vez) ou use "Digitar à mão".</p>
    <div class="linha-campos"><button type="button" id="impModelo">Baixar modelo de Excel</button><span id="impModeloRes" class="muted"></span></div>
    <div class="linha-campos"><input type="file" id="impArq" accept=".csv,.xlsx,.xlsm,.txt"><span id="impAbas"></span></div>
    <div id="impMapa"></div>
    <div id="impPrevia"></div>
    <div class="acoes fim"><button id="impFechar">Fechar</button>
      <button id="impVer" disabled>Ver prévia</button>
      <button class="primario" id="impOk" disabled>Confirmar importação</button></div>
    </div>
    <div id="abaManual" role="tabpanel" hidden></div>
  </div>`;
  dlg.showModal();
  $("#impFechar", dlg).onclick = () => dlg.close();
  $("#abaArquivo", dlg).addEventListener("mudames", () => { $("#impOk", dlg).disabled = true; });

  // a tela por trás só é redesenhada ao fechar, para não atrapalhar quem está digitando
  let gravou = false, manualMontado = false;
  dlg.addEventListener("close", () => { if (gravou && aoTerminar) aoTerminar(); }, { once: true });
  $(".abas", dlg).onclick = (e) => {
    const aba = e.target.dataset.aba;
    if (!aba) return;
    dlg.querySelectorAll("[data-aba]").forEach((b) => b.setAttribute("aria-selected", b.dataset.aba === aba));
    $("#abaArquivo", dlg).hidden = aba !== "arquivo";
    $("#abaManual", dlg).hidden = aba !== "manual";
    if (aba === "manual" && !manualMontado) {
      manualMontado = true;
      montarManual($("#abaManual", dlg), dlg, cartaoId, () => { gravou = true; });
    }
  };

  $("#impModelo", dlg).onclick = async () => {
    try {
      const r = await api("/api/fatura_modelo/baixar", { json: { cartao_id: cartaoId } });
      $("#impModeloRes", dlg).innerHTML = `Salvo em <code>${esc(r.arquivo)}</code> <button type="button" class="mini" id="impPasta">abrir pasta</button>`;
      $("#impPasta", dlg).onclick = () => api("/api/abrir_pasta", { json: { qual: "exportacao" } });
    } catch (e) { avisar(e.message, true); }
  };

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
          <label class="campo">Fatura que vence em${navMes(L.ano, L.mes, { id: "fatura", nome: "fatura_mes" })}</label>
        </div>
        <div class="linha-campos"><label><input type="checkbox" name="projetar" checked> Lançar as parcelas nos próximos meses</label></div>
        <p class="muted">Na coluna de parcela: 10 (em 10 vezes), 3/10 (da 3ª até a 10ª) ou vazio (à vista). Sem a coluna, o app procura "3/10" na descrição. Compras já importadas (mesma data, descrição, valor e parcela) não se repetem.</p>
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
    if (st.leitura.modelo) return { cartao_id: cartaoId, arquivo: st.arquivo, excluir: [...st.excluir], incluir: [...st.incluir],
      modo_fatura: st.modo, fatura_atual: st.atual, categorias: st.categorias, ...extra };
    const f = $("#impMapa", dlg);
    const [fa, fm] = f.querySelector("[name=fatura_mes]").value.split("-");
    return { cartao_id: cartaoId, arquivo: st.arquivo, mapa: mapaAtual(), ano: +fa,
      mes: +fm, excluir: [...st.excluir], incluir: [...st.incluir], auto_excluir: st.primeiraPrevia,
      projetar: f.querySelector("[name=projetar]").checked, categorias: st.categorias, ...extra };
  }

  async function ler(aba) {
    $("#impOk", dlg).disabled = true; // arquivo novo: só confirma depois da prévia dele
    try {
      st.leitura = await api("/api/fatura_import/ler", { json: { cartao_id: cartaoId, arquivo: st.arquivo, aba } });
      st.excluir = new Set(); st.incluir = new Set(); st.totalBanco = ""; st.primeiraPrevia = true; st.modo = "fechamento"; st.atual = null; st.categorias = {};
      $("#impPrevia", dlg).innerHTML = "";
      $("#impVer", dlg).hidden = !!st.leitura.modelo;
      if (!st.leitura.modelo) return desenharMapa(st.leitura.mapa);
      const outro = st.leitura.outro_cartao;
      $("#impAbas", dlg).innerHTML = "";
      $("#impMapa", dlg).innerHTML = outro
        ? `<p class="painel alerta">Atenção: este modelo foi baixado para o cartão <b>${esc(outro)}</b>. Confira se é mesmo para lançar em <b>${esc(nomeCartao)}</b>.</p>` : "";
      verModelo();
    } catch (e) {
      st.leitura = null;
      $("#impMapa", dlg).innerHTML = $("#impPrevia", dlg).innerHTML = "";
      $("#impVer", dlg).disabled = $("#impOk", dlg).disabled = true;
      erroNoCampo(dlg, e.message, [[/./, "#impArq"]]);
    }
  }

  // a prévia é redesenhada a cada marcação: devolve o foco ao mesmo controle
  function focoDaPrevia() {
    const a = document.activeElement;
    if (!a || !$("#impPrevia", dlg).contains(a)) return null;
    if (a.dataset.idx !== undefined) return `[data-idx="${a.dataset.idx}"]`;
    if (a.dataset.cat !== undefined) return `[data-cat="${a.dataset.cat}"]`;
    return a.name === "modoFatura" ? `[name=modoFatura][value="${a.value}"]` : null;
  }
  const voltarFoco = (seletor) => seletor && $(seletor, $("#impPrevia", dlg))?.focus({ preventScroll: true });
  function erroNaPrevia(msg) {
    const alvo = $("#impPrevia", dlg);
    $(".erro-previa", alvo)?.remove();
    const p = Object.assign(document.createElement("p"), { className: "painel alerta erro-previa", textContent: msg });
    p.setAttribute("role", "alert");
    alvo.append(p);
    p.scrollIntoView({ block: "nearest" });
  }

  const mesCurto = (f) => `${String(f.mes).padStart(2, "0")}/${f.ano}`;

  // o que entra em cada fatura, para conferir a carga antes de confirmar
  function blocoMeses(meses) {
    if (!meses.length) return "";
    const abertos = new Set([...dlg.querySelectorAll("#impPrevia details[open]")].map((d) => d.dataset.mes));
    return `<h3>O que entra em cada fatura</h3>${meses.map((m) => `<details data-mes="${mesCurto(m)}" ${abertos.has(mesCurto(m)) ? "open" : ""}>
      <summary>${mesCurto(m)} · ${m.itens.length} ${m.itens.length === 1 ? "lançamento" : "lançamentos"} · ${fmt(m.depois - m.antes)} · fatura: ${fmt(m.antes) || "—"} → ${fmt(m.depois)}</summary>
      <div class="tabela rolagem curta"><table><thead><tr><th>Descrição</th><th>Parcela</th><th class="num">Valor</th></tr></thead>
      <tbody>${m.itens.map((i) => `<tr><td>${esc(i.descricao)}</td><td>${marcaParcela(i.parcela)}</td><td class="num ${i.valor_cents < 0 ? "neg" : ""}">${fmt(i.valor_cents)}</td></tr>`).join("")}</tbody></table></div></details>`).join("")}`;
  }

  // quem pode entrar tem a categoria para escolher; as outras só mostram
  function celulaCategoria(l, categorias) {
    if (l.status !== "nova" && l.status !== "parecida") return esc(l.categoria || "");
    return `<select data-cat="${l.idx}" aria-label="Categoria de ${esc(l.descricao)}"><option value="">— nenhuma —</option>
      ${categorias.map((c) => `<option ${c === l.categoria ? "selected" : ""}>${esc(c)}</option>`).join("")}</select>${l.sugerida ? ' <span class="etiqueta" title="Da última compra com esta descrição">sugerida</span>' : ""}`;
  }
  // a prévia é redesenhada a cada mudança: a lista não pode voltar para o topo
  const rolagem = () => $("#impPrevia .rolagem", dlg)?.scrollTop || 0;
  const rolarPara = (y) => { const r = $("#impPrevia .rolagem", dlg); if (r) r.scrollTop = y; };
  function escolherCategoria(campo) {
    st.categorias[campo.dataset.cat] = campo.value;
  }

  // parecida vem desmarcada: marcar manda importar (incluir), e não mexe no que foi deixado de fora
  function marcarLinha(caixa) {
    const i = +caixa.dataset.idx;
    if (caixa.dataset.parecida !== undefined) {
      if (caixa.checked) st.incluir.add(i); else st.incluir.delete(i);
    } else if (caixa.checked) st.excluir.delete(i);
    else if (!st.incluir.delete(i)) st.excluir.add(i); // parecida que tinha sido marcada volta a ser parecida
  }
  const caixaLinha = (l) => `<input type="checkbox" data-idx="${l.idx}" ${l.status === "parecida" ? "data-parecida" : ""} aria-label="Importar ${esc(l.descricao)}" ${l.status === "parecida" || st.excluir.has(l.idx) ? "" : "checked"} ${l.status === "duplicada" ? "disabled" : ""}>`;
  const avisoParecida = (l) => (l.status === "parecida"
    ? `<span class="etiqueta sug">parece repetida</span> <span class="muted">já há ${esc(l.parece.descricao)} ${l.parece.parcela} de ${fmt(l.parece.valor_cents)} em ${mesCurto(l.parece)}</span>` : "");

  // vários parecidos num mesmo outro mês: o mais provável é a fatura atual estar errada
  function avisoOutroMes(p) {
    const votos = {};
    p.linhas.filter((l) => l.status === "parecida" && l.ano && (l.parece.ano !== l.ano || l.parece.mes !== l.mes))
      .forEach((l) => { const k = mesCurto(l.parece); votos[k] = (votos[k] || 0) + 1; });
    const [mes, n] = Object.entries(votos).sort((a, b) => b[1] - a[1])[0] || [];
    return n >= 3 ? `<p class="painel alerta" role="alert">${n} parcelas deste arquivo já estão na fatura de <b>${mes}</b>. Confira a fatura atual do arquivo.</p>` : "";
  }

  // conferência opcional com o total que o banco mostra: pega qualquer repetição, também à vista
  function blocoTotal(noApp) {
    if (noApp === null || noApp === undefined) return "";
    st.noApp = noApp;
    return `<div class="linha-campos"><label class="campo">Total da fatura no banco (opcional)<input id="impTotal" inputmode="decimal" placeholder="0,00" value="${esc(st.totalBanco)}"></label>
      <span id="impConfere" class="muted" role="status"></span></div>`;
  }
  function conferirTotal() {
    const saida = $("#impConfere", dlg);
    if (!saida) return;
    let t = st.totalBanco.replace(/R\$|\s/g, "").replace("−", "-");
    if (t.includes(",")) t = t.replace(/\./g, "").replace(",", ".");
    else if (/^-?[1-9]\d{0,2}(\.\d{3})+$/.test(t)) t = t.replace(/\./g, "");
    const banco = t ? Math.round(Number(t) * 100) : NaN;
    const dif = st.noApp - banco;
    saida.className = Number.isNaN(banco) || !dif ? "muted" : "neg";
    saida.textContent = `No app a fatura ficará com ${fmt(st.noApp) || "R$ 0,00"}${Number.isNaN(banco) ? "" : dif ? `: diferença de ${fmt(dif)} para o banco.` : ": confere com o banco."}`;
  }
  $("#impPrevia", dlg).addEventListener("input", (e) => {
    if (e.target.id !== "impTotal") return;
    st.totalBanco = e.target.value;
    conferirTotal();
  });

  // modelo: de onde vem o mês de cada compra
  function opcoesMes(p) {
    if (!p.pode_calcular) return '<p class="muted">Este cartão não tem dia de fechamento e de vencimento: vale a coluna Fatura do arquivo.</p>';
    const opcao = (valor, texto) => `<label><input type="radio" name="modoFatura" value="${valor}" ${p.modo_fatura === valor ? "checked" : ""}> ${texto}</label>`;
    const andamento = p.linhas.some((l) => l.atual > 1);
    return `<div class="linha-campos"><span class="campo">Mês da fatura
        <span>${opcao("fechamento", "calcular pela data e fechamento")} ${opcao("coluna", "usar a coluna Fatura")}</span></span>
      ${andamento && p.fatura_atual ? `<label class="campo">Fatura atual do arquivo (parcelas em andamento)${navMes(p.fatura_atual.ano, p.fatura_atual.mes, { id: "atual", livre: true })}</label>` : ""}</div>
      ${p.divergentes ? `<p class="muted">${p.divergentes} ${p.divergentes === 1 ? "linha tem" : "linhas têm"} na coluna Fatura um mês diferente do calculado.</p>` : ""}`;
  }
  $("#impPrevia", dlg).addEventListener("mudames", (e) => {
    if (e.detail.id !== "atual") return;
    st.atual = e.detail.valor;
    verModelo();
  });

  async function verModelo() {
    try {
      const y = rolagem(), foco = focoDaPrevia();
      const p = await api("/api/fatura_import/previa", { json: corpo() });
      if (p.erros.length) { // um erro que seja bloqueia a carga inteira
        $("#impOk", dlg).disabled = true;
        $("#impPrevia", dlg).innerHTML = `${opcoesMes(p)}<div class="painel alerta" role="alert">
          <p><b>Nada foi importado. Corrija o arquivo e envie de novo.</b></p>
          <div class="rolagem curta"><ul class="lista">${p.erros.map((e) => `<li>${esc(e)}</li>`).join("")}</ul></div>
          ${p.modelo_antigo ? "<p>Este arquivo é do modelo antigo. Clique em <b>Baixar modelo de Excel</b> e copie as compras para o novo.</p>" : ""}</div>`;
        $("#impPrevia", dlg).onchange = escolherModo;
        return;
      }
      $("#impPrevia", dlg).innerHTML = !p.linhas.length
        ? '<p class="painel alerta">O modelo está vazio. Preencha a aba <b>Compras</b>, salve no Excel e escolha o arquivo de novo.</p>'
        : `<h3>Prévia</h3>${opcoesMes(p)}
        <p><b>${p.novas}</b> compras novas somando <b>${fmt(p.total_novas)}</b>${p.parcelas_futuras ? ` + <b>${p.parcelas_futuras}</b> parcelas nos meses seguintes` : ""}${p.fixas_futuras ? ` + <b>${p.fixas_futuras}</b> meses de despesas fixas` : ""} · ${p.duplicadas} já lançadas · ${p.parecidas ? `<b>${p.parecidas}</b> parecem repetidas (marque se forem compras novas) · ` : ""}${p.excluidas} deixadas de fora.</p>
        ${avisoOutroMes(p)}${blocoTotal(p.total_atual_depois)}
        <div class="tabela rolagem curta"><table><thead><tr><th>Importar</th><th>Fatura</th><th>Data</th><th>Descrição</th><th>Parcela</th><th>Categoria</th><th class="num">Valor</th><th></th></tr></thead>
        <tbody>${p.linhas.map((l) => `<tr class="${l.status === "nova" ? "" : "fechada"}"><td>${caixaLinha(l)}</td>
             <td>${mesCurto(l)}</td><td>${dataBR(l.data)}</td><td>${esc(l.descricao)}</td><td>${marcaParcela(l.parcela)}</td><td>${celulaCategoria(l, p.categorias)}</td>
             <td class="num ${l.valor_cents < 0 ? "neg" : ""}">${fmt(l.valor_cents)}</td><td>${l.status === "duplicada" ? '<span class="etiqueta">já lançada</span>' : l.status === "parecida" ? avisoParecida(l) : ROT[l.status]}</td></tr>`).join("")}</tbody></table></div>
        ${blocoMeses(p.meses)}`;
      $("#impPrevia", dlg).onchange = (e) => {
        if (e.target.name === "modoFatura") return escolherModo(e);
        if (e.target.matches("[data-cat]")) escolherCategoria(e.target);
        else if (e.target.matches("[data-idx]")) marcarLinha(e.target);
        else return;
        verModelo();
      };
      rolarPara(y);
      conferirTotal();
      voltarFoco(foco);
      $("#impOk", dlg).disabled = !p.novas && !p.parcelas_futuras && !p.fixas_futuras;
    } catch (e) { erroNaPrevia(e.message); }
  }

  function escolherModo(e) {
    if (e.target.name !== "modoFatura") return;
    st.modo = e.target.value;
    verModelo();
  }

  // escolher o mesmo arquivo de novo (depois de corrigir no Excel) também precisa recarregar
  $("#impArq", dlg).onclick = (e) => { e.target.value = ""; };
  $("#impArq", dlg).onchange = async (e) => {
    const f = e.target.files[0];
    if (!f) return;
    try { st.arquivo = { nome: f.name, b64: await lerBase64(f) }; } catch (err) { return avisar(err.message, true); }
    ler(null);
  };

  const ROT = { nova: '<span class="etiqueta ok">nova</span>', duplicada: '<span class="etiqueta">já importada</span>',
    ignorada: '<span class="etiqueta erro">ignorada</span>', excluida: '<span class="etiqueta sug">fora</span>' };

  async function verPrevia() {
    try {
      const y = rolagem(), foco = focoDaPrevia();
      const p = await api("/api/fatura_import/previa", { json: corpo() });
      if (st.primeiraPrevia) { p.linhas.filter((l) => l.status === "excluida").forEach((l) => st.excluir.add(l.idx)); st.primeiraPrevia = false; }
      $("#impPrevia", dlg).innerHTML = `
        <h3>Prévia</h3>
        <p><b>${p.novas}</b> compras novas somando <b>${fmt(p.total_novas)}</b>${p.parcelas_futuras ? ` + <b>${p.parcelas_futuras}</b> parcelas nos meses seguintes` : ""} · ${p.duplicadas} já importadas · ${p.parecidas ? `<b>${p.parecidas}</b> parecem repetidas (marque se forem compras novas) · ` : ""}${p.ignoradas} ignoradas · ${p.excluidas} deixadas de fora.
          Fatura: ${fmt(p.total_fatura_atual)} → <b>${fmt(p.total_fatura_depois)}</b>.</p>
        ${blocoTotal(p.total_fatura_depois)}
        <div class="tabela rolagem curta"><table><thead><tr><th>Importar</th><th>Data</th><th>Descrição</th><th>Parcela</th><th>Categoria</th><th class="num">Valor</th><th></th></tr></thead>
        <tbody>${p.linhas.map((l) => l.status === "ignorada"
          ? `<tr class="fechada"><td></td><td colspan="5">${esc((l.bruto || []).join(" · "))} <span class="muted">(${esc(l.erro)})</span></td><td>${ROT.ignorada}</td></tr>`
          : `<tr class="${l.status === "nova" ? "" : "fechada"}"><td>${caixaLinha(l)}</td>
             <td>${dataBR(l.data)}</td><td>${esc(l.descricao)}</td><td>${l.aviso ? `<span class="etiqueta sug" title="${esc(l.aviso)}">não entendida</span>` : esc(l.parcela || "")}</td><td>${celulaCategoria(l, p.categorias)}</td>
             <td class="num ${l.valor_cents < 0 ? "neg" : ""}">${fmt(l.valor_cents)}</td><td>${l.status === "parecida" ? avisoParecida(l) : ROT[l.status]}</td></tr>`).join("")}</tbody></table></div>
        ${blocoMeses(p.meses)}
        <div class="linha-campos"><label class="campo">Salvar este mapeamento como (nome do banco)<input id="impNomePerfil" value="${esc(st.leitura.perfil || "")}" placeholder="ex.: Banco X" class="larg-g"></label></div>`;
      $("#impPrevia", dlg).onchange = (e) => {
        if (e.target.matches("[data-cat]")) escolherCategoria(e.target);
        else if (e.target.matches("[data-idx]")) marcarLinha(e.target);
        else return;
        verPrevia();
      };
      rolarPara(y);
      conferirTotal();
      voltarFoco(foco);
      $("#impOk", dlg).disabled = !p.novas && !p.parcelas_futuras;
    } catch (e) { erroNaPrevia(e.message); }
  }
  $("#impVer", dlg).onclick = verPrevia;
  $("#impOk", dlg).onclick = async () => {
    try {
      const r = await api("/api/fatura_import/confirmar", { json: corpo({ salvar_perfil: $("#impNomePerfil", dlg)?.value || "" }) });
      avisar(st.leitura.modelo
        ? `${r.novas} compras importadas${r.parcelas_futuras ? ` e ${r.parcelas_futuras} parcelas nos meses seguintes` : ""}${r.fixas_futuras ? `. Despesas fixas lançadas em mais ${r.fixas_futuras} meses` : ""}.`
        : `${r.novas} compras importadas${r.parcelas_futuras ? ` e ${r.parcelas_futuras} parcelas nos meses seguintes` : ""}. Fatura: ${fmt(r.total_fatura_depois)}.`);
      gravou = true;
      dlg.close();
    } catch (e) { erroNaPrevia(e.message); }
  };
}
