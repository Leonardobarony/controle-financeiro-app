---
description: Cria um PRD novo em docs/prd/ com o cabeçalho padrão e o Status
argument-hint: <tema do PRD>
disable-model-invocation: true
---

# Novo PRD

Crie um PRD em `docs/prd/` sobre: $ARGUMENTS

Se o tema estiver vazio, pergunte qual é antes de criar.

## Passos

1. Leia 1 ou 2 PRDs existentes em `docs/prd/` (por exemplo `PRD_orcamento_por_ano.md`) para manter
   o tom e a estrutura, e o `CLAUDE.md` para respeitar as regras de negócio.
2. Confirme o que for ambíguo com o usuário antes de escrever (problema, o que muda, o que não
   muda). Para entender o código afetado, só leia: não implemente nada.
3. Crie `docs/prd/PRD_<tema_em_snake_case>.md`, em pt-BR, com:
   - cabeçalho: `# PRD: <título>` e a linha
     `**Versão:** 0.1 · **Data:** DD/MM/AAAA · **Status:** rascunho`, mais a linha
     `**App:** Controle Financeiro (...)` como nos outros;
   - seções: Problema, Objetivo, O que muda (itens numerados, com arquivos e funções afetados),
     O que não muda, Critérios de aceite, Testes (ano fictício 2030) e Riscos/decisões em aberto.
4. PRDs podem citar nomes e valores reais, e o `.gitignore` não os cobre: **não faça commit sozinho**.
   Quando o usuário pedir, adicione pelo nome (nunca `git add -A`).
5. Responda com o caminho do arquivo e um resumo de 3 linhas. Quando o PRD for implementado, o
   Status passa a "implementado (conferido em DD/MM/AAAA)".
