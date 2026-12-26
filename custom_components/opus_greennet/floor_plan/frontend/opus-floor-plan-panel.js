/**
 * Floor plan tab of the page of the Opus GreenNet integration: a picture of
 * each floor with the devices on it, coloured by how well they are received.
 *
 * Plain custom element without build step or external code. Everything that
 * comes from Home Assistant or the gateway is set as text, never as HTML. The
 * strengths come from the link plan and the last days, so nothing is asked of
 * the gateway. A picture is made smaller in the browser and kept by Home Assistant.
 */

const COMMAND = "opus_greennet/floor_plan";
const COMMAND_DEVICES = "opus_greennet/link_plan/get";
const COMMAND_DAYS = "opus_greennet/system_check/reception";
const TITLE = "Opus GreenNet Bridge";
const GATEWAY = "gateway";
const RETRY_MS = 3000;
const REFRESH_MS = 60000;
// Keep in step with store.py.
const NAME_LENGTH = 60;
const IMAGE_BYTES = 1500000;
const IMAGE_SIDES = [2400, 1800, 1300, 900];
const ZOOMS = [1, 1.5, 2, 3, 4];
const STEP = 0.01;
// Rooms: the smallest side, and how near walls stick to each other.
const ROOM_SIDE = 0.03;
const STICKY = 0.012;
const WALL = 0.03;
// Keep in step with store.py.
const MOST_ROOMS = 60;
// MAX_FLOORS in store.py.
const MOST_FLOORS = 40;
// The longer side of the picture in which walls are looked for.
const SEEN = 700;
// What is shorter than this share of the picture is taken for text or furniture.
// A slanted photo tears walls apart, so shorter pieces have their turn after that.
const WALL_LENGTHS = [0.26, 0.1];
// The same for looking for all rooms at once, where a wall may be drawn finer.
const SEEN_ROOMS = 1400;
// What a room is called until somebody chooses its name, in either language.
const UNNAMED = /^(?:Raum|Room) \d+$|^$/;
// The colours of the floors, mixed into the background.
// What the name of a file tells about its floor, in the order of the suggested names.
const NAME_HINTS = [/erdgeschoss|ground|(?:^|[^a-z])eg(?![a-z])/i, /obergeschoss|upper|(?:^|[^a-z])og(?![a-z])/i,
  /dach|attic|(?:^|[^a-z])dg(?![a-z])/i, /keller|basement|cellar|(?:^|[^a-z])[ku]g(?![a-z])/i, /garage|carport/i];
const TINTS = ["#4aa3df", "#f0a429", "#8e6ad8", "#4cae7c", "#23a9b8", "#e0719a"];

const TEXTS = {
  en: {
    views: { label: "View", list: "List", reception: "Reception", plan: "Floor plan" },
    intro: "Where your devices are and how well the gateway hears them.",
    loading: "Loading …",
    failed: "The page lost its connection. It tries again by itself.",
    starting: "Home Assistant is still connecting to this gateway …",
    no_gateway: "No gateway is set up.",
    unreadable: "The saved floor plans cannot be read. The Home Assistant log may say why.",
    gateway_choice: "Gateway",
    empty: { title: "Put your devices on a floor plan",
      text: "Take a photo of your floor plan or choose a picture of it. The page suggests the rooms and puts the devices into them. You only correct what is wrong.",
      pdf: "If you only have a PDF, take a screenshot of it.",
      privacy: "The picture stays in your Home Assistant. Only administrators see it.",
      picture: "Choose a picture", blank: "Start without a picture" },
    floor_names: ["Ground floor", "Upper floor", "Attic", "Basement", "Garage"], next_name: "Floor {number}",
    files: { title: "All plans", text: "Keep them as a file, or take them to another Home Assistant.", save: "Save as a file", load: "Load from a file",
      warning: "The file holds your pictures. Pass it on only if that is fine with you.",
      same_one: "A plan with this name exists already.", same: "{number} plans with these names exist already.",
      replace: "Replace", add: "Add as well", loaded_one: "1 plan was loaded.", loaded: "{number} plans were loaded.",
      left_out_one: "1 device does not exist here and is missing on the plans.", left_out: "{number} devices do not exist here and are missing on the plans.",
      first: "Load plans from a file", working: "Working on the plans …" },
    floors: "Floors", add_floor: "Add a plan", units: "Apartments", main_unit: "House",
    add: { title: "Another floor, a garage or an apartment", which: "What is it?", own: "Another name", unit: "It belongs to",
      new_unit: "Add an apartment", unit_name: "Name of the apartment, for example granny flat", several: "You can choose several pictures at once. Each becomes a floor of its own." },
    basis: { label: "Show reception", last: "Now", days: "Last 7 days" },
    names: "Names", picture: "Picture",
    modes: { label: "What to edit", devices: "Devices", rooms: "Rooms" },
    rooms: {
      intro: "Tap a room to choose its name. Is one missing? Tap where it is.", blank: "Tap where a room is, then drag its walls.",
      chosen: "Choose the name. Is a wall in the wrong place? Drag it by its handle.",
      looking: "Looking for the rooms in the picture …", nothing: "The page could not make out any rooms in this picture. Tap into each room to draw it.",
      start: "Name the rooms", next: "Next room", ready: "Arrange the devices",
      name: "Name of the room", own: "Another name", remove: "Delete", split: "Split", apart: "Make it a room of its own", none: "Room", fresh: "Room {number}",
      none_yet: "No room is drawn yet. Rooms turn your picture into a plain drawing.",
      count_one: "1 room is drawn.", count: "{number} rooms are drawn.",
      corner: "For an L-shaped room, draw two and give both the same name. A small room can lie on top of a large one.",
      again: "Look for the rooms again", sure: "This replaces all rooms that are drawn now.", yes: "Yes, look again",
      walls: ["left wall", "top wall", "right wall", "bottom wall"], wall: "{name}, {wall}",
      fill_one: "Put 1 device into its room", fill: "Put {number} devices into their rooms",
      fill_text: "They are spread out there. Then drag each to its real place.",
    },
    zoom_in: "Zoom in", zoom_out: "Zoom out",
    edit: "Edit", done: "Done",
    waiting_one: "1 device is not on a plan yet.", waiting: "{number} devices are not on a plan yet.",
    all_placed: "Every device is on a plan.",
    pick: "Choose a device from the list, or tap one on the plan to move it.",
    tap: "Tap on the plan where “{name}” is.",
    move: "“{name}”: tap the new place, or drag it.",
    take_off: "Take off the plan", cancel: "Cancel",
    list: "Not on a plan yet", search: "Search for a device or room", no_match: "No device matches.",
    no_room: "No room yet",
    floor: { title: "This floor", name: "Name", save: "Save name", suggest: "Suggestions", earlier: "Move forward", later: "Move back",
      unit: "Name of the apartment", save_unit: "Save", picture: "Choose a picture", other_picture: "Choose another picture",
      no_picture: "Remove the picture", remove: "Delete this floor",
      sure: "Delete “{name}” with its picture and all places?", sure_picture: "Remove the picture? The devices keep their places.", yes: "Yes, delete", yes_picture: "Yes, remove" },
    plan_label: "Plan of {name}",
    picture_loading: "The picture is loading …", picture_missing: "The picture could not be loaded. Choose it again under “Edit”.",
    saving_picture: "Saving the picture …",
    errors: { too_large: "The picture is too large, even after making it smaller. Please choose another one.",
      no_image: "This file cannot be read as a picture. JPG and PNG work, a PDF does not.",
      too_many: "There can be no more floors.", too_many_rooms: "There can be no more rooms on this floor.", bad_name: "Please give the floor a name.",
      bad_file: "This file holds no plans of this page, or it is from a newer version. Nothing was loaded.",
      not_ready: "Home Assistant is still connecting to the gateway. Please try again in a moment.",
      not_found: "This no longer exists. The page was read again.", other: "This could not be saved. Please try again." },
    gateway: "Gateway", gateway_text: "All values are how well the gateway hears a device here.",
    levels: { good: "Good", close: "Close to the limit", relayed: "Weak, good through a repeater", weak: "Weak", none: "No value" },
    advice: { close: "It works, but there is little to spare.",
      relayed: "Leave the repeater switched on.",
      weak: "Messages can get lost. A repeater about halfway to the gateway may help." },
    repeater: "Repeater switched on",
    deleted: "The gateway no longer knows this device.",
    now_direct: "Directly {dbm} dBm", now_repeater: "{dbm} dBm through a repeater", heard: "Last heard {when}",
    days_count: "{telegrams} telegrams on {days} of the last 7 days", days_none: "Nothing was counted in the last 7 days.",
    days_failed: "The last 7 days could not be loaded.",
    close: "Close",
    notes: ["The colour belongs to the device itself. It says nothing about the places around it.",
      "The gateway does not say which repeater passes a message on, so the plan shows no radio paths."],
    kinds: { valve: "Radiator thermostat", heating: "Heating control", panel: "Room thermostat", smoke: "Smoke or heat detector",
      temperature: "Temperature and humidity sensor", plug: "Plug-in socket", timer: "Time switch", wind: "Wind sensor", clamp: "Current clamp", contact: "Window or door contact", handle: "Window handle", leak: "Water detector",
      input: "Module for contacts", meter: "Consumption meter", multisensor: "Sensor for several values", control: "Control unit in the distribution board",
      light: "Light", switch: "Switching actuator for a lamp or socket", cover: "Blind or shutter", climate: "Heating control", button: "Wall switch",
      sensor: "Sensor", motion: "Motion detector", unknown: "Other device" },
  },
  de: {
    views: { label: "Ansicht", list: "Liste", reception: "Empfang", plan: "Grundriss" },
    intro: "Wo deine Geräte sind und wie gut das Gateway sie hört.",
    loading: "Lade …",
    failed: "Die Seite hat keine Verbindung mehr. Sie versucht es von selbst weiter.",
    starting: "Home Assistant verbindet sich noch mit diesem Gateway …",
    no_gateway: "Es ist kein Gateway eingerichtet.",
    unreadable: "Die gespeicherten Grundrisse lassen sich nicht lesen. Im Protokoll von Home Assistant steht vielleicht, warum.",
    gateway_choice: "Gateway",
    empty: { title: "Setz deine Geräte auf einen Grundriss",
      text: "Fotografiere deinen Grundriss oder wähle ein Bild davon. Die Seite schlägt die Räume vor und setzt die Geräte hinein. Du rückst nur noch zurecht, was nicht passt.",
      pdf: "Hast du nur ein PDF, mach davon ein Bildschirmfoto.",
      privacy: "Das Bild bleibt in deinem Home Assistant. Nur Administratoren sehen es.",
      picture: "Bild wählen", blank: "Ohne Bild beginnen" },
    floor_names: ["Erdgeschoss", "Obergeschoss", "Dachgeschoss", "Keller", "Garage"], next_name: "Stockwerk {number}",
    files: { title: "Alle Pläne", text: "Heb sie als Datei auf oder nimm sie in ein anderes Home Assistant mit.", save: "Als Datei speichern", load: "Aus Datei laden",
      warning: "Die Datei enthält deine Bilder. Gib sie nur weiter, wenn das für dich in Ordnung ist.",
      same_one: "Einen Plan mit diesem Namen gibt es schon.", same: "{number} Pläne mit diesen Namen gibt es schon.",
      replace: "Ersetzen", add: "Zusätzlich anlegen", loaded_one: "1 Plan wurde geladen.", loaded: "{number} Pläne wurden geladen.",
      left_out_one: "1 Gerät gibt es hier nicht, es fehlt auf den Plänen.", left_out: "{number} Geräte gibt es hier nicht, sie fehlen auf den Plänen.",
      first: "Pläne aus einer Datei laden", working: "Die Pläne werden verarbeitet …" },
    floors: "Stockwerke", add_floor: "Plan hinzufügen", units: "Wohnungen", main_unit: "Haus",
    add: { title: "Noch ein Stockwerk, eine Garage oder eine Wohnung", which: "Was ist es?", own: "Anderer Name", unit: "Gehört zu",
      new_unit: "Wohnung hinzufügen", unit_name: "Name der Wohnung, z. B. Einliegerwohnung", several: "Du kannst mehrere Bilder auf einmal wählen. Jedes wird ein eigenes Stockwerk." },
    basis: { label: "Empfang zeigen", last: "Jetzt", days: "Letzte 7 Tage" },
    names: "Namen", picture: "Bild",
    modes: { label: "Was du bearbeitest", devices: "Geräte", rooms: "Räume" },
    rooms: {
      intro: "Tippe einen Raum an und wähle seinen Namen. Fehlt einer? Tippe dorthin, wo er ist.", blank: "Tippe an, wo ein Raum ist, und zieh dann seine Wände zurecht.",
      chosen: "Wähle den Namen. Sitzt eine Wand falsch? Zieh sie am Griff.",
      looking: "Suche die Räume im Bild …", nothing: "Auf diesem Bild konnte die Seite keine Räume erkennen. Tippe in jeden Raum, um ihn zu zeichnen.",
      start: "Räume benennen", next: "Nächster Raum", ready: "Geräte anordnen",
      name: "Name des Raums", own: "Anderer Name", remove: "Löschen", split: "Teilen", apart: "Eigener Raum", none: "Raum", fresh: "Raum {number}",
      none_yet: "Noch ist kein Raum gezeichnet. Mit den Räumen wird aus deinem Bild eine einheitliche Grafik.",
      count_one: "1 Raum ist gezeichnet.", count: "{number} Räume sind gezeichnet.",
      corner: "Einen L-förmigen Raum zeichnest du aus zweien mit demselben Namen. Ein kleiner Raum darf auf einem großen liegen.",
      again: "Räume neu suchen", sure: "Das ersetzt alle Räume, die jetzt gezeichnet sind.", yes: "Ja, neu suchen",
      walls: ["linke Wand", "obere Wand", "rechte Wand", "untere Wand"], wall: "{name}, {wall}",
      fill_one: "1 Gerät in seinen Raum setzen", fill: "{number} Geräte in ihre Räume setzen",
      fill_text: "Sie werden dort verteilt. Zieh danach jedes an seinen richtigen Platz.",
    },
    zoom_in: "Größer", zoom_out: "Kleiner",
    edit: "Bearbeiten", done: "Fertig",
    waiting_one: "1 Gerät ist noch auf keinem Plan.", waiting: "{number} Geräte sind noch auf keinem Plan.",
    all_placed: "Alle Geräte sind auf einem Plan.",
    pick: "Wähle ein Gerät aus der Liste oder tippe eins im Plan an, um es zu verschieben.",
    tap: "Tippe im Plan an, wo „{name}“ ist.",
    move: "„{name}“: Tippe die neue Stelle an oder zieh es dorthin.",
    take_off: "Vom Plan nehmen", cancel: "Abbrechen",
    list: "Noch auf keinem Plan", search: "Gerät oder Raum suchen", no_match: "Kein Gerät passt dazu.",
    no_room: "Noch ohne Raum",
    floor: { title: "Dieses Stockwerk", name: "Name", save: "Name speichern", suggest: "Vorschläge", earlier: "Nach vorn", later: "Nach hinten",
      unit: "Name der Wohnung", save_unit: "Speichern", picture: "Bild wählen", other_picture: "Anderes Bild wählen",
      no_picture: "Bild entfernen", remove: "Stockwerk löschen",
      sure: "„{name}“ mit Bild und allen Plätzen löschen?", sure_picture: "Bild entfernen? Die Geräte behalten ihre Plätze.", yes: "Ja, löschen", yes_picture: "Ja, entfernen" },
    plan_label: "Plan von {name}",
    picture_loading: "Das Bild lädt …", picture_missing: "Das Bild ließ sich nicht laden. Wähle es unter „Bearbeiten“ neu.",
    saving_picture: "Speichere das Bild …",
    errors: { too_large: "Das Bild ist auch verkleinert noch zu groß. Bitte nimm ein anderes.",
      no_image: "Diese Datei lässt sich nicht als Bild lesen. JPG und PNG gehen, ein PDF nicht.",
      too_many: "Mehr Stockwerke gehen nicht.", too_many_rooms: "Mehr Räume gehen auf diesem Stockwerk nicht.", bad_name: "Bitte gib dem Stockwerk einen Namen.",
      bad_file: "Diese Datei enthält keine Pläne dieser Seite, oder sie stammt aus einer neueren Version. Es wurde nichts geladen.",
      not_ready: "Home Assistant verbindet sich noch mit dem Gateway. Bitte versuche es gleich noch einmal.",
      not_found: "Das gibt es nicht mehr. Die Seite wurde neu gelesen.", other: "Das ließ sich nicht speichern. Bitte versuche es noch einmal." },
    gateway: "Gateway", gateway_text: "Alle Werte zeigen, wie gut das Gateway ein Gerät hier hört.",
    levels: { good: "Gut", close: "Knapp", relayed: "Schwach, über Repeater gut", weak: "Schwach", none: "Kein Wert" },
    advice: { close: "Es klappt, aber viel Reserve ist nicht.",
      relayed: "Lass den Repeater eingeschaltet.",
      weak: "Befehle können verloren gehen. Ein Repeater etwa auf halbem Weg zum Gateway kann helfen." },
    repeater: "Repeater eingeschaltet",
    deleted: "Das Gateway kennt dieses Gerät nicht mehr.",
    now_direct: "Direkt {dbm} dBm", now_repeater: "{dbm} dBm über einen Repeater", heard: "Zuletzt gehört {when}",
    days_count: "{telegrams} Telegramme an {days} der letzten 7 Tage", days_none: "In den letzten 7 Tagen wurde nichts gezählt.",
    days_failed: "Die letzten 7 Tage ließen sich nicht laden.",
    close: "Schließen",
    notes: ["Die Farbe gilt für das Gerät selbst. Über die Stellen daneben sagt sie nichts.",
      "Welcher Repeater eine Nachricht weitergibt, verrät das Gateway nicht. Funkwege zeigt der Plan deshalb nicht."],
    kinds: { valve: "Heizkörperthermostat", heating: "Heizungssteuerung", panel: "Raumthermostat", smoke: "Rauch- oder Hitzemelder",
      temperature: "Temperatur- und Feuchtesensor", plug: "Zwischenstecker", timer: "Zeitschaltuhr", wind: "Windwarner", clamp: "Strommessklemme", contact: "Fenster- oder Türkontakt", handle: "Fenstergriff", leak: "Wassermelder",
      input: "Modul für Schaltkontakte", meter: "Verbrauchszähler", multisensor: "Sensor für mehrere Messwerte", control: "Steuereinheit im Verteiler",
      light: "Licht", switch: "Schaltaktor für Lampe oder Steckdose", cover: "Jalousie oder Rollladen", climate: "Heizungssteuerung", button: "Wandtaster",
      sensor: "Sensor", motion: "Bewegungsmelder", unknown: "Anderes Gerät" },
  },
};

const KIND_ICONS = {
  // An actuator does not tell whether it switches a lamp or a socket, so its sign shows neither.
  light: "mdi:lightbulb", switch: "mdi:power", plug: "mdi:power-socket-de", timer: "mdi:timer-outline", wind: "mdi:weather-windy",
  clamp: "mdi:current-ac", cover: "mdi:window-shutter", climate: "mdi:thermostat",
  button: "mdi:light-switch", sensor: "mdi:access-point", motion: "mdi:motion-sensor", unknown: "mdi:help-circle-outline",
  valve: "mdi:radiator", heating: "mdi:heating-coil", panel: "mdi:thermostat", smoke: "mdi:smoke-detector", temperature: "mdi:thermometer",
  contact: "mdi:window-open-variant", handle: "mdi:window-closed-variant", leak: "mdi:water-alert", input: "mdi:electric-switch",
  meter: "mdi:meter-electric", multisensor: "mdi:radar", control: "mdi:chip",
};
// What a file with plans says it is.
const FILE_FORMAT = "opus-greennet-floor-plan";
const FILE_VERSION = 1;
// More than all plans with their pictures can be.
const FILE_BYTES = 90e6;
// One plan goes in one message, and Home Assistant closes the connection on a larger one.
const MESSAGE_BYTES = 3500000;
// An icon next to the colour, so it never stands alone; the same as in the reception.
const LEVEL_ICONS = {
  weak: "mdi:signal-cellular-1", relayed: "mdi:access-point-network", close: "mdi:signal-cellular-2",
  good: "mdi:signal-cellular-3", none: "mdi:signal-cellular-outline",
};
const LEVELS = Object.keys(LEVEL_ICONS);

const STYLE = `
  :host { display: block; min-height: 100vh; background: var(--primary-background-color);
    color: var(--primary-text-color); font-family: var(--ha-font-family-body, Roboto, sans-serif);
    --good: var(--success-color, #43a047); --near: var(--warning-color, #ffa600); --bad: var(--error-color, #db4437);
    --soft: color-mix(in srgb, var(--primary-text-color) 6%, transparent); }
  * { box-sizing: border-box; }
  [hidden] { display: none !important; }
  h2, h3, p, ul { margin: 0; }
  h2 { font-size: 20px; font-weight: 500; }
  h3 { font-size: 13px; font-weight: 500; letter-spacing: .5px; text-transform: uppercase; color: var(--secondary-text-color); }
  p { line-height: 1.5; overflow-wrap: anywhere; }
  .bar { position: sticky; top: 0; z-index: 4; display: flex; align-items: center; gap: 4px;
    height: var(--header-height, 56px); padding: 0 12px; font-size: 20px;
    background: var(--app-header-background-color, var(--primary-color)); color: var(--app-header-text-color, #fff); }
  .bar .title { flex: 1; min-width: 0; padding-left: 4px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  main { max-width: 1240px; margin: 0 auto; padding: 24px 16px 48px; display: grid; gap: 16px;
    grid-template-columns: minmax(0, 1fr); }
  .muted { color: var(--secondary-text-color); font-size: 14px; }
  .card { background: var(--card-background-color); border: 1px solid var(--divider-color); border-radius: 16px; padding: 16px; }
  .row { display: flex; flex-wrap: wrap; gap: 8px 12px; align-items: center; }
  .spread { justify-content: space-between; }
  button, input, select { font: inherit; color: inherit; }
  button { cursor: pointer; }
  button:disabled { opacity: .5; cursor: default; }
  button:focus-visible, input:focus-visible, select:focus-visible, a:focus-visible, .sheet:focus-visible {
    outline: 3px solid var(--primary-color); outline-offset: 2px; }
  .run, .btn, .chip { display: inline-flex; align-items: center; justify-content: center; gap: 8px; min-height: 44px;
    padding: 0 18px; border-radius: 22px; font-weight: 500; --mdc-icon-size: 20px; }
  .run { border: 0; background: var(--primary-color); color: var(--text-primary-color, #fff); }
  .btn, .chip { border: 1px solid var(--divider-color); background: var(--card-background-color); }
  .chip { min-height: 40px; padding: 0 16px; font-weight: 400; }
  .chip[aria-pressed=true] { border-color: var(--primary-color); background: var(--soft); font-weight: 500;
    box-shadow: inset 0 0 0 1px var(--primary-color); }
  .danger { color: var(--bad); }
  .round { width: 44px; padding: 0; }
  input, select { min-height: 44px; padding: 0 16px; border-radius: 12px; border: 1px solid var(--divider-color);
    background: var(--card-background-color); min-width: 0; }
  .views { display: inline-flex; justify-self: start; gap: 4px; padding: 4px; border: 1px solid var(--divider-color); border-radius: 24px;
    background: var(--card-background-color); }
  .views a, .views button { display: grid; place-items: center; min-height: 40px; padding: 0 22px; border: 0; border-radius: 20px;
    color: inherit; text-decoration: none; font-weight: 500; background: transparent; }
  .views [aria-current], .views [aria-pressed=true] { background: var(--primary-color); color: var(--text-primary-color, #fff); }
  .plans { display: grid; gap: 8px; grid-template-columns: minmax(0, 1fr); }
  .units .chip { border-radius: 12px; }
  .empty input { width: min(100%, 320px); }
  .empty { display: grid; gap: 12px; padding: 28px 24px; justify-items: start; }
  .alert { display: flex; gap: 10px; align-items: center; border-color: var(--bad); }
  .alert ha-icon { flex: none; color: var(--bad); }

  .work { display: grid; gap: 16px; grid-template-columns: minmax(0, 1fr); align-items: start; }
  @media (min-width: 900px) { .work.editing { grid-template-columns: minmax(0, 1fr) 320px; } }
  .stage { display: grid; gap: 12px; grid-template-columns: minmax(0, 1fr); }
  .frame { scroll-margin-top: calc(var(--header-height, 56px) + 130px); position: relative; overflow: auto; max-height: calc(max(380px, 100vh - 350px) + 4px); border-radius: 16px; border: 1px solid var(--divider-color);
    background: var(--card-background-color); }
  .sheet { position: relative; margin: 0 auto; overflow: hidden; touch-action: manipulation; container-type: inline-size; }
  .paper { position: absolute; }
  .sheet.blank .paper { background-color: var(--card-background-color);
    background-image: linear-gradient(var(--divider-color) 1px, transparent 1px), linear-gradient(90deg, var(--divider-color) 1px, transparent 1px);
    background-size: 5% 6.6667%; }
  .paper img { position: absolute; inset: 0; width: 100%; height: 100%; user-select: none; -webkit-user-drag: none; }
  .sheet.drawn { background: var(--card-background-color); }
  .paper > svg { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; pointer-events: none; }
  .home-walls { --wall: color-mix(in srgb, var(--primary-text-color) 74%, #4a7896); filter: drop-shadow(0 6px 9px rgb(0 0 0 / 26%)); }
  .walls { fill: var(--wall); stroke: var(--wall); stroke-linejoin: round; }
  .floors { fill: color-mix(in srgb, var(--room) 13%, var(--card-background-color)); }
  .glow stop { stop-color: var(--tint); }
  .sheet .over { fill: color-mix(in srgb, var(--primary-color) 14%, transparent); stroke: var(--primary-color); }
  .sheet .label { position: absolute; padding: clamp(5px, 1.4cqw, 14px) 0 0 clamp(6px, 1.6cqw, 16px); overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
    pointer-events: none; font-size: clamp(11px, 2.3cqw, 20px); font-weight: 600;
    /* Still readable where a device is in the way. */
    z-index: 2; text-shadow: 0 0 3px var(--card-background-color), 0 0 3px var(--card-background-color), 0 0 3px var(--card-background-color); }
  .sheet .label.on { color: #04506b; text-shadow: 0 0 4px #fff, 0 0 4px #fff, 0 0 4px #fff; }
  .room { position: absolute; padding: 0; border: 0; background: none; border-radius: 0; }
  .room[aria-pressed=true] { background: color-mix(in srgb, var(--primary-color) 30%, transparent); outline: 3px solid var(--primary-color);
    z-index: 2; cursor: move; touch-action: none; }
  .handle { position: absolute; z-index: 3; width: 44px; height: 44px; margin: -22px; padding: 0; border: 0; background: none;
    touch-action: none; }
  .handle::after { content: ""; position: absolute; inset: 11px; border-radius: 50%; background: #fff; border: 4px solid var(--primary-color);
    box-shadow: 0 1px 4px rgb(0 0 0 / 40%); }
  .handle.x { cursor: ew-resize; } .handle.y { cursor: ns-resize; }
  .choices { display: flex; flex-wrap: wrap; gap: 8px; max-height: 40vh; overflow-y: auto; padding: 3px; }
  .sheet .hint { position: absolute; inset: 0; display: grid; place-items: center; padding: 16px; text-align: center; }
  .sheet.aiming { cursor: crosshair; }

  .good { --tint: var(--good); } .close { --tint: var(--near); } .relayed { --tint: var(--near); }
  .weak { --tint: var(--bad); } .none { --tint: var(--secondary-text-color); }
  .mark { position: absolute; width: 0; height: 0; padding: 0; border: 0; background: none; z-index: 1; }
  .mark { --size: clamp(26px, 6cqw, 50px); }
  .mark.home { --size: clamp(32px, 7.4cqw, 60px); }
  /* Small on a phone, but still easy to hit. */
  .mark::before { content: ""; position: absolute; width: 40px; height: 40px; left: -20px; top: -20px; }
  .mark .dot { position: absolute; left: calc(var(--size) / -2); top: calc(var(--size) / -2); width: var(--size); height: var(--size);
    display: grid; place-items: center; border-radius: 50%; background: var(--card-background-color); color: var(--primary-text-color);
    border: calc(var(--size) / 10) solid var(--tint); --mdc-icon-size: calc(var(--size) * .54); box-shadow: 0 2px 6px rgb(0 0 0 / 35%); }
  .mark.relayed .dot { border-style: dashed; }
  .mark.home .dot { border: 0; background: var(--primary-color); color: var(--text-primary-color, #fff); }
  .mark .repeat { position: absolute; left: calc(var(--size) * .2); top: calc(var(--size) * -.72); width: 20px; height: 20px; display: grid; place-items: center;
    border-radius: 50%; background: #212121; color: #fff; --mdc-icon-size: 14px; }
  .mark .tag { position: absolute; top: calc(var(--size) / 2 + 2px); left: 0; width: max-content; transform: translateX(-50%); display: grid; justify-items: center;
    padding: 1px 7px; border-radius: 9px; background: rgb(33 33 33 / 86%); color: #fff; font-size: 12px; line-height: 1.35;
    white-space: nowrap; font-variant-numeric: tabular-nums; }
  .mark .tag .name { max-width: 120px; overflow: hidden; text-overflow: ellipsis; }
  .mark:hover, .mark:focus-visible { z-index: 3; }
  .mark:focus-visible { outline: none; }
  .mark:focus-visible .dot { outline: 3px solid var(--primary-color); outline-offset: 2px; }
  .mark[aria-pressed=true] { z-index: 3; }
  .mark[aria-pressed=true] .dot { box-shadow: 0 0 0 4px var(--primary-color); }
  .editing .mark { touch-action: none; cursor: grab; }
  .work:not(.editing) .mark { cursor: pointer; }

  .legend { display: flex; flex-wrap: wrap; gap: 8px 18px; font-size: 14px; --mdc-icon-size: 20px; }
  .legend span { display: inline-flex; align-items: center; gap: 6px; }
  .legend ha-icon { color: var(--tint, inherit); }
  .prompt { position: sticky; top: calc(var(--header-height, 56px) + 52px); z-index: 3; display: flex; flex-wrap: wrap; gap: 8px 12px;
    align-items: center; padding: 10px 14px; border-radius: 14px; border: 1px solid var(--primary-color);
    background: var(--card-background-color); }
  .prompt p { flex: 1 1 180px; font-weight: 500; }
  .facts { display: grid; gap: 6px; }
  .facts .state { display: inline-flex; align-items: center; gap: 6px; font-weight: 500; --mdc-icon-size: 20px; }
  .facts .state ha-icon { color: var(--tint); }
  .side { display: grid; gap: 16px; grid-template-columns: minmax(0, 1fr); }
  .side .card { display: grid; gap: 12px; grid-template-columns: minmax(0, 1fr); }
  .side input { width: 100%; }
  .waiting { display: grid; gap: 6px; max-height: 60vh; overflow-y: auto; padding: 3px; }
  .waiting h3 { padding-top: 8px; }
  .waiting button { display: flex; align-items: center; gap: 10px; width: 100%; min-height: 44px; padding: 6px 12px; text-align: left;
    border: 1px solid transparent; border-radius: 12px; background: var(--soft); overflow-wrap: anywhere; --mdc-icon-size: 20px; }
  .waiting button ha-icon { flex: none; color: var(--primary-color); }
  .waiting button[aria-pressed=true] { border-color: var(--primary-color); font-weight: 500; }
  @media (max-width: 600px) {
    .views.main { width: 100%; } .views.main a { flex: 1 1 auto; padding: 0 8px; }
    .intro { display: none; }
    .tools { flex-wrap: nowrap; } .tools .views button { padding: 0 11px; } .tools > button { padding: 0 14px; }
    /* One line however many floors there are. */
    .floors-row { flex-wrap: nowrap; overflow-x: auto; margin: 0 -16px; padding: 3px 16px; } .floors-row .chip { flex: none; }
  }
`;

/** Create an element; children are nodes or plain text. */
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key in node) node[key] = value;
    else node.setAttribute(key, value);
  }
  node.append(...children.filter((child) => child !== null && child !== undefined && child !== false));
  return node;
}

const icon = (name) => el("ha-icon", { icon: name, "aria-hidden": "true" });
const svg = (tag, attributes, ...children) => {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  node.append(...children);
  return node;
};
const area = ({ box }) => (box[2] - box[0]) * (box[3] - box[1]);
/** The size of the drawing on a sheet of this shape; the shorter side is 1000. */
const sizeOf = (ratio) => [1000 * Math.max(1, ratio), 1000 * Math.max(1, 1 / ratio)];
const share = (value) => Math.min(1, Math.max(0, value));

/** Turn any picture into a JPEG that fits into one message, without what a photo tells about its place. */
async function shrink(file) {
  const url = URL.createObjectURL(file);
  try {
    const picture = new Image();
    picture.src = url;
    try {
      await picture.decode();
    } catch (err) {
      window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
      throw { code: "no_image" };
    }
    const { naturalWidth, naturalHeight } = picture;
    if (!naturalWidth || !naturalHeight) throw { code: "no_image" };
    for (const side of IMAGE_SIDES) {
      const scale = Math.min(1, side / Math.max(naturalWidth, naturalHeight));
      const canvas = el("canvas", { width: Math.max(1, Math.round(naturalWidth * scale)),
        height: Math.max(1, Math.round(naturalHeight * scale)) });
      const context = canvas.getContext("2d");
      // A JPEG has no transparent parts.
      context.fillStyle = "#fff";
      context.fillRect(0, 0, canvas.width, canvas.height);
      context.drawImage(picture, 0, 0, canvas.width, canvas.height);
      const data = canvas.toDataURL("image/jpeg", 0.85).split(",")[1] || "";
      if (data && data.length * 0.75 <= IMAGE_BYTES) return { data, canvas };
    }
    throw { code: "too_large" };
  } finally {
    URL.revokeObjectURL(url);
  }
}

// -- finding the walls of a room, in the browser only ---------------------------

/** Sum and number of the values in a square around a place, quickly for any size. */
function squares(values, width, height) {
  // Sums of everything above and to the left.
  const row = width + 1;
  const sums = new Float64Array(row * (height + 1));
  for (let y = 0; y < height; y += 1) {
    let sum = 0;
    for (let x = 0; x < width; x += 1) {
      sum += values[y * width + x];
      sums[(y + 1) * row + x + 1] = sums[y * row + x + 1] + sum;
    }
  }
  return (x, y, reach) => {
    const [left, right] = [Math.max(0, x - reach), Math.min(width, x + reach + 1)];
    const [top, bottom] = [Math.max(0, y - reach) * row, Math.min(height, y + reach + 1) * row];
    return [sums[bottom + right] - sums[top + right] - sums[bottom + left] + sums[top + left], (right - left) * (bottom - top) / row];
  };
}

/** Ask a yes or no question about each place. */
function mask(width, height, test) {
  const result = new Uint8Array(width * height);
  for (let y = 0; y < height; y += 1) for (let x = 0; x < width; x += 1) if (test(x, y)) result[y * width + x] = 1;
  return result;
}

/** What is darker than its surroundings, whatever the light on a photo. */
function darkSpots({ data, width, height }, blur, reach, limit) {
  const grey = new Float32Array(width * height);
  for (let at = 0; at < grey.length; at += 1) grey[at] = 0.3 * data[at * 4] + 0.59 * data[at * 4 + 1] + 0.11 * data[at * 4 + 2];
  const around = squares(grey, width, height);
  const mean = (x, y, size) => { const [sum, count] = around(x, y, size); return sum / count; };
  return mask(width, height, (x, y) => mean(x, y, blur) < limit * mean(x, y, reach));
}

/** Drop everything that is thinner than a square of this reach. */
function withoutThin(spots, width, height, reach) {
  const inside = squares(spots, width, height);
  const cores = squares(mask(width, height, (x, y) => { const [sum, count] = inside(x, y, reach); return sum === count; }), width, height);
  return mask(width, height, (x, y) => cores(x, y, reach)[0] > 0);
}

/** The connected parts of a mask with their outermost lines. */
function* connected(spots, width, height, corners) {
  const seen = new Uint8Array(width * height);
  for (let start = 0; start < spots.length; start += 1) {
    if (!spots[start] || seen[start]) continue;
    seen[start] = 1;
    const part = [start];
    let [left, right, top, bottom] = [width, 0, height, 0];
    for (let next = 0; next < part.length; next += 1) {
      const x = part[next] % width;
      const y = (part[next] - x) / width;
      left = Math.min(left, x); right = Math.max(right, x); top = Math.min(top, y); bottom = Math.max(bottom, y);
      for (let up = Math.max(0, y - 1); up <= Math.min(height - 1, y + 1); up += 1) {
        for (let side = Math.max(0, x - 1); side <= Math.min(width - 1, x + 1); side += 1) {
          const at = up * width + side;
          if (spots[at] && !seen[at] && (corners || up === y || side === x)) { seen[at] = 1; part.push(at); }
        }
      }
    }
    yield { part, left, right, top, bottom };
  }
}

/** Keep connected dark parts that are at least this long; `inner` drops what reaches the edge. */
function longParts(dark, width, height, length, inner = false) {
  const walls = new Uint8Array(width * height);
  for (const { part, left, right, top, bottom } of connected(dark, width, height, true)) {
    if (inner && (!left || !top || right === width - 1 || bottom === height - 1)) continue;
    if (Math.max(right - left, bottom - top) >= length) for (const at of part) walls[at] = 1;
  }
  return walls;
}

/** Close doors and windows: gaps between two pieces of wall in the same line. */
function closed(walls, width, height, piece, gap) {
  const result = walls.slice();
  const lines = [[height, width, width, 1], [width, height, 1, width]];
  for (const [count, length, across, along] of lines) {
    for (let line = 0; line < count; line += 1) {
      let [begin, end] = [-1, -Infinity];
      for (let at = 0; at <= length; at += 1) {
        const wall = at < length && walls[line * across + at * along];
        if (wall && begin < 0) begin = at;
        if (wall || begin < 0) continue;
        if (at - begin >= piece) {
          if (begin - end < gap) for (let fill = end; fill < begin; fill += 1) result[line * across + fill * along] = 1;
          end = at;
        }
        begin = -1;
      }
    }
  }
  return result;
}

/** The largest rectangle in a mask: its area and its lines. */
function largestBox(cells, width, height) {
  const tall = new Int32Array(width + 1);
  let best = [0, null];
  for (let y = 0; y < height; y += 1) {
    const open = [];
    for (let x = 0; x <= width; x += 1) {
      tall[x] = x < width && cells[y * width + x] ? tall[x] + 1 : 0;
      let from = x;
      while (open.length && open.at(-1)[1] >= tall[x]) {
        const [start, high] = open.pop();
        if (high * (x - start) > best[0]) best = [high * (x - start), [start, y - high + 1, x, y + 1]];
        from = start;
      }
      open.push([from, tall[x]]);
    }
  }
  return best;
}

/** All rooms that can be made out in a picture; each is a list of boxes, more than one for an L. */
function findRooms(pixels) {
  const { width, height } = pixels;
  const long = Math.max(width, height);
  const thick = withoutThin(darkSpots(pixels, 5, 100, 0.9), width, height, 4);
  // Around a photographed sheet is a dark table, but a tightly cut plan has its walls at the edge.
  const rooms = roomsBetween(longParts(thick, width, height, long * 0.055, true), width, height);
  return joined(rooms.length > 1 ? rooms : roomsBetween(longParts(thick, width, height, long * 0.055), width, height));
}

/** The rooms between walls, as lists of boxes. */
function roomsBetween(pieces, width, height) {
  const long = Math.max(width, height);
  const walls = closed(pieces, width, height, long * 0.03, long * 0.12);
  const free = withoutThin(walls.map((wall) => 1 - wall), width, height, 4);
  const rooms = [];
  // Coarse squares are enough for the shape; a rim keeps the edge out of the way.
  const [cell, rim] = [8, 4];
  const [across, down] = [Math.ceil(width / cell) + 2 * rim, Math.ceil(height / cell) + 2 * rim];
  for (const { part, left, right, top, bottom } of connected(free, width, height, false)) {
    const small = part.length < width * height * 0.005 || Math.min(right - left, bottom - top) < long * 0.035;
    // What reaches the edge is outside, and nearly everything is the sheet of paper.
    if (small || part.length > width * height * 0.6 || !left || !top || right === width - 1 || bottom === height - 1) continue;
    const counts = new Uint8Array(across * down);
    for (const at of part) counts[(Math.floor(at / width / cell) + rim) * across + Math.floor(at % width / cell) + rim] += 1;
    // Furniture that is drawn into the room does not cut into it.
    const wide = squares(counts.map((count) => (count > cell * cell / 2 ? 1 : 0)), across, down);
    const filled = squares(mask(across, down, (x, y) => wide(x, y, 3)[0] > 0), across, down);
    const cells = mask(across, down, (x, y) => { const [sum, count] = filled(x, y, 3); return sum === count; });
    const least = Math.max(20, 0.06 * cells.reduce((sum, value) => sum + value, 0));
    const boxes = [];
    while (boxes.length < 4) {
      const [area, box] = largestBox(cells, across, down);
      if (area < least || Math.min(box[2] - box[0], box[3] - box[1]) < 4) break;
      for (let y = box[1]; y < box[3]; y += 1) cells.fill(0, y * across + box[0], y * across + box[2]);
      boxes.push(box.map((line, wall) => (line - rim) * cell / (wall % 2 ? height : width)));
    }
    // The hollow inside of a thick wall is no room.
    if (boxes.some((box) => Math.min((box[2] - box[0]) * width, (box[3] - box[1]) * height) >= long * 0.05)) rooms.push(boxes);
  }
  return rooms;
}

/** Make one line of the two sides of each wall. */
function joined(rooms) {
  const result = rooms.map((boxes) => boxes.map((box) => box.map(share)));
  for (const axis of [0, 1]) {
    const lines = result.flat().flatMap((box) => [[box, axis], [box, axis + 2]]).sort(([a, i], [b, j]) => a[i] - b[j]);
    while (lines.length) {
      const first = lines[0][0][lines[0][1]];
      const group = lines.splice(0, lines.filter(([box, wall]) => box[wall] - first <= WALL).length);
      const middle = group.reduce((sum, [box, wall]) => sum + box[wall], 0) / group.length;
      // Never both sides of a narrow room.
      for (const [box, wall] of group) if (Math.abs(box[(wall + 2) % 4] - middle) >= ROOM_SIDE) box[wall] = middle;
    }
  }
  return result;
}

/** The pixels of a picture, with the longer side brought to a size. */
function pixelsOf(picture, side) {
  const [width, height] = [picture.naturalWidth || picture.width, picture.naturalHeight || picture.height];
  const scale = side / Math.max(width, height);
  const canvas = el("canvas", { width: Math.max(1, Math.round(width * scale)), height: Math.max(1, Math.round(height * scale)) });
  const context = canvas.getContext("2d");
  context.imageSmoothingQuality = "high";
  context.drawImage(picture, 0, 0, canvas.width, canvas.height);
  return context.getImageData(0, 0, canvas.width, canvas.height);
}

/** How far each pixel is from the next wall; the edge of the picture counts as one. */
function distances(walls, width, height) {
  const far = new Float32Array(width * height);
  const at = (x, y) => (x < 0 || y < 0 || x >= width || y >= height ? 0 : far[y * width + x]);
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      const above = y ? Math.min(at(x, y - 1) + 1, at(x - 1, y - 1) + 1.41, at(x + 1, y - 1) + 1.41) : 1;
      far[y * width + x] = walls[y * width + x] ? 0 : Math.min(above, at(x - 1, y) + 1);
    }
  }
  for (let y = height - 1; y >= 0; y -= 1) {
    for (let x = width - 1; x >= 0; x -= 1) {
      far[y * width + x] = Math.min(at(x, y), at(x + 1, y) + 1, at(x, y + 1) + 1, at(x + 1, y + 1) + 1.41, at(x - 1, y + 1) + 1.41);
    }
  }
  return far;
}

/** Fill the room around a pixel. Keeping away from the walls, the filling does not get through a door. */
function filledBox(far, width, height, x, y) {
  const reach = Math.round(Math.max(width, height) * 0.05);
  let start = y * width + x;
  for (let down = Math.max(0, y - reach); down < Math.min(height, y + reach); down += 1) {
    for (let side = Math.max(0, x - reach); side < Math.min(width, x + reach); side += 1) {
      if (far[down * width + side] > far[start]) start = down * width + side;
    }
  }
  const away = Math.min(reach, far[start] * 0.9);
  if (away < 2) return null;
  const seen = new Uint8Array(width * height);
  seen[start] = 1;
  const part = [start];
  let [left, right, top, bottom] = [width, 0, height, 0];
  for (let next = 0; next < part.length; next += 1) {
    const at = part[next];
    const side = at % width;
    const down = (at - side) / width;
    left = Math.min(left, side); right = Math.max(right, side); top = Math.min(top, down); bottom = Math.max(bottom, down);
    // Nothing is filled at the edge, so the neighbours are always in the same row.
    for (const near of [at - 1, at + 1, at - width, at + width]) if (far[near] > away && !seen[near]) { seen[near] = 1; part.push(near); }
  }
  return [(left - away) / width, (top - away) / height, (right + away) / width, (bottom + away) / height].map(share);
}

/** Whether a new room is one that is drawn already: most of the smaller one lies in the other, and they are about as large. */
function same(one, other) {
  const width = Math.min(one[2], other[2]) - Math.max(one[0], other[0]);
  const height = Math.min(one[3], other[3]) - Math.max(one[1], other[1]);
  if (width <= 0 || height <= 0) return false;
  const [small, large] = [area({ box: one }), area({ box: other })].sort((a, b) => a - b);
  // A small room may lie on a large one, like a toilet in a hall that was found as one room.
  return width * height / small >= 0.25 && small / large > 0.5;
}

/** The room at a place in the picture, or null when no walls can be made out. */
function findRoom(seen, at, others) {
  for (const far of seen.distances) {
    const box = filledBox(far, seen.width, seen.height, Math.min(seen.width - 1, Math.floor(at[0] * seen.width)),
      Math.min(seen.height - 1, Math.floor(at[1] * seen.height)));
    // The whole home, or two rooms in one, is no room.
    if (box && (box[2] - box[0]) * (box[3] - box[1]) < 0.45 && box[2] - box[0] >= ROOM_SIDE && box[3] - box[1] >= ROOM_SIDE
      && box[0] <= at[0] && box[2] >= at[0] && box[1] <= at[1] && box[3] >= at[1]
      && !others.some((other) => same(box, other))) return box;
  }
  return null;
}

/** Let the walls of a box stick to those of other rooms nearby. */
function stick(box, others, reach, walls = [0, 1, 2, 3]) {
  const result = [...box];
  for (const wall of walls) {
    const near = others.flatMap((other) => [other[wall % 2], other[wall % 2 + 2]])
      .filter((line) => Math.abs(line - box[wall]) <= reach).sort((a, b) => Math.abs(a - box[wall]) - Math.abs(b - box[wall]));
    if (near.length) [result[wall]] = near;
  }
  return result[2] - result[0] >= ROOM_SIDE && result[3] - result[1] >= ROOM_SIDE ? result : box;
}

class OpusFloorPlanPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    // By gateway: its devices and its floors.
    this._gateways = null;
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
    this._basis = "last";
    this._names = false;
    this._zoom = 0;
    this._asking = null;
    // Whether another floor is being added.
    this._adding = false;
    // Floors whose rooms were changed since; true for one that had none before.
    this._drawn = new Map();
    // Addresses of the pictures that were loaded; null for one that is missing.
    this._pictures = new Map();
    this._reading = 0;
    // Changes that were not sent yet, by device or floor.
    this._unsent = new Map();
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
    this._start();
  }

  disconnectedCallback() {
    this._started = false;
    this._reading += 1;
    clearTimeout(this._timer);
    for (const picture of this._pictures.values()) if (picture.url) URL.revokeObjectURL(picture.url);
    this._pictures.clear();
  }

  _start() {
    if (this._started || !this._hass || !this.isConnected) return;
    this._started = true;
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
  _link(href, props, text) {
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
    let wait = REFRESH_MS;
    const days = this._send({ type: COMMAND_DAYS }).then((answer) => answer, () => null);
    try {
      const [plans, devices] = await Promise.all([this._send({ type: `${COMMAND}/get` }), this._send({ type: COMMAND_DEVICES })]);
      if (mine !== this._reading) return;
      this._gateways = plans.gateways.map((gateway) => {
        const known = devices.gateways.find((item) => item.entry_id === gateway.entry_id);
        return { ...gateway, title: known?.title || "", loaded: Boolean(known?.loaded), limits: known?.signal_limits,
          devices: (known?.devices || []).filter((device) => device.state === "known"
            || (device.state === "deleted" && !device.id.startsWith("…"))) };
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
    this._daysFailed = answer === null;
    if (answer) this._days = new Map(answer.gateways.map((gateway) => [gateway.entry_id,
      new Map(gateway.devices.map((device) => [device.device_id.toUpperCase(), device]))]));
    // Not under somebody's finger.
    if (this._dragging) this._stale = true;
    else this._render();
    this._timer = setTimeout(() => this._read(), wait);
  }

  get _gateway() {
    return this._gateways?.find((gateway) => gateway.entry_id === this._entry) || this._gateways?.[0];
  }

  get _floor() {
    const floors = this._gateway?.floors || [];
    return floors.find((floor) => floor.id === this._floorId) || floors[0];
  }

  _device(id) {
    return this._gateway.devices.find((device) => device.id.toUpperCase() === id);
  }

  _nameOf(id) {
    return id === GATEWAY ? this._texts.gateway : this._device(id)?.name || id;
  }

  /** Devices without a place on any floor, by room and name. */
  get _waiting() {
    const placed = new Set(this._gateway.floors.flatMap((floor) => Object.keys(floor.places)));
    const compare = (a, b) => a.localeCompare(b, this._german ? "de" : "en", { numeric: true });
    const devices = this._gateway.devices.filter((device) => device.state === "known" && !placed.has(device.id.toUpperCase()))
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
        this._link(this._url(tab === "links" ? "devices" : tab, rest) || "#", tab === "floor-plan" ? { "aria-current": "page" } : {}, text));
    this._files = el("input", { type: "file", accept: "image/*", hidden: true, onchange: () => {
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

  _render() {
    const texts = this._texts;
    if (!this._gateways) {
      this._content.replaceChildren(el("p", { className: "muted", role: "status" }, this._lost ? texts.failed : texts.loading));
      return;
    }
    // Drawn anew, but what was in use stays as it was.
    const active = this.shadowRoot.activeElement;
    const focus = active?.dataset.focus;
    const range = active?.localName === "input" ? [active.selectionStart, active.selectionEnd] : null;
    const { scrollLeft = 0, scrollTop = 0 } = this._frame || {};
    const listTop = this._list?.scrollTop || 0;
    this._frame = this._list = null;
    this._content.replaceChildren(...this._parts());
    if (this._frame) { this._frame.scrollLeft = scrollLeft; this._frame.scrollTop = scrollTop; }
    if (this._list) this._list.scrollTop = listTop;
    if (!focus) return;
    const again = [...this._content.querySelectorAll("[data-focus]")].find((node) => node.dataset.focus === focus);
    again?.focus({ preventScroll: true });
    if (range && again?.type === "text") again.setSelectionRange(...range);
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
        this._floorId = null;
        this._render();
      } }, ...this._gateways.map((item) => el("option", { value: item.entry_id }, item.title)));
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
    if (this._busy === "picture") parts.push(el("p", { role: "status" }, texts.saving_picture));
    if (this._busy === "file") parts.push(el("p", { role: "status" }, texts.files.working));
    if (this._busy === "looking") parts.push(el("p", { role: "status" }, texts.rooms.looking));
    if (!gateway.floors.length) return [...parts, this._empty()];
    if (this._adding) return [...parts, this._floors(), this._empty()];
    return [...parts, this._floors(), this._tools(), this._work()];
  }

  /** Choose files, for a new floor or as the picture of this one. */
  _choose(more) {
    this._more = more;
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
      el("p", { className: "muted" }, add.several), el("p", { className: "muted" }, empty.pdf), el("p", { className: "muted" }, empty.privacy));
  }

  _floors() {
    const texts = this._texts;
    const units = this._units;
    const { unit } = this._floor;
    const go = (floor) => () => {
      this._finishRooms();
      this._floorId = floor.id;
      this._adding = false;
      this._forgetNew();
      this._asking = this._room = null;
      // What is being placed can go to any floor.
      if (!this._editing) this._selected = null;
      this._render();
    };
    const add = this._button("chip", "mdi:plus", texts.add_floor, () => {
      this._finishRooms();
      this._adding = true;
      this._selected = this._room = this._asking = null;
      this._render();
    }, { disabled: Boolean(this._busy), "aria-pressed": String(Boolean(this._adding)) });
    add.dataset.focus = "add";
    const floors = this._gateway.floors;
    return el("div", { className: "plans" },
      // The apartments only show once there is more than one.
      units.length > 1 && el("div", { className: "row floors-row units", role: "group", "aria-label": texts.units }, ...units.map((name) => {
        const node = this._button("chip", "mdi:home-outline", name || texts.main_unit, go(floors.find((floor) => floor.unit === name)),
          { "aria-pressed": String(name === unit) });
        node.dataset.focus = `unit ${name}`;
        return node;
      })),
      el("div", { className: "row floors-row", role: "group", "aria-label": texts.floors },
        ...floors.filter((floor) => floor.unit === unit).map((floor) => {
          const node = this._button("chip", null, floor.name, go(floor), { "aria-pressed": String(!this._adding && floor === this._floor) });
          node.dataset.focus = `floor ${floor.id}`;
          return node;
        }), add));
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
          this._selected = this._error = null;
          const { rooms } = this._floor;
          this._mode = !rooms.length || rooms.some(({ name }) => UNNAMED.test(name)) ? "rooms" : "devices";
        }
        this._render();
      });
    edit.dataset.focus = "edit";
    const mode = (name) => {
      const node = this._button("", null, texts.modes[name], () => this._setMode(name), { "aria-pressed": String(this._mode === name) });
      node.dataset.focus = `mode ${name}`;
      return node;
    };
    return el("div", { className: "row spread tools" }, this._editing
      ? el("div", { className: "views", role: "group", "aria-label": texts.modes.label }, mode("rooms"), mode("devices"))
      : el("div", { className: "views", role: "group", "aria-label": texts.basis.label }, choose("last"), choose("days")), edit);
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
    const floor = this._floor;
    const picture = floor.image && floor.rooms.length > 0 && !rooming && this._button("chip", "mdi:image-outline", texts.picture,
      () => this._saveRooms(floor, floor.rooms, !floor.image_hidden), { "aria-pressed": String(!floor.image_hidden) });
    if (picture) picture.dataset.focus = "picture";
    return el("div", { className: "row" }, zoom(-1, "mdi:magnify-minus-outline", texts.zoom_out), zoom(1, "mdi:magnify-plus-outline", texts.zoom_in),
      !rooming && names, picture);
  }

  _setMode(mode) {
    if (mode !== "rooms") this._finishRooms();
    this._mode = mode;
    this._selected = this._room = this._asking = null;
    this._render();
  }

  /** Show the new rooms on their own and put the devices into them. */
  _finishRooms() {
    const floor = this._floor;
    if (!this._editing || this._mode !== "rooms" || !this._drawn.has(floor?.id)) return;
    const first = this._drawn.get(floor.id);
    this._drawn.delete(floor.id);
    if (!floor.rooms.length) return;
    if (first && floor.image) {
      this._saveRooms(floor, floor.rooms, true);
      this._drawn.delete(floor.id);
    }
    if (this._gateway.loaded) this._fillRooms();
  }

  _leave() {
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
    this._render();
    this._frame.scrollLeft = at[0] * this._frame.scrollWidth - this._frame.clientWidth / 2;
    this._frame.scrollTop = at[1] * this._frame.scrollHeight - this._frame.clientHeight / 2;
  }

  // -- the plan -------------------------------------------------------------------

  _work() {
    const texts = this._texts;
    const waiting = this._gateway.loaded ? this._waiting.filter((device) => device.id !== GATEWAY).length : 0;
    const stage = el("div", { className: "stage" }, this._editing && this._prompt(), this._drawing(), this._looks(),
      !this._editing && this._facts(), this._legend(),
      !this._editing && waiting > 0 && el("p", { className: "muted" },
        waiting === 1 ? texts.waiting_one : this._fill(texts.waiting, { number: waiting })),
      this._basis === "days" && this._daysFailed && el("p", { role: "status" }, texts.days_failed),
      ...texts.notes.map((note) => el("p", { className: "muted" }, note)));
    return el("div", { className: `work${this._editing ? " editing" : ""}` }, stage, this._editing && this._side());
  }

  _drawing() {
    const texts = this._texts;
    const floor = this._floor;
    const whole = this._ratio(floor);
    const rooming = this._editing && this._mode === "rooms";
    const plain = floor.rooms.length > 0 && !rooming && (!floor.image || floor.image_hidden);
    // On its own the drawing fills the frame, whatever was around it in the picture.
    const [left, top, right, bottom] = plain ? this._extent(floor) : [0, 0, 1, 1];
    const ratio = whole * (right - left) / (bottom - top);
    const paper = el("div", { className: "paper" });
    this._setBox(paper, [-left, -top, 1 - left, 1 - top].map((line, wall) => line / (wall % 2 ? bottom - top : right - left)));
    const sheet = el("div", { className: "sheet", role: "group", "aria-label": this._fill(texts.plan_label, { name: floor.name }) }, paper);
    // A tall picture is not wider than what fits on the screen.
    sheet.style.width = `calc(min(100%, max(380px, 100vh - 350px) * ${ratio}) * ${ZOOMS[this._zoom]})`;
    sheet.style.aspectRatio = String(ratio);
    if (floor.image && !plain) {
      const picture = this._picture(floor.image);
      if (picture.url) paper.append(picture.node);
      else sheet.append(el("p", { className: "hint muted", role: "status" }, picture.missing ? texts.picture_missing : texts.picture_loading));
    } else if (!plain) sheet.classList.add("blank");
    const over = !plain;
    // While the gateway is not loaded, nobody knows the devices.
    const places = rooming ? [] : Object.entries(floor.places).filter(([id]) => id === GATEWAY || this._gateway.loaded);
    const glow = svg("g", { class: "glow" });
    paper.append(this._walls(floor, whole, over, glow, Math.max(right - left, bottom - top)), ...this._labels(floor, over));
    sheet.classList.toggle("aiming", rooming || (this._editing && this._selected !== null));
    const tapped = (event) => {
      const box = paper.getBoundingClientRect();
      return [share((event.clientX - box.left) / box.width), share((event.clientY - box.top) / box.height)];
    };
    if (rooming) {
      // Small rooms may lie on large ones and stay within reach.
      const order = floor.rooms.map((room, index) => [room, index]).sort(([a], [b]) => area(b) - area(a));
      paper.append(...order.map(([room, index]) => this._roomNode(paper, floor, room, index)));
      if (this._room !== null && floor.rooms[this._room]) paper.append(...this._handles(paper, floor, this._room));
      sheet.addEventListener("click", (event) => {
        if (event.target.closest(".room, .handle") || this._dropped || this._busy) return;
        this._addRoom(floor, tapped(event));
      });
    } else if (this._editing) {
      sheet.addEventListener("click", (event) => {
        if (this._selected === null || this._dropped || (event.target.closest(".mark") && !this._aims(event))) return;
        this._put(this._selected, tapped(event));
      });
    }
    // The weak ones on top, so that no other glow covers theirs, and the gateway above all.
    const rank = ([id]) => (id === GATEWAY ? -1 : LEVELS.indexOf(this._signal(this._device(id)).level));
    places.sort((a, b) => rank(b) - rank(a));
    paper.append(...places.map(([id, at]) => this._mark(paper, id, at, glow, whole)));
    this._frame = el("div", { className: "frame" }, sheet);
    return this._frame;
  }

  /** Width to height of the whole sheet. */
  _ratio(floor) {
    return floor.image ? floor.image.width / floor.image.height : floor.ratio;
  }

  /** The part of the sheet that holds all rooms and devices, with a margin. */
  _extent(floor) {
    const margin = 0.04;
    const boxes = [...floor.rooms.map(({ box }) => box), ...Object.values(floor.places).map((at) => [...at, ...at])];
    return [0, 1, 2, 3].map((wall) => (wall < 2 ? Math.max(0, Math.min(...boxes.map((box) => box[wall])) - margin)
      : Math.min(1, Math.max(...boxes.map((box) => box[wall])) + margin)));
  }

  // -- rooms ----------------------------------------------------------------------

  /** The rooms as a plain drawing, or as thin outlines over the picture; the glow of the devices lies on their floors. */
  _walls(floor, ratio, over, glow, shown) {
    const [width, height] = sizeOf(ratio);
    // As thick on a single garage as on a whole house.
    const thick = 11 * shown * Math.sqrt(Math.max(ratio, 1 / ratio));
    const rect = ([left, top, right, bottom], props = {}) => (right > left && bottom > top
      ? svg("rect", { x: left, y: top, width: right - left, height: bottom - top, ...props }) : null);
    const drawn = ({ box }) => [box[0] * width, box[1] * height, box[2] * width, box[3] * height];
    const drawing = svg("svg", { viewBox: `0 0 ${width} ${height}`, "aria-hidden": "true" });
    drawing.append(svg("defs", {}, ...LEVELS.map((level) => svg("radialGradient", { id: `glow-${level}`, class: `glow ${level}` },
      svg("stop", { offset: 0, "stop-opacity": 0.55 }), svg("stop", { offset: 0.45, "stop-opacity": 0.24 }), svg("stop", { offset: 1, "stop-opacity": 0 })))));
    if (over) {
      drawing.append(svg("g", { class: "over", "stroke-width": thick / 2 }, ...floor.rooms.map((room) => rect(drawn(room)))), glow);
      return drawing;
    }
    const grow = (box, by) => [box[0] - by, box[1] - by, box[2] + by, box[3] + by];
    // The walls towards the outside are thicker.
    const home = svg("g", { class: "home-walls" }, svg("g", { class: "walls", "stroke-width": thick * 3.4 }, ...floor.rooms.map((room) => rect(drawn(room)))));
    const names = [...new Set(floor.rooms.map((room) => room.name || room))];
    const parts = names.map((name) => floor.rooms.filter((room) => room === name || room.name === name));
    const size = (rooms) => rooms.reduce((sum, room) => sum + area(room), 0);
    const colours = new Map(parts.map((rooms, index) => [rooms, TINTS[index % TINTS.length]]));
    // A small room may lie on a large one.
    for (const rooms of parts.sort((a, b) => size(b) - size(a))) {
      const boxes = rooms.map(drawn);
      const floors = boxes.map((box) => rect(grow(box, -thick / 2)));
      // There is no wall between two parts of the same room.
      boxes.forEach((one, index) => boxes.slice(index + 1).forEach((other) => {
        const [a, b] = [grow(one, thick / 2), grow(other, thick / 2)];
        const gap = [Math.max(a[0], b[0]), Math.max(a[1], b[1]), Math.min(a[2], b[2]), Math.min(a[3], b[3])];
        const lying = gap[2] - gap[0] > gap[3] - gap[1];
        // One more on both sides, or a fine line would remain.
        floors.push(rect(lying ? [gap[0] + thick, gap[1] - 1, gap[2] - thick, gap[3] + 1] : [gap[0] - 1, gap[1] + thick, gap[2] + 1, gap[3] - thick]));
      }));
      const group = svg("g", { class: "floors" }, ...floors.filter(Boolean));
      group.style.setProperty("--room", colours.get(rooms));
      home.append(svg("g", { class: "walls", "stroke-width": thick }, ...boxes.map((box) => rect(box))), group);
    }
    const clip = svg("clipPath", { id: "inside" }, ...floor.rooms.map((room) => rect(drawn(room))));
    glow.setAttribute("clip-path", "url(#inside)");
    drawing.append(clip, home, glow);
    return drawing;
  }

  /** The name of each room, once, in its largest part. */
  _labels(floor, over) {
    return floor.rooms.filter((room) => room.name && !floor.rooms.some((other) => other !== room && other.name === room.name
      && (area(other) > area(room) || (area(other) === area(room) && floor.rooms.indexOf(other) < floor.rooms.indexOf(room)))))
      .map(({ name, box }) => {
        const label = el("div", { className: `label${over ? " on" : ""}` }, name);
        label.style.left = `${box[0] * 100}%`;
        label.style.top = `${box[1] * 100}%`;
        label.style.width = `${(box[2] - box[0]) * 100}%`;
        return label;
      });
  }

  _setBox(node, box) {
    node.style.left = `${box[0] * 100}%`;
    node.style.top = `${box[1] * 100}%`;
    node.style.width = `${(box[2] - box[0]) * 100}%`;
    node.style.height = `${(box[3] - box[1]) * 100}%`;
  }

  _roomNode(sheet, floor, room, index) {
    const chosen = this._room === index;
    const node = el("button", { type: "button", className: "room", "aria-label": room.name || this._texts.rooms.none, "aria-pressed": String(chosen) });
    node.dataset.focus = `room ${index}`;
    this._setBox(node, room.box);
    node.addEventListener("click", () => {
      if (this._dropped) return;
      this._room = chosen ? null : index;
      this._asking = null;
      this._render();
    });
    if (!chosen) return node;
    this._roomShown = node;
    const others = floor.rooms.filter((other) => other !== room).map(({ box }) => box);
    this._pull(sheet, node, (way) => {
      // The size stays; the wall that is nearest to another one sticks to it.
      const moved = [0, 1].map((axis) => Math.min(1 - room.box[axis + 2], Math.max(-room.box[axis], way[axis])));
      let box = room.box.map((line, wall) => line + moved[wall % 2]);
      const near = stick(box, others, STICKY);
      const shift = [0, 1].map((axis) => [near[axis] - box[axis], near[axis + 2] - box[axis + 2]]
        .filter(Boolean).sort((a, b) => Math.abs(a) - Math.abs(b))[0] || 0);
      const stuck = box.map((line, wall) => line + shift[wall % 2]);
      if (stuck.every((line) => line >= 0 && line <= 1)) box = stuck;
      return box;
    }, (box) => this._setRoom(floor, index, { ...room, box }));
    return node;
  }

  /** A handle in the middle of each wall. */
  _handles(sheet, floor, index) {
    const texts = this._texts.rooms;
    const room = floor.rooms[index];
    const others = floor.rooms.filter((other) => other !== room).map(({ box }) => box);
    const handles = [0, 1, 2, 3].map((wall) => {
      const text = this._fill(texts.wall, { name: room.name || texts.none, wall: texts.walls[wall] });
      const node = el("button", { type: "button", className: `handle ${wall % 2 ? "y" : "x"}`, "aria-label": text, title: text });
      node.dataset.focus = `wall ${wall}`;
      const moved = (by) => {
        const box = [...room.box];
        box[wall] = wall < 2 ? Math.min(box[wall + 2] - ROOM_SIDE, Math.max(0, box[wall] + by))
          : Math.max(box[wall - 2] + ROOM_SIDE, Math.min(1, box[wall] + by));
        return box;
      };
      node.addEventListener("keydown", (event) => {
        const by = (wall % 2 ? { ArrowUp: -1, ArrowDown: 1 } : { ArrowLeft: -1, ArrowRight: 1 })[event.key];
        if (!by) return;
        event.preventDefault();
        this._moveWall(floor, index, wall, moved(by * STEP / 2));
      });
      this._pull(sheet, node, (way) => stick(moved(way[wall % 2]), others, STICKY, [wall]),
        (box) => this._moveWall(floor, index, wall, box));
      return node;
    });
    this._placeHandles = (box) => handles.forEach((node, wall) => {
      node.style.left = `${(wall % 2 ? (box[0] + box[2]) / 2 : box[wall]) * 100}%`;
      node.style.top = `${(wall % 2 ? box[wall] : (box[1] + box[3]) / 2) * 100}%`;
    });
    this._placeHandles(room.box);
    return handles;
  }

  /** Drag a room or one of its walls; `change` turns the way into the new box. */
  _pull(sheet, node, change, save) {
    let box = null;
    this._follow(sheet, node, (way) => {
      box = change(way);
      this._setBox(this._roomShown, box);
      this._placeHandles(box);
    }, () => save(box));
  }

  _setRoom(floor, index, room) {
    this._saveRooms(floor, floor.rooms.map((other, at) => (at === index ? room : other)));
  }

  /** Move a wall; the room on its other side goes along. */
  _moveWall(floor, index, wall, box) {
    const { box: old } = floor.rooms[index];
    const [far, side] = [(wall + 2) % 4, 1 - wall % 2];
    this._saveRooms(floor, floor.rooms.map((room, at) => {
      if (at === index) return { ...room, box };
      const beside = Math.min(room.box[side + 2], old[side + 2]) - Math.max(room.box[side], old[side]) > 0.002;
      if (!beside || Math.abs(room.box[far] - old[wall]) > 0.002 || Math.abs(room.box[wall] - box[wall]) < ROOM_SIDE
        || (box[wall] < room.box[wall]) !== (wall >= 2)) return room;
      return { ...room, box: room.box.map((line, other) => (other === far ? box[wall] : line)) };
    }));
  }

  _saveRooms(floor, rooms, hidden = floor.image_hidden) {
    // What was changed here is finished when the rooms are left.
    if (this._editing && this._mode === "rooms" && !this._drawn.has(floor.id)) this._drawn.set(floor.id, !floor.rooms.length);
    floor.rooms = rooms;
    floor.image_hidden = hidden && rooms.length > 0;
    this._error = null;
    this._render();
    this._sendLater(`${this._gateway.entry_id} rooms ${floor.id}`, { type: `${COMMAND}/set_rooms`, entry_id: this._gateway.entry_id,
      floor_id: floor.id, rooms, image_hidden: floor.image_hidden });
  }

  /** Draw a room where somebody tapped, with the walls of the picture if there are any. */
  _addRoom(floor, at) {
    if (floor.rooms.length >= MOST_ROOMS) {
      this._error = "too_many_rooms";
      this._render();
      return;
    }
    const others = floor.rooms.map(({ box }) => box);
    const seen = floor.image && this._seen(this._picture(floor.image));
    this._nothing = false;
    let box = seen && findRoom(seen, at, others);
    if (!box) {
      const [left, top] = at.map((middle) => Math.min(0.8, Math.max(0, middle - 0.1)));
      box = [left, top, left + 0.2, top + 0.2];
    }
    // The walls on both sides of a thick one become a single line.
    box = stick(box, others, seen ? WALL : STICKY);
    this._room = floor.rooms.length;
    this._saveRooms(floor, [...floor.rooms, { name: this._freshName(floor.rooms), box }]);
  }

  /** What a room is called until it gets its name. */
  _freshName(rooms) {
    const used = new Set(rooms.map(({ name }) => name));
    for (let number = 1; ; number += 1) {
      const name = this._fill(this._texts.rooms.fresh, { number });
      if (!used.has(name)) return name;
    }
  }

  /** Draw all rooms that can be made out in the picture. */
  async _findRooms(picture) {
    const floorId = this._floor.id;
    this._asking = this._room = null;
    this._busy = "looking";
    this._render();
    // Let the page say so first: a phone needs a moment for this.
    await new Promise((resolve) => { setTimeout(resolve, 50); });
    let found = [];
    try {
      found = findRooms(pixelsOf(picture, SEEN_ROOMS));
    } finally {
      this._busy = false;
    }
    const floor = this._gateway?.floors?.find((item) => item.id === floorId);
    if (!floor || !this.isConnected) return;
    this._nothing = !found.length;
    const rooms = [];
    // From the top left, like reading.
    found.sort(([a], [b]) => a[1] + a[0] / 2 - b[1] - b[0] / 2);
    for (const boxes of found) {
      const name = this._freshName(rooms);
      if (rooms.length + boxes.length <= MOST_ROOMS) rooms.push(...boxes.map((box) => ({ name, box })));
    }
    if (rooms.length) this._saveRooms(floor, rooms);
    else this._render();
  }

  /** What the page can make out in a picture; worked out once, when the first room is tapped. */
  _seen(picture) {
    if (!picture.node?.naturalWidth) return null;
    if (!picture.seen) {
      const pixels = pixelsOf(picture.node, SEEN);
      const { width, height } = pixels;
      const dark = darkSpots(pixels, 0, Math.round(SEEN / 14), 0.8);
      picture.seen = { width, height, distances: WALL_LENGTHS.map((length) =>
        distances(longParts(dark, width, height, length * Math.max(width, height)), width, height)) };
    }
    return picture.seen;
  }

  /** Where a device is, as Home Assistant or else the gateway names it. */
  _roomOf(device) {
    return device.area || this._days?.get(this._gateway.entry_id)?.get(device.id.toUpperCase())?.room || "";
  }

  /** The card for the chosen room. */
  _roomCard() {
    const texts = this._texts.rooms;
    const floor = this._floor;
    const index = this._room;
    const room = index === null ? null : floor.rooms[index];
    if (!room) {
      const { size } = new Set(floor.rooms.map(({ name }, at) => name || at));
      const loaded = floor.image && this._picture(floor.image).node;
      const look = (ask) => (ask ? () => { this._asking = "rooms"; this._render(); } : () => this._findRooms(loaded));
      return el("div", { className: "card" }, el("h2", {}, this._texts.modes.rooms),
        el("p", { role: "status" }, size ? this._fill(size === 1 ? texts.count_one : texts.count, { number: size }) : this._nothing ? texts.nothing : texts.none_yet),
        size > 0 && el("div", {}, this._nextButton(floor)),
        el("p", { className: "muted" }, texts.corner),
        loaded && (this._asking === "rooms"
          ? el("div", { className: "row" }, el("p", { role: "alert" }, texts.sure), this._button("btn danger", null, texts.yes, look(false), { disabled: Boolean(this._busy) }),
            this._button("btn", null, this._texts.cancel, () => { this._asking = null; this._render(); }))
          : el("div", {}, this._button("btn", "mdi:auto-fix", texts.again, look(size > 0), { disabled: Boolean(this._busy) }))));
    }
    // All parts of an L get the name.
    const setName = (name) => {
      const clean = name.trim().replace(/\s+/g, " ") || this._freshName(floor.rooms);
      this._saveRooms(floor, floor.rooms.map((other) => (other === room || (room.name && other.name === room.name) ? { ...other, name: clean } : other)));
    };
    const unnamed = UNNAMED.test(room.name);
    // A part of an L may be a room of its own, like a toilet next to the hall.
    const part = Boolean(room.name) && floor.rooms.some((other) => other !== room && other.name === room.name);
    const used = new Set(floor.rooms.filter((other) => other.name !== room.name).map(({ name }) => name));
    // Rooms that are drawn already come last: they are only wanted for an L.
    const names = [...new Set(this._gateway.devices.map((device) => this._roomOf(device)).filter((name) => name && name.length <= NAME_LENGTH))]
      .sort((a, b) => used.has(a) - used.has(b) || a.localeCompare(b, this._german ? "de" : "en", { numeric: true }));
    const own = el("input", { type: "text", value: names.includes(room.name) || unnamed ? "" : room.name, maxLength: NAME_LENGTH, placeholder: texts.own,
      "aria-label": texts.own, onchange: () => { if (own.value.trim() || !(names.includes(room.name) || unnamed)) setName(own.value); } });
    own.dataset.focus = `own ${index}`;
    return el("div", { className: "card" }, el("h2", {}, texts.name),
      names.length > 0 && el("div", { className: "choices" }, ...names.map((name) => {
        const node = this._button("chip", used.has(name) ? "mdi:check" : null, name, () => setName(name === room.name ? "" : name),
          { "aria-pressed": String(name === room.name) });
        node.dataset.focus = `name ${name}`;
        return node;
      })), own,
      el("div", { className: "row" }, this._nextButton(floor),
        this._button("btn", "mdi:arrow-split-vertical", texts.split, () => this._split(floor, index), { disabled: floor.rooms.length >= MOST_ROOMS }),
        part && this._button("btn", "mdi:vector-difference", texts.apart,
          () => this._setRoom(floor, index, { ...room, name: this._freshName(floor.rooms) })),
        this._button("btn danger", "mdi:delete-outline", texts.remove, () => {
          this._room = null;
          this._saveRooms(floor, floor.rooms.filter((other) => other !== room));
        })));
  }

  /** On to the next room without a name, and to the devices after the last one. */
  _nextButton(floor) {
    const texts = this._texts.rooms;
    const { name: now } = floor.rooms[this._room] || {};
    const next = floor.rooms.findIndex(({ name }) => UNNAMED.test(name) && (!name || name !== now));
    const node = next < 0 ? this._button("run", null, texts.ready, () => this._setMode("devices"))
      : this._button("run", null, this._room === null ? texts.start : texts.next, () => {
        this._room = next;
        this._render();
        this._frame.scrollIntoView({ block: "nearest" });
      });
    node.dataset.focus = "next";
    return node;
  }

  /** Make two rooms of one, side by side along its longer side. */
  _split(floor, index) {
    const room = floor.rooms[index];
    const [left, top, right, bottom] = room.box;
    const axis = (right - left) * this._ratio(floor) >= bottom - top ? 0 : 1;
    const middle = (room.box[axis] + room.box[axis + 2]) / 2;
    if (middle - room.box[axis] < ROOM_SIDE) return;
    const part = (wall) => room.box.map((line, at) => (at === wall ? middle : line));
    const name = this._freshName(floor.rooms);
    this._room = floor.rooms.length;
    this._saveRooms(floor, [...floor.rooms.map((other) => {
      if (other === room) return { ...room, box: part(axis + 2) };
      // The other parts of an L stay with the half that is nearer.
      const beyond = room.name && other.name === room.name && (other.box[axis] + other.box[axis + 2]) / 2 > middle;
      return beyond ? { ...other, name } : other;
    }), { name, box: part(axis) }]);
  }

  /** Devices without a place whose room is drawn on this floor. */
  _atHome() {
    const names = new Set(this._floor.rooms.map(({ name }) => name).filter(Boolean));
    return this._waiting.filter((device) => names.has(device.room));
  }

  /** Spread devices in their rooms, so that each only has to be moved a little. */
  _fillRooms() {
    const floor = this._floor;
    const ratio = this._ratio(floor);
    const waiting = this._atHome();
    for (const name of new Set(waiting.map((device) => device.room))) {
      const devices = waiting.filter((device) => device.room === name);
      const room = floor.rooms.filter((other) => other.name === name).reduce((a, b) => (area(b) > area(a) ? b : a));
      const spots = this._spots(floor, room, devices.length, ratio);
      devices.forEach(({ id }, number) => this._place(id, spots[number % spots.length]));
    }
    this._selected = null;
    this._render();
  }

  /** Places for some devices in a room, clear of smaller rooms on it and of what is there already. */
  _spots(floor, room, number, ratio) {
    // The name of the room is at the top.
    const box = [room.box[0], room.box[1] + Math.min(0.05, (room.box[3] - room.box[1]) / 5), room.box[2], room.box[3]];
    const [width, height] = [box[2] - box[0], box[3] - box[1]];
    const inside = ({ box: other }, [x, y]) => x > other[0] && x < other[2] && y > other[1] && y < other[3];
    const smaller = floor.rooms.filter((other) => other.name !== room.name && area(other) < area(room));
    const taken = Object.values(floor.places);
    let all = [];
    for (let cells = number; cells <= number * 4 + 12; cells += 1) {
      const columns = Math.min(cells, Math.max(1, Math.round(Math.sqrt(cells * width * ratio / height))));
      const rows = Math.ceil(cells / columns);
      all = Array.from({ length: cells }, (_, cell) => [box[0] + width * (cell % columns + 0.5) / columns,
        box[1] + height * (Math.floor(cell / columns) + 0.5) / rows].map((value) => Math.round(value * 10000) / 10000));
      const free = all.filter((at) => !smaller.some((other) => inside(other, at))
        && !taken.some((other) => Math.hypot((other[0] - at[0]) * ratio, other[1] - at[1]) < 0.05));
      if (free.length >= number) return free;
    }
    return all;
  }

  /** Whether a tap gives a device its first place, even where another one is; otherwise it chooses that one. */
  _aims(event) {
    return this._editing && this._selected !== null && !this._floor.places[this._selected] && event.detail > 0;
  }

  _mark(sheet, id, at, glow, ratio) {
    const texts = this._texts;
    const home = id === GATEWAY;
    const device = home ? null : this._device(id);
    const { level, dbm } = this._signal(device);
    const repeats = this._gateway.repeaters.some((other) => other.toUpperCase() === id);
    const name = this._nameOf(id);
    const value = dbm === null ? "–" : `${dbm} dBm`;
    const label = home ? name : [name, dbm === null ? null : value, texts.levels[level], repeats && texts.repeater].filter(Boolean).join(", ");
    const mark = el("button", { type: "button", className: home ? "mark home" : `mark ${level}`, title: label,
      "aria-label": label, "aria-pressed": String(this._selected === id) },
      el("span", { className: "dot" }, icon(home ? "mdi:router-wireless" : KIND_ICONS[this._kind(id)])),
      repeats && el("span", { className: "repeat" }, icon("mdi:repeat")),
      this._names && el("span", { className: "tag" }, el("span", { className: "name" }, name), !home && el("span", {}, value)));
    mark.dataset.focus = `mark ${id}`;
    const [width, height] = sizeOf(ratio);
    const light = !home && level !== "none" && svg("circle", { r: 150 * Math.min(1, Math.max(0.55, Math.sqrt(15 / Object.keys(this._floor.places).length))), fill: `url(#glow-${level})` });
    if (light) glow.append(light);
    const show = (place) => {
      mark.style.left = `${place[0] * 100}%`;
      mark.style.top = `${place[1] * 100}%`;
      if (light) { light.setAttribute("cx", place[0] * width); light.setAttribute("cy", place[1] * height); }
    };
    show(at);
    mark.addEventListener("click", (event) => {
      if (this._aims(event)) return;
      if (this._dropped) { this._dropped = false; return; }
      this._selected = this._selected === id ? null : id;
      this._render();
    });
    if (!this._editing) return mark;
    mark.addEventListener("keydown", (event) => {
      const [x, y] = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[event.key] || [];
      if (x === undefined) return;
      event.preventDefault();
      const now = this._floor.places[id];
      this._put(id, [share(now[0] + x * STEP), share(now[1] + y * STEP)], true);
    });
    this._drag(sheet, mark, id, show);
    return mark;
  }

  /** Move a device with the mouse or a finger. */
  _drag(sheet, mark, id, show) {
    let to = null;
    this._follow(sheet, mark, (way) => {
      const start = this._floor.places[id];
      to = [share(start[0] + way[0]), share(start[1] + way[1])];
      show(to);
    }, () => this._put(id, to, true));
  }

  /** Follow a mouse or a finger; the way is a share of the plan. */
  _follow(sheet, node, move, drop) {
    node.addEventListener("pointerdown", (event) => {
      if (event.button || this._dragging) return;
      this._dropped = false;
      this._dragging = true;
      const box = sheet.getBoundingClientRect();
      let moved = false;
      node.setPointerCapture(event.pointerId);
      const moving = (next) => {
        if (next.pointerId !== event.pointerId) return;
        const way = [next.clientX - event.clientX, next.clientY - event.clientY];
        // A finger is never quite still.
        if (!moved && Math.hypot(...way) < 6) return;
        moved = true;
        move([way[0] / box.width, way[1] / box.height]);
      };
      const end = (next) => {
        if (next.pointerId !== event.pointerId) return;
        node.removeEventListener("pointermove", moving);
        node.removeEventListener("pointerup", end);
        node.removeEventListener("pointercancel", end);
        this._dragging = false;
        const stale = this._stale;
        this._stale = false;
        if (moved) {
          // The click that follows chooses nothing.
          this._dropped = true;
          setTimeout(() => { this._dropped = false; });
        }
        if (moved && next.type === "pointerup") drop();
        // After the click, which needs the button it began on.
        else if (moved || stale) setTimeout(() => this._render());
      };
      node.addEventListener("pointermove", moving);
      node.addEventListener("pointerup", end);
      node.addEventListener("pointercancel", end);
    });
  }

  /** The picture of a floor, loaded once. */
  _picture(image) {
    const known = this._pictures.get(image.id);
    if (known) return known;
    const picture = {};
    this._pictures.set(image.id, picture);
    const { entry_id: entryId } = this._gateway;
    (async () => {
      try {
        const { data } = await this._send({ type: `${COMMAND}/image`, entry_id: entryId, image_id: image.id });
        const bytes = Uint8Array.from(atob(data), (char) => char.charCodeAt(0));
        // Closed in the meantime: nobody would release it.
        if (this._pictures.get(image.id) !== picture) return;
        picture.url = URL.createObjectURL(new Blob([bytes], { type: "image/jpeg" }));
        picture.node = el("img", { src: picture.url, alt: "", draggable: false });
      } catch (err) {
        window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
        if (err?.code === "not_found") picture.missing = true;
        // Without a connection the next reading tries again.
        else this._pictures.delete(image.id);
      }
      if (this._dragging) this._stale = true;
      else if (this.isConnected && (picture.url || picture.missing)) this._render();
    })();
    return picture;
  }

  _legend() {
    const texts = this._texts;
    const ids = Object.keys(this._floor.places).filter((id) => id !== GATEWAY);
    const levels = ids.map((id) => this._signal(this._device(id)).level);
    const repeats = this._gateway.repeaters.some((id) => ids.includes(id.toUpperCase()));
    if (!ids.length || !this._gateway.loaded) return null;
    return el("div", { className: "legend" }, ...LEVELS.filter((level) => levels.includes(level)).map((level) =>
      el("span", { className: level }, icon(LEVEL_ICONS[level]), `${levels.filter((other) => other === level).length} ${texts.levels[level]}`)),
      repeats && el("span", {}, icon("mdi:repeat"), texts.repeater));
  }

  /** What is known about the chosen device. */
  _facts() {
    const id = this._selected;
    if (id === null || !this._floor.places[id]) return null;
    const texts = this._texts;
    const close = this._button("btn round", "mdi:close", "", () => { this._selected = null; this._render(); }, { "aria-label": texts.close, title: texts.close });
    const box = (...children) => el("div", { className: "card facts", role: "status" },
      el("div", { className: "row spread" }, el("h2", {}, this._nameOf(id)), close), ...children);
    if (id === GATEWAY) return box(el("p", {}, texts.gateway_text));
    const device = this._device(id);
    if (!device || device.state !== "known") return box(el("p", {}, texts.deleted));
    const { level, values } = this._signal(device);
    const days = this._basis === "days";
    const direct = days ? values?.values.direct_dbm : device.direct_dbm;
    const repeater = days ? values?.values.repeater_dbm : device.repeater_dbm;
    const lines = [
      // Until something was heard directly, only the last value is known.
      typeof direct === "number" ? this._fill(texts.now_direct, { dbm: direct }) : !days && device.dbm !== null && `${device.dbm} dBm`,
      typeof repeater === "number" && this._fill(texts.now_repeater, { dbm: repeater }),
    ].filter(Boolean).join(" · ");
    const repeats = this._gateway.repeaters.some((other) => other.toUpperCase() === id);
    return box(el("p", { className: "muted" }, [texts.kinds[this._kind(id)], this._roomOf(device)].filter(Boolean).join(" · ")),
      el("div", { className: `state ${level}` }, icon(LEVEL_ICONS[level]), texts.levels[level]),
      texts.advice[level] && el("p", {}, texts.advice[level]),
      lines && el("p", {}, lines),
      days ? el("p", { className: "muted" }, values?.values.telegrams ? this._fill(texts.days_count, values.values) : texts.days_none)
        : device.last_seen && el("p", { className: "muted" }, this._fill(texts.heard, { when: this._ago(device.last_seen) })),
      repeats && el("p", { className: "muted" }, texts.repeater));
  }

  _ago(value) {
    const format = new Intl.RelativeTimeFormat(this._german ? "de" : "en", { numeric: "auto" });
    // The clock of the gateway can be a little ahead.
    const minutes = Math.max(0, Math.floor((Date.now() - Date.parse(value)) / 60000));
    if (minutes < 60) return format.format(-minutes, "minute");
    if (minutes < 48 * 60) return format.format(-Math.floor(minutes / 60), "hour");
    return format.format(-Math.floor(minutes / 1440), "day");
  }

  // -- placing --------------------------------------------------------------------

  _prompt() {
    const texts = this._texts;
    const id = this._selected;
    if (this._mode === "rooms") {
      return el("div", { className: "prompt", role: "status" },
        el("p", {}, this._room !== null ? texts.rooms.chosen : this._floor.image && !this._floor.image_hidden ? texts.rooms.intro : texts.rooms.blank));
    }
    if (id === null) {
      const done = this._gateway.loaded && !this._waiting.length;
      return el("div", { className: "prompt", role: "status" }, el("p", {}, done ? texts.all_placed : texts.pick));
    }
    const placed = Boolean(this._floor.places[id]);
    return el("div", { className: "prompt", role: "status" },
      el("p", {}, this._fill(placed ? texts.move : texts.tap, { name: this._nameOf(id) })),
      placed && this._button("btn", null, texts.take_off, () => this._put(id, null)),
      this._button("btn", null, texts.cancel, () => { this._selected = null; this._render(); }));
  }

  _side() {
    const texts = this._texts;
    if (this._mode === "rooms") return el("div", { className: "side" }, this._roomCard(), this._floorCard(), this._filesCard());
    const home = this._gateway.loaded ? this._atHome().length : 0;
    const search = el("input", { type: "text", placeholder: texts.search, "aria-label": texts.search, value: this._query || "",
      oninput: () => { this._query = search.value; this._list.replaceChildren(...this._waitingButtons()); } });
    search.dataset.focus = "search";
    this._list = el("div", { className: "waiting" }, ...this._waitingButtons());
    return el("div", { className: "side" },
      this._gateway.loaded && this._waiting.length > 0 && el("div", { className: "card" }, el("h2", {}, texts.list),
        home > 0 && this._button("run", "mdi:auto-fix", this._fill(home === 1 ? texts.rooms.fill_one : texts.rooms.fill, { number: home }), () => this._fillRooms()),
        home > 0 && el("p", { className: "muted" }, texts.rooms.fill_text), search, this._list),
      this._floorCard(), this._filesCard());
  }

  _waitingButtons() {
    const texts = this._texts;
    const query = (this._query || "").trim().toLowerCase();
    const shown = this._waiting.filter((device) => `${device.name}\n${device.room || ""}`.toLowerCase().includes(query));
    if (!shown.length) return [el("p", { className: "muted" }, texts.no_match)];
    let room = null;
    return shown.flatMap((device) => {
      const head = device.room !== null && device.room !== room ? [el("h3", {}, device.room || texts.no_room)] : [];
      room = device.room;
      const node = this._button("", device.id === GATEWAY ? "mdi:router-wireless" : KIND_ICONS[this._kind(device.id)], device.name, () => {
        this._selected = this._selected === device.id ? null : device.id;
        this._render();
        // On a phone the plan is above the list.
        this._frame.scrollIntoView({ block: "nearest" });
      }, { "aria-pressed": String(this._selected === device.id) });
      node.dataset.focus = `waiting ${device.id}`;
      return [...head, node];
    });
  }

  _floorCard() {
    const texts = this._texts.floor;
    const floor = this._floor;
    const disabled = Boolean(this._busy);
    const draft = this._draft?.id === floor.id ? this._draft.name : floor.name;
    const save = this._button("btn", null, texts.save, () => this._rename(floor), { disabled: draft.trim() === floor.name || !draft.trim() || disabled });
    const name = el("input", { type: "text", value: draft, maxLength: NAME_LENGTH, "aria-label": texts.name, oninput: () => {
      this._draft = { id: floor.id, name: name.value };
      save.disabled = name.value.trim() === floor.name || !name.value.trim();
    } });
    name.dataset.focus = "name";
    name.addEventListener("keydown", (event) => { if (event.key === "Enter" && !save.disabled) save.click(); });
    // One tap for the usual names, for example when the second picture is the attic.
    const usual = this._floorNames(floor.unit).map((title) => {
      const node = this._button("chip", null, title, () => { this._draft = { id: floor.id, name: title }; this._rename(floor); }, { disabled });
      node.dataset.focus = `usual ${title}`;
      return node;
    });
    const beside = this._gateway.floors.filter((other) => other.unit === floor.unit);
    const at = beside.indexOf(floor);
    const move = (step, icon, text) => {
      const node = this._button("btn", icon, text, () => this._move(floor, beside[at + step]), { disabled: disabled || !beside[at + step] });
      node.dataset.focus = `move ${step}`;
      return node;
    };
    const unitDraft = this._unitDraft?.unit === floor.unit ? this._unitDraft.name : floor.unit;
    const unit = el("input", { type: "text", value: unitDraft, maxLength: NAME_LENGTH, placeholder: this._texts.main_unit, "aria-label": texts.unit,
      oninput: () => { this._unitDraft = { unit: floor.unit, name: unit.value }; } });
    unit.dataset.focus = "unit";
    const ask = (what) => () => { this._asking = what; this._render(); };
    const picture = this._asking === "picture";
    return el("div", { className: "card" }, el("h2", {}, texts.title), name,
      usual.length > 0 && el("div", { className: "choices", role: "group", "aria-label": texts.suggest }, ...usual),
      el("div", {}, save),
      beside.length > 1 && el("div", { className: "row" }, move(-1, "mdi:arrow-left", texts.earlier), move(1, "mdi:arrow-right", texts.later)),
      this._units.length > 1 && el("h3", {}, texts.unit), this._units.length > 1 && unit,
      this._units.length > 1 && el("div", {}, this._button("btn", null, texts.save_unit, () => this._renameUnit(floor.unit, unit.value), { disabled })),
      picture || this._asking === "floor" ? el("div", { className: "row" }, el("p", { role: "alert" }, picture ? texts.sure_picture : this._fill(texts.sure, { name: floor.name })),
        this._button("btn danger", null, picture ? texts.yes_picture : texts.yes, () => (picture ? this._setImage(floor.id, null) : this._removeFloor(floor)), { disabled }),
        this._button("btn", null, this._texts.cancel, ask(null)))
        : el("div", { className: "row" },
          this._button("btn", "mdi:image-plus", floor.image ? texts.other_picture : texts.picture, () => this._choose(false), { disabled }),
          floor.image && this._button("btn", null, texts.no_picture, ask("picture"), { disabled }),
          this._button("btn danger", "mdi:delete-outline", texts.remove, ask("floor"), { disabled })));
  }

  /** All plans as a file, and back. */
  _filesCard() {
    const texts = this._texts.files;
    const disabled = Boolean(this._busy);
    const incoming = this._incoming;
    return el("div", { className: "card" }, el("h2", {}, texts.title), el("p", { className: "muted" }, texts.text),
      incoming ? el("div", { className: "row" },
        el("p", { role: "alert" }, incoming.same === 1 ? texts.same_one : this._fill(texts.same, { number: incoming.same })),
        this._button("btn danger", null, texts.replace, () => this._import(incoming.floors, true), { disabled }),
        this._button("btn", null, texts.add, () => this._import(incoming.floors, false), { disabled }),
        this._button("btn", null, this._texts.cancel, () => { this._incoming = null; this._render(); }))
        : el("div", { className: "row" },
          this._button("btn", "mdi:tray-arrow-down", texts.save, () => this._save(), { disabled }),
          this._button("btn", "mdi:tray-arrow-up", texts.load, () => this._planFiles.click(), { disabled })),
      el("p", { className: "muted" }, texts.warning));
  }

  /** Hand all plans of this gateway to the browser as a file. */
  async _save() {
    const answer = await this._change({ type: `${COMMAND}/export`, entry_id: this._gateway.entry_id }, "file");
    if (!answer) return;
    const day = new Date().toISOString().slice(0, 10);
    const content = JSON.stringify({ format: FILE_FORMAT, version: FILE_VERSION, floors: answer.floors });
    const url = URL.createObjectURL(new Blob([content], { type: "application/json" }));
    el("a", { href: url, download: `opus-grundriss-${day}.json` }).click();
    // The browser needs the address until the download has begun.
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  }

  /** Read a file with plans; ask first if it would meet plans of the same name. */
  async _load(file) {
    this._error = this._note = this._incoming = null;
    let floors = null;
    try {
      const content = file.size <= FILE_BYTES ? JSON.parse(await file.text()) : null;
      if (content?.format === FILE_FORMAT && content.version <= FILE_VERSION && Array.isArray(content.floors) && content.floors.length) {
        ({ floors } = content);
      }
    } catch {
      // No JSON at all.
    }
    if (!floors || !this.isConnected) {
      this._error = "bad_file";
      this._render();
      return;
    }
    const key = (floor) => `${String(floor?.unit ?? "").toLowerCase()}\n${String(floor?.name ?? "").toLowerCase()}`;
    const present = new Set(this._gateway.floors.map(key));
    const same = floors.filter((floor) => present.has(key(floor))).length;
    if (same) {
      this._incoming = { floors, same };
      this._editing = true;
      this._render();
      this._content.querySelector("[role='alert']")?.scrollIntoView({ block: "nearest" });
      return;
    }
    await this._import(floors, false);
  }

  /**
   * Return a plan of a file with only what a plan has. The file can come from anywhere, so its
   * picture is drawn again like one that is uploaded: that proves it is a picture, gives its
   * real size and leaves out what a photo tells about its place.
   */
  async _checked(floor) {
    const bad = { code: "bad_file" };
    if (!floor || typeof floor !== "object") throw bad;
    let picture = null;
    if (floor.picture !== null && floor.picture !== undefined) {
      const data = floor.picture?.data;
      if (typeof data !== "string" || data.length > IMAGE_BYTES * 4 / 3 + 4) throw bad;
      try {
        const bytes = Uint8Array.from(atob(data), (sign) => sign.charCodeAt(0));
        const drawn = await shrink(new Blob([bytes], { type: "image/jpeg" }));
        picture = { data: drawn.data, width: drawn.canvas.width, height: drawn.canvas.height };
      } catch {
        throw bad;
      }
    }
    const { name, unit, ratio, rooms = [], places = {} } = floor;
    // The same rules as in store.py, but before the first plan is sent.
    const named = (value) => typeof value === "string" && value.trim().replace(/\s+/g, " ").length <= NAME_LENGTH;
    const boxed = (box) => Array.isArray(box) && box.length === 4 && box.every((line) => typeof line === "number" && line >= 0 && line <= 1)
      && box[0] < box[2] && box[1] < box[3];
    if (!named(name) || !name.trim() || !Array.isArray(rooms) || rooms.length > MOST_ROOMS || !rooms.every((room) => named(room?.name) && boxed(room.box))
      || !places || typeof places !== "object" || Array.isArray(places)) throw bad;
    const checked = { name, unit, ratio, image_hidden: floor.image_hidden === true,
      rooms: rooms.map((room) => ({ name: room.name, box: room.box })), places, picture };
    if (JSON.stringify(checked).length > MESSAGE_BYTES) throw bad;
    return checked;
  }

  /** Send the plans of a file one by one: a message has a largest size. */
  async _import(floors, replace) {
    const texts = this._texts.files;
    const entryId = this._gateway.entry_id;
    this._error = this._note = this._incoming = null;
    this._busy = "file";
    this._render();
    let first = null;
    let done = 0;
    let leftOut = 0;
    const key = (floor) => `${String(floor.unit ?? "").toLowerCase()}\n${String(floor.name ?? "").toLowerCase()}`;
    const taken = new Set();
    try {
      // All of them first: a file with one broken plan loads nothing.
      const checked = [];
      for (const floor of floors) checked.push(await this._checked(floor));
      await this._saved;
      // Those that are replaced need no room; the second of two with the same name does.
      const present = new Set(replace ? this._gateway.floors.map(key) : []);
      const added = checked.filter((floor) => !present.delete(key(floor))).length;
      if (this._gateway.floors.length + added > MOST_FLOORS) throw { code: "too_many" };
      for (const floor of checked) {
        // Two plans of the file with the same name both stay.
        const answer = await this._send({ type: `${COMMAND}/import_floor`, entry_id: entryId, floor, replace: replace && !taken.has(key(floor)) });
        taken.add(key(floor));
        first ||= answer.floor_id;
        done += 1;
        leftOut += answer.left_out;
      }
    } catch (err) {
      window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
      this._error = err?.code in this._texts.errors ? err.code : "other";
    }
    this._busy = false;
    if (done) {
      this._note = [done === 1 ? texts.loaded_one : this._fill(texts.loaded, { number: done }),
        leftOut > 0 && (leftOut === 1 ? texts.left_out_one : this._fill(texts.left_out, { number: leftOut }))].filter(Boolean);
      this._floorId = first;
      this._editing = this._adding = false;
      this._selected = this._room = null;
      this._drawn.clear();
    }
    await this._read();
  }

  // -- saving ---------------------------------------------------------------------

  /** Send a change; the page is read again when it did not work. */
  async _change(message, busy = "saving") {
    this._error = this._note = null;
    this._busy = busy;
    this._render();
    // What was moved just before belongs to it, for example in a file with all plans.
    await this._saved;
    try {
      return await this._send(message);
    } catch (err) {
      window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
      this._error = err?.code in this._texts.errors ? err.code : "other";
      return null;
    } finally {
      this._busy = false;
      // An answer that was on its way does not know the change.
      this._read();
    }
  }

  /** Put a device somewhere on this floor; null takes it off the plan. */
  _put(id, at, keep = false) {
    const wasWaiting = this._waiting;
    const index = wasWaiting.findIndex((device) => device.id === id);
    this._place(id, at);
    if (!keep) {
      // Go on with the next one in the same room.
      const next = at && index >= 0 ? wasWaiting[index + 1] : null;
      this._selected = next && next.room === wasWaiting[index].room ? next.id : null;
    }
    this._error = null;
    this._render();
  }

  _place(id, at) {
    const { entry_id: entryId, floors } = this._gateway;
    const floor = this._floor;
    for (const other of floors) if (at || other === floor) delete other.places[id];
    if (at) floor.places[id] = at;
    this._sendLater(`${entryId} ${id}`, { type: `${COMMAND}/place`, entry_id: entryId, floor_id: floor.id, device_id: id, at });
  }

  /** Save without making anybody wait; only the last state of each thing counts. */
  _sendLater(key, message) {
    this._unsent.delete(key);
    this._unsent.set(key, message);
    // An answer that is on its way does not know this change.
    clearTimeout(this._timer);
    this._reading += 1;
    if (!this._sending) this._saved = this._sendAll();
  }

  /** Send what waits, one after the other. */
  async _sendAll() {
    this._sending = true;
    let failed = null;
    while (this._unsent.size) {
      const [[key, message]] = this._unsent;
      this._unsent.delete(key);
      try {
        await this._send(message);
      } catch (err) {
        window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
        failed = err?.code in this._texts.errors ? err.code : "other";
      }
    }
    this._sending = false;
    if (!this.isConnected) return;
    if (failed) this._error = failed;
    if (failed || this._later) this._read();
    else this._timer = setTimeout(() => this._read(), REFRESH_MS);
  }

  /** Add a floor; the name and the apartment are those of the card unless they are given. */
  async _addFloor({ name, unit = this._addUnit() } = {}) {
    const { entry_id: entryId, floors } = this._gateway;
    const names = this._floorNames(unit);
    const title = name || (this._ownName || "").trim() || (names.includes(this._newName) ? this._newName : names[0])
      || this._fill(this._texts.next_name, { number: floors.filter((floor) => floor.unit === unit).length + 1 });
    const answer = await this._change({ type: `${COMMAND}/save_floor`, entry_id: entryId, name: title, unit });
    if (!answer) return null;
    this._floorId = answer.floor_id;
    this._adding = false;
    this._forgetNew();
    this._editing = true;
    this._mode = "rooms";
    this._selected = this._room = null;
    return answer.floor_id;
  }

  /** Put a floor where another one of its apartment is. */
  async _move(floor, other) {
    const { entry_id: entryId, floors } = this._gateway;
    await this._change({ type: `${COMMAND}/move_floor`, entry_id: entryId, floor_id: floor.id, to: floors.indexOf(other) });
  }

  /** Give an apartment another name, on all of its floors. */
  async _renameUnit(unit, name) {
    const { entry_id: entryId, floors } = this._gateway;
    const clean = name.trim().replace(/\s+/g, " ");
    if (clean === unit) return;
    for (const floor of floors.filter((other) => other.unit === unit)) {
      if (!await this._change({ type: `${COMMAND}/save_floor`, entry_id: entryId, floor_id: floor.id, name: floor.name, unit: clean })) return;
    }
    this._unitDraft = null;
  }

  async _rename(floor) {
    const { entry_id: entryId } = this._gateway;
    const name = this._draft.name;
    if (await this._change({ type: `${COMMAND}/save_floor`, entry_id: entryId, floor_id: floor.id, name })) this._draft = null;
  }

  async _removeFloor(floor) {
    this._asking = this._selected = this._room = null;
    await this._change({ type: `${COMMAND}/remove_floor`, entry_id: this._gateway.entry_id, floor_id: floor.id });
  }

  async _setImage(floorId, image) {
    this._asking = null;
    return this._change({ type: `${COMMAND}/set_image`, entry_id: this._gateway.entry_id, floor_id: floorId, image }, image ? "picture" : "saving");
  }

  /** Use pictures: each for a new floor, or one for the floor that is shown. */
  async _take(files) {
    const more = this._more;
    const unit = this._addUnit();
    let first = null;
    for (const file of files) {
      // Several pictures are named after their files where these tell the floor.
      const hint = files.length > 1 ? NAME_HINTS.findIndex((words) => words.test(file.name)) : -1;
      // A guess would be wrong too often, so the others are counted and named with one tap later.
      const name = files.length > 1 ? this._floorNames(unit).find((free) => free === this._texts.floor_names[hint])
        || this._fill(this._texts.next_name, { number: this._gateway.floors.filter((floor) => floor.unit === unit).length + 1 }) : undefined;
      const floorId = await this._takeOne(file, more ? null : this._floor.id, { name, unit });
      if (!floorId) break;
      first ||= floorId;
    }
    if (!first) return;
    this._floorId = first;
    this._render();
  }

  /** Save a picture and look for its rooms; the floor it belongs to, or null. */
  async _takeOne(file, known, added) {
    this._error = null;
    this._busy = "picture";
    this._render();
    let image;
    try {
      image = await shrink(file);
    } catch (err) {
      window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
      this._busy = false;
      this._error = err?.code || "no_image";
      this._render();
      return null;
    }
    const { canvas, data } = image;
    const floorId = known || await this._addFloor(added);
    if (!floorId || !await this._setImage(floorId, { data, width: canvas.width, height: canvas.height })) return null;
    // The rooms of the picture before this one may still be on their way.
    await this._saved;
    await this._read();
    const floor = this._gateway?.floors?.find((item) => item.id === floorId);
    if (!floor || !this.isConnected) return null;
    if (!floor.rooms.length) {
      this._floorId = floorId;
      this._editing = true;
      this._mode = "rooms";
      await this._findRooms(canvas);
    }
    return floorId;
  }
}

if (!customElements.get("opus-floor-plan-panel")) {
  customElements.define("opus-floor-plan-panel", OpusFloorPlanPanel);
}
