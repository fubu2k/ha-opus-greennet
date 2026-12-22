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
};

const STYLE = `
  :host { display: block; min-height: 100%; background: var(--primary-background-color);
    color: var(--primary-text-color); font-family: var(--ha-font-family-body, Roboto, sans-serif); }
  .bar { position: sticky; top: 0; z-index: 2; display: flex; align-items: center; gap: 8px;
    height: var(--header-height, 56px); padding: 0 12px; box-sizing: border-box;
    background: var(--app-header-background-color, var(--primary-color));
    color: var(--app-header-text-color, #fff); font-size: 20px; }
  main { max-width: 960px; margin: 0 auto; padding: 16px; display: grid; gap: 16px; }
  section { background: var(--card-background-color); border-radius: 12px; padding: 16px;
    border: 1px solid var(--divider-color); min-width: 0; }
  h2 { margin: 0 0 4px; font-size: 18px; font-weight: 500; }
  h3 { margin: 16px 0 4px; font-size: 15px; font-weight: 500; }
  p { margin: 4px 0 12px; line-height: 1.45; overflow-wrap: anywhere; }
  .muted { color: var(--secondary-text-color); font-size: 14px; }
  .row { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  .item { border-top: 1px solid var(--divider-color); padding: 12px 0; display: flex;
    flex-wrap: wrap; gap: 8px; justify-content: space-between; align-items: center; }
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
  .scroll { overflow-x: auto; }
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
    this._opened = null;
    if (unsubscribe) unsubscribe.then((stop) => stop()).catch(() => {});
  }

  _build() {
    this._menu = document.createElement("ha-menu-button");
    this._menu.hass = this._hass;
    this._menu.narrow = this._narrow;
    this._main = el("main");
    // Password fields live outside the re-rendered part and are never stored.
    this._newPassword = this._passwordField("Neues Passwort");
    this._newPassword2 = this._passwordField("Passwort wiederholen");
    this._radio = el("input", { type: "checkbox" });
    this._file = el("input", { type: "file", accept: ".json,.ogwp", hidden: true,
      onchange: () => this._upload() });
    this.shadowRoot.append(
      el("style", { textContent: STYLE }),
      el("div", { className: "bar" }, this._menu, "OPUS Sicherung"),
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
      if (!ids.includes(this._selected)) this._selected = null;
      if (this._opened && !ids.includes(this._opened.id)) this._opened = null;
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
      this._opened = { id, ...content };
      this._render();
    });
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
      parts.push(this._gatewaySection(), this._jobSection(), this._backupSection());
      if (this._info.gateways.length) parts.push(this._gatewayBackupSection());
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
      el("p", {}, "Sichert Geräte, Entitäten, Bereiche, Helfer, Automationen, Skripte, Szenen und " +
        "Dashboards rund um dein Gateway. Mach das, bevor du das Gateway löschst oder tauschst."),
      this._button("Jetzt sichern", () => this._run(() => this._ws("create")),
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
    }
    const buttons = el("div", { className: "row" });
    if (!backup.error) {
      buttons.append(this._button(selected ? "Schließen" : isHa ? "Einspielen …" : "Ansehen …", () => {
        this._selected = selected ? null : backup.id;
        this._opened = null;
        this._overwrite = false;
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
    return el("div", { style: "flex-basis: 100%" },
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
      box.append(
        el("ul", {}, ...this._opened.summary.map((line) => el("li", {}, line))),
        el("div", { className: "scroll" }, el("table", {},
          el("tr", {}, ...["Name", "Raum", "Geräte-ID", "Profil"].map((name) => el("th", {}, name))),
          ...this._opened.devices.map((device) => el("tr", {},
            ...[device.name, device.location, device.id, device.eeps.join(", ")]
              .map((value) => el("td", {}, value || "")))))));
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

  _gatewayBackupSection() {
    const loaded = this._info.gateways.filter((gateway) => gateway.loaded);
    return el("section", {},
      el("h2", {}, "Gateway sichern"),
      el("p", {}, "Liest Namen, Räume, Profile, Parameter, Linktabellen und Geräteschlüssel aus dem Gateway, " +
        "ohne dort etwas zu ändern. Die Datei hilft beim Neu-Anlernen. Zurückspielen lässt sie sich nicht, " +
        "das kann das Gateway nicht."),
      el("p", {}, "Sie wird mit einem eigenen Passwort verschlüsselt. Heb es im Passwortmanager auf: " +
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
