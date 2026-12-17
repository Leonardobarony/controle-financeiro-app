# Histórico de alterações

Resumo das mudanças do Controle Financeiro, mais recente no topo. Atualizado a cada entrega aprovada.

## 2026-12-17

### Ajustes finais da auditoria de telas
- A conta fica só no rodapé do menu, com trocar senha e sair. Todos os itens do menu têm ícone.
- Cartões mostra a próxima fatura em aberto e quanto ela usa do limite.
- Janelas ganharam um × (menos as obrigatórias), e a de fatura não muda de tamanho ao trocar de aba.
- Análises: filtros em uma linha, "Ir para" uma seção e exportação ao lado do título.
- Investimentos mostra os valores do mês ao passar o mouse no gráfico.
- Erros de fatura por arquivo, revisão de pagamentos e restauração de backup aparecem perto de onde ocorreram.
- O foco do teclado se mantém na prévia da fatura e em Investimentos; telas que falham ao carregar
  oferecem "Tentar de novo".

### Orçamento anual: o ano inteiro na tela
- A grade ficou compacta e mostra os 12 meses e o Total na janela de tamanho normal. Nome comprido de item
  aparece com reticências, e o texto inteiro ao passar o mouse.

### Erros junto do campo
- Em Cartões, Categorias, Pessoas, pastas de backup, Investimentos, compras digitadas, Controle Semanal e
  Importar planilha, o erro aparece embaixo do campo, que fica marcado e recebe o cursor.

### Análises: gasto sem orçamento
- Em **Orçamento × realizado**, categoria com gasto e nada orçado ganha a etiqueta **sem orçamento**, e um
  aviso acima da tabela mostra quantas são e quanto somam.

### Visual novo e tema escuro
- **Tema claro ou escuro** em Configurações > Aparência, salvo na conta. A Ajuda acompanha.
- As telas de resumo trocaram os cartões de totais por uma **faixa** que mostra a conta (receitas − pagamentos
  = sobra). No Orçamento anual, a grade ganhou altura e a explicação foi para o botão **?**.
- Tabelas, botões, foco do teclado e transições padronizados. Botões ficam ocupados enquanto a ação roda.

### Telas mais fáceis de usar
- Confirmações em uma janela do próprio app, no lugar do aviso do navegador.
- Cartões: **Salvar** só na linha alterada, sem apagar o que foi digitado nas outras.
- O foco não se perde ao marcar pagamentos; as abas trocam pelas setas; em Parcelas, a primeira coluna
  fica fixa.
- O erro do item aparece junto do campo, e Análises sem dados diz o que preencher.

### Correção
- Clicar no nome do cartão no Controle Semanal voltou a abrir as compras.

## 2026-12-16

### Comparativo por investimento
- Quadro **Por investimento** na página Investimentos: cada item do Orçamento no mesmo período, com já
  guardado, taxa, total investido, juros, total final e a soma de todos.

### Metas por investimento
- Quadro **Metas** na página Investimentos: meta e prazo (opcional) por item, já guardado, progresso,
  previsão de quando chega e quanto falta aportar por mês para cumprir o prazo.
- O já guardado é o saldo informado mais os aportes marcados como pagos no Controle Semanal depois dele.
- A simulação por item passa a começar no já guardado; o saldo se informa só em Metas.
- O tipo da taxa agora aparece como **Juros: ao ano / ao mês**.

### Página Investimentos
- Nova página no menu com juros compostos: total final, total investido, total em juros, gráfico e tabela
  mês a mês.
- Simulação livre (valor inicial, valor mensal, taxa anual ou mensal, meses ou anos) ou a partir de um item
  de investimento do Orçamento, ou de todos. Depois do último ano orçado, o último valor se repete, com aviso.
- O valor inicial e a taxa de cada item ficam guardados. Valores brutos, sem imposto nem inflação.

### Página Parcelas
- Nova página no menu com o comprometido por mês (parcelas, despesas fixas e total) e uma linha por
  parcelamento: parcela atual, valor, quanto falta pagar e quando termina.
- Filtro por cartão, com "Todos" e "Limpar filtros". Faturas marcadas como pagas saem da conta.

### Categoria automática pela descrição
- Uma compra com a mesma descrição de outra já categorizada recebe a mesma categoria (acentos, maiúsculas,
  pontuação e a marca de parcela não contam; vale a da compra mais recente).
- Na prévia da importação (arquivo do banco ou modelo de Excel), a categoria pode ser escolhida linha a
  linha, com a etiqueta "sugerida" no que veio do histórico. A escolha vale para as linhas iguais.
- Em "Digitar à mão", o campo Categoria se preenche ao sair da Descrição.

### Pagar pelo Início
- As listas Atrasadas e Próximos 7 dias ganharam o botão **Pagar**, para contas e faturas de cartão: grava a
  data de hoje e o valor previsto, sem precisar ir ao Controle Semanal.
- A linha paga continua na lista, com **Desfazer**, até sair da tela. Os totais do Início se atualizam na hora.

## 2026-12-15

### Estilo de Vida por categoria, com gasto automático
- A tela mostra só a tabela por categoria; a digitação semanal por item saiu. O gasto soma sozinho as compras da
  categoria nas faturas que vencem no mês e as contas de Estilo de Vida pagas no Controle Semanal. Lançamentos
  semanais antigos ficam guardados.
- Botão + / − em cada categoria abre e fecha os itens dela (ordem alfabética, com o limite).
- Passar o mouse na quantidade de itens mostra quais são, no Estilo de Vida e em Configurações > Categorias.
- Saiu o aviso "no ritmo atual termina em". No Início, o painel de Estilo de Vida lista só categorias.

### Assistente de lançamentos e categorias do cartão sem De-Para
- Nova página **Assistente de lançamentos** (em Dados): texto pronto para colar no assistente de IA, com o nome do
  cartão, os dias de fechamento e vencimento e as categorias atuais. Botão Copiar, atalho para baixar o modelo de
  Excel do cartão e aviso quando as categorias mudam depois da última cópia.
- A carga do modelo de Excel e a digitação de compras só aceitam categorias cadastradas no app (a planilha inteira
  é recusada com a lista das válidas). O modelo baixado traz lista suspensa na coluna Categoria. No arquivo do
  banco, a categoria só vale se já existir no app; senão a compra entra sem categoria.
- A seção "Categorias do arquivo do banco" (De-Para) saiu de Configurações. Na primeira abertura, o De-Para
  existente é aplicado às compras e despesas fixas; o que não tinha ligação ou estava como Ignorar fica sem categoria.
- Renomear uma categoria atualiza as compras; excluir deixa as compras dela sem categoria.

### Organizze removido
- O app não depende mais do Organizze: saíram o botão "Atualizar do Organizze", o painel de e-mail e token
  em Configurações, a sincronização ao abrir e a dependência do Gerenciador de Credenciais.
- Todos os cartões aceitam lançar fatura (arquivo do banco, modelo de Excel ou digitação), editar e excluir
  compras. Em Cartões saíram as colunas Fonte e Cartão Organizze; o limite é digitado.
- Ao abrir a versão nova, cartões e faturas antigos passam a ser de importação (nada se perde). O token
  antigo continua no Gerenciador de Credenciais do Windows e pode ser apagado à mão
  (`ControleFinanceiro.Organizze`).
- A coluna Fonte saiu do modelo de planilha (planilhas antigas com a coluna continuam sendo aceitas).

### Análises sem Organizze e Estilo de Vida por categoria
- O Realizado das Análises agora vem do próprio app: receitas recebidas, contas pagas no Controle Semanal,
  gasto lançado no Estilo de Vida (item fora do Controle Semanal e fora do cartão) e faturas dos cartões.
  Item pago no cartão não soma duas vezes. Só aparece o que foi marcado como pago.
- O período das Análises começa em janeiro do ano passado, para mostrar os meses já pagos.
- "Maiores categorias de consumo" e a nova tabela "Orçamento × realizado" usam as categorias do app
  (orçado dos itens, inclusive Investimentos × pago, investido e compras de cartão ligadas à categoria).
- Em Configurações > Categorias, as categorias do arquivo do banco são ligadas às suas (ou ignoradas).
- Estilo de Vida: tabela "Por categoria" com alerta de 80% e 100%, ritmo do mês (projeção), média dos 3
  meses anteriores e destaque quando está acima dela; o Início lista as categorias em alerta.

### Categorias próprias
- Em Configurações > Categorias, você cria, renomeia e exclui categorias (excluir só solta os itens, o
  orçamento não muda). O cadastro de cada item do Orçamento anual ganhou o campo Categoria.
- A planilha modelo tem a coluna Categoria na exportação e na importação (categoria nova é criada).
  Planilhas sem a coluna continuam importando.
- Base para as próximas etapas: Análises e Estilo de Vida por categoria, sem depender do Organizze
  (PRD em `docs/prd/PRD_sem_organizze_e_categorias.md`).

### Contas: limite de tentativas, código de recuperação e redefinição de senha
- Depois de 5 erros seguidos de senha, a conta espera 30 s, dobrando a cada erro até 15 min. A conta de
  outra pessoa não trava e a contagem fica no arquivo (fechar o app não zera). Senha errada ao trocar a
  senha, excluir conta ou redefinir também conta.
- O dono tem um código de recuperação (16 caracteres, mostrado uma única vez; só uma marca dele fica
  guardada). É gerado ao criar a conta e, para quem já tem conta, em Configurações > Pessoas. Na tela de
  senha do dono, "Esqueci a minha senha" troca a senha com o código, que deixa de valer e é substituído.
- O dono redefine a senha de outra pessoa (senha provisória, pede a senha do dono): a pessoa é obrigada a
  escolher a dela ao entrar e a conta é desbloqueada.

### Várias pessoas no mesmo computador (contas com e-mail e senha)
- O app abre bloqueado: cada pessoa entra com a própria conta (nome, e-mail e senha, offline) e vê só os
  próprios dados. Cada conta tem o próprio banco e os próprios backups, em `usuarios\<id>`.
- Na primeira abertura, o dono cria a conta e o banco que já existia passa para ela (cópia conferida; o
  original fica em `antes_de_usuarios`). Falha no meio deixa tudo como estava.
- Entrada simples: com uma conta, só a senha; com várias, a lista "Quem está usando?" (a última pessoa
  que entrou vem primeiro). Nome e e-mail de quem está logado aparecem no canto superior direito do
  Início e o menu da conta tem "Trocar a minha senha" e "Sair".
- O dono cadastra outras pessoas e exclui contas; cada pessoa pode excluir a própria. Excluir pede a
  senha e o e-mail digitado, e a pasta vai para `usuarios_excluidos` (nada é apagado na hora).
- Senha com hash `scrypt` e sal; erro de e-mail ou senha com a mesma mensagem. Ainda não há limite de
  tentativas, código de recuperação nem token do Organizze por conta (próximas fases do PRD).
- Correções ligadas às contas: o banco de uma conta nova é criado uma vez ao entrar (evita erro
  intermitente) e uma conexão que falha ao abrir deixa de prender o arquivo.

### Importar planilha: prévia com o ano antes de gravar
- Importar passa a mostrar uma prévia sem gravar nada: o ano que será carregado (das datas do cabeçalho
  dos meses), se ele já existe ou será criado, e aviso vermelho quando a aba ou o título dizem outro ano.
- A prévia traz o resumo por grupo (novos, alterados, sem mudança, só no app), o total do ano antes e
  depois, a Sobra do ano, a lista de alterações e alertas (período fora do ano, cartão inexistente).
- Nome repetido no mesmo grupo, na planilha ou no app, bloqueia a importação até ser corrigido.
- Cancelar não grava nada. Confirmar grava só o ano da prévia, e o Desfazer continua valendo.

### Exportar planilha: ano claro
- Os botões dizem o ano ("Baixar modelo vazio de AAAA", "Exportar meu orçamento de AAAA").
- Sem orçamento no ano escolhido, exportar o orçamento fica desabilitado, com dica e link.
- O cabeçalho dos meses mostra o ano (jan/AAAA) e o Leia-me explica como preparar o ano seguinte.

### Polimento visual
- Rótulos (menu lateral, cabeçalho de tabelas, cartões de resumo, sobretítulo das telas) em texto
  normal de 12px, sem caixa alta nem espaçamento largo.
- Percentuais sempre com uma casa decimal no formato brasileiro (Orçamento, Início e parcelas).
- Plural correto nos textos ("1 item", "2 itens", "1 mês", "25 meses", "1 mês negativo").
- Removido o emoji de alerta do resultado negativo em Análises (a cor vermelha já indica).
- Pesos de fonte 700/800 reduzidos para 600 (títulos e monograma) e 500 (rótulos pequenos).
- Cores dos grupos Estilo de vida, faturas e oliva aproximadas da paleta marinho e ouro.
- Análises: a faixa de meses ("Faturas mês a mês" e "Sobra mês a mês") fica escondida quando todos os
  meses do período estão zerados.
- Cartões de resumo: o cartão marinho (resultado) fica mais largo que os demais em Início, Orçamento,
  Controle Semanal, Estilo de vida e Análises.
- Análises: a faixa de meses ficou mais alta (64px), facilitando comparar os meses.
- Análises: o filtro Ano abre no ano atual (ou no próximo ano com dados). "Limpar filtros" volta a ele.
- Análises: o seletor Previsto/Realizado foi para a barra de filtros, fixa ao rolar, antes do botão
  Exportar para Excel. Trocar a base mantém a posição da página.
- Análises: o mês com cartão a partir de 90% do limite mostra "≥ 90%" em texto, além da cor.
- Acessibilidade: botões pequenos (filtro lateral, "+ item", avisos) com 32px de altura.

## 2026-12-12

### Importar fatura: parcelas sem duplicar nas próximas cargas
- A parcela que parece já lançada (descrição diferente, até 5 centavos de diferença ou em outro mês)
  vem desmarcada, mostrando com qual lançamento parece. Para importar, basta marcar.
- No modelo de Excel, a fatura atual do arquivo é deduzida pelas parcelas já lançadas, e continua
  podendo ser trocada na prévia.
- A prévia avisa quando várias parcelas já estão em outra fatura.
- Campo opcional "Total da fatura no banco", que mostra se confere com o app ou a diferença.
- Vale para o modelo de Excel e para o arquivo do banco.

### Importar fatura: mês pelo fechamento, parcelas e próximos meses
- No modelo de Excel, o mês da fatura é calculado pela data da compra e pelo fechamento do cartão. A
  coluna Fatura virou opcional, e na prévia dá para escolher usá-la.
- Parcela em andamento (ex.: 2/6) vai para a fatura atual do arquivo, que pode ser trocada na prévia.
- A coluna Parcelas aceita vazio (à vista), quantidade (10), parcela e total (2/10) e "fixa" (só no
  modelo).
- A prévia mostra o que entra em cada fatura, mês a mês, antes de confirmar.
- O arquivo do banco (CSV ou Excel) também lança as parcelas nos meses seguintes, com opção de
  desligar.

## 2026-12-10

### Despesa fixa no cartão e modelo de Excel com validação
- Escrever "fixa" em Parcelas (no modelo de Excel ou na digitação) lança a despesa todo mês, até 12
  meses à frente. O app cria os próximos meses sozinho.
- "Salvar esta e as próximas" muda a despesa daí em diante, "Excluir esta e as próximas" encerra e
  "Excluir só esta" pula um mês. Reimportar o arquivo, ou importar o do banco, não duplica.
- Modelo de Excel: um formato só por coluna (Fatura como 12_2026, Data como data, Parcelas de 1 a 99
  ou "fixa", Valor como número).
- Com qualquer erro, nada é importado, e a tela lista todos os erros com o número da linha. Arquivo
  do modelo antigo precisa ser copiado para o modelo novo.
- Vale para cartão com fonte "Importação de fatura".

### Tabela de Cartões em uma linha por cartão
- Cada cartão ocupa uma linha só, com uma coluna Ações fixa à direita: Salvar, Lançar fatura e o
  menu ⋯, onde ficou o "Excluir cartão".
- A caixa "ativo" virou uma chave liga/desliga antes do nome.
- Salvar e Cadastrar cartão usam o botão dourado, como em Configurações.
- Cabeçalhos mais curtos: Fech., Venc., Fonte, Cartão Organizze e Limite.

## 2026-12-09

### Lançar a fatura sem arquivo do banco, e excluir cartão
- O botão "Lançar fatura" tem duas abas: Importar arquivo (como antes) e Digitar à mão, com editar e
  excluir compras.
- Modelo de Excel por cartão, para carregar vários meses de uma vez. Reenviar o arquivo não duplica.
- Parcelas: informe a quantidade (ex.: 10) e o valor de cada prestação; as próximas vão sozinhas para
  os meses seguintes. "3/10" serve para compra já em andamento.
- Arquivo do banco que traga uma compra já digitada não a repete.
- Sobra: em cartão com fatura digitada ou importada ainda aberta, conta o maior entre o orçado e o
  lançado. Cartões do Organizze não mudam.
- Cartões: novo botão "Excluir cartão", com backup antes. Item do orçamento pago no cartão impede a
  exclusão.

### Backup extra e restaurar pelo app
- Novo em Configurações > Dados e backup: pasta de backup extra (ex.: OneDrive). O app copia o banco
  para lá uma vez por dia e ao clicar em "Fazer backup agora", mantendo só os 7 últimos dias. O banco
  continua na pasta local, e os 30 backups locais não mudam.
- Restaurar de um backup: lista os backups de uma pasta e troca os dados pelo do dia escolhido, depois
  de guardar uma cópia dos dados atuais (mantém as 5 últimas). Serve para recomeçar após formatar o PC.
- Pasta indisponível mostra aviso e não derruba a tela; pasta que não grava não fica salva.

## 2026-12-08

### Cartão desativado no ranking de categorias
- Corrigido: o gasto de cartão desativado, ou sem cartão identificado, entrava no total da categoria
  sem aparecer na barra, e na lista de lançamentos usava a cor do primeiro cartão. Agora aparece na
  barra, na legenda e na dica, só com o contorno.
- Origem com saldo negativo na categoria não desenha fatia na barra.

### Cores dos gráficos de Análises
- Os três primeiros cartões usam tons de azul-marinho nos filtros, gráficos, ranking e lista de
  lançamentos. A conta corrente aparece listrada.
- Composição das faturas e Receita × despesa seguem a mesma paleta.
- No ranking de categorias há um espaço entre os blocos de cada barra.

### Milhar digitado sem centavos
- Corrigido: "3.000" era gravado como 3,00. Sem vírgula, o ponto seguido de três dígitos passa a ser
  separador de milhar. Valores já gravados não são alterados.

### As telas abrem no período atual
- Orçamento anual, Início, Controle Semanal, Estilo de Vida e Exportar planilha abrem no mês e ano
  atuais, ou no mais próximo que tenha orçamento. Antes o Orçamento abria no último ano orçado.
- O filtro de mês e ano deixa de ser guardado ao fechar o app.
- Corrigido: "limpar" podia não voltar ao período atual quando o ano estava no endereço da tela.

### Visual novo (Marinho & Ouro) e Editar item em painel lateral
- Cores, menu com ícones, cartões de resumo, botões, tabelas, etiquetas e avisos novos em todo o app,
  no guia e no ícone (azul-marinho). Avisos de erro ficam na tela até serem fechados.
- Orçamento anual: quatro resumos do ano, linhas dos grupos em azul-marinho e Sobra Mensal em um azul
  mais claro, presa no topo ao rolar.
- "Estilo de vida" passou a se chamar "Estilo de Vida".
- Editar item abre à direita, com os 12 meses do ano, "Repetir nos meses seguintes" e confirmação
  antes de descartar alterações.
- Atalhos: Alt+1 a Alt+5, Ctrl+← e Ctrl+→, Ctrl+N, Ctrl+S e Esc.
- Indicador da situação da sincronização com o Organizze.
- Corrigido: um valor negativo copiado da tela ("−") era recusado ao ser colado num campo.
- Os atalhos do Windows passam a usar um arquivo de ícone próprio, para o ícone novo aparecer.

### Desativar não soma, e botão Excluir item
- Item desativado aparece em cinza, somente leitura, e não entra em nenhum total, no Controle Semanal
  nem nas Análises a partir da data escolhida (sem data, em nenhum mês).
- Corrigido: o mês de "Ao desativar, a partir de" não era gravado. Agora a data é própria, não altera o
  Fim do período e some ao reativar.
- "Excluir item": apaga o item de todos os anos, com cópia do banco antes. Contas pagas ficam como
  histórico, e cartões, faturas e compras não são tocados.
- O modelo de planilha ganhou as colunas "Ativo" e "Desativado a partir de".

### Cada ano mostra só os seus itens
- Grade, "Criar ano" e exportações levam só os itens cujo período tem algum mês no ano.
- Item novo vem com Início em janeiro do ano na tela, e o app avisa quando o item salvo sai desse ano.
- Item novo importado de planilha começa no ano dela quando já há orçamento de um ano anterior.

### Item ligado a um cartão mostra só as faturas
- Cada mês mostra a fatura que vence nele, inclusive aberta e futura. Sem fatura (ou com crédito): "—",
  contando zero. Antes só a fatura fechada substituía o valor digitado.
- Essas células não são editáveis (nem copiar ou reajustar). O digitado fica guardado e volta ao tirar
  o vínculo. A importação de planilha ignora os valores desse item e a exportação leva os das faturas.
- Corrigido: uma receita podia ficar ligada à fatura de um cartão.

### Desfazer importação de planilha
- Antes de cada importação o app guarda uma cópia do banco (ficam as 5 últimas).
- "Importações recentes" na tela Importar planilha, com Desfazer na mais recente e Refazer para quem
  desfizer sem querer. Desfazer volta o banco inteiro, inclusive o que foi feito depois, com aviso.
- Corrigido: importar uma planilha de um ano anterior não liberava esse ano nos seletores.

### Correções
- A atualização automática do Organizze usa a data local: depois das 21h ela registrava o dia seguinte.

### Desenvolvimento
- CLAUDE.md com ambiente, testes, rotas, datas no JavaScript, ordenação e cuidados com o Git.

## 2026-12-07

### Ordem alfabética nas outras telas
- Estilo de vida, revisão da importação e ligação de categorias seguem a ordem do Orçamento
  ("Outros" por último; na ligação, itens ativos primeiro).
- Controle Semanal, Receitas: por data e, no mesmo dia, pelo nome (como as Contas).

### Orçamento anual
- Itens em ordem alfabética em cada grupo, sem diferenciar acentos e maiúsculas, com o item "Outros"
  (nome exato) por último. Vale para a tela e para as exportações em Excel.
- Removidas as setas de mover item e a rota correspondente.
- Filtro por grupo em botões acima da grade e grupos recolhíveis (também pelo teclado). Nada é guardado
  ao sair da tela.
- Corrigido: nomes de itens apareciam por trás do cabeçalho e da Sobra Mensal ao rolar a grade.

### Controle Semanal
- Contas por vencimento e, no mesmo dia, pelo nome; a tabela Cartões segue a mesma regra.
- Separação "Até o dia 15", "Depois do dia 15" (em verde) e "Sem vencimento", com o total da quinzena
  igual ao da tabela Quinzenas (inclui os cartões).

### Correções
- A tela podia abrir em branco quando havia um filtro de mês salvo.
- Depois das 21h, a data de hoje virava a de amanhã (conta marcada como atrasada e pagamento gravado
  no dia seguinte).

## 2026-11-30

### Trava de dupla contagem no cartão
- Cartão com item "fatura do cartão" (pago nele, valor vindo da fatura dele) não aceita outro item pago
  nele no mesmo período, e vice-versa. Vale ao salvar item, na revisão da forma de pagamento (só os
  cartões escolhidos) e na importação do modelo de planilha (forma não alterada, com aviso).
- O período decide (item desativado sem fim ainda soma no cartão); verificação dentro da transação.
- Guia "Como usar" atualizado.

### Visual (proposta /frontend-design)
- Sobra/resultado em destaque (bloco escuro, número maior) no Orçamento, Início, Controle Semanal e Análises.
- Grade do orçamento: faixas leves nas linhas, coluna do mês de hoje realçada e linha "Sobra Mensal"
  presa abaixo do cabeçalho ao rolar.
- Barra lateral: telas de manutenção (Cartões a Ajuda) menores e mais discretas.
- Guia "Como usar" atualizado.

### Correções (revisão /code-review)
- Item com valor da fatura: só fatura fechada e com valor a pagar substitui o orçado (aberta, futura,
  zerada ou crédito não mexem). Importada de arquivo conta como completa; do Organizze sem fechamento
  vale após o vencimento. Marcas antigas de fatura aberta são retiradas (o valor fica para revisar).
- Item novo ligado ao cartão: a fatura fechada vale sobre os 12 valores digitados.
- Sem dupla contagem: só liga a fatura de um cartão ativo se o item for pago nesse cartão
  (itens antigos continuam editáveis).
- Trocar o cartão ligado tira a marca "do Organizze" do cartão anterior; a sincronização conta só
  os meses que mudaram; id de cartão inválido vira mensagem.
- Análises: compras de meses escondidos saem da lista e do Excel; o card do mês é sempre o mês escolhido.
- Guia "Como usar" atualizado (fatura fechada e regra do cartão ativo).

### Interface (revisão /frontend-design)
- Barra lateral: o botão "Atualizar do Organizze" não cobre mais o menu em janelas baixas; o menu rola.
- Foco visível ao navegar com Tab em todo o app (inclusive a lista de categorias das Análises).
- Cores do CSS reunidas em variáveis; regras repetidas unificadas.
- Estilos fixos que estavam nos JS viraram classes do CSS (ficam só larguras/alturas que vêm dos dados).

### Processo
- Fluxo de entrega definido: revisão (`/code-review` e, se mexer na interface, `/frontend-design`),
  teste e aprovação do usuário, depois guia "Como usar", este histórico, commit e push.
- `CLAUDE.md` revisado (comandos de teste, setup, rotas, frontend) e criado este `CHANGELOG.md`.

### Análises
- Previsto = orçamento (no item onde é pago); Realizado = Organizze.
- Filtros Ano, Mês e Categoria como o dashboard original; régua mostra só os meses do ano filtrado.
- Meses sem dados não aparecem; no Previsto, mês só com fatura real também some.
- Gastos do Organizze nas Análises e filtro único de mês.
- Gráfico da Análise geral: a linha mostra a sobra do mês; gráfico Receita x despesa igual ao dashboard.
- Dica das categorias igual ao dashboard; cartões só com fatura real no Realizado.
- Etapas 1 a 5: cálculos, aba Cartões e limite do cartão, aba Análise geral (Previsto x Realizado),
  régua de meses, exportação para Excel e documentação (PRD em `docs/`).

### Orçamento e Controle Semanal
- Item com valor vindo da fatura de um cartão.
- Seletor único de mês/ano (◀ mês ano ▶) em todo o app.
- Controle Semanal opcional por item, Estilo de vida manual e vínculo de cartão.
- Salvar cartão sem escolher o cartão do Organizze mantém a ligação atual.

### Exportação, guia e instalador
- Exportar planilha no modelo padrão e guia "Como usar" (atualizado com Análises, filtros e fatura no item).
- Instalador de arquivo único (`ControleFinanceiro-Setup.exe`); README com instalação e geração do instalador.

### Etapas iniciais
1. Banco SQLite, importação da planilha e revisão da forma de pagamento.
2. Orçamento anual com itens livres.
3. Controle Semanal (contas, receitas, cartões e quinzenas).
4. Faturas e compras dos cartões pelo Organizze (só leitura).
5. Importação de fatura CSV/XLSX por cartão.
6. Estilo de vida e Início.
7. Instalador Windows, backup diário e exportação para Excel.
