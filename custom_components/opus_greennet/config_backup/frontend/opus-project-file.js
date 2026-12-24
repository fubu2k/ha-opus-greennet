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
  "Shows where a project file of the OPUS ConfigTool (.viactp) and the gateway differ. Nothing is changed, and no device is asked by radio.":
    "Zeigt, wo eine Projektdatei aus dem OPUS ConfigTool (.viactp) und das Gateway voneinander abweichen. Dabei wird nichts geändert und kein Gerät per Funk abgefragt.",
  "The file holds keys. It is read in this browser only and not stored. For the comparison, Home Assistant gets names, rooms, device IDs, settings and links, but no keys.":
    "Die Datei enthält Schlüssel. Sie wird nur hier im Browser gelesen und nicht gespeichert. Für den Vergleich bekommt Home Assistant Namen, Räume, Geräte-IDs, Einstellungen und Verknüpfungen, aber keine Schlüssel.",
  "Gateway": "Gateway",
  "Choose file": "Datei auswählen",
  "Choose another file": "Andere Datei auswählen",
  "Comparing …": "Wird verglichen …",
  "No gateway is connected.": "Es ist kein Gateway verbunden.",
  "The file is empty.": "Die Datei ist leer.",
  "The file is too large for a project file.": "Die Datei ist zu groß für eine Projektdatei.",
  "This is not a project file of the ConfigTool, or its format is not known.": "Das ist keine Projektdatei aus dem ConfigTool, oder ihr Aufbau ist unbekannt.",
  "The project file holds no devices.": "In der Projektdatei sind keine Geräte.",
  "The project file holds too many devices.": "In der Projektdatei sind zu viele Geräte.",
  "File of {when}": "Datei vom {when}",
  "This is when the file was last saved. After copying or downloading it can be a later time. The gateway may have been changed since.":
    "Das ist der Zeitpunkt, an dem die Datei zuletzt gespeichert wurde. Nach dem Kopieren oder Herunterladen kann er später liegen. Am Gateway kann sich seitdem etwas geändert haben.",
  "{number} devices are in both, {different} of them differ.": "{number} Geräte gibt es in beiden, {different} davon weichen ab.",
  "No differences found.": "Keine Unterschiede gefunden.",
  "Different": "Abweichungen",
  "Only in the file": "Nur in der Datei",
  "These devices are missing on this gateway.": "Diese Geräte fehlen in diesem Gateway.",
  "Only on the gateway": "Nur im Gateway",
  "These devices are missing in the file.": "Diese Geräte fehlen in der Datei.",
  "Not comparable": "Nicht vergleichbar",
  "Good to know": "Gut zu wissen",
  "in the file": "in der Datei",
  "on the gateway": "im Gateway",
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
  .changes { display: grid; gap: 4px; }
  .change { border-top: 1px solid var(--divider-color); padding: 12px 0; display: grid; gap: 8px; }
  .change dl { margin: 0; display: grid; gap: 8px; }
  .change dt { font-size: 14px; font-weight: 500; }
  .change dd { margin: 0; font-size: 14px; line-height: 1.5; overflow-wrap: anywhere; }
  .pick { display: grid; gap: 6px; font-size: 14px; color: var(--secondary-text-color); }
`;

export class ProjectView {
  /** ``kit`` holds the building blocks of the page: el and t. */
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
        // The browser's own message can name the path of the file.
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
    const label = this._request ? "Comparing …" : this._project ? "Choose another file" : "Choose file";
    return [
      el("style", { textContent: STYLE }),
      el("section", { className: "card stack" },
        el("p", {}, t("Shows where a project file of the OPUS ConfigTool (.viactp) and the gateway differ. Nothing is changed, and no device is asked by radio.")),
        page._note("info", t("The file holds keys. It is read in this browser only and not stored. For the comparison, Home Assistant gets names, rooms, device IDs, settings and links, but no keys.")),
        loaded.length > 1 && this._select(loaded),
        !loaded.length && page._note("warn", t("No gateway is connected.")),
        this._file,
        el("div", {}, page._button(t(label), () => this._file.click(),
          { primary: true, disabled: this._request || !loaded.length, name: "mdi:file-compare" }))),
      ...(this._result ? this._shown(this._result) : []),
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

  _shown({ modified, compared, items, unknown, notes }) {
    const { el, t } = this._kit;
    const page = this._page;
    const [both, file, gateway] = ["both", "file", "gateway"].map((where) => items.filter((item) => item.where === where));
    return [
      el("section", { className: "card stack" },
        el("div", { className: "tight" }, el("h2", {}, t("File of {when}", { when: modified })),
          el("p", { className: "muted" }, t("This is when the file was last saved. After copying or downloading it can be a later time. The gateway may have been changed since."))),
        items.length || unknown.length ? el("p", {}, t("{number} devices are in both, {different} of them differ.", { number: compared, different: both.length }))
          : page._note("good", t("No differences found."))),
      this._group(t("Only in the file"), t("These devices are missing on this gateway."), file),
      this._group(t("Only on the gateway"), t("These devices are missing in the file."), gateway),
      this._group(t("Different"), null, both),
      unknown.length > 0 && el("section", { className: "card stack" }, el("h2", {}, t("Not comparable")),
        el("ul", { className: "lines" }, ...unknown.map((item) => el("li", {}, el("span", {},
          `${this._title(item)}: ${item.texts.join("; ")}`))))),
      notes.length > 0 && page._note("info", el("strong", {}, t("Good to know")),
        ...notes.map((note) => el("p", {}, note))),
    ];
  }

  _group(title, hint, items) {
    const { el } = this._kit;
    return items.length > 0 && el("section", { className: "card stack" },
      el("div", { className: "tight" }, el("h2", {}, `${title} (${items.length})`), hint && el("p", { className: "muted" }, hint)),
      items[0].changes.length ? el("div", { className: "changes" }, ...items.map((item) => this._item(item)))
        : el("ul", { className: "lines" }, ...items.map((item) => el("li", {}, el("span", {}, `${this._title(item)}, ${item.id}`)))));
  }

  _title(item) {
    return item.room ? `${item.name} (${item.room})` : item.name;
  }

  _item(item) {
    const { el, t } = this._kit;
    const line = (where, value) => el("dd", {}, `${where}: ${value ?? t("none")}`);
    // Values with the same reason stand together, the reason below.
    const reasons = [...new Set(item.changes.map((change) => change.reason))];
    return el("div", { className: "change" }, el("h3", {}, this._title(item)),
      ...reasons.flatMap((reason) => [
        el("dl", {}, ...item.changes.filter((change) => change.reason === reason).map((change) => el("div", {},
          el("dt", {}, change.name), line(t("in the file"), change.file), line(t("on the gateway"), change.gateway)))),
        reason && el("p", { className: "muted" }, reason)]));
  }
}
