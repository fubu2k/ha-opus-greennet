/**
 * Floor plan tab: what its parts share. Constants, texts, symbols and
 * helpers, without the page itself.
 */

/** Files of this page, with the same mark of the version. */
const partOfPage = (name) => { const url = new URL(name, import.meta.url); url.search = new URL(import.meta.url).search; return url.href; };
const {
  ROOM_SIDE, WALL, boxArea, share, cornersOf, wallsOf, together, around, alongOf, area, shaped, inside,
  possible, mask, darkSpots, longParts, closed, SURE, planOn, roomsBetween, joined, findDrawn, findGarden,
  distances, signsFor, withoutHoles,
} = await import(partOfPage("opus-plan-reader.js"));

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
// Rooms: how near walls stick to each other.
const STICKY = 0.012;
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
// A garden is told by its colours, which takes fewer.
const SEEN_GARDEN = 320;
const SEEN_DRAWING = 700;
// How wide and high something is at first when it is put onto the plan by its name.
const PIECES = { room: [0.25, 0.3], roof: [0.3, 0.35], grass: [0.9, 0.9], bed: [0.25, 0.1], road: [0.12, 0.4], paving: [0.25, 0.2], water: [0.2, 0.16], tree: [0.1, 0.133], garage: [0.2, 0.22], shed: [0.14, 0.16] };
// What a room is called until somebody chooses its name, in either language.
const UNNAMED = /^(?:Raum|Room|Bereich|Area) \d+$|^$/;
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
/** More rooms as they are written on plans. */
const ROOM_WRITTEN = /^(abstell(raum|kammer)?|speis(e|ekammer)?|vorrat(sraum)?|ankleide|garderobe|technik(raum)?|hobby(raum)?|keller(raum)?|galerie|studio|windfang|eingang|treppenhaus|storage|pantry|closet|entrance|laundry|garage)$/;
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
const OPENING_ICONS = { window: "mdi:window-closed-variant", blind: "mdi:window-shutter", door: "mdi:door", roof: "mdi:home-roof", roof_blind: "mdi:roller-shade" };
/** Windows in the roof: they lie over their room and not in a wall. */
const ROOF = new Set(["roof", "roof_blind"]);
/** Devices that are part of a wall. */
const IN_WALL = new Set(["cover", "handle", "contact"]);
/** What usually hangs at a wall or is behind one, in its box or in the distribution board. A switching actuator is one unless it is a lamp. */
const AT_WALL = new Set(["button", "plug", "timer", "panel", "valve", "heating", "climate", "input", "meter", "clamp", "control", "siren"]);
/** What tells that it is a door and not a window. */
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
// The colours of the floors, mixed into the background.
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
      everybody: "The picture stays in your Home Assistant. All users of it see it in the dashboard for the house.",
      picture: "Choose a picture or PDF", blank: "Start without a picture" },
    floor_names: ["Ground floor", "Upper floor", "Attic", "Basement", "Garage", "Garden"], next_name: "Floor {number}",
    files: { title: "All plans", text: "Keep them as a file, or take them to another Home Assistant.", save: "Save as a file", load: "Load from a file",
      warning: "The file holds your pictures. Pass it on only if that is fine with you.",
      same_one: "A plan with this name exists already.", same: "{number} plans with these names exist already.",
      replace: "Replace", add: "Add as well", loaded_one: "1 plan was loaded.", loaded: "{number} plans were loaded.",
      others: "Also save the devices of other brands", others_text: "They are not part of OPUS and are only in the file if you want that.",
      gone: "These OPUS devices do not exist here, they are missing on the plans: {names}", gone_others: "These devices of other brands do not exist here, they are missing on the plans: {names}",
      others_failed: "The places of the devices of other brands could not be saved.",
      not_saved: "These OPUS devices do not exist any more and are not in it: {names}", not_saved_others: "These devices of other brands do not exist any more and are not in it: {names}",
      first: "Load plans from a file", working: "Working on the plans …",
      file_saved: "The file is saved.",
      kept_back_one: "1 wall switch or sensor that only link tables name is not in it. When you replace a plan it stays.",
      kept_back: "{number} wall switches or sensors that only link tables name are not in it. When you replace a plan they stay." },
    gone: { title: "Not there any more", text: "These devices still have a place on your plans, but they do not exist any more.", opus: "OPUS", others: "Other brands", take_off: "Take off the plans",
      opus_text: "If you teach in the same device again, it is back in its place. Once taken off, you have to place it again.", mark: "not there any more" },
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
      unit: "Name of the apartment", save_unit: "Save", picture: "Choose a picture", other_picture: "Choose another picture", turn_left: "Turn left", turn_right: "Turn right",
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
      changed: "This plan was changed somewhere else in the meantime, so your last change was not saved. The plan was read again; please make the change once more.",
      not_found: "This no longer exists. The page was read again.", other: "This could not be saved. Please try again." },
    pages: { title: "Which pages are floor plans?", one: "Which page is the plan?", text: "Each page becomes a plan of its own.", page: "Page {number}", take: "Use these pages", take_one: "Use this page",
      more: "Only the first {number} pages are shown.", reading: "The PDF is being read ..." },
    signs: { title: "Signs of the electrical plan", text: "Tap a sign on the plan and choose the device that is there.", found: "{number} signs of the electrical plan are waiting under Devices.",
      which: "Which device is here?", nothing: "All devices are on a plan already.", others: "Other devices", wrong: "Is it something else?", remove: "Remove the sign", remove_all: "Remove all signs", label: "Sign: {kind}",
      names: { light: "Lamp", button: "Wall switch", switch: "Wireless switch", socket: "Socket", cover: "Blind switch", motion: "Motion detector", smoke: "Smoke detector", handle: "Window handle or contact", panel: "Room thermostat" } },
    openings: { title: "Windows and doors", none: "None are drawn yet.", count_one: "1 is drawn. Tap it to change it.", count: "{number} are drawn. Tap one to change it, or drag it along the wall.",
      add: { window: "Draw a window", door: "Draw a door", roof: "Draw a roof window" }, where: { window: "Tap the wall where the window is.", door: "Tap the wall where the door is.", roof: "Tap the room that has the roof window." },
      search: "Look for them in the picture", found: "{number} more found.", nothing: "The page found no more in the picture. Draw them yourself.", remove: "Remove", what: "What is here?",
      names: { window: "Window", blind: "Window with blind", door: "Door", roof: "Roof window", roof_blind: "Roof window with blind" }, label: "{kind}, {room}" },
    maybe: { room: "Is this a room?", window: "Is this a window?", door: "Is this a door?", text: "The page is not sure here. You see the place dashed on the plan.", one: "One question.", step: "Question {at} of {number}.",
      yes: "Yes, a room", yes_more: "Yes, these are {number} rooms", no: "No, no room", other: "Show another suggestion", neither: "Neither", later: "Leave out all the others", spot: "Question {at}: {what}" },
    homes: { title: "Where do these belong?", text: "Tap the room. The device is put there, and you can drag it afterwards.", area: "Area in Home Assistant: {room}", later: "Not now", more_one: "Then 1 more comes.", more: "Then {number} more come." },
    walls: { start: "Arrange the devices anew", text: "Blinds and handles go into the windows, switches and sockets to the walls, detectors to the middle. This also moves devices that you placed yourself.", back: "Back to where they were", done: "The devices are arranged anew. You can still drag each one freely, for example a switch under a table." },
    live: { disabled: "Disabled in Home Assistant", unknown: "Not known", siren: "Alarm!", quiet: "No alarm", partly: "No alarm, {on} of {all} on", on: "On", off: "Off", level: "On, {percent} %", part: "{on} of {all} on", open: "Open", closed: "Closed", position: "{percent} % open", opening: "Opening", smoke: "Smoke detected!", leak: "Water detected!", motion: "Movement detected", still: "No movement", tilted: "Tilted", draws: "{power} now", saving: "The gateway is being backed up", writing: "Settings are being written back", checking: "The gateway is being checked", learning: "Ready to learn new devices", offline: "The gateway cannot be reached", listening: "Listening to your devices", closing: "Closing", lamps: "{number} on" },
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
      access: "Turn on write access first: Settings > Devices & services > Opus GreenNet Bridge > Configure > Write access to device settings.", to_access: "Open settings",
      password: "Set a password for the backups first, in the tab Backup. The links are saved before anything is written.", to_password: "Set a password",
      test: "Now test it: use the button or sensor once and see whether every device does what it should.",
      written: "Written and read back.", by_hand: "Something is left for you to do.", partly: "Not everything worked.", undo: "Undo", missing: "The gateway does not know “{name}” any more.",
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
    dashboard: { title: "Dashboard for the house", without: "It also works without a floor plan: a page of its own in the sidebar with your rooms as a list, to switch lights, blinds and heating.", text: "Your floor plan as a page of its own in the sidebar, to switch lights, blinds and more. Devices of other brands can be added there. Nothing of OPUS can be changed there.",
      show: "Show as a dashboard of its own", everybody: "All users of your Home Assistant see it, with the plans and pictures.", automations: "Show all users which automation switches what", automations_text: "Otherwise only administrators see it.", open: "Open the dashboard" },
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
      everybody: "Das Bild bleibt in deinem Home Assistant. Alle Benutzer sehen es im Haus-Dashboard.",
      picture: "Bild oder PDF wählen", blank: "Ohne Bild beginnen" },
    floor_names: ["Erdgeschoss", "Obergeschoss", "Dachgeschoss", "Keller", "Garage", "Garten"], next_name: "Stockwerk {number}",
    files: { title: "Alle Pläne", text: "Heb sie als Datei auf oder nimm sie in ein anderes Home Assistant mit.", save: "Als Datei speichern", load: "Aus Datei laden",
      warning: "Die Datei enthält deine Bilder. Gib sie nur weiter, wenn das für dich in Ordnung ist.",
      same_one: "Einen Plan mit diesem Namen gibt es schon.", same: "{number} Pläne mit diesen Namen gibt es schon.",
      replace: "Ersetzen", add: "Zusätzlich anlegen", loaded_one: "1 Plan wurde geladen.", loaded: "{number} Pläne wurden geladen.",
      others: "Geräte anderer Hersteller mitspeichern", others_text: "Sie gehören nicht zu OPUS und stehen nur in der Datei, wenn du das möchtest.",
      gone: "Diese OPUS-Geräte gibt es hier nicht, sie fehlen auf den Plänen: {names}", gone_others: "Diese Geräte anderer Hersteller gibt es hier nicht, sie fehlen auf den Plänen: {names}",
      others_failed: "Die Plätze der Geräte anderer Hersteller ließen sich nicht speichern.",
      not_saved: "Diese OPUS-Geräte gibt es nicht mehr, sie stehen nicht darin: {names}", not_saved_others: "Diese Geräte anderer Hersteller gibt es nicht mehr, sie stehen nicht darin: {names}",
      first: "Pläne aus einer Datei laden", working: "Die Pläne werden verarbeitet …",
      file_saved: "Die Datei ist gespeichert.",
      kept_back_one: "1 Taster oder Sensor, den nur Verknüpfungen nennen, steht nicht darin. Beim Ersetzen eines Plans bleibt er.",
      kept_back: "{number} Taster oder Sensoren, die nur Verknüpfungen nennen, stehen nicht darin. Beim Ersetzen eines Plans bleiben sie." },
    gone: { title: "Nicht mehr vorhanden", text: "Diese Geräte haben noch einen Platz auf deinen Plänen, es gibt sie aber nicht mehr.", opus: "OPUS", others: "Andere Hersteller", take_off: "Von den Plänen nehmen",
      opus_text: "Lernst du dasselbe Gerät wieder an, steht es wieder an seinem Platz. Nimmst du es von den Plänen, musst du es danach neu setzen.", mark: "nicht mehr vorhanden" },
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
      unit: "Name der Wohnung", save_unit: "Speichern", picture: "Bild wählen", other_picture: "Anderes Bild wählen", turn_left: "Nach links drehen", turn_right: "Nach rechts drehen",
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
      changed: "Dieser Plan wurde inzwischen an anderer Stelle geändert, deshalb wurde deine letzte Änderung nicht gespeichert. Der Plan wurde neu gelesen; bitte mache die Änderung noch einmal.",
      not_found: "Das gibt es nicht mehr. Die Seite wurde neu gelesen.", other: "Das ließ sich nicht speichern. Bitte versuche es noch einmal." },
    pages: { title: "Welche Seiten sind Grundrisse?", one: "Welche Seite ist der Plan?", text: "Aus jeder Seite wird ein eigener Plan.", page: "Seite {number}", take: "Diese Seiten nehmen", take_one: "Diese Seite nehmen",
      more: "Es werden nur die ersten {number} Seiten gezeigt.", reading: "Das PDF wird gelesen ..." },
    signs: { title: "Zeichen aus dem Elektroplan", text: "Tippe ein Zeichen im Plan an und wähle das Gerät, das dort ist.", found: "{number} Zeichen aus dem Elektroplan warten unter „Geräte“.",
      which: "Welches Gerät ist hier?", nothing: "Alle Geräte sind schon auf einem Plan.", others: "Andere Geräte", wrong: "Ist es etwas anderes?", remove: "Zeichen entfernen", remove_all: "Alle Zeichen entfernen", label: "Zeichen: {kind}",
      names: { light: "Lampe", button: "Wandtaster", switch: "Funktaster", socket: "Steckdose", cover: "Jalousietaster", motion: "Bewegungsmelder", smoke: "Rauchmelder", handle: "Fenstergriff oder Kontakt", panel: "Raumthermostat" } },
    openings: { title: "Fenster und Türen", none: "Noch sind keine eingezeichnet.", count_one: "1 Stück eingezeichnet. Tippe es an, um es zu ändern.", count: "{number} Stück eingezeichnet. Tippe eins an, um es zu ändern, oder zieh es an der Wand entlang.",
      add: { window: "Fenster einzeichnen", door: "Tür einzeichnen", roof: "Dachfenster einzeichnen" }, where: { window: "Tippe auf die Wand, an der das Fenster ist.", door: "Tippe auf die Wand, in der die Tür ist.", roof: "Tippe in den Raum, über dem das Dachfenster ist." },
      search: "Im Bild danach suchen", found: "{number} weitere gefunden.", nothing: "Die Seite hat im Bild keine weiteren gefunden. Zeichne sie selbst ein.", remove: "Entfernen", what: "Was ist hier?",
      names: { window: "Fenster", blind: "Fenster mit Jalousie", door: "Tür", roof: "Dachfenster", roof_blind: "Dachfenster mit Jalousie" }, label: "{kind}, {room}" },
    maybe: { room: "Ist das ein Raum?", window: "Ist das ein Fenster?", door: "Ist das eine Tür?", text: "Hier ist sich die Seite nicht sicher. Die Stelle siehst du gestrichelt im Plan.", one: "Eine Frage.", step: "Frage {at} von {number}.",
      yes: "Ja, ein Raum", yes_more: "Ja, das sind {number} Räume", no: "Nein, kein Raum", other: "Anderen Vorschlag zeigen", neither: "Keins von beiden", later: "Alle übrigen weglassen", spot: "Frage {at}: {what}" },
    homes: { title: "Wohin gehören diese Geräte?", text: "Tippe den Raum an. Das Gerät kommt dorthin, danach kannst du es noch ziehen.", area: "Bereich in Home Assistant: {room}", later: "Jetzt nicht", more_one: "Danach kommt noch 1 Gerät.", more: "Danach kommen noch {number} Geräte." },
    walls: { start: "Geräte neu anordnen", text: "Jalousien und Griffe kommen in die Fenster, Taster und Steckdosen an die Wände, Melder in die Mitte. Das verschiebt auch Geräte, die du selbst gesetzt hast.", back: "Zurück, wie es war", done: "Die Geräte sind neu angeordnet. Du kannst trotzdem jedes frei ziehen, zum Beispiel einen Taster unter den Tisch." },
    live: { disabled: "In Home Assistant deaktiviert", unknown: "Nicht bekannt", siren: "Alarm!", quiet: "Kein Alarm", partly: "Kein Alarm, {on} von {all} an", on: "An", off: "Aus", level: "An, {percent} %", part: "{on} von {all} an", open: "Offen", closed: "Geschlossen", position: "{percent} % offen", opening: "Fährt hoch", smoke: "Rauch erkannt!", leak: "Wasser erkannt!", motion: "Bewegung erkannt", still: "Keine Bewegung", tilted: "Gekippt", draws: "{power} gerade", saving: "Das Gateway wird gesichert", writing: "Einstellungen werden zurückgeschrieben", checking: "Das Gateway wird geprüft", learning: "Bereit zum Anlernen neuer Geräte", offline: "Das Gateway ist nicht erreichbar", listening: "Hört auf deine Geräte", closing: "Fährt runter", lamps: "{number} an" },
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
      access: "Schalte zuerst den Schreibzugriff ein: Einstellungen > Geräte & Dienste > Opus GreenNet Bridge > Konfigurieren > Schreibzugriff auf Geräteeinstellungen.", to_access: "Einstellungen öffnen",
      password: "Lege zuerst im Reiter Sicherung ein Passwort fest. Vor dem Schreiben werden die Verknüpfungen gesichert.", to_password: "Passwort festlegen",
      test: "Jetzt prüfen: Betätige den Taster oder Sensor einmal und sieh nach, ob jedes Gerät tut, was es soll.",
      written: "Geschrieben und zurückgelesen.", by_hand: "Etwas bleibt für dich zu tun.", partly: "Nicht alles hat geklappt.", undo: "Rückgängig machen", missing: "Das Gateway kennt „{name}“ nicht mehr.",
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
    dashboard: { title: "Haus-Dashboard", without: "Geht auch ohne Grundriss: eine eigene Seite in der Seitenleiste mit deinen Räumen als Liste, um Licht, Jalousien und Heizung zu schalten.", text: "Dein Grundriss als eigene Seite in der Seitenleiste, um Lampen, Jalousien und mehr zu schalten. Geräte anderer Hersteller kannst du dort ergänzen. An OPUS lässt sich dort nichts verstellen.",
      show: "Als eigenes Dashboard zeigen", everybody: "Alle Benutzer deines Home Assistant sehen es, mit den Plänen und Bildern.", automations: "Allen Benutzern zeigen, welche Automation was schaltet", automations_text: "Sonst sehen das nur Administratoren.", open: "Dashboard öffnen" },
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
/** Words of a page that are looked at for the names of rooms, and how long one may be. */
const PLAN_WORDS = 600;
const PLAN_WORD = 40;
// Two words nearer than this share of the sheet are one name, as in "Wohnen / Essen".
const ONE_NAME = 0.06;
// How closely a plan is looked at for all its rooms at once, in pixels of the longer side.
const SEEN_ROOMS = 1400;
/** How closely a plan is looked at when its rooms grow together, in pixels of the longer side. */
const SEEN_GROWN = 900;
/** More questions than this about one picture are a burden and no help. */
const MOST_QUESTIONS = 5;
/** How long signs are looked for; after that the picture is read like any other. */
const READING_MS = 25000;
/** How long rooms and openings are looked for; an old phone needs a minute for a photo. */
const ROOMS_MS = 180000;
/** Pixels as they can be handed to a worker. */
const bare = ({ data, width, height }) => ({ data, width, height });
/** Let a file of this page work on a picture beside the page, for a limited time. */
function inWorker(name, plan, buffers, most) {
  const worker = new Worker(partOfPage(name), { type: "module" });
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error("Reading the plan took too long")), most);
    worker.onmessage = ({ data }) => { clearTimeout(timer); resolve(data); };
    worker.onerror = (event) => { clearTimeout(timer); reject(new Error(event.message || "The plan could not be read")); };
    worker.postMessage(plan, buffers);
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
  node.append(...children.filter((child) => child));
  return node;
};
/** The size of the drawing on a sheet of this shape; the shorter side is 1000. */
const sizeOf = (ratio) => [1000 * Math.max(1, ratio), 1000 * Math.max(1, 1 / ratio)];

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
async function pageOf(pdf, number, side, words = false) {
  const page = await pdf.getPage(number);
  const size = page.getViewport({ scale: 1 });
  const viewport = page.getViewport({ scale: side / Math.max(size.width, size.height) });
  const canvas = el("canvas", { width: Math.max(1, Math.round(viewport.width)), height: Math.max(1, Math.round(viewport.height)) });
  await page.render({ canvas, viewport, background: "#fff" }).promise;
  // What is written on a drawn plan tells the names of its rooms; a scan has no writing to read.
  if (words) {
    try {
      const { items } = await page.getTextContent();
      canvas.words = items.filter(({ str }) => str?.trim() && str.length <= PLAN_WORD).slice(0, PLAN_WORDS).map(({ str, transform, width }) => {
        const [x, y] = viewport.convertToViewportPoint(transform[4] + (width || 0) / 2, transform[5]);
        return { text: str.trim(), at: [x / canvas.width, y / canvas.height] };
      });
    } catch (err) {
      // The plan is read without the names then.
      tell(err);
    }
  }
  page.cleanup();
  return canvas;
}

// -- finding the walls of a room, in the browser only ---------------------------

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

/** The rooms of a picture, looked at closely where the plan is; `drawn` are those of an electrical plan. */
function roomsOf(picture, drawn, names = []) {
  const part = planOn(planPixels(picture, SEEN_ROOMS));
  const [pixels, closer] = [SEEN_ROOMS, SEEN_GROWN].map((side) => bare(planPixels(picture, side, part)));
  return inWorker("opus-plan-reader.js", { job: "rooms", pixels, closer, part, drawn, names }, [pixels.data.buffer, closer.data.buffer], ROOMS_MS);
}

/** The areas of a garden, whether the picture is a photo from above or a drawing on paper. */
function gardenIn(picture) {
  const pixels = pixelsOf(picture, SEEN_DRAWING);
  let paper = 0;
  for (let at = 0; at < pixels.data.length; at += 4) if (Math.min(pixels.data[at], pixels.data[at + 1], pixels.data[at + 2]) > 224) paper += 1;
  const drawn = paper * 4 > 0.35 * pixels.data.length ? findDrawn(pixels) : [];
  return drawn.length ? drawn : findGarden(pixelsOf(picture, SEEN_GARDEN));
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
const shared = { leftFor: null };

export {
  alongOf, APART, area, around, AT_WALL, bare, bowOf, boxArea, boxesOf, circled, clip, clipped, closed, COMMAND,
  COMMAND_DAYS, COMMAND_DEVICES, COMMAND_LINKS, common, cornersOf, CROWD, curve, cutCorner, cutWall, darkSpots,
  dented, distances, DOOR, el, FILE_BYTES, FILE_FORMAT, FILE_VERSION, filledBox, findDrawn, findGarden, findRoom,
  FLAT, gardenIn, GATEWAY, GATEWAY_ICONS, GATEWAY_JOBS, gridOf, HEATING, HOUSE_DOOR, icon, IMAGE_BYTES, IMAGE_SIDES,
  IN_WALL, inside, inWorker, isCalm, isOutside, isTree, JOIN_GAP, joined, joinedOf, KIND_ICONS, LEVEL_COLOURS,
  LEVEL_ICONS, LEVELS, longParts, mask, materialOf, MATERIALS, MESSAGE_BYTES, MOST_CORNERS, MOST_FLOORS,
  MOST_OPENINGS, MOST_QUESTIONS, MOST_ROOMS, MOST_SIGNS, NAME_HINTS, NAME_LENGTH, NAME_SPACE, NAMED_AFTER_OTHERS,
  nearest, NO_ROOM, ON_SIGN, ONE_NAME, OPENING_ICONS, openPdf, outline, pageOf, PDF_BYTES, PDF_PAGES, PIECES,
  pixelsOf, PLAN_WORD, PLAN_WORDS, planOn, planPixels, possible, QUESTIONS, READING_MS, REFRESH_MS, RETRY_MS, RISING,
  ROOF, ROOM_AND_DEVICE, ROOM_SIDE, ROOM_WRITTEN, roomiest, ROOMS_MS, roomsBetween, roomsOf, ROOMY, roomyBox, same,
  SAME_ROOM, SEEN, SEEN_DRAWING, SEEN_GARDEN, SEEN_GROWN, SEEN_ROOMS, shaped, share, shared, shrink, SIGN_ICONS,
  SIGNS_FOR, signsFor, sizeOf, SLANT, STARTS_AT_WALL, STARTS_IN_MIDDLE, STEP, stick, STICKY, SURE, svg, tell,
  TELLING, TEXTS, TINTS, TITLE, together, united, UNNAMED, WALL, WALL_LENGTHS, WALL_SIDE, wallsOf, widest,
  WINDOW_WORDS, withoutHoles, wordsOf, ZOOMS,
};
