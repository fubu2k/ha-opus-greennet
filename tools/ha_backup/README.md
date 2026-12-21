# Sicherung und Wiederherstellung rund um ein OPUS-Gateway

`ha_integration_backup.py` sichert alles, was Home Assistant um eine Integration
herum aufbaut, und spielt es später wieder ein. Gedacht ist es für den Fall,
dass ein Gateway gelöscht und neu hinzugefügt werden muss oder durch ein
anderes ersetzt wird. Beim Löschen eines Integrationseintrags räumt Home
Assistant nämlich auch alle Helfer mit ab, die auf dessen Entitäten aufsetzen
(zum Beispiel „Schalter als Licht“), und Automationen mit Gerätetriggern zeigen
danach ins Leere.

## Was gesichert wird

| Teil | Inhalt |
| --- | --- |
| Geräte | Name, eigener Name, Bereich, Labels, deaktiviert |
| Entitäten | Entity-ID, Name, Symbol, Bereich, Labels, Aliase, Kategorien, Geräteklasse, versteckt/deaktiviert, Entitäts-Optionen (z. B. Nachkommastellen, Einheit, Sprachassistent) |
| Helfer aus Einträgen | Schalter als X, Gruppen, Template-Helfer und andere UI-Helfer, die OPUS-Entitäten nutzen |
| Helfer aus Listen | `input_boolean`, `input_number`, `input_select`, `input_text`, `input_datetime`, `input_button`, Zähler, Timer, Zeitpläne, soweit sie in den gesicherten Automationen vorkommen |
| Automationen, Skripte, Szenen | alle über die Oberfläche gespeicherten, die OPUS-Geräte, OPUS-Entitäten oder die Helfer oben verwenden, dazu die Skripte und Szenen, die diese wiederum aufrufen |
| Struktur | Etagen, Bereiche, Labels, Kategorien |

Mit `--everything` landen alle UI-Automationen, -Skripte, -Szenen und -Helfer in
der Sicherung, auch die ohne OPUS-Bezug.

Nicht enthalten: Dashboards, Verlauf und Statistiken, in YAML definierte
Helfer (die stehen ja schon in der `configuration.yaml`), Zählerstände von
Verbrauchszählern und die Blueprints selbst. Fehlt ein Blueprint am Ziel, sagt
der Restore das und nennt die Quelle.

Die Sicherung enthält keine Zugangsdaten des Gateways. Sie enthält aber die
kompletten Automationen, also eventuell Namen, Telefonnummern oder
Benachrichtigungstexte. Bewahre sie entsprechend auf.

## Wie die Zuordnung funktioniert

OPUS-Entitäten haben eine `unique_id` der Form `<Gateway-ID>_<Geräte-EURID>_…`.
Das Skript ersetzt die Gateway-ID durch einen Platzhalter und ordnet beim
Restore über den Rest zu, also über EURID und Kanal. Deshalb passt eine
Sicherung auch, wenn

- das Gateway gelöscht und neu hinzugefügt wurde,
- ein Ersatz-Gateway mit denselben angelernten Geräten im Einsatz ist,
- Entitäten danach andere Entity-IDs bekommen haben (sie werden auf die alten
  zurück umbenannt, damit Automationen und Helfer wieder passen).

Interne Geräte- und Entitäts-IDs, die Home Assistant in Gerätetriggern,
-bedingungen und -aktionen speichert, werden auf die neuen umgeschrieben. Das
gilt auch für Automationen, die noch da sind, aber nach dem Neuanlegen auf
alte IDs zeigen.

Das Skript nutzt nur die offizielle API (WebSocket und REST). Es funktioniert
also mit jeder Home-Assistant-Installation, egal ob HAOS, Container oder Core,
und mit jedem OPUS-Gateway. Über `--integration` lässt es sich auch für andere
Integrationen verwenden; die Zuordnung ohne Gateway-Präfix greift dann, wenn
deren IDs genauso aufgebaut sind.

## Voraussetzungen

- Python 3.11 oder neuer mit `aiohttp` (`python -m pip install aiohttp`)
- ein langlebiges Zugriffstoken eines **Administrators** (Profil, Reiter
  Sicherheit, ganz unten). Ohne Admin-Rechte lassen sich Registries und Helfer
  nicht ändern. Lege dafür am besten einen eigenen Benutzer „Backup“ an und
  lösche das Token wieder, wenn du es nicht mehr brauchst.
- Netzwerk: TCP 8123 (bzw. 443 bei HTTPS) vom Rechner, auf dem das Skript läuft,
  zu Home Assistant. Liegen beide in verschiedenen VLANs, reicht in UniFi eine
  Regel „Client-Netz → HA-Adresse, TCP 8123, erlauben“ plus die übliche Regel
  für Established/Related zurück. Mehr braucht es nicht, das Skript spricht
  nicht mit dem Gateway.

## Zugangsdaten

Das Skript liest die Adresse aus `HA_URL` und das Token aus `HA_TOKEN`. Ist
`HA_TOKEN` nicht gesetzt, fragt es verdeckt danach. Für eigene Zertifikate bei
HTTPS gibt `HA_CA_FILE` (oder `--ca-file`) die Root-CA als PEM-Datei an; die
Zertifikatsprüfung bleibt dabei immer an.

Unter Windows bietet sich `Microsoft.PowerShell.SecretManagement` an. Einmalig:

```powershell
Install-Module Microsoft.PowerShell.SecretManagement, Microsoft.PowerShell.SecretStore -Scope CurrentUser
Register-SecretVault -Name HaVault -ModuleName Microsoft.PowerShell.SecretStore -DefaultVault
Set-Secret -Name HaBackupToken   # fragt das Token verdeckt ab
```

Danach erledigt `Invoke-HaIntegrationBackup.ps1` den Rest und setzt das Token
nur für den einen Python-Aufruf.

## Benutzung

### Sichern

```powershell
.\Invoke-HaIntegrationBackup.ps1 -HaUrl http://homeassistant.local:8123 -Arguments backup
```

oder direkt:

```bash
export HA_URL=http://homeassistant.local:8123
python ha_integration_backup.py backup                      # alle OPUS-Gateways
python ha_integration_backup.py backup --gateway "OPUS EAG" # nur eins (Titel oder Eintrags-ID)
python ha_integration_backup.py backup -o vor-umbau.json
```

Die Datei heißt ohne `-o` zum Beispiel
`ha-backup-opus_greennet-20261221-013000.json`.

### Zurückspielen

1. Gateway in Home Assistant hinzufügen und warten, bis die Geräte da sind.
2. Trockenlauf, ändert nichts und zeigt jeden geplanten Schritt:

   ```bash
   python ha_integration_backup.py restore ha-backup-….json
   ```

3. Passt die Liste, ausführen:

   ```bash
   python ha_integration_backup.py restore ha-backup-….json --apply
   ```

Weitere Schalter:

| Schalter | Wirkung |
| --- | --- |
| `--overwrite` | vorhandene Automationen, Skripte, Szenen und `input_*` auf den Stand der Sicherung setzen. Ohne den Schalter bleiben sie, wie sie sind, nur Bereich, Labels und Verweise werden angepasst |
| `--gateway NAME` | nur auf dieses Gateway zuordnen, wenn mehrere da sind |
| `--only structure\|integration\|helpers\|configs` | nur diese Teile einspielen (mehrfach möglich) |

Der Restore kann beliebig oft laufen. Was schon stimmt, wird übersprungen; beim
zweiten Lauf steht in der Zusammenfassung „Nichts zu tun“.

Am Ende listet das Skript alles, was es nicht selbst lösen konnte, etwa
Geräte, die am neuen Gateway nicht angelernt sind, belegte Entity-IDs oder
fehlende Blueprints.

## Reihenfolge beim Restore

1. Etagen, Labels, Kategorien, Bereiche (nur fehlende werden angelegt, Abgleich
   über ID, dann über Namen)
2. OPUS-Geräte und -Entitäten: zuordnen, Entity-IDs zurückbenennen, Einstellungen
   übernehmen
3. `input_*` und ähnliche Helfer anlegen
4. Helfer aus Einträgen anlegen (Schalter als X zuerst, Gruppen und Templates,
   sobald alles da ist, worauf sie aufbauen), danach Entity-ID, Name, Bereich usw.
5. Skripte, Szenen, Automationen anlegen und Verweise auf alte IDs reparieren

## Grenzen

- Helfer aus Einträgen werden über ihren Einrichtungsdialog neu angelegt. Dafür
  liest die Sicherung deren Einstellungen aus dem Optionsdialog. Bei Schalter
  als X, Gruppen und Template-Helfern ist das getestet. Exotische Helfer, deren
  Optionsdialog mit einem Menü beginnt, meldet das Skript als „von Hand anlegen“.
- Bekommt ein Bereich am Ziel eine andere ID (zum Beispiel, weil er umbenannt
  wurde), schreibt das Skript `area_id` in Automationen um. Templates mit
  `area_entities('…')` prüft es nicht, darauf weist es hin.
- `hidden_by`/`disabled_by` setzt das Skript nur, wenn sie vom Benutzer stammen.
  Was eine Integration selbst versteckt (z. B. der Quellschalter bei Schalter
  als X), regelt die Integration.
