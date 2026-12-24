<#
.SYNOPSIS
    Instalador portável do KeyForge para qualquer computador Windows 10/11.
.DESCRIPTION
    Verifica Python 3 e AutoHotkey v2 e cria atalho no Menu Iniciar (e opcionalmente na Área de Trabalho).
    Para importar um script .ahk existente via linha de comando, use: python run.py --import-ahk <arquivo.ahk>
#>
param(
    [switch]$CriarAtalhoDesktop,
    [switch]$AbrirAgora
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$LauncherVbs = Join-Path $Root "KeyForge.vbs"

Write-Host "=== KeyForge · Setup Portável ===" -ForegroundColor Cyan

# 1. Conferir Python 3
$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) {
    Write-Host "[!] Python 3 não encontrado no PATH." -ForegroundColor Yellow
    Write-Host "    Instale com: winget install Python.Python.3.13" -ForegroundColor Gray
    exit 1
}
Write-Host "[OK] Python: $($py.Source)" -ForegroundColor Green

# 2. Conferir AutoHotkey v2
$ahkPaths = @(
    "$env:ProgramFiles\AutoHotkey\v2\AutoHotkey64.exe",
    "$env:ProgramFiles\AutoHotkey\v2\AutoHotkey32.exe",
    "$env:LOCALAPPDATA\Programs\AutoHotkey\v2\AutoHotkey64.exe"
)
$ahkExe = $ahkPaths | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $ahkExe) {
    Write-Host "[!] AutoHotkey v2 não encontrado." -ForegroundColor Yellow
    Write-Host "    Instale com: winget install AutoHotkey.AutoHotkey" -ForegroundColor Gray
} else {
    Write-Host "[OK] AutoHotkey v2: $ahkExe" -ForegroundColor Green
}

# 3. Criar atalho no Menu Iniciar com o ícone oficial do KeyForge
$IconFile = Join-Path $Root "ui\keyforge.ico"
$IconLoc = if (Test-Path $IconFile) { "$IconFile,0" } else { "$env:SystemRoot\System32\imageres.dll,109" }

$ws = New-Object -ComObject WScript.Shell
$startMenu = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\KeyForge.lnk"
$sc = $ws.CreateShortcut($startMenu)
$sc.TargetPath = "wscript.exe"
$sc.Arguments = "`"$LauncherVbs`""
$sc.WorkingDirectory = $Root
$sc.Description = "KeyForge - Editor Visual de Remapeamentos AutoHotkey v2"
$sc.IconLocation = $IconLoc
$sc.Save()
Write-Host "[OK] Atalho criado no Menu Iniciar: $startMenu" -ForegroundColor Green

if ($CriarAtalhoDesktop) {
    $desktop = Join-Path ([Environment]::GetFolderPath("Desktop")) "KeyForge.lnk"
    $sc2 = $ws.CreateShortcut($desktop)
    $sc2.TargetPath = "wscript.exe"
    $sc2.Arguments = "`"$LauncherVbs`""
    $sc2.WorkingDirectory = $Root
    $sc2.Description = "KeyForge - Editor Visual de Remapeamentos AutoHotkey v2"
    $sc2.IconLocation = $IconLoc
    $sc2.Save()
    Write-Host "[OK] Atalho criado na Área de Trabalho: $desktop" -ForegroundColor Green
}

Write-Host ""
Write-Host "Pronto! Você pode abrir o KeyForge pelo Menu Iniciar ou clicando em KeyForge.vbs." -ForegroundColor Cyan

if ($AbrirAgora) {
    Start-Process "wscript.exe" -ArgumentList "`"$LauncherVbs`""
}
