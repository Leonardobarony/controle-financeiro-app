# Categoria automática pela descrição da compra

## Por quê
Hoje a categoria só entra se vier pronta (arquivo do banco, modelo de Excel ou digitação). O app não
reaproveita o que já foi categorizado, e isso deixa compras de fora do Estilo de Vida e das Análises.

## Objetivo
Uma compra nova com a mesma descrição de uma anterior recebe a mesma categoria, sempre visível antes
de gravar e sempre corrigível.

Fora: regras cadastradas, nomes parecidos (só descrição igual), preencher compras antigas, tela nova.

## Abordagens
1. **Aprender com o histórico (escolhida):** nada para configurar. Não reconhece a mesma loja escrita
   de outro jeito.
2. Regras "contém X": pega variações, mas exige criar e manter.
3. As duas: mais trabalho; as regras podem vir depois.

## Como funciona
- **Descrição igual:** sem acento, maiúsculas, pontuação e o "3/10" da parcela (`importar_fatura._nome`).
- **Histórico:** compras de qualquer cartão que têm categoria; vale a da compra com a data mais recente.
  Sem tabela nova nem migração.
- **Quem vence:** o que você escolher na tela > o histórico > a categoria do arquivo do banco.
  No modelo de Excel, a categoria escrita na planilha vence o histórico.
- **Arquivo do banco e modelo de Excel:** na prévia, a coluna Categoria das compras que vão entrar vira
  uma lista, já preenchida, com a etiqueta "sugerida" quando veio do histórico. Escolher numa linha
  vale para as outras linhas do arquivo com a mesma descrição que você não mexeu. Dá para deixar sem
  categoria, e isso vale só para aquela linha. Parcelas seguintes e despesas fixas herdam a categoria da linha.
- **Digitar à mão:** ao sair do campo Descrição com a categoria vazia, o campo é preenchido com a
  sugestão. Editar uma compra já lançada não muda sozinho.

## Restrições
Só categorias cadastradas no app. Reimportar o mesmo arquivo continua sem duplicar (a categoria não
entra na chave da compra).

## Testes
Testes automáticos com dados fictícios. Teste manual no ambiente
`%LOCALAPPDATA%\ControleFinanceiro-Teste`, com categorias e um arquivo de banco fictício.
