/**
 * Link plan of the Opus GreenNet integration: which wall switch or sensor
 * directly controls which actuator, and which button was just pressed. It only
 * shows, links are changed in a view of the backup page.
 *
 * Plain custom element without build step or external code. Everything that
 * comes from the gateway or from Home Assistant is set as text, never as HTML.
 */

const COMMAND_NAME = "opus_greennet/link_plan/name_switch";
const NAME_LENGTH = 60;
const COMMAND = "opus_greennet/link_plan/get";
const COMMAND_FIND = "opus_greennet/link_plan/find_button";
// How long to wait for the end of a search that Home Assistant announces.
const END_GRACE_MS = 3000;
const SVG = "http://www.w3.org/2000/svg";
// After a restart Home Assistant answers before this integration is ready.
const RETRY_MS = 3000;
const RETRIES = 40;
const TITLE = "Opus GreenNet Bridge";
const NO_ROOM = "none";
const UNKNOWN_ROOM = "unknown";

/** German texts; the English ones are in the code. */
const GERMAN = {
  "What works without Home Assistant?": "Was geht ohne Home Assistant?",
  "Menu": "Menü",
  "Refresh": "Aktualisieren",
  "Loading …": "Wird geladen …",
  "The links could not be loaded.": "Die Verknüpfungen ließen sich nicht laden.",
  "Try again": "Noch einmal versuchen",
  "Gateway": "Gateway",
  "Good": "Gut",
  "Close to the limit": "Knapp",
  "Weak": "Schwach",
  "No value": "Kein Wert",
  "stronger than {limit} dBm": "stärker als {limit} dBm",
  "from {limit} dBm": "ab {limit} dBm",
  "Switches, dimmers and blinds from {actuator} dBm, others below {other} dBm. Messages can get lost.":
    "Schalter, Dimmer und Jalousien ab {actuator} dBm, andere unter {other} dBm. Nachrichten können verloren gehen.",
  "{dbm} dBm": "{dbm} dBm",
  "{dbm} dBm through a repeater": "{dbm} dBm über Repeater",
  "Weak, good through a repeater": "Schwach, über Repeater gut",
  "Too weak on its own, but a repeater passes the messages on. Leave it switched on.":
    "Direkt zu schwach, aber ein Repeater gibt die Nachrichten weiter. Lass ihn eingeschaltet.",
  "received {when}": "empfangen {when}",
  "time unknown": "Zeitpunkt unbekannt",
  "How strongly the last message of each device arrived at the gateway. The value can be old.":
    "So stark kam die letzte Nachricht jedes Geräts am Gateway an. Der Wert kann alt sein.",
  "The lines are no radio paths: the gateway does not say whether a repeater is in between.":
    "Die Linien sind keine Funkwege: Ob ein Repeater dazwischen liegt, sagt das Gateway nicht.",
  "Room": "Raum",
  "All rooms": "Alle Räume",
  "Without room": "Ohne Raum",
  "Unknown devices": "Unbekannte Geräte",
  "Search for a device or room": "Gerät oder Raum suchen",
  "Search": "Suchen",
  "Plan": "Plan",
  "List": "Liste",
  "View": "Ansicht",
  "Without links ({number})": "Ohne Verknüpfung ({number})",
  "Show devices without links": "Geräte ohne Verknüpfung zeigen",
  "Needs a look ({number})": "Auffällig ({number})",
  "Show only what needs a look": "Nur Auffälliges zeigen",
  "Age of some links unknown": "Alter mancher Verknüpfungen unbekannt",
  "Links from {when} or later": "Verknüpfungen vom {when} oder später",
  "without automations from Home Assistant": "ohne Automationen aus Home Assistant",
  "Wall switches and sensors": "Taster und Sensoren",
  "Actuators": "Geschaltete Geräte",
  "Wall switch": "Taster",
  "Sensor": "Sensor",
  "Motion detector": "Bewegungsmelder",
  "Light": "Licht",
  "Switching actuator": "Schaltaktor",
  "Blind": "Jalousie",
  "Heating": "Heizung",
  "Unknown device": "Unbekanntes Gerät",
  "Not known to this gateway": "Diesem Gateway nicht bekannt",
  "Deleted on the gateway": "Am Gateway gelöscht",
  "Found by the gateway, not added yet": "Vom Gateway gefunden, noch nicht hinzugefügt",
  "This can be a second or former gateway or a service tool. If it is no longer in use, “Link wall switches” can take it out of the devices.": "Das kann ein zweites oder früheres Gateway oder ein Servicegerät sein. Ist es nicht mehr in Betrieb, kannst du es unter „Taster verknüpfen“ aus den Geräten entfernen.",
  "A gateway or a radio stick sends from this address, for example the stick of the configuration tool.":
    "Von dieser Adresse sendet ein Gateway oder ein Funkstick, zum Beispiel der Stick des Konfigurationstools.",
  "You can add this device under Settings, Repairs.": "Du kannst das Gerät unter Einstellungen, Reparaturen hinzufügen.",
  "Links unknown": "Verknüpfungen unbekannt",
  "No direct link": "Keine direkte Verknüpfung",
  "Controlled by no other device": "Wird von keinem anderen Gerät geschaltet",
  "Rocker {rocker}": "Wippe {rocker}",
  "All rockers": "Alle Wippen",
  "Rocker not stated": "Wippe nicht angegeben",
  "Channel {channel}": "Kanal {channel}",
  "Channel not stated": "Kanal nicht angegeben",
  "All on": "Alles einschalten",
  "All off": "Alles ausschalten",
  "All blinds up": "Alle Jalousien hoch",
  "All blinds down": "Alle Jalousien runter",
  "Only when dark": "Nur wenn es dunkel ist",
  "On at motion": "Bei Bewegung einschalten",
  "Status report": "Statusmeldung",
  "Controls": "Schaltet",
  "Is controlled by": "Wird geschaltet von",
  "Reports to": "Meldet an",
  "Gets reports from": "Bekommt Meldungen von",
  "Other receivers of status reports": "Weitere Empfänger von Statusmeldungen",
  "One device reports its status here": "Ein Gerät meldet seinen Status hierher",
  "{number} devices report their status here": "{number} Geräte melden ihren Status hierher",
  "Selected link": "Gewählte Verknüpfung",
  "Linked to one more device": "Noch mit einem Gerät verknüpft",
  "Linked to {number} more devices": "Noch mit {number} Geräten verknüpft",
  "Actuators without a wall switch or sensor": "Geräte ohne Taster oder Sensor",
  "Wall switches and sensors without links": "Taster und Sensoren ohne Verknüpfung",
  "Clear selection": "Auswahl aufheben",
  "{device}, show in the plan": "{device}, im Plan zeigen",
  "Address {id}": "Adresse {id}",
  "Links read on {when}": "Verknüpfungen gelesen am {when}",
  "Age of the links unknown": "Alter der Verknüpfungen unbekannt",
  "This device may have been deleted, or it was never added to this gateway.":
    "Das Gerät wurde vielleicht gelöscht oder nie an diesem Gateway angelernt.",
  "The gateway has no links stored for this device. It may still be linked.":
    "Das Gateway hat für dieses Gerät keine Verknüpfungen gespeichert. Es kann trotzdem welche haben.",
  "Not included: automations in Home Assistant, buttons on the actuator itself and the connection to the gateway.":
    "Nicht enthalten: Automationen aus Home Assistant, Tasten direkt am Gerät und die Verbindung zum Gateway.",
  "Age unknown: the gateway does not say when it last read the links from the actuators. Recent changes may be missing.":
    "Alter unbekannt: Das Gateway sagt nicht, wann es die Verknüpfungen zuletzt aus den Geräten gelesen hat. Neue Änderungen können fehlen.",
  "Age unknown for {number} of {total} actuators. Recent changes may be missing there.":
    "Bei {number} von {total} Geräten ist das Alter unbekannt. Dort können neue Änderungen fehlen.",
  "The links were read from the actuators on {when} or later.":
    "Die Verknüpfungen wurden am {when} oder später aus den Geräten gelesen.",
  "Links are missing for {number} actuators. The gateway has none stored for them.":
    "Bei {number} Geräten fehlen die Verknüpfungen. Das Gateway hat für sie keine gespeichert.",
  "Links are missing for one actuator. The gateway has none stored for it.":
    "Bei einem Gerät fehlen die Verknüpfungen. Das Gateway hat für dieses Gerät keine gespeichert.",
  "{number} links lead to unknown or deleted devices.":
    "{number} Verknüpfungen führen zu unbekannten oder gelöschten Geräten.",
  "One link leads to an unknown or deleted device.":
    "Eine Verknüpfung führt zu einem unbekannten oder gelöschten Gerät.",
  "The gateway is not answering right now. You see the last known state.":
    "Das Gateway antwortet gerade nicht. Du siehst den letzten bekannten Stand.",
  "This gateway is not connected yet, so nothing is known about its links.":
    "Dieses Gateway ist noch nicht verbunden, darum ist über seine Verknüpfungen nichts bekannt.",
  "No gateway is set up.": "Es ist kein Gateway eingerichtet.",
  "There are no direct links.": "Es gibt keine direkten Verknüpfungen.",
  "Nothing matches the filter.": "Nichts passt zum Filter.",
  "Reset filter": "Filter zurücksetzen",
  "Tap a device or a line to see only what belongs to it.":
    "Tippe auf ein Gerät oder eine Linie, um nur das Zugehörige zu sehen.",
  "Direct link": "Direkte Verknüpfung",
  "Find a wall switch": "Taster finden",
  "Link wall switches": "Taster verknüpfen",
  "Stop": "Beenden",
  "Search again": "Noch einmal suchen",
  "Close": "Schließen",
  "Now press the wall switch.": "Drücke jetzt den Taster.",
  "It works as usual while you search: whatever it controls will switch, and automations react to it.":
    "Er schaltet dabei ganz normal: Alles, was an ihm hängt, reagiert, auch Automationen.",
  "{seconds} s left": "Noch {seconds} s",
  "Search ended": "Suche beendet",
  "No wall switch was heard. It may be out of the gateway's range, or the gateway does not pass on switches it does not know.":
    "Es war kein Taster zu hören. Vielleicht ist er zu weit vom Gateway entfernt, oder das Gateway meldet Taster nicht, die es nicht kennt.",
  "Several wall switches were heard. Compare the times to tell which one is yours.":
    "Es haben sich mehrere Taster gemeldet. An der Uhrzeit erkennst du, welcher deiner ist.",
  "The connection was interrupted during the search, so a press may be missing.":
    "Die Verbindung war während der Suche unterbrochen. Ein Tastendruck kann fehlen.",
  "The gateway is not connected right now, so no wall switch can be heard.":
    "Das Gateway ist gerade nicht verbunden, darum ist kein Taster zu hören.",
  "The search could not be started.": "Die Suche ließ sich nicht starten.",
  "Rocker {rocker}, button {button}": "Wippe {rocker}, Taste {button}",
  "Several rockers at once": "Mehrere Wippen gleichzeitig",
  "The gateway does not say which rocker it was": "Welche Wippe es war, sagt das Gateway nicht",
  "It can also be another device that sends in the same way, such as a window handle.":
    "Es kann auch ein anderes Gerät sein, das genauso sendet, zum Beispiel ein Fenstergriff.",
  "The search is starting …": "Die Suche startet …",
  "Links whose rocker is unclear": "Verknüpfungen ohne eindeutige Wippe",
  "This rocker controls": "Diese Wippe schaltet",
  "The other rockers of this switch": "Die anderen Wippen dieses Tasters",
  "This rocker controls nothing directly.": "Diese Wippe schaltet nichts direkt.",
  "No actuator is linked to it directly. Automations can still use it.":
    "Mit ihm ist kein Gerät direkt verknüpft. Automationen können ihn trotzdem nutzen.",
  "The gateway has no links stored for some actuators, so there may be more.":
    "Bei manchen Geräten hat das Gateway keine Verknüpfungen gespeichert, es können also mehr sein.",
  "The actuator reported this press: a button of its own, or a wall switch linked to it. The gateway named no other sender.":
    "Das kam vom geschalteten Gerät: eine eigene Taste oder ein Taster, der mit ihm verknüpft ist. Einen anderen Absender nennt das Gateway nicht.",
  "Wall switches linked to this rocker of the actuator": "Mit dieser Wippe des Geräts verknüpfte Taster",
  "Wall switches linked to the actuator": "Mit dem Gerät verknüpfte Taster",
  "Only the end of the address is shown: it may belong to another gateway, whose address is its password.":
    "Von der Adresse siehst du nur das Ende: Sie kann zu einem anderen Gateway gehören, und dort ist sie das Passwort.",
  "Show in the plan": "Im Plan zeigen",
  "Unknown or deleted device": "Unbekanntes oder gelöschtes Gerät",
  "Disabled in Home Assistant": "In Home Assistant deaktiviert",
  "Named by you, not known to this gateway": "Von dir benannt, diesem Gateway nicht bekannt",
  "Name of this wall switch": "Name dieses Tasters",
  "Save": "Speichern",
  "The name is only saved in Home Assistant. An empty name removes it.":
    "Der Name wird nur in Home Assistant gespeichert. Ein leerer Name entfernt ihn.",
  "The name could not be saved. Refresh the page and try again.":
    "Der Name ließ sich nicht speichern. Aktualisiere die Seite und versuche es noch einmal.",
  "Do you know this switch? Give it a name, then it no longer needs a look.":
    "Kennst du den Taster? Gib ihm einen Namen, dann gilt er nicht mehr als auffällig.",
};

const KINDS = {
  button: ["Wall switch", "mdi:light-switch"],
  sensor: ["Sensor", "mdi:access-point"],
  motion: ["Motion detector", "mdi:motion-sensor"],
  light: ["Light", "mdi:lightbulb"],
  switch: ["Switching actuator", "mdi:power"],
  cover: ["Blind", "mdi:window-shutter"],
  climate: ["Heating", "mdi:thermostat"],
  unknown: ["Unknown device", "mdi:help-circle-outline"],
};

// What says more than the kind: the icons of the device list.
const SYMBOLS = {
  light: "mdi:lightbulb", siren: "mdi:alarm-light-outline", handle: "mdi:window-closed-variant", contact: "mdi:window-closed-variant",
  leak: "mdi:water-alert", smoke: "mdi:smoke-detector", wind: "mdi:weather-windy", temperature: "mdi:thermometer", valve: "mdi:radiator",
  meter: "mdi:meter-electric", clamp: "mdi:current-ac", input: "mdi:electric-switch", multisensor: "mdi:radar", plug: "mdi:power-socket-de",
};

const ROLES = {
  centralOn: "All on",
  centralOff: "All off",
  centralUp: "All blinds up",
  centralDown: "All blinds down",
  illuminationThreshold: "Only when dark",
  smartMotionSensor: "On at motion",
};

// Icon and text next to the colour, so it never stands alone.
const SIGNALS = {
  good: ["Good", "mdi:signal-cellular-3"],
  close: ["Close to the limit", "mdi:signal-cellular-2"],
  relayed: ["Weak, good through a repeater", "mdi:access-point-network"],
  weak: ["Weak", "mdi:signal-cellular-1"],
  none: ["No value", "mdi:signal-cellular-outline"],
};
const SIGNAL_ORDER = ["weak", "relayed", "close", "good", "none"];

const STYLE = `
  :host { display: block; min-height: 100%; background: var(--primary-background-color);
    color: var(--primary-text-color); font-family: var(--ha-font-family-body, Roboto, sans-serif);
    --line: var(--secondary-text-color, #727272); --strong: var(--primary-color, #03a9f4);
    --warn: var(--warning-color, #ffa600); --report: var(--success-color, #43a047);
    --bad: var(--error-color, #db4437);
    --trunk: color-mix(in srgb, var(--line) 60%, var(--card-background-color)); }
  * { box-sizing: border-box; }
  [hidden] { display: none !important; }
  h2, h3, p, ul { margin: 0; }
  .bar { position: sticky; top: 0; z-index: 4; display: flex; align-items: center; gap: 4px;
    height: var(--header-height, 56px); padding: 0 12px; font-size: 20px;
    background: var(--app-header-background-color, var(--primary-color));
    color: var(--app-header-text-color, #fff); }
  .bar .title { flex: 1; min-width: 0; padding-left: 4px; overflow: hidden; text-overflow: ellipsis;
    white-space: nowrap; }
  main { max-width: 1120px; margin: 0 auto; padding: 16px 16px 40px; display: grid; gap: 14px;
    grid-template-columns: minmax(0, 1fr); }
  button { font: inherit; color: inherit; cursor: pointer; }
  button:focus-visible, input:focus-visible, select:focus-visible {
    outline: 3px solid var(--strong); outline-offset: 2px; }
  .icon { flex: none; display: grid; place-items: center; width: 44px; height: 44px; border: 0;
    border-radius: 50%; background: transparent; --mdc-icon-size: 24px; }
  /* Next to the sidebar there is no need for a menu button. */
  @media (min-width: 871px) { .spare { display: none; } }
  .btn { min-height: 44px; padding: 0 18px; border-radius: 22px; font-weight: 500;
    border: 1px solid var(--divider-color); background: var(--card-background-color); }
  .controls { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
  .controls select { appearance: none; text-overflow: ellipsis; background: no-repeat var(--card-background-color)
      linear-gradient(45deg, transparent 50%, currentColor 50%) right 20px center / 6px 6px;
    background-image: linear-gradient(45deg, transparent 50%, currentColor 50%), linear-gradient(135deg, currentColor 50%, transparent 50%);
    background-position: right 21px center, right 15px center; background-size: 6px 6px; }
  .controls option { background: var(--card-background-color); }
  .controls select, .controls input[type=search] { font: inherit; min-height: 44px; padding: 0 16px;
    border-radius: 22px; border: 1px solid var(--divider-color); color: inherit; min-width: 0;
    background-color: var(--card-background-color); flex: 1 1 160px; }
  .controls select { padding-right: 34px; }
  .views { display: flex; gap: 4px; padding: 4px; border: 1px solid var(--divider-color); border-radius: 22px;
    background: var(--card-background-color); }
  .views button { min-height: 36px; padding: 0 18px; border: 0; border-radius: 18px; background: transparent; }
  .views button[aria-pressed=true] { background: color-mix(in srgb, var(--strong) 82%, #000); color: var(--text-primary-color, #fff);
    font-weight: 600; }
  :host([calm]) *, :host([calm]) *::before, :host([calm]) *::after { transition: none !important; animation: none !important; scroll-behavior: auto !important; }
  /* The chosen view is marked by a field that moves over to it. */
  .views { position: relative; }
  .views.slide button { position: relative; z-index: 1; background: none; transition: color .22s; }
  .views.slide::before { content: ""; position: absolute; z-index: 0; top: 4px; bottom: 4px; left: 0; width: var(--field-width, 0);
    transform: translateX(var(--field-left, 0)); border-radius: 18px; background: color-mix(in srgb, var(--strong) 82%, #000); }
  .views.slide.moving::before { transition: transform .26s cubic-bezier(.4, 0, .2, 1), width .26s cubic-bezier(.4, 0, .2, 1); }
  .chips { display: flex; flex-wrap: wrap; gap: 8px; }
  .chip { display: inline-flex; align-items: center; gap: 8px; min-height: 36px; padding: 0 14px; border-radius: 18px;
    font-size: 14px; border: 1px solid var(--divider-color); background: transparent; --mdc-icon-size: 18px; }
  a.chip { color: inherit; text-decoration: none; }
  .chip[aria-pressed=true] { border-color: var(--strong); font-weight: 600;
    background: color-mix(in srgb, var(--strong) 16%, transparent); }
  .notes { display: grid; gap: 10px; font-size: 14px; line-height: 1.45; }
  .note { display: flex; gap: 10px; padding: 10px 14px; border-radius: 14px; --mdc-icon-size: 20px;
    background: color-mix(in srgb, var(--warn) 14%, transparent); }
  .note ha-icon { flex: none; color: var(--warn); }
  summary { cursor: pointer; border-radius: 6px; }
  @media (pointer: coarse) { summary { padding: 10px 0; } }
  summary:focus-visible { outline: 3px solid var(--strong); outline-offset: 2px; }
  .fine p { padding: 4px 0 0 16px; }
  .fine { font-size: 13px; line-height: 1.5; color: var(--secondary-text-color); }
  .empty { padding: 32px 16px; text-align: center; display: grid; gap: 14px; justify-items: center; }
  .legend { display: flex; flex-wrap: wrap; gap: 4px 18px; font-size: 13px; color: var(--secondary-text-color); }
  .legend span { display: inline-flex; align-items: center; gap: 8px; }
  .legend svg { flex: none; width: 34px; height: 10px; }

  .spoken { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
  .finder { display: grid; gap: 12px; justify-items: start; font-size: 14px; line-height: 1.45; }
  .finder.open { justify-items: stretch; padding: 16px 18px; border-radius: 20px; border: 1px solid var(--strong);
    background: var(--card-background-color); }
  .finder .btn { display: inline-flex; color: inherit; text-decoration: none; box-sizing: border-box; align-items: center; gap: 8px; --mdc-icon-size: 20px; }
  .finder .top { display: flex; flex-wrap: wrap; align-items: center; gap: 10px 16px; }
  .finder .top > div:first-child { flex: 1 1 240px; }
  .finder h2 { font-size: 17px; font-weight: 600; }
  .finder h3 { font-size: 15px; font-weight: 600; overflow-wrap: anywhere; }
  .finder h4 { margin: 0; font-size: 14px; font-weight: 600; }
  .finder .time { font-variant-numeric: tabular-nums; font-weight: 600; white-space: nowrap; }
  .finder .heard { display: grid; gap: 10px; }
  .finder .press { display: grid; gap: 8px; padding: 14px 16px; border-radius: 16px; overflow-wrap: anywhere;
    border: 1px solid var(--divider-color); }
  .finder .press.odd { border: 2px dashed var(--warn); }
  .finder .press .head { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 2px 16px; }
  .finder ul { list-style: none; padding: 0; display: grid; gap: 4px; }
  .finder li { padding-left: 12px; border-left: 3px solid var(--strong); }
  .finder .press .btn { justify-self: start; }

  .canvas { display: grid; gap: 14px; }
  .canvas .hint { font-size: 14px; }
  .plan { position: relative; display: grid; gap: 14px; }
  .room, .rest, .level { border: 1px solid var(--divider-color); border-radius: 22px; background: var(--card-background-color);
    box-shadow: 0 1px 3px rgba(0, 0, 0, .06), 0 6px 20px rgba(0, 0, 0, .04); }
  .room { padding: 20px 24px; }
  .levels { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px; }
  .level { display: grid; align-content: start; gap: 2px; padding: 12px 16px; font-size: 13px; line-height: 1.4;
    border-radius: 18px; color: var(--secondary-text-color); }
  .level.weak { grid-column: span 2; }
  .level b { display: flex; align-items: center; gap: 8px; font-size: 15px; color: var(--primary-text-color);
    --mdc-icon-size: 20px; }
  .level b span { font-size: 22px; font-weight: 600; }
  .level svg { width: 34px; height: 10px; margin-left: auto; }
  .good { --tint: var(--report); }
  .close { --tint: var(--warn); }
  .relayed { --tint: var(--warn); }
  .weak { --tint: var(--bad); }
  .none { --tint: var(--line); }
  .cols, .room { display: grid; grid-template-columns: 140px minmax(0, 1fr); column-gap: 30px; align-items: center; }
  .cols.head, .branch { --source: 164px; }
  .cols.head { padding: 0 25px; font-size: 13px; font-weight: 600; color: var(--secondary-text-color); }
  .cols.head > div:first-child, .cols.head > div > span:first-child { text-align: center; }
  .cols.head > div:last-child { display: grid; grid-template-columns: var(--source) minmax(0, 1fr); column-gap: 210px; }
  .branches { display: grid; gap: 10px; }
  .radio { display: grid; grid-template-columns: 104px minmax(0, 1fr); column-gap: 44px; align-items: start; }
  /* Not positioned, so the lines are drawn above the cards of the rooms. */
  .radio > .plan { position: static; }
  .radio > .place { padding-top: 24px; }
  .radio .room { grid-template-columns: 140px minmax(0, 1fr); column-gap: 44px; padding: 16px 24px 16px 12px; }
  .radio .leaves { justify-items: stretch; gap: 2px; }
  .radio .node .text { flex: 0 1 260px; }
  .meter { flex: 1; max-width: 260px; height: 8px; margin-left: auto; border-radius: 4px; overflow: hidden;
    background: color-mix(in srgb, var(--line) 18%, transparent); }
  .meter i { display: block; height: 100%; border-radius: 4px; background: var(--tint); }
  .branch { display: grid; grid-template-columns: var(--source) minmax(0, 1fr); column-gap: 44px; align-items: center; }
  .forks { display: grid; gap: 16px; }
  .fork { display: grid; grid-template-columns: 116px minmax(0, 1fr); column-gap: 50px; align-items: center; }
  .leaves { display: grid; gap: 8px; justify-items: start; }
  .lines { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; pointer-events: none; }
  .link path { fill: none; stroke: var(--strong); stroke-width: 2; stroke-linejoin: round; }
  .link .dot { fill: var(--strong); }
  .link .hit { stroke: transparent; stroke-width: 16; pointer-events: stroke; cursor: pointer; }
  .link.group path, .link .base { stroke: var(--trunk); stroke-width: 1.5; }
  .link.group .dot, .link.signal .dot { fill: var(--trunk); }
  .link.odd .line { stroke-dasharray: 7 5; stroke: var(--warn); }
  .link.odd .dot { fill: var(--warn); }
  .link.reports .line { stroke-dasharray: 2 5; stroke-linecap: round; stroke: var(--report); }
  .link.reports .dot { fill: var(--report); }
  .link.good .line { stroke: var(--report); }
  .link.close .line { stroke: var(--warn); stroke-dasharray: 9 5; }
  .link.relayed .line { stroke: var(--warn); stroke-dasharray: 2 6; stroke-linecap: round; stroke-width: 3; }
  .link.weak .line { stroke: var(--bad); stroke-dasharray: 3 5; stroke-width: 3; }
  .link.none .line { stroke: var(--line); stroke-dasharray: 1 6; stroke-linecap: round; }
  .link { transition: opacity .15s; }
  .selecting .link { opacity: .14; }
  .selecting .link.on { opacity: 1; }
  .link.on .line { stroke-width: 4; }
  /* On the chosen lines light points run from the button to what it switches. */
  .link .run { visibility: hidden; stroke: var(--card-background-color); stroke-width: 2; stroke-linecap: round; stroke-dasharray: 1 17; }
  .link.on:not(.odd) .run { visibility: visible; animation: run 1s linear infinite; }
  @keyframes run { to { stroke-dashoffset: -18; } }
  :host([calm]) .link .run { display: none; }
  @media (prefers-reduced-motion: reduce) { .link .run { display: none; } }
  .waiting { animation: breathe 1.6s ease-in-out infinite; }
  @keyframes breathe { 50% { opacity: .45; } }
  @media (prefers-reduced-motion: reduce) { .waiting { animation: none; } }

  .pill { justify-self: center; position: relative; padding: 4px 12px; border-radius: 14px; font-size: 13px;
    line-height: 1.3; text-align: center; overflow-wrap: anywhere; hyphens: auto; border: 1.5px solid var(--strong);
    background: var(--card-background-color); }
  .pill.reports { border-color: var(--report); border-style: dotted; }
  .pill.none { width: 12px; height: 12px; padding: 0; border-radius: 50%; background: var(--strong); }
  .signal { display: inline-flex; align-items: center; gap: 5px; justify-self: start; font-weight: 600;
    --mdc-icon-size: 17px; }
  .signal ha-icon, .level ha-icon { color: var(--tint); }
  .signal.none { font-weight: 400; }
  .place, .node { position: relative; min-width: 0; border: 0; background: transparent; padding: 4px; border-radius: 16px;
    transition: opacity .15s; }
  /* Equal rows above and below keep the icon level with its lines. */
  .place, .node.source { grid-template-rows: 1fr auto 1fr; }
  .place > .tile, .node.source > .tile { grid-row: 2; }
  .place > h2, .node.source > .text { grid-row: 3; align-self: start; }
  .place { display: grid; justify-items: center; gap: 6px; font-size: 15px; font-weight: 600; text-align: center; }
  .place h2 { font-size: 14px; font-weight: inherit; max-width: 100%; overflow-wrap: anywhere; hyphens: auto; line-height: 1.25; }
  .tile { flex: none; display: grid; place-items: center; width: 48px; height: 48px; border-radius: 15px;
    --mdc-icon-size: 26px; border: 1px solid color-mix(in srgb, var(--tint, var(--line)) 34%, var(--card-background-color));
    color: color-mix(in srgb, var(--tint, var(--line)) 78%, var(--primary-text-color));
    background: linear-gradient(160deg, color-mix(in srgb, var(--tint, var(--line)) 9%, var(--card-background-color)),
      color-mix(in srgb, var(--tint, var(--line)) 24%, var(--card-background-color))); }
  .place .tile { border-radius: 50%; }
  .button { --tint: #2f80ed; }
  .sensor, .motion { --tint: #0d9488; }
  .switch { --tint: #5b5fe0; }
  .light { --tint: #d4a017; }
  .cover { --tint: #9255e0; }
  .climate { --tint: #d9508a; }
  .node { display: flex; align-items: center; gap: 12px; min-height: 48px; text-align: left; }
  .node .text { display: grid; gap: 1px; min-width: 0; padding: 2px 4px; border-radius: 6px;
    background: var(--card-background-color); }
  .node .name { font-size: 14px; font-weight: 500; line-height: 1.3; overflow-wrap: anywhere; hyphens: auto; }
  .node .meta { font-size: 12.5px; line-height: 1.35; color: var(--secondary-text-color); overflow-wrap: anywhere;
    hyphens: auto; }
  .node.source { display: grid; justify-items: center; justify-self: center; gap: 6px; text-align: center; width: 100%; }
  .node.source .text { justify-items: center; }
  .node:hover .tile { border-color: var(--strong); }
  .node.odd { --tint: var(--warn); }
  .node.odd .tile { border: 2px dashed var(--warn); }
  .selecting .node:not(.on), .selecting .place:not(.on), .selecting .pill:not(.on) { opacity: .35; }
  .node.disabled .tile { position: relative; background: color-mix(in srgb, var(--primary-text-color) 7%, transparent); color: var(--secondary-text-color); border: 2px dashed var(--secondary-text-color); }
  .node.disabled .tile::after { content: ""; position: absolute; inset: 0; border-radius: inherit; background: linear-gradient(to bottom right, transparent calc(50% - 2px), var(--card-background-color) calc(50% - 2px) calc(50% - 1px), currentColor calc(50% - 1px) calc(50% + 1px), var(--card-background-color) calc(50% + 1px) calc(50% + 2px), transparent calc(50% + 2px)); }
  .node.on .tile { border: 2px solid var(--strong); }
  .node.on .name { font-weight: 700; }
  .node[aria-pressed=true] .tile { background: var(--strong); color: var(--text-primary-color, #fff);
    box-shadow: 0 0 0 5px color-mix(in srgb, var(--strong) 28%, transparent); }
  .rest { display: grid; gap: 12px; padding: 18px 24px; }
  .rest h2 { font-size: 15px; font-weight: 600; }
  .tiles { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(250px, 100%), 1fr)); gap: 12px; }

  .details { position: sticky; bottom: 12px; z-index: 3; max-height: 45vh; overflow: auto; padding: 14px 16px;
    border-radius: 20px; border: 1px solid var(--strong); background: var(--card-background-color);
    box-shadow: 0 4px 18px rgba(0, 0, 0, .3); display: grid; gap: 8px; font-size: 14px; line-height: 1.45; }
  .details .top { display: flex; gap: 8px; align-items: flex-start; }
  .details .top > div { flex: 1; min-width: 0; overflow-wrap: anywhere; }
  .naming { display: grid; gap: 6px; }
  .naming .row { display: flex; flex-wrap: wrap; gap: 8px; }
  .naming input { flex: 1 1 180px; min-width: 0; font: inherit; min-height: 44px; padding: 0 12px; border-radius: 8px;
    border: 1px solid var(--divider-color, #ccc); background: var(--card-background-color, #fff); color: inherit; }
  .naming .failed { color: var(--error-color, #db4437); }
  .naming .failed:empty { display: none; }
  .naming [aria-disabled] { opacity: .5; }
  .details h2 { font-size: 17px; font-weight: 600; }
  .details h3 { font-size: 14px; font-weight: 600; }
  .details ul, .list ul { list-style: none; padding: 0; display: grid; gap: 4px; }
  .details li button { width: 100%; min-height: 40px; padding: 6px 10px; text-align: left; border: 0;
    border-radius: 10px; background: var(--secondary-background-color); overflow-wrap: anywhere; }
  .muted { color: var(--secondary-text-color); }
  .list { display: grid; gap: 18px; }
  .list section { display: grid; gap: 8px; }
  .list h2 { font-size: 16px; font-weight: 600; }
  .list .entry { padding: 14px 18px; border-radius: 18px; border: 1px solid var(--divider-color);
    background: var(--card-background-color); display: grid; gap: 8px; font-size: 14px; line-height: 1.45;
    overflow-wrap: anywhere; }
  .list .entry.odd { border: 2px dashed var(--warn); }
  .list h3 { font-size: 15px; font-weight: 600; }
  .list li { padding-left: 12px; border-left: 3px solid var(--strong); }
  .list li.odd { border-left: 3px dashed var(--warn); }
  /* A phone on its side or a small tablet: tighter columns, so that the names of the actuators keep their width. */
  @media (min-width: 701px) and (max-width: 870px), (min-width: 981px) and (max-width: 1130px) {
    .cols, .room { grid-template-columns: 112px minmax(0, 1fr); column-gap: 16px; }
    .cols.head, .branch { --source: 140px; }
    .cols.head > div:last-child { column-gap: 144px; }
    .branch { column-gap: 24px; }
    .fork { grid-template-columns: 96px minmax(0, 1fr); column-gap: 24px; }
  }
  /* Also a little wider, where the sidebar of Home Assistant takes a part of the window. */
  @media (max-width: 700px), (min-width: 871px) and (max-width: 980px) {
    main { padding: 12px 10px 32px; }
    .views { order: -1; flex: 1 1 100%; }
    .views button { flex: 1; padding: 0 8px; }
    .controls select, .controls input[type=search] { flex-basis: 120px; }
    /* The plan starts on the first screen: one row each, and what explains it stands below. */
    .chips { flex-wrap: nowrap; overflow-x: auto; margin: 0 -10px; padding: 0 10px; scrollbar-width: none; }
    .chips .chip { flex: none; }
    .finder:not(.open) { justify-items: stretch; }
    .finder:not(.open) .top { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 8px; }
    .finder:not(.open) .btn { justify-content: center; padding: 0 8px; }
    .links.notes { display: contents; }
    .links.notes > .fine { order: 1; }
    .canvas > .notes { display: contents; }
    .canvas .legend { order: 1; }
    .room, .rest { padding: 14px 12px; border-radius: 18px; }
    .levels { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
    .level { padding: 10px 12px; font-size: 12.5px; }
    .level.weak, .level.none { grid-column: 1 / -1; }
    .meter { display: none; }
    .cols.head { display: none; }
    .room { grid-template-columns: minmax(0, 1fr); row-gap: 16px; }
    .place { display: flex; justify-self: start; gap: 10px; text-align: left; }
    .place > h2 { align-self: center; }
    .place .tile { width: 34px; height: 34px; --mdc-icon-size: 19px; }
    /* Room and wall switch each get a row, so the actuators keep their width. */
    .branches { gap: 22px; margin-left: 28px; }
    .branch { grid-template-columns: minmax(0, 1fr); row-gap: 14px; }
    .node.source { display: flex; justify-self: start; width: auto; text-align: left; }
    .node.source .text { justify-items: start; align-self: center; }
    .forks { margin-left: 40px; }
    .radio { grid-template-columns: minmax(0, 1fr); row-gap: 14px; }
    .radio > .place { padding: 0 4px; }
    .radio > .plan { margin-left: 34px; }
    .radio .room { grid-template-columns: minmax(0, 1fr); padding: 12px 10px 12px 4px; }
    .room > .leaves { margin-left: 40px; }
    .radio .node .text { flex: 1; }
    .fork { grid-template-columns: 62px minmax(0, 1fr); column-gap: 22px; }
    .pill { padding: 3px 6px; font-size: 12.5px; }
    .node { gap: 8px; }
    .node .name { font-size: 13.5px; }
    .fork .tile, .leaves .tile { width: 36px; height: 36px; border-radius: 12px; --mdc-icon-size: 20px; }
  }
  @media (prefers-reduced-motion: reduce) { * { transition: none !important; } }
  /* A finger needs 44 px; a mouse keeps the denser controls. */
  @media (pointer: coarse) { .views button, .chip, .details li button { min-height: 44px; border-radius: 22px; } }
`;

/** Create an element; children are nodes or plain text. */
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key in node) node[key] = value;
    else node.setAttribute(key, value);
  }
  node.append(...children.filter((child) => child !== null && child !== undefined && child !== false));
  return node;
}

/** Put the field behind the chosen entry of a switch; from the second time on it moves there. */
function slideField(box, still = false) {
  const open = box.querySelector("[aria-pressed=true]");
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
    new ResizeObserver(() => slideField(box, true)).observe(box);
  }
  box.dataset.field = at;
  const placed = box.classList.contains("slide");
  box.classList.add("slide");
  box.classList.toggle("moving", placed && !still);
  box.style.setProperty("--field-left", `${open.offsetLeft}px`);
  box.style.setProperty("--field-width", `${open.offsetWidth}px`);
}

function svg(tag, attributes = {}, ...children) {
  const node = document.createElementNS(SVG, tag);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  node.append(...children);
  return node;
}

const icon = (name) => el("ha-icon", { icon: name });

/** Language of the page: German, or English for everyone else. */
let german = false;
let language = "en";

const t = (text, values = {}) => ((german && GERMAN[text]) || text)
  .replace(/\{(\w+)\}/g, (whole, key) => (key in values ? String(values[key]) : whole));

const when = (value) => new Date(value).toLocaleString(german || /^en\b/i.test(language) ? language : "en",
  { dateStyle: "medium", timeStyle: "short" });

/** The time of day with seconds, to tell presses apart. */
const clock = (value) => new Date(value).toLocaleTimeString(german || /^en\b/i.test(language) ? language : "en",
  { timeStyle: "medium" });

/** "3 hours ago"; the full time is in the details. */
function ago(value) {
  const format = new Intl.RelativeTimeFormat(german || /^en\b/i.test(language) ? language : "en", { numeric: "auto" });
  // The clock of the gateway can be a little ahead.
  const seconds = Math.min(0, (Date.parse(value) - Date.now()) / 1000);
  for (const [unit, length] of [["day", 86400], ["hour", 3600], ["minute", 60]]) {
    if (-seconds >= length) return format.format(Math.round(seconds / length), unit);
  }
  return format.format(0, "minute");
}

const compare = (a, b) => a.localeCompare(b, language, { numeric: true, sensitivity: "base" });
const fold = (text) => text.toLocaleLowerCase(language);

const nameOf = (device) => device.name || `${t(KINDS[device.kind][0])} ${device.id}`;
/** In the device list of the gateway. */
const isListed = (device) => device.state === "known";
/** A link to such a device needs a look; others may have a good reason. */
const isOdd = (device) => device.state === "unknown" || device.state === "deleted";
/** Known by the end of its address only. */
const isStranger = (device) => ["unknown", "named", "receiver"].includes(device.state);
/** A wall switch without a name of its own, so people can give it one. */
const canBeNamed = (device) => device.kind === "button" && (device.state === "unknown" || device.state === "named");
const lacksLinks = (device) => device.actuator && device.state === "known" && !device.tables_known;
/** Heating zones often have no table, so a missing one is no problem there. */
const missesLinks = (device) => device.tables_expected && lacksLinks(device);
const roomOf = (device) => {
  if (device.area) return `area:${device.area}`;
  return ["unknown", "receiver", "base"].includes(device.state) ? UNKNOWN_ROOM : NO_ROOM;
};
const roomName = (room) => {
  if (room === NO_ROOM) return t("Without room");
  return room === UNKNOWN_ROOM ? t("Unknown devices") : room.slice("area:".length);
};
/** Rooms by name; devices without one and unknown devices come last. */
const compareRooms = (a, b) => {
  const rank = (room) => [NO_ROOM, UNKNOWN_ROOM].indexOf(room);
  return rank(a) - rank(b) || compare(roomName(a), roomName(b));
};

/** What is linked at the sending end: a rocker, or the channel that reports. */
function rockerText(link, source) {
  if (link.direction === "reports") return ownChannel(link, source);
  if (link.rocker === "all") return t("All rockers");
  if (link.rocker) return t("Rocker {rocker}", { rocker: link.rocker });
  return source.kind === "button" ? t("Rocker not stated") : null;
}

/** The channel, unless the actuator only has one. */
function ownChannel(link, device) {
  return link.channel !== null && (device.channels > 1 || link.channel !== 1)
    // Named like the entities, which count from 0.
    ? t("Channel {channel}", { channel: typeof link.channel === "number" ? link.channel - 1 : link.channel }) : null;
}

/** The channel that is controlled; a report has none at its receiver. */
function channelText(link, target) {
  if (link.direction === "reports") return null;
  return ownChannel(link, target) || (target.channels > 1 ? t("Channel not stated") : null);
}

const extras = (link) => [
  ...(link.direction === "reports" ? [t("Status report")] : []),
  ...link.roles.map((role) => t(ROLES[role])),
  ...link.other.map(([key, value]) => `${key}: ${value}`),
];

const unique = (items) => [...new Set(items)];

class OpusLinkPlan extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._gateways = null;
    this._failed = false;
    this._request = 0;
    this._entry = null;
    this._view = "plan";
    this._room = "";
    this._query = "";
    this._problems = false;
    this._unlinked = false;
    // A device key or a link object of the current data.
    this._selected = null;
    this._shown = [];
    this._connection = null;
    // After a reconnect, for example a restart of Home Assistant.
    this._onReady = () => {
      this._endHunt(true);
      // Home Assistant may have restarted: unknown devices then have new keys.
      if (this._hunt) this._hunt.stale = true;
      this._reload();
    };
    // The search for a wall switch, null before the first one.
    this._hunt = null;
    // Elements that say how long ago a device was heard.
    this._ages = [];
    this._resize = new ResizeObserver(() => this._draw());
    this._onKey = (event) => { if (event.key === "Escape" && this._selected) this._select(null); };
  }

  set hass(hass) {
    this._hass = hass;
    if (this._menu) this._menu.hass = hass;
    const next = hass.locale?.language || hass.language || "en";
    if (next !== language || !this._bar) {
      language = next;
      german = /^de\b/i.test(next);
      if (this._bar) { this._build(); this._render(); }
    }
    if (this.isConnected) this._connect();
  }

  set narrow(narrow) {
    this._narrow = narrow;
    if (this._menu) this._menu.narrow = narrow;
  }

  /**
   * "signal" shows only the reception, without title bar and tabs: the tab
   * with the devices puts the element into its own page that way.
   */
  set only(view) {
    this._only = view;
    this._view = view;
    if (this._bar) { this._build(); this._render(); }
  }

  /** A link from another tab can name what to search for. */
  set route(route) {
    if (this._only) return;
    const asked = new URLSearchParams(window.location.search);
    const wanted = asked.get("search");
    if (wanted === null || window.location.search === this._asked) return;
    this._asked = window.location.search;
    this._entry = asked.get("gateway") || this._entry;
    this._query = wanted;
    this._selected = null;
    if (this._search) {
      this._search.value = wanted;
      if (this._gateways?.length && !this._failed) this._renderContent();
    }
  }

  connectedCallback() {
    if (!this._bar) { this._build(); this._render(); }
    this.addEventListener("keydown", this._onKey);
    this._clock = setInterval(() => this._age(), 60000);
    this._age();
    if (this._plan) this._resize.observe(this._plan);
    this._connect();
  }

  disconnectedCallback() {
    clearTimeout(this._waiting);
    clearTimeout(this._typing);
    clearInterval(this._clock);
    this._endHunt();
    // An answer that is still on its way has no say any more.
    this._request++;
    this.removeEventListener("keydown", this._onKey);
    this._connection?.removeEventListener("ready", this._onReady);
    this._connection = null;
    this._resize.disconnect();
  }

  _connect() {
    if (!this._hass || this._connection) return;
    this._connection = this._hass.connection;
    this._connection.addEventListener("ready", this._onReady);
    this._reload();
  }

  _reload() {
    this._tries = 0;
    this._load();
  }

  /** Try again on its own while the integration or a gateway is starting. */
  _retry() {
    if (this._tries >= RETRIES) return false;
    this._tries++;
    this._waiting = setTimeout(() => this._load(true), RETRY_MS);
    return true;
  }

  /** Time goes on while the page is open. */
  _age() {
    for (const [node, device] of this._ages) node.textContent = this._heard(device);
  }

  /** Ask Home Assistant for what it already knows; the gateway is not asked. */
  async _load(waiting = false) {
    clearTimeout(this._waiting);
    const request = ++this._request;
    try {
      const { gateways } = await this._hass.callWS({ type: COMMAND });
      if (request !== this._request) return;
      // While waiting for a gateway the others stay as they are: something is
      // heard all the time, and drawing again would close what is open.
      const state = (list) => JSON.stringify(waiting && !this._restarted ? list?.map(({ entry_id, loaded }) => [entry_id, loaded]) : list);
      const same = !this._failed && state(gateways) === state(this._gateways);
      if (gateways.some((gateway) => !gateway.loaded)) this._retry();
      if (same) { this._age(); return; }
      const link = this._selected && typeof this._selected === "object" && JSON.stringify(this._selected);
      if (link) {
        this._selected = gateways.flatMap((gateway) => (gateway.entry_id === this._entry ? gateway.links : []))
          .find((item) => JSON.stringify(item) === link) || null;
      }
      this._restarted = false;
      this._gateways = gateways;
      this._failed = false;
    } catch (error) {
      window.dispatchEvent(new CustomEvent("opus-page-error", { detail: error }));
      if (request !== this._request) return;
      // Meanwhile a plan that is already shown stays, but it may be outdated.
      this._restarted = true;
      if (error?.code === "unknown_command" && this._retry()) return;
      this._failed = true;
    }
    this._render();
  }

  _build() {
    this._menu = el("ha-menu-button");
    this._menu.hass = this._hass;
    this._menu.narrow = this._narrow;
    // Home Assistant loads its button only with some of its own pages.
    const spare = el("button", { className: "icon spare", type: "button", title: t("Menu"), "aria-label": t("Menu"),
      onclick: () => this.dispatchEvent(new CustomEvent("hass-toggle-menu", { bubbles: true, composed: true })) }, icon("mdi:menu"));
    spare.hidden = Boolean(customElements.get("ha-menu-button"));
    customElements.whenDefined("ha-menu-button").then(() => { spare.hidden = true; });
    this._bar = el("div", { className: "bar" }, this._menu, spare,
      el("div", { className: "title" }, TITLE),
      el("button", { className: "icon", type: "button", title: t("Refresh"), "aria-label": t("Refresh"),
        onclick: () => this._reload() }, icon("mdi:refresh")));
    // Reused, so rendering does not lose what is being typed.
    this._search = el("input", { type: "search", value: this._query,
      placeholder: t("Search"), title: t("Search for a device or room"), "aria-label": t("Search for a device or room"),
      oninput: () => {
        clearTimeout(this._typing);
        // With many devices drawing takes longer than the next letter.
        this._typing = setTimeout(() => { this._query = this._search.value; this._selected = null; this._renderContent(); }, 150);
      } });
    // Reused as well, so a refresh does not disturb a running search.
    // Stays while its text changes, so screen readers read it out.
    this._spoken = el("div", { className: "spoken", role: "status" });
    this._huntBox = el("div");
    this._finder = el("section", { "aria-label": t("Find a wall switch") }, this._spoken, this._huntBox);
    this._drawHunt();
    this._main = el("main");
    this._bar.hidden = Boolean(this._only);
    this._finder.hidden = Boolean(this._only);
    this.shadowRoot.replaceChildren(el("style", { textContent: STYLE }), this._bar,
      // The frame of the page puts its tabs here.
      el("slot", { name: "tabs" }), this._main);
  }

  /** Index the data of the chosen gateway. */
  _read() {
    const gateway = this._gateways.find((item) => item.entry_id === this._entry) || this._gateways[0];
    this._entry = gateway.entry_id;
    this._gateway = gateway;
    this._devices = new Map(gateway.devices.map((device) => [device.key, device]));
    // Often every actuator reports to the same former gateway. That controls
    // nothing, so the receiver is one card and not a line from each of them.
    this._links = gateway.links.filter((link) => this._devices.get(link.target).state !== "receiver");
    this._linked = new Set(this._links.flatMap((link) => [link.source, link.target]));
    if (typeof this._selected === "string" && !this._devices.has(this._selected)) this._selected = null;
    const rooms = unique(gateway.devices.map(roomOf));
    if (this._room && !rooms.includes(this._room)) this._room = "";
    this._rooms = rooms.sort(compareRooms);
  }

  _odd(link) {
    return isOdd(this._devices.get(link.source)) || isOdd(this._devices.get(link.target));
  }

  _render() {
    // Putting an element in its place again takes the focus away from it.
    const used = this._finder.contains(this.shadowRoot.activeElement) ? this.shadowRoot.activeElement : null;
    if (this._failed) {
      this._closeHunt();
      this._main.replaceChildren(el("div", { className: "empty" }, el("p", {}, t("The links could not be loaded.")),
        el("button", { className: "btn", type: "button", onclick: () => this._reload() }, t("Try again"))));
      return;
    }
    if (!this._gateways || !this._gateways.length) {
      this._closeHunt();
      this._main.replaceChildren(el("p", { className: this._gateways ? "empty" : "empty waiting" },
        this._gateways ? t("No gateway is set up.") : t("Loading …")));
      return;
    }
    const focused = this.shadowRoot.activeElement === this._search;
    const naming = this.shadowRoot.activeElement?.closest(".naming") ? this.shadowRoot.activeElement : null;
    this._read();
    if (this._hunt && this._hunt.entry !== this._entry) this._closeHunt();
    this._content = el("div", { style: "display: contents" });
    const controls = this._controls();
    this._linkNotes = this._notes();
    this._signalNotes = this._notesOnSignals();
    this._main.replaceChildren(controls, this._finder, this._linkNotes, this._signalNotes, this._content);
    this._fitView();
    this._renderContent();
    if (focused) this._search.focus();
    used?.focus({ preventScroll: true });
    naming?.focus({ preventScroll: true });
    this._refreshPresses();
  }

  _controls() {
    const option = (value, text, chosen) => el("option", { value, selected: value === chosen }, text);
    const again = () => { this._selected = null; this._renderContent(); };
    // The reception belongs to the devices and is shown on their tab.
    const views = el("div", { className: "views", role: "group", "aria-label": t("View"), hidden: Boolean(this._only) },
      ...[["plan", t("Plan")], ["list", t("List")]].map(([view, text]) => el("button", {
        type: "button", "aria-pressed": String(view === this._view), onclick: (event) => {
          this._view = view;
          for (const button of views.children) button.setAttribute("aria-pressed", String(button === event.currentTarget));
          slideField(views);
          this._fitView();
          again();
        } }, text)));
    requestAnimationFrame(() => slideField(views));
    const chip = (text, title, field, name) => el("button", { className: "chip", type: "button", title,
      "aria-pressed": String(this[field]), onclick: (event) => {
        this[field] = !this[field];
        event.currentTarget.setAttribute("aria-pressed", String(this[field]));
        event.currentTarget.firstChild.icon = this[field] ? "mdi:check" : name;
        again();
      } }, icon(this[field] ? "mdi:check" : name), text);
    const { devices } = this._gateway;
    const problems = devices.filter((device) => this._needsLook(device)).length;
    const unlinked = devices.filter((device) => !this._linked.has(device.key) && !this._needsLook(device)
      && device.state !== "receiver").length;
    if (!problems) this._problems = false;
    return el("div", { className: "notes" },
      el("div", { className: "controls" },
        this._gateways.length > 1 && el("select", { "aria-label": t("Gateway"), onchange: (event) => {
          this._entry = event.target.value; this._selected = null; this._room = ""; this._render();
        } }, ...this._gateways.map((item) => option(item.entry_id, item.title, this._entry))),
        el("select", { "aria-label": t("Room"), onchange: (event) => { this._room = event.target.value; again(); } },
          option("", t("All rooms"), this._room), ...this._rooms.map((room) => option(room, roomName(room), this._room))),
        this._search, views),
      this._chips = el("div", { className: "chips" },
        problems > 0 && chip(t("Needs a look ({number})", { number: problems }),
          t("Show only what needs a look"), "_problems", "mdi:alert-outline"),
        unlinked > 0 && chip(t("Without links ({number})", { number: unlinked }),
          t("Show devices without links"), "_unlinked", "mdi:link-off"),
        this._withoutLink()));
  }

  /** Leads to the page that tells what still works. */
  _withoutLink() {
    return this._pageLink("without-ha", "", "chip", "mdi:home-off-outline", t("What works without Home Assistant?"));
  }

  /** A link to another part of the page, if it is there; the frame hands over `pages`. */
  _pageLink(path, rest, className, name, text) {
    const { url, tabs = [] } = this.pages || {};
    if (!tabs.some((tab) => tab.path === path)) return null;
    const href = `${url}/${path}${rest}`;
    return el("a", { className, href, onclick: (event) => {
      if (event.button || event.metaKey || event.ctrlKey || event.shiftKey) return;
      event.preventDefault();
      window.history.pushState(null, "", href);
      window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
    } }, icon(name), text);
  }

  /** Filters and notes about links have no meaning for the reception. */
  _fitView() {
    const signal = this._view === "signal";
    this._chips.hidden = signal || !this._chips.childElementCount;
    this._linkNotes.hidden = signal && this._gateway.loaded;
    this._signalNotes.hidden = !signal || !this._gateway.loaded;
  }

  _notesOnSignals() {
    const offline = this._gateway.loaded && !this._gateway.available;
    return el("div", { className: "notes" },
      offline && this._warning([t("The gateway is not answering right now. You see the last known state.")]),
      el("p", { className: "fine" }, [
        t("How strongly the last message of each device arrived at the gateway. The value can be old."),
        t("The lines are no radio paths: the gateway does not say whether a repeater is in between."),
      ].join(" ")));
  }

  _warning(texts) {
    return el("div", { className: "note" }, icon("mdi:alert"), el("div", {}, ...texts.map((text) => el("p", {}, text))));
  }

  _needsLook(device) {
    return missesLinks(device) || isOdd(device);
  }

  /** What to know before trusting the plan. */
  _notes() {
    const { available, loaded, devices, links } = this._gateway;
    const warnings = [];
    const fine = [];
    const short = [];
    if (!loaded) {
      return this._warning([t("This gateway is not connected yet, so nothing is known about its links.")]);
    }
    if (!available) warnings.push(t("The gateway is not answering right now. You see the last known state."));
    const odd = links.filter((link) => this._odd(link)).length;
    if (odd) {
      warnings.push(odd === 1 ? t("One link leads to an unknown or deleted device.")
        : t("{number} links lead to unknown or deleted devices.", { number: odd }));
    }
    const missing = devices.filter(missesLinks).length;
    if (missing) {
      warnings.push(missing === 1 ? t("Links are missing for one actuator. The gateway has none stored for it.")
        : t("Links are missing for {number} actuators. The gateway has none stored for them.", { number: missing }));
    }
    const read = devices.filter((device) => device.tables_known);
    const dated = read.filter((device) => device.tables_read_at);
    if (read.length && !dated.length) {
      short.push(t("Age of the links unknown"));
      fine.push(t("Age unknown: the gateway does not say when it last read the links from the actuators. Recent changes may be missing."));
    } else if (dated.length < read.length) {
      short.push(t("Age of some links unknown"));
      fine.push(t("Age unknown for {number} of {total} actuators. Recent changes may be missing there.",
        { number: read.length - dated.length, total: read.length }));
    } else if (dated.length) {
      const oldest = Math.min(...dated.map((device) => Date.parse(device.tables_read_at)));
      short.push(t("Links from {when} or later", { when: when(oldest) }));
      fine.push(t("The links were read from the actuators on {when} or later.", { when: when(oldest) }));
    }
    short.push(t("without automations from Home Assistant"));
    fine.push(t("Not included: automations in Home Assistant, buttons on the actuator itself and the connection to the gateway."));
    return el("div", { className: "notes links" }, warnings.length > 0 && this._warning(warnings),
      el("details", { className: "fine" }, el("summary", {}, short.join(" · ")), ...fine.map((text) => el("p", {}, text))));
  }

  /** The devices and links that fit the filter, with the other end of each link. */
  _visible() {
    const query = fold(this._query.trim());
    const signal = this._view === "signal";
    const filtered = Boolean(query || this._room || this._problems);
    const fits = (device) => {
      if (signal && !isListed(device)) return false;
      if (this._room && roomOf(device) !== this._room) return false;
      if (!signal && this._problems && !this._needsLook(device)) return false;
      if (query && !fold([nameOf(device), roomName(roomOf(device)), device.id, t(KINDS[device.kind][0])].join("\n")).includes(query)) {
        return false;
      }
      return signal || query || this._unlinked || this._linked.has(device.key) || this._needsLook(device)
        || device.state === "receiver";
    };
    // The other end of a link has nothing to do with the reception.
    const hits = new Set([...this._devices.values()].filter(fits).map((device) => device.key));
    const links = signal ? [] : this._links.filter((link) => !filtered || hits.has(link.source) || hits.has(link.target));
    const keys = new Set([...hits, ...links.flatMap((link) => [link.source, link.target])]);
    return { links, devices: [...this._devices.values()].filter((device) => keys.has(device.key)) };
  }

  _renderContent() {
    this._resize.disconnect();
    this._shown = [];
    this._ages = [];
    this._plan = null;
    this._cards = [];
    const { links, devices } = this._visible();
    if (!devices.length) {
      const filtered = this._query.trim() || this._room || (this._view !== "signal" && this._problems);
      this._content.replaceChildren(...(this._gateway.loaded ? [el("div", { className: "empty" },
        el("p", {}, filtered ? t("Nothing matches the filter.") : t("There are no direct links.")),
        filtered && el("button", { className: "btn", type: "button", onclick: () => this._reset() }, t("Reset filter")))] : []));
      return;
    }
    const rooms = unique(devices.map(roomOf)).sort(compareRooms)
      .map((room) => [room, devices.filter((device) => roomOf(device) === room)
        .sort((a, b) => compare(nameOf(a), nameOf(b)))]);
    if (this._view === "list") {
      this._content.replaceChildren(this._list(rooms, links));
      return;
    }
    this._details = el("div", { className: "details", "aria-live": "polite" });
    if (this._view === "signal") {
      this._content.replaceChildren(this._reception(rooms), this._details);
    } else this._content.replaceChildren(el("div", { className: "canvas" }, links.length > 0 && this._legend(links),
      this._diagram(rooms, links), ...this._rest(devices)), this._details);
    this._resize.observe(this._plan);
    this._showSelection();
  }

  _reset() {
    this._query = "";
    this._search.value = "";
    this._room = "";
    this._problems = false;
    this._render();
  }

  _sample(kind, text) {
    return el("span", {}, this._stroke(kind), text);
  }

  /** How a line of this kind looks. */
  _stroke(kind) {
    return svg("svg", { viewBox: "0 0 34 10", "aria-hidden": "true" },
      svg("g", { class: `link ${kind}` }, svg("path", { class: "line", d: "M0 5H34" })));
  }

  _legend(links) {
    return el("div", { className: "notes" },
      el("p", { className: "hint" }, t("Tap a device or a line to see only what belongs to it.")),
      el("div", { className: "legend" },
        links.some((link) => link.direction === "listens" && !this._odd(link)) && this._sample("", t("Direct link")),
        links.some((link) => this._odd(link)) && this._sample("odd", t("Unknown or deleted device")),
        links.some((link) => link.direction === "reports") && this._sample("reports", t("Status report"))));
  }

  // -- find a wall switch -------------------------------------------------------

  /** Listen for a minute to what the gateway hears; nothing is sent to it. */
  async _startHunt() {
    this._endHunt();
    const hunt = { entry: this._entry, listening: true, ends: null, missed: false, error: null, presses: new Map() };
    this._hunt = hunt;
    this._drawHunt();
    hunt.tick = setInterval(() => this._countDown(), 500);
    // The links may have changed since the page was opened.
    await this._load();
    if (!hunt.listening) return;
    try {
      const unsubscribe = await this._hass.connection.subscribeMessage((message) => this._onHunt(hunt, message),
        { type: COMMAND_FIND, entry_id: hunt.entry }, { resubscribe: false });
      hunt.unsubscribe = () => unsubscribe().catch(() => {});
      if (!hunt.listening) hunt.unsubscribe();
    } catch (error) {
      window.dispatchEvent(new CustomEvent("opus-page-error", { detail: error }));
      if (!hunt.listening) return;
      hunt.error = error?.code === "not_connected"
        ? t("The gateway is not connected right now, so no wall switch can be heard.") : t("The search could not be started.");
      this._endHunt();
    }
  }

  _onHunt(hunt, message) {
    if (!hunt.listening) return;
    if (message.event === "start") {
      hunt.ends = Date.now() + message.seconds * 1000;
      this._noteHunt();
      this._countDown();
    } else if (message.event === "end") {
      hunt.complete = true;
      this._endHunt(message.interrupted);
    } else {
      // One entry per rocker, the last one first.
      const key = `${message.device.key} ${message.rocker}`;
      hunt.presses.get(key)?.card?.remove();
      hunt.presses.delete(key);
      hunt.presses.set(key, message);
      this._addPress(message);
    }
  }

  _endHunt(missed = false) {
    const hunt = this._hunt;
    if (!hunt?.listening) return;
    hunt.listening = false;
    hunt.missed = missed;
    clearInterval(hunt.tick);
    hunt.unsubscribe?.();
    this._drawHunt();
  }

  _closeHunt() {
    this._endHunt();
    this._hunt = null;
    this._drawHunt();
  }

  _countDown() {
    const hunt = this._hunt;
    if (!hunt?.listening || !hunt.ends) return;
    const left = hunt.ends - Date.now();
    if (left < -END_GRACE_MS) { hunt.complete = true; this._endHunt(true); }
    else this._left.textContent = t("{seconds} s left", { seconds: Math.max(0, Math.ceil(left / 1000)) });
  }

  _drawHunt() {
    const hunt = this._hunt;
    const active = this.shadowRoot.activeElement;
    const focused = this._finder.contains(active);
    // The card whose button is in use keeps the focus.
    const used = hunt && [...hunt.presses.values()].find((press) => press.card?.contains(active));
    const button = (text, name, onclick) => el("button", { className: "btn", type: "button", onclick }, icon(name), text);
    const start = (text) => button(text, "mdi:gesture-tap-button", () => this._startHunt());
    this._huntBox.className = `finder${hunt ? " open" : ""}`;
    if (!hunt) {
      this._spoken.textContent = "";
      this._huntBox.replaceChildren(el("div", { className: "top" }, start(t("Find a wall switch")),
        this._pageLink("backup", "/link", "btn", "mdi:link-variant-plus", t("Link wall switches"))));
      if (focused) this._finder.querySelector("button").focus();
      return;
    }
    this._left = el("span", { className: "time", role: "timer" });
    this._title = el("h2");
    this._note = el("div", { className: "notes" });
    this._heardList = el("div", { className: "heard", role: "log" });
    this._huntBox.replaceChildren(
      el("div", { className: "top" },
        el("div", {}, this._title,
          hunt.listening && el("p", {}, t("It works as usual while you search: whatever it controls will switch, and automations react to it."))),
        this._left,
        hunt.listening ? button(t("Stop"), "mdi:stop", () => this._endHunt()) : start(t("Search again")),
        !hunt.listening && button(t("Close"), "mdi:close", () => this._closeHunt())),
      this._note, this._heardList);
    for (const press of hunt.presses.values()) this._addPress(press);
    this._noteHunt();
    this._countDown();
    if (focused) (used?.card.querySelector("button") || this._finder.querySelector("button")).focus({ preventScroll: true });
  }

  _noteHunt() {
    const { error, missed, listening, ends, presses, complete } = this._hunt;
    this._title.textContent = !listening ? t("Search ended")
      : ends ? t("Now press the wall switch.") : t("The search is starting …");
    const several = new Set([...presses.values()].map(({ device }) => device.key)).size > 1;
    const texts = [
      error,
      missed && t("The connection was interrupted during the search, so a press may be missing."),
      // Not after stopping early: then it says nothing about the switch.
      !listening && !error && !presses.size && (complete || missed)
        && t("No wall switch was heard. It may be out of the gateway's range, or the gateway does not pass on switches it does not know."),
      several && t("Several wall switches were heard. Compare the times to tell which one is yours."),
    ].filter(Boolean);
    const shown = texts.join("\n");
    if (this._note.dataset.shown !== shown) this._note.replaceChildren(...(texts.length ? [this._warning(texts)] : []));
    this._note.dataset.shown = shown;
    this._note.hidden = !texts.length;
    const spoken = [this._title.textContent, ...texts].join(" ");
    if (this._spoken.textContent !== spoken) this._spoken.textContent = spoken;
  }

  _addPress(press) {
    press.card = this._pressCard(press);
    this._heardList.prepend(press.card);
    this._noteHunt();
  }

  /** The links may have changed since the switch was pressed. */
  _refreshPresses() {
    if (!this._hunt) return;
    const active = this.shadowRoot.activeElement;
    for (const [id, press] of this._hunt.presses) {
      const old = press.card;
      // After a restart an unknown switch has another key: its links are lost.
      if (this._hunt.stale && press.linked && press.device.state !== "known" && !this._devices.has(press.device.key)) {
        this._hunt.presses.delete(id);
        old.remove();
        continue;
      }
      press.card = this._pressCard(press);
      const used = old.contains(active);
      old.replaceWith(press.card);
      if (used) press.card.querySelector("button")?.focus({ preventScroll: true });
    }
    this._noteHunt();
  }

  /** The switch, the pressed rocker and what the switch controls directly. */
  _pressCard(press) {
    const { at, rocker, button } = press;
    // Its name may have been changed since then.
    const device = this._devices.get(press.device.key) || press.device;
    const own = this._links.filter((link) => link.source === device.key && link.direction === "listens");
    const exact = rocker && rocker !== "several";
    // A rocker the page has no letter for cannot be compared with the pressed one.
    const named = (link) => ["A", "B", "C", "D", "all"].includes(link.rocker);
    const here = own.filter((link) => !rocker || !exact || link.rocker === rocker || link.rocker === "all");
    const unstated = own.filter((link) => !here.includes(link) && !named(link));
    const others = own.filter((link) => !here.includes(link) && named(link));
    press.linked = own.length > 0;
    const itself = ["light", "switch", "cover", "climate"].includes(device.kind);
    const pressed = exact ? t("Rocker {rocker}, button {button}", { rocker, button })
      : rocker ? t("Several rockers at once") : t("The gateway does not say which rocker it was");
    const group = (title, links) => links.length > 0 && el("div", {}, el("h4", {}, title),
      el("ul", {}, ...links.map((link) => el("li", {}, this._sentence(link, device.key)))));
    // An actuator reports the press of a switch linked to it under its own name.
    const inbound = itself ? this._links.filter((link) => link.target === device.key && link.direction === "listens"
      && this._devices.get(link.source).kind === "button") : [];
    const fitting = exact ? inbound.filter((link) => link.rocker === rocker || link.rocker === "all" || !named(link)) : inbound;
    const senders = fitting.length ? fitting : inbound;
    const shortened = isStranger(device);
    return el("div", { className: `press${isOdd(device) ? " odd" : ""}` },
      el("div", { className: "head" }, el("h3", {}, nameOf(device)), el("span", { className: "time" }, clock(at))),
      el("p", {}, [device.area || (shortened ? null : t("Without room")), pressed].filter(Boolean).join(" · ")),
      !rocker && device.state !== "known" && el("p", { className: "muted" },
        t("It can also be another device that sends in the same way, such as a window handle.")),
      device.state !== "known" && el("p", {}, this._state(device)),
      shortened && el("p", { className: "muted" },
        t("Only the end of the address is shown: it may belong to another gateway, whose address is its password.")),
      itself && el("p", {},
        t("The actuator reported this press: a button of its own, or a wall switch linked to it. The gateway named no other sender.")),
      group(exact && fitting.length ? t("Wall switches linked to this rocker of the actuator") : t("Wall switches linked to the actuator"), senders),
      group(exact ? t("This rocker controls") : t("Controls"), here),
      exact && !here.length && !unstated.length && others.length > 0 && el("p", {}, t("This rocker controls nothing directly.")),
      group(t("Links whose rocker is unclear"), unstated),
      group(t("The other rockers of this switch"), others),
      !own.length && !itself && el("p", {}, t("No actuator is linked to it directly. Automations can still use it.")),
      this._gateway.devices.some(missesLinks) && el("p", { className: "muted" },
        t("The gateway has no links stored for some actuators, so there may be more.")),
      !this._only && (own.length > 0 || senders.length > 0) && el("button", { className: "btn", type: "button", onclick: () => this._showInPlan(device.key) },
        icon("mdi:file-tree"), t("Show in the plan")));
  }

  _showInPlan(key) {
    if (!this._devices.has(key)) return;
    if (this._view !== "plan") { this._view = "plan"; this._render(); }
    this._select(key, true);
  }

  // -- plan ---------------------------------------------------------------------

  /**
   * A tree from left to right: room, wall switch or sensor, rocker, actuators.
   * An actuator with several wall switches appears at each of them. How a
   * device reaches the gateway is not known, so the tree does not show it.
   */
  _diagram(rooms, links) {
    this._cards = [];
    this._shown = [];
    this._lines = svg("svg", { class: "lines", "aria-hidden": "true" });
    const branches = rooms.map(([room, devices]) => [room, devices
      .map((device) => [device, links.filter((link) => link.source === device.key)])
      .filter(([, own]) => own.length)]).filter(([, sources]) => sources.length);
    this._plan = el("div", { className: "plan" }, this._lines,
      branches.length > 0 && el("div", { className: "cols head" }, el("div", {}, t("Room")),
        el("div", {}, el("span", {}, t("Wall switches and sensors")), el("span", {}, t("Actuators")))),
      ...branches.map(([room, sources]) => this._roomBranch(room, sources)));
    return this._plan;
  }

  _roomBranch(room, sources) {
    const tile = el("span", { className: "tile" }, icon(room === UNKNOWN_ROOM ? "mdi:help" : "mdi:floor-plan"));
    const place = el("div", { className: "place" }, tile, el("h2", {}, roomName(room)));
    this._cards.push({ links: sources.flatMap(([, own]) => own), card: place });
    return el("section", { className: "room" }, place, el("div", { className: "branches" },
      ...sources.map(([source, own]) => {
        const branch = this._sourceBranch(source, own);
        this._line({ links: own }, "group", place, tile, branch.card);
        return branch.row;
      })));
  }

  /** One wall switch or sensor with a fork for each of its rockers. */
  _sourceBranch(source, links) {
    const card = this._node(source, [this._state(source)], "source");
    const label = (link) => (link.direction === "reports" ? t("Status report") : rockerText(link, source) || "");
    const forks = unique(links.map(label)).sort(compare).map((text) => {
      const own = links.filter((link) => label(link) === text);
      const reports = own.every((link) => link.direction === "reports");
      const pill = el("div", { className: `pill${text ? "" : " none"}${reports ? " reports" : ""}` }, text);
      this._cards.push({ links: own, card: pill });
      this._line({ links: own }, reports ? "reports" : "", card, card.firstChild, pill);
      const leaves = own.map((link) => [link, this._devices.get(link.target)])
        .sort(([, a], [, b]) => compare(nameOf(a), nameOf(b)))
        .map(([link, target]) => {
          const leaf = this._node(target, this._about(link, source, target));
          this._line({ links: [link] }, this._odd(link) ? "odd" : reports ? "reports" : "", pill, pill, leaf, link);
          return leaf;
        });
      return el("div", { className: "fork" }, pill, el("div", { className: "leaves" }, ...leaves));
    });
    return { card, row: el("div", { className: "branch" }, card, el("div", { className: "forks" }, ...forks)) };
  }

  /** What to say about an actuator at one of its links. */
  _about(link, source, target) {
    const others = unique(this._gateway.links.filter((other) => other.target === target.key).map((other) => other.source))
      .filter((key) => key !== source.key).length;
    return [
      link.direction === "reports" ? rockerText(link, source) : channelText(link, target),
      ...extras(link).filter((text) => text !== t("Status report")),
      target.area !== source.area && target.area,
      this._state(target),
      others === 1 && t("Linked to one more device"),
      others > 1 && t("Linked to {number} more devices", { number: others }),
    ];
  }

  _node(device, about, kind = "", tint = device.symbol === "light" ? "light" : device.kind) {
    const card = el("button", { type: "button", className: `node ${tint} ${kind}${isOdd(device) ? " odd" : ""}${device.disabled ? " disabled" : ""}`, "aria-pressed": "false",
      onclick: () => this._select(this._selected === device.key ? null : device.key) },
    el("span", { className: "tile" }, icon(isOdd(device) ? "mdi:alert" : SYMBOLS[device.symbol] || KINDS[device.kind][1])),
    el("span", { className: "text" }, el("span", { className: "name" }, nameOf(device)),
      ...[device.outputs, device.disabled && t("Disabled in Home Assistant"), ...about].filter(Boolean).map((part) => el("span", { className: "meta" }, part))));
    this._cards.push({ key: device.key, card });
    return card;
  }

  /** Devices the tree has no place for: nothing controls or uses them. */
  _rest(devices) {
    const links = this._gateway.links;
    const controlled = new Set(links.filter((link) => link.direction === "listens").map((link) => link.target));
    const section = (title, own) => own.length > 0 && el("section", { className: "rest" }, el("h2", {}, title),
      el("div", { className: "tiles" }, ...own.sort((a, b) => compareRooms(roomOf(a), roomOf(b)) || compare(nameOf(a), nameOf(b)))
        .map((device) => this._node(device, [device.area, this._stateAsTarget(device)]))));
    return [
      section(t("Actuators without a wall switch or sensor"),
        devices.filter((device) => device.actuator && !controlled.has(device.key))),
      section(t("Wall switches and sensors without links"),
        devices.filter((device) => !device.actuator && !this._linked.has(device.key) && device.state !== "receiver")),
      section(t("Other receivers of status reports"), devices.filter((device) => device.state === "receiver")),
    ].filter(Boolean);
  }

  // -- reception ----------------------------------------------------------------

  /** The gateway, the rooms and how strongly each device was heard, weakest first. */
  _reception(rooms) {
    this._cards = [];
    this._shown = [];
    this._lines = svg("svg", { class: "lines", "aria-hidden": "true" });
    const tile = el("span", { className: "tile" }, icon("mdi:router-wireless"));
    const gateway = el("div", { className: "place" }, tile, el("h2", {}, t("Gateway")));
    this._cards.push({ keys: rooms.flatMap(([, devices]) => devices.map(({ key }) => key)), card: gateway });
    const level = (device) => device.signal || "none";
    const branches = rooms.map(([room, devices]) => {
      const spot = el("span", { className: "tile" }, icon("mdi:floor-plan"));
      const place = el("div", { className: "place" }, spot, el("h2", {}, roomName(room)));
      const keys = devices.map(({ key }) => key);
      this._cards.push({ keys, card: place });
      this._line({ keys }, "group", gateway, tile, place);
      const leaves = [...devices].sort((a, b) => (a.dbm ?? 1) - (b.dbm ?? 1) || compare(nameOf(a), nameOf(b))).map((device) => {
        const [word, symbol] = SIGNALS[level(device)];
        const value = device.signal ? `${t("{dbm} dBm", { dbm: device.dbm })} · ${t(word)}` : t(word);
        const leaf = this._node(device, [
          el("span", { className: `signal ${level(device)}` }, icon(symbol), value), this._relayed(device), this._aging(device)], "", level(device));
        if (device.signal) {
          // From -100 dBm, hardly received, to -50 dBm, right beside the gateway.
          const share = Math.max(4, Math.min(100, (device.dbm + 100) * 2));
          leaf.append(el("span", { className: "meter", "aria-hidden": "true" }, el("i", { style: `width: ${share}%` })));
        }
        this._line({ keys: [device.key] }, `signal ${level(device)}`, place, spot, leaf, device.key);
        return leaf;
      });
      return el("section", { className: "room" }, place, el("div", { className: "leaves" }, ...leaves));
    });
    const { good, actuator, other } = this._gateway.signal_limits;
    const limits = { good: t("stronger than {limit} dBm", { limit: good }),
      close: t("from {limit} dBm", { limit: good }),
      relayed: t("Too weak on its own, but a repeater passes the messages on. Leave it switched on."),
      weak: t("Switches, dimmers and blinds from {actuator} dBm, others below {other} dBm. Messages can get lost.", { actuator, other }) };
    const levels = rooms.flatMap(([, devices]) => devices.map(level));
    const summary = SIGNAL_ORDER.filter((name) => levels.includes(name)).map((name) => el("div", { className: `level ${name}` },
      el("b", {}, icon(SIGNALS[name][1]), el("span", {}, String(levels.filter((other) => other === name).length)),
        t(SIGNALS[name][0]), this._stroke(name)), limits[name]));
    this._plan = el("div", { className: "plan" }, this._lines, el("div", { className: "radio" }, gateway,
      el("div", { className: "plan inner" }, ...branches)));
    return el("div", { className: "canvas" }, el("div", { className: "levels" }, ...summary), this._plan);
  }

  /** What arrives through a repeater, next to the direct value. */
  _relayed(device) {
    return device.repeater_dbm === null ? null
      : el("span", {}, t("{dbm} dBm through a repeater", { dbm: device.repeater_dbm }));
  }

  _aging(device) {
    const text = this._heard(device);
    if (!text) return null;
    const node = el("span", {}, text);
    this._ages.push([node, device]);
    return node;
  }

  /** When the device was last heard; the signal strength is from then. */
  _heard(device) {
    if (!device.signal) return null;
    return device.last_seen ? t("received {when}", { when: ago(device.last_seen) }) : t("time unknown");
  }

  /** Add a line from one node to the next; `target` is what a click on it selects. */
  _line(lit, kind, from, spot, to, target = null) {
    const line = svg("path", { class: "line" });
    const dot = svg("circle", { class: "dot", r: 4 });
    // Only the last piece has the colour of the device; the trunk is shared.
    const base = kind.startsWith("signal") ? svg("path", { class: "base" }) : null;
    // Reception is no way anything is switched, so nothing runs there.
    const run = base ? null : svg("path", { class: "run" });
    const group = svg("g", { class: `link ${kind}` }, ...(base ? [base] : []), line, ...(run ? [run] : []), dot);
    let hit = null;
    if (target) {
      hit = svg("path", { class: "hit" });
      hit.addEventListener("click", () => this._select(this._selected === target ? null : target));
      group.append(hit);
    }
    this._lines.append(group);
    this._shown.push({ ...lit, group, base, line, run, dot, hit, from, spot, to });
  }

  _state(device) {
    if (device.state === "waiting") return t("Found by the gateway, not added yet");
    if (["unknown", "receiver", "base"].includes(device.state)) return t("Not known to this gateway");
    if (device.state === "named") return t("Named by you, not known to this gateway");
    if (device.state === "deleted") return t("Deleted on the gateway");
    if (lacksLinks(device)) return t("Links unknown");
    return this._linked.has(device.key) ? null : t("No direct link");
  }

  /** An actuator that only reports to others is not controlled by them. */
  _stateAsTarget(device) {
    if (device.state === "receiver") {
      const number = unique(this._gateway.links.filter((link) => link.target === device.key).map((link) => link.source)).length;
      return number === 1 ? t("One device reports its status here") : t("{number} devices report their status here", { number });
    }
    const controlled = this._gateway.links.some((link) => link.target === device.key && link.direction === "listens");
    return this._state(device) || (controlled || !device.actuator ? null : t("Controlled by no other device"));
  }

  /** Draw every line at right angles, along one trunk per parent. */
  _draw() {
    if (!this._plan || !this.isConnected) return;
    const origin = this._plan.getBoundingClientRect();
    // Measure first, then write, so the browser lays out the page only once.
    const children = new Map();
    for (const { from } of this._shown) children.set(from, (children.get(from) || 0) + 1);
    const spots = this._shown.map(({ from, spot, to }) => {
      const target = to.querySelector(".tile") || to;
      const [column, a, b] = [from, spot, target].map((node) => node.getBoundingClientRect());
      const stacked = a.bottom <= b.top && b.left - a.right < 16;
      return { stacked, x1: (stacked ? a.left + a.width / 2 : a.right) - origin.left,
        y1: (stacked ? a.bottom : a.top + a.height / 2) - origin.top,
        // Every branch of a parent turns at the same place, right of its text.
        trunk: Math.max(column.right, a.right) - origin.left,
        x2: b.left - origin.left, y2: b.top + b.height / 2 - origin.top };
    });
    this._shown.forEach(({ from, base, line, run, dot, hit }, index) => {
      const { stacked, x1, y1, trunk, x2, y2 } = spots[index];
      const middle = trunk + Math.min(18, (x2 - trunk) / 2);
      const bend = Math.min(12, Math.abs(y2 - y1) / 2, Math.abs(x2 - middle));
      const down = Math.sign(y2 - y1);
      let start = `M${x1} ${y1}H${middle}`;
      let bent = "";
      let turn = `${middle} ${y1}`;
      if (stacked) {
        // On a phone the parent is above its devices, the line runs down from it.
        turn = `${x1} ${y2 - 8}`;
        start = `M${x1} ${y1}V${y2 - 8}`;
        bent = `Q${x1} ${y2} ${x1 + 8} ${y2}`;
      } else if (bend >= 1) {
        turn = `${middle} ${y2 - down * bend}`;
        start += `V${y2 - down * bend}`;
        bent = `Q${middle} ${y2} ${middle + bend} ${y2}`;
      }
      const path = `${start}${bent}H${x2}`;
      base?.setAttribute("d", start);
      line.setAttribute("d", base ? `M${turn}${bent}H${x2}` : path);
      run?.setAttribute("d", path);
      hit?.setAttribute("d", path);
      // A knot only where a line divides.
      dot.setAttribute("r", !stacked && children.get(from) > 1 ? 4 : 0);
      dot.setAttribute("cx", middle);
      dot.setAttribute("cy", y1);
    });
  }

  // -- selection ----------------------------------------------------------------

  _select(selected, jump = false) {
    this._selected = selected;
    const missing = () => jump && !this._cards.some(({ key }) => key === selected);
    if (missing()) this._reset();
    // The reception leaves out unknown and deleted devices.
    if (!this._only && missing()) { this._view = "plan"; this._render(); }
    // An actuator that only reports its status is among those without links.
    if (!this._only && missing()) { this._unlinked = true; this._render(); }
    // Inside another tab only the one view exists.
    if (this._only && missing()) this._selected = null;
    this._showSelection();
    const focused = this.shadowRoot.activeElement;
    const cards = this._cards.filter(({ key }) => key === selected).map(({ card }) => card);
    // The same actuator can be there several times: stay at the one just used.
    const card = cards.includes(focused) ? focused : cards[0];
    if (!card) return;
    // The details must not cover the device they belong to.
    if (jump || card.getBoundingClientRect().bottom > this._details.getBoundingClientRect().top) {
      card.scrollIntoView({ block: "center" });
    }
    if (jump) card.focus({ preventScroll: true });
  }

  _showSelection() {
    const selected = this._selected;
    const chosen = typeof selected === "string";
    const lit = new Set(chosen ? [selected] : []);
    const isOn = (link) => (chosen ? link.source === selected || link.target === selected : link === selected);
    const signal = this._view === "signal";
    const lights = ({ links, keys }) => Boolean(selected) && (keys ? keys.includes(selected) : links.some(isOn));
    for (const link of this._gateway.links) {
      if (selected && !signal && isOn(link)) { lit.add(link.source); lit.add(link.target); }
    }
    for (const { group, ...lines } of this._shown) {
      const on = lights(lines);
      group.classList.toggle("on", on);
      // A highlighted line lies on top of the others it shares a trunk with.
      if (on) this._lines.append(group);
    }
    this._plan.closest(".canvas").classList.toggle("selecting", Boolean(selected));
    for (const { key, card, ...group } of this._cards) {
      card.classList.toggle("on", key ? lit.has(key) : lights(group));
      if (key) card.setAttribute("aria-pressed", String(key === selected));
    }
    this._details.hidden = !selected;
    this._details.replaceChildren(...(selected ? this._describe(selected) : []));
  }

  _describe(selected) {
    const close = el("button", { className: "icon", type: "button", title: t("Clear selection"),
      "aria-label": t("Clear selection"), onclick: () => this._select(null) }, icon("mdi:close"));
    if (typeof selected !== "string") {
      return [el("div", { className: "top" }, el("div", {}, el("h2", {}, t("Selected link")), el("p", {}, this._sentence(selected))), close)];
    }
    const device = this._devices.get(selected);
    const { links } = this._gateway;
    const facts = [t(KINDS[device.kind][0]), device.area, t("Address {id}", { id: device.id })];
    if (device.signal) {
      facts.push([`${t("{dbm} dBm", { dbm: device.dbm })} (${t(SIGNALS[device.signal][0])})`,
        device.repeater_dbm === null ? null : t("{dbm} dBm through a repeater", { dbm: device.repeater_dbm }),
        device.last_seen ? t("received {when}", { when: when(device.last_seen) }) : t("time unknown")].filter(Boolean).join(", "));
    }
    if (device.tables_known) {
      facts.push(device.tables_read_at ? t("Links read on {when}", { when: when(device.tables_read_at) }) : t("Age of the links unknown"));
    }
    const group = (title, end, direction) => {
      const own = links.filter((link) => link[end === "target" ? "source" : "target"] === selected && link.direction === direction);
      return own.length ? el("div", {}, el("h3", {}, title), el("ul", {}, ...own.map((link) => {
        const other = this._devices.get(link[end]);
        return el("li", {}, el("button", { type: "button", title: t("{device}, show in the plan", { device: nameOf(other) }),
          onclick: () => this._select(other.key, true) }, this._sentence(link, selected)));
      }))) : null;
    };
    const parts = [group(t("Controls"), "target", "listens"), group(t("Is controlled by"), "source", "listens"),
      group(t("Reports to"), "target", "reports"), group(t("Gets reports from"), "source", "reports")].filter(Boolean);
    const state = this._state(device);
    return [
      el("div", { className: "top" }, el("div", {}, el("h2", {}, nameOf(device)),
        el("p", { className: "muted" }, facts.filter(Boolean).join(" · "))), close),
      state && el("p", {}, state),
      device.state === "unknown" && el("p", {}, t("This device may have been deleted, or it was never added to this gateway.")),
      device.state === "receiver" && el("p", {}, t("This can be a second or former gateway or a service tool. If it is no longer in use, “Link wall switches” can take it out of the devices.")),
      device.state === "base" && el("p", {}, t("A gateway or a radio stick sends from this address, for example the stick of the configuration tool.")),
      device.state === "waiting" && el("p", {}, t("You can add this device under Settings, Repairs.")),
      lacksLinks(device) && el("p", {}, t("The gateway has no links stored for this device. It may still be linked.")),
      canBeNamed(device) && !device.name && el("p", {}, t("Do you know this switch? Give it a name, then it no longer needs a look.")),
      canBeNamed(device) && this._nameForm(device),
      ...parts,
    ].filter(Boolean);
  }

  /** Kept while the page is open, so a refresh takes neither the text nor the focus. */
  _nameForm(device) {
    const name = device.name || "";
    const context = [this._entry, device.key, language].join();
    const kept = this._naming;
    if (kept?.context === context) {
      // Text that was typed since then stays.
      if (kept.name !== name && [kept.name, kept.sent].includes(kept.input.value)) kept.input.value = name;
      kept.name = name;
      return kept.form;
    }
    const input = el("input", { type: "text", id: "switch-name", value: name, maxLength: NAME_LENGTH, autocomplete: "off" });
    const save = el("button", { className: "btn", type: "submit" }, t("Save"));
    const error = el("p", { className: "failed", role: "alert" });
    const form = el("form", { className: "naming" }, el("label", { htmlFor: "switch-name" }, t("Name of this wall switch")),
      el("div", { className: "row" }, input, save), error,
      el("p", { className: "muted" }, t("The name is only saved in Home Assistant. An empty name removes it.")));
    const naming = { context, name, sent: null, input, form };
    const entry = this._entry;
    let busy = false;
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (busy) return;
      // A disabled button would lose the focus.
      busy = true;
      save.setAttribute("aria-disabled", "true");
      error.textContent = "";
      naming.sent = input.value;
      try {
        await this._hass.callWS({ type: COMMAND_NAME, entry_id: entry, key: device.key, name: naming.sent });
        await this._load();
      } catch (err) {
        window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
        error.textContent = t("The name could not be saved. Refresh the page and try again.");
      } finally {
        busy = false;
        save.removeAttribute("aria-disabled");
      }
    });
    this._naming = naming;
    return form;
  }

  /**
   * "Switch hall, rocker A → Ceiling light, channel 1 (all off)".
   * The device whose links are listed is not named again in each of them.
   */
  _sentence(link, known = null) {
    const [source, target] = [this._devices.get(link.source), this._devices.get(link.target)];
    const end = (device, detail) => [device.key !== known && nameOf(device), detail].filter(Boolean).join(", ");
    const more = extras(link).filter((text) => !known || text !== t("Status report"));
    const ends = [end(source, rockerText(link, source)), end(target, channelText(link, target))].filter(Boolean);
    return `${ends.join(" → ")}${more.length ? ` (${more.join(", ")})` : ""}`;
  }

  // -- list ---------------------------------------------------------------------

  _list(rooms, links) {
    const targets = new Set(links.map((link) => link.target));
    const sources = new Set(links.map((link) => link.source));
    const entry = (device) => {
      const own = links.filter((link) => link.target === device.key);
      const state = this._stateAsTarget(device);
      return el("div", { className: `entry${isOdd(device) ? " odd" : ""}` }, el("h3", {}, nameOf(device)),
        state && el("p", { className: "muted" }, state),
        own.length > 0 && el("ul", {}, ...own.map((link) => {
          const source = this._devices.get(link.source);
          const about = [nameOf(source), source.area, isOdd(source) && this._state(source), rockerText(link, source)];
          const channel = channelText(link, device);
          return el("li", { className: isOdd(source) ? "odd" : "" }, [about.filter(Boolean).join(", "),
            channel && ` → ${channel}`, ...extras(link).map((text) => ` · ${text}`)].filter(Boolean).join(""));
        })));
    };
    return el("div", { className: "list" }, ...rooms
      // A device that only controls others is named at each of them.
      .map(([room, devices]) => [room, devices.filter((device) => targets.has(device.key) || device.actuator
        || !sources.has(device.key))])
      .filter(([, devices]) => devices.length)
      .map(([room, devices]) => el("section", {}, el("h2", {}, roomName(room)), ...devices.map(entry))));
  }
}

if (!customElements.get("opus-link-plan")) customElements.define("opus-link-plan", OpusLinkPlan);
