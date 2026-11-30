# Remove o programa e os atalhos. Os DADOS (banco e backups em %LOCALAPPDATA%\ControleFinanceiro)
# e o token no Gerenciador de Credenciais NÃO são apagados.
# Uso:  powershell -ExecutionPolicy Bypass -File "$env:LOCALAPPDATA\Programs\ControleFinanceiro\desinstalar.ps1"
$ErrorActionPreference = "Continue"
Get-Process ControleFinanceiro -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Milliseconds 500
foreach ($lnk in @(
    (Join-Path ([Environment]::GetFolderPath("Desktop")) "Controle Financeiro.lnk"),
    (Join-Path ([Environment]::GetFolderPath("Programs")) "Controle Financeiro.lnk"))) {
    if (Test-Path $lnk) { Remove-Item -Force $lnk }
}
$destino = Join-Path $env:LOCALAPPDATA "Programs\ControleFinanceiro"
if (Test-Path $destino) { Remove-Item -Recurse -Force $destino }
Write-Host "Programa removido. Seus dados continuam em $env:LOCALAPPDATA\ControleFinanceiro"
