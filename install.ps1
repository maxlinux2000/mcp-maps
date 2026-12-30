# Copyright (C) 2026 maxlinux2000
# SPDX-License-Identifier: GPL-3.0-or-later
# MCP Maps · instalador para Windows (lo lanza KASAII):
#   powershell -ExecutionPolicy Bypass -File install.ps1 -Target <carpeta> -NoService
# No pide permisos de administrador ni hace preguntas. Solo necesita Python 3.9+ (py.exe o python.exe).
param(
  [Alias('Home')][string]$Target = '',
  [switch]$NoService,
  [switch]$Service,
  [Alias('y')][switch]$Yes,
  [switch]$Uninstall
)
$ErrorActionPreference = 'Stop'
Set-Location -Path $PSScriptRoot
$env:PYTHONUTF8 = '1'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$py = $null
if ($env:KASAII_PYTHON -and (Test-Path $env:KASAII_PYTHON)) { $py = @($env:KASAII_PYTHON) }
foreach ($c in @(@('py', '-3'), @('python'), @('python3'))) {
  if ($py) { break }
  $exe = Get-Command $c[0] -ErrorAction SilentlyContinue
  if ($exe) {
    $extra = @(); if ($c.Length -gt 1) { $extra = $c[1..($c.Length - 1)] }
    & $exe.Source @extra -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" 2>$null
    if ($LASTEXITCODE -eq 0) { $py = @($exe.Source) + $extra; break }
  }
}
if (-not $py) {
  switch (($env:KASAII_LANG + 'en').Substring(0, 2)) {
    'es' { Write-Output 'ERROR: falta Python 3.9 o superior (instalalo desde python.org y vuelve a intentarlo).' }
    'fr' { Write-Output 'ERREUR : Python 3.9 ou superieur est requis (installez-le depuis python.org puis reessayez).' }
    'it' { Write-Output 'ERRORE: serve Python 3.9 o superiore (installalo da python.org e riprova).' }
    'de' { Write-Output 'FEHLER: Python 3.9 oder neuer wird benoetigt (installieren Sie es von python.org und versuchen Sie es erneut).' }
    default { Write-Output 'ERROR: Python 3.9 or newer is required (install it from python.org and try again).' }
  }
  exit 1
}
$argsList = @('-X', 'utf8', 'install.py')
if ($Target) { $argsList += @('--home', $Target) }
if ($NoService) { $argsList += '--no-service' }
if ($Service) { $argsList += '--service' }
if ($Uninstall) { $argsList += '--uninstall' }
if ($Yes) { $argsList += '-y' }
$exe0 = $py[0]; $pre = @(); if ($py.Length -gt 1) { $pre = $py[1..($py.Length - 1)] }
& $exe0 @pre @argsList
exit $LASTEXITCODE
