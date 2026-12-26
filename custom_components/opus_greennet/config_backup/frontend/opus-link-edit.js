/**
 * Link wall switches and sensors directly to actuators, as its own view of the
 * backup page. Such a link works without Home Assistant and without the gateway.
 *
 * The page loads this file when the view is opened and hands over its building
 * blocks. Everything from the gateway is set as text, never as HTML.
 */

/** German texts; the English ones are in the code. */
export const GERMAN = {
  "Button or sensor": "Taster oder Sensor",
  "Which button or sensor?": "Welcher Taster oder Sensor?",
  "A direct link also works when Home Assistant or the gateway is off.":
    "Eine direkte Verknüpfung funktioniert auch, wenn Home Assistant oder das Gateway aus ist.",
  "No gateway is connected right now.": "Gerade ist kein Gateway verbunden.",
  "Select all": "Alle auswählen",
  "Select none": "Keine auswählen",
  "Loading the devices …": "Geräte werden geladen …",
  "Find it by pressing": "Durch Drücken finden",
  "Stop searching": "Suche beenden",
  "Now press the wall switch. It works as usual: whatever it controls will switch.":
    "Drücke jetzt den Taster. Er funktioniert wie immer: Was er steuert, schaltet dabei.",
  "Nothing was heard. Choose it from the list or type its address.":
    "Nichts gehört. Wähle ihn aus der Liste oder gib seine Adresse ein.",
  "The search could not be started.": "Die Suche konnte nicht gestartet werden.",
  "Heard: {name}. Which one did you press?": "Gehört: {name}. Welchen hast du gedrückt?",
  "The gateway often only hears the actuator that reacts, so its linked buttons are listed too.":
    "Das Gateway hört oft nur das Gerät, das reagiert. Deshalb stehen hier auch die Taster, die damit verknüpft sind.",
  "Heard: {name}. It cannot be linked here.": "Gehört: {name}. Damit lässt sich hier nichts verknüpfen.",
  "Not in the list? Type its address": "Nicht in der Liste? Adresse eingeben",
  "The address is on the back of the wall switch, eight characters, 0 to 9 and A to F.":
    "Die Adresse steht hinten auf dem Taster, acht Zeichen, 0 bis 9 und A bis F.",
  "Address of the wall switch": "Adresse des Tasters",
  "Use this address": "Diese Adresse nehmen",
  "An address has eight characters, 0 to 9 and A to F.": "Eine Adresse hat acht Zeichen, 0 bis 9 und A bis F.",
  "Wall switch {address}": "Taster {address}",
  "No button or sensor is known yet. Type the address of a wall switch below.":
    "Noch ist kein Taster oder Sensor bekannt. Gib unten die Adresse eines Tasters ein.",
  "Buttons on the device itself": "Tasten am Gerät selbst",
  "Wall switch": "Taster",
  "Motion detector": "Bewegungsmelder",
  "Sensor": "Sensor",
  "deleted at the gateway": "am Gateway gelöscht",
  "not linked yet": "noch nicht verknüpft",
  "linked to {devices}": "{devices} verknüpft",
  "Link {name}": "{name} verknüpfen",
  "Another button or sensor": "Anderer Taster oder Sensor",
  "Which rocker?": "Welche Wippe?",
  "Rocker {letter}": "Wippe {letter}",
  "All rockers": "Alle Wippen",
  "A double switch has the rockers A and B, a single one only one of them. If it controls something already, “Find it by pressing” shows which.":
    "Ein Doppeltaster hat die Wippen A und B, ein einfacher nur eine davon. Steuert sie schon etwas, zeigt „Durch Drücken finden“, welche es ist.",
  "What should it do?": "Was soll passieren?",
  "Use it as usual": "Normal bedienen",
  "Like any light switch: the lamps you tick go on and off and can be dimmed, blinds go up and down.":
    "Wie ein gewöhnlicher Lichtschalter: Die angehakten Lampen gehen an und aus und lassen sich dimmen, Jalousien fahren hoch und runter.",
  "All off": "Alles ausschalten",
  "One press switches off every device you tick below, for example at the front door. Devices you do not tick stay as they are.":
    "Ein Druck schaltet alle Geräte aus, die du unten anhakst, zum Beispiel an der Haustür. Was keinen Haken hat, bleibt, wie es ist.",
  "All on": "Alles einschalten",
  "One press switches on every device you tick below. Devices you do not tick stay as they are.":
    "Ein Druck schaltet alle Geräte ein, die du unten anhakst. Was keinen Haken hat, bleibt, wie es ist.",
  "All blinds up": "Alle Jalousien hoch",
  "One press moves every blind you tick below up. Blinds you do not tick stay where they are.":
    "Ein Druck fährt alle Jalousien hoch, die du unten anhakst. Was keinen Haken hat, bleibt stehen.",
  "All blinds down": "Alle Jalousien runter",
  "One press moves every blind you tick below down. Blinds you do not tick stay where they are.":
    "Ein Druck fährt alle Jalousien runter, die du unten anhakst. Was keinen Haken hat, bleibt stehen.",
  "On at motion": "Bei Bewegung einschalten",
  "The devices you tick switch on when this detector reports motion. Each device decides itself when it switches off again.":
    "Die angehakten Geräte schalten ein, wenn dieser Melder eine Bewegung meldet. Wann sie wieder ausschalten, regelt jedes Gerät selbst.",
  "Only when dark": "Nur wenn es dunkel ist",
  "The devices only switch on when this sensor reports that it is dark enough. A device takes that from one sensor only; how dark is in the settings of the device.":
    "Die Geräte schalten nur ein, wenn dieser Sensor meldet, dass es dunkel genug ist. Ein Gerät hört dafür nur auf einen Sensor; ab welcher Helligkeit, steht in den Einstellungen des Geräts.",
  "Which devices?": "Welche Geräte?",
  "Ticked devices are linked. Untick one to remove its link.":
    "Geräte mit Haken sind verknüpft. Nimm einen Haken weg, um die Verknüpfung zu entfernen.",
  "No device here can be linked to it with this function.": "Mit dieser Funktion lässt sich hier kein Gerät damit verknüpfen.",
  "channel {channel}": "Kanal {channel}",
  "linked now": "jetzt verknüpft",
  "now: {function}": "jetzt: {function}",
  "reacts to all rockers": "reagiert auf alle Wippen",
  "will be linked": "wird verknüpft",
  "will be removed": "wird entfernt",
  "left out when selecting all": "bleibt bei „Alle auswählen“ außen vor",
  "cannot be changed": "lässt sich nicht ändern",
  "Nothing changed yet": "Noch nichts geändert",
  "{number} new": "{number} neu",
  "{number} to remove": "{number} entfernen",
  "Is linked this way already.": "Ist schon so verknüpft.",
  "Nothing is written yet. Look at the links below, then press “Write”.":
    "Noch ist nichts geschrieben. Sieh dir die Verknüpfungen unten an und drücke dann „Schreiben“.",
  "What is open could not be reached by radio. Check it again later.":
    "Was offen ist, war per Funk nicht erreichbar. Prüfe es später noch einmal.",
  "Change selection": "Auswahl ändern",
  "Link more": "Weitere verknüpfen",
  "Write": "Schreiben",
  "Write these links now?": "Diese Verknüpfungen jetzt schreiben?",
  "The present links of all these devices are saved first, so you can undo this.":
    "Vorher werden die jetzigen Verknüpfungen aller dieser Geräte gesichert, du kannst es also rückgängig machen.",
  "From then on the buttons work directly, also without Home Assistant.":
    "Danach wirken die Taster direkt, auch ohne Home Assistant.",
};

const KINDS = ["link_check", "link_restore"];
const FIND = "opus_greennet/link_plan/find_button";
const ROCKERS = [["A", "A0AI"], ["B", "B0BI"], ["C", "C0CI"], ["D", "D0DI"], ["all", "all"]];
const WALL_SWITCHES = ["F6-02-01", "F6-03-01"];
const SENDER_KINDS = { button: "Wall switch", motion: "Motion detector" };
const SENDER_ICONS = { button: "mdi:gesture-tap-button", motion: "mdi:motion-sensor" };
// Shorter lists are quicker to read than to search.
const SEARCH_FROM = 8;

/** What a rocker can do: [name, role, kinds of devices or null for all, explanation]. */
const FUNCTIONS = [
  ["Use it as usual", null, null, "Like any light switch: the lamps you tick go on and off and can be dimmed, blinds go up and down."],
  ["All off", "centralOff", ["light", "switch"], "One press switches off every device you tick below, for example at the front door. Devices you do not tick stay as they are."],
  ["All on", "centralOn", ["light", "switch"], "One press switches on every device you tick below. Devices you do not tick stay as they are."],
  ["All blinds up", "centralUp", ["cover"], "One press moves every blind you tick below up. Blinds you do not tick stay where they are."],
  ["All blinds down", "centralDown", ["cover"], "One press moves every blind you tick below down. Blinds you do not tick stay where they are."],
];

const same = (one, other) => one.length === other.length && one.every((role) => other.includes(role));

export class LinkEditView {
  /** ``kit`` holds the building blocks of the page: el, t, count, badge and title. */
  constructor(page, kit) {
    this._page = page;
    this._kit = kit;
    const { el, t } = kit;
    // Reused, so rendering does not lose what is being typed.
    this._search = el("input", { type: "search", placeholder: t("Search for a device or room"), oninput: () => this.filter() });
    this._search.setAttribute("aria-label", t("Search for a device or room"));
    this._address = el("input", { type: "text", maxLength: 11, autocomplete: "off", spellcheck: false,
      placeholder: t("Address of the wall switch") });
    this._address.setAttribute("aria-label", t("Address of the wall switch"));
    this._address.addEventListener("keydown", (event) => { if (event.key === "Enter") this._typed(); });
    this._entry = null;
    this._hunt = null;
    this._leave();
  }

  open() {
    this.refresh();
  }

  /** Ask for the devices and links again: they can have changed since. */
  refresh() {
    this._choice = null;
    this._request = null;
    this._failed = false;
  }

  /** Nothing listens any more once the view is left. */
  close() {
    this._stopHunt();
    this._hunt = null;
  }

  _leave() {
    this.close();
    this.refresh();
    this._sender = null;
    this._rocker = null;
    this._roles = [];
    this._changed = new Map();
    this._search.value = "";
    this._address.value = "";
  }

  /** The job of this view that is still to be shown. */
  get _job() {
    const job = this._page._job;
    return job && KINDS.includes(job.kind) && job.id !== this._page._closedJob ? job : null;
  }

  /** Like the page does it; the reason of a refusal is at the top. */
  async _run(action) {
    await this._page._run(action);
    if (this._page._message) window.scrollTo(0, 0);
  }

  _load() {
    const entry = this._entry;
    if (this._choice || this._request === entry) return;
    this._request = entry;
    this._page._run(async () => {
      try {
        const choice = await this._page._ws("link_choice", { entry_id: entry });
        if (this._entry === entry && this._request === entry) this._choice = choice;
      } catch (err) {
        if (this._entry === entry) {
          this._failed = true;
          throw err;
        }
      } finally {
        this._page._render();
      }
    });
  }

  // -- what is linked ----------------------------------------------------------

  /** The link from the chosen button to an output, as it is now. */
  _linkOf(output, rocker = this._rocker) {
    return this._choice.links.find((link) => link.source === this._sender.key && link.target === output.key
      && (output.channel === null || (link.channel ?? 1) === output.channel)
      && (!this._sender.buttons || link.rocker === rocker));
  }

  _fits(output) {
    const sender = this._sender;
    if (output.key === sender.key) return false;
    const eeps = sender.buttons ? sender.eeps.filter((eep) => WALL_SWITCHES.includes(eep)) : sender.eeps;
    if (output.eeps && !eeps.some((eep) => output.eeps.includes(eep))) return false;
    const [, , kinds] = (sender.buttons && FUNCTIONS.find(([, role]) => role && this._roles.includes(role))) || [];
    return !kinds || kinds.includes(output.kind);
  }

  _name(device) {
    const { t } = this._kit;
    return `${device.name || (device.kind === "button" ? t("Wall switch {address}", { address: device.id }) : device.id)}`;
  }

  _outputName(output) {
    const { t } = this._kit;
    const channel = output.channel === null ? "" : output.output || t("channel {channel}", { channel: output.channel });
    return [this._name(output), channel].filter(Boolean).join(" · ");
  }

  _functionName(roles) {
    const { t } = this._kit;
    const known = FUNCTIONS.filter(([, role]) => role && roles.includes(role)).map(([name]) => t(name));
    if (roles.includes("smartMotionSensor")) known.push(t("On at motion"));
    if (roles.includes("illuminationThreshold")) known.push(t("Only when dark"));
    return known.join(", ") || t("Use it as usual");
  }

  // -- choosing -----------------------------------------------------------------

  _choose(sender, rocker = null) {
    this.close();
    this._sender = sender;
    this._search.value = "";
    const own = this._choice.links.filter((link) => link.source === sender.key);
    const letter = (link) => ROCKERS.some(([name]) => name === link.rocker);
    this._rocker = sender.buttons ? rocker || own.find(letter)?.rocker || "A" : null;
    this._suggest();
    window.scrollTo(0, 0);
    this._page._render();
  }

  /** Begin with the function this rocker has now. */
  _suggest() {
    this._changed = new Map();
    const { key, buttons } = this._sender;
    const link = this._choice.links.find((entry) => entry.source === key && (!buttons || entry.rocker === this._rocker));
    const known = link && (!buttons || FUNCTIONS.some(([, role]) => same(role ? [role] : [], link.roles)));
    this._roles = known ? [...link.roles] : !buttons && this._sender.kind === "motion" ? ["smartMotionSensor"] : [];
  }

  /** Go on with an address from a label; the gateway need not know it. */
  _typed() {
    const { t } = this._kit;
    const address = this._address.value.replace(/[\s:-]/g, "").toUpperCase();
    if (!/^[0-9A-F]{8}$/.test(address)) {
      this._page._fail(new Error(t("An address has eight characters, 0 to 9 and A to F.")));
      window.scrollTo(0, 0);
      return;
    }
    this._page._message = null;
    this._choose(this._choice.senders.find((sender) => sender.id.toUpperCase() === address)
      || { key: null, address, id: address, name: "", area: "", kind: "button", eeps: WALL_SWITCHES, buttons: true, four: true });
  }

  // -- find by pressing ---------------------------------------------------------

  _stopHunt() {
    if (!this._hunt) return;
    this._hunt.listening = false;
    this._hunt.stop?.();
    this._hunt.stop = null;
  }

  /** Listen to what the gateway hears; nothing is sent to it. */
  async _startHunt() {
    this.close();
    const hunt = { listening: true, press: null, failed: false, stop: null };
    this._hunt = hunt;
    this._page._render();
    try {
      const stop = await this._page._hass.connection.subscribeMessage((message) => this._heard(hunt, message),
        { type: FIND, entry_id: this._entry }, { resubscribe: false });
      hunt.stop = () => Promise.resolve(stop()).catch(() => {});
      if (!hunt.listening) this._end(hunt);
    } catch {
      hunt.failed = hunt.listening;
      hunt.listening = false;
      this._page._render();
    }
  }

  _end(hunt) {
    hunt.listening = false;
    hunt.stop?.();
    hunt.stop = null;
  }

  _heard(hunt, message) {
    if (hunt !== this._hunt || !hunt.listening || message.event === "start") return;
    if (message.event === "press") hunt.press = message;
    this._end(hunt);
    this._page._render();
  }

  /** What may have been pressed: the device itself, or a button linked to it. */
  _candidates({ device, rocker }) {
    const { senders, links } = this._choice;
    const letter = ROCKERS.some(([name]) => name === rocker) ? rocker : null;
    const own = senders.find((sender) => sender.key === device.key);
    const found = own ? [[own, letter]] : [];
    for (const link of links.filter((entry) => entry.target === device.key)) {
      const sender = senders.find((entry) => entry.key === link.source);
      const known = ROCKERS.some(([name]) => name === link.rocker) ? link.rocker : null;
      if (sender?.buttons && !found.some(([other, name]) => other === sender && name === known)) found.push([sender, known]);
    }
    return found;
  }

  _finder() {
    const { el, t } = this._kit;
    const page = this._page;
    const hunt = this._hunt;
    const start = page._button(t("Find it by pressing"), () => this._startHunt(), { name: "mdi:gesture-tap-button", disabled: page._busy });
    if (!hunt) return el("div", {}, start);
    if (hunt.listening) {
      return el("div", { className: "stack" }, page._note("info", t("Now press the wall switch. It works as usual: whatever it controls will switch.")),
        el("div", {}, page._button(t("Stop searching"), () => { this.close(); page._render(); }, { name: "mdi:stop" })));
    }
    if (!hunt.press) {
      return el("div", { className: "stack" }, page._note("warn", t(hunt.failed ? "The search could not be started."
        : "Nothing was heard. Choose it from the list or type its address.")), el("div", {}, start));
    }
    const found = this._candidates(hunt.press);
    const name = this._name(hunt.press.device);
    if (!found.length) return el("div", { className: "stack" }, page._note("warn", t("Heard: {name}. It cannot be linked here.", { name })), el("div", {}, start));
    return el("div", { className: "stack" },
      page._note("good", el("p", {}, t("Heard: {name}. Which one did you press?", { name })),
        el("p", { className: "muted" }, t("The gateway often only hears the actuator that reacts, so its linked buttons are listed too."))),
      el("div", { className: "row" }, ...found.map(([sender, rocker]) =>
        page._button([this._name(sender), rocker && this._rockerName(rocker)].filter(Boolean).join(", "), () => this._choose(sender, rocker)))),
      el("div", {}, start));
  }

  // -- rendering ------------------------------------------------------------------

  render() {
    const { el, t } = this._kit;
    const page = this._page;
    this._rows = null;
    this._foot = null;
    const job = this._job;
    // The next step begins at the top, not where the last button was.
    const step = `${job?.id} ${job?.state}`;
    if (this._step !== undefined && this._step !== step) window.scrollTo(0, 0);
    this._step = step;
    if (job) return [this._jobCard(job)];
    const loaded = page._loaded;
    if (!loaded.length) return [page._note("warn", t("No gateway is connected right now."))];
    if (!loaded.some((gateway) => gateway.entry_id === this._entry)) {
      this._leave();
      this._entry = loaded[0].entry_id;
    }
    if (!this._failed) this._load();
    const busy = page._busy && page._note("info", t("Another job is running right now."));
    if (!this._choice) {
      return [busy, this._gateways(), this._failed
        ? el("div", {}, page._button(t("Refresh"), () => { this.refresh(); page._render(); }, { name: "mdi:refresh" }))
        : el("p", { className: "muted" }, t("Loading the devices …"))];
    }
    // The chosen one may have got another name or be gone since.
    if (this._sender?.key) this._sender = this._choice.senders.find((sender) => sender.key === this._sender.key) || null;
    return [busy, ...(this._sender ? this._selection() : this._senders())];
  }

  _steps(now) {
    const { t } = this._kit;
    return this._page._steps([t("Button or sensor"), t("Select"), t("Check"), t("Write")], now);
  }

  _gateways() {
    return this._page._gatewaySelect(this._entry, (value) => {
      this._leave();
      this._entry = value;
      this._page._render();
    });
  }

  _senders() {
    const { el, t, badge, count } = this._kit;
    const page = this._page;
    const linked = new Map();
    for (const { source, target } of this._choice.links) linked.set(source, (linked.get(source) || new Set()).add(target));
    // Wall switches first, then sensors, then the buttons of the actuators.
    const outputs = new Set(this._choice.outputs.map((output) => output.key));
    const place = (sender) => (outputs.has(sender.key) ? 2 : sender.buttons ? 0 : 1);
    const senders = [...this._choice.senders].sort((a, b) => place(a) - place(b) || this._name(a).localeCompare(this._name(b)));
    this._rows = senders.map((sender) => {
      const targets = linked.get(sender.key)?.size;
      const kind = place(sender) === 2 ? "Buttons on the device itself" : SENDER_KINDS[sender.kind] || "Sensor";
      const text = [t(kind), sender.area, sender.state === "deleted" && t("deleted at the gateway"),
        targets ? t("linked to {devices}", { devices: count(targets, "device", "devices") }) : t("not linked yet")].filter(Boolean).join(" · ");
      const open = el("button", { className: "open", type: "button", disabled: page._busy, onclick: () => this._choose(sender) },
        badge(place(sender) === 2 ? "mdi:light-switch" : SENDER_ICONS[sender.kind] || "mdi:radar", "", true),
        el("span", { className: "tight" }, el("span", {}, this._name(sender)), el("span", { className: "muted" }, text)));
      open.setAttribute("aria-label", t("Link {name}", { name: this._name(sender) }));
      const row = el("div", { className: "item" }, open);
      row.dataset.key = `sender-${sender.key}`;
      row.dataset.text = `${this._name(sender)} ${sender.id} ${sender.area || ""}`.toLowerCase();
      return row;
    });
    const typed = page._fold("link-address", t("Not in the list? Type its address"), el("div", { className: "stack" },
      el("p", { className: "muted" }, t("The address is on the back of the wall switch, eight characters, 0 to 9 and A to F.")),
      el("div", { className: "row" }, el("div", { className: "field" }, this._address),
        page._button(t("Use this address"), () => this._typed(), { disabled: page._busy }))));
    return [el("section", { className: "card stack" }, el("h2", {}, t("Which button or sensor?")), this._steps(0), this._gateways(),
      el("p", {}, t("A direct link also works when Home Assistant or the gateway is off.")),
      this._finder(),
      !this._rows.length && page._note("info", t("No button or sensor is known yet. Type the address of a wall switch below.")),
      this._rows.length > SEARCH_FROM && this._search,
      el("div", { className: "list" }, ...this._rows), typed)];
  }

  _rockerName(rocker) {
    const { t } = this._kit;
    return rocker === "all" ? t("All rockers") : t("Rocker {letter}", { letter: rocker });
  }

  _chip(text, on, onclick) {
    const { el } = this._kit;
    const chip = el("button", { className: "chip", type: "button", disabled: this._page._busy, onclick },
      el("ha-icon", { icon: on ? "mdi:check" : "mdi:circle-small" }), text);
    chip.setAttribute("aria-pressed", String(on));
    return chip;
  }

  /** One rocker and one function, or what a sensor decides on. */
  _function() {
    const { el, t } = this._kit;
    const page = this._page;
    const { buttons, four, kind } = this._sender;
    const again = (change) => () => { change(); page._render(); };
    if (!buttons) {
      if (kind !== "motion") return [];
      const role = (name, title, text) => page._switch(t(title), t(text), this._roles.includes(name), (on) => {
        this._roles = this._roles.filter((other) => other !== name).concat(on ? [name] : []);
        this._changed = new Map();
        page._render();
      }, page._busy);
      return [el("section", { className: "card stack" }, el("h2", {}, t("What should it do?")),
        role("smartMotionSensor", "On at motion", "The devices you tick switch on when this detector reports motion. Each device decides itself when it switches off again."),
        role("illuminationThreshold", "Only when dark", "The devices only switch on when this sensor reports that it is dark enough. A device takes that from one sensor only; how dark is in the settings of the device."))];
    }
    const used = new Set(this._choice.links.filter((link) => link.source === this._sender.key).map((link) => link.rocker));
    const rockers = ROCKERS.filter(([name]) => four || !["C", "D"].includes(name) || used.has(name));
    // Only what a device here can do.
    const kinds = new Set(this._choice.outputs.map((output) => output.kind));
    const functions = FUNCTIONS.filter(([, , only]) => !only || only.some((entry) => kinds.has(entry)));
    const chosen = functions.find(([, role]) => same(role ? [role] : [], this._roles)) || functions[0];
    return [el("section", { className: "card stack" },
      el("h2", {}, t("Which rocker?")),
      el("div", { className: "row" }, ...rockers.map(([name]) => this._chip(this._rockerName(name), name === this._rocker,
        again(() => { this._rocker = name; this._suggest(); })))),
      el("p", { className: "muted" }, t("A double switch has the rockers A and B, a single one only one of them. If it controls something already, “Find it by pressing” shows which.")),
      el("h2", {}, t("What should it do?")),
      el("div", { className: "row" }, ...functions.map((entry) => this._chip(t(entry[0]), entry === chosen,
        again(() => { this._roles = entry[1] ? [entry[1]] : []; this._changed = new Map(); })))),
      el("p", { className: "muted" }, t(chosen[3])))];
  }

  _selection() {
    const { el, t, count } = this._kit;
    const page = this._page;
    const state = (output) => {
      const link = this._linkOf(output);
      return { link, linked: Boolean(link && same(link.roles, this._roles)) };
    };
    const outputs = this._choice.outputs.filter((output) => this._fits(output) || state(output).linked)
      .sort((a, b) => this._outputName(a).localeCompare(this._outputName(b)));
    const id = (output) => `${output.key} ${output.channel}`;
    const on = (output) => this._changed.get(id(output)) ?? state(output).linked;
    const set = (output, value) => {
      if (value === state(output).linked) this._changed.delete(id(output));
      else this._changed.set(id(output), value);
    };
    const texts = outputs.map(() => el("span", { className: "muted" }));
    const describe = (output, index) => {
      const { link, linked } = state(output);
      const checked = on(output);
      texts[index].textContent = [output.area,
        !output.writable ? t("cannot be changed") : checked && !linked ? t("will be linked") : linked && !checked ? t("will be removed") : linked && t("linked now"),
        link && !linked && t("now: {function}", { function: this._functionName(link.roles) }),
        this._sender.buttons && this._rocker !== "all" && this._linkOf(output, "all") && t("reacts to all rockers"),
        output.excluded && t("left out when selecting all")].filter(Boolean).join(" · ");
    };
    const marks = outputs.map((output, index) => el("input", { type: "checkbox", checked: on(output),
      disabled: page._busy || !output.writable, onchange: () => { set(output, marks[index].checked); this.filter(); } }));
    this._rows = outputs.map((output, index) => {
      const name = this._outputName(output);
      marks[index].setAttribute("aria-label", t("Link {name}", { name }));
      const row = el("div", {}, el("label", { className: `device${output.writable ? "" : " missing"}` }, marks[index],
        el("span", { className: "tight" }, el("span", {}, name), texts[index])));
      row.dataset.key = `output-${id(output)}`;
      row.dataset.text = `${name} ${output.id} ${output.area || ""}`.toLowerCase();
      return row;
    });
    // Only what the search shows: nothing is chosen unseen, a siren never.
    const shown = () => outputs.filter((output, index) => !this._rows[index].hidden && output.writable && !output.excluded);
    const all = page._button("", () => {
      const every = shown().every(on);
      for (const output of shown()) set(output, !every);
      // Without rendering, which would lose the focus: the button has another text now.
      outputs.forEach((output, index) => { marks[index].checked = on(output); });
      this.filter();
    }, { plain: true, disabled: page._busy });
    const text = el("span", {});
    const chosen = (value) => outputs.filter((output) => this._changed.get(id(output)) === value);
    const check = page._button(t("Check"), () => this._check(chosen(true), chosen(false)), { primary: true, name: "mdi:magnify" });
    this._foot = () => {
      outputs.forEach(describe);
      all.textContent = t(shown().length && shown().every(on) ? "Select none" : "Select all");
      all.disabled = page._busy || !shown().length;
      const [more, less] = [chosen(true).length, chosen(false).length];
      text.textContent = [more && t("{number} new", { number: more }), less && t("{number} to remove", { number: less })]
        .filter(Boolean).join(", ") || t("Nothing changed yet");
      check.disabled = page._busy || !(more + less);
    };
    const { area, kind } = this._sender;
    return [
      el("section", { className: "card stack" },
        el("div", { className: "head", style: "flex-wrap: wrap" },
          el("div", { className: "tight", style: "flex: 1 1 200px" }, el("h2", {}, this._name(this._sender)),
            el("p", { className: "muted" }, [t(SENDER_KINDS[kind] || (this._sender.buttons ? "Buttons on the device itself" : "Sensor")), area].filter(Boolean).join(" · "))),
          page._button(t("Another button or sensor"), () => { this._leave(); page._render(); }, { plain: true, disabled: page._busy })),
        this._steps(1)),
      ...this._function(),
      el("section", { className: "card stack" },
        el("div", { className: "row" }, el("h2", { style: "flex: 1" }, t("Which devices?")), outputs.length > 0 && all),
        outputs.length ? el("p", { className: "muted" }, t("Ticked devices are linked. Untick one to remove its link."))
          : page._note("info", t("No device here can be linked to it with this function.")),
        outputs.length > SEARCH_FROM && this._search,
        el("div", { className: "list" }, ...this._rows)),
      outputs.length > 0 && el("div", { className: "foot" }, text, check),
    ];
  }

  /** The state before writing is encrypted, so a password has to be set first. */
  _withKey(action) {
    const info = this._page._info;
    if (info.key && !info.key.unreadable) return this._run(action);
    return this._page._passwordDialog(info.key ? "reset" : "set", () => this._run(action));
  }

  _check(add, remove) {
    const target = (output) => ({ device: output.key, channel: output.channel === null ? null : output.channel - 1 });
    const { key, address, buttons } = this._sender;
    return this._withKey(() => this._page._ws("link_check", {
      entry_id: this._entry, ...(key === null ? { address } : { sender: key }),
      rocker: buttons ? ROCKERS.find(([name]) => name === this._rocker)[1] : null,
      roles: this._roles, add: add.map(target), remove: remove.map(target),
    }));
  }

  // -- jobs -------------------------------------------------------------------------

  _jobCard(job) {
    const { el, t, title } = this._kit;
    const page = this._page;
    const check = job.kind === "link_check";
    const parts = page._jobState(job) || [!check && page._writtenHead(job),
      ...page._gatewayResult(job, false, t("Is linked this way already."), t("What is open could not be reached by radio. Check it again later.")),
      page._undoHint(job), page._log(job)];
    if (job.state !== "running") {
      const changes = check && job.state === "done" && job.result.devices.some((device) => device.changes.length);
      const gateway = page._info.gateways.find((entry) => entry.entry_id === job.result?.entry_id);
      if (changes) {
        parts.unshift(el("p", {}, t("Nothing is written yet. Look at the links below, then press “Write”.")));
        if (gateway && !gateway.writes_allowed) {
          parts.push(page._note("warn", t("Turn on write access first: Settings > Devices & services > {title} > Configure > Write access to device settings.", { title })));
        }
      }
      const blocked = page._busy || !gateway?.loaded || !gateway.writes_allowed;
      const back = !check ? "Link more" : this._sender ? "Change selection" : "Close";
      parts.push(el("div", { className: "row" },
        changes && page._button(t("Write"), () => this._write(job, gateway), { primary: true, disabled: blocked, name: "mdi:upload-network" }),
        page._button(t(back), () => {
          // The links are others now.
          if (check) this.refresh();
          else this._leave();
          page._closedJob = job.id;
          page._render();
        }, { plain: changes })));
    }
    const heading = this._sender ? [this._name(this._sender), this._rocker && this._rockerName(this._rocker)].filter(Boolean).join(", ") : t("Link wall switches");
    return el("section", { className: "card stack" }, el("h2", {}, heading), this._steps(check ? 2 : 3), ...parts);
  }

  _write(job, gateway) {
    const { t } = this._kit;
    this._page._confirm(t("Write these links now?"), [
      t("To: {gateway}", { gateway: gateway.title }),
      job.result.devices.filter((device) => device.changes.length).map((device) => device.name).join(", "),
      t("The present links of all these devices are saved first, so you can undo this."),
      t("From then on the buttons work directly, also without Home Assistant."),
    ], t("Write"), () => this._run(() => this._page._ws("gateway_restore", { check_id: job.id })));
  }

  /** Apply the search and the number of chosen devices without rendering. */
  filter() {
    if (!this._rows) return;
    const text = this._search.value.trim().toLowerCase();
    for (const row of this._rows) row.hidden = this._rows.length > SEARCH_FROM && !row.dataset.text.includes(text);
    this._foot?.();
  }
}
