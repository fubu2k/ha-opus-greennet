/** Floor plan tab: the whole house. */

/** Files of this page, with the same mark of the version. */
const partOfPage = (name) => { const url = new URL(name, import.meta.url); url.search = new URL(import.meta.url).search; return url.href; };
const {
  APART, COMMAND, COMMAND_LINKS, FLAT, GATEWAY, GATEWAY_ICONS, GATEWAY_JOBS, HEATING, KIND_ICONS, LEVELS,
  LEVEL_ICONS, NAME_HINTS, RISING, SIGNS_FOR, SIGN_ICONS, SLANT, STEP, TELLING, UNNAMED, area, el, icon, isCalm,
  isOutside, outline, roomyBox, share, sizeOf, svg, tell,
} = await import(partOfPage("opus-plan-tools.js"));

/** Where the name of a room can go when a device is on it, the nearest place first. */
const WAYS = [0, 6, 12, 18, 24, 30, 36, 42, 56, 72, 90, 110, 130].flatMap((y) => [0, 8, 16, 24, 32, 40, 56, 72].map((x) => [x, y]))
  .sort((a, b) => a[0] + a[1] - b[0] - b[1]);

export const withHouse = (Base) => class extends Base {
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

  /** What the house has beside its card. */
  get _houseWidth() {
    const card = this._selected !== null || this._listed || this._link;
    return (this._drawnFor || 800) - (card ? this._besideWidth : 0) - 2;
  }

  /** All plans of the home seen from the side: the floors above each other, what is outside next to them. */
  _houseDrawing() {
    const plans = this._gateway.floors.filter(({ unit }) => unit === this._floor.unit);
    const beside = plans.filter(({ name }) => isOutside(name) || APART.test(name));
    // From the attic down to the cellar; what has another name keeps its place in the order of the plans.
    const height = ({ name }) => [1, 2, 3, 0].find((_, at) => NAME_HINTS[at].test(name)) ?? 1.5;
    const floors = plans.filter((floor) => !beside.includes(floor)).map((floor, at) => [floor, height(floor) + at / 100]).sort((a, b) => b[1] - a[1]).map(([floor]) => floor);
    this._drawnFor = this._content.clientWidth;
    const wide = Math.max(280, this._houseWidth);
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
      const taken = marks.filter((node) => node.dataset.level === String(number))
        .map((node) => ["left", "top"].map((side) => parseFloat(node.style[side])));
      for (const name of names) {
        const room = roomyBox(floor.rooms.filter((other) => other.name === name).reduce((a, b) => (area(b) > area(a) ? b : a)));
        const [x, y] = spot(level, [(room[0] + room[2]) / 2, room[1]]);
        if ((room[2] - room[0]) * ratio * scale < name.length * 6.5 + 10 || (room[3] - room[1]) * scale * FLAT < size * 1.25 + 26) continue;
        // A device on top of a name makes both unreadable; the floor itself tells the name.
        const half = name.length * 3.4 + size / 2;
        if (taken.some(([u, v]) => Math.abs(u - x + 6) < half && Math.abs(v - y - 12) < size / 2 + 7)) continue;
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
    if (!room) return name;
    const [whole, part] = [name.toLowerCase(), room.toLowerCase()];
    const gap = /^[\s\-_.:,/]+/;
    const after = whole.startsWith(part) ? name.slice(part.length) : "";
    if (gap.test(after) && after.replace(gap, "")) return after.replace(gap, "");
    const before = whole.endsWith(part) ? name.slice(0, -part.length) : "";
    let end = before.length;
    while (end && /[\s\-_.:,/]/.test(before[end - 1])) end -= 1;
    return end < before.length && before.slice(0, end) || name;
  }

  /** Every name is there in full and covers nothing; where there is no room for it, a tap on the device tells it. */
  _placeNames() {
    const sheet = this._frame?.querySelector(".sheet");
    if (!sheet || this._house) return;
    const paper = this._paper.getBoundingClientRect();
    const boxOf = (node) => {
      const { left, top, right, bottom } = node.getBoundingClientRect();
      return [left - paper.left, top - paper.top, right - paper.left, bottom - paper.top];
    };
    const moved = (box, x, y) => [box[0] + x, box[1] + y, box[2] + x, box[3] + y];
    const meets = (one, other) => one[0] < other[2] - 1 && one[2] > other[0] + 1 && one[1] < other[3] - 1 && one[3] > other[1] + 1;
    const within = (one, other) => one[0] >= other[0] && one[1] >= other[1] && one[2] <= other[2] && one[3] <= other[3];
    const ofRoom = (box) => box.map((line, wall) => line * (wall % 2 ? paper.height : paper.width));
    const seen = (node) => node.getClientRects().length > 0;
    const taken = [...this._paper.querySelectorAll(".mark .dot, .mark .measured, .mark .degrees, .crowd .ring")].filter(seen).map((node) => [node.closest(".mark"), boxOf(node), node.closest(".crowd")]);
    const free = (box, own) => !taken.some(([of, other]) => (of !== own || !own) && meets(box, other));
    const text = document.createRange();
    for (const label of this._paper.querySelectorAll(".label:not(.middle):not(.wide)")) {
      if (!seen(label)) continue;
      text.selectNodeContents(label);
      const room = ofRoom(label._room);
      const full = Number.parseFloat(getComputedStyle(label).fontSize);
      const measure = () => {
        const box = boxOf(text);
        box[2] = Math.min(box[2], boxOf(label)[2]);
        return box;
      };
      let box = null;
      let way = null;
      // Close to its corner, a little smaller if that is enough; then further into the room. 10px only where nothing else is left.
      for (const [size, near, top] of [[1, true], [0.9, true], [0.8, true], [1, false], [Math.min(1, 10 / full), false], [Math.min(1, 10 / full), false, true]]) {
        if (size < 1 && near && full * size < 11) continue;
        // The space kept for a blind above is not needed where the blind went into the circle of its room.
        if (top) label.classList.remove("under");
        label.style.fontSize = `${full * size}px`;
        box = measure();
        way = WAYS.find(([x, y]) => (!near || x + y <= 24) && free(moved(box, x, y), null) && (!(x || y) || within(moved(box, x, y), room)));
        if (way) break;
      }
      if (!way) {
        // A circle stands for the whole room, not for one place in it: it makes way for the name.
        const inside = [room[0] - 8, room[1] - 8, room[2] + 8, room[3] + 8];
        const under = taken.filter(([, other]) => meets(box, other));
        const [circle] = under;
        // Only the circle of this room: that of the next one would seem to belong here.
        const aside = under.length === 1 && circle[2]?.dataset.focus === `crowd ${label.textContent}` && WAYS.map(([x, y]) => moved(circle[1], x, y))
          .find((spot) => !meets(box, spot) && within(spot, inside) && !taken.some((one) => one !== circle && meets(one[1], spot)));
        if (aside) {
          circle[2].style.translate = `${aside[0] - circle[1][0]}px ${aside[1] - circle[1][1]}px`;
          circle[1] = aside;
          way = [0, 0];
        }
      }
      // A name across a device would hide both of them. The room tells its name when it is opened.
      label.classList.toggle("covered", !way);
      if (!way) continue;
      label.style.translate = `${way[0]}px ${way[1]}px`;
      taken.push([null, moved(box, ...way)]);
    }
    const roll = this._frame.scrollWidth > this._frame.clientWidth + 1;
    const edge = boxOf(sheet.classList.contains("open") || roll ? sheet : this._frame);
    const first = (mark) => (mark.getAttribute("aria-pressed") === "true" ? 2 : mark.classList.contains("linked") ? 1 : 0);
    for (const mark of [...this._paper.querySelectorAll(".mark")].sort((a, b) => first(b) - first(a))) {
      const tag = mark.querySelector(".tag");
      if (!tag || !seen(tag)) continue;
      const name = tag.querySelector(".name");
      const dot = boxOf(mark.querySelector(".dot"));
      const own = taken.filter(([of]) => of === mark).map(([, box]) => box);
      const low = Math.max(...own.map((box) => box[3]));
      const key = this._roomAt(this._floor, this._floor.places[mark.dataset.focus.slice(5)]);
      const room = this._floor.rooms.filter((one) => key !== null && this._keyOf(this._floor, one) === key).map((one) => ofRoom(one.box));
      let best = null;
      let beside = null;
      for (const width of [130, 96, 72]) {
        name.style.width = "";
        name.style.maxWidth = `${width}px`;
        // Words stay whole, unless one alone is wider than any name may be.
        if (width < 130 && name.scrollWidth > name.clientWidth) break;
        text.selectNodeContents(name);
        const wide = Math.ceil(text.getBoundingClientRect().width) + 1;
        name.style.width = `${wide}px`;
        const box = boxOf(tag);
        const [w, h] = [box[2] - box[0], box[3] - box[1]];
        const middle = (dot[0] + dot[2]) / 2;
        const rows = [[low + 2, 0], [dot[1] - h - 2, 1]];
        if (mark.classList.contains("above")) rows.reverse();
        const sides = [0, 10, -10, 20, -20, 30, -30, 42, -42].filter((x) => Math.abs(x) <= w / 2);
        const spots = [...sides.flatMap((x) => rows.map(([y]) => [middle - w / 2 + x, y])),
          [dot[2] + 3, (dot[1] + dot[3] - h) / 2], [dot[0] - w - 3, (dot[1] + dot[3] - h) / 2]].map(([x, y]) => [x, y, x + w, y + h]);
        // Most of a name stays in the room, or it would look as if the device belonged next door.
        const home = (spot) => !room.length || room.some((one) => Math.max(0, Math.min(spot[2], one[2]) - Math.max(spot[0], one[0]))
          * Math.max(0, Math.min(spot[3], one[3]) - Math.max(spot[1], one[1])) > 0.7 * w * h);
        const fits = spots.filter((spot) => within(spot, edge) && free(spot, mark) && home(spot));
        const inner = fits.find((spot) => room.some((one) => within(spot, one)));
        if (inner || (fits.length && !best)) best = { spot: inner || fits[0], wide, width, box };
        if (inner) break;
        if (beside || !first(mark)) continue;
        // What was asked for may stand next door; the chosen one also a little further off, before it covers another name.
        const spot = (first(mark) === 2 ? [0, 20, -20, 40, -40] : [0]).flatMap((y) => spots.map((one) => moved(one, 0, y))).find((one) => within(one, edge) && free(one, null));
        if (spot) beside = { spot, wide, width, box };
      }
      best ||= beside;
      if (!best && first(mark) === 2) {
        // No space at all: the chosen one is told in any case, and stays on the screen. The card names what is linked.
        const box = boxOf(tag);
        const x = Math.max(edge[0] + 4 - box[0], Math.min(0, edge[2] - 4 - box[2]));
        best = { spot: moved(box, x, 0), wide: Number.parseFloat(name.style.width), width: Number.parseFloat(name.style.maxWidth), box };
      }
      tag.classList.toggle("covered", !best);
      if (!best) continue;
      name.style.maxWidth = `${best.width}px`;
      name.style.width = `${best.wide}px`;
      tag.style.translate = `${Math.round(best.spot[0] - best.box[0])}px ${Math.round(best.spot[1] - best.box[1])}px`;
      taken.push([null, best.spot]);
    }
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
    const lost = Boolean(this._gateway.gone?.opus[id]);
    const heat = this._heatOf(id);
    const source = heat && ["valve", "heating"].includes(this._kind(id));
    const warm = Boolean(heat) && this._isWarm(id);
    // A thermostat shows the temperature of its room.
    // A radiator that heats shows how far its valve is open, as a dimmer shows its brightness.
    const open = source && warm && typeof heat.valve === "number" && heat.valve > 0 ? Math.min(100, Math.max(1, Math.round(heat.valve))) : null;
    const degrees = open !== null ? `${open}%` : heat && !source && typeof heat.temperature === "number" ? `${Math.round(heat.temperature)}°` : null;
    const label = home ? name : [name, warm && texts.heat.warm, degrees && this._degrees(open === null ? texts.heat.now : texts.heat.valve, heat), dbm === null ? null : value, texts.levels[level], repeats && texts.repeater, lost && texts.gone.mark].filter(Boolean).join(", ");
    const mark = el("button", { type: "button", className: home ? "mark home" : `mark ${level}`, title: label,
      "aria-label": label, "aria-pressed": String(this._selected === id) },
      el("span", { className: "dot" }, icon(home ? "mdi:router-wireless" : this._iconOf(id)), degrees !== null && el("span", { className: open === null ? "degrees" : "degrees valve" }, degrees)),
      warm && source && this._rising(), repeats && el("span", { className: "repeat" }, icon("mdi:repeat")),
      (this._names || this._open !== null) && el("span", { className: "tag" }, el("span", { className: "name" }, this._shortName(name, this._open ?? this._roomAt(this._homeOf(id), at))),
        this._names && !home && this._strengths && el("span", {}, value)));
    mark.dataset.focus = `mark ${id}`;
    const pane = !home && this._paneOf(this._homeOf(id), id);
    mark.classList.toggle("inwall", Boolean(pane));
    // At the side of the sheet the name goes into the room.
    if (pane && !this._house && Math.abs(pane.out[0]) > 0.5) mark.classList.add(pane.out[0] > 0 ? "at-right" : "at-left");
    mark.classList.toggle("warm", warm);
    mark.classList.toggle("lost", lost);
    // The further the valve is open, the warmer the radiator looks.
    mark.classList.toggle("heats", warm && Boolean(source));
    mark.style.setProperty("--heat", String(open !== null ? Math.max(0.25, open / 100) : source ? 1 : 0.8));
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

  /** What Home Assistant has for each device: its outputs and what can raise an alarm. */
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
        const alarm = own && domain === "binary_sensor" && (!entity.entity_category || entity.translation_key?.startsWith("handle_"));
        if (own) {
          if (!this._ownOf.has(device)) this._ownOf.set(device, []);
          this._ownOf.get(device).push(entity);
        }
        if (!output && !alarm) continue;
        if (!this._byDevice.has(device)) this._byDevice.set(device, { outputs: [], alarms: [] });
        const found = this._byDevice.get(device);
        (alarm ? found.alarms : found.outputs).push(entity.entity_id);
        // A helper that shows a switch as a light stays when the switch is disabled.
        if (output && own) found.enabled = true;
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

  /** Whether the device, or every output of an actuator, is disabled in Home Assistant. Such an entity is not in the list at all. */
  _isDisabled(id) {
    const key = this._gateway?.live?.[id]?.id;
    if (!key) return false;
    if (this._hass?.devices?.[key]?.disabled_by) return true;
    return ["light", "switch", "cover", "siren"].includes(this._kind(id)) && this._outputs().size > 0 && !this._outputs().get(key)?.enabled;
  }

  _disabledLive() {
    return { tone: "disabled", level: 1, text: this._texts.live.disabled, icon: null, disabled: true };
  }

  /** Whether Home Assistant has a state for it. After a restart many a device has not reported yet. */
  _isKnown(entity) {
    const state = this._hass.states[entity]?.state;
    return state !== undefined && !["unavailable", "unknown"].includes(state);
  }

  /** Nobody knows how the device is: that is shown, never taken for "off", "closed" or "no alarm". */
  _unsureLive(sign = null) {
    return { tone: "unsure", level: 1, text: this._texts.live.unknown, icon: sign, unsure: true };
  }

  /** What a device is doing right now, or null: the classes of its mark, how bright it is, a word and another icon. */
  _liveOf(id) {
    if (id === GATEWAY) return this._gatewayLive();
    if (this._isDisabled(id)) return this._disabledLive();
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
        text: this._fill(texts.draws, { power: `${new Intl.NumberFormat(this._german ? "de" : "en", { maximumFractionDigits: 1 }).format(Number(power.state))}\u00a0${power.attributes.unit_of_measurement || ""}`.trim() }) };
    }
    if (all && TELLING.has(this._kind(id))) return this._told(id, live.id);
    // Something that is switched and wakes the house: it counts before all other outputs.
    const alarms = all && this._gateway.alarms?.[id]?.filter(({ alarm }) => alarm);
    if (alarms?.length) {
      const raised = alarms.some(({ entity }) => this._hass.states[entity]?.state === "on");
      if (raised) return { tone: "alarm siren", level: 1, text: texts.siren, icon: "mdi:alarm-light", alarm: true };
      if (!alarms.every(({ entity }) => this._isKnown(entity))) return this._unsureLive("mdi:alarm-light-outline");
      // Another output that is on must not look like a siren that is on.
      const others = this._gateway.alarms[id].filter(({ alarm, entity }) => !alarm && this._hass.states[entity]?.state === "on").length;
      return { tone: "", level: 1, icon: "mdi:alarm-light-outline",
        text: others ? this._fill(texts.partly, { on: others, all: this._gateway.alarms[id].length }) : texts.quiet };
    }
    const found = all?.get(live.id);
    if (!found) return null;
    const known = (state) => state && !["unavailable", "unknown"].includes(state.state);
    const kind = this._kind(id);
    if (kind === "input" && found.alarms.length) {
      const high = found.alarms.some((entity) => this._hass.states[entity]?.state === "on");
      if (!high && !found.alarms.every((entity) => this._isKnown(entity))) return this._unsureLive();
      return { tone: high ? "on" : "", level: 1, text: high ? texts.on : texts.off, icon: null, on: high };
    }
    const classes = { smoke: ["smoke", "heat"], leak: ["moisture"], motion: ["motion", "occupancy"],
      handle: ["window", "door", "opening"], contact: ["window", "door", "garage_door", "opening"] }[kind];
    if (classes) {
      const sensors = found.alarms.map((entity) => this._hass.states[entity]).filter((state) => known(state) && classes.includes(state.attributes.device_class));
      const alarm = sensors.some(({ state }) => state === "on");
      // One of two contacts that is closed says nothing about the other one.
      const silent = !sensors.length || found.alarms.some((entity) => !this._isKnown(entity) && classes.includes(this._hass.states[entity]?.attributes.device_class));
      if (["handle", "contact"].includes(kind)) {
        if (!alarm && silent) return this._unsureLive();
        // A window handle has a sensor of its own for each position.
        const tilted = alarm && sensors.every(({ state, entity_id: name }) => state !== "on" || this._hass.entities[name]?.translation_key === "handle_tilt");
        return { tone: alarm ? `ajar${tilted ? " tilted" : ""}` : "shutin", level: 1, text: tilted ? texts.tilted : alarm ? texts.open : texts.closed, icon: null, on: alarm, wing: alarm };
      }
      // A motion detector that also measures the light tells it beside the movement.
      if (kind === "motion") return sensors.length ? { tone: alarm ? "senses" : "", level: 1, text: [alarm ? texts.motion : texts.still, this._lux(live.id)].filter(Boolean).join(" · "), icon: null, waves: alarm } : this._unsureLive();
      // While all is well the detector says nothing here. Without a report it cannot be told.
      return alarm ? { tone: `alarm ${kind}`, level: 1, text: texts[kind], icon: null, alarm: true } : silent ? this._unsureLive() : null;
    }
    const states = found.outputs.map((entity) => this._hass.states[entity]).filter(known);
    const of = (domain) => states.filter((state) => state.entity_id.startsWith(`${domain}.`));
    const covers = of("cover");
    const named = (domain) => found.outputs.filter((entity) => entity.startsWith(`${domain}.`));
    const silent = (domain) => !named(domain).every((entity) => this._isKnown(entity));
    if (named("cover").length) {
      if (!covers.length) return this._unsureLive();
      const cover = covers.find(({ state }) => ["opening", "closing"].includes(state)) || covers[0];
      if (["opening", "closing"].includes(cover.state)) return { tone: `moving ${cover.state === "opening" ? "upward" : "downward"}`, level: 1, text: texts[cover.state], icon: null, slats: true,
        shut: Number.isFinite(cover.attributes.current_position) ? 1 - cover.attributes.current_position / 100 : 0.5 };
      const shut = covers.every(({ state, attributes }) => state === "closed" || attributes.current_position === 0);
      // One of two blinds that is down says nothing about the other one.
      if (shut && silent("cover")) return this._unsureLive();
      // Two blinds at one actuator have one number only while they are equally far open.
      const at = covers.every(({ attributes }) => attributes.current_position === cover.attributes.current_position) ? cover.attributes.current_position : undefined;
      // The number tells how far it is open, so the symbol stays the one of a blind.
      return { tone: "", level: 1, shut: shut ? 1 : Number.isFinite(at) ? 1 - at / 100 : 0, icon: shut || Number.isFinite(at) ? "mdi:window-shutter" : "mdi:window-shutter-open",
        value: Number.isFinite(at) ? [String(Math.round(at)), "%"] : null, blind: Number.isFinite(at),
        text: shut ? texts.closed : Number.isFinite(at) && at < 100 ? this._fill(texts.position, { percent: Math.round(at) }) : texts.open };
    }
    // A switch that is shown as a light counts once, as the light.
    const lights = of("light");
    const outputs = lights.length ? lights : of("switch");
    const unsure = silent(named("light").length ? "light" : "switch");
    if (!outputs.length) return unsure ? this._unsureLive() : null;
    const on = outputs.filter(({ state }) => state === "on");
    // A lamp at a switching actuator is shown as one, also while it is off.
    const bulb = lights.length && this._kind(id) === "switch" ? KIND_ICONS.light : null;
    if (!on.length) return unsure ? this._unsureLive(bulb) : { tone: "", level: 1, text: texts.off, icon: bulb };
    const bright = Math.max(...on.map(({ attributes }) => attributes.brightness ?? 255)) / 255;
    const lamp = lights.length > 0;
    // Only a dimmer tells how bright it is; a lamp that is just switched keeps its bulb.
    // Several lamps at one device have one number only while they are equally bright.
    const dimmed = lamp && Number.isFinite(on[0].attributes.brightness) && on.every(({ attributes }) => attributes.brightness === on[0].attributes.brightness);
    // Two outputs with only one on: the symbol says so instead of looking fully on.
    const part = !dimmed && on.length < outputs.length;
    // A lamp that is on is yellow, anything else that is on blue. Red is left to alarms.
    const lit = lamp || this._kind(id) === "light";
    return { tone: lit ? "lit" : "on", level: Math.max(0.25, bright), icon: bulb, lamp, on: true,
      value: dimmed ? [String(Math.max(1, Math.round(bright * 100))), "%"] : part ? [`${on.length}/${outputs.length}`, ""] : null,
      text: part ? this._fill(texts.part, { on: on.length, all: outputs.length }) : dimmed && bright < 0.995 ? this._fill(texts.level, { percent: Math.max(1, Math.round(bright * 100)) }) : texts.on };
  }

  /** How bright a device of the gateway says it is, for the line under its name. */
  _lux(registered) {
    const state = (this._ownOf.get(registered) || []).map((entity) => this._hass.states[entity.entity_id])
      .find((one) => one?.entity_id.startsWith("sensor.") && one.attributes.device_class === "illuminance" && Number.isFinite(Number(one.state)));
    return state ? `${new Intl.NumberFormat(this._german ? "de" : "en", { maximumFractionDigits: 0 }).format(Number(state.state))}\u00a0${state.attributes.unit_of_measurement || "lx"}` : "";
  }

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
      .filter(Boolean).map(({ state, attributes }) => `${format.format(Number(state))}\u00a0${attributes.unit_of_measurement || ""}`.trim());
    const contact = flag("opening");
    const text = [contact && (contact === "on" ? texts.open : texts.closed), ...values].filter(Boolean).join(" · ");
    if (!text) return null;
    return contact === "on" ? { tone: "ajar", level: 1, text, icon: null, on: true, wing: true } : { tone: "", level: 1, text, icon: null };
  }

  /** Show what is on without drawing the plan again. */
  _showLive(fresh = false) {
    if (!this._frame || !this._gateways || !this._hass?.states) return;
    for (const mark of this._frame.querySelectorAll(".mark")) {
      const id = mark.dataset.focus.slice(5);
      const now = this._liveOf(id);
      // A lamp at full brightness reads the same with and without a dimmer that tells it.
      const key = now ? `${now.tone} ${now.level} ${now.text} ${now.value ?? ""}` : "";
      if (mark._live === key) continue;
      const before = mark._tone;
      mark._live = key;
      mark._tone = now?.tone || "";
      mark.classList.remove("lit", "on", "disabled", "unsure", "moving", "turned", "alarm", "smoke", "leak", "senses", "ajar", "tilted", "shutin", "upward", "downward", "draws", "busy", "siren", ...Object.keys(GATEWAY_ICONS), ...this._tones);
      mark.querySelectorAll(".wave, .beam, .fumes, .drawn").forEach((node) => node.remove());
      const drawn = now?.slats ? this._slats() : now?.wing ? this._wing(this._isDoor(id)) : now?.tone === "shutin" ? el("span", { className: "drawn tick" }, icon("mdi:check-bold"))
        : now?.unsure ? el("span", { className: "drawn tick doubt" }, icon("mdi:help"))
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
      if (now?.value) mark.querySelector(".dot").append(el("span", { className: "measured" }, now.value.join(/^[a-z]/i.test(now.value[1]) ? "\u202f" : "")));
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
      pane.classList.toggle("unsure", Boolean(now?.unsure));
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
    if (this._gateway.repeater_trial) return [el("p", { className: "muted" }, texts.trial)];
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
      // The plan may have been read again meanwhile.
      const now = this._gateways?.find(({ entry_id: entry }) => entry === gateway.entry_id) || gateway;
      now.repeater_modes[id] = mode;
      now.repeaters = [...now.repeaters.filter((other) => other.toUpperCase() !== id), ...(mode === "off" ? [] : [id])];
      Object.assign(relay, { step: "done", good: true, note: mode === "off" ? texts.done_off : texts.done_on });
    } catch (err) {
      if (!["write_access", "repeater_trial", "repeater_failed"].includes(err?.code)) window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
      Object.assign(relay, { step: "done", good: false, note: { write_access: texts.writes, repeater_trial: texts.trial }[err?.code] || texts.failed });
    }
    if (this._relay === relay && this.isConnected) this._render();
  }
};
