# PRD: Relatório "Análises" no Controle Financeiro

**Versão:** 0.1 (rascunho para aprovação) · **Data:** 30/11/2026 · **Status:** implementado (tela Análises, conferido em 15/12/2026)

## 1. Contexto e objetivo

O projeto `C:\dev\organizze-app` tem um dashboard (`lib/gerar_dashboard.py`) com duas abas,
**Análise geral** e **Cartões**, montado a partir de CSVs exportados do Organizze. O objetivo é
trazer essas mesmas análises para dentro do Controle Financeiro, como uma nova tela, usando os
dados que o app já tem (orçamento, Controle Semanal, faturas e compras dos cartões) e buscando no
Organizze só o que faltar.

Regras que continuam valendo:
- `C:\dev\organizze-app` é **somente leitura**. Nada é importado de lá em tempo de execução: o que
  for reaproveitado (regras de cálculo, ideias de layout) é reescrito neste projeto.
- O app só **lê** o Organizze. Token só no Gerenciador de Credenciais do Windows.
- Dinheiro em centavos inteiros. Sem bibliotecas externas de gráfico nem CDN: SVG próprio e offline.
- Nenhum nome ou valor real em código, testes ou Git.

## 2. O que o dashboard original mostra (inventário)

### 2.1 Elementos comuns
- **Filtros fixos no topo:** ano, mês, categoria e chips por cartão (liga/desliga cada cartão),
  além de "Limpar filtros" e um resumo do filtro aplicado.
- **Régua de meses:** faixa clicável com os meses do período, para escolher um mês rapidamente.
- **Tema claro/escuro.**
- **Observação de período:** o primeiro mês pode estar parcial nos cartões.

### 2.2 Aba "Análise geral"
| # | Análise | O que mostra |
|---|---|---|
| G1 | KPIs | Mês atual e próximos 12 meses: receita, despesa, resultado e % de poupança |
| G2 | Gráfico mensal | Barras de receita × despesa (consumo, faturas, investimentos) e linha de resultado acumulado; mês negativo em destaque |
| G3 | Maiores categorias de consumo | Ranking de categorias (conta + cartão, sem investimentos); passar o mouse mostra os lançamentos; clicar lista todos |
| G4 | Orçamento × planejado | Por categoria: orçado, planejado (gasto da conta + compras de cartão da categoria) e % de uso |
| G5 | Lista de lançamentos | Painel que abre ao clicar numa categoria, com todos os lançamentos dela |
| G6 | Tabela mensal | Receita, consumo, faturas, investimentos, despesa, resultado, acumulado e % de poupança por mês |
| G7 | Alertas do período | Resultado negativo no mês, mais os alertas de cartão |

### 2.3 Aba "Cartões"
| # | Análise | O que mostra |
|---|---|---|
| C1 | KPIs de cartões | Total das faturas no filtro e destaques |
| C2 | Faturas por cartão | Barras por mês empilhadas por cartão; clicar numa barra filtra o mês |
| C3 | Composição das faturas | Quanto é recorrente/assinatura, parcelado ou avulso, por mês |
| C4 | Cartão × mês | Tabela com valor da fatura, % do limite, divergência entre a soma das compras e a fatura registrada |
| C5 | Por cartão e categoria | Gasto de cada cartão por categoria |
| C6 | Compras | Lista com busca por descrição ou categoria |
| C7 | Alertas de cartões | Fatura acima de 90% do limite, acima do limite, divergência maior que R$ 1,00 |

### 2.4 Regras de cálculo do original (para manter)
- **Sem dupla contagem:** a despesa do mês é o consumo da conta + investimentos + **faturas**.
  As compras do cartão só detalham os cartões e nunca somam de novo na despesa.
- Compras de cartão são agrupadas pelo **mês da fatura**.
- **Tipo da compra** pela parcela: sem parcela ou 1/1 = avulsa; total até 48 = parcelada;
  total acima de 48 = recorrente (assinatura ou série longa).
- **% de poupança** = (receita − consumo − faturas) ÷ receita. Investimento conta como poupança.
- **Divergência** quando |soma das compras − fatura registrada| > R$ 1,00.

## 3. De onde vem cada dado no Controle Financeiro

| Dado do original | Origem no original | Origem no Controle Financeiro | Situação |
|---|---|---|---|
| Receita | Lançamentos de receita da conta (Organizze) | Receitas do Controle Semanal: previsto (orçamento) e recebido (marcado como Recebido) | Tem |
| Consumo da conta | Despesas da conta, por categoria do Organizze | Contas do Controle Semanal (Essencial e Estilo de vida fora do cartão): previsto e pago | Tem, mas por **item do orçamento**, não por categoria do Organizze |
| Investimentos | Categoria principal "Investimentos" | Grupo Investimentos do orçamento (contas e, se no cartão, ORÇADO do cartão) | Tem |
| Faturas | Faturas do Organizze | Tabela `faturas` (Organizze ou importação CSV/XLSX); sem fatura, usa o ORÇADO do cartão | Tem |
| Compras do cartão (data, descrição, valor, parcela, categoria) | Detalhe das faturas | Tabela `compras` | Tem |
| Limite do cartão | Arquivo `limites_cartoes.json` | **Não tem.** Proposta: campo "limite" no cadastro do cartão, preenchido pelo Organizze (`limit_cents`) ou à mão | Falta |
| Orçamento por categoria | Orçamentos do Organizze | Orçamento por **item** do app (mais completo, mês a mês) | Tem, em outro formato |
| Gasto de Estilo de vida | Compras de cartão por categoria | Lançamento manual semanal (tela Estilo de vida) **e** compras do cartão | Tem os dois; ver decisão D2 |
| Lançamentos da conta corrente (extrato) | `/transactions` do Organizze | **Não buscamos.** | Falta; ver decisão D1 |

## 4. Proposta da tela "Análises"

Novo item no menu, **Análises**, com as duas abas do original e os mesmos filtros no topo
(ano, mês, régua de meses, chips de cartão e categoria/item). Um seletor **Previsto × Realizado**
troca a base dos números:
- **Previsto:** orçamento do mês (receitas, contas e ORÇADO dos cartões).
- **Realizado:** o que foi recebido e pago no Controle Semanal + faturas reais dos cartões.
  Mês ainda em aberto mistura realizado (o que já tem) com previsto (o resto), com aviso.

### 4.1 Aba "Análise geral" (adaptação)
- **G1 KPIs:** mês selecionado e próximos 12 meses: receita, despesa, resultado (sobra) e % de poupança.
- **G2 Gráfico mensal:** receita × despesa empilhada em **Essencial (contas)**, **Estilo de vida
  (contas)**, **Faturas dos cartões** e **Investimentos**, com linha da sobra acumulada.
- **G3 Maiores gastos:** ranking que junta itens do orçamento pagos fora do cartão e categorias das
  compras de cartão (ver D3). Clique abre a lista (G5).
- **G4 Orçamento × realizado:** por item do orçamento: orçado, realizado e % de uso, com barra e
  alerta em 80% e 100% (mesma régua da tela Estilo de vida).
- **G6 Tabela mensal** e **G7 Alertas** (sobra negativa, item acima do orçado, alertas de cartão).

### 4.2 Aba "Cartões" (adaptação)
Praticamente igual ao original, com os dados das tabelas `faturas` e `compras`:
C1 a C7, incluindo composição recorrente/parcelada/avulsa, % do limite (depois do campo novo),
divergência compras × fatura, por cartão e categoria, lista de compras com busca e alertas.
Acrescenta a coluna **ORÇADO** do app ao lado da fatura, para ver orçado × fatura por cartão e mês.

### 4.3 Interação
- Gráficos em SVG próprio, com dica ao passar o mouse e foco por teclado.
- Clicar num mês (barra ou régua) filtra a tela; clicar numa categoria abre a lista.
- Funciona offline; nada sai do computador.
- Exportar a tela para Excel (aproveitando o exportador atual).

## 5. Requisitos não funcionais
- Cálculos no servidor (Python), em centavos; o navegador só desenha.
- Abrir a tela em menos de 1 s com 24 meses de dados.
- Testes automatizados com dados fictícios para: sem dupla contagem, % de poupança, tipo de compra,
  divergência, % do limite, previsto × realizado e mês da fatura.
- Visual coerente com o resto do app (cores e componentes atuais).

## 6. Fora do escopo
- Escrever no Organizze.
- Saldo projetado dia a dia da conta corrente (RF5 do organizze-app), a não ser que D1 seja "sim".
- Versão para celular.

## 7. Decisões em aberto (preciso da sua resposta)

| # | Pergunta | Opções | Recomendação |
|---|---|---|---|
| D1 | Buscar também o extrato da conta corrente no Organizze (`/transactions`, mês a mês, só leitura)? | (a) Não: usar só o que é marcado no Controle Semanal. (b) Sim: trazer o extrato para ter categorias da conta e o saldo dia a dia | **(a)** para a primeira versão: o app já tem previsto e pago; (b) entra depois se fizer falta |
| D2 | No "realizado" de Estilo de vida, qual fonte vale? | (a) O lançamento manual semanal. (b) As compras do cartão. (c) Mostrar os dois lado a lado | **(c)**: o manual é o seu controle, e o cartão confere |
| D3 | Ranking de gastos por quê? | (a) Itens do orçamento. (b) Categorias do Organizze/arquivo. (c) Itens, com a categoria do cartão no detalhe | **(c)** |
| D4 | Limite do cartão | (a) Puxar do Organizze. (b) Digitar no cadastro. (c) Os dois (Organizze preenche, você pode mudar) | **(c)** |
| D5 | Regra "recorrente = mais de 48 parcelas" | Manter igual ao original ou mudar o corte | **Manter** |
| D6 | Período padrão ao abrir | (a) Ano atual inteiro. (b) Mês atual + próximos 12 (como o original) | **(b)** |
| D7 | Tema escuro | Só nesta tela, no app todo, ou nenhum | **Nenhum** agora (o app é claro) |

## 8. Critérios de aceite
1. Para um mesmo período e base (previsto), a sobra da tela Análises bate com a do Orçamento e a do
   Controle Semanal.
2. A soma das faturas da aba Cartões bate com a linha de cada cartão no Controle Semanal.
3. Nenhum valor aparece duas vezes (compra de cartão nunca soma junto com a fatura).
4. Os alertas de cartão disparam nos mesmos casos do original (90%, acima do limite, divergência > R$ 1,00).
5. Tudo funciona sem internet, exceto o botão Atualizar do Organizze.

## 9. Etapas de implementação (depois da aprovação)
1. Cálculos no servidor (`app/analises.py`) e testes.
2. Aba Cartões (é a que já tem todos os dados) e campo de limite do cartão.
3. Aba Análise geral com previsto × realizado.
4. Filtros, régua de meses, interação e exportação.
5. Novo executável e instalador.

---

## Anexo: prompt para pedir a implementação

> Implemente no app Controle Financeiro (C:\dev\Controle_Financeiro) a tela **Análises** descrita em
> `docs/PRD_relatorio_dashboard.md`, com as decisões D1 a D7 que eu aprovei. Leia antes o
> `lib/gerar_dashboard.py` do `C:\dev\organizze-app` **só para consulta** (pasta somente leitura:
> não crie, altere nem rode nada lá). Reescreva as regras de cálculo neste projeto, em centavos, com
> testes de dados fictícios, sem bibliotecas de gráfico externas. Trabalhe nas etapas da seção 9 e
> mostre cada uma funcionando antes da próxima. Sem push nem PR sem pedido.
