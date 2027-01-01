/**
 * Backup tab: what its parts share. Constants, texts, symbols and
 * helpers, without the page itself.
 */

const PREFIX = "opus_greennet/config_backup";
const VIEW_URL = "/api/opus_greennet/config_backup";
// The page, and this tab on it.
const BRIDGE_URL = "/opus-backup";
const PAGE_URL = `${BRIDGE_URL}/backup`;
const TITLE = "Opus GreenNet Bridge";
// The view with the changes between two backups has a file and an address of its own.
const HISTORY = "history";
const HISTORY_URL = new URL(`opus-backup-history.js${new URL(import.meta.url).search}`, import.meta.url);
// So has the one that copies settings from one device to others.
const COPY = "copy";
const COPY_URL = new URL(`opus-settings-copy.js${new URL(import.meta.url).search}`, import.meta.url);
// So has the one that links wall switches and sensors to devices.
const LINKS = "link";
const LINKS_URL = new URL(`opus-link-edit.js${new URL(import.meta.url).search}`, import.meta.url);
// So has the comparison with a project file of the ConfigTool.
const PROJECT = "project";
const PROJECT_URL = new URL(`opus-project-file.js${new URL(import.meta.url).search}`, import.meta.url);
// And the one that guides through setting up a new actuator.
const SETUP = "setup";
// The way to replacing a device starts with choosing a backup.
const REPLACE = "replace";
// So does the emergency sheet.
const SHEET = "sheet";
const SETUP_URL = new URL(`opus-device-setup.js${new URL(import.meta.url).search}`, import.meta.url);
const MAX_UPLOAD = 64 * 1024 * 1024;
const LIST_LENGTH = 5;
const RETRIES = 40;
const RETRY_MS = 3000;
// A gateway that fails later is noticed after this time.
const WATCH_MS = 30000;

/** What a job is called while it runs, when it is done and when it failed. */
const JOBS = {
  create_all: ["Backing up everything", "Everything is backed up", "Backup failed"],
  create: ["Backing up Home Assistant", "Home Assistant is backed up", "Backup failed"],
  compare: ["Comparing", "Compared", "Comparison failed"],
  check: ["Checking", "Checked", "Check failed"],
  restore: ["Restoring", "Restored", "Restore failed"],
  gateway_create: ["Backing up the gateway", "The gateway is backed up", "Backup failed"],
  gateway_check: ["Checking the devices", "Checked", "Check failed"],
  gateway_restore: ["Writing to the gateway", "Written back", "Writing back failed"],
  copy_read: ["Reading the settings", "The settings are read", "Reading failed"],
  copy_check: ["Checking the devices", "Checked", "Check failed"],
  copy_restore: ["Copying settings", "Copying finished", "Copying failed"],
  link_check: ["Checking the links", "Checked", "Check failed"],
  link_restore: ["Writing the links", "The links are written", "Writing failed"],
  // The same job while an actuator is set up: nothing was copied there.
  setup_copy_restore: ["Writing the settings", "The settings are written", "Writing failed"],
};

/** Where the data travels while a job runs: from and to, each as icon and name. Checks move nothing. */
const AT_HOME = ["mdi:home-assistant", "Home Assistant"];
const AT_GATEWAY = ["mdi:router-wireless", "Gateway"];
const AT_DEVICES = ["mdi:lightbulb-group-outline", "Devices"];
const AT_BACKUP = ["mdi:archive-lock-outline", "Backup"];
const FLOWS = {
  create_all: [["mdi:home-automation", "Home Assistant and gateway"], AT_BACKUP],
  create: [AT_HOME, AT_BACKUP],
  restore: [AT_BACKUP, AT_HOME],
  gateway_create: [AT_GATEWAY, AT_BACKUP],
  gateway_restore: [AT_BACKUP, AT_GATEWAY],
  copy_read: [AT_DEVICES, AT_GATEWAY],
  copy_restore: [AT_GATEWAY, AT_DEVICES],
  link_restore: [AT_GATEWAY, AT_DEVICES],
};
/** Commands of a user that start such a job. */
const STARTS = new Set(["create", "create_all", "restore", "gateway_create", "gateway_restore", "copy_read"]);
const FLOW_MS = 1800;
const POP_MS = 500;

/** Parts of a Home Assistant backup that can be left out. */
const PARTS = {
  helpers: "Helpers",
  configs: "Automations, scripts, scenes",
  dashboards: "Dashboards",
};

/** What a check without the password can tell: whether that is good, and the text. */
const CHECKS = {
  signed: [true, "The content is undamaged. Whether your password opens it only shows when you open it."],
  readable: [true, "The file can be read and its structure is right. It is not signed, so a changed value would not be noticed."],
  unknown: [false, "Whether this file is undamaged only shows when you open it: it has a password of its own and no signature."],
};

/** German texts; the English ones are in the code. */
const GERMAN = {
  "Backup": "Sicherung",
  "Devices": "Geräte",
  "Home Assistant and gateway": "Home Assistant und Gateway",
  "{done} of {all}": "{done} von {all}",
  "Gateway": "Gateway",
  "Home Assistant": "Home Assistant",
  "The content is undamaged. Whether your password opens it only shows when you open it.": "Der Inhalt ist unbeschädigt. Ob dein Passwort sie öffnet, zeigt sich erst beim Öffnen.",
  "The file can be read and its structure is right. It is not signed, so a changed value would not be noticed.": "Die Datei ist lesbar und richtig aufgebaut. Sie hat keine Unterschrift, ein veränderter Wert würde also nicht auffallen.",
  "Whether this file is undamaged only shows when you open it: it has a password of its own and no signature.": "Ob diese Datei unbeschädigt ist, zeigt sich erst beim Öffnen: Sie hat ein eigenes Passwort und keine Unterschrift.",
  "Encrypted. You need your password to open it.": "Verschlüsselt. Zum Öffnen brauchst du dein Passwort.",
  "Not encrypted, because no password is set yet.": "Nicht verschlüsselt, weil noch kein Passwort festgelegt ist.",
  "A copy on the network storage stays there.": "Eine Kopie auf dem Netzwerkspeicher bleibt dort.",
  "Copy on a network storage": "Kopie auf einem Netzwerkspeicher",
  "Not available here. It needs Home Assistant OS, which connects the network storage.": "Hier nicht verfügbar. Dafür braucht es Home Assistant OS, das den Netzwerkspeicher verbindet.",
  "Off. Copies every encrypted backup to a network storage that is set up in Home Assistant.": "Aus. Kopiert jede verschlüsselte Sicherung auf einen Netzwerkspeicher, der in Home Assistant eingerichtet ist.",
  "Copying to {storage} …": "Wird auf {storage} kopiert …",
  "Not everything is on {storage}: {error}": "Auf {storage} fehlt noch etwas: {error}",
  "Not on {storage} yet: {number}": "Noch nicht auf {storage}: {number}",
  "All encrypted backups are on {storage}.": "Alle verschlüsselten Sicherungen liegen auf {storage}.",
  "Nothing was changed in your backups here. The page tries again on its own.": "An deinen Sicherungen hier wurde nichts geändert. Die Seite versucht es von selbst wieder.",
  "Older backups that are not encrypted are not copied.": "Ältere, unverschlüsselte Sicherungen werden nicht kopiert.",
  "Backups of Home Assistant are not copied, because they are not encrypted without a password.": "Sicherungen von Home Assistant werden nicht kopiert, weil sie ohne Passwort nicht verschlüsselt sind.",
  "Change storage": "Speicher ändern",
  "Choose storage": "Speicher auswählen",
  "Bring back from there": "Von dort zurückholen",
  "Copy now": "Jetzt kopieren",
  "No copy": "Keine Kopie",
  "Network storage": "Netzwerkspeicher",
  "read-only": "nur lesbar",
  "usage “Backup”, only for the backups of Home Assistant itself": "Verwendung „Backup“, nur für die eigenen Backups von Home Assistant",
  "usage “Media”, which every user can browse": "Verwendung „Medien“, die jeder Benutzer durchsuchen kann",
  "There is no network storage with the usage “Share” yet.": "Es gibt noch keinen Netzwerkspeicher mit der Verwendung „Freigabe“.",
  "You add one in Home Assistant under Settings > System > Storage. Choose “Share” as the usage.": "Du legst ihn in Home Assistant unter Einstellungen > System > Speicher an. Wähle als Verwendung „Freigabe“.",
  "Cannot be used for this:": "Dafür nicht nutzbar:",
  "Every encrypted backup is copied to the folder “opus_greennet_backups” there and checked. If the storage is off, the copy is made up for later. Old automatic backups are tidied up there as well, other files are never touched.": "Jede verschlüsselte Sicherung wird dort in den Ordner „opus_greennet_backups“ kopiert und geprüft. Ist der Speicher aus, wird die Kopie später nachgeholt. Alte automatische Sicherungen werden auch dort aufgeräumt, andere Dateien nie angefasst.",
  "is here": "ist hier",
  "Bring back from the network storage": "Vom Netzwerkspeicher zurückholen",
  "These backups are only on the network storage. Bring one back to open it here. It opens with the password it was made with.": "Diese Sicherungen liegen nur auf dem Netzwerkspeicher. Hole eine zurück, um sie hier zu öffnen. Sie öffnet sich mit dem Passwort, mit dem sie gemacht wurde.",
  "There is no backup on the network storage that is not here as well.": "Auf dem Netzwerkspeicher liegt keine Sicherung, die nicht auch hier ist.",
  "Copies on the network storage are renewed. Those that are only there keep the old password.": "Kopien auf dem Netzwerkspeicher werden erneuert. Solche, die nur noch dort liegen, behalten das alte.",
  "Automatic backup": "Automatische Sicherung",
  "Back up after changes": "Nach Änderungen sichern",
  "There is no fixed schedule. A backup is only made if something was changed on the gateway:": "Es gibt keinen festen Zeitplan. Gesichert wird nur, wenn sich am Gateway etwas geändert hat:",
  "a device is new": "ein Gerät ist neu",
  "a device was removed": "ein Gerät wurde entfernt",
  "name, room, settings, links or repeater mode of a device were changed": "Name, Raum, Einstellungen, Verknüpfungen oder Repeater-Modus eines Geräts wurden geändert",
  "the gateway has another firmware": "das Gateway hat eine andere Firmware",
  "If nothing was changed, nothing is backed up.": "Hat sich nichts geändert, wird nichts gesichert.",
  "Time of the nightly comparison": "Uhrzeit des nächtlichen Vergleichs",
  "Then the page looks, without any radio query, whether something was changed. Best after 5 o'clock: around 4 the gateway reads all actuators itself.": "Dann schaut die Seite ohne Funkabfrage nach, ob sich etwas geändert hat. Am besten nach 5 Uhr: Gegen 4 Uhr liest das Gateway selbst alle Geräte ein.",
  "Tidy up old backups (keep the last {last}, and one per month for {months} months)": "Alte Sicherungen aufräumen (die letzten {last} behalten, dazu eine je Monat für {months} Monate)",
  "This only decides which old automatic backups are deleted. It does not make any backup.": "Das regelt nur, welche alten automatischen Sicherungen gelöscht werden. Gesichert wird dadurch nichts.",
  "Keep the last automatic backups": "So viele automatische Sicherungen behalten",
  "Also keep one per month, for so many months": "Dazu eine pro Monat, so viele Monate lang",
  "Only automatic backups are tidied up. Those you made or uploaded are never deleted.": "Aufgeräumt werden nur automatische Sicherungen. Was du selbst gesichert oder hochgeladen hast, wird nie gelöscht.",
  "The next automatic backup would delete: {backups}": "Die nächste automatische Sicherung würde löschen: {backups}",
  "The next automatic backup would delete nothing.": "Die nächste automatische Sicherung würde nichts löschen.",
  "Back up by hand as well: before an update of the gateway or of Home Assistant, and before you delete a device or learn one in. Best with “Thorough backup”, which also reads heating calendars.": "Sichere zusätzlich von Hand: vor einem Update von Gateway oder Home Assistant und bevor du ein Gerät löschst oder anlernst. Am besten mit „Gründlich sichern“, das liest auch Heizkalender.",
  "Save": "Speichern",
  "Enter whole numbers: 1 to 50 backups and 0 to 24 months.": "Bitte ganze Zahlen: 1 bis 50 Sicherungen und 0 bis 24 Monate.",
  "Enter a time.": "Gib eine Uhrzeit ein.",
  "Warn about unexpected changes": "Bei unerwarteten Änderungen warnen",
  "Tells you if a device is new or missing, or if its name, room, settings or links are not as you confirmed them. What you change on this page counts as wanted. When you switch it on, the present state counts as confirmed.": "Meldet, wenn ein Gerät neu ist oder fehlt oder wenn Name, Raum, Einstellungen oder Verknüpfungen nicht mehr so sind, wie du sie bestätigt hast. Was du auf dieser Seite änderst, gilt als gewollt. Beim Einschalten gilt der jetzige Stand als bestätigt.",
  "Unexpected changes": "Unerwartete Änderungen",
  "This differs from the state you confirmed last. “What changed” shows old and new values if there is a backup from before and after.": "Das weicht von dem Stand ab, den du zuletzt bestätigt hast. Alte und neue Werte zeigt „Was sich geändert hat“, wenn es eine Sicherung von vorher und nachher gibt.",
  "This is wanted": "Ist gewollt",
  "All of this is wanted": "Alles ist gewollt",
  "{name}: this is wanted": "{name}: Ist gewollt",
  "Automatic backup is off": "Automatische Sicherung ist aus",
  "Automatic backup after changes, next look {when}": "Automatische Sicherung nach Änderungen, nächster Blick {when}",
  "Tomorrow, {time}": "Morgen, {time}",
  "Last look {when}: {result}": "Letzter Blick {when}: {result}",
  "nothing changed": "nichts geändert",
  "backed up": "gesichert",
  "nothing changed, the last backup is still incomplete": "nichts geändert, die letzte Sicherung ist weiter unvollständig",
  "backed up, incomplete": "gesichert, aber unvollständig",
  "failed: {error}": "fehlgeschlagen: {error}",
  "new: {names}": "neu: {names}",
  "removed: {names}": "entfernt: {names}",
  "changed: {names}": "geändert: {names}",
  "firmware {old}, now {new}": "Firmware {old}, jetzt {new}",
  "{number} more": "{number} weitere",
  "automatic": "automatisch",
  "Replace an actuator": "Defektes Gerät austauschen",
  "For a broken actuator with a new one in its place: transfers name, settings and links, and in Home Assistant the entity IDs.":
    "Für ein defektes Gerät, an dessen Stelle ein neues sitzt: überträgt Name, Einstellungen und Verknüpfungen, in Home Assistant auch die Entity-IDs.",
  "Choose": "Auswählen",
  "Replace": "Ersetzen",
  "Replace now?": "Jetzt ersetzen?",
  "Old device: {name}": "Altes Gerät: {name}",
  "Replacement: {name}": "Ersatz: {name}",
  "Home Assistant: the replacement goes on with the entities of the old device": "Home Assistant: Der Ersatz führt die Entitäten des alten Geräts weiter",
  "Home Assistant: the old device gets its entities back": "Home Assistant: Das alte Gerät bekommt seine Entitäten zurück",
  "{count} entity IDs stay as they are, with name, area, history and automations": "{count} Entity-IDs bleiben, mit Name, Bereich, Verlauf und Automationen",
  "{count} entities made for the other device in the meantime go": "{count} zwischenzeitlich für das andere Gerät angelegte Entitäten fallen weg",
  "The gateway is loaded again in Home Assistant for this. Its entities are unavailable for a moment.":
    "Dafür wird das Gateway in Home Assistant neu geladen. Seine Entitäten sind kurz nicht verfügbar.",
  "The entities were already taken over.": "Die Entitäten wurden schon übernommen.",
  "What could not be read is not written. Replace the same devices again later: only what is missing is written then.":
    "Was sich nicht lesen ließ, wurde nicht geschrieben. Ersetze später noch einmal dieselben Geräte, dann wird nur geschrieben, was noch fehlt.",
  "Make a new gateway backup now: this one still holds the old device.": "Sichere das Gateway jetzt neu: Diese Sicherung enthält noch das alte Gerät.",
  "In Home Assistant the old device gets its entities back.": "In Home Assistant bekommt das alte Gerät seine Entitäten zurück.",
  "Reading the settings": "Einstellungen werden gelesen",
  "The settings are read": "Einstellungen sind gelesen",
  "Reading failed": "Lesen fehlgeschlagen",
  "Checking the links": "Verknüpfungen werden geprüft",
  "Writing the links": "Verknüpfungen werden geschrieben",
  "The links are written": "Die Verknüpfungen sind geschrieben",
  "Link wall switches": "Taster verknüpfen",
  "Copying settings": "Einstellungen werden kopiert",
  "Copying finished": "Kopieren beendet",
  "Copying failed": "Kopieren fehlgeschlagen",
  "Writing the settings": "Einstellungen werden geschrieben",
  "The settings are written": "Die Einstellungen sind geschrieben",
  "Writing failed": "Schreiben fehlgeschlagen",
  "Set up a new actuator": "Neues Gerät einrichten",
  "Settings and templates": "Einstellungen übertragen",
  "Backing up Home Assistant": "Home Assistant wird gesichert",
  "Home Assistant is backed up": "Home Assistant ist gesichert",
  "Refresh": "Aktualisieren",
  "To: {gateway}": "An: {gateway}",
  "Only {gateway} is loaded in Home Assistant and will be backed up.": "Nur {gateway} ist in Home Assistant geladen und wird gesichert.",
  "Comparing …": "Wird verglichen …",
  "Backup failed": "Sichern fehlgeschlagen",
  "Comparing": "Wird verglichen",
  "Compared": "Verglichen",
  "Comparison failed": "Vergleichen fehlgeschlagen",
  "Checking": "Wird geprüft",
  "Checked": "Geprüft",
  "Check failed": "Prüfen fehlgeschlagen",
  "Restoring": "Wird zurückgespielt",
  "Restored": "Zurückgespielt",
  "Restore failed": "Zurückspielen fehlgeschlagen",
  "Backing up the gateway": "Gateway wird gesichert",
  "The gateway is backed up": "Gateway ist gesichert",
  "Checking the devices": "Geräte werden geprüft",
  "Writing to the gateway": "Wird ins Gateway geschrieben",
  "Written back": "Zurückgespielt",
  "Writing back failed": "Zurückspielen fehlgeschlagen",
  "Helpers": "Helfer",
  "Automations, scripts, scenes": "Automationen, Skripte, Szenen",
  "Names, areas, helpers, automations and dashboards around your OPUS devices. You need it when the gateway was deleted or replaced in Home Assistant.":
    "Namen, Bereiche, Helfer, Automationen und Dashboards rund um deine OPUS-Geräte. Brauchst du, wenn das Gateway in Home Assistant gelöscht oder getauscht wurde.",
  "What the gateway knows about each device. You need it when a device was deleted there. Name, settings and buttons come back. You set room, heating calendar and repeater by hand.":
    "Was das Gateway über jedes Gerät weiß. Brauchst du, wenn ein Gerät dort gelöscht wurde. Zurück kommen Name, Einstellungen und Taster. Raum, Heizkalender und Repeater stellst du von Hand ein.",
  "It is there as long as a gateway is set up. If you deleted the gateway, add it again. Your backups are kept.":
    "Sie ist da, solange ein Gateway eingerichtet ist. Hast du das Gateway gelöscht, füge es wieder hinzu. Deine Sicherungen bleiben erhalten.",
  "The backup is encrypted. You only need your password to open it.":
    "Die Sicherung wird verschlüsselt. Dein Passwort brauchst du erst zum Öffnen.",
  "Current password": "Aktuelles Passwort",
  "I have written the password down": "Ich habe mir das Passwort notiert",
  "Change password": "Passwort ändern",
  "Set password": "Passwort festlegen",
  "Enter the current password.": "Gib das aktuelle Passwort ein.",
  "Write the password down first.": "Notier dir zuerst das Passwort.",
  "The password is set.": "Das Passwort ist festgelegt.",
  "The password is changed.": "Das Passwort ist geändert.",
  "Backups with the new password: {number}.": "Sicherungen mit dem neuen Passwort: {number}.",
  "Backups that keep another password: {number}.": "Sicherungen, die ein anderes Passwort behalten: {number}.",
  "Set a password": "Passwort festlegen",
  "Start over with a new password": "Mit neuem Passwort neu anfangen",
  "You set this password once. After that backups run without it. You need it to open a backup or to write one back.":
    "Dieses Passwort legst du einmal fest. Danach laufen Sicherungen ohne Passwort. Du brauchst es, um eine Sicherung zu öffnen oder zurückzuspielen.",
  "The backups stored here get the new password. Files you downloaded keep the old one.":
    "Die hier gespeicherten Sicherungen bekommen das neue Passwort. Heruntergeladene Dateien behalten das alte.",
  "The backups made so far keep the old password. Without it they cannot be opened again.":
    "Die bisherigen Sicherungen behalten das alte Passwort. Ohne es lassen sie sich nicht mehr öffnen.",
  "Without this password no backup can be opened again. Nobody can reset it, and it is not stored anywhere. Write it down or keep it in a password manager.":
    "Ohne dieses Passwort lässt sich keine Sicherung mehr öffnen. Niemand kann es zurücksetzen, und es wird nirgends gespeichert. Schreib es auf oder leg es in einen Passwortmanager.",
  "Forgot the password?": "Passwort vergessen?",
  "The key for gateway backups cannot be read. Set a new password. Backups made before keep the old one.": "Der Schlüssel für Gateway-Sicherungen ist nicht lesbar. Lege ein neues Passwort fest. Frühere Sicherungen behalten das alte.",
  "Set a new password": "Neues Passwort festlegen",
  "{storage} (not available)": "{storage} (nicht verfügbar)",
  "This backup was made at another time than it was uploaded: {when}.": "Diese Sicherung wurde zu einem anderen Zeitpunkt gemacht als hochgeladen: {when}.",
  "Check again": "Erneut prüfen",
  "This backup was really made at another time: {when}. The file was renamed.": "Diese Sicherung ist in Wirklichkeit von einem anderen Zeitpunkt: {when}. Die Datei wurde umbenannt.",
  "Genuine: signed by your Home Assistant and unchanged.": "Echt: von deinem Home Assistant unterschrieben und unverändert.",
  "This backup has a password of its own: the one you typed when you made it.":
    "Diese Sicherung hat ein eigenes Passwort: das, das du beim Sichern eingegeben hast.",
  "Without HTTPS the password crosses your network unencrypted. Use one that you use nowhere else.":
    "Ohne HTTPS geht das Passwort unverschlüsselt durch dein Netz. Nimm eins, das du sonst nirgends nutzt.",
  "Turn on write access first: Settings > Devices & services > {title} > Configure > Write access to device settings.":
    "Schalte zuerst den Schreibzugriff ein: Einstellungen > Geräte & Dienste > {title} > Konfigurieren > Schreibzugriff auf Geräteeinstellungen.",
  "Stored in: {folder}": "Speicherort: {folder}",
  "At least {number} characters, please.": "Bitte mindestens {number} Zeichen.",
  "{gateway} connected": "{gateway} verbunden",
  "{gateway} not connected": "{gateway} nicht verbunden",
  "Last backup {when}": "Zuletzt {when}",
  "Show all {number}": "Alle {number} anzeigen",
  ", without {parts}": ", ohne {parts}",
  " and ": " und ",
  "Something is left for you to do.": "Etwas bleibt für dich zu tun.",
  "Not everything could be saved, see the log.": "Nicht alles ließ sich sichern, siehe Protokoll.",
  "Backups of Home Assistant and gateways are stored": "Sicherungen von Home Assistant und Gateways vorhanden",
  "Successful. Everything is there.": "Erfolgreich. Alles ist da.",
  "Successful, with a note. See the end of the log.": "Erfolgreich mit Hinweis. Er steht am Ende des Protokolls.",
  "Something is missing, see the end of the log. The rest is saved.": "Es fehlt etwas, siehe Ende des Protokolls. Der Rest ist gespeichert.",
  "{name} is missing on the gateway": "{name} fehlt am Gateway",
  "{number} devices are missing on the gateway": "{number} Geräte fehlen am Gateway",
  "Select {name}": "{name} auswählen",
  "{name} is missing on the gateway. Learn the device in first.":
    "{name} fehlt am Gateway. Lerne das Gerät zuerst an.",
  "{devices} selected": "{devices} ausgewählt",
  "device": "Gerät",
  "devices": "Geräte",
  "helper": "Helfer",
  "helpers": "Helfer",
  "automation or script": "Automation oder Skript",
  "automations and scripts": "Automationen und Skripte",
  "error": "Fehler",
  "errors": "Fehler",
  "Not confirmed yet": "Noch nicht bestätigt",
  "Not confirmed yet: {what}": "Noch nicht bestätigt: {what}",
  "This was to go from the backup to the device. The device has not confirmed it, for example because it was out of reach.":
    "Das sollte aus der Sicherung zurück zum Gerät. Das Gerät hat es nicht bestätigt, zum Beispiel weil es per Funk nicht erreichbar war.",
  "This was to be undone. The device has not confirmed it, for example because it was out of reach.":
    "Das sollte rückgängig gemacht werden. Das Gerät hat es nicht bestätigt, zum Beispiel weil es per Funk nicht erreichbar war.",
  "The page can look what is really still missing. Nothing is written for that.":
    "Die Seite kann nachsehen, was wirklich noch fehlt. Dabei wird nichts geschrieben.",
  "Do not remind me": "Nicht mehr erinnern",
  "Stop reminding you?": "Nicht mehr daran erinnern?",
  "Nothing changes on the device. The page only forgets that something was not confirmed. The backup stays.":
    "Am Gerät ändert sich nichts. Die Seite vergisst nur, dass etwas nicht bestätigt wurde. Die Sicherung bleibt.",
  "Not taken over yet:": "Noch nicht übernommen:",
  "Not written, because it could not be read:": "Nicht geschrieben, weil es sich nicht lesen ließ:",
  "Not everything can be written.": "Nicht alles lässt sich schreiben.",
  "Not everything can be written back.": "Nicht alles lässt sich zurückspielen.",
  "Not everything is confirmed yet.": "Noch ist nicht alles bestätigt.",
  "Not everything could be read.": "Nicht alles ließ sich lesen.",
  "What could not be read is not written. If the device was only out of radio reach, that can change within hours. The page remembers it: check again later.":
    "Was sich nicht lesen ließ, wird nicht geschrieben. War das Gerät nur per Funk nicht erreichbar, kann sich das in Stunden ändern. Die Seite merkt es sich: Prüfe später noch einmal.",
  "What could not be read is not written. The gateway lists a wrong secure code for {name}, so waiting will probably not help.":
    "Was sich nicht lesen ließ, wird nicht geschrieben. Das Gateway meldet für {name} einen falschen Sicherheitscode, Warten hilft dann wahrscheinlich nicht.",
  "See what is missing": "Nachsehen, was fehlt",
  "Do not remind me again: {name}": "Nicht mehr daran erinnern: {name}",
  "What has not arrived is remembered with this backup under “Not confirmed yet”, also after a restart. You can check and write it again there.":
    "Was nicht angekommen ist, steht bei dieser Sicherung unter „Noch nicht bestätigt“, auch nach einem Neustart. Dort kannst du es noch einmal prüfen und schreiben.",
  "links": "Verknüpfungen",
  "in Home Assistant: {name}": "in Home Assistant: {name}",
  "Saved values": "Gesicherte Werte",
  "Settings": "Einstellungen",
  "Wireless buttons and sensors": "Funktaster und Sensoren",
  "Reports to": "Meldet an",
  "setting": "Einstellung",
  "settings": "Einstellungen",
  "wireless button or sensor": "Funktaster oder Sensor",
  "wireless buttons or sensors": "Funktaster oder Sensoren",
  "Back": "Zurück",
  "Password of the backup": "Passwort der Sicherung",
  "Search for a device or room": "Gerät oder Raum suchen",
  "Help": "Hilfe",
  "Unknown error": "Unbekannter Fehler",
  "Cancel": "Abbrechen",
  "In short": "Kurz erklärt",
  "Device deleted in the gateway?": "Gerät im Gateway gelöscht?",
  "Learn it in again: at the gateway in Home Assistant press “Start learn mode”, then press the learn button on the device.":
    "Neu anlernen: beim Gateway in Home Assistant „Lernmodus starten“, dann die Lerntaste am Gerät drücken.",
  "Open the gateway backup, select the device, check it and write it back.":
    "Gateway-Sicherung öffnen, Gerät auswählen, prüfen und zurückspielen.",
  "Restore the Home Assistant backup.": "Home-Assistant-Sicherung zurückspielen.",
  "For another device in its place, use “Replace an actuator” in the opened backup.":
    "Für ein anderes Gerät an seiner Stelle nimm in der geöffneten Sicherung „Defektes Gerät austauschen“.",
  "Page gone?": "Seite weg?",
  "Close": "Schließen",
  "New password": "Neues Passwort",
  "Repeat password": "Passwort wiederholen",
  "Thorough backup": "Gründlich sichern",
  "Queries actuators and heating zones by radio, including repeaters and heating calendars. Takes a few minutes.":
    "Fragt Geräte und Heizzonen per Funk ab, auch Repeater und Heizkalender. Dauert einige Minuten.",
  "Back up": "Sichern",
  "The passwords do not match.": "Die Passwörter sind verschieden.",
  "Back up gateway": "Gateway sichern",
  "Restore now?": "Jetzt zurückspielen?",
  "Home Assistant will be changed as the check has shown.":
    "Home Assistant wird so geändert, wie es die Prüfung gezeigt hat.",
  "It is best to create a full Home Assistant backup first.":
    "Leg vorher am besten ein volles Home-Assistant-Backup an.",
  "Restore": "Zurückspielen",
  "Write to the gateway now?": "Jetzt ins Gateway schreiben?",
  "The checked values go to these devices by radio. Wrong values can change how they behave.":
    "Die geprüften Werte gehen per Funk an diese Geräte. Falsche Werte können ihr Verhalten ändern.",
  "Write back": "Zurückspielen",
  "Delete the backup?": "Sicherung löschen?",
  "This cannot be undone.": "Das lässt sich nicht rückgängig machen.",
  "Delete": "Löschen",
  "The file is too large.": "Die Datei ist zu groß.",
  "The backup has been uploaded.": "Die Sicherung ist hochgeladen.",
  "Home Assistant backup": "Home-Assistant-Sicherung",
  "Gateway backup": "Gateway-Sicherung",
  "This backup no longer exists.": "Diese Sicherung gibt es nicht mehr.",
  "To the overview": "Zur Übersicht",
  "No gateway set up": "Kein Gateway eingerichtet",
  "Your backups are still here. Add the gateway again to use them.":
    "Deine Sicherungen sind noch da. Füge das Gateway wieder hinzu, um sie zu nutzen.",
  "Add gateway": "Gateway hinzufügen",
  "Open settings": "Einstellungen öffnen",
  "Gateway not backed up yet": "Gateway noch nicht gesichert",
  "Home Assistant not backed up yet": "Home Assistant noch nicht gesichert",
  "Nothing backed up yet": "Noch nichts gesichert",
  "Never backed up": "Noch nie gesichert",
  "Devices, names, areas and labels are always included. Also:":
    "Geräte, Namen, Bereiche und Labels sind immer dabei. Dazu:",
  "Only what uses OPUS devices": "Nur was OPUS-Geräte nutzt",
  "Places of devices of other brands": "Plätze der Geräte anderer Hersteller",
  "Where they are in “My home”. They are not part of OPUS, so this is off at first.":
    "Wo sie in „Mein Haus“ stehen. Sie gehören nicht zu OPUS, deshalb ist das zu Beginn aus.",
  "Back up now": "Jetzt sichern",
  "Name, room, settings, button links and keys of every device.":
    "Name, Raum, Einstellungen, Taster-Verknüpfungen und Schlüssel jedes Geräts.",
  "Encrypted. You only need your password to open a backup. Nothing is changed on the gateway.":
    "Verschlüsselt. Dein Passwort brauchst du erst zum Öffnen. Am Gateway wird nichts geändert.",
  "Encrypted. You set a password once, after that backups need none. Nothing is changed on the gateway.":
    "Verschlüsselt. Du legst einmal ein Passwort fest, danach brauchen Sicherungen keins. Am Gateway wird nichts geändert.",
  "Backups": "Sicherungen",
  "What changed": "Änderungen ansehen",
  "How backups are made": "So wird gesichert",
  "Automatic": "Automatisch",
  "Password": "Passwort",
  "Set. You only need it to open a backup or to play it back.": "Gesetzt. Du brauchst es nur, um eine Sicherung zu öffnen oder zurückzuspielen.",
  "Not set yet. You set it with the first gateway backup.": "Noch nicht gesetzt. Du legst es bei der ersten Gateway-Sicherung fest.",
  "Change": "Ändern",
  "For advanced users": "Für Fortgeschrittene",
  "Upload a backup": "Sicherung hochladen",
  "A backup file you downloaded from this page before.": "Eine Sicherungsdatei, die du früher von dieser Seite heruntergeladen hast.",
  "Shows what differs between the gateway and a project file of the OPUS ConfigTool.": "Zeigt, was sich zwischen dem Gateway und einer Projektdatei des OPUS ConfigTool unterscheidet.",
  "Replace a broken device": "Defektes Gerät austauschen",
  "The new device takes over name, settings and links of the old one, and in Home Assistant its place.": "Das neue Gerät übernimmt Name, Einstellungen und Verknüpfungen des alten und in Home Assistant seinen Platz.",
  "Learn the new device in at the gateway.": "Lerne das neue Gerät am Gateway an.",
  "Open a gateway backup that still holds the old device. You need your password for it.": "Öffne eine Gateway-Sicherung, in der das alte Gerät noch steckt. Dafür brauchst du dein Passwort.",
  "There, under “Replace an actuator”, choose the old and the new device.": "Wähle dort unter „Defektes Gerät austauschen“ das alte und das neue Gerät.",
  "Choose a gateway backup": "Gateway-Sicherung wählen",
  "There is no gateway backup yet. Without one the page does not know the settings of the old device.": "Es gibt noch keine Gateway-Sicherung. Ohne sie kennt die Seite die Einstellungen des alten Geräts nicht.",
  "To the backups": "Zu den Sicherungen",
  "New here": "Neu einrichten",
  "Compare with ConfigTool project": "Mit ConfigTool-Projekt vergleichen",
  "Loading …": "Wird geladen …",
  "Upload": "Hochladen",
  "Uploaded {when}": "Hochgeladen {when}",
  "Your backups will appear here.": "Hier erscheinen deine Sicherungen.",
  "Encrypted": "Verschlüsselt",
  "Download": "Herunterladen",
  "Log": "Protokoll",
  "Hide": "Ausblenden",
  "View": "Ansehen",
  "Not everything worked.": "Nicht alles hat geklappt.",
  "Another job is running right now.": "Gerade läuft ein anderer Vorgang.",
  "Check": "Prüfen",
  "The check first shows you what would change. Nothing happens yet.":
    "Prüfen zeigt dir zuerst, was sich ändern würde. Dabei passiert noch nichts.",
  "Only possible once the gateway is connected again.": "Geht erst, wenn das Gateway wieder verbunden ist.",
  "Overwrite what exists": "Vorhandenes überschreiben",
  "Off: existing automations, helpers and dashboards keep their content. Names, areas and labels always come back.":
    "Aus: Vorhandene Automationen, Helfer und Dashboards behalten ihren Inhalt. Namen, Bereiche und Labels kommen immer zurück.",
  "Compare only": "Nur vergleichen",
  "Bring back": "Zurückholen",
  "What is in it": "Das ist drin",
  "No differences from the backup.": "Keine Unterschiede zur Sicherung.",
  "new": "neu",
  "missing": "fehlt",
  "changed": "geändert",
  "This is different since the backup:": "Das ist seit der Sicherung anders:",
  "This would change:": "Das würde sich ändern:",
  "This was changed:": "Das wurde geändert:",
  "There is nothing to change automatically.": "Automatisch gibt es nichts zu ändern.",
  "No change was confirmed.": "Es wurde keine Änderung bestätigt.",
  "There is nothing to change. “Compare only” shows the details.":
    "Es gibt nichts zu ändern. Genaueres zeigt „Nur vergleichen“.",
  "Nothing is missing. What exists stays as it is, even if it differs. “Compare only” shows the differences.":
    "Es fehlt nichts. Vorhandenes bleibt, wie es ist, auch wenn es abweicht. Unterschiede zeigt „Nur vergleichen“.",
  "What would come back runs:": "Was zurückgeholt würde, führt aus:",
  "What came back runs:": "Das Zurückgeholte führt aus:",
  "What exists would then point to other devices:": "Vorhandenes würde danach auf andere Geräte zeigen:",
  "What exists now points to other devices:": "Vorhandenes zeigt jetzt auf andere Geräte:",
  "You do this yourself:": "Das machst du selbst:",
  "Select": "Auswählen",
  "Bring back devices": "Geräte zurückholen",
  "incomplete": "unvollständig",
  "Backup incomplete": "Sicherung unvollständig",
  "The gateway stopped answering. What was read until then is saved. Please back up again later.":
    "Das Gateway hat nicht mehr geantwortet. Was bis dahin gelesen war, ist gesichert. Bitte sichere später noch einmal.",
  "This backup is incomplete: the gateway stopped answering while it was made. Values that could not be read by radio are the ones the gateway had stored.":
    "Diese Sicherung ist unvollständig: Das Gateway hat währenddessen nicht mehr geantwortet. Was sich nicht per Funk lesen ließ, zeigt sie so, wie es im Gateway gespeichert war.",
  "Open backup": "Sicherung öffnen",
  "Open": "Öffnen",
  "Opening …": "Wird geöffnet …",
  "Compare with a gateway …": "Mit einem Gateway vergleichen …",
  "No comparison: the gateway of this backup is not set up here, so the page cannot tell which devices are missing.":
    "Kein Vergleich möglich: Das Gateway dieser Sicherung ist hier nicht eingerichtet. Welche Geräte fehlen, lässt sich darum nicht sagen.",
  "To compare with another gateway and write back to it, choose it below.":
    "Um mit einem anderen Gateway zu vergleichen und dort zurückzuspielen, wähle es unten aus.",
  "Learn in again first: at the gateway in Home Assistant press “Start learn mode”, then press the learn button on the device.":
    "Erst neu anlernen: beim Gateway in Home Assistant „Lernmodus starten“, dann die Lerntaste am Gerät drücken.",
  "It is learned in": "Ist angelernt",
  "The gateway is not answering right now. Check its power and network.":
    "Das Gateway antwortet gerade nicht. Schau, ob es Strom und Netzwerk hat.",
  "More about this backup": "Mehr zu dieser Sicherung",
  "Emergency sheet": "Notfallblatt",
  "Backing up everything": "Alles wird gesichert",
  "Everything is backed up": "Alles ist gesichert",
  "Back up everything now": "Jetzt alles sichern",
  "Home Assistant and every gateway, one after the other. No device is asked by radio.":
    "Home Assistant und jedes Gateway, nacheinander. Kein Gerät wird per Funk abgefragt.",
  "Not backed up: {names}.": "Nicht gesichert: {names}.",
  "Something is missing at: {names}.": "Es fehlt etwas bei: {names}.",
  "With a note, see the log: {names}.": "Mit Hinweis, siehe Protokoll: {names}.",
  "The rest is saved, see the log.": "Der Rest ist gespeichert, siehe Protokoll.",
  "Every gateway has its own backup and needs its own sheet. The sheet names its gateway.":
    "Jedes Gateway hat seine eigene Sicherung und braucht ein eigenes Blatt. Auf dem Blatt steht, zu welchem es gehört.",
  "Print it now and keep it with your papers. You need it when nothing works any more.":
    "Druck es jetzt aus und leg es zu deinen Unterlagen. Du brauchst es, wenn nichts mehr geht.",
  "There is no gateway backup yet. The sheet is made from one.": "Es gibt noch keine Gateway-Sicherung. Aus ihr entsteht das Blatt.",
  "Enter the password of the backup.": "Gib das Passwort der Sicherung ein.",
  "All actuators by room and what to do after a total failure, to print or save as PDF. Without keys and passwords.":
    "Alle Geräte nach Raum und was nach einem Totalausfall zu tun ist, zum Drucken oder als PDF. Ohne Schlüssel und Passwörter.",
  "Show": "Anzeigen",
  "Device list (CSV)": "Geräteliste (CSV)",
  "Print or save as PDF": "Drucken oder als PDF speichern",
  "If printing does nothing, open this page in the browser of a computer.":
    "Klappt das Drucken nicht, öffne diese Seite im Browser eines Computers.",
  "Select a device first": "Wähle zuerst ein Gerät",
  "Select the devices to bring back, then press “Check”. That only compares, nothing is written yet.":
    "Wähle die Geräte aus, die du zurückholen willst, und drücke dann „Prüfen“. Das vergleicht nur, geschrieben wird noch nichts.",
  "Nothing is written yet. Look at the values below, then press “Undo”.":
    "Es ist noch nichts geschrieben. Sieh dir die Werte unten an und drücke dann „Rückgängig machen“.",
  "Now test it: use the button or sensor once and see whether every device does what it should.":
    "Jetzt prüfen: Betätige den Taster oder Sensor einmal und sieh nach, ob jedes Gerät tut, was es soll.",
  "Not what you wanted?": "Doch nicht so gewollt?",
  "The state before is saved. The page first shows you what an undo would set back.":
    "Der Stand davor ist gesichert. Die Seite zeigt dir zuerst, was zurückgesetzt würde.",
  "Nothing is written yet. Look at the values below, then press “Replace”.":
    "Es ist noch nichts geschrieben. Sieh dir die Werte unten an und drücke dann „Ersetzen“.",
  "Nothing is written yet. Look at the values below, then press “Write back”.":
    "Es ist noch nichts geschrieben. Sieh dir die Werte unten an und drücke dann „Zurückspielen“.",
  "Everything has arrived and was read back.": "Alles ist angekommen und wurde zurückgelesen.",
  "This would be written:": "Das würde geschrieben:",
  "Written and read back:": "Geschrieben und zurückgelesen:",
  "Not possible": "Nicht möglich",
  "Not everything worked": "Nicht alles hat geklappt",
  "Ready": "Bereit",
  "Confirmed": "Bestätigt",
  "By hand": "Von Hand",
  "Matches": "Stimmt überein",
  "Already matches the backup.": "Stimmt schon mit der Sicherung überein.",
  "Backup: {backup}": "Sicherung: {backup}",
  "The gateway had another firmware when the backup was made. Look at the checked values closely.":
    "Bei der Sicherung hatte das Gateway eine andere Firmware. Sieh dir die geprüften Werte genau an.",
  "The backup was made with another version of Home Assistant. Look at the check closely.":
    "Die Sicherung stammt aus einer anderen Version von Home Assistant. Sieh dir die Prüfung genau an.",
  "before writing": "vor dem Schreiben",
  "Undo": "Rückgängig machen",
  "Undo now?": "Jetzt rückgängig machen?",
  "The page made this backup right before it wrote to the gateway. It holds only the devices that were written to.":
    "Diese Sicherung hat die Seite gemacht, kurz bevor sie ins Gateway geschrieben hat. Sie enthält nur die Geräte, an die geschrieben wurde.",
  "Name, settings and links are set back, but only what the page wrote. Links it added are removed again. The check first shows you what would change and what you have to do yourself.":
    "Name, Einstellungen und Verknüpfungen werden zurückgesetzt, aber nur, was die Seite geschrieben hat. Ergänzte Verknüpfungen werden wieder entfernt. Prüfen zeigt dir zuerst, was sich ändern würde und was du selbst machen musst.",
  "The password is that of the backup you wrote back.": "Das Passwort ist das der Sicherung, die du zurückgespielt hast.",
  "The page made this backup right before a restore. Undo sets back what the restore changed. The check first shows you what that is.":
    "Diese Sicherung hat die Seite direkt vor einem Zurückspielen gemacht. Rückgängig machen setzt zurück, was dabei geändert wurde. Prüfen zeigt dir zuerst, was das ist.",
  "What the restore created is not deleted. What it changed is set back, also if you changed it again since.":
    "Was beim Zurückspielen neu angelegt wurde, wird nicht gelöscht. Was dabei geändert wurde, wird zurückgesetzt, auch wenn du es seitdem noch einmal geändert hast.",
  "The log is too long to show every step. What is missing there is only counted here.":
    "Das Protokoll ist zu lang, um jeden Schritt zu zeigen. Was dort fehlt, ist hier nur gezählt.",
  "The restore did not finish. Undo therefore sets back everything that is different now, also what you changed yourself since.":
    "Das Zurückspielen lief nicht bis zum Ende. Rückgängig machen setzt darum alles zurück, was jetzt anders ist, auch was du seitdem selbst geändert hast.",
  "Undo sets back what a restore changed. The check first shows you what that is.":
    "Rückgängig machen setzt zurück, was beim Zurückspielen geändert wurde. Prüfen zeigt dir zuerst, was das ist.",
  "This was added since and stays. Delete it by hand if you do not need it:":
    "Das kam seitdem dazu und bleibt. Lösche es von Hand, wenn du es nicht brauchst:",
  "This file was uploaded. Undo it only if you downloaded it from this page yourself: unlike a restore, an undo also removes links and overwrites what exists.":
    "Diese Datei wurde hochgeladen. Mach sie nur rückgängig, wenn du sie selbst von dieser Seite heruntergeladen hast: Anders als ein Zurückspielen entfernt Rückgängig machen auch Verknüpfungen und überschreibt Vorhandenes.",
  "There is nothing to undo.": "Es gibt nichts rückgängig zu machen.",
  "Without it, what was written can no longer be undone.": "Ohne sie lässt sich das Geschriebene nicht mehr rückgängig machen.",
  "Firmware {version}": "Firmware {version}",
  "unknown": "unbekannt",
  "Today, {time}": "Heute, {time}",
  "Yesterday, {time}": "Gestern, {time}",
};


const ICONS = { good: "mdi:check-circle", warn: "mdi:alert", bad: "mdi:alert-circle", info: "mdi:information" };

/** Create an element; children are nodes or plain text. */
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "onclick" || key === "onchange" || key === "oninput") {
      node.addEventListener(key.slice(2), value);
    } else if (key in node) {
      node[key] = value;
    } else {
      node.setAttribute(key, value);
    }
  }
  node.append(...children.filter((child) => child !== null && child !== undefined && child !== false));
  return node;
}

const icon = (name) => el("ha-icon", { icon: name });
const badge = (name, tone = "", small = false) =>
  el("span", { className: `badge ${tone}${small ? " small" : ""}` }, icon(name));

/** Language of the page: German, or English for everyone else. */
const shared = { german: false, locale: {} };

const t = (text, values = {}) => ((shared.german && Object.hasOwn(GERMAN, text) && GERMAN[text]) || text)
  .replace(/\{(\w+)\}/g, (whole, key) => (key in values ? String(values[key]) : whole));

const languageQuery = () => new URLSearchParams({ language: shared.locale.language });

/** Follow the 12 or 24 hour clock of the user's profile. */
function hourCycle() {
  const format = shared.locale.time_format;
  if (format === "12") return "h12";
  if (format === "24") return "h23";
  const language = format === "system" ? undefined : shared.locale.language;
  return new Intl.DateTimeFormat(language, { hour: "numeric" }).resolvedOptions().hour12 ? "h12" : "h23";
}

/** "Today, December 14, 2026, 08:36", or without "Today" for an older one. */
function when(value) {
  const date = new Date(value);
  const language = shared.german || /^en\b/.test(shared.locale.language || "") ? shared.locale.language : "en";
  const cycle = hourCycle();
  const time = date.toLocaleTimeString(language,
    { hour: cycle === "h12" ? "numeric" : "2-digit", minute: "2-digit", hourCycle: cycle });
  const full = `${date.toLocaleDateString(language, { day: "numeric", month: "long", year: "numeric" })}, ${time}`;
  const day = new Date();
  if (date.toDateString() === day.toDateString()) return t("Today, {time}", { time: full });
  day.setDate(day.getDate() - 1);
  if (date.toDateString() === day.toDateString()) return t("Yesterday, {time}", { time: full });
  day.setDate(day.getDate() + 2);
  if (date.toDateString() === day.toDateString()) return t("Tomorrow, {time}", { time: full });
  return full;
}

/** "today", "tomorrow" and "yesterday" are lower case inside a sentence. */
const inText = (text) => text.replace(/^(Today|Tomorrow|Yesterday|Heute|Morgen|Gestern|Uploaded|Hochgeladen)/, (word) => word.toLowerCase());

/** When a backup was made; for some uploads only the upload is known. */
const made = (backup) => (backup.uploaded ? t("Uploaded {when}", { when: inText(when(backup.stored_at)) }) : when(backup.stored_at));

/** A device with its room, as on the gateway, else as in Home Assistant. */
const placed = (device) => {
  const room = device.location || device.ha_area;
  return `${device.name || device.ha_name || device.id}${room ? ` (${room})` : ""}`;
};
/** The firmware a gateway had when a backup was made; opened, the file tells it. Empty if nobody knows it. */
const firmware = (backup, opened) => {
  const number = opened?.firmware || backup.firmware;
  return number ? t("Firmware {version}", { version: number }) : "";
};
/** The parts that say something, as one line. */
const inLine = (parts, mark = ", ") => parts.filter(Boolean).join(mark);

/** What was running when a backup was made: the gateway's firmware or Home Assistant. */
const version = (backup, opened) => {
  if (backup.kind !== "ha") return firmware(backup, opened);
  const number = backup.ha_version || opened?.ha_version;
  return number || !backup.encryption ? `Home Assistant ${number || t("unknown")}` : t("Encrypted");
};
/** First sign of a log line, see texts.py: [tone, icon]. */
const MARKS = { "✓": ["good", "mdi:check"], "✗": ["bad", "mdi:close"], "!": ["warn", "mdi:alert-circle-outline"] };
/** Returns the mark of a log line, or "", and its text. */
const splitMark = (line) => {
  const text = line.trim();
  return MARKS[text[0]] && text[1] === " " ? [text[0], text.slice(2)] : ["", text];
};

/** Names a control by what it does and what it belongs to, to find it again. */
const FOCUSABLE = "button, input, select, summary, .log";
const focusKey = (node) => [node.closest("[data-key]")?.dataset.key, node.tagName,
  node.getAttribute("aria-label") || (node.classList.contains("log") ? "" : node.textContent)].join("|");

const count = (number, one, many) => `${number} ${t(number === 1 ? one : many)}`;

export {
  AT_BACKUP, AT_DEVICES, AT_GATEWAY, AT_HOME, badge, BRIDGE_URL, CHECKS, COPY, COPY_URL, count, el, firmware,
  FLOW_MS, FLOWS, FOCUSABLE, focusKey, GERMAN, HISTORY, HISTORY_URL, hourCycle, icon, ICONS, inLine, inText, JOBS,
  languageQuery, LINKS, LINKS_URL, LIST_LENGTH, made, MARKS, MAX_UPLOAD, PAGE_URL, PARTS, placed, POP_MS, PREFIX,
  PROJECT, PROJECT_URL, REPLACE, RETRIES, RETRY_MS, SETUP, SETUP_URL, shared, SHEET, splitMark, STARTS, t, TITLE,
  version, VIEW_URL, WATCH_MS, when,
};
