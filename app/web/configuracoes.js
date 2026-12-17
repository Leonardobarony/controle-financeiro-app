"use strict";
// Configurações (categorias, pessoas, dados e backup) e compras da fatura de um cartão.

function quandoBR(iso) {
  if (!iso) return "nunca";
  const [d, h] = iso.split("T");
  return `${dataBR(d)} ${h ? h.slice(0, 5) : ""}`.trim();
}

// ---------- Configurações
function ligarTema(el) {
  const botoes = [...el.querySelectorAll("[data-tema-op]")];
  const marcar = () => botoes.forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.temaOp === (document.documentElement.dataset.tema || "claro"))));
  botoes.forEach((b) => b.onclick = async () => {
    const antes = document.documentElement.dataset.tema || "claro";
    aplicarTema(b.dataset.temaOp); // na hora; volta se não der para salvar
    marcar();
    try { await api("/api/tema", { json: { tema: b.dataset.temaOp } }); }
    catch (e) { aplicarTema(antes); marcar(); avisar(e.message, true); }
  });
  marcar();
}

PAGINAS.config = async (el) => {
  el.innerHTML = `<h1>Configurações</h1>
    <p class="sub">Categorias, pessoas que usam este computador, backup e exportação.</p>
    <div class="painel" id="painelAparencia">
      <h2>Aparência</h2>
      <p class="muted">A escolha vale para a sua conta neste computador.</p>
      <div class="seg" role="group" aria-label="Tema">
        <button type="button" data-tema-op="claro">Claro</button><button type="button" data-tema-op="escuro">Escuro</button>
      </div>
    </div>
    <div class="painel" id="painelCategorias"></div>
    <div class="painel" id="painelPessoas"></div>
    <div class="painel" id="painelDados"></div>`;
  ligarTema(el);
  painelPessoas(el).catch((er) => avisar(er.message, true));
  painelCategorias(el).catch((er) => avisar(er.message, true));
  api("/api/dados_info").then((d) => {
    $("#painelDados", el).innerHTML = `<h2>Dados e backup</h2>
      <p>Banco: <code>${esc(d.banco)}</code></p>
      <p>Backup automático diário (os 30 últimos): ${plural(d.qtd_backups, "arquivo", "arquivos")}${d.ultimo_backup ? `, o último de ${dataBR(d.ultimo_backup)}` : ""}.</p>
      <div class="acoes"><button id="btExportar">Exportar para Excel</button>
        <button id="btPastaBk">Abrir pasta de backups</button><span id="resExport" class="muted"></span></div>
      <h3>Backup extra (ex.: pasta do OneDrive)</h3>
      <p class="muted">Cópia do banco numa pasta que você escolher, com os ${d.extra.manter} últimos dias. O banco em si continua neste computador; só a cópia pronta vai para a pasta, sem risco de o OneDrive corromper.</p>
      <div class="acoes"><input id="pastaExtra" aria-label="Pasta de backup extra" type="text" placeholder="Caminho completo da pasta" value="${esc(d.extra.pasta || "")}">
        <button id="btEscolherExtra">Escolher pasta…</button>
        <button id="btSalvarExtra">Salvar</button>
        <button id="btAgoraExtra" ${d.extra.pasta ? "" : "disabled"}>Fazer backup agora</button></div>
      ${d.extra.pasta ? (d.extra.existe
        ? `<p>${plural(d.extra.qtd, "arquivo", "arquivos")} na pasta${d.extra.ultimo ? `, último backup ${quandoBR(d.extra.ultimo)}` : ""}.</p>`
        : `<p class="neg">A pasta não está acessível agora. O backup local continua normal.</p>`) : ""}
      <h3>Restaurar de um backup</h3>
      <p class="muted">Use depois de formatar o computador: instale o app, escolha a pasta do backup (já sincronizada) e o dia. Antes de restaurar, o app guarda uma cópia dos dados atuais na pasta de backups.</p>
      <div class="acoes"><input id="pastaRest" aria-label="Pasta dos backups para restaurar" type="text" placeholder="Pasta com os backups" value="${esc(d.extra.pasta || "")}">
        <button id="btEscolherRest">Escolher pasta…</button><button id="btListarRest">Listar backups</button></div>
      <div id="listaRest"></div>`;
    const escolher = async (campo) => {
      try { const r = await api("/api/backup_extra/escolher", { json: {} }); if (r.caminho) $(campo, el).value = r.caminho; }
      catch (e) { avisar(e.message, true); }
    };
    $("#btEscolherExtra", el).onclick = () => escolher("#pastaExtra");
    $("#btEscolherRest", el).onclick = () => escolher("#pastaRest");
    $("#btSalvarExtra", el).onclick = async () => {
      try { await api("/api/backup_extra/pasta", { json: { caminho: $("#pastaExtra", el).value } }); avisar("Pasta de backup extra salva."); abrir(); }
      catch (e) { erroNoCampo(el, e.message, [[/pasta/i, "#pastaExtra"]]); }
    };
    $("#btAgoraExtra", el).onclick = async () => {
      try { await api("/api/backup_extra/agora", { json: {} }); avisar("Backup feito."); abrir(); }
      catch (e) { erroNoCampo(el, e.message, [[/pasta/i, "#pastaExtra"]]); }
    };
    $("#btListarRest", el).onclick = async () => {
      try {
        const pasta = $("#pastaRest", el).value;
        const lista = await api("/api/restaurar/listar", { json: { pasta } });
        $("#listaRest", el).innerHTML = lista.length
          ? `<table><thead><tr><th>Dia</th><th>Tamanho</th><th></th></tr></thead><tbody>${lista.map((b) =>
              `<tr><td>${dataBR(b.data)}</td><td>${Math.max(1, Math.round(b.bytes / 1024))} KB</td>
               <td><button class="mini" data-nome="${esc(b.nome)}">Restaurar</button></td></tr>`).join("")}</tbody></table>`
          : '<p class="muted">Nenhum backup nessa pasta.</p>';
        $("#listaRest", el).querySelectorAll("button[data-nome]").forEach((bt) => bt.onclick = async () => {
          if (!(await confirmar({ titulo: "Restaurar este backup?", acao: "Restaurar backup", perigo: true,
            texto: "TODOS os dados atuais são substituídos pelos do backup. Uma cópia dos dados atuais fica guardada na pasta de backups." }))) return;
          try {
            await api("/api/restaurar", { json: { pasta, nome: bt.dataset.nome } });
            avisar("Backup restaurado.");
            setTimeout(() => location.reload(), 800);
          } catch (e) { erroNoCampo(el, e.message, [[/./, bt]]); }
        });
      } catch (e) { erroNoCampo(el, e.message, [[/pasta/i, "#pastaRest"]]); }
    };
    $("#btPastaBk", el).onclick = () => api("/api/abrir_pasta", { json: { qual: "backups" } }).catch((e) => avisar(e.message, true));
    $("#btExportar", el).onclick = async () => {
      try {
        const r = await api("/api/exportar", { json: {} });
        $("#resExport", el).innerHTML = `Salvo em <code>${esc(r.arquivo)}</code> <button class="mini" id="btPastaExp">abrir pasta</button>`;
        $("#btPastaExp", el).onclick = () => api("/api/abrir_pasta", { json: { qual: "exportacao" } });
      } catch (e) { avisar(e.message, true); }
    };
  }).catch((er) => falhaDeQuadro($("#painelDados", el), er.message, abrir));
};

// ---------- Compras da fatura (clique no cartão do Controle Semanal)
async function abrirCompras(cartaoId, ano, mes, nome) {
  const dlg = $("#dlgGlobal");
  try {
    const r = await api(`/api/fatura?cartao_id=${cartaoId}&ano=${ano}&mes=${mes}`);
    const total = r.fatura ? r.fatura.total_cents : 0;
    dlg.innerHTML = `<div class="dlg-corpo">
      <h2>${esc(nome)} · fatura de ${NOMES_MES[mes - 1]}/${ano}</h2>
      ${r.fatura ? `<p class="muted">Vencimento ${dataBR(r.fatura.vencimento)} · fechamento ${dataBR(r.fatura.fechamento) || "—"} · total <b>${fmt(total)}</b></p>`
        : '<p class="muted">Sem dados desta fatura. Importe o arquivo da fatura ou lance as compras à mão.</p>'}
      ${r.categorias.map((g) => `<details class="compras-cat"><summary><span>${esc(g.categoria)} <span class="muted">(${g.compras.length})</span></span><b>${fmt(g.total)}</b></summary>
        <table><tbody>${g.compras.map((c) => `<tr><td>${dataBR(c.data)}</td><td>${esc(c.descricao)}${c.parcela ? ` <span class="muted">${esc(c.parcela)}</span>` : ""}</td><td class="num">${fmt(c.valor_cents)}</td></tr>`).join("")}</tbody></table>
      </details>`).join("")}
      <div class="acoes fim"><button id="fecharDlg">Fechar</button></div></div>`;
    $("#fecharDlg", dlg).onclick = () => dlg.close();
    dlg.showModal();
  } catch (e) { avisar(e.message, true); }
}
