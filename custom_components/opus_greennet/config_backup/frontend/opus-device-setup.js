/**
 * Set up a new actuator step by step, as its own view of the backup page.
 *
 * Only learning in has to come first. Every other step can be left for later;
 * Home Assistant keeps what is still open. The page loads this file when the
 * view is opened and hands over its building blocks. Everything from the
 * gateway is set as text, never as HTML.
 */

/** German texts; the English ones are in the code. */
export const GERMAN = {
  "Learn in": "Anlernen",
  "Name and room": "Name und Raum",
  "Reception": "Empfang",
  "Overview": "Übersicht",
  "Switching actuator for a lamp or socket": "Schaltaktor für Lampe oder Steckdose",
  "Dimmer": "Dimmer",
  "Blind": "Jalousie",
  "Heating": "Heizung",
  "Sensor or button": "Sensor oder Taster",
  "ID {id}": "ID {id}",
  "The devices could not be loaded.": "Die Geräte ließen sich nicht laden.",
  "Learn in a new device": "Neues Gerät anlernen",
  "Start learn mode, then press the learn button on the actuator. What the gateway finds is listed here. Nothing is taken over until you choose it.":
    "Starte den Lernmodus und drücke dann die Lerntaste am Gerät. Was das Gateway findet, steht hier in der Liste. Übernommen wird erst etwas, wenn du es auswählst.",
  "Learn mode ends by itself after three minutes, also if you close this page.":
    "Der Lernmodus endet nach drei Minuten von selbst, auch wenn du diese Seite schließt.",
  "Start learn mode": "Lernmodus starten",
  "Start again": "Neu starten",
  "End learn mode": "Lernmodus beenden",
  "Learn mode is on, {time} left": "Lernmodus läuft, noch {time}",
  "Press the learn button on the actuator now.": "Drücke jetzt die Lerntaste am Gerät.",
  "This gateway has no learn mode that can be started from here. Learn the device in at the gateway or with the OPUS ConfigTool, then choose it below.":
    "Bei diesem Gateway lässt sich der Lernmodus nicht von hier starten. Lerne das Gerät am Gateway oder mit dem OPUS ConfigTool an und wähle es dann unten aus.",
  "New devices": "Neue Geräte",
  "What you do not choose stays on the list of the gateway. It does nothing there.":
    "Was du nicht auswählst, bleibt in der Liste des Gateways stehen. Es macht dort nichts.",
  "found: {time}": "gefunden: {time}",
  "Only choose a device that is yours. Compare the ID with the label on it. A device of your neighbours stays out if you do not choose it.":
    "Wähle nur ein Gerät, das dir gehört. Vergleiche die ID mit dem Aufdruck. Ein Gerät vom Nachbarn bleibt draußen, wenn du es nicht auswählst.",
  "Nothing found yet.": "Noch nichts gefunden.",
  "The gateway has already taken over this device by itself.": "Dieses Gerät hat das Gateway schon von selbst übernommen.",
  "If it is not yours, delete it: open the device in Home Assistant, choose “Delete” and confirm it under Repairs for the gateway as well.":
    "Gehört es dir nicht, dann lösche es: Öffne das Gerät in Home Assistant, wähle „Löschen“ und bestätige es unter Reparaturen auch für das Gateway.",
  "The gateway has not recognised this device yet. Wait a moment or press the learn button again.":
    "Das Gateway hat dieses Gerät noch nicht erkannt. Warte einen Moment oder drücke die Lerntaste noch einmal.",
  "Choose {name}": "{name} auswählen",
  "Already on the gateway": "Schon am Gateway",
  "Learned in with the ConfigTool or earlier? Then choose the actuator here and go on with the next step.":
    "Mit dem ConfigTool oder schon früher angelernt? Dann wähle das Gerät hier aus und mach mit dem nächsten Schritt weiter.",
  "Not finished yet": "Noch nicht fertig",
  "Still to do: {steps}": "Noch zu tun: {steps}",
  "Everything is done, you can finish.": "Alles ist erledigt, du kannst abschließen.",
  "The gateway does not have this device any more.": "Das Gateway hat dieses Gerät nicht mehr.",
  "Go on": "Weitermachen",
  "Go on with {name}": "Mit {name} weitermachen",
  "Do not remind me of {name}": "Nicht mehr an {name} erinnern",
  "Name": "Name",
  "for example “Socket kitchen”": "zum Beispiel „Steckdose Küche“",
  "Name on the gateway": "Name am Gateway",
  "Letters without accents, digits, “-” and “_”. Each name only once.":
    "Buchstaben ohne Umlaute, Ziffern, „-“ und „_“. Jeder Name nur einmal.",
  "Another device already has this name.": "So heißt schon ein anderes Gerät.",
  "Room": "Raum",
  "No room": "Kein Raum",
  "New room …": "Neuer Raum …",
  "Name of the new room": "Name des neuen Raums",
  "The room is set in Home Assistant. At the gateway you set it yourself if you need it there.":
    "Der Raum wird in Home Assistant gesetzt. Am Gateway trägst du ihn selbst ein, falls du ihn dort brauchst.",
  "Take over": "Übernehmen",
  "Take over, name later": "Übernehmen, Name später",
  "Not my device": "Nicht mein Gerät",
  "Taking over ends learn mode.": "Mit dem Übernehmen endet der Lernmodus.",
  "The gateway has not taken over this device completely yet. That can take about a minute, this page goes on by itself.":
    "Das Gateway hat dieses Gerät noch nicht ganz übernommen. Das kann etwa eine Minute dauern, die Seite macht dann von selbst weiter.",
  "Take over again": "Noch einmal übernehmen",
  "Save name": "Name speichern",
  "Give the device a name.": "Gib dem Gerät einen Namen.",
  "Give the new room a name.": "Gib dem neuen Raum einen Namen.",
  "Skip for now": "Erst mal überspringen",
  "Next": "Weiter",
  "This device has no settings that can be written here.": "Dieses Gerät hat keine Einstellungen, die sich hier schreiben lassen.",
  "The gateway is still reading in this device. That takes about a minute, this page goes on by itself.":
    "Das Gateway liest dieses Gerät noch ein. Das dauert etwa eine Minute, die Seite macht dann von selbst weiter.",
  "Where should the settings come from?": "Woher sollen die Einstellungen kommen?",
  "Template “{name}”": "Vorlage „{name}“",
  "The same as another actuator": "Wie bei einem anderen Gerät",
  "Set the values myself": "Werte selbst einstellen",
  "The page reads the settings of this device by radio first.": "Dafür liest die Seite zuerst die Einstellungen dieses Geräts per Funk.",
  "The page reads the settings of that actuator by radio first.": "Dafür liest die Seite zuerst die Einstellungen jenes Geräts per Funk.",
  "Select what this device is to get. The check only compares, nothing is written yet.":
    "Wähle aus, was dieses Gerät bekommen soll. Prüfen vergleicht nur, geschrieben wird noch nichts.",
  "Change what you need. The check only compares, nothing is written yet.":
    "Ändere, was du brauchst. Prüfen vergleicht nur, geschrieben wird noch nichts.",
  "Reading the settings by radio …": "Einstellungen werden per Funk gelesen …",
  "You have not changed anything.": "Du hast nichts geändert.",
  "Other settings": "Andere Einstellungen",
  "Not all settings have arrived yet.": "Es sind noch nicht alle Einstellungen angekommen.",
  "Write to this device now?": "Jetzt auf dieses Gerät schreiben?",
  "The present state is saved first, so you can undo this.": "Zuerst wird der jetzige Stand gesichert, damit du es rückgängig machen kannst.",
  "The page asks the actuator for its state three times and looks how well the gateway hears the answers. Nothing is switched.":
    "Die Seite fragt das Gerät dreimal nach seinem Zustand und schaut, wie gut das Gateway die Antworten hört. Geschaltet wird nichts.",
  "The page looks how well the gateway heard this device last.": "Die Seite schaut, wie gut das Gateway dieses Gerät zuletzt gehört hat.",
  "Check reception": "Empfang prüfen",
  "Checking reception …": "Empfang wird geprüft …",
  "Good reception": "Guter Empfang",
  "The gateway hears this device well.": "Das Gateway hört dieses Gerät gut.",
  "Good enough": "Reicht aus",
  "The gateway hears this device clearly, but there is not much in reserve.":
    "Das Gateway hört dieses Gerät deutlich, viel Luft ist aber nicht.",
  "Tip: check once more when everything is in its final place. A closed cabinet or a metal box can make the difference.":
    "Tipp: Prüfe noch einmal, wenn alles an seinem endgültigen Platz ist. Ein geschlossener Schrank oder eine Metalldose kann schon den Unterschied machen.",
  "Weak reception": "Schwacher Empfang",
  "The gateway hears this device only faintly. Mostly that is enough for switching, but now and then a command can get lost, and reading or writing settings fails more often.":
    "Das Gateway hört dieses Gerät nur leise. Zum Schalten reicht das meistens, aber ab und zu kann ein Befehl verloren gehen, und Einstellungen lassen sich öfter nicht lesen oder schreiben.",
  "Tip: an actuator about halfway to the gateway can pass the radio on. Open it in Home Assistant and set “Repeater mode” to “Level 1”. One is often enough. Metal and concrete in between make it worse, a gateway placed more openly makes it better.":
    "Tipp: Ein fest angeschlossenes Gerät auf etwa halbem Weg zum Gateway kann den Funk weitergeben. Öffne es in Home Assistant und stelle „Repeater-Modus“ auf „Level 1“. Oft reicht eines. Metall und Beton dazwischen machen es schlechter, ein freier aufgestelltes Gateway macht es besser.",
  "No answer": "Keine Antwort",
  "The gateway did not hear this device.": "Das Gateway hat dieses Gerät nicht gehört.",
  "Tip: does it have power? Right after learning in, wait a minute and check again. If it stays silent, it is too far away: an actuator about halfway can pass the radio on if you set “Repeater mode” to “Level 1” there.":
    "Tipp: Hat es Strom? Warte direkt nach dem Anlernen eine Minute und prüfe noch einmal. Bleibt es stumm, ist es zu weit weg: Ein fest angeschlossenes Gerät auf etwa halbem Weg kann den Funk weitergeben, wenn du dort „Repeater-Modus“ auf „Level 1“ stellst.",
  "Strength unknown": "Stärke unbekannt",
  "The gateway does not say how well it hears this device.": "Das Gateway sagt nicht, wie gut es dieses Gerät hört.",
  "{answered} of {asked} answers": "{answered} von {asked} Antworten",
  "{dbm} dBm (closer to 0 is better)": "{dbm} dBm (näher an 0 ist besser)",
  "A new gateway backup holds the device with its name, settings and buttons.":
    "Eine neue Gateway-Sicherung enthält das Gerät mit Name, Einstellungen und Tastern.",
  "Queries all actuators by radio, also the new one. Takes a few minutes. Without it the backup holds what the gateway knew last.":
    "Fragt alle Geräte per Funk ab, auch das neue. Dauert ein paar Minuten. Ohne das enthält die Sicherung, was das Gateway zuletzt wusste.",
  "Name and room in Home Assistant are in the Home Assistant backup. You make that one on the start page.":
    "Name und Raum aus Home Assistant stehen in der Home-Assistant-Sicherung. Die machst du auf der Startseite.",
  "All set up": "Fertig eingerichtet",
  "What is left to do stays here until you do it or finish.": "Was noch zu tun ist, bleibt hier stehen, bis du es nachholst oder abschließt.",
  "done": "erledigt",
  "open": "offen",
  "Do now": "Jetzt machen",
  "Do now: {step}": "Jetzt machen: {step}",
  "Finish": "Abschließen",
  "Later": "Später",
  "Finish although something is open?": "Abschließen, obwohl etwas offen ist?",
  "The page then no longer reminds you of: {steps}.": "Die Seite erinnert dich dann nicht mehr an: {steps}.",
};

const POLL_MS = 3000;
const STEPS = ["name", "settings", "reception", "backup"];
const TITLES = { name: "Name and room", settings: "Settings", reception: "Reception", backup: "Backup" };
const KINDS = { switch: "Switching actuator for a lamp or socket", light: "Dimmer", cover: "Blind", climate: "Heating" };
const NEW_ROOM = "new";
const NAME = /^[A-Za-z0-9_-]{1,60}$/;

const RATINGS = {
  good: ["good", "mdi:wifi-strength-4", "Good reception", "The gateway hears this device well."],
  fair: ["good", "mdi:wifi-strength-3", "Good enough", "The gateway hears this device clearly, but there is not much in reserve.",
    "Tip: check once more when everything is in its final place. A closed cabinet or a metal box can make the difference."],
  weak: ["warn", "mdi:wifi-strength-1-alert", "Weak reception",
    "The gateway hears this device only faintly. Mostly that is enough for switching, but now and then a command can get lost, and reading or writing settings fails more often.",
    "Tip: an actuator about halfway to the gateway can pass the radio on. Open it in Home Assistant and set “Repeater mode” to “Level 1”. One is often enough. Metal and concrete in between make it worse, a gateway placed more openly makes it better."],
  none: ["bad", "mdi:wifi-strength-off-outline", "No answer", "The gateway did not hear this device.",
    "Tip: does it have power? Right after learning in, wait a minute and check again. If it stays silent, it is too far away: an actuator about halfway can pass the radio on if you set “Repeater mode” to “Level 1” there."],
  unknown: ["", "mdi:wifi-strength-outline", "Strength unknown", "The gateway does not say how well it hears this device."],
};

/** A name as the gateway takes it, like "Steckdose-Kueche". */
export function gatewayName(name) {
  const letters = { "\u00e4": "ae", "\u00f6": "oe", "\u00fc": "ue", "\u00c4": "Ae", "\u00d6": "Oe", "\u00dc": "Ue", "\u00df": "ss" };
  return name.replace(/[\u00e4\u00f6\u00fc\u00c4\u00d6\u00dc\u00df]/g, (letter) => letters[letter])
    .normalize("NFD").replace(/[\u0300-\u036f]/g, "")
    .replace(/[^A-Za-z0-9_-]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 60);
}

export class DeviceSetupView {
  /** ``kit`` holds the building blocks of the page: el, t, count, badge, title, when and settingEditor. */
  constructor(page, kit) {
    this._page = page;
    this._kit = kit;
    const { el, t } = kit;
    this._search = el("input", { type: "search", placeholder: t("Search for a device or room"), oninput: () => this.filter() });
    this._search.setAttribute("aria-label", t("Search for a device or room"));
    this._entry = null;
    this.open();
  }

  /** Begin with the list, or with the device a job was started for. */
  open() {
    this._state = null;
    this._failed = false;
    this._note = null;
    this._leave();
    const job = this._page._job;
    if (job?.setup && job.id !== this._page._closedJob) {
      [this._entry, this._device] = job.setup;
      this._step = job.kind === "gateway_create" ? "backup" : "settings";
    }
    this._load();
  }

  /** A job has ended: what it did is in the state. */
  refresh() {
    if (this._shown) this._load();
  }

  _leave() {
    this._device = null;
    this._step = null;
    this._form = null;
    this._source = null;
    this._read = null;
    this._own = null;
    this._waiting = null;
    this._search.value = "";
  }

  get _shown() {
    return this._page.isConnected && this._page._selected === "setup";
  }

  /** Ask again while something can change by itself. */
  _watch() {
    clearTimeout(this._timer);
    if (!this._shown || !this._state) return;
    const device = this._current;
    if (this._state.learning === null && !this._state.found.some((entry) => !entry.eep)
      && !device?.waiting && !(device?.actuator && !device.readable)) return;
    this._timer = setTimeout(() => this._load(), POLL_MS);
  }

  async _load() {
    clearTimeout(this._timer);
    if (!this._page._info) return;
    const loaded = this._page._loaded;
    if (!loaded.length) {
      // Home Assistant is starting: go on here once the gateway is back.
      if (this._shown) this._timer = setTimeout(() => this._load(), POLL_MS);
      return;
    }
    if (!loaded.some((gateway) => gateway.entry_id === this._entry)) {
      this._entry = loaded[0].entry_id;
      this._state = null;
      this._leave();
    }
    const entry = this._entry;
    if (!entry) return;
    const request = this._request = {};
    let state = null;
    try {
      state = await this._page._ws("setup_state", { entry_id: entry });
    } catch (err) {
      window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
      if (this._request !== request || !this._shown) return;
      this._failed = !this._state;
      this._page._fail(err);
      this._complaint = this._page._message;
      this._watch();
      return;
    }
    if (this._request !== request) return;
    this._until = state.learning === null ? null : Date.now() + state.learning * 1000;
    const still = ({ learning, ...rest }) => JSON.stringify([learning === null, rest]);
    // The gateway answers again: the reason why it did not is out of date.
    const again = Boolean(this._complaint) && this._page._message === this._complaint;
    if (again) this._page._message = null;
    this._complaint = null;
    const news = !this._state || this._failed || again || still(this._state) !== still(state);
    this._state = state;
    // Finished here or on another page: only its name can still be given.
    if (this._device && this._step !== "name" && !state.setups.some((device) => device.id === this._device)) this._leave();
    this._failed = false;
    // Rendering would close a list that is open right now.
    if (news && this._shown) this._page._render();
    this._watch();
  }

  /** Run an action, then show what it changed; the reason of a refusal is at the top. */
  async _run(action) {
    if (this._acting) return;
    this._acting = true;
    this._note = null;
    this._page._render();
    await this._page._run(action);
    this._acting = false;
    if (this._page._message) window.scrollTo(0, 0);
    await this._load();
    this._page._render();
  }

  _ws(command, data = {}) {
    return this._page._ws(command, { entry_id: this._entry, ...data });
  }

  get _busy() {
    return this._page._busy || Boolean(this._acting);
  }

  /** The device in work: one that is being set up, or one that was chosen just now. */
  get _current() {
    if (!this._device || !this._state) return null;
    const { setups, found, others } = this._state;
    const device = [...setups, ...found, ...others].find((entry) => entry.id === this._device);
    return device ? { done: [], ...device } : null;
  }

  /** The job of this device that is still to be shown. */
  _job(...kinds) {
    const job = this._page._job;
    return job?.setup && job.id !== this._page._closedJob && kinds.includes(job.kind)
      && job.setup[0] === this._entry && job.setup[1] === this._device ? job : null;
  }

  _goTo(step) {
    this._step = step;
    this._source = null;
    this._read = null;
    this._own = null;
    const job = this._page._job;
    if (job?.setup && job.state !== "running") this._page._closedJob = job.id;
    window.scrollTo(0, 0);
    this._page._render();
    this._watch();
  }

  _next() {
    const index = STEPS.indexOf(this._step);
    this._goTo(STEPS[index + 1] || "end");
  }

  _kind(device) {
    const { t } = this._kit;
    return t(KINDS[device.kind] || (device.actuator ? "Switching actuator for a lamp or socket" : "Sensor or button"));
  }

  /** The ID, unless it is the name already. */
  _id(device) {
    return device.name !== device.id && this._kit.t("ID {id}", { id: device.id });
  }

  _open(device) {
    return STEPS.filter((step) => !device.done.includes(step) && (step !== "settings" || device.actuator || device.missing));
  }

  _titles(steps) {
    return steps.map((step) => this._kit.t(TITLES[step])).join(", ");
  }

  // -- rendering ------------------------------------------------------------

  render() {
    const { el, t } = this._kit;
    const page = this._page;
    this._rows = null;
    clearInterval(this._clock);
    if (!page._loaded.length) return [page._note("warn", t("No gateway is connected right now."))];
    if (!this._state) {
      if (!this._failed && !this._request) this._load();
      return [this._failed ? el("section", { className: "card stack" }, el("p", {}, t("The devices could not be loaded.")),
        el("div", {}, page._button(t("Refresh"), () => { page._message = null; this._failed = false; page._render(); this._load(); }, { name: "mdi:refresh" })))
        : el("p", { className: "muted" }, t("Loading the devices …"))];
    }
    const gateway = page._info.gateways.find((entry) => entry.entry_id === this._entry);
    const access = !gateway?.writes_allowed && page._accessNote();
    const note = this._note && page._note("info", this._note);
    const other = page._busy && !this._job("copy_read", "copy_check", "copy_restore", "gateway_create")
      && page._note("info", t("Another job is running right now."));
    this._writes = Boolean(gateway?.writes_allowed);
    const device = this._current;
    if (!device) {
      this._device = null;
      return [access, note, other, this._setups(), this._learn(), this._others()];
    }
    const now = this._step === "end" ? 5 : STEPS.indexOf(this._step) + 1;
    const body = { name: () => this._nameStep(device), settings: () => this._settingsStep(device),
      reception: () => this._receptionStep(device), backup: () => this._backupStep(device), end: () => this._end(device) }[this._step]();
    return [access, note, other, el("section", { className: "card stack" },
      el("div", { className: "head" }, el("div", { className: "tight" }, el("h2", {}, device.name),
        el("p", { className: "muted" }, [this._kind(device), this._id(device), device.area].filter(Boolean).join(" · "))),
      page._button(t("Overview"), () => { this._leave(); this._goTo(null); this._load(); }, { plain: true })),
      page._steps([t("Learn in"), ...STEPS.map((step) => t(TITLES[step]))], now),
      this._step !== "name" && device.waiting && el("div", { className: "stack" },
        page._note("info", t("The gateway has not taken over this device completely yet. That can take about a minute, this page goes on by itself.")),
        el("div", {}, page._button(t("Take over again"), () => this._goTo("name"), { disabled: this._acting }))),
      ...body.filter(Boolean))];
  }

  _row(device, text, ...actions) {
    const { el, badge } = this._kit;
    const icon = { switch: "mdi:power", light: "mdi:lightbulb", cover: "mdi:window-shutter", climate: "mdi:radiator" }[device.kind] || "mdi:chip";
    const row = el("div", { className: "item", style: "padding: 8px; gap: 12px; flex-wrap: wrap" }, badge(icon, "", true),
      el("div", { className: "tight", style: "flex: 1 1 200px" }, el("span", {}, device.name), ...text.filter(Boolean).map((line) =>
        el("span", { className: "muted" }, line))), ...actions.filter(Boolean));
    row.dataset.key = `setup-${device.id}`;
    row.dataset.text = `${device.name} ${device.gateway_name || ""} ${device.area || ""} ${device.id}`.toLowerCase();
    return row;
  }

  _setups() {
    const { el, t } = this._kit;
    const page = this._page;
    const { setups } = this._state;
    return setups.length > 0 && el("section", { className: "card stack" }, el("h2", {}, t("Not finished yet")),
      el("div", { className: "list" }, ...setups.map((device) => {
        const open = this._open(device);
        const go = page._button(t("Go on"), () => { this._device = device.id; this._goTo(open[0] || "end"); }, { disabled: this._acting });
        go.setAttribute("aria-label", t("Go on with {name}", { name: device.name }));
        return this._row(device, [device.missing ? t("The gateway does not have this device any more.")
          : open.length ? t("Still to do: {steps}", { steps: this._titles(open) }) : t("Everything is done, you can finish.")],
        !device.missing && go,
        page._iconButton("mdi:close", t("Do not remind me of {name}", { name: device.name }), () => this._finish(device), this._acting));
      })));
  }

  _learn() {
    const { el, t } = this._kit;
    const page = this._page;
    const { learning, learn_supported: supported, found } = this._state;
    const on = learning !== null;
    const learn = (active) => this._run(() => this._ws("setup_learn", { active }));
    const clock = el("h3", {});
    const tick = () => {
      const left = Math.max(0, Math.round((this._until - Date.now()) / 1000));
      clock.textContent = t("Learn mode is on, {time} left", { time: `${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")}` });
    };
    if (on) {
      tick();
      this._clock = setInterval(() => (clock.isConnected ? tick() : clearInterval(this._clock)), 1000);
    }
    return el("section", { className: "card stack" }, el("h2", {}, t("Learn in a new device")),
      page._gatewaySelect(this._entry, (value) => {
        this._entry = value;
        this._state = null;
        this._request = null;
        page._render();
      }),
      supported ? el("p", {}, t("Start learn mode, then press the learn button on the actuator. What the gateway finds is listed here. Nothing is taken over until you choose it."))
        : page._note("info", t("This gateway has no learn mode that can be started from here. Learn the device in at the gateway or with the OPUS ConfigTool, then choose it below.")),
      supported && !on && el("p", { className: "muted" }, t("Learn mode ends by itself after three minutes, also if you close this page.")),
      on && el("div", { className: "result" }, page._listens("mdi:access-point"), el("div", { className: "tight" }, clock, el("p", {}, t("Press the learn button on the actuator now.")),
        el("p", { className: "muted" }, t("Learn mode ends by itself after three minutes, also if you close this page."))), el("div", { className: "progress" })),
      supported && el("div", { className: "row" },
        page._button(t(on ? "Start again" : "Start learn mode"), () => learn(true), { primary: !on, disabled: this._acting || !this._writes, name: "mdi:access-point" }),
        on && page._button(t("End learn mode"), () => learn(false), { disabled: this._acting, name: "mdi:stop" })),
      (on || found.length > 0) && el("h3", {}, t("New devices")),
      on && !found.length && el("p", { className: "muted" }, t("Nothing found yet.")),
      found.length > 0 && page._note("info", t("Only choose a device that is yours. Compare the ID with the label on it. A device of your neighbours stays out if you do not choose it.")),
      found.some((device) => device.waiting) && el("p", { className: "muted" }, t("What you do not choose stays on the list of the gateway. It does nothing there.")),
      found.length > 0 && el("div", { className: "list" }, ...found.map((device) => this._choice(device, [
        [this._kind(device), this._id(device), device.manufacturer, device.dbm && `${device.dbm} dBm`,
          // Safari does not read the offset of the gateway without a colon.
          device.first_seen && t("found: {time}", { time: this._kit.when(device.first_seen.replace(/([+-]\d\d)(\d\d)$/, "$1:$2")) })].filter(Boolean).join(" · "),
        !device.eep && t("The gateway has not recognised this device yet. Wait a moment or press the learn button again."),
        !device.waiting && t("The gateway has already taken over this device by itself."),
        !device.waiting && t("If it is not yours, delete it: open the device in Home Assistant, choose “Delete” and confirm it under Repairs for the gateway as well."),
      ], this._acting || !device.eep || (device.waiting && !this._writes)))));
  }

  _choice(device, text, disabled) {
    const { t } = this._kit;
    const button = this._page._button(t("Choose"), () => { this._device = device.id; this._goTo("name"); }, { disabled });
    button.setAttribute("aria-label", t("Choose {name}", { name: `${device.name} ${device.id}` }));
    return this._row(device, text, button);
  }

  /** Actuators that were learned in another way. */
  _others() {
    const { el, t } = this._kit;
    const { others } = this._state;
    if (!others.length) return null;
    this._rows = others.map((device) => this._choice(device,
      [[device.area, this._kind(device), this._id(device)].filter(Boolean).join(" · ")], this._acting));
    return el("section", { className: "card" }, this._page._fold("setup-others", t("Already on the gateway"),
      el("div", { className: "stack" },
        el("p", { className: "muted" }, t("Learned in with the ConfigTool or earlier? Then choose the actuator here and go on with the next step.")),
        others.length > 8 && this._search, el("div", { className: "list" }, ...this._rows))));
  }

  /** Buttons to go on, with one that leaves the step for later. */
  _foot(device, ...buttons) {
    const { el, t } = this._kit;
    const done = device.done?.includes(this._step);
    return el("div", { className: "row" }, ...buttons,
      this._page._button(t(done ? "Next" : "Skip for now"), () => this._next(), { primary: done, plain: !done, disabled: this._acting }));
  }

  // -- name and room ----------------------------------------------------------

  /** The fields are made once, so rendering does not lose what is being typed. */
  _fields(device) {
    const { el, t } = this._kit;
    if (this._form?.id === device.id) return this._form;
    const stranger = device.waiting && !device.started;
    const known = stranger || device.name === device.id ? "" : device.name;
    // The ID stands in where no name was given yet.
    const named = !device.waiting && device.gateway_name && device.gateway_name.toUpperCase() !== device.id ? device.gateway_name : "";
    const form = { id: device.id, own: Boolean(named) };
    const labelled = (text, field, hint) => el("label", { className: "tight" }, el("span", { className: "muted" }, text), field, hint);
    form.name = el("input", { type: "text", value: known, maxLength: 100, autocomplete: "off", placeholder: t("for example “Socket kitchen”"),
      oninput: () => {
        if (!form.own) form.gateway.value = gatewayName(form.name.value);
        form.check();
      } });
    form.gateway = el("input", { type: "text", value: named || gatewayName(known), maxLength: 60, autocomplete: "off",
      spellcheck: false, oninput: () => { form.own = Boolean(form.gateway.value); form.check(); } });
    form.hint = el("span", { className: "muted", role: "status" });
    form.check = () => {
      const value = form.gateway.value;
      // The device may have come or got its name since the fields were made.
      const own = (this._current?.id === device.id ? this._current : device).gateway_name;
      const taken = value.toLowerCase() !== own?.toLowerCase()
        && this._state.names.includes(value.toLowerCase());
      form.hint.textContent = t(taken ? "Another device already has this name." : "Letters without accents, digits, “-” and “_”. Each name only once.");
      form.hint.style.color = taken || (value && !NAME.test(value)) ? "var(--bad)" : "";
      return NAME.test(value) && !taken;
    };
    const area = this._state.areas.find((entry) => entry.name === device.area);
    form.area = el("select", { onchange: () => { form.fresh.hidden = form.area.value !== NEW_ROOM; } },
      el("option", { value: "", selected: !area }, t("No room")),
      ...this._state.areas.map((entry) => el("option", { value: `area:${entry.id}`, selected: entry === area }, entry.name)),
      el("option", { value: NEW_ROOM }, t("New room …")));
    form.room = el("input", { type: "text", maxLength: 100, autocomplete: "off" });
    form.fresh = labelled(t("Name of the new room"), form.room);
    form.fresh.hidden = true;
    form.nodes = [labelled(t("Name"), form.name), labelled(t("Name on the gateway"), form.gateway, form.hint),
      labelled(t("Room"), form.area), form.fresh];
    form.check();
    this._form = form;
    return form;
  }

  _nameStep(device) {
    const { el, t } = this._kit;
    const page = this._page;
    const form = this._fields(device);
    for (const field of [form.name, form.gateway, form.area, form.room]) field.disabled = Boolean(this._acting);
    const waiting = Boolean(device.waiting);
    const fresh = !device.started;
    const take = (data) => this._run(async () => {
      const note = await this._ws("setup_take", { device: device.id, ...data });
      await this._load();
      this._goTo("settings");
      this._form = null;
      this._note = note;
    });
    const save = () => {
      const name = form.name.value.trim();
      const room = form.room.value.trim();
      const complain = (text, field) => { page._fail(new Error(t(text))); window.scrollTo(0, 0); field.focus(); };
      if (!name) return complain("Give the device a name.", form.name);
      if (!form.check()) return complain(NAME.test(form.gateway.value) ? "Another device already has this name."
        : "Letters without accents, digits, “-” and “_”. Each name only once.", form.gateway);
      if (form.area.value === NEW_ROOM && !room) return complain("Give the new room a name.", form.room);
      return take({ name, gateway_name: form.gateway.value,
        ...(form.area.value === NEW_ROOM ? { new_area: room } : { area_id: form.area.value.slice(5) || null }) });
    };
    const locked = this._busy || !this._writes;
    return [
      ...form.nodes,
      el("p", { className: "muted" }, t("The room is set in Home Assistant. At the gateway you set it yourself if you need it there.")),
      waiting && this._state.learning !== null && el("p", { className: "muted" }, t("Taking over ends learn mode.")),
      el("div", { className: "row" },
        page._button(t(waiting ? "Take over" : "Save name"), save, { primary: true, disabled: locked, name: "mdi:check" }),
        fresh ? page._button(t(waiting ? "Take over, name later" : "Skip for now"), () => take({}), { plain: true, disabled: waiting ? locked : this._acting })
          : page._button(t(device.done.includes("name") ? "Next" : "Skip for now"), () => this._next(), { plain: true, disabled: this._acting }),
        fresh && page._button(t(waiting ? "Not my device" : "Back"), () => { this._leave(); this._goTo(null); }, { plain: true, disabled: this._acting })),
    ];
  }

  // -- settings ---------------------------------------------------------------

  _settingsStep(device) {
    const { el, t } = this._kit;
    const page = this._page;
    const job = this._job("copy_read", "copy_check", "copy_restore");
    if (job?.kind === "copy_read" && job.state === "done" && this._read?.id !== job.id) {
      this._take({ ...job.result, id: job.id, body: { read_id: job.id } });
    }
    if (job && !(job.kind === "copy_read" && job.state === "done")) return this._settingsJob(device, job);
    if (this._waiting) return [el("p", {}, this._waiting), el("div", { className: "progress" })];
    if (!device.actuator || device.read_only) {
      return [page._note("info", t("This device has no settings that can be written here.")), this._foot(device)];
    }
    if (!device.readable) {
      if (device.waiting) return [this._foot(device)];
      return [page._note("info", t("The gateway is still reading in this device. That takes about a minute, this page goes on by itself.")),
        el("div", { className: "progress" }), this._foot(device)];
    }
    if (this._own) return this._ownValues(device);
    if (this._read) return this._select(device);
    const open = page._info.copies?.[this._entry]?.some((copy) => copy.id === device.id);
    const templates = (page._info.templates || []).filter((template) => template.type === device.type);
    const { setups, others } = this._state;
    const same = [...setups, ...others].filter((other) => other.id !== device.id && other.type === device.type && other.readable);
    if (!same.some((entry) => entry.id === this._like)) this._like = same[0]?.id;
    // Rooms tell actuators apart that are named alike.
    const other = same.length > 0 && el("select", { hidden: this._source !== "other", disabled: this._busy, onchange: () => { this._like = other.value; } },
      ...same.map((entry) => el("option", { value: entry.id, selected: entry.id === this._like },
        entry.area ? `${entry.name} (${entry.area})` : entry.name)));
    if (other) other.setAttribute("aria-label", t("The same as another actuator"));
    const options = [
      ...templates.map((template) => ({ key: `template:${template.id}`, text: t("Template “{name}”", { name: template.name }), template })),
      { key: "own", text: t("Set the values myself"), hint: t("The page reads the settings of this device by radio first.") },
      same.length > 0 && { key: "other", text: t("The same as another actuator"), hint: t("The page reads the settings of that actuator by radio first."),
        field: other },
    ].filter(Boolean);
    if (!options.some((option) => option.key === this._source)) this._source = options[0].key;
    const go = () => {
      const chosen = options.find((option) => option.key === this._source);
      if (chosen.template) {
        this._take({ ...chosen.template, body: { template_id: chosen.template.id } });
        page._render();
      } else if (chosen.field) this._run(() => this._ws("setup_read", { device: device.id, source: this._like }));
      else this._readOwn(device);
    };
    return [
      open && page._note("warn", t("Not all settings have arrived yet.")),
      open && el("div", {}, page._button(t("See what is missing"), () => this._check(device, {}), { primary: true, disabled: this._busy, name: "mdi:magnify" })),
      device.done.includes("settings") && page._note("good", t("Everything has arrived and was read back.")),
      el("h3", {}, t("Where should the settings come from?")),
      el("div", { className: "list" }, ...options.map(({ key, text, hint, field }) => {
        const mark = el("input", { type: "radio", name: "setup-source", checked: key === this._source, disabled: this._busy, onchange: () => {
          this._source = key;
          if (other) other.hidden = key !== "other";
        } });
        const row = el("label", { className: "device" }, mark, el("span", { className: "tight" }, el("span", {}, text), hint && el("span", { className: "muted" }, hint)));
        const box = el("div", {}, row, field);
        box.dataset.key = `setup-source-${key}`;
        return box;
      })),
      this._foot(device, page._button(t("Select"), go, { primary: !device.done.includes("settings") && !open, disabled: this._busy, name: "mdi:arrow-right" })),
    ];
  }

  /** Go on with settings of a template or of another actuator. */
  _take(read) {
    this._read = read;
    // Measured values only on purpose.
    this._chosen = new Set(read.settings.filter((setting) => !setting.measured).map((setting) => setting.key));
  }

  _readOwn(device) {
    const { t, settingEditor } = this._kit;
    this._waiting = t("Reading the settings by radio …");
    return this._run(async () => {
      try {
        const settings = await this._ws("setup_settings", { device: device.id });
        if (this._device === device.id) this._own = settings.map((setting) => ({ ...settingEditor(this._kit, setting, false), setting }));
      } finally {
        this._waiting = null;
      }
    });
  }

  _measuredNote(settings) {
    const { t } = this._kit;
    return settings.some((setting) => setting.measured) && this._page._note("warn",
      t("These values belong to one blind and its motor. On another blind they can end a run too early or too late. Only select them if both blinds are the same."));
  }

  _select(device) {
    const { el, t } = this._kit;
    const page = this._page;
    const { settings, name, body } = this._read;
    const check = page._button(t("Check"), () => this._check(device,
      { ...body, settings: settings.map((setting) => setting.key).filter((key) => this._chosen.has(key)) }), { primary: true, name: "mdi:magnify" });
    const update = () => { check.disabled = this._busy || !this._chosen.size; };
    update();
    const list = (entries) => el("div", { className: "list" }, ...entries.map((setting) => {
      const mark = el("input", { type: "checkbox", checked: this._chosen.has(setting.key), disabled: this._busy, onchange: () => {
        if (mark.checked) this._chosen.add(setting.key);
        else this._chosen.delete(setting.key);
        update();
      } });
      const row = el("label", { className: "device" }, mark, el("span", { className: "tight" }, el("span", {}, setting.name),
        el("span", { className: "muted" }, setting.value)));
      row.dataset.key = `setup-setting-${setting.key}`;
      return row;
    }));
    const measured = settings.filter((setting) => setting.measured);
    return [
      el("h3", {}, name),
      el("p", {}, t("Select what this device is to get. The check only compares, nothing is written yet.")),
      list(settings.filter((setting) => !setting.measured)),
      this._measuredNote(measured),
      measured.length > 0 && list(measured),
      this._foot(device, check, this._other()),
    ];
  }

  _other() {
    return this._page._button(this._kit.t("Other settings"), () => this._goTo("settings"), { plain: true, disabled: this._busy });
  }

  _ownValues(device) {
    const { el, t } = this._kit;
    const page = this._page;
    const check = () => {
      const parameters = {};
      try {
        for (const { key, read, setting } of this._own) {
          const value = read();
          if (value !== setting.raw) parameters[key] = value;
        }
        if (!Object.keys(parameters).length) throw new Error(t("You have not changed anything."));
      } catch (err) {
        page._fail(err);
        window.scrollTo(0, 0);
        return undefined;
      }
      return this._check(device, { parameters });
    };
    return [
      el("p", {}, t("Change what you need. The check only compares, nothing is written yet.")),
      el("div", { className: "list" }, ...this._own.map((editor) => editor.node)),
      this._foot(device, page._button(t("Check"), check, { primary: true, disabled: this._busy, name: "mdi:magnify" }), this._other()),
    ];
  }

  /** The state before writing is encrypted, so a password has to be set first. */
  _withKey(action) {
    const { key } = this._page._info;
    if (key && !key.unreadable) return this._run(action);
    return this._page._passwordDialog(key ? "reset" : "set", () => this._run(action));
  }

  _check(device, data) {
    return this._withKey(() => this._ws("setup_check", { device: device.id, ...data }));
  }

  _settingsJob(device, job) {
    const { el, t } = this._kit;
    const page = this._page;
    const check = job.kind === "copy_check";
    const parts = page._jobState(job) || [!check && page._writtenHead(job),
      ...page._gatewayResult(job, false, t("Has these values already."), t(check
        ? "Some values could not be read by radio. If you go on, the page remembers it and you can try again later."
        : "What could not be read is not written. The page remembers it: check again later.")), page._undoHint(job), page._log(job)];
    if (job.state === "running") return parts;
    const result = job.state === "done" ? job.result.devices : [];
    const changes = check && result.some((entry) => entry.changes.length);
    const silent = check && !changes && result.some((entry) => entry.open.length);
    const write = () => this._run(() => this._ws("setup_write", { device: device.id, check_id: job.id }));
    const back = () => { page._closedJob = job.id; if (!check) this._goTo("settings"); page._render(); };
    if (changes) parts.unshift(el("p", {}, t("Nothing is written yet. Look at the values below, then press “Write”.")));
    parts.push(this._foot(device,
      changes && page._button(t("Write"), () => page._confirm(t("Write to this device now?"), [device.name,
        t("The present state is saved first, so you can undo this."),
        t("The checked values go to these devices by radio. Wrong values can change how they behave.")], t("Write"), write),
      { primary: true, disabled: this._busy || !this._writes, name: "mdi:upload-network" }),
      silent && page._button(t("Try again later"), write, { primary: true, disabled: this._busy || !this._writes, name: "mdi:clock-outline" }),
      page._button(t(check ? "Change selection" : "Other settings"), back, { plain: true, disabled: this._busy })));
    return parts;
  }

  // -- reception --------------------------------------------------------------

  _receptionStep(device) {
    const { el, t, badge, when } = this._kit;
    const page = this._page;
    const { reception } = device;
    const measure = () => {
      this._waiting = t("Checking reception …");
      return this._run(async () => {
        try {
          await this._ws("setup_measure", { device: device.id });
        } finally {
          this._waiting = null;
        }
      });
    };
    const intro = el("p", {}, t(device.actuator ? "The page asks the actuator for its state three times and looks how well the gateway hears the answers. Nothing is switched."
      : "The page looks how well the gateway heard this device last."));
    if (this._waiting) return [intro, el("p", {}, this._waiting), el("div", { className: "progress" })];
    const [tone, icon, title, text, tip] = RATINGS[reception?.rating] || [];
    const numbers = reception && [reception.asked > 0 && t("{answered} of {asked} answers", reception),
      reception.dbm !== null && t("{dbm} dBm (closer to 0 is better)", reception), when(reception.at)].filter(Boolean).join(" · ");
    return [intro,
      reception && el("div", { className: "result" }, el("div", { className: "head" }, badge(icon, tone, true),
        el("div", { className: "tight" }, el("h3", {}, t(title)), el("p", {}, t(text)), el("p", { className: "muted" }, numbers)))),
      tip && page._note("info", t(tip)),
      this._foot(device, page._button(t(reception ? "Check again" : "Check reception"), measure,
        { primary: !device.done.includes("reception"), disabled: this._busy, name: "mdi:access-point-check" }))];
  }

  // -- backup -----------------------------------------------------------------

  _backupStep(device) {
    const { el, t, when } = this._kit;
    const page = this._page;
    const job = this._job("gateway_create");
    const state = job && page._jobState(job);
    if (job?.state === "running") return state;
    const outcome = job?.state === "done" && job.result.outcome;
    const radio = page._switch(t("Thorough backup"), t("Queries all actuators by radio, also the new one. Takes a few minutes. Without it the backup holds what the gateway knew last."),
      this._radio !== false, (on) => { this._radio = on; }, this._busy);
    const done = device.done.includes("backup");
    return [
      ...(state || []),
      outcome && page._note(outcome === "incomplete" ? "warn" : "good", t(outcome === "incomplete" ? "Something is missing, see the end of the log. The rest is saved."
        : outcome === "note" ? "Successful, with a note. See the end of the log." : "Successful. Everything is there.")),
      outcome && page._log(job),
      el("p", {}, t("A new gateway backup holds the device with its name, settings and buttons.")),
      radio,
      el("p", { className: "muted" }, t("Name and room in Home Assistant are in the Home Assistant backup. You make that one on the start page.")),
      this._foot(device, page._button(t("Back up"), () => this._withKey(() => this._ws("setup_backup", { device: device.id, radio: this._radio !== false })),
        { primary: !done, disabled: this._busy, name: "mdi:content-save-outline" })),
    ];
  }

  // -- the end ----------------------------------------------------------------

  _end(device) {
    const { el, t, badge } = this._kit;
    const page = this._page;
    const open = this._open(device);
    return [
      el("div", { className: "head" }, badge(open.length ? "mdi:progress-wrench" : "mdi:check", open.length ? "warn" : "good"),
        el("div", { className: "tight" }, el("h3", {}, t(open.length ? "Not finished yet" : "All set up")),
          open.length > 0 && el("p", { className: "muted" }, t("What is left to do stays here until you do it or finish.")))),
      el("div", { className: "list" }, ...STEPS.filter((step) => step !== "settings" || device.actuator).map((step) => {
        const later = open.includes(step);
        const title = t(TITLES[step]);
        const go = page._button(t("Do now"), () => this._goTo(step), { disabled: this._acting });
        go.setAttribute("aria-label", t("Do now: {step}", { step: title }));
        return el("div", { className: "head", style: "padding: 8px" }, el("div", { className: "tight" }, el("span", {}, title)),
          el("span", { className: `tag ${later ? "" : "good"}` }, t(later ? "open" : "done")), later && go);
      })),
      el("div", { className: "row" },
        page._button(t("Finish"), () => this._finish(device), { primary: !open.length, disabled: this._acting, name: "mdi:check" }),
        open.length > 0 && page._button(t("Later"), () => { this._leave(); this._goTo(null); }, { primary: true })),
    ];
  }

  _finish(device) {
    const { t } = this._kit;
    const open = device.missing ? [] : this._open(device);
    const finish = () => this._run(async () => {
      await this._ws("setup_finish", { device: device.id });
      this._leave();
    });
    if (!open.length) return finish();
    return this._page._confirm(t("Finish although something is open?"), [device.name,
      t("The page then no longer reminds you of: {steps}.", { steps: this._titles(open) })], t("Finish"), finish);
  }

  /** Apply the search without rendering. */
  filter() {
    if (!this._rows) return;
    const text = this._search.value.trim().toLowerCase();
    for (const row of this._rows) row.hidden = this._rows.length > 8 && !row.dataset.text.includes(text);
  }
}
