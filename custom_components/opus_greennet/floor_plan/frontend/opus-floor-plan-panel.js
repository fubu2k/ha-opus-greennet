/**
 * Floor plan tab of the page of the Opus GreenNet integration: a picture of
 * each floor with the devices on it, coloured by how well they are received.
 *
 * Plain custom element without build step or external code. Everything that
 * comes from Home Assistant or the gateway is set as text, never as HTML. The
 * strengths come from the link plan and the last days, so nothing is asked of
 * the gateway. A picture is made smaller in the browser and kept by Home Assistant.
 */

/** Files of this page that are only loaded when somebody needs them, with the same mark of the version. */
const partOfPage = (name) => { const url = new URL(name, import.meta.url); url.search = new URL(import.meta.url).search; return url.href; };
// All parts are asked for at once, so that they do not arrive one after the other.
for (const name of ["opus-plan-tools.js", "opus-plan-style.js", "opus-plan-rooms.js", "opus-plan-house.js", "opus-plan-links.js", "opus-plan-placing.js"]) import(partOfPage(name)).catch(() => {});
const {
  area, around, AT_WALL, COMMAND, COMMAND_DAYS, COMMAND_DEVICES, cornersOf, CROWD, DOOR, el, GATEWAY, HOUSE_DOOR,
  icon, IN_WALL, inside, isCalm, isOutside, isTree, JOIN_GAP, KIND_ICONS, LEVEL_COLOURS, LEVELS, NAME_LENGTH,
  NAME_SPACE, outline, REFRESH_MS, RETRY_MS, ROOF, ROOMY, roomyBox, share, shared, sizeOf, svg, tell, TEXTS, TITLE,
  UNNAMED, WALL_SIDE, wallsOf, wordsOf, ZOOMS,
} = await import(partOfPage("opus-plan-tools.js"));
const { STYLE } = await import(partOfPage("opus-plan-style.js"));
const { withRooms } = await import(partOfPage("opus-plan-rooms.js"));
const { withHouse } = await import(partOfPage("opus-plan-house.js"));
const { withLinks } = await import(partOfPage("opus-plan-links.js"));
const { withPlacing } = await import(partOfPage("opus-plan-placing.js"));

class OpusFloorPlanPanel extends withPlacing(withLinks(withHouse(withRooms(HTMLElement)))) {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.shadowRoot.addEventListener("focusout", () => this._catchUp());
    // By gateway: its devices and its floors.
    this._gateways = null;
    // What was on the screen last, and when something was put onto the plan.
    this._shown = null;
    this._fresh = null;
    this._days = null;
    this._daysFailed = false;
    this._lost = false;
    this._error = null;
    this._busy = false;
    this._entry = null;
    this._floorId = null;
    this._editing = false;
    // The device whose place is being set, or whose values are shown.
    this._selected = null;
    this._mode = "devices";
    this._room = null;
    // The chosen wall ("w2") or corner ("c2") of that room.
    this._piece = null;
    this._basis = "last";
    this._names = false;
    // Whether the plan is about the reception; the house dashboard is not.
    this._strengths = true;
    // Classes for what only the house dashboard shows.
    this._tones = [];
    this._zoom = 0;
    // The room that fills the plan, and where the last one was on the screen.
    this._open = null;
    this._from = null;
    // By gateway: which buttons control which outputs.
    this._choices = new Map();
    // What the page is not sure of, by floor: several plans can be taken at once.
    this._maybes = new Map();
    // What is being linked in the plan; null while it is only looked at.
    this._link = null;
    // Whether all floors are shown at once, and the full room whose devices are listed there.
    this._house = false;
    this._listed = null;
    // The sign of an electrical plan that is chosen, and the PDF whose pages are being chosen.
    this._sign = null;
    // The window or door that is chosen, and what the next tap draws.
    this._pane = null;
    this._drawingNow = null;
    this._sheets = null;
    // The settings of the chosen device while they are read, changed or written.
    this._tune = null;
    this._asking = null;
    // Whether another floor is being added.
    this._adding = false;
    // Floors whose rooms were changed since; true for one that had none before.
    this._drawn = new Map();
    /** Devices whose room somebody does not want to tell now. */
    this._notNow = new Set();
    // Gardens whose areas the page made out itself.
    this._recognised = new Set();
    // Addresses of the pictures that were loaded; null for one that is missing.
    this._pictures = new Map();
    this._reading = 0;
    // Changes that were not sent yet, by device or floor.
    this._unsent = new Map();
    // Which floor a change is about, to send along what of it was known.
    this._changes = new WeakMap();
  }

  set hass(hass) {
    this._hass = hass;
    if (this._menu) this._menu.hass = hass;
    const locale = `${hass.locale?.language}|${hass.language}`;
    if (this._language !== locale) {
      this._language = locale;
      this._build();
    }
    this._start();
    const before = this._lastHass;
    this._lastHass = hass;
    if (!before || this._changed(before, hass)) this._showSoon(before?.states);
  }

  /** The entities whose states this page shows. */
  _watched() {
    // Before the devices are here nothing is shown, and what belongs to them is not known.
    if (!this._gateways) return [];
    const outputs = [...this._outputs().values()].flatMap((found) => found.outputs);
    return [...outputs, ...[...this._ownOf.values()].flat().map((entity) => entity.entity_id)];
  }

  /** Whether Home Assistant tells anything new that this page shows; most news is about something else. */
  _changed(before, now) {
    return ["entities", "devices", "connected"].some((part) => before[part] !== now[part])
      || (before.states !== now.states && this._watched().some((entity) => before.states[entity] !== now.states[entity]));
  }

  /** Several changes at once are drawn together with the next picture on the screen. */
  _showSoon(before) {
    this._newsSince ??= before;
    // A hidden page gets no pictures, but still has to notice what was done.
    if (document.hidden) this._showChanges();
    else this._showing ??= requestAnimationFrame(() => this._showChanges());
  }

  _showChanges() {
    const before = this._newsSince;
    this._forgetChanges();
    this._showLive();
    this._showNews(before);
    // Not under somebody's finger, and not while something is being typed.
    if (!this._frame || this._dragging || this._heatNow() === this._heatDrawn) return;
    if (!["input", "select"].includes(this.shadowRoot.activeElement?.localName)) this._render();
  }

  /** What was held back while something was typed; later, so that the tap that ended it still finds its button. */
  _catchUp() {
    clearTimeout(this._catching);
    this._catching = setTimeout(() => {
      if (this._started && this._lastHass) this._showSoon(this._lastHass.states);
    }, 500);
  }

  _forgetChanges() {
    if (this._showing) cancelAnimationFrame(this._showing);
    this._showing = this._newsSince = null;
  }

  set narrow(narrow) {
    this._narrow = narrow;
    if (this._menu) this._menu.narrow = narrow;
  }

  set pages(pages) {
    const known = JSON.stringify(this._pages?.tabs.map((tab) => tab.path));
    this._pages = pages;
    if (this._main && known !== JSON.stringify(pages.tabs.map((tab) => tab.path))) this._build();
  }

  connectedCallback() {
    // Back from setting the password: everything is as it was left.
    if (shared.leftFor?.page === this.localName) {
      if (Date.now() - shared.leftFor.time < 15 * 60000) Object.assign(this, shared.leftFor.state);
      shared.leftFor = null;
    }
    this._start();
  }

  disconnectedCallback() {
    this._started = false;
    this._forgetChanges();
    clearTimeout(this._catching);
    this._resized?.disconnect();
    Promise.resolve(this._following?.stop?.()).catch(() => {});
    this._following = this._job = null;
    // A job goes on without the page; what it did shows in the lines.
    this._stopLinking();
    this._stopTuning();
    this._reading += 1;
    clearTimeout(this._timer);
    for (const picture of this._pictures.values()) if (picture.url) URL.revokeObjectURL(picture.url);
    this._pictures.clear();
  }

  _start() {
    if (this._started || !this._hass || !this.isConnected) return;
    this._started = true;
    // How much room there is decides which rooms are too full.
    this._resized ??= new ResizeObserver(() => {
      // Drawn while the page was hidden, it had no width yet; a hidden page is not drawn for its size.
      if (this._drawnFor !== undefined && this._content.clientWidth && !this._dragging
        // A turned tablet can keep its width, when the sidebar of Home Assistant comes or goes with it.
        && (Math.abs(this._content.clientWidth - this._drawnFor) > 24 || this._wide !== this._content.classList.contains("wide"))
        // While editing only when the cards move beside the plan or below it, as on a tablet that is turned.
        && (!this._editing || this._small || this._wide !== this._content.classList.contains("wide"))) this._render();
    });
    this._resized.observe(this);
    this._followJobs();
    this._read();
  }

  get _german() {
    return /^de\b/i.test(this._hass.locale?.language || this._hass.language || "");
  }

  get _texts() {
    return this._german ? TEXTS.de : TEXTS.en;
  }

  _fill(text, values) {
    return text.replace(/\{(\w+)\}/g, (whole, key) => (values[key] === undefined ? whole : String(values[key])));
  }

  _send(message) {
    return this._hass.connection.sendMessagePromise(message);
  }

  _url(tab, rest = "") {
    return this._pages?.tabs.some((item) => item.path === tab) ? `${this._pages.url}/${tab}${rest}` : null;
  }

  /** A link that stays inside the page of Home Assistant. */
  _anchor(href, props, text) {
    return el("a", { href, ...props, onclick: (event) => {
      if (event.defaultPrevented || event.button || event.metaKey || event.ctrlKey || event.shiftKey) return;
      event.preventDefault();
      window.history.pushState(null, "", href);
      window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
    } }, text);
  }

  // -- reading --------------------------------------------------------------------

  /** Read places and strengths; from Home Assistant only, the gateway is not asked. */
  async _read() {
    clearTimeout(this._timer);
    // A change can end after the page was left; coming back reads anew.
    if (!this.isConnected) return;
    // Until everything is saved, the answer would undo it.
    this._later = Boolean(this._sending);
    if (this._later) {
      this._render();
      return;
    }
    const mine = ++this._reading;
    this._fetching = true;
    let wait = REFRESH_MS;
    const days = this._send({ type: COMMAND_DAYS }).then((answer) => answer, (err) => { if (err?.code !== "unknown_command") tell(err); return null; });
    try {
      const [plans, devices] = await Promise.all([this._send({ type: `${COMMAND}/get` }), this._send({ type: COMMAND_DEVICES })]);
      if (mine !== this._reading) return;
      this._linkModule = plans.link_module;
      this._trial = Boolean(plans.repeater_trial);
      this._dashboard = plans.house;
      this._dashboardAutomations = plans.house_automations;
      this._hasOthers = plans.house_others === true;
      this._gateways = plans.gateways.map((gateway) => {
        const known = devices.gateways.find((item) => item.entry_id === gateway.entry_id);
        return { ...gateway, title: known?.title || "", loaded: Boolean(known?.loaded), limits: known?.signal_limits,
          devices: (known?.devices || []).filter((device) => device.state === "known"
            || (device.state === "deleted" && !device.id.startsWith("…"))).concat(this._radioOnly(known?.devices)) };
      });
      this._lost = false;
      if (this._gateways.some((gateway) => !gateway.loaded)) wait = RETRY_MS;
    } catch (err) {
      window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
      if (mine !== this._reading) return;
      // While Home Assistant starts, the commands do not exist yet.
      this._lost = err?.code !== "unknown_command";
      wait = RETRY_MS;
    }
    const answer = await days;
    if (mine !== this._reading) return;
    this._fetching = false;
    this._daysFailed = answer === null;
    if (answer) this._days = new Map(answer.gateways.map((gateway) => [gateway.entry_id,
      new Map(gateway.devices.map((device) => [device.device_id.toUpperCase(), device]))]));
    // Not under somebody's finger, and not while a name is being typed.
    const typed = this.shadowRoot.activeElement;
    if (this._dragging) this._stale = true;
    else if (typed?._was === undefined || typed.value === typed._was) this._render();
    this._timer = setTimeout(() => this._read(), wait);
    // Back from the page “Backup”: the rules for linking are not there yet, nor whether a password is set.
    if (this._link && !this._choices.has(this._gateway?.entry_id)) {
      this._loadLinks();
      this._lookForPassword();
    }
  }

  /** Wall switches and sensors that the gateway does not list; links of other devices name them. */
  _radioOnly(devices = []) {
    return devices.filter(({ state, kind }) => ["unknown", "named"].includes(state) && ["button", "sensor"].includes(kind))
      .map((device) => ({ ...device, id: device.key, state: "radio",
        name: device.name || this._fill(device.kind === "button" ? this._texts.radio_switch : this._texts.radio_sensor, { id: device.id }) }));
  }

  get _gateway() {
    return this._gateways?.find((gateway) => gateway.entry_id === this._entry) || this._gateways?.[0];
  }

  /** Whether the plan that is shown is one of the garden. */
  get _outside() {
    return isOutside(this._floor?.name || "");
  }

  /** A garden has areas where a house has rooms. */
  get _roomTexts() {
    const { rooms, areas } = this._texts;
    return this._outside ? { ...rooms, ...areas } : rooms;
  }

  get _floor() {
    const floors = this._gateway?.floors || [];
    return floors.find((floor) => floor.id === this._floorId) || floors[0];
  }

  _device(id) {
    return this._gateway.devices.find((device) => device.id.toUpperCase() === id);
  }

  _nameOf(id) {
    return id === GATEWAY ? this._texts.gateway : this._device(id)?.name || this._gateway.gone?.opus[id] || id;
  }

  /** Devices without a place on any floor, by room and name. */
  get _waiting() {
    const placed = new Set(this._gateway.floors.flatMap((floor) => Object.keys(floor.places)));
    const compare = (a, b) => a.localeCompare(b, this._german ? "de" : "en", { numeric: true });
    const devices = this._gateway.devices.filter((device) => device.state !== "deleted" && !placed.has(device.id.toUpperCase()))
      .map((device) => ({ id: device.id.toUpperCase(), name: device.name || device.id, room: this._roomOf(device), kind: device.kind }))
      .sort((a, b) => (!a.room) - (!b.room) || compare(a.room, b.room) || compare(a.name, b.name));
    if (!placed.has(GATEWAY)) devices.unshift({ id: GATEWAY, name: this._texts.gateway, room: null, kind: GATEWAY });
    return devices;
  }

  /** How a device is received: the strength to show and how it is rated. */
  _signal(device) {
    if (!device || device.state !== "known") return { level: "none", dbm: null };
    if (this._basis === "last") return { level: device.signal || "none", dbm: device.dbm };
    const values = this._days?.get(this._gateway.entry_id)?.get(device.id.toUpperCase());
    const { direct_dbm: direct = null, repeater_dbm: repeater = null } = values?.values || {};
    const limits = this._gateway.limits;
    const weak = (dbm) => (device.tables_expected ? dbm <= limits.actuator : dbm < limits.other);
    if (direct === null && repeater === null) return { level: "none", dbm: null, values };
    // What nobody heard directly only arrives because of the repeater.
    if (direct === null) return { level: weak(repeater) ? "weak" : "relayed", dbm: repeater, values };
    if (direct > limits.good) return { level: "good", dbm: direct, values };
    if (!weak(direct)) return { level: "close", dbm: direct, values };
    return { level: values.advice === "repeater_helps" ? "relayed" : "weak", dbm: direct, values };
  }

  // -- frame of the page ----------------------------------------------------------

  _build() {
    const texts = this._texts;
    this._menu = el("ha-menu-button");
    this._menu.hass = this._hass;
    this._menu.narrow = this._narrow;
    const views = [["devices", "", texts.views.list], ["links", "/reception", texts.views.reception], ["floor-plan", "", texts.views.plan]]
      .filter(([tab]) => this._url(tab)).map(([tab, rest, text]) =>
        this._anchor(this._url(tab === "links" ? "devices" : tab, rest) || "#", tab === "floor-plan" ? { "aria-current": "page" } : {}, text));
    this._files = el("input", { type: "file", accept: "image/*,application/pdf,.pdf", hidden: true, onchange: () => {
      const files = [...this._files.files];
      this._files.value = "";
      if (files.length) this._take(files);
    } });
    this._planFiles = el("input", { type: "file", accept: ".json,application/json", hidden: true, onchange: () => {
      const [file] = this._planFiles.files;
      this._planFiles.value = "";
      if (file) this._load(file);
    } });
    this._content = el("div", { className: "stage" });
    this._main = el("main", {}, el("nav", { className: "views main", "aria-label": texts.views.label, hidden: !views.length }, ...views),
      this._content, this._files, this._planFiles);
    this.shadowRoot.replaceChildren(
      el("style", { textContent: STYLE }),
      el("div", { className: "bar" }, this._menu, el("div", { className: "title" }, TITLE)),
      // The frame of the page puts its tabs here.
      el("slot", { name: "tabs" }),
      this._main,
    );
    this._render();
  }

  _button(className, name, text, onclick, props = {}) {
    return el("button", { type: "button", className, onclick, ...props }, name && icon(name), text);
  }

  /** Whether the cards fit beside the plan. The page counts, not the window: the menu of Home Assistant takes its share. */
  get _wide() {
    return this._content.clientWidth >= 700;
  }

  /** Too small to change a plan with a finger: a phone, also when it is turned, or a narrow window. */
  get _small() {
    const width = this._content.clientWidth;
    return width > 0 && Math.min(width, window.screen.width, window.screen.height) < 560;
  }

  /** What the cards beside the plan take of its width. */
  get _besideWidth() {
    return this._wide ? Math.min(320, Math.max(250, this._content.clientWidth * 0.34)) + 16 : 0;
  }

  /** How tall the plan may get. */
  get _tall() {
    return Math.max(this._fitted ? 260 : 380, window.innerHeight - (this._fitted || 350));
  }

  /** While editing beside the cards, the plan takes what is left of the window. True if it has to be drawn again. */
  _fit() {
    const wide = this._wide;
    this._content.classList.toggle("wide", wide);
    this._main.classList.toggle("editing", Boolean(wide && this._editing && this._content.querySelector(".work")));
    const work = this._content.querySelector(".work");
    let fitted = null;
    if (work && wide) {
      const top = this._main.getBoundingClientRect().top;
      const over = this._main.offsetTop - top;
      this._main.style.setProperty("--work-top", `${Math.round(work.getBoundingClientRect().top + over)}px`);
      if (this._editing && this._frame) {
        const looks = this._frame.nextElementSibling?.offsetHeight || 0;
        fitted = Math.round(this._frame.getBoundingClientRect().top + over + looks + 34);
        // A longer hint above the plan makes it smaller once, not back and forth.
        if (this._fitted) fitted = Math.max(fitted, this._fitted);
      }
    }
    if (fitted === (this._fitted ?? null)) return false;
    this._fitted = fitted;
    for (const [name, value] of [["--away", fitted], ["--least", fitted && 260]]) {
      if (value) this._main.style.setProperty(name, `${value}px`);
      else this._main.style.removeProperty(name);
    }
    return Boolean(this._frame);
  }

  _render() {
    const texts = this._texts;
    if (!this._gateways) {
      this._content.replaceChildren(el("p", { className: "muted", role: "status" }, this._lost ? texts.failed : texts.loading));
      return;
    }
    // A window that became too small: what was changed is saved, and the plan can still be read.
    if (this._small && (this._editing || this._adding) && !this._leaving) {
      this._leaving = true;
      this._leave();
      this._leaving = false;
    }
    // A new plan can arrive while the whole house is looked at; only a single plan can be changed.
    if (this._editing) this._house = false;
    if (this._room === null) this._denting = false;
    if (this._denting !== "join") this._joinNote = false;
    // Drawn anew, but what was in use stays as it was.
    const active = this.shadowRoot.activeElement;
    const focus = active?.dataset.focus;
    const range = active?.localName === "input" ? [active.selectionStart, active.selectionEnd] : null;
    const { scrollLeft = 0, scrollTop = 0 } = this._frame || {};
    const listTop = this._list?.scrollTop || 0;
    // The cards beside the plan stay where they were, unless they are about something else now.
    const cards = () => this._content.querySelector(".work > .side, .work > .card");
    const about = `${this._editing} ${this._mode} ${this._room} ${this._editing || this._selected} ${this._floorId}`;
    const cardTop = about === this._about ? cards()?.scrollTop || 0 : 0;
    this._about = about;
    this._frame = this._list = null;
    this._content.replaceChildren(...this._parts());
    if (this._fit()) {
      this._frame = this._list = null;
      this._content.replaceChildren(...this._parts());
    }
    if (cardTop && cards()) cards().scrollTop = cardTop;
    if (this._frame) { this._frame.scrollLeft = scrollLeft; this._frame.scrollTop = scrollTop; }
    if (this._opening) this._toDevices();
    this._opening = false;
    // On a phone the rows of plans are wider than the screen: the chosen one stays in view.
    for (const row of this._content.querySelectorAll(".floors-row")) {
      const chosen = row.querySelector("[aria-pressed='true']");
      if (chosen) row.scrollLeft = chosen.offsetLeft - row.offsetLeft - (row.clientWidth - chosen.offsetWidth) / 2;
    }
    if (this._list) this._list.scrollTop = listTop;
    if (this._outside && this._frame && !this._house) {
      // Around a small area there is only lawn: its name may be wider than itself.
      for (const label of this._frame.querySelectorAll(".label:not(.middle)")) {
        if (label.scrollWidth <= label.clientWidth) continue;
        label.style.left = `${(label.offsetLeft + label.offsetWidth / 2) / label.offsetParent.clientWidth * 100}%`;
        label.classList.add("wide");
      }
    }
    this._fitLabels();
    this._heatDrawn = this._heatNow();
    this._showLive(true);
    this._placeNames();
    // Measured before its letters were there, a name that fits seems too wide.
    if (document.fonts?.status === "loading" && !this._lettering) {
      this._lettering = true;
      document.fonts.ready.then(() => {
        this._lettering = false;
        if (this.isConnected && !this._dragging) this._render();
      });
    }
    this._grow();
    this._enter();
    if (!focus) return;
    const again = [...this._content.querySelectorAll("[data-focus]")].find((node) => node.dataset.focus === focus);
    again?.focus({ preventScroll: true });
    if (range && again?.type === "text") again.setSelectionRange(...range);
  }

  /** A long name of a room gets smaller and then takes more lines before it is cut, as far as it stays readable. */
  _fitLabels() {
    if (!this._frame || this._outside || this._house) return;
    const text = document.createRange();
    for (const label of this._frame.querySelectorAll(".label:not(.middle)")) {
      if (!label.clientWidth) continue;
      const { fontSize, paddingLeft } = getComputedStyle(label);
      // scrollWidth is rounded: the part of a pixel that is missing there is enough to cut a name.
      text.selectNodeContents(label);
      const wide = text.getBoundingClientRect().width;
      const space = label.getBoundingClientRect().width - Number.parseFloat(paddingLeft);
      if (wide <= space) continue;
      const size = Number.parseFloat(fontSize) * (space - 4) / wide;
      if (size >= 11) {
        label.style.fontSize = `${Math.floor(size * 10 - 1) / 10}px`;
        continue;
      }
      label.style.fontSize = "11px";
      label.classList.add("folded");
      // A browser without the syllables of this language cuts it as before.
      if (label.scrollWidth > label.clientWidth) label.classList.remove("folded");
    }
  }

  _parts() {
    const texts = this._texts;
    const gateway = this._gateway;
    if (!gateway) return [el("div", { className: "card" }, texts.no_gateway)];
    const parts = [el("p", { className: "muted intro" }, texts.intro)];
    if (this._gateways.length > 1) {
      const choice = el("select", { "aria-label": texts.gateway_choice, onchange: () => {
        this._leave();
        this._entry = choice.value;
        this._stopLinking();
        this._floorId = this._open = this._selected = this._listed = null;
        this._house = false;
        this._render();
      } }, ...this._gateways.map((item) => el("option", { value: item.entry_id }, item.title)));
      // What is on its way or being chosen belongs to this one.
      choice.disabled = Boolean(this._busy || this._sheets);
      choice.value = gateway.entry_id;
      choice.dataset.focus = "gateways";
      parts.push(choice);
    }
    if (this._lost) parts.push(el("p", { className: "muted", role: "status" }, texts.failed));
    if (!gateway.floors) return [...parts, el("div", { className: "card", role: "alert" }, texts.unreadable)];
    if (!gateway.loaded) parts.push(el("p", { className: "muted", role: "status" }, texts.starting));
    if (this._note) parts.push(el("div", { className: "card", role: "status" }, ...this._note.map((line) => el("p", {}, line))));
    if (this._error) parts.push(el("div", { className: "card alert", role: "alert" }, icon("mdi:alert-circle"),
      el("p", {}, texts.errors[this._error] || texts.errors.other)));
    if (this._busy === "pdf") parts.push(el("p", { role: "status" }, texts.pages.reading));
    if (this._busy === "picture") parts.push(el("p", { role: "status" }, texts.saving_picture));
    if (this._busy === "file") parts.push(el("p", { role: "status" }, texts.files.working));
    if (this._busy === "looking") parts.push(el("p", { role: "status" }, this._roomTexts.looking));
    if (this._sheets) return [...parts, this._sheetsCard()];
    if (!gateway.floors.length) return [...parts, this._empty(), this._dashboardCard()];
    if (this._adding) return [...parts, this._floors(), this._empty()];
    return [...parts, this._floors(), this._tools(), this._work()];
  }

  /** Choose files, for a new floor or as the picture of this one. */
  _choose(more) {
    this._more = more;
    // Somebody may look at another plan while the file is read.
    this._onto = more ? null : this._floor.id;
    this._files.multiple = more;
    this._files.click();
  }

  /** What a device is, as a code that has an icon and a word. */
  _kind(id) {
    // What the device announces tells more than the kind of its entities.
    const kind = this._gateway.symbols?.[id] || this._device(id)?.kind;
    return kind in KIND_ICONS && kind in this._texts.kinds ? kind : "unknown";
  }

  /** The apartments in the order of their first floor. A home without any has one, which has no name. */
  get _units() {
    return [...new Set((this._gateway?.floors || []).map(({ unit }) => unit))];
  }

  /** Names for a new floor that no other one in its apartment has; null is a new apartment. */
  _floorNames(unit) {
    const used = new Set(this._gateway.floors.filter((floor) => floor.unit === unit).map(({ name }) => name));
    return this._texts.floor_names.filter((name) => !used.has(name));
  }

  /** The apartment a new floor goes to. */
  _addUnit() {
    const typed = this._unitOpen ? (this._newUnit || "").trim().replace(/\s+/g, " ") : "";
    return typed || (this._units.includes(this._pickedUnit) ? this._pickedUnit : this._floor?.unit || "");
  }

  _forgetNew() {
    this._unitOpen = false;
    this._newUnit = this._ownName = "";
    this._pickedUnit = undefined;
  }

  /** The way to the first floor or to another one. */
  _empty() {
    const { empty, add } = this._texts;
    if (this._small) return el("div", { className: "card empty" }, el("h2", {}, empty.title), el("p", {}, this._texts.small_empty));
    const typing = Boolean(this._unitOpen);
    const units = this._units;
    const unit = this._addUnit();
    // Every name is free in an apartment that is new.
    const names = this._floorNames(typing ? null : unit);
    const chosen = names.includes(this._newName) ? this._newName : names[0];
    const disabled = Boolean(this._busy);
    const chips = names.map((name) => {
      const node = this._button("chip", null, name, () => { this._newName = name; this._ownName = ""; this._render(); },
        { "aria-pressed": String(!this._ownName && name === chosen) });
      node.dataset.focus = `new ${name}`;
      return node;
    });
    const own = el("input", { type: "text", value: this._ownName || "", maxLength: NAME_LENGTH, placeholder: add.own, "aria-label": add.own, oninput: () => {
      this._ownName = own.value;
      chips.forEach((chip) => chip.setAttribute("aria-pressed", String(!own.value.trim() && chip.textContent === chosen)));
    } });
    own.dataset.focus = "own name";
    const unitName = typing && el("input", { type: "text", value: this._newUnit || "", maxLength: NAME_LENGTH, placeholder: add.unit_name,
      "aria-label": add.unit_name, oninput: () => { this._newUnit = unitName.value; } });
    if (unitName) unitName.dataset.focus = "unit name";
    // Only a home that has an apartment is asked about it.
    const asked = units.length > 1 || typing;
    const where = this._adding && el("div", { className: "row units", role: "group", "aria-label": add.unit },
      ...(asked ? units.map((name) => {
        const node = this._button("chip", null, name || this._texts.main_unit, () => {
          this._pickedUnit = name;
          this._unitOpen = false;
          this._render();
        }, { "aria-pressed": String(!typing && name === unit) });
        node.dataset.focus = `to ${name}`;
        return node;
      }) : []),
      unitName || this._button("chip", "mdi:home-plus-outline", add.new_unit, () => {
        this._unitOpen = true;
        this._render();
        this._content.querySelector("[data-focus='unit name']")?.focus();
      }));
    return el("div", { className: "card empty" }, el("h2", {}, this._adding ? add.title : empty.title), !this._adding && el("p", {}, empty.text),
      el("p", {}, add.which), el("div", { className: "row", role: "group", "aria-label": add.which }, ...chips, own),
      asked && el("p", {}, add.unit), where,
      el("div", { className: "row" },
        this._button("run", "mdi:image-plus", empty.picture, () => this._choose(true), { disabled }),
        this._button("btn", null, empty.blank, () => this._addFloor(), { disabled }),
        this._adding && this._button("btn", null, this._texts.cancel, () => { this._adding = false; this._forgetNew(); this._render(); })),
      !this._adding && el("div", {}, this._button("btn", "mdi:tray-arrow-up", this._texts.files.first, () => this._planFiles.click(), { disabled })),
      el("p", { className: "muted" }, add.several), el("p", { className: "muted" }, empty.pdf), el("p", { className: "muted" }, this._dashboard ? empty.everybody : empty.privacy));
  }

  _floors() {
    const texts = this._texts;
    const units = this._units;
    const { unit } = this._floor;
    const go = (floor) => () => {
      this._farther();
      this._finishRooms();
      this._floorId = floor.id;
      this._sign = null;
      this._adding = this._house = false;
      this._forgetNew();
      this._asking = this._room = this._open = this._listed = null;
      // What is being placed can go to any floor, and a link too.
      if (!this._editing && !this._link) this._selected = null;
      this._render();
    };
    const add = this._button("chip", "mdi:plus", texts.add_floor, () => {
      this._finishRooms();
      this._adding = true;
      this._stopLinking();
      this._selected = this._room = this._asking = null;
      this._render();
    }, { disabled: Boolean(this._busy), "aria-pressed": String(Boolean(this._adding)) });
    add.dataset.focus = "add";
    const floors = this._gateway.floors;
    const all = floors.filter((floor) => floor.unit === unit);
    const house = this._button("chip", "mdi:layers-triple-outline", texts.house, () => this._showHouse(), { "aria-pressed": String(this._house && !this._adding) });
    house.dataset.focus = "house";
    return el("div", { className: "plans" },
      // The apartments only show once there is more than one.
      units.length > 1 && el("div", { className: "row floors-row units", role: "group", "aria-label": texts.units }, ...units.map((name) => {
        const node = this._button("chip", "mdi:home-outline", name || texts.main_unit, () => {
          const house = this._house;
          go(floors.find((floor) => floor.unit === name))();
          if (house && floors.filter((floor) => floor.unit === name).length > 1) this._showHouse();
        },
          { "aria-pressed": String(name === unit) });
        node.dataset.focus = `unit ${name}`;
        return node;
      })),
      el("div", { className: "row floors-row", role: "group", "aria-label": texts.floors },
        all.length > 1 && house, ...all.map((floor) => {
          const node = this._button("chip", isOutside(floor.name) ? "mdi:tree-outline" : null, floor.name, go(floor), { "aria-pressed": String(!this._adding && !this._house && floor === this._floor) });
          node.dataset.focus = `floor ${floor.id}`;
          return node;
        }), !this._small && add));
  }

  _tools() {
    const texts = this._texts;
    const choose = (basis) => {
      const node = this._button("", null, texts.basis[basis], () => { this._basis = basis; this._render(); },
        { "aria-pressed": String(this._basis === basis) });
      node.dataset.focus = `basis ${basis}`;
      return node;
    };
    const edit = this._button(this._editing ? "run" : "btn", this._editing ? "mdi:check" : "mdi:pencil",
      this._editing ? texts.done : texts.edit, () => {
        if (this._editing) this._leave();
        else {
          this._editing = true;
          this._house = false;
          this._stopLinking();
          this._selected = this._error = null;
          const { rooms, name: plan } = this._floor;
          this._mode = (!rooms.length && !isOutside(plan)) || rooms.some(({ name }) => UNNAMED.test(name)) ? "rooms" : "devices";
          if (this._mode === "rooms") this._open = null;
        }
        this._render();
      });
    edit.dataset.focus = "edit";
    const mode = (name) => {
      const node = this._button("", null, name === "rooms" && this._outside ? texts.areas.mode : texts.modes[name], () => this._setMode(name), { "aria-pressed": String(this._mode === name) });
      node.dataset.focus = `mode ${name}`;
      return node;
    };
    return el("div", { className: "row spread tools" }, this._editing
      ? el("div", { className: "views", role: "group", "aria-label": texts.modes.label }, mode("rooms"), mode("devices"), mode("plan"))
      : el("div", { className: "views", role: "group", "aria-label": texts.basis.label }, choose("last"), choose("days")),
    !this._small && el("div", { className: "row" }, this._editing && this._deleteButton(), edit));
  }

  /** Always in sight while editing: it opens the card of the floor, which asks once more. */
  _deleteButton() {
    const node = this._button("btn danger", "mdi:delete-outline", this._outside ? this._texts.areas.delete_plan : this._texts.floor.remove, () => {
      this._setMode("plan");
      this._asking = "floor";
      this._render();
      this.shadowRoot.querySelector(".side [role=alert]")?.scrollIntoView({ block: "nearest" });
    }, { disabled: Boolean(this._busy) });
    node.dataset.focus = "delete floor";
    return node;
  }

  /** How the plan is shown, right under it. */
  _looks() {
    const texts = this._texts;
    const rooming = this._editing && this._mode === "rooms";
    const names = this._button("chip", "mdi:label-outline", texts.names, () => { this._names = !this._names; this._render(); },
      { "aria-pressed": String(this._names) });
    names.dataset.focus = "names";
    const zoom = (step, name, text) => {
      const node = this._button("btn round", name, "", () => this._setZoom(this._zoom + step),
        { "aria-label": text, title: text, disabled: !ZOOMS[this._zoom + step] });
      node.dataset.focus = `zoom ${step}`;
      return node;
    };
    if (this._house) return el("div", { className: "row" }, names);
    const floor = this._floor;
    const picture = floor.image && floor.rooms.length > 0 && !rooming && this._button("chip", "mdi:image-outline", texts.picture,
      () => this._saveRooms(floor, floor.rooms, !floor.image_hidden), { "aria-pressed": String(!floor.image_hidden) });
    if (picture) picture.dataset.focus = "picture";
    return el("div", { className: "row" }, zoom(-1, "mdi:magnify-minus-outline", texts.zoom_out), zoom(1, "mdi:magnify-plus-outline", texts.zoom_in),
      !rooming && names, picture, this._dashboardChip());
  }

  /** Undo the zoom that a small room was given to work on it. */
  _farther() {
    if (this._before !== undefined) this._zoom = this._before;
    this._before = undefined;
  }

  _setMode(mode) {
    this._farther();
    if (mode !== "rooms") this._finishRooms();
    else this._open = null;
    this._mode = mode;
    this._selected = this._room = this._asking = this._sign = this._pane = this._drawingNow = null;
    this._render();
  }

  /** Show the new rooms on their own and put the devices into them. */
  _finishRooms() {
    const floor = this._floor;
    if (!this._editing || this._mode !== "rooms" || !this._drawn.has(floor?.id)) return;
    const first = this._drawn.get(floor.id);
    this._drawn.delete(floor.id);
    if (!floor.rooms.length) return;
    // The photo of a garden shows more than a few areas drawn by hand.
    if (first && floor.image && (!this._outside || this._recognised.has(floor.id))) {
      this._saveRooms(floor, floor.rooms, true);
      this._drawn.delete(floor.id);
    }
    if (this._gateway.loaded) this._fillRooms();
  }

  _leave() {
    this._movedBack = null;
    this._farther();
    if (this._gateway?.floors) this._finishRooms();
    this._editing = this._adding = false;
    this._forgetNew();
    this._selected = this._room = this._asking = null;
    // The question counted the plans of this gateway.
    this._error = this._incoming = null;
    this._query = "";
    this._draft = null;
  }

  /** Make the plan larger around what is in the middle now. */
  _setZoom(zoom) {
    const frame = this._frame;
    const at = [(frame.scrollLeft + frame.clientWidth / 2) / frame.scrollWidth, (frame.scrollTop + frame.clientHeight / 2) / frame.scrollHeight];
    this._zoom = zoom;
    this._before = undefined;
    this._render();
    this._frame.scrollLeft = at[0] * this._frame.scrollWidth - this._frame.clientWidth / 2;
    this._frame.scrollTop = at[1] * this._frame.scrollHeight - this._frame.clientHeight / 2;
  }

  // -- the plan -------------------------------------------------------------------

  _work() {
    const texts = this._texts;
    const waiting = this._gateway.loaded ? this._waiting.filter((device) => device.id !== GATEWAY).length : 0;
    const stage = el("div", { className: "stage" }, this._editing && (this._mode !== "plan" || this._selected !== null) && this._prompt(), !this._house && this._crumb(), this._house ? this._houseDrawing() : this._drawing(), this._looks(),
      !this._editing && this._legend(),
      !this._editing && waiting > 0 && el("p", { className: "muted" },
        waiting === 1 ? texts.waiting_one : this._fill(texts.waiting, { number: waiting })),
      this._small && el("p", { className: "muted" }, texts.small),
      this._basis === "days" && this._daysFailed && el("p", { role: "status" }, texts.days_failed),
      ...(this._editing ? [] : texts.notes).map((note) => el("p", { className: "muted" }, note)));
    const drawing = this._editing && this._mode === "rooms" && this._room !== null;
    const main = this._editing ? !this._wide && (drawing ? this._roomCard() : this._signCard()) : this._link ? this._linkCard() : this._tuneCard() || this._facts();
    const list = this._house && !this._editing && this._listedCard();
    const card = list ? el("div", { className: "side" }, list, main) : main;
    // On a phone the card is right under the plan.
    if (card && !this._wide) stage.children[[...stage.children].indexOf(this._frame) + 1].after(card);
    return el("div", { className: `work${this._editing ? " editing" : card && this._wide ? " beside" : ""}` }, stage,
      this._editing ? this._side() : this._wide && card);
  }

  /** Rooms with the same name are one; those without a name each stand alone. */
  _keyOf(floor, room) {
    return room.name || `#${floor.rooms.indexOf(room)}`;
  }

  /** The room at a place; a small one may lie on a large one. */
  _roomAt(floor, at) {
    const there = floor.rooms.filter((room) => inside(room, at) && !(isTree(room) && isOutside(floor.name)));
    return there.length ? this._keyOf(floor, there.reduce((a, b) => (area(b) < area(a) ? b : a))) : null;
  }

  _inRoom(floor, key) {
    return Object.keys(floor.places).filter((id) => id !== GATEWAY && this._roomAt(floor, floor.places[id]) === key);
  }

  /** The parts of the open room; none if the whole floor is shown. */
  _opened(floor) {
    return this._open === null ? [] : floor.rooms.filter((room) => this._keyOf(floor, room) === this._open);
  }

  /** Where an open room is wider than the screen, its devices come first, not what is around it. */
  _toDevices() {
    const frame = this._frame;
    if (!frame || frame.scrollWidth <= frame.clientWidth + 1) return;
    const { left } = frame.getBoundingClientRect();
    const { places } = this._floor;
    const inside = [...frame.querySelectorAll(".mark")].filter(({ dataset }) => this._roomAt(this._floor, places[dataset.focus.slice(5)]) === this._open);
    const sides = inside.flatMap((mark) => [...mark.querySelectorAll(".dot, .tag")]).map((node) => node.getBoundingClientRect()).map((box) => [box.left - left + frame.scrollLeft, box.right - left + frame.scrollLeft]);
    if (!sides.length) return;
    const [from, to] = [Math.min(...sides.map(([start]) => start)), Math.max(...sides.map(([, end]) => end))];
    // In the middle, or from the first device on if not all of them fit.
    frame.scrollLeft = Math.min(from - 8, (from + to - frame.clientWidth) / 2);
  }

  /** Let a room grow until it fills the plan; null shows the whole floor again. */
  _openRoom(key) {
    const about = key ?? this._open;
    const parts = this._floor.rooms.filter((room) => this._keyOf(this._floor, room) === about);
    const paper = this._frame.querySelector(".paper").getBoundingClientRect();
    this._from = parts.length ? { parts, seen: this._onScreen(parts, paper) } : null;
    this._open = key;
    this._opening = key !== null;
    this._zoom = 0;
    this._render();
    this.shadowRoot.querySelector(key === null ? `[data-focus="crowd ${CSS.escape(about)}"]` : "[data-focus=whole]")?.focus({ preventScroll: true });
  }

  _onScreen(parts, paper) {
    const edge = (wall, pick) => pick(...parts.map(({ box }) => box[wall]));
    const left = edge(0, Math.min);
    return { left: paper.left + left * paper.width, top: paper.top + edge(1, Math.min) * paper.height, width: (edge(2, Math.max) - left) * paper.width };
  }

  /** The room moves from where it was to where it is now. */
  _grow() {
    const from = this._from;
    this._from = null;
    const node = this._frame?.querySelector(".paper");
    if (!from || !node || isCalm()) return;
    const paper = node.getBoundingClientRect();
    const now = this._onScreen(from.parts, paper);
    const scale = from.seen.width / now.width;
    if (!Number.isFinite(scale) || scale <= 0) return;
    const [x, y] = [from.seen.left - paper.left - scale * (now.left - paper.left), from.seen.top - paper.top - scale * (now.top - paper.top)];
    node.animate([{ transformOrigin: "0 0", transform: `translate(${x}px, ${y}px) scale(${scale})` }, { transformOrigin: "0 0", transform: "none" }],
      { duration: 340, easing: "cubic-bezier(.2, .8, .2, 1)" });
  }

  /** A plan that is opened draws itself, what is put onto it pops up, and what is chosen nods. */
  _enter() {
    const floor = this._floor;
    const before = this._shown;
    if (this._house && this._frame) { this._raise(); return; }
    if (!this._frame || !floor) { this._shown = null; return; }
    const rooming = this._editing && this._mode === "rooms";
    const now = performance.now();
    const shown = { view: `${floor.id} ${rooming}`, rooms: floor.rooms.length, chosen: this._selected, card: `${this._selected} ${this._room} ${this._link?.step}`, start: -Infinity, nod: -Infinity, turn: -Infinity, ...(before && { start: before.start, nod: before.nod, turn: before.turn }) };
    this._shown = shown;
    // Rooms that were just made out appear one by one; those that are being changed stay calm.
    const fresh = before?.view !== shown.view;
    if (rooming ? !fresh && !before.rooms && shown.rooms > 1 : fresh) shown.start = now;
    if (before && !fresh && shown.chosen && shown.chosen !== before.chosen) shown.nod = now;
    if (before && shown.card !== before.card) shown.turn = now;
    if (isCalm()) return;
    const ease = "cubic-bezier(.2, .8, .2, 1)";
    // The page is drawn anew at any time: a movement then goes on where it was.
    const play = (node, since, frames, delay, duration) => {
      if (!node || now - since >= delay + duration) return null;
      const movement = node.animate(frames, { delay, duration, easing: ease, fill: "backwards" });
      movement.currentTime = now - since;
      return movement;
    };
    const paper = this._frame.querySelector(".paper");
    const all = (selector) => [...paper.querySelectorAll(selector)];
    const step = (nodes, most, whole) => Math.min(most, whole / Math.max(1, nodes.length));
    const appear = [{ opacity: 0 }, { opacity: 1 }];
    if (now - shown.start < 2000) {
      const drawing = paper.querySelector("svg");
      if (drawing && floor.rooms.length) {
        // First the lines, as with a pencil, then the areas.
        const [width, height] = sizeOf(this._ratio(floor));
        const pencil = svg("g", { class: "pencil" }, ...floor.rooms.map((room) => svg("path", { d: outline(room, width, height), pathLength: 1 })));
        const lines = [...pencil.children];
        drawing.append(pencil);
        lines.forEach((node, at) => play(node, shown.start, [{ strokeDashoffset: 1 }, { strokeDashoffset: 0 }], at * step(lines, 45, 300), 520));
        const gone = play(pencil, shown.start, [{ opacity: 1 }, { opacity: 0 }], 700, 350);
        if (gone) gone.onfinish = () => pencil.remove();
        else pencil.remove();
      }
      const areas = all(".home-walls, .garden > :not(defs, .ground), .over path");
      // A house as a whole: its walls lie below all of its rooms.
      areas.forEach((node, at) => play(node, shown.start, node.classList.contains("tree") ? [{ opacity: 0, scale: 0.4 }, { opacity: 1, scale: 1 }] : appear,
        260 + at * step(areas, 40, 350), 420));
      all("g.glow, .label").forEach((node) => play(node, shown.start, appear, 650, 500));
      const dots = all(".mark, .crowd");
      dots.forEach((node, at) => [...node.children].forEach((part) => play(part, shown.start,
        part.matches(".tag") ? appear : [{ opacity: 0, scale: 0.3 }, { opacity: 1, scale: 1.1, offset: 0.7 }, { opacity: 1, scale: 1 }], 600 + at * step(dots, 40, 450), 380)));
    }
    if (this._fresh !== null) all(".chosen path").forEach((node) => play(node, this._fresh, [{ opacity: 0, scale: 0.6 }, { opacity: 1, scale: 1.05, offset: 0.7 }, { opacity: 1, scale: 1 }], 0, 380));
    play(paper.querySelector(".mark[aria-pressed=true] .dot"), shown.nod, [{ scale: 1 }, { scale: 1.22, offset: 0.4 }, { scale: 1 }], 0, 360);
    play(this._content.querySelector(".side > .card"), shown.turn, [{ opacity: 0, translate: "0 10px" }, { opacity: 1, translate: "0 0" }], 0, 260);
  }

  /** The way back from an open room. */
  _crumb() {
    const texts = this._texts;
    const floor = this._floor;
    if (!this._opened(floor).length) return null;
    const back = this._button("btn", "mdi:arrow-left", texts.whole, () => this._openRoom(null));
    back.dataset.focus = "whole";
    const number = this._gateway.loaded ? this._inRoom(floor, this._open).length : 0;
    return el("div", { className: "crumb" }, back, el("h2", {}, this._open.startsWith("#") ? this._roomTexts.none : this._open),
      number > 0 && el("span", { className: "muted" }, number === 1 ? texts.crowd_one : this._fill(texts.crowd, { number })));
  }

  /** Whether Home Assistant was told that the contact is at a door. */
  _shownAsDoor(id) {
    const live = this._gateway?.live?.[id];
    const own = live && this._hass?.states ? this._outputs().get(live.id)?.alarms || [] : [];
    return own.some((entity) => ["door", "garage_door"].includes(this._hass.states[entity]?.attributes.device_class));
  }

  _isDoor(id) {
    if (!["handle", "contact"].includes(this._kind(id)) || /fenster|window/i.test(this._nameOf(id))) return false;
    return DOOR.test(this._nameOf(id)) || this._shownAsDoor(id);
  }

  /** Tells whether a place beside the rooms is outdoors, or a space that they enclose, such as a room nobody drew. */
  _openAround(floor) {
    this._opens ??= new WeakMap();
    const ratio = this._ratio(floor);
    const key = JSON.stringify([ratio, floor.rooms]);
    const known = this._opens.get(floor);
    if (known?.key === key) return known.open;
    const box = around(floor.rooms.flatMap(({ box: [left, top, right, bottom] }) => [[left * ratio, top], [right * ratio, bottom]]));
    const [left, top] = [box[0] - 0.1, box[1] - 0.1];
    const cells = 72;
    const step = Math.max(box[2] - box[0], box[3] - box[1], 0.1) / cells + 0.2 / cells;
    // What is narrower than the gap between two rooms is no way out.
    const near = [[0, 0], [1, 0], [-1, 0], [0, 1], [0, -1]].map((way) => way.map((value) => value * JOIN_GAP * 0.6));
    const reached = new Uint8Array(cells * cells);
    const ways = [[0, 0]];
    while (ways.length) {
      const [column, row] = ways.pop();
      if (column < 0 || row < 0 || column >= cells || row >= cells || reached[row * cells + column]) continue;
      const [x, y] = [left + (column + 0.5) * step, top + (row + 0.5) * step];
      if (near.some(([across, down]) => floor.rooms.some((room) => inside(room, [(x + across) / ratio, y + down])))) continue;
      reached[row * cells + column] = 1;
      ways.push([column + 1, row], [column - 1, row], [column, row + 1], [column, row - 1]);
    }
    const open = ([x, y]) => {
      const [column, row] = [Math.floor((x - left) / step), Math.floor((y - top) / step)];
      for (const [across, down] of [[0, 0], [1, 0], [-1, 0], [0, 1], [0, -1]]) {
        const [u, v] = [column + across, row + down];
        if (u < 0 || v < 0 || u >= cells || v >= cells || reached[v * cells + u]) return true;
      }
      return false;
    };
    this._opens.set(floor, { key, open });
    return open;
  }

  /** The parts of the walls with nothing behind them, or those between two rooms; lengths count in heights of the sheet. */
  _outerWalls(floor, inner = false) {
    if (isOutside(floor.name) || !floor.rooms.length) return [];
    const key = JSON.stringify([this._ratio(floor), floor.rooms]);
    // By content, not by floor: every reading and every trial brings new objects.
    this._wallsKnown ??= new Map();
    const walls = this._wallsKnown.get(key) ?? this._bothWalls(floor);
    this._wallsKnown.delete(key);
    this._wallsKnown.set(key, walls);
    if (this._wallsKnown.size > 24) this._wallsKnown.delete(this._wallsKnown.keys().next().value);
    return walls[inner ? 1 : 0];
  }

  /** The outer walls and those between two rooms; every place is looked at once for both. */
  _bothWalls(floor) {
    const ratio = this._ratio(floor);
    const box = around(floor.rooms.flatMap(({ box: [left, top, right, bottom] }) => [[left, top], [right, bottom]]));
    const big = Math.max((box[2] - box[0]) * ratio, box[3] - box[1]);
    const free = ([x, y]) => !floor.rooms.some((room) => inside(room, [x / ratio, y]));
    const open = this._openAround(floor);
    const found = [[], []];
    for (const room of floor.rooms) {
      for (const [a, b] of wallsOf(cornersOf(room))) {
        const way = [(b[0] - a[0]) * ratio, b[1] - a[1]];
        const long = Math.hypot(...way);
        if (long < 0.06 * big) continue;
        const along = way.map((value) => value / long);
        const out = [along[1], -along[0]];
        const at = (far) => [a[0] * ratio + along[0] * far, a[1] + along[1] * far];
        // A window stands in a straight wall, not in a round corner.
        const [first, last] = [(a[2] || 0) + 0.01 * big, long - (b[2] || 0) - 0.01 * big];
        const both = [[], []];
        const steps = 48;
        for (let step = 0; step < steps; step += 1) {
          const [from, to] = [step, step + 1].map((edge) => first + (last - first) * edge / steps);
          const [x, y] = at((from + to) / 2);
          // Between two rooms a gap may be left; behind it is still a room.
          const outer = [0.004, JOIN_GAP / 2, JOIN_GAP, 0.045, 0.06].every((off) => free([x + out[0] * off, y + out[1] * off]))
            && open([x + out[0] * 0.06, y + out[1] * 0.06]);
          if (to <= from) continue;
          const parts = both[outer ? 0 : 1];
          const before = parts.at(-1);
          if (before && Math.abs(before[1] - from) < 1e-9) before[1] = to;
          else parts.push([from, to]);
        }
        both.forEach((parts, which) => found[which].push(...parts.filter(([from, to]) => to - from >= 0.06 * big)
          .map(([from, to]) => ({ key: this._keyOf(floor, room), from, long: to - from, along, out, big, start: at(from) }))));
      }
    }
    return found;
  }

  /** Where blinds, windows and doors are shown: in the outer wall of their room that is nearest. What is saved stays as it is. */
  _windows(floor) {
    this._windowsOf ??= new WeakMap();
    const blinds = Object.keys(floor.places).filter((id) => id !== GATEWAY && IN_WALL.has(this._kind(id))).sort();
    const key = JSON.stringify([floor.name, this._ratio(floor), floor.rooms, floor.openings, blinds.map((id) => [id, this._nameOf(id), this._isDoor(id)]), floor.places]);
    const known = this._windowsOf.get(floor);
    if (known?.key === key) return known.found;
    const found = new Map();
    this._windowsOf.set(floor, { key, found });
    const ratio = this._ratio(floor);
    // Windows and doors that are drawn; devices nearby belong to them.
    found.openings = (floor.openings || []).flatMap((one, index) => {
      const spot = ROOF.has(one.kind) ? this._inRoof(floor, one.at, one.wide) : this._inWall(floor, one.at, one.wide, one.kind);
      return spot ? [{ ...spot, index, kind: one.kind, devices: [] }] : [];
    });
    if (!blinds.length && !found.openings.length) return found;
    for (const id of blinds) {
      const at = floor.places[id];
      this._openingFor(floor, found.openings, id, this._roomAt(floor, at), at)?.devices.push(id);
    }
    // Where the windows of a room are drawn no further one is made up: what is far from them goes to the nearest that has room.
    const taken = new Set(found.openings.flatMap(({ devices }) => devices));
    for (const id of blinds) {
      const at = floor.places[id];
      if (!taken.has(id)) this._openingFor(floor, found.openings, id, this._roomAt(floor, at), at, true)?.devices.push(id);
    }
    for (const { at, turn, half, out, along, big, devices, roof } of found.openings) {
      devices.forEach((id, number) => {
        const aside = (number - (devices.length - 1) / 2) * 0.075 * big;
        found.set(id, { at: [at[0] + along[0] * aside / ratio, at[1] + along[1] * aside], mid: at, turn, out, half, pane: true, roof });
      });
    }
    // A door can also lead to the next room.
    const between = blinds.some((id) => this._isDoor(id)) ? this._outerWalls(floor, true).map((wall) => ({ ...wall, inner: true })) : [];
    const walls = [...this._outerWalls(floor), ...between].map((wall) => ({ ...wall, space: Math.max(1, Math.floor(wall.long / (0.075 * wall.big))), blinds: [] }));
    for (const id of blinds) {
      if (found.has(id)) continue;
      const at = floor.places[id];
      const room = this._roomAt(floor, at);
      const inside = this._isDoor(id) && !HOUSE_DOOR.test(this._nameOf(id));
      const near = walls.filter((wall) => wall.key === room && (inside || !wall.inner)).map((wall) => {
        const [x, y] = [at[0] * ratio - wall.start[0], at[1] - wall.start[1]];
        const far = Math.min(wall.long, Math.max(0, x * wall.along[0] + y * wall.along[1]));
        return { wall, far, off: Math.hypot(x - wall.along[0] * far, y - wall.along[1] * far) };
      }).filter(({ wall, off }) => !wall.inner || off < 0.06 * wall.big).sort((a, b) => a.off - b.off).find(({ wall }) => wall.blinds.length < wall.space);
      if (near) near.wall.blinds.push([near.far, id]);
    }
    for (const { long, along, out, big, start, blinds: own } of walls) {
      const each = Math.min(0.13 * big, long / (own.length || 1));
      // The one blind and the one handle of a room in the same wall are at the same window.
      const [shades, grips] = [true, false].map((cover) => own.filter(([, id]) => !this._isDoor(id) && (this._kind(id) === "cover") === cover));
      const pair = shades.length === 1 && grips.length === 1 ? [shades[0][1], grips[0][1]] : [];
      if (pair.length) own.splice(0, own.length, ...own.filter(([, id]) => id !== pair[1]).map(([far, id]) => [id === pair[0] ? (far + grips[0][0]) / 2 : far, id]));
      own.sort((a, b) => a[0] - b[0]);
      // None covers its neighbour, and none hangs over the corner.
      const spots = own.map(([far]) => far);
      spots.forEach((far, at) => { spots[at] = Math.max(far, at ? spots[at - 1] + each : each / 2); });
      for (let at = spots.length - 1; at >= 0; at -= 1) spots[at] = Math.min(spots[at], at < spots.length - 1 ? spots[at + 1] - each : long - each / 2);
      const turn = Math.atan2(along[1], along[0]) * 180 / Math.PI;
      const spot = (far) => [(start[0] + along[0] * far) / ratio, start[1] + along[1] * far];
      own.forEach(([, id], at) => {
        if (id !== pair[0]) return found.set(id, { at: spot(spots[at]), turn, out, half: each * 0.46, pane: true });
        // Side by side on the one window, like on one that is drawn.
        const mid = spot(spots[at]);
        return pair.forEach((one, side) => found.set(one, { at: spot(spots[at] + (side - 0.5) * 0.075 * big), mid, turn, out, half: each * 0.46, pane: true }));
      });
    }
    // What is right beside a window makes way for it.
    const big = walls[0]?.big;
    const empty = found.openings.filter(({ devices }) => !devices.length);
    for (const [id, [x, y]] of Object.entries(floor.places)) {
      if (found.has(id)) continue;
      const apart = (one, two) => Math.hypot((one[0] - two[0]) * ratio, one[1] - two[1]);
      const far = ({ at }) => apart(at, [x, y]);
      // Above the lower wall and below the upper one there are names in between.
      const space = ({ out }) => (Math.abs(out[1]) > 0.5 ? 0.1 : 0.08) * big;
      const [near] = [...[...found.values()].filter(({ pane }) => pane), ...empty].filter((one) => far(one) < space(one) * 0.95).sort((a, b) => far(a) - far(b));
      if (!near) continue;
      const { at, out } = near;
      const along = (x - at[0]) * ratio * -out[1] + (y - at[1]) * out[0];
      const others = [...Object.entries(floor.places).filter(([other]) => other !== id && !found.has(other)).map(([, place]) => place), ...[...found.values()].map((one) => one.at)];
      const room = this._roomAt(floor, [x, y]);
      // Straight into the room, or a little to the side where another device is.
      const spots = [0, 0.05, -0.05, 0.1, -0.1].map((side) => [at[0] * ratio - out[0] * space(near) - out[1] * (along + side * big), at[1] - out[1] * space(near) + out[0] * (along + side * big)])
        .map(([u, v]) => [share(u / ratio), share(v)]).filter((spot) => this._roomAt(floor, spot) === room)
        .map((spot) => [spot, Math.min(0.075 * big, ...others.map((other) => apart(other, spot)))]);
      if (spots.length) found.set(id, { at: spots.reduce((a, b) => (b[1] > a[1] + 1e-9 ? b : a))[0], up: out[1] > 0.5 });
    }
    return found;
  }

  /** The window or the door of a device, null for one that stands in the room. */
  _openingFor(floor, openings, id, room, at = null, anywhere = false) {
    const ratio = this._ratio(floor);
    const cover = this._kind(id) === "cover";
    const door = this._isDoor(id);
    const outside = !door || HOUSE_DOOR.test(this._nameOf(id));
    // The door to the patio is often drawn like a window.
    const kinds = cover ? ["blind", "roof_blind", "window", "roof", "door"] : door ? ["door", ...(outside ? ["window", "blind"] : [])] : ["window", "blind", "roof", "roof_blind"];
    const far = (one) => (at ? Math.hypot((one.at[0] - at[0]) * ratio, one.at[1] - at[1]) / one.big : 0);
    const alike = (one) => one.devices.filter((other) => (this._kind(other) === "cover") === cover).length;
    return openings.filter((one) => one.rooms.has(room) && kinds.includes(one.kind) && !(outside && one.inner)
      // One window has one blind; a wide one can have two handles.
      && alike(one) < (cover || door || one.half * 2 < 0.15 * one.big ? 1 : 2) && (anywhere || far(one) < Math.max(0.15, one.half / one.big + 0.05)))
      .sort((a, b) => alike(a) - alike(b) || far(a) + kinds.indexOf(a.kind) * 0.04 - far(b) - kinds.indexOf(b.kind) * 0.04)[0] || null;
  }

  _paneOf(floor, id) {
    const found = this._windows(floor).get(id);
    return found?.pane ? found : null;
  }

  /** Where a device is shown, which for a blind is its window. */
  _spotOf(floor, id) {
    return (floor.places[id] && this._windows(floor).get(id)?.at) || floor.places[id];
  }

  /** Whether a device usually hangs at a wall. Lamps and sensors can be anywhere, also a switch that is glued on. */
  _wallish(id) {
    const kind = this._kind(id);
    if (AT_WALL.has(kind)) return true;
    if (kind !== "switch") return false;
    if (/steckdose|socket|outlet/i.test(this._nameOf(id))) return true;
    // A switch that Home Assistant shows as a light is a lamp.
    const live = this._gateway.live?.[id];
    const outputs = (live && this._hass?.states && this._outputs().get(live.id)?.outputs) || [];
    return !outputs.some((entity) => entity.startsWith("light."));
  }

  /** A device that is let go near a wall lies against it; further away it stays where it is. */
  _toWall(floor, id, at) {
    if (!at || id === GATEWAY || !this._wallish(id)) return at;
    const ratio = this._ratio(floor);
    const room = this._roomAt(floor, at);
    const [near] = this._roomWalls(floor, room).map((wall) => {
      const [x, y] = [at[0] * ratio - wall.start[0], at[1] - wall.start[1]];
      const edge = Math.min(WALL_SIDE * wall.big, wall.long / 2);
      const far = Math.min(wall.long - edge, Math.max(edge, x * wall.along[0] + y * wall.along[1]));
      return { off: Math.hypot(x - wall.along[0] * far, y - wall.along[1] * far) / wall.big, at: this._behind(wall, far, ratio, WALL_SIDE) };
    }).sort((a, b) => a.off - b.off);
    return near && near.off < 0.075 && this._roomAt(floor, near.at) === room ? near.at : at;
  }

  _roomWalls(floor, room) {
    return room === null ? [] : [...this._outerWalls(floor), ...this._outerWalls(floor, true).map((wall) => ({ ...wall, inner: true }))].filter(({ key }) => key === room);
  }

  /** Free places along the walls of a room: the nearest one for a device that has a place, or one apart from the others. */
  _besideWall(floor, room, id) {
    const ratio = this._ratio(floor);
    const walls = this._roomWalls(floor, room);
    if (!walls.length) return null;
    const { big } = walls[0];
    const apart = (one, two) => Math.hypot((one[0] - two[0]) * ratio, one[1] - two[1]) / big;
    const all = Object.keys(floor.places).filter((other) => other !== id).map((other) => [other, this._spotOf(floor, other)]);
    const panes = all.filter(([other]) => this._paneOf(floor, other)).map(([, at]) => at);
    // Nothing hangs on a window or a door.
    panes.push(...this._windows(floor).openings.filter(({ devices }) => !devices.length).map(({ at }) => at));
    const others = [...all.map(([, at]) => at), ...panes];
    const box = roomyBox(floor.rooms.filter((one) => this._keyOf(floor, one) === room).reduce((a, b) => (area(b) > area(a) ? b : a)));
    const heats = ["valve", "heating"].includes(this._kind(id));
    const spots = walls.flatMap((wall) => {
      const steps = Math.max(1, Math.floor((wall.long - 2 * WALL_SIDE * big) / (0.03 * big)));
      return Array.from({ length: steps + 1 }, (_, step) => WALL_SIDE * big + step * (wall.long - 2 * WALL_SIDE * big) / steps)
        .map((far) => [wall, this._behind(wall, far, ratio, WALL_SIDE)]);
    }).filter(([, at]) => this._roomAt(floor, at) === room);
    const rated = spots.map(([wall, at]) => {
      const free = Math.min(1, ...others.map((other) => apart(other, at)), ...panes.map((other) => apart(other, at) - 0.015));
      if (free < 0.08) return null;
      // The name of the room is in its upper left corner.
      const named = (at[0] - box[0]) * ratio < 0.2 * big && at[1] - box[1] < 0.08 * big ? 0.3 : 0;
      // A radiator is at the outer wall, best near the window; a switch rather is not.
      const fits = heats ? (wall.inner ? 0.4 : 0) + Math.min(0.3, ...panes.map((other) => apart(other, at))) : wall.inner ? 0 : 0.08;
      return [at, named + fits - Math.min(0.2, free)];
    }).filter(Boolean);
    return rated.length ? rated.reduce((a, b) => (b[1] < a[1] - 1e-9 ? b : a))[0] : null;
  }

  /** Put all devices of a floor to where such devices usually are, each in the room where it is. */
  _arrangeAnew() {
    const floor = this._floor;
    const names = new Set(floor.rooms.map(({ name }) => name).filter(Boolean));
    const moved = Object.entries(floor.places).filter(([id]) => id !== GATEWAY);
    const devices = moved.map(([id, at]) => ({ id, name: this._nameOf(id), room: this._roomAt(floor, at) })).filter(({ room }) => names.has(room));
    for (const { id } of devices) delete floor.places[id];
    this._movedBack = { floor: floor.id, moved: moved.filter(([id]) => !floor.places[id]) };
    // The signs are for devices that have no place yet.
    this._fillRooms(floor, devices, []);
  }

  /** Arrange the devices of this plan anew with one tap, and back. */
  _wallsCard() {
    const texts = this._texts.walls;
    const floor = this._floor;
    const back = this._movedBack?.floor === floor.id && this._movedBack.moved.length > 0;
    if (!back && (isOutside(floor.name) || !Object.entries(floor.places).some(([id, at]) => id !== GATEWAY && typeof this._roomAt(floor, at) === "string" && !this._roomAt(floor, at).startsWith("#")))) return null;
    const button = back ? this._button("btn", "mdi:undo", texts.back, () => {
      for (const [id, at] of this._movedBack.moved) if (this._floor.places[id]) this._place(id, at);
      this._movedBack = null;
      this._render();
    }) : this._button("btn", "mdi:auto-fix", texts.start, () => this._arrangeAnew());
    button.dataset.focus = "walls";
    return el("div", { className: "card" }, el("p", { className: "muted" }, back ? texts.done : texts.text), el("div", {}, button));
  }

  /** The nearest place inside the house for a blind, a window or a door that was let go on the wall or in front of it. */
  _indoors(floor, id, at) {
    if (!IN_WALL.has(this._kind(id)) || this._roomAt(floor, at) !== null) return at;
    const ratio = this._ratio(floor);
    const [near] = this._outerWalls(floor).map((wall) => {
      const [x, y] = [at[0] * ratio - wall.start[0], at[1] - wall.start[1]];
      const far = Math.min(wall.long, Math.max(0, x * wall.along[0] + y * wall.along[1]));
      return { off: Math.hypot(x - wall.along[0] * far, y - wall.along[1] * far), at: this._behind(wall, far, ratio) };
    }).sort((a, b) => a.off - b.off);
    return near && near.off < 0.12 ? near.at : at;
  }

  /** A place in the room, just behind a wall. */
  _behind({ start, along, out, big }, far, ratio, deep = 0.03) {
    return [(start[0] + along[0] * far - out[0] * deep * big) / ratio, start[1] + along[1] * far - out[1] * deep * big].map(share);
  }

  /** Windows and doors, drawn into the walls. */
  _panes(floor, thick, width, height) {
    const windows = this._windows(floor);
    const free = windows.openings.filter(({ devices }) => !devices.length).map((one) => [null, one]);
    // The blind of a window lies over its sashes.
    const used = [...windows].filter(([, { pane }]) => pane).sort(([a], [b]) => (this._kind(a) === "cover") - (this._kind(b) === "cover"));
    // One blind can hang in front of several windows that stand side by side: it is shown over each that has none of its own.
    const ratio = this._ratio(floor);
    const beside = (one, other) => one !== other && !one.roof && !other.roof && one.kind !== "door" && other.kind !== "door" && Math.abs(one.turn - other.turn) < 1
      && Math.hypot((one.at[0] - other.at[0]) * ratio, one.at[1] - other.at[1]) < one.half + other.half + 0.02 * one.big;
    const shaded = (one) => one.devices.some((id) => this._kind(id) === "cover");
    const wider = [];
    for (const [id, { mid }] of used) {
      const own = this._kind(id) === "cover" && windows.openings.find(({ at }) => at === mid);
      if (!own) continue;
      const row = [own];
      for (const one of row) row.push(...windows.openings.filter((other) => !row.includes(other) && !shaded(other) && beside(one, other)));
      wider.push(...row.slice(1).map((one) => [id, one]));
    }
    const more = wider.map(([id, { at, turn, half }]) => {
      const [wide, high, top] = [half * height, thick * 2.1, -thick * 1.6];
      const shutter = svg("rect", { class: "shutter", x: -wide, y: top, width: wide * 2, height: high, rx: thick * 0.3 });
      shutter.style.transformOrigin = `${-wide}px 0`;
      return svg("g", { class: "window blind", transform: `translate(${at[0] * width} ${at[1] * height}) rotate(${turn})`, "data-window": id },
        shutter, svg("path", { class: "sill", "stroke-width": thick * 0.3, d: `M${-wide} ${-thick * 0.55}H${wide}` }));
    });
    return svg("g", { class: "windows" }, ...[...free, ...used].map(([id, { at: spot, mid, turn, half, kind: drawn, roof: above }]) => {
      const at = mid || spot;
      const roof = id === null ? ROOF.has(drawn) : Boolean(above);
      // A roof window is seen from above: as wide as it is and three quarters as deep.
      const [wide, high, top] = roof ? [half * height, half * height * 1.5, -half * height * 0.75] : [half * height, thick * 2.1, -thick * 1.6];
      const kind = id === null ? { window: "sashes", blind: "blind", door: "doorway", roof: "sashes", roof_blind: "blind" }[drawn] : this._kind(id) === "cover" ? "blind" : this._isDoor(id) ? "doorway" : "sashes";
      const over = kind === "blind" && mid && used.some(([other, one]) => other !== id && one.mid === mid);
      const leaf = (x, long, props) => {
        const node = svg("path", { class: "leaf", d: `M${x} 0h${long}`, "stroke-width": thick * 0.7, ...props });
        node.style.transformOrigin = `${x}px 0`;
        return node;
      };
      const pane = svg("g", { class: `window ${kind}${roof ? " roof" : ""}`, transform: `translate(${at[0] * width} ${at[1] * height}) rotate(${turn})`, ...(id === null ? {} : { "data-window": id }) },
        !over && svg("rect", { class: "glass", x: -wide, y: top, width: wide * 2, height: high, rx: thick * 0.3, "stroke-width": thick * (roof ? 0.5 : 0.3) }),
        roof && !over && svg("path", { class: "bar", "stroke-width": thick * 0.25, d: `M0 ${top}v${high}` }));
      if (roof && kind !== "blind") return pane;
      if (kind === "blind") {
        const shutter = svg("rect", { class: "shutter", x: -wide, y: top, width: wide * 2, height: high, rx: thick * 0.3 });
        shutter.style.transformOrigin = `${-wide}px 0`;
        // Without a device nobody knows how far it is down.
        if (id === null) shutter.style.transform = "scaleX(0)";
        // Over a roof window the line is the box of its blind at the upper edge.
        pane.append(shutter, svg("path", { class: "sill", "stroke-width": thick * 0.3, d: roof ? `M${-wide} ${top + high * 0.14}H${wide}` : `M${-wide} ${-thick * 0.55}H${wide}`, ...(id === null ? { class: "sill unknown", "stroke-dasharray": `${thick} ${thick * 0.6}` } : {}) }));
      } else if (kind === "doorway") {
        // The usual sign of a plan: the leaf and the way it takes.
        const [x, y] = [70, 0].map((degrees) => [Math.cos(degrees * Math.PI / 180), Math.sin(degrees * Math.PI / 180)]).map(([u, v]) => `${-wide + u * wide * 2} ${v * wide * 2}`);
        pane.append(svg("path", { class: "swing", "stroke-width": thick * 0.25, d: `M${y}A${wide * 2} ${wide * 2} 0 0 1 ${x}` }), leaf(-wide, wide * 2));
      } else pane.append(leaf(-wide, wide), leaf(wide, -wide, { class: "leaf right" }));
      return pane;
    }), ...more);
  }

  /** Full rooms with their devices, by room: too many to show them side by side. */
  _crowds(floor, places, paperWidth, paperHeight, size) {
    const crowds = new Map();
    for (const key of new Set(floor.rooms.map((room) => this._keyOf(floor, room)))) {
      const ids = places.map(([id]) => id).filter((id) => id !== GATEWAY && this._roomAt(floor, floor.places[id]) === key
        // A blind is in the wall and leaves the room free; only a finger needs more space.
        && (this._small || !this._paneOf(floor, id)));
      const parts = floor.rooms.filter((room) => this._keyOf(floor, room) === key);
      const space = parts.reduce((sum, room) => sum + area(room), 0) * paperWidth * paperHeight;
      // On a phone also where a finger would hit two devices at once; the room shows them apart when it is tapped.
      const apart = this._house ? 40 : 48;
      const close = this._small && ids.some((id, at) => ids.slice(at + 1).some((other) => {
        const [a, b] = [this._spotOf(floor, id), this._spotOf(floor, other)];
        return Math.hypot((a[0] - b[0]) * paperWidth, (a[1] - b[1]) * paperHeight) < apart;
      }));
      if (close || ids.length >= CROWD && space / ids.length < (ROOMY * size) ** 2) crowds.set(key, { ids, parts });
    }
    return crowds;
  }

  /** The number of devices in a full room; a tap opens it. */
  _crowd(key, { ids, parts }, shown, ratio, glow, wide, down) {
    const texts = this._texts;
    const levels = ids.map((id) => this._signal(this._device(id)).level);
    const found = LEVELS.map((level) => [level, levels.filter((other) => other === level).length]).filter(([, number]) => number);
    let at = 0;
    const gap = found.length > 1 ? 1.2 : 0;
    const ring = found.flatMap(([level, number]) => {
      const [start, end] = [at, at += (number / ids.length) * 100];
      return [`var(${LEVEL_COLOURS[level]}) ${start}% ${end - gap}%`, ...(gap ? [`var(--card-background-color) ${end - gap}% ${end}%`] : [])];
    });
    const name = key.startsWith("#") ? this._roomTexts.none : key;
    const warm = ids.some((id) => this._heatOf(id)?.warm === true);
    const label = [name, this._fill(texts.crowd, { number: ids.length }), ...(warm ? [texts.heat.warm] : []), ...found.map(([level, number]) => `${number} ${texts.levels[level]}`)].join(", ");
    const node = el("button", { type: "button", className: "crowd", title: label, "aria-label": `${label}. ${this._outside ? texts.areas.open : texts.open_room}` },
      el("span", { className: "ring" }, el("span", { className: "count" }, String(ids.length), el("small", {}, texts.crowd_word))),
      warm && el("span", { className: "flame" }, icon("mdi:radiator")));
    node.firstChild.style.background = `conic-gradient(${ring.join(", ")})`;
    node.dataset.focus = `crowd ${key}`;
    node._ids = ids;
    // In the middle, unless a device that is shown is there.
    const box = roomyBox(parts.reduce((a, b) => (area(b) > area(a) ? b : a)));
    // Below the name of the room, as far as the room reaches.
    const half = Math.min(88, Math.max(46, wide * 0.105)) / 2;
    const least = box[1] + (Math.min(14, Math.max(5, wide * 0.014)) + Math.min(20, Math.max(11, wide * 0.023)) * 1.3 + half + 3) / down;
    const largest = parts.reduce((a, b) => (area(b) > area(a) ? b : a));
    const spot = (x, y) => {
      const at = [box[0] + (box[2] - box[0]) * x, box[1] + (box[3] - box[1]) * y];
      const lower = [at[0], Math.max(at[1], least)];
      return inside(largest, [lower[0], lower[1] + half * 0.8 / down]) ? lower : at;
    };
    const near = (one) => Math.min(...shown.map((other) => Math.hypot((other[0] - one[0]) * ratio, other[1] - one[1])), 0.2);
    const [x, y] = [spot(0.5, 0.55), spot(0.28, 0.6), spot(0.72, 0.6), spot(0.5, 0.75), spot(0.5, 0.35), spot(0.25, 0.75), spot(0.75, 0.75)]
      .reduce((a, b) => (near(b) > near(a) + 0.001 ? b : a));
    // One calm light for the room, in the colour that most of its devices have.
    const [most] = found.filter(([level]) => level !== "none").reduce((a, b) => (b[1] > a[1] ? b : a), [null, 0]);
    if (most) {
      const [width, height] = sizeOf(ratio);
      glow.append(svg("circle", { r: 230, fill: `url(#glow-${most})`, cx: x * width, cy: y * height, opacity: 0.75 }));
    }
    node.style.left = `${x * 100}%`;
    node.style.top = `${y * 100}%`;
    node.addEventListener("click", (event) => {
      event.stopPropagation();
      if (!this._house) { this._openRoom(key); return; }
      this._listed = { floor: this._gateway.floors.find(({ rooms }) => rooms.includes(parts[0]))?.id, key };
      this._render();
    });
    return node;
  }

  _drawing() {
    const texts = this._texts;
    const floor = this._floor;
    const whole = this._ratio(floor);
    const rooming = this._editing && this._mode === "rooms";
    const plain = floor.rooms.length > 0 && !rooming && (!floor.image || floor.image_hidden);
    // On its own the drawing fills the frame, whatever was around it in the picture.
    const opened = this._opened(floor);
    if (!opened.length) this._open = null;
    const [left, top, right, bottom] = opened.length ? this._around(opened, whole) : plain ? this._extent(floor) : [0, 0, 1, 1];
    const ratio = whole * (right - left) / (bottom - top);
    // On a phone an open room is as large as the names of its devices need; what does not fit is a swipe away.
    const fitting = Math.min((this._content.clientWidth || 800) - 2, this._tall * ratio);
    const spread = this._small && opened.length ? this._spread(floor, [left, top, right, bottom], fitting, fitting / ratio) : 1;
    const paper = el("div", { className: "paper" });
    this._setBox(paper, [-left, -top, 1 - left, 1 - top].map((line, wall) => line / (wall % 2 ? bottom - top : right - left)));
    const sheet = el("div", { className: "sheet", role: "group", "aria-label": this._fill(texts.plan_label, { name: floor.name }) }, paper);
    // A tall picture is not wider than what fits on the screen.
    sheet.style.width = `calc(min(100%, max(var(--least, 380px), var(--steady) - var(--away, 350px)) * ${ratio}) * ${ZOOMS[this._zoom] * spread})`;
    sheet.style.aspectRatio = String(ratio);
    if (floor.image && !plain) {
      const picture = this._picture(floor.image);
      if (picture.url) paper.append(picture.node);
      else sheet.append(el("p", { className: "hint muted", role: "status" }, picture.missing ? texts.picture_missing : texts.picture_loading));
    } else if (!plain) sheet.classList.add("blank");
    const over = !plain;
    // While the gateway is not loaded, nobody knows the devices.
    let places = rooming ? [] : Object.keys(floor.places).filter((id) => id === GATEWAY || this._gateway.loaded).map((id) => [id, this._spotOf(floor, id)]);
    if (opened.length) places = places.filter(([, at]) => at[0] >= left && at[0] <= right && at[1] >= top && at[1] <= bottom);
    this._drawnFor = this._content.clientWidth;
    const beside = this._editing || this._selected !== null || !this._strengths ? this._besideWidth : 0;
    const wide = Math.min((this._drawnFor || 800) - beside, this._tall * ratio) * ZOOMS[this._zoom] * spread;
    const crowds = this._editing || opened.length ? new Map()
      : this._crowds(floor, places, wide / (right - left), wide / ratio / (bottom - top), Math.min(50, Math.max(26, wide * 0.06)));
    sheet.classList.toggle("open", opened.length > 0);
    sheet.classList.toggle("tight", this._small);
    const glow = svg("g", { class: "glow" });
    paper.append(this._walls(floor, whole, over, glow, Math.max(right - left, bottom - top), isOutside(floor.name)), ...this._labels(floor, over));
    sheet.classList.toggle("aiming", rooming || (this._editing && this._selected !== null));
    this._paper = paper;
    const tapped = (event) => {
      const box = paper.getBoundingClientRect();
      return [share((event.clientX - box.left) / box.width), share((event.clientY - box.top) / box.height)];
    };
    if (rooming) {
      // Small rooms may lie on large ones and stay within reach.
      const order = floor.rooms.map((room, index) => [room, index]).sort(([a], [b]) => area(b) - area(a));
      paper.append(...order.flatMap(([room, index]) => this._roomNode(paper, floor, room, index)));
      if (this._room !== null && floor.rooms[this._room]) paper.append(...this._handles(paper, floor, this._room, wide / ratio));
      else paper.append(...this._windows(floor).openings.map((one) => this._openingNode(paper, floor, one)), ...this._maybeNodes(floor));
      // While a window is being drawn, a tap on a room means the wall behind it.
      sheet.addEventListener("click", (event) => {
        if (!this._drawingKind(floor) || this._busy) return;
        event.stopPropagation();
        this._addOpening(floor, tapped(event));
      }, true);
      sheet.addEventListener("click", (event) => {
        if (event.target.closest(".room, .handle, .dotting, .opening, .question") || this._dropped || this._busy) return;
        this._addRoom(floor, tapped(event));
      });
    } else if (this._editing) {
      sheet.addEventListener("click", (event) => {
        if (this._selected === null || this._dropped || (event.target.closest(".mark") && !this._aims(event))) return;
        this._put(this._selected, tapped(event));
      });
    }
    else if (floor.rooms.length) {
      sheet.classList.toggle("whole", !opened.length);
      sheet.addEventListener("click", (event) => {
        const key = this._roomAt(floor, tapped(event));
        if (key === null || key === this._open || event.target.closest(".mark") || this._dropped) return;
        this._openRoom(key);
      });
    }
    // The weak ones on top, so that no other glow covers theirs, and the gateway above all.
    const rank = ([id]) => (id === GATEWAY ? -1 : LEVELS.indexOf(this._signal(this._device(id)).level));
    places.sort((a, b) => rank(b) - rank(a));
    const ends = this._ends();
    const hidden = new Set([...crowds.values()].flatMap(({ ids }) => ids.filter((id) => id !== this._selected && !ends.has(id))));
    const single = places.filter(([id]) => !hidden.has(id));
    // A name goes above its device where another device is right below.
    const [across, down] = [wide / (right - left), wide / ratio / (bottom - top)];
    const next = ([id, at], way) => Math.min(76, ...single.filter(([other, there]) => other !== id && Math.abs(there[0] - at[0]) * across < 70
      && (there[1] - at[1]) * way > 0).map(([, there]) => (there[1] - at[1]) * way * down));
    // Not at the upper edge, where a name would be cut off.
    this._above = new Set(spread > 1 ? [] : single.filter((place) => (place[1][1] - top) * down > 64 && next(place, 1) < next(place, -1)).map(([id]) => id));
    // At the lower wall the name goes into the room as well.
    for (const [id, { out, pane, up }] of this._windows(floor)) if (up) this._above.add(id); else if (!pane) continue; else if (out[1] > 0.5) this._above.add(id); else if (out[1] < -0.5) this._above.delete(id);
    paper.append(...[...crowds].map(([key, crowd]) => this._crowd(key, crowd, single.map(([, at]) => at), whole, glow, wide, down)),
      ...single.map(([id, at]) => {
        const mark = this._mark(paper, id, at, glow, whole);
        return mark;
      }));
    if (this._editing && this._mode === "devices") paper.append(...(floor.signs || []).map((sign, at) => this._signNode(sign, at)));
    if (ends.size || this._link) this._showLinks(sheet, paper, floor, whole, ends, [left, top, right, bottom]);
    const frame = el("div", { className: "frame" }, el("div", { className: "tray" }, sheet));
    const edges = () => {
      frame.classList.toggle("more-left", frame.scrollLeft > 4);
      frame.classList.toggle("more-right", frame.scrollWidth - frame.clientWidth - frame.scrollLeft > 4);
    };
    frame.addEventListener("scroll", edges, { passive: true });
    requestAnimationFrame(edges);
    this._frame = frame;
    return this._frame;
  }

  /** How much larger a room has to be so that no name covers the device or the name next to it. */
  _spread(floor, [left, top, right, bottom], wide, high) {
    const spots = Object.keys(floor.places).map((id) => [id, this._spotOf(floor, id)]).filter(([, [x, y]]) => x >= left && x <= right && y >= top && y <= bottom)
      // A long name takes a third line.
      .map(([id, [x, y]]) => [(x - left) / (right - left) * wide, (y - top) / (bottom - top) * high,
        NAME_SPACE[1] + (id !== GATEWAY && this._shortName(this._nameOf(id), this._open).length > 20 ? 14 : 0)]).sort((a, b) => a[1] - b[1]);
    const needs = spots.flatMap(([x, y, tall], at) => spots.slice(at + 1).map(([u, v]) => Math.min(NAME_SPACE[0] / Math.abs(x - u), tall / Math.abs(y - v))));
    return Math.min(2, Math.max(1, ...needs));
  }

  /** A room with a little of what is around it. */
  _around(parts, ratio) {
    const box = [0, 1, 2, 3].map((wall) => (wall < 2 ? Math.min : Math.max)(...parts.map((room) => room.box[wall])));
    const margin = 0.06 * Math.max((box[2] - box[0]) * ratio, box[3] - box[1]);
    return box.map((line, wall) => share(line + (wall < 2 ? -1 : 1) * margin / (wall % 2 ? 1 : ratio)));
  }

  /** Width to height of the whole sheet. */
  _ratio(floor) {
    return floor.image ? floor.image.width / floor.image.height : floor.ratio;
  }

  /** The part of the sheet that holds all rooms and devices, with a margin. */
  _extent(floor) {
    const margin = 0.04;
    const boxes = [...floor.rooms.map(({ box }) => box), ...[...Object.values(floor.places), ...(this._editing ? floor.signs || [] : []).map(({ at }) => at)].map((at) => [...at, ...at])];
    return [0, 1, 2, 3].map((wall) => (wall < 2 ? Math.max(0, Math.min(...boxes.map((box) => box[wall])) - margin)
      : Math.min(1, Math.max(...boxes.map((box) => box[wall])) + margin)));
  }

}

if (!customElements.get("opus-floor-plan-panel")) {
  customElements.define("opus-floor-plan-panel", OpusFloorPlanPanel);
}

// The house dashboard draws the same plan.
export { KIND_ICONS, OpusFloorPlanPanel, STYLE, area, el, icon, inside, isCalm, isOutside, outline, share, sizeOf, svg, wordsOf };
