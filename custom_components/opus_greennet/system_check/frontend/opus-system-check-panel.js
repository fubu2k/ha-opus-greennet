/**
 * Devices tab of the page of the Opus GreenNet integration: every device by
 * room with the result of the system check, what can be done with it, and the
 * reception of all devices. It only reads; a note about a device and what the
 * user calls fine are kept in Home Assistant.
 *
 * Plain custom element without build step or external code. Everything that
 * comes from the gateway is set as text, never as HTML.
 */

const COMMAND = "opus_greennet/system_check";
const COMMAND_TELEGRAMS = `${COMMAND}/telegrams`;
const COMMAND_NOTE = `${COMMAND}/note`;
const COMMAND_RECEPTION = `${COMMAND}/reception`;
const COMMAND_ACCEPT = `${COMMAND}/accept`;
const COMMAND_FIND = "opus_greennet/system_check/find";
const NOTE_LENGTH = 500;
const TITLE = "Opus GreenNet Bridge";
const RETRIES = 40;
const RETRY_MS = 3000;

/** Texts of the page. Findings are [what stands out, what to do]. */
const TEXTS = {
  en: {
    intro: "All devices of the gateway and how they are doing. No radio telegram is sent and nothing is changed.",
    view: { label: "View", list: "List", reception: "Reception", plan: "Floor plan" },
    add_device: "Set up a new device",
    by_kind: "Device type", more: "More about this device",
    no_room: "No room yet",
    days: { title: "Reception over the last days", loading: "Loading …",
      no_answer: "The last days could not be loaded. Close this part and open it again to retry." },
    reception_failed: "The reception could not be loaded. Reload the page to try again.",
    kinds: { light: "Lights", switch: "Switching actuators", cover: "Blinds", climate: "Heating",
      button: "Wall switches", sensor: "Sensors", motion: "Motion detectors", unknown: "Other" },
    live: { disabled: "Disabled in Home Assistant", on: "On", off: "Off", some: "{on} of {all} on", level: "On · {percent} %", open: "Open", closed: "Closed",
      position: "{percent} % open", opening: "Opening", closing: "Closing", tilted: "Tilted", smoke: "Smoke detected!", leak: "Water detected!", wind: "Strong wind!",
      motion: "Movement detected", still: "No movement", siren: "Alarm!", quiet: "No alarm", draws: "{value} now", warm: "Heating" },
    // Named more exactly than by the kind of its entities; the same words as on the floor plan.
    symbols: { siren: "Alarm system or siren", valve: "Radiator thermostat", heating: "Heating control", panel: "Room thermostat", smoke: "Smoke or heat detector",
      temperature: "Temperature and humidity sensor", plug: "Plug-in socket", timer: "Time switch", wind: "Wind sensor", clamp: "Current clamp",
      contact: "Window or door contact", handle: "Window handle", leak: "Water detector", input: "Module for contacts", meter: "Consumption meter",
      multisensor: "Sensor for several values", control: "Control unit in the distribution board" },
    kind: { light: "Light", switch: "Switching actuator for a lamp or socket", cover: "Blind or shutter", climate: "Heating",
      button: "Wall switch", sensor: "Sensor", motion: "Motion detector", unknown: "Device" },
    actions: { label: "What you can do", copy: "Copy settings", replace: "Replace", links: "Who controls this device?",
      blinds: "Calibrate", find: "Find (switches briefly)" },
    // Each result says whether something was switched.
    finding: { hint: "Tap the device you are looking for. Home Assistant asks once more before it switches it briefly.", all: "Show all devices",
      ask: "Switch “{name}” briefly?", text: "It switches over for about two seconds and then back.",
      careful: "Check first what is connected: a siren would sound, and a freezer or server may not tolerate it. Automations can react to it.",
      go: "Switch briefly", go_output: "Switch {output}", output: "Output {channel}", cancel: "Cancel", close: "Close", again: "Once more",
      exclude: "Never switch this device briefly", none: "This device is locked or kept out of the search. It is not switched.",
      running: "Switching. Look or listen …",
      cut_off: "The connection was lost. Look at the device to see whether it is as before.",
      result: {
        found: "Done. The device is as it was before.",
        find_unsupported: "This device cannot be searched any more. Nothing was switched.",
        find_locked: "The device is locked. Nothing was switched.",
        find_excluded: "The device is kept out of the search. Nothing was switched.",
        find_busy: "The last search has only just ended. Wait a few seconds. Nothing was switched.",
        find_unavailable: "The gateway cannot be reached. Nothing was switched.",
        find_notice_open: "An earlier search left a notice under Settings > System > Repairs. Check the device and close the notice first. Nothing was switched.",
        find_state_unknown: "The device did not say whether it is on or off. Nothing was switched.",
        find_state_changed: "Somebody is using the device right now. Nothing was switched. Try again.",
        find_not_sent: "The radio is busy. Nothing was switched. Try again in a moment.",
        find_refused: "The gateway refused the command. Nothing was switched.",
        find_unconfirmed: "The device did not confirm the switching, perhaps it did not react. It is as it was before.",
        find_running: "The device has not confirmed yet that it is as before. Home Assistant keeps trying for a moment.",
        find_superseded: "Home Assistant sent this device another command meanwhile. That one counts.",
        find_changed: "Somebody changed the brightness meanwhile. It stays like that.",
        find_not_restored: "The device did not confirm that it is as before. Look at it; the notice under Settings > System > Repairs says how it was.",
      } },
    again: "Check again",
    checking: "Checking …",
    checked: "Checked {when}",
    failed: "The check did not work. Please try again.",
    no_gateway: "No gateway is set up.",
    reasons: {
      starting: "Home Assistant is still connecting to this gateway …",
      unavailable: "This gateway does not answer at the moment. Check its power and network, then check again.",
      login: "Home Assistant cannot sign in to this gateway. Open Settings > Devices & services and sign in again.",
      setup_failed: "Home Assistant could not set up this gateway. Open Settings > Devices & services to see why.",
      failed: "The check of this gateway did not work. The Home Assistant log says why.",
      empty: "The gateway sent an empty device list. If it was just restarted, check again in a few minutes.",
    },
    no_devices: "The gateway has no devices yet.",
    search: "Search for a device or room",
    no_match: "No device matches.",
    all: "All",
    problems: "Problems",
    status: { problem: "Problem", attention: "Worth a look", unknown: "Too little data", ok: "All right" },
    all_good: "Nothing stands out.",
    accept: {
      button: "Fine for me", undo: "Do not tick off any more", done: "Ticked off as fine", filter: "Ticked off",
      hint: "It then no longer counts as standing out, and comes back when something changes there.",
      not_saved: "This could not be saved. Please try again.",
    },
    unknown_text: "The gateway has no data on this device yet. That is not a fault.",
    ok_text: "Nothing stands out.",
    unknown: {
      label: "Not known yet, not rated: {list}",
      reception: "reception", contact: "last contact", gateway_link: "link to the gateway",
      links: "links", times: "settings",
    },
    usage: {
      title: "Operating hours and switching", on: "Switched on", switched: "Switching cycles",
      motor: "Motor ran for", runs: "Runs", output: "Output {channel}", short: "less than a minute",
      since: "Counted since {when}, not since the device was installed.",
      cycle: "One cycle is on and off again.", motor_hint: "The time is approximate.",
      gaps: "Time without a connection to the gateway is missing.",
      nothing: "Nothing was counted yet. It starts with the next report of the device.",
    },
    details: "Data and age",
    way: { last: "{dbm} dBm at last", direct: "{dbm} dBm directly", repeater: "{dbm} dBm through a repeater" },
    device_id: "Device ID", gateway_name: "Name in the gateway", contact: "Last contact", dbm: "Reception",
    settings: "Settings read", links: "Links", links_age: "The gateway does not say how old they are",
    not_known: "not known",
    rare: "Sensors, wall switches and battery devices often report rarely. That is normal and is not rated.",
    open: "Open in Home Assistant",
    note: {
      label: "Note", add: "Add a note", edit: "Change note", save: "Save", cancel: "Cancel",
      hint: "For example “socket behind the cupboard”. The note stays in Home Assistant and is also on the emergency sheet and in the device list (CSV). Do not write a password here.",
      not_saved: "The note could not be saved. Please try again.",
    },
    log: {
      title: "Radio log",
      loading: "Reading …",
      no_answer: "The gateway did not give the radio log. Please try again.",
      again: "Read again",
      nothing: "No telegram since the last restart of the gateway.",
      since: "Since {when}. The log starts again with every restart of the gateway, usually at night.",
      newest: "Shows the newest {shown} of {total} telegrams.",
      hide: "Hide status queries",
      only_queries: "There are only status queries.",
      ways: { 0: "Direct", 1: "Through one repeater", 2: "Through two repeaters", null: "Way not known" },
      way: "{count} received, median {median} dBm, weakest {weakest} dBm",
      sent: "Sent by the gateway", received: "Received",
      output: "Output {channel}: {text}",
      pressed: "Button {button} pressed", released: "Button {button} released", several: "Several buttons",
      moving: "Blind is moving", dimming: "Is dimming", slats: "Slats not known", stop: "Stop", query: "Status queried", no_text: "No readable content",
      functions: { "switch:on": "On", "switch:off": "Off", dimValue: "Brightness {value} %",
        position: "Blind {value} % closed", angle: "Slats {value} %", temperature: "Temperature {value} {unit}",
        humidity: "Humidity {value} {unit}", "lockingMode:block": "Blocked", "lockingMode:unblock": "Not blocked",
        "lockingMode:alarm": "Blocked by an alarm", "repositioning:direct": "Without a reference run",
        "repositioning:firstUp": "Reference run to the top first",
        "repositioning:firstDown": "Reference run to the bottom first" },
      unchanged: "No change",
      session: { succeeded: "Settings or links read or written by radio: succeeded",
        failed: "Settings or links read or written by radio: failed",
        aborted: "Settings or links read or written by radio: aborted",
        unknown: "Settings or links read or written by radio" },
    },
    ago: "{time} ({ago})",
    findings: {
      not_listed: ["The gateway no longer knows this device.",
        "Learn it in again at the gateway. If you no longer need it, delete it in Home Assistant."],
      not_added: ["Home Assistant has not added this device yet.",
        "That happens by itself within about 30 minutes."],
      reception_unusable: ["The reception is too weak ({dbm} dBm).",
        "Move the gateway closer or put a repeater in between."],
      reception_weak: ["The reception is weak ({dbm} dBm).",
        "If commands get lost, put a repeater in between or move the gateway closer."],
      reception_by_repeater: ["Weak on its own ({dbm} dBm), but good through a repeater ({repeater_dbm} dBm).",
        "There is nothing to do. Do not unplug or move the repeater."],
      silent: ["Nothing was heard from this device for {days} days.",
        "Switch it once by hand. If the last contact stays old, check its power supply and the reception."],
      gateway_link_missing: ["The link to the gateway is missing in the device.",
        "Check whether Home Assistant follows when you switch it by hand. If not, learn the device in again at the gateway."],
      link_deleted: ["It is still linked to a deleted device (ID ends in {id_end}).",
        "Remove this link with the OPUS ConfigTool if you no longer need it."],
      link_unknown: ["It is linked to a device the gateway does not know (ID ends in {id_end}).",
        "If this is a wall switch you use, all is well. Otherwise remove the link with the OPUS ConfigTool."],
      holding_time_shorter_than_travel_time: [
        "The maximum holding time ({larger} s) is shorter than the travel time ({smaller} s). The blind can stop too early.",
        "Set the maximum holding time to at least the travel time."],
      travel_time_shorter_than_rotation_time: [
        "The travel time ({larger} s) is shorter than the rotation time of the slats ({smaller} s).",
        "Measure both times again and correct the wrong one."],
      cleaning_time_shorter_than_run_on_time: [
        "The timer duration for a long press ({larger} s) is shorter than the normal one ({smaller} s).",
        "Set the duration for a long press to at least the normal one."],
      switch_off_warning_longer_than_run_on_time: [
        "The switch-off warning ({smaller} s) is longer than the timer duration ({larger} s).",
        "Shorten the warning or set a longer timer duration."],
      upper_limit_below_lower_limit: [
        "The upper dimming limit ({larger} %) is below the lower one ({smaller} %).",
        "Set the upper limit above the lower one."],
      battery_low: ["The device reports a low battery.", "Replace the battery."],
      device_fault: ["The device reports a fault.",
        "Open the device in Home Assistant to see which one, and check it on site."],
      device_notice: ["The device reports something unusual, for example a power failure.",
        "Open the device in Home Assistant to see what it is."],
    },
  },
  de: {
    intro: "Alle Geräte des Gateways und wie es ihnen geht. Es wird nichts gefunkt und nichts geändert.",
    view: { label: "Ansicht", list: "Liste", reception: "Empfang", plan: "Grundriss" },
    add_device: "Neues Gerät einrichten",
    by_kind: "Gerätetyp", more: "Mehr zu diesem Gerät",
    no_room: "Noch ohne Raum",
    days: { title: "Empfang der letzten Tage", loading: "Lade …",
      no_answer: "Die letzten Tage ließen sich nicht laden. Schließe diesen Teil und öffne ihn noch einmal." },
    reception_failed: "Der Empfang ließ sich nicht laden. Lade die Seite neu, um es noch einmal zu versuchen.",
    kinds: { light: "Licht", switch: "Schaltaktoren", cover: "Jalousien", climate: "Heizung",
      button: "Taster", sensor: "Sensoren", motion: "Bewegungsmelder", unknown: "Sonstige" },
    live: { disabled: "In Home Assistant deaktiviert", on: "An", off: "Aus", some: "{on} von {all} an", level: "An · {percent} %", open: "Offen", closed: "Geschlossen",
      position: "{percent} % offen", opening: "Fährt hoch", closing: "Fährt runter", tilted: "Gekippt", smoke: "Rauch erkannt!", leak: "Wasser erkannt!", wind: "Starker Wind!",
      motion: "Bewegung erkannt", still: "Keine Bewegung", siren: "Alarm!", quiet: "Kein Alarm", draws: "{value} gerade", warm: "Heizt" },
    symbols: { siren: "Alarmanlage oder Sirene", valve: "Heizkörperthermostat", heating: "Heizungssteuerung", panel: "Raumthermostat", smoke: "Rauch- oder Hitzemelder",
      temperature: "Temperatur- und Feuchtesensor", plug: "Zwischenstecker", timer: "Zeitschaltuhr", wind: "Windwarner", clamp: "Strommessklemme",
      contact: "Fenster- oder Türkontakt", handle: "Fenstergriff", leak: "Wassermelder", input: "Modul für Schaltkontakte", meter: "Verbrauchszähler",
      multisensor: "Sensor für mehrere Messwerte", control: "Steuereinheit im Verteiler" },
    kind: { light: "Licht", switch: "Schaltaktor für Lampe oder Steckdose", cover: "Jalousie oder Rollladen", climate: "Heizung",
      button: "Taster", sensor: "Sensor", motion: "Bewegungsmelder", unknown: "Gerät" },
    actions: { label: "Was du tun kannst", copy: "Einstellungen übertragen", replace: "Austauschen", links: "Wer schaltet dieses Gerät?",
      blinds: "Einmessen", find: "Finden (kurz schalten)" },
    finding: { hint: "Tippe auf das Gerät, das du suchst. Bevor es kurz schaltet, wirst du noch einmal gefragt.", all: "Alle Geräte zeigen",
      ask: "„{name}“ kurz schalten?", text: "Es schaltet für etwa zwei Sekunden um und danach wieder zurück.",
      careful: "Prüfe vorher, was daran hängt: Eine Sirene würde losgehen, und ein Gefrierschrank oder Server verträgt es vielleicht nicht. Automationen können darauf reagieren.",
      go: "Kurz schalten", go_output: "{output} schalten", output: "Ausgang {channel}", cancel: "Abbrechen", close: "Schließen", again: "Noch einmal",
      exclude: "Dieses Gerät nie kurz schalten", none: "Dieses Gerät ist gesperrt oder von der Suche ausgeschlossen. Es wird nicht geschaltet.",
      running: "Schaltet. Schau oder höre hin …",
      cut_off: "Die Verbindung ist abgebrochen. Sieh am Gerät nach, ob es wieder wie vorher ist.",
      result: {
        found: "Fertig. Das Gerät ist wieder wie vorher.",
        find_unsupported: "Dieses Gerät lässt sich nicht mehr suchen. Es wurde nichts geschaltet.",
        find_locked: "Das Gerät ist gesperrt. Es wurde nichts geschaltet.",
        find_excluded: "Das Gerät ist von der Suche ausgeschlossen. Es wurde nichts geschaltet.",
        find_busy: "Die letzte Suche ist gerade erst zu Ende. Warte ein paar Sekunden. Es wurde nichts geschaltet.",
        find_unavailable: "Das Gateway ist nicht erreichbar. Es wurde nichts geschaltet.",
        find_notice_open: "Von einer früheren Suche steht noch ein Hinweis unter Einstellungen > System > Reparaturen. Prüfe das Gerät und schließe zuerst den Hinweis. Es wurde nichts geschaltet.",
        find_state_unknown: "Das Gerät hat nicht gemeldet, ob es an oder aus ist. Es wurde nichts geschaltet.",
        find_state_changed: "Das Gerät wird gerade anderweitig bedient. Es wurde nichts geschaltet. Versuche es noch einmal.",
        find_not_sent: "Der Funk ist gerade belegt. Es wurde nichts geschaltet. Versuche es gleich noch einmal.",
        find_refused: "Das Gateway hat den Befehl abgelehnt. Es wurde nichts geschaltet.",
        find_unconfirmed: "Das Gerät hat das Umschalten nicht bestätigt, vielleicht hat es nicht reagiert. Es ist wie vorher.",
        find_running: "Das Gerät hat noch nicht bestätigt, dass es wieder wie vorher ist. Home Assistant versucht es noch einen Moment.",
        find_superseded: "Home Assistant hat dem Gerät inzwischen einen anderen Befehl geschickt. Der gilt.",
        find_changed: "Jemand hat inzwischen die Helligkeit geändert. Sie bleibt so.",
        find_not_restored: "Das Gerät hat nicht bestätigt, dass es wieder wie vorher ist. Sieh am Gerät nach. Wie es war, steht im Hinweis unter Einstellungen > System > Reparaturen.",
      } },
    again: "Erneut prüfen",
    checking: "Prüfe …",
    checked: "Geprüft {when}",
    failed: "Die Prüfung hat nicht geklappt. Bitte versuche es noch einmal.",
    no_gateway: "Es ist kein Gateway eingerichtet.",
    reasons: {
      starting: "Home Assistant verbindet sich noch mit diesem Gateway …",
      unavailable: "Dieses Gateway antwortet gerade nicht. Prüfe Strom und Netzwerk und starte die Prüfung dann erneut.",
      login: "Home Assistant kann sich an diesem Gateway nicht anmelden. Öffne Einstellungen > Geräte & Dienste und melde dich neu an.",
      setup_failed: "Home Assistant konnte dieses Gateway nicht einrichten. Unter Einstellungen > Geräte & Dienste steht, warum.",
      failed: "Die Prüfung dieses Gateways hat nicht geklappt. Im Protokoll von Home Assistant steht, warum.",
      empty: "Das Gateway hat eine leere Geräteliste geschickt. Wurde es gerade neu gestartet, prüfe in ein paar Minuten noch einmal.",
    },
    no_devices: "Das Gateway hat noch keine Geräte.",
    search: "Gerät oder Raum suchen",
    no_match: "Kein Gerät passt dazu.",
    all: "Alle",
    problems: "Probleme",
    status: { problem: "Problem", attention: "Auffällig", unknown: "Zu wenig Daten", ok: "In Ordnung" },
    all_good: "Nichts fällt auf.",
    accept: {
      button: "Für mich ok", undo: "Haken entfernen", done: "Als ok abgehakt", filter: "Abgehakt",
      hint: "Es zählt dann nicht mehr als auffällig und meldet sich wieder, wenn sich dort etwas ändert.",
      not_saved: "Das ließ sich nicht speichern. Bitte versuche es noch einmal.",
    },
    unknown_text: "Das Gateway hat zu diesem Gerät noch keine Daten. Das ist kein Fehler.",
    ok_text: "Nichts fällt auf.",
    unknown: {
      label: "Noch nicht bekannt, nicht bewertet: {list}",
      reception: "Empfang", contact: "letzter Kontakt", gateway_link: "Verknüpfung zum Gateway",
      links: "Verknüpfungen", times: "Einstellungen",
    },
    usage: {
      title: "Betriebsstunden und Schaltspiele", on: "Eingeschaltet", switched: "Schaltspiele",
      motor: "Motor lief", runs: "Fahrten", output: "Ausgang {channel}", short: "unter einer Minute",
      since: "Gezählt seit {when}, nicht seit dem Einbau des Geräts.",
      cycle: "Ein Schaltspiel ist einmal an und wieder aus.", motor_hint: "Die Zeit ist ungefähr.",
      gaps: "Zeiten ohne Verbindung zum Gateway fehlen.",
      nothing: "Noch nichts gezählt. Es beginnt mit der nächsten Meldung des Geräts.",
    },
    details: "Daten und Alter",
    way: { last: "zuletzt {dbm} dBm", direct: "direkt {dbm} dBm", repeater: "über Repeater {dbm} dBm" },
    device_id: "Geräte-ID", gateway_name: "Name im Gateway", contact: "Letzter Kontakt", dbm: "Empfang",
    settings: "Einstellungen gelesen", links: "Verknüpfungen", links_age: "Wie alt sie sind, sagt das Gateway nicht",
    not_known: "nicht bekannt",
    rare: "Sensoren, Taster und Batteriegeräte melden sich oft selten. Das ist normal und wird nicht bewertet.",
    open: "In Home Assistant öffnen",
    note: {
      label: "Notiz", add: "Notiz hinzufügen", edit: "Notiz ändern", save: "Speichern", cancel: "Abbrechen",
      hint: "Zum Beispiel „Dose hinter dem Schrank“. Die Notiz bleibt in Home Assistant und steht auch auf dem Notfallblatt und in der Geräteliste (CSV). Schreib hier kein Passwort hinein.",
      not_saved: "Die Notiz ließ sich nicht speichern. Bitte versuche es noch einmal.",
    },
    log: {
      title: "Funkverlauf",
      loading: "Lese …",
      no_answer: "Das Gateway hat den Funkverlauf nicht geliefert. Bitte versuche es noch einmal.",
      again: "Neu lesen",
      nothing: "Seit dem letzten Neustart des Gateways kam kein Telegramm.",
      since: "Seit {when}. Mit jedem Neustart des Gateways, meist nachts, beginnt der Verlauf neu.",
      newest: "Zeigt die neuesten {shown} von {total} Telegrammen.",
      hide: "Statusabfragen ausblenden",
      only_queries: "Es gibt nur Statusabfragen.",
      ways: { 0: "Direkt", 1: "Über einen Repeater", 2: "Über zwei Repeater", null: "Weg nicht bekannt" },
      way: "{count} empfangen, Median {median} dBm, schwächstes {weakest} dBm",
      sent: "Vom Gateway gesendet", received: "Empfangen",
      output: "Ausgang {channel}: {text}",
      pressed: "Taste {button} gedrückt", released: "Taste {button} losgelassen", several: "Mehrere Tasten",
      moving: "Jalousie fährt", dimming: "Dimmt gerade", slats: "Lamellen nicht bekannt", stop: "Stopp", query: "Status abgefragt", no_text: "Kein lesbarer Inhalt",
      functions: { "switch:on": "An", "switch:off": "Aus", dimValue: "Helligkeit {value} %",
        position: "Jalousie {value} % geschlossen", angle: "Lamellen {value} %", temperature: "Temperatur {value} {unit}",
        humidity: "Luftfeuchte {value} {unit}", "lockingMode:block": "Blockiert", "lockingMode:unblock": "Nicht blockiert",
        "lockingMode:alarm": "Durch Alarm blockiert", "repositioning:direct": "Ohne Referenzfahrt",
        "repositioning:firstUp": "Zuerst Referenzfahrt nach oben",
        "repositioning:firstDown": "Zuerst Referenzfahrt nach unten" },
      unchanged: "Keine Änderung",
      session: { succeeded: "Einstellungen oder Verknüpfungen per Funk gelesen oder geschrieben: geklappt",
        failed: "Einstellungen oder Verknüpfungen per Funk gelesen oder geschrieben: fehlgeschlagen",
        aborted: "Einstellungen oder Verknüpfungen per Funk gelesen oder geschrieben: abgebrochen",
        unknown: "Einstellungen oder Verknüpfungen per Funk gelesen oder geschrieben" },
    },
    ago: "{time} ({ago})",
    findings: {
      not_listed: ["Das Gateway kennt dieses Gerät nicht mehr.",
        "Lerne es am Gateway neu an. Brauchst du es nicht mehr, lösche es in Home Assistant."],
      not_added: ["Home Assistant hat dieses Gerät noch nicht übernommen.",
        "Das passiert von selbst innerhalb von etwa 30 Minuten."],
      reception_unusable: ["Der Empfang ist zu schwach ({dbm} dBm).",
        "Stelle das Gateway näher auf oder setze einen Repeater dazwischen."],
      reception_weak: ["Der Empfang ist schwach ({dbm} dBm).",
        "Gehen Befehle verloren, setze einen Repeater dazwischen oder stelle das Gateway näher auf."],
      reception_by_repeater: ["Direkt schwach ({dbm} dBm), über einen Repeater gut ({repeater_dbm} dBm).",
        "Du musst nichts tun. Lass den Repeater eingeschaltet und an seinem Platz."],
      silent: ["Von diesem Gerät kam seit {days} Tagen nichts mehr an.",
        "Schalte es einmal von Hand. Bleibt der letzte Kontakt alt, prüfe Strom und Empfang."],
      gateway_link_missing: ["Im Gerät fehlt die Verknüpfung zum Gateway.",
        "Schalte es von Hand und schau, ob Home Assistant mitzieht. Wenn nicht, lerne das Gerät am Gateway neu an."],
      link_deleted: ["Es ist noch mit einem gelöschten Gerät verknüpft (ID endet auf {id_end}).",
        "Entferne die Verknüpfung mit dem OPUS ConfigTool, wenn du sie nicht mehr brauchst."],
      link_unknown: ["Es ist mit einem Gerät verknüpft, das das Gateway nicht kennt (ID endet auf {id_end}).",
        "Ist das ein Taster, den du benutzt, ist alles gut. Sonst entferne die Verknüpfung mit dem OPUS ConfigTool."],
      holding_time_shorter_than_travel_time: [
        "Die maximale Haltezeit ({larger} s) ist kürzer als die Fahrzeit ({smaller} s). Die Jalousie kann zu früh stoppen.",
        "Stelle die maximale Haltezeit mindestens auf die Fahrzeit."],
      travel_time_shorter_than_rotation_time: [
        "Die Fahrzeit ({larger} s) ist kürzer als die Rotationszeit der Lamellen ({smaller} s).",
        "Miss beide Zeiten nach und korrigiere die falsche."],
      cleaning_time_shorter_than_run_on_time: [
        "Die Timer-Dauer für langen Druck ({larger} s) ist kürzer als die normale ({smaller} s).",
        "Stelle die Dauer für langen Druck mindestens auf die normale."],
      switch_off_warning_longer_than_run_on_time: [
        "Die Abschaltwarnung ({smaller} s) ist länger als die Timer-Dauer ({larger} s).",
        "Kürze die Warnung oder verlängere die Timer-Dauer."],
      upper_limit_below_lower_limit: [
        "Das obere Dimmlimit ({larger} %) liegt unter dem unteren ({smaller} %).",
        "Stelle das obere Limit höher als das untere."],
      battery_low: ["Das Gerät meldet eine schwache Batterie.", "Wechsle die Batterie."],
      device_fault: ["Das Gerät meldet eine Störung.",
        "Öffne das Gerät in Home Assistant, dort steht welche, und prüfe es vor Ort."],
      device_notice: ["Das Gerät meldet etwas Ungewöhnliches, zum Beispiel einen Stromausfall.",
        "Öffne das Gerät in Home Assistant, dort steht, was es ist."],
    },
  },
};

const STATUS_ICONS = {
  problem: "mdi:alert-circle", attention: "mdi:alert", unknown: "mdi:help-circle", ok: "mdi:check-circle",
};
const STATUSES = Object.keys(STATUS_ICONS);
const KIND_ICONS = {
  light: "mdi:lightbulb", switch: "mdi:power", cover: "mdi:window-shutter", climate: "mdi:thermostat",
  button: "mdi:light-switch", sensor: "mdi:access-point", motion: "mdi:motion-sensor", unknown: "mdi:help-circle-outline",
};
const KINDS = Object.keys(KIND_ICONS);
/** What a device is, where that says more than its kind: the icons of the floor plan. */
const SYMBOL_ICONS = {
  ...KIND_ICONS, plug: "mdi:power-socket-de", timer: "mdi:timer-outline", wind: "mdi:weather-windy", clamp: "mdi:current-ac",
  valve: "mdi:radiator", heating: "mdi:heating-coil", panel: "mdi:thermostat", smoke: "mdi:smoke-detector", temperature: "mdi:thermometer",
  contact: "mdi:window-closed-variant", handle: "mdi:window-closed-variant", leak: "mdi:water-alert", input: "mdi:electric-switch",
  meter: "mdi:meter-electric", multisensor: "mdi:radar", control: "mdi:chip",
  siren: "mdi:alarm-light-outline",
};
/** Which binary sensors tell about a device, by what it is. */
const SENSES = { smoke: ["smoke", "heat"], leak: ["moisture"], motion: ["motion", "occupancy"],
  handle: ["window", "door", "opening"], contact: ["window", "door", "garage_door", "opening"] };
/** A contact or handle with such a name is on a door; the same rule as on the floor plan. */
const DOOR = /tür|tuer|eingang|entrance|\btor\b|(garagen|hof|roll|schiebe)tor|door|\bgate\b/i;
const HEATS = ["valve", "heating", "climate"];
/** What only measures or reports: its values are shown, and a gentle wave when one is new. */
const MEASURES = ["temperature", "multisensor", "panel", "wind", "timer", "control", "sensor", "unknown"];
const SVG = "http://www.w3.org/2000/svg";
const INTEGRATION_URL = "/config/integrations/integration/opus_greennet";
const RECEPTION = "reception";
const ACCEPTED = "accepted";
// The list with only those devices that can be switched briefly to find them.
const FIND = "find";

const STYLE = `
  :host { display: block; min-height: 100vh; min-height: 100dvh; background: var(--primary-background-color);
    color: var(--primary-text-color); font-family: var(--ha-font-family-body, Roboto, sans-serif);
    --problem: var(--error-color, #db4437); --attention: var(--warning-color, #ffa600);
    --unknown: var(--secondary-text-color); --ok: var(--success-color, #43a047);
    --soft: color-mix(in srgb, var(--primary-text-color) 6%, transparent); }
  * { box-sizing: border-box; }
  [hidden] { display: none !important; }
  .bar { position: sticky; top: 0; z-index: 2; display: flex; align-items: center; gap: 4px;
    height: var(--header-height, 56px); padding: 0 12px; font-size: 20px;
    background: var(--app-header-background-color, var(--primary-color));
    color: var(--app-header-text-color, #fff); }
  .bar .title { flex: 1; min-width: 0; padding-left: 4px; overflow: hidden; text-overflow: ellipsis;
    white-space: nowrap; }
  main { max-width: 920px; margin: 0 auto; padding: 24px 16px 48px; display: grid; gap: 16px;
    grid-template-columns: minmax(0, 1fr); }
  h2, p, ul, dl, dd { margin: 0; }
  h2 { font-size: 20px; font-weight: 500; }
  p, li, dd { line-height: 1.5; overflow-wrap: anywhere; }
  .muted { color: var(--secondary-text-color); font-size: 14px; }
  .row { display: flex; flex-wrap: wrap; gap: 8px 16px; align-items: center; justify-content: space-between; }
  .row > p { flex: 1 1 280px; }
  .gateway { display: grid; gap: 12px; grid-template-columns: minmax(0, 1fr); }
  .card { background: var(--card-background-color); border: 1px solid var(--divider-color);
    border-radius: var(--opus-card-radius, 20px); padding: 16px; }
  button, input, textarea { font: inherit; color: inherit; }
  button { cursor: pointer; }
  button:disabled { opacity: .5; cursor: default; }
  button:focus-visible, input:focus-visible, textarea:focus-visible, summary:focus-visible, a:focus-visible {
    outline: 2px solid var(--primary-color); outline-offset: 2px; }
  .run { min-height: 44px; padding: 0 20px; border: 0; border-radius: 22px; font-weight: 500;
    background: color-mix(in srgb, var(--primary-color) 82%, #000); color: var(--text-primary-color, #fff); }
  .filters { display: flex; flex-wrap: wrap; gap: 8px; }
  .filters button { display: inline-flex; align-items: center; gap: 6px; min-height: 40px; padding: 0 14px;
    border-radius: var(--opus-card-radius, 20px); border: 1px solid var(--divider-color); background: var(--card-background-color);
    --mdc-icon-size: 18px; }
  .filters button[aria-pressed=true] { border-color: var(--primary-color); background: var(--soft);
    box-shadow: inset 0 0 0 1px var(--primary-color); }
  input { width: 100%; min-height: 44px; padding: 0 16px; border-radius: 12px;
    border: 1px solid var(--divider-color); background: var(--card-background-color); }
  textarea { width: 100%; min-height: 88px; padding: 12px 16px; border-radius: 12px; resize: vertical;
    border: 1px solid var(--divider-color); background: var(--card-background-color); }
  .note { display: grid; gap: 8px; }
  .note .text { white-space: pre-line; padding: 10px 12px; border-radius: 12px; background: var(--soft); }
  .note .buttons, .finding .buttons { display: flex; flex-wrap: wrap; gap: 8px; }
  .finding { display: grid; gap: 10px; }
  .body .finding { padding: 14px 16px; border-radius: 14px; outline: none; border: 1px solid var(--primary-color); }
  .finding .again { display: inline-flex; align-items: center; color: inherit; text-decoration: none; }
  .finding p a { display: inline-block; padding: 8px 0; }
  .problem { color: var(--problem); } .attention { color: var(--attention); }
  .unknown { color: var(--unknown); } .ok { color: var(--ok); }
  .device { display: grid; grid-template-columns: 28px minmax(0, 1fr); gap: 4px 12px; }
  .device > div { display: grid; gap: 8px; grid-template-columns: minmax(0, 1fr); }
  details.device { display: block; padding: 0; }
  details.device > summary { display: flex; align-items: center; gap: 14px; padding: 12px 16px; list-style: none;
    font-size: inherit; color: inherit; border-radius: 16px; }
  details.device > summary::-webkit-details-marker { display: none; }
  details.device > summary > .tight { flex: 1; min-width: 0; display: grid; gap: 2px; }
  details.device > summary > .state { flex: none; display: inline-flex; align-items: center; gap: 6px; font-size: 14px;
    --mdc-icon-size: 20px; }
  /* The sign carries the colour; the word beside it is dark enough to read. */
  details.device > summary > .state span { color: color-mix(in srgb, currentColor 50%, var(--primary-text-color)); }
  details.device > summary > .fold { flex: none; color: var(--secondary-text-color); transition: transform .15s; }
  details.device[open] > summary > .fold { transform: rotate(180deg); }
  details.device > .body { display: grid; gap: 12px; grid-template-columns: minmax(0, 1fr); padding: 4px 16px 16px 70px; }
  .tile { flex: none; display: grid; place-items: center; width: 40px; height: 40px; border-radius: 12px;
    background: color-mix(in srgb, var(--primary-color) 12%, transparent); color: var(--primary-color);
    --mdc-icon-size: 22px; }
  /* A lamp that is on glows, a socket that is on is green, a blind shows whether it is open. */
  .tile { transition: background-color .4s, color .4s, box-shadow .4s; }
  .tile.lit { background: color-mix(in srgb, #ffc107 calc(12% + 70% * var(--level, 1)), #fff8e1); color: #7a4b00;
    box-shadow: 0 0 calc(3px + 16px * var(--level, 1)) rgb(255 193 7 / calc(35% + 45% * var(--level, 1))); }
  .tile.lit ha-icon { filter: drop-shadow(0 0 3px rgba(255, 193, 7, .75)); }
  .tile.on { background: var(--primary-color); color: var(--text-primary-color, #fff);
    box-shadow: 0 0 12px color-mix(in srgb, var(--primary-color) 45%, transparent); }
  .tile.off { background: color-mix(in srgb, var(--primary-text-color) 7%, transparent); color: var(--secondary-text-color); }
  /* Disabled in Home Assistant: grey, dashed and struck through, like on the floor plan. */
  .tile.disabled { background: color-mix(in srgb, var(--primary-text-color) 7%, transparent); color: var(--secondary-text-color); outline: 2px dashed var(--secondary-text-color); outline-offset: -2px; }
  .tile.disabled::after { content: ""; position: absolute; inset: 0; border-radius: inherit; background: linear-gradient(to bottom right, transparent calc(50% - 2px), var(--card-background-color) calc(50% - 2px) calc(50% - 1px), currentColor calc(50% - 1px) calc(50% + 1px), var(--card-background-color) calc(50% + 1px) calc(50% + 2px), transparent calc(50% + 2px)); }
  .tile.turned { animation: turned .5s cubic-bezier(.3, 1.6, .5, 1); }
  .tile { position: relative; }
  .tile.moving { box-shadow: 0 0 14px color-mix(in srgb, var(--primary-color) 45%, transparent); }
  .tile.moving ha-icon, .tile.ajar ha-icon { visibility: hidden; }
  /* A blind on its way: its slats travel through the window. */
  .tile .slats { position: absolute; inset: 7px; width: 26px; height: 26px; fill: currentColor; }
  .slats .pane { fill: none; stroke: currentColor; stroke-width: 1.6; }
  .slats .travel { animation: travels .9s linear infinite; }
  .tile.upward .travel { animation-direction: reverse; }
  /* How far a blind or a valve is open and how bright a dimmed lamp is, below the sign. */
  .tile.figure { align-content: center; --mdc-icon-size: 18px; }
  .tile .percent { font-size: 10px; line-height: 1.1; white-space: nowrap; letter-spacing: -.02em; font-variant-numeric: tabular-nums; }
  .tile.figure:not(.lit, .on, .ajar, .warm, .senses) .percent { color: color-mix(in srgb, currentColor 50%, var(--primary-text-color)); }
  .percent b { font-size: 12px; font-weight: 700; }
  /* Not closed is orange: strong and softly glowing when open, lighter and still when tilted. A closed window has a green tick. */
  .tile.ajar { background: #fb8c00; color: #3e2723; box-shadow: 0 0 12px rgb(251 140 0 / 65%); }
  .tile.ajar:not(.tilted, .turned) { animation: ajar 2.8s ease-in-out infinite; }
  .tile.ajar.turned:not(.tilted) { animation: turned .5s cubic-bezier(.3, 1.6, .5, 1), ajar 2.8s ease-in-out .5s infinite; }
  .tile.ajar.tilted { background: #ffcc80; color: #4e342e; box-shadow: 0 0 6px rgb(251 140 0 / 45%); }
  @keyframes ajar { 50% { box-shadow: 0 0 18px 3px rgb(251 140 0 / 80%); } }
  .tile.turned .tick { animation: ticks .45s cubic-bezier(.3, 1.6, .5, 1) both; }
  @keyframes ticks { from { transform: scale(0); } }
  .tile .tick { position: absolute; right: -4px; bottom: -4px; display: grid; place-items: center; width: 16px; height: 16px; border-radius: 50%;
    background: #2e7d32; color: #fff; border: 2px solid var(--card-background-color); --mdc-icon-size: 12px; box-sizing: border-box; line-height: 0; }
  .tick ha-icon { display: flex; width: 12px; height: 12px; }
  .tile .window { position: absolute; left: 11px; top: 9px; width: 18px; height: 22px; border: 2px solid currentColor; border-radius: 2px; perspective: 60px; }
  .window span { position: absolute; inset: -2px; border: 2px solid currentColor; border-radius: 2px; background: rgb(255 255 255 / 75%);
    transform-origin: left; transform: rotateY(-38deg); animation: swing 2.6s ease-in-out infinite alternate; }
  /* A door is narrower and has a knob. */
  .tile .window.entry { left: 12px; top: 7px; width: 16px; height: 26px; }
  .tile .entry span { background: #8d6e63; }
  .entry span::after { content: ""; position: absolute; right: 2px; top: 46%; width: 3px; height: 3px; border-radius: 50%; background: #fff; }
  .tile.tilted .window span { transform-origin: bottom; transform: rotateX(-28deg); animation-name: tilt; }
  /* Waves: red for an alarm, calm while somebody moves, a single one when a button is pressed. */
  .wave { position: absolute; inset: 0; border: 2px solid var(--primary-color); border-radius: 12px; pointer-events: none;
    animation: wave 2.1s ease-out infinite; animation-delay: var(--late, 0ms); }
  .wave.once { animation: wave .9s ease-out both; }
  .wave.once.soft { border-width: 1px; }
  .tile.senses { background: var(--primary-color); color: var(--text-primary-color, #fff); }
  .tile.alarm { background: #d32f2f; color: #fff; box-shadow: 0 0 20px 4px rgb(211 47 47 / 55%); }
  .tile.alarm .wave { border-color: #d32f2f; }
  /* The turning light of an alarm system, behind its icon. */
  .tile.siren { isolation: isolate; }
  .tile .beam { position: absolute; z-index: -1; inset: -14px; border-radius: 50%; pointer-events: none; animation: turns 1.8s linear infinite;
    background: conic-gradient(rgb(255 23 23 / 75%), transparent 16% 34%, rgb(255 23 23 / 75%) 50%, transparent 66% 84%, rgb(255 23 23 / 75%));
    -webkit-mask: radial-gradient(circle, #000 45%, transparent 70%); mask: radial-gradient(circle, #000 45%, transparent 70%); }
  .tile .fumes { position: absolute; left: -4px; bottom: 26px; width: 48px; height: 58px; overflow: visible; pointer-events: none; }
  .fumes circle { fill: #59616b; opacity: 0; filter: blur(2px); transform-box: fill-box; transform-origin: center;
    animation: fumes 3.6s ease-out infinite; animation-delay: var(--late, 0ms); }
  .tile.draws { color: #f9a825; background: color-mix(in srgb, #ffc107 16%, transparent); }
  .tile.draws ha-icon { animation: draws 1.6s ease-in-out infinite; }
  /* The further its valve is open, the warmer a radiator looks. */
  .tile.warm { color: #f4511e; background: color-mix(in srgb, #f4511e calc(6% + 22% * var(--level, 1)), var(--card-background-color)); }
  .tile.warm .percent { color: color-mix(in srgb, #f4511e 55%, var(--primary-text-color)); }
  .tile .rising { position: absolute; left: 4px; bottom: 30px; width: 32px; height: 26px; overflow: visible; pointer-events: none; }
  .tile.figure .rising { left: 8px; bottom: 32px; width: 24px; height: 18px; }
  .rising path { fill: none; stroke: #f4511e; stroke-width: 2.6; stroke-linecap: round; opacity: .9;
    animation: rising 2.4s ease-in-out infinite; animation-delay: var(--late, 0ms); }
  .waiting { animation: breathe 1.6s ease-in-out infinite; }
  @keyframes breathe { 50% { opacity: .45; } }
  .live.alarm.alarm { background: #d32f2f; color: #fff; }
  @keyframes travels { to { transform: translateY(6px); } }
  @keyframes swing { from { transform: rotateY(-28deg); } to { transform: rotateY(-58deg); } }
  @keyframes tilt { from { transform: rotateX(-14deg); } to { transform: rotateX(-34deg); } }
  @keyframes turns { to { transform: rotate(1turn); } }
  @keyframes wave { from { transform: scale(1); opacity: .9; } to { transform: scale(1.9); opacity: 0; } }
  @keyframes fumes { 0% { opacity: 0; transform: translateY(0) scale(.5); } 25% { opacity: .75; } 100% { opacity: 0; transform: translate(5px, -20px) scale(1.5); } }
  @keyframes draws { 50% { transform: scale(1.18); filter: drop-shadow(0 0 5px #ffc107); } }
  @keyframes rising { 0% { opacity: 0; transform: translateY(7px); } 45% { opacity: .95; } 100% { opacity: 0; transform: translateY(-7px); } }
  @keyframes turned { 40% { transform: scale(1.16); } }
  .live { margin-left: 8px; padding: 1px 8px; border-radius: 10px; font-size: 12px; font-weight: 500; white-space: nowrap;
    background: color-mix(in srgb, var(--primary-text-color) 7%, transparent); color: var(--secondary-text-color); }
  .live.active { background: color-mix(in srgb, #ffc107 28%, transparent); color: var(--primary-text-color); }
  .tile.on + .tight .live.active { background: color-mix(in srgb, var(--primary-color) 18%, transparent); }
  .live:empty { display: none; }
  @media (prefers-reduced-motion: reduce) {
    .waiting { animation: none; } .tile { transition: none; } .tile, .tile * { animation: none !important; } .wave, .tile .beam { display: none; } }
  :host([calm]) .wave, :host([calm]) .tile .beam { display: none; }
  :host([calm]) *, :host([calm]) *::before, :host([calm]) *::after { transition: none !important; animation: none !important; scroll-behavior: auto !important; }
  .actions { display: grid; gap: 8px; grid-template-columns: repeat(auto-fit, minmax(min(210px, 100%), 1fr)); }
  .actions a, .actions button { border: 0; text-align: left; display: flex; align-items: center; gap: 10px; min-height: 44px; padding: 8px 14px; border-radius: 14px;
    background: var(--soft); color: inherit; text-decoration: none; font-weight: 500; font-size: 14px;
    --mdc-icon-size: 20px; }
  .actions ha-icon { color: var(--primary-color); }
  .top { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; justify-content: space-between; }
  .views { display: inline-flex; gap: 4px; padding: 4px; border: 1px solid var(--divider-color); border-radius: 24px;
    background: var(--card-background-color); }
  .views a { display: grid; place-items: center; min-height: var(--opus-control-height, 44px); padding: 0 22px; border-radius: 20px;
    color: inherit; text-decoration: none; font-weight: 500; }
  .views a[aria-current] { background: color-mix(in srgb, var(--primary-color) 82%, #000); color: var(--text-primary-color, #fff); }
  /* The chosen view is marked by a field that moves over to it. */
  .views { position: relative; }
  .views.slide a { position: relative; z-index: 1; background: none; transition: color .22s; }
  .views.slide::before { content: ""; position: absolute; z-index: 0; top: 4px; bottom: 4px; left: 0; width: var(--field-width, 0);
    transform: translateX(var(--field-left, 0)); border-radius: 20px; background: color-mix(in srgb, var(--primary-color) 82%, #000); }
  .views.slide.moving::before { transition: transform .26s cubic-bezier(.4, 0, .2, 1), width .26s cubic-bezier(.4, 0, .2, 1); }
  details.device { transition: box-shadow .2s, border-color .2s; }
  details.device[open] { box-shadow: 0 4px 18px rgba(0, 0, 0, .08); }
  details.device.opening[open] > .body { animation: unfold .24s cubic-bezier(.2, .8, .2, 1); }
  details.device .body details.opening[open] > :not(summary) { animation: unfold .2s ease-out; }
  .filters button, .actions a, .actions button { transition: transform .12s, background-color .2s, border-color .2s; }
  .filters button:active, .actions a:active, .actions button:active, a.run:active { transform: scale(.96); }
  @keyframes unfold { from { opacity: 0; transform: translateY(-8px); } }
  @media (prefers-reduced-motion: reduce) {
    .views.slide.moving::before, .views.slide a, details.device, .filters button, .actions a, .actions button { transition: none; }
    details.device.opening[open] > .body, details.device .body details.opening[open] > :not(summary) { animation: none; }
    .filters button:active, .actions a:active, .actions button:active, a.run:active { transform: none; }
  }
  a.run { display: inline-flex; align-items: center; gap: 8px; text-decoration: none; --mdc-icon-size: 20px; }
  h3 { margin: 8px 4px -4px; font-size: 13px; font-weight: 500; letter-spacing: .5px; text-transform: uppercase;
    color: var(--secondary-text-color); }
  main.wide { max-width: none; padding: 16px 0 0; }
  main.wide > .top, main.wide > .days { padding: 0 16px; }
  @media (max-width: 600px) {
    details.device > .body { padding-left: 16px; }
    details.device > summary > .state span { display: none; }
    .views { flex: 1 1 100%; } .views a { flex: 1 1 auto; padding: 0 8px; }
    /* The tools take one row each; the first device stands in the upper half. */
    .row.intro { display: none; }
    .bar button.icon { display: grid; }
    a.run { position: fixed; z-index: 3; right: 16px; bottom: calc(16px + env(safe-area-inset-bottom, 0px));
      min-height: 56px; border-radius: 28px; box-shadow: 0 4px 14px rgba(0, 0, 0, .3); }
    a.run.small { min-width: 56px; padding: 0; justify-content: center; }
    a.run.small span { display: none; }
    main { padding-bottom: 96px; }
  }
  .bar .icon.turning ha-icon { animation: turn 1s linear infinite; }
  @keyframes turn { to { transform: rotate(360deg); } }
  @media (prefers-reduced-motion: reduce) { .bar .icon.turning ha-icon { animation: none; opacity: .5; } }
  .bar .icon { display: none; place-items: center; width: 48px; height: 48px; border: 0; border-radius: 50%;
    background: none; color: inherit; cursor: pointer; }
  .name { font-weight: 500; overflow-wrap: anywhere; }
  ul { padding: 0; list-style: none; display: grid; gap: 8px; }
  li strong { font-weight: 500; }
  li.accepted { color: var(--secondary-text-color); }
  li .done { display: flex; align-items: center; gap: 6px; padding-top: 4px; font-size: 14px; color: var(--ok);
    --mdc-icon-size: 18px; }
  summary { cursor: pointer; font-size: 14px; color: var(--secondary-text-color); }
  /* The folds of a device are rows that are easy to hit. */
  details.device .body h4 { margin: 6px 4px -6px; font-size: 13px; font-weight: 500; color: var(--secondary-text-color); }
  details.device .body details > summary { display: flex; align-items: center; gap: 8px; min-height: 44px; padding: 0 14px;
    border-radius: 12px; list-style: none; font-size: 15px; color: var(--primary-text-color);
    background: color-mix(in srgb, var(--primary-text-color) 5%, transparent); transition: background-color .2s; }
  details.device .body details > summary::-webkit-details-marker { display: none; }
  details.device .body details > summary::after { content: ""; flex: none; margin-left: auto; width: 8px; height: 8px;
    border-right: 2px solid var(--secondary-text-color); border-bottom: 2px solid var(--secondary-text-color);
    transform: translateY(-2px) rotate(45deg); transition: transform .2s; }
  details.device .body details[open] > summary::after { transform: translateY(2px) rotate(-135deg); }
  details.device .body details[open] > summary { margin-bottom: 10px; }
  .filters button.more { border-style: dashed; }
  .filters button.more .fold { transition: transform .2s; }
  .filters button.more[aria-expanded=true] .fold { transform: rotate(180deg); }
  .filters.opening { animation: unfold .22s cubic-bezier(.2, .8, .2, 1); }
  @media (prefers-reduced-motion: reduce) {
    details.device .body details > summary, details.device .body details > summary::after, .filters button.more .fold { transition: none; }
    .filters.opening { animation: none; }
  }
  dl { display: grid; grid-template-columns: minmax(100px, max-content) minmax(0, 1fr); gap: 4px 16px;
    padding-top: 8px; font-size: 14px; }
  dt { color: var(--secondary-text-color); }
  a { color: var(--primary-color); }
  .log { display: grid; gap: 12px; padding-top: 12px; }
  .log .ways { display: grid; gap: 8px; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); }
  .log .way { padding: 10px 12px; border-radius: 12px; background: var(--soft); font-size: 14px; }
  .log .way strong { display: block; font-weight: 500; }
  .log label { display: inline-flex; align-items: center; gap: 8px; min-height: 40px; cursor: pointer; }
  .log input { width: 20px; min-height: 20px; padding: 0; accent-color: var(--primary-color); }
  .again { min-height: var(--opus-control-height, 44px); padding: 0 16px; border-radius: 20px; border: 1px solid var(--divider-color);
    background: transparent; }
  .log ol { margin: 0; padding: 0; list-style: none; max-height: 480px; overflow-y: auto; }
  .log li { display: grid; grid-template-columns: 24px minmax(0, 1fr); gap: 2px 10px; padding: 10px 4px;
    border-top: 1px solid var(--divider-color); --mdc-icon-size: 20px; }
  .log li ha-icon { color: var(--secondary-text-color); }
  .log li.received ha-icon { color: var(--primary-color); }
  /* A finger needs 44 px; a mouse keeps the denser controls. */
  @media (pointer: coarse) { .filters button, .views a, .again, .log label { min-height: 44px; border-radius: 22px; } }
`;

/** Create an element; children are nodes or plain text. */
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key in node) node[key] = value;
    else node.setAttribute(key, value);
  }
  node.append(...children.filter((child) => child !== null && child !== undefined));
  return node;
}

const hasAccepted = (device) => device.findings.some((finding) => finding.accepted);
const isFindable = (device) => device.find_outputs?.length > 0;
const matches = (device, filter) => (filter === ACCEPTED ? hasAccepted(device) : filter === FIND ? isFindable(device) : device.status === filter);
/** What still stands out at a device, without what the user called fine. */
const openFindings = ({ findings }) => findings.filter((finding) => !finding.accepted && finding.status !== "ok");

const icon = (status) => el("ha-icon", { icon: STATUS_ICONS[status], className: status, "aria-hidden": "true" });

class OpusSystemCheckPanel extends HTMLElement {
  constructor() {
    super();
    // The rooms of the list with their cards, and what the search looks for in each card.
    this._rooms = [];
    this._words = new WeakMap();
    this.attachShadow({ mode: "open" });
    this._language = null;
    this._gateways = null;
    this._error = false;
    this._running = false;
    // The latest check; the answer to an older one has no say any more.
    this._latest = 0;
    this._filter = null;
    this._kind = null;
    this._view = "list";
    // Devices that are being ticked off, and the one where it did not work.
    this._saving = new Set();
    this._notSaved = null;
    // Devices whose card is open.
    this._open = new Set();
    this._unfolded = new Set();
    this._usageOpen = new Set();
    // Radio logs that are open, by device; each is read when it is opened.
    this._logs = new Map();
    // Devices whose last days are unfolded, and the answer for all of them.
    this._daysOpen = new Set();
    this._days = null;
    this._daysTries = 0;
    // After a lost connection, for example a restart, the days may have gone on.
    this._onReady = () => { this._forgetDays(); this._render(); };
    // Notes that are being written, by gateway and device.
    this._drafts = new Map();
    // Devices that are to be switched briefly, by gateway and device: asked, on its way or how it ended.
    this._finds = new Map();
    // Notes that were saved, with the time: an answer that was asked for earlier does not know them.
    this._savedNotes = new Map();
    this._queriesHidden = true;
  }

  set hass(hass) {
    this._hass = hass;
    if (this._menu) this._menu.hass = hass;
    if (this._plan?.isConnected) this._plan.hass = hass;
    if (hass.states !== this._states) {
      const before = this._states;
      this._states = hass.states;
      this._showLive();
      this._showPresses(before);
    }
    const locale = `${hass.locale?.language}|${hass.locale?.time_format}|${hass.locale?.time_zone}`;
    if (this._language !== locale) {
      this._language = locale;
      this._build();
    }
    this._start();
  }

  static get observedAttributes() {
    return ["calm"];
  }

  /** The parts this tab draws inside of it stand still with it. */
  attributeChangedCallback() {
    this._passCalm();
  }

  _passCalm() {
    for (const part of this.shadowRoot?.querySelectorAll("opus-reception-days, opus-link-plan") || []) {
      part.toggleAttribute("calm", this.hasAttribute("calm"));
    }
  }

  set narrow(narrow) {
    this._narrow = narrow;
    if (this._menu) this._menu.narrow = narrow;
  }

  /** The address of the page and its tabs, from the frame. */
  set pages(pages) {
    const known = JSON.stringify(this._pages?.tabs.map((tab) => tab.path));
    this._pages = pages;
    if (this._search && known !== JSON.stringify(pages.tabs.map((tab) => tab.path))) this._build();
  }

  /** The reception and the filters have addresses of their own, so the back button works. */
  set route(route) {
    const name = (route?.path || "").replace(/^\//, "");
    // The frame hands the address over with every change in Home Assistant.
    if (name === this._path) return;
    this._path = name;
    this._view = name === RECEPTION ? RECEPTION : "list";
    // Opening the reception shows today's state, however old the page is.
    if (this._view === RECEPTION) this._forgetDays();
    if (STATUSES.includes(name) || name === ACCEPTED || name === FIND) this._wanted = name;
    else if (this._filter === FIND) this._filter = null;
    if (this._search) this._render();
  }

  connectedCallback() {
    this._start();
  }

  /** The address of a tab, or null if the tab is not there. */
  _url(tab, rest = "") {
    if (!this._pages?.tabs.some((item) => item.path === tab)) return null;
    return `${this._pages.url}/${tab}${rest}`;
  }

  /** A link that stays inside the page of Home Assistant. */
  _link(href, props, ...children) {
    return el("a", { href, ...props, onclick: (event) => {
      if (event.defaultPrevented || event.button || event.metaKey || event.ctrlKey || event.shiftKey) return;
      event.preventDefault();
      window.history.pushState(null, "", href);
      window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
    } }, ...children);
  }

  disconnectedCallback() {
    // Coming back shows a fresh check, never an old one.
    this._gateways = null;
    this._started = false;
    this._running = false;
    this._forgetDays();
    this._connection?.removeEventListener("ready", this._onReady);
    this._connection = null;
    this._logs.clear();
    this._drafts.clear();
    this._finds.clear();
    this._savedNotes.clear();
    this._latest += 1;
    clearTimeout(this._retry);
  }

  /** Check once when the page is opened; after that only on request. */
  _start() {
    if (this._started || !this._hass || !this.isConnected) return;
    this._started = true;
    this._connection = this._hass.connection;
    this._connection.addEventListener("ready", this._onReady);
    this._check();
  }

  get _texts() {
    return /^de\b/i.test(this._hass.locale?.language || this._hass.language || "") ? TEXTS.de : TEXTS.en;
  }

  /** Fill in the values; numbers follow the language of the page. */
  _fill(text, values) {
    return text.replace(/\{(\w+)\}/g, (whole, key) => {
      const value = values[key];
      if (value === undefined) return whole;
      if (value === null) return "?";
      return typeof value === "number" ? value.toLocaleString(this._numberLanguage) : value;
    });
  }

  get _numberLanguage() {
    return this._texts === TEXTS.de ? this._hass.locale?.language || "de" : "en";
  }

  _build() {
    const texts = this._texts;
    const query = this._search?.value || "";
    this._menu = el("ha-menu-button");
    this._menu.hass = this._hass;
    this._menu.narrow = this._narrow;
    this._button = el("button", { className: "again", onclick: () => this._check() });
    this._search = el("input", { type: "search", placeholder: texts.search, value: query,
      "aria-label": texts.search, oninput: () => this._find() });
    this._filters = el("div", { className: "filters" });
    this._kinds = el("div", { className: "filters" });
    this._findHint = el("div", { className: "card finding" }, el("p", {}, texts.finding.hint),
      el("div", { className: "buttons" }, this._link(this._url("devices") || "#", { className: "again" }, texts.finding.all)));
    this._result = el("div", { className: "gateway" });
    this._state = el("p", { className: "muted", role: "status" });
    const setup = this._url("backup", "/setup");
    const reception = this._url("links") && this._url("devices", `/${RECEPTION}`);
    this._views = el("nav", { className: "views", "aria-label": texts.view.label },
      this._link(this._url("devices") || "#", { }, texts.view.list),
      this._link(reception || "#", { }, texts.view.reception),
      // A tab of its own, which shows the same three views.
      ...(this._url("floor-plan") ? [this._link(this._url("floor-plan"), { }, texts.view.plan)] : []));
    this._views.hidden = !reception;
    this._list = el("div", { className: "gateway" }, el("div", { className: "row intro" }, el("p", {}, texts.intro), this._button),
      this._state, this._findHint, this._filters, this._kinds, this._search, this._result);
    this._daysBox = el("div", { className: "days" });
    // The reception is drawn by the element of the tab with the links.
    this._receptionBox = el("div");
    // Only a tap opens a fold softly, not a list that is drawn again.
    this._result.addEventListener("click", (event) => {
      const summary = event.target.closest?.("summary");
      const fold = summary?.parentElement;
      if (fold?.localName === "details") fold.classList.toggle("opening", !fold.open);
    });
    this._add = setup && this._link(setup, { className: "run" }, el("ha-icon", { icon: "mdi:plus", "aria-hidden": "true" }),
      el("span", {}, texts.add_device));
    this._main = el("main", {},
      el("div", { className: "top" }, this._views,
        this._add),
      this._list, this._daysBox, this._receptionBox);
    this._topSeen?.disconnect();
    if (this._add && reception) {
      // On a phone the button floats. Among the devices only its sign stays, so it covers no state.
      this._add.setAttribute("aria-label", texts.add_device);
      this._topSeen = new IntersectionObserver(([entry]) => this._add.classList.toggle("small", !entry.isIntersecting));
      this._topSeen.observe(this._views);
    }
    this.shadowRoot.replaceChildren(
      el("style", { textContent: STYLE }),
      el("div", { className: "bar" }, this._menu, el("div", { className: "title" }, TITLE),
        // On a phone the check is started up here, so the devices come sooner.
        this._again = el("button", { className: "icon", type: "button", title: texts.again, "aria-label": texts.again,
          onclick: () => this._check() }, el("ha-icon", { icon: "mdi:refresh", "aria-hidden": "true" }))),
      // The frame of the page puts its tabs here.
      el("slot", { name: "tabs" }),
      this._main,
    );
    this._render();
  }

  /** Show the reception with the element of the other tab, loaded when it is first opened. */
  async _showReception() {
    if (this._plan) {
      this._plan.hass = this._hass;
      this._plan.narrow = this._narrow;
      if (!this._plan.isConnected) this._receptionBox.replaceChildren(this._plan);
      return;
    }
    if (this._loadingPlan) return;
    this._loadingPlan = true;
    const tab = this._pages?.tabs.find((item) => item.path === "links");
    try {
      await import(tab.module_url);
      const plan = document.createElement(tab.element);
      plan.only = "signal";
      this._plan = plan;
    } catch (err) {
      window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
      console.error("Opus GreenNet: reception not loaded", err);
      this._receptionBox.replaceChildren(el("p", { className: "card", role: "alert" }, this._texts.reception_failed));
    }
    this._loadingPlan = false;
    if (this._plan && this._view === RECEPTION) this._showReception();
  }

  async _check(attempt = 0) {
    if (this._running && !attempt) return;
    clearTimeout(this._retry);
    this._running = true;
    const check = ++this._latest;
    this._forgetDays();
    this._error = false;
    this._render();
    try {
      const asked = performance.now();
      const { gateways } = await this._hass.connection.sendMessagePromise({ type: COMMAND });
      if (check !== this._latest) return;
      this._gateways = this._withSavedNotes(gateways, asked);
    } catch (err) {
      window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
      if (check !== this._latest) return;
      // While Home Assistant starts, the command does not exist yet.
      if (err?.code === "unknown_command" && attempt < RETRIES && this.isConnected) {
        this._retry = setTimeout(() => this._check(attempt + 1), RETRY_MS);
        return;
      }
      this._error = true;
      this._gateways = null;
    }
    this._running = false;
    this._render();
    this._follow(check, 0);
  }

  /** Keep the notes that were saved while this answer was on its way. */
  _withSavedNotes(gateways, asked) {
    for (const gateway of gateways) {
      for (const device of gateway.devices || []) {
        const saved = this._savedNotes.get(`${gateway.entry_id}|${device.device_id}`);
        if (saved && saved.at > asked) device.note = saved.note;
      }
    }
    return gateways;
  }

  /** After a restart the gateways follow later than the page. Only they are asked again. */
  _follow(check, attempt) {
    const starting = (this._gateways || [])
      .filter((gateway) => gateway.reason === "starting").map((gateway) => gateway.entry_id);
    if (!starting.length || attempt >= RETRIES) return;
    this._retry = setTimeout(async () => {
      let fresh = new Map();
      try {
        const asked = performance.now();
        const { gateways } = await this._hass.connection.sendMessagePromise({ type: COMMAND, entry_ids: starting });
        fresh = new Map(this._withSavedNotes(gateways, asked).map((gateway) => [gateway.entry_id, gateway]));
      } catch (err) {
        window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
        // The next attempt may work.
      }
      if (check !== this._latest) return;
      if (fresh.size) {
        this._gateways = this._gateways.map((gateway) => fresh.get(gateway.entry_id) || gateway);
        this._forgetDays();
        this._render();
      }
      this._follow(check, attempt + 1);
    }, RETRY_MS);
  }

  get _devices() {
    return (this._gateways || []).flatMap((gateway) => gateway.devices || []);
  }

  /** Put the field behind the chosen view; from the second time on it moves there. */
  _slideViews(still = false) {
    const box = this._views;
    const open = box.querySelector("[aria-current]");
    if (!open || !open.offsetWidth) {
      box.classList.remove("slide", "moving");
      box.dataset.field = "";
      return;
    }
    const at = `${open.offsetLeft} ${open.offsetWidth}`;
    if (box.dataset.field === at) return;
    if (!box.dataset.watched) {
      box.dataset.watched = "yes";
      // A box that changes its width takes the field along, without a move.
      new ResizeObserver(() => this._slideViews(true)).observe(box);
    }
    box.dataset.field = at;
    const placed = box.classList.contains("slide");
    box.classList.add("slide");
    box.classList.toggle("moving", placed && !still);
    box.style.setProperty("--field-left", `${open.offsetLeft}px`);
    box.style.setProperty("--field-width", `${open.offsetWidth}px`);
  }

  _render() {
    const texts = this._texts;
    const reception = this._view === RECEPTION && !this._views.hidden;
    const [list, signal] = this._views.children;
    if (reception) { signal.setAttribute("aria-current", "page"); list.removeAttribute("aria-current"); }
    else { list.setAttribute("aria-current", "page"); signal.removeAttribute("aria-current"); }
    requestAnimationFrame(() => this._slideViews());
    this._list.hidden = reception;
    this._receptionBox.hidden = this._daysBox.hidden = !reception;
    if (reception) this._showDays();
    this._main.classList.toggle("wide", reception);
    if (reception) this._showReception();
    else this._receptionBox.replaceChildren();
    this._passCalm();
    this._button.textContent = this._running ? texts.checking : texts.again;
    this._button.disabled = this._running;
    this._button.classList.toggle("waiting", this._running);
    this._again.disabled = this._running;
    this._again.classList.toggle("turning", this._running);
    this._again.setAttribute("aria-label", this._running ? texts.checking : texts.again);
    this._state.textContent = this._error ? texts.failed : "";
    this._state.hidden = !this._error;
    const devices = this._devices;
    // The start page leads to the devices of one status.
    if (this._wanted && this._gateways) {
      this._filter = this._wanted;
      this._wanted = null;
    }
    if (this._filter && !devices.some((device) => matches(device, this._filter))) this._filter = null;
    if (this._kind && !devices.some((device) => device.kind === this._kind)) this._kind = null;
    this._findHint.hidden = this._filter !== FIND;
    this._search.hidden = !devices.length;
    // Whoever looks for one device only needs the search.
    this._filters.hidden = !devices.length || this._filter === FIND;
    if (this._add) this._add.hidden = reception || this._filter === FIND;
    const button = (status, count, label) => {
      const node = el("button", { onclick: () => { this._filter = status; this._render(); } });
      if (status === ACCEPTED) node.append(el("ha-icon", { icon: "mdi:check-all", "aria-hidden": "true" }));
      else if (status) node.append(icon(status));
      node.append(`${count} ${label}`);
      node.setAttribute("aria-pressed", String(this._filter === status));
      node.dataset.status = status || "all";
      return node;
    };
    const focused = this.shadowRoot.activeElement?.dataset.status;
    this._filters.replaceChildren(button(null, devices.length, texts.all), ...STATUSES
      .map((status) => [status, devices.filter((device) => device.status === status).length])
      .filter(([, count]) => count)
      .map(([status, count]) => button(status, count, status === "problem" && count !== 1 ? texts.problems : texts.status[status])));
    const accepted = devices.filter(hasAccepted).length;
    if (accepted) this._filters.append(button(ACCEPTED, accepted, texts.accept.filter));
    const kinds = KINDS.map((kind) => [kind, devices.filter((device) => device.kind === kind).length])
      .filter(([, count]) => count);
    const focusedKind = this.shadowRoot.activeElement?.dataset.kind;
    // The types stay folded until somebody asks for them, so the devices come sooner.
    const shown = this._kindsOpen || Boolean(this._kind);
    if (kinds.length > 1) {
      const toggle = el("button", { className: "more", "aria-expanded": String(shown), onclick: () => {
        this._kindsOpen = !shown;
        if (shown) this._kind = null;
        this._render();
      } }, el("ha-icon", { icon: "mdi:filter-variant", "aria-hidden": "true" }), texts.by_kind,
      el("ha-icon", { className: "fold", icon: "mdi:chevron-down", "aria-hidden": "true" }));
      toggle.dataset.status = "kinds";
      this._filters.append(toggle);
    }
    if (focused) this._filters.querySelector(`[data-status=${focused}]`)?.focus();
    this._kinds.hidden = kinds.length < 2 || !shown || this._filter === FIND;
    this._kinds.classList.toggle("opening", Boolean(this._kindsOpen) && !this._kindsShown);
    this._kindsShown = shown;
    this._kinds.replaceChildren(...kinds.map(([kind, count]) => {
      const node = el("button", { onclick: () => { this._kind = this._kind === kind ? null : kind; this._render(); } },
        el("ha-icon", { icon: KIND_ICONS[kind], "aria-hidden": "true" }), `${texts.kinds[kind]} (${count})`);
      node.setAttribute("aria-pressed", String(this._kind === kind));
      node.dataset.kind = kind;
      return node;
    }));
    if (focusedKind) this._kinds.querySelector(`[data-kind=${focusedKind}]`)?.focus();
    this._renderResult();
  }

  _renderResult() {
    const texts = this._texts;
    if (!this._gateways) {
      this._result.replaceChildren();
      return;
    }
    if (!this._gateways.length) {
      this._result.replaceChildren(el("div", { className: "card" }, texts.no_gateway));
      return;
    }
    // Somebody may be writing a note while the page is drawn again.
    const { dataset, selectionStart, selectionEnd } = this.shadowRoot.activeElement || {};
    this._words = new WeakMap();
    this._rooms = [];
    this._result.replaceChildren(...this._gateways.map((gateway) => this._gateway(gateway)));
    this._find();
    this._showLive();
    if (!dataset?.note) return;
    const field = [...this._result.querySelectorAll("textarea")].find((node) => node.dataset.note === dataset.note);
    field?.focus();
    field?.setSelectionRange(selectionStart, selectionEnd);
  }

  /** What Home Assistant has for each device, by the ID of the device there: its outputs and what it measures. */
  _outputs() {
    const entities = this._hass.entities || {};
    if (this._outputsOf !== entities) {
      this._outputsOf = entities;
      this._byDevice = new Map();
      for (const entity of Object.values(entities)) {
        if (!entity.device_id) continue;
        const domain = entity.entity_id.split(".")[0];
        const own = entity.platform === "opus_greennet";
        // Its own outputs, and a switch that Home Assistant shows as a light. Settings are no outputs.
        const output = !entity.entity_category && ((own && ["light", "switch", "cover"].includes(domain))
          || (domain === "light" && entity.platform === "switch_as_x"));
        if (!output && !own) continue;
        if (!this._byDevice.has(entity.device_id)) this._byDevice.set(entity.device_id, { outputs: [], senses: [], events: [], values: [] });
        const found = this._byDevice.get(entity.device_id);
        if (output) found.outputs.push(entity.entity_id);
        if (output && own) found.enabled = true;
        if (output) continue;
        if (domain === "event") found.events.push(entity.entity_id);
        else if (domain === "climate" || (domain === "sensor" && !entity.entity_category)) found.values.push(entity.entity_id);
        // Water of the last days is no water now.
        else if (domain === "binary_sensor" && entity.translation_key !== "past_leak_detection" && (!entity.entity_category || entity.translation_key?.startsWith("handle_"))) found.senses.push(entity.entity_id);
      }
    }
    return this._byDevice;
  }

  /** What a detector, a meter or a heating tells right now; undefined for any other device. */
  _sensedBy(id, symbol) {
    const texts = this._texts.live;
    const found = this._outputs().get(id);
    if (!found) return null;
    const known = (list) => list.map((entity) => this._hass.states[entity])
      .filter((state) => state && !["unavailable", "unknown"].includes(state.state));
    const value = (state, number = state.state) => `${new Intl.NumberFormat(this._numberLanguage, { maximumFractionDigits: 1 })
      .format(Number(number))} ${state.attributes.unit_of_measurement || ""}`.trim();
    // A set, feed or outdoor temperature is not the one of the room.
    const measured = (what) => known(found.values).find((state) => state.attributes.device_class === what && Number.isFinite(Number(state.state))
      && !/setpoint|feed|outdoor/.test(this._hass.entities[state.entity_id]?.translation_key || ""));
    let contact = null;
    if (MEASURES.includes(symbol)) {
      // Some of these also have a detector for water or a contact.
      const on = known(found.senses).filter((state) => state.state === "on").map((state) => state.attributes.device_class);
      if (on.includes("moisture")) return ["alarm leak", 1, "mdi:water-alert", texts.leak, true, "waves"];
      contact = symbol === "multisensor" && known(found.senses).find((state) => state.attributes.device_class === "opening");
    }
    if (symbol === "wind" && known(found.senses).some((state) => state.state === "on" && state.attributes.device_class === "safety")) {
      return ["alarm wind", 1, "mdi:weather-windy", texts.wind, true, "waves"];
    }
    if (SENSES[symbol]) {
      const sensors = known(found.senses).filter((state) => SENSES[symbol].includes(state.attributes.device_class));
      if (!sensors.length) return null;
      const on = sensors.filter((state) => state.state === "on");
      if (["handle", "contact"].includes(symbol)) {
        // A window handle has a sensor of its own for each position.
        const tilted = on.length > 0 && on.every((state) => this._hass.entities[state.entity_id]?.translation_key === "handle_tilt");
        return on.length ? [`ajar${tilted ? " tilted" : ""}`, 1, null, tilted ? texts.tilted : texts.open, true, this._isDoor(id, symbol) ? "door" : "window"] : ["", 1, null, texts.closed, false, "tick"];
      }
      if (symbol === "motion") return on.length ? ["senses", 1, null, texts.motion, true, "waves"] : ["", 1, null, texts.still, false];
      return on.length ? [`alarm ${symbol}`, 1, null, texts[symbol], true, symbol === "smoke" ? "smoke" : "waves"] : null;
    }
    if (symbol === "input") {
      const inputs = known(found.senses);
      if (!inputs.length) return null;
      return inputs.some((state) => state.state === "on") ? ["on", 1, null, texts.on, true] : ["", 1, null, texts.off, false];
    }
    if (["meter", "clamp"].includes(symbol)) {
      // Most clamps only tell the current, some of them per phase.
      const currents = known(found.values).filter((state) => state.attributes.device_class === "current" && Number.isFinite(Number(state.state)));
      const power = measured("power") || currents.toSorted((a, b) => Number(b.state) - Number(a.state))[0];
      if (!power) return null;
      const draws = Number(power.state) > 0;
      return [draws ? "draws" : "", 1, null, this._fill(texts.draws, { value: value(power) }), draws];
    }
    if ([...HEATS, ...MEASURES].includes(symbol)) {
      const warm = [...HEATS, "panel", "temperature"].includes(symbol) && this._isWarm(id, symbol);
      // Several heating circuits at one actuator have no temperature in common.
      const circuits = this._circuits(id);
      const sensor = circuits.length > 1 ? null : measured("temperature");
      const climate = known(found.values).find((state) => Number.isFinite(state.attributes.current_temperature));
      const degrees = climate ? value({ attributes: { unit_of_measurement: this._hass.config?.unit_system?.temperature } }, climate.attributes.current_temperature)
        : sensor && value(sensor);
      const more = MEASURES.includes(symbol) ? ["humidity", "illuminance"].map(measured).filter(Boolean).map((state) => value(state)) : [];
      const open = contact?.state === "on";
      const text = [contact && (open ? texts.open : texts.closed), degrees, ...more, warm && HEATS.includes(symbol) && texts.warm,
        circuits.length > 1 && circuits.some((state) => ["on", "off"].includes(state)) && this._fill(texts.some, { on: circuits.filter((state) => state === "on").length, all: circuits.length })].filter(Boolean).join(" · ");
      if (open) return ["ajar", 1, null, text, true, "window"];
      const valve = symbol === "valve" && warm ? known(found.values).find((state) => this._hass.entities[state.entity_id]?.translation_key === "valve_position") : null;
      const share = valve && Number(valve.state) > 0 ? Math.min(100, Math.max(1, Math.round(Number(valve.state)))) : null;
      return text || warm ? [warm ? "warm" : "", share === null ? 1 : Math.max(.25, share / 100),
        // The air that rises is drawn, so the radiator goes without.
        warm && symbol === "valve" ? "mdi:radiator-disabled" : null, text, warm,
        warm && HEATS.includes(symbol) ? "warmth" : null, share === null ? null : String(share)] : null;
    }
    return undefined;
  }

  /** Whether a contact or handle is on a door: its name says so, or Home Assistant shows it as one. */
  _isDoor(id, symbol) {
    if (!["handle", "contact"].includes(symbol)) return false;
    const name = this._devices.find((device) => device.registry_id === id)?.name || "";
    if (/fenster|window/i.test(name)) return false;
    return DOOR.test(name) || (this._outputs().get(id)?.senses || [])
      .some((entity) => ["door", "garage_door"].includes(this._hass.states[entity]?.attributes.device_class));
  }

  /** What an alarm system on an actuator does; undefined if there is none. */
  _alarmOf(id) {
    const alarms = this._devices.find((device) => device.registry_id === id)?.alarm_entities || [];
    if (!alarms.length) return undefined;
    const texts = this._texts.live;
    const states = alarms.map((entity) => this._hass.states[entity]?.state);
    // It wakes the house, so it counts before all other outputs.
    if (states.includes("on")) return ["alarm siren", 1, "mdi:alarm-light", texts.siren, true, "siren"];
    // Another output that is on must not look like a siren that is on.
    const switches = (this._outputs().get(id)?.outputs || []).filter((entity) => this._hass.entities[entity].platform === "opus_greennet");
    const others = switches.filter((entity) => !alarms.includes(entity) && this._hass.states[entity]?.state === "on").length;
    if (others) return ["", 1, null, this._fill(texts.some, { on: others, all: switches.length }), false];
    return states.includes("off") ? ["", 1, null, texts.quiet, false] : null;
  }

  /** What each heating circuit of an actuator reports. */
  _circuits(id) {
    return (this._outputs().get(id)?.values || []).filter((entity) => this._hass.entities[entity]?.translation_key === "channel_circuit_state")
      .map((entity) => this._hass.states[entity]?.state);
  }

  /** Whether a heating heats, or for a thermostat, one in its room. */
  _isWarm(id, symbol) {
    const heats = (device) => {
      const values = this._outputs().get(device.registry_id)?.values || [];
      const states = values.map((entity) => this._hass.states[entity]).filter(Boolean);
      // A device that cannot be reached tells nothing about now.
      if (states.length && states.every((state) => state.state === "unavailable")) return false;
      // The valve of a radiator and the load of an electric heating are newer than the last check.
      const names = { valve: ["valve_position"], heating: ["load", "power"] }[device.symbol] || [];
      const tells = names.flatMap((name) => values.filter((entity) => this._hass.entities[entity]?.translation_key === name));
      if (tells.length) return Number.parseFloat(tells.map((entity) => this._hass.states[entity]?.state).find((state) => Number.isFinite(Number.parseFloat(state)))) > 0;
      const circuits = this._circuits(device.registry_id);
      if (circuits.length) {
        // In summer the same circuits can cool.
        return circuits.includes("on") && !values.some((entity) => this._hass.entities[entity]?.translation_key === "heater_mode" && this._hass.states[entity]?.state === "cooling");
      }
      const action = states.map((state) => state.attributes.hvac_action).find(Boolean);
      return action ? action === "heating" : device.heating?.warm === true;
    };
    const device = this._devices.find((one) => one.registry_id === id);
    if (!device) return false;
    if (HEATS.includes(symbol)) return heats(device);
    return Boolean(device.room) && this._devices.some((other) => other.room === device.room && HEATS.includes(other.symbol)
      // An actuator with several circuits heats other rooms than the one it hangs in.
      && this._circuits(other.registry_id).length < 2 && heats(other));
  }

  /** The moving part on the tile of a device. */
  _moving(what) {
    const draw = (tag, attributes, ...children) => {
      const node = document.createElementNS(SVG, tag);
      for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
      node.append(...children);
      return node;
    };
    const late = (node, ms) => { node.style.setProperty("--late", `${ms}ms`); return node; };
    const waves = () => [0, -700, -1400].map((ms) => late(el("span", { className: "wave" }), ms));
    if (what === "slats") {
      const slats = draw("g", { class: "travel" }, ...[-6, 0, 6, 12, 18, 24].map((y) => draw("rect", { x: 5, y: y + 1, width: 14, height: 3.6, rx: 1 })));
      return [draw("svg", { class: "slats extra", viewBox: "0 0 24 24", "aria-hidden": "true" }, draw("rect", { class: "pane", x: 4, y: 4, width: 16, height: 16, rx: 1.5 }),
        draw("svg", { x: 0, y: 4.6, width: 24, height: 14.8, viewBox: "0 4.6 24 14.8" }, slats))];
    }
    if (["window", "door"].includes(what)) return [el("span", { className: `window extra${what === "door" ? " entry" : ""}` }, el("span"))];
    if (what === "waves") return waves();
    if (what === "tick") return [el("span", { className: "tick extra" }, el("ha-icon", { icon: "mdi:check", "aria-hidden": "true" }))];
    if (what === "siren") return [...waves(), el("span", { className: "beam extra" })];
    if (what === "smoke") {
      return [...waves(), draw("svg", { class: "fumes extra", viewBox: "0 0 36 44", "aria-hidden": "true" },
        ...[[9, 7, 0], [18, 8, -900], [26, 6, -1800], [15, 6, -2700]].map(([cx, r, ms]) => late(draw("circle", { cx, cy: 34, r }), ms)))];
    }
    if (what === "warmth") {
      return [draw("svg", { class: "rising extra", viewBox: "0 0 32 26", "aria-hidden": "true" },
        ...[[6, 0], [16, -800], [26, -1600]].map(([x, ms]) => late(draw("path", { d: `M${x} 24 q-5 -5 0 -10 t0 -10` }), ms)))];
    }
    return [];
  }

  /** A short wave where a button was just pressed, and a gentle one where a new value came in. */
  _showPresses(before) {
    if (!before || !this._result || this.hasAttribute("calm")) return;
    for (const tile of this._result.querySelectorAll(".tile[data-device]")) {
      const found = this._outputs().get(tile.dataset.device);
      if (!found) continue;
      const news = (entity) => {
        const [was, now] = [before[entity], this._hass.states[entity]];
        // The first state after a restart is no press.
        return was && now && was.state !== now.state && was.state !== "unavailable" && !["unavailable", "unknown"].includes(now.state);
      };
      const pressed = found.events.some(news);
      if (!pressed && !(MEASURES.includes(tile.dataset.symbol) && found.values.some(news))) continue;
      tile.querySelector(".wave.once")?.remove();
      const wave = el("span", { className: `wave once${pressed ? "" : " soft"}` });
      wave.addEventListener("animationend", () => wave.remove());
      tile.append(wave);
    }
  }

  /** What a device is doing right now: [classes of its tile, level, icon, text, lively, what moves, percent on its sign]. */
  /** Whether the device, or every output of an actuator, is disabled in Home Assistant. Such an entity is not in the list at all. */
  _isDisabled(id, kind, symbol) {
    if (this._hass.devices?.[id]?.disabled_by) return true;
    return (["light", "switch", "cover"].includes(kind) || symbol === "siren") && this._outputs().size > 0 && !this._outputs().get(id)?.enabled;
  }

  _liveOf(id, kind, symbol) {
    const texts = this._texts.live;
    if (this._isDisabled(id, kind, symbol)) return ["disabled", 1, null, texts.disabled, false];
    const sensed = this._sensedBy(id, symbol);
    if (sensed !== undefined) return sensed;
    const raised = this._alarmOf(id);
    if (raised !== undefined) return raised;
    const found = this._outputs().get(id) || { outputs: [] };
    const states = found.outputs.map((entity) => this._hass.states[entity])
      .filter((state) => state && !["unavailable", "unknown"].includes(state.state));
    if (kind === "cover") {
      const covers = states.filter((state) => state.entity_id.startsWith("cover."));
      if (!covers.length) return null;
      // Several blinds on one device: one that moves shows, and it is closed only if all are.
      const cover = covers.find((state) => ["opening", "closing"].includes(state.state)) || covers[0];
      // Several of them have one number only if all are open equally far.
      const positions = new Set(covers.map((state) => state.attributes.current_position));
      const position = positions.size === 1 ? cover.attributes.current_position : undefined;
      const moving = ["opening", "closing"].includes(cover.state);
      const shut = covers.every((state) => state.state === "closed" || state.attributes.current_position === 0);
      const text = moving ? texts[cover.state] : shut ? texts.closed
        : Number.isFinite(position) && position < 100 ? this._fill(texts.position, { percent: Math.round(position) }) : texts.open;
      // How far it is open stands on its sign. On the way the reported position may still be the old one.
      const figure = !moving && Number.isFinite(position) ? String(Math.round(position)) : null;
      return [moving ? `moving ${cover.state === "opening" ? "upward" : "downward"}` : shut ? "off" : "", 1, shut || figure !== null ? "mdi:window-shutter" : "mdi:window-shutter-open", text, moving, moving ? "slats" : null, figure];
    }
    if (!["light", "switch"].includes(kind) || !states.length) return null;
    // A switch that is shown as a light counts once, as the light.
    const lights = states.filter((state) => state.entity_id.startsWith("light."));
    const outputs = lights.length ? lights : states.filter((state) => state.entity_id.startsWith("switch."));
    if (!outputs.length) return null;
    const on = outputs.filter((state) => state.state === "on");
    // A lamp at a switching actuator is shown as one, also while it is off.
    const bulb = lights.length && symbol === "switch" ? KIND_ICONS.light : null;
    if (!on.length) return ["off", 1, bulb, texts.off, false];
    const brightness = Math.max(...on.map((state) => state.attributes.brightness ?? 255));
    const percent = Math.max(1, Math.round(brightness / 2.55));
    const text = on.length < outputs.length ? this._fill(texts.some, { on: on.length, all: outputs.length })
      : lights.length && percent < 100 ? this._fill(texts.level, { percent }) : texts.on;
    // A lamp that is on is yellow, anything else that is on blue. Red is left to alarms.
    const tone = kind === "light" || lights.length ? "lit" : "on";
    // Only a dimmer tells how bright it is.
    const dimmed = lights.length > 0 && on.some((state) => Number.isFinite(state.attributes.brightness));
    return [tone, Math.max(.25, brightness / 255), bulb, text, true, null, dimmed ? String(percent) : null];
  }

  /** Show on each device what it is doing, without drawing the list again. */
  _showLive() {
    if (!this._hass?.states || !this._result) return;
    for (const tile of this._result.querySelectorAll(".tile[data-device]")) {
      const { device, kind, symbol } = tile.dataset;
      const now = device ? this._liveOf(device, kind, symbol) : null;
      const key = JSON.stringify(now);
      if (tile.dataset.live === key) continue;
      const before = tile.dataset.live;
      tile.dataset.live = key;
      const [tone, level, name, text, lively, moves, figure] = now || ["", 1, null, "", false];
      tile.classList.remove("lit", "on", "off", "disabled", "moving", "upward", "downward", "turned", "ajar", "tilted", "senses", "alarm", "smoke", "leak", "draws", "warm", "siren");
      tile.querySelectorAll(".extra, .wave:not(.once)").forEach((node) => node.remove());
      tile.append(...this._moving(moves));
      tile.classList.toggle("figure", Boolean(figure));
      // The words next to it say the same.
      if (figure) tile.append(el("span", { className: "percent extra", "aria-hidden": "true" }, el("b", {}, figure), " %"));
      if (tone) tile.classList.add(...tone.split(" "));
      tile.style.setProperty("--level", String(level));
      tile.firstElementChild.setAttribute("icon", name || (device && this._isDoor(device, symbol) ? "mdi:door" : SYMBOL_ICONS[symbol]) || KIND_ICONS[kind]);
      const word = tile.parentElement.querySelector(".live");
      word.textContent = text;
      word.classList.toggle("active", lively);
      word.classList.toggle("alarm", tone.startsWith("alarm"));
      // Only a change that happens while the user looks is shown with a little jump.
      const was = tile.dataset.tone;
      tile.dataset.tone = tone;
      // A lamp that gets brighter or a blind on its way does not jump again.
      if (before !== undefined && now && !tone.startsWith("moving") && was !== tone) {
        void tile.offsetWidth;
        tile.classList.add("turned");
      }
    }
  }

  _gateway(gateway) {
    const texts = this._texts;
    const section = el("section", { className: "gateway" });
    if (this._gateways.length > 1 || !gateway.devices) section.append(el("h2", {}, gateway.title));
    if (!gateway.devices) {
      section.append(el("div", { className: "card device" }, icon("unknown"), el("p", {}, texts.reasons[gateway.reason])));
      return section;
    }
    section.append(el("p", { className: "muted" },
      this._fill(texts.checked, { when: this._time(gateway.checked_at) })));
    if (!gateway.devices.length) {
      section.append(el("div", { className: "card" }, texts.no_devices));
      return section;
    }
    if (gateway.devices.every((device) => device.status === "ok")) {
      section.append(el("div", { className: "card device" }, icon("ok"), el("p", {}, texts.all_good)));
    }
    const shown = gateway.devices.filter((device) => (!this._filter || matches(device, this._filter))
      && (!this._kind || device.kind === this._kind));
    // By room, those without one at the end; inside a room what stands out comes first.
    const rooms = [...new Set(shown.map((device) => device.room || ""))]
      .sort((a, b) => (!a) - (!b) || a.localeCompare(b, this._numberLanguage));
    for (const room of rooms) {
      const heading = el("h3", {}, room || texts.no_room);
      const cards = shown.filter((device) => (device.room || "") === room).map((device) => {
        const card = this._device(gateway, device);
        this._words.set(card, [device.name, device.gateway_name, device.room, device.device_id, device.note, device.outputs || ""]
          .map((text) => text.toLowerCase()));
        return card;
      });
      this._rooms.push([section, heading, cards]);
      section.append(heading, ...cards);
    }
    section.append(el("p", { className: "muted nothing", hidden: true }, texts.no_match));
    return section;
  }

  /** Show what fits the search. The cards stay as they are, so typing does not draw the list again. */
  _find() {
    const query = this._search.value.trim().toLowerCase();
    const found = new Set();
    for (const [section, heading, cards] of this._rooms) {
      for (const card of cards) card.hidden = !this._words.get(card).some((text) => text.includes(query));
      heading.hidden = cards.every((card) => card.hidden);
      if (!heading.hidden) found.add(section);
    }
    for (const node of this._result.querySelectorAll(".nothing")) node.hidden = found.has(node.parentElement);
  }

  /** Where the user can go on with this device. */
  _actions(gateway, device, key) {
    const texts = this._texts.actions;
    const listed = !device.findings.some(({ code }) => code === "not_listed" || code === "not_added");
    const links = this._url("links");
    const actions = [
      device.findable && listed && ["mdi:lightbulb-on-outline", texts.find, () => this._askToFind(key)],
      device.kind === "cover" && listed && ["mdi:window-shutter", texts.blinds, this._url("blind-times")],
      device.actuator && listed && ["mdi:content-copy", texts.copy, this._url("backup", "/copy")],
      device.actuator && ["mdi:swap-horizontal", texts.replace, this._url("backup", "/replace")],
      links && listed && ["mdi:gesture-tap-button", texts.links, `${links}?search=${encodeURIComponent(device.name)}&gateway=${encodeURIComponent(gateway.entry_id)}`],
      device.registry_id && ["mdi:open-in-new", this._texts.open, `/config/devices/device/${encodeURIComponent(device.registry_id)}`],
    ].filter((action) => action && action[2]);
    if (!actions.length) return null;
    return el("nav", { className: "actions", "aria-label": texts.label }, ...actions.map(([name, text, target]) => {
      const content = [el("ha-icon", { icon: name, "aria-hidden": "true" }), text];
      return typeof target === "string" ? this._link(target, {}, ...content)
        : el("button", { type: "button", onclick: target }, ...content);
    }));
  }

  // -- find ---------------------------------------------------------------------

  /** Ask before the device is switched briefly. */
  _askToFind(key) {
    if (!this._finds.get(key)?.running) this._finds.set(key, {});
    this._drawFind(key, true);
  }

  /** Draw the question or the answer of one device again; the rest of the list stays as it is. */
  _drawFind(key, focus = false) {
    for (const box of this._result.querySelectorAll(".finding")) {
      if (box.dataset.find !== key) continue;
      box.draw();
      if (!focus) continue;
      (box.querySelector("button:not(:disabled)") || box).focus({ preventScroll: true });
      box.scrollIntoView({ block: "nearest" });
    }
  }

  /** The question whether to switch the device briefly, and how that ended. */
  _findBox(gateway, device, key) {
    const texts = this._texts.finding;
    const box = el("div", { className: "finding", tabIndex: -1 });
    box.dataset.find = key;
    const button = (text, onclick, className = "again") => el("button", { type: "button", className, onclick }, text);
    const outputs = device.find_outputs || [];
    const nameOf = ({ channel, name }) => name || this._fill(texts.output, { channel: channel + 1 });
    // Named by its output only where there are several.
    const go = (output) => button(output.name || outputs.length > 1 ? this._fill(texts.go_output, { output: nameOf(output) }) : texts.go,
      () => this._switchBriefly(gateway, device, key, output), "run");
    // Something that is never to be switched is kept out in the settings of the integration.
    const exclude = this._link(INTEGRATION_URL, {}, texts.exclude);
    const close = (text) => button(text, () => { this._finds.delete(key); box.draw(); });
    box.draw = () => {
      const find = this._finds.get(key);
      box.hidden = !find;
      if (!find) { box.replaceChildren(); return; }
      if (find.running) {
        box.replaceChildren(el("p", { className: "waiting", role: "status" }, texts.running));
      } else if (find.text) {
        box.replaceChildren(el("p", { role: "status" }, find.text),
          el("div", { className: "buttons" }, button(texts.again, () => this._askToFind(key)), close(texts.close)));
      } else if (!outputs.length) {
        box.replaceChildren(el("p", { role: "status" }, texts.none), el("div", { className: "buttons" }, close(texts.close)));
      } else {
        const where = device.room ? `${device.name} (${device.room})` : device.name;
        box.replaceChildren(el("strong", {}, this._fill(texts.ask, { name: where })), el("p", {}, texts.text),
          el("p", { className: "muted" }, texts.careful),
          el("div", { className: "buttons" }, ...outputs.map(go), close(texts.cancel)), el("p", { className: "muted" }, exclude));
      }
    };
    box.draw();
    return box;
  }

  /** Once per tap and never again by itself: after a lost answer nobody knows what was switched. */
  async _switchBriefly(gateway, device, key, { channel }) {
    if (this._finds.get(key)?.running) return;
    const find = { running: true };
    this._finds.set(key, find);
    this._drawFind(key, true);
    try {
      const { result } = await this._hass.connection.sendMessagePromise(
        { type: COMMAND_FIND, entry_id: gateway.entry_id, device_id: device.device_id, channel });
      find.text = this._texts.finding.result[result] || this._texts.finding.cut_off;
    } catch (err) {
      window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
      find.text = err?.code === "not_found" ? this._texts.finding.result.find_unsupported : this._texts.finding.cut_off;
    }
    find.running = false;
    this._drawFind(key);
  }

  _device(gateway, device) {
    const texts = this._texts;
    const key = `${gateway.entry_id}|${device.device_id}`;
    const body = el("div", { className: "body" });
    // Most cards are never opened: what is inside is built when a card opens.
    const fill = () => {
      if (body.childElementCount) return;
      if (device.findings.length) {
        body.append(el("ul", {}, ...device.findings.map((finding) => {
          const [what, todo] = texts.findings[finding.code];
          return el("li", { className: finding.accepted ? "accepted" : "" }, el("strong", {}, this._fill(what, finding.values)), " ", this._fill(todo, finding.values),
            finding.accepted ? el("span", { className: "done" }, el("ha-icon", { icon: "mdi:check", "aria-hidden": "true" }),
              texts.accept.done) : null);
        })));
        const accept = this._acceptBox(gateway, device, key);
        if (accept) body.append(accept);
      } else {
        body.append(el("p", {}, device.status === "unknown" ? texts.unknown_text : texts.ok_text));
      }
      const actions = this._actions(gateway, device, key);
      if (actions) body.append(actions);
      if (device.findable) {
        const box = this._findBox(gateway, device, key);
        // Whoever came to find a device sees the question first.
        if (this._filter === FIND) body.prepend(box);
        else body.append(box);
      }
      // A device that was not taken over yet cannot have a note.
      if (device.actuator || device.note) body.append(this._note(gateway, device));
      body.append(el("h4", {}, texts.more));
      if (["light", "switch", "cover"].includes(device.kind)) body.append(this._usage(gateway, device));
      body.append(this._details(gateway, device));
      // The gateway keeps nothing on a device it does not list.
      if (!device.findings.some(({ code }) => code === "not_listed" || code === "not_added")) {
        body.append(this._lastDays(gateway, device), this._log(gateway, device));
      }
    };
    if (this._open.has(key)) fill();
    const kind = KIND_ICONS[device.kind] ? device.kind : "unknown";
    const symbol = device.symbol !== "unknown" && SYMBOL_ICONS[device.symbol] ? device.symbol : kind;
    // What stands out is named without opening the card.
    const finding = openFindings(device)[0] || device.findings.find((item) => !item.accepted);
    const first = finding && this._fill(texts.findings[finding.code][0], finding.values);
    // The sign says it is a switching actuator; that line would stand below half of all names.
    const about = [device.outputs, symbol !== "switch" && (texts.symbols[symbol] || texts.kind[kind]), first,
      !finding && hasAccepted(device) && texts.accept.done, device.note].filter(Boolean).join(" · ");
    const state = el("span", { className: `state ${device.status}` }, icon(device.status),
      el("span", {}, texts.status[device.status]));
    const card = el("details", { className: "card device", open: this._open.has(key) },
      el("summary", {},
        el("span", { className: "tile", "data-device": device.registry_id || "", "data-kind": kind, "data-symbol": symbol },
          el("ha-icon", { icon: SYMBOL_ICONS[symbol], "aria-hidden": "true" })),
        el("span", { className: "tight" }, el("span", { className: "name" }, device.name, el("span", { className: "live" })),
          about && el("span", { className: "muted" }, about)),
        state, el("ha-icon", { className: "fold", icon: "mdi:chevron-down", "aria-hidden": "true" })),
      body);
    // Before the card opens, so that it unfolds with its content.
    let asks = false;
    card.firstElementChild.addEventListener("click", () => {
      fill();
      // Whoever came to find a device is asked right away, but not by a list that is drawn again.
      asks = this._filter === FIND && !card.open && !this._finds.has(key);
    });
    card.addEventListener("toggle", () => {
      if (card.open) fill();
      // Only the open card can show the question and take the focus.
      if (card.open && asks) this._askToFind(key);
      asks = false;
      if (card.open) this._open.add(key);
      else this._open.delete(key);
    });
    return card;
  }

  /** Tick off what stands out, or take that back. A fault cannot be ticked off. */
  _acceptBox(gateway, device, key) {
    const texts = this._texts.accept;
    const open = openFindings(device);
    const can = open.length > 0 && open.every((finding) => finding.acceptable);
    const done = hasAccepted(device);
    if (!can && !done) return null;
    const button = (text, accept, className) => el("button", { type: "button", className,
      disabled: this._saving.has(key), onclick: () => this._accept(gateway, device, key, accept) }, text);
    return el("div", { className: "note" },
      el("div", { className: "buttons" }, can ? button(texts.button, true, "run") : null,
        done ? button(texts.undo, false, "again") : null),
      can ? el("p", { className: "muted" }, texts.hint) : null,
      this._notSaved === key ? el("p", { role: "alert" }, texts.not_saved) : null);
  }

  async _accept(gateway, device, key, accept) {
    if (this._saving.has(key)) return;
    this._saving.add(key);
    this._notSaved = null;
    this._renderResult();
    // What is ticked off already keeps the values it was ticked off with.
    const shown = device.findings.filter((finding) => finding.acceptable && (!accept || !finding.accepted));
    try {
      await this._hass.connection.sendMessagePromise({ type: COMMAND_ACCEPT, entry_id: gateway.entry_id,
        device_id: device.device_id, findings: accept ? shown.map(({ code, values }) => ({ code, values })) : [] });
      for (const finding of shown) finding.accepted = accept;
      // Without what is ticked off, the worst of the rest decides.
      const rest = openFindings(device).map((finding) => finding.status);
      device.status = STATUSES.find((status) => rest.includes(status)) || "ok";
    } catch (err) {
      window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
      this._notSaved = key;
    }
    this._saving.delete(key);
    if (!this._gateways) return;
    // The list was read again in the meantime, perhaps before this was saved.
    if (!this._gateways.some(({ devices }) => devices?.includes(device))) this._check();
    else this._render();
  }

  /** How long each output was on and how often it switched, since the counting began. */
  _usage(gateway, device) {
    const texts = this._texts.usage;
    const content = el("div", { className: "log" });
    const tile = (label, value) => el("div", { className: "way" }, label, el("strong", {}, value));
    for (const { channel, cover, seconds, switched } of device.usage) {
      // Counted from 1, as the entities and the radio log name the outputs.
      if (device.usage.length > 1) content.append(el("p", { className: "name" }, this._fill(texts.output, { channel: channel + 1 })));
      content.append(el("div", { className: "ways" },
        tile(cover ? texts.motor : texts.on, this._duration(seconds)),
        tile(cover ? texts.runs : texts.switched, switched.toLocaleString(this._numberLanguage))));
    }
    if (device.usage.length) {
      const since = device.usage.map((output) => output.since).sort()[0];
      const cover = device.usage.some((output) => output.cover);
      content.append(el("p", { className: "muted" },
        [this._fill(texts.since, { when: this._time(since) }), cover ? texts.motor_hint : texts.cycle, texts.gaps].join(" ")));
    } else {
      content.append(el("p", { className: "muted" }, texts.nothing));
    }
    const key = `${gateway.entry_id}|${device.device_id}`;
    const details = el("details", { open: this._usageOpen.has(key) }, el("summary", {}, texts.title), content);
    details.addEventListener("toggle", () => {
      if (details.open) this._usageOpen.add(key);
      else this._usageOpen.delete(key);
    });
    return details;
  }

  /** "12 minutes" or "1,234.5 hours" in the language of the page. */
  _duration(seconds) {
    if (seconds > 0 && seconds < 60) return this._texts.usage.short;
    const minutes = Math.floor(seconds / 60);
    const [value, unit] = minutes < 60 ? [minutes, "minute"] : [seconds / 3600, "hour"];
    return new Intl.NumberFormat(this._numberLanguage, { style: "unit", unit, unitDisplay: "long",
      maximumFractionDigits: value < 100 ? 1 : 0 }).format(value);
  }

  _details(gateway, device) {
    const texts = this._texts;
    const list = el("dl");
    const line = (label, value) => list.append(el("dt", {}, label), el("dd", {}, value));
    const age = (value) => (value ? this._fill(texts.ago,
      { time: this._time(value), ago: this._ago(value, gateway.checked_at) }) : texts.not_known);
    line(texts.by_kind, texts.symbols[device.symbol] || texts.kind[device.kind] || texts.kind.unknown);
    line(texts.contact, age(device.last_contact));
    line(texts.dbm, this._reception(device));
    if (device.actuator && !device.findings.some((finding) => finding.code === "not_listed")) {
      line(texts.settings, age(device.settings_read_at));
      line(texts.links, device.unknown.includes("links") ? texts.not_known : texts.links_age);
    }
    line(texts.device_id, device.device_id);
    if (device.gateway_name && device.gateway_name !== device.name) line(texts.gateway_name, device.gateway_name);
    const key = `${gateway.entry_id}|${device.device_id}`;
    const details = el("details", { open: this._unfolded.has(key) }, el("summary", {}, texts.details), list);
    details.addEventListener("toggle", () => {
      if (details.open) this._unfolded.add(key);
      else this._unfolded.delete(key);
    });
    if (device.unknown.length) {
      const names = device.unknown.map((name) => texts.unknown[name]).join(", ");
      details.append(el("p", { className: "muted" }, this._fill(texts.unknown.label, { list: names })));
    }
    const listedOnly = device.findings.some((finding) => finding.code === "not_added");
    if (!device.actuator && device.status !== "problem" && !listedOnly) {
      details.append(el("p", { className: "muted" }, texts.rare));
    }
    return details;
  }

  // -- note ---------------------------------------------------------------------

  /** What somebody wrote about the device, or the field for writing it. */
  _note(gateway, device) {
    const texts = this._texts.note;
    const key = `${gateway.entry_id}|${device.device_id}`;
    const box = el("div", { className: "note" });
    const button = (text, onclick, className = "again") => el("button", { type: "button", className, onclick }, text);
    const show = (focus) => {
      const draft = this._drafts.get(key);
      if (!draft) {
        const change = button(device.note ? texts.edit : texts.add, () => {
          this._drafts.set(key, { text: device.note });
          show(true);
        });
        box.replaceChildren(...[
          device.note ? el("div", { className: "text" }, el("strong", {}, `${texts.label}: `), device.note) : null,
          el("div", {}, change),
        ].filter(Boolean));
        if (focus) change.focus();
        return;
      }
      const field = el("textarea", { value: draft.text, maxLength: NOTE_LENGTH, disabled: Boolean(draft.saving),
        "aria-label": `${texts.label}: ${device.name}`, oninput: () => { draft.text = field.value; } });
      field.dataset.note = key;
      const save = button(texts.save, () => this._saveNote(gateway, device, key), "run");
      const cancel = button(texts.cancel, () => { this._drafts.delete(key); show(true); });
      save.disabled = cancel.disabled = Boolean(draft.saving);
      box.replaceChildren(...[
        field,
        el("p", { className: "muted" }, texts.hint),
        draft.failed ? el("p", { role: "status" }, texts.not_saved) : null,
        el("div", { className: "buttons" }, save, cancel),
      ].filter(Boolean));
      if (focus) field.focus();
    };
    show();
    return box;
  }

  async _saveNote(gateway, device, key) {
    const draft = this._drafts.get(key);
    draft.saving = true;
    draft.failed = false;
    this._renderResult();
    try {
      const { note } = await this._hass.connection.sendMessagePromise(
        { type: COMMAND_NOTE, entry_id: gateway.entry_id, device_id: device.device_id, note: draft.text });
      this._savedNotes.set(`${gateway.entry_id}|${device.device_id}`, { note, at: performance.now() });
      // The list may have been read again in the meantime, before this was saved.
      for (const { entry_id: entryId, devices } of this._gateways || []) {
        const shown = entryId === gateway.entry_id && devices?.find((item) => item.device_id === device.device_id);
        if (shown) shown.note = note;
      }
      if (this._drafts.get(key) === draft) this._drafts.delete(key);
    } catch (err) {
      window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
      draft.saving = false;
      draft.failed = true;
    }
    this._renderResult();
  }

  // -- reception over the last days ----------------------------------------------

  /** Ask anew the next time the days are shown. */
  _forgetDays() {
    clearTimeout(this._daysRetry);
    this._days = null;
    this._daysTries = 0;
  }

  /** What was counted for all devices, kept until it is forgotten, and the script that draws it. */
  _loadDays() {
    if (this._days) return this._days;
    clearTimeout(this._daysRetry);
    const mine = (async () => {
      const answer = await this._hass.connection.sendMessagePromise({ type: COMMAND_RECEPTION });
      await import(answer.module_url);
      return answer;
    })();
    this._days = mine;
    mine.then(({ missing }) => {
      if (this._days === mine && missing.length) this._retryDays(missing.join());
    }, (err) => {
      if (this._days !== mine) return;
      // A later attempt asks again.
      this._days = null;
      if (this._comesLater(err)) this._retryDays(null);
    });
    return mine;
  }

  /** While Home Assistant starts, the command does not exist yet. */
  _comesLater(err) {
    return err?.code === "unknown_command" && this._daysTries < RETRIES;
  }

  /** Ask again on its own while a gateway is missing; draw only when that changed. */
  _retryDays(before) {
    if (this._daysTries >= RETRIES || !this.isConnected) return;
    this._daysRetry = setTimeout(async () => {
      this._daysTries += 1;
      this._days = null;
      const mine = this._loadDays();
      // Without an answer the page says so, also after the last attempt.
      let now;
      try {
        now = (await mine).missing.join();
      } catch (err) {
        // Whether there is another attempt is decided where it is loaded.
        if (this._comesLater(err)) return;
      }
      if (this.isConnected && now !== before) this._render();
    }, RETRY_MS);
  }

  _drawDays(node, { gateways, missing }, device = null) {
    const trial = this._url("repeater-trial");
    node.show({ gateways, missing, device, trial: trial && ((text) => this._link(trial, {}, text)), german: this._texts === TEXTS.de, language: this._numberLanguage,
      dark: this._hass.themes?.darkMode });
  }

  /** All devices, above the drawing of the reception. */
  async _showDays() {
    const box = this._daysBox;
    const mine = this._loadDays();
    try {
      const answer = await mine;
      if (box !== this._daysBox || mine !== this._days) return;
      // Kept, so that what is unfolded stays unfolded.
      this._overview ??= document.createElement("opus-reception-days");
      if (this._overview.parentNode !== box) box.replaceChildren(this._overview);
      if (this._overview.shown === answer && this._overview.language === this._language) return;
      this._overview.shown = answer;
      this._overview.language = this._language;
      this._drawDays(this._overview, answer);
    } catch (err) {
      window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
      if (box !== this._daysBox || (this._days && mine !== this._days)) return;
      const later = this._comesLater(err);
      // What is there stays until the next attempt.
      if (later && box.childNodes.length) return;
      if (!later) console.error("Opus GreenNet: last days not loaded", err);
      box.replaceChildren(el("p", { className: "muted", role: "status" },
        later ? this._texts.days.loading : this._texts.days.no_answer));
    }
  }

  /** The last days of one device, loaded when they are unfolded. */
  _lastDays(gateway, device) {
    const texts = this._texts.days;
    const key = `${gateway.entry_id}|${device.device_id}`;
    const content = el("div", { className: "log" });
    const draw = async () => {
      if (!content.childNodes.length) content.append(el("p", { className: "muted waiting", role: "status" }, texts.loading));
      try {
        const answer = await this._loadDays();
        const node = document.createElement("opus-reception-days");
        this._drawDays(node, answer, { entry_id: gateway.entry_id, device_id: device.device_id });
        content.replaceChildren(node);
      } catch (err) {
        window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
        // Drawn anew when the answer is there.
        if (this._comesLater(err)) return;
        console.error("Opus GreenNet: last days not loaded", err);
        content.replaceChildren(el("p", { role: "status" }, texts.no_answer));
      }
    };
    const details = el("details", { open: this._daysOpen.has(key) }, el("summary", {}, texts.title), content);
    if (details.open) draw();
    details.addEventListener("toggle", () => {
      if (!details.open) this._daysOpen.delete(key);
      else if (!this._daysOpen.has(key)) {
        this._daysOpen.add(key);
        draw();
      }
    });
    return details;
  }

  // -- radio log ----------------------------------------------------------------

  /** What the gateway heard from the device and sent to it, read when it is opened. */
  _log(gateway, device) {
    const texts = this._texts.log;
    const key = `${gateway.entry_id}|${device.device_id}`;
    const content = el("div", { className: "log" });
    const show = () => content.replaceChildren(...this._logContent(this._logs.get(key), read, show));
    const read = async () => {
      const mine = { loading: true };
      this._logs.set(key, mine);
      show();
      let log;
      try {
        log = await this._hass.connection.sendMessagePromise(
          { type: COMMAND_TELEGRAMS, entry_id: gateway.entry_id, device_id: device.device_id });
      } catch (err) {
        window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
        log = { failed: true };
      }
      if (this._logs.get(key) !== mine) return;
      this._logs.set(key, log);
      // The page may have been drawn again in the meantime.
      if (content.isConnected) show();
      else this._renderResult();
    };
    const details = el("details", { open: this._logs.has(key) }, el("summary", {}, texts.title), content);
    if (details.open) show();
    details.addEventListener("toggle", () => {
      if (!details.open) this._logs.delete(key);
      else if (!this._logs.has(key)) read();
    });
    return details;
  }

  _logContent(log, read, show) {
    const texts = this._texts.log;
    if (log.loading) return [el("p", { className: "muted waiting", role: "status" }, texts.loading)];
    const again = el("button", { type: "button", className: "again", onclick: read }, texts.again);
    if (log.failed) return [el("p", { role: "status" }, texts.no_answer), el("div", {}, again)];
    if (!log.total) return [el("p", {}, texts.nothing), el("div", {}, again)];
    const ways = log.ways.map((way) => el("div", { className: "way" },
      el("strong", {}, texts.ways[way.level]), this._fill(texts.way, way)));
    const hide = el("input", { type: "checkbox", checked: this._queriesHidden,
      onchange: () => { this._queriesHidden = hide.checked; show(); } });
    const outputs = log.telegrams.some(({ functions }) => functions.some(({ channel }) => channel > 1));
    const isQuery = ({ sent, functions }) => sent && functions.some((item) => item.key === "query");
    const shown = log.telegrams.filter((telegram) => !this._queriesHidden || !isQuery(telegram));
    return [
      el("p", { className: "muted" }, this._fill(texts.since, { when: this._time(log.since) })),
      ways.length ? el("div", { className: "ways" }, ...ways) : null,
      el("div", { className: "row" }, el("label", {}, hide, texts.hide), again),
      log.total > log.telegrams.length ? el("p", { className: "muted" },
        this._fill(texts.newest, { shown: log.telegrams.length, total: log.total })) : null,
      shown.length ? el("ol", {}, ...shown.map((telegram) => this._telegram(telegram, outputs)))
        : el("p", {}, texts.only_queries),
    ].filter(Boolean);
  }

  _telegram(telegram, outputs) {
    const texts = this._texts.log;
    // The usual values of a blind are no news, unless the telegram says nothing else.
    const told = telegram.functions.filter(({ key, value }) => value !== "noChange"
      && !(key === "repositioning" && value === "direct")
      && !(key === "lockingMode" && value === "unblock" && !telegram.sent));
    const content = telegram.session ? texts.session[telegram.session]
      : (told.length ? told : telegram.functions.slice(0, 1)).map((item) => this._function(item, outputs)).join(", ") || texts.no_text;
    const facts = [this._time(telegram.at, "medium"), telegram.sent ? texts.sent : texts.received];
    if (telegram.dbm !== null) {
      if (!telegram.session) facts.push(texts.ways[telegram.level]);
      facts.push(`${telegram.dbm} dBm`);
    }
    return el("li", { className: telegram.sent ? "sent" : "received" },
      el("ha-icon", { icon: telegram.sent ? "mdi:arrow-up" : "mdi:arrow-down", "aria-hidden": "true" }),
      el("div", {}, el("div", {}, content), el("div", { className: "muted" }, facts.join(" · "))));
  }

  /** One value in words; what the page has no words for keeps the gateway's name. */
  _function({ key, value, unit, channel }, outputs) {
    const texts = this._texts.log;
    const button = /^button(\w+)$/.exec(key);
    // Until it is done, a device reports words such as "invalid" or "unknown".
    const number = value !== null && value !== "" && Number.isFinite(Number(value));
    const words = texts.functions[`${key}:${value}`] || (number && texts.functions[key]);
    let text;
    if (key === "query") text = texts.query;
    else if (key === "stop") text = texts.stop;
    else if (key === "multipleButtons") text = texts.several;
    else if (button) text = this._fill(value === "released" ? texts.released : texts.pressed, { button: button[1] });
    else if (value === "noChange") text = texts.unchanged;
    else if (key === "position" && value === "unknown") text = texts.moving;
    else if (key === "dimValue" && value === "invalid") text = texts.dimming;
    else if (key === "angle" && value === "unknown") text = texts.slats;
    else if (words) text = this._fill(words, { value, unit });
    else text = value === null ? key : `${key}: ${this._fill("{value}", { value })}${unit ? ` ${unit}` : ""}`;
    return outputs && channel ? this._fill(texts.output, { channel, text }) : text;
  }

  /** The last signal strength and the usual ones by radio path, as far as known. */
  _reception(device) {
    const values = { last: device.dbm, direct: device.direct_dbm, repeater: device.repeater_dbm };
    return Object.entries(values).filter(([, dbm]) => dbm !== null)
      .map(([way, dbm]) => this._fill(this._texts.way[way], { dbm })).join(", ") || this._texts.not_known;
  }

  /** Date and time in the language, clock and time zone of the user's profile. */
  _time(value, timeStyle = "short") {
    const { time_format: format, time_zone: zone } = this._hass.locale || {};
    const options = { dateStyle: "medium", timeStyle };
    if (format === "12") options.hourCycle = "h12";
    if (format === "24") options.hourCycle = "h23";
    if (zone === "server") options.timeZone = this._hass.config.time_zone;
    return new Date(value).toLocaleString(this._numberLanguage, options);
  }

  /** "3 days ago", counted on the gateway's clock. */
  _ago(value, now) {
    const minutes = Math.max(0, Math.round((new Date(now) - new Date(value)) / 60000));
    const format = new Intl.RelativeTimeFormat(this._numberLanguage, { numeric: "auto" });
    if (minutes < 60) return format.format(-minutes, "minute");
    if (minutes < 48 * 60) return format.format(-Math.floor(minutes / 60), "hour");
    return format.format(-Math.floor(minutes / 1440), "day");
  }
}

if (!customElements.get("opus-system-check-panel")) {
  customElements.define("opus-system-check-panel", OpusSystemCheckPanel);
}
