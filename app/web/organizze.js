"use strict";
// Organizze: Configurações, botão "Atualizar do Organizze", atualização automática e compras da fatura.

function quandoBR(iso) {
  if (!iso) return "nunca";
  const [d, h] = iso.split("T");
  return `${dataBR(d)} ${h ? h.slice(0, 5) : ""}`.trim();
}

// bolinha + texto: verde = hoje, terracota = desatualizado, vermelho = a última tentativa falhou
function estadoSync(e) {
  if (!e.configurado) return ["", "Organizze não configurado"];
  if (sessionStorage.getItem("cf_sync_falhou")) return ["falhou", "Falhou: ver Configurações"];
  if (!e.ultima) return ["velho", "Ainda não sincronizado"];
  const [dia, hora] = e.ultima.split("T");
  const dias = Math.round((new Date(`${hojeISO()}T00:00`) - new Date(`${dia}T00:00`)) / 864e5);
  if (dias <= 0) return ["ok", `Sincronizado hoje às ${(hora || "").slice(0, 5)}`];
  return ["velho", `Última sincronização há ${dias} ${dias === 1 ? "dia" : "dias"}`];
}

async function infoSync() {
  try {
    const e = await api("/api/organizze/estado");
    const [classe, texto] = estadoSync(e);
    $("#syncPonto").className = `ponto ${classe}`;
    $("#syncInfo").textContent = texto;
    $("#syncInfo").title = e.ultima ? `Dados de ${quandoBR(e.ultima)}` : "";
    return e;
  } catch { return null; }
}

let sincronizando = false;
async function atualizarOrganizze({ silencioso = false } = {}) {
  if (sincronizando) return;
  sincronizando = true;
  const bt = $("#btSync");
  bt.disabled = true;
  bt.textContent = "Atualizando…";
  try {
    const r = await api("/api/organizze/atualizar", { json: {} });
    let msg = `Organizze: ${r.faturas} faturas e ${r.compras} compras atualizadas.`;
    if (r.sem_par.length) msg += ` Sem par no Organizze: ${r.sem_par.join(", ")}.`;
    avisar(msg, r.sem_par.length > 0);
    sessionStorage.removeItem("cf_sync_falhou");
    if (document.querySelector("dialog.gaveta[open]")) SYNC_PENDENTE = true; // não apaga uma edição em andamento
    else abrir();
  } catch (e) {
    if (!/Configure|em andamento/.test(e.message)) sessionStorage.setItem("cf_sync_falhou", e.message);
    if (!silencioso || !/Configure/.test(e.message)) avisar(e.message, true);
  } finally {
    sincronizando = false;
    bt.disabled = false;
    bt.textContent = "Atualizar do Organizze";
    infoSync();
  }
}

$("#btSync").onclick = () => atualizarOrganizze();

// Ao abrir: se os dados não forem de hoje, atualiza sozinho (uma vez por dia por janela, para não entrar em loop se a API falhar).
window.addEventListener("DOMContentLoaded", async () => {
  if (!(await window.CF_SESSAO)) return; // sem entrar, não há o que sincronizar
  const e = await infoSync();
  const chave = `cf_auto_${hojeISO()}`; // semanal.js (carregado antes): data local
  if (e && e.precisa_atualizar && !sessionStorage.getItem(chave)) {
    sessionStorage.setItem(chave, "1");
    atualizarOrganizze({ silencioso: true });
  }
});

// ---------- Configurações
PAGINAS.config = async (el) => {
  const e = await api("/api/organizze/estado");
  el.innerHTML = `<h1>Configurações</h1>
    <p class="sub">O e-mail e o token ficam no Gerenciador de Credenciais do Windows, nunca no banco do app. O app só lê o Organizze.</p>
    <div class="painel">
      <h2>Organizze</h2>
      <div class="linha-campos">
        <label class="campo">E-mail da conta<input id="email" type="email" value="${esc(e.email)}" class="larg-g" autocomplete="off"></label>
        <label class="campo">Token da API<input id="token" type="password" placeholder="${e.tem_token ? "•••••• (salvo; deixe vazio para manter)" : "cole o token aqui"}" class="larg-gg" autocomplete="off"></label>
        <button class="primario" id="btSalvarCred">Salvar</button>
        <button id="btTestar" ${e.configurado ? "" : "disabled"}>Testar conexão</button>
        <button id="btRemover" ${e.configurado ? "" : "disabled"}>Remover</button>
      </div>
      <p class="muted">O token é gerado em app.organizze.com.br, em Configurações &gt; API keys. Última atualização: ${quandoBR(e.ultima)}.</p>
      ${sessionStorage.getItem("cf_sync_falhou") ? `<p class="neg">A última tentativa falhou: ${esc(sessionStorage.getItem("cf_sync_falhou"))}</p>` : ""}
      <div id="resTeste"></div>
    </div>
    <div class="painel" id="painelCategorias"></div>
    <div class="painel" id="painelPessoas"></div>
    <div class="painel" id="painelDados"></div>`;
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
      <div class="acoes"><input id="pastaExtra" type="text" placeholder="Caminho completo da pasta" value="${esc(d.extra.pasta || "")}">
        <button id="btEscolherExtra">Escolher pasta…</button>
        <button class="primario" id="btSalvarExtra">Salvar</button>
        <button id="btAgoraExtra" ${d.extra.pasta ? "" : "disabled"}>Fazer backup agora</button></div>
      ${d.extra.pasta ? (d.extra.existe
        ? `<p>${plural(d.extra.qtd, "arquivo", "arquivos")} na pasta${d.extra.ultimo ? `, último backup ${quandoBR(d.extra.ultimo)}` : ""}.</p>`
        : `<p class="neg">A pasta não está acessível agora. O backup local continua normal.</p>`) : ""}
      <h3>Restaurar de um backup</h3>
      <p class="muted">Use depois de formatar o computador: instale o app, escolha a pasta do backup (já sincronizada) e o dia. Antes de restaurar, o app guarda uma cópia dos dados atuais na pasta de backups.</p>
      <div class="acoes"><input id="pastaRest" type="text" placeholder="Pasta com os backups" value="${esc(d.extra.pasta || "")}">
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
      catch (e) { avisar(e.message, true); }
    };
    $("#btAgoraExtra", el).onclick = async () => {
      try { await api("/api/backup_extra/agora", { json: {} }); avisar("Backup feito."); abrir(); }
      catch (e) { avisar(e.message, true); }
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
          if (!confirm("Substituir TODOS os dados atuais pelos desse backup? Uma cópia dos dados atuais fica guardada na pasta de backups.")) return;
          try {
            await api("/api/restaurar", { json: { pasta, nome: bt.dataset.nome } });
            avisar("Backup restaurado.");
            setTimeout(() => location.reload(), 800);
          } catch (e) { avisar(e.message, true); }
        });
      } catch (e) { avisar(e.message, true); }
    };
    $("#btPastaBk", el).onclick = () => api("/api/abrir_pasta", { json: { qual: "backups" } }).catch((e) => avisar(e.message, true));
    $("#btExportar", el).onclick = async () => {
      try {
        const r = await api("/api/exportar", { json: {} });
        $("#resExport", el).innerHTML = `Salvo em <code>${esc(r.arquivo)}</code> <button class="mini" id="btPastaExp">abrir pasta</button>`;
        $("#btPastaExp", el).onclick = () => api("/api/abrir_pasta", { json: { qual: "exportacao" } });
      } catch (e) { avisar(e.message, true); }
    };
  });
  $("#btSalvarCred", el).onclick = async () => {
    try {
      await api("/api/organizze/credenciais", { json: { email: $("#email", el).value, token: $("#token", el).value } });
      avisar("Credenciais salvas no Gerenciador de Credenciais do Windows.");
      abrir(); infoSync();
    } catch (err) { avisar(err.message, true); }
  };
  $("#btRemover", el).onclick = async () => {
    if (!confirm("Remover o e-mail e o token do Organizze deste computador?")) return;
    await api("/api/organizze/remover", { json: {} });
    avisar("Credenciais removidas.");
    abrir(); infoSync();
  };
  $("#btTestar", el).onclick = async () => {
    const box = $("#resTeste", el);
    box.innerHTML = '<p class="muted">Testando…</p>';
    try {
      const r = await api("/api/organizze/testar", { json: {} });
      box.innerHTML = `<p><span class="etiqueta ok">conexão ok</span> Cartões no Organizze: ${r.cartoes_organizze.map(esc).join(", ") || "nenhum"}.</p>
        <table><thead><tr><th>Cartão no app (fonte Organizze)</th><th>Cartão no Organizze</th></tr></thead><tbody>
        ${r.pares.map((p) => `<tr><td>${esc(p.local)}</td><td>${p.organizze ? esc(p.organizze) : '<span class="etiqueta erro">sem par: renomeie para ficar parecido</span>'}</td></tr>`).join("")}
        </tbody></table>`;
    } catch (err) { box.innerHTML = `<p class="neg">${esc(err.message)}</p>`; }
  };
};

// ---------- Compras da fatura (clique no cartão do Controle Semanal)
async function abrirCompras(cartaoId, ano, mes, nome) {
  const dlg = $("#dlgGlobal");
  try {
    const r = await api(`/api/fatura?cartao_id=${cartaoId}&ano=${ano}&mes=${mes}`);
    const total = r.fatura ? r.fatura.total_cents : 0;
    dlg.innerHTML = `<div class="dlg-corpo">
      <h2>${esc(nome)} · fatura de ${NOMES_MES[mes - 1]}/${ano}</h2>
      ${r.fatura ? `<p class="muted">Vencimento ${dataBR(r.fatura.vencimento)} · fechamento ${dataBR(r.fatura.fechamento) || "—"} · total <b>${fmt(total)}</b> · fonte ${r.fatura.fonte === "organizze" ? "Organizze" : "importação"}</p>`
        : '<p class="muted">Sem dados desta fatura. Atualize do Organizze ou importe o arquivo da fatura.</p>'}
      ${r.categorias.map((g) => `<details class="compras-cat"><summary><span>${esc(g.categoria)} <span class="muted">(${g.compras.length})</span></span><b>${fmt(g.total)}</b></summary>
        <table><tbody>${g.compras.map((c) => `<tr><td>${dataBR(c.data)}</td><td>${esc(c.descricao)}${c.parcela ? ` <span class="muted">${esc(c.parcela)}</span>` : ""}</td><td class="num">${fmt(c.valor_cents)}</td></tr>`).join("")}</tbody></table>
      </details>`).join("")}
      <div class="acoes fim"><button id="fecharDlg">Fechar</button></div></div>`;
    $("#fecharDlg", dlg).onclick = () => dlg.close();
    dlg.showModal();
  } catch (e) { avisar(e.message, true); }
}
