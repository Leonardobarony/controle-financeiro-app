# PRD: Upgrade visual e de UX/UI do Controle Financeiro (paleta Marinho & Ouro)

**Versão:** 0.1 · **Data:** 08/12/2026 · **Status:** implementado (conferido em 15/12/2026), com o polimento visual de 15/12/2026

**Prévia visual:** `upgrade_visual/previa_orcamento.html` (abrir no navegador; com `#gaveta` no fim
do endereço mostra o novo Editar item). Prints: `upgrade_visual/previa_orcamento.png` e
`upgrade_visual/previa_gaveta.png`. Os valores da prévia são fictícios.

## 1. Contexto e objetivo

O app funciona bem, mas o visual ainda é de "planilha com moldura": barra lateral verde-escura, verde
usado ao mesmo tempo como cor de marca, de botão, de "pago", de positivo e de gráfico, e cores soltas
no CSS. O Barony quer um app com cara **profissional**, usando a regra **60/30/10** das referências
que mandou:

| Referência | 60% principal | 30% secundária | 10% destaque |
|---|---|---|---|
| A (advocacia "veredito") | Azul Marinho Noturno `#142844` | Marfim Pérola `#F3EFE6` | Ouro Envelhecido `#B8904A` |
| B (passeios "cardume") | Azul Casco `#0E1A2B` | Branco Vela `#E9F1F5` | Amarelo Boia `#FFC83D` |

A lição das duas referências: **a cor de destaque aparece só onde se pede o clique** ("repara onde
fica a cor que pede o clique").

Objetivo: trocar a paleta inteira por um sistema de cores com nomes de função (tokens), deixar claro
o que é ação, o que é positivo/negativo e o que é informação, e aplicar algumas melhorias de UX/UI
que dão cara de produto, **sem mudar regras de negócio, cálculos nem banco**.

## 2. Recomendação de paleta: A adaptada ("Marinho & Ouro")

**Recomendo a referência A**, com ajustes para uso em app financeiro de tela cheia:

- **Marinho transmite confiança e sobriedade** (é a cor mais usada por bancos e corretoras) e funciona
  bem como moldura (barra lateral, cartão de Sobra, linha de Sobra mensal).
- **Marfim como fundo** cansa menos a vista que branco puro em sessões longas de planilha, e o branco
  fica reservado para as superfícies de dados (tabelas, cartões, formulários), o que dá profundidade.
- **Ouro como destaque** é elegante e não briga com o vermelho/verde dos valores. O Amarelo Boia (B) é
  vibrante demais para um app de uso diário e, em fundo claro, quase some.
- A referência B fica como base de um **modo escuro opcional** (fase 2, decisão D3).

Ajustes feitos sobre a paleta A:
1. **Texto no botão dourado é marinho, nunca branco.** Branco sobre `#B8904A` tem contraste 2,9:1
   (reprova WCAG AA); marinho sobre ouro tem 5,0:1 (aprova).
2. **"A pagar"/alerta deixa de ser amarelo/âmbar** (se confundiria com o ouro). Vira terracota `#A8521A`.
3. **Gráficos não usam ouro**, para o ouro continuar significando "clique aqui".
4. O marinho ganha uma escala (50 a 950) para hover, linhas e fundos sutis.

## 3. Tokens de cor

Substituem o `:root` atual de `app/web/app.css`. Todo o CSS passa a usar só estes nomes.

### 3.1 Marca, base e destaque

| Token | Hex | Uso |
|---|---|---|
| `--marinho-950` | `#0B1626` | texto sobre ouro, sombras |
| `--marinho-900` | `#102038` | fim do degradê da barra lateral |
| `--marinho-800` | `#142844` | **cor principal**: barra lateral, cartão Sobra, linha Sobra mensal, chip selecionado, títulos h1 |
| `--marinho-700` | `#1E3A5F` | hover de elementos marinho |
| `--marinho-500` | `#3D5A80` | foco do teclado, ícones |
| `--marinho-200` | `#C9D3E1` | bordas sobre marinho claro |
| `--marinho-100` | `#E4E9F1` | aba ativa, contadores |
| `--marinho-50` | `#F1F4F8` | hover de linha da tabela |
| `--marfim` | `#F3EFE6` | **fundo das telas** |
| `--marfim-claro` | `#FAF8F3` | cabeçalho de tabela, coluna Total, linhas de total, rodapé de diálogo |
| `--superficie` | `#FFFFFF` | tabelas, cartões, formulários |
| `--linha` | `#E4DFD3` | bordas e divisórias (tom quente, combina com marfim) |
| `--linha-forte` | `#CFC8B8` | borda de botão secundário, inputs, fim do cabeçalho |
| `--texto` | `#142033` | texto principal |
| `--suave` | `#5E6B7D` | rótulos, legendas (contraste 4,7:1 sobre marfim) |
| `--ouro` | `#B8904A` | **somente**: botão primário (1 por tela), marcador do menu ativo, sublinhado do mês atual, monograma |
| `--ouro-hover` | `#A47D3A` | hover do botão primário |
| `--ouro-claro` | `#F4EAD5` | (reserva) fundo de destaque raro, ex.: item recém-criado |

### 3.2 Semânticas (valores e estados)

| Token | Hex | Claro (fundo) | Uso |
|---|---|---|---|
| `--positivo` | `#1E7A4F` | `#E3F2EA` | Pago, Sobra positiva quando é o assunto, barras dentro do limite |
| `--negativo` | `#B3261E` | `#FBE8E6` | valores negativos, atrasado, estourou limite, excluir |
| `--alerta` | `#A8521A` | `#FCEEE2` | A pagar, 80% do limite, avisos |
| `--info` | `#2F6FB0` | `#E6F0FA` | valor que vem da fatura do Organizze, dicas |

Sobre fundo marinho (Sobra mensal, cartão principal): negativo `#FFB4A8`, positivo `#8FE0B5`.

### 3.3 Cores dos grupos (faixa lateral do grupo, chips e gráficos)

| Grupo | Hex |
|---|---|
| Receitas | `#2F6FB0` |
| Essencial | `#6B7A90` |
| Estilo de vida | `#8E5BB5` |
| Investimentos | `#1F8A8A` |
| Faturas (Análises) | `#C0587E` |
| Despesas (Análises) | `#98A3AE` |

As séries `.s1`–`.s6` e `.t1`–`.t3` dos gráficos de Análises são revistas para não usar ouro nem
âmbar e para combinar com o marinho (ex.: `#2F6FB0`, `#1F8A8A`, `#8E5BB5`, `#C0587E`, `#6E8B3D`, `#6B7A90`).

### 3.4 Regras de uso (60/30/10)

- **60% marinho/marfim de moldura**: barra lateral marinho, fundo marfim. Não pintar áreas grandes de
  conteúdo de marinho, só o "fecho" (Sobra).
- **30% superfícies brancas**: tudo que é dado fica em branco.
- **10% ouro**: no máximo **um botão dourado por tela** (a ação principal: "Novo item", "Salvar",
  "Importar", "Atualizar faturas"…). Os outros botões são secundários (contorno marinho) ou texto.
- Verde e vermelho **só para significado** (positivo/negativo, pago/atrasado), nunca como decoração.

## 4. Melhorias de UI (aparência)

| # | Melhoria | Detalhe |
|---|---|---|
| U1 | **Tokens no CSS** | Reescrever `:root` com a seção 3 e trocar as ~64 cores fixas espalhadas em `app.css` (hachuras, `#e9f3fb`, `#fff6f4`, séries de gráfico, etc.) por tokens. Nenhuma cor fixa nos `.js`. |
| U2 | **Barra lateral nova** | Degradê marinho 800→900; monograma "CF" dourado + "Controle Financeiro"; ícones SVG finos (inline, sem biblioteca) nas 5 telas principais; item ativo com fundo translúcido e **barrinha dourada à esquerda**; seções "Dados" e "Sistema" com rótulo pequeno em caixa alta; botão "Atualizar do Organizze" com contorno claro e status com bolinha verde ("Sincronizado hoje às 09:12"). |
| U3 | **Tipografia** | Segoe UI Variable (Display nos títulos, Text no corpo), sem fonte externa (app offline). Escala: 11 (rótulos caixa alta, espaçamento .12em) · 13 (tabela) · 14 (corpo) · 16 (h2) · 22 (KPI) · 26 (h1) · 28 (KPI principal). Sobretítulo pequeno em caixa alta acima do h1 ("PLANEJAMENTO", "DIA A DIA", "ANÁLISE"). Números sempre `tabular-nums`. |
| U4 | **Cartões de resumo (KPI)** | Rótulo caixa alta com quadradinho da cor do grupo; "R$" menor e cinza antes do valor; linha de detalhe (ex.: "65,6% da receita"); cartão principal (Sobra) em marinho com barrinha de proporção. Sombra leve (1–3px). |
| U5 | **Botões** | Hierarquia: primário (ouro, texto marinho, 1 por tela) · secundário (branco, contorno `--linha-forte`, texto marinho) · terciário (só texto) · perigo (texto vermelho; cheio só na confirmação). Ícone opcional à esquerda. Raio 8px, altura uniforme. |
| U6 | **Grade do Orçamento anual** | Cabeçalho em marfim-claro, meses em caixa alta; **mês atual com sublinhado dourado** e coluna levemente tingida; linha de grupo com **faixa de 4px na cor do grupo**, seta de recolher e contador de itens; itens recuados; **zero vira "—" cinza**; negativos com sinal "−" e vermelho; hover de linha em `--marinho-50`; coluna Total com fundo marfim-claro; **Sobra mensal em barra marinho fixa** abaixo do cabeçalho; valores do Organizze em azul-info com etiqueta "fatura". Ver prévia. |
| U7 | **Chips de filtro** | Pílulas com bolinha da cor do grupo; selecionado = marinho cheio com texto branco. Mesmo padrão nos chips de Análises. |
| U8 | **Controle Semanal** | Status como **etiquetas** (Pago verde, A pagar terracota, Atrasado vermelho, Não se aplica cinza) no lugar do select colorido, abrindo o select ao clicar. 2ª quinzena mantém a regra aprovada, trocando o verde pelo **marinho** (fundo `--marinho-50`, subtítulo com borda marinho), para não confundir com "pago". |
| U9 | **Diálogos e avisos** | Fundo do véu em marinho translúcido; cantos 12px; avisos (toasts) com ícone e cor por tipo (sucesso verde, erro vermelho, info marinho), somem sozinhos em 4s, exceto erro. |
| U10 | **Estados vazios e carregando** | Mensagem + ação sugerida (ex.: "Nenhum item em Investimentos. **Novo item**"); enquanto carrega, linhas "esqueleto" cinza em vez de tela em branco. |

## 5. Melhorias de UX (uso)

| # | Melhoria | Por quê |
|---|---|---|
| X1 | **Editar item em gaveta lateral** (abre da direita, 520px) no lugar do modal longo | O modal atual é comprido e esconde a grade. A gaveta mantém a grade visível ao fundo, tem **cabeçalho fixo** (grupo, nome, total do ano) e **rodapé fixo** com Salvar/Cancelar sempre à vista e "Excluir item" afastado à esquerda. Conteúdo dividido em abas: **Geral e valores** · **Divisão no mês** · **Histórico** (se não houver histórico, a aba não aparece). Valores por mês em grade 4×3. Ver `previa_gaveta.png`. |
| X2 | **Atalhos de teclado** | `Esc` fecha gaveta/diálogo; `Ctrl+S` salva; `Ctrl+N` novo item no Orçamento; `Alt+1…5` troca de tela; `Ctrl+←/→` mês/ano anterior/seguinte. Dica dos atalhos no rodapé da gaveta e no Guia. |
| X3 | **"Repetir para os meses seguintes"** no campo de valor mensal (gaveta) | Hoje é preciso digitar 12 vezes um valor fixo. Botão/menu no campo: repetir até dezembro / até o fim do item. |
| X4 | **Confirmação de saída** | Fechar a gaveta com alterações não salvas pergunta "Descartar alterações?". |
| X5 | **Feedback de salvar** | Após salvar, a linha editada pisca suavemente (fundo `--ouro-claro` por 1,5s) e aparece o toast "Item salvo". |
| X6 | **Valores mais legíveis** | Mesmo formato em todo o app: `R$ 1.234,56`, negativo `−R$ 1.234,56` em vermelho, zero como "—". Função única em `componentes.js` (reaproveitar a que já existe). |
| X7 | **Acessibilidade** | Contraste mínimo 4,5:1 em todo texto (tokens já validados); foco visível em marinho-500 (dourado sobre marinho na lateral); áreas de clique mínimas de 32px; nada comunicado só por cor (negativo também tem "−", status também tem texto). |
| X8 | **Status do Organizze sempre visível** | Bolinha verde/terracota/vermelha + "Sincronizado hoje às HH:MM" / "Última sincronização há 3 dias" / "Falhou: ver Cartões". |

Fora do escopo: mudar cálculos, regras, banco, rotas da API, nomes de telas ou o fluxo de importação.

## 6. Telas afetadas

Todas recebem U1–U5, U9 e X2/X6/X7 automaticamente pelos tokens. Mudanças específicas:
- **Orçamento anual**: U6, U7, X1, X3, X4, X5 (tela-modelo; fazer primeiro).
- **Controle Semanal**: U8, estados vazios.
- **Início / Estilo de vida**: novos KPIs (U4), barras de limite com positivo/alerta/negativo.
- **Análises**: paleta dos gráficos (3.3), chips (U7), abas com sublinhado marinho.
- **Cartões, Importar, Exportar, Configurações, Ajuda**: só herdam o tema e a hierarquia de botões.
- **Guia (`app/web/guia.html`)**: aplicar os mesmos tokens para o guia combinar com o app.

## 7. Critérios de aceite

1. `app/web/app.css` não tem nenhuma cor em hex/rgb fora do bloco `:root` (exceto `rgba` de sombra
   baseado em marinho); os `.js` não têm cores fixas.
2. Em cada tela há **no máximo um** botão dourado.
3. Nenhum texto fica abaixo de 4,5:1 de contraste (conferir rótulos `--suave` sobre marfim e branco,
   e texto sobre ouro).
4. Orçamento anual fica como na prévia: Sobra mensal marinho fixa ao rolar, sem fresta; mês atual com
   sublinhado dourado; zero como "—"; negativos vermelhos com "−"; filtro por chips continua funcionando.
5. Editar item abre em gaveta com rodapé fixo; `Esc` fecha (pedindo confirmação se houver alteração);
   `Ctrl+S` salva; todos os campos e regras atuais do modal continuam (início/fim, desativar a partir
   de, valor vem da fatura, divisão no mês, excluir item).
6. Todos os testes existentes passam; nenhuma mudança em `app/*.py` além do necessário para servir
   arquivos (idealmente nenhuma).
7. Funciona no app instalado (WebView2) com zoom do Windows em 100%, 125% e 150%.

## 8. Etapas de implementação

1. **Tokens (U1)**: novo `:root`, troca de todas as cores fixas. Já muda o app inteiro; validar.
2. **Moldura (U2, U3, U5)**: barra lateral com ícones, tipografia, botões.
3. **Orçamento anual (U4, U6, U7)** como na prévia.
4. **Gaveta Editar item (X1, X3, X4, X5)** + atalhos (X2).
5. **Controle Semanal (U8)**, Início/Estilo de vida, Análises (paleta dos gráficos).
6. Avisos, estados vazios, status do Organizze (U9, U10, X8), formatação única (X6).
7. Revisão de contraste e zoom (X7), `/code-review` e `/frontend-design:frontend-design`.
8. Gerar executável/instalador e pedir ao Barony para testar.

## 9. Decisões para o Barony

| # | Pergunta | Recomendação |
|---|---|---|
| D1 | Qual paleta? | **A adaptada (Marinho & Ouro)**, como na prévia |
| D2 | Editar item vira gaveta lateral (X1)? | **Sim** |
| D3 | Modo escuro (base Azul Casco/Branco Vela, ouro mantido) | **Fase 2**, depois de aprovar o tema claro |
| D4 | 2ª quinzena do Controle Semanal passa de verde para marinho claro (U8)? | **Sim**, para o verde significar só "pago/positivo" |
| D5 | Ícones também nos itens de Dados/Sistema da lateral? | **Não**, só nas 5 telas principais (menos ruído) |

## 10. Fluxo de entrega (regra do projeto)

1. Depois de implementar, **o Barony testa e aprova**.
2. **Só depois da aprovação:** atualizar o Guia e o "Como usar o Controle Financeiro" (menu Ajuda,
   `app/web/guia.html`, que gera `docs\guia.html` e `dist\Como usar - Controle Financeiro.html`),
   incluindo os atalhos de teclado e a nova gaveta de edição; registrar no `CHANGELOG.md`; fazer commit
   e enviar para o GitHub `Leonardobarony/controle-financeiro-app`.
3. `C:\dev\organizze-app` é **somente leitura**: nunca criar, alterar ou rodar nada lá.

---

## Anexo: prompt para pedir a implementação

> Implemente no app Controle Financeiro (C:\dev\Controle_Financeiro) o upgrade visual e de UX/UI
> descrito em `docs/PRD_upgrade_visual.md` (copie o PRD e a pasta `upgrade_visual/` com a prévia
> `previa_orcamento.html` para `docs/`). Use a paleta "Marinho & Ouro" da seção 3 como tokens no
> `:root` de `app/web/app.css` e troque todas as cores fixas do CSS e dos JS por esses tokens. Regras
> da paleta: ouro só no botão primário (no máximo um por tela, texto marinho, nunca branco), no
> marcador do menu ativo e no sublinhado do mês atual; verde e vermelho só para significado; gráficos
> sem ouro. Aplique as melhorias U1–U10 e X1–X8 seguindo as etapas da seção 8, com a tela Orçamento
> anual igual à prévia (abra `previa_orcamento.html` e `previa_orcamento.html#gaveta` para comparar).
> Decisões: [preencher com as respostas de D1–D5]. Não mude cálculos, regras de negócio, banco nem
> rotas; não adicione bibliotecas nem fontes externas (ícones SVG inline, fontes Segoe UI Variable).
> Mantenha todas as funções atuais do Editar item ao passar para a gaveta. Rode os testes, faça
> `/code-review` e `/frontend-design:frontend-design`, confira contraste e zoom de 100/125/150%, gere
> o instalador e me mostre o resultado para eu **testar e aprovar. Pare aí.** Só depois da minha
> aprovação atualize o Guia e o "Como usar" (`app/web/guia.html` → `docs\guia.html` e
> `dist\Como usar - Controle Financeiro.html`, com os atalhos e a gaveta nova), registre no
> CHANGELOG, faça commit e envie para o GitHub (Leonardobarony/controle-financeiro-app). Não crie,
> altere nem rode nada em C:\dev\organizze-app (somente leitura).
