# PRD: Ajustes de importação segura, faturas do Organizze no orçamento e itens desativados

**Versão:** 0.3 (B4 revisto) · **Data:** 08/12/2026 · **Status:** decisões aprovadas, pronto para implementar

## 1. Contexto e objetivo

Ao tentar montar o orçamento de 2028, o Barony exportou o orçamento de 2027, editou a planilha
(renomeou a aba para `Orçamento_2028` e o título para "PLANILHA DE ORÇAMENTOS - 2028") e importou.
O app gravou os dados **por cima do orçamento de 2027**, sem aviso e sem como voltar atrás. Depois
disso apareceram efeitos colaterais no Orçamento anual (Sobra negativa em jan–mar, "Pensão Gaby"
duplicada, linha do Cartão Itau zerada).

Este PRD cobre cinco ajustes:

| # | Ajuste | Tela |
|---|---|---|
| B1 | Prévia antes de salvar a importação, mostrando claramente o ano que vai ser carregado | Importar planilha |
| B2 | Desfazer uma importação errada | Importar planilha |
| B3 | Exportar deixa claro qual ano está saindo e como preparar o ano seguinte | Exportar planilha |
| B4 | Item com "Valor vem da fatura do cartão" mostra os valores das faturas do Organizze | Orçamento anual |
| B5 | Itens desativados somem do Orçamento anual, e dá para excluir um item | Orçamento anual |

Regras que continuam valendo:
- `C:\dev\organizze-app` é **somente leitura**: nada é criado, alterado ou executado lá.
- O app só **lê** o Organizze. Dinheiro em centavos inteiros.
- Nenhum nome ou valor real em código, testes ou Git (testes com dados fictícios).

## 2. O que aconteceu (análise da planilha importada)

Analisei o arquivo `Orçamento 2027 para editar 2026-12-08 1430.xlsx`:

1. **O ano está em três lugares diferentes, e eles não batem:**
   - nome da aba: `Orçamento_2028`;
   - título na célula A1: "PLANILHA DE ORÇAMENTOS - 2028";
   - **cabeçalho dos meses: datas reais 01/2027 a 12/2027** (as células são datas, não o texto
     "Jan", "Fev"…). Renomear a aba e o título não muda essas datas.
2. **Hipótese principal (confirmar no código de `app/importar_planilha.py`):** a importação usa o ano
   das datas do cabeçalho para decidir onde gravar. Por isso foi para 2027, sobrescrevendo os valores.
   **Decisão D1:** essa regra continua: o ano de destino é o das datas do cabeçalho. O que muda é que
   a prévia (B1) mostra esse ano antes de gravar e avisa quando aba ou título dizem outro ano.
3. **Itens com período fixo em 2027:** SMA (2027-01 a 2027-12), Pensão Gaby (2027-01 a 2027-12) e
   Airbnb - Sabrina (2027-01 a 2027-03). Mesmo que fossem para 2028, ficariam **fora do período** e
   não contariam nada em 2028.
4. **"Pensão Gaby" duplicada:** depois da importação, o Essencial tem duas "Pensão Gaby", uma
   desativada (1.350,00 em todos os meses) e uma ativa (650,00 em jan e o resto hachurado). A
   regra "item com o mesmo nome no mesmo grupo é atualizado" fica ambígua quando já existem dois
   itens com o mesmo nome. Investigar e tratar no B1 (ver requisito 1.6).
5. **Cartão Itau zerado:** em 07/12 a linha "Cartão Itau" (valor da fatura do Cartão Itau - Mãe)
   mostrava 3.100,00; 2.633,24; 2.552,74…; depois da importação mostra 0,00 em todos os meses,
   embora a planilha traga 2.100 / 1.800. Investigar se a importação desfez o vínculo com a fatura
   ou se a linha só mostra o valor quando há fatura carregada (ver B4).

## 3. Ajustes

### B1. Importar planilha: prévia com o ano antes de salvar

**Contexto.** Hoje clicar em Importar grava direto no banco.

**Requisito.**
1. Escolher o arquivo e clicar em **Importar** **não grava nada**. O app lê a planilha e abre uma
   **prévia**.
2. No topo da prévia, em destaque: **"Esta planilha vai carregar o orçamento de 2028"** (o ano
   detectado), e logo abaixo se o ano **já existe** no app ("já existe um orçamento de 2028: os itens
   dele vão ser atualizados") ou **é novo** ("vai criar o orçamento de 2028").
3. **Ano de destino = ano das datas do cabeçalho dos meses** (decisão D1). Não há seletor de ano.
4. **Conferência do ano:** o app compara esse ano com o do nome da aba e o do título. Se não
   baterem, mostra um **aviso vermelho** antes do botão Confirmar, por exemplo: "Atenção: a aba e o
   título dizem 2028, mas os meses da planilha são de 2027. Os dados vão para **2027** e vão
   substituir o orçamento de 2027. Para fazer 2028, cancele, crie 2028 em Orçamento anual e exporte
   de novo." O botão Confirmar continua disponível, mas fica como "Confirmar e gravar em 2027".
5. **Resumo do que muda**, por grupo (Receitas, Essencial, Estilo de vida, Investimentos):
   - itens novos, itens alterados, itens sem mudança e itens que existem no app mas não na planilha;
   - total do ano **antes × depois** de cada grupo e da Sobra no ano.
6. **Lista de alterações** (recolhível): para cada item alterado, o que muda (valores por mês,
   vencimento, forma de pagamento, cartão, período, ativo).
7. **Alertas** antes de confirmar:
   - itens com Início/Fim fora do ano de destino ("SMA termina em 12/2027 e não vai contar em 2028");
   - nomes repetidos no mesmo grupo, na planilha ou no app (não dá para saber qual atualizar); o
     app mostra os candidatos e pede para escolher ou bloqueia até corrigir;
   - cartão citado na planilha que não existe no app.
8. Botões **Confirmar importação** e **Cancelar**. Cancelar não grava nada.
9. A importação grava **somente no ano de destino**; nunca altera outro ano.
10. Ao confirmar, mensagem de sucesso com o ano e o resumo, e o botão **Desfazer** (B2).

**Critérios de aceite.**
- Importar a planilha do Barony (aba 2028, datas 2027) mostra em destaque que vai gravar em **2027**,
  com o aviso vermelho de anos divergentes, antes de qualquer gravação.
- Uma planilha exportada de 2028 (datas 2028) grava só em 2028; o orçamento de 2027 fica
  **idêntico** ao de antes (mesmos totais e Sobra).
- Cancelar a prévia deixa o banco exatamente igual (teste automatizado comparando o banco).
- A prévia aparece em menos de 2 s para uma planilha do tamanho da atual.

### B2. Desfazer importação

**Requisito.**
1. Antes de gravar uma importação confirmada, o app salva automaticamente uma **cópia de segurança**
   do banco (usar o módulo atual `app/backup.py`), com data, hora, arquivo importado e ano.
2. Na tela Importar planilha, um bloco **"Importações recentes"** lista as últimas importações
   (data/hora, arquivo, ano) com o botão **Desfazer** na mais recente.
3. Desfazer pede confirmação mostrando o que volta ("O orçamento volta ao estado de 08/12/2026 14:30,
   antes de importar *Orçamento 2027 para editar…*") e avisa que **qualquer alteração feita depois
   da importação também será desfeita** (decisão D2: volta tudo, com aviso).
4. Desfazer também guarda uma cópia do estado atual, para poder refazer se clicar sem querer.
5. Guardar as últimas **5** cópias de importação; as mais antigas são apagadas.

**Critérios de aceite.**
- Importar → Desfazer deixa o orçamento, o Controle Semanal e os cartões idênticos ao estado anterior.
- Depois de desfazer, a importação desfeita some da lista (ou aparece como "desfeita").
- O app reinicia a tela atual com os dados restaurados, sem precisar fechar.

> **Para o caso de hoje:** se existir uma cópia de segurança automática do banco de antes de 08/12
> 14:30 (pasta de backups do app), ela pode ser restaurada já; se não existir, o orçamento de 2027
> precisa ser reimportado a partir de uma planilha anterior. Verificar no início da implementação.

### B3. Exportar planilha: ano claro e caminho para o ano seguinte

**Contexto.** O Barony ficou em dúvida se deveria ter escolhido 2028 antes de baixar. O caminho
certo hoje é: **Orçamento anual → "Criar 2028 a partir de 2027"**, depois **Exportar planilha →
ano 2028 → Exportar meu orçamento**, editar e importar. Escolher 2028 no Exportar sem ter criado
2028 antes daria uma planilha vazia.

**Requisito.**
1. Os botões passam a dizer o ano: **"Baixar modelo vazio de 2028"** e **"Exportar meu orçamento de
   2027"**.
2. Se o ano escolhido ainda não existe no app, "Exportar meu orçamento" fica desabilitado com a dica:
   "2028 ainda não existe. Crie em Orçamento anual → Criar 2028 a partir de 2027" (com link).
3. A planilha exportada traz o ano de forma **coerente**: aba, título e cabeçalho do mesmo ano.
4. O cabeçalho dos meses **continua com datas** (decisão D1), e é dele que a importação tira o ano.
   O formato da célula passa a mostrar o ano junto (ex.: "jan/2027"), para ficar visível no Excel.
5. A aba Leia-me explica: "O ano do orçamento é o das datas do cabeçalho dos meses. Para fazer o
   ano seguinte, crie o ano no app e exporte de novo. Não basta renomear a aba."

**Critérios de aceite.**
- Exportar 2027 gera aba, título e cabeçalho (jan/2027 … dez/2027) todos com 2027.
- Com 2028 inexistente, o botão de exportar orçamento fica desabilitado com a dica e o link.

### B4. Orçamento anual: item com "Valor vem da fatura do cartão" mostra só o Organizze, sem edição

**Contexto.** No Editar item, o campo **"Valor vem da fatura do cartão"** liga o item a um cartão
(ex.: Cartão Itau → Cartão Itau - Mãe). Hoje a grade mostra o valor **digitado** (ex.: 2.100,00 em
todos os meses de 2028), mesmo com a dica "Valor vem da fatura deste cartão no Organizze". O Barony
quer que esse item **mostre o que vem do Organizze** e que **não seja possível editar** (pedido de
08/12, 19:34, que substitui a versão anterior deste B4).

**Requisito.**
1. Em cada mês, o item ligado a um cartão mostra o **valor da fatura daquele mês** na tabela
   `faturas` (vinda do Organizze ou da importação de fatura), incluindo **faturas futuras** com
   parcelas já lançadas. O mês é o **mês de vencimento** da fatura, como no Controle Semanal.
2. **Mês sem fatura:** a célula mostra **"—"** e conta **0,00** nos totais (decisão D3, revista).
   A dica explica: "Sem fatura do Organizze para 03/2029 ainda."
3. **Nenhuma célula do item é editável** na grade, em nenhum mês. Ao passar o mouse:
   "Fatura de 02/2028 – Cartão Itau - Mãe – Organizze, atualizada em 08/12/2026 14:48".
4. As células têm um visual próprio de "vindo do Organizze" (ex.: texto na cor de destaque e um
   pequeno ícone), para ficar claro que não são digitadas.
5. No **Editar item**, quando "Valor vem da fatura do cartão" está marcado, a seção **"Valores de
   AAAA"** (copiar valor, reajustar) fica **escondida**, com a frase "Os valores vêm das faturas do
   cartão no Organizze."
6. Os valores digitados antes de ligar o item ao cartão **ficam guardados no banco**, mas não
   aparecem nem somam enquanto o vínculo existir. Se o vínculo for desfeito ("— não (valores
   digitados) —"), eles voltam a valer.
7. Clicar em **Atualizar do Organizze** atualiza esses valores no orçamento e nos totais.
8. Totais do grupo, Sobra Mensal, cartões do topo e Análises usam esses valores.
9. **Importar planilha** ignora os valores desse item (a prévia do B1 avisa: "Cartão Itau: valores
   ignorados, vêm do Organizze"). **Exportar** leva os valores das faturas, só para consulta.

**Critérios de aceite.**
- Com faturas fictícias do cartão para fev a mai/2028, a linha mostra esses valores nesses meses e
  "—" (contando 0,00) nos outros; o 2.100,00 digitado não aparece em lugar nenhum.
- Clicar numa célula do item não abre edição.
- No Editar item com o vínculo marcado, a seção de valores não aparece.
- Tirar o vínculo faz os valores digitados voltarem.
- A linha do Cartão Itau no Controle Semanal do mês é igual à célula do orçamento daquele mês.
- Testes com faturas fictícias.

### B5. Orçamento anual: itens desativados somem da tela, e opção de excluir

**Contexto.** Hoje um item desativado continua na grade, apagado e com o selo "desativado" (no
print, "Pensão Gaby desativado fora do semanal"), poluindo a tela. Para o Barony, **desativado é
excluído da tela**, e ele também quer poder **excluir** um item de vez (decisão D4).

**Requisito (a): desativados somem.**
1. Item **desativado para o ano todo** que está na tela **não aparece** na grade. Não há link para
   mostrar desativados.
2. Item desativado **a partir de um mês do ano** (ex.: a partir de 06/2027) continua aparecendo
   naquele ano, porque ainda tem valores válidos antes desse mês; nos anos seguintes some.
3. Itens escondidos **não contam** em nenhum total (já é assim; manter).
4. A exportação de planilha não leva itens desativados para o ano todo.

**Requisito (b): excluir item.**
1. No **Editar item**, na seção Situação, um botão **"Excluir item"** (vermelho, separado dos
   outros botões).
2. Antes de excluir, uma confirmação clara: "Excluir *Pensão Gaby* de todos os anos? Os valores do
   orçamento e as contas ainda não pagas deste item serão apagados. Isso não pode ser desfeito."
3. Excluir apaga o item, suas parcelas/datas no mês, exceções e valores do orçamento em **todos os
   anos**, e as contas dele **ainda não pagas** no Controle Semanal.
4. Contas **já pagas** em meses passados ficam no Controle Semanal como histórico (mesmo nome e
   valor), para não mudar o realizado de meses fechados.
5. Antes de excluir, o app faz uma cópia de segurança automática (a mesma do B2), por segurança.

**Critérios de aceite.**
- Desativar um item a partir de janeiro do ano exibido o faz sumir da grade sem mudar os totais.
- Excluir a "Pensão Gaby" duplicada a remove de todos os anos; o realizado de meses com a conta já
  paga não muda.
- Excluir pede confirmação e cancelar não apaga nada.

## 4. Requisitos não funcionais
- Prévia e importação calculadas no servidor (Python); a prévia não abre transação de escrita.
- Cópia de segurança e restauração seguras: se a gravação falhar no meio, o banco volta ao estado
  anterior (transação + cópia).
- Testes automatizados com dados fictícios: anos divergentes, cancelar a prévia, desfazer, nomes
  repetidos, item com período fora do ano, item ligado ao cartão (fatura, mês sem fatura, sem edição), item desativado, excluir item
  com contas pagas e não pagas.

## 5. Fora do escopo
- Escrever no Organizze.
- Histórico completo de versões do orçamento (só as últimas 5 importações).
- Desfazer edições manuais feitas na grade (só importação).

## 6. Decisões (respondidas pelo Barony em 08/12/2026)

| # | Pergunta | Decisão |
|---|---|---|
| D1 | De onde vem o ano da importação | **Das datas do cabeçalho dos meses**, que continuam na planilha. Sem seletor de ano; a prévia mostra o ano e avisa se aba/título divergem |
| D2 | Desfazer volta o banco inteiro, inclusive o que foi feito depois da importação | **Sim**, com aviso mostrando a data |
| D3 | Mês sem fatura no item ligado ao cartão | **Revista em 08/12 19:34:** o item não é editável e mostra só o Organizze; mês sem fatura mostra "—" e conta 0,00 |
| D4 | Itens desativados | **Somem da tela** (sem link para mostrar) e passa a existir **Excluir item** |

## 7. Etapas de implementação (depois da aprovação)
1. Verificar se há cópia de segurança de antes de 08/12 14:30 para recuperar o orçamento de 2027.
2. B2 (cópia automática e Desfazer), para que tudo o que vier depois já seja reversível.
3. B1 (prévia, conferência do ano e alertas) + testes.
4. B3 (exportação com ano explícito e botões com o ano).
5. B4 (item ligado ao cartão mostra só as faturas do Organizze, sem edição) + testes.
6. B5 (esconder desativados e excluir item).
7. Gerar novo executável e instalador para o Barony testar.

## 8. Fluxo de entrega (regra do projeto)
1. Depois de cada ajuste implementado, **o Barony testa e aprova**.
2. **Só depois da aprovação:**
   - atualizar o Guia e o "Como usar o Controle Financeiro" (menu Ajuda, `docs\guia.html` e
     `dist\Como usar - Controle Financeiro.html`), incluindo o passo a passo para criar o ano
     seguinte (Criar 2028 → Exportar 2028 → editar → Importar com prévia);
   - registrar no `CHANGELOG.md`;
   - fazer commit e enviar para o GitHub `Leonardobarony/controle-financeiro-app`.
3. Nunca tocar em `C:\dev\organizze-app`.

---

## Anexo: prompt para pedir a implementação

> Implemente no app Controle Financeiro (C:\dev\Controle_Financeiro) os ajustes B1 a B5 descritos em
> `docs/PRD_ajustes_2026-12-08.md`, com as decisões da seção 6 (ano vem das datas do cabeçalho;
> desfazer volta tudo, com aviso; item ligado ao cartão mostra só o Organizze, sem edição, e mês sem fatura
> mostra "—" e conta 0; desativado some da tela e existe
> Excluir item). Comece verificando se há
> cópia de segurança do banco de antes de 08/12/2026 14:30 para recuperar o orçamento de 2027 e me
> diga antes de restaurar. Confirme no código a causa de a importação ter gravado em 2027. Faça os
> cálculos no servidor, com testes de dados fictícios, sem bibliotecas novas. Não crie, altere nem
> rode nada em C:\dev\organizze-app. Siga as etapas da seção 7 e me mostre cada uma funcionando para
> eu testar e aprovar. Só depois da minha aprovação atualize o Guia e o "Como usar", faça commit e
> envie para o GitHub (Leonardobarony/controle-financeiro-app).
