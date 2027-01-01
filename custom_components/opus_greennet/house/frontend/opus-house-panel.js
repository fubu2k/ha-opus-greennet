/**
 * House dashboard of the Opus GreenNet integration: the floor plan to switch
 * from, also with devices of other integrations, for example on a tablet.
 *
 * It draws with the script of the floor plan, so rooms, symbols and movements
 * are the same. Everything is switched by actions of Home Assistant. The page
 * can only send the commands of the dashboard itself: nothing of OPUS can be
 * changed here. Everything that comes from Home Assistant is set as text.
 */

const COMMAND = "opus_greennet/house";
const PLAN_IMAGE = "opus_greennet/floor_plan/image";
const EDITOR = "/opus-backup/floor-plan";
const REFRESH_MS = 60000;
const RETRY_MS = 3000;
/** Automations change rarely. */
const AUTOMATIONS_MS = 300000;
/** How long nobody has to touch the screen until it gets dark in full screen. */
const DARK_MS = 180000;
/** A finger that stays this long only chooses the device. */
const HOLD_MS = 500;
// What switches or moves something itself and can carry a rocker that controls something else.
const ACTUATORS = ["cover", "light", "switch"];
/** So far a finger may slip while it holds, before that is a swipe. */
const SLIP = 10;
/** The way of a finger from one end of the slider to the other, and what stays free at the edge of the screen. */
const PULL = 300;
const PULL_EDGE = 28;
/** So many degrees up or down with one pull: nobody heats to 35 by accident. */
const PULL_DEGREES = 6;
/** So far the finger goes for one degree at least, also close to the edge of the screen. */
const DEGREE = 20;
/** A finger cannot tell impulses apart that follow closer than this, and the phone would lag behind. */
const TICK_MS = 30;
const PULLED_KEY = "opus_greennet_house_pulled";
/** An automation with more lines than this only shows them for a chosen device. */
const MOST_LINES = 12;
/** A central switch for the whole house does not light up everything around each of its devices. */
const MOST_LINKED = 8;
const FULL_KEY = "opus_greennet_house_full";
const LINES_KEY = "opus_greennet_house_lines";
const NAMES_KEY = "opus_greennet_house_names";
const GROUPS_KEY = "opus_greennet_house_groups";
const BIG_KEY = "opus_greennet_house_big";
/** So much larger is what is read from across the room; the symbols on the plan grow less, or they would cover each other. */
const BIG = 1.3;
const BIG_MARK = 1.2;
/** From this width on, a tablet, the plan has room for the names of its devices. */
const NAMED_WIDTH = 700;
/** Above the plan and below it. */
const AWAY = 128;
/** The row of the scenes takes this much of the height. */
const SCENES_HIGH = 58;
// The row with the way back.
const CRUMB_HIGH = 58;
// So far apart two devices of an open room are never hit together.
const FINGER = 42;
/** Buttons above the plan; more of them would crowd it. */
const MOST_SCENES = 6;
/** How long a scene shows that it was started. */
const SCENE_MS = 2500;
/** A longer list of what is on would push everything else away. */
const MOST_LISTED = 12;
const MOST_HITS = 8;

/** The only actions this page ever calls. */
const ACTIONS = {
  light: ["turn_on", "turn_off"], switch: ["turn_on", "turn_off"], cover: ["open_cover", "close_cover", "stop_cover", "set_cover_position"],
  climate: ["set_temperature", "turn_on", "turn_off"], fan: ["turn_on", "turn_off"], humidifier: ["turn_on", "turn_off"],
  media_player: ["turn_on", "turn_off", "media_play_pause", "volume_set"], vacuum: ["start", "pause", "return_to_base"],
  lawn_mower: ["start_mowing", "pause", "dock"], lock: ["lock", "unlock", "open"], valve: ["open_valve", "close_valve"],
};
/** The parts of the check with their symbol and colour. */
const PARTS = {
  alarm: ["mdi:alarm-light", "raised"], open: ["mdi:window-open-variant", "is-wing"], lit: ["mdi:lightbulb-on-outline", "is-light"], runs: ["mdi:power", "is-power"], unsure: ["mdi:help", ""],
};
const HISTORY = "history/history_during_period";
/** How far the list of events looks back, and how long it gets. */
const PAST_MS = 24 * 60 * 60 * 1000;
const MOST_EVENTS = 15;
/** So long a device calls that was chosen in a list. */
const SOUGHT_MS = 6000;
// Whoever comes from the search may want to feel for the device, that takes longer.
const FELT_MS = 15000;
// The pulses of the search under the finger: far away and right beside the device, and how near counts as found.
const [FAR_MS, NEAR_MS, FOUND] = [800, 90, 24];
/** So many are there at once, the older ones by a tap: they fit on a phone without scrolling far. */
const FIRST_EVENTS = 6;
/** A lamp or a blind that changes again so soon stays one line. */
const AGAIN_MS = 15 * 60 * 1000;
const WINGS = ["window", "door", "garage_door", "opening"];
const HAZARDS = ["smoke", "heat", "gas", "carbon_monoxide", "moisture"];
/** How near a blind has to come to its target, in percent, and how long the page waits and shows an answer. */
const NEAR = 3;
const WAIT_MS = 35000;
const BLIND_MS = 200000;
const GOOD_MS = 1500;
const SILENT_MS = 12000;
/** What an administrator can choose as a button above the plan. Only these are ever started, and only when chosen. */
const STARTED = ["scene", "script"];
/** What the window of Home Assistant is never opened for: there a tap would act without the question this page asks first. */
const NO_MORE = ["lock", "alarm_control_panel", "siren"];
const COLOURS = ["hs", "xy", "rgb", "rgbw", "rgbww", "color_temp"];
/** Kinds the floor plan has no symbol for. */
const MORE_ICONS = { tv: "mdi:television", speaker: "mdi:speaker", vacuum: "mdi:robot-vacuum", mower: "mdi:robot-mower", fan: "mdi:fan", lock: "mdi:lock",
  garage: "mdi:garage", aircon: "mdi:air-conditioner", ventilation: "mdi:hvac", daylight: "mdi:white-balance-sunny", gas: "mdi:gas-cylinder", co: "mdi:molecule-co", air: "mdi:air-filter", weather: "mdi:weather-partly-cloudy", gauge: "mdi:meter-electric", humidifier: "mdi:air-humidifier", dishwasher: "mdi:dishwasher", washer: "mdi:washing-machine",
  dryer: "mdi:tumble-dryer", fridge: "mdi:fridge-outline", oven: "mdi:stove", coffee: "mdi:coffee-maker",
  camera: "mdi:cctv", doorbell: "mdi:doorbell", sprinkler: "mdi:sprinkler-variant", tap: "mdi:pipe-valve", charger: "mdi:ev-station",
  battery: "mdi:home-battery", solar: "mdi:solar-power-variant", heatpump: "mdi:heat-pump", boiler: "mdi:water-boiler" };
// What a device is, told by its name or by the integration it comes from.
const NAMED = [["charger", /wallbox|easee|\bgo[-_ ]?e\b|keba|openwb|zaptec|ladestation|ev[-_ ]?charger/i],
  ["heatpump", /w(ä|ae)rmepumpe|heat[-_ ]?pump|\bnibe\b|altherma/i],
  ["solar", /photovolt|\bpv\b|\bsolar|wechselrichter|inverter|fronius|solaredge|kostal|growatt/i]];
const VENTING = /l(ü|ue)ftung|bel(ü|ue)ftung|\bkwl\b|ventilation|zehnder|comfoair|helios|vallox|pluggit|maico/i;
const COOLING = /klima(anlage|ger(ä|ae)t)|air[-_ ]?con|\bsplit\b/i;
// From night to full sun: below each number of lux its symbol.
const DAYLIGHT = [[10, "mdi:weather-night"], [1000, "mdi:weather-cloudy"], [10000, "mdi:weather-partly-cloudy"], [Infinity, "mdi:white-balance-sunny"]];
// A hot water tank is a store too, so the word alone does not do.
const STORAGE = /batterie[-_ ]?speicher|strom[-_ ]?speicher|heimspeicher|\bakku\b|powerwall|home[-_ ]?battery/i;
const WATERING = /hydrawise|gardena|rachio|rain[-_ ]?bird|sprinkler|bew(ä|ae)sser|irrigat/i;
const GARDEN = /rasen|garten|beet|lawn|garden/i;
// A valve can also shut off gas, and that is nothing to open from a plan.
const isGas = ({ entity_id: entity, attributes }) => entity.startsWith("valve.") && attributes.device_class === "gas";
const CHARGING = /^(charging|lädt|laden)$/i;
const APPLIANCES = [["dishwasher", /sp(ü|ue)lmaschine|geschirrsp|dishwasher/i], ["dryer", /trockner|dryer/i], ["washer", /waschmaschine|washing|washer/i],
  ["fridge", /k(ü|ue)hlschrank|gefrier|fridge|freezer/i], ["oven", /backofen|\bofen\b|\bherd\b|\boven\b|stove|cooktop|kochfeld/i], ["coffee", /kaffee|coffee|espresso/i]];
const SOCKET = /steckdose|socket|outlet|plug/i;
const SENSOR_KINDS = { smoke: "smoke", heat: "smoke", moisture: "leak", motion: "motion", occupancy: "motion", window: "contact", door: "contact", garage_door: "contact", opening: "contact", gas: "gas", carbon_monoxide: "co" };
/** What a detector warns of, the most urgent first. */
const DANGERS = [["smoke", ["smoke", "heat"]], ["co", ["carbon_monoxide"]], ["gas", ["gas"]]];
// What the air is judged by, and from where on it is stale and bad.
const AIR = [["carbon_dioxide", 1000, 1500], ["pm25", 15, 35], ["volatile_organic_compounds", 300, 1000], ["volatile_organic_compounds_parts", 220, 660], ["aqi", 50, 100]];
const SKIES = { "clear-night": "night", partlycloudy: "partly-cloudy", exceptional: "alert" };
/** What belongs together is shown and hidden together: the symbol of the group, its kinds, and whether it is shown at first. */
const GROUPS = {
  light: ["mdi:lightbulb-outline", ["light"], true],
  cover: ["mdi:window-shutter", ["cover"], true],
  wing: ["mdi:window-closed-variant", ["handle", "contact", "garage", "lock"], true],
  climate: ["mdi:thermostat", ["valve", "heating", "panel", "climate", "temperature", "aircon", "ventilation", "fan", "humidifier", "heatpump", "boiler", "air"], true],
  power: ["mdi:power-socket-de", ["switch", "plug", "vacuum", "dishwasher", "washer", "dryer", "fridge", "oven", "coffee"], true],
  media: ["mdi:television", ["tv", "speaker"], true],
  // They only report. An alarm shows its device in any case.
  safety: ["mdi:shield-home-outline", ["smoke", "leak", "gas", "co", "siren", "motion", "camera", "doorbell"], false],
  energy: ["mdi:lightning-bolt-outline", ["meter", "clamp", "gauge", "charger", "battery", "solar"], false],
  garden: ["mdi:tree-outline", ["sprinkler", "tap", "mower", "wind", "daylight", "weather"], false],
  other: ["mdi:light-switch", ["button", "input", "timer", "control", "sensor", "multisensor", "unknown"], false],
};
const GROUP_OF = Object.fromEntries(Object.entries(GROUPS).flatMap(([group, [, kinds]]) => kinds.map((kind) => [kind, group])));
const GUARDED = ["garage", "gate", "door"];
const HOUSE_DOOR = /haust|eingangst|front ?door|entrance/i;
/** What a contact is called that tells whether an appliance runs. */
const RUNS = /running|laeuft|in_betrieb|in_use/;
const RUNNING = /^(run|running|in_use|cleaning|on|active|program_running|läuft)$/i;

const TEXTS = {
  en: {
    title: "My home", loading: "Loading …", failed: "No connection to Home Assistant. The page keeps trying by itself.", not_shown: "This dashboard is switched off. An administrator can show it in the floor plan, under Edit > Plan.",
    no_floor: "There is no floor plan yet.", draw: "Draw the floor plan", draw_later: "You can draw a floor plan on a tablet or computer. Then you see your devices in their places here.", big: "Large display", big_text: "Makes text and buttons larger, for a tablet on the wall.", fit_screen: "On this screen", room_lights_off: "Lights off", full: "Full screen", leave_full: "Leave full screen", lines: "Automations", names: "Names", fit: "Adjust the dashboard", fit_shows: "Show on the plan", fit_text: "This is kept for this screen only.", fit_all: "For all screens", house_short: "House", all: "Show everything", shown: "on the plan", hidden: "hidden",
     all_lights_off: "All lights off", room_off: "Off", room_off_label: "{room}: lights off", no_room: "Without a room", more_listed: "and {number} more",
    open_floor: "Tap a floor to open it.",
    pull: { before: "before: {value}", now: "now", light: "Let go to set the lamp", cover: "Let go to move the blind", climate: "Let go to set the heating", same: "Pull up or down", hint: "Quicker: hold the symbol on the plan and pull up or down.",
      light_ways: ["brighter ↑", "darker ↓"], cover_ways: ["up ↑", "down ↓"], climate_ways: ["warmer ↑", "cooler ↓"] },
    idle: { on: "Nothing is on at the moment.", closed: "Everything is closed.", quiet: "There is no alarm at the moment.", none: "Nothing to tell at the moment." },
    more: "History and more", more_colour: "Colour and more", more_slats: "Slats and more", more_mode: "Mode and more", more_source: "Source and more", more_picture: "See the picture",
    scenes: "Scenes", choose_scenes: "Choose scenes", scenes_title: "Scenes as buttons", scenes_text: "Up to {number} scenes or scripts get a button above the plan. A tap starts them at once, for every user who may.",
    scenes_none: "Home Assistant has no scenes or scripts yet.", scenes_count: "{number} of {most} chosen", scene: "Scene", script: "Script", scene_failed: "“{name}” could not be started. Perhaps this user may not start it.", scenes_unsaved: "That could not be saved.",
    groups: { light: "Lights", cover: "Blinds", wing: "Windows and doors", climate: "Heating and air", power: "Sockets and appliances", media: "TV and music", safety: "Safety", energy: "Electricity", garden: "Garden and weather", other: "Wall switches and more" },
    directly: "Controls {number} devices directly", directly_one: "Controls one device directly", by_link: "Linked directly with", also: "also controls {names}", alone: "controls only this device", for_output: "for {names}", rocker: "Rocker {names}", radio_switch: "Wall switch", rocker_here: "Switch", rocker_named: "Switch, rocker {names}", radio_sensor: "Sensor", badge: "controls {number} devices",
    some_on: "{number} on", some_unsure: "{number} not known", unsure_here: "Nothing is known about these at the moment:", all_off: "off", some_open: "{number} open", moving: "Movement", works: "{number} active", unlocked: "{number} not locked",
    seek: "Find a device", seek_hint: "Type a name, a room or a kind, for example “bath” or “blind”.", seek_none: "Nothing fits.", show: "Show",
    feel: "Hold a finger on the plan and move it: the nearer, the faster it pulses.", cold: "cold", warm: "warm", hot: "hot", there: "There it is!",
    check: "All good?", check_good: "Everything is shut, all lights are off", check_shut: "Everything is shut", check_dark: "All lights are off", check_none: "Nothing to report", check_found: "Have a look at this", check_lost: "No connection. Nothing can be checked now.",
    check_parts: { alarm: "Alarm", open: "Open", lit: "Lights on", runs: "Running", unsure: "Not known" }, check_about: "Lights, windows, doors, locks and alarms",
    past: "What happened?", past_none: "Nothing happened in the last 24 hours.", past_failed: "Home Assistant did not tell its history.", past_about: "The last 24 hours", older: "Show older ones ({number})", less: "Show fewer", changes: "{number} changes",
    just_now: "just now", today: "Today", yesterday: "Yesterday",
    deeds: { on: "On", off: "Off", open: "Opened", closed: "Closed", tilted: "Tilted", locked: "Locked", unlocked: "Unlocked", jammed: "Jammed", alarm: "Alarm", calm: "Alarm over", rang: "Rang" },
    none_active: "none active", done: "Done", close: "Close", turn_on: "Switch on", turn_off: "Switch off", up: "Open", stop: "Stop", down: "Close",
    open_percent: "{percent} % open", heads_for: "Moving to {percent} %", warmer: "Warmer", cooler: "Cooler", target: "Set to {value}", play: "Play or pause", volume: "Volume",
    start: "Start", pause: "Pause", home: "Back to the station", lock: "Lock", unlock: "Unlock", unlatch: "Open the door", gas: "Gas!", co: "Carbon monoxide!", fresh: "Air is good", stale: "Air the room", bad: "Bad air", coded: "This lock asks for a code. Open it in Home Assistant.", sure: "Really do this?", yes: "Yes", no: "No",
    siren: "An alarm system hangs here. This page only shows it and never switches it.", nothing: "This device only reports, there is nothing to switch.", away: "Not reachable at the moment.", disabled_hint: "Enable it again in Home Assistant to use it here.", disabled_open: "Open the device",
    refused: "That did not work. Perhaps the device is not reachable, or this user may not switch it.", silent: "The device has not confirmed the command. Please check whether it switched.",
    switched_by: "Switched by", switches: "Starts", off: "switched off", starts_by: "Starts through {names}", acts_on: "Switches {names}", by_time: "Starts without a device, for example by the time",
    partly: "Some of it is only worked out when it runs.", edit: "Open the automation",
    now: "In the house now", missing: "Not reachable", disabled: "Disabled", front_open: "Front door open", quiet: "no alarm", raised: "Alarm!",
    all_closed: "all closed", all_quiet: "Nothing on",
    offer: "Devices of other brands", offer_text: "Found in Home Assistant, with the room it belongs to by its area or its name. Check the rooms, then take them over. Nothing changes in OPUS or at the devices.",
    skip: "Do not show", take: "Take over {number}", take_one: "Take over 1", move: "Drag a square symbol to move it.", rest: "{number} without a matching room", empty: "Home Assistant has no other devices that could be shown here.",
    remove: "Take off the plan", kinds: { tv: "TV", speaker: "Speaker", vacuum: "Robot vacuum", mower: "Robot mower", fan: "Fan", lock: "Door lock", garage: "Garage door", aircon: "Air conditioner", ventilation: "Ventilation system", daylight: "Brightness sensor", gas: "Gas detector", co: "CO detector", air: "Air quality sensor", weather: "Weather station", gauge: "Electricity meter", humidifier: "Humidifier",
      dishwasher: "Dishwasher", washer: "Washing machine", dryer: "Dryer", fridge: "Fridge", oven: "Oven", coffee: "Coffee machine",
      camera: "Camera", doorbell: "Doorbell", sprinkler: "Irrigation", tap: "Water valve", charger: "Wallbox", battery: "Battery storage", solar: "Solar system", heatpump: "Heat pump", boiler: "Hot water" },
    runs: "Running", open_valve: "Open the water", close_valve: "Close the water",
    count: "{number} devices", dark: "Tap to go on",
  },
  de: {
    title: "Mein Haus", loading: "Lade …", failed: "Keine Verbindung zu Home Assistant. Die Seite versucht es von selbst weiter.", not_shown: "Dieses Dashboard ist ausgeschaltet. Ein Administrator kann es im Grundriss unter „Bearbeiten > Plan“ einschalten.",
    no_floor: "Es gibt noch keinen Grundriss.", draw: "Grundriss anlegen", draw_later: "Einen Grundriss legst du am Tablet oder PC an. Dann siehst du hier deine Geräte an ihrem Platz.", big: "Große Anzeige", big_text: "Macht Schrift und Knöpfe größer, für ein Tablet an der Wand.", fit_screen: "Auf diesem Bildschirm", room_lights_off: "Licht aus", full: "Vollbild", leave_full: "Vollbild beenden", lines: "Automationen", names: "Namen", fit: "Dashboard anpassen", fit_shows: "Auf dem Plan zeigen", fit_text: "Das gilt nur für diesen Bildschirm.", fit_all: "Für alle Bildschirme", house_short: "Haus", all: "Alles zeigen", shown: "auf dem Plan", hidden: "ausgeblendet",
     all_lights_off: "Alle Lichter aus", room_off: "Aus", room_off_label: "{room}: Licht aus", no_room: "Ohne Raum", more_listed: "und {number} weitere",
    open_floor: "Etage antippen zum Öffnen.",
    pull: { before: "vorher {value}", now: "jetzt", light: "Loslassen stellt die Lampe ein", cover: "Loslassen fährt die Jalousie", climate: "Loslassen stellt die Heizung ein", same: "Nach oben oder unten ziehen", hint: "Schneller: Symbol auf dem Plan halten und nach oben oder unten ziehen.",
      light_ways: ["heller ↑", "dunkler ↓"], cover_ways: ["hoch ↑", "runter ↓"], climate_ways: ["wärmer ↑", "kühler ↓"] },
    idle: { on: "Gerade ist nichts an.", closed: "Alles ist zu.", quiet: "Gerade gibt es keinen Alarm.", none: "Gerade gibt es nichts zu melden." },
    more: "Verlauf und mehr", more_colour: "Farbe und mehr", more_slats: "Lamellen und mehr", more_mode: "Betriebsart und mehr", more_source: "Quelle und mehr", more_picture: "Bild ansehen",
    scenes: "Szenen", choose_scenes: "Szenen wählen", scenes_title: "Szenen als Knöpfe", scenes_text: "Bis zu {number} Szenen oder Skripte bekommen einen Knopf über dem Plan. Ein Tipp startet sie sofort, bei jedem Benutzer, der das darf.",
    scenes_none: "In Home Assistant gibt es noch keine Szenen oder Skripte.", scenes_count: "{number} von {most} gewählt", scene: "Szene", script: "Skript", scene_failed: "„{name}“ ließ sich nicht starten. Vielleicht darf dieser Benutzer das nicht.", scenes_unsaved: "Das ließ sich nicht speichern.",
    groups: { light: "Licht", cover: "Jalousien", wing: "Fenster und Türen", climate: "Heizung und Luft", power: "Steckdosen und Geräte", media: "Fernsehen und Musik", safety: "Sicherheit", energy: "Strom", garden: "Garten und Wetter", other: "Taster und Sonstiges" },
    directly: "Schaltet direkt {number} Geräte", directly_one: "Schaltet direkt ein Gerät", by_link: "Direkt verknüpft mit", also: "schaltet auch {names}", alone: "schaltet nur dieses Gerät", for_output: "für {names}", rocker: "Wippe {names}", radio_switch: "Wandtaster", rocker_here: "Taster", rocker_named: "Taster, Wippe {names}", radio_sensor: "Sensor", badge: "schaltet {number} Geräte",
    some_on: "{number} an", some_unsure: "{number} nicht bekannt", unsure_here: "Hierüber ist gerade nichts bekannt:", all_off: "aus", some_open: "{number} offen", moving: "Bewegung", works: "{number} aktiv", unlocked: "{number} nicht abgeschlossen",
    seek: "Gerät suchen", seek_hint: "Tippe einen Namen, einen Raum oder eine Art ein, zum Beispiel „Bad“ oder „Jalousie“.", seek_none: "Dazu passt nichts.", show: "Anzeigen",
    feel: "Finger auf dem Plan halten und bewegen: je näher, desto schneller pulsiert es.", cold: "kalt", warm: "warm", hot: "heiß", there: "Da ist es!",
    check: "Alles gut?", check_good: "Alles zu, alle Lichter aus", check_shut: "Alles zu", check_dark: "Alle Lichter aus", check_none: "Nichts zu melden", check_found: "Schau hier noch einmal hin", check_lost: "Keine Verbindung. Gerade lässt sich nichts prüfen.",
    check_parts: { alarm: "Alarm", open: "Offen", lit: "Licht an", runs: "Läuft noch", unsure: "Nicht bekannt" }, check_about: "Lichter, Fenster, Türen, Schlösser und Alarme",
    past: "Was war los?", past_none: "In den letzten 24 Stunden war nichts.", past_failed: "Home Assistant hat seinen Verlauf nicht geliefert.", past_about: "Die letzten 24 Stunden", older: "Ältere zeigen ({number})", less: "Weniger zeigen", changes: "{number} Änderungen",
    just_now: "gerade eben", today: "Heute", yesterday: "Gestern",
    deeds: { on: "An", off: "Aus", open: "Geöffnet", closed: "Geschlossen", tilted: "Gekippt", locked: "Abgeschlossen", unlocked: "Aufgeschlossen", jammed: "Klemmt", alarm: "Alarm", calm: "Alarm vorbei", rang: "Hat geklingelt" },
    none_active: "nichts aktiv", done: "Fertig", close: "Schließen", turn_on: "Einschalten", turn_off: "Ausschalten", up: "Hoch", stop: "Stopp", down: "Runter",
    open_percent: "{percent} % offen", heads_for: "Fährt auf {percent} %", warmer: "Wärmer", cooler: "Kühler", target: "Eingestellt {value}", play: "Wiedergabe oder Pause", volume: "Lautstärke",
    start: "Starten", pause: "Pause", home: "Zur Station", lock: "Abschließen", unlock: "Aufschließen", unlatch: "Tür öffnen", gas: "Gas!", co: "Kohlenmonoxid!", fresh: "Luft ist gut", stale: "Lüften", bad: "Schlechte Luft", coded: "Dieses Schloss verlangt einen Code. Öffne es in Home Assistant.", sure: "Wirklich ausführen?", yes: "Ja", no: "Nein",
    siren: "Hier hängt eine Alarmanlage. Diese Seite zeigt sie nur an und schaltet sie nie.", nothing: "Dieses Gerät meldet nur, hier gibt es nichts zu schalten.", away: "Gerade nicht erreichbar.", disabled_hint: "Aktiviere es in Home Assistant wieder, dann geht es auch hier.", disabled_open: "Gerät öffnen",
    refused: "Das hat nicht geklappt. Vielleicht ist das Gerät nicht erreichbar, oder dieser Benutzer darf es nicht schalten.", silent: "Das Gerät hat den Befehl nicht bestätigt. Bitte sieh nach, ob es geschaltet hat.",
    switched_by: "Wird geschaltet von", switches: "Löst aus", off: "ausgeschaltet", starts_by: "Startet durch {names}", acts_on: "Schaltet {names}", by_time: "Startet ohne Gerät, zum Beispiel nach der Uhrzeit",
    partly: "Einen Teil rechnet sie erst beim Ablauf aus.", edit: "Automation öffnen",
    now: "Jetzt im Haus", missing: "Nicht erreichbar", disabled: "Deaktiviert", front_open: "Haustür offen", quiet: "kein Alarm", raised: "Alarm!",
    all_closed: "alle zu", all_quiet: "Nichts an",
    offer: "Geräte anderer Hersteller", offer_text: "Aus Home Assistant, mit dem Raum, der nach Bereich oder Name passt. Prüfe die Räume und übernimm sie dann. An OPUS und an den Geräten ändert sich nichts.",
    skip: "Nicht zeigen", take: "{number} übernehmen", take_one: "1 übernehmen", move: "Ein eckiges Symbol kannst du an seinen Platz ziehen.", rest: "{number} ohne passenden Raum", empty: "In Home Assistant gibt es keine weiteren Geräte, die hierher passen.",
    remove: "Aus dem Plan nehmen", kinds: { tv: "Fernseher", speaker: "Lautsprecher", vacuum: "Saugroboter", mower: "Mähroboter", fan: "Ventilator", lock: "Türschloss", garage: "Garagentor", aircon: "Klimaanlage", ventilation: "Lüftungsanlage", daylight: "Helligkeitssensor", gas: "Gasmelder", co: "CO-Melder", air: "Luftqualität", weather: "Wetterstation", gauge: "Stromzähler", humidifier: "Luftbefeuchter",
      dishwasher: "Spülmaschine", washer: "Waschmaschine", dryer: "Trockner", fridge: "Kühlschrank", oven: "Herd oder Backofen", coffee: "Kaffeemaschine",
      camera: "Kamera", doorbell: "Türklingel", sprinkler: "Bewässerung", tap: "Wasserventil", charger: "Wallbox", battery: "Batteriespeicher", solar: "Solaranlage", heatpump: "Wärmepumpe", boiler: "Warmwasser" },
    runs: "Läuft", open_valve: "Wasser auf", close_valve: "Wasser zu",
    count: "{number} Geräte", dark: "Zum Weitermachen antippen",
  },
};

const HOUSE_STYLE = `
  main { max-width: none; padding: 10px 20px 20px; gap: 10px; }
  .top { display: flex; align-items: center; gap: 10px; padding: 10px 20px 0; flex-wrap: wrap; }
  .top .clock { font-size: 26px; font-weight: 600; font-variant-numeric: tabular-nums; margin: 0 10px 0 4px; line-height: 1.1; white-space: nowrap; }
  .clock span { display: block; font-size: 13px; font-weight: 500; opacity: .75; }
  .top .floors-row { flex: 1 1 auto; min-width: 0; }
  /* On a tablet everything stays in one row: the button for the full screen shows its sign only, and the floors can be swiped. */
  .top.slim { flex-wrap: nowrap; } .slim .words, .slim .space { display: none; } .slim > :not(.floors-row) { flex: none; } .slim .chip { padding: 0 14px; }
  .slim .floors-row { flex: 1 1 0; flex-wrap: nowrap; gap: 8px; overflow-x: auto; padding: 3px; scrollbar-width: none; } .slim .floors-row .chip { flex: none; }
  .top .chip { min-height: 44px; border-radius: 22px; }
  .top .chip[aria-pressed=true] { background: color-mix(in srgb, var(--primary-color) 82%, #000); border-color: color-mix(in srgb, var(--primary-color) 82%, #000); color: var(--text-primary-color, #fff); box-shadow: none; }
  .wide .work.beside { grid-template-columns: minmax(0, 1fr) 300px; gap: 20px; }
  .wide .work.beside > .side { top: 0; max-height: calc(100vh - 84px); max-height: calc(100dvh - 84px); }
  .side { display: grid; gap: 14px; align-content: start; }
  .side h2 { font-size: 18px; font-weight: 600; } .side .card { display: grid; gap: 10px; border-radius: 18px; }
  /* A whole floor always fits, so nothing is scrolled here: a plan cut to its rooms would only push a bar below it. */
  .frame { border: 0; background: none; max-height: none; border-radius: 0; padding: 10px 6px; overflow: hidden; overflow: clip; }
  /* An open room fits as well, unless its devices are too close for a finger. Then it is wider and can be swiped. */
  .frame.rolls { overflow: auto hidden; }
  .tray { display: contents; } .sheet:not(.open) { overflow: visible; }
  .sheet.open .around { fill: var(--card-background-color); fill-rule: evenodd; opacity: .74; }
  .mark.elsewhere:not(.alarm):not(.linked):not(.partner):not([aria-pressed=true]) { display: none; }
  /* Its name stands above it, beside the way back, and would only lie on the names of the devices here. */
  .sheet.open .label { display: none; }
  .crumb { min-height: 44px; } .crumb .btn { min-height: 44px; border-radius: 22px; } .crumb h2 { white-space: normal; overflow-wrap: anywhere; hyphens: auto; line-height: 1.15; }
  /* The whole house is for looking and for going in: every tap opens a floor. */
  .house, .house .mark, .house .crowd { cursor: pointer; } .house .mark .tag, .house .mark .measured { display: none; } .storey:hover .plate path { stroke: var(--primary-color); }
  .mark .dot { border-color: color-mix(in srgb, var(--primary-text-color) 18%, var(--card-background-color)); border-width: 2px; }
  .mark.square .dot { border-radius: 26%; } .mark.square .ping, .mark.square .wave { border-radius: 26%; }
  /* The name of the chosen device is always there. */
  .mark.quiet:not([aria-pressed=true]) .tag { display: none; } .sheet.open .mark.quiet .tag { display: grid; }
  .control > .row.spread { flex-wrap: nowrap; align-items: flex-start; justify-self: stretch; margin: 0; } .control > .row.spread h2 { min-width: 0; padding-top: 10px; overflow-wrap: anywhere; hyphens: auto; } .control > .row.spread .btn { flex: none; }
  .mark.away { opacity: .45; } .onoff.unsure i::after { transform: translateX(12px); } .onoff.unsure i { outline: 2px dashed var(--secondary-text-color); outline-offset: -2px; }
  /* What is hidden still wakes the house: an alarm shows its device again, without drawing the plan anew. */
  .mark.unseen:not(.alarm):not(.linked):not(.partner):not([aria-pressed=true]) { display: none; }
  .sheet.nameless .mark:not([aria-pressed=true]):not(.linked) .tag { display: none; }
  .mark.linked .dot { outline: 3px solid var(--primary-color); outline-offset: 2px; }
  .mark .several { position: absolute; top: calc(var(--size) / -2 - 5px); left: calc(var(--size) / 2 - 11px); min-width: 20px; height: 20px; padding: 0 5px; box-sizing: border-box; border-radius: 10px; background: color-mix(in srgb, var(--primary-color) 82%, #000); color: var(--text-primary-color, #fff); font-size: 12px; font-weight: 700; line-height: 20px; text-align: center; }
  .auto path.fixed { stroke: var(--primary-color); stroke-width: 4; stroke-dasharray: 10 7; opacity: 1; animation: fixed 1.1s linear infinite; } @keyframes fixed { to { stroke-dashoffset: -17; } }
  button.item { width: 100%; min-height: 44px; border: 0; padding: 0; background: none; color: inherit; font: inherit; text-align: start; cursor: pointer; } button.item:focus-visible { outline: 3px solid var(--primary-color); outline-offset: 2px; border-radius: 8px; }
  .groups { display: grid; margin: 0 -8px; }
  .group { display: flex; align-items: center; gap: 12px; width: 100%; min-height: 46px; padding: 4px 8px; border: 0; border-radius: 12px; background: none; color: inherit; font: inherit; text-align: start; cursor: pointer; }
  .group:hover { background: color-mix(in srgb, var(--primary-text-color) 6%, transparent); } .group:focus-visible { outline: 3px solid var(--primary-color); outline-offset: -2px; }
  .group ha-icon { flex: none; --mdc-icon-size: 22px; } .group > span { flex: 1; min-width: 0; overflow-wrap: anywhere; line-height: 1.25; } .group b { max-width: 55%; text-align: end; }
  .group .eye { --mdc-icon-size: 20px; color: var(--primary-color); } .group[aria-pressed=false] > :not(b) { color: var(--secondary-text-color); } .group[aria-pressed=false] > ha-icon:first-child { opacity: .6; }
  /* A group has two things to tap: the line tells what is on, the eye shows or hides it on the plan. */
  .group .fold { --mdc-icon-size: 18px; color: var(--secondary-text-color); margin-left: -8px; }
  .now .group > ha-icon:first-child { box-sizing: border-box; display: grid; place-items: center; width: 38px; height: 38px; border-radius: 50%; --mdc-icon-size: 21px; background: color-mix(in srgb, var(--primary-text-color) 8%, transparent); color: var(--secondary-text-color); }
  .now .group > span { overflow-wrap: break-word; hyphens: auto; } .now .group b { max-width: 110px; }
  .now .group:not(.on) b { font-weight: 400; color: var(--secondary-text-color); } .now .group.on > ha-icon:first-child { background: var(--tone, var(--primary-color)); color: var(--sign, var(--text-primary-color, #fff)); }
  .is-light { --tone: #ffc93c; --sign: #4a3500; } .is-cover { --tone: #4c94b8; --sign: #fff; } .is-wing { --tone: #ff9800; --sign: #3e2723; } .is-climate { --tone: #d84f14; --sign: #fff; } .is-garden { --tone: #43a047; --sign: #fff; } .is-energy { --tone: #00897b; --sign: #fff; }
  .now .group.raised { --tone: var(--bad); --sign: #fff; } .now .group.raised b { color: color-mix(in srgb, var(--bad) 80%, var(--primary-text-color)); }
  .members { display: grid; gap: 4px; margin: 0 8px 8px; padding: 10px 12px; border-radius: 12px; background: color-mix(in srgb, var(--primary-text-color) 5%, transparent); }
  .members .place { display: flex; align-items: center; justify-content: space-between; gap: 8px; min-height: 44px; margin-top: 4px; } .members .place h3 { margin: 0; min-width: 0; overflow-wrap: anywhere; hyphens: auto; }
  .members .place .btn { flex: none; min-height: 40px; padding: 0 16px; border-radius: 20px; } .members > .toggle { margin-bottom: 2px; }
  .scenes-box:empty { display: none; } .scenes { display: flex; gap: 8px; align-items: center; padding: 0 6px; }
  /* Always one row, so that the plan keeps its height: with a mouse long names are cut, the whole one is told by the button. A finger swipes the row instead. */
  .scenes .chip { min-height: 44px; border-radius: 22px; min-width: 0; } .scenes .chip ha-icon { flex: none; } .scenes .chip span { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .scenes .chip[aria-disabled=true] { opacity: .6; } .scenes .chip.done { background: var(--good, #2e7d32); border-color: var(--good, #2e7d32); color: #fff; }
  @media (pointer: coarse) { .scenes { overflow-x: auto; scrollbar-width: none; } .scenes .chip { flex: none; } }
  .scenes-box > p { margin: 6px 6px 0; color: color-mix(in srgb, var(--bad) 80%, var(--primary-text-color)); }
  .pick { display: flex; align-items: center; gap: 12px; min-height: 48px; cursor: pointer; } .pick input { flex: none; width: 22px; height: 22px; margin: 0; accent-color: var(--primary-color); }
  .pick > span { flex: 1; min-width: 0; overflow-wrap: anywhere; } .pick small { display: block; color: var(--secondary-text-color); font-size: 13px; } .pick ha-icon { flex: none; --mdc-icon-size: 22px; }
  .pick:has(input:disabled) { opacity: .5; cursor: default; }
  .asks { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; } .asks .btn { min-width: 0; padding: 0 8px; } .asks .wide { grid-column: 1 / -1; }
  .seek { display: flex; align-items: center; gap: 10px; min-height: 48px; padding: 0 14px; border-radius: 24px; border: 1px solid var(--divider-color); background: color-mix(in srgb, var(--primary-text-color) 5%, transparent); } .seek:focus-within { outline: 2px solid var(--primary-color); outline-offset: -1px; } .seek ha-icon { flex: none; --mdc-icon-size: 22px; color: var(--secondary-text-color); }
  .seek input { flex: 1; min-width: 0; min-height: 44px; padding: 0; border: 0; outline: none; background: none; color: inherit; font: inherit; font-size: 16px; }
  .matches { display: grid; gap: 8px; } .matches .item { gap: 10px; } .show { flex: none; padding: 8px 12px; border-radius: 18px; font-size: 13px; font-weight: 600; background: color-mix(in srgb, var(--primary-color) 82%, #000); color: var(--text-primary-color, #fff); }
  .looking .muted { margin: 0; } .looking h3 { margin: 4px 0 0; }
  .verdict { --mood: var(--bad); display: flex; align-items: center; gap: 14px; padding: 16px; border-radius: 18px; background: linear-gradient(135deg, color-mix(in srgb, var(--mood) 26%, transparent), color-mix(in srgb, var(--mood) 8%, transparent)); }
  .verdict.good { --mood: var(--good, #43a047); } .verdict.warn { --mood: #ef8a00; } .verdict b { display: block; font-size: 17px; line-height: 1.3; } .verdict small { display: block; margin-top: 3px; font-size: 13px; line-height: 1.35; color: var(--secondary-text-color); }
  .verdict ha-icon { flex: none; box-sizing: border-box; display: grid; place-items: center; width: 52px; height: 52px; border-radius: 50%; --mdc-icon-size: 30px; background: var(--mood); color: #fff; }
  .part { display: grid; gap: 6px; padding: 12px; border-radius: 16px; background: color-mix(in srgb, var(--tone, var(--secondary-text-color)) 9%, transparent); } .part.is-power { --tone: var(--primary-color); } .part.raised, .event.raised { --tone: var(--bad); --sign: #fff; }
  .part h3 { display: flex; align-items: center; gap: 10px; margin: 0; font-size: 15px; font-weight: 600; text-transform: none; letter-spacing: 0; color: var(--primary-text-color); } .part h3 span { flex: 1; } .part h3 b { min-width: 28px; box-sizing: border-box; padding: 3px 8px; border-radius: 14px; text-align: center; font-size: 14px; background: color-mix(in srgb, var(--primary-text-color) 10%, transparent); }
  .part h3 ha-icon, .event > ha-icon { flex: none; box-sizing: border-box; display: grid; place-items: center; width: 36px; height: 36px; border-radius: 50%; --mdc-icon-size: 20px; background: var(--tone, color-mix(in srgb, var(--primary-text-color) 10%, var(--card-background-color))); color: var(--sign, var(--primary-text-color)); } .part.is-power h3 ha-icon { color: var(--text-primary-color, #fff); }
  .names { display: flex; flex-wrap: wrap; gap: 8px; margin: 4px 0; } .names .name { min-height: 40px; max-width: 100%; padding: 6px 14px; border: 0; border-radius: 20px; font: inherit; font-size: 14px; color: inherit; text-align: start; overflow-wrap: anywhere; cursor: pointer; background: color-mix(in srgb, var(--primary-text-color) 9%, transparent); }
  .names .name:focus-visible, .event:focus-visible { outline: 3px solid var(--primary-color); outline-offset: 2px; }
  .calm { list-style: none; margin: 0; padding: 0; display: grid; } .calm li { display: flex; align-items: center; gap: 12px; min-height: 44px; } .calm li + li { border-top: 1px solid var(--divider-color); } .calm span { flex: 1; } .calm small { font-size: 14px; color: var(--secondary-text-color); } .calm ha-icon { flex: none; --mdc-icon-size: 22px; color: var(--secondary-text-color); } .calm ha-icon:last-child { color: var(--good, #43a047); }
  /* A line joins what happened, the newest on top. */
  .events { display: grid; } .event { position: relative; display: flex; align-items: center; gap: 12px; width: 100%; box-sizing: border-box; min-height: 56px; padding: 6px 0; border: 0; background: none; color: inherit; font: inherit; text-align: start; border-radius: 10px; } button.event { cursor: pointer; }
  .event + .event::before { content: ""; position: absolute; left: 17px; top: -10px; height: 20px; width: 2px; background: var(--divider-color); } .event > ha-icon { position: relative; } .event.on { --sign: var(--text-primary-color, #fff); } .event.on.is-light { --sign: #4a3500; } .event.on.is-wing { --sign: #3e2723; }
  .side .looking { container-type: inline-size; } @container (min-width: 560px) { .events { grid-template-rows: repeat(var(--rows), auto); grid-auto-flow: column; grid-auto-columns: minmax(0, 1fr); column-gap: 32px; } .events .over::before { display: none; } }
  .event > span { flex: 1; min-width: 0; overflow-wrap: anywhere; hyphens: auto; } .event b { display: block; font-weight: 600; } .event small { display: block; font-size: 13px; line-height: 1.35; color: var(--secondary-text-color); } .event.raised b { color: color-mix(in srgb, var(--bad) 80%, var(--primary-text-color)); } .event time { flex: none; font-size: 13px; color: var(--secondary-text-color); font-variant-numeric: tabular-nums; }
  /* Chosen in a list: stronger than the calm waves of a motion detector, in a colour no state has. */
  .mark.sought { z-index: 6; --call: #e91e63; } .mark.sought .dot { outline: 4px solid var(--call); outline-offset: 3px; box-shadow: 0 0 0 3px #fff, 0 0 28px 10px color-mix(in srgb, var(--call) 70%, transparent); animation: call .9s ease-in-out infinite alternate; }
  .sonar { position: absolute; left: calc(var(--size) / -2); top: calc(var(--size) / -2); width: var(--size); height: var(--size); box-sizing: border-box; border: 5px solid var(--call); border-radius: 50%; pointer-events: none; opacity: 0; animation: sonar 1.35s ease-out infinite; }
  /* The search under the finger: a sign beside it for everyone whose device cannot vibrate. */
  .feel { position: fixed; z-index: 18; left: 50%; bottom: calc(20px + env(safe-area-inset-bottom, 0px)); transform: translateX(-50%); box-sizing: border-box; width: max-content; max-width: calc(100vw - 32px); padding: 12px 18px; border-radius: 24px; background: rgb(12 18 24 / 90%); color: #fff; font-size: 15px; line-height: 1.35; text-align: center; pointer-events: none; }
  /* Where the card of the device is below the plan, the hint must not cover its buttons. */
  @media (max-width: 600px), (max-height: 500px), (max-width: 1100px) and (orientation: portrait) { .feel { bottom: auto; top: calc(8px + env(safe-area-inset-top, 0px)); } }
  .feeler { position: fixed; z-index: 19; left: 0; top: 0; display: grid; place-content: center; justify-items: center; box-sizing: border-box; width: 104px; height: 104px; margin: -52px 0 0 -52px; border: 4px solid #fff; border-radius: 50%; background: color-mix(in srgb, #d81b60 var(--near), #1565c0); color: #fff; font-size: 16px; font-weight: 600; text-align: center; line-height: 1.15; pointer-events: none; box-shadow: 0 6px 24px rgb(0 0 0 / 40%); }
  .seeking { -webkit-user-select: none; user-select: none; -webkit-touch-callout: none; }
  @keyframes sonar { from { transform: scale(1); opacity: 1; } to { transform: scale(4.5); opacity: 0; } } @keyframes call { to { scale: 1.22; } }
  .mark, .crowd { transition: opacity .3s; } .seeking .mark:not(.sought):not(.alarm), .seeking .crowd:not(.alarm) { opacity: .3; }
  @media (prefers-reduced-motion: reduce) { .sonar { display: none; } .mark.sought .dot { animation: none; } } :host([calm]) .sonar { display: none; } :host([calm]) .mark.sought .dot { animation: none; }
  /* Light grows and fades like a lamp. A room that opens fills itself. */
  .lamplight { transition: opacity 1s ease-out; } .mark .dot { transition: background-color .7s, color .7s; }
  .fitting h3 { margin: 4px 0 0; } .fitting .muted { margin: 0; }
  .mark.drives .dot ha-icon { animation: drives 2.4s ease-in-out infinite; } @keyframes drives { 25% { transform: translateX(3px) rotate(12deg); } 75% { transform: translateX(-3px) rotate(-12deg); } }
  .mark.spins .dot ha-icon { animation: turns 1.6s linear infinite; }
  .mark.plays .dot ha-icon { animation: plays .9s ease-in-out infinite alternate; } @keyframes plays { to { transform: scale(1.16); } }
  .mark.runs .dot ha-icon { animation: runs .5s linear infinite alternate; } @keyframes runs { from { transform: translateX(-.7px); } to { transform: translateX(.7px); } }
  .mark.blows .dot ha-icon { animation: blows 2.2s ease-in-out infinite; } @keyframes blows { 50% { transform: translateY(1.6px) scaleY(1.08); } }
  .mark.slides .dot ha-icon { animation: slides 1.3s ease-in-out infinite; transform-origin: left center; } .mark.slides.back .dot ha-icon { animation-direction: reverse; }
  @keyframes slides { from { transform: scaleX(.55); } to { transform: scaleX(1.1); } }
  .mark.lifts .dot ha-icon { animation: lifts 1s ease-in-out infinite alternate; } @keyframes lifts { from { transform: translateY(1.6px); } to { transform: translateY(-1.6px); } }
  .mark.daylight .dot { background: color-mix(in srgb, #ffca28 calc(85% * var(--level, 1)), var(--card-background-color)); color: #5d3a00; }
  .mark.sunny .dot ha-icon { animation: turns 16s linear infinite; }
  .mark.keys .dot ha-icon { animation: keys .55s ease-in-out infinite alternate; } @keyframes keys { from { transform: rotate(-14deg); } to { transform: rotate(14deg); } }
  .mark.stale .dot { background: #ffcc80; color: #4e342e; }
  .mark.waters .dot ha-icon { animation: waters 1.3s ease-in-out infinite alternate; } @keyframes waters { from { transform: rotate(-9deg); } to { transform: rotate(9deg); } }
  .mark.unlocked .dot { background: #ff9800; color: #3e2723; }
  .mark.red .dot { background: var(--bad); color: #fff; }
  /* The device reported what it was told, or it did not. */
  .mark.answered .dot { outline: 3px solid var(--good, #43a047); outline-offset: 2px; animation: answered 1.4s ease-out; } @keyframes answered { from { outline-offset: 0; } 40% { outline-offset: 7px; } }
  .mark.silent .dot { outline: 3px dashed #ff9800; outline-offset: 2px; }
  .toggle { min-height: 52px; border-radius: 15px; width: 100%; }
  .level { position: relative; display: block; height: 56px; border-radius: 15px; overflow: hidden; background: color-mix(in srgb, var(--primary-text-color) 12%, var(--card-background-color)); }
  .level::before { content: ""; position: absolute; inset: 0 auto 0 0; width: var(--at); background: var(--fill, #ffc93c); }
  .level b { position: absolute; left: 16px; top: 0; line-height: 56px; pointer-events: none; font-size: 17px; }
  .level.lit b { color: #4a3500; }
  .level input { position: absolute; inset: 0; width: 100%; height: 100%; min-height: 0; margin: 0; padding: 0; opacity: 0; cursor: pointer; touch-action: pan-y; }
  .level:focus-within { outline: 3px solid var(--primary-color); outline-offset: 2px; }
  .three { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; } .three .btn { min-height: 56px; border-radius: 15px; padding: 0 6px; flex-direction: column; gap: 0; font-size: 13px; }
  .degree { display: flex; align-items: center; justify-content: space-between; } .degree b { font-size: 22px; } .degree .btn { width: 56px; height: 56px; border-radius: 15px; }
  .item, .event, .control, .members .place, .now .group { hyphenate-limit-chars: 14 5 5; -webkit-hyphenate-limit-before: 5; -webkit-hyphenate-limit-after: 5; } .item small, .event small { hyphens: manual; }
  .item { display: flex; align-items: center; gap: 12px; min-height: 36px; } .item > span { flex: 1; min-width: 0; overflow-wrap: anywhere; hyphens: auto; } .item small { display: block; color: var(--secondary-text-color); font-size: 13px; line-height: 1.35; }
  .item.bad { color: color-mix(in srgb, var(--bad) 80%, var(--primary-text-color)); font-weight: 600; } .item ha-icon { flex: none; --mdc-icon-size: 22px; } .item a { display: grid; place-items: center; width: 44px; height: 44px; color: inherit; }
  .offer { display: grid; gap: 6px; } .offer select { width: 100%; } .offer + .offer { border-top: 1px solid var(--divider-color); padding-top: 10px; }
  .offer p { display: flex; gap: 8px; align-items: center; } details summary { cursor: pointer; min-height: 44px; display: flex; align-items: center; gap: 6px; font-weight: 500; list-style: none; }
  /* A flex summary loses the arrow of the browser, so it gets one of its own. */
  details summary::-webkit-details-marker { display: none; } details summary::before { content: "▸"; transition: transform .2s; } details[open] > summary::before { transform: rotate(90deg); }
  .auto { z-index: 1; } .auto path { fill: none; stroke: #a56be0; stroke-width: 3.5; stroke-dasharray: .1 9; stroke-linecap: round; vector-effect: non-scaling-stroke; opacity: .75; animation: flows 1.4s linear infinite; }
  .wire { position: absolute; z-index: 2; transform: translate(-50%, -50%); padding: 2px 8px; border-radius: 10px; background: color-mix(in srgb, var(--primary-color) 82%, #000); color: var(--text-primary-color, #fff); font-size: 12px; line-height: 1.3; white-space: nowrap; pointer-events: none; }
  .auto path.faint { opacity: .16; animation: none; } .auto path.strong { opacity: 1; stroke-width: 4.5; } @keyframes flows { to { stroke-dashoffset: -18.2; } }
  .dark { position: fixed; inset: 0; z-index: 20; border: 0; padding: 0; width: 100%; background: rgb(0 0 0 / 93%); color: #9aa7b2; display: grid; place-content: center; text-align: center; }
  .mark { -webkit-touch-callout: none; -webkit-user-select: none; user-select: none; }
  .pull { position: fixed; inset: 0; z-index: 19; display: grid; place-content: center; justify-items: center; gap: 4px; background: rgb(12 18 24 / 90%); color: #fff; text-align: center; cursor: grabbing; -webkit-user-select: none; user-select: none; animation: pulls .16s ease-out; }
  @keyframes pulls { from { opacity: 0; } }
  .pull p { margin: 0; font-size: 16px; } .pull .name { font-size: 18px; } .pull b { font-size: 46px; line-height: 1.15; font-variant-numeric: tabular-nums; } .pull .before { opacity: .85; }
  .pull .pulls { display: grid; grid-template-columns: 1fr auto 1fr; gap: 20px; margin: 12px 0; } .pull .ways { grid-column: 3; display: flex; flex-direction: column; justify-content: space-between; padding: 6px 0; text-align: start; font-weight: 500; }
  .pull .bar { grid-column: 2; position: relative; width: 124px; height: min(300px, 46vh); border-radius: 34px; overflow: hidden; background: #5b6066; box-shadow: 0 10px 34px rgb(0 0 0 / 45%); }
  .pull .bar i { position: absolute; left: 0; right: 0; bottom: 0; height: var(--at); background: linear-gradient(#ffd75e, #ffc02e); }
  .pull.heat .bar i { background: linear-gradient(#ff9a5a, #f4702c); }
  .pull.shade .bar { background: #dff1fa; } .pull.shade .bar i { bottom: auto; top: 0; height: calc(100% - var(--at)); background: repeating-linear-gradient(#6fb3d3 0 13px, #4c94b8 13px 16px); border-bottom: 5px solid #2f6f90; box-sizing: border-box; }
  .dark b { font-size: min(22vw, 180px); font-weight: 300; font-variant-numeric: tabular-nums; line-height: 1.1; translate: var(--x, 0) var(--y, 0); }
  .dark b span { font-size: .2em; font-weight: 400; }
  /* Without a plan: the rooms one beside the other, on a phone one below the other. */
  .homerooms { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(300px, 100%), 1fr)); gap: 12px; align-items: start; }
  .homeroom { display: grid; gap: 4px; padding: 8px 14px; border-radius: 18px; } .homeroom .card { padding: 12px; margin: 2px 0 8px; border-radius: 14px; }
  .homehead { display: flex; align-items: center; gap: 10px; width: 100%; min-height: 52px; padding: 0; border: 0; background: none; color: inherit; font: inherit; text-align: start; cursor: pointer; }
  .homehead span { flex: 1; min-width: 0; overflow-wrap: anywhere; } .homehead b { display: block; font-size: 17px; font-weight: 600; } .homehead small { font-size: 14px; color: var(--secondary-text-color); }
  .homehead.raised small { color: var(--error-color, #db4437); font-weight: 600; }
  .homeline { display: flex; flex-wrap: wrap; align-items: center; justify-content: flex-end; gap: 0 10px; min-height: 52px; } .homeline .item { flex: 1 1 110px; min-width: 0; width: auto; }
  .homeline.is-lit .item > ha-icon { color: #f5a700; } .homeline.is-on .item > ha-icon { color: var(--primary-color); } .homeline.bad .item { color: var(--error-color, #db4437); }
  .moves { display: flex; gap: 6px; flex: none; } .moves .btn.round { width: 44px; height: 44px; min-height: 44px; padding: 0; }
  .onoff { flex: none; width: 56px; height: 44px; padding: 6px 0; border: 0; background: none; cursor: pointer; }
  .onoff i { display: block; width: 56px; height: 32px; border-radius: 16px; padding: 4px; box-sizing: border-box; background: color-mix(in srgb, var(--primary-text-color) 30%, transparent); transition: background-color .2s; }
  .onoff i::after { content: ""; display: block; width: 24px; height: 24px; border-radius: 50%; background: #fff; box-shadow: 0 1px 3px rgb(0 0 0 / 30%); transition: transform .2s; }
  .onoff[aria-checked=true] i { background: color-mix(in srgb, var(--primary-color) 82%, #000); } .onoff[aria-checked=true] i::after { transform: translateX(24px); }
  .homehead:focus-visible, .homeline button:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; border-radius: 12px; }
  .larger { display: flex; align-items: center; gap: 12px; min-height: 48px; cursor: pointer; } .larger span { flex: 1; } .larger small { display: block; color: var(--secondary-text-color); font-size: 14px; } .larger input { flex: none; width: 24px; height: 24px; accent-color: var(--primary-color); }
  /* Read from across the room. The plan already fills the screen: its signs and names grow, what stands around it is enlarged as a whole. */
  :host([big]) .top, :host([big]) .side, :host([big]) .scenes-box, :host([big]) .crumb, :host([big]) .homerooms { zoom: ${BIG}; }
  :host([big]) .wide .work.beside { grid-template-columns: minmax(0, 1fr) ${300 * BIG}px; } :host([big]) .wide .work.beside > .side { max-height: calc((100vh - ${Math.round(84 * BIG)}px) / ${BIG}); max-height: calc((100dvh - ${Math.round(84 * BIG)}px) / ${BIG}); }
  :host([big]) .mark { --size: clamp(${32 * BIG_MARK}px, ${6 * BIG_MARK}cqw, ${50 * BIG_MARK}px); } :host([big]) .mark.home { --size: clamp(${38 * BIG_MARK}px, ${7.4 * BIG_MARK}cqw, ${60 * BIG_MARK}px); }
  :host([big]) .open .mark { --size: clamp(${34 * BIG_MARK}px, ${7 * BIG_MARK}cqw, ${58 * BIG_MARK}px); }
  :host([big]) .sheet:not(.house) .mark .tag { font-size: 15px; } :host([big]) .sheet .label:not(.middle) { font-size: clamp(14px, 2.9cqw, 26px); }
  @media (max-width: 600px) { :host([big]) .groups { grid-template-columns: 1fr; } }
  @media (prefers-reduced-motion: reduce) { .onoff i, .onoff i::after { transition: none; } .mark .dot, .mark .dot ha-icon, .auto path, .pull { animation: none !important; } }
  @media (min-width: 601px) { .stacked .groups { grid-template-columns: 1fr 1fr; gap: 2px 20px; grid-auto-flow: dense; } .stacked .members { grid-column: 1 / -1; } .stacked .asks { grid-template-columns: 2fr 1fr 1fr; } .stacked .asks .wide { grid-column: auto; } .stacked .matches { grid-template-columns: 1fr 1fr; gap: 8px 24px; } .stacked .matches > p { grid-column: 1 / -1; } }
  @media (max-width: 600px) { .top { padding: 10px 12px 0; } main { padding: 8px 12px 16px; } .top .floors-row { order: 9; flex-basis: 100%; margin: 0 -12px; padding: 3px 12px; } .top .words { display: none; } .top .chip.tool { padding: 0 12px; } .top .space { flex: 1; } }
  @media (max-width: 600px) { .groups { grid-template-columns: 1fr 1fr; gap: 4px; margin: 0 -6px; } .group { display: grid; grid-template-columns: auto 1fr auto; gap: 0 6px; padding: 6px; min-height: 56px; background: color-mix(in srgb, var(--primary-text-color) 5%, transparent); } .group > span { font-size: 14px; hyphens: auto; } .group b { max-width: none; grid-area: 2 / 2 / 3 / 4; text-align: start; font-size: 14px; }
    .groups { grid-auto-flow: dense; } .group[aria-expanded=true] { outline: 2px solid var(--primary-color); outline-offset: -2px; }
    .now .group { gap: 0 10px; min-height: 60px; } .now .group > ha-icon:first-child { grid-row: 1 / 3; align-self: center; } .now .group > span { grid-column: 2 / 4; overflow-wrap: break-word; hyphens: auto; } .now .group b { grid-area: 2 / 2 / 3 / 3; max-width: none; } .now .group .fold { grid-area: 2 / 3 / 3 / 4; margin: 0; }
    .now .group:has(b:empty) > span { grid-area: 1 / 2 / 3 / 3; align-self: center; } .now .group:has(b:empty) .fold { grid-area: 1 / 3 / 3 / 4; align-self: center; } .now .group b:empty { display: none; }
    .members { grid-column: 1 / -1; margin: 0; background: none; outline: 2px solid var(--primary-color); outline-offset: -2px; } .scenes { overflow-x: auto; padding: 2px 0; scrollbar-width: none; } .scenes .chip { flex: none; } }
`;

const canDim = ({ attributes }) => (attributes.supported_color_modes || []).some((mode) => !["onoff", "unknown"].includes(mode));
/** The brightness of a lamp in percent, 0 when it is off. */
const brightOf = ({ state, attributes }) => (state === "on" ? Math.max(1, Math.round((attributes.brightness ?? 255) / 2.55)) : 0);

const stored = (key) => {
  try {
    return window.localStorage.getItem(key);
  } catch (_) {
    // A browser that keeps nothing starts anew each time.
    return null;
  }
};

/** The first three names, and how many more there are. */
const firstOf = (names) => (names.length > 3 ? `${names.slice(0, 3).join(", ")} +${names.length - 3}` : names.join(", "));

const keep = (key, value) => {
  try {
    window.localStorage.setItem(key, value);
  } catch (_) {
    // It holds until the page is left.
  }
};

/** The page itself; the classes and helpers it builds on come from the script of the floor plan. */
/** The time and the date below it as the profile of the user wants them: "18:13", "Di., 29. Dezember" or "6:13 PM", "Tue, December 29". */
export function clockTexts(hass, at = new Date()) {
  const { language: chosen, time_format: clock, date_format: order, time_zone: zone } = hass.locale || {};
  const own = chosen || hass.language || "en";
  // The page itself speaks German or English; English puts the day first in some countries.
  let language = /^(de|en)\b/i.test(own) ? own : "en";
  if (/^en\b/i.test(language) && ["DMY", "MDY"].includes(order)) language = order === "DMY" ? "en-GB" : "en-US";
  const where = zone === "server" && hass.config?.time_zone ? { timeZone: hass.config.time_zone } : {};
  const usual = new Intl.DateTimeFormat(clock === "system" ? undefined : own, { hour: "numeric" }).resolvedOptions().hour12;
  const noon = clock === "12" || (clock !== "24" && usual);
  const say = (options) => new Intl.DateTimeFormat(language, { ...options, ...where }).format(at);
  return [say({ hour: noon ? "numeric" : "2-digit", minute: "2-digit", hourCycle: noon ? "h12" : "h23" }), say({ weekday: "short", day: "numeric", month: "long" })];
}

function define({ KIND_ICONS, OpusFloorPlanPanel, STYLE, el, icon, isCalm, isOutside, outline, sizeOf, svg }) {
  if (customElements.get("opus-house-view")) return;

  class OpusHouseView extends OpusFloorPlanPanel {
    constructor() {
      super();
      this._names = true;
      this._strengths = false;
      this._tones = ["drives", "spins", "plays", "runs", "waters", "blows", "slides", "back", "lifts", "daylight", "sunny", "keys", "stale", "unlocked", "red", "away"];
      this._automations = [];
      this._showsLines = stored(LINES_KEY) === "on";
      // Unless somebody chose it on this screen, its width decides.
      this._tagged = { on: true, off: false }[stored(NAMES_KEY)] ?? null;
      this._big = stored(BIG_KEY) === "on";
      // Without a plan the rooms are a list; which of them somebody opened or closed.
      this._planless = false;
      // The device whose switch in the list was refused; its line says so.
      this._lineRefused = null;
      this._roomsOpen = new Map();
      // Only what somebody chose on this screen; everything else is as at first.
      this._chosen = this._readGroups();
      this._offering = false;
      this._choicesFor = new Map();
      // What needs a second tap, for example to unlock a door.
      this._sure = null;
      this._refused = false;
      this._touched = Date.now();
      this._scenes = [];
      // The group whose devices are listed, and the scene that was just started.
      this._listing = null;
      this._ran = null;
      this._sceneFailed = null;
      this._choosing = false;
      this._adapting = false;
      // "check" or "past" in place of the list, and what the history told: null while it is asked, false if it did not answer.
      this._looking = null;
      // The device that was chosen in a list, while it calls from the plan.
      this._sought = null;
      this._past = null;
      this._older = false;
      this._wanted = "";
      this._matches = null;
      // What is still on its way: the lights together, and a scene. One device after the other is sent by radio.
      this._bulkBusy = false;
      this._running = null;
      // Commands of this page whose device has not reported yet, and what is just being shown about them.
      this._waits = new Map();
      this._replies = new Map();
      // For what position the moving blinds of the gateway head, by entity.
      this._goals = {};
    }

    connectedCallback() {
      super.connectedCallback();
      this.toggleAttribute("calm", isCalm());
      this._ticking = setInterval(() => this._tick(), 5000);
      this._wake = (event) => {
        this._touched = Date.now();
        this._finger = event.pointerType === "touch";
      };
      for (const type of ["pointerdown", "keydown"]) window.addEventListener(type, this._wake, true);
      this._seenAgain = () => { if (!document.hidden && this._full) this._stayOn(); };
      document.addEventListener("visibilitychange", this._seenAgain);
      if (stored(FULL_KEY) === "on") this._setFull(true, false);
    }

    disconnectedCallback() {
      super.disconnectedCallback();
      clearInterval(this._ticking);
      clearTimeout(this._holding);
      if (this._pulling) this._endPull(null);
      this._feeling?.end();
      clearTimeout(this._ranTimer);
      this._seek(null);
      for (const { timer } of [...this._waits.values(), ...this._replies.values()]) clearTimeout(timer);
      this._waits.clear();
      this._replies.clear();
      this._answers?.then((stop) => stop()).catch(() => { /* It never started, or the connection is gone. */ });
      this._answers = null;
      this._goalsHeard?.then((stop) => stop()).catch(() => { /* The same. */ });
      this._goalsHeard = null;
      this._goals = {};
      for (const type of ["pointerdown", "keydown"]) window.removeEventListener(type, this._wake, true);
      document.removeEventListener("visibilitychange", this._seenAgain);
      // The other pages get their menu back; the setting stays for the next visit.
      if (this._full) this._setFull(false, false);
    }

    get _say() {
      return this._german ? TEXTS.de : TEXTS.en;
    }

    /** Nothing but the commands of this page ever leaves it, and the question to the history. */
    _send(message) {
      if (message.type === PLAN_IMAGE) return super._send({ type: `${COMMAND}/image`, image_id: message.image_id });
      if (message.type.startsWith(`${COMMAND}/`)) return super._send(message);
      return Promise.reject(Object.assign(new Error("Not possible on this page"), { code: "not_possible" }));
    }

    // The page has no jobs of the gateway, no links and no settings.
    _followJobs() {}

    _loadLinks() {}

    _ends() {
      return new Map();
    }

    _signal() {
      return { level: "none", dbm: null };
    }

    // -- reading ------------------------------------------------------------------

    async _read() {
      clearTimeout(this._timer);
      if (!this.isConnected) return;
      this._later = Boolean(this._sending);
      if (this._later) { this._render(); return; }
      const mine = ++this._reading;
      this._fetching = true;
      let wait = REFRESH_MS;
      try {
        const answer = await this._send({ type: `${COMMAND}/get` });
        if (mine !== this._reading) return;
        this._adopt(answer);
        this._lost = this._off = false;
        this._hearGoals();
        if (answer.waiting) wait = RETRY_MS * 5;
      } catch (err) {
        if (mine !== this._reading) return;
        this._off = err?.code === "not_shown";
        // While Home Assistant starts, the commands do not exist yet.
        this._lost = !this._off && err?.code !== "unknown_command";
        if (this._off) this._gateways = null;
        else wait = RETRY_MS;
      }
      this._fetching = false;
      if (this._dragging) this._stale = true;
      // A choice or a slider under a finger stays as it is.
      else if (!this._sliding && !this._offering) this._render();
      this._timer = setTimeout(() => this._read(), wait);
      if (!this._off && !this._lost && this._sharesAutomations && Date.now() - (this._automationsAt || 0) > AUTOMATIONS_MS) this._readAutomations();
    }

    async _readAutomations() {
      this._automationsAt = Date.now();
      try {
        const { automations } = await this._send({ type: `${COMMAND}/automations` });
        // Taken back while the answer was on its way.
        if (!this._sharesAutomations) return;
        const idOf = (entity) => this._idOf(this._hass.entities?.[entity]?.device_id || entity);
        this._automations = automations.map((one) => ({ ...one,
          starts: new Set([...one.from[0].map(idOf), ...one.from[1].map((id) => this._idOf(id))]),
          acts: new Set([...one.to[0].map(idOf), ...one.to[1].map((id) => this._idOf(id))]) }));
        if (!this._dragging && !this._sliding && !this._offering) this._render();
      } catch (_) {
        // The page works without them; the next reading tries again.
        this._automationsAt = Date.now() - AUTOMATIONS_MS + REFRESH_MS;
      }
    }

    /** The plan writes all IDs in capitals. */
    _idOf(key) {
      return key.toUpperCase();
    }

    _adopt(answer) {
      this._admin = answer.admin;
      // Only administrators see them, unless one of them shows them to all.
      this._sharesAutomations = answer.automations;
      if (!this._sharesAutomations) this._automations = [];
      this._own = new Set(answer.own.map((key) => this._idOf(key)));
      this._sirens = new Set(answer.locked);
      // An older Home Assistant side of this page knows no scenes yet. While they are chosen, the list under the finger stays.
      if (!this._choosing) {
        this._scenes = (answer.scenes || []).filter((entity) => STARTED.includes(entity.split(".")[0]));
        this._keptScenes = null;
      }
      const big = (map) => Object.fromEntries(Object.entries(map).map(([key, value]) => [this._idOf(key), value]));
      const floors = answer.floors.map((floor) => ({ ...floor, places: big(floor.places) }));
      this._planless = !floors.length && answer.own.length > 0;
      // The cards ask the plans for their devices, so without one all of them are on a list.
      if (this._planless) floors.push({ id: "rooms", name: "", rooms: [], places: {} });
      const placed = [...new Set([...answer.own, ...answer.floors.flatMap((floor) => Object.keys(floor.places))])];
      this._gateways = [{ entry_id: "house", title: "", loaded: true, floors, repeaters: [], repeater_modes: {}, settable: [],
        symbols: big(answer.symbols), alarms: big(answer.alarms), heating: big(answer.heating), live: {}, devices: [] }];
      this._linked = answer.links.map(({ from, to, outputs = {}, ...about }) => ({ ...about, from: from && this._idOf(from), to: big(to), outputs: big(outputs) }));
      this._outputsOf = null;
      for (const key of placed) this._know(key);
      if (this._planless) floors[0].places = Object.fromEntries(this._gateways[0].devices.map(({ id }) => [id, [0.5, 0.5]]));
      for (const floor of floors) {
        // A device that is gone from Home Assistant leaves no empty symbol.
        for (const id of Object.keys(floor.places)) if (!this._device(id)) delete floor.places[id];
      }
    }

    /** Make a device of Home Assistant known to the plan. */
    _know(key) {
      const gateway = this._gateways[0];
      const id = this._idOf(key);
      if (gateway.devices.some((device) => device.id === id)) return;
      const about = this._named(key);
      if (!about) return;
      const own = this._own.has(id);
      if (!own) gateway.symbols[id] = this._foreignKind(key, about.name);
      gateway.devices.push({ id, key, ...about, state: "known", kind: gateway.symbols[id] });
      gateway.live[id] = { id: key };
    }

    /** The name and the room of a device, or of an entity without a device. */
    _named(key) {
      const areas = this._hass.areas || {};
      const device = this._hass.devices?.[key];
      if (device) return { name: device.name_by_user || device.name || key, area: areas[device.area_id]?.name || "" };
      const state = key.includes(".") && this._hass.states[key];
      if (!state) return null;
      return { name: state.attributes.friendly_name || key, area: areas[this._hass.entities?.[key]?.area_id]?.name || "" };
    }

    // -- devices of other integrations ----------------------------------------------

    /** The entities of a device that say or do something; settings are none of them. */
    _entitiesOf(key) {
      const entities = this._hass.entities || {};
      if (this._groupsOf !== entities) {
        this._groupsOf = entities;
        this._groups = new Map();
        for (const entity of Object.values(entities)) {
          if (entity.entity_category || entity.hidden) continue;
          const device = entity.device_id || entity.entity_id;
          if (!this._groups.has(device)) this._groups.set(device, []);
          this._groups.get(device).push(entity.entity_id);
        }
      }
      return this._groups.get(key) || (key?.includes(".") && this._hass.states[key] ? [key] : []);
    }

    /** What a device of another integration is; null for one that does not belong on a plan. */
    _foreignKind(key, name) {
      const names = this._entitiesOf(key);
      const states = names.map((entity) => this._hass.states[entity]).filter(Boolean);
      const has = (domain) => states.find((state) => state.entity_id.startsWith(`${domain}.`));
      const appliance = APPLIANCES.find(([, words]) => words.test(name));
      if (appliance && (has("switch") || has("sensor") || has("binary_sensor"))) return appliance[0];
      if (has("vacuum")) return "vacuum";
      if (has("lawn_mower")) return "mower";
      const about = `${name} ${names.map((entity) => this._hass.entities?.[entity]?.platform || "").join(" ")}`;
      if (states.some(({ entity_id: entity, attributes }) => entity.startsWith("event.") && attributes.device_class === "doorbell") || /klingel|doorbell/i.test(name)) return "doorbell";
      if (has("camera")) return "camera";
      const valve = has("valve");
      if (valve && !isGas(valve)) return WATERING.test(about) || GARDEN.test(about) ? "sprinkler" : "tap";
      if (has("water_heater")) return "boiler";
      const power = states.some(({ entity_id: entity, attributes }) => entity.startsWith("sensor.") && attributes.device_class === "power");
      const named = NAMED.find(([, words]) => words.test(about));
      // A garden lamp with a solar cell is a lamp, an air conditioner with an inverter an air conditioner.
      if (named && !(named[0] === "solar" && (has("light") || has("climate"))) && (power || has("sensor") || has("binary_sensor"))) return named[0];
      if (states.some(({ entity_id: entity, attributes }) => entity.startsWith("sensor.") && attributes.device_class === "energy_storage") || (STORAGE.test(name) && power)) return "battery";
      if (has("alarm_control_panel") || has("siren")) return "siren";
      if (has("lock")) return "lock";
      const player = has("media_player");
      if (player) return player.attributes.device_class === "tv" || /\btv\b|fernseh|television/i.test(name) ? "tv" : "speaker";
      const climate = has("climate");
      if (climate) return (climate.attributes.hvac_modes || []).includes("cool") || COOLING.test(about) ? "aircon" : "climate";
      if (VENTING.test(about) && has("fan")) return "ventilation";
      if (has("fan")) return "fan";
      if (has("humidifier")) return "humidifier";
      const cover = has("cover");
      if (cover) return GUARDED.includes(cover.attributes.device_class) ? "garage" : "cover";
      if (has("light")) return "light";
      const output = has("switch");
      if (output) return output.attributes.device_class === "outlet" || SOCKET.test(name) ? "plug" : "switch";
      for (const state of states) {
        const kind = state.entity_id.startsWith("binary_sensor.") && SENSOR_KINDS[state.attributes.device_class];
        // The rain sensor of an irrigation is wet without any water in the house. A detector in the garden house is not one.
        if (kind && !(kind === "leak" && WATERING.test(about))) return kind;
      }
      // A ventilation system may come with its sensors only. A window contact for airing was told above.
      if (VENTING.test(about) && (has("sensor") || has("binary_sensor"))) return "ventilation";
      const measures = (...classes) => states.some(({ entity_id: entity, attributes }) => entity.startsWith("sensor.") && classes.includes(attributes.device_class));
      // A sensor that only tells how bright it is shows the sky; with a thermometer it stays a thermometer.
      if (has("weather")) return "weather";
      if (measures(...AIR.map(([name]) => name))) return "air";
      if (measures("illuminance", "irradiance") && !measures("temperature", "humidity")) return "daylight";
      // What only counts electricity: a meter in the cabinet or a clamp around a cable.
      if (measures("power") && !measures("temperature", "humidity")) return "gauge";
      return measures("temperature", "humidity") ? "temperature" : null;
    }

    /** What could be added: devices of other integrations without a place. */
    get _waiting() {
      const { areas = {}, devices = {}, entities = {} } = this._hass;
      const placed = new Set(this._gateway.floors.flatMap((floor) => Object.keys(floor.places)));
      const found = Object.values(devices).filter(({ id, entry_type: type }) => (type !== "service" || this._entitiesOf(id).some((entity) => entity.startsWith("weather."))) && !this._own.has(this._idOf(id))).map(({ id }) => id);
      // Without a device only what is in a room: groups and helpers would be there twice.
      found.push(...Object.values(entities).filter((entity) => !entity.device_id && entity.area_id && areas[entity.area_id] && !entity.hidden && !entity.entity_category
        && (entity.entity_id.split(".")[0] in ACTIONS)).map((entity) => entity.entity_id));
      return found.filter((key) => !placed.has(this._idOf(key))).map((key) => {
        const { name, area } = this._named(key) || {};
        return name ? { id: this._idOf(key), key, name, room: area, kind: this._foreignKind(key, name) } : null;
      }).filter((device) => device?.kind).sort((a, b) => a.name.localeCompare(b.name, this._german ? "de" : "en", { numeric: true }));
    }

    _deviceOf(entity) {
      return entity.device_id || entity.entity_id;
    }

    _isOwn(entity) {
      const id = this._idOf(this._deviceOf(entity));
      return super._isOwn(entity) || (!this._own?.has(id) && Boolean(this._gateways?.[0].live[id]));
    }

    /** Also what has no entry in the registry, for example a lamp from the configuration file: it is switched and counted all the same. */
    _outputs() {
      const fresh = this._outputsOf !== this._hass.entities;
      const found = super._outputs();
      if (!fresh) return found;
      for (const { id: key } of Object.values(this._gateway?.live || {})) {
        if (!key.includes(".") || this._outputsOf[key]) continue;
        this._ownOf.set(key, [{ entity_id: key }]);
        found.set(key, { outputs: /^(light|switch|cover)\./.test(key) ? [key] : [], alarms: key.startsWith("binary_sensor.") ? [key] : [], enabled: true });
      }
      return found;
    }

    _kind(id) {
      const kind = this._gateway.symbols?.[id];
      return kind in MORE_ICONS ? kind : super._kind(id);
    }

    _isLamp(id) {
      const found = this._outputs().get(this._gateway.live[id]?.id);
      return Boolean(found?.outputs.some((entity) => entity.startsWith("light.")));
    }

    _isAwning(id) {
      return !this._own.has(id) && this._statesOf(id, "cover").some(({ attributes }) => attributes.device_class === "awning");
    }

    _iconOf(id) {
      const kind = this._kind(id);
      if (kind in MORE_ICONS) return MORE_ICONS[kind];
      if (kind === "cover" && this._isAwning(id)) return "mdi:awning-outline";
      if (kind === "switch") {
        if (this._isLamp(id)) return KIND_ICONS.light;
        if (SOCKET.test(this._nameOf(id))) return KIND_ICONS.plug;
      }
      return super._iconOf(id);
    }

    /** Also devices of other integrations and the scenes. */
    _watched() {
      const live = Object.values(this._gateways?.[0]?.live || {});
      return [...super._watched(), ...live.flatMap(({ id: key }) => [key, ...this._entitiesOf(key)]), ...this._scenes, this._sceneFailed].filter(Boolean);
    }

    _changed(before, now) {
      // Scenes are chosen from everything there is.
      return super._changed(before, now) || (this._choosing && before.states !== now.states);
    }

    _statesOf(id, domain) {
      const key = this._gateway.live[id]?.id;
      return key ? this._entitiesOf(key).filter((entity) => !domain || entity.startsWith(`${domain}.`)).map((entity) => this._hass.states[entity]).filter(Boolean) : [];
    }

    /** Of a device of another integration only the device itself counts: it may have nothing but a camera. */
    _isDisabled(id) {
      if (this._own.has(id)) return super._isDisabled(id);
      return Boolean(this._hass.devices?.[this._gateway.live[id]?.id]?.disabled_by);
    }

    _liveOf(id) {
      if (this._isDisabled(id)) return this._disabledLive();
      const kind = this._kind(id);
      const states = this._statesOf(id);
      // While Home Assistant starts, a device of the gateway has no states yet.
      const missing = states.length ? states.every(({ state }) => state === "unavailable") : this._own.has(id) && this._entitiesOf(this._gateway.live[id]?.id).length > 0;
      if (missing) return { tone: "away", level: 1, text: this._say.away, icon: null };
      const told = (state) => this._stateText(state);
      const of = (domain) => states.find((state) => state.entity_id.startsWith(`${domain}.`));
      if (kind === "siren" && !this._own.has(id)) {
        const siren = of("alarm_control_panel") || of("siren");
        if (!siren || !this._isKnown(siren.entity_id)) return this._unsureLive("mdi:alarm-light-outline");
        const raised = siren.state === "triggered" || (siren.entity_id.startsWith("siren.") && siren.state === "on");
        return raised ? { tone: "alarm siren", level: 1, text: this._say.raised, icon: "mdi:alarm-light", alarm: true } : { tone: "", level: 1, text: told(siren), icon: "mdi:alarm-light-outline" };
      }
      const flag = (name) => states.some(({ entity_id: entity, attributes, state: value }) => entity.startsWith("binary_sensor.") && attributes.device_class === name && value === "on");
      // One detector can watch for smoke and gas at once: whatever it finds is the alarm, no matter as what it is shown.
      const danger = !this._own.has(id) && DANGERS.some(([one]) => one === kind) && DANGERS.find(([, classes]) => classes.some(flag))?.[0];
      if (danger) return { tone: `alarm${danger === "smoke" ? " smoke" : ""}`, level: 1, text: danger === "smoke" ? this._texts.live.smoke : this._say[danger], icon: null, alarm: true, danger };
      if (!(kind in MORE_ICONS)) {
        const said = super._liveOf(id);
        const goal = said?.slats && this._headsFor(id);
        const now = goal ? { ...said, text: goal } : said;
        // An awning is a blind to Home Assistant, but not a shutter to the eye.
        if (!now || !this._isAwning(id)) return now;
        // It does not go up and down either: on its way it slides out and back.
        if (now.slats) return { ...now, slats: false, icon: "mdi:awning-outline", tone: now.tone.includes("upward") ? "on slides" : "on slides back" };
        return String(now.icon).startsWith("mdi:window-shutter") ? { ...now, icon: "mdi:awning-outline" } : now;
      }
      const watts = () => {
        const power = states.find(({ entity_id: entity, attributes, state: value }) => entity.startsWith("sensor.") && attributes.device_class === "power" && Number.isFinite(Number(value)));
        // Kilowatts count as much as watts.
        return power ? { power, watts: Math.abs(Number(power.state)) * (power.attributes.unit_of_measurement === "kW" ? 1000 : 1) } : null;
      };
      if (kind === "camera") {
        const camera = of("camera");
        // Somebody in the picture is worth a wave; a camera that just records is not.
        const person = states.some(({ entity_id: entity, state: value }) => entity.startsWith("binary_sensor.") && /person/i.test(entity) && value === "on");
        return camera ? { tone: person ? "senses" : "", level: 1, text: told(camera), icon: null, waves: person } : null;
      }
      // Somebody at the door is no ring; only the bell itself counts, for a minute after the press.
      const pressed = states.some(({ entity_id: entity, attributes, state: value }) => entity.startsWith("event.") && attributes.device_class === "doorbell" && Date.now() - Date.parse(value) < 60000);
      if (kind === "doorbell") return pressed || flag("sound") || states.some(({ entity_id: entity, state: value }) => entity.startsWith("binary_sensor.") && /ring|klingel|doorbell/i.test(entity) && value === "on")
        ? { tone: "on plays", level: 1, text: "", icon: null, on: true } : { tone: "", level: 1, text: "", icon: null };
      if (["sprinkler", "tap"].includes(kind)) {
        const valve = of("valve");
        const open = valve && ["open", "opening"].includes(valve.state);
        if (valve && !this._isKnown(valve.entity_id)) return this._unsureLive();
        return valve ? { tone: open ? "on waters" : "", level: 1, text: told(valve), icon: null, on: open } : null;
      }
      if (["gas", "co"].includes(kind)) {
        const sensor = states.find(({ entity_id: entity, attributes }) => entity.startsWith("binary_sensor.") && attributes.device_class === (kind === "gas" ? "gas" : "carbon_monoxide"));
        return sensor && this._isKnown(sensor.entity_id) ? { tone: "", level: 1, text: told(sensor), icon: null } : this._unsureLive();
      }
      if (kind === "air") {
        // The worst of its values decides; a good one beside it does not make the air better.
        const read = AIR.map(([name, stale, bad]) => {
          const sensor = states.find(({ entity_id: entity, attributes, state: value }) => entity.startsWith("sensor.") && attributes.device_class === name && Number.isFinite(Number(value)));
          return sensor ? { sensor, grade: Number(sensor.state) >= bad ? 2 : Number(sensor.state) >= stale ? 1 : 0 } : null;
        }).filter(Boolean);
        if (!read.length) return null;
        const worst = read.reduce((most, one) => (one.grade > most.grade ? one : most));
        return { tone: ["", "stale", "unlocked"][worst.grade], level: 1, text: [this._say[["fresh", "stale", "bad"][worst.grade]], told(worst.sensor)].join(", "), icon: null };
      }
      if (kind === "weather") {
        const sky = of("weather");
        if (!sky) return null;
        const degrees = Number.isFinite(sky.attributes.temperature) ? `${this._number(sky.attributes.temperature)}°` : "";
        const tone = sky.state === "sunny" ? "daylight sunny" : ["rainy", "pouring", "lightning-rainy", "snowy-rainy"].includes(sky.state) ? "waters" : "";
        return { tone, level: 1, text: [told(sky), degrees].filter(Boolean).join(", "), icon: `mdi:weather-${SKIES[sky.state] || sky.state}` };
      }
      if (["charger", "battery", "solar", "heatpump", "gauge"].includes(kind)) {
        const found = watts();
        const said = kind === "charger" ? states.some(({ entity_id: entity, state: value }) => entity.startsWith("sensor.") && CHARGING.test(value)) : kind === "heatpump" && flag("running");
        const works = said || Boolean(found && found.watts > (kind === "heatpump" ? 100 : 10));
        const text = found ? told(found.power) : "";
        // A heat pump runs like an appliance; the others let energy flow.
        return { tone: works ? (kind === "heatpump" ? "on runs" : "draws") : "", level: 1, text: works && kind === "heatpump" ? [this._say.runs, text].filter(Boolean).join(", ") : text, icon: null, on: works };
      }
      if (kind === "ventilation" && !of("fan")) {
        const found = watts();
        const works = flag("running") || Boolean(found && found.watts > 5);
        return { tone: works ? "on spins" : "", level: 1, text: found ? told(found.power) : "", icon: null, on: works };
      }
      if (kind === "daylight") {
        const sensor = states.find(({ entity_id: entity, attributes, state: value }) => entity.startsWith("sensor.") && ["illuminance", "irradiance"].includes(attributes.device_class) && Number.isFinite(Number(value)));
        if (!sensor) return null;
        // A weather station counts the sun in W/m²: full sun is about 1000 of them, or 120 000 lx.
        const lux = Math.max(0, Number(sensor.state)) * (sensor.attributes.device_class === "irradiance" ? 120 : 1);
        const [, sky] = DAYLIGHT.find(([below]) => lux < below);
        // The eye counts light in steps of ten, so the colour does too: full at 100 000 lx.
        return { tone: lux < 10 ? "" : lux < 10000 ? "daylight" : "daylight sunny", level: Math.min(1, Math.max(0.15, Math.log10(lux + 1) / 5)), text: told(sensor), icon: sky };
      }
      if (kind === "boiler") {
        const heater = of("water_heater");
        const degrees = heater && Number.isFinite(heater.attributes.current_temperature) ? `${this._number(heater.attributes.current_temperature)}°` : "";
        return heater ? { tone: "", level: 1, text: [told(heater), degrees].filter(Boolean).join(", "), icon: null } : null;
      }
      const state = { tv: of("media_player"), speaker: of("media_player"), vacuum: of("vacuum"), mower: of("lawn_mower"), fan: of("fan"), ventilation: of("fan"), lock: of("lock"),
        aircon: of("climate"), humidifier: of("humidifier"), garage: of("cover") }[kind];
      const plain = (one, tone, on = Boolean(tone)) => ({ tone, level: 1, text: told(one), icon: null, on });
      if (!state) {
        // An appliance: it runs while it draws power or says so.
        const power = watts();
        // A contact that is on, for example for a door or a water tank, does not tell that it runs.
        const said = states.find(({ entity_id: entity, attributes, state: value }) => (entity.startsWith("sensor.") ? RUNNING.test(value)
          : entity.startsWith("binary_sensor.") && value === "on" && (["running", "power"].includes(attributes.device_class) || RUNS.test(entity))));
        const output = of("switch");
        const runs = power ? power.watts > 5 : Boolean(said);
        if (runs) return { tone: "on runs", level: 1, text: this._say.runs, icon: null, on: true };
        if (output && !this._isKnown(output.entity_id)) return this._unsureLive();
        return output ? plain(output, output.state === "on" ? "on" : "") : power ? { tone: "", level: 1, text: told(power.power), icon: null } : null;
      }
      const value = state.state;
      // Other entities of the device may still answer; this one tells nothing.
      const silent = { lock: "mdi:lock-question", garage: "mdi:garage-variant" }[kind] || null;
      if (value === "unavailable") return { tone: "away", level: 1, text: this._say.away, icon: silent };
      if (value === "unknown") return this._unsureLive(silent);
      if (["tv", "speaker"].includes(kind)) return plain(state, value === "playing" ? "on plays" : ["off", "standby", "idle", "unknown"].includes(value) ? "" : "on");
      if (["vacuum", "mower"].includes(kind)) return plain(state, ["cleaning", "returning", "mowing"].includes(value) ? "on drives" : "");
      if (["fan", "ventilation"].includes(kind)) return plain(state, value === "on" ? "on spins" : "");
      if (kind === "lock") {
        // A bolt that does not get home is the one thing here that is wrong, so it is red.
        if (value === "jammed") return { ...plain(state, "on red"), icon: "mdi:lock-alert" };
        if (["locking", "unlocking"].includes(value)) return { ...plain(state, "unlocked keys"), icon: "mdi:lock-clock" };
        if (["open", "opening"].includes(value)) return { ...plain(state, "unlocked"), icon: "mdi:door-open" };
        return { ...plain(state, value === "locked" ? "" : "unlocked"), icon: value === "locked" ? "mdi:lock" : "mdi:lock-open-variant" };
      }
      if (kind === "garage" && ["opening", "closing"].includes(value)) return { ...plain(state, "unlocked lifts"), icon: "mdi:garage-open" };
      if (kind === "garage") return { ...plain(state, value === "closed" ? "" : "unlocked"), icon: value === "closed" ? "mdi:garage" : "mdi:garage-open" };
      if (kind === "aircon") {
        const { current_temperature: now, temperature } = state.attributes;
        const degrees = [now, temperature].filter(Number.isFinite).map((number) => `${this._number(number)}°`).join(" → ");
        // Cold air falls out of it while it works.
        const works = state.attributes.hvac_action ? !["off", "idle"].includes(state.attributes.hvac_action) : !["off", "unknown", "unavailable"].includes(value);
        return { ...plain(state, works ? "on blows" : value === "off" || value === "unknown" ? "" : "on"), text: [told(state), degrees].filter(Boolean).join(", ") };
      }
      return plain(state, value === "on" ? "on" : "");
    }

    _number(value) {
      return new Intl.NumberFormat(this._german ? "de" : "en", { maximumFractionDigits: 1 }).format(value);
    }

    // -- switching ------------------------------------------------------------------

    /** Whether an alarm system hangs on it, also as a member of a group or of a group in a group. */
    _protected(entity, seen = new Set()) {
      if (this._sirens.has(entity)) return true;
      seen.add(entity);
      const members = this._hass.states[entity]?.attributes.entity_id;
      return Array.isArray(members) && members.some((member) => !seen.has(member) && this._protected(member, seen));
    }

    /** What of a device can be switched here. Never what an alarm system hangs on. */
    _switchable(id) {
      if (this._kind(id) === "siren" && !this._own.has(id)) return [];
      return this._statesOf(id).filter((state) => state.entity_id.split(".")[0] in ACTIONS && !this._protected(state.entity_id) && !isGas(state));
    }

    async _act(state, action, data = {}, chosen = this._selected) {
      const { entity_id: entity } = state;
      const [domain] = entity.split(".");
      const known = this._switchable(chosen || "").some((one) => one.entity_id === entity);
      if (!known || !ACTIONS[domain]?.includes(action) || this._protected(entity)) return;
      this._sure = null;
      this._refused = false;
      this._lineRefused = null;
      // The tap was taken. Whether the device did it, its symbol tells.
      this._buzz("light");
      this._expect(chosen, entity, action, data);
      try {
        await this._hass.callService(domain, action, data, { entity_id: entity }, false);
      } catch (_) {
        // The page says so, and Home Assistant logs a failed action itself.
        this._buzz("failure");
        this._forget(entity);
        // Somebody may look at another device by now, and that one refused nothing.
        this._refused = this._selected === chosen;
        if (this._planless && !this._refused) this._lineRefused = chosen;
      }
      this._refresh(true);
    }

    /** Remember what a device of the gateway should report after a command. It is never sent again. */
    _expect(id, entity, action, { position } = {}) {
      this._forget(entity);
      this._hush(id);
      const [domain] = entity.split(".");
      const done = domain === "cover"
        ? { open_cover: ({ attributes }) => attributes.current_position >= 100 - NEAR, close_cover: ({ attributes }) => attributes.current_position <= NEAR,
          set_cover_position: ({ attributes }) => Math.abs(attributes.current_position - position) <= NEAR }[action]
        : ["light", "switch"].includes(domain) ? { turn_on: ({ state }) => state === "on", turn_off: ({ state }) => state === "off" }[action] : null;
      if (!done || !this._own.has(id)) return;
      this._listen();
      const wait = { id, done, finger: this._finger, answered: false, cover: domain === "cover" };
      // A blind may have stopped on its way, and somebody else may have moved it: nothing is said then.
      wait.timer = setTimeout(() => (wait.answered && !wait.cover ? this._tell(entity, false) : this._forget(entity)), wait.cover ? BLIND_MS : WAIT_MS);
      this._waits.set(entity, wait);
    }

    _forget(entity) {
      clearTimeout(this._waits.get(entity)?.timer);
      this._waits.delete(entity);
    }

    /** Asked for with the first command, and only once. The gateway sends nothing for it. */
    _listen() {
      if (this._answers) return;
      const answers = this._answers = this._hass.connection.subscribeMessage(({ entities, answered }) => {
        for (const entity of entities) {
          const wait = this._waits.get(entity);
          if (!wait) continue;
          if (!answered) { this._tell(entity, false); continue; }
          wait.answered = true;
          // The new state follows this message.
          setTimeout(() => this._check(), 250);
        }
      }, { type: `${COMMAND}/answers` });
      answers.catch(() => {
        // Without it the page works as before; the next command tries again.
        if (this._answers === answers) this._answers = null;
      });
    }

    /** Hear for what position a blind heads. It also changes when somebody else sends it on. */
    _hearGoals() {
      if (this._goalsHeard) return;
      const aims = this._goalsHeard = this._hass.connection.subscribeMessage(({ goals }) => {
        this._goals = goals;
        this._showLive();
      }, { type: `${COMMAND}/goals` });
      aims.catch(() => {
        // Without it the page only says up or down; the next reading tries again.
        if (this._goalsHeard === aims) this._goalsHeard = null;
      });
    }

    /** "Moving to 39 %" for blinds that are on their way to one position, else null. */
    _headsFor(id) {
      const goals = new Set(this._statesOf(id, "cover").filter(({ state }) => ["opening", "closing"].includes(state)).map(({ entity_id: entity }) => this._goals[entity]));
      const [percent] = goals;
      return goals.size === 1 && percent !== undefined ? this._fill(this._say.heads_for, { percent }) : null;
    }

    /** Before its device reported, a state is only what Home Assistant expects. */
    _check() {
      for (const [entity, { answered, done }] of [...this._waits]) {
        const state = this._hass.states[entity];
        if (answered && state && done(state)) this._tell(entity, true);
      }
    }

    /** Seen by everybody, felt where a finger gave the command. */
    _tell(entity, good) {
      const { id, finger } = this._waits.get(entity);
      this._forget(entity);
      this._hush(id);
      if (finger && !document.hidden) window.dispatchEvent(new CustomEvent("haptic", { detail: good ? "success" : "warning" }));
      this._replies.set(id, { good, timer: setTimeout(() => { this._hush(id); this._showLive(); this._refresh(true); }, good ? GOOD_MS : SILENT_MS) });
      this._showLive();
      this._refresh(true);
    }

    _hush(id) {
      clearTimeout(this._replies.get(id)?.timer);
      this._replies.delete(id);
    }

    /** The lamps of a device that are on and can be switched off here. A socket is never among them. */
    _lit(id) {
      return this._groupOf(id) === "light" ? this._switchable(id).filter(({ entity_id: entity, state }) => entity.startsWith("light.") && state === "on") : [];
    }

    /** The room of a lamp. Each of two lamps at one device may have its own in Home Assistant. */
    _roomOf(id, entity) {
      return this._hass.areas?.[this._hass.entities?.[entity]?.area_id]?.name || this._device(id)?.area || "";
    }

    /** What is on at a device, with the room: two lamps at one device count as two. */
    _lampsOf(id) {
      const lit = this._lit(id);
      if (!lit.length) return [{ id, part: null, room: this._device(id)?.area || "" }];
      const apart = this._switchable(id).filter(({ entity_id: entity }) => entity.startsWith("light.")).length > 1;
      return lit.map(({ entity_id: entity }) => ({ id, part: apart ? entity : null, room: this._roomOf(id, entity) }));
    }

    /** Switch off the lamps of these devices with one action, for the house or only those of a room. */
    async _lightsOff(ids, room = null) {
      const lit = ids.flatMap((id) => this._lit(id).filter(({ entity_id: entity }) => room === null || this._roomOf(id, entity) === room));
      const entities = [...new Set(lit.map(({ entity_id: entity }) => entity))];
      if (!entities.length || this._bulkBusy) return;
      this._bulkRefused = false;
      this._bulkBusy = true;
      this._refresh(true);
      this._buzz("light");
      try {
        await this._hass.callService("light", "turn_off", {}, { entity_id: entities }, false);
      } catch (_) {
        // The page says so, and Home Assistant logs a failed action itself.
        this._buzz("failure");
        this._bulkRefused = true;
      }
      this._bulkBusy = false;
      this._refresh(true);
    }

    /** Whether the window of Home Assistant may be opened for this: not where it would switch what this page protects. */
    _mayShowMore(state) {
      if (!state || state.state === "unavailable" || this._protected(state.entity_id) || isGas(state)) return false;
      const [domain] = state.entity_id.split(".");
      return !NO_MORE.includes(domain) && !(domain === "cover" && GUARDED.includes(state.attributes.device_class));
    }

    /** What tells most about a device that has nothing to switch. Never a button or the like: its window would press it, perhaps to open a gate. */
    _mainState(id) {
      if (this._kind(id) === "siren") return null;
      const order = ["camera", "weather", "sensor", "binary_sensor", "event"];
      const rank = ({ entity_id: entity }) => order.indexOf(entity.split(".")[0]);
      const states = this._statesOf(id).filter((state) => rank(state) >= 0 && this._mayShowMore(state));
      return states.sort((a, b) => rank(a) - rank(b))[0] || null;
    }

    /** A state in the words of Home Assistant; a number and its unit stay on one line. */
    _stateText(state) {
      return (this._hass.formatEntityState?.(state) || state.state).replace(/(\d) (?=\D{1,5}$)/, "$1\u00a0");
    }

    /** What a detector reports while there is no alarm, in the words of Home Assistant. */
    _calmText(id) {
      const state = this._mainState(id);
      if (!state?.entity_id.startsWith("binary_sensor.") || !HAZARDS.includes(state.attributes.device_class)) return null;
      return el("p", {}, this._stateText(state));
    }

    /** Open the window Home Assistant has for every entity: colour, slats, mode, picture, history. */
    _showMore(entity) {
      this.dispatchEvent(new CustomEvent("hass-more-info", { bubbles: true, composed: true, detail: { entityId: entity } }));
    }

    /** Close that window again. Home Assistant has no event for it; without its window nothing happens. */
    _closeMore() {
      document.querySelector("home-assistant")?.shadowRoot?.querySelector("ha-more-info-dialog")?.closeDialog?.();
    }

    _moreButton(state) {
      if (!this._mayShowMore(state) || this._offering) return null;
      const words = this._say;
      const { entity_id: entity, attributes } = state;
      const [domain] = entity.split(".");
      const features = attributes.supported_features || 0;
      const text = domain === "camera" ? words.more_picture
        : domain === "light" && (attributes.supported_color_modes || []).some((mode) => COLOURS.includes(mode)) ? words.more_colour
          : domain === "cover" && features & 128 ? words.more_slats
            : domain === "climate" ? words.more_mode
              : domain === "media_player" && features & 2048 ? words.more_source : words.more;
      const node = this._button("btn toggle more", domain === "camera" ? "mdi:cctv" : "mdi:dots-horizontal-circle-outline", text, () => this._showMore(entity));
      node.dataset.focus = `more ${entity}`;
      return node;
    }

    /** The devices of a room come up one after the other when it opens, never when it is only drawn anew. */
    _openRoom(key) {
      super._openRoom(key);
      if (key === null || isCalm()) return;
      const marks = [...this._frame?.querySelectorAll(".mark") || []].sort((a, b) => Number.parseFloat(a.style.left) - Number.parseFloat(b.style.left));
      marks.forEach((mark, at) => [...mark.children].forEach((part) => part.animate([{ opacity: 0, scale: 0.6 }, { opacity: 1, scale: 1 }],
        { delay: 120 + at * Math.min(60, 400 / marks.length), duration: 260, easing: "cubic-bezier(.2, .8, .2, 1)", fill: "backwards" })));
    }

    // -- scenes ---------------------------------------------------------------------

    /** The scenes that still exist, as Home Assistant tells them. */
    _sceneStates() {
      return this._scenes.map((entity) => this._hass.states[entity]).filter((state) => state && state.state !== "unavailable");
    }

    _sceneRow() {
      const words = this._say;
      const scenes = this._offering ? [] : this._sceneStates();
      if (!scenes.length) return [];
      const failed = this._sceneFailed && this._hass.states[this._sceneFailed];
      return [el("div", { className: "scenes", role: "group", "aria-label": words.scenes }, ...scenes.map((state) => {
        const done = this._ran === state.entity_id;
        const name = state.attributes.friendly_name || state.entity_id;
        const sign = done ? "mdi:check" : this._running === state.entity_id ? "mdi:timer-sand" : state.attributes.icon || (state.entity_id.startsWith("script.") ? "mdi:script-text-play-outline" : "mdi:palette-outline");
        const node = this._button(`chip${done ? " done" : ""}`, sign, el("span", {}, name), () => this._runScene(state.entity_id), { title: name, "aria-disabled": String(Boolean(this._running)) });
        node.dataset.focus = `scene ${state.entity_id}`;
        return node;
      })), failed && el("p", { role: "alert" }, this._fill(words.scene_failed, { name: failed.attributes.friendly_name || failed.entity_id }))].filter(Boolean);
    }

    /** Draw the row of the scenes anew, without the plan. */
    _showScenes() {
      if (!this._scenesNode?.isConnected) return;
      const focus = this.shadowRoot.activeElement?.dataset.focus;
      const before = this._scenesNode.childElementCount > 0;
      const parts = this._sceneRow();
      this._scenesNode.replaceChildren(...parts);
      // The plan is as high as the row leaves it.
      if (before !== parts.length > 0) { this._render(); return; }
      if (focus?.startsWith("scene ")) [...this._scenesNode.querySelectorAll("[data-focus]")].find((node) => node.dataset.focus === focus)?.focus({ preventScroll: true });
    }

    /** Start a scene or script an administrator chose. Home Assistant decides whether this user may. */
    async _runScene(entity) {
      const [domain] = entity.split(".");
      if (!this._scenes.includes(entity) || !STARTED.includes(domain)) return;
      // A second tap must not send everything once more.
      if (this._running) return;
      clearTimeout(this._ranTimer);
      this._running = entity;
      this._ran = this._sceneFailed = null;
      this._showScenes();
      try {
        this._buzz("light");
        await this._hass.callService(domain, "turn_on", {}, { entity_id: entity }, false);
        this._ran = entity;
      } catch (_) {
        // The page says so under the buttons, and Home Assistant logs a failed action itself.
        this._buzz("failure");
        this._ran = null;
        this._sceneFailed = entity;
      }
      this._running = null;
      this._showScenes();
      // An error stays longer, it has to be read, but not for good.
      this._ranTimer = setTimeout(() => { this._ran = this._sceneFailed = null; this._showScenes(); }, this._ran ? SCENE_MS : SCENE_MS * 4);
    }

    _choose() {
      this._choosing = !this._choosing;
      this._adapting = false;
      this._selected = null;
      this._scenesUnsaved = false;
      this._render();
    }

    async _setScenes(scenes) {
      this._keptScenes ??= this._scenes;
      this._scenes = scenes;
      this._scenesUnsaved = false;
      this._refresh(true);
      this._showScenes();
      // One after the other, so that the last tick is what is kept.
      const send = async () => {
        await this._send({ type: `${COMMAND}/scenes`, scenes });
        this._keptScenes = scenes;
      };
      // A tick that failed does not keep the next one from being sent.
      const mine = this._savingScenes = (this._savingScenes || Promise.resolve()).then(send, send);
      try {
        await mine;
      } catch (_) {
        // The command is in the debug log; here the list goes back to what is kept.
        if (this._scenes !== scenes) return;
        this._scenes = this._keptScenes;
        this._scenesUnsaved = true;
        this._refresh(true);
        this._showScenes();
      }
    }

    /** Which scenes and scripts get a button; only administrators come here. */
    _sceneCard() {
      const words = this._say;
      const nameOf = (state) => state.attributes.friendly_name || state.entity_id;
      const all = Object.values(this._hass.states).filter(({ entity_id: entity }) => STARTED.includes(entity.split(".")[0]) && /^[a-z]+\.[a-z0-9_]+$/.test(entity) && (this._scenes.includes(entity) || !this._hass.entities?.[entity]?.hidden))
        .sort((a, b) => nameOf(a).localeCompare(nameOf(b), this._german ? "de" : "en", { numeric: true }));
      const chosen = this._scenes.filter((entity) => all.some((state) => state.entity_id === entity));
      const full = chosen.length >= MOST_SCENES;
      return el("div", { className: "card" }, el("h2", {}, words.scenes_title), el("p", { className: "muted" }, this._fill(words.scenes_text, { number: MOST_SCENES })),
        all.length > 0 && el("p", { role: "status" }, el("b", {}, this._fill(words.scenes_count, { number: chosen.length, most: MOST_SCENES }))),
        !all.length && el("p", {}, words.scenes_none),
        ...all.map((state) => {
          const entity = state.entity_id;
          const script = entity.startsWith("script.");
          const ticked = chosen.includes(entity);
          const box = el("input", { type: "checkbox", checked: ticked, disabled: !ticked && full, onchange: () => this._setScenes(box.checked ? [...chosen, entity] : chosen.filter((other) => other !== entity)) });
          box.dataset.focus = `pick ${entity}`;
          return el("label", { className: "pick" }, box, icon(state.attributes.icon || (script ? "mdi:script-text-play-outline" : "mdi:palette-outline")), el("span", {}, nameOf(state), el("small", {}, script ? words.script : words.scene)));
        }),
        this._scenesUnsaved && el("p", { role: "alert" }, words.scenes_unsaved),
        this._button("run toggle", "mdi:check", words.done, () => this._choose()));
    }

    _tapDevice(id) {
      const lamps = this._offering ? [] : this._switchable(id).filter(({ entity_id: entity, state }) => entity.startsWith("light.") && ["on", "off"].includes(state));
      const held = this._held;
      this._held = false;
      this._refused = false;
      this._sure = null;
      // A lamp is switched by the tap itself. Everything else has buttons, so that no fridge goes off by accident.
      if (lamps.length === 1 && !held) {
        this._selected = id;
        this._render();
        this._act(lamps[0], lamps[0].state === "on" ? "turn_off" : "turn_on");
        return;
      }
      this._selected = this._selected === id && !held && !lamps.length ? null : id;
      this._render();
      if (this._selected && !this._wide) requestAnimationFrame(() => this._content.querySelector(".control")?.scrollIntoView({ block: "nearest", behavior: isCalm() ? "auto" : "smooth" }));
    }

    // -- hold and pull -----------------------------------------------------------------

    /** What a pull at the symbol sets: a dimmer, a blind or a heating, if the device has exactly one. Never what this page asks about first. */
    _pullable(id) {
      if (this._offering || this._house) return null;
      const found = this._switchable(id).filter(({ state }) => state !== "unavailable").flatMap((state) => {
        const { entity_id: entity, attributes } = state;
        const domain = entity.split(".")[0];
        const features = attributes.supported_features || 0;
        const percent = (number) => `${number} %`;
        if (domain === "light" && canDim(state)) {
          return [{ entity, domain, look: "", value: brightOf(state), least: 0, most: 100, step: 1, show: (number) => (number ? percent(number) : this._say.all_off) }];
        }
        if (domain === "cover" && features & 4 && !GUARDED.includes(attributes.device_class) && Number.isFinite(attributes.current_position)) {
          return [{ entity, domain, look: "shade", value: attributes.current_position, least: 0, most: 100, step: 1, show: (number) => this._fill(this._say.open_percent, { percent: number }) }];
        }
        const { temperature, min_temp: least = 7, max_temp: most = 35, target_temp_step: step = 0.5 } = attributes;
        if (domain === "climate" && state.state !== "off" && Number.isFinite(temperature)) {
          return [{ entity, domain, look: "heat", value: temperature, least: Math.max(least, temperature - PULL_DEGREES), most: Math.min(most, temperature + PULL_DEGREES), step, show: (number) => `${this._number(number)}°` }];
        }
        return [];
      });
      return found.length === 1 ? found[0] : null;
    }

    /** Felt only under a finger. The app of Home Assistant passes it on to the phone, a browser on Android if its user wants that. */
    _buzz(kind) {
      if (this._finger) window.dispatchEvent(new CustomEvent("haptic", { detail: kind }));
    }

    /** One step of a slider: every percent, every step of a heating. */
    _notch() {
      const at = performance.now();
      if (at - (this._ticked || 0) < TICK_MS) return;
      this._ticked = at;
      this._buzz("selection");
    }

    /** A large slider under the finger that holds a symbol. Nothing is sent before the finger lets go. */
    _startPull(mark, id, { pointerId, clientY }) {
      // News may have drawn the plan again: the symbol under the finger is gone, and with it the end of the touch.
      const aim = this._pulling || !mark.isConnected ? null : this._pullable(id);
      if (!aim) return;
      if (aim.look === "heat") {
        // Near an edge a heating goes less far instead of faster; another pull goes on from there.
        const room = (space) => Math.floor(Math.max(40, space - PULL_EDGE) / DEGREE / aim.step) * aim.step;
        aim.most = Math.min(aim.most, Math.round((aim.value + room(clientY)) * 100) / 100);
        aim.least = Math.max(aim.least, Math.round((aim.value - room(window.innerHeight - clientY)) * 100) / 100);
      }
      if (aim.most <= aim.least) return;
      const words = this._say.pull;
      const [number, before, foot, bar] = [el("b"), el("p", { className: "before" }), el("p"), el("div", { className: "bar" }, el("i"))];
      const node = el("div", { className: `pull ${aim.look}`, "aria-hidden": "true" }, el("p", { className: "name" }, this._nameOf(id)), number, before,
        el("div", { className: "pulls" }, bar, el("div", { className: "ways" }, ...words[`${aim.domain}_ways`].map((text) => el("span", {}, text)))), foot);
      const range = aim.most - aim.least;
      // Both ends can be reached, also from a symbol near the edge of the screen.
      const reach = (space, part) => Math.max(0.1, Math.min(PULL / range, part ? Math.max(40, space - PULL_EDGE) / part : Infinity));
      const [up, down] = [reach(clientY, aim.most - aim.value), reach(window.innerHeight - clientY, aim.value - aim.least)];
      let now = aim.value;
      const paint = () => {
        number.textContent = aim.show(now);
        before.textContent = now === aim.value ? words.now : this._fill(words.before, { value: aim.show(aim.value) });
        foot.textContent = now === aim.value ? words.same : words[aim.domain];
        bar.style.setProperty("--at", `${(now - aim.least) / range * 100}%`);
      };
      const move = (event) => {
        if (event.pointerId !== pointerId) return;
        const way = clientY - event.clientY;
        const raw = aim.value + (Math.abs(way) <= SLIP ? 0 : (way - Math.sign(way) * SLIP) / (way > 0 ? up : down));
        const to = Math.abs(way) <= SLIP ? aim.value : Math.min(aim.most, Math.max(aim.least, Math.round(Math.round(raw / aim.step) * aim.step * 100) / 100));
        if (to === now) return;
        now = to;
        if (now === aim.least || now === aim.most) this._buzz("heavy");
        else this._notch();
        paint();
      };
      const end = (event) => {
        if (event.pointerId === pointerId) this._endPull(event.type === "pointerup" && now !== aim.value ? now : null);
      };
      const escape = (event) => { if (event.key === "Escape") this._endPull(null, true); };
      // Another touch: the first one ended unseen, or a second finger came. Neither may move anything.
      const other = (event) => { if (event.pointerId !== pointerId || event.isPrimary) this._endPull(null, true); };
      const watched = [[window, "pointermove", move], [window, "pointerup", end],
        [window, "pointercancel", end], [window, "keydown", escape], [window, "pointerdown", other]];
      for (const [on, type, run] of watched) on.addEventListener(type, run);
      this._pulling = { id, aim, node, done: () => watched.forEach(([on, type, run]) => on.removeEventListener(type, run)) };
      paint();
      this.shadowRoot.append(node);
      this._buzz("medium");
    }

    /** The finger let go. Without a new value only the card opens, as before. */
    _endPull(value, pressed = false) {
      const { id, aim, node, done } = this._pulling;
      done();
      node.remove();
      this._pulling = null;
      this._held = this._sliding = false;
      this._swallow(pressed);
      if (!this.isConnected || !this._gateways) return;
      this._refused = false;
      this._sure = null;
      this._selected = id;
      this._render();
      const state = this._hass.states[aim.entity];
      if (value === null || !state || state.state === "unavailable") return;
      keep(PULLED_KEY, "yes");
      if (aim.domain === "light") this._act(state, ...(value ? ["turn_on", { brightness_pct: value }] : ["turn_off"]));
      else if (aim.domain === "cover") this._act(state, "set_cover_position", { position: value });
      else this._act(state, "set_temperature", { temperature: value });
    }

    /** The finger that was just let go must not press what lies under it now. */
    _swallow(pressed) {
      const swallow = (event) => { event.stopPropagation(); event.preventDefault(); };
      window.addEventListener("click", swallow, true);
      const free = () => setTimeout(() => window.removeEventListener("click", swallow, true), 350);
      // After Escape the finger or the mouse may still be down for long.
      if (pressed) for (const type of ["pointerup", "pointercancel"]) window.addEventListener(type, free, { once: true, capture: true });
      else free();
    }

    _mark(sheet, id, at, glow, ratio) {
      const mark = super._mark(sheet, id, at, glow, ratio);
      const kind = this._kind(id);
      const device = this._device(id);
      const shown = mark.querySelector(".degrees");
      // A valve is told as a valve, not as a bare number.
      const degrees = shown?.classList.contains("valve") ? this._fill(this._texts.heat.valve, { valve: Number.parseInt(shown.textContent, 10) }) : shown?.textContent;
      const label = [device?.name, device?.area, degrees].filter(Boolean).join(", ");
      mark.title = label;
      mark.setAttribute("aria-label", label);
      const foreign = !this._own.has(id);
      mark.classList.toggle("square", foreign);
      mark.classList.toggle("quiet", mark.classList.contains("inwall") || ["motion", "leak", "siren", "smoke"].includes(kind));
      const many = new Set(this._linked.filter(({ from }) => from === id).flatMap(({ to }) => Object.keys(to))).size;
      if (many > 1) {
        mark.append(el("span", { className: "several" }, String(many)));
        mark.title = `${label}, ${this._fill(this._say.badge, { number: many })}`;
        mark.setAttribute("aria-label", mark.title);
      }
      mark.addEventListener("pointerdown", (event) => {
        if (event.button) return;
        this._held = false;
        clearTimeout(this._holding);
        const [x, y] = [event.clientX, event.clientY];
        this._down = { x, y };
        this._holding = setTimeout(() => {
          // While a device is looked for, a held finger feels for it and sets nothing.
          if (this._sought) return;
          this._held = true;
          this._startPull(mark, id, event);
        }, HOLD_MS);
      });
      // While pulling, the page does not scroll. Safari only heeds this if it was there before the finger came down.
      for (const type of ["touchmove", "touchend"]) mark.addEventListener(type, (event) => { if (this._pulling && event.cancelable) event.preventDefault(); }, { passive: false });
      // A finger that moves at once wants to scroll.
      mark.addEventListener("pointermove", (event) => {
        if (!this._pulling && this._down && Math.hypot(event.clientX - this._down.x, event.clientY - this._down.y) > SLIP) clearTimeout(this._holding);
      });
      for (const type of ["pointerup", "pointercancel", "pointerleave"]) mark.addEventListener(type, () => clearTimeout(this._holding));
      mark.addEventListener("contextmenu", (event) => event.preventDefault());
      if (this._offering && foreign) {
        mark.style.touchAction = "none";
        this._drag(sheet, mark, id, (place) => { mark.style.left = `${place[0] * 100}%`; mark.style.top = `${place[1] * 100}%`; });
      }
      return mark;
    }

    /** Only devices of other integrations have a place that belongs to this page. */
    _place(id, at, floor = this._floor) {
      if (!this._admin || this._own.has(id)) return;
      const key = this._gateway.live[id]?.id;
      if (!key) return;
      for (const other of this._gateway.floors) if (at || other === floor) delete other.places[id];
      if (at) floor.places[id] = at;
      if (this._batch) {
        if (!this._batch.has(floor.id)) this._batch.set(floor.id, {});
        this._batch.get(floor.id)[key] = at;
      } else this._sendLater(id, { type: `${COMMAND}/place`, floor_id: floor.id, places: { [key]: at } });
    }

    _saveSigns() {}

    _crowd(...of) {
      const node = super._crowd(...of);
      const key = node.dataset.focus.slice(6);
      node.firstChild.style.background = "color-mix(in srgb, var(--primary-color) 55%, var(--card-background-color))";
      const label = [key.startsWith("#") ? "" : key, this._fill(this._say.count, { number: node._ids.length })].filter(Boolean).join(", ");
      node.title = label;
      node.setAttribute("aria-label", label);
      return node;
    }

    // -- what is shown --------------------------------------------------------------

    _readGroups() {
      try {
        const kept = JSON.parse(stored(GROUPS_KEY) || "{}");
        return Object.fromEntries(Object.keys(GROUPS).filter((group) => typeof kept?.[group] === "boolean").map((group) => [group, kept[group]]));
      } catch (_) {
        // Something else wrote there.
        return {};
      }
    }

    /** A switch that switches a lamp belongs to the lights. */
    _groupOf(id) {
      const kind = this._kind(id);
      return kind === "switch" && this._isLamp(id) ? "light" : GROUP_OF[kind] || "other";
    }

    _isShown(group) {
      return this._chosen[group] ?? GROUPS[group][2];
    }

    /** While devices are put in their places, all of them are there. */
    _isSeen(id) {
      return this._offering || this._isShown(this._groupOf(id));
    }

    _showGroups(shown) {
      Object.assign(this._chosen, shown);
      keep(GROUPS_KEY, JSON.stringify(this._chosen));
      this._render();
    }

    /** What belongs to a device by a link at the devices themselves: what it controls, or its switches and what else they control. */
    _relatives(id) {
      const found = new Set();
      for (const { from, to } of id === null ? [] : this._linked) {
        const targets = Object.keys(to);
        if (from === id) targets.forEach((target) => found.add(target));
        else if (id in to) {
          if (from) found.add(from);
          if (targets.length <= MOST_LINKED) targets.forEach((target) => found.add(target));
        }
      }
      found.delete(id);
      return found;
    }

    /** What automations connect with a device: what starts them, or what they switch. One for the whole house shows no more than before. */
    _partners(id) {
      const found = new Set();
      for (const { entity_id: entity, starts, acts } of id === null ? [] : this._automations) {
        if (this._hass.states[entity]?.state === "off") continue;
        for (const [one, other] of [[starts, acts], [acts, starts]]) if (one.has(id) && other.size <= MOST_LINKED) other.forEach((partner) => found.add(partner));
      }
      found.delete(id);
      return found;
    }

    _crowds(floor, places, wide, high, size) {
      // Also what belongs to the chosen device stands alone, so that it can be seen.
      const related = this._relatives(this._selected);
      return super._crowds(floor, places.filter(([id]) => this._isSeen(id) && !related.has(id)), wide, high, this._big ? size * BIG_MARK : size);
    }

    // -- automations ----------------------------------------------------------------

    /** A detector for smoke and gas that found gas shows no smoke. */
    _alarm(id) {
      const danger = this._liveOf(id)?.danger;
      return super._alarm(id).filter((node) => !danger || danger === "smoke" || !node.classList.contains("fumes"));
    }

    _drawing() {
      const frame = super._drawing();
      this._feelOn(frame);
      this._paper.parentElement.classList.toggle("nameless", !this._showsNames && !this._offering);
      this._dress(this._paper);
      if (this._open !== null) this._alone(frame);
      // The lines of a chosen device are there in any case.
      if (this._showsLines || this._selected !== null) this._drawLines();
      return frame;
    }

    get _showsNames() {
      return this._tagged ?? this._content.clientWidth >= NAMED_WIDTH;
    }

    /** What belongs to the chosen device, and what is hidden. */
    _dress(drawing) {
      const related = this._relatives(this._selected);
      const partners = this._partners(this._selected);
      for (const mark of drawing.querySelectorAll(".mark")) {
        const id = mark.dataset.focus.slice(5);
        mark.classList.toggle("unseen", !this._isSeen(id));
        mark.classList.toggle("linked", related.has(id));
        mark.classList.toggle("partner", partners.has(id));
      }
    }

    // -- the room, the floor and the whole house --------------------------------------

    /** The plans of this home; from two on they can be seen together. */
    get _hasHouse() {
      return !this._offering && this._gateway.floors.filter(({ unit }) => unit === this._floor?.unit).length > 1;
    }

    /** An open room is about its own devices; what is around it only tells where it is. */
    _alone(frame) {
      const floor = this._floor;
      frame.classList.add("rolls");
      for (const mark of this._paper.querySelectorAll(".mark")) mark.classList.toggle("elsewhere", !this._isHere(floor, mark.dataset.focus.slice(5)));
      const [width, height] = sizeOf(this._ratio(floor));
      this._paper.querySelector("svg").append(svg("path", { class: "around", d: `M0 0H${width}V${height}H0Z ${this._opened(floor).map((room) => outline(room, width, height)).join(" ")}` }));
    }

    /** With no room open, everything on the floor is here. */
    _isHere(floor, id) {
      return !this._opened(floor).length || this._roomAt(floor, floor.places[id]) === this._open;
    }

    /** A room is shown whole. Only where a finger would hit two devices at once it gets wider than the screen. */
    _spread(floor, [left, top, right, bottom], wide, high) {
      const spots = Object.keys(floor.places).filter((id) => this._isHere(floor, id) && this._isSeen(id)).map((id) => this._spotOf(floor, id))
        .map(([x, y]) => [(x - left) / (right - left) * wide, (y - top) / (bottom - top) * high]);
      const gaps = spots.flatMap(([x, y], at) => spots.slice(at + 1).map(([u, v]) => Math.hypot(x - u, y - v)));
      return Math.min(2, Math.max(1, FINGER / Math.max(1, Math.min(...gaps))));
    }

    /** The way back: from a room to its floor, from there to all floors and the garden. */
    _crumb() {
      const floor = this._floor;
      const back = (key, text, run) => {
        const node = this._button("btn", "mdi:arrow-left", text, run);
        node.dataset.focus = key;
        return node;
      };
      if (this._offering && this._open === null) return null;
      if (this._house) return el("div", { className: "crumb" }, el("span", { className: "muted" }, this._say.open_floor));
      if (this._opened(floor).length) {
        const number = this._inRoom(floor, this._open).filter((id) => this._isSeen(id)).length;
        return el("div", { className: "crumb" }, back("whole", floor.name, () => this._openRoom(null)), el("h2", {}, this._open.startsWith("#") ? this._roomTexts.none : this._open),
          number > 0 && !this._small && el("span", { className: "muted" }, number === 1 ? this._texts.crowd_one : this._fill(this._texts.crowd, { number })));
      }
      return null;
    }

    /** The cards are always beside it here, and the frame keeps a little distance. */
    get _houseWidth() {
      return (this._drawnFor || 800) - this._besideWidth - 12;
    }

    /** All floors and the garden at once. Everything is small here, so a tap never switches, it opens the floor. */
    _houseDrawing() {
      const frame = super._houseDrawing();
      const house = frame.querySelector(".house");
      this._dress(house);
      const floors = new Map();
      for (const name of house.querySelectorAll(".storey-name")) floors.set(name.dataset.level, name.dataset.focus.slice(7));
      for (const node of house.querySelectorAll(".mark, .crowd")) {
        node.tabIndex = -1;
        node.setAttribute("aria-hidden", "true");
      }
      house.addEventListener("click", (event) => {
        event.stopPropagation();
        const id = floors.get(event.target.closest("[data-level]")?.dataset.level);
        if (!id) return;
        this._floorId = id;
        this._house = false;
        this._selected = null;
        this._render();
      }, true);
      return frame;
    }

    /** Dotted lines from what starts an automation to what it switches. */
    _drawLines() {
      const floor = this._floor;
      const [width, height] = sizeOf(this._ratio(floor));
      const related = new Set([...this._relatives(this._selected), ...this._partners(this._selected)]);
      const shown = new Set([...this._paper.querySelectorAll(".mark")].map((mark) => mark.dataset.focus.slice(5)).filter((id) => id === this._selected || related.has(id) || (this._isSeen(id) && this._isHere(floor, id))));
      const pairs = new Map();
      const fixed = this._linked.flatMap(({ from, to }) => Object.keys(to).filter((id) => shown.has(from) && shown.has(id) && (from === this._selected || id === this._selected)).map((id) => [from, id, "fixed"]));
      for (const { entity_id: entity, starts, acts } of this._automations) {
        if (this._hass.states[entity]?.state === "off") continue;
        const from = [...starts].filter((id) => shown.has(id));
        const to = [...acts].filter((id) => shown.has(id));
        const many = from.length * to.length > MOST_LINES;
        for (const one of from) {
          for (const other of to) {
            const chosen = one === this._selected || other === this._selected;
            if (one !== other && (chosen || (this._showsLines && !many))) pairs.set(`${one} ${other}`, [one, other, chosen]);
          }
        }
      }
      if (!pairs.size && !fixed.length) return;
      const any = [...pairs.values()].some(([, , chosen]) => chosen);
      const lines = svg("svg", { class: "auto", viewBox: `0 0 ${width} ${height}`, "aria-hidden": "true" });
      for (const [one, other, chosen] of [...pairs.values(), ...fixed]) {
        const [[x1, y1], [x2, y2]] = [one, other].map((id) => this._spotOf(floor, id)).map(([x, y]) => [x * width, y * height]);
        const long = Math.hypot(x2 - x1, y2 - y1) || 1;
        const bend = Math.min(60, long * 0.16) / long;
        lines.append(svg("path", { "data-from": one, "data-to": other, class: chosen === "fixed" ? "fixed" : chosen ? "strong" : any ? "faint" : "", d: `M${x1} ${y1} Q${(x1 + x2) / 2 - (y2 - y1) * bend} ${(y1 + y2) / 2 + (x2 - x1) * bend} ${x2} ${y2}` }));
      }
      this._paper.querySelector("svg").after(lines);
    }

    /** The rocker on a blind or a lamp can control something else. Its line says so, or it looks as if the blind did. */
    _tellLines() {
      const id = this._selected;
      if (!this._paper || this._house || this._offering || id === null) return;
      const words = this._say;
      const paths = [...this._paper.querySelectorAll(".auto path.fixed")];
      const meets = (one, other) => one.left < other.right && one.right > other.left && one.top < other.bottom && one.bottom > other.top;
      const taken = [...this._paper.querySelectorAll(".mark .dot, .mark .tag, .mark .measured")]
        .filter((node) => getComputedStyle(node).visibility !== "hidden").map((node) => node.getBoundingClientRect()).filter(({ width }) => width);
      const view = this._frame.getBoundingClientRect();
      const told = new Set();
      for (const path of paths) {
        const { from, to } = path.dataset;
        // Several lines of one device say it once.
        const link = !told.has(from) && this._linked.find((one) => one.from === from && to in one.to && ACTUATORS.includes(one.kind));
        if (!link) continue;
        const rockers = link.to[to];
        const node = el("span", { className: "wire" }, rockers.length ? this._fill(words.rocker_named, { names: rockers.join(", ") }) : words.rocker_here);
        this._paper.append(node);
        const long = path.getTotalLength();
        const { width, height } = path.ownerSVGElement.viewBox.baseVal;
        // Where it would cover a device or a name it is left out; the card tells the same.
        const fits = () => [0.5, 0.45, 0.55, 0.4, 0.6, 0.35, 0.65, 0.3, 0.7, 0.25, 0.75].some((part) => {
          const { x, y } = path.getPointAtLength(long * part);
          node.style.left = `${(x / width) * 100}%`;
          node.style.top = `${(y / height) * 100}%`;
          const box = node.getBoundingClientRect();
          return box.left >= view.left && box.right <= view.right && !taken.some((other) => meets(box, other));
        });
        let free = fits();
        if (!free && rockers.length) {
          node.textContent = words.rocker_here;
          free = fits();
        }
        if (!free) { node.remove(); continue; }
        told.add(from);
        taken.push(node.getBoundingClientRect());
      }
    }

    /** Links at the devices themselves; they work without Home Assistant. */
    _linkCards(id) {
      const words = this._say;
      const several = this._gateway.floors.length > 1;
      const row = (other, about, name = this._nameOf(other)) => {
        const floor = other && this._gateway.floors.find(({ places }) => places[other]);
        const text = el("span", {}, name, el("small", {}, [other && this._device(other)?.area, several && floor && floor !== this._floor && floor.name, about].filter(Boolean).join(" · ")));
        const sign = icon(other ? this._iconOf(other) : KIND_ICONS.button);
        if (!floor) return el("div", { className: "item" }, sign, text);
        // A tap goes there, also to another floor.
        return el("button", { type: "button", className: "item", onclick: () => this._goTo(other) }, sign, text, icon("mdi:chevron-right"));
      };
      const rockers = (list) => list.length > 0 && this._fill(words.rocker, { names: list.join(", ") });
      // Of a device with several outputs, the one that is meant.
      const output = (other, outputs) => {
        const names = (outputs?.[other] || []).map((entity) => this._hass.states[entity]).filter(Boolean).map((state) => this._entityName(state, this._device(other)?.name || this._nameOf(other)));
        return names.length > 0 && this._fill(words.for_output, { names: names.join(", ") });
      };
      const targets = this._linked.filter(({ from }) => from === id).flatMap(({ to, outputs }) => Object.entries(to).map(([other, list]) => [other, list, outputs]));
      const sources = this._linked.filter(({ to }) => id in to);
      const called = ({ from, name, kind }) => from ? null : name || (kind === "button" ? words.radio_switch : words.radio_sensor);
      // Two that nobody gave a name are two all the same.
      const numbered = (one) => {
        const same = sources.filter((other) => !other.from && called(other) === called(one));
        return same.length > 1 ? `${called(one)} ${same.indexOf(one) + 1}` : called(one);
      };
      return [targets.length > 0 && el("div", { className: "card" }, el("h2", {}, targets.length === 1 ? words.directly_one : this._fill(words.directly, { number: targets.length })),
        ...targets.map(([other, list, outputs]) => row(other, [output(other, outputs), rockers(list)].filter(Boolean).join(" · ")))),
      sources.length > 0 && el("div", { className: "card" }, el("h2", {}, words.by_link), ...sources.map((one) => {
        const { from, to, outputs } = one;
        const others = Object.keys(to).filter((other) => other !== id).map((other) => this._nameOf(other));
        return row(from, [output(id, outputs), rockers(to[id]), others.length ? this._fill(words.also, { names: firstOf(others) }) : words.alone].filter(Boolean).join(" · "),
          from ? undefined : numbered(one));
      }))];
    }

    _automationCards(id) {
      const words = this._say;
      // Also what is not on the plan has a name in Home Assistant.
      const names = (ids, [entities, devices]) => {
        const known = [...new Set([...[...ids].map((one) => this._device(one)?.name), ...[...entities, ...devices].filter((key) => !this._device(this._idOf(this._hass.entities?.[key]?.device_id || key)))
          .map((key) => this._named(this._hass.entities?.[key]?.device_id || key)?.name)].filter(Boolean))];
        return firstOf(known);
      };
      const card = (title, found, about) => found.length > 0 && el("div", { className: "card" }, el("h2", {}, title), ...found.map((one) => {
        const state = this._hass.states[one.entity_id];
        const link = one.edit && this._anchor(`/config/automation/edit/${encodeURIComponent(one.edit)}`, { title: words.edit, "aria-label": words.edit }, "");
        if (link) link.append(icon("mdi:open-in-new"));
        return el("div", { className: "item" }, icon("mdi:robot-outline"), el("span", {}, state?.attributes.friendly_name || one.entity_id,
          state?.state === "off" && ` (${words.off})`, el("small", {}, about(one)), one.partly && el("small", {}, words.partly)), link);
      }));
      return [card(words.switched_by, this._automations.filter(({ acts }) => acts.has(id)), ({ starts, from }) => (names(starts, from) ? this._fill(words.starts_by, { names: names(starts, from) }) : words.by_time)),
        card(words.switches, this._automations.filter(({ starts }) => starts.has(id)), ({ acts, to }) => (names(acts, to) ? this._fill(words.acts_on, { names: names(acts, to) }) : ""))];
    }

    // -- cards beside the plan ------------------------------------------------------

    _slider({ value, min = 0, max = 100, step = 1, label, shown, fill, lit }, done) {
      const box = el("label", { className: `level${lit ? " lit" : ""}` });
      const text = el("b", {}, shown(value));
      const input = el("input", { type: "range", min, max, step, "aria-label": label });
      input.value = value;
      const paint = () => { box.style.setProperty("--at", `${(input.value - min) / (max - min) * 100}%`); text.textContent = shown(Number(input.value)); };
      if (fill) box.style.setProperty("--fill", fill);
      input.addEventListener("pointerdown", () => { this._sliding = true; });
      for (const type of ["pointerup", "pointercancel"]) input.addEventListener(type, () => { this._sliding = false; });
      input.addEventListener("input", () => { paint(); this._notch(); });
      input.addEventListener("change", () => { this._sliding = false; done(Number(input.value)); });
      paint();
      box.append(input, text);
      return box;
    }

    /** A button that asks first where a wrong tap would open the house. */
    _guarded(state, action, sign, text) {
      const words = this._say;
      const key = `${state.entity_id} ${action}`;
      if (this._sure !== key) return this._button("btn toggle", sign, text, () => { this._sure = key; this._refresh(true); });
      return el("div", { role: "alert", className: "row" }, el("p", {}, `${text}: ${words.sure}`), this._button("run", null, words.yes, () => this._act(state, action)),
        this._button("btn", null, words.no, () => { this._sure = null; this._refresh(true); }));
    }

    _controls(id, state) {
      const words = this._say;
      const { entity_id: entity, attributes, state: value } = state;
      const [domain] = entity.split(".");
      if (value === "unavailable") return [];
      const can = (feature) => Boolean((attributes.supported_features || 0) & feature);
      const toggle = () => this._button(`${value === "on" ? "btn" : "run"} toggle`, "mdi:power", value === "on" ? words.turn_off : words.turn_on, () => this._act(state, value === "on" ? "turn_off" : "turn_on"));
      const percent = (number) => `${Math.round(number)} %`;
      if (domain === "light") {
        const dims = canDim(state);
        const bright = brightOf(state);
        return [dims && this._slider({ value: bright, label: this._nameOf(id), shown: percent, lit: bright > 12 }, (to) => (to ? this._act(state, "turn_on", { brightness_pct: to }) : this._act(state, "turn_off"))), toggle()];
      }
      if (domain === "cover") {
        const guarded = GUARDED.includes(attributes.device_class);
        const move = (action, sign, text) => this._button("btn", sign, text, () => this._act(state, action));
        const at = attributes.current_position;
        if (guarded) return [value !== "open" && this._guarded(state, "open_cover", "mdi:arrow-up", words.up), can(8) && move("stop_cover", "mdi:stop", words.stop), value !== "closed" && this._guarded(state, "close_cover", "mdi:arrow-down", words.down)];
        return [el("div", { className: "three" }, move("open_cover", "mdi:arrow-up", words.up), move("stop_cover", "mdi:stop", words.stop), move("close_cover", "mdi:arrow-down", words.down)),
          can(4) && Number.isFinite(at) && this._slider({ value: at, label: this._nameOf(id), fill: "color-mix(in srgb, var(--primary-color) 45%, transparent)", shown: (number) => this._fill(words.open_percent, { percent: Math.round(number) }) },
            (to) => this._act(state, "set_cover_position", { position: to }))];
      }
      if (domain === "climate") {
        const { temperature, min_temp: least = 7, max_temp: most = 35, target_temp_step: step = 0.5 } = attributes;
        const set = (way) => this._act(state, "set_temperature", { temperature: Math.min(most, Math.max(least, Math.round((temperature + way * step) * 10) / 10)) });
        const round = (sign, text, way) => this._button("btn", sign, "", () => set(way), { "aria-label": text, title: text });
        return [Number.isFinite(temperature) && el("div", { className: "degree" }, round("mdi:minus", words.cooler, -1), el("b", { title: this._fill(words.target, { value: `${this._number(temperature)}°` }) }, `${this._number(temperature)}°`), round("mdi:plus", words.warmer, 1)),
          can(256) && value === "off" && this._button("run toggle", "mdi:power", words.turn_on, () => this._act(state, "turn_on")),
          can(128) && value !== "off" && this._button("btn toggle", "mdi:power", words.turn_off, () => this._act(state, "turn_off"))];
      }
      if (domain === "media_player") {
        const off = ["off", "standby"].includes(value);
        return [!off && can(16385) && this._button("run toggle", "mdi:play-pause", words.play, () => this._act(state, "media_play_pause")),
          !off && can(4) && Number.isFinite(attributes.volume_level) && this._slider({ value: Math.round(attributes.volume_level * 100), label: words.volume, fill: "color-mix(in srgb, var(--primary-color) 45%, transparent)", shown: (number) => `${words.volume} ${percent(number)}` },
            (to) => this._act(state, "volume_set", { volume_level: to / 100 })),
          off ? can(128) && this._button("run toggle", "mdi:power", words.turn_on, () => this._act(state, "turn_on")) : can(256) && this._button("btn toggle", "mdi:power", words.turn_off, () => this._act(state, "turn_off"))];
      }
      if (domain === "vacuum" || domain === "lawn_mower") {
        const busy = ["cleaning", "mowing"].includes(value);
        const [start, back] = domain === "vacuum" ? ["start", "return_to_base"] : ["start_mowing", "dock"];
        return [busy ? this._button("btn toggle", "mdi:pause", words.pause, () => this._act(state, "pause")) : this._button("run toggle", "mdi:play", words.start, () => this._act(state, start)),
          value !== "docked" && this._button("btn toggle", "mdi:home-import-outline", words.home, () => this._act(state, back))];
      }
      if (domain === "valve") return [value === "closed" ? this._button("run toggle", "mdi:water", words.open_valve, () => this._act(state, "open_valve")) : this._button("btn toggle", "mdi:water-off", words.close_valve, () => this._act(state, "close_valve"))];
      if (domain === "lock") {
        // A code is never typed, kept or logged on this page.
        if (state.attributes.code_format) return [el("p", { className: "hint" }, words.coded)];
        // Unlocking and opening ask first: a wrong tap would open the house.
        return [value === "locked" ? this._guarded(state, "unlock", "mdi:lock-open-variant", words.unlock) : this._button("run toggle", "mdi:lock", words.lock, () => this._act(state, "lock")),
          can(1) && !["open", "opening"].includes(value) && this._guarded(state, "open", "mdi:door-open", words.unlatch)];
      }
      return [toggle()];
    }

    _controlCard(id) {
      const words = this._say;
      const device = this._device(id);
      if (!device) return null;
      const states = this._switchable(id).filter(({ state }) => state !== "unavailable");
      const siren = this._kind(id) === "siren";
      // Beside an alarm system the other output says which one it is.
      const several = states.length > 1 || siren;
      const now = this._liveOf(id);
      const kinds = this._texts.kinds;
      const kind = words.kinds[this._kind(id)] || (this._isLamp(id) ? kinds.light : kinds[this._kind(id)]);
      const close = this._button("btn round", "mdi:close", "", () => { this._selected = null; this._render(); }, { "aria-label": words.close, title: words.close });
      return el("div", { className: "card facts control" }, el("div", { className: "row spread" }, el("h2", {}, device.name), close),
        el("p", { className: "muted" }, [kind, device.area].filter(Boolean).join(" · ")),
        // A detector that found nothing says so too: "Dry" is worth as much as "Water!".
        now ? el("p", {}, now.text) : this._calmText(id), ...this._heatParts(id),
        ...states.flatMap((state) => [several && el("h3", {}, this._entityName(state, device.name)), ...this._controls(id, state), this._moreButton(state)]),
        // Told until it was used once on this screen.
        !this._planless && this._pullable(id) && stored(PULLED_KEY) !== "yes" && el("p", { className: "muted" }, words.pull.hint),
        // What only reports still has a history, and a camera its picture.
        !states.length && this._moreButton(this._mainState(id)),
        siren && el("p", { className: "muted" }, words.siren), now?.disabled && el("p", { className: "muted" }, words.disabled_hint),
        now?.disabled && this._admin && this._anchor(`/config/devices/device/${encodeURIComponent(this._gateway.live[id].id)}`, { className: "btn" }, words.disabled_open),
        !siren && !now?.disabled && !this._switchable(id).length && !this._linked.some(({ from }) => from === id) && el("p", { className: "muted" }, words.nothing),
        this._refused && el("p", { role: "alert" }, words.refused),
        this._replies.get(id)?.good === false && el("p", { role: "alert" }, words.silent),
        this._offering && !this._own.has(id) && this._button("btn danger", "mdi:close-circle-outline", words.remove, () => { this._place(id, null); this._selected = null; this._render(); }));
    }

    _entityName(state, device) {
      const name = state.attributes.friendly_name || state.entity_id;
      return name.startsWith(device) && name.length > device.length ? name.slice(device.length).trim() : name;
    }

    /** How a group is doing, in two or three words. */
    _stateOf(group, live) {
      const words = this._say;
      const on = live.filter(([, now]) => now?.on).reduce((sum, [id]) => sum + (group === "light" ? this._lampsOf(id).length : 1), 0);
      const count = (text) => this._fill(text, { number: on });
      // Whoever says nothing is counted as that, and never as off, shut or quiet.
      const unsure = live.filter(([id, now]) => this._isUnsure(id, now)).length;
      const doubt = unsure ? this._fill(words.some_unsure, { number: unsure }) : "";
      const also = (text) => [text, doubt].filter(Boolean).join(", ");
      const calm = (text) => doubt || text;
      // Nobody answers: then neither "off" nor "quiet" is known.
      if (live.every(([, now]) => now?.tone === "away")) return "–";
      if (group === "wing") {
        // A door that is not locked is not open yet.
        const loose = live.filter(([id, now]) => now?.on && this._kind(id) === "lock" && now.icon !== "mdi:door-open").length;
        if (loose && loose === on) return also(this._fill(words.unlocked, { number: loose }));
        if (loose) return also([[words.some_open, on - loose], [words.unlocked, loose]].map(([text, number]) => this._fill(text, { number })).join(", "));
        const front = live.some(([id, now]) => now?.on && this._isDoor(id) && HOUSE_DOOR.test(this._nameOf(id)));
        return front && on === 1 ? also(words.front_open) : on ? also(count(words.some_open)) : calm(words.all_closed);
      }
      if (group === "cover") {
        const open = live.filter(([, now]) => now?.shut < 1).length;
        return open ? also(this._fill(words.some_open, { number: open })) : calm(words.all_closed);
      }
      if (group === "safety") return live.some(([, now]) => now?.alarm) ? words.raised : live.some(([, now]) => now?.waves) ? also(words.moving) : calm(words.quiet);
      if (group === "climate") {
        const works = live.filter(([id, now]) => now?.on || (["valve", "heating"].includes(this._kind(id)) && this._heatOf(id)?.warm)).length;
        if (works) return also(this._fill(words.works, { number: works }));
        // Nothing heats or blows: then the temperature of the rooms says more.
        const degrees = live.map(([id]) => this._heatOf(id)?.temperature).filter(Number.isFinite).map(Math.round);
        const [least, most] = [Math.min(...degrees), Math.max(...degrees)];
        return degrees.length ? (least === most ? `${least}°` : `${least}–${most}°`) : (live.length === 1 && live[0][1]?.text) || calm(words.none_active);
      }
      // One device can say it itself, for example the power of the meter.
      if (["energy", "garden"].includes(group) && live.length === 1) return live[0][1]?.text || doubt;
      if (["energy", "garden"].includes(group)) return on ? also(count(words.works)) : doubt;
      return group === "other" ? "" : on ? also(count(words.some_on)) : calm(words.all_off);
    }

    /** The devices of a group that its line counts: what is on, open, moving or raising an alarm. */
    _activeIn(group, live) {
      return live.filter(([id, now]) => {
        if (!now || now.tone === "away") return false;
        if (group === "cover") return "shut" in now && now.shut < 1;
        if (group === "safety") return Boolean(now.alarm || now.waves);
        if (group === "climate") return Boolean(now.on || (["valve", "heating"].includes(this._kind(id)) && this._heatOf(id)?.warm));
        return Boolean(now.on);
      }).map(([id]) => id);
    }

    /** From a list to the device on its floor. */
    _goTo(id) {
      const floor = this._gateway.floors.find(({ places }) => places[id]);
      if (floor) this._floorId = floor.id;
      // The keyboard of a phone would cover the plan.
      if (this.shadowRoot.activeElement?.localName === "input") this.shadowRoot.activeElement.blur();
      this._house = false; this._open = this._sure = null;
      this._refused = false;
      this._selected = id;
      this._seek(id, this._looking === "search");
      this._render();
      // On a phone the list is below the plan: first the eye finds the device, its card follows below.
      const line = this._planless && [...this._roomsNode.querySelectorAll(".item")].find((node) => node.dataset.focus === `device ${id}`);
      (line || (this._planless ? this._cardsNode : this._frame))?.scrollIntoView({ block: line ? "center" : this._planless ? "start" : "nearest", behavior: isCalm() ? "auto" : "smooth" });
    }

    /** The device that was looked for calls from the plan for some seconds, and the others step back. */
    _seek(id, felt = false) {
      clearTimeout(this._sought?.timer);
      this._sought = id === null ? null : { id, felt, timer: setTimeout(() => { this._seek(null); this._showSought(); }, felt ? FELT_MS : SOUGHT_MS) };
    }

    /** A finger held on the plan feels for the device: the nearer, the faster the pulses. Nothing is switched or set by it. */
    _feelOn(frame) {
      let waiting = null;
      let from = null;
      const stop = () => { clearTimeout(waiting); waiting = null; };
      frame.addEventListener("pointerdown", (event) => {
        stop();
        if (!this._sought || this._offering || event.button || !event.isPrimary) return;
        from = [event.clientX, event.clientY];
        waiting = setTimeout(() => this._startFeel(event), HOLD_MS);
      });
      // A finger that moves at once wants to scroll.
      frame.addEventListener("pointermove", (event) => { if (waiting && Math.hypot(event.clientX - from[0], event.clientY - from[1]) > SLIP) stop(); });
      for (const type of ["pointerup", "pointercancel", "pointerleave"]) frame.addEventListener(type, stop);
      for (const type of ["touchmove", "touchend"]) frame.addEventListener(type, (event) => { if (this._feeling && event.cancelable) event.preventDefault(); }, { passive: false });
      frame.addEventListener("contextmenu", (event) => { if (this._sought) event.preventDefault(); });
    }

    _startFeel({ pointerId, clientX, clientY }) {
      const { id, felt } = this._sought || {};
      if (this._feeling || this._pulling || !this._frame?.querySelector(".mark.sought")) return;
      const words = this._say;
      const node = el("div", { className: "feeler", "aria-hidden": "true" });
      let at = [clientX, clientY];
      let found = false;
      let beat = null;
      const look = () => {
        const dot = this._frame?.querySelector(".mark.sought .dot")?.getBoundingClientRect();
        if (!dot) return 0;
        const away = Math.hypot(at[0] - dot.left - dot.width / 2, at[1] - dot.top - dot.height / 2);
        const { width, height } = this._frame.getBoundingClientRect();
        const near = Math.max(0, 1 - Math.max(0, away - FOUND) / (0.6 * Math.max(200, Math.min(width, window.innerWidth), Math.min(height, window.innerHeight))));
        const before = found;
        // At the rim it does not change to and fro.
        found = away <= FOUND + (found ? 12 : 0);
        node.textContent = found ? words.there : near > 0.8 ? words.hot : near > 0.45 ? words.warm : words.cold;
        node.style.setProperty("--near", `${Math.round(near * 100)}%`);
        // Beside the finger, never under it.
        node.style.left = `${Math.min(window.innerWidth - 60, Math.max(60, at[0]))}px`;
        node.style.top = `${at[1] > 180 ? at[1] - 110 : at[1] + 110}px`;
        if (found && !before) this._buzz("heavy");
        return near;
      };
      const pulse = () => {
        const near = look();
        if (!found) {
          this._buzz(near > 0.8 ? "medium" : "light");
          if (!isCalm()) node.animate([{ transform: "scale(1.18)" }, { transform: "scale(1)" }], { duration: 80 + 200 * (1 - near), easing: "ease-out" });
        }
        beat = setTimeout(pulse, FAR_MS + (NEAR_MS - FAR_MS) * near);
      };
      const move = (event) => {
        if (event.pointerId !== pointerId) return;
        at = [event.clientX, event.clientY];
        look();
      };
      const end = (pressed) => {
        clearTimeout(beat);
        for (const [type, run] of watched) window.removeEventListener(type, run);
        node.remove();
        this._feeling = null;
        this._swallow(pressed);
        if (!this.isConnected) return;
        this._seek(id, felt);
        this._render();
      };
      const up = (event) => { if (event.pointerId === pointerId) end(false); };
      const watched = [["pointermove", move], ["pointerup", up], ["pointercancel", up], ["keydown", (event) => { if (event.key === "Escape") end(true); }],
        ["pointerdown", (event) => { if (event.pointerId !== pointerId || event.isPrimary) end(true); }]];
      for (const [type, run] of watched) window.addEventListener(type, run);
      // The device calls as long as the finger is down.
      clearTimeout(this._sought.timer);
      this._feeling = { end: () => end(true) };
      this.shadowRoot.append(node);
      pulse();
    }

    _showSought() {
      const id = this._sought?.id;
      let found = false;
      for (const mark of this._frame?.querySelectorAll(".mark") || []) {
        const sought = id !== undefined && mark.dataset.focus.slice(5) === id;
        found ||= sought;
        if (sought && !mark.classList.contains("sought")) mark.prepend(...[0, 1, 2].map((at) => el("i", { className: "sonar", style: `animation-delay: ${at * 0.45}s` })));
        if (!sought) mark.querySelectorAll(".sonar").forEach((ring) => ring.remove());
        mark.classList.toggle("sought", sought);
      }
      this._paper?.parentElement?.classList.toggle("seeking", found);
      const hint = this.shadowRoot.querySelector(".feel");
      if (!found || !this._sought.felt) hint?.remove();
      else if (!hint) this.shadowRoot.append(el("p", { className: "feel", role: "status" }, this._say.feel));
    }

    /** A device in a list. */
    _rowOf(id, roomed, part = null) {
      const floor = this._gateway.floors.find(({ places }) => places[id]);
      const about = [roomed && this._device(id)?.area, this._gateway.floors.length > 1 && floor !== this._floor && floor?.name, part ? this._stateText(this._hass.states[part]) : this._liveOf(id)?.text].filter(Boolean).join(" · ");
      const node = el("button", { type: "button", className: "item", onclick: () => this._goTo(id) },
        icon(this._iconOf(id)), el("span", {}, this._whoName({ id, part }), about && el("small", {}, about)), icon("mdi:chevron-right"));
      node.dataset.focus = `listed ${part || id}`;
      return node;
    }

    /** What is on in a group, each with a tap to it. The lights can be switched off together, for the house or room by room. */
    _members(group, live) {
      const words = this._say;
      const active = this._activeIn(group, live);
      const lamps = group === "light" ? active.flatMap((id) => this._lampsOf(id)) : [];
      const all = lamps.length || active.length;
      const rest = all > MOST_LISTED && el("p", { className: "muted" }, this._fill(words.more_listed, { number: all - MOST_LISTED }));
      const box = (...parts) => el("div", { className: "members", role: "group", "aria-label": words.groups[group] }, ...parts);
      const unsure = live.filter(([id, now]) => this._isUnsure(id, now)).map(([id]) => id);
      const doubts = unsure.length ? [el("p", { className: "muted" }, words.unsure_here), ...unsure.slice(0, MOST_LISTED).map((id) => this._rowOf(id, true)),
        unsure.length > MOST_LISTED && el("p", { className: "muted" }, this._fill(words.more_listed, { number: unsure.length - MOST_LISTED }))] : [];
      if (!active.length) return box(...doubts.length ? doubts : [el("p", { className: "muted" }, words.idle[{ light: "on", power: "on", media: "on", energy: "on", climate: "on", cover: "closed", wing: "closed", safety: "quiet" }[group] || "none"])]);
      if (group !== "light") return box(...active.slice(0, MOST_LISTED).map((id) => this._rowOf(id, true)), rest, ...doubts);
      const lit = active.filter((id) => this._lit(id).length);
      const dark = lamps.filter(({ id }) => lit.includes(id));
      const inRoom = (room) => dark.filter((lamp) => lamp.room === room).length;
      const rooms = new Map();
      for (const lamp of lamps.slice(0, MOST_LISTED)) rooms.set(lamp.room, [...(rooms.get(lamp.room) || []), lamp]);
      const sorted = [...rooms].sort(([a], [b]) => (a ? b ? a.localeCompare(b, this._german ? "de" : "en", { numeric: true }) : -1 : 1));
      const off = (text, room = null, props = {}) => {
        const node = this._button(props["aria-label"] ? "btn" : "btn toggle", props["aria-label"] ? null : "mdi:lightbulb-off-outline", text, () => this._lightsOff(lit, room), { ...props, disabled: this._bulkBusy });
        node.dataset.focus = `off ${props["aria-label"] || ""}`;
        return node;
      };
      return box(lit.length > 0 && off(words.all_lights_off),
        ...sorted.flatMap(([room, some]) => [el("div", { className: "place" }, el("h3", {}, room || words.no_room),
          // With one room this would be the button above once more. It switches off the whole room, also what the list leaves out.
          inRoom(room) > 0 && inRoom(room) < dark.length && off(words.room_off, room, { "aria-label": this._fill(words.room_off_label, { room: room || words.no_room }) })), ...some.map(({ id, part }) => this._rowOf(id, false, part))]),
        rest, ...doubts, this._bulkRefused && el("p", { role: "alert" }, words.refused));
    }

    /** What matters at a glance. A line tells what is on in its group, its eye shows or hides the devices on the plan. */
    _nowCard() {
      const words = this._say;
      const ids = this._gateway.floors.flatMap((floor) => Object.keys(floor.places));
      const live = ids.map((id) => [id, this._liveOf(id)]);
      const away = live.filter(([, now]) => now?.tone === "away").map(([id]) => this._nameOf(id));
      const disabled = live.filter(([, now]) => now?.disabled).map(([id]) => this._nameOf(id));
      const found = Object.keys(GROUPS).map((group) => [group, live.filter(([id]) => this._groupOf(id) === group)]).filter(([, members]) => members.length);
      return el("div", { className: "card now" }, el("h2", {}, words.now),
        ...live.filter(([, now]) => now?.alarm).map(([id, now]) => el("div", { className: "item bad", role: "alert" }, icon("mdi:alert"), el("span", {}, now.text), el("b", {}, this._device(id)?.area || this._nameOf(id)))),
        el("div", { className: "groups" }, ...found.flatMap(([group, members]) => {
          const open = this._listing === group;
          const text = words.groups[group];
          const main = this._button("group", GROUPS[group][0], el("span", {}, text), () => { this._listing = open ? null : group; this._bulkRefused = false; this._refresh(true); }, { "aria-expanded": String(open) });
          main.append(el("b", {}, this._stateOf(group, members.filter(([, now]) => !now?.disabled))), icon(open ? "mdi:chevron-up" : "mdi:chevron-down"));
          main.lastChild.classList.add("fold");
          // Colour only says that something is on. Red is kept for an alarm, and wall switches only report.
          if (group !== "other" && this._activeIn(group, members).length) main.classList.add("on", `is-${group}`);
          if (members.some(([, now]) => now?.alarm)) main.classList.add("on", "raised");
          main.dataset.focus = `group ${group}`;
          return [main, open && this._members(group, members)];
        })),
        away.length > 0 && el("div", { className: "item" }, icon("mdi:lan-disconnect"), el("span", {}, words.missing, el("small", {}, firstOf(away))), el("b", {}, String(away.length))),
        disabled.length > 0 && el("div", { className: "item" }, icon("mdi:cancel"), el("span", {}, words.disabled, el("small", {}, firstOf(disabled))), el("b", {}, String(disabled.length))),
        el("div", { className: "asks" }, this._button("btn wide", "mdi:magnify", words.seek, () => this._look("search")), this._button("btn", "mdi:shield-check-outline", words.check, () => this._look("check")), this._button("btn", "mdi:history", words.past, () => this._look("past"))),
        this._button("btn", "mdi:tune-variant", words.fit, () => this._adapt()));
    }

    /** Before leaving or going to bed, or to see what happened. */
    _look(what) {
      this._looking = what;
      this._selected = null;
      this._bulkRefused = false;
      this._older = false;
      this._wanted = "";
      if (what === "past") { this._past = null; this._loadPast(); }
      this._render();
      this._content.querySelector(".looking, .now")?.scrollIntoView({ block: "nearest" });
      if (what === "search") this._content.querySelector('[data-focus="seek"]')?.focus();
    }

    /** The position of a window handle. Its contacts are diagnostics and not among the states of a device here. */
    _isHandle(entity) {
      return entity.startsWith("sensor.") && this._hass.entities?.[entity]?.translation_key === "handle_state";
    }

    /** Whether nobody knows if a device is on, open or raising an alarm. That is never told as off, shut or quiet. */
    _isUnsure(id, now) {
      const group = this._groupOf(id);
      const kind = this._kind(id);
      if (group === "other") return false;
      if (group !== "wing") {
        // Who disables a lamp does so on purpose, and it has a line of its own. A detector that cannot warn is no good news.
        if (now?.disabled) return ["smoke", "leak", "gas", "co", "siren"].includes(kind);
        if (now?.tone === "away" || now?.unsure) return true;
        const { outputs = [], alarms = [] } = this._outputs().get(this._gateway.live[id]?.id) || {};
        const all = (entities) => entities.every((entity) => this._isKnown(entity));
        const named = (domain) => outputs.filter((entity) => entity.startsWith(`${domain}.`));
        if (group === "cover") return !named("cover").length || !all(named("cover"));
        if (group === "light" || ["switch", "plug"].includes(kind)) {
          const lamps = named("light").length ? named("light") : named("switch");
          return !lamps.length || !all(lamps);
        }
        // A detector can watch for several things, and each of them counts.
        if (["smoke", "leak", "gas", "co"].includes(kind)) {
          const watched = alarms.filter((entity) => this._hass.entities?.[entity]?.translation_key !== "past_leak_detection"
            && (!this._hass.states[entity] || HAZARDS.includes(this._hass.states[entity].attributes.device_class)));
          return !watched.length || !all(watched);
        }
        // It has no state to go by, or none that says anything.
        return !now && !this._statesOf(id).some(({ entity_id: entity }) => this._isKnown(entity));
      }
      if (now?.unsure) return true;
      if (!now || now.tone === "away" || now.disabled) return true;
      const known = ({ state }) => !["unknown", "unavailable"].includes(state);
      const domain = { lock: "lock", garage: "cover" }[this._kind(id)];
      if (domain) return !this._statesOf(id, domain).some(known);
      return !this._statesOf(id).some((state) => known(state) && (state.entity_id.startsWith("cover.") || this._isHandle(state.entity_id) || WINGS.includes(state.attributes.device_class)));
    }

    /** Every word counts, in the name, the room, the floor or the kind of device. */
    _hits() {
      const plain = (text) => text.toLowerCase().normalize("NFD").replace(/\p{M}/gu, "").replaceAll("ß", "ss");
      const wanted = plain(this._wanted).split(/\s+/).filter(Boolean);
      if (!wanted.length) return [];
      const hits = new Map();
      for (const { name: floor, places } of this._gateway.floors) {
        for (const id of Object.keys(places)) {
          const name = plain(this._nameOf(id));
          const all = [name, plain(this._device(id)?.area || ""), plain(floor), plain(this._texts.kinds[this._kind(id)] || ""), plain(this._say.groups[this._groupOf(id)] || "")].join(" ");
          if (!hits.has(id) && wanted.every((word) => all.includes(word))) hits.set(id, name.startsWith(wanted[0]) ? 0 : name.includes(wanted[0]) ? 1 : 2);
        }
      }
      return [...hits].sort(([a, first], [b, second]) => first - second || this._nameOf(a).localeCompare(this._nameOf(b), this._german ? "de" : "en", { numeric: true })).map(([id]) => id);
    }

    _found() {
      const words = this._say;
      if (!this._wanted.trim()) return [el("p", { className: "muted" }, words.seek_hint)];
      const hits = this._hits();
      if (!hits.length) return [el("p", { className: "muted", role: "status" }, words.seek_none)];
      return [...hits.slice(0, MOST_HITS).map((id) => {
        const node = this._rowOf(id, true);
        node.lastChild.replaceWith(el("b", { className: "show" }, words.show));
        return node;
      }), hits.length > MOST_HITS && el("p", { className: "muted" }, this._fill(words.more_listed, { number: hits.length - MOST_HITS }))].filter(Boolean);
    }

    _searchCard() {
      const words = this._say;
      const field = el("input", { type: "search", placeholder: words.seek, "aria-label": words.seek, autocomplete: "off", enterKeyHint: "search", value: this._wanted,
        oninput: () => { this._wanted = field.value; this._matches.replaceChildren(...this._found()); },
        onkeydown: (event) => { const [first] = event.key === "Enter" && !event.isComposing ? this._hits() : []; if (first) this._goTo(first); } });
      field.dataset.focus = "seek";
      this._matches = el("div", { className: "matches" }, ...this._found());
      return el("div", { className: "card looking" }, el("h2", {}, words.seek), el("label", { className: "seek" }, icon("mdi:magnify"), field), this._matches,
        this._button("btn toggle", "mdi:check", words.done, () => this._look(null)));
    }

    /** The name of a device in a list, with its room when the list has the name twice. */
    _nameAmong(id, ids) {
      const name = this._nameOf(id);
      const room = ids.some((other) => other !== id && this._nameOf(other) === name) && this._device(id)?.area;
      return room ? `${name} · ${room}` : name;
    }

    _checkCard() {
      const words = this._say;
      const live = [...new Set(this._gateway.floors.flatMap((floor) => Object.keys(floor.places)))].map((id) => [id, this._liveOf(id)]);
      const pick = (test) => live.filter(([id, now]) => test(id, now || {})).map(([id]) => id);
      const wings = pick((id) => this._groupOf(id) === "wing");
      const parts = {
        alarm: pick((_, now) => now.alarm),
        open: pick((id, now) => now.on && (this._groupOf(id) === "wing" || ["tap", "sprinkler"].includes(this._kind(id)))),
        lit: pick((id, now) => now.on && this._groupOf(id) === "light"),
        runs: pick((id, now) => now.on && ["oven", "coffee", "tv", "speaker"].includes(this._kind(id))),
        unsure: live.filter(([id, now]) => (["wing", "light", "safety"].includes(this._groupOf(id)) || ["oven", "tap", "sprinkler"].includes(this._kind(id))) && this._isUnsure(id, now)).map(([id]) => id),
      };
      const found = Object.values(parts).some((ids) => ids.length);
      const lamps = live.some(([id]) => this._groupOf(id) === "light");
      const away = this._hass.connected === false || this._lost;
      const [tone, sign, text] = away ? ["warn", "mdi:lan-disconnect", words.check_lost] : found
        ? [parts.alarm.length ? "bad" : "warn", "mdi:exclamation-thick", words.check_found]
        : ["good", "mdi:check-bold", wings.length && lamps ? words.check_good : wings.length ? words.check_shut : lamps ? words.check_dark : words.check_none];
      const lit = parts.lit.filter((id) => this._lit(id).length);
      // Lamps are many and all need the same, so their names are enough.
      const shining = parts.lit.flatMap((id) => this._lampsOf(id));
      const chip = ({ id, part }) => {
        const node = el("button", { type: "button", className: "name", onclick: () => this._goTo(id) }, part ? this._whoName({ id, part }) : this._nameAmong(id, parts.lit));
        node.dataset.focus = `listed ${part || id}`;
        return node;
      };
      const section = ([part, ids]) => el("section", { className: `part ${PARTS[part][1]}` },
        el("h3", {}, icon(PARTS[part][0]), el("span", {}, words.check_parts[part]), el("b", {}, String(part === "lit" ? shining.length : ids.length))),
        ...(part === "lit") ? [el("div", { className: "names" }, ...shining.map(chip))] : ids.slice(0, MOST_LISTED).map((id) => this._rowOf(id, true)),
        part !== "lit" && ids.length > MOST_LISTED && el("p", { className: "muted" }, this._fill(words.more_listed, { number: ids.length - MOST_LISTED })),
        part === "lit" && lit.length > 0 && this._button("btn toggle", "mdi:lightbulb-off-outline", words.all_lights_off, () => this._lightsOff(lit), { disabled: this._bulkBusy }));
      const calm = [["wing", "all_closed"], ["light", "all_off"], ["safety", "quiet"]].filter(([group]) => live.some(([id]) => this._groupOf(id) === group));
      return el("div", { className: "card looking" }, el("h2", {}, words.check),
        el("div", { className: `verdict ${tone}`, role: "status" }, icon(sign), el("span", {}, el("b", {}, text), el("small", {}, words.check_about))),
        ...(away ? [] : Object.entries(parts)).filter(([, ids]) => ids.length).map(section),
        !away && !found && calm.length > 0 && el("ul", { className: "calm" }, ...calm.map(([group, what]) => el("li", {}, icon(GROUPS[group][0]), el("span", {}, words.groups[group]), el("small", {}, words[what]), icon("mdi:check")))),
        this._bulkRefused && el("p", { role: "alert" }, words.refused),
        this._button("btn toggle", "mdi:check", words.done, () => this._look(null)));
    }

    /** What an entity did, in one word; null for what is not worth a line. */
    _deed(entity, state) {
      const [domain] = entity.split(".");
      const words = this._say.deeds;
      const { device_class: kind } = this._hass.states[entity]?.attributes || {};
      if (domain === "light" || domain === "switch") return { on: words.on, off: words.off }[state] || null;
      if (domain === "cover") return { open: words.open, closed: words.closed }[state] || null;
      if (domain === "lock") return { locked: words.locked, unlocked: words.unlocked, open: words.open, jammed: words.jammed }[state] || null;
      if (domain === "alarm_control_panel") return state === "triggered" ? words.alarm : null;
      if (domain === "siren") return { on: words.alarm, off: words.calm }[state] || null;
      if (domain === "event") return kind === "doorbell" ? words.rang : null;
      if (this._isHandle(entity)) return { open: words.open, tilted: words.tilted, closed: words.closed }[state] || null;
      if (domain !== "binary_sensor") return null;
      if (WINGS.includes(kind)) return { on: words.open, off: words.closed }[state] || null;
      return HAZARDS.includes(kind) ? { on: words.alarm, off: words.calm }[state] || null : null;
    }

    /** From the history of Home Assistant, which only tells a user what this user may see. Nothing is asked of a gateway. */
    async _loadPast() {
      const turn = this._pastTurn = (this._pastTurn || 0) + 1;
      this._pastAt = Date.now();
      const owner = new Map();
      for (const id of new Set(this._gateway.floors.flatMap((floor) => Object.keys(floor.places)))) {
        const group = this._groupOf(id);
        if (!["light", "cover", "wing", "safety"].includes(group) || this._isDisabled(id)) continue;
        const states = this._statesOf(id);
        // A switch that is shown as a light counts once, as the light.
        const shown = states.some(({ entity_id: entity }) => entity.startsWith("light."));
        const told = [];
        for (const { entity_id: entity, attributes } of states) {
          if (entity.startsWith("switch.") && (group !== "light" || shown)) continue;
          if (/^(light|switch|cover|lock|siren|alarm_control_panel)\./.test(entity) || (entity.startsWith("event.") && attributes.device_class === "doorbell") || this._isHandle(entity)
            || (entity.startsWith("binary_sensor.") && [...WINGS, ...HAZARDS].includes(attributes.device_class) && this._hass.entities?.[entity]?.translation_key !== "past_leak_detection")) told.push(entity);
        }
        // Two lamps or blinds at one device go their own ways, so each has its own line.
        const apart = told.length > 1 && ["light", "cover"].includes(group);
        for (const entity of told) owner.set(entity, { id, part: apart ? entity : null });
      }
      let past = [];
      try {
        const answer = owner.size ? await super._send({ type: HISTORY, start_time: new Date(Date.now() - PAST_MS).toISOString(), entity_ids: [...owner.keys()], minimal_response: true, no_attributes: true }) : {};
        for (const [entity, states] of Object.entries(answer)) {
          // The first one is how it was before. After a silence the same state is no news.
          let last = states[0]?.s;
          for (const { s: state, lc, lu } of states.slice(1)) {
            if (["unknown", "unavailable", "opening", "closing", "locking", "unlocking"].includes(state) || state === last) continue;
            const before = last;
            last = state;
            const deed = ["unknown", "unavailable"].includes(before) ? null : this._deed(entity, state);
            if (deed) past.push({ ...owner.get(entity), group: this._groupOf(owner.get(entity).id), deed, at: (lc ?? lu) * 1000 });
          }
        }
        past.sort((a, b) => b.at - a.at);
      } catch (_) {
        // The recorder may be switched off, or Home Assistant is away. The card says so.
        past = false;
      }
      if (turn !== this._pastTurn) return;
      this._past = past;
      if (this._looking === "past") this._refresh(true);
    }

    /** Many lamps that go off together are one event. */
    _events() {
      const events = [];
      const isSame = (one) => (other) => one.id === other.id && one.part === other.part;
      for (const one of this._past || []) {
        const last = events.at(-1);
        if (last && last.group === one.group && last.deed === one.deed && last.at - one.at < 60000) {
          if (!last.who.some(isSame(one))) last.who.push(one);
        } else events.push({ ...one, who: [one] });
      }
      // Doors, locks and alarms keep every line. Of a lamp or a blind the last state matters.
      const lines = [];
      for (const one of events) {
        const same = ["light", "cover"].includes(one.group) && one.who.length === 1
          && lines.find(({ who, first }) => who.length === 1 && isSame(one)(who[0]) && first - one.at < AGAIN_MS);
        if (same) {
          same.times += 1;
          same.first = one.at;
        } else lines.push({ ...one, times: 1, first: one.at });
      }
      return lines;
    }

    _whenOf(at) {
      const language = this._german ? "de" : "en";
      const minutes = Math.floor((Date.now() - at) / 60000);
      if (minutes < 1) return this._say.just_now;
      if (minutes < 60) return new Intl.RelativeTimeFormat(language, { style: "short" }).format(-minutes, "minute");
      return clockTexts(this._hass, at)[0];
    }

    /** Where the card is wide, the newest are on the left and the older ones beside them. */
    _timeline(nodes) {
      const rows = Math.ceil(nodes.length / 2);
      nodes[rows]?.classList.add("over");
      const list = el("div", { className: "events" }, ...nodes);
      list.style.setProperty("--rows", rows);
      return list;
    }

    /** A device by its name; one of its outputs also by its own. */
    _whoName({ id, part }) {
      const name = this._nameOf(id);
      const state = part && this._hass.states[part];
      const own = state && this._entityName(state, this._device(id)?.name || name);
      return own && own !== name ? `${name} · ${own}` : name;
    }

    _pastCard() {
      const words = this._say;
      const all = this._events().slice(0, MOST_EVENTS);
      // One more line takes no more room than the button for it.
      const short = all.length > FIRST_EVENTS + 1;
      const events = short && !this._older ? all.slice(0, FIRST_EVENTS) : all;
      const { off, closed, locked, calm, alarm } = words.deeds;
      const say = ({ who, group, deed, at, times }) => {
        const one = who.length === 1;
        const [{ id, part }] = who;
        const names = who.map((each) => this._whoName(each));
        const about = one ? [deed, times > 1 && this._fill(words.changes, { number: times }), part ? this._roomOf(id, part) : this._device(id)?.area] : [deed, names.length > 3 ? `${names.slice(0, 2).join(", ")} +${names.length - 2}` : names.join(", ")];
        const node = el(one ? "button" : "div", { className: `event ${deed === alarm ? "raised" : [off, closed, locked, calm].includes(deed) ? "" : `on is-${group}`}`, ...(one ? { type: "button", onclick: () => this._goTo(id) } : {}) },
          icon(one ? this._iconOf(id) : GROUPS[group][0]), el("span", {}, el("b", {}, one ? names[0] : `${words.groups[group]} (${who.length})`), el("small", {}, about.filter(Boolean).join(" · "))), el("time", {}, this._whenOf(at)));
        if (one) node.dataset.focus = `past ${at} ${part || id}`;
        return node;
      };
      const today = new Date().toDateString();
      const isToday = ({ at }) => new Date(at).toDateString() === today;
      const day = (name, some) => some.length ? [el("h3", {}, name), this._timeline(some.map(say))] : [];
      const more = short && this._button("btn toggle", this._older ? "mdi:chevron-up" : "mdi:chevron-down", this._older ? words.less : this._fill(words.older, { number: all.length - FIRST_EVENTS }), () => { this._older = !this._older; this._render(); }, { "aria-expanded": String(Boolean(this._older)) });
      if (more) more.dataset.focus = "older";
      return el("div", { className: "card looking" }, el("h2", {}, words.past), el("p", { className: "muted" }, words.past_about),
        ...(this._past === null ? [el("p", { className: "muted", role: "status" }, words.loading)] : this._past === false ? [el("p", { role: "alert" }, words.past_failed)]
          : events.length ? [...day(words.today, events.filter(isToday)), ...day(words.yesterday, events.filter((event) => !isToday(event)))] : [el("p", {}, words.past_none)]), more,
        this._button("btn toggle", "mdi:check", words.done, () => this._look(null)));
    }

    /** What is set once and then left alone, so that the list beside the plan only tells how the house is doing. */
    _adapt() {
      this._adapting = !this._adapting;
      this._selected = null;
      this._render();
      this._content.querySelector(".fitting, .now")?.scrollIntoView({ block: "nearest" });
    }

    _adaptCard() {
      const words = this._say;
      const line = (key, sign, text, shown, run) => {
        const node = this._button("group", sign, el("span", {}, text), run, { "aria-pressed": String(shown), title: `${text}: ${shown ? words.shown : words.hidden}` });
        node.append(icon(shown ? "mdi:eye" : "mdi:eye-off-outline"));
        node.lastChild.classList.add("eye");
        node.dataset.focus = `fit ${key}`;
        return node;
      };
      const ids = this._gateway.floors.flatMap((floor) => Object.keys(floor.places));
      const found = Object.keys(GROUPS).filter((group) => ids.some((id) => this._groupOf(id) === group));
      const large = el("input", { type: "checkbox", role: "switch", checked: this._big, onchange: () => { this._big = large.checked; keep(BIG_KEY, this._big ? "on" : "off"); this._render(); } });
      large.dataset.focus = "fit big";
      return el("div", { className: "card fitting" }, el("h2", {}, words.fit), el("h3", {}, words.fit_screen),
        el("label", { className: "larger" }, el("span", {}, words.big, el("small", {}, words.big_text)), large),
        !this._planless && el("h3", {}, words.fit_shows), !this._planless && el("p", { className: "muted" }, words.fit_text),
        !this._planless && el("div", { className: "groups" }, ...found.map((group) => line(group, GROUPS[group][0], words.groups[group], this._isShown(group), () => this._showGroups({ [group]: !this._isShown(group) }))),
          line("names", "mdi:label-outline", words.names, this._showsNames, () => { this._tagged = !this._showsNames; keep(NAMES_KEY, this._tagged ? "on" : "off"); this._render(); }),
          this._sharesAutomations && line("lines", "mdi:transit-connection-variant", words.lines, this._showsLines, () => { this._showsLines = !this._showsLines; keep(LINES_KEY, this._showsLines ? "on" : "off"); this._render(); })),
        !this._planless && !found.every((group) => this._isShown(group)) && this._button("btn", "mdi:eye", words.all, () => this._showGroups(Object.fromEntries(found.map((group) => [group, true])))),
        this._admin && !this._full && el("h3", {}, words.fit_all),
        this._admin && !this._full && !this._planless && this._button("btn", "mdi:plus", words.offer, () => this._offer()),
        this._admin && !this._full && this._button("btn", "mdi:palette-outline", words.choose_scenes, () => this._choose()),
        this._button("run toggle", "mdi:check", words.done, () => this._adapt()));
    }

    _offer() {
      this._offering = !this._offering;
      this._choosing = this._adapting = this._house = false;
      this._selected = null;
      this._choicesFor.clear();
      this._render();
    }

    /** The devices that Home Assistant has besides OPUS, each with the room that fits. */
    _offerCard() {
      const words = this._say;
      const homes = this._homes();
      const rooms = this._gateway.floors.flatMap((floor) => [...new Set(floor.rooms.map(({ name }) => name).filter(Boolean))].map((name) => ({ floor, name })));
      const keyOf = ({ floor, name }) => `${floor.id} ${name}`;
      const chosen = (device) => this._choicesFor.get(device.id) ?? (device.sure ? keyOf(device.choices[0]) : "");
      const take = this._button("run toggle", "mdi:check", "", () => this._takeOver(homes.map((device) => [device, rooms.find((room) => keyOf(room) === chosen(device))]).filter(([, room]) => room)));
      const count = () => {
        const number = homes.filter((device) => chosen(device)).length;
        take.lastChild.textContent = number === 1 ? words.take_one : this._fill(words.take, { number });
        take.disabled = !number;
      };
      take.append(document.createTextNode(""));
      const row = (device) => {
        const select = el("select", { "aria-label": device.name, onchange: () => { this._choicesFor.set(device.id, select.value); count(); } }, el("option", { value: "" }, words.skip),
          // What may fit comes first.
          ...[...device.choices, ...rooms.filter((room) => !device.choices.some((other) => keyOf(other) === keyOf(room)))].map((room) => el("option", { value: keyOf(room) }, this._gateway.floors.length > 1 ? `${room.name} · ${room.floor.name}` : room.name)));
        select.value = chosen(device);
        return el("div", { className: "offer" }, el("p", {}, icon(MORE_ICONS[device.kind] || KIND_ICONS[device.kind]), device.name), select);
      };
      const [fits, rest] = [homes.filter((device) => device.choices.length), homes.filter((device) => !device.choices.length)];
      count();
      return el("div", { className: "card" }, el("h2", {}, words.offer), el("p", { className: "muted" }, homes.length ? words.offer_text : words.empty),
        this._gateway.floors.some(({ places }) => Object.keys(places).some((id) => !this._own.has(id))) && el("p", { className: "muted" }, words.move),
        homes.length > 0 && take, ...fits.map(row), rest.length > 0 && el("details", {}, el("summary", {}, this._fill(words.rest, { number: rest.length })), ...rest.map(row)));
    }

    /** Put the confirmed devices into their rooms, where the floor plan would put its own. */
    async _takeOver(found) {
      this._batch = new Map();
      for (const [{ key }] of found) this._know(key);
      // Their entities count from now on, not only after the next reading.
      this._outputsOf = null;
      for (const floor of this._gateway.floors) {
        const here = found.filter(([, room]) => room.floor.id === floor.id).map(([device, { name }]) => ({ ...device, room: name }));
        if (here.length) this._fillRooms(floor, here, []);
      }
      const batch = this._batch;
      this._batch = null;
      this._choicesFor.clear();
      for (const [floor, places] of batch) this._sendLater(`batch ${floor}`, { type: `${COMMAND}/place`, floor_id: floor, places });
      this._render();
    }

    _cards() {
      const id = this._selected;
      const error = this._error && el("div", { className: "card alert", role: "alert" }, icon("mdi:alert-circle"), el("p", {}, this._texts.errors[this._error] || this._texts.errors.other));
      // On the list of the rooms the chosen device opens in its place, if it has one.
      const about = id !== null && !(this._planless && this._hasLine(id)) && this._device(id) ? [this._controlCard(id), ...(this._offering ? [] : [...this._linkCards(id), ...this._automationCards(id)])] : [];
      return [error, ...about, this._offering ? this._offerCard() : this._choosing ? this._sceneCard() : this._adapting ? this._adaptCard() : this._looking === "check" ? this._checkCard() : this._looking === "past" ? this._pastCard() : this._looking === "search" ? this._searchCard() : this._nowCard()].filter(Boolean);
    }

    /** Draw the cards anew when something they show has changed. */
    _refresh(now = false) {
      if (!this._cardsNode?.isConnected || this._sliding || this._offering && !now) return;
      const ids = this._gateway.floors.flatMap((floor) => Object.keys(floor.places));
      const key = JSON.stringify([ids.map((id) => { const live = this._liveOf(id); return live && [live.tone, live.text]; }),
        this._selected && this._switchable(this._selected).map(({ state, attributes }) => [state, attributes.brightness, attributes.current_position, attributes.temperature, attributes.volume_level]),
        this._choosing && Object.keys(this._hass.states).filter((entity) => STARTED.includes(entity.split(".")[0]))]);
      if (!now && key === this._sideKey) return;
      this._sideKey = key;
      if (this._planless) this._drawRooms();
      const focus = this.shadowRoot.activeElement;
      // While somebody types the field stays: a new one would close the keyboard of a phone.
      if (this._looking === "search" && focus && focus.dataset.focus === "seek" && this._matches?.isConnected) {
        const typed = this._matches;
        const card = typed.closest(".looking");
        // The card of a chosen device above it still has to tell the news.
        const others = this._cards().filter((node) => !node.classList.contains("looking"));
        this._matches = typed;
        typed.replaceChildren(...this._found());
        for (const old of [...this._cardsNode.children]) if (old !== card) old.remove();
        card.before(...others);
        return;
      }
      const named = focus?.dataset?.focus;
      const at = [...this._cardsNode.querySelectorAll("button, input")].indexOf(focus);
      const top = this._cardsNode.scrollTop;
      this._cardsNode.replaceChildren(...this._cards());
      this._cardsNode.scrollTop = top;
      if (at < 0) return;
      // The lists change their length: a button with a name is found by it, never the next one in its place.
      const all = [...this._cardsNode.querySelectorAll("button, input")];
      (named ? all.find((node) => node.dataset.focus === named) : all[at])?.focus({ preventScroll: true });
    }

    _showLive(fresh = false) {
      super._showLive(fresh);
      if (this._waits.size && this._hass?.states) this._check();
      for (const mark of this._frame?.querySelectorAll(".mark") || []) {
        const told = this._replies.get(mark.dataset.focus.slice(5));
        mark.classList.toggle("answered", told?.good === true);
        mark.classList.toggle("silent", told?.good === false);
      }
      this._showSought();
      if (this._gateways) this._refresh();
      // A scene that was renamed or taken away in Home Assistant shows it at once.
      const scenes = JSON.stringify(this._gateways ? this._sceneStates().map(({ entity_id: entity, attributes }) => [entity, attributes.friendly_name, attributes.icon]) : []);
      if (scenes !== this._scenesKey) { this._scenesKey = scenes; if (!fresh) this._showScenes(); }
      const lost = this._hass?.connected === false;
      if (this._banner) this._banner.hidden = !lost && !this._lost;
    }

    // -- frame of the page ----------------------------------------------------------

    _build() {
      this._head = el("div", { className: "top" });
      this._content = el("div", { className: "stage" });
      this._banner = el("p", { role: "status", hidden: true }, this._say.failed);
      this._main = el("main", {}, this._banner, this._content);
      this._main.style.setProperty("--away", `${AWAY}px`);
      this._main.style.setProperty("--least", "260px");
      this._night = el("button", { type: "button", className: "dark", hidden: true, "aria-label": this._say.dark, onclick: () => { this._night.hidden = true; } }, el("b", { className: "clock" }));
      this.shadowRoot.replaceChildren(el("style", { textContent: STYLE + HOUSE_STYLE }), this._head, this._main, this._night);
      this._render();
    }

    _render() {
      // Under a finger the plan stays; it is drawn when the finger lets go.
      if (this._pulling || this._feeling) return;
      if (this._off || !this._gateways) {
        this._frame = null;
        this._head.replaceChildren(...this._headParts([]));
        this._content.replaceChildren(el("p", { className: "muted", role: "status" }, this._off ? this._say.not_shown : this._lost ? this._say.failed : this._say.loading));
        return;
      }
      this.toggleAttribute("big", this._big);
      this._head.classList.toggle("slim", this._content.clientWidth > 560 && this._content.clientWidth < 860);
      const before = this._head.querySelector(".floors-row")?.scrollLeft || 0;
      this._head.replaceChildren(...this._headParts(this._planless ? [] : this._gateway.floors));
      const row = this._head.querySelector(".floors-row");
      const tab = row.querySelector("[aria-pressed=true]");
      // On a phone not every floor fits: the chosen one comes into sight, and the row then stays where it is swiped to.
      const chosen = tab?.dataset.focus;
      row.scrollLeft = !tab || chosen === this._tabShown ? before : Math.max(0, tab.offsetLeft + tab.offsetWidth + 12 - row.offsetLeft - row.clientWidth);
      this._tabShown = chosen;
      this._main.style.setProperty("--away", `${this._away}px`);
      super._render();
      this._tellLines();
    }

    /** What stands above and below the plan; the scenes take a row of it. */
    get _away() {
      return Math.round(AWAY * (this._big ? BIG : 1)) + (this._gateways && !this._offering && this._sceneStates().length ? SCENES_HIGH : 0) + (this._gateways && (this._open !== null || this._house) ? CRUMB_HIGH : 0)
        // A tall plan leaves the beginning of the cards in sight.
        + (this._stacked ? Math.round(window.innerHeight / 4) : 0);
    }

    get _tall() {
      return Math.max(260, window.innerHeight - this._away);
    }

    get _besideWidth() {
      return this._wide ? Math.round(300 * (this._big ? BIG : 1)) + 20 : 0;
    }

    /** A tablet held upright has the room below the plan, not beside it. */
    get _stacked() {
      return super._wide && window.innerHeight > window.innerWidth && this._content.clientWidth < 1100;
    }

    get _wide() {
      return super._wide && !this._stacked;
    }

    _fit() {
      this._content.classList.toggle("wide", this._wide);
      this._content.classList.toggle("stacked", this._stacked);
      return false;
    }

    /** The time with the date below it. */
    _clock() {
      const [time, date] = clockTexts(this._hass);
      return [time, el("span", {}, date)];
    }

    _headParts(floors) {
      const words = this._say;
      this._menu = el("ha-menu-button");
      this._menu.hass = this._hass;
      this._menu.narrow = this._narrow;
      this._menu.hidden = Boolean(this._full);
      this._time = el("div", { className: "clock" }, ...this._clock());
      const tool = (sign, text, run, props = {}) => {
        const node = this._button("chip tool", sign, el("span", { className: "words" }, text), run, { title: text, "aria-label": text, ...props });
        node.dataset.focus = `tool ${sign}`;
        return node;
      };
      const units = new Set(floors.map(({ unit }) => unit)).size > 1;
      const whole = this._gateways && this._hasHouse && this._button("chip", null, this._small ? words.house_short : this._texts.house, () => { this._selected = null; this._showHouse(); },
        { "aria-pressed": String(Boolean(this._house)), title: this._texts.house, "aria-label": this._texts.house });
      if (whole) whole.dataset.focus = "house";
      return [this._menu, this._time, el("div", { className: "row floors-row", role: "group", "aria-label": this._texts.floors }, whole, ...floors.map((floor) => {
        const node = this._button("chip", isOutside(floor.name) ? "mdi:tree-outline" : null, units && floor.unit ? `${floor.unit}: ${floor.name}` : floor.name, () => {
          this._floorId = floor.id;
          this._selected = this._open = null;
          this._house = false;
          this._zoom = 0;
          this._render();
        }, { "aria-pressed": String(!this._house && floor === this._floor) });
        node.dataset.focus = `floor ${floor.id}`;
        return node;
      })), el("span", { className: "space" }),
      // Everything else that can be chosen stands beside the plan.
      this._offering && tool("mdi:check", words.done, () => this._offer(), { "aria-pressed": "true" }),
      tool(this._full ? "mdi:fullscreen-exit" : "mdi:fullscreen", this._full ? words.leave_full : words.full, () => this._setFull(!this._full))].filter(Boolean);
    }

    _parts() {
      if (!this._gateway.floors.length) {
        return [el("div", { className: "card empty" }, el("p", {}, this._say.no_floor), this._admin && this._anchor(EDITOR, { className: "btn" }, this._say.draw))];
      }
      this._scenesNode = el("div", { className: "scenes-box" }, ...this._sceneRow());
      if (!this._hasHouse) this._house = false;
      this._cardsNode = el("div", { className: "side" }, ...this._cards());
      this._sideKey = null;
      if (this._planless) {
        this._paper = null;
        this._roomsNode = el("div", { className: "homerooms" }, ...this._roomCards());
        return [el("div", { className: "work beside" }, el("div", { className: "stage" }, this._scenesNode, this._roomsNode, this._drawNote()), this._cardsNode)];
      }
      const crumb = this._crumb();
      const stage = el("div", { className: "stage" }, this._scenesNode, ...(crumb ? [crumb] : []), this._house ? this._houseDrawing() : this._drawing());
      return [el("div", { className: "work beside" }, stage, this._cardsNode)];
    }

    // -- the rooms without a plan ------------------------------------------------------

    /** Only somebody who may draw one is told about the plan, and only where it can be drawn. */
    _drawNote() {
      const words = this._say;
      if (!this._admin) return "";
      return el("div", { className: "card empty" }, el("p", { className: "muted" }, words.draw_later), !this._small && this._anchor(EDITOR, { className: "btn" }, words.draw));
    }

    /** Wall switches only report, and what is disabled says nothing: neither is on the list. */
    _hasLine(id) {
      return this._groupOf(id) !== "other" && !this._isDisabled(id);
    }

    /** Each room with its devices; on a phone a room opens with a tap, so that all of them fit on the screen. */
    _roomCards() {
      const words = this._say;
      const rooms = new Map();
      for (const id of Object.keys(this._floor.places)) {
        if (!this._hasLine(id)) continue;
        const room = this._device(id).area;
        rooms.set(room, [...(rooms.get(room) || []), id]);
      }
      const compare = (a, b) => a.localeCompare(b, this._german ? "de" : "en", { numeric: true });
      const order = Object.keys(GROUPS);
      return [...rooms].sort(([a], [b]) => (a ? b ? compare(a, b) : -1 : 1)).map(([room, ids]) => {
        ids.sort((a, b) => order.indexOf(this._groupOf(a)) - order.indexOf(this._groupOf(b)) || compare(this._nameOf(a), this._nameOf(b)));
        const open = ids.includes(this._selected) || (this._roomsOpen.get(room) ?? this._content.clientWidth >= NAMED_WIDTH);
        const live = ids.map((id) => [id, this._liveOf(id)]);
        const alarm = live.some(([, now]) => now?.alarm);
        const head = el("button", { type: "button", className: `homehead${alarm ? " raised" : ""}`, "aria-expanded": String(open), onclick: () => {
          if (open && ids.includes(this._selected)) this._selected = null;
          this._roomsOpen.set(room, !open);
          this._refresh(true);
        } }, el("span", {}, el("b", {}, room || words.no_room), el("small", {}, alarm ? words.raised : this._roomText(live))), icon(open ? "mdi:chevron-up" : "mdi:chevron-down"));
        head.dataset.focus = `room ${room}`;
        // A device of this room may have a lamp in the next one, which stays on.
        const lamps = ids.flatMap((id) => this._lampsOf(id)).filter((lamp) => lamp.room === (room || "") && this._lit(lamp.id).length);
        const off = open && lamps.length > 1 && this._button("btn toggle", "mdi:lightbulb-off-outline", words.room_lights_off, () => this._lightsOff(ids, room || ""), { disabled: this._bulkBusy });
        if (off) off.dataset.focus = `dark ${room}`;
        return el("section", { className: "card homeroom" }, head, ...(open ? live.flatMap(([id, now]) => this._homeDevice(id, now)) : []), off,
          off && this._bulkRefused && el("p", { role: "alert" }, words.refused));
      });
    }

    /** What is going on in a room, in a few words: "2 on · 1 open · 21°". */
    _roomText(live) {
      const words = this._say;
      const parts = ["light", "power", "cover", "wing"].map((group) => {
        const own = live.filter(([id]) => this._groupOf(id) === group);
        return this._activeIn(group, own).length || own.some(([id, now]) => this._isUnsure(id, now)) ? `${words.groups[group]}: ${this._stateOf(group, own)}` : null;
      });
      const climate = live.filter(([id]) => this._groupOf(id) === "climate");
      const degrees = climate.length && this._stateOf("climate", climate);
      return [...parts, /\d°/.test(degrees) && degrees].filter(Boolean).join(" · ") || words.all_quiet;
    }

    /** A device with what is needed most beside it; a tap on its name opens everything else below. */
    _homeDevice(id, now) {
      const open = id === this._selected;
      const refused = this._lineRefused === id && !open;
      const about = refused ? this._say.refused : this._replies.get(id)?.good === false && !open ? this._say.silent : now?.text;
      const name = el("button", { type: "button", className: "item", "aria-expanded": String(open), onclick: () => { this._selected = open ? null : id; this._sure = null; this._refused = false; this._lineRefused = null; this._refresh(true); } },
        icon(now?.icon || this._iconOf(id)), el("span", {}, this._nameOf(id), about && el("small", refused ? { role: "alert" } : {}, about)));
      name.dataset.focus = `device ${id}`;
      const tone = now?.alarm || refused ? " bad" : now?.tone?.split(" ").includes("lit") ? " is-lit" : now?.on ? " is-on" : "";
      return [el("div", { className: `homeline${tone}` }, name, this._quick(id)),
        ...(open ? [this._controlCard(id), ...this._linkCards(id), ...this._automationCards(id)] : [])];
    }

    /** On and off, or up, stop and down. What asks first or has several outputs is only switched in its card. */
    _quick(id) {
      const words = this._say;
      const states = this._switchable(id).filter(({ state }) => state !== "unavailable");
      const [state] = states;
      if (states.length !== 1 || this._isDisabled(id)) return null;
      const [domain] = state.entity_id.split(".");
      const name = this._nameOf(id);
      if (["light", "switch"].includes(domain)) {
        const on = state.state === "on";
        const known = this._isKnown(state.entity_id);
        const node = el("button", { type: "button", className: known ? "onoff" : "onoff unsure", role: "switch", "aria-checked": String(on), "aria-label": known ? name : `${name}: ${this._texts.live.unknown}`, onclick: () => this._act(state, on ? "turn_off" : "turn_on", {}, id) }, el("i"));
        node.dataset.focus = `quick ${id}`;
        return node;
      }
      if (domain !== "cover" || GUARDED.includes(state.attributes.device_class)) return null;
      return el("span", { className: "moves" }, ...[["open_cover", "mdi:arrow-up", words.up], ["stop_cover", "mdi:stop", words.stop], ["close_cover", "mdi:arrow-down", words.down]].map(([action, sign, text]) => {
        const node = this._button("btn round", sign, "", () => this._act(state, action, {}, id), { "aria-label": `${name}: ${text}`, title: text });
        node.dataset.focus = `${action} ${id}`;
        return node;
      }));
    }

    /** Draw the rooms again in their place, with the focus where it was. */
    _drawRooms() {
      if (!this._roomsNode?.isConnected) return;
      const focus = this.shadowRoot.activeElement;
      const all = () => [...this._roomsNode.querySelectorAll("button, input")];
      const at = all().indexOf(focus);
      const named = focus?.dataset?.focus;
      this._roomsNode.replaceChildren(...this._roomCards());
      if (at < 0) return;
      (named ? all().find((node) => node.dataset.focus === named) : all()[at])?.focus({ preventScroll: true });
    }

    // -- a tablet at the wall ---------------------------------------------------------

    /** Hide the menu of Home Assistant; the browser fills the screen only after a tap. */
    _setFull(on, tapped = true) {
      this._full = on;
      window.dispatchEvent(new CustomEvent("hass-kiosk-mode", { detail: { enable: on } }));
      if (tapped) {
        keep(FULL_KEY, on ? "on" : "off");
        const root = document.documentElement;
        if (on) root.requestFullscreen?.().catch(() => {});
        else if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
      }
      // On the wall nothing is set up.
      if (on) this._choosing = false;
      if (on) this._stayOn();
      else {
        this._lock?.release().catch(() => {});
        this._lock = null;
        if (this._night) this._night.hidden = true;
      }
      if (this._head) this._render();
    }

    /** Ask the tablet to leave its screen on, where the browser can. */
    async _stayOn() {
      try {
        this._lock = await navigator.wakeLock?.request("screen");
      } catch (_) {
        // Then the setting of the tablet decides.
      }
    }

    _tick() {
      if (this._time) this._time.replaceChildren(...this._clock());
      // A door bell rings for a minute, whether anything else is told or not.
      if (this._gateways && !document.hidden) this._showLive();
      if (this._looking === "past" && this._gateways && !document.hidden && Date.now() - this._pastAt > 30000) this._loadPast();
      if (!this._night || !this._gateways) return;
      const alarm = this._gateway.floors.some((floor) => Object.keys(floor.places).some((id) => this._liveOf(id)?.alarm));
      const dark = Boolean(this._full) && !alarm && !this._offering && Date.now() - this._touched > DARK_MS;
      // A window of Home Assistant that was left open does not shine through the night.
      if (dark && this._night.hidden) this._closeMore();
      if (dark && this._night.hidden && (this._selected !== null || this._open !== null || this._looking)) {
        this._selected = this._open = this._looking = null;
        this._render();
      }
      this._night.hidden = !dark;
      if (!dark) return;
      this._night.firstChild.replaceChildren(...this._clock());
      // Nothing stays on the same spot of the screen for hours.
      const minute = Math.floor(Date.now() / 60000);
      this._night.style.setProperty("--x", `${(minute % 7 - 3) * 4}vw`);
      this._night.style.setProperty("--y", `${(minute % 5 - 2) * 5}vh`);
    }
  }

  customElements.define("opus-house-view", OpusHouseView);
}

/** What Home Assistant opens; it loads the script of the floor plan and shows the page. */
class OpusHousePanel extends HTMLElement {
  set hass(hass) {
    this._hass = hass;
    if (this._view) this._view.hass = hass;
  }

  set narrow(narrow) {
    this._narrow = narrow;
    if (this._view) this._view.narrow = narrow;
  }

  set panel(panel) {
    this._panel = panel;
    this._load();
  }

  connectedCallback() {
    this._load();
  }

  async _load() {
    const address = this._panel?.config?.plan_module;
    if (!address || this._loading || this._view) return;
    this._loading = true;
    try {
      // The browser keeps a script whose parts did not all arrive, and gives the
      // same failure again. A new address has it fetched anew, with its parts.
      const again = this._tries ? `&try=${this._tries}` : "";
      define(await import(address + again));
      this._view = document.createElement("opus-house-view");
      this._view.narrow = this._narrow;
      this._view.hass = this._hass;
      this.replaceChildren(this._view);
    } catch (_) {
      // Home Assistant restarts or the network is away.
      this._tries = (this._tries || 0) + 1;
      setTimeout(() => { this._loading = false; this._load(); }, RETRY_MS);
      return;
    }
    this._loading = false;
  }
}

if (!customElements.get("opus-house-panel")) {
  customElements.define("opus-house-panel", OpusHousePanel);
}
