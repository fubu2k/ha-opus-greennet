/**
 * Link wall switches and sensors directly to actuators, as its own view of the
 * backup page. Such a link works without Home Assistant and without the gateway.
 *
 * The page loads this file when the view is opened and hands over its building
 * blocks. Everything from the gateway is set as text, never as HTML.
 */

/** German texts; the English ones are in the code. */
export const GERMAN = {
  "Button": "Taster",
  "Which button or sensor?": "Welcher Taster oder Sensor?",
  "A direct link also works when Home Assistant or the gateway is off.":
    "Eine direkte Verknüpfung funktioniert auch, wenn Home Assistant oder das Gateway aus ist.",
  "No gateway is connected right now.": "Gerade ist kein Gateway verbunden.",
  "Select all": "Alle auswählen",
  "Select none": "Keine auswählen",
  "Loading the devices …": "Geräte werden geladen …",
  "Find it by pressing": "Durch Drücken finden",
  "Stop searching": "Suche beenden",
  "Now press the wall switch. It works as usual: whatever it controls will switch.":
    "Drücke jetzt den Taster. Er funktioniert wie immer: Was er steuert, schaltet dabei.",
  "Nothing was heard. Choose it from the list or type its address.":
    "Nichts gehört. Wähle ihn aus der Liste oder gib seine Adresse ein.",
  "The search could not be started.": "Die Suche konnte nicht gestartet werden.",
  "Heard: {name}. Which one did you press?": "Gehört: {name}. Welchen hast du gedrückt?",
  "The gateway often only hears the actuator that reacts, so its linked buttons are listed too.":
    "Das Gateway hört oft nur das Gerät, das reagiert. Deshalb stehen hier auch die Taster, die damit verknüpft sind.",
  "Heard: {name}. It cannot be linked here.": "Gehört: {name}. Damit lässt sich hier nichts verknüpfen.",
  "Former gateway in the devices?": "Früheres Gateway in den Geräten?",
  "These devices also report their state to somebody this gateway does not know. That can be a former gateway or a service tool. Such an entry takes one of the few places for receivers.":
    "Diese Geräte melden ihren Zustand auch an jemanden, den dieses Gateway nicht kennt. Das kann ein früheres Gateway oder ein Service-Werkzeug sein. So ein Eintrag belegt einen der wenigen Plätze für Empfänger.",
  "Leave it alone if a second gateway is in use.": "Lass es so, wenn noch ein zweites Gateway in Betrieb ist.",
  "Receiver {address}": "Empfänger {address}",
  "{devices} report to it": "{devices} melden dorthin",
  "Remove a receiver": "Empfänger entfernen",
  "Which devices should no longer report to it?": "Welche Geräte sollen nicht mehr dorthin melden?",
  "The link to the gateway in use stays, and so do all buttons.": "Die Verknüpfung zum benutzten Gateway bleibt, alle Taster auch.",
  "Back to the buttons": "Zurück zu den Tastern",
  "Does not report there any more.": "Meldet nicht mehr dorthin.",
  "Remove this receiver now?": "Diesen Empfänger jetzt entfernen?",
  "These devices go on reporting to the gateway in use.": "Diese Geräte melden weiter an das benutzte Gateway.",
  "Now test it: switch one of the devices at its button and see whether Home Assistant shows it.":
    "Prüfe es jetzt: Schalte eines der Geräte am Taster und sieh nach, ob Home Assistant es anzeigt.",
  "Not in the list? Type its address": "Nicht in der Liste? Adresse eingeben",
  "The address is on the back of the wall switch, eight characters, 0 to 9 and A to F.":
    "Die Adresse steht hinten auf dem Taster, acht Zeichen, 0 bis 9 und A bis F.",
  "Address of the wall switch": "Adresse des Tasters",
  "Use this address": "Diese Adresse nehmen",
  "An address has eight characters, 0 to 9 and A to F.": "Eine Adresse hat acht Zeichen, 0 bis 9 und A bis F.",
  "Wall switch {address}": "Taster {address}",
  "No button or sensor is known yet. Type the address of a wall switch below.":
    "Noch ist kein Taster oder Sensor bekannt. Gib unten die Adresse eines Tasters ein.",
  "Buttons on the device itself": "Tasten am Gerät selbst",
  "Wall switch": "Taster",
  "Motion detector": "Bewegungsmelder",
  "Sensor": "Sensor",
  "deleted at the gateway": "am Gateway gelöscht",
  "not linked yet": "noch nicht verknüpft",
  "linked to {devices}": "{devices} verknüpft",
  "Link {name}": "{name} verknüpfen",
  "Another button or sensor": "Anderer Taster oder Sensor",
  "Which rocker?": "Welche Wippe?",
  "Rocker {letter}": "Wippe {letter}",
  "All rockers": "Alle Wippen",
  "A double switch has the rockers A and B, a single one only one of them. If it controls something already, “Find it by pressing” shows which.":
    "Ein Doppeltaster hat die Wippen A und B, ein einfacher nur eine davon. Steuert sie schon etwas, zeigt „Durch Drücken finden“, welche es ist.",
  "What should it do?": "Was soll er tun?",
  "Switch on and off": "Ein- und ausschalten",
  "For lamps and sockets, like a light switch. Lamps that can be dimmed are dimmed with it too.":
    "Für Lampen und Steckdosen, wie ein Lichtschalter. Dimmbare Lampen dimmst du damit auch.",
  "Move blinds up and down": "Jalousien hoch- und runterfahren",
  "For blinds and shutters, like a blind switch.": "Für Jalousien und Rollläden, wie ein Jalousieschalter.",
  "All off": "Alles ausschalten",
  "One press switches off all lamps and sockets you choose next, for example when you leave the house.":
    "Ein Druck schaltet alle Lampen und Steckdosen aus, die du gleich auswählst, zum Beispiel beim Verlassen des Hauses.",
  "All on": "Alles einschalten",
  "One press switches on all lamps and sockets you choose next.":
    "Ein Druck schaltet alle Lampen und Steckdosen ein, die du gleich auswählst.",
  "All blinds up": "Alle Jalousien hoch",
  "One press moves all blinds you choose next up.": "Ein Druck fährt alle Jalousien hoch, die du gleich auswählst.",
  "All blinds down": "Alle Jalousien runter",
  "One press moves all blinds you choose next down.": "Ein Druck fährt alle Jalousien runter, die du gleich auswählst.",
  "On at motion": "Bei Bewegung einschalten",
  "You can set next how long it stays on.":
    "Wie lange es an bleibt, kannst du gleich einstellen.",
  "On at motion, only when dark": "Bei Bewegung einschalten, nur wenn es dunkel ist",
  "You can set next how dark it has to be and how long it stays on. Only one detector can tell a device whether it is dark.":
    "Ab welcher Helligkeit und wie lange, kannst du gleich einstellen. Nur ein Melder kann einem Gerät sagen, ob es dunkel ist.",
  "Only tell whether it is dark": "Nur melden, ob es dunkel ist",
  "For a device that another detector switches on.": "Für ein Gerät, das ein anderer Melder einschaltet.",
  "Without a function": "Ohne Funktion",
  "Some devices are linked with several functions at once.": "Manche Geräte sind mit mehreren Funktionen zugleich verknüpft.",
  "Some links have no function set. What the device does then is not known.":
    "Bei manchen Verknüpfungen ist keine Funktion eingestellt. Was das Gerät dann tut, ist nicht bekannt.",
  "Smoke or heat detector": "Rauch- oder Hitzemelder",
  "Wind sensor": "Windwächter",
  "Door or window contact": "Tür- oder Fensterkontakt",
  "Window handle": "Fenstergriff",
  "Switch off at an alarm": "Bei Alarm ausschalten",
  "Switch on at an alarm": "Bei Alarm einschalten",
  "Blinds up at an alarm": "Bei Alarm Jalousien hoch",
  "Blinds down at an alarm": "Bei Alarm Jalousien runter",
  "For example sockets that should have no power then.": "Zum Beispiel Steckdosen, die dann keinen Strom haben sollen.",
  "For example lamps that light the way out.": "Zum Beispiel Lampen, die den Weg nach draußen beleuchten.",
  "For example to keep the way out free.": "Zum Beispiel, damit der Weg nach draußen frei bleibt.",
  "For blinds that should be closed then.": "Für Jalousien, die dann geschlossen sein sollen.",
  "Switch on": "Einschalten",
  "Switch off": "Ausschalten",
  "Move blinds up": "Jalousien hochfahren",
  "Move blinds down": "Jalousien runterfahren",
  "At a fire alarm": "Bei Brandalarm",
  "Works without Home Assistant and gateway: switch lamps on, switch sockets off, move blinds up.":
    "Geht ohne Home Assistant und Gateway: Lampen einschalten, Steckdosen ausschalten, Jalousien hochfahren.",
  "Not with a link: lock the blinds at the top afterwards. An automation in Home Assistant can do that with the switch “Blockage” of the blind.":
    "Geht nicht per Verknüpfung: die Jalousien danach oben sperren. Das kann eine Automation in Home Assistant, mit dem Schalter „Blockierung“ der Jalousie.",
  "Only for detectors with EnOcean radio. Others can only do this through Home Assistant.":
    "Nur für Melder mit EnOcean-Funk. Andere können das nur über Home Assistant.",
  "When: {when}": "Wann: {when}",
  "When you press it": "wenn du drückst",
  "At every motion": "bei jeder Bewegung",
  "At motion, only when it is dark": "bei Bewegung, nur wenn es dunkel ist",
  "At an alarm": "bei Alarm",
  "Only switches and sockets are listed. Dimmers and blinds do not accept a motion detector.":
    "Hier stehen nur Schalter und Steckdosen. Dimmer und Jalousien nehmen keinen Bewegungsmelder an.",
  "Test every link after setting it up: trigger the detector once and see whether every device does what it should.":
    "Prüfe jede Verknüpfung nach dem Einrichten: Löse den Melder einmal aus und sieh nach, ob jedes Gerät tut, was es soll.",
  "Do not move down while open": "Nicht runterfahren, solange offen ist",
  "Stay up, do not move down": "Oben bleiben, nicht runterfahren",
  "As long as it is open": "solange offen ist",
  "The wall switch cannot move the blind down then. Home Assistant still can, so an automation could lock you out. A tilted window does not count as open.":
    "Per Wandschalter fährt die Jalousie dann nicht runter. Home Assistant kann sie weiter runterfahren, eine Automation könnte dich also aussperren. Gekippt zählt nicht als offen.",
  "Test every link after setting it up: open the window or door, press down at the wall switch and see whether the blind stays up.":
    "Prüfe jede Verknüpfung nach dem Einrichten: Mach das Fenster oder die Tür auf, drück am Wandschalter auf runter und sieh nach, ob die Jalousie oben bleibt.",
  "Nothing says what the device does with this link, so it can only be removed here.":
    "Was das Gerät mit dieser Verknüpfung tut, ist nicht dokumentiert. Du kannst sie hier deshalb nur entfernen.",
  "Now: {devices}": "Jetzt: {devices}",
  "{names} and {number} more": "{names} und {number} weitere",
  "Function": "Funktion",
  "Next": "Weiter",
  "Change function": "Funktion ändern",
  "Linked now": "Jetzt verknüpft",
  "Other devices": "Weitere Geräte",
  "Which devices?": "Welche Geräte?",
  "Tick the devices it should control. Devices without a tick are left alone.":
    "Hake an, was er steuern soll. Geräte ohne Haken lässt er in Ruhe.",
  "How dark, and how long?": "Ab wann und wie lange?",
  "How dark?": "Ab wann?",
  "How long?": "Wie lange?",
  "Switches on below (lux)": "Schaltet ein unter (Lux)",
  "Stays on for (minutes)": "Bleibt an für (Minuten)",
  "Now: {value}": "Jetzt: {value}",
  "Now different, {low} to {high}": "Jetzt verschieden, {low} bis {high}",
  "{number} lx": "{number} lx",
  "{number} min": "{number} min",
  "An empty field changes nothing.": "Ein leeres Feld ändert nichts.",
  "{number} s": "{number} s",
  "Does it go off by itself?": "Geht es von selbst aus?",
  "Change nothing": "Nichts ändern",
  "Yes, after this time (mode “Timer”)": "Ja, nach dieser Zeit (Betriebsart „Timer“)",
  "No (mode “Toggle”)": "Nein (Betriebsart „Umschalten“)",
  "Timer": "Timer",
  "Toggle": "Umschalten",
  "another mode": "eine andere Betriebsart",
  "Now different": "Jetzt verschieden",
  "In the mode “Timer” the device also goes off by itself after it was switched on at the wall switch.":
    "In der Betriebsart „Timer“ geht das Gerät auch dann von selbst aus, wenn du es am Wandschalter einschaltest.",
  "The time applies in the mode “Timer” only.": "Die Zeit gilt nur in der Betriebsart „Timer“.",
  "For a motion detector choose the mode “Timer”. In another mode the device may not react to it: {devices}":
    "Wähle für einen Bewegungsmelder die Betriebsart „Timer“. In einer anderen reagiert das Gerät womöglich nicht auf ihn: {devices}",
  "More settings": "Weitere Einstellungen",
  "Warns before it goes off (seconds)": "Warnt vor dem Ausschalten (Sekunden)",
  "Own rocker of the device": "Eigene Wippe des Geräts",
  "Uncouple: it no longer switches the device": "Abkoppeln: Sie schaltet das Gerät nicht mehr",
  "Couple: it switches the device again": "Ankoppeln: Sie schaltet das Gerät wieder",
  "switches the device": "schaltet das Gerät",
  "uncoupled": "abgekoppelt",
  "Once uncoupled, only linked buttons and sensors and Home Assistant switch it. A motion detector can only switch on.":
    "Abgekoppelt schalten es nur noch verknüpfte Taster und Sensoren und Home Assistant. Ein Bewegungsmelder kann nur einschalten.",
  "This is kept in the device that is switched. It applies to everything linked to it, and time, warning and mode to both channels of a double switch.":
    "Das wird im geschalteten Gerät gespeichert. Es gilt für alles, was damit verknüpft ist, Zeit, Warnung und Betriebsart bei einem Doppelschalter für beide Kanäle.",
  "Only switches and sockets have these settings.": "Diese Einstellungen haben nur Schalter und Steckdosen.",
  "Enter {low} to {high}.": "Gib {low} bis {high} ein.",
  "settings for {devices}": "Einstellungen für {devices}",
  "No device here can be linked to it with this function.": "Mit dieser Funktion lässt sich hier kein Gerät damit verknüpfen.",
  "channel {channel}": "Kanal {channel}",
  "does now: {function}": "macht jetzt: {function}",
  "replaces: {function}": "ersetzt: {function}",
  "reacts to all rockers": "reagiert auf alle Wippen",
  "will be linked": "wird verknüpft",
  "will be removed": "wird entfernt",
  "left out when selecting all": "bleibt bei „Alle auswählen“ außen vor",
  "cannot be changed": "lässt sich nicht ändern",
  "Nothing changed yet": "Noch nichts geändert",
  "{number} new": "{number} neu",
  "{number} to remove": "{number} entfernen",
  "Is linked this way already.": "Ist schon so verknüpft.",
  "Nothing is written yet. Look at the links below, then press “Write”.":
    "Noch ist nichts geschrieben. Sieh dir die Verknüpfungen unten an und drücke dann „Schreiben“.",
  "Some of it could not be read by radio. Check it again later.":
    "Ein Teil ließ sich per Funk nicht lesen. Prüfe es später noch einmal.",
  "Change selection": "Auswahl ändern",
  "Link more": "Weitere verknüpfen",
  "Write": "Schreiben",
  "By hand: {names}. Something is left for you to do there, the check says what.":
    "Von Hand: {names}. Dort bleibt etwas für dich zu tun. Was es ist, steht im Ergebnis der Prüfung.",
  "Write these links now?": "Diese Verknüpfungen jetzt schreiben?",
  "The present links of all these devices are saved first, so you can undo this.":
    "Vorher werden die jetzigen Verknüpfungen aller dieser Geräte gesichert, du kannst es also rückgängig machen.",
  "The present links of all these devices are saved first. But the page cannot completely take back the first link of a device. That applies to: {names}.":
    "Vorher werden die jetzigen Verknüpfungen aller dieser Geräte gesichert. Die erste Verknüpfung eines Geräts kann die Seite aber nicht ganz zurücknehmen. Das betrifft: {names}.",
  "From then on the buttons work directly, also without Home Assistant.":
    "Danach wirken die Taster direkt, auch ohne Home Assistant.",
};

const KINDS = ["link_check", "link_restore"];
const FIND = "opus_greennet/link_plan/find_button";

/** What is saved before writing, and whether an undo can take all of it back. */
export const savedFirst = (devices, t) => {
  const names = devices.filter((device) => device.first_link).map((device) => device.name).join(", ");
  return names
    ? t("The present links of all these devices are saved first. But the page cannot completely take back the first link of a device. That applies to: {names}.", { names })
    : t("The present links of all these devices are saved first, so you can undo this.");
};

export const ROCKERS = [["A", "A0AI"], ["B", "B0BI"], ["C", "C0CI"], ["D", "D0DI"], ["all", "all"]];
const WALL_SWITCHES = ["F6-02-01", "F6-03-01"];
const SENDER_KINDS = { button: "Wall switch", motion: "Motion detector" };
const SENDER_ICONS = { button: "mdi:gesture-tap-button", motion: "mdi:motion-sensor" };
// Other sensors are told apart by their profile.
const SENSORS = {
  "F6-05-02": ["Smoke or heat detector", "mdi:smoke-detector-variant"],
  "F6-05-00": ["Wind sensor", "mdi:weather-windy"],
  "D5-00-01": ["Door or window contact", "mdi:door"],
  "F6-10-00": ["Window handle", "mdi:window-closed-variant"],
};
const ALARMS = ["F6-05-02", "F6-05-00"];
const MOTION = /^A5-0[78]-/;
const CONTACTS = ["D5-00-01", "F6-10-00"];
// Shorter lists are quicker to read than to search.
const SEARCH_FROM = 8;

/**
 * What a sender can do: the roles of the link, for blinds or for everything else,
 * and what to know about it.
 */
const PRESS = "When you press it";
const ALARM = "At an alarm";
const BUTTON_TASKS = [
  { name: "Switch on and off", roles: [], when: PRESS, icon: "mdi:lightbulb-outline",
    text: "For lamps and sockets, like a light switch. Lamps that can be dimmed are dimmed with it too." },
  { name: "Move blinds up and down", roles: [], blinds: true, when: PRESS, icon: "mdi:blinds",
    text: "For blinds and shutters, like a blind switch." },
  { name: "All off", roles: ["centralOff"], when: PRESS, icon: "mdi:lightbulb-group-off-outline",
    text: "One press switches off all lamps and sockets you choose next, for example when you leave the house." },
  { name: "All on", roles: ["centralOn"], when: PRESS, icon: "mdi:lightbulb-group-outline",
    text: "One press switches on all lamps and sockets you choose next." },
  { name: "All blinds up", roles: ["centralUp"], blinds: true, when: PRESS, icon: "mdi:arrow-up", text: "One press moves all blinds you choose next up." },
  { name: "All blinds down", roles: ["centralDown"], blinds: true, when: PRESS, icon: "mdi:arrow-down", text: "One press moves all blinds you choose next down." },
];
const MOTION_TASKS = [
  { name: "On at motion", what: "Switch on", when: "At every motion", roles: ["smartMotionSensor"], icon: "mdi:motion-sensor",
    text: "You can set next how long it stays on." },
  { name: "On at motion, only when dark", what: "Switch on", when: "At motion, only when it is dark",
    roles: ["smartMotionSensor", "illuminationThreshold"], icon: "mdi:weather-night",
    text: "You can set next how dark it has to be and how long it stays on. Only one detector can tell a device whether it is dark." },
  { name: "Only tell whether it is dark", roles: ["illuminationThreshold"], icon: "mdi:theme-light-dark",
    text: "For a device that another detector switches on." },
];
const ALARM_TASKS = [
  { name: "Switch off at an alarm", what: "Switch off", when: ALARM, roles: ["centralOff"], icon: "mdi:power-plug-off-outline",
    text: "For example sockets that should have no power then." },
  { name: "Switch on at an alarm", what: "Switch on", when: ALARM, roles: ["centralOn"], icon: "mdi:lightbulb-on-outline",
    text: "For example lamps that light the way out." },
  { name: "Blinds up at an alarm", what: "Move blinds up", when: ALARM, roles: ["centralUp"], blinds: true, icon: "mdi:arrow-up",
    text: "For example to keep the way out free." },
  { name: "Blinds down at an alarm", what: "Move blinds down", when: ALARM, roles: ["centralDown"], blinds: true, icon: "mdi:arrow-down",
    text: "For blinds that should be closed then." },
];
const LOCK_TASKS = [
  { name: "Do not move down while open", what: "Stay up, do not move down", when: "As long as it is open",
    roles: [], blinds: true, icon: "mdi:window-shutter-open", text: "The wall switch cannot move the blind down then. Home Assistant still can, so an automation could lock you out. A tilted window does not count as open." },
];
// Links there are already, but of which nothing says what they do: only to be taken away.
const BARE_TASK = { name: "Without a function", roles: [], old: true, icon: "mdi:help-circle-outline",
  text: "Some links have no function set. What the device does then is not known." };
// Settings of the switched device: the function of a motion detector that uses them,
// what is typed (lowest, highest) and how many of the gateway's units that is. What can
// be chosen instead has ``choices``, with the words for what a device has now.
const MODES = { timer: "Timer", toggle: "Toggle" };
const SETTINGS = [
  { key: "illuminationThreshold", role: "illuminationThreshold", label: "Switches on below (lux)", unit: "{number} lx", low: 0, high: 1500, factor: 1 },
  { key: "timer", role: "smartMotionSensor", label: "Stays on for (minutes)", unit: "{number} min", low: 1, high: 120, factor: 60 },
  { key: "operationMode", role: "smartMotionSensor", label: "Does it go off by itself?",
    choices: { timer: "Yes, after this time (mode “Timer”)", toggle: "No (mode “Toggle”)" }, present: MODES },
  { key: "switchOffWarning", more: true, label: "Warns before it goes off (seconds)", unit: "{number} s", low: 0, high: 45, factor: 1 },
  // Not a value of its own: the rocker belongs to one channel of the device.
  { key: "ownRocker", more: true, label: "Own rocker of the device",
    choices: { uncouple: "Uncouple: it no longer switches the device", couple: "Couple: it switches the device again" },
    present: { on: "switches the device", off: "uncoupled" } },
];
const ROCKER = "ownRocker";
const PLAIN_TASK = { name: "", roles: [], any: true, old: true };

const same = (one, other) => one.length === other.length && one.every((role) => other.includes(role));

export class LinkEditView {
  /** ``kit`` holds the building blocks of the page: el, t, count, badge and title. */
  constructor(page, kit) {
    this._page = page;
    this._kit = kit;
    const { el, t } = kit;
    // Reused, so rendering does not lose what is being typed.
    this._search = el("input", { type: "search", placeholder: t("Search for a device or room"), oninput: () => this.filter() });
    this._search.setAttribute("aria-label", t("Search for a device or room"));
    this._address = el("input", { type: "text", maxLength: 11, autocomplete: "off", spellcheck: false,
      placeholder: t("Address of the wall switch") });
    this._address.setAttribute("aria-label", t("Address of the wall switch"));
    this._address.addEventListener("keydown", (event) => { if (event.key === "Enter") this._typed(); });
    this._fields = new Map(SETTINGS.map(({ key, label, low, high, choices }) => {
      const change = () => this.filter();
      const field = choices
        ? el("select", { onchange: change }, el("option", { value: "" }, t("Change nothing")),
          ...Object.entries(choices).map(([value, name]) => el("option", { value }, t(name))))
        : el("input", { type: "number", min: low, max: high, step: 1, inputMode: "numeric", oninput: change });
      field.setAttribute("aria-label", t(label));
      return [key, field];
    }));
    this._entry = null;
    this._hunt = null;
    this._leave();
  }

  open() {
    this.refresh();
  }

  /** Ask for the devices and links again: they can have changed since. */
  refresh() {
    this._choice = null;
    this._request = null;
    this._failed = false;
  }

  /** Nothing listens any more once the view is left. */
  close() {
    this._stopHunt();
    this._hunt = null;
  }

  _leave() {
    this.close();
    this.refresh();
    this._sender = null;
    this._receiver = null;
    this._rocker = null;
    this._task = null;
    this._changed = new Map();
    // The page calls ``filter`` also while another view is open.
    this._rows = this._groups = this._foot = null;
    this._search.value = "";
    this._address.value = "";
    this._clearSettings();
  }

  // -- settings of the devices ------------------------------------------------------

  _clearSettings() {
    for (const field of this._fields.values()) field.value = "";
  }

  /** The settings that go with the chosen function. */
  get _settings() {
    const task = this._task;
    if (!task || task.old) return [];
    // Only something that switches on and off can go off by itself.
    if (this._byRocker()) return task.blinds || task.roles.length ? [] : SETTINGS.filter(({ key }) => key !== "illuminationThreshold");
    const switches = task.roles.includes("smartMotionSensor");
    return SETTINGS.filter(({ role, more }) => (more ? switches : task.roles.includes(role)));
  }

  /** What was typed or chosen, in the unit of the gateway: null if nothing, NaN if it is not valid. */
  _typedValue({ key, low, high, factor, choices }) {
    const { value, validity } = this._fields.get(key);
    // A browser hides what is no number at all.
    if (validity.badInput) return NaN;
    if (value === "") return null;
    if (choices) return value;
    const number = Number(value);
    return Number.isInteger(number) && number >= low && number <= high ? number * factor : NaN;
  }

  /** All that was typed; null if something is not valid. */
  _typedSettings() {
    const values = this._settings.map((setting) => [setting.key, this._typedValue(setting)]).filter(([, value]) => value !== null);
    return values.some(([, value]) => Number.isNaN(value)) ? null : Object.fromEntries(values);
  }

  /** What devices have now, as last read by the gateway. */
  _presentSetting({ key, unit, factor, present }, outputs) {
    const { t } = this._kit;
    const found = outputs.map((output) => (key === ROCKER ? output.own_rocker : output.settings?.[key])).filter((value) => value !== undefined && value !== null);
    if (!found.length) return "";
    if (present) {
      if (new Set(found).size > 1) return t("Now different");
      return t("Now: {value}", { value: t(present[found[0]] || "another mode") });
    }
    const text = (value) => t(unit, { number: Math.round((value / factor) * 10) / 10 });
    const [low, high] = [Math.min(...found), Math.max(...found)];
    return low === high ? t("Now: {value}", { value: text(low) }) : t("Now different, {low} to {high}", { low: text(low), high: text(high) });
  }

  /** The outputs that motion is to switch on, but that are not known to be in the mode for it. */
  _notOnTimer(outputs) {
    if (this._byRocker() || !this._task.roles.includes("smartMotionSensor")) return [];
    const chosen = this._fields.get("operationMode").value;
    return outputs.filter((output) => (chosen || output.settings?.operationMode) !== "timer");
  }

  /** The outputs whose own rocker is to change. */
  _rockerChanges(outputs) {
    const wanted = this._settings.some(({ key }) => key === ROCKER) && this._fields.get(ROCKER).value;
    const now = { uncouple: "on", couple: "off" }[wanted];
    return now ? outputs.filter((output) => output.own_rocker === now) : [];
  }

  /** The fields for them, with a line for each that is filled in by ``_foot``. */
  _settingsCard() {
    const { el, t } = this._kit;
    const settings = this._settings;
    this._hints = new Map(settings.map(({ key }) => [key, el("span", { className: "muted" })]));
    if (!settings.length) return false;
    const fields = (list) => el("div", { className: "row" }, ...list.map(({ key, label }) => {
      this._fields.get(key).disabled = this._page._busy;
      return el("label", { className: "field tight" }, el("span", {}, t(label)), this._fields.get(key), this._hints.get(key));
    }));
    // A wall switch works without any of them, so they are folded away there.
    const buttons = this._byRocker();
    const [first, more] = [settings.filter((setting) => !buttons && !setting.more), settings.filter((setting) => buttons || setting.more)];
    const has = (key) => settings.some((setting) => setting.key === key);
    const text = (words) => el("p", { className: "muted" }, t(words));
    const mode = has("operationMode") && [
      text("The time applies in the mode “Timer” only."),
      text("In the mode “Timer” the device also goes off by itself after it was switched on at the wall switch.")];
    const place = el("p", { className: "muted" }, t("An empty field changes nothing."), " ",
      t("This is kept in the device that is switched. It applies to everything linked to it, and time, warning and mode to both channels of a double switch."));
    const heading = has("illuminationThreshold") && has("timer") ? "How dark, and how long?" : has("timer") ? "How long?" : "How dark?";
    const folded = more.length > 0 && this._page._fold("link-settings", t("More settings"), el("div", { className: "stack" }, fields(more),
      ...(buttons ? mode : []), text("Once uncoupled, only linked buttons and sensors and Home Assistant switch it. A motion detector can only switch on."),
      buttons && text("Only switches and sockets have these settings."), buttons && place));
    if (buttons) return el("section", { className: "card stack" }, folded);
    return el("section", { className: "card stack" }, el("h2", {}, t(heading)), fields(first), ...(mode || []), place, folded);
  }

  /** The job of this view that is still to be shown. */
  get _job() {
    const job = this._page._job;
    return job && KINDS.includes(job.kind) && job.id !== this._page._closedJob ? job : null;
  }

  /** Like the page does it; the reason of a refusal is at the top. */
  async _run(action) {
    await this._page._run(action);
    if (this._page._message) window.scrollTo(0, 0);
  }

  _load() {
    const entry = this._entry;
    if (this._choice || this._request === entry) return;
    this._request = entry;
    this._page._run(async () => {
      try {
        const choice = await this._page._ws("link_choice", { entry_id: entry });
        if (this._entry === entry && this._request === entry) this._choice = choice;
      } catch (err) {
        window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
        if (this._entry === entry) {
          this._failed = true;
          throw err;
        }
      } finally {
        this._page._render();
      }
    });
  }

  // -- what is linked ----------------------------------------------------------

  /** Whether the chosen sender is used with its rockers. A motion detector can send both ways. */
  _byRocker(task = this._task) {
    return this._sender.buttons && !MOTION_TASKS.includes(task);
  }

  /** The link from the chosen button to an output, as it is now. */
  _linkOf(output, rocker = this._byRocker() ? this._rocker : null) {
    return this._choice.links.find((link) => link.source === this._sender.key && link.target === output.key
      && (output.channel === null || (link.channel ?? 1) === output.channel)
      && (!this._sender.buttons || (link.rocker ?? null) === rocker));
  }

  /** Whether a function is one for this kind of device. */
  _suits(task, output) {
    return task.any || (output.kind === "cover") === Boolean(task.blinds);
  }

  _fits(output) {
    return !this._task.old && this._suits(this._task, output) && this._accepts(output);
  }

  /** Whether a device can be linked to the chosen sender at all. */
  _accepts(output) {
    const sender = this._sender;
    if (output.key === sender.key) return false;
    const eeps = sender.buttons ? sender.eeps.filter((eep) => WALL_SWITCHES.includes(eep) === this._byRocker()) : sender.eeps;
    return !output.eeps || eeps.some((eep) => output.eeps.includes(eep));
  }

  /** What a function is called; a link can have several at once. */
  _title(task) {
    return (task.names || [task.name]).map((name) => this._kit.t(name)).join(" + ");
  }

  /** The functions of a link that has more than one, set with the ConfigTool. */
  _mixed(link, output) {
    if (!link.roles.length) return { ...BARE_TASK, blinds: output.kind === "cover" };
    const parts = [...(this._alarm ? ALARM_TASKS : BUTTON_TASKS), ...MOTION_TASKS].filter(({ roles }) => roles.length === 1 && link.roles.includes(roles[0]));
    return { names: parts.map(({ name }) => name), roles: link.roles, blinds: output.kind === "cover", icon: "mdi:link-variant",
      text: "Some devices are linked with several functions at once." };
  }

  /** Add what the links have that no function of the list stands for. */
  _withMixed(tasks) {
    for (const output of this._choice.outputs) {
      const link = this._linkOf(output, this._rocker);
      if (link && !tasks.some((task) => this._suits(task, output) && same(link.roles, task.roles))) tasks.push(this._mixed(link, output));
    }
    return tasks;
  }

  /** Whether the chosen sender reports smoke, heat or wind. */
  get _alarm() {
    const { buttons, eeps } = this._sender;
    return !buttons && ALARMS.some((eep) => eeps.includes(eep));
  }

  /** Whether the chosen sender reports smoke or heat, not wind. */
  get _fire() {
    return this._alarm && this._sender.eeps.includes(ALARMS[0]);
  }

  /** Whether the chosen sender reports that something is open. */
  get _contact() {
    const { buttons, eeps } = this._sender;
    return !buttons && CONTACTS.some((eep) => eeps.includes(eep));
  }

  /** Whether the chosen sender reports motion. */
  get _motion() {
    const { kind, eeps } = this._sender;
    return kind === "motion" || eeps.some((eep) => MOTION.test(eep));
  }

  /** The kind of a sender and its icon. */
  _kindOf({ kind, buttons, eeps }) {
    if (!buttons && eeps.some((eep) => MOTION.test(eep))) kind = "motion";
    const eep = !buttons && Object.keys(SENSORS).find((name) => eeps.includes(name));
    return eep ? SENSORS[eep] : [SENDER_KINDS[kind] || "Sensor", SENDER_ICONS[kind] || "mdi:radar"];
  }

  /** The functions the chosen sender can have with the devices there are. */
  _tasks() {
    const { buttons, eeps } = this._sender;
    const { outputs } = this._choice;
    if (buttons) {
      const tasks = BUTTON_TASKS.filter((task) => outputs.some((output) => this._suits(task, output)));
      this._withMixed(tasks);
      // The one of OPUS also sends like a wall switch.
      return eeps.some((eep) => MOTION.test(eep)) ? [...tasks, ...MOTION_TASKS] : tasks;
    }
    if (this._alarm) return this._withMixed(ALARM_TASKS.filter((task) => outputs.some((output) => this._suits(task, output) && this._accepts(output))));
    if (this._contact) return this._withMixed([...LOCK_TASKS]);
    return this._motion ? this._withMixed([...MOTION_TASKS]) : [PLAIN_TASK];
  }

  /** The devices the chosen button controls with this function now. */
  _linkedWith(task) {
    return this._choice.outputs.filter((output) => {
      const link = this._linkOf(output, this._byRocker(task) ? this._rocker : null);
      return link && this._suits(task, output) && same(link.roles, task.roles);
    });
  }

  _name(device) {
    const { t } = this._kit;
    return `${device.name || (device.kind === "button" ? t("Wall switch {address}", { address: device.id }) : device.id)}`;
  }

  _outputName(output) {
    const { t } = this._kit;
    const channel = output.channel === null ? "" : output.output || t("channel {channel}", { channel: output.channel - 1 });
    return [this._name(output), channel].filter(Boolean).join(" · ");
  }

  _functionName(link, output) {
    return this._title(this._tasks().find((task) => this._suits(task, output) && same(link.roles, task.roles)) || this._mixed(link, output));
  }

  // -- choosing -----------------------------------------------------------------

  _choose(sender, rocker = null) {
    this.close();
    this._sender = sender;
    this._search.value = "";
    const own = this._choice.links.filter((link) => link.source === sender.key);
    const letter = (link) => ROCKERS.some(([name]) => name === link.rocker);
    this._rocker = sender.buttons ? rocker || own.find(letter)?.rocker || "A" : null;
    this._changed = new Map();
    // Nothing to ask if nothing is known.
    this._task = this._tasks().find((task) => task === PLAIN_TASK) || null;
    window.scrollTo(0, 0);
    this._page._render();
  }

  /** Go on with an address from a label; the gateway need not know it. */
  _typed() {
    const { t } = this._kit;
    const address = this._address.value.replace(/[\s:-]/g, "").toUpperCase();
    if (!/^[0-9A-F]{8}$/.test(address)) {
      this._page._fail(new Error(t("An address has eight characters, 0 to 9 and A to F.")));
      window.scrollTo(0, 0);
      return;
    }
    this._page._message = null;
    this._choose(this._choice.senders.find((sender) => sender.id.toUpperCase() === address)
      || { key: null, address, id: address, name: "", area: "", kind: "button", eeps: WALL_SWITCHES, buttons: true, four: true });
  }

  // -- find by pressing ---------------------------------------------------------

  _stopHunt() {
    if (!this._hunt) return;
    this._hunt.listening = false;
    this._hunt.stop?.();
    this._hunt.stop = null;
  }

  /** Listen to what the gateway hears; nothing is sent to it. */
  async _startHunt() {
    this.close();
    const hunt = { listening: true, press: null, failed: false, stop: null };
    this._hunt = hunt;
    this._page._render();
    try {
      const stop = await this._page._hass.connection.subscribeMessage((message) => this._heard(hunt, message),
        { type: FIND, entry_id: this._entry }, { resubscribe: false });
      hunt.stop = () => Promise.resolve(stop()).catch(() => {});
      if (!hunt.listening) this._end(hunt);
    } catch (err) {
      window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
      hunt.failed = hunt.listening;
      hunt.listening = false;
      this._page._render();
    }
  }

  _end(hunt) {
    hunt.listening = false;
    hunt.stop?.();
    hunt.stop = null;
  }

  _heard(hunt, message) {
    if (hunt !== this._hunt || !hunt.listening || message.event === "start") return;
    if (message.event === "press") hunt.press = message;
    this._end(hunt);
    this._page._render();
  }

  /** What may have been pressed: the device itself, or a button linked to it. */
  _candidates({ device, rocker }) {
    const { senders, links } = this._choice;
    const letter = ROCKERS.some(([name]) => name === rocker) ? rocker : null;
    const own = senders.find((sender) => sender.key === device.key);
    const found = own ? [[own, letter]] : [];
    for (const link of links.filter((entry) => entry.target === device.key)) {
      const sender = senders.find((entry) => entry.key === link.source);
      const known = ROCKERS.some(([name]) => name === link.rocker) ? link.rocker : null;
      if (sender?.buttons && !found.some(([other, name]) => other === sender && name === known)) found.push([sender, known]);
    }
    return found;
  }

  _finder() {
    const { el, t } = this._kit;
    const page = this._page;
    const hunt = this._hunt;
    const start = page._button(t("Find it by pressing"), () => this._startHunt(), { name: "mdi:gesture-tap-button", disabled: page._busy });
    if (!hunt) return el("div", {}, start);
    if (hunt.listening) {
      return el("div", { className: "stack" }, page._listens("mdi:gesture-tap-button"), page._note("info", t("Now press the wall switch. It works as usual: whatever it controls will switch.")),
        el("div", {}, page._button(t("Stop searching"), () => { this.close(); page._render(); }, { name: "mdi:stop" })));
    }
    if (!hunt.press) {
      return el("div", { className: "stack" }, page._note("warn", t(hunt.failed ? "The search could not be started."
        : "Nothing was heard. Choose it from the list or type its address.")), el("div", {}, start));
    }
    const found = this._candidates(hunt.press);
    const name = this._name(hunt.press.device);
    if (!found.length) return el("div", { className: "stack" }, page._note("warn", t("Heard: {name}. It cannot be linked here.", { name })), el("div", {}, start));
    return el("div", { className: "stack" },
      page._note("good", el("p", {}, t("Heard: {name}. Which one did you press?", { name })),
        el("p", { className: "muted" }, t("The gateway often only hears the actuator that reacts, so its linked buttons are listed too."))),
      el("div", { className: "row" }, ...found.map(([sender, rocker]) =>
        page._button([this._name(sender), rocker && this._rockerName(rocker)].filter(Boolean).join(", "), () => this._choose(sender, rocker)))),
      el("div", {}, start));
  }

  // -- rendering ------------------------------------------------------------------

  render() {
    const { el, t } = this._kit;
    const page = this._page;
    this._rows = null;
    this._groups = null;
    this._foot = null;
    const job = this._job;
    // The next step begins at the top, not where the last button was.
    const step = `${job?.id} ${job?.state}`;
    if (this._step !== undefined && this._step !== step) window.scrollTo(0, 0);
    this._step = step;
    if (job) return [this._jobCard(job)];
    const loaded = page._loaded;
    if (!loaded.length) return [page._note("warn", t("No gateway is connected right now."))];
    if (!loaded.some((gateway) => gateway.entry_id === this._entry)) {
      this._leave();
      this._entry = loaded[0].entry_id;
    }
    if (!this._failed) this._load();
    const busy = page._busy && page._note("info", t("Another job is running right now."));
    if (!this._choice) {
      return [busy, this._gateways(), this._failed
        ? el("div", {}, page._button(t("Refresh"), () => { this.refresh(); page._render(); }, { name: "mdi:refresh" }))
        : el("p", { className: "muted" }, t("Loading the devices …"))];
    }
    // The chosen one may have got another name or be gone since.
    if (this._sender?.key) this._sender = this._choice.senders.find((sender) => sender.key === this._sender.key) || null;
    if (this._receiver) this._receiver = this._choice.receivers.find((receiver) => receiver.key === this._receiver.key) || null;
    if (this._receiver) return [busy, ...this._receiverDevices()];
    return [busy, ...(!this._sender ? this._senders() : this._task ? this._selection() : this._function())];
  }

  _steps(now) {
    const { t } = this._kit;
    return this._page._steps([t("Button"), t("Function"), t("Devices"), t("Check")], now);
  }

  _gateways() {
    return this._page._gatewaySelect(this._entry, (value) => {
      this._leave();
      this._entry = value;
      this._page._render();
    });
  }

  _senders() {
    const { el, t, badge, count } = this._kit;
    const page = this._page;
    const linked = new Map();
    for (const { source, target } of this._choice.links) linked.set(source, (linked.get(source) || new Set()).add(target));
    // Wall switches first, then sensors, then the buttons of the actuators.
    const outputs = new Set(this._choice.outputs.map((output) => output.key));
    const place = (sender) => (outputs.has(sender.key) ? 2 : sender.buttons ? 0 : 1);
    const senders = [...this._choice.senders].sort((a, b) => place(a) - place(b) || this._name(a).localeCompare(this._name(b), this._page._hass.locale?.language, { numeric: true }));
    this._rows = senders.map((sender) => {
      const targets = linked.get(sender.key)?.size;
      const kind = place(sender) === 2 ? "Buttons on the device itself" : this._kindOf(sender)[0];
      const text = [t(kind), sender.area, sender.state === "deleted" && t("deleted at the gateway"),
        targets ? t("linked to {devices}", { devices: count(targets, "device", "devices") }) : t("not linked yet")].filter(Boolean).join(" · ");
      const open = el("button", { className: "open", type: "button", disabled: page._busy, onclick: () => this._choose(sender) },
        badge(place(sender) === 2 ? "mdi:light-switch" : this._kindOf(sender)[1], "", true),
        el("span", { className: "tight" }, el("span", {}, this._name(sender)), el("span", { className: "muted" }, text)));
      open.setAttribute("aria-label", t("Link {name}", { name: this._name(sender) }));
      const row = el("div", { className: "item" }, open);
      row.dataset.key = `sender-${sender.key}`;
      row.dataset.text = `${this._name(sender)} ${sender.id} ${sender.area || ""}`.toLowerCase();
      return row;
    });
    const typed = page._fold("link-address", t("Not in the list? Type its address"), el("div", { className: "stack" },
      el("p", { className: "muted" }, t("The address is on the back of the wall switch, eight characters, 0 to 9 and A to F.")),
      el("div", { className: "row" }, el("div", { className: "field" }, this._address),
        page._button(t("Use this address"), () => this._typed(), { disabled: page._busy }))));
    return [el("section", { className: "card stack" }, el("h2", {}, t("Which button or sensor?")), this._steps(0), this._gateways(),
      el("p", {}, t("A direct link also works when Home Assistant or the gateway is off.")),
      this._finder(),
      !this._rows.length && page._note("info", t("No button or sensor is known yet. Type the address of a wall switch below.")),
      this._rows.length > SEARCH_FROM && this._search,
      el("div", { className: "list" }, ...this._rows), typed), this._receivers()];
  }

  // -- who the devices report to ---------------------------------------------------

  /** Who else the devices report to, folded away: only few installations have one. */
  _receivers() {
    const { el, t, badge, count } = this._kit;
    const page = this._page;
    const { receivers } = this._choice;
    if (!receivers.length) return false;
    const rows = receivers.map((receiver) => {
      const open = el("button", { className: "open", type: "button", disabled: page._busy, onclick: () => {
        this.close();
        this._receiver = receiver;
        // There is no field for it in the next step.
        this._search.value = "";
        this._changed = new Map();
        window.scrollTo(0, 0);
        page._render();
      } }, badge("mdi:access-point-remove", "", true), el("span", { className: "tight" }, el("span", {}, this._receiverName(receiver)),
        el("span", { className: "muted" }, t("{devices} report to it", { devices: count(receiver.devices.length, "device", "devices") }))),
      el("ha-icon", { icon: "mdi:chevron-right" }));
      const row = el("div", { className: "item" }, open);
      row.dataset.key = `receiver-${receiver.key}`;
      return row;
    });
    return el("section", { className: "card stack" }, page._fold("link-receivers", t("Former gateway in the devices?"), el("div", { className: "stack" },
      el("p", {}, t("These devices also report their state to somebody this gateway does not know. That can be a former gateway or a service tool. Such an entry takes one of the few places for receivers.")),
      el("p", { className: "muted" }, t("Leave it alone if a second gateway is in use.")),
      el("div", { className: "list" }, ...rows))));
  }

  _receiverName({ id }) {
    return this._kit.t("Receiver {address}", { address: id });
  }

  /** The devices that report to the chosen receiver; none is ticked at first. */
  _receiverDevices() {
    const { el, t } = this._kit;
    const page = this._page;
    const receiver = this._receiver;
    const devices = [...receiver.devices].sort((a, b) => this._name(a).localeCompare(this._name(b), this._page._hass.locale?.language, { numeric: true }));
    const writable = devices.filter((device) => device.writable);
    const text = el("span", {});
    const chosen = () => writable.filter(({ key }) => this._changed.get(key));
    const marks = devices.map((device) => el("input", { type: "checkbox", checked: Boolean(this._changed.get(device.key)),
      disabled: page._busy || !device.writable, onchange: (event) => { this._changed.set(device.key, event.target.checked); this.filter(); } }));
    this._rows = devices.map((device, index) => {
      const row = el("div", {}, el("label", { className: `device${device.writable ? "" : " missing"}` }, marks[index],
        el("span", { className: "tight" }, el("span", {}, this._name(device)),
          el("span", { className: "muted" }, [device.area, !device.writable && t("cannot be changed")].filter(Boolean).join(" · ")))));
      row.dataset.key = `reports-${device.key}`;
      row.dataset.text = `${this._name(device)} ${device.key} ${device.area || ""}`.toLowerCase();
      return row;
    });
    const all = page._button("", () => {
      const every = chosen().length === writable.length;
      for (const { key } of writable) this._changed.set(key, !every);
      devices.forEach(({ key }, index) => { marks[index].checked = Boolean(this._changed.get(key)); });
      this.filter();
    }, { plain: true, disabled: page._busy || !writable.length });
    const next = page._button(t("Next"), () => this._withKey(() => page._ws("receiver_check",
      { entry_id: this._entry, receiver: receiver.key, devices: chosen().map(({ key }) => key) })), { primary: true });
    this._foot = () => {
      const number = chosen().length;
      all.textContent = t(number && number === writable.length ? "Select none" : "Select all");
      text.textContent = number ? t("{number} to remove", { number }) : t("Nothing changed yet");
      next.disabled = page._busy || !number;
    };
    return [
      el("section", { className: "card stack" }, el("div", { className: "head", style: "flex-wrap: wrap" },
        el("div", { className: "tight", style: "flex: 1 1 200px" }, el("h2", {}, t("Remove a receiver")), el("p", { className: "muted" }, this._receiverName(receiver))),
        page._button(t("Back to the buttons"), () => { this._leave(); window.scrollTo(0, 0); page._render(); }, { plain: true, disabled: page._busy }))),
      page._note("warn", t("Leave it alone if a second gateway is in use.")),
      el("section", { className: "card stack" },
        el("div", { className: "row" }, el("h2", { style: "flex: 1" }, t("Which devices should no longer report to it?")), all),
        el("p", { className: "muted" }, t("The link to the gateway in use stays, and so do all buttons.")),
        el("div", { className: "list" }, ...this._rows)),
      el("div", { className: "foot" }, text, next),
    ];
  }

  _rockerName(rocker) {
    const { t } = this._kit;
    return rocker === "all" ? t("All rockers") : t("Rocker {letter}", { letter: rocker });
  }

  _chip(text, on, onclick) {
    const { el } = this._kit;
    const chip = el("button", { className: "chip", type: "button", disabled: this._page._busy, onclick },
      el("ha-icon", { icon: on ? "mdi:check" : "mdi:circle-small" }), text);
    chip.setAttribute("aria-pressed", String(on));
    return chip;
  }

  /** The chosen button, and the way back to the question before. */
  _head(step, text, back, onback) {
    const { el, t } = this._kit;
    return el("section", { className: "card stack" }, this._steps(step),
      el("div", { className: "head", style: "flex-wrap: wrap" },
        el("div", { className: "tight", style: "flex: 1 1 200px" },
          el("h2", {}, this._chosenName()), text && el("p", { className: "muted" }, text)),
        this._page._button(t(back), () => { onback(); window.scrollTo(0, 0); this._page._render(); }, { plain: true, disabled: this._page._busy })));
  }

  _chosenName() {
    return [this._name(this._sender), this._rocker && this._task && this._byRocker() && this._rockerName(this._rocker)].filter(Boolean).join(", ");
  }

  _short(outputs) {
    const { t } = this._kit;
    const names = outputs.slice(0, 3).map((output) => this._outputName(output)).join(", ");
    return outputs.length > 3 ? t("{names} and {number} more", { names, number: outputs.length - 3 }) : names;
  }

  /** Which rocker and what it should do; a tap on a function goes on. */
  _function() {
    const { el, t, badge } = this._kit;
    const page = this._page;
    const { buttons, four, kind, area } = this._sender;
    const links = this._choice.links.filter((link) => link.source === this._sender.key);
    const rockers = ROCKERS.filter(([name]) => four || !["C", "D"].includes(name) || links.some((link) => link.rocker === name));
    const tasks = this._tasks();
    // Said once if it is the same for all of them.
    const times = new Set(tasks.map(({ when }) => when).filter(Boolean));
    const when = (text) => t("When: {when}", { when: t(text) });
    const rows = tasks.map((task) => {
      const now = this._linkedWith(task);
      const open = el("button", { className: "open", type: "button", disabled: page._busy, onclick: () => {
        this._task = task;
        this._changed = new Map();
        this._search.value = "";
        this._clearSettings();
        window.scrollTo(0, 0);
        page._render();
      } }, badge(task.icon, "", true), el("span", { className: "tight" }, el("span", {}, task.what ? t(task.what) : this._title(task)),
        times.size > 1 && task.when && el("span", {}, when(task.when)),
        el("span", { className: "muted" }, t(task.text)),
        now.length > 0 && el("strong", { className: "muted" }, t("Now: {devices}", { devices: this._short(now) }))),
      el("ha-icon", { icon: "mdi:chevron-right" }));
      const row = el("div", { className: "item" }, open);
      row.dataset.key = `task-${task.roles.join(" ")} ${Boolean(task.blinds)}`;
      return row;
    });
    const what = [t(buttons && !SENDER_KINDS[kind] ? "Buttons on the device itself" : this._kindOf(this._sender)[0]), area].filter(Boolean).join(" · ");
    return [this._head(1, what, "Another button or sensor", () => this._leave()),
      buttons && el("section", { className: "card stack" }, el("h2", {}, t("Which rocker?")),
        el("div", { className: "row" }, ...rockers.map(([name]) => this._chip(this._rockerName(name), name === this._rocker,
          () => { this._rocker = name; page._render(); }))),
        el("p", { className: "muted" }, t("A double switch has the rockers A and B, a single one only one of them. If it controls something already, “Find it by pressing” shows which."))),
      el("section", { className: "card stack" }, el("h2", {}, t("What should it do?")),
        times.size === 1 && el("p", {}, when([...times][0])),
        this._fire && page._note("info", el("strong", {}, t("At a fire alarm")),
          el("p", {}, t("Works without Home Assistant and gateway: switch lamps on, switch sockets off, move blinds up.")),
          el("p", {}, t("Not with a link: lock the blinds at the top afterwards. An automation in Home Assistant can do that with the switch “Blockage” of the blind.")),
          el("p", {}, t("Only for detectors with EnOcean radio. Others can only do this through Home Assistant."))),
        this._alarm && page._note("info", t("Test every link after setting it up: trigger the detector once and see whether every device does what it should.")),
        this._contact && page._note("info", t("Test every link after setting it up: open the window or door, press down at the wall switch and see whether the blind stays up.")),
        el("div", { className: "list" }, ...rows))];
  }

  _selection() {
    const { el, t, count } = this._kit;
    const page = this._page;
    const state = (output) => {
      const link = this._linkOf(output);
      return { link, linked: Boolean(link && same(link.roles, this._task.roles)) };
    };
    const outputs = this._choice.outputs.filter((output) => this._fits(output) || (this._suits(this._task, output) && state(output).linked))
      .sort((a, b) => state(b).linked - state(a).linked || this._outputName(a).localeCompare(this._outputName(b), this._page._hass.locale?.language, { numeric: true }));
    const id = (output) => `${output.key} ${output.channel}`;
    const on = (output) => this._changed.get(id(output)) ?? state(output).linked;
    const set = (output, value) => {
      if (value === state(output).linked) this._changed.delete(id(output));
      else this._changed.set(id(output), value);
    };
    const texts = outputs.map(() => el("span", { className: "muted" }));
    const describe = (output, index) => {
      const { link, linked } = state(output);
      const checked = on(output);
      texts[index].textContent = [output.area,
        !output.writable ? t("cannot be changed") : checked && !linked ? t("will be linked") : linked && !checked && t("will be removed"),
        link && !linked && t(checked ? "replaces: {function}" : "does now: {function}", { function: this._functionName(link, output) }),
        this._byRocker() && this._rocker !== "all" && this._linkOf(output, "all") && t("reacts to all rockers"),
        output.excluded && t("left out when selecting all")].filter(Boolean).join(" · ");
    };
    const marks = outputs.map((output, index) => el("input", { type: "checkbox", checked: on(output),
      disabled: page._busy || !output.writable, onchange: () => { set(output, marks[index].checked); this.filter(); } }));
    this._rows = outputs.map((output, index) => {
      const name = this._outputName(output);
      marks[index].setAttribute("aria-label", t("Link {name}", { name }));
      const row = el("div", {}, el("label", { className: `device${output.writable ? "" : " missing"}` }, marks[index],
        el("span", { className: "tight" }, el("span", {}, name), texts[index])));
      row.dataset.key = `output-${id(output)}`;
      row.dataset.text = `${name} ${output.id} ${output.area || ""}`.toLowerCase();
      return row;
    });
    // Only what the search shows: nothing is chosen unseen, a siren never.
    const shown = () => outputs.filter((output, index) => !this._rows[index].hidden && output.writable && !output.excluded);
    const all = page._button("", () => {
      const every = shown().every(on);
      for (const output of shown()) set(output, !every);
      // Without rendering, which would lose the focus: the button has another text now.
      outputs.forEach((output, index) => { marks[index].checked = on(output); });
      this.filter();
    }, { plain: true, disabled: page._busy });
    const text = el("span", {});
    const chosen = (value) => outputs.filter((output) => this._changed.get(id(output)) === value);
    const check = page._button(t("Next"), () => this._check(chosen(true), chosen(false), outputs.filter((output) => output.writable && on(output) && output.switch)), { primary: true });
    const settings = this._settingsCard();
    const mode = el("div", {});
    this._foot = () => {
      outputs.forEach(describe);
      all.textContent = t(shown().length && shown().every(on) ? "Select none" : "Select all");
      all.disabled = page._busy || !shown().length;
      const [more, less] = [chosen(true).length, chosen(false).length];
      const typed = this._typedSettings();
      const ticked = outputs.filter((output) => output.writable && on(output) && output.switch);
      const wrongMode = [...new Set(this._notOnTimer(ticked).map((output) => this._outputName(output)))].join(", ");
      if (mode.dataset.devices !== wrongMode) {
        mode.dataset.devices = wrongMode;
        mode.replaceChildren(...(wrongMode ? [page._note("warn",
          t("For a motion detector choose the mode “Timer”. In another mode the device may not react to it: {devices}", { devices: wrongMode }))] : []));
      }
      const values = Object.keys(typed || {}).some((key) => key !== ROCKER);
      const tuned = new Set([...(values ? ticked : []), ...this._rockerChanges(ticked)].map(({ key }) => key)).size;
      for (const setting of this._settings) {
        const wrong = Number.isNaN(this._typedValue(setting));
        this._hints.get(setting.key).textContent = wrong ? t("Enter {low} to {high}.", setting) : this._presentSetting(setting, ticked);
        this._fields.get(setting.key).setAttribute("aria-invalid", String(wrong));
      }
      text.textContent = [more && t("{number} new", { number: more }), less && t("{number} to remove", { number: less }),
        tuned && t("settings for {devices}", { devices: count(tuned, "device", "devices") })]
        .filter(Boolean).join(", ") || t("Nothing changed yet");
      check.disabled = page._busy || !typed || !(more + less + tuned);
    };
    // What it controls now comes first.
    const before = outputs.filter((output) => state(output).linked).length;
    this._groups = [[t("Linked now"), this._rows.slice(0, before)], [t("Other devices"), this._rows.slice(before)]]
      .filter(([, rows]) => before && rows.length)
      .map(([name, rows]) => ({ title: el("h3", { style: "padding: 12px 8px 4px" }, name), rows }));
    const listed = this._groups.length ? this._groups.flatMap(({ title, rows }) => [title, ...rows]) : this._rows;
    const single = this._task === PLAIN_TASK;
    return [
      this._head(2, !this._task.any && this._title(this._task), single ? "Another button or sensor" : "Change function",
        () => { if (single) this._leave(); else { this._task = null; this._changed = new Map(); } }),
      outputs.some((output) => output.switch) && settings,
      el("section", { className: "card stack" },
        el("div", { className: "row" }, el("h2", { style: "flex: 1" }, t("Which devices?")), outputs.length > 0 && all),
        outputs.length ? !this._task.old && el("p", { className: "muted" }, t("Tick the devices it should control. Devices without a tick are left alone."))
          : page._note("info", t("No device here can be linked to it with this function.")),
        this._task.old && outputs.length > 0
          && page._note("info", t("Nothing says what the device does with this link, so it can only be removed here.")),
        !this._byRocker() && this._motion && !this._task.old
          && el("p", { className: "muted" }, t("Only switches and sockets are listed. Dimmers and blinds do not accept a motion detector.")),
        outputs.length > SEARCH_FROM && this._search,
        el("div", { className: "list" }, ...listed)),
      mode,
      outputs.length > 0 && el("div", { className: "foot" }, text, check),
    ];
  }

  /** The state before writing is encrypted, so a password has to be set first. */
  _withKey(action) {
    const info = this._page._info;
    if (info.key && !info.key.unreadable) return this._run(action);
    return this._page._passwordDialog(info.key ? "reset" : "set", () => this._run(action));
  }

  /** ``tuned`` are the switches that get what was typed, linked before or not. */
  _check(add, remove, tuned = []) {
    const { [ROCKER]: own, ...settings } = this._typedSettings() || {};
    const rockers = this._rockerChanges(tuned);
    const tune = Object.keys(settings).length ? [...new Set(tuned.map(({ key }) => key))] : [];
    const target = (output) => ({ device: output.key, channel: output.channel === null ? null : output.channel - 1 });
    const { key, address } = this._sender;
    return this._withKey(() => this._page._ws("link_check", {
      entry_id: this._entry, ...(key === null ? { address } : { sender: key }),
      rocker: this._byRocker() ? ROCKERS.find(([name]) => name === this._rocker)[1] : null,
      roles: this._task.roles, add: add.map(target), remove: remove.map(target),
      ...(tune.length && { settings, tune }),
      ...(rockers.length && { [own]: rockers.map(target) }),
    }));
  }

  // -- jobs -------------------------------------------------------------------------

  _jobCard(job) {
    const { el, t } = this._kit;
    const page = this._page;
    const check = job.kind === "link_check";
    const parts = page._jobState(job) || [!check && page._writtenHead(job),
      !check && !page._wrong(job) && page._note("info", t(this._receiver
        ? "Now test it: switch one of the devices at its button and see whether Home Assistant shows it."
        : "Now test it: use the button or sensor once and see whether every device does what it should.")),
      ...page._gatewayResult(job, false, t(this._receiver ? "Does not report there any more." : "Is linked this way already."), t("Some of it could not be read by radio. Check it again later.")),
      page._undoHint(job), page._log(job)];
    if (job.state !== "running") {
      const changes = check && job.state === "done" && job.result.devices.some((device) => device.changes.length);
      const gateway = page._info.gateways.find((entry) => entry.entry_id === job.result?.entry_id);
      if (changes) {
        parts.unshift(el("p", {}, t("Nothing is written yet. Look at the links below, then press “Write”.")));
        if (gateway && !gateway.writes_allowed) {
          parts.push(page._accessNote());
        }
      }
      const blocked = page._busy || !gateway?.loaded || !gateway.writes_allowed;
      const back = !check ? (this._receiver ? "Back to the buttons" : "Link more") : this._sender || this._receiver ? "Change selection" : "Close";
      parts.push(el("div", { className: "row" },
        changes && page._button(t("Write"), () => this._write(job, gateway), { primary: true, disabled: blocked, name: "mdi:upload-network" }),
        page._button(t(back), () => {
          // The links are others now.
          if (check) this.refresh();
          else this._leave();
          page._closedJob = job.id;
          page._render();
        }, { plain: changes })));
    }
    const heading = this._sender ? this._chosenName() : t(this._receiver ? "Remove a receiver" : "Link wall switches");
    return el("section", { className: "card stack" }, !this._receiver && this._steps(3), el("h2", {}, heading), ...parts);
  }

  _write(job, gateway) {
    const { t } = this._kit;
    const left = job.result.devices.filter((device) => device.manual.length).map((device) => device.name);
    this._page._confirm(t(this._receiver ? "Remove this receiver now?" : "Write these links now?"), [
      t("To: {gateway}", { gateway: gateway.title }),
      job.result.devices.filter((device) => device.changes.length).map((device) => device.name).join(", "),
      left.length > 0 && t("By hand: {names}. Something is left for you to do there, the check says what.", { names: left.join(", ") }),
      savedFirst(job.result.devices, t),
      t(this._receiver ? "These devices go on reporting to the gateway in use." : "From then on the buttons work directly, also without Home Assistant."),
    ].filter(Boolean), t("Write"), () => this._run(() => this._page._ws("gateway_restore", { check_id: job.id })));
  }

  /** Apply the search and the number of chosen devices without rendering. */
  filter() {
    if (!this._rows) return;
    const text = this._search.value.trim().toLowerCase();
    for (const row of this._rows) row.hidden = this._rows.length > SEARCH_FROM && !row.dataset.text.includes(text);
    for (const { title, rows } of this._groups || []) title.hidden = rows.every((row) => row.hidden);
    this._foot?.();
  }
}
