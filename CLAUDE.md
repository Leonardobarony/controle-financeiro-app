# CLAUDE.md

App Windows em pt-BR (R$ 1.234,56) que substitui a planilha "Controle Financeiro". Python 3.14 +
SQLite + servidor local (stdlib `http.server`) + interface HTML/JS em `app/web/`, janela própria
com pywebview. Fale em português.

## Regras críticas

- **`C:\dev\organizze-app` é SOMENTE LEITURA.** Pertence a outro projeto já aprovado. Nunca crie,
  altere, mova ou apague nada lá, nem rode comandos que escrevam lá (python gera `__pycache__`,
  git, pip, sincronização). Para reaproveitar código, copie para este projeto e adapte a cópia.
  Este app não pode depender de arquivos daquela pasta.
- **Token do Organizze** só no Gerenciador de Credenciais do Windows (`keyring`): nunca em código,
  banco, `.env` versionado ou Git. O app só lê o Organizze.
- **Nenhum nome ou valor real** em código, testes, docs ou Git. A planilha `.xlsx`, o banco e
  backups ficam fora do Git (`.gitignore`). Testes usam a planilha fictícia de `tests/conftest.py`.
- Push e PR só com pedido explícito do usuário.

## Comandos

- App: `.venv\Scripts\python -m app.principal [--navegador]` (porta 8502; se ocupada, outra livre)
- Só o servidor: `.venv\Scripts\python -m app.servidor`
- Importar planilha: `.venv\Scripts\python -m app.importar_planilha ARQ.xlsx [--cartoes "A;B"]`
- Testes: `.venv\Scripts\python -m pytest -q`
- Executável e instalação: `instalador\construir.ps1` e `instalador\instalar.ps1` (PyInstaller onedir; instala em %LOCALAPPDATA%\Programs, sem admin)
- App instalado sem console: erros em `%LOCALAPPDATA%\ControleFinanceiro\app.log`. A janela leva ~15 s na primeira abertura (WebView2).

## Arquitetura

- `app/db.py`: migrações por `PRAGMA user_version` (só acrescente migrações novas no fim de `MIGRACOES`).
  Grupos fixos: receitas, essencial, estilo_vida, investimentos. Itens nunca são apagados: desativar (`ativo=0`).
- `item_parcelas`: divisão do item no mês; `valor_cents NULL` = o restante do valor do mês.
- `orcamento(item_id, ano, mes, valor_cents)`: valores mensais.
- `app/api*.py`: rotas JSON (`@rota`), registradas no import em `servidor.py`. POST exige `X-Token` (gerado a cada abertura, embutido no index.html).
- `app/analises.py`: tela Análises (regras do dashboard do organizze-app reescritas; base previsto/realizado; exportação Excel).
- `app/mes.py`: Controle Semanal (`contas_mes` gerado do orçamento; só linhas "a pagar" são atualizadas). `app/faturas.py`: Organizze e mês da fatura. `app/importar_fatura.py`: CSV/XLSX. `app/painel.py`: Estilo de vida e Início. `app/backup.py`: backup diário (30) e Excel.
- Comentários dentro das migrações não podem ter `;` dentro de comandos (o separador é `;`).
- Dados em `%LOCALAPPDATA%\ControleFinanceiro` (ou `CF_DADOS`).

## Regras de negócio

- Dinheiro sempre em centavos inteiros; converter só na entrada (`dinheiro.para_centavos`) e exibição.
- Sem dupla contagem: item com forma de pagamento = cartão entra no ORÇADO do cartão e nunca vira conta.
- Os três cartões (inclusive o da mãe) entram no orçamento e na sobra.
- API Organizze (ver CLAUDE.md do organizze-app, só leitura): Basic auth + User-Agent obrigatório,
  `/transactions` corta em 500 itens (buscar mês a mês), valores pelos campos `*_cents`,
  compras agrupadas pelo mês da fatura.
