/**
 * Page of the Opus GreenNet integration: save and restore.
 *
 * Plain custom element without build step or external code. Everything that
 * comes from Home Assistant or a backup file is set as text, never as HTML.
 */

/** Files of this page, with the same mark of the version. */
const partOfPage = (name) => { const url = new URL(name, import.meta.url); url.search = new URL(import.meta.url).search; return url.href; };
// All parts are asked for at once, so that they do not arrive one after the other.
for (const name of ["opus-backup-tools.js", "opus-backup-style.js", "opus-backup-actions.js", "opus-backup-view.js", "opus-backup-jobs.js"]) import(partOfPage(name)).catch(() => {});
const {
  COPY, el, FLOWS, HISTORY, LINKS, PAGE_URL, POP_MS, PREFIX, PROJECT, RETRIES, RETRY_MS, SETUP, shared, STARTS, t,
  TITLE, WATCH_MS,
} = await import(partOfPage("opus-backup-tools.js"));
const { STYLE } = await import(partOfPage("opus-backup-style.js"));
const { withActions } = await import(partOfPage("opus-backup-actions.js"));
const { withView } = await import(partOfPage("opus-backup-view.js"));
const { withJobs } = await import(partOfPage("opus-backup-jobs.js"));

class OpusBackupPanel extends withJobs(withView(withActions(HTMLElement))) {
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
    // What an encrypted Home Assistant backup holds, once it is opened.
    this._details = null;
    this._skip = new Set();
    this._onlyOpus = true;
    this._wasMissing = [];
    // The running request to open or compare; an older one has no say any more.
    this._opening = null;
    this._comparing = null;
    this._showAll = false;
    this._unfolded = new Set();
    this._message = null;
    this._unsubscribe = null;
    this._connection = null;
    // After a reconnect, for example a restart of Home Assistant.
    this._onReady = () => { this._subscribe(); this._refresh(); this._setup?.refresh(); };
  }

  set hass(hass) {
    this._hass = hass;
    if (this._menu) this._menu.hass = hass;
    this._setLocale(hass);
    if (this.isConnected) this._connect();
  }

  /** Show the page in the user's language, also when it changes. */
  _setLocale(hass) {
    const next = { language: hass.locale?.language || hass.language || "en", time_format: hass.locale?.time_format };
    if (next.language === shared.locale.language && next.time_format === shared.locale.time_format) return;
    shared.locale = next;
    shared.german = /^de\b/i.test(shared.locale.language);
    if (!this._main) return;
    // Titles inside a backup come from Home Assistant in the old language.
    this._contents = null;
    this.shadowRoot.replaceChildren();
    this._build();
    if (!this._connection) return;
    this._refresh();
    // Its texts come from Home Assistant, in the language of the request.
    if (this._opened) this._compareAgain();
  }

  set narrow(narrow) {
    this._narrow = narrow;
    if (this._menu) this._menu.narrow = narrow;
  }

  /** Each backup has its own address, so the back button works. */
  set route(route) {
    const id = (route?.path || "").replace(/^\//, "") || null;
    if (id === this._selected) return;
    // An emergency sheet shows what was in the backup.
    if (this._dialog?.querySelector("iframe")) this._dialog.close();
    const next = this._next;
    if (this._selected === LINKS) this._links?.close();
    this._closeBackup();
    this._selected = id;
    this._message = null;
    if (id === HISTORY) this._loadHistory();
    if (id === COPY) {
      this._copy?.open();
      this._loadCopy();
    }
    if (id === LINKS) {
      this._links?.open();
      this._loadLinks();
    }
    if (id === PROJECT) this._loadProject();
    if (id === SETUP) {
      this._setup?.open();
      this._loadSetup();
    }
    if (this._info) this._loadContents();
    this._render();
    // With the key pair the state before writing opens with the one password, which
    // an older backup may not have: then the page just asks for it.
    if (next?.id === id) this._request("_opening", id, next.password, true);
    window.scrollTo(0, 0);
  }

  connectedCallback() {
    if (!this._main) this._build();
    // Nobody at a mouse holds the phone that would vibrate.
    this._touch ||= (event) => { this._finger = event.pointerType === "touch"; };
    window.addEventListener("pointerdown", this._touch, true);
    this._connect();
  }

  disconnectedCallback() {
    clearTimeout(this._watching);
    window.removeEventListener("pointerdown", this._touch, true);
    this._connection?.removeEventListener("ready", this._onReady);
    const unsubscribe = this._unsubscribe;
    this._unsubscribe = null;
    this._connection = null;
    this._dialog.close();
    this._closeBackup();
    this._links?.close();
    if (unsubscribe) unsubscribe.then((stop) => stop()).catch(() => {});
  }

  _build() {
    this._menu = document.createElement("ha-menu-button");
    this._menu.hass = this._hass;
    this._menu.narrow = this._narrow;
    this._back = this._iconButton("mdi:arrow-left", t("Back"), () => this._goBack());
    this._heading = el("div", { className: "title" }, TITLE);
    // The frame of the page puts its tabs here.
    this._tabs = el("slot", { name: "tabs" });
    this._main = el("main");
    // Its fields are labelled in the language of the page.
    this._history = null;
    this._copy = null;
    this._links?.close();
    this._links = null;
    this._setup = null;
    if (this._selected === HISTORY) this._loadHistory();
    this._project?.close();
    this._project = null;
    if (this._selected === PROJECT) this._loadProject();
    if (this._selected === COPY) this._loadCopy();
    if (this._selected === LINKS) this._loadLinks();
    if (this._selected === SETUP) this._loadSetup();
    this._dialog = el("dialog");
    // Nothing typed into a dialog outlives it.
    this._dialog.addEventListener("close", () => this._dialog.replaceChildren());
    // Password and search fields are reused, so rendering does not lose what
    // is being typed. Only the password of an opened gateway backup is kept,
    // in memory, until it is closed.
    this._openField = this._passwordField(t("Password of the backup"));
    this._openField.addEventListener("keydown", (event) => { if (event.key === "Enter") this._open(); });
    this._sheetField = this._passwordField(t("Password of the backup"));
    this._search = el("input", { type: "search", placeholder: t("Search for a device or room"),
      oninput: () => this._filter() });
    this._search.setAttribute("aria-label", t("Search for a device or room"));
    this._file = el("input", { type: "file", accept: ".json,.ogwp,.ohap", hidden: true,
      onchange: () => this._upload() });
    this.shadowRoot.append(
      el("style", { textContent: STYLE }),
      el("div", { className: "bar" }, this._menu, this._back, this._heading,
        this._iconButton("mdi:help-circle-outline", t("Help"), () => this._help())),
      this._tabs,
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
    this._connection?.removeEventListener("ready", this._onReady);
    this._connection = this._hass.connection;
    this._connection.addEventListener("ready", this._onReady);
    this._onReady();
  }

  /** Follow the job. The first answer is the whole job, or nothing if none ran. */
  _subscribe(attempt = 0) {
    const connection = this._connection;
    const subscription = connection.subscribeMessage((job) => this._onJob(job),
      { type: `${PREFIX}/subscribe` }, { resubscribe: false });
    this._unsubscribe = subscription;
    subscription.catch((err) => {
      if (this._unsubscribe !== subscription) return;
      // While Home Assistant starts, the commands do not exist yet.
      if (err?.code !== "unknown_command" || attempt >= RETRIES) {
        this._fail(err, true);
        return;
      }
      setTimeout(() => {
        if (this._unsubscribe !== subscription) return;
        this._subscribe(attempt + 1);
        this._refresh();
      }, RETRY_MS);
    });
  }

  _ws(command, data = {}) {
    if (STARTS.has(command)) this._askedAt = Date.now();
    return this._hass.connection.sendMessagePromise(
      { type: `${PREFIX}/${command}`, language: shared.locale.language, ...data });
  }

  _navigate(path) {
    window.history.pushState(null, "", path);
    window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
  }

  _go(id) {
    this._navigate(id ? `${PAGE_URL}/${encodeURIComponent(id)}` : PAGE_URL);
  }

  /** To the tab that opened this view, otherwise to the overview. */
  _goBack() {
    if (this.pages?.from) this._navigate(this.pages.from);
    else this._go();
  }

  /** After a restart the gateways follow later than the page, and one can fail later. */
  _watch() {
    clearTimeout(this._watching);
    if (!this.isConnected) return;
    this._watching = setTimeout(async () => {
      const info = await this._ws("info").catch(() => null);
      const seen = ({ gateways, automatic, deviations, storage_copies: copies }) => JSON.stringify([gateways, automatic, deviations, copies]);
      if (info && seen(info) !== seen(this._info)) await this._refresh();
      else this._watch();
    }, this._info.gateways.every((gateway) => gateway.available) && !this._awaitsAccess && !this._info.storage_copies.running && !this._setupWaits ? WATCH_MS : RETRY_MS);
  }

  /** A check is ready to be written, but write access has to be turned on first. */
  get _awaitsAccess() {
    return ["gateway_check", "copy_check", "link_check"].includes(this._job?.kind) && this._job.id !== this._closedJob &&
      this._info.gateways.some((gateway) => gateway.entry_id === this._job.result?.entry_id && !gateway.writes_allowed);
  }

  /** New devices can only be taken over with write access. */
  get _setupWaits() {
    return this._selected === SETUP && this._info.gateways.some((gateway) => !gateway.writes_allowed);
  }

  async _refresh() {
    try {
      const state = () => JSON.stringify(this._loaded.map((gateway) => [gateway.entry_id, gateway.available]));
      const before = this._info && state();
      this._info = await this._ws("info");
      if (this._message?.connection) this._message = null;
      this._watch();
      this._loadContents();
      this._checkTarget(state() !== before);
    } catch (err) {
      // The subscription tries again and refreshes then.
      if (err?.code !== "unknown_command") this._fail(err, true);
    }
    this._render();
  }

  _onJob(job) {
    if (!job) {
      this._job = null;
      this._lines = [];
      this._render();
      return;
    }
    if (job.first_line === 0) this._lines = [];
    this._lines.push(...job.lines);
    const before = this._job;
    this._job = job;
    const news = !before || before.id !== job.id || before.state !== job.state;
    if (news && job.state === "failed") this._unfolded.add(`log-${job.id}`);
    if (news && before?.id === job.id && job.state === "done") {
      this._ended = { id: job.id, at: Date.now() };
      setTimeout(() => { if (this._ended?.id === job.id) this._ended = null; }, POP_MS);
    }
    if (news && before?.id === job.id && before.state === "running" && job.state !== "running") this._feel(job);
    if (news && job.state !== "running") {
      this._refresh();
      this._setup?.refresh();
      this._links?.refresh();
    }
    // An opened backup shows only its own jobs. Rendering would close its list of gateways.
    if (news || !this._selected || job.backup_id === this._selected || [COPY, LINKS].includes(this._selected)
      || (this._selected === SETUP && job.setup)) this._render();
    if (news && job.state === "running" && Date.now() - (this._askedAt || 0) < 10000) {
      this._askedAt = 0;
      // The button may be far below what now happens. A dialog closes first and gives the focus back.
      setTimeout(() => this.shadowRoot.querySelector(".flow")?.scrollIntoView({ block: "center",
        behavior: this.hasAttribute("calm") || matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }), 300);
    }
  }

  /** The end of a job that wrote or read much, felt on the phone where this page is still open. Checks are short. */
  _feel(job) {
    if (!this._finger || document.hidden || !(job.kind in FLOWS)) return;
    const missed = job.state === "done" && (job.result?.outcome === "incomplete" || job.result?.missing?.length || job.result?.devices?.some?.((device) => device.errors?.length) ||
      job.result?.home?.error || job.result?.home?.blocked?.length);
    window.dispatchEvent(new CustomEvent("haptic", { detail: job.state === "failed" ? "failure" : missed ? "warning" : "success" }));
  }

  /** With ``connection`` the message goes as soon as Home Assistant answers again. */
  _fail(err, connection = false) {
    window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
    this._message = { tone: "bad", text: (err && err.message) || t("Unknown error"), connection };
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

}

if (!customElements.get("opus-backup-panel")) {
  customElements.define("opus-backup-panel", OpusBackupPanel);
}
