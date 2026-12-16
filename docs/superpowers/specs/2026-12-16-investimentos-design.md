# Investimentos: simulação de juros compostos

## Objetivo
Saber quanto se terá no fim de um período: total investido, total em juros e total final, como na
calculadora de juros compostos que o usuário já usa, aproveitando os aportes do Orçamento.

## Abordagens
1. Página ligada só ao Orçamento: sem redigitar, mas não testa cenários.
2. Calculadora livre: igual à referência, mas ignora o Orçamento.
3. **As duas na mesma página (escolhida):** "Partir de" = simulação livre, um item ou todos.

## Regras
- Taxa anual vira mensal equivalente; o juro incide sobre o saldo anterior e o aporte entra no fim
  do mês. Conferência: 1.000 inicial, 1.000 por mês, 13,75% a.a., 12 meses = 13.876,16.
- Período em meses ou anos, de 1 mês a 50 anos.
- Partindo do Orçamento: começa no mês atual (ou em janeiro do primeiro ano do orçamento, se ele é
  futuro). Depois do último ano do orçamento, repete o último valor preenchido e avisa na tela.
- Valor inicial e taxa de cada item ficam guardados (tabela `config`, sem migração). Simulação livre
  e "todos" não guardam.
- Sem internet: a taxa é digitada.

## Fora do escopo
Imposto de renda, inflação, retiradas mensais, busca de Selic/CDI e metas.
