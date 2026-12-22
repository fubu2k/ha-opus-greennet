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
| Blueprints | die Blueprints, die gesicherte Automationen und Skripte nutzen (mit `--everything` alle). Inhalt kommt exakt aus dem HA-Ordner `config` (`--config-dir`, z. B. Samba-Freigabe `\\homeassistant\config`) oder, ohne Ordner, über die Quell-Adresse, von der der Blueprint importiert wurde |
| Dashboards | alle Dashboards (auch die Übersicht), die mindestens eine gesicherte Entität zeigen, mit Titel, Symbol, Seitenleiste und Admin-Schalter |
| Gateway | Titel, Adresse und Port, Optionen des Eintrags (z. B. Schreibzugriff), „neue Entitäten aktivieren“ und „Polling“ |
| Struktur | Etagen, Bereiche, Labels und Kategorien selbst (Name, Symbol, Farbe, Etage), nicht nur ihre Zuordnung. Ein frisches HA bekommt sie also komplett |

Mit `--skip helpers`, `--skip configs` oder `--skip dashboards` lässt du Teile weg
(mehrfach möglich). Geräte, Entitäten und die Struktur sind immer dabei.

Mit `--everything` landen alle UI-Automationen, -Skripte, -Szenen und -Helfer in
der Sicherung, auch die ohne OPUS-Bezug.

Nicht enthalten: Verlauf und Statistiken, in YAML definierte
Helfer (die stehen ja schon in der `configuration.yaml`), Zählerstände von
Verbrauchszählern. Selbst geschriebene Blueprints ohne Quell-Adresse landen nur
mit `--config-dir` in der Sicherung; sonst meldet der Restore sie als „von Hand“.

Die Sicherung enthält keine Zugangsdaten des Gateways. Adresse und Port liest
das Skript aus dem Dialog „Neu konfigurieren“ des Eintrags, das dort vorbelegte
Passwort verwirft es sofort. Sie enthält aber die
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
- Optional für die automatische Suche im Windows-Programm: mDNS (UDP 5353 an
  224.0.0.251). Das bleibt im eigenen Netz; über VLAN-Grenzen hinweg nur mit
  eingeschaltetem mDNS-Reflektor in UniFi (Einstellungen → Netzwerke → mDNS
  für beide Netze). Ohne ihn trägt man die Adresse von Hand ein.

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
| `--overwrite` | vorhandene Automationen, Skripte, Szenen, Blueprints und Helfer auf den Stand der Sicherung setzen (Blueprints nur mit `--config-dir`; das Kommandozeilen-Tool vergleicht den Text, ein Blueprint mit Kommentaren kann deshalb bei jedem Lauf wieder als geändert erscheinen). Ohne den Schalter bleiben sie, wie sie sind, nur Bereich, Labels und Verweise werden angepasst |
| `--gateway NAME` | nur auf dieses Gateway zuordnen, wenn mehrere da sind |
| `--only structure\|integration\|helpers\|configs` | nur diese Teile einspielen (mehrfach möglich) |

Ist am Ziel noch kein OPUS-Eintrag da, nennt der Restore die Adresse, unter der
Home Assistant ein Gateway gefunden hat, sonst die aus der Sicherung. Das
Passwort des Gateways gibst du beim Hinzufügen in Home Assistant selbst ein.

Die Optionen des Gateways spielt der Restore zurück. Schreibzugriff auf die
Geräte schaltet er aber nie selbst ein: Den bestätigt man in Home Assistant
nach der Warnung, das Skript meldet ihn als „von Hand“.

Der Restore kann beliebig oft laufen. Was schon stimmt, wird übersprungen; beim
zweiten Lauf steht in der Zusammenfassung „Nichts zu tun“, oder „Automatisch
geändert wird nichts“, solange noch etwas von Hand offen ist. Ohne
`--overwrite` heißt es „Es fehlt nichts“, denn abweichende Inhalte vorhandener Automationen,
Skripte, Szenen und Helfer bleiben dann stehen.

Am Ende listet das Skript alles, was es nicht selbst lösen konnte, etwa
Geräte, die am neuen Gateway nicht angelernt sind, belegte Entity-IDs oder
fehlende Blueprints.

### Vergleichen

```bash
python ha_integration_backup.py compare ha-backup-….json --config-dir \\homeassistant\config
```

Liest den aktuellen Stand und zeigt, was sich seit der Sicherung geändert hat,
gegliedert nach Etagen, Bereichen, Labels, Gateway, Geräten, Entitäten,
Helfern, Automationen, Blueprints und Dashboards (`+` neu, `-` fehlt jetzt,
`~` geändert). Ändert nichts. Nach einem Gateway-Tausch zählen neue
Registry-IDs nicht als Änderung.

`python ha_integration_backup.py gateways` zeigt die eingerichteten Gateways
mit Adresse und die, die Home Assistant im Netz gefunden, aber noch nicht
eingerichtet hat.

### Gateway direkt sichern

Löscht man ein Gerät auf dem Gateway, sind dort Name, Raum, Profil, Schlüssel,
gespeicherte Parameter und Linktabellen weg. Eine HA-Sicherung holt das nicht
zurück. `gateway_backup.py` liest das Gateway deshalb selbst aus, nur mit
`GET`, und ändert dort nichts:

```powershell
$env:GW_URL  = 'http://192.168.1.20:8080'   # WebUI 2026: https://… plus GW_FINGERPRINT
$env:GW_USER = 'admin'                       # Passwort wird unsichtbar abgefragt
python ha_integration_backup.py gateway backup            # nur Gateway-Cache, drei Abfragen
python ha_integration_backup.py gateway backup --radio    # zusätzlich jeder Aktor per Funk
python ha_integration_backup.py gateway show opus-gateway-….ogwb
```

Gesichert werden Systeminformationen, die Geräteliste (Namen, Räume, EEPs,
Schlüssel, gespeicherte Parameter, bekannte Linktabellen) und die letzten
Zustände. Mit `--radio` fragt das Skript jeden Aktor einzeln per Funk nach
Parametern, vollständigen Linktabellen und Repeater-Einstellung und liest die
Kalender von Heizzonen. Jede Anfrage geht genau einmal raus; was fehlschlägt,
steht in der Datei unter `errors` (Exit-Code 3).

Die Datei enthält Geräteschlüssel. Unter Windows wird sie mit DPAPI für den
angemeldeten Benutzer verschlüsselt (nur er kann sie lesen, nur auf diesem PC).
Anderswo verweigert das Skript das Speichern, außer mit `--unencrypted`.
`show` gibt eine Zusammenfassung aus, `show --json` den Inhalt mit maskierten
Schlüsseln.

Zurückspielen gibt es noch nicht. Die Gateway-API kann kein Gerät anlegen: Ein
gelöschtes Gerät muss erst wieder angelernt werden. Danach ließen sich Name,
Parameter und Linktabellen über die API setzen, Raum und Kalender nicht.

Netzwerk: Der PC braucht TCP 8080 zum Gateway (WebUI 2026: TCP 443). Bei 8080
ist das unverschlüsseltes HTTP mit Basic-Auth. Liegen PC und Gateway in
verschiedenen VLANs, reicht eine Regel PC → Gateway TCP 8080 plus
Established/Related, keine Freigabe in die Gegenrichtung.

## Reihenfolge beim Restore

1. Etagen, Labels, Kategorien, Bereiche (nur fehlende werden angelegt, Abgleich
   über ID, dann über Namen)
2. OPUS-Geräte und -Entitäten: zuordnen, Entity-IDs zurückbenennen, Einstellungen
   übernehmen, Titel und Optionen des Gateways
3. `input_*` und ähnliche Helfer anlegen
4. Helfer aus Einträgen anlegen (Schalter als X zuerst, Gruppen und Templates,
   sobald alles da ist, worauf sie aufbauen), danach Entity-ID, Name, Bereich usw.
5. Blueprints, dann Skripte, Szenen, Automationen anlegen und Verweise auf
   alte IDs reparieren
6. Dashboards anlegen bzw. ihre Verweise reparieren (mit `--overwrite` auf den
   Stand der Sicherung setzen)

## Grenzen

- Helfer aus Einträgen werden über ihren Einrichtungsdialog neu angelegt. Dafür
  liest die Sicherung deren Einstellungen aus dem Optionsdialog. Bei Schalter
  als X, Gruppen und Template-Helfern ist das getestet. Exotische Helfer, deren
  Optionsdialog mit einem Menü beginnt, meldet das Skript als „von Hand anlegen“.
  Führt Home Assistant die Integration nicht als Helfer oder fehlt sie, wird der
  Eintrag übersprungen; das meldet schon der Trockenlauf.
- Bekommt ein Bereich am Ziel eine andere ID (zum Beispiel, weil er umbenannt
  wurde), schreibt das Skript `area_id` in Automationen um. Templates mit
  `area_entities('…')` prüft es nicht, darauf weist es hin.
- Deaktiviert und versteckt: Was in der Sicherung an war, schaltet der Restore
  wieder an, auch wenn die Integration es von sich aus deaktiviert hat (z. B.
  Diagnose-Entitäten). Was der Benutzer abgeschaltet hatte, schaltet er wieder
  ab. Was eine Integration selbst versteckt (z. B. der Quellschalter bei
  Schalter als X), regelt die Integration.
- Dashboards im YAML-Modus werden gesichert, aber nicht zurückgeschrieben.

## Windows-Programm mit Oberfläche

Für alle, die keine Kommandozeile wollen, gibt es `OpusHaBackup.exe` (Ordner
`gui/`). Es braucht beim Nutzer weder Python noch .NET: beides steckt in den
beiden EXE-Dateien. Bedienung: [gui/BEDIENUNG.md](gui/BEDIENUNG.md).

Das Token speichert das Programm mit Windows-DPAPI verschlüsselt unter
`%LOCALAPPDATA%\OpusHaBackup\token.dat`, lesbar nur für den angemeldeten
Windows-Benutzer. An die Engine geht es als Umgebungsvariable, nie als
Kommandozeilen-Argument.

### Wie aus dem Code die .exe wird

Die EXE-Dateien liegen bewusst nicht im Repository. Es gibt zwei Wege:

1. **Automatisch über GitHub Actions.** Bei jedem Push, der `tools/ha_backup/`
   ändert, baut der Workflow „Backup program (Windows)“ das Programm auf einem
   Windows-Rechner von GitHub. Unter *Actions → Lauf auswählen → Artifacts →
   OpusHaBackup* liegt es als ZIP zum Download (14 Tage). Über
   *Run workflow* lässt er sich auch von Hand starten.
2. **Lokal auf einem Windows-PC** mit .NET SDK 8+ und Python 3.11+:

   ```powershell
   cd tools\ha_backup\gui
   .\Build-OpusHaBackup.ps1
   ```

   Das Skript baut zuerst mit PyInstaller die Engine
   `ha_integration_backup.exe` aus `ha_integration_backup.py`, dann mit
   `dotnet publish` die Oberfläche als eigenständige `OpusHaBackup.exe`, und
   packt beides in `OpusHaBackup.zip`. Ergebnis in `gui\dist\`.
