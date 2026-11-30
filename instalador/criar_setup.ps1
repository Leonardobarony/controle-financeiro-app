# Gera um instalador de arquivo único para compartilhar o app: dist\ControleFinanceiro-Setup.exe
# Usa o IExpress, que já vem no Windows (nada para baixar). O pacote leva só o programa:
# nenhum banco, planilha, backup, log ou credencial.
# Uso:  powershell -ExecutionPolicy Bypass -File instalador\criar_setup.ps1
$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
Set-Location $raiz

& (Join-Path $PSScriptRoot "construir.ps1")

$programa = Join-Path $raiz "dist\ControleFinanceiro"
# Guia de uso junto com o instalador (e em docs\ para consulta)
Copy-Item -Force (Join-Path $raiz "app\web\guia.html") (Join-Path $raiz "dist\Como usar - Controle Financeiro.html")
Copy-Item -Force (Join-Path $raiz "app\web\guia.html") (Join-Path $raiz "docs\guia.html")
# Conferência: nada de dados pessoais no pacote
$proibidos = Get-ChildItem -Recurse $programa -Include *.db, *.db-wal, *.db-shm, *.xlsx, *.xls, *.csv, *.log, .env -File
if ($proibidos) { throw "Arquivos de dados encontrados no pacote: $($proibidos.FullName -join ', ')" }

$pacote = Join-Path $raiz "build\setup"
if (Test-Path $pacote) { Remove-Item -Recurse -Force $pacote }
New-Item -ItemType Directory -Force $pacote | Out-Null
Compress-Archive -Path (Join-Path $programa "*") -DestinationPath (Join-Path $pacote "ControleFinanceiro.zip") -CompressionLevel Optimal
Copy-Item (Join-Path $PSScriptRoot "setup_instalar.ps1") $pacote
Copy-Item (Join-Path $PSScriptRoot "desinstalar.ps1") $pacote
Set-Content -Encoding ASCII (Join-Path $pacote "instalar.cmd") '@powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%~dp0setup_instalar.ps1"'

$saida = Join-Path $raiz "dist\ControleFinanceiro-Setup.exe"
if (Test-Path $saida) { Remove-Item -Force $saida }
$sed = Join-Path $pacote "setup.sed"
@"
[Version]
Class=IEXPRESS
SEDVersion=3
[Options]
PackagePurpose=InstallApp
ShowInstallProgramWindow=0
HideExtractAnimation=0
UseLongFileName=1
InsideCompressed=0
CAB_FixedSize=0
CAB_ResvCodeSigning=0
RebootMode=N
InstallPrompt=%InstallPrompt%
DisplayLicense=%DisplayLicense%
FinishMessage=%FinishMessage%
TargetName=%TargetName%
FriendlyName=%FriendlyName%
AppLaunched=%AppLaunched%
PostInstallCmd=%PostInstallCmd%
AdminQuietInstCmd=%AdminQuietInstCmd%
UserQuietInstCmd=%UserQuietInstCmd%
SourceFiles=SourceFiles
[Strings]
InstallPrompt=Instalar o Controle Financeiro neste computador?
DisplayLicense=
FinishMessage=
TargetName=$saida
FriendlyName=Controle Financeiro - Instalação
AppLaunched=cmd /c instalar.cmd
PostInstallCmd=<None>
AdminQuietInstCmd=
UserQuietInstCmd=
FILE0="ControleFinanceiro.zip"
FILE1="setup_instalar.ps1"
FILE2="desinstalar.ps1"
FILE3="instalar.cmd"
[SourceFiles]
SourceFiles0=$pacote\
[SourceFiles0]
%FILE0%=
%FILE1%=
%FILE2%=
%FILE3%=
"@ | Set-Content -Encoding ASCII $sed

$p = Start-Process -FilePath "$env:WINDIR\System32\iexpress.exe" -ArgumentList "/N", "/Q", $sed -Wait -PassThru
if (-not (Test-Path $saida)) { throw "O IExpress não gerou o instalador (código $($p.ExitCode))." }
$mb = [math]::Round((Get-Item $saida).Length / 1MB, 1)
Write-Host "Pronto: $saida ($mb MB)"
