# PRD: Sem Organizze, com categorias próprias e Estilo de Vida com análise

**Versão:** 0.1 · **Data:** 15/12/2026 · **Status:** implementado (conferido em 15/12/2026)
**App:** Controle Financeiro (`C:\dev\Controle_Financeiro`) · Python + servidor local + SQLite + pywebview

## 1. Problema

A conta do Organizze foi cancelada e o app já entrega o que a pessoa precisa. Mesmo assim:

- A base **Realizado** das Análises (receita × despesa, maiores categorias, orçamento × planejado) lê
  lançamentos da conta corrente e orçamentos por categoria que só existem se o Organizze for
  sincronizado (`lancamentos_conta`, `orcamentos_org`). Sem ele, a tela fica vazia.
- O token do Organizze é global (um por computador). Com várias contas no app (PRD de vários usuários),
  outra pessoa veria o e-mail do dono e puxaria os dados dele. A fase 3 daquele PRD (token por conta)
  deixa de ser necessária se o Organizze sair.
- Não há **categorias próprias**: a análise por categoria usa as do Organizze, e o Estilo de Vida só
  controla item a item, sem visão por tema (mercado, lazer, transporte…).

## 2. Objetivo

1. Remover o Organizze do app (código, token, botão, painel, sincronização).
2. Calcular o **Realizado** só com dados do próprio app, com um critério único para todos os meses.
3. Permitir **criar categorias** e ligar cada item do orçamento a uma; as Análises e o Estilo de Vida
   passam a trabalhar por categoria.
4. O Estilo de Vida informa o que está acontecendo: alerta por categoria, ritmo do mês, comparação com
   meses anteriores e resumo por categoria.

## 3. O que muda

### Fase A – Categorias
1. Migração 12 (`app/db.py`): tabela `categorias (id, nome único sem acento/maiúsculas, ordem)`;
   `itens.categoria_id` (NULL = "Sem categoria"; excluir a categoria deixa os itens sem categoria);
   `categoria_item.categoria_id` (a ligação "categoria do arquivo do banco → categoria nossa").
2. Regras de criar, renomear, excluir e listar categorias (com contagem de itens) e ligar vários itens de
   uma vez; rotas `/api/categorias*` e `/api/itens/categorias`; o salvar item aceita `categoria_id`.
3. Tela: campo **Categoria** no cadastro do item; seção **Categorias** em Configurações (criar,
   renomear, excluir e uma tabela "Itens por categoria" para ligar todos de uma vez).
4. Planilha (`modelo_planilha.py`): coluna **Categoria** opcional na exportação e na importação.

### Fase B – Análises sem Organizze e Estilo de Vida
5. **Realizado pelo app** (`app/analises.py`): receita = receitas marcadas como recebidas; consumo =
   contas pagas fora do cartão, sem investimentos; investimentos = contas pagas do grupo; faturas =
   `faturas.total_cents` do mês de vencimento. Item fora do Controle Semanal (`aparece_semanal = 0`) e
   fora do cartão conta pelo gasto lançado à mão em `gastos_semana`. Item no cartão nunca soma por item
   (já está na fatura): sem dupla contagem.
6. **Categorias nas Análises**: "Maiores categorias de consumo" e "Orçamento × planejado" agrupam por
   categoria nossa. Orçado = soma do valor dos itens; realizado = pagos/lançados dos itens fora do
   cartão + compras de cartão (mês da fatura) cuja categoria do banco está ligada à categoria nossa.
   O orçado soma também os itens de Investimentos, e o realizado traz o investimento pago (fora do ranking
   de consumo), para a categoria ter os dois lados. Compra sem ligação vai para "Sem categoria"; "ignorar"
   continua valendo. A tela de ligações passa a
   escolher categoria nossa (e não mais item de Estilo de Vida).
7. **Estilo de Vida com análise** (`app/painel.py`, `app/web/painel.js`):
   - resumo por categoria no topo (orçado × gasto lançado, % e alerta em 80% e 100%);
   - alerta por categoria também no Início;
   - ritmo do mês (só no mês corrente): gasto até hoje ÷ dias decorridos × dias do mês; avisa quando a
     projeção passa do orçado;
   - comparação com a média dos 3 últimos meses fechados com gasto, destacando quando o mês atual está
     acima.
   O gasto continua lançado à mão por semana (regra existente).

### Fase C – Remover o Organizze
8. Apagar `organizze_api.py`, `api_organizze.py`, `credenciais.py`, `organizze.js`, a dependência
   `keyring`, o botão "Atualizar do Organizze", a bolinha de sincronização, o painel em Configurações e a
   sincronização automática. Em `faturas.py` saem `sincronizar` e auxiliares.
9. Migração 13: todo cartão e fatura passam a `fonte = 'importacao'`; as tabelas antigas
   (`lancamentos_conta`, `orcamentos_org`) ficam no banco, sem uso. Em Cartões saem "Fonte" e "Cartão
   Organizze"; digitar compra, modelo de Excel e arquivo do banco valem para todo cartão.
10. Textos, guia, README, CHANGELOG, CLAUDE.md e memória sem referência ao Organizze (a regra de que
    `C:\dev\organizze-app` é somente leitura continua). `PRD_varios_perfis.md`: fases 3 e 4 viram
    "não planejadas".

## 4. O que não muda

- Dinheiro em centavos; regras do orçamento, Controle Semanal, faturas e despesas fixas.
- Previsto continua sendo o orçamento do app.
- Contas e senhas (fases 1 e 2 do PRD de vários usuários).
- Nada do histórico é apagado do banco.

## 5. Critérios de aceite

- Sem Organizze configurado, o Realizado mostra receita, consumo, faturas e investimentos do app, em
  qualquer mês, sem pedir sincronização.
- Item pago no cartão nunca é contado duas vezes (fatura × item).
- Criar, renomear e excluir categoria funciona; excluir deixa os itens em "Sem categoria".
- Análises agrupam por categoria nossa; compras do arquivo do banco aparecem pela ligação escolhida.
- Estilo de Vida mostra resumo por categoria, alertas, ritmo e comparação; sem histórico, não mostra a
  comparação; fora do mês corrente, não mostra o ritmo.
- O app abre e roda sem `keyring` e sem qualquer menção ao Organizze na interface.
- Cartão que era "Organizze" continua com suas faturas e compras e aceita digitação/importação.

## 6. Testes (ano fictício 2030; `hoje=` onde a data importa)

- `test_categorias.py`: CRUD, nome duplicado, excluir, ligar em lote, coluna na planilha.
- `test_analises.py`: Realizado com pagos + fatura + gasto manual, sem dupla contagem, "Sem categoria",
  ligação do arquivo do banco.
- `test_painel.py`: resumo e alertas por categoria, ritmo, média de 3 meses, mês sem histórico.
- Migrações 12 e 13 (cartão Organizze vira importação sem perder faturas).
- Ajustar os testes que dependiam de `fonte = 'organizze'` e da sincronização.

## 7. Riscos e decisões em aberto

- O Realizado fica tão completo quanto o que for marcado como pago; despesas pagas por fora do app não
  aparecem, e meses antigos nunca marcados ficam vazios.
- Categorias começam vazias: tudo em "Sem categoria" até ligar os itens (por isso a ligação em lote).
- Item de Estilo de Vida pago em dinheiro/Pix e fora do Controle Semanal usa o gasto lançado à mão; se
  também aparecer no Controle Semanal, vale o pago de lá (confirmar para não contar duas vezes).
- O token antigo continua no Gerenciador de Credenciais do Windows (`ControleFinanceiro.Organizze`):
  remover pelo botão "Remover" antes de instalar a versão nova, ou manualmente.
- A remoção do código é irreversível; o histórico do Organizze nas tabelas antigas deixa de ser lido.
