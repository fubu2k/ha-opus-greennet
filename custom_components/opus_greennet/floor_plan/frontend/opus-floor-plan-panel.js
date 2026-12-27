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
const COMMAND_LINKS = "opus_greennet/config_backup";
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
// Width and height in pixels that a device with its name in two lines takes on a phone.
const NAME_SPACE = [82, 72];
const STEP = 0.01;
// Rooms: the smallest side, and how near walls stick to each other.
const ROOM_SIDE = 0.03;
const STICKY = 0.012;
const WALL = 0.03;
// Keep in step with store.py.
const MOST_ROOMS = 60;
const MOST_SIGNS = 300;
// The same as in store.py.
const MOST_CORNERS = 24;
// MAX_FLOORS in store.py.
const MOST_FLOORS = 40;
// The longer side of the picture in which walls are looked for.
const SEEN = 700;
// What is shorter than this share of the picture is taken for text or furniture.
// A slanted photo tears walls apart, so shorter pieces have their turn after that.
const WALL_LENGTHS = [0.26, 0.1];
// The same for looking for all rooms at once, where a wall may be drawn finer.
const SEEN_ROOMS = 1400;
// A garden is told by its colours, which takes fewer.
const SEEN_GARDEN = 320;
const SEEN_DRAWING = 700;
// How wide and high something is at first when it is put onto the plan by its name.
const PIECES = { room: [0.25, 0.3], roof: [0.3, 0.35], grass: [0.9, 0.9], bed: [0.25, 0.1], road: [0.12, 0.4], paving: [0.25, 0.2], water: [0.2, 0.16], tree: [0.1, 0.133], garage: [0.2, 0.22], shed: [0.14, 0.16] };
// What a room is called until somebody chooses its name, in either language.
const UNNAMED = /^(?:Raum|Room|Bereich|Area) \d+$|^$/;
// The colours of the floors, mixed into the background.
// What the name of a file tells about its floor, in the order of the suggested names.
const NAME_HINTS = [/erdgeschoss|ground|(?:^|[^a-z])eg(?![a-z])/i, /obergeschoss|upper|(?:^|[^a-z])og(?![a-z])/i,
  /dach(?!terrasse|garten)|attic|(?:^|[^a-z])dg(?![a-z])/i, /keller|basement|cellar|(?:^|[^a-z])[ku]g(?![a-z])/i, /garage|carport/i,
  // A garden house or a flat at garden level has rooms like any other.
  /garten(?!\s*-?(?:haus|geschoss|wohnung|zimmer))|garden(?!\s*-?(?:house|floor|flat|apartment|room))|au(?:ß|ss)en|outdoor|outside|terrasse|patio|yard|einfahrt|driveway|grundst(?:ü|ue)ck|(?:^|[^a-z])hof(?![a-z])/i];
// A plan of what is outside: it needs no rooms and is drawn as a garden, not as a house.
// "Ground floor with garden" is still a floor.
const isOutside = (name) => NAME_HINTS[5].test(name) && !NAME_HINTS.slice(0, 4).some((words) => words.test(name));
// Rooms with less than this between them still count as neighbours, in shares of the plan.
const JOIN_GAP = 0.03;
/** How far from a wall the middle of a device is that hangs there, as a share of the house. */
const WALL_SIDE = 0.045;
/** Devices that are part of a wall, and what tells that it is a door and not a window. */
/** What lies on the floor or hangs beside a door at first, but may be anywhere in the room. */
const STARTS_AT_WALL = new Set(["leak", "temperature"]);
/** What looks around from the ceiling, so it starts near the middle of the room. */
const STARTS_IN_MIDDLE = new Set(["smoke", "motion", "multisensor"]);
/** Kinds whose name rather tells what they switch or measure than where they are. */
const NAMED_AFTER_OTHERS = new Set(["button", "input", "meter", "clamp", "control", "timer", "heating", "climate"]);
/** Words for the same room, in the forms of `wordsOf`. */
const SAME_ROOM = [["living", /^(wohn(en|zimmer|bereich|raum)?|living(room)?|lounge)$/], ["dining", /^(ess(en|zimmer|bereich)?|dining(room)?)$/],
  ["sleeping", /^(schlaf(en|zimmer|raum)?|(master)?bedroom)$/], ["bath", /^(bad(ezimmer)?|bath(room)?)$/], ["toilet", /^(wc|toilette|toilet|klo)$/], ["kitchen", /^(kueche|kochen|kitchen)$/],
  ["office", /^(buero|arbeiten|arbeitszimmer|office|study)$/], ["child", /^(kind|kinderzimmer|child|kids(room)?)$/], ["hall", /^(flur|diele|korridor|hall(way)?|corridor)$/],
  ["utility", /^(hwr|hauswirtschaftsraum|utility(room)?)$/], ["guest", /^(gast|gaeste|gaestezimmer|guest(room)?)$/]];
/** Words that tell nothing about the room, such as the "room" of "living room". */
const NO_ROOM = /^(room|zimmer|raum|the|der|die|das|im|in|am|und|and)$/;
/** What follows the room in one word, as in "Küchenfenster". */
const ROOM_AND_DEVICE = /^[ns]?(fenster|tuer|licht|lampe|leuchte|jalousie|rolll?aden|steckdose|schalter|taster|sensor|melder|heizung|thermostat|griff|kontakt|window|door|light|lamp|blind|sensor)/;
/** Words that tell what a device is and not where; the rest of its name may tell the window. */
const WINDOW_WORDS = /griff|kontakt|contact|handle|fenster|window|jalousie|roll?ladn?en|rollo|blind|shutter|sensor|^tuer$|^door$/;
/** Questions about rooms that are shown at the same time. */
const QUESTIONS = 3;
/** The words of a name in lower case and without accents, those for the same room alike. */
function wordsOf(name) {
  // "WohnenEssen" is two words.
  return (name || "").replace(/([a-zäöüß])(?=[A-ZÄÖÜ])/g, "$1 ").toLowerCase().replace(/ä/g, "ae").replace(/ö/g, "oe").replace(/ü/g, "ue").replace(/ß/g, "ss").normalize("NFD").replace(/[\u0300-\u036f]/g, "")
    .split(/[^a-z0-9]+/).filter((word) => word && !NO_ROOM.test(word)).map((word) => SAME_ROOM.find(([, words]) => words.test(word))?.[0] || word);
}
/** Have an error or a failed attempt written to the debug log; the frame of the page sends it. */
function tell(err) {
  window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
}

/** Windows and doors that are drawn, as many as store.py takes. */
const MOST_OPENINGS = 200;
const OPENING_ICONS = { window: "mdi:window-closed-variant", blind: "mdi:window-shutter", door: "mdi:door" };
const IN_WALL = new Set(["cover", "handle", "contact"]);
/** What usually hangs at a wall or is behind one, in its box or in the distribution board. A switching actuator is one unless it is a lamp. */
const AT_WALL = new Set(["button", "plug", "timer", "panel", "valve", "heating", "climate", "input", "meter", "clamp", "control", "siren"]);
const DOOR = /tür|tuer|eingang|entrance|\btor\b|(garagen|hof|roll|schiebe)tor|door|\bgate\b/i;
const HOUSE_DOOR = /haus|eingang|front|entrance|entry|main|terrass|patio|balkon|balcon|garage|garten|garden|keller|cellar|hof/i;
// A building of its own next to the house, not a floor of it.
const APART = /garage|carport|garten\s*-?haus|garden\s*-?house|schuppen|shed|nebengeb/i;
// The view from the side: how far the back is moved to the right, and how flat the floors lie.
const [SLANT, FLAT] = [0.42, 0.55];
// What an area of the garden is made of, from the ground up; anything else is paved.
const MATERIALS = [["grass", /rasen|wiese|lawn|grass/i], ["bed", /beet|bed|hecke|strauch|hedge|bush/i], ["road", /einfahrt|zufahrt|auffahrt|weg|hof|drive|path/i],
  ["paving", /terrasse|patio|deck/i], ["water", /pool|teich|(?:^|[^a-z])see(?![a-z])|pond|lake|wasser|water/i],
  ["roof", /haus|house|garage|carport|dach|roof|schuppen|shed/i], ["tree", /^(?:baum|tree)(?: \d+)?$/i]];
// Trees are drawn without a name, and what stands below one belongs to the ground around it.
const materialOf = ({ name }) => MATERIALS.find(([, words]) => words.test(name))?.[0] || "paving";
const isTree = (room) => materialOf(room) === "tree";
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
      pdf: "A PDF works too, also an electrical plan: its signs for lamps, switches, sockets and detectors show where your devices belong.",
      privacy: "The picture stays in your Home Assistant. Only administrators see it.",
      picture: "Choose a picture or PDF", blank: "Start without a picture" },
    floor_names: ["Ground floor", "Upper floor", "Attic", "Basement", "Garage", "Garden"], next_name: "Floor {number}",
    files: { title: "All plans", text: "Keep them as a file, or take them to another Home Assistant.", save: "Save as a file", load: "Load from a file",
      warning: "The file holds your pictures. Pass it on only if that is fine with you.",
      same_one: "A plan with this name exists already.", same: "{number} plans with these names exist already.",
      replace: "Replace", add: "Add as well", loaded_one: "1 plan was loaded.", loaded: "{number} plans were loaded.",
      left_out_one: "1 device does not exist here and is missing on the plans.", left_out: "{number} devices do not exist here and are missing on the plans.",
      first: "Load plans from a file", working: "Working on the plans …" },
    floors: "Floors", add_floor: "Add a plan", house: "Whole house", house_label: "All floors of the house with the devices", house_back: "Close the list", units: "Apartments", main_unit: "House",
    add: { title: "Another floor, a garage, the garden or an apartment", which: "What is it?", own: "Another name", unit: "It belongs to",
      new_unit: "Add an apartment", unit_name: "Name of the apartment, for example granny flat", several: "You can choose several pictures at once. Each becomes a plan of its own." },
    basis: { label: "Show reception", last: "Now", days: "Last 7 days" },
    whole: "Whole plan", crowd: "{number} devices", crowd_one: "1 device", crowd_word: "devices", open_room: "Open the room",
    names: "Names", picture: "Picture",
    modes: { label: "What to edit", devices: "Devices", rooms: "Rooms", plan: "Plan" },
    rooms: {
      intro: "Tap a room to choose its name. Is one missing? Tap where it is.", blank: "Choose the rooms under “Draw it yourself” or tap where one is. Then drag their walls.",
      chosen: "Choose the name. Is a wall or a corner in the wrong place? Drag it.",
      shape: "Drag a wall by its round handle, a corner by its square one. Tap a corner to make it round.",
      form: "Shape of the room", all_round: "All corners round", one_round: "Round a corner", bow_where: "Tap the arc in the corner that should be round, or drag it.", notch: "Notch", dot: "Set a point", dot_where: "Tap a wall where the new point should be. You can drag it right away.", notch_where: "Where is the notch? Tap that corner or wall in the plan.", notch_corner: "Notch at corner {number}",
      notch_wall: "Notch in this wall: {wall}", notch_drag: "Drag the square handle of the notch until it fits.", notch_gone: "Remove the notch", bow: "Make corner {number} round",
      this_wall: "This wall", bend: "Bend the wall", bedgetext: "For an L-shaped room: bend the wall, then drag one half of it. The step in between can be moved as well.",
      this_corner: "This corner", pointed: "Pointed", round: "Round", how_round: "How round", remove_corner: "Remove the corner", corner_label: "corner {number}",
      looking: "Looking for the rooms in the picture …", nothing: "The page could not make out any rooms in this picture. Draw them yourself: choose a room below or tap where it is.",
      start: "Name the rooms", next: "Next room", ready: "Arrange the devices",
      name: "Name of the room", own: "Another name", remove: "Delete", split: "Split the room", apart: "Make it a room of its own", none: "Room", fresh: "Room {number}",
      none_yet: "No room is drawn yet. Rooms turn your picture into a plain drawing.",
      count_one: "1 room is drawn.", count: "{number} rooms are drawn.",
      corner: "Rooms can have any shape: tap one, then drag its walls and corners. A small room can lie on top of a large one.",
      again: "Look for the rooms again", sure: "This replaces all rooms that are drawn now.", yes: "Yes, look again",
      walls: ["left wall", "top wall", "right wall", "bottom wall", "slanted wall"], wall: "{name}, {wall}",
      fill_one: "Put 1 device into its room", fill: "Put {number} devices into their rooms",
      placed: "Drag {name} to its place, then its edges to the right size.", build: "Draw it yourself", another: "Add a new room", join: "Join", marked: "{number} rooms are marked.", join_keys: "Several at once: hold Ctrl and click the rooms.", join_where: "Tap the room that belongs to it. Both become one room, for example an L.", join_none: "No other room lies next to it. Drag the room to the other one until they touch.", join_not: "These rooms cannot be joined: they have to touch along a straight wall.", more_names: "Names already used", build_text: "Tap what there is. It is put onto the plan, then drag it to its place and size.", names: ["Living room", "Kitchen", "Hall", "Bathroom", "Toilet", "Bedroom", "Child's room", "Study", "Utility room", "Garage"],
      fill_text: "They are spread out there. Then drag each to its real place.",
    },
    areas: {
      mode: "Areas", open: "Open the area", card: "This plan", delete_plan: "Delete the plan",
      names: ["Patio", "Lawn", "Path", "Driveway", "Garage", "Carport", "Flower bed", "Pool", "Pond", "Tree", "House", "Garden house"],
      found: { patio: "Patio", path: "Path", drive: "Driveway", pool: "Pool", pond: "Pond", tree: "Tree", house: "House", garage: "Garage", shed: "Garden house", lawn: "Lawn", bed: "Bed" },
      looking: "Looking for the patio, water, paths and trees in the picture …", sure: "This replaces all areas that are drawn now.",
      nothing: "The page could not make out any areas in this picture. Draw them yourself: choose one below or tap where it is.",
      again: "Look for areas in the picture", seen: "The page made this out. Is something wrong? Tap it to rename, move or delete it.",
      intro: "Tap an area to choose its name. Is one missing? Tap where it is.", blank: "Choose the areas under “Draw it yourself” or tap where one is. Then drag their edges.",
      chosen: "Choose the name. Is an edge or a corner in the wrong place? Drag it.",
      shape: "Drag an edge by its round handle, a corner by its square one. Tap a corner to make it round.",
      form: "Shape of the area", dot_where: "Tap an edge where the new point should be. You can drag it right away.", notch_where: "Where is the notch? Tap that corner or edge in the plan.", notch_wall: "Notch in this edge: {wall}",
      this_wall: "This edge", bend: "Bend the edge", bedgetext: "For an L-shaped area: bend the edge, then drag one half of it. The step in between can be moved as well.",
      start: "Name the areas", next: "Next area", name: "Name of the area", split: "Split the area", another: "Add a new area", join: "Join", marked: "{number} areas are marked.", join_keys: "Several at once: hold Ctrl and click the areas.", join_where: "Tap the area that belongs to it. Both become one.", join_none: "No other area lies next to it. Drag the area to the other one until they touch.", join_not: "These areas cannot be joined: they have to touch along a straight edge.", apart: "Make it an area of its own", none: "Area", fresh: "Area {number}",
      none_yet: "Put the devices straight onto the plan. If you like, tap into it to draw areas such as the patio, the lawn or the driveway.",
      count_one: "1 area is drawn.", count: "{number} areas are drawn.",
      corner: "Areas can have any shape: tap one, then drag its edges and corners. A small area can lie on top of a large one.",
      walls: ["left edge", "top edge", "right edge", "bottom edge", "slanted edge"],
      fill_one: "Put 1 device into its area", fill: "Put {number} devices into their areas",
    },
    zoom_in: "Zoom in", zoom_out: "Zoom out",
    edit: "Edit", done: "Done",
    small: "You change the plan on a tablet or computer. A phone screen is too small for that.",
    small_empty: "Open this page on a tablet or computer and upload your floor plan there. After that you see it here on your phone too.",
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
      no_image: "This file cannot be read. JPG, PNG and PDF work.", no_pdf: "This PDF cannot be read. If it has a password, save it without one first.",
      bad_sign: "The signs could not be saved. Please try again.",
      bad_opening: "The windows and doors could not be saved. Please try again.",
      too_many: "There can be no more floors.", too_many_rooms: "There can be no more rooms on this floor.", bad_name: "Please give the floor a name.",
      bad_file: "This file holds no plans of this page, or it is from a newer version. Nothing was loaded.",
      not_ready: "Home Assistant is still connecting to the gateway. Please try again in a moment.",
      not_found: "This no longer exists. The page was read again.", other: "This could not be saved. Please try again." },
    pages: { title: "Which pages are floor plans?", one: "Which page is the plan?", text: "Each page becomes a plan of its own.", page: "Page {number}", take: "Use these pages", take_one: "Use this page",
      more: "Only the first {number} pages are shown.", reading: "The PDF is being read ..." },
    signs: { title: "Signs of the electrical plan", text: "Tap a sign on the plan and choose the device that is there.", found: "{number} signs of the electrical plan are waiting under Devices.",
      which: "Which device is here?", nothing: "All devices are on a plan already.", others: "Other devices", wrong: "Is it something else?", remove: "Remove the sign", remove_all: "Remove all signs", label: "Sign: {kind}",
      names: { light: "Lamp", button: "Wall switch", switch: "Wireless switch", socket: "Socket", cover: "Blind switch", motion: "Motion detector", smoke: "Smoke detector", handle: "Window handle or contact", panel: "Room thermostat" } },
    openings: { title: "Windows and doors", none: "None are drawn yet.", count_one: "1 is drawn. Tap it to change it.", count: "{number} are drawn. Tap one to change it, or drag it along the wall.",
      add: { window: "Draw a window", door: "Draw a door" }, where: { window: "Tap the wall where the window is.", door: "Tap the wall where the door is." },
      search: "Look for them in the picture", found: "{number} more found.", nothing: "The page found no more in the picture. Draw them yourself.", remove: "Remove", what: "What is here?",
      names: { window: "Window", blind: "Window with blind", door: "Door" }, label: "{kind}, {room}" },
    homes: { title: "Where do these belong?", text: "Tap the room. The device is put there, and you can drag it afterwards.", area: "Area in Home Assistant: {room}", later: "Not now", more_one: "Then 1 more comes.", more: "Then {number} more come." },
    walls: { start: "Arrange the devices anew", text: "Blinds and handles go into the windows, switches and sockets to the walls, detectors to the middle. This also moves devices that you placed yourself.", back: "Back to where they were", done: "The devices are arranged anew. You can still drag each one freely, for example a switch under a table." },
    live: { siren: "Alarm!", quiet: "No alarm", partly: "No alarm, {on} of {all} on", on: "On", off: "Off", level: "On, {percent} %", open: "Open", closed: "Closed", position: "{percent} % open", opening: "Opening", smoke: "Smoke detected!", leak: "Water detected!", motion: "Movement detected", still: "No movement", tilted: "Tilted", draws: "{power} now", saving: "The gateway is being backed up", writing: "Settings are being written back", checking: "The gateway is being checked", learning: "Ready to learn new devices", offline: "The gateway cannot be reached", listening: "Listening to your devices", closing: "Closing", lamps: "{number} on" },
    heat: { link: "Link heating", locked: "Still locked.", warm: "Heating now", calm: "Not heating now", valve: "Valve {valve} % open", now: "{temperature} °C", target: "set to {target} °C",
      firmware: "This needs gateway firmware 2.1. The gateway will then control the radiators itself, even without Home Assistant.",
      later: "The firmware of your gateway can do it. This page will learn it with a later update.",
      unfit: "“{name}” belongs to the heating. Linking it is not possible yet." },
    gateway: "Gateway", gateway_text: "All values are how well the gateway hears a device here.",
    levels: { good: "Good", close: "Close to the limit", relayed: "Weak, good through a repeater", weak: "Weak", none: "No value" },
    advice: { close: "It works, but there is little to spare.",
      relayed: "Leave the repeater switched on.",
      weak: "Messages can get lost. A repeater about halfway to the gateway may help." },
    repeater: "Repeater switched on",
    radio_switch: "Wall switch {id}", radio_sensor: "Sensor {id}",
    radio: "The gateway only knows this device from the links of others. How well it is heard is not known.",
    links: {
      now: "Controls directly, also without Home Assistant:", none: "Controls nothing directly yet.", start: "Link", off_plan: "not on a plan", other_plan: "Go to the plan {name}",
      elsewhere: "On another floor or in the garden? Show the whole house, or choose another plan above the drawing.",
      pick: "Tap what it should control on the plan, or drag a line there. Tap a linked device to take its link away. Pale devices cannot be linked to it.",
      unfit: "“{name}” cannot be linked to it.", mixed: "Lamps and blinds need different functions. Please link them one after the other.",
      fresh: "new", remove: "will be removed", replaces: "replaces: {name}", drop: "Leave it as it is", when: "When should it happen?", outputs: "Which output?",
      check: "Check", discard: "Discard", checking: "Checking. Nothing is written yet …", writing: "Writing and reading back. This can take a minute …",
      checked: "Nothing is written yet. This would change:", unchanged: "There is nothing to change.", back: "Back",
      access: "Turn on write access first: Settings > Devices & services > Opus GreenNet Bridge > Configure > Write access to device settings.",
      password: "Set a password for the backups first, in the tab Backup. The links are saved before anything is written.", to_password: "Set a password",
      test: "Now test it: use the button or sensor once and see whether every device does what it should.",
      written: "Written and read back.", partly: "Not everything worked.", undo: "Undo", missing: "The gateway does not know “{name}” any more.",
      lost: "The connection was lost. Please look at the links before you try again.", loading: "Reading the links …", gone: "This device can no longer be linked.",
    },
    tune: {
      start: "Settings", title: "Settings of the device", reading: "Reading the settings from the device …", pick: "Change what you like. Nothing is written before you have checked it.",
      nothing: "Nothing is changed yet.", saved: "The present settings are saved first, so you can undo this.", same: "Is set this way already.",
      password: "Set a password for the backups first, in the tab Backup. The settings are saved before anything is written.",
      lost: "The connection was lost. Please read the settings again before you go on.", again: "Read again", test: "Now test whether the device does what it should.",
    },
    deleted: "The gateway no longer knows this device.",
    now_direct: "Directly {dbm} dBm", now_repeater: "{dbm} dBm through a repeater", heard: "Last heard {when}",
    days_count: "{telegrams} telegrams on {days} of the last 7 days", days_none: "Nothing was counted in the last 7 days.",
    days_failed: "The last 7 days could not be loaded.",
    close: "Close",
    alarm: { title: "What is connected?", one: "Alarm system or siren", output: "Output {number}: alarm system or siren",
      text: "While this output is on, the plan shows an alarm. It is never switched when you look for a device or choose all of them.", failed: "This could not be stored. Please try again." },
    relay: { on: "Switch the repeater on", off: "Switch the repeater off", yes_on: "Switch on now", yes_off: "Switch off now", no: "Cancel",
      ask_on: "The device then passes on the radio messages of others. That helps devices behind it that are heard badly. Switch on only as many repeaters as needed: too many get in each other's way.",
      ask_off: "The device then no longer passes on the radio messages of others. Devices that are only heard through it may no longer answer.",
      busy: "Writing to the device and reading back…", done_on: "The repeater is switched on. The device has confirmed it.", done_off: "The repeater is switched off. The device has confirmed it.",
      writes: "Writing settings is switched off for this gateway. Switch it on in the options of the integration first.",
      trial: "A repeater trial is running. Until it ends, no other repeater should be changed.",
      failed: "The device did not confirm it. It may be out of reach. Please try again." },
    notes: ["The colour belongs to the device itself. It says nothing about the places around it.",
      "The gateway does not say which repeater passes a message on, so the plan shows no radio paths."],
    dashboard: { title: "Dashboard for the house", text: "Your floor plan as a page of its own in the sidebar, to switch lights, blinds and more. Devices of other brands can be added there. Nothing of OPUS can be changed there.",
      show: "Show as a dashboard of its own", everybody: "All users of your Home Assistant see it, with the plans and pictures.", open: "Open the dashboard" },
    kinds: { siren: "Alarm system or siren", valve: "Radiator thermostat", heating: "Heating control", panel: "Room thermostat", smoke: "Smoke or heat detector",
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
      pdf: "Ein PDF geht auch, ebenso ein Elektroplan: Seine Zeichen für Lampen, Schalter, Steckdosen und Melder zeigen, wo deine Geräte hingehören.",
      privacy: "Das Bild bleibt in deinem Home Assistant. Nur Administratoren sehen es.",
      picture: "Bild oder PDF wählen", blank: "Ohne Bild beginnen" },
    floor_names: ["Erdgeschoss", "Obergeschoss", "Dachgeschoss", "Keller", "Garage", "Garten"], next_name: "Stockwerk {number}",
    files: { title: "Alle Pläne", text: "Heb sie als Datei auf oder nimm sie in ein anderes Home Assistant mit.", save: "Als Datei speichern", load: "Aus Datei laden",
      warning: "Die Datei enthält deine Bilder. Gib sie nur weiter, wenn das für dich in Ordnung ist.",
      same_one: "Einen Plan mit diesem Namen gibt es schon.", same: "{number} Pläne mit diesen Namen gibt es schon.",
      replace: "Ersetzen", add: "Zusätzlich anlegen", loaded_one: "1 Plan wurde geladen.", loaded: "{number} Pläne wurden geladen.",
      left_out_one: "1 Gerät gibt es hier nicht, es fehlt auf den Plänen.", left_out: "{number} Geräte gibt es hier nicht, sie fehlen auf den Plänen.",
      first: "Pläne aus einer Datei laden", working: "Die Pläne werden verarbeitet …" },
    floors: "Stockwerke", add_floor: "Plan hinzufügen", house: "Ganzes Haus", house_label: "Alle Stockwerke des Hauses mit den Geräten", house_back: "Liste schließen", units: "Wohnungen", main_unit: "Haus",
    add: { title: "Noch ein Stockwerk, eine Garage, der Garten oder eine Wohnung", which: "Was ist es?", own: "Anderer Name", unit: "Gehört zu",
      new_unit: "Wohnung hinzufügen", unit_name: "Name der Wohnung, z. B. Einliegerwohnung", several: "Du kannst mehrere Bilder auf einmal wählen. Jedes wird ein eigener Plan." },
    basis: { label: "Empfang zeigen", last: "Jetzt", days: "Letzte 7 Tage" },
    whole: "Ganzer Plan", crowd: "{number} Geräte", crowd_one: "1 Gerät", crowd_word: "Geräte", open_room: "Raum öffnen",
    names: "Namen", picture: "Bild",
    modes: { label: "Was du bearbeitest", devices: "Geräte", rooms: "Räume", plan: "Plan" },
    rooms: {
      intro: "Tippe einen Raum an und wähle seinen Namen. Fehlt einer? Tippe dorthin, wo er ist.", blank: "Wähle die Räume unter „Selbst zeichnen“ oder tippe dorthin, wo einer ist. Zieh dann ihre Wände zurecht.",
      chosen: "Wähle den Namen. Sitzt eine Wand oder Ecke falsch? Zieh sie zurecht.",
      shape: "Wände ziehst du am runden Griff, Ecken am eckigen. Tippe eine Ecke an, um sie rund zu machen.",
      form: "Form des Raums", all_round: "Alle Ecken rund", one_round: "Ecke rund machen", bow_where: "Tippe auf den Bogen in der Ecke, die rund werden soll, oder ziehe ihn.", notch: "Einbuchtung", dot: "Punkt setzen", dot_where: "Tippe auf die Wand, wo der neue Punkt hin soll. Du kannst ihn gleich ziehen.", notch_where: "Wo ist die Einbuchtung? Tippe im Plan auf die Ecke oder Wand.", notch_corner: "Einbuchtung an Ecke {number}",
      notch_wall: "Einbuchtung in dieser Wand: {wall}", notch_drag: "Zieh den eckigen Griff der Einbuchtung, bis sie passt.", notch_gone: "Einbuchtung entfernen", bow: "Ecke {number} rund machen",
      this_wall: "Diese Wand", bend: "Wand teilen", bedgetext: "Für einen L-förmigen Raum: Wand teilen, dann eine Hälfte ziehen. Auch die Stufe dazwischen lässt sich verschieben.",
      this_corner: "Diese Ecke", pointed: "Eckig", round: "Rund", how_round: "Wie rund", remove_corner: "Ecke entfernen", corner_label: "Ecke {number}",
      looking: "Suche die Räume im Bild …", nothing: "Auf diesem Bild konnte die Seite keine Räume erkennen. Zeichne sie selbst: Wähle unten einen Raum oder tippe dorthin, wo er ist.",
      start: "Räume benennen", next: "Nächster Raum", ready: "Geräte anordnen",
      name: "Name des Raums", own: "Anderer Name", remove: "Löschen", split: "Raum teilen", apart: "Eigener Raum", none: "Raum", fresh: "Raum {number}",
      none_yet: "Noch ist kein Raum gezeichnet. Mit den Räumen wird aus deinem Bild eine einheitliche Grafik.",
      count_one: "1 Raum ist gezeichnet.", count: "{number} Räume sind gezeichnet.",
      corner: "Räume können jede Form haben: Tippe einen an und zieh seine Wände und Ecken. Ein kleiner Raum darf auf einem großen liegen.",
      again: "Räume neu suchen", sure: "Das ersetzt alle Räume, die jetzt gezeichnet sind.", yes: "Ja, neu suchen",
      walls: ["linke Wand", "obere Wand", "rechte Wand", "untere Wand", "schräge Wand"], wall: "{name}, {wall}",
      fill_one: "1 Gerät in seinen Raum setzen", fill: "{number} Geräte in ihre Räume setzen",
      placed: "Zieh {name} an den richtigen Platz und dann die Ränder auf die richtige Größe.", build: "Selbst zeichnen", another: "Neuen Raum hinzufügen", join: "Zusammenfügen", marked: "{number} Räume sind markiert.", join_keys: "Mehrere auf einmal: Strg halten und die Räume anklicken.", join_where: "Tippe den Raum an, der dazugehört. Aus beiden wird einer, zum Beispiel ein L.", join_none: "Daneben liegt kein anderer Raum. Zieh den Raum an den anderen, bis sie sich berühren.", join_not: "Diese Räume lassen sich nicht zusammenfügen: Sie müssen sich an einer geraden Wand berühren.", more_names: "Schon vergebene Namen", build_text: "Tippe an, was es gibt. Es kommt auf den Plan, dann ziehst du es an seinen Platz und auf seine Größe.", names: ["Wohnzimmer", "Küche", "Flur", "Bad", "WC", "Schlafzimmer", "Kinderzimmer", "Büro", "HWR", "Garage"],
      fill_text: "Sie werden dort verteilt. Zieh danach jedes an seinen richtigen Platz.",
    },
    areas: {
      mode: "Bereiche", open: "Bereich öffnen", card: "Dieser Plan", delete_plan: "Plan löschen",
      names: ["Terrasse", "Rasen", "Weg", "Einfahrt", "Garage", "Carport", "Beet", "Pool", "Teich", "Baum", "Haus", "Gartenhaus"],
      found: { patio: "Terrasse", path: "Weg", drive: "Einfahrt", pool: "Pool", pond: "Teich", tree: "Baum", house: "Haus", garage: "Garage", shed: "Gartenhaus", lawn: "Rasen", bed: "Beet" },
      looking: "Suche Terrasse, Wasser, Wege und Bäume im Bild …", sure: "Das ersetzt alle Bereiche, die jetzt gezeichnet sind.",
      nothing: "Auf diesem Bild konnte die Seite keine Bereiche erkennen. Zeichne sie selbst: Wähle unten einen oder tippe dorthin, wo er ist.",
      again: "Bereiche im Bild suchen", seen: "Das hat die Seite erkannt. Stimmt etwas nicht? Tippe es an, um es umzubenennen, zu verschieben oder zu löschen.",
      intro: "Tippe einen Bereich an und wähle seinen Namen. Fehlt einer? Tippe dorthin, wo er ist.", blank: "Wähle die Bereiche unter „Selbst zeichnen“ oder tippe dorthin, wo einer ist. Zieh dann ihre Ränder zurecht.",
      chosen: "Wähle den Namen. Sitzt ein Rand oder eine Ecke falsch? Zieh sie zurecht.",
      shape: "Ränder ziehst du am runden Griff, Ecken am eckigen. Tippe eine Ecke an, um sie rund zu machen.",
      form: "Form des Bereichs", dot_where: "Tippe auf den Rand, wo der neue Punkt hin soll. Du kannst ihn gleich ziehen.", notch_where: "Wo ist die Einbuchtung? Tippe im Plan auf die Ecke oder den Rand.", notch_wall: "Einbuchtung in diesem Rand: {wall}",
      this_wall: "Dieser Rand", bend: "Rand teilen", bedgetext: "Für einen L-förmigen Bereich: Rand teilen, dann eine Hälfte ziehen. Auch die Stufe dazwischen lässt sich verschieben.",
      start: "Bereiche benennen", next: "Nächster Bereich", name: "Name des Bereichs", split: "Bereich teilen", another: "Neuen Bereich hinzufügen", join: "Zusammenfügen", marked: "{number} Bereiche sind markiert.", join_keys: "Mehrere auf einmal: Strg halten und die Bereiche anklicken.", join_where: "Tippe den Bereich an, der dazugehört. Aus beiden wird einer.", join_none: "Daneben liegt kein anderer Bereich. Zieh den Bereich an den anderen, bis sie sich berühren.", join_not: "Diese Bereiche lassen sich nicht zusammenfügen: Sie müssen sich an einer geraden Kante berühren.", apart: "Eigener Bereich", none: "Bereich", fresh: "Bereich {number}",
      none_yet: "Setz die Geräte direkt auf den Plan. Wenn du magst, tippe hinein und zeichne Bereiche wie Terrasse, Rasen oder Einfahrt.",
      count_one: "1 Bereich ist gezeichnet.", count: "{number} Bereiche sind gezeichnet.",
      corner: "Bereiche können jede Form haben: Tippe einen an und zieh seine Ränder und Ecken. Ein kleiner Bereich darf auf einem großen liegen.",
      walls: ["linker Rand", "oberer Rand", "rechter Rand", "unterer Rand", "schräger Rand"],
      fill_one: "1 Gerät in seinen Bereich setzen", fill: "{number} Geräte in ihre Bereiche setzen",
    },
    zoom_in: "Größer", zoom_out: "Kleiner",
    edit: "Bearbeiten", done: "Fertig",
    small: "Ändern kannst du den Plan am Tablet oder PC. Am Handy ist der Bildschirm dafür zu klein.",
    small_empty: "Öffne diese Seite am Tablet oder PC und lade dort deinen Grundriss hoch. Danach siehst du ihn auch hier am Handy.",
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
      no_image: "Diese Datei lässt sich nicht lesen. JPG, PNG und PDF gehen.", no_pdf: "Dieses PDF lässt sich nicht lesen. Hat es ein Passwort, speichere es vorher ohne.",
      bad_sign: "Die Zeichen ließen sich nicht speichern. Bitte versuche es noch einmal.",
      bad_opening: "Die Fenster und Türen ließen sich nicht speichern. Bitte versuche es noch einmal.",
      too_many: "Mehr Stockwerke gehen nicht.", too_many_rooms: "Mehr Räume gehen auf diesem Stockwerk nicht.", bad_name: "Bitte gib dem Stockwerk einen Namen.",
      bad_file: "Diese Datei enthält keine Pläne dieser Seite, oder sie stammt aus einer neueren Version. Es wurde nichts geladen.",
      not_ready: "Home Assistant verbindet sich noch mit dem Gateway. Bitte versuche es gleich noch einmal.",
      not_found: "Das gibt es nicht mehr. Die Seite wurde neu gelesen.", other: "Das ließ sich nicht speichern. Bitte versuche es noch einmal." },
    pages: { title: "Welche Seiten sind Grundrisse?", one: "Welche Seite ist der Plan?", text: "Aus jeder Seite wird ein eigener Plan.", page: "Seite {number}", take: "Diese Seiten nehmen", take_one: "Diese Seite nehmen",
      more: "Es werden nur die ersten {number} Seiten gezeigt.", reading: "Das PDF wird gelesen ..." },
    signs: { title: "Zeichen aus dem Elektroplan", text: "Tippe ein Zeichen im Plan an und wähle das Gerät, das dort ist.", found: "{number} Zeichen aus dem Elektroplan warten unter „Geräte“.",
      which: "Welches Gerät ist hier?", nothing: "Alle Geräte sind schon auf einem Plan.", others: "Andere Geräte", wrong: "Ist es etwas anderes?", remove: "Zeichen entfernen", remove_all: "Alle Zeichen entfernen", label: "Zeichen: {kind}",
      names: { light: "Lampe", button: "Wandtaster", switch: "Funktaster", socket: "Steckdose", cover: "Jalousietaster", motion: "Bewegungsmelder", smoke: "Rauchmelder", handle: "Fenstergriff oder Kontakt", panel: "Raumthermostat" } },
    openings: { title: "Fenster und Türen", none: "Noch sind keine eingezeichnet.", count_one: "1 Stück eingezeichnet. Tippe es an, um es zu ändern.", count: "{number} Stück eingezeichnet. Tippe eins an, um es zu ändern, oder zieh es an der Wand entlang.",
      add: { window: "Fenster einzeichnen", door: "Tür einzeichnen" }, where: { window: "Tippe auf die Wand, an der das Fenster ist.", door: "Tippe auf die Wand, in der die Tür ist." },
      search: "Im Bild danach suchen", found: "{number} weitere gefunden.", nothing: "Die Seite hat im Bild keine weiteren gefunden. Zeichne sie selbst ein.", remove: "Entfernen", what: "Was ist hier?",
      names: { window: "Fenster", blind: "Fenster mit Jalousie", door: "Tür" }, label: "{kind}, {room}" },
    homes: { title: "Wohin gehören diese Geräte?", text: "Tippe den Raum an. Das Gerät kommt dorthin, danach kannst du es noch ziehen.", area: "Bereich in Home Assistant: {room}", later: "Jetzt nicht", more_one: "Danach kommt noch 1 Gerät.", more: "Danach kommen noch {number} Geräte." },
    walls: { start: "Geräte neu anordnen", text: "Jalousien und Griffe kommen in die Fenster, Taster und Steckdosen an die Wände, Melder in die Mitte. Das verschiebt auch Geräte, die du selbst gesetzt hast.", back: "Zurück, wie es war", done: "Die Geräte sind neu angeordnet. Du kannst trotzdem jedes frei ziehen, zum Beispiel einen Taster unter den Tisch." },
    live: { siren: "Alarm!", quiet: "Kein Alarm", partly: "Kein Alarm, {on} von {all} an", on: "An", off: "Aus", level: "An, {percent} %", open: "Offen", closed: "Geschlossen", position: "{percent} % offen", opening: "Fährt hoch", smoke: "Rauch erkannt!", leak: "Wasser erkannt!", motion: "Bewegung erkannt", still: "Keine Bewegung", tilted: "Gekippt", draws: "{power} gerade", saving: "Das Gateway wird gesichert", writing: "Einstellungen werden zurückgeschrieben", checking: "Das Gateway wird geprüft", learning: "Bereit zum Anlernen neuer Geräte", offline: "Das Gateway ist nicht erreichbar", listening: "Hört auf deine Geräte", closing: "Fährt runter", lamps: "{number} an" },
    heat: { link: "Heizung verknüpfen", locked: "Noch gesperrt.", warm: "Heizt gerade", calm: "Heizt gerade nicht", valve: "Ventil {valve} % offen", now: "{temperature} °C", target: "eingestellt {target} °C",
      firmware: "Dafür braucht dein Gateway die Firmware 2.1. Danach regelt es die Heizkörper selbst, auch ohne Home Assistant.",
      later: "Die Firmware deines Gateways kann das schon. Diese Seite lernt es mit einem späteren Update.",
      unfit: "„{name}“ gehört zur Heizung. Das Verknüpfen ist dafür noch gesperrt." },
    gateway: "Gateway", gateway_text: "Alle Werte zeigen, wie gut das Gateway ein Gerät hier hört.",
    levels: { good: "Gut", close: "Knapp", relayed: "Schwach, über Repeater gut", weak: "Schwach", none: "Kein Wert" },
    advice: { close: "Es klappt, aber viel Reserve ist nicht.",
      relayed: "Lass den Repeater eingeschaltet.",
      weak: "Befehle können verloren gehen. Ein Repeater etwa auf halbem Weg zum Gateway kann helfen." },
    repeater: "Repeater eingeschaltet",
    radio_switch: "Wandtaster {id}", radio_sensor: "Sensor {id}",
    radio: "Das Gateway kennt dieses Gerät nur aus den Verknüpfungen anderer. Wie gut es gehört wird, ist nicht bekannt.",
    links: {
      now: "Steuert direkt, auch ohne Home Assistant:", none: "Steuert noch nichts direkt.", start: "Verknüpfen", off_plan: "nicht im Plan", other_plan: "Zum Plan {name}",
      elsewhere: "In einem anderen Stockwerk oder im Garten? Zeige das ganze Haus oder wähle über der Zeichnung einen anderen Plan.",
      pick: "Tippe im Plan an, was er steuern soll, oder zieh eine Linie dorthin. Tippst du etwas schon Verknüpftes an, wird die Verknüpfung entfernt. Blasse Geräte lassen sich damit nicht verknüpfen.",
      unfit: "„{name}“ lässt sich damit nicht verknüpfen.", mixed: "Lampen und Jalousien brauchen verschiedene Funktionen. Verknüpfe sie bitte nacheinander.",
      fresh: "neu", remove: "wird entfernt", replaces: "ersetzt: {name}", drop: "So lassen, wie es ist", when: "Wann soll es passieren?", outputs: "Welcher Ausgang?",
      check: "Prüfen", discard: "Verwerfen", checking: "Wird geprüft. Noch wird nichts geschrieben …", writing: "Wird geschrieben und zurückgelesen. Das kann eine Minute dauern …",
      checked: "Noch ist nichts geschrieben. Das würde sich ändern:", unchanged: "Es gibt nichts zu ändern.", back: "Zurück",
      access: "Schalte zuerst den Schreibzugriff ein: Einstellungen > Geräte & Dienste > Opus GreenNet Bridge > Konfigurieren > Schreibzugriff auf Geräteeinstellungen.",
      password: "Lege zuerst im Reiter Sicherung ein Passwort fest. Vor dem Schreiben werden die Verknüpfungen gesichert.", to_password: "Passwort festlegen",
      test: "Jetzt prüfen: Betätige den Taster oder Sensor einmal und sieh nach, ob jedes Gerät tut, was es soll.",
      written: "Geschrieben und zurückgelesen.", partly: "Nicht alles hat geklappt.", undo: "Rückgängig machen", missing: "Das Gateway kennt „{name}“ nicht mehr.",
      lost: "Die Verbindung war weg. Sieh dir bitte die Verknüpfungen an, bevor du es noch einmal versuchst.", loading: "Verknüpfungen werden gelesen …", gone: "Dieses Gerät lässt sich nicht mehr verknüpfen.",
    },
    tune: {
      start: "Einstellungen", title: "Einstellungen des Geräts", reading: "Die Einstellungen werden vom Gerät gelesen …", pick: "Ändere, was du möchtest. Geschrieben wird erst, nachdem du es geprüft hast.",
      nothing: "Noch ist nichts geändert.", saved: "Die jetzigen Einstellungen werden vorher gesichert, du kannst es also rückgängig machen.", same: "Ist schon so eingestellt.",
      password: "Lege zuerst im Reiter Sicherung ein Passwort fest. Vor dem Schreiben werden die Einstellungen gesichert.",
      lost: "Die Verbindung war weg. Lies die Einstellungen bitte neu, bevor du weitermachst.", again: "Neu lesen", test: "Jetzt prüfen, ob das Gerät tut, was es soll.",
    },
    deleted: "Das Gateway kennt dieses Gerät nicht mehr.",
    now_direct: "Direkt {dbm} dBm", now_repeater: "{dbm} dBm über einen Repeater", heard: "Zuletzt gehört {when}",
    days_count: "{telegrams} Telegramme an {days} der letzten 7 Tage", days_none: "In den letzten 7 Tagen wurde nichts gezählt.",
    days_failed: "Die letzten 7 Tage ließen sich nicht laden.",
    close: "Schließen",
    alarm: { title: "Was ist angeschlossen?", one: "Alarmanlage oder Sirene", output: "Ausgang {number}: Alarmanlage oder Sirene",
      text: "Solange der Ausgang an ist, zeigt der Plan einen Alarm. Bei „Gerät finden“ und „alle auswählen“ bleibt er immer außen vor.", failed: "Das ließ sich nicht speichern. Bitte noch einmal versuchen." },
    relay: { on: "Repeater einschalten", off: "Repeater ausschalten", yes_on: "Jetzt einschalten", yes_off: "Jetzt ausschalten", no: "Abbrechen",
      ask_on: "Das Gerät gibt dann die Funknachrichten anderer weiter. Das hilft Geräten dahinter, die schlecht gehört werden. Schalte nur so viele Repeater ein wie nötig: Zu viele stören sich gegenseitig.",
      ask_off: "Das Gerät gibt dann keine Funknachrichten anderer mehr weiter. Geräte, die nur über es gehört werden, antworten dann vielleicht nicht mehr.",
      busy: "Wird ans Gerät geschrieben und zurückgelesen …", done_on: "Der Repeater ist eingeschaltet. Das Gerät hat es bestätigt.", done_off: "Der Repeater ist ausgeschaltet. Das Gerät hat es bestätigt.",
      writes: "Das Schreiben von Einstellungen ist für dieses Gateway ausgeschaltet. Schalte es zuerst in den Optionen der Integration ein.",
      trial: "Gerade läuft ein Repeater-Test. Bis er endet, sollte kein anderer Repeater verstellt werden.",
      failed: "Das Gerät hat es nicht bestätigt. Vielleicht ist es gerade nicht erreichbar. Bitte versuche es noch einmal." },
    notes: ["Die Farbe gilt für das Gerät selbst. Über die Stellen daneben sagt sie nichts.",
      "Welcher Repeater eine Nachricht weitergibt, verrät das Gateway nicht. Funkwege zeigt der Plan deshalb nicht."],
    dashboard: { title: "Haus-Dashboard", text: "Dein Grundriss als eigene Seite in der Seitenleiste, um Lampen, Jalousien und mehr zu schalten. Geräte anderer Hersteller kannst du dort ergänzen. An OPUS lässt sich dort nichts verstellen.",
      show: "Als eigenes Dashboard zeigen", everybody: "Alle Benutzer deines Home Assistant sehen es, mit den Plänen und Bildern.", open: "Dashboard öffnen" },
    kinds: { siren: "Alarmanlage oder Sirene", valve: "Heizkörperthermostat", heating: "Heizungssteuerung", panel: "Raumthermostat", smoke: "Rauch- oder Hitzemelder",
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
  contact: "mdi:window-closed-variant", handle: "mdi:window-closed-variant", leak: "mdi:water-alert", input: "mdi:electric-switch",
  meter: "mdi:meter-electric", multisensor: "mdi:radar", control: "mdi:chip",
  siren: "mdi:alarm-light-outline",
};
// They only tell something from time to time: values, or that they are there.
const TELLING = new Set(["temperature", "multisensor", "panel", "wind", "timer", "control", "sensor", "unknown"]);
/** Whether movements are switched off, on the page “Start” or in the system. */
function isCalm() {
  let off = false;
  try {
    off = window.localStorage.getItem("opus_greennet_motion") === "off";
  } catch (_) {
    // A browser that keeps nothing moves as usual.
  }
  return off || window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}
/** Devices that belong to a heating; the gateway links them through a zone of its own. */
const HEATING = ["valve", "heating", "panel", "temperature"];
/** What a job of the page “Backup” means for the gateway; the others do not touch it. */
const GATEWAY_JOBS = { gateway_create: "saving", create_all: "saving", gateway_restore: "writing", link_restore: "writing", copy_restore: "writing",
  gateway_check: "checking", link_check: "checking", copy_check: "checking", copy_read: "checking" };
const GATEWAY_ICONS = { saving: "mdi:download", writing: "mdi:upload", checking: "mdi:magnify", learning: "mdi:plus", offline: "mdi:router-wireless-off" };
/** How long the warm air above a radiator takes to rise, in milliseconds. */
const RISING = 2400;
// Signs of an electrical plan: their icon, and which of them a device may stand on, the likeliest first.
const SIGN_ICONS = { light: "mdi:lightbulb-outline", button: "mdi:light-switch", switch: "mdi:light-switch", socket: "mdi:power-socket-de", cover: "mdi:window-shutter",
  motion: "mdi:motion-sensor", smoke: "mdi:smoke-detector-outline", handle: "mdi:window-closed-variant", panel: "mdi:thermostat" };
const SIGNS_FOR = { light: ["light"], switch: ["light", "socket"], plug: ["socket"], clamp: ["socket"], button: ["button", "switch", "cover"], input: ["button", "switch"], cover: ["cover"],
  motion: ["motion"], smoke: ["smoke"], contact: ["handle"], handle: ["handle"], panel: ["panel"], climate: ["panel"], heating: ["panel"], temperature: ["panel"] };
/** How near a device has to come to a sign to take its place, in shares of the height. */
const ON_SIGN = 0.014;
const PDF_BYTES = 80e6;
const PDF_PAGES = 30;
/** Files of this page that are only loaded when somebody needs them, with the same mark of the version. */
const partOfPage = (name) => { const url = new URL(name, import.meta.url); url.search = new URL(import.meta.url).search; return url.href; };
/** How long signs are looked for; after that the picture is read like any other. */
const READING_MS = 25000;
/** Let a file of this page work on a picture beside the page, for a limited time. */
function inWorker(name, pixels) {
  const worker = new Worker(partOfPage(name), { type: "module" });
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error("Reading the plan took too long")), READING_MS);
    worker.onmessage = ({ data }) => { clearTimeout(timer); resolve(data); };
    worker.onerror = (event) => { clearTimeout(timer); reject(new Error(event.message || "The plan could not be read")); };
    const { data, width, height } = pixels;
    worker.postMessage({ data, width, height }, [data.buffer]);
  }).finally(() => worker.terminate());
}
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
/** The colours of the levels, as the styles name them. */
const LEVEL_COLOURS = { good: "--good", close: "--near", relayed: "--near", weak: "--bad", none: "--faint" };
/** From this many devices on a room can be too full; then it shows their number until it is opened. */
const CROWD = 4;
/** So many times its own size a device needs around it. */
const ROOMY = 2.5;

const STYLE = `
  :host { display: block; min-height: 100vh; background: var(--primary-background-color);
    color: var(--primary-text-color); font-family: var(--ha-font-family-body, Roboto, sans-serif);
    --good: var(--success-color, #43a047); --near: var(--warning-color, #ffa600); --warm: #f4511e; --bad: var(--error-color, #db4437);
    --faint: color-mix(in srgb, var(--secondary-text-color) 55%, transparent);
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
  .home { display: grid; gap: 6px; padding: 10px 0; border-top: 1px solid var(--divider-color); } .home p { margin: 0; overflow-wrap: anywhere; } .home p:first-child { display: flex; align-items: center; gap: 8px; }
  .run, .btn, .chip { transition: transform .12s, background-color .2s, border-color .2s; }
  .run:active, .btn:active, .chip:active { transform: scale(.96); }
  .run { border: 0; background: var(--primary-color); color: var(--text-primary-color, #fff); }
  .btn, .chip { border: 1px solid var(--divider-color); background: var(--card-background-color); }
  .chip { min-height: 40px; padding: 0 16px; font-weight: 400; }
  .chip[aria-pressed=true] { border-color: var(--primary-color); background: var(--soft); font-weight: 500;
    box-shadow: inset 0 0 0 1px var(--primary-color); }
  .danger { color: var(--bad); }
  .switch { display: flex; align-items: center; gap: 12px; min-height: 44px; cursor: pointer; font-weight: 500; } .side .switch input { flex: none; width: 22px; min-width: 0; height: 22px; padding: 0; min-height: 0; margin: 0; accent-color: var(--primary-color); }
  .round { width: 44px; padding: 0; }
  input, select { min-height: 44px; padding: 0 16px; border-radius: 12px; border: 1px solid var(--divider-color);
    background: var(--card-background-color); min-width: 0; }
  a.btn { color: inherit; text-decoration: none; }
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
  .wide .work.editing, .wide .work.beside { grid-template-columns: minmax(0, 1fr) clamp(250px, 34%, 320px); }
  /* Beside the plan the cards scroll on their own, so that the plan stays in view. */
  .wide .work.editing > .side, .wide .work.beside > .side, .wide .work.beside > .card { position: sticky; top: calc(var(--header-height, 56px) + 60px);
    max-height: max(300px, 100vh - var(--work-top, 300px) - 16px); overflow-y: auto; overscroll-behavior: contain; scrollbar-width: thin; }
  .wide .work.editing .waiting, .wide .work.beside .waiting, .wide .work.editing .choices { max-height: none; overflow: visible; }
  /* The next step stays in reach while the names above it scroll. */
  .wide .work.editing > .side .actions { position: sticky; bottom: -1px; z-index: 1; margin: 0 -4px; padding: 10px 4px 4px; background: var(--card-background-color);
    box-shadow: 0 -10px 10px -10px rgb(0 0 0 / 25%); }
  main.editing { padding-top: 16px; padding-bottom: 16px; }
  main.editing .views.main, main.editing .intro, main.editing .units { display: none; }
  main.editing .floors-row { flex-wrap: nowrap; overflow-x: auto; padding: 3px; scrollbar-width: none; } main.editing .floors-row .chip { flex: none; }
  .stage { display: grid; gap: 12px; grid-template-columns: minmax(0, 1fr); }
  .frame { scroll-margin-top: calc(var(--header-height, 56px) + 130px); position: relative; isolation: isolate; overflow: auto; max-height: calc(max(var(--least, 380px), 100vh - var(--away, 350px)) + 4px); border-radius: 16px; border: 1px solid var(--divider-color);
    background: var(--card-background-color); }
  .sheet { position: relative; margin: 0 auto; overflow: hidden; touch-action: manipulation; container-type: inline-size; }
  .paper { position: absolute; }
  .sheet.blank .paper { background-color: var(--card-background-color);
    background-image: linear-gradient(var(--divider-color) 1px, transparent 1px), linear-gradient(90deg, var(--divider-color) 1px, transparent 1px);
    background-size: 5% 6.6667%; }
  .paper img { position: absolute; inset: 0; width: 100%; height: 100%; user-select: none; -webkit-user-drag: none; }
  .sheet.drawn { background: var(--card-background-color); }
  .paper > svg { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; pointer-events: none; }
  .home-walls { --wall: color-mix(in srgb, color-mix(in srgb, var(--primary-text-color) 74%, #4a7896) 84%, var(--card-background-color)); filter: drop-shadow(0 6px 9px rgb(0 0 0 / 26%)); }
  .walls { fill: var(--wall); stroke: var(--wall); stroke-linejoin: round; }
  .tone stop:first-child { stop-color: color-mix(in srgb, var(--room) 15%, var(--card-background-color)); }
  .tone stop:last-child { stop-color: color-mix(in srgb, var(--room) 34%, var(--card-background-color)); }
  .floors .shape { stroke: var(--wall); stroke-linejoin: round; }
  /* The garden, like the plan of a landscape architect. */
  .garden { --ink: color-mix(in srgb, var(--primary-text-color) 62%, var(--card-background-color)); stroke-linejoin: round; stroke-linecap: round; }
  .garden .ground { fill: color-mix(in srgb, #8fa67f 24%, var(--card-background-color)); }
  .garden .material { fill: color-mix(in srgb, var(--stuff) 46%, var(--card-background-color)); }
  .garden .grass { --stuff: #9db389; }
  .garden .bed { --stuff: #8d9f78; }
  .garden .road { --stuff: #b3b2ae; }
  .garden .paving { --stuff: #d3c4aa; }
  .garden .water { --stuff: #6d9db4; }
  .garden .roof { --stuff: #a9adb3; }
  .garden .rim { fill: none; stroke: color-mix(in srgb, var(--ink) 55%, transparent); }
  .garden .rim.grass, .garden .rim.bed { stroke: color-mix(in srgb, var(--ink) 26%, transparent); }
  .garden .rim.roof { stroke: var(--ink); stroke-width: 5; }
  .garden .structure path { fill: none; stroke: color-mix(in srgb, var(--ink) 20%, transparent); stroke-width: 1.1; }
  .garden .depth path { fill: none; stroke: color-mix(in srgb, #ffffff 13%, transparent); }
  .garden #waves path { stroke: color-mix(in srgb, #ffffff 42%, transparent); stroke-width: 1.6; }
  .garden .waves { animation: drift 9s linear infinite; }
  @keyframes drift { to { transform: translateX(60px); } }
  .garden .tree, .chosen path { transform-box: fill-box; transform-origin: center; }
  .pencil { opacity: 0; }
  .pencil path { fill: none; stroke: var(--primary-color); stroke-width: 2; stroke-dasharray: 1; vector-effect: none; }
  .garden .shade { fill: rgb(20 28 24 / 15%); }
  .garden .crown { fill: color-mix(in srgb, #7f9a70 62%, var(--card-background-color)); stroke: color-mix(in srgb, #3f5a3a 72%, var(--ink)); stroke-width: 1.8; }
  .garden .branches { fill: none; stroke: color-mix(in srgb, #3f5a3a 55%, var(--ink)); stroke-width: 1.1; opacity: .6; }
  .garden .trunk { fill: color-mix(in srgb, #3f5a3a 72%, var(--ink)); }
  .glow stop { stop-color: var(--tint); }
  .sheet .over { fill: color-mix(in srgb, var(--primary-color) 14%, transparent); stroke: var(--primary-color); }
  .sheet .label { position: absolute; padding: clamp(5px, 1.4cqw, 14px) 0 0 clamp(6px, 1.6cqw, 16px); overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
    pointer-events: none; font-size: clamp(11px, 2.3cqw, 20px); font-weight: 600;
    /* Still readable where a device is in the way. */
    z-index: 2; text-shadow: 0 0 3px var(--card-background-color), 0 0 3px var(--card-background-color), 0 0 3px var(--card-background-color); }
  .sheet .label.wide { width: auto !important; padding-left: 0; padding-right: 0; transform: translateX(-50%); overflow: visible; }
  .sheet .label.middle { padding: 0; transform: translate(-50%, -50%); }
  .sheet .label.far, .sheet.open.tight .label { display: none; }
  /* More of the room is a swipe away: that side fades out. */
  .frame.more-left { mask-image: linear-gradient(to right, transparent, #000 28px); }
  .frame.more-right { mask-image: linear-gradient(to left, transparent, #000 28px); }
  .frame.more-left.more-right { mask-image: linear-gradient(to right, transparent, #000 28px, #000 calc(100% - 28px), transparent); }
  /* An open room ends softly where its neighbours begin. */
  .sheet.open::after { content: ""; position: absolute; inset: 0; pointer-events: none;
    box-shadow: inset 0 0 clamp(10px, 3cqw, 26px) clamp(6px, 1.8cqw, 16px) var(--card-background-color); }
  .sheet .label.on { color: #04506b; text-shadow: 0 0 4px #fff, 0 0 4px #fff, 0 0 4px #fff; }
  .room { position: absolute; padding: 0; border: 0; background: none; border-radius: 0; }
  .room.marked { z-index: 1; background: color-mix(in srgb, var(--primary-color) 45%, transparent); box-shadow: inset 0 0 0 3px var(--primary-color); }
  .room.joins { background: color-mix(in srgb, var(--good) 32%, transparent); animation: joins 1.2s ease-in-out infinite alternate; }
  .room.apart { background: color-mix(in srgb, var(--card-background-color) 60%, transparent); }
  @keyframes joins { to { background: color-mix(in srgb, var(--good) 14%, transparent); } }
  @media (prefers-reduced-motion: reduce) { .room.joins { animation: none; } .window * { transition: none; } }
  .room[aria-pressed=true] { z-index: 2; cursor: move; touch-action: none; }
  .paper > svg.chosen { z-index: 2; }
  .chosen path { fill: color-mix(in srgb, var(--primary-color) 30%, transparent); stroke: var(--primary-color); stroke-width: 3; vector-effect: non-scaling-stroke;
    stroke-linejoin: round; }
  .handle { position: absolute; z-index: 3; width: 44px; height: 44px; margin: -22px; padding: 0; border: 0; background: none;
    touch-action: none; }
  .handle::after { content: ""; position: absolute; inset: 11px; border-radius: 50%; background: #fff; border: 4px solid var(--primary-color);
    box-shadow: 0 1px 4px rgb(0 0 0 / 40%); }
  .handle.x { cursor: ew-resize; } .handle.y { cursor: ns-resize; } .handle.slanted, .handle.corner { cursor: move; }
  .handle.corner { z-index: 4; width: 34px; height: 34px; margin: -17px; }
  .handle.corner::after { inset: 10px; border-radius: 3px; border-width: 3px; }
  .handle[aria-pressed=true]::after { background: var(--primary-color); box-shadow: 0 0 0 3px #fff, 0 1px 6px rgb(0 0 0 / 60%); }
  .handle.bow { z-index: 4; width: 34px; height: 34px; margin: -17px; cursor: move; }
  .handle.bow::after { inset: 4px; border: 0; background: var(--primary-color); z-index: -1; }
  .handle.bow svg { width: 14px; height: 14px; display: block; margin: auto; fill: none; stroke: #fff; stroke-width: 3; stroke-linecap: round; pointer-events: none; }
  /* A finger needs more than a mouse. */
  @media (pointer: coarse) { .handle.corner, .handle.bow { width: 44px; height: 44px; margin: -22px; } .handle.corner::after { inset: 14px; } .handle.bow::after { inset: 8px; } }
  .handle.dent { z-index: 5; cursor: pointer; display: grid; place-items: center; color: #fff; --mdc-icon-size: 18px; }
  .handle.dent::after { inset: 6px; border: 2px solid #fff; background: var(--near); z-index: -1; }
  @media (prefers-reduced-motion: no-preference) { .handle.dent::after { animation: dent 1.4s ease-in-out infinite alternate; } }
  @keyframes dent { to { transform: scale(1.2); } }
  .dotting { position: absolute; inset: 0; z-index: 5; padding: 0; border: 0; background: none; cursor: crosshair; touch-action: none; }
  .how-round { display: grid; } .how-round input { width: 100%; min-width: 0; min-height: 44px; padding: 0; margin: 0; accent-color: var(--primary-color); }
  .build summary { cursor: pointer; min-height: 44px; display: flex; align-items: center; font-weight: 600; }
  .build summary::before { content: ""; width: 8px; height: 8px; margin: 0 14px 0 4px; border: solid currentColor; border-width: 0 2px 2px 0; transform: rotate(-45deg); }
  .build[open] summary::before { transform: rotate(45deg); }
  .choices { display: flex; flex-wrap: wrap; gap: 8px; max-height: 40vh; overflow-y: auto; padding: 3px; }
  .sheet .hint { position: absolute; inset: 0; display: grid; place-items: center; padding: 16px; text-align: center; }
  .sheet.aiming { cursor: crosshair; }

  .good { --tint: var(--good); } .close { --tint: var(--near); } .relayed { --tint: var(--near); }
  .weak { --tint: var(--bad); } .none { --tint: var(--secondary-text-color); }
  .frame.whole-house { max-height: none; }
  .mark { position: absolute; width: 0; height: 0; padding: 0; border: 0; background: none; z-index: 1; }
  .mark { --size: clamp(26px, 6cqw, 50px); }
  .mark.home { --size: clamp(32px, 7.4cqw, 60px); }
  /* A blind stands in the wall: a window with its switch in the middle. */
  .mark.inwall { --size: clamp(24px, 4.4cqw, 34px); }
  .window .glass { fill: #cfeaf8; stroke: #fff; } .window .sill { stroke: rgb(255 255 255 / 75%); fill: none; }
  .window .leaf { fill: none; stroke: #546e7a; transition: transform .7s cubic-bezier(.3, 1.3, .5, 1), stroke .4s; } .window.sashes .leaf { stroke: #fff; }
  .window.open .leaf { stroke: #ff8f00; transform: rotate(38deg); } .window.open .leaf.right { transform: rotate(-38deg); }
  .window.tilted .leaf { stroke: #0288d1; transform: rotate(12deg); } .window.tilted .leaf.right { transform: rotate(-12deg); }
  .window.doorway .glass { fill: #d7ccc8; } .window.doorway .leaf { stroke: #6d4c41; } .window.doorway.open .leaf { stroke: #ff8f00; transform: rotate(70deg); }
  .window .sill.unknown { stroke: #78909c; }
  .window .swing { fill: none; stroke: #ff8f00; stroke-dasharray: 8 8; opacity: 0; transition: opacity .5s; } .window.doorway.open .swing { opacity: .8; }
  .mark.at-right .tag { left: auto; right: calc(var(--size) / -2); transform: none; } .mark.at-left .tag { left: calc(var(--size) / -2); transform: none; }
  .window .shutter { fill: #78909c; transition: transform .8s; } .window.moves .glass { stroke: var(--primary-color); }
  /* Small on a phone, but still easy to hit. */
  .mark::before { content: ""; position: absolute; width: 40px; height: 40px; left: -20px; top: -20px; }
  .mark .dot { position: absolute; left: calc(var(--size) / -2); top: calc(var(--size) / -2); width: var(--size); height: var(--size);
    display: grid; place-items: center; border-radius: 50%; background: var(--card-background-color); color: var(--primary-text-color);
    border: calc(var(--size) / 10) solid var(--tint); --mdc-icon-size: calc(var(--size) * .54); box-shadow: 0 2px 6px rgb(0 0 0 / 35%); }
  .mark.relayed .dot { border-style: dashed; }
  .mark.home .dot { border: 0; background: var(--primary-color); color: var(--text-primary-color, #fff); }
  .mark .repeat { position: absolute; left: calc(var(--size) * .2); top: calc(var(--size) * -.72); width: 20px; height: 20px; display: grid; place-items: center;
    border-radius: 50%; background: #212121; color: #fff; --mdc-icon-size: 14px; }
  /* What is on: a lamp glows and lights its room, a socket is filled with the colour of its LED. The ring stays the reception. */
  .mark .dot { transition: background-color .4s, color .4s; }
  .mark.lit .dot { background: color-mix(in srgb, #ffc107 calc(30% + 40% * var(--level, 1)), #fff8e1); color: #7a4b00;
    box-shadow: inset 0 0 0 2px var(--card-background-color), 0 0 calc(6px + 16px * var(--level, 1)) rgb(255 193 7 / 75%); }
  .mark.on .dot { background: var(--primary-color); color: var(--text-primary-color, #fff); box-shadow: inset 0 0 0 2px var(--card-background-color), 0 2px 6px rgb(0 0 0 / 35%); }
  .mark.on.red .dot { background: #e53935; color: #fff; } .mark.on.green .dot { background: #43a047; color: #fff; }
  .mark .drawn { position: absolute; left: 14%; top: 14%; width: 72%; height: 72%; } .mark.moving .dot ha-icon, .mark.ajar .dot ha-icon { visibility: hidden; }
  .mark.moving .dot { color: var(--primary-color); box-shadow: 0 0 14px color-mix(in srgb, var(--primary-color) 55%, transparent); }
  .drawn .pane { fill: none; stroke: currentColor; stroke-width: 1.6; } .drawn .travel { fill: currentColor; animation: travels .9s linear infinite; } .mark.upward .drawn .travel { animation-direction: reverse; }
  /* Open is orange, tilted light blue, closed keeps its look with a green tick; without a report there is no tick. */
  .mark.ajar .dot { background: #ff9800; color: #3e2723; box-shadow: inset 0 0 0 2px var(--card-background-color), 0 0 14px rgb(255 152 0 / 70%); }
  .mark.ajar.tilted .dot { background: #81d4fa; color: #01579b; box-shadow: inset 0 0 0 2px var(--card-background-color), 0 0 14px rgb(41 182 246 / 65%); }
  .mark .drawn.tick { left: auto; top: auto; right: -14%; bottom: -14%; width: 46%; height: 46%; display: grid; place-items: center; line-height: 0; border-radius: 50%; background: #2e7d32; color: #fff; box-shadow: 0 0 0 1.5px var(--card-background-color); }
  .mark .drawn.tick ha-icon { --mdc-icon-size: calc(var(--size) * .3); display: flex; width: calc(var(--size) * .3); height: calc(var(--size) * .3); visibility: visible; }
  .drawn.window { left: 24%; top: 20%; width: 52%; height: 60%; box-sizing: border-box; border: 2px solid currentColor; border-radius: 2px; perspective: 60px; }
  .drawn.window.entry { left: 30%; top: 14%; width: 40%; height: 72%; } .drawn.entry .wing { background: #8d6e63; } .drawn.entry .wing::after { content: ""; position: absolute; right: 12%; top: 46%; width: 2.5px; height: 2.5px; border-radius: 50%; background: #fff; }
  .drawn .wing { position: absolute; inset: -2px; box-sizing: border-box; border: 2px solid currentColor; border-radius: 2px; background: rgb(255 255 255 / 75%); transform-origin: left; transform: rotateY(-38deg); animation: swing 2.6s ease-in-out infinite alternate; }
  .mark.tilted .wing { transform-origin: bottom; transform: rotateX(-28deg); animation-name: tilt; }
  .mark.turned .dot { animation: turned .5s cubic-bezier(.3, 1.6, .5, 1); }
  .lamplight { opacity: 0; transition: opacity .6s; } .lamplight.shines { opacity: calc(.35 + .5 * var(--level, 1)); }
  .crowd.lit .count { background: color-mix(in srgb, #ffc107 38%, var(--card-background-color)); } .crowd.lit .ring { box-shadow: 0 0 18px rgb(255 193 7 / 80%); }
  /* An alarm comes before everything else on the plan. */
  .mark.alarm, .crowd.alarm { z-index: 5; }
  .mark.alarm .dot { background: #d32f2f; color: #fff; border-color: #fff; box-shadow: 0 0 0 3px #d32f2f, 0 0 26px 8px rgb(211 47 47 / 65%); }
  .crowd.alarm .ring { box-shadow: 0 0 0 5px #d32f2f, 0 0 30px 10px rgb(211 47 47 / 60%); } .crowd.alarm .count { background: #d32f2f; color: #fff; } .crowd.alarm small { color: #fff; }
  .wave { position: absolute; left: calc(var(--size) / -2); top: calc(var(--size) / -2); width: var(--size); height: var(--size); box-sizing: border-box; border: 3px solid #d32f2f; border-radius: 50%; pointer-events: none; animation: wave 2.1s ease-out infinite; }
  /* A press of a button and news at the gateway: one wave, then it is quiet again. */
  .ping { position: absolute; left: calc(var(--size) / -2); top: calc(var(--size) / -2); width: var(--size); height: var(--size); box-sizing: border-box; border: 3px solid var(--primary-color); border-radius: 50%; pointer-events: none; animation: wave .9s ease-out both; }
  .ping.told { border-width: 2px; border-color: color-mix(in srgb, var(--primary-color) 70%, transparent); animation-name: told; }
  @keyframes told { from { transform: scale(1); opacity: .8; } to { transform: scale(1.9); opacity: 0; } }
  .ping.heard { animation: heard .8s ease-in both; }
  @keyframes heard { from { transform: scale(2.1); opacity: 0; } 60% { opacity: .85; } to { transform: scale(1); opacity: 0; } }
  .mark.draws .dot { color: #f9a825; } .mark.draws .dot ha-icon { animation: draws 1.6s ease-in-out infinite; }
  @keyframes draws { 50% { transform: scale(1.18); filter: drop-shadow(0 0 5px #ffc107); } }
  /* The gateway at work: a ring turns around it, the other way round while it is written to. */
  .mark.busy .dot::before { content: ""; position: absolute; inset: calc(var(--size) * -.2); border-radius: 50%; --work: var(--primary-color); background: conic-gradient(transparent 12%, var(--work)); mask: radial-gradient(farthest-side, transparent calc(100% - 5px), #000 calc(100% - 4px)); animation: turns 1.5s linear infinite; }
  .mark.busy .dot ha-icon { animation: draws 1.4s ease-in-out infinite; }
  .mark.writing .dot { background: #ef6c00; } .mark.writing .dot::before { --work: #ef6c00; animation-direction: reverse; }
  .mark.learning .dot { background: #43a047; } .mark.learning .dot::before { --work: #43a047; animation-duration: 3s; }
  .mark.offline .dot { background: #757575; } .mark.offline .dot::before { background: none; mask: none; border: 3px dashed var(--bad); animation: none; } .mark.offline .dot ha-icon { animation: none; }
  @keyframes turns { to { transform: rotate(360deg); } }
  /* Somebody moves: calm waves, as the detector would send them. */
  .mark.senses .dot { background: var(--primary-color); color: var(--text-primary-color, #fff); box-shadow: inset 0 0 0 2px var(--card-background-color), 0 0 16px color-mix(in srgb, var(--primary-color) 60%, transparent); }
  .crowd.senses .wave, .mark.senses .wave { border-width: 2px; border-color: var(--primary-color); }
  .fumes { position: absolute; left: calc(var(--size) * -.7); bottom: calc(var(--size) * .3); width: calc(var(--size) * 1.4); height: calc(var(--size) * 1.7); overflow: visible; pointer-events: none; }
  .fumes circle { fill: #59616b; opacity: 0; filter: blur(2px); transform-box: fill-box; transform-origin: center; animation: fumes 3.6s ease-out infinite; }
  @keyframes wave { from { transform: scale(1); opacity: .9; } to { transform: scale(3); opacity: 0; } }
  @keyframes fumes { 0% { opacity: 0; transform: translateY(0) scale(.5); } 25% { opacity: .75; } 100% { opacity: 0; transform: translate(6px, -34px) scale(1.7); } }
  .facts .live.alarm.alarm { background: #d32f2f; color: #fff; }
  /* The turning light of an alarm system. */
  .beam { position: absolute; left: calc(var(--size) * -1.6); top: calc(var(--size) * -1.6); width: calc(var(--size) * 3.2); height: calc(var(--size) * 3.2); border-radius: 50%; pointer-events: none; animation: turns 1.8s linear infinite;
    background: conic-gradient(rgb(255 23 23 / 75%), transparent 16% 34%, rgb(255 23 23 / 75%) 50%, transparent 66% 84%, rgb(255 23 23 / 75%)); -webkit-mask: radial-gradient(circle, #000 30%, transparent 70%); mask: radial-gradient(circle, #000 30%, transparent 70%); }
  @media (prefers-reduced-motion: reduce) { .wave, .beam { display: none; } .fumes circle { animation: none; } }
  :host([calm]) .wave, :host([calm]) .beam { display: none; }
  @keyframes travels { to { transform: translateY(6px); } }
  @keyframes swing { from { transform: rotateY(-28deg); } to { transform: rotateY(-58deg); } }
  @keyframes tilt { from { transform: rotateX(-14deg); } to { transform: rotateX(-34deg); } }
  @keyframes turned { 40% { transform: scale(1.16); } }
  @media (prefers-reduced-motion: reduce) { .mark .dot, .lamplight { transition: none; } .drawn .travel, .drawn .wing, .mark.turned .dot, .mark.draws .dot ha-icon, .mark.measures.draws .measured, .mark.busy .dot ha-icon, .mark.busy .dot::before { animation: none; } .ping { display: none; } }
  :host([calm]) *, :host([calm]) *::before, :host([calm]) *::after { transition: none !important; animation: none !important; }
  :host([calm]) .links .run { display: none; }
  /* The heating: warm air rises above a radiator, and the thermostat of its room glows with it. */
  .mark .degrees { font-size: calc(var(--size) * .34); font-weight: 600; letter-spacing: -.03em; font-variant-numeric: tabular-nums; }
  .mark .measured { color: var(--primary-text-color); display: grid; place-items: center; font-size: calc(var(--size) * .24); line-height: 1.05; letter-spacing: -.03em; font-variant-numeric: tabular-nums; } .mark .measured b { font-size: 1.35em; }
  .mark.measures .dot ha-icon { display: none; } .mark.measures.draws .measured { animation: draws 1.6s ease-in-out infinite; }
  /* A blind: how far it is open as a number, and its slats as far down as they are. */
  .mark.blind .measured { font-size: calc(var(--size) * .27); line-height: .95; } .mark.blind.inwall { --size: clamp(32px, 6cqw, 42px); }
  /* Too small for a number in the whole house; there the slats tell it. */
  .house .mark.blind.inwall { --size: calc(var(--dot) * .8); } .house .mark.blind .measured { display: none; } .house .mark.blind .dot ha-icon { display: flex; }
  .mark.blind .dot { background-image: repeating-linear-gradient(color-mix(in srgb, var(--primary-color) 38%, transparent) 0 2px, color-mix(in srgb, var(--primary-color) 16%, transparent) 2px 4px); background-size: 100% var(--shut); background-repeat: no-repeat; }
  .mark.alarm .degrees { visibility: hidden; } .drawn.warns { display: grid; place-items: center; }
  .mark.calm .dot { color: var(--secondary-text-color); }
  .mark.warm .dot { color: var(--warm); }
  .mark .rising { position: absolute; left: calc(var(--size) * -.4); bottom: calc(var(--size) * .52); width: calc(var(--size) * .8); height: calc(var(--size) * .62); overflow: visible; pointer-events: none; }
  .mark .rising path { fill: none; stroke: var(--warm); stroke-width: 2.6; stroke-linecap: round; opacity: .9; animation: rising 2.4s ease-in-out infinite; animation-delay: calc(var(--since, 0ms) + var(--late, 0ms)); }
  .mark.warm .dot::after { content: ""; position: absolute; inset: calc(var(--size) / -10); border-radius: 50%; box-shadow: 0 0 calc(var(--size) * .4) calc(var(--size) * .12) color-mix(in srgb, var(--warm) 60%, transparent); animation: warmth 2.4s ease-in-out infinite; animation-delay: var(--since, 0ms); pointer-events: none; }
  @keyframes rising { 0% { opacity: 0; transform: translateY(7px); } 45% { opacity: .95; } 100% { opacity: 0; transform: translateY(-7px); } }
  @keyframes warmth { 0%, 100% { opacity: .35; } 50% { opacity: 1; } }
  .crowd .flame { position: absolute; left: calc(var(--size) * .2); top: calc(var(--size) * -.55); width: 24px; height: 24px; display: grid; place-items: center; border-radius: 50%; background: var(--warm); color: #fff; --mdc-icon-size: 16px; }
  .facts .live { justify-self: start; padding: 2px 12px; border-radius: 12px; font-size: 14px; font-weight: 500; background: var(--soft); } .facts .live[hidden] { display: none; }
  .facts .live.active { background: color-mix(in srgb, #ffc107 30%, transparent); }
  .facts .state.warm ha-icon { color: var(--warm); }
  @media (prefers-reduced-motion: reduce) { .mark .rising path, .mark.warm .dot::after { animation: none; } }
  .mark .tag { position: absolute; top: calc(var(--size) / 2 + 2px); left: 0; width: max-content; transform: translateX(-50%); display: grid; justify-items: center;
    padding: 1px 7px; border-radius: 9px; background: rgb(33 33 33 / 86%); color: #fff; font-size: 12px; line-height: 1.35;
    white-space: nowrap; font-variant-numeric: tabular-nums; }
  .mark.above .tag { top: auto; bottom: calc(var(--size) / 2 + 2px); }
  .mark .tag .name { max-width: var(--space, 120px); overflow: hidden; text-overflow: ellipsis; }
  .mark:hover, .mark:focus-visible { z-index: 3; }
  .mark:focus-visible { outline: none; }
  .mark:focus-visible .dot { outline: 3px solid var(--primary-color); outline-offset: 2px; }
  .mark[aria-pressed=true] { z-index: 3; }
  .mark.mark[aria-pressed=true] .dot { box-shadow: 0 0 0 4px var(--primary-color); }
  .editing .mark { touch-action: none; cursor: grab; }
  .work:not(.editing) .mark { cursor: pointer; }

  /* A full room: how many devices, and on the ring how well they are heard. */
  .crowd { position: absolute; width: 0; height: 0; padding: 0; border: 0; background: none; z-index: 1; cursor: pointer; --size: clamp(46px, 10.5cqw, 88px); }
  .crowd .ring { position: absolute; left: calc(var(--size) / -2); top: calc(var(--size) / -2); width: var(--size); height: var(--size); display: grid;
    place-items: center; border-radius: 50%; box-shadow: 0 3px 10px rgb(0 0 0 / 28%); transition: transform .18s; }
  .crowd .count { display: grid; place-content: center; justify-items: center; width: calc(var(--size) * .87); height: calc(var(--size) * .87); border-radius: 50%;
    background: var(--card-background-color); color: var(--primary-text-color); font-size: calc(var(--size) * .34); font-weight: 600; line-height: 1; }
  .crowd small { font-size: calc(var(--size) * .15); font-weight: 400; color: var(--secondary-text-color); margin-top: 2px; }
  .crowd:hover .ring { transform: scale(1.06); }
  .crowd:focus-visible { outline: none; } .crowd:focus-visible .ring { outline: 3px solid var(--primary-color); outline-offset: 3px; }
  .sheet.whole { cursor: zoom-in; }
  .crumb { display: flex; align-items: center; gap: 12px; min-width: 0; }
  .crumb h2 { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .crumb .muted { flex: none; }
  .crumb .btn { flex: none; white-space: nowrap; }
  .open .mark { --size: clamp(34px, 7cqw, 58px); }
  .open .mark .tag .name { max-width: min(var(--space, 170px), clamp(76px, 20cqw, 170px)); white-space: normal; text-align: center; display: -webkit-box;
    -webkit-box-orient: vertical; -webkit-line-clamp: 2; overflow-wrap: anywhere; }
  .open.tight .mark .tag { padding: 1px 4px; font-size: 11px; } .open.tight .mark .tag .name { max-width: var(--space, 120px); -webkit-line-clamp: 3; }

  /* Direct links: solid and running where there is one, dashed where one is only planned. */
  .links { --link: #0b9bd6; --plan: #ef8300; z-index: 1; }
  .links path { fill: none; stroke-linecap: round; vector-effect: non-scaling-stroke; }
  .links .halo { stroke: var(--card-background-color); stroke-width: 9; opacity: .85; }
  .links .base { stroke: var(--link); stroke-width: 4; }
  .links .run { stroke: #fff; stroke-width: 7; stroke-dasharray: .1 52; filter: drop-shadow(0 0 3px var(--link)); animation: run 1s linear infinite; }
  .links .plan { stroke: var(--plan); stroke-width: 4; stroke-dasharray: 9 10; }
  .links .gone { stroke: var(--bad); stroke-width: 4; stroke-dasharray: 2 9; }
  @keyframes run { to { stroke-dashoffset: -52.1; } }
  .linking .mark, .linking .crowd { transition: opacity .25s; }
  .linking .mark.off { opacity: .25; } .linking:not(.picking) .crowd .ring { filter: grayscale(1) opacity(.55); }
  .linking:not(.picking) .crowd .count { color: var(--secondary-text-color); }
  .linking .glow { opacity: .35; }
  .door { position: absolute; z-index: 4; transform: translate(-50%, 0); box-sizing: border-box; display: flex; align-items: center; gap: 6px; min-height: 36px; padding: 0 12px; border: 2px solid #0b9bd6;
    border-radius: 20px; background: var(--card-background-color); color: var(--primary-text-color); font-size: 14px; font-weight: 500; cursor: pointer; box-shadow: 0 2px 10px rgb(0 0 0 / 18%); --mdc-icon-size: 18px; }
  .door.below { transform: translate(-50%, -100%); } .door ha-icon { flex: none; } .door span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .mark.mark.source .dot { box-shadow: 0 0 0 5px #0b9bd6, 0 0 22px 6px rgb(11 155 214 / 55%); }
  .mark.mark.linked .dot { box-shadow: 0 0 0 4px #0b9bd6; }
  .mark.mark.new .dot { box-shadow: 0 0 0 4px #ef8300, 0 0 18px 4px rgb(239 131 0 / 45%); }
  .mark.mark.gone .dot { box-shadow: 0 0 0 4px var(--bad); }
  .picking .mark.source { touch-action: none; cursor: grab !important; }
  .linkcard { display: grid; grid-template-columns: minmax(0, 1fr); gap: 14px; align-content: start; }
  .linkcard > .spread { flex-wrap: nowrap; align-items: flex-start; } .linkcard > .spread h2 { min-width: 0; overflow-wrap: anywhere; } .linkcard > .spread button { flex: none; }
  .linkcard ul { padding: 0; list-style: none; display: grid; gap: 8px; }
  .linkcard li { display: flex; align-items: center; gap: 10px; min-width: 0; --mdc-icon-size: 20px; }
  .linkcard li > span { flex: 1; min-width: 0; overflow-wrap: anywhere; }
  .linkcard li button { min-height: 40px; width: 40px; }
  .linkcard i { flex: none; width: 26px; border-top: 4px solid #0b9bd6; border-radius: 2px; }
  .linkcard i.new { border-top: 4px dashed #ef8300; border-radius: 0; } .linkcard i.gone { border-top: 4px dotted var(--bad); border-radius: 0; }
  .linkcard .chip { font-size: 15px; }
  .setting { display: grid; gap: 4px; } .setting input { width: 100%; box-sizing: border-box; } .setting input[aria-invalid=true] { border-color: var(--bad); }
  .linkcard .warn { display: flex; gap: 8px; align-items: flex-start; padding: 10px 12px; border-radius: 12px; background: color-mix(in srgb, var(--near) 16%, transparent); }
  .linkcard .warn ha-icon { flex: none; color: var(--near); }
  .linkcard .good { display: flex; gap: 8px; align-items: center; font-weight: 500; } .linkcard .good ha-icon { color: var(--good); }
  @media (prefers-reduced-motion: reduce) { .crowd .ring, .linking .mark, .linking .crowd { transition: none; } .links .run { display: none; }
    .run, .btn, .chip { transition: none; } .run:active, .btn:active, .chip:active { transform: none; } .garden .waves { animation: none; } }

  .legend { display: flex; flex-wrap: wrap; gap: 8px 18px; font-size: 14px; --mdc-icon-size: 20px; }
  .legend span { display: inline-flex; align-items: center; gap: 6px; }
  .legend ha-icon { color: var(--tint, inherit); }
  .prompt { position: sticky; top: calc(var(--header-height, 56px) + 52px); z-index: 1; display: flex; flex-wrap: wrap; gap: 8px 12px;
    align-items: center; padding: 10px 14px; border-radius: 14px; border: 1px solid var(--primary-color);
    background: var(--card-background-color); }
  .prompt p { flex: 1 1 180px; font-weight: 500; }
  .facts { display: grid; gap: 6px; }
  .facts .state { display: inline-flex; align-items: center; gap: 6px; font-weight: 500; --mdc-icon-size: 20px; }
  .facts .state ha-icon { color: var(--tint); }
  .facts .good, .facts .warn { display: flex; gap: 8px; align-items: flex-start; --mdc-icon-size: 20px; } .facts .good ha-icon { color: var(--good); } .facts .warn ha-icon { color: var(--near); }
  .facts > .btn, .facts > .row { justify-self: start; margin-top: 4px; }
  .house { position: relative; width: 100%; overflow: hidden; background: linear-gradient(color-mix(in srgb, var(--primary-color) 7%, transparent), transparent 60%); }
  .storeys, .house .links { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; }
  .house .links { pointer-events: none; z-index: 2; }
  .storeys .plate path, .storeys .plate rect { fill: #59626d; stroke: #59626d; stroke-width: 26; stroke-linejoin: round; }
  .storeys .plain rect { fill: var(--card-background-color); }
  .storeys .column { stroke: var(--secondary-text-color); stroke-width: 1; stroke-dasharray: 3 5; opacity: .55; }
  .storeys .room-name { font-size: 12px; font-weight: 500; text-anchor: middle; fill: var(--primary-text-color); paint-order: stroke; stroke: color-mix(in srgb, var(--card-background-color) 70%, transparent); stroke-width: 3px; }
  .house .mark, .house .crowd { --size: var(--dot); z-index: 3; }
  .house .crowd { --size: calc(var(--dot) * 1.25); } .house .crowd small { display: none; } .house .crowd .count { font-size: calc(var(--size) * .4); }
  .house .mark::before { width: 34px; height: 34px; left: -17px; top: -17px; }
  .house .mark.inwall { --size: calc(var(--dot) * .8); }
  .house .mark .tag { font-size: 11px; }
  .storey-name { position: absolute; z-index: 3; display: flex; align-items: center; gap: 6px; min-height: 28px; padding: 0 4px; border: 0; background: none; color: var(--primary-text-color);
    font-size: 15px; font-weight: 600; cursor: pointer; --mdc-icon-size: 18px; }
  .storey-name:hover { text-decoration: underline; }
  .settings { display: grid; grid-template-columns: minmax(0, 1fr); }
  .settings > div { display: grid; grid-template-columns: minmax(0, 1fr); gap: 6px; padding: 10px 0; border-top: 1px solid var(--divider-color); }
  .settings .head { font-weight: 500; } .settings .tight { display: grid; gap: 2px; }
  .settings select, .settings input { width: 100%; min-width: 0; box-sizing: border-box; }
  .settings [hidden] { display: none; }
  .side { display: grid; gap: 16px; grid-template-columns: minmax(0, 1fr); }
  .side .card, .stage > .card { display: grid; gap: 12px; grid-template-columns: minmax(0, 1fr); }
  .side input { width: 100%; }
  .more summary { cursor: pointer; min-height: 32px; font-weight: 500; } .more .choices { padding-top: 6px; }
  .opening { position: absolute; z-index: 2; box-sizing: content-box; padding: 7px; border: 2px solid transparent; border-radius: 8px; background: none; transform: translate(-50%, -50%); cursor: grab; touch-action: none; }
  .opening:hover, .opening:focus-visible { border-color: var(--primary-color); } .opening[aria-pressed=true] { border-color: var(--primary-color); background: color-mix(in srgb, var(--primary-color) 22%, transparent); }
  @media (pointer: coarse) { .opening { padding: 16px; } }
  .openings h3 { margin: 0 0 4px; font-size: 1em; }
  .sign { position: absolute; z-index: 1; width: 26px; height: 26px; margin: -13px; padding: 0; display: grid; place-items: center; border: 1.5px dashed var(--secondary-text-color); border-radius: 50%;
    background: color-mix(in srgb, var(--card-background-color) 82%, transparent); color: var(--secondary-text-color); --mdc-icon-size: 15px; }
  .sign:hover, .sign[aria-pressed=true] { z-index: 3; border: 2px solid var(--primary-color); color: var(--primary-color); background: var(--card-background-color); }
  .counts { list-style: none; padding: 0; display: grid; gap: 4px; --mdc-icon-size: 18px; } .counts li { display: flex; gap: 8px; align-items: center; } .counts ha-icon { color: var(--secondary-text-color); }
  .pages { display: grid; gap: 12px; width: 100%; grid-template-columns: repeat(auto-fill, minmax(120px, 1fr)); }
  .page { display: grid; gap: 6px; justify-items: center; align-content: end; padding: 8px; border: 2px solid var(--divider-color); border-radius: 12px; background: var(--card-background-color); }
  .page canvas { max-width: 100%; height: auto; background: #fff; } .page[aria-pressed=true] { border-color: var(--primary-color); background: var(--soft); font-weight: 500; }
  .waiting { display: grid; gap: 6px; max-height: 60vh; overflow-y: auto; padding: 3px; }
  .waiting h3 { padding-top: 8px; }
  .waiting button { display: flex; align-items: center; gap: 10px; width: 100%; min-height: 44px; padding: 6px 12px; text-align: left;
    border: 1px solid transparent; border-radius: 12px; background: var(--soft); overflow-wrap: anywhere; --mdc-icon-size: 20px; }
  .carried { position: fixed; z-index: 9; width: 40px; height: 40px; margin: -20px; display: grid; place-items: center; border-radius: 50%; pointer-events: none;
    background: var(--card-background-color); color: var(--primary-color); box-shadow: 0 0 0 2px var(--primary-color), 0 4px 14px rgb(0 0 0 / 40%); }
  .waiting button ha-icon { flex: none; color: var(--primary-color); }
  .waiting button[aria-pressed=true] { border-color: var(--primary-color); font-weight: 500; }
  @media (max-width: 600px) {
    .views.main { width: 100%; } .views.main a { flex: 1 1 auto; padding: 0 8px; }
    .intro { display: none; }
    .tools { flex-wrap: nowrap; } .tools .views button { padding: 0 11px; } .tools > button { padding: 0 14px; }
    /* One line however many floors there are. */
    .crumb { gap: 8px; } .crumb .btn { padding: 0 12px; } .crumb h2 { font-size: 18px; }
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
const boxArea = (box) => (box[2] - box[0]) * (box[3] - box[1]);
/** The size of the drawing on a sheet of this shape; the shorter side is 1000. */
const sizeOf = (ratio) => [1000 * Math.max(1, ratio), 1000 * Math.max(1, 1 / ratio)];
const share = (value) => Math.min(1, Math.max(0, value));

// -- the shape of a room ------------------------------------------------------------
// A room is a box. Any other shape has corners as well, clockwise; a third number makes one round:
// how far from the corner the curve begins, as a share of the height of the sheet.

const cornersOf = ({ box: [left, top, right, bottom], corners }) => corners || [[left, top], [right, top], [right, bottom], [left, bottom]];
const wallsOf = (corners) => corners.map((corner, at) => [corner, corners[(at + 1) % corners.length]]);
const together = ([x, y], [u, v]) => Math.abs(x - u) < 0.0005 && Math.abs(y - v) < 0.0005;
const around = (corners) => [Math.min, Math.max].flatMap((pick) => [0, 1].map((axis) => pick(...corners.map((corner) => corner[axis]))));
/** Whether a wall runs along x (1) or y (0), or null for a slanted one. */
const alongOf = ([a, b]) => (Math.abs(a[1] - b[1]) < 0.0005 ? 1 : Math.abs(a[0] - b[0]) < 0.0005 ? 0 : null);
const area = (room) => (room.corners ? Math.abs(wallsOf(room.corners).reduce((sum, [a, b]) => sum + a[0] * b[1] - b[0] * a[1], 0)) / 2 : boxArea(room.box));

/** A room with other corners; a plain rectangle needs none. */
function shaped(room, corners) {
  const tidy = corners.map(([x, y, round]) => [x, y, ...(round ? [Math.min(1, round)] : [])].map((value) => Math.round(value * 10000) / 10000));
  const box = around(tidy);
  const plain = tidy.length === 4 && !tidy.some((corner) => corner[2])
    && cornersOf({ box }).every((corner) => tidy.some((other) => together(corner, other)));
  return { name: room.name, box, ...(plain ? {} : { corners: tidy }) };
}

/** Whether a place is in a room. */
function inside(room, [x, y]) {
  const { box } = room;
  if (x < box[0] || x > box[2] || y < box[1] || y > box[3]) return false;
  if (!room.corners) return true;
  return wallsOf(room.corners).reduce((within, [a, b]) => (
    (a[1] > y) !== (b[1] > y) && x < a[0] + (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) ? !within : within), false);
}

/** Whether no wall crosses another one. */
function possible(corners) {
  const walls = wallsOf(corners).filter(([a, b]) => !together(a, b));
  const side = (a, b, c) => Math.sign(Math.round(((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])) * 1e7));
  const crossing = ([a, b], [c, d]) => side(a, b, c) * side(a, b, d) < 0 && side(c, d, a) * side(c, d, b) < 0;
  const box = around(corners);
  return corners.every((corner) => corner[0] >= 0 && corner[0] <= 1 && corner[1] >= 0 && corner[1] <= 1)
    && box[2] - box[0] >= ROOM_SIDE - 1e-6 && box[3] - box[1] >= ROOM_SIDE - 1e-6
    && wallsOf(corners).reduce((sum, [a, b]) => sum + a[0] * b[1] - b[0] * a[1], 0) / 2 >= ROOM_SIDE ** 2 / 2
    && !walls.some((one, at) => walls.slice(at + 1).some((other) => crossing(one, other)));
}

/** The lines of a grid through all corners of some shapes, and which of its cells are inside. */
function gridOf(rooms, extra = []) {
  const lines = [0, 1].map((axis) => rooms.flatMap(cornersOf).map((corner) => corner[axis]).concat(extra.map((point) => point[axis]))
    .sort((a, b) => a - b).filter((line, at, all) => !at || line - all[at - 1] > 0.0005));
  const [across, down] = lines.map((all) => all.length - 1);
  const middle = (axis, at) => (lines[axis][at] + lines[axis][at + 1]) / 2;
  return { lines, across, down, cells: mask(across, down, (x, y) => rooms.some((room) => inside(room, [middle(0, x), middle(1, y)]))) };
}

/** Two rooms as one shape, also where a thin gap is left between them; null if they do not touch. */
function joinedOf(room, other) {
  const round = new Map([room, other].flatMap((one) => cornersOf(one)).filter((corner) => corner[2]).map(([x, y, value]) => [`${x.toFixed(3)} ${y.toFixed(3)}`, value]));
  const plain = (one) => ({ ...one, corners: cornersOf(one).map(([x, y]) => [x, y]) });
  const [first, second] = [plain(room), plain(other)];
  const near = { ...second, corners: second.corners.map((corner) => corner.map((value, axis) => {
    const [line] = first.corners.map((one) => one[axis]).sort((a, b) => Math.abs(a - value) - Math.abs(b - value));
    return Math.abs(line - value) <= JOIN_GAP ? line : value;
  })) };
  const corners = united([first, second]) || (possible(near.corners) && united([first, near]));
  return corners ? corners.map(([x, y]) => {
    const value = round.get(`${x.toFixed(3)} ${y.toFixed(3)}`);
    return value ? [x, y, value] : [x, y];
  }) : null;
}

/** One shape for several right-angled ones that touch, or null. */
function united(rooms) {
  if (rooms.some((room) => room.corners?.some((corner) => corner[2]) || wallsOf(cornersOf(room)).some((wall) => alongOf(wall) === null))) return null;
  const { lines, across, down, cells } = gridOf(rooms);
  const full = (x, y) => x >= 0 && y >= 0 && x < across && y < down && cells[y * across + x];
  // Every edge between inside and outside, with the inside on its right.
  const edges = new Map();
  const add = (from, to) => edges.set(String(from), [...(edges.get(String(from)) || []), to]);
  for (let y = 0; y < down; y += 1) {
    for (let x = 0; x < across; x += 1) {
      if (!full(x, y)) continue;
      if (!full(x, y - 1)) add([x, y], [x + 1, y]);
      if (!full(x + 1, y)) add([x + 1, y], [x + 1, y + 1]);
      if (!full(x, y + 1)) add([x + 1, y + 1], [x, y + 1]);
      if (!full(x - 1, y)) add([x, y + 1], [x, y]);
    }
  }
  // Two ways out of a point: the parts only touch at a corner. Edges left over: a second part, or a hole.
  if ([...edges.values()].some((ways) => ways.length > 1)) return null;
  const first = [...edges.keys()][0].split(",").map(Number);
  const way = [];
  for (let at = first; edges.has(String(at));) {
    way.push(at);
    const [next] = edges.get(String(at));
    edges.delete(String(at));
    at = next;
  }
  if (edges.size) return null;
  const corners = way.filter(([x, y], at) => {
    const [before, after] = [way.at(at - 1), way[(at + 1) % way.length]];
    return !((before[0] === x && after[0] === x) || (before[1] === y && after[1] === y));
  }).map(([x, y]) => [lines[0][x], lines[1][y]]);
  return corners.length <= MOST_CORNERS ? corners : null;
}

/** The largest box in a room, for its name and its number. */
const roomiest = new WeakMap();
function roomyBox(room) {
  if (!room.corners) return room.box;
  if (!roomiest.has(room)) {
    const { box } = room;
    const raster = Array.from({ length: 11 }, (_, at) => [0, 1].map((axis) => box[axis] + (box[axis + 2] - box[axis]) * at / 10));
    const { lines, across, down, cells } = gridOf([room], raster);
    // Slanted walls: a cell counts when all of it is inside.
    const good = mask(across, down, (x, y) => cells[y * across + x] && [[x, y], [x + 1, y], [x, y + 1], [x + 1, y + 1]].every(([u, v]) => {
      const middle = [(lines[0][x] + lines[0][x + 1]) / 2, (lines[1][y] + lines[1][y + 1]) / 2];
      return inside(room, [lines[0][u] + (middle[0] - lines[0][u]) * 0.02, lines[1][v] + (middle[1] - lines[1][v]) * 0.02]);
    }));
    let best = [0, box];
    for (let top = 0; top < down; top += 1) {
      const open = new Uint8Array(across).fill(1);
      for (let bottom = top; bottom < down; bottom += 1) {
        let from = 0;
        for (let x = 0; x <= across; x += 1) {
          if (x < across && !good[bottom * across + x]) open[x] = 0;
          if (x < across && open[x]) continue;
          const one = [lines[0][from], lines[1][top], lines[0][x], lines[1][bottom + 1]];
          if (x > from && boxArea(one) > best[0]) best = [boxArea(one), one];
          from = x + 1;
        }
      }
    }
    roomiest.set(room, best[1]);
  }
  return roomiest.get(room);
}

/** The boxes that a right-angled room is made of, the largest first; a slanted one is only its largest. */
function boxesOf(room) {
  if (!room.corners) return [room.box];
  const boxes = [];
  const { lines, across, down, cells } = gridOf([room]);
  if (room.corners.length > 4 && !wallsOf(room.corners).some((wall) => alongOf(wall) === null)) {
    for (;;) {
      let best = [0, null];
      for (let top = 0; top < down; top += 1) for (let left = 0; left < across; left += 1) {
        let right = across;
        for (let bottom = top; bottom < down && cells[bottom * across + left]; bottom += 1) {
          let x = left;
          while (x < right && cells[bottom * across + x]) x += 1;
          right = x;
          const one = [lines[0][left], lines[1][top], lines[0][right], lines[1][bottom + 1]];
          if (boxArea(one) > best[0]) best = [boxArea(one), one, left, top, right, bottom + 1];
        }
      }
      if (!best[1]) return boxes;
      for (let y = best[3]; y < best[5]; y += 1) cells.fill(0, y * across + best[2], y * across + best[4]);
      boxes.push(best[1]);
    }
  }
  return [roomyBox(room)];
}

/** What lies on one side of a line through a shape. */
function clipped(corners, axis, line, before) {
  const keeps = (corner) => (before ? corner[axis] <= line : corner[axis] >= line);
  return wallsOf(corners).flatMap(([a, b]) => {
    const kept = keeps(a) ? [a] : [];
    if (keeps(a) === keeps(b)) return kept;
    const part = (line - a[axis]) / (b[axis] - a[axis]);
    const cross = [a[0] + (b[0] - a[0]) * part, a[1] + (b[1] - a[1]) * part];
    return [...kept, ...(together(a, cross) && kept.length ? [] : [cross])];
  }).filter((corner, at, all) => !together(corner, all.at(at - 1)));
}

/** Where a round corner begins and ends, or null for a pointed one. Points are in the units of the drawing. */
function curve(points, at, height) {
  const [before, [x, y, round], after] = [points.at(at - 1), points[at], points[(at + 1) % points.length]];
  const ways = [before, after].map(([u, v]) => [u - x, v - y]);
  const long = ways.map((way) => Math.hypot(...way));
  if (!round || Math.min(...long) < 1) return null;
  // Two curves share the wall between them.
  const reach = Math.min(round * height, long[0] / (before[2] ? 2 : 1), long[1] / (after[2] ? 2 : 1));
  const [[a, b], [c, d]] = ways.map((way, one) => way.map((value) => value / long[one]));
  const angle = Math.acos(Math.max(-1, Math.min(1, a * c + b * d)));
  if (angle > 3.1 || angle < 0.05) return null;
  return { from: [x + a * reach, y + b * reach], to: [x + c * reach, y + d * reach], radius: reach * Math.tan(angle / 2), sweep: a * d - b * c < 0 ? 1 : 0 };
}

/** Where the arc of a corner lies, in heights of the plan: its direction, the wall there is and how much of it a rounding takes. */
function bowOf(corners, at, ratio) {
  const [x, y] = corners[at];
  const count = corners.length;
  const beside = [count - 1, 1].map((step) => corners[(at + step) % count]);
  const ways = beside.map(([u, v]) => [(u - x) * ratio, v - y]);
  const long = ways.map((way) => Math.hypot(...way));
  if (Math.min(...long) < 1e-4) return null;
  const [a, b] = ways.map((way, one) => way.map((value) => value / long[one]));
  const middle = [a[0] + b[0], a[1] + b[1]];
  const size = Math.hypot(...middle);
  // Nearly straight or nearly folded: there is no corner to speak of.
  if (size < 0.3 || size > 1.97) return null;
  return { way: middle.map((value) => value / size), lean: size / 2, short: Math.min(...long), most: Math.min(...long.map((value, one) => value / (beside[one][2] ? 2 : 1))) };
}

/** A round room is made out as stairs on all four sides; a circle of about the same size takes their place. */
function circled(room, ratio) {
  const [left, top, right, bottom] = room.box;
  const [wide, high] = [(right - left) * ratio, bottom - top];
  const full = area(room) / boxArea(room.box);
  const cut = (x, y) => !cornersOf(room).some((corner) => together(corner, [x, y]));
  if (cornersOf(room).length < 16 || wide / high < 0.85 || wide / high > 1.18 || full < 0.72 || full > 0.93
    || ![[left, top], [right, top], [right, bottom], [left, bottom]].every(([x, y]) => cut(x, y))) return room;
  const [x, y] = [(left + right) / 2, (top + bottom) / 2];
  // The stairs stay inside of the wall.
  const reach = Math.min(1.05 * Math.sqrt(full * wide * high / Math.PI), x * ratio, (1 - x) * ratio, y, 1 - y);
  const far = reach / ratio;
  return shaped(room, [[x - far, y - reach], [x + far, y - reach], [x + far, y + reach], [x - far, y + reach]].map((corner) => [...corner, reach]));
}

/** Whether a corner points into the room; the corners run clockwise. */
function dented(corners, at) {
  const [[a, b], [c, d], [e, f]] = [corners.at(at - 1), corners[at], corners[(at + 1) % corners.length]];
  return (c - a) * (f - d) - (d - b) * (e - c) < -1e-7;
}

/** A corner with a piece cut out, a third of both walls, or null where there is no space for it. */
function cutCorner(corners, at) {
  const [before, [x, y], after] = [corners.at(at - 1), corners[at], corners[(at + 1) % corners.length]];
  const [a, b] = [before, after].map(([u, v]) => [(u - x) * 0.4, (v - y) * 0.4]);
  const next = [...corners.slice(0, at), [x + a[0], y + a[1]], [x + a[0] + b[0], y + a[1] + b[1]], [x + b[0], y + b[1]], ...corners.slice(at + 1)];
  return next.length <= MOST_CORNERS && !dented(corners, at) && !together(before, corners[at]) && !together(after, corners[at]) && possible(next) ? next : null;
}

/** A wall with a piece pushed into the room in its middle. */
function cutWall(corners, at, ratio) {
  const [a, b] = wallsOf(corners)[at];
  const [across, down] = [(b[0] - a[0]) * ratio, b[1] - a[1]];
  const long = Math.hypot(across, down);
  if (long < 1e-4) return null;
  const box = around(corners);
  const deep = 0.25 * Math.min((box[2] - box[0]) * ratio, box[3] - box[1]);
  const into = [-down / long * deep / ratio, across / long * deep];
  const on = (part) => [a[0] + (b[0] - a[0]) * part, a[1] + (b[1] - a[1]) * part];
  const [from, to] = [on(1 / 3), on(2 / 3)];
  const next = [...corners.slice(0, at + 1), from, [from[0] + into[0], from[1] + into[1]], [to[0] + into[0], to[1] + into[1]], to, ...corners.slice(at + 1)];
  return next.length <= MOST_CORNERS && possible(next) ? next : null;
}

/** The widest place in a shape without straight walls, for its name: from, to and how far down. */
function widest(room) {
  const [, top, , bottom] = room.box;
  let best = [0, 0, top];
  for (let step = 1; step < 12; step += 1) {
    const y = top + (bottom - top) * step / 12;
    const lines = wallsOf(room.corners).filter(([a, b]) => (a[1] > y) !== (b[1] > y))
      .map(([a, b]) => a[0] + (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1])).sort((a, b) => a - b);
    for (let at = 0; at + 1 < lines.length; at += 2) if (lines[at + 1] - lines[at] > best[1] - best[0]) best = [lines[at], lines[at + 1], y];
  }
  return best;
}

/** The outline of a room for a drawing of this size. */
function outline(room, width, height) {
  const points = cornersOf(room).map(([x, y, round]) => [x * width, y * height, round]);
  const text = (point) => point.map((value) => value.toFixed(1)).join(" ");
  return `M${points.map((point, at) => {
    const bend = curve(points, at, height);
    return bend ? `${text(bend.from)}A${bend.radius.toFixed(1)} ${bend.radius.toFixed(1)} 0 0 ${bend.sweep} ${text(bend.to)}` : text(point.slice(0, 2));
  }).join("L")}Z`;
}

/** Only the shape of a room takes taps, not its whole box. */
function clip({ box, corners }) {
  return corners ? `polygon(${corners.map((corner) => [0, 1].map((axis) =>
    `${((corner[axis] - box[axis]) / (box[axis + 2] - box[axis]) * 100).toFixed(2)}%`).join(" ")).join(", ")})` : "";
}

/** Pieces of wall that two parts of a room have in common, as lines from and to. */
function common(one, other, width, height) {
  const lines = (room) => wallsOf(cornersOf(room)).map((wall) => wall.map(([x, y]) => [x * width, y * height])).filter(([a, b]) => Math.hypot(b[0] - a[0], b[1] - a[1]) > 1);
  return lines(one).flatMap(([a, b]) => {
    const long = Math.hypot(b[0] - a[0], b[1] - a[1]);
    const way = [(b[0] - a[0]) / long, (b[1] - a[1]) / long];
    const seen = ([x, y]) => [(x - a[0]) * way[0] + (y - a[1]) * way[1], (x - a[0]) * way[1] - (y - a[1]) * way[0]];
    return lines(other).map((wall) => wall.map(seen)).filter((ends) => ends.every(([, off]) => Math.abs(off) < 3))
      .map((ends) => [Math.max(0, Math.min(ends[0][0], ends[1][0])), Math.min(long, Math.max(ends[0][0], ends[1][0]))])
      .filter(([from, to]) => to - from > 1).map((ends) => ends.map((at) => [a[0] + way[0] * at, a[1] + way[1] * at]));
  });
}

/** Turn any picture into a JPEG that fits into one message, without what a photo tells about its place. */
async function shrink(file) {
  const drawn = file instanceof HTMLCanvasElement;
  const url = drawn ? "" : URL.createObjectURL(file);
  try {
    const picture = drawn ? file : new Image();
    if (!drawn) {
      picture.src = url;
      try {
        await picture.decode();
      } catch (err) {
        window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
        throw { code: "no_image" };
      }
    }
    const [naturalWidth, naturalHeight] = drawn ? [file.width, file.height] : [picture.naturalWidth, picture.naturalHeight];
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
    if (url) URL.revokeObjectURL(url);
  }
}

/** Open a PDF in the browser; nothing of it leaves the page. */
async function openPdf(file) {
  if (file.size > PDF_BYTES) throw { code: "too_large" };
  const reader = await import(partOfPage("opus-pdf.js"));
  reader.GlobalWorkerOptions.workerSrc = partOfPage("opus-pdf-worker.js");
  return reader.getDocument({ data: new Uint8Array(await file.arrayBuffer()), wasmUrl: new URL(".", import.meta.url).href, isEvalSupported: false, enableXfa: false, stopAtErrors: false }).promise;
}

/** One page of a PDF as a picture. */
async function pageOf(pdf, number, side) {
  const page = await pdf.getPage(number);
  const size = page.getViewport({ scale: 1 });
  const viewport = page.getViewport({ scale: side / Math.max(size.width, size.height) });
  const canvas = el("canvas", { width: Math.max(1, Math.round(viewport.width)), height: Math.max(1, Math.round(viewport.height)) });
  await page.render({ canvas, viewport, background: "#fff" }).promise;
  page.cleanup();
  return canvas;
}

// -- finding the walls of a room, in the browser only ---------------------------

/** Sum and number of the values in a square around a place, quickly for any size. */
function squares(values, width, height) {
  const row = width + 1;
  const sums = sumsOf(values, width, height);
  return (x, y, reach) => {
    const [left, right] = [Math.max(0, x - reach), Math.min(width, x + reach + 1)];
    const [top, bottom] = [Math.max(0, y - reach) * row, Math.min(height, y + reach + 1) * row];
    return [sums[bottom + right] - sums[top + right] - sums[bottom + left] + sums[top + left], (right - left) * (bottom - top) / row];
  };
}

/** Sums of everything above and to the left, with an empty row and column before. */
function sumsOf(values, width, height) {
  const row = width + 1;
  const sums = new Float64Array(row * (height + 1));
  for (let y = 0; y < height; y += 1) {
    let sum = 0;
    for (let x = 0; x < width; x += 1) {
      sum += values[y * width + x];
      sums[(y + 1) * row + x + 1] = sums[y * row + x + 1] + sum;
    }
  }
  return sums;
}

/** The share of the values in the square around each place, for the whole picture at once. */
function shares(sums, width, height, reach) {
  const row = width + 1;
  const result = new Float64Array(width * height);
  for (let y = 0; y < height; y += 1) {
    const [from, to] = [Math.max(0, y - reach), Math.min(height, y + reach + 1)];
    const [top, bottom] = [from * row, to * row];
    for (let x = 0; x < width; x += 1) {
      const left = x > reach ? x - reach : 0;
      const right = x + reach < width ? x + reach + 1 : width;
      result[y * width + x] = (sums[bottom + right] - sums[top + right] - sums[bottom + left] + sums[top + left]) / ((right - left) * (to - from));
    }
  }
  return result;
}

/** How closely walls are looked for: how much is blurred, and what is too thin. */
const LOOKS = [[5, 4], [2, 2], [1, 2]];
/** The same where only the walls are left in the picture. */
const CLEAN_LOOKS = [[2, 2], [1, 1], [0, 1]];
/** How much a wall counts for each look: around a room it speaks for the room, inside against it. */
const SURE_AROUND = [0.2, 0.5, 0.4];
const SURE_INSIDE = [1, 1, 0.4];

/** Ask a yes or no question about each place. */
function mask(width, height, test) {
  const result = new Uint8Array(width * height);
  for (let y = 0; y < height; y += 1) for (let x = 0; x < width; x += 1) if (test(x, y)) result[y * width + x] = 1;
  return result;
}

/** Places on a quarter of a circle. */
const QUARTER = Array.from({ length: 23 }, (_, part) => (part + 1) / 24 * Math.PI / 2).map((angle) => [Math.cos(angle), Math.sin(angle)]);

/** What is darker than its surroundings, whatever the light on a photo. */
function darkSpots({ data, width, height }, blur, reach, limit) {
  const grey = new Float32Array(width * height);
  for (let at = 0; at < grey.length; at += 1) grey[at] = 0.3 * data[at * 4] + 0.59 * data[at * 4 + 1] + 0.11 * data[at * 4 + 2];
  const sums = sumsOf(grey, width, height);
  const [near, far] = [shares(sums, width, height, blur), shares(sums, width, height, reach)];
  const result = new Uint8Array(width * height);
  for (let at = 0; at < result.length; at += 1) if (near[at] < limit * far[at]) result[at] = 1;
  return result;
}

/** The walls of a picture at one look; asked for several times, so they are kept. */
function heavyParts(pixels, blur, thin) {
  if (!KEPT.has(pixels)) KEPT.set(pixels, new Map());
  const looks = KEPT.get(pixels);
  const key = `${blur} ${thin}`;
  if (!looks.has(key)) looks.set(key, withoutThin(darkSpots(pixels, blur, 100, 0.9), pixels.width, pixels.height, thin));
  return looks.get(key);
}
const KEPT = new WeakMap();

/** Drop everything that is thinner than a square of this reach. */
function withoutThin(spots, width, height, reach) {
  const full = shares(sumsOf(spots, width, height), width, height, reach);
  const cores = new Uint8Array(width * height);
  for (let at = 0; at < cores.length; at += 1) if (full[at] === 1) cores[at] = 1;
  const near = shares(sumsOf(cores, width, height), width, height, reach);
  const result = new Uint8Array(width * height);
  for (let at = 0; at < result.length; at += 1) if (near[at] > 0) result[at] = 1;
  return result;
}

/** The connected parts of a mask with their outermost lines. */
function* connected(spots, width, height, corners) {
  const seen = new Uint8Array(width * height);
  const queue = new Int32Array(width * height);
  for (let start = 0; start < seen.length; start += 1) {
    if (!spots[start] || seen[start]) continue;
    seen[start] = 1;
    queue[0] = start;
    let count = 1;
    let [left, right, top, bottom] = [width, 0, height, 0];
    for (let next = 0; next < count; next += 1) {
      const x = queue[next] % width;
      const y = (queue[next] - x) / width;
      if (x < left) left = x;
      if (x > right) right = x;
      if (y < top) top = y;
      if (y > bottom) bottom = y;
      for (let up = y > 0 ? y - 1 : 0; up <= y + 1 && up < height; up += 1) {
        for (let side = x > 0 ? x - 1 : 0; side <= x + 1 && side < width; side += 1) {
          const at = up * width + side;
          if (spots[at] && !seen[at] && (corners || up === y || side === x)) { seen[at] = 1; queue[count] = at; count += 1; }
        }
      }
    }
    yield { part: queue.slice(0, count), left, right, top, bottom };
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

/** What is wall: long straight pieces, and solid stumps between windows, but no writing. */
function wallParts(dark, width, height, length, inner) {
  const walls = new Uint8Array(width * height);
  const straight = length * 0.6;
  const pieces = [...connected(dark, width, height, true)];
  // A line drawn around the whole sheet is no wall: the house stands in it, with paper on all sides.
  const frames = (one) => {
    const [across, down] = [one.right - one.left, one.bottom - one.top];
    if (Math.min(across, down) < Math.max(width, height) * 0.4) return false;
    if (!pieces.some((other) => (other.right - other.left) * (other.bottom - other.top) > 0.35 * across * down
      && Math.min((other.left - one.left) / across, (one.right - other.right) / across, (other.top - one.top) / down, (one.bottom - other.bottom) / down) > 0.03)) return false;
    const rim = 0.012 * Math.max(width, height);
    return one.part.every((at) => { const x = at % width; const y = Math.floor(at / width); return Math.min(x - one.left, one.right - x, y - one.top, one.bottom - y) <= rim; });
  };
  for (const piece of pieces) {
    const { part, left, right, top, bottom } = piece;
    if (frames(piece)) continue;
    if (inner && (!left || !top || right === width - 1 || bottom === height - 1)) continue;
    const [across, down] = [right - left + 1, bottom - top + 1];
    const [narrow, full] = [Math.min(across, down), part.length / (across * down)];
    const stump = narrow > length * 0.18 && full > 0.92;
    const writing = narrow < length * 0.45 && full < 0.8;
    if (!stump && (writing || Math.max(across, down) < length || !hasRun(part, dark, width, height, straight))) continue;
    for (const at of part) walls[at] = 1;
  }
  return walls;
}

/** Whether these points hold a straight piece of that length, at any angle a wall is drawn. */
function hasRun(part, dark, width, height, length) {
  const steps = [1, width, width + 1, width - 1];
  for (const at of part) {
    // Only where a piece may begin, or every point would be followed.
    if (at % 3) continue;
    for (const step of steps) {
      const most = step > 1 && step !== width ? length / Math.SQRT2 : length;
      let count = 0;
      while (count < most && dark[at + count * step]) count += 1;
      if (count >= most) return true;
    }
  }
  return false;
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

/**
 * Doors beside a corner and wide windows: a wall that just ends goes on to the
 * next wall if that is near, or as far as a thin line in the picture leads.
 */
function carriedOn(walls, ink, width, height, piece, near, far) {
  const result = walls.slice();
  const lines = [[height, width, width, 1], [width, height, 1, width]];
  for (const [count, length, across, along] of lines) {
    // How far the wall reaches to both sides at one point.
    const breadth = (line, at) => {
      let sum = 1;
      for (const way of [-1, 1]) for (let one = line + way; one >= 0 && one < count && sum <= piece && walls[one * across + at * along]; one += way) sum += 1;
      return sum;
    };
    for (let line = 0; line < count; line += 1) {
      const runs = [];
      let begin = -1;
      for (let at = 0; at <= length; at += 1) {
        const wall = at < length && walls[line * across + at * along];
        if (wall && begin < 0) begin = at;
        if (!wall && begin >= 0) { runs.push([begin, at]); begin = -1; }
      }
      for (let at = 1; at < runs.length; at += 1) {
        const [one, two] = [runs[at - 1], runs[at]];
        const gap = two[0] - one[1];
        if (gap >= far) continue;
        const broad = [breadth(line, one[1] - 1), breadth(line, two[0])];
        const ends = broad.map((value) => value < piece);
        if (!ends[0] && !ends[1]) continue;
        const long = [one, two].map(([from, to]) => to - from >= piece);
        // Two walls in one line belong together over a wider gap than a wall and one that crosses.
        let fill = long[0] && long[1] ? gap < 1.5 * near : gap < near && ((ends[0] && long[0]) || (ends[1] && long[1]));
        // The line of a window is between two ends of a thick wall, the ridge of a roof is not.
        if (!fill && [0, 1].every((side) => long[side] || (ends[side] && broad[side] > piece * 0.25))) {
          let drawn = 0;
          for (let step = one[1]; step < two[0]; step += 1) drawn += [-1, 0, 1].some((off) => ink[(line + off) * across + step * along]);
          fill = drawn > 0.9 * gap;
        }
        if (fill) for (let step = one[1]; step < two[0]; step += 1) result[line * across + step * along] = 1;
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
function findRooms(pixels, openings = findOpenings(pixels, [], true), whole = null) {
  const clean = whole !== null;
  const { width, height } = pixels;
  const long = Math.max(width, height);
  const ink = darkSpots(whole ?? pixels, 0, Math.round(long / 90), 0.9);
  // A window or a door that is drawn as one shuts the wall it is in.
  const shut = new Uint8Array(width * height);
  for (const { gap: [axis, begin, end, first, last] } of openings) {
    const [middle, half] = [(first + last) / 2, Math.max(1, (last - first) / 4)];
    for (let across = Math.round(middle - half); across <= middle + half; across += 1) {
      for (let along = Math.round(begin) - 2; along <= end + 2; along += 1) shut[axis ? along * width + across : across * width + along] = 1;
    }
  }
  // Heavy walls hide the furniture; where walls are thin, only a closer look finds them.
  const look = ([blur, thin]) => {
    const thick = heavyParts(pixels, blur, thin);
    const between = (inner) => {
      const walls = wallParts(thick, width, height, long * (clean ? 0.022 : 0.055), inner).map((wall, at) => wall | shut[at]);
      const lines = carriedOn(walls, ink, width, height, long * 0.03, long * 0.08, long * 0.35);
      return { walls, rooms: halfOpen(lines, enclosed(lines, width, height), width, height) };
    };
    // Around a photographed sheet is a dark table, but a tightly cut plan has its walls at the edge.
    const seen = between(true);
    const { walls, rooms } = seen.rooms.length > 1 ? seen : between(false);
    // Twice, for a line that lay just outside of a group before the others moved.
    return { walls, rooms: joined(joined(rooms)) };
  };
  // Lines of measures around the house are not as heavy as its walls.
  const heavy = withoutThin(darkSpots(pixels, 1, 100, 0.9), width, height, Math.round(long * 0.007)).map((wall, at) => wall | shut[at]);
  // Where the walls are heavy enough by themselves, gaps need no closer look, also those of a double door.
  const plain = () => {
    const thick = heavyParts(pixels, ...LOOKS[0]);
    const between = (inner) => joined(joined(roomsBetween(longParts(thick, width, height, long * 0.055, inner), width, height, 0.155)));
    const seen = between(true);
    return seen.length > 1 ? seen : between(false);
  };
  const rooms = (whole ? [LOOKS, CLEAN_LOOKS] : [LOOKS]).map((looks) => indoorsOnly(likely(looks.map(look), width, height, plain()), heavy, width, height))
    .reduce((one, other) => (coveredBy(other) > 1.05 * coveredBy(one) ? other : one));
  if (rooms.length > 2) return rooms;
  // Walls that are only drawn as two thin lines.
  const thin = look([0, 0]).rooms;
  return thin.length > 2 && coveredBy(thin) > 1.3 * coveredBy(rooms) ? thin : rooms;
}

/** Of the rooms that several looks at one picture found, those that have walls around them and none inside, each place once. */
function indoorsOnly(rooms, walls, width, height) {
  // How many of its four sides have a heavy wall somewhere beyond the room.
  const sides = rooms.map((boxes) => {
    const [left, top] = [0, 1].map((side) => Math.min(...boxes.map((box) => box[side])) * [width, height][side]);
    const [right, bottom] = [2, 3].map((side) => Math.max(...boxes.map((box) => box[side])) * [width, height][side - 2]);
    const count = [0, 0, 0, 0];
    const parts = [0.15, 0.32, 0.5, 0.68, 0.85];
    for (const part of parts) {
      const [x, y] = [Math.round(left + part * (right - left)), Math.round(top + part * (bottom - top))];
      const [column, line] = [(from, to) => { for (let at = Math.max(0, from); at < Math.min(height, to); at += 1) if (walls[at * width + x]) return 1; return 0; },
        (from, to) => { for (let at = Math.max(0, from); at < Math.min(width, to); at += 1) if (walls[y * width + at]) return 1; return 0; }];
      const slack = Math.round(0.012 * Math.max(width, height));
      count[0] += line(0, Math.round(left) + slack);
      count[1] += line(Math.round(right) - slack, width);
      count[2] += column(0, Math.round(top) + slack);
      count[3] += column(Math.round(bottom) - slack, height);
    }
    return count.filter(Boolean).length;
  });
  const inside = rooms.filter((_, at) => sides[at] > 1);
  // Where the walls are thin there is nothing heavy to go by.
  return coveredBy(inside) > 0.4 * coveredBy(rooms) ? inside : rooms;
}

function likely(looks, width, height, more) {
  const long = Math.max(width, height);
  const walls = looks.map((look) => squares(look.walls, width, height));
  const step = Math.max(2, Math.round(long * 0.004));
  const near = Math.round(long * 0.008);
  const size = ([left, top, right, bottom]) => Math.max(0, right - left) * Math.max(0, bottom - top);
  // The boxes of a room lie beside each other, so their shares add up.
  const both = (one, other) => one.reduce((sum, a) => sum + other.reduce((more, b) => more + size([Math.max(a[0], b[0]), Math.max(a[1], b[1]), Math.min(a[2], b[2]), Math.min(a[3], b[3])]), 0), 0);
  const whole = coveredBy(looks.flatMap(({ rooms }) => rooms)) / 40000;
  const found = [...looks.map(({ rooms }) => rooms), more].flatMap((all) => all.map((boxes) => {
    const within = (x, y) => boxes.some((box) => x > box[0] * width && x < box[2] * width && y > box[1] * height && y < box[3] * height);
    const deep = (x, y, off) => within(x - off, y) && within(x + off, y) && within(x, y - off) && within(x, y + off);
    const [rim, inner] = [[], []];
    const [left, top] = [0, 1].map((wall) => Math.min(...boxes.map((box) => box[wall])) * [width, height][wall]);
    const [right, bottom] = [2, 3].map((wall) => Math.max(...boxes.map((box) => box[wall])) * [width, height][wall - 2]);
    for (let y = top - step; y <= bottom + step; y += step) {
      for (let x = left - step; x <= right + step; x += step) {
        if (!within(x, y)) continue;
        if (!deep(x, y, step * 1.5)) rim.push([Math.round(x), Math.round(y)]);
        else if (deep(x, y, near * 2)) inner.push([Math.round(x), Math.round(y)]);
      }
    }
    const walled = (places, wall, reach) => places.filter(([x, y]) => wall(x, y, reach)[0] > 0).length / Math.max(1, places.length);
    const area = both(boxes, boxes);
    const again = looks.filter((look) => look.rooms.some((other) => { const common = both(boxes, other); return common > 0.8 * (area + both(other, other) - common); })).length;
    const sure = walls.reduce((sum, wall, at) => sum + SURE_AROUND[at] * walled(rim, wall, near) - SURE_INSIDE[at] * walled(inner, wall, 1), 0);
    return { boxes, part: area / whole, heavy: walled(rim, walls[0], near), sure: sure + 0.1 * again + 0.7 * Math.min(0.2, area / whole), area };
  }));
  // A cupboard or a bed has the outline of a small room, but no heavy walls around it, if the plan has them at all.
  const large = found.filter(({ part }) => part >= 0.05).map(({ heavy }) => heavy).sort((one, other) => one - other);
  const drawn = large[Math.floor(large.length / 2)] > 0.8;
  const real = found.filter(({ sure, part, heavy }) => sure > 0.6 && (!drawn || part >= 0.05 || heavy >= (part < 0.02 ? 0.86 : 0.83)))
    .sort((one, other) => other.sure - one.sure);
  const rooms = [];
  // What is left between them may be a room with few walls of its own, such as an open living room.
  const open = found.filter((room) => !real.includes(room) && room.sure > 0.4 && room.part >= 0.05).sort((one, other) => other.sure - one.sure);
  // More than half a house in one room is rather two rooms with a wide door between them, if they are there as well.
  const split = (room) => {
    const parts = found.filter((other) => other.part >= 0.1 && other.area < 0.95 * room.area && other.sure > 0.5 && both(room.boxes, other.boxes) > 0.6 * other.area);
    return parts.some((one, at) => parts.slice(at + 1).some((other) => both(one.boxes, other.boxes) < 0.05 * Math.min(one.area, other.area)
      && both(room.boxes, one.boxes) + both(room.boxes, other.boxes) > 0.8 * room.area));
  };
  for (const room of [...real, ...open]) {
    if (room.part > 0.5 && split(room)) continue;
    const clash = rooms.filter((other) => both(room.boxes, other.boxes) >= 0.13 * Math.min(room.area, other.area));
    // A small room may lie in a large one, which goes around it.
    const around = clash.every((other) => other.area < 0.25 * room.area && both(room.boxes, other.boxes) > 0.6 * other.area) && clash.reduce((sum, { area }) => sum + area, 0) < 0.35 * room.area;
    if (around) rooms.push(room);
  }
  return rooms.map(({ boxes }) => boxes);
}

/** How dark a place is against the paper around it, 0 to 1, as a function of an axis and the place along and across. */
function depthsOf({ data, width, height }, ink) {
  const grey = new Float32Array(width * height);
  const light = new Float32Array(width * height);
  for (let at = 0; at < grey.length; at += 1) {
    grey[at] = 0.3 * data[at * 4] + 0.59 * data[at * 4 + 1] + 0.11 * data[at * 4 + 2];
    light[at] = ink[at] ? 0 : grey[at];
  }
  const [all, lights, inks] = [grey, light, ink].map((values) => squares(values, width, height));
  return (axis, along, across) => {
    const [x, y] = (axis ? [across, along] : [along, across]).map(Math.round);
    if (x < 0 || y < 0 || x >= width || y >= height) return 0;
    const [sum, count] = all(x, y, 3);
    const [dark, spots] = inks(x, y, 100);
    const paper = lights(x, y, 100)[0] / Math.max(1, spots - dark);
    return Math.max(0, 1 - sum / count / Math.max(1, paper));
  };
}

/** Gaps between two pieces of wall in one line, which may be windows or doors. */
function gapsIn(pixels) {
  const { width, height } = pixels;
  const long = Math.max(width, height);
  const found = [];
  for (const [blur, thin] of LOOKS) {
    const walls = wallParts(heavyParts(pixels, blur, thin), width, height, long * 0.055, false);
    for (const axis of [0, 1]) {
      const [count, length] = axis ? [width, height] : [height, width];
      const [across, along] = axis ? [1, width] : [width, 1];
      const wall = (line, at) => at >= 0 && at < length && line >= 0 && line < count && walls[line * across + at * along] === 1;
      let open = [];
      for (let line = 0; line <= count; line += 1) {
        const next = [];
        if (line < count) {
          let end = -1;
          for (let at = 1; at < length; at += 1) {
            if (wall(line, at - 1) && !wall(line, at)) end = at;
            if (end < 0 || !wall(line, at) || wall(line, at - 1)) continue;
            const wide = at - end;
            if (wide < long * 0.02 || wide > long * 0.3) continue;
            const same = open.find((one) => Math.abs(one.begin - end) < 4 && Math.abs(one.end - at) < 4);
            if (same) open.splice(open.indexOf(same), 1);
            next.push(same ? { ...same, last: line } : { axis, begin: end, end: at, first: line, last: line });
          }
        }
        for (const one of open) if (one.last - one.first >= 3 && one.last - one.first < long * 0.05 && !found.some((other) => other.axis === axis && Math.abs(other.begin - one.begin) < 6 && Math.abs(other.end - one.end) < 6 && other.first <= one.last && one.first <= other.last)) found.push(one);
        open = next;
      }
    }
  }
  return found;
}

/** Windows and doors in the walls of these rooms. */
function findOpenings(pixels, rooms, eager = false) {
  const { width, height } = pixels;
  const side = Math.max(width, height);
  const size = [width, height];
  const solid = withoutThin(darkSpots(pixels, Math.max(1, Math.round(side / 450)), 100, 0.9), width, height, 3);
  const ink = darkSpots(pixels, 0, Math.round(side / 90), 0.9);
  const depth = depthsOf(pixels, ink);
  const spot = (spots, axis, along, across) => {
    const [x, y] = axis ? [Math.round(across), Math.round(along)] : [Math.round(along), Math.round(across)];
    return x >= 0 && y >= 0 && x < width && y < height && spots[y * width + x] === 1;
  };
  // A little off still counts, no line is drawn exactly.
  const around = squares(ink, width, height);
  const loose = mask(width, height, (x, y) => around(x, y, 1)[0] > 0);
  const inked = (axis, along, across, off = 1) => spot(off ? loose : ink, axis, along, across);
  const indoors = (axis, along, across) => rooms.some((room) => inside(room, axis ? [across / width, along / height] : [along / width, across / height]));
  const found = [];
  // What is in a gap of a wall: `line` is the middle of the wall, `first` and `last` its two faces.
  const reach = Math.round(1.5 * WALL * side);
  const judge = (axis, line, begin, end, first, last) => {
    const share = line / size[1 - axis];
    const wide = end - begin;
    const middle = (begin + end) / 2;
    const [before, after] = [-1, 1].map((way) => indoors(axis, middle, line + way * 0.04 * side));
    const outer = !before || !after;
    // In a thick outer wall the window sits anywhere in its depth, so look further out there.
    const [least, edge] = [first - (before ? 2 : reach / 2), last + (after ? 2 : reach / 2)];
    const covered = (across, loose) => { let count = 0; for (let along = begin + 2; along < end - 2; along += 1) count += inked(axis, along, across, loose); return count / (wide - 4); };
    let lines = 0;
    for (let across = least; across <= edge; across += 1) lines = Math.max(lines, covered(across, 1));
    // The arc of a door, or the two of a double one, on either side of the wall.
    const bases = [];
    for (let base = least; base <= edge + 3; base += 4) bases.push(base);
    const arc = (radius, hinge, way, framed = false) => Math.max(...bases.flatMap((base) => [-1, 1].flatMap((out) => [0.92, 0.96, 1, 1.04, 1.08].map((stretch) => {
      const on = (reached, most = QUARTER.length) => {
        let missed = 0;
        for (const [cos, sin] of QUARTER) {
          if (inked(axis, hinge + way * cos * reached, base + out * sin * reached)) continue;
          missed += 1;
          if (missed > most) return 0;
        }
        return 1 - missed / QUARTER.length;
      };
      // Nearly nothing is an arc, so stop as soon as it is clear.
      const hit = on(radius * stretch, 2);
      if (!hit) return 0;
      // In a hatched area every arc would hit something.
      const crowded = Math.max(0, on(0.82 * radius * stretch) - 0.55);
      if (!framed) return hit - crowded;
      // Beside a frame the open leaf has to be there as well, as a line from the hinge to the arc.
      const leaf = Math.max(...[-0.004, 0, 0.004].map((off) => {
        let count = 0;
        for (let part = 2; part < 23; part += 1) count += inked(axis, hinge + off * side, base + out * part / 24 * radius * stretch);
        return count / 21;
      }));
      return leaf > 0.85 ? hit - crowded : 0;
    }))));
    // Between the wall and the leaf there may be a frame.
    const one = Math.max(arc(wide, begin, 1), arc(wide, end, -1), ...[0.004, 0.008].map((frame) => frame * side).flatMap((inset) => [
      arc(wide - 2 * inset, begin + inset, 1, true), arc(wide - 2 * inset, end - inset, -1, true), arc(wide - inset, begin, 1, true), arc(wide - inset, end, -1, true),
    ]));
    const two = Math.min(arc(wide / 2, begin, 1), arc(wide / 2, end, -1));
    // The wall beside the opening: how far it goes on, and how thick it is.
    const centre = Math.round((first + last) / 2);
    const beside = [[begin, -1], [end, 1]].map(([from, way]) => {
      let [run, thick] = [0, 1];
      while (run < 0.3 * side && [-2, 0, 2].some((off) => spot(solid, axis, from + way * (run + 3), centre + off))) run += 1;
      for (const out of [-1, 1]) for (let step = 1; step < 0.1 * side && spot(solid, axis, from + way * 4, centre + out * step); step += 1) thick += 1;
      return { run, thick };
    });
    const [run, thick] = ["run", "thick"].map((key) => beside.map((end) => end[key]).sort((a, b) => a - b));
    // The lines of a window lie beside each other; one line alone can be anything.
    let [drawn, was] = [0, false];
    for (let across = least; across <= edge; across += 1) {
      const now = covered(across, 0) > 0.8;
      if (now && !was) drawn += 1;
      was = now;
    }
    // The two halves of a sliding window are drawn side by side, so no line goes all along.
    let double = 0;
    for (let along = begin + 2; along < end - 2; along += 1) {
      let [crossed, on] = [0, false];
      for (let across = least; across <= edge; across += 1) {
        const now = inked(axis, along, across, 0);
        if (now && !on) crossed += 1;
        on = now;
      }
      double += crossed > 1;
    }
    // Beside another wall there is no window, only the paper between the two.
    let [beam, thickest] = [0, 0];
    for (let across = least - 0.012 * side; across <= edge + 0.012 * side; across += 1) {
      let count = 0;
      for (let along = begin + 2; along < end - 2; along += 1) count += spot(solid, axis, along, across);
      beam = count > 0.9 * (wide - 4) ? beam + 1 : 0;
      thickest = Math.max(thickest, beam);
    }
    let [dark, all] = [0, 0];
    for (let along = begin + 3; along < end - 3; along += 1) {
      for (let across = first + 1; across < last; across += 1) {
        all += 1;
        dark += spot(ink, axis, along, across);
      }
    }
    // Beside a door the wall goes on; an arc without one is a car, a bath or a staircase. To close a room (`eager`) it
    // is worth a try all the same.
    const held = 0.3 * Math.min(1, run[1] / (0.05 * side));
    const door = (one > 0.93 || (!outer && two > 0.96)) && wide > 0.027 * side && wide < 0.09 * side && (eager || (run[0] > 0.0035 * side && Math.max(one, outer ? 0 : two) + held > 1.03));
    const window = thickest < 0.018 * side && (drawn >= 2 || (outer && drawn && run[0] > 0.02 * side && double > 0.85 * (wide - 4))) && lines > 0.85 && run[1] > 0.022 * side && (run[0] > 0.015 * side || thick[1] < 0.03 * side)
      && thick[0] > 0.7 * Math.min(thick[1], 1.2 * (last - first + 1)) && wide < 0.24 * side && dark < 0.5 * all;
    const sure = [
      window ? lines + 0.3 * Math.min(1, run[0] / (0.03 * side)) - (one > 0.93 ? 0.5 : 0) : 0,
      door ? Math.max(one, outer ? 0 : two) + held : 0,
    ];
    if (!window && !door) return;
    const kind = sure[1] > sure[0] ? "door" : "window";
    const point = (along) => (axis ? [share, along / height] : [along / width, share]);
    found.push({ kind, from: point(begin), to: point(end), sure: Math.max(...sure), gap: [axis, begin, end, first, last] });
  };
  // Walls in one line count as one, which tells better what is wall and what is not.
  const lines = [];
  for (const [a, b] of rooms.flatMap((room) => wallsOf(cornersOf(room)))) {
    const lying = alongOf([a, b]);
    if (lying === null) continue;
    // The axis the wall runs along: 0 is lying, 1 is standing.
    const axis = lying === 1 ? 0 : 1;
    lines.push({ axis, share: a[1 - axis], parts: [[a, b].map((corner) => corner[axis] * size[axis]).sort((one, two) => one - two)] });
  }
  const walls = lines.sort((one, other) => one.axis - other.axis || one.share - other.share || one.parts[0][0] - other.parts[0][0]).reduce((all, { axis, share, parts: [part] }) => {
    const wall = all.at(-1);
    const near = wall?.axis === axis && Math.abs(wall.share - share) < 0.002;
    if (near && part[0] - wall.parts.at(-1)[1] < WALL * side) wall.parts.at(-1)[1] = Math.max(wall.parts.at(-1)[1], part[1]);
    else if (near) wall.parts.push(part);
    else all.push({ axis, share, parts: [part] });
    return all;
  }, []);
  for (const { axis, share, parts } of walls) {
    for (const [from, to] of parts) {
      const line = share * size[1 - axis];
      const long = Math.round(to - from);
      if (long < 0.06 * side) continue;
      // Where exactly the wall is, and how thick. The line of a room at the outside may lie on its inner face.
      const shares = Array.from({ length: 2 * reach + 1 }, (_, at) => {
        let count = 0;
        for (let step = 0; step < long; step += 2) count += spot(solid, axis, from + step, line - reach + at);
        return count / Math.ceil(long / 2);
      });
      const most = Math.max(...shares);
      if (most < 0.35) continue;
      const near = shares.map((value, at) => [value, at]).filter(([value]) => value > 0.75 * most).sort((one, two) => Math.abs(one[1] - reach) - Math.abs(two[1] - reach))[0][1];
      let [low, high] = [near, near];
      while (low > 0 && shares[low - 1] > 0.6 * most) low -= 1;
      while (high < 2 * reach && shares[high + 1] > 0.6 * most) high += 1;
      const [first, last] = [low, high].map((at) => line - reach + at);
      // How dark it is at each step, without the outlines, which go on across a window.
      const rim = last - first > 12 ? 3 : 0;
      const cross = (step, cap = 1) => {
        let sum = 0;
        for (let across = first + rim; across <= last - rim; across += 1) sum += Math.min(cap, depth(axis, from + step, across));
        return sum / (last - first + 1 - 2 * rim);
      };
      const usual = (values) => [...values].sort((one, two) => one - two)[Math.floor(values.length * 0.7)];
      const full = usual(Array.from({ length: long }, (_, step) => cross(step)));
      const closed = Array.from({ length: long }, (_, step) => cross(step, full) > 0.62 * full);
      for (let step = 0; step < long; step += 1) {
        if (closed[step]) continue;
        const start = step;
        // A line across the opening does not end it.
        while (step < long && (!closed[step] || closed.slice(step, step + Math.ceil(0.012 * side)).some((value) => !value))) step += 1;
        const [begin, end] = [from + start, from + step];
        const wide = end - begin;
        // At a corner it is no window but a wall that goes on elsewhere.
        if (start < 2 || step > long - 2 || wide < 0.025 * side || wide > 0.3 * side) continue;
        judge(axis, line, begin, end, first, last);
      }
    }
  }
  for (const { axis, begin, end, first, last } of gapsIn(pixels)) judge(axis, (first + last) / 2, begin, end, first, last);
  // Both rooms beside a wall tell of the same door.
  const same = (one, other) => { const [p, q] = [one, other].map(({ from, to }) => [(from[0] + to[0]) / 2 * width, (from[1] + to[1]) / 2 * height]); return Math.hypot(p[0] - q[0], p[1] - q[1]) < 0.03 * side; };
  return found.sort((one, other) => other.sure - one.sure).filter((one, at, all) => !all.slice(0, at).some((other) => same(one, other)));
}

/** How much of the picture these rooms take, a place in two of them counted once. */
function coveredBy(rooms) {
  const boxes = rooms.flat();
  let count = 0;
  for (let y = 0.5; y < 200; y += 1) for (let x = 0.5; x < 200; x += 1) count += boxes.some((box) => x > box[0] * 200 && x < box[2] * 200 && y > box[1] * 200 && y < box[3] * 200);
  return count;
}

/** Where on the sheet the plan is: architects leave much of the paper empty. */
function planOn(pixels) {
  const { width, height } = pixels;
  const thick = withoutThin(darkSpots(pixels, 1, 100, 0.9), width, height, 2);
  const box = [width, height, 0, 0];
  for (const { left, right, top, bottom } of connected(thick, width, height, true)) {
    // A table around the sheet reaches all its edges, a plan that is cut tightly only one or two.
    const cut = [!left, !top, right === width - 1, bottom === height - 1].filter(Boolean).length;
    if (cut > 2 || (cut && Math.min(right - left, bottom - top) < Math.max(width, height) * 0.05) || Math.max(right - left, bottom - top) < Math.max(width, height) * 0.05) continue;
    [left, top].forEach((line, at) => { box[at] = Math.min(box[at], line); });
    [right, bottom].forEach((line, at) => { box[at + 2] = Math.max(box[at + 2], line); });
  }
  if (box[2] <= box[0]) return [0, 0, 1, 1];
  const rim = 0.05 * Math.max(box[2] - box[0], box[3] - box[1]);
  return [Math.max(0, (box[0] - rim) / width), Math.max(0, (box[1] - rim) / height), Math.min(1, (box[2] + rim) / width), Math.min(1, (box[3] + rim) / height)];
}

/** The rooms of a picture, looked at closely where the plan is; `drawn` are those of an electrical plan. */
function whiteWalls({ data, width, height }) {
  const turned = new Uint8ClampedArray(data.length).fill(255);
  let [floor, black] = [0, 0];
  for (let at = 0; at < data.length; at += 4) {
    const [least, most] = [Math.min(data[at], data[at + 1], data[at + 2]), Math.max(data[at], data[at + 1], data[at + 2])];
    if (least >= 225) turned.fill(0, at, at + 3);
    else floor += 4;
    if (most < 70) black += 4;
  }
  return floor > 0.5 * data.length && black < 0.12 * data.length ? { data: turned, width, height } : null;
}

function filledWalls({ data, width, height }) {
  const long = Math.max(width, height);
  const colours = new Map();
  const key = (at) => [0, 1, 2].reduce((sum, part) => sum * 32 + (data[at * 4 + part] >> 3), 0);
  const plain = (at) => { const parts = [data[at * 4], data[at * 4 + 1], data[at * 4 + 2]]; return Math.max(...parts) < 185 && Math.max(...parts) - Math.min(...parts) < 30; };
  for (let at = 3; at < width * height; at += 3) {
    if (!plain(at) || key(at) !== key(at - 3)) continue;
    colours.set(key(at), (colours.get(key(at)) ?? 0) + 1);
  }
  let best = { bars: 0.012 * width * height, spots: null };
  for (const [colour] of [...colours].sort((one, other) => other[1] - one[1]).slice(0, 5)) {
    const middle = [(colour >> 10) * 8 + 4, (colour >> 5 & 31) * 8 + 4, (colour & 31) * 8 + 4];
    // Everything else is black as well, so black tells nothing about walls.
    if (Math.max(...middle) < 40) continue;
    const spots = new Uint8Array(width * height);
    for (let at = 0; at < spots.length; at += 1) spots[at] = middle.every((value, part) => Math.abs(value - data[at * 4 + part]) < 20) ? 1 : 0;
    // How far the colour goes on from each spot, lying and standing: a wall is long one way and narrow the other.
    const [lying, standing] = [new Uint16Array(spots.length), new Uint16Array(spots.length)];
    for (const [runs, lines, length, along, across] of [[lying, height, width, 1, width], [standing, width, height, width, 1]]) {
      for (let line = 0; line < lines; line += 1) {
        for (let from = 0; from < length; from += 1) {
          let to = from;
          while (to < length && spots[line * across + to * along]) to += 1;
          for (let step = from; step < to; step += 1) runs[line * across + step * along] = to - from;
          from = to;
        }
      }
    }
    let bars = 0;
    for (let at = 0; at < spots.length; at += 1) {
      const [narrow, far] = [Math.min(lying[at], standing[at]), Math.max(lying[at], standing[at])];
      if (narrow > 0.004 * long && narrow < 0.035 * long && far > 0.05 * long) bars += 1;
    }
    if (bars > best.bars) best = { bars, spots };
  }
  if (!best.spots) return null;
  const drawn = new Uint8ClampedArray(data.length).fill(255);
  // Without the outlines of basins and doors, which often have the same colour.
  withoutThin(best.spots, width, height, 2).forEach((spot, at) => { if (spot) drawn.fill(0, at * 4, at * 4 + 3); });
  return { data: drawn, width, height };
}

async function roomsIn(picture, drawn = []) {
  const part = planOn(planPixels(picture, SEEN_ROOMS));
  const [left, top, right, bottom] = part;
  const size = [right - left, bottom - top];
  const pixels = planPixels(picture, SEEN_ROOMS, part);
  const openings = findOpenings(pixels, [], true);
  // A photo takes some seconds; the page stays usable between the steps.
  const pause = () => new Promise((resolve) => { setTimeout(resolve, 0); });
  await pause();
  let rooms = findRooms(pixels, openings);
  // Walls in a colour of their own tell better what is wall and what is furniture.
  for (const [wallsOnly, few] of [[filledWalls, 1], [whiteWalls, 2]]) {
    await pause();
    const walls = wallsOnly(pixels);
    if (!walls) continue;
    const found = findRooms(walls, [...openings, ...findOpenings(walls, [], true)], few === 1 ? pixels : null);
    if (found.length > few && coveredBy(found) > 0.92 * coveredBy(rooms)) { rooms = found; break; }
  }
  const seen = rooms.map((boxes) => boxes.map((box) => box.map((line, wall) => share(part[wall % 2] + line * size[wall % 2]))));
  return coveredBy(drawn) > coveredBy(seen) * 1.3 ? drawn : seen;
}

/** The rooms between walls, as lists of boxes. */
function roomsBetween(pieces, width, height, gap = 0.12) {
  const long = Math.max(width, height);
  return enclosed(closed(pieces, width, height, long * 0.03, long * gap), width, height).rooms;
}

/** The rooms between these walls and which places they take. */
function enclosed(walls, width, height) {
  const long = Math.max(width, height);
  const free = withoutThin(walls.map((wall) => 1 - wall), width, height, 4);
  const taken = new Uint8Array(width * height);
  const rooms = [];
  for (const { part, left, right, top, bottom } of connected(free, width, height, false)) {
    const small = part.length < width * height * 0.0025 || Math.min(right - left, bottom - top) < long * 0.025;
    // What reaches the edge is outside, and nearly everything is the sheet of paper.
    if (small || part.length > width * height * 0.6 || !left || !top || right === width - 1 || bottom === height - 1) continue;
    const boxes = partsOf(part, width, height);
    if (!boxes.length) continue;
    rooms.push(boxes);
    for (const at of part) taken[at] = 1;
  }
  return { rooms, taken, free };
}

/** Rooms with an opening that no line closes: as if the walls were thicker, until the opening is shut. */
function halfOpen(walls, { rooms, taken, free }, width, height) {
  const long = Math.max(width, height);
  const more = [];
  const inWall = sumsOf(walls, width, height);
  // How far to go from each place until a wall comes, in all four directions: outside there is none.
  const shut = [0, 1, 2, 3].map(() => new Uint8Array(width * height));
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      const at = y * width + x;
      if (walls[at] || (x && shut[0][at - 1])) shut[0][at] = 1;
      if (walls[at] || (y && shut[1][at - width])) shut[1][at] = 1;
    }
  }
  for (let y = height - 1; y >= 0; y -= 1) {
    for (let x = width - 1; x >= 0; x -= 1) {
      const at = y * width + x;
      if (walls[at] || (x < width - 1 && shut[2][at + 1])) shut[2][at] = 1;
      if (walls[at] || (y < height - 1 && shut[3][at + width])) shut[3][at] = 1;
    }
  }
  for (const share of [0.02, 0.035, 0.05, 0.07]) {
    const reach = Math.round(long * share);
    const wide = shares(inWall, width, height, reach).map((wall, at) => (wall || taken[at] ? 0 : 1));
    for (const { part, left, right, top, bottom } of connected(wide, width, height, false)) {
      if (part.length < 200) continue;
      if (shut.some((side) => { let count = 0; for (const at of part) count += side[at]; return count < 0.8 * part.length; })) continue;
      const core = new Uint8Array(width * height);
      for (const at of part) core[at] = 1;
      const near = squares(core, width, height);
      const whole = [];
      for (let y = Math.max(0, top - reach); y <= Math.min(height - 1, bottom + reach); y += 1) {
        for (let x = Math.max(0, left - reach); x <= Math.min(width - 1, right + reach); x += 1) {
          const at = y * width + x;
          if (free[at] && !taken[at] && near(x, y, reach)[0]) whole.push(at);
        }
      }
      if (whole.length < width * height * 0.008) continue;
      const boxes = partsOf(whole, width, height);
      if (!boxes.length) continue;
      more.push(boxes);
      for (const at of whole) taken[at] = 1;
    }
  }
  return [...rooms, ...more];
}

/** A room as few boxes; without furniture and corners it is hardly ever more. */
function partsOf(part, width, height) {
  const long = Math.max(width, height);
  // Coarse squares are enough for the shape; a rim keeps the edge out of the way.
  const [cell, rim] = [8, 4];
  const [across, down] = [Math.ceil(width / cell) + 2 * rim, Math.ceil(height / cell) + 2 * rim];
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
  // What a cooker or a cupboard has cut off belongs to the same room, so it goes on up to it.
  for (const [at, box] of boxes.entries()) {
    const apart = (other, axis) => Math.max(other[axis] - box[axis + 2], box[axis] - other[axis + 2]);
    const others = boxes.slice(0, at);
    if (!at || others.some((other) => apart(other, 0) <= 0.001 && apart(other, 1) <= 0.001)) continue;
    const [gap, axis, other] = others.flatMap((one) => [0, 1].filter((way) => apart(one, 1 - way) < -0.02).map((way) => [apart(one, way), way, one])).sort((one, two) => one[0] - two[0])[0] ?? [1];
    if (gap > 0.08) continue;
    if (other[axis] > box[axis]) box[axis + 2] = other[axis];
    else box[axis] = other[axis + 2];
  }
  // The hollow inside of a thick wall is no room.
  return boxes.some((box) => Math.min((box[2] - box[0]) * width, (box[3] - box[1]) * height) >= long * 0.035) ? boxes : [];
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

/** What a pixel of a garden shows, going by its colour alone. */
function groundOf(red, green, blue) {
  const [most, least] = [Math.max(red, green, blue), Math.min(red, green, blue)];
  const [light, strong] = [most / 255, most ? (most - least) / most : 0];
  // Paper, and what is too dark to tell.
  if (light < 0.12 || (light > 0.92 && strong < 0.12)) return null;
  if (strong < 0.13) return "grey";
  const span = most - least;
  const hue = (most === red ? (green - blue) / span + (green < blue ? 6 : 0) : most === green ? (blue - red) / span + 2 : (red - green) / span + 4) * 60;
  if (hue >= 170 && hue < 240) return strong > 0.24 ? "water" : "grey";
  if (hue >= 50 && hue < 170) return "green";
  if (hue >= 24 && hue < 50) return strong < 0.55 && light > 0.45 ? "stone" : strong >= 0.4 && light > 0.2 ? "soil" : null;
  return hue < 24 || hue >= 340 ? (strong > 0.3 ? "roof" : "stone") : null;
}

/** The outer line of a connected part, clockwise, as corners of its pixels. */
function lineAround({ part, left, top }, width, height) {
  const own = new Uint8Array(width * height);
  for (const at of part) own[at] = 1;
  const has = (x, y) => x >= 0 && y >= 0 && x < width && y < height && own[y * width + x] === 1;
  let y = top;
  let x = left;
  while (!has(x, y)) x += 1;
  const start = [x, y];
  const line = [];
  // Right, down, left, up; the part is always on the right.
  const ways = [[1, 0, 0, 0, 0, -1], [0, 1, -1, 0, 0, 0], [-1, 0, -1, -1, -1, 0], [0, -1, 0, -1, -1, -1]];
  let way = 0;
  do {
    line.push([x, y]);
    x += ways[way][0];
    y += ways[way][1];
    for (let turn = 0; turn < 3; turn += 1) {
      const [, , rightX, rightY, leftX, leftY] = ways[way];
      if (!has(x + rightX, y + rightY)) { way = (way + 1) % 4; break; }
      if (!has(x + leftX, y + leftY)) break;
      way = (way + 3) % 4;
    }
  } while (x !== start[0] || y !== start[1] || way !== 0);
  return line;
}

/** The same line with fewer corners, none of the others further off than this. */
function simpler(line, off) {
  const kept = (points) => {
    const [a, b] = [points[0], points.at(-1)];
    const long = Math.hypot(b[0] - a[0], b[1] - a[1]);
    let [far, most] = [0, off];
    for (let at = 1; at < points.length - 1; at += 1) {
      const [x, y] = [points[at][0] - a[0], points[at][1] - a[1]];
      const away = long ? Math.abs(x * (b[1] - a[1]) - y * (b[0] - a[0])) / long : Math.hypot(x, y);
      if (away > most) [far, most] = [at, away];
    }
    return far ? [...kept(points.slice(0, far + 1)), ...kept(points.slice(far)).slice(1)] : [a, b];
  };
  const way = (point) => Math.hypot(point[0] - line[0][0], point[1] - line[0][1]);
  const half = line.reduce((best, point, at) => (way(point) > way(line[best]) ? at : best), 0);
  return [...kept(line.slice(0, half + 1)).slice(0, -1), ...kept([...line.slice(half), line[0]]).slice(0, -1)];
}

/** The largest circles that fit into a mask, one after the other: the trees of a garden. */
function circles(spots, width, height, least, most) {
  const free = spots.slice();
  const found = [];
  while (found.length < most) {
    // How far it is to the next place without a tree, with slanted steps.
    const far = new Float32Array(free.length);
    const look = (x, y, steps) => {
      const at = y * width + x;
      if (!free[at]) return;
      let near = far[at] || Infinity;
      for (const [u, v, step] of steps) {
        const [a, b] = [x + u, y + v];
        near = Math.min(near, step + (a < 0 || b < 0 || a >= width || b >= height ? 0 : far[b * width + a]));
      }
      far[at] = near;
    };
    for (let y = 0; y < height; y += 1) for (let x = 0; x < width; x += 1) look(x, y, [[-1, 0, 1], [0, -1, 1], [-1, -1, 1.41], [1, -1, 1.41]]);
    for (let y = height - 1; y >= 0; y -= 1) for (let x = width - 1; x >= 0; x -= 1) look(x, y, [[1, 0, 1], [0, 1, 1], [1, 1, 1.41], [-1, 1, 1.41]]);
    let best = 0;
    for (let at = 1; at < far.length; at += 1) if (far[at] > far[best]) best = at;
    const reach = far[best];
    if (reach < least) break;
    const [x, y] = [best % width, Math.floor(best / width)];
    found.push([x + 0.5, y + 0.5, reach]);
    for (let v = 0; v < height; v += 1) for (let u = 0; u < width; u += 1) if (Math.hypot(u - x, v - y) < reach * 1.35) free[v * width + u] = 0;
  }
  return found;
}

/** The place of a colour on the colour wheel, in degrees. */
function hueOf(red, green, blue) {
  const [most, least] = [Math.max(red, green, blue), Math.min(red, green, blue)];
  const span = most - least || 1;
  return ((most === red ? (green - blue) / span + 6 : most === green ? (blue - red) / span + 2 : (red - green) / span + 4) % 6) * 60;
}

/** An outline with few corners, as shares of the sheet; `full` is how much of its box it fills. */
function outlineOf(part, width, height) {
  const line = lineAround(part, width, height);
  let off = 0.008 * Math.max(width, height);
  let corners = simpler(line, off);
  while (corners.length > 20) { off *= 1.3; corners = simpler(line, off); }
  // With what lies on it, such as a table on the patio.
  const covered = wallsOf(line).reduce((sum, [a, b]) => sum + a[0] * b[1] - b[0] * a[1], 0) / 2;
  const full = covered / ((part.right - part.left + 1) * (part.bottom - part.top + 1));
  if (full > 0.86) corners = [[part.left, part.top], [part.right + 1, part.top], [part.right + 1, part.bottom + 1], [part.left, part.bottom + 1]];
  const around = wallsOf(corners).reduce((sum, [a, b]) => sum + Math.hypot(b[0] - a[0], b[1] - a[1]), 0);
  return { corners, covered, full, long: around ** 2 / 4 / covered > 7.5, wide: 2 * covered / around > 0.07 * Math.max(width, height) };
}

/** The largest building is the house; next to it a garage is small and a garden house tiny. */
function nameBuildings(found) {
  const [house, ...others] = found.filter(({ kind }) => kind === "house").sort((a, b) => b.size - a.size);
  for (const other of others) if (other.size < 0.6 * house.size) other.kind = other.size < 0.17 * house.size ? "shed" : "garage";
}

/** The same for a plan drawn on paper: its areas lie between lines, their colour is only a hint. */
function findDrawn(pixels) {
  const { data, width, height } = pixels;
  const count = width * height;
  const side = Math.max(width, height);
  const dark = darkSpots(pixels, 0, Math.round(side / 40), 0.91);
  // Strokes of a crayon are dark as well, but colourful.
  for (let at = 0; at < count; at += 1) {
    if (!dark[at]) continue;
    const [red, green, blue] = [data[at * 4], data[at * 4 + 1], data[at * 4 + 2]];
    const most = Math.max(red, green, blue);
    if (most > 185 && most - Math.min(red, green, blue) > 0.22 * most) dark[at] = 0;
  }
  // Letters, measures and dashed lines are short; what is left separates the areas.
  const lines = new Uint8Array(count);
  for (const { part, left, right, top, bottom } of connected(dark, width, height, true)) {
    if (Math.max(right - left, bottom - top) > 0.09 * side) for (const at of part) lines[at] = 1;
  }
  // Colour spreads up to the lines, so that crayon strokes even out.
  const inked = squares(dark, width, height);
  const spread = [0, 1, 2, 3].map((channel) => {
    let values = new Float32Array(count);
    for (let y = 0; y < height; y += 1) for (let x = 0; x < width; x += 1) {
      const at = y * width + x;
      if (inked(x, y, 1)[0] === 0) values[at] = channel < 3 ? data[at * 4 + channel] : 1;
    }
    let next = new Float32Array(count);
    for (let round = 0; round < 80; round += 1) {
      for (let y = 1; y < height - 1; y += 1) for (let x = 1; x < width - 1; x += 1) {
        const at = y * width + x;
        if (!lines[at]) next[at] = (values[at] + values[at - 1] + values[at + 1] + values[at - width] + values[at + width]) / 5;
      }
      [values, next] = [next, values];
    }
    return values;
  });
  // 0 is paper, grey or faint blue, 1 a building, 2 earth, 3 green, 4 water.
  const colours = new Uint8Array(count);
  for (let at = 0; at < count; at += 1) {
    if (!spread[3][at]) continue;
    const [red, green, blue] = [0, 1, 2].map((channel) => spread[channel][at] / spread[3][at]);
    const [most, least] = [Math.max(red, green, blue), Math.min(red, green, blue)];
    const strong = (most - least) / Math.max(1, most);
    const hue = hueOf(red, green, blue);
    if (hue > 300 || hue < 8) colours[at] = strong > 0.045 ? 1 : 0;
    else if (hue < 48) colours[at] = strong > 0.04 ? 2 : 0;
    else if (hue < 165) colours[at] = strong > 0.025 ? 3 : 0;
    else colours[at] = strong > 0.1 ? 4 : 0;
  }
  const near = squares(lines, width, height);
  const places = new Int32Array(count);
  const areas = [];
  const queue = [];
  for (const number of [0, 1, 2, 3, 4]) {
    // Small gaps in a line are closed by keeping away from it.
    const free = mask(width, height, (x, y) => colours[y * width + x] === number && near(x, y, 3)[0] === 0);
    for (const { part } of connected(free, width, height, false)) {
      if (part.length < 0.0008 * count) continue;
      areas.push({ number, part: [], left: width, right: 0, top: height, bottom: 0, sums: [0, 0, 0, 0] });
      for (const at of part) { places[at] = areas.length; queue.push(at); }
    }
  }
  // Then every area grows back to its lines and to its neighbours.
  for (let next = 0; next < queue.length; next += 1) {
    const at = queue[next];
    const x = at % width;
    for (const beside of [x > 0 ? at - 1 : -1, x < width - 1 ? at + 1 : -1, at - width, at + width]) {
      if (beside >= 0 && beside < count && !places[beside] && !lines[beside]) { places[beside] = places[at]; queue.push(beside); }
    }
    const area = areas[places[at] - 1];
    const y = (at - x) / width;
    area.part.push(at);
    area.left = Math.min(area.left, x); area.right = Math.max(area.right, x);
    area.top = Math.min(area.top, y); area.bottom = Math.max(area.bottom, y);
    if (!dark[at]) { area.sums[3] += 1; for (const channel of [0, 1, 2]) area.sums[channel] += data[at * 4 + channel]; }
  }
  const found = [];
  for (const area of areas.sort((a, b) => b.part.length - a.part.length).slice(0, 60)) {
    const size = area.part.length / count;
    const edge = area.left < 3 || area.top < 3 || area.right > width - 4 || area.bottom > height - 4;
    // What reaches the edge without a colour is the paper around the plan.
    if (size < 0.003 || (edge && !area.number) || size > 0.7) continue;
    // Measures drawn into an area would cut slits into it.
    const own = new Uint8Array(count);
    for (const at of area.part) own[at] = 1;
    const beside = squares(own, width, height);
    const wider = squares(mask(width, height, (x, y) => beside(x, y, 4)[0] > 0), width, height);
    const filled = withoutThin(mask(width, height, (x, y) => { const [sum, all] = wider(x, y, 4); return sum === all; }), width, height, 4);
    const whole = [...connected(filled, width, height, false)].sort((a, b) => b.part.length - a.part.length)[0];
    if (!whole) continue;
    const { corners, full, long, wide } = outlineOf(whole, width, height);
    const [red, green, blue] = area.sums.map((sum) => sum / Math.max(1, area.sums[3]));
    const cool = blue > red * 1.003 && !area.number;
    const kind = area.number === 1 ? "house" : area.number === 2 ? "bed" : area.number === 3 ? (size > 0.08 ? "lawn" : "bed")
      : area.number === 4 ? (full > 0.86 ? "pool" : "pond") : cool && size > 0.03 ? "lawn" : long && !wide ? "path" : "patio";
    const shares = corners.map(([x, y]) => [x / width, y / height]);
    if (possible(shares)) found.push({ kind, corners: shares, size });
  }
  found.sort((a, b) => b.size - a.size);
  // A small area in the colour of water is a lawn only next to a large one.
  const lawns = found.filter(({ kind }) => kind === "lawn");
  if (lawns.length && lawns[0].size <= 0.08) for (const one of lawns) one.kind = "pond";
  nameBuildings(found);
  // The way to the garage is what borders most on it.
  const beside = (one) => {
    const box = around(one.corners);
    let sum = 0;
    for (const other of found) {
      if (other.kind !== "garage") continue;
      const [left, top, right, bottom] = around(other.corners);
      for (let step = 0.02; step < 1; step += 0.04) {
        const [x, y] = [left + (right - left) * step, top + (bottom - top) * step];
        for (const place of [[x, top - 0.025], [x, bottom + 0.025], [left - 0.025, y], [right + 0.025, y]]) if (inside({ box, corners: one.corners }, place)) sum += 1;
      }
    }
    return sum;
  };
  const drive = found.filter((one) => ["patio", "path"].includes(one.kind) && beside(one)).sort((a, b) => beside(b) - beside(a))[0];
  if (drive) drive.kind = "drive";
  // Without any colour it could be anything, such as a sheet with writing.
  return found.some(({ kind }) => !["patio", "path"].includes(kind)) ? found.slice(0, 40) : [];
}

/** What can be made out on a picture of a garden from above: its kind and its shape, the largest first. */
function findGarden({ data, width, height }) {
  const count = width * height;
  // A little blurred, so that leaves, gravel and noise count as what they belong to.
  const smooth = [0, 1, 2].map((channel) => {
    const values = new Float32Array(count);
    for (let at = 0; at < count; at += 1) values[at] = data[at * 4 + channel];
    return squares(values, width, height);
  });
  const colour = (x, y) => smooth.map((sums) => { const [sum, places] = sums(x, y, 1); return sum / places; });
  const grounds = new Array(count);
  const lights = [];
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      const [red, green, blue] = colour(x, y);
      grounds[y * width + x] = groundOf(red, green, blue);
      if (grounds[y * width + x] === "green") lights.push(green);
    }
  }
  const lawn = lights.sort((a, b) => a - b)[Math.floor(lights.length * 0.65)] || 0;
  const parts = (spots) => [...connected(spots, width, height, false)];
  // Close small gaps, such as joints and shadows, and drop what is thin.
  const tidy = (spots, reach) => {
    const near = squares(spots, width, height);
    const wide = mask(width, height, (x, y) => near(x, y, reach)[0] > 0);
    const full = squares(wide, width, height);
    return withoutThin(mask(width, height, (x, y) => { const [sum, places] = full(x, y, reach); return sum === places; }), width, height, 2);
  };
  const found = [];
  for (const ground of ["water", "roof", "stone", "grey", "soil"]) {
    for (const part of parts(tidy(mask(width, height, (x, y) => grounds[y * width + x] === ground), 2))) {
      const size = part.part.length / count;
      // Much blue along the upper edge is the sky: this is no picture from above.
      if (ground === "water" && part.top <= 2 && part.right - part.left > 0.6 * width) return [];
      if (size < 0.004 || size > 0.7) continue;
      const line = lineAround(part, width, height);
      let off = 0.008 * Math.max(width, height);
      let corners = simpler(line, off);
      while (corners.length > 20) { off *= 1.3; corners = simpler(line, off); }
      // With what lies on it, such as a table on the patio.
      const covered = wallsOf(line).reduce((sum, [a, b]) => sum + a[0] * b[1] - b[0] * a[1], 0) / 2;
      const full = covered / ((part.right - part.left + 1) * (part.bottom - part.top + 1));
      const round = wallsOf(corners).reduce((sum, [a, b]) => sum + Math.hypot(b[0] - a[0], b[1] - a[1]), 0);
      const long = round ** 2 / 4 / covered > 7.5;
      const wide = 2 * covered / round > 0.07 * Math.max(width, height);
      const edge = part.left <= 2 || part.top <= 2 || part.right >= width - 3 || part.bottom >= height - 3;
      const boxed = full > 0.86;
      if (boxed) corners = [[part.left, part.top], [part.right + 1, part.top], [part.right + 1, part.bottom + 1], [part.left, part.bottom + 1]];
      // Bare earth has a clear shape only where somebody dug a bed; the rest is shadow and leaves.
      if (ground === "soil" && (full < 0.75 || size > 0.2)) continue;
      const kind = ground === "soil" ? "bed" : ground === "water" ? (boxed ? "pool" : "pond") : ground === "roof" ? "house" : ground === "grey" && edge && (wide || !long) ? "drive" : long ? "path" : "patio";
      // A pool has soft corners, a pond or a winding path no corners at all.
      const bend = kind === "pool" ? 0.15 * Math.min(part.right - part.left, part.bottom - part.top) : boxed || !["pond", "path"].includes(kind) ? 0 : height;
      corners = corners.map(([x, y]) => [x / width, y / height, ...(bend ? [bend / height] : [])]);
      if (possible(corners)) found.push({ kind, corners, size, grey: ground === "grey" });
    }
  }
  // A grey roof can only be told from paving by its size.
  if (!found.some(({ kind }) => kind === "house")) {
    const roof = found.filter(({ grey, kind, size }) => grey && kind !== "path" && size > 0.07).sort((a, b) => b.size - a.size)[0];
    if (roof) roof.kind = "house";
  }
  found.sort((a, b) => b.size - a.size);
  // Solar panels are no pool, and a parasol is no patio of its own.
  const middle = ({ corners }) => { const box = around(corners); return [(box[0] + box[2]) / 2, (box[1] + box[3]) / 2]; };
  const areas = found.filter((one, at) => !found.slice(0, at).some((other) => (other.kind === "house" || other.kind === one.kind)
    && inside({ box: around(other.corners), corners: other.corners }, middle(one)))).slice(0, 16);
  nameBuildings(areas);
  // Trees are darker than the lawn. Light leaves in the middle of one belong to it.
  const dark = mask(width, height, (x, y) => grounds[y * width + x] === "green" && colour(x, y)[1] < lawn * 0.83);
  for (const { part, left, right, top, bottom } of parts(mask(width, height, (x, y) => !dark[y * width + x]))) {
    if (part.length < 0.01 * count && left > 0 && top > 0 && right < width - 1 && bottom < height - 1) for (const at of part) dark[at] = 1;
  }
  const trees = circles(withoutThin(dark, width, height, 2), width, height, 0.018 * Math.max(width, height), 24);
  for (const [x, y, reach] of trees) {
    const box = [Math.max(0, x - reach) / width, Math.max(0, y - reach) / height, Math.min(width, x + reach) / width, Math.min(height, y + reach) / height];
    const corners = cornersOf({ box }).map((corner) => [...corner, reach / height]);
    if (possible(corners)) areas.push({ kind: "tree", corners, size: 0 });
  }
  return areas;
}

/** The pixels of a picture, with the longer side brought to a size. */
function pixelsOf(picture, side, [left, top, right, bottom] = [0, 0, 1, 1]) {
  const [whole, high] = [picture.naturalWidth || picture.width, picture.naturalHeight || picture.height];
  const [width, height] = [(right - left) * whole, (bottom - top) * high];
  const scale = side / Math.max(width, height);
  const canvas = el("canvas", { width: Math.max(1, Math.round(width * scale)), height: Math.max(1, Math.round(height * scale)) });
  const context = canvas.getContext("2d");
  context.imageSmoothingQuality = "high";
  context.drawImage(picture, left * whole, top * high, width, height, 0, 0, canvas.width, canvas.height);
  return context.getImageData(0, 0, canvas.width, canvas.height);
}

/** The pixels of a plan; one with light lines on black, as drawing programs show it, is turned round and keeps its hues. */
function planPixels(...of) {
  const pixels = pixelsOf(...of);
  const { data } = pixels;
  let black = 0;
  for (let at = 0; at < data.length; at += 4) if (Math.max(data[at], data[at + 1], data[at + 2]) < 50) black += 4;
  if (black < 0.6 * data.length) return pixels;
  for (let at = 0; at < data.length; at += 4) {
    const turn = 255 - Math.max(data[at], data[at + 1], data[at + 2]) - Math.min(data[at], data[at + 1], data[at + 2]);
    for (let part = at; part < at + 3; part += 1) data[part] += turn;
  }
  return pixels;
}

/** The areas of a garden, whether the picture is a photo from above or a drawing on paper. */
function gardenIn(picture) {
  const pixels = pixelsOf(picture, SEEN_DRAWING);
  let paper = 0;
  for (let at = 0; at < pixels.data.length; at += 4) if (Math.min(pixels.data[at], pixels.data[at + 1], pixels.data[at + 2]) > 224) paper += 1;
  const drawn = paper * 4 > 0.35 * pixels.data.length ? findDrawn(pixels) : [];
  return drawn.length ? drawn : findGarden(pixelsOf(picture, SEEN_GARDEN));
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
  const [small, large] = [boxArea(one), boxArea(other)].sort((a, b) => a - b);
  // A small room may lie on a large one, like a toilet in a hall that was found as one room.
  return width * height / small >= 0.25 && small / large > 0.5;
}

/** The nearest of some lines, if one is near enough. */
const nearest = (line, lines, reach) => lines.filter((other) => Math.abs(other - line) <= reach)
  .sort((a, b) => Math.abs(a - line) - Math.abs(b - line))[0] ?? line;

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

/** What was open when somebody went to set the password; the page is built anew afterwards. */
let leftFor = null;

class OpusFloorPlanPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    // By gateway: its devices and its floors.
    this._gateways = null;
    // What was on the screen last, and when something was put onto the plan.
    this._shown = null;
    this._fresh = null;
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
    // The chosen wall ("w2") or corner ("c2") of that room.
    this._piece = null;
    this._basis = "last";
    this._names = false;
    // Whether the plan is about the reception; the house dashboard is not.
    this._strengths = true;
    // Classes for what only the house dashboard shows.
    this._tones = [];
    this._zoom = 0;
    // The room that fills the plan, and where the last one was on the screen.
    this._open = null;
    this._from = null;
    // By gateway: which buttons control which outputs.
    this._choices = new Map();
    // What is being linked in the plan; null while it is only looked at.
    this._link = null;
    // Whether all floors are shown at once, and the full room whose devices are listed there.
    this._house = false;
    this._listed = null;
    // The sign of an electrical plan that is chosen, and the PDF whose pages are being chosen.
    this._sign = null;
    // The window or door that is chosen, and what the next tap draws.
    this._pane = null;
    this._drawingNow = null;
    this._sheets = null;
    // The settings of the chosen device while they are read, changed or written.
    this._tune = null;
    this._asking = null;
    // Whether another floor is being added.
    this._adding = false;
    // Floors whose rooms were changed since; true for one that had none before.
    this._drawn = new Map();
    /** Devices whose room somebody does not want to tell now. */
    this._notNow = new Set();
    // Gardens whose areas the page made out itself.
    this._recognised = new Set();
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
    if (hass.states !== this._states) {
      const before = this._states;
      this._states = hass.states;
      this._showLive();
      this._showNews(before);
      // Not under somebody's finger, and not while something is being typed.
      if (this._frame && !this._dragging && !["input", "select"].includes(this.shadowRoot.activeElement?.localName) && this._heatNow() !== this._heatDrawn) this._render();
    }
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
    // Back from setting the password: everything is as it was left.
    if (leftFor && Date.now() - leftFor.time < 15 * 60000) Object.assign(this, leftFor.state);
    leftFor = null;
    this._start();
  }

  disconnectedCallback() {
    this._started = false;
    this._resized?.disconnect();
    Promise.resolve(this._following?.stop?.()).catch(() => {});
    this._following = this._job = null;
    // A job goes on without the page; what it did shows in the lines.
    this._stopLinking();
    this._stopTuning();
    this._reading += 1;
    clearTimeout(this._timer);
    for (const picture of this._pictures.values()) if (picture.url) URL.revokeObjectURL(picture.url);
    this._pictures.clear();
  }

  _start() {
    if (this._started || !this._hass || !this.isConnected) return;
    this._started = true;
    // How much room there is decides which rooms are too full.
    this._resized ??= new ResizeObserver(() => {
      if (this._drawnFor && Math.abs(this._content.clientWidth - this._drawnFor) > 24 && !this._dragging
        // While editing only when the cards move beside the plan or below it, as on a tablet that is turned.
        && (!this._editing || this._small || this._wide !== this._content.classList.contains("wide"))) this._render();
    });
    this._resized.observe(this);
    this._followJobs();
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
  _anchor(href, props, text) {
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
    this._fetching = true;
    let wait = REFRESH_MS;
    const days = this._send({ type: COMMAND_DAYS }).then((answer) => answer, (err) => { if (err?.code !== "unknown_command") tell(err); return null; });
    try {
      const [plans, devices] = await Promise.all([this._send({ type: `${COMMAND}/get` }), this._send({ type: COMMAND_DEVICES })]);
      if (mine !== this._reading) return;
      this._linkModule = plans.link_module;
      this._trial = Boolean(plans.repeater_trial);
      this._dashboard = plans.house;
      this._gateways = plans.gateways.map((gateway) => {
        const known = devices.gateways.find((item) => item.entry_id === gateway.entry_id);
        return { ...gateway, title: known?.title || "", loaded: Boolean(known?.loaded), limits: known?.signal_limits,
          devices: (known?.devices || []).filter((device) => device.state === "known"
            || (device.state === "deleted" && !device.id.startsWith("…"))).concat(this._radioOnly(known?.devices)) };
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
    this._fetching = false;
    this._daysFailed = answer === null;
    if (answer) this._days = new Map(answer.gateways.map((gateway) => [gateway.entry_id,
      new Map(gateway.devices.map((device) => [device.device_id.toUpperCase(), device]))]));
    // Not under somebody's finger, and not while a name is being typed.
    const typed = this.shadowRoot.activeElement;
    if (this._dragging) this._stale = true;
    else if (typed?._was === undefined || typed.value === typed._was) this._render();
    this._timer = setTimeout(() => this._read(), wait);
    // Back from the page “Backup”: the rules for linking are not there yet, nor whether a password is set.
    if (this._link && !this._choices.has(this._gateway?.entry_id)) {
      this._loadLinks();
      this._lookForPassword();
    }
  }

  /** Wall switches and sensors that the gateway does not list; links of other devices name them. */
  _radioOnly(devices = []) {
    return devices.filter(({ state, kind }) => ["unknown", "named"].includes(state) && ["button", "sensor"].includes(kind))
      .map((device) => ({ ...device, id: device.key, state: "radio",
        name: device.name || this._fill(device.kind === "button" ? this._texts.radio_switch : this._texts.radio_sensor, { id: device.id }) }));
  }

  get _gateway() {
    return this._gateways?.find((gateway) => gateway.entry_id === this._entry) || this._gateways?.[0];
  }

  /** Whether the plan that is shown is one of the garden. */
  get _outside() {
    return isOutside(this._floor?.name || "");
  }

  /** A garden has areas where a house has rooms. */
  get _roomTexts() {
    const { rooms, areas } = this._texts;
    return this._outside ? { ...rooms, ...areas } : rooms;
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
    const devices = this._gateway.devices.filter((device) => device.state !== "deleted" && !placed.has(device.id.toUpperCase()))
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
        this._anchor(this._url(tab === "links" ? "devices" : tab, rest) || "#", tab === "floor-plan" ? { "aria-current": "page" } : {}, text));
    this._files = el("input", { type: "file", accept: "image/*,application/pdf,.pdf", hidden: true, onchange: () => {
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

  /** Whether the cards fit beside the plan. The page counts, not the window: the menu of Home Assistant takes its share. */
  get _wide() {
    return this._content.clientWidth >= 700;
  }

  /** Too small to change a plan with a finger: a phone, also when it is turned, or a narrow window. */
  get _small() {
    const width = this._content.clientWidth;
    return width > 0 && Math.min(width, window.screen.width, window.screen.height) < 560;
  }

  /** What the cards beside the plan take of its width. */
  get _besideWidth() {
    return this._wide ? Math.min(320, Math.max(250, this._content.clientWidth * 0.34)) + 16 : 0;
  }

  /** How tall the plan may get. */
  get _tall() {
    return Math.max(this._fitted ? 260 : 380, window.innerHeight - (this._fitted || 350));
  }

  /** While editing beside the cards, the plan takes what is left of the window. True if it has to be drawn again. */
  _fit() {
    const wide = this._wide;
    this._content.classList.toggle("wide", wide);
    this._main.classList.toggle("editing", Boolean(wide && this._editing && this._content.querySelector(".work")));
    const work = this._content.querySelector(".work");
    let fitted = null;
    if (work && wide) {
      const top = this._main.getBoundingClientRect().top;
      const over = this._main.offsetTop - top;
      this._main.style.setProperty("--work-top", `${Math.round(work.getBoundingClientRect().top + over)}px`);
      if (this._editing && this._frame) {
        const looks = this._frame.nextElementSibling?.offsetHeight || 0;
        fitted = Math.round(this._frame.getBoundingClientRect().top + over + looks + 34);
        // A longer hint above the plan makes it smaller once, not back and forth.
        if (this._fitted) fitted = Math.max(fitted, this._fitted);
      }
    }
    if (fitted === (this._fitted ?? null)) return false;
    this._fitted = fitted;
    for (const [name, value] of [["--away", fitted], ["--least", fitted && 260]]) {
      if (value) this._main.style.setProperty(name, `${value}px`);
      else this._main.style.removeProperty(name);
    }
    return Boolean(this._frame);
  }

  _render() {
    const texts = this._texts;
    if (!this._gateways) {
      this._content.replaceChildren(el("p", { className: "muted", role: "status" }, this._lost ? texts.failed : texts.loading));
      return;
    }
    // A window that became too small: what was changed is saved, and the plan can still be read.
    if (this._small && (this._editing || this._adding) && !this._leaving) {
      this._leaving = true;
      this._leave();
      this._leaving = false;
    }
    // A new plan can arrive while the whole house is looked at; only a single plan can be changed.
    if (this._editing) this._house = false;
    if (this._room === null) this._denting = false;
    if (this._denting !== "join") this._joinNote = false;
    // Drawn anew, but what was in use stays as it was.
    const active = this.shadowRoot.activeElement;
    const focus = active?.dataset.focus;
    const range = active?.localName === "input" ? [active.selectionStart, active.selectionEnd] : null;
    const { scrollLeft = 0, scrollTop = 0 } = this._frame || {};
    const listTop = this._list?.scrollTop || 0;
    // The cards beside the plan stay where they were, unless they are about something else now.
    const cards = () => this._content.querySelector(".work > .side, .work > .card");
    const about = `${this._editing} ${this._mode} ${this._room} ${this._editing || this._selected} ${this._floorId}`;
    const cardTop = about === this._about ? cards()?.scrollTop || 0 : 0;
    this._about = about;
    this._frame = this._list = null;
    this._content.replaceChildren(...this._parts());
    if (this._fit()) {
      this._frame = this._list = null;
      this._content.replaceChildren(...this._parts());
    }
    if (cardTop && cards()) cards().scrollTop = cardTop;
    if (this._frame) { this._frame.scrollLeft = scrollLeft; this._frame.scrollTop = scrollTop; }
    if (this._opening) this._toDevices();
    this._opening = false;
    // On a phone the rows of plans are wider than the screen: the chosen one stays in view.
    for (const row of this._content.querySelectorAll(".floors-row")) {
      const chosen = row.querySelector("[aria-pressed='true']");
      if (chosen) row.scrollLeft = chosen.offsetLeft - row.offsetLeft - (row.clientWidth - chosen.offsetWidth) / 2;
    }
    if (this._list) this._list.scrollTop = listTop;
    this._grow();
    if (this._outside && this._frame && !this._house) {
      // Around a small area there is only lawn: its name may be wider than itself.
      for (const label of this._frame.querySelectorAll(".label:not(.middle)")) {
        if (label.scrollWidth <= label.clientWidth) continue;
        label.style.left = `${(label.offsetLeft + label.offsetWidth / 2) / label.offsetParent.clientWidth * 100}%`;
        label.classList.add("wide");
      }
    }
    this._heatDrawn = this._heatNow();
    this._showLive(true);
    this._enter();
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
        this._stopLinking();
        this._floorId = this._open = this._selected = this._listed = null;
        this._house = false;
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
    if (this._busy === "pdf") parts.push(el("p", { role: "status" }, texts.pages.reading));
    if (this._busy === "picture") parts.push(el("p", { role: "status" }, texts.saving_picture));
    if (this._busy === "file") parts.push(el("p", { role: "status" }, texts.files.working));
    if (this._busy === "looking") parts.push(el("p", { role: "status" }, this._roomTexts.looking));
    if (this._sheets) return [...parts, this._sheetsCard()];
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
    if (this._small) return el("div", { className: "card empty" }, el("h2", {}, empty.title), el("p", {}, this._texts.small_empty));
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
      this._farther();
      this._finishRooms();
      this._floorId = floor.id;
      this._sign = null;
      this._adding = this._house = false;
      this._forgetNew();
      this._asking = this._room = this._open = this._listed = null;
      // What is being placed can go to any floor, and a link too.
      if (!this._editing && !this._link) this._selected = null;
      this._render();
    };
    const add = this._button("chip", "mdi:plus", texts.add_floor, () => {
      this._finishRooms();
      this._adding = true;
      this._stopLinking();
      this._selected = this._room = this._asking = null;
      this._render();
    }, { disabled: Boolean(this._busy), "aria-pressed": String(Boolean(this._adding)) });
    add.dataset.focus = "add";
    const floors = this._gateway.floors;
    const all = floors.filter((floor) => floor.unit === unit);
    const house = this._button("chip", "mdi:layers-triple-outline", texts.house, () => this._showHouse(), { "aria-pressed": String(this._house && !this._adding) });
    house.dataset.focus = "house";
    return el("div", { className: "plans" },
      // The apartments only show once there is more than one.
      units.length > 1 && el("div", { className: "row floors-row units", role: "group", "aria-label": texts.units }, ...units.map((name) => {
        const node = this._button("chip", "mdi:home-outline", name || texts.main_unit, () => {
          const house = this._house;
          go(floors.find((floor) => floor.unit === name))();
          if (house && floors.filter((floor) => floor.unit === name).length > 1) this._showHouse();
        },
          { "aria-pressed": String(name === unit) });
        node.dataset.focus = `unit ${name}`;
        return node;
      })),
      el("div", { className: "row floors-row", role: "group", "aria-label": texts.floors },
        all.length > 1 && house, ...all.map((floor) => {
          const node = this._button("chip", isOutside(floor.name) ? "mdi:tree-outline" : null, floor.name, go(floor), { "aria-pressed": String(!this._adding && !this._house && floor === this._floor) });
          node.dataset.focus = `floor ${floor.id}`;
          return node;
        }), !this._small && add));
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
          this._house = false;
          this._stopLinking();
          this._selected = this._error = null;
          const { rooms, name: plan } = this._floor;
          this._mode = (!rooms.length && !isOutside(plan)) || rooms.some(({ name }) => UNNAMED.test(name)) ? "rooms" : "devices";
          if (this._mode === "rooms") this._open = null;
        }
        this._render();
      });
    edit.dataset.focus = "edit";
    const mode = (name) => {
      const node = this._button("", null, name === "rooms" && this._outside ? texts.areas.mode : texts.modes[name], () => this._setMode(name), { "aria-pressed": String(this._mode === name) });
      node.dataset.focus = `mode ${name}`;
      return node;
    };
    return el("div", { className: "row spread tools" }, this._editing
      ? el("div", { className: "views", role: "group", "aria-label": texts.modes.label }, mode("rooms"), mode("devices"), mode("plan"))
      : el("div", { className: "views", role: "group", "aria-label": texts.basis.label }, choose("last"), choose("days")), !this._small && edit);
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
    if (this._house) return el("div", { className: "row" }, names);
    const floor = this._floor;
    const picture = floor.image && floor.rooms.length > 0 && !rooming && this._button("chip", "mdi:image-outline", texts.picture,
      () => this._saveRooms(floor, floor.rooms, !floor.image_hidden), { "aria-pressed": String(!floor.image_hidden) });
    if (picture) picture.dataset.focus = "picture";
    return el("div", { className: "row" }, zoom(-1, "mdi:magnify-minus-outline", texts.zoom_out), zoom(1, "mdi:magnify-plus-outline", texts.zoom_in),
      !rooming && names, picture);
  }

  /** Undo the zoom that a small room was given to work on it. */
  _farther() {
    if (this._before !== undefined) this._zoom = this._before;
    this._before = undefined;
  }

  _setMode(mode) {
    this._farther();
    if (mode !== "rooms") this._finishRooms();
    else this._open = null;
    this._mode = mode;
    this._selected = this._room = this._asking = this._sign = this._pane = this._drawingNow = null;
    this._render();
  }

  /** Show the new rooms on their own and put the devices into them. */
  _finishRooms() {
    const floor = this._floor;
    if (!this._editing || this._mode !== "rooms" || !this._drawn.has(floor?.id)) return;
    const first = this._drawn.get(floor.id);
    this._drawn.delete(floor.id);
    if (!floor.rooms.length) return;
    // The photo of a garden shows more than a few areas drawn by hand.
    if (first && floor.image && (!this._outside || this._recognised.has(floor.id))) {
      this._saveRooms(floor, floor.rooms, true);
      this._drawn.delete(floor.id);
    }
    if (this._gateway.loaded) this._fillRooms();
  }

  _leave() {
    this._movedBack = null;
    this._farther();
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
    this._before = undefined;
    this._render();
    this._frame.scrollLeft = at[0] * this._frame.scrollWidth - this._frame.clientWidth / 2;
    this._frame.scrollTop = at[1] * this._frame.scrollHeight - this._frame.clientHeight / 2;
  }

  // -- the plan -------------------------------------------------------------------

  _work() {
    const texts = this._texts;
    const waiting = this._gateway.loaded ? this._waiting.filter((device) => device.id !== GATEWAY).length : 0;
    const stage = el("div", { className: "stage" }, this._editing && (this._mode !== "plan" || this._selected !== null) && this._prompt(), !this._house && this._crumb(), this._house ? this._houseDrawing() : this._drawing(), this._looks(),
      !this._editing && this._legend(),
      !this._editing && waiting > 0 && el("p", { className: "muted" },
        waiting === 1 ? texts.waiting_one : this._fill(texts.waiting, { number: waiting })),
      this._small && el("p", { className: "muted" }, texts.small),
      this._basis === "days" && this._daysFailed && el("p", { role: "status" }, texts.days_failed),
      ...(this._editing ? [] : texts.notes).map((note) => el("p", { className: "muted" }, note)));
    const drawing = this._editing && this._mode === "rooms" && this._room !== null;
    const main = this._editing ? !this._wide && (drawing ? this._roomCard() : this._signCard()) : this._link ? this._linkCard() : this._tuneCard() || this._facts();
    const list = this._house && !this._editing && this._listedCard();
    const card = list ? el("div", { className: "side" }, list, main) : main;
    // On a phone the card is right under the plan.
    if (card && !this._wide) stage.children[[...stage.children].indexOf(this._frame) + 1].after(card);
    return el("div", { className: `work${this._editing ? " editing" : card && this._wide ? " beside" : ""}` }, stage,
      this._editing ? this._side() : this._wide && card);
  }

  /** Rooms with the same name are one; those without a name each stand alone. */
  _keyOf(floor, room) {
    return room.name || `#${floor.rooms.indexOf(room)}`;
  }

  /** The room at a place; a small one may lie on a large one. */
  _roomAt(floor, at) {
    const there = floor.rooms.filter((room) => inside(room, at) && !(isTree(room) && isOutside(floor.name)));
    return there.length ? this._keyOf(floor, there.reduce((a, b) => (area(b) < area(a) ? b : a))) : null;
  }

  _inRoom(floor, key) {
    return Object.keys(floor.places).filter((id) => id !== GATEWAY && this._roomAt(floor, floor.places[id]) === key);
  }

  /** The parts of the open room; none if the whole floor is shown. */
  _opened(floor) {
    return this._open === null ? [] : floor.rooms.filter((room) => this._keyOf(floor, room) === this._open);
  }

  /** Where an open room is wider than the screen, its devices come first, not what is around it. */
  _toDevices() {
    const frame = this._frame;
    if (!frame || frame.scrollWidth <= frame.clientWidth + 1) return;
    const { left } = frame.getBoundingClientRect();
    const { places } = this._floor;
    const inside = [...frame.querySelectorAll(".mark")].filter(({ dataset }) => this._roomAt(this._floor, places[dataset.focus.slice(5)]) === this._open);
    const sides = inside.flatMap((mark) => [...mark.querySelectorAll(".dot, .tag")]).map((node) => node.getBoundingClientRect()).map((box) => [box.left - left + frame.scrollLeft, box.right - left + frame.scrollLeft]);
    if (!sides.length) return;
    const [from, to] = [Math.min(...sides.map(([start]) => start)), Math.max(...sides.map(([, end]) => end))];
    // In the middle, or from the first device on if not all of them fit.
    frame.scrollLeft = Math.min(from - 8, (from + to - frame.clientWidth) / 2);
  }

  /** Let a room grow until it fills the plan; null shows the whole floor again. */
  _openRoom(key) {
    const about = key ?? this._open;
    const parts = this._floor.rooms.filter((room) => this._keyOf(this._floor, room) === about);
    const paper = this._frame.querySelector(".paper").getBoundingClientRect();
    this._from = parts.length ? { parts, seen: this._onScreen(parts, paper) } : null;
    this._open = key;
    this._opening = key !== null;
    this._zoom = 0;
    this._render();
    this.shadowRoot.querySelector(key === null ? `[data-focus="crowd ${CSS.escape(about)}"]` : "[data-focus=whole]")?.focus({ preventScroll: true });
  }

  _onScreen(parts, paper) {
    const edge = (wall, pick) => pick(...parts.map(({ box }) => box[wall]));
    const left = edge(0, Math.min);
    return { left: paper.left + left * paper.width, top: paper.top + edge(1, Math.min) * paper.height, width: (edge(2, Math.max) - left) * paper.width };
  }

  /** The room moves from where it was to where it is now. */
  _grow() {
    const from = this._from;
    this._from = null;
    const node = this._frame?.querySelector(".paper");
    if (!from || !node || isCalm()) return;
    const paper = node.getBoundingClientRect();
    const now = this._onScreen(from.parts, paper);
    const scale = from.seen.width / now.width;
    if (!Number.isFinite(scale) || scale <= 0) return;
    const [x, y] = [from.seen.left - paper.left - scale * (now.left - paper.left), from.seen.top - paper.top - scale * (now.top - paper.top)];
    node.animate([{ transformOrigin: "0 0", transform: `translate(${x}px, ${y}px) scale(${scale})` }, { transformOrigin: "0 0", transform: "none" }],
      { duration: 340, easing: "cubic-bezier(.2, .8, .2, 1)" });
  }

  /** A plan that is opened draws itself, what is put onto it pops up, and what is chosen nods. */
  _enter() {
    const floor = this._floor;
    const before = this._shown;
    if (this._house && this._frame) { this._raise(); return; }
    if (!this._frame || !floor) { this._shown = null; return; }
    const rooming = this._editing && this._mode === "rooms";
    const now = performance.now();
    const shown = { view: `${floor.id} ${rooming}`, rooms: floor.rooms.length, chosen: this._selected, card: `${this._selected} ${this._room} ${this._link?.step}`, start: -Infinity, nod: -Infinity, turn: -Infinity, ...(before && { start: before.start, nod: before.nod, turn: before.turn }) };
    this._shown = shown;
    // Rooms that were just made out appear one by one; those that are being changed stay calm.
    const fresh = before?.view !== shown.view;
    if (rooming ? !fresh && !before.rooms && shown.rooms > 1 : fresh) shown.start = now;
    if (before && !fresh && shown.chosen && shown.chosen !== before.chosen) shown.nod = now;
    if (before && shown.card !== before.card) shown.turn = now;
    if (isCalm()) return;
    const ease = "cubic-bezier(.2, .8, .2, 1)";
    // The page is drawn anew at any time: a movement then goes on where it was.
    const play = (node, since, frames, delay, duration) => {
      if (!node || now - since >= delay + duration) return null;
      const movement = node.animate(frames, { delay, duration, easing: ease, fill: "backwards" });
      movement.currentTime = now - since;
      return movement;
    };
    const paper = this._frame.querySelector(".paper");
    const all = (selector) => [...paper.querySelectorAll(selector)];
    const step = (nodes, most, whole) => Math.min(most, whole / Math.max(1, nodes.length));
    const appear = [{ opacity: 0 }, { opacity: 1 }];
    if (now - shown.start < 2000) {
      const drawing = paper.querySelector("svg");
      if (drawing && floor.rooms.length) {
        // First the lines, as with a pencil, then the areas.
        const [width, height] = sizeOf(this._ratio(floor));
        const pencil = svg("g", { class: "pencil" }, ...floor.rooms.map((room) => svg("path", { d: outline(room, width, height), pathLength: 1 })));
        const lines = [...pencil.children];
        drawing.append(pencil);
        lines.forEach((node, at) => play(node, shown.start, [{ strokeDashoffset: 1 }, { strokeDashoffset: 0 }], at * step(lines, 45, 300), 520));
        const gone = play(pencil, shown.start, [{ opacity: 1 }, { opacity: 0 }], 700, 350);
        if (gone) gone.onfinish = () => pencil.remove();
        else pencil.remove();
      }
      const areas = all(".home-walls, .garden > :not(defs, .ground), .over path");
      // A house as a whole: its walls lie below all of its rooms.
      areas.forEach((node, at) => play(node, shown.start, node.classList.contains("tree") ? [{ opacity: 0, scale: 0.4 }, { opacity: 1, scale: 1 }] : appear,
        260 + at * step(areas, 40, 350), 420));
      all("g.glow, .label").forEach((node) => play(node, shown.start, appear, 650, 500));
      const dots = all(".mark, .crowd");
      dots.forEach((node, at) => [...node.children].forEach((part) => play(part, shown.start,
        part.matches(".tag") ? appear : [{ opacity: 0, scale: 0.3 }, { opacity: 1, scale: 1.1, offset: 0.7 }, { opacity: 1, scale: 1 }], 600 + at * step(dots, 40, 450), 380)));
    }
    if (this._fresh !== null) all(".chosen path").forEach((node) => play(node, this._fresh, [{ opacity: 0, scale: 0.6 }, { opacity: 1, scale: 1.05, offset: 0.7 }, { opacity: 1, scale: 1 }], 0, 380));
    play(paper.querySelector(".mark[aria-pressed=true] .dot"), shown.nod, [{ scale: 1 }, { scale: 1.22, offset: 0.4 }, { scale: 1 }], 0, 360);
    play(this._content.querySelector(".side > .card"), shown.turn, [{ opacity: 0, translate: "0 10px" }, { opacity: 1, translate: "0 0" }], 0, 260);
  }

  /** The way back from an open room. */
  _crumb() {
    const texts = this._texts;
    const floor = this._floor;
    if (!this._opened(floor).length) return null;
    const back = this._button("btn", "mdi:arrow-left", texts.whole, () => this._openRoom(null));
    back.dataset.focus = "whole";
    const number = this._gateway.loaded ? this._inRoom(floor, this._open).length : 0;
    return el("div", { className: "crumb" }, back, el("h2", {}, this._open.startsWith("#") ? this._roomTexts.none : this._open),
      number > 0 && el("span", { className: "muted" }, number === 1 ? texts.crowd_one : this._fill(texts.crowd, { number })));
  }

  /** Full rooms with their devices, by room: too many to show them side by side. */
  /** Whether Home Assistant was told that the contact is at a door. */
  _shownAsDoor(id) {
    const live = this._gateway?.live?.[id];
    const own = live && this._hass?.states ? this._outputs().get(live.id)?.alarms || [] : [];
    return own.some((entity) => ["door", "garage_door"].includes(this._hass.states[entity]?.attributes.device_class));
  }

  _isDoor(id) {
    if (!["handle", "contact"].includes(this._kind(id)) || /fenster|window/i.test(this._nameOf(id))) return false;
    return DOOR.test(this._nameOf(id)) || this._shownAsDoor(id);
  }

  /** Tells whether a place beside the rooms is outdoors, or a space that they enclose, such as a room nobody drew. */
  _openAround(floor) {
    this._opens ??= new WeakMap();
    const ratio = this._ratio(floor);
    const key = JSON.stringify([ratio, floor.rooms]);
    const known = this._opens.get(floor);
    if (known?.key === key) return known.open;
    const box = around(floor.rooms.flatMap(({ box: [left, top, right, bottom] }) => [[left * ratio, top], [right * ratio, bottom]]));
    const [left, top] = [box[0] - 0.1, box[1] - 0.1];
    const cells = 72;
    const step = Math.max(box[2] - box[0], box[3] - box[1], 0.1) / cells + 0.2 / cells;
    // What is narrower than the gap between two rooms is no way out.
    const near = [[0, 0], [1, 0], [-1, 0], [0, 1], [0, -1]].map((way) => way.map((value) => value * JOIN_GAP * 0.6));
    const reached = new Uint8Array(cells * cells);
    const ways = [[0, 0]];
    while (ways.length) {
      const [column, row] = ways.pop();
      if (column < 0 || row < 0 || column >= cells || row >= cells || reached[row * cells + column]) continue;
      const [x, y] = [left + (column + 0.5) * step, top + (row + 0.5) * step];
      if (near.some(([across, down]) => floor.rooms.some((room) => inside(room, [(x + across) / ratio, y + down])))) continue;
      reached[row * cells + column] = 1;
      ways.push([column + 1, row], [column - 1, row], [column, row + 1], [column, row - 1]);
    }
    const open = ([x, y]) => {
      const [column, row] = [Math.floor((x - left) / step), Math.floor((y - top) / step)];
      for (const [across, down] of [[0, 0], [1, 0], [-1, 0], [0, 1], [0, -1]]) {
        const [u, v] = [column + across, row + down];
        if (u < 0 || v < 0 || u >= cells || v >= cells || reached[v * cells + u]) return true;
      }
      return false;
    };
    this._opens.set(floor, { key, open });
    return open;
  }

  /** The parts of the walls with nothing behind them, or those between two rooms; lengths count in heights of the sheet. */
  _outerWalls(floor, inner = false) {
    if (isOutside(floor.name) || !floor.rooms.length) return [];
    const ratio = this._ratio(floor);
    const box = around(floor.rooms.flatMap(({ box: [left, top, right, bottom] }) => [[left, top], [right, bottom]]));
    const big = Math.max((box[2] - box[0]) * ratio, box[3] - box[1]);
    const free = ([x, y]) => !floor.rooms.some((room) => inside(room, [x / ratio, y]));
    const open = this._openAround(floor);
    return floor.rooms.flatMap((room) => {
      const corners = cornersOf(room);
      return wallsOf(corners).flatMap(([a, b]) => {
        const way = [(b[0] - a[0]) * ratio, b[1] - a[1]];
        const long = Math.hypot(...way);
        if (long < 0.06 * big) return [];
        const along = way.map((value) => value / long);
        const out = [along[1], -along[0]];
        const at = (far) => [a[0] * ratio + along[0] * far, a[1] + along[1] * far];
        // A window stands in a straight wall, not in a round corner.
        const [first, last] = [(a[2] || 0) + 0.01 * big, long - (b[2] || 0) - 0.01 * big];
        const parts = [];
        const steps = 48;
        for (let step = 0; step < steps; step += 1) {
          const [from, to] = [step, step + 1].map((edge) => first + (last - first) * edge / steps);
          const [x, y] = at((from + to) / 2);
          // Between two rooms a gap may be left; behind it is still a room.
          const outer = [0.004, JOIN_GAP / 2, JOIN_GAP, 0.045, 0.06].every((off) => free([x + out[0] * off, y + out[1] * off]))
            && open([x + out[0] * 0.06, y + out[1] * 0.06]);
          if (to <= from || outer === inner) continue;
          const before = parts.at(-1);
          if (before && Math.abs(before[1] - from) < 1e-9) before[1] = to;
          else parts.push([from, to]);
        }
        return parts.filter(([from, to]) => to - from >= 0.06 * big)
          .map(([from, to]) => ({ key: this._keyOf(floor, room), from, long: to - from, along, out, big, start: at(from) }));
      });
    });
  }

  /** Where blinds, windows and doors are shown: in the outer wall of their room that is nearest. What is saved stays as it is. */
  _windows(floor) {
    this._windowsOf ??= new WeakMap();
    const blinds = Object.keys(floor.places).filter((id) => id !== GATEWAY && IN_WALL.has(this._kind(id))).sort();
    const key = JSON.stringify([floor.name, this._ratio(floor), floor.rooms, floor.openings, blinds.map((id) => [id, this._nameOf(id), this._isDoor(id)]), floor.places]);
    const known = this._windowsOf.get(floor);
    if (known?.key === key) return known.found;
    const found = new Map();
    this._windowsOf.set(floor, { key, found });
    const ratio = this._ratio(floor);
    // Windows and doors that are drawn; devices nearby belong to them.
    found.openings = (floor.openings || []).flatMap((one, index) => {
      const spot = this._inWall(floor, one.at, one.wide, one.kind);
      return spot ? [{ ...spot, index, kind: one.kind, devices: [] }] : [];
    });
    if (!blinds.length && !found.openings.length) return found;
    for (const id of blinds) {
      const at = floor.places[id];
      this._openingFor(floor, found.openings, id, this._roomAt(floor, at), at)?.devices.push(id);
    }
    for (const { at, turn, half, out, along, big, devices } of found.openings) {
      devices.forEach((id, number) => {
        const aside = (number - (devices.length - 1) / 2) * 0.075 * big;
        found.set(id, { at: [at[0] + along[0] * aside / ratio, at[1] + along[1] * aside], mid: at, turn, out, half, pane: true });
      });
    }
    // A door can also lead to the next room.
    const between = blinds.some((id) => this._isDoor(id)) ? this._outerWalls(floor, true).map((wall) => ({ ...wall, inner: true })) : [];
    const walls = [...this._outerWalls(floor), ...between].map((wall) => ({ ...wall, space: Math.max(1, Math.floor(wall.long / (0.075 * wall.big))), blinds: [] }));
    for (const id of blinds) {
      if (found.has(id)) continue;
      const at = floor.places[id];
      const room = this._roomAt(floor, at);
      const inside = this._isDoor(id) && !HOUSE_DOOR.test(this._nameOf(id));
      const near = walls.filter((wall) => wall.key === room && (inside || !wall.inner)).map((wall) => {
        const [x, y] = [at[0] * ratio - wall.start[0], at[1] - wall.start[1]];
        const far = Math.min(wall.long, Math.max(0, x * wall.along[0] + y * wall.along[1]));
        return { wall, far, off: Math.hypot(x - wall.along[0] * far, y - wall.along[1] * far) };
      }).filter(({ wall, off }) => !wall.inner || off < 0.06 * wall.big).sort((a, b) => a.off - b.off).find(({ wall }) => wall.blinds.length < wall.space);
      if (near) near.wall.blinds.push([near.far, id]);
    }
    for (const { long, along, out, big, start, blinds: own } of walls) {
      const each = Math.min(0.13 * big, long / (own.length || 1));
      own.sort((a, b) => a[0] - b[0]);
      // None covers its neighbour, and none hangs over the corner.
      const spots = own.map(([far]) => far);
      spots.forEach((far, at) => { spots[at] = Math.max(far, at ? spots[at - 1] + each : each / 2); });
      for (let at = spots.length - 1; at >= 0; at -= 1) spots[at] = Math.min(spots[at], at < spots.length - 1 ? spots[at + 1] - each : long - each / 2);
      own.forEach(([, id], at) => found.set(id, { at: [(start[0] + along[0] * spots[at]) / ratio, start[1] + along[1] * spots[at]],
        turn: Math.atan2(along[1], along[0]) * 180 / Math.PI, out, half: each * 0.46, pane: true }));
    }
    // What is right beside a window makes way for it.
    const big = walls[0]?.big;
    const empty = found.openings.filter(({ devices }) => !devices.length);
    for (const [id, [x, y]] of Object.entries(floor.places)) {
      if (found.has(id)) continue;
      const apart = (one, two) => Math.hypot((one[0] - two[0]) * ratio, one[1] - two[1]);
      const far = ({ at }) => apart(at, [x, y]);
      // Above the lower wall and below the upper one there are names in between.
      const space = ({ out }) => (Math.abs(out[1]) > 0.5 ? 0.1 : 0.08) * big;
      const [near] = [...[...found.values()].filter(({ pane }) => pane), ...empty].filter((one) => far(one) < space(one) * 0.95).sort((a, b) => far(a) - far(b));
      if (!near) continue;
      const { at, out } = near;
      const along = (x - at[0]) * ratio * -out[1] + (y - at[1]) * out[0];
      const others = [...Object.entries(floor.places).filter(([other]) => other !== id && !found.has(other)).map(([, place]) => place), ...[...found.values()].map((one) => one.at)];
      const room = this._roomAt(floor, [x, y]);
      // Straight into the room, or a little to the side where another device is.
      const spots = [0, 0.05, -0.05, 0.1, -0.1].map((side) => [at[0] * ratio - out[0] * space(near) - out[1] * (along + side * big), at[1] - out[1] * space(near) + out[0] * (along + side * big)])
        .map(([u, v]) => [share(u / ratio), share(v)]).filter((spot) => this._roomAt(floor, spot) === room)
        .map((spot) => [spot, Math.min(0.075 * big, ...others.map((other) => apart(other, spot)))]);
      if (spots.length) found.set(id, { at: spots.reduce((a, b) => (b[1] > a[1] + 1e-9 ? b : a))[0], up: out[1] > 0.5 });
    }
    return found;
  }

  /** The window or the door of a device, null for one that stands in the room. */
  _openingFor(floor, openings, id, room, at = null) {
    const ratio = this._ratio(floor);
    const cover = this._kind(id) === "cover";
    const door = this._isDoor(id);
    const outside = !door || HOUSE_DOOR.test(this._nameOf(id));
    // The door to the patio is often drawn like a window.
    const kinds = cover ? ["blind", "window", "door"] : door ? ["door", ...(outside ? ["window", "blind"] : [])] : ["window", "blind"];
    const far = (one) => (at ? Math.hypot((one.at[0] - at[0]) * ratio, one.at[1] - at[1]) / one.big : 0);
    const alike = (one) => one.devices.filter((other) => (this._kind(other) === "cover") === cover).length;
    return openings.filter((one) => one.rooms.has(room) && kinds.includes(one.kind) && !(outside && one.inner)
      // One window has one blind; a wide one can have two handles.
      && alike(one) < (cover || door || one.half * 2 < 0.15 * one.big ? 1 : 2) && far(one) < Math.max(0.15, one.half / one.big + 0.05))
      .sort((a, b) => alike(a) - alike(b) || far(a) + kinds.indexOf(a.kind) * 0.04 - far(b) - kinds.indexOf(b.kind) * 0.04)[0] || null;
  }

  _paneOf(floor, id) {
    const found = this._windows(floor).get(id);
    return found?.pane ? found : null;
  }

  /** Where a device is shown, which for a blind is its window. */
  _spotOf(floor, id) {
    return (floor.places[id] && this._windows(floor).get(id)?.at) || floor.places[id];
  }

  /** Whether a device usually hangs at a wall. Lamps and sensors can be anywhere, also a switch that is glued on. */
  _wallish(id) {
    const kind = this._kind(id);
    if (AT_WALL.has(kind)) return true;
    if (kind !== "switch") return false;
    if (/steckdose|socket|outlet/i.test(this._nameOf(id))) return true;
    // A switch that Home Assistant shows as a light is a lamp.
    const live = this._gateway.live?.[id];
    const outputs = (live && this._hass?.states && this._outputs().get(live.id)?.outputs) || [];
    return !outputs.some((entity) => entity.startsWith("light."));
  }

  /** A device that is let go near a wall lies against it; further away it stays where it is. */
  _toWall(floor, id, at) {
    if (!at || id === GATEWAY || !this._wallish(id)) return at;
    const ratio = this._ratio(floor);
    const room = this._roomAt(floor, at);
    const [near] = this._roomWalls(floor, room).map((wall) => {
      const [x, y] = [at[0] * ratio - wall.start[0], at[1] - wall.start[1]];
      const edge = Math.min(WALL_SIDE * wall.big, wall.long / 2);
      const far = Math.min(wall.long - edge, Math.max(edge, x * wall.along[0] + y * wall.along[1]));
      return { off: Math.hypot(x - wall.along[0] * far, y - wall.along[1] * far) / wall.big, at: this._behind(wall, far, ratio, WALL_SIDE) };
    }).sort((a, b) => a.off - b.off);
    return near && near.off < 0.075 && this._roomAt(floor, near.at) === room ? near.at : at;
  }

  _roomWalls(floor, room) {
    return room === null ? [] : [...this._outerWalls(floor), ...this._outerWalls(floor, true).map((wall) => ({ ...wall, inner: true }))].filter(({ key }) => key === room);
  }

  /** Free places along the walls of a room: the nearest one for a device that has a place, or one apart from the others. */
  _besideWall(floor, room, id) {
    const ratio = this._ratio(floor);
    const walls = this._roomWalls(floor, room);
    if (!walls.length) return null;
    const { big } = walls[0];
    const apart = (one, two) => Math.hypot((one[0] - two[0]) * ratio, one[1] - two[1]) / big;
    const all = Object.keys(floor.places).filter((other) => other !== id).map((other) => [other, this._spotOf(floor, other)]);
    const panes = all.filter(([other]) => this._paneOf(floor, other)).map(([, at]) => at);
    // Nothing hangs on a window or a door.
    panes.push(...this._windows(floor).openings.filter(({ devices }) => !devices.length).map(({ at }) => at));
    const others = [...all.map(([, at]) => at), ...panes];
    const box = roomyBox(floor.rooms.filter((one) => this._keyOf(floor, one) === room).reduce((a, b) => (area(b) > area(a) ? b : a)));
    const heats = ["valve", "heating"].includes(this._kind(id));
    const spots = walls.flatMap((wall) => {
      const steps = Math.max(1, Math.floor((wall.long - 2 * WALL_SIDE * big) / (0.03 * big)));
      return Array.from({ length: steps + 1 }, (_, step) => WALL_SIDE * big + step * (wall.long - 2 * WALL_SIDE * big) / steps)
        .map((far) => [wall, this._behind(wall, far, ratio, WALL_SIDE)]);
    }).filter(([, at]) => this._roomAt(floor, at) === room);
    const rated = spots.map(([wall, at]) => {
      const free = Math.min(1, ...others.map((other) => apart(other, at)), ...panes.map((other) => apart(other, at) - 0.015));
      if (free < 0.08) return null;
      // The name of the room is in its upper left corner.
      const named = (at[0] - box[0]) * ratio < 0.2 * big && at[1] - box[1] < 0.08 * big ? 0.3 : 0;
      // A radiator is at the outer wall, best near the window; a switch rather is not.
      const fits = heats ? (wall.inner ? 0.4 : 0) + Math.min(0.3, ...panes.map((other) => apart(other, at))) : wall.inner ? 0 : 0.08;
      return [at, named + fits - Math.min(0.2, free)];
    }).filter(Boolean);
    return rated.length ? rated.reduce((a, b) => (b[1] < a[1] - 1e-9 ? b : a))[0] : null;
  }

  /** Put all devices of a floor to where such devices usually are, each in the room where it is. */
  _arrangeAnew() {
    const floor = this._floor;
    const names = new Set(floor.rooms.map(({ name }) => name).filter(Boolean));
    const moved = Object.entries(floor.places).filter(([id]) => id !== GATEWAY);
    const devices = moved.map(([id, at]) => ({ id, name: this._nameOf(id), room: this._roomAt(floor, at) })).filter(({ room }) => names.has(room));
    for (const { id } of devices) delete floor.places[id];
    this._movedBack = { floor: floor.id, moved: moved.filter(([id]) => !floor.places[id]) };
    // The signs are for devices that have no place yet.
    this._fillRooms(floor, devices, []);
  }


  /** Arrange the devices of this plan anew with one tap, and back. */
  _wallsCard() {
    const texts = this._texts.walls;
    const floor = this._floor;
    const back = this._movedBack?.floor === floor.id && this._movedBack.moved.length > 0;
    if (!back && (isOutside(floor.name) || !Object.entries(floor.places).some(([id, at]) => id !== GATEWAY && typeof this._roomAt(floor, at) === "string" && !this._roomAt(floor, at).startsWith("#")))) return null;
    const button = back ? this._button("btn", "mdi:undo", texts.back, () => {
      for (const [id, at] of this._movedBack.moved) if (this._floor.places[id]) this._place(id, at);
      this._movedBack = null;
      this._render();
    }) : this._button("btn", "mdi:auto-fix", texts.start, () => this._arrangeAnew());
    button.dataset.focus = "walls";
    return el("div", { className: "card" }, el("p", { className: "muted" }, back ? texts.done : texts.text), el("div", {}, button));
  }

  /** The nearest place inside the house for a blind, a window or a door that was let go on the wall or in front of it. */
  _indoors(floor, id, at) {
    if (!IN_WALL.has(this._kind(id)) || this._roomAt(floor, at) !== null) return at;
    const ratio = this._ratio(floor);
    const [near] = this._outerWalls(floor).map((wall) => {
      const [x, y] = [at[0] * ratio - wall.start[0], at[1] - wall.start[1]];
      const far = Math.min(wall.long, Math.max(0, x * wall.along[0] + y * wall.along[1]));
      return { off: Math.hypot(x - wall.along[0] * far, y - wall.along[1] * far), at: this._behind(wall, far, ratio) };
    }).sort((a, b) => a.off - b.off);
    return near && near.off < 0.12 ? near.at : at;
  }

  /** A place in the room, just behind a wall. */
  _behind({ start, along, out, big }, far, ratio, deep = 0.03) {
    return [(start[0] + along[0] * far - out[0] * deep * big) / ratio, start[1] + along[1] * far - out[1] * deep * big].map(share);
  }

  /** Windows and doors, drawn into the walls. */
  _panes(floor, thick, width, height) {
    const windows = this._windows(floor);
    const free = windows.openings.filter(({ devices }) => !devices.length).map((one) => [null, one]);
    // The blind of a window lies over its sashes.
    const used = [...windows].filter(([, { pane }]) => pane).sort(([a], [b]) => (this._kind(a) === "cover") - (this._kind(b) === "cover"));
    return svg("g", { class: "windows" }, ...[...free, ...used].map(([id, { at: spot, mid, turn, half, kind: drawn }]) => {
      const at = mid || spot;
      const [wide, high] = [half * height, thick * 2.1];
      const kind = id === null ? { window: "sashes", blind: "blind", door: "doorway" }[drawn] : this._kind(id) === "cover" ? "blind" : this._isDoor(id) ? "doorway" : "sashes";
      const over = kind === "blind" && mid && used.some(([other, one]) => other !== id && one.mid === mid);
      const leaf = (x, long, props) => {
        const node = svg("path", { class: "leaf", d: `M${x} 0h${long}`, "stroke-width": thick * 0.7, ...props });
        node.style.transformOrigin = `${x}px 0`;
        return node;
      };
      const pane = svg("g", { class: `window ${kind}`, transform: `translate(${at[0] * width} ${at[1] * height}) rotate(${turn})`, ...(id === null ? {} : { "data-window": id }) },
        !over && svg("rect", { class: "glass", x: -wide, y: -thick * 1.6, width: wide * 2, height: high, rx: thick * 0.3, "stroke-width": thick * 0.3 }));
      if (kind === "blind") {
        const shutter = svg("rect", { class: "shutter", x: -wide, y: -thick * 1.6, width: wide * 2, height: high, rx: thick * 0.3 });
        shutter.style.transformOrigin = `${-wide}px 0`;
        // Without a device nobody knows how far it is down.
        if (id === null) shutter.style.transform = "scaleX(0)";
        pane.append(shutter, svg("path", { class: "sill", "stroke-width": thick * 0.3, d: `M${-wide} ${-thick * 0.55}H${wide}`, ...(id === null ? { class: "sill unknown", "stroke-dasharray": `${thick} ${thick * 0.6}` } : {}) }));
      } else if (kind === "doorway") {
        // The usual sign of a plan: the leaf and the way it takes.
        const [x, y] = [70, 0].map((degrees) => [Math.cos(degrees * Math.PI / 180), Math.sin(degrees * Math.PI / 180)]).map(([u, v]) => `${-wide + u * wide * 2} ${v * wide * 2}`);
        pane.append(svg("path", { class: "swing", "stroke-width": thick * 0.25, d: `M${y}A${wide * 2} ${wide * 2} 0 0 1 ${x}` }), leaf(-wide, wide * 2));
      } else pane.append(leaf(-wide, wide), leaf(wide, -wide, { class: "leaf right" }));
      return pane;
    }));
  }

  _crowds(floor, places, paperWidth, paperHeight, size) {
    const crowds = new Map();
    for (const key of new Set(floor.rooms.map((room) => this._keyOf(floor, room)))) {
      const ids = places.map(([id]) => id).filter((id) => id !== GATEWAY && this._roomAt(floor, floor.places[id]) === key
        // A blind is in the wall and leaves the room free; only a finger needs more space.
        && (this._small || !this._paneOf(floor, id)));
      const parts = floor.rooms.filter((room) => this._keyOf(floor, room) === key);
      const space = parts.reduce((sum, room) => sum + area(room), 0) * paperWidth * paperHeight;
      // On a phone also where a finger would hit two devices at once; the room shows them apart when it is tapped.
      const apart = this._house ? 40 : 48;
      const close = this._small && ids.some((id, at) => ids.slice(at + 1).some((other) => {
        const [a, b] = [this._spotOf(floor, id), this._spotOf(floor, other)];
        return Math.hypot((a[0] - b[0]) * paperWidth, (a[1] - b[1]) * paperHeight) < apart;
      }));
      if (close || ids.length >= CROWD && space / ids.length < (ROOMY * size) ** 2) crowds.set(key, { ids, parts });
    }
    return crowds;
  }

  /** The number of devices in a full room; a tap opens it. */
  _crowd(key, { ids, parts }, shown, ratio, glow, wide, down) {
    const texts = this._texts;
    const levels = ids.map((id) => this._signal(this._device(id)).level);
    const found = LEVELS.map((level) => [level, levels.filter((other) => other === level).length]).filter(([, number]) => number);
    let at = 0;
    const gap = found.length > 1 ? 1.2 : 0;
    const ring = found.flatMap(([level, number]) => {
      const [start, end] = [at, at += (number / ids.length) * 100];
      return [`var(${LEVEL_COLOURS[level]}) ${start}% ${end - gap}%`, ...(gap ? [`var(--card-background-color) ${end - gap}% ${end}%`] : [])];
    });
    const name = key.startsWith("#") ? this._roomTexts.none : key;
    const warm = ids.some((id) => this._heatOf(id)?.warm === true);
    const label = [name, this._fill(texts.crowd, { number: ids.length }), ...(warm ? [texts.heat.warm] : []), ...found.map(([level, number]) => `${number} ${texts.levels[level]}`)].join(", ");
    const node = el("button", { type: "button", className: "crowd", title: label, "aria-label": `${label}. ${this._outside ? texts.areas.open : texts.open_room}` },
      el("span", { className: "ring" }, el("span", { className: "count" }, String(ids.length), el("small", {}, texts.crowd_word))),
      warm && el("span", { className: "flame" }, icon("mdi:radiator")));
    node.firstChild.style.background = `conic-gradient(${ring.join(", ")})`;
    node.dataset.focus = `crowd ${key}`;
    node._ids = ids;
    // In the middle, unless a device that is shown is there.
    const box = roomyBox(parts.reduce((a, b) => (area(b) > area(a) ? b : a)));
    // Below the name of the room, as far as the room reaches.
    const half = Math.min(88, Math.max(46, wide * 0.105)) / 2;
    const least = box[1] + (Math.min(14, Math.max(5, wide * 0.014)) + Math.min(20, Math.max(11, wide * 0.023)) * 1.3 + half + 3) / down;
    const largest = parts.reduce((a, b) => (area(b) > area(a) ? b : a));
    const spot = (x, y) => {
      const at = [box[0] + (box[2] - box[0]) * x, box[1] + (box[3] - box[1]) * y];
      const lower = [at[0], Math.max(at[1], least)];
      return inside(largest, [lower[0], lower[1] + half * 0.8 / down]) ? lower : at;
    };
    const near = (one) => Math.min(...shown.map((other) => Math.hypot((other[0] - one[0]) * ratio, other[1] - one[1])), 0.2);
    const [x, y] = [spot(0.5, 0.55), spot(0.28, 0.6), spot(0.72, 0.6), spot(0.5, 0.75), spot(0.5, 0.35), spot(0.25, 0.75), spot(0.75, 0.75)]
      .reduce((a, b) => (near(b) > near(a) + 0.001 ? b : a));
    // One calm light for the room, in the colour that most of its devices have.
    const [most] = found.filter(([level]) => level !== "none").reduce((a, b) => (b[1] > a[1] ? b : a), [null, 0]);
    if (most) {
      const [width, height] = sizeOf(ratio);
      glow.append(svg("circle", { r: 230, fill: `url(#glow-${most})`, cx: x * width, cy: y * height, opacity: 0.75 }));
    }
    node.style.left = `${x * 100}%`;
    node.style.top = `${y * 100}%`;
    node.addEventListener("click", (event) => {
      event.stopPropagation();
      if (!this._house) { this._openRoom(key); return; }
      this._listed = { floor: this._gateway.floors.find(({ rooms }) => rooms.includes(parts[0]))?.id, key };
      this._render();
    });
    return node;
  }

  _drawing() {
    const texts = this._texts;
    const floor = this._floor;
    const whole = this._ratio(floor);
    const rooming = this._editing && this._mode === "rooms";
    const plain = floor.rooms.length > 0 && !rooming && (!floor.image || floor.image_hidden);
    // On its own the drawing fills the frame, whatever was around it in the picture.
    const opened = this._opened(floor);
    if (!opened.length) this._open = null;
    const [left, top, right, bottom] = opened.length ? this._around(opened, whole) : plain ? this._extent(floor) : [0, 0, 1, 1];
    const ratio = whole * (right - left) / (bottom - top);
    // On a phone an open room is as large as the names of its devices need; what does not fit is a swipe away.
    const fitting = Math.min((this._content.clientWidth || 800) - 2, this._tall * ratio);
    const spread = this._small && opened.length ? this._spread(floor, [left, top, right, bottom], fitting, fitting / ratio) : 1;
    const paper = el("div", { className: "paper" });
    this._setBox(paper, [-left, -top, 1 - left, 1 - top].map((line, wall) => line / (wall % 2 ? bottom - top : right - left)));
    const sheet = el("div", { className: "sheet", role: "group", "aria-label": this._fill(texts.plan_label, { name: floor.name }) }, paper);
    // A tall picture is not wider than what fits on the screen.
    sheet.style.width = `calc(min(100%, max(var(--least, 380px), 100vh - var(--away, 350px)) * ${ratio}) * ${ZOOMS[this._zoom] * spread})`;
    sheet.style.aspectRatio = String(ratio);
    if (floor.image && !plain) {
      const picture = this._picture(floor.image);
      if (picture.url) paper.append(picture.node);
      else sheet.append(el("p", { className: "hint muted", role: "status" }, picture.missing ? texts.picture_missing : texts.picture_loading));
    } else if (!plain) sheet.classList.add("blank");
    const over = !plain;
    // While the gateway is not loaded, nobody knows the devices.
    let places = rooming ? [] : Object.keys(floor.places).filter((id) => id === GATEWAY || this._gateway.loaded).map((id) => [id, this._spotOf(floor, id)]);
    if (opened.length) places = places.filter(([, at]) => at[0] >= left && at[0] <= right && at[1] >= top && at[1] <= bottom);
    this._drawnFor = this._content.clientWidth;
    const beside = this._editing || this._selected !== null || !this._strengths ? this._besideWidth : 0;
    const wide = Math.min((this._drawnFor || 800) - beside, this._tall * ratio) * ZOOMS[this._zoom] * spread;
    const crowds = this._editing || opened.length ? new Map()
      : this._crowds(floor, places, wide / (right - left), wide / ratio / (bottom - top), Math.min(50, Math.max(26, wide * 0.06)));
    sheet.classList.toggle("open", opened.length > 0);
    sheet.classList.toggle("tight", this._small);
    const glow = svg("g", { class: "glow" });
    paper.append(this._walls(floor, whole, over, glow, Math.max(right - left, bottom - top), isOutside(floor.name)), ...this._labels(floor, over));
    sheet.classList.toggle("aiming", rooming || (this._editing && this._selected !== null));
    this._paper = paper;
    const tapped = (event) => {
      const box = paper.getBoundingClientRect();
      return [share((event.clientX - box.left) / box.width), share((event.clientY - box.top) / box.height)];
    };
    if (rooming) {
      // Small rooms may lie on large ones and stay within reach.
      const order = floor.rooms.map((room, index) => [room, index]).sort(([a], [b]) => area(b) - area(a));
      paper.append(...order.flatMap(([room, index]) => this._roomNode(paper, floor, room, index)));
      if (this._room !== null && floor.rooms[this._room]) paper.append(...this._handles(paper, floor, this._room, wide / ratio));
      else paper.append(...this._windows(floor).openings.map((one) => this._openingNode(paper, floor, one)));
      // While a window is being drawn, a tap on a room means the wall behind it.
      sheet.addEventListener("click", (event) => {
        if (!this._drawingKind(floor) || this._busy) return;
        event.stopPropagation();
        this._addOpening(floor, tapped(event));
      }, true);
      sheet.addEventListener("click", (event) => {
        if (event.target.closest(".room, .handle, .dotting, .opening") || this._dropped || this._busy) return;
        this._addRoom(floor, tapped(event));
      });
    } else if (this._editing) {
      sheet.addEventListener("click", (event) => {
        if (this._selected === null || this._dropped || (event.target.closest(".mark") && !this._aims(event))) return;
        this._put(this._selected, tapped(event));
      });
    }
    else if (floor.rooms.length) {
      sheet.classList.toggle("whole", !opened.length);
      sheet.addEventListener("click", (event) => {
        const key = this._roomAt(floor, tapped(event));
        if (key === null || key === this._open || event.target.closest(".mark") || this._dropped) return;
        this._openRoom(key);
      });
    }
    // The weak ones on top, so that no other glow covers theirs, and the gateway above all.
    const rank = ([id]) => (id === GATEWAY ? -1 : LEVELS.indexOf(this._signal(this._device(id)).level));
    places.sort((a, b) => rank(b) - rank(a));
    const ends = this._ends();
    const hidden = new Set([...crowds.values()].flatMap(({ ids }) => ids.filter((id) => id !== this._selected && !ends.has(id))));
    const single = places.filter(([id]) => !hidden.has(id));
    // A name goes above its device where another device is right below.
    const [across, down] = [wide / (right - left), wide / ratio / (bottom - top)];
    const next = ([id, at], way) => Math.min(76, ...single.filter(([other, there]) => other !== id && Math.abs(there[0] - at[0]) * across < 70
      && (there[1] - at[1]) * way > 0).map(([, there]) => (there[1] - at[1]) * way * down));
    // Not at the upper edge, where a name would be cut off.
    this._above = new Set(spread > 1 ? [] : single.filter((place) => (place[1][1] - top) * down > 64 && next(place, 1) < next(place, -1)).map(([id]) => id));
    // At the lower wall the name goes into the room as well.
    for (const [id, { out, pane, up }] of this._windows(floor)) if (up) this._above.add(id); else if (!pane) continue; else if (out[1] > 0.5) this._above.add(id); else if (out[1] < -0.5) this._above.delete(id);
    paper.append(...[...crowds].map(([key, crowd]) => this._crowd(key, crowd, single.map(([, at]) => at), whole, glow, wide, down)),
      ...single.map(([id, at]) => {
        const mark = this._mark(paper, id, at, glow, whole);
        // As wide as the space to the next device in the same row.
        const beside = single.filter(([other, there]) => other !== id && Math.abs(there[1] - at[1]) * down < 36).map(([, there]) => Math.abs(there[0] - at[0]) * across);
        mark.style.setProperty("--space", `${Math.round(Math.min(opened.length ? 170 : 120, Math.max(48, Math.min(...beside) - (opened.length && this._small ? 10 : 16))))}px`);
        return mark;
      }));
    if (this._editing && this._mode === "devices") paper.append(...(floor.signs || []).map((sign, at) => this._signNode(sign, at)));
    if (ends.size || this._link) this._showLinks(sheet, paper, floor, whole, ends, [left, top, right, bottom]);
    const frame = el("div", { className: "frame" }, sheet);
    const edges = () => {
      frame.classList.toggle("more-left", frame.scrollLeft > 4);
      frame.classList.toggle("more-right", frame.scrollWidth - frame.clientWidth - frame.scrollLeft > 4);
    };
    frame.addEventListener("scroll", edges, { passive: true });
    requestAnimationFrame(edges);
    this._frame = frame;
    return this._frame;
  }

  /** How much larger a room has to be so that no name covers the device or the name next to it. */
  _spread(floor, [left, top, right, bottom], wide, high) {
    const spots = Object.keys(floor.places).map((id) => [id, this._spotOf(floor, id)]).filter(([, [x, y]]) => x >= left && x <= right && y >= top && y <= bottom)
      // A long name takes a third line.
      .map(([id, [x, y]]) => [(x - left) / (right - left) * wide, (y - top) / (bottom - top) * high,
        NAME_SPACE[1] + (id !== GATEWAY && this._shortName(this._nameOf(id), this._open).length > 20 ? 14 : 0)]).sort((a, b) => a[1] - b[1]);
    const needs = spots.flatMap(([x, y, tall], at) => spots.slice(at + 1).map(([u, v]) => Math.min(NAME_SPACE[0] / Math.abs(x - u), tall / Math.abs(y - v))));
    return Math.min(2, Math.max(1, ...needs));
  }

  /** A room with a little of what is around it. */
  _around(parts, ratio) {
    const box = [0, 1, 2, 3].map((wall) => (wall < 2 ? Math.min : Math.max)(...parts.map((room) => room.box[wall])));
    const margin = 0.06 * Math.max((box[2] - box[0]) * ratio, box[3] - box[1]);
    return box.map((line, wall) => share(line + (wall < 2 ? -1 : 1) * margin / (wall % 2 ? 1 : ratio)));
  }

  /** Width to height of the whole sheet. */
  _ratio(floor) {
    return floor.image ? floor.image.width / floor.image.height : floor.ratio;
  }

  /** The part of the sheet that holds all rooms and devices, with a margin. */
  _extent(floor) {
    const margin = 0.04;
    const boxes = [...floor.rooms.map(({ box }) => box), ...[...Object.values(floor.places), ...(this._editing ? floor.signs || [] : []).map(({ at }) => at)].map((at) => [...at, ...at])];
    return [0, 1, 2, 3].map((wall) => (wall < 2 ? Math.max(0, Math.min(...boxes.map((box) => box[wall])) - margin)
      : Math.min(1, Math.max(...boxes.map((box) => box[wall])) + margin)));
  }

  // -- rooms ----------------------------------------------------------------------

  /** The rooms as a plain drawing, or as thin outlines over the picture; the glow of the devices lies on their floors. */
  _walls(floor, ratio, over, glow, shown, outside) {
    const [width, height] = sizeOf(ratio);
    // As thick on a single garage as on a whole house.
    // Outside there are no walls, only fine edges.
    const thick = (outside ? 3 : 8) * shown * Math.sqrt(Math.max(ratio, 1 / ratio));
    const rect = ([left, top, right, bottom], props = {}) => (right > left && bottom > top
      ? svg("rect", { x: left, y: top, width: right - left, height: bottom - top, ...props }) : null);
    const drawn = ({ box }) => [box[0] * width, box[1] * height, box[2] * width, box[3] * height];
    const line = (room, props = {}) => svg("path", { d: outline(room, width, height), ...props });
    const drawing = svg("svg", { viewBox: `0 0 ${width} ${height}`, "aria-hidden": "true" });
    drawing.append(svg("defs", {}, svg("radialGradient", { id: "glow-lamp" }, svg("stop", { offset: 0, "stop-color": "#ffc933", "stop-opacity": 0.85 }), svg("stop", { offset: 1, "stop-color": "#ffc933", "stop-opacity": 0 })), ...LEVELS.map((level) => svg("radialGradient", { id: `glow-${level}`, class: `glow ${level}` },
      svg("stop", { offset: 0, "stop-opacity": 0.55 }), svg("stop", { offset: 0.45, "stop-opacity": 0.24 }), svg("stop", { offset: 1, "stop-opacity": 0 })))));
    if (over) {
      drawing.append(svg("g", { class: "over", "stroke-width": thick / 2 }, ...floor.rooms.map((room) => line(room))), glow);
      drawing.append(this._panes(floor, thick, width, height));
      return drawing;
    }
    const grow = (box, by) => [box[0] - by, box[1] - by, box[2] + by, box[3] + by];
    // The walls towards the outside are thicker.
    if (outside) {
      drawing.append(this._garden(floor, line, thick, width, height), glow);
      return drawing;
    }
    const home = svg("g", { class: "home-walls" }, svg("g", { class: "walls", "stroke-width": thick * 3.2 }, ...floor.rooms.map((room) => line(room))));
    const names = [...new Set(floor.rooms.map((room) => room.name || room))];
    const parts = names.map((name) => floor.rooms.filter((room) => room === name || room.name === name));
    const size = (rooms) => rooms.reduce((sum, room) => sum + area(room), 0);
    const colours = new Map(parts.map((rooms, index) => [rooms, TINTS[index % TINTS.length]]));
    // A small room may lie on a large one.
    const tones = svg("defs", {});
    home.append(tones);
    for (const [number, rooms] of parts.sort((a, b) => size(b) - size(a)).entries()) {
      // There is no wall between two parts of the same room.
      const between = [];
      const floors = rooms.map((room) => (room.corners ? line(room, { class: "shape", "stroke-width": thick }) : rect(grow(drawn(room), -thick / 2))));
      rooms.forEach((one, index) => rooms.slice(index + 1).forEach((other) => {
        if (one.corners || other.corners) {
          between.push(...common(one, other, width, height).map(([a, b]) => {
            const long = Math.hypot(b[0] - a[0], b[1] - a[1]);
            const [x, y] = [(b[0] - a[0]) / long * thick / 2, (b[1] - a[1]) / long * thick / 2];
            return long > thick ? svg("line", { class: "open", stroke: `url(#tone-${number})`, x1: a[0] + x, y1: a[1] + y, x2: b[0] - x, y2: b[1] - y, "stroke-width": thick + 2 }) : null;
          }));
          return;
        }
        const [a, b] = [grow(drawn(one), thick / 2), grow(drawn(other), thick / 2)];
        const gap = [Math.max(a[0], b[0]), Math.max(a[1], b[1]), Math.min(a[2], b[2]), Math.min(a[3], b[3])];
        const lying = gap[2] - gap[0] > gap[3] - gap[1];
        // One more on both sides, or a fine line would remain.
        between.push(rect(lying ? [gap[0] + thick, gap[1] - 1, gap[2] - thick, gap[3] + 1] : [gap[0] - 1, gap[1] + thick, gap[2] + 1, gap[3] - thick]));
      }));
      // Each room in its own colour, a little deeper towards the lower right of the house.
      const tone = svg("linearGradient", { id: `tone-${number}`, class: "tone", gradientUnits: "userSpaceOnUse", x1: 0, y1: 0, x2: width, y2: height },
        svg("stop", { offset: 0 }), svg("stop", { offset: 1 }));
      tone.style.setProperty("--room", colours.get(rooms));
      tones.append(tone);
      const group = svg("g", { class: "floors", fill: `url(#tone-${number})` }, ...floors.concat(between).filter(Boolean));
      home.append(svg("g", { class: "walls", "stroke-width": thick }, ...rooms.map((room) => line(room))), group);
    }
    const clip = svg("clipPath", { id: "inside" }, ...floor.rooms.map((room) => line(room)));
    glow.setAttribute("clip-path", "url(#inside)");
    drawing.append(clip, home, glow, this._panes(floor, thick, width, height));
    return drawing;
  }

  /** The garden like the plan of a landscape architect: quiet colours, fine lines, and each material with its own structure. */
  _garden(floor, line, thick, width, height) {
    const pattern = (id, size, lines, turn = 0) => svg("pattern", { id, class: "structure", width: size[0], height: size[1], patternUnits: "userSpaceOnUse", patternTransform: `rotate(${turn})` },
      svg("path", { d: lines }));
    // Slabs in a running bond, small stones, and the hatching of a house that is cut through.
    const garden = svg("g", { class: "garden", "stroke-width": thick * 0.35 }, svg("defs", {}, pattern("slabs", [56, 56], "M0 0H56M0 28H56M0 0V28M28 28V56"),
      pattern("stones", [18, 18], "M0 0H18M0 0V9M9 9V18M0 9H18"), pattern("hatching", [13, 13], "M0 0V13", 45), pattern("plants", [22, 22], "M7 5v4M5 7h4M18 15v4M16 17h4"),
      pattern("waves", [60, 34], "M0 10q15 -7 30 0t30 0M-30 27q15 -7 30 0t30 0t30 0")),
    svg("rect", { class: "ground", width, height }));
    const layer = (room) => MATERIALS.findIndex(([name]) => name === materialOf(room));
    const structures = { paving: "slabs", road: "stones", roof: "hatching", bed: "plants" };
    // What stands up throws a shadow, all to the same side.
    const shade = (room, by) => line(room, { class: "shade", transform: `translate(${by} ${by * 1.2})` });
    for (const [number, room] of [...floor.rooms].sort((a, b) => layer(a) - layer(b) || area(b) - area(a)).entries()) {
      const material = materialOf(room);
      if (material === "tree") {
        garden.append(shade(room, 9), this._crown(room, width, height, number));
        continue;
      }
      if (material === "roof") garden.append(shade(room, 11));
      garden.append(line(room, { class: `material ${material}` }));
      if (structures[material]) garden.append(line(room, { fill: `url(#${structures[material]})` }));
      if (material === "water") {
        // Lines of depth along the shore.
        const shore = `shore-${number}`;
        garden.append(svg("clipPath", { id: shore }, line(room)), svg("g", { class: "depth", "clip-path": `url(#${shore})` },
          ...[64, 34, 12].map((wide) => line(room, { "stroke-width": wide }))));
        const waves = svg("rect", { class: "waves", x: -60, y: 0, width: width + 60, height, fill: "url(#waves)" });
        // They go on where they were when the plan is drawn anew.
        waves.style.animationDelay = `${-Math.round(performance.now() % 9000)}ms`;
        garden.append(svg("g", { "clip-path": `url(#${shore})` }, waves));
      }
      garden.append(line(room, { class: `rim ${material}` }));
    }
    return garden;
  }

  /** A tree as plans show it: a light crown with fine branches from the trunk. */
  _crown({ box }, width, height, number) {
    const [x, y] = [(box[0] + box[2]) / 2 * width, (box[1] + box[3]) / 2 * height];
    const reach = Math.min((box[2] - box[0]) * width, (box[3] - box[1]) * height) / 2;
    const point = (angle, far) => `${(x + Math.cos(angle) * far).toFixed(1)} ${(y + Math.sin(angle) * far).toFixed(1)}`;
    const count = 18;
    // Each tree is turned a little and has its own branches, but always the same ones.
    const some = (at) => Math.abs(Math.sin((number + 1) * 12.9898 + at * 78.233) * 43758.5453) % 1;
    const turn = some(count) * Math.PI;
    const edge = Array.from({ length: count }, (_, at) => [turn + at * 2 * Math.PI / count, reach * (0.93 + 0.07 * some(at))]);
    const bow = reach * Math.PI / count * 1.15;
    const crown = `M${edge.map(([angle, far]) => point(angle, far)).join(`A${bow} ${bow} 0 0 1 `)}A${bow} ${bow} 0 0 1 ${point(...edge[0])}Z`;
    const branches = edge.filter((_, at) => at % 2 === 0).map(([angle], at) => {
      const far = reach * (0.62 + 0.26 * some(at + 40));
      const fork = (way) => `M${point(angle, far * 0.58)}L${point(angle + way * 0.3, far * 0.88)}`;
      return `M${point(angle, reach * 0.07)}L${point(angle, far)}${fork(1)}${fork(-1)}`;
    }).join("");
    return svg("g", { class: "tree" }, svg("path", { class: "crown", d: crown }), svg("path", { class: "branches", d: branches }),
      svg("circle", { class: "trunk", cx: x, cy: y, r: Math.max(2, reach * 0.06) }));
  }

  /** The name of each room, once, in its largest part. */
  _labels(floor, over) {
    return floor.rooms.filter((room) => room.name && !(isTree(room) && isOutside(floor.name)) && !floor.rooms.some((other) => other !== room && other.name === room.name
      && (area(other) > area(room) || (area(other) === area(room) && floor.rooms.indexOf(other) < floor.rooms.indexOf(room)))))
      .map((room) => {
        const { name } = room;
        const box = [...roomyBox(room)];
        // Clear of a round corner.
        const ratio = this._ratio(floor);
        const bend = room.corners?.find((corner) => corner[2] && Math.abs(corner[0] - box[0]) * ratio < corner[2]
          && Math.abs(corner[1] - box[1]) < corner[2])?.[2] || 0;
        box[0] += 0.38 * bend / ratio;
        box[1] += 0.38 * bend;
        const label = el("div", { className: `label${over ? " on" : ""}${this._open !== null && this._keyOf(floor, room) !== this._open ? " far" : ""}` }, name);
        label.style.left = `${box[0] * 100}%`;
        label.style.top = `${box[1] * 100}%`;
        // A name may run on beside a slanted wall, as far as it stays in the room.
        const line = box[1] + 0.035;
        const reach = [box[2], (box[2] + room.box[2]) / 2, room.box[2] - 0.02].filter((right) => right >= box[2] && inside(room, [right, line])).pop();
        label.style.width = `${(reach - box[0]) * 100}%`;
        // A pond or a winding path has no upper left corner: its name goes where it is widest.
        // In the chosen room the corners are full of handles.
        const chosen = this._editing && this._mode === "rooms" && floor.rooms[this._room] === room;
        if (chosen || (isOutside(floor.name) && room.corners?.length > 4)) {
          const [from, to, y] = room.corners?.length > 4 ? widest(room) : [room.box[0], room.box[2], (room.box[1] + room.box[3]) / 2];
          label.style.left = `${(from + to) / 2 * 100}%`;
          label.style.top = `${y * 100}%`;
          label.style.width = "";
          label.classList.add("middle");
        }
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
    const node = el("button", { type: "button", className: "room", "aria-label": room.name || this._roomTexts.none, "aria-pressed": String(chosen) });
    node.dataset.focus = `room ${index}`;
    if (this._markedRooms.includes(index)) node.classList.add("marked");
    if (this._denting === "join" && !chosen && floor.rooms[this._room]) node.classList.add(joinedOf(floor.rooms[this._room], room) ? "joins" : "apart");
    this._setBox(node, room.box);
    node.style.clipPath = clip(room);
    node.addEventListener("click", (event) => {
      if (this._dropped) return;
      // As in other programs: Ctrl, on a Mac Cmd, marks one more.
      if ((event.ctrlKey || event.metaKey || event.shiftKey) && this._room !== null) {
        if (!chosen) this._markMore(index);
        return;
      }
      if (this._denting === "join" && this._room !== null) {
        if (!chosen) this._join(floor, this._room, [index]);
        return;
      }
      this._room = chosen ? null : index;
      this._pane = this._drawingNow = null;
      this._piece = this._marking = null;
      this._denting = false;
      this._asking = null;
      if (chosen) this._render();
      else this._closer();
    });
    if (!chosen) return node;
    const [width, height] = sizeOf(this._ratio(floor));
    const line = svg("path", {});
    const shown = svg("svg", { class: "chosen", viewBox: `0 0 ${width} ${height}`, "aria-hidden": "true" }, line);
    this._showRoom = (corners) => {
      const now = shaped(room, corners);
      this._setBox(node, now.box);
      node.style.clipPath = clip(now);
      line.setAttribute("d", outline(now, width, height));
      this._placeHandles?.(corners);
    };
    this._placeHandles = null;
    this._showRoom(cornersOf(room));
    const others = this._otherBoxes(floor, room);
    this._pull(sheet, node, (way) => {
      // The size stays; the wall that is nearest to another one sticks to it.
      const moved = [0, 1].map((axis) => Math.min(1 - room.box[axis + 2], Math.max(-room.box[axis], way[axis])));
      const box = room.box.map((side, wall) => side + moved[wall % 2]);
      const near = stick(box, others, STICKY);
      const shift = [0, 1].map((axis) => [near[axis] - box[axis], near[axis + 2] - box[axis + 2]]
        .filter(Boolean).sort((a, b) => Math.abs(a) - Math.abs(b))[0] || 0);
      const stuck = box.map((side, wall) => side + shift[wall % 2]).every((side) => side >= 0 && side <= 1);
      const by = moved.map((value, axis) => value + (stuck ? shift[axis] : 0));
      return cornersOf(room).map(([x, y, ...round]) => [x + by[0], y + by[1], ...round]);
    }, (corners) => this._setRoom(floor, index, shaped(room, corners)));
    return [node, shown];
  }

  /** The other rooms as boxes, for walls to stick to. */
  _otherBoxes(floor, room) {
    return floor.rooms.filter((other) => other !== room).flatMap(boxesOf);
  }

  /** The corners that move together: two in the same place are one until a wall next to them is moved. */
  _pairOf(corners, at) {
    return corners.map((corner, other) => (together(corner, corners[at]) ? other : -1)).filter((other) => other >= 0);
  }

  /** A handle in the middle of each wall and one at each corner. */
  _handles(sheet, floor, index, high) {
    const texts = this._roomTexts;
    const room = floor.rooms[index];
    const corners = cornersOf(room);
    const ratio = this._ratio(floor);
    const others = this._otherBoxes(floor, room);
    // Walls also stick to the other walls of the same room.
    const lines = (axis, own) => [...others.flatMap((box) => [box[axis], box[axis + 2]]),
      ...corners.filter((_, at) => !own.includes(at)).map((corner) => corner[axis])];
    const named = (text) => this._fill(texts.wall, { name: room.name || texts.none, wall: text });
    if (this._denting === "join" || this._markedRooms.length) return [];
    // Round corners have handles of their own; all at once would lie on each other.
    const rounding = this._denting === "bow";
    if (this._denting && !rounding) return this._denting === "dot" ? [this._dotLayer(sheet, floor, index)] : this._dents(floor, index);
    const handle = (kind, at, text, moved, keys, save, tap) => {
      const node = el("button", { type: "button", className: `handle ${kind}`, "aria-label": named(text), title: named(text),
        "aria-pressed": String(this._piece === `${kind[0]}${at}`) });
      node.dataset.focus = `${kind[0]} ${at}`;
      node.addEventListener("click", () => {
        if (this._dropped) return;
        if (tap) { tap(); return; }
        const piece = `${kind[0]}${at}`;
        this._piece = this._piece === piece ? null : piece;
        this._render();
      });
      node.addEventListener("keydown", (event) => {
        const way = keys[event.key];
        if (!way) return;
        event.preventDefault();
        const next = moved(way.map((value) => value * STEP / 2), 0);
        if (next) save(next);
      });
      this._pull(sheet, node, (way) => moved(way, STICKY), save);
      return node;
    };
    const arrows = { ArrowUp: [0, -1], ArrowDown: [0, 1], ArrowLeft: [-1, 0], ArrowRight: [1, 0] };
    const walls = wallsOf(corners).map((wall, at) => {
      if (rounding || together(...wall)) return null;
      const along = alongOf(wall);
      const own = [at, (at + 1) % corners.length];
      const way = [(wall[1][0] - wall[0][0]) * ratio, wall[1][1] - wall[0][1]];
      const long = Math.hypot(...way);
      // Points out of the room.
      const out = [way[1] / long, -way[0] / long];
      const moved = (by, reach) => {
        let shift;
        if (along !== null) {
          const line = nearest(share(wall[0][along] + by[along]), lines(along, own), reach);
          shift = [0, 1].map((axis) => (axis === along ? line - wall[0][along] : 0));
        } else {
          const far = by[0] * ratio * out[0] + by[1] * out[1];
          shift = [far * out[0] / ratio, far * out[1]];
        }
        const next = corners.map(([x, y, ...round], other) => (own.includes(other) ? [x + shift[0], y + shift[1], ...round] : corners[other]));
        return possible(next) ? next : null;
      };
      const text = texts.walls[along === 1 ? (out[1] < 0 ? 1 : 3) : along === 0 ? (out[0] < 0 ? 0 : 2) : 4];
      return handle(along === 1 ? "wall y" : along === 0 ? "wall x" : "wall slanted", at, text, moved, arrows,
        (next) => this._moveWall(floor, index, at, next));
    });
    const points = corners.map((corner, at) => {
      const own = this._pairOf(corners, at);
      if (rounding || own[0] !== at) return null;
      const moved = (by, reach) => {
        const to = [0, 1].map((axis) => nearest(share(corner[axis] + by[axis]), lines(axis, own), reach));
        const next = corners.map((other, one) => (own.includes(one) ? [...to, ...other.slice(2)] : other));
        // The inner corner of a notch takes its two walls along, so that they stay straight.
        if (own.length === 1 && dented(corners, at)) {
          for (const step of [corners.length - 1, 1]) {
            const one = (at + step) % corners.length;
            const along = alongOf([corners[one], corner]);
            if (along !== null) next[one] = next[one].map((value, axis) => (axis === along ? to[axis] : value));
          }
        }
        return possible(next) ? next : null;
      };
      return handle("corner", at, this._fill(texts.corner_label, { number: at + 1 }), moved, arrows,
        (next) => this._setRoom(floor, index, shaped(room, next)));
    });
    // Inside a corner with enough space: the arc that makes it round.
    const bows = corners.map((corner, at) => {
      if (!rounding && this._piece !== `c${at}`) return null;
      const bow = this._pairOf(corners, at).length === 1 && bowOf(corners, at, ratio);
      if (!bow || bow.short * high < (rounding ? 60 : 100)) return null;
      const [x, y, now = 0] = corner;
      const reach = Math.min(now, bow.most);
      const bent = (value) => corners.map((other, one) => (one === at ? [x, y, ...(value ? [value] : [])] : other));
      const moved = (by) => {
        const value = Math.min(bow.most, Math.max(0, reach + (by[0] * ratio * bow.way[0] + by[1] * bow.way[1]) / bow.lean));
        return bent(value * high < 6 ? 0 : value);
      };
      const save = (next) => { if (!rounding) this._piece = `c${at}`; this._setRoom(floor, index, shaped(room, next)); };
      const node = handle("bow", at, this._fill(texts.bow, { number: at + 1 }), moved, arrows, save, () => save(bent(now ? 0 : bow.most / 2)));
      node.setAttribute("aria-pressed", String(now > 0));
      const arc = svg("svg", { viewBox: "0 0 16 16", "aria-hidden": "true" }, svg("path", { d: "M2 14A12 12 0 0 1 14 2" }));
      arc.style.transform = `rotate(${Math.atan2(bow.way[1], bow.way[0]) * 180 / Math.PI - 45}deg)`;
      node.append(arc);
      return node;
    });
    this._placeHandles = (now) => {
      const put = (node, x, y) => { node.style.left = `${x * 100}%`; node.style.top = `${y * 100}%`; };
      wallsOf(now).forEach(([a, b], at) => { if (walls[at]) put(walls[at], (a[0] + b[0]) / 2, (a[1] + b[1]) / 2); });
      now.forEach(([x, y], at) => { if (points[at]) put(points[at], x, y); });
      now.forEach(([x, y, value = 0], at) => {
        const bow = bows[at] && bowOf(now, at, ratio);
        if (!bow) return;
        // Two round corners share a wall: their arcs stop side by side.
        const far = Math.min(40 / high + Math.min(value, bow.most) * bow.lean, bow.most < bow.short ? (bow.most - 18 / high) / bow.lean : 1);
        put(bows[at], x + bow.way[0] * far / ratio, y + bow.way[1] * far);
      });
    };
    this._placeHandles(corners);
    return [...walls, ...points, ...bows].filter(Boolean);
  }

  /** While a notch is wanted, every corner and wall that has space for one can be tapped. */
  _dents(floor, index) {
    const texts = this._roomTexts;
    const room = floor.rooms[index];
    const corners = cornersOf(room);
    const ratio = this._ratio(floor);
    const put = (next, inner, [x, y], text) => {
      const node = el("button", { type: "button", className: "handle dent", "aria-label": text, title: text,
        onclick: () => {
          if (this._dropped) return;
          this._denting = false;
          this._piece = inner;
          this._setRoom(floor, index, shaped(room, next));
        } }, icon("mdi:vector-polyline-plus"));
      node.dataset.focus = `dent ${inner}`;
      node.style.left = `${x * 100}%`;
      node.style.top = `${y * 100}%`;
      return node;
    };
    this._placeHandles = null;
    return [...corners.map((corner, at) => {
      const next = cutCorner(corners, at);
      return next && put(next, `c${at + 1}`, corner, this._fill(texts.notch_corner, { number: at + 1 }));
    }), ...wallsOf(corners).map(([a, b], at) => {
      const next = cutWall(corners, at, ratio);
      return next && put(next, `w${at + 2}`, [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], this._fill(texts.notch_wall, { wall: at + 1 }));
    })].filter(Boolean);
  }

  /** Lies over the plan while a point is wanted: puts it on the nearest wall, to be dragged from there. */
  _dotLayer(sheet, floor, index) {
    const texts = this._roomTexts;
    const room = floor.rooms[index];
    const corners = cornersOf(room);
    const ratio = this._ratio(floor);
    const node = el("button", { type: "button", className: "dotting", "aria-label": texts.dot_where });
    node.dataset.focus = "dotting";
    /** The corners with a new one, and which it is; null far from every wall. */
    const placed = ([x, y], most) => {
      let best = null;
      wallsOf(corners).forEach(([a, b], at) => {
        const [across, down] = [(b[0] - a[0]) * ratio, b[1] - a[1]];
        const long = across ** 2 + down ** 2;
        if (long < 1e-6) return;
        const part = Math.min(0.95, Math.max(0.05, ((x - a[0]) * ratio * across + (y - a[1]) * down) / long));
        const point = [a[0] + (b[0] - a[0]) * part, a[1] + (b[1] - a[1]) * part];
        const far = Math.hypot((x - point[0]) * ratio, y - point[1]);
        if (far <= most && (!best || far < best.far)) best = { far, at: at + 1, point };
      });
      return best;
    };
    const drawn = ({ at, point }) => [...corners.slice(0, at), point, ...corners.slice(at)];
    const save = (dot, next) => {
      this._denting = false;
      this._piece = `c${dot.at}`;
      this._setRoom(floor, index, shaped(room, next));
    };
    let dot = null;
    node.addEventListener("pointerdown", (event) => {
      const box = node.getBoundingClientRect();
      dot = placed([(event.clientX - box.left) / box.width, (event.clientY - box.top) / box.height], 44 / box.height);
    });
    node.addEventListener("click", (event) => {
      event.stopPropagation();
      if (this._dropped) return;
      // With the keyboard it goes to the middle of the room's upper wall.
      const own = event.detail ? dot : placed([(room.box[0] + room.box[2]) / 2, room.box[1]], 2);
      if (own) save(own, drawn(own));
    });
    let last = null;
    this._follow(sheet, node, (way) => {
      if (!dot) return;
      const next = drawn({ ...dot, point: dot.point.map((value, axis) => share(value + way[axis])) });
      if (!possible(next)) return;
      last = next;
      this._showRoom(next);
    }, () => (dot && last ? save(dot, last) : this._render()));
    this._placeHandles = null;
    return node;
  }

  /** What can be done with the shape of the whole room. */
  _formParts(floor, index, short = false) {
    const texts = this._roomTexts;
    const room = floor.rooms[index];
    const all = cornersOf(room);
    const corners = all.filter((corner, at) => this._pairOf(all, at)[0] === at);
    const ratio = this._ratio(floor);
    // Each corner gets as round as its own walls allow; one short wall does not hold back the others.
    const long = wallsOf(corners).map(([a, b]) => Math.hypot((b[0] - a[0]) * ratio, b[1] - a[1]));
    const most = corners.map((_, at) => Math.min(long.at(at - 1), long[at]) / 2);
    const round = corners.every((corner) => corner[2] > 0);
    const bent = (value) => corners.map(([x, y], at) => [x, y, ...(value ? [value * most[at]] : [])]);
    const save = (next) => { this._denting = false; this._setRoom(floor, index, shaped(room, next)); };
    const rounding = this._button("chip", "mdi:rounded-corner", texts.all_round, () => save(bent(round ? 0 : 0.6)), { "aria-pressed": String(round) });
    rounding.dataset.focus = "all round";
    const single = this._button("chip", "mdi:vector-radius", texts.one_round, () => { this._denting = this._denting !== "bow" && "bow"; this._arm(); },
      { "aria-pressed": String(this._denting === "bow") });
    single.dataset.focus = "one round";
    const notch = this._button("chip", "mdi:vector-polyline-plus", texts.notch, () => { this._denting = this._denting !== "notch" && "notch"; this._arm(); },
      { "aria-pressed": String(this._denting === "notch"), disabled: corners.length + 2 > MOST_CORNERS });
    notch.dataset.focus = "notch";
    const dot = this._button("chip", "mdi:vector-point-plus", texts.dot, () => { this._denting = this._denting !== "dot" && "dot"; this._arm(); },
      { "aria-pressed": String(this._denting === "dot"), disabled: all.length >= MOST_CORNERS });
    dot.dataset.focus = "dot";
    const slider = round && el("input", { type: "range", min: "5", max: "100", "aria-label": texts.how_round,
      value: String(Math.round(Math.min(1, Math.max(...corners.map((corner, at) => corner[2] / most[at]))) * 100)),
      onchange: () => save(bent(Number(slider.value) / 100)),
      oninput: () => this._showRoom(bent(Number(slider.value) / 100)) });
    if (slider) slider.dataset.focus = "how round";
    const join = this._button("chip", "mdi:vector-union", texts.join, () => {
      // Parts of one room that lie side by side need no question.
      const part = floor.rooms.findIndex((other, at) => at !== index && room.name && other.name === room.name && joinedOf(room, other));
      if (this._markedRooms.length) { this._join(floor, index, this._markedRooms); return; }
      if (part >= 0) { this._join(floor, index, [part]); return; }
      this._denting = this._denting !== "join" && "join";
      this._arm();
    }, { "aria-pressed": String(this._denting === "join"), disabled: floor.rooms.length < 2 });
    join.dataset.focus = "join";
    const split = this._button("chip", "mdi:arrow-split-vertical", texts.split, () => this._split(floor, index), { disabled: floor.rooms.length >= MOST_ROOMS });
    split.dataset.focus = "split";
    const chips = el("div", { className: "choices" }, join, split, single, rounding, notch, dot);
    if (short) return [el("h2", {}, texts.form), chips];
    return [el("h2", {}, texts.form), chips,
      this._denting && el("p", { role: "status" }, this._denting !== "join" ? texts[`${this._denting}_where`]
        : this._joinNote ? texts.join_not : floor.rooms.some((other) => other !== room && joinedOf(room, other)) ? texts.join_where : texts.join_none),
      slider && el("label", { className: "how-round" }, el("span", {}, texts.how_round), slider)];
  }

  /** Drag a room, a wall or a corner; `change` turns the way into new corners, or null where it cannot go. */
  _pull(sheet, node, change, save) {
    let corners = null;
    this._follow(sheet, node, (way) => {
      const next = change(way);
      if (!next) return;
      corners = next;
      this._showRoom(corners);
    }, () => (corners ? save(corners) : this._render()));
  }

  _setRoom(floor, index, room) {
    this._saveRooms(floor, floor.rooms.map((other, at) => (at === index ? room : other)));
  }

  /** Move a wall; the rooms on its other side go along. */
  _moveWall(floor, index, at, corners) {
    const old = cornersOf(floor.rooms[index]);
    const wall = [old[at], old[(at + 1) % old.length]];
    const along = alongOf(wall);
    const line = corners[at][along];
    const ends = (one) => one.map((corner) => corner[1 - along]).sort((a, b) => a - b);
    const mine = ends(wall);
    this._saveRooms(floor, floor.rooms.map((room, other) => {
      if (other === index) return shaped(room, corners);
      if (along === null) return room;
      const theirs = cornersOf(room);
      const beside = wallsOf(theirs).findIndex((one) => {
        const [from, to] = ends(one);
        // On the same line, but with its room on the other side.
        return alongOf(one) === along && Math.abs(one[0][along] - wall[0][along]) <= 0.002 && !together(...one)
          && Math.sign(one[1][1 - along] - one[0][1 - along]) !== Math.sign(wall[1][1 - along] - wall[0][1 - along])
          && Math.min(to, mine[1]) - Math.max(from, mine[0]) > 0.002
          // A piece of a wall does not take the whole wall of the neighbour with it.
          && (!floor.rooms[index].corners || (from >= mine[0] - 0.01 && to <= mine[1] + 0.01));
      });
      if (beside < 0) return room;
      const next = theirs.map((corner, one) => (one === beside || one === (beside + 1) % theirs.length
        ? corner.map((value, axis) => (axis === along ? line : value)) : corner));
      const now = around(next);
      return possible(next) && now[2] - now[0] >= ROOM_SIDE && now[3] - now[1] >= ROOM_SIDE ? shaped(room, next) : room;
    }));
  }

  /** Bend a wall in its middle: each half can be moved on its own then. */
  _bend(floor, index, at) {
    const room = floor.rooms[index];
    const corners = cornersOf(room);
    const [a, b] = wallsOf(corners)[at];
    const middle = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
    this._piece = null;
    this._setRoom(floor, index, shaped(room, [...corners.slice(0, at + 1), middle, [...middle], ...corners.slice(at + 1)]));
  }

  /** What can be done with the chosen wall or corner. */
  _pieceParts(floor, index) {
    const texts = this._roomTexts;
    const room = floor.rooms[index];
    const corners = cornersOf(room);
    const at = Number(this._piece?.slice(1));
    if (!this._piece || !corners[at] || this._denting) return this._formParts(floor, index);
    if (this._piece[0] === "w") {
      return [el("h2", {}, texts.this_wall), el("p", { className: "muted" }, texts.bedgetext),
        el("div", {}, this._button("btn", "mdi:vector-polyline-plus", texts.bend, () => this._bend(floor, index, at),
          { disabled: corners.length + 2 > MOST_CORNERS })), ...this._formParts(floor, index, true)];
    }
    const own = this._pairOf(corners, at);
    const change = (next) => { if (possible(next)) this._setRoom(floor, index, shaped(room, next)); };
    // Two corners in one place cannot be round, so the second one goes.
    const single = corners.filter((_, other) => other === at || !own.includes(other));
    const where = single.indexOf(corners[at]);
    const [x, y, now = 0] = corners[at];
    const ratio = this._ratio(floor);
    const long = [single.at(where - 1), single[(where + 1) % single.length]].map((other) => Math.hypot((other[0] - x) * ratio, other[1] - y));
    const most = Math.min(...long);
    const round = (value) => change(single.map((corner, other) => (other === where ? [x, y, ...(value ? [value] : [])] : corner)));
    const choice = (name, text, value) => {
      const node = this._button("chip", name, text, () => { this._piece = `c${where}`; round(value); }, { "aria-pressed": String(Boolean(now) === Boolean(value)) });
      node.dataset.focus = `corner ${value ? "round" : "pointed"}`;
      return node;
    };
    const slider = now > 0 && el("input", { type: "range", min: "5", max: "100", value: String(Math.round(Math.min(1, now / most) * 100)), "aria-label": texts.how_round,
      onchange: () => round(Number(slider.value) / 100 * most),
      oninput: () => this._showRoom(single.map((corner, other) => (other === where ? [x, y, Number(slider.value) / 100 * most] : corner))) });
    if (slider) slider.dataset.focus = "how round";
    const gap = single.length > 5 && dented(single, where);
    const [before, after] = [single.at(where - 1), single[(where + 1) % single.length]];
    const filled = gap && single.map((corner, other) => (other === where ? [before[0] + after[0] - x, before[1] + after[1] - y] : corner))
      .filter((corner) => corner !== before && corner !== after)
      // What lies on a straight wall now is no corner any more.
      .filter((corner, other, rest) => !together(corner, rest.at(other - 1)))
      .filter(([u, v], other, rest) => {
        const [[a, b], [c, d]] = [rest.at(other - 1), rest[(other + 1) % rest.length]];
        return Math.abs((u - a) * (d - v) - (v - b) * (c - u)) > 1e-5;
      });
    return [el("h2", {}, gap ? texts.notch : texts.this_corner),
      gap && el("p", { className: "muted" }, texts.notch_drag),
      el("div", { className: "choices" }, choice("mdi:square-outline", texts.pointed, 0), choice("mdi:rounded-corner", texts.round, now || most / 2)),
      slider && el("label", { className: "how-round" }, el("span", {}, texts.how_round), slider),
      el("div", {}, this._button("btn", "mdi:vector-polyline-minus", texts.remove_corner, () => {
        this._piece = null;
        change(single.filter((_, other) => other !== where));
      }, { disabled: single.length < 4 }),
      filled && possible(filled) && this._button("btn", "mdi:vector-square", texts.notch_gone, () => { this._piece = null; change(filled); })), ...this._formParts(floor, index, true)];
  }

  /** The next tap goes to the plan, which on a phone may be out of sight above the card. */
  _arm() {
    this._render();
    if (this._denting) this._frame.scrollIntoView({ block: "nearest" });
  }

  /** Bring a small room so close that its handles do not lie on each other. */
  _closer() {
    const room = this._floor.rooms[this._room];
    const frame = this._frame;
    if (!room || !frame) return;
    const paper = frame.querySelector(".paper").getBoundingClientRect();
    const [left, top, right, bottom] = room.box;
    const [wide, high] = [(right - left) * paper.width, (bottom - top) * paper.height].map((size) => size / ZOOMS[this._zoom]);
    // As close as needed, but with the whole room in view.
    const fits = ZOOMS.filter((zoom) => wide * zoom < frame.clientWidth * 0.86 && high * zoom < this._tall * 0.86);
    const wanted = fits.findIndex((zoom) => Math.min(wide, high) * zoom >= 150);
    // Only for this: afterwards the plan is as large as it was.
    this._before ??= this._zoom;
    this._zoom = Math.max(this._zoom, wanted < 0 ? Math.max(0, fits.length - 1) : wanted);
    this._render();
    this._frame.scrollLeft = (left + right) / 2 * this._frame.scrollWidth - this._frame.clientWidth / 2;
    this._frame.scrollTop = (top + bottom) / 2 * this._frame.scrollHeight - this._frame.clientHeight / 2;
  }

  /** The floor as it was read last: a reading can end while a room is dragged or named. */
  _newest(floor) {
    return this._gateway.floors.find(({ id }) => id === floor.id) || floor;
  }

  _saveRooms(old, rooms, hidden = old.image_hidden) {
    const floor = this._newest(old);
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
    const others = floor.rooms.flatMap(boxesOf);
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
    this._piece = null;
    this._saveRooms(floor, [...floor.rooms, { name: this._freshName(floor.rooms), box }]);
  }

  /** What a room is called until it gets its name. */
  _freshName(rooms) {
    const used = new Set(rooms.map(({ name }) => name));
    for (let number = 1; ; number += 1) {
      const name = this._fill(this._roomTexts.fresh, { number });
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
    const garden = this._outside;
    let found = [];
    let signs = [];
    try {
      if (garden) found = gardenIn(picture);
      else {
        ({ rooms: found, signs } = await this._readSigns(picture));
        found = await roomsIn(picture, found);
      }
    } finally {
      this._busy = false;
    }
    const floor = this._gateway?.floors?.find((item) => item.id === floorId);
    if (!floor || !this.isConnected) return;
    this._nothing = !found.length;
    if (this._nothing) tell(new Error(`Nothing was made out in a picture of ${picture.naturalWidth || picture.width} x ${picture.naturalHeight || picture.height} pixels`));
    // A switch for a blind is beside its window.
    const covers = signs.filter(({ kind }) => kind === "cover").map(({ at }) => at);
    signs = this._freeSigns(floor, signs);
    if (signs.length || floor.signs) this._saveSigns(floor, signs);
    const rooms = [];
    if (garden) {
      const used = new Map();
      for (const { kind, corners } of found) {
        const name = this._texts.areas.found[kind];
        const number = (used.get(kind) || 0) + 1;
        used.set(kind, number);
        // Trees are one kind; two patios are two places.
        rooms.push(shaped({ name: kind === "tree" || number === 1 ? name : `${name} ${number}` }, corners));
      }
      found = [];
      if (rooms.length) this._recognised.add(floorId);
    }
    // From the top left, like reading.
    found.sort(([a], [b]) => a[1] + a[0] / 2 - b[1] - b[0] / 2);
    for (const boxes of found) {
      const name = this._freshName(rooms);
      if (rooms.length + boxes.length <= MOST_ROOMS) rooms.push(...this._oneShape(boxes.map((box) => ({ name, box }))).map((room) => circled(room, this._ratio(floor))));
    }
    if (rooms.length) this._saveRooms(floor, rooms);
    if (rooms.length && !garden) this._saveOpenings(floor, this._openingsIn(picture, floor, rooms, covers));
    this._render();
  }

  /** The signs of an electrical plan and the rooms between its lines; nothing of both for any other picture. */
  async _readSigns(picture) {
    const none = { rooms: [], signs: [] };
    try {
      const reader = await import(partOfPage("opus-electric-plan.js"));
      const pixels = planPixels(picture, Math.min(reader.SHEET_SIDE, Math.max(picture.naturalWidth || picture.width, picture.naturalHeight || picture.height)));
      const { signs, lines } = await inWorker("opus-electric-plan.js", pixels);
      if (!signs.length) return none;
      const rooms = reader.findPlanRooms(lines, signs, { longParts, closed, roomsBetween, joined });
      return { rooms, signs: reader.signsNear(signs, rooms).slice(0, MOST_SIGNS).map(({ kind, at }) => ({ kind, at: at.map(share) })) };
    } catch (err) {
      // The rooms can still be looked for as in any other picture.
      window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
      return none;
    }
  }

  /** Where a device stands already, the sign has done its work. */
  _openingsIn(picture, floor, rooms, covers = []) {
    const ratio = this._ratio(floor);
    // As close as for the rooms, or the windows of a small plan on a large sheet are too small.
    const part = planOn(planPixels(picture, SEEN_ROOMS));
    const size = [part[2] - part[0], part[3] - part[1]];
    const near = rooms.map((room) => shaped(room, cornersOf(room).map((corner) => corner.map((line, axis) => (line - part[axis]) / size[axis]))));
    const plan = { ...floor, rooms };
    const apart = (one, two) => Math.hypot((one[0] - two[0]) * ratio, one[1] - two[1]);
    const found = findOpenings(planPixels(picture, SEEN_ROOMS, part), near).map((one) => ({ kind: one.kind, from: one.from.map((line, axis) => part[axis] + line * size[axis]), to: one.to.map((line, axis) => part[axis] + line * size[axis]) }))
      .slice(0, MOST_OPENINGS).map(({ kind, from, to }) => (
      { kind, at: [0, 1].map((axis) => share((from[axis] + to[axis]) / 2)), wide: Math.min(1, Math.round(apart(from, to) * 10000) / 10000) }))
      // Cupboards between two rooms have lines like a window.
      .filter(({ kind, at, wide }) => kind !== "window" || !this._inWall(plan, at, wide, kind)?.inner);
    const windows = found.filter(({ kind }) => kind === "window");
    for (const at of covers) {
      const [near] = windows.filter((one) => apart(one.at, at) < one.wide / 2 + 0.08).sort((a, b) => apart(a.at, at) - apart(b.at, at));
      if (near) near.kind = "blind";
    }
    return found;
  }

  /** Look for windows and doors in the picture of a plan whose rooms are drawn already; what is drawn stays. */
  async _moreOpenings(picture) {
    const old = this._floor;
    this._busy = "looking";
    this._pane = this._drawingNow = null;
    this._render();
    await new Promise((resolve) => { setTimeout(resolve, 50); });
    this._busy = false;
    const floor = this._newest(old);
    const ratio = this._ratio(floor);
    const own = floor.openings || [];
    const more = this._openingsIn(picture, floor, floor.rooms).filter(({ at, wide }) => !own.some((one) => Math.hypot((one.at[0] - at[0]) * ratio, one.at[1] - at[1]) < (one.wide + wide) / 2));
    this._foundMore = { floor: floor.id, number: more.length };
    if (!more.length) tell(new Error(`No more windows or doors were made out beside ${own.length}`));
    if (more.length) this._saveOpenings(floor, [...own, ...more].slice(0, MOST_OPENINGS));
    this._render();
  }

  /** Keep the windows and doors of a floor. */
  _saveOpenings(old, openings) {
    const { entry_id: entryId } = this._gateway;
    const floor = this._newest(old);
    if (openings.length) floor.openings = openings;
    else delete floor.openings;
    this._sendLater(`${entryId} openings ${floor.id}`, { type: `${COMMAND}/set_openings`, entry_id: entryId, floor_id: floor.id, openings });
  }

  /** The place in a wall that is nearest to another place, or null when there is no wall near. */
  _inWall(floor, at, wide, kind, most = 0.12) {
    const ratio = this._ratio(floor);
    const outer = this._outerWalls(floor);
    const all = [...outer, ...this._outerWalls(floor, true)].map((wall, index) => {
      const half = Math.min(wide, wall.long) / 2;
      const [x, y] = [at[0] * ratio - wall.start[0], at[1] - wall.start[1]];
      const far = Math.min(wall.long - half, Math.max(half, x * wall.along[0] + y * wall.along[1]));
      return { wall, far, half, inner: index >= outer.length, off: Math.hypot(x - wall.along[0] * far, y - wall.along[1] * far) };
    }).filter(({ wall, off }) => off < most * wall.big);
    // Windows are in outer walls, whatever is near.
    const near = all.sort((a, b) => (kind === "door" ? 0 : a.inner - b.inner) || a.off - b.off)[0];
    if (!near) return null;
    const { wall, far, half, inner, off } = near;
    const { big, along, start, out } = wall;
    // A door inside belongs to the rooms on both sides.
    const rooms = new Set(inner ? all.filter((one) => one.inner && one.off < off + 0.06 * big).map((one) => one.wall.key) : [wall.key]);
    return { at: [(start[0] + along[0] * far) / ratio, start[1] + along[1] * far], turn: Math.atan2(along[1], along[0]) * 180 / Math.PI, half, out, along, big, inner, rooms };
  }

  _freeSigns(floor, signs) {
    const ratio = this._ratio(floor);
    return signs.filter(({ at }) => !Object.values(floor.places).some((place) => Math.hypot((place[0] - at[0]) * ratio, place[1] - at[1]) < ON_SIGN));
  }

  _saveSigns(old, signs) {
    const { entry_id: entryId } = this._gateway;
    const floor = this._newest(old);
    if (signs.length) floor.signs = signs;
    else delete floor.signs;
    this._sign = null;
    this._sendLater(`${entryId} signs ${floor.id}`, { type: `${COMMAND}/set_signs`, entry_id: entryId, floor_id: floor.id, signs });
  }

  /** Put something with a name where there is still space, to be dragged from there. */
  _putNamed(floor, name) {
    if (floor.rooms.length >= MOST_ROOMS) {
      this._error = "too_many_rooms";
      this._render();
      return;
    }
    const kind = this._outside ? materialOf({ name }) : "room";
    const [wide, high] = PIECES[this._outside && (/garage|carport/i.test(name) ? "garage" : /garten|garden|schuppen|shed/i.test(name) && "shed")] || PIECES[kind] || PIECES.paving;
    const ground = kind === "grass";
    // What stands on the lawn may well be put there.
    const others = floor.rooms.filter((room) => !this._outside || materialOf(room) !== "grass").map(({ box }) => box);
    const covered = ([left, top, right, bottom]) => others.reduce((sum, box) => sum
      + Math.max(0, Math.min(right, box[2]) - Math.max(left, box[0])) * Math.max(0, Math.min(bottom, box[3]) - Math.max(top, box[1])), 0);
    let best = null;
    // The name of the lawn stands at its top.
    for (let y = this._outside ? 0.15 : 0.05; !ground && y + high <= 0.96; y += 0.05) {
      for (let x = 0.05; x + wide <= 0.96; x += 0.05) {
        const box = [x, y, x + wide, y + high];
        const over = covered(box);
        if (!best || over < best.over - 1e-9) best = { over, box };
      }
    }
    const box = stick(best?.box || [(1 - wide) / 2, (1 - high) / 2, (1 + wide) / 2, (1 + high) / 2], this._outside ? [] : others, STICKY);
    let title = name;
    for (let number = 2; floor.rooms.some((room) => room.name === title) && kind !== "tree"; number += 1) title = `${name} ${number}`;
    // Trees and ponds have no corners, a pool has soft ones.
    const bend = { tree: 0.5, water: /pool/i.test(name) ? 0.15 : 0.5 }[kind];
    const corners = cornersOf({ box }).map((corner) => (bend ? [...corner, bend * high] : corner));
    this._nothing = false;
    this._piece = null;
    this._room = floor.rooms.length;
    this._fresh = performance.now();
    this._saveRooms(floor, [...floor.rooms, shaped({ name: title }, corners)]);
    // On a phone the list is far below the plan.
    requestAnimationFrame(() => this.shadowRoot.querySelector(".sheet")?.scrollIntoView({ block: "center" }));
  }

  /** What can be put onto the plan with a tap; folded away once something is drawn. */
  _buildParts(floor, size) {
    const texts = this._roomTexts;
    const used = new Set(floor.rooms.map(({ name }) => name));
    const own = this._outside ? [] : this._gateway.devices.map((device) => this._roomOf(device)).filter((name) => name && name.length <= NAME_LENGTH);
    const names = [...new Set([...own.sort((a, b) => a.localeCompare(b, this._german ? "de" : "en", { numeric: true })), ...texts.names])]
      .filter((name) => this._outside || !used.has(name));
    if (!names.length) return null;
    const fold = el("details", { className: "build", open: this._building ?? !size }, el("summary", {}, texts.build),
      el("p", { className: "muted" }, texts.build_text),
      el("div", { className: "choices" }, ...names.map((name) => {
        const node = this._button("chip", "mdi:plus", name, () => { this._building = true; this._putNamed(floor, name); }, { disabled: Boolean(this._busy) });
        node.dataset.focus = `build ${name}`;
        return node;
      })));
    fold.firstChild.addEventListener("click", () => { this._building = !fold.open; });
    return fold;
  }

  /** Parts that touch become one room with corners; others stay as they are. */
  _oneShape(parts) {
    const corners = parts.length > 1 && united(parts);
    return corners ? [shaped(parts[0], corners)] : parts;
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

  /** What the next tap draws: "window", "door" or null. */
  _drawingKind(floor) {
    return this._room === null && this._drawingNow?.floor === floor.id ? this._drawingNow.kind : null;
  }

  /** Put a new window or door into the wall nearest to a tap. */
  _addOpening(floor, at) {
    const { kind } = this._drawingNow;
    const spot = this._inWall(floor, at, 0.1, kind, 0.3);
    if (!spot) return;
    const wide = Math.round(Math.min(1, spot.big * (kind === "door" ? 0.09 : 0.13)) * 10000) / 10000;
    const own = (floor.openings || []).slice(0, MOST_OPENINGS - 1);
    this._drawingNow = null;
    this._pane = { floor: floor.id, index: own.length };
    this._saveOpenings(floor, [...own, { kind, at: spot.at.map(share), wide }]);
    this._render();
  }

  /** A window or door that can be chosen, and dragged along the walls. */
  _openingNode(paper, floor, one) {
    const texts = this._texts.openings;
    const chosen = this._pane?.floor === floor.id && this._pane.index === one.index;
    const label = this._fill(texts.label, { kind: texts.names[one.kind], room: [...one.rooms].map((room) => (typeof room === "string" ? room : "")).filter(Boolean).join(", ") || this._roomTexts.none });
    const node = el("button", { type: "button", className: "opening", "aria-label": label, title: label, "aria-pressed": String(chosen) });
    node.dataset.focus = `opening ${one.index}`;
    const ratio = this._ratio(floor);
    const show = ({ at, turn, half }) => {
      const lying = Math.abs(Math.cos(turn * Math.PI / 180));
      node.style.left = `${at[0] * 100}%`;
      node.style.top = `${at[1] * 100}%`;
      node.style.width = `${Math.max(0, half * 2 * lying) / ratio * 100}%`;
      node.style.height = `${half * 2 * Math.sqrt(1 - lying * lying) * 100}%`;
    };
    show(one);
    node.addEventListener("click", (event) => {
      event.stopPropagation();
      if (this._dropped) return;
      this._pane = chosen ? null : { floor: floor.id, index: one.index };
      this._drawingNow = null;
      this._render();
    });
    let last = null;
    const from = floor.openings[one.index];
    this._follow(paper, node, (way) => {
      const spot = this._inWall(floor, one.at.map((value, axis) => share(value + way[axis])), from.wide, from.kind, 1);
      if (spot) show(last = spot);
    }, () => {
      const now = this._newest(floor);
      if (last && now.openings?.[one.index]) this._saveOpenings(now, now.openings.map((other, at) => (at === one.index ? { ...other, at: last.at.map(share) } : other)));
      this._render();
    });
    return node;
  }

  /** The card for the chosen window or door. */
  _openingCard(floor) {
    const texts = this._texts.openings;
    const index = this._pane?.floor === floor.id ? this._pane.index : null;
    const one = floor.openings?.[index];
    if (!one) return null;
    const done = () => { this._pane = null; this._render(); };
    return el("div", { className: "card" }, el("div", { className: "row spread" }, el("h2", {}, texts.what),
      this._button("btn round", "mdi:close", "", done, { "aria-label": this._texts.close, title: this._texts.close })),
    el("div", { className: "choices" }, ...Object.entries(texts.names).map(([kind, name]) => {
      const node = this._button("chip", OPENING_ICONS[kind], name, () => { this._saveOpenings(floor, this._newest(floor).openings.map((other, at) => (at === index ? { ...other, kind } : other))); this._render(); },
        { "aria-pressed": String(kind === one.kind) });
      node.dataset.focus = `opening is ${kind}`;
      return node;
    })),
    el("div", {}, this._button("btn danger", "mdi:delete-outline", texts.remove, () => { this._saveOpenings(floor, this._newest(floor).openings.filter((_, at) => at !== index)); done(); })));
  }

  /** The part of the card for windows and doors. */
  _openingsPart(floor, loaded) {
    const texts = this._texts.openings;
    const number = floor.openings?.length || 0;
    const kind = this._drawingKind(floor);
    const more = this._foundMore?.floor === floor.id ? this._foundMore.number : null;
    return el("div", { className: "openings" }, el("h3", {}, texts.title),
      el("p", { className: kind ? "" : "muted", role: "status" }, kind ? texts.where[kind] : more !== null ? (more ? this._fill(texts.found, { number: more }) : texts.nothing)
        : number ? this._fill(number === 1 ? texts.count_one : texts.count, { number }) : texts.none),
      el("div", { className: "choices" }, ...Object.entries(texts.add).map(([key, name]) => {
        const node = this._button("chip", OPENING_ICONS[key], name, () => { this._foundMore = null; this._drawingNow = kind === key ? null : { floor: floor.id, kind: key }; this._render(); },
          { "aria-pressed": String(kind === key), disabled: Boolean(this._busy) || number >= MOST_OPENINGS });
        node.dataset.focus = `draw ${key}`;
        return node;
      }), loaded && this._button("chip", "mdi:magnify", texts.search, () => this._moreOpenings(loaded), { disabled: Boolean(this._busy) })));
  }

  /** The card for the chosen room. */
  _roomCard() {
    const texts = this._roomTexts;
    const floor = this._floor;
    const index = this._room;
    const room = index === null ? null : floor.rooms[index];
    if (!room) {
      const opening = this._openingCard(floor);
      if (opening) return opening;
      const { size } = new Set(floor.rooms.map(({ name }, at) => name || at));
      const loaded = floor.image && this._picture(floor.image).node;
      const look = (ask) => (ask ? () => { this._asking = "rooms"; this._render(); } : () => this._findRooms(loaded));
      return el("div", { className: "card" }, el("h2", {}, this._outside ? texts.mode : this._texts.modes.rooms),
        el("p", { role: "status" }, size ? this._fill(size === 1 ? texts.count_one : texts.count, { number: size })
          : this._nothing ? texts.nothing : texts.none_yet),
        size > 0 ? el("div", {}, this._nextButton(floor))
          : this._outside && el("div", {}, this._button("run", null, texts.ready, () => this._setMode("devices"))),
        floor.signs?.length > 0 && el("p", { role: "status" }, this._fill(this._texts.signs.found, { number: floor.signs.length })),
        this._buildParts(floor, size),
        size > 0 && !this._outside && this._openingsPart(floor, loaded),
        size > 0 && el("p", { className: "muted" }, texts.corner),
        loaded && (this._asking === "rooms"
          ? el("div", { className: "row" }, el("p", { role: "alert" }, texts.sure), this._button("btn danger", null, texts.yes, look(false), { disabled: Boolean(this._busy) }),
            this._button("btn", null, this._texts.cancel, () => { this._asking = null; this._render(); }))
          : el("div", {}, this._button("btn", "mdi:auto-fix", texts.again, look(size > 0), { disabled: Boolean(this._busy) }))));
    }
    // All parts of an L get the name.
    const setName = (name) => {
      const clean = name.trim().replace(/\s+/g, " ") || this._freshName(floor.rooms);
      const named = floor.rooms.map((other) => (other === room || (room.name && other.name === room.name) ? { ...other, name: clean } : other));
      const whole = this._oneShape(named.filter((other) => other.name === clean));
      // Its place in the list stays, and with it the colours of all rooms.
      const first = named.findIndex((other) => other.name === clean);
      const rooms = whole.length > 1 ? named : named.filter((other, at) => at === first || other.name !== clean)
        .map((other) => (other.name === clean ? whole[0] : other));
      this._room = whole.length > 1 ? index : first;
      this._piece = this._marking = null;
      this._saveRooms(floor, rooms);
    };
    const unnamed = UNNAMED.test(room.name);
    // A part of an L may be a room of its own, like a toilet next to the hall.
    const part = Boolean(room.name) && floor.rooms.some((other) => other !== room && other.name === room.name);
    const used = new Set(floor.rooms.filter((other) => other.name !== room.name).map(({ name }) => name));
    // Rooms that are drawn already come last: they are only wanted for an L.
    const usual = this._outside ? texts.names : [];
    // A room of the house that is drawn already is nowhere in the garden.
    const inside = new Set(this._outside ? this._gateway.floors.filter((other) => other !== floor).flatMap((other) => other.rooms.map(({ name }) => name)) : []);
    const names = [...new Set([...usual, ...this._gateway.devices.map((device) => this._roomOf(device))
      .filter((name) => name && name.length <= NAME_LENGTH && !inside.has(name))])]
      .sort((a, b) => usual.includes(b) - usual.includes(a) || used.has(a) - used.has(b) || a.localeCompare(b, this._german ? "de" : "en", { numeric: true }));
    const own = el("input", { type: "text", value: names.includes(room.name) || unnamed ? "" : room.name, maxLength: NAME_LENGTH, placeholder: texts.own,
      "aria-label": texts.own, onchange: () => { if (own.value.trim() || !(names.includes(room.name) || unnamed)) setName(own.value); } });
    own.dataset.focus = `own ${index}`;
    own._was = own.value;
    const chip = (name) => {
      const node = this._button("chip", used.has(name) ? "mdi:check" : null, name, () => setName(name === room.name ? "" : name),
        { "aria-pressed": String(name === room.name) });
      node.dataset.focus = `name ${name}`;
      return node;
    };
    // Names that other rooms have are only wanted for an L, so they stay folded.
    const [taken, free] = [true, false].map((is) => names.filter((name) => used.has(name) === is));
    const more = el("details", { className: "more", open: Boolean(this._moreNames), ontoggle: () => { this._moreNames = more.open; } },
      el("summary", {}, texts.more_names), el("div", { className: "choices" }, ...taken.map(chip)));
    return el("div", { className: "card" }, ...this._pieceParts(floor, index), el("h2", {}, texts.name),
      free.length > 0 && el("div", { className: "choices" }, ...free.map(chip)), own,
      taken.length > 0 && more, !this._piece && el("p", { className: "muted" }, texts.shape),
      !this._piece && floor.rooms.length > 1 && el("p", { className: "muted" }, texts.join_keys),
      el("div", { className: "row actions" }, this._nextButton(floor),
        this._button("btn", "mdi:plus", texts.another, () => { this._room = null; this._denting = false; this._building = true; this._render(); }),
        part && this._button("btn", "mdi:vector-difference", texts.apart,
          () => this._setRoom(floor, index, { ...room, name: this._freshName(floor.rooms) })),
        this._button("btn danger", "mdi:delete-outline", texts.remove, () => {
          this._room = this._marking = null;
          this._saveRooms(floor, floor.rooms.filter((other) => other !== room));
        })));
  }

  /** On to the next room without a name, and to the devices after the last one. */
  _nextButton(floor) {
    const texts = this._roomTexts;
    const { name: now } = floor.rooms[this._room] || {};
    const next = floor.rooms.findIndex(({ name }) => UNNAMED.test(name) && (!name || name !== now));
    const node = next < 0 ? this._button("run", null, texts.ready, () => this._setMode("devices"))
      : this._button("run", null, this._room === null ? texts.start : texts.next, () => {
        this._room = next;
        this._piece = null;
        this._denting = false;
        this._closer();
        this._frame.scrollIntoView({ block: "nearest" });
      });
    node.dataset.focus = "next";
    return node;
  }

  /** The rooms marked besides the chosen one. */
  get _markedRooms() {
    const { floor, room, others } = this._marking || {};
    return this._room !== null && room === this._room && floor === this._floor.id ? others.filter((at) => this._floor.rooms[at]) : [];
  }

  _markMore(index) {
    const now = this._markedRooms;
    this._marking = { floor: this._floor.id, room: this._room, others: now.includes(index) ? now.filter((at) => at !== index) : [...now, index] };
    this._piece = null;
    this._denting = this._joinNote = false;
    this._render();
  }

  /** Make one room of several that lie side by side. */
  _join(floor, index, others) {
    const room = floor.rooms[index];
    const left = others.map((at) => floor.rooms[at]);
    let whole = room;
    // One after the other, so that a row of rooms works whatever was marked first.
    for (let next = 0; next >= 0 && left.length;) {
      next = left.findIndex((other) => joinedOf(whole, other));
      if (next >= 0) whole = shaped(whole, joinedOf(whole, left.splice(next, 1)[0]));
    }
    this._piece = null;
    if (left.length) { this._joinNote = true; this._denting = "join"; this._render(); return; }
    this._denting = this._joinNote = false;
    this._marking = null;
    // The name somebody gave wins over one that was only counted.
    const gone = others.map((at) => floor.rooms[at]);
    const name = [room, ...gone].map((one) => one.name).find((one) => one && !UNNAMED.test(one)) || room.name;
    const joint = { ...whole, name };
    const rooms = floor.rooms.filter((one) => !gone.includes(one)).map((one) => (one === room ? joint : one));
    this._room = rooms.indexOf(joint);
    this._saveRooms(floor, rooms);
  }

  /** Make two rooms of one: an L where it bends, any other along the middle. */
  _split(floor, index) {
    const room = floor.rooms[index];
    const [left, top, right, bottom] = room.box;
    const boxes = boxesOf(room);
    let parts;
    if (boxes.length > 1) {
      // Pieces of the rest that touch each other stay together.
      const [first, ...rest] = boxes.map((box) => ({ name: "", box }));
      const whole = united(rest);
      parts = [first, ...(whole ? [shaped(first, whole)] : rest)];
    } else {
      const axis = (right - left) * this._ratio(floor) >= bottom - top ? 0 : 1;
      const middle = (room.box[axis] + room.box[axis + 2]) / 2;
      if (middle - room.box[axis] < ROOM_SIDE) return;
      parts = [true, false].map((before) => shaped(room, clipped(cornersOf(room), axis, middle, before)));
    }
    if (floor.rooms.length + parts.length - 1 > MOST_ROOMS) return;
    const rooms = floor.rooms.map((other) => (other === room ? { ...parts[0], name: room.name } : other));
    for (const part of parts.slice(1)) rooms.push({ ...part, name: this._freshName(rooms) });
    this._room = rooms.length - 1;
    this._piece = null;
    this._denting = false;
    this._saveRooms(floor, rooms);
  }

  /** Which drawn rooms a device may belong to, the likeliest first, and whether there is no doubt. */
  _roomsFor(device, rooms) {
    const level = (text) => NAME_HINTS.slice(0, 4).findIndex((words) => words.test(text));
    // "Flur OG" is the hall of the upper floor.
    const plain = (text) => wordsOf(text).filter((word) => !/^([ekoud]g|erdgeschoss|obergeschoss|dachgeschoss|untergeschoss|keller)$/.test(word));
    const areas = Object.values(this._hass?.areas || {});
    const area = device.room && areas.find(({ name }) => name === device.room);
    // Where areas have floors, one without is rather a group such as "Alarm system" than a room.
    const group = area && !area.floor_id && areas.some(({ floor_id: on }) => on);
    const hint = [device.room, area && this._hass.floors?.[area.floor_id]?.name, device.name].map((text) => level(text || "")).find((at) => at >= 0)
      // The front door is on the ground floor.
      ?? (/haust(ü|ue)r|front door/i.test(device.name) ? 0 : -1);
    const answer = (found, sure) => {
      const here = found.length > 1 && hint >= 0 ? found.filter(({ floor }) => level(floor.name) === hint) : [];
      const choices = here.length ? here : found;
      // "Flur OG" is not the hall of the ground floor, even if no other is drawn yet.
      return { choices, sure: sure && choices.length === 1 && (hint < 0 || [-1, hint].includes(level(choices[0].floor.name))) };
    };
    if (device.room) {
      const exact = rooms.filter(({ name }) => name === device.room);
      if (exact.length) return answer(exact, true);
      const words = plain(device.room).sort().join(" ");
      const same = words ? rooms.filter(({ name }) => plain(name).sort().join(" ") === words) : [];
      if (same.length) return answer(same, true);
      const some = rooms.filter(({ name }) => plain(name).some((word) => plain(device.room).includes(word)));
      if (some.length) return answer(some, false);
    }
    const words = plain(device.name);
    const named = rooms.map((room) => [room, plain(room.name)]).filter(([, own]) => own.length && own.every((word) => words.includes(word)));
    if (named.length) {
      // "Bad oben" rather than "Bad".
      const most = Math.max(...named.map(([, own]) => own.length));
      const best = named.filter(([, own]) => own.length === most).map(([room]) => room);
      return answer(best, (!device.room || group) && !NAMED_AFTER_OTHERS.has(this._kind(device.id)));
    }
    const whole = (text) => text.toLowerCase().replace(/ä/g, "ae").replace(/ö/g, "oe").replace(/ü/g, "ue").replace(/ß/g, "ss");
    const parts = whole(device.name).split(/[^a-z0-9]+/);
    return answer(rooms.filter(({ floor, name }) => {
      const start = whole(name);
      return !isOutside(floor.name) && start.length > 2 && parts.some((part) => part.startsWith(start) && ROOM_AND_DEVICE.test(part.slice(start.length)));
    }), false);
  }

  /** Devices without a place and the rooms they may belong to. */
  _homes() {
    const rooms = this._gateway.floors.flatMap((floor) => [...new Set(floor.rooms.filter((room) => !UNNAMED.test(room.name) && !(isTree(room) && isOutside(floor.name))).map(({ name }) => name))]
      .map((name) => ({ floor, name })));
    return rooms.length ? this._waiting.filter(({ id }) => id !== GATEWAY).map((device) => ({ ...device, ...this._roomsFor(device, rooms) })) : [];
  }

  /** Devices without a place whose room is drawn on this floor. */
  _atHome() {
    return this._homes().filter(({ sure, choices: [first] }) => sure && first.floor === this._floor).map((device) => ({ ...device, room: device.choices[0].name }));
  }

  /** Ask where a device belongs if its area and its name leave that open. */
  _askCard() {
    const texts = this._texts.homes;
    const open = this._homes().filter(({ id, sure, choices }) => !sure && !this._notNow.has(id) && choices.some(({ floor }) => floor === this._floor));
    if (!open.length) return null;
    return el("div", { className: "card homes" }, el("h2", {}, texts.title), el("p", { className: "muted" }, texts.text),
      ...open.slice(0, QUESTIONS).map((device) => {
        const title = el("p", {}, icon(KIND_ICONS[this._kind(device.id)]), el("b", {}, device.name));
        const chip = (key, sign, text, run) => {
          const node = this._button("chip", sign, text, run);
          node.setAttribute("aria-label", `${device.name}: ${text}`);
          node.dataset.focus = `home ${device.id} ${key}`;
          return node;
        };
        const other = device.choices.some(({ floor }) => floor !== this._floor);
        return el("div", { className: "home", role: "group", "aria-label": device.name }, title, device.room && el("p", { className: "muted" }, this._fill(texts.area, { room: device.room })),
          el("div", { className: "choices" }, ...device.choices.slice(0, 4).map(({ floor, name }) => chip(`${floor.id} ${name}`, null, other ? `${name}, ${floor.name}` : name,
            () => this._fillRooms(floor, [{ ...device, room: name }]))),
          chip("later", null, texts.later, () => { this._notNow.add(device.id); this._render(); })));
      }),
      open.length > QUESTIONS && el("p", { className: "muted" }, this._fill(open.length === QUESTIONS + 1 ? texts.more_one : texts.more, { number: open.length - QUESTIONS })));
  }

  /** The free place nearest to the middle of a room, for what looks around from the ceiling. */
  _nearMiddle(floor, room, ratio) {
    const [left, top, right, bottom] = roomyBox(room);
    const [x, y] = [(left + right) / 2, (top + bottom) / 2];
    const key = this._keyOf(floor, room);
    const others = Object.keys(floor.places).map((id) => this._spotOf(floor, id));
    const reach = Math.min((right - left) * ratio, bottom - top) / 2;
    for (let far = 0; far < reach; far += 0.02) {
      const steps = far ? 12 : 1;
      for (let step = 0; step < steps; step += 1) {
        const angle = step * Math.PI * 2 / steps;
        const at = [x + Math.cos(angle) * far / ratio, y + Math.sin(angle) * far].map((value) => Math.round(value * 10000) / 10000);
        if (this._roomAt(floor, at) === key && !others.some((other) => Math.hypot((other[0] - at[0]) * ratio, other[1] - at[1]) < 0.07)) return at;
      }
    }
    return null;
  }

  /** Spread devices in their rooms, so that each only has to be moved a little. */
  _fillRooms(floor = this._floor, waiting = this._atHome(), signs = floor.signs || []) {
    const ratio = this._ratio(floor);
    for (const name of new Set(waiting.map((device) => device.room))) {
      const devices = waiting.filter((device) => device.room === name);
      const room = floor.rooms.filter((other) => other.name === name).reduce((a, b) => (area(b) > area(a) ? b : a));
      // An electrical plan tells where in the room they are.
      const free = signs.filter(({ at }) => this._roomAt(floor, at) === name);
      const taken = new Set();
      const rest = devices.filter(({ id }) => {
        const kinds = SIGNS_FOR[this._kind(id)] || [];
        const sign = kinds.flatMap((kind) => free.filter((one) => one.kind === kind && !taken.has(one)))[0];
        if (!sign) return true;
        taken.add(sign);
        this._place(id, sign.at, floor);
        return false;
      });
      if (taken.size) this._saveSigns(floor, floor.signs.filter((sign) => !taken.has(sign)));
      if (!rest.length) continue;
      // Blinds, windows and doors go to the longest outer wall of the room, side by side.
      const [wall] = this._outerWalls(floor).filter(({ key }) => key === this._keyOf(floor, room)).sort((a, b) => b.long - a.long);
      const inWall = wall ? rest.filter(({ id }) => IN_WALL.has(this._kind(id))) : [];
      const drawn = this._windows(floor).openings.map((one) => ({ ...one, devices: [...one.devices] }));
      // The handle "Terrace" belongs to the window with the blind "Terrace".
      const place = wordsOf(name);
      const own = new Map(inWall.map(({ id }) => [id, wordsOf(this._nameOf(id)).filter((word) => word.length > 2 && !place.includes(word) && !WINDOW_WORDS.test(word))]));
      const shares = (id, other) => (this._kind(id) === "cover") !== (this._kind(other) === "cover") && own.get(id).some((word) => own.get(other)?.includes(word));
      const paired = (id) => inWall.some(({ id: other }) => shares(id, other));
      const order = [...inWall].sort((a, b) => (this._kind(b.id) === "cover") - (this._kind(a.id) === "cover") || paired(b.id) - paired(a.id));
      const blinds = order.filter(({ id }) => {
        const key = this._keyOf(floor, room);
        const one = this._openingFor(floor, drawn.filter(({ devices }) => devices.some((other) => shares(id, other))), id, key) || this._openingFor(floor, drawn, id, key);
        if (!one) return true;
        one.devices.push(id);
        // A little into the room, so that it stays a device of this one.
        const deep = 0.02 * one.big;
        const inside = [1, -1].map((way) => [share(one.at[0] - way * one.out[0] * deep / ratio), share(one.at[1] - way * one.out[1] * deep)]);
        this._place(id, inside.find((at) => this._roomAt(floor, at) === this._keyOf(floor, room)) || inside[0], floor);
        return false;
      });
      blinds.forEach(({ id }, number) => this._place(id, this._behind(wall, wall.long * (number + 0.5) / blinds.length, ratio), floor));
      // Detectors belong to the middle of the ceiling, smoke first, a wind sensor in front of the house.
      const looking = isOutside(floor.name) ? [] : rest.filter(({ id }) => STARTS_IN_MIDDLE.has(this._kind(id)))
        .sort((one, other) => (this._kind(other.id) === "smoke") - (this._kind(one.id) === "smoke"));
      const centred = new Set(looking.filter(({ id }) => {
        const at = this._nearMiddle(floor, room, ratio);
        if (at) this._place(id, at, floor);
        return at;
      }));
      const winds = wall ? rest.filter(({ id }) => this._kind(id) === "wind") : [];
      winds.forEach(({ id }, number) => this._place(id, this._behind(wall, wall.long * (number + 0.25) / winds.length, ratio, -WALL_SIDE), floor));
      // Switches, sockets and the heating hang at a wall, lamps and sensors stay in the room.
      const others = rest.filter((device) => {
        if (inWall.includes(device) || winds.includes(device) || centred.has(device)) return false;
        const at = (this._wallish(device.id) || STARTS_AT_WALL.has(this._kind(device.id))) && this._besideWall(floor, this._keyOf(floor, room), device.id);
        if (at) this._place(device.id, at, floor);
        return !at;
      });
      if (!others.length) continue;
      const spots = this._spots(floor, room, others.length, ratio);
      others.forEach(({ id }, number) => this._place(id, spots[number % spots.length], floor));
    }
    this._selected = null;
    this._render();
  }

  /** Places for some devices in a room, clear of smaller rooms on it and of what is there already. */
  _spots(floor, room, number, ratio) {
    // The name of the room is at the top.
    const space = roomyBox(room);
    const box = [space[0], space[1] + Math.min(0.05, (space[3] - space[1]) / 5), space[2], space[3]];
    const [width, height] = [box[2] - box[0], box[3] - box[1]];
    const smaller = floor.rooms.filter((other) => other.name !== room.name && area(other) < area(room));
    const taken = Object.values(floor.places);
    let all = [];
    for (let cells = number; cells <= number * 4 + 12; cells += 1) {
      const columns = Math.min(cells, Math.max(1, Math.round(Math.sqrt(cells * width * ratio / height))));
      const rows = Math.ceil(cells / columns);
      all = Array.from({ length: cells }, (_, cell) => [box[0] + width * (cell % columns + 0.5) / columns,
        box[1] + height * (Math.floor(cell / columns) + 0.5) / rows].map((value) => Math.round(value * 10000) / 10000));
      const free = all.filter((at) => !smaller.some((other) => inside(other, at))
        && !taken.some((other) => Math.hypot((other[0] - at[0]) * ratio, other[1] - at[1]) < 0.07));
      if (free.length >= number) return free;
    }
    return all;
  }

  // -- the whole house ------------------------------------------------------------

  _showHouse() {
    this._farther();
    this._finishRooms();
    this._house = true;
    this._editing = this._adding = false;
    this._forgetNew();
    this._open = this._room = this._asking = this._listed = null;
    this._raised = performance.now();
    this._render();
  }

  /** All plans of the home seen from the side: the floors above each other, what is outside next to them. */
  _houseDrawing() {
    const plans = this._gateway.floors.filter(({ unit }) => unit === this._floor.unit);
    const beside = plans.filter(({ name }) => isOutside(name) || APART.test(name));
    // From the attic down to the cellar; what has another name keeps its place in the order of the plans.
    const height = ({ name }) => [1, 2, 3, 0].find((_, at) => NAME_HINTS[at].test(name)) ?? 1.5;
    const floors = plans.filter((floor) => !beside.includes(floor)).map((floor, at) => [floor, height(floor) + at / 100]).sort((a, b) => b[1] - a[1]).map(([floor]) => floor);
    const card = this._selected !== null || this._listed || this._link;
    this._drawnFor = this._content.clientWidth;
    const wide = Math.max(280, (this._drawnFor || 800) - (card ? this._besideWidth : 0) - 2);
    const two = wide >= 640 && floors.length > 0 && beside.length > 0;
    const pad = wide >= 640 ? 22 : 12;
    let columns = two ? [[floors, pad, wide * 0.56 - pad], [beside, wide * 0.56 + pad, wide * 0.44 - 2 * pad]] : [[[...floors, ...beside], pad, wide - 2 * pad]];
    // Smaller where that brings all floors into the window at once; on a phone the page is scrolled.
    const arranged = (smalls = []) => columns.flatMap(([list, x, room], number) => {
      const small = smalls[number] ?? 1;
      let y = 14;
      const column = list.map((floor) => {
        const outside = isOutside(floor.name);
        const ratio = this._ratio(floor);
        const box = outside || !floor.rooms.length ? [0, 0, 1, 1] : this._extent(floor);
        const [across, deep] = [(box[2] - box[0]) * ratio, box[3] - box[1]];
        // The same width for each floor, and none gets too tall.
        const scale = small * Math.min(room / (across + deep * SLANT), room * 0.62 / (deep * FLAT));
        const level = { floor, ratio, box, scale, outside, x: x + (room - (across + deep * SLANT) * scale) / 2, y: y + 30, high: deep * FLAT * scale, across: across * scale, deep: deep * scale };
        y = level.y + level.high + 26;
        return level;
      });
      for (const level of column) level.end = y;
      return column;
    });
    const size = Math.min(34, Math.max(22, columns[0][2] * 0.05));
    let levels = arranged();
    if (wide >= 640) {
      const fit = ([list]) => {
        const names = 14 + 56 * list.length;
        const end = Math.max(...levels.filter(({ floor }) => list.includes(floor)).map((level) => level.end));
        return Math.min(1, Math.max(0.66, (window.innerHeight - 350 - names) / (end - names)));
      };
      const small = fit(columns[0]);
      if (two && small < 1) {
        // What the house does not need is for the garden.
        const room = columns[0][2] * small;
        columns = [[floors, pad, room], [beside, room + 3 * pad, wide - room - 4 * pad]];
        levels = arranged();
        levels = arranged([1, fit(columns[1])]);
      } else levels = arranged(columns.map(fit));
    }
    const total = Math.max(...levels.map(({ end }) => end));
    // The garden lies at the foot of the house.
    if (two) for (const level of levels) level.y += total - level.end;
    const spot = ({ x, y, box, scale, ratio }, at) => [x + (at[0] - box[0]) * ratio * scale + (box[3] - at[1]) * scale * SLANT, y + (at[1] - box[1]) * scale * FLAT];
    const back = svg("svg", { class: "storeys", viewBox: `0 0 ${wide} ${total}`, "aria-hidden": "true" });
    const house = el("div", { className: "house", role: "group", "aria-label": this._texts.house_label }, back);
    house.style.height = `${total}px`;
    house.style.setProperty("--dot", `${size}px`);
    // Fine lines down the corners hold the floors together.
    const stack = levels.filter(({ floor }) => floors.includes(floor));
    stack.slice(1).forEach((lower, at) => {
      const upper = stack[at];
      for (const corner of [[0, 3], [2, 3], [2, 1]]) {
        const [from, to] = [upper, lower].map((level) => spot(level, corner.map((wall) => (wall < 2 ? Math.min : Math.max)(...(level.floor.rooms.length ? level.floor.rooms : [level]).map(({ box }) => box[wall])))));
        back.append(svg("line", { class: "column", x1: from[0], y1: from[1], x2: to[0], y2: to[1] }));
      }
    });
    const ends = this._ends();
    const where = new Map();
    const marks = [];
    for (const [number, level] of levels.entries()) {
      const { floor, ratio, box, scale, outside } = level;
      const [width, height] = sizeOf(ratio);
      const [zero, right, down] = [[0, 0], [1, 0], [0, 1]].map((at) => spot(level, at));
      const flat = `matrix(${(right[0] - zero[0]) / width} 0 ${(down[0] - zero[0]) / height} ${(down[1] - zero[1]) / height} ${zero[0]} ${zero[1]})`;
      const glow = svg("g", { class: "glow" });
      const storey = svg("g", { class: "storey" });
      storey.dataset.level = String(number);
      const plate = () => (floor.rooms.length && !outside ? floor.rooms.map((room) => svg("path", { d: outline(room, width, height) }))
        : [svg("rect", { width, height })]);
      // The edge of the plate, seen from the front.
      for (let off = outside ? 5 : 9; off > 0; off -= 1) storey.append(svg("g", { transform: `translate(0 ${off})` }, svg("g", { class: "plate", transform: flat }, ...plate())));
      const drawing = this._walls(floor, ratio, false, glow, Math.max(box[2] - box[0], box[3] - box[1]), outside);
      const own = `level-${number}`;
      for (const node of drawing.querySelectorAll("*")) {
        // Several drawings in one page: each needs its own names for its colours.
        if (node.id) node.id = `${own}-${node.id}`;
      }
      const plan = svg("g", { transform: flat });
      if (!floor.rooms.length) plan.append(svg("g", { class: "plain" }, ...plate()));
      plan.append(...drawing.childNodes);
      storey.append(plan);
      back.append(storey);
      const places = Object.keys(floor.places).filter((id) => id === GATEWAY || this._gateway.loaded).map((id) => [id, this._spotOf(floor, id)]);
      const crowds = this._crowds(floor, places, ratio * scale, scale * FLAT * 1.3, size);
      const hidden = new Set([...crowds.values()].flatMap(({ ids }) => ids.filter((id) => id !== this._selected && !ends.has(id))));
      const single = places.filter(([id]) => !hidden.has(id));
      this._above = null;
      const put = (node, at) => {
        const [x, y] = spot(level, at);
        node.style.left = `${x}px`;
        node.style.top = `${y}px`;
        node.dataset.level = String(number);
        marks.push(node);
      };
      for (const [key, crowd] of crowds) {
        const node = this._crowd(key, crowd, single.map(([, at]) => at), ratio, glow, ratio * scale, scale);
        put(node, ["left", "top"].map((side) => parseFloat(node.style[side]) / 100));
      }
      for (const [id, at] of single) {
        where.set(id, spot(level, at));
        put(this._mark(house, id, at, glow, ratio), at);
      }
      for (const node of plan.querySelectorAll("*")) {
        for (const name of ["fill", "stroke", "clip-path"]) {
          const value = node.getAttribute(name);
          if (value?.startsWith("url(#")) node.setAttribute(name, value.replace("url(#", `url(#${own}-`));
        }
      }
      // Names of rooms, where they fit.
      const names = outside ? [] : [...new Set(floor.rooms.map((room) => room.name))].filter((name) => !UNNAMED.test(name));
      for (const name of names) {
        const room = roomyBox(floor.rooms.filter((other) => other.name === name).reduce((a, b) => (area(b) > area(a) ? b : a)));
        const [x, y] = spot(level, [(room[0] + room[2]) / 2, room[1]]);
        if ((room[2] - room[0]) * ratio * scale < name.length * 6.5 + 10 || (room[3] - room[1]) * scale * FLAT < size * 1.25 + 26) continue;
        const text = svg("text", { x: x - 6, y: y + 16, class: "room-name" });
        text.textContent = name;
        storey.append(text);
      }
      // Names only where they do not cover another one or a device; a tap tells the others.
      const full = [];
      const dots = single.map(([, at]) => spot(level, at));
      for (const mark of marks.filter((node) => node.dataset.level === String(number) && node.querySelector(".tag"))) {
        const tag = mark.querySelector(".tag");
        if (tag.children.length > 1) tag.lastElementChild.remove();
        mark.classList.remove("above");
        const [x, y] = ["left", "top"].map((side) => parseFloat(mark.style[side]));
        const half = Math.min(120, tag.textContent.length * 6.6) / 2 + 8;
        const one = [x - half, y + size / 2, x + half, y + size / 2 + 22];
        const covers = full.some((other) => one[0] < other[2] && one[2] > other[0] && one[1] < other[3] && one[3] > other[1])
          || dots.some(([u, v]) => (u !== x || v !== y) && u + size / 2 > one[0] && u - size / 2 < one[2] && v + size / 2 > one[1] && v - size / 2 < one[3]);
        if (covers && mark.dataset.focus !== `mark ${this._selected}`) tag.remove();
        else full.push(one);
      }
      const title = this._button("storey-name", outside ? "mdi:tree-outline" : null, floor.name, () => {
        this._house = false;
        this._listed = null;
        this._floorId = floor.id;
        this._render();
      }, { title: this._fill(this._texts.links.other_plan, { name: floor.name }) });
      title.dataset.focus = `storey ${floor.id}`;
      title.dataset.level = String(number);
      title.style.left = `${level.x}px`;
      title.style.top = `${level.y - 28}px`;
      marks.push(title);
    }
    house.append(...marks);
    if (ends.size || this._link) this._linkHouse(house, where, ends, wide, total);
    this._frame = el("div", { className: "frame whole-house" }, house);
    return this._frame;
  }

  /** The lines of the chosen device through the whole house. */
  _linkHouse(house, where, ends, width, height) {
    const picking = this._link?.step === "pick";
    house.classList.add("linking");
    house.classList.toggle("picking", picking);
    for (const mark of house.querySelectorAll(".mark")) {
      const id = mark.dataset.focus.slice(5);
      if (id === this._selected) mark.classList.add("source");
      else if (ends.has(id)) mark.classList.add(ends.get(id));
      else mark.classList.toggle("off", !picking || !this._targets(id).length);
    }
    const from = where.get(this._selected);
    if (!from) return;
    const lines = svg("svg", { class: "links", viewBox: `0 0 ${width} ${height}`, "aria-hidden": "true" });
    const way = ([x, y]) => {
      const side = Math.min(90, Math.abs(y - from[1]) * 0.35);
      return `M${from[0]} ${from[1]} C${from[0] + side} ${from[1] + (y - from[1]) * 0.25} ${x + side} ${from[1] + (y - from[1]) * 0.75} ${x} ${y}`;
    };
    const kinds = { linked: ["base", "run"], new: ["plan"], gone: ["gone"] };
    for (const [id, kind] of ends) {
      const to = where.get(id);
      if (to && id !== this._selected) lines.append(...["halo", ...kinds[kind]].map((name) => svg("path", { class: name, d: way(to) })));
    }
    house.append(lines);
    const source = house.querySelector(".mark.source");
    if (!picking || !source) return;
    const pulled = [svg("path", { class: "halo" }), svg("path", { class: "plan" })];
    let to = null;
    this._follow(house, source, ([x, y]) => {
      to = [from[0] + x * width, from[1] + y * height];
      lines.append(...pulled);
      for (const path of pulled) path.setAttribute("d", way(to));
    }, () => {
      const far = ([x, y]) => Math.hypot(x - to[0], y - to[1]);
      const [near] = [...where.keys()].filter((id) => id !== this._selected).sort((a, b) => far(where.get(a)) - far(where.get(b)));
      if (near && far(where.get(near)) < 30) { this._pick(near); return; }
      const full = [...house.querySelectorAll(".crowd")].find((node) => far([parseFloat(node.style.left), parseFloat(node.style.top)]) < 34);
      if (full) full.click();
      else this._render();
    });
  }

  /** The devices of a full room of the house, to choose or to link one. */
  _listedCard() {
    const floor = this._listed && this._gateway.floors.find(({ id }) => id === this._listed.floor);
    if (!floor) return null;
    const { key } = this._listed;
    const picking = this._link?.step === "pick";
    if (this._link && !picking) return null;
    const ends = this._ends();
    const ids = this._inRoom(floor, key).sort((a, b) => this._nameOf(a).localeCompare(this._nameOf(b), this._german ? "de" : "en", { numeric: true }));
    const close = this._button("btn round", "mdi:close", "", () => { this._listed = null; this._render(); }, { "aria-label": this._texts.house_back, title: this._texts.house_back });
    return el("div", { className: "card linkcard" }, el("div", { className: "row spread" }, el("h2", {}, `${key.startsWith("#") ? this._roomTexts.none : key} · ${floor.name}`), close),
      el("div", { className: "waiting" }, ...ids.map((id) => {
        const node = this._button("", ends.has(id) ? "mdi:link-variant" : KIND_ICONS[this._kind(id)], this._nameOf(id), () => { if (!picking) this._listed = null; this._tapDevice(id); },
          { "aria-pressed": String(id === this._selected || ends.has(id)), disabled: picking && (id === this._selected || (!ends.has(id) && !this._targets(id).length)) });
        node.dataset.focus = `listed ${id}`;
        return node;
      })));
  }

  /** The house takes itself apart: the floors rise to their places, then the devices and lines appear. */
  _raise() {
    this._shown = null;
    const since = performance.now() - (this._raised ?? -Infinity);
    if (since > 2200 || isCalm()) return;
    const play = (node, frames, delay, duration) => {
      if (since >= delay + duration) return;
      node.animate(frames, { delay, duration, easing: "cubic-bezier(.2, .8, .2, 1)", fill: "backwards" }).currentTime = since;
    };
    const storeys = [...this._frame.querySelectorAll(".storey")];
    const bottom = Math.max(...storeys.map((node) => node.getBoundingClientRect().bottom));
    storeys.forEach((node, at) => {
      const way = Math.max(0, bottom - node.getBoundingClientRect().bottom) * 0.8;
      play(node, [{ opacity: 0, transform: `translateY(${way}px)` }, { opacity: 1, offset: 0.35 }, { opacity: 1, transform: "none" }], (storeys.length - 1 - at) * 90, 800);
    });
    for (const node of this._frame.querySelectorAll(".column, .links, .storey-name")) play(node, [{ opacity: 0 }, { opacity: 1 }], 850, 400);
    const dots = [...this._frame.querySelectorAll(".mark, .crowd")];
    dots.forEach((node, at) => play(node.firstElementChild, [{ opacity: 0, scale: 0.3 }, { opacity: 1, scale: 1.1, offset: 0.7 }, { opacity: 1, scale: 1 }], 800 + at * Math.min(30, 500 / dots.length), 380));
  }

  /** Whether a tap gives a device its first place, even where another one is; otherwise it chooses that one. */
  _aims(event) {
    return this._editing && this._selected !== null && !this._floor.places[this._selected] && event.detail > 0;
  }

  /** The colour around a device on the floor of its room. */
  _light(id, at, glow, ratio) {
    const { level } = this._signal(id === GATEWAY ? null : this._device(id));
    if (level === "none") return null;
    const [width, height] = sizeOf(ratio);
    const light = svg("circle", { r: 150 * Math.min(1, Math.max(0.55, Math.sqrt(15 / Object.keys(this._homeOf(id).places).length))),
      fill: `url(#glow-${level})`, cx: at[0] * width, cy: at[1] * height });
    glow.append(light);
    return light;
  }

  /** The floor a device is on; the whole house shows several. */
  _homeOf(id) {
    return this._gateway.floors.find(({ places }) => places[id]) || this._floor;
  }

  /** Nobody needs the name of the room it is in in front of each device: that one stands there already. */
  _shortName(name, room) {
    const rest = room && name.toLowerCase().startsWith(room.toLowerCase()) ? name.slice(room.length) : "";
    return /^[\s\-_.:,/]+\S/.test(rest) ? rest.replace(/^[\s\-_.:,/]+/, "") : name;
  }

  _iconOf(id) {
    return this._isDoor(id) ? "mdi:door" : KIND_ICONS[this._kind(id)];
  }

  _mark(sheet, id, at, glow, ratio) {
    const texts = this._texts;
    const home = id === GATEWAY;
    const device = home ? null : this._device(id);
    const { level, dbm } = this._signal(device);
    const repeats = this._gateway.repeaters.some((other) => other.toUpperCase() === id);
    const name = this._nameOf(id);
    const value = dbm === null ? "–" : `${dbm} dBm`;
    const heat = this._heatOf(id);
    const source = heat && ["valve", "heating"].includes(this._kind(id));
    const warm = Boolean(heat) && this._isWarm(id);
    // A thermostat shows the temperature of its room.
    const degrees = heat && !source && typeof heat.temperature === "number" ? `${Math.round(heat.temperature)}°` : null;
    const label = home ? name : [name, warm && texts.heat.warm, degrees && this._degrees(texts.heat.now, heat), dbm === null ? null : value, texts.levels[level], repeats && texts.repeater].filter(Boolean).join(", ");
    const mark = el("button", { type: "button", className: home ? "mark home" : `mark ${level}`, title: label,
      "aria-label": label, "aria-pressed": String(this._selected === id) },
      el("span", { className: "dot" }, degrees === null ? icon(home ? "mdi:router-wireless" : this._iconOf(id)) : el("span", { className: "degrees" }, degrees)),
      warm && source && this._rising(), repeats && el("span", { className: "repeat" }, icon("mdi:repeat")),
      (this._names || this._open !== null) && el("span", { className: "tag" }, el("span", { className: "name" }, this._shortName(name, this._open ?? this._roomAt(this._homeOf(id), at))),
        this._names && !home && this._strengths && el("span", {}, value)));
    mark.dataset.focus = `mark ${id}`;
    const pane = !home && this._paneOf(this._homeOf(id), id);
    mark.classList.toggle("inwall", Boolean(pane));
    // At the side of the sheet the name goes into the room.
    if (pane && !this._house && Math.abs(pane.out[0]) > 0.5) mark.classList.add(pane.out[0] > 0 ? "at-right" : "at-left");
    mark.classList.toggle("warm", warm);
    mark.classList.toggle("calm", heat?.warm === false);
    // The page is drawn anew at any time; the movement goes on where it was.
    if (warm) mark.style.setProperty("--since", `-${Math.round(performance.now() % RISING)}ms`);
    mark.classList.toggle("above", Boolean(this._above?.has(id)));
    const [width, height] = sizeOf(ratio);
    const light = this._light(id, at, glow, ratio);
    const lamp = svg("circle", { class: "lamplight", r: 190, fill: "url(#glow-lamp)" });
    if (!home && ["light", "switch"].includes(this._kind(id))) glow.append(lamp);
    mark._lamp = lamp;
    const show = (place) => {
      // Whole even at the edge of the sheet, which cuts off what is beyond.
      [mark.style.left, mark.style.top] = place.map((value) => `clamp(var(--size) * .55, ${value * 100}%, 100% - var(--size) * .55)`);
      for (const node of [light, lamp]) if (node) { node.setAttribute("cx", place[0] * width); node.setAttribute("cy", place[1] * height); }
    };
    show(at);
    mark.addEventListener("click", (event) => {
      if (this._aims(event)) return;
      if (this._dropped) { this._dropped = false; return; }
      this._tapDevice(id);
    });
    if (!this._editing) return mark;
    mark.addEventListener("keydown", (event) => {
      const [x, y] = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[event.key] || [];
      if (x === undefined) return;
      event.preventDefault();
      const now = this._spotOf(this._floor, id);
      this._put(id, [share(now[0] + x * STEP), share(now[1] + y * STEP)], true, true);
    });
    this._drag(sheet, mark, id, show);
    return mark;
  }

  _deviceOf(entity) {
    return entity.device_id;
  }

  _isOwn(entity) {
    return entity.platform === "opus_greennet";
  }

  /** What Home Assistant has for each device: its outputs and the entity with the colour of its LED. */
  _outputs() {
    const entities = this._hass.entities || {};
    if (this._outputsOf !== entities) {
      this._outputsOf = entities;
      this._byDevice = new Map();
      // Every entity of the gateway's devices, also those that only measure.
      this._ownOf = new Map();
      for (const entity of Object.values(entities)) {
        const device = this._deviceOf(entity);
        if (!device) continue;
        const [domain] = entity.entity_id.split(".");
        const own = this._isOwn(entity);
        // Its own outputs, and a switch that Home Assistant shows as a light. Settings are no outputs.
        const output = !entity.entity_category && ((own && ["light", "switch", "cover"].includes(domain)) || (domain === "light" && entity.platform === "switch_as_x"));
        const led = own && domain === "select" && entity.translation_key === "led_color";
        const alarm = own && domain === "binary_sensor" && (!entity.entity_category || entity.translation_key?.startsWith("handle_"));
        if (own) {
          if (!this._ownOf.has(device)) this._ownOf.set(device, []);
          this._ownOf.get(device).push(entity);
        }
        if (!output && !led && !alarm) continue;
        if (!this._byDevice.has(device)) this._byDevice.set(device, { outputs: [], alarms: [], led: null });
        const found = this._byDevice.get(device);
        if (led) found.led = entity.entity_id;
        else (alarm ? found.alarms : found.outputs).push(entity.entity_id);
      }
    }
    return this._byDevice;
  }

  /** What the gateway is busy with, or that it only listens. */
  _gatewayLive() {
    const texts = this._texts.live;
    const id = this._gateway?.live_gateway;
    this._outputs();
    const own = id && this._ownOf.get(id) || [];
    // The state of the system stays available, to be able to say so.
    const system = own.find((entity) => entity.translation_key === "system_state");
    const ends = own.find((entity) => entity.translation_key === "learn_mode_end");
    const learn = ends && this._hass.states?.[ends.entity_id];
    // The job does not name its gateway, so with several of them it is not shown.
    const job = this._job?.state === "running" && this._gateways.length === 1 ? GATEWAY_JOBS[this._job.kind] : null;
    const doing = system && this._hass.states?.[system.entity_id]?.state === "offline" ? "offline" : job || (learn && Date.parse(learn.state) > Date.now() ? "learning" : null);
    return doing ? { tone: `busy ${doing}`, level: 1, text: texts[doing], icon: GATEWAY_ICONS[doing], on: true } : { tone: "", level: 1, text: texts.listening, icon: "mdi:router-wireless" };
  }

  /** Follow the jobs of the page “Backup” while this page is open. */
  async _followJobs() {
    const mine = this._following = {};
    try {
      const stop = await this._hass.connection.subscribeMessage((job) => {
        if (this._following !== mine) return;
        const before = this._job?.state;
        this._job = job && { kind: job.kind, state: job.state };
        if (before !== this._job?.state) this._showLive();
      }, { type: `${COMMAND_LINKS}/subscribe` });
      if (this._following === mine) mine.stop = stop;
      else Promise.resolve(stop()).catch(() => {});
    } catch (err) {
      // Without the backup page there are no jobs.
      if (err?.code !== "unknown_command") window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
    }
  }

  /** A short wave where a button was pressed, and at the gateway for any news from a device. */
  _showNews(before) {
    if (!before || !this._frame || !this._gateway?.live || isCalm()) return;
    this._outputs();
    const now = this._hass.states;
    const ping = (mark, name) => {
      if (!mark || mark.querySelector(".ping")) return;
      const wave = el("span", { className: `ping ${name}` });
      wave.addEventListener("animationend", () => wave.remove());
      mark.prepend(wave);
    };
    let heard = false;
    for (const [id, { id: registered }] of Object.entries(this._gateway.live)) {
      const news = (this._ownOf.get(registered) || []).filter(({ entity_id: name }) => before[name] && now[name] && before[name] !== now[name]
        && !["unavailable", "unknown"].includes(now[name].state) && before[name].state !== "unavailable");
      if (!news.length) continue;
      heard = true;
      const pressed = news.some(({ entity_id: name }) => name.startsWith("event."));
      // Behind the circle of a full room it is the room that shows it.
      if (pressed || TELLING.has(this._kind(id))) {
        ping(this._markOf(id) || [...this._frame.querySelectorAll(".crowd")].find(({ _ids: ids }) => ids?.includes(id)), pressed ? "pressed" : "told");
      }
    }
    if (heard) ping(this._markOf(GATEWAY), "heard");
  }

  _markOf(id) {
    return [...this._frame.querySelectorAll(".mark")].find((mark) => mark.dataset.focus === `mark ${id}`);
  }

  /** A measured value as short as an icon: "85 W", "1,2 kW". */
  _short(value, unit) {
    const [shown, name] = unit === "W" && Math.abs(value) >= 1000 ? [value / 1000, "kW"] : [value, unit];
    const digits = name === "W" || Math.abs(shown) >= 10 ? 0 : 1;
    return [new Intl.NumberFormat(this._german ? "de" : "en", { maximumFractionDigits: digits }).format(shown), name];
  }

  /** What a device is doing right now, or null: the classes of its mark, how bright it is, a word and another icon. */
  _liveOf(id) {
    if (id === GATEWAY) return this._gatewayLive();
    const live = this._gateway?.live?.[id];
    const all = live && this._hass.states && this._outputs();
    const texts = this._texts.live;
    if (all && ["meter", "clamp"].includes(this._kind(id))) {
      const measured = (name) => (this._ownOf.get(live.id) || []).map(({ entity_id: entity }) => this._hass.states[entity])
        .filter((state) => state?.attributes.device_class === name && Number.isFinite(Number(state.state)))
        .reduce((most, state) => (!most || Number(state.state) > Number(most.state) ? state : most), null);
      // A clamp may tell the current only; of three phases the highest counts.
      const power = measured("power") || measured("current");
      if (power) return { tone: Number(power.state) > 0 ? "draws" : "", level: 1, icon: null, on: Number(power.state) > 0,
        value: this._short(Number(power.state), power.attributes.unit_of_measurement || ""),
        text: this._fill(texts.draws, { power: `${new Intl.NumberFormat(this._german ? "de" : "en", { maximumFractionDigits: 1 }).format(Number(power.state))} ${power.attributes.unit_of_measurement || ""}`.trim() }) };
    }
    if (all && TELLING.has(this._kind(id))) return this._told(id, live.id);
    // Something that is switched and wakes the house: it counts before all other outputs.
    const alarms = all && this._gateway.alarms?.[id]?.filter(({ alarm }) => alarm);
    if (alarms?.length) {
      const raised = alarms.some(({ entity }) => this._hass.states[entity]?.state === "on");
      if (raised) return { tone: "alarm siren", level: 1, text: texts.siren, icon: "mdi:alarm-light", alarm: true };
      const heard = alarms.some(({ entity }) => ["on", "off"].includes(this._hass.states[entity]?.state));
      // Another output that is on must not look like a siren that is on.
      const others = this._gateway.alarms[id].filter(({ alarm, entity }) => !alarm && this._hass.states[entity]?.state === "on").length;
      return heard || others ? { tone: "", level: 1, icon: "mdi:alarm-light-outline",
        text: others ? this._fill(texts.partly, { on: others, all: this._gateway.alarms[id].length }) : texts.quiet } : null;
    }
    const found = all?.get(live.id);
    if (!found) return null;
    const known = (state) => state && !["unavailable", "unknown"].includes(state.state);
    const kind = this._kind(id);
    if (kind === "input" && found.alarms.length) {
      const high = found.alarms.some((entity) => this._hass.states[entity]?.state === "on");
      return { tone: high ? "on" : "", level: 1, text: high ? texts.on : texts.off, icon: null, on: high };
    }
    const classes = { smoke: ["smoke", "heat"], leak: ["moisture"], motion: ["motion", "occupancy"],
      handle: ["window", "door", "opening"], contact: ["window", "door", "garage_door", "opening"] }[kind];
    if (classes) {
      const sensors = found.alarms.map((entity) => this._hass.states[entity]).filter((state) => known(state) && classes.includes(state.attributes.device_class));
      const alarm = sensors.some(({ state }) => state === "on");
      if (["handle", "contact"].includes(kind)) {
        if (!sensors.length) return null;
        // A window handle has a sensor of its own for each position.
        const tilted = alarm && sensors.every(({ state, entity_id: name }) => state !== "on" || this._hass.entities[name]?.translation_key === "handle_tilt");
        return { tone: alarm ? `ajar${tilted ? " tilted" : ""}` : "shutin", level: 1, text: tilted ? texts.tilted : alarm ? texts.open : texts.closed, icon: null, on: alarm, wing: alarm };
      }
      if (kind === "motion") return sensors.length ? { tone: alarm ? "senses" : "", level: 1, text: alarm ? texts.motion : texts.still, icon: null, waves: alarm } : null;
      return alarm ? { tone: `alarm ${kind}`, level: 1, text: texts[kind], icon: null, alarm: true } : null;
    }
    const states = found.outputs.map((entity) => this._hass.states[entity]).filter(known);
    const of = (domain) => states.filter((state) => state.entity_id.startsWith(`${domain}.`));
    const covers = of("cover");
    if (covers.length) {
      const cover = covers.find(({ state }) => ["opening", "closing"].includes(state)) || covers[0];
      if (["opening", "closing"].includes(cover.state)) return { tone: `moving ${cover.state === "opening" ? "upward" : "downward"}`, level: 1, text: texts[cover.state], icon: null, slats: true,
        shut: Number.isFinite(cover.attributes.current_position) ? 1 - cover.attributes.current_position / 100 : 0.5 };
      const shut = covers.every(({ state, attributes }) => state === "closed" || attributes.current_position === 0);
      // Two blinds at one actuator have one number only while they are equally far open.
      const at = covers.every(({ attributes }) => attributes.current_position === cover.attributes.current_position) ? cover.attributes.current_position : undefined;
      return { tone: "", level: 1, shut: shut ? 1 : Number.isFinite(at) ? 1 - at / 100 : 0, icon: shut ? "mdi:window-shutter" : "mdi:window-shutter-open",
        value: Number.isFinite(at) ? [String(Math.round(at)), "%"] : null, blind: Number.isFinite(at),
        text: shut ? texts.closed : Number.isFinite(at) && at < 100 ? this._fill(texts.position, { percent: Math.round(at) }) : texts.open };
    }
    // A switch that is shown as a light counts once, as the light.
    const lights = of("light");
    const outputs = lights.length ? lights : of("switch");
    if (!outputs.length) return null;
    const on = outputs.filter(({ state }) => state === "on");
    if (!on.length) return { tone: "", level: 1, text: texts.off, icon: null };
    const bright = Math.max(...on.map(({ attributes }) => attributes.brightness ?? 255)) / 255;
    const set = this._hass.states[found.led];
    const led = known(set) ? set.state : live.led;
    const lamp = lights.length > 0;
    return { tone: ["red", "green"].includes(led) ? `on ${led}` : lamp ? "lit" : "on", level: Math.max(0.25, bright), icon: null, lamp, on: true,
      text: lamp && bright < 0.995 ? this._fill(texts.level, { percent: Math.max(1, Math.round(bright * 100)) }) : texts.on };
  }

  /** Show what is on without drawing the plan again. */
  /** What a device that measures shows: water first, then an open contact, then its values. */
  _told(id, registered) {
    const texts = this._texts.live;
    const own = (this._ownOf.get(registered) || []).map((entity) => [entity, this._hass.states[entity.entity_id]])
      .filter(([, state]) => state && !["unavailable", "unknown"].includes(state.state));
    const flag = (name) => own.find(([entity, { attributes }]) => entity.entity_id.startsWith("binary_sensor.") && attributes.device_class === name
      // Water within the last two weeks is no water now.
      && entity.translation_key !== "past_leak_detection")?.[1].state;
    if (flag("moisture") === "on") return { tone: "alarm leak", level: 1, text: texts.leak, icon: null, alarm: true };
    const format = new Intl.NumberFormat(this._german ? "de" : "en", { maximumFractionDigits: 1 });
    // The temperature of the devices of the heating stands on its own already.
    const values = [...(this._gateway.heating?.[id] ? [] : ["temperature"]), "humidity", "illuminance"].map((name) => own.find(([entity, { state, attributes }]) =>
      entity.entity_id.startsWith("sensor.") && attributes.device_class === name && Number.isFinite(Number(state)))?.[1])
      .filter(Boolean).map(({ state, attributes }) => `${format.format(Number(state))} ${attributes.unit_of_measurement || ""}`.trim());
    const contact = flag("opening");
    const text = [contact && (contact === "on" ? texts.open : texts.closed), ...values].filter(Boolean).join(" · ");
    if (!text) return null;
    return contact === "on" ? { tone: "ajar", level: 1, text, icon: null, on: true, wing: true } : { tone: "", level: 1, text, icon: null };
  }
  _showLive(fresh = false) {
    if (!this._frame || !this._gateways || !this._hass?.states) return;
    for (const mark of this._frame.querySelectorAll(".mark")) {
      const id = mark.dataset.focus.slice(5);
      const now = this._liveOf(id);
      const key = now ? `${now.tone} ${now.level} ${now.text}` : "";
      if (mark._live === key) continue;
      const before = mark._tone;
      mark._live = key;
      mark._tone = now?.tone || "";
      mark.classList.remove("lit", "on", "red", "green", "moving", "turned", "alarm", "smoke", "leak", "senses", "ajar", "tilted", "shutin", "upward", "downward", "draws", "busy", "siren", ...Object.keys(GATEWAY_ICONS), ...this._tones);
      mark.querySelectorAll(".wave, .beam, .fumes, .drawn").forEach((node) => node.remove());
      const drawn = now?.slats ? this._slats() : now?.wing ? this._wing(this._isDoor(id)) : now?.tone === "shutin" ? el("span", { className: "drawn tick" }, icon("mdi:check-bold"))
        // Water is not told by a temperature.
        : now?.alarm && mark.querySelector(".degrees") ? el("span", { className: "drawn warns" }, icon("mdi:water-alert")) : null;
      if (drawn) mark.querySelector(".dot").append(drawn);
      if (now?.alarm || now?.waves) mark.prepend(...this._alarm(id));
      if (now?.tone) mark.classList.add(...now.tone.split(" "));
      mark.style.setProperty("--level", String(now?.level ?? 1));
      mark._lamp?.classList.toggle("shines", Boolean(now?.lamp && now.on));
      mark._lamp?.style.setProperty("--level", String(now?.level ?? 1));
      mark.querySelector(".measured")?.remove();
      mark.classList.toggle("measures", Boolean(now?.value));
      mark.classList.toggle("blind", Boolean(now?.blind));
      if (now?.blind) mark.style.setProperty("--shut", `${Math.round(now.shut * 100)}%`);
      if (now?.value) mark.querySelector(".dot").append(el("span", { className: "measured" }, el("b", {}, now.value[0]), now.value[1]));
      const sign = mark.querySelector(".dot ha-icon");
      if (sign && now?.icon) sign.setAttribute("icon", now.icon);
      mark._label ??= mark.getAttribute("aria-label");
      const label = [mark._label, now?.text].filter(Boolean).join(", ");
      mark.title = label;
      mark.setAttribute("aria-label", label);
      // Only a change that happens while somebody looks is shown with a little jump.
      if (!fresh && before !== mark._tone && !now?.slats) { void mark.offsetWidth; mark.classList.add("turned"); }
    }
    for (const pane of this._frame.querySelectorAll(".window[data-window]")) {
      const now = this._liveOf(pane.dataset.window);
      const shutter = pane.querySelector(".shutter");
      if (shutter) shutter.style.transform = `scaleX(${now?.shut ?? 0})`;
      pane.classList.toggle("open", Boolean(now?.wing));
      pane.classList.toggle("tilted", Boolean(now?.wing) && now.tone.includes("tilted"));
      pane.classList.toggle("moves", Boolean(now?.slats));
    }
    for (const crowd of this._frame.querySelectorAll(".crowd")) {
      const lamps = (crowd._ids || []).filter((id) => { const now = this._liveOf(id); return now?.on && now.lamp; }).length;
      crowd.classList.toggle("lit", lamps > 0);
      crowd._label ??= crowd.getAttribute("aria-label");
      const alarm = (crowd._ids || []).find((id) => this._liveOf(id)?.alarm);
      if (Boolean(alarm) !== crowd.classList.contains("alarm")) {
        crowd.classList.toggle("alarm", Boolean(alarm));
        crowd.querySelectorAll(".wave, .beam, .fumes").forEach((node) => node.remove());
        if (alarm) crowd.prepend(...this._alarm(alarm));
      }
      const senses = !alarm && (crowd._ids || []).some((id) => this._liveOf(id)?.waves);
      if (senses !== crowd.classList.contains("senses")) {
        crowd.classList.toggle("senses", senses);
        if (!alarm) crowd.querySelectorAll(".wave").forEach((node) => node.remove());
        if (senses) crowd.prepend(...this._alarm(null));
      }
      const label = alarm ? `${this._liveOf(alarm).text} ${crowd._label}` : lamps ? `${this._fill(this._texts.live.lamps, { number: lamps })}, ${crowd._label}` : crowd._label;
      crowd.title = label;
      crowd.setAttribute("aria-label", label);
    }
    const line = this._content.querySelector(".facts .live");
    if (line) this._liveLine(line, this._selected);
  }

  /** A blind on its way: its slats travel through the window. */
  _slats() {
    const slats = svg("g", { class: "travel" }, ...[-6, 0, 6, 12, 18, 24].map((y) => svg("rect", { x: 5, y: y + 1, width: 14, height: 3.6, rx: 1 })));
    slats.style.animationDelay = `-${performance.now() % 900}ms`;
    return svg("svg", { class: "drawn", viewBox: "0 0 24 24", "aria-hidden": "true" }, svg("rect", { class: "pane", x: 4, y: 4, width: 16, height: 16, rx: 1.5 }),
      svg("svg", { x: 0, y: 4.6, width: 24, height: 14.8, viewBox: "0 4.6 24 14.8" }, slats));
  }

  /** A window that stands open or is tilted: its wing swings a little. */
  _wing(door = false) {
    return el("span", { className: `drawn window${door ? " entry" : ""}` }, el("span", { className: "wing" }));
  }

  /** Rings around a device that raises the alarm, and smoke above a smoke detector. */
  _alarm(id) {
    const waves = [0, -700, -1400].map((late) => {
      const wave = el("span", { className: "wave" });
      wave.style.animationDelay = `${late - (performance.now() % 2100)}ms`;
      return wave;
    });
    if (this._kind(id) === "siren") return [...waves, el("span", { className: "beam" })];
    if (this._kind(id) !== "smoke") return waves;
    const puffs = [[9, 7, 0], [18, 8, -900], [26, 6, -1800], [15, 6, -2700]].map(([x, size, late]) => {
      const puff = svg("circle", { cx: x, cy: 34, r: size });
      puff.style.animationDelay = `${late - (performance.now() % 3600)}ms`;
      return puff;
    });
    return [...waves, svg("svg", { class: "fumes", viewBox: "0 0 36 44", "aria-hidden": "true" }, ...puffs)];
  }

  _liveLine(line, id) {
    const now = this._liveOf(id);
    line.hidden = !now;
    line.textContent = now?.text || "";
    line.classList.toggle("alarm", Boolean(now?.alarm));
    line.classList.toggle("active", Boolean(now?.on || now?.waves || now?.slats));
    return line;
  }

  _rising() {
    const lines = [[6, 0], [16, -800], [26, -1600]].map(([x, late]) => {
      const line = svg("path", { d: `M${x} 24 q-5 -5 0 -10 t0 -10` });
      line.style.setProperty("--late", `${late}ms`);
      return line;
    });
    return svg("svg", { class: "rising", viewBox: "0 0 32 26", "aria-hidden": "true" }, ...lines);
  }

  /** What a device of the heating tells; its entities are newer than the last reading. */
  _heatOf(id) {
    const heat = this._gateway?.heating?.[id];
    const live = this._gateway?.live?.[id];
    if (!heat || !live || !this._hass?.states) return heat;
    this._outputs();
    const own = (this._ownOf.get(live.id) || []).map((entity) => [entity, this._hass.states[entity.entity_id]])
      .filter(([, state]) => state && !["unavailable", "unknown"].includes(state.state));
    const sensor = (...names) => own.find(([entity, { state }]) => entity.entity_id.startsWith("sensor.") && names.includes(entity.translation_key)
      && Number.isFinite(Number.parseFloat(state)))?.[1];
    const now = { ...heat };
    const climate = this._hass.config?.unit_system?.temperature === "°C" && own.find(([entity]) => entity.entity_id.startsWith("climate."))?.[1].attributes;
    const measured = own.find(([entity, { state, attributes }]) => entity.entity_id.startsWith("sensor.") && attributes.device_class === "temperature"
      && attributes.unit_of_measurement === "°C" && Number.isFinite(Number.parseFloat(state)) && !/setpoint|feed|outdoor/.test(entity.translation_key || ""))?.[1];
    const degrees = Number.isFinite(climate?.current_temperature) ? climate.current_temperature : measured && Number.parseFloat(measured.state);
    if (typeof heat.temperature === "number" && Number.isFinite(degrees)) now.temperature = degrees;
    if (typeof heat.target === "number" && Number.isFinite(climate?.temperature)) now.target = climate.temperature;
    const valve = typeof heat.valve === "number" && sensor("valve_position");
    if (valve) Object.assign(now, { valve: Number.parseFloat(valve.state), warm: Number.parseFloat(valve.state) > 0 });
    const load = this._kind(id) === "heating" && typeof heat.warm === "boolean" && (sensor("load") || sensor("power"));
    if (load) now.warm = Number.parseFloat(load.state) > 0;
    return now;
  }

  /** What the plan shows of the heating, to tell whether it has to be drawn anew. */
  _heatNow() {
    return Object.keys(this._gateway?.heating || {}).map((id) => {
      const { temperature, target, valve, warm } = this._heatOf(id);
      return [id, ...[temperature, target, valve].map((value) => value?.toFixed(1)), warm].join(" ");
    }).join("|");
  }

  /** Whether a radiator heats, or for a thermostat, one in its room. */
  _isWarm(id) {
    const heating = this._gateway.heating || {};
    if (["valve", "heating"].includes(this._kind(id))) return this._heatOf(id)?.warm === true;
    const room = this._roomOf(this._device(id));
    return Boolean(room) && Object.keys(heating).some((other) => this._heatOf(other)?.warm === true && this._roomOf(this._device(other)) === room);
  }

  _degrees(text, values) {
    const shown = new Intl.NumberFormat(this._german ? "de" : "en", { maximumFractionDigits: 1 });
    return this._fill(text, Object.fromEntries(Object.entries(values).map(([key, value]) => [key, typeof value === "number" ? shown.format(value) : value])));
  }

  /** What the chosen device of a heating tells, and that linking it has to wait for the gateway. */
  _heatParts(id) {
    const heat = this._heatOf(id);
    if (!heat) return [];
    const texts = this._texts.heat;
    const told = typeof heat.warm === "boolean";
    const lines = ["valve", "temperature", "target"].filter((key) => typeof heat[key] === "number")
      .map((key) => this._degrees(texts[key === "temperature" ? "now" : key], heat)).join(" · ");
    return [told && el("div", { className: `state${heat.warm ? " warm" : ""}` }, icon(heat.warm ? "mdi:radiator" : "mdi:radiator-disabled"), heat.warm ? texts.warm : texts.calm),
      lines && el("p", {}, lines)];
  }

  _heatLock(id) {
    if (this._editing || !HEATING.includes(this._kind(id)) || this._senderView()) return null;
    const texts = this._texts.heat;
    const note = el("p", { className: "muted", id: "heat-lock" }, `${texts.locked} ${this._gateway.heating_zones ? texts.later : texts.firmware}`);
    return el("div", { className: "linkcard facts" }, this._button("btn", "mdi:lock-outline", texts.link, () => {}, { disabled: true }), note);
  }

  /** A sign of the electrical plan that waits for its device. */
  _signNode(sign, index) {
    const label = this._fill(this._texts.signs.label, { kind: this._texts.signs.names[sign.kind] });
    const node = el("button", { type: "button", className: "sign", "aria-label": label, title: label, "aria-pressed": String(this._sign === index) }, icon(SIGN_ICONS[sign.kind]));
    node.dataset.focus = `sign ${index}`;
    node.style.left = `${sign.at[0] * 100}%`;
    node.style.top = `${sign.at[1] * 100}%`;
    node.addEventListener("click", (event) => {
      event.stopPropagation();
      if (this._dropped) return;
      const waits = this._selected !== null && !this._floor.places[this._selected];
      if (waits) { this._put(this._selected, sign.at); return; }
      this._sign = this._sign === index ? null : index;
      this._selected = null;
      this._render();
    });
    return node;
  }

  /** Choose the device for a sign, or correct what it stands for. */
  _signCard() {
    const texts = this._texts.signs;
    const floor = this._floor;
    const sign = this._editing && this._mode === "devices" && this._sign !== null ? floor.signs?.[this._sign] : null;
    if (!sign) return null;
    const close = this._button("btn round", "mdi:close", "", () => { this._sign = null; this._render(); }, { "aria-label": this._texts.close, title: this._texts.close });
    const here = this._roomAt(floor, sign.at);
    const waiting = this._waiting.filter(({ id }) => id !== GATEWAY);
    const fits = ({ id }) => (SIGNS_FOR[this._kind(id)] || []).includes(sign.kind);
    const row = (device) => {
      const node = this._button("", KIND_ICONS[this._kind(device.id)], device.name, () => { this._place(device.id, this._ontoSign(device.id, sign.at)); this._sign = null; this._render(); });
      node.dataset.focus = `sign for ${device.id}`;
      return node;
    };
    // Those of this room first.
    const near = (devices) => [...devices.filter(({ room }) => room && room === here), ...devices.filter(({ room }) => !room || room !== here)];
    const [good, others] = [true, false].map((is) => near(waiting.filter((device) => fits(device) === is)));
    const rest = floor.signs.filter((other) => other !== sign);
    const fold = (key, title, ...children) => {
      const node = el("details", { className: "more", open: Boolean(this[key]), ontoggle: () => { this[key] = node.open; } }, el("summary", {}, title), ...children);
      return node;
    };
    return el("div", { className: "card" }, el("div", { className: "row spread" }, el("h2", {}, texts.names[sign.kind]), close),
      el("p", {}, waiting.length ? texts.which : texts.nothing), good.length > 0 && el("div", { className: "waiting" }, ...good.map(row)),
      others.length > 0 && (good.length ? fold("_moreDevices", texts.others, el("div", { className: "waiting" }, ...others.map(row))) : el("div", { className: "waiting" }, ...others.map(row))),
      fold("_moreKinds", texts.wrong, el("div", { className: "choices" }, ...Object.entries(texts.names).map(([kind, name]) => {
        const node = this._button("chip", SIGN_ICONS[kind], name, () => { const at = this._sign; this._saveSigns(floor, floor.signs.map((other) => (other === sign ? { ...sign, kind } : other))); this._sign = at; this._render(); },
          { "aria-pressed": String(kind === sign.kind) });
        node.dataset.focus = `sign is ${kind}`;
        return node;
      }))),
      el("div", {}, this._button("btn danger", "mdi:delete-outline", texts.remove, () => { this._saveSigns(floor, rest); this._render(); })));
  }

  /** What the electrical plan told, as long as signs wait for a device. */
  _signsCard() {
    const texts = this._texts.signs;
    const floor = this._floor;
    if (!floor.signs?.length) return null;
    const count = (kind) => floor.signs.filter((sign) => sign.kind === kind).length;
    return el("div", { className: "card" }, el("h2", {}, texts.title), el("p", { className: "muted" }, texts.text),
      el("ul", { className: "counts" }, ...Object.entries(texts.names).filter(([kind]) => count(kind)).map(([kind, name]) => el("li", {}, icon(SIGN_ICONS[kind]), `${count(kind)} × ${name}`))),
      el("div", {}, this._button("btn", "mdi:delete-outline", texts.remove_all, () => { this._saveSigns(floor, []); this._render(); })));
  }

  _tapDevice(id) {
    this._sign = null;
    if (this._link) { this._pick(id); return; }
    this._selected = this._selected === id ? null : id;
    this._relay = null;
    this._stopTuning();
    this._render();
    // Below the plan the card would open out of sight.
    if (this._selected && !this._wide) {
      requestAnimationFrame(() => this._content.querySelector(".card.facts")?.scrollIntoView({ block: "nearest", behavior: isCalm() ? "auto" : "smooth" }));
    }
    if (this._selected && !this._editing) this._loadLinks();
  }

  /** Pull a device out of the list onto the plan. A finger scrolls the list and taps instead. */
  _carry(node, id) {
    node.addEventListener("pointerdown", (event) => {
      if (event.button || event.pointerType === "touch" || this._dragging) return;
      this._dropped = false;
      this._dragging = true;
      node.setPointerCapture(event.pointerId);
      let sign = null;
      const moving = (next) => {
        if (!sign && Math.hypot(next.clientX - event.clientX, next.clientY - event.clientY) < 6) return;
        if (!sign) {
          sign = el("div", { className: "carried" }, icon(id === GATEWAY ? "mdi:router-wireless" : KIND_ICONS[this._kind(id)]));
          this.shadowRoot.append(sign);
        }
        sign.style.left = `${next.clientX}px`;
        sign.style.top = `${next.clientY}px`;
      };
      const end = (next) => {
        for (const [type, listener] of [["pointermove", moving], ["pointerup", end], ["pointercancel", end]]) node.removeEventListener(type, listener);
        this._dragging = false;
        const stale = this._stale;
        this._stale = false;
        sign?.remove();
        if (sign) {
          // The click that follows chooses nothing.
          this._dropped = true;
          setTimeout(() => { this._dropped = false; });
        }
        const [seen, box] = [this._frame, this._paper].map((part) => part.getBoundingClientRect());
        const within = ({ left, right, top, bottom }) => next.clientX > left && next.clientX < right && next.clientY > top && next.clientY < bottom;
        if (sign && next.type === "pointerup" && within(seen) && within(box)) {
          this._put(id, [share((next.clientX - box.left) / box.width), share((next.clientY - box.top) / box.height)]);
        } else if (stale) setTimeout(() => this._render());
      };
      node.addEventListener("pointermove", moving);
      node.addEventListener("pointerup", end);
      node.addEventListener("pointercancel", end);
    });
  }

  /** Move a device with the mouse or a finger. */
  _drag(sheet, mark, id, show) {
    let to = null;
    this._follow(sheet, mark, (way) => {
      const start = this._spotOf(this._floor, id);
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
    // What it controls stays in view on the plans its lines lead to.
    if (id === null || (!this._house && !this._floor.places[id] && !this._ends().size)) return null;
    const texts = this._texts;
    const close = this._button("btn round", "mdi:close", "", () => { this._selected = null; this._render(); }, { "aria-label": texts.close, title: texts.close });
    const box = (...children) => el("div", { className: "card facts", role: "status" },
      el("div", { className: "row spread" }, el("h2", {}, this._nameOf(id)), close), ...children);
    if (id === GATEWAY) return box(this._liveLine(el("span", { className: "live" }), id), el("p", {}, texts.gateway_text));
    const device = this._device(id);
    if (device?.state === "radio") return box(el("p", {}, texts.radio), ...this._linkFacts());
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
    return box(el("p", { className: "muted" }, [texts.kinds[this._kind(id)], this._roomOf(device)].filter(Boolean).join(" · ")), this._liveLine(el("span", { className: "live" }), id), ...this._heatParts(id),
      el("div", { className: `state ${level}` }, icon(LEVEL_ICONS[level]), texts.levels[level]),
      texts.advice[level] && el("p", {}, texts.advice[level]),
      lines && el("p", {}, lines),
      days ? el("p", { className: "muted" }, values?.values.telegrams ? this._fill(texts.days_count, values.values) : texts.days_none)
        : device.last_seen && el("p", { className: "muted" }, this._fill(texts.heard, { when: this._ago(device.last_seen) })),
      repeats && el("p", { className: "muted" }, texts.repeater), ...this._relayParts(id), ...this._linkFacts(), ...this._alarmParts(id), this._heatLock(id), this._tuneButton(id));
  }

  /** An actuator does not know what hangs on it; an alarm system gets a look of its own. */
  _alarmParts(id) {
    const texts = this._texts.alarm;
    const outputs = this._gateway.alarms?.[id];
    if (this._editing || this._link || !outputs?.length) return [];
    const failed = this._alarmNote === id && this._warn(texts.failed);
    return [el("h3", {}, texts.title), el("div", { className: "row" }, ...outputs.map(({ channel, alarm }) => {
      const button = this._button("btn", alarm ? "mdi:checkbox-marked" : "mdi:checkbox-blank-outline", outputs.length > 1 ? this._fill(texts.output, { number: channel + 1 }) : texts.one,
        () => this._setAlarm(id, channel, !alarm), { "aria-pressed": String(alarm) });
      button.dataset.focus = `alarm ${channel}`;
      return button;
    })), outputs.some(({ alarm }) => alarm) && el("p", { className: "muted" }, texts.text), failed].filter(Boolean);
  }

  async _setAlarm(id, channel, on) {
    const gateway = this._gateway;
    this._alarmNote = null;
    try {
      const { symbol, outputs } = await this._send({ type: `${COMMAND}/set_alarm`, entry_id: gateway.entry_id, device_id: id, channel, on });
      // The plan may have been read again meanwhile.
      const now = this._gateways?.find(({ entry_id: entry }) => entry === gateway.entry_id) || gateway;
      now.symbols[id] = symbol;
      now.alarms[id] = outputs;
      // Whether it is chosen together with the others has changed as well.
      this._loadLinks();
    } catch (err) {
      tell(err);
      this._alarmNote = id;
    }
    if (this.isConnected) this._render();
  }

  /** Switch the repeater of the chosen device, after a question; the device confirms it or nothing has changed. */
  _relayParts(id) {
    const texts = this._texts.relay;
    const mode = this._gateway.repeater_modes?.[id];
    if (this._editing || this._link || mode === undefined) return [];
    const relay = this._relay?.id === id ? this._relay : null;
    const on = mode === "off";
    const note = relay?.note && el("p", { className: relay.good ? "good" : "warn", role: "status" }, icon(relay.good ? "mdi:check-circle" : "mdi:alert"), el("span", {}, relay.note));
    if (relay?.step === "busy") return [el("p", { className: "muted", role: "status" }, texts.busy)];
    if (!this._gateway.writes) return [el("p", { className: "muted" }, texts.writes)];
    if (this._trial) return [el("p", { className: "muted" }, texts.trial)];
    if (relay?.step === "ask") {
      return [el("p", {}, on ? texts.ask_on : texts.ask_off), el("div", { className: "row" },
        this._button("run", on ? "mdi:repeat" : "mdi:repeat-off", on ? texts.yes_on : texts.yes_off, () => this._setRelay(id, on)),
        this._button("btn", null, texts.no, () => { this._relay = null; this._render(); }))];
    }
    return [note, this._button("btn", on ? "mdi:repeat" : "mdi:repeat-off", on ? texts.on : texts.off, () => { this._relay = { id, step: "ask" }; this._render(); })].filter(Boolean);
  }

  async _setRelay(id, on) {
    const texts = this._texts.relay;
    const gateway = this._gateway;
    const relay = this._relay = { id, step: "busy" };
    this._render();
    try {
      const { mode } = await this._send({ type: `${COMMAND}/set_repeater`, entry_id: gateway.entry_id, device_id: id, on });
      gateway.repeater_modes[id] = mode;
      gateway.repeaters = [...gateway.repeaters.filter((other) => other.toUpperCase() !== id), ...(mode === "off" ? [] : [id])];
      Object.assign(relay, { step: "done", good: true, note: mode === "off" ? texts.done_off : texts.done_on });
    } catch (err) {
      if (!["write_access", "repeater_trial", "repeater_failed"].includes(err?.code)) window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
      Object.assign(relay, { step: "done", good: false, note: { write_access: texts.writes, repeater_trial: texts.trial }[err?.code] || texts.failed });
    }
    if (this._relay === relay && this.isConnected) this._render();
  }

  // -- settings of a device -------------------------------------------------------

  /** The job on the backup page that this card waits for. */
  get _flow() {
    return this._link || this._tune;
  }

  /** Without a password nothing can be written; that is told before somebody chooses everything. */
  async _lookForPassword() {
    if (this._locked === false) return;
    let info;
    // Checking asks again and tells what is wrong.
    try {
      info = await this._ask("info");
    } catch (err) {
      if (err?.code !== "unknown_command") tell(err);
      return;
    }
    const locked = !info.key || Boolean(info.key.unreadable);
    if (locked === this._locked) return;
    this._locked = locked;
    if (this._flow && this.isConnected && !this._dragging) this._render();
  }

  _passwordNote(text) {
    if (!this._locked) return null;
    const link = this._url("backup");
    const note = this._warn(text);
    if (link) {
      const button = this._anchor(link, { className: "btn" }, this._texts.links.to_password);
      button.addEventListener("click", () => {
        const { _entry, _floorId, _open, _selected, _link, _house } = this;
        leftFor = { time: Date.now(), state: { _entry, _floorId, _open, _selected, _link, _house } };
      });
      note.lastElementChild.append(button);
    }
    return note;
  }

  _stopTuning() {
    if (!this._tune) return;
    this._unwatch();
    this._tune = null;
  }

  _tuneButton(id) {
    if (this._editing || !this._linkModule || !this._gateway.settable?.includes(id)) return null;
    const node = this._button("btn", "mdi:tune-variant", this._texts.tune.start, () => this._readSettings(id));
    node.dataset.focus = "tune";
    return node;
  }

  /** Read the settings by radio; the fields are those of the page “Copy settings”. */
  async _readSettings(id) {
    const { entry_id: entry } = this._gateway;
    const tune = this._tune = { id, entry, step: "reading", note: null, job: null, fields: null };
    this._render();
    try {
      const url = new URL(this._linkModule, window.location.href);
      const [{ GERMAN, settingEditor }, settings] = await Promise.all([import(new URL(`opus-settings-copy.js${url.search}`, url).href),
        this._ask("device_settings", { entry_id: entry, device: id })]);
      if (this._tune !== tune) return;
      const t = (text, values = {}) => this._fill((this._german && GERMAN[text]) || text, values);
      tune.fields = settings.map((setting) => ({ setting, ...settingEditor({ el, t }, setting, false) }));
      // Fields that were drawn once stay, with what was typed into them.
      tune.form = el("div", { className: "settings" }, ...tune.fields.map(({ node }) => node));
      tune.form.querySelectorAll("input, select").forEach((field, at) => { field.dataset.focus = `setting ${at}`; });
    } catch (err) {
      tell(err);
      if (this._tune !== tune) return;
      tune.note = err?.message || this._texts.errors.other;
    }
    tune.step = "pick";
    if (this.isConnected) this._render();
    if (tune.fields) this._lookForPassword();
  }

  _tuneCard() {
    const tune = this._tune;
    if (!tune || tune.id !== this._selected || this._editing) return null;
    const texts = this._texts.tune;
    const close = this._button("btn round", "mdi:close", "", () => { this._stopTuning(); this._render(); }, { "aria-label": this._texts.close, title: this._texts.close });
    const parts = { reading: () => this._waitParts(texts.reading), pick: () => this._tunePick(tune), checking: () => this._waitParts(this._texts.links.checking),
      checked: () => this._tuneChecked(tune), writing: () => this._waitParts(this._texts.links.writing), done: () => this._tuneDone(tune) }[tune.step]();
    return el("div", { className: "card linkcard", role: "group", "aria-label": texts.title },
      el("div", { className: "row spread" }, el("h2", {}, this._nameOf(tune.id)), close), ...parts.filter(Boolean),
      tune.note && !(this._locked && tune.note === texts.password) && this._warn(tune.note));
  }

  _tunePick(tune) {
    const again = this._button("btn", "mdi:refresh", this._texts.tune.again, () => this._readSettings(tune.id));
    if (!tune.fields) return [el("div", { className: "row" }, again)];
    const check = this._button("run", "mdi:magnify", this._texts.links.check, () => this._checkSettings());
    check.dataset.focus = "check";
    return [this._passwordNote(this._texts.tune.password), el("p", { className: "muted" }, this._texts.tune.pick), tune.form, el("div", { className: "row" }, check, again)];
  }

  _tuneChecked(tune) {
    const texts = this._texts.links;
    const { devices, missing } = tune.job.result;
    const changes = devices.some((device) => device.changes.length);
    const failed = missing.length || devices.some((device) => device.errors.length || device.open?.length);
    return [el("p", { className: "muted" }, changes ? texts.checked : failed ? texts.partly : texts.unchanged), ...this._results(tune.job, this._texts.tune.same),
      changes && el("p", { className: "muted" }, this._texts.tune.saved), changes && !tune.allowed && this._warn(texts.access),
      el("div", { className: "row" }, changes && this._button("run", "mdi:upload-network", this._words?.("Write") || "Write", () => this._writeSettings(), { disabled: !tune.allowed }),
        this._button("btn", null, texts.back, () => { Object.assign(tune, { step: "pick", job: null }); this._render(); }))];
  }

  _tuneDone(tune) {
    const texts = this._texts.links;
    const { result } = tune.job;
    const wrong = result.missing.length || result.devices.some((device) => device.errors.length || device.open?.length);
    const undo = result.undo_id && this._url("backup", `/${encodeURIComponent(result.undo_id)}`);
    return [wrong ? this._warn(texts.partly) : el("div", { className: "good", role: "status" }, icon("mdi:check-circle"), texts.written),
      ...this._results(tune.job, this._texts.tune.same), !wrong && this._warn(this._texts.tune.test),
      el("div", { className: "row" }, this._button("run", "mdi:check", this._texts.done, () => { this._stopTuning(); this._render(); }),
        undo && this._anchor(undo, { className: "btn" }, texts.undo))];
  }

  /** Compare the device with what was changed in the fields; writes nothing. */
  async _checkSettings() {
    const tune = this._tune;
    const parameters = {};
    try {
      for (const { key, read, setting } of tune.fields) {
        const value = read();
        if (value !== setting.raw) parameters[key] = value;
      }
      tune.note = Object.keys(parameters).length ? null : this._texts.tune.nothing;
    } catch (err) {
      // A number that is out of range; the message says so.
      tune.note = err.message;
    }
    if (!tune.note) tune.step = "checking";
    this._render();
    if (tune.note) return;
    await this._run(tune, async () => {
      const info = await this._ask("info");
      // The state before writing is encrypted for this password.
      this._locked = !info.key || Boolean(info.key.unreadable);
      if (this._locked) throw new Error(this._texts.tune.password);
      tune.allowed = Boolean(info.gateways.find((gateway) => gateway.entry_id === tune.entry)?.writes_allowed);
      return this._ask("device_check", { entry_id: tune.entry, device: tune.id, parameters });
    }, "checked", "pick");
  }

  async _writeSettings() {
    const tune = this._tune;
    const { id } = tune.job;
    Object.assign(tune, { step: "writing", note: null });
    this._render();
    await this._run(tune, () => this._ask("gateway_restore", { check_id: id }), "done", "pick");
  }

  // -- direct links ---------------------------------------------------------------

  /** Read who controls whom, from what Home Assistant knows; the gateway is not asked. */
  async _loadLinks() {
    const { entry_id: entry, loaded } = this._gateway;
    if (!this._linkModule || !loaded) return;
    try {
      const [{ GERMAN, LinkEditView, ROCKERS }, choice] = await Promise.all([import(this._linkModule),
        this._send({ type: `${COMMAND_LINKS}/link_choice`, entry_id: entry })]);
      this._words = (text) => (this._german && GERMAN[text]) || text;
      this._rockers = ROCKERS;
      const t = (text, values = {}) => this._fill(this._words(text), values);
      // The rules are those of the view "Link wall switches"; only the drawing is done here.
      const view = new LinkEditView({}, { el, t });
      view._choice = choice;
      this._choices.set(entry, view);
    } catch (err) {
      // Without the backup page there is nothing to link with.
      if (err?.code !== "unknown_command") {
        window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
        this._choices.delete(entry);
      }
    }
    this._linksRead = true;
    if (this.isConnected && !this._dragging) this._render();
  }

  /** The rules for the chosen device, if it can control others. */
  _senderView(rocker) {
    const view = this._choices.get(this._gateway.entry_id);
    const sender = this._selected && view?._choice.senders.find(({ key }) => key.toUpperCase() === this._selected);
    if (!sender) return null;
    view._sender = sender;
    view._rocker = sender.buttons ? rocker ?? this._link?.rocker ?? "A" : null;
    view._task = this._link?.task || null;
    return view;
  }

  _outputKey(output) {
    return `${output.key} ${output.channel}`;
  }

  /** The links of the chosen device, or of the rocker that is being linked: rocker, output and link. */
  _linksNow() {
    if (!this._senderView()) return [];
    const { buttons } = this._senderView()._sender;
    const rockers = !buttons ? [null] : this._link ? [this._link.rocker] : this._rockers.map(([name]) => name);
    return rockers.flatMap((rocker) => {
      const view = this._senderView(rocker);
      return view._choice.outputs.map((output) => ({ rocker, output, link: view._linkOf(output) })).filter(({ link }) => link);
    });
  }

  /** The devices the lines of the chosen one lead to: linked, new or gone. */
  _ends() {
    const ends = new Map();
    if (this._editing || this._selected === null) return ends;
    for (const { output } of this._linksNow()) ends.set(output.key.toUpperCase(), "linked");
    for (const [output, add] of this._link?.planned.values() || []) {
      const id = output.key.toUpperCase();
      // One of several outputs can still be linked.
      if (add) ends.set(id, "new");
      else if (ends.get(id) !== "new") ends.set(id, "gone");
    }
    return ends;
  }

  /** Lines from the chosen device to all it controls. */
  _showLinks(sheet, paper, floor, ratio, ends, view) {
    const picking = this._link?.step === "pick";
    sheet.classList.add("linking");
    sheet.classList.toggle("picking", picking);
    for (const mark of paper.querySelectorAll(".mark")) {
      const id = mark.dataset.focus.slice(5);
      if (id === this._selected) mark.classList.add("source");
      else if (ends.has(id)) mark.classList.add(ends.get(id));
      else mark.classList.toggle("off", !picking || !this._targets(id).length);
    }
    const doors = this._doors(floor, ends, view);
    const from = this._spotOf(floor, this._selected) || doors[0]?.at;
    if (!from) return;
    const [width, height] = sizeOf(ratio);
    const lines = svg("svg", { class: "links", viewBox: `0 0 ${width} ${height}`, "aria-hidden": "true" });
    const way = (to) => {
      const [x1, y1, x2, y2] = [from[0] * width, from[1] * height, to[0] * width, to[1] * height];
      const [dx, dy] = [x2 - x1, y2 - y1];
      const bend = Math.min(70, Math.hypot(dx, dy) * 0.16) / (Math.hypot(dx, dy) || 1);
      return `M${x1} ${y1} Q${(x1 + x2) / 2 - dy * bend} ${(y1 + y2) / 2 + dx * bend} ${x2} ${y2}`;
    };
    const kinds = { linked: ["base", "run"], new: ["plan"], gone: ["gone"] };
    for (const [id, kind] of ends) {
      const to = this._spotOf(floor, id);
      if (to && id !== this._selected) lines.append(...["halo", ...kinds[kind]].map((name) => svg("path", { class: name, d: way(to) })));
    }
    for (const { at, kind } of floor.places[this._selected] ? doors : []) {
      lines.append(...["halo", ...kinds[kind]].map((name) => svg("path", { class: name, d: way(at) })));
    }
    paper.querySelector("svg").after(lines);
    paper.append(...doors.map(({ node }) => node));
    if (!picking || !floor.places[this._selected]) return;
    // Drag a line from the device to another one.
    const source = [...paper.querySelectorAll(".mark.source")][0];
    if (!source) return;
    const pulled = [svg("path", { class: "halo" }), svg("path", { class: "plan" })];
    let to = null;
    this._follow(paper, source, (moved) => {
      to = [share(from[0] + moved[0]), share(from[1] + moved[1])];
      lines.append(...pulled);
      for (const path of pulled) path.setAttribute("d", way(to));
    }, () => this._dropLine(paper, floor, to, ratio));
  }

  /** Where lines leave this plan for another one: a button at its edge that leads there. */
  _doors(floor, ends, [left, top, right, bottom]) {
    const homeOf = (id) => (floor.places[id] ? null : this._gateway.floors.find(({ places }) => places[id]));
    const others = new Map();
    if (floor.places[this._selected]) {
      for (const [id, kind] of ends) {
        const home = homeOf(id);
        if (home) others.set(home, [...(others.get(home) || []), kind]);
      }
    } else if (homeOf(this._selected)) others.set(homeOf(this._selected), []);
    // At the edge that has more room, and never on the chosen device.
    const heights = (floor.places[this._selected] ? [floor.places[this._selected]] : Object.values(floor.places)).map(([, y]) => y).filter((y) => y >= top && y <= bottom);
    const below = !heights.length || bottom - Math.max(...heights) >= Math.min(...heights) - top;
    const y = below ? bottom - (bottom - top) * 0.02 : top + (bottom - top) * 0.02;
    return [...others].map(([home, kinds], index) => {
      const at = [left + (right - left) * (index + 0.5) / others.size, y];
      const name = [home.unit !== floor.unit && home.unit, home.name].filter(Boolean).join(", ");
      const text = kinds.length ? name : `${this._nameOf(this._selected)} (${name})`;
      const node = this._button("door", "mdi:arrow-right-circle-outline", el("span", {}, text), () => {
        this._floorId = home.id;
        this._room = this._open = null;
        this._render();
      }, { title: this._fill(this._texts.links.other_plan, { name }) });
      node.classList.toggle("below", below);
      node.style.maxWidth = `${(right - left) * 92 / others.size}%`;
      node.style.left = `${at[0] * 100}%`;
      node.style.top = `${at[1] * 100}%`;
      node.dataset.focus = `door ${home.id}`;
      // The room below stays closed.
      node.addEventListener("click", (event) => event.stopPropagation());
      const kind = ["new", "gone"].find((one) => kinds.includes(one)) || "linked";
      // The line ends under the button, not above it.
      return { at: [at[0], y + (bottom - top) * (below ? -0.05 : 0.05)], kind, node };
    });
  }

  /** The line was let go: on a device, on a full room that opens then, or on nothing. */
  _dropLine(paper, floor, at, ratio) {
    const { width } = paper.getBoundingClientRect();
    const far = ([x, y]) => Math.hypot(x - at[0], (y - at[1]) / ratio) * width;
    const shown = [...paper.querySelectorAll(".mark")].map((mark) => mark.dataset.focus.slice(5)).filter((id) => id !== this._selected);
    const [near] = shown.sort((a, b) => far(this._spotOf(floor, a)) - far(this._spotOf(floor, b)));
    if (near && far(this._spotOf(floor, near)) < 34) { this._pick(near); return; }
    const room = this._roomAt(floor, at);
    if (room !== null && [...paper.querySelectorAll(".crowd")].some((node) => node.dataset.focus === `crowd ${room}`)) this._openRoom(room);
    else this._render();
  }

  /** What the chosen device controls directly, and the way to link more. */
  _linkFacts() {
    const texts = this._texts.links;
    const view = this._senderView();
    if (!view) return [];
    const links = this._linksNow();
    const named = ({ rocker, output, link }) => {
      const row = this._senderView(rocker);
      return el("li", {}, el("i"), el("span", {}, row._outputName(output), this._elsewhere(output), el("span", { className: "muted" },
        ` · ${[rocker && row._rockerName(rocker), row._functionName(link, output)].filter(Boolean).join(", ")}`)));
    };
    return [el("div", { className: "linkcard facts" }, el("p", {}, links.length ? texts.now : texts.none), links.length > 0 && el("ul", {}, ...links.map(named)),
      this._button("run", "mdi:link-variant-plus", texts.start, () => this._startLinking()))];
  }

  /** On which floor a device is, if not on this one. */
  _elsewhere(output) {
    const id = output.key.toUpperCase();
    if (this._floor.places[id] && !this._house) return null;
    const floor = this._gateway.floors.find(({ places }) => places[id]);
    return el("span", { className: "muted" }, ` (${floor ? [floor.unit, floor.name].filter(Boolean).join(", ") : this._texts.links.off_plan})`);
  }

  _startLinking() {
    this._listed = null;
    this._stopTuning();
    const [first] = this._linksNow();
    const { buttons } = this._senderView()._sender;
    this._link = { step: "pick", rocker: buttons ? first?.rocker ?? "A" : null, task: null, planned: new Map(), note: null, job: null };
    this._render();
    this._lookForPassword();
  }

  _stopLinking() {
    this._unwatch();
    this._forgetSettings();
    this._link = null;
  }

  /** How dark it has to be and how long the light stays on, with the fields of the view "Link wall switches". */
  _motionParts(view, outputs, check) {
    // Looking for functions that fit may have left another one there.
    view._task = this._link.task;
    // The rest is on the page “Link buttons”; a wall switch works without any of it.
    const switches = outputs.filter((output) => output.switch);
    const settings = switches.length && !view._sender.buttons ? view._settings.filter(({ more }) => !more) : [];
    if (!settings.length) return [];
    const mode = el("div", {});
    const warn = () => {
      const names = [...new Set(view._notOnTimer(switches).map((output) => view._outputName(output)))].join(", ");
      mode.replaceChildren(...(names ? [this._warn(this._fill(this._words("For a motion detector choose the mode “Timer”. In another mode the device may not react to it: {devices}"), { devices: names }))] : []));
    };
    const rows = settings.map((setting) => {
      const field = view._fields.get(setting.key);
      const hint = el("span", { className: "muted" });
      field.dataset.focus = `setting ${setting.key}`;
      const show = () => {
        const wrong = Number.isNaN(view._typedValue(setting));
        hint.textContent = wrong ? this._fill(this._words("Enter {low} to {high}."), setting) : view._presentSetting(setting, switches);
        field.setAttribute("aria-invalid", String(wrong));
        check.disabled = view._typedSettings() === null;
        warn();
      };
      field.oninput = field.onchange = show;
      show();
      return el("label", { className: "setting" }, el("span", {}, this._words(setting.label)), field, hint);
    });
    const has = (name) => settings.some(({ key }) => key === name);
    const text = (words) => el("p", { className: "muted" }, this._words(words));
    return [el("h3", {}, this._words(has("illuminationThreshold") && has("timer") ? "How dark, and how long?" : has("timer") ? "How long?" : "How dark?")), ...rows,
      mode, has("operationMode") && text("The time applies in the mode “Timer” only."),
      has("operationMode") && text("In the mode “Timer” the device also goes off by itself after it was switched on at the wall switch."),
      el("p", { className: "muted" }, this._words("An empty field changes nothing."), " ",
        this._words("This is kept in the device that is switched. It applies to everything linked to it, and time, warning and mode to both channels of a double switch."))];
  }
  _forgetSettings() {
    for (const view of this._choices.values()) view?._clearSettings();
  }

  /** The outputs of a device that the chosen one can control. */
  _targets(id) {
    const view = this._senderView();
    if (!view) return [];
    return view._choice.outputs.filter((output) => output.key.toUpperCase() === id && output.writable
      && (this._taskFor(output) || view._linkOf(output)));
  }

  /** The functions there are for an output. */
  _tasksFor(output) {
    const view = this._senderView();
    return view._tasks().filter((task) => {
      view._task = task;
      return view._fits(output);
    });
  }

  /** The chosen function if it suits an output, or the first one that does. */
  _taskFor(output) {
    const tasks = this._tasksFor(output);
    return tasks.find((task) => this._sameTask(task, this._link?.task)) || tasks[0];
  }

  _sameTask(one, other) {
    return Boolean(one && other) && one.name === other.name && String(one.roles) === String(other.roles) && Boolean(one.blinds) === Boolean(other.blinds);
  }

  /** A device was tapped or a line drawn to it: link it, or take its link away. */
  _pick(id) {
    const link = this._link;
    if (link.step !== "pick" || id === this._selected) return;
    link.note = null;
    const [output] = this._targets(id);
    const { planned } = link;
    const mine = [...planned].filter(([, [other]]) => other.key.toUpperCase() === id);
    if (mine.length) for (const [key] of mine) planned.delete(key);
    else if (!output) link.note = this._fill(HEATING.includes(this._kind(id)) ? this._texts.heat.unfit : this._texts.links.unfit, { name: this._nameOf(id) });
    else this._plan(output);
    if (!planned.size) link.task = null;
    this._render();
  }

  _plan(output) {
    const link = this._link;
    const { planned } = link;
    const key = this._outputKey(output);
    const now = this._senderView()._linkOf(output);
    const adding = [...planned.values()].filter(([, add]) => add);
    const task = this._taskFor(output);
    if (adding.length && !this._sameTask(task, link.task)) {
      // One function at a time, and blinds have others than lamps.
      link.note = this._texts.links.mixed;
      return;
    }
    // One that does something else gets the function that was chosen for the others.
    const same = now && (!adding.length || String([...now.roles].sort()) === String([...link.task.roles].sort()));
    if (!same) link.task = task;
    planned.set(key, [output, !same]);
  }

  _setTask(task) {
    this._link.task = task;
    this._render();
  }

  _setRocker(rocker) {
    this._forgetSettings();
    Object.assign(this._link, { rocker, task: null, note: null, planned: new Map() });
    this._render();
  }

  _linkCard() {
    const link = this._link;
    const texts = this._texts.links;
    const view = this._senderView();
    const close = this._button("btn round", "mdi:close", "", () => {
      this._stopLinking();
      this._render();
    }, { "aria-label": this._texts.close, title: this._texts.close });
    const head = [this._nameOf(this._selected), link.rocker && view?._rockerName(link.rocker)].filter(Boolean).join(", ");
    const parts = !view ? (this._linksRead ? [el("p", {}, texts.gone)] : this._waitParts(texts.loading)) : { pick: () => this._pickParts(view), checking: () => this._waitParts(texts.checking), checked: () => this._checkedParts(),
      writing: () => this._waitParts(texts.writing), done: () => this._doneParts() }[link.step]();
    return el("div", { className: "card linkcard", role: "group", "aria-label": texts.start },
      el("div", { className: "row spread" }, el("h2", {}, head), close), ...parts.filter(Boolean),
      link.note && this._warn(link.note));
  }

  _warn(...texts) {
    return el("div", { className: "warn", role: "status" }, icon("mdi:alert"), el("div", {}, ...texts.map((text) => el("p", {}, text))));
  }

  _pickParts(view) {
    const texts = this._texts.links;
    const link = this._link;
    const sender = view._sender;
    const chip = (key, on, name, text, onclick) => {
      const node = this._button("chip", name, text, onclick, { "aria-pressed": String(on) });
      node.dataset.focus = `link ${key}`;
      return node;
    };
    const used = new Set(view._choice.links.filter((other) => other.source === sender.key).map((other) => other.rocker));
    const rockers = sender.buttons ? this._rockers.filter(([name]) => sender.four || !["C", "D"].includes(name) || used.has(name)) : [];
    const planned = [...link.planned.values()];
    const adding = planned.filter(([, add]) => add).map(([output]) => output);
    const rows = planned.map(([output, add]) => {
      const now = view._linkOf(output);
      const drop = this._button("btn round", "mdi:close", "", () => {
        link.planned.delete(this._outputKey(output));
        if (!link.planned.size) link.task = null;
        link.note = null;
        this._render();
      }, { "aria-label": texts.drop, title: texts.drop });
      return el("li", {}, el("i", { className: add ? "new" : "gone" }), el("span", {}, view._outputName(output), this._elsewhere(output),
        el("span", { className: "muted" }, ` · ${!add ? texts.remove : now ? this._fill(texts.replaces, { name: view._functionName(now, output) }) : texts.fresh}`)), drop);
    });
    const linked = this._linksNow().filter(({ output }) => !link.planned.has(this._outputKey(output)));
    const kept = linked.map(({ output, link: now }) => el("li", {}, el("i"), el("span", {}, view._outputName(output), this._elsewhere(output),
      el("span", { className: "muted" }, ` · ${view._functionName(now, output)}`))));
    // A device with several outputs: which of them.
    const several = [...new Set(planned.map(([output]) => output.key))].map((key) => this._targets(key.toUpperCase())).filter((outputs) => outputs.length > 1);
    const tasks = adding.length ? this._tasksFor(adding[0]).filter((task) => !task.any) : [];
    const chosen = tasks.find((task) => this._sameTask(task, link.task));
    const what = (task) => (task.what ? this._words(task.what) : view._title(task));
    const check = this._button("run", "mdi:magnify", texts.check, () => this._check());
    check.dataset.focus = "check";
    // The same can happen at different times.
    const times = chosen ? tasks.filter((task) => task.when && what(task) === what(chosen)) : [];
    return [this._passwordNote(texts.password),
      rockers.length > 0 && el("div", { className: "row", role: "group", "aria-label": this._words("Which rocker?") },
        ...rockers.map(([name]) => chip(`rocker ${name}`, name === link.rocker, null, view._rockerName(name), () => this._setRocker(name)))),
      el("p", { className: planned.length ? "muted" : "" }, texts.pick),
      !planned.length && !this._house && this._gateway.floors.length > 1 && el("p", { className: "muted" }, texts.elsewhere),
      !planned.length && !this._house && this._gateway.floors.filter(({ unit }) => unit === this._floor.unit).length > 1
        && el("div", {}, this._button("btn", "mdi:layers-triple-outline", this._texts.house, () => this._showHouse())),
      (rows.length > 0 || kept.length > 0) && el("ul", {}, ...rows, ...kept),
      ...several.map((outputs) => el("div", { className: "row", role: "group", "aria-label": texts.outputs }, ...outputs.map((output) => {
        const key = this._outputKey(output);
        return chip(`output ${key}`, link.planned.has(key), null, view._outputName(output), () => {
          if (!link.planned.delete(key)) this._plan(output);
          this._render();
        });
      }))),
      tasks.length > 0 && el("h3", {}, this._words("What should it do?")),
      tasks.length > 0 && el("div", { className: "row" }, ...tasks.filter((task, at) => tasks.findIndex((other) => what(other) === what(task)) === at)
        .map((task) => chip(`task ${what(task)}`, chosen && what(task) === what(chosen), task.icon, what(task), () => this._setTask(task)))),
      times.length > 1 && el("h3", {}, texts.when),
      times.length > 1 ? el("div", { className: "row" }, ...times.map((task) =>
        chip(`when ${task.when}`, task === chosen, null, this._words(task.when), () => this._setTask(task))))
        : chosen?.when && el("p", {}, this._fill(this._words("When: {when}"), { when: this._words(chosen.when) })),
      view._alarm && adding.length > 0 && this._warn(this._words("Test every link after setting it up: trigger the detector once and see whether every device does what it should.")),
      view._contact && adding.length > 0 && this._warn(this._words("Test every link after setting it up: open the window or door, press down at the wall switch and see whether the blind stays up.")),
      chosen?.text && el("p", { className: "muted" }, this._words(chosen.text)),
      ...this._motionParts(view, adding, check),
      planned.length > 0 && el("div", { className: "row" }, check,
        this._button("btn", null, texts.discard, () => this._setRocker(link.rocker))),
    ];
  }

  _waitParts(text) {
    return [el("p", { role: "status" }, text)];
  }

  /** What came of a check or of writing, for each device. */
  _results(job, same = null) {
    const texts = this._texts.links;
    const { devices, missing } = job.result;
    return [...missing.map((name) => this._warn(this._fill(texts.missing, { name }))), ...devices.flatMap((device) => [
      el("div", { className: "facts" }, !same && el("h3", {}, device.title || device.name),
        ...device.changes.map((line) => el("p", {}, line)), ...(device.manual || []).map((line) => el("p", {}, line)),
        !device.changes.length && !device.errors.length && !device.open?.length && !device.manual?.length && el("p", { className: "muted" }, same || this._words("Is linked this way already."))),
      device.notes?.length > 0 && job.kind === "link_check" && this._warn(...device.notes),
      device.open?.length > 0 && this._warn(...device.open),
      device.errors.length > 0 && this._warn(...device.errors)])].filter(Boolean);
  }

  _checkedParts() {
    const texts = this._texts.links;
    const { job, allowed } = this._link;
    const changes = job.result.devices.some((device) => device.changes.length);
    const failed = job.result.missing.length || job.result.devices.some((device) => device.errors.length || device.open?.length);
    return [el("p", { className: "muted" }, changes ? texts.checked : failed ? texts.partly : texts.unchanged), ...this._results(job),
      changes && el("p", { className: "muted" }, this._words("The present links of all these devices are saved first, so you can undo this.")),
      changes && !allowed && this._warn(texts.access),
      el("div", { className: "row" }, changes && this._button("run", "mdi:upload-network", this._words("Write"), () => this._write(), { disabled: !allowed }),
        this._button("btn", null, texts.back, () => { this._link.step = "pick"; this._link.job = null; this._render(); }))];
  }

  _doneParts() {
    const texts = this._texts.links;
    const { result } = this._link.job;
    const wrong = result.missing.length || result.devices.some((device) => device.errors.length || device.open?.length);
    const undo = result.undo_id && this._url("backup", `/${encodeURIComponent(result.undo_id)}`);
    const again = this._button("run", "mdi:check", this._texts.done, () => { this._stopLinking(); this._render(); });
    return [wrong ? this._warn(texts.partly) : el("div", { className: "good", role: "status" }, icon("mdi:check-circle"), texts.written),
      ...this._results(this._link.job), !wrong && this._warn(texts.test),
      el("div", { className: "row" }, again, undo && this._anchor(undo, { className: "btn" }, texts.undo))];
  }

  async _check() {
    const link = this._link;
    const { entry_id: entry } = this._gateway;
    const texts = this._texts.links;
    const view = this._senderView();
    const { _sender: sender } = view;
    const target = (wanted) => [...link.planned.values()].filter(([, add]) => add === wanted)
      .map(([{ key, channel }]) => ({ device: key, channel: channel === null ? null : channel - 1 }));
    const settings = view._typedSettings() || {};
    // Only what switches has these settings.
    const tune = Object.keys(settings).length ? [...new Set([...link.planned.values()].filter(([output, add]) => add && output.switch).map(([{ key }]) => key))] : [];
    Object.assign(link, { step: "checking", note: null });
    this._render();
    await this._run(link, async () => {
      const info = await this._ask("info");
      // The state before writing is encrypted for this password.
      this._locked = !info.key || Boolean(info.key.unreadable);
      if (this._locked) throw new Error(texts.password);
      link.allowed = Boolean(info.gateways.find((gateway) => gateway.entry_id === entry)?.writes_allowed);
      return this._ask("link_check", { entry_id: entry, sender: sender.key, rocker: link.rocker && this._rockers.find(([name]) => name === link.rocker)[1],
        roles: link.task?.roles || [], add: target(true), remove: target(false), ...(tune.length && { settings, tune }) });
    }, "checked", "pick");
  }

  async _write() {
    const link = this._link;
    const { id } = link.job;
    Object.assign(link, { step: "writing", note: null });
    this._render();
    await this._run(link, () => this._ask("gateway_restore", { check_id: id }), "done", "pick");
  }

  _ask(command, data = {}) {
    return this._send({ type: `${COMMAND_LINKS}/${command}`, language: this._hass.locale?.language || this._hass.language, ...data });
  }

  /** Start a job of the backup page and wait for its end; it goes on if this page is left. */
  async _run(link, start, then, back) {
    const failed = (text) => {
      if (this._flow !== link) return;
      Object.assign(link, { step: back, note: text || this._texts.errors.other });
      this._render();
    };
    try {
      const id = await start();
      if (this._flow !== link || !this.isConnected) return;
      const stop = await this._hass.connection.subscribeMessage((job) => {
        if (this._flow !== link || (job && (job.id !== id || job.state === "running"))) return;
        this._unwatch();
        // Home Assistant was started anew meanwhile, or the job failed.
        if (!job || job.state === "failed") { failed(job?.error || (link === this._tune ? this._texts.tune : this._texts.links).lost); return; }
        Object.assign(link, { step: then, job });
        if (then === "done") {
          link.planned = new Map();
          this._read();
          this._loadLinks();
        }
        this._render();
      }, { type: `${COMMAND_LINKS}/subscribe` });
      this._watching = stop;
      // It can have ended before.
      if (link.step === then || link.step === back || this._flow !== link) this._unwatch();
    } catch (err) {
      tell(err);
      failed(err?.message);
    }
  }

  _unwatch() {
    const stop = this._watching;
    this._watching = null;
    if (stop) Promise.resolve(stop()).catch(() => {});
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
    const marked = this._mode === "rooms" ? this._markedRooms : [];
    if (marked.length) {
      const join = this._button("run", "mdi:vector-union", this._roomTexts.join, () => this._join(this._floor, this._room, marked));
      join.dataset.focus = "join marked";
      return el("div", { className: "prompt", role: "status" }, el("p", {}, this._joinNote ? this._roomTexts.join_not : this._fill(this._roomTexts.marked, { number: marked.length + 1 })), join,
        this._button("btn round", "mdi:close", "", () => { this._marking = null; this._denting = this._joinNote = false; this._render(); }, { "aria-label": texts.cancel, title: texts.cancel }));
    }
    if (this._mode === "rooms") {
      return el("div", { className: "prompt", role: "status" },
        el("p", {}, this._denting ? this._roomTexts[`${this._denting}_where`] : this._room !== null ? (UNNAMED.test(this._floor.rooms[this._room]?.name || "") || !this._floor.rooms[this._room]?.name ? this._roomTexts.chosen
          : this._fill(this._roomTexts.placed, { name: this._floor.rooms[this._room].name })) : this._recognised.has(this._floor.id) && this._floor.rooms.length ? this._texts.areas.seen : this._floor.image && !this._floor.image_hidden ? this._roomTexts.intro : this._roomTexts.blank));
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
    if (this._mode === "rooms") return el("div", { className: "side" }, (this._room === null || this._wide) && this._roomCard());
    if (this._mode === "plan") return el("div", { className: "side" }, this._floorCard(), this._dashboardCard(), this._filesCard());
    const home = this._gateway.loaded ? this._atHome().length : 0;
    const search = el("input", { type: "text", placeholder: texts.search, "aria-label": texts.search, value: this._query || "",
      oninput: () => { this._query = search.value; this._list.replaceChildren(...this._waitingButtons()); } });
    search.dataset.focus = "search";
    this._list = el("div", { className: "waiting" }, ...this._waitingButtons());
    const sign = this._signCard();
    if (sign) return el("div", { className: "side" }, this._wide && sign);
    return el("div", { className: "side" }, this._gateway.loaded && !home && this._askCard(),
      this._gateway.loaded && !this._waiting.length && el("div", { className: "card" }, el("p", {}, texts.all_placed)),
      this._gateway.loaded && this._waiting.length > 0 && el("div", { className: "card" }, el("h2", {}, texts.list),
        home > 0 && this._button("run", "mdi:auto-fix", this._fill(home === 1 ? this._roomTexts.fill_one : this._roomTexts.fill, { number: home }), () => {
          this._fillRooms();
          // What is left to ask is at the top.
          const side = this.shadowRoot.querySelector(".homes")?.parentElement;
          if (side) side.scrollTop = 0;
        }),
        home > 0 && el("p", { className: "muted" }, this._roomTexts.fill_text), search, this._list), this._gateway.loaded && this._wallsCard(), this._signsCard());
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
        if (this._dropped) return;
        // The next one is chosen by itself, so a tap on it must not let it go again.
        this._selected = device.id;
        this._render();
        // On a phone the plan is above the list.
        this._frame.scrollIntoView({ block: "nearest" });
      }, { "aria-pressed": String(this._selected === device.id) });
      node.dataset.focus = `waiting ${device.id}`;
      this._carry(node, device.id);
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
    const usual = (this._outside ? [] : this._floorNames(floor.unit)).map((title) => {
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
    return el("div", { className: "card" }, el("h2", {}, this._outside ? this._texts.areas.card : texts.title), name,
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
          this._button("btn danger", "mdi:delete-outline", this._outside ? this._texts.areas.delete_plan : texts.remove, ask("floor"), { disabled })));
  }

  /** The same plan as a page of its own to switch from, for everybody at home. */
  _dashboardCard() {
    // Missing where the page could not be set up.
    if (typeof this._dashboard !== "boolean") return null;
    const texts = this._texts.dashboard;
    const on = this._dashboard;
    const box = el("input", { type: "checkbox", checked: on, disabled: Boolean(this._busy), onchange: async () => {
      const answer = await this._change({ type: "opus_greennet/house/show", on: !on });
      if (!answer) return;
      this._dashboard = answer.shown;
      this._render();
    } });
    box.dataset.focus = "dashboard";
    return el("div", { className: "card" }, el("h2", {}, texts.title), el("p", { className: "muted" }, texts.text),
      el("label", { className: "switch" }, box, texts.show), on && el("p", { className: "muted" }, texts.everybody),
      on && this._anchor("/opus-house", { className: "btn" }, texts.open));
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
    if (!floors) tell(new Error(`The chosen file with ${file.size} bytes holds no floor plans`));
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
      this._house = false;
      this._mode = "plan";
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
      } catch (err) {
        tell(err);
        throw bad;
      }
    }
    const { name, unit, ratio, rooms = [], places = {} } = floor;
    // The same rules as in store.py, but before the first plan is sent.
    const named = (value) => typeof value === "string" && value.trim().replace(/\s+/g, " ").length <= NAME_LENGTH;
    const boxed = (box) => Array.isArray(box) && box.length === 4 && box.every((line) => typeof line === "number" && line >= 0 && line <= 1)
      && box[0] < box[2] && box[1] < box[3];
    const pointed = (corner) => Array.isArray(corner) && [2, 3].includes(corner.length)
      && corner.every((value) => typeof value === "number" && value >= 0 && value <= 1);
    if (!named(name) || !name.trim() || !Array.isArray(rooms) || rooms.length > MOST_ROOMS || !rooms.every((room) => named(room?.name) && boxed(room.box)
      && (room.corners === undefined || (Array.isArray(room.corners) && room.corners.length > 2 && room.corners.length <= MOST_CORNERS && room.corners.every(pointed))))
      || !places || typeof places !== "object" || Array.isArray(places)) throw bad;
    const checked = { name, unit, ratio, image_hidden: floor.image_hidden === true,
      rooms: rooms.map((room) => ({ name: room.name, box: room.box, ...(room.corners === undefined ? {} : { corners: room.corners }) })), places, picture };
    const signs = (Array.isArray(floor.signs) ? floor.signs : []).filter((sign) => Object.hasOwn(SIGN_ICONS, sign?.kind) && pointed(sign.at) && sign.at.length === 2);
    if (signs.length) checked.signs = signs.slice(0, MOST_SIGNS).map(({ kind, at }) => ({ kind, at }));
    const openings = (Array.isArray(floor.openings) ? floor.openings : []).filter((one) => Object.hasOwn(OPENING_ICONS, one?.kind) && pointed(one.at) && one.at.length === 2
      && typeof one.wide === "number" && one.wide > 0 && one.wide <= 1);
    if (openings.length) checked.openings = openings.slice(0, MOST_OPENINGS).map(({ kind, at, wide }) => ({ kind, at, wide }));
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
  _ontoWall(id, at, exact) {
    const place = this._ontoSign(id, at);
    const inside = this._indoors(this._floor, id, place);
    // The sign of an electrical plan and the arrow keys are exact.
    return exact || place !== at ? inside : this._toWall(this._floor, id, inside);
  }

  _put(id, at, keep = false, exact = false) {
    const wasWaiting = this._waiting;
    const index = wasWaiting.findIndex((device) => device.id === id);
    this._place(id, at ? this._ontoWall(id, at, exact) : at);
    if (!keep) {
      // Go on with the next one in the same room.
      const next = at && index >= 0 ? wasWaiting[index + 1] : null;
      this._selected = next && next.room === wasWaiting[index].room ? next.id : null;
    }
    this._error = null;
    this._render();
  }

  /** A device that is put onto a sign takes its place; the sign goes. */
  _ontoSign(id, at) {
    const floor = this._floor;
    const ratio = this._ratio(floor);
    const far = (sign) => Math.hypot((sign.at[0] - at[0]) * ratio, sign.at[1] - at[1]);
    const [near] = id === GATEWAY ? [] : (floor.signs || []).filter((sign) => far(sign) < ON_SIGN).sort((a, b) => far(a) - far(b));
    if (!near) return at;
    this._saveSigns(floor, floor.signs.filter((sign) => sign !== near));
    return near.at;
  }

  _place(id, at, floor = this._floor) {
    const { entry_id: entryId, floors } = this._gateway;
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
    // It is asked for again afterwards: it may have been about a new plan.
    if (this._fetching) this._later = true;
    this._fetching = false;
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

  /** Use pictures and PDFs: each picture and page for a new floor, or one for the floor that is shown. */
  async _take(files, items = []) {
    const [file, ...rest] = files;
    if (!file) { await this._takeAll(items); return; }
    if (file.type !== "application/pdf" && !/\.pdf$/i.test(file.name)) { await this._take(rest, [...items, { source: file, name: file.name }]); return; }
    this._error = null;
    this._busy = "pdf";
    this._render();
    const failed = (err) => {
      window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
      this._error = err?.code === "too_large" ? "too_large" : "no_pdf";
    };
    let pdf = null;
    try {
      pdf = await openPdf(file);
      if (pdf.numPages === 1) {
        const canvas = await pageOf(pdf, 1, IMAGE_SIDES[0]);
        this._busy = false;
        pdf.loadingTask.destroy();
        await this._take(rest, [...items, { source: canvas, name: file.name }]);
        return;
      }
      const pages = [];
      for (let number = 1; number <= Math.min(PDF_PAGES, pdf.numPages); number += 1) pages.push(await pageOf(pdf, number, 360));
      this._sheets = { pdf, name: file.name, pages, chosen: new Set(), rest, items };
    } catch (err) {
      failed(err);
      pdf?.loadingTask.destroy();
    }
    this._busy = false;
    this._render();
  }

  /** The pages of a PDF, to choose the ones with a plan. */
  _sheetsCard() {
    const texts = this._texts.pages;
    const { pdf, name, pages, chosen, rest, items } = this._sheets;
    const single = !this._more;
    const done = () => { this._sheets = null; pdf.loadingTask.destroy(); };
    const take = async () => {
      this._busy = "pdf";
      this._render();
      const drawn = [];
      try {
        for (const number of [...chosen].sort((a, b) => a - b)) drawn.push({ source: await pageOf(pdf, number, IMAGE_SIDES[0]), name: chosen.size > 1 ? "" : name });
      } catch (err) {
        window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
        this._error = "no_pdf";
      }
      this._busy = false;
      done();
      if (this._error) this._render();
      else await this._take(rest, [...items, ...drawn]);
    };
    return el("div", { className: "card empty" }, el("h2", {}, single ? texts.one : texts.title), !single && el("p", { className: "muted" }, texts.text),
      el("div", { className: "pages" }, ...pages.map((picture, at) => {
        const node = el("button", { type: "button", className: "page", "aria-pressed": String(chosen.has(at + 1)), disabled: Boolean(this._busy), onclick: () => {
          const had = chosen.has(at + 1);
          if (single) chosen.clear();
          if (had) chosen.delete(at + 1); else chosen.add(at + 1);
          this._render();
        } }, picture, el("span", {}, this._fill(texts.page, { number: at + 1 })));
        node.dataset.focus = `page ${at}`;
        return node;
      })),
      pdf.numPages > pages.length && el("p", { className: "muted" }, this._fill(texts.more, { number: pages.length })),
      el("div", { className: "row" }, this._button("run", null, single || chosen.size === 1 ? texts.take_one : texts.take, take, { disabled: !chosen.size || Boolean(this._busy) }),
        this._button("btn", null, this._texts.cancel, () => { done(); this._render(); }, { disabled: Boolean(this._busy) })));
  }

  async _takeAll(items) {
    const more = this._more;
    const unit = this._addUnit();
    let first = null;
    for (const { source, name: file } of items) {
      // Several pictures are named after their files where these tell the floor.
      const hint = items.length > 1 && file ? NAME_HINTS.findIndex((words) => words.test(file)) : -1;
      // A guess would be wrong too often, so the others are counted and named with one tap later.
      const name = items.length > 1 ? this._floorNames(unit).find((free) => free === this._texts.floor_names[hint])
        || this._fill(this._texts.next_name, { number: this._gateway.floors.filter((floor) => floor.unit === unit).length + 1 }) : undefined;
      const floorId = await this._takeOne(source, more ? null : this._floor.id, { name, unit });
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
      this._frame?.scrollIntoView({ block: "nearest" });
    } else if (!isOutside(floor.name)) {
      // The rooms stay as they are; the signs belong to the new picture.
      this._busy = "looking";
      this._render();
      await new Promise((resolve) => { setTimeout(resolve, 50); });
      const { signs } = await this._readSigns(canvas);
      this._busy = false;
      const now = this._gateway?.floors?.find((item) => item.id === floorId);
      const free = now && this._freeSigns(now, signs);
      if (now && (free.length || now.signs)) this._saveSigns(now, free);
      this._render();
    }
    return floorId;
  }
}

if (!customElements.get("opus-floor-plan-panel")) {
  customElements.define("opus-floor-plan-panel", OpusFloorPlanPanel);
}

// The house dashboard draws the same plan.
export { KIND_ICONS, OpusFloorPlanPanel, STYLE, area, el, icon, inside, isCalm, isOutside, share, sizeOf, svg, wordsOf };
