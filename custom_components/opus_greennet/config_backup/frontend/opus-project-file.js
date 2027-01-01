/**
 * Compare a project file of the ConfigTool (.viactp) with a gateway, as its own view
 * of the backup page.
 *
 * The file holds device keys in clear text, so it is read here and never sent, stored
 * or logged. Only what is named in this file is taken from it: names, rooms, the
 * settings in FIELDS and link tables. Everything is set as text, never as HTML.
 */

/** German texts; the English ones are in the code. */
export const GERMAN = {
  "What is a project file?": "Was ist die Projektdatei?",
  "It is the export of your installation from the OPUS ConfigTool, the PC program for the USB radio stick. It holds what was planned there: devices, names, rooms, settings and links.":
    "Das ist der Export deiner Anlage aus dem OPUS ConfigTool, dem PC-Programm zum USB-Funkstick. Darin steht, was dort geplant wurde: Geräte, Namen, Räume, Einstellungen und Verknüpfungen.",
  "Save your project in the ConfigTool.": "Speichere dein Projekt im ConfigTool.",
  "Choose the saved file here. Its name ends in .viactp.": "Wähle die gespeicherte Datei hier aus. Ihr Name endet auf .viactp.",
  "This page shows what is different on the gateway.": "Die Seite zeigt dir dann, was im Gateway anders ist.",
  "It only compares. Nothing is changed, and no device is asked by radio.": "Es wird nur verglichen. Dabei wird nichts geändert und kein Gerät per Funk abgefragt.",
  "The file holds keys. It is read in this browser only and not stored. For the comparison, Home Assistant gets names, rooms, device IDs, settings and links, but no keys.":
    "Die Datei enthält Schlüssel. Sie wird nur hier im Browser gelesen und nicht gespeichert. Für den Vergleich bekommt Home Assistant Namen, Räume, Geräte-IDs, Einstellungen und Verknüpfungen, aber keine Schlüssel.",
  "Gateway": "Gateway",
  "Project file": "Projektdatei",
  "Choose project file": "Projektdatei auswählen",
  "Choose another file": "Andere Datei auswählen",
  "Comparing …": "Wird verglichen …",
  "No gateway is connected.": "Es ist kein Gateway verbunden.",
  "The file is empty.": "Die Datei ist leer.",
  "The file is too large for a project file.": "Die Datei ist zu groß für eine Projektdatei.",
  "This is not a project file of the ConfigTool, or its format is not known.": "Das ist keine Projektdatei aus dem ConfigTool, oder ihr Aufbau ist unbekannt.",
  "The project file holds no devices.": "In der Projektdatei sind keine Geräte.",
  "The project file holds too many devices.": "In der Projektdatei sind zu viele Geräte.",
  "No differences found": "Keine Unterschiede gefunden",
  "No device is in both": "Datei und Gateway haben kein Gerät gemeinsam",
  "No different settings or links found": "Keine Unterschiede bei Einstellungen und Verknüpfungen gefunden",
  "One device is set up differently": "Ein Gerät ist anders eingestellt",
  "{number} devices are set up differently": "{number} Geräte sind anders eingestellt",
  "Project file of {when}": "Projektdatei vom {when}",
  "This is when the file was last saved. After copying or downloading it can be a later time. The gateway may have been changed since.":
    "Das ist der Zeitpunkt, an dem die Datei zuletzt gespeichert wurde. Nach dem Kopieren oder Herunterladen kann er später liegen. Am Gateway kann sich seitdem etwas geändert haben.",
  "no difference": "ohne Unterschied",
  "not fully comparable": "nicht vollständig vergleichbar",
  "set up differently": "anders eingestellt",
  "only name or room": "nur Name oder Raum",
  "only in the file": "nur in der Datei",
  "only on the gateway": "nur im Gateway",
  "Set up differently": "Anders eingestellt",
  "Settings, links or the repeater differ. Look at these first.": "Einstellungen, Verknüpfungen oder der Repeater weichen ab. Schau dir diese Geräte zuerst an.",
  "Only name or room": "Nur Name oder Raum",
  "Only the labels differ. That has no effect on how the devices work.": "Nur die Beschriftung ist anders. Auf die Funktion hat das keinen Einfluss.",
  "Only in the file": "Nur in der Datei",
  "The gateway does not list these devices. That can be on purpose: for devices that were hidden or taken out, or wall switches that are linked with an actuator directly.":
    "Diese Geräte stehen nicht in der Geräteliste des Gateways. Das kann gewollt sein, zum Beispiel bei ausgeblendeten oder ausgebauten Geräten und bei Wandsendern, die direkt mit einem Gerät verknüpft sind.",
  "Only on the gateway": "Nur im Gateway",
  "These devices are missing in the file, for example because they were learned in without the ConfigTool.":
    "Diese Geräte fehlen in der Datei, zum Beispiel weil sie ohne das ConfigTool angelernt wurden.",
  "Without a room": "Ohne Raum",
  "Not comparable": "Nicht vergleichbar",
  "Notes on the comparison": "Hinweise zum Vergleich",
  "none": "nicht vorhanden",
};

const MAX_FILE = 10 * 1024 * 1024;
const MAX_DEVICES = 2000;
const MAX_TEXT = 200;
const LIST = "listDatenObjektInAnordnung";
const NO_ID = [0, 0xffffffff];

/** What is read of the settings; project_file.py knows what each one means. */
const FIELDS = [
  "iBetriebsart", "iNachlaufZeit", "iReinigungsZeit", "iAbschaltwarnungZeit", "iAbschaltwarnungDauer",
  "iHelligkeitsschwelle", "iLedFarbe", "iViNET", "iFahrzeit100Prozent_10ms", "iRotationszeit100Prozent_10ms",
  "iMaximaleHaltezeit_s", "iRampenZeit1_100ms", "iRampenZeit2_100ms", "iRampenZeit3_100ms",
  "iRampenZeitSchalt_100ms", "iDimLimitUnten", "iDimLimitOben", "iPIR_AliveZyklus_s",
  "iPIR_ZeitBisPIROffGemeldetWird_s", "iReCOM_ZykluszeitReComBereitschaft_s", "iRepeater",
];
/** By their number in the last transfer to a switch; the file has no name for them. */
const SENT = { 12: "rockerB", 13: "externalInput" };

/** An error whose text is only a key of the table above, never a part of the file. */
class ProjectFileError extends Error {}

const child = (node, name) => [...(node?.children || [])].find((entry) => entry.localName === name);
// Cut by characters: half of an emoji at the end cannot be sent.
const text = (node, name) => [...(child(node, name)?.textContent || "").trim()].slice(0, MAX_TEXT).join("");

function number(node, name) {
  const value = text(node, name);
  return /^\d{1,10}$/.test(value) && Number(value) <= 0xffffffff ? Number(value) : null;
}

const hex = (value) => value.toString(16).toUpperCase().padStart(8, "0");

function parse(content) {
  // The ConfigTool writes no document type. One could define entities that grow
  // without limit or point to somewhere else, so such a file is not parsed at all.
  if (/<!(DOCTYPE|ENTITY)/i.test(content)) return null;
  const root = new DOMParser().parseFromString(content, "application/xml");
  if (root.getElementsByTagName("parsererror").length) return null;
  return root.documentElement.localName === "Datenmodell" ? root.documentElement : null;
}

/** The rows of a link table that are in use, null if the table was never written. */
function rows(sent, name, devices) {
  const entries = [...(child(sent, name)?.children || [])];
  if (!entries.length) return null;
  return entries.flatMap((entry) => {
    const id = number(entry, "u32EnOceanId");
    if (id === null || NO_ID.includes(id)) return [];
    // Anything else can be a gateway, and its ID is its password.
    const target = devices.has(id) ? hex(id) : hex(id).slice(-4);
    return [[target, number(entry, "u32EEP") || 0, number(entry, "u8Channel") || 0]];
  });
}

function fields(node) {
  const found = {};
  for (const name of FIELDS) {
    const value = number(node, name);
    if (value !== null) found[name] = value;
  }
  if (node.localName === "DatenObjektInAnordnungAktor_ViACT2C") {
    for (const entry of child(child(node, "recomDatenLetzterUpload"), "listConfigEntry")?.children || []) {
      const name = SENT[number(entry, "u16Index")];
      const value = number(entry, "u64Value");
      if (name && value !== null) found[name] = value;
    }
  }
  return found;
}

/** Take what is compared out of a file; everything else stays behind. */
export async function readProject(file) {
  if (!file.size) throw new ProjectFileError("The file is empty.");
  if (file.size > MAX_FILE) throw new ProjectFileError("The file is too large for a project file.");
  const unknown = "This is not a project file of the ConfigTool, or its format is not known.";
  let root;
  try {
    root = parse(new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer()));
  } catch {
    // Said below. The browser's own message could quote the file.
  }
  const lists = [...(root?.children || [])].filter((node) => node.localName.startsWith(LIST));
  if (!lists.length) throw new ProjectFileError(unknown);
  const rooms = new Map([...(child(root, "listDatenObjektRaum")?.children || [])]
    .map((room) => [text(room, "iIndexOfTabPage"), text(room, "strRaumname")]));
  const nodes = [];
  const gateways = [];
  const unassigned = [];
  for (const list of lists) {
    for (const node of list.children) {
      // Labels on the plan have no such field at all.
      if (!child(node, "u32EnOceanId")) continue;
      const id = number(node, "u32EnOceanId");
      if (id === null || NO_ID.includes(id)) unassigned.push(text(node, "strNameInAnordnung"));
      else if (list.localName === `${LIST}Gateway`) gateways.push(hex(id).slice(-4));
      else nodes.push([id, node]);
    }
  }
  if (!nodes.length) throw new ProjectFileError("The project file holds no devices.");
  if (nodes.length + gateways.length + unassigned.length > MAX_DEVICES) {
    throw new ProjectFileError("The project file holds too many devices.");
  }
  const devices = new Set(nodes.map(([id]) => id));
  return {
    version: text(root, "strDatenmodellVersion"),
    modified: new Date(file.lastModified).toISOString(),
    gateways,
    unassigned,
    devices: nodes.map(([id, node]) => {
      const sent = child(node, "recomDatenLetzterUpload");
      const inbound = rows(sent, "listLinkTableInbound", devices);
      const outbound = rows(sent, "listLinkTableOutbound", devices);
      return {
        id: hex(id),
        name: text(node, "strNameInAnordnung"),
        room: rooms.get(text(node, "iIndexOfTabPage")) || "",
        fields: fields(node),
        ...(inbound && { inbound }),
        ...(outbound && { outbound }),
      };
    }),
  };
}

const STYLE = `
  .how { padding-left: 22px; display: grid; gap: 4px; }
  .pick { display: grid; gap: 6px; font-size: 14px; color: var(--secondary-text-color); }
  .tiles { display: grid; gap: 12px; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); }
  .tile { display: grid; gap: 2px; align-content: start; padding: 12px 16px; border: 0; border-radius: 14px;
    background: var(--soft); font-size: 14px; line-height: 1.35; text-align: left; }
  button.tile:hover { background: var(--tint); }
  .tile strong { font-size: 24px; font-weight: 500; line-height: 1.2; }
  .tile.good strong { color: color-mix(in srgb, var(--good) 65%, var(--primary-text-color)); }
  .tile.warn { background: color-mix(in srgb, var(--warn) 15%, transparent); }
  .part > summary { display: flex; align-items: center; gap: 12px; padding: 0; color: inherit; list-style: none; }
  .part > summary::-webkit-details-marker { display: none; }
  .part > summary h2 { flex: 1; min-width: 0; }
  .part > summary ha-icon { flex: none; color: var(--secondary-text-color); transition: transform .15s; }
  .part[open] > summary ha-icon { transform: rotate(180deg); }
  .part[open] > summary { margin-bottom: 8px; }
  .part { scroll-margin-top: calc(var(--header-height, 56px) + 12px); }
  .compare { width: 100%; border-collapse: collapse; table-layout: fixed; font-size: 14px; line-height: 1.45; }
  .compare th, .compare td { padding: 8px 12px 8px 0; text-align: left; vertical-align: top; overflow-wrap: anywhere; }
  .compare thead th { font-size: 13px; font-weight: 400; color: var(--secondary-text-color); }
  .compare tbody th { font-weight: 400; color: var(--secondary-text-color); }
  .compare tbody tr > * { border-top: 1px solid var(--divider-color); }
  .compare tbody .device-name > * { padding-top: 16px; font-size: 15px; font-weight: 500; color: var(--primary-text-color); }
  .compare tbody .device-name + tr > * { border-top: 0; }
  .compare tbody .why > * { border-top: 0; padding-top: 0; color: var(--secondary-text-color); }
  .compare .none { color: var(--secondary-text-color); font-style: italic; }
  .rooms { margin: 12px 0 0; display: grid; gap: 12px; }
  .rooms dt { font-size: 14px; font-weight: 500; }
  .rooms dd { margin: 0; font-size: 14px; line-height: 1.6; overflow-wrap: anywhere; }
`;

export class ProjectView {
  /** ``kit`` holds the building blocks of the page: el, icon and t. */
  constructor(page, kit) {
    this._page = page;
    this._kit = kit;
    this._entry = null;
    this._file = kit.el("input", { type: "file", accept: ".viactp", hidden: true, onchange: () => {
      const file = this._file.files[0];
      this._file.value = "";
      if (file) this._read(file);
    } });
    this.close();
  }

  /** Forget what was read and compared. */
  close() {
    this._open = {};
    this._project = null;
    this._result = null;
    this._request = null;
  }

  async _read(file) {
    const { t } = this._kit;
    this.close();
    await this._work(async (request) => {
      let project;
      try {
        project = await readProject(file);
      } catch (err) {
        // The browser's own message can name the path of the file, so it is not passed on.
        // eslint-disable-next-line preserve-caught-error
        throw new Error(t(err instanceof ProjectFileError ? err.message
          : "This is not a project file of the ConfigTool, or its format is not known."));
      }
      if (this._request === request) this._project = project;
      return this._project;
    });
  }

  /** Compare what ``load`` returns with the chosen gateway. */
  async _work(load) {
    const page = this._page;
    const request = this._request = {};
    this._result = null;
    await page._run(async () => {
      page._render();
      try {
        const project = await load(request);
        if (this._request !== request) return;
        const result = await page._ws("project_compare", { entry_id: this._entry, project });
        if (this._request === request) this._result = result;
      } catch (err) {
        // Another gateway was chosen or the view left meanwhile.
        if (this._request === request) throw err;
      } finally {
        if (this._request === request) {
          this._request = null;
          page._render();
        }
      }
    });
  }

  render({ gateways }) {
    const { el, t } = this._kit;
    const page = this._page;
    const loaded = gateways.filter((gateway) => gateway.loaded);
    if (!loaded.some((gateway) => gateway.entry_id === this._entry)) {
      // An answer that is still on its way belongs to the other gateway.
      this._entry = loaded[0]?.entry_id || null;
      this._request = null;
      this._result = null;
      if (this._entry && this._project) queueMicrotask(() => this._project && this._work(() => this._project));
    }
    const label = this._request ? "Comparing …" : this._project ? "Choose another file" : "Choose project file";
    const choose = [
      loaded.length > 1 && this._select(loaded),
      !loaded.length && page._note("warn", t("No gateway is connected.")),
      this._file,
      el("div", {}, page._button(t(label), () => this._file.click(),
        { primary: !this._result, disabled: this._request || !loaded.length, name: "mdi:file-compare" })),
    ];
    return [
      el("style", { textContent: STYLE }),
      ...(this._result ? this._shown(this._result, choose) : [el("section", { className: "card stack" },
        el("div", { className: "tight" }, el("h2", {}, t("What is a project file?")),
          el("p", {}, t("It is the export of your installation from the OPUS ConfigTool, the PC program for the USB radio stick. It holds what was planned there: devices, names, rooms, settings and links."))),
        el("ol", { className: "how" }, el("li", {}, t("Save your project in the ConfigTool.")),
          el("li", {}, t("Choose the saved file here. Its name ends in .viactp.")),
          el("li", {}, t("This page shows what is different on the gateway."))),
        el("p", { className: "muted" }, t("It only compares. Nothing is changed, and no device is asked by radio.")),
        page._note("info", t("The file holds keys. It is read in this browser only and not stored. For the comparison, Home Assistant gets names, rooms, device IDs, settings and links, but no keys.")),
        ...choose)]),
    ];
  }

  _select(loaded) {
    const { el, t } = this._kit;
    const box = el("select", { disabled: Boolean(this._request && !this._project), onchange: () => {
      this._entry = box.value;
      this._request = null;
      this._result = null;
      if (this._project) this._work(() => this._project);
      else this._page._render();
    } }, ...loaded.map((gateway) => el("option",
      { value: gateway.entry_id, selected: gateway.entry_id === this._entry }, gateway.title)));
    box.setAttribute("aria-label", t("Gateway"));
    return el("label", { className: "pick" }, t("Gateway"), box);
  }

  _shown({ modified, compared, items, unknown, warnings = [], notes }, choose) {
    const { el, t } = this._kit;
    const [both, file, gateway] = ["both", "file", "gateway"].map((where) => items.filter((item) => item.where === where));
    const labels = both.filter((item) => item.changes.every((change) => change.label));
    const set = both.filter((item) => !labels.includes(item));
    // A device can differ and still have parts that only the file holds.
    const same = compared - new Set([...both, ...unknown].map((item) => item.id)).size;
    const headline = !compared ? t("No device is in both") : !items.length && !unknown.length ? t("No differences found") : !set.length ? t("No different settings or links found")
      : set.length === 1 ? t("One device is set up differently") : t("{number} devices are set up differently", { number: set.length });
    const part = {
      set: this._part("set", t("Set up differently"), t("Settings, links or the repeater differ. Look at these first."), set, true,
        () => this._table(set)),
      labels: this._part("labels", t("Only name or room"), t("Only the labels differ. That has no effect on how the devices work."), labels, false,
        () => this._table(labels)),
      file: this._part("file", t("Only in the file"), t("The gateway does not list these devices. That can be on purpose: for devices that were hidden or taken out, or wall switches that are linked with an actuator directly."),
        file, false, () => this._rooms(file)),
      gateway: this._part("gateway", t("Only on the gateway"), t("These devices are missing in the file, for example because they were learned in without the ConfigTool."),
        gateway, false, () => this._rooms(gateway)),
      notes: (unknown.length > 0 || notes.length > 0) && this._part("notes", t("Notes on the comparison"), null, null, false,
        () => el("div", { className: "stack" },
          unknown.length > 0 && el("div", { className: "tight" }, el("h3", {}, t("Not comparable")),
            el("ul", { className: "lines" }, ...unknown.map((item) => el("li", {}, el("span", {},
              `${this._title(item)}: ${item.texts.join("; ")}`))))),
          ...notes.map((note) => el("p", {}, note)))),
    };
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const tile = (number, label, tone, target) => {
      const content = [el("strong", {}, String(number)), el("span", {}, label)];
      if (!target) return el("div", { className: `tile ${tone}` }, ...content);
      return el("button", { type: "button", className: `tile ${tone}`, onclick: () => {
        target.open = true;
        target.scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "start" });
        target.querySelector("summary").focus({ preventScroll: true });
      } }, ...content);
    };
    return [
      el("section", { className: "card stack" },
        el("div", { className: "tight" }, el("h1", {}, headline), el("p", {}, t("Project file of {when}", { when: modified })),
          el("p", { className: "muted" }, t("This is when the file was last saved. After copying or downloading it can be a later time. The gateway may have been changed since."))),
        warnings.length > 0 && this._page._note("warn", ...warnings.map((text) => el("p", {}, text))),
        el("div", { className: "tiles" },
          tile(same, t("no difference"), same ? "good" : ""),
          part.set && tile(set.length, t("set up differently"), "warn", part.set),
          part.labels && tile(labels.length, t("only name or room"), "", part.labels),
          part.file && tile(file.length, t("only in the file"), "", part.file),
          part.gateway && tile(gateway.length, t("only on the gateway"), "", part.gateway),
          unknown.length > 0 && tile(unknown.length, t("not fully comparable"), "", part.notes)),
        ...choose),
      ...Object.values(part).map((box) => box && el("section", { className: "card" }, box)),
    ];
  }

  /** A part of the result that can be folded; it stays as it is over rendering. */
  _part(key, title, hint, items, open, content) {
    const { el, icon } = this._kit;
    if (items && !items.length) return null;
    const box = el("details", { className: "part", open: this._open[key] ?? open },
      el("summary", {}, el("h2", {}, items ? `${title} (${items.length})` : title), icon("mdi:chevron-down")),
      hint && el("p", { className: "muted" }, hint), content());
    box.addEventListener("toggle", () => { if (box.isConnected) this._open[key] = box.open; });
    return box;
  }

  _title(item) {
    return item.room ? `${item.name} (${item.room})` : item.name;
  }

  /** One line for each value, with the file and the gateway side by side. */
  _table(items) {
    const { el, t } = this._kit;
    const head = (text, scope, colSpan = 1) => el("th", { scope, colSpan }, text);
    const value = (text) => el("td", { className: (text ?? null) === null ? "none" : "" }, text ?? t("none"));
    return el("table", { className: "compare" },
      el("thead", {}, el("tr", {}, el("td", {}), head(t("Project file"), "col"), head(t("Gateway"), "col"))),
      ...items.map((item) => {
        // Values with the same reason stand together. Below them it says which ones it is about.
        const reasons = [...new Set(item.changes.map((change) => change.reason))];
        return el("tbody", {}, el("tr", { className: "device-name" }, head(this._title(item), "rowgroup", 3)),
          ...reasons.flatMap((reason) => {
            const changes = item.changes.filter((change) => change.reason === reason);
            const names = item.changes.length > 1 ? `${[...new Set(changes.map((change) => change.name))].join(", ")}: ` : "";
            return [...changes.map((change) =>
              el("tr", {}, head(change.name, "row"), value(change.file), value(change.gateway))),
            reason && el("tr", { className: "why" }, el("td", { colSpan: 3 }, `${names}${reason}`))];
          }));
      }));
  }

  /** Devices that only one side has, by room. */
  _rooms(items) {
    const { el, t } = this._kit;
    // Map.groupBy is missing in the web view of older phones.
    const rooms = new Map();
    for (const item of items) rooms.set(item.room || "", [...(rooms.get(item.room || "") || []), item]);
    return el("dl", { className: "rooms" }, ...[...rooms].sort(([a], [b]) => !a - !b || a.localeCompare(b, this._page._hass.locale?.language, { numeric: true })).map(([room, list]) =>
      el("div", {}, el("dt", {}, room || t("Without a room")),
        ...list.map((item) => el("dd", {}, `${item.name}, ${item.id}`)))));
  }
}
