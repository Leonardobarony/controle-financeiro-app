# Histórico de alterações

Resumo das mudanças do Controle Financeiro, mais recente no topo. Atualizado a cada entrega aprovada.

## 2026-11-30

### Interface (revisão /frontend-design)
- Barra lateral: o botão "Atualizar do Organizze" não cobre mais o menu em janelas baixas; o menu rola.
- Foco visível ao navegar com Tab em todo o app (inclusive a lista de categorias das Análises).
- Cores do CSS reunidas em variáveis; regras repetidas unificadas.
- Estilos fixos que estavam nos JS viraram classes do CSS (ficam só larguras/alturas que vêm dos dados).

### Processo
- Fluxo de entrega definido: revisão (`/code-review` e, se mexer na interface, `/frontend-design`),
  teste e aprovação do usuário, depois guia "Como usar", este histórico, commit e push.
- `CLAUDE.md` revisado (comandos de teste, setup, rotas, frontend) e criado este `CHANGELOG.md`.

### Análises
- Previsto = orçamento (no item onde é pago); Realizado = Organizze.
- Filtros Ano, Mês e Categoria como o dashboard original; régua mostra só os meses do ano filtrado.
- Meses sem dados não aparecem; no Previsto, mês só com fatura real também some.
- Gastos do Organizze nas Análises e filtro único de mês.
- Gráfico da Análise geral: a linha mostra a sobra do mês; gráfico Receita x despesa igual ao dashboard.
- Dica das categorias igual ao dashboard; cartões só com fatura real no Realizado.
- Etapas 1 a 5: cálculos, aba Cartões e limite do cartão, aba Análise geral (Previsto x Realizado),
  régua de meses, exportação para Excel e documentação (PRD em `docs/`).

### Orçamento e Controle Semanal
- Item com valor vindo da fatura de um cartão.
- Seletor único de mês/ano (◀ mês ano ▶) em todo o app.
- Controle Semanal opcional por item, Estilo de vida manual e vínculo de cartão.
- Salvar cartão sem escolher o cartão do Organizze mantém a ligação atual.

### Exportação, guia e instalador
- Exportar planilha no modelo padrão e guia "Como usar" (atualizado com Análises, filtros e fatura no item).
- Instalador de arquivo único (`ControleFinanceiro-Setup.exe`); README com instalação e geração do instalador.

### Etapas iniciais
1. Banco SQLite, importação da planilha e revisão da forma de pagamento.
2. Orçamento anual com itens livres.
3. Controle Semanal (contas, receitas, cartões e quinzenas).
4. Faturas e compras dos cartões pelo Organizze (só leitura).
5. Importação de fatura CSV/XLSX por cartão.
6. Estilo de vida e Início.
7. Instalador Windows, backup diário e exportação para Excel.
