# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

App Windows em pt-BR (R$ 1.234,56) que substitui a planilha "Controle Financeiro". Python 3.14 +
SQLite + servidor local (stdlib `http.server`) + interface HTML/JS em `app/web/`, janela própria
com pywebview. Fale em português.

## Regras críticas

- **`C:\dev\organizze-app` é SOMENTE LEITURA.** Pertence a outro projeto já aprovado. Nunca crie,
  altere, mova ou apague nada lá, nem rode comandos que escrevam lá (python gera `__pycache__`,
  git, pip, sincronização). Para reaproveitar código, copie para este projeto e adapte a cópia.
  Este app não pode depender de arquivos daquela pasta.
- **Token do Organizze** só no Gerenciador de Credenciais do Windows (`keyring`): nunca em código,
  banco, `.env` versionado ou Git. O app só lê o Organizze.
- **Nenhum nome ou valor real** em código, testes, docs ou Git. A planilha `.xlsx`, o banco e
  backups ficam fora do Git (`.gitignore`). Testes usam a planilha fictícia de `tests/conftest.py`.
- PRDs novos em `docs/` podem citar nomes e valores reais, e o `.gitignore` não os cobre: adicione
  arquivos ao Git pelo nome (nunca `git add -A` / `git add .`).
- Commit e push para `origin/main` só depois de o usuário testar e aprovar (ver "Fluxo de entrega"). PR só com pedido explícito.

## Fluxo de entrega (toda alteração pedida)

1. Implementar e rodar os testes.
2. Revisar o próprio diff, corrigir o que achar e testar de novo. **Não** chamar `/code-review` nem
   `/frontend-design` por conta própria: só quando o usuário digitar o comando.
3. Instalar a versão nova (`construir.ps1` + `instalar.ps1`), listar o que mudou e o que conferir, e **pedir ao usuário para testar. Parar aqui.**
4. Só após "aprovado": atualizar `app/web/guia.html` (Como usar; `docs/guia.html` é cópia gerada por
   `criar_setup.ps1`, não editar à mão) e o `README.md` se afetar instalação/etapas;
   acrescentar a entrada no `CHANGELOG.md` (topo, por data, sem nomes/valores reais).
   **Atualizar sempre o `.exe` depois de aprovado** (com o guia já atualizado): `instalador\criar_setup.ps1`
   (gera o `dist\ControleFinanceiro-Setup.exe` e a cópia `docs/guia.html`) e `instalador\instalar.ps1`
   (atualiza o app instalado, fechando-o se estiver aberto). Informar o usuário dos dois.
   Por fim, commit com resumo em pt-BR e `git push origin main`.
5. Reprovado: corrigir e voltar ao passo 1.

## Commit

Sempre que o usuário pedir um commit ("commit", "commita", "faz o commit", "salva no git",
"finaliza" ou algo parecido), e também no commit do passo 4 acima, chame a skill `commit`
(`.claude/skills/commit`) antes de rodar `git commit`.

Onde a skill divergir deste arquivo, vale este arquivo:

- Adicione os arquivos pelo nome, mesmo que a skill sugira `git add -A`.
- Mensagem em pt-BR (o prefixo `feat:`, `fix:`, `docs:` etc. continua).

## Comandos

- Ambiente (Python 3.14): `python -m venv .venv` e `.venv\Scripts\python -m pip install -r requirements.txt`
- App: `.venv\Scripts\python -m app.principal [--navegador]` (porta 8502; se ocupada, outra livre)
- Só o servidor: `.venv\Scripts\python -m app.servidor`
- Importar planilha: `.venv\Scripts\python -m app.importar_planilha ARQ.xlsx [--cartoes "A;B"]` (depois que o app tem contas, `pasta_dados()` falha sem ninguém logado: no CLI use `CF_DADOS` apontando para uma pasta sem `usuarios.json`)
- Testes: `.venv\Scripts\python -m pytest -q` (um só: `... -m pytest tests\test_mes.py::nome_do_teste -q`).
  Fixtures em `tests/conftest.py`: `con` (banco temporário, `CF_DADOS` em `tmp_path`) e `planilha` (`.xlsx` fictícia)
- Itens nos testes: `novo_item` (`tests/test_orcamento.py`) cria pela própria rota de salvar item, ano
  fictício 2030. Regras que dependem da data recebem `hoje=`: use-o em vez do relógio.
- Executável e instalação (`powershell -ExecutionPolicy Bypass -File ...`): `instalador\construir.ps1` e `instalador\instalar.ps1` (PyInstaller onedir; instala em %LOCALAPPDATA%\Programs, sem admin)
- Setup para distribuir: `instalador\criar_setup.ps1` (build + testes, gera `dist\ControleFinanceiro-Setup.exe` via IExpress e copia o guia)
- App instalado sem console: erros em `%LOCALAPPDATA%\ControleFinanceiro\app.log`. A janela leva ~15 s na primeira abertura (WebView2).
- Sem `CF_DADOS`, `app.principal`, `app.servidor` e `app.importar_planilha` usam o banco REAL em
  `%LOCALAPPDATA%\ControleFinanceiro` (migrações novas rodam nele). Para experimentar:
  `$env:CF_DADOS = "<pasta temporária>"`.
- Dados fictícios para ver as telas (orçamento de 2030), sem tocar no banco real:
  `$env:CF_DADOS = "<pasta temporária>"`, depois
  `.venv\Scripts\python -c "import sys; from tests.conftest import criar_planilha; criar_planilha(sys.argv[1])" "$env:CF_DADOS\demo.xlsx"` e
  `.venv\Scripts\python -m app.importar_planilha "$env:CF_DADOS\demo.xlsx"`.
- `CF_DADOS` não isola as credenciais: com token salvo e cartão ativo de fonte Organizze, abrir a
  interface sincroniza sozinho se ainda não sincronizou no dia.
- `CF_DADOS` também não isola as exportações: os arquivos Excel (inclusive o modelo de fatura) vão
  para a pasta Downloads real.
- `instalador\instalar.ps1` fecha o app se estiver aberto e substitui a instalação.
- Não há linter configurado. `construir.ps1` roda os testes antes do build.

## Arquitetura

- Fluxo central: valor do item no mês (`orcamento.valor`) → dividido em parcelas (`orcamento.dividir`,
  ou um dia só se houver `excecoes_mes`) → `mes.gerar_mes` grava em `contas_mes` → `mes.ver_mes`
  alimenta o Controle Semanal e o Início. Item pago no cartão não passa por `contas_mes`: soma em
  `mes.orcado_cartao`, que é comparado com a fatura em `faturas` (status em `cartoes_mes`).
- `app/db.py`: migrações por `PRAGMA user_version` (só acrescente migrações novas no fim de `MIGRACOES`).
  Grupos fixos: receitas, essencial, estilo_vida, investimentos.
- `item_parcelas`: divisão do item no mês. Cada parcela tem `valor_cents` ou `percentual_bp`
  (5000 = 50%); com os dois `NULL`, é o restante do valor do mês (`orcamento.dividir`).
- `orcamento(item_id, ano, mes, valor_cents)`: valores mensais.
- `app/api*.py`: rotas JSON (`@rota`, definido em `api.py`), registradas no import em `servidor.py` (módulo `api_*` novo precisa entrar nesse import). POST exige `X-Token` (gerado a cada abertura, embutido no index.html).
  `api_painel.py` tem as rotas do Início e também as de Estilo de vida, Análises, exportação, backup e restauração.
- Contas (`app/usuarios.py`, `app/api_usuarios.py`, `app/web/entrada.js`): `usuarios.json` na raiz da pasta de dados e um banco por conta em `usuarios\<id>`. `caminhos.pasta_dados()/arquivo_banco()/pasta_backups()` resolvem pela conta que entrou (`caminhos.definir_conta`); `pasta_raiz()` é a raiz (log, `usuarios.json`). Sem `usuarios.json`, vale a raiz, como antes (testes). Todas as rotas `/api/` exigem sessão, exceto as marcadas `publica=True` em `@rota` (`/api/sessao`, `/api/entrar`, `/api/dono`); `servidor.iniciar(login=False)` só para testes. O banco da conta é criado ao entrar (`api_usuarios._entrar_como`). Excluir conta fecha as conexões abertas (`usuarios.AO_EXCLUIR`) e move a pasta para `usuarios_excluidos`. Token do Organizze ainda é global (PRD_varios_perfis, fase 3).
- Frontend `app/web/`: JS puro sem build, scripts globais carregados em ordem no `index.html` (`app.js` e `componentes.js` primeiro, um arquivo por tela). O guia do usuário é `app/web/guia.html` (editar ali; `criar_setup.ps1` copia para `docs/guia.html` e `dist/`).
- Rota: `f(con, params, corpo)` devolve algo serializável. `api.ErroUsuario` vira HTTP 400 com a
  mensagem (qualquer outra exceção vira 500). POST que não é JSON chega como `{"bytes", "nome"}`.
  A conexão é uma por thread, em autocommit.
- Os módulos de regra (`orcamento`, `mes`, `backup` etc.) levantam `ValueError`: a rota precisa
  capturar e relançar como `ErroUsuario`, senão o usuário vê "Erro inesperado" (500).
  Para validar entrada, reaproveite `_int`, `_mes` e `_centavos` (`api_orcamento.py`).
- Upload de arquivo tem dois formatos: a planilha vai como bytes crus (`api(..., {arquivo})`,
  cabeçalho `X-Arquivo`); a fatura vai em JSON com `arquivo: {nome, b64}`.
- `app/analises.py`: tela Análises (regras do dashboard do organizze-app reescritas; base previsto/realizado; exportação Excel).
- `app/mes.py`: Controle Semanal (`contas_mes` gerado do orçamento; só linhas "a pagar" são atualizadas). `app/faturas.py`: Organizze e mês da fatura. `app/importar_fatura.py`: fatura por CSV/XLSX e digitada à mão; `app/fatura_modelo.py`: modelo de Excel por cartão. `app/painel.py`: Estilo de vida e Início. `app/backup.py`: backup diário (30), pasta extra opcional (7), restauração, cópias antes de importar planilha (Desfazer, `importacao_reversivel`) e Excel.
- Organizze: `app/organizze_api.py` (cliente só leitura, cópia adaptada), `app/credenciais.py`
  (keyring, serviço `ControleFinanceiro.Organizze`) e `app/api_organizze.py` (Configurações e
  atualização das faturas). `app/caminhos.py` resolve a pasta de dados (`CF_DADOS`) e `app/texto.py`
  normaliza nomes (sem acento/maiúsculas) para comparação.
- Migrações são divididas por `;`: não use `;` dentro de textos nem em comentário no fim da linha
  (linhas inteiras de comentário são removidas antes).
- GET também grava: o servidor chama `importar_fatura.completar_fixas` antes de **toda** rota
  `/api/` (cria os meses que faltam das despesas fixas), e `mes.ver_mes` chama `gerar_mes`
  (usado pelo Controle Semanal e pelo Início).
- Item ligado a um cartão (`itens.valor_de_fatura_cartao_id`): o valor não é gravado, é lido de
  `faturas` a cada consulta (aberta ou futura inclusive; total <= 0 conta como sem fatura) e não é
  editável. Use `orcamento.valor` / `valores_do_ano`: ler a tabela `orcamento` direto só dá o digitado.
- Itens são globais: cada ano mostra só os que `orcamento.item_vale_no_ano` aceita (grade, criar ano,
  exportações). O que entra nas contas é `orcamento.soma_no_mes` / `periodo_que_soma` (use-os, não
  `no_periodo`): desativado (`ativo=0`) soma só antes de `desativado_de`, e sem essa data não soma nada.
  Ele continua na grade em cinza, somente leitura, até o ano da desativação.
- Excluir item (`orcamento.excluir_item`) é definitivo: faça `backup.copiar_antes_de_excluir` antes.
  Contas pagas ficam em `contas_mes` com `item_id NULL` e `nome_item`/`grupo_item`: consultas de
  `contas_mes` que podem trazer contas pagas usam `LEFT JOIN itens`.
- Trava de dupla contagem (`orcamento.conflitos_fatura` / `cartoes_com_dupla_contagem`): vale ao
  salvar item (`api_orcamento.py`), na revisão (`api.py`) e no modelo de planilha (`modelo_planilha.py`).
  Um novo caminho que altere forma de pagamento precisa dela.
- Escritas em várias etapas usam `db.Transacao` (não aninhar).
- Frontend: cada tela se registra em `PAGINAS[hash]` (`app.js`); script novo entra no `index.html`.
  Mês/ano usa `navMes`/`FILTRO` (`componentes.js`). Há globais entre arquivos: o que
  `app.js`/`componentes.js` usam ao carregar não pode ser declarado nos scripts das telas.
- Cada navegação troca o `#conteudo` por um clone vazio para descartar listeners: registre os da tela
  no `el` recebido, não no `document`. Texto vindo dos dados passa por `esc()` antes do `innerHTML`.
- Algumas ações usam `confirm()` nativo (desfazer importação, criar ano, restaurar backup, remover
  token): ao testar por automação do navegador, ele trava a sessão.
- Duas importações de planilha: a original e o modelo padrão (`modelo_planilha.py`).
- Dados em `%LOCALAPPDATA%\ControleFinanceiro` (ou `CF_DADOS`).
- No JS, a data de hoje é `hojeISO()` (`semanal.js`), não `toISOString()`: é UTC e depois das 21h já
  devolve o dia seguinte.

## Regras de negócio

- Dinheiro sempre em centavos inteiros; converter só na entrada (`dinheiro.para_centavos`) e exibição.
  `para_centavos` trata `int` como **reais** (`10` vira 1000): não passe a ela o que já está em centavos.
- `faturas` é uma por cartão e mês de **vencimento**. Em `faturas` e `compras`, positivo é gasto.
  `lancamentos_conta` mantém o sinal do Organizze (negativo é despesa).
- O gasto da tela Estilo de vida é lançado à mão por semana (`gastos_semana`), não vem das compras do cartão.
- Ordem nas telas: itens por nome sem acento/maiúsculas, com "Outros" por último (`orcamento.chave_item`).
  No Controle Semanal, por vencimento e depois nome, sem exceção para "Outros".
- Sem dupla contagem: item com forma de pagamento = cartão entra no ORÇADO do cartão e nunca vira conta.
- Todo cartão ativo entra no Controle Semanal e na sobra, mesmo o que paga gastos de outra pessoa.
- Digitar, editar ou excluir compra (e o modelo de Excel) só em cartão com `fonte = 'importacao'`.
- Mês da fatura no modelo de Excel (`fatura_modelo._definir_meses`): por padrão calculado com
  `faturas.mes_da_fatura` (data + fechamento). Parcela em andamento (2ª em diante) vai para a "fatura
  atual do arquivo" (a da compra mais recente). A coluna Fatura só vale se escolhida na prévia ou se o
  cartão não tiver os dias. O arquivo do banco é um arquivo = uma fatura.
- Coluna Parcelas (modelo e arquivo do banco): `importar_fatura.ler_coluna_parcelas`. As parcelas
  seguintes dos dois fluxos saem de `importar_fatura.seguintes`.
- `compras.origem_id` = `man:<série>` (à vista) ou `man:<série>:<n>` (parcela). É o que liga as
  parcelas e evita que um arquivo do banco repita o que foi digitado. A série de uma parcelada vinda
  do arquivo do banco é derivada da chave `imp:` da linha, para reconhecer o reenvio em outro mês.
- Despesa fixa (`despesas_fixas`, só em cartão com `fonte = 'importacao'`): uma compra por mês com
  `parcela = 'fixa'`, até `MESES_A_FRENTE` (12) do mês atual, pulando o mês em que a cobrança já veio
  no arquivo do banco. A geração só avança além de `ultimo`, então o que foi excluído não volta.
  `chave` guarda o primeiro lançamento e não muda: impede que reimportar o arquivo duplique ou
  reative. Excluir esta e as seguintes marca `encerrada`.
- `faturas.total_cents` é gravado, não calculado: ao mexer em `compras`, use `_assumir` e
  `_recalcular` (`importar_fatura.py`). Fatura que fica sem compras ao excluir é apagada.
- Fatura de fonte importação ainda aberta conta o maior entre orçado e lançado
  (`mes.importada_aberta`), tanto na sobra quanto no valor ao marcar como paga.
- Excluir cartão é definitivo (faturas, compras e pagamentos saem em cascata): é bloqueado se algum
  item usa o cartão e faz `backup.copiar_antes_de_excluir` antes.
- API Organizze (ver CLAUDE.md do organizze-app, só leitura): Basic auth + User-Agent obrigatório,
  `/transactions` corta em 500 itens (buscar mês a mês), valores pelos campos `*_cents`,
  compras agrupadas pelo mês da fatura.
