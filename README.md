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
| 7 | Instalador Windows (atalho na área de trabalho e no menu Iniciar) | a fazer |

## Instalação (desenvolvimento)

Requer Python 3.14.

```powershell
cd C:\dev\Controle_Financeiro
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

## Uso

```powershell
.venv\Scripts\python -m app.principal              # janela própria
.venv\Scripts\python -m app.principal --navegador  # no navegador
```

Ou duplo clique em `abrir_app.bat`.

Primeiro uso: menu **Cartões** (cadastre os cartões), depois **Importar planilha**
(escolha o .xlsx) e, na mesma tela, indique a forma de pagamento de cada item e
clique em **Salvar formas de pagamento**. A importação pode ser repetida: itens
existentes são atualizados, não duplicados.

Importação pela linha de comando:

```powershell
.venv\Scripts\python -m app.importar_planilha "C:\caminho\planilha.xlsx" --cartoes "Cartão A;Cartão B"
```

## Onde ficam os dados

`%LOCALAPPDATA%\ControleFinanceiro\controle_financeiro.db` (fora da pasta do
código e do Git). A variável de ambiente `CF_DADOS` muda a pasta (usada nos testes).

## Testes

```powershell
.venv\Scripts\python -m pytest -q
```

Os testes usam uma planilha fictícia gerada na hora: nenhum nome ou valor real.
