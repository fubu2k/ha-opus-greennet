/**
 * Reads electrical plans for the floor plan page: the signs for lamps, wall
 * switches, sockets and detectors, and the rooms between walls drawn as lines.
 *
 * Works on the pixels in the browser only; nothing leaves the page. What it finds
 * is a suggestion that the user confirms or changes. Loaded when a plan is read,
 * and then as a worker, so that the page stays usable and can stop it.
 */

/** Long side of a sheet for reading its signs, in pixels. */
export const SHEET_SIDE = 2400;
/** Fewer signs than this are no electrical plan. */
const LEAST_SIGNS = 4;
/** In black alone, furniture and letters look like signs now and then. */
const LEAST_BLACK = 10;
/** A drawing leaves most of the paper free; with more of one ink it is a photo or a painted plan. */
const MOST_INK = 0.09;
/** On a smaller picture, signs cannot be told from letters. */
const LEAST_SIDE = 1100;
/** What every electrical plan has; one kind alone is something else that is repeated, such as tiles or stairs. */
const COMMON = ["light", "button", "switch", "socket"];
/** Radii of round signs, as shares of the long side. */
const RADII = [0.0026, 0.0095];
/** Sides of square signs, as shares of the long side. */
const SIDES = [0.0065, 0.021];
const TURNS = 48;
const CIRCLE = Array.from({ length: TURNS }, (_, turn) => [Math.cos(2 * Math.PI * turn / TURNS), Math.sin(2 * Math.PI * turn / TURNS)]);
/** Layers of ink by hue: red, yellow, green, blue, violet. Black, the sixth, is only looked at when these hold too few signs. */
const COLOURS = [1, 2, 3, 4, 5];
const [RED, YELLOW, GREEN, BLACK] = [1, 2, 3, 6];

/** Take filled walls and other thick areas out of the black ink: signs are drawn with lines. */
function withoutFilled(ink, width, height) {
  const reach = Math.max(3, Math.round(Math.max(width, height) * 0.0021));
  const [dense, spread] = [new Uint8Array(ink.length), new Uint8Array(ink.length)];
  // Whether all pixels, or any, within reach along a line are set; first across, then down.
  const swept = (from, to, all) => {
    const half = new Uint8Array(ink.length);
    for (const [source, target, lines, length, line, along] of [[from, half, height, width, width, 1], [half, to, width, height, 1, width]]) {
      for (let one = 0; one < lines; one += 1) {
        let count = 0;
        for (let at = -reach; at < length; at += 1) {
          if (at + reach < length) count += source[one * line + (at + reach) * along];
          if (at - reach > 0) count -= source[one * line + (at - reach - 1) * along];
          if (at >= 0) target[one * line + at * along] = (all ? count === 2 * reach + 1 : count > 0) ? 1 : 0;
        }
      }
    }
  };
  const black = ink.map((one) => (one === BLACK ? 1 : 0));
  swept(black, dense, true);
  swept(dense, spread, false);
  for (let at = 0; at < ink.length; at += 1) if (spread[at] && ink[at] === BLACK) ink[at] = 0;
}

/** Which ink each pixel has; 0 is paper, grey or a pale filled area. */
function inkOf({ data, width, height }) {
  const ink = new Uint8Array(width * height);
  const pale = [];
  for (let at = 0; at < ink.length; at += 1) {
    const [red, green, blue] = [data[at * 4], data[at * 4 + 1], data[at * 4 + 2]];
    const [most, least] = [Math.max(red, green, blue), Math.min(red, green, blue)];
    const span = most - least;
    if (span < 55) { if (most < 130) ink[at] = BLACK; continue; }
    const hue = (most === red ? (green - blue) / span + (green < blue ? 6 : 0) : most === green ? (blue - red) / span + 2 : (red - green) / span + 4) * 60;
    if (least > 90 && most > 225 && hue > 40 && hue < 75) { pale.push(at); continue; }
    ink[at] = hue < 25 || hue >= 335 ? 1 : hue < 80 ? 2 : hue < 175 ? 3 : hue < 275 ? 4 : 5;
  }
  // A thin yellow line is as pale at its edges, but it is no area.
  const wash = new Uint8Array(ink.length);
  for (const at of pale) wash[at] = 1;
  const areas = pale.filter((at) => {
    let count = 0;
    for (let v = -3; v <= 3; v += 3) for (let u = -3; u <= 3; u += 3) count += wash[at + v * width + u] || 0;
    if (count < 4) ink[at] = YELLOW;
    return count >= 4;
  });
  // Lines on such an area take on its colour.
  withoutFilled(ink, width, height);
  for (const at of areas) for (const off of [-2, -1, 1, 2, -width, width, -2 * width, 2 * width]) if (ink[at + off] === YELLOW) ink[at + off] = 0;
  return ink;
}

/** Take the words out: small pieces of ink with others of their size beside them. */
function withoutWords(layer) {
  const { width, height, spots, long } = layer;
  const seen = new Uint8Array(spots.length);
  const letters = [];
  for (const start of layer.inked) {
    if (seen[start]) continue;
    seen[start] = 1;
    const part = [start];
    let [left, right, top, bottom] = [width, 0, height, 0];
    for (let next = 0; next < part.length; next += 1) {
      const x = part[next] % width;
      const y = (part[next] - x) / width;
      [left, right, top, bottom] = [Math.min(left, x), Math.max(right, x), Math.min(top, y), Math.max(bottom, y)];
      for (let v = -1; v <= 1; v += 1) {
        for (let u = -1; u <= 1; u += 1) {
          const at = part[next] + v * width + u;
          if (layer.has(x + u, y + v) && !seen[at]) { seen[at] = 1; part.push(at); }
        }
      }
    }
    const [wide, high] = [right - left + 1, bottom - top + 1];
    if (Math.max(wide, high) <= long * (layer.colour === BLACK ? 0.055 : 0.0085) && Math.max(wide, high) >= long * 0.002) letters.push({ part, x: (left + right) / 2, y: (top + bottom) / 2, wide, high });
  }
  for (const { part, x, y, wide, high } of letters) {
    const beside = (across) => letters.filter((other) => {
      const [along, off] = across ? [other.x - x, other.y - y] : [other.y - y, other.x - x];
      const size = across ? Math.max(high, other.high) : Math.max(wide, other.wide);
      // Letters of a word are about equally tall; a sign beside a cupboard is no letter.
      const least = across ? Math.min(high, other.high) : Math.min(wide, other.wide);
      return Math.abs(off) < size * 0.5 && Math.abs(along) < size * 3.2 && least > size * 0.4;
    }).length;
    if (Math.max(beside(true), beside(false)) >= 4) for (const at of part) spots[at] = 0;
  }
  layer.inked = layer.inked.filter((at) => spots[at]);
}

/** One ink of the sheet, with the questions asked about it. */
class Layer {
  constructor(ink, width, height, colour) {
    Object.assign(this, { width, height, colour, long: Math.max(width, height) });
    this.spots = new Uint8Array(ink.length);
    this.inked = [];
    for (let at = 0; at < ink.length; at += 1) if (ink[at] === colour) { this.spots[at] = 1; this.inked.push(at); }
  }

  has(x, y) {
    return x >= 0 && y >= 0 && x < this.width && y < this.height && this.spots[y * this.width + x] === 1;
  }

  /** Ink at a place or right next to it; `cover` is black ink that may lie over it. */
  near(x, y, cover = null) {
    const [across, down] = [Math.round(x), Math.round(y)];
    for (let v = -1; v <= 1; v += 1) for (let u = -1; u <= 1; u += 1) if (this.has(across + u, down + v) || cover?.has(across + u, down + v)) return true;
    return false;
  }

  /** The share of a straight line that is drawn. */
  drawn(x1, y1, x2, y2, cover = null) {
    const steps = Math.max(2, Math.round(Math.hypot(x2 - x1, y2 - y1)));
    let count = 0;
    for (let step = 0; step <= steps; step += 1) if (this.near(x1 + (x2 - x1) * step / steps, y1 + (y2 - y1) * step / steps, cover)) count += 1;
    return count / (steps + 1);
  }

  /** How much ink is in a square around a place. */
  amount(x, y, reach) {
    let count = 0;
    for (let v = Math.round(y - reach); v <= y + reach; v += 1) for (let u = Math.round(x - reach); u <= x + reach; u += 1) if (this.has(u, v)) count += 1;
    return count / (2 * reach + 1) ** 2;
  }

  wipe(left, top, right, bottom) {
    for (let y = Math.max(0, Math.round(top)); y <= Math.min(this.height - 1, bottom); y += 1) {
      this.spots.fill(0, y * this.width + Math.max(0, Math.round(left)), y * this.width + Math.min(this.width, Math.round(right) + 1));
    }
  }

  /** Straight pieces along the sheet: line, begin and end; small gaps from lines across are closed. */
  runs(upright, least) {
    const [count, length, across, along] = upright ? [this.width, this.height, 1, this.width] : [this.height, this.width, this.width, 1];
    const found = [];
    for (let line = 0; line < count; line += 1) {
      let [begin, end] = [-1, -1];
      for (let at = 0; at <= length + 4; at += 1) {
        if (at < length && this.spots[line * across + at * along]) { if (begin < 0) begin = at; end = at; continue; }
        if (begin < 0 || at - end <= 4) continue;
        if (end - begin >= least) found.push([line, begin, end]);
        begin = -1;
      }
    }
    return found;
  }
}

/** Squares: wireless switches, detectors and window handles are drawn as one. */
function squaresIn(layer, black) {
  const [small, large] = SIDES.map((side) => side * layer.long);
  const found = [];
  const lines = layer.runs(false, small).filter(([, begin, end]) => end - begin <= large * 5);
  // Squares side by side have one line in common; their upright lines part them.
  const walls = layer.runs(true, small).filter(([, begin, end]) => end - begin <= large * 5);
  const pieces = lines.flatMap(([top, begin, end]) => (end - begin <= large ? [[top, begin, end]] : []).concat(walls
    .filter(([x, from, to]) => x >= begin - 2 && x <= end - small && from <= top + 3 && to >= top + small)
    .flatMap(([x]) => walls.filter(([other, from, to]) => other - x >= small && other - x <= large && other <= end + 2 && from <= top + 3 && to >= top + small)
      .map(([other]) => [top, x, other]))));
  for (const [top, left, right] of pieces) {
    const side = right - left;
    for (const [bottom, begin, end] of lines) {
      const high = bottom - top;
      if (high < side * 0.8 || high > side * 1.3 || begin > left + 4 || end < right - 4) continue;
      const sides = (cover) => Math.min(layer.drawn(left, top, left, bottom, cover), layer.drawn(right, top, right, bottom, cover));
      const drawn = sides(null) > 0.6 ? sides(black) : 0;
      const corners = [[left, top], [right, top], [left, bottom], [right, bottom]].filter(([x, y]) => layer.near(x, y)).length;
      if (drawn >= 0.8 && corners >= 3) found.push({ left, top, right, bottom, score: drawn - Math.abs(high / side - 1) + side / layer.long });
    }
  }
  const squares = [];
  for (const one of found.sort((a, b) => b.score - a.score)) {
    if (!squares.some((other) => one.left < other.right - 4 && one.right > other.left + 4 && one.top < other.bottom - 4 && one.bottom > other.top + 4)) squares.push(one);
  }
  return squares;
}

/** Whether nothing is drawn within half a side of a square. */
function farFromWalls(layer, { left, top, right, bottom }) {
  const side = right - left;
  for (let off = 0.15; off <= 0.55; off += 0.1) {
    const [x1, y1, x2, y2] = [left - off * side, top - off * side, right + off * side, bottom + off * side];
    if ([[x1, y1, x2, y1], [x2, y1, x2, y2], [x1, y2, x2, y2], [x1, y1, x1, y2]].some((line) => layer.drawn(...line) > 0.25)) return false;
  }
  return true;
}

/** What is in a square, or null if it is not one of the signs. */
function squareKind(layer, { left, top, right, bottom }) {
  const [width, height] = [right - left, bottom - top];
  const line = (x1, y1, x2, y2) => layer.drawn(left + width * x1, top + height * y1, left + width * x2, top + height * y2);
  // From corner to corner: a wireless switch. Crossed out: a cupboard or a shaft.
  const slopes = [line(0.05, 0.05, 0.95, 0.95), line(0.05, 0.95, 0.95, 0.05)];
  if (Math.min(...slopes) > 0.75) return null;
  // Some have a bar along one side, and the line goes from corner to corner of the rest.
  const rest = [[0.2, 0, 1, 1], [0, 0.2, 1, 1], [0, 0, 0.8, 1], [0, 0, 1, 0.8]].flatMap(([x1, y1, x2, y2]) => [line(x1 + 0.04, y1 + 0.04, x2 - 0.04, y2 - 0.04), line(x1 + 0.04, y2 - 0.04, x2 - 0.04, y1 + 0.04)]);
  // Red is for alarms.
  if (layer.colour === RED && Math.max(...slopes) > 0.5) return "smoke";
  // The same sign stands for both on black sheets: a switch is at a wall, a smoke detector alone in the room.
  if (layer.colour === BLACK && Math.max(...slopes) > 0.86 && farFromWalls(layer, { left, top, right, bottom })) return "smoke";
  if (Math.max(...slopes, ...rest) > 0.86) return "switch";
  // A short arrow with a thick head: a smoke detector.
  const reach = Math.max(2, Math.round(width * 0.12));
  const heads = [[0.68, 0.68], [0.32, 0.68], [0.68, 0.32], [0.32, 0.32], [0.5, 0.5]].map(([x, y]) => layer.amount(left + width * x, top + height * y, reach));
  if (Math.max(...heads) > 0.36) return "smoke";
  // A line in the middle with a gap, as a contact is drawn.
  const [flat, upright] = [line(0.1, 0.5, 0.9, 0.5), line(0.5, 0.1, 0.5, 0.9)];
  const amount = layer.amount(left + width / 2, top + height / 2, Math.round(Math.min(width, height) * 0.38));
  return amount < 0.2 && Math.max(flat, upright) > 0.45 && Math.min(flat, upright) < 0.45 ? "handle" : null;
}

/** Whether there is paper around a square; numbers between lines for measures look like a square too. */
function standsAlone(layer, { left, top, right, bottom }) {
  const off = (right - left) * 0.25;
  const [x1, y1, x2, y2] = [left - off, top - off, right + off, bottom + off];
  return [[x1, y1, x2, y1], [x2, y1, x2, y2], [x1, y2, x2, y2], [x1, y1, x1, y2]].reduce((sum, side) => sum + layer.drawn(...side), 0) / 4 < 0.25;
}

/** Circles, or halves of them, found by what lies equally far around a centre. */
function circlesIn(layer, half) {
  const { width, height, long } = layer;
  const [small, large] = RADII.map((radius) => Math.max(4, Math.round(radius * long)));
  const best = new Map();
  const votes = new Uint16Array(width * height);
  const inked = layer.inked.filter((at) => layer.spots[at]);
  for (let radius = small; radius <= large; radius += 1) {
    const way = [...new Set(CIRCLE.map(([x, y]) => `${Math.round(x * radius)},${Math.round(y * radius)}`))].map((pair) => pair.split(",").map(Number));
    votes.fill(0);
    const least = way.length * (half ? 0.42 : layer.colour === BLACK ? 0.62 : 0.4);
    const full = [];
    for (const at of inked) {
      const x = at % width;
      const y = (at - x) / width;
      for (const [u, v] of way) {
        if (x + u < 0 || x + u >= width || y + v < 0 || y + v >= height) continue;
        const to = at + v * width + u;
        votes[to] += 1;
        if (votes[to] === Math.ceil(least)) full.push(to);
      }
    }
    for (const at of full) best.set(`${at},${radius}`, [votes[at] / way.length, at % width, Math.floor(at / width), radius]);
  }
  return [...best.values()];
}

/** The share of a circle that is drawn, and which parts. */
function partsOf(layer, x, y, radius, cover = null) {
  return CIRCLE.map(([u, v]) => layer.near(x + u * radius, y + v * radius, cover));
}

/** The share of a circle around a sign that is drawn. In black only a sign with paper around it counts, letters and doors have none. */
function around(layer, x, y, radius, share) {
  return partsOf(layer, x, y, radius * share).filter(Boolean).length / TURNS;
}

/** Whole rings, the clearest ones first; of rings in rings the outer one counts. */
function ringsIn(layer, black) {
  const seen = circlesIn(layer, false).map(([, x, y, radius]) => {
    const parts = partsOf(layer, x, y, radius);
    const cut = partsOf(layer, x, y, radius, black);
    // A filled spot has ink all over and is no ring.
    const inner = partsOf(layer, x, y, radius * 0.72).filter(Boolean).length / TURNS;
    const [own, drawn] = [parts, cut].map((all) => all.filter(Boolean).length / TURNS);
    return { x, y, radius, own, drawn: own >= 0.74 ? own : own >= 0.5 && drawn > 0.9 ? 0.75 : 0, inner };
  }).filter(({ drawn }) => drawn >= 0.74);
  seen.sort((a, b) => b.drawn * 10 + b.radius * 0.05 - b.inner - (a.drawn * 10 + a.radius * 0.05 - a.inner));
  // Lamps are often cut by lines for measures; those are as large as the ones that are not.
  const radii = seen.filter(({ own }) => own >= 0.74).map(({ radius }) => radius).sort((a, b) => a - b);
  const usual = radii[Math.floor(radii.length / 2)];
  const rings = [];
  for (const ring of seen.filter(({ own, radius }) => own >= 0.74 || (layer.colour === YELLOW && Math.abs(radius - usual) <= 1.5))) {
    const same = rings.find((other) => Math.hypot(ring.x - other.x, ring.y - other.y) < (ring.radius + other.radius) * 0.8);
    if (!same) rings.push({ ...ring, within: false });
    else if (Math.hypot(ring.x - same.x, ring.y - same.y) < 3 && Math.abs(ring.radius - same.radius) > 2.5) {
      if (ring.radius > same.radius && ring.drawn > 0.85) same.radius = ring.radius;
      same.within = true;
    }
  }
  return rings;
}

/** What a ring stands for by what is in it and around it. */
function ringKind(layer, ring, black, clear) {
  const { x, y, radius } = ring;
  const slope = (turn, from, to) => layer.drawn(x + Math.cos(turn) * radius * from, y + Math.sin(turn) * radius * from, x + Math.cos(turn) * radius * to, y + Math.sin(turn) * radius * to);
  const eighth = Math.PI / 4;
  const crossing = [slope(eighth, -0.8, 0.8), slope(3 * eighth, -0.8, 0.8)];
  const upright = [slope(0, -0.8, 0.8), slope(2 * eighth, -0.8, 0.8)];
  const filled = layer.amount(x, y, Math.max(1, Math.round(radius * 0.6)));
  if (filled > 0.8) return layer.colour === YELLOW || partsOf(layer, x, y, radius * 1.35).filter(Boolean).length > TURNS / 5 ? null : "button";
  // Arms: one for a switch, two side by side for the switch of a blind, a fan for a detector that looks one way.
  const arms = CIRCLE.map((_, turn) => slope(2 * Math.PI * turn / TURNS, 1.35, 2) > 0.85);
  const count = arms.filter((arm, turn) => arm && !arms.at(turn - 1)).length;
  // Arms opposite each other: a lamp with two or more switches.
  const across = count % 2 === 0 && arms.every((arm, turn) => !arm || [-1, 0, 1].some((off) => arms.at((turn + TURNS / 2 + off) % TURNS)));
  if (layer.colour === BLACK) {
    if (ring.drawn < 0.9 || around(layer, x, y, radius, 1.6) > 0.15) return null;
    if (count && filled < 0.05) return arms.filter(Boolean).length < 8 && (count === 1 || across) ? "button" : arms.filter(Boolean).length < 8 && count === 2 ? "cover" : null;
  }
  // Teeth all around: a detector at the ceiling.
  const teeth = [0, 1, 2, 3, 4, 5, 6, 7].filter((turn) => slope(turn * eighth, 1.3, 1.45) > 0.9).length;
  if (teeth >= 6 && layer.colour !== YELLOW) return "motion";
  if (Math.min(...crossing) > 0.8 && Math.min(...upright) < 0.8) return "light";
  if (layer.colour === YELLOW) return "light";
  if (ring.within) return "button";
  if (layer.colour === BLACK) return null;
  // Lines for measures are drawn over the signs and cut one of the two strokes.
  if (Math.max(...crossing) > 0.8 && Math.max(...upright) < 0.7) return "light";
  // Letters in it, like the ones of a room controller.
  const letters = black.amount(x, y, Math.max(1, Math.round(radius * 0.6)));
  if (radius > layer.long * 0.0045 && filled < 0.05 && letters > 0.08) return "panel";
  if (ring.drawn < 0.92 && (clear || layer.colour === GREEN)) return null;
  return filled < 0.1 && count ? (count === 1 || across ? "button" : count === 2 ? "cover" : "motion") : null;
}

/** Sockets: half a circle that is open to the room, with a stem at its back; several in a row are one. */
function socketsIn(layer) {
  const halves = [];
  for (const [, x, y, radius] of circlesIn(layer, true)) {
    if (radius < layer.long * 0.0032 || layer.amount(x, y, Math.round(radius * 0.5)) > 0.35) continue;
    const parts = partsOf(layer, x, y, radius);
    const hollow = partsOf(layer, x, y, radius * 0.6).filter(Boolean).length / TURNS;
    for (const start of [0, 1, 2, 3].map((quarter) => quarter * TURNS / 4)) {
      const [back, front] = [0, 1].map((side) => {
        let count = 0;
        for (let turn = 2; turn < TURNS / 2 - 1; turn += 1) if (parts[(start + side * TURNS / 2 + turn) % TURNS]) count += 1;
        return count / (TURNS / 2 - 3);
      });
      if (back < 0.86 || front > 0.3 || hollow > 0.4) continue;
      const turn = 2 * Math.PI * (start / TURNS + 0.25);
      const [u, v] = [Math.cos(turn), Math.sin(turn)];
      // The stem, or the line between the stems of a row.
      const stem = layer.drawn(x + u * radius * 1.15, y + v * radius * 1.15, x + u * radius * 1.8, y + v * radius * 1.8);
      const bar = layer.drawn(x + u * radius * 1.05 - v * radius * 0.8, y + v * radius * 1.05 + u * radius * 0.8, x + u * radius * 1.05 + v * radius * 0.8, y + v * radius * 1.05 - u * radius * 0.8);
      if (Math.max(stem, bar) < 0.8) continue;
      if (layer.colour === BLACK && (hollow > 0.1 || around(layer, x, y, radius, 1.3) > 0.35 || around(layer, x, y, radius, 1.6) > 0.25)) continue;
      halves.push({ x, y, radius, u, v, score: back - front + Math.max(stem, bar) });
    }
  }
  halves.sort((a, b) => b.score - a.score);
  const single = [];
  for (const one of halves) {
    if (!single.some((other) => Math.hypot(one.x - other.x, one.y - other.y) < (other.u * one.u + other.v * one.v > 0.9 ? 1.3 : 2.4) * other.radius)) single.push(one);
  }
  const rows = [];
  for (const one of single.sort((a, b) => a.x + a.y - b.x - b.y)) {
    const row = rows.find((others) => others.some((other) => other.u * one.u + other.v * one.v > 0.9 && Math.hypot(one.x - other.x, one.y - other.y) < 3 * one.radius
      && Math.abs((one.x - other.x) * one.u + (one.y - other.y) * one.v) < one.radius * 0.5));
    if (row) row.push(one);
    else rows.push([one]);
  }
  return rows.map((row) => ({ x: row.reduce((sum, { x }) => sum + x, 0) / row.length, y: row.reduce((sum, { y }) => sum + y, 0) / row.length, radius: row[0].radius * 1.4 }));
}

/** Lamps at a wall: a cross without a ring. */
function crossesIn(layer) {
  const reach = Math.max(4, Math.round(layer.long * 0.003));
  const found = [];
  for (const at of layer.inked) {
    if (!layer.spots[at]) continue;
    const x = at % layer.width;
    const y = (at - x) / layer.width;
    if (found.some((other) => Math.hypot(other.x - x, other.y - y) < reach * 3)) continue;
    if (Math.min(layer.drawn(x - reach, y - reach, x + reach, y + reach), layer.drawn(x - reach, y + reach, x + reach, y - reach)) < 1) continue;
    // Not a filled spot, and no longer lines that only cross here.
    if (layer.amount(x, y, reach) > 0.5) continue;
    if ([[1, 1], [-1, 1], [1, -1], [-1, -1]].filter(([u, v]) => layer.drawn(x + u * reach * 2.4, y + v * reach * 2.4, x + u * reach * 3, y + v * reach * 3) > 0.5).length > 1) continue;
    found.push({ x, y, radius: reach * 1.3 });
  }
  return found;
}

/** The signs in one ink. */
function signsOf(layer, black, only = false) {
  // Lines for measures cut the signs in these colours into pieces as small as letters.
  if (layer.colour !== YELLOW && layer.colour !== GREEN) withoutWords(layer);
  const signs = [];
  const add = (kind, x, y, radius) => signs.push({ kind, x, y, radius });
  for (const box of squaresIn(layer, black)) {
    const kind = squareKind(layer, box);
    if (!kind || (layer.colour === BLACK && !standsAlone(layer, box))) continue;
    add(kind, (box.left + box.right) / 2, (box.top + box.bottom) / 2, (box.right - box.left) / 2);
    layer.wipe(box.left - 2, box.top - 2, box.right + 2, box.bottom + 2);
  }
  if (only) return signs;
  const rings = (clear) => {
    for (const ring of ringsIn(layer, layer.colour === BLACK ? null : black)) {
      const kind = ringKind(layer, ring, black, clear);
      if (!kind) continue;
      add(kind, ring.x, ring.y, ring.radius);
      layer.wipe(ring.x - ring.radius - 1, ring.y - ring.radius - 1, ring.x + ring.radius + 1, ring.y + ring.radius + 1);
    }
  };
  rings(true);
  if (layer.colour === YELLOW) for (const { x, y, radius } of crossesIn(layer)) add("light", x, y, radius);
  else for (const { x, y, radius } of socketsIn(layer)) { add("socket", x, y, radius); layer.wipe(x - radius, y - radius, x + radius, y + radius); }
  if (layer.colour !== BLACK) rings(false);
  return signs;
}

/** Signs that stand below each other at the edge are the list that explains them. */
function withoutList(signs, long) {
  const listed = new Set();
  for (const sign of signs) {
    const column = signs.filter((other) => Math.abs(other.x - sign.x) < long * 0.006);
    const kinds = new Set(column.map(({ kind }) => kind));
    const beside = signs.filter((other) => !column.includes(other) && Math.abs(other.x - sign.x) < long * 0.09
      && other.y > Math.min(...column.map(({ y }) => y)) && other.y < Math.max(...column.map(({ y }) => y)));
    if (column.length >= 5 && kinds.size >= 3 && !beside.length) for (const other of column) listed.add(other);
  }
  return signs.filter((sign) => !listed.has(sign));
}

/** All signs of an electrical plan: kind, place and radius as shares of the sheet; none if it is another picture. */
export function findSigns(pixels) {
  const { width, height } = pixels;
  const long = Math.max(width, height);
  if (long < LEAST_SIDE) return [];
  const ink = inkOf(pixels);
  const black = new Layer(ink, width, height, BLACK);
  const layers = COLOURS.map((colour) => new Layer(ink, width, height, colour));
  if (Math.max(black.inked.length, layers.reduce((sum, { inked }) => sum + inked.length, 0)) > ink.length * MOST_INK) return [];
  // Red is mostly used for remarks, so only its squares count: they are alarms.
  let signs = layers.flatMap((layer) => signsOf(layer, black, layer.colour === RED));
  if (signs.length < LEAST_SIGNS) signs = signsOf(new Layer(ink, width, height, RED), black);
  if (signs.length < LEAST_SIGNS) {
    signs = signsOf(new Layer(ink, width, height, BLACK), black);
    if (signs.length < LEAST_BLACK) return [];
  }
  // The same sign found twice, for example where a line crosses it.
  const once = [];
  for (const sign of signs) {
    if (!once.some((other) => other.kind === sign.kind && Math.hypot(other.x - sign.x, other.y - sign.y) < (other.radius + sign.radius) * 0.9)) once.push(sign);
  }
  signs = withoutList(once, long);
  const common = COMMON.map((kind) => signs.filter((sign) => sign.kind === kind).length);
  if (common.filter(Boolean).length < 2 || common.reduce((sum, count) => sum + count, 0) < Math.max(LEAST_SIGNS, signs.length * 0.3)
    || Math.max(...common) > signs.length * 0.9) return [];
  return signs.map(({ kind, x, y, radius }) => ({ kind, at: [x / width, y / height], radius: radius / height }));
}

/** Long side of the sheet on which walls are followed, in pixels. */
const WALL_SIDE = 1400;

/** Straight black lines that can be walls; lines for measures end in a slash and dashed ones mark no wall. */
export function wallLines({ data, width, height }, side = WALL_SIDE) {
  const long = Math.max(width, height);
  const scale = side / long;
  const [across, down] = [Math.round(width * scale), Math.round(height * scale)];
  const walls = new Uint8Array(across * down);
  const dark = new Uint8Array(width * height);
  for (let at = 0; at < dark.length; at += 1) {
    const most = Math.max(data[at * 4], data[at * 4 + 1], data[at * 4 + 2]);
    dark[at] = most < 110 && most - Math.min(data[at * 4], data[at * 4 + 1], data[at * 4 + 2]) < 40 ? 1 : 0;
  }
  const has = (x, y) => x >= 0 && y >= 0 && x < width && y < height && dark[y * width + x] === 1;
  const reach = Math.max(4, Math.round(long * 0.0025));
  const slashed = (x, y) => {
    for (let v = -4; v <= 4; v += 1) {
      for (let u = -4; u <= 4; u += 1) {
        for (const way of [1, -1]) {
          let step = -reach;
          while (step <= reach && (has(x + u + step, y + v + way * step) || has(x + u + step + 1, y + v + way * step))) step += 1;
          if (step > reach) return true;
        }
      }
    }
    return false;
  };
  for (const upright of [false, true]) {
    const [count, length] = upright ? [width, height] : [height, width];
    const isDark = (line, at) => at < length && dark[upright ? at * width + line : line * width + at] === 1;
    for (let line = 0; line < count; line += 1) {
      const kept = [];
      let group = [];
      const finish = () => {
        // Short pieces with small gaps: a dashed line.
        if (group.length < 5 || group.some(([begin, end]) => end - begin > long * 0.05)) kept.push(...group);
        group = [];
      };
      let [begin, end] = [-1, -1];
      for (let at = 0; at <= length + 2; at += 1) {
        if (isDark(line, at)) { if (begin < 0) begin = at; end = at; continue; }
        if (begin < 0 || at - end <= 2) continue;
        if (group.length && begin - group.at(-1)[1] > long * 0.008) finish();
        group.push([begin, end]);
        begin = -1;
      }
      finish();
      for (const [from, to] of kept) {
        if (to - from < long * 0.008) continue;
        const measure = [[from, 1], [to, -1]].every(([edge, way]) => {
          for (let off = -2; off <= 2 * reach + 4; off += 2) if (upright ? slashed(line, edge + way * off) : slashed(edge + way * off, line)) return true;
          return false;
        });
        if (measure) continue;
        for (let at = from; at <= to; at += 1) {
          const [x, y] = upright ? [line, at] : [at, line];
          walls[Math.min(down - 1, Math.floor(y * scale)) * across + Math.min(across - 1, Math.floor(x * scale))] = 1;
        }
      }
    }
  }
  return { walls, width: across, height: down };
}

/**
 * The rooms of an electrical plan as lists of boxes. `tools` are the functions of
 * the floor plan page that follow walls; `signs` tell rooms from other fields.
 */
export function findPlanRooms({ walls, width, height }, signs, tools) {
  const side = WALL_SIDE;
  const pieces = tools.longParts(walls, width, height, side * 0.025);
  let rooms = tools.roomsBetween(tools.closed(pieces, width, height, side * 0.008, side * 0.09), width, height);
  // The frame of the sheet: what reaches it is the list of signs, a stamp or outside.
  const frame = [1, 1, 0, 0];
  for (let at = 0; at < pieces.length; at += 1) {
    if (!pieces[at]) continue;
    for (const [axis, value] of [(at % width) / width, Math.floor(at / width) / height].entries()) {
      if (value > 0.004) frame[axis] = Math.min(frame[axis], value);
      if (value < 0.996) frame[axis + 2] = Math.max(frame[axis + 2], value);
    }
  }
  const within = rooms.filter((boxes) => !boxes.some((box) => box.some((line, wall) => Math.abs(line - frame[wall]) < 0.02)));
  if (within.length > 1) rooms = within;
  // A narrow strip without any sign is the edge of the roof.
  rooms = rooms.filter((boxes) => {
    const [left, top, right, bottom] = [0, 1, 2, 3].map((wall) => (wall < 2 ? Math.min : Math.max)(...boxes.map((box) => box[wall])));
    const ratio = (right - left) * width / ((bottom - top) * height);
    return (ratio < 4 && ratio > 0.25) || signs.some(({ at: [x, y] }) => boxes.some((box) => x > box[0] && x < box[2] && y > box[1] && y < box[3]));
  });
  return tools.joined(tools.joined(rooms));
}

/** Only the signs in the house and close to it, not the ones in lists and remarks. */
export function signsNear(signs, rooms) {
  if (rooms.length < 2) return signs;
  const box = [0, 1, 2, 3].map((wall) => (wall < 2 ? Math.min : Math.max)(...rooms.flat().map((one) => one[wall])));
  const [across, down] = [(box[2] - box[0]) * 0.14, (box[3] - box[1]) * 0.16];
  return signs.filter(({ at: [x, y] }) => x > box[0] - across && x < box[2] + across && y > box[1] - down && y < box[3] + down);
}

if (typeof WorkerGlobalScope !== "undefined" && globalThis instanceof WorkerGlobalScope) {
  globalThis.onmessage = ({ data: pixels }) => {
    const signs = findSigns(pixels);
    globalThis.postMessage({ signs, lines: signs.length ? wallLines(pixels) : null });
  };
}
