# Gera o executável em dist\ControleFinanceiro (PyInstaller, pasta única, sem console).
# Uso:  powershell -ExecutionPolicy Bypass -File instalador\construir.ps1
$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
Set-Location $raiz
$py = Join-Path $raiz ".venv\Scripts\python.exe"

Write-Host "1/3 Testes..."
& $py -m pytest -q -p no:cacheprovider
if ($LASTEXITCODE -ne 0) { throw "Os testes falharam: nada foi gerado." }

Write-Host "2/3 Icone..."
& $py instalador\gerar_icone.py

Write-Host "3/3 Executavel..."
& $py -m PyInstaller --noconfirm --clean --windowed `
    --name ControleFinanceiro `
    --icon instalador\icone.ico `
    --add-data "app\web;app\web" `
    --paths . `
    --distpath dist --workpath build `
    instalador\iniciar.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller falhou." }
# os atalhos usam este arquivo: o Windows guarda o ícone em cache pelo caminho, então quando o
# desenho mudar de novo, mude também o nome (aqui, em instalar.ps1 e em setup_instalar.ps1)
Copy-Item -Force instalador\icone.ico dist\ControleFinanceiro\icone-marinho.ico
Write-Host "Pronto: dist\ControleFinanceiro\ControleFinanceiro.exe"
Write-Host "Para instalar: powershell -ExecutionPolicy Bypass -File instalador\instalar.ps1"
