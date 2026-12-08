# Instala para o usuário atual (sem precisar de administrador):
#   programa  -> %LOCALAPPDATA%\Programs\ControleFinanceiro
#   atalhos   -> Área de trabalho e menu Iniciar ("Controle Financeiro")
#   dados     -> continuam em %LOCALAPPDATA%\ControleFinanceiro (não são tocados)
# Uso:  powershell -ExecutionPolicy Bypass -File instalador\instalar.ps1
$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
$origem = Join-Path $raiz "dist\ControleFinanceiro"
if (-not (Test-Path (Join-Path $origem "ControleFinanceiro.exe"))) {
    throw "Executável não encontrado. Rode antes: instalador\construir.ps1"
}
$destino = Join-Path $env:LOCALAPPDATA "Programs\ControleFinanceiro"

# fecha o app se estiver aberto (senão a cópia falha)
Get-Process ControleFinanceiro -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Milliseconds 500

if (Test-Path $destino) { Remove-Item -Recurse -Force $destino }
New-Item -ItemType Directory -Force $destino | Out-Null
Copy-Item -Recurse -Force (Join-Path $origem "*") $destino
Copy-Item -Force (Join-Path $PSScriptRoot "desinstalar.ps1") $destino

$exe = Join-Path $destino "ControleFinanceiro.exe"
$shell = New-Object -ComObject WScript.Shell
$atalhos = @(
    (Join-Path ([Environment]::GetFolderPath("Desktop")) "Controle Financeiro.lnk"),
    (Join-Path ([Environment]::GetFolderPath("Programs")) "Controle Financeiro.lnk")
)
foreach ($lnk in $atalhos) {
    $a = $shell.CreateShortcut($lnk)
    $a.TargetPath = $exe
    $a.WorkingDirectory = $destino
    $a.IconLocation = "$destino\icone-marinho.ico,0"
    $a.Description = "Controle Financeiro"
    $a.Save()
}
Write-Host "Instalado em $destino"
Write-Host "Atalhos criados na Área de trabalho e no menu Iniciar."
