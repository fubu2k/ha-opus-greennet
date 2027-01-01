/**
 * Choosing a broken actuator and its replacement, as a dialog of the backup page.
 *
 * The page loads this file when the dialog is opened. The check itself and its
 * result belong to the page. Everything from a backup is set as text.
 */

/** German texts; the English ones are in the code. */
export const GERMAN = {
  "Learn the new actuator in first. Then choose which one it replaces. The check only reads and shows what would change.":
    "Lerne das neue Gerät zuerst an. Wähle dann, welches es ersetzt. Das Prüfen liest nur und zeigt, was sich ändern würde.",
  "Replace an actuator": "Defektes Gerät austauschen",
  "Check": "Prüfen",
  "Cancel": "Abbrechen",
  "Old actuator": "Altes Gerät",
  "New actuator": "Neues Gerät",
  "Choose …": "Auswählen …",
  "missing on the gateway": "fehlt im Gateway",
  "already in this backup": "schon in dieser Sicherung",
  "successor model": "Nachfolgemodell",
  "Looking for actuators of the same type …": "Geräte vom gleichen Typ werden gesucht …",
  "There is no other actuator of the same type at the gateway. Learn the new one in, then open this again.":
    "Im Gateway ist kein anderes Gerät vom gleichen Typ. Lerne das neue an und öffne das hier dann noch einmal.",
  "Take over the entity IDs in Home Assistant": "Entity-IDs in Home Assistant übernehmen",
  "Automations, helpers and dashboards then go on with the new actuator.":
    "Automationen, Helfer und Dashboards laufen dann mit dem neuen Gerät weiter.",
};

/** ``kit`` holds the building blocks of the page: el, t and placed. */
export function replaceDialog(page, { el, t, placed }) {
  const access = { entry_id: page._target, backup_id: page._selected, password: page._password };
  const missing = new Set(page._missing().map((device) => device.id));
  const devices = page._opened.devices.filter((device) => device.actuator)
    .sort((a, b) => missing.has(b.id) - missing.has(a.id) || placed(a).localeCompare(placed(b), page._hass.locale?.language, { numeric: true }));
  const option = (value, text, note) => el("option", { value }, note ? `${text} – ${note}` : text);
  const first = () => el("option", { value: "", selected: true, disabled: true }, t("Choose …"));
  const old = el("select", {}, first(),
    ...devices.map((device) => option(device.id, `${placed(device)}, ${device.id}`, missing.has(device.id) && t("missing on the gateway"))));
  const fresh = el("select", { disabled: true }, first());
  const hint = el("p", { className: "muted", role: "status" });
  const entities = page._switch(t("Take over the entity IDs in Home Assistant"),
    t("Automations, helpers and dashboards then go on with the new actuator."), true);
  const check = page._button(t("Check"), () => {
    const data = { ...access, device: old.value, replacement: fresh.value, entities: entities.querySelector("input").checked };
    page._dialog.close();
    page._run(() => page._ws("replace_check", data));
  }, { primary: true, disabled: true, name: "mdi:magnify" });
  fresh.addEventListener("change", () => { check.disabled = !fresh.value; });
  old.addEventListener("change", async () => {
    const device = old.value;
    fresh.disabled = check.disabled = true;
    fresh.replaceChildren(first());
    hint.textContent = t("Looking for actuators of the same type …");
    try {
      const found = await page._ws("replace_candidates", { ...access, device });
      // Another one was chosen meanwhile.
      if (old.value !== device) return;
      hint.textContent = found.length ? "" : t("There is no other actuator of the same type at the gateway. Learn the new one in, then open this again.");
      fresh.append(...found.map((item) => option(item.id, item.name, [item.successor && t("successor model"), item.known && t("already in this backup")].filter(Boolean).join(", "))));
      fresh.disabled = !found.length;
    } catch (err) {
      window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
      if (old.value === device) hint.textContent = err.message || String(err);
    }
  });
  const field = (label, box) => el("label", { className: "tight" }, el("span", { className: "muted" }, label), box);
  page._show(t("Replace an actuator"), [
    el("p", {}, t("Learn the new actuator in first. Then choose which one it replaces. The check only reads and shows what would change.")),
    field(t("Old actuator"), old), field(t("New actuator"), fresh), hint, entities,
  ], page._button(t("Cancel"), () => page._dialog.close(), { plain: true }), check);
  old.focus();
}
