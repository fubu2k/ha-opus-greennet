/**
 * Page of the Opus GreenNet integration: save and restore.
 *
 * Plain custom element without build step or external code. Everything that
 * comes from Home Assistant or a backup file is set as text, never as HTML.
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

const STYLE = `
  /* Animations can be switched off on the start page. */
  :host([calm]) *, :host([calm]) *::before, :host([calm]) *::after { transition: none !important; animation: none !important; scroll-behavior: auto !important; }
  :host { display: block; min-height: 100%; background: var(--primary-background-color);
    color: var(--primary-text-color); font-family: var(--ha-font-family-body, Roboto, sans-serif);
    --tint: color-mix(in srgb, var(--primary-color) 12%, transparent);
    --good: var(--success-color, #43a047); --warn: var(--warning-color, #ffa600);
    --bad: var(--error-color, #db4437); --soft: var(--secondary-background-color); }
  * { box-sizing: border-box; }
  [hidden] { display: none !important; }
  .bar { position: sticky; top: 0; z-index: 2; display: flex; align-items: center; gap: 4px;
    height: var(--header-height, 56px); padding: 0 12px;
    background: var(--app-header-background-color, var(--primary-color));
    color: var(--app-header-text-color, #fff); font-size: 20px; }
  .bar .title { flex: 1; min-width: 0; padding-left: 4px; overflow: hidden; text-overflow: ellipsis;
    white-space: nowrap; }
  main { max-width: 920px; margin: 0 auto; padding: 24px 16px 48px; display: grid; gap: 20px;
    grid-template-columns: minmax(0, 1fr); }
  .card { background: var(--card-background-color); border-radius: var(--opus-card-radius, 20px); padding: 24px; min-width: 0;
    border: 1px solid var(--divider-color); }
  .cards { display: grid; gap: 20px; grid-template-columns: repeat(auto-fit, minmax(min(320px, 100%), 1fr)); }
  .cards > .card { display: flex; flex-direction: column; gap: 16px; }
  h1, h2, h3, p, ul, ol { margin: 0; }
  h1 { font-size: var(--opus-title-size, 22px); font-weight: 500; line-height: 1.3; }
  h2 { font-size: 18px; font-weight: 500; line-height: 1.3; }
  h3 { font-size: 15px; font-weight: 500; }
  p, li { line-height: 1.5; overflow-wrap: anywhere; }
  .muted { color: var(--secondary-text-color); font-size: 14px; line-height: 1.45; }
  .stack { display: grid; gap: 16px; grid-template-columns: minmax(0, 1fr); }
  .tight { display: grid; gap: 4px; min-width: 0; }
  .row { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  .head { display: flex; gap: 16px; align-items: center; min-width: 0; }
  .head > .tight { flex: 1; }
  .push { margin-top: auto; }
  .badge { flex: none; display: grid; place-items: center; width: 48px; height: 48px; border-radius: 16px;
    background: var(--tint); color: var(--primary-color); --mdc-icon-size: 26px; }
  .badge.good { background: color-mix(in srgb, var(--good) 15%, transparent); color: var(--good); }
  .badge.warn { background: color-mix(in srgb, var(--warn) 18%, transparent); color: var(--warn); }
  .badge.bad { background: color-mix(in srgb, var(--bad) 14%, transparent); color: var(--bad); }
  .badge.small { width: 40px; height: 40px; border-radius: 12px; --mdc-icon-size: 22px; }
  .dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 6px;
    background: var(--good); vertical-align: 1px; }
  .dot.off { background: var(--bad); }
  button { font: inherit; color: inherit; cursor: pointer; }
  button:disabled { opacity: .45; cursor: default; }
  button:focus-visible, input:focus-visible, summary:focus-visible, select:focus-visible {
    outline: 2px solid var(--primary-color); outline-offset: 2px; }
  .btn { display: inline-flex; align-items: center; justify-content: center; gap: 8px; min-height: 44px;
    padding: 0 20px; border-radius: 22px; border: 0; background: var(--tint); color: var(--primary-text-color);
    font-size: 15px; font-weight: 500; --mdc-icon-size: 20px; transition: filter .15s; }
  .btn:hover:not(:disabled) { filter: brightness(1.08); }
  .btn.primary { background: color-mix(in srgb, var(--primary-color) 82%, #000); color: var(--text-primary-color, #fff); }
  .btn.danger { background: var(--bad); color: #fff; }
  /* Without a frame it looks like text and nobody presses it. */
  .btn.plain { background: transparent; box-shadow: inset 0 0 0 1px var(--divider-color); }
  .icon { flex: none; display: grid; place-items: center; width: 44px; height: 44px; border: 0; border-radius: 50%;
    background: transparent; --mdc-icon-size: 24px; }
  .icon:hover:not(:disabled) { background: var(--tint); }
  .chip { display: inline-flex; align-items: center; gap: 6px; min-height: 36px; padding: 0 14px 0 10px;
    border-radius: 18px; border: 1px solid var(--divider-color); background: transparent; font-size: 14px;
    text-align: left; --mdc-icon-size: 18px; }
  .chip[aria-pressed=true] { background: var(--tint); border-color: transparent; }
  .chip[aria-pressed=true] ha-icon { color: var(--primary-color); }
  .chip[aria-pressed=false] { color: var(--secondary-text-color); }
  .switch { display: flex; min-height: 44px; gap: 16px; align-items: center; justify-content: space-between; cursor: pointer; }
  .switch input { flex: none; appearance: none; margin: 0; width: 44px; height: 26px; border-radius: 13px;
    background: var(--disabled-color, #bdbdbd); position: relative; cursor: pointer; transition: background .15s; }
  .switch input::after { content: ""; position: absolute; top: 3px; left: 3px; width: 20px; height: 20px;
    border-radius: 50%; background: #fff; transition: transform .15s; }
  .switch input:checked { background: var(--primary-color); }
  .switch input:checked::after { transform: translateX(18px); }
  .switch input:disabled { opacity: .5; }
  input[type=password], input[type=search], input[type=text], input[type=time], input[type=number], select { font: inherit; min-height: 48px; width: 100%; padding: 0 16px;
    border-radius: 12px; border: 1px solid var(--divider-color); background: var(--primary-background-color);
    color: inherit; }
  .field { flex: 1; min-width: min(220px, 100%); }
  .list { display: grid; grid-template-columns: minmax(0, 1fr); }
  .item { display: flex; align-items: center; gap: 4px; border-radius: 14px; }
  .item:hover { background: var(--soft); }
  .item .open { flex: 1; min-width: 0; display: flex; align-items: center; gap: 16px; padding: 10px 8px; border: 0;
    background: transparent; text-align: left; opacity: 1; border-radius: 14px; }
  .open > .tight { flex: 1; }
  .device { display: flex; align-items: center; gap: 16px; padding: 12px 8px; border-radius: 14px; cursor: pointer; }
  .device:hover { background: var(--soft); }
  .device.missing { cursor: default; }
  .device input { flex: none; width: 20px; height: 20px; margin: 0; accent-color: var(--primary-color); }
  .device > .tight { flex: 1; }
  .tag { flex: none; font-size: 13px; padding: 4px 10px; border-radius: 12px;
    background: color-mix(in srgb, var(--warn) 20%, transparent); }
  .tag.good { background: color-mix(in srgb, var(--good) 18%, transparent); }
  .tag.bad { background: color-mix(in srgb, var(--bad) 16%, transparent); }
  .tag.info { background: var(--tint); }
  .result { display: grid; gap: 14px; grid-template-columns: minmax(0, 1fr); padding: 16px; border-radius: 16px;
    border: 1px solid var(--divider-color); }
  .undo { grid-template-columns: minmax(0, 1fr) auto; align-items: center; background: var(--tint); border: 0; }
  .undo .btn { background: var(--card-background-color); }
  .values { list-style: none; padding: 0; }
  .values li { padding: 8px 0; border-top: 1px solid var(--divider-color); }
  .values .value { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 2px 16px; }
  .note { display: flex; gap: 12px; padding: 14px 16px; border-radius: 14px; line-height: 1.45; font-size: 14px;
    background: var(--tint); --mdc-icon-size: 20px; }
  .note > ha-icon { flex: none; color: var(--primary-color); }
  .note > div { min-width: 0; overflow-wrap: anywhere; }
  .deviations { display: grid; gap: 12px; flex: 1; justify-items: start; }
  .deviations > .row { width: 100%; }
  .deviations p { margin: 0; }
  .note.good { background: color-mix(in srgb, var(--good) 12%, transparent); }
  .note.good > ha-icon { color: var(--good); }
  .note.warn { background: color-mix(in srgb, var(--warn) 15%, transparent); }
  .note.warn > ha-icon { color: var(--warn); }
  .note.bad { background: color-mix(in srgb, var(--bad) 12%, transparent); }
  .note.bad > ha-icon { color: var(--bad); }
  .steps { display: flex; gap: 8px; list-style: none; padding: 0; }
  .steps li { flex: 1; display: grid; gap: 8px; font-size: 13px; color: var(--secondary-text-color); }
  .steps li::before { content: ""; height: 4px; border-radius: 2px; background: var(--divider-color); }
  .steps li.on::before { background: var(--primary-color); }
  .steps li.now { color: var(--primary-text-color); font-weight: 500; }
  .progress { height: 4px; border-radius: 2px; background: var(--tint); overflow: hidden; }
  .progress::after { content: ""; display: block; height: 100%; width: 35%; border-radius: 2px;
    background: var(--primary-color); animation: slide 1.4s ease-in-out infinite; }
  @keyframes slide { from { transform: translateX(-100%); } to { transform: translateX(300%); } }
  @media (prefers-reduced-motion: reduce) { .progress::after { animation: none; width: 100%; opacity: .5; } }
  :host([calm]) .progress::after { width: 100%; opacity: .5; }
  .progress.known::after, :host([calm]) .progress.known::after { width: var(--share); opacity: 1; animation: none; }
  /* A running job shows where the data goes: dots travel from one end to the other. */
  .flow { display: flex; align-items: center; gap: 12px; }
  .flow .end { flex: none; display: grid; justify-items: center; gap: 4px; width: 88px; font-size: 12px;
    line-height: 1.25; text-align: center; color: var(--secondary-text-color); }
  .flow .way { flex: 1; position: relative; height: 4px; margin-bottom: 20px; border-radius: 2px; background: var(--tint); }
  .flow .way span { position: absolute; top: -3px; left: calc(12% + var(--n) * 30%); width: 10px; height: 10px;
    border-radius: 50%; background: var(--primary-color); animation: travel 1.8s linear infinite;
    animation-delay: calc(var(--phase) - var(--n) * .6s); }
  .flow .end:last-child .badge { animation: take 1.8s ease-in-out infinite; animation-delay: var(--phase); }
  @keyframes travel { from { left: 0; opacity: 0; } 15%, 85% { opacity: 1; } to { left: calc(100% - 10px); opacity: 0; } }
  @keyframes take { 0%, 78%, 100% { transform: scale(1); } 90% { transform: scale(1.1); } }
  .count { margin: 0; font-size: 13px; color: var(--secondary-text-color); font-variant-numeric: tabular-nums; }
  .waiting { animation: breathe 1.6s ease-in-out infinite; }
  @keyframes breathe { 50% { opacity: .45; } }
  /* The gateway listens: waves come in to its sign. */
  .listens { position: relative; flex: none; display: grid; place-items: center; width: 72px; height: 72px; }
  .listens span:not(.badge) { position: absolute; inset: 4px; border: 2px solid var(--primary-color); border-radius: 50%; opacity: 0;
    animation: listens 2.4s ease-in infinite; animation-delay: var(--late); }
  @keyframes listens { from { transform: scale(1.25); opacity: 0; } 50% { opacity: .7; } to { transform: scale(.6); opacity: 0; } }
  .steps li::before { transition: background-color .4s; }
  @media (prefers-reduced-motion: reduce) { .waiting, .listens span:not(.badge) { animation: none; } }
  /* A job that ends while the user looks: its sign comes in once. */
  .badge.pop { animation: pop .5s ease-out; }
  @keyframes pop { from { transform: scale(.6); opacity: .3; } 60% { transform: scale(1.12); opacity: 1; } to { transform: scale(1); } }
  @media (prefers-reduced-motion: reduce) { .flow .way span, .flow .end:last-child .badge, .badge.pop { animation: none; } }
  .lines { list-style: none; padding: 0; display: grid; gap: 6px; }
  .lines li { display: flex; gap: 10px; font-size: 14px; }
  .lines li > :last-child { min-width: 0; }
  .lines b { flex: none; min-width: 28px; font-weight: 500; color: var(--primary-color); text-align: right; }
  details { border-radius: 14px; }
  /* The arrow is drawn: a marker of the browser is lost where the line is a flex box. */
  summary { display: flex; align-items: center; gap: 10px; cursor: pointer; padding: 10px 0; font-size: 14px; color: var(--secondary-text-color); list-style: none; }
  summary::-webkit-details-marker { display: none; }
  summary:not(:has(ha-icon))::before { content: ""; flex: none; width: 7px; height: 7px; margin: 0 2px 0 4px; border: solid currentColor; border-width: 0 2px 2px 0;
    transform: rotate(-45deg); transition: transform .15s; }
  details[open] > summary:not(:has(ha-icon))::before { transform: rotate(45deg); }
  details ul { padding: 0 0 8px 20px; font-size: 14px; }
  details > .lines { padding-left: 4px; }
  .group { --tone: var(--divider-color); padding: 16px 16px 16px 20px; border-left: 4px solid var(--tone);
    border-radius: 4px 14px 14px 4px; background: color-mix(in srgb, var(--tone) 7%, transparent); }
  .group.good { --tone: var(--good); }
  .group.warn { --tone: var(--warn); }
  .group.bad { --tone: var(--bad); }
  .group + .group { margin-top: 16px; }
  .group h4 { display: grid; gap: 4px; margin: 0 0 16px; font-size: 16px; font-weight: 600; line-height: 1.4;
    overflow-wrap: anywhere; }
  .group strong { font-weight: 600; }
  /* Mixed with the text colour, so that it stays readable in both themes. */
  .group .good strong { color: color-mix(in srgb, var(--good) 65%, var(--primary-text-color)); }
  .group .warn strong { color: color-mix(in srgb, var(--warn) 50%, var(--primary-text-color)); }
  .group .bad strong { color: color-mix(in srgb, var(--bad) 75%, var(--primary-text-color)); }
  .group strong.new { color: color-mix(in srgb, var(--primary-color) 60%, var(--primary-text-color)); }
  .group h4 .muted { font-size: 14px; font-weight: 400; }
  .group ul { display: grid; gap: 14px; list-style: none; padding: 0; font-size: 15px; }
  .group li { display: flex; gap: 12px; line-height: 1.6; --mdc-icon-size: 20px; }
  .group li > span { min-width: 0; overflow-wrap: anywhere; }
  .group li > ha-icon { flex: none; width: 20px; height: 20px; margin-top: 2px; color: var(--secondary-text-color); }
  .group li.good > ha-icon { color: var(--good); }
  .group li.warn > ha-icon { color: var(--warn); }
  .group li.bad > ha-icon { color: var(--bad); }
  .log { padding: 16px; max-height: 70vh; overflow: auto; border: 1px solid var(--divider-color); border-radius: 14px; }
  .foot { position: sticky; bottom: 12px; display: flex; gap: 12px; align-items: center;
    justify-content: space-between; padding: 12px 12px 12px 20px; border-radius: 28px;
    background: var(--card-background-color); border: 1px solid var(--divider-color);
    box-shadow: 0 4px 16px rgba(0, 0, 0, .18); }
  dialog { border: 0; border-radius: 24px; padding: 24px; width: min(480px, calc(100vw - 32px));
    max-height: calc(100vh - 32px); max-height: calc(100dvh - 32px); overflow: auto; background: var(--card-background-color);
    color: var(--primary-text-color); }
  dialog:has(iframe) { width: min(860px, calc(100vw - 32px)); }
  dialog::backdrop { background: rgba(0, 0, 0, .5); }
  dialog .row.end { justify-content: flex-end; }
  dialog ol { padding-left: 20px; display: grid; gap: 6px; }
  @media (max-width: 600px) {
    .undo { grid-template-columns: minmax(0, 1fr); }
    main { padding: 16px 12px 40px; gap: 14px; } .cards { gap: 14px; } .card { padding: 18px; border-radius: 18px; }
    .about { flex-wrap: wrap; } .about > .tight { flex: 1 1 200px; } .about > .tools { margin: -12px 0 -8px auto; }
    .steps li { hyphens: auto; }
    .item .open { flex-wrap: wrap; } .item .tight { flex: 1 1 150px; } .item .tag { margin-left: 56px; }
    .item.safety { flex-wrap: wrap; justify-content: flex-end; } .item.safety .open { flex-basis: 100%; }
  }
  @media (max-width: 400px) { .bar .title { font-size: 18px; } }
  /* A finger needs 44 px; a mouse keeps the denser controls. */
  @media (pointer: coarse) { .chip { min-height: 44px; border-radius: 22px; } summary { min-height: 44px; padding-block: 0; } }
`;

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
let german = false;
let locale = {};

const t = (text, values = {}) => ((german && Object.hasOwn(GERMAN, text) && GERMAN[text]) || text)
  .replace(/\{(\w+)\}/g, (whole, key) => (key in values ? String(values[key]) : whole));

const languageQuery = () => new URLSearchParams({ language: locale.language });

/** Follow the 12 or 24 hour clock of the user's profile. */
function hourCycle() {
  const format = locale.time_format;
  if (format === "12") return "h12";
  if (format === "24") return "h23";
  const language = format === "system" ? undefined : locale.language;
  return new Intl.DateTimeFormat(language, { hour: "numeric" }).resolvedOptions().hour12 ? "h12" : "h23";
}

/** "Today, December 14, 2026, 08:36", or without "Today" for an older one. */
function when(value) {
  const date = new Date(value);
  const language = german || /^en\b/.test(locale.language || "") ? locale.language : "en";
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

class OpusBackupPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._info = null;
    this._job = null;
    this._lines = [];
    this._closedJob = null;
    this._selected = null;
    this._overwrite = false;
    this._opened = null;
    this._password = null;
    this._chosen = new Set();
    this._contents = null;
    // What an encrypted Home Assistant backup holds, once it is opened.
    this._details = null;
    this._skip = new Set();
    this._onlyOpus = true;
    this._wasMissing = [];
    // The running request to open or compare; an older one has no say any more.
    this._opening = null;
    this._comparing = null;
    this._showAll = false;
    this._unfolded = new Set();
    this._message = null;
    this._unsubscribe = null;
    this._connection = null;
    // After a reconnect, for example a restart of Home Assistant.
    this._onReady = () => { this._subscribe(); this._refresh(); this._setup?.refresh(); };
  }

  set hass(hass) {
    this._hass = hass;
    if (this._menu) this._menu.hass = hass;
    this._setLocale(hass);
    if (this.isConnected) this._connect();
  }

  /** Show the page in the user's language, also when it changes. */
  _setLocale(hass) {
    const next = { language: hass.locale?.language || hass.language || "en", time_format: hass.locale?.time_format };
    if (next.language === locale.language && next.time_format === locale.time_format) return;
    locale = next;
    german = /^de\b/i.test(locale.language);
    if (!this._main) return;
    // Titles inside a backup come from Home Assistant in the old language.
    this._contents = null;
    this.shadowRoot.replaceChildren();
    this._build();
    if (!this._connection) return;
    this._refresh();
    // Its texts come from Home Assistant, in the language of the request.
    if (this._opened) this._compareAgain();
  }

  set narrow(narrow) {
    this._narrow = narrow;
    if (this._menu) this._menu.narrow = narrow;
  }

  /** Each backup has its own address, so the back button works. */
  set route(route) {
    const id = (route?.path || "").replace(/^\//, "") || null;
    if (id === this._selected) return;
    // An emergency sheet shows what was in the backup.
    if (this._dialog?.querySelector("iframe")) this._dialog.close();
    const next = this._next;
    if (this._selected === LINKS) this._links?.close();
    this._closeBackup();
    this._selected = id;
    this._message = null;
    if (id === HISTORY) this._loadHistory();
    if (id === COPY) {
      this._copy?.open();
      this._loadCopy();
    }
    if (id === LINKS) {
      this._links?.open();
      this._loadLinks();
    }
    if (id === PROJECT) this._loadProject();
    if (id === SETUP) {
      this._setup?.open();
      this._loadSetup();
    }
    if (this._info) this._loadContents();
    this._render();
    // With the key pair the state before writing opens with the one password, which
    // an older backup may not have: then the page just asks for it.
    if (next?.id === id) this._request("_opening", id, next.password, true);
    window.scrollTo(0, 0);
  }

  connectedCallback() {
    if (!this._main) this._build();
    // Nobody at a mouse holds the phone that would vibrate.
    this._touch ||= (event) => { this._finger = event.pointerType === "touch"; };
    window.addEventListener("pointerdown", this._touch, true);
    this._connect();
  }

  disconnectedCallback() {
    clearTimeout(this._watching);
    window.removeEventListener("pointerdown", this._touch, true);
    this._connection?.removeEventListener("ready", this._onReady);
    const unsubscribe = this._unsubscribe;
    this._unsubscribe = null;
    this._connection = null;
    this._dialog.close();
    this._closeBackup();
    this._links?.close();
    if (unsubscribe) unsubscribe.then((stop) => stop()).catch(() => {});
  }

  _build() {
    this._menu = document.createElement("ha-menu-button");
    this._menu.hass = this._hass;
    this._menu.narrow = this._narrow;
    this._back = this._iconButton("mdi:arrow-left", t("Back"), () => this._goBack());
    this._heading = el("div", { className: "title" }, TITLE);
    // The frame of the page puts its tabs here.
    this._tabs = el("slot", { name: "tabs" });
    this._main = el("main");
    // Its fields are labelled in the language of the page.
    this._history = null;
    this._copy = null;
    this._links?.close();
    this._links = null;
    this._setup = null;
    if (this._selected === HISTORY) this._loadHistory();
    this._project?.close();
    this._project = null;
    if (this._selected === PROJECT) this._loadProject();
    if (this._selected === COPY) this._loadCopy();
    if (this._selected === LINKS) this._loadLinks();
    if (this._selected === SETUP) this._loadSetup();
    this._dialog = el("dialog");
    // Nothing typed into a dialog outlives it.
    this._dialog.addEventListener("close", () => this._dialog.replaceChildren());
    // Password and search fields are reused, so rendering does not lose what
    // is being typed. Only the password of an opened gateway backup is kept,
    // in memory, until it is closed.
    this._openField = this._passwordField(t("Password of the backup"));
    this._openField.addEventListener("keydown", (event) => { if (event.key === "Enter") this._open(); });
    this._sheetField = this._passwordField(t("Password of the backup"));
    this._search = el("input", { type: "search", placeholder: t("Search for a device or room"),
      oninput: () => this._filter() });
    this._search.setAttribute("aria-label", t("Search for a device or room"));
    this._file = el("input", { type: "file", accept: ".json,.ogwp,.ohap", hidden: true,
      onchange: () => this._upload() });
    this.shadowRoot.append(
      el("style", { textContent: STYLE }),
      el("div", { className: "bar" }, this._menu, this._back, this._heading,
        this._iconButton("mdi:help-circle-outline", t("Help"), () => this._help())),
      this._tabs,
      this._main,
      this._dialog,
      this._file,
    );
    this._render();
  }

  _passwordField(label, autocomplete = "off") {
    const field = el("input", { type: "password", placeholder: label, autocomplete });
    field.setAttribute("aria-label", label);
    return field;
  }

  _connect() {
    if (!this._hass || this._connection === this._hass.connection) return;
    this._connection?.removeEventListener("ready", this._onReady);
    this._connection = this._hass.connection;
    this._connection.addEventListener("ready", this._onReady);
    this._onReady();
  }

  /** Follow the job. The first answer is the whole job, or nothing if none ran. */
  _subscribe(attempt = 0) {
    const connection = this._connection;
    const subscription = connection.subscribeMessage((job) => this._onJob(job),
      { type: `${PREFIX}/subscribe` }, { resubscribe: false });
    this._unsubscribe = subscription;
    subscription.catch((err) => {
      if (this._unsubscribe !== subscription) return;
      // While Home Assistant starts, the commands do not exist yet.
      if (err?.code !== "unknown_command" || attempt >= RETRIES) {
        this._fail(err, true);
        return;
      }
      setTimeout(() => {
        if (this._unsubscribe !== subscription) return;
        this._subscribe(attempt + 1);
        this._refresh();
      }, RETRY_MS);
    });
  }

  _ws(command, data = {}) {
    if (STARTS.has(command)) this._askedAt = Date.now();
    return this._hass.connection.sendMessagePromise(
      { type: `${PREFIX}/${command}`, language: locale.language, ...data });
  }

  _navigate(path) {
    window.history.pushState(null, "", path);
    window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
  }

  _go(id) {
    this._navigate(id ? `${PAGE_URL}/${encodeURIComponent(id)}` : PAGE_URL);
  }

  /** To the tab that opened this view, otherwise to the overview. */
  _goBack() {
    if (this.pages?.from) this._navigate(this.pages.from);
    else this._go();
  }

  /** After a restart the gateways follow later than the page, and one can fail later. */
  _watch() {
    clearTimeout(this._watching);
    if (!this.isConnected) return;
    this._watching = setTimeout(async () => {
      const info = await this._ws("info").catch(() => null);
      const seen = ({ gateways, automatic, deviations, storage_copies: copies }) => JSON.stringify([gateways, automatic, deviations, copies]);
      if (info && seen(info) !== seen(this._info)) await this._refresh();
      else this._watch();
    }, this._info.gateways.every((gateway) => gateway.available) && !this._awaitsAccess && !this._info.storage_copies.running && !this._setupWaits ? WATCH_MS : RETRY_MS);
  }

  /** A check is ready to be written, but write access has to be turned on first. */
  get _awaitsAccess() {
    return ["gateway_check", "copy_check", "link_check"].includes(this._job?.kind) && this._job.id !== this._closedJob &&
      this._info.gateways.some((gateway) => gateway.entry_id === this._job.result?.entry_id && !gateway.writes_allowed);
  }

  /** New devices can only be taken over with write access. */
  get _setupWaits() {
    return this._selected === SETUP && this._info.gateways.some((gateway) => !gateway.writes_allowed);
  }

  async _refresh() {
    try {
      const state = () => JSON.stringify(this._loaded.map((gateway) => [gateway.entry_id, gateway.available]));
      const before = this._info && state();
      this._info = await this._ws("info");
      if (this._message?.connection) this._message = null;
      this._watch();
      this._loadContents();
      this._checkTarget(state() !== before);
    } catch (err) {
      // The subscription tries again and refreshes then.
      if (err?.code !== "unknown_command") this._fail(err, true);
    }
    this._render();
  }

  _onJob(job) {
    if (!job) {
      this._job = null;
      this._lines = [];
      this._render();
      return;
    }
    if (job.first_line === 0) this._lines = [];
    this._lines.push(...job.lines);
    const before = this._job;
    this._job = job;
    const news = !before || before.id !== job.id || before.state !== job.state;
    if (news && job.state === "failed") this._unfolded.add(`log-${job.id}`);
    if (news && before?.id === job.id && job.state === "done") {
      this._ended = { id: job.id, at: Date.now() };
      setTimeout(() => { if (this._ended?.id === job.id) this._ended = null; }, POP_MS);
    }
    if (news && before?.id === job.id && before.state === "running" && job.state !== "running") this._feel(job);
    if (news && job.state !== "running") {
      this._refresh();
      this._setup?.refresh();
      this._links?.refresh();
    }
    // An opened backup shows only its own jobs. Rendering would close its list of gateways.
    if (news || !this._selected || job.backup_id === this._selected || [COPY, LINKS].includes(this._selected)
      || (this._selected === SETUP && job.setup)) this._render();
    if (news && job.state === "running" && Date.now() - (this._askedAt || 0) < 10000) {
      this._askedAt = 0;
      // The button may be far below what now happens. A dialog closes first and gives the focus back.
      setTimeout(() => this.shadowRoot.querySelector(".flow")?.scrollIntoView({ block: "center",
        behavior: this.hasAttribute("calm") || matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }), 300);
    }
  }

  /** The end of a job that wrote or read much, felt on the phone where this page is still open. Checks are short. */
  _feel(job) {
    if (!this._finger || document.hidden || !(job.kind in FLOWS)) return;
    const missed = job.state === "done" && (job.result?.outcome === "incomplete" || job.result?.missing?.length || job.result?.devices?.some?.((device) => device.errors?.length) ||
      job.result?.home?.error || job.result?.home?.blocked?.length);
    window.dispatchEvent(new CustomEvent("haptic", { detail: job.state === "failed" ? "failure" : missed ? "warning" : "success" }));
  }

  /** With ``connection`` the message goes as soon as Home Assistant answers again. */
  _fail(err, connection = false) {
    window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
    this._message = { tone: "bad", text: (err && err.message) || t("Unknown error"), connection };
    this._render();
  }

  async _run(action) {
    this._message = null;
    try {
      await action();
    } catch (err) {
      this._fail(err);
    }
  }

  get _busy() {
    return Boolean(this._job && this._job.state === "running");
  }

  get _loaded() {
    return this._info.gateways.filter((gateway) => gateway.loaded);
  }

  get _backup() {
    return this._info.backups.find((backup) => backup.id === this._selected);
  }

  // -- dialogs --------------------------------------------------------------

  _show(title, content, ...buttons) {
    this._dialog.replaceChildren(el("div", { className: "stack" }, el("h2", {}, title), ...content,
      el("div", { className: "row end" }, ...buttons)));
    this._dialog.setAttribute("aria-label", title);
    if (!this._dialog.open) this._dialog.showModal();
  }

  _confirm(title, lines, label, action, danger = false) {
    this._show(title, lines.map((line) => el("p", {}, line)),
      this._button(t("Cancel"), () => this._dialog.close(), { plain: true }),
      this._button(label, () => { this._dialog.close(); action(); }, { primary: !danger, danger }));
  }

  _help() {
    this._show(t("In short"), [
      el("div", { className: "tight" }, el("h3", {}, "Home Assistant"),
        el("p", { className: "muted" }, t("Names, areas, helpers, automations and dashboards around your OPUS devices. You need it when the gateway was deleted or replaced in Home Assistant."))),
      el("div", { className: "tight" }, el("h3", {}, "Gateway"),
        el("p", { className: "muted" }, t("What the gateway knows about each device. You need it when a device was deleted there. Name, settings and buttons come back. You set room, heating calendar and repeater by hand."))),
      el("div", { className: "tight" }, el("h3", {}, t("Device deleted in the gateway?")),
        el("ol", { className: "muted" },
          el("li", {}, t("Learn it in again: at the gateway in Home Assistant press “Start learn mode”, then press the learn button on the device.")),
          el("li", {}, t("Open the gateway backup, select the device, check it and write it back.")),
          el("li", {}, t("Restore the Home Assistant backup."))),
        el("p", { className: "muted" }, t("For another device in its place, use “Replace an actuator” in the opened backup."))),
      el("div", { className: "tight" }, el("h3", {}, t("Page gone?")),
        el("p", { className: "muted" }, t("It is there as long as a gateway is set up. If you deleted the gateway, add it again. Your backups are kept."))),
      this._info && el("p", { className: "muted" }, t("Stored in: {folder}", { folder: this._info.folder })),
    ], this._button(t("Close"), () => this._dialog.close(), { primary: true }));
  }

  /**
   * Set the password once ("set"), change it ("change") or start over after
   * it was forgotten ("reset"). Nothing typed here is kept after the dialog.
   */
  _passwordDialog(mode, then) {
    const current = mode === "change" && this._passwordField(t("Current password"), "current-password");
    const first = this._passwordField(t("New password"), "new-password");
    const second = this._passwordField(t("Repeat password"), "new-password");
    const kept = mode !== "change" && this._switch(t("I have written the password down"), null, false);
    const error = el("div", { className: "note bad", role: "alert", hidden: true }, icon(ICONS.bad), el("div"));
    const complain = (text) => { error.lastChild.textContent = text; error.hidden = false; };
    const save = this._button(t(mode === "change" ? "Change password" : "Set password"), async () => {
      const password = first.value;
      if (current && !current.value) return complain(t("Enter the current password."));
      if (password.length < this._info.min_password_length) {
        return complain(t("At least {number} characters, please.", { number: this._info.min_password_length }));
      }
      if (password !== second.value) return complain(t("The passwords do not match."));
      if (kept && !kept.querySelector("input").checked) return complain(t("Write the password down first."));
      save.disabled = true;
      try {
        const result = current
          ? await this._ws("key_change", { current_password: current.value, new_password: password })
          : await this._ws("key_set", { password, replace: mode === "reset" });
        const text = !result ? t("The password is set.")
          : [t("The password is changed."),
            result.changed && t("Backups with the new password: {number}.", { number: result.changed }),
            result.kept && t("Backups that keep another password: {number}.", { number: result.kept }),
          ].filter(Boolean).join(" ");
        // It may have been closed meanwhile, or show something else.
        if (save.isConnected) this._dialog.close();
        await this._refresh();
        this._message = { tone: "good", text };
        if (then && this._info.key) then();
        else this._render();
      } catch (err) {
        if (!save.isConnected) return this._fail(err);
        window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
        save.disabled = false;
        complain(err.message || t("Unknown error"));
      }
      return undefined;
    }, { primary: mode !== "reset", danger: mode === "reset" });
    const title = { set: t("Set a password"), change: t("Change password"), reset: t("Start over with a new password") }[mode];
    this._show(title, [
      mode === "set" && el("p", {}, t("You set this password once. After that backups run without it. You need it to open a backup or to write one back.")),
      mode === "change" && el("p", {}, t("The backups stored here get the new password. Files you downloaded keep the old one.")),
      mode === "change" && this._info.storage_copies.storage && el("p", {}, t("Copies on the network storage are renewed. Those that are only there keep the old password.")),
      mode === "reset" && this._note("bad", t("The backups made so far keep the old password. Without it they cannot be opened again.")),
      current, first, second,
      mode !== "change" && this._note("warn", t("Without this password no backup can be opened again. Nobody can reset it, and it is not stored anywhere. Write it down or keep it in a password manager.")),
      !window.isSecureContext && this._note("warn", t("Without HTTPS the password crosses your network unencrypted. Use one that you use nowhere else.")),
      kept, error,
      mode === "change" && this._button(t("Forgot the password?"), () => this._passwordDialog("reset"), { plain: true }),
    ], this._button(t("Cancel"), () => this._dialog.close(), { plain: true }), save);
    (current || first).focus();
  }

  _gatewayDialog() {
    if (!this._info.key) return this._passwordDialog("set", () => this._gatewayDialog());
    const radio = this._switch(t("Thorough backup"),
      t("Queries actuators and heating zones by radio, including repeaters and heating calendars. Takes a few minutes."), false);
    const gateways = this._loaded;
    const target = this._gatewaySelect(gateways[0].entry_id, () => {});
    const error = el("div", { className: "note bad", role: "alert", hidden: true }, icon(ICONS.bad), el("div"));
    const complain = (text) => { error.lastChild.textContent = text; error.hidden = false; };
    const save = this._button(t("Back up"), async () => {
      save.disabled = true;
      try {
        await this._ws("gateway_create", { entry_id: target ? target.value : gateways[0].entry_id,
          radio: radio.querySelector("input").checked });
        this._message = null;
        // It may have been closed meanwhile, or show something else.
        if (save.isConnected) this._dialog.close();
      } catch (err) {
        if (!save.isConnected) return this._fail(err);
        window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
        save.disabled = false;
        complain(err.message || t("Unknown error"));
      }
      return undefined;
    }, { primary: true });
    this._show(t("Back up gateway"), [
      target,
      !target && this._info.gateways.length > 1
        && el("p", {}, t("Only {gateway} is loaded in Home Assistant and will be backed up.", { gateway: gateways[0].title })),
      el("p", { className: "muted" }, t("The backup is encrypted. You only need your password to open it.")),
      radio, error,
    ], this._button(t("Cancel"), () => this._dialog.close(), { plain: true }), save);
    return undefined;
  }

  _automaticDialog() {
    if (!this._info.key) return this._passwordDialog("set", () => this._automaticDialog());
    const { automatic } = this._info;
    const on = this._switch(t("Back up after changes"),
      t("There is no fixed schedule. A backup is only made if something was changed on the gateway:"),
      automatic.enabled);
    const reasons = el("div", { className: "tight" },
      el("ul", { className: "muted" }, ...["a device is new", "a device was removed",
        "name, room, settings, links or repeater mode of a device were changed", "the gateway has another firmware",
      ].map((text) => el("li", {}, t(text)))),
      el("p", { className: "muted" }, t("If nothing was changed, nothing is backed up.")));
    const warn = this._switch(t("Warn about unexpected changes"),
      t("Tells you if a device is new or missing, or if its name, room, settings or links are not as you confirmed them. What you change on this page counts as wanted. When you switch it on, the present state counts as confirmed."),
      this._info.deviations.enabled, null, !automatic.enabled);
    const [enabled, warned] = [on, warn].map((row) => row.querySelector("input"));
    // It compares what the nightly look reads, so it needs that one.
    enabled.addEventListener("change", () => { warned.disabled = !enabled.checked; });
    const at = el("input", { type: "time", value: automatic.at, required: true });
    const number = (value, min, max) => el("input", { type: "number", value, min, max, step: 1, required: true,
      onchange: () => { name(); preview(); } });
    const last = number(automatic.keep_last, 1, 50);
    const months = number(automatic.keep_months, 0, 24);
    const field = (label, input, hint) => el("label", { className: "tight" }, el("span", {}, label), input,
      hint && el("span", { className: "muted" }, hint));
    const error = el("div", { className: "note bad", role: "alert", hidden: true }, icon(ICONS.bad), el("div"));
    const complain = (text) => { error.lastChild.textContent = text; error.hidden = false; };
    const gone = el("p", { className: "muted", role: "status" });
    const keep = () => ({ keep_last: last.valueAsNumber, keep_months: months.valueAsNumber });
    const valid = () => last.checkValidity() && months.checkValidity();
    const title = el("summary");
    const name = () => {
      if (valid()) title.textContent = t("Tidy up old backups (keep the last {last}, and one per month for {months} months)",
        { last: last.value, months: months.value });
    };
    let asked = 0;
    const preview = async () => {
      const number = ++asked;
      gone.textContent = "";
      if (!valid()) return;
      try {
        const ids = await this._ws("automatic_preview", keep());
        if (number !== asked) return;
        const names = ids.map((id) => this._info.backups.find((backup) => backup.id === id)).filter(Boolean).map(made);
        gone.textContent = names.length ? t("The next automatic backup would delete: {backups}", { backups: names.join("; ") })
          : t("The next automatic backup would delete nothing.");
      } catch (err) {
        window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
        if (number === asked) complain(err.message || t("Unknown error"));
      }
    };
    const save = this._button(t("Save"), async () => {
      if (!at.value) return complain(t("Enter a time."));
      if (!valid()) {
        tidy.open = true;
        return complain(t("Enter whole numbers: 1 to 50 backups and 0 to 24 months."));
      }
      save.disabled = true;
      try {
        // Answers after the first look, which can end in a backup.
        await this._ws("automatic", { enabled: enabled.checked, at: at.value.slice(0, 5), ...keep(),
          warn: enabled.checked && warned.checked });
        this._message = null;
        if (save.isConnected) this._dialog.close();
        await this._refresh();
      } catch (err) {
        if (!save.isConnected) return this._fail(err);
        window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
        save.disabled = false;
        complain(err.message || t("Unknown error"));
      }
      return undefined;
    }, { primary: true });
    const tidy = el("details", {}, title,
      el("p", { className: "muted" }, t("This only decides which old automatic backups are deleted. It does not make any backup.")),
      field(t("Keep the last automatic backups"), last),
      field(t("Also keep one per month, for so many months"), months),
      el("div", { className: "tight" },
        el("p", { className: "muted" }, t("Only automatic backups are tidied up. Those you made or uploaded are never deleted.")), gone));
    name();
    this._show(t("Automatic backup"), [
      on,
      reasons,
      warn,
      field(t("Time of the nightly comparison"), at, t("Then the page looks, without any radio query, whether something was changed. Best after 5 o'clock: around 4 the gateway reads all actuators itself.")),
      tidy,
      this._note("info", t("Back up by hand as well: before an update of the gateway or of Home Assistant, and before you delete a device or learn one in. Best with “Thorough backup”, which also reads heating calendars.")),
      error,
    ], this._button(t("Cancel"), () => this._dialog.close(), { plain: true }), save);
    preview();
    return undefined;
  }

  // -- actions --------------------------------------------------------------

  /** What of Home Assistant goes into the next backup. */
  _wanted() {
    return { skip: [...this._skip], everything: !this._onlyOpus, other_brands: Boolean(this._info.other_brands && this._otherBrands) };
  }

  _create() {
    this._run(() => this._ws("create", this._wanted()));
  }

  _restore(job) {
    const backup = this._info.backups.find((b) => b.id === job.backup_id);
    const now = this._info.ha_version;
    const undo = job.result.undo ?? backup?.safety;
    const then = backup?.ha_version || job.result.ha_version;
    this._confirm(t(undo ? "Undo now?" : "Restore now?"), [
      backup && t("Backup: {backup}", { backup: inLine([inText(made(backup)), version(backup, job.result)]) }),
      t("To: {gateway}", { gateway: `Home Assistant ${now}` }),
      then && then !== now && t("The backup was made with another version of Home Assistant. Look at the check closely."),
      t("Home Assistant will be changed as the check has shown."),
      !undo && t("It is best to create a full Home Assistant backup first."),
    ].filter(Boolean), t(undo ? "Undo" : "Restore"), () => this._run(() => this._ws("restore",
      { backup_id: job.backup_id, apply: true, overwrite: job.result.overwrite, check_id: job.id })));
  }

  /** Go to what was saved before writing; it has the password of the open backup. */
  _undo(id) {
    this._next = this._password ? { id, password: this._password } : null;
    this._go(id);
  }

  _open() {
    const id = this._selected;
    const password = this._openField.value;
    this._openField.value = "";
    if (!password || this._opening) return;
    this._request("_opening", id, password);
  }

  /** Open or compare; leaving the backup or asking again drops the answer. */
  _request(kind, id, password, quiet = false) {
    const request = {};
    const current = () => this[kind] === request;
    this[kind] = request;
    this._run(async () => {
      this._render();
      try {
        await this._load(id, password, current);
      } catch (err) {
        if (current() && !quiet) throw err;
      } finally {
        if (current()) {
          this[kind] = null;
          this._render();
        }
      }
    });
  }

  async _load(id, password, current) {
    if (this._backup?.kind === "ha") {
      const content = await this._ws("show", { backup_id: id, password });
      if (!current()) return;
      this._password = password;
      this._contents = content.contents;
      this._details = content.details;
      this._render();
      return;
    }
    // Compare with the gateway the backup came from. Refreshing keeps the choice.
    // One that was added again is another entry: ask for it by the backup.
    const chosen = this._opened && this._loaded.some((gateway) => gateway.entry_id === this._target) && this._target;
    const content = await this._ws("gateway_show", { backup_id: id, password, ...(chosen && { entry_id: chosen }) });
    if (!current()) return;
    if (!chosen) this._target = content.source;
    // A device that was learned in since the last look is most likely the one
    // to be written back. No answer is not "present".
    const missing = this._wasMissing;
    this._opened = content;
    this._password = password;
    const still = this._compared ? this._missing().map((device) => device.id) : missing;
    missing.filter((device) => !still.includes(device)).forEach((device) => this._chosen.add(device));
    still.forEach((device) => this._chosen.delete(device));
    this._wasMissing = still;
    this._render();
  }

  /** Whether the chosen gateway said which devices it has. */
  get _compared() {
    return this._opened.compared.includes(this._target);
  }

  _compareWith(entryId) {
    this._target = entryId;
    this._chosen.clear();
    // Only the gateway that was chosen before has been asked.
    this._wasMissing = [];
    if (!this._compared) return this._compareAgain();
    // The answer about another one, still on its way, must not replace it.
    this._comparing = null;
    this._wasMissing = this._missing().map((device) => device.id);
    return this._render();
  }

  /** What was compared with a gateway that is gone must not look like another one's. */
  _checkTarget(changed) {
    if (!this._opened) return;
    const { source } = this._opened;
    const has = (gateways, entryId) => gateways.some((gateway) => gateway.entry_id === entryId);
    if (this._target && !has(this._info.gateways, this._target)) {
      this._chosen.clear();
      // What another gateway lacks was never missing on this one.
      if (this._target !== source) this._wasMissing = [];
      this._target = has(this._info.gateways, source) ? source : null;
    } else if (!changed || this._compared || (this._target && !has(this._loaded, this._target))) {
      // Else nothing was compared yet: the backup's own gateway may be back as
      // another entry, or the chosen one is loaded now.
      return;
    }
    this._request("_comparing", this._selected, this._password);
  }

  _compareAgain() {
    const { source } = this._opened;
    if (this._target !== source && !this._loaded.some((gateway) => gateway.entry_id === this._target)) {
      this._target = source;
      this._chosen.clear();
      this._wasMissing = [];
    }
    this._request("_comparing", this._selected, this._password);
  }

  _missing() {
    return this._compared ? this._opened.devices.filter((d) => !d.present_on.includes(this._target)) : [];
  }

  _closeBackup() {
    this._selected = null;
    this._opened = null;
    this._password = null;
    this._next = null;
    this._contents = null;
    this._details = null;
    this._chosen.clear();
    this._overwrite = false;
    this._wasMissing = [];
    this._opening = null;
    this._comparing = null;
    this._history?.close();
    this._project?.close();
    // The log belongs to its job, not to the backup.
    [...this._unfolded].filter((key) => !key.startsWith("log-")).forEach((key) => this._unfolded.delete(key));
    if (this._openField) {
      this._openField.value = this._sheetField.value = "";
      this._sheetBackup = null;
      this._search.value = "";
    }
  }

  _loadHistory() {
    if (this._history) return;
    this._run(async () => {
      const { GERMAN: texts, HistoryView } = await import(HISTORY_URL);
      Object.assign(GERMAN, texts);
      this._history ??= new HistoryView(this, { el, t, inText, made, version });
      this._render();
    });
  }

  _loadCopy() {
    if (this._copy) return;
    this._run(async () => {
      const { GERMAN: texts, SettingsCopyView } = await import(COPY_URL);
      Object.assign(GERMAN, texts);
      this._copy ??= new SettingsCopyView(this, { el, t, count, badge, title: TITLE });
      this._render();
    });
  }

  _loadLinks() {
    if (this._links) return;
    this._run(async () => {
      const { GERMAN: texts, LinkEditView } = await import(LINKS_URL);
      Object.assign(GERMAN, texts);
      this._links ??= new LinkEditView(this, { el, t, count, badge, title: TITLE });
      this._render();
    });
  }

  _loadProject() {
    if (this._project) return;
    this._run(async () => {
      const { GERMAN: texts, ProjectView } = await import(PROJECT_URL);
      Object.assign(GERMAN, texts);
      this._project ??= new ProjectView(this, { el, icon, t });
      this._render();
    });
  }

  _loadSetup() {
    if (this._setup) return;
    this._run(async () => {
      const [{ GERMAN: texts, DeviceSetupView }, { GERMAN: more, settingEditor }] = await Promise.all([import(SETUP_URL), import(COPY_URL)]);
      Object.assign(GERMAN, more, texts);
      this._setup ??= new DeviceSetupView(this, { el, t, badge, when, settingEditor, title: TITLE });
      this._render();
    });
  }

  _loadContents() {
    const id = this._selected;
    if (!id || this._contents || this._backup?.kind !== "ha" || this._backup.error) return;
    if (this._backup.encryption && !this._password) return;
    this._run(async () => {
      const content = await this._ws("show", { backup_id: id, ...this._withPassword(this._backup) });
      if (this._selected !== id) return;
      this._contents = content.contents;
      this._render();
    });
  }

  /** Only an encrypted Home Assistant backup needs the password again. */
  _withPassword(backup) {
    return backup.encryption ? { password: this._password } : {};
  }

  _gatewayRestore(job) {
    const { replace, home } = job.result;
    const names = job.result.devices.filter((d) => d.changes.length).map((d) => d.name);
    const gateway = this._info.gateways.find((g) => g.entry_id === job.result.entry_id);
    const backup = this._info.backups.find((b) => b.id === job.backup_id);
    const saved = job.result.firmware;
    this._confirm(t(job.result.undo ? "Undo now?" : replace ? "Replace now?" : "Write to the gateway now?"), [
      backup && t("Backup: {backup}", { backup: inLine([inText(made(backup)), firmware(backup, job.result)]) }),
      t("To: {gateway}", { gateway: inLine([gateway.title, firmware(gateway)]) }),
      saved && gateway.firmware && saved !== gateway.firmware && t("The gateway had another firmware when the backup was made. Look at the checked values closely."),
      replace && t("Old device: {name}", { name: replace.old }),
      replace && t("Replacement: {name}", { name: replace.new }),
      names.join("; "),
      names.length > 0 && t("The checked values go to these devices by radio. Wrong values can change how they behave."),
      home?.kept.length > 0 && t("The gateway is loaded again in Home Assistant for this. Its entities are unavailable for a moment.")].filter(Boolean),
    t(job.result.undo ? "Undo" : replace ? "Replace" : "Write back"), () => this._run(() => this._ws("gateway_restore", { check_id: job.id })));
  }

  _download(id) {
    this._run(async () => {
      const signed = await this._hass.connection.sendMessagePromise(
        { type: "auth/sign_path", path: `${VIEW_URL}/${id}?${languageQuery()}`, expires: 30 });
      const link = el("a", { href: signed.path, download: "" });
      this.shadowRoot.append(link);
      link.click();
      link.remove();
    });
  }

  _delete(backup) {
    this._confirm(t("Delete the backup?"), [inLine([this._name(backup), inText(made(backup)), version(backup, this._selected === backup.id && (this._opened || this._details))]),
      this._info.storage_copies.storage && backup.encryption && t("A copy on the network storage stays there."),
      backup.safety && t("Without it, what was written can no longer be undone."),
      t("This cannot be undone.")].filter(Boolean), t("Delete"), () => this._run(async () => {
      await this._ws("delete", { backup_id: backup.id });
      if (this._selected === backup.id) this._go();
      await this._refresh();
    }), true);
  }

  _upload() {
    const file = this._file.files[0];
    this._file.value = "";
    if (!file) return;
    this._run(async () => {
      if (file.size > MAX_UPLOAD) throw new Error(t("The file is too large."));
      const query = languageQuery();
      query.set("name", file.name);
      const response = await this._hass.fetchWithAuth(`${VIEW_URL}?${query}`, { method: "POST", body: file });
      const answer = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(answer.message || `HTTP ${response.status}`);
      this._message = { tone: "good", text: t("The backup has been uploaded.") };
      await this._refresh();
    });
  }

  // -- building blocks ------------------------------------------------------

  _button(text, onclick, { primary, danger, plain, disabled, name } = {}) {
    return el("button", { type: "button", onclick, disabled: Boolean(disabled),
      className: `btn${primary ? " primary" : danger ? " danger" : plain ? " plain" : ""}` },
    name && icon(name), text);
  }

  _iconButton(name, label, onclick, disabled = false) {
    const button = el("button", { type: "button", className: "icon", title: label, onclick, disabled }, icon(name));
    button.setAttribute("aria-label", label);
    return button;
  }

  _note(tone, ...content) {
    return el("div", { className: `note ${tone}`, role: tone === "bad" ? "alert" : "status" },
      icon(ICONS[tone] || ICONS.info), el("div", {}, ...content));
  }

  /** What is missing for writing, with the way there. */
  _accessNote() {
    return this._note("warn",
      el("p", {}, t("Turn on write access first: Settings > Devices & services > {title} > Configure > Write access to device settings.", { title: TITLE })),
      el("div", {}, this._button(t("Open settings"), () => this._navigate("/config/integrations/integration/opus_greennet"))));
  }

  _switch(title, text, checked, onchange, disabled = false) {
    const input = el("input", { type: "checkbox", checked, disabled });
    input.setAttribute("role", "switch");
    if (onchange) input.addEventListener("change", () => onchange(input.checked));
    return el("label", { className: "switch" }, el("span", { className: "tight" }, el("span", {}, title),
      text && el("span", { className: "muted" }, text)), input);
  }

  /** A gateway that was chosen instead of the saved one stays visible. */
  _gatewaySelect(selected, onchange, always = false) {
    const gateways = this._info.gateways.filter((gateway) => gateway.loaded || gateway.entry_id === selected);
    if (gateways.length < (selected && !always ? 2 : 1)) return null;
    const box = el("select", { onchange: (event) => onchange(event.target.value) },
      !selected && el("option", { value: "", selected: true, disabled: true }, t("Compare with a gateway …")),
      ...gateways.map((gateway) => el("option", { value: gateway.entry_id,
        selected: gateway.entry_id === selected }, gateway.title)));
    box.setAttribute("aria-label", "Gateway");
    return box;
  }

  /** A <details> that keeps its state over rendering. */
  _fold(key, title, ...content) {
    const box = el("details", { open: this._unfolded.has(key) }, el("summary", {}, title), ...content);
    box.dataset.key = key;
    box.addEventListener("toggle", () => {
      if (!box.isConnected) return;
      if (box.open) this._unfolded.add(key);
      else this._unfolded.delete(key);
    });
    return box;
  }

  _steps(names, now) {
    return el("ol", { className: "steps" }, ...names.map((name, index) => {
      const step = el("li", { className: index < now ? "on" : index === now ? "on now" : "" }, name);
      if (index === now) step.setAttribute("aria-current", "step");
      return step;
    }));
  }

  _name(backup) {
    return backup.kind === "ha" ? "Home Assistant" : "Gateway";
  }

  // -- rendering ------------------------------------------------------------

  _render() {
    if (!this._main) return;
    const focused = this.shadowRoot.activeElement;
    const key = focused && this._main.contains(focused) ? focusKey(focused) : null;
    const backup = this._info && this._selected ? this._backup : null;
    this._menu.hidden = Boolean(this._selected);
    this._back.hidden = !this._selected;
    this._tabs.hidden = Boolean(this._selected);
    this._heading.textContent = this._selected === HISTORY ? t("What changed") : this._selected === COPY ? t("Settings and templates") : this._selected === LINKS ? t("Link wall switches") : this._selected === PROJECT ? t("Compare with ConfigTool project")
      : this._selected === SETUP ? t("Set up a new actuator") : this._selected === REPLACE ? t("Replace a broken device") : this._selected === SHEET ? t("Emergency sheet") : !backup ? TITLE : backup.kind === "ha" ? t("Home Assistant backup") : t("Gateway backup");
    const parts = [this._message && this._note(this._message.tone, this._message.text)];
    if (this._info) {
      if (!this._selected) parts.push(...this._home());
      else if (this._selected === HISTORY) {
        parts.push(...(this._history?.render(this._info.backups) || [el("p", { className: "muted waiting" }, t("Loading …"))]));
      }
      else if (this._selected === COPY) {
        parts.push(...(this._copy?.render() || [el("p", { className: "muted waiting" }, t("Loading …"))]));
      }
      else if (this._selected === LINKS) {
        parts.push(...(this._links?.render() || [el("p", { className: "muted waiting" }, t("Loading …"))]));
      }
      else if (this._selected === PROJECT) {
        parts.push(...(this._project?.render(this._info) || [el("p", { className: "muted waiting" }, t("Loading …"))]));
      }
      else if (this._selected === SETUP) {
        parts.push(...(this._setup?.render() || [el("p", { className: "muted waiting" }, t("Loading …"))]));
      }
      else if (this._selected === REPLACE) parts.push(...this._replaceStart());
      else if (this._selected === SHEET) parts.push(...this._sheetStart());
      else if (!backup) {
        parts.push(this._note("warn", t("This backup no longer exists.")),
          el("div", {}, this._button(t("To the overview"), () => this._go(), { primary: true })));
      } else parts.push(...this._detail(backup));
    }
    this._main.replaceChildren(...parts.filter(Boolean));
    this._filter();
    this._copy?.filter();
    this._links?.filter();
    this._setup?.filter();
    const log = this.shadowRoot.querySelector(".log");
    if (log && this._busy) log.scrollTop = log.scrollHeight;
    if (!focused || focused === this.shadowRoot.activeElement) return;
    // Everything else is new: go on with what does the same.
    if (focused.isConnected) focused.focus();
    else [...this._main.querySelectorAll(FOCUSABLE)].find((node) => focusKey(node) === key)?.focus({ preventScroll: true });
  }

  _home() {
    const { gateways, backups } = this._info;
    const latest = (kind) => backups.filter((b) => b.kind === kind && !b.error && !b.uploaded && !b.partial && !b.safety)
      .map((b) => b.stored_at).sort((a, b) => new Date(b) - new Date(a))[0];
    const ha = latest("ha");
    const gateway = latest("gateway");
    return [this._status(ha, gateway), this._homeJob(),
      gateways.length > 0 && el("div", { className: "cards" }, this._haCard(ha), this._gatewayCard(gateway)),
      this._list(), gateways.length > 0 && this._sheetCard(), gateways.length > 0 && this._howCard(), this._storageCard(), this._advanced()];
  }

  _createAll() {
    // Gateways are always encrypted, so the password comes first.
    if (!this._info.key) return this._passwordDialog("set", () => this._createAll());
    return this._run(() => this._ws("create_all", this._wanted()));
  }

  _sheetCard() {
    return el("section", { className: "card" }, el("div", { className: "head", style: "flex-wrap: wrap" }, badge("mdi:printer"),
      el("div", { className: "tight", style: "flex: 1 1 200px" }, el("h2", {}, t("Emergency sheet")),
        el("p", { className: "muted" }, t("All actuators by room and what to do after a total failure, to print or save as PDF. Without keys and passwords."))),
      this._button(t("Open"), () => this._go(SHEET), { name: "mdi:printer" })));
  }

  /** The sheet is made from a gateway backup, usually the newest one. */
  _sheetStart() {
    const backups = this._info.backups.filter((backup) => backup.kind === "gateway" && !backup.error && !backup.safety);
    const back = this._button(t("To the backups"), () => this._go(), { plain: true });
    const intro = [el("div", { className: "head" }, badge("mdi:printer"), el("div", { className: "tight" },
      el("h2", {}, t("Emergency sheet")),
      el("p", { className: "muted" }, t("All actuators by room and what to do after a total failure, to print or save as PDF. Without keys and passwords.")))),
    el("p", {}, t("Print it now and keep it with your papers. You need it when nothing works any more."))];
    if (!backups.length) {
      return [el("section", { className: "card stack" }, ...intro,
        this._note("warn", t("There is no gateway backup yet. The sheet is made from one.")), el("div", {}, back))];
    }
    if (!backups.some((backup) => backup.id === this._sheetBackup)) {
      // The newest complete one that was made here.
      this._sheetBackup = (backups.find((backup) => !backup.partial && !backup.uploaded)
        || backups.find((backup) => !backup.partial) || backups[0]).id;
    }
    // Two gateways are often backed up within the same minute.
    const label = (backup) => [`${this._name(backup)}, ${inText(made(backup))}`, firmware(backup), backup.partial && t("incomplete")].filter(Boolean).join(" · ");
    const labels = backups.map(label);
    const seconds = (backup, index) => (labels.filter((text) => text === labels[index]).length > 1
      ? ` (:${String(new Date(backup.stored_at).getSeconds()).padStart(2, "0")})` : "");
    const box = el("select", { onchange: () => { this._sheetBackup = box.value; } }, ...backups.map((backup, index) =>
      el("option", { value: backup.id, selected: backup.id === this._sheetBackup }, labels[index] + seconds(backup, index))));
    box.setAttribute("aria-label", t("Choose a gateway backup"));
    const show = this._button(t("Show"), () => {
      if (!this._sheetField.value) return this._fail(new Error(t("Enter the password of the backup.")));
      return this._emergencySheet(show, this._sheetBackup, this._sheetField.value);
    }, { primary: true, name: "mdi:printer" });
    return [el("form", { className: "card stack", onsubmit: (event) => { event.preventDefault(); show.click(); } }, ...intro,
      this._info.gateways.length > 1 && this._note("info", t("Every gateway has its own backup and needs its own sheet. The sheet names its gateway.")),
      el("div", { className: "field" }, box), el("div", { className: "field" }, this._sheetField),
      el("div", { className: "row" }, show, back))];
  }

  /** The settings of the backups in one place. */
  _howCard() {
    const { key } = this._info;
    const line = (name, title, text, button) => el("div", { className: "head", style: "flex-wrap: wrap" }, badge(name, "", true),
      el("div", { className: "tight", style: "flex: 1 1 200px" }, el("h3", {}, title), text), button);
    return el("section", { className: "card stack" }, el("h2", {}, t("How backups are made")),
      line("mdi:calendar-clock", t("Automatic"), this._automatic(),
        this._button(t("Change"), () => this._automaticDialog(), { plain: true, disabled: this._busy })),
      line("mdi:lock-outline", t("Password"),
        el("p", { className: "muted" }, t(key && !key.unreadable ? "Set. You only need it to open a backup or to play it back."
          : key ? "The key for gateway backups cannot be read. Set a new password. Backups made before keep the old one."
            : "Not set yet. You set it with the first gateway backup.")),
        key?.unreadable ? this._button(t("Set a new password"), () => this._passwordDialog("reset"), { plain: true, disabled: this._busy })
          : key ? this._button(t("Change"), () => this._passwordDialog("change"), { plain: true, disabled: this._busy })
            : this._button(t("Set a password"), () => this._passwordDialog("set"), { disabled: this._busy })));
  }

  /** What is rarely needed, folded away. */
  _advanced() {
    const line = (name, title, text, button) => el("div", { className: "head", style: "flex-wrap: wrap" }, badge(name, "", true),
      el("div", { className: "tight", style: "flex: 1 1 200px" }, el("h3", {}, title), el("p", { className: "muted" }, text)), button);
    return this._fold("advanced", t("For advanced users"), el("div", { className: "card stack", style: "margin-top: 12px" },
      line("mdi:upload", t("Upload a backup"), t("A backup file you downloaded from this page before."),
        this._button(t("Upload"), () => this._file.click(), { disabled: this._busy })),
      this._info.gateways.length > 0 && line("mdi:file-compare", t("Compare with ConfigTool project"),
        t("Shows what differs between the gateway and a project file of the OPUS ConfigTool."),
        this._button(t("Open"), () => this._go(PROJECT)))));
  }

  /** Replacing a device needs a gateway backup that knows the old one. */
  _replaceStart() {
    const backups = this._info.backups.filter((backup) => backup.kind === "gateway" && !backup.error && !backup.safety);
    return [
      el("section", { className: "card stack" },
        el("div", { className: "head" }, badge("mdi:swap-horizontal"), el("div", { className: "tight" },
          el("h2", {}, t("Replace a broken device")),
          el("p", { className: "muted" }, t("The new device takes over name, settings and links of the old one, and in Home Assistant its place.")))),
        el("ol", { style: "padding-left: 20px; display: grid; gap: 6px" },
          el("li", {}, t("Learn the new device in at the gateway."), " ",
            this._button(t("New here"), () => this._go(SETUP), { plain: true })),
          el("li", {}, t("Open a gateway backup that still holds the old device. You need your password for it.")),
          el("li", {}, t("There, under “Replace an actuator”, choose the old and the new device.")))),
      el("section", { className: "card stack" }, el("h2", {}, t("Choose a gateway backup")),
        backups.length ? el("div", { className: "list" }, ...backups.slice(0, LIST_LENGTH).map((backup) => this._item(backup, true)))
          : this._note("warn", t("There is no gateway backup yet. Without one the page does not know the settings of the old device.")),
        el("div", {}, this._button(t("To the backups"), () => this._go(), { plain: true }))),
    ];
  }

  _status(ha, gateway) {
    const { gateways } = this._info;
    if (!gateways.length) {
      return el("div", { className: "card stack" },
        el("div", { className: "head" }, badge("mdi:lan-disconnect", "warn"), el("div", { className: "tight" },
          el("h1", {}, t("No gateway set up")),
          el("p", { className: "muted" }, t("Your backups are still here. Add the gateway again to use them.")))),
        el("div", {}, this._button(t("Add gateway"), () => this._navigate("/config/integrations/dashboard"),
          { primary: true, name: "mdi:plus" })));
    }
    // The list cannot tell which gateway an encrypted backup belongs to.
    const title = ha && gateway ? t("Backups of Home Assistant and gateways are stored") : ha ? t("Gateway not backed up yet")
      : gateway ? t("Home Assistant not backed up yet") : t("Nothing backed up yet");
    return el("div", { className: "head", style: "flex-wrap: wrap" },
      badge(ha && gateway ? "mdi:shield-check" : "mdi:shield-alert", ha && gateway ? "good" : "warn"),
      el("div", { className: "tight", style: "flex: 1 1 240px" }, el("h1", {}, title),
        ...gateways.map((g) => el("p", { className: "muted" }, el("span", { className: `dot${g.available ? "" : " off"}` }),
          t(g.available ? "{gateway} connected" : "{gateway} not connected", { gateway: g.title }))),
        el("p", { className: "muted" }, t("Home Assistant and every gateway, one after the other. No device is asked by radio."))),
      this._button(t("Back up everything now"), () => this._createAll(), { primary: true, disabled: this._busy, name: "mdi:shield-check" }));
  }

  _last(date) {
    return el("p", { className: "muted" }, date ? t("Last backup {when}", { when: inText(when(date)) }) : t("Never backed up"));
  }

  _haCard(last) {
    return el("section", { className: "card" },
      el("div", { className: "head" }, badge("mdi:home-assistant"),
        el("div", { className: "tight" }, el("h2", {}, "Home Assistant"), this._last(last))),
      el("p", {}, t("Devices, names, areas and labels are always included. Also:")),
      el("div", { className: "row" }, ...Object.entries(PARTS).map(([key, title]) => {
        const on = !this._skip.has(key);
        const chip = el("button", { type: "button", className: "chip", disabled: this._busy, onclick: () => {
          if (on) this._skip.add(key);
          else this._skip.delete(key);
          this._render();
          this.shadowRoot.querySelector(`[data-part=${key}]`)?.focus();
        } }, icon(on ? "mdi:check" : "mdi:plus"), t(title));
        chip.dataset.part = key;
        chip.setAttribute("aria-pressed", String(on));
        return chip;
      })),
      this._switch(t("Only what uses OPUS devices"), null, this._onlyOpus,
        (checked) => { this._onlyOpus = checked; }, this._busy),
      this._info.other_brands && this._switch(t("Places of devices of other brands"), t("Where they are in “My home”. They are not part of OPUS, so this is off at first."),
        Boolean(this._otherBrands), (checked) => { this._otherBrands = checked; }, this._busy),
      el("p", { className: "muted" }, t(this._info.key ? "Encrypted. You need your password to open it."
        : "Not encrypted, because no password is set yet.")),
      el("div", { className: "push" }, this._button(t("Back up now"), () => this._create(),
        { disabled: this._busy, name: "mdi:content-save" })));
  }

  /** What the last look at a gateway found, in a few words. */
  _looked(result) {
    if (result.outcome === "unchanged") return t(result.incomplete ? "nothing changed, the last backup is still incomplete" : "nothing changed");
    if (result.outcome === "failed") return t("failed: {error}", { error: result.error });
    const names = (list) => [...list.slice(0, 3), list.length > 3 && t("{number} more", { number: list.length - 3 })]
      .filter(Boolean).join(", ");
    const [old, now] = result.firmware;
    return [t(result.incomplete ? "backed up, incomplete" : "backed up"),
      now && t("firmware {old}, now {new}", { old, new: now }),
      result.new.length && t("new: {names}", { names: names(result.new) }),
      result.removed.length && t("removed: {names}", { names: names(result.removed) }),
      result.changed.length && t("changed: {names}", { names: names(result.changed) }),
    ].filter(Boolean).join(", ");
  }

  _automatic() {
    const { automatic, gateways } = this._info;
    if (!automatic.enabled) return el("p", { className: "muted" }, t("Automatic backup is off"));
    const { last } = automatic;
    return el("div", { className: "tight" },
      el("p", {}, t("Automatic backup after changes, next look {when}", { when: inText(when(automatic.next)) })),
      ...(last?.results || []).map((result) => el("p", { className: "muted" },
        gateways.length > 1 && `${result.title}: `,
        t("Last look {when}: {result}", { when: inText(when(last.time)), result: this._looked(result) }))));
  }

  /** What the user has not confirmed yet, device by device. */
  _deviations() {
    const { found } = this._info.deviations;
    if (!found.length) return null;
    const confirm = async (devices) => {
      try {
        for (const id of new Set(devices.map((device) => device.entry_id))) {
          await this._ws("confirm_changes", { entry_id: id,
            marks: devices.filter((device) => device.entry_id === id).map((device) => device.mark) });
        }
        this._message = null;
      } catch (err) {
        this._fail(err);
      }
      await this._refresh();
    };
    const button = (text, devices, label) => {
      const made = this._button(text, () => { made.disabled = true; confirm(devices); }, { plain: true });
      if (label) made.setAttribute("aria-label", label);
      return made;
    };
    return el("div", { className: "note warn", role: "status" }, icon(ICONS.warn), el("div", { className: "deviations" },
      el("strong", {}, t("Unexpected changes")),
      el("p", {}, t("This differs from the state you confirmed last. “What changed” shows old and new values if there is a backup from before and after.")),
      ...found.map((device) => el("div", { className: "row" },
        el("div", { className: "tight", style: "flex: 1" }, el("strong", {}, device.name), el("span", {}, device.changes.join("; "))),
        button(t("This is wanted"), [device], t("{name}: this is wanted", { name: device.name })))),
      found.length > 1 && button(t("All of this is wanted"), found)));
  }

  _gatewayCard(last) {
    return el("section", { className: "card" },
      el("div", { className: "head" }, badge("mdi:router-wireless"),
        el("div", { className: "tight" }, el("h2", {}, "Gateway"), this._last(last))),
      el("p", {}, t("Name, room, settings, button links and keys of every device.")),
      el("p", { className: "muted" }, t(this._info.key
        ? "Encrypted. You only need your password to open a backup. Nothing is changed on the gateway."
        : "Encrypted. You set a password once, after that backups need none. Nothing is changed on the gateway.")),
      this._info.key?.unreadable && this._note("warn", t("The key for gateway backups cannot be read. Set a new password. Backups made before keep the old one.")),
      this._deviations(),
      el("div", { className: "push row" },
        this._button(t("Back up gateway"), () => this._gatewayDialog(),
          { disabled: this._busy || !this._loaded.length, name: "mdi:lock" })));
  }

  /** The copies on a network storage of Home Assistant. */
  _storageCard() {
    const { storage_copies: copies, key, backups } = this._info;
    const plain = backups.some((backup) => backup.kind === "ha" && !backup.encryption && !backup.error);
    const { storage, missing, error, running, storage_state: state } = copies;
    const [tone, name, text] = !copies.supported
      ? ["", "mdi:nas", t("Not available here. It needs Home Assistant OS, which connects the network storage.")]
      : !storage ? ["", "mdi:nas", t("Off. Copies every encrypted backup to a network storage that is set up in Home Assistant.")]
        : running ? ["", "mdi:progress-clock", t("Copying to {storage} …", { storage })]
          : error ? ["warn", "mdi:alert", t("Not everything is on {storage}: {error}", { storage, error })]
            : missing ? ["warn", "mdi:alert", t("Not on {storage} yet: {number}", { storage, number: missing })]
              : ["good", "mdi:check", t("All encrypted backups are on {storage}.", { storage })];
    return el("section", { className: "card stack" },
      el("div", { className: "head" }, badge(name, tone), el("div", { className: "tight" },
        el("h2", {}, t("Copy on a network storage")), el("p", { className: "muted", role: "status" }, text))),
      error && storage && !running && state && el("p", { className: "muted" }, state),
      error && storage && el("p", { className: "muted" }, t("Nothing was changed in your backups here. The page tries again on its own.")),
      copies.supported && storage && plain && el("p", { className: "muted" }, t(key
        ? "Older backups that are not encrypted are not copied."
        : "Backups of Home Assistant are not copied, because they are not encrypted without a password.")),
      copies.supported && el("div", { className: "row" },
        this._button(t(storage ? "Change storage" : "Choose storage"), (event) => this._storageDialog(event.currentTarget),
          { plain: Boolean(storage), name: !storage && "mdi:nas" }),
        storage && !key && this._button(t("Set password"), () => this._passwordDialog("set"), { plain: true }),
        storage && this._button(t("Bring back from there"), (event) => this._copiesDialog(event.currentTarget), { plain: true }),
        storage && !running && this._button(t(error || missing > 0 ? "Copy now" : "Check again"), () => this._run(async () => {
          await this._ws("storage_copy");
          await this._refresh();
        }), { name: "mdi:refresh", plain: !(error || missing > 0) })));
  }

  /** Only what Home Assistant lists can be chosen: no path and no credentials here. */
  _storageDialog(button) {
    button.disabled = true;
    return this._run(async () => {
      const storages = await this._ws("storages").finally(() => { button.disabled = false; });
      if (this._dialog.open) return;
      const { storage } = this._info.storage_copies;
      const usable = storages.filter((entry) => entry.usable);
      const others = storages.filter((entry) => !entry.usable);
      const kinds = { cifs: "Samba", nfs: "NFS" };
      const box = el("select", {}, el("option", { value: "" }, t("No copy")),
        ...usable.map(({ name, type }) => el("option", { value: name, selected: name === storage }, `${name} (${kinds[type]})`)),
        // Else the box would show "No copy", and saving it would switch the copies off unasked.
        storage && !usable.some(({ name }) => name === storage) &&
          el("option", { value: storage, selected: true }, t("{storage} (not available)", { storage })));
      box.setAttribute("aria-label", t("Network storage"));
      const why = ({ usage, read_only: readOnly }) => (readOnly ? t("read-only")
        : usage === "backup" ? t("usage “Backup”, only for the backups of Home Assistant itself")
          : t("usage “Media”, which every user can browse"));
      const error = el("div", { className: "note bad", role: "alert", hidden: true }, icon(ICONS.bad), el("div"));
      const save = this._button(t("Save"), async () => {
        save.disabled = true;
        error.hidden = true;
        try {
          await this._ws("storage_set", { storage: box.value || null });
          if (save.isConnected) this._dialog.close();
          this._message = null;
          await this._refresh();
        } catch (err) {
          if (!save.isConnected) return this._fail(err);
          window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
          save.disabled = false;
          error.lastChild.textContent = err.message || t("Unknown error");
          error.hidden = false;
        }
        return undefined;
      }, { primary: true });
      this._show(t("Copy on a network storage"), [
        (usable.length > 0 || storage) && box,
        !usable.length && this._note("info", t("There is no network storage with the usage “Share” yet.")),
        el("p", { className: "muted" }, t("You add one in Home Assistant under Settings > System > Storage. Choose “Share” as the usage.")),
        others.length > 0 && el("div", { className: "tight" }, el("p", { className: "muted" }, t("Cannot be used for this:")),
          el("ul", { className: "muted" }, ...others.map((entry) => el("li", {}, `${entry.name}: ${why(entry)}`)))),
        el("p", { className: "muted" }, t("Every encrypted backup is copied to the folder “opus_greennet_backups” there and checked. If the storage is off, the copy is made up for later. Old automatic backups are tidied up there as well, other files are never touched.")),
        error,
      ], this._button(t("Cancel"), () => this._dialog.close(), { plain: true }),
      (usable.length > 0 || storage) && save);
    });
  }

  _copiesDialog(button) {
    button.disabled = true;
    return this._run(async () => {
      const there = await this._ws("storage_list").finally(() => { button.disabled = false; });
      if (this._dialog.open) return;
      const error = el("div", { className: "note bad", role: "alert", hidden: true }, icon(ICONS.bad), el("div"));
      const fetch = (backup, row) => this._button(t("Bring back"), async (event) => {
        const own = event.currentTarget;
        own.disabled = true;
        error.hidden = true;
        try {
          await this._ws("storage_fetch", { backup_id: backup.id });
          row.lastChild.replaceWith(el("span", { className: "tag" }, t("is here")));
          await this._refresh();
        } catch (err) {
          if (!own.isConnected) return this._fail(err);
          window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
          own.disabled = false;
          error.lastChild.textContent = err.message || t("Unknown error");
          error.hidden = false;
        }
        return undefined;
      });
      this._show(t("Bring back from the network storage"), [
        el("p", { className: "muted" }, there.length
          ? t("These backups are only on the network storage. Bring one back to open it here. It opens with the password it was made with.")
          : t("There is no backup on the network storage that is not here as well.")),
        there.length > 0 && el("div", { className: "list" }, ...there.map((backup) => {
          const row = el("div", { className: "item" }, el("span", { className: "tight", style: "flex: 1" },
            el("span", {}, this._name(backup)), el("span", { className: "muted" }, made(backup))));
          row.append(fetch(backup, row));
          return row;
        })),
        error,
      ], this._button(t("Close"), () => this._dialog.close(), { primary: true }));
    });
  }

  _list() {
    const { backups } = this._info;
    const shown = this._showAll ? backups : backups.slice(0, LIST_LENGTH);
    const comparable = ["ha", "gateway"].some((kind) => backups.filter((b) => b.kind === kind && !b.error && !b.safety).length > 1);
    return el("section", { className: "card stack" },
      el("div", { className: "row" }, el("h2", { style: "flex: 1" }, t("Backups")),
        comparable && this._button(t("What changed"), () => this._go(HISTORY), { name: "mdi:history" })),
      backups.length ? el("div", { className: "list" }, ...shown.map((backup) => this._item(backup)))
        : el("p", { className: "muted" }, t("Your backups will appear here.")),
      backups.length > shown.length && el("div", {}, this._button(t("Show all {number}", { number: backups.length }),
        () => { this._showAll = true; this._render(); }, { plain: true })));
  }

  _summary(backup) {
    if (backup.error) return backup.error;
    if (backup.kind !== "ha") {
      const job = this._job;
      const read = job?.result?.firmware && job.backup_id === backup.id && job.result;
      return inLine([firmware(backup, (this._selected === backup.id && this._opened) || read), t("Encrypted")], " · ");
    }
    const known = backup.encryption ? this._selected === backup.id && this._details : backup;
    if (!known) return t("Encrypted");
    const { devices, helpers, configs } = known.counts;
    const left = known.skipped.length ? t(", without {parts}", { parts: known.skipped.map((key) => t(Object.hasOwn(PARTS, key) ? PARTS[key] : key)).join(t(" and ")) }) : "";
    return `${version(backup, known)} · ${count(devices, "device", "devices")}, ${count(helpers, "helper", "helpers")}, ` +
      `${count(configs, "automation or script", "automations and scripts")}${left}`;
  }

  /** What was checked in the file without its password, and what was not. */
  _checkLine({ check }) {
    const [good, text] = CHECKS[check?.result] || [];
    return text && el("p", { className: "muted" }, good && el("strong", {}, `${t("Checked")} (${inText(when(check.at))}): `), t(text));
  }

  _item(backup, toReplace = false) {
    const open = () => {
      this._replaceWanted = toReplace;
      this._go(backup.id);
    };
    if (toReplace) {
      return el("div", { className: "item", "data-key": backup.id },
        el("button", { type: "button", className: "open", onclick: open }, badge("mdi:router-wireless", "", true),
          el("span", { className: "tight" }, el("span", {}, `${this._name(backup)}, ${inText(made(backup))}`),
            el("span", { className: "muted" }, this._summary(backup))),
          backup.automatic && el("span", { className: "tag" }, t("automatic"))));
    }
    const row = el("div", { className: `item${backup.safety ? " safety" : ""}`, "data-key": backup.id },
      el("button", { type: "button", className: "open", disabled: Boolean(backup.error), onclick: open },
        badge(backup.safety ? "mdi:undo" : backup.kind === "ha" ? "mdi:home-assistant" : "mdi:router-wireless", backup.error ? "bad" : "", true),
        el("span", { className: "tight" }, el("span", {}, `${this._name(backup)}, ${inText(made(backup))}`),
          el("span", { className: "muted" }, this._summary(backup), CHECKS[backup.check?.result]?.[0] && ` · ${t("Checked")}`)),
        backup.safety && el("span", { className: "tag" }, t("before writing")),
        backup.automatic && el("span", { className: "tag" }, t("automatic")),
        backup.partial && el("span", { className: "tag" }, t("incomplete"))),
      backup.safety && !backup.error && this._button(t("Undo"), () => this._go(backup.id), { plain: true }),
      this._iconButton("mdi:download", t("Download"), () => this._download(backup.id)),
      this._iconButton("mdi:delete-outline", t("Delete"), () => this._delete(backup), this._busy));
    const missing = this._unconfirmed(backup);
    return missing ? el("div", {}, row, missing) : row;
  }

  /** Why something of a backup was to reach a device and is not known to have. */
  _openText(undo) {
    return undo ? "This was to be undone. The device has not confirmed it, for example because it was out of reach."
      : "This was to go from the backup to the device. The device has not confirmed it, for example because it was out of reach.";
  }

  /** Below a backup in the list: what is not confirmed, without opening the backup. */
  _unconfirmed(backup) {
    const parts = {};
    for (const devices of Object.values(this._info.open?.[backup.id] || {})) {
      for (const [id, list] of Object.entries(devices)) parts[id] = [...new Set([...(parts[id] || []), ...list])];
    }
    const ids = Object.keys(parts);
    if (!ids.length) return null;
    const names = { name: "Name", settings: t("Settings"), links: t("links") };
    const what = ids.map((id) => `${this._info.open_names?.[id] || id} (${parts[id].map((part) => names[part] || part).join(", ")})`).join(", ");
    const box = this._note("warn", el("strong", {}, t("Not confirmed yet: {what}", { what })),
      el("p", {}, t(this._openText(backup.safety)), " ", t("The page can look what is really still missing. Nothing is written for that.")),
      el("div", { className: "row", style: "margin-top: 8px" },
        this._button(t("See what is missing"), () => this._go(backup.id), { name: "mdi:magnify" }),
        this._button(t("Do not remind me"), () => this._forgetOpen(backup.id, ids, what), { plain: true, disabled: this._busy })));
    box.dataset.key = `open-${backup.id}`;
    box.style.margin = "4px 0 12px";
    return box;
  }

  /** Only the reminder goes: nothing is written to a device. */
  _forgetOpen(id, devices, what) {
    this._confirm(t("Stop reminding you?"), [what,
      t("Nothing changes on the device. The page only forgets that something was not confirmed. The backup stays.")],
    t("Do not remind me"), () => this._run(async () => {
      await this._ws("open_forget", { backup_id: id, devices });
      await this._refresh();
    }));
  }

  // -- jobs -----------------------------------------------------------------

  _log(job) {
    if (!this._lines.length) return null;
    return this._fold(`log-${job.id}`, t("Log"), el("div", { className: "log", tabIndex: 0 }, ...this._groups()));
  }

  /**
   * The log in sections, e.g. by device. A line at the margin is a heading if
   * indented ones follow, and always if it begins with "== ".
   */
  _groups() {
    const lines = this._lines.filter((line) => line.trim());
    const groups = [];
    lines.forEach((line, index) => {
      const heading = line.startsWith("== ") || !line.startsWith(" ") && lines[index + 1]?.startsWith(" ");
      if (heading) groups.push({ title: line, steps: [] });
      else if (!line.startsWith(" ") || !groups.length) {
        // Belongs to no section: next to lines of the same kind, never below a heading.
        if (!groups.length || groups.at(-1).title) groups.push({ steps: [] });
        groups.at(-1).steps.push(line);
      } else groups.at(-1).steps.push(line);
    });
    // The worst step gives a section its colour.
    const tone = (steps) => {
      const marks = steps.map((line) => splitMark(line)[0]);
      return (MARKS[["✗", "!", "✓"].find((mark) => marks.includes(mark))] || [""])[0];
    };
    // A section in which nothing happened is only shown while it runs.
    return groups.filter(({ steps }, index) => steps.length || index === groups.length - 1).map(({ title, steps }) => el("div", { className: `group ${tone(steps)}` }, title && this._groupTitle(title),
      el("ul", {}, ...steps.map((line) => {
        const [mark, text] = splitMark(line);
        const [tone, name] = MARKS[mark] || ["", "mdi:circle-small"];
        return el("li", { className: tone }, icon(name), el("span", {}, ...this._emphasis(text)));
      }))));
  }

  /** "LED colour: green → red": what it is about and the new value stand out. */
  _emphasis(text) {
    // One of many devices, "[3/35] Lamp (Hall): 3 parts read".
    const [, number, device, state] = text.match(/^\[(\d+\/\d+)\] (.+): (.+)$/s) || [];
    if (number) return [el("strong", {}, device), ` ${state}`, el("span", { className: "muted" }, ` · ${number.replace("/", " / ")}`)];
    const [, topic, rest] = text.match(/^([^:→]{1,40}:) (.+)$/s) || [null, "", text];
    const at = rest.lastIndexOf(" → ") + 3;
    return [topic && el("strong", {}, topic), topic && " ", at > 2 ? rest.slice(0, at) : rest,
      at > 2 && el("strong", { className: "new" }, rest.slice(at))].filter(Boolean);
  }

  /** "[1/3] Lamp (Hall)": the name, and below it the place and the count. */
  _groupTitle(title) {
    if (title.startsWith("== ")) return el("h4", {}, title.slice(3));
    const [, number, name, place] = title.match(/^(\[\d+\/\d+\] )?(.+?)( \(.*\))?$/) || [null, "", title];
    const below = [place?.slice(2, -1), number?.slice(1, -2).replace("/", " / ")].filter(Boolean).join(" · ");
    return el("h4", {}, name, below && el("span", { className: "muted" }, below));
  }

  _jobHead(job, tone, name, text, ...actions) {
    const [running, done, failed] = (job.setup && JOBS[`setup_${job.kind}`]) || JOBS[job.kind] || [job.kind, job.kind, job.kind];
    const title = job.result?.outcome === "incomplete" ? t("Backup incomplete") : t({ running, done, failed }[job.state]);
    const sign = badge(name, tone, true);
    if (this._ended?.id === job.id) {
      sign.classList.add("pop");
      // Drawn anew meanwhile: the sign goes on where it was.
      sign.style.animationDelay = `-${Date.now() - this._ended.at}ms`;
    }
    // Large letters move the buttons below the text instead of across it.
    return el("div", { className: "head", style: "flex-wrap: wrap" }, sign,
      el("div", { className: "tight", style: "min-width: min-content" }, el("h2", {}, title), text && el("p", { className: "muted" }, text)), ...actions);
  }

  /** A sign that the gateway waits for a device to be heard. */
  _listens(name) {
    return el("div", { className: "listens", "aria-hidden": "true" },
      ...[0, -800, -1600].map((ms) => {
        const wave = el("span");
        // Drawn anew meanwhile: the waves go on where they were.
        wave.style.setProperty("--late", `${ms - (Date.now() % 2400)}ms`);
        return wave;
      }), badge(name, "", true));
  }

  /** What moves while a job runs: where the data goes, and how far it is where the log counts. */
  _flow(job) {
    const [, inset, done, all] = this._lines.map((line) => line.match(/^(\s*).*?\[(\d+)\/(\d+)\]/)).findLast(Boolean) || [];
    // A title comes before the work on a device, an indented line after it.
    const share = inset ? Number(done) / Number(all) : (Number(done) - .5) / Number(all);
    // With all of them done, the rest of the job is not counted.
    const known = Number(all) > 0 && share < 1;
    const bar = el("div", { className: "progress" });
    if (known) {
      bar.classList.add("known");
      bar.style.setProperty("--share", `${Math.round(share * 100)}%`);
    }
    const ends = FLOWS[job.kind];
    if (!ends) return [bar];
    const end = ([name, text]) => el("div", { className: "end" }, badge(name, "", true), t(text));
    const way = el("div", { className: "way", "aria-hidden": "true" },
      ...[0, 1, 2].map((n) => el("span", { style: `--n: ${n}` })));
    const flow = el("div", { className: "flow" }, end(ends[0]), way, end(ends[1]));
    // Drawn anew with every line of the log: the dots go on where they were.
    flow.style.setProperty("--phase", `-${Date.now() % FLOW_MS}ms`);
    return [flow, bar, known && el("p", { className: "count" }, t("{done} of {all}", { done, all }))];
  }

  /** Progress and failure look the same for every job. */
  _jobState(job, ...actions) {
    if (job.state === "running") {
      const last = this._lines.findLast((line) => line.trim());
      return [this._jobHead(job, "", "mdi:progress-clock", splitMark(last || "")[1].replace(/^== /, "")), ...this._flow(job), this._log(job)];
    }
    if (job.state === "failed") return [this._jobHead(job, "bad", "mdi:alert-circle", job.error, ...actions), this._log(job)];
    return null;
  }

  /** Whether a restore that has ended did not write everything. */
  _wrong(job) {
    return job.state === "failed" || job.result.missing.length > 0 || job.result.devices.some((device) => device.errors.length) ||
      Boolean(job.result.home?.error || job.result.home?.blocked.length);
  }

  _homeJob() {
    const job = this._job;
    if (!job || job.id === this._closedJob) return null;
    const close = this._iconButton("mdi:close", t("Hide"), () => { this._closedJob = job.id; this._render(); });
    const known = this._info.backups.some((backup) => backup.id === job.backup_id);
    const links = job.kind.startsWith("link_");
    const copy = links || job.kind.startsWith("copy_");
    const view = (known || copy) && this._button(t("View"), () => this._go(job.setup ? SETUP : links ? LINKS : copy ? COPY : job.backup_id));
    let parts = this._jobState(job, view, close);
    if (!parts && job.result.partial) {
      parts = [this._jobHead(job, "warn", "mdi:alert",
        t("The gateway stopped answering. What was read until then is saved. Please back up again later."), close), this._log(job)];
    }
    if (!parts && job.kind === "gateway_create") {
      const { outcome } = job.result;
      parts = [outcome === "incomplete"
        ? this._jobHead(job, "warn", "mdi:alert", t("Something is missing, see the end of the log. The rest is saved."), close)
        : this._jobHead(job, "good", "mdi:check", t(outcome === "note" ? "Successful, with a note. See the end of the log." : "Successful. Everything is there."), close),
      this._log(job)];
    }
    if (!parts && job.kind === "create_all") {
      const { failed, noted, hints } = job.result;
      const say = (text, list) => list.length && t(text, { names: list.join(", ") });
      const wrong = [say("Not backed up: {names}.", failed), say("Something is missing at: {names}.", noted)].filter(Boolean);
      const hint = say("With a note, see the log: {names}.", hints);
      parts = [wrong.length
        ? this._jobHead(job, "warn", "mdi:alert", [...wrong, hint, t("The rest is saved, see the log.")].filter(Boolean).join(" "), close)
        : this._jobHead(job, "good", "mdi:check", hint || null, close), this._log(job)];
    }
    if (!parts && ["gateway_check", "copy_check", "link_check"].includes(job.kind)) {
      const wrong = this._wrong(job);
      if (wrong || job.result.devices.some((device) => device.open?.length)) {
        parts = [this._jobHead(job, "warn", "mdi:alert", t(wrong ? (copy ? "Not everything can be written." : "Not everything can be written back.") : "Not everything could be read."), view, close)];
      }
    }
    if (!parts && ["gateway_restore", "copy_restore", "link_restore"].includes(job.kind)) {
      parts = [this._writtenHead(job, close), job.kind === "link_restore" && !this._wrong(job) && this._note("info", t("Now test it: use the button or sensor once and see whether every device does what it should.")),
        ...this._gatewayResult(job), this._log(job)];
    }
    if (!parts && ["create", "check", "restore"].includes(job.kind)) {
      const { errors = [], manual = [], warnings = [] } = job.result;
      const open = errors.length ? t("Not everything worked.") : manual.length ? t("Something is left for you to do.")
        : warnings.length ? t("Not everything could be saved, see the log.") : null;
      if (open) parts = [this._jobHead(job, "warn", "mdi:alert", open, view, close), this._log(job)];
    }
    parts = parts || [this._jobHead(job, "good", "mdi:check", null, view, close), !known && !copy && this._log(job)];
    parts.push(this._undoHint(job));
    return el("section", { className: "card stack" }, ...parts);
  }

  /** Leads from what was just written to the backup that was made before. */
  _undoHint(job) {
    const id = job.result?.undo_id;
    return this._info.backups.some((backup) => backup.id === id) && el("div", { className: "result undo" },
      el("div", { className: "tight" }, el("h3", {}, t("Not what you wanted?")),
        el("p", { className: "muted" }, t("The state before is saved. The page first shows you what an undo would set back."))),
      this._button(t("Undo"), () => this._undo(id), { name: "mdi:undo" }));
  }

  /** What came of writing to the gateway, in one line. */
  _writtenHead(job, ...actions) {
    const wrong = this._wrong(job);
    const open = job.result.devices.some((device) => device.open?.length);
    const manual = job.result.devices.some((device) => device.manual?.length);
    const fine = !wrong && !open && !manual;
    return this._jobHead(job, fine ? "good" : "warn", fine ? "mdi:check" : "mdi:alert",
      t(wrong ? "Not everything worked." : open ? "Not everything is confirmed yet." : manual ? "Something is left for you to do."
        : "Everything has arrived and was read back."), ...actions);
  }

  // -- one backup -----------------------------------------------------------

  _detail(backup) {
    const job = this._job;
    const own = job && job.id !== this._closedJob && job.backup_id === backup.id ? job : null;
    const again = () => { this._closedJob = job.id; this._render(); };
    const head = el("div", { className: "head about" },
      badge(backup.kind === "ha" ? "mdi:home-assistant" : "mdi:router-wireless"),
      el("div", { className: "tight" }, el("h1", {}, made(backup)),
        el("p", { className: "muted" }, this._summary(backup)), !(backup.encryption && (this._opened || this._details)) && this._checkLine(backup)),
      el("div", { className: "row tools" }, this._iconButton("mdi:download", t("Download"), () => this._download(backup.id)),
        this._iconButton("mdi:delete-outline", t("Delete"), () => this._delete(backup), this._busy)));
    if (backup.error) return [head, this._note("bad", backup.error)];
    const partial = (backup.partial || this._opened?.partial)
      && this._note("warn", t("This backup is incomplete: the gateway stopped answering while it was made. Values that could not be read by radio are the ones the gateway had stored."));
    const otherTime = (this._opened || this._details)?.other_time;
    const renamed = otherTime && (backup.uploaded
      ? this._note("info", t("This backup was made at another time than it was uploaded: {when}.", { when: when(otherTime) }))
      : this._note("warn", t("This backup was really made at another time: {when}. The file was renamed.", { when: when(otherTime) })));
    const other = this._busy && !own && this._note("info", t("Another job is running right now."));
    // The name can say anything; what the page made itself always has the mark in it.
    const undo = Boolean(backup.safety || (this._opened || this._details || own?.result)?.undo);
    const foreign = undo && (backup.uploaded || !backup.safety);
    const rest = backup.kind === "ha" ? this._haDetail(backup, own, again, foreign) : this._gatewayDetail(own, again, undo, foreign);
    // An undo does more than a restore, so say where this one comes from.
    const origin = foreign
      && this._note("warn", t("This file was uploaded. Undo it only if you downloaded it from this page yourself: unlike a restore, an undo also removes links and overwrites what exists."));
    return [head, renamed, partial, origin, other, ...rest];
  }

  _haDetail(backup, job, again, foreign) {
    const connected = this._loaded.length > 0;
    const step = !job || job.kind === "compare" ? 0 : job.kind === "check" ? (job.state === "done" ? 1 : 0) : 2;
    // An encrypted one only tells when it is open: its name can say anything.
    const undo = this._details ? Boolean(this._details.undo) : job?.result?.undo ?? backup.safety;
    const parts = [this._steps([t("Check"), t("View"), t(undo ? "Undo" : "Restore")], step)];
    if (job) {
      parts.push(...(this._jobState(job) || this._haResult(job, undo)), this._undoHint(job));
      if (job.state !== "running") {
        const pending = job.kind === "check" && job.state === "done" && Object.keys(job.result.counts).length > 0;
        parts.push(el("div", { className: "row" },
          pending && this._button(t(undo ? "Undo" : "Restore"), () => this._restore(job),
            { primary: true, disabled: this._busy || !connected, name: undo ? "mdi:undo" : "mdi:backup-restore" }),
          this._button(t("Close"), again, { plain: pending })));
      }
    } else if (backup.encryption && !this._password) {
      return [this._openCard(undo && !foreign && t("The page made this backup right before a restore. Undo sets back what the restore changed. The check first shows you what that is."))];
    } else {
      const start = (command, data) => () => this._run(() => this._ws(command,
        { backup_id: backup.id, ...this._withPassword(backup), ...data }));
      parts.push(
        el("p", {}, t(undo ? foreign ? "Undo sets back what a restore changed. The check first shows you what that is."
          : "The page made this backup right before a restore. Undo sets back what the restore changed. The check first shows you what that is."
          : "The check first shows you what would change. Nothing happens yet.")),
        undo ? this._note("info", t("What the restore created is not deleted. What it changed is set back, also if you changed it again since.")) : this._switch(t("Overwrite what exists"), t("Off: existing automations, helpers and dashboards keep their content. Names, areas and labels always come back."), this._overwrite,
          (checked) => { this._overwrite = checked; }, this._busy),
        !connected && this._note("warn", t("Only possible once the gateway is connected again.")),
        el("div", { className: "row" },
          this._button(t("Check"), () => start("restore", { apply: false, overwrite: undo || this._overwrite })(),
            { primary: true, disabled: this._busy || !connected, name: "mdi:magnify" }),
          !undo && this._button(t("Compare only"), start("compare", {}), { disabled: this._busy || !connected, name: "mdi:compare" })));
    }
    const contents = Object.entries(this._contents || {}).filter(([, items]) => items.length);
    return [
      el("section", { className: "card stack" }, el("h2", {}, t(undo ? "Undo" : "Bring back")), ...parts),
      contents.length > 0 && el("section", { className: "card" }, el("h2", {}, t("What is in it")),
        ...contents.map(([title, items]) => this._fold(`in-${title}`, `${title} (${items.length})`,
          el("ul", {}, ...items.map((item) => el("li", {}, item)))))),
    ];
  }

  _haResult(job, undo = false) {
    if (job.kind === "compare") {
      const sections = Object.entries(job.result.sections);
      if (!sections.length) return [this._note("good", t("No differences from the backup.")), this._log(job)];
      const marks = { "+": t("new"), "-": t("missing"), "~": t("changed") };
      return [
        el("p", {}, t("This is different since the backup:")),
        el("div", {}, ...sections.map(([title, lines]) => this._fold(`diff-${title}`, `${title} (${lines.length})`,
          el("ul", { className: "lines" }, ...lines.map((line) => {
            const mark = marks[line.trimStart()[0]];
            return el("li", {}, mark && el("b", { style: "min-width: 64px; text-align: left" }, mark),
              el("span", {}, mark ? line.trimStart().slice(1).trim() : line));
          }))))),
        this._log(job)];
    }
    const { counts, manual, errors, actions = [], references = [], stays = [], whole, log_cut: logCut } = job.result;
    const kinds = Object.entries(counts);
    const check = job.kind === "check";
    return [
      logCut && this._note("warn", t("The log is too long to show every step. What is missing there is only counted here.")),
      whole && this._note("warn", t("The restore did not finish. Undo therefore sets back everything that is different now, also what you changed yourself since.")),
      errors.length > 0 && this._note("bad", `${count(errors.length, "error", "errors")}:`,
        el("ul", {}, ...errors.map((line) => el("li", {}, line)))),
      kinds.length ? el("p", {}, check ? t("This would change:") : t("This was changed:"))
        // What is left to do by hand means Home Assistant does not match the backup yet.
        : manual.length ? el("p", {}, check ? t("There is nothing to change automatically.") : t("No change was confirmed."))
        : !errors.length && this._note("good", undo ? t("There is nothing to undo.") : job.result.overwrite ? t("There is nothing to change. “Compare only” shows the details.")
          : t("Nothing is missing. What exists stays as it is, even if it differs. “Compare only” shows the differences.")),
      kinds.length > 0 && el("ul", { className: "lines" },
        ...kinds.map(([kind, number]) => el("li", {}, el("b", {}, String(number)), el("span", {}, kind)))),
      actions.length > 0 && this._note("warn", el("strong", {},
        check ? t("What would come back runs:") : t("What came back runs:")),
        el("ul", { style: "padding-left: 18px" }, ...actions.map((line) => el("li", {}, line)))),
      references.length > 0 && this._note("warn", el("strong", {},
        check ? t("What exists would then point to other devices:") : t("What exists now points to other devices:")),
        el("ul", { style: "padding-left: 18px" }, ...references.map((line) => el("li", {}, line)))),
      manual.length > 0 && this._note("warn", el("strong", {}, t("You do this yourself:")),
        el("ul", { style: "padding-left: 18px" }, ...manual.map((line) => el("li", {}, line)))),
      stays.length > 0 && this._note("info", el("strong", {}, t("This was added since and stays. Delete it by hand if you do not need it:")),
        el("ul", { style: "padding-left: 18px" }, ...stays.map((line) => el("li", {}, line)))),
      this._log(job)];
  }

  _gatewayDetail(job, again, undo, foreign) {
    const replace = Boolean(job?.result?.replace);
    const step = !job ? 0 : job.kind === "gateway_check" ? 1 : 2;
    const steps = this._steps(undo ? [t("Open"), t("Check"), t("Undo")] : [t("Select"), t("Check"), t(replace ? "Replace" : "Write back")], step);
    const title = t(undo ? "Undo" : replace ? "Replace an actuator" : "Bring back devices");
    if (job && job.kind !== "gateway_create") {
      const parts = this._jobState(job) || [
        job.kind === "gateway_restore" && this._writtenHead(job), ...this._gatewayResult(job, undo), this._undoHint(job), this._log(job)];
      if (job.state !== "running") {
        const gateway = this._info.gateways.find((g) => g.entry_id === job.result?.entry_id);
        const pending = job.kind === "gateway_check" && job.state === "done" &&
          (job.result.devices.some((device) => device.changes.length) || job.result.home?.kept.length > 0);
        if (pending && gateway && !gateway.writes_allowed) {
          parts.push(this._accessNote());
        }
        if (pending) parts.unshift(el("p", {}, t(undo ? "Nothing is written yet. Look at the values below, then press “Undo”."
          : replace ? "Nothing is written yet. Look at the values below, then press “Replace”."
            : "Nothing is written yet. Look at the values below, then press “Write back”.")));
        parts.push(el("div", { className: "row" },
          pending && this._button(t(undo ? "Undo" : replace ? "Replace" : "Write back"), () => this._gatewayRestore(job), { primary: true, name: undo ? "mdi:undo" : replace ? "mdi:swap-horizontal" : "mdi:upload-network",
            disabled: this._busy || !gateway || !gateway.loaded || !gateway.writes_allowed }),
          this._button(t("Close"), again, { plain: pending })));
      }
      return [el("section", { className: "card stack" }, el("h2", {}, title), steps, ...parts)];
    }
    if (!this._opened) {
      return [this._openCard(
        undo && !foreign && t("The page made this backup right before it wrote to the gateway. It holds only the devices that were written to."),
        this._backup?.encryption === "password" && el("p", { className: "muted" }, t(undo
          ? "The password is that of the backup you wrote back."
          : "This backup has a password of its own: the one you typed when you made it.")))];
    }
    return this._opened.undo ? this._undoDevices(steps, title) : this._devices(steps);
  }

  _openCard(text, hint) {
    return el("section", { className: "card stack" }, el("h2", {}, t("Open backup")),
      text && el("p", {}, text), hint,
      el("div", { className: "row" }, el("div", { className: "field" }, this._openField),
        this._button(t(this._opening ? "Opening …" : "Open"), () => this._open(), { primary: true, disabled: this._opening, name: "mdi:lock-open-variant" })));
  }

  /** All devices that were written to: an undo needs no choice. */
  _undoDevices(steps, title) {
    const { devices } = this._opened;
    const missing = this._missing();
    this._rows = null;
    return [
      this._openDevices(missing),
      el("section", { className: "card stack" }, el("h2", {}, title), steps,
        this._opened.signed && el("p", { className: "muted" }, t("Genuine: signed by your Home Assistant and unchanged.")),
        el("p", {}, t("Name, settings and links are set back, but only what the page wrote. Links it added are removed again. The check first shows you what would change and what you have to do yourself.")),
        el("ul", { style: "padding-left: 20px" }, ...devices.map((device) => el("li", {}, placed(device)))),
        this._opened.home && el("p", {}, t("In Home Assistant the old device gets its entities back.")),
        ...missing.map((device) => this._note("warn", t("{name} is missing on the gateway. Learn the device in first.", { name: placed(device) }))),
        !this._target && !this._comparing && this._note("warn", t("No comparison: the gateway of this backup is not set up here, so the page cannot tell which devices are missing.")),
        ...this._compareState(),
        el("div", {}, this._button(t("Check"), () => this._checkDevices(devices.map((device) => device.id)),
          { primary: true, disabled: this._busy || !this._target, name: "mdi:magnify" }))),
    ];
  }

  /** Why nothing is said about missing devices; empty once it is compared. */
  _compareState() {
    if (this._compared) return [];
    if (this._comparing) return [el("p", { className: "muted" }, t("Comparing …"))];
    if (!this._target) return [];
    return [this._note("warn", t("The gateway is not answering right now. Check its power and network.")),
      el("div", {}, this._button(t("Refresh"), () => this._compareAgain(),
        { disabled: this._busy, name: "mdi:refresh" }))];
  }

  _devices(steps) {
    const { devices, summary } = this._opened;
    const missing = this._missing();
    this._chosenText = el("span", {});
    this._checkButton = this._button(t("Check"), () => this._checkDevices([...this._chosen]),
    { primary: true, name: "mdi:magnify" });
    this._rows = [...missing, ...devices.filter((device) => !missing.includes(device))]
      .map((device) => this._device(device, missing.includes(device)));
    // Who came here to replace a device finds that first.
    const replace = devices.some((device) => device.actuator) && el("section", { className: "card" },
        el("div", { className: "head", style: "flex-wrap: wrap" }, badge("mdi:swap-horizontal"),
          el("div", { className: "tight", style: "flex: 1 1 200px" }, el("h2", {}, t("Replace an actuator")),
            el("p", { className: "muted" }, t("For a broken actuator with a new one in its place: transfers name, settings and links, and in Home Assistant the entity IDs."))),
          this._button(t("Choose"), () => this._replaceDialog(), { disabled: this._busy || !this._target })));
    return [
      this._replaceWanted && replace,
      missing.length > 0 && el("section", { className: "card stack" },
        el("div", { className: "head" }, badge("mdi:access-point-plus", "warn"),
          el("div", { className: "tight" },
            el("h2", {}, missing.length === 1 ? t("{name} is missing on the gateway", { name: placed(missing[0]) })
              : t("{number} devices are missing on the gateway", { number: missing.length })),
            el("p", { className: "muted" }, t("Learn in again first: at the gateway in Home Assistant press “Start learn mode”, then press the learn button on the device.")))),
        el("div", {}, this._button(t("It is learned in"), () => this._compareAgain(),
          { disabled: this._busy, name: "mdi:refresh" }))),
      this._openDevices(missing),
      el("section", { className: "card" }, el("div", { className: "head", style: "flex-wrap: wrap" }, badge("mdi:printer"),
        el("div", { className: "tight", style: "flex: 1 1 200px" }, el("h2", {}, t("Emergency sheet")),
          el("p", { className: "muted" }, t("All actuators by room and what to do after a total failure, to print or save as PDF. Without keys and passwords."))),
        el("div", { className: "row" },
          this._button(t("Device list (CSV)"), (event) => this._deviceList(event.currentTarget), { plain: true, name: "mdi:download" }),
          this._button(t("Show"), (event) => this._emergencySheet(event.currentTarget, this._selected, this._password))))),
      !this._replaceWanted && replace,
      el("section", { className: "card stack" }, el("h2", {}, t("Bring back devices")), steps,
        el("p", {}, t("Select the devices to bring back, then press “Check”. That only compares, nothing is written yet.")),
        this._opened.signed && el("p", { className: "muted" }, t("Genuine: signed by your Home Assistant and unchanged.")),
        !this._target && !this._comparing && this._note("warn",
          el("p", {}, t("No comparison: the gateway of this backup is not set up here, so the page cannot tell which devices are missing.")),
          this._loaded.length > 0 && el("p", {}, t("To compare with another gateway and write back to it, choose it below."))),
        ...this._compareState(),
        this._gatewaySelect(this._target, (value) => this._compareWith(value), this._target !== this._opened.source),
        devices.length > 8 && this._search,
        el("div", { className: "list" }, ...this._rows),
        this._fold("summary", t("More about this backup"), el("ul", {}, ...summary.map((line) => el("li", {}, line))))),
      el("div", { className: "foot" }, this._chosenText, this._checkButton),
    ];
  }

  /** Kept out of Home Assistant's storage: it only exists while the dialog is open. */
  _emergencySheet(button, id, password) {
    const place = this._selected;
    button.disabled = true;
    return this._run(async () => {
      const file = new URL(`opus-emergency-sheet.js${new URL(import.meta.url).search}`, import.meta.url);
      const [{ sheetFrame, printSheet }, sheet] = await Promise.all([import(file.href),
        this._ws("gateway_sheet", { backup_id: id, password })]).finally(() => { button.disabled = false; });
      // Closed meanwhile, or another dialog was opened.
      if (this._selected !== place || (place === id && !this._opened) || this._dialog.open) return;
      const frame = sheetFrame(sheet);
      this._show(t("Emergency sheet"), [frame,
        el("p", { className: "muted" }, t("If printing does nothing, open this page in the browser of a computer."))],
      this._button(t("Close"), () => this._dialog.close(), { plain: true }),
      this._button(t("Print or save as PDF"), () => printSheet(frame), { primary: true, name: "mdi:printer" }));
    });
  }

  /** The file is made for this download and not stored in Home Assistant. */
  _deviceList(button) {
    const id = this._selected;
    button.disabled = true;
    return this._run(async () => {
      const file = await this._ws("gateway_csv", { backup_id: id, password: this._password })
        .finally(() => { button.disabled = false; });
      if (this._selected !== id || !this._opened) return;
      const href = URL.createObjectURL(new Blob([file.content], { type: "text/csv;charset=utf-8" }));
      const link = el("a", { href, download: file.name });
      this.shadowRoot.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(href), 60000);
    });
  }

  _replaceDialog() {
    const id = this._selected;
    return this._run(async () => {
      const file = new URL(`opus-backup-replace.js${new URL(import.meta.url).search}`, import.meta.url);
      const { GERMAN: texts, replaceDialog } = await import(file.href);
      Object.assign(GERMAN, texts);
      // Closed meanwhile, or another dialog was opened.
      if (this._selected !== id || !this._opened || this._dialog.open) return;
      replaceDialog(this, { el, t, placed });
    });
  }

  _checkDevices(devices) {
    return this._run(() => this._ws("gateway_check", {
      backup_id: this._selected, entry_id: this._target, password: this._password, devices }));
  }

  /** What has not arrived yet when these devices were brought back. */
  _openDevices(missing) {
    const has = (list, id) => list.some((gateway) => gateway.entry_id === id);
    const names = { name: "Name", settings: t("Settings"), links: t("links") };
    // By gateway. One that is gone stands for the same one, added again.
    const open = Object.entries(this._info.open?.[this._selected] || {});
    const devices = this._opened.devices.map((device) => {
      const own = open.filter(([, parts]) => parts[device.id]);
      return { device, parts: Object.keys(names).filter((part) => own.some(([, parts]) => parts[device.id].includes(part))),
        here: this._target && !missing.includes(device) && own.some(([id]) => id === this._target || !has(this._info.gateways, id)) };
    }).filter(({ parts }) => parts.length);
    const here = devices.filter((entry) => entry.here).map(({ device }) => device.id);
    return devices.length > 0 && el("section", { className: "card stack" },
      el("div", { className: "head" }, badge("mdi:progress-wrench", "warn"),
        el("div", { className: "tight" }, el("h2", {}, t("Not confirmed yet")),
          el("p", { className: "muted" }, t(this._openText(this._opened.undo)), " ", t("The page can look what is really still missing. Nothing is written for that.")))),
      el("div", { className: "list" }, ...devices.map(({ device, parts }) => el("div", { className: "head" },
        el("div", { className: "tight" }, el("span", {}, placed(device)),
          el("span", { className: "muted" }, parts.map((part) => names[part]).join(", "))),
        this._iconButton("mdi:close", t("Do not remind me again: {name}", { name: placed(device) }), () => this._run(async () => {
          await this._ws("open_forget", { backup_id: this._selected, devices: [device.id] });
          await this._refresh();
        }), this._busy)))),
      here.length > 0 && el("div", {}, this._button(t("See what is missing"), () => this._checkDevices(here),
        { disabled: this._busy, name: "mdi:magnify" })));
  }

  _device(device, missing) {
    const mark = el("input", { type: "checkbox", checked: this._chosen.has(device.id),
      disabled: missing || this._busy || !this._target, onchange: () => {
        if (mark.checked) this._chosen.add(device.id);
        else this._chosen.delete(device.id);
        this._filter();
      } });
    mark.setAttribute("aria-label", t("Select {name}", { name: placed(device) }));
    // Links are wireless buttons and sensors. The rocker on the device itself is
    // part of its settings, so "0" would only confuse.
    // Name and room as saved come first: they are what is set again by hand.
    const here = [device.ha_name !== device.name && device.ha_name, device.ha_area !== device.location && device.ha_area].filter(Boolean);
    const facts = [device.location, here.length > 0 && t("in Home Assistant: {name}", { name: here.join(", ") }),
      device.parameters > 0 && count(device.parameters, "setting", "settings"),
      device.links > 0 && count(device.links, "wireless button or sensor", "wireless buttons or sensors"), device.id];
    const row = el("label", { className: `device${missing ? " missing" : ""}` }, mark,
      el("span", { className: "tight" }, el("span", {}, device.name || device.id),
        el("span", { className: "muted" }, facts.filter(Boolean).join(" · "))),
      missing && el("span", { className: "tag" }, t("missing")));
    const box = el("div", {}, row, ...device.notes.map((note) => el("p", { className: "muted" }, note)), this._values(device));
    box.dataset.text = [device.name, device.location, ...here, device.id].filter(Boolean).join(" ").toLowerCase();
    return box;
  }

  /** What was saved, for everything that has to be set by hand. */
  _values(device) {
    const { settings, inbound, outbound } = device.values;
    const lists = [[t("Settings"), settings], [t("Wireless buttons and sensors"), inbound], [t("Reports to"), outbound]]
      .filter(([, lines]) => lines.length);
    return lists.length > 0 && this._fold(`values-${device.id}`, t("Saved values"), ...lists.map(([title, lines]) =>
      el("div", { className: "tight" }, el("h3", {}, title), el("ul", {}, ...lines.map((line) => el("li", {}, line))))));
  }

  /** Apply the search and the number of chosen devices without rendering. */
  _filter() {
    if (!this._opened || !this._rows) return;
    const text = this._search.value.trim().toLowerCase();
    for (const row of this._rows) row.hidden = !row.dataset.text.includes(text);
    this._chosenText.textContent = this._chosen.size
      ? t("{devices} selected", { devices: count(this._chosen.size, "device", "devices") }) : t("Select a device first");
    this._checkButton.disabled = this._busy || !this._target || !this._chosen.size;
  }

  _gatewayResult(job, undo = false, same = t("Already matches the backup."),
    openHint = t("What could not be read is not written. If the device was only out of radio reach, that can change within hours. The page remembers it: check again later.")) {
    const { devices, missing, replace, home } = job.result;
    const check = job.kind.endsWith("_check");
    const list = (title, lines) => lines.length > 0 && el("div", { className: "tight" },
      el("p", { className: "muted" }, title), el("ul", { style: "padding-left: 20px" }, ...lines.map((line) => el("li", {}, line))));
    const open = devices.filter((device) => device.open?.length);
    return [
      replace && el("div", { className: "tight" }, el("p", {}, t("Old device: {name}", { name: replace.old })),
        el("p", {}, t("Replacement: {name}", { name: replace.new }))),
      ...(replace?.notes || []).map((note) => this._note("warn", note)),
      ...missing.map((name) => this._note("warn", t("{name} is missing on the gateway. Learn the device in first.", { name }))),
      ...devices.map((device) => this._deviceResult(device, check, undo ? t("There is nothing to undo.") : same)),
      home && this._homeResult(home, list, undo),
      !check && !replace && job.kind === "gateway_restore" && this._info.open?.[job.backup_id] && devices.some((device) => device.errors.length) && this._note("info",
        t("What has not arrived is remembered with this backup under “Not confirmed yet”, also after a restart. You can check and write it again there.")),
      open.some((device) => !device.wrong_code) && this._note("info", replace ? t("What could not be read is not written. Replace the same devices again later: only what is missing is written then.")
        : openHint),
      ...open.filter((device) => device.wrong_code).map((device) =>
        this._note("warn", t("What could not be read is not written. The gateway lists a wrong secure code for {name}, so waiting will probably not help.", { name: device.title || device.name }))),
      replace && !check && (devices.some((device) => device.changes.length) || home?.moved) &&
        this._note("info", t("Make a new gateway backup now: this one still holds the old device.")),
    ].filter(Boolean);
  }

  /** What goes from one device to the other in Home Assistant. */
  _homeResult(home, list, undo) {
    const { kept, dropped, manual, blocked, error, done } = home;
    // Often twenty or more for each device.
    const fold = (key, title, lines) => lines.length > 0 && this._fold(key, t(title, { count: lines.length }),
      el("ul", { style: "padding-left: 20px" }, ...lines.map((line) => el("li", {}, line))));
    // Everything has stayed as it was.
    const failed = home.moved === false;
    if (!kept.length && !blocked.length && !done) return null;
    return el("div", { className: "tight" },
      el("h3", {}, t(undo ? "Home Assistant: the old device gets its entities back" : "Home Assistant: the replacement goes on with the entities of the old device")),
      !failed && fold("home-kept", "{count} entity IDs stay as they are, with name, area, history and automations", kept),
      !failed && fold("home-dropped", "{count} entities made for the other device in the meantime go", dropped),
      !failed && list(t("You do this yourself:"), manual),
      list(t("Not taken over yet:"), blocked),
      error && this._note("bad", error),
      done && this._note("good", t("The entities were already taken over.")));
  }

  /** One device of a check or of what was written, with the state it is in. */
  _deviceResult(device, check, same) {
    const { changes, manual, errors, open = [], values = [], notes = [] } = device;
    const [tone, state] = errors.length ? ["bad", check ? "Not possible" : "Not everything worked"]
      : open.length ? ["warn", "Not confirmed yet"]
      : changes.length ? (check ? ["", "Ready"] : ["good", "Confirmed"])
      : manual.length ? ["warn", "By hand"] : ["good", "Matches"];
    const row = (line) => {
      const value = values.find((entry) => entry.text === line);
      if (!value) return el("li", {}, line);
      return el("li", { className: "value" }, el("span", { className: "muted" }, value.name),
        el("span", {}, el("span", { className: "muted" }, value.before), " → ", el("strong", {}, value.after),
          value.note && el("span", { className: "muted" }, ` ${value.note}`)));
    };
    const list = (title, lines) => lines.length > 0 && el("div", { className: "tight" },
      el("p", { className: "muted" }, title), el("ul", { className: "values" }, ...lines.map(row)));
    return el("div", { className: "result" },
      el("div", { className: "head" },
        el("div", { className: "tight" }, el("h3", {}, device.title || device.name),
          device.place && el("p", { className: "muted" }, device.place)),
        el("span", { className: `tag ${tone || "info"}` }, t(state))),
      list(check ? t("This would be written:") : t("Written and read back:"), changes),
      check && notes.length > 0 && this._note("warn", ...notes.map((line) => el("p", {}, line))),
      list(t("Not written, because it could not be read:"), open),
      list(t("You do this yourself:"), manual),
      errors.length > 0 && this._note("bad", ...errors.map((line) => el("p", {}, line))),
      check && notes.length > 0 && this._note("warn", ...notes.map((line) => el("p", {}, line))),
      !errors.length && !changes.length && !manual.length && !open.length &&
        el("p", { className: "muted" }, same));
  }
}

if (!customElements.get("opus-backup-panel")) {
  customElements.define("opus-backup-panel", OpusBackupPanel);
}
