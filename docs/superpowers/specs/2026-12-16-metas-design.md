# Metas por investimento

## Objetivo
Para cada item de Investimentos, definir quanto se quer juntar (e, se quiser, até quando), ver quanto
já está guardado e saber se o ritmo do Orçamento é suficiente.

## Abordagens
1. Só o valor da meta: diz quando chega.
2. **Valor e prazo opcional (escolhida):** também diz se está no caminho e quanto falta por mês.

## Regras
- Quadro **Metas** no topo da página Investimentos, uma linha por item: meta, já guardado, barra de
  progresso, previsão (mês/ano), prazo e situação. Editar na própria linha: meta, prazo, saldo e taxa.
- **Já guardado** = saldo informado + aportes do item marcados como pagos depois disso. O app anota o
  total já pago no momento em que o saldo é informado; desfazer um pagamento também desconta.
  Para acertar com o extrato (rendimento real), informa-se o saldo de novo.
- **Previsão:** já guardado, aportes futuros do Orçamento e a taxa do item, com as mesmas contas da
  simulação. Aporte já pago no mês atual não conta duas vezes. Sem taxa, calcula sem juros e avisa.
- **Situação:** "meta atingida"; "no caminho"; "faltam R$ X por mês" (aporte a mais, até o prazo);
  "prazo vencido"; sem prazo, só a previsão; além de 50 anos, "não alcança com estes aportes".
- Meta, prazo e saldo ficam junto da taxa na tabela `config` (sem migração). Apagar a meta deixa o
  saldo e a taxa.

## Muda no que já foi entregue
O **Valor inicial** da simulação por item passa a vir preenchido com o "já guardado" e não é mais
salvo ao clicar em Calcular (simular um valor hipotético não pode alterar o saldo). O saldo se informa
no quadro Metas. Valor inicial já salvo vira o saldo. A taxa continua sendo salva.

## Limites
Só contam pagamentos que passam pelo Controle Semanal: item pago no cartão ou fora do semanal não soma
sozinho (informa-se o saldo). Sem reserva em "meses de despesas", imposto ou inflação.
