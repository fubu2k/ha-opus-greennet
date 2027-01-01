/**
 * The reception of the last days: one device with its chart, or all devices of
 * the gateways with those first that a repeater may help.
 *
 * Plain custom element without build step or external code. It only draws what
 * the Devices tab hands over. Names are set as text, never as HTML.
 */

const FEWEST_COLUMNS = 7;
// On a small screen only the newest days have room.
const NARROW_COLUMNS = 14;
// From hardly received to right beside the gateway.
const WEAKEST = -100;
const STRONGEST = -40;
const LINES = [-50, -70, -90];
const DAY_MS = 86400000;

/** Texts by language; advice is [in short, what the last days say]. */
export const TEXTS = {
  en: {
    title: "Reception over the last days",
    summary: {
      many: "A repeater may be worth it for {count} devices.", one: "A repeater may be worth it for one device.",
      none: "No device needs another repeater at the moment.", waiting: "Still collecting. The first hints come after three days.",
    },
    intro: "Home Assistant counts the telegrams that arrive anyway. Nothing extra is sent for it.",
    repeaters: "Switched on as repeater: {names}.",
    missing: "Not connected at the moment, so its last days are missing here: {names}.",
    no_repeaters: "No device is known to be switched on as repeater.",
    unknown_way: "Which repeater passed a telegram on, the gateway does not say.",
    all: "Show all {count} devices", fewer: "Show fewer",
    no_room: "No room yet",
    advice: {
      weak: ["A repeater may be worth it",
        "Over the last 7 days this device mostly arrived directly with only {direct_dbm} dBm. That is weak, so a command can get lost now and then. A repeater hardly helped it, if at all."],
      repeater_weak: ["A repeater closer to the gateway may be worth it",
        "This device is passed on by a repeater, but even so it mostly arrives with only {repeater_dbm} dBm. That repeater is probably far away from the gateway itself."],
      varies: ["Reception varies",
        "On {weak_days} of {days} days the direct reception was weak, otherwise it was enough. Keep an eye on it. If it happens more often, a repeater can help."],
      repeater_helps: ["A repeater helps",
        "{repeated} of {telegrams} telegrams of the last 7 days came through a repeater, mostly with {repeater_dbm} dBm. Leave it switched on."],
      good: ["No repeater needed", "Over the last 7 days this device mostly arrived directly with {direct_dbm} dBm. There is nothing to do."],
      too_little: ["Not enough data yet",
        "Counted over the last 7 days: telegrams {telegrams}, days {days}. A hint needs at least 5 telegrams on 3 days. Devices that rarely send take longer."],
    },
    suggestion: {
      same_room: "Worth a try: {names} in the same room. The gateway hears it well and its repeater is switched off.",
      halfway: "Worth a try: a mains powered device about halfway to the gateway that is received well itself.",
      how: "Set “Repeater mode” to “Level 1” there and compare here after a few days.",
      trial: "Test a repeater",
      careful: "This is a suggestion, not a measurement. Prefer few repeaters, as each one adds radio traffic.",
    },
    or: " or ",
    direct: "Direct", repeater: "Through a repeater",
    marks: "Mark: typical value of the day. Line: weakest to strongest.",
    weak_area: "weak",
    chart: "Reception per day. Use the arrow keys to go through the days.",
    empty: "No telegram was counted yet.",
    nothing: "no telegram counted",
    value: "{way} {median} dBm ({weakest} to {strongest}, telegrams: {count})",
    table: "Show as a table", day: "Day",
  },
  de: {
    title: "Empfang der letzten Tage",
    summary: {
      many: "Bei {count} Geräten kann sich ein Repeater lohnen.", one: "Bei einem Gerät kann sich ein Repeater lohnen.",
      none: "Kein Gerät braucht gerade einen weiteren Repeater.", waiting: "Sammelt noch. Die ersten Hinweise kommen nach drei Tagen.",
    },
    intro: "Home Assistant zählt die Telegramme mit, die ohnehin ankommen. Dafür wird nichts zusätzlich gefunkt.",
    repeaters: "Als Repeater eingeschaltet: {names}.",
    missing: "Gerade nicht verbunden, deshalb fehlen hier die letzten Tage: {names}.",
    no_repeaters: "Es ist kein Gerät bekannt, das als Repeater eingeschaltet ist.",
    unknown_way: "Welcher Repeater ein Telegramm weitergegeben hat, sagt das Gateway nicht.",
    all: "Alle {count} Geräte zeigen", fewer: "Weniger zeigen",
    no_room: "Noch ohne Raum",
    advice: {
      weak: ["Ein Repeater kann sich lohnen",
        "In den letzten 7 Tagen kam dieses Gerät direkt meist nur mit {direct_dbm} dBm an. Das ist schwach, ab und zu kann ein Befehl verloren gehen. Ein Repeater hat ihm kaum oder gar nicht geholfen."],
      repeater_weak: ["Ein Repeater näher am Gateway kann sich lohnen",
        "Ein Repeater gibt dieses Gerät weiter, aber auch so kommt es meist nur mit {repeater_dbm} dBm an. Vermutlich ist dieser Repeater selbst weit vom Gateway entfernt."],
      varies: ["Empfang schwankt",
        "An {weak_days} von {days} Tagen war der direkte Empfang schwach, sonst hat er gereicht. Behalte es im Auge. Kommt das öfter vor, kann ein Repeater helfen."],
      repeater_helps: ["Ein Repeater hilft",
        "{repeated} von {telegrams} Telegrammen der letzten 7 Tage kamen über einen Repeater, meist mit {repeater_dbm} dBm. Lass ihn eingeschaltet."],
      good: ["Kein Repeater nötig", "In den letzten 7 Tagen kam dieses Gerät direkt meist mit {direct_dbm} dBm an. Du musst nichts tun."],
      too_little: ["Noch zu wenig Daten",
        "Gezählt in den letzten 7 Tagen: Telegramme {telegrams}, Tage {days}. Für einen Hinweis braucht es mindestens 5 Telegramme an 3 Tagen. Bei Geräten, die selten senden, dauert das länger."],
    },
    suggestion: {
      same_room: "Einen Versuch wert: {names} im selben Raum. Das Gateway hört es gut, und sein Repeater ist ausgeschaltet.",
      halfway: "Einen Versuch wert: ein Gerät mit festem Stromanschluss auf etwa halbem Weg zum Gateway, das selbst gut empfangen wird.",
      how: "Stelle dort „Repeater-Modus“ auf „Level 1“ und vergleiche hier nach ein paar Tagen.",
      trial: "Repeater testen",
      careful: "Das ist eine Empfehlung, keine Messung. Schalte lieber wenige Repeater ein, denn jeder macht zusätzlichen Funkverkehr.",
    },
    or: " oder ",
    direct: "Direkt", repeater: "Über Repeater",
    marks: "Punkt: typischer Wert des Tages. Strich: schwächster bis stärkster.",
    weak_area: "schwach",
    chart: "Empfang je Tag. Mit den Pfeiltasten gehst du durch die Tage.",
    empty: "Noch kein Telegramm gezählt.",
    nothing: "kein Telegramm gezählt",
    value: "{way} {median} dBm ({weakest} bis {strongest}, Telegramme: {count})",
    table: "Als Tabelle zeigen", day: "Tag",
  },
};

/** What needs a look comes first; the rest is shown on request. */
const ADVICE = {
  weak: "mdi:access-point-plus", repeater_weak: "mdi:access-point-plus", varies: "mdi:chart-line-variant",
  repeater_helps: "mdi:access-point-network", good: "mdi:check-circle", too_little: "mdi:timer-sand",
};
const ORDER = Object.keys(ADVICE);
const WANTS_REPEATER = ["weak", "repeater_weak"];
const SHOWN_FIRST = [...WANTS_REPEATER, "varies", "repeater_helps"];

const STYLE = `
  /* Animations can be switched off on the start page. */
  :host([calm]) *, :host([calm]) *::before, :host([calm]) *::after { transition: none !important; animation: none !important; scroll-behavior: auto !important; }
  :host { display: block; --direct: #257de0; --repeater: #f47230;
    --surface: var(--card-background-color, #fff); --quiet: var(--secondary-text-color);
    --soft: color-mix(in srgb, var(--primary-text-color) 6%, transparent); }
  :host([dark]) { --direct: #338ced; --repeater: #e76624; }
  * { box-sizing: border-box; }
  [hidden] { display: none !important; }
  p, ul { margin: 0; }
  p a { color: var(--primary-color); }
  p { line-height: 1.5; overflow-wrap: anywhere; }
  ha-icon { --mdc-icon-size: 22px; flex: none; }
  summary { cursor: pointer; }
  summary:focus-visible, button:focus-visible, .plot:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
  .muted { color: var(--quiet); font-size: 14px; }
  .box { display: grid; gap: 12px; grid-template-columns: minmax(0, 1fr); container-type: inline-size; }
  .card { background: var(--surface); border: 1px solid var(--divider-color); border-radius: var(--opus-card-radius, 20px); }
  .fold > summary { display: flex; align-items: center; gap: 14px; padding: 14px 16px; list-style: none; border-radius: 16px; }
  .fold > summary::-webkit-details-marker { display: none; }
  .fold > summary > span { flex: 1; min-width: 0; display: grid; gap: 2px; overflow-wrap: anywhere; }
  .fold > summary > .arrow { color: var(--quiet); transition: transform .15s; }
  .fold[open] > summary > .arrow { transform: rotate(180deg); }
  .fold > .box { padding: 0 16px 16px; }
  strong { font-weight: 500; }
  ul { list-style: none; padding: 0; display: grid; gap: 8px; grid-template-columns: minmax(0, 1fr); }
  li .fold { border-radius: 14px; background: var(--soft); }
  li .fold > summary { padding: 10px 14px; }
  .weak, .repeater_weak { color: var(--warning-color, #ffa600); }
  .varies, .too_little { color: var(--quiet); }
  .repeater_helps, .good { color: var(--success-color, #43a047); }
  button { font: inherit; color: inherit; cursor: pointer; min-height: var(--opus-control-height, 44px); padding: 0 16px; border-radius: 20px;
    border: 1px solid var(--divider-color); background: transparent; justify-self: start; }
  .legend { display: flex; flex-wrap: wrap; gap: 4px 18px; font-size: 14px; }
  .legend span { display: inline-flex; align-items: center; gap: 8px; }
  .dot { width: 10px; height: 10px; border-radius: 50%; background: var(--direct); }
  .dot.repeater { border-radius: 2px; background: var(--repeater); transform: rotate(45deg) scale(.9); }
  .chart { display: grid; grid-template-columns: 34px minmax(0, 1fr); font-size: 12px; color: var(--quiet);
    font-variant-numeric: tabular-nums; }
  .axis { position: relative; }
  .axis span { position: absolute; right: 6px; transform: translateY(50%); }
  .plot { position: relative; height: 180px; display: flex; border-radius: 8px; touch-action: pan-y; }
  .plot > .line { position: absolute; left: 0; right: 0; height: 1px; background: var(--divider-color); }
  .plot > .low { position: absolute; left: 0; right: 0; bottom: 0; background: var(--soft);
    border-top: 1px dashed var(--quiet); }
  .plot > .low span { position: absolute; left: 6px; bottom: 4px; }
  .column { position: relative; flex: 1; min-width: 0; border-radius: 6px; }
  .column.chosen { background: color-mix(in srgb, var(--primary-text-color) 9%, transparent); }
  .way { position: absolute; inset: 0; left: 34%; width: 0; color: var(--direct); }
  .way.repeater { left: 66%; color: var(--repeater); }
  .way.only { left: 50%; }
  .way i { position: absolute; left: -1px; width: 2px; border-radius: 1px; background: currentColor; opacity: .55; }
  .way .dot { position: absolute; left: -5px; margin-bottom: -5px; box-shadow: 0 0 0 2px var(--surface); }
  .days { grid-column: 2; display: flex; height: 20px; }
  .days span { flex: 1; min-width: 0; display: flex; justify-content: center; white-space: nowrap; padding-top: 4px; }
  .readout { min-height: 48px; font-size: 14px; }
  table { color: inherit; border-collapse: collapse; font-size: 14px; font-variant-numeric: tabular-nums; width: 100%; }
  th, td { text-align: left; font-weight: 400; padding: 6px 8px 6px 0; border-top: 1px solid var(--divider-color); vertical-align: top; }
  thead th { color: var(--quiet); border-top: 0; }
  @container (max-width: 520px) { .old { display: none !important; } }
  /* A finger needs 44 px; a mouse keeps the denser controls. */
  @media (pointer: coarse) { button { min-height: 44px; border-radius: 22px; } }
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

const icon = (name, className = "") => el("ha-icon", { icon: name, className, "aria-hidden": "true" });
const height = (dbm) => Math.max(0, Math.min(100, ((dbm - WEAKEST) * 100) / (STRONGEST - WEAKEST)));
// Noon, so that no change of the clocks moves it to another day.
const noon = (date) => new Date(`${date}T12:00:00Z`);

class OpusReceptionDays extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    // What is unfolded stays so when newer values are drawn.
    this._open = new Set();
    this._all = new Set();
  }

  /**
   * ``gateways`` and ``missing`` as the command sends them; with ``device`` (gateway, device)
   * only that one is shown. ``trial`` makes a link to the page that tests a repeater.
   */
  show({ gateways, missing = [], device = null, trial = null, german, language, dark }) {
    this._texts = german ? TEXTS.de : TEXTS.en;
    this._language = language;
    this._gateways = gateways;
    this._missing = missing;
    this._device = device;
    this._trial = trial;
    this.toggleAttribute("dark", Boolean(dark));
    this._render();
  }

  _render() {
    const { _device: device, _gateways: gateways } = this;
    const absent = () => el("p", { className: "muted", role: "status" },
      this._fill(this._texts.missing, { names: this._missing.join(", ") }));
    let content;
    if (device) {
      const gateway = gateways.find(({ entry_id: id }) => id === device.entry_id);
      const found = gateway?.devices.find(({ device_id: id }) => id === device.device_id);
      content = [found ? el("div", { className: "box" }, ...this._history(gateway, found))
        : !gateway && this._missing.length ? absent() : el("p", {}, this._texts.empty)];
    } else {
      content = gateways.map((gateway) => this._overview(gateway));
      if (this._missing.length) content.push(absent());
    }
    this.shadowRoot.replaceChildren(el("style", { textContent: STYLE }), el("div", { className: "box" }, ...content));
  }

  _fill(text, values) {
    return text.replace(/\{(\w+)\}/g, (whole, key) => {
      const value = values[key];
      if (value === undefined) return whole;
      if (value === null) return "?";
      return typeof value === "number" ? value.toLocaleString(this._language) : value;
    });
  }

  _date(date, options) {
    return noon(date).toLocaleDateString(this._language, { timeZone: "UTC", ...options });
  }

  /** A part that can be unfolded; its content is drawn when it is opened. */
  _fold(key, className, head, content) {
    const box = el("div", { className: "box" });
    const node = el("details", { className: `fold ${className}`, open: this._open.has(key) },
      el("summary", {}, ...head, icon("mdi:chevron-down", "arrow")), box);
    const draw = () => { if (!box.childNodes.length) box.append(...content()); };
    if (node.open) draw();
    node.addEventListener("toggle", () => {
      if (node.open) { this._open.add(key); draw(); } else this._open.delete(key);
    });
    return node;
  }

  // -- all devices ----------------------------------------------------------------

  _overview(gateway) {
    const texts = this._texts;
    const { devices } = gateway;
    const count = devices.filter(({ advice }) => WANTS_REPEATER.includes(advice)).length;
    const waiting = devices.every(({ advice }) => advice === "too_little");
    const summary = count > 1 ? "many" : count ? "one" : waiting ? "waiting" : "none";
    const head = this._gateways.length > 1 ? `${texts.title} · ${gateway.title}` : texts.title;
    return this._fold(gateway.entry_id, "card", [icon("mdi:chart-timeline-variant"),
      el("span", {}, el("strong", {}, head), el("span", { className: "muted" }, this._fill(texts.summary[summary], { count })))],
    () => this._list(gateway));
  }

  _list(gateway) {
    const texts = this._texts;
    const sorted = [...gateway.devices].sort((a, b) => ORDER.indexOf(a.advice) - ORDER.indexOf(b.advice)
      || (a.values.direct_dbm ?? 0) - (b.values.direct_dbm ?? 0) || a.name.localeCompare(b.name, this._language));
    const first = sorted.filter(({ advice }) => SHOWN_FIRST.includes(advice));
    const list = el("ul");
    const more = el("button", { type: "button", onclick: () => {
      if (this._all.has(gateway.entry_id)) this._all.delete(gateway.entry_id);
      else this._all.add(gateway.entry_id);
      draw();
    } });
    const draw = () => {
      const all = this._all.has(gateway.entry_id);
      more.textContent = all ? texts.fewer : this._fill(texts.all, { count: sorted.length });
      list.replaceChildren(...(all ? sorted : first).map((device) => el("li", {}, this._row(gateway, device))));
    };
    draw();
    more.hidden = first.length === sorted.length;
    const { repeaters } = gateway;
    return [
      el("p", { className: "muted" }, texts.intro),
      list, more,
      el("p", { className: "muted" }, repeaters.length ? this._fill(texts.repeaters, { names: repeaters.join(", ") })
        : texts.no_repeaters, " ", texts.unknown_way),
    ];
  }

  _row(gateway, device) {
    const texts = this._texts;
    return this._fold(`${gateway.entry_id}|${device.device_id}`, "", [icon(ADVICE[device.advice], device.advice),
      el("span", {}, el("strong", {}, device.name),
        el("span", { className: "muted" }, `${device.room || texts.no_room} · ${texts.advice[device.advice][0]}`))],
    () => this._history(gateway, device, false));
  }

  // -- one device -----------------------------------------------------------------

  _history(gateway, device, named = true) {
    const texts = this._texts;
    const [short, long] = texts.advice[device.advice];
    const suggestion = texts.suggestion;
    const { candidates } = device;
    return [
      el("p", {}, named ? el("strong", {}, `${short}. `) : null, this._fill(long, device.values)),
      WANTS_REPEATER.includes(device.advice) ? el("p", {},
        candidates.length ? this._fill(suggestion.same_room, { names: candidates.join(texts.or) }) : suggestion.halfway,
        " ", ...(this._trial && device.testable ? [this._trial(suggestion.trial), "."] : [suggestion.how]), " ",
        el("span", { className: "muted" }, suggestion.careful)) : null,
      ...(device.days.length ? this._chart(gateway, device) : [el("p", { className: "muted" }, texts.empty)]),
    ].filter(Boolean);
  }

  /** Every day from the first counted one until today; days without a telegram stay empty. */
  _calendar(gateway, device) {
    const today = noon(gateway.today).getTime();
    const counted = new Map(device.days.map((day) => [day.date, day]));
    const first = Math.round((today - noon(device.days[0].date).getTime()) / DAY_MS) + 1;
    const length = Math.max(first, FEWEST_COLUMNS);
    return Array.from({ length }, (_, index) => {
      const date = new Date(today - (length - 1 - index) * DAY_MS).toISOString().slice(0, 10);
      return counted.get(date) || { date, direct: null, repeater: null };
    });
  }

  _chart(gateway, device) {
    const texts = this._texts;
    const days = this._calendar(gateway, device);
    const both = device.days.some((day) => day.direct) && device.days.some((day) => day.repeater);
    const old = (index) => (days.length - index > NARROW_COLUMNS ? " old" : "");
    const way = (name, readings) => {
      if (!readings) return null;
      const [low, high] = [height(readings.weakest), height(readings.strongest)];
      return el("span", { className: `way ${name}${both ? "" : " only"}` },
        el("i", { style: `bottom: ${low}%; height: ${high - low}%` }),
        el("span", { className: `dot ${name}`, style: `bottom: ${height(readings.median)}%` }));
    };
    const columns = days.map((day, index) => el("div", { className: `column${old(index)}` },
      way("direct", day.direct), way("repeater", day.repeater)));
    const readout = el("p", { className: "readout", role: "status" });
    let chosen = days.length - 1;
    const choose = (index) => {
      columns[chosen].classList.remove("chosen");
      chosen = index;
      columns[chosen].classList.add("chosen");
      const date = this._date(days[chosen].date, { weekday: "short", day: "numeric", month: "long" });
      readout.replaceChildren(el("strong", {}, date), ": ", this._values(days[chosen]).join("; ") || texts.nothing);
    };
    const low = height(device.weak_dbm);
    const plot = el("div", { className: "plot", tabIndex: 0, role: "group", "aria-label": texts.chart,
      onkeydown: (event) => {
        const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
        if (!step) return;
        event.preventDefault();
        const next = chosen + step;
        // On a small screen the older days are not there.
        if (columns[next]?.offsetParent) choose(next);
      } },
    ...LINES.map((dbm) => el("div", { className: "line", style: `bottom: ${height(dbm)}%` })),
    el("div", { className: "low", style: `height: ${low}%` }, el("span", {}, texts.weak_area)),
    ...columns);
    columns.forEach((column, index) => {
      column.addEventListener("pointerenter", () => choose(index));
      column.addEventListener("click", () => choose(index));
    });
    // The newest day that has something to tell.
    choose(days.findLastIndex((day) => day.direct || day.repeater));
    const legend = ["direct", "repeater"].filter((name) => device.days.some((day) => day[name]))
      .map((name) => el("span", {}, el("i", { className: `dot ${name}` }), texts[name]));
    return [
      el("div", { className: "legend" }, ...legend, el("span", { className: "muted" }, texts.marks)),
      el("div", { className: "chart" },
        el("div", { className: "axis", "aria-hidden": "true" },
          ...LINES.map((dbm) => el("span", { style: `bottom: ${height(dbm)}%` }, String(dbm)))),
        plot,
        el("div", { className: "days", "aria-hidden": "true" }, ...days.map((day, index) => el("span",
          { className: old(index).trim() }, (days.length - 1 - index) % (days.length > 10 ? 5 : 2) ? ""
            : this._date(day.date, { day: "numeric", month: "numeric" }))))),
      readout,
      this._table(device),
    ];
  }

  _values(day) {
    const texts = this._texts;
    return ["direct", "repeater"].filter((name) => day[name])
      .map((name) => this._fill(texts.value, { way: texts[name], ...day[name] }));
  }

  _table(device) {
    const texts = this._texts;
    const cell = (readings) => el("td", {}, readings
      ? `${readings.median} dBm (${readings.weakest} … ${readings.strongest}, ${readings.count}×)` : "–");
    return el("details", {}, el("summary", { className: "muted" }, texts.table),
      el("table", {},
        el("thead", {}, el("tr", {}, ...[texts.day, texts.direct, texts.repeater].map((name) => el("th", { scope: "col" }, name)))),
        el("tbody", {}, ...[...device.days].reverse().map((day) => el("tr", {},
          el("th", { scope: "row" }, this._date(day.date, { day: "numeric", month: "numeric" })),
          cell(day.direct), cell(day.repeater))))));
  }
}

if (!customElements.get("opus-reception-days")) {
  customElements.define("opus-reception-days", OpusReceptionDays);
}
