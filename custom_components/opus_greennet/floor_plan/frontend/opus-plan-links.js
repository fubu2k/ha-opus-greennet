/** Floor plan tab: settings of a device, direct links. */

/** Files of this page, with the same mark of the version. */
const partOfPage = (name) => { const url = new URL(name, import.meta.url); url.search = new URL(import.meta.url).search; return url.href; };
const {
  COMMAND_LINKS, HEATING, el, icon, share, shared, sizeOf, svg, tell,
} = await import(partOfPage("opus-plan-tools.js"));

export const withLinks = (Base) => class extends Base {
  // -- settings of a device -------------------------------------------------------

  /** The job on the backup page that this card waits for. */
  get _flow() {
    return this._link || this._tune;
  }

  /** Without a password nothing can be written; that is told before somebody chooses everything. */
  async _lookForPassword() {
    if (this._locked === false) return;
    let info;
    // Checking asks again and tells what is wrong.
    try {
      info = await this._ask("info");
    } catch (err) {
      if (err?.code !== "unknown_command") tell(err);
      return;
    }
    const locked = !info.key || Boolean(info.key.unreadable);
    if (locked === this._locked) return;
    this._locked = locked;
    if (this._flow && this.isConnected && !this._dragging) this._render();
  }

  _passwordNote(text) {
    if (!this._locked) return null;
    const link = this._url("backup");
    const note = this._warn(text);
    if (link) {
      const button = this._anchor(link, { className: "btn" }, this._texts.links.to_password);
      button.addEventListener("click", () => {
        const { _entry, _floorId, _open, _selected, _link, _house } = this;
        shared.leftFor = { page: this.localName, time: Date.now(), state: { _entry, _floorId, _open, _selected, _link, _house } };
      });
      note.lastElementChild.append(button);
    }
    return note;
  }

  _stopTuning() {
    if (!this._tune) return;
    this._unwatch();
    this._tune = null;
  }

  _tuneButton(id) {
    if (this._editing || !this._linkModule || !this._gateway.settable?.includes(id)) return null;
    const node = this._button("btn", "mdi:tune-variant", this._texts.tune.start, () => this._readSettings(id));
    node.dataset.focus = "tune";
    return node;
  }

  /** Read the settings by radio; the fields are those of the page “Copy settings”. */
  async _readSettings(id) {
    const { entry_id: entry } = this._gateway;
    const tune = this._tune = { id, entry, step: "reading", note: null, job: null, fields: null };
    this._render();
    try {
      const url = new URL(this._linkModule, window.location.href);
      const [{ GERMAN, settingEditor }, settings] = await Promise.all([import(new URL(`opus-settings-copy.js${url.search}`, url).href),
        this._ask("device_settings", { entry_id: entry, device: id })]);
      if (this._tune !== tune) return;
      const t = (text, values = {}) => this._fill((this._german && GERMAN[text]) || text, values);
      tune.fields = settings.map((setting) => ({ setting, ...settingEditor({ el, t }, setting, false) }));
      // Fields that were drawn once stay, with what was typed into them.
      tune.form = el("div", { className: "settings" }, ...tune.fields.map(({ node }) => node));
      tune.form.querySelectorAll("input, select").forEach((field, at) => { field.dataset.focus = `setting ${at}`; });
    } catch (err) {
      tell(err);
      if (this._tune !== tune) return;
      tune.note = err?.message || this._texts.errors.other;
    }
    tune.step = "pick";
    if (this.isConnected) this._render();
    if (tune.fields) this._lookForPassword();
  }

  _tuneCard() {
    const tune = this._tune;
    if (!tune || tune.id !== this._selected || this._editing) return null;
    const texts = this._texts.tune;
    const close = this._button("btn round", "mdi:close", "", () => { this._stopTuning(); this._render(); }, { "aria-label": this._texts.close, title: this._texts.close });
    const parts = { reading: () => this._waitParts(texts.reading), pick: () => this._tunePick(tune), checking: () => this._waitParts(this._texts.links.checking),
      checked: () => this._tuneChecked(tune), writing: () => this._waitParts(this._texts.links.writing), done: () => this._tuneDone(tune) }[tune.step]();
    return el("div", { className: "card linkcard", role: "group", "aria-label": texts.title },
      el("div", { className: "row spread" }, el("h2", {}, this._nameOf(tune.id)), close), ...parts.filter(Boolean),
      tune.note && !(this._locked && tune.note === texts.password) && this._warn(tune.note));
  }

  _tunePick(tune) {
    const again = this._button("btn", "mdi:refresh", this._texts.tune.again, () => this._readSettings(tune.id));
    if (!tune.fields) return [el("div", { className: "row" }, again)];
    const check = this._button("run", "mdi:magnify", this._texts.links.check, () => this._checkSettings());
    check.dataset.focus = "check";
    return [this._passwordNote(this._texts.tune.password), el("p", { className: "muted" }, this._texts.tune.pick), tune.form, el("div", { className: "row" }, check, again)];
  }

  _tuneChecked(tune) {
    const texts = this._texts.links;
    const { devices, missing } = tune.job.result;
    const changes = devices.some((device) => device.changes.length);
    const failed = missing.length || devices.some((device) => device.errors.length || device.open?.length);
    return [el("p", { className: "muted" }, changes ? texts.checked : failed ? texts.partly : texts.unchanged), ...this._results(tune.job, this._texts.tune.same),
      changes && el("p", { className: "muted" }, this._texts.tune.saved), changes && !tune.allowed && this._noAccess(),
      el("div", { className: "row" }, changes && this._button("run", "mdi:upload-network", this._words?.("Write") || "Write", () => this._writeSettings(), { disabled: !tune.allowed }),
        this._button("btn", null, texts.back, () => { Object.assign(tune, { step: "pick", job: null }); this._render(); }))];
  }

  _tuneDone(tune) {
    const texts = this._texts.links;
    const { result } = tune.job;
    const wrong = result.missing.length || result.devices.some((device) => device.errors.length || device.open?.length);
    const undo = result.undo_id && this._url("backup", `/${encodeURIComponent(result.undo_id)}`);
    return [wrong ? this._warn(texts.partly) : this._writtenNote(result),
      ...this._results(tune.job, this._texts.tune.same), !wrong && this._warn(this._texts.tune.test),
      el("div", { className: "row" }, this._button("run", "mdi:check", this._texts.done, () => { this._stopTuning(); this._render(); }),
        undo && this._anchor(undo, { className: "btn" }, texts.undo))];
  }

  /** Compare the device with what was changed in the fields; writes nothing. */
  async _checkSettings() {
    const tune = this._tune;
    const parameters = {};
    try {
      for (const { key, read, setting } of tune.fields) {
        const value = read();
        if (value !== setting.raw) parameters[key] = value;
      }
      tune.note = Object.keys(parameters).length ? null : this._texts.tune.nothing;
    } catch (err) {
      // A number that is out of range; the message says so.
      tune.note = err.message;
    }
    if (!tune.note) tune.step = "checking";
    this._render();
    if (tune.note) return;
    await this._run(tune, async () => {
      const info = await this._ask("info");
      // The state before writing is encrypted for this password.
      this._locked = !info.key || Boolean(info.key.unreadable);
      if (this._locked) throw new Error(this._texts.tune.password);
      tune.allowed = Boolean(info.gateways.find((gateway) => gateway.entry_id === tune.entry)?.writes_allowed);
      return this._ask("device_check", { entry_id: tune.entry, device: tune.id, parameters });
    }, "checked", "pick");
  }

  async _writeSettings() {
    const tune = this._tune;
    const { id } = tune.job;
    Object.assign(tune, { step: "writing", note: null });
    this._render();
    await this._run(tune, () => this._ask("gateway_restore", { check_id: id }), "done", "pick");
  }

  // -- direct links ---------------------------------------------------------------

  /** Read who controls whom, from what Home Assistant knows; the gateway is not asked. */
  async _loadLinks() {
    const { entry_id: entry, loaded } = this._gateway;
    if (!this._linkModule || !loaded) return;
    try {
      const [{ GERMAN, LinkEditView, ROCKERS, savedFirst }, choice] = await Promise.all([import(this._linkModule),
        this._send({ type: `${COMMAND_LINKS}/link_choice`, entry_id: entry })]);
      this._words = (text) => (this._german && GERMAN[text]) || text;
      this._rockers = ROCKERS;
      const t = (text, values = {}) => this._fill(this._words(text), values);
      this._savedFirst = (devices) => savedFirst(devices, t);
      // The rules are those of the view "Link wall switches"; only the drawing is done here.
      const view = new LinkEditView({}, { el, t });
      view._choice = choice;
      this._choices.set(entry, view);
    } catch (err) {
      // Without the backup page there is nothing to link with.
      if (err?.code !== "unknown_command") {
        window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
        this._choices.delete(entry);
      }
    }
    this._linksRead = true;
    if (this.isConnected && !this._dragging) this._render();
  }

  /** The rules for the chosen device, if it can control others. */
  _senderView(rocker) {
    const view = this._choices.get(this._gateway.entry_id);
    const sender = this._selected && view?._choice.senders.find(({ key }) => key.toUpperCase() === this._selected);
    if (!sender) return null;
    view._sender = sender;
    view._rocker = sender.buttons ? rocker ?? this._link?.rocker ?? "A" : null;
    view._task = this._link?.task || null;
    return view;
  }

  _outputKey(output) {
    return `${output.key} ${output.channel}`;
  }

  /** The links of the chosen device, or of the rocker that is being linked: rocker, output and link. */
  _linksNow() {
    if (!this._senderView()) return [];
    const { buttons } = this._senderView()._sender;
    const rockers = !buttons ? [null] : this._link ? [this._link.rocker] : this._rockers.map(([name]) => name);
    return rockers.flatMap((rocker) => {
      const view = this._senderView(rocker);
      return view._choice.outputs.map((output) => ({ rocker, output, link: view._linkOf(output) })).filter(({ link }) => link);
    });
  }

  /** The devices the lines of the chosen one lead to: linked, new or gone. */
  _ends() {
    const ends = new Map();
    if (this._editing || this._selected === null) return ends;
    for (const { output } of this._linksNow()) ends.set(output.key.toUpperCase(), "linked");
    for (const [output, add] of this._link?.planned.values() || []) {
      const id = output.key.toUpperCase();
      // One of several outputs can still be linked.
      if (add) ends.set(id, "new");
      else if (ends.get(id) !== "new") ends.set(id, "gone");
    }
    return ends;
  }

  /** Lines from the chosen device to all it controls. */
  _showLinks(sheet, paper, floor, ratio, ends, view) {
    const picking = this._link?.step === "pick";
    sheet.classList.add("linking");
    sheet.classList.toggle("picking", picking);
    for (const mark of paper.querySelectorAll(".mark")) {
      const id = mark.dataset.focus.slice(5);
      if (id === this._selected) mark.classList.add("source");
      else if (ends.has(id)) mark.classList.add(ends.get(id));
      else mark.classList.toggle("off", !picking || !this._targets(id).length);
    }
    const doors = this._doors(floor, ends, view);
    const from = this._spotOf(floor, this._selected) || doors[0]?.at;
    if (!from) return;
    const [width, height] = sizeOf(ratio);
    const lines = svg("svg", { class: "links", viewBox: `0 0 ${width} ${height}`, "aria-hidden": "true" });
    const way = (to) => {
      const [x1, y1, x2, y2] = [from[0] * width, from[1] * height, to[0] * width, to[1] * height];
      const [dx, dy] = [x2 - x1, y2 - y1];
      const bend = Math.min(70, Math.hypot(dx, dy) * 0.16) / (Math.hypot(dx, dy) || 1);
      return `M${x1} ${y1} Q${(x1 + x2) / 2 - dy * bend} ${(y1 + y2) / 2 + dx * bend} ${x2} ${y2}`;
    };
    const kinds = { linked: ["base", "run"], new: ["plan"], gone: ["gone"] };
    for (const [id, kind] of ends) {
      const to = this._spotOf(floor, id);
      if (to && id !== this._selected) lines.append(...["halo", ...kinds[kind]].map((name) => svg("path", { class: name, d: way(to) })));
    }
    for (const { at, kind } of floor.places[this._selected] ? doors : []) {
      lines.append(...["halo", ...kinds[kind]].map((name) => svg("path", { class: name, d: way(at) })));
    }
    paper.querySelector("svg").after(lines);
    paper.append(...doors.map(({ node }) => node));
    if (!picking || !floor.places[this._selected]) return;
    // Drag a line from the device to another one.
    const source = [...paper.querySelectorAll(".mark.source")][0];
    if (!source) return;
    const pulled = [svg("path", { class: "halo" }), svg("path", { class: "plan" })];
    let to = null;
    this._follow(paper, source, (moved) => {
      to = [share(from[0] + moved[0]), share(from[1] + moved[1])];
      lines.append(...pulled);
      for (const path of pulled) path.setAttribute("d", way(to));
    }, () => this._dropLine(paper, floor, to, ratio));
  }

  /** Where lines leave this plan for another one: a button at its edge that leads there. */
  _doors(floor, ends, [left, top, right, bottom]) {
    const homeOf = (id) => (floor.places[id] ? null : this._gateway.floors.find(({ places }) => places[id]));
    const others = new Map();
    if (floor.places[this._selected]) {
      for (const [id, kind] of ends) {
        const home = homeOf(id);
        if (home) others.set(home, [...(others.get(home) || []), kind]);
      }
    } else if (homeOf(this._selected)) others.set(homeOf(this._selected), []);
    // At the edge that has more room, and never on the chosen device.
    const heights = (floor.places[this._selected] ? [floor.places[this._selected]] : Object.values(floor.places)).map(([, y]) => y).filter((y) => y >= top && y <= bottom);
    const below = !heights.length || bottom - Math.max(...heights) >= Math.min(...heights) - top;
    const y = below ? bottom - (bottom - top) * 0.02 : top + (bottom - top) * 0.02;
    return [...others].map(([home, kinds], index) => {
      const at = [left + (right - left) * (index + 0.5) / others.size, y];
      const name = [home.unit !== floor.unit && home.unit, home.name].filter(Boolean).join(", ");
      const text = kinds.length ? name : `${this._nameOf(this._selected)} (${name})`;
      const node = this._button("door", "mdi:arrow-right-circle-outline", el("span", {}, text), () => {
        this._floorId = home.id;
        this._room = this._open = null;
        this._render();
      }, { title: this._fill(this._texts.links.other_plan, { name }) });
      node.classList.toggle("below", below);
      node.style.maxWidth = `${(right - left) * 92 / others.size}%`;
      node.style.left = `${at[0] * 100}%`;
      node.style.top = `${at[1] * 100}%`;
      node.dataset.focus = `door ${home.id}`;
      // The room below stays closed.
      node.addEventListener("click", (event) => event.stopPropagation());
      const kind = ["new", "gone"].find((one) => kinds.includes(one)) || "linked";
      // The line ends under the button, not above it.
      return { at: [at[0], y + (bottom - top) * (below ? -0.05 : 0.05)], kind, node };
    });
  }

  /** The line was let go: on a device, on a full room that opens then, or on nothing. */
  _dropLine(paper, floor, at, ratio) {
    const { width } = paper.getBoundingClientRect();
    const far = ([x, y]) => Math.hypot(x - at[0], (y - at[1]) / ratio) * width;
    const shown = [...paper.querySelectorAll(".mark")].map((mark) => mark.dataset.focus.slice(5)).filter((id) => id !== this._selected);
    const [near] = shown.sort((a, b) => far(this._spotOf(floor, a)) - far(this._spotOf(floor, b)));
    if (near && far(this._spotOf(floor, near)) < 34) { this._pick(near); return; }
    const room = this._roomAt(floor, at);
    if (room !== null && [...paper.querySelectorAll(".crowd")].some((node) => node.dataset.focus === `crowd ${room}`)) this._openRoom(room);
    else this._render();
  }

  /** What the chosen device controls directly, and the way to link more. */
  _linkFacts() {
    const texts = this._texts.links;
    const view = this._senderView();
    if (!view) return [];
    const links = this._linksNow();
    const named = ({ rocker, output, link }) => {
      const row = this._senderView(rocker);
      return el("li", {}, el("i"), el("span", {}, row._outputName(output), this._elsewhere(output), el("span", { className: "muted" },
        ` · ${[rocker && row._rockerName(rocker), row._functionName(link, output)].filter(Boolean).join(", ")}`)));
    };
    return [el("div", { className: "linkcard facts" }, el("p", {}, links.length ? texts.now : texts.none), links.length > 0 && el("ul", {}, ...links.map(named)),
      this._button("run", "mdi:link-variant-plus", texts.start, () => this._startLinking()))];
  }

  /** On which floor a device is, if not on this one. */
  _elsewhere(output) {
    const id = output.key.toUpperCase();
    if (this._floor.places[id] && !this._house) return null;
    const floor = this._gateway.floors.find(({ places }) => places[id]);
    return el("span", { className: "muted" }, ` (${floor ? [floor.unit, floor.name].filter(Boolean).join(", ") : this._texts.links.off_plan})`);
  }

  _startLinking() {
    this._listed = null;
    this._stopTuning();
    const [first] = this._linksNow();
    const { buttons } = this._senderView()._sender;
    this._link = { step: "pick", rocker: buttons ? first?.rocker ?? "A" : null, task: null, planned: new Map(), note: null, job: null };
    this._render();
    this._lookForPassword();
  }

  _stopLinking() {
    this._unwatch();
    this._forgetSettings();
    this._link = null;
  }

  /** How dark it has to be and how long the light stays on, with the fields of the view "Link wall switches". */
  _motionParts(view, outputs, check) {
    // Looking for functions that fit may have left another one there.
    view._task = this._link.task;
    // The rest is on the page “Link buttons”; a wall switch works without any of it.
    const switches = outputs.filter((output) => output.switch);
    const settings = switches.length && !view._sender.buttons ? view._settings.filter(({ more }) => !more) : [];
    if (!settings.length) return [];
    const mode = el("div", {});
    const warn = () => {
      const names = [...new Set(view._notOnTimer(switches).map((output) => view._outputName(output)))].join(", ");
      mode.replaceChildren(...(names ? [this._warn(this._fill(this._words("For a motion detector choose the mode “Timer”. In another mode the device may not react to it: {devices}"), { devices: names }))] : []));
    };
    const rows = settings.map((setting) => {
      const field = view._fields.get(setting.key);
      const hint = el("span", { className: "muted" });
      field.dataset.focus = `setting ${setting.key}`;
      const show = () => {
        const wrong = Number.isNaN(view._typedValue(setting));
        hint.textContent = wrong ? this._fill(this._words("Enter {low} to {high}."), setting) : view._presentSetting(setting, switches);
        field.setAttribute("aria-invalid", String(wrong));
        check.disabled = view._typedSettings() === null;
        warn();
      };
      field.oninput = field.onchange = show;
      show();
      return el("label", { className: "setting" }, el("span", {}, this._words(setting.label)), field, hint);
    });
    const has = (name) => settings.some(({ key }) => key === name);
    const text = (words) => el("p", { className: "muted" }, this._words(words));
    return [el("h3", {}, this._words(has("illuminationThreshold") && has("timer") ? "How dark, and how long?" : has("timer") ? "How long?" : "How dark?")), ...rows,
      mode, has("operationMode") && text("The time applies in the mode “Timer” only."),
      has("operationMode") && text("In the mode “Timer” the device also goes off by itself after it was switched on at the wall switch."),
      el("p", { className: "muted" }, this._words("An empty field changes nothing."), " ",
        this._words("This is kept in the device that is switched. It applies to everything linked to it, and time, warning and mode to both channels of a double switch."))];
  }
  _forgetSettings() {
    for (const view of this._choices.values()) view?._clearSettings();
  }

  /** The outputs of a device that the chosen one can control. */
  _targets(id) {
    const view = this._senderView();
    if (!view) return [];
    return view._choice.outputs.filter((output) => output.key.toUpperCase() === id && output.writable
      && (this._taskFor(output) || view._linkOf(output)));
  }

  /** The functions there are for an output. */
  _tasksFor(output) {
    const view = this._senderView();
    return view._tasks().filter((task) => {
      view._task = task;
      return view._fits(output);
    });
  }

  /** The chosen function if it suits an output, or the first one that does. */
  _taskFor(output) {
    const tasks = this._tasksFor(output);
    return tasks.find((task) => this._sameTask(task, this._link?.task)) || tasks[0];
  }

  _sameTask(one, other) {
    return Boolean(one && other) && one.name === other.name && String(one.roles) === String(other.roles) && Boolean(one.blinds) === Boolean(other.blinds);
  }

  /** A device was tapped or a line drawn to it: link it, or take its link away. */
  _pick(id) {
    const link = this._link;
    if (link.step !== "pick" || id === this._selected) return;
    link.note = null;
    const [output] = this._targets(id);
    const { planned } = link;
    const mine = [...planned].filter(([, [other]]) => other.key.toUpperCase() === id);
    if (mine.length) for (const [key] of mine) planned.delete(key);
    else if (!output) link.note = this._fill(HEATING.includes(this._kind(id)) ? this._texts.heat.unfit : this._texts.links.unfit, { name: this._nameOf(id) });
    else this._plan(output);
    if (!planned.size) link.task = null;
    this._render();
  }

  _plan(output) {
    const link = this._link;
    const { planned } = link;
    const key = this._outputKey(output);
    const now = this._senderView()._linkOf(output);
    const adding = [...planned.values()].filter(([, add]) => add);
    const task = this._taskFor(output);
    if (adding.length && !this._sameTask(task, link.task)) {
      // One function at a time, and blinds have others than lamps.
      link.note = this._texts.links.mixed;
      return;
    }
    // One that does something else gets the function that was chosen for the others.
    const same = now && (!adding.length || String([...now.roles].sort()) === String([...link.task.roles].sort()));
    if (!same) link.task = task;
    planned.set(key, [output, !same]);
  }

  _setTask(task) {
    this._link.task = task;
    this._render();
  }

  _setRocker(rocker) {
    this._forgetSettings();
    Object.assign(this._link, { rocker, task: null, note: null, planned: new Map() });
    this._render();
  }

  _linkCard() {
    const link = this._link;
    const texts = this._texts.links;
    const view = this._senderView();
    const close = this._button("btn round", "mdi:close", "", () => {
      this._stopLinking();
      this._render();
    }, { "aria-label": this._texts.close, title: this._texts.close });
    const head = [this._nameOf(this._selected), link.rocker && view?._rockerName(link.rocker)].filter(Boolean).join(", ");
    const parts = !view ? (this._linksRead ? [el("p", {}, texts.gone)] : this._waitParts(texts.loading)) : { pick: () => this._pickParts(view), checking: () => this._waitParts(texts.checking), checked: () => this._checkedParts(),
      writing: () => this._waitParts(texts.writing), done: () => this._doneParts() }[link.step]();
    return el("div", { className: "card linkcard", role: "group", "aria-label": texts.start },
      el("div", { className: "row spread" }, el("h2", {}, head), close), ...parts.filter(Boolean),
      link.note && this._warn(link.note));
  }

  _warn(...texts) {
    return el("div", { className: "warn", role: "status" }, icon("mdi:alert"), el("div", {}, ...texts.map((text) => el("p", {}, text))));
  }

  _pickParts(view) {
    const texts = this._texts.links;
    const link = this._link;
    const sender = view._sender;
    const chip = (key, on, name, text, onclick) => {
      const node = this._button("chip", name, text, onclick, { "aria-pressed": String(on) });
      node.dataset.focus = `link ${key}`;
      return node;
    };
    const used = new Set(view._choice.links.filter((other) => other.source === sender.key).map((other) => other.rocker));
    const rockers = sender.buttons ? this._rockers.filter(([name]) => sender.four || !["C", "D"].includes(name) || used.has(name)) : [];
    const planned = [...link.planned.values()];
    const adding = planned.filter(([, add]) => add).map(([output]) => output);
    const rows = planned.map(([output, add]) => {
      const now = view._linkOf(output);
      const drop = this._button("btn round", "mdi:close", "", () => {
        link.planned.delete(this._outputKey(output));
        if (!link.planned.size) link.task = null;
        link.note = null;
        this._render();
      }, { "aria-label": texts.drop, title: texts.drop });
      return el("li", {}, el("i", { className: add ? "new" : "gone" }), el("span", {}, view._outputName(output), this._elsewhere(output),
        el("span", { className: "muted" }, ` · ${!add ? texts.remove : now ? this._fill(texts.replaces, { name: view._functionName(now, output) }) : texts.fresh}`)), drop);
    });
    const linked = this._linksNow().filter(({ output }) => !link.planned.has(this._outputKey(output)));
    const kept = linked.map(({ output, link: now }) => el("li", {}, el("i"), el("span", {}, view._outputName(output), this._elsewhere(output),
      el("span", { className: "muted" }, ` · ${view._functionName(now, output)}`))));
    // A device with several outputs: which of them.
    const several = [...new Set(planned.map(([output]) => output.key))].map((key) => this._targets(key.toUpperCase())).filter((outputs) => outputs.length > 1);
    const tasks = adding.length ? this._tasksFor(adding[0]).filter((task) => !task.any) : [];
    const chosen = tasks.find((task) => this._sameTask(task, link.task));
    const what = (task) => (task.what ? this._words(task.what) : view._title(task));
    const check = this._button("run", "mdi:magnify", texts.check, () => this._check());
    check.dataset.focus = "check";
    // The same can happen at different times.
    const times = chosen ? tasks.filter((task) => task.when && what(task) === what(chosen)) : [];
    return [this._passwordNote(texts.password),
      rockers.length > 0 && el("div", { className: "row", role: "group", "aria-label": this._words("Which rocker?") },
        ...rockers.map(([name]) => chip(`rocker ${name}`, name === link.rocker, null, view._rockerName(name), () => this._setRocker(name)))),
      el("p", { className: planned.length ? "muted" : "" }, texts.pick),
      !planned.length && !this._house && this._gateway.floors.length > 1 && el("p", { className: "muted" }, texts.elsewhere),
      !planned.length && !this._house && this._gateway.floors.filter(({ unit }) => unit === this._floor.unit).length > 1
        && el("div", {}, this._button("btn", "mdi:layers-triple-outline", this._texts.house, () => this._showHouse())),
      (rows.length > 0 || kept.length > 0) && el("ul", {}, ...rows, ...kept),
      ...several.map((outputs) => el("div", { className: "row", role: "group", "aria-label": texts.outputs }, ...outputs.map((output) => {
        const key = this._outputKey(output);
        return chip(`output ${key}`, link.planned.has(key), null, view._outputName(output), () => {
          if (!link.planned.delete(key)) this._plan(output);
          this._render();
        });
      }))),
      tasks.length > 0 && el("h3", {}, this._words("What should it do?")),
      tasks.length > 0 && el("div", { className: "row" }, ...tasks.filter((task, at) => tasks.findIndex((other) => what(other) === what(task)) === at)
        .map((task) => chip(`task ${what(task)}`, chosen && what(task) === what(chosen), task.icon, what(task), () => this._setTask(task)))),
      times.length > 1 && el("h3", {}, texts.when),
      times.length > 1 ? el("div", { className: "row" }, ...times.map((task) =>
        chip(`when ${task.when}`, task === chosen, null, this._words(task.when), () => this._setTask(task))))
        : chosen?.when && el("p", {}, this._fill(this._words("When: {when}"), { when: this._words(chosen.when) })),
      view._alarm && adding.length > 0 && this._warn(this._words("Test every link after setting it up: trigger the detector once and see whether every device does what it should.")),
      view._contact && adding.length > 0 && this._warn(this._words("Test every link after setting it up: open the window or door, press down at the wall switch and see whether the blind stays up.")),
      chosen?.text && el("p", { className: "muted" }, this._words(chosen.text)),
      ...this._motionParts(view, adding, check),
      planned.length > 0 && el("div", { className: "row" }, check,
        this._button("btn", null, texts.discard, () => this._setRocker(link.rocker))),
    ];
  }

  _waitParts(text) {
    return [el("p", { role: "status" }, text)];
  }

  /** What came of a check or of writing, for each device. */
  _results(job, same = null) {
    const texts = this._texts.links;
    const { devices, missing } = job.result;
    return [...missing.map((name) => this._warn(this._fill(texts.missing, { name }))), ...devices.flatMap((device) => [
      el("div", { className: "facts" }, !same && el("h3", {}, device.title || device.name),
        ...device.changes.map((line) => el("p", {}, line)), ...(device.manual || []).map((line) => el("p", {}, line)),
        !device.changes.length && !device.errors.length && !device.open?.length && !device.manual?.length && el("p", { className: "muted" }, same || this._words("Is linked this way already."))),
      device.notes?.length > 0 && job.kind === "link_check" && this._warn(...device.notes),
      device.open?.length > 0 && this._warn(...device.open),
      device.errors.length > 0 && this._warn(...device.errors)])].filter(Boolean);
  }

  /** What is missing for writing, with the way there. */
  _noAccess() {
    const { access, to_access: open } = this._texts.links;
    return el("div", { className: "stack" }, this._warn(access),
      el("div", {}, this._anchor("/config/integrations/integration/opus_greennet", { className: "btn" }, open)));
  }

  _checkedParts() {
    const texts = this._texts.links;
    const { job, allowed } = this._link;
    const changes = job.result.devices.some((device) => device.changes.length);
    const failed = job.result.missing.length || job.result.devices.some((device) => device.errors.length || device.open?.length);
    return [el("p", { className: "muted" }, changes ? texts.checked : failed ? texts.partly : texts.unchanged), ...this._results(job),
      changes && el("p", { className: "muted" }, this._savedFirst(job.result.devices)),
      changes && !allowed && this._noAccess(),
      el("div", { className: "row" }, changes && this._button("run", "mdi:upload-network", this._words("Write"), () => this._write(), { disabled: !allowed }),
        this._button("btn", null, texts.back, () => { this._link.step = "pick"; this._link.job = null; this._render(); }))];
  }

  /** What was written is there, unless something is left to do by hand. */
  _writtenNote(result) {
    const texts = this._texts.links;
    if (result.devices.some((device) => device.manual?.length)) return this._warn(texts.by_hand);
    return el("div", { className: "good", role: "status" }, icon("mdi:check-circle"), texts.written);
  }

  _doneParts() {
    const texts = this._texts.links;
    const { result } = this._link.job;
    const wrong = result.missing.length || result.devices.some((device) => device.errors.length || device.open?.length);
    const undo = result.undo_id && this._url("backup", `/${encodeURIComponent(result.undo_id)}`);
    const again = this._button("run", "mdi:check", this._texts.done, () => { this._stopLinking(); this._render(); });
    return [wrong ? this._warn(texts.partly) : this._writtenNote(result),
      ...this._results(this._link.job), !wrong && this._warn(texts.test),
      el("div", { className: "row" }, again, undo && this._anchor(undo, { className: "btn" }, texts.undo))];
  }

  async _check() {
    const link = this._link;
    const { entry_id: entry } = this._gateway;
    const texts = this._texts.links;
    const view = this._senderView();
    const { _sender: sender } = view;
    const target = (wanted) => [...link.planned.values()].filter(([, add]) => add === wanted)
      .map(([{ key, channel }]) => ({ device: key, channel: channel === null ? null : channel - 1 }));
    const settings = view._typedSettings() || {};
    // Only what switches has these settings.
    const tune = Object.keys(settings).length ? [...new Set([...link.planned.values()].filter(([output, add]) => add && output.switch).map(([{ key }]) => key))] : [];
    Object.assign(link, { step: "checking", note: null });
    this._render();
    await this._run(link, async () => {
      const info = await this._ask("info");
      // The state before writing is encrypted for this password.
      this._locked = !info.key || Boolean(info.key.unreadable);
      if (this._locked) throw new Error(texts.password);
      link.allowed = Boolean(info.gateways.find((gateway) => gateway.entry_id === entry)?.writes_allowed);
      return this._ask("link_check", { entry_id: entry, sender: sender.key, rocker: link.rocker && this._rockers.find(([name]) => name === link.rocker)[1],
        roles: link.task?.roles || [], add: target(true), remove: target(false), ...(tune.length && { settings, tune }) });
    }, "checked", "pick");
  }

  async _write() {
    const link = this._link;
    const { id } = link.job;
    Object.assign(link, { step: "writing", note: null });
    this._render();
    await this._run(link, () => this._ask("gateway_restore", { check_id: id }), "done", "pick");
  }

  _ask(command, data = {}) {
    return this._send({ type: `${COMMAND_LINKS}/${command}`, language: this._hass.locale?.language || this._hass.language, ...data });
  }

  /** Start a job of the backup page and wait for its end; it goes on if this page is left. */
  async _run(link, start, then, back) {
    const failed = (text) => {
      if (this._flow !== link) return;
      Object.assign(link, { step: back, note: text || this._texts.errors.other });
      this._render();
    };
    try {
      const id = await start();
      if (this._flow !== link || !this.isConnected) return;
      const stop = await this._hass.connection.subscribeMessage((job) => {
        if (this._flow !== link || (job && (job.id !== id || job.state === "running"))) return;
        this._unwatch();
        // Home Assistant was started anew meanwhile, or the job failed.
        if (!job || job.state === "failed") { failed(job?.error || (link === this._tune ? this._texts.tune : this._texts.links).lost); return; }
        Object.assign(link, { step: then, job });
        if (then === "done") {
          link.planned = new Map();
          this._read();
          this._loadLinks();
        }
        this._render();
      }, { type: `${COMMAND_LINKS}/subscribe` });
      this._watching = stop;
      // It can have ended before.
      if (link.step === then || link.step === back || this._flow !== link) this._unwatch();
    } catch (err) {
      tell(err);
      failed(err?.message);
    }
  }

  _unwatch() {
    const stop = this._watching;
    this._watching = null;
    if (stop) Promise.resolve(stop()).catch(() => {});
  }

  _ago(value) {
    const format = new Intl.RelativeTimeFormat(this._german ? "de" : "en", { numeric: "auto" });
    // The clock of the gateway can be a little ahead.
    const minutes = Math.max(0, Math.floor((Date.now() - Date.parse(value)) / 60000));
    if (minutes < 60) return format.format(-minutes, "minute");
    if (minutes < 48 * 60) return format.format(-Math.floor(minutes / 60), "hour");
    return format.format(-Math.floor(minutes / 1440), "day");
  }
};
