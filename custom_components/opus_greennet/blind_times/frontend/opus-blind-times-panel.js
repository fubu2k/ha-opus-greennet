/**
 * The page "Calibrate a blind" of the Opus GreenNet integration.
 *
 * Plain custom element without build step or external code. Everything that
 * comes from the gateway is set as text, never as HTML. What happens is
 * decided in measuring.py; this page only shows its state and sends the taps.
 */

const COMMAND = "opus_greennet/blind_times";
const RETRY_MS = 3000;
// A tap that comes just after the motor's own report must not press what stands there now.
const LATE_TAP_MS = 1200;
// About how long a Becker motor needs, for the picture only.
const BECKER_RUN_SECONDS = 20;
const TRAVEL = "verticalMovementTime";
const HOLDING = "maxHoldingTime";

const TEXTS = {
  en: {
    intro: "You start each run and tap as soon as the blind has arrived, unless its motor reports that itself. Stay where you can see it.",
    heading: "Calibrate a blind",
    back: "Back",
    stepper: ["Prepare", "Close", "Open", "Save"],
    changes: "Changed for the measuring",
    limit_summary: "Longest time for one run: {limit}",
    before: "was {old}",
    new_time: "New travel time",
    failed: "The page lost its connection. It tries again by itself.",
    starting: "Home Assistant is still connecting to the gateway …",
    none: "The gateway has no blinds.",
    no_time: "No travel time yet",
    in_ha: "Home Assistant cannot read a travel time from this motor. The result is kept in Home Assistant only, nothing is written to the motor.",
    measure: "Measure",
    to_settings: "Open settings",
    problems: {
      not_writable: "Home Assistant cannot change the travel time of this type of blind.",
      not_read: "The travel time is not known yet. Press Read settings on the page of the device first.",
      not_restored: "The earlier values have to be put back first, see above.",
      unavailable: "The blind cannot be reached at the moment.",
      write_access: "Turn on write access first: Settings > Devices & services > Opus GreenNet Bridge > Configure > Write access to device settings.",
      blocked: "The blind is blocked, for example by a wind alarm or an open door.",
    },
    prepare: "Before you start",
    prepare_raise: "The stored travel time is raised for the measuring, otherwise a run ends early. If you cancel or something goes wrong, the earlier values come back.",
    prepare_free: "The blind makes two or three full runs. Nothing may be in its way, and do not lock yourself out.",
    prepare_others: "Leave its wall switch alone meanwhile. Automations can move it too.",
    slats: "Only the travel time is measured. The turning time of the slats stays as it is.",
    limit: "Longest time for one run (seconds)",
    limit_hint: "After this time every run ends by itself. It has to be clearly longer than the blind needs.",
    travel: "Travel time", holding: "Maximum holding time",
    begin_blind: "Yes, raise it and start",
    begin_ha: "Start",
    back: "Back",
    steps: {
      extending: "Raising the travel time …", extended: "Travel time raised to",
      up: "Opening", down: "Closing",
    },
    phase: {
      extending: ["Preparing the blind …", "Reading the stored times and raising them. The blind does not move. This can take a minute."],
      saving: ["Saving …", "Writing the new time and reading it back. This can take a minute."],
      restoring: ["Putting the earlier values back …", "This can take a minute."],
      stopping: ["Stopping …", ""],
      settling: ["Got it.", "The blind ends the run by its own clock now. Please wait {seconds} s."],
    },
    ready_unknown: ["Open the blind fully first", "The measuring starts at the top."],
    ready_top: ["The blind is at the top", "Press the button and watch the blind. Tap as soon as it has arrived at the bottom."],
    ready_bottom: ["The blind is at the bottom", "Press the button and watch the blind. Tap as soon as it has arrived at the top."],
    open_fully: "Open fully", at_top: "It is fully open already",
    run_down: "Close and measure", run_up: "Open and measure",
    running: { up: "The blind opens …", down: "The blind closes …" },
    running_text: "Tap in the moment it stops at the end.",
    ready_reports: "Press the button and watch the blind. This motor reports by itself when it has arrived.",
    running_reports: "This goes on by itself as soon as the motor reports its arrival. If nothing happens although it stands still, tap here.",
    sending: "Sending the command …",
    arrived: { up: "Now it is fully open", down: "Now it is fully closed" },
    stop: "Stop",
    cancel: "Cancel measuring",
    cancel_blind: "Cancel and put the earlier values back",
    result_text: "The longer of both times plus {extra} s.",
    result_differ: "Both directions differ a lot. If you tapped too late once, measure again.",
    save: "Yes, save the new value", save_ha: "Yes, save in Home Assistant",
    again: "Measure again",
    notices: {
      stopped: "The blind was stopped. Open it fully again to go on.",
      no_tap: "The longest time was over before you tapped, so the blind was stopped. If it had not arrived yet, cancel and choose a longer time.",
      run_failed: "The blind did not confirm the command and was stopped to be safe.",
      stop_failed: "The blind did not confirm the stop. Use its wall switch if it is still moving.",
      moved: "Home Assistant has moved the blind in the meantime, so it was not stopped. This run was not counted.",
      sent_late: "The command was sent late, so this run was not counted. Measure this direction again.",
      not_full: "The blind did not start at its end, so this run was not counted. This direction is measured again.",
      save_failed: "The new value was not saved. Try again, or cancel to put the earlier values back.",
      changed: "Somebody changed a time of the blind in the meantime. That value stays.",
    },
    outcomes: {
      saved: ["The new travel time is saved", "good"],
      cancelled: ["Measuring cancelled", "info"],
      idle: ["Nothing was pressed for 10 minutes, so the measuring was ended", "warn"],
      interrupted: ["The measuring was interrupted, because the gateway was reloaded or Home Assistant stopped", "warn"],
      extend_failed: ["The travel time could not be raised", "bad"],
      not_read: ["The blind did not tell its stored times", "bad"],
      limit_too_short: ["The blind has a longer time stored than was shown. Start again with a longer time", "warn"],
      disk: ["Home Assistant could not write to its disk, so the blind was left as it is", "bad"],
    },
    put_back: "The earlier values are stored on the blind again.",
    unchanged: "Nothing was changed.",
    saved_blind: "Read back from the blind:",
    saved_ha: "Stored in Home Assistant:",
    done: "Done",
    pending: "The travel time of {name} is still raised",
    pending_text: "The earlier values could not be put back: {values}. Home Assistant tries again by itself a few times and at its next start.",
    restore: "Put back now", forget: "Keep as it is",
    forget_confirm: "Really keep the raised values?",
    errors: {
      busy: "Another blind is being measured.",
      backup_running: "Something is running on the Backup tab. Wait until it has finished.",
      limit_too_short: "This time is too short. It has to be at least 5 seconds longer than the stored one.",
      too_early: "That was too fast. Tap when the blind has arrived.",
      other_session: "This measuring has ended.",
      not_now: "That is not possible right now.",
      disk: "Home Assistant cannot write to its disk.",
      restore_failed: "The blind did not take the earlier values. Try again later.",
      other: "That did not work. Please try again.",
    },
    seconds: "{value} s",
  },
  de: {
    intro: "Du startest jede Fahrt und tippst, sobald die Jalousie angekommen ist, außer der Motor meldet das selbst. Bleib so stehen, dass du sie siehst.",
    heading: "Jalousie einmessen",
    back: "Zurück",
    stepper: ["Vorbereiten", "Runterfahren", "Hochfahren", "Speichern"],
    changes: "Das wird für die Messung geändert",
    limit_summary: "Höchstdauer einer Fahrt: {limit}",
    before: "bisher {old}",
    new_time: "Neue Fahrzeit",
    failed: "Die Verbindung ist weg. Die Seite versucht es von selbst wieder.",
    starting: "Home Assistant verbindet sich noch mit dem Gateway …",
    none: "Das Gateway hat keine Jalousien.",
    no_time: "Noch keine Fahrzeit",
    in_ha: "Von diesem Motor kann Home Assistant keine Fahrzeit lesen. Das Ergebnis bleibt nur in Home Assistant, am Motor wird nichts geändert.",
    measure: "Einmessen",
    to_settings: "Einstellungen öffnen",
    problems: {
      not_writable: "Bei diesem Jalousie-Typ kann Home Assistant die Fahrzeit nicht ändern.",
      not_read: "Die Fahrzeit ist noch nicht bekannt. Drücke zuerst auf der Seite des Geräts auf Einstellungen lesen.",
      not_restored: "Zuerst müssen die früheren Werte zurück, siehe oben.",
      unavailable: "Die Jalousie ist gerade nicht erreichbar.",
      write_access: "Schalte zuerst den Schreibzugriff ein: Einstellungen > Geräte & Dienste > Opus GreenNet Bridge > Konfigurieren > Schreibzugriff auf Geräteeinstellungen.",
      blocked: "Die Jalousie ist gesperrt, zum Beispiel durch Windalarm oder eine offene Tür.",
    },
    prepare: "Bevor es losgeht",
    prepare_raise: "Zum Messen wird die gespeicherte Fahrzeit verlängert, sonst endet die Fahrt zu früh. Bei Abbruch oder Fehler kommen die früheren Werte zurück.",
    prepare_free: "Die Jalousie fährt zwei- bis dreimal ganz durch. Nichts darf im Weg sein, und sperr dich nicht aus.",
    prepare_others: "Lass so lange den Taster an der Wand in Ruhe. Auch Automationen können sie bewegen.",
    slats: "Gemessen wird nur die Fahrzeit. Die Wendezeit der Lamellen bleibt, wie sie ist.",
    limit: "Höchstdauer einer Fahrt (Sekunden)",
    limit_hint: "Nach dieser Zeit endet jede Fahrt von selbst. Sie muss deutlich länger sein, als die Jalousie braucht.",
    travel: "Fahrzeit", holding: "Maximale Haltezeit",
    begin_blind: "Ja, verlängern und starten",
    begin_ha: "Starten",
    back: "Zurück",
    steps: {
      extending: "Fahrzeit wird verlängert …", extended: "Fahrzeit verlängert auf",
      up: "Hochfahren", down: "Runterfahren",
    },
    phase: {
      extending: ["Die Jalousie wird vorbereitet …", "Die gespeicherten Zeiten werden gelesen und verlängert. Die Jalousie bewegt sich nicht. Das kann eine Minute dauern."],
      saving: ["Wird gespeichert …", "Die neue Zeit wird geschrieben und zur Kontrolle zurückgelesen. Das kann eine Minute dauern."],
      restoring: ["Die früheren Werte kommen zurück …", "Das kann eine Minute dauern."],
      stopping: ["Wird gestoppt …", ""],
      settling: ["Notiert.", "Die Jalousie beendet die Fahrt jetzt nach ihrer eigenen Uhr. Bitte warte noch {seconds} s."],
    },
    ready_unknown: ["Fahre die Jalousie zuerst ganz hoch", "Die Messung beginnt oben."],
    ready_top: ["Die Jalousie ist oben", "Drücke den Knopf und schau hin. Tippe, sobald sie ganz unten ist."],
    ready_bottom: ["Die Jalousie ist unten", "Drücke den Knopf und schau hin. Tippe, sobald sie ganz oben ist."],
    open_fully: "Ganz hochfahren", at_top: "Sie ist schon ganz oben",
    run_down: "Runterfahren und messen", run_up: "Hochfahren und messen",
    running: { up: "Die Jalousie fährt hoch …", down: "Die Jalousie fährt runter …" },
    running_text: "Tippe in dem Moment, in dem sie am Ende stehen bleibt.",
    ready_reports: "Drücke den Knopf und schau hin. Dieser Motor meldet selbst, wenn er angekommen ist.",
    running_reports: "Sobald der Motor seine Ankunft meldet, geht es von selbst weiter. Passiert nichts, obwohl sie steht, tippe hier.",
    sending: "Der Befehl wird gesendet …",
    arrived: { up: "Jetzt ganz oben", down: "Jetzt ganz unten" },
    stop: "Stopp",
    cancel: "Messung abbrechen",
    cancel_blind: "Abbrechen und frühere Werte zurückschreiben",
    result_text: "Die längere der beiden Zeiten plus {extra} s Zuschlag.",
    result_differ: "Die beiden Richtungen liegen weit auseinander. Hast du einmal zu spät getippt, miss noch einmal.",
    save: "Ja, neuen Wert speichern", save_ha: "Ja, in Home Assistant speichern",
    again: "Noch einmal messen",
    notices: {
      stopped: "Die Jalousie wurde gestoppt. Fahre sie wieder ganz hoch, um weiterzumachen.",
      no_tap: "Die Höchstdauer war vorbei, bevor du getippt hast. Die Jalousie wurde gestoppt. War sie noch nicht am Ende, brich ab und wähle eine längere Zeit.",
      run_failed: "Die Jalousie hat den Befehl nicht bestätigt und wurde zur Sicherheit gestoppt.",
      stop_failed: "Die Jalousie hat den Stopp nicht bestätigt. Nimm den Taster an der Wand, falls sie noch fährt.",
      moved: "Home Assistant hat die Jalousie inzwischen anders gefahren, deshalb wurde sie nicht gestoppt. Diese Fahrt zählt nicht.",
      sent_late: "Der Befehl ging verspätet raus, deshalb zählt diese Fahrt nicht. Miss diese Richtung noch einmal.",
      not_full: "Die Jalousie stand vor der Fahrt nicht ganz am Ende, deshalb zählt diese Fahrt nicht. Diese Richtung wird noch einmal gemessen.",
      save_failed: "Der neue Wert wurde nicht gespeichert. Versuch es noch einmal, oder brich ab, dann kommen die früheren Werte zurück.",
      changed: "Jemand hat zwischendurch eine Zeit der Jalousie geändert. Dieser Wert bleibt.",
    },
    outcomes: {
      saved: ["Die neue Fahrzeit ist gespeichert", "good"],
      cancelled: ["Messung abgebrochen", "info"],
      idle: ["10 Minuten lang wurde nichts gedrückt, deshalb wurde die Messung beendet", "warn"],
      interrupted: ["Die Messung wurde unterbrochen, weil das Gateway neu geladen oder Home Assistant beendet wurde", "warn"],
      extend_failed: ["Die Fahrzeit ließ sich nicht verlängern", "bad"],
      not_read: ["Die Jalousie hat ihre gespeicherten Zeiten nicht genannt", "bad"],
      limit_too_short: ["In der Jalousie ist eine längere Zeit gespeichert als angezeigt. Starte noch einmal mit einer längeren Höchstdauer", "warn"],
      disk: ["Home Assistant konnte nicht auf seinen Speicher schreiben, deshalb blieb die Jalousie unverändert", "bad"],
    },
    put_back: "In der Jalousie stehen wieder die früheren Werte.",
    unchanged: "Es wurde nichts geändert.",
    saved_blind: "Aus der Jalousie zurückgelesen:",
    saved_ha: "In Home Assistant gespeichert:",
    done: "Fertig",
    pending: "Die Fahrzeit von {name} ist noch verlängert",
    pending_text: "Die früheren Werte ließen sich nicht zurückschreiben: {values}. Home Assistant versucht es noch ein paar Mal von selbst und beim nächsten Start.",
    restore: "Jetzt zurückschreiben", forget: "So lassen",
    forget_confirm: "Die verlängerten Werte wirklich behalten?",
    errors: {
      busy: "Es wird gerade eine andere Jalousie eingemessen.",
      backup_running: "Im Reiter „Sicherung“ läuft gerade ein Vorgang. Warte, bis er fertig ist.",
      limit_too_short: "Diese Zeit ist zu kurz. Sie muss mindestens 5 Sekunden länger sein als die gespeicherte.",
      too_early: "Das war zu schnell. Tippe, wenn die Jalousie angekommen ist.",
      other_session: "Diese Messung ist schon beendet.",
      not_now: "Das geht gerade nicht.",
      disk: "Home Assistant kann nicht auf seinen Speicher schreiben.",
      restore_failed: "Die Jalousie hat die früheren Werte nicht angenommen. Versuch es später noch einmal.",
      other: "Das hat nicht geklappt. Bitte versuch es noch einmal.",
    },
    seconds: "{value} s",
  },
};

const ICONS = { good: "mdi:check-circle", warn: "mdi:alert", bad: "mdi:alert-circle", info: "mdi:information",
  blind: "mdi:roller-shade", runs: "mdi:swap-vertical-bold", wall: "mdi:gesture-tap-button", back: "mdi:backup-restore",
  stop: "mdi:stop", done: "mdi:check", up: "mdi:arrow-up-bold", down: "mdi:arrow-down-bold" };

const STYLE = `
  /* Animations can be switched off on the start page. */
  :host([calm]) *, :host([calm]) *::before, :host([calm]) *::after { transition: none !important; animation: none !important; scroll-behavior: auto !important; }
  :host { display: block; min-height: 100vh; min-height: 100dvh; background: var(--primary-background-color);
    color: var(--primary-text-color); font-family: var(--ha-font-family-body, Roboto, sans-serif);
    --good: var(--success-color, #43a047); --warn: var(--warning-color, #ffa600);
    --bad: var(--error-color, #db4437); --info: var(--primary-color);
    --tint: color-mix(in srgb, var(--primary-color) 12%, transparent); }
  * { box-sizing: border-box; }
  [hidden] { display: none !important; }
  .bar { position: sticky; top: 0; z-index: 2; display: flex; align-items: center; gap: 4px;
    height: var(--header-height, 56px); padding: 0 12px; font-size: 20px;
    background: var(--app-header-background-color, var(--primary-color));
    color: var(--app-header-text-color, #fff); }
  .bar .back { flex: none; display: grid; place-items: center; width: 44px; height: 44px; min-height: 0; padding: 0; border: 0; border-radius: 50%;
    background: transparent; color: inherit; cursor: pointer; }
  .bar .title { flex: 1; min-width: 0; padding-left: 4px; overflow: hidden; text-overflow: ellipsis;
    white-space: nowrap; }
  main { max-width: 760px; margin: 0 auto; padding: 24px 16px 48px; display: grid; gap: 16px;
    grid-template-columns: minmax(0, 1fr); }
  h1, h2, h3, p, ul, ol { margin: 0; padding: 0; list-style: none; }
  h1 { font-size: var(--opus-title-size, 22px); font-weight: 500; line-height: 1.3; }
  h2 { font-size: 22px; font-weight: 500; line-height: 1.3; }
  h3 { font-size: 15px; font-weight: 500; color: var(--secondary-text-color); }
  p, li { line-height: 1.5; overflow-wrap: anywhere; }
  .muted { color: var(--secondary-text-color); font-size: 14px; }
  .card { background: var(--card-background-color); border: 1px solid var(--divider-color);
    border-radius: var(--opus-card-radius, 20px); padding: 20px; }
  .stack { display: grid; gap: 16px; grid-template-columns: minmax(0, 1fr); }
  .tight { display: grid; gap: 2px; min-width: 0; flex: 1 1 200px; }
  .row { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; }
  .name { font-size: 17px; font-weight: 500; overflow-wrap: anywhere; }
  .value { font-weight: 600; color: var(--primary-color); }
  button, input { font: inherit; color: inherit; }
  button { cursor: pointer; min-height: var(--opus-control-height, 44px); padding: 0 24px; border: 0; border-radius: 24px; font-weight: 500;
    background: var(--tint); display: inline-flex; align-items: center; justify-content: center; gap: 8px; }
  button:disabled { opacity: .5; cursor: default; }
  button:focus-visible, input:focus-visible, summary:focus-visible { outline: 2px solid var(--primary-color);
    outline-offset: 2px; }
  button.primary { background: color-mix(in srgb, var(--primary-color) 82%, #000); color: var(--text-primary-color, #fff); }
  button.plain { background: transparent; color: var(--secondary-text-color); }
  button.big { width: 100%; min-height: 88px; border-radius: 20px; font-size: 22px; }
  .stop { position: sticky; bottom: 12px; z-index: 1; width: 100%; min-height: 60px; border-radius: 20px;
    font-size: 20px; background: var(--card-background-color); color: var(--bad); border: 2px solid var(--bad); }
  .stop.moving { background: var(--bad); color: #fff; box-shadow: 0 4px 16px rgba(0, 0, 0, .25); }

  /* A blind in the list. */
  .blind-row { display: flex; flex-wrap: wrap; gap: 16px; align-items: center; }
  .badge { flex: none; width: 48px; height: 48px; border-radius: 50%; display: grid; place-items: center;
    background: var(--tint); color: var(--primary-color); }
  .chip { display: inline-block; padding: 2px 10px; border-radius: 12px; font-size: 14px; font-weight: 500;
    background: var(--tint); }
  .chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 6px; }

  /* Where the measuring is. */
  .stepper { display: flex; }
  .stepper li { flex: 1 1 0; min-width: 0; display: grid; justify-items: center; gap: 6px; position: relative;
    font-size: 13px; text-align: center; color: var(--secondary-text-color); line-height: 1.2; }
  .stepper li::before { content: ""; position: absolute; top: 15px; right: 50%; width: 100%; height: 2px;
    background: var(--divider-color); }
  .stepper li:first-child::before { display: none; }
  .stepper .dot { position: relative; width: 32px; height: 32px; border-radius: 50%; display: grid;
    place-items: center; font-weight: 600; background: var(--card-background-color);
    border: 2px solid var(--divider-color); --mdc-icon-size: 20px; }
  .stepper .done::before, .stepper .now::before { background: var(--good); }
  .stepper .done .dot { background: var(--good); border-color: var(--good); color: #fff; }
  .stepper .now { color: var(--primary-text-color); font-weight: 500; }
  .stepper .now .dot { background: var(--primary-color); border-color: var(--primary-color);
    color: var(--text-primary-color, #fff); }

  /* The step with the picture of the blind. */
  .stage { display: flex; flex-wrap: wrap; gap: 24px; align-items: center; }
  .stage > .stack { flex: 1 1 280px; min-width: 0; }
  .window { flex: none; position: relative; width: 112px; height: 136px; margin: 0 auto; border-radius: 8px;
    border: 5px solid var(--secondary-text-color); overflow: hidden;
    background: linear-gradient(color-mix(in srgb, var(--primary-color) 30%, transparent),
      color-mix(in srgb, var(--primary-color) 8%, transparent)); }
  .window::after { content: ""; position: absolute; inset: 0 calc(50% - 2px); background: var(--secondary-text-color);
    opacity: .5; }
  .shade { position: absolute; z-index: 1; left: 0; right: 0; top: 0; height: var(--to);
    border-bottom: 4px solid var(--secondary-text-color);
    background: repeating-linear-gradient(transparent 0 7px, var(--divider-color) 7px 9px)
      var(--card-background-color, #fff); }
  .shade.moving { animation: travel var(--time) linear var(--since) both; }
  .window.unknown .shade { opacity: .75; }
  .window .mark { position: absolute; z-index: 2; top: calc(50% - 22px); left: calc(50% - 22px); width: 44px;
    height: 44px; border-radius: 50%; display: grid; place-items: center; font-size: 28px; font-weight: 600;
    background: var(--card-background-color, #fff); color: var(--secondary-text-color);
    border: 2px solid var(--secondary-text-color); }
  @keyframes travel { from { height: var(--from); } to { height: var(--to); } }
  @media (prefers-reduced-motion: reduce) { .shade.moving { animation: none; height: 55%; } }
  .clock { font-size: 44px; font-weight: 300; line-height: 1; font-variant-numeric: tabular-nums; }

  /* The two measured times. */
  .tiles { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
  .tile { display: grid; gap: 2px; padding: 12px 16px; border-radius: 14px; border: 1px solid var(--divider-color);
    background: var(--card-background-color); }
  .tile .label { display: flex; align-items: center; gap: 6px; font-size: 14px; color: var(--secondary-text-color);
    --mdc-icon-size: 18px; }
  .tile .number { font-size: 22px; font-weight: 500; font-variant-numeric: tabular-nums; }
  .tile.good { border-color: var(--good); background: color-mix(in srgb, var(--good) 8%, transparent); }
  .tile.now { border-color: var(--primary-color); background: var(--tint); }
  .tile.open .number { color: var(--secondary-text-color); }

  /* Old and new values. */
  .changes { display: grid; gap: 8px; padding: 14px 16px; border-radius: 14px; background: var(--tint); }
  .changes li { display: flex; flex-wrap: wrap; gap: 4px 12px; justify-content: space-between; }
  .result { display: grid; gap: 2px; }
  .result .number { font-size: 44px; font-weight: 300; line-height: 1.1; color: var(--primary-color);
    font-variant-numeric: tabular-nums; }
  .checks { display: grid; gap: 12px; }
  .checks li { display: flex; gap: 12px; align-items: flex-start; }
  .checks ha-icon { flex: none; color: var(--primary-color); }
  details { border: 1px solid var(--divider-color); border-radius: 14px; padding: 0 16px; }
  summary { cursor: pointer; padding: 12px 0; color: var(--secondary-text-color); border-radius: 8px; }
  details > .stack { padding-bottom: 16px; gap: 8px; }
  input { width: 100%; max-width: 220px; min-height: 48px; padding: 0 16px; border-radius: 12px;
    border: 1px solid var(--divider-color); background: var(--primary-background-color); }
  label { display: grid; gap: 6px; }

  /* Like the logs of the backup page: a coloured edge says how it went. */
  .note { display: flex; gap: 12px; padding: 14px 16px; border-radius: 6px 14px 14px 6px; line-height: 1.5;
    border-left: 5px solid var(--tone); background: color-mix(in srgb, var(--tone) 10%, var(--card-background-color)); }
  .note > ha-icon { flex: none; color: var(--tone); }
  .note > div { min-width: 0; display: grid; gap: 6px; overflow-wrap: anywhere; flex: 1; }
  .good { --tone: var(--good); } .warn { --tone: var(--warn); } .bad { --tone: var(--bad); }
  .info { --tone: var(--info); }
  @media (max-width: 480px) {
    main { padding: 16px 12px 40px; }
    .card { padding: 16px; }
    .blind-row button { width: 100%; }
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

/** The arrow in the header that leads back to where the page was opened. */
function backButton(text, leave) {
  return el("button", { className: "back", type: "button", title: text, "aria-label": text, onclick: leave },
    el("ha-icon", { icon: "mdi:arrow-left", "aria-hidden": "true" }));
}

const icon = (name) => {
  const node = el("ha-icon", { icon: ICONS[name] });
  node.setAttribute("aria-hidden", "true");
  return node;
};
const note = (tone, ...children) => el("div", { className: `note ${tone}` }, icon(tone), el("div", {}, ...children));

class OpusBlindTimesPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._state = null;
    this._chosen = null;
    this._error = null;
    this._lost = false;
    this._sending = false;
    this._forget = null;
    this._connecting = 0;
    this._onReady = () => this._subscribe();
    this._onLost = () => {
      this._connecting += 1;
      this._unsubscribe = null;
      this._lost = true;
      this._render();
    };
  }

  set hass(hass) {
    this._hass = hass;
    const language = hass.locale?.language || hass.language || "";
    if (this._language !== language) {
      this._language = language;
      this._texts = /^de\b/i.test(language) ? TEXTS.de : TEXTS.en;
      this._build();
    }
    this._connect();
  }

  set narrow(narrow) {
    this._narrow = narrow;
  }

  connectedCallback() {
    this._ticker = setInterval(() => this._tick(), 200);
    this._connect();
  }

  disconnectedCallback() {
    clearInterval(this._ticker);
    clearTimeout(this._retry);
    this._connecting += 1;
    this._connection?.removeEventListener("ready", this._onReady);
    this._connection?.removeEventListener("disconnected", this._onLost);
    this._connection = null;
    this._unsubscribe?.();
    this._unsubscribe = null;
  }

  _connect() {
    if (!this._hass || !this.isConnected || this._connection === this._hass.connection) return;
    this._connection?.removeEventListener("ready", this._onReady);
    this._connection?.removeEventListener("disconnected", this._onLost);
    this._connection = this._hass.connection;
    this._connection.addEventListener("ready", this._onReady);
    this._connection.addEventListener("disconnected", this._onLost);
    this._subscribe();
  }

  /**
   * Follow the measuring. Home Assistant would subscribe again only once after a
   * restart, and at that moment the command does not exist yet: do it here.
   */
  async _subscribe() {
    clearTimeout(this._retry);
    const attempt = ++this._connecting;
    try {
      const unsubscribe = await this._connection.subscribeMessage((state) => {
        if (attempt !== this._connecting) return;
        this._lost = false;
        this._take(state);
      }, { type: `${COMMAND}/subscribe` }, { resubscribe: false });
      if (attempt !== this._connecting) {
        Promise.resolve(unsubscribe()).catch(() => {});
        return;
      }
      this._unsubscribe = unsubscribe;
      this._lost = false;
    } catch (err) {
      window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
      if (attempt !== this._connecting) return;
      // While Home Assistant starts, the command does not exist yet. What was
      // shown before is no longer true then.
      this._state = null;
      this._lost = err?.code !== "unknown_command";
      this._retry = setTimeout(() => this._subscribe(), RETRY_MS);
    }
    this._render();
  }

  _take(state) {
    const before = this._state?.session;
    this._state = state;
    this._received = performance.now();
    if (state.session) this._chosen = null;
    if (before?.phase !== state.session?.phase) this._error = null;
    if (before?.phase === "running" && state.session?.phase === "ready" && !this._sending) {
      this._lateTapUntil = performance.now() + LATE_TAP_MS;
    }
    this._render();
  }

  async _send(command, fields) {
    if (this._sending && fields.step !== "stop") return;
    if (performance.now() < this._lateTapUntil && fields.step !== "stop") return;
    // The pressed button is disabled or gone in a moment: keep the place.
    this._focusKey = this.shadowRoot.activeElement?.dataset?.key || this._focusKey;
    this._sending = true;
    this._error = null;
    this._render();
    try {
      await this._hass.connection.sendMessagePromise({ type: `${COMMAND}/${command}`, ...fields });
    } catch (err) {
      window.dispatchEvent(new CustomEvent("opus-page-error", { detail: err }));
      const texts = this._texts;
      // The motor's report was faster than the tap: nothing went wrong.
      const reported = fields.step === "arrived" && err?.code === "not_now" && this._state?.session?.phase === "ready";
      this._error = reported ? null : texts.errors[err?.code] || texts.problems[err?.code] || texts.errors.other;
    }
    this._sending = false;
    this._render();
  }

  _step(step) {
    return this._send("step", { session: this._state.session.number, step });
  }

  _fill(text, values) {
    return text.replace(/\{(\w+)\}/g, (whole, key) => (key in values ? String(values[key]) : whole));
  }

  _seconds(value) {
    if (value === undefined || value === null) return "?";
    const number = value.toLocaleString(this._texts === TEXTS.de ? this._language : "en", { maximumFractionDigits: 2 });
    return this._fill(this._texts.seconds, { value: number });
  }

  /** Back to where the page was opened; from a chosen blind first back to the list. */
  _leave() {
    if (this._chosen) {
      this._chosen = null;
      this._error = null;
      this._render();
      return;
    }
    window.history.pushState(null, "", this.pages?.from || this.pages?.url || "/");
    window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
  }

  _build() {
    this._main = el("main");
    this.shadowRoot.replaceChildren(
      el("style", { textContent: STYLE }),
      el("div", { className: "bar" }, backButton(this._texts.back, () => this._leave()),
        el("div", { className: "title", role: "heading", "aria-level": "1" }, this._texts.heading)),
      this._main,
    );
    this._render();
  }

  _button(text, action, className = "", key = "") {
    const button = el("button", { className, onclick: action }, text);
    button.disabled = this._sending;
    button.dataset.key = key || text;
    return button;
  }

  _render() {
    if (!this._main) return;
    const texts = this._texts;
    const focused = this.shadowRoot.activeElement?.dataset?.key || this._focusKey;
    const parts = [];
    if (this._lost) parts.push(note("bad", el("p", { role: "alert" }, texts.failed)));
    if (this._state) {
      const { session, pending } = this._state;
      const active = session && session.phase !== "done";
      if (!active) parts.push(...pending.map((item) => this._pending(item)));
      if (session) parts.push(...(active ? this._session(session) : [this._done(session)]));
      else if (this._chosen) parts.push(this._prepare());
      else parts.push(el("p", { className: "muted" }, texts.intro), ...this._blinds());
    } else if (!this._lost) {
      parts.push(el("p", { className: "muted" }, texts.starting));
    }
    // On top, where it is seen on a phone as well.
    if (this._error) parts.unshift(note("bad", el("p", { role: "alert" }, this._error)));
    this._main.replaceChildren(...parts);
    if (focused) {
      const usable = [...this._main.querySelectorAll("[data-key]")].filter((node) => !node.disabled);
      // The same button, else the next step of the measuring, so that the
      // keyboard does not lose its place during a run.
      const next = ["arrived", "run-down", "run-up", "save", "done", "stop"];
      const target = usable.find((node) => node.dataset.key === focused)
        || next.map((key) => usable.find((node) => node.dataset.key === key)).find(Boolean);
      target?.focus();
      if (!this._sending) this._focusKey = null;
    }
    this._tick();
  }

  /** Only the running numbers change between two states. */
  _tick() {
    const session = this._state?.session;
    if (!session || !this._clock?.isConnected) return;
    const passed = (performance.now() - this._received) / 1000;
    if (session.phase === "running") {
      const elapsed = Math.max(0, session.run.elapsed + passed);
      this._clock.textContent = this._seconds(Math.floor(elapsed));
    } else if (session.phase === "settling") {
      const left = Math.max(0, Math.ceil(session.remaining - passed));
      this._clock.textContent = this._fill(this._texts.phase.settling[1], { seconds: left });
    }
  }

  _blinds() {
    const texts = this._texts;
    const { blinds, starting } = this._state;
    if (!blinds.length) return [el("div", { className: "card" }, starting ? texts.starting : texts.none)];
    // What stops all of them is said once, with the way to change it.
    const shared = blinds.length > 1 && blinds.every((blind) => blind.problem === "write_access");
    const cards = blinds.map((blind) => {
      const title = blind.channels > 1 ? `${blind.name} (${blind.channel})` : blind.name;
      const measure = this._button(texts.measure, () => {
        this._chosen = { ...blind, title };
        this._limit = String(blind.limit);
        this._limitOpen = false;
        this._error = null;
        this._render();
        window.scrollTo(0, 0);
      }, "primary", `measure-${blind.entry_id}-${blind.device_id}-${blind.channel}`);
      measure.disabled = Boolean(blind.problem);
      measure.setAttribute("aria-label", `${texts.measure}: ${title}`);
      return el("div", { className: "card blind-row" },
        el("div", { className: "badge" }, icon("blind")),
        el("div", { className: "tight" },
          el("div", { className: "name" }, title),
          blind.room ? el("div", { className: "muted" }, blind.room) : null,
          this._stored(blind),
          blind.problem && !shared ? el("div", { className: "muted" }, texts.problems[blind.problem]) : null),
        shared ? null : measure);
    });
    if (!shared) return cards;
    return [note("warn", el("p", {}, texts.problems.write_access),
      el("div", {}, this._button(texts.to_settings, () => {
        window.history.pushState(null, "", "/config/integrations/integration/opus_greennet");
        window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
      }, "", "to-settings"))), ...cards];
  }

  _stored(blind) {
    const texts = this._texts;
    const chip = (text) => el("span", { className: "chip" }, text);
    if (blind.travel === null) return el("div", { className: "chips muted" }, texts.no_time);
    return el("div", { className: "chips" },
      chip(`${texts.travel} ${this._seconds(blind.travel)}`),
      blind.holding === null ? null : chip(`${texts.holding} ${this._seconds(blind.holding)}`));
  }

  /** Where the measuring is: preparing, closing, opening, saving. */
  _stepper(now) {
    const steps = this._texts.stepper.map((text, index) => {
      const state = index < now ? "done" : index === now ? "now" : "";
      const item = el("li", { className: state },
        el("span", { className: "dot" }, index < now ? icon("done") : String(index + 1)), text);
      if (index === now) item.setAttribute("aria-current", "step");
      return item;
    });
    return el("ol", { className: "stepper" }, ...steps);
  }

  _stepOf(session) {
    if (session.phase === "extending") return 0;
    if (session.new) return 3;
    if (session.measured.down !== undefined) return 2;
    if (session.position === "top" || (session.run?.full && session.run.direction === "down")) return 1;
    return 0;
  }

  /** A picture of the blind: where it is, and moving while it runs. */
  _picture(position, run = null, time = 0) {
    const ends = { top: 8, bottom: 100 };
    const shade = el("div", { className: "shade" });
    const set = (name, value) => shade.style.setProperty(name, value);
    const frame = el("div", { className: "window" }, shade);
    frame.setAttribute("aria-hidden", "true");
    if (run) {
      const down = run.direction === "down";
      const passed = (performance.now() - this._received) / 1000;
      set("--from", `${run.full ? ends[down ? "top" : "bottom"] : 55}%`);
      set("--to", `${ends[down ? "bottom" : "top"]}%`);
      set("--time", `${Math.max(1, time)}s`);
      set("--since", `${-Math.max(0, run.elapsed + passed)}s`);
      if (run.sent) shade.classList.add("moving");
      else set("--to", shade.style.getPropertyValue("--from"));
    } else if (position in ends) {
      set("--to", `${ends[position]}%`);
    } else {
      set("--to", "55%");
      frame.classList.add("unknown");
      frame.append(el("div", { className: "mark" }, "?"));
    }
    return frame;
  }

  _prepare() {
    const texts = this._texts;
    const blind = this._chosen;
    const onBlind = blind.kind === "blind";
    const input = el("input", { type: "number", inputMode: "numeric", min: 5, max: this._state.max_limit, step: 1,
      value: this._limit });
    input.dataset.key = "limit";
    const change = el("ul", { className: "changes" });
    const summary = el("summary");
    summary.dataset.key = "limit-summary";
    const show = () => {
      this._limit = input.value;
      const limit = Number(input.value);
      summary.textContent = this._fill(texts.limit_summary, { limit: this._seconds(limit) });
      const lines = [el("li", {}, el("h3", {}, texts.changes)), this._change(texts.travel, blind.travel, limit)];
      if (blind.holding !== null) {
        lines.push(this._change(texts.holding, blind.holding, Math.max(blind.holding, Math.ceil(limit) + 3)));
      }
      change.replaceChildren(...lines);
    };
    input.addEventListener("input", show);
    show();
    const details = el("details", {}, summary,
      el("div", { className: "stack" }, el("label", {}, texts.limit, input),
        el("span", { className: "muted" }, texts.limit_hint)));
    details.open = Boolean(this._limitOpen);
    details.addEventListener("toggle", () => { this._limitOpen = details.open; });
    const begin = this._button(onBlind ? texts.begin_blind : texts.begin_ha, () => {
      if (!input.checkValidity() || !input.value) {
        details.open = true;
        input.reportValidity();
        return;
      }
      this._send("start", { entry_id: blind.entry_id, device_id: blind.device_id, channel: blind.channel,
        limit: Number(input.value) });
    }, "primary", "begin");
    const back = this._button(texts.back, () => { this._chosen = null; this._error = null; this._render(); },
      "plain", "back");
    const check = (name, text) => el("li", {}, icon(name), el("span", {}, text));
    return el("div", { className: "card stack" },
      this._stepper(0),
      el("div", { className: "stage" },
        this._picture(null),
        el("div", { className: "stack" },
          el("div", { className: "tight" }, el("h2", {}, blind.title), el("p", { className: "muted" }, texts.prepare)),
          el("ul", { className: "checks" },
            check("runs", texts.prepare_free),
            check("wall", texts.prepare_others),
            check("back", onBlind ? texts.prepare_raise : texts.in_ha)))),
      onBlind ? change : null,
      details,
      blind.slats ? el("p", { className: "muted" }, texts.slats) : null,
      el("div", { className: "row" }, begin, back));
  }

  _change(label, old, value) {
    const before = old === null || old === undefined ? "–" : this._seconds(old);
    return el("li", {}, el("strong", {}, label),
      el("span", {}, `${before} → `, el("span", { className: "value" }, this._seconds(value))));
  }

  _session(session) {
    const texts = this._texts;
    const parts = [];
    if (session.notice) {
      const tone = session.notice === "stop_failed" ? "bad" : "warn";
      parts.push(note(tone, el("p", { role: "alert" }, texts.notices[session.notice]),
        session.detail ? el("p", { className: "muted" }, this._detail(session)) : null));
    }
    const running = session.phase === "running";
    const picture = this._picture(session.position, running ? session.run : null,
      session.old[TRAVEL] || (session.reports_arrival ? BECKER_RUN_SECONDS : session.limit));
    parts.push(el("div", { className: "card stack" },
      this._stepper(this._stepOf(session)),
      el("div", { className: "stage" }, picture, el("div", { className: "stack" },
        el("div", { className: "muted" }, session.name), ...this._now(session))),
      this._progress(session)));
    if (session.phase === "ready") {
      parts.push(this._button(session.on_blind ? texts.cancel_blind : texts.cancel, () => this._step("cancel"),
        "plain", "cancel"));
    }
    // Never disabled: a stop must also work while something else is under way.
    const moving = ["running", "settling", "stopping"].includes(session.phase);
    const stop = el("button", { className: moving ? "stop moving" : "stop", onclick: () => this._step("stop") },
      icon("stop"), texts.stop);
    stop.dataset.key = "stop";
    parts.push(stop);
    return parts;
  }

  /** What to do now. */
  _now(session) {
    const texts = this._texts;
    const run = (text, direction, primary = true) => this._button(text,
      () => this._send("run", { session: session.number, direction }), primary ? "primary big" : "", `run-${direction}`);
    if (session.phase === "running") {
      const { direction, sent, full } = session.run;
      this._clock = el("div", { className: "clock" });
      const arrived = this._button(texts.arrived[direction], () => this._step("arrived"), "primary big", "arrived");
      arrived.disabled = !sent;
      return [el("h2", { role: "status" }, texts.running[direction]), this._clock,
        el("p", {}, sent ? (session.reports_arrival && full ? texts.running_reports : texts.running_text) : texts.sending), arrived];
    }
    if (session.phase !== "ready") {
      const [title, text] = texts.phase[session.phase];
      this._clock = session.phase === "settling" ? el("p") : null;
      return [el("h2", { role: "status" }, title), this._clock || (text ? el("p", {}, text) : null)];
    }
    if (session.new) return this._result(session);
    if (session.position === "top") {
      return [el("h2", {}, texts.ready_top[0]), el("p", {}, session.reports_arrival ? texts.ready_reports : texts.ready_top[1]), run(texts.run_down, "down")];
    }
    if (session.position === "bottom") {
      return [el("h2", {}, texts.ready_bottom[0]), el("p", {}, session.reports_arrival ? texts.ready_reports : texts.ready_bottom[1]), run(texts.run_up, "up")];
    }
    return [el("h2", {}, texts.ready_unknown[0]), el("p", {}, texts.ready_unknown[1]), run(texts.open_fully, "up"),
      this._button(texts.at_top, () => this._send("at", { session: session.number, position: "top" }), "", "at-top")];
  }

  _result(session) {
    const texts = this._texts;
    const { up, down } = session.measured;
    const extra = (0.5).toLocaleString(texts === TEXTS.de ? this._language : "en");
    return [
      el("div", { className: "result" },
        el("h3", {}, texts.new_time),
        el("div", { className: "number" }, this._seconds(session.new[TRAVEL])),
        el("div", { className: "muted" }, TRAVEL in session.old
          ? `${this._fill(texts.before, { old: this._seconds(session.old[TRAVEL]) })}. ` : null,
        this._fill(texts.result_text, { extra }))),
      HOLDING in session.new && session.new[HOLDING] !== session.old[HOLDING]
        ? el("ul", { className: "changes" }, this._change(texts.holding, session.old[HOLDING], session.new[HOLDING]))
        : null,
      Math.abs(up - down) > 0.2 * Math.max(up, down) ? note("warn", el("p", {}, texts.result_differ)) : null,
      el("div", { className: "row" },
        this._button(session.on_blind ? texts.save : texts.save_ha, () => this._step("save"), "primary", "save"),
        this._button(texts.again, () => this._step("again"), "", "again"))];
  }

  /** Both measured times, and what was raised for the measuring. */
  _progress(session) {
    const texts = this._texts;
    const tiles = ["down", "up"].map((direction) => {
      const seconds = session.measured[direction];
      const under = session.run?.full && session.run.direction === direction && session.phase === "running";
      const state = under ? "now" : seconds !== undefined ? "good" : "open";
      return el("div", { className: `tile ${state}` },
        el("div", { className: "label" }, icon(direction), texts.steps[direction]),
        el("div", { className: "number" }, under ? "…" : seconds !== undefined ? this._seconds(seconds) : "–"));
    });
    const raised = !session.on_blind ? null : el("p", { className: "muted" },
      session.phase === "extending" ? texts.steps.extending
        : `${texts.steps.extended} ${this._seconds(session.limit)}`);
    return el("div", { className: "stack" }, el("div", { className: "tiles" }, ...tiles), raised);
  }

  /** The reason: a code of the measuring, or a message of the integration. */
  _detail({ detail }) {
    return this._texts.errors[detail] || this._texts.problems[detail] || detail;
  }

  _done(session) {
    const texts = this._texts;
    const [title, tone] = texts.outcomes[session.outcome];
    const body = [];
    const open = this._state.pending.some((item) => item.entry_id === session.entry_id
      && item.device_id === session.device_id);
    if (session.outcome === "saved") {
      body.push(el("p", {}, session.on_blind ? texts.saved_blind : texts.saved_ha),
        el("ul", { className: "changes" }, this._change(texts.travel, session.old[TRAVEL], session.new[TRAVEL]),
          HOLDING in session.new ? this._change(texts.holding, session.old[HOLDING], session.new[HOLDING]) : null));
    } else if (!open && !session.changed) {
      const read = ["not_read", "limit_too_short", "disk"].includes(session.outcome);
      body.push(el("p", {}, session.on_blind && !read ? texts.put_back : texts.unchanged));
    }
    return el("div", { className: "card stack" },
      session.outcome === "saved" ? this._stepper(this._texts.stepper.length) : null,
      el("h2", {}, session.name),
      session.notice ? note(session.notice === "changed" ? "warn" : "bad", el("p", { role: "alert" }, texts.notices[session.notice])) : null,
      note(tone, el("strong", { role: "status" }, title), session.detail && session.outcome !== "saved"
        ? el("p", { className: "muted" }, this._detail(session)) : null),
      ...body, el("div", { className: "row" }, this._button(texts.done, () => this._step("cancel"), "primary", "done")));
  }

  _pending(item) {
    const texts = this._texts;
    const values = [`${texts.travel} ${this._seconds(item.original[TRAVEL])}`];
    if (HOLDING in item.original) values.push(`${texts.holding} ${this._seconds(item.original[HOLDING])}`);
    const key = `${item.entry_id}|${item.device_id}`;
    const act = (action) => this._send("pending", { entry_id: item.entry_id, device_id: item.device_id, action });
    return note("warn", el("strong", {}, this._fill(texts.pending, { name: item.name })),
      el("p", {}, this._fill(texts.pending_text, { values: values.join(", ") })),
      this._forget === key ? el("p", { role: "alert" }, texts.forget_confirm) : null,
      el("div", { className: "row" }, this._button(texts.restore, () => act("restore"), "primary", `restore-${key}`),
        this._button(texts.forget, () => {
          if (this._forget === key) {
            this._forget = null;
            act("forget");
          } else {
            this._forget = key;
            this._render();
          }
        }, "plain", `forget-${key}`)));
  }
}

if (!customElements.get("opus-blind-times-panel")) {
  customElements.define("opus-blind-times-panel", OpusBlindTimesPanel);
}
