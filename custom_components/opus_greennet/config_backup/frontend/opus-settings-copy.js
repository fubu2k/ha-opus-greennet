/**
 * Copy settings of one actuator to others, as its own view of the backup page.
 *
 * The page loads this file when the view is opened and hands over its building
 * blocks. Everything from the gateway is set as text, never as HTML.
 */

/** German texts; the English ones are in the code. */
export const GERMAN = {
  "Read settings": "Einstellungen lesen",
  "Read again": "Neu lesen",
  "{number} of the same type": "{number} vom gleichen Typ",
  "No other device of this type": "Kein anderes Gerät von diesem Typ",
  "Only what you select here is copied. Name, room, links, IDs and keys never are.":
    "Übertragen wird nur, was du hier auswählst. Name, Raum, Verknüpfungen, IDs und Schlüssel nie.",
  "Measured values": "Gemessene Werte",
  "These values belong to one blind and its motor. On another blind they can end a run too early or too late. Only select them if both blinds are the same.":
    "Diese Werte gehören zu einer Jalousie und ihrem Motor. An einer anderen können sie die Fahrt zu früh oder zu spät beenden. Wähle sie nur aus, wenn beide Jalousien gleich sind.",
  "Targets": "Ziele",
  "Select all": "Alle auswählen",
  "Select none": "Keine auswählen",
  "{settings} to {devices}": "{settings} auf {devices}",
  "Write": "Schreiben",
  "Try again later": "Später nachholen",
  "Change selection": "Auswahl ändern",
  "Write to these devices now?": "Jetzt auf diese Geräte schreiben?",
  "The present state of all these devices is saved first, so you can undo this.":
    "Zuerst wird der jetzige Stand all dieser Geräte gesichert, damit du es rückgängig machen kannst.",
  "Has these values already.": "Hat diese Werte schon.",
  "What is open could not be reached by radio. If you go on, the page remembers it and you can try again later.":
    "Was offen ist, war per Funk nicht erreichbar. Wenn du weitermachst, merkt sich die Seite das, und du kannst es später nachholen.",
  "What is open is not written. The page remembers it: check again later.":
    "Was offen ist, ist nicht geschrieben. Die Seite merkt es sich: Prüfe später noch einmal.",
  "These devices have not confirmed all copied settings yet. The check first shows what is still different.":
    "Diese Geräte haben noch nicht alle übertragenen Einstellungen bestätigt. Prüfen zeigt dir zuerst, was noch abweicht.",
  "Do not try again: {name}": "Nicht mehr nachholen: {name}",
  "Loading the devices …": "Geräte werden geladen …",
  "No gateway is connected right now.": "Gerade ist kein Gateway verbunden.",
  "Template": "Vorlage",
  "Which actuator is set up the way you want it? Only its settings are read.":
    "Welcher Aktor ist so eingestellt, wie du es willst? Es werden nur seine Einstellungen gelesen.",
  "Another template": "Andere Vorlage",
  "Use as template: {name}": "Als Vorlage nehmen: {name}",
  "Select settings and targets": "Einstellungen und Ziele auswählen",
  "There are no two actuators of the same type on this gateway.": "An diesem Gateway gibt es keine zwei Aktoren vom gleichen Typ.",
};

const KINDS = ["copy_read", "copy_check", "copy_restore"];

export class SettingsCopyView {
  /** ``kit`` holds the building blocks of the page: el, t, count, badge and title. */
  constructor(page, kit) {
    this._page = page;
    this._kit = kit;
    const { el, t } = kit;
    this._search = el("input", { type: "search", placeholder: t("Search for a device or room"), oninput: () => this.filter() });
    this._search.setAttribute("aria-label", t("Search for a device or room"));
    this._entry = null;
    // The job whose template was taken over last; each one only once.
    this._adopted = null;
    this._reset();
  }

  /** Begin at a gateway with something open, unless a choice was already made. */
  open() {
    this.refresh();
    if (!this._read && !this._template) this._entry = null;
  }

  /** Ask for the devices again: names and devices can have changed since. */
  refresh() {
    this._devices = null;
    this._request = null;
    this._failed = false;
  }

  /** Start over with the choice of a template. */
  _reset() {
    this.refresh();
    this._template = null;
    this._startOver();
  }

  _startOver() {
    this._read = null;
    this._settings = new Set();
    this._targets = new Set();
    this._keep = null;
    this._search.value = "";
  }

  /** The job of this view that is still to be shown. */
  get _job() {
    const job = this._page._job;
    return job && KINDS.includes(job.kind) && job.id !== this._page._closedJob ? job : null;
  }

  /** Take over what a finished job has read; also after the page was loaded again. */
  _takeOver(job) {
    if (job?.kind !== "copy_read" || job.state !== "done" || this._adopted === job.id) return;
    const { entry_id: entry, template, settings } = job.result;
    if (!this._page._loaded.some((gateway) => gateway.entry_id === entry)) return;
    this._adopted = job.id;
    // The same template was read again: what was chosen stays chosen.
    const keep = this._entry === entry && this._template === template ? this._keep : null;
    this._startOver();
    if (this._entry !== entry) this.refresh();
    this._read = { ...job.result, id: job.id };
    this._entry = entry;
    this._template = template;
    // Measured values only on purpose.
    for (const { key, measured } of settings) if (keep ? keep.settings.has(key) : !measured) this._settings.add(key);
    if (keep) this._targets = keep.targets;
  }

  /** Like the page does it; the reason of a refusal is at the top. */
  async _run(action) {
    await this._page._run(action);
    if (this._page._message) window.scrollTo(0, 0);
  }

  _readTemplate() {
    return this._run(() => this._page._ws("copy_read", { entry_id: this._entry, template: this._template }));
  }

  _load() {
    const entry = this._entry;
    if (this._devices || this._request === entry) return;
    this._request = entry;
    this._page._run(async () => {
      try {
        const devices = await this._page._ws("copy_devices", { entry_id: entry });
        if (this._entry === entry) this._devices = devices.sort((a, b) => a.name.localeCompare(b.name));
      } catch (err) {
        if (this._entry === entry) {
          this._failed = true;
          throw err;
        }
      } finally {
        this._page._render();
      }
    });
  }

  _same(device) {
    return this._devices.filter((other) => other.id !== device.id && other.type === device.type && other.writable);
  }

  // -- rendering ------------------------------------------------------------

  render() {
    const { el, t } = this._kit;
    const page = this._page;
    this._rows = null;
    this._foot = null;
    const job = this._job;
    this._takeOver(job);
    // The next step begins at the top, not where the last button was.
    const step = `${job?.id} ${job?.state}`;
    if (this._step !== undefined && this._step !== step) window.scrollTo(0, 0);
    this._step = step;
    if (job && !(job.kind === "copy_read" && job.state === "done")) return [this._jobCard(job)];
    const loaded = page._loaded;
    if (!loaded.length) return [page._note("warn", t("No gateway is connected right now."))];
    if (!loaded.some((gateway) => gateway.entry_id === this._entry)) {
      const { copies = {} } = page._info;
      this._entry = (loaded.find((gateway) => copies[gateway.entry_id]) || loaded[0]).entry_id;
      this._reset();
    }
    if (!this._failed) this._load();
    const busy = page._busy && page._note("info", t("Another job is running right now."));
    if (!this._devices) {
      return [busy, this._open(), this._gateways(), this._failed
        ? el("div", {}, page._button(t("Refresh"), () => { this.refresh(); page._render(); }, { name: "mdi:refresh" }))
        : el("p", { className: "muted" }, t("Loading the devices …"))];
    }
    const source = this._read && this._devices.find((device) => device.id === this._read.template);
    return source ? [busy, ...this._choice(source)] : [busy, this._open(), ...this._templates()];
  }

  _steps(now) {
    const { t } = this._kit;
    return this._page._steps([t("Template"), t("Select"), t("Check"), t("Write")], now);
  }

  _gateways() {
    return this._page._gatewaySelect(this._entry, (value) => {
      this._entry = value;
      this._adopted = this._page._job?.id;
      this._reset();
      this._page._render();
    });
  }

  _row(type, device, checked, disabled, text, label, onchange) {
    const { el } = this._kit;
    const mark = el("input", { type, name: `copy-${type}`, checked, disabled, onchange: () => onchange(mark.checked) });
    mark.setAttribute("aria-label", label);
    const row = el("label", { className: `device${disabled ? " missing" : ""}` }, mark,
      el("span", { className: "tight" }, el("span", {}, device.name), text && el("span", { className: "muted" }, text)));
    const box = el("div", {}, row);
    box.dataset.key = `copy-${device.id}`;
    box.dataset.text = `${device.name} ${device.id}`.toLowerCase();
    return box;
  }

  _templates() {
    const { el, t } = this._kit;
    const page = this._page;
    const shared = this._devices.some((device) => this._same(device).length);
    this._rows = shared ? this._devices.map((device) => {
      const others = this._same(device).length;
      return this._row("radio", device, this._template === device.id, page._busy || !others,
        [device.type, others ? t("{number} of the same type", { number: others }) : t("No other device of this type")].join(" · "),
        t("Use as template: {name}", { name: device.name }), () => { this._template = device.id; this.filter(); });
    }) : [];
    const read = page._button(t("Read settings"), () => this._readTemplate(), { primary: true, name: "mdi:magnify" });
    this._foot = () => { read.disabled = page._busy || !this._template; };
    return [
      el("section", { className: "card stack" }, el("h2", {}, t("Copy settings")), this._steps(0), this._gateways(),
        el("p", {}, t("Which actuator is set up the way you want it? Only its settings are read.")),
        !shared && page._note("info", t("There are no two actuators of the same type on this gateway.")),
        this._rows.length > 8 && this._search,
        el("div", { className: "list" }, ...this._rows)),
      shared && el("div", { className: "foot" }, el("span", {}), read),
    ];
  }

  _setting(setting) {
    const { el } = this._kit;
    const mark = el("input", { type: "checkbox", checked: this._settings.has(setting.key), disabled: this._page._busy, onchange: () => {
      if (mark.checked) this._settings.add(setting.key);
      else this._settings.delete(setting.key);
      this.filter();
    } });
    const row = el("label", { className: "device" }, mark, el("span", { className: "tight" },
      el("span", {}, setting.name), el("span", { className: "muted" }, setting.value)));
    row.dataset.key = `setting-${setting.key}`;
    return row;
  }

  _choice(source) {
    const { el, t, count } = this._kit;
    const page = this._page;
    const { settings } = this._read;
    const measured = settings.filter((setting) => setting.measured);
    const plain = settings.filter((setting) => !setting.measured);
    const targets = this._same(source);
    // One that was deleted meanwhile must not stay chosen unseen.
    for (const id of [...this._targets]) if (!targets.some((device) => device.id === id)) this._targets.delete(id);
    this._rows = targets.map((device) => this._row("checkbox", device, this._targets.has(device.id), page._busy, null,
      t("Select {name}", { name: device.name }), (on) => {
        if (on) this._targets.add(device.id);
        else this._targets.delete(device.id);
        this.filter();
      }));
    const all = page._button("", () => {
      // Only what the search shows: nothing is chosen unseen.
      const shown = targets.filter((device, index) => !this._rows[index].hidden);
      const every = shown.every((device) => this._targets.has(device.id));
      for (const device of shown) {
        if (every) this._targets.delete(device.id);
        else this._targets.add(device.id);
      }
      // Without rendering, which would lose the focus: the button has another text now.
      targets.forEach((device, index) => { this._rows[index].querySelector("input").checked = this._targets.has(device.id); });
      this.filter();
    }, { plain: true, disabled: page._busy });
    // Measured values are not part of it: they are chosen one by one.
    const plainRows = plain.map((setting) => this._setting(setting));
    const allPlain = () => plain.every((setting) => this._settings.has(setting.key));
    const every = page._button("", () => {
      const on = !allPlain();
      plain.forEach(({ key }, index) => {
        if (on) this._settings.add(key);
        else this._settings.delete(key);
        plainRows[index].querySelector("input").checked = on;
      });
      this.filter();
    }, { plain: true, disabled: page._busy });
    const text = el("span", {});
    const check = page._button(t("Check"), () => this._check(), { primary: true, name: "mdi:magnify" });
    this._foot = () => {
      const shown = targets.filter((device, index) => !this._rows[index].hidden);
      all.textContent = t(shown.length && shown.every((device) => this._targets.has(device.id)) ? "Select none" : "Select all");
      every.textContent = t(allPlain() ? "Select none" : "Select all");
      const ready = this._settings.size && this._targets.size;
      text.textContent = ready ? t("{settings} to {devices}", { settings: count(this._settings.size, "setting", "settings"),
        devices: count(this._targets.size, "device", "devices") }) : t("Select settings and targets");
      check.disabled = page._busy || !ready;
    };
    return [
      el("section", { className: "card stack" }, el("h2", {}, t("Copy settings")), this._steps(1),
        el("h3", {}, `${t("Template")}: ${this._read.name}`),
        el("div", { className: "row" },
          page._button(t("Read again"), () => {
            this._keep = { settings: this._settings, targets: this._targets };
            this._readTemplate();
          }, { disabled: page._busy, name: "mdi:refresh" }),
          page._button(t("Another template"), () => { this._startOver(); this._template = null; page._closedJob = page._job?.id; page._render(); },
            { plain: true, disabled: page._busy })),
        el("p", { className: "muted" }, t("Only what you select here is copied. Name, room, links, IDs and keys never are.")),
        plain.length > 0 && el("div", { className: "row" }, el("h3", { style: "flex: 1" }, t("Settings")), every),
        plain.length > 0 && el("div", { className: "list" }, ...plainRows),
        measured.length > 0 && el("div", { className: "stack" }, el("h3", {}, t("Measured values")),
          page._note("warn", t("These values belong to one blind and its motor. On another blind they can end a run too early or too late. Only select them if both blinds are the same.")),
          el("div", { className: "list" }, ...measured.map((setting) => this._setting(setting))))),
      el("section", { className: "card stack" },
        el("div", { className: "row" }, el("h2", { style: "flex: 1" }, t("Targets")), all),
        targets.length > 8 && this._search,
        el("div", { className: "list" }, ...this._rows)),
      el("div", { className: "foot" }, text, check),
    ];
  }

  /** The state before writing is encrypted, so a password has to be set first. */
  _withKey(action) {
    const info = this._page._info;
    if (info.key && !info.key.unreadable) return this._run(action);
    return this._page._passwordDialog(info.key ? "reset" : "set", () => this._run(action));
  }

  _check() {
    const known = this._read.settings.map((setting) => setting.key).filter((key) => this._settings.has(key));
    return this._withKey(() => this._page._ws("copy_check", { read_id: this._read.id, settings: known, targets: [...this._targets] }));
  }

  // -- jobs -----------------------------------------------------------------

  _jobCard(job) {
    const { el, t, title } = this._kit;
    const page = this._page;
    const step = { copy_read: 0, copy_check: 2, copy_restore: 3 }[job.kind];
    const parts = page._jobState(job) || [...page._gatewayResult(job, false, t("Has these values already."), t(job.kind === "copy_check"
        ? "What is open could not be reached by radio. If you go on, the page remembers it and you can try again later."
        : "What is open is not written. The page remembers it: check again later.")), page._undoHint(job), page._log(job)];
    if (job.state !== "running") {
      const done = job.kind === "copy_check" && job.state === "done";
      const changes = done && job.result.devices.some((device) => device.changes.length);
      const silent = done && !changes && job.result.devices.some((device) => device.open.length);
      const gateway = page._info.gateways.find((entry) => entry.entry_id === job.result?.entry_id);
      const again = () => { page._closedJob = job.id; page._render(); };
      if ((changes || silent) && gateway && !gateway.writes_allowed) {
        parts.push(page._note("warn", t("Turn on write access first: Settings > Devices & services > {title} > Configure > Write access to device settings.", { title })));
      }
      const blocked = page._busy || !gateway?.loaded || !gateway.writes_allowed;
      parts.push(el("div", { className: "row" },
        changes && page._button(t("Write"), () => this._write(job, gateway), { primary: true, disabled: blocked, name: "mdi:upload-network" }),
        silent && page._button(t("Try again later"), () => this._send(job), { primary: true, disabled: blocked, name: "mdi:clock-outline" }),
        page._button(t(job.kind !== "copy_restore" && this._read ? "Change selection" : "Close"), () => {
          if (job.kind === "copy_restore") {
            this._startOver();
            this._template = null;
          }
          again();
        }, { plain: changes || silent })));
    }
    return el("section", { className: "card stack" }, el("h2", {}, t("Copy settings")), this._steps(step), ...parts);
  }

  _send(job) {
    return this._run(() => this._page._ws("gateway_restore", { check_id: job.id }));
  }

  _write(job, gateway) {
    const { t } = this._kit;
    this._page._confirm(t("Write to these devices now?"), [
      t("To: {gateway}", { gateway: gateway.title }),
      job.result.devices.filter((device) => device.changes.length).map((device) => device.name).join(", "),
      t("The present state of all these devices is saved first, so you can undo this."),
      t("The checked values go to these devices by radio. Wrong values can change how they behave."),
    ], t("Write"), () => this._send(job));
  }

  /** What has not arrived yet, to try again or to give up on. */
  _open() {
    const { el, t, badge } = this._kit;
    const page = this._page;
    const open = page._info.copies?.[this._entry] || [];
    return open.length > 0 && el("section", { className: "card stack" },
      el("div", { className: "head" }, badge("mdi:progress-wrench", "warn"),
        el("div", { className: "tight" }, el("h2", {}, t("Still open")),
          el("p", { className: "muted" }, t("These devices have not confirmed all copied settings yet. The check first shows what is still different.")))),
      el("div", { className: "list" }, ...open.map((device) => el("div", { className: "head" },
        el("div", { className: "tight" }, el("span", {}, device.name), el("span", { className: "muted" }, device.settings.join(" · "))),
        page._iconButton("mdi:close", t("Do not try again: {name}", { name: device.name }), () => page._run(async () => {
          await page._ws("copy_forget", { entry_id: this._entry, devices: [device.id] });
          await page._refresh();
        }), page._busy)))),
      el("div", {}, page._button(t("Check what is open"), () => {
        this._startOver();
        this._withKey(() => page._ws("copy_check_open", { entry_id: this._entry, devices: open.map((device) => device.id) }));
      }, { disabled: page._busy, name: "mdi:magnify" })));
  }

  /** Apply the search and the number of chosen devices without rendering. */
  filter() {
    if (!this._rows) return;
    const text = this._search.value.trim().toLowerCase();
    for (const row of this._rows) row.hidden = this._rows.length > 8 && !row.dataset.text.includes(text);
    this._foot?.();
  }
}
