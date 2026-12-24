/**
 * What changed between two backups, as its own view of the backup page.
 *
 * The page loads this file when the view is opened and hands over its building
 * blocks. Everything from a backup is set as text, never as HTML.
 */

/** German texts; the English ones are in the code. */
export const GERMAN = {
  "Pick two backups of the same kind. Nothing is changed.": "Wähle zwei Sicherungen derselben Art. Dabei wird nichts geändert.",
  "Older backup": "Ältere Sicherung",
  "Newer backup": "Neuere Sicherung",
  "Password": "Passwort",
  "Password of the newer one, only if it is different": "Passwort der neueren, nur falls es ein anderes ist",
  "Show changes": "Änderungen zeigen",
  "Comparing …": "Wird verglichen …",
  "It takes two backups of the same kind to compare them.": "Zum Vergleichen braucht es zwei Sicherungen derselben Art.",
  "Enter the password first.": "Gib zuerst das Passwort ein.",
  "No changes between these two backups.": "Keine Änderungen zwischen diesen beiden Sicherungen.",
  "No certain changes between these two backups.": "Keine sicheren Änderungen zwischen diesen beiden Sicherungen.",
  "Changed": "Geändert",
  "Maybe changed": "Vielleicht geändert",
  "These values were not read freshly in one of the backups. The difference can be older than it looks, or none at all.":
    "Diese Werte wurden für eine der Sicherungen nicht frisch gelesen. Der Unterschied kann älter sein, als er aussieht, oder gar keiner.",
  "Not comparable": "Nicht vergleichbar",
  "One of the backups does not hold these values. That does not mean that they are gone.":
    "Eine der Sicherungen enthält diese Werte nicht. Das heißt nicht, dass sie weg sind.",
  "Good to know": "Gut zu wissen",
  "new": "neu",
  "removed": "entfernt",
  "changed": "geändert",
  "before": "vorher",
  "now": "nachher",
  "From {older} to {newer}": "Von {older} bis {newer}",
};

const STYLE = `
  .changes { display: grid; gap: 4px; }
  .change { border-top: 1px solid var(--divider-color); padding: 12px 0; display: grid; gap: 8px; }
  .change .head { gap: 10px; align-items: baseline; }
  .change dl { margin: 0; display: grid; gap: 8px; }
  .change dt { font-size: 14px; font-weight: 500; }
  .change dd { margin: 0; font-size: 14px; line-height: 1.5; overflow-wrap: anywhere; }
  .change .was { color: var(--secondary-text-color); }
  .tag.new { background: color-mix(in srgb, var(--good) 18%, transparent); }
  .tag.removed { background: color-mix(in srgb, var(--bad) 16%, transparent); }
  .tag.changed { background: var(--tint); }
  .pick { display: grid; gap: 12px; grid-template-columns: repeat(auto-fit, minmax(min(260px, 100%), 1fr)); }
  .pick label { display: grid; gap: 6px; font-size: 14px; color: var(--secondary-text-color); }
`;

export class HistoryView {
  /** ``kit`` holds the building blocks of the page: el, t, inText, made and version. */
  constructor(page, kit) {
    this._page = page;
    this._kit = kit;
    const { t } = kit;
    this._first = page._passwordField(t("Password"));
    this._second = page._passwordField(t("Password of the newer one, only if it is different"));
    for (const field of [this._first, this._second]) {
      field.addEventListener("keydown", (event) => { if (event.key === "Enter") this._compare(); });
    }
    this.close();
  }

  /** Forget what was entered and compared. */
  close() {
    this._kind = null;
    this._older = null;
    this._newer = null;
    this._result = null;
    this._request = null;
    this._clear();
  }

  _clear() {
    this._first.value = "";
    this._second.value = "";
  }

  /** The kinds that can be compared at all, those of the gateway first. */
  static kinds(backups) {
    return ["gateway", "ha"].filter((kind) => HistoryView.usable(backups, kind).length > 1);
  }

  static usable(backups, kind) {
    // A backup from before writing holds only what was written to, not the whole state.
    return backups.filter((backup) => backup.kind === kind && !backup.error && !backup.safety);
  }

  /** Choose the two latest ones, and again if one of the chosen is deleted. */
  _choose(backups) {
    const kinds = HistoryView.kinds(backups);
    if (!kinds.includes(this._kind)) this._kind = kinds[0];
    const list = HistoryView.usable(backups, this._kind);
    const has = (id) => list.some((backup) => backup.id === id);
    if (has(this._older) && has(this._newer)) return list;
    [this._newer, this._older] = list.map((backup) => backup.id);
    this._drop();
    return list;
  }

  /** Backups of Home Assistant from before a password was set are not encrypted. */
  _encrypted(backups) {
    return backups.some((backup) => [this._older, this._newer].includes(backup.id) && backup.encryption);
  }

  /** What was compared does not belong to another choice. */
  _drop() {
    this._result = null;
    this._request = null;
  }

  async _compare() {
    const { t } = this._kit;
    const page = this._page;
    if (this._request) return;
    const encrypted = this._encrypted(page._info.backups);
    if (encrypted && !this._first.value) {
      page._fail(new Error(t("Enter the password first.")));
      return;
    }
    const passwords = [this._first.value, this._second.value || this._first.value];
    // Only needed for this one request, so they do not stay on the page.
    this._clear();
    const request = this._request = {};
    this._result = null;
    await page._run(async () => {
      page._render();
      try {
        const result = await page._ws("history", { backups: [this._older, this._newer].map((id, index) =>
          ({ backup_id: id, ...(encrypted && { password: passwords[index] }) })) });
        if (this._request === request) this._result = result;
      } catch (err) {
        // The choice was changed or the view left meanwhile.
        if (this._request === request) throw err;
      } finally {
        if (this._request === request) {
          this._request = null;
          page._render();
        }
      }
    });
  }

  render(backups) {
    const { el, t } = this._kit;
    const page = this._page;
    if (!HistoryView.kinds(backups).length) {
      return [page._note("info", t("It takes two backups of the same kind to compare them."))];
    }
    const list = this._choose(backups);
    const encrypted = this._encrypted(backups);
    this._second.hidden = !encrypted;
    return [
      el("style", { textContent: STYLE }),
      el("section", { className: "card stack" },
        el("p", {}, t("Pick two backups of the same kind. Nothing is changed.")),
        this._kinds(backups),
        el("div", { className: "pick" },
          this._select(t("Older backup"), "_older", list),
          this._select(t("Newer backup"), "_newer", list)),
        encrypted && el("div", { className: "pick" }, this._first, this._second),
        el("div", {}, page._button(t(this._request ? "Comparing …" : "Show changes"), () => this._compare(),
          { primary: true, disabled: this._request || this._older === this._newer, name: "mdi:compare" }))),
      ...(this._result ? this._changes(this._result, backups) : []),
    ];
  }

  _kinds(backups) {
    const { el } = this._kit;
    const kinds = HistoryView.kinds(backups);
    return kinds.length > 1 && el("div", { className: "row" }, ...kinds.map((kind) => {
      const chip = el("button", { type: "button", className: "chip", onclick: () => {
        this._kind = kind;
        this._older = this._newer = null;
        this._drop();
        this._page._render();
      } }, kind === "ha" ? "Home Assistant" : "Gateway");
      chip.setAttribute("aria-pressed", String(kind === this._kind));
      return chip;
    }));
  }

  _select(label, field, list) {
    const { el, made, version } = this._kit;
    const box = el("select", { onchange: () => {
      this[field] = box.value;
      this._drop();
      this._page._render();
    } }, ...list.map((backup) => el("option", { value: backup.id, selected: backup.id === this[field] },
      `${made(backup)}, ${version(backup)}`)));
    box.setAttribute("aria-label", label);
    return el("label", {}, label, box);
  }

  _changes(result, backups) {
    const { el, t, inText, made } = this._kit;
    const page = this._page;
    const name = (id) => {
      const backup = backups.find((entry) => entry.id === id);
      return backup ? inText(made(backup)) : id;
    };
    const { items = [], doubtful = [], unknown = [], groups = [], notes } = result;
    const none = !items.length && !groups.length;
    const plain = none && !doubtful.length && !unknown.length;
    return [
      el("section", { className: "card stack" },
        el("div", { className: "tight" }, el("h2", {}, t("Changed")),
          el("p", { className: "muted" }, t("From {older} to {newer}", { older: name(result.older), newer: name(result.newer) }))),
        none && page._note(plain ? "good" : "info", plain ? t("No changes between these two backups.")
          : t("No certain changes between these two backups.")),
        items.length > 0 && el("div", { className: "changes" }, ...items.map((item) => this._item(item))),
        ...groups.map((group) => page._fold(`history-${group.title}`, `${group.title} (${group.items.length})`,
          el("div", { className: "changes" }, ...group.items.map((item) => this._item(item)))))),
      doubtful.length > 0 && el("section", { className: "card stack" },
        el("div", { className: "tight" }, el("h2", {}, t("Maybe changed")), el("p", { className: "muted" },
          t("These values were not read freshly in one of the backups. The difference can be older than it looks, or none at all."))),
        el("div", { className: "changes" }, ...doubtful.map((item) => this._item(item)))),
      unknown.length > 0 && el("section", { className: "card stack" },
        el("div", { className: "tight" }, el("h2", {}, t("Not comparable")), el("p", { className: "muted" },
          t("One of the backups does not hold these values. That does not mean that they are gone."))),
        el("ul", { className: "lines" }, ...unknown.map((item) => el("li", {}, el("span", {},
          `${this._title(item)}: ${item.texts.join("; ")}`))))),
      notes.length > 0 && page._note("info", el("strong", {}, t("Good to know")),
        ...notes.map((note) => el("p", {}, note))),
    ];
  }

  _title(item) {
    return item.room ? `${item.name} (${item.room})` : item.name;
  }

  _item(item) {
    const { el, t } = this._kit;
    // Values that are doubtful for the same reason stand together, the reason below.
    const reasons = [...new Set(item.changes.map((change) => change.reason))];
    return el("div", { className: "change" },
      el("div", { className: "head" }, el("h3", { style: "flex: 1; min-width: 0" }, this._title(item)),
        el("span", { className: `tag ${item.status}` }, t(item.status))),
      ...reasons.flatMap((reason) => [
        el("dl", {}, ...item.changes.filter((change) => change.reason === reason).map((change) => el("div", {},
          el("dt", {}, change.name), ...this._values(change)))),
        reason && el("p", { className: "muted" }, reason)]));
  }

  /** Old and new value; without both there is only the word for what happened. */
  _values(change) {
    const { el, t } = this._kit;
    const { old, new: value, status } = change;
    const line = (word, text, className = "") => el("dd", { className }, `${t(word)}: ${text}`);
    if (!old && !value) return [el("dd", {}, t("changed"))];
    if (status === "new") return [line("new", value)];
    if (status === "removed") return [line("removed", old)];
    return [line("before", old || "–", "was"), line("now", value || "–")];
  }
}
