/**
 * Lays out the emergency sheet for A4, black on white.
 *
 * All texts come from Home Assistant in the user's language and are set as text,
 * never as HTML. The frame runs no scripts; it only lets itself be printed.
 */

const STYLE = `
  @page { size: A4; margin: 14mm 14mm 16mm;
    @bottom-right { content: counter(page) " / " counter(pages); font: 8pt sans-serif; } }
  * { box-sizing: border-box; }
  html { background: #fff; color: #000; color-scheme: light; }
  body { margin: 0; font: 10pt/1.35 Arial, Helvetica, sans-serif; overflow-wrap: anywhere; }
  h1 { font-size: 17pt; margin: 0 0 3mm; }
  h2 { font-size: 12.5pt; margin: 6mm 0 1mm; padding-bottom: 1mm; border-bottom: 1.5pt solid #000; break-after: avoid; }
  p { margin: 0 0 1.5mm; }
  .facts { display: flex; flex-wrap: wrap; gap: 1mm 8mm; margin: 0 0 3mm; }
  .facts dt, .facts dd { display: inline; margin: 0; }
  .facts dd { font-weight: bold; }
  .warning { border: 1pt solid #000; padding: 1.5mm 2.5mm; font-weight: bold; }
  ol { margin: 1mm 0 3mm; padding-left: 6mm; }
  li { margin-bottom: 1.2mm; break-inside: avoid; }
  .blank { border-bottom: .5pt solid #000; padding-top: 4mm; min-height: 11mm; break-inside: avoid; }
  .device { display: flex; gap: 3mm; padding: 1.8mm 0; border-bottom: .5pt solid #888; break-inside: avoid; }
  .device > div { flex: 1; min-width: 0; }
  .box { flex: none; width: 4mm; height: 4mm; margin-top: .4mm; border: 1pt solid #000; }
  .top { display: flex; flex-wrap: wrap; gap: 0 5mm; align-items: baseline; }
  .top strong { flex: 1; font-size: 11pt; min-width: 40mm; }
  .id { font-family: "Courier New", monospace; font-weight: bold; white-space: nowrap; }
  .line { font-size: 9pt; margin: .5mm 0 0; }
  table { width: 100%; border-collapse: collapse; font-size: 9pt; }
  th, td { text-align: left; vertical-align: top; padding: 1mm 2mm 1mm 0; border-bottom: .5pt solid #888; }
  th { border-bottom-color: #000; }
  tr { break-inside: avoid; }
  thead { display: table-header-group; }
  footer { margin-top: 4mm; font-size: 9pt; }
  @media screen { body { padding: 6mm; } }
`;

/** Fill the document of the frame. */
function fill(doc, sheet) {
  const el = (tag, className, ...children) => {
    const node = doc.createElement(tag);
    if (className) node.className = className;
    node.append(...children);
    return node;
  };
  const device = (entry) => el("div", "device", el("span", "box"), el("div", "",
    el("div", "top", el("strong", "", entry.name), el("span", "", entry.type), el("span", "id", entry.id)),
    ...entry.lines.map(([title, text]) => el("p", "line", el("b", "", `${title}: `), text))));
  doc.documentElement.lang = sheet.language;
  // Browsers suggest the title as the name of the PDF.
  doc.title = `${sheet.title} ${sheet.facts[0][1]}`;
  doc.head.append(el("style", "", STYLE));
  doc.body.append(
    el("h1", "", sheet.title),
    el("dl", "facts", ...sheet.facts.map(([title, text]) => el("div", "", el("dt", "", `${title}: `), el("dd", "", text)))),
    ...sheet.warnings.map((text) => el("p", "warning", text)),
    el("h2", "", sheet.steps_title),
    el("ol", "", ...sheet.steps.map((text) => el("li", "", text))),
    ...sheet.blanks.map((text) => el("p", "blank", text)),
    ...sheet.rooms.flatMap((room) => [el("h2", "", room.name), ...room.devices.map(device)]),
  );
  if (sheet.others.length) {
    doc.body.append(el("h2", "", sheet.others_title), el("table", "",
      el("thead", "", el("tr", "", ...sheet.others_columns.map((title) => el("th", "", title)))),
      el("tbody", "", ...sheet.others.map((entry) => el("tr", "", el("td", "", entry.name,
        ...(entry.settings ? [el("p", "line", entry.settings)] : [])), el("td", "", entry.room),
        el("td", "", entry.type), el("td", "id", entry.id))))));
  }
  doc.body.append(el("footer", "", sheet.footer));
}

/** Return a frame that shows the sheet as soon as it is on the page. */
export function sheetFrame(sheet) {
  const frame = document.createElement("iframe");
  frame.title = sheet.title;
  frame.setAttribute("sandbox", "allow-same-origin allow-modals");
  frame.style.cssText = "width: 100%; height: 60vh; border: 1px solid #888; border-radius: 8px; background: #fff";
  frame.addEventListener("load", () => fill(frame.contentDocument, sheet), { once: true });
  frame.srcdoc = "<!DOCTYPE html><title></title>";
  return frame;
}
