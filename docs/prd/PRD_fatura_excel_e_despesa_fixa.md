# PRD: modelo de Excel da fatura com validação rígida e despesa fixa no cartão

Data: 2026-12-10 · Situação: aguardando revisão. Nada foi implementado.

## 1. Por que

Ao preencher o modelo de Excel, `12/2026` vira data sozinho. Além disso, o app aceita vários
formatos e pula as linhas erradas, importando o resto: é fácil dar uma carga incompleta sem notar.
E há despesas fixas no cartão que precisam aparecer sempre nas faturas futuras.

## 2. Objetivo

1. Um único formato por coluna no modelo de Excel.
2. Qualquer dado errado bloqueia a carga inteira, com mensagem dizendo o que corrigir.
3. Despesa fixa: lançada uma vez, aparece todo mês até ser encerrada.

Fora do escopo: a importação do arquivo do banco (CSV/XLSX com mapeamento de colunas), cartões com
fonte Organizze e o orçamento anual.

## 3. Modelo de Excel

Colunas, as mesmas de hoje: `Fatura | Data | Descrição | Parcelas | Categoria | Valor`.

| Coluna | Aceita | Exemplos de erro |
|---|---|---|
| Fatura | texto `MM_AAAA` (mês com 2 dígitos): `12_2026`, `01_2027` | `12/2026`, `1_2027`, `13_2026`, célula de data, vazio |
| Data | célula de data do Excel, mostrada como `dd/mm/aaaa` | texto, número solto, vazio, mês da compra depois do mês da fatura |
| Descrição | texto, obrigatório | vazio |
| Parcelas | número inteiro de 1 a 99, ou `fixa` (maiúscula ou minúscula) | vazio, `0`, `2,5`, `3/10`, `3_10`, célula de data |
| Categoria | opcional | |
| Valor | valor diferente de zero (negativo é estorno) | vazio, texto, `0` |

- Compra à vista: `1`.
- Compra parcelada: a quantidade (`10` cria de 1/10 a 10/10, uma por fatura). O valor é o de cada parcela.
- Compra já em andamento: escreve-se quantas parcelas faltam (`8` aparece como 1/8).

O modelo baixado passa a vir com a coluna Data formatada como data (hoje é texto), Fatura continua
como texto, e a aba "Como preencher" é reescrita com estas regras e um exemplo de cada tipo:
à vista, parcelada e fixa.

## 4. Quando há erro

- Todas as linhas são conferidas antes de gravar. Com um erro que seja, **nada é importado**.
- A mensagem lista **todos** os erros de uma vez, com o número da linha no Excel, o que foi
  encontrado e como corrigir:

  > **Nada foi importado. Corrija o arquivo e envie de novo.**
  > Linha 3: Fatura "12/2026" inválida. Escreva como 12_2026.
  > Linha 7: Parcelas "3/10" inválida. Escreva um número inteiro ou fixa.

- O botão de confirmar não fica disponível, e o servidor também recusa a gravação.
- Linha totalmente em branco continua sendo ignorada, sem erro.
- Compra que já está na fatura não é erro: segue marcada como "já lançada" e não duplica.
- Arquivo preenchido no modelo antigo vai acusar erros (Data em texto, Fatura com `/`). A mensagem
  sugere baixar o modelo novo.

## 5. Despesa fixa

| Situação | O que acontece |
|---|---|
| Lançar com `fixa` | Entra na fatura informada e nas seguintes, até 12 meses à frente do mês atual (no mínimo na informada). Aparece com a marca **fixa** |
| O tempo passa | O app completa sozinho os meses que faltam para manter os 12 à frente |
| Mudou o preço | Editar e "Salvar esta e as próximas": os meses novos já nascem com o valor novo |
| Cancelou | "Excluir esta e as próximas": a despesa é encerrada e não volta |
| Pulou um mês | "Excluir só esta": só aquele mês sai, e não é recriado |
| Mudou um mês só | "Salvar só esta": não afeta os outros |
| Importar o mesmo arquivo de novo | Não duplica, e não reativa um mês excluído de propósito nem uma despesa encerrada |
| Importar o arquivo do banco | A cobrança que corresponde a uma fixa daquela fatura (mesma descrição e valor) não duplica |

A data da compra acompanha o mês (dia 10/12, depois 10/01 e assim por diante; dia 31 em mês curto
vira o último dia).

Também se pode escrever `fixa` no campo Parcelas da tela "Lançar fatura". As demais regras dessa
tela **não mudam** (vazio continua sendo à vista e `3/10` continua valendo): a rigidez pedida é do
Excel.

Vale apenas para cartão com fonte "importação". Se o cartão passar para o Organizze, o app para de
criar meses novos. Excluir o cartão apaga as despesas fixas dele.

**Efeito esperado:** as faturas futuras passam a ter valor por causa das fixas, e isso aparece no
Controle Semanal, nas Análises e nos itens do orçamento ligados à fatura do cartão.

## 6. Caminhos considerados para a despesa fixa

| Caminho | Prós e contras |
|---|---|
| **Cadastro da despesa fixa + lançamentos criados 12 meses à frente (escolhido)** | Não tem fim, e totais e relatórios seguem funcionando como hoje. Precisa de uma tabela nova |
| Criar vários anos de cópias de uma vez | Mais simples, mas um dia acaba e enche o banco de meses distantes |
| Calcular na hora, sem gravar nos meses | Nada para manter, mas o total da fatura é gravado: exigiria mudar todas as telas que o leem |

Sobre o preenchimento, foi escolhido escrever `fixa` na própria coluna Parcelas, sem coluna nova.

## 7. Notas técnicas

- `app/fatura_modelo.py`: `_fatura`, `_interpretar`, `gerar_modelo` e `confirmar` mudam.
  `_parcela_que_virou_data` deixa de ser necessária, porque data em Parcelas passa a ser erro.
- `app/web/importar_fatura.js`: mostrar a lista de erros e bloquear a confirmação.
- `app/db.py`: migração nova no fim de `MIGRACOES`, com a tabela das despesas fixas (cartão com
  exclusão em cascata, descrição, valor, categoria, dia, início, último mês gerado, encerrada).
- `app/importar_fatura.py`: os lançamentos de uma fixa usam `origem_id = man:<série>:<n>` e
  `parcela = 'fixa'`, o que reaproveita "esta e as próximas". Conferir os pontos que esperam
  `parcela` no formato `a/b`, inclusive em `app/web/fatura_manual.js`.
- Todo lançamento criado passa por `_garantir_fatura`, `_assumir` e `_recalcular`.
- A geração dos meses recebe `hoje=` para ser testável. Onde disparar (abertura do app ou leitura
  das faturas) fica a critério de quem implementar, desde que nenhuma tela mostre mês faltando.

## 8. Critérios de aceite

1. `12_2026` é aceito; `12/2026` bloqueia a carga com a mensagem da linha.
2. Data digitada como data é aceita; texto na coluna Data bloqueia.
3. Parcelas `1`, `10` e `fixa` são aceitas; vazio, `3/10` e `2,5` bloqueiam.
4. Arquivo com uma linha errada entre várias certas não grava nenhuma.
5. Uma linha `fixa` cria os lançamentos até 12 meses à frente, e avançando a data surge o mês seguinte.
6. Importar duas vezes não duplica.
7. "Excluir esta e as próximas" encerra a fixa: avançando a data, nada é recriado.
8. "Salvar esta e as próximas" vale também para os meses criados depois.
9. O modelo baixado, preenchido como nos exemplos, importa sem erro.

## 9. Observação

Hoje os cartões cadastrados usam a fonte Organizze, e o modelo de Excel só funciona em cartão com
fonte "importação". Para usar estas novidades em um cartão, é preciso mudar a fonte dele na tela
Cartões.
