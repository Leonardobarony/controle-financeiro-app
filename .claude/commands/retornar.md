---
description: Volta ao ponto salvo pelo /pausar, dizendo onde paramos e qual é o próximo passo
argument-hint: [observação opcional]
disable-model-invocation: true
---

# Retornar ao projeto

Volte ao ponto gravado em `.claude/pausa.md`.

Observação do usuário (pode estar vazia; pode trazer o resultado de um teste): $ARGUMENTS

## Passos

1. Leia `.claude/pausa.md`. Se não existir, diga isso, monte o resumo a partir do git, do
   `CHANGELOG.md` e do `**Status:**` dos PRDs em `docs/prd/` e deixe claro que é uma reconstrução.
2. Compare com o estado real, só com leitura: branch atual, `git log --oneline -5`,
   `git status --short`, commits sem push e o status dos PRDs citados. Se havia versão instalada
   aguardando teste, diga que ainda falta o "aprovado" do usuário. O arquivo pode estar
   desatualizado: quando divergir, vale o estado real.
3. Leia os arquivos que o próximo passo vai tocar, o suficiente para retomar o trabalho.
4. Responda, nesta ordem:
   - **Onde paramos** (com a data da pausa);
   - **O que mudou desde a pausa** (ou "nada mudou");
   - **Aguardando você**;
   - **Próximo passo**, já considerando a observação do usuário e o que mudou.
5. Pare e espere o OK antes de executar o próximo passo. Não mude de branch, não edite e não faça
   commit antes disso. Ao retomar, siga o "Fluxo de entrega" do `CLAUDE.md`: commit e push só depois
   de testar e aprovar.
