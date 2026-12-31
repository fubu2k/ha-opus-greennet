/**
 * Frame of the Opus GreenNet page: shows one tab at a time.
 *
 * Every tab is a custom element of its own, loaded when it is opened. It gets
 * hass, narrow and route like a page of Home Assistant and is removed when
 * another tab is opened. The list of tabs comes from bridge_page/__init__.py.
 * A tab with ``nav: false`` has an address but no entry in the row of tabs; the
 * entry of its ``parent`` is marked while it is open. Each tab also gets
 * ``pages``: the address of the page and all tabs, to link to the others.
 */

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
  a:hover { opacity: 1; }
  a[aria-current] { opacity: 1; border-bottom-color: currentColor; }
  a:focus-visible { outline: 2px solid currentColor; outline-offset: -4px; }
  .bar { display: flex; align-items: center; gap: 4px; height: var(--header-height, 56px); padding: 0 12px;
    background: var(--app-header-background-color, var(--primary-color));
    color: var(--app-header-text-color, #fff); font-size: 20px; }
  .failed { padding: 24px 16px; line-height: 1.5; }
`;

const TEXTS = {
  en: { tabs: "Parts of this page", failed: "This tab could not be loaded. Reload the page to try again." },
  de: { tabs: "Bereiche dieser Seite", failed: "Dieser Reiter ließ sich nicht laden. Lade die Seite neu, um es noch einmal zu versuchen." },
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
    this.shadowRoot.append(style);
    this._tab = null;
    this._content = null;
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
    return { url: `/${this._panel.url_path}`, tabs: this._panel.config.tabs };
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
    // Home Assistant can hand over a new list with the same tabs at any time.
    if (this._tab === tab.path) {
      if (this._content) {
        this._content.pages = this._pages;
        this._content.route = route;
      }
      return;
    }
    this._tab = tab.path;
    this._open(tab);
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
  }

  async _open(tab) {
    let content;
    try {
      await import(tab.module_url);
      content = document.createElement(tab.element);
    } catch (err) {
      console.error("Opus GreenNet: tab not loaded", err);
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
