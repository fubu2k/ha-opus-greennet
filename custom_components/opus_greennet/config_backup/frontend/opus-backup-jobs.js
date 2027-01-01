/** Backup tab: jobs, one backup. */

/** Files of this page, with the same mark of the version. */
const partOfPage = (name) => { const url = new URL(name, import.meta.url); url.search = new URL(import.meta.url).search; return url.href; };
const {
  COPY, FLOWS, FLOW_MS, GERMAN, JOBS, LINKS, MARKS, SETUP, badge, count, el, icon, made, placed, splitMark, t, when,
} = await import(partOfPage("opus-backup-tools.js"));

export const withJobs = (Base) => class extends Base {
  // -- jobs -----------------------------------------------------------------

  _log(job) {
    if (!this._lines.length) return null;
    return this._fold(`log-${job.id}`, t("Log"), el("div", { className: "log", tabIndex: 0 }, ...this._groups()));
  }

  /**
   * The log in sections, e.g. by device. A line at the margin is a heading if
   * indented ones follow, and always if it begins with "== ".
   */
  _groups() {
    const lines = this._lines.filter((line) => line.trim());
    const groups = [];
    lines.forEach((line, index) => {
      const heading = line.startsWith("== ") || !line.startsWith(" ") && lines[index + 1]?.startsWith(" ");
      if (heading) groups.push({ title: line, steps: [] });
      else if (!line.startsWith(" ") || !groups.length) {
        // Belongs to no section: next to lines of the same kind, never below a heading.
        if (!groups.length || groups.at(-1).title) groups.push({ steps: [] });
        groups.at(-1).steps.push(line);
      } else groups.at(-1).steps.push(line);
    });
    // The worst step gives a section its colour.
    const tone = (steps) => {
      const marks = steps.map((line) => splitMark(line)[0]);
      return (MARKS[["✗", "!", "✓"].find((mark) => marks.includes(mark))] || [""])[0];
    };
    // A section in which nothing happened is only shown while it runs.
    return groups.filter(({ steps }, index) => steps.length || index === groups.length - 1).map(({ title, steps }) => el("div", { className: `group ${tone(steps)}` }, title && this._groupTitle(title),
      el("ul", {}, ...steps.map((line) => {
        const [mark, text] = splitMark(line);
        const [tone, name] = MARKS[mark] || ["", "mdi:circle-small"];
        return el("li", { className: tone }, icon(name), el("span", {}, ...this._emphasis(text)));
      }))));
  }

  /** "LED colour: green → red": what it is about and the new value stand out. */
  _emphasis(text) {
    // One of many devices, "[3/35] Lamp (Hall): 3 parts read".
    const [, number, device, state] = text.match(/^\[(\d+\/\d+)\] (.+): (.+)$/s) || [];
    if (number) return [el("strong", {}, device), ` ${state}`, el("span", { className: "muted" }, ` · ${number.replace("/", " / ")}`)];
    const [, topic, rest] = text.match(/^([^:→]{1,40}:) (.+)$/s) || [null, "", text];
    const at = rest.lastIndexOf(" → ") + 3;
    return [topic && el("strong", {}, topic), topic && " ", at > 2 ? rest.slice(0, at) : rest,
      at > 2 && el("strong", { className: "new" }, rest.slice(at))].filter(Boolean);
  }

  /** "[1/3] Lamp (Hall)": the name, and below it the place and the count. */
  _groupTitle(title) {
    if (title.startsWith("== ")) return el("h4", {}, title.slice(3));
    const [, number, name, place] = title.match(/^(\[\d+\/\d+\] )?(.+?)( \(.*\))?$/) || [null, "", title];
    const below = [place?.slice(2, -1), number?.slice(1, -2).replace("/", " / ")].filter(Boolean).join(" · ");
    return el("h4", {}, name, below && el("span", { className: "muted" }, below));
  }

  _jobHead(job, tone, name, text, ...actions) {
    const [running, done, failed] = (job.setup && JOBS[`setup_${job.kind}`]) || JOBS[job.kind] || [job.kind, job.kind, job.kind];
    const title = job.result?.outcome === "incomplete" ? t("Backup incomplete") : t({ running, done, failed }[job.state]);
    const sign = badge(name, tone, true);
    if (this._ended?.id === job.id) {
      sign.classList.add("pop");
      // Drawn anew meanwhile: the sign goes on where it was.
      sign.style.animationDelay = `-${Date.now() - this._ended.at}ms`;
    }
    // Large letters move the buttons below the text instead of across it.
    return el("div", { className: "head", style: "flex-wrap: wrap" }, sign,
      el("div", { className: "tight", style: "min-width: min-content" }, el("h2", {}, title), text && el("p", { className: "muted" }, text)), ...actions);
  }

  /** A sign that the gateway waits for a device to be heard. */
  _listens(name) {
    return el("div", { className: "listens", "aria-hidden": "true" },
      ...[0, -800, -1600].map((ms) => {
        const wave = el("span");
        // Drawn anew meanwhile: the waves go on where they were.
        wave.style.setProperty("--late", `${ms - (Date.now() % 2400)}ms`);
        return wave;
      }), badge(name, "", true));
  }

  /** What moves while a job runs: where the data goes, and how far it is where the log counts. */
  _flow(job) {
    const [, inset, done, all] = this._lines.map((line) => line.match(/^(\s*).*?\[(\d+)\/(\d+)\]/)).findLast(Boolean) || [];
    // A title comes before the work on a device, an indented line after it.
    const share = inset ? Number(done) / Number(all) : (Number(done) - .5) / Number(all);
    // With all of them done, the rest of the job is not counted.
    const known = Number(all) > 0 && share < 1;
    const bar = el("div", { className: "progress" });
    if (known) {
      bar.classList.add("known");
      bar.style.setProperty("--share", `${Math.round(share * 100)}%`);
    }
    const ends = FLOWS[job.kind];
    if (!ends) return [bar];
    const end = ([name, text]) => el("div", { className: "end" }, badge(name, "", true), t(text));
    const way = el("div", { className: "way", "aria-hidden": "true" },
      ...[0, 1, 2].map((n) => el("span", { style: `--n: ${n}` })));
    const flow = el("div", { className: "flow" }, end(ends[0]), way, end(ends[1]));
    // Drawn anew with every line of the log: the dots go on where they were.
    flow.style.setProperty("--phase", `-${Date.now() % FLOW_MS}ms`);
    return [flow, bar, known && el("p", { className: "count" }, t("{done} of {all}", { done, all }))];
  }

  /** Progress and failure look the same for every job. */
  _jobState(job, ...actions) {
    if (job.state === "running") {
      const last = this._lines.findLast((line) => line.trim());
      return [this._jobHead(job, "", "mdi:progress-clock", splitMark(last || "")[1].replace(/^== /, "")), ...this._flow(job), this._log(job)];
    }
    if (job.state === "failed") return [this._jobHead(job, "bad", "mdi:alert-circle", job.error, ...actions), this._log(job)];
    return null;
  }

  /** Whether a restore that has ended did not write everything. */
  _wrong(job) {
    return job.state === "failed" || job.result.missing.length > 0 || job.result.devices.some((device) => device.errors.length) ||
      Boolean(job.result.home?.error || job.result.home?.blocked.length);
  }

  _homeJob() {
    const job = this._job;
    if (!job || job.id === this._closedJob) return null;
    const close = this._iconButton("mdi:close", t("Hide"), () => { this._closedJob = job.id; this._render(); });
    const known = this._info.backups.some((backup) => backup.id === job.backup_id);
    const links = job.kind.startsWith("link_");
    const copy = links || job.kind.startsWith("copy_");
    const view = (known || copy) && this._button(t("View"), () => this._go(job.setup ? SETUP : links ? LINKS : copy ? COPY : job.backup_id));
    let parts = this._jobState(job, view, close);
    if (!parts && job.result.partial) {
      parts = [this._jobHead(job, "warn", "mdi:alert",
        t("The gateway stopped answering. What was read until then is saved. Please back up again later."), close), this._log(job)];
    }
    if (!parts && job.kind === "gateway_create") {
      const { outcome } = job.result;
      parts = [outcome === "incomplete"
        ? this._jobHead(job, "warn", "mdi:alert", t("Something is missing, see the end of the log. The rest is saved."), close)
        : this._jobHead(job, "good", "mdi:check", t(outcome === "note" ? "Successful, with a note. See the end of the log." : "Successful. Everything is there."), close),
      this._log(job)];
    }
    if (!parts && job.kind === "create_all") {
      const { failed, noted, hints } = job.result;
      const say = (text, list) => list.length && t(text, { names: list.join(", ") });
      const wrong = [say("Not backed up: {names}.", failed), say("Something is missing at: {names}.", noted)].filter(Boolean);
      const hint = say("With a note, see the log: {names}.", hints);
      parts = [wrong.length
        ? this._jobHead(job, "warn", "mdi:alert", [...wrong, hint, t("The rest is saved, see the log.")].filter(Boolean).join(" "), close)
        : this._jobHead(job, "good", "mdi:check", hint || null, close), this._log(job)];
    }
    if (!parts && ["gateway_check", "copy_check", "link_check"].includes(job.kind)) {
      const wrong = this._wrong(job);
      if (wrong || job.result.devices.some((device) => device.open?.length)) {
        parts = [this._jobHead(job, "warn", "mdi:alert", t(wrong ? (copy ? "Not everything can be written." : "Not everything can be written back.") : "Not everything could be read."), view, close)];
      }
    }
    if (!parts && ["gateway_restore", "copy_restore", "link_restore"].includes(job.kind)) {
      parts = [this._writtenHead(job, close), job.kind === "link_restore" && !this._wrong(job) && this._note("info", t("Now test it: use the button or sensor once and see whether every device does what it should.")),
        ...this._gatewayResult(job), this._log(job)];
    }
    if (!parts && ["create", "check", "restore"].includes(job.kind)) {
      const { errors = [], manual = [], warnings = [] } = job.result;
      const open = errors.length ? t("Not everything worked.") : manual.length ? t("Something is left for you to do.")
        : warnings.length ? t("Not everything could be saved, see the log.") : null;
      if (open) parts = [this._jobHead(job, "warn", "mdi:alert", open, view, close), this._log(job)];
    }
    parts = parts || [this._jobHead(job, "good", "mdi:check", null, view, close), !known && !copy && this._log(job)];
    parts.push(this._undoHint(job));
    return el("section", { className: "card stack" }, ...parts);
  }

  /** Leads from what was just written to the backup that was made before. */
  _undoHint(job) {
    const id = job.result?.undo_id;
    return this._info.backups.some((backup) => backup.id === id) && el("div", { className: "result undo" },
      el("div", { className: "tight" }, el("h3", {}, t("Not what you wanted?")),
        el("p", { className: "muted" }, t("The state before is saved. The page first shows you what an undo would set back."))),
      this._button(t("Undo"), () => this._undo(id), { name: "mdi:undo" }));
  }

  /** What came of writing to the gateway, in one line. */
  _writtenHead(job, ...actions) {
    const wrong = this._wrong(job);
    const open = job.result.devices.some((device) => device.open?.length);
    const manual = job.result.devices.some((device) => device.manual?.length);
    const fine = !wrong && !open && !manual;
    return this._jobHead(job, fine ? "good" : "warn", fine ? "mdi:check" : "mdi:alert",
      t(wrong ? "Not everything worked." : open ? "Not everything is confirmed yet." : manual ? "Something is left for you to do."
        : "Everything has arrived and was read back."), ...actions);
  }

  // -- one backup -----------------------------------------------------------

  _detail(backup) {
    const job = this._job;
    const own = job && job.id !== this._closedJob && job.backup_id === backup.id ? job : null;
    const again = () => { this._closedJob = job.id; this._render(); };
    const head = el("div", { className: "head about" },
      badge(backup.kind === "ha" ? "mdi:home-assistant" : "mdi:router-wireless"),
      el("div", { className: "tight" }, el("h1", {}, made(backup)),
        el("p", { className: "muted" }, this._summary(backup)), !(backup.encryption && (this._opened || this._details)) && this._checkLine(backup)),
      el("div", { className: "row tools" }, this._iconButton("mdi:download", t("Download"), () => this._download(backup.id)),
        this._iconButton("mdi:delete-outline", t("Delete"), () => this._delete(backup), this._busy)));
    if (backup.error) return [head, this._note("bad", backup.error)];
    const partial = (backup.partial || this._opened?.partial)
      && this._note("warn", t("This backup is incomplete: the gateway stopped answering while it was made. Values that could not be read by radio are the ones the gateway had stored."));
    const otherTime = (this._opened || this._details)?.other_time;
    const renamed = otherTime && (backup.uploaded
      ? this._note("info", t("This backup was made at another time than it was uploaded: {when}.", { when: when(otherTime) }))
      : this._note("warn", t("This backup was really made at another time: {when}. The file was renamed.", { when: when(otherTime) })));
    const other = this._busy && !own && this._note("info", t("Another job is running right now."));
    // The name can say anything; what the page made itself always has the mark in it.
    const undo = Boolean(backup.safety || (this._opened || this._details || own?.result)?.undo);
    const foreign = undo && (backup.uploaded || !backup.safety);
    const rest = backup.kind === "ha" ? this._haDetail(backup, own, again, foreign) : this._gatewayDetail(own, again, undo, foreign);
    // An undo does more than a restore, so say where this one comes from.
    const origin = foreign
      && this._note("warn", t("This file was uploaded. Undo it only if you downloaded it from this page yourself: unlike a restore, an undo also removes links and overwrites what exists."));
    return [head, renamed, partial, origin, other, ...rest];
  }

  _haDetail(backup, job, again, foreign) {
    const connected = this._loaded.length > 0;
    const step = !job || job.kind === "compare" ? 0 : job.kind === "check" ? (job.state === "done" ? 1 : 0) : 2;
    // An encrypted one only tells when it is open: its name can say anything.
    const undo = this._details ? Boolean(this._details.undo) : job?.result?.undo ?? backup.safety;
    const parts = [this._steps([t("Check"), t("View"), t(undo ? "Undo" : "Restore")], step)];
    if (job) {
      parts.push(...(this._jobState(job) || this._haResult(job, undo)), this._undoHint(job));
      if (job.state !== "running") {
        const pending = job.kind === "check" && job.state === "done" && Object.keys(job.result.counts).length > 0;
        parts.push(el("div", { className: "row" },
          pending && this._button(t(undo ? "Undo" : "Restore"), () => this._restore(job),
            { primary: true, disabled: this._busy || !connected, name: undo ? "mdi:undo" : "mdi:backup-restore" }),
          this._button(t("Close"), again, { plain: pending })));
      }
    } else if (backup.encryption && !this._password) {
      return [this._openCard(undo && !foreign && t("The page made this backup right before a restore. Undo sets back what the restore changed. The check first shows you what that is."))];
    } else {
      const start = (command, data) => () => this._run(() => this._ws(command,
        { backup_id: backup.id, ...this._withPassword(backup), ...data }));
      parts.push(
        el("p", {}, t(undo ? foreign ? "Undo sets back what a restore changed. The check first shows you what that is."
          : "The page made this backup right before a restore. Undo sets back what the restore changed. The check first shows you what that is."
          : "The check first shows you what would change. Nothing happens yet.")),
        undo ? this._note("info", t("What the restore created is not deleted. What it changed is set back, also if you changed it again since.")) : this._switch(t("Overwrite what exists"), t("Off: existing automations, helpers and dashboards keep their content. Names, areas and labels always come back."), this._overwrite,
          (checked) => { this._overwrite = checked; }, this._busy),
        !connected && this._note("warn", t("Only possible once the gateway is connected again.")),
        el("div", { className: "row" },
          this._button(t("Check"), () => start("restore", { apply: false, overwrite: undo || this._overwrite })(),
            { primary: true, disabled: this._busy || !connected, name: "mdi:magnify" }),
          !undo && this._button(t("Compare only"), start("compare", {}), { disabled: this._busy || !connected, name: "mdi:compare" })));
    }
    const contents = Object.entries(this._contents || {}).filter(([, items]) => items.length);
    return [
      el("section", { className: "card stack" }, el("h2", {}, t(undo ? "Undo" : "Bring back")), ...parts),
      contents.length > 0 && el("section", { className: "card" }, el("h2", {}, t("What is in it")),
        ...contents.map(([title, items]) => this._fold(`in-${title}`, `${title} (${items.length})`,
          el("ul", {}, ...items.map((item) => el("li", {}, item)))))),
    ];
  }

  _haResult(job, undo = false) {
    if (job.kind === "compare") {
      const sections = Object.entries(job.result.sections);
      if (!sections.length) return [this._note("good", t("No differences from the backup.")), this._log(job)];
      const marks = { "+": t("new"), "-": t("missing"), "~": t("changed") };
      return [
        el("p", {}, t("This is different since the backup:")),
        el("div", {}, ...sections.map(([title, lines]) => this._fold(`diff-${title}`, `${title} (${lines.length})`,
          el("ul", { className: "lines" }, ...lines.map((line) => {
            const mark = marks[line.trimStart()[0]];
            return el("li", {}, mark && el("b", { style: "min-width: 64px; text-align: left" }, mark),
              el("span", {}, mark ? line.trimStart().slice(1).trim() : line));
          }))))),
        this._log(job)];
    }
    const { counts, manual, errors, actions = [], references = [], stays = [], whole, log_cut: logCut } = job.result;
    const kinds = Object.entries(counts);
    const check = job.kind === "check";
    return [
      logCut && this._note("warn", t("The log is too long to show every step. What is missing there is only counted here.")),
      whole && this._note("warn", t("The restore did not finish. Undo therefore sets back everything that is different now, also what you changed yourself since.")),
      errors.length > 0 && this._note("bad", `${count(errors.length, "error", "errors")}:`,
        el("ul", {}, ...errors.map((line) => el("li", {}, line)))),
      kinds.length ? el("p", {}, check ? t("This would change:") : t("This was changed:"))
        // What is left to do by hand means Home Assistant does not match the backup yet.
        : manual.length ? el("p", {}, check ? t("There is nothing to change automatically.") : t("No change was confirmed."))
        : !errors.length && this._note("good", undo ? t("There is nothing to undo.") : job.result.overwrite ? t("There is nothing to change. “Compare only” shows the details.")
          : t("Nothing is missing. What exists stays as it is, even if it differs. “Compare only” shows the differences.")),
      kinds.length > 0 && el("ul", { className: "lines" },
        ...kinds.map(([kind, number]) => el("li", {}, el("b", {}, String(number)), el("span", {}, kind)))),
      actions.length > 0 && this._note("warn", el("strong", {},
        check ? t("What would come back runs:") : t("What came back runs:")),
        el("ul", { style: "padding-left: 18px" }, ...actions.map((line) => el("li", {}, line)))),
      references.length > 0 && this._note("warn", el("strong", {},
        check ? t("What exists would then point to other devices:") : t("What exists now points to other devices:")),
        el("ul", { style: "padding-left: 18px" }, ...references.map((line) => el("li", {}, line)))),
      manual.length > 0 && this._note("warn", el("strong", {}, t("You do this yourself:")),
        el("ul", { style: "padding-left: 18px" }, ...manual.map((line) => el("li", {}, line)))),
      stays.length > 0 && this._note("info", el("strong", {}, t("This was added since and stays. Delete it by hand if you do not need it:")),
        el("ul", { style: "padding-left: 18px" }, ...stays.map((line) => el("li", {}, line)))),
      this._log(job)];
  }

  _gatewayDetail(job, again, undo, foreign) {
    const replace = Boolean(job?.result?.replace);
    const step = !job ? 0 : job.kind === "gateway_check" ? 1 : 2;
    const steps = this._steps(undo ? [t("Open"), t("Check"), t("Undo")] : [t("Select"), t("Check"), t(replace ? "Replace" : "Write back")], step);
    const title = t(undo ? "Undo" : replace ? "Replace an actuator" : "Bring back devices");
    if (job && job.kind !== "gateway_create") {
      const parts = this._jobState(job) || [
        job.kind === "gateway_restore" && this._writtenHead(job), ...this._gatewayResult(job, undo), this._undoHint(job), this._log(job)];
      if (job.state !== "running") {
        const gateway = this._info.gateways.find((g) => g.entry_id === job.result?.entry_id);
        const pending = job.kind === "gateway_check" && job.state === "done" &&
          (job.result.devices.some((device) => device.changes.length) || job.result.home?.kept.length > 0);
        if (pending && gateway && !gateway.writes_allowed) {
          parts.push(this._accessNote());
        }
        if (pending) parts.unshift(el("p", {}, t(undo ? "Nothing is written yet. Look at the values below, then press “Undo”."
          : replace ? "Nothing is written yet. Look at the values below, then press “Replace”."
            : "Nothing is written yet. Look at the values below, then press “Write back”.")));
        parts.push(el("div", { className: "row" },
          pending && this._button(t(undo ? "Undo" : replace ? "Replace" : "Write back"), () => this._gatewayRestore(job), { primary: true, name: undo ? "mdi:undo" : replace ? "mdi:swap-horizontal" : "mdi:upload-network",
            disabled: this._busy || !gateway || !gateway.loaded || !gateway.writes_allowed }),
          this._button(t("Close"), again, { plain: pending })));
      }
      return [el("section", { className: "card stack" }, el("h2", {}, title), steps, ...parts)];
    }
    if (!this._opened) {
      return [this._openCard(
        undo && !foreign && t("The page made this backup right before it wrote to the gateway. It holds only the devices that were written to."),
        this._backup?.encryption === "password" && el("p", { className: "muted" }, t(undo
          ? "The password is that of the backup you wrote back."
          : "This backup has a password of its own: the one you typed when you made it.")))];
    }
    return this._opened.undo ? this._undoDevices(steps, title) : this._devices(steps);
  }

  _openCard(text, hint) {
    return el("section", { className: "card stack" }, el("h2", {}, t("Open backup")),
      text && el("p", {}, text), hint,
      el("div", { className: "row" }, el("div", { className: "field" }, this._openField),
        this._button(t(this._opening ? "Opening …" : "Open"), () => this._open(), { primary: true, disabled: this._opening, name: "mdi:lock-open-variant" })));
  }

  /** All devices that were written to: an undo needs no choice. */
  _undoDevices(steps, title) {
    const { devices } = this._opened;
    const missing = this._missing();
    this._rows = null;
    return [
      this._openDevices(missing),
      el("section", { className: "card stack" }, el("h2", {}, title), steps,
        this._opened.signed && el("p", { className: "muted" }, t("Genuine: signed by your Home Assistant and unchanged.")),
        el("p", {}, t("Name, settings and links are set back, but only what the page wrote. Links it added are removed again. The check first shows you what would change and what you have to do yourself.")),
        el("ul", { style: "padding-left: 20px" }, ...devices.map((device) => el("li", {}, placed(device)))),
        this._opened.home && el("p", {}, t("In Home Assistant the old device gets its entities back.")),
        ...missing.map((device) => this._note("warn", t("{name} is missing on the gateway. Learn the device in first.", { name: placed(device) }))),
        !this._target && !this._comparing && this._note("warn", t("No comparison: the gateway of this backup is not set up here, so the page cannot tell which devices are missing.")),
        ...this._compareState(),
        el("div", {}, this._button(t("Check"), () => this._checkDevices(devices.map((device) => device.id)),
          { primary: true, disabled: this._busy || !this._target, name: "mdi:magnify" }))),
    ];
  }

  /** Why nothing is said about missing devices; empty once it is compared. */
  _compareState() {
    if (this._compared) return [];
    if (this._comparing) return [el("p", { className: "muted" }, t("Comparing …"))];
    if (!this._target) return [];
    return [this._note("warn", t("The gateway is not answering right now. Check its power and network.")),
      el("div", {}, this._button(t("Refresh"), () => this._compareAgain(),
        { disabled: this._busy, name: "mdi:refresh" }))];
  }

  _devices(steps) {
    const { devices, summary } = this._opened;
    const missing = this._missing();
    this._chosenText = el("span", {});
    this._checkButton = this._button(t("Check"), () => this._checkDevices([...this._chosen]),
    { primary: true, name: "mdi:magnify" });
    this._rows = [...missing, ...devices.filter((device) => !missing.includes(device))]
      .map((device) => this._device(device, missing.includes(device)));
    // Who came here to replace a device finds that first.
    const replace = devices.some((device) => device.actuator) && el("section", { className: "card" },
        el("div", { className: "head", style: "flex-wrap: wrap" }, badge("mdi:swap-horizontal"),
          el("div", { className: "tight", style: "flex: 1 1 200px" }, el("h2", {}, t("Replace an actuator")),
            el("p", { className: "muted" }, t("For a broken actuator with a new one in its place: transfers name, settings and links, and in Home Assistant the entity IDs."))),
          this._button(t("Choose"), () => this._replaceDialog(), { disabled: this._busy || !this._target })));
    return [
      this._replaceWanted && replace,
      missing.length > 0 && el("section", { className: "card stack" },
        el("div", { className: "head" }, badge("mdi:access-point-plus", "warn"),
          el("div", { className: "tight" },
            el("h2", {}, missing.length === 1 ? t("{name} is missing on the gateway", { name: placed(missing[0]) })
              : t("{number} devices are missing on the gateway", { number: missing.length })),
            el("p", { className: "muted" }, t("Learn in again first: at the gateway in Home Assistant press “Start learn mode”, then press the learn button on the device.")))),
        el("div", {}, this._button(t("It is learned in"), () => this._compareAgain(),
          { disabled: this._busy, name: "mdi:refresh" }))),
      this._openDevices(missing),
      el("section", { className: "card" }, el("div", { className: "head", style: "flex-wrap: wrap" }, badge("mdi:printer"),
        el("div", { className: "tight", style: "flex: 1 1 200px" }, el("h2", {}, t("Emergency sheet")),
          el("p", { className: "muted" }, t("All actuators by room and what to do after a total failure, to print or save as PDF. Without keys and passwords."))),
        el("div", { className: "row" },
          this._button(t("Device list (CSV)"), (event) => this._deviceList(event.currentTarget), { plain: true, name: "mdi:download" }),
          this._button(t("Show"), (event) => this._emergencySheet(event.currentTarget, this._selected, this._password))))),
      !this._replaceWanted && replace,
      el("section", { className: "card stack" }, el("h2", {}, t("Bring back devices")), steps,
        el("p", {}, t("Select the devices to bring back, then press “Check”. That only compares, nothing is written yet.")),
        this._opened.signed && el("p", { className: "muted" }, t("Genuine: signed by your Home Assistant and unchanged.")),
        !this._target && !this._comparing && this._note("warn",
          el("p", {}, t("No comparison: the gateway of this backup is not set up here, so the page cannot tell which devices are missing.")),
          this._loaded.length > 0 && el("p", {}, t("To compare with another gateway and write back to it, choose it below."))),
        ...this._compareState(),
        this._gatewaySelect(this._target, (value) => this._compareWith(value), this._target !== this._opened.source),
        devices.length > 8 && this._search,
        el("div", { className: "list" }, ...this._rows),
        this._fold("summary", t("More about this backup"), el("ul", {}, ...summary.map((line) => el("li", {}, line))))),
      el("div", { className: "foot" }, this._chosenText, this._checkButton),
    ];
  }

  /** Kept out of Home Assistant's storage: it only exists while the dialog is open. */
  _emergencySheet(button, id, password) {
    const place = this._selected;
    button.disabled = true;
    return this._run(async () => {
      const file = new URL(`opus-emergency-sheet.js${new URL(import.meta.url).search}`, import.meta.url);
      const [{ sheetFrame, printSheet }, sheet] = await Promise.all([import(file.href),
        this._ws("gateway_sheet", { backup_id: id, password })]).finally(() => { button.disabled = false; });
      // Closed meanwhile, or another dialog was opened.
      if (this._selected !== place || (place === id && !this._opened) || this._dialog.open) return;
      const frame = sheetFrame(sheet);
      this._show(t("Emergency sheet"), [frame,
        el("p", { className: "muted" }, t("If printing does nothing, open this page in the browser of a computer."))],
      this._button(t("Close"), () => this._dialog.close(), { plain: true }),
      this._button(t("Print or save as PDF"), () => printSheet(frame), { primary: true, name: "mdi:printer" }));
    });
  }

  /** The file is made for this download and not stored in Home Assistant. */
  _deviceList(button) {
    const id = this._selected;
    button.disabled = true;
    return this._run(async () => {
      const file = await this._ws("gateway_csv", { backup_id: id, password: this._password })
        .finally(() => { button.disabled = false; });
      if (this._selected !== id || !this._opened) return;
      const href = URL.createObjectURL(new Blob([file.content], { type: "text/csv;charset=utf-8" }));
      const link = el("a", { href, download: file.name });
      this.shadowRoot.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(href), 60000);
    });
  }

  _replaceDialog() {
    const id = this._selected;
    return this._run(async () => {
      const file = new URL(`opus-backup-replace.js${new URL(import.meta.url).search}`, import.meta.url);
      const { GERMAN: texts, replaceDialog } = await import(file.href);
      Object.assign(GERMAN, texts);
      // Closed meanwhile, or another dialog was opened.
      if (this._selected !== id || !this._opened || this._dialog.open) return;
      replaceDialog(this, { el, t, placed });
    });
  }

  _checkDevices(devices) {
    return this._run(() => this._ws("gateway_check", {
      backup_id: this._selected, entry_id: this._target, password: this._password, devices }));
  }

  /** What has not arrived yet when these devices were brought back. */
  _openDevices(missing) {
    const has = (list, id) => list.some((gateway) => gateway.entry_id === id);
    const names = { name: "Name", settings: t("Settings"), links: t("links") };
    // By gateway. One that is gone stands for the same one, added again.
    const open = Object.entries(this._info.open?.[this._selected] || {});
    const devices = this._opened.devices.map((device) => {
      const own = open.filter(([, parts]) => parts[device.id]);
      return { device, parts: Object.keys(names).filter((part) => own.some(([, parts]) => parts[device.id].includes(part))),
        here: this._target && !missing.includes(device) && own.some(([id]) => id === this._target || !has(this._info.gateways, id)) };
    }).filter(({ parts }) => parts.length);
    const here = devices.filter((entry) => entry.here).map(({ device }) => device.id);
    return devices.length > 0 && el("section", { className: "card stack" },
      el("div", { className: "head" }, badge("mdi:progress-wrench", "warn"),
        el("div", { className: "tight" }, el("h2", {}, t("Not confirmed yet")),
          el("p", { className: "muted" }, t(this._openText(this._opened.undo)), " ", t("The page can look what is really still missing. Nothing is written for that.")))),
      el("div", { className: "list" }, ...devices.map(({ device, parts }) => el("div", { className: "head" },
        el("div", { className: "tight" }, el("span", {}, placed(device)),
          el("span", { className: "muted" }, parts.map((part) => names[part]).join(", "))),
        this._iconButton("mdi:close", t("Do not remind me again: {name}", { name: placed(device) }), () => this._run(async () => {
          await this._ws("open_forget", { backup_id: this._selected, devices: [device.id] });
          await this._refresh();
        }), this._busy)))),
      here.length > 0 && el("div", {}, this._button(t("See what is missing"), () => this._checkDevices(here),
        { disabled: this._busy, name: "mdi:magnify" })));
  }

  _device(device, missing) {
    const mark = el("input", { type: "checkbox", checked: this._chosen.has(device.id),
      disabled: missing || this._busy || !this._target, onchange: () => {
        if (mark.checked) this._chosen.add(device.id);
        else this._chosen.delete(device.id);
        this._filter();
      } });
    mark.setAttribute("aria-label", t("Select {name}", { name: placed(device) }));
    // Links are wireless buttons and sensors. The rocker on the device itself is
    // part of its settings, so "0" would only confuse.
    // Name and room as saved come first: they are what is set again by hand.
    const here = [device.ha_name !== device.name && device.ha_name, device.ha_area !== device.location && device.ha_area].filter(Boolean);
    const facts = [device.location, here.length > 0 && t("in Home Assistant: {name}", { name: here.join(", ") }),
      device.parameters > 0 && count(device.parameters, "setting", "settings"),
      device.links > 0 && count(device.links, "wireless button or sensor", "wireless buttons or sensors"), device.id];
    const row = el("label", { className: `device${missing ? " missing" : ""}` }, mark,
      el("span", { className: "tight" }, el("span", {}, device.name || device.id),
        el("span", { className: "muted" }, facts.filter(Boolean).join(" · "))),
      missing && el("span", { className: "tag" }, t("missing")));
    const box = el("div", {}, row, ...device.notes.map((note) => el("p", { className: "muted" }, note)), this._values(device));
    box.dataset.text = [device.name, device.location, ...here, device.id].filter(Boolean).join(" ").toLowerCase();
    return box;
  }

  /** What was saved, for everything that has to be set by hand. */
  _values(device) {
    const { settings, inbound, outbound } = device.values;
    const lists = [[t("Settings"), settings], [t("Wireless buttons and sensors"), inbound], [t("Reports to"), outbound]]
      .filter(([, lines]) => lines.length);
    return lists.length > 0 && this._fold(`values-${device.id}`, t("Saved values"), ...lists.map(([title, lines]) =>
      el("div", { className: "tight" }, el("h3", {}, title), el("ul", {}, ...lines.map((line) => el("li", {}, line))))));
  }

  /** Apply the search and the number of chosen devices without rendering. */
  _filter() {
    if (!this._opened || !this._rows) return;
    const text = this._search.value.trim().toLowerCase();
    for (const row of this._rows) row.hidden = !row.dataset.text.includes(text);
    this._chosenText.textContent = this._chosen.size
      ? t("{devices} selected", { devices: count(this._chosen.size, "device", "devices") }) : t("Select a device first");
    this._checkButton.disabled = this._busy || !this._target || !this._chosen.size;
  }

  _gatewayResult(job, undo = false, same = t("Already matches the backup."),
    openHint = t("What could not be read is not written. If the device was only out of radio reach, that can change within hours. The page remembers it: check again later.")) {
    const { devices, missing, replace, home } = job.result;
    const check = job.kind.endsWith("_check");
    const list = (title, lines) => lines.length > 0 && el("div", { className: "tight" },
      el("p", { className: "muted" }, title), el("ul", { style: "padding-left: 20px" }, ...lines.map((line) => el("li", {}, line))));
    const open = devices.filter((device) => device.open?.length);
    return [
      replace && el("div", { className: "tight" }, el("p", {}, t("Old device: {name}", { name: replace.old })),
        el("p", {}, t("Replacement: {name}", { name: replace.new }))),
      ...(replace?.notes || []).map((note) => this._note("warn", note)),
      ...missing.map((name) => this._note("warn", t("{name} is missing on the gateway. Learn the device in first.", { name }))),
      ...devices.map((device) => this._deviceResult(device, check, undo ? t("There is nothing to undo.") : same)),
      home && this._homeResult(home, list, undo),
      !check && !replace && job.kind === "gateway_restore" && this._info.open?.[job.backup_id] && devices.some((device) => device.errors.length) && this._note("info",
        t("What has not arrived is remembered with this backup under “Not confirmed yet”, also after a restart. You can check and write it again there.")),
      open.some((device) => !device.wrong_code) && this._note("info", replace ? t("What could not be read is not written. Replace the same devices again later: only what is missing is written then.")
        : openHint),
      ...open.filter((device) => device.wrong_code).map((device) =>
        this._note("warn", t("What could not be read is not written. The gateway lists a wrong secure code for {name}, so waiting will probably not help.", { name: device.title || device.name }))),
      replace && !check && (devices.some((device) => device.changes.length) || home?.moved) &&
        this._note("info", t("Make a new gateway backup now: this one still holds the old device.")),
    ].filter(Boolean);
  }

  /** What goes from one device to the other in Home Assistant. */
  _homeResult(home, list, undo) {
    const { kept, dropped, manual, blocked, error, done } = home;
    // Often twenty or more for each device.
    const fold = (key, title, lines) => lines.length > 0 && this._fold(key, t(title, { count: lines.length }),
      el("ul", { style: "padding-left: 20px" }, ...lines.map((line) => el("li", {}, line))));
    // Everything has stayed as it was.
    const failed = home.moved === false;
    if (!kept.length && !blocked.length && !done) return null;
    return el("div", { className: "tight" },
      el("h3", {}, t(undo ? "Home Assistant: the old device gets its entities back" : "Home Assistant: the replacement goes on with the entities of the old device")),
      !failed && fold("home-kept", "{count} entity IDs stay as they are, with name, area, history and automations", kept),
      !failed && fold("home-dropped", "{count} entities made for the other device in the meantime go", dropped),
      !failed && list(t("You do this yourself:"), manual),
      list(t("Not taken over yet:"), blocked),
      error && this._note("bad", error),
      done && this._note("good", t("The entities were already taken over.")));
  }

  /** One device of a check or of what was written, with the state it is in. */
  _deviceResult(device, check, same) {
    const { changes, manual, errors, open = [], values = [], notes = [] } = device;
    const [tone, state] = errors.length ? ["bad", check ? "Not possible" : "Not everything worked"]
      : open.length ? ["warn", "Not confirmed yet"]
      : changes.length ? (check ? ["", "Ready"] : ["good", "Confirmed"])
      : manual.length ? ["warn", "By hand"] : ["good", "Matches"];
    const row = (line) => {
      const value = values.find((entry) => entry.text === line);
      if (!value) return el("li", {}, line);
      return el("li", { className: "value" }, el("span", { className: "muted" }, value.name),
        el("span", {}, el("span", { className: "muted" }, value.before), " → ", el("strong", {}, value.after),
          value.note && el("span", { className: "muted" }, ` ${value.note}`)));
    };
    const list = (title, lines) => lines.length > 0 && el("div", { className: "tight" },
      el("p", { className: "muted" }, title), el("ul", { className: "values" }, ...lines.map(row)));
    return el("div", { className: "result" },
      el("div", { className: "head" },
        el("div", { className: "tight" }, el("h3", {}, device.title || device.name),
          device.place && el("p", { className: "muted" }, device.place)),
        el("span", { className: `tag ${tone || "info"}` }, t(state))),
      list(check ? t("This would be written:") : t("Written and read back:"), changes),
      check && notes.length > 0 && this._note("warn", ...notes.map((line) => el("p", {}, line))),
      list(t("Not written, because it could not be read:"), open),
      list(t("You do this yourself:"), manual),
      errors.length > 0 && this._note("bad", ...errors.map((line) => el("p", {}, line))),
      !errors.length && !changes.length && !manual.length && !open.length &&
        el("p", { className: "muted" }, same));
  }
};
