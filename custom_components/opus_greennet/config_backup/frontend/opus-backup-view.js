/** Backup tab: building blocks, rendering. */

/** Files of this page, with the same mark of the version. */
const partOfPage = (name) => { const url = new URL(name, import.meta.url); url.search = new URL(import.meta.url).search; return url.href; };
const {
  CHECKS, COPY, FOCUSABLE, HISTORY, ICONS, LINKS, LIST_LENGTH, PARTS, PROJECT, REPLACE, SETUP, SHEET, TITLE, badge,
  count, el, firmware, focusKey, icon, inLine, inText, made, t, version, when,
} = await import(partOfPage("opus-backup-tools.js"));

export const withView = (Base) => class extends Base {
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

  /** What is missing for writing, with the way there. */
  _accessNote() {
    return this._note("warn",
      el("p", {}, t("Turn on write access first: Settings > Devices & services > {title} > Configure > Write access to device settings.", { title: TITLE })),
      el("div", {}, this._button(t("Open settings"), () => this._navigate("/config/integrations/integration/opus_greennet"))));
  }

  _switch(title, text, checked, onchange, disabled = false) {
    const input = el("input", { type: "checkbox", checked, disabled });
    input.setAttribute("role", "switch");
    if (onchange) input.addEventListener("change", () => onchange(input.checked));
    return el("label", { className: "switch" }, el("span", { className: "tight" }, el("span", {}, title),
      text && el("span", { className: "muted" }, text)), input);
  }

  /** A gateway that was chosen instead of the saved one stays visible. */
  _gatewaySelect(selected, onchange, always = false) {
    const gateways = this._info.gateways.filter((gateway) => gateway.loaded || gateway.entry_id === selected);
    if (gateways.length < (selected && !always ? 2 : 1)) return null;
    const box = el("select", { onchange: (event) => onchange(event.target.value) },
      !selected && el("option", { value: "", selected: true, disabled: true }, t("Compare with a gateway …")),
      ...gateways.map((gateway) => el("option", { value: gateway.entry_id,
        selected: gateway.entry_id === selected }, gateway.title)));
    box.setAttribute("aria-label", "Gateway");
    return box;
  }

  /** A <details> that keeps its state over rendering. */
  _fold(key, title, ...content) {
    const box = el("details", { open: this._unfolded.has(key) }, el("summary", {}, title), ...content);
    box.dataset.key = key;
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
    const key = focused && this._main.contains(focused) ? focusKey(focused) : null;
    const backup = this._info && this._selected ? this._backup : null;
    this._menu.hidden = Boolean(this._selected);
    this._back.hidden = !this._selected;
    this._tabs.hidden = Boolean(this._selected);
    this._heading.textContent = this._selected === HISTORY ? t("What changed") : this._selected === COPY ? t("Settings and templates") : this._selected === LINKS ? t("Link wall switches") : this._selected === PROJECT ? t("Compare with ConfigTool project")
      : this._selected === SETUP ? t("Set up a new actuator") : this._selected === REPLACE ? t("Replace a broken device") : this._selected === SHEET ? t("Emergency sheet") : !backup ? TITLE : backup.kind === "ha" ? t("Home Assistant backup") : t("Gateway backup");
    const parts = [this._message && this._note(this._message.tone, this._message.text)];
    if (this._info) {
      if (!this._selected) parts.push(...this._home());
      else if (this._selected === HISTORY) {
        parts.push(...(this._history?.render(this._info.backups) || [el("p", { className: "muted waiting" }, t("Loading …"))]));
      }
      else if (this._selected === COPY) {
        parts.push(...(this._copy?.render() || [el("p", { className: "muted waiting" }, t("Loading …"))]));
      }
      else if (this._selected === LINKS) {
        parts.push(...(this._links?.render() || [el("p", { className: "muted waiting" }, t("Loading …"))]));
      }
      else if (this._selected === PROJECT) {
        parts.push(...(this._project?.render(this._info) || [el("p", { className: "muted waiting" }, t("Loading …"))]));
      }
      else if (this._selected === SETUP) {
        parts.push(...(this._setup?.render() || [el("p", { className: "muted waiting" }, t("Loading …"))]));
      }
      else if (this._selected === REPLACE) parts.push(...this._replaceStart());
      else if (this._selected === SHEET) parts.push(...this._sheetStart());
      else if (!backup) {
        parts.push(this._note("warn", t("This backup no longer exists.")),
          el("div", {}, this._button(t("To the overview"), () => this._go(), { primary: true })));
      } else parts.push(...this._detail(backup));
    }
    this._main.replaceChildren(...parts.filter(Boolean));
    this._filter();
    this._copy?.filter();
    this._links?.filter();
    this._setup?.filter();
    const log = this.shadowRoot.querySelector(".log");
    if (log && this._busy) log.scrollTop = log.scrollHeight;
    if (!focused || focused === this.shadowRoot.activeElement) return;
    // Everything else is new: go on with what does the same.
    if (focused.isConnected) focused.focus();
    else [...this._main.querySelectorAll(FOCUSABLE)].find((node) => focusKey(node) === key)?.focus({ preventScroll: true });
  }

  _home() {
    const { gateways, backups } = this._info;
    const latest = (kind) => backups.filter((b) => b.kind === kind && !b.error && !b.uploaded && !b.partial && !b.safety)
      .map((b) => b.stored_at).sort((a, b) => new Date(b) - new Date(a))[0];
    const ha = latest("ha");
    const gateway = latest("gateway");
    return [this._status(ha, gateway), this._homeJob(),
      gateways.length > 0 && el("div", { className: "cards" }, this._haCard(ha), this._gatewayCard(gateway)),
      this._list(), gateways.length > 0 && this._sheetCard(), gateways.length > 0 && this._howCard(), this._storageCard(), this._advanced()];
  }

  _createAll() {
    // Gateways are always encrypted, so the password comes first.
    if (!this._info.key) return this._passwordDialog("set", () => this._createAll());
    return this._run(() => this._ws("create_all", this._wanted()));
  }

  _sheetCard() {
    return el("section", { className: "card" }, el("div", { className: "head", style: "flex-wrap: wrap" }, badge("mdi:printer"),
      el("div", { className: "tight", style: "flex: 1 1 200px" }, el("h2", {}, t("Emergency sheet")),
        el("p", { className: "muted" }, t("All actuators by room and what to do after a total failure, to print or save as PDF. Without keys and passwords."))),
      this._button(t("Open"), () => this._go(SHEET), { name: "mdi:printer" })));
  }

  /** The sheet is made from a gateway backup, usually the newest one. */
  _sheetStart() {
    const backups = this._info.backups.filter((backup) => backup.kind === "gateway" && !backup.error && !backup.safety);
    const back = this._button(t("To the backups"), () => this._go(), { plain: true });
    const intro = [el("div", { className: "head" }, badge("mdi:printer"), el("div", { className: "tight" },
      el("h2", {}, t("Emergency sheet")),
      el("p", { className: "muted" }, t("All actuators by room and what to do after a total failure, to print or save as PDF. Without keys and passwords.")))),
    el("p", {}, t("Print it now and keep it with your papers. You need it when nothing works any more."))];
    if (!backups.length) {
      return [el("section", { className: "card stack" }, ...intro,
        this._note("warn", t("There is no gateway backup yet. The sheet is made from one.")), el("div", {}, back))];
    }
    if (!backups.some((backup) => backup.id === this._sheetBackup)) {
      // The newest complete one that was made here.
      this._sheetBackup = (backups.find((backup) => !backup.partial && !backup.uploaded)
        || backups.find((backup) => !backup.partial) || backups[0]).id;
    }
    // Two gateways are often backed up within the same minute.
    const label = (backup) => [`${this._name(backup)}, ${inText(made(backup))}`, firmware(backup), backup.partial && t("incomplete")].filter(Boolean).join(" · ");
    const labels = backups.map(label);
    const seconds = (backup, index) => (labels.filter((text) => text === labels[index]).length > 1
      ? ` (:${String(new Date(backup.stored_at).getSeconds()).padStart(2, "0")})` : "");
    const box = el("select", { onchange: () => { this._sheetBackup = box.value; } }, ...backups.map((backup, index) =>
      el("option", { value: backup.id, selected: backup.id === this._sheetBackup }, labels[index] + seconds(backup, index))));
    box.setAttribute("aria-label", t("Choose a gateway backup"));
    const show = this._button(t("Show"), () => {
      if (!this._sheetField.value) return this._fail(new Error(t("Enter the password of the backup.")));
      return this._emergencySheet(show, this._sheetBackup, this._sheetField.value);
    }, { primary: true, name: "mdi:printer" });
    return [el("form", { className: "card stack", onsubmit: (event) => { event.preventDefault(); show.click(); } }, ...intro,
      this._info.gateways.length > 1 && this._note("info", t("Every gateway has its own backup and needs its own sheet. The sheet names its gateway.")),
      el("div", { className: "field" }, box), el("div", { className: "field" }, this._sheetField),
      el("div", { className: "row" }, show, back))];
  }

  /** The settings of the backups in one place. */
  _howCard() {
    const { key } = this._info;
    const line = (name, title, text, button) => el("div", { className: "head", style: "flex-wrap: wrap" }, badge(name, "", true),
      el("div", { className: "tight", style: "flex: 1 1 200px" }, el("h3", {}, title), text), button);
    return el("section", { className: "card stack" }, el("h2", {}, t("How backups are made")),
      line("mdi:calendar-clock", t("Automatic"), this._automatic(),
        this._button(t("Change"), () => this._automaticDialog(), { plain: true, disabled: this._busy })),
      line("mdi:lock-outline", t("Password"),
        el("p", { className: "muted" }, t(key && !key.unreadable ? "Set. You only need it to open a backup or to play it back."
          : key ? "The key for gateway backups cannot be read. Set a new password. Backups made before keep the old one."
            : "Not set yet. You set it with the first gateway backup.")),
        key?.unreadable ? this._button(t("Set a new password"), () => this._passwordDialog("reset"), { plain: true, disabled: this._busy })
          : key ? this._button(t("Change"), () => this._passwordDialog("change"), { plain: true, disabled: this._busy })
            : this._button(t("Set a password"), () => this._passwordDialog("set"), { disabled: this._busy })));
  }

  /** What is rarely needed, folded away. */
  _advanced() {
    const line = (name, title, text, button) => el("div", { className: "head", style: "flex-wrap: wrap" }, badge(name, "", true),
      el("div", { className: "tight", style: "flex: 1 1 200px" }, el("h3", {}, title), el("p", { className: "muted" }, text)), button);
    return this._fold("advanced", t("For advanced users"), el("div", { className: "card stack", style: "margin-top: 12px" },
      line("mdi:upload", t("Upload a backup"), t("A backup file you downloaded from this page before."),
        this._button(t("Upload"), () => this._file.click(), { disabled: this._busy })),
      this._info.gateways.length > 0 && line("mdi:file-compare", t("Compare with ConfigTool project"),
        t("Shows what differs between the gateway and a project file of the OPUS ConfigTool."),
        this._button(t("Open"), () => this._go(PROJECT)))));
  }

  /** Replacing a device needs a gateway backup that knows the old one. */
  _replaceStart() {
    const backups = this._info.backups.filter((backup) => backup.kind === "gateway" && !backup.error && !backup.safety);
    return [
      el("section", { className: "card stack" },
        el("div", { className: "head" }, badge("mdi:swap-horizontal"), el("div", { className: "tight" },
          el("h2", {}, t("Replace a broken device")),
          el("p", { className: "muted" }, t("The new device takes over name, settings and links of the old one, and in Home Assistant its place.")))),
        el("ol", { style: "padding-left: 20px; display: grid; gap: 6px" },
          el("li", {}, t("Learn the new device in at the gateway."), " ",
            this._button(t("New here"), () => this._go(SETUP), { plain: true })),
          el("li", {}, t("Open a gateway backup that still holds the old device. You need your password for it.")),
          el("li", {}, t("There, under “Replace an actuator”, choose the old and the new device.")))),
      el("section", { className: "card stack" }, el("h2", {}, t("Choose a gateway backup")),
        backups.length ? el("div", { className: "list" }, ...backups.slice(0, LIST_LENGTH).map((backup) => this._item(backup, true)))
          : this._note("warn", t("There is no gateway backup yet. Without one the page does not know the settings of the old device.")),
        el("div", {}, this._button(t("To the backups"), () => this._go(), { plain: true }))),
    ];
  }

  _status(ha, gateway) {
    const { gateways } = this._info;
    if (!gateways.length) {
      return el("div", { className: "card stack" },
        el("div", { className: "head" }, badge("mdi:lan-disconnect", "warn"), el("div", { className: "tight" },
          el("h1", {}, t("No gateway set up")),
          el("p", { className: "muted" }, t("Your backups are still here. Add the gateway again to use them.")))),
        el("div", {}, this._button(t("Add gateway"), () => this._navigate("/config/integrations/dashboard"),
          { primary: true, name: "mdi:plus" })));
    }
    // The list cannot tell which gateway an encrypted backup belongs to.
    const title = ha && gateway ? t("Backups of Home Assistant and gateways are stored") : ha ? t("Gateway not backed up yet")
      : gateway ? t("Home Assistant not backed up yet") : t("Nothing backed up yet");
    return el("div", { className: "head", style: "flex-wrap: wrap" },
      badge(ha && gateway ? "mdi:shield-check" : "mdi:shield-alert", ha && gateway ? "good" : "warn"),
      el("div", { className: "tight", style: "flex: 1 1 240px" }, el("h1", {}, title),
        ...gateways.map((g) => el("p", { className: "muted" }, el("span", { className: `dot${g.available ? "" : " off"}` }),
          t(g.available ? "{gateway} connected" : "{gateway} not connected", { gateway: g.title }))),
        el("p", { className: "muted" }, t("Home Assistant and every gateway, one after the other. No device is asked by radio."))),
      this._button(t("Back up everything now"), () => this._createAll(), { primary: true, disabled: this._busy, name: "mdi:shield-check" }));
  }

  _last(date) {
    return el("p", { className: "muted" }, date ? t("Last backup {when}", { when: inText(when(date)) }) : t("Never backed up"));
  }

  _haCard(last) {
    return el("section", { className: "card" },
      el("div", { className: "head" }, badge("mdi:home-assistant"),
        el("div", { className: "tight" }, el("h2", {}, "Home Assistant"), this._last(last))),
      el("p", {}, t("Devices, names, areas and labels are always included. Also:")),
      el("div", { className: "row" }, ...Object.entries(PARTS).map(([key, title]) => {
        const on = !this._skip.has(key);
        const chip = el("button", { type: "button", className: "chip", disabled: this._busy, onclick: () => {
          if (on) this._skip.add(key);
          else this._skip.delete(key);
          this._render();
          this.shadowRoot.querySelector(`[data-part=${key}]`)?.focus();
        } }, icon(on ? "mdi:check" : "mdi:plus"), t(title));
        chip.dataset.part = key;
        chip.setAttribute("aria-pressed", String(on));
        return chip;
      })),
      this._switch(t("Only what uses OPUS devices"), null, this._onlyOpus,
        (checked) => { this._onlyOpus = checked; }, this._busy),
      this._info.other_brands && this._switch(t("Places of devices of other brands"), t("Where they are in “My home”. They are not part of OPUS, so this is off at first."),
        Boolean(this._otherBrands), (checked) => { this._otherBrands = checked; }, this._busy),
      el("p", { className: "muted" }, t(this._info.key ? "Encrypted. You need your password to open it."
        : "Not encrypted, because no password is set yet.")),
      el("div", { className: "push" }, this._button(t("Back up now"), () => this._create(),
        { disabled: this._busy, name: "mdi:content-save" })));
  }

  /** What the last look at a gateway found, in a few words. */
  _looked(result) {
    if (result.outcome === "unchanged") return t(result.incomplete ? "nothing changed, the last backup is still incomplete" : "nothing changed");
    if (result.outcome === "failed") return t("failed: {error}", { error: result.error });
    const names = (list) => [...list.slice(0, 3), list.length > 3 && t("{number} more", { number: list.length - 3 })]
      .filter(Boolean).join(", ");
    const [old, now] = result.firmware;
    return [t(result.incomplete ? "backed up, incomplete" : "backed up"),
      now && t("firmware {old}, now {new}", { old, new: now }),
      result.new.length && t("new: {names}", { names: names(result.new) }),
      result.removed.length && t("removed: {names}", { names: names(result.removed) }),
      result.changed.length && t("changed: {names}", { names: names(result.changed) }),
    ].filter(Boolean).join(", ");
  }

  _automatic() {
    const { automatic, gateways } = this._info;
    if (!automatic.enabled) return el("p", { className: "muted" }, t("Automatic backup is off"));
    const { last } = automatic;
    return el("div", { className: "tight" },
      el("p", {}, t("Automatic backup after changes, next look {when}", { when: inText(when(automatic.next)) })),
      ...(last?.results || []).map((result) => el("p", { className: "muted" },
        gateways.length > 1 && `${result.title}: `,
        t("Last look {when}: {result}", { when: inText(when(last.time)), result: this._looked(result) }))));
  }

  /** What the user has not confirmed yet, device by device. */
  _deviations() {
    const { found } = this._info.deviations;
    if (!found.length) return null;
    const confirm = async (devices) => {
      try {
        for (const id of new Set(devices.map((device) => device.entry_id))) {
          await this._ws("confirm_changes", { entry_id: id,
            marks: devices.filter((device) => device.entry_id === id).map((device) => device.mark) });
        }
        this._message = null;
      } catch (err) {
        this._fail(err);
      }
      await this._refresh();
    };
    const button = (text, devices, label) => {
      const made = this._button(text, () => { made.disabled = true; confirm(devices); }, { plain: true });
      if (label) made.setAttribute("aria-label", label);
      return made;
    };
    return el("div", { className: "note warn", role: "status" }, icon(ICONS.warn), el("div", { className: "deviations" },
      el("strong", {}, t("Unexpected changes")),
      el("p", {}, t("This differs from the state you confirmed last. “What changed” shows old and new values if there is a backup from before and after.")),
      ...found.map((device) => el("div", { className: "row" },
        el("div", { className: "tight", style: "flex: 1" }, el("strong", {}, device.name), el("span", {}, device.changes.join("; "))),
        button(t("This is wanted"), [device], t("{name}: this is wanted", { name: device.name })))),
      found.length > 1 && button(t("All of this is wanted"), found)));
  }

  _gatewayCard(last) {
    return el("section", { className: "card" },
      el("div", { className: "head" }, badge("mdi:router-wireless"),
        el("div", { className: "tight" }, el("h2", {}, "Gateway"), this._last(last))),
      el("p", {}, t("Name, room, settings, button links and keys of every device.")),
      el("p", { className: "muted" }, t(this._info.key
        ? "Encrypted. You only need your password to open a backup. Nothing is changed on the gateway."
        : "Encrypted. You set a password once, after that backups need none. Nothing is changed on the gateway.")),
      this._info.key?.unreadable && this._note("warn", t("The key for gateway backups cannot be read. Set a new password. Backups made before keep the old one.")),
      this._deviations(),
      el("div", { className: "push row" },
        this._button(t("Back up gateway"), () => this._gatewayDialog(),
          { disabled: this._busy || !this._loaded.length, name: "mdi:lock" })));
  }

  /** The copies on a network storage of Home Assistant. */
  _storageCard() {
    const { storage_copies: copies, key, backups } = this._info;
    const plain = backups.some((backup) => backup.kind === "ha" && !backup.encryption && !backup.error);
    const { storage, missing, error, running, storage_state: state } = copies;
    const [tone, name, text] = !copies.supported
      ? ["", "mdi:nas", t("Not available here. It needs Home Assistant OS, which connects the network storage.")]
      : !storage ? ["", "mdi:nas", t("Off. Copies every encrypted backup to a network storage that is set up in Home Assistant.")]
        : running ? ["", "mdi:progress-clock", t("Copying to {storage} …", { storage })]
          : error ? ["warn", "mdi:alert", t("Not everything is on {storage}: {error}", { storage, error })]
            : missing ? ["warn", "mdi:alert", t("Not on {storage} yet: {number}", { storage, number: missing })]
              : ["good", "mdi:check", t("All encrypted backups are on {storage}.", { storage })];
    return el("section", { className: "card stack" },
      el("div", { className: "head" }, badge(name, tone), el("div", { className: "tight" },
        el("h2", {}, t("Copy on a network storage")), el("p", { className: "muted", role: "status" }, text))),
      error && storage && !running && state && el("p", { className: "muted" }, state),
      error && storage && el("p", { className: "muted" }, t("Nothing was changed in your backups here. The page tries again on its own.")),
      copies.supported && storage && plain && el("p", { className: "muted" }, t(key
        ? "Older backups that are not encrypted are not copied."
        : "Backups of Home Assistant are not copied, because they are not encrypted without a password.")),
      copies.supported && el("div", { className: "row" },
        this._button(t(storage ? "Change storage" : "Choose storage"), (event) => this._storageDialog(event.currentTarget),
          { plain: Boolean(storage), name: !storage && "mdi:nas" }),
        storage && !key && this._button(t("Set password"), () => this._passwordDialog("set"), { plain: true }),
        storage && this._button(t("Bring back from there"), (event) => this._copiesDialog(event.currentTarget), { plain: true }),
        storage && !running && this._button(t(error || missing > 0 ? "Copy now" : "Check again"), () => this._run(async () => {
          await this._ws("storage_copy");
          await this._refresh();
        }), { name: "mdi:refresh", plain: !(error || missing > 0) })));
  }

  /** Only what Home Assistant lists can be chosen: no path and no credentials here. */
  _storageDialog(button) {
    button.disabled = true;
    return this._run(async () => {
      const storages = await this._ws("storages").finally(() => { button.disabled = false; });
      if (this._dialog.open) return;
      const { storage } = this._info.storage_copies;
      const usable = storages.filter((entry) => entry.usable);
      const others = storages.filter((entry) => !entry.usable);
      const kinds = { cifs: "Samba", nfs: "NFS" };
      const box = el("select", {}, el("option", { value: "" }, t("No copy")),
        ...usable.map(({ name, type }) => el("option", { value: name, selected: name === storage }, `${name} (${kinds[type]})`)),
        // Else the box would show "No copy", and saving it would switch the copies off unasked.
        storage && !usable.some(({ name }) => name === storage) &&
          el("option", { value: storage, selected: true }, t("{storage} (not available)", { storage })));
      box.setAttribute("aria-label", t("Network storage"));
      const why = ({ usage, read_only: readOnly }) => (readOnly ? t("read-only")
        : usage === "backup" ? t("usage “Backup”, only for the backups of Home Assistant itself")
          : t("usage “Media”, which every user can browse"));
      const error = el("div", { className: "note bad", role: "alert", hidden: true }, icon(ICONS.bad), el("div"));
      const save = this._button(t("Save"), async () => {
        save.disabled = true;
        error.hidden = true;
        try {
          await this._ws("storage_set", { storage: box.value || null });
          if (save.isConnected) this._dialog.close();
          this._message = null;
          await this._refresh();
        } catch (err) {
          if (!save.isConnected) return this._fail(err);
          window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
          save.disabled = false;
          error.lastChild.textContent = err.message || t("Unknown error");
          error.hidden = false;
        }
        return undefined;
      }, { primary: true });
      this._show(t("Copy on a network storage"), [
        (usable.length > 0 || storage) && box,
        !usable.length && this._note("info", t("There is no network storage with the usage “Share” yet.")),
        el("p", { className: "muted" }, t("You add one in Home Assistant under Settings > System > Storage. Choose “Share” as the usage.")),
        others.length > 0 && el("div", { className: "tight" }, el("p", { className: "muted" }, t("Cannot be used for this:")),
          el("ul", { className: "muted" }, ...others.map((entry) => el("li", {}, `${entry.name}: ${why(entry)}`)))),
        el("p", { className: "muted" }, t("Every encrypted backup is copied to the folder “opus_greennet_backups” there and checked. If the storage is off, the copy is made up for later. Old automatic backups are tidied up there as well, other files are never touched.")),
        error,
      ], this._button(t("Cancel"), () => this._dialog.close(), { plain: true }),
      (usable.length > 0 || storage) && save);
    });
  }

  _copiesDialog(button) {
    button.disabled = true;
    return this._run(async () => {
      const there = await this._ws("storage_list").finally(() => { button.disabled = false; });
      if (this._dialog.open) return;
      const error = el("div", { className: "note bad", role: "alert", hidden: true }, icon(ICONS.bad), el("div"));
      const fetch = (backup, row) => this._button(t("Bring back"), async (event) => {
        const own = event.currentTarget;
        own.disabled = true;
        error.hidden = true;
        try {
          await this._ws("storage_fetch", { backup_id: backup.id });
          row.lastChild.replaceWith(el("span", { className: "tag" }, t("is here")));
          await this._refresh();
        } catch (err) {
          if (!own.isConnected) return this._fail(err);
          window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
          own.disabled = false;
          error.lastChild.textContent = err.message || t("Unknown error");
          error.hidden = false;
        }
        return undefined;
      });
      this._show(t("Bring back from the network storage"), [
        el("p", { className: "muted" }, there.length
          ? t("These backups are only on the network storage. Bring one back to open it here. It opens with the password it was made with.")
          : t("There is no backup on the network storage that is not here as well.")),
        there.length > 0 && el("div", { className: "list" }, ...there.map((backup) => {
          const row = el("div", { className: "item" }, el("span", { className: "tight", style: "flex: 1" },
            el("span", {}, this._name(backup)), el("span", { className: "muted" }, made(backup))));
          row.append(fetch(backup, row));
          return row;
        })),
        error,
      ], this._button(t("Close"), () => this._dialog.close(), { primary: true }));
    });
  }

  _list() {
    const { backups } = this._info;
    const shown = this._showAll ? backups : backups.slice(0, LIST_LENGTH);
    const comparable = ["ha", "gateway"].some((kind) => backups.filter((b) => b.kind === kind && !b.error && !b.safety).length > 1);
    return el("section", { className: "card stack" },
      el("div", { className: "row" }, el("h2", { style: "flex: 1" }, t("Backups")),
        comparable && this._button(t("What changed"), () => this._go(HISTORY), { name: "mdi:history" })),
      backups.length ? el("div", { className: "list" }, ...shown.map((backup) => this._item(backup)))
        : el("p", { className: "muted" }, t("Your backups will appear here.")),
      backups.length > shown.length && el("div", {}, this._button(t("Show all {number}", { number: backups.length }),
        () => { this._showAll = true; this._render(); }, { plain: true })));
  }

  _summary(backup) {
    if (backup.error) return backup.error;
    if (backup.kind !== "ha") {
      const job = this._job;
      const read = job?.result?.firmware && job.backup_id === backup.id && job.result;
      return inLine([firmware(backup, (this._selected === backup.id && this._opened) || read), t("Encrypted")], " · ");
    }
    const known = backup.encryption ? this._selected === backup.id && this._details : backup;
    if (!known) return t("Encrypted");
    const { devices, helpers, configs } = known.counts;
    const left = known.skipped.length ? t(", without {parts}", { parts: known.skipped.map((key) => t(Object.hasOwn(PARTS, key) ? PARTS[key] : key)).join(t(" and ")) }) : "";
    return `${version(backup, known)} · ${count(devices, "device", "devices")}, ${count(helpers, "helper", "helpers")}, ` +
      `${count(configs, "automation or script", "automations and scripts")}${left}`;
  }

  /** What was checked in the file without its password, and what was not. */
  _checkLine({ check }) {
    const [good, text] = CHECKS[check?.result] || [];
    return text && el("p", { className: "muted" }, good && el("strong", {}, `${t("Checked")} (${inText(when(check.at))}): `), t(text));
  }

  _item(backup, toReplace = false) {
    const open = () => {
      this._replaceWanted = toReplace;
      this._go(backup.id);
    };
    if (toReplace) {
      return el("div", { className: "item", "data-key": backup.id },
        el("button", { type: "button", className: "open", onclick: open }, badge("mdi:router-wireless", "", true),
          el("span", { className: "tight" }, el("span", {}, `${this._name(backup)}, ${inText(made(backup))}`),
            el("span", { className: "muted" }, this._summary(backup))),
          backup.automatic && el("span", { className: "tag" }, t("automatic"))));
    }
    const row = el("div", { className: `item${backup.safety ? " safety" : ""}`, "data-key": backup.id },
      el("button", { type: "button", className: "open", disabled: Boolean(backup.error), onclick: open },
        badge(backup.safety ? "mdi:undo" : backup.kind === "ha" ? "mdi:home-assistant" : "mdi:router-wireless", backup.error ? "bad" : "", true),
        el("span", { className: "tight" }, el("span", {}, `${this._name(backup)}, ${inText(made(backup))}`),
          el("span", { className: "muted" }, this._summary(backup), CHECKS[backup.check?.result]?.[0] && ` · ${t("Checked")}`)),
        backup.safety && el("span", { className: "tag" }, t("before writing")),
        backup.automatic && el("span", { className: "tag" }, t("automatic")),
        backup.partial && el("span", { className: "tag" }, t("incomplete"))),
      backup.safety && !backup.error && this._button(t("Undo"), () => this._go(backup.id), { plain: true }),
      this._iconButton("mdi:download", t("Download"), () => this._download(backup.id)),
      this._iconButton("mdi:delete-outline", t("Delete"), () => this._delete(backup), this._busy));
    const missing = this._unconfirmed(backup);
    return missing ? el("div", {}, row, missing) : row;
  }

  /** Why something of a backup was to reach a device and is not known to have. */
  _openText(undo) {
    return undo ? "This was to be undone. The device has not confirmed it, for example because it was out of reach."
      : "This was to go from the backup to the device. The device has not confirmed it, for example because it was out of reach.";
  }

  /** Below a backup in the list: what is not confirmed, without opening the backup. */
  _unconfirmed(backup) {
    const parts = {};
    for (const devices of Object.values(this._info.open?.[backup.id] || {})) {
      for (const [id, list] of Object.entries(devices)) parts[id] = [...new Set([...(parts[id] || []), ...list])];
    }
    const ids = Object.keys(parts);
    if (!ids.length) return null;
    const names = { name: "Name", settings: t("Settings"), links: t("links") };
    const what = ids.map((id) => `${this._info.open_names?.[id] || id} (${parts[id].map((part) => names[part] || part).join(", ")})`).join(", ");
    const box = this._note("warn", el("strong", {}, t("Not confirmed yet: {what}", { what })),
      el("p", {}, t(this._openText(backup.safety)), " ", t("The page can look what is really still missing. Nothing is written for that.")),
      el("div", { className: "row", style: "margin-top: 8px" },
        this._button(t("See what is missing"), () => this._go(backup.id), { name: "mdi:magnify" }),
        this._button(t("Do not remind me"), () => this._forgetOpen(backup.id, ids, what), { plain: true, disabled: this._busy })));
    box.dataset.key = `open-${backup.id}`;
    box.style.margin = "4px 0 12px";
    return box;
  }

  /** Only the reminder goes: nothing is written to a device. */
  _forgetOpen(id, devices, what) {
    this._confirm(t("Stop reminding you?"), [what,
      t("Nothing changes on the device. The page only forgets that something was not confirmed. The backup stays.")],
    t("Do not remind me"), () => this._run(async () => {
      await this._ws("open_forget", { backup_id: id, devices });
      await this._refresh();
    }));
  }
};
