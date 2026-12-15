---
description: Fecha a entrega depois do seu "aprovado": guia, CHANGELOG, setup, instalação, commit e push
argument-hint: [observação opcional]
disable-model-invocation: true
---

# Aprovado: fechar a entrega

O usuário testou a versão instalada e aprovou. Execute o passo 4 do "Fluxo de entrega" do
`CLAUDE.md`, na ordem. Digitar este comando é o "aprovado": o commit e o push deste fluxo estão
autorizados, mas só para o que foi aprovado.

Observação do usuário (pode estar vazia): $ARGUMENTS

## Passos

1. Levante o que foi aprovado: `git status --short`, `git diff --stat` e a conversa. Se não houver
   mudança sem commit, diga isso e pare. Se houver arquivo que não faz parte do que foi aprovado,
   deixe de fora e avise.
2. Atualize `app/web/guia.html` (Como usar) se a mudança aparece para o usuário. Não edite
   `docs/guia.html`: ele é gerado. Atualize o `README.md` só se afetar instalação ou etapas.
3. Acrescente a entrada no topo do `CHANGELOG.md`, sob a data de hoje (junte à entrada do dia se
   ela já existir), sem nomes nem valores reais.
4. Rode `powershell -ExecutionPolicy Bypass -File instalador\criar_setup.ps1` (roda os testes, gera
   `dist\ControleFinanceiro-Setup.exe` e copia o guia para `docs/guia.html`) e depois
   `powershell -ExecutionPolicy Bypass -File instalador\instalar.ps1`. Se algum teste falhar, pare e
   mostre o erro.
5. Chame a skill `commit`. Adicione os arquivos **pelo nome** (nunca `git add -A` nem `git add .`),
   inclusive `docs/guia.html`. Mensagem em pt-BR com prefixo (`feat:`, `fix:`...) e a atribuição
   `Co-Authored-By` do `CLAUDE.md`.
6. `git push origin main`.
7. Responda com o hash do commit, a lista do que mudou e a confirmação de que o `.exe` e o app
   instalado foram atualizados.

Nunca inclua `.xlsx`, banco, backups, token nem dados reais. Não abra PR.
