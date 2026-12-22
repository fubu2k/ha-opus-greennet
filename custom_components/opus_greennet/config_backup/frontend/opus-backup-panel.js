/**
 * Backup page of the Opus GreenNet integration.
 *
 * Plain custom element without build step or external code. Everything that
 * comes from Home Assistant or a backup file is set as text, never as HTML.
 */

const PREFIX = "opus_greennet/config_backup";
const VIEW_URL = "/api/opus_greennet/config_backup";
const MAX_UPLOAD = 64 * 1024 * 1024;

const JOB_TITLES = {
  create: "Home Assistant sichern",
  compare: "Vergleichen",
  check: "Prüfen",
  restore: "Wiederherstellen",
  gateway_create: "Gateway sichern",
  gateway_check: "Gateway-Rücksicherung prüfen",
  gateway_restore: "Ins Gateway zurückschreiben",
};

const TITLE = "Opus GreenNet Bridge";

/** What a Home Assistant backup holds; parts with a key can be left out. */
const PARTS = [
  { title: "Gateway-Eintrag", text: "Name, Adresse und Optionen, ohne Passwort" },
  { title: "Geräte und Entitäten", text: "Namen, Entitäts-IDs, Bereiche, Labels, Symbole, ausgeblendet oder deaktiviert" },
  { title: "Etagen, Bereiche, Labels, Kategorien", text: "damit alles wieder am richtigen Platz landet" },
  { key: "helpers", title: "Helfer", text: "zum Beispiel „Schalter als Licht“, Gruppen, Zähler und Timer" },
  { key: "configs", title: "Automationen, Skripte, Szenen", text: "samt den Blueprints, die sie nutzen" },
  { key: "dashboards", title: "Dashboards", text: "alle, die OPUS-Geräte zeigen" },
];
const PART_NAMES = Object.fromEntries(PARTS.filter((p) => p.key).map((p) => [p.key, p.title]));

const STYLE = `
  :host { display: block; min-height: 100%; background: var(--primary-background-color);
    color: var(--primary-text-color); font-family: var(--ha-font-family-body, Roboto, sans-serif); }
  .bar { position: sticky; top: 0; z-index: 2; display: flex; align-items: center; gap: 8px;
    height: var(--header-height, 56px); padding: 0 12px; box-sizing: border-box;
    background: var(--app-header-background-color, var(--primary-color));
    color: var(--app-header-text-color, #fff); font-size: 20px; }
  main { max-width: 960px; margin: 0 auto; padding: 16px; display: grid; gap: 16px;
    grid-template-columns: minmax(0, 1fr); }
  section { background: var(--card-background-color); border-radius: 12px; padding: 16px;
    border: 1px solid var(--divider-color); min-width: 0; }
  h2 { margin: 0 0 4px; font-size: 18px; font-weight: 500; }
  h3 { margin: 16px 0 4px; font-size: 15px; font-weight: 500; }
  p { margin: 4px 0 12px; line-height: 1.45; overflow-wrap: anywhere; }
  .muted { color: var(--secondary-text-color); font-size: 14px; }
  .row { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  .item { border-top: 1px solid var(--divider-color); padding: 12px 0; display: flex;
    flex-wrap: wrap; gap: 8px; justify-content: space-between; align-items: center; }
  .item > div { min-width: 0; max-width: 100%; }
  .item > div:first-child { min-width: 220px; flex: 1; }
  .item.selected { box-shadow: inset 4px 0 0 var(--primary-color); padding-left: 12px; }
  button { font: inherit; font-size: 14px; min-height: 40px; padding: 0 16px; cursor: pointer;
    border-radius: 20px; border: 1px solid var(--divider-color); background: transparent;
    color: var(--primary-text-color); }
  button.primary { background: var(--primary-color); border-color: var(--primary-color);
    color: var(--text-primary-color, #fff); }
  button.danger { color: var(--error-color); border-color: var(--error-color); }
  button:disabled { opacity: .45; cursor: default; }
  button:focus-visible, input:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
  input[type=password] { font: inherit; min-height: 40px; padding: 0 12px; border-radius: 8px;
    border: 1px solid var(--divider-color); background: var(--primary-background-color);
    color: inherit; box-sizing: border-box; width: min(320px, 100%); }
  label.check { display: flex; gap: 8px; align-items: flex-start; margin: 8px 0; line-height: 1.4; }
  .note { border-left: 4px solid var(--warning-color); padding: 8px 12px; margin: 8px 0;
    background: var(--secondary-background-color); border-radius: 4px; line-height: 1.45; }
  .note.error { border-color: var(--error-color); }
  .note.ok { border-color: var(--success-color); }
  pre { margin: 8px 0 0; padding: 12px; max-height: 360px; overflow: auto; font-size: 12.5px;
    background: var(--secondary-background-color); border-radius: 8px; white-space: pre-wrap;
    overflow-wrap: anywhere; }
  ul { margin: 4px 0; padding-left: 20px; line-height: 1.5; }
  ol { margin: 4px 0; padding-left: 22px; line-height: 1.5; }
  li { margin: 2px 0; overflow-wrap: anywhere; }
  summary { cursor: pointer; padding: 6px 0; }
  .help > summary { font-size: 18px; font-weight: 500; }
  select { font: inherit; min-height: 40px; border-radius: 8px; padding: 0 8px;
    border: 1px solid var(--divider-color); background: var(--primary-background-color); color: inherit; }
  .scroll { overflow: auto; max-height: 480px; }
  table { border-collapse: collapse; width: 100%; font-size: 14px; }
  th, td { text-align: left; padding: 6px 8px; border-top: 1px solid var(--divider-color); }
  [hidden] { display: none !important; }
`;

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
  node.append(...children.filter((child) => child !== null && child !== undefined));
  return node;
}

class OpusBackupPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._info = null;
    this._job = null;
    this._lines = [];
    this._selected = null;
    this._overwrite = false;
    this._opened = null;
    this._password = null;
    this._chosen = new Set();
    this._contents = null;
    this._skip = new Set();
    this._everything = false;
    this._helpOpen = null;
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

  connectedCallback() {
    if (!this._main) this._build();
    this._connect();
  }

  disconnectedCallback() {
    const unsubscribe = this._unsubscribe;
    this._unsubscribe = null;
    this._connection = null;
    this._closeBackup();
    if (unsubscribe) unsubscribe.then((stop) => stop()).catch(() => {});
  }

  _build() {
    this._menu = document.createElement("ha-menu-button");
    this._menu.hass = this._hass;
    this._menu.narrow = this._narrow;
    this._main = el("main");
    // Password fields live outside the re-rendered part. Only the password of
    // an opened gateway backup is kept, in memory, until it is closed.
    this._newPassword = this._passwordField("Neues Passwort");
    this._newPassword2 = this._passwordField("Passwort wiederholen");
    this._radio = el("input", { type: "checkbox" });
    this._file = el("input", { type: "file", accept: ".json,.ogwp", hidden: true,
      onchange: () => this._upload() });
    this.shadowRoot.append(
      el("style", { textContent: STYLE }),
      el("div", { className: "bar" }, this._menu, TITLE),
      this._main,
      this._file,
    );
    this._render();
  }

  _passwordField(label) {
    const field = el("input", { type: "password", placeholder: label, autocomplete: "new-password" });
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

  async _refresh() {
    try {
      this._info = await this._ws("info");
      const ids = this._info.backups.map((backup) => backup.id);
      if (!ids.includes(this._selected)) this._closeBackup();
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
    this._message = { error: true, text: (err && err.message) || "Unbekannter Fehler" };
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

  // -- actions --------------------------------------------------------------

  _restore(apply) {
    if (apply && !window.confirm(
      "Die geprüften Änderungen jetzt in Home Assistant ausführen?\n\n" +
      "Lege vorher ein vollständiges Home-Assistant-Backup an.")) return;
    this._run(() => this._ws("restore",
      { backup_id: this._selected, apply, overwrite: this._overwrite }));
  }

  _gatewayCreate(entryId) {
    const password = this._newPassword.value;
    this._run(async () => {
      if (password.length < this._info.min_password_length) {
        throw new Error(`Das Passwort braucht mindestens ${this._info.min_password_length} Zeichen.`);
      }
      if (password !== this._newPassword2.value) {
        throw new Error("Die beiden Passwörter sind verschieden.");
      }
      await this._ws("gateway_create", { entry_id: entryId, password, radio: this._radio.checked });
      this._newPassword.value = "";
      this._newPassword2.value = "";
    });
  }

  _open(id, field) {
    const password = field.value;
    field.value = "";
    this._run(async () => {
      const content = await this._ws("gateway_show", { backup_id: id, password });
      if (this._selected !== id) return;
      this._opened = { id, ...content };
      this._password = password;
      this._render();
    });
  }

  _closeBackup() {
    this._selected = null;
    this._opened = null;
    this._password = null;
    this._contents = null;
    this._chosen.clear();
    this._overwrite = false;
  }

  _showContents(id) {
    if (this._contents) return;
    this._run(async () => {
      const content = await this._ws("show", { backup_id: id });
      if (this._selected !== id) return;
      this._contents = content;
      this._render();
    });
  }

  _gatewayCheck(backupId, entryId) {
    this._run(() => this._ws("gateway_check", { backup_id: backupId, entry_id: entryId,
      password: this._password, devices: [...this._chosen] }));
  }

  _gatewayRestore(job) {
    const names = job.result.devices.filter((d) => d.changes.length).map((d) => d.name);
    if (!window.confirm(
      `Die geprüften Änderungen jetzt per Funk in ${names.length} Gerät(e) schreiben?\n\n` +
      `${names.join(", ")}\n\nFalsche Werte können ein Gerät anders reagieren lassen als gewohnt.`)) return;
    this._run(() => this._ws("gateway_restore", { check_id: job.id }));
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

  _delete(id) {
    if (!window.confirm("Diese Sicherung endgültig löschen?")) return;
    this._run(async () => {
      await this._ws("delete", { backup_id: id });
      await this._refresh();
    });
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
      this._message = { text: "Die Sicherung ist hochgeladen." };
      await this._refresh();
    });
  }

  // -- rendering ------------------------------------------------------------

  _render() {
    if (!this._main) return;
    // Keep the focus and what is being typed: the password fields are reused.
    const focused = this.shadowRoot.activeElement;
    const parts = [this._message && this._note(this._message)];
    if (this._info) {
      parts.push(this._helpSection(), this._gatewaySection());
      if (this._info.gateways.length) parts.push(this._gatewayBackupSection());
      parts.push(this._jobSection(), this._backupSection());
    }
    this._main.replaceChildren(...parts.filter(Boolean));
    const log = this.shadowRoot.querySelector("pre");
    if (log && this._busy) log.scrollTop = log.scrollHeight;
    if (focused && focused.isConnected && focused !== this.shadowRoot.activeElement) focused.focus();
  }

  _note({ text, error }) {
    return el("div", { className: `note ${error ? "error" : "ok"}`, role: error ? "alert" : "status" }, text);
  }

  _button(text, onclick, { primary, danger, disabled } = {}) {
    return el("button", { type: "button", onclick, disabled: Boolean(disabled),
      className: primary ? "primary" : danger ? "danger" : "" }, text);
  }

  /** A <details> that keeps its state over re-rendering. */
  _helpSection() {
    const learn = this._info.gateways.some((gateway) => gateway.learn_mode);
    const open = this._helpOpen ?? !this._info.backups.length;
    const box = el("details", { open, className: "help" },
      el("summary", {}, "So funktionieren Sichern und Zurücksichern"),
      el("p", {}, "Es gibt zwei Sicherungen, weil deine Einstellungen an zwei Orten liegen. Am besten machst du beide."),
      el("div", { className: "scroll" }, el("table", {},
        el("tr", {}, ...["", "Home Assistant", "Gateway"].map((name) => el("th", {}, name))),
        ...[
          ["Was drin ist", "Alles, was du in Home Assistant um deine OPUS-Geräte herum eingerichtet hast",
            "Was das Gateway über jedes Gerät weiß: Name, Raum, Profil, Einstellungen, verknüpfte Taster, Geräteschlüssel"],
          ["Wann du sie brauchst", "Gateway in Home Assistant gelöscht, neu hinzugefügt oder getauscht",
            "Ein Gerät wurde im Gateway gelöscht oder neu angelernt"],
          ["Was zurückkommt", "Alles aus der Sicherung", "Name, Einstellungen und verknüpfte Taster. " +
            "Raum, Heizkalender und Repeater setzt du von Hand"],
          ["Schutz", "Nicht verschlüsselt", "Mit deinem Passwort verschlüsselt"],
        ].map((row) => el("tr", {}, ...row.map((text, i) => el(i ? "td" : "th", {}, text)))))),
      el("h3", {}, "Zurücksichern in Home Assistant"),
      el("ol", {},
        el("li", {}, "Das Gateway muss in Home Assistant eingerichtet und verbunden sein."),
        el("li", {}, "Unten bei der Sicherung auf „Einspielen …“ gehen und „1. Prüfen“ drücken. Das zeigt nur, was sich ändern würde."),
        el("li", {}, "Passt die Liste, „2. Wiederherstellen“ drücken.")),
      el("h3", {}, "Ein Gerät wurde im Gateway gelöscht"),
      el("p", {}, "Eine Sicherung kann ein gelöschtes Gerät nicht neu anlegen. Es muss sich erst wieder beim " +
        "Gateway anmelden, danach kommen die gesicherten Daten zurück:"),
      el("ol", {},
        el("li", {}, learn
          ? "Gerät anlernen: beim Gateway-Gerät in Home Assistant „Lernmodus starten“ drücken und innerhalb von 3 Minuten die Lerntaste am Gerät drücken."
          : "Gerät anlernen: den Lernmodus in der Oberfläche deines Gateways starten und die Lerntaste am Gerät drücken."),
        el("li", {}, "Unten die Gateway-Sicherung mit „Öffnen …“ und deinem Passwort öffnen und das Gerät ankreuzen."),
        el("li", {}, "„1. Prüfen“ drücken, die Liste ansehen, dann „2. Ins Gateway zurückschreiben“."),
        el("li", {}, "Zum Schluss die Home-Assistant-Sicherung prüfen und einspielen. Das bringt Bereiche, Helfer und Automationen des Geräts zurück.")),
      el("p", { className: "muted" }, "Das klappt nur mit demselben Gerät. Ein Ersatzgerät hat eine andere " +
        "Geräte-ID und muss neu eingerichtet werden."));
    box.addEventListener("toggle", () => { this._helpOpen = box.open; });
    return el("section", {}, box);
  }

  _gatewaySection() {
    const { gateways } = this._info;
    if (!gateways.length) {
      return el("section", {},
        el("h2", {}, "Kein OPUS-Gateway eingerichtet"),
        el("p", {}, "Deine Sicherungen sind noch da. Füge das Gateway unter Einstellungen > " +
          "Geräte & Dienste wieder hinzu und komm dann hierher zurück, um sie einzuspielen."),
        this._button("Zu Geräte & Dienste", () => {
          window.history.pushState(null, "", "/config/integrations/dashboard");
          window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
        }, { primary: true }));
    }
    return el("section", {},
      el("h2", {}, "Home Assistant sichern"),
      ...gateways.map((gateway) => el("p", { className: "muted" },
        `${gateway.title} (${gateway.host || "Adresse unbekannt"}): ` +
        (gateway.loaded ? "verbunden" : "nicht verbunden"))),
      el("p", {}, "Mach das, bevor du das Gateway löschst oder tauschst. Das wird gesichert:"),
      ...PARTS.map(({ key, title, text }) => el("label", { className: "check" },
        el("input", { type: "checkbox", checked: !key || !this._skip.has(key), disabled: !key || this._busy,
          onchange: (event) => {
            if (event.target.checked) this._skip.delete(key);
            else this._skip.add(key);
          } }),
        el("span", {}, el("strong", {}, title), `: ${text}${key ? "" : " (immer dabei)"}`))),
      el("label", { className: "check" },
        el("input", { type: "checkbox", checked: this._everything, disabled: this._busy,
          onchange: (event) => { this._everything = event.target.checked; } }),
        el("span", {}, el("strong", {}, "Auch ohne OPUS-Bezug"),
          ": bei den angekreuzten Teilen alles sichern, nicht nur was OPUS-Geräte nutzt")),
      this._button("Jetzt sichern", () => this._run(() => this._ws("create",
        { skip: [...this._skip], everything: this._everything })),
        { primary: true, disabled: this._busy }));
  }

  _jobSection() {
    const job = this._job;
    if (!job) return null;
    const result = job.result || {};
    const state = { running: "läuft …", done: "fertig", failed: "fehlgeschlagen" }[job.state];
    const parts = [el("h2", {}, `${JOB_TITLES[job.kind] || job.kind}: ${state}`)];
    if (job.error) parts.push(this._note({ error: true, text: job.error }));
    if (job.state === "done") {
      if (job.kind === "compare") parts.push(...this._compareResult(result.sections));
      if (job.kind === "check" || job.kind === "restore") parts.push(...this._restoreResult(job));
      if (job.kind === "create") parts.push(this._note({ text: "Die Sicherung ist gespeichert." }));
      if (job.kind === "gateway_check" || job.kind === "gateway_restore") {
        parts.push(...this._gatewayResult(job));
      }
      if (job.kind === "gateway_create") {
        parts.push(this._note(result.errors
          ? { error: true, text: `Gespeichert, aber ${result.errors} Abfragen schlugen fehl (siehe Ablauf).` }
          : { text: "Die Gateway-Sicherung ist verschlüsselt gespeichert." }));
      }
    }
    const log = el("details", { open: this._busy || job.state === "failed" || this._logOpen === job.id },
      el("summary", {}, "Ablauf"), el("pre", { tabIndex: 0 }, this._lines.join("\n").trim()));
    log.addEventListener("toggle", () => {
      if (!this._busy) this._logOpen = log.open ? job.id : null;
    });
    if (this._lines.length) parts.push(log);
    return el("section", {}, ...parts);
  }

  _compareResult(sections) {
    const names = Object.keys(sections);
    if (!names.length) return [this._note({ text: "Keine Unterschiede zur Sicherung." })];
    return [
      el("p", { className: "muted" }, "+ neu seit der Sicherung, - fehlt jetzt, ~ geändert"),
      ...names.map((name) => el("details", {},
        el("summary", {}, `${name} (${sections[name].length})`),
        el("ul", {}, ...sections[name].map((line) => el("li", {}, line))))),
    ];
  }

  _restoreResult(job) {
    const { counts, manual, errors } = job.result;
    const kinds = Object.keys(counts);
    const check = job.kind === "check";
    const parts = [];
    if (errors.length) {
      parts.push(this._note({ error: true, text: `${errors.length} Fehler:` }),
        el("ul", {}, ...errors.map((line) => el("li", {}, line))));
    }
    if (kinds.length) {
      parts.push(el("p", {}, check ? "Das würde geändert. Bisher ist nichts passiert:" : "Das wurde geändert:"),
        el("ul", {}, ...kinds.map((kind) => el("li", {}, `${kind}: ${counts[kind]}`))));
    } else {
      parts.push(this._note({ text: "Nichts zu tun, alles ist so wie in der Sicherung." }));
    }
    if (manual.length) {
      parts.push(el("h3", {}, "Das musst du selbst erledigen"),
        el("ul", {}, ...manual.map((line) => el("li", {}, line))));
    }
    return parts;
  }

  _gatewayResult(job) {
    const { devices, missing } = job.result;
    const check = job.kind === "gateway_check";
    const parts = missing.map((name) => this._note({ error: true,
      text: `${name} fehlt am Gateway. Lerne das Gerät zuerst an und prüfe dann noch einmal.` }));
    const list = (title, lines) => lines.length
      ? [el("p", {}, title), el("ul", {}, ...lines.map((line) => el("li", {}, line)))] : [];
    for (const device of devices) {
      parts.push(el("h3", {}, device.name),
        ...list(check ? "Das würde geschrieben. Bisher ist nichts passiert:" : "Geschrieben und zurückgelesen:", device.changes),
        ...list("Von Hand:", device.manual));
      if (device.errors.length) parts.push(this._note({ error: true, text: device.errors.join(" ") }));
      else if (!device.changes.length) parts.push(this._note({ text: "Nichts zu schreiben, das Gerät stimmt mit der Sicherung überein." }));
    }
    if (!check) return parts;
    const gateway = this._info.gateways.find((g) => g.entry_id === job.result.entry_id);
    if (!devices.some((device) => device.changes.length)) return parts;
    if (gateway && !gateway.writes_allowed) {
      parts.push(this._note({ error: true, text: "Zurückschreiben geht erst, wenn du unter Einstellungen > " +
        `Geräte & Dienste > ${TITLE} > Konfigurieren den Schreibzugriff auf Geräte einschaltest.` }));
    }
    parts.push(this._button("2. Ins Gateway zurückschreiben", () => this._gatewayRestore(job),
      { primary: true, disabled: this._busy || !gateway || !gateway.loaded || !gateway.writes_allowed }));
    return parts;
  }

  _backupSection() {
    const { backups, folder } = this._info;
    return el("section", {},
      el("h2", {}, "Sicherungen"),
      el("p", { className: "muted" }, `Sie liegen in ${folder}, auch wenn du das Gateway löschst. ` +
        "Lade wichtige Sicherungen zusätzlich herunter."),
      el("div", { className: "row", style: "margin-bottom: 12px" },
        this._button("Sicherung hochladen", () => this._file.click(), { disabled: this._busy })),
      ...(backups.length ? backups.map((backup) => this._backupItem(backup))
        : [el("p", {}, "Noch keine Sicherung vorhanden.")]));
  }

  _backupItem(backup) {
    const selected = backup.id === this._selected;
    const date = new Date(backup.stored_at).toLocaleString("de-DE");
    const isHa = backup.kind === "ha";
    let detail = "Verschlüsselt mit deinem Passwort";
    if (backup.error) detail = backup.error;
    else if (isHa) {
      const { devices, entities, helpers, configs, dashboards } = backup.counts;
      detail = `${devices} Geräte, ${entities} Entitäten, ${helpers} Helfer, ` +
        `${configs} Automationen/Skripte/Szenen, ${dashboards} Dashboards`;
      if (backup.skipped.length) {
        detail += `. Weggelassen: ${backup.skipped.map((key) => PART_NAMES[key] || key).join(", ")}`;
      }
    }
    const buttons = el("div", { className: "row" });
    if (!backup.error) {
      buttons.append(this._button(selected ? "Schließen" : isHa ? "Einspielen …" : "Öffnen …", () => {
        this._closeBackup();
        if (!selected) this._selected = backup.id;
        this._render();
      }));
    }
    buttons.append(
      this._button("Herunterladen", () => this._download(backup.id)),
      this._button("Löschen", () => this._delete(backup.id), { danger: true, disabled: this._busy }));
    const item = el("div", { className: `item${selected ? " selected" : ""}` },
      el("div", {}, el("strong", {}, `${isHa ? "Home Assistant" : "Gateway"}, ${date}`),
        el("div", { className: "muted" }, detail)),
      buttons);
    if (selected) item.append(isHa ? this._restoreBox(backup) : this._openBox(backup));
    return item;
  }

  _restoreBox(backup) {
    const job = this._job;
    const checked = Boolean(job && job.kind === "check" && job.state === "done" &&
      job.backup_id === backup.id && job.result.overwrite === this._overwrite);
    const pending = checked && Object.keys(job.result.counts).length > 0;
    const connected = this._info.gateways.some((gateway) => gateway.loaded);
    const contents = el("details", { open: Boolean(this._contents) },
      el("summary", {}, "Was ist in dieser Sicherung?"),
      ...Object.entries(this._contents?.contents || {}).map(([title, items]) => el("details", {},
        el("summary", {}, `${title} (${items.length})`),
        el("ul", {}, ...items.map((item) => el("li", {}, item))))));
    contents.addEventListener("toggle", () => { if (contents.open) this._showContents(backup.id); });
    return el("div", { style: "flex-basis: 100%" },
      contents,
      el("label", { className: "check" },
        el("input", { type: "checkbox", checked: this._overwrite, disabled: this._busy,
          onchange: (event) => { this._overwrite = event.target.checked; this._render(); } }),
        "Vorhandene Automationen, Skripte, Szenen, Helfer und Dashboards mit der Sicherung überschreiben"),
      el("div", { className: "row" },
        this._button("Vergleichen", () => this._run(() => this._ws("compare", { backup_id: backup.id })),
          { disabled: this._busy || !connected }),
        this._button("1. Prüfen", () => this._restore(false),
          { primary: !pending, disabled: this._busy || !connected }),
        this._button("2. Wiederherstellen", () => this._restore(true),
          { primary: pending, disabled: this._busy || !connected || !pending })),
      el("p", { className: "muted" }, connected
        ? "Prüfen ändert nichts und zeigt, was Wiederherstellen tun würde."
        : "Geht erst, wenn das Gateway wieder verbunden ist."));
  }

  _openBox(backup) {
    const box = el("div", { style: "flex-basis: 100%" });
    if (this._opened && this._opened.id === backup.id) {
      box.append(...this._openedBackup(backup));
      return box;
    }
    if (this._openField?.id !== backup.id) {
      this._openField = { id: backup.id, field: this._passwordField("Passwort der Sicherung") };
      this._openField.field.autocomplete = "off";
    }
    const { field } = this._openField;
    box.append(el("div", { className: "row" }, field,
      this._button("Öffnen", () => this._open(backup.id, field), { primary: true })));
    return box;
  }

  _openedBackup(backup) {
    const { summary, devices } = this._opened;
    const loaded = this._info.gateways.filter((gateway) => gateway.loaded);
    if (!loaded.some((gateway) => gateway.entry_id === this._target)) {
      this._target = loaded[0]?.entry_id;
    }
    const target = loaded.length > 1 ? el("select", { "aria-label": "Ziel-Gateway",
      onchange: (event) => { this._target = event.target.value; this._chosen.clear(); this._render(); } },
    ...loaded.map((gateway) => el("option", { value: gateway.entry_id,
      selected: gateway.entry_id === this._target }, gateway.title))) : null;
    const check = this._button("1. Prüfen", () => this._gatewayCheck(backup.id, this._target),
      { primary: true, disabled: this._busy || !this._target || !this._chosen.size });
    const row = (device) => {
      const present = device.present_on.includes(this._target);
      const mark = el("input", { type: "checkbox", checked: this._chosen.has(device.id),
        disabled: !present || this._busy, onchange: (event) => {
          if (event.target.checked) this._chosen.add(device.id);
          else this._chosen.delete(device.id);
          check.disabled = this._busy || !this._chosen.size;
        } });
      mark.setAttribute("aria-label", `${device.name || device.id} auswählen`);
      return el("tr", {}, el("td", {}, mark), ...[device.name, device.location, device.id, device.eep,
        String(device.parameters), String(device.links), present ? "ja" : "fehlt, erst anlernen"]
        .map((value) => el("td", {}, value || "")));
    };
    return [
      el("details", {}, el("summary", {}, "Zusammenfassung"),
        el("ul", {}, ...summary.map((line) => el("li", {}, line)))),
      el("p", {}, "Kreuze die Geräte an, deren Daten zurück ins Gateway sollen. Ein Gerät, das fehlt, " +
        "musst du zuerst anlernen. Prüfen liest nur, braucht aber pro Gerät einige Sekunden Funk."),
      el("div", { className: "scroll" }, el("table", {},
        el("tr", {}, ...["", "Name", "Raum", "Geräte-ID", "Profil", "Einstellungen", "Taster", "Am Gateway"]
          .map((name) => el("th", {}, name))),
        ...devices.map(row))),
      el("div", { className: "row", style: "margin-top: 12px" }, target, check),
    ];
  }

  _gatewayBackupSection() {
    const loaded = this._info.gateways.filter((gateway) => gateway.loaded);
    return el("section", {},
      el("h2", {}, "Gateway sichern"),
      el("p", {}, "Liest für jedes Gerät aus dem Gateway, ohne dort etwas zu ändern:"),
      el("ul", {},
        el("li", {}, "Name, Raum, Geräte-ID und Profil"),
        el("li", {}, "Einstellungen, zum Beispiel Laufzeiten, Dimmrampen, Timer und LED-Farbe"),
        el("li", {}, "Verknüpfungen: welcher Taster oder Sensor das Gerät direkt schaltet"),
        el("li", {}, "Geräteschlüssel und den letzten Zustand"),
        el("li", {}, "mit Funkabfrage auch Repeater und Heizkalender")),
      el("p", {}, "Zurückschreiben lassen sich Name, Einstellungen und Verknüpfungen."),
      el("p", {}, "Die Sicherung wird mit einem eigenen Passwort verschlüsselt. Heb es im Passwortmanager auf: " +
        "Ohne das Passwort kommt niemand mehr an den Inhalt."),
      window.isSecureContext ? null : el("div", { className: "note" },
        "Diese Seite läuft ohne HTTPS. Das Passwort geht damit unverschlüsselt durch dein Netz bis zu " +
        "Home Assistant. Nimm eins, das du sonst nirgends verwendest."),
      el("div", { className: "row" }, this._newPassword, this._newPassword2),
      el("label", { className: "check" }, this._radio,
        "Zusätzlich jeden Aktor per Funk abfragen (genauer, dauert einige Minuten)"),
      el("div", { className: "row" }, ...loaded.map((gateway) => this._button(
        loaded.length > 1 ? `${gateway.title} sichern` : "Gateway sichern",
        () => this._gatewayCreate(gateway.entry_id), { primary: true, disabled: this._busy }))));
  }
}

if (!customElements.get("opus-backup-panel")) {
  customElements.define("opus-backup-panel", OpusBackupPanel);
}
