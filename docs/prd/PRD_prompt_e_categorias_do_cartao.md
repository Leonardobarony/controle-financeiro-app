# PRD: Assistente de lançamentos e categorias do cartão sem De-Para

**Versão:** 0.1 · **Data:** 15/12/2026 · **Status:** implementado (conferido em 15/12/2026)
**App:** Controle Financeiro (Windows, pt-BR, Python + SQLite + interface local)

## Problema
O prompt usado para lançar as compras do cartão num assistente de IA vivia fora do app, com categorias
escritas à mão, e a categoria da planilha precisava ser ligada a uma categoria do app em Configurações
(De-Para): retrabalho a cada categoria nova.

## Objetivo
Gerar o prompt dentro do app, sempre com as categorias atuais, e aceitar na carga só categorias cadastradas.

## O que mudou
1. Página "Assistente de lançamentos" (`app/prompt_assistente.py`, `app/api_prompt.py`, `app/web/prompt.js`).
2. `compras.categoria` e `despesas_fixas.categoria` guardam o nome da categoria do app; `categorias.resolver`.
3. Modelo de Excel e digitação recusam categoria fora do cadastro; arquivo do banco usa só a que existir.
4. Modelo baixado com lista suspensa de categorias.
5. Migração 14 aplica o De-Para às compras e remove `categoria_item`; rotas e tela do De-Para saem.
6. Renomear/excluir categoria atualiza as compras.
7. Prompt adaptado ao app: parcelas (`2/10`, quantidade ou `fixa`), sem propagar parcelas no fechamento do mês.

## O que não muda
Importação por arquivo do banco, parcelas e despesas fixas automáticas, Análises por categoria.

## Critérios de aceite
- O texto traz cartão, dias e categorias; muda ao criar/renomear categoria e avisa que é preciso copiar de novo.
- Planilha com categoria inexistente não importa nada e lista as válidas.
- Compras antigas mantêm a categoria definida no De-Para.

## Riscos
Categorias ignoradas ou sem ligação ficam "Sem categoria". Quem já usa um agente precisa copiar o prompt novo.
