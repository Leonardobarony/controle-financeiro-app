# Página "Parcelas": o que já está comprometido

## Por quê
Antes de uma compra nova, saber quanto das próximas faturas já está comprometido e quando cada
parcelamento termina. Hoje há só o total por mês em Análises > Cartões.

## Abordagens
1. **Página nova no menu (escolhida):** fácil de achar; não mexe na Análises.
2. Aba na Análises: os filtros de lá não fazem sentido para o futuro.
3. Quadro no Início: não cabe a lista completa.

## Tela
Menu principal, depois de Análises. Só consulta (editar e excluir continuam na janela da fatura).

```
Comprometido por mês      jan/27   fev/27   mar/27
Parcelas                  850,00   850,00   610,00
Despesas fixas             90,00    90,00    90,00
Total                     940,00   940,00   700,00

Compra      Cartão     Parcela    Valor    Falta pagar   Termina em
Geladeira   Cartão X   4 de 10    400,00      2.400,00   jun/2027
```

## Regras
- **Filtro por cartão** (pedido no teste): "Todos" ou um cartão, com "Limpar filtros", como na
  Análises. Vale para o quadro por mês e a lista, e fica guardado enquanto o app estiver aberto.
- **O que entra:** compras parceladas já lançadas em faturas do mês atual em diante que ainda não
  foram marcadas como pagas nem "não se aplica". Meses anteriores ao atual não contam.
- **Cartões:** todos, inclusive desativados, porque a dívida continua.
- **Um parcelamento por linha** (as parcelas de uma mesma série juntas). Parcela = a próxima a
  pagar; Falta pagar = soma das que ainda não foram pagas; Termina em = mês da última lançada.
- Ordem: quem termina primeiro em cima; empate pelo nome.
- **Faltam parcelas por lançar** (importado sem "Lançar as parcelas nos próximos meses"): a linha
  ganha a etiqueta "incompleta" e mostra só o que está lançado.
- **Despesas fixas:** só na linha própria do quadro por mês, porque não têm fim.
- **Colunas de mês:** do mês atual até a última parcela. Rola para o lado se não couber.
- Sem parcela nenhuma: mensagem explicando onde lançar.

Fora: simular compra nova, gráfico, exportar para Excel.

## Testes
Automáticos com dados fictícios; manual no ambiente `%LOCALAPPDATA%\ControleFinanceiro-Teste`.
