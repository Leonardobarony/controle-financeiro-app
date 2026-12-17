# Auditoria de UX — Controle Financeiro (Fase 1)

Data: 17/12/2026. Nenhum arquivo do app foi alterado. Todos os nomes e valores citados são fictícios.

## Como foi feita

- Leitura de `app/web/` (CSS, HTML e todos os scripts; o `guia.html` só foi visto na tela).
- App rodando em navegador (Chromium), com pasta de dados temporária, planilha fictícia, 2 cartões e
  algumas compras. Tamanhos: 1360×860, 1920×1040 e 1088×688 (equivale a zoom do Windows em 125%).
- Contraste calculado pelas cores do `app.css`. `pytest`: 513 testes passando.
- Guia de critérios: skill `ui-ux-pro-max`. A `frontend-design` não foi usada: está desativada para
  acionamento automático (`skillOverrides`).
- **Não testado:** a janela pywebview, o leitor de tela, e o fluxo completo de importar planilha e
  fatura com arquivo (prévia, confirmar, desfazer). Esses ficaram avaliados só pelo código.

Legenda: **[visto]** confirmado na tela ou por medição; **[código]** concluído pela leitura do código.

## Resumo

| Severidade | Qtde | Tema principal |
|---|---|---|
| Crítico | 1 | Detalhe da fatura não abre |
| Alto | 8 | Foco e edições perdidos, tabelas sem cabeçalho/coluna fixos, campos sem nome, grade apertada |
| Médio | 14 | Estados vazios, erros, hierarquia, consistência |
| Baixo | 8 | Acabamento |

O que já está bom e deve ser mantido: a identidade Marinho & Ouro; o contraste de **texto** (todos os
pares medidos passam AA, mínimo 4,50:1); números tabulares alinhados à direita; a grade do Orçamento com
cabeçalho, 1ª coluna e Sobra fixos; a gaveta de item com "descartar alterações?"; foco visível; textos de
ajuda claros; respeito a `prefers-reduced-motion`.

---

## Componentes repetidos (mapa)

| Componente | Como está hoje | Onde | Observação para a Fase 3 |
|---|---|---|---|
| Botões | `.primario`, padrão, `.texto`, `.perigo`, `.perigo.cheio`, `.mini`, `.link`, `.chip`, `.seg`, `.abas`, `.g-abas`, `.chip-btn`, `.pessoa`, `.rg` | todas | 3 estilos de aba/segmento para a mesma função |
| Cards | `.painel` (+ `.alerta`, `.perigo`), `.kpi` (+ `.principal`), `.cartao-entrada` | todas | `.kpi` também é usado como card de texto em Exportar |
| Tabelas | `.tabela`, `.grade-wrap table.grade`, `table.mes`, `table.manual`, `.tip-tab`, tabela solta em `.painel` | todas | 6 variantes, com paddings diferentes |
| Formulários | `.campo`, `.linha-campos`, `.dupla`, `.meses`, `.marca-ok`, `label.aparece`, `.chave` | todas | rótulo às vezes visível, às vezes só placeholder |
| Cabeçalho de tela | `.cabecalho` em algumas; `<h1>` + `.sub` soltos em outras | todas | unificar |
| Barra de filtros | `.filtros` (Orçamento), `.filtros-an` (Análises, Parcelas), `.acoes` com `navMes` (Semanal, Estilo) | 5 telas | unificar |
| Seletor de mês/ano | `navMes` | 6 lugares | bom; é o componente mais consistente |
| `<dialog>` | `#dlgGlobal` (7 usos) e `#dlg.gaveta`; conteúdos `.dlg-corpo` e `.dlg-conta` | Cartões, Semanal, Config, entrada | 2 estruturas internas, sem botão × nem título ligado (`aria-labelledby`) |
| Popovers | `.menu-cartao`, `.menu-chip`, `#aviso`; `#anTip` (tooltip próprio) | Cartões, Início, Análises | os dois menus têm CSS quase idêntico |
| Toast | `#aviso` (sucesso, info, erro) | todas | um por vez; erro fica até fechar |
| Confirmação | 4 `confirm()` nativos + 3 confirmações próprias diferentes | ver abaixo | criar um diálogo único |
| Etiquetas | `.etiqueta` (+ `sug`, `ok`, `erro`, `org`), `.selo`, `.qtd` | todas | |
| Barras de progresso | `.barra`, `<progress>`, `.rank-bar`, `.rg-bar` | 4 telas | `<progress>` é dourado |
| Carregando | `.esqueleto` (só na troca de tela) | todas | |
| Vazio | `.vazio`, `.vazio-linha`, `<p class="muted">`, `VAZIO_AN` | todas | 4 formas diferentes |

`confirm()` nativos: desfazer/refazer importação (`app.js:199`), excluir categoria (`categorias.js:31`),
restaurar backup (`configuracoes.js:63`), criar ano (`orcamento.js:213`).

Confirmações próprias: excluir cartão (diálogo), excluir item (faixa no rodapé da gaveta), excluir compra
(linha extra na tabela). "Remover" parcela e exceção não pede confirmação.

---

## Crítico

**C1. Clicar no nome do cartão no Controle Semanal dá erro.** [visto]
Aparece "rota desconhecida: /api/fatura" e a lista de compras não abre. `abrirCompras`
(`configuracoes.js:87`) chama `GET /api/fatura`, que não existe mais no servidor: saiu no commit
`2b439f8` (remoção do Organizze). A regra continua em `faturas.compras_da_fatura`, com teste.
A correção é **no backend** (recriar a rota), que a sua restrição proíbe tocar: **preciso de autorização**.

## Alto

**A1. O foco do teclado se perde depois de cada ação na própria tela.** [código]
Mudar um status no Controle Semanal, marcar linha na prévia da fatura, pagar no Início ou abrir meta em
Investimentos redesenha o bloco inteiro via `innerHTML`. Quem usa teclado volta ao começo.

**A2. Salvar um cartão descarta o que foi digitado nas outras linhas.** [código]
`app.js:119` recarrega a tela inteira, incluindo a linha "cartão novo". Não há aviso.

**A3. Tabelas longas perdem o cabeçalho ao rolar.** [código]
`.tabela { overflow: hidden }` impede o `position: sticky` do `thead`. Afeta Controle Semanal
(1.462 px de altura), Importar (1.679 px), Configurações e Cartões.

**A4. Parcelas: a coluna de rótulos some na rolagem horizontal.** [visto + código]
A tabela "Comprometido por mês" mede 3.504 px em 1.066 px úteis e não tem 1ª coluna fixa.

**A5. Campos sem nome acessível.** [visto]
Cartões (nome, fechamento, vencimento, limite), Controle Semanal (vencimento, data e valor pago), forma de
pagamento na revisão da importação, arquivo da planilha, busca de compras e pastas de backup.
O leitor de tela anuncia só "campo de edição".

**A6. Grade do Orçamento apertada em 1360×860.** [visto]
Título, texto, 4 KPIs e chips ocupam cerca de 310 px. Sobram ~6 linhas de item e Jan–Ago; Set, Out, Nov,
Dez e Total ficam fora. Em 1920×1040 cabe tudo. Sugestões: KPIs compactos numa faixa, coluna de item
menor, coluna Total fixa à direita.

**A7. Erros de formulário aparecem longe do campo.** [visto]
"Informe o nome do item." surge como toast no canto, cobrindo o título da gaveta; o campo não é marcado
nem recebe foco (sem `aria-invalid`). Vale para todos os formulários fora da tela de entrada e dos
diálogos de senha.

**A8. Ações sem indicação de andamento nem proteção contra duplo clique.** [código]
Salvar/Cadastrar cartão, categoria, pessoa, backup, exportações e confirmar fatura não desabilitam o
botão. Importar e exportar podem demorar sem nenhum sinal.

## Médio

**M1. Análises vazia mostra dados sem sentido.** [visto] Ano sem dados: eixo com "R$ 0" repetido 6 vezes,
12 linhas de "—" e KPIs em "—". Falta um estado vazio único, com o próximo passo. Na revisão, o ano
aberto era o atual (vazio), embora houvesse orçamento em outro ano fora do período de 48 meses.

**M2. Estados vazios inconsistentes.** [visto] Início sem cartão mostra só o cabeçalho da tabela de
faturas; "Atrasadas" e "Próximos 7 dias" vazios ocupam dois cards grandes; "Sobra realizada —" parece
dado faltando.

**M3. Falhas de carga sem saída.** [código] "Não consegui carregar" não tem "Tentar de novo"; o painel
"Dados e backup" não trata erro (`configuracoes.js:19`) e fica em branco; sem servidor, a mensagem é o
texto técnico do navegador (em inglês).

**M4. Data fora do padrão.** [visto] Importar planilha mostra "2026-12-17 06:29:43" na "Última importação".

**M5. Barra de filtros de Análises quebra em duas linhas** [visto] na aba Cartões ("Exportar para Excel"
fica sozinho) e, por ser fixa, rouba altura da tela ao rolar.

**M6. Análises é longa e sem índice.** [visto] 1.800 a 2.200 px, com rolagem dentro de rolagem (tabelas
limitadas a 440 px). Em "Cartão × mês", cada célula tem duas linhas e até 3 etiquetas, em 11 px.

**M7. Gráficos.** [visto] Barras "Despesa" (1,91:1) e "Avulsa" (2,32:1) quase somem no branco (mínimo
3:1). Investimentos não mostra valor ao passar o mouse e usa linha dourada (2,95:1).

**M8. Bordas de campos e botões fracas:** 1,67:1 (WCAG 1.4.11 pede 3:1). [visto]

**M9. Ouro diluído.** [visto] Cartões tem 3 botões dourados; "Salvar" fica em destaque mesmo sem nada
mudado. Em Investimentos, o ouro também aparece no `<progress>` e no gráfico, onde não significa "clique".

**M10. Cartões parece sempre em edição.** [visto] Todas as linhas são campos abertos, sem indicar o que
mudou; não mostra uso do limite nem a próxima fatura.

**M11. Navegação para leitor de tela.** [visto] Sem `aria-current` no menu, sem "pular para o conteúdo",
o foco não vai para a tela nova e o `<title>` não muda.

**M12. Abas sem teclado de abas.** [código] `role="tab"` sem setas, `aria-controls` ou `tabpanel` (exceto
na fatura); o `<nav class="abas">` perde a semântica de navegação.

**M13. Diálogo de fatura muda de tamanho e posição** ao trocar de aba; não tem × no topo. [visto]

**M14. Categoria com gasto e sem orçamento passa despercebida.** [visto] Em "Orçamento × realizado" mostra
"—" e barra vazia, sem alerta; "Sem categoria" com 0% ganha ✓ verde.

## Baixo

- **B1.** Sobretítulo falta em Parcelas, Investimentos, Assistente e Ajuda. [visto]
- **B2.** Menu: itens de "Dados" e "Sistema" sem ícone, com outra altura e fonte; sobra um divisor vazio
  no rodapé quando não há filtro. [visto]
- **B3.** Conta duplicada: chip no Início e bloco no menu, ambos com "Sair". [visto]
- **B4.** Percentual negativo usa "-" e dinheiro usa "−". [visto]
- **B5.** Alvos abaixo de 24 px: chave de ativo (20 px) e "+" do Estilo de Vida (22 px). [visto]
- **B6.** Texto em 11 px em etiquetas, gráficos, régua e `mini-info`. [código]
- **B7.** Raios (4, 6, 8, 10, 12, 14 px) e espaçamentos sem escala; estilos inline em `investimentos.js`
  e `parcelas.js`. [código]
- **B8.** Sem microinterações: hover e estados trocam sem transição. [código]

---

## Por tela

| Tela | Principal ponto forte | Principais itens |
|---|---|---|
| Início | resultado em destaque, pagar direto | M2, B3, A1 |
| Orçamento anual | grade fiel à planilha, edição na célula | A6, A7, M8 |
| Controle Semanal | quinzenas claras, status em um clique | C1, A1, A3, A5 |
| Estilo de Vida | enxuta e legível | B5 |
| Análises | conteúdo rico, clique para filtrar | M1, M5, M6, M7, M14 |
| Parcelas | responde a uma pergunta direta | A4, B1, B7 |
| Investimentos | metas e simulação juntas | M7, M9, B1 (simulação, a ação principal, fica no fim) |
| Cartões | tudo numa linha | A2, A5, M9, M10 |
| Importar | prévia e desfazer | A3, A5, M4 (tela mistura importar, histórico, relatório e revisão) |
| Exportar | dois caminhos claros | — |
| Assistente | passo a passo | B1; `textarea` estreito se comparado aos textos |
| Configurações | agrupada em cards | A3, A8, M3 (tela longa, sem índice) |
| Ajuda | índice próprio | B1; o guia tem cores próprias (não seguirá o tema) |
| Entrada | limpa, erro no lugar certo | — |

---

## Decisões que preciso de você antes da Fase 2

1. **C1:** autoriza recriar a rota `GET /api/fatura` (backend, só leitura, usando
   `faturas.compras_da_fatura`), com teste?
2. **Tema salvo na conta:** o pedido é guardar a escolha na conta, mas isso exige rota e gravação no
   backend, o que a restrição "não mexer em backend/API/banco" proíbe. `localStorage` não resolve: o
   pywebview abre em modo privado por padrão e não mantém o armazenamento entre aberturas. Proponho uma
   exceção mínima: um campo de preferência da conta e uma rota para lê-lo e gravá-lo.
3. **Tema escuro e tokens:** hoje `--superficie` é usado como "branco do texto sobre marinho" e
   `--marinho-800` como fundo e como cor de título. Na Fase 2 vou separar em tokens por função; nada muda
   no visual claro.
4. **Commits:** o `CLAUDE.md` pede commit só depois de você testar e aprovar; o seu pedido pede um commit
   por componente ou tela. Entendo como: commits locais separados, `push` só após a aprovação. Confirma?

## Ordem sugerida na Fase 3

C1 → componentes base e diálogo de confirmação (A7, A8, M8, M12, M13) → foco e redesenho (A1, A2) →
tabelas fixas (A3, A4) → telas, na ordem que você pediu.

---

# Depois da implementação (Fase 4) — 17/12/2026

Medido de novo no navegador, em 1360×860, com dados fictícios; itens não mensuráveis foram conferidos no
código. A janela pywebview e o leitor de tela continuam sem teste.

## Antes e depois

| Severidade | Antes | Resolvidos | Em parte | Pendentes |
|---|---|---|---|---|
| Crítico | 1 | 1 | 0 | 0 |
| Alto | 8 | 5 | 3 | 0 |
| Médio | 14 | 5 | 5 | 4 |
| Baixo | 8 | 4 | 1 | 3 |

| Medida | Antes | Depois |
|---|---|---|
| `pytest` | 513 | 516 |
| Campos visíveis sem nome acessível nas 13 telas | vários | 0 |
| Botões com menos de 24 px de altura | chave (20) e "+" (22) | 0 |
| Menor texto medido nas telas | 11 px | 12 px |
| Borda de campo sobre o fundo branco | 1,67:1 | cerca de 3,7:1 |
| Grade do Orçamento em 1360×860 | ~6 linhas de item, Jan–Ago | 17 linhas na grade, Jan–Ago |

## Situação por item

**Resolvidos:** C1, A2, A4, A5, A8, A3, M1, M4, M8, M11, M14, B4, B5, B6, B8.

**Em parte:**
- **A1** foco mantido no Controle Semanal e no Início; prévia da fatura e Investimentos não foram revistos.
- **A6** a grade ganhou altura, mas em 1360 px ainda rola para ver Set–Dez e Total.
- **A7** erro junto do campo nos formulários; importação de fatura por arquivo, revisão das formas de
  pagamento e restauração de backup seguem com o aviso no canto.
- **M2** estados vazios das Análises; Início não foi revisto.
- **M3** há "Tentar de novo" e mensagem em português; não foi simulado em todas as telas.
- **M9** Cartões não mostra botão dourado parado; Configurações ainda tem 3.
- **M10** dá para ver a linha alterada; uso do limite e próxima fatura não aparecem.
- **M12** setas trocam de aba; faltam `aria-controls` e `tabpanel`.
- **B7** cores e medidas em variáveis; ainda há estilos inline (Análises, principalmente).

**Pendentes:**
- **M5** filtros das Análises ainda ocupam duas linhas.
- **M6** Análises longa e sem índice.
- **M7** gráficos: contraste das barras não revisto, Investimentos sem valor ao passar o mouse.
- **M13** diálogo de fatura sem × no topo e sem título ligado.
- **B1** sobretítulos das telas não revistos.
- **B2** itens de Dados e Sistema do menu sem ícone.
- **B3** conta repetida no Início e no menu.
