/**
 * Copy settings of one actuator or a saved template to others, as its own view
 * of the backup page. Templates are made, changed and deleted here as well.
 *
 * The page loads this file when the view is opened and hands over its building
 * blocks. Everything from the gateway is set as text, never as HTML.
 */

/** German texts; the English ones are in the code. */
export const GERMAN = {
  "Source": "Quelle",
  "Read from an actuator": "Von einem Gerät lesen",
  "Select the actuator that is set up the way you want it, then press “Read settings”. That changes nothing.":
    "Wähle das Gerät aus, das so eingestellt ist, wie du es willst, und drücke dann „Einstellungen lesen“. Das ändert nichts.",
  "Select an actuator first": "Wähle zuerst ein Gerät",
  "Read settings": "Einstellungen lesen",
  "Read again": "Neu lesen",
  "Another source": "Andere Quelle",
  "Read the settings of {name}": "Einstellungen lesen von {name}",
  "{number} of the same type": "{number} vom gleichen Typ",
  "No other device of this type": "Kein anderes Gerät von diesem Typ",
  "Saved templates": "Gespeicherte Vorlagen",
  "Settings under a name, for all actuators of one type.": "Einstellungen unter einem Namen, für alle Geräte von einem Typ.",
  "No template yet. Read the settings of an actuator, then press “Save as template”.":
    "Noch keine Vorlage. Lies die Einstellungen eines Geräts und drücke dann „Als Vorlage speichern“.",
  "The templates cannot be read. The Home Assistant log says why.":
    "Die Vorlagen lassen sich nicht lesen. Warum, steht im Home-Assistant-Protokoll.",
  "for {devices} here": "hier für {devices}",
  "no device of this type here": "hier kein Gerät von diesem Typ",
  "Use": "Verwenden",
  "Use the template {name}": "Vorlage {name} verwenden",
  "Change the template {name}": "Vorlage {name} ändern",
  "Delete the template {name}": "Vorlage {name} löschen",
  "Delete the template?": "Vorlage löschen?",
  "Devices keep the settings they got from it.": "Geräte behalten die Einstellungen, die sie daraus haben.",
  "Save as template": "Als Vorlage speichern",
  "The selected settings and the type of device are saved, not its name, room, links, IDs or keys.":
    "Gespeichert werden die ausgewählten Einstellungen und der Gerätetyp, nicht Name, Raum, Verknüpfungen, IDs oder Schlüssel.",
  "Name of the template": "Name der Vorlage",
  "for example “Socket standard”": "zum Beispiel „Steckdose Standard“",
  "Save as": "Speichern als",
  "New template": "Neue Vorlage",
  "Replace: {name}": "Ersetzen: {name}",
  "The template “{name}” is saved.": "Die Vorlage „{name}“ ist gespeichert.",
  "Give the template a name.": "Gib der Vorlage einen Namen.",
  "Change template": "Vorlage ändern",
  "This only changes the template. Nothing is written to a device.": "Das ändert nur die Vorlage. An kein Gerät wird etwas geschrieben.",
  "What you deselect is taken out of the template.": "Was du abwählst, kommt aus der Vorlage heraus.",
  "No device of this type answers right now. You can rename the template and take settings out, but not change values.":
    "Gerade antwortet kein Gerät von diesem Typ. Du kannst die Vorlage umbenennen und Einstellungen herausnehmen, aber keine Werte ändern.",
  "Number": "Zahl",
  "Number for {name}": "Zahl für {name}",
  "Keep {name}": "{name} behalten",
  "{name}: enter a number from {min} to {max}.": "{name}: Gib eine Zahl von {min} bis {max} ein.",
  "Keep at least one setting.": "Behalte mindestens eine Einstellung.",
  "Only what you select here is copied. Name, room, links, IDs and keys never are.":
    "Übertragen wird nur, was du hier auswählst. Name, Raum, Verknüpfungen, IDs und Schlüssel nie.",
  "Measured values": "Gemessene Werte",
  "These values belong to one blind and its motor. On another blind they can end a run too early or too late. Only select them if both blinds are the same.":
    "Diese Werte gehören zu einer Jalousie und ihrem Motor. An einer anderen können sie die Fahrt zu früh oder zu spät beenden. Wähle sie nur aus, wenn beide Jalousien gleich sind.",
  "Targets": "Ziele",
  "There is no other device of this type here. You can save the settings as a template for later.":
    "Hier gibt es kein anderes Gerät von diesem Typ. Du kannst die Einstellungen als Vorlage für später speichern.",
  "Select all": "Alle auswählen",
  "Select none": "Keine auswählen",
  "Select settings and targets first": "Wähle zuerst Einstellungen und Ziele",
  "Select the settings and the devices, then press “Check”. That only compares, nothing is written yet.":
    "Wähle die Einstellungen und die Geräte aus und drücke dann „Prüfen“. Das vergleicht nur, geschrieben wird noch nichts.",
  "{settings} to {devices}": "{settings} auf {devices}",
  "Write": "Schreiben",
  "Nothing is written yet. Look at the values below, then press “Write”.":
    "Es ist noch nichts geschrieben. Sieh dir die Werte unten an und drücke dann „Schreiben“.",
  "Try again later": "Später nachholen",
  "Change selection": "Auswahl ändern",
  "Write to these devices now?": "Jetzt auf diese Geräte schreiben?",
  "The present state of all these devices is saved first, so you can undo this.":
    "Zuerst wird der jetzige Stand all dieser Geräte gesichert, damit du es rückgängig machen kannst.",
  "Has these values already.": "Hat diese Werte schon.",
  "Some values could not be read by radio. If you go on, the page remembers it and you can try again later.":
    "Einige Werte ließen sich per Funk nicht lesen. Wenn du weitermachst, merkt sich die Seite das, und du kannst es später nachholen.",
  "What could not be read is not written. The page remembers it: check again later.":
    "Was sich nicht lesen ließ, ist nicht geschrieben. Die Seite merkt es sich: Prüfe später noch einmal.",
  "These devices have not confirmed all copied settings yet. The check first shows what is still different.":
    "Diese Geräte haben noch nicht alle übertragenen Einstellungen bestätigt. Prüfen zeigt dir zuerst, was noch abweicht.",
  "Do not try again: {name}": "Nicht mehr nachholen: {name}",
  "Loading the devices …": "Geräte werden geladen …",
  "There is no actuator on this gateway.": "An diesem Gateway gibt es kein Gerät mit lesbaren Einstellungen.",
  "No gateway is connected right now.": "Gerade ist kein Gateway verbunden.",
};

const KINDS = ["copy_read", "copy_check", "copy_restore"];

/** Fields for the value of one setting; ``optional`` adds a mark to keep it or not. */
export function settingEditor({ el, t }, setting, optional = true) {
  const { name, raw, range, values, unit } = setting;
  const keep = el("input", { type: "checkbox", checked: true });
  keep.setAttribute("aria-label", t("Keep {name}", { name }));
  const index = values.findIndex((entry) => entry.value === raw);
  const list = values.length > 0 && el("select", { onchange: () => show() },
    ...values.map((entry, number) => el("option", { value: String(number), selected: number === index }, entry.text)),
    (range || index < 0) && el("option", { value: "", selected: index < 0 }, range ? t("Number") : setting.value));
  const number = range && el("input", { type: "number", min: String(range.min), max: String(range.max),
    step: String(range.step || "any"), value: typeof raw === "number" ? String(raw) : "" });
  if (list) list.setAttribute("aria-label", name);
  if (number) number.setAttribute("aria-label", list ? t("Number for {name}", { name }) : name);
  const box = number && el("span", { className: "row", style: "flex-wrap: nowrap" }, number, unit && el("span", { className: "muted" }, unit));
  const show = () => {
    if (box) box.hidden = Boolean(list && list.value !== "");
    for (const field of [list, number]) if (field) field.disabled = !keep.checked;
  };
  keep.addEventListener("change", show);
  show();
  const before = [list && list.value, number && number.value];
  const read = () => {
    // A present value outside the range is not the user's doing.
    if (before[0] === (list && list.value) && before[1] === (number && number.value)) return raw;
    if (list && list.value !== "") return values[Number(list.value)].value;
    if (!number) return raw;
    const value = number.valueAsNumber;
    if (Number.isNaN(value) || value < range.min || value > range.max) {
      throw new Error(t("{name}: enter a number from {min} to {max}.", { name, min: range.min, max: range.max }));
    }
    return value;
  };
  const node = el("div", { className: "stack", style: "gap: 8px; padding: 8px 0" },
    el(optional ? "label" : "div", { className: "head", style: optional ? "cursor: pointer" : "" }, optional && keep, el("span", { className: "tight" }, el("span", {}, name),
      !list && !number && el("span", { className: "muted" }, setting.value))), list, box);
  return { key: setting.key, keep, read, node };
}

export class SettingsCopyView {
  /** ``kit`` holds the building blocks of the page: el, t, count, badge and title. */
  constructor(page, kit) {
    this._page = page;
    this._kit = kit;
    const { el, t } = kit;
    this._search = el("input", { type: "search", placeholder: t("Search for a device or room"), oninput: () => this.filter() });
    this._search.setAttribute("aria-label", t("Search for a device or room"));
    this._entry = null;
    // The job whose settings were taken over last; each one only once.
    this._adopted = null;
    this._reset();
  }

  /** Begin at a gateway with something open, unless a choice was already made. */
  open() {
    this.refresh();
    if (!this._read && !this._source) this._entry = null;
  }

  /** Ask for the devices again: names and devices can have changed since. */
  refresh() {
    this._devices = null;
    this._request = null;
    this._failed = false;
  }

  /** Start over with the choice of a source. */
  _reset() {
    this.refresh();
    this._source = null;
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
    return job && !job.setup && KINDS.includes(job.kind) && job.id !== this._page._closedJob ? job : null;
  }

  /** Take over what a finished job has read; also after the page was loaded again. */
  _takeOver(job) {
    if (job?.kind !== "copy_read" || job.state !== "done" || this._adopted === job.id) return;
    const { entry_id: entry, source } = job.result;
    if (!this._page._loaded.some((gateway) => gateway.entry_id === entry)) return;
    this._adopted = job.id;
    // The same actuator was read again: what was chosen stays chosen.
    const keep = this._entry === entry && this._source === source ? this._keep : null;
    if (this._entry !== entry) this.refresh();
    this._entry = entry;
    this._source = source;
    this._choose({ ...job.result, id: job.id }, keep);
  }

  /** Go on with settings that were read or are in a template. */
  _choose(read, keep = null) {
    this._startOver();
    this._read = read;
    // Measured values only on purpose.
    for (const { key, measured } of read.settings) if (keep ? keep.settings.has(key) : !measured) this._settings.add(key);
    if (keep) this._targets = keep.targets;
  }

  /** Leave the settings that were chosen from; what was read last would come back. */
  _leave() {
    this._startOver();
    this._source = null;
    if (this._page._job?.state !== "running") this._page._closedJob = this._page._job?.id;
  }

  /** Like the page does it; the reason of a refusal is at the top. */
  async _run(action) {
    await this._page._run(action);
    if (this._page._message) window.scrollTo(0, 0);
  }

  _readSource() {
    return this._run(() => this._page._ws("copy_read", { entry_id: this._entry, source: this._source }));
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

  /** What settings of this type can be written to, except the device they are from. */
  _same(type, id) {
    return this._devices.filter((other) => other.id !== id && other.type === type && other.writable);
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
    // Settings of a device that is gone could still be meant, but its type is unknown then.
    const type = this._read && (this._read.type || this._devices.find((device) => device.id === this._read.source)?.type);
    if (type) return [busy, ...this._choice(type)];
    const saved = page._info.templates;
    // Without a template, how to make one comes after the devices.
    return [busy, this._open(), saved?.length > 0 && this._saved(saved), ...this._sources(), saved?.length === 0 && this._saved(saved),
      !saved && page._note("warn", t("The templates cannot be read. The Home Assistant log says why."))];
  }

  _steps(now) {
    const { t } = this._kit;
    return this._page._steps([t("Source"), t("Select"), t("Check"), t("Write")], now);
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

  /** The templates, whatever gateway they were made with. */
  _saved(templates) {
    const { el, t, count } = this._kit;
    const page = this._page;
    return el("section", { className: "card stack" },
      el("div", { className: "tight" }, el("h2", {}, t("Saved templates")),
        el("p", { className: "muted" }, t(templates.length ? "Settings under a name, for all actuators of one type."
          : "No template yet. Read the settings of an actuator, then press “Save as template”."))),
      templates.length > 0 && el("div", { className: "list" }, ...templates.map((template) => {
        const { name } = template;
        const fits = this._same(template.type).length;
        const use = page._button(t("Use"), () => {
          this._leave();
          this._choose({ ...template, template: template.id });
          window.scrollTo(0, 0);
          page._render();
        }, { disabled: page._busy || !fits });
        use.setAttribute("aria-label", t("Use the template {name}", { name }));
        const row = el("div", { className: "item", style: "padding: 8px; flex-wrap: wrap" },
          el("div", { className: "tight", style: "flex: 1 1 200px" }, el("span", {}, name),
            el("span", { className: "muted" }, [template.type, count(template.settings.length, "setting", "settings"),
              fits ? t("for {devices} here", { devices: count(fits, "device", "devices") }) : t("no device of this type here")].join(" · "))),
          use,
          page._iconButton("mdi:pencil-outline", t("Change the template {name}", { name }), () => this._change(template), page._busy),
          page._iconButton("mdi:delete-outline", t("Delete the template {name}", { name }), () => this._delete(template)));
        row.dataset.key = `template-${template.id}`;
        return row;
      })));
  }

  _sources() {
    const { el, t } = this._kit;
    const page = this._page;
    this._rows = this._devices.map((device) => {
      const others = this._same(device.type, device.id).length;
      return this._row("radio", device, this._source === device.id, page._busy,
        [device.type, others ? t("{number} of the same type", { number: others }) : t("No other device of this type")].join(" · "),
        t("Read the settings of {name}", { name: device.name }), () => { this._source = device.id; this.filter(); });
    });
    const text = el("span", {});
    const read = page._button(t("Read settings"), () => this._readSource(), { primary: true, name: "mdi:magnify" });
    this._foot = () => {
      const device = this._devices.find((entry) => entry.id === this._source);
      text.textContent = device ? device.name : t("Select an actuator first");
      read.disabled = page._busy || !device;
    };
    return [
      el("section", { className: "card stack" }, el("h2", {}, t("Read from an actuator")), this._steps(0), this._gateways(),
        el("p", {}, t("Select the actuator that is set up the way you want it, then press “Read settings”. That changes nothing.")),
        !this._rows.length && page._note("info", t("There is no actuator on this gateway.")),
        this._rows.length > 8 && this._search,
        el("div", { className: "list" }, ...this._rows)),
      this._rows.length > 0 && el("div", { className: "foot" }, text, read),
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

  _choice(type) {
    const { el, t, count } = this._kit;
    const page = this._page;
    const { settings } = this._read;
    const measured = settings.filter((setting) => setting.measured);
    const plain = settings.filter((setting) => !setting.measured);
    const targets = this._same(type, this._read.source);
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
    const save = page._button(t("Save as template"), () => this._save(type), { name: "mdi:content-save-outline" });
    this._foot = () => {
      const shown = targets.filter((device, index) => !this._rows[index].hidden);
      all.textContent = t(shown.length && shown.every((device) => this._targets.has(device.id)) ? "Select none" : "Select all");
      every.textContent = t(allPlain() ? "Select none" : "Select all");
      const ready = this._settings.size && this._targets.size;
      text.textContent = ready ? t("{settings} to {devices}", { settings: count(this._settings.size, "setting", "settings"),
        devices: count(this._targets.size, "device", "devices") }) : t("Select settings and targets first");
      save.disabled = page._busy || !this._settings.size;
      check.disabled = page._busy || !ready;
    };
    return [
      el("section", { className: "card stack" },
        el("div", { className: "head" }, el("h2", { style: "flex: 1" }, this._read.name),
          page._button(t("Another source"), () => { this._leave(); page._render(); }, { plain: true, disabled: page._busy })),
        this._steps(1),
        targets.length > 0 && el("p", {}, t("Select the settings and the devices, then press “Check”. That only compares, nothing is written yet.")),
        el("p", { className: "muted" }, t("Only what you select here is copied. Name, room, links, IDs and keys never are.")),
        plain.length > 0 && el("div", { className: "row" }, el("h3", { style: "flex: 1" }, t("Settings")), every),
        plain.length > 0 && el("div", { className: "list" }, ...plainRows),
        measured.length > 0 && el("div", { className: "stack" }, el("h3", {}, t("Measured values")),
          page._note("warn", t("These values belong to one blind and its motor. On another blind they can end a run too early or too late. Only select them if both blinds are the same.")),
          el("div", { className: "list" }, ...measured.map((setting) => this._setting(setting)))),
        !this._read.template && el("div", { className: "row" }, save,
          page._button(t("Read again"), () => {
            this._keep = { settings: this._settings, targets: this._targets };
            this._readSource();
          }, { disabled: page._busy, name: "mdi:refresh", plain: true }))),
      el("section", { className: "card stack" },
        el("div", { className: "row" }, el("h2", { style: "flex: 1" }, t("Targets")), targets.length > 0 && all),
        !targets.length && page._note("info", t("There is no other device of this type here. You can save the settings as a template for later.")),
        targets.length > 8 && this._search,
        el("div", { className: "list" }, ...this._rows)),
      targets.length > 0 && el("div", { className: "foot" }, text, check),
    ];
  }

  // -- templates --------------------------------------------------------------

  /** A dialog that stays open with a message if saving fails. */
  _dialog(title, content, action) {
    const { t } = this._kit;
    const page = this._page;
    const error = page._note("bad", "");
    error.hidden = true;
    const complain = (text) => { error.lastChild.textContent = text; error.hidden = false; };
    const save = page._button(t("Save"), async () => {
      save.disabled = true;
      try {
        const name = await action();
        if (save.isConnected) page._dialog.close();
        await page._refresh();
        page._message = { tone: "good", text: t("The template “{name}” is saved.", { name }) };
        page._render();
        window.scrollTo(0, 0);
      } catch (err) {
        if (!save.isConnected) {
          page._fail(err);
          return;
        }
        window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
        save.disabled = false;
        complain(err.message || t("Unknown error"));
      }
    }, { primary: true });
    page._show(title, [...content, error].filter(Boolean),
      page._button(t("Cancel"), () => page._dialog.close(), { plain: true }), save);
  }

  _nameField(value) {
    const { el, t } = this._kit;
    const field = el("input", { type: "text", value, maxLength: 60, autocomplete: "off", placeholder: t("for example “Socket standard”") });
    return [field, el("label", { className: "tight" }, el("span", { className: "muted" }, t("Name of the template")), field)];
  }

  _nameOf(field) {
    const name = field.value.trim();
    if (!name) throw new Error(this._kit.t("Give the template a name."));
    return name;
  }

  /** Keep the chosen settings, as a new template or instead of one for the same type. */
  _save(type) {
    const { el, t } = this._kit;
    const page = this._page;
    const { id, settings } = this._read;
    const chosen = settings.map((setting) => setting.key).filter((key) => this._settings.has(key));
    const present = (page._info.templates || []).filter((template) => template.type === type);
    const [name, label] = this._nameField("");
    const as = el("select", { onchange: () => {
      name.value = present.find((template) => template.id === as.value)?.name || "";
    } }, el("option", { value: "" }, t("New template")),
    ...present.map((template) => el("option", { value: template.id }, t("Replace: {name}", { name: template.name }))));
    this._dialog(t("Save as template"), [
      el("p", {}, t("The selected settings and the type of device are saved, not its name, room, links, IDs or keys.")),
      el("ul", { className: "values" }, ...settings.filter((setting) => this._settings.has(setting.key)).map((setting) =>
        el("li", { className: "value" }, el("span", { className: "muted" }, setting.name), el("span", {}, setting.value)))),
      present.length > 0 && el("label", { className: "tight" }, el("span", { className: "muted" }, t("Save as")), as),
      label,
    ], async () => {
      const text = this._nameOf(name);
      await page._ws("template_save", { read_id: id, name: text, settings: chosen, ...(as.value && { template_id: as.value }) });
      return text;
    });
    name.focus();
  }

  _change(template) {
    const { el, t } = this._kit;
    const page = this._page;
    return page._run(async () => {
      const opened = await page._ws("template_open", { template_id: template.id });
      const [name, label] = this._nameField(opened.name);
      const editors = opened.settings.map((setting) => settingEditor(this._kit, setting));
      const warn = opened.settings.some((setting) => setting.measured);
      this._dialog(t("Change template"), [
        el("p", {}, t("This only changes the template. Nothing is written to a device.")),
        !opened.known && page._note("info", t("No device of this type answers right now. You can rename the template and take settings out, but not change values.")),
        label,
        el("p", { className: "muted" }, t("What you deselect is taken out of the template.")),
        el("div", { className: "list" }, ...editors.map((editor) => editor.node)),
        warn && page._note("warn", t("These values belong to one blind and its motor. On another blind they can end a run too early or too late. Only select them if both blinds are the same.")),
      ], async () => {
        const text = this._nameOf(name);
        const kept = editors.filter((editor) => editor.keep.checked);
        if (!kept.length) throw new Error(t("Keep at least one setting."));
        await page._ws("template_change", { template_id: template.id, name: text,
          parameters: Object.fromEntries(kept.map((editor) => [editor.key, editor.read()])) });
        return text;
      });
    });
  }

  _delete(template) {
    const { t } = this._kit;
    const page = this._page;
    page._confirm(t("Delete the template?"), [template.name, t("Devices keep the settings they got from it.")], t("Delete"),
      () => page._run(async () => {
        await page._ws("template_delete", { template_id: template.id });
        await page._refresh();
      }), true);
  }

  /** The state before writing is encrypted, so a password has to be set first. */
  _withKey(action) {
    const info = this._page._info;
    if (info.key && !info.key.unreadable) return this._run(action);
    return this._page._passwordDialog(info.key ? "reset" : "set", () => this._run(action));
  }

  _check() {
    const known = this._read.settings.map((setting) => setting.key).filter((key) => this._settings.has(key));
    const chosen = { settings: known, targets: [...this._targets] };
    const { id, template } = this._read;
    return this._withKey(() => (template ? this._page._ws("template_check", { entry_id: this._entry, template_id: template, ...chosen })
      : this._page._ws("copy_check", { read_id: id, ...chosen })));
  }

  // -- jobs -----------------------------------------------------------------

  _jobCard(job) {
    const { el, t, title } = this._kit;
    const page = this._page;
    const step = { copy_read: 0, copy_check: 2, copy_restore: 3 }[job.kind];
    const parts = page._jobState(job) || [job.kind === "copy_restore" && page._writtenHead(job), ...page._gatewayResult(job, false, t("Has these values already."), t(job.kind === "copy_check"
        ? "Some values could not be read by radio. If you go on, the page remembers it and you can try again later."
        : "What could not be read is not written. The page remembers it: check again later.")), page._undoHint(job), page._log(job)];
    if (job.state !== "running") {
      const done = job.kind === "copy_check" && job.state === "done";
      const changes = done && job.result.devices.some((device) => device.changes.length);
      const silent = done && !changes && job.result.devices.some((device) => device.open.length);
      const gateway = page._info.gateways.find((entry) => entry.entry_id === job.result?.entry_id);
      const again = () => { page._closedJob = job.id; page._render(); };
      if ((changes || silent) && gateway && !gateway.writes_allowed) {
        parts.push(page._note("warn", t("Turn on write access first: Settings > Devices & services > {title} > Configure > Write access to device settings.", { title })));
      }
      if (changes) parts.unshift(el("p", {}, t("Nothing is written yet. Look at the values below, then press “Write”.")));
      const blocked = page._busy || !gateway?.loaded || !gateway.writes_allowed;
      parts.push(el("div", { className: "row" },
        changes && page._button(t("Write"), () => this._write(job, gateway), { primary: true, disabled: blocked, name: "mdi:upload-network" }),
        silent && page._button(t("Try again later"), () => this._send(job), { primary: true, disabled: blocked, name: "mdi:clock-outline" }),
        page._button(t(job.kind !== "copy_restore" && this._read ? "Change selection" : "Close"), () => {
          if (job.kind === "copy_restore") this._leave();
          again();
        }, { plain: changes || silent })));
    }
    return el("section", { className: "card stack" }, el("h2", {}, this._read?.name || t("Settings and templates")), this._steps(step), ...parts);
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
        el("div", { className: "tight" }, el("h2", {}, t("Not confirmed yet")),
          el("p", { className: "muted" }, t("These devices have not confirmed all copied settings yet. The check first shows what is still different.")))),
      el("div", { className: "list" }, ...open.map((device) => el("div", { className: "head" },
        el("div", { className: "tight" }, el("span", {}, device.name), el("span", { className: "muted" }, device.settings.join(" · "))),
        page._iconButton("mdi:close", t("Do not try again: {name}", { name: device.name }), () => page._run(async () => {
          await page._ws("copy_forget", { entry_id: this._entry, devices: [device.id] });
          await page._refresh();
        }), page._busy)))),
      el("div", {}, page._button(t("See what is missing"), () => {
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
