/**
 * Frame of the Opus GreenNet page: shows one tab at a time.
 *
 * Every tab is a custom element of its own, loaded when it is opened. It gets
 * hass, narrow and route like a page of Home Assistant and is removed when
 * another tab is opened. The list of tabs comes from bridge_page/__init__.py.
 * A tab with ``nav: false`` has an address but no entry in the row of tabs; the
 * entry of its ``parent`` is marked while it is open. Each tab also gets
 * ``pages``: the address of the page and all tabs, to link to the others, and ``from``:
 * the address of the tab that led here, until the user goes on inside the open one.
 * A browser keeps a script until the page is loaded again. After an update of the
 * integration the addresses of the scripts change, and a line offers to reload.
 */

// Errors in the browser go to the debug log of Home Assistant, a few per minute.
const PAGE_LOG = "opus_greennet/page_log";
const OURS = /\/opus_greennet_static\/([\w.-]+\.js)(?:\?[^\s:)]*)?((?::\d+){0,2})/g;
const MOST_REPORTS = 20;
const REPORTS_MS = 60000;

// The address of each script when this page was loaded.
const FIRST = new Map();

// Kept in the browser: "off" if the user wants a page that stands still.
const MOTION_KEY = "opus_greennet_motion";

const STYLE = `
  :host { display: block; min-height: 100%; background: var(--primary-background-color);
    color: var(--primary-text-color); }
  nav { position: sticky; top: var(--header-height, 56px); z-index: 2; display: flex; overflow-x: auto;
    padding: 0 8px; background: var(--app-header-background-color, var(--primary-color));
    color: var(--app-header-text-color, #fff); font-family: var(--ha-font-family-body, Roboto, sans-serif); }
  /* More tabs to the right: the row fades out until its end is in sight. */
  nav::before { content: ""; order: 1; flex: none; position: sticky; right: -8px; width: 40px; margin-left: -40px; z-index: 1;
    pointer-events: none; opacity: 0; transition: opacity .2s;
    background: linear-gradient(to right, transparent, var(--app-header-background-color, var(--primary-color)) 85%); }
  nav.more::before { opacity: 1; }
  a { flex: none; display: grid; place-items: center; min-height: 48px; padding: 0 16px; font-size: 15px;
    font-weight: 500; color: inherit; text-decoration: none; opacity: .75; border-bottom: 3px solid transparent; }
  @media (max-width: 400px) { nav { padding: 0 4px; } a { padding: 0 11px; } }
  a:hover { opacity: 1; }
  a[aria-current] { opacity: 1; border-bottom-color: currentColor; }
  a { transition: opacity .2s; }
  /* The line under the open tab moves to the next one. */
  nav.slide a[aria-current] { border-bottom-color: transparent; }
  nav.slide::after { content: ""; position: absolute; left: 0; bottom: 0; height: 3px; width: var(--line-width, 0);
    transform: translateX(var(--line-left, 0)); background: currentColor; border-radius: 3px 3px 0 0; }
  nav.slide.moving::after { transition: transform .28s cubic-bezier(.4, 0, .2, 1), width .28s cubic-bezier(.4, 0, .2, 1); }
  @media (prefers-reduced-motion: reduce) { nav.slide.moving::after, a { transition: none; } }
  nav.calm.slide.moving::after, nav.calm a { transition: none; }
  a:focus-visible { outline: 2px solid currentColor; outline-offset: -4px; }
  /* One set of measures for every page of the frame; custom properties reach into their shadow roots. */
  :host { --opus-title-size: 22px; --opus-control-height: 44px; --opus-card-radius: 20px; }
  .bar { display: flex; align-items: center; gap: 4px; height: var(--header-height, 56px); padding: 0 12px;
    background: var(--app-header-background-color, var(--primary-color));
    color: var(--app-header-text-color, #fff); font-size: 20px; }
  .old { position: fixed; z-index: 9; left: 50%; bottom: calc(16px + env(safe-area-inset-bottom, 0px)); transform: translateX(-50%);
    box-sizing: border-box; width: max-content; max-width: calc(100% - 32px); display: flex; align-items: center; gap: 12px; padding: 8px 8px 8px 18px;
    border-radius: 28px; background: #212121; color: #fff; font-family: var(--ha-font-family-body, Roboto, sans-serif); font-size: 15px;
    line-height: 1.35; box-shadow: 0 4px 18px rgb(0 0 0 / 40%); }
  .old[hidden] { display: none; }
  .old button { flex: none; min-height: 44px; padding: 0 18px; border: 0; border-radius: 22px; background: color-mix(in srgb, var(--primary-color) 82%, #000); color: var(--text-primary-color, #fff);
    font: inherit; font-weight: 500; cursor: pointer; }
  .old button:focus-visible { outline: 2px solid #fff; outline-offset: 2px; }
  .failed { padding: 24px 16px; line-height: 1.5; }
`;

const TEXTS = {
  en: { tabs: "Parts of this page", failed: "This tab could not be loaded. Reload the page to try again.",
    old: "This page was updated. You still see the old version.", reload: "Reload" },
  de: { tabs: "Bereiche dieser Seite", failed: "Dieser Reiter ließ sich nicht laden. Lade die Seite neu, um es noch einmal zu versuchen.",
    old: "Diese Seite wurde aktualisiert. Du siehst noch die alte Fassung.", reload: "Neu laden" },
};

class OpusBridgePanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    const style = document.createElement("style");
    style.textContent = STYLE;
    this._nav = document.createElement("nav");
    this._nav.slot = "tabs";
    this._nav.addEventListener("scroll", () => this._fade(), { passive: true });
    new ResizeObserver(() => this._fade()).observe(this._nav);
    this._old = document.createElement("div");
    this._old.className = "old";
    this._old.hidden = true;
    this._old.setAttribute("role", "status");
    const reload = document.createElement("button");
    reload.type = "button";
    reload.addEventListener("click", () => window.location.reload());
    this._old.append(document.createElement("span"), reload);
    this.shadowRoot.append(style, this._old);
    this._tab = null;
    this._content = null;
    this._reported = new Set();
    this._reportedAt = 0;
    this._onError = (event) => {
      const ours = [event.error?.stack, event.filename].some((text) => String(text || "").includes("/opus_greennet_static/"));
      if (ours) this._report("error", event.error || { message: event.message }, `${event.filename}:${event.lineno}:${event.colno}`);
    };
    this._onRejection = (event) => {
      if (String(event.reason?.stack || "").includes("/opus_greennet_static/")) this._report("rejection", event.reason);
    };
    // The other scripts send this for what they caught. An answer of a command is no
    // Error; Home Assistant has logged it itself.
    this._onCaught = (event) => {
      if (event.detail instanceof Error) this._report("caught", event.detail);
    };
  }

  connectedCallback() {
    this._onMotion = () => this._calm();
    window.addEventListener("opus-motion", this._onMotion);
    window.addEventListener("error", this._onError);
    window.addEventListener("unhandledrejection", this._onRejection);
    window.addEventListener("opus-page-error", this._onCaught);
  }

  disconnectedCallback() {
    window.removeEventListener("opus-motion", this._onMotion);
    window.removeEventListener("error", this._onError);
    window.removeEventListener("unhandledrejection", this._onRejection);
    window.removeEventListener("opus-page-error", this._onCaught);
  }

  /** Send an error to the debug log; Home Assistant drops it while that is off. */
  _report(kind, err, place = "") {
    try {
      const name = String(err?.name || "Error");
      // The message of a SyntaxError quotes what could not be read, such as a file.
      const message = name === "SyntaxError" ? "" : String(err?.message ?? "").slice(0, 1000);
      const find = (text) => [...String(text || "").matchAll(OURS)].slice(0, 10).map(([, file, at]) => file + at);
      const places = find(err?.stack).length ? find(err.stack) : find(place);
      // Told again later: debug logging may only have been turned on since.
      if (Date.now() - this._reportedAt > REPORTS_MS) {
        this._reported.clear();
        this._reportedAt = Date.now();
      }
      const seen = [kind, name, message, ...places].join("\n");
      if (this._reported.size >= MOST_REPORTS || this._reported.has(seen)) return;
      this._reported.add(seen);
      this._hass?.connection?.sendMessagePromise({
        type: PAGE_LOG, page: this._tab || "", kind, name, message, places, browser: navigator.userAgent,
      }).catch(() => {});
    } catch {
      // Telling about an error must not cause another one.
    }
  }

  set hass(hass) {
    this._hass = hass;
    if (this._content) this._content.hass = hass;
    this._update();
  }

  set narrow(narrow) {
    this._narrow = narrow;
    if (this._content) this._content.narrow = narrow;
  }

  set route(route) {
    this._route = route;
    this._update();
  }

  set panel(panel) {
    this._panel = panel;
    this._update();
  }

  /** The tabs that have an entry in the row of tabs. */
  get _listed() {
    return this._panel.config.tabs.filter((tab) => tab.nav !== false);
  }

  /** What a tab needs to link to the others. */
  get _pages() {
    return { url: `/${this._panel.url_path}`, tabs: this._panel.config.tabs, from: this._from };
  }

  /** The tab an address belongs to, and the route inside of it. */
  _find() {
    const { prefix = "", path = "" } = this._route;
    const [first] = this._panel.config.tabs;
    const name = path.split("/")[1];
    const tab = this._panel.config.tabs.find((item) => item.path === name);
    if (!tab) return [first, this._route];
    return [tab, { prefix: `${prefix}/${name}`, path: path.slice(name.length + 1) }];
  }

  _update() {
    if (!this._hass || !this._route || !this._panel) return;
    const [tab, route] = this._find();
    this._label();
    this._checkAge();
    // Home Assistant can hand over a new list with the same tabs at any time.
    const path = this._route.path || "";
    const left = this._at;
    this._at = path;
    if (this._tab === tab.path) {
      if (left !== path) this._from = null;
      if (this._content) {
        this._content.pages = this._pages;
        this._content.route = route;
      }
      return;
    }
    this._from = left === undefined ? null : `/${this._panel.url_path}${left}`;
    this._tab = tab.path;
    this._open(tab);
  }

  /** Say so when a script in use is not the one that Home Assistant has now. */
  _checkAge() {
    // The list of pages is fetched again after a restart, and this element may keep its old one.
    const now = this._hass.panels?.[this._panel.url_path]?.config?.tabs || this._panel.config.tabs;
    if (now === this._checked) return;
    this._checked = now;
    for (const { path, module_url: url } of now) {
      if (!FIRST.has(path)) FIRST.set(path, url);
      else if (FIRST.get(path) !== url) this._outdated = true;
    }
    if (!this._outdated) return;
    this._report("outdated", new Error("Scripts from before an update are in use"));
    const [text, reload] = this._old.children;
    text.textContent = this._texts.old;
    reload.textContent = this._texts.reload;
    this._old.hidden = false;
  }

  /** The names of the tabs, in the user's language. */
  _label() {
    const german = /^de\b/i.test(this._hass.locale?.language || this._hass.language || "");
    this._texts = german ? TEXTS.de : TEXTS.en;
    const tabs = this._listed;
    // A tab can come and go while the page is open.
    const paths = tabs.map((tab) => tab.path).join("/");
    if (this._paths !== paths) {
      this._paths = paths;
      const focused = this._nav.contains(this.shadowRoot.activeElement)
        || this._nav.contains(this._content?.shadowRoot?.activeElement);
      this._nav.replaceChildren(...tabs.map((tab, index) => {
        const link = document.createElement("a");
        link.href = `/${this._panel.url_path}${tab === this._panel.config.tabs[0] ? "" : `/${tab.path}`}`;
        return link;
      }));
      this._mark();
      if (focused) this._nav.querySelector("[aria-current]")?.focus();
      // Other names or another width move the tabs, and the line with them.
      this._sizes?.disconnect();
      this._sizes = new ResizeObserver(() => this._slide(true));
      for (const link of this._nav.children) this._sizes.observe(link);
    }
    if (this._nav.ariaLabel !== this._texts.tabs) this._nav.ariaLabel = this._texts.tabs;
    tabs.forEach((tab, index) => {
      const name = german ? tab.german : tab.english;
      if (this._nav.children[index].textContent !== name) this._nav.children[index].textContent = name;
    });
    this._fade();
  }

  /** Show that the row of tabs goes on to the right. */
  _fade() {
    const { scrollLeft, scrollWidth, clientWidth } = this._nav;
    this._nav.classList.toggle("more", scrollWidth - clientWidth - scrollLeft > 4);
  }

  /** Say which tab is open. */
  _mark() {
    const open = this._panel.config.tabs.find((item) => item.path === this._shown);
    const marked = open && open.nav === false ? open.parent : this._shown;
    this._listed.forEach((item, index) => {
      if (item.path === marked) this._nav.children[index].setAttribute("aria-current", "page");
      else this._nav.children[index].removeAttribute("aria-current");
    });
    requestAnimationFrame(() => this._slide());
  }

  /** Whoever switched the animations off on the start page sees none, on any tab. */
  _calm() {
    let off = false;
    try {
      off = window.localStorage.getItem(MOTION_KEY) === "off";
    } catch {
      // Without a store the animations stay on.
    }
    this._nav.classList.toggle("calm", off);
    this._content?.toggleAttribute("calm", off);
  }

  /** Put the line under the open tab; from the second time on it moves there. */
  _slide(still = false) {
    const nav = this._nav;
    const open = nav.querySelector("[aria-current]");
    if (!open || !open.offsetWidth) {
      nav.classList.remove("slide", "moving");
      delete nav.dataset.line;
      return;
    }
    const at = `${open.offsetLeft} ${open.offsetWidth}`;
    if (nav.dataset.line === at) return;
    nav.dataset.line = at;
    const placed = nav.classList.contains("slide");
    nav.classList.add("slide");
    // The first place is taken without a move, and so is one after other names or another width.
    nav.classList.toggle("moving", placed && !still);
    nav.style.setProperty("--line-left", `${open.offsetLeft}px`);
    nav.style.setProperty("--line-width", `${open.offsetWidth}px`);
  }

  async _open(tab) {
    let content;
    try {
      await import(tab.module_url);
      content = document.createElement(tab.element);
    } catch (err) {
      console.error("Opus GreenNet: tab not loaded", err);
      this._report("not loaded", err, tab.module_url);
      content = this._failed();
    }
    // Another tab was opened while this one was loading.
    if (this._tab !== tab.path) return;
    const focused = this.shadowRoot.activeElement;
    this._content?.remove();
    this._content = content;
    content.hass = this._hass;
    content.narrow = this._narrow;
    content.pages = this._pages;
    this._calm();
    [, content.route] = this._find();
    this._shown = tab.path;
    this._mark();
    (content.querySelector(".tabs") || content).append(this._nav);
    this.shadowRoot.append(content);
    window.scrollTo(0, 0);
    if (focused && this._nav.contains(focused)) focused.focus();
  }

  /** Stands in for a tab, so the others stay within reach. */
  _failed() {
    const box = document.createElement("div");
    const bar = document.createElement("div");
    const menu = document.createElement("ha-menu-button");
    const title = document.createElement("span");
    const tabs = document.createElement("div");
    const text = document.createElement("p");
    menu.hass = this._hass;
    menu.narrow = this._narrow;
    title.textContent = this._panel.title;
    bar.className = "bar";
    bar.append(menu, title);
    tabs.className = "tabs";
    text.className = "failed";
    text.setAttribute("role", "alert");
    text.textContent = this._texts.failed;
    box.append(bar, tabs, text);
    return box;
  }
}

if (!customElements.get("opus-bridge-panel")) {
  customElements.define("opus-bridge-panel", OpusBridgePanel);
}
