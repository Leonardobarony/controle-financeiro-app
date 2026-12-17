"use strict";
// Entrada no app: cadastro do dono (primeira abertura), e-mail e senha, quem está logado e as pessoas do app.
// Roda antes das telas: enquanto ninguém entrou, nada de dados é pedido ao servidor.
let USUARIO = null;
const INICIAL = (nome) => (String(nome || "?").trim()[0] || "?").toUpperCase();

function campoSenha(id, rotulo, extra = "") {
  return `<label class="campo">${rotulo}
    <span class="senha-box"><input id="${id}" type="password" autocomplete="${extra || "current-password"}">
    <button type="button" class="mini ver-senha" data-ver="${id}" aria-label="Mostrar a senha" aria-pressed="false">Mostrar</button></span></label>`;
}
function ligarVerSenha(raiz) {
  raiz.querySelectorAll("[data-ver]").forEach((b) => b.onclick = () => {
    const i = raiz.querySelector(`#${b.dataset.ver}`);
    const mostrar = i.type === "password";
    i.type = mostrar ? "text" : "password";
    b.textContent = mostrar ? "Ocultar" : "Mostrar";
    b.setAttribute("aria-pressed", String(mostrar));
    b.setAttribute("aria-label", mostrar ? "Ocultar a senha" : "Mostrar a senha");
  });
}

function cartaoPessoa(c, tag = "button") {
  return `<${tag} type="button" class="pessoa" ${tag === "button" ? `data-id="${esc(c.id)}"` : ""}>
      <span class="avatar" aria-hidden="true">${esc(INICIAL(c.nome))}</span>
      <span class="quem"><b>${esc(c.nome)}</b><small>${esc(c.email)}</small></span></${tag}>`;
}

async function entrarCom(corpo, caminho, erro, ok) {
  erro.hidden = true;
  ok.disabled = true;
  try {
    const u = await api(caminho, { json: corpo });
    if (u.id) localStorage.setItem("cf_ultimo_acesso", u.id);
    const abrirApp = () => {
      sessionStorage.clear(); // filtro, avisos do dia: nada da pessoa anterior
      location.hash = "#inicio";
      location.reload();
    };
    if (u.codigo_recuperacao) telaCodigo(u.codigo_recuperacao, abrirApp, "Conta criada"); // o dono guarda o código antes de seguir
    else abrirApp();
    return u;
  } catch (e) {
    erro.textContent = e.message;
    erro.hidden = false;
    ok.disabled = false;
  }
}

/** Código de recuperação do dono: aparece uma única vez, então só segue depois de "Guardei". */
function htmlCodigo(codigo, titulo) {
  return `<h1>${esc(titulo)}</h1>
      <p class="sub">Este é o seu <b>código de recuperação</b>. Se você esquecer a senha, é ele que deixa você escolher outra. O app não guarda o código, só uma marca dele: <b>ele não aparece de novo</b>.</p>
      <div class="codigo-rec" id="codigoRec" aria-label="Código de recuperação">${esc(codigo)}</div>
      <div class="acoes"><button type="button" id="btCopiarCodigo">Copiar</button><span class="muted" id="copiado" role="status"></span></div>
      <p class="muted">Anote ou imprima e guarde fora do computador (cofre, gaveta). Quem tiver o código e o seu e-mail consegue trocar a sua senha.</p>
      <label class="marca-ok"><input type="checkbox" id="guardei"> Guardei o código num lugar seguro</label>`;
}
function ligarCodigo(raiz, codigo) {
  $("#btCopiarCodigo", raiz).onclick = async () => {
    try { await navigator.clipboard.writeText(codigo); $("#copiado", raiz).textContent = "Copiado."; }
    catch { $("#copiado", raiz).textContent = "Não consegui copiar: anote o código."; }
  };
}
function telaCodigo(codigo, continuar, titulo = "Guarde o código de recuperação") {
  const box = $("#entrada");
  box.hidden = false;
  document.body.classList.add("sem-entrada");
  box.innerHTML = `<div class="cartao-entrada">${MARCA_ENTRADA}${htmlCodigo(codigo, titulo)}
      <button class="primario" id="btContinuar" disabled>Continuar</button></div>`;
  ligarCodigo(box, codigo);
  $("#guardei", box).onchange = (e) => { $("#btContinuar", box).disabled = !e.target.checked; };
  $("#btContinuar", box).onclick = continuar;
}
function dialogoCodigo(codigo, titulo) {
  const dlg = $("#dlgGlobal");
  dlg.innerHTML = `<div class="dlg-conta">${htmlCodigo(codigo, titulo)}
      <div class="acoes fim"><button class="primario" id="btFecharCodigo" disabled>Fechar</button></div></div>`;
  ligarCodigo(dlg, codigo);
  $("#guardei", dlg).onchange = (e) => { $("#btFecharCodigo", dlg).disabled = !e.target.checked; };
  $("#btFecharCodigo", dlg).onclick = () => dlg.close();
  dlg.oncancel = (e) => e.preventDefault(); // só fecha depois de "Guardei"
  dlg.addEventListener("close", () => { dlg.oncancel = null; }, { once: true }); // os outros diálogos voltam a fechar com Esc
  dlg.showModal();
}

const MARCA_ENTRADA = '<div class="marca"><span class="monograma" aria-hidden="true">CF</span><b>Controle Financeiro</b></div>';

// Primeira abertura: o dono cria a conta (nome, e-mail e senha).
function telaCadastro(s) {
  const box = $("#entrada");
  box.innerHTML = `<form class="cartao-entrada" id="formEntrada" novalidate>
      ${MARCA_ENTRADA}
      <h1>Crie a sua conta</h1>
      <p class="sub">Você será o dono do app neste computador e poderá cadastrar outras pessoas.${s.banco_antigo ? " Os dados que já estão no app passam para esta conta." : ""}</p>
      <label class="campo">Nome<input id="enNome" autocomplete="name" maxlength="60"></label>
      <label class="campo">E-mail<input id="enEmail" type="email" autocomplete="username"></label>
      ${campoSenha("enSenha", "Senha", "new-password")}
      <p class="muted">A senha precisa ter pelo menos ${s.senha_min} caracteres. O e-mail só identifica você: o app funciona sem internet e não envia nada para fora.</p>
      <p class="neg" id="enErro" role="alert" hidden></p>
      <button class="primario" id="enOk" type="submit">Criar conta e entrar</button>
    </form>`;
  ligarVerSenha(box);
  $("#enNome", box).focus();
  $("#formEntrada", box).onsubmit = (ev) => {
    ev.preventDefault();
    entrarCom({ nome: $("#enNome", box).value, email: $("#enEmail", box).value, senha: $("#enSenha", box).value },
      "/api/dono", $("#enErro", box), $("#enOk", box));
  };
}

// Depois do cadastro: escolhe quem está entrando (a lista só aparece se houver mais de uma pessoa)
// e digita só a senha. A última pessoa que entrou vem primeiro.
function telaEscolha(s) {
  const box = $("#entrada");
  const ultimo = localStorage.getItem("cf_ultimo_acesso");
  const contas = [...s.contas].sort((a, b) => (b.id === ultimo) - (a.id === ultimo));
  const senhaDe = (c) => {
    box.innerHTML = `<form class="cartao-entrada" id="formEntrada" novalidate>
        ${MARCA_ENTRADA}
        <h1>Olá, ${esc(c.nome)}</h1>
        ${cartaoPessoa(c, "div")}
        <input type="hidden" id="enEmail" value="${esc(c.email)}" autocomplete="username">
        ${campoSenha("enSenha", "Senha")}
        <p class="neg" id="enErro" role="alert" hidden></p>
        <button class="primario" id="enOk" type="submit">Entrar</button>
        ${c.dono ? '<button type="button" class="link" id="enEsqueci">Esqueci a minha senha</button>'
          : '<p class="muted centro">Esqueceu a senha? Peça ao dono do app para redefinir.</p>'}
        ${contas.length > 1 ? '<button type="button" class="link" id="enOutra">Entrar como outra pessoa</button>' : ""}
      </form>`;
    ligarVerSenha(box);
    $("#enSenha", box).focus();
    const outra = $("#enOutra", box);
    if (outra) outra.onclick = escolher;
    const esqueci = $("#enEsqueci", box);
    if (esqueci) esqueci.onclick = () => recuperar(c);
    $("#formEntrada", box).onsubmit = (ev) => {
      ev.preventDefault();
      entrarCom({ email: c.email, senha: $("#enSenha", box).value }, "/api/entrar", $("#enErro", box), $("#enOk", box));
    };
  };
  // dono que esqueceu a senha: o código de recuperação deixa escolher outra (e vem um código novo)
  const recuperar = (c) => {
    box.innerHTML = `<form class="cartao-entrada" id="formRec" novalidate>
        ${MARCA_ENTRADA}
        <h1>Recuperar a senha</h1>
        ${cartaoPessoa(c, "div")}
        <label class="campo">Código de recuperação<input id="rcCodigo" autocomplete="off" placeholder="XXXX-XXXX-XXXX-XXXX" spellcheck="false"></label>
        ${campoSenha("rcNova", "Nova senha", "new-password")}
        <p class="muted">Sem o código, só é possível recuperar os dados por um backup (veja a Ajuda).</p>
        <p class="neg" id="rcErro" role="alert" hidden></p>
        <button class="primario" id="rcOk" type="submit">Trocar a senha</button>
        <button type="button" class="link" id="rcVoltar">Voltar</button>
      </form>`;
    ligarVerSenha(box);
    $("#rcCodigo", box).focus();
    $("#rcVoltar", box).onclick = () => senhaDe(c);
    $("#formRec", box).onsubmit = async (ev) => {
      ev.preventDefault();
      const erro = $("#rcErro", box), ok = $("#rcOk", box);
      erro.hidden = true;
      ok.disabled = true;
      try {
        const r = await api("/api/recuperar", { json: { email: c.email, codigo: $("#rcCodigo", box).value, nova: $("#rcNova", box).value } });
        telaCodigo(r.codigo_recuperacao, () => senhaDe(c), "Senha trocada: guarde o novo código");
      } catch (e) { erro.textContent = e.message; erro.hidden = false; ok.disabled = false; }
    };
  };
  const escolher = () => {
    box.innerHTML = `<div class="cartao-entrada">
        ${MARCA_ENTRADA}
        <h1>Quem está usando?</h1>
        <p class="sub">Escolha a sua conta e digite a senha.</p>
        <div class="pessoas">${contas.map((c) => cartaoPessoa(c)).join("")}</div>
      </div>`;
    box.querySelectorAll(".pessoa").forEach((b) => b.onclick = () => senhaDe(contas.find((c) => c.id === b.dataset.id)));
    box.querySelector(".pessoa").focus();
  };
  if (contas.length === 1) senhaDe(contas[0]); else escolher();
}

function telaEntrada(s) {
  document.body.classList.add("sem-entrada");
  $("#entrada").hidden = false;
  if (s.primeira_abertura) telaCadastro(s); else telaEscolha(s);
}

// Resolve com o usuário logado, ou fica na tela de entrada (e não resolve) até entrar.
window.CF_SESSAO = (async () => {
  let s;
  try { s = await api("/api/sessao"); } catch { return null; }
  if (s.usuario) {
    USUARIO = s.usuario;
    mostrarContaLateral();
    try { aplicarTema((await api("/api/tema")).tema); } catch { /* fica no claro */ }
    if (USUARIO.trocar_senha) dialogoNovaSenha();
    return s.usuario;
  }
  telaEntrada(s);
  return null;
})();

// o tema é da conta: aplicado ao entrar (a tela de entrada é sempre clara)
function aplicarTema(tema) { document.documentElement.dataset.tema = tema; }

function mostrarContaLateral() {
  const c = $("#contaLateral");
  if (!c || !USUARIO) return;
  c.hidden = false;
  c.innerHTML = `<span class="avatar" aria-hidden="true">${esc(INICIAL(USUARIO.nome))}</span>
    <span class="quem"><b>${esc(USUARIO.nome)}</b></span>
    <button type="button" class="mini" id="btSairLateral">Sair</button>`;
  $("#btSairLateral").onclick = sair;
}

/** Depois de o dono redefinir a senha: a pessoa escolhe a dela antes de usar o app (não dá para fechar). */
function dialogoNovaSenha() {
  const dlg = $("#dlgGlobal");
  dlg.innerHTML = `<form method="dialog" class="dlg-conta" id="formNova" novalidate>
      <h2>Escolha a sua senha</h2>
      <p>O dono do app definiu uma senha provisória para você. Escolha agora a sua, que só você conhece.</p>
      ${campoSenha("nvSenha", "Nova senha", "new-password")}
      <p class="muted">Pelo menos 8 caracteres.</p>
      <p class="neg" id="nvErro" role="alert" hidden></p>
      <div class="acoes fim"><button type="button" id="nvSair">Sair</button><button class="primario" type="submit">Salvar a senha</button></div>
    </form>`;
  ligarVerSenha(dlg);
  dlg.oncancel = (e) => e.preventDefault();
  $("#nvSair", dlg).onclick = sair;
  $("#formNova", dlg).onsubmit = async (ev) => {
    ev.preventDefault();
    try {
      await api("/api/usuarios/nova_senha", { json: { nova: $("#nvSenha", dlg).value } });
      USUARIO.trocar_senha = false;
      dlg.oncancel = null;
      dlg.close();
      avisar("Senha definida.");
    } catch (e) { const er = $("#nvErro", dlg); er.textContent = e.message; er.hidden = false; }
  };
  dlg.showModal();
  $("#nvSenha", dlg).focus();
}

async function sair() {
  try { await api("/api/sair", { json: {} }); } catch { /* já saiu */ }
  sessionStorage.clear();
  USUARIO = null; // a página recarrega já na tela de entrada
  location.reload();
}

/** Canto superior direito do Início: nome e e-mail de quem está logado, com menu. */
function chipUsuario() {
  if (!USUARIO) return "";
  return `<div class="chip-usuario">
    <button type="button" class="chip-btn" id="btChip" popovertarget="menuChip" style="anchor-name: --chip" aria-label="Conta de ${esc(USUARIO.nome)}">
      <span class="avatar" aria-hidden="true">${esc(INICIAL(USUARIO.nome))}</span>
      <span class="quem"><b>${esc(USUARIO.nome)}</b><small>${esc(USUARIO.email)}</small></span>
    </button>
    <div id="menuChip" class="menu-chip" popover style="position-anchor: --chip">
      <button type="button" data-chip="senha" popovertarget="menuChip" popovertargetaction="hide">Trocar a minha senha</button>
      <button type="button" data-chip="sair" popovertarget="menuChip" popovertargetaction="hide">Sair</button>
    </div></div>`;
}
function ligarChip(el) {
  el.querySelectorAll("[data-chip]").forEach((b) => b.onclick = () => (b.dataset.chip === "sair" ? sair() : dialogoSenha()));
}

function dialogoSenha() {
  const dlg = $("#dlgGlobal");
  dlg.innerHTML = `<form method="dialog" class="dlg-conta" id="formSenha" novalidate>
      <h2>Trocar a minha senha</h2>
      ${campoSenha("snAtual", "Senha atual")}${campoSenha("snNova", "Nova senha", "new-password")}
      <p class="muted">Pelo menos 8 caracteres.</p>
      <p class="neg" id="snErro" role="alert" hidden></p>
      <div class="acoes fim"><button type="button" id="snCancelar">Cancelar</button><button class="primario" id="snOk" type="submit">Trocar senha</button></div>
    </form>`;
  ligarVerSenha(dlg);
  $("#snCancelar", dlg).onclick = () => dlg.close();
  $("#formSenha", dlg).onsubmit = async (ev) => {
    ev.preventDefault();
    try {
      await api("/api/usuarios/senha", { json: { atual: $("#snAtual", dlg).value, nova: $("#snNova", dlg).value } });
      dlg.close();
      avisar("Senha trocada.");
    } catch (e) { const er = $("#snErro", dlg); er.textContent = e.message; er.hidden = false; }
  };
  dlg.showModal();
  $("#snAtual", dlg).focus();
}

/** Excluir uma conta: o dono exclui as outras; cada pessoa exclui a própria. Pede a senha de quem está logado e o e-mail da conta. */
function dialogoExcluir(alvo) {
  const minha = alvo.id === USUARIO.id;
  const dlg = $("#dlgGlobal");
  dlg.innerHTML = `<form method="dialog" class="dlg-conta" id="formExcluir" novalidate>
      <h2>${minha ? "Excluir a minha conta" : `Excluir a conta de ${esc(alvo.nome)}`}</h2>
      <p>${minha
        ? "Os seus dados (orçamento, faturas e backups) deixam de aparecer no app e você sai agora."
        : `Os dados de ${esc(alvo.nome)} (orçamento, faturas e backups) deixam de aparecer no app. Essa pessoa não consegue mais entrar.`}
        Os arquivos ficam guardados na pasta <code>usuarios_excluidos</code> do app, e o dono pode recuperá-los ou apagá-los por lá.</p>
      <label class="campo">Para confirmar, digite o e-mail da conta (${esc(alvo.email)})<input id="exEmail" autocomplete="off"></label>
      ${campoSenha("exSenha", minha ? "A sua senha" : "A sua senha (do dono)")}
      <p class="neg" id="exErro" role="alert" hidden></p>
      <div class="acoes fim"><button type="button" id="exCancelar">Cancelar</button><button class="perigo cheio" id="exOk" type="submit">Excluir a conta</button></div>
    </form>`;
  ligarVerSenha(dlg);
  $("#exCancelar", dlg).onclick = () => dlg.close();
  $("#formExcluir", dlg).onsubmit = async (ev) => {
    ev.preventDefault();
    try {
      const r = await api("/api/usuarios/excluir", { json: { id: alvo.id, email: $("#exEmail", dlg).value, senha: $("#exSenha", dlg).value } });
      dlg.close();
      if (r.saiu) { sessionStorage.clear(); USUARIO = null; location.reload(); return; }
      avisar("Conta excluída.");
      painelPessoas($("#conteudo"));
    } catch (e) { const er = $("#exErro", dlg); er.textContent = e.message; er.hidden = false; }
  };
  dlg.showModal();
  $("#exEmail", dlg).focus();
}

/** O dono define uma senha provisória para quem esqueceu a dela. */
function dialogoRedefinir(alvo) {
  const dlg = $("#dlgGlobal");
  dlg.innerHTML = `<form method="dialog" class="dlg-conta" id="formRedef" novalidate>
      <h2>Redefinir a senha de ${esc(alvo.nome)}</h2>
      <p>Defina uma senha provisória e passe para a pessoa. No próximo acesso ela escolhe a dela, e você não vê a senha nova.</p>
      ${campoSenha("rdNova", "Senha provisória", "new-password")}
      ${campoSenha("rdSenha", "A sua senha (do dono)")}
      <p class="neg" id="rdErro" role="alert" hidden></p>
      <div class="acoes fim"><button type="button" id="rdCancelar">Cancelar</button><button class="primario" type="submit">Redefinir</button></div>
    </form>`;
  ligarVerSenha(dlg);
  $("#rdCancelar", dlg).onclick = () => dlg.close();
  $("#formRedef", dlg).onsubmit = async (ev) => {
    ev.preventDefault();
    try {
      await api("/api/usuarios/redefinir", { json: { id: alvo.id, nova: $("#rdNova", dlg).value, senha: $("#rdSenha", dlg).value } });
      dlg.close();
      avisar(`Senha de ${alvo.nome} redefinida. Ela escolhe a nova ao entrar.`);
    } catch (e) { const er = $("#rdErro", dlg); er.textContent = e.message; er.hidden = false; }
  };
  dlg.showModal();
  $("#rdNova", dlg).focus();
}

/** Gera (ou troca) o código de recuperação do dono; pede a senha e mostra o código uma vez. */
function dialogoGerarCodigo() {
  const dlg = $("#dlgGlobal");
  dlg.innerHTML = `<form method="dialog" class="dlg-conta" id="formCod" novalidate>
      <h2>Gerar código de recuperação</h2>
      <p>Se já existir um código, ele deixa de valer.</p>
      ${campoSenha("cdSenha", "A sua senha")}
      <p class="neg" id="cdErro" role="alert" hidden></p>
      <div class="acoes fim"><button type="button" id="cdCancelar">Cancelar</button><button class="primario" type="submit">Gerar código</button></div>
    </form>`;
  ligarVerSenha(dlg);
  $("#cdCancelar", dlg).onclick = () => dlg.close();
  $("#formCod", dlg).onsubmit = async (ev) => {
    ev.preventDefault();
    try {
      const r = await api("/api/usuarios/codigo", { json: { senha: $("#cdSenha", dlg).value } });
      USUARIO.tem_codigo = true;
      dlg.close();
      dialogoCodigo(r.codigo_recuperacao, "Novo código de recuperação");
      painelPessoas($("#conteudo"));
    } catch (e) { const er = $("#cdErro", dlg); er.textContent = e.message; er.hidden = false; }
  };
  dlg.showModal();
  $("#cdSenha", dlg).focus();
}

/** Configurações: pessoas do app (só o dono vê e cadastra). */
async function painelPessoas(el) {
  if (!USUARIO) return;
  const caixa = el.querySelector("#painelPessoas");
  if (!caixa) return;
  const meu = `<p class="muted">Você entrou como <b>${esc(USUARIO.nome)}</b> (${esc(USUARIO.email)}).
      <button type="button" id="btMinhaSenha" class="mini">Trocar a minha senha</button></p>`;
  if (!USUARIO.dono) {
    caixa.innerHTML = `<h2>Sua conta</h2>${meu}
      <p class="muted">Se não quiser mais usar o app, você pode excluir a sua conta. <button type="button" class="mini perigo" id="btExcluirMinha">Excluir a minha conta</button></p>`;
    $("#btMinhaSenha", caixa).onclick = dialogoSenha;
    $("#btExcluirMinha", caixa).onclick = () => dialogoExcluir(USUARIO);
    return;
  }
  const lista = await api("/api/usuarios");
  caixa.innerHTML = `<h2>Pessoas</h2>${meu}
    <div class="tabela"><table><thead><tr><th>Nome</th><th>E-mail</th><th class="col-acoes"></th></tr></thead><tbody>
      ${lista.map((u) => `<tr><td>${esc(u.nome)}</td><td>${esc(u.email)}</td><td class="col-acoes">${u.dono ? '<span class="etiqueta">dono</span>' : `<button type="button" class="mini" data-redefinir="${esc(u.id)}" aria-label="Redefinir a senha de ${esc(u.nome)}">Redefinir senha</button> <button type="button" class="mini perigo" data-excluir="${esc(u.id)}" aria-label="Excluir a conta de ${esc(u.nome)}">Excluir</button>`}</td></tr>`).join("")}
    </tbody></table></div>
    <h3>Código de recuperação</h3>
    <p class="${USUARIO.tem_codigo ? "muted" : ""}">${USUARIO.tem_codigo
      ? "Você tem um código de recuperação. Se perder o papel, gere outro (o anterior deixa de valer)."
      : "<b>Você ainda não tem um código de recuperação.</b> Sem ele, se esquecer a senha só um backup recupera os seus dados."}
      <button type="button" class="mini ${USUARIO.tem_codigo ? "" : "primario"}" id="btGerarCodigo">Gerar ${USUARIO.tem_codigo ? "novo código" : "o código"}</button></p>
    <h3>Cadastrar outra pessoa</h3>
    <form class="linha-campos" id="formPessoa" novalidate>
      <label class="campo">Nome<input id="pnNome" maxlength="60" autocomplete="off"></label>
      <label class="campo">E-mail<input id="pnEmail" type="email" autocomplete="off"></label>
      ${campoSenha("pnSenha", "Senha inicial", "new-password")}
      <button class="primario" type="submit">Cadastrar</button>
    </form>
    <p class="muted">Cada pessoa vê só os próprios dados e pode trocar a senha depois de entrar.</p>`;
  ligarVerSenha(caixa);
  $("#btMinhaSenha", caixa).onclick = dialogoSenha;
  caixa.querySelectorAll("[data-redefinir]").forEach((b) => b.onclick = () => dialogoRedefinir(lista.find((u) => u.id === b.dataset.redefinir)));
  $("#btGerarCodigo", caixa).onclick = dialogoGerarCodigo;
  caixa.querySelectorAll("[data-excluir]").forEach((b) => b.onclick = () => dialogoExcluir(lista.find((u) => u.id === b.dataset.excluir)));
  $("#formPessoa", caixa).onsubmit = async (ev) => {
    ev.preventDefault();
    try {
      await api("/api/usuarios/cadastrar", { json: { nome: $("#pnNome", caixa).value, email: $("#pnEmail", caixa).value, senha: $("#pnSenha", caixa).value } });
      avisar("Pessoa cadastrada.");
      painelPessoas(el);
    } catch (e) {
      erroNoCampo(caixa, e.message, [[/nome da pessoa/i, "#pnNome"], [/e-mail/i, "#pnEmail"], [/senha/i, "#pnSenha"]]);
    }
  };
}
