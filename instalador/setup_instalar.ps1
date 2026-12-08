# Roda dentro do Setup.exe (IExpress extrai este script e o ControleFinanceiro.zip numa pasta temporária).
# Instala para o usuário atual, sem administrador:
#   programa -> %LOCALAPPDATA%\Programs\ControleFinanceiro
#   atalhos  -> Área de trabalho e menu Iniciar
# Os dados de quem usa ficam em %LOCALAPPDATA%\ControleFinanceiro e não são tocados.
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Windows.Forms
try {
    $aqui = Split-Path -Parent $MyInvocation.MyCommand.Path
    $zip = Join-Path $aqui "ControleFinanceiro.zip"
    $destino = Join-Path $env:LOCALAPPDATA "Programs\ControleFinanceiro"

    Get-Process ControleFinanceiro -ErrorAction SilentlyContinue | Stop-Process -Force
    Start-Sleep -Milliseconds 500
    if (Test-Path $destino) { Remove-Item -Recurse -Force $destino }
    New-Item -ItemType Directory -Force $destino | Out-Null
    Expand-Archive -Path $zip -DestinationPath $destino -Force
    Copy-Item -Force (Join-Path $aqui "desinstalar.ps1") $destino

    $exe = Join-Path $destino "ControleFinanceiro.exe"
    $shell = New-Object -ComObject WScript.Shell
    foreach ($lnk in @(
        (Join-Path ([Environment]::GetFolderPath("Desktop")) "Controle Financeiro.lnk"),
        (Join-Path ([Environment]::GetFolderPath("Programs")) "Controle Financeiro.lnk"))) {
        $a = $shell.CreateShortcut($lnk)
        $a.TargetPath = $exe
        $a.WorkingDirectory = $destino
        $a.IconLocation = "$destino\icone-marinho.ico,0"
        $a.Description = "Controle Financeiro"
        $a.Save()
    }
    [System.Windows.Forms.MessageBox]::Show(
        "Controle Financeiro instalado.`n`nOs atalhos estão na Área de trabalho e no menu Iniciar. O app vai abrir agora (a primeira abertura pode levar uns 15 segundos).",
        "Controle Financeiro", "OK", "Information") | Out-Null
    Start-Process $exe
} catch {
    [System.Windows.Forms.MessageBox]::Show("Não foi possível instalar: $($_.Exception.Message)", "Controle Financeiro", "OK", "Error") | Out-Null
    exit 1
}
