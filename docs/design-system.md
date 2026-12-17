# Design system — Marinho & Ouro, refinado (Fase 2, proposta)

Proposta para aprovação. Nenhum arquivo do app foi alterado. Prévia visual (dados fictícios):
`docs/design-system-previa.png`. Os achados citados (A6, M8…) estão em `docs/ux-audit.md`.

## Para quem e para quê

Uma pessoa (ou casa) que substituiu a planilha e abre o app no Windows para responder, nesta ordem:
**vai sobrar?**, **o que vence?**, **onde está o gasto?** A interface é um livro-caixa: densa, calma e exata.

## Ponto de partida do script

`ui-ux-pro-max` com `--design-system --persist`, tipo `personal finance desktop dashboard`:

| Sugestão | Decisão | Motivo |
|---|---|---|
| 1ª busca: glassmorphism, Caveat + Quicksand, vídeo em destaque | rejeitada | é roteiro de página de divulgação; usa fonte externa |
| 2ª busca (`data-dense`, densidade 8): painel denso, linha com hover, cabeçalho fixo, tooltips | **adotada** | combina com o uso |
| 2ª busca: azul `#1E40AF` + âmbar, Fira Code/Sans do Google | rejeitada | troca a identidade e exige web font |

`design-system/controle-financeiro/MASTER.md` foi reescrito para apontar para este documento.

## Princípios

1. **A conta aparece feita.** O resultado vem com as parcelas que o formam.
2. **Ouro é "faça isto".** Um botão dourado por vista; nunca em gráfico, barra ou enfeite.
3. **Cor tem significado.** Verde = pago/sobra, vermelho = atraso/falta, âmbar = pendente, azul = fatura.
   Receita e despesa **não** são verde e vermelho: são azul e cinza-ardósia. Todo estado tem também texto.
4. **Linha separa, sombra flutua.** Só o que está por cima (diálogo, menu, toast, tooltip) tem sombra.
5. **Sem rótulo acima de título.** Saem os sobretítulos "Dia a dia", "Planejamento" etc. (resolve B1 e
   devolve altura).

## O elemento da identidade: a faixa de fecho

No lugar da fileira de 4–5 cartões iguais, uma faixa marinho com a subtração da planilha:

```
┌──────────────────────────────────────────────────────────────────────────┬───────────────┐
│ Receitas previstas        Pagamentos previstos        Sobra prevista     │ Em aberto     │
│ R$ 1.050,50          −    R$ 2.133,55            =    −R$ 1.083,05       │ R$ 1.833,55   │
│ recebido —                pago R$ 300,00              até agora −300,00  │               │
└──────────────────────────────────────────────────────────────────────────┴───────────────┘
```

| Tela | Fecho (contas que já valem no app) | Ao lado |
|---|---|---|
| Início, Controle Semanal | receitas previstas − pagamentos previstos = sobra prevista | em aberto; investido |
| Orçamento anual | receita − gastos = sobra do ano | investimentos (já dentro dos gastos) |
| Estilo de Vida | limite − gasto = saldo | categorias acima de 80% |
| Análises (geral) | receita − despesa = resultado | taxa de poupança |
| Investimentos (simulação) | investido + juros = total final | — |
| Cartões, Parcelas, Análises (cartões) | sem faixa: não há subtração | números simples |

É só apresentação: usa o que as rotas já devolvem. A faixa tem 72 px contra ~117 px dos cartões; no
Orçamento, junto com o fim do sobretítulo e do parágrafo de ajuda (vai para um "?"), a estimativa é de
3 linhas a mais na grade (A6).

## Layout

```
┌─────────┬───────────────────────────────────────────────┐
│ menu    │ Título                    [◀ mês ano ▶] [ouro]│  cabeçalho: 1 linha
│ 216 px  │ ▓▓▓▓▓▓▓▓▓▓▓▓▓ faixa de fecho ▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓ │
│         │ filtros em 1 linha                            │
│         │ ┌ tabela: cabeçalho e 1ª coluna fixos ──────┐ │  ocupa o resto
│         │ └───────────────────────────────────────────┘ │
└─────────┴───────────────────────────────────────────────┘
```

Texto alinhado à esquerda, números à direita. Parágrafos com no máximo 75 caracteres por linha.
Acima de 1600 px: tabelas usam a largura toda; formulários param em 960 px.

## Tipografia

**Segoe UI Variable** (Display em títulos e valores grandes, Text no resto). É a fonte do próprio
Windows, funciona offline, tem algarismos tabulares e não aumenta o `.exe`. Nenhuma fonte nova, então
nada muda no `--add-data`.

| Token | Tamanho / peso | Uso |
|---|---|---|
| `--texto-valor` | 26 / 600 Display | valores da faixa de fecho |
| `--texto-titulo` | 24 / 600 Display | título da tela |
| `--texto-secao` | 16 / 600 | título de seção |
| `--texto-base` | 14 / 400 | corpo, campos, botões |
| `--texto-tabela` | 13 / 400 | tabelas |
| `--texto-apoio` | 12 / 400 | legendas, rótulos, etiquetas (**mínimo**; hoje há 11 px) |

`font-variant-numeric: tabular-nums` em todo valor. Sem caixa alta.

## Tokens

Os nomes passam a dizer a **função**. Hoje `--superficie` também é o texto sobre marinho, o que
quebraria o tema escuro.

```css
:root {
  color-scheme: light;
  /* superfícies e linhas */
  --cor-fundo: #f3efe6;
  --cor-superficie: #ffffff;
  --cor-superficie-2: #faf8f3;
  --cor-hover: #f1f4f8;
  --cor-zebra: #fbfaf7;
  --cor-linha: #e4dfd3;
  --cor-linha-forte: #cfc8b8;
  --cor-borda-campo: #8d8572;
  /* texto */
  --cor-texto: #142033;
  --cor-texto-suave: #5e6b7d;
  --cor-titulo: #142844;
  /* marca: menu e faixa de fecho */
  --cor-menu: #142844;
  --cor-fecho: #142844;
  --cor-sobre-marca: #ffffff;
  --cor-sobre-marca-suave: #9fb1cb;
  --cor-sobre-marca-positivo: #8fe0b5;
  --cor-sobre-marca-negativo: #ffb4a8;
  /* ação, seleção, foco */
  --cor-acao: #b8904a;
  --cor-acao-hover: #a47d3a;
  --cor-sobre-acao: #0b1626;
  --cor-selecao: #142844;
  --cor-sobre-selecao: #ffffff;
  --cor-foco: #3d5a80;
  /* significado: texto e fundo */
  --cor-positivo: #1e7a4f;
  --cor-positivo-fundo: #e3f2ea;
  --cor-negativo: #b3261e;
  --cor-negativo-fundo: #fbe8e6;
  --cor-alerta: #9c4a15;
  --cor-alerta-fundo: #fceee2;
  --cor-info: #1d4f7a;
  --cor-info-fundo: #e6f0fa;
  /* receita, despesa, gráficos e grupos */
  --cor-receita: #3f6795;
  --cor-despesa: #848d9d;
  --cor-serie-1: #142844;
  --cor-serie-2: #47709f;
  --cor-serie-3: #6c93c0;
  --cor-grupo-receitas: #2f6fb0;
  --cor-grupo-essencial: #6b7a90;
  --cor-grupo-estilo: #5f5a8a;
  --cor-grupo-investimentos: #1f8a8a;
  /* elevação */
  --sombra-flutua: 0 10px 40px rgba(11, 22, 38, .25);
  --veu: rgba(11, 22, 38, .42);
}

[data-tema="escuro"] {
  color-scheme: dark;
  --cor-fundo: #0f1c31;
  --cor-superficie: #172741;
  --cor-superficie-2: #1d304f;
  --cor-hover: #223759;
  --cor-zebra: #1a2b47;
  --cor-linha: #2c4265;
  --cor-linha-forte: #3d567e;
  --cor-borda-campo: #7089b0;
  --cor-texto: #e6ecf5;
  --cor-texto-suave: #a9b9d2;
  --cor-titulo: #f4f6fa;
  --cor-menu: #0a1424;
  --cor-fecho: #25406b;
  --cor-sobre-marca: #ffffff;
  --cor-sobre-marca-suave: #b6c6de;
  --cor-sobre-marca-positivo: #93e3b9;
  --cor-sobre-marca-negativo: #ffbdb2;
  --cor-acao: #d0a85e;
  --cor-acao-hover: #ddb971;
  --cor-sobre-acao: #0b1626;
  --cor-selecao: #c9d8ee;
  --cor-sobre-selecao: #0b1626;
  --cor-foco: #9dbbe8;
  --cor-positivo: #82d8ab;
  --cor-positivo-fundo: #153b2d;
  --cor-negativo: #ffaea3;
  --cor-negativo-fundo: #47222a;
  --cor-alerta: #f2b57a;
  --cor-alerta-fundo: #42301f;
  --cor-info: #a6cbf3;
  --cor-info-fundo: #1c3c63;
  --cor-receita: #7fa8dc;
  --cor-despesa: #8793a8;
  --cor-serie-1: #d3e1f5;
  --cor-serie-2: #7fa8dc;
  --cor-serie-3: #5c7fae;
  --cor-grupo-receitas: #6ea8e0;
  --cor-grupo-essencial: #9aa8bd;
  --cor-grupo-estilo: #a79fd6;
  --cor-grupo-investimentos: #55c0c0;
  --sombra-flutua: 0 10px 40px rgba(0, 0, 0, .55);
  --veu: rgba(4, 9, 18, .66);
}
```

Na implementação entraram mais alguns tokens de apoio (link, tons da faixa, trilho de barras, texto sobre
preenchimento de estado, mês atual, hachuras e a 4ª e 5ª série dos gráficos). A lista completa está no
início do `app/web/app.css`.

### Estados

| Estado | Token | Forma (além da cor) |
|---|---|---|
| Pago / recebido | positivo | etiqueta "✓ Pago" |
| A pagar / pendente | alerta | etiqueta "A pagar" |
| Atrasada | negativo | etiqueta com contorno "! Atrasada" e linha com fundo |
| Não se aplica | texto suave | etiqueta neutra |
| Fatura / prévia | info | célula ou etiqueta azul, com título |
| Receita / despesa | receita / despesa | legenda com nome; sinal "−" nos valores |

Os ícones "✓" e "!" serão SVG, como os do menu.

### Escalas

- **Espaço:** `--e1` 4, `--e2` 8, `--e3` 12, `--e4` 16, `--e5` 24, `--e6` 32, `--e7` 48 px.
- **Raio, por hierarquia:** `--raio-p` 4 (etiqueta, célula), `--raio` 8 (botão, campo, tabela),
  `--raio-g` 12 (faixa de fecho, diálogo), `--raio-pilula` 999 (chip, status).
- **Altura de controle:** 34 px; compacto 28 px; alvo mínimo 24 px (chave de "Ativo" passa a 24).
- **Linha de tabela:** 32 px na grade, 36 px nas demais; zebra `--cor-zebra`, hover `--cor-hover`.
- **Sombra:** painéis e tabelas sem sombra; só `--sombra-flutua`.
- **Foco:** `outline: 2px solid var(--cor-foco); outline-offset: 2px`. Sobre o menu e a faixa,
  `var(--cor-acao)`.
- **Movimento:** `--t-rapido` 150 ms (hover, foco, chave), `--t-medio` 200 ms (diálogo, gaveta). Só em
  resposta a ação; nada anima sozinho além do esqueleto. `prefers-reduced-motion` desliga.

## Tema escuro

- Marinho mais profundo, não preto: a identidade continua reconhecível.
- Liga com `data-tema="escuro"` no `<html>`; `color-scheme` cuida de `<select>`, calendário e rolagem.
- **Configurações > Aparência:** `[ Claro | Escuro ]`, aplicado na hora.
- **Onde salvar:** na conta, como você pediu. Depende de um campo e uma rota no backend (pergunta 2 da
  auditoria, ainda sem resposta). Sem isso, a escolha vale só enquanto o app está aberto.
- A tela de entrada abre clara: antes de entrar não se sabe a conta.
- O guia (`guia.html`) tem cores próprias; na Fase 3 ele recebe os mesmos tokens e acompanha o tema.

## Contraste

Medido a partir do bloco acima: texto ≥ 4,5:1 e bordas de campo, foco e barras ≥ 3:1, nos dois temas.
O botão dourado mantém o ouro atual no claro. As linhas divisórias continuam suaves: são decorativas.

## Ainda em aberto

As três perguntas da auditoria (rota `/api/fatura`, preferência de tema na conta e ritmo dos commits)
precisam de resposta antes da Fase 3.
