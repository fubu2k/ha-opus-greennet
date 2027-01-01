"""German texts of the backup page; the English ones are in the code."""

# ruff: noqa: E501
from __future__ import annotations

GERMAN: dict[str, str] = {
    "Enter the password of the backup.": "Gib das Passwort der Sicherung ein.",
    "The file is damaged.": "Die Datei ist beschädigt.",
    "The file is damaged or was changed. It cannot be opened any more.": "Die Datei ist beschädigt oder wurde verändert. Sie lässt sich nicht mehr öffnen.",
    "The backup was damaged while it was written, so it was not kept. Please check the disk of Home Assistant.": "Die Sicherung wurde beim Schreiben beschädigt und deshalb nicht behalten. Bitte prüfe den Speicher von Home Assistant.",
    "Read back from the disk and checked: the content is undamaged.": "Von der Platte zurückgelesen und geprüft: Der Inhalt ist unbeschädigt.",
    "Not checked: whether your password opens it. That needs the password.": "Nicht geprüft: ob dein Passwort sie öffnet. Dafür braucht es das Passwort.",
    "Automatic backup, because the last one is damaged.": "Automatische Sicherung, weil die letzte beschädigt ist.",
    "{file} is damaged here and is not copied.": "{file} ist hier beschädigt und wird nicht kopiert.",
    "The backup is already here.": "Die Sicherung ist schon hier.",
    "The backup cannot be stored.": "Die Sicherung lässt sich nicht speichern.",
    "Home Assistant does not tell which network storages there are.": "Home Assistant nennt die Netzwerkspeicher gerade nicht.",
    "Unknown network storage.": "Unbekannter Netzwerkspeicher.",
    "The network storage is not connected.": "Der Netzwerkspeicher ist nicht verbunden.",
    "Home Assistant could not connect it. Check that the storage is switched on, and its address, user and password under Settings > System > Storage.": "Home Assistant konnte ihn nicht verbinden. Prüfe, ob der Speicher eingeschaltet ist und ob Adresse, Benutzer und Passwort unter Einstellungen > System > Speicher stimmen.",
    "Home Assistant reported it as not connected. Look at it under Settings > System > Storage.": "Home Assistant hat ihn als nicht verbunden gemeldet. Sieh unter Einstellungen > System > Speicher nach.",
    "Home Assistant was just connecting it.": "Home Assistant war gerade dabei, ihn zu verbinden.",
    "Home Assistant itself reported it as connected.": "Home Assistant selbst hat ihn als verbunden gemeldet.",
    "The network storage cannot be used: {reason}": "Der Netzwerkspeicher lässt sich nicht nutzen: {reason}",
    "The network storage refuses access to {file}: {reason}": "Der Netzwerkspeicher verweigert den Zugriff auf {file}: {reason}",
    "The network storage does not answer.": "Der Netzwerkspeicher antwortet nicht.",
    "On the network storage there is another file with the name {file}. It was left alone.": "Auf dem Netzwerkspeicher liegt eine andere Datei mit dem Namen {file}. Sie wurde nicht angefasst.",
    "The backup is no longer on the network storage.": "Die Sicherung liegt nicht mehr auf dem Netzwerkspeicher.",
    "The copy was changed on the network storage.": "Die Kopie wurde auf dem Netzwerkspeicher verändert.",
    "The copy on the network storage is damaged. It was removed.": "Die Kopie auf dem Netzwerkspeicher ist beschädigt. Sie wurde entfernt.",
    "The network storage {name} is not set up any more, or not as a writable share.": "Der Netzwerkspeicher {name} ist nicht mehr eingerichtet, oder nicht als beschreibbare Freigabe.",
    "No network storage is chosen.": "Es ist kein Netzwerkspeicher ausgewählt.",
    "{file} is not encrypted and is not copied.": "{file} ist nicht verschlüsselt und wird nicht kopiert.",
    "OPUS backups not copied": "OPUS-Sicherungen nicht kopiert",
    "The copy on the network storage {name} is not complete. The backup page tells why.\n\nNothing was changed in your backups in Home Assistant. The copy is made up for on its own once the storage works again.": "Die Kopie auf dem Netzwerkspeicher {name} ist nicht vollständig. Auf der Seite „Sicherung“ steht, woran es liegt.\n\nAn deinen Sicherungen in Home Assistant wurde nichts geändert. Die Kopie wird von selbst nachgeholt, sobald der Speicher wieder geht.",
    "Between 4 and 5 o'clock the gateway restarts and reads its actuators. Choose another time, best after 5 o'clock.": "Zwischen 4 und 5 Uhr startet das Gateway neu und liest seine Geräte ein. Nimm eine andere Zeit, am besten nach 5 Uhr.",
    "new on the gateway": "neu am Gateway",
    "not on the gateway any more": "nicht mehr am Gateway",
    "now called “{name}”": "heißt jetzt „{name}“",
    "changed: {names}": "geändert: {names}",
    "Something else was changed meanwhile. Please look again.": "Inzwischen hat sich noch etwas geändert. Bitte sieh noch einmal nach.",
    "OPUS: unexpected changes on the gateway": "OPUS: unerwartete Änderungen am Gateway",
    "and {number} more devices": "und {number} weitere Geräte",
    "This differs from the state you confirmed last:": "Das weicht von dem Stand ab, den du zuletzt bestätigt hast:",
    "Confirm it if you wanted it: [Opus GreenNet Bridge]({page})": "Wenn das so gewollt ist, bestätige es: [Opus GreenNet Bridge]({page})",
    "Something else ran while the gateway was read, so nothing was saved.": (
        "Während des Lesens lief noch etwas anderes, deshalb wurde nichts gespeichert."
    ),
    "The gateway lists no devices.": "Das Gateway nennt keine Geräte.",
    "Automatic backup: there is none yet to compare with.": "Automatische Sicherung: Es gibt noch keine zum Vergleichen.",
    "Automatic backup, because something was changed:": "Automatische Sicherung, weil sich etwas geändert hat:",
    "Automatic backup, because the last one was incomplete or the clock was wrong when it was made.": "Automatische Sicherung, weil die letzte unvollständig war oder die Uhr dabei falsch ging.",
    "  Firmware of the gateway: {old}, now {new}": "  Firmware des Gateways: {old}, jetzt {new}",
    "  New: {names}": "  Neu: {names}",
    "  Removed: {names}": "  Entfernt: {names}",
    "  Changed: {names}": "  Geändert: {names}",
    "Old automatic backup removed: {name}": "Alte automatische Sicherung gelöscht: {name}",
    "The file is too large.": "Die Datei ist zu groß.",
    "The password needs at least {min_password_length} characters.": "Das Passwort braucht mindestens {min_password_length} Zeichen.",
    "This is not an encrypted gateway backup.": "Das ist keine verschlüsselte Gateway-Sicherung.",
    "Wrong password, or the backup is damaged or not genuine.": "Falsches Passwort, oder die Sicherung ist beschädigt oder nicht echt.",
    "Set a password for your gateway backups first.": "Leg zuerst ein Passwort für deine Gateway-Sicherungen fest.",
    "A password is already set. Change it instead.": "Es ist schon ein Passwort festgelegt. Ändere es stattdessen.",
    "The current password is wrong.": "Das aktuelle Passwort ist falsch.",
    (
        "The key for gateway backups cannot be read. Set a new password. "
        "Backups made before keep the old one."
    ): (
        "Der Schlüssel für Gateway-Sicherungen ist nicht lesbar. Lege ein neues "
        "Passwort fest. Frühere Sicherungen behalten das alte."
    ),
    "This backup holds only what was changed.": "Diese Sicherung enthält nur, was geändert wurde.",
    "This backup holds only the devices that were written to.": "Diese Sicherung enthält nur die Geräte, an die geschrieben wurde.",
    "Please check again first.": "Bitte prüf zuerst noch einmal.",
    "The password could not be stored completely. Nothing is lost: try again with the same passwords.": "Das Passwort ließ sich nicht vollständig speichern. Verloren ist nichts: Versuch es mit denselben Passwörtern noch einmal.",
    "The file is not valid JSON.": "Die Datei ist kein gültiges JSON.",
    "The file is not an OPUS backup.": "Die Datei ist keine OPUS-Sicherung.",
    "The backup comes from a newer version.": "Die Sicherung stammt von einer neueren Version.",
    "The backup belongs to another integration.": "Die Sicherung gehört zu einer anderen Integration.",
    "The backup is incomplete ({key}).": "Die Sicherung ist unvollständig ({key}).",
    "The backup is damaged (categories).": "Die Sicherung ist beschädigt (categories).",
    "The backup is damaged (configs).": "Die Sicherung ist beschädigt (configs).",
    "The backup is damaged (blueprints).": "Die Sicherung ist beschädigt (blueprints).",
    "Damaged templates that are left out: {count}": "Beschädigte Vorlagen, die wegbleiben: {count}",
    "The backup is damaged (storage_helpers).": "Die Sicherung ist beschädigt (storage_helpers).",
    "The content is not a gateway backup.": "Der Inhalt ist keine Gateway-Sicherung.",
    "The backup holds more values than can be read.": "Die Sicherung enthält mehr Werte, als gelesen werden können.",
    "The backup holds more than {count} entries of one kind ({key}).": "Die Sicherung enthält mehr als {count} Einträge einer Art ({key}).",
    "The backup holds a name that is too long ({key}).": "Die Sicherung enthält einen zu langen Namen ({key}).",
    "The backup holds more than {count} links for one device. No device can have that many.": "Die Sicherung enthält mehr als {count} Verknüpfungen für ein Gerät. So viele kann kein Gerät haben.",
    "The log is too long. What came after this is missing.": "Das Protokoll ist zu lang. Was danach kam, fehlt.",
    "Further notes from the backup: {count}": "Weitere Hinweise aus der Sicherung: {count}",
    "{name} (according to the backup)": "{name} (laut Sicherung)",
    "Neither the gateway nor Home Assistant knows these buttons or sensors: {names}. Once linked, they control this device directly by radio. Only go on if you know them.": "Weder das Gateway noch Home Assistant kennt diese Taster oder Sensoren: {names}. Sind sie verknüpft, steuern sie dieses Gerät direkt per Funk. Mach nur weiter, wenn du sie kennst.",
    "{file} has another password on the network storage than here. It was left alone. If the password here is the right one, delete the file there: it is then copied again.": "{file} hat auf dem Netzwerkspeicher ein anderes Passwort als hier. Die Datei wurde in Ruhe gelassen. Wenn das Passwort hier das richtige ist, lösch sie dort: Dann wird sie neu kopiert.",
    "{file} is another one than its copy, but its locked key is not the one that is stored here. The copy was left alone.": "{file} ist eine andere Datei als ihre Kopie, aber ihr verschlossener Schlüssel ist nicht der, der hier gespeichert ist. Die Kopie wurde in Ruhe gelassen.",
    "The gateway still lists links that the device itself does not have: {names}. They are not written.": "Das Gateway führt noch Verknüpfungen, die das Gerät selbst nicht hat: {names}. Sie werden nicht geschrieben.",
    "{file} is another one than its copy, but the key for backups cannot be read. The copy was left alone.": "{file} ist eine andere Datei als ihre Kopie, aber der Schlüssel für Sicherungen ist nicht lesbar. Die Kopie wurde in Ruhe gelassen.",
    "The gateway backup is damaged.": "Die Gateway-Sicherung ist beschädigt.",
    "Unknown backup.": "Unbekannte Sicherung.",
    "The backup cannot be read.": "Die Sicherung ist nicht lesbar.",
    "The backup is too large to be stored.": "Die Sicherung ist zu groß zum Speichern.",
    "The present state could not be saved, so nothing was changed: {err}": "Der jetzige Stand ließ sich nicht sichern, darum wurde nichts geändert: {err}",
    "The present state is saved, so this can be undone.": "Der jetzige Stand ist gesichert, das lässt sich also rückgängig machen.",
    "The present state is saved.": "Der jetzige Stand ist gesichert.",
    "What the restore has changed could not be determined.": "Was das Zurückspielen geändert hat, ließ sich nicht feststellen.",
    "The backup from before writing also holds what was not written in the end.": "Die Sicherung von vor dem Schreiben enthält auch, was am Ende nicht geschrieben wurde.",
    "{name} cannot be read and was left alone.": "{name} lässt sich nicht lesen und blieb unverändert.",
    "The options of '{title}' could not be read before. An undo does not set them back.": "Die Optionen von „{title}“ ließen sich vorher nicht lesen. Rückgängig machen setzt sie nicht zurück.",
    "Kept out of 'Find an actuator' since the restore: {names}. Allow them again by hand if you want that.": "Seit dem Zurückspielen von „Gerät finden“ ausgeschlossen: {names}. Bei Bedarf von Hand wieder zulassen.",
    "The gateway was called '{title}' before. Please rename it by hand.": "Das Gateway hieß vorher „{title}“. Bitte von Hand umbenennen.",
    "{name} was switched off before. Please do it by hand.": "{name} war vorher ausgeschaltet. Bitte von Hand ausschalten.",
    "{name} was hidden before. Please do it by hand.": "{name} war vorher versteckt. Bitte von Hand verstecken.",
    "{describe_link}: remove": "{describe_link} entfernen",
    "{describe_link} was changed since it was added, please remove it by hand.": "{describe_link} wurde seit dem Ergänzen geändert, bitte von Hand entfernen.",
    "{describe_link}: please remove it by hand, for example with the OPUS ConfigTool. Until then this link keeps working. The list would be empty without it, and the page writes no empty list because some actuators may answer wrongly after that.": "{describe_link} bitte von Hand entfernen, zum Beispiel mit dem OPUS ConfigTool. Bis dahin wirkt diese Verknüpfung weiter. Ohne diesen Eintrag wäre die Liste leer, und eine leere Liste schreibt die Seite nicht, weil manche Geräte danach falsch antworten könnten.",
    "The device had no name before. The page cannot remove one, please do it by hand.": "Das Gerät hatte vorher keinen Namen. Die Seite kann keinen entfernen, bitte von Hand machen.",
    "{name} is now {new}, before it was {old}. The page did not write this, please check by hand.": "{name} ist jetzt {new}, vorher war es {old}. Das hat die Seite nicht geschrieben, bitte von Hand prüfen.",
    " (not the value that was written back)": " (nicht der zurückgespielte Wert)",
    "The backup no longer exists.": "Die Sicherung gibt es nicht mehr.",
    "The travel time of these blinds may still be too long from measuring, and the backup keeps it that way: {names}. Put the earlier values back under Calibrate a blind, then make a new backup.": "Die Fahrzeit dieser Jalousien ist vom Einmessen vielleicht noch zu lang, und so steht sie auch in der Sicherung: {names}. Setze die früheren Werte unter „Jalousie einmessen“ zurück und mach dann eine neue Sicherung.",
    "The travel time of this blind may still be too long from measuring. Put the earlier values back under Calibrate a blind first.": "Die Fahrzeit dieser Jalousie ist vom Einmessen vielleicht noch zu lang. Setze zuerst die früheren Werte unter „Jalousie einmessen“ zurück.",
    "A repeater is being tested. This backup can hold the mode the test has set and not the one from before.": "Gerade wird ein Repeater getestet. In dieser Sicherung kann die Einstellung des Tests stehen und nicht die von vorher.",
    "A blind is being measured. Finish or cancel that first.": "Gerade wird eine Jalousie eingemessen. Beende das zuerst oder brich es ab.",
    "Something is already running. Wait until it has finished.": "Es läuft schon ein Vorgang. Warte, bis er fertig ist.",
    "The gateway does not answer.": "Das Gateway antwortet nicht.",
    "The gateway refused the login.": "Das Gateway hat die Anmeldung abgelehnt.",
    "The gateway user is not allowed to do this.": "Der Gateway-Benutzer darf das nicht.",
    "The gateway is still starting. Please try again in a minute.": "Das Gateway startet noch. Bitte in einer Minute noch einmal versuchen.",
    "The login at the gateway has expired. Please try again.": "Die Anmeldung am Gateway ist abgelaufen. Bitte noch einmal versuchen.",
    "The gateway refuses logins for the moment. Please try again in a few minutes.": "Das Gateway lässt gerade keine Anmeldung zu. Bitte in ein paar Minuten noch einmal versuchen.",
    "The certificate of the gateway is not the one that was confirmed. Please check the gateway under Settings > Devices & services.": "Das Zertifikat des Gateways ist nicht das bestätigte. Bitte das Gateway unter Einstellungen > Geräte & Dienste prüfen.",
    "The gateway answered with an error: {text}": "Das Gateway hat mit einem Fehler geantwortet: {text}",
    "The answer holds no data.": "Die Antwort enthält keine Daten.",
    "Unexpected error, see the Home Assistant log for details.": "Unerwarteter Fehler, Details stehen im Protokoll.",
    "The job was cancelled.": "Der Vorgang wurde abgebrochen.",
    "No OPUS gateway is set up, there is nothing to back up.": "Es ist kein OPUS-Gateway eingerichtet, es gibt nichts zu sichern.",
    "Note: {line}": "Hinweis: {line}",
    "No OPUS gateway is set up.": "Es ist kein OPUS-Gateway eingerichtet.",
    "Please check first, then restore.": "Bitte zuerst prüfen, dann zurückspielen.",
    (
        "This version of Home Assistant does not fit: {commands} is "
        "missing. Nothing was written. Update the integration."
    ): "Diese Version von Home Assistant passt nicht: {commands} fehlt. Es wurde nichts geschrieben. Aktualisiere die Integration.",
    "The gateway is not connected. Add it again first.": "Das Gateway ist nicht verbunden. Füge es zuerst wieder hinzu.",
    "The backup was changed since the check. Please check again.": "Die Sicherung wurde seit dem Prüfen geändert. Bitte neu prüfen.",
    (
        "Home Assistant has changed since the check. Nothing was written, please "
        "check again."
    ): (
        "Home Assistant hat sich seit dem Prüfen geändert. Es wurde nichts "
        "geschrieben, bitte neu prüfen."
    ),
    (
        "The gateway was reloaded or removed in Home Assistant meanwhile. Please "
        "start again."
    ): (
        "Das Gateway wurde inzwischen in Home Assistant neu geladen oder entfernt. "
        "Bitte noch einmal starten."
    ),
    "The gateway is not connected.": "Das Gateway ist nicht verbunden.",
    "Select at least one device.": "Wähle mindestens ein Gerät aus.",
    "A selected device is not in the backup.": "Ein gewähltes Gerät steht nicht in der Sicherung.",
    "The gateway is still reading in this device. Wait about a minute, then "
    "check again. If it stays like this, learn it in once more.": "Das Gateway "
    "liest dieses Gerät noch ein. Warte etwa eine Minute und prüfe dann noch "
    "einmal. Bleibt es dabei, lerne es noch einmal an.",
    "The device profile is missing or invalid. Nothing is written.": "Das Geräteprofil fehlt oder ist ungültig. Es wird nichts geschrieben.",
    "Nothing is written to this device. Please check again.": "An dieses Gerät wird nichts geschrieben. Bitte noch einmal prüfen.",
    "{name} = {value}: the device has settings for each channel, please set it by hand.": "{name} = {value}: Das Gerät hat Einstellungen je Kanal, bitte von Hand setzen.",
    "Missing on the gateway: learn it in first": "Fehlt am Gateway: zuerst anlernen",
    "Please check first, then write back.": "Bitte zuerst prüfen, dann zurückspielen.",
    (
        "Write access to devices is off. Turn it on under Settings > Devices & "
        "services > Opus GreenNet Bridge > Configure > Write access to device "
        "settings."
    ): (
        "Der Schreibzugriff auf Geräte ist aus. Schalte ihn unter Einstellungen > "
        "Geräte & Dienste > Opus GreenNet Bridge > Konfigurieren > Schreibzugriff "
        "auf Geräteeinstellungen ein."
    ),
    "{describe_link} stays: this device names no link to the gateway in use, "
    "so removing this one could cut it off.": (
        "{describe_link} bleibt: Dieses Gerät nennt keine Verknüpfung zum benutzten "
        "Gateway. Ohne diese könnte es abgeschnitten sein."
    ),
    "{describe_link} has unknown details, please remove it by hand.": (
        "{describe_link} hat unbekannte Angaben, bitte von Hand entfernen."
    ),
    "No device reports to this receiver any more.": "An diesen Empfänger meldet kein Gerät mehr.",
    "The receivers of this device cannot be changed by radio.": "Die Empfänger dieses Geräts lassen sich nicht per Funk ändern.",
    "The gateway did not return the requested device.": "Das Gateway hat nicht das angeforderte Gerät gemeldet.",
    "Changed in the meantime, so they were not sent.": "Haben sich inzwischen geändert und wurden darum nicht gesendet.",
    "The links were not sent, because the settings are not written.": (
        "Die Verknüpfungen wurden nicht gesendet, weil die Einstellungen nicht "
        "geschrieben sind."
    ),
    "The settings were not sent, because the links are not written.": (
        "Die Einstellungen wurden nicht gesendet, weil die Verknüpfungen nicht "
        "geschrieben sind."
    ),
    "Changed since the check.": "Hat sich seit dem Prüfen geändert.",
    (
        "The device could not be read afterwards. Possibly only a part has "
        "arrived. Please check again."
    ): (
        "Das Gerät ließ sich danach nicht auslesen. Es kann sein, dass nur ein "
        "Teil angekommen ist. Bitte neu prüfen."
    ),
    "Not accepted: {c}": "Nicht übernommen: {c}",
    "Room": "Raum",
    # What changed between two backups.
    "Backup of {when}: {err}": "Sicherung vom {when}: {err}",
    "Enter the password of both backups.": "Gib das Passwort beider Sicherungen ein.",
    "Select two different backups.": "Wähle zwei verschiedene Sicherungen.",
    "Select two backups of the same kind.": "Wähle zwei Sicherungen derselben Art.",
    "One of the backups is damaged.": "Eine der Sicherungen ist beschädigt.",
    "all": "alle",
    "no": "nein",
    "green": "grün",
    "inactive": "inaktiv",
    "probably inactive ({value})": "vermutlich inaktiv ({value})",
    "level 1": "Stufe 1",
    "level 2": "Stufe 2",
    "off": "aus",
    "on": "an",
    "red": "rot",
    "yes": "ja",
    "this gateway": "dieses Gateway",
    "unknown device ({ending})": "unbekanntes Gerät ({ending})",
    "Older backup: {line}": "Ältere Sicherung: {line}",
    "Address or options of {title} are only known to one of the backups.": (
        "Adresse oder Optionen von {title} kennt nur eine der Sicherungen."
    ),
    (
        "Only in one of the backups, but the other one could not read everything. So "
        "this need not be a change: {names}"
    ): (
        "Nur in einer der Sicherungen enthalten, die andere konnte aber nicht alles "
        "lesen. Das muss also keine Änderung sein: {names}"
    ),
    "The list of {kind} blueprints cannot be read: {err}": (
        "Die Liste der Blueprints für {kind} kann nicht gelesen werden: {err}"
    ),
    "Newer backup: {line}": "Neuere Sicherung: {line}",
    "Heating calendar": "Heizkalender",
    "Repeater": "Repeater",
    "Profile": "Profil",
    "The older backup holds what the gateway had stored on {when}. It can have changed before that backup already.": "In der älteren Sicherung steht, was das Gateway am {when} gespeichert hatte. Es kann sich schon vor dieser Sicherung geändert haben.",
    "The newer backup holds what the gateway had stored on {when}. It can be older than the other value.": "In der neueren Sicherung steht, was das Gateway am {when} gespeichert hatte. Das kann älter sein als der andere Wert.",
    "The device was not read for the older backup. It can have changed before that backup already.": "Das Gerät wurde für die ältere Sicherung nicht ausgelesen. Es kann sich schon vor dieser Sicherung geändert haben.",
    "The device was not read for the newer backup. The value can be older than the other one.": "Das Gerät wurde für die neuere Sicherung nicht ausgelesen. Der Wert kann älter sein als der andere.",
    "links to buttons and sensors": "Verknüpfungen mit Tastern und Sensoren",
    "links to receivers": "Verknüpfungen mit Empfängern",
    "not in the older backup": "nicht in der älteren Sicherung",
    "not in the newer backup": "nicht in der neueren Sicherung",
    "in neither backup": "in keiner der beiden Sicherungen",
    "The backups come from two different gateways.": "Die Sicherungen stammen von zwei verschiedenen Gateways.",
    "At least one backup was made without asking the devices. It holds what the gateway had stored, and no heating calendars.": "Mindestens eine Sicherung entstand, ohne die Geräte abzufragen. Sie enthält, was das Gateway gespeichert hatte, und keine Heizkalender.",
    "At least one backup is incomplete.": "Mindestens eine Sicherung ist unvollständig.",
    "The gateway listed entries without a valid device ID. A device shown as new or removed can be one of them.": "Das Gateway hat Einträge ohne gültige Geräte-ID genannt. Ein Gerät, das als neu oder entfernt erscheint, kann einer davon sein.",
    "Actions": "Aktionen",
    "Other names": "Weitere Namen",
    "Area": "Bereich",
    "Colour": "Farbe",
    "Conditions": "Bedingungen",
    "Description": "Beschreibung",
    "Shown as": "Anzeige als",
    "Disabled": "Deaktiviert",
    "Entity ID": "Entitäts-ID",
    "Floor": "Etage",
    "Hidden": "Ausgeblendet",
    "Address": "Adresse",
    "Icon": "Symbol",
    "Level": "Ebene",
    "Mode": "Modus",
    "Options": "Optionen",
    "Picture": "Bild",
    "New entities disabled": "Neue Entitäten deaktiviert",
    "Polling disabled": "Abfragen deaktiviert",
    "Triggers": "Auslöser",
    "Content": "Inhalt",
    "Automation": "Automation",
    "Not compared, because one of the backups was made without it: {parts}": "Nicht verglichen, weil eine der Sicherungen ohne sie entstand: {parts}",
    "Only one of the backups holds more than what uses OPUS devices. What only that one has is not shown.": "Nur eine der Sicherungen enthält mehr als das, was OPUS-Geräte nutzt. Was nur sie hat, wird nicht gezeigt.",
    "Something can also be new or removed here because it began or stopped using OPUS devices.": "Etwas kann hier auch neu oder entfernt sein, weil es seitdem OPUS-Geräte nutzt oder nicht mehr nutzt.",
    "The older backup was made by an older version, which saved less. What is shown as new can have been there before.": "Die ältere Sicherung stammt von einer älteren Version, die weniger gesichert hat. Was als neu erscheint, kann schon vorher da gewesen sein.",
    (
        "{label}: it is not known whether it was on. Please check after the restore "
        "whether it is on or off."
    ): (
        "{label}: Es ist nicht bekannt, ob sie an war. Bitte nach dem "
        "Zurückspielen prüfen, ob sie an oder aus ist."
    ),
    (
        "{label} is not working right now. Please reload the automations and check "
        "whether it is on or off."
    ): (
        "{label} funktioniert gerade nicht. Bitte die Automationen neu laden und "
        "prüfen, ob sie an oder aus ist."
    ),
    (
        "The backup does not know whether these automations are on, because they are "
        "not working right now: {names}"
    ): (
        "Die Sicherung weiß nicht, ob diese Automationen an sind, weil sie gerade "
        "nicht funktionieren: {names}"
    ),
    (
        "Note: this backup was made by an older version, which saved less. What is "
        "shown as new can have been there before."
    ): (
        "Hinweis: Diese Sicherung stammt aus einer älteren Fassung, die weniger "
        "gesichert hat. Was als neu angezeigt wird, kann schon da gewesen sein."
    ),
    "Categories": "Kategorien",
    (
        "{label} was written, but Home Assistant does not load it. Does "
        "configuration.yaml include {kind}s.yaml?"
    ): (
        "{label} wurde geschrieben, aber Home Assistant lädt es nicht. Ist "
        "{kind}s.yaml in der configuration.yaml eingebunden?"
    ),
    (
        "{entity_id} is in a YAML file and still names what is gone. Please "
        "replace it there: {names}"
    ): (
        "{entity_id} steht in einer YAML-Datei und nennt noch IDs, die es nicht mehr "
        "gibt. Bitte dort ersetzen: {names}"
    ),
    (
        '{label} exists, but Home Assistant cannot read it. "Overwrite" brings '
        "the saved version back."
    ): (
        "{label} ist vorhanden, aber Home Assistant kann es nicht lesen. "
        "„Überschreiben“ holt die gesicherte Fassung zurück."
    ),
    "{name} is now {new}, before it was {old}.": (
        "{name} ist jetzt {new}, vorher war es {old}."
    ),
    (
        "{name} = {value}: does not go together with {other}, please set both by hand."
    ): "{name} = {value}: passt nicht zu {other}, bitte beide von Hand einstellen.",
    "The link {link} was there before and is now missing.": (
        "Die Verknüpfung {link} war vorher da und fehlt jetzt."
    ),
    "The link {link} is now there, but was not sent.": (
        "Die Verknüpfung {link} ist jetzt da, wurde aber nicht gesendet."
    ),
    "The link {link} is now there more than once.": (
        "Die Verknüpfung {link} ist jetzt mehrfach da."
    ),
    "Read back and confirmed": "Zurückgelesen und bestätigt",
    "Nothing can be deleted while a job is running.": "Während eines Vorgangs lässt sich nichts löschen.",
    "Automations": "Automationen",
    "Scripts": "Skripte",
    "Scenes": "Szenen",
    "Devices": "Geräte",
    "Entities": "Entitäten",
    "Floors": "Etagen",
    "Areas": "Bereiche",
    "Helpers": "Helfer",
    "Not a gateway backup.": "Keine Gateway-Sicherung.",
    "Unknown version {version}.": "Unbekannte Version {version}.",
    "/devices: no device list in the answer.": "/devices: keine Geräteliste in der Antwort.",
    "{count} entries without a valid device ID left out": "{count} Einträge ohne gültige Geräte-ID ausgelassen",
    "System information read.": "Systeminformationen gelesen.",
    "Device list read: {count} devices.": "Geräteliste gelesen: {count} Geräte.",
    (
        "Reading {count} actuators over the radio, one after the other. This takes "
        "a few minutes."
    ): (
        "Funkabfrage bei {count} Geräten, eine nach der anderen. Das dauert einige "
        "Minuten."
    ),
    "[{number}/{count}] {name}: {count_2} parts read": "[{number}/{count}] {name}: {count_2} Teile gelesen",
    "Asking once more for {count} parts.": "Noch einmal werden {count} Teile abgefragt.",
    "Asking once more for 1 part.": "Noch einmal wird 1 Teil abgefragt.",
    (
        "{count} part is still missing. Waiting {seconds} s, then attempt "
        "{attempt} of {rounds}."
    ): (
        "{count} Teil fehlt noch. {seconds} s Pause, dann Versuch {attempt} von "
        "{rounds}."
    ),
    (
        "{count} parts are still missing. Waiting {seconds} s, then attempt "
        "{attempt} of {rounds}."
    ): (
        "{count} Teile fehlen noch. {seconds} s Pause, dann Versuch {attempt} von "
        "{rounds}."
    ),
    "no answer": "keine Antwort",
    "skipped": "ausgelassen",
    "wrong secure code": "falscher Sicherheitscode",
    "The gateway lists a wrong secure code for this device, so backing up again "
    "will probably not help.": "Das Gateway meldet für dieses Gerät einen falschen "
    "Sicherheitscode, erneutes Sichern hilft dann wahrscheinlich nicht.",
    "read": "gelesen",
    "Calendars of {count} heating zones read.": "Kalender von {count} Heizzonen gelesen.",
    "Backup of {created} ({gateway_header})": "Sicherung vom {created} ({gateway_header})",
    (
        "Devices: {count} (with name {named}, with room {located}, with stored "
        "parameters {with_cfg})"
    ): (
        "Geräte: {count} (mit Namen {named}, mit Raum {located}, mit gespeicherten "
        "Parametern {with_cfg})"
    ),
    "Profiles: ": "Profile: ",
    "Radio readout: {complete} of {count} actuators complete": "Funkabfrage: {complete} von {count} abgefragten Geräten vollständig",
    "settings": "Einstellungen",
    "settings (as of {time})": "Einstellungen (Stand {time})",
    "settings (time unknown)": "Einstellungen (Stand unbekannt)",
    "links": "Verknüpfungen",
    "links (time unknown)": "Verknüpfungen (Stand unbekannt)",
    "repeater mode": "Repeater",
    "heating calendar": "Heizkalender",
    "Heating": "Heizung",
    "Switch": "Schalter",
    "Switch, {count} channels": "Schalter, {count} Kanäle",
    "Light or dimmer": "Licht oder Dimmer",
    "Blind or shutter": "Rollladen oder Jalousie",
    "Wireless button": "Funktaster",
    "Sensor": "Sensor",
    "{count} more only in the backup": "{count} weitere nur in der Sicherung",
    "another gateway ({ending})": "anderes Gateway ({ending})",
    "all rockers": "alle Wippen",
    "New: {link}": "Neu: {link}",
    "Removed: {link}": "Entfernt: {link}",
    "on and off": "ein und aus",
    "up and down": "hoch und runter",
    "wall switch does not move it down while open": "fährt per Wandschalter nicht runter, solange offen ist",
    "all on": "Alles einschalten",
    "all off": "Alles ausschalten",
    (
        "Check power, network and gateway. Wall switches and linked wireless "
        "buttons usually work even without gateway and Home Assistant."
    ): (
        "Strom, Netzwerk und Gateway prüfen. Wandschalter und verknüpfte Funktaster "
        "gehen meist auch ohne Gateway und Home Assistant."
    ),
    (
        "If Home Assistant is gone, install it again and restore its full "
        "backup. If the gateway is missing there, add it under Settings > "
        "Devices & services."
    ): (
        "Ist Home Assistant weg: neu installieren und das volle Backup einspielen. "
        "Fehlt dort das Gateway, unter Einstellungen > Geräte & Dienste hinzufügen."
    ),
    (
        "Look which devices the gateway still knows. If all are there, go on "
        "with the last step."
    ): (
        "Nachsehen, welche Geräte das Gateway noch kennt. Sind alle da, weiter mit "
        "dem letzten Schritt."
    ),
    (
        "Turn on write access: Settings > Devices & services > Opus GreenNet "
        "Bridge > Configure > Write access to device settings."
    ): (
        "Schreibzugriff einschalten: Einstellungen > Geräte & Dienste > Opus GreenNet "
        "Bridge > Konfigurieren > Schreibzugriff auf Geräteeinstellungen."
    ),
    (
        "Learn in what is missing, room by room: at the gateway in Home "
        "Assistant press “Start learn mode”, then press the learn button on the "
        "device. Tick it off on this sheet."
    ): (
        "Was fehlt, Raum für Raum anlernen: beim Gateway in Home Assistant "
        "„Lernmodus starten“, dann die Lerntaste am Gerät drücken. Hier abhaken."
    ),
    (
        "Open the page “Opus GreenNet Bridge” and there the gateway backup "
        "(opus-gateway-….ogwp, upload it if it is not listed). Select the "
        "devices, check, write back. This brings back names, settings and links."
    ): (
        "Die Seite „Opus GreenNet Bridge“ öffnen und dort die Gateway-Sicherung "
        "(opus-gateway-….ogwp, falls sie nicht in der Liste steht, hochladen). Geräte "
        "auswählen, prüfen, zurückspielen. Damit kommen Namen, Einstellungen und "
        "Verknüpfungen zurück."
    ),
    (
        "Set by hand: rooms, repeaters and sensors as on this sheet, heating "
        "calendars anew, and everything the page names as open. For a new "
        "actuator in place of a broken one, use “Replace an actuator” on that page."
    ): (
        "Von Hand einstellen: Räume, Repeater und Sensoren wie auf diesem Blatt, "
        "Heizkalender neu, dazu alles, was die Seite als offen nennt. Für ein neues "
        "Gerät anstelle eines defekten dort „Defektes Gerät austauschen“ nehmen."
    ),
    (
        "Last, check the Home Assistant backup on the same page and restore it. "
        "This brings back areas, helpers, automations and dashboards."
    ): (
        "Zum Schluss auf derselben Seite die Home-Assistant-Sicherung prüfen und "
        "zurückspielen. Damit kommen Bereiche, Helfer, Automationen und Dashboards "
        "zurück."
    ),
    "Switched by": "Geschaltet von",
    "Not certain, or not at all": "Nicht sicher oder gar nicht",
    "button on the device": "Taste am Gerät",
    "button on “{name}”": "Taste an „{name}“",
    "wall switch “{name}”": "Wandtaster „{name}“",
    "no press seen yet": "noch kein Druck gesehen",
    "How to switch without Home Assistant and gateway": (
        "So schaltest du ohne Home Assistant und Gateway"
    ),
    "As set up on the day of printing. Whether a button really works shows when you press it.": (
        "Stand vom Tag des Drucks. Ob eine Taste wirklich geht, zeigt erst ein Druck darauf."
    ),
    "Switch it here": "Hier schalten",
    "was locked on the day of printing": "war am Tag des Drucks blockiert",
    "Last message": "Letzte Meldung",
    "Signal (dBm)": "Funkstärke (dBm)",
    "Device-list": "Geräteliste",
    "Reports to": "Meldet an",
    "In Home Assistant": "In Home Assistant",
    "Note": "Hinweis",
    "The replacement has a note of its own. That of the old device takes its place; an undo brings it back.": "Der Ersatz hat eine eigene Notiz. An ihre Stelle tritt die des alten Geräts, ein Rückgängig holt sie zurück.",
    "Your note": "Deine Notiz",
    "Notes about devices": "Notizen zu Geräten",
    "Devices of other brands": "Geräte anderer Hersteller",
    "Devices of other brands placed": "Geräte anderer Hersteller platziert",
    "{label}: places of devices of other brands": (
        "{label}: Plätze der Geräte anderer Hersteller"
    ),
    "{label}: places of devices of other brands: {n}": (
        "{label}: Plätze der Geräte anderer Hersteller: {n}"
    ),
    "{label}: not all places of devices of other brands can be stored.": (
        "{label}: Nicht alle Plätze der Geräte anderer Hersteller lassen sich speichern."
    ),
    "{label}: these devices of other brands do not exist in Home Assistant any more. "
    "They get no place: {names}": (
        "{label}: Diese Geräte anderer Hersteller gibt es in Home Assistant nicht mehr. "
        "Sie bekommen keinen Platz: {names}"
    ),
    "{label}: these devices of other brands are on a floor plan of another gateway "
    "and stay there: {names}": (
        "{label}: Diese Geräte anderer Hersteller stehen auf dem Plan eines anderen "
        "Gateways und bleiben dort: {names}"
    ),
    "{label}: the gateway does not have these devices any more. They get no place on "
    "the floor plans: {names}": (
        "{label}: Diese Geräte hat das Gateway nicht mehr. Sie bekommen auf den "
        "Grundrissen keinen Platz: {names}"
    ),
    "Floor plans": "Grundrisse",
    "{label}: the backup has several floor plans called '{name}'. Only the first can be put back.": "{label}: Die Sicherung enthält mehrere Grundrisse mit dem Namen „{name}“. Nur der erste lässt sich zurückspielen.",
    "Where the devices are": "Wo die Geräte sind",
    "The numbers are explained below each plan. A device that is on no plan is only in the lists.": "Die Nummern stehen unter jedem Plan. Ein Gerät, das auf keinem Plan liegt, steht nur in den Listen.",
    "No.": "Nr.",
    "Gateway": "Gateway",
    "The floor plans cannot be read.": "Die Grundrisse lassen sich nicht lesen.",
    "Floor plans created": "Grundrisse angelegt",
    "Floor plans overwritten": "Grundrisse überschrieben",
    "{label}: create floor plan '{name}'": "{label}: Grundriss „{name}“ anlegen",
    ", devices moved there from other plans: {n}": ", dabei von anderen Plänen dorthin verschobene Geräte: {n}",
    ", devices that stay on another plan: {n}": ", Geräte, die auf einem anderen Plan bleiben: {n}",
    "floor plan '{name}'": "Grundriss „{name}“",
    "The pictures of the floor plans are too large for one backup. Saved without their picture: {names}.": "Die Bilder der Grundrisse sind zu groß für eine Sicherung. Ohne Bild gesichert: {names}.",
    "{label}: overwrite floor plan '{name}'": "{label}: Grundriss „{name}“ überschreiben",
    "{label}: floor plan '{name}'": "{label}: Grundriss „{name}“",
    "{text}: the floor plan cannot be stored.": "{text}: Der Grundriss lässt sich nicht speichern.",
    "{label}: notes about devices: {n}": "{label}: Notizen zu Geräten: {n}",
    "{label}: the notes cannot be stored.": "{label}: Die Notizen lassen sich nicht speichern.",
    "This backup is incomplete: the gateway stopped answering meanwhile.": "Diese Sicherung ist unvollständig: Das Gateway hat währenddessen nicht mehr geantwortet.",
    (
        "The values are what the gateway had stored. They were not read from "
        "the actuators by radio."
    ): (
        "Die Werte sind der Stand, den das Gateway gespeichert hatte. Sie wurden "
        "nicht per Funk aus den Geräten gelesen."
    ),
    "Emergency-sheet": "Notfallblatt",
    "Emergency sheet, backup of {date}": "Notfallblatt, Sicherung vom {date}",
    "Actuators by room": "Geräte nach Raum",
    "Emergency sheet for OPUS actuators": "Notfallblatt für OPUS-Geräte",
    "Backup of": "Sicherung vom",
    "Gateway firmware": "Gateway-Firmware",
    "Gateway ID": "Gateway-ID",
    "Devices that switch": "Geräte, die schalten",
    "After a total failure, in this order": "Nach einem Totalausfall, in dieser Reihenfolge",
    "The backup file is here:": "Die Sicherungsdatei liegt hier:",
    "The password of the backup is kept here (do not write it down here):": "Das Passwort der Sicherung liegt hier (nicht das Passwort selbst eintragen):",
    "Without room": "Ohne Raum",
    "Buttons, sensors and other devices": "Taster, Sensoren und andere Geräte",
    "Name": "Name",
    "Type": "Typ",
    "Article number": "Artikelnummer",
    "Product status": "Produktstatus",
    "current": "aktuell",
    "older version, the newer one has the same number and is set up by hand": "ältere Ausführung, die neue hat dieselbe Nummer und wird von Hand eingerichtet",
    "discontinued": "Auslaufmodell",
    "discontinued, successor {number}": "Auslaufmodell, Nachfolger {number}",
    "Device ID": "Geräte-ID",
    "This sheet holds no keys and no passwords.": "Dieses Blatt enthält keine Schlüssel und keine Passwörter.",
    "repeater mode (time unknown)": "Repeater (Stand unbekannt)",
    "Not read by radio, the backup holds what the gateway had stored: {parts}": "Per Funk nicht gelesen, gesichert ist der Stand aus dem Speicher des Gateways: {parts}",
    "Result: incomplete. The gateway stopped answering during the backup.": "Ergebnis: Unvollständig. Das Gateway hat während der Sicherung nicht mehr geantwortet.",
    "Result: incomplete. Missing: {parts}": "Ergebnis: Unvollständig. Es fehlt: {parts}",
    (
        "Result: successful, with a note. Everything is there, but for these actuators "
        "stored values are older than 24 hours or of unknown age: {names}"
    ): (
        "Ergebnis: Erfolgreich mit Hinweis. Alles ist da, aber bei diesen Geräten sind "
        "gespeicherte Werte älter als 24 Stunden oder ihr Alter ist unbekannt: {names}"
    ),
    (
        "Result: successful, with a note. Entries of the gateway without a valid device "
        "ID were left out."
    ): (
        "Ergebnis: Erfolgreich mit Hinweis. Einträge des Gateways ohne gültige "
        "Geräte-ID wurden ausgelassen."
    ),
    (
        "Result: successful. Everything is there, for {count} actuators partly from "
        "what the gateway had stored within the last 24 hours."
    ): (
        "Ergebnis: Erfolgreich. Alles ist da, bei {count} Geräten teilweise aus dem "
        "Speicher des Gateways, höchstens 24 Stunden alt."
    ),
    "Result: successful. Everything is there.": "Ergebnis: Erfolgreich. Alles ist da.",
    "last signal {dbm} dBm": "letztes Signal {dbm} dBm",
    "last signal {dbm} dBm ({time})": "letztes Signal {dbm} dBm ({time})",
    "Reception: {signal}": "Empfang: {signal}",
    "Missing, the gateway had not stored it either: {parts}": "Fehlt, auch das Gateway hatte dazu nichts gespeichert: {parts}",
    "Calendars: {count}": "Kalender: {count}",
    "Radio readout: not done (gateway cache only)": "Funkabfrage: nicht ausgeführt (nur Gateway-Cache)",
    "Errors: {count}": "Fehler: {count}",
    (
        "The gateway stopped answering: {err} The backup ends here and keeps what "
        "was read until then."
    ): (
        "Das Gateway antwortet nicht mehr: {err} Die Sicherung endet hier und behält, "
        "was bis dahin gelesen wurde."
    ),
    "Incomplete: the gateway stopped answering while it was read ({err})": "Unvollständig: Das Gateway hat beim Lesen nicht mehr geantwortet ({err})",
    "Several reads failed. Waiting {seconds} s.": "Mehrere Abfragen sind fehlgeschlagen. {seconds} s Pause.",
    "The gateway did not answer in time. Waiting {seconds} s.": "Das Gateway hat nicht rechtzeitig geantwortet. {seconds} s Pause.",
    "Dimming mode": "Dimmverfahren",
    "External input function": "Funktion externer Eingang",
    "Rocker A function": "Funktion Wippe A",
    "Rocker B function": "Funktion Wippe B",
    "Brightness threshold": "Helligkeitsschwelle",
    "Long press time": "Zeit langer Druck",
    "Lower dimming limit": "Untere Dimmgrenze",
    "Maximum holding time": "Maximale Haltezeit",
    "Operating mode": "Betriebsart",
    "Dimming ramp": "Dimmrampe",
    "Slat rotation time": "Drehzeit der Lamellen",
    "Short press time": "Zeit kurzer Druck",
    "Switch-off warning": "Ausschaltwarnung",
    "Warning signal duration": "Dauer des Warnsignals",
    "Timer after a long press": "Timer bei langem Druck",
    "Upper dimming limit": "Obere Dimmgrenze",
    "Travel time": "Laufzeit",
    "Travel times of blinds": "Fahrzeiten der Jalousien",
    "Repeater: {state}": "Repeater: {state}",
    "channel {channel}": "Kanal {channel}",
    "rocker {value}": "Wippe {value}",
    "{deviceid} has unknown details, please link it by hand.": "{deviceid} enthält unbekannte Angaben, bitte von Hand verknüpfen.",
    "{describe_link} was in the backup and is gone. Please link the replacement by "
    "hand if you still need it.": (
        "{describe_link} stand in der Sicherung und ist nicht mehr da. Bitte verknüpfe "
        "das Ersatzgerät von Hand, wenn du sie noch brauchst."
    ),
    "{describe_link} is already linked with other values, please check by hand.": (
        "{describe_link} ist schon mit anderen Werten verknüpft, bitte von Hand prüfen."
    ),
    "{describe_link}: add": "{describe_link} ergänzen",
    (
        "The device is learned in with another profile ({eep}) than in the backup "
        "({eep_2}). Nothing is written."
    ): (
        "Das Gerät ist mit einem anderen Profil angelernt ({eep}) als in der "
        "Sicherung ({eep_2}). Es wird nichts geschrieben."
    ),
    (
        "Set the room “{location}” in the gateway by hand, the gateway does not "
        "accept it here."
    ): (
        "Raum „{location}“ im Gateway von Hand setzen, das Gateway nimmt ihn hier "
        "nicht an."
    ),
    (
        "Check the settings of this sensor by hand: it sleeps most of the time and "
        "cannot be reached reliably over the radio."
    ): (
        "Einstellungen dieses Sensors von Hand prüfen: Er schläft meist und ist "
        "per Funk nicht verlässlich erreichbar."
    ),
    "Settings cannot be read: {err}": "Einstellungen nicht lesbar: {err}",
    "{name} = {value}: the device does not accept this, please check by hand.": "{name} = {value}: nimmt das Gerät so nicht an, bitte von Hand prüfen.",
    "Not confirmed yet: {reason}": "Noch nicht bestätigt: {reason}",
    "{reason} Sent, but not confirmed.": "{reason} Gesendet, aber nicht bestätigt.",
    "in Home Assistant: {name}": "in Home Assistant: {name}",
    "Links cannot be read: {err}": "Verknüpfungen nicht lesbar: {err}",
    "unknown": "unbekannt",
    "the answer leaves out links the gateway knows.": "In der Antwort fehlen Verknüpfungen, die das Gateway kennt.",
    "{name}: different now, but not written.": "{name}: jetzt anders, aber nicht geschrieben.",
    "unexpected answer.": "unerwartete Antwort.",
    "Button/sensor": "Taster/Sensor",
    "Receiver": "Empfänger",
    "{title} sent": "{title} gesendet",
    "Nothing to write": "Nichts zu schreiben",
    "Settings": "Einstellungen",
    "Links": "Verknüpfungen",
    "{msg_type}: no answer": "{msg_type}: keine Antwort",
    "Summary": "Zusammenfassung",
    "Nothing is changed automatically.": "Automatisch geändert wird nichts.",
    "No change confirmed.": "Keine Änderung bestätigt.",
    "Nothing is missing. Existing items stay, even if they differ.": "Es fehlt nichts. Vorhandenes bleibt, auch wenn es abweicht.",
    "Nothing to do.": "Nichts zu tun.",
    "The content of the backup runs": "Die Inhalte aus der Sicherung führen aus",
    "Existing items will then point to other devices or entities": "Vorhandenes zeigt danach auf andere Geräte oder Entitäten",
    "To be done by hand ({count})": "Von Hand zu erledigen ({count})",
    "Errors ({count})": "Fehler ({count})",
    "{label}: keep out of 'Find an actuator': {names}": (
        "{label}: von „Gerät finden“ ausgenommen: {names}"
    ),
    "Alarm systems": "Alarmanlagen",
    "{label}: show as an alarm system: {names}": "{label}: als Alarmanlage zeigen: {names}",
    "Shown as an alarm system since the restore: {names}. Change it on the floor plan if you want that.": "Seit dem Zurückspielen als Alarmanlage gezeigt: {names}. Bei Bedarf im Grundriss ändern.",
    "Kept out of 'Find an actuator'": "Von „Gerät finden“ ausgenommen",
    "The options flow ended with {type}": "Optionsfluss endete mit {type}",
    (
        "Dashboard '{title}' is defined in YAML. It is backed up but not written "
        "by a restore."
    ): (
        "Dashboard '{title}' ist in YAML definiert. Es wird gesichert, beim "
        "Restore aber nicht geschrieben."
    ),
    "shows the web page {url}": "zeigt die Webseite {url}",
    "loads a picture or style from {url}": "lädt ein Bild oder einen Stil von {url}",
    "has a text that is only put together when it is shown and can load pictures from addresses not listed here": (
        "enthält einen Text, der erst beim Anzeigen entsteht und Bilder von Adressen "
        "laden kann, die hier nicht stehen"
    ),
    "uses the web address {url}": "nutzt die Webadresse {url}",
    "uses an address that is only known when it runs": (
        "nutzt eine Adresse, die erst beim Ausführen entsteht"
    ),
    "has the web address {url} in a text": "enthält in einem Text die Adresse {url}",
    "opens the web page {url}": "öffnet die Webseite {url}",
    "uses the add-on {name}, which may run code": (
        "nutzt die Erweiterung {name}, die Code ausführen kann"
    ),
    "an action from an input (!input)": "eine Aktion aus einer Eingabe (!input)",
    "fires the event {name}": "löst das Ereignis {name} aus",
    "fires an event from an input (!input)": (
        "löst ein Ereignis aus einer Eingabe aus (!input)"
    ),
    "{domain}: {type} (device action)": "{domain}: {type} (Geräteaktion)",
    "an action whose name is only known when it runs": "eine Aktion, deren Name erst beim Ausführen entsteht",
    "No entries of the integration '{integration}' found.": "Keine Einträge der Integration '{integration}' gefunden.",
    "address unknown": "Adresse unbekannt",
    "  Entry '{title}' ({state}), gateway {address}": "  Eintrag '{title}' ({state}), Gateway {address}",
    (
        "No gateway ID was found for '{title}'. Matching then uses the full "
        "unique_id (same gateway only)."
    ): (
        "Für '{title}' wurde keine Gateway-ID gefunden. Zuordnung läuft dann über "
        "die volle unique_id (nur gleiches Gateway)."
    ),
    (
        "{ref} is defined in YAML and is not backed up (it is in "
        "configuration.yaml or in packages)."
    ): (
        "{ref} ist in YAML definiert und wird nicht gesichert (liegt in der "
        "configuration.yaml bzw. in packages)."
    ),
    (
        "Helpers are not backed up. Automations that use some only work after a "
        "restore if the helpers still exist."
    ): (
        "Helfer sind nicht gesichert. Automationen, die welche nutzen, laufen nach "
        "dem Zurückspielen nur, wenn die Helfer noch da sind."
    ),
    (
        "Blueprint {kind}/{path}: the file cannot be read or lies outside the "
        "blueprint folder. Only the reference is backed up."
    ): (
        "Blueprint {kind}/{path}: Die Datei ist nicht lesbar oder liegt außerhalb "
        "des Blueprint-Ordners. Nur der Verweis ist gesichert."
    ),
    "The options of helper '{title}' ({domain}) could not be read.": "Optionen von Helfer '{title}' ({domain}) konnten nicht gelesen werden.",
    "{names} (according to the backup) → {names_2}": "{names} (laut Sicherung) → {names_2}",
    (
        "{label}: {entity_id} cannot be renamed to {wanted}, that ID is already "
        "taken. What is created from the backup uses {entity_id}. Existing "
        "automations and dashboards stay with {wanted}, please check."
    ): (
        "{label}: {entity_id} kann nicht in {wanted} umbenannt werden, die ID ist "
        "schon vergeben. Was aus der Sicherung angelegt wird, nutzt {entity_id}. "
        "Vorhandene Automationen und Dashboards bleiben bei {wanted}, bitte prüfen."
    ),
    "Entities renamed": "Entitäten umbenannt",
    "rename {entity_id} to {wanted}": "{entity_id} in {wanted} umbenennen",
    "Entities adjusted": "Entitäten angepasst",
    "adjust {entity_id}: {names}": "{entity_id} anpassen: {names}",
    "Entity options set": "Entitäts-Optionen gesetzt",
    "{entity_id}: set options '{domain}'": "{entity_id}: Optionen '{domain}' setzen",
    "Floors, labels, categories, areas": "Etagen, Labels, Kategorien, Bereiche",
    "Floors created": "Etagen angelegt",
    "Labels created": "Labels angelegt",
    "Categories created": "Kategorien angelegt",
    "Areas created": "Bereiche angelegt",
    "Areas with a new ID (references are rewritten): ": "Bereiche mit neuer ID (Verweise werden umgeschrieben): ",
    ("Check templates with area_entities('...') or similar for the new area IDs: "): (
        "Templates mit area_entities('...') o. ä. auf die neuen Bereichs-IDs prüfen: "
    ),
    (
        "Check templates with floor_areas('...') or similar for the new floor IDs: "
    ): "Templates mit floor_areas('...') o. ä. auf die neuen Etagen-IDs prüfen: ",
    (
        "Check templates with label_entities('...') or similar for the new label IDs: "
    ): "Templates mit label_entities('...') o. ä. auf die neuen Label-IDs prüfen: ",
    "create '{name}'": "'{name}' anlegen",
    "Devices and entities of {integration}": "Geräte und Entitäten von {integration}",
    (
        " Home Assistant found a gateway at {names}: Settings > Devices & services "
        "> Discovered."
    ): (
        " Home Assistant hat ein Gateway unter {names} gefunden: Einstellungen > "
        "Geräte & Dienste > Entdeckt."
    ),
    " Address according to the backup: {names}.": " Adresse laut Sicherung: {names}.",
    (
        "There is no entry of {integration}. Add the gateway first, then repeat "
        "the restore.{hint}"
    ): (
        "Kein Eintrag von {integration} vorhanden. Erst das Gateway hinzufügen, "
        "dann den Restore wiederholen.{hint}"
    ),
    "Target: '{title}' ({state})": "Ziel: '{title}' ({state})",
    (
        "Gateway '{title}' is not set up. Its devices are left out. Add the "
        "gateway and restore again."
    ): (
        "Gateway '{title}' ist nicht eingerichtet. Seine Geräte werden "
        "ausgelassen. Gateway hinzufügen und noch einmal zurückspielen."
    ),
    "Device '{name_by_user}' is missing on the gateway (not learned in?).": "Gerät '{name_by_user}' fehlt am Gateway (nicht angelernt?).",
    "Device '{name}'": "Gerät '{name}'",
    "Devices adjusted": "Geräte angepasst",
    "adjust device '{name_by_user}': {names}": "Gerät '{name_by_user}' anpassen: {names}",
    "Entity": "Entität",
    "{count} of {count_2} entities matched, {value} of {count_3} devices.": "{count} von {count_2} Entitäten zugeordnet, {value} von {count_3} Geräten.",
    (
        "{missing_entities} saved entities do not exist in the target (devices are "
        "missing or have other functions)."
    ): (
        "{missing_entities} gesicherte Entitäten gibt es am Ziel nicht (Geräte "
        "fehlen oder Funktionen sind anders)."
    ),
    "{label} now runs at {host}, the backup has {host_2}.": "{label} läuft jetzt unter {host}, gesichert war {host_2}.",
    "Gateway settings applied": "Gateway-Einstellungen gesetzt",
    (
        "{label}: '{key}' was on in the backup. Please confirm that yourself in "
        "the options of the entry."
    ): (
        "{label}: '{key}' war in der Sicherung eingeschaltet. Das bestätigst du "
        "bitte selbst in den Optionen des Eintrags."
    ),
    "{label}: options {names}": "{label}: Optionen {names}",
    "{label}: travel times of blinds: {n}": "{label}: Fahrzeiten von Jalousien: {n}",
    "{label}: the travel times cannot be stored.": "{label}: Die Fahrzeiten lassen sich nicht speichern.",
    "{label}: please reload the entry, the travel times of the blinds only count then.": "{label}: Bitte den Eintrag neu laden, erst dann gelten die Fahrzeiten der Jalousien.",
    "{label}: options cannot be changed (HTTP {status})": "{label}: Optionen nicht änderbar (HTTP {status})",
    "{label}: options: HTTP {status}: {result}": "{label}: Optionen: HTTP {status}: {result}",
    "{label}: the options have several steps, please set them yourself.": "{label}: Die Optionen haben mehrere Schritte, bitte selbst setzen.",
    "{label}: options not accepted ({type})": "{label}: Optionen nicht übernommen ({type})",
    "Helpers (input_*, counters, timers, schedules)": "Helfer (input_*, Zähler, Timer, Zeitpläne)",
    "{domain} not available: {err}": "{domain} nicht verfügbar: {err}",
    "Helpers updated": "Helfer aktualisiert",
    "set {entity_id} back to the backup": "{entity_id} auf Stand der Sicherung bringen",
    "Helper": "Helfer",
    "{entity_id} already exists (YAML?), not created.": "{entity_id} existiert schon (YAML?), nicht angelegt.",
    "Helpers created": "Helfer angelegt",
    "create {entity_id} ('{name}')": "{entity_id} anlegen ('{name}')",
    "Leftovers of deleted helpers removed": "Reste gelöschter Helfer entfernt",
    "remove {entity_id} (its helper is gone)": "{entity_id} entfernen (der Helfer dazu fehlt)",
    "Helpers skipped, integrations cannot be read: {err}": "Helfer übersprungen, Integrationen unlesbar: {err}",
    (
        "Helper '{title}' skipped: the integration '{domain}' is not a helper in "
        "this Home Assistant or is not installed."
    ): (
        "Helfer '{title}' übersprungen: Die Integration '{domain}' ist in diesem "
        "Home Assistant kein Helfer oder nicht installiert."
    ),
    "Helpers (switch as X, groups, templates, ...)": "Helfer (Schalter als X, Gruppen, Templates, ...)",
    "Helper '{title}' ({domain})": "Helfer '{title}' ({domain})",
    "{label}: the options are missing in the backup, create it by hand.": "{label}: Optionen fehlen in der Sicherung, von Hand anlegen.",
    "{label}: {source} is still missing, helper not created.": "{label}: {source} fehlt noch, Helfer nicht angelegt.",
    "create {label}": "{label} anlegen",
    " for {entity_id}": " für {entity_id}",
    "{label}: title not set ({err})": "{label}: Titel nicht gesetzt ({err})",
    "{label}: the options could not be compared, please check yourself.": "{label}: Optionen ließen sich nicht vergleichen, bitte selbst prüfen.",
    "{label}: the flow does not start (HTTP {status}: {result})": "{label}: Flow startet nicht (HTTP {status}: {result})",
    "{label}: aborted ({reason})": "{label}: abgebrochen ({reason})",
    "{label}: type '{helper_type}' is not in the menu {choices}": "{label}: Typ '{helper_type}' nicht im Menü {choices}",
    "{label}: refused {errors}": "{label}: abgelehnt {errors}",
    "{label}: values are missing for {missing}": "{label}: Werte fehlen für {missing}",
    "{label}: unexpected answer {kind}": "{label}: unerwartete Antwort {kind}",
    "{label}: the flow does not end": "{label}: Flow endet nicht",
    "Scripts, scenes, automations": "Skripte, Szenen, Automationen",
    "{entity_domain} (scene)": "{entity_domain} (Szene)",
    "Dashboards cannot be read: {err}": "Dashboards nicht lesbar: {err}",
    "{label} is YAML, please copy it by hand.": "{label} ist YAML, bitte von Hand übernehmen.",
    "Dashboards created": "Dashboards angelegt",
    "{label}: cannot be read ({err})": "{label}: nicht lesbar ({err})",
    ('{label} differs from the backup. "Overwrite" brings the saved version back.'): (
        "{label} weicht von der Sicherung ab. Mit 'Überschreiben' wird die "
        "gesicherte Fassung eingespielt."
    ),
    "Dashboards written": "Dashboards geschrieben",
    (
        "{kept_ids} devices or entities of the backup still exist under their old "
        "internal ID. Automations and dashboards keep pointing there."
    ): (
        "{kept_ids} Geräte oder Entitäten aus der Sicherung sind noch unter ihrer "
        "alten internen ID vorhanden. Automationen und Dashboards zeigen weiter "
        "dorthin."
    ),
    "References repaired": "Verweise repariert",
    "{kind} '{name}': replace old device and entity IDs": "{kind} '{name}': alte Geräte-/Entitäts-IDs ersetzen",
    "{label} skipped: the path leaves the folder.": "{label} übersprungen: Der Pfad verlässt den Ordner.",
    (
        "{label} is missing and its content is not in the backup. Import it by "
        "hand, otherwise automations that use it stay empty."
    ): (
        "{label} fehlt und der Inhalt ist nicht in der Sicherung. Von Hand "
        "importieren, sonst bleiben Automationen damit leer."
    ),
    " Source according to the backup: {source}": " Quelle laut Sicherung: {source}",
    "Blueprints created": "Blueprints angelegt",
    "blueprint only searched roughly, please have a look": "Blueprint nur grob durchsucht, bitte ansehen",
    (
        "{label} skipped: it reads more files, secrets or environment variables "
        "with {names}. Please have a look and create it by hand."
    ): (
        "{label} übersprungen: Er liest mit {names} weitere Dateien, Geheimnisse "
        "oder Umgebungsvariablen. Bitte ansehen und von Hand anlegen."
    ),
    (
        "{label} skipped: its content could not be checked. Please have a look and "
        "create it by hand."
    ): (
        "{label} übersprungen: Sein Inhalt ließ sich nicht prüfen. Bitte ansehen und "
        "von Hand anlegen."
    ),
    (
        "{label} exists but could not be compared with the backup. Please check "
        "yourself."
    ): (
        "{label} ist vorhanden, ließ sich aber nicht mit der Sicherung "
        "vergleichen. Bitte selbst prüfen."
    ),
    "Blueprints overwritten": "Blueprints überschrieben",
    "overwrite {label} (comments in the YAML get lost)": "{label} überschreiben (Kommentare im YAML gehen verloren)",
    "Backup of {created_at} (HA {ha_version}), target HA {ha_version_2}": "Sicherung, Stand {created_at} (HA {ha_version}), Ziel HA {ha_version_2}",
    "Note from the backup: {line}": "Hinweis aus der Sicherung: {line}",
    "Helpers (input_*)": "Helfer (input_*)",
    "Automations, scripts, scenes": "Automationen, Skripte, Szenen",
    "~ Gateway replaced: {prefix} -> {prefix_2}": "~ Gateway getauscht: {prefix} -> {prefix_2}",
    "Backup of {created_at} (HA {ha_version}) against now (HA {ha_version_2})": (
        "Sicherung, Stand {created_at} (HA {ha_version}) gegen jetzt (HA {ha_version_2})"
    ),
    "Dry run: nothing is changed.": "Trockenlauf: Es wird nichts geändert.",
    "This was a dry run. Nothing was changed.": "Das war ein Trockenlauf. Geändert wurde nichts.",
    "Overview": "Übersicht",
    "overwrite {label}": "{label} überschreiben",
    (
        "finish {label}: take out 'initial_state: false', which an interrupted "
        "restore leaves behind"
    ): (
        "{label} fertigstellen: „initial_state: false“ herausnehmen, das ein "
        "abgebrochenes Zurückspielen zurücklässt"
    ),
    (
        "{label} names entities whose ID changes with the restore. Please check "
        "it: {names}"
    ): (
        "{label} verwendet Entitäten, deren ID sich durch das Zurückspielen "
        "ändert. Bitte prüfen: {names}"
    ),
    "{old} → {new}, {old} is another entity then": (
        "{old} → {new}, {old} ist danach eine andere Entität"
    ),
    "Automations/scripts/scenes written": "Automationen/Skripte/Szenen geschrieben",
    "write {label}": "{label} schreiben",
    "repair references in {label}": "{label} Verweise reparieren",
    "Timer": "Timer",
    "Routing": "Routing",
    "LED channel": "LED-Kanal",
    "LED colour": "LED-Farbe",
    "Channel 1": "Kanal 1",
    "Channel 2": "Kanal 2",
    "Channel 1 + 2": "Kanal 1 + 2",
    "Inactive": "Inaktiv",
    "Trailing edge": "Phasenabschnitt",
    "Leading edge": "Phasenanschnitt",
    "Both": "Beide",
    "Green": "Grün",
    "Off": "Aus",
    "Red": "Rot",
    "Bottom on": "Unten EIN",
    "Toggle": "Umschalten",
    "Top on": "Oben EIN",
    "States: yes": "Zustände: ja",
    "States: no": "Zustände: nein",
    "see the Home Assistant log": "siehe Home-Assistant-Protokoll",
    "{label}: the backup does not say what {names} were set to, please check.": "{label}: In der Sicherung steht nicht, wie {names} eingestellt war, bitte prüfen.",
    "{label}: {names} differ from the backup and cannot be set here, please check.": "{label}: {names} weicht von der Sicherung ab und lässt sich hier nicht setzen, bitte prüfen.",
    "{entity_id}: its own area was not accepted, set the area on the device ({err})": "{entity_id}: Der eigene Bereich wurde nicht angenommen, bitte den Bereich am Gerät setzen ({err})",
    "Area '{name}': its sensor {entity_id} does not exist.": "Bereich '{name}': Der Sensor {entity_id} ist nicht vorhanden.",
    "Area '{name}': set {names}": "Bereich '{name}': {names} setzen",
    "Area sensors set": "Sensoren von Bereichen gesetzt",
    "Automations turned off": "Automationen ausgeschaltet",
    "turn off {label}, as in the backup": "{label} ausschalten, wie in der Sicherung",
    "Automations turned on": "Automationen eingeschaltet",
    "turn on {label}, as in the backup": "{label} einschalten, wie in der Sicherung",
    "{label}: could not be turned on ({err})": "{label}: ließ sich nicht einschalten ({err})",
    "{label}: could not be turned off ({err})": "{label}: ließ sich nicht ausschalten ({err})",
    "{label}: could not be loaded again ({err})": "{label}: ließ sich nicht neu laden ({err})",
    "{label} is off, in the backup it was on.": "{label} ist aus, in der Sicherung war sie an.",
    "{label} is on, in the backup it was off.": "{label} ist an, in der Sicherung war sie aus.",
    "'{name}' is not created: another one was given this name after the backup, please check.": "'{name}' wird nicht angelegt: Der Name wurde nach der Sicherung anderweitig vergeben, bitte prüfen.",
    "'{current}' cannot get its name '{name}' back: another one has it now, please check.": "'{current}' kann nicht wieder '{name}' heißen: Der Name ist inzwischen anderweitig vergeben, bitte prüfen.",
    "{label} is not created: there is another one with this title and other options, please check.": "{label} wird nicht angelegt: Es gibt einen anderen mit diesem Titel und anderen Einstellungen, bitte prüfen.",
    "{label} is in YAML now and is not changed. The backup has a version of it that was made in Home Assistant.": "{label} liegt jetzt in YAML und wird nicht geändert. Die Sicherung enthält eine Fassung, die in Home Assistant angelegt war.",
    "Floors, labels, categories, areas updated": "Etagen, Labels, Kategorien, Bereiche angepasst",
    "set '{name}' back to the backup: {names}": "'{name}' auf den Stand der Sicherung setzen: {names}",
    "Not backed up, because they are in YAML files that Home Assistant does not edit: {names}": "Nicht gesichert, weil sie in YAML-Dateien stehen, die Home Assistant nicht bearbeitet: {names}",
    "Not backed up, because Home Assistant could not read them (HTTP {status}): {names}. A !secret in the same file is a common reason.": "Nicht gesichert, weil Home Assistant sie nicht lesen konnte (HTTP {status}): {names}. Oft liegt es an einem !secret in derselben Datei.",
    "{label}: the ID {wanted} is already taken, it will get another one. Existing automations and dashboards stay with {wanted}, please check.": "{label}: Die ID {wanted} ist schon vergeben, es wird eine andere. Vorhandene Automationen und Dashboards bleiben bei {wanted}, bitte prüfen.",
    "{entity_id} is not created: there is another helper named '{name}' with other values, please check.": "{entity_id} wird nicht angelegt: Es gibt einen anderen Helfer namens '{name}' mit anderen Werten, bitte prüfen.",
    "{label}: title, now '{title}'": "{label}: Titel, jetzt '{title}'",
    "{label}: set {names}": "{label}: {names} setzen",
    "Choose another device as the replacement.": "Wähle ein anderes Gerät als Ersatz.",
    "Left alone, because nothing could be written to the replacement.": "Nicht angefasst, weil auf den Ersatz nichts geschrieben werden konnte.",
    "Nothing could be backed up, see the log.": "Es ließ sich nichts sichern, siehe Protokoll.",
    "Only actuators can be replaced here.": "Hier lassen sich nur Geräte ersetzen, die schalten, dimmen oder Jalousien fahren.",
    "Set the repeater mode by hand: {value}.": "Repeater-Modus von Hand einstellen: {value}.",
    "The devices have different firmware (old: {old}, new: {new}). Settings can have another meaning. Look at the values closely.": "Die Geräte haben unterschiedliche Firmware (alt: {old}, neu: {new}). Einstellungen können etwas anderes bedeuten. Sieh dir die Werte genau an.",
    "The entities were already taken over.": "Die Entitäten wurden schon übernommen.",
    "{count} entity IDs stay as they are, with name, area, history and automations": "{count} Entity-IDs bleiben, mit Name, Bereich, Verlauf und Automationen",
    "The entities in Home Assistant are taken over.": "Die Entitäten in Home Assistant werden übernommen.",
    "The gateway could not be loaded again right away. Home Assistant keeps trying; if it stays like this, reload the integration.": "Das Gateway ließ sich nicht sofort wieder laden. Home Assistant versucht es weiter. Bleibt es so, lade die Integration neu.",
    "The gateway could not be unloaded in Home Assistant.": "Das Gateway ließ sich in Home Assistant nicht entladen.",
    "The helper “{name}” is built on an entity of the replacement that would go. Change or delete it first, then check again.": "Der Helfer „{name}“ baut auf einer Entität des Ersatzes auf, die wegfallen würde. Ändere oder lösche ihn zuerst und prüfe dann neu.",
    "The old device is not in Home Assistant, so there are no entity IDs to take over.": "Das alte Gerät ist nicht in Home Assistant, deshalb gibt es keine Entity-IDs zu übernehmen.",
    "The old device is still at the gateway. Delete it there once everything works, else it gets new entities in Home Assistant.": "Das alte Gerät ist noch im Gateway. Lösche es dort, sobald alles läuft, sonst bekommt es in Home Assistant neue Entitäten.",
    "The replacement is not at the gateway. Learn it in first.": "Der Ersatz ist nicht im Gateway. Lerne ihn zuerst an.",
    "The replacement is the successor model. Name and links are transferred, settings are not: it has other ones. Before you switch it on, check that its dimming principle and load limits suit your lamps, and set it up with the help of the values listed below.": "Der Ersatz ist das Nachfolgemodell. Name und Verknüpfungen werden übernommen, die Einstellungen nicht: Er hat andere. Prüfe vor dem Einschalten, ob Dimmprinzip und Lastgrenzen zu deinen Lampen passen, und stelle ihn anhand der unten genannten Werte ein.",
    "The replacement was already there when the backup was made. Its name is overwritten, its links stay.": "Der Ersatz war beim Sichern schon da. Sein Name wird überschrieben, seine Verknüpfungen bleiben.",
    "The old device had {name} = {value}. Set what fits at the replacement.": "Beim alten Gerät galt {name} = {value}. Stelle beim Ersatz ein, was dazu passt.",
    "The rocker at the old device was linked itself. The one at the replacement uses another profile. Please link it by hand.": "Die Wippe am alten Gerät war selbst verknüpft. Die am Ersatz nutzt ein anderes Profil. Bitte verknüpfe sie von Hand.",
    "{describe_link}: the replacement does not use this profile. Please link it by hand.": "{describe_link}: Der Ersatz nutzt dieses Profil nicht. Bitte verknüpfe ihn von Hand.",
    "The successor model has no counterpart for these entities so far: {entities}. If they stay unavailable and you do not want to go back, delete them in Home Assistant.": "Das Nachfolgemodell hat für diese Entitäten bisher kein Gegenstück: {entities}. Bleiben sie nicht verfügbar und willst du nicht zurück, lösche sie in Home Assistant.",
    "The replacement is of another type. Nothing can be transferred.": "Der Ersatz ist ein anderer Gerätetyp. Es lässt sich nichts übertragen.",
    "The replacement was already there when the backup was made. Its name and settings are overwritten, its links stay.": "Der Ersatz war beim Sichern schon da. Sein Name und seine Einstellungen werden überschrieben, seine Verknüpfungen bleiben.",
    "{describe_link} has unknown details. Please link the replacement by hand.": "{describe_link} enthält unbekannte Angaben. Bitte verknüpfe den Ersatz von Hand.",
    "The old device was linked with the replacement itself. That link is not transferred.": "Das alte Gerät war mit dem Ersatz selbst verknüpft. Diese Verknüpfung wird nicht übertragen.",
    "The name “{name}” still belongs to the old device, and the gateway allows each name only once. Delete the old device at the gateway, then choose the same two actuators here again: the name is written then.": "Den Namen „{name}“ hat noch das alte Gerät, und das Gateway lässt jeden Namen nur einmal zu. Lösche das alte Gerät im Gateway und wähle hier dann dieselben zwei Geräte noch einmal: Dann wird der Name geschrieben.",
    "The name “{name}” belongs to {device}, and the gateway allows each name only once. Rename that device, then choose the same two actuators here again.": "Den Namen „{name}“ hat schon {device}, und das Gateway lässt jeden Namen nur einmal zu. Benenne dieses Gerät um und wähle hier dann dieselben zwei Geräte noch einmal.",
    "The replacement is still linked with the old device. Remove that link by hand.": "Der Ersatz ist noch mit dem alten Gerät verknüpft. Entferne diese Verknüpfung von Hand.",
    "{entity_id} comes from an earlier version and has no counterpart at the replacement. Delete it in Home Assistant, then check again.": "{entity_id} stammt aus einer früheren Version und hat beim Ersatz kein Gegenstück. Lösche die Entität in Home Assistant und prüfe dann noch einmal.",
    "{entity_id} already has the ID that {other} would get. Nothing was changed.": "{entity_id} hat schon die ID, die {other} bekäme. Es wurde nichts geändert.",
    "{describe_link}: now {name}": "{describe_link}: jetzt {name}",
    "{name} already uses the replacement under its present ID. Please adjust it afterwards.": "{name} nutzt den Ersatz schon unter seiner jetzigen ID. Bitte passe das danach an.",
    "This device has no settings that can be copied to another one.": (
        "Dieses Gerät hat keine Einstellungen, die sich auf ein anderes kopieren lassen."
    ),
    "Please read the settings again first.": "Bitte lies die Einstellungen zuerst neu ein.",
    "Select at least one setting.": "Wähle mindestens eine Einstellung aus.",
    "A selected setting does not exist any more.": (
        "Eine ausgewählte Einstellung gibt es nicht mehr."
    ),
    "The settings come from this device itself.": (
        "Die Einstellungen stammen von diesem Gerät selbst."
    ),
    "This is not a device of the same type that can be written to. "
    "Nothing is written.": (
        "Das ist kein Gerät vom gleichen Typ, das sich beschreiben lässt. "
        "Es wird nichts geschrieben."
    ),
    # Project file of the ConfigTool
    "More than once in the file, only the first one was compared: {names}": (
        "Mehrfach in der Datei, verglichen wurde nur der erste Eintrag: {names}"
    ),
    "Planned in the file, but without a device ID and so not compared: {names}": (
        "In der Datei geplant, aber ohne Geräte-ID und deshalb nicht verglichen: "
        "{names}"
    ),
    "Rocker of a linked button": "Wippe eines verknüpften Tasters",
    "Rocker of {device}": "Wippe von {device}",
    "Settings that cannot be compared, at least for some devices: {names}": (
        "Diese Einstellungen lassen sich nicht oder nicht bei allen Geräten "
        "vergleichen: {names}"
    ),
    "This gateway is not in the project file. The file probably belongs to another gateway. Check that you chose the right file.": (
        "Dieses Gateway steht nicht in der Projektdatei. Die Datei gehört wahrscheinlich zu einem anderen Gateway. Prüfe, ob du die richtige Datei ausgewählt hast."
    ),
    "The file holds only a number for the rocker. Check this one in the ConfigTool.": (
        "In der Datei steht für die Wippe nur eine Nummer. Schau hier zur Sicherheit "
        "im ConfigTool nach."
    ),
    "The file comes from a ConfigTool version whose format this page does not know yet. The comparison may be incomplete.": (
        "Die Datei stammt aus einer ConfigTool-Version, deren Format diese Seite noch nicht kennt. Der Vergleich kann deshalb unvollständig sein."
    ),
    "The gateway does not say when it got this.": (
        "Das Gateway gibt nicht an, von wann dieser Wert ist."
    ),
    "The gateway got this on {when}, before the date of the file. The device may have "
    "another value by now.": (
        "Der Wert im Gateway ist vom {when} und damit älter als die Datei. Im Gerät "
        "kann inzwischen etwas anderes stehen."
    ),
    "The project file could not be read.": (
        "Die Projektdatei konnte nicht gelesen werden."
    ),
    "{part}: not stored on the gateway": "{part}: im Gateway nicht gespeichert",
    "This template is damaged.": ("Diese Vorlage ist beschädigt."),
    "This template no longer exists.": ("Diese Vorlage gibt es nicht mehr."),
    "The templates cannot be read. See the Home Assistant log.": (
        "Die Vorlagen lassen sich nicht lesen. Mehr steht im Home-Assistant-Protokoll."
    ),
    "There is already a template named “{name}”.": (
        "Es gibt schon eine Vorlage namens „{name}“."
    ),
    "There are too many templates. Delete one that you do not need.": (
        "Es gibt zu viele Vorlagen. Lösche eine, die du nicht brauchst."
    ),
    "Give the template a name.": ("Gib der Vorlage einen Namen."),
    "The name can have at most {number} characters.": (
        "Der Name darf höchstens {number} Zeichen haben."
    ),
    "This template is for another type of device. Nothing is saved.": (
        "Diese Vorlage ist für einen anderen Gerätetyp. Es wird nichts gespeichert."
    ),
    "No device of this type answers right now, so new values cannot be checked. Nothing is saved.": (
        "Gerade antwortet kein Gerät von diesem Typ, deshalb lassen sich neue Werte nicht prüfen. Es wird nichts gespeichert."
    ),
    "{name} = {value}: devices of this type do not accept this. Nothing is saved.": (
        "{name} = {value}: Geräte von diesem Typ nehmen das nicht an. Es wird nichts gespeichert."
    ),
    "Templates for settings": ("Vorlagen für Einstellungen"),
    "Template '{name}'": ("Vorlage '{name}'"),
    "Templates created": ("Vorlagen angelegt"),
    "Templates overwritten": ("Vorlagen überschrieben"),
    "create template '{name}'": ("Vorlage '{name}' anlegen"),
    "overwrite template '{name}'": ("Vorlage '{name}' überschreiben"),
    "{label}: another template has this name now. Rename one of them by hand.": (
        "{label}: So heißt inzwischen eine andere Vorlage. Bitte eine von beiden von Hand umbenennen."
    ),
    "The backup is damaged (setting_templates).": (
        "Die Sicherung ist beschädigt (setting_templates)."
    ),
    "This device is not being set up any more.": (
        "Dieses Gerät wird nicht mehr eingerichtet."
    ),
    "The gateway did not take the name: {err}": (
        "Das Gateway hat den Namen nicht angenommen: {err}"
    ),
    "The gateway did not take it over: {err}": (
        "Das Gateway hat es nicht übernommen: {err}"
    ),
    "The name for the gateway can have up to 60 letters without accents, digits, “-” and “_”.": (
        "Der Name fürs Gateway darf bis zu 60 Zeichen haben: Buchstaben ohne Umlaute, Ziffern, „-“ und „_“."
    ),
    "The gateway has answered, but it does not list the new name.": (
        "Das Gateway hat geantwortet, zeigt den neuen Namen aber nicht an."
    ),
    "The gateway is still reading in this device. Wait about a minute, then try again.": (
        "Das Gateway liest dieses Gerät noch ein. Warte etwa eine Minute und versuch es dann noch einmal."
    ),
    "This area no longer exists.": ("Diesen Bereich gibt es nicht mehr."),
    "The gateway has not read the settings of this device yet. Wait about a minute, then try again.": (
        "Das Gateway hat die Einstellungen dieses Geräts noch nicht gelesen. Warte etwa eine Minute und versuch es dann noch einmal."
    ),
    "The device is taken over, but it kept its old name.": (
        "Das Gerät ist übernommen, hat aber seinen alten Namen behalten."
    ),
    "Another device on the gateway is already named “{name}”. Please choose another name.": (
        "Am Gateway heißt schon ein anderes Gerät „{name}“. Bitte nimm einen anderen Namen."
    ),
    "This device has no settings that can be changed here.": (
        "Dieses Gerät hat keine Einstellungen, die sich hier ändern lassen."
    ),
    "The gateway is still reading in the device. That takes about a minute, then it appears in Home Assistant.": (
        "Das Gateway liest das Gerät noch ein. Das dauert etwa eine Minute, dann erscheint es in Home Assistant."
    ),
    "The gateway stopped answering after the request. Whether it took it over is unknown. Wait a moment, then open “Name and room” again.": (
        "Das Gateway hat nach der Anfrage nicht mehr geantwortet. Ob es sie übernommen hat, ist unklar. Warte einen Moment und öffne dann noch einmal „Name und Raum“."
    ),
    "all blinds up": "Alle Jalousien hoch",
    "all blinds down": "Alle Jalousien runter",
    "only when dark": "Nur wenn es dunkel ist",
    "on at motion": "Bei Bewegung einschalten",
    "All {number} places for buttons and sensors are taken. Remove a link first.": "Alle {number} Plätze für Taster und Sensoren sind belegt. Entferne zuerst eine Verknüpfung.",
    "Another sensor already decides whether it is dark enough. Only one can.": "Ob es dunkel genug ist, entscheidet bei diesem Gerät schon ein anderer Sensor. Das kann nur einer.",
    "This is the first link of this device. The page cannot take it back completely: it writes no empty list, because some devices may answer wrongly after that. Only the OPUS ConfigTool can remove the last link.": "Das ist die erste Verknüpfung dieses Geräts. Die Seite kann sie nicht ganz zurücknehmen: Eine leere Liste schreibt sie nicht, weil manche Geräte danach falsch antworten könnten. Die letzte Verknüpfung entfernt nur das OPUS ConfigTool.",
    "The wall switch or sensor is not known any more.": "Der Taster oder Sensor ist nicht mehr bekannt.",
    "An address has eight characters, 0 to 9 and A to F, as on its label.": "Eine Adresse hat acht Zeichen, 0 bis 9 und A bis F, so wie auf dem Aufkleber.",
    "This is the address of a gateway, not of a wall switch.": "Das ist die Adresse eines Gateways, nicht die eines Tasters.",
    "This device cannot be linked to this wall switch or sensor.": "Dieses Gerät lässt sich mit diesem Taster oder Sensor nicht verknüpfen.",
    "This device does not know this function: {name}": "Diese Funktion kennt das Gerät nicht: {name}",
    "This device does not know this rocker.": "Diese Wippe kennt das Gerät nicht.",
    "This device only knows rocker A and B.": "Dieses Gerät kennt nur Wippe A und B.",
    "Choose a rocker of the wall switch.": "Wähle eine Wippe des Tasters.",
    "The channels of this device are not as expected.": "Die Kanäle dieses Geräts sind anders als erwartet.",
    "This device cannot be linked to a wall switch or sensor.": "Dieses Gerät lässt sich nicht mit einem Taster oder Sensor verknüpfen.",
    "A device was selected twice.": "Ein Gerät ist doppelt ausgewählt.",
    "A device cannot be linked to its own buttons.": "Ein Gerät lässt sich nicht mit seinen eigenen Tasten verknüpfen.",
    "Only switches and sockets have these settings.": "Diese Einstellungen haben nur Schalter und Steckdosen.",
    "This device cannot be written to.": "Auf dieses Gerät lässt sich nicht schreiben.",
    "What this device accepts cannot be read: {err}": "Was dieses Gerät annimmt, lässt sich nicht lesen: {err}",
}
