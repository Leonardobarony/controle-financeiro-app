---
description: Grava em .claude/pausa.md onde o projeto parou e qual é o próximo passo
argument-hint: [observação opcional]
disable-model-invocation: true
---

# Pausar o projeto

Grave o ponto em que o trabalho parou para que o `/retornar` consiga voltar a ele, inclusive numa
sessão nova, sem nada desta conversa.

Observação do usuário (pode estar vazia): $ARGUMENTS

## Passos

1. Se `.claude/pausa.md` existir, leia antes de tudo. Pendência que continua aberta passa para o
   novo arquivo; o que já foi resolvido sai.
2. Levante o estado real, só com leitura:
   - `git branch --show-current`, `git log --oneline -3` e `git status --short`;
   - se há commit sem push (`git status -sb`);
   - os PRDs de `docs/prd/` cujo `**Status:**` (linha do cabeçalho) não começa com "implementado"
     nem com "substituído": `grep -m1 -H "Status:" docs/prd/*.md`;
   - os testes e a instalação: se há mudança sem teste, sem instalar (`construir.ps1` +
     `instalador\instalar.ps1`) ou instalada e ainda sem o "aprovado" do usuário (ver "Fluxo de
     entrega" no `CLAUDE.md`).
3. Junte com o que foi feito e decidido nesta conversa e com a observação do usuário. Não invente:
   se a sessão não teve trabalho novo, mantenha o ponto anterior e atualize só o estado do git.
4. Substitua o conteúdo de `.claude/pausa.md` pelo formato abaixo, sem acumular histórico. Se a
   pasta ou o arquivo não existirem, crie.
5. Mostre na resposta **Onde paramos**, **Próximo passo** e, se houver, **Aguardando você**.

Não faça commit, push nem qualquer outra alteração além de `.claude/pausa.md`. Não registre no
arquivo token, senha, nomes nem valores reais do banco ou da planilha (regra do `CLAUDE.md`).
O `.claude/pausa.md` fica fora do Git (`.gitignore`).

## Formato de `.claude/pausa.md`

```markdown
# Pausa — DD/MM/AAAA HH:MM

## Onde paramos
O que estava sendo feito, o que ficou pronto e o que ficou pela metade. Cite arquivos e PRDs
(`docs/prd/...`) e em que passo do fluxo de entrega parou (implementar, instalar, aguardando
aprovação, guia/CHANGELOG, commit/push).

## Próximo passo
Uma ação concreta, a primeira a fazer ao voltar. Depois dela, no máximo duas seguintes.

## Aguardando você
Testes no app instalado, decisões e aprovações pendentes. Escreva "Nada" se não houver.

## Estado do git
Branch, último commit, commits sem push e arquivos sem commit.
```
