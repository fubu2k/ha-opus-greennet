<#
.SYNOPSIS
    Speichert das Home-Assistant-Token verschlüsselt (DPAPI, nur dieser Windows-Benutzer).
.DESCRIPTION
    Fragt das langlebige Zugriffstoken verdeckt ab und legt es mit DPAPI verschlüsselt unter
    %LOCALAPPDATA%\OpusHaBackup\token.dat ab. Dieselbe Datei nutzt die Oberfläche OpusHaBackup.
#>
[CmdletBinding()]
param(
    # Nur angeben, um die Adresse zu ändern; sonst bleibt die gespeicherte.
    [Parameter()]
    [ValidatePattern('^https?://')]
    [string]$HaUrl
)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Security
$folder = Join-Path -Path $env:LOCALAPPDATA -ChildPath 'OpusHaBackup'
New-Item -ItemType Directory -Path $folder -Force | Out-Null

$secure = Read-Host -Prompt 'Langlebiges Zugriffstoken einfügen (Eingabe unsichtbar)' -AsSecureString
$plain = [System.Net.NetworkCredential]::new('', $secure).Password
if ([string]::IsNullOrWhiteSpace($plain)) {
    throw 'Kein Token eingegeben.'
}
try {
    $entropy = [System.Text.Encoding]::UTF8.GetBytes('OpusHaBackup.v1')
    $data = [System.Text.Encoding]::UTF8.GetBytes($plain.Trim())
    $protected = [System.Security.Cryptography.ProtectedData]::Protect(
        $data, $entropy, [System.Security.Cryptography.DataProtectionScope]::CurrentUser)
    [System.IO.File]::WriteAllBytes((Join-Path -Path $folder -ChildPath 'token.dat'), $protected)
    if ($PSBoundParameters.ContainsKey('HaUrl')) {
        # Übrige Einstellungen der Oberfläche (Zertifikat, Ordner) bleiben erhalten.
        $settingsPath = Join-Path -Path $folder -ChildPath 'settings.json'
        $settings = [ordered]@{}
        if (Test-Path -LiteralPath $settingsPath) {
            $existing = Get-Content -LiteralPath $settingsPath -Raw | ConvertFrom-Json
            foreach ($property in $existing.PSObject.Properties) {
                $settings[$property.Name] = $property.Value
            }
        }
        $settings['HaUrl'] = $HaUrl
        Set-Content -LiteralPath $settingsPath -Value ($settings | ConvertTo-Json) -Encoding utf8
    }
    [Array]::Clear($data, 0, $data.Length)
}
finally {
    $plain = $null
}
Write-Output 'Token gespeichert. Dieses Fenster kann geschlossen werden.'
