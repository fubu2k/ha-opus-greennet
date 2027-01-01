/** Floor plan tab: placing, saving. */

/** Files of this page, with the same mark of the version. */
const partOfPage = (name) => { const url = new URL(name, import.meta.url); url.search = new URL(import.meta.url).search; return url.href; };
const {
  COMMAND, FILE_BYTES, FILE_FORMAT, FILE_VERSION, GATEWAY, IMAGE_BYTES, IMAGE_SIDES, KIND_ICONS, MESSAGE_BYTES,
  MOST_CORNERS, MOST_FLOORS, MOST_OPENINGS, MOST_ROOMS, MOST_SIGNS, NAME_HINTS, NAME_LENGTH, ON_SIGN, OPENING_ICONS,
  PDF_PAGES, REFRESH_MS, SIGN_ICONS, UNNAMED, el, isOutside, openPdf, pageOf, shrink, tell,
} = await import(partOfPage("opus-plan-tools.js"));

export const withPlacing = (Base) => class extends Base {
  // -- placing --------------------------------------------------------------------

  _prompt() {
    const texts = this._texts;
    const id = this._selected;
    const marked = this._mode === "rooms" ? this._markedRooms : [];
    if (marked.length) {
      const join = this._button("run", "mdi:vector-union", this._roomTexts.join, () => this._join(this._floor, this._room, marked));
      join.dataset.focus = "join marked";
      return el("div", { className: "prompt", role: "status" }, el("p", {}, this._joinNote ? this._roomTexts.join_not : this._fill(this._roomTexts.marked, { number: marked.length + 1 })), join,
        this._button("btn round", "mdi:close", "", () => { this._marking = null; this._denting = this._joinNote = false; this._render(); }, { "aria-label": texts.cancel, title: texts.cancel }));
    }
    if (this._mode === "rooms") {
      return el("div", { className: "prompt", role: "status" },
        el("p", {}, this._denting ? this._roomTexts[`${this._denting}_where`] : this._room !== null ? (UNNAMED.test(this._floor.rooms[this._room]?.name || "") || !this._floor.rooms[this._room]?.name ? this._roomTexts.chosen
          : this._fill(this._roomTexts.placed, { name: this._floor.rooms[this._room].name })) : this._recognised.has(this._floor.id) && this._floor.rooms.length ? this._texts.areas.seen : this._floor.image && !this._floor.image_hidden ? this._roomTexts.intro : this._roomTexts.blank));
    }
    if (id === null) {
      const done = this._gateway.loaded && !this._waiting.length;
      return el("div", { className: "prompt", role: "status" }, el("p", {}, done ? texts.all_placed : texts.pick));
    }
    const placed = Boolean(this._floor.places[id]);
    return el("div", { className: "prompt", role: "status" },
      el("p", {}, this._fill(placed ? texts.move : texts.tap, { name: this._nameOf(id) })),
      placed && this._button("btn", null, texts.take_off, () => this._put(id, null)),
      this._button("btn", null, texts.cancel, () => { this._selected = null; this._render(); }));
  }

  _side() {
    const texts = this._texts;
    if (this._mode === "rooms") return el("div", { className: "side" }, (this._room === null || this._wide) && this._roomCard());
    if (this._mode === "plan") return el("div", { className: "side" }, this._goneCard(), this._floorCard(), this._dashboardCard(), this._filesCard());
    const home = this._gateway.loaded ? this._atHome().length : 0;
    const search = el("input", { type: "text", placeholder: texts.search, "aria-label": texts.search, value: this._query || "",
      oninput: () => { this._query = search.value; this._list.replaceChildren(...this._waitingButtons()); } });
    search.dataset.focus = "search";
    this._list = el("div", { className: "waiting" }, ...this._waitingButtons());
    const sign = this._signCard();
    if (sign) return el("div", { className: "side" }, this._wide && sign);
    return el("div", { className: "side" }, this._goneCard(), this._gateway.loaded && !home && this._askCard(),
      this._gateway.loaded && !this._waiting.length && el("div", { className: "card" }, el("p", {}, texts.all_placed)),
      this._gateway.loaded && this._waiting.length > 0 && el("div", { className: "card" }, el("h2", {}, texts.list),
        home > 0 && this._button("run", "mdi:auto-fix", this._fill(home === 1 ? this._roomTexts.fill_one : this._roomTexts.fill, { number: home }), () => {
          this._fillRooms();
          // What is left to ask is at the top.
          const side = this.shadowRoot.querySelector(".homes")?.parentElement;
          if (side) side.scrollTop = 0;
        }),
        home > 0 && el("p", { className: "muted" }, this._roomTexts.fill_text), search, this._list), this._gateway.loaded && this._wallsCard(), this._signsCard());
  }

  /** Devices that still have a place but do not exist any more; OPUS and other brands apart. */
  _goneCard() {
    const texts = this._texts.gone;
    const parts = ["opus", "others"].flatMap((brand) => {
      const gone = Object.entries(this._gateway.gone?.[brand] || {});
      if (!gone.length) return [];
      const take = this._button("btn", "mdi:map-marker-off-outline", texts.take_off, () => this._change({ type: `${COMMAND}/take_gone`, entry_id: this._gateway.entry_id, devices: gone.map(([id]) => id) }), { disabled: Boolean(this._busy), "aria-label": `${texts[brand]}: ${texts.take_off}` });
      take.dataset.focus = `gone ${brand}`;
      return [el("h3", {}, texts[brand]), el("p", {}, gone.map(([, name]) => name).join(", ")), brand === "opus" && el("p", { className: "muted" }, texts.opus_text), take];
    });
    return parts.length > 0 && el("div", { className: "card" }, el("h2", {}, texts.title), el("p", { className: "muted" }, texts.text), ...parts);
  }

  _waitingButtons() {
    const texts = this._texts;
    const query = (this._query || "").trim().toLowerCase();
    const shown = this._waiting.filter((device) => `${device.name}\n${device.room || ""}`.toLowerCase().includes(query));
    if (!shown.length) return [el("p", { className: "muted" }, texts.no_match)];
    let room = null;
    return shown.flatMap((device) => {
      const head = device.room !== null && device.room !== room ? [el("h3", {}, device.room || texts.no_room)] : [];
      room = device.room;
      const node = this._button("", device.id === GATEWAY ? "mdi:router-wireless" : KIND_ICONS[this._kind(device.id)], device.name, () => {
        if (this._dropped) return;
        // The next one is chosen by itself, so a tap on it must not let it go again.
        this._selected = device.id;
        this._render();
        // On a phone the plan is above the list.
        this._frame.scrollIntoView({ block: "nearest" });
      }, { "aria-pressed": String(this._selected === device.id) });
      node.dataset.focus = `waiting ${device.id}`;
      this._carry(node, device.id);
      return [...head, node];
    });
  }

  _floorCard() {
    const texts = this._texts.floor;
    const floor = this._floor;
    const disabled = Boolean(this._busy);
    const draft = this._draft?.id === floor.id ? this._draft.name : floor.name;
    const save = this._button("btn", null, texts.save, () => this._rename(floor), { disabled: draft.trim() === floor.name || !draft.trim() || disabled });
    const name = el("input", { type: "text", value: draft, maxLength: NAME_LENGTH, "aria-label": texts.name, oninput: () => {
      this._draft = { id: floor.id, name: name.value };
      save.disabled = name.value.trim() === floor.name || !name.value.trim();
    } });
    name.dataset.focus = "name";
    name.addEventListener("keydown", (event) => { if (event.key === "Enter" && !save.disabled) save.click(); });
    // One tap for the usual names, for example when the second picture is the attic.
    const usual = (this._outside ? [] : this._floorNames(floor.unit)).map((title) => {
      const node = this._button("chip", null, title, () => { this._draft = { id: floor.id, name: title }; this._rename(floor); }, { disabled });
      node.dataset.focus = `usual ${title}`;
      return node;
    });
    const beside = this._gateway.floors.filter((other) => other.unit === floor.unit);
    const at = beside.indexOf(floor);
    const move = (step, icon, text) => {
      const node = this._button("btn", icon, text, () => this._move(floor, beside[at + step]), { disabled: disabled || !beside[at + step] });
      node.dataset.focus = `move ${step}`;
      return node;
    };
    const unitDraft = this._unitDraft?.unit === floor.unit ? this._unitDraft.name : floor.unit;
    const unit = el("input", { type: "text", value: unitDraft, maxLength: NAME_LENGTH, placeholder: this._texts.main_unit, "aria-label": texts.unit,
      oninput: () => { this._unitDraft = { unit: floor.unit, name: unit.value }; } });
    unit.dataset.focus = "unit";
    const ask = (what) => () => { this._asking = what; this._render(); };
    const picture = this._asking === "picture";
    const sure = (picture || this._asking === "floor") && el("div", { className: "row" }, el("p", { role: "alert" }, picture ? texts.sure_picture : this._fill(texts.sure, { name: floor.name })),
      this._button("btn danger full", "mdi:delete-outline", picture ? texts.yes_picture : texts.yes, () => (picture ? this._setImage(floor.id, null) : this._removeFloor(floor)), { disabled }),
      this._button("btn", null, this._texts.cancel, ask(null)));
    return el("div", { className: "card" }, el("h2", {}, this._outside ? this._texts.areas.card : texts.title), sure, name,
      usual.length > 0 && el("div", { className: "choices", role: "group", "aria-label": texts.suggest }, ...usual),
      el("div", {}, save),
      beside.length > 1 && el("div", { className: "row" }, move(-1, "mdi:arrow-left", texts.earlier), move(1, "mdi:arrow-right", texts.later)),
      this._units.length > 1 && el("h3", {}, texts.unit), this._units.length > 1 && unit,
      this._units.length > 1 && el("div", {}, this._button("btn", null, texts.save_unit, () => this._renameUnit(floor.unit, unit.value), { disabled })),
      !sure && el("div", { className: "row" },
        this._button("btn", "mdi:image-plus", floor.image ? texts.other_picture : texts.picture, () => this._choose(false), { disabled }),
        ...this._turnButtons(floor),
        floor.image && this._button("btn", null, texts.no_picture, ask("picture"), { disabled }),
        this._button("btn danger", "mdi:delete-outline", this._outside ? this._texts.areas.delete_plan : texts.remove, ask("floor"), { disabled })));
  }

  /** Below the plan, so that nobody has to search for it: to the dashboard, or to its switch while it is off. */
  _dashboardChip() {
    if (typeof this._dashboard !== "boolean" || this._editing) return null;
    const texts = this._texts.dashboard;
    if (this._dashboard) return this._anchor("/opus-house", { className: "chip" }, texts.open);
    const node = this._button("chip", "mdi:view-dashboard-outline", texts.title, () => {
      this._editing = true;
      this._house = false;
      this._stopLinking();
      this._selected = this._error = null;
      this._setMode("plan");
      this._render();
      const box = this.shadowRoot.querySelector('[data-focus="dashboard"]');
      box?.scrollIntoView({ block: "nearest" });
      box?.focus();
    });
    node.dataset.focus = "dashboard chip";
    return node;
  }

  /** The same plan as a page of its own to switch from, for everybody at home. */
  _dashboardCard() {
    // Missing where the page could not be set up.
    if (typeof this._dashboard !== "boolean") return null;
    const texts = this._texts.dashboard;
    const on = this._dashboard;
    const box = el("input", { type: "checkbox", checked: on, disabled: Boolean(this._busy), onchange: async () => {
      const answer = await this._change({ type: "opus_greennet/house/show", on: !on });
      if (!answer) return;
      this._dashboard = answer.shown;
      this._render();
    } });
    box.dataset.focus = "dashboard";
    const shared = this._dashboardAutomations;
    const share = on && el("input", { type: "checkbox", checked: shared, disabled: Boolean(this._busy), onchange: async () => {
      const answer = await this._change({ type: "opus_greennet/house/share_automations", on: !shared });
      if (!answer) return;
      this._dashboardAutomations = answer.shared;
      this._render();
    } });
    if (share) share.dataset.focus = "dashboard automations";
    return el("div", { className: "card" }, el("h2", {}, texts.title), el("p", { className: "muted" }, this._gateway.floors.length ? texts.text : texts.without),
      el("label", { className: "switch" }, box, texts.show), on && el("p", { className: "muted" }, texts.everybody),
      share && el("label", { className: "switch" }, share, texts.automations), share && el("p", { className: "muted" }, texts.automations_text),
      on && this._anchor("/opus-house", { className: "btn" }, texts.open));
  }

  /** All plans as a file, and back. */
  _filesCard() {
    const texts = this._texts.files;
    const disabled = Boolean(this._busy);
    const incoming = this._incoming;
    const others = this._hasOthers && !incoming && el("input", { type: "checkbox", checked: Boolean(this._withOthers), disabled, onchange: () => { this._withOthers = others.checked; } });
    if (others) others.dataset.focus = "with others";
    return el("div", { className: "card" }, el("h2", {}, texts.title), el("p", { className: "muted" }, texts.text),
      incoming ? el("div", { className: "row" },
        el("p", { role: "alert" }, incoming.same === 1 ? texts.same_one : this._fill(texts.same, { number: incoming.same })),
        this._button("btn danger", null, texts.replace, () => this._import(incoming.floors, true), { disabled }),
        this._button("btn", null, texts.add, () => this._import(incoming.floors, false), { disabled }),
        this._button("btn", null, this._texts.cancel, () => { this._incoming = null; this._render(); }))
        : el("div", { className: "row" },
          this._button("btn", "mdi:tray-arrow-down", texts.save, () => this._save(), { disabled }),
          this._button("btn", "mdi:tray-arrow-up", texts.load, () => this._planFiles.click(), { disabled })),
      others && el("label", { className: "switch" }, others, texts.others), others && el("p", { className: "muted" }, texts.others_text),
      el("p", { className: "muted" }, texts.warning));
  }

  /** Hand all plans of this gateway to the browser as a file. */
  async _save() {
    const answer = await this._change({ type: `${COMMAND}/export`, entry_id: this._gateway.entry_id, others: Boolean(this._hasOthers && this._withOthers) }, "file");
    if (!answer) return;
    const now = new Date();
    const day = [now.getFullYear(), now.getMonth() + 1, now.getDate()].map((part) => String(part).padStart(2, "0")).join("-");
    const content = JSON.stringify({ format: FILE_FORMAT, version: FILE_VERSION, floors: answer.floors });
    const url = URL.createObjectURL(new Blob([content], { type: "application/json" }));
    el("a", { href: url, download: `opus-grundriss-${day}.json` }).click();
    // The browser needs the address until the download has begun.
    setTimeout(() => URL.revokeObjectURL(url), 60000);
    const texts = this._texts.files;
    const note = [answer.left_out > 0 && (answer.left_out === 1 ? texts.kept_back_one : this._fill(texts.kept_back, { number: answer.left_out })),
      answer.gone.length > 0 && this._fill(texts.not_saved, { names: answer.gone.join(", ") }),
      answer.gone_others.length > 0 && this._fill(texts.not_saved_others, { names: answer.gone_others.join(", ") })].filter(Boolean);
    if (note.length) {
      this._note = [texts.file_saved, ...note];
      this._render();
    }
  }

  /** Read a file with plans; ask first if it would meet plans of the same name. */
  async _load(file) {
    this._error = this._note = this._incoming = null;
    let floors = null;
    try {
      const content = file.size <= FILE_BYTES ? JSON.parse(await file.text()) : null;
      if (content?.format === FILE_FORMAT && content.version <= FILE_VERSION && Array.isArray(content.floors) && content.floors.length) {
        ({ floors } = content);
      }
    } catch {
      // No JSON at all.
    }
    if (!floors) tell(new Error(`The chosen file with ${file.size} bytes holds no floor plans`));
    if (!floors || !this.isConnected) {
      this._error = "bad_file";
      this._render();
      return;
    }
    const key = (floor) => `${String(floor?.unit ?? "").toLowerCase()}\n${String(floor?.name ?? "").toLowerCase()}`;
    const present = new Set(this._gateway.floors.map(key));
    const same = floors.filter((floor) => present.has(key(floor))).length;
    if (same) {
      this._incoming = { floors, same };
      this._editing = true;
      this._house = false;
      this._mode = "plan";
      this._render();
      this._content.querySelector("[role='alert']")?.scrollIntoView({ block: "nearest" });
      return;
    }
    await this._import(floors, false);
  }

  /**
   * Return a plan of a file with only what a plan has. The file can come from anywhere, so its
   * picture is drawn again like one that is uploaded: that proves it is a picture, gives its
   * real size and leaves out what a photo tells about its place.
   */
  async _checked(floor) {
    const bad = { code: "bad_file" };
    if (!floor || typeof floor !== "object") throw bad;
    let picture = null;
    if (floor.picture !== null && floor.picture !== undefined) {
      const data = floor.picture?.data;
      if (typeof data !== "string" || data.length > IMAGE_BYTES * 4 / 3 + 4) throw bad;
      try {
        const bytes = Uint8Array.from(atob(data), (sign) => sign.charCodeAt(0));
        const drawn = await shrink(new Blob([bytes], { type: "image/jpeg" }));
        picture = { data: drawn.data, width: drawn.canvas.width, height: drawn.canvas.height };
      } catch (err) {
        tell(err);
        throw bad;
      }
    }
    const { name, unit, ratio, rooms = [], places = {} } = floor;
    // The same rules as in store.py, but before the first plan is sent.
    const named = (value) => typeof value === "string" && value.trim().replace(/\s+/g, " ").length <= NAME_LENGTH;
    const boxed = (box) => Array.isArray(box) && box.length === 4 && box.every((line) => typeof line === "number" && line >= 0 && line <= 1)
      && box[0] < box[2] && box[1] < box[3];
    const pointed = (corner) => Array.isArray(corner) && [2, 3].includes(corner.length)
      && corner.every((value) => typeof value === "number" && value >= 0 && value <= 1);
    if (!named(name) || !name.trim() || !Array.isArray(rooms) || rooms.length > MOST_ROOMS || !rooms.every((room) => named(room?.name) && boxed(room.box)
      && (room.corners === undefined || (Array.isArray(room.corners) && room.corners.length > 2 && room.corners.length <= MOST_CORNERS && room.corners.every(pointed))))
      || !places || typeof places !== "object" || Array.isArray(places)) throw bad;
    const checked = { name, unit, ratio, image_hidden: floor.image_hidden === true,
      rooms: rooms.map((room) => ({ name: room.name, box: room.box, ...(room.corners === undefined ? {} : { corners: room.corners }) })), places, picture };
    const signs = (Array.isArray(floor.signs) ? floor.signs : []).filter((sign) => Object.hasOwn(SIGN_ICONS, sign?.kind) && pointed(sign.at) && sign.at.length === 2);
    if (signs.length) checked.signs = signs.slice(0, MOST_SIGNS).map(({ kind, at }) => ({ kind, at }));
    const openings = (Array.isArray(floor.openings) ? floor.openings : []).filter((one) => Object.hasOwn(OPENING_ICONS, one?.kind) && pointed(one.at) && one.at.length === 2
      && typeof one.wide === "number" && one.wide > 0 && one.wide <= 1);
    if (openings.length) checked.openings = openings.slice(0, MOST_OPENINGS).map(({ kind, at, wide }) => ({ kind, at, wide }));
    // Devices of other brands on the house dashboard and what hangs on an output: Home Assistant looks which it knows.
    if (floor.others && typeof floor.others === "object") {
      checked.others = Object.fromEntries(Object.entries(floor.others).filter(([, at]) => pointed(at) && at.length === 2));
    }
    if (floor.names && typeof floor.names === "object") {
      checked.names = Object.fromEntries(Object.entries(floor.names).filter(([id, value]) => named(value) && (Object.hasOwn(places, id) || Object.hasOwn(checked.others || {}, id))));
    }
    if (Array.isArray(floor.alarms)) checked.alarms = floor.alarms.filter((output) => typeof output === "string");
    if (JSON.stringify(checked).length > MESSAGE_BYTES) throw bad;
    return checked;
  }

  /** Send the plans of a file one by one: a message has a largest size. */
  async _import(floors, replace) {
    const texts = this._texts.files;
    const entryId = this._gateway.entry_id;
    this._error = this._note = this._incoming = null;
    this._busy = "file";
    this._render();
    let first = null;
    let done = 0;
    const gone = new Set();
    const goneOthers = new Set();
    let failed = false;
    const key = (floor) => `${String(floor.unit ?? "").toLowerCase()}\n${String(floor.name ?? "").toLowerCase()}`;
    const taken = new Set();
    try {
      // All of them first: a file with one broken plan loads nothing.
      const checked = [];
      for (const floor of floors) checked.push(await this._checked(floor));
      await this._saved;
      // Those that are replaced need no room; the second of two with the same name does.
      const present = new Set(replace ? this._gateway.floors.map(key) : []);
      const added = checked.filter((floor) => !present.delete(key(floor))).length;
      if (this._gateway.floors.length + added > MOST_FLOORS) throw { code: "too_many" };
      for (const floor of checked) {
        // Two plans of the file with the same name both stay.
        const answer = await this._send({ type: `${COMMAND}/import_floor`, entry_id: entryId, floor, replace: replace && !taken.has(key(floor)) });
        taken.add(key(floor));
        first ||= answer.floor_id;
        done += 1;
        for (const name of answer.gone) gone.add(name);
        for (const name of answer.gone_others) goneOthers.add(name);
        failed ||= !answer.others_stored;
      }
    } catch (err) {
      window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
      this._error = err?.code in this._texts.errors ? err.code : "other";
    }
    this._busy = false;
    if (done) {
      this._note = [done === 1 ? texts.loaded_one : this._fill(texts.loaded, { number: done }),
        gone.size > 0 && this._fill(texts.gone, { names: [...gone].join(", ") }),
        goneOthers.size > 0 && this._fill(texts.gone_others, { names: [...goneOthers].join(", ") }), failed && texts.others_failed].filter(Boolean);
      this._floorId = first;
      this._editing = this._adding = false;
      this._selected = this._room = null;
      this._drawn.clear();
    }
    await this._read();
  }

  // -- saving ---------------------------------------------------------------------

  /** Note what a change is about: a part of this floor that is replaced as a whole, or all that is drawn on it. */
  _drawnFrom(floor, parts, message, old = floor) {
    // What it was made from is older than what was read since: then it must not replace that.
    if (floor.revisions && old.revisions) for (const part of parts) floor.revisions[part] = old.revisions[part];
    this._changes.set(message, { floor, parts });
    return message;
  }

  /** Send a change with the marks of what it was made from, and keep the new marks. */
  async _deliver(message) {
    const { floor, parts } = this._changes.get(message) || {};
    if (!floor?.revisions) return this._send(message);
    const answer = await this._send({ ...message, revisions: floor.revisions });
    // Only of what was sent: another part may have been changed by somebody else.
    for (const part of parts) if (answer?.revisions) floor.revisions[part] = answer.revisions[part];
    return answer;
  }

  /** Send a change; the page is read again when it did not work. */
  async _change(message, busy = "saving") {
    this._error = this._note = null;
    this._busy = busy;
    this._render();
    // What was moved just before belongs to it, for example in a file with all plans.
    await this._saved;
    try {
      return await this._deliver(message);
    } catch (err) {
      window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
      this._error = err?.code in this._texts.errors ? err.code : "other";
      return null;
    } finally {
      this._busy = false;
      // An answer that was on its way does not know the change.
      this._read();
    }
  }

  /** Where a device goes that was let go here: onto a sign, into the house or to the wall. */
  _ontoWall(id, at, exact) {
    const place = this._ontoSign(id, at);
    const inside = this._indoors(this._floor, id, place);
    // The sign of an electrical plan and the arrow keys are exact.
    return exact || place !== at ? inside : this._toWall(this._floor, id, inside);
  }

  /** Put a device somewhere on this floor; null takes it off the plan. */
  _put(id, at, keep = false, exact = false) {
    const wasWaiting = this._waiting;
    const index = wasWaiting.findIndex((device) => device.id === id);
    this._place(id, at ? this._ontoWall(id, at, exact) : at);
    if (!keep) {
      // Go on with the next one in the same room.
      const next = at && index >= 0 ? wasWaiting[index + 1] : null;
      this._selected = next && next.room === wasWaiting[index].room ? next.id : null;
    }
    this._error = null;
    this._render();
  }

  /** A device that is put onto a sign takes its place; the sign goes. */
  _ontoSign(id, at) {
    const floor = this._floor;
    const ratio = this._ratio(floor);
    const far = (sign) => Math.hypot((sign.at[0] - at[0]) * ratio, sign.at[1] - at[1]);
    const [near] = id === GATEWAY ? [] : (floor.signs || []).filter((sign) => far(sign) < ON_SIGN).sort((a, b) => far(a) - far(b));
    if (!near) return at;
    this._saveSigns(floor, floor.signs.filter((sign) => sign !== near));
    return near.at;
  }

  _place(id, at, floor = this._floor) {
    const { entry_id: entryId, floors } = this._gateway;
    for (const other of floors) if (at || other === floor) delete other.places[id];
    if (at) floor.places[id] = at;
    this._sendLater(`${entryId} ${id}`, { type: `${COMMAND}/place`, entry_id: entryId, floor_id: floor.id, device_id: id, at });
  }

  /** Save without making anybody wait; only the last state of each thing counts. */
  _sendLater(key, message) {
    this._unsent.delete(key);
    this._unsent.set(key, message);
    // An answer that is on its way does not know this change.
    clearTimeout(this._timer);
    this._reading += 1;
    // It is asked for again afterwards: it may have been about a new plan.
    if (this._fetching) this._later = true;
    this._fetching = false;
    if (!this._sending) this._saved = this._sendAll();
  }

  /** Send what waits, one after the other. */
  async _sendAll() {
    this._sending = true;
    let failed = null;
    while (this._unsent.size) {
      const [[key, message]] = this._unsent;
      this._unsent.delete(key);
      try {
        await this._deliver(message);
      } catch (err) {
        window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
        failed = err?.code in this._texts.errors ? err.code : "other";
      }
    }
    this._sending = false;
    if (!this.isConnected) return;
    if (failed) this._error = failed;
    if (failed || this._later) this._read();
    else this._timer = setTimeout(() => this._read(), REFRESH_MS);
  }

  /** Add a floor; the name and the apartment are those of the card unless they are given. */
  async _addFloor({ name, unit = this._addUnit() } = {}) {
    const { entry_id: entryId, floors } = this._gateway;
    const names = this._floorNames(unit);
    const title = name || (this._ownName || "").trim() || (names.includes(this._newName) ? this._newName : names[0])
      || this._fill(this._texts.next_name, { number: floors.filter((floor) => floor.unit === unit).length + 1 });
    const answer = await this._change({ type: `${COMMAND}/save_floor`, entry_id: entryId, name: title, unit });
    if (!answer) return null;
    this._floorId = answer.floor_id;
    this._adding = false;
    this._forgetNew();
    this._editing = true;
    this._mode = "rooms";
    this._selected = this._room = null;
    return answer.floor_id;
  }

  /** Put a floor where another one of its apartment is. */
  async _move(floor, other) {
    const { entry_id: entryId, floors } = this._gateway;
    await this._change({ type: `${COMMAND}/move_floor`, entry_id: entryId, floor_id: floor.id, to: floors.indexOf(other) });
  }

  /** Give an apartment another name, on all of its floors. */
  async _renameUnit(unit, name) {
    const { entry_id: entryId, floors } = this._gateway;
    const clean = name.trim().replace(/\s+/g, " ");
    if (clean === unit) return;
    for (const floor of floors.filter((other) => other.unit === unit)) {
      if (!await this._change({ type: `${COMMAND}/save_floor`, entry_id: entryId, floor_id: floor.id, name: floor.name, unit: clean })) return;
    }
    this._unitDraft = null;
  }

  async _rename(floor) {
    const { entry_id: entryId } = this._gateway;
    const name = this._draft.name;
    if (await this._change({ type: `${COMMAND}/save_floor`, entry_id: entryId, floor_id: floor.id, name })) this._draft = null;
  }

  async _removeFloor(floor) {
    this._asking = this._selected = this._room = null;
    await this._change({ type: `${COMMAND}/remove_floor`, entry_id: this._gateway.entry_id, floor_id: floor.id });
  }

  /** For a plan that was scanned on its side; missing while there is nothing to turn, off while a question is open. */
  _turnButtons(floor) {
    if (!floor.image && !floor.rooms.length) return [];
    const waits = floor.image && !this._picture(floor.image).node;
    return [["left", 3], ["right", 1]].map(([way, quarters]) => {
      const node = this._button("btn", `mdi:rotate-${way}`, this._texts.floor[`turn_${way}`], () => this._turn(floor, quarters), { disabled: Boolean(this._busy || waits || this._asked(floor)) });
      node.dataset.focus = `turn ${way}`;
      return node;
    });
  }

  /** Turn the plan by quarters clockwise; rooms, devices, signs, windows and doors turn along with the picture. */
  async _turn(floor, quarters) {
    let image = null;
    if (floor.image) {
      const { node } = this._picture(floor.image);
      if (!node) return;
      this._busy = "picture";
      this._render();
      try {
        await node.decode();
        const lying = el("canvas", { width: node.naturalHeight, height: node.naturalWidth });
        const context = lying.getContext("2d");
        context.translate(quarters === 1 ? lying.width : 0, quarters === 1 ? 0 : lying.height);
        context.rotate(quarters === 1 ? Math.PI / 2 : -Math.PI / 2);
        context.drawImage(node, 0, 0);
        const { data, canvas } = await shrink(lying);
        image = { data, width: canvas.width, height: canvas.height };
      } catch (err) {
        tell(err);
        this._busy = false;
        this._error = err?.code in this._texts.errors ? err.code : "no_image";
        this._render();
        return;
      }
    }
    // Where the devices were before does not fit any more.
    this._room = this._piece = this._marking = this._pane = this._movedBack = null;
    await this._change(this._drawnFrom(floor, ["image", "rooms", "signs", "openings"],
      { type: `${COMMAND}/set_image`, entry_id: this._gateway.entry_id, floor_id: floor.id, image, turned: quarters }), "picture");
  }

  async _setImage(floorId, image) {
    this._asking = null;
    const message = { type: `${COMMAND}/set_image`, entry_id: this._gateway.entry_id, floor_id: floorId, image };
    const floor = this._gateway.floors.find(({ id }) => id === floorId);
    return this._change(floor ? this._drawnFrom(floor, ["image"], message) : message, image ? "picture" : "saving");
  }

  /** Use pictures and PDFs: each picture and page for a new floor, or one for the floor that is shown. */
  async _take(files, items = []) {
    const [file, ...rest] = files;
    if (!file) { await this._takeAll(items); return; }
    if (file.type !== "application/pdf" && !/\.pdf$/i.test(file.name)) { await this._take(rest, [...items, { source: file, name: file.name }]); return; }
    this._error = null;
    this._busy = "pdf";
    this._render();
    const failed = (err) => {
      window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
      this._error = err?.code === "too_large" ? "too_large" : "no_pdf";
    };
    let pdf = null;
    try {
      pdf = await openPdf(file);
      if (pdf.numPages === 1) {
        const canvas = await pageOf(pdf, 1, IMAGE_SIDES[0], true);
        this._busy = false;
        pdf.loadingTask.destroy();
        await this._take(rest, [...items, { source: canvas, name: file.name }]);
        return;
      }
      const pages = [];
      for (let number = 1; number <= Math.min(PDF_PAGES, pdf.numPages); number += 1) pages.push(await pageOf(pdf, number, 360));
      this._sheets = { pdf, name: file.name, pages, chosen: new Set(), rest, items };
    } catch (err) {
      failed(err);
      pdf?.loadingTask.destroy();
    }
    this._busy = false;
    this._render();
  }

  /** The pages of a PDF, to choose the ones with a plan. */
  _sheetsCard() {
    const texts = this._texts.pages;
    const { pdf, name, pages, chosen, rest, items } = this._sheets;
    const single = !this._more;
    const done = () => { this._sheets = null; pdf.loadingTask.destroy(); };
    const take = async () => {
      this._busy = "pdf";
      this._render();
      const drawn = [];
      try {
        for (const number of [...chosen].sort((a, b) => a - b)) drawn.push({ source: await pageOf(pdf, number, IMAGE_SIDES[0], true), name: chosen.size > 1 ? "" : name });
      } catch (err) {
        window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
        this._error = "no_pdf";
      }
      this._busy = false;
      done();
      if (this._error) this._render();
      else await this._take(rest, [...items, ...drawn]);
    };
    return el("div", { className: "card empty" }, el("h2", {}, single ? texts.one : texts.title), !single && el("p", { className: "muted" }, texts.text),
      el("div", { className: "pages" }, ...pages.map((picture, at) => {
        const node = el("button", { type: "button", className: "page", "aria-pressed": String(chosen.has(at + 1)), disabled: Boolean(this._busy), onclick: () => {
          const had = chosen.has(at + 1);
          if (single) chosen.clear();
          if (had) chosen.delete(at + 1); else chosen.add(at + 1);
          this._render();
        } }, picture, el("span", {}, this._fill(texts.page, { number: at + 1 })));
        node.dataset.focus = `page ${at}`;
        return node;
      })),
      pdf.numPages > pages.length && el("p", { className: "muted" }, this._fill(texts.more, { number: pages.length })),
      el("div", { className: "row" }, this._button("run", null, single || chosen.size === 1 ? texts.take_one : texts.take, take, { disabled: !chosen.size || Boolean(this._busy) }),
        this._button("btn", null, this._texts.cancel, () => { done(); this._render(); }, { disabled: Boolean(this._busy) })));
  }

  async _takeAll(items) {
    const onto = this._onto;
    const unit = this._addUnit();
    let first = null;
    for (const { source, name: file } of items) {
      // Several pictures are named after their files where these tell the floor.
      const hint = items.length > 1 && file ? NAME_HINTS.findIndex((words) => words.test(file)) : -1;
      // A guess would be wrong too often, so the others are counted and named with one tap later.
      const name = items.length > 1 ? this._floorNames(unit).find((free) => free === this._texts.floor_names[hint])
        || this._fill(this._texts.next_name, { number: this._gateway.floors.filter((floor) => floor.unit === unit).length + 1 }) : undefined;
      const floorId = await this._takeOne(source, onto, { name, unit });
      if (!floorId) break;
      first ||= floorId;
    }
    if (!first) return;
    this._floorId = first;
    this._render();
  }

  /** Save a picture and look for its rooms; the floor it belongs to, or null. */
  async _takeOne(file, known, added) {
    this._error = null;
    this._busy = "picture";
    this._render();
    let image;
    try {
      image = await shrink(file);
    } catch (err) {
      window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
      this._busy = false;
      this._error = err?.code || "no_image";
      this._render();
      return null;
    }
    const { canvas, data } = image;
    canvas.words = file.words;
    const floorId = known || await this._addFloor(added);
    if (!floorId || !await this._setImage(floorId, { data, width: canvas.width, height: canvas.height })) return null;
    // The rooms of the picture before this one may still be on their way.
    await this._saved;
    await this._read();
    const floor = this._gateway?.floors?.find((item) => item.id === floorId);
    if (!floor || !this.isConnected) return null;
    if (!floor.rooms.length) {
      this._floorId = floorId;
      this._editing = true;
      this._mode = "rooms";
      await this._findRooms(canvas);
      this._frame?.scrollIntoView({ block: "nearest" });
    } else if (!isOutside(floor.name)) {
      // The rooms stay as they are; the signs belong to the new picture.
      this._busy = "looking";
      this._render();
      await new Promise((resolve) => { setTimeout(resolve, 50); });
      const { signs } = await this._readSigns(canvas);
      this._busy = false;
      const now = this._gateway?.floors?.find((item) => item.id === floorId);
      const free = now && this._freeSigns(now, signs);
      if (now && (free.length || now.signs)) this._saveSigns(now, free);
      this._render();
    }
    return floorId;
  }
};
