#Requires -Version 7.0
<#
.SYNOPSIS
    Baut OpusHaBackup.exe samt Engine und packt alles in eine ZIP-Datei.

.DESCRIPTION
    1. Legt eine eigene Python-Umgebung an und baut daraus mit PyInstaller die
       Engine ha_integration_backup.exe (enthält Python, braucht beim Nutzer nichts).
    2. Baut die WPF-Oberfläche mit dotnet publish als eigenständige EXE
       (enthält .NET, braucht beim Nutzer nichts).
    3. Legt beides in den Ausgabeordner und packt ihn als ZIP.

    Voraussetzungen auf dem Build-PC: .NET SDK 8 oder neuer, Python 3.11 oder neuer
    (py-Launcher), Internet für NuGet und PyPI.

.PARAMETER OutputPath
    Zielordner für die fertigen Dateien. Standard: .\dist

.PARAMETER PythonVersion
    Python-Version für den py-Launcher. Standard: 3

.PARAMETER PythonExe
    Optional ein bestimmter python.exe (z. B. in GitHub Actions). Ohne Angabe
    sucht der py-Launcher eine passende Version.

.EXAMPLE
    .\Build-OpusHaBackup.ps1
#>
[CmdletBinding()]
param(
    [Parameter()]
    [string]$OutputPath = (Join-Path -Path $PSScriptRoot -ChildPath 'dist'),

    [Parameter()]
    [ValidatePattern('^\d+(\.\d+)?$')]
    [string]$PythonVersion = '3',

    [Parameter()]
    [string]$PythonExe
)

$ErrorActionPreference = 'Stop'
$project = Join-Path -Path $PSScriptRoot -ChildPath 'OpusHaBackup'
$engineSource = Join-Path -Path $PSScriptRoot -ChildPath '..\ha_integration_backup.py' | Resolve-Path
$work = Join-Path -Path $PSScriptRoot -ChildPath 'build'
$venv = Join-Path -Path $work -ChildPath '.venv'
$venvPython = Join-Path -Path $venv -ChildPath 'Scripts\python.exe'

function Invoke-Checked {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)][string]$FilePath,
        [Parameter(Mandatory = $true)][string[]]$ArgumentList
    )
    & $FilePath @ArgumentList
    if ($LASTEXITCODE -ne 0) {
        throw "$FilePath endete mit Code $LASTEXITCODE"
    }
}

New-Item -ItemType Directory -Path $work -Force | Out-Null

Write-Information -MessageData '1/3 Engine bauen (Python + PyInstaller)' -InformationAction Continue
if (-not (Test-Path -LiteralPath $venvPython) -and $PythonExe) {
    Invoke-Checked -FilePath $PythonExe -ArgumentList @('-m', 'venv', $venv)
}
if (-not (Test-Path -LiteralPath $venvPython)) {
    $launcher = Join-Path -Path $env:SystemRoot -ChildPath 'py.exe'
    if (-not (Test-Path -LiteralPath $launcher)) {
        throw 'Python-Launcher py.exe nicht gefunden. Bitte Python 3.11+ von python.org installieren.'
    }
    # Try the requested version first, then the supported ones from new to old;
    # a broken or half-installed Python is skipped.
    $created = $false
    foreach ($version in @($PythonVersion, '3.14', '3.13', '3.12', '3.11') | Select-Object -Unique) {
        & $launcher "-$version" -m venv $venv 2>$null
        if ($LASTEXITCODE -eq 0 -and (Test-Path -LiteralPath $venvPython)) {
            Write-Information -MessageData "   Python $version" -InformationAction Continue
            $created = $true
            break
        }
        if (Test-Path -LiteralPath $venv) {
            Remove-Item -LiteralPath $venv -Recurse -Force
        }
    }
    if (-not $created) {
        throw 'Keine funktionierende Python-Version (3.11 oder neuer) gefunden.'
    }
}
Invoke-Checked -FilePath $venvPython -ArgumentList @('-m', 'pip', 'install', '--disable-pip-version-check', '--quiet', '--upgrade', 'aiohttp', 'pyinstaller')
Invoke-Checked -FilePath (Join-Path -Path $venv -ChildPath 'Scripts\pyinstaller.exe') -ArgumentList @(
    '--onefile', '--console', '--clean', '--noconfirm',
    '--name', 'ha_integration_backup',
    '--distpath', (Join-Path -Path $work -ChildPath 'engine'),
    '--workpath', (Join-Path -Path $work -ChildPath 'pyinstaller'),
    '--specpath', $work,
    $engineSource)

$engineTarget = Join-Path -Path $project -ChildPath 'engine'
New-Item -ItemType Directory -Path $engineTarget -Force | Out-Null
Copy-Item -LiteralPath (Join-Path -Path $work -ChildPath 'engine\ha_integration_backup.exe') -Destination $engineTarget -Force
Copy-Item -LiteralPath $engineSource -Destination $engineTarget -Force
Copy-Item -LiteralPath (Join-Path -Path (Split-Path -Path $engineSource -Parent) -ChildPath 'gateway_backup.py') -Destination $engineTarget -Force

Write-Information -MessageData '2/3 Oberfläche bauen (dotnet publish)' -InformationAction Continue
if (Test-Path -LiteralPath $OutputPath) {
    Remove-Item -LiteralPath $OutputPath -Recurse -Force
}
Invoke-Checked -FilePath 'dotnet' -ArgumentList @(
    'publish', (Join-Path -Path $project -ChildPath 'OpusHaBackup.csproj'),
    '-c', 'Release', '-r', 'win-x64', '--self-contained', 'true',
    '-p:PublishSingleFile=true', '-p:IncludeNativeLibrariesForSelfExtract=true',
    '-o', $OutputPath, '-nologo')
Copy-Item -LiteralPath (Join-Path -Path $PSScriptRoot -ChildPath 'BEDIENUNG.md') -Destination $OutputPath -Force

Write-Information -MessageData '3/3 ZIP packen' -InformationAction Continue
$zip = Join-Path -Path (Split-Path -Path $OutputPath -Parent) -ChildPath 'OpusHaBackup.zip'
Compress-Archive -Path (Join-Path -Path $OutputPath -ChildPath '*') -DestinationPath $zip -Force

Write-Output "Fertig: $OutputPath\OpusHaBackup.exe"
Write-Output "Zum Weitergeben: $zip"
