/** Backup tab: how it looks. */

export const STYLE = `
  /* Animations can be switched off on the start page. */
  :host([calm]) *, :host([calm]) *::before, :host([calm]) *::after { transition: none !important; animation: none !important; scroll-behavior: auto !important; }
  :host { display: block; min-height: 100%; background: var(--primary-background-color);
    color: var(--primary-text-color); font-family: var(--ha-font-family-body, Roboto, sans-serif);
    --tint: color-mix(in srgb, var(--primary-color) 12%, transparent);
    --good: var(--success-color, #43a047); --warn: var(--warning-color, #ffa600);
    --bad: var(--error-color, #db4437); --soft: var(--secondary-background-color); }
  * { box-sizing: border-box; }
  [hidden] { display: none !important; }
  .bar { position: sticky; top: 0; z-index: 2; display: flex; align-items: center; gap: 4px;
    height: var(--header-height, 56px); padding: 0 12px;
    background: var(--app-header-background-color, var(--primary-color));
    color: var(--app-header-text-color, #fff); font-size: 20px; }
  .bar .title { flex: 1; min-width: 0; padding-left: 4px; overflow: hidden; text-overflow: ellipsis;
    white-space: nowrap; }
  main { max-width: 920px; margin: 0 auto; padding: 24px 16px 48px; display: grid; gap: 20px;
    grid-template-columns: minmax(0, 1fr); }
  .card { background: var(--card-background-color); border-radius: var(--opus-card-radius, 20px); padding: 24px; min-width: 0;
    border: 1px solid var(--divider-color); }
  .cards { display: grid; gap: 20px; grid-template-columns: repeat(auto-fit, minmax(min(320px, 100%), 1fr)); }
  .cards > .card { display: flex; flex-direction: column; gap: 16px; }
  h1, h2, h3, p, ul, ol { margin: 0; }
  h1 { font-size: var(--opus-title-size, 22px); font-weight: 500; line-height: 1.3; }
  h2 { font-size: 18px; font-weight: 500; line-height: 1.3; }
  h3 { font-size: 15px; font-weight: 500; }
  p, li { line-height: 1.5; overflow-wrap: anywhere; }
  .muted { color: var(--secondary-text-color); font-size: 14px; line-height: 1.45; }
  .stack { display: grid; gap: 16px; grid-template-columns: minmax(0, 1fr); }
  .tight { display: grid; gap: 4px; min-width: 0; }
  .row { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  .head { display: flex; gap: 16px; align-items: center; min-width: 0; }
  .head > .tight { flex: 1; }
  .push { margin-top: auto; }
  .badge { flex: none; display: grid; place-items: center; width: 48px; height: 48px; border-radius: 16px;
    background: var(--tint); color: var(--primary-color); --mdc-icon-size: 26px; }
  .badge.good { background: color-mix(in srgb, var(--good) 15%, transparent); color: var(--good); }
  .badge.warn { background: color-mix(in srgb, var(--warn) 18%, transparent); color: var(--warn); }
  .badge.bad { background: color-mix(in srgb, var(--bad) 14%, transparent); color: var(--bad); }
  .badge.small { width: 40px; height: 40px; border-radius: 12px; --mdc-icon-size: 22px; }
  .dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 6px;
    background: var(--good); vertical-align: 1px; }
  .dot.off { background: var(--bad); }
  button { font: inherit; color: inherit; cursor: pointer; }
  button:disabled { opacity: .45; cursor: default; }
  button:focus-visible, input:focus-visible, summary:focus-visible, select:focus-visible {
    outline: 2px solid var(--primary-color); outline-offset: 2px; }
  .btn { display: inline-flex; align-items: center; justify-content: center; gap: 8px; min-height: 44px;
    padding: 0 20px; border-radius: 22px; border: 0; background: var(--tint); color: var(--primary-text-color);
    font-size: 15px; font-weight: 500; --mdc-icon-size: 20px; transition: filter .15s; }
  .btn:hover:not(:disabled) { filter: brightness(1.08); }
  .btn.primary { background: color-mix(in srgb, var(--primary-color) 82%, #000); color: var(--text-primary-color, #fff); }
  .btn.danger { background: var(--bad); color: #fff; }
  /* Without a frame it looks like text and nobody presses it. */
  .btn.plain { background: transparent; box-shadow: inset 0 0 0 1px var(--divider-color); }
  .icon { flex: none; display: grid; place-items: center; width: 44px; height: 44px; border: 0; border-radius: 50%;
    background: transparent; --mdc-icon-size: 24px; }
  .icon:hover:not(:disabled) { background: var(--tint); }
  .chip { display: inline-flex; align-items: center; gap: 6px; min-height: 36px; padding: 0 14px 0 10px;
    border-radius: 18px; border: 1px solid var(--divider-color); background: transparent; font-size: 14px;
    text-align: left; --mdc-icon-size: 18px; }
  .chip[aria-pressed=true] { background: var(--tint); border-color: transparent; }
  .chip[aria-pressed=true] ha-icon { color: var(--primary-color); }
  .chip[aria-pressed=false] { color: var(--secondary-text-color); }
  .switch { display: flex; min-height: 44px; gap: 16px; align-items: center; justify-content: space-between; cursor: pointer; }
  .switch input { flex: none; appearance: none; margin: 0; width: 44px; height: 26px; border-radius: 13px;
    background: var(--disabled-color, #bdbdbd); position: relative; cursor: pointer; transition: background .15s; }
  .switch input::after { content: ""; position: absolute; top: 3px; left: 3px; width: 20px; height: 20px;
    border-radius: 50%; background: #fff; transition: transform .15s; }
  .switch input:checked { background: var(--primary-color); }
  .switch input:checked::after { transform: translateX(18px); }
  .switch input:disabled { opacity: .5; }
  input[type=password], input[type=search], input[type=text], input[type=time], input[type=number], select { font: inherit; min-height: 48px; width: 100%; padding: 0 16px;
    border-radius: 12px; border: 1px solid var(--divider-color); background: var(--primary-background-color);
    color: inherit; }
  .field { flex: 1; min-width: min(220px, 100%); }
  .list { display: grid; grid-template-columns: minmax(0, 1fr); }
  .item { display: flex; align-items: center; gap: 4px; border-radius: 14px; }
  .item:hover { background: var(--soft); }
  .item .open { flex: 1; min-width: 0; display: flex; align-items: center; gap: 16px; padding: 10px 8px; border: 0;
    background: transparent; text-align: left; opacity: 1; border-radius: 14px; }
  .open > .tight { flex: 1; }
  .device { display: flex; align-items: center; gap: 16px; padding: 12px 8px; border-radius: 14px; cursor: pointer; }
  .device:hover { background: var(--soft); }
  .device.missing { cursor: default; }
  .device input { flex: none; width: 20px; height: 20px; margin: 0; accent-color: var(--primary-color); }
  .device > .tight { flex: 1; }
  .tag { flex: none; font-size: 13px; padding: 4px 10px; border-radius: 12px;
    background: color-mix(in srgb, var(--warn) 20%, transparent); }
  .tag.good { background: color-mix(in srgb, var(--good) 18%, transparent); }
  .tag.bad { background: color-mix(in srgb, var(--bad) 16%, transparent); }
  .tag.info { background: var(--tint); }
  .result { display: grid; gap: 14px; grid-template-columns: minmax(0, 1fr); padding: 16px; border-radius: 16px;
    border: 1px solid var(--divider-color); }
  .undo { grid-template-columns: minmax(0, 1fr) auto; align-items: center; background: var(--tint); border: 0; }
  .undo .btn { background: var(--card-background-color); }
  .values { list-style: none; padding: 0; }
  .values li { padding: 8px 0; border-top: 1px solid var(--divider-color); }
  .values .value { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 2px 16px; }
  .note { display: flex; gap: 12px; padding: 14px 16px; border-radius: 14px; line-height: 1.45; font-size: 14px;
    background: var(--tint); --mdc-icon-size: 20px; }
  .note > ha-icon { flex: none; color: var(--primary-color); }
  .note > div { min-width: 0; overflow-wrap: anywhere; }
  .deviations { display: grid; gap: 12px; flex: 1; justify-items: start; }
  .deviations > .row { width: 100%; }
  .deviations p { margin: 0; }
  .note.good { background: color-mix(in srgb, var(--good) 12%, transparent); }
  .note.good > ha-icon { color: var(--good); }
  .note.warn { background: color-mix(in srgb, var(--warn) 15%, transparent); }
  .note.warn > ha-icon { color: var(--warn); }
  .note.bad { background: color-mix(in srgb, var(--bad) 12%, transparent); }
  .note.bad > ha-icon { color: var(--bad); }
  .steps { display: flex; gap: 8px; list-style: none; padding: 0; }
  .steps li { flex: 1; display: grid; gap: 8px; font-size: 13px; color: var(--secondary-text-color); }
  .steps li::before { content: ""; height: 4px; border-radius: 2px; background: var(--divider-color); }
  .steps li.on::before { background: var(--primary-color); }
  .steps li.now { color: var(--primary-text-color); font-weight: 500; }
  .progress { height: 4px; border-radius: 2px; background: var(--tint); overflow: hidden; }
  .progress::after { content: ""; display: block; height: 100%; width: 35%; border-radius: 2px;
    background: var(--primary-color); animation: slide 1.4s ease-in-out infinite; }
  @keyframes slide { from { transform: translateX(-100%); } to { transform: translateX(300%); } }
  @media (prefers-reduced-motion: reduce) { .progress::after { animation: none; width: 100%; opacity: .5; } }
  :host([calm]) .progress::after { width: 100%; opacity: .5; }
  .progress.known::after, :host([calm]) .progress.known::after { width: var(--share); opacity: 1; animation: none; }
  /* A running job shows where the data goes: dots travel from one end to the other. */
  .flow { display: flex; align-items: center; gap: 12px; }
  .flow .end { flex: none; display: grid; justify-items: center; gap: 4px; width: 88px; font-size: 12px;
    line-height: 1.25; text-align: center; color: var(--secondary-text-color); }
  .flow .way { flex: 1; position: relative; height: 4px; margin-bottom: 20px; border-radius: 2px; background: var(--tint); }
  .flow .way span { position: absolute; top: -3px; left: calc(12% + var(--n) * 30%); width: 10px; height: 10px;
    border-radius: 50%; background: var(--primary-color); animation: travel 1.8s linear infinite;
    animation-delay: calc(var(--phase) - var(--n) * .6s); }
  .flow .end:last-child .badge { animation: take 1.8s ease-in-out infinite; animation-delay: var(--phase); }
  @keyframes travel { from { left: 0; opacity: 0; } 15%, 85% { opacity: 1; } to { left: calc(100% - 10px); opacity: 0; } }
  @keyframes take { 0%, 78%, 100% { transform: scale(1); } 90% { transform: scale(1.1); } }
  .count { margin: 0; font-size: 13px; color: var(--secondary-text-color); font-variant-numeric: tabular-nums; }
  .waiting { animation: breathe 1.6s ease-in-out infinite; }
  @keyframes breathe { 50% { opacity: .45; } }
  /* The gateway listens: waves come in to its sign. */
  .listens { position: relative; flex: none; display: grid; place-items: center; width: 72px; height: 72px; }
  .listens span:not(.badge) { position: absolute; inset: 4px; border: 2px solid var(--primary-color); border-radius: 50%; opacity: 0;
    animation: listens 2.4s ease-in infinite; animation-delay: var(--late); }
  @keyframes listens { from { transform: scale(1.25); opacity: 0; } 50% { opacity: .7; } to { transform: scale(.6); opacity: 0; } }
  .steps li::before { transition: background-color .4s; }
  @media (prefers-reduced-motion: reduce) { .waiting, .listens span:not(.badge) { animation: none; } }
  /* A job that ends while the user looks: its sign comes in once. */
  .badge.pop { animation: pop .5s ease-out; }
  @keyframes pop { from { transform: scale(.6); opacity: .3; } 60% { transform: scale(1.12); opacity: 1; } to { transform: scale(1); } }
  @media (prefers-reduced-motion: reduce) { .flow .way span, .flow .end:last-child .badge, .badge.pop { animation: none; } }
  .lines { list-style: none; padding: 0; display: grid; gap: 6px; }
  .lines li { display: flex; gap: 10px; font-size: 14px; }
  .lines li > :last-child { min-width: 0; }
  .lines b { flex: none; min-width: 28px; font-weight: 500; color: var(--primary-color); text-align: right; }
  details { border-radius: 14px; }
  /* The arrow is drawn: a marker of the browser is lost where the line is a flex box. */
  summary { display: flex; align-items: center; gap: 10px; cursor: pointer; padding: 10px 0; font-size: 14px; color: var(--secondary-text-color); list-style: none; }
  summary::-webkit-details-marker { display: none; }
  summary:not(:has(ha-icon))::before { content: ""; flex: none; width: 7px; height: 7px; margin: 0 2px 0 4px; border: solid currentColor; border-width: 0 2px 2px 0;
    transform: rotate(-45deg); transition: transform .15s; }
  details[open] > summary:not(:has(ha-icon))::before { transform: rotate(45deg); }
  details ul { padding: 0 0 8px 20px; font-size: 14px; }
  details > .lines { padding-left: 4px; }
  .group { --tone: var(--divider-color); padding: 16px 16px 16px 20px; border-left: 4px solid var(--tone);
    border-radius: 4px 14px 14px 4px; background: color-mix(in srgb, var(--tone) 7%, transparent); }
  .group.good { --tone: var(--good); }
  .group.warn { --tone: var(--warn); }
  .group.bad { --tone: var(--bad); }
  .group + .group { margin-top: 16px; }
  .group h4 { display: grid; gap: 4px; margin: 0 0 16px; font-size: 16px; font-weight: 600; line-height: 1.4;
    overflow-wrap: anywhere; }
  .group strong { font-weight: 600; }
  /* Mixed with the text colour, so that it stays readable in both themes. */
  .group .good strong { color: color-mix(in srgb, var(--good) 65%, var(--primary-text-color)); }
  .group .warn strong { color: color-mix(in srgb, var(--warn) 50%, var(--primary-text-color)); }
  .group .bad strong { color: color-mix(in srgb, var(--bad) 75%, var(--primary-text-color)); }
  .group strong.new { color: color-mix(in srgb, var(--primary-color) 60%, var(--primary-text-color)); }
  .group h4 .muted { font-size: 14px; font-weight: 400; }
  .group ul { display: grid; gap: 14px; list-style: none; padding: 0; font-size: 15px; }
  .group li { display: flex; gap: 12px; line-height: 1.6; --mdc-icon-size: 20px; }
  .group li > span { min-width: 0; overflow-wrap: anywhere; }
  .group li > ha-icon { flex: none; width: 20px; height: 20px; margin-top: 2px; color: var(--secondary-text-color); }
  .group li.good > ha-icon { color: var(--good); }
  .group li.warn > ha-icon { color: var(--warn); }
  .group li.bad > ha-icon { color: var(--bad); }
  .log { padding: 16px; max-height: 70vh; overflow: auto; border: 1px solid var(--divider-color); border-radius: 14px; }
  .foot { position: sticky; bottom: 12px; display: flex; gap: 12px; align-items: center;
    justify-content: space-between; padding: 12px 12px 12px 20px; border-radius: 28px;
    background: var(--card-background-color); border: 1px solid var(--divider-color);
    box-shadow: 0 4px 16px rgba(0, 0, 0, .18); }
  dialog { border: 0; border-radius: 24px; padding: 24px; width: min(480px, calc(100vw - 32px));
    max-height: calc(100vh - 32px); max-height: calc(100dvh - 32px); overflow: auto; background: var(--card-background-color);
    color: var(--primary-text-color); }
  dialog:has(iframe) { width: min(860px, calc(100vw - 32px)); }
  dialog::backdrop { background: rgba(0, 0, 0, .5); }
  dialog .row.end { justify-content: flex-end; }
  dialog ol { padding-left: 20px; display: grid; gap: 6px; }
  @media (max-width: 600px) {
    .undo { grid-template-columns: minmax(0, 1fr); }
    main { padding: 16px 12px 40px; gap: 14px; } .cards { gap: 14px; } .card { padding: 18px; border-radius: 18px; }
    .about { flex-wrap: wrap; } .about > .tight { flex: 1 1 200px; } .about > .tools { margin: -12px 0 -8px auto; }
    .steps li { hyphens: auto; }
    .item .open { flex-wrap: wrap; } .item .tight { flex: 1 1 150px; } .item .tag { margin-left: 56px; }
    .item.safety { flex-wrap: wrap; justify-content: flex-end; } .item.safety .open { flex-basis: 100%; }
  }
  @media (max-width: 400px) { .bar .title { font-size: 18px; } }
  /* A finger needs 44 px; a mouse keeps the denser controls. */
  @media (pointer: coarse) { .chip { min-height: 44px; border-radius: 22px; } summary { min-height: 44px; padding-block: 0; } }
`;
