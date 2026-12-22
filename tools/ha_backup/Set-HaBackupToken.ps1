<#
.SYNOPSIS
    Speichert das Home-Assistant-Token verschlüsselt (DPAPI, nur dieser Windows-Benutzer).
.DESCRIPTION
    Fragt das langlebige Zugriffstoken verdeckt ab und legt es mit DPAPI verschlüsselt unter
    %LOCALAPPDATA%\OpusHaBackup\token.dat ab. Dieselbe Datei nutzt die Oberfläche OpusHaBackup.
    Die Oberfläche schickt das Token nur an die gespeicherte Adresse.
.PARAMETER HaUrl
    Adresse von Home Assistant. Beim ersten Mal nötig, danach nur zum Ändern.
#>
[CmdletBinding()]
param(
    [Parameter()]
    [ValidatePattern('^https?://')]
    [string]$HaUrl
)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Security
$folder = Join-Path -Path $env:LOCALAPPDATA -ChildPath 'OpusHaBackup'
New-Item -ItemType Directory -Path $folder -Force | Out-Null
$tokenPath = Join-Path -Path $folder -ChildPath 'token.dat'
$settingsPath = Join-Path -Path $folder -ChildPath 'settings.json'

function Read-SavedSetting {
    [CmdletBinding()]
    [OutputType([System.Collections.Specialized.OrderedDictionary])]
    param([Parameter(Mandatory = $true)][string]$Path)

    $saved = [ordered]@{}
    if (Test-Path -LiteralPath $Path) {
        try {
            $content = Get-Content -LiteralPath $Path -Raw -Encoding utf8 -ErrorAction Stop | ConvertFrom-Json -ErrorAction Stop
        }
        catch {
            throw "$Path ist nicht lesbar. Bitte die Adresse in der Oberfläche neu speichern oder die Datei löschen. ($($_.Exception.Message))"
        }
        foreach ($property in $content.PSObject.Properties) {
            $saved[$property.Name] = $property.Value
        }
    }
    $saved
}

$savedUrl = (Read-SavedSetting -Path $settingsPath)['HaUrl']
$targetUrl = if ($HaUrl) { $HaUrl } else { $savedUrl }
if ([string]::IsNullOrWhiteSpace($targetUrl)) {
    throw 'Es ist noch keine Adresse gespeichert. Bitte -HaUrl angeben, z. B. -HaUrl http://homeassistant.local:8123'
}
# "http://homeassistant.local:8123@anderer-host" sieht nur vertraut aus und führt zu anderer-host.
$parsedUrl = $null
if (-not [uri]::TryCreate($targetUrl, [System.UriKind]::Absolute, [ref]$parsedUrl) -or $parsedUrl.UserInfo) {
    throw 'Die Adresse ist ungültig oder enthält einen Benutzernamen. Bitte -HaUrl ohne Benutzernamen angeben.'
}
Write-Information -MessageData "Das Token gilt für $targetUrl" -InformationAction Continue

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
    # Neu lesen: Während der Eingabe kann die Oberfläche eine andere Adresse gespeichert haben.
    $settings = Read-SavedSetting -Path $settingsPath
    if ($settings['HaUrl'] -ne $savedUrl) {
        throw 'Die gespeicherte Adresse hat sich während der Eingabe geändert. Es wurde nichts gespeichert, bitte neu starten.'
    }
    if ($targetUrl -ne $savedUrl) {
        $settings['HaUrl'] = $targetUrl
        # Erst das alte Token weg: Bricht es danach ab, passt nie ein Token zur falschen Adresse.
        if (Test-Path -LiteralPath $tokenPath) {
            Remove-Item -LiteralPath $tokenPath
        }
        # Übrige Einstellungen der Oberfläche (Zertifikat, Ordner) bleiben erhalten.
        Set-Content -LiteralPath $settingsPath -Value ($settings | ConvertTo-Json) -Encoding utf8
    }
    [System.IO.File]::WriteAllBytes($tokenPath, $protected)
    [Array]::Clear($data, 0, $data.Length)
}
finally {
    $plain = $null
}
Write-Output 'Token gespeichert. Dieses Fenster kann geschlossen werden.'
