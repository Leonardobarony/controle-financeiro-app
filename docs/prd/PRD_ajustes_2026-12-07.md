# PRD: Ajustes de navegação e ordenação (Orçamento anual e Controle Semanal)

**Versão:** 0.2 (decisões respondidas) · **Data:** 07/12/2026 · **Status:** decisões aprovadas, pronto para implementar

## 1. Contexto e objetivo

Usando o app no dia a dia, o Barony listou três ajustes de usabilidade em duas telas:

- **Orçamento anual** (`app/web/orcamento.js`, `app/orcamento.py`, `app/api_orcamento.py`): os itens
  aparecem na ordem em que foram criados ou movidos com as setas ▲▼, o que dificulta achar um item;
  a tabela é longa e não há como focar num grupo só.
- **Controle Semanal**, tabela **Contas** (`app/web/semanal.js`, `app/mes.py`): as contas aparecem
  por vencimento e, no mesmo dia, pela ordem do orçamento; não há separação visual entre as
  quinzenas, que é como o Barony paga as contas.

O objetivo é deixar as duas telas mais fáceis de ler e navegar, **sem mudar nenhum cálculo**.

Regras que continuam valendo:
- `C:\dev\organizze-app` é **somente leitura**: nada é criado, alterado ou executado lá.
- Dinheiro em centavos inteiros; nenhum nome ou valor real em código, testes ou Git.
- Visual coerente com o resto do app (cores e componentes atuais, como os chips da tela Análises).

## 2. Ajustes

### A1. Orçamento anual: itens em ordem alfabética, "Outros" por último

**Contexto.** Hoje os itens de cada grupo seguem a coluna `itens.ordem`, ajustada à mão pelas setas
▲▼ (`POST /api/itens/mover`). No print, o grupo Essencial mostra Plano de Celular, Convênio, Santa
Maria, Cartão Itau, Seguro Carro… fora de qualquer ordem.

**Requisito.**
1. Em cada grupo (**Receitas, Essencial, Estilo de vida, Investimentos**), os itens aparecem em
   ordem alfabética pelo nome.
2. A comparação ignora maiúsculas/minúsculas e acentos, no padrão do português
   ("Convenio Dataside", "Convênio", "Convênio_participação" ficam juntos e em ordem natural).
3. O item **"Outros"** é sempre a **última linha** do seu grupo, logo antes da linha de total.
   Só conta o nome **exato "Outros"** (ignorando maiúsculas e espaços nas pontas). Nomes como
   "Outros gastos" entram na ordem alfabética normal (decisão D2).
4. A ordem vale para a tela e para a exportação em Excel do orçamento, para ficarem iguais.
5. Um item novo ou renomeado entra direto na posição alfabética certa, sem precisar recarregar.
6. A ordem dos **grupos** não muda (Receitas, Essencial, Estilo de vida, Investimentos).
7. **Tirar as setas ▲▼** da tela do orçamento e a rota `POST /api/itens/mover`: a ordem é sempre
   alfabética, sem ajuste manual (decisão D1). A coluna `itens.ordem` pode ficar no banco, sem uso.

**Critérios de aceite.**
- Com itens "Seguro Carro", "Convênio", "Outros", "IPVA" no Essencial, a tela mostra Convênio, IPVA,
  Seguro Carro, Outros.
- "Outros" continua por último depois de criar um item "Zelador".
- Um item "Outros gastos" fica na posição alfabética (entre "IPVA" e "Seguro Carro"), não no fim.
- As setas ▲▼ não aparecem mais na tela.
- Acentos e maiúsculas não mudam a posição ("água" fica junto de "Agua").
- Totais por grupo, Sobra mensal e cartões de resumo continuam com os mesmos valores.
- Teste automatizado com nomes fictícios cobrindo acento, maiúscula e "Outros".

### A2. Controle Semanal, tabela Contas: ordem por data e separação das quinzenas

**Contexto.** Hoje a consulta em `app/mes.py` ordena por vencimento, grupo e ordem do orçamento.
O Barony quer achar as contas pela data e, no mesmo dia, pelo nome, e ver de cara o que é da
primeira e da segunda quinzena. Ele viu a simulação do layout abaixo e **aprovou exatamente assim**.

**Requisito.**
1. **Ordenação:** por data de vencimento (mais cedo primeiro) e, na mesma data, por nome da conta
   em ordem alfabética (mesma regra de acentos e maiúsculas do A1). As linhas de cartão seguem a
   mesma regra.
2. **Subtítulos de seção** dentro da tabela, ocupando a linha inteira:
   - **"Até o dia 15"** antes das contas com vencimento do dia 1 ao dia 15 (o dia 15 fica aqui);
   - **"Depois do dia 15"** antes das contas com vencimento do dia 16 em diante.
   - Cada subtítulo mostra, **alinhado à direita na coluna Valor**, o total previsto da quinzena.
3. **Visual da 2ª quinzena:**
   - subtítulo "Depois do dia 15" com **texto verde**, **borda inferior verde** e **fundo verde
     com ~14% de opacidade**;
   - linhas das contas depois do dia 15 com **fundo verde bem claro (~7% de opacidade)**.
   - Usar o verde de destaque do app (variável de cor já existente), não uma cor nova.
4. O subtítulo "Até o dia 15" usa o estilo neutro de linha de grupo (`tr.grupo`), para o verde
   marcar só a 2ª quinzena.
5. Uma seção sem contas não mostra subtítulo. Conta sem vencimento vai para o fim, numa seção
   **"Sem vencimento"** neutra, só se existir (hoje já vai para o fim por `COALESCE(..., '9999')`).
6. Mudar a data de uma conta move a linha para a posição e a seção certas ao salvar.
7. Status (A pagar/Pago), datas, valores pagos e a tabela **Quinzenas** continuam funcionando como
   hoje. A tabela **Receitas** não muda neste ajuste.

**Critérios de aceite.**
- Em fevereiro/2027, as contas de 05/02 aparecem em ordem alfabética (Convênio, Educação…,
  EmprestimoPJ, IPVA, LBY - Contabilidade, Monjaro, Pensão Gaby (1/2), Santa Maria).
- O total do subtítulo "Até o dia 15" é igual a "Pagamentos previstos" da linha **Até o dia 15** da
  tabela Quinzenas, e o de "Depois do dia 15" é igual ao da linha **Depois do dia 15**.
- Uma conta com vencimento no dia 15 fica na 1ª quinzena; no dia 16, na 2ª.
- Contraste do texto verde sobre o fundo verde claro legível (mínimo 4,5:1).

### A3. Orçamento anual: filtro por grupo, grupos recolhíveis e cabeçalho fixo

**Contexto.** A grade do orçamento é longa (dezenas de itens × 12 meses). O Barony pediu um filtro
no topo por grupo; foram sugeridas e **aprovadas** três melhorias juntas.

**Requisito (a): filtro em chips.**
1. Acima da grade, uma fileira de botões tipo chip lado a lado: **Todos · Receitas · Essencial ·
   Estilo de vida · Investimentos**. Mesmo componente visual dos chips da tela Análises (`.chips`).
2. Um chip por vez fica selecionado (padrão: **Todos**). Escolher um grupo mostra só aquele grupo
   (linha do grupo, itens e total); **Sobra Mensal continua sempre visível**.
3. O filtro só muda o que aparece. Os **cartões de resumo do topo ficam fixos**: continuam com os
   valores do ano inteiro, assim como totais e Sobra Mensal, calculados com **todos** os grupos
   (decisão D4).
4. O botão "+ item" do grupo continua funcionando com o filtro ligado.

**Requisito (b): grupos recolhíveis.**
1. Clicar no título do grupo (ex.: "Essencial") recolhe ou expande os itens daquele grupo.
2. Recolhido, o grupo continua mostrando **a linha do grupo com os totais por mês**.
3. Um ícone ▸/▾ ao lado do nome mostra o estado; o título é acessível por teclado (Enter/Espaço).
4. Clicar no botão "+ item" não recolhe o grupo.
5. O filtro e o recolhimento convivem: o filtro escolhe quais grupos aparecem, o recolhimento
   escolhe se os itens de cada grupo visível aparecem.
6. A tela sempre abre com o chip **Todos** e todos os grupos **abertos**; nada é guardado entre
   aberturas (decisão D3).

**Requisito (c): cabeçalho dos meses e Sobra Mensal fixos.**
1. Ao rolar a grade, a linha dos meses (Jan…Dez) e a linha **Sobra Mensal** ficam fixas no topo,
   e a coluna dos nomes continua fixa à esquerda (já existe).
2. **Corrigir o que aparece no print:** o fixo já existe em parte (`table.grade thead th` e
   `#totais tr.sobra`), mas as linhas de baixo aparecem por trás, entre o cabeçalho e a Sobra
   Mensal. As linhas fixas devem ter fundo opaco e ficar coladas, sem fresta.
3. A barra de chips também fica visível ao rolar (fixa acima da grade), para trocar de grupo sem
   voltar ao topo.

**Critérios de aceite.**
- Clicar em "Investimentos" mostra só o grupo Investimentos e a Sobra Mensal; os cartões do topo não
  mudam de valor.
- Recolher "Essencial" esconde os itens e mantém a linha Essencial com 10.820,74 etc. em cada mês.
- Rolando até o fim de Investimentos, os meses e a Sobra Mensal continuam visíveis e nenhuma linha
  aparece por trás delas.
- Ao abrir a tela (ou voltar para ela, ou reabrir o app), o filtro está em **Todos** e todos os
  grupos estão **abertos**: o estado não é guardado (decisão D3).
- Editar um valor com o grupo filtrado ou com outro grupo recolhido funciona normalmente.

## 3. Requisitos não funcionais
- Sem novas bibliotecas nem CDN; tudo offline.
- Ordenação feita num lugar só, no servidor (Python), usada pela tela e pela exportação.
- Testes automatizados com dados fictícios: ordem alfabética com acentos, "Outros" por último,
  ordem das contas por data + nome, limite do dia 15/16 e total das quinzenas.
- Nenhum dado é apagado ou migrado; a coluna `itens.ordem` pode continuar no banco.

## 4. Fora do escopo
- Mudar cálculos, totais, quinzenas ou o que entra no Controle Semanal.
- Ordenar a tabela Receitas do Controle Semanal.
- Filtro por item ou busca por texto no orçamento.

## 5. Decisões (respondidas pelo Barony em 07/12/2026)

| # | Pergunta | Decisão |
|---|---|---|
| D1 | Setas ▲▼ para mover itens no orçamento | **Tirar.** A ordem é sempre alfabética |
| D2 | Que itens contam como "Outros" | **Só o nome exato "Outros"** |
| D3 | Lembrar filtro e grupos recolhidos | **Não.** Sempre abre com Todos e grupos abertos |
| D4 | O filtro muda os cartões de resumo do topo | **Não.** Os cartões ficam fixos, com o ano inteiro |

## 6. Etapas de implementação (depois da aprovação)
1. A1: ordenação no servidor + testes; tirar as setas ▲▼ e a rota de mover; exportação.
2. A2: nova ordem das contas, subtítulos com totais e cores da 2ª quinzena + testes.
3. A3: chips, grupos recolhíveis e correção do cabeçalho fixo (sem guardar estado).
4. Gerar novo executável e instalador para o Barony testar.

## 7. Fluxo de entrega (regra do projeto)
1. Depois de cada ajuste implementado, **o Barony testa e aprova**.
2. **Só depois da aprovação:**
   - atualizar o Guia e o "Como usar o Controle Financeiro" (menu Ajuda, `docs\guia.html` e
     `dist\Como usar - Controle Financeiro.html`) com as mudanças (ordem alfabética, quinzenas,
     filtro e grupos recolhíveis);
   - registrar no `CHANGELOG.md`;
   - fazer commit e enviar para o GitHub `Leonardobarony/controle-financeiro-app`.
3. Nunca tocar em `C:\dev\organizze-app`.

---

## Anexo: prompt para pedir a implementação

> Implemente no app Controle Financeiro (C:\dev\Controle_Financeiro) os ajustes A1, A2 e A3 descritos
> em `docs/PRD_ajustes_2026-12-07.md`, com as decisões da seção 5: tirar as setas ▲▼ (ordem sempre
> alfabética), só o nome exato "Outros" vai para o fim do grupo, o Orçamento sempre abre com "Todos"
> e grupos abertos (sem guardar estado) e o filtro não muda os cartões de resumo. Não mude nenhum
> cálculo. Faça a ordenação no servidor, com testes de dados fictícios, sem bibliotecas novas. Não
> crie, altere nem rode nada em C:\dev\organizze-app. Trabalhe nas etapas da seção 6 e me mostre cada
> uma funcionando para eu testar e aprovar. Só depois da minha aprovação atualize o Guia e o "Como
> usar", faça commit e envie para o GitHub (Leonardobarony/controle-financeiro-app).
