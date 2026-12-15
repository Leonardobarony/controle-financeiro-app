---
description: Passos 1 a 3 do fluxo de entrega: testes, revisão do diff, build e instalação, e para para você testar
argument-hint: [observação opcional]
disable-model-invocation: true
---

# Entregar para teste

Cumpra os passos 1 a 3 do "Fluxo de entrega" do `CLAUDE.md` com a mudança que está pendente e pare.
Não atualize guia nem CHANGELOG, não faça commit nem push.

Observação do usuário (pode estar vazia): $ARGUMENTS

## Passos

1. Veja o que mudou: `git status --short` e `git diff`. Se não há mudança, diga isso e pare.
2. Rode os testes: `.venv\Scripts\python -m pytest -q`. Se algo falhar, corrija a causa e rode de
   novo. Se faltar teste para a regra nova, escreva (ano fictício 2030, planilha de
   `tests/conftest.py`, nunca dados reais).
3. Revise o próprio diff e corrija o que achar (regras do `CLAUDE.md`: dinheiro em centavos,
   `ErroUsuario`, `esc()` no `innerHTML`, listeners no `el`, migração só no fim de `MIGRACOES`).
   Não chame `/code-review` nem `/frontend-design`.
4. Rode `powershell -ExecutionPolicy Bypass -File instalador\construir.ps1` e depois
   `powershell -ExecutionPolicy Bypass -File instalador\instalar.ps1`.
5. Responda com: **o que mudou** (curto), **o que conferir** no app instalado (passos que o usuário
   consegue seguir) e o resultado dos testes (quantos passaram).
6. Termine pedindo para o usuário testar e dizer "aprovado" (ou o que ajustar). Pare aqui.
