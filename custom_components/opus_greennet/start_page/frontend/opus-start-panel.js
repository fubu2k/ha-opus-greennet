/**
 * Start tab of the page of the Opus GreenNet integration: how things are, what
 * waits for the user and what they can do. It reads, leads to the other tabs and
 * keeps in Home Assistant what the user calls fine.
 *
 * Plain custom element without build step or external code. Everything that
 * comes from Home Assistant or the gateway is set as text, never as HTML.
 */

const INFO = "opus_greennet/config_backup/info";
const CHECK = "opus_greennet/system_check";
const ACCEPT = `${CHECK}/accept`;
const INTEGRATION_URL = "/config/integrations/integration/opus_greennet";
// Whether the first steps are over is kept by Home Assistant for each user.
const STEPS_KEY = "opus_greennet_first_steps";
const TITLE = "Opus GreenNet Bridge";
const RETRIES = 40;
const RETRY_MS = 3000;
// After this time the page says that the answer takes longer than usual.
const SLOW_MS = 8000;
// What the page says is read again after this time, as long as somebody can see it.
const FRESH_MS = 300000;
// How long the page takes no taps after an answer has moved what is on it.
const SETTLE_MS = 500;
// How many devices are named one by one before the rest is counted.
const NAMED = 5;

const TEXTS = {
  en: {
    failed: ["The check did not work", "Whether everything is all right is not known now. Please try again."],
    again: "Try again",
    all_good: "Everything is all right",
    one_waits: "One thing waits for you.",
    waits: "{number} things wait for you.",
    almost: "Almost everything is all right",
    nothing_waits: "Nothing waits for you.",
    checking: "Still checking", checking_text: "Home Assistant is still connecting to the gateway.",
    asking: "In a moment you will see here whether everything is all right.",
    slow: "This takes longer than usual.",
    slow_gateway: "This takes longer than usual. The gateway may not be answering right now.",
    parts: { gateway: "Gateway", devices: "Devices", backup: "Backup" }, unknown: "Not checked",
    not_all: "Not everything could be checked", not_all_text: "The state of the backups could not be read.",
    unheard: "Nothing is known about the devices yet.", unheard_one: "Nothing is known about 1 device yet.", unheard_some: "Nothing is known about {number} devices yet.",
    connected: "Connected", not_connected: "Not connected", starting: "Connecting …",
    no_gateway: "No gateway", add_gateway: "Add gateway",
    devices: "{number} devices", one_device: "1 device", no_devices: "No devices yet", unread: "Devices not read",
    stand_out: "{number} stand out", one_stands_out: "1 stands out", none_stand_out: "Nothing stands out",
    backed_up: "Backed up", not_backed_up: "Not backed up yet", partly: "Only partly backed up",
    last: "Last {when}", automatic: "automatic backup is on",
    only_ha: "The gateway is missing", only_gateway: "Home Assistant is missing",
    waiting: "This waits for you",
    tasks: "What would you like to do?",
    motion: "Animations", motion_hint: "Soft movement on this page, and lamps that glow when they are on.",
    go_on: "Go on", look: "Look", open: "Open",
    accept: "Fine for me", accept_label: "{name}: fine for me", not_saved: "This could not be saved. Please try again.",
    accepted_one: "1 device ticked off as fine", accepted: "{number} devices ticked off as fine", show: "Show",
    accept_hint: "What is fine for you, you can tick off. It comes back when something changes there.",
    why: {
      reception_weak: "Weak reception ({dbm} dBm)", silent: "No contact for {days} days",
      link_deleted: "Linked to a deleted device (…\u2060{id_end})", link_unknown: "Unknown wall switch (…\u2060{id_end})",
      battery_low: "The battery is low", other: "Settings or messages of the device",
    },
    wait: {
      unavailable: ["{name} does not answer", "Check its power and network."],
      login: ["Home Assistant cannot sign in to {name}", "Sign in again under Settings > Devices & services."],
      setup_failed: ["{name} could not be set up", "Settings > Devices & services says why."],
      failed: ["The check of {name} did not work", "The Home Assistant log says why."],
      empty: ["{name} sent an empty device list", "If it was just restarted, check again in a few minutes."],
      setup: ["A new device is not set up completely", "Some steps were skipped and can be done now."],
      copy: ["Settings have not reached every device", "Some devices did not answer when the settings were copied."],
      restore: ["Not everything from a backup was confirmed", "A device did not answer or did not take a value. The page shows you what is missing."],
      blind_time: ["The travel time of “{name}” is still raised", "Until it is put back, positions in between are wrong."],
      changed_one: ["“{name}” was changed unexpectedly", "Confirm the change if you wanted it."],
      changed: ["{number} devices were changed unexpectedly", "Confirm the changes if you wanted them."],
      problem: ["“{name}” has a problem", "{room}"],
      attention: ["“{name}” is worth a look", "{room}"],
      more: ["{number} more devices stand out", "The list of devices shows them all."],
      damaged: ["The last backup is damaged", "It may not open any more. Back up again."],
      backup_failed: ["The automatic backup of the gateway did not work", "Until it works again, changes are not backed up."],
      incomplete: ["The last backup of the gateway is incomplete", "The gateway did not send everything. Back up again."],
      not_copied: ["The backups are not copied to the network storage", "Check whether the storage is switched on and can be reached."],
      no_backup: ["Nothing is backed up yet", "A backup brings back names, settings and links after a failure."],
      no_ha_backup: ["Home Assistant is not backed up yet", "Names, areas and automations of your OPUS devices."],
      no_gateway_backup: ["The gateway is not backed up yet", "Settings and wall switches of every device."],
    },
    steps: {
      title: "First steps", progress: "{done} of {all} done", hide: "Hide", done: "Done",
      headline: "Welcome", text: "A few steps are left until everything is set up.",
      password: ["Set a password", "It protects your backups. Write it down, nobody can reset it."],
      backup: ["Make the first backup", "It brings back names, settings and links after a failure."],
      automatic: ["Switch on the automatic backup", "It runs at night when something has changed."],
      rooms: ["Assign the devices to rooms", "{number} without a room. The gateway can suggest them: Configure > Gateway rooms as areas."],
    },
    task: {
      more: "More tasks ({number})", group_devices: "Devices and radio", group_switches: "Wall switches",
      group_help: "Emergency and help",
      setup: ["Set up a new device", "Step by step, with learning in"],
      replace: ["Replace a broken device", "The new one takes over everything from the old one"],
      link: ["Link wall switches", "What a button or sensor controls directly"],
      copy: ["Copy settings", "From one device to others of the same type"],
      blinds: ["Calibrate a blind", "So that its position is right"],
      reception: ["Look at the reception", "Signal strength of all devices at a glance"],
      repeater: ["Test a repeater", "Shows after some days whether it helps"],
      plan: ["Floor plan", "Where the devices are and how well each is received"],
      find: ["Find a device", "Switches it briefly, so you see which one it is"],
      links: ["Who controls what?", "Wall switches and the devices they control"],
      without: ["What works without Home Assistant?", "Which button still switches which lamp or blind"],
      backup: ["Back up now", "Home Assistant and the gateway"],
      sheet: ["Print the emergency sheet", "All devices by room, for the day nothing works"],
      support: ["Make a support package", "One report for Jäger Direkt or your electrician, without passwords"],
    },
  },
  de: {
    failed: ["Die Prüfung hat nicht geklappt", "Ob alles in Ordnung ist, lässt sich gerade nicht sagen. Bitte versuche es noch einmal."],
    again: "Noch einmal versuchen",
    all_good: "Alles in Ordnung",
    one_waits: "Eine Sache wartet auf dich.",
    waits: "{number} Dinge warten auf dich.",
    almost: "Fast alles in Ordnung",
    nothing_waits: "Nichts wartet auf dich.",
    checking: "Wird noch geprüft", checking_text: "Home Assistant verbindet sich noch mit dem Gateway.",
    asking: "Gleich siehst du hier, ob alles in Ordnung ist.",
    slow: "Das dauert länger als sonst.",
    slow_gateway: "Das dauert länger als sonst. Vielleicht antwortet das Gateway gerade nicht.",
    parts: { gateway: "Gateway", devices: "Geräte", backup: "Sicherung" }, unknown: "Nicht geprüft",
    not_all: "Nicht alles ließ sich prüfen", not_all_text: "Der Stand der Sicherungen ließ sich nicht lesen.",
    unheard: "Über die Geräte ist noch nichts bekannt.", unheard_one: "Über 1 Gerät ist noch nichts bekannt.", unheard_some: "Über {number} Geräte ist noch nichts bekannt.",
    connected: "Verbunden", not_connected: "Nicht verbunden", starting: "Verbindet …",
    no_gateway: "Kein Gateway", add_gateway: "Gateway hinzufügen",
    devices: "{number} Geräte", one_device: "1 Gerät", no_devices: "Noch keine Geräte", unread: "Geräte nicht gelesen",
    stand_out: "{number} auffällig", one_stands_out: "1 auffällig", none_stand_out: "Nichts fällt auf",
    backed_up: "Gesichert", not_backed_up: "Noch nicht gesichert", partly: "Nur zum Teil gesichert",
    last: "Zuletzt {when}", automatic: "automatische Sicherung ist an",
    only_ha: "Das Gateway fehlt noch", only_gateway: "Home Assistant fehlt noch",
    waiting: "Das wartet auf dich",
    tasks: "Was möchtest du tun?",
    motion: "Animationen", motion_hint: "Sanfte Bewegung auf dieser Seite, und Lampen, die leuchten, wenn sie an sind.",
    go_on: "Weitermachen", look: "Ansehen", open: "Öffnen",
    accept: "Für mich ok", accept_label: "{name}: für mich ok", not_saved: "Das ließ sich nicht speichern. Bitte versuche es noch einmal.",
    accepted_one: "1 Gerät als ok abgehakt", accepted: "{number} Geräte als ok abgehakt", show: "Anzeigen",
    accept_hint: "Was für dich so in Ordnung ist, kannst du abhaken. Es meldet sich wieder, wenn sich dort etwas ändert.",
    why: {
      reception_weak: "Schwacher Empfang ({dbm} dBm)", silent: "Seit {days} Tagen kein Kontakt",
      link_deleted: "Mit einem gelöschten Gerät verknüpft (…\u2060{id_end})", link_unknown: "Unbekannter Taster (…\u2060{id_end})",
      battery_low: "Die Batterie ist schwach", other: "Einstellungen oder Meldungen des Geräts",
    },
    wait: {
      unavailable: ["{name} antwortet nicht", "Prüfe Strom und Netzwerk."],
      login: ["Home Assistant kann sich an {name} nicht anmelden", "Melde dich unter Einstellungen > Geräte & Dienste neu an."],
      setup_failed: ["{name} ließ sich nicht einrichten", "Unter Einstellungen > Geräte & Dienste steht, warum."],
      failed: ["Die Prüfung von {name} hat nicht geklappt", "Im Protokoll von Home Assistant steht, warum."],
      empty: ["{name} hat eine leere Geräteliste geschickt", "Wurde es gerade neu gestartet, prüfe in ein paar Minuten noch einmal."],
      setup: ["Ein neues Gerät ist noch nicht fertig eingerichtet", "Einige Schritte wurden übersprungen und lassen sich jetzt nachholen."],
      copy: ["Einstellungen sind noch nicht bei jedem Gerät angekommen", "Beim Übertragen haben einige Geräte nicht geantwortet."],
      restore: ["Aus einer Sicherung wurde nicht alles bestätigt", "Ein Gerät hat nicht geantwortet oder einen Wert nicht übernommen. Die Seite zeigt dir, was fehlt."],
      blind_time: ["Die Fahrzeit von „{name}“ ist noch erhöht", "Bis sie zurückgestellt ist, stimmen Zwischenstellungen nicht."],
      changed_one: ["„{name}“ wurde unerwartet geändert", "Bestätige die Änderung, wenn du sie wolltest."],
      changed: ["{number} Geräte wurden unerwartet geändert", "Bestätige die Änderungen, wenn du sie wolltest."],
      problem: ["„{name}“ hat ein Problem", "{room}"],
      attention: ["„{name}“ ist einen Blick wert", "{room}"],
      more: ["{number} weitere Geräte fallen auf", "Die Geräteliste zeigt alle."],
      damaged: ["Die letzte Sicherung ist beschädigt", "Sie lässt sich vielleicht nicht mehr öffnen. Sichere noch einmal."],
      backup_failed: ["Die automatische Sicherung des Gateways hat nicht geklappt", "Bis sie wieder läuft, werden Änderungen nicht gesichert."],
      incomplete: ["Die letzte Sicherung des Gateways ist unvollständig", "Das Gateway hat nicht alles geliefert. Sichere noch einmal."],
      not_copied: ["Die Sicherungen werden nicht auf den Netzwerkspeicher kopiert", "Prüfe, ob der Speicher eingeschaltet und erreichbar ist."],
      no_backup: ["Es ist noch nichts gesichert", "Eine Sicherung bringt nach einem Ausfall Namen, Einstellungen und Verknüpfungen zurück."],
      no_ha_backup: ["Home Assistant ist noch nicht gesichert", "Namen, Bereiche und Automationen deiner OPUS-Geräte."],
      no_gateway_backup: ["Das Gateway ist noch nicht gesichert", "Einstellungen und Taster jedes Geräts."],
    },
    steps: {
      title: "Erste Schritte", progress: "{done} von {all} erledigt", hide: "Ausblenden", done: "Erledigt",
      headline: "Willkommen", text: "Ein paar Schritte fehlen noch, dann ist alles eingerichtet.",
      password: ["Passwort festlegen", "Es schützt deine Sicherungen. Schreib es auf, niemand kann es zurücksetzen."],
      backup: ["Zum ersten Mal sichern", "Bringt nach einem Ausfall Namen, Einstellungen und Verknüpfungen zurück."],
      automatic: ["Automatische Sicherung einschalten", "Sie läuft nachts, wenn sich etwas geändert hat."],
      rooms: ["Geräte Räumen zuordnen", "{number} ohne Raum. Das Gateway kann sie vorschlagen: Konfigurieren > Gateway-Räume als Bereiche."],
    },
    task: {
      more: "Weitere Aufgaben ({number})", group_devices: "Geräte und Funk", group_switches: "Taster",
      group_help: "Notfall und Hilfe",
      setup: ["Neues Gerät einrichten", "Schritt für Schritt, mit Anlernen"],
      replace: ["Defektes Gerät austauschen", "Der Ersatz übernimmt alles vom alten"],
      link: ["Taster verknüpfen", "Was ein Taster oder Melder steuert"],
      copy: ["Einstellungen übertragen", "Von einem Gerät auf andere vom gleichen Typ"],
      blinds: ["Jalousie einmessen", "Damit die Position stimmt"],
      reception: ["Empfang ansehen", "Funkstärke aller Geräte auf einen Blick"],
      repeater: ["Repeater testen", "Zeigt nach ein paar Tagen, ob er hilft"],
      plan: ["Grundriss", "Wo die Geräte sind und wie gut ihr Empfang ist"],
      find: ["Gerät finden", "Schaltet es kurz, damit du siehst, welches es ist"],
      links: ["Wer schaltet was?", "Taster und die Geräte, die sie schalten"],
      without: ["Was geht ohne Home Assistant?", "Welche Taste dann noch welche Lampe oder Jalousie schaltet"],
      backup: ["Jetzt sichern", "Home Assistant und das Gateway"],
      sheet: ["Notfallblatt drucken", "Alle Geräte nach Raum, für den Tag, an dem nichts mehr geht"],
      support: ["Supportpaket erstellen", "Ein Bericht für Jäger Direkt oder deinen Elektriker, ohne Passwörter"],
    },
  },
};

const STYLE = `
  :host { display: block; min-height: 100%; background: var(--primary-background-color);
    color: var(--primary-text-color); font-family: var(--ha-font-family-body, Roboto, sans-serif);
    --tint: color-mix(in srgb, var(--primary-color) 12%, transparent);
    --good: var(--success-color, #43a047); --warn: var(--warning-color, #ffa600);
    --bad: var(--error-color, #db4437); }
  * { box-sizing: border-box; }
  [hidden] { display: none !important; }
  .bar { position: sticky; top: 0; z-index: 2; display: flex; align-items: center; gap: 4px;
    height: var(--header-height, 56px); padding: 0 12px; font-size: 20px;
    background: var(--app-header-background-color, var(--primary-color));
    color: var(--app-header-text-color, #fff); }
  .bar .title { flex: 1; min-width: 0; padding-left: 4px; overflow: hidden; text-overflow: ellipsis;
    white-space: nowrap; }
  main { max-width: 920px; margin: 0 auto; padding: 24px 16px 48px; display: grid; gap: 20px;
    grid-template-columns: minmax(0, 1fr); }
  h1, h2, p { margin: 0; }
  h1 { font-size: var(--opus-title-size, 22px); font-weight: 500; line-height: 1.3; }
  h2 { font-size: 13px; font-weight: 500; letter-spacing: .5px; text-transform: uppercase;
    color: var(--secondary-text-color); margin: 8px 4px -8px; }
  p { line-height: 1.5; overflow-wrap: anywhere; }
  .muted { color: var(--secondary-text-color); font-size: 14px; line-height: 1.45; }
  .tight { display: grid; gap: 2px; min-width: 0; flex: 1; }
  .head { display: flex; gap: 16px; align-items: center; min-width: 0; }
  .card { background: var(--card-background-color); border: 1px solid var(--divider-color);
    border-radius: var(--opus-card-radius, 20px); padding: 18px 20px; min-width: 0; }
  .badge { flex: none; display: grid; place-items: center; width: 48px; height: 48px; border-radius: 16px;
    background: var(--tint); color: var(--primary-color); --mdc-icon-size: 26px; }
  .badge.good { background: color-mix(in srgb, var(--good) 15%, transparent); color: var(--good); }
  .badge.warn { background: color-mix(in srgb, var(--warn) 18%, transparent); color: var(--warn); }
  .badge.bad { background: color-mix(in srgb, var(--bad) 14%, transparent); color: var(--bad); }
  .badge.small { width: 40px; height: 40px; border-radius: 12px; --mdc-icon-size: 22px; }
  .three { display: grid; gap: 16px; grid-template-columns: repeat(auto-fit, minmax(min(240px, 100%), 1fr)); }
  .two { display: grid; gap: 16px; grid-template-columns: repeat(auto-fit, minmax(min(340px, 100%), 1fr)); }
  a.card { display: flex; gap: 16px; align-items: center; color: inherit; text-decoration: none; }
  a.card:hover { border-color: var(--primary-color); }
  a:focus-visible, button:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
  .name { font-weight: 500; font-size: 16px; overflow-wrap: anywhere; }
  .task .name { font-size: 17px; }
  .tasks { display: grid; gap: 16px; grid-template-columns: minmax(0, 1fr); }
  .task.small { padding: 12px 16px; border-radius: 16px; }
  .task.small .name { font-size: 16px; }
  .more > summary { display: inline-flex; align-items: center; gap: 6px; min-height: 44px; padding: 0 16px 0 10px;
    border-radius: 22px; box-shadow: inset 0 0 0 1px var(--divider-color); font-weight: 500; cursor: pointer;
    list-style: none; user-select: none; }
  .more > summary::-webkit-details-marker { display: none; }
  .more > summary ha-icon { transition: transform .15s; }
  .more[open] > summary ha-icon { transform: rotate(180deg); }
  .more h3 { margin: 18px 4px 8px; font-size: 14px; font-weight: 500; color: var(--secondary-text-color); }
  .task > ha-icon:last-child { flex: none; color: var(--secondary-text-color); transition: transform .2s; }
  a.card { transition: transform .14s, box-shadow .2s, border-color .2s; }
  a.card:hover { box-shadow: 0 4px 18px rgba(0, 0, 0, .08); }
  a.card:hover > ha-icon:last-child { transform: translateX(4px); color: var(--primary-color); }
  a.card:active { transform: scale(.98); box-shadow: none; }
  a.card .badge { transition: transform .2s; }
  a.card:hover .badge { transform: scale(1.06); }
  .btn { transition: transform .12s; }
  .btn:active { transform: scale(.96); }
  .more.opening[open] > :not(summary) { animation: come .26s cubic-bezier(.2, .8, .2, 1) backwards; }
  .more.opening[open] > :nth-child(n+4) { animation-delay: .04s; }
  .more.opening[open] > :nth-child(n+7) { animation-delay: .08s; }
  /* Once, when the page is opened. */
  main.first > * { animation: come .32s cubic-bezier(.2, .8, .2, 1) backwards; }
  main.first > :nth-child(2) { animation-delay: .04s; }
  main.first > :nth-child(3) { animation-delay: .08s; }
  main.first > :nth-child(n+4) { animation-delay: .12s; }
  main.first .head .badge { animation: pop .45s cubic-bezier(.3, 1.6, .5, 1) .1s backwards; }
  :host([calm]) *, :host([calm]) *::before, :host([calm]) *::after { transition: none !important; animation: none !important; scroll-behavior: auto !important; }
  .setting { display: flex; align-items: center; gap: 16px; margin-top: 8px; padding: 12px 4px; border-top: 1px solid var(--divider-color); cursor: pointer; }
  .setting .name { font-size: 15px; }
  .setting input { flex: none; appearance: none; width: 52px; height: 32px; margin: 0; border-radius: 16px; cursor: pointer;
    background: color-mix(in srgb, var(--primary-text-color) 25%, transparent); position: relative; transition: background-color .2s; }
  .setting input::after { content: ""; position: absolute; top: 4px; left: 4px; width: 24px; height: 24px; border-radius: 50%;
    background: #fff; box-shadow: 0 1px 3px rgba(0, 0, 0, .3); transition: transform .2s cubic-bezier(.4, 0, .2, 1); }
  .setting input:checked { background: var(--primary-color); }
  .setting input:checked::after { transform: translateX(20px); }
  .setting input:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
  @keyframes come { from { opacity: 0; transform: translateY(10px); } }
  @keyframes pop { from { opacity: 0; transform: scale(.6); } }
  @media (prefers-reduced-motion: reduce) {
    a.card, a.card .badge, .btn, .task > ha-icon:last-child { transition: none; }
    a.card:active, .btn:active, a.card:hover .badge, a.card:hover > ha-icon:last-child { transform: none; }
    .more.opening[open] > :not(summary), main.first > *, main.first .head .badge { animation: none; }
  }
  .settling { pointer-events: none; }
  .list { padding: 6px 20px; }
  .hint { margin: -8px 4px 0; }
  .hint a { display: inline-block; padding: 8px 4px; color: var(--primary-color); }
  /* Still being checked: the sign breathes until there is an answer. */
  .badge.waiting { animation: breathe 1.6s ease-in-out infinite; }
  @keyframes breathe { 50% { opacity: .45; } }
  @media (prefers-reduced-motion: reduce) { .badge.waiting { animation: none; } }
  .btn ha-icon { margin-right: 6px; --mdc-icon-size: 20px; }
  .item { display: flex; flex-wrap: wrap; gap: 12px 16px; align-items: center; padding: 12px 0;
    border-top: 1px solid var(--divider-color); }
  .item:first-child { border-top: 0; }
  .item .tight { flex: 1 1 220px; }
  /* The button stays next to its step, also on a phone. */
  .steps .item .tight { flex: 1 1 130px; }
  .btn { flex: none; display: inline-flex; align-items: center; justify-content: center; min-height: 44px;
    padding: 0 20px; border-radius: 22px; border: 0; background: var(--tint); color: var(--primary-text-color);
    font: inherit; font-weight: 500; text-decoration: none; cursor: pointer; }
  .btn.plain { background: transparent; box-shadow: inset 0 0 0 1px var(--divider-color); }
  .btn:disabled { opacity: .5; cursor: default; }
  .btn.primary { background: color-mix(in srgb, var(--primary-color) 82%, #000); color: var(--text-primary-color, #fff); }
  @media (max-width: 600px) {
    main { padding: 16px 12px 40px; gap: 14px; }
    .three, .two { gap: 10px; }
    .card { padding: 14px 16px; border-radius: 18px; }
    .list { padding: 4px 16px; }
  }
`;

/** Create an element; children are nodes or plain text. */
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key in node) node[key] = value;
    else node.setAttribute(key, value);
  }
  node.append(...children.filter((child) => child !== null && child !== undefined && child !== false));
  return node;
}

/** What still stands out at a device, without what the user called fine. */
const openFindings = ({ findings }) => findings.filter((finding) => !finding.accepted && finding.status !== "ok");

// The tab is built anew with every visit, so the browser tab keeps this.
const MORE_KEY = "opus_greennet_more_tasks";

/** Read from the storage of the browser tab; it can be switched off. */
// Kept in the browser: "off" if the user wants a page that stands still. The frame reads it too.
const MOTION_KEY = "opus_greennet_motion";

/** What this browser remembers: for this visit, or with `lasting` for good. */
function remembered(key, lasting = false) {
  try {
    return (lasting ? window.localStorage : window.sessionStorage).getItem(key);
  } catch (err) {
    return null;
  }
}

function remember(key, value, lasting = false) {
  try {
    (lasting ? window.localStorage : window.sessionStorage).setItem(key, value);
  } catch (err) {
    // Then it starts as it always does.
  }
}

const icon = (name) => el("ha-icon", { icon: name, "aria-hidden": "true" });
const badge = (name, tone = "", small = false) =>
  el("div", { className: `badge ${tone}${small ? " small" : ""}${name === "mdi:progress-clock" ? " waiting" : ""}` }, icon(name));

class OpusStartPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._info = null;
    this._gateways = null;
    // What was read, whether it worked or not. Until then its place says that it is being checked.
    this._read = new Set();
    this._failed = false;
    this._slow = false;
    // Devices that are being ticked off, and the one where it did not work.
    this._saving = new Set();
    this._notSaved = null;
    // Unknown until it was read; then nothing is shown too early.
    this._stepsOver = true;
    // Whether the fold with the less common tasks is open; coming back from a task finds it as it was.
    this._moreOpen = remembered(MORE_KEY) === "open";
    // The latest reading; the answer to an older one has no say any more.
    this._latest = 0;
    // After a restart of Home Assistant nothing from before may stay. The gateway can fail at any time.
    this._onReady = () => this._load();
    this._onVisible = () => { if (!document.hidden && Date.now() - this._loadedAt >= FRESH_MS / 2) this._load(); };
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (this._menu) this._menu.hass = hass;
    const language = hass.locale?.language || hass.language || "en";
    if (language !== this._language) {
      this._language = language;
      if (this._main) this._render();
    }
    if (first && this.isConnected) this._start();
  }

  set narrow(narrow) {
    this._narrow = narrow;
    if (this._menu) this._menu.narrow = narrow;
  }

  /** The address of the page and its tabs, from the frame. */
  set pages(pages) {
    const known = JSON.stringify(this._pages?.tabs.map((tab) => tab.path));
    this._pages = pages;
    if (this._main && known !== JSON.stringify(pages.tabs.map((tab) => tab.path))) this._render();
  }

  set route(route) {
    this._route = route;
  }

  connectedCallback() {
    if (!this._main) this._build();
    if (this._hass) this._start();
  }

  _start() {
    this._connection = this._hass.connection;
    this._connection.addEventListener("ready", this._onReady);
    document.addEventListener("visibilitychange", this._onVisible);
    this._fresh = setInterval(this._onVisible, FRESH_MS);
    this._load();
  }

  disconnectedCallback() {
    // Coming back shows the state of that moment, never an old one.
    clearTimeout(this._retry);
    clearTimeout(this._slowTimer);
    clearInterval(this._fresh);
    this._connection?.removeEventListener("ready", this._onReady);
    document.removeEventListener("visibilitychange", this._onVisible);
    this._latest += 1;
    this._info = this._gateways = null;
    this._read.clear();
  }

  get _texts() {
    return /^de\b/i.test(this._language || "") ? TEXTS.de : TEXTS.en;
  }

  _fill(text, values = {}) {
    return text.replace(/\{(\w+)\}/g, (whole, key) => (values[key] === undefined ? whole : values[key]));
  }

  _build() {
    this._menu = el("ha-menu-button");
    this._menu.hass = this._hass;
    this._menu.narrow = this._narrow;
    this._main = el("main");
    this.shadowRoot.replaceChildren(
      el("style", { textContent: STYLE }),
      el("div", { className: "bar" }, this._menu, el("div", { className: "title" }, TITLE)),
      // The frame of the page puts its tabs here.
      el("slot", { name: "tabs" }),
      this._main,
    );
    this._render();
  }

  /** Read all parts at once. Each is shown as soon as it is there, the gateway can take its time. */
  async _load() {
    clearTimeout(this._retry);
    clearTimeout(this._slowTimer);
    const reading = ++this._latest;
    this._loadedAt = Date.now();
    this._failed = this._slow = false;
    if (!this._info) this._read.delete("info");
    if (!this._gateways) this._read.delete("check");
    this._render();
    this._slowTimer = setTimeout(() => {
      this._slow = true;
      this._render();
    }, SLOW_MS);
    const part = async (name, message, take, fail) => {
      let answer;
      let error = null;
      try {
        answer = message && await this._ask(reading, message);
      } catch (err) {
        window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
        error = err;
      }
      if (reading !== this._latest) return;
      if (error) fail();
      else take(answer);
      this._read.add(name);
      this._render();
    };
    // Without the backup part of the page its command never comes. The rest is still worth showing.
    const backup = !this._pages || this._pages.tabs.some((tab) => tab.path === "backup");
    await Promise.all([
      part("info", backup && { type: INFO, language: this._language },
        (info) => { this._info = info || null; }, () => { this._info = null; }),
      part("check", { type: CHECK }, ({ gateways }) => {
        this._gateways = gateways;
        this._follow(reading, 0);
      }, () => {
        // What was known before says nothing about now.
        this._gateways = null;
        this._failed = true;
      }),
      part("steps", { type: "frontend/get_user_data", key: STEPS_KEY },
        (steps) => { this._stepsOver = Boolean(steps?.value); }, () => { this._stepsOver = true; }),
    ]);
    if (reading !== this._latest) return;
    clearTimeout(this._slowTimer);
    // Once everything was set up, a new device without a room does not bring them back.
    if (!this._stepsOver && this._steps()?.every((step) => step.done)) this._endSteps();
  }

  /** Whether the state of the backups was asked for, but could not be read. */
  get _backupsUnread() {
    return this._read.has("info") && !this._info && Boolean(this._url("backup"));
  }

  /** Send a command. While Home Assistant starts, it does not exist yet and is tried again. */
  async _ask(reading, message) {
    for (let attempt = 0; ; attempt += 1) {
      try {
        return await this._hass.connection.sendMessagePromise(message);
      } catch (err) {
        if (err?.code !== "unknown_command" || attempt >= RETRIES || reading !== this._latest) throw err;
      }
      await new Promise((resolve) => { setTimeout(resolve, RETRY_MS); });
      // The page was left or is being read again.
      if (reading !== this._latest) return null;
    }
  }

  /** Whether something is still being read, so that nothing can be said about the whole yet. */
  get _pending() {
    return ["info", "check", "steps"].some((name) => !this._read.has(name));
  }

  /** After a restart the gateways follow later than the page. Only they are asked again. */
  _follow(reading, attempt) {
    const starting = (this._gateways || [])
      .filter((gateway) => gateway.reason === "starting").map((gateway) => gateway.entry_id);
    if (!starting.length || attempt >= RETRIES || !this.isConnected) return;
    this._retry = setTimeout(async () => {
      let fresh = new Map();
      try {
        const { gateways } = await this._hass.connection.sendMessagePromise({ type: CHECK, entry_ids: starting });
        fresh = new Map(gateways.map((gateway) => [gateway.entry_id, gateway]));
      } catch (err) {
        window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
        // The next attempt may work.
      }
      if (reading !== this._latest) return;
      if (fresh.size) {
        this._gateways = this._gateways.map((gateway) => fresh.get(gateway.entry_id) || gateway);
        this._render();
      }
      this._follow(reading, attempt + 1);
    }, RETRY_MS);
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

  _when(value) {
    const { time_format: format, time_zone: zone } = this._hass.locale || {};
    const options = { dateStyle: "medium", timeStyle: "short" };
    if (format === "12") options.hourCycle = "h12";
    if (format === "24") options.hourCycle = "h23";
    if (zone === "server") options.timeZone = this._hass.config.time_zone;
    return new Date(value).toLocaleString(this._texts === TEXTS.de ? this._language : "en", options);
  }

  /** The newest complete backup of a kind that the page made itself. */
  _latestBackup(kind) {
    return (this._info?.backups || [])
      .filter((backup) => backup.kind === kind && !backup.error && !backup.uploaded && !backup.partial && !backup.safety)
      .map((backup) => backup.stored_at).sort((a, b) => new Date(b) - new Date(a))[0];
  }

  /** What a new user still has to set up; null if that cannot be told. */
  _steps() {
    const info = this._info;
    const gateways = this._gateways || [];
    if (!info || !gateways.length || gateways.some((gateway) => gateway.reason)) return null;
    const texts = this._texts.steps;
    const backup = this._url("backup");
    const bare = gateways.flatMap((gateway) => gateway.devices || [])
      .filter((device) => device.registry_id && !device.has_area).length;
    return [
      { name: "mdi:lock-outline", text: texts.password, href: backup, done: Boolean(info.key && !info.key.unreadable) },
      { name: "mdi:shield-plus-outline", text: texts.backup, href: backup,
        done: Boolean(this._latestBackup("ha") && this._latestBackup("gateway")) },
      { name: "mdi:calendar-clock", text: texts.automatic, href: backup, done: Boolean(info.automatic?.enabled) },
      { name: "mdi:floor-plan", text: texts.rooms, href: INTEGRATION_URL, done: !bare,
        values: { number: bare === 1 ? this._texts.one_device : this._fill(this._texts.devices, { number: bare }) } },
    ];
  }

  /** Keep in Home Assistant that the first steps are done or not wanted. */
  async _endSteps() {
    this._stepsOver = true;
    this._render();
    try {
      await this._hass.connection.sendMessagePromise({ type: "frontend/set_user_data", key: STEPS_KEY, value: true });
    } catch (err) {
      window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
      // Then they are back with the next visit.
    }
  }

  _stepsCard(steps) {
    const texts = this._texts.steps;
    const done = steps.filter((step) => step.done).length;
    return [el("h2", {}, texts.title), el("div", { className: "card list steps" },
      ...steps.map(({ name, text: [title, text], values, href, done: ready }) => el("div", { className: "item" },
        badge(ready ? "mdi:check" : name, ready ? "good" : "", true),
        el("div", { className: "tight" }, el("span", { className: "name" }, title),
          el("span", { className: "muted" }, ready ? texts.done : this._fill(text, values))),
        !ready && this._link(href, { className: "btn", "data-key": `step ${name}` }, this._texts.open))),
      el("div", { className: "item" }, el("p", { className: "muted tight" }, this._fill(texts.progress, { done, all: steps.length })),
        el("button", { className: "btn plain", type: "button", onclick: () => this._endSteps() }, texts.hide)))];
  }

  /** What waits for the user: [tone, icon, title, text, button, address]. */
  _waiting(steps = null) {
    const texts = this._texts;
    const found = [];
    const add = (tone, name, [title, text], values, button, href, more = {}) => {
      if (href) found.push({ tone, name, title: this._fill(title, values), text: this._fill(text, values), button, href, ...more });
    };
    const gateways = this._gateways || [];
    for (const gateway of gateways.filter((item) => item.reason && item.reason !== "starting")) {
      const empty = gateway.reason === "empty";
      add(empty ? "warn" : "bad", empty ? "mdi:alert" : "mdi:lan-disconnect",
        texts.wait[gateway.reason] || texts.wait.failed, { name: gateway.title }, texts.look, this._url("devices"));
    }
    const devices = gateways.flatMap((gateway) =>
      (gateway.devices || []).map((device) => ({ ...device, gateway, original: device })));
    const odd = devices.filter((device) => device.status === "problem" || device.status === "attention");
    // Never count a single device as the rest.
    const named = odd.length > NAMED + 1 ? NAMED : odd.length;
    for (const device of odd.slice(0, named)) {
      const problem = device.status === "problem";
      const findings = openFindings(device);
      // Everything that would be ticked off is named.
      const why = problem ? null : [...new Set(findings.map(({ code, values }) =>
        this._fill(texts.why[code] || texts.why.other, values)))].join(", ");
      add(problem ? "bad" : "warn", problem ? "mdi:alert-circle" : "mdi:alert", texts.wait[device.status],
        { name: device.name, room: [device.room, why].filter(Boolean).join(" · ") },
        texts.look, this._url("devices", `/${device.status}`),
        // A fault cannot be ticked off, and neither can a part of what stands out.
        { accept: findings.length && findings.every((finding) => finding.acceptable)
          ? () => this._accept(device.gateway, device.original) : null,
        key: `${device.gateway.entry_id}|${device.device_id}`, device: device.name });
    }
    if (odd.length > named) {
      add("warn", "mdi:alert", texts.wait.more, { number: odd.length - named }, texts.look, this._url("devices"));
    }
    const info = this._info;
    if (!info) return found;
    if (info.setups > 0) {
      add("warn", "mdi:progress-wrench", texts.wait.setup, {}, texts.go_on, this._url("backup", "/setup"));
    }
    if (Object.keys(info.copies || {}).length) {
      add("warn", "mdi:content-copy", texts.wait.copy, {}, texts.go_on, this._url("backup", "/copy"));
    }
    // The newest one; its page leads on, and the list marks the others.
    const unfinished = (info.backups || []).find((backup) => info.open?.[backup.id]);
    if (unfinished) {
      add("warn", "mdi:backup-restore", texts.wait.restore, {}, texts.go_on, this._url("backup", `/${unfinished.id}`));
    }
    for (const name of info.raised_times || []) {
      add("warn", "mdi:window-shutter", texts.wait.blind_time, { name }, texts.go_on, this._url("blind-times"));
    }
    const changed = info.deviations?.found || [];
    if (changed.length === 1) {
      add("warn", "mdi:alert-outline", texts.wait.changed_one, { name: changed[0].name }, texts.look, this._url("backup"));
    } else if (changed.length) {
      add("warn", "mdi:alert-outline", texts.wait.changed, { number: changed.length }, texts.look, this._url("backup"));
    }
    // The message to the phone leads here, so this names the same.
    for (const trouble of info.troubles || []) {
      add(trouble === "damaged" ? "bad" : "warn", "mdi:shield-alert", texts.wait[trouble === "failed" ? "backup_failed" : trouble],
        {}, texts.look, this._url("backup"));
    }
    // The first steps name the first backup already.
    if (info.gateways.length && !steps) {
      const ha = this._latestBackup("ha");
      const gateway = this._latestBackup("gateway");
      const missing = !ha && !gateway ? "no_backup" : !ha ? "no_ha_backup" : !gateway ? "no_gateway_backup" : null;
      if (missing) add("warn", "mdi:shield-alert", texts.wait[missing], {}, texts.open, this._url("backup"));
    }
    return found;
  }

  /** Tick off what stands out at a device; it stays that way until something changes there. */
  async _accept(gateway, device) {
    const key = `${gateway.entry_id}|${device.device_id}`;
    if (this._saving.has(key)) return;
    this._saving.add(key);
    this._notSaved = null;
    this._render();
    // What is ticked off already keeps the values it was ticked off with.
    const findings = device.findings.filter((finding) => finding.acceptable && !finding.accepted);
    try {
      await this._hass.connection.sendMessagePromise({ type: ACCEPT, entry_id: gateway.entry_id,
        device_id: device.device_id, findings: findings.map(({ code, values }) => ({ code, values })) });
      for (const finding of findings) finding.accepted = true;
      device.status = "ok";
    } catch (err) {
      window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
      this._notSaved = key;
    }
    this._saving.delete(key);
    if (!this._gateways) return;
    // The list was read again in the meantime, perhaps before this was saved.
    if (!this._gateways.some(({ devices }) => devices?.includes(device))) this._load();
    else this._render();
  }

  /** The devices the check found nothing to go by for, and the sentence about them. */
  _unheard() {
    const texts = this._texts;
    const devices = (this._gateways || []).flatMap((gateway) => gateway.devices || []);
    const number = devices.filter((device) => device.status === "unknown").length;
    const all = number > 0 && number === devices.length;
    return { all, text: all ? texts.unheard : number === 1 ? texts.unheard_one : number ? this._fill(texts.unheard_some, { number }) : "" };
  }

  _status() {
    const texts = this._texts;
    const gateways = this._gateways || [];
    const tile = (tone, name, title, text, href) => {
      const content = [badge(name, tone), el("div", { className: "tight" },
        el("span", { className: "name" }, title), text && el("span", { className: "muted" }, text))];
      return href ? this._link(href, { className: "card", "data-key": `tile ${href}` }, ...content)
        : el("div", { className: "card head" }, ...content);
    };
    const offline = gateways.filter((gateway) => gateway.reason && gateway.reason !== "empty");
    const starting = offline.length > 0 && offline.every((gateway) => gateway.reason === "starting");
    const names = gateways.map((gateway) => gateway.title).join(", ");
    const connection = !gateways.length
      ? tile("warn", "mdi:lan-disconnect", texts.no_gateway, texts.add_gateway, "/config/integrations/dashboard")
      : tile(offline.length ? (starting ? "" : "bad") : "good", offline.length ? "mdi:lan-disconnect" : "mdi:lan-connect",
        offline.length ? (starting ? texts.starting : texts.not_connected) : texts.connected, names, null);
    const devices = gateways.flatMap((gateway) => gateway.devices || []);
    const odd = devices.filter((device) => device.status === "problem" || device.status === "attention").length;
    const unread = gateways.some((gateway) => gateway.reason);
    const count = !devices.length ? (unread ? texts.unread : texts.no_devices)
      : devices.length === 1 ? texts.one_device : this._fill(texts.devices, { number: devices.length });
    const { all: allUnheard, text: unheard } = this._unheard();
    const device = tile(odd ? "warn" : devices.length && !allUnheard ? "good" : "", odd ? "mdi:alert" : "mdi:devices", count,
      devices.length ? (odd === 1 ? texts.one_stands_out : odd ? this._fill(texts.stand_out, { number: odd }) : unheard || texts.none_stand_out) : "",
      this._url("devices"));
    // Neither good nor bad: not answered yet, or not answered at all.
    const open = (name, href) => tile("", this._failed ? "mdi:help-circle-outline" : "mdi:progress-clock",
      texts.parts[name], this._failed ? texts.unknown : texts.checking, href);
    const tiles = this._gateways ? [connection, device] : [open("gateway", null), open("devices", this._url("devices"))];
    if (!this._read.has("info") && this._url("backup")) {
      tiles.push(tile("", "mdi:progress-clock", texts.parts.backup, texts.checking, this._url("backup")));
    } else if (this._backupsUnread) {
      tiles.push(tile("", "mdi:help-circle-outline", texts.parts.backup, texts.unknown, this._url("backup")));
    } else if (this._info) {
      const ha = this._latestBackup("ha");
      const gateway = this._latestBackup("gateway");
      const newest = [ha, gateway].filter(Boolean).sort((a, b) => new Date(b) - new Date(a))[0];
      const title = ha && gateway ? texts.backed_up : newest ? texts.partly : texts.not_backed_up;
      const text = ha && gateway
        ? [this._fill(texts.last, { when: this._when(newest) }), this._info.automatic?.enabled && texts.automatic].filter(Boolean).join(", ")
        : ha ? texts.only_ha : gateway ? texts.only_gateway : "";
      const good = ha && gateway && !this._info.troubles?.length;
      tiles.push(tile(good ? "good" : "warn", good ? "mdi:shield-check" : "mdi:shield-alert",
        title, text, this._url("backup")));
    }
    return el("div", { className: "three" }, ...tiles);
  }

  /**
   * What most people come for stays in sight; the rest waits in a fold, in groups.
   * Every new task belongs to a group here, so the page does not grow with each one.
   */
  _tasks() {
    const texts = this._texts.task;
    // The fold says so a moment after a tap. What is on the page counts until then.
    const fold = this._main?.querySelector("details.more");
    if (fold) this._moreOpen = fold.open;
    // The page is only there while a gateway is set up.
    const hasGateway = !this._gateways || this._gateways.length > 0;
    const backup = (rest) => hasGateway && this._url("backup", rest);
    // A task whose part of the page is missing has neither an address nor, perhaps, a text.
    const shown = (tasks) => tasks.filter(([, text, href]) => text && href);
    const main = shown([
      ["mdi:plus-circle-outline", texts.setup, backup("/setup")],
      ["mdi:swap-horizontal", texts.replace, backup("/replace")],
      ["mdi:link-variant-plus", texts.link, backup("/link")],
      ["mdi:lightbulb-on-outline", texts.find, hasGateway && this._url("devices", "/find")],
      ["mdi:signal", texts.reception, this._url("devices", "/reception")],
      ["mdi:shield-plus-outline", texts.backup, this._url("backup")],
    ]);
    const groups = [
      [texts.group_devices, shown([
        ["mdi:content-copy", texts.copy, backup("/copy")],
        ["mdi:window-shutter", texts.blinds, this._url("blind-times")],
        ["mdi:access-point-network", texts.repeater, hasGateway && this._url("repeater-trial")],
        ["mdi:floor-plan", texts.plan, this._url("floor-plan")],
      ])],
      [texts.group_switches, shown([
        ["mdi:gesture-tap-button", texts.links, this._url("links")],
        ["mdi:home-off-outline", texts.without, hasGateway && this._url("without-ha")],
      ])],
      [texts.group_help, shown([
        ["mdi:printer", texts.sheet, backup("/sheet")],
        ["mdi:face-agent", texts.support, hasGateway && this._url("support")],
      ])],
    ].filter(([, tasks]) => tasks.length);
    const tile = (small) => ([name, [title, text], href]) =>
      this._link(href, { className: `card task${small ? " small" : ""}`, "data-key": `task ${href}` }, badge(name, "", small),
        el("div", { className: "tight" }, el("span", { className: "name" }, title), el("span", { className: "muted" }, text)),
        icon("mdi:chevron-right"));
    const parts = [el("div", { className: "two" }, ...main.map(tile(false)))];
    if (groups.length) {
      const summary = el("summary", { "data-key": "more tasks" }, icon("mdi:chevron-down"),
        this._fill(texts.more, { number: groups.reduce((sum, [, tasks]) => sum + tasks.length, 0) }));
      const more = el("details", { className: "more", open: this._moreOpen }, summary,
        ...groups.flatMap(([title, tasks]) => [el("h3", {}, title), el("div", { className: "two" }, ...tasks.map(tile(true)))]));
      // Only a tap opens it softly, not a page that is drawn again.
      summary.addEventListener("click", () => more.classList.toggle("opening", !more.open));
      more.addEventListener("toggle", () => {
        this._moreOpen = more.open;
        remember(MORE_KEY, more.open ? "open" : "");
      });
      parts.push(more);
    }
    return el("div", { className: "tasks" }, ...parts);
  }

  /** The first line: [tone, icon, title, text]. Green only if everything was read. */
  _headline(waiting, steps = null) {
    const texts = this._texts;
    if (this._failed) return ["bad", "mdi:alert-circle-outline", ...texts.failed];
    if (this._pending) {
      return ["", "mdi:progress-clock", texts.checking,
        !this._slow ? texts.asking : this._read.has("check") ? texts.slow : texts.slow_gateway];
    }
    const reasons = this._gateways.map((gateway) => gateway.reason).filter(Boolean);
    // A fault that is known already does not wait for a gateway that is just starting.
    const bad = waiting.some((item) => item.tone === "bad");
    if (reasons.length && !bad && reasons.every((reason) => reason === "starting")) return ["", "mdi:progress-clock", texts.checking, texts.checking_text];
    if (waiting.length) {
      return [bad ? "bad" : "warn", "mdi:alert-circle-outline",
        // Nothing is known about the devices of a gateway that did not answer.
        reasons.length || this._backupsUnread ? texts.not_all : texts.almost,
        [this._backupsUnread && texts.not_all_text,
          waiting.length === 1 ? texts.one_waits : this._fill(texts.waits, { number: waiting.length })].filter(Boolean).join(" ")];
    }
    if (!this._gateways.length) return ["warn", "mdi:alert-circle-outline", texts.no_gateway, ""];
    if (!this._info) return ["", "mdi:help-circle-outline", texts.not_all, texts.not_all_text];
    if (steps) return ["", "mdi:flag-checkered", texts.steps.headline, texts.steps.text];
    const { all, text } = this._unheard();
    if (all) return ["", "mdi:help-circle-outline", texts.not_all, text];
    return ["good", "mdi:check-circle-outline", texts.all_good, [texts.nothing_waits, text].filter(Boolean).join(" ")];
  }

  /** A switch for whoever wants a page that stands still; it is kept in this browser. */
  _motion() {
    const box = el("input", { type: "checkbox", role: "switch", "data-key": "motion", checked: remembered(MOTION_KEY, true) !== "off" });
    box.addEventListener("change", () => {
      remember(MOTION_KEY, box.checked ? "" : "off", true);
      window.dispatchEvent(new CustomEvent("opus-motion"));
    });
    return el("label", { className: "setting" },
      el("span", { className: "tight" }, el("span", { className: "name" }, this._texts.motion),
        el("span", { className: "muted" }, this._texts.motion_hint)), box);
  }

  _render() {
    if (!this._main) return;
    const texts = this._texts;
    // Tiles can have the focus before everything was read.
    const focused = this.shadowRoot.activeElement?.dataset.key;
    const before = this._main.querySelector(".tasks")?.offsetTop;
    const open = this._pending || this._stepsOver ? null : this._steps();
    const steps = open?.some((step) => !step.done) && open.every((step) => step.href) ? open : null;
    // Shown in one go, so that the list does not keep growing. What is known is not held back for long.
    const waiting = this._pending && !this._slow ? [] : this._waiting(steps);
    const [tone, name, title, text] = this._headline(waiting, steps);
    const head = el("div", { className: "head", role: this._failed ? "alert" : "status" }, badge(name, tone),
      el("div", { className: "tight" }, el("h1", {}, title), el("p", { className: "muted" }, text)));
    const parts = [head, (this._failed || this._backupsUnread) && el("div", {}, el("button", { className: "btn primary", type: "button", "data-key": "again",
      onclick: () => this._load() }, texts.again)),
    // What is left to set up comes first, until it is done or hidden.
    ...(steps ? this._stepsCard(steps) : []), this._status()].filter(Boolean);
    // The tasks stand above what comes and goes during use, so they do not move under a finger.
    parts.push(el("h2", {}, texts.tasks), this._tasks());
    if (waiting.length) {
      parts.push(el("h2", {}, texts.waiting), el("div", { className: "card list" }, ...waiting.map((item) =>
        el("div", { className: "item" }, badge(item.name, item.tone, true),
          el("div", { className: "tight" }, el("span", { className: "name" }, item.title),
            item.text && el("span", { className: "muted" }, item.text),
            item.key && item.key === this._notSaved && el("span", { role: "alert" }, texts.not_saved)),
          item.accept && el("button", { className: "btn plain", type: "button", "data-key": `accept ${item.key}`, disabled: this._saving.has(item.key),
            "aria-label": this._fill(texts.accept_label, { name: item.device }), onclick: item.accept }, icon("mdi:check"), texts.accept),
          this._link(item.href, { className: "btn", "data-key": `look ${item.key || item.title}` }, item.button)))));
      if (waiting.some((item) => item.accept)) parts.push(el("p", { className: "muted hint" }, texts.accept_hint));
    }
    const accepted = (this._gateways || []).flatMap((gateway) => gateway.devices || [])
      .filter((device) => device.findings.some((finding) => finding.accepted)).length;
    const list = this._url("devices", "/accepted");
    if (accepted && list) {
      parts.push(el("p", { className: "muted hint" },
        accepted === 1 ? texts.accepted_one : this._fill(texts.accepted, { number: accepted }), " · ",
        this._link(list, { "data-key": "accepted" }, texts.show)));
    }
    parts.push(this._motion());
    this._main.replaceChildren(...parts);
    if (!this._cameIn) {
      // The page comes in once, with its first drawing; what is drawn again later just stands there.
      this._cameIn = true;
      this._main.classList.add("first");
      setTimeout(() => this._main.classList.remove("first"), 700);
    }
    if (focused) {
      [...this._main.querySelectorAll("[data-key]")].find((link) => link.dataset.key === focused)
        ?.focus({ preventScroll: true });
    }
    // A tap meant for what was there a moment ago must not hit what moved under the finger.
    if (before !== undefined && before !== this._main.querySelector(".tasks").offsetTop) {
      clearTimeout(this._settling);
      this._main.classList.add("settling");
      this._settling = setTimeout(() => this._main.classList.remove("settling"), SETTLE_MS);
    }
  }
}

if (!customElements.get("opus-start-panel")) {
  customElements.define("opus-start-panel", OpusStartPanel);
}
