/**
 * Support package tab of the page of the Opus GreenNet integration: the user says
 * what it is about, looks at the report and prints it or saves it as a PDF. For
 * developers there is the same content as a JSON file.
 *
 * Plain custom element without build step or external code. Everything that
 * comes from Home Assistant or the gateway is set as text, never as HTML. The
 * page sends the report to nobody and keeps nothing.
 */

const COMMAND = "opus_greennet/support_package";
const CHECK = "opus_greennet/system_check";
// Answers without asking the gateway: the devices Home Assistant knows.
const KNOWN = `${CHECK}/reception`;
const TITLE = "Opus GreenNet Bridge";
// The same as in report.py.
const MOST_AFFECTED = 5;
const LONGEST_PROBLEM = 2000;
const LONGEST_CONTACT = 200;
const RETRIES = 40;
const RETRY_MS = 3000;

const TEXTS = {
  en: {
    title: "Support package",
    intro: "A report for the support of Jäger Direkt or your electrician: an overview in front, technical details for the developers of the gateway behind it. It is sent to nobody. You look at it and pass it on yourself.",
    gateway: "Gateway",
    problem: "What is it about?",
    problem_hint: "For example: “Since Monday the blind in the study only reacts to every second command.” Do not write a password here.",
    since: "Since when? (optional)",
    since_hint: "Also what changed before that, for example an update, a new device or a move of the gateway.",
    by_hand: "Does it work with the wall switch or directly at the device? (optional)",
    by_hand_hint: "This tells support whether the radio link, the gateway or the device itself is the cause.",
    by_hand_options: { "": "Please choose", yes: "Yes", sometimes: "Sometimes", no: "No", untested: "Not tried" },
    tried: "What have you tried already? (optional)",
    tried_hint: "For example: restarted the gateway, switched off the fuse, learned the device in again.",
    contact: "Contact for questions (optional)",
    contact_hint: "Name, phone or customer number. It is not kept.",
    affected: "Which devices are affected? (optional)",
    affected_hint: "For up to 5 devices settings, links and radio log are added. The radio log shows when they were switched.",
    search: "Search for a device or room",
    chosen: "{number} of 5 chosen",
    no_match: "No device matches.",
    reading: "Reading the devices …",
    no_devices: "The devices could not be read. You can still make the package, it then says so.",
    known_devices: "The gateway does not answer. These are the devices Home Assistant knows.",
    no_gateway: "The gateways could not be read. Check whether a gateway is set up in Home Assistant.",
    again: "Try again",
    make: "Make support package",
    making: "Making …",
    failed: "The package could not be made. Please try again.",
    back: "Change details",
    leave: "Back",
    ready: "Your support package",
    look: "Please look through it before you pass it on. It holds names and rooms of your devices, but no passwords, keys or security codes.",
    print: "Print or save as PDF",
    data: "Data for developers (JSON)",
    how: "The PDF is enough for support. Attach the JSON file as well if it goes to the developers of the gateway. If printing does nothing, open this page in the browser of a computer.",
  },
  de: {
    title: "Supportpaket",
    intro: "Ein Bericht für den Support von Jäger Direkt oder deinen Elektriker: vorn eine Übersicht, dahinter technische Details für die Entwickler des Gateways. Er wird nirgendwohin geschickt. Du siehst ihn dir an und gibst ihn selbst weiter.",
    gateway: "Gateway",
    problem: "Worum geht es?",
    problem_hint: "Zum Beispiel: „Seit Montag reagiert die Jalousie im Arbeitszimmer nur auf jeden zweiten Befehl.“ Schreib hier kein Passwort hinein.",
    since: "Seit wann? (freiwillig)",
    since_hint: "Auch, was sich davor geändert hat, zum Beispiel ein Update, ein neues Gerät oder ein neuer Platz fürs Gateway.",
    by_hand: "Geht es am Taster oder direkt am Gerät? (freiwillig)",
    by_hand_hint: "Daran erkennt der Support, ob es am Funk, am Gateway oder am Gerät selbst liegt.",
    by_hand_options: { "": "Bitte wählen", yes: "Ja", sometimes: "Manchmal", no: "Nein", untested: "Nicht ausprobiert" },
    tried: "Was hast du schon versucht? (freiwillig)",
    tried_hint: "Zum Beispiel: Gateway neu gestartet, Sicherung kurz ausgeschaltet, Gerät neu angelernt.",
    contact: "Kontakt für Rückfragen (freiwillig)",
    contact_hint: "Name, Telefon oder Kundennummer. Das wird nicht gespeichert.",
    affected: "Welche Geräte sind betroffen? (freiwillig)",
    affected_hint: "Für bis zu 5 Geräte kommen Einstellungen, Verknüpfungen und Funkverlauf dazu. Der Funkverlauf zeigt, wann sie geschaltet wurden.",
    search: "Gerät oder Raum suchen",
    chosen: "{number} von 5 ausgewählt",
    no_match: "Kein Gerät passt dazu.",
    reading: "Lese die Geräte …",
    no_devices: "Die Geräte ließen sich nicht lesen. Das Paket kannst du trotzdem erstellen, dann steht das darin.",
    known_devices: "Das Gateway antwortet nicht. Das sind die Geräte, die Home Assistant kennt.",
    no_gateway: "Die Gateways ließen sich nicht lesen. Prüfe, ob in Home Assistant ein Gateway eingerichtet ist.",
    again: "Noch einmal versuchen",
    make: "Supportpaket erstellen",
    making: "Wird erstellt …",
    failed: "Das Paket ließ sich nicht erstellen. Bitte versuche es noch einmal.",
    back: "Angaben ändern",
    leave: "Zurück",
    ready: "Dein Supportpaket",
    look: "Bitte sieh es durch, bevor du es weitergibst. Es enthält Namen und Räume deiner Geräte, aber keine Passwörter, Schlüssel oder Sicherheitscodes.",
    print: "Drucken oder als PDF speichern",
    data: "Daten für Entwickler (JSON)",
    how: "Für den Support reicht das PDF. Geht es an die Entwickler des Gateways, häng die JSON-Datei mit an. Passiert beim Drucken nichts, öffne diese Seite im Browser eines Computers.",
  },
};

const STYLE = `
  /* Animations can be switched off on the start page. */
  :host([calm]) *, :host([calm]) *::before, :host([calm]) *::after { transition: none !important; animation: none !important; scroll-behavior: auto !important; }
  :host { display: block; min-height: 100%; background: var(--primary-background-color);
    color: var(--primary-text-color); font-family: var(--ha-font-family-body, Roboto, sans-serif); }
  * { box-sizing: border-box; }
  .bar { position: sticky; top: 0; z-index: 2; display: flex; align-items: center; gap: 4px;
    height: var(--header-height, 56px); padding: 0 12px; font-size: 20px;
    background: var(--app-header-background-color, var(--primary-color));
    color: var(--app-header-text-color, #fff); }
  .bar .title { flex: 1; min-width: 0; padding-left: 4px; overflow: hidden; text-overflow: ellipsis;
    white-space: nowrap; }
  main { max-width: 920px; margin: 0 auto; padding: 24px 16px 48px; display: grid; gap: 20px;
    grid-template-columns: minmax(0, 1fr); }
  h1, p, fieldset, legend { margin: 0; padding: 0; border: 0; min-width: 0; }
  h1 { font-size: 22px; font-weight: 500; line-height: 1.3; }
  .back { justify-self: start; align-self: start; display: inline-flex; align-items: center; gap: 4px; min-height: 40px;
    margin: -8px 0 -4px -6px; padding: 0 10px 0 4px; border-radius: 20px; color: var(--primary-color); text-decoration: none; font-weight: 500; }
  p { line-height: 1.5; overflow-wrap: anywhere; }
  /* Afloat it is a part of the grid, not of the border. */
  legend { float: left; width: 100%; }
  .muted { color: var(--secondary-text-color); font-size: 14px; line-height: 1.45; }
  .card { display: grid; gap: 8px; background: var(--card-background-color);
    border: 1px solid var(--divider-color); border-radius: 20px; padding: 18px 20px; }
  .label { font-weight: 500; font-size: 16px; }
  input, textarea, select { width: 100%; min-height: 48px; padding: 12px 16px; border-radius: 12px;
    border: 1px solid var(--divider-color); background: var(--primary-background-color);
    color: inherit; font: inherit; font-size: 16px; }
  textarea { min-height: 120px; resize: vertical; }
  textarea.low { min-height: 80px; }
  .devices { max-height: 320px; overflow-y: auto; margin-top: 4px; }
  .device { display: flex; gap: 12px; align-items: center; min-height: 48px; padding: 6px 4px;
    border-top: 1px solid var(--divider-color); cursor: pointer; }
  .device:first-child { border-top: 0; }
  .device input { flex: none; width: 22px; min-height: 22px; height: 22px; margin: 0; accent-color: var(--primary-color); }
  .device span { min-width: 0; overflow-wrap: anywhere; }
  .row { display: flex; flex-wrap: wrap; gap: 12px; }
  button { display: inline-flex; align-items: center; justify-content: center; min-height: 48px; padding: 0 22px;
    border-radius: 24px; border: 0; background: transparent; box-shadow: inset 0 0 0 1px var(--divider-color);
    color: inherit; font: inherit; font-weight: 500; cursor: pointer; }
  button.primary { background: var(--primary-color); color: var(--text-primary-color, #fff); box-shadow: none; }
  button:disabled { opacity: .5; cursor: default; }
  :is(button, input, textarea, select):focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
  iframe { width: 100%; height: 65vh; border: 1px solid var(--divider-color); border-radius: 12px; background: #fff; }
  @media (max-width: 600px) {
    main { padding: 16px 12px 40px; }
    .card { padding: 14px 16px; }
    .row button { flex: 1 1 100%; }
  }
  /* A finger needs 44 px; a mouse keeps the denser controls. */
  @media (pointer: coarse) { .back { min-height: 44px; border-radius: 22px; } }
`;

const PAPER = `
  @page { size: A4; margin: 14mm 14mm 17mm; }
  * { box-sizing: border-box; }
  html { background: #fff; color: #000; color-scheme: light; }
  body { margin: 0; font: 9.5pt/1.4 "Segoe UI", Roboto, "Helvetica Neue", Helvetica, Arial, sans-serif;
    overflow-wrap: anywhere; print-color-adjust: exact; -webkit-print-color-adjust: exact; }
  h1 { font-size: 22pt; line-height: 1.15; margin: 0 0 5mm; padding-bottom: 3mm; border-bottom: 3pt solid #000; }
  h2 { font-size: 14pt; line-height: 1.25; margin: 0 0 4mm; padding: 1.6mm 3mm; background: #e8e8e8;
    border-left: 4pt solid #000; break-after: avoid; }
  .part + .part { break-before: page; }
  h3 { font-size: 11.5pt; line-height: 1.3; margin: 5mm 0 1.8mm; break-after: avoid; }
  p { margin: 0 0 2mm; white-space: pre-line; }
  p:has(+ .scroll) { break-after: avoid; }
  dl { display: grid; grid-template-columns: repeat(3, 1fr); gap: 2mm 4mm; margin: 0 0 3mm; }
  dl div { break-inside: avoid; }
  dt { font-size: 7.5pt; line-height: 1.25; color: #444; }
  dd { margin: 0; font-weight: 600; }
  table { width: 100%; border-collapse: collapse; font-size: 8.5pt; margin-bottom: 3mm; }
  .wide table { font-size: 7.5pt; }
  th, td { text-align: left; vertical-align: top; padding: 1.2mm 1.6mm; border-bottom: .5pt solid #999; }
  th { background: #f0f0f0; border-bottom: 1pt solid #000; overflow-wrap: normal; }
  td { overflow-wrap: break-word; }
  td.long { overflow-wrap: anywhere; }
  td.short { white-space: nowrap; }
  td:first-child { font-weight: 600; }
  tr { break-inside: avoid; }
  thead { display: table-header-group; }
  footer { margin-top: 6mm; padding-top: 2mm; border-top: .5pt solid #999; font-size: 8.5pt; }
  @media screen { body { padding: 6mm; } .part + .part { margin-top: 10mm; } .scroll { overflow-x: auto; } }
  @media screen and (max-width: 600px) { dl { grid-template-columns: 1fr 1fr; } table { min-width: 520px; } }
`;

/** Create an element; children are nodes or plain text. */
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

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key in node) node[key] = value;
    else node.setAttribute(key, value);
  }
  node.append(...children.filter((child) => child !== null && child !== undefined && child !== false));
  return node;
}

/** Return the line at the bottom of each printed page. */
function pageLine(text) {
  // The text becomes part of the style: nothing in it may end the string.
  const safe = text.replace(/[^\p{L}\p{N} .,:()/-]/gu, "");
  const font = 'font: 8pt "Segoe UI", Roboto, Helvetica, Arial, sans-serif';
  // An own margin box, even a blank one, keeps out the browser's header.
  return `@page { @top-left { content: " "; } @bottom-left { content: "${safe}"; ${font}; }
    @bottom-right { content: counter(page) " / " counter(pages); ${font}; } }`;
}

/** IDs, profiles and times stay in one piece; only a very long word is broken anywhere. */
function width(text) {
  if (/^(\S{1,14}|\d{4}-\d\d-\d\d \d\d:\d\d(:\d\d)?)$/.test(text)) return "short";
  return /\S{25}/.test(text) ? "long" : "";
}

/** Lay out the report in the document of the frame. */
function fill(doc, report) {
  const make = (tag, className, ...children) => {
    const node = doc.createElement(tag);
    if (className) node.className = className;
    node.append(...children);
    return node;
  };
  const blocks = {
    text: ({ text }) => make("p", "", text),
    facts: ({ rows }) => make("dl", "", ...rows.map(([name, value]) =>
      make("div", "", make("dt", "", name), make("dd", "", value)))),
    table: ({ columns, rows }) => make("div", columns.length > 6 ? "scroll wide" : "scroll", make("table", "",
      make("thead", "", make("tr", "", ...columns.map((name) => make("th", "", name)))),
      make("tbody", "", ...rows.map((row) => make("tr", "", ...row.map((text) => make("td", width(text), text))))))),
  };
  doc.documentElement.lang = report.language;
  // Browsers suggest a title as the name of the PDF, see _print.
  doc.title = report.name;
  doc.head.append(make("style", "", PAPER + pageLine(report.page_line)));
  doc.body.append(make("h1", "", report.title),
    ...report.parts.map((part) => make("section", "part", make("h2", "", part.title),
      ...part.sections.flatMap((section) => [make("h3", "", section.title),
        ...section.blocks.map((block) => blocks[block.type](block))]))),
    make("footer", "", report.footer));
}

class OpusSupportPackage extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._forget();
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
    if (first && this.isConnected) this._load();
  }

  set narrow(narrow) {
    this._narrow = narrow;
    if (this._menu) this._menu.narrow = narrow;
  }

  set pages(pages) {
    this._pages = pages;
  }

  set route(route) {
    this._route = route;
  }

  connectedCallback() {
    if (!this._main) this._build();
    if (this._hass) this._load();
  }

  disconnectedCallback() {
    this._restoreTitle?.();
    // What was written is kept nowhere, also not in this page.
    this._forget();
  }

  _forget() {
    this._gateways = null;
    this._failed = false;
    this._entry = null;
    this._chosen = new Set();
    this._query = "";
    this._written = { problem: "", since: "", by_hand: "", tried: "", contact: "" };
    this._report = null;
    this._error = false;
    this._making = false;
    // What is still under way belongs to the page as it was.
    this._latest = (this._latest || 0) + 1;
    this._request = (this._request || 0) + 1;
  }

  get _texts() {
    return /^de\b/i.test(this._language || "") ? TEXTS.de : TEXTS.en;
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

  /** Read the devices to choose from. While Home Assistant starts, the command is not there yet. */
  async _load() {
    const reading = ++this._latest;
    this._failed = false;
    this._render();
    let asked = false;
    for (let attempt = 0; ; attempt += 1) {
      let gateways = null;
      let again = false;
      try {
        ({ gateways } = await this._hass.connection.sendMessagePromise({ type: CHECK }));
        again = gateways.some((gateway) => gateway.reason === "starting");
      } catch (err) {
        window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
        // Else the connection may be back in a moment.
        again = err?.code === "unknown_command" || attempt < 3;
      }
      const last = !again || attempt >= RETRIES;
      if (reading !== this._latest) return;
      if (gateways) this._gateways = gateways;
      // A gateway that does not answer is when the package is needed most. Another one may still be starting.
      if (gateways?.some((gateway) => !gateway.devices && (last || (!asked && gateway.reason !== "starting")))) {
        asked = true;
        const known = await this._hass.connection.sendMessagePromise({ type: KNOWN }).catch(() => null);
        if (reading !== this._latest) return;
        this._known = new Map((known?.gateways ?? []).map((gateway) => [gateway.entry_id, gateway.devices]));
      }
      this._failed = last && (!gateways || again);
      if (!this._gateways?.some((gateway) => gateway.entry_id === this._entry)) {
        this._entry = this._gateways?.[0]?.entry_id ?? null;
      }
      // Writing goes on meanwhile: only the parts that depend on the answer are drawn anew.
      if (!this._report) this._refresh();
      if (last) return;
      await new Promise((resolve) => { setTimeout(resolve, RETRY_MS); });
      if (reading !== this._latest) return;
    }
  }

  get _gateway() {
    return this._gateways?.find((gateway) => gateway.entry_id === this._entry);
  }

  /** The frame hands the addresses over after the form was drawn. */
  set pages(pages) {
    this._pages = pages;
    this._placeBack();
  }

  _placeBack() {
    const href = this._pages?.from || this._pages?.url || "";
    if (!this._backPlace || this._backPlace.dataset.href === href) return;
    this._backPlace.dataset.href = href;
    this._backPlace.replaceChildren(...[backLink(this._pages, this._texts.leave)].filter(Boolean));
  }

  _render() {
    if (!this._main) return;
    this._main.replaceChildren(...(this._report ? this._result() : this._form()).filter(Boolean));
  }

  _form() {
    const texts = this._texts;
    const field = (label, hint, input) => el("label", { className: "card" }, el("span", { className: "label" }, label),
      el("span", { className: "muted" }, hint), input);
    this._gatewayPlace = el("div", { style: "display: contents" });
    this._devices = el("fieldset", { className: "card" });
    this._makeButton = el("button", { type: "button", className: "primary", onclick: () => this._make() });
    this._state = el("p", { role: "alert" });
    this._drawn = null;
    const write = (key, tag, props, ...children) => {
      const input = el(tag, { ...props, oninput: () => { this._written[key] = input.value; } }, ...children);
      input.value = this._written[key];
      return field(texts[key], texts[`${key}_hint`], input);
    };
    const line = { maxLength: LONGEST_CONTACT, autocomplete: "off" };
    this._refresh();
    this._backPlace = el("div", { style: "display: contents" });
    this._placeBack();
    return [this._backPlace, el("h1", {}, texts.title), el("p", {}, texts.intro), this._gatewayPlace,
      write("problem", "textarea", { maxLength: LONGEST_PROBLEM }), this._devices,
      write("since", "input", line),
      write("by_hand", "select", {}, ...Object.entries(texts.by_hand_options).map(([value, text]) => el("option", { value }, text))),
      write("tried", "textarea", { maxLength: LONGEST_PROBLEM, className: "low" }),
      write("contact", "input", line),
      this._state, el("div", { className: "row" }, this._makeButton)];
  }

  /** Draw what depends on the answer, not the fields the user writes in. */
  _refresh() {
    if (!this._devices) return;
    const texts = this._texts;
    const gateways = this._gateways || [];
    this._refreshButton();
    const fresh = this._gateway?.devices;
    const devices = fresh ?? this._known?.get(this._entry) ?? null;
    const reading = !this._failed && (!this._gateways || this._gateway?.reason === "starting");
    // Another look at the gateways must not take the field away in which the user writes.
    const drawn = JSON.stringify([gateways.map((gateway) => [gateway.entry_id, gateway.title]), this._entry, reading, !fresh,
      devices?.map((device) => [device.device_id, device.name, device.room])]);
    if (drawn === this._drawn) return;
    this._drawn = drawn;
    if (gateways.length > 1) {
      const box = el("select", { onchange: () => {
        this._entry = box.value;
        this._chosen.clear();
        this._query = "";
        this._refresh();
      } }, ...gateways.map((gateway) =>
        el("option", { value: gateway.entry_id, selected: gateway.entry_id === this._entry }, gateway.title)));
      this._gatewayPlace.replaceChildren(el("label", { className: "card" }, el("span", { className: "label" }, texts.gateway), box));
    } else {
      this._gatewayPlace.replaceChildren();
    }
    const parts = [el("legend", { className: "label" }, texts.affected)];
    if (devices && !fresh) {
      parts.push(el("p", { className: "muted", role: "status" }, texts.known_devices),
        el("div", { className: "row" }, el("button", { type: "button", onclick: () => this._load() }, texts.again)));
    }
    if (!devices) {
      const text = reading ? texts.reading : this._entry ? texts.no_devices : texts.no_gateway;
      this._devices.replaceChildren(...parts, el("p", { className: "muted", role: "status" }, text),
        ...(reading ? [] : [el("div", { className: "row" }, el("button", { type: "button", onclick: () => this._load() }, texts.again))]));
      return;
    }
    const known = new Set(devices.map((device) => device.device_id));
    for (const id of this._chosen) if (!known.has(id)) this._chosen.delete(id);
    const count = el("p", { className: "muted", role: "status" });
    const list = el("div", { className: "devices" });
    // By name, as the user looks for one of them; the check has the worst first.
    const sorted = [...devices].sort((a, b) => a.name.localeCompare(b.name, this._language, { numeric: true }));
    const rows = sorted.map((device) => {
      const box = el("input", { type: "checkbox", checked: this._chosen.has(device.device_id), onchange: () => {
        if (box.checked) this._chosen.add(device.device_id);
        else this._chosen.delete(device.device_id);
        update();
      } });
      const row = el("label", { className: "device" }, box, el("span", {}, device.name,
        device.room && el("span", { className: "muted" }, ` · ${device.room}`)));
      return { row, box, text: `${device.name} ${device.room}`.toLowerCase() };
    });
    const update = () => {
      count.textContent = texts.chosen.replace("{number}", this._chosen.size);
      for (const { box } of rows) box.disabled = !box.checked && this._chosen.size >= MOST_AFFECTED;
    };
    const filter = () => {
      const words = this._query.toLowerCase().split(/\s+/).filter(Boolean);
      const found = rows.filter(({ text }) => words.every((word) => text.includes(word)));
      list.replaceChildren(...(found.length ? found.map(({ row }) => row) : [el("p", { className: "muted" }, texts.no_match)]));
    };
    const search = el("input", { type: "search", value: this._query, placeholder: texts.search, "aria-label": texts.search,
      oninput: () => {
        this._query = search.value;
        filter();
      } });
    update();
    filter();
    this._devices.replaceChildren(...parts, el("p", { className: "muted" }, texts.affected_hint), search, list, count);
  }

  _refreshButton() {
    const texts = this._texts;
    this._makeButton.disabled = this._making || !this._entry;
    this._makeButton.textContent = this._making ? texts.making : texts.make;
    this._state.textContent = this._error ? texts.failed : "";
  }

  async _make() {
    const request = ++this._request;
    this._making = true;
    this._error = false;
    this._refreshButton();
    let report = null;
    try {
      report = await this._hass.connection.sendMessagePromise({ type: COMMAND, entry_id: this._entry, language: this._language,
        device_ids: [...this._chosen], ...this._written });
    } catch (err) {
      window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
      // Said on the page; the log of Home Assistant has the reason.
    }
    // The page was left.
    if (request !== this._request) return;
    this._making = false;
    this._error = !report;
    this._report = report;
    if (!report) {
      this._refreshButton();
      return;
    }
    this._render();
    window.scrollTo(0, 0);
    this._main.querySelector("h1").focus();
  }

  _result() {
    const texts = this._texts;
    const report = this._report;
    const frame = el("iframe", { title: report.title });
    // It runs no scripts; it only lets itself be printed.
    frame.setAttribute("sandbox", "allow-same-origin allow-modals");
    frame.addEventListener("load", () => fill(frame.contentDocument, report), { once: true });
    frame.srcdoc = "<!DOCTYPE html><title></title>";
    return [el("h1", { tabIndex: -1 }, texts.ready), el("p", {}, texts.look), frame,
      el("div", { className: "row" },
        el("button", { type: "button", className: "primary", onclick: () => this._print(frame) }, texts.print),
        el("button", { type: "button", onclick: () => this._save() }, texts.data),
        el("button", { type: "button", onclick: () => {
          this._report = null;
          this._render();
        } }, texts.back)),
      el("p", { className: "muted" }, texts.how)];
  }

  /** Print the frame. Some browsers name the PDF after the page around it. */
  _print(frame) {
    const name = this._report.name;
    if (!this._restoreTitle) {
      const before = document.title;
      this._restoreTitle = () => {
        if (document.title === name) document.title = before;
        this._restoreTitle = null;
      };
    }
    frame.contentWindow.addEventListener("afterprint", () => this._restoreTitle?.(), { once: true });
    document.title = name;
    frame.contentWindow.print();
  }

  _save() {
    const url = URL.createObjectURL(new Blob([JSON.stringify(this._report.data, null, 2)], { type: "application/json" }));
    const link = el("a", { href: url, download: `${this._report.name}.json` });
    link.click();
    // The browser needs the address until the download has begun.
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  }
}

if (!customElements.get("opus-support-package")) {
  customElements.define("opus-support-package", OpusSupportPackage);
}
