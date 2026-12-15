# PRD: Vários usuários no mesmo PC (entrada com e-mail e senha, offline)

**Versão:** 0.4 · **Data:** 15/12/2026 · **Status:** fases 1 e 2 implementadas (15/12/2026); fases 3 e 4 não planejadas (Organizze removido e Google dispensado)
**App:** Controle Financeiro (`C:\dev\Controle_Financeiro`) · Python + servidor local + SQLite + pywebview

## 1. Problema

O app foi feito para uma pessoa só. Há um único banco
(`%LOCALAPPDATA%\ControleFinanceiro\controle_financeiro.db`), um único token do Organizze no
Gerenciador de Credenciais (serviço `ControleFinanceiro.Organizze`) e uma única pasta de backups.
Se outra pessoa usar o mesmo PC, vai ver, alterar ou apagar o orçamento, as faturas e os backups da
primeira.

## 2. Objetivo

Várias pessoas usam o app no mesmo PC, **todas na mesma conta do Windows**. O app abre bloqueado:
cada pessoa entra com o **e-mail e a senha** que cadastrou, e vê só os próprios dados. Tudo offline,
sem cadastro em serviço de terceiros. Quem já usa o app não perde nada: o banco atual vira o da
primeira conta (a do dono).

Premissa: uso doméstico. O e-mail é só o identificador de entrada (não é verificado) e a proteção
vem da senha; aceita-se que quem domina o Windows consegue abrir os arquivos por fora (ver seção 4).

## 3. Análise das opções de entrada

| Opção | Funciona offline | Custo / cadastro | Encaixe num app Windows local | Veredito |
|---|---|---|---|---|
| **E-mail e senha locais (cadastro no app)** | Sim | Nenhum | Total: nada sai do PC; não exige contas do Windows separadas | **Escolhida (fases 1 a 3)** |
| Entrar com Google | Não (precisa de internet no login) | Projeto no Google Cloud, tela de consentimento, client id | Possível (OAuth no navegador com PKCE), com refresh token para guardar | Opcional, fase futura (4) |
| Entrar com Apple | Não | Conta Apple Developer paga (US$ 99/ano) | Fraco: pensado para iOS e web | Descartada |
| Contas separadas do Windows | Sim | Nenhum | Já isolam banco e keyring, mas cada pessoa precisaria de login próprio no Windows | **Não exigida**; fica só como opção para sigilo forte |

Por que não começar por Google ou Apple: o app é uma janela com servidor em `127.0.0.1`, e a pergunta
que ele precisa responder é "quem está usando este PC agora". Login online traria dependência de
terceiro para abrir dados financeiros, exigiria internet e cadastros externos, e guardaria um token de
longa duração no PC, sem ganho de segurança sobre os dados que já estão no disco.

## 4. Limites do modelo (uso doméstico, aceitos)

- E-mail e senha **separam pessoas dentro do app, não criptografam**. Quem sabe onde ficam os
  arquivos na conta do Windows consegue abrir os `.db` por fora do app.
- O e-mail **não é verificado** (offline: não há como mandar link de confirmação). Serve para
  identificar a pessoa; quem garante o acesso é a senha.
- Não há "esqueci minha senha" por e-mail. A recuperação é feita pelo dono (ver 5.7).
- O keyring é por conta do Windows. O isolamento do token do Organizze entre pessoas é feito pelo
  app (serviço com o id da conta).
- Sigilo forte contra quem tem acesso ao Windows exigiria criptografar cada banco (SQLCipher) ou
  contas do Windows separadas: fora do escopo (ver seção 8).

## 5. O que muda

Decisões tomadas: entrada com e-mail e senha cadastrados no app, um banco por conta, tudo por conta
(banco, backups, importações e token do Organizze), migração do banco atual para a conta do dono.

1. **Estrutura de pastas.** Em `%LOCALAPPDATA%\ControleFinanceiro`:
   - `usuarios.json`: lista de contas (`id`, `nome`, `email` normalizado em minúsculas, `dono`
     verdadeiro/falso, sal e hash da senha com parâmetros do `scrypt`; nunca a senha);
   - `usuarios\<id>\controle_financeiro.db` e `usuarios\<id>\backups\` (inclui `importacoes`);
   - `app.log` continua na raiz.
2. **`app/caminhos.py`.** `pasta_dados()`, `arquivo_banco()` e `pasta_backups()` são o único ponto
   que decide caminhos (usados por `db.conectar`, `backup.py` e `api_painel.py`). Passam a resolver
   pela pasta da **conta que entrou**. `CF_DADOS` continua sendo a raiz (testes e demonstração). Sem
   ninguém logado, quem pedir o banco recebe erro claro, nunca o banco de outra conta.
3. **Novo `app/usuarios.py`** (regras, `ValueError` em erro): cadastrar, entrar, sair, trocar senha,
   renomear, excluir, redefinir senha (pelo dono), limite de tentativas e migração do banco antigo.
   Validações: e-mail com formato válido e único (sem diferenciar maiúsculas), nome obrigatório,
   senha com no mínimo 8 caracteres.
4. **Novo `app/api_usuarios.py`** (rotas `/api/usuarios*` e `/api/sessao`), importado em
   `app/servidor.py`. Captura `ValueError` e relança como `api.ErroUsuario`.
5. **`app/servidor.py`.**
   - `_con()` guarda a conexão por thread em `_local`: passa a ter a conta como parte da chave e
     descarta as conexões ao sair ou trocar de conta.
   - Toda rota `/api/` exige sessão, exceto as de entrada e cadastro. `importar_fatura.completar_fixas`,
     que roda antes de toda rota, só roda depois de entrar.
   - `_backups_diarios` roda ao entrar em cada conta, não só ao abrir o app.
   - O `X-Token` por abertura continua. A sessão da conta é adicional e fica só em memória (nada de
     senha gravada, nada de "lembrar de mim" no disco).
6. **Senha.** `hashlib.scrypt` (biblioteca padrão, sem dependência nova), sal por conta, comparação em
   tempo constante (`hmac.compare_digest`). Limite de tentativas com espera crescente por e-mail
   (proposta: 5 erros, depois 30 s, dobrando), sem travar as outras contas. Mensagem de erro igual
   para e-mail inexistente e senha errada ("E-mail ou senha incorretos").
7. **Quem manda em quem.** A primeira conta cadastrada é a do **dono**. Só o dono cria e exclui contas
   e redefine a senha de outra conta (a pessoa define uma nova no próximo acesso; os dados dela
   continuam intactos e o dono nunca vê a senha antiga). Cada pessoa troca a própria senha informando
   a atual. Se o dono esquecer a senha, a recuperação é por backup (ver 8.2).
8. **Cadastro (nome, e-mail e senha).** Todo cadastro pede **nome da pessoa**, e-mail e senha. Na
   primeira abertura (sem `usuarios.json`), o app mostra o cadastro do dono. A tela de entrada não
   tem "Criar conta": só o dono cadastra novas pessoas, em Configurações, informando nome, e-mail e
   uma senha inicial que a pessoa troca na primeira entrada. O nome aparece no canto superior
   direito do Início e no menu lateral, na lista de pessoas e nos avisos de exclusão; o e-mail é o que se digita para
   entrar. Nome de 2 a 60 caracteres, sem exigir que seja único (duas pessoas podem se chamar
   igual; o que não repete é o e-mail), e pode ser corrigido depois em Configurações.
9. **`app/credenciais.py`.** O serviço do keyring passa a incluir o id da conta
   (`ControleFinanceiro.Organizze.<id>`). `api_organizze.py` já só usa `ler`, `salvar` e `remover`,
   então segue igual. Na migração, o token atual passa para a conta do dono e a entrada antiga é
   removida depois de conferida.
10. **Migração do banco atual.** Na primeira abertura com banco antigo e sem `usuarios.json`: o
    cadastro do dono aparece; ao concluir, **copiar** (não mover) o banco e a pasta `backups` para
    `usuarios\<id>\`, conferir (abrir a cópia, `PRAGMA integrity_check` e contagem de tabelas) e só
    então marcar o antigo como migrado. Guardar o original em `antes_de_usuarios\`. Falha em qualquer
    etapa deixa tudo como estava.
11. **Interface (`app/web/`).**
    - Novo `entrada.js` (registrado em `index.html`): tela de **entrada** (e-mail e senha, mostrar
      senha) e, na primeira abertura, o cadastro do dono (nome, e-mail e senha). O app não mostra nenhuma tela de dados
      antes de entrar.
    - **Quem está logado, sempre visível:** no canto superior direito do topo da tela Início, um
      indicador com o **nome** e o **e-mail** da pessoa (por exemplo, círculo com a inicial, nome e
      e-mail em texto menor) e o botão "Sair". Clicar nele abre um menu com "Trocar a minha senha" e
      "Sair". Em telas estreitas mostra só a inicial e o nome. As demais telas mantêm o nome no menu
      lateral. Texto sempre por `esc()`, cor da inicial vinda da paleta existente (sem cores novas).
    - Configurações: trocar a própria senha; para o dono, lista de pessoas com cadastrar, redefinir
      senha e excluir.
    - Ao sair ou trocar de conta, limpar o estado das telas (`FILTRO`, caches em memória) e
      recarregar. Todo nome e e-mail passa por `esc()` antes do `innerHTML`.
12. **Excluir conta** (só o dono) é definitivo: exige a senha do dono, digitar o e-mail da conta e uma
    cópia antes (`backup.copiar_antes_de_excluir`, guardada fora da pasta da conta, em
    `usuarios_excluidos\`), como já é feito ao excluir cartão. O dono não pode se excluir.
13. **Guia, instalador e desinstalador.** O guia (`app/web/guia.html`) ganha a seção de contas. O
    desinstalador pergunta se também apaga os dados (hoje trata uma pasta só). O `app.log` segue na
    raiz.

## 6. O que não muda

- Regras de negócio (centavos, sobra, faturas, dupla contagem, etc.) e todas as telas.
- Cada conta tem o mesmo esquema de banco e as mesmas migrações por `PRAGMA user_version`
  (`app/db.py`), aplicadas ao abrir cada banco.
- O app só **lê** o Organizze; `C:\dev\organizze-app` continua somente leitura.
- O token do Organizze continua só no Gerenciador de Credenciais, nunca em banco, código ou Git.
- Backup diário (30), pasta extra opcional (7), restauração e cópias antes de importar planilha:
  mesmas regras, agora dentro da conta.
- Continua offline: nenhuma chamada de rede nova.

## 7. Critérios de aceite

1. Na primeira abertura após a atualização, o dono cadastra e-mail e senha; depois vê todos os seus
   dados exatamente como antes (mesmos totais de orçamento, faturas e contas).
2. Ao abrir o app, nada é mostrado antes de entrar; sem sessão, nenhuma rota `/api/` (fora as de
   entrada) responde com dados.
3. Uma segunda conta nasce vazia e não enxerga nada da primeira: nem nas telas, nem nas exportações,
   nem nos backups, nem no Organizze.
4. E-mail ou senha errados não entram, com a mesma mensagem nos dois casos. Depois de 5 erros seguidos
   a conta espera 30 s, depois mais (dobrando), sem travar as outras.
5. O cadastro pede nome, e-mail e senha. E-mail repetido (mesmo com maiúsculas diferentes) é
   recusado; nome repetido é aceito. O nome aparece no menu lateral depois de entrar.
6. Ao entrar, o Início mostra no canto superior direito o nome e o e-mail de quem está logado; ao
   sair e entrar com outra conta, o indicador muda junto com os dados.
7. Sair e entrar com outra conta mostra só os dados dela, sem sobras (filtros, ano, mês, listas).
8. Importar planilha, restaurar backup e exportar Excel afetam só a conta que entrou.
9. O token do Organizze de uma conta nunca é lido por outra; excluir a conta remove o token dela.
10. Só o dono cadastra, redefine senha e exclui. Excluir exige senha do dono, e-mail digitado e deixa
   uma cópia recuperável. O dono não se exclui.
11. Falha no meio da migração deixa o banco original intacto e o app abre como antes.
12. A senha nunca aparece em `usuarios.json`, no log nem em respostas da API.

## 8. Riscos e decisões em aberto

1. **Senha mínima.** Proposta: 8 caracteres, sem exigir símbolos. Confirmar.
2. **Dono esquece a senha.** Sem e-mail, não há link de redefinição. Proposta: na instalação, o dono
   recebe um **código de recuperação** (gerado uma vez, mostrado uma vez, guardado como hash) que
   permite definir nova senha. Sem o código, só restaurando um backup em instalação nova. Decidir.
3. **Limite de tentativas em memória ou em arquivo.** Em memória é simples e reinicia ao fechar o app,
   o que enfraquece a proteção; em arquivo é mais forte. Para uso doméstico, em memória parece
   suficiente.
4. **Limite de contas** (proposta: 10) e nome único dentro do app.
5. **Logout por inatividade** (por exemplo, 15 min) pode ser desejado, mas atrapalha quem deixa a
   tela aberta. Decidir.
6. **Criptografia do banco** (SQLCipher): fora do escopo; é a única forma de proteger contra quem abre
   o `.db` por fora.
7. **Google como fase 4:** só se houver vontade de e-mail verificado ou de recuperar acesso; exige
   internet e projeto no Google Cloud. Apple fica descartada.
8. **Instalador:** o `desinstalar.ps1` e o `setup_instalar.ps1` precisam saber da nova pasta
   `usuarios\`.
9. **Duas janelas:** só há um servidor por abertura; definir se pode abrir duas janelas com contas
   diferentes (proposta: não).
10. **E-mail digitado errado** no cadastro não é detectado (não é verificado). Mitigação: o dono
    revisa na lista e pode corrigir.

## 9. Fases sugeridas

1. **Contas e migração**, ainda sem limite de tentativas: estrutura de pastas, `caminhos.py`,
   `usuarios.py`, cadastro do dono, tela de entrada, sair e migração do banco atual.
2. **Segurança da senha:** `scrypt`, limite de tentativas, trocar senha, redefinir pelo dono e código
   de recuperação.
3. **Organizze e backup por conta:** token por conta no keyring, backup diário ao entrar, exclusão
   segura de conta.
4. **Opcional: Entrar com Google.**

Cada fase termina com testes, instalação e aprovação do usuário (ver "Fluxo de entrega" do
`CLAUDE.md`).

## 10. Testes (ano fictício 2030)

Todos com `CF_DADOS` em `tmp_path` e a planilha fictícia de `tests/conftest.py`; contas de exemplo:
`a@exemplo.test` e `b@exemplo.test`.

- Migração: banco antigo fictício vira o da conta do dono, com os mesmos totais; falha simulada no
  meio mantém o original; rodar duas vezes não duplica.
- Isolamento: duas contas com itens diferentes; consultar, exportar, restaurar e importar planilha
  numa não muda a outra (`pasta_backups()` e `arquivo_banco()` distintos).
- Senha: correta entra, errada não, com a mesma mensagem para e-mail inexistente; limite e espera por
  conta sem afetar outra; hashes diferentes para a mesma senha em contas diferentes (sal); a senha
  nunca aparece em `usuarios.json`, log ou resposta da API.
- E-mail: único sem diferenciar maiúsculas, formato inválido recusado. Nome: obrigatório, 2 a 60
  caracteres, repetido é aceito, e aparece escapado (`esc()`) na interface.
- API: rota fora das de entrada sem sessão devolve erro de usuário; sair descarta a conexão da conta.
- Permissões: só o dono cadastra, redefine e exclui; o dono não se exclui; excluir exige senha e
  e-mail digitado e deixa cópia.
- Organizze: serviço do keyring distinto por conta (usar `keyring` falso nos testes, nunca o real).
- Front (manual, com `/demo`): tela de entrada, cadastro do dono, indicador de quem está logado no
  canto superior direito do Início (nome e e-mail), sair limpa filtros e ano.

## 11. Como a fase 1 ficou (15/12/2026)

Diferenças em relação ao texto acima, decididas durante a implementação e aprovadas:

- A tela de entrada lista as contas (nome e e-mail) depois do cadastro: com uma conta, pede só a senha;
  com várias, "Quem está usando?" (a última pessoa que entrou vem primeiro). O e-mail deixou de ser digitado.
- Cada pessoa pode excluir a própria conta (além de o dono excluir as outras). A do dono não pode ser excluída.
  A pasta da conta vai para `usuarios_excluidos` em vez de ser apagada na hora.
- Trocar a própria senha entrou na fase 1 (a redefinição pelo dono, o limite de tentativas e o código de
  recuperação continuam na fase 2; token do Organizze por conta, na fase 3).
- O banco da conta é criado e migrado uma vez ao entrar (várias chamadas simultâneas disputavam a criação).

## 12. Como a fase 2 ficou (15/12/2026)

- Limite de tentativas **gravado em `usuarios.json`** (decisão 8.3: não zera ao fechar o app): 5 erros, espera de 30 s
  dobrando até 15 min, por conta. Vale para entrar, trocar a senha, excluir conta, redefinir, gerar código e recuperar.
- Código de recuperação: 16 caracteres sem 0/O/1/I, só o hash (`scrypt`) fica guardado, mostrado uma vez; é gerado
  ao criar o dono ou em Configurações (pede a senha). Usá-lo gera outro. Erros de código contam para o bloqueio.
- O dono redefine a senha de outra pessoa com uma senha provisória; a pessoa escolhe a dela no próximo acesso
  (diálogo que não fecha). A senha do dono não é redefinida por essa rota.
- Continua em aberto: logout por inatividade, limite de contas, token do Organizze por conta (fase 3).
