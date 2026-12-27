/**
 * Test a repeater: part of the page of the Opus GreenNet integration.
 *
 * Plain custom element without build step or external code. Everything that
 * comes from the gateway is set as text, never as HTML. What happens is decided
 * in trial.py and evaluation.py; this page only shows it and sends the taps.
 */

const COMMAND = "opus_greennet/repeater_trial";
const TITLE = "Opus GreenNet Bridge";
const RETRY_MS = 3000;

const TEXTS = {
  en: {
    heading: "Test a repeater",
    back: "Back",
    intro: "One device repeats for a while and then does not, in turns. In the end you see whether it was worth it.",
    failed: "The page lost its connection. It tries again by itself.",
    starting: "Home Assistant is still connecting to the gateway …",
    no_gateway: "No gateway is connected at the moment.",
    gateway: "Gateway",
    no_candidates: "No device of this gateway can be tested as a repeater. It takes a switch or dimmer actuator whose repeater mode is known.",
    no_watchable: "This gateway has no other actuator whose reception could be compared.",
    write_access: "Write access is off. Switch it on under Settings > Devices & services > Opus GreenNet Bridge > Configure > Write access to device settings.",
    unavailable: "The gateway cannot be reached at the moment.",
    who: "1. Which device should repeat?",
    who_hint: "Best is one about halfway between the gateway and the weak devices, which is received well itself. Blinds are not offered.",
    choose: "Please choose",
    mode: { off: "off", level_1: "Level 1", level_2: "Level 2" },
    now: "repeater now: {mode}",
    watch: "2. Which devices should it help?",
    watch_hint: "The weakest are ticked already. At most {most}.",
    watched: "{count} of at most {most} chosen",
    more: "Show all devices", fewer: "Show fewer",
    no_dbm: "strength unknown",
    how_long: "3. How long?",
    days: { 1: ["1 day", "A quick answer, but only about this one day"], 8: ["8 days", "Enough for a clear difference"], 12: ["12 days", "Also finds smaller differences"] },
    plan: "What happens",
    plan_switch: "The repeater of {name} is switched {times} times at most, between {level} and off. Other repeaters are not touched.",
    plan_ask: "Once an hour each chosen device is asked by radio for its state. Nothing is switched by that.",
    plan_back: "In the end the repeater is set back to “{mode}”. You decide then.",
    plan_leave: "Do not change any repeater until then, otherwise the trial ends early.",
    start: "Yes, start the trial",
    pick_first: "Choose a device and at least one that it should help.",
    running: "Day {day} of {days}",
    running_title: "The trial is running",
    today: { on: "The repeater of {name} is on today.", off: "The repeater of {name} is off today." },
    not_set: "The repeater has not confirmed the change yet. Home Assistant tries again every 10 minutes. Until then nothing is counted.",
    missing: "The gateway does not list {name} at the moment. As soon as it does, this goes on by itself. If the device is gone for good, end the trial.",
    waiting: "The repeater is switched in a moment.",
    waits: {
      later: "Paused at the moment: the gateway cannot be reached or is busy. It always pauses between 3:00 and 6:00. It goes on by itself.",
      stream: "The gateway does not pass on every answer at the moment. Until it does, nothing is counted.",
      write_access: "Write access was switched off, so the repeater cannot be switched. Switch it on under Settings > Devices & services > Opus GreenNet Bridge > Configure > Write access to device settings.",
    },
    ends: "Ends: {when}",
    last_asked: "Last asked: {when}",
    no_peek: "A result comes only in the end. Single days say little, because the reception changes by itself.",
    on: "On", off: "Off",
    asked: "requests: {count}",
    cancel: "End the trial early",
    cancel_confirm: "Really end it? The repeater is set back, and the days until now may be too few for a result.",
    cancel_yes: "Yes, end it", no: "No",
    restoring: ["The repeater is being set back", "It goes back to “{mode}”."],
    restore_failed: "{name} did not confirm the change. Home Assistant tries again every 10 minutes.",
    missing_back: "The gateway does not list {name} at the moment. As soon as it does, the repeater is set back.",
    restore: "Set back now", forget: "Leave it as it is",
    forget_confirm: "Really leave it? The repeater then stays as the trial has set it last.",
    outcomes: {
      cancelled: "You ended the trial early.",
      changed: "Somebody else changed the repeater of {name}, so the trial ended early. It stays as it was changed.",
      others_changed: "Another repeater was switched, so the trial ended early.",
    },
    verdicts: {
      helps: ["The repeater helps", "{name} is worth it as a repeater."],
      hurts: ["The repeater makes it worse", "{name} should not be a repeater."],
      mixed: ["It helps some devices and harms others", "See below which ones, and decide what matters more to you."],
      no_difference: ["The repeater makes no difference", "It can stay off. Each repeater adds radio traffic."],
      unclear: ["Not clear", "The days differ no more than they do by themselves. Test again with 12 days, or keep the mode from before."],
      too_little: ["Not enough data", "It takes at least 3 days with and 3 days without the repeater, on which the devices were asked."],
    },
    device_verdicts: { helps: "better", hurts: "worse", no_difference: "no difference", unclear: "not clear", too_little: "not enough data" },
    compare: "With and without the repeater",
    with: "On", without: "Off",
    answered: "Answered", strength: "Typical strength", repeated: "Through a repeater",
    of: "{part} of {all}",
    limits: "An answer counts if it arrived within 10 seconds. Through a repeater can also mean one of the others that are switched on: the gateway does not say which one.",
    keep_on: "Switch it on for good", keep_off: "Switch it off for good",
    back_now: "It is set to “{mode}” again, as before the trial.",
    not_back: "How it is set now is not known here. Before the trial it was “{mode}”. Choose how it should be:",
    chosen: "Set to “{mode}”.",
    dismiss: "Remove the result and test again",
    // What reads differently in a trial of one day.
    short: {
      plan_ask: "Every 10 minutes each chosen device is asked by radio for its state. Nothing is switched by that.",
      running: "Part {day} of {days}",
      today: { on: "The repeater of {name} is on now.", off: "The repeater of {name} is off now." },
      no_peek: "A result comes only in the end. Single parts say little, because the reception changes by itself.",
      cancel_confirm: "Really end it? The repeater is set back, and the time until now may be too short for a result.",
      unclear: "The parts of the day differ no more than they do by themselves. Test again with 12 days, or keep the mode from before.",
      too_little: "It takes at least 3 parts with and 3 parts without the repeater, on which the devices were asked.",
      limits: "This is the result of one day only. On another day the reception can be different.",
    },
    errors: {
      busy: "A trial is running already.",
      unavailable: "The gateway or the device cannot be reached at the moment.",
      stream: "This gateway does not pass on every answer of its devices, so a comparison is not possible.",
      watched: "Choose between 1 and 8 devices that the repeater should help.",
      disk: "Home Assistant cannot write to its disk, so nothing was started.",
      not_now: "That is not possible right now.",
      not_switched: "The device did not confirm the change. Please try again.",
      other: "That did not work. Please try again.",
    },
  },
  de: {
    heading: "Repeater testen",
    back: "Zurück",
    intro: "Ein Gerät gibt abwechselnd eine Zeit lang Funk weiter und dann wieder nicht. Am Ende siehst du, ob es etwas gebracht hat.",
    failed: "Die Verbindung ist weg. Die Seite versucht es von selbst wieder.",
    starting: "Home Assistant verbindet sich noch mit dem Gateway …",
    no_gateway: "Gerade ist kein Gateway verbunden.",
    gateway: "Gateway",
    no_candidates: "Bei diesem Gateway lässt sich kein Gerät als Repeater testen. Nötig ist ein Schalt- oder Dimmaktor, dessen Repeater-Modus bekannt ist.",
    no_watchable: "Dieses Gateway hat keinen anderen Aktor, dessen Empfang sich vergleichen ließe.",
    write_access: "Der Schreibzugriff ist aus. Schalte ihn ein unter Einstellungen > Geräte & Dienste > Opus GreenNet Bridge > Konfigurieren > Schreibzugriff auf Geräteeinstellungen.",
    unavailable: "Das Gateway ist gerade nicht erreichbar.",
    who: "1. Welches Gerät soll Repeater sein?",
    who_hint: "Am besten eines auf etwa halbem Weg zwischen dem Gateway und den schwachen Geräten, das selbst gut empfangen wird. Jalousien stehen nicht zur Wahl.",
    choose: "Bitte wählen",
    mode: { off: "Aus", level_1: "Level 1", level_2: "Level 2" },
    now: "Repeater jetzt: {mode}",
    watch: "2. Welchen Geräten soll er helfen?",
    watch_hint: "Die schwächsten sind schon angehakt. Höchstens {most}.",
    watched: "{count} von höchstens {most} gewählt",
    more: "Alle Geräte zeigen", fewer: "Weniger zeigen",
    no_dbm: "Stärke unbekannt",
    how_long: "3. Wie lange?",
    days: { 1: ["1 Tag", "Schnelle Antwort, aber nur für diesen einen Tag"], 8: ["8 Tage", "Reicht für einen deutlichen Unterschied"], 12: ["12 Tage", "Findet auch kleinere Unterschiede"] },
    plan: "Das passiert",
    plan_switch: "Der Repeater von {name} wird höchstens {times}-mal umgestellt, zwischen {level} und Aus. Andere Repeater bleiben unberührt.",
    plan_ask: "Einmal pro Stunde wird jedes gewählte Gerät per Funk nach seinem Zustand gefragt. Dabei wird nichts geschaltet.",
    plan_back: "Am Ende steht der Repeater wieder auf „{mode}“. Dann entscheidest du.",
    plan_leave: "Stell bis dahin keinen Repeater um, sonst endet der Test vorzeitig.",
    start: "Ja, Test starten",
    pick_first: "Wähle ein Gerät und mindestens eines, dem es helfen soll.",
    running: "Tag {day} von {days}",
    running_title: "Der Test läuft",
    today: { on: "Der Repeater von {name} ist heute an.", off: "Der Repeater von {name} ist heute aus." },
    not_set: "Der Repeater hat die Umstellung noch nicht bestätigt. Home Assistant versucht es alle 10 Minuten wieder. Bis dahin wird nichts gezählt.",
    missing: "Das Gateway führt {name} gerade nicht in seiner Liste. Sobald es wieder da ist, geht es von selbst weiter. Ist das Gerät endgültig weg, beende den Test.",
    waiting: "Der Repeater wird gleich umgestellt.",
    waits: {
      later: "Gerade ist Pause: Das Gateway ist nicht erreichbar oder beschäftigt. Zwischen 3 und 6 Uhr ist immer Pause. Es geht von selbst weiter.",
      stream: "Das Gateway gibt gerade nicht jede Antwort weiter. Solange wird nichts gezählt.",
      write_access: "Der Schreibzugriff wurde ausgeschaltet, deshalb lässt sich der Repeater nicht umstellen. Schalte ihn ein unter Einstellungen > Geräte & Dienste > Opus GreenNet Bridge > Konfigurieren > Schreibzugriff auf Geräteeinstellungen.",
    },
    ends: "Ende: {when}",
    last_asked: "Zuletzt gefragt: {when}",
    no_peek: "Ein Ergebnis gibt es erst am Ende. Einzelne Tage sagen wenig, weil der Empfang von selbst schwankt.",
    on: "An", off: "Aus",
    asked: "Abfragen: {count}",
    cancel: "Test vorzeitig beenden",
    cancel_confirm: "Wirklich beenden? Der Repeater wird zurückgestellt, und die Tage bis jetzt reichen vielleicht nicht für ein Ergebnis.",
    cancel_yes: "Ja, beenden", no: "Nein",
    restoring: ["Der Repeater wird zurückgestellt", "Er kommt wieder auf „{mode}“."],
    restore_failed: "{name} hat die Umstellung nicht bestätigt. Home Assistant versucht es alle 10 Minuten wieder.",
    missing_back: "Das Gateway führt {name} gerade nicht in seiner Liste. Sobald es wieder da ist, wird der Repeater zurückgestellt.",
    restore: "Jetzt zurückstellen", forget: "So lassen",
    forget_confirm: "Wirklich so lassen? Der Repeater bleibt dann, wie der Test ihn zuletzt gestellt hat.",
    outcomes: {
      cancelled: "Du hast den Test vorzeitig beendet.",
      changed: "Jemand anderes hat den Repeater von {name} umgestellt, deshalb endete der Test vorzeitig. Er bleibt so, wie er umgestellt wurde.",
      others_changed: "Ein anderer Repeater wurde umgestellt, deshalb endete der Test vorzeitig.",
    },
    verdicts: {
      helps: ["Der Repeater hilft", "{name} lohnt sich als Repeater."],
      hurts: ["Der Repeater macht es schlechter", "{name} sollte kein Repeater sein."],
      mixed: ["Er hilft manchen Geräten und schadet anderen", "Unten steht, welchen. Entscheide, was dir wichtiger ist."],
      no_difference: ["Der Repeater macht keinen Unterschied", "Er kann aus bleiben. Jeder Repeater macht zusätzlichen Funkverkehr."],
      unclear: ["Nicht eindeutig", "Die Tage unterscheiden sich nicht stärker, als sie es von selbst tun. Teste noch einmal mit 12 Tagen oder bleib bei der Einstellung von vorher."],
      too_little: ["Zu wenig Daten", "Es braucht mindestens 3 Tage mit und 3 Tage ohne Repeater, an denen die Geräte gefragt wurden."],
    },
    device_verdicts: { helps: "besser", hurts: "schlechter", no_difference: "kein Unterschied", unclear: "nicht eindeutig", too_little: "zu wenig Daten" },
    compare: "Mit und ohne Repeater",
    with: "An", without: "Aus",
    answered: "Geantwortet", strength: "Typische Stärke", repeated: "Über Repeater",
    of: "{part} von {all}",
    limits: "Eine Antwort zählt, wenn sie innerhalb von 10 Sekunden ankam. Über Repeater kann auch einer der anderen eingeschalteten gewesen sein: Welcher es war, sagt das Gateway nicht.",
    keep_on: "Dauerhaft einschalten", keep_off: "Dauerhaft ausschalten",
    back_now: "Er steht wieder auf „{mode}“, wie vor dem Test.",
    not_back: "Wie er jetzt steht, ist hier nicht bekannt. Vor dem Test stand er auf „{mode}“. Wähle, wie er stehen soll:",
    chosen: "Auf „{mode}“ gestellt.",
    dismiss: "Ergebnis entfernen und neu testen",
    // Was bei einem Test von einem Tag anders heißt.
    short: {
      plan_ask: "Alle 10 Minuten wird jedes gewählte Gerät per Funk nach seinem Zustand gefragt. Dabei wird nichts geschaltet.",
      running: "Abschnitt {day} von {days}",
      today: { on: "Der Repeater von {name} ist gerade an.", off: "Der Repeater von {name} ist gerade aus." },
      no_peek: "Ein Ergebnis gibt es erst am Ende. Einzelne Abschnitte sagen wenig, weil der Empfang von selbst schwankt.",
      cancel_confirm: "Wirklich beenden? Der Repeater wird zurückgestellt, und die Zeit bis jetzt reicht vielleicht nicht für ein Ergebnis.",
      unclear: "Die Abschnitte unterscheiden sich nicht stärker, als sie es von selbst tun. Teste noch einmal mit 12 Tagen oder bleib bei der Einstellung von vorher.",
      too_little: "Es braucht mindestens 3 Abschnitte mit und 3 ohne Repeater, in denen die Geräte gefragt wurden.",
      limits: "Das Ergebnis gilt nur für diesen einen Tag. An einem anderen Tag kann der Empfang anders sein.",
    },
    errors: {
      busy: "Es läuft schon ein Test.",
      unavailable: "Das Gateway oder das Gerät ist gerade nicht erreichbar.",
      stream: "Dieses Gateway gibt nicht jede Antwort seiner Geräte weiter. Damit ist kein Vergleich möglich.",
      watched: "Wähle zwischen 1 und 8 Geräte, denen der Repeater helfen soll.",
      disk: "Home Assistant kann nicht auf seinen Speicher schreiben, deshalb wurde nichts gestartet.",
      not_now: "Das geht gerade nicht.",
      not_switched: "Das Gerät hat die Umstellung nicht bestätigt. Bitte versuch es noch einmal.",
      other: "Das hat nicht geklappt. Bitte versuch es noch einmal.",
    },
  },
};

const VERDICTS = {
  helps: ["good", "mdi:check-circle"], hurts: ["bad", "mdi:alert-circle"], mixed: ["warn", "mdi:scale-balance"],
  no_difference: ["info", "mdi:equal"], unclear: ["warn", "mdi:help-circle"], too_little: ["warn", "mdi:timer-sand"],
};
// How many devices are shown before the rest is asked for.
const SHOWN_FIRST = 8;

const STYLE = `
  /* Animations can be switched off on the start page. */
  :host([calm]) *, :host([calm]) *::before, :host([calm]) *::after { transition: none !important; animation: none !important; scroll-behavior: auto !important; }
  :host { display: block; min-height: 100vh; background: var(--primary-background-color);
    color: var(--primary-text-color); font-family: var(--ha-font-family-body, Roboto, sans-serif);
    --good: var(--success-color, #43a047); --warn: var(--warning-color, #ffa600);
    --bad: var(--error-color, #db4437); --info: var(--primary-color);
    --tint: color-mix(in srgb, var(--primary-color) 12%, transparent); }
  * { box-sizing: border-box; }
  .bar { position: sticky; top: 0; z-index: 2; display: flex; align-items: center; gap: 4px;
    height: var(--header-height, 56px); padding: 0 12px; font-size: 20px;
    background: var(--app-header-background-color, var(--primary-color)); color: var(--app-header-text-color, #fff); }
  .bar .title { flex: 1; min-width: 0; padding-left: 4px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  main { max-width: 760px; margin: 0 auto; padding: 24px 16px 48px; display: grid; gap: 16px;
    grid-template-columns: minmax(0, 1fr); }
  h1, h2, h3, p, ul, ol, fieldset { margin: 0; padding: 0; list-style: none; border: 0; min-width: 0; }
  h1 { font-size: 24px; font-weight: 500; line-height: 1.3; }
  .back { justify-self: start; align-self: start; display: inline-flex; align-items: center; gap: 4px; min-height: 40px;
    margin: -8px 0 -4px -6px; padding: 0 10px 0 4px; border-radius: 20px; color: var(--primary-color); text-decoration: none; font-weight: 500; }
  h2, legend { font-size: 18px; font-weight: 500; line-height: 1.3; padding: 0; }
  p, li { line-height: 1.5; overflow-wrap: anywhere; }
  ha-icon { flex: none; }
  .muted { color: var(--secondary-text-color); font-size: 14px; }
  .card { background: var(--card-background-color); border: 1px solid var(--divider-color); border-radius: 16px; padding: 20px; }
  .stack { display: grid; gap: 14px; grid-template-columns: minmax(0, 1fr); }
  .tight { display: grid; gap: 2px; min-width: 0; }
  .waiting { animation: breathe 1.6s ease-in-out infinite; }
  @keyframes breathe { 50% { opacity: .45; } }
  .headline { display: flex; align-items: center; gap: 16px; }
  /* The repeater under test sends on while it is switched on today. */
  .relay { position: relative; flex: none; display: grid; place-items: center; width: 44px; height: 44px; margin: 8px; border-radius: 50%;
    background: var(--tint); color: var(--secondary-text-color); }
  .relay.on { background: var(--primary-color); color: var(--text-primary-color, #fff); }
  .relay span { position: absolute; inset: 0; border: 2px solid var(--primary-color); border-radius: 50%; opacity: 0;
    animation: relays 2.7s ease-out infinite; animation-delay: var(--late); }
  @keyframes relays { from { transform: scale(1); opacity: .8; } to { transform: scale(1.7); opacity: 0; } }
  @media (prefers-reduced-motion: reduce) { .waiting, .relay span { animation: none; } }
  .row { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; }
  button, select { font: inherit; color: inherit; }
  button { cursor: pointer; min-height: 48px; padding: 0 24px; border: 0; border-radius: 24px; font-weight: 500; background: var(--tint); }
  button:disabled { opacity: .5; cursor: default; }
  button:focus-visible, select:focus-visible, input:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
  button.primary { background: var(--primary-color); color: var(--text-primary-color, #fff); }
  button.plain { background: transparent; color: var(--secondary-text-color); padding: 0 12px; justify-self: start; }
  select { width: 100%; min-height: 48px; padding: 0 12px; border-radius: 12px; border: 1px solid var(--divider-color);
    background: var(--primary-background-color); }
  .choices { display: grid; gap: 8px; }
  .choices.two { grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); }
  .choice { display: flex; gap: 12px; align-items: center; min-height: 48px; padding: 10px 14px; border-radius: 12px;
    border: 1px solid var(--divider-color); cursor: pointer; }
  .choice:has(input:checked) { border-color: var(--primary-color); background: var(--tint); }
  .choice:has(input:disabled) { opacity: .55; cursor: default; }
  .choice input { flex: none; width: 20px; height: 20px; margin: 0; accent-color: var(--primary-color); }
  .choice .tight { flex: 1; overflow-wrap: anywhere; }
  .checks { display: grid; gap: 12px; }
  .checks li { display: flex; gap: 12px; align-items: flex-start; }
  .checks ha-icon { color: var(--primary-color); }
  .days { display: grid; grid-template-columns: repeat(auto-fill, minmax(76px, 1fr)); gap: 8px; }
  .day { display: grid; gap: 2px; justify-items: center; padding: 10px 4px; border-radius: 12px; font-size: 13px; text-align: center;
    border: 2px solid transparent; background: color-mix(in srgb, var(--primary-text-color) 6%, transparent);
    color: var(--secondary-text-color); --mdc-icon-size: 22px; }
  .day.on { background: var(--tint); }
  .day.on ha-icon { color: var(--primary-color); }
  .day.now { border-color: var(--primary-color); color: var(--primary-text-color); font-weight: 500; }
  .day.later { opacity: .75; }
  .note { display: flex; gap: 12px; padding: 14px 16px; border-radius: 6px 14px 14px 6px; line-height: 1.5;
    border-left: 5px solid var(--tone); background: color-mix(in srgb, var(--tone) 10%, var(--card-background-color)); }
  .note > ha-icon { color: var(--tone); }
  .note > div { min-width: 0; display: grid; gap: 6px; overflow-wrap: anywhere; flex: 1; }
  .good { --tone: var(--good); } .warn { --tone: var(--warn); } .bad { --tone: var(--bad); } .info { --tone: var(--info); }
  .verdict strong { font-size: 20px; font-weight: 500; }
  .verdict > ha-icon { --mdc-icon-size: 32px; }
  .device { padding: 14px 16px; border-radius: 14px; border: 1px solid var(--divider-color); }
  .device .head { display: flex; flex-wrap: wrap; gap: 4px 12px; align-items: center; justify-content: space-between; margin-bottom: 8px; }
  .chip { display: inline-flex; align-items: center; gap: 6px; padding: 2px 10px; border-radius: 12px; font-size: 14px; font-weight: 500;
    --mdc-icon-size: 18px; background: color-mix(in srgb, var(--tone) 16%, transparent); }
  .chip ha-icon { color: var(--tone); }
  table { width: 100%; border-collapse: collapse; font-variant-numeric: tabular-nums; }
  .share { display: flex; flex-wrap: wrap; gap: 0 8px; align-items: baseline; }
  th, td { text-align: left; font-weight: 400; padding: 6px 8px 6px 0; border-top: 1px solid var(--divider-color); }
  thead td { border-top: 0; }
  thead th { border-top: 0; color: var(--secondary-text-color); font-size: 14px; }
  tbody th { color: var(--secondary-text-color); font-size: 14px; }
  @media (max-width: 480px) { main { padding: 16px 12px 40px; } .card { padding: 16px; } .row button.primary { width: 100%; } }
  /* A finger needs 44 px; a mouse keeps the denser controls. */
  @media (pointer: coarse) { .back { min-height: 44px; border-radius: 22px; } }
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

const icon = (name) => el("ha-icon", { icon: name, "aria-hidden": "true" });

/** The way back to where the task was opened; the frame hands over `pages`. */
function backLink(pages, text) {
  const href = pages?.from || pages?.url;
  if (!href) return null;
  return el("a", { className: "back", href, onclick: (event) => {
    if (event.button || event.metaKey || event.ctrlKey || event.shiftKey) return;
    event.preventDefault();
    window.history.pushState(null, "", href);
    window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
  } }, el("ha-icon", { icon: "mdi:chevron-left", "aria-hidden": "true" }), text);
}
const TONES = { good: "mdi:check-circle", warn: "mdi:alert", bad: "mdi:alert-circle", info: "mdi:information" };
const note = (tone, ...children) => el("div", { className: `note ${tone}` }, icon(TONES[tone]), el("div", {}, ...children));

class OpusRepeaterTrialPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._state = null;
    this._error = null;
    this._lost = false;
    this._sending = false;
    // What is chosen before the start; the ticks are null until the user changes one.
    this._entry = null;
    this._device = "";
    this._ticked = null;
    this._days = 8;
    this._all = false;
    // The question that waits for a yes: "cancel" or "forget".
    this._sure = null;
    this._connecting = 0;
    this._onReady = () => this._subscribe();
    this._onLost = () => {
      this._connecting += 1;
      this._unsubscribe = null;
      this._lost = true;
      this._render();
    };
  }

  set hass(hass) {
    this._hass = hass;
    if (this._menu) this._menu.hass = hass;
    const language = hass.locale?.language || hass.language || "";
    if (this._language !== language) {
      this._language = language;
      this._texts = /^de\b/i.test(language) ? TEXTS.de : TEXTS.en;
      this._build();
    }
    this._connect();
  }

  set narrow(narrow) {
    this._narrow = narrow;
    if (this._menu) this._menu.narrow = narrow;
  }

  connectedCallback() {
    this._connect();
  }

  disconnectedCallback() {
    clearTimeout(this._retry);
    this._connecting += 1;
    this._connection?.removeEventListener("ready", this._onReady);
    this._connection?.removeEventListener("disconnected", this._onLost);
    this._connection = null;
    this._unsubscribe?.();
    this._unsubscribe = null;
  }

  _connect() {
    if (!this._hass || !this.isConnected || this._connection === this._hass.connection) return;
    this._connection?.removeEventListener("ready", this._onReady);
    this._connection?.removeEventListener("disconnected", this._onLost);
    this._connection = this._hass.connection;
    this._connection.addEventListener("ready", this._onReady);
    this._connection.addEventListener("disconnected", this._onLost);
    this._subscribe();
  }

  /**
   * Follow the trial. Home Assistant would subscribe again only once after a
   * restart, and at that moment the command does not exist yet: do it here.
   */
  async _subscribe() {
    clearTimeout(this._retry);
    const attempt = ++this._connecting;
    try {
      const unsubscribe = await this._connection.subscribeMessage((state) => {
        if (attempt !== this._connecting) return;
        this._lost = false;
        if (this._state?.trial?.state !== state.trial?.state) this._error = this._sure = null;
        this._state = state;
        this._render();
      }, { type: `${COMMAND}/subscribe` }, { resubscribe: false });
      if (attempt !== this._connecting) {
        Promise.resolve(unsubscribe()).catch(() => {});
        return;
      }
      this._unsubscribe = unsubscribe;
      this._lost = false;
    } catch (err) {
      window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
      if (attempt !== this._connecting) return;
      // While Home Assistant starts, the command does not exist yet.
      this._state = null;
      this._lost = err?.code !== "unknown_command";
      this._retry = setTimeout(() => this._subscribe(), RETRY_MS);
    }
    this._render();
  }

  async _send(command, fields) {
    if (this._sending) return;
    this._sending = true;
    this._error = null;
    this._render();
    try {
      await this._hass.connection.sendMessagePromise({ type: `${COMMAND}/${command}`, ...fields });
      this._sure = null;
    } catch (err) {
      window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
      const texts = this._texts;
      this._error = err?.code === "write_access" ? texts.write_access : texts.errors[err?.code] || texts.errors.other;
    }
    this._sending = false;
    this._render();
  }

  _fill(text, values) {
    return text.replace(/\{(\w+)\}/g, (whole, key) => (key in values ? String(values[key]) : whole));
  }

  _mode(mode) {
    return this._texts.mode[mode] || mode;
  }

  _when(value, options = { dateStyle: "medium", timeStyle: "short" }) {
    const { time_format: format, time_zone: zone } = this._hass.locale || {};
    const all = { ...options };
    if (all.timeStyle && format === "12") all.hourCycle = "h12";
    if (all.timeStyle && format === "24") all.hourCycle = "h23";
    if (zone === "server") all.timeZone = this._hass.config.time_zone;
    return new Date(value).toLocaleString(this._texts === TEXTS.de ? this._language : "en", all);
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

  _button(text, action, className = "", key = text) {
    const button = el("button", { type: "button", className, onclick: action, disabled: this._sending }, text);
    button.dataset.key = key;
    return button;
  }

  _render() {
    if (!this._main) return;
    const texts = this._texts;
    // A question takes the place of its button, and the other way round.
    const focused = this.shadowRoot.activeElement?.dataset?.key || this._focusKey;
    const parts = [backLink(this.pages, texts.back),
      el("div", { className: "tight" }, el("h1", {}, texts.heading), el("p", { className: "muted" }, texts.intro))].filter(Boolean);
    if (this._lost) parts.push(note("bad", el("p", { role: "alert" }, texts.failed)));
    if (this._error) parts.push(note("bad", el("p", { role: "alert" }, this._error)));
    if (this._state) {
      const { trial } = this._state;
      if (!trial) parts.push(...this._choose());
      else if (trial.state === "done") parts.push(...this._result(trial));
      else parts.push(...this._running(trial));
    } else if (!this._lost) {
      parts.push(el("p", { className: "muted waiting", role: "status" }, texts.starting));
    }
    this._main.replaceChildren(...parts);
    if (focused) {
      const target = [...this._main.querySelectorAll("[data-key]")].find((node) => node.dataset.key === focused && !node.disabled);
      target?.focus();
      // While something is sent the buttons are off: keep the place until then.
      this._focusKey = this._sending && !target ? focused : null;
    }
  }

  // -- before the start -----------------------------------------------------------

  _choose() {
    const texts = this._texts;
    const { gateways, starting } = this._state;
    if (!gateways.length) return [el("p", { className: "card", role: "status" }, starting ? texts.starting : texts.no_gateway)];
    const gateway = gateways.find(({ entry_id: id }) => id === this._entry) || gateways[0];
    const parts = [];
    if (gateways.length > 1) {
      parts.push(el("label", { className: "card stack" }, el("h2", {}, texts.gateway), this._select("gateway",
        gateways.map(({ entry_id: id, title }) => [id, title]), gateway.entry_id, (id) => {
          this._entry = id;
          this._device = "";
          this._ticked = null;
        })));
    }
    if (!gateway.available) return [...parts, note("warn", el("p", {}, texts.unavailable))];
    if (!gateway.write_access) return [...parts, note("warn", el("p", {}, texts.write_access))];
    if (!gateway.candidates.length) return [...parts, el("p", { className: "card" }, texts.no_candidates)];
    const device = gateway.candidates.find(({ device_id: id }) => id === this._device);
    const watchable = gateway.watchable.filter(({ device_id: id }) => id !== device?.device_id);
    if (!watchable.length) return [...parts, el("p", { className: "card" }, texts.no_watchable)];
    const known = new Set(watchable.map(({ device_id: id }) => id));
    const ticked = (this._ticked || gateway.proposed).filter((id) => known.has(id));
    return [...parts, this._who(gateway, device), this._watch(watchable, ticked), this._howLong(),
      this._plan(gateway, device, ticked)];
  }

  _select(key, options, value, take) {
    const select = el("select", { onchange: () => { take(select.value); this._render(); } },
      ...options.map(([id, text]) => el("option", { value: id }, text)));
    select.value = value;
    select.dataset.key = key;
    return select;
  }

  _where({ room, dbm }) {
    return [room, dbm === null ? this._texts.no_dbm : `${dbm} dBm`].filter(Boolean).join(" · ");
  }

  _who(gateway, device) {
    const texts = this._texts;
    const select = this._select("device", [["", texts.choose], ...gateway.candidates.map((item) => [item.device_id,
      `${item.name} (${this._where(item)})`])], device?.device_id || "", (id) => { this._device = id; });
    select.setAttribute("aria-label", texts.who);
    return el("section", { className: "card stack" }, el("h2", {}, texts.who), el("p", { className: "muted" }, texts.who_hint), select,
      device && el("p", { className: "muted" }, this._fill(texts.now, { mode: this._mode(device.mode) })));
  }

  _watch(watchable, ticked) {
    const texts = this._texts;
    const most = this._state.most_watched;
    const full = ticked.length >= most;
    const shown = this._all ? watchable
      : watchable.filter(({ device_id: id }, index) => index < SHOWN_FIRST || ticked.includes(id));
    const rows = shown.map((item) => {
      const checked = ticked.includes(item.device_id);
      const box = el("input", { type: "checkbox", checked, disabled: full && !checked, onchange: () => {
        this._ticked = checked ? ticked.filter((id) => id !== item.device_id) : [...ticked, item.device_id];
        this._render();
      } });
      box.dataset.key = `watch ${item.device_id}`;
      return el("label", { className: "choice" }, box,
        el("span", { className: "tight" }, el("span", {}, item.name), el("span", { className: "muted" }, this._where(item))));
    });
    return el("fieldset", { className: "card stack" }, el("h2", {}, texts.watch),
      el("p", { className: "muted" }, this._fill(texts.watch_hint, { most })),
      el("div", { className: "choices" }, ...rows),
      el("p", { className: "muted", role: "status" }, this._fill(texts.watched, { count: ticked.length, most })),
      watchable.length > SHOWN_FIRST && this._button(this._all ? texts.fewer : texts.more, () => {
        this._all = !this._all;
        this._render();
      }, "plain", "all"));
  }

  _howLong() {
    const texts = this._texts;
    return el("fieldset", { className: "card stack" }, el("h2", {}, texts.how_long),
      el("div", { className: "choices two" }, ...this._state.days.map((days) => {
        const radio = el("input", { type: "radio", name: "days", checked: days === this._days,
          onchange: () => { this._days = days; this._render(); } });
        radio.dataset.key = `days ${days}`;
        const [title, text] = texts.days[days];
        return el("label", { className: "choice" }, radio,
          el("span", { className: "tight" }, el("span", {}, title), el("span", { className: "muted" }, text)));
      })));
  }

  _plan(gateway, device, ticked) {
    const texts = this._texts;
    const ready = device && ticked.length;
    const check = (name, text) => el("li", {}, icon(name), el("span", {}, text));
    const start = this._button(texts.start, () => this._send("start", { entry_id: gateway.entry_id, device_id: device.device_id,
      watched: ticked, days: this._days }), "primary", "start");
    start.disabled = !ready || this._sending;
    return el("section", { className: "card stack" }, el("h2", {}, texts.plan),
      ready ? el("ul", { className: "checks" },
        check("mdi:access-point-network", this._fill(texts.plan_switch, { name: device.name,
          // At each change and in the end, counted from ORDER in trial.py.
          times: { 1: 9, 8: 6, 12: 10 }[this._days], level: this._mode(device.mode === "off" ? "level_1" : device.mode) })),
        check("mdi:message-question-outline", this._days === 1 ? texts.short.plan_ask : texts.plan_ask),
        check("mdi:backup-restore", this._fill(texts.plan_back, { mode: this._mode(device.mode) })),
        check("mdi:hand-back-left-off-outline", texts.plan_leave))
        : el("p", { className: "muted" }, texts.pick_first),
      el("div", { className: "row" }, start));
  }

  // -- while it runs --------------------------------------------------------------

  _running(trial) {
    const texts = this._texts;
    const { name, day, plan } = trial;
    if (trial.state === "restoring") {
      const [title, text] = texts.restoring;
      return [el("section", { className: "card stack" },
        el("h2", { role: "status" }, title), el("p", {}, this._fill(text, { mode: this._mode(trial.original) })),
        (trial.missing || trial.waits || trial.problem) && note("warn", el("p", {},
          this._fill(trial.missing ? texts.missing_back : texts.waits[trial.waits] || texts.restore_failed, { name }))),
        // Also without a problem: a gateway that is away for good would block every new trial.
        this._question("forget", texts.forget_confirm, texts.forget,
          [this._button(texts.restore, () => this._send("step", { step: "restore" }), "primary", "restore")]))];
    }
    const words = trial.short ? { ...texts, ...texts.short } : texts;
    const today = plan[Math.min(day, plan.length - 1)];
    const sends = Boolean(today.on && trial.set && !trial.missing);
    const wave = (ms) => { const node = el("span"); node.style.setProperty("--late", `${ms - (Date.now() % 2700)}ms`); return node; };
    return [el("section", { className: "card stack" },
      el("div", { className: "headline" },
        el("div", { className: `relay${sends ? " on" : ""}`, "aria-hidden": "true" }, ...(sends ? [0, -900, -1800].map(wave) : []), icon("mdi:access-point-network")),
        el("div", { className: "tight" }, el("h2", {}, texts.running_title),
          el("p", { className: "muted" }, this._fill(words.running, { day: Math.min(day + 1, plan.length), days: plan.length })))),
      trial.missing ? note("warn", el("p", { role: "status" }, this._fill(texts.missing, { name })))
        : trial.set ? el("p", { role: "status" }, this._fill(words.today[today.on ? "on" : "off"], { name }))
        : trial.waits ? null
        : trial.problem ? note("warn", el("p", { role: "status" }, texts.not_set)) : el("p", { role: "status" }, texts.waiting),
      !trial.missing && trial.waits && note(trial.waits === "later" ? "info" : "warn", el("p", { role: "status" }, texts.waits[trial.waits])),
      this._calendar(trial),
      el("p", { className: "muted" }, [this._fill(texts.ends, { when: this._when(plan.at(-1).to) }),
        trial.asked_at && this._fill(texts.last_asked, { when: this._when(trial.asked_at) })].filter(Boolean).join(" · ")),
      note("info", el("p", {}, words.no_peek)),
      this._question("cancel", words.cancel_confirm, texts.cancel))];
  }

  _calendar({ plan, day, state, short }) {
    const texts = this._texts;
    return el("ol", { className: "days" }, ...plan.map((item, index) => {
      const place = state === "done" ? "" : index === day ? " now" : index > day ? " later" : "";
      const node = el("li", { className: `day${item.on ? " on" : ""}${place}` },
        el("span", {}, this._when(item.from, short ? { timeStyle: "short" } : { day: "numeric", month: "numeric" })),
        icon(item.on ? "mdi:access-point" : "mdi:access-point-off"), el("span", {}, item.on ? texts.on : texts.off));
      node.title = this._fill(texts.asked, { count: item.asked });
      if (place === " now") node.setAttribute("aria-current", "step");
      return node;
    }));
  }

  /** A button that asks once more before it does something. */
  _question(step, question, text, before = []) {
    const texts = this._texts;
    const ask = (sure) => { this._sure = sure; this._focusKey = sure ? `${step}-no` : step; this._render(); };
    if (this._sure !== step) return el("div", { className: "row" }, ...before, this._button(text, () => ask(step), "plain", step));
    return el("div", { className: "stack" }, el("p", { role: "alert" }, question), el("div", { className: "row" },
      this._button(step === "cancel" ? texts.cancel_yes : text, () => this._send("step", { step }), "", `${step}-yes`),
      this._button(texts.no, () => ask(null), "plain", `${step}-no`)));
  }

  // -- the result -----------------------------------------------------------------

  _result(trial) {
    const texts = this._texts;
    const { name, outcome, verdict } = trial;
    const [tone, sign] = VERDICTS[verdict];
    const [title, long] = texts.verdicts[verdict];
    const text = (trial.short && texts.short[verdict]) || long;
    const why = texts.outcomes[outcome];
    const mode = trial.chosen || trial.original;
    // Changed by somebody else or left as it was: what it is set to is not known here.
    const known = trial.chosen || trial.restored;
    const choose = (on, primary) => this._button(on ? texts.keep_on : texts.keep_off,
      () => this._send("step", { step: on ? "keep_on" : "keep_off" }), primary ? "primary" : "", on ? "keep-on" : "keep-off");
    const better = ["helps", "mixed"].includes(verdict);
    // Only a clear result recommends something.
    const clear = ["helps", "hurts", "no_difference"].includes(verdict);
    return [
      why && note("info", el("p", {}, this._fill(why, { name }))),
      el("div", { className: `note verdict ${tone}` }, icon(sign),
        el("div", {}, el("strong", { role: "status" }, title), el("p", {}, this._fill(text, { name })))),
      el("section", { className: "card stack" }, el("h2", {}, name),
        el("p", {}, this._fill(trial.chosen ? texts.chosen : known ? texts.back_now : texts.not_back, { mode: this._mode(mode) })),
        el("div", { className: "row" },
          ...[better, !better].filter((on) => !known || (mode !== "off") !== on).map((on) => choose(on, clear && on === better)))),
      el("section", { className: "card stack" }, el("h2", {}, texts.compare),
        ...trial.devices.map((device) => this._device_result(device)),
        trial.short && el("p", {}, texts.short.limits),
        el("p", { className: "muted" }, texts.limits), this._calendar(trial)),
      this._button(texts.dismiss, () => this._send("step", { step: "dismiss" }), "plain", "dismiss"),
    ].filter(Boolean);
  }

  _device_result({ name, verdict, on, off }) {
    const texts = this._texts;
    const [tone, sign] = VERDICTS[verdict];
    const share = (part, all) => (all ? el("span", { className: "share" }, `${Math.round((100 * part) / all)} %`,
      el("span", { className: "muted" }, this._fill(texts.of, { part, all }))) : "–");
    const row = (label, value) => el("tr", {}, el("th", { scope: "row" }, label), el("td", {}, value(on)), el("td", {}, value(off)));
    return el("div", { className: "device" },
      el("div", { className: "head" }, el("strong", {}, name),
        el("span", { className: `chip ${tone}` }, icon(sign), texts.device_verdicts[verdict])),
      el("table", {},
        el("thead", {}, el("tr", {}, el("td"), el("th", { scope: "col" }, texts.with), el("th", { scope: "col" }, texts.without))),
        el("tbody", {},
          row(texts.answered, (side) => share(side.answered, side.asked)),
          row(texts.strength, ({ dbm }) => (dbm === null ? "–" : `${dbm} dBm`)),
          row(texts.repeated, (side) => share(side.repeated, side.answered)))));
  }
}

if (!customElements.get("opus-repeater-trial-panel")) {
  customElements.define("opus-repeater-trial-panel", OpusRepeaterTrialPanel);
}
