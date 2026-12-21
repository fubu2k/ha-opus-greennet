#Requires -Version 5.1
<#
.SYNOPSIS
    Startet ha_integration_backup.py mit dem Token aus dem SecretManagement-Tresor.

.DESCRIPTION
    Liest das langlebige Home-Assistant-Token aus einem SecretManagement-Tresor,
    stellt es nur für den einen Python-Aufruf als Umgebungsvariable HA_TOKEN bereit
    und entfernt es danach wieder. Alle weiteren Argumente gehen unverändert an das
    Python-Skript.

.PARAMETER HaUrl
    Adresse von Home Assistant, z. B. http://homeassistant.local:8123

.PARAMETER SecretName
    Name des Secrets mit dem Token. Standard: HaBackupToken

.PARAMETER Vault
    Optionaler Name des Tresors. Ohne Angabe wird der Standardtresor benutzt.

.PARAMETER CaFile
    Optionale Root-CA (PEM) für HTTPS mit eigenem Zertifikat.

.PARAMETER PythonPath
    Python-Interpreter. Standard: python

.PARAMETER Arguments
    Argumente für das Python-Skript, z. B. backup oder restore datei.json --apply

.EXAMPLE
    .\Invoke-HaIntegrationBackup.ps1 -HaUrl http://homeassistant.local:8123 -Arguments backup

.EXAMPLE
    .\Invoke-HaIntegrationBackup.ps1 -HaUrl http://homeassistant.local:8123 -Arguments restore, .\ha-backup.json
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^https?://')]
    [string]$HaUrl,

    [Parameter()]
    [ValidateNotNullOrEmpty()]
    [string]$SecretName = 'HaBackupToken',

    [Parameter()]
    [string]$Vault,

    [Parameter()]
    [string]$CaFile,

    [Parameter()]
    [ValidateNotNullOrEmpty()]
    [string]$PythonPath = 'python',

    [Parameter(Mandatory = $true)]
    [string[]]$Arguments
)

$ErrorActionPreference = 'Stop'
$scriptPath = Join-Path -Path $PSScriptRoot -ChildPath 'ha_integration_backup.py'

if (-not (Test-Path -LiteralPath $scriptPath -PathType Leaf)) {
    throw "ha_integration_backup.py nicht gefunden: $scriptPath"
}
if ($CaFile -and -not (Test-Path -LiteralPath $CaFile -PathType Leaf)) {
    throw "CA-Datei nicht gefunden: $CaFile"
}

Import-Module -Name Microsoft.PowerShell.SecretManagement -ErrorAction Stop

$secretParams = @{ Name = $SecretName; AsPlainText = $true; ErrorAction = 'Stop' }
if ($Vault) {
    $secretParams['Vault'] = $Vault
}

$previousUrl = $env:HA_URL
$previousCa = $env:HA_CA_FILE
try {
    $env:HA_TOKEN = Get-Secret @secretParams
    $env:HA_URL = $HaUrl
    if ($CaFile) {
        $env:HA_CA_FILE = (Resolve-Path -LiteralPath $CaFile).Path
    }
    & $PythonPath $scriptPath @Arguments
    if ($LASTEXITCODE -ne 0) {
        Write-Error -Message "ha_integration_backup.py endete mit Code $LASTEXITCODE" -ErrorAction Continue
    }
    exit $LASTEXITCODE
}
finally {
    Remove-Item -Path Env:HA_TOKEN -ErrorAction SilentlyContinue
    $env:HA_URL = $previousUrl
    $env:HA_CA_FILE = $previousCa
}
