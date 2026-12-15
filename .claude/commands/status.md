---
description: Panorama só de leitura antes de retomar: onde paramos, pendências, alertas e próximo passo
argument-hint: [observação opcional]
disable-model-invocation: true
---

# Status do projeto

Faça um panorama do projeto para o usuário decidir se e como retomar o trabalho. É só leitura:
não edite, não faça commit, não rode `pytest`, `construir.ps1` nem `instalar.ps1`, não abra o app
e não troque de branch.

Observação do usuário (pode estar vazia): $ARGUMENTS

## O que levantar

1. **Ponto salvo:** leia `.claude/pausa.md` (data da pausa, onde paramos, próximo passo). Se não
   existir, diga isso e reconstrua pelo git e pelo `CHANGELOG.md`.
2. **Git:** branch atual, `git log --oneline -5`, `git status -sb` (arquivos sem commit e commits
   sem push).
3. **PRDs abertos:** `grep -m1 -H "Status:" docs/prd/*.md`. Liste só os que não começam com
   "implementado" nem "substituído".
4. **Fluxo de entrega** (ver "Fluxo de entrega" no `CLAUDE.md`): descubra em que passo está.
   - Código alterado sem commit: implementando ou aguardando teste/aprovação do usuário.
   - Alteração em `app/` mais nova que o app instalado: falta instalar.
   - Commit sem entrada do dia no `CHANGELOG.md`, ou `app/web/guia.html` mais novo que
     `docs/guia.html`: falta guia/CHANGELOG/setup.
   - Commit sem push: falta o push.
5. **Instalado x código:** compare a data da pasta `%LOCALAPPDATA%\Programs\ControleFinanceiro` e a
   de `dist\ControleFinanceiro-Setup.exe` com a última mudança em `app/`
   (`git log -1 --format=%cd -- app`). Avise se o app instalado ou o `.exe` estiver atrás.
6. **Dados e backup (só datas):** nome do arquivo mais recente em
   `%LOCALAPPDATA%\ControleFinanceiro\backups` e, em `app.log`, as últimas ocorrências de `ERROR` ou
   `Traceback` (só a data e o tipo do erro). Nunca abra o `.db` nem mostre nomes ou valores.
7. **Memória e TODOs:** liste os títulos das memórias do projeto em
   `C:\Users\Dell\.claude\projects\C--dev-Controle-Financeiro\memory\MEMORY.md` e rode
   `grep -rn "TODO\|FIXME" app tests` (sem `.venv`).

## Resposta (curta, nesta ordem)

- **Onde paramos** (com a data da pausa, se houver);
- **Pendências**: lista numerada, cada uma com a origem (git, PRD, fluxo de entrega, instalação,
  log, TODO);
- **Alertas**: app instalado atrás do código, backup com mais de 2 dias, erro recente no log,
  divergência entre `pausa.md` e o estado real. Escreva "Nenhum" se não houver;
- **Próximo passo sugerido**: uma ação, mais no máximo duas seguintes, já considerando a observação
  do usuário.

Quando o `pausa.md` divergir do estado real, vale o estado real. Termine sem executar nada e sem
pedir aprovação. Não exiba token, nomes nem valores reais (regra do `CLAUDE.md`), e não leia nada
em `C:\dev\organizze-app`.
