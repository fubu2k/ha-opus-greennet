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
   und kann nur von deinem Windows-Benutzer gelesen werden.

## Sichern

**2. Sichern** → **Jetzt sichern**. Die Datei landet in `Dokumente\OPUS-Sicherungen`.
Ist die Samba-Freigabe von Home Assistant erreichbar, trägt das Programm
`\\<HA-Adresse>\config` als Blueprint-Ordner selbst ein; dann werden auch
selbst geschriebene Blueprints mitgesichert.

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
spricht das Programm nicht. Die automatische Suche nutzt mDNS (UDP 5353); über
VLAN-Grenzen geht das nur mit mDNS-Reflektor, sonst die Adresse eintippen.
