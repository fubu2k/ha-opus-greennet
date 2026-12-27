/**
 * Page of the Opus GreenNet integration that tells which lamps, sockets and
 * blinds can still be switched while Home Assistant, or the gateway as well, is
 * down, with which button, and which automations are missing. It only shows, it never changes anything.
 *
 * Plain custom element without build step or external code. Everything that
 * comes from Home Assistant or the gateway is set as text, never as HTML.
 */

const COMMAND = "opus_greennet/without_ha/get";
const TITLE = "Opus GreenNet Bridge";
// After a restart Home Assistant answers before this integration is ready.
const RETRY_MS = 3000;
const RETRIES = 40;

const TEXTS = {
  en: {
    title: "What still works?",
    question: "What has failed?",
    modes: { ha: "Home Assistant is down", gateway: "The gateway is down too" },
    working: "These still work", stopped: "These stop working",
    runs: { wall: "Wall switches linked directly to a device", own: "Buttons on the device itself",
      app: "OPUS app and HomeKit, if they are connected to the gateway",
      home: "Automations, dashboards and voice control of Home Assistant" },
    loading: "Loading …", refresh: "Refresh", again: "Try again", back: "Who controls what", leave: "Back",
    failed: "This could not be loaded.",
    no_gateway: "No gateway is set up.",
    offline: "{name} is not connected yet, so its devices are missing here.",
    empty: "There are no lamps, sockets or blinds.",
    all_work: "All {all} devices can still be switched by hand",
    some_work: "{number} of {all} devices can still be switched by hand",
    all: "All", no_room: "Without room",
    channel: "{name}, channel {channel}",
    status: { works: "Goes on working", device: "Only at the device", app: "Only by app", partly: "Only partly", unsure: "Not certain",
      none: "Stops working" },
    effects: { on: "Only switching on is certain.", off: "Only switching off is certain.", up: "Only moving up is certain.",
      down: "Only moving down is certain.", automatic: "Only a sensor switches it for certain, no button." },
    none_text: "No wall switch is linked and the button on the device is turned off.",
    ways: { own: "Button on the device", switch: "Wall switch “{name}”", device: "Button on “{name}”",
      sensor: "“{name}”, by itself", other: "Linked device “{name}”", input: "Wired button, if one is connected to the device" },
    unnamed: "Wall switch {id}, without a name",
    unnamed_device: "unknown device {id}",
    rocker: "rocker {rocker}", all_rockers: "all rockers",
    central: { on: "all on", off: "all off", up: "all blinds up", down: "all blinds down" },
    pressed: "Last pressed on {date}", never: "No press seen yet",
    why: { unknown: "it may be an old gateway", deleted: "deleted on the gateway, it may still work",
      setting_unknown: "what it does is not known", locked: "reported as locked or not supported",
      channel_unknown: "which of the outputs it switches is not known" },
    automations: "These automations stop:",
    timer: "Goes off by itself after the set time.",
    blocked: "The blind is locked right now. Until it is unlocked, buttons may not move it.",
    links_unknown: "The gateway has not stored its links, so wall switches may be missing here.",
    idle: "These wall switches need Home Assistant",
    idle_text: "No device listens to them directly. What they do comes from Home Assistant.",
    idle_unsure: "The links of some devices are not known, so one of them may still work.",
    notes: "Good to know",
    note_list: [
      "This page only knows what is set up. Whether a button really works shows when you press it, so try the important ones once.",
      "“No press seen yet” can mean that no button is mounted there, or that it is hidden. Press it once and the date appears here.",
      "Automations that only name a room, a label or a script are not listed.",
    ],
    note_heating: "Heating zones are not listed. Whether they regulate on their own depends on their controller.",
  },
  de: {
    title: "Was geht dann noch?",
    question: "Was ist ausgefallen?",
    modes: { ha: "Home Assistant ist aus", gateway: "Gateway ist auch aus" },
    working: "Das geht weiter", stopped: "Das fällt aus",
    runs: { wall: "Wandtaster, die direkt verknüpft sind", own: "Tasten direkt am Gerät",
      app: "OPUS-App und HomeKit, wenn sie mit dem Gateway verbunden sind",
      home: "Automationen, Dashboards und Sprachsteuerung von Home Assistant" },
    loading: "Wird geladen …", refresh: "Aktualisieren", again: "Noch einmal versuchen", back: "Wer schaltet was", leave: "Zurück",
    failed: "Das ließ sich nicht laden.",
    no_gateway: "Es ist kein Gateway eingerichtet.",
    offline: "{name} ist noch nicht verbunden, darum fehlen seine Geräte hier.",
    empty: "Es gibt keine Lampen, Steckdosen oder Jalousien.",
    all_work: "Alle {all} Geräte lassen sich noch von Hand schalten",
    some_work: "{number} von {all} Geräten lassen sich noch von Hand schalten",
    all: "Alle", no_room: "Ohne Raum",
    channel: "{name}, Kanal {channel}",
    status: { works: "Geht weiter", device: "Nur am Gerät", app: "Nur per App", partly: "Geht nur zum Teil", unsure: "Nicht sicher",
      none: "Geht nicht mehr" },
    effects: { on: "Sicher ist nur das Einschalten.", off: "Sicher ist nur das Ausschalten.", up: "Sicher ist nur das Hochfahren.",
      down: "Sicher ist nur das Herunterfahren.", automatic: "Sicher schaltet es nur ein Sensor, keine Taste." },
    none_text: "Kein Wandtaster ist verknüpft, und die Taste am Gerät ist abgeschaltet.",
    ways: { own: "Taste am Gerät", switch: "Wandtaster „{name}“", device: "Taste an „{name}“",
      sensor: "„{name}“, von selbst", other: "Verknüpftes Gerät „{name}“", input: "Verdrahteter Taster, falls einer am Gerät angeschlossen ist" },
    unnamed: "Wandtaster {id}, ohne Namen",
    unnamed_device: "unbekanntes Gerät {id}",
    rocker: "Wippe {rocker}", all_rockers: "alle Wippen",
    central: { on: "alles einschalten", off: "alles ausschalten", up: "alle Jalousien hoch", down: "alle Jalousien runter" },
    pressed: "Zuletzt gedrückt am {date}", never: "Noch kein Druck gesehen",
    why: { unknown: "vielleicht ein altes Gateway", deleted: "am Gateway gelöscht, geht vielleicht trotzdem",
      setting_unknown: "was sie schaltet, ist nicht bekannt", locked: "als gesperrt oder nicht unterstützt gemeldet",
      channel_unknown: "welchen Ausgang er schaltet, ist nicht bekannt" },
    automations: "Diese Automationen fehlen dann:",
    timer: "Geht nach der eingestellten Zeit von selbst aus.",
    blocked: "Die Jalousie ist gerade blockiert. Bis zum Aufheben bewegt eine Taste sie vielleicht nicht.",
    links_unknown: "Das Gateway hat die Verknüpfungen nicht gespeichert. Hier können Taster fehlen.",
    idle: "Diese Taster brauchen Home Assistant",
    idle_text: "Kein Gerät hört direkt auf sie. Was sie schalten, kommt aus Home Assistant.",
    idle_unsure: "Bei manchen Geräten sind die Verknüpfungen nicht bekannt. Einer davon geht also vielleicht doch.",
    notes: "Gut zu wissen",
    note_list: [
      "Die Seite weiß nur, was eingetragen ist. Ob ein Taster wirklich geht, zeigt erst ein Druck darauf. Probiere die wichtigen einmal aus.",
      "„Noch kein Druck gesehen“ kann heißen, dass dort keine Taste montiert oder dass sie verdeckt ist. Drück sie einmal, dann steht hier das Datum.",
      "Automationen, die nur einen Raum, ein Label oder ein Skript nennen, stehen nicht dabei.",
    ],
    note_heating: "Heizzonen stehen nicht in der Liste. Ob sie allein weiter regeln, hängt von ihrem Regler ab.",
  },
};

const MODES = ["ha", "gateway"];
// What does not work comes first.
const STATUSES = ["none", "unsure", "partly", "app", "device", "works"];
// With a button in reach; whether the app is set up is not known.
const USABLE = ["works", "device"];
// Icon and text next to the colour, so it never stands alone.
const STATUS_ICONS = { works: "mdi:check-circle", device: "mdi:gesture-tap-button", app: "mdi:cellphone", partly: "mdi:circle-half-full",
  unsure: "mdi:help-circle", none: "mdi:close-circle" };
const KIND_ICONS = { light: "mdi:lightbulb", switch: "mdi:power", cover: "mdi:window-shutter" };
const WAY_ICONS = { own: "mdi:gesture-tap-button", switch: "mdi:light-switch", device: "mdi:gesture-tap-button",
  sensor: "mdi:motion-sensor", other: "mdi:link-variant", input: "mdi:cable-data" };
const RUN_ICONS = { wall: "mdi:light-switch", own: "mdi:gesture-tap-button", app: "mdi:cellphone", home: "mdi:robot" };

const STYLE = `
  :host { display: block; min-height: 100%; background: var(--primary-background-color);
    color: var(--primary-text-color); font-family: var(--ha-font-family-body, Roboto, sans-serif);
    --works: var(--success-color, #43a047); --limited: var(--warning-color, #ffa600);
    --unsure: var(--secondary-text-color, #727272); --none: var(--error-color, #db4437); }
  * { box-sizing: border-box; }
  h1, h2, h3, p, ul { margin: 0; }
  .bar { position: sticky; top: 0; z-index: 2; display: flex; align-items: center; gap: 4px;
    height: var(--header-height, 56px); padding: 0 12px; font-size: 20px;
    background: var(--app-header-background-color, var(--primary-color)); color: var(--app-header-text-color, #fff); }
  .bar .title { flex: 1; min-width: 0; padding-left: 4px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  button, select { font: inherit; color: inherit; cursor: pointer; }
  .icon { flex: none; display: grid; place-items: center; width: 44px; height: 44px; border: 0; border-radius: 50%;
    background: transparent; }
  main { max-width: 1120px; margin: 0 auto; padding: 20px 16px 48px; display: grid; gap: 18px;
    grid-template-columns: minmax(0, 1fr); }
  h1 { font-size: 22px; font-weight: 500; line-height: 1.3; }
  h2 { font-size: 17px; font-weight: 600; }
  h3 { font-size: 16px; font-weight: 500; }
  p, li { line-height: 1.5; overflow-wrap: anywhere; }
  .muted { color: var(--secondary-text-color); font-size: 14px; }
  .intro { display: grid; gap: 6px; }
  .back { justify-self: start; display: inline-flex; align-items: center; gap: 4px; min-height: 36px;
    color: var(--primary-color); text-decoration: none; }
  .card { background: var(--card-background-color); border: 1px solid var(--divider-color); border-radius: 20px;
    padding: 16px 18px; min-width: 0; }
  .sum { display: grid; gap: 12px; }
  .sum strong { font-size: 18px; font-weight: 600; }
  .share { display: flex; height: 12px; border-radius: 6px; overflow: hidden; gap: 2px; }
  .share i { background: var(--tone); min-width: 6px; }
  .works { --tone: var(--works); } .device, .app, .partly { --tone: var(--limited); }
  .unsure { --tone: var(--unsure); } .none { --tone: var(--none); }
  .chips { display: flex; flex-wrap: wrap; gap: 8px; }
  .chip { display: inline-flex; align-items: center; gap: 6px; min-height: 40px; padding: 0 14px; border-radius: 20px;
    border: 1px solid var(--divider-color); background: transparent; --mdc-icon-size: 18px; }
  .chip[aria-pressed=true] { border-color: var(--primary-color); font-weight: 600;
    background: color-mix(in srgb, var(--primary-color) 14%, transparent); }
  .chip ha-icon, .state ha-icon { color: var(--tone); }
  .modes { display: grid; grid-template-columns: 1fr 1fr; gap: 4px; padding: 4px; border-radius: 26px;
    border: 1px solid var(--divider-color); background: var(--card-background-color); }
  :host([calm]) *, :host([calm]) *::before, :host([calm]) *::after { transition: none !important; animation: none !important; scroll-behavior: auto !important; }
  /* The chosen answer is marked by a field that moves over to it. */
  .modes { position: relative; }
  .modes.slide button, .modes.slide button[aria-pressed=true] { position: relative; z-index: 1; background: none; transition: color .22s; }
  .modes.slide::before { content: ""; position: absolute; z-index: 0; top: 4px; bottom: 4px; left: 0; width: var(--field-width, 0);
    transform: translateX(var(--field-left, 0)); border-radius: 22px; background: var(--primary-color); }
  .modes.slide.moving::before { transition: transform .26s cubic-bezier(.4, 0, .2, 1), width .26s cubic-bezier(.4, 0, .2, 1); }
  .waiting { animation: breathe 1.6s ease-in-out infinite; }
  @keyframes breathe { 50% { opacity: .45; } }
  @media (prefers-reduced-motion: reduce) { .waiting { animation: none; } }
  @media (prefers-reduced-motion: reduce) { .modes.slide.moving::before, .modes.slide button { transition: none; } }
  .modes button { min-height: 44px; padding: 6px 12px; border: 0; border-radius: 22px; background: transparent; line-height: 1.25; }
  .modes button[aria-pressed=true] { background: var(--primary-color); color: var(--text-primary-color, #fff); font-weight: 600; }
  .runs { display: grid; gap: 14px 24px; grid-template-columns: repeat(auto-fit, minmax(min(280px, 100%), 1fr)); }
  .runs h3 { margin-bottom: 6px; }
  section { display: grid; gap: 10px; }
  .tiles { display: grid; gap: 12px; grid-template-columns: repeat(auto-fill, minmax(min(320px, 100%), 1fr)); }
  .tile { display: grid; gap: 10px; align-content: start; border-left: 5px solid var(--tone); }
  .head { display: flex; gap: 12px; align-items: center; }
  .head > ha-icon { flex: none; color: var(--secondary-text-color); }
  .head > div { min-width: 0; overflow-wrap: anywhere; }
  .state { display: flex; align-items: center; gap: 6px; font-size: 14px; font-weight: 600; --mdc-icon-size: 18px; }
  .ways { list-style: none; padding: 0; display: grid; gap: 6px; font-size: 14px; }
  .ways li { display: flex; gap: 8px; --mdc-icon-size: 20px; }
  .ways ha-icon { flex: none; color: var(--secondary-text-color); }
  .runs ha-icon { color: var(--tone); }
  .ways small { display: block; font-size: 13px; color: var(--secondary-text-color); }
  .auto { display: flex; gap: 8px; padding-top: 10px; border-top: 1px solid var(--divider-color); font-size: 14px;
    line-height: 1.5; --mdc-icon-size: 20px; overflow-wrap: anywhere; }
  .auto ha-icon { flex: none; color: var(--secondary-text-color); }
  .plain { padding-left: 20px; display: grid; gap: 6px; }
  .btn { justify-self: start; min-height: 44px; padding: 0 20px; border-radius: 22px; border: 0; font-weight: 500;
    background: var(--primary-color); color: var(--text-primary-color, #fff); }
  a:focus-visible, button:focus-visible { outline: 3px solid var(--primary-color); outline-offset: 2px; }
  @media (max-width: 600px) { main { padding: 14px 10px 40px; } .card { padding: 14px; border-radius: 18px; } }
  /* A finger needs 44 px; a mouse keeps the denser controls. */
  @media (pointer: coarse) { .back, .chip { min-height: 44px; border-radius: 22px; } }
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
const fill = (text, values) => text.replace(/\{(\w+)\}/g, (whole, key) => (key in values ? String(values[key]) : whole));

class OpusWithoutHa extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._gateways = null;
    this._failed = false;
    // The status to show, null for all.
    this._only = null;
    this._mode = "ha";
    // The latest reading; the answer to an older one has no say any more.
    this._latest = 0;
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (this._menu) this._menu.hass = hass;
    const language = hass.locale?.language || hass.language || "en";
    if (language !== this._language) {
      this._language = language;
      if (this._main) this._build();
    }
    if (first && this.isConnected) this._load();
  }

  set narrow(narrow) {
    this._narrow = narrow;
    if (this._menu) this._menu.narrow = narrow;
  }

  /** The address of the page and its tabs, from the frame. */
  set pages(pages) {
    const first = !this._pages;
    this._pages = pages;
    if (first && this._main) this._render();
  }

  connectedCallback() {
    if (!this._main) this._build();
    if (this._hass) this._load();
  }

  disconnectedCallback() {
    clearTimeout(this._retry);
    this._latest += 1;
  }

  get _texts() {
    return /^de\b/i.test(this._language || "") ? TEXTS.de : TEXTS.en;
  }

  _build() {
    const refresh = this._texts.refresh;
    this._menu = el("ha-menu-button");
    this._menu.hass = this._hass;
    this._menu.narrow = this._narrow;
    this._main = el("main");
    this.shadowRoot.replaceChildren(
      el("style", { textContent: STYLE }),
      el("div", { className: "bar" }, this._menu, el("div", { className: "title" }, TITLE),
        el("button", { className: "icon", type: "button", title: refresh, "aria-label": refresh, onclick: () => this._load() },
          icon("mdi:refresh"))),
      // The frame of the page puts its tabs here.
      el("slot", { name: "tabs" }),
      this._main,
    );
    this._render();
  }

  /** Ask Home Assistant for what it already knows; the gateway is not asked. */
  async _load(attempt = 0) {
    clearTimeout(this._retry);
    const reading = ++this._latest;
    const later = () => {
      if (attempt >= RETRIES) return false;
      this._retry = setTimeout(() => this._load(attempt + 1), RETRY_MS);
      return true;
    };
    try {
      const { gateways } = await this._hass.callWS({ type: COMMAND });
      if (reading !== this._latest) return;
      const same = !this._failed && JSON.stringify(gateways) === JSON.stringify(this._gateways);
      this._gateways = gateways;
      this._failed = false;
      if (gateways.some((gateway) => !gateway.loaded)) later();
      if (same) return;
    } catch (err) {
      window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
      if (reading !== this._latest || (err?.code === "unknown_command" && later())) return;
      this._failed = true;
    }
    this._render();
  }

  _render() {
    const texts = this._texts;
    const focused = this.shadowRoot.activeElement?.dataset.key;
    const parts = [this._intro()];
    if (this._failed) {
      parts.push(el("p", { role: "alert" }, texts.failed),
        el("button", { className: "btn", type: "button", onclick: () => this._load() }, texts.again));
    } else if (!this._gateways) {
      parts.push(el("p", { className: "muted waiting", role: "status" }, texts.loading));
    } else if (!this._gateways.length) {
      parts.push(el("p", {}, texts.no_gateway));
    } else {
      parts.push(...this._content());
    }
    this._main.replaceChildren(...parts);
    if (focused) this._main.querySelector(`[data-key="${focused}"]`)?.focus({ preventScroll: true });
    this._slideModes();
  }

  /** The field starts where it was in the buttons before and moves to the chosen one. */
  _slideModes() {
    const box = this._main.querySelector(".modes");
    const open = box?.querySelector("[aria-pressed=true]");
    if (!open || !open.offsetWidth) return;
    const at = [open.offsetLeft, open.offsetWidth];
    const [left, width] = this._modeAt || at;
    this._modeAt = at;
    box.style.setProperty("--field-left", `${left}px`);
    box.style.setProperty("--field-width", `${width}px`);
    box.classList.add("slide");
    const place = ([x, w]) => {
      box.style.setProperty("--field-left", `${x}px`);
      box.style.setProperty("--field-width", `${w}px`);
    };
    // A box that changes its width takes the field along, without a move.
    new ResizeObserver(() => {
      const now = [open.offsetLeft, open.offsetWidth];
      if (!now[1] || (now[0] === this._modeAt[0] && now[1] === this._modeAt[1])) return;
      this._modeAt = now;
      box.classList.remove("moving");
      place(now);
    }).observe(box);
    if (left === at[0] && width === at[1]) return;
    // The browser has to see the old place before the move starts.
    box.getBoundingClientRect();
    box.classList.add("moving");
    place(at);
  }

  _intro() {
    const plan = this._pages?.tabs.some((tab) => tab.path === "links") && `${this._pages.url}/links`;
    // Back to where the page was opened, which is not always the plan.
    const links = this._pages?.from || plan;
    return el("div", { className: "intro" },
      links && el("a", { className: "back", href: links, onclick: (event) => {
        if (event.button || event.metaKey || event.ctrlKey || event.shiftKey) return;
        event.preventDefault();
        window.history.pushState(null, "", links);
        window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
      } }, icon("mdi:chevron-left"), links === plan ? this._texts.back : this._texts.leave),
      el("h1", {}, this._texts.title));
  }

  /** What has failed, and what that means in general. */
  _choice() {
    const texts = this._texts;
    const working = this._mode === "ha" ? ["wall", "own", "app"] : ["wall", "own"];
    const list = (title, tone, keys) => el("div", { className: tone }, el("h3", {}, title), el("ul", { className: "ways" },
      ...keys.map((key) => el("li", {}, icon(RUN_ICONS[key]), texts.runs[key]))));
    return el("div", { className: "card sum" },
      el("h2", { id: "question" }, texts.question),
      el("div", { className: "modes", role: "group", "aria-labelledby": "question" }, ...MODES.map((mode) =>
        el("button", { type: "button", "data-key": mode, "aria-pressed": String(this._mode === mode),
          onclick: () => { this._mode = mode; this._render(); } }, texts.modes[mode]))),
      el("div", { className: "runs" }, list(texts.working, "works", working),
        list(texts.stopped, "none", Object.keys(RUN_ICONS).filter((key) => !working.includes(key)))));
  }

  _content() {
    const texts = this._texts;
    const loaded = this._gateways.filter((gateway) => gateway.loaded);
    const outputs = loaded.flatMap((gateway) => gateway.outputs
      // Without any button the app still reaches it, as long as the gateway runs.
      .map((output) => (this._mode === "ha" && output.status === "none" ? { ...output, status: "app" } : output)));
    const parts = this._gateways.filter((gateway) => !gateway.loaded)
      .map((gateway) => el("p", { className: "card" }, fill(texts.offline, { name: gateway.title })));
    // After a new reading the chosen status may be gone.
    if (!outputs.some(({ status }) => status === this._only)) this._only = null;
    if (outputs.length) parts.push(this._choice(), this._summary(outputs), ...this._rooms(outputs));
    else if (loaded.length) parts.push(el("p", {}, texts.empty));
    const idle = loaded.flatMap((gateway) => gateway.idle_switches);
    if (idle.length) {
      parts.push(el("section", {}, el("h2", {}, texts.idle), el("div", { className: "card intro" },
        el("p", { className: "muted" }, [texts.idle_text, loaded.some((gateway) => gateway.links_missing) && texts.idle_unsure]
          .filter(Boolean).join(" ")),
        el("ul", { className: "plain" }, ...idle.map(({ name, id, area }) => el("li", {}, [name || id, area].filter(Boolean).join(", ")))))));
    }
    if (loaded.length) {
      parts.push(el("section", {}, el("h2", {}, texts.notes), el("ul", { className: "plain muted" },
        ...texts.note_list.map((note) => el("li", {}, note)),
        loaded.some((gateway) => gateway.heating) && el("li", {}, texts.note_heating))));
    }
    return parts;
  }

  /** How many of all still work, and a filter for each status. */
  _summary(outputs) {
    const texts = this._texts;
    const count = (status) => outputs.filter((output) => output.status === status).length;
    const present = STATUSES.filter(count);
    const usable = outputs.filter(({ status }) => USABLE.includes(status)).length;
    const chip = (status, text) => el("button", { className: `chip ${status || ""}`, type: "button", "data-key": status || "all",
      "aria-pressed": String(this._only === status), onclick: () => { this._only = status; this._render(); } },
    status && icon(STATUS_ICONS[status]), text);
    return el("div", { className: "card sum" },
      el("strong", {}, fill(usable === outputs.length ? texts.all_work : texts.some_work, { number: usable, all: outputs.length })),
      el("div", { className: "share", "aria-hidden": "true" },
        ...[...present].reverse().map((status) => el("i", { className: status, style: `flex: ${count(status)}` }))),
      present.length > 1 && el("div", { className: "chips" }, chip(null, `${texts.all} (${outputs.length})`),
        ...present.map((status) => chip(status, `${texts.status[status]} (${count(status)})`))));
  }

  /** By room; within a room what does not work comes first. */
  _rooms(outputs) {
    const compare = (a, b) => a.localeCompare(b, this._language, { numeric: true, sensitivity: "base" });
    const rooms = Map.groupBy ? Map.groupBy(outputs, ({ area }) => area || "") : outputs.reduce((map, output) =>
      map.set(output.area || "", [...(map.get(output.area || "") || []), output]), new Map());
    return [...rooms].sort(([a], [b]) => !a - !b || compare(a, b)).map(([room, all]) => {
      const own = all.filter(({ status }) => !this._only || status === this._only)
        .sort((a, b) => STATUSES.indexOf(a.status) - STATUSES.indexOf(b.status) || compare(a.name, b.name));
      return own.length ? el("section", {}, el("h2", {}, room || this._texts.no_room),
        el("div", { className: "tiles" }, ...own.map((output) => this._tile(output)))) : null;
    }).filter(Boolean);
  }

  _tile(output) {
    const texts = this._texts;
    const { name, channel, kind, status, ways } = output;
    const notes = [...output.effects.map((effect) => texts.effects[effect]), ["none", "app"].includes(status) && texts.none_text,
      output.blocked && texts.blocked, output.links_unknown && texts.links_unknown,
      output.timer && texts.timer].filter(Boolean);
    return el("article", { className: `card tile ${status}` },
      el("div", { className: "head" }, icon(KIND_ICONS[kind]), el("div", {},
        el("h3", {}, channel === null ? name : fill(texts.channel, { name, channel })),
        el("div", { className: "state" }, icon(STATUS_ICONS[status]), texts.status[status]))),
      ways.length > 0 && el("ul", { className: "ways" }, ...[...ways].sort((a, b) => (a.kind === "own") - (b.kind === "own")).map((way) => this._way(way, output))),
      ...notes.map((note) => el("p", { className: "muted" }, note)),
      output.automations.length > 0 && el("div", { className: "auto" }, icon("mdi:robot-off"),
        el("span", {}, el("strong", {}, texts.automations), ` ${output.automations.join(", ")}`)));
  }

  /** "Wall switch “Hall”, rocker A", and below it what is not certain. */
  _way({ kind, sure, proof, pressed, rocker, source, effects, reason }, output) {
    const texts = this._texts;
    const name = source && (source.name || fill(texts.unnamed_device, { id: source.id }));
    const text = kind === "switch" && !source.name ? fill(texts.unnamed, { id: source.id }) : fill(texts.ways[kind], { name });
    const central = effects.map((effect) => texts.central[effect]).filter(Boolean);
    const details = [text, source?.area !== output.area && source?.area,
      rocker === "all" ? texts.all_rockers : rocker && fill(texts.rocker, { rocker }), ...central];
    const why = sure ? [] : [texts.why[reason], texts.why[source?.state]].filter(Boolean);
    if (pressed) {
      why.push(fill(texts.pressed, { date: new Date(pressed).toLocaleDateString(this._language, { dateStyle: "medium" }) }));
    } else if (!proof) {
      why.push(texts.never);
    }
    return el("li", {}, icon(WAY_ICONS[kind]), el("span", {}, details.filter(Boolean).join(", "),
      ...why.map((item) => el("small", {}, item))));
  }
}

if (!customElements.get("opus-without-ha")) {
  customElements.define("opus-without-ha", OpusWithoutHa);
}
