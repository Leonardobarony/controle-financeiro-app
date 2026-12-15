# PRD: Cada orçamento anual mostra só os itens daquele ano

**Versão:** 0.1 · **Data:** 08/12/2026 · **Status:** implementado (conferido em 15/12/2026)
**App:** Controle Financeiro (`C:\dev\Controle_Financeiro`) · Python + servidor local + SQLite + pywebview

## 1. Problema

O Orçamento anual de um ano mostra itens que não valem naquele ano:

- Em **2028** aparecem **Mãe divida** (período fev/2027 a out/2027), **Monjaro** (só jan–fev/2027) e
  **SMA** (só 2027). As células vêm hachuradas e o total do ano é 0,00, mas as linhas continuam lá,
  poluindo a tela.
- O contrário também acontece: um item criado em **2028** aparece no orçamento de **2027**.

**Regra desejada:** o orçamento de um ano tem **somente as linhas dos itens que valem naquele ano**.

## 2. Causa provável (confirmar no código antes de mudar)

Pelo que já vi do código em 07/12 e pelos prints:

1. **Os itens são globais, não são de um ano.** A tabela `itens` (ver `app/db.py`) guarda nome,
   grupo, ativo, `inicio`, `fim`, vencimento etc., sem ano. Só os **valores** é que são por mês/ano.
2. **A grade lista todos os itens, de qualquer ano.** Em `app/orcamento.py`, a montagem da grade
   percorre todos os itens e só ordena por grupo (`saida.sort(...)`), sem filtrar pelo ano exibido.
   O período (`inicio`/`fim`) só é usado para hachurar a célula e não somar o valor.
3. **Item sem Início vale "desde sempre".** Um item criado em 2028 sem preencher Início tem período
   aberto para trás, então também entra em 2027.
4. **"Criar 2028 a partir de 2027" copia valores sem olhar o período.** Por isso Mãe divida tem
   1.300,00 em 2028 (aparece hachurado), embora termine em out/2027.
5. **Desativar "a partir de" um mês** funciona como um fim de período, mas a grade também não usa
   isso para esconder a linha (ligado ao B5 do PRD de 08/12).

## 3. Regra: quando um item "vale" num ano

Um item **vale no ano A** quando o seu **período efetivo** tem pelo menos um mês dentro de A:

- **Início efetivo** = `inicio` do item; se vazio, **sem limite**.
- **Fim efetivo** = o **menor** entre `fim` e o mês **anterior** ao "desativar a partir de";
  se os dois estiverem vazios, **sem limite**.
- Vale em A se `início efetivo ≤ dez/A` **e** `fim efetivo ≥ jan/A`.

Exemplos:

| Item | Período | Aparece em 2027 | Aparece em 2028 |
|---|---|---|---|
| Mãe divida | fev/2027 a out/2027 | Sim | **Não** |
| Monjaro | até fev/2027 | Sim | **Não** |
| SMA | jan/2027 a dez/2027 | Sim | **Não** |
| Item criado em 2028 | início jan/2028 | **Não** | Sim |
| Santa Maria | sem início e sem fim | Sim | Sim |
| Desativado a partir de jun/2027 | fim efetivo mai/2027 | Sim (jan–mai) | **Não** |

Essa regra fica **num lugar só no servidor** (ex.: função `item_vale_no_ano(item, ano)` em
`app/orcamento.py`) e é usada por todas as telas e rotinas abaixo.

## 4. Requisitos

### R1. Grade do Orçamento anual
1. A grade do ano A mostra **só os itens que valem em A** (regra da seção 3).
2. Dentro do ano, meses fora do período continuam hachurados (ex.: Mãe divida em nov–dez/2027).
3. Totais, Sobra Mensal e cartões do topo não mudam de valor (itens fora do ano já somavam 0).

### R2. Criar item novo
1. Ao clicar em **"+ item"** com o ano A na tela, o campo **Início** já vem preenchido com
   **janeiro/A**. O usuário pode mudar.
2. Assim, um item criado em 2028 não aparece em 2027.

### R3. Editar o período de um item
1. Se, ao salvar, o item deixar de valer no ano que está na tela, ele sai da grade e aparece um
   aviso: "Mãe divida termina em out/2027 e não faz parte de 2028. Ela continua no orçamento de 2027."

### R4. "Criar AAAA a partir de AAAA-1"
1. Copia **só os itens que valem no ano novo**.
2. Copia valores **só dos meses dentro do período** do item no ano novo.
3. Itens que terminam no ano de origem não recebem valores no ano novo.

### R5. Ajustar os dados que já existem (migração, uma vez)
1. Itens **sem Início** cujo **primeiro valor preenchido** está num ano posterior ao primeiro ano do
   orçamento ganham `inicio` = **mês do primeiro valor preenchido** (corrige itens já criados em 2028
   que hoje aparecem em 2027). Itens sem nenhum valor ficam como estão.
2. Valores gravados em meses **fora do período** do item (ex.: Mãe divida em 2028) podem ficar no
   banco, mas não aparecem nem somam. Não apagar nada.
3. Antes da migração, fazer cópia de segurança do banco (`app/backup.py`). A migração roda uma vez e
   fica registrada (ex.: versão do esquema), para não rodar de novo.
4. Mostrar ao Barony, antes de gravar, a lista de itens que vão ganhar Início, para ele conferir.

### R6. Outras telas que usam a mesma regra
1. **Exportar planilha** do ano A: só os itens que valem em A.
2. **Importar planilha** do ano A: item que está na planilha e não existe no app é criado com
   **Início = jan/A** quando a coluna Início estiver vazia.
3. **Controle Semanal** e **Análises**: já ignoram meses fora do período; conferir que continuam
   iguais (nenhuma conta nova ou faltando).

## 5. Critérios de aceite
1. Em **2028**, Mãe divida, Monjaro e SMA **não aparecem**; em **2027** aparecem normalmente.
2. Criar "Teste 2028" com o ano 2028 na tela: aparece em 2028 e **não** em 2027.
3. Mudar o Fim de um item para out/2027 com 2028 na tela: a linha sai de 2028 com o aviso.
4. "Criar 2029 a partir de 2028" não leva itens que terminam em 2028.
5. Totais, Sobra Mensal, cartões do topo, Controle Semanal e Análises de 2027 e 2028 ficam **iguais**
   aos de antes da mudança.
6. Testes automatizados com dados fictícios para: regra de período (todos os casos da tabela da
   seção 3), criar item com Início padrão, criar ano novo, migração de itens sem Início, exportação.

## 6. Coerência com o PRD de 08/12 (B5)
- **Desativado** entra na regra como fim do período: um item desativado a partir de jan/A some do
  ano A em diante, e o ano anterior continua com ele.
- **Excluir item** (B5) continua apagando o item de todos os anos. Para tirar um item só dos anos
  seguintes, o certo é definir o **Fim** (ou desativar a partir de um mês).
- Se o B5 ainda não foi implementado, implementar esta regra primeiro: ela já faz o "desativado some".

## 7. Fora do escopo
- Transformar itens em itens "por ano" no banco (o item continua global; o que muda é o filtro).
- Apagar valores antigos fora do período.

## 8. Fluxo de entrega (regra do projeto)
1. Depois de implementar, **o Barony testa e aprova**.
2. **Só depois da aprovação:** atualizar o Guia e o "Como usar o Controle Financeiro" (menu Ajuda,
   `docs\guia.html` e `dist\Como usar - Controle Financeiro.html`) explicando que cada ano mostra só
   os itens do seu período e que Início/Fim definem isso; registrar no `CHANGELOG.md`; fazer commit e
   enviar para o GitHub `Leonardobarony/controle-financeiro-app`.
3. Nunca criar, alterar ou rodar nada em `C:\dev\organizze-app` (somente leitura).

---

## Anexo: prompt para rodar no Claude Code (na pasta C:\dev\Controle_Financeiro)

> Leia `docs/PRD_orcamento_por_ano.md` e implemente no app Controle Financeiro a regra "cada
> orçamento anual mostra só os itens que valem naquele ano" (requisitos R1 a R6).
> 1. Antes de mudar qualquer coisa, confirme no código a causa descrita na seção 2 (como a grade do
>    orçamento, o "Criar ano a partir de" e a criação de item tratam `inicio`, `fim` e desativação)
>    e me diga em poucas linhas se bate ou se é outra.
> 2. Crie a função única de "item vale no ano" no servidor e use-a na grade, no criar ano, na
>    exportação e na importação. Item novo vem com Início = janeiro do ano na tela.
> 3. Para a migração (R5): faça cópia de segurança do banco, **me mostre a lista** de itens que vão
>    ganhar Início e só grave depois do meu OK. Não apague nenhum valor.
> 4. Escreva testes com dados fictícios para todos os casos da seção 3 e para os critérios da
>    seção 5. Nada de nomes ou valores reais em código ou testes. Sem bibliotecas novas.
> 5. Rode os testes, gere o executável e me peça para testar. **Não** atualize o Guia, não faça
>    commit nem push antes da minha aprovação; depois dela, atualize `docs\guia.html` e
>    `dist\Como usar - Controle Financeiro.html`, o `CHANGELOG.md`, faça commit e envie para
>    `Leonardobarony/controle-financeiro-app`.
> 6. Não crie, altere nem rode nada em `C:\dev\organizze-app`.
