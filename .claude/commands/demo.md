---
description: Sobe o app com dados fictícios (orçamento de 2030), sem tocar no banco real
argument-hint: [observação opcional]
disable-model-invocation: true
---

# App de demonstração

Suba o app em modo navegador com um banco temporário e dados fictícios, para ver as telas sem tocar
no banco real.

Observação do usuário (pode estar vazia): $ARGUMENTS

## Passos

1. Escolha uma pasta temporária nova (por exemplo `%TEMP%\cf_demo`) e defina `CF_DADOS` apontando
   para ela **só nos comandos abaixo**. Nunca rode o app sem `CF_DADOS` aqui.
2. Gere a planilha fictícia e importe:
   `.venv\Scripts\python -c "import sys; from tests.conftest import criar_planilha; criar_planilha(sys.argv[1])" "$env:CF_DADOS\demo.xlsx"`
   e `.venv\Scripts\python -m app.importar_planilha "$env:CF_DADOS\demo.xlsx"`.
3. Inicie em segundo plano: `.venv\Scripts\python -m app.principal --navegador` (porta 8502; se
   estiver ocupada, outra livre: leia a porta na saída). Guarde o PID do processo que **você**
   iniciou.
4. Diga a URL e avise: o orçamento fictício é de 2030 (Análises, que cobre Dez/2026 a Dez/2028,
   fica vazia); `CF_DADOS` não isola as credenciais (com token salvo, a interface pode sincronizar
   com o Organizze) nem as exportações (vão para Downloads).
5. Se o usuário pedir para ver as telas, use o navegador de automação e salve screenshots só dentro
   de `C:\dev\Controle_Financeiro\.playwright-mcp\`. Evite ações com `confirm()` nativo.
6. Ao terminar, encerre **só** o processo que você iniciou, pelo PID, e apague a pasta temporária
   que você criou.
