# OPUS Home Assistant Sicherung – Bedienung

Das Programm `OpusHaBackup.exe` braucht keine Installation und kein Python.
Den Ordner mit `OpusHaBackup.exe` und dem Unterordner `engine` zusammen lassen.

## Einmalig einrichten

1. In Home Assistant: Profil → Sicherheit → *Langlebige Zugriffstoken* → *Token erstellen*
   (der Benutzer muss Administrator sein). Token kopieren.
2. Im Programm unter **1. Verbindung** steht die Adresse meist schon drin: Das
   Programm sucht Home Assistant beim ersten Start im Netz (Lupe neben dem Feld
   sucht erneut, bei mehreren Treffern wählst du einen aus). Sonst von Hand
   eintragen, z. B. `http://192.168.1.10:8123`. Token einfügen und
   **Speichern und testen** klicken. Danach zeigt das Programm das OPUS-Gateway
   mit seiner Adresse an. Das Token wird mit Windows-DPAPI verschlüsselt
   und kann nur von deinem Windows-Benutzer gelesen werden. Es gilt nur für
   diese Adresse: Änderst du sie später, fragt das Programm neu nach dem Token.

## Sichern

**2. Sichern** → **Jetzt sichern**. Die Datei landet in `Dokumente\OPUS-Sicherungen`.
Sollen auch selbst geschriebene Blueprints mitgesichert werden, trage die
Samba-Freigabe von Home Assistant als Blueprint-Ordner ein:
`\\<HA-Adresse>\config`. Das Programm sucht sie nicht selbst, weil Windows sich
beim Öffnen einer Freigabe automatisch mit deinem Benutzer dort anmeldet.

### Gateway direkt sichern

Unter **2. Sichern** → **Gateway direkt sichern** liest das Programm das
Gateway selbst aus: Geräte mit Namen, Räumen, Schlüsseln, gespeicherten
Parametern und Linktabellen. Am Gateway ändert es nichts. Adresse, Benutzer und
Passwort des Gateways eintragen (das Passwort wird DPAPI-verschlüsselt
gespeichert), dann **Gateway sichern**. Mit dem Haken *per Funk* fragt es
zusätzlich jeden Aktor einzeln ab; das dauert einige Minuten. Die Datei
`opus-gateway-….ogwb` ist für deinen Windows-Benutzer verschlüsselt.
Zurückspielen kann das Programm sie noch nicht.

## Wiederherstellen

1. Gateway in Home Assistant neu hinzufügen und warten, bis die Geräte da sind.
   Fehlt es noch, zeigt das Programm unter **1. Verbindung** **Gateway in HA
   hinzufügen**: Das öffnet Home Assistant an der richtigen Stelle und legt die
   gefundene Gateway-Adresse in die Zwischenablage. Das Passwort des Gateways
   gibst du dort selbst ein.
2. **3. Wiederherstellen** → Sicherungsdatei wählen → **1. Prüfen**. Das zeigt nur,
   was passieren würde, und ändert nichts.
3. Passt die Liste: **2. Wiederherstellen**. Vorher ein HA-Backup anlegen.

## Vergleichen

**Sicherung mit jetzt vergleichen** zeigt, was sich seit der Sicherung geändert
hat: neue, fehlende und geänderte Geräte, Entitäten, Helfer, Automationen,
Blueprints, Dashboards und Gateway-Einstellungen. Ändert nichts.

Netzwerk: Der PC braucht nur TCP 8123 (bzw. 443) zu Home Assistant, für die
Blueprint-Dateien zusätzlich SMB (TCP 445) zur Samba-Freigabe. Mit dem Gateway
spricht das Programm nur bei **Gateway direkt sichern** (TCP 8080, bei
WebUI 2026 TCP 443). Die automatische Suche nutzt mDNS (UDP 5353); über
VLAN-Grenzen geht das nur mit mDNS-Reflektor, sonst die Adresse eintippen.
