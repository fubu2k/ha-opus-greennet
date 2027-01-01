/** Backup tab: dialogs, actions. */

/** Files of this page, with the same mark of the version. */
const partOfPage = (name) => { const url = new URL(name, import.meta.url); url.search = new URL(import.meta.url).search; return url.href; };
const {
  COPY_URL, GERMAN, HISTORY_URL, ICONS, LINKS_URL, MAX_UPLOAD, PROJECT_URL, SETUP_URL, TITLE, VIEW_URL, badge, count,
  el, firmware, icon, inLine, inText, languageQuery, made, t, version, when,
} = await import(partOfPage("opus-backup-tools.js"));

export const withActions = (Base) => class extends Base {
  // -- dialogs --------------------------------------------------------------

  _show(title, content, ...buttons) {
    this._dialog.replaceChildren(el("div", { className: "stack" }, el("h2", {}, title), ...content,
      el("div", { className: "row end" }, ...buttons)));
    this._dialog.setAttribute("aria-label", title);
    if (!this._dialog.open) this._dialog.showModal();
  }

  _confirm(title, lines, label, action, danger = false) {
    this._show(title, lines.map((line) => el("p", {}, line)),
      this._button(t("Cancel"), () => this._dialog.close(), { plain: true }),
      this._button(label, () => { this._dialog.close(); action(); }, { primary: !danger, danger }));
  }

  _help() {
    this._show(t("In short"), [
      el("div", { className: "tight" }, el("h3", {}, "Home Assistant"),
        el("p", { className: "muted" }, t("Names, areas, helpers, automations and dashboards around your OPUS devices. You need it when the gateway was deleted or replaced in Home Assistant."))),
      el("div", { className: "tight" }, el("h3", {}, "Gateway"),
        el("p", { className: "muted" }, t("What the gateway knows about each device. You need it when a device was deleted there. Name, settings and buttons come back. You set room, heating calendar and repeater by hand."))),
      el("div", { className: "tight" }, el("h3", {}, t("Device deleted in the gateway?")),
        el("ol", { className: "muted" },
          el("li", {}, t("Learn it in again: at the gateway in Home Assistant press “Start learn mode”, then press the learn button on the device.")),
          el("li", {}, t("Open the gateway backup, select the device, check it and write it back.")),
          el("li", {}, t("Restore the Home Assistant backup."))),
        el("p", { className: "muted" }, t("For another device in its place, use “Replace an actuator” in the opened backup."))),
      el("div", { className: "tight" }, el("h3", {}, t("Page gone?")),
        el("p", { className: "muted" }, t("It is there as long as a gateway is set up. If you deleted the gateway, add it again. Your backups are kept."))),
      this._info && el("p", { className: "muted" }, t("Stored in: {folder}", { folder: this._info.folder })),
    ], this._button(t("Close"), () => this._dialog.close(), { primary: true }));
  }

  /**
   * Set the password once ("set"), change it ("change") or start over after
   * it was forgotten ("reset"). Nothing typed here is kept after the dialog.
   */
  _passwordDialog(mode, then) {
    const current = mode === "change" && this._passwordField(t("Current password"), "current-password");
    const first = this._passwordField(t("New password"), "new-password");
    const second = this._passwordField(t("Repeat password"), "new-password");
    const kept = mode !== "change" && this._switch(t("I have written the password down"), null, false);
    const error = el("div", { className: "note bad", role: "alert", hidden: true }, icon(ICONS.bad), el("div"));
    const complain = (text) => { error.lastChild.textContent = text; error.hidden = false; };
    const save = this._button(t(mode === "change" ? "Change password" : "Set password"), async () => {
      const password = first.value;
      if (current && !current.value) return complain(t("Enter the current password."));
      if (password.length < this._info.min_password_length) {
        return complain(t("At least {number} characters, please.", { number: this._info.min_password_length }));
      }
      if (password !== second.value) return complain(t("The passwords do not match."));
      if (kept && !kept.querySelector("input").checked) return complain(t("Write the password down first."));
      save.disabled = true;
      try {
        const result = current
          ? await this._ws("key_change", { current_password: current.value, new_password: password })
          : await this._ws("key_set", { password, replace: mode === "reset" });
        const text = !result ? t("The password is set.")
          : [t("The password is changed."),
            result.changed && t("Backups with the new password: {number}.", { number: result.changed }),
            result.kept && t("Backups that keep another password: {number}.", { number: result.kept }),
          ].filter(Boolean).join(" ");
        // It may have been closed meanwhile, or show something else.
        if (save.isConnected) this._dialog.close();
        await this._refresh();
        this._message = { tone: "good", text };
        if (then && this._info.key) then();
        else this._render();
      } catch (err) {
        if (!save.isConnected) return this._fail(err);
        window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
        save.disabled = false;
        complain(err.message || t("Unknown error"));
      }
      return undefined;
    }, { primary: mode !== "reset", danger: mode === "reset" });
    const title = { set: t("Set a password"), change: t("Change password"), reset: t("Start over with a new password") }[mode];
    this._show(title, [
      mode === "set" && el("p", {}, t("You set this password once. After that backups run without it. You need it to open a backup or to write one back.")),
      mode === "change" && el("p", {}, t("The backups stored here get the new password. Files you downloaded keep the old one.")),
      mode === "change" && this._info.storage_copies.storage && el("p", {}, t("Copies on the network storage are renewed. Those that are only there keep the old password.")),
      mode === "reset" && this._note("bad", t("The backups made so far keep the old password. Without it they cannot be opened again.")),
      current, first, second,
      mode !== "change" && this._note("warn", t("Without this password no backup can be opened again. Nobody can reset it, and it is not stored anywhere. Write it down or keep it in a password manager.")),
      !window.isSecureContext && this._note("warn", t("Without HTTPS the password crosses your network unencrypted. Use one that you use nowhere else.")),
      kept, error,
      mode === "change" && this._button(t("Forgot the password?"), () => this._passwordDialog("reset"), { plain: true }),
    ], this._button(t("Cancel"), () => this._dialog.close(), { plain: true }), save);
    (current || first).focus();
  }

  _gatewayDialog() {
    if (!this._info.key) return this._passwordDialog("set", () => this._gatewayDialog());
    const radio = this._switch(t("Thorough backup"),
      t("Queries actuators and heating zones by radio, including repeaters and heating calendars. Takes a few minutes."), false);
    const gateways = this._loaded;
    const target = this._gatewaySelect(gateways[0].entry_id, () => {});
    const error = el("div", { className: "note bad", role: "alert", hidden: true }, icon(ICONS.bad), el("div"));
    const complain = (text) => { error.lastChild.textContent = text; error.hidden = false; };
    const save = this._button(t("Back up"), async () => {
      save.disabled = true;
      try {
        await this._ws("gateway_create", { entry_id: target ? target.value : gateways[0].entry_id,
          radio: radio.querySelector("input").checked });
        this._message = null;
        // It may have been closed meanwhile, or show something else.
        if (save.isConnected) this._dialog.close();
      } catch (err) {
        if (!save.isConnected) return this._fail(err);
        window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
        save.disabled = false;
        complain(err.message || t("Unknown error"));
      }
      return undefined;
    }, { primary: true });
    this._show(t("Back up gateway"), [
      target,
      !target && this._info.gateways.length > 1
        && el("p", {}, t("Only {gateway} is loaded in Home Assistant and will be backed up.", { gateway: gateways[0].title })),
      el("p", { className: "muted" }, t("The backup is encrypted. You only need your password to open it.")),
      radio, error,
    ], this._button(t("Cancel"), () => this._dialog.close(), { plain: true }), save);
    return undefined;
  }

  _automaticDialog() {
    if (!this._info.key) return this._passwordDialog("set", () => this._automaticDialog());
    const { automatic } = this._info;
    const on = this._switch(t("Back up after changes"),
      t("There is no fixed schedule. A backup is only made if something was changed on the gateway:"),
      automatic.enabled);
    const reasons = el("div", { className: "tight" },
      el("ul", { className: "muted" }, ...["a device is new", "a device was removed",
        "name, room, settings, links or repeater mode of a device were changed", "the gateway has another firmware",
      ].map((text) => el("li", {}, t(text)))),
      el("p", { className: "muted" }, t("If nothing was changed, nothing is backed up.")));
    const warn = this._switch(t("Warn about unexpected changes"),
      t("Tells you if a device is new or missing, or if its name, room, settings or links are not as you confirmed them. What you change on this page counts as wanted. When you switch it on, the present state counts as confirmed."),
      this._info.deviations.enabled, null, !automatic.enabled);
    const [enabled, warned] = [on, warn].map((row) => row.querySelector("input"));
    // It compares what the nightly look reads, so it needs that one.
    enabled.addEventListener("change", () => { warned.disabled = !enabled.checked; });
    const at = el("input", { type: "time", value: automatic.at, required: true });
    const number = (value, min, max) => el("input", { type: "number", value, min, max, step: 1, required: true,
      onchange: () => { name(); preview(); } });
    const last = number(automatic.keep_last, 1, 50);
    const months = number(automatic.keep_months, 0, 24);
    const field = (label, input, hint) => el("label", { className: "tight" }, el("span", {}, label), input,
      hint && el("span", { className: "muted" }, hint));
    const error = el("div", { className: "note bad", role: "alert", hidden: true }, icon(ICONS.bad), el("div"));
    const complain = (text) => { error.lastChild.textContent = text; error.hidden = false; };
    const gone = el("p", { className: "muted", role: "status" });
    const keep = () => ({ keep_last: last.valueAsNumber, keep_months: months.valueAsNumber });
    const valid = () => last.checkValidity() && months.checkValidity();
    const title = el("summary");
    const name = () => {
      if (valid()) title.textContent = t("Tidy up old backups (keep the last {last}, and one per month for {months} months)",
        { last: last.value, months: months.value });
    };
    let asked = 0;
    const preview = async () => {
      const number = ++asked;
      gone.textContent = "";
      if (!valid()) return;
      try {
        const ids = await this._ws("automatic_preview", keep());
        if (number !== asked) return;
        const names = ids.map((id) => this._info.backups.find((backup) => backup.id === id)).filter(Boolean).map(made);
        gone.textContent = names.length ? t("The next automatic backup would delete: {backups}", { backups: names.join("; ") })
          : t("The next automatic backup would delete nothing.");
      } catch (err) {
        window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
        if (number === asked) complain(err.message || t("Unknown error"));
      }
    };
    const save = this._button(t("Save"), async () => {
      if (!at.value) return complain(t("Enter a time."));
      if (!valid()) {
        tidy.open = true;
        return complain(t("Enter whole numbers: 1 to 50 backups and 0 to 24 months."));
      }
      save.disabled = true;
      try {
        // Answers after the first look, which can end in a backup.
        await this._ws("automatic", { enabled: enabled.checked, at: at.value.slice(0, 5), ...keep(),
          warn: enabled.checked && warned.checked });
        this._message = null;
        if (save.isConnected) this._dialog.close();
        await this._refresh();
      } catch (err) {
        if (!save.isConnected) return this._fail(err);
        window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
        save.disabled = false;
        complain(err.message || t("Unknown error"));
      }
      return undefined;
    }, { primary: true });
    const tidy = el("details", {}, title,
      el("p", { className: "muted" }, t("This only decides which old automatic backups are deleted. It does not make any backup.")),
      field(t("Keep the last automatic backups"), last),
      field(t("Also keep one per month, for so many months"), months),
      el("div", { className: "tight" },
        el("p", { className: "muted" }, t("Only automatic backups are tidied up. Those you made or uploaded are never deleted.")), gone));
    name();
    this._show(t("Automatic backup"), [
      on,
      reasons,
      warn,
      field(t("Time of the nightly comparison"), at, t("Then the page looks, without any radio query, whether something was changed. Best after 5 o'clock: around 4 the gateway reads all actuators itself.")),
      tidy,
      this._note("info", t("Back up by hand as well: before an update of the gateway or of Home Assistant, and before you delete a device or learn one in. Best with “Thorough backup”, which also reads heating calendars.")),
      error,
    ], this._button(t("Cancel"), () => this._dialog.close(), { plain: true }), save);
    preview();
    return undefined;
  }

  // -- actions --------------------------------------------------------------

  /** What of Home Assistant goes into the next backup. */
  _wanted() {
    return { skip: [...this._skip], everything: !this._onlyOpus, other_brands: Boolean(this._info.other_brands && this._otherBrands) };
  }

  _create() {
    this._run(() => this._ws("create", this._wanted()));
  }

  _restore(job) {
    const backup = this._info.backups.find((b) => b.id === job.backup_id);
    const now = this._info.ha_version;
    const undo = job.result.undo ?? backup?.safety;
    const then = backup?.ha_version || job.result.ha_version;
    this._confirm(t(undo ? "Undo now?" : "Restore now?"), [
      backup && t("Backup: {backup}", { backup: inLine([inText(made(backup)), version(backup, job.result)]) }),
      t("To: {gateway}", { gateway: `Home Assistant ${now}` }),
      then && then !== now && t("The backup was made with another version of Home Assistant. Look at the check closely."),
      t("Home Assistant will be changed as the check has shown."),
      !undo && t("It is best to create a full Home Assistant backup first."),
    ].filter(Boolean), t(undo ? "Undo" : "Restore"), () => this._run(() => this._ws("restore",
      { backup_id: job.backup_id, apply: true, overwrite: job.result.overwrite, check_id: job.id })));
  }

  /** Go to what was saved before writing; it has the password of the open backup. */
  _undo(id) {
    this._next = this._password ? { id, password: this._password } : null;
    this._go(id);
  }

  _open() {
    const id = this._selected;
    const password = this._openField.value;
    this._openField.value = "";
    if (!password || this._opening) return;
    this._request("_opening", id, password);
  }

  /** Open or compare; leaving the backup or asking again drops the answer. */
  _request(kind, id, password, quiet = false) {
    const request = {};
    const current = () => this[kind] === request;
    this[kind] = request;
    this._run(async () => {
      this._render();
      try {
        await this._load(id, password, current);
      } catch (err) {
        if (current() && !quiet) throw err;
      } finally {
        if (current()) {
          this[kind] = null;
          this._render();
        }
      }
    });
  }

  async _load(id, password, current) {
    if (this._backup?.kind === "ha") {
      const content = await this._ws("show", { backup_id: id, password });
      if (!current()) return;
      this._password = password;
      this._contents = content.contents;
      this._details = content.details;
      this._render();
      return;
    }
    // Compare with the gateway the backup came from. Refreshing keeps the choice.
    // One that was added again is another entry: ask for it by the backup.
    const chosen = this._opened && this._loaded.some((gateway) => gateway.entry_id === this._target) && this._target;
    const content = await this._ws("gateway_show", { backup_id: id, password, ...(chosen && { entry_id: chosen }) });
    if (!current()) return;
    if (!chosen) this._target = content.source;
    // A device that was learned in since the last look is most likely the one
    // to be written back. No answer is not "present".
    const missing = this._wasMissing;
    this._opened = content;
    this._password = password;
    const still = this._compared ? this._missing().map((device) => device.id) : missing;
    missing.filter((device) => !still.includes(device)).forEach((device) => this._chosen.add(device));
    still.forEach((device) => this._chosen.delete(device));
    this._wasMissing = still;
    this._render();
  }

  /** Whether the chosen gateway said which devices it has. */
  get _compared() {
    return this._opened.compared.includes(this._target);
  }

  _compareWith(entryId) {
    this._target = entryId;
    this._chosen.clear();
    // Only the gateway that was chosen before has been asked.
    this._wasMissing = [];
    if (!this._compared) return this._compareAgain();
    // The answer about another one, still on its way, must not replace it.
    this._comparing = null;
    this._wasMissing = this._missing().map((device) => device.id);
    return this._render();
  }

  /** What was compared with a gateway that is gone must not look like another one's. */
  _checkTarget(changed) {
    if (!this._opened) return;
    const { source } = this._opened;
    const has = (gateways, entryId) => gateways.some((gateway) => gateway.entry_id === entryId);
    if (this._target && !has(this._info.gateways, this._target)) {
      this._chosen.clear();
      // What another gateway lacks was never missing on this one.
      if (this._target !== source) this._wasMissing = [];
      this._target = has(this._info.gateways, source) ? source : null;
    } else if (!changed || this._compared || (this._target && !has(this._loaded, this._target))) {
      // Else nothing was compared yet: the backup's own gateway may be back as
      // another entry, or the chosen one is loaded now.
      return;
    }
    this._request("_comparing", this._selected, this._password);
  }

  _compareAgain() {
    const { source } = this._opened;
    if (this._target !== source && !this._loaded.some((gateway) => gateway.entry_id === this._target)) {
      this._target = source;
      this._chosen.clear();
      this._wasMissing = [];
    }
    this._request("_comparing", this._selected, this._password);
  }

  _missing() {
    return this._compared ? this._opened.devices.filter((d) => !d.present_on.includes(this._target)) : [];
  }

  _closeBackup() {
    this._selected = null;
    this._opened = null;
    this._password = null;
    this._next = null;
    this._contents = null;
    this._details = null;
    this._chosen.clear();
    this._overwrite = false;
    this._wasMissing = [];
    this._opening = null;
    this._comparing = null;
    this._history?.close();
    this._project?.close();
    // The log belongs to its job, not to the backup.
    [...this._unfolded].filter((key) => !key.startsWith("log-")).forEach((key) => this._unfolded.delete(key));
    if (this._openField) {
      this._openField.value = this._sheetField.value = "";
      this._sheetBackup = null;
      this._search.value = "";
    }
  }

  _loadHistory() {
    if (this._history) return;
    this._run(async () => {
      const { GERMAN: texts, HistoryView } = await import(HISTORY_URL);
      Object.assign(GERMAN, texts);
      this._history ??= new HistoryView(this, { el, t, inText, made, version });
      this._render();
    });
  }

  _loadCopy() {
    if (this._copy) return;
    this._run(async () => {
      const { GERMAN: texts, SettingsCopyView } = await import(COPY_URL);
      Object.assign(GERMAN, texts);
      this._copy ??= new SettingsCopyView(this, { el, t, count, badge, title: TITLE });
      this._render();
    });
  }

  _loadLinks() {
    if (this._links) return;
    this._run(async () => {
      const { GERMAN: texts, LinkEditView } = await import(LINKS_URL);
      Object.assign(GERMAN, texts);
      this._links ??= new LinkEditView(this, { el, t, count, badge, title: TITLE });
      this._render();
    });
  }

  _loadProject() {
    if (this._project) return;
    this._run(async () => {
      const { GERMAN: texts, ProjectView } = await import(PROJECT_URL);
      Object.assign(GERMAN, texts);
      this._project ??= new ProjectView(this, { el, icon, t });
      this._render();
    });
  }

  _loadSetup() {
    if (this._setup) return;
    this._run(async () => {
      const [{ GERMAN: texts, DeviceSetupView }, { GERMAN: more, settingEditor }] = await Promise.all([import(SETUP_URL), import(COPY_URL)]);
      Object.assign(GERMAN, more, texts);
      this._setup ??= new DeviceSetupView(this, { el, t, badge, when, settingEditor, title: TITLE });
      this._render();
    });
  }

  _loadContents() {
    const id = this._selected;
    if (!id || this._contents || this._backup?.kind !== "ha" || this._backup.error) return;
    if (this._backup.encryption && !this._password) return;
    this._run(async () => {
      const content = await this._ws("show", { backup_id: id, ...this._withPassword(this._backup) });
      if (this._selected !== id) return;
      this._contents = content.contents;
      this._render();
    });
  }

  /** Only an encrypted Home Assistant backup needs the password again. */
  _withPassword(backup) {
    return backup.encryption ? { password: this._password } : {};
  }

  _gatewayRestore(job) {
    const { replace, home } = job.result;
    const names = job.result.devices.filter((d) => d.changes.length).map((d) => d.name);
    const gateway = this._info.gateways.find((g) => g.entry_id === job.result.entry_id);
    const backup = this._info.backups.find((b) => b.id === job.backup_id);
    const saved = job.result.firmware;
    this._confirm(t(job.result.undo ? "Undo now?" : replace ? "Replace now?" : "Write to the gateway now?"), [
      backup && t("Backup: {backup}", { backup: inLine([inText(made(backup)), firmware(backup, job.result)]) }),
      t("To: {gateway}", { gateway: inLine([gateway.title, firmware(gateway)]) }),
      saved && gateway.firmware && saved !== gateway.firmware && t("The gateway had another firmware when the backup was made. Look at the checked values closely."),
      replace && t("Old device: {name}", { name: replace.old }),
      replace && t("Replacement: {name}", { name: replace.new }),
      names.join("; "),
      names.length > 0 && t("The checked values go to these devices by radio. Wrong values can change how they behave."),
      home?.kept.length > 0 && t("The gateway is loaded again in Home Assistant for this. Its entities are unavailable for a moment.")].filter(Boolean),
    t(job.result.undo ? "Undo" : replace ? "Replace" : "Write back"), () => this._run(() => this._ws("gateway_restore", { check_id: job.id })));
  }

  _download(id) {
    this._run(async () => {
      const signed = await this._hass.connection.sendMessagePromise(
        { type: "auth/sign_path", path: `${VIEW_URL}/${id}?${languageQuery()}`, expires: 30 });
      const link = el("a", { href: signed.path, download: "" });
      this.shadowRoot.append(link);
      link.click();
      link.remove();
    });
  }

  _delete(backup) {
    this._confirm(t("Delete the backup?"), [inLine([this._name(backup), inText(made(backup)), version(backup, this._selected === backup.id && (this._opened || this._details))]),
      this._info.storage_copies.storage && backup.encryption && t("A copy on the network storage stays there."),
      backup.safety && t("Without it, what was written can no longer be undone."),
      t("This cannot be undone.")].filter(Boolean), t("Delete"), () => this._run(async () => {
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
      if (file.size > MAX_UPLOAD) throw new Error(t("The file is too large."));
      const query = languageQuery();
      query.set("name", file.name);
      const response = await this._hass.fetchWithAuth(`${VIEW_URL}?${query}`, { method: "POST", body: file });
      const answer = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(answer.message || `HTTP ${response.status}`);
      this._message = { tone: "good", text: t("The backup has been uploaded.") };
      await this._refresh();
    });
  }
};
