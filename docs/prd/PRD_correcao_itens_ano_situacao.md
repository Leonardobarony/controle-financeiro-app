# PRD: Item desativado (Situação, não somar) e botão "Excluir item"

**Versão:** 0.4 · **Data:** 08/12/2026 · **Status:** C2, C3 e C4 implementados (conferido em 15/12/2026) · C1 tratado em
PRD_orcamento_por_ano.md
**App:** Controle Financeiro (`C:\dev\Controle_Financeiro`) · continua o `PRD_orcamento_por_ano.md`

## 1. Problemas vistos nos testes do Barony

1. **teste_2027 aparece em 2028; teste_2028 não aparece em 2027.**
   - teste_2028: Início **jan/2028**, Fim **dez/2028** → só vale em 2028. **Correto.**
   - teste_2027: Início **jan/2027**, Fim **vazio**. Pela regra do `PRD_orcamento_por_ano`
     ("Fim vazio = sem limite"), ele vale em 2027, 2028, 2029… Por isso aparece em 2028 (com 0,00).
     **O código está seguindo a regra.** O Barony confirmou: ao colocar Fim = dez/2027, o
     teste_2027 sumiu de 2028. **O comportamento de ano está ok**; mudar a regra do Fim vazio (C1)
     é opcional e depende da decisão dele.
2. **Campo "Situação → Ao desativar, a partir de" não salva (bug confirmado, foco deste PRD).** O campo vem sempre em **Fevereiro**
   do ano do item (Fevereiro/2027 no teste_2027, Fevereiro/2028 no teste_2028). Ao escolher outro
   mês e clicar em Salvar, a escolha não é gravada; ao reabrir, volta para Fevereiro.
3. **Verificar o ano do mesmo campo**, que pode ter o mesmo problema.

## 2. Causa provável (confirmar no código antes de mudar)

**Problema 1:** regra "Fim vazio = sem limite" + o item não guarda a qual ano ele pertence.

**Problema 2 e 3:** hipóteses, por ordem de probabilidade:
- a) Com **"ativo" marcado**, o Salvar ignora o mês/ano de "Ao desativar, a partir de" (só lê quando
  ativo está desmarcado). Como o campo continua visível e editável, parece que salvou.
- b) O valor padrão do campo é calculado ao abrir (parece ser **o mês seguinte ao Início**: Início
  jan → fevereiro), e não lido do banco. Assim, mesmo gravado, ao reabrir mostra Fevereiro.
- c) O Salvar monta a data com o **ano da tela** (ano do orçamento exibido) em vez do ano escolhido
  no seletor, ou com o mês com índice errado (0–11 × 1–12).
Conferir em `app/web/orcamento.js` (diálogo Editar item) e na rota de salvar item em
`app/api_orcamento.py` (campo de desativação na tabela `itens`).

## 3. Requisitos

### C1. (OPCIONAL, só se o Barony escolher) Cada ano tem a sua lista de itens

> Hoje basta preencher o Fim para o item não passar para o ano seguinte. Implementar C1 **só** se o
> Barony pedir. Sem essa decisão, pule direto para o C2.

1. Nova tabela `itens_ano (item_id, ano)`: o item aparece no Orçamento anual do ano A **somente**
   se tiver uma linha em `itens_ano` para A **e** o período (Início/Fim/desativação) tiver algum mês
   em A. O período continua controlando os meses dentro do ano.
2. **Criar item** com o ano A na tela: grava `itens_ano(item, A)` e Início padrão = jan/A (já existe).
3. **"Criar A+1 a partir de A"**: copia para A+1 os itens de A cujo período vale em A+1
   (itens com Fim em A, como SMA ou Mãe divida, não vão).
4. **Levar um item para outro ano:** no Editar item, uma linha "Anos do orçamento: 2027 · 2028"
   com caixinhas dos anos já criados, para incluir/tirar o item de um ano.
5. **Importar planilha** do ano A: cada item da planilha entra em `itens_ano(item, A)`.
   **Exportar** do ano A: só itens de A.
6. **Excluir item** (B5): apaga também as linhas de `itens_ano`.
7. **Migração (uma vez, com cópia de segurança e lista para o Barony aprovar antes de gravar):**
   - item com valores preenchidos → entra nos anos onde tem algum valor dentro do período;
   - item sem valores e com Início → entra só no ano do Início (ex.: teste_2027 → só 2027);
   - item sem valores e sem Início → entra em todos os anos já criados em que o período vale.
8. Controle Semanal e Análises usam a mesma regra (função única no servidor
   `item_no_orcamento(item, ano)`).

> Se o Barony escolher outra opção no cartão de decisão: (b) "item novo termina em dez do ano" =
> Fim padrão dez/A ao criar, sem tabela nova; (c) "manter como está" = nada muda em C1, só C2.

### C2. Campo "Situação" (desativar a partir de) — implementar agora
1. Com **ativo marcado**, o seletor "Ao desativar, a partir de" fica **escondido** (ou desabilitado),
   para não parecer que dá para salvar uma data com o item ativo.
2. Ao **desmarcar ativo**, o seletor aparece com o padrão **mês seguinte ao mês atual, no ano do
   orçamento exibido** (ex.: 2028 na tela → jan/2028 se o item vale desde antes; nunca antes do Início).
3. **Salvar grava exatamente** o mês e o ano escolhidos (mês 1–12, ano do seletor, nunca o ano da
   tela). Ao reabrir, o diálogo mostra o valor **lido do banco**.
4. Validação: o mês de desativação não pode ser anterior ao Início. Mensagem clara se for.
5. **Reativar** (marcar ativo de novo) apaga a data de desativação.
6. O seletor de ano lista pelo menos o ano do Início até o último ano criado no app + 1.
7. Coerência com B5 e com o `PRD_orcamento_por_ano`: desativado a partir de M/A = fim efetivo no mês
   anterior; desativado para o ano todo some da grade.

### C3. Botão "Excluir item" — implementar agora

**Contexto.** O Barony gostou de como ficou o item desativado (Situação com "ativo" desmarcado e a
frase "Item desativado. Para mudar até quando ele vale, ou para reativar, ajuste o Fim em Período").
Desativar continua existindo. Mas hoje **não há como apagar um item** (ex.: teste_2027, teste_2028,
"Pensão Gaby" duplicada). Mesma regra do B5 do `PRD_ajustes_2026-12-08.md`.

1. No **Editar item**, no rodapé, à esquerda (longe de Salvar), um botão **"Excluir item"** em
   vermelho. Aparece para itens ativos e desativados.
2. Ao clicar, uma confirmação clara: "Excluir *teste_2028* de todos os anos? Os valores do orçamento
   e as contas ainda não pagas deste item serão apagados. Isso não pode ser desfeito." Botões
   **Excluir** (vermelho) e **Cancelar**.
3. Excluir apaga o item, suas datas no mês/parcelas, exceções e valores do orçamento em **todos os
   anos**, e as contas dele **ainda não pagas** no Controle Semanal.
4. Contas **já pagas** em meses passados ficam no Controle Semanal como histórico (mesmo nome e
   valor, sem vínculo com o item), para não mudar o realizado de meses fechados.
5. Antes de excluir, o app faz uma cópia de segurança automática do banco (`app/backup.py`).
6. Depois de excluir, o diálogo fecha, a grade e os totais se atualizam e aparece a mensagem
   "teste_2028 excluído."
7. Item ligado a cartão ("Valor vem da fatura do cartão"): excluir apaga só o item do orçamento;
   cartão, faturas e compras **não** são tocados.

### C4. Item desativado aparece em cinza, mas não soma — implementar agora

**Contexto.** No print de 2028, o teste_2028 (desativado) aparece em cinza com 100,00 em janeiro.
O Barony quer **continuar vendo** o item desativado e o seu valor, mas esse valor **não pode entrar
em nenhuma conta**. Só itens ativos somam. (Isso substitui o B5(a) do `PRD_ajustes_2026-12-08.md`,
que escondia o item desativado: agora ele fica visível, em cinza.)

1. Item **desativado** continua na grade do ano, com nome, selo "desativado" e valores em **cinza**.
2. O valor do item desativado **não soma** em: total do grupo, Receita, Gastos Total, Sobra Mensal,
   coluna Ano dos totais, percentuais (Essencial/receita etc.), cartões do topo (Receita no ano,
   Gastos no ano, Sobra no ano, Essencial, Estilo de vida, Investimentos), Controle Semanal
   (não gera conta nem entra nas quinzenas) e Análises.
3. A coluna **Ano** da própria linha mostra o total do item em cinza, só para consulta.
4. As células do item desativado ficam **somente leitura**; para mudar valores, reativar o item.
   A dica ao passar o mouse diz: "Item desativado: não entra nos totais."
5. Item desativado **a partir de um mês** (Fim em Período): os meses até o Fim somam normalmente; os
   meses depois do Fim aparecem hachurados e não somam (como hoje).
6. Exportar planilha leva o item com "Ativo = Não"; importar respeita esse campo.
7. A regra de "soma só se ativo e dentro do período" fica numa função única no servidor, usada por
   todos os totais.

## 4. Critérios de aceite
**C2 (sempre):**
1. Totais, Sobra Mensal, Controle Semanal e Análises de 2027 e 2028 iguais aos de antes.
2. Desmarcar ativo, escolher **maio/2028**, salvar, reabrir: mostra maio/2028 e o item deixa de valer de
   mai–dez/2028 (hachurado) e some de 2029.
3. Com ativo marcado, mudar o mês não é possível (campo escondido).
4. Escolher desativação antes do Início mostra erro e não salva.
5. Testes automatizados com dados fictícios para: salvar/ler desativação com mês e ano, validação,
   reativar.

**C3 (sempre):**
1. Excluir teste_2028 pede confirmação; Cancelar não apaga nada.
2. Confirmar remove o item de todos os anos; totais e Sobra mudam só pelo valor dele.
3. Um item com conta paga em mês passado: a conta paga continua no Controle Semanal e o realizado
   daquele mês não muda; as contas não pagas somem.
4. Excluir o item ligado ao cartão não altera faturas nem compras do cartão.
5. Existe cópia de segurança feita no momento da exclusão.
6. Testes automatizados com dados fictícios para os casos acima.

**C4 (sempre):**
1. Desativar o teste_2028 (100,00 em jan/2028): ele continua visível em cinza, e o total do
   Essencial, Gastos Total, Sobra Mensal e os cartões do topo de jan/2028 mudam exatamente 100,00.
2. Reativar faz os 100,00 voltarem a somar.
3. O Controle Semanal de jan/2028 não mostra a conta do item desativado.
4. Clicar numa célula do item desativado não abre edição.
5. Testes automatizados com dados fictícios para os totais com item ativo × desativado.

**C1 (só se for pedido):** teste_2027 com Fim vazio aparece só em 2027; teste_2028 só em 2028;
Santa Maria, Convênio, LBY etc. em 2027 e 2028; SMA e Mãe divida só em 2027; testes de criar,
copiar ano, migração, importar e exportar.

## 5. Fluxo de entrega (regra do projeto)
1. Depois de implementar, **o Barony testa e aprova**.
2. **Só depois da aprovação:** atualizar o Guia e o "Como usar o Controle Financeiro" (menu Ajuda,
   `docs\guia.html` e `dist\Como usar - Controle Financeiro.html`), registrar no `CHANGELOG.md`,
   fazer commit e enviar para o GitHub `Leonardobarony/controle-financeiro-app`.
3. Nunca criar, alterar ou rodar nada em `C:\dev\organizze-app` (somente leitura).

---

## Anexo: prompt para rodar no Claude Code (na pasta C:\dev\Controle_Financeiro)

> Leia `docs/PRD_correcao_itens_ano_situacao.md` e implemente o **C2** (campo "Situação"), se ainda
> não estiver pronto, o **C3** (botão "Excluir item") e o **C4** (desativado aparece em cinza e não soma). **Não** implemente o C1 (opcional, não decidido).
> 1. C2: confirme no código se o campo Situação já grava e lê corretamente (mês e ano) e se o texto
>    "Item desativado… ajuste o Fim em Período" está coerente; corrija o que faltar.
> 2. C3: botão "Excluir item" no rodapé do Editar item, com confirmação; apaga o item, valores,
>    parcelas e exceções de todos os anos e as contas não pagas; mantém as contas pagas como
>    histórico; não toca em cartões, faturas e compras; faz cópia de segurança antes.
> 3. C4: item desativado continua visível em cinza, somente leitura, e não entra em nenhum total
>    (grupo, Receita, Gastos, Sobra, percentuais, cartões do topo, Controle Semanal, Análises).
>    Faça a regra "soma só se ativo e dentro do período" numa função única no servidor.
> 4. Testes com dados fictícios para os critérios de C2, C3 e C4 (seção 4). Sem nomes ou valores reais,
>    sem bibliotecas novas. Rode os testes, gere o executável e me peça para testar.
> 5. **Não** atualize o Guia, não faça commit nem push antes da minha aprovação. Depois dela, atualize
>    `docs\guia.html` e `dist\Como usar - Controle Financeiro.html` (explicando desativar × excluir e que desativado não soma),
>    o `CHANGELOG.md`, faça commit e envie para `Leonardobarony/controle-financeiro-app`.
> 6. Não crie, altere nem rode nada em `C:\dev\organizze-app`.
