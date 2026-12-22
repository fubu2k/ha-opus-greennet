/**
 * Page of the Opus GreenNet integration: save and restore.
 *
 * Plain custom element without build step or external code. Everything that
 * comes from Home Assistant or a backup file is set as text, never as HTML.
 */

const PREFIX = "opus_greennet/config_backup";
const VIEW_URL = "/api/opus_greennet/config_backup";
const PAGE_URL = "/opus-backup";
const TITLE = "Opus GreenNet Bridge";
const MAX_UPLOAD = 64 * 1024 * 1024;
const LIST_LENGTH = 5;

/** What a job is called while it runs, when it is done and when it failed. */
const JOBS = {
  create: ["Home Assistant wird gesichert", "Home Assistant ist gesichert", "Sichern fehlgeschlagen"],
  compare: ["Wird verglichen", "Verglichen", "Vergleichen fehlgeschlagen"],
  check: ["Wird geprüft", "Geprüft", "Prüfen fehlgeschlagen"],
  restore: ["Wird wiederhergestellt", "Wiederhergestellt", "Wiederherstellen fehlgeschlagen"],
  gateway_create: ["Gateway wird gesichert", "Gateway ist gesichert", "Sichern fehlgeschlagen"],
  gateway_check: ["Geräte werden geprüft", "Geprüft", "Prüfen fehlgeschlagen"],
  gateway_restore: ["Wird ins Gateway geschrieben", "Zurückgeschrieben", "Zurückschreiben fehlgeschlagen"],
};

/** Parts of a Home Assistant backup that can be left out. */
const PARTS = {
  helpers: "Helfer",
  configs: "Automationen, Skripte, Szenen",
  dashboards: "Dashboards",
};

const STYLE = `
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
  .card { background: var(--card-background-color); border-radius: 20px; padding: 24px; min-width: 0;
    border: 1px solid var(--divider-color); }
  .cards { display: grid; gap: 20px; grid-template-columns: repeat(auto-fit, minmax(min(320px, 100%), 1fr)); }
  .cards > .card { display: flex; flex-direction: column; gap: 16px; }
  h1, h2, h3, p, ul, ol { margin: 0; }
  h1 { font-size: 22px; font-weight: 500; line-height: 1.3; }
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
  .btn.primary { background: var(--primary-color); color: var(--text-primary-color, #fff); }
  .btn.danger { background: var(--bad); color: #fff; }
  .btn.plain { background: transparent; }
  .icon { flex: none; display: grid; place-items: center; width: 44px; height: 44px; border: 0; border-radius: 50%;
    background: transparent; --mdc-icon-size: 24px; }
  .icon:hover:not(:disabled) { background: var(--tint); }
  .chip { display: inline-flex; align-items: center; gap: 6px; min-height: 36px; padding: 0 14px 0 10px;
    border-radius: 18px; border: 1px solid var(--divider-color); background: transparent; font-size: 14px;
    text-align: left; --mdc-icon-size: 18px; }
  .chip[aria-pressed=true] { background: var(--tint); border-color: transparent; }
  .chip[aria-pressed=true] ha-icon { color: var(--primary-color); }
  .chip[aria-pressed=false] { color: var(--secondary-text-color); }
  .switch { display: flex; gap: 16px; align-items: center; justify-content: space-between; cursor: pointer; }
  .switch input { flex: none; appearance: none; margin: 0; width: 44px; height: 26px; border-radius: 13px;
    background: var(--disabled-color, #bdbdbd); position: relative; cursor: pointer; transition: background .15s; }
  .switch input::after { content: ""; position: absolute; top: 3px; left: 3px; width: 20px; height: 20px;
    border-radius: 50%; background: #fff; transition: transform .15s; }
  .switch input:checked { background: var(--primary-color); }
  .switch input:checked::after { transform: translateX(18px); }
  .switch input:disabled { opacity: .5; }
  input[type=password], input[type=search], select { font: inherit; min-height: 48px; width: 100%; padding: 0 16px;
    border-radius: 12px; border: 1px solid var(--divider-color); background: var(--primary-background-color);
    color: inherit; }
  .field { flex: 1; min-width: min(220px, 100%); }
  .list { display: grid; grid-template-columns: minmax(0, 1fr); }
  .item { display: flex; align-items: center; gap: 4px; border-radius: 14px; }
  .item:hover { background: var(--soft); }
  .item .open { flex: 1; min-width: 0; display: flex; align-items: center; gap: 16px; padding: 10px 8px; border: 0;
    background: transparent; text-align: left; opacity: 1; border-radius: 14px; }
  .device { display: flex; align-items: center; gap: 16px; padding: 12px 8px; border-radius: 14px; cursor: pointer; }
  .device:hover { background: var(--soft); }
  .device.missing { cursor: default; }
  .device input { flex: none; width: 20px; height: 20px; margin: 0; accent-color: var(--primary-color); }
  .device > .tight { flex: 1; }
  .tag { flex: none; font-size: 13px; padding: 4px 10px; border-radius: 12px;
    background: color-mix(in srgb, var(--warn) 20%, transparent); }
  .note { display: flex; gap: 12px; padding: 14px 16px; border-radius: 14px; line-height: 1.45; font-size: 14px;
    background: var(--tint); --mdc-icon-size: 20px; }
  .note > ha-icon { flex: none; color: var(--primary-color); }
  .note > div { min-width: 0; overflow-wrap: anywhere; }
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
  .lines { list-style: none; padding: 0; display: grid; gap: 6px; }
  .lines li { display: flex; gap: 10px; font-size: 14px; }
  .lines li > :last-child { min-width: 0; }
  .lines b { flex: none; min-width: 28px; font-weight: 500; color: var(--primary-color); text-align: right; }
  details { border-radius: 14px; }
  summary { cursor: pointer; padding: 10px 0; font-size: 14px; color: var(--secondary-text-color); }
  details > ul { padding: 0 0 8px 20px; font-size: 14px; }
  details > .lines { padding-left: 4px; }
  pre { margin: 0; padding: 14px; max-height: 320px; overflow: auto; font-size: 12.5px; background: var(--soft);
    border-radius: 14px; white-space: pre-wrap; overflow-wrap: anywhere; }
  .foot { position: sticky; bottom: 12px; display: flex; gap: 12px; align-items: center;
    justify-content: space-between; padding: 12px 12px 12px 20px; border-radius: 28px;
    background: var(--card-background-color); border: 1px solid var(--divider-color);
    box-shadow: 0 4px 16px rgba(0, 0, 0, .18); }
  dialog { border: 0; border-radius: 24px; padding: 24px; width: min(480px, calc(100vw - 32px));
    max-height: calc(100vh - 32px); overflow: auto; background: var(--card-background-color);
    color: var(--primary-text-color); }
  dialog::backdrop { background: rgba(0, 0, 0, .5); }
  dialog .row.end { justify-content: flex-end; }
  dialog ol { padding-left: 20px; display: grid; gap: 6px; }
  @media (max-width: 600px) {
    main { padding: 16px 12px 40px; gap: 14px; } .cards { gap: 14px; } .card { padding: 18px; border-radius: 18px; }
  }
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

/** "Heute, 08:36", "Gestern, 21:10" or "12. Dezember 2026, 07:00". */
function when(value) {
  const date = new Date(value);
  const time = date.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });
  const day = new Date();
  if (date.toDateString() === day.toDateString()) return `Heute, ${time}`;
  day.setDate(day.getDate() - 1);
  if (date.toDateString() === day.toDateString()) return `Gestern, ${time}`;
  return `${date.toLocaleDateString("de-DE", { day: "numeric", month: "long", year: "numeric" })}, ${time}`;
}

/** "heute" and "gestern" are lower case inside a sentence. */
const inText = (text) => text.replace(/^(Heute|Gestern)/, (word) => word.toLowerCase());

const count = (number, one, many) => `${number} ${number === 1 ? one : many}`;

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
    this._skip = new Set();
    this._onlyOpus = true;
    this._showAll = false;
    this._unfolded = new Set();
    this._message = null;
    this._unsubscribe = null;
    this._connection = null;
  }

  set hass(hass) {
    this._hass = hass;
    if (this._menu) this._menu.hass = hass;
    if (this.isConnected) this._connect();
  }

  set narrow(narrow) {
    this._narrow = narrow;
    if (this._menu) this._menu.narrow = narrow;
  }

  /** Each backup has its own address, so the back button works. */
  set route(route) {
    const id = (route?.path || "").replace(/^\//, "") || null;
    if (id === this._selected) return;
    this._closeBackup();
    this._selected = id;
    this._message = null;
    if (this._info) this._loadContents();
    this._render();
    window.scrollTo(0, 0);
  }

  connectedCallback() {
    if (!this._main) this._build();
    this._connect();
  }

  disconnectedCallback() {
    const unsubscribe = this._unsubscribe;
    this._unsubscribe = null;
    this._connection = null;
    this._dialog.close();
    this._closeBackup();
    if (unsubscribe) unsubscribe.then((stop) => stop()).catch(() => {});
  }

  _build() {
    this._menu = document.createElement("ha-menu-button");
    this._menu.hass = this._hass;
    this._menu.narrow = this._narrow;
    this._back = this._iconButton("mdi:arrow-left", "Zurück", () => this._go());
    this._heading = el("div", { className: "title" }, TITLE);
    this._main = el("main");
    this._dialog = el("dialog");
    // Nothing typed into a dialog outlives it.
    this._dialog.addEventListener("close", () => this._dialog.replaceChildren());
    // Password and search fields are reused, so rendering does not lose what
    // is being typed. Only the password of an opened gateway backup is kept,
    // in memory, until it is closed.
    this._openField = this._passwordField("Passwort der Sicherung");
    this._openField.addEventListener("keydown", (event) => { if (event.key === "Enter") this._open(); });
    this._search = el("input", { type: "search", placeholder: "Gerät oder Raum suchen",
      oninput: () => this._filter() });
    this._search.setAttribute("aria-label", "Gerät oder Raum suchen");
    this._file = el("input", { type: "file", accept: ".json,.ogwp", hidden: true,
      onchange: () => this._upload() });
    this.shadowRoot.append(
      el("style", { textContent: STYLE }),
      el("div", { className: "bar" }, this._menu, this._back, this._heading,
        this._iconButton("mdi:help-circle-outline", "Hilfe", () => this._help())),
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
    this._connection = this._hass.connection;
    // Home Assistant repeats the subscription after a reconnect and then sends
    // the whole job again, so a restart or a lost connection heals itself.
    this._unsubscribe = this._hass.connection.subscribeMessage(
      (job) => this._onJob(job), { type: `${PREFIX}/subscribe` });
    this._unsubscribe.catch((err) => this._fail(err));
    this._refresh();
  }

  _ws(command, data = {}) {
    return this._hass.connection.sendMessagePromise({ type: `${PREFIX}/${command}`, ...data });
  }

  _navigate(path) {
    window.history.pushState(null, "", path);
    window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
  }

  _go(id) {
    this._navigate(id ? `${PAGE_URL}/${encodeURIComponent(id)}` : PAGE_URL);
  }

  async _refresh() {
    try {
      this._info = await this._ws("info");
      this._loadContents();
    } catch (err) {
      this._fail(err);
    }
    this._render();
  }

  _onJob(job) {
    if (job.first_line === 0) this._lines = [];
    this._lines.push(...job.lines);
    const before = this._job;
    this._job = job;
    const ended = job.state !== "running";
    if (ended && (!before || before.id !== job.id || before.state === "running")) this._refresh();
    this._render();
  }

  _fail(err) {
    this._message = { tone: "bad", text: (err && err.message) || "Unbekannter Fehler" };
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
      this._button("Abbrechen", () => this._dialog.close(), { plain: true }),
      this._button(label, () => { this._dialog.close(); action(); }, { primary: !danger, danger }));
  }

  _help() {
    const learn = this._info?.gateways.some((gateway) => gateway.learn_mode);
    this._show("Kurz erklärt", [
      el("div", { className: "tight" }, el("h3", {}, "Home Assistant"),
        el("p", { className: "muted" }, "Namen, Bereiche, Helfer, Automationen und Dashboards rund um deine OPUS-Geräte. " +
          "Brauchst du, wenn das Gateway in Home Assistant gelöscht oder getauscht wurde.")),
      el("div", { className: "tight" }, el("h3", {}, "Gateway"),
        el("p", { className: "muted" }, "Was das Gateway über jedes Gerät weiß. Brauchst du, wenn ein Gerät dort " +
          "gelöscht wurde. Zurück kommen Name, Einstellungen und Taster. Raum, Heizkalender und Repeater " +
          "stellst du von Hand ein.")),
      el("div", { className: "tight" }, el("h3", {}, "Gerät im Gateway gelöscht?"),
        el("ol", { className: "muted" },
          el("li", {}, learn
            ? "Neu anlernen: beim Gateway in Home Assistant „Lernmodus starten“, dann die Lerntaste am Gerät drücken."
            : "Neu anlernen: Lernmodus im Gateway starten, dann die Lerntaste am Gerät drücken."),
          el("li", {}, "Gateway-Sicherung öffnen, Gerät auswählen, prüfen und zurückschreiben."),
          el("li", {}, "Home-Assistant-Sicherung wiederherstellen.")),
        el("p", { className: "muted" }, "Das geht nur mit demselben Gerät, nicht mit einem Ersatzgerät.")),
      el("div", { className: "tight" }, el("h3", {}, "Seite weg?"),
        el("p", { className: "muted" }, "Sie erscheint nur, solange der Schreibzugriff eingeschaltet ist. Nach dem " +
          "Hinzufügen eines Gateways ist er aus. Du schaltest ihn beim Gateway unter „Konfigurieren“ ein. " +
          "Deine Sicherungen bleiben erhalten.")),
      this._info && el("p", { className: "muted" }, `Speicherort: ${this._info.folder}`),
    ], this._button("Schließen", () => this._dialog.close(), { primary: true }));
  }

  _gatewayDialog() {
    const first = this._passwordField("Neues Passwort", "new-password");
    const second = this._passwordField("Passwort wiederholen", "new-password");
    const radio = this._switch("Gründlich sichern",
      "Fragt jedes Gerät per Funk ab, auch Repeater und Heizkalender. Dauert einige Minuten.", false);
    const gateways = this._loaded;
    const target = this._gatewaySelect(gateways[0].entry_id, () => {});
    const error = el("div", { className: "note bad", role: "alert", hidden: true }, icon(ICONS.bad), el("div"));
    const complain = (text) => { error.lastChild.textContent = text; error.hidden = false; };
    const save = this._button("Sichern", async () => {
      const password = first.value;
      if (password.length < this._info.min_password_length) {
        return complain(`Bitte mindestens ${this._info.min_password_length} Zeichen.`);
      }
      if (password !== second.value) return complain("Die Passwörter sind verschieden.");
      save.disabled = true;
      try {
        await this._ws("gateway_create", { entry_id: target ? target.value : gateways[0].entry_id,
          password, radio: radio.querySelector("input").checked });
        this._message = null;
        this._dialog.close();
      } catch (err) {
        save.disabled = false;
        complain(err.message || "Unbekannter Fehler");
      }
      return undefined;
    }, { primary: true });
    this._show("Gateway sichern", [
      target,
      el("p", { className: "muted" }, "Die Sicherung wird verschlüsselt. Heb das Passwort gut auf, ohne es " +
        "lässt sie sich nicht mehr öffnen."),
      first, second,
      !window.isSecureContext && this._note("warn", "Ohne HTTPS geht das Passwort unverschlüsselt durch dein Netz. " +
        "Nimm eins, das du sonst nirgends nutzt."),
      radio, error,
    ], this._button("Abbrechen", () => this._dialog.close(), { plain: true }), save);
    first.focus();
  }

  // -- actions --------------------------------------------------------------

  _create() {
    this._run(() => this._ws("create", { skip: [...this._skip], everything: !this._onlyOpus }));
  }

  _restore(job) {
    this._confirm("Jetzt wiederherstellen?", [
      "Home Assistant wird so geändert, wie es die Prüfung gezeigt hat.",
      "Leg vorher am besten ein volles Home-Assistant-Backup an.",
    ], "Wiederherstellen", () => this._run(() => this._ws("restore",
      { backup_id: job.backup_id, apply: true, overwrite: job.result.overwrite, check_id: job.id })));
  }

  _open() {
    const id = this._selected;
    const password = this._openField.value;
    this._openField.value = "";
    if (!password) return;
    // Opening starts with the selection, not with the result of last time.
    if (this._job?.kind === "gateway_restore" && !this._busy) this._closedJob = this._job.id;
    this._run(() => this._load(id, password));
  }

  async _load(id, password) {
    const content = await this._ws("gateway_show", { backup_id: id, password });
    if (this._selected !== id) return;
    // A device that was learned in since the last look is most likely the one
    // to be written back.
    const missing = this._opened ? this._missing().map((device) => device.id) : [];
    this._opened = content;
    this._password = password;
    if (!this._loaded.some((gateway) => gateway.entry_id === this._target)) {
      this._target = this._loaded[0]?.entry_id;
    }
    const still = this._missing().map((device) => device.id);
    missing.filter((device) => !still.includes(device)).forEach((device) => this._chosen.add(device));
    still.forEach((device) => this._chosen.delete(device));
    this._render();
  }

  _missing() {
    return this._target && !this._opened.unreachable.includes(this._target) ? this._opened.devices.filter((d) => !d.present_on.includes(this._target)) : [];
  }

  _closeBackup() {
    this._selected = null;
    this._opened = null;
    this._password = null;
    this._contents = null;
    this._chosen.clear();
    this._overwrite = false;
    this._unfolded.clear();
    if (this._openField) {
      this._openField.value = "";
      this._search.value = "";
    }
  }

  _loadContents() {
    const id = this._selected;
    if (!id || this._contents || this._backup?.kind !== "ha" || this._backup.error) return;
    this._run(async () => {
      const content = await this._ws("show", { backup_id: id });
      if (this._selected !== id) return;
      this._contents = content.contents;
      this._render();
    });
  }

  _gatewayRestore(job) {
    const names = job.result.devices.filter((d) => d.changes.length).map((d) => d.name);
    this._confirm("Jetzt ins Gateway schreiben?", [names.join(", "),
      "Die geprüften Werte gehen per Funk an diese Geräte. Falsche Werte können ihr Verhalten ändern."],
    "Zurückschreiben", () => this._run(() => this._ws("gateway_restore", { check_id: job.id })));
  }

  _download(id) {
    this._run(async () => {
      const signed = await this._hass.connection.sendMessagePromise(
        { type: "auth/sign_path", path: `${VIEW_URL}/${id}`, expires: 30 });
      const link = el("a", { href: signed.path, download: "" });
      this.shadowRoot.append(link);
      link.click();
      link.remove();
    });
  }

  _delete(backup) {
    this._confirm("Sicherung löschen?", [`${this._name(backup)}, ${inText(when(backup.stored_at))}`,
      "Das lässt sich nicht rückgängig machen."], "Löschen", () => this._run(async () => {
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
      if (file.size > MAX_UPLOAD) throw new Error("Die Datei ist zu groß.");
      const response = await this._hass.fetchWithAuth(VIEW_URL, { method: "POST", body: file });
      const answer = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(answer.message || `HTTP ${response.status}`);
      this._message = { tone: "good", text: "Die Sicherung ist hochgeladen." };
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

  _switch(title, text, checked, onchange, disabled = false) {
    const input = el("input", { type: "checkbox", checked, disabled });
    input.setAttribute("role", "switch");
    if (onchange) input.addEventListener("change", () => onchange(input.checked));
    return el("label", { className: "switch" }, el("span", { className: "tight" }, el("span", {}, title),
      text && el("span", { className: "muted" }, text)), input);
  }

  _gatewaySelect(selected, onchange) {
    if (this._loaded.length < 2) return null;
    const box = el("select", { onchange: (event) => onchange(event.target.value) },
      ...this._loaded.map((gateway) => el("option", { value: gateway.entry_id,
        selected: gateway.entry_id === selected }, gateway.title)));
    box.setAttribute("aria-label", "Gateway");
    return box;
  }

  /** A <details> that keeps its state over rendering. */
  _fold(key, title, ...content) {
    const box = el("details", { open: this._unfolded.has(key) }, el("summary", {}, title), ...content);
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
    const backup = this._info && this._selected ? this._backup : null;
    this._menu.hidden = Boolean(this._selected);
    this._back.hidden = !this._selected;
    this._heading.textContent = !backup ? TITLE : backup.kind === "ha" ? "Home-Assistant-Sicherung" : "Gateway-Sicherung";
    const parts = [this._message && this._note(this._message.tone, this._message.text)];
    if (this._info) {
      if (!this._selected) parts.push(...this._home());
      else if (!backup) {
        parts.push(this._note("warn", "Diese Sicherung gibt es nicht mehr."),
          el("div", {}, this._button("Zur Übersicht", () => this._go(), { primary: true })));
      } else parts.push(...this._detail(backup));
    }
    this._main.replaceChildren(...parts.filter(Boolean));
    this._filter();
    const log = this.shadowRoot.querySelector("pre");
    if (log && this._busy) log.scrollTop = log.scrollHeight;
    if (focused && focused.isConnected && focused !== this.shadowRoot.activeElement) focused.focus();
  }

  _home() {
    const { gateways, backups } = this._info;
    const latest = (kind) => backups.filter((b) => b.kind === kind && !b.error)
      .map((b) => b.stored_at).sort((a, b) => new Date(b) - new Date(a))[0];
    const ha = latest("ha");
    const gateway = latest("gateway");
    return [this._status(ha, gateway), this._homeJob(),
      gateways.length > 0 && el("div", { className: "cards" }, this._haCard(ha), this._gatewayCard(gateway)),
      this._list()];
  }

  _status(ha, gateway) {
    const { gateways } = this._info;
    if (!gateways.length) {
      return el("div", { className: "card stack" },
        el("div", { className: "head" }, badge("mdi:lan-disconnect", "warn"), el("div", { className: "tight" },
          el("h1", {}, "Kein Gateway eingerichtet"),
          el("p", { className: "muted" }, "Deine Sicherungen sind noch da. Füge das Gateway wieder hinzu, um sie zu nutzen."))),
        el("div", {}, this._button("Gateway hinzufügen", () => this._navigate("/config/integrations/dashboard"),
          { primary: true, name: "mdi:plus" })));
    }
    const title = ha && gateway ? "Alles einmal gesichert" : ha ? "Gateway noch nicht gesichert"
      : gateway ? "Home Assistant noch nicht gesichert" : "Noch nichts gesichert";
    return el("div", { className: "head" },
      badge(ha && gateway ? "mdi:shield-check" : "mdi:shield-alert", ha && gateway ? "good" : "warn"),
      el("div", { className: "tight" }, el("h1", {}, title),
        ...gateways.map((g) => el("p", { className: "muted" }, el("span", { className: `dot${g.loaded ? "" : " off"}` }),
          `${g.title} ${g.loaded ? "verbunden" : "nicht verbunden"}`))));
  }

  _last(date) {
    return el("p", { className: "muted" }, date ? `Zuletzt ${inText(when(date))}` : "Noch nie gesichert");
  }

  _haCard(last) {
    return el("section", { className: "card" },
      el("div", { className: "head" }, badge("mdi:home-assistant"),
        el("div", { className: "tight" }, el("h2", {}, "Home Assistant"), this._last(last))),
      el("p", {}, "Geräte, Namen, Bereiche und Labels sind immer dabei. Dazu:"),
      el("div", { className: "row" }, ...Object.entries(PARTS).map(([key, title]) => {
        const on = !this._skip.has(key);
        const chip = el("button", { type: "button", className: "chip", disabled: this._busy, onclick: () => {
          if (on) this._skip.add(key);
          else this._skip.delete(key);
          this._render();
          this.shadowRoot.querySelector(`[data-part=${key}]`)?.focus();
        } }, icon(on ? "mdi:check" : "mdi:plus"), title);
        chip.dataset.part = key;
        chip.setAttribute("aria-pressed", String(on));
        return chip;
      })),
      this._switch("Nur was OPUS-Geräte nutzt", null, this._onlyOpus,
        (checked) => { this._onlyOpus = checked; }, this._busy),
      el("div", { className: "push" }, this._button("Jetzt sichern", () => this._create(),
        { primary: true, disabled: this._busy, name: "mdi:content-save" })));
  }

  _gatewayCard(last) {
    return el("section", { className: "card" },
      el("div", { className: "head" }, badge("mdi:router-wireless"),
        el("div", { className: "tight" }, el("h2", {}, "Gateway"), this._last(last))),
      el("p", {}, "Name, Raum, Einstellungen, Taster-Verknüpfungen und Schlüssel jedes Geräts."),
      el("p", { className: "muted" }, "Mit deinem Passwort verschlüsselt. Am Gateway wird nichts geändert."),
      el("div", { className: "push" }, this._button("Gateway sichern", () => this._gatewayDialog(),
        { primary: true, disabled: this._busy || !this._loaded.length, name: "mdi:lock" })));
  }

  _list() {
    const { backups } = this._info;
    const shown = this._showAll ? backups : backups.slice(0, LIST_LENGTH);
    return el("section", { className: "card stack" },
      el("div", { className: "head" }, el("h2", { style: "flex: 1" }, "Sicherungen"),
        this._button("Hochladen", () => this._file.click(), { disabled: this._busy, name: "mdi:upload" })),
      backups.length ? el("div", { className: "list" }, ...shown.map((backup) => this._item(backup)))
        : el("p", { className: "muted" }, "Hier erscheinen deine Sicherungen."),
      backups.length > shown.length && el("div", {}, this._button(`Alle ${backups.length} anzeigen`,
        () => { this._showAll = true; this._render(); }, { plain: true })));
  }

  _summary(backup) {
    if (backup.error) return backup.error;
    if (backup.kind !== "ha") return "Verschlüsselt";
    const { devices, helpers, configs } = backup.counts;
    const left = backup.skipped.length ? `, ohne ${backup.skipped.map((key) => PARTS[key] || key).join(" und ")}` : "";
    return `${count(devices, "Gerät", "Geräte")}, ${count(helpers, "Helfer", "Helfer")}, ` +
      `${count(configs, "Automation oder Skript", "Automationen und Skripte")}${left}`;
  }

  _item(backup) {
    return el("div", { className: "item" },
      el("button", { type: "button", className: "open", disabled: Boolean(backup.error), onclick: () => this._go(backup.id) },
        badge(backup.kind === "ha" ? "mdi:home-assistant" : "mdi:router-wireless", backup.error ? "bad" : "", true),
        el("span", { className: "tight" }, el("span", {}, `${this._name(backup)}, ${inText(when(backup.stored_at))}`),
          el("span", { className: "muted" }, this._summary(backup)))),
      this._iconButton("mdi:download", "Herunterladen", () => this._download(backup.id)),
      this._iconButton("mdi:delete-outline", "Löschen", () => this._delete(backup), this._busy));
  }

  // -- jobs -----------------------------------------------------------------

  _log(job) {
    if (!this._lines.length) return null;
    if (job.state === "failed") this._unfolded.add(`log-${job.id}`);
    return this._fold(`log-${job.id}`, "Protokoll", el("pre", { tabIndex: 0 }, this._lines.join("\n").trim()));
  }

  _jobHead(job, tone, name, text, ...actions) {
    const [running, done, failed] = JOBS[job.kind] || [job.kind, job.kind, job.kind];
    const title = { running, done, failed }[job.state];
    return el("div", { className: "head" }, badge(name, tone, true),
      el("div", { className: "tight" }, el("h2", {}, title), text && el("p", { className: "muted" }, text)), ...actions);
  }

  /** Progress and failure look the same for every job. */
  _jobState(job, ...actions) {
    if (job.state === "running") {
      const last = this._lines.findLast((line) => line.trim());
      return [this._jobHead(job, "", "mdi:progress-clock", (last || "").trim()), el("div", { className: "progress" }), this._log(job)];
    }
    if (job.state === "failed") return [this._jobHead(job, "bad", "mdi:alert-circle", job.error, ...actions), this._log(job)];
    return null;
  }

  _homeJob() {
    const job = this._job;
    if (!job || job.id === this._closedJob) return null;
    const close = this._iconButton("mdi:close", "Ausblenden", () => { this._closedJob = job.id; this._render(); });
    const known = this._info.backups.some((backup) => backup.id === job.backup_id);
    const view = known && this._button("Ansehen", () => this._go(job.backup_id));
    let parts = this._jobState(job, view, close);
    if (!parts && job.kind === "gateway_create" && job.result.errors) {
      parts = [this._jobHead(job, "warn", "mdi:alert",
        `${count(job.result.errors, "Abfrage", "Abfragen")} ohne Antwort, der Rest ist gespeichert.`, close), this._log(job)];
    }
    if (!parts && job.kind === "gateway_restore") {
      const wrong = job.result.missing.length > 0 || job.result.devices.some((device) => device.errors.length);
      parts = [this._jobHead(job, wrong ? "warn" : "good", wrong ? "mdi:alert" : "mdi:check",
        wrong ? "Nicht alles hat geklappt." : null, close), ...this._gatewayResult(job), this._log(job)];
    }
    parts = parts || [this._jobHead(job, "good", "mdi:check", null, view, close), !known && this._log(job)];
    return el("section", { className: "card stack" }, ...parts);
  }

  // -- one backup -----------------------------------------------------------

  _detail(backup) {
    const job = this._job;
    const own = job && job.id !== this._closedJob && (job.backup_id === backup.id ||
      // This job does not name its backup; it belongs to the one that is open.
      (job.kind === "gateway_restore" && this._opened)) ? job : null;
    const again = () => { this._closedJob = job.id; this._render(); };
    const head = el("div", { className: "head" },
      badge(backup.kind === "ha" ? "mdi:home-assistant" : "mdi:router-wireless"),
      el("div", { className: "tight" }, el("h1", {}, when(backup.stored_at)),
        el("p", { className: "muted" }, this._summary(backup))),
      this._iconButton("mdi:download", "Herunterladen", () => this._download(backup.id)),
      this._iconButton("mdi:delete-outline", "Löschen", () => this._delete(backup), this._busy));
    if (backup.error) return [head, this._note("bad", backup.error)];
    const other = this._busy && !own && this._note("info", "Gerade läuft ein anderer Vorgang.");
    const rest = backup.kind === "ha" ? this._haDetail(backup, own, again) : this._gatewayDetail(own, again);
    return [head, other, ...rest];
  }

  _haDetail(backup, job, again) {
    const connected = this._loaded.length > 0;
    const step = !job || job.kind === "compare" ? 0 : job.kind === "check" ? (job.state === "done" ? 1 : 0) : 2;
    const parts = [this._steps(["Prüfen", "Ansehen", "Wiederherstellen"], step)];
    if (job) {
      parts.push(...(this._jobState(job) || this._haResult(job)));
      if (job.state !== "running") {
        const pending = job.kind === "check" && job.state === "done" && Object.keys(job.result.counts).length > 0;
        parts.push(el("div", { className: "row" },
          pending && this._button("Wiederherstellen", () => this._restore(job),
            { primary: true, disabled: this._busy || !connected, name: "mdi:backup-restore" }),
          this._button("Schließen", again, { plain: pending })));
      }
    } else {
      const start = (command, data) => () => this._run(() => this._ws(command, { backup_id: backup.id, ...data }));
      parts.push(
        el("p", {}, "Prüfen zeigt dir zuerst, was sich ändern würde. Dabei passiert noch nichts."),
        this._switch("Vorhandenes überschreiben", "Aus: Was es schon gibt, bleibt, wie es ist.", this._overwrite,
          (checked) => { this._overwrite = checked; }, this._busy),
        !connected && this._note("warn", "Geht erst, wenn das Gateway wieder verbunden ist."),
        el("div", { className: "row" },
          this._button("Prüfen", () => start("restore", { apply: false, overwrite: this._overwrite })(),
            { primary: true, disabled: this._busy || !connected, name: "mdi:magnify" }),
          this._button("Nur vergleichen", start("compare", {}), { disabled: this._busy || !connected, name: "mdi:compare" })));
    }
    const contents = Object.entries(this._contents || {}).filter(([, items]) => items.length);
    return [
      el("section", { className: "card stack" }, el("h2", {}, "Zurückholen"), ...parts),
      contents.length > 0 && el("section", { className: "card" }, el("h2", {}, "Das ist drin"),
        ...contents.map(([title, items]) => this._fold(`in-${title}`, `${title} (${items.length})`,
          el("ul", {}, ...items.map((item) => el("li", {}, item)))))),
    ];
  }

  _haResult(job) {
    if (job.kind === "compare") {
      const sections = Object.entries(job.result.sections);
      if (!sections.length) return [this._note("good", "Keine Unterschiede zur Sicherung."), this._log(job)];
      const marks = { "+": "neu", "-": "fehlt", "~": "geändert" };
      return [
        el("p", {}, "Das ist seit der Sicherung anders:"),
        el("div", {}, ...sections.map(([title, lines]) => this._fold(`diff-${title}`, `${title} (${lines.length})`,
          el("ul", { className: "lines" }, ...lines.map((line) => {
            const mark = marks[line.trimStart()[0]];
            return el("li", {}, mark && el("b", { style: "min-width: 64px; text-align: left" }, mark),
              el("span", {}, mark ? line.trimStart().slice(1).trim() : line));
          }))))),
        this._log(job)];
    }
    const { counts, manual, errors, actions = [], references = [] } = job.result;
    const kinds = Object.entries(counts);
    const check = job.kind === "check";
    return [
      errors.length > 0 && this._note("bad", `${count(errors.length, "Fehler", "Fehler")}:`,
        el("ul", {}, ...errors.map((line) => el("li", {}, line)))),
      kinds.length ? el("p", {}, check ? "Das würde sich ändern:" : "Das wurde geändert:")
        // What is left to do by hand means Home Assistant does not match the backup yet.
        : manual.length ? el("p", {}, check ? "Automatisch gibt es nichts zu ändern." : "Es wurde keine Änderung bestätigt.")
        : !errors.length && this._note("good", job.result.overwrite ? "Es gibt nichts zu ändern. Genaueres zeigt „Nur vergleichen“."
          : "Es fehlt nichts. Vorhandenes bleibt, wie es ist, auch wenn es abweicht. Unterschiede zeigt „Nur vergleichen“."),
      kinds.length > 0 && el("ul", { className: "lines" },
        ...kinds.map(([kind, number]) => el("li", {}, el("b", {}, String(number)), el("span", {}, kind)))),
      actions.length > 0 && this._note("warn", el("strong", {},
        check ? "Was zurückgeholt würde, führt aus:" : "Das Zurückgeholte führt aus:"),
        el("ul", { style: "padding-left: 18px" }, ...actions.map((line) => el("li", {}, line)))),
      references.length > 0 && this._note("warn", el("strong", {},
        check ? "Vorhandenes würde danach auf andere Geräte zeigen:" : "Vorhandenes zeigt jetzt auf andere Geräte:"),
        el("ul", { style: "padding-left: 18px" }, ...references.map((line) => el("li", {}, line)))),
      manual.length > 0 && this._note("warn", el("strong", {}, "Das machst du selbst:"),
        el("ul", { style: "padding-left: 18px" }, ...manual.map((line) => el("li", {}, line)))),
      this._log(job)];
  }

  _gatewayDetail(job, again) {
    const step = !job ? 0 : job.kind === "gateway_check" ? 1 : 2;
    const steps = this._steps(["Auswählen", "Prüfen", "Zurückschreiben"], step);
    if (job && job.kind !== "gateway_create") {
      const parts = this._jobState(job) || [...this._gatewayResult(job), this._log(job)];
      if (job.state !== "running") {
        const gateway = this._info.gateways.find((g) => g.entry_id === job.result?.entry_id);
        const pending = job.kind === "gateway_check" && job.state === "done" &&
          job.result.devices.some((device) => device.changes.length);
        if (pending && gateway && !gateway.writes_allowed) {
          parts.push(this._note("warn", "Schalte zuerst den Schreibzugriff ein: Einstellungen > Geräte & Dienste > " +
            `${TITLE} > Konfigurieren.`));
        }
        parts.push(el("div", { className: "row" },
          pending && this._button("Zurückschreiben", () => this._gatewayRestore(job), { primary: true, name: "mdi:upload-network",
            disabled: this._busy || !gateway || !gateway.loaded || !gateway.writes_allowed }),
          this._button("Schließen", again, { plain: pending })));
      }
      return [el("section", { className: "card stack" }, el("h2", {}, "Geräte zurückholen"), steps, ...parts)];
    }
    if (!this._opened) {
      return [el("section", { className: "card stack" }, el("h2", {}, "Sicherung öffnen"),
        el("div", { className: "row" }, el("div", { className: "field" }, this._openField),
          this._button("Öffnen", () => this._open(), { primary: true, name: "mdi:lock-open-variant" })))];
    }
    return this._devices(steps);
  }

  _devices(steps) {
    const { devices, summary } = this._opened;
    const missing = this._missing();
    const learn = this._info.gateways.find((gateway) => gateway.entry_id === this._target)?.learn_mode;
    this._chosenText = el("span", {});
    this._checkButton = this._button("Prüfen", () => this._run(() => this._ws("gateway_check", {
      backup_id: this._selected, entry_id: this._target, password: this._password, devices: [...this._chosen] })),
    { primary: true, name: "mdi:magnify" });
    this._rows = [...missing, ...devices.filter((device) => !missing.includes(device))]
      .map((device) => this._device(device, missing.includes(device)));
    return [
      missing.length > 0 && el("section", { className: "card stack" },
        el("div", { className: "head" }, badge("mdi:access-point-plus", "warn"),
          el("div", { className: "tight" },
            el("h2", {}, missing.length === 1 ? `${missing[0].name || missing[0].id} fehlt am Gateway`
              : `${missing.length} Geräte fehlen am Gateway`),
            el("p", { className: "muted" }, learn
              ? "Erst neu anlernen: beim Gateway in Home Assistant „Lernmodus starten“, dann die Lerntaste am Gerät drücken."
              : "Erst neu anlernen: Lernmodus im Gateway starten, dann die Lerntaste am Gerät drücken."))),
        el("div", {}, this._button("Ist angelernt", () => this._run(() => this._load(this._selected, this._password)),
          { disabled: this._busy, name: "mdi:refresh" }))),
      el("section", { className: "card stack" }, el("h2", {}, "Geräte zurückholen"), steps,
        !this._target && this._note("warn", "Geht erst, wenn das Gateway wieder verbunden ist."),
        this._target && this._opened.unreachable.includes(this._target) &&
          this._note("warn", "Das Gateway antwortet gerade nicht. Schau, ob es Strom und Netzwerk hat."),
        this._gatewaySelect(this._target, (value) => { this._target = value; this._chosen.clear(); this._render(); }),
        devices.length > 8 && this._search,
        el("div", { className: "list" }, ...this._rows),
        this._fold("summary", "Mehr zu dieser Sicherung", el("ul", {}, ...summary.map((line) => el("li", {}, line))))),
      el("div", { className: "foot" }, this._chosenText, this._checkButton),
    ];
  }

  _device(device, missing) {
    const mark = el("input", { type: "checkbox", checked: this._chosen.has(device.id),
      disabled: missing || this._busy || !this._target, onchange: () => {
        if (mark.checked) this._chosen.add(device.id);
        else this._chosen.delete(device.id);
        this._filter();
      } });
    mark.setAttribute("aria-label", `${device.name || device.id} auswählen`);
    // Links are wireless buttons and sensors. The rocker on the device itself is
    // part of its settings, so "0" would only confuse.
    const facts = [device.location,
      device.parameters > 0 && count(device.parameters, "Einstellung", "Einstellungen"),
      device.links > 0 && count(device.links, "Funktaster oder Sensor", "Funktaster oder Sensoren"), device.id];
    const row = el("label", { className: `device${missing ? " missing" : ""}` }, mark,
      el("span", { className: "tight" }, el("span", {}, device.name || device.id),
        el("span", { className: "muted" }, facts.filter(Boolean).join(" · "))),
      missing && el("span", { className: "tag" }, "fehlt"));
    row.dataset.text = `${device.name || ""} ${device.location || ""} ${device.id}`.toLowerCase();
    return row;
  }

  /** Apply the search and the number of chosen devices without rendering. */
  _filter() {
    if (!this._opened || !this._rows) return;
    const text = this._search.value.trim().toLowerCase();
    for (const row of this._rows) row.hidden = !row.dataset.text.includes(text);
    this._chosenText.textContent = this._chosen.size
      ? `${count(this._chosen.size, "Gerät", "Geräte")} ausgewählt` : "Gerät auswählen";
    this._checkButton.disabled = this._busy || !this._target || !this._chosen.size;
  }

  _gatewayResult(job) {
    const { devices, missing } = job.result;
    const check = job.kind === "gateway_check";
    const list = (title, lines) => lines.length > 0 && el("div", { className: "tight" },
      el("p", { className: "muted" }, title), el("ul", { style: "padding-left: 20px" }, ...lines.map((line) => el("li", {}, line))));
    return [
      ...missing.map((name) => this._note("warn", `${name} fehlt am Gateway. Lerne das Gerät zuerst an.`)),
      ...devices.map((device) => el("div", { className: "tight" }, el("h3", {}, device.name),
        list(check ? "Das würde geschrieben:" : "Geschrieben und zurückgelesen:", device.changes),
        list("Das machst du selbst:", device.manual),
        device.errors.length > 0 && this._note("bad", device.errors.join(" ")),
        !device.errors.length && !device.changes.length && !device.manual.length &&
          this._note("good", "Stimmt schon mit der Sicherung überein."))),
    ];
  }
}

if (!customElements.get("opus-backup-panel")) {
  customElements.define("opus-backup-panel", OpusBackupPanel);
}
