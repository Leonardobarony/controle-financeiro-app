# Categoria automática Implementation Plan

> **For agentic workers:** executar na própria sessão, tarefa a tarefa, sem subagentes.

**Goal:** compra nova com descrição já conhecida chega com a categoria sugerida, visível e corrigível.

**Architecture:** o histórico é lido das próprias `compras` (sem migração). Uma função aplica a
precedência às linhas do arquivo, usada pela importação do banco e pelo modelo de Excel; a tela
manda as escolhas por linha. A digitação consulta uma rota de sugestão.

**Spec:** `docs/superpowers/specs/2026-12-16-categoria-automatica-design.md`

## Global Constraints
- Só categorias cadastradas no app. A categoria não entra na chave da compra.
- Precedência: escolha na tela > histórico > categoria do arquivo. No modelo: escolha > planilha > histórico.
- Commit e push só depois do teste e da aprovação do usuário (CLAUDE.md); nenhum passo de commit aqui.

## Review Focus
- Descrição só com pontuação ou parcela (`_nome` vazio): não casa com nada.
- `"LOJA 2/3"` casa com `"Loja"`.
- Categoria escolhida que não existe: erro, nada gravado.
- "— nenhuma —" numa linha sugerida: grava sem categoria.
- Reimportar o mesmo arquivo com outra categoria escolhida: não duplica.

### Task 1: regra e gravação
**Files:** `app/importar_fatura.py`, `app/fatura_modelo.py`; Test: `tests/test_categoria_sugerida.py`

**Produces:**
- `historico_categorias(con) -> dict[str, str]` (chave `_nome(descricao)`, vale a de data mais recente)
- `sugerir(con, descricao: str) -> str | None`
- `aplicar_categorias(con, linhas: list[dict], escolhas: dict[int, str] | None, planilha: bool) -> None`
  (grava `l["categoria"]` e `l["sugerida"]`; escolha vale para as linhas não mexidas de mesmo `_nome`;
  escolha inválida levanta `ErroArquivo`)
- `previa`/`confirmar` de `importar_fatura` e `fatura_modelo` ganham o argumento final `categorias=None`

- [ ] Testes (cada item do Review Focus, precedência nos dois fluxos, propagação, parcelas seguintes herdam)
- [ ] Ver falhar, implementar, `pytest -q` verde

### Task 2: rotas
**Files:** `app/api_importar_fatura.py`; Test: o mesmo arquivo.

**Produces:**
- `POST /api/fatura_import/previa|confirmar` aceita `categorias: {idx: nome}`; a prévia devolve `categorias: [nomes]`
- `GET /api/compras/sugestao?descricao=` -> `{"categoria": str | None}`

- [ ] Teste chamando as funções de rota, ver falhar, implementar, verde

### Task 3: telas
**Files:** `app/web/importar_fatura.js`, `app/web/fatura_manual.js`
- [ ] Nas duas prévias, linhas `nova`/`parecida` têm `<select data-cat="idx">` ("— nenhuma —" + categorias),
  etiqueta "sugerida"; escolhas em `st.categorias` (zera ao ler outro arquivo); redesenho mantém a rolagem
- [ ] Digitar à mão: `focusout` da descrição de linha nova com categoria vazia preenche a sugestão
- [ ] `node --check` nos dois arquivos; conferir no navegador com `CF_DADOS` de teste

### Task 4: teste do usuário
- [ ] `construir.ps1` + `instalar.ps1`
- [ ] Categorias, compras de histórico e CSV fictícios em `%LOCALAPPDATA%\ControleFinanceiro-Teste`; abrir o app lá
- [ ] Pedir o teste e parar
