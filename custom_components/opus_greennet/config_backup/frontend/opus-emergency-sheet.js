/**
 * Lays out the emergency sheet for A4, black on white.
 *
 * All texts come from Home Assistant in the user's language and are set as text,
 * never as HTML. The frame runs no scripts; it only lets itself be printed.
 */

const STYLE = `
  @page { size: A4; margin: 14mm 14mm 17mm; }
  * { box-sizing: border-box; }
  html { background: #fff; color: #000; color-scheme: light; }
  body { margin: 0; font: 9.5pt/1.4 "Segoe UI", Roboto, "Helvetica Neue", Helvetica, Arial, sans-serif;
    overflow-wrap: anywhere; print-color-adjust: exact; -webkit-print-color-adjust: exact; }
  h1 { font-size: 22pt; line-height: 1.15; letter-spacing: -.3pt; margin: 0 0 4mm; padding-bottom: 3mm; border-bottom: 3pt solid #000; }
  h2 { font-size: 13pt; line-height: 1.25; margin: 6mm 0 2.5mm; break-after: avoid; }
  p { margin: 0; }
  .facts { display: grid; grid-template-columns: repeat(4, 1fr); gap: 3mm; margin: 0 0 4mm; }
  .facts div { border: .75pt solid #000; border-radius: 1.5mm; padding: 1.8mm 2.5mm; }
  dt { font-size: 7.5pt; line-height: 1.25; color: #444; }
  dd { margin: 0; font-weight: 600; }
  .facts dd { font-size: 11pt; }
  .warning { border-left: 3pt solid #000; padding: .5mm 0 .5mm 3mm; margin: 0 0 3mm; font-weight: 600; }
  ol { list-style: none; counter-reset: step; margin: 0; padding: 0; }
  li { counter-increment: step; position: relative; min-height: 6.5mm; margin-bottom: 2.4mm; padding: .5mm 0 0 10mm; break-inside: avoid; }
  li::before { content: counter(step); position: absolute; left: 0; top: 0; width: 6.5mm; height: 6.5mm;
    border: 1.25pt solid #000; border-radius: 50%; font-weight: 700; line-height: 5.6mm; text-align: center; }
  .blanks { display: grid; grid-template-columns: 1fr 1fr; gap: 4mm; margin-top: 5mm; }
  .blanks p { min-height: 20mm; border: .75pt solid #000; border-radius: 1.5mm; padding: 1.8mm 2.5mm; font-size: 8.5pt; break-inside: avoid; }
  .overview { columns: 3; column-gap: 6mm; }
  .overview p { display: flex; justify-content: space-between; gap: 3mm; padding: .8mm 0; border-bottom: .5pt solid #999; break-inside: avoid; }
  .overview b { flex: none; }
  .rooms { break-before: page; }
  .room { display: flex; justify-content: space-between; gap: 4mm; background: #e8e8e8; border-left: 4pt solid #000; padding: 1.4mm 3mm; }
  .rooms > .room:first-child { margin-top: 0; }
  .device { display: flex; gap: 3mm; margin-bottom: 2mm; padding: 1.8mm 3mm; border: .75pt solid #777; border-radius: 1.5mm; break-inside: avoid; }
  .device > div { flex: 1; min-width: 0; }
  .box { flex: none; width: 4.5mm; height: 4.5mm; margin-top: .4mm; border: 1.25pt solid #000; border-radius: .6mm; }
  .top { display: flex; flex-wrap: wrap; gap: 0 5mm; align-items: baseline; }
  .top strong { flex: 1; font-size: 11.5pt; line-height: 1.3; min-width: 40mm; }
  .type { font-size: 8.5pt; color: #333; }
  .id { font-family: Consolas, "Roboto Mono", Menlo, "Courier New", monospace; font-weight: 700; white-space: nowrap; }
  .values { display: grid; grid-template-columns: repeat(5, 1fr); align-items: end; gap: 1mm 3mm; margin: 1.2mm 0 0; padding-top: 1.2mm; border-top: .5pt solid #999; }
  .values dt { font-size: 7pt; }
  .values dd { font-size: 9pt; line-height: 1.3; }
  .line { font-size: 8.5pt; margin-top: 1mm; }
  table { width: 100%; border-collapse: collapse; font-size: 8.5pt; }
  th, td { text-align: left; vertical-align: top; padding: 1.4mm 2mm; border-bottom: .5pt solid #999; }
  th { background: #e8e8e8; border-bottom: 1pt solid #000; }
  td:first-child { font-weight: 600; }
  .hand { font-size: 10pt; margin-top: 3mm; }
  .hand th:nth-child(-n+2) { width: 24%; }
  .hand td:nth-child(2) { font-weight: 600; }
  td .line { font-weight: 400; margin-top: .4mm; }
  tr { break-inside: avoid; }
  thead { display: table-header-group; }
  .plan { break-inside: avoid; margin-bottom: 6mm; }
  .plan h3 { font-size: 11.5pt; margin: 4mm 0 2mm; }
  .plan svg { display: block; width: 100%; max-height: 150mm; margin-bottom: 2mm; }
  .plan .wall { fill: #f4f4f4; stroke: #000; stroke-width: 4; stroke-linejoin: round; }
  .plan .name { font: 600 22px "Segoe UI", Roboto, Helvetica, Arial, sans-serif; fill: #444; }
  .plan .dot { fill: #fff; stroke: #000; stroke-width: 3; }
  .plan .number { font: 700 20px "Segoe UI", Roboto, Helvetica, Arial, sans-serif; text-anchor: middle; dominant-baseline: central; }
  .legend { columns: 2; column-gap: 6mm; font-size: 8.5pt; }
  .legend p { display: flex; gap: 2mm; padding: .7mm 0; border-bottom: .5pt solid #999; break-inside: avoid; }
  .legend b { flex: none; min-width: 6mm; }
  .legend span:last-child { margin-left: auto; color: #333; text-align: right; }
  footer { margin-top: 5mm; font-size: 8.5pt; }
  @media screen { body { padding: 6mm; } }
  @media screen and (max-width: 600px) {
    .facts, .values { grid-template-columns: 1fr 1fr; }
    .blanks { grid-template-columns: 1fr; }
    .overview, .legend { columns: 1; }
  }
`;

/** Return the line at the bottom of each printed page. */
function pageLine(text) {
  // The text becomes part of the style: nothing in it may end the string.
  const safe = text.replace(/[^\p{L}\p{N} .,:()/-]/gu, "");
  const font = 'font: 8pt "Segoe UI", Roboto, Helvetica, Arial, sans-serif';
  // An own margin box, even a blank one, keeps out the browser's header.
  return `@page { @top-left { content: " "; } @bottom-left { content: "${safe}"; ${font}; }
    @bottom-right { content: counter(page) " / " counter(pages); ${font}; } }`;
}

/** Fill the document of the frame. */
function fill(doc, sheet) {
  const el = (tag, className, ...children) => {
    const node = doc.createElement(tag);
    if (className) node.className = className;
    node.append(...children);
    return node;
  };
  const list = (className, pairs) => el("dl", className,
    ...pairs.map(([title, text]) => el("div", "", el("dt", "", title), el("dd", "", text))));
  const device = (entry) => el("div", "device", el("span", "box"), el("div", "",
    el("div", "top", el("strong", "", entry.name), el("span", "type", entry.type), el("span", "id", entry.id)),
    ...(entry.values.length ? [list("values", entry.values)] : []),
    ...(entry.more ? [el("p", "line", entry.more)] : []),
    ...entry.lines.map(([title, text]) => el("p", "line", el("b", "", `${title}: `), text))));
  const shape = (tag, className, attributes, text = "") => {
    const node = doc.createElementNS("http://www.w3.org/2000/svg", tag);
    if (className) node.setAttribute("class", className);
    Object.entries(attributes).forEach(([name, value]) => node.setAttribute(name, String(value)));
    node.textContent = text;
    return node;
  };
  // Only the drawn rooms and numbered devices; the uploaded picture is never printed.
  const drawing = (entry) => {
    const svg = shape("svg", "", { viewBox: entry.view.join(" "), role: "img", "aria-label": entry.title });
    svg.append(
      ...entry.rooms.map(({ box, path }) => (path ? shape("path", "wall", { d: path })
        : shape("rect", "wall", { x: box[0], y: box[1], width: box[2] - box[0], height: box[3] - box[1] }))),
      // A room of several parts is named once, in its first part.
      ...entry.rooms.filter((room, index, all) => all.findIndex((other) => other.name === room.name) === index)
        .map(({ name, label, box }) => shape("text", "name", { x: label[0], y: label[1], "data-width": box[2] - label[0] - 8 }, name)),
      ...entry.marks.flatMap(({ number, at }) => [shape("circle", "dot", { cx: at[0], cy: at[1], r: 17 }),
        shape("text", "number", { x: at[0], y: at[1] }, number)]));
    return svg;
  };
  const count = (room) => String(room.devices.length);
  doc.documentElement.lang = sheet.language;
  // Browsers suggest a title as the name of the PDF, see printSheet.
  doc.title = sheet.name;
  doc.head.append(el("style", "", STYLE + pageLine(sheet.page_line)));
  doc.body.append(
    el("h1", "", sheet.title),
    list("facts", sheet.facts),
    ...sheet.warnings.map((text) => el("p", "warning", text)),
    el("h2", "", sheet.steps_title),
    el("ol", "", ...sheet.steps.map((text) => el("li", "", text))),
    el("div", "blanks", ...sheet.blanks.map((text) => el("p", "", text))),
  );
  if (sheet.by_hand.rows.length) {
    const { title, text, columns, rows } = sheet.by_hand;
    doc.body.append(el("div", "rooms", el("h2", "", title), el("p", "", text), el("table", "hand",
      el("thead", "", el("tr", "", ...columns.map((name) => el("th", "", name)))),
      el("tbody", "", ...rows.map((row) => el("tr", "", ...row.map((cell) => el("td", "", cell))))))));
  }
  if (sheet.plans?.length) {
    doc.body.append(el("div", "rooms", el("h2", "", sheet.plans_title), el("p", "", sheet.plans_text),
      ...sheet.plans.map((entry) => el("div", "plan", el("h3", "", entry.title), drawing(entry),
        el("div", "legend", ...entry.legend.map(([number, name, type]) =>
          el("p", "", el("b", "", number), el("span", "", name), el("span", "", type))))))));
  }
  if (sheet.rooms.length) {
    doc.body.append(
      el("h2", "", sheet.rooms_title),
      el("div", "overview", ...sheet.rooms.map((room) => el("p", "", el("span", "", room.name), el("b", "", count(room))))),
      el("div", "rooms", ...sheet.rooms.flatMap((room) => [
        el("h2", "room", el("span", "", room.name), el("span", "", count(room))), ...room.devices.map(device)])),
    );
  }
  if (sheet.others.length) {
    doc.body.append(el("h2", "", sheet.others_title), el("table", "",
      el("thead", "", el("tr", "", ...sheet.others_columns.map((title) => el("th", "", title)))),
      el("tbody", "", ...sheet.others.map((entry) => el("tr", "", el("td", "", entry.name,
        ...(entry.settings ? [el("p", "line", entry.settings)] : [])), el("td", "", entry.room),
        el("td", "", entry.type), el("td", "id", entry.id))))));
  }
  doc.body.append(el("footer", "", sheet.footer));
}

/** Make the name of a room smaller where it would run into the next room. */
function fitNames(doc) {
  doc.querySelectorAll(".plan .name").forEach((name) => {
    const [room, width] = [Number(name.dataset.width), name.getComputedTextLength()];
    if (width > room && room > 0) name.style.fontSize = `${Math.max(12, Math.floor((22 * room) / width))}px`;
  });
}

/** Return a frame that shows the sheet as soon as it is on the page. */
export function sheetFrame(sheet) {
  const frame = document.createElement("iframe");
  frame.title = sheet.title;
  frame.setAttribute("sandbox", "allow-same-origin allow-modals");
  frame.style.cssText = "width: 100%; height: 60vh; border: 1px solid #888; border-radius: 8px; background: #fff";
  frame.addEventListener("load", () => {
    fill(frame.contentDocument, sheet);
    fitNames(frame.contentDocument);
  }, { once: true });
  frame.srcdoc = "<!DOCTYPE html><title></title>";
  return frame;
}

/** Print the frame. Some browsers name the PDF after the page around it. */
export function printSheet(frame) {
  const name = frame.contentDocument.title;
  const before = document.title;
  const restore = () => {
    if (document.title === name) document.title = before;
  };
  if (before !== name) {
    frame.contentWindow.addEventListener("afterprint", restore, { once: true });
    // In case the browser does not print at all.
    frame.closest("dialog")?.addEventListener("close", restore, { once: true });
    document.title = name;
  }
  frame.contentWindow.print();
}
