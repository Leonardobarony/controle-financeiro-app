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
| 6 | Estilo de Vida (ligação de categorias, limites, alertas, semanas) e Início | pronta |
| 7 | Instalador Windows (atalhos na área de trabalho e no menu Iniciar), backup diário e exportar para Excel | pronta |

## Instalar (com o instalador)

Para quem só vai usar o app. Basta o arquivo **`ControleFinanceiro-Setup.exe`** (e, se quiser,
o guia **`Como usar - Controle Financeiro.html`**, que abre no navegador).

1. Dê dois cliques em `ControleFinanceiro-Setup.exe` e confirme
   **Instalar o Controle Financeiro neste computador?**
2. Se o Windows mostrar "O Windows protegeu o computador" (o arquivo não tem assinatura
   digital), clique em **Mais informações > Executar assim mesmo**.
3. Aparece a mensagem de instalação concluída e o app abre sozinho. A primeira abertura
   pode levar uns 15 segundos.

- **Requisitos**: Windows 10 ou 11. Não precisa de administrador nem de instalar mais nada.
- **Onde fica**: programa em `%LOCALAPPDATA%\Programs\ControleFinanceiro`, atalhos
  **Controle Financeiro** na Área de trabalho e no menu Iniciar, dados em
  `%LOCALAPPDATA%\ControleFinanceiro`.
- **Começa vazio**: o instalador leva só o programa (nenhum banco, planilha, backup ou
  token). O app abre na tela de boas-vindas; siga a seção [Uso](#uso).
- **Atualizar**: rode um `ControleFinanceiro-Setup.exe` mais novo por cima. Os dados são mantidos.
- **Desinstalar** (remove programa e atalhos; dados e token continuam):

  ```powershell
  powershell -ExecutionPolicy Bypass -File "$env:LOCALAPPDATA\Programs\ControleFinanceiro\desinstalar.ps1"
  ```

## Gerar o instalador (desenvolvimento)

```powershell
cd C:\dev\Controle_Financeiro
powershell -ExecutionPolicy Bypass -File instalador\criar_setup.ps1
```

Roda o build (com os testes) e gera, em `dist\`, o **`ControleFinanceiro-Setup.exe`** (um único
arquivo, feito com o IExpress, que já vem no Windows) e o guia
**`Como usar - Controle Financeiro.html`**. O script confere que não há banco, planilha, backup,
log ou credencial no pacote e para se achar algum. A pasta `dist/` não vai para o Git: envie os
dois arquivos por Drive, WhatsApp, pendrive etc.

Para instalar direto do código neste PC, sem gerar o Setup:

```powershell
powershell -ExecutionPolicy Bypass -File instalador\construir.ps1   # roda os testes e gera dist\ControleFinanceiro
powershell -ExecutionPolicy Bypass -File instalador\instalar.ps1    # copia e cria os atalhos
```

## Uso

1. **Cartões**: cadastre os cartões (nome, fechamento, vencimento, fonte dos dados).
2. **Importar planilha**: escolha o .xlsx e indique a forma de pagamento de cada item.
   Pode importar de novo: itens existentes são atualizados, não duplicados.
3. **Configurações**: e-mail e token do Organizze (ficam no Gerenciador de
   Credenciais do Windows) e **Testar conexão**. Depois, **Atualizar do Organizze**
   (no menu). Ao abrir, o app atualiza sozinho se os dados não forem de hoje.
4. Sem Organizze: **Lançar fatura** em cada cartão (arquivo CSV/XLSX do banco, modelo de Excel do
   app ou digitação à mão).
5. **Orçamento anual**, **Controle Semanal**, **Estilo de Vida** e **Início** no dia a dia.

## Dados, backup e Excel

- Banco: `%LOCALAPPDATA%\ControleFinanceiro\controle_financeiro.db` (fora do código e do Git).
- Backup automático diário em `...\ControleFinanceiro\backups` (mantém os 30 últimos).
  Backup extra opcional (ex.: pasta do OneDrive) em Configurações, com os 7 últimos dias, e
  restauração pelo próprio app (Configurações > Restaurar de um backup). O token do Organizze não
  vai no backup.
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
