/** Floor plan tab: rooms. */

/** Files of this page, with the same mark of the version. */
const partOfPage = (name) => { const url = new URL(name, import.meta.url); url.search = new URL(import.meta.url).search; return url.href; };
const {
  COMMAND, GATEWAY, IN_WALL, KIND_ICONS, LEVELS, MATERIALS, MOST_CORNERS, MOST_OPENINGS, MOST_QUESTIONS, MOST_ROOMS,
  MOST_SIGNS, NAMED_AFTER_OTHERS, NAME_HINTS, NAME_LENGTH, ONE_NAME, ON_SIGN, OPENING_ICONS, PIECES, QUESTIONS,
  READING_MS, ROOF, ROOMS_MS, ROOM_AND_DEVICE, ROOM_SIDE, ROOM_WRITTEN, SAME_ROOM, SEEN, SEEN_ROOMS, SIGNS_FOR,
  STARTS_AT_WALL, STARTS_IN_MIDDLE, STEP, STICKY, SURE, TINTS, UNNAMED, WALL, WALL_LENGTHS, WALL_SIDE, WINDOW_WORDS,
  ZOOMS, alongOf, area, around, bare, bowOf, boxesOf, circled, clip, clipped, closed, common, cornersOf, cutCorner,
  cutWall, darkSpots, dented, distances, el, findRoom, gardenIn, icon, inWorker, inside, isCalm, isOutside, isTree,
  joined, joinedOf, longParts, materialOf, nearest, outline, pixelsOf, planOn, planPixels, possible, roomsBetween,
  roomsOf, roomyBox, shaped, share, signsFor, sizeOf, stick, svg, tell, together, united, wallsOf, widest, wordsOf,
} = await import(partOfPage("opus-plan-tools.js"));

export const withRooms = (Base) => class extends Base {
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
    if (outside) {
      drawing.append(this._garden(floor, line, thick, width, height), glow);
      return drawing;
    }
    // The walls towards the outside are thicker.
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
        label._room = room.box;
        label.style.left = `${box[0] * 100}%`;
        label.style.top = `${box[1] * 100}%`;
        // A name may run on beside a slanted wall, as far as it stays in the room.
        const line = box[1] + 0.035;
        const reach = [box[2], (box[2] + room.box[2]) / 2, room.box[2] - 0.02].filter((right) => right >= box[2] && inside(room, [right, line])).pop();
        label.style.width = `${(reach - box[0]) * 100}%`;
        // Below a handle or a blind in the wall above it, which would cover it. A letter is about an eightieth of the sheet wide.
        const above = [...this._windows(floor).values()].some(({ at: [x, y] }) => Math.abs(y - box[1]) < 0.04 && x > box[0] - 0.03 && x < box[0] + 0.05 + name.length / 80);
        label.classList.toggle("under", above);
        // A pond or a winding path has no upper left corner: its name goes where it is widest.
        // In the chosen room the corners are full of handles.
        const chosen = this._editing && this._mode === "rooms" && floor.rooms[this._room] === room;
        if (chosen || (isOutside(floor.name) && room.corners?.length > 4)) {
          const [from, to, y] = room.corners?.length > 4 ? widest(room) : [room.box[0], room.box[2], (room.box[1] + room.box[3]) / 2];
          label.style.left = `${(from + to) / 2 * 100}%`;
          label.style.top = `${y * 100}%`;
          label.style.width = "";
          label.classList.remove("under");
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
    this._sendLater(`${this._gateway.entry_id} rooms ${floor.id}`, this._drawnFrom(floor, ["rooms"], { type: `${COMMAND}/set_rooms`, entry_id: this._gateway.entry_id,
      floor_id: floor.id, rooms, image_hidden: floor.image_hidden }, old));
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
    try {
      await this._drawFound(picture, floorId);
    } catch (err) {
      tell(err);
      this._nothing = true;
    }
    this._busy = false;
    if (this.isConnected) this._render();
  }

  /** Draw what is made out in the picture of a floor, and ask about the rest. */
  async _drawFound(picture, floorId) {
    const garden = this._outside;
    let found = [];
    let signs = [];
    if (garden) found = gardenIn(picture);
    else {
      ({ rooms: found, signs } = await this._readSigns(picture));
      // A drawn PDF tells where the names of its rooms are written; a scan has no writing to read.
      found = await roomsOf(picture, found, this._writtenRooms(picture.words || []));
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
    found.sort(({ boxes: [a] }, { boxes: [b] }) => a[1] + a[0] / 2 - b[1] - b[0] / 2);
    const drawn = (all, others) => all.flatMap((boxes) => {
      const name = this._freshName(others);
      const room = this._oneShape(boxes.map((box) => ({ name, box }))).map((one) => circled(one, this._ratio(floor)));
      others.push(...room);
      return room;
    });
    for (const { boxes, sure } of found) if (sure >= SURE && rooms.length + boxes.length <= MOST_ROOMS) drawn([boxes], rooms);
    this._maybes.delete(floorId);
    if (garden) {
      if (rooms.length) this._saveRooms(floor, rooms);
      return;
    }
    // What the page is not sure of is not drawn but asked, one after the other.
    const all = [...rooms];
    const asks = found.filter(({ sure }) => sure < SURE).map(({ boxes, sure, options }) => ({ sure, options: [[boxes], ...options].map((option) => drawn(option, all)), pick: 0, openings: [] }));
    let openings = [];
    try {
      openings = await this._openingsIn(picture, floor, [...rooms, ...asks.flatMap(({ options }) => options[0])], covers);
    } catch (err) {
      // The rooms are made out already; windows and doors can be looked for again.
      tell(err);
    }
    const beside = (walls, at) => Boolean(this._inWall({ ...floor, rooms: walls }, at, 0.05, "door", 0.04));
    const own = [];
    const unsure = asks.length > 0;
    for (const { sure, ...one } of openings) {
      if (sure < SURE) asks.push({ sure, opening: one });
      else if (!unsure || beside(rooms, one.at)) own.push(one);
      else asks.find(({ options }) => options && beside(options[0], one.at))?.openings.push(one);
    }
    if (rooms.length) this._saveRooms(floor, this._namedByPlan(rooms, picture.words));
    if (rooms.length || own.length) this._saveOpenings(floor, own);
    this._doubt(floor, asks);
  }

  /** Where the name of a room is written on the plan; the search for rooms draws one room around each. */
  _writtenRooms(words) {
    const known = new Set(this._gateway.devices.map((device) => wordsOf(this._roomOf(device)).join(" ")).filter(Boolean));
    const places = [];
    for (const { text, at } of words) {
      const parts = wordsOf(text);
      if (!parts.length || parts.length > 3) continue;
      if (!known.has(parts.join(" ")) && !parts.some((word) => ROOM_WRITTEN.test(word) || SAME_ROOM.some(([kind]) => kind === word))) continue;
      if (!places.some((other) => Math.hypot(other[0] - at[0], other[1] - at[1]) < ONE_NAME)) places.push(at);
    }
    return places;
  }

  /** Rooms take the names that are written in them on the plan, in the words of Home Assistant where these are known. */
  _namedByPlan(rooms, words) {
    if (!words?.length) return rooms;
    const known = [...new Set(this._gateway.devices.map((device) => this._roomOf(device)).filter((name) => name && name.length <= NAME_LENGTH))];
    const used = new Set();
    const names = new Map();
    for (const name of new Set(rooms.map((room) => room.name))) {
      const parts = rooms.filter((room) => room.name === name);
      // A smaller room on this one has its own name.
      const written = words.filter(({ at }) => parts.some((part) => inside(part, at))
        && !rooms.some((other) => other.name !== name && inside(other, at) && area(other) < area(parts[0])));
      const found = written.map(({ text }) => this._roomWord(text, known)).find((word) => word && !used.has(word));
      if (!found) continue;
      used.add(found);
      names.set(name, found);
    }
    return rooms.map((room) => (names.has(room.name) ? { ...room, name: names.get(room.name) } : room));
  }

  /** The name of a room that a word on a plan stands for, or null: "Kochen" is the "Küche" of Home Assistant. */
  _roomWord(text, known) {
    const words = wordsOf(text);
    if (!words.length || words.length > 3) return null;
    const same = known.filter((name) => wordsOf(name).join(" ") === words.join(" "));
    if (same.length === 1) return same[0];
    const kinds = words.filter((word) => SAME_ROOM.some(([kind]) => kind === word));
    if (!kinds.length) return null;
    const close = known.filter((name) => kinds.every((word) => wordsOf(name).includes(word)));
    if (close.length === 1) return close[0];
    // A stray letter of a scan is not part of the name.
    const parts = text.replace(/(\p{Ll})(?=\p{Lu})/gu, "$1 ").split(/[^\p{L}]+/u).filter(Boolean);
    const rooms = parts.filter((part) => SAME_ROOM.some(([kind]) => kind === wordsOf(part)[0]));
    return (rooms.length === parts.length ? text : rooms.join("/")).slice(0, NAME_LENGTH);
  }

  /** Ask about what was not made out for sure, rooms first; an answer is only needed for as long as the page is open. */
  _doubt(floor, all) {
    // The rest can be drawn by hand faster than answering.
    const asks = all.sort((one, other) => Boolean(one.opening) - Boolean(other.opening) || other.sure - one.sure).slice(0, MOST_QUESTIONS);
    if (asks.length) this._maybes.set(floor.id, { asks, at: 0 });
    else this._maybes.delete(floor.id);
  }

  /** The questions that are left for this plan, or null. */
  _asked(floor) {
    return this._maybes.get(floor.id) || null;
  }

  /** Take what was asked about into the plan, or leave it out; then comes the next question. */
  _answer(floor, kind) {
    const maybe = this._maybes.get(floor.id);
    const { asks, at } = maybe;
    const { options, pick, openings, opening } = asks[at];
    const now = this._newest(floor);
    if (kind && options && now.rooms.length + options[pick].length > MOST_ROOMS) {
      this._error = "too_many_rooms";
      this._render();
      return;
    }
    asks.splice(at, 1);
    maybe.at = Math.min(at, asks.length - 1);
    // Saving draws the page again, so nothing may be left to ask by then.
    if (!asks.length) this._maybes.delete(floor.id);
    if (kind && options) {
      const others = [...now.rooms];
      const rooms = options[pick].map((room) => { const named = { ...room, name: this._freshName(others) }; others.push(named); return named; });
      this._saveRooms(now, [...now.rooms, ...rooms]);
      if (openings.length) this._saveOpenings(now, [...(now.openings || []), ...openings].slice(0, MOST_OPENINGS));
    } else if (kind) this._saveOpenings(now, [...(now.openings || []), { ...opening, kind }].slice(0, MOST_OPENINGS));
    this._render();
  }

  /** What is asked about, dashed on the plan; a tap on a question mark asks that one first. */
  _maybeNodes(floor) {
    const maybe = this._asked(floor);
    if (!maybe) return [];
    const texts = this._texts.maybe;
    const ratio = this._ratio(floor);
    const [width, height] = sizeOf(ratio);
    const sheet = svg("svg", { class: isCalm() ? "maybe still" : "maybe", viewBox: `0 0 ${width} ${height}`, preserveAspectRatio: "none", "aria-hidden": "true" });
    const marks = maybe.asks.map(({ options, pick, opening }, index) => {
      const asked = index === maybe.at;
      const rooms = options?.[pick] ?? [];
      const spot = opening && this._inWall(floor, opening.at, opening.wide, opening.kind);
      const shapes = rooms.map((room) => outline(room, width, height));
      if (opening) {
        // As long as the opening, and thick enough to be seen.
        const [x, y] = [(spot?.at ?? opening.at)[0] * width, (spot?.at ?? opening.at)[1] * height];
        const [along, out] = [opening.wide * height / 2, 0.012 * Math.max(width, height)];
        const turn = (spot?.turn ?? 0) * Math.PI / 180;
        shapes.push(`M${[[-along, -out], [along, -out], [along, out], [-along, out]].map(([a, b]) => `${x + a * Math.cos(turn) - b * Math.sin(turn)} ${y + a * Math.sin(turn) + b * Math.cos(turn)}`).join("L")}Z`);
      }
      sheet.append(...shapes.map((d) => svg("path", { d, class: asked ? "asked" : "" })));
      const [left, top, right, bottom] = opening ? [...opening.at, ...opening.at] : rooms[0].box;
      const what = texts[opening ? opening.kind === "door" ? "door" : "window" : "room"];
      const node = el("button", { type: "button", className: "question", "aria-label": this._fill(texts.spot, { at: index + 1, what }), title: what, "aria-pressed": String(asked),
        onclick: (event) => { event.stopPropagation(); maybe.at = index; this._render(); } }, "?");
      node.dataset.focus = `question ${index}`;
      node.style.left = `${(left + right) * 50}%`;
      node.style.top = `${(top + bottom) * 50}%`;
      return node;
    });
    return [sheet, ...marks];
  }

  /** The question about one place of the plan. */
  _maybeCard(floor) {
    const maybe = this._asked(floor);
    if (!maybe) return null;
    const texts = this._texts.maybe;
    const { options, pick, opening } = maybe.asks[maybe.at];
    const number = maybe.asks.length;
    const kind = opening && (opening.kind === "door" ? "door" : "window");
    const button = (key, icon, name, act, look = "btn") => {
      const node = this._button(look, icon, name, act, { disabled: Boolean(this._busy) });
      node.dataset.focus = `maybe ${key}`;
      return node;
    };
    const answers = opening
      // The likelier one first.
      ? [...[kind, kind === "door" ? "window" : "door"].map((one, at) => button(one, OPENING_ICONS[one], this._texts.openings.names[one], () => this._answer(floor, one === kind ? opening.kind : one), at ? "btn" : "run")),
        button("no", "mdi:close", texts.neither, () => this._answer(floor, null))]
      : [button("yes", "mdi:check", options[pick].length > 1 ? this._fill(texts.yes_more, { number: options[pick].length }) : texts.yes, () => this._answer(floor, "room"), "run"),
        button("no", "mdi:close", texts.no, () => this._answer(floor, null)),
        options.length > 1 && button("other", "mdi:swap-horizontal", texts.other, () => { maybe.asks[maybe.at].pick = (pick + 1) % options.length; this._render(); })];
    return el("div", { className: "card asks" }, el("h2", {}, texts[kind || "room"]),
      el("p", { role: "status" }, `${number > 1 ? this._fill(texts.step, { at: maybe.at + 1, number }) : texts.one} ${texts.text}`),
      el("div", { className: "choices" }, ...answers),
      number > 1 && el("div", {}, button("later", null, texts.later, () => { this._maybes.delete(floor.id); this._render(); })));
  }

  /** The signs of an electrical plan and the rooms between its lines; nothing of both for any other picture. */
  async _readSigns(picture) {
    const none = { rooms: [], signs: [] };
    try {
      const reader = await import(partOfPage("opus-electric-plan.js"));
      const pixels = planPixels(picture, Math.min(reader.SHEET_SIDE, Math.max(picture.naturalWidth || picture.width, picture.naturalHeight || picture.height)));
      const { signs, lines } = await inWorker("opus-electric-plan.js", bare(pixels), [pixels.data.buffer], READING_MS);
      if (!signs.length) return none;
      const rooms = reader.findPlanRooms(lines, signs, { longParts, closed, roomsBetween, joined });
      return { rooms, signs: reader.signsNear(signs, rooms).slice(0, MOST_SIGNS).map(({ kind, at }) => ({ kind, at: at.map(share) })) };
    } catch (err) {
      // The rooms can still be looked for as in any other picture.
      window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
      return none;
    }
  }

  /** Windows and doors in the picture, in the walls of these rooms; `covers` are the places of switches for blinds. */
  async _openingsIn(picture, floor, rooms, covers = []) {
    const ratio = this._ratio(floor);
    // As close as for the rooms, or the windows of a small plan on a large sheet are too small.
    const part = planOn(planPixels(picture, SEEN_ROOMS));
    const size = [part[2] - part[0], part[3] - part[1]];
    const near = rooms.map((room) => shaped(room, cornersOf(room).map((corner) => corner.map((line, axis) => (line - part[axis]) / size[axis]))));
    const plan = { ...floor, rooms };
    const apart = (one, two) => Math.hypot((one[0] - two[0]) * ratio, one[1] - two[1]);
    const pixels = bare(planPixels(picture, SEEN_ROOMS, part));
    const seen = await inWorker("opus-plan-reader.js", { job: "openings", pixels, rooms: near }, [pixels.data.buffer], ROOMS_MS);
    const found = seen.map((one) => ({ kind: one.kind, sure: one.sure, from: one.from.map((line, axis) => part[axis] + line * size[axis]), to: one.to.map((line, axis) => part[axis] + line * size[axis]) }))
      .slice(0, MOST_OPENINGS).map(({ kind, sure, from, to }) => (
      { kind, sure, at: [0, 1].map((axis) => share((from[axis] + to[axis]) / 2)), wide: Math.min(1, Math.round(apart(from, to) * 10000) / 10000) }))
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
    let found = [];
    try {
      found = await this._openingsIn(picture, old, old.rooms);
    } catch (err) {
      tell(err);
    }
    this._busy = false;
    if (!this.isConnected || !this._gateway?.floors?.some(({ id }) => id === old.id)) return;
    const floor = this._newest(old);
    const ratio = this._ratio(floor);
    const own = floor.openings || [];
    const more = found.filter(({ at, wide }) => !own.some((one) => Math.hypot((one.at[0] - at[0]) * ratio, one.at[1] - at[1]) < (one.wide + wide) / 2));
    const clear = more.filter(({ sure }) => sure >= SURE).map(({ sure, ...one }) => one);
    this._foundMore = { floor: floor.id, number: more.length };
    if (!more.length) tell(new Error(`No more windows or doors were made out beside ${own.length}`));
    if (clear.length) this._saveOpenings(floor, [...own, ...clear].slice(0, MOST_OPENINGS));
    this._doubt(floor, more.filter(({ sure }) => sure < SURE).map(({ sure, ...opening }) => ({ sure, opening })));
    this._render();
  }

  /** Keep the windows and doors of a floor. */
  _saveOpenings(old, openings) {
    const { entry_id: entryId } = this._gateway;
    const floor = this._newest(old);
    if (openings.length) floor.openings = openings;
    else delete floor.openings;
    this._sendLater(`${entryId} openings ${floor.id}`, this._drawnFrom(floor, ["openings"],
      { type: `${COMMAND}/set_openings`, entry_id: entryId, floor_id: floor.id, openings }, old));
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

  /** Where a roof window is: over the room at this place, null outside of all rooms. */
  _inRoof(floor, at, wide) {
    const room = this._roomAt(floor, at);
    if (room === null) return null;
    const ratio = this._ratio(floor);
    const box = around(floor.rooms.flatMap(({ box: [left, top, right, bottom] }) => [[left, top], [right, bottom]]));
    const big = Math.max((box[2] - box[0]) * ratio, box[3] - box[1]);
    return { at, turn: 0, half: wide / 2, out: [0, -1], along: [1, 0], big, inner: false, rooms: new Set([room]), roof: true };
  }

  /** Where a device stands already, the sign has done its work. */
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
    this._sendLater(`${entryId} signs ${floor.id}`, this._drawnFrom(floor, ["signs"],
      { type: `${COMMAND}/set_signs`, entry_id: entryId, floor_id: floor.id, signs }, old));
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

  /** What the next tap draws: "window", "door", "roof" or null. */
  _drawingKind(floor) {
    return this._room === null && this._drawingNow?.floor === floor.id ? this._drawingNow.kind : null;
  }

  /** Put a new window or door into the wall nearest to a tap. */
  _addOpening(floor, at) {
    const { kind } = this._drawingNow;
    const spot = ROOF.has(kind) ? this._inRoof(floor, at, 0.1) : this._inWall(floor, at, 0.1, kind, 0.3);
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
      node.style.height = `${(one.roof ? half * 1.5 : half * 2 * Math.sqrt(1 - lying * lying)) * 100}%`;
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
      const to = one.at.map((value, axis) => share(value + way[axis]));
      const spot = one.roof ? this._inRoof(floor, to, from.wide) : this._inWall(floor, to, from.wide, from.kind, 1);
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
    // A roof window stays one: in a wall it would be somewhere else.
    el("div", { className: "choices" }, ...Object.entries(texts.names).filter(([kind]) => ROOF.has(kind) === ROOF.has(one.kind)).map(([kind, name]) => {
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
      const maybe = this._maybeCard(floor);
      if (maybe) return maybe;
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
          : el("div", { className: "row" }, this._button("btn", "mdi:auto-fix", texts.again, look(size > 0), { disabled: Boolean(this._busy) }), ...this._turnButtons(floor))),
        !loaded && size > 0 && el("div", { className: "row" }, ...this._turnButtons(floor)));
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
      // From the top left, like reading, so that the same plan always gives the same places.
      free.sort((a, b) => a.at[1] - b.at[1] || a.at[0] - b.at[0]);
      const space = roomyBox(room);
      const doors = (floor.openings || []).filter(({ kind }) => kind === "door").map(({ at }) => at);
      const found = signsFor(devices.map(({ id }) => ({ id, kinds: SIGNS_FOR[this._kind(id)] || [], name: wordsOf(this._nameOf(id)).join(" ") })),
        free, [(space[0] + space[2]) / 2, (space[1] + space[3]) / 2], doors, ratio);
      const taken = new Set(found.values());
      const rest = devices.filter(({ id }) => {
        const sign = found.get(id);
        if (sign) this._place(id, sign.at, floor);
        return !sign;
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
};
