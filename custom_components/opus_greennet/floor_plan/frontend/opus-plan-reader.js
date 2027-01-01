/**
 * Reads the picture of a floor plan for the floor plan page: its rooms, windows and
 * doors, and the areas of a garden. Also what a room is as a shape, for both.
 *
 * Works on the pixels in the browser only; nothing leaves the page. What it finds is
 * a suggestion that the user confirms or changes. The rooms and openings are looked
 * for in a worker, so that the page can be used meanwhile.
 */

// The smallest side of a room, and how far from a line something is still in a wall.
const ROOM_SIDE = 0.03;
const WALL = 0.03;
const boxArea = (box) => (box[2] - box[0]) * (box[3] - box[1]);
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
  const { box, corners } = room;
  if (x < box[0] || x > box[2] || y < box[1] || y > box[3]) return false;
  if (!corners) return true;
  // Asked many thousand times for one drawing, so without a list of the walls.
  let within = false;
  for (let index = 0; index < corners.length; index += 1) {
    const [a, b] = [corners[index], corners[(index + 1) % corners.length]];
    if ((a[1] > y) !== (b[1] > y) && x < a[0] + (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1])) within = !within;
  }
  return within;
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


// -- finding walls, rooms and openings ---------------------------------------------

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

/**
 * From how many names on a plan they count, and what one name in a place, none and every further one count. Not every
 * name is read, so a place without one loses little.
 */
const LEAST_NAMES = 3;
const NAME_COUNTS = [2.5, 0.5, 0.5];
/** What speaks for a place being a room, and what against it; found by trying many plans and rounded. */
const ROOM_SIGNS = { size: 0.35, small: 2, tiny: 2, walls: 7, again: 3.5, long: -0.8, full: 1.8, shut: 0.4, cut: -0.8, crossed: -3, inner: 2.3, enclosed: 7, across: -0.8, door: 0.7, window: 0.4 };
/** From how much on it is offered as one; below SURE somebody is asked. */
const ROOM_OFFERED = 0.3;
/** From how much on something found in a picture is drawn without a question. */
const SURE = 0.5;

/** How thick what is dark is at each place, up to this many steps. */
function thickness(spots, width, height, most) {
  const result = new Float32Array(width * height);
  for (let reach = 0; reach < most; reach += 1) {
    const left = reach ? withoutThin(spots, width, height, reach) : spots;
    let any = false;
    for (let at = 0; at < result.length; at += 1) if (left[at]) { result[at] = reach + 1; any = true; }
    if (!any) break;
  }
  return result;
}

/** The largest value around each place. */
function largestAround(values, width, height, reach) {
  let result = values;
  for (const [step, length] of [[1, width], [width, height]]) {
    const next = new Float32Array(values.length);
    for (let at = 0; at < next.length; at += 1) {
      const place = step === 1 ? at % width : Math.floor(at / width);
      let most = 0;
      for (let off = Math.max(-reach, -place); off <= reach && place + off < length; off += 1) most = Math.max(most, result[at + off * step]);
      next[at] = most;
    }
    result = next;
  }
  return result;
}

/** Cut the picture into places around the points farthest from any wall; each meets the next in a door or on a wall. */
function placesBetween(walls, width, height) {
  const smooth = (values) => shares(sumsOf(values, width, height), width, height, 2);
  const free = smooth(smooth(distances(walls, width, height)));
  const top = largestAround(free, width, height, 7);
  const peaks = new Uint8Array(free.length);
  // Smoothing leaves tiny differences on a flat place.
  for (let at = 0; at < peaks.length; at += 1) if (free[at] > 4 && free[at] > top[at] - 1e-4) peaks[at] = 1;
  const places = new Int32Array(free.length);
  const levels = [];
  const wait = (at, level) => { (levels[level] ??= []).push(at); };
  let count = 0;
  for (const { part } of connected(peaks, width, height, true)) {
    count += 1;
    for (const at of part) { places[at] = count; wait(at, Math.floor(free[at] * 8)); }
  }
  for (let level = levels.length - 1; level >= 0; level -= 1) {
    // What is reached from here may be on the same level and is added at the end.
    for (let next = 0; next < (levels[level]?.length ?? 0); next += 1) {
      const at = levels[level][next];
      const x = at % width;
      for (const to of [x ? at - 1 : -1, x < width - 1 ? at + 1 : -1, at - width, at + width]) {
        if (to < 0 || to >= places.length || places[to]) continue;
        places[to] = places[at];
        wait(to, Math.max(0, Math.min(level, Math.floor(free[to] * 8))));
      }
    }
    levels[level] = undefined;
  }
  return { places, count };
}

/**
 * Let the places of a plan grow together, those with the weakest wall between them first. Every step may be a room:
 * a cupboard becomes part of its room before that room becomes one with the next through the door.
 */
function grownTogether(walls, strength, width, height) {
  const { places, count } = placesBetween(walls, width, height);
  const parts = Array.from({ length: count }, () => ({ area: 0, box: [width, height, 0, 0], edge: 0, crossed: 0, joined: [0, 0], from: [], beside: new Map() }));
  for (let at = 0; at < places.length; at += 1) {
    const part = parts[places[at] - 1];
    const x = at % width;
    const y = (at - x) / width;
    part.area += 1;
    part.box = [Math.min(part.box[0], x), Math.min(part.box[1], y), Math.max(part.box[2], x + 1), Math.max(part.box[3], y + 1)];
    part.edge += (x === 0) + (y === 0) + (x === width - 1) + (y === height - 1);
    for (const to of [x < width - 1 ? at + 1 : at, y < height - 1 ? at + width : at]) {
      if (places[to] === places[at]) continue;
      const wall = Math.max(strength[at], strength[to]);
      const [one, other] = [places[at] - 1, places[to] - 1];
      const line = part.beside.get(other) ?? [0, 0];
      line[0] += 1;
      line[1] += wall;
      part.beside.set(other, line);
      parts[other].beside.set(one, line);
    }
  }
  const [open, whole] = [new Set(parts.keys()), width * height];
  const finish = (part) => {
    const lines = [...part.beside.values()];
    const [round, wall] = lines.reduce((sum, line) => [sum[0] + line[0], sum[1] + line[1]], [part.edge, 0]);
    // The weakest of its sides, but for one that is only a corner.
    Object.assign(part, { round, wall: wall / Math.max(1, round), shut: Math.min(1, ...lines.filter((line) => line[0] > 0.08 * (round - part.edge)).map((line) => line[1] / line[0])) });
    part.beside = null;
  };
  while (open.size > 1) {
    let best = [0.95, -1, -1];
    for (const one of open) {
      for (const [other, line] of parts[one].beside) {
        // What is small goes first, so that furniture is gone before rooms meet.
        const weak = other > one ? line[1] / line[0] * Math.min(1, Math.min(parts[one].area, parts[other].area) / whole / 0.02) ** 0.3 : 1;
        if (weak < best[0]) best = [weak, one, other];
      }
    }
    const [weak, ...pair] = best;
    if (pair[0] < 0) break;
    const [one, other] = pair.map((at) => parts[at]);
    const line = one.beside.get(pair[1]);
    const beside = new Map();
    for (const part of [one, other]) {
      for (const [next, { 0: long, 1: wall }] of part.beside) {
        if (pair.includes(next)) continue;
        const sum = beside.get(next) ?? [0, 0];
        beside.set(next, [sum[0] + long, sum[1] + wall]);
      }
    }
    const next = parts.length;
    for (const [at, sum] of beside) {
      for (const old of pair) parts[at].beside.delete(old);
      parts[at].beside.set(next, sum);
    }
    parts.push({
      area: one.area + other.area, edge: one.edge + other.edge, from: pair, beside,
      box: one.box.map((side, at) => (at < 2 ? Math.min(side, other.box[at]) : Math.max(side, other.box[at]))),
      crossed: Math.max(weak, one.crossed, other.crossed), joined: line.map((sum, at) => sum + one.joined[at] + other.joined[at]),
    });
    for (const at of pair) { open.delete(at); finish(parts[at]); }
    open.add(next);
  }
  for (const at of open) finish(parts[at]);
  return { places, count, parts };
}

/**
 * The rooms of a plan, chosen from all steps in which its places grow together; `known` are those that closed walls
 * show, which is right most of the time on a clean plan and hardly ever on a scanned one. Each room comes with how sure
 * it is, and one that is not with what may be there instead: `options` are lists of rooms.
 */
function grownRooms(pixels, openings, known, names = []) {
  const { width, height } = pixels;
  const long = Math.max(width, height);
  // Once by every line that is drawn, and once by what stays dark from further away, such as a hatched wall.
  const looks = [[0, 0.88, 1, (thick) => Math.min(thick / 3, 1)], [2, 0.9, 2, (thick) => Math.min(1, Math.max(0, thick - 1) / 4)]].map(([blur, limit, least, heavy]) => {
    const thick = thickness(darkSpots(pixels, blur, 60, limit), width, height, 7);
    const walls = longParts(thick.map((value) => (value >= least ? 1 : 0)), width, height, long * 0.05);
    const near = largestAround(walls, width, height, 2);
    return { walls, strength: largestAround(thick.map(heavy), width, height, 2).map((value, at) => value * near[at]) };
  });
  const grown = looks.map(({ walls, strength }) => grownTogether(walls, strength, width, height));
  if (grown.some(({ count }) => count < 2)) return known.map((boxes) => ({ boxes, sure: SURE, options: [] }));
  // How much of each place of the one look is in each place of the other.
  const shared = Array.from({ length: grown[0].count }, () => new Float64Array(grown[1].parts.length));
  for (let at = 0; at < width * height; at += 1) shared[grown[0].places[at] - 1][grown[1].places[at] - 1] += 1;
  for (const row of shared) for (let at = grown[1].count; at < row.length; at += 1) row[at] = row[grown[1].parts[at].from[0]] + row[grown[1].parts[at].from[1]];
  for (const { from: [one, other] } of grown[0].parts.slice(grown[0].count)) shared.push(shared[one].map((sum, at) => sum + shared[other][at]));
  const lines = known.map((boxes) => boxes.map((box) => box.map((line, wall) => Math.round(line * (wall % 2 ? height : width)))));
  const found = grown.flatMap(({ places, parts, count }, look) => {
    // How much of each part lies in each of the rooms that are known.
    const within = lines.map((boxes) => {
      const sums = new Float64Array(parts.length);
      for (const [left, top, right, bottom] of boxes) for (let y = top; y < bottom; y += 1) for (let x = left; x < right; x += 1) sums[places[y * width + x] - 1] += 1;
      const area = sums.reduce((sum, value) => sum + value, 0);
      for (let at = count; at < parts.length; at += 1) sums[at] = sums[parts[at].from[0]] + sums[parts[at].from[1]];
      return { sums, area };
    });
    const large = parts.filter(({ area, edge, round }) => area > 0.02 * width * height && edge < 0.05 * round).map(({ wall }) => wall).sort((one, other) => one - other);
    const usual = Math.max(0.05, large.length > 3 ? large[Math.floor(0.8 * (large.length - 1))] : 0.5);
    // Which places a part has grown from, to find its own later.
    const own = parts.map(({ from }, at) => (at < count ? new Set([at]) : null));
    for (let at = count; at < parts.length; at += 1) own[at] = new Set(parts[at].from.flatMap((one) => [...own[one]]));
    return parts.map((part, at) => {
      const [across, down] = [part.box[2] - part.box[0], part.box[3] - part.box[1]];
      const [narrow, wide] = [Math.min(across, down), Math.max(across, down)];
      const other = grown[1 - look].parts;
      const again = other.reduce((most, { area }, to) => { const both = look ? shared[to][at] : shared[at][to]; return Math.max(most, both / (part.area + area - both)); }, 0);
      const less = (value) => Math.min(0, value);
      const alike = within.map(({ sums, area }) => [sums[at] / (part.area + area - sums[at]), sums[at] / part.area]);
      const signs = {
        size: Math.max(-7, Math.log(part.area / (width * height))), small: less(Math.log(narrow / long / 0.11)), tiny: less(Math.log(narrow / long / 0.08)),
        walls: less(part.wall / usual - 1), again: less(again - 0.8), long: Math.log(wide / narrow), full: part.area / (across * down), shut: part.shut,
        cut: part.edge > 0.01 * part.round ? 1 : 0, crossed: part.crossed, inner: part.joined[1] / Math.max(1, part.joined[0]),
        enclosed: Math.max(0, ...alike.map(([same]) => same - 0.6)), across: Math.max(0, ...alike.filter(([same]) => same <= 0.6).map(([, inside]) => inside)),
      };
      const sum = Object.entries(signs).reduce((all, [sign, value]) => all + ROOM_SIGNS[sign] * value, -0.4);
      return { look, at, own: own[at], area: part.area, sum };
    });
  }).filter(({ area, sum }) => area > 0.0003 * width * height && sum > -3);
  // A door or a window in its wall speaks for a room.
  for (const room of found) {
    const { places } = grown[room.look];
    for (const kind of ["door", "window"]) {
      const beside = openings.some((one) => {
        if (one.kind !== kind) return false;
        const [x, y] = [(one.from[0] + one.to[0]) / 2 * width, (one.from[1] + one.to[1]) / 2 * height].map(Math.round);
        let [inside, all] = [0, 0];
        for (let down = -18; down <= 18; down += 4) {
          for (let across = -18; across <= 18; across += 4) {
            if (x + across < 0 || y + down < 0 || x + across >= width || y + down >= height) continue;
            all += 1;
            inside += room.own.has(places[(y + down) * width + x + across] - 1);
          }
        }
        return inside > 0.1 * all && inside < 0.9 * all;
      });
      if (beside) room.sum += ROOM_SIGNS[kind];
    }
    // A room has a name written in it; where a plan has names, a place without one is rarely a room.
    if (names.length >= LEAST_NAMES) {
      const own = names.filter(([x, y]) => room.own.has(places[y * width + x] - 1)).length;
      room.sum += own ? NAME_COUNTS[0] - NAME_COUNTS[2] * (own - 1) : -NAME_COUNTS[1];
    }
    room.sure = 1 / (1 + Math.exp(-room.sum));
  }
  const both = (one, other) => {
    if (one.look !== other.look) return one.look ? shared[other.at][one.at] : shared[one.at][other.at];
    return [...one.own].some((place) => other.own.has(place)) ? Math.min(one.area, other.area) : 0;
  };
  const chosen = mostWorth(found, both, ROOM_OFFERED);
  const boxesFor = ({ look, own }) => {
    const { places } = grown[look];
    const part = [];
    for (let at = 0; at < places.length; at += 1) if (own.has(places[at] - 1)) part.push(at);
    return partsOf(part, width, height);
  };
  const over = (one, other, share) => both(one, other) > share * Math.min(one.area, other.area);
  const same = (one, other) => { const common = both(one, other); return common > 0.75 * (one.area + other.area - common); };
  return chosen.map((room) => {
    const options = [];
    if (room.sure < SURE) {
      // What else may be there without being in the way of the other rooms.
      let left = found.filter((other) => over(other, room, 0.5) && !same(other, room) && !chosen.some((one) => one !== room && over(one, other, 0.2)));
      while (left.length && options.length < 2) {
        const option = mostWorth(left, both, 0.1);
        if (!option.length) break;
        options.push(option.map((one) => boxesFor(one)).filter((boxes) => boxes.length));
        left = left.filter((other) => !option.some((one) => same(one, other)));
      }
    }
    return { boxes: boxesFor(room), sure: room.sure, options: options.filter((option) => option.length) };
  }).filter(({ boxes }) => boxes.length);
}

/** Of rooms that lie over each other those that are worth most together. */
function mostWorth(rooms, both, least) {
  const sorted = rooms.filter(({ sure }) => sure > least).sort((one, other) => other.sure - one.sure);
  const clashes = new Map(sorted.map((one) => [one, sorted.filter((other) => other !== one && both(one, other) > 0.2 * Math.min(one.area, other.area))]));
  const taken = new Set();
  const fill = () => { for (const room of sorted) if (!taken.has(room) && !clashes.get(room).some((other) => taken.has(other))) taken.add(room); };
  fill();
  // One that is worth more than all in its way takes their place, as long as there is any.
  for (let turn = 0; turn < 200; turn += 1) {
    const gain = (room) => (taken.has(room) ? 0 : room.sure - least - clashes.get(room).reduce((sum, other) => sum + (taken.has(other) ? other.sure - least : 0), 0));
    const best = sorted.reduce((one, other) => (gain(other) > gain(one) ? other : one), sorted[0]);
    if (!best || gain(best) < 1e-6) break;
    for (const other of clashes.get(best)) taken.delete(other);
    taken.add(best);
    fill();
  }
  return [...taken];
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

/** From how much on an opening is taken for one. */
const OPENING_SURE = 0.35;
/** From how likely on, on average, clearly drawn openings make a plan a clean one, and how much a clear window or door counts there. */
const CLEAN_PLAN = 0.4;
const CLEAR_COUNTS = [1.5, 1];
/** Openings in one line of a wall: how far their lines are apart at most, how sure the one window is, how likely the other at least, and how sure that makes it: enough to ask, on foreign plans it was right once in six. */
const TWIN = [0.015, 0.7, 0.12, 0.4];
/** A likelihood after one more sign for it. */
const surer = (sure, sign) => 1 / (1 + (1 - sure) / sure * Math.exp(-sign));

/**
 * How likely an opening is a window and how likely it is a door, by how it is drawn, what the wall beside it is like and
 * how far off (`away`) the next wall of a room is. The numbers are found by trying many plans and rounded; all lengths
 * are parts of the longer side of the plan.
 */
function openingSigns({ wide, arc, lines, drawn, double, beam, away, both, run, thick }) {
  const over = (value, from) => Math.max(0, value - from);
  const wider = (than) => Math.max(0, Math.log(wide / than));
  const far = [Math.min(0.03, away), over(Math.min(0.1, away), 0.01)];
  const window = -4.5 + 0.62 * wider(0.045) - 0.95 * wider(0.09) - 21 * over(arc, 0.9) + 2.8 * over(lines, 0.5) + (drawn > 2 ? 1 : 0)
    + 3.1 * over(double, 0.8) - 78 * Math.min(0.03, beam) - 24 * far[0] - 23 * far[1] - (both ? 0.56 : 0)
    - 34 * Math.min(0.02, run[0]) + 24 * Math.min(0.08, run[0]) + 11 * Math.min(0.08, run[1]) + 1.4 * thick[0] / Math.max(0.002, thick[1]);
  const door = 1.1 + 0.77 * Math.log(wide) + 1.2 * wider(0.03) - wider(0.045) - 2.1 * wider(0.06) + 1.5 * wider(0.13)
    + 1.8 * over(arc, 0.6) + 21 * over(arc, 0.9) - over(lines, 0.5) - (drawn > 2 ? 0.82 : 0)
    - 130 * Math.min(0.03, beam) - 54 * far[0] - 25 * far[1] - 33 * Math.min(0.02, run[1]) + 14 * Math.min(0.08, run[1]);
  return [window, door].map((sum) => 1 / (1 + Math.exp(-sum)));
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
  const edges = rooms.flatMap((room) => wallsOf(cornersOf(room))).map((wall) => wall.map((corner) => corner.map((part, axis) => part * size[axis])));
  const away = (point) => Math.min(...edges.map(([[a, b], [c, d]]) => {
    const [x, y] = [c - a, d - b];
    const step = Math.max(0, Math.min(1, ((point[0] - a) * x + (point[1] - b) * y) / Math.max(1e-9, x * x + y * y)));
    return Math.hypot(point[0] - a - step * x, point[1] - b - step * y);
  }));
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
    const point = (along) => (axis ? [share, along / height] : [along / width, share]);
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
    const drawing = [
      window ? lines + 0.3 * Math.min(1, run[0] / (0.03 * side)) - (one > 0.93 ? 0.5 : 0) : 0,
      door ? Math.max(one, outer ? 0 : two) + held : 0,
    ];
    const kind = drawing[1] > drawing[0] ? "door" : "window";
    const place = { from: point(begin), to: point(end), gap: [axis, begin, end, first, last] };
    if (!rooms.length) {
      if (window || door) found.push({ kind, sure: Math.max(...drawing), ...place });
      return;
    }
    const signs = openingSigns({
      wide: wide / side, arc: one, lines, drawn, double: double / (wide - 4), beam: thickest / side, away: away(axis ? [line, middle] : [middle, line]) / side,
      both: [-1, 1].every((way) => indoors(axis, middle, line + way * 0.03 * side)), run: run.map((value) => value / side), thick: thick.map((value) => value / side),
    });
    found.push({ signs, clear: window || door ? kind : null, ...place });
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
  if (rooms.length) {
    // Where nearly all that is drawn just as it should be is also likely, the plan is a clean one and such a drawing counts more.
    const clear = found.filter((one) => one.clear).map(({ clear: kind, signs }) => signs[kind === "door" ? 1 : 0]);
    const clean = clear.reduce((sum, sure) => sum + sure, 0) > CLEAN_PLAN * clear.length;
    for (const one of found) {
      const [window, door] = one.signs.map((sure, at) => (clean && one.clear === ["window", "door"][at] ? surer(sure, CLEAR_COUNTS[at]) : sure));
      one.kind = door > window ? "door" : "window";
      one.sure = Math.max(window, door);
    }
    // In one wall the windows are drawn alike: in a room without a window, what looks like a sure one, as wide and in the same line, is asked about.
    const behind = ({ gap: [axis, begin, end, first, last] }) => rooms.filter((room) => [first - reach, last + reach]
      .some((across) => inside(room, axis ? [across / width, (begin + end) / 2 / height] : [(begin + end) / 2 / width, across / height])));
    const lit = new Set(found.filter((one) => one.kind === "window" && one.sure >= SURE).flatMap(behind));
    const inLine = (one, other) => one.gap[0] === other.gap[0] && Math.abs(one.gap[3] + one.gap[4] - other.gap[3] - other.gap[4]) < 2 * TWIN[0] * side;
    const twins = found.filter((one) => one.kind === "window" && one.sure < SURE && one.signs[0] > TWIN[2] && behind(one).length === 1 && !lit.has(behind(one)[0]) && found.some((other) => other.kind === "window" && other.sure >= TWIN[1] && inLine(one, other)
      && Math.abs(one.gap[2] - one.gap[1] - other.gap[2] + other.gap[1]) < 0.2 * (other.gap[2] - other.gap[1])));
    for (const one of twins) one.sure = Math.max(one.sure, TWIN[3]);
  }
  // Both rooms beside a wall tell of the same door.
  const same = (one, other) => { const [p, q] = [one, other].map(({ from, to }) => [(from[0] + to[0]) / 2 * width, (from[1] + to[1]) / 2 * height]); return Math.hypot(p[0] - q[0], p[1] - q[1]) < 0.03 * side; };
  // Two doors in one wall have a piece of wall between them; without one the second is the arc of the first.
  const touching = (one, other) => one.kind === "door" && other.kind === "door" && one.gap && other.gap && one.gap[0] === other.gap[0]
    && Math.abs(one.gap[3] + one.gap[4] - other.gap[3] - other.gap[4]) < 2 * TWIN[0] * side && Math.max(one.gap[1], other.gap[1]) - Math.min(one.gap[2], other.gap[2]) < TWIN[0] * side;
  return found.filter(({ sure }) => !rooms.length || sure > OPENING_SURE).sort((one, other) => other.sure - one.sure)
    .filter((one, at, all) => !all.slice(0, at).some((other) => same(one, other) || (rooms.length && touching(one, other))));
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

/**
 * Half of the widest wall, the largest cell of a hatch, the shortest wall and the longest sill, as shares of the longer side;
 * the least area of all, and how much of it may be solid already; how much more the rooms have to cover then, and how much
 * of what is filled may lie within the rooms.
 */
const OUTLINED = { half: 0.021, cell: 0.05, long: 0.06, sill: 0.13, least: 0.03, solid: 0.5, more: 1.02, within: 0.13 };

/**
 * The same picture with its walls filled, where they are only outlines or hatched; null if it has no such walls.
 * Between the two lines of such a wall lies a narrow strip of paper, and between the strokes of a hatched one a row
 * of small cells. Glass is drawn as strips side by side, so a strip with one right beside it stays empty.
 */
function outlinedWalls({ data, width, height }) {
  const long = Math.max(width, height);
  const dark = darkSpots({ data, width, height }, 0, 100, 0.9);
  const depth = distances(dark, width, height);
  const paper = dark.map((spot) => 1 - spot);
  const owner = new Int32Array(width * height);
  const pieces = [null];
  for (const one of connected(paper, width, height, false)) {
    const { part, left, right, top, bottom } = one;
    if (!left || !top || right === width - 1 || bottom === height - 1) continue;
    let half = 0;
    for (const at of part) if (depth[at] > half) half = depth[at];
    if (half < 1 || half > OUTLINED.half * long) continue;
    const strip = part.length > 3 * (2 * half) ** 2 && Math.max(right - left, bottom - top) > 0.03 * long;
    const cell = Math.max(right - left, bottom - top) < OUTLINED.cell * long;
    if (!strip && !cell) continue;
    for (const at of part) owner[at] = pieces.length;
    pieces.push({ part, half, strip, across: right - left + 1, down: bottom - top + 1, beside: 0, rim: 0, next: [new Set(), new Set(), new Set(), new Set()] });
  }
  // How much of the rim of each piece has another one on the other side of a line, straight across.
  const line = Math.max(3, Math.round(0.005 * long));
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      const mine = owner[y * width + x];
      if (!mine) continue;
      for (const [side, [over, down]] of [[1, 0], [-1, 0], [0, 1], [0, -1]].entries()) {
        const next = (step) => { const [u, v] = [x + over * step, y + down * step]; return u < 0 || v < 0 || u >= width || v >= height ? -1 : v * width + u; };
        if (next(1) < 0 || !dark[next(1)]) continue;
        pieces[mine].rim += 1;
        let step = 1;
        while (step <= line && next(step) >= 0 && dark[next(step)]) step += 1;
        const other = next(step) >= 0 && step <= line ? owner[next(step)] : 0;
        if (other && other !== mine) { pieces[mine].beside += 1; pieces[mine].next[side].add(other); }
      }
    }
  }
  const filled = new Uint8Array(width * height);
  for (const piece of pieces.slice(1)) {
    const lying = Math.max(piece.across, piece.down) / Math.min(piece.across, piece.down);
    piece.hollow = piece.strip && piece.half >= 1.5 && piece.beside < 0.3 * piece.rim;
    // The strokes of a hatch run at an angle: its cells are about as wide as high and do not fill their box, as tiles do.
    piece.hatch = !piece.hollow && lying < 3 && piece.part.length < 0.8 * piece.across * piece.down && piece.beside > 0.3 * piece.rim;
  }
  const wall = (at) => pieces[at].hollow || pieces[at].hatch;
  for (const piece of pieces.slice(1)) {
    // A door can have a line on both sides of the wall: a short strip that wall goes on from at both ends.
    const ends = piece.across > piece.down ? [0, 1] : [2, 3];
    const sill = piece.hollow && Math.max(piece.across, piece.down) < OUTLINED.sill * long && piece.part.length > 0.8 * piece.across * piece.down
      && ends.every((side) => [...piece.next[side]].some(wall));
    if (!sill && (piece.hollow || piece.hatch)) for (const at of piece.part) filled[at] = 1;
  }
  // With the lines between them, but not beyond.
  const near = shares(sumsOf(filled, width, height), width, height, line >> 1);
  const walls = new Uint8Array(width * height);
  for (let at = 0; at < walls.length; at += 1) if (filled[at] || (dark[at] && near[at] > 0)) walls[at] = 1;
  // Tiles and stairs make a wide area, a wall never.
  const wide = withoutThin(walls, width, height, Math.round(OUTLINED.half * long * 1.25));
  let much = 0;
  const kept = new Uint8Array(width * height);
  for (const { part, left, right, top, bottom } of connected(walls.map((spot, at) => (wide[at] ? 0 : spot)), width, height, true)) {
    if (Math.max(right - left, bottom - top) < OUTLINED.long * long) continue;
    for (const at of part) kept[at] = 1;
    much += part.length;
  }
  const solid = withoutThin(dark, width, height, Math.max(2, Math.round(0.003 * long))).reduce((sum, spot, at) => sum + (spot && !kept[at] ? 1 : 0), 0);
  if (much < OUTLINED.least * long * long || solid > OUTLINED.solid * much) return null;
  const drawn = new Uint8ClampedArray(data);
  kept.forEach((spot, at) => { if (spot) drawn.fill(0, at * 4, at * 4 + 3); });
  return { data: drawn, width, height, kept, much };
}

/** The rooms of a plan, whose walls may be only outlines; what is filled then has to show more rooms than the plan as it is. */
function roomsOnPlan(plan) {
  const rooms = roomsIn(plan);
  if (plan.drawn.length) return rooms;
  const [pixels, closer] = [outlinedWalls(plan.pixels), outlinedWalls(plan.closer)];
  if (!pixels || !closer) return rooms;
  const filled = roomsIn({ ...plan, pixels, closer });
  const cover = (all) => coveredBy(all.map(({ boxes }) => boxes)) / 40000 / ((plan.part[2] - plan.part[0]) * (plan.part[3] - plan.part[1]));
  return cover(filled) > OUTLINED.more * cover(rooms) ? filled : rooms;
}

/** Windows and doors, with the walls filled where they are only outlines. What fills up the rooms is furniture, not walls. */
function openingsOnPlan(pixels, rooms) {
  const filled = outlinedWalls(pixels);
  if (!filled) return findOpenings(pixels, rooms);
  let within = 0;
  const { width, height } = pixels;
  // Not the rim of a room, that reaches into the wall.
  const rim = OUTLINED.half * Math.max(width, height);
  const deep = (room, x, y) => [[-rim, 0], [rim, 0], [0, -rim], [0, rim]].every(([over, down]) => inside(room, [(x + over) / width, (y + down) / height]));
  filled.kept.forEach((spot, at) => { if (spot && rooms.some((room) => deep(room, at % width + 0.5, Math.floor(at / width) + 0.5))) within += 1; });
  return findOpenings(within > OUTLINED.within * filled.much ? pixels : filled, rooms);
}

/**
 * All rooms of a plan as `{ boxes, sure, options }`, from its pixels in two sizes; `drawn` are the rooms that the
 * lines of an electrical plan show.
 */
function roomsIn({ pixels, closer, part, drawn, names = [] }) {
  const [left, top, right, bottom] = part;
  const size = [right - left, bottom - top];
  const openings = findOpenings(pixels, [], true);
  let rooms = findRooms(pixels, openings);
  // Walls in a colour of their own tell better what is wall and what is furniture.
  for (const [wallsOnly, few] of [[filledWalls, 1], [whiteWalls, 2]]) {
    const walls = wallsOnly(pixels);
    if (!walls) continue;
    const found = findRooms(walls, [...openings, ...findOpenings(walls, [], true)], few === 1 ? pixels : null);
    if (found.length > few && coveredBy(found) > 0.92 * coveredBy(rooms)) { rooms = found; break; }
  }
  const onSheet = (all) => all.map((boxes) => boxes.map((box) => box.map((line, wall) => share(part[wall % 2] + line * size[wall % 2]))));
  // The names are places on the whole sheet, the rooms are looked for on the plan alone.
  const written = names.map(([x, y]) => [Math.floor((x - left) / size[0] * closer.width), Math.floor((y - top) / size[1] * closer.height)])
    .filter(([x, y]) => x >= 0 && y >= 0 && x < closer.width && y < closer.height);
  const grown = grownRooms(closer, openings, rooms, written);
  const lined = withoutHoles(joined(joined(grown.map(({ boxes }) => boxes))), rooms);
  const seen = onSheet(lined);
  if (coveredBy(drawn) > coveredBy(seen) * 1.3) return drawn.map((boxes) => ({ boxes, sure: 1, options: [] }));
  // The walls of what is only offered keep to those of the rooms.
  return grown.map(({ sure, options }, at) => ({ sure, boxes: seen[at], options: options.map((option) => onSheet(joined(joined([...lined, ...option])).slice(lined.length))) }));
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

/** How wide, as a part of the plan, a place between rooms is that goes to one of them: more than a wall, less than a room. */
const HOLE = [0.03, 0.065];
/** How much of a room that closed walls show one room has at least, and how much of it is empty at most, for the rest to go to it. */
const CUT_OFF = [0.6, 0.35];

/**
 * Rooms without the holes between them. A kitchen unit or a cupboard that is drawn densely is left out of its room;
 * what the rooms enclose and is too narrow for a room of its own goes to the room it lies along most.
 */
function withoutHoles(rooms, known = []) {
  const side = 240;
  const cells = new Int16Array(side * side);
  rooms.forEach((boxes, room) => {
    for (const [left, top, right, bottom] of boxes) {
      for (let y = Math.max(0, Math.round(top * side)); y < Math.min(side, Math.round(bottom * side)); y += 1) cells.fill(room + 1, y * side + Math.max(0, Math.round(left * side)), y * side + Math.min(side, Math.round(right * side)));
    }
  });
  const seen = new Uint8Array(side * side);
  const result = rooms.map((boxes) => [...boxes]);
  const lines = [0, 1].map((axis) => rooms.flat().flatMap((box) => [box[axis], box[axis + 2]]));
  // Outside is what is reached from the edge without squeezing through: a strip between two rooms that ends at the
  // outer wall is a hole as well.
  const reach = Math.ceil(HOLE[1] * side / 2);
  const empty = squares(cells.map((room) => (room ? 0 : 1)), side, side);
  const roomy = mask(side, side, (x, y) => { const [sum, count] = empty(x, y, reach); return sum === count; });
  const far = new Uint8Array(side * side);
  const next = (at) => { const x = at % side; return [x > 0 ? at - 1 : -1, x < side - 1 ? at + 1 : -1, at - side, at + side].filter((to) => to >= 0 && to < side * side); };
  const way = [];
  for (let at = 0; at < roomy.length; at += 1) {
    const x = at % side;
    if (roomy[at] && (x === 0 || x === side - 1 || at < side || at >= side * (side - 1))) { far[at] = 1; way.push(at); }
  }
  for (let step = 0; step < way.length; step += 1) for (const to of next(way[step])) if (roomy[to] && !far[to]) { far[to] = 1; way.push(to); }
  const reached = squares(far, side, side);
  const outside = mask(side, side, (x, y) => reached(x, y, reach)[0] > 0);
  for (let start = 0; start < cells.length; start += 1) {
    if (cells[start] || seen[start] || outside[start]) continue;
    const hole = [start];
    seen[start] = 1;
    for (let step = 0; step < hole.length; step += 1) {
      for (const to of next(hole[step])) if (!cells[to] && !seen[to] && !outside[to]) { seen[to] = 1; hole.push(to); }
    }
    // A hole around a corner is two strips. Anything wider than a strip is a room that was not found.
    const left = new Uint8Array(side * side);
    for (const at of hole) left[at] = 1;
    const strips = [];
    for (let turn = 0; turn < 4; turn += 1) {
      const [, strip] = largestBox(left, side, side);
      if (!strip) break;
      const narrow = Math.min(strip[2] - strip[0], strip[3] - strip[1]) / side;
      if (narrow > HOLE[1]) { strips.length = 0; break; }
      if (narrow <= HOLE[0]) break;
      for (let y = strip[1]; y < strip[3]; y += 1) left.fill(0, y * side + strip[0], y * side + strip[2]);
      strips.push(strip);
    }
    for (const strip of strips) {
      const beside = new Map();
      const count = (x, y) => { const room = x >= 0 && y >= 0 && x < side && y < side ? cells[y * side + x] : 0; if (room) beside.set(room - 1, (beside.get(room - 1) || 0) + 1); };
      for (let x = strip[0]; x < strip[2]; x += 1) { count(x, strip[1] - 1); count(x, strip[3]); }
      for (let y = strip[1]; y < strip[3]; y += 1) { count(strip[0] - 1, y); count(strip[2], y); }
      if (!beside.size) continue;
      // Rooms lie along both of its long sides, or it is a shaft or a cupboard at an outer wall.
      const lying = strip[2] - strip[0] > strip[3] - strip[1];
      const taken = (x, y) => (x >= 0 && y >= 0 && x < side && y < side && cells[y * side + x] ? 1 : 0);
      let sides = [0, 0];
      for (let step = strip[lying ? 0 : 1]; step < strip[lying ? 2 : 3]; step += 1) {
        sides = lying ? [sides[0] + taken(step, strip[1] - 1), sides[1] + taken(step, strip[3])] : [sides[0] + taken(strip[0] - 1, step), sides[1] + taken(strip[2], step)];
      }
      if (Math.min(...sides) < 0.7 * (lying ? strip[2] - strip[0] : strip[3] - strip[1])) continue;
      const [most] = [...beside].sort((one, other) => other[1] - one[1])[0];
      // Up to the lines of the rooms around it, which the squares only come close to.
      const nearest = (all, line) => all.reduce((best, one) => (Math.abs(one - line) < Math.abs(best - line) ? one : best), Infinity);
      const box = strip.map((line, wall) => {
        // The lines of its own room first, so that the two become one shape.
        const own = nearest(rooms[most].flatMap((one) => [one[wall % 2], one[wall % 2 + 2]]), line / side);
        return Math.abs(own - line / side) <= 1.5 / side ? own : nearest(lines[wall % 2], line / side);
      });
      // Only where it then lies at its room and on no other, or it would be a room of its own.
      const along = (one, axis) => Math.min(one[axis + 2], box[axis + 2]) - Math.max(one[axis], box[axis]);
      const meets = rooms[most].some((one) => [0, 1].some((axis) => along(one, axis) > 0.01 && Math.abs(along(one, 1 - axis)) < 0.006));
      const covers = rooms.flat().some((one) => along(one, 0) > 0.012 && along(one, 1) > 0.012);
      if (meets && !covers && box[2] - box[0] > 0.01 && box[3] - box[1] > 0.01) result[most].push(box);
    }
  }
  // Closed walls show a room whole where furniture at its wall has cut a corner off: the rest of such a room goes to
  // the one that has most of it.
  const paint = (boxes, value, into) => {
    for (const [left, top, right, bottom] of boxes) {
      for (let y = Math.max(0, Math.round(top * side)); y < Math.min(side, Math.round(bottom * side)); y += 1) into.fill(value, y * side + Math.max(0, Math.round(left * side)), y * side + Math.min(side, Math.round(right * side)));
    }
  };
  const taken = new Int16Array(side * side);
  result.forEach((boxes, room) => paint(boxes, room + 1, taken));
  for (const whole of known) {
    const shown = new Uint8Array(side * side);
    paint(whole, 1, shown);
    const shares = new Map();
    let [all, free] = [0, 0];
    for (let at = 0; at < shown.length; at += 1) {
      if (!shown[at]) continue;
      all += 1;
      if (taken[at]) shares.set(taken[at] - 1, (shares.get(taken[at] - 1) || 0) + 1);
      else free += 1;
    }
    const [most, sum] = [...shares].sort((one, other) => other[1] - one[1])[0] ?? [0, 0];
    if (!all || sum < CUT_OFF[0] * all || free > CUT_OFF[1] * all) continue;
    const left = shown.map((value, at) => (value && !taken[at] ? 1 : 0));
    for (let turn = 0; turn < 3; turn += 1) {
      const [, corner] = largestBox(left, side, side);
      // Less is the wall between the two.
      if (!corner || Math.min(corner[2] - corner[0], corner[3] - corner[1]) <= HOLE[0] * side) break;
      for (let y = corner[1]; y < corner[3]; y += 1) left.fill(0, y * side + corner[0], y * side + corner[2]);
      const nearest = (lines, line) => lines.reduce((best, one) => (Math.abs(one - line) < Math.abs(best - line) ? one : best), Infinity);
      const box = corner.map((line, wall) => {
        const own = nearest(result[most].flatMap((one) => [one[wall % 2], one[wall % 2 + 2]]), line / side);
        return Math.abs(own - line / side) <= 4 / side ? own : line / side;
      });
      result[most].push(box);
      paint([box], most + 1, taken);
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
  const span = most - least;
  const hue = span ? (most === red ? (green - blue) / span + (green < blue ? 6 : 0) : most === green ? (blue - red) / span + 2 : (red - green) / span + 4) * 60 : 0;
  // Anthracite, as on a flat roof or a garage in a drawn plan; a dark pond is rather green.
  if (strong < 0.25 && light < 0.42 && (strong < 0.08 || hue < 50 || hue >= 170)) return "slate";
  if (strong < 0.13) return "grey";
  if (hue >= 170 && hue < 240) return strong > 0.24 ? "water" : "grey";
  if (hue >= 50 && hue < 170) return "green";
  // Pale sand is gravel or paving, bright terracotta and wood are a patio, darker brown is earth.
  if (hue >= 24 && hue < 50) return strong < 0.36 ? (light > 0.45 ? "stone" : null) : light >= 0.7 ? "tile" : light > 0.2 ? "soil" : null;
  if (hue >= 24 && hue < 340) return null;
  return strong <= 0.3 ? "stone" : hue >= 18 && hue < 24 && light >= 0.7 ? "tile" : "roof";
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
  // A picture without colours tells nothing: grey may be a roof, a lawn or water.
  if (grounds.filter((ground) => ground && ground !== "grey" && ground !== "slate").length < 0.03 * count) return [];
  const lawn = lights.sort((a, b) => a - b)[Math.floor(lights.length * 0.65)] || 0;
  const parts = (spots) => [...connected(spots, width, height, false)];
  // Close small gaps, such as joints and shadows, and drop what is thin.
  const tidy = (spots, reach) => {
    const near = squares(spots, width, height);
    const wide = mask(width, height, (x, y) => near(x, y, reach)[0] > 0);
    const full = squares(wide, width, height);
    return withoutThin(mask(width, height, (x, y) => { const [sum, places] = full(x, y, reach); return sum === places; }), width, height, 2);
  };
  // A path that leads onto the patio is of the same stone: what is wide is the patio, the rest the path.
  const widest = Math.round(0.03 * Math.max(width, height));
  const split = (spots) => {
    // Joints, planks and a table on it do not make a patio narrow.
    const whole = tidy(spots, 4);
    const all = squares(whole, width, height);
    const middles = mask(width, height, (x, y) => { const [sum, places] = all(x, y, widest); return sum === places; });
    const near = squares(middles, width, height);
    const wide = mask(width, height, (x, y) => whole[y * width + x] === 1 && near(x, y, widest + 1)[0] > 0);
    return [wide, withoutThin(mask(width, height, (x, y) => spots[y * width + x] === 1 && !wide[y * width + x]), width, height, 2)];
  };
  const found = [];
  for (const ground of ["water", "roof", "slate", "stone", "tile", "grey", "soil"]) {
    // Flowers stand on a bed, so its gaps are wider.
    const spots = tidy(mask(width, height, (x, y) => grounds[y * width + x] === ground), ground === "soil" ? 3 : 2);
    const pieces = ["stone", "tile", "grey"].includes(ground) ? split(spots).flatMap((piece, thin) => parts(piece).map((part) => ({ ...part, thin: thin === 1 }))) : parts(spots);
    for (const part of pieces) {
      const size = part.part.length / count;
      // What is left beside a parasol or between stepping stones is no path.
      if (part.thin && Math.max(part.right - part.left, part.bottom - part.top) < 0.18 * Math.max(width, height)) continue;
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
      // Gravel as wide as a garden path is one, however short the piece between two beds is.
      const narrow = 2 * covered / round < 0.06 * Math.max(width, height) && full <= 0.86;
      const edge = part.left <= 2 || part.top <= 2 || part.right >= width - 3 || part.bottom >= height - 3;
      const boxed = full > 0.86;
      if (boxed) corners = [[part.left, part.top], [part.right + 1, part.top], [part.right + 1, part.bottom + 1], [part.left, part.bottom + 1]];
      // Bare earth has a clear shape only where somebody dug a bed; the rest is shadow and leaves.
      // A drawn bed winds along the fence, but it is earth all over.
      const solid = part.part.length / covered > 0.6 && 2 * covered / round > 0.02 * Math.max(width, height);
      if (ground === "soil" && ((full < 0.75 && !solid) || size > 0.2)) continue;
      // Red flowers are no roof, and a dark car or a shadow is no garage.
      if (ground === "roof" && full < 0.7 && size < 0.03) continue;
      const dark = ground === "slate" && full > 0.8 && size >= 0.006;
      const paved = ground === "grey" || ground === "slate";
      const kind = ground === "soil" ? "bed" : ground === "water" ? (boxed ? "pool" : "pond") : ground === "roof" || dark ? "house" : paved && edge && (wide || !long) ? "drive" : part.thin || (long && !wide) || (ground === "stone" && narrow) ? "path" : "patio";
      // A pool has soft corners, a pond or a winding path no corners at all.
      const bend = kind === "pool" ? 0.15 * Math.min(part.right - part.left, part.bottom - part.top) : boxed || !["pond", "path"].includes(kind) ? 0 : height;
      corners = corners.map(([x, y]) => [x / width, y / height, ...(bend ? [bend / height] : [])]);
      if (possible(corners)) found.push({ kind, corners, size, grey: ground === "grey" || ground === "tile", paved });
    }
  }
  // A grey roof can only be told from paving by its size.
  if (!found.some(({ kind }) => kind === "house")) {
    const roof = found.filter(({ grey, kind, size }) => grey && kind !== "path" && size > 0.07).sort((a, b) => b.size - a.size)[0];
    if (roof) roof.kind = "house";
  }
  found.sort((a, b) => b.size - a.size);
  // Solar panels are no pool, and a parasol is no patio of its own.
  // A path that winds around the house is not on it: most of its corners have to lie on the other.
  const onTop = (one, other) => {
    const under = { box: around(other.corners), corners: other.corners };
    return one.corners.filter((corner) => inside(under, corner)).length > one.corners.length / 2;
  };
  // A brown table on the patio is no bed either.
  const areas = found.filter((one, at) => !found.slice(0, at).some((other) => (other.kind === "house" || other.kind === one.kind
    || (other.kind === "patio" && one.kind === "bed")) && onTop(one, other))).slice(0, 16);
  nameBuildings(areas);
  // What is paved in front of the garage is the driveway.
  const garages = areas.filter(({ kind }) => kind === "garage").map(({ corners }) => around(corners));
  const gap = 0.02;
  for (const area of areas) {
    if (!area.paved || area.kind === "house" || area.kind === "garage" || area.kind === "shed") continue;
    const box = around(area.corners);
    if (garages.some((garage) => Math.min(box[2], garage[2]) - Math.max(box[0], garage[0]) > -gap && Math.min(box[3], garage[3]) - Math.max(box[1], garage[1]) > -gap)) area.kind = "drive";
  }
  // Trees are darker than the lawn. Light leaves in the middle of one belong to it.
  const dark = mask(width, height, (x, y) => grounds[y * width + x] === "green" && colour(x, y)[1] < lawn * 0.83);
  for (const { part, left, right, top, bottom } of parts(mask(width, height, (x, y) => !dark[y * width + x]))) {
    if (part.length < 0.01 * count && left > 0 && top > 0 && right < width - 1 && bottom < height - 1) for (const at of part) dark[at] = 1;
  }
  const trees = circles(withoutThin(dark, width, height, 2), width, height, 0.03 * Math.max(width, height), 12);
  // What grows on a bed belongs to the bed.
  const beds = areas.filter(({ kind }) => kind === "bed" || kind === "house").map(({ corners }) => ({ box: around(corners), corners }));
  for (const [x, y, reach] of trees) {
    if (beds.some((bed) => inside(bed, [x / width, y / height]))) continue;
    const box = [Math.max(0, x - reach) / width, Math.max(0, y - reach) / height, Math.min(width, x + reach) / width, Math.min(height, y + reach) / height];
    const corners = cornersOf({ box }).map((corner) => [...corner, reach / height]);
    if (possible(corners)) areas.push({ kind: "tree", corners, size: 0 });
  }
  return areas;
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

// -- which sign of an electrical plan a device takes ---------------------------------

/** Words in a name, in the forms of the page, that tell where in its room a device is. */
const AT_A_WALL = /wand|wall|spiegel|mirror|nacht|bett|bed|lese|reading|schrank|cabinet/;
const AT_A_DOOR = /tuer|door|eingang|entrance/;
const IN_THE_MIDDLE = /decke|ceiling|haupt|main|mitte|middle|centre|center/;
/** Names that tell the sign better than the kind of device does. */
const SIGN_WORDS = { socket: /steckdose|socket|outlet|plug/, cover: /jalousie|rolll?aden|rollo|blind|shutter|markise|awning/, light: /licht|lampe|leuchte|light|lamp|spot/ };

/**
 * The sign for each device of a room: `wants` are `{ id, kinds, name }` with the likeliest kind first,
 * `signs` are `{ kind, at }`, `middle` is the middle of the room and `doors` are the places of its doors.
 * A ceiling lamp takes the lamp nearest the middle, a wall lamp the one farthest from it and a wall switch
 * the one beside a door; where nothing tells them apart, the order of the plan decides, from the top left.
 */
function signsFor(wants, signs, middle, doors, ratio) {
  const far = (a, b) => Math.hypot((a[0] - b[0]) * ratio, a[1] - b[1]);
  const pairs = [];
  wants.forEach((want, first) => {
    const told = Object.keys(SIGN_WORDS).filter((kind) => want.kinds.includes(kind) && SIGN_WORDS[kind].test(want.name));
    const kinds = [...told, ...want.kinds.filter((kind) => !told.includes(kind))];
    signs.forEach((sign, second) => {
      const rank = kinds.indexOf(sign.kind);
      if (rank < 0) return;
      const central = far(sign.at, middle);
      const door = doors.length ? Math.min(...doors.map((one) => far(sign.at, one))) : 0;
      const [wall, entrance, ceiling] = [AT_A_WALL, AT_A_DOOR, IN_THE_MIDDLE].map((words) => words.test(want.name));
      let place = 0;
      if (sign.kind === "light") place = wall && !ceiling ? -central : central;
      else if (sign.kind === "button" || sign.kind === "switch") place = wall && !entrance ? -door : door;
      else if (sign.kind === "motion" || sign.kind === "smoke") place = central;
      // A name that tells the place goes first where two devices want the same sign.
      pairs.push({ want, sign, cost: rank * 10 + place, sure: wall || entrance || ceiling || told.length > 0, first, second });
    });
  });
  pairs.sort((a, b) => a.cost - b.cost || b.sure - a.sure || a.first - b.first || a.second - b.second);
  const taken = new Map();
  const used = new Set();
  for (const { want, sign } of pairs) {
    if (taken.has(want.id) || used.has(sign)) continue;
    taken.set(want.id, sign);
    used.add(sign);
  }
  return taken;
}

export {
  ROOM_SIDE, WALL, boxArea, share, cornersOf, wallsOf, together, around, alongOf, area, shaped, inside,
  possible, mask, darkSpots, longParts, closed, SURE, planOn, roomsBetween, joined, findDrawn, findGarden,
  distances, signsFor, withoutHoles,
};
// Only the tests call it on its own.
export { outlinedWalls };

// -- as a worker ------------------------------------------------------------------

if (typeof document === "undefined") {
  globalThis.onmessage = ({ data: { job, ...plan } }) => {
    globalThis.postMessage(job === "rooms" ? roomsOnPlan(plan) : openingsOnPlan(plan.pixels, plan.rooms));
  };
}
