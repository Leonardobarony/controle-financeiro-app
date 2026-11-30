# Controle Financeiro

App para Windows, em português, que substitui a planilha "Controle Financeiro"
(abas Orçamento_AAAA e Controle Semanal). Roda no seu PC, em janela própria; os
dados ficam num banco SQLite local. A única conexão externa é a API do Organizze
(opcional, só leitura).

## Situação

| Etapa | Conteúdo | Situação |
|---|---|---|
| 1 | Banco e importação da planilha (com tela de revisão da forma de pagamento) | pronta |
| 2 | Orçamento anual com itens livres (grade, edição na célula, parcelas por valor/percentual, período, ações) | pronta |
| 3 | Controle Semanal (contas, receitas, cartões, quinzenas, resumo; exceção de data por mês) | pronta |
| 4 | Cartões via Organizze (Configurações, token no Gerenciador de Credenciais, faturas e compras) | pronta (falta seu token) |
| 5 | Importação de fatura CSV/XLSX (mapeamento salvo por banco, prévia, sem duplicar) | pronta |
| 6 | Estilo de vida (ligação de categorias, limites, alertas, semanas) e Início | pronta |
| 7 | Instalador Windows (atalhos na área de trabalho e no menu Iniciar), backup diário e exportar para Excel | pronta |

## Instalar no Windows (uso normal)

```powershell
cd C:\dev\Controle_Financeiro
powershell -ExecutionPolicy Bypass -File instalador\construir.ps1   # roda os testes e gera dist\ControleFinanceiro
powershell -ExecutionPolicy Bypass -File instalador\instalar.ps1    # copia e cria os atalhos
```

O programa vai para `%LOCALAPPDATA%\Programs\ControleFinanceiro`, com atalho
**Controle Financeiro** na área de trabalho e no menu Iniciar, e abre em janela
própria. Não precisa de administrador. Para atualizar, rode os dois comandos de
novo (os dados não são tocados). Para remover:
`powershell -ExecutionPolicy Bypass -File "$env:LOCALAPPDATA\Programs\ControleFinanceiro\desinstalar.ps1"`.


## Compartilhar com outra pessoa

```powershell
powershell -ExecutionPolicy Bypass -File instalador\criar_setup.ps1
```

Gera **um único arquivo**, `dist\ControleFinanceiro-Setup.exe` (feito com o IExpress, que já vem
no Windows). Ele leva só o programa: nenhum banco, planilha, backup, log ou credencial (o script
confere e para se achar algum). Quem recebe dá dois cliques, confirma, e o app é instalado sem
administrador, com atalhos, abrindo vazio na tela de boas-vindas. Como o arquivo não é assinado
digitalmente, o Windows pode mostrar "O Windows protegeu o computador": clique em
**Mais informações > Executar assim mesmo**.

## Uso

1. **Cartões**: cadastre os cartões (nome, fechamento, vencimento, fonte dos dados).
2. **Importar planilha**: escolha o .xlsx e indique a forma de pagamento de cada item.
   Pode importar de novo: itens existentes são atualizados, não duplicados.
3. **Configurações**: e-mail e token do Organizze (ficam no Gerenciador de
   Credenciais do Windows) e **Testar conexão**. Depois, **Atualizar do Organizze**
   (no menu). Ao abrir, o app atualiza sozinho se os dados não forem de hoje.
4. Sem Organizze: **Importar fatura (CSV ou XLSX)** em cada cartão.
5. **Orçamento anual**, **Controle Semanal**, **Estilo de vida** e **Início** no dia a dia.

## Dados, backup e Excel

- Banco: `%LOCALAPPDATA%\ControleFinanceiro\controle_financeiro.db` (fora do código e do Git).
- Backup automático diário em `...\ControleFinanceiro\backups` (mantém os 30 últimos).
  Para restaurar: feche o app e copie um backup por cima do `controle_financeiro.db`.
- **Configurações > Exportar para Excel** salva um .xlsx em Downloads.
- Erros do app instalado ficam em `...\ControleFinanceiro\app.log`.

## Desenvolvimento

Requer Python 3.14.

```powershell
cd C:\dev\Controle_Financeiro
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m app.principal              # janela própria
.venv\Scripts\python -m app.principal --navegador  # no navegador
.venv\Scripts\python -m pytest -q                  # testes (dados fictícios)
```

Importação da planilha pela linha de comando:

```powershell
.venv\Scripts\python -m app.importar_planilha "C:\caminho\planilha.xlsx" --cartoes "Cartão A;Cartão B"
```

A variável de ambiente `CF_DADOS` muda a pasta dos dados (usada nos testes).
