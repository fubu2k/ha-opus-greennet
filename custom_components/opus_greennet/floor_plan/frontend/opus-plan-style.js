/** Floor plan tab: how it looks. */

export const STYLE = `
  :host { display: block; --steady: 100vh; min-height: 100vh; min-height: 100dvh; background: var(--primary-background-color);
    color: var(--primary-text-color); font-family: var(--ha-font-family-body, Roboto, sans-serif);
    --good: var(--success-color, #43a047); --near: var(--warning-color, #ffa600); --warm: #f4511e; --bad: var(--error-color, #db4437);
    --faint: color-mix(in srgb, var(--secondary-text-color) 55%, transparent);
    --soft: color-mix(in srgb, var(--primary-text-color) 6%, transparent); }
  /* The plan keeps its size while the address bar of a phone comes and goes. */
  @supports (height: 100svh) { :host { --steady: 100svh; } }
  * { box-sizing: border-box; }
  [hidden] { display: none !important; }
  h2, h3, p, ul { margin: 0; }
  h2 { font-size: 20px; font-weight: 500; }
  h3 { font-size: 13px; font-weight: 500; letter-spacing: .5px; text-transform: uppercase; color: var(--secondary-text-color); }
  p { line-height: 1.5; overflow-wrap: anywhere; }
  .bar { position: sticky; top: 0; z-index: 4; display: flex; align-items: center; gap: 4px;
    height: var(--header-height, 56px); padding: 0 12px; font-size: 20px;
    background: var(--app-header-background-color, var(--primary-color)); color: var(--app-header-text-color, #fff); }
  .bar .title { flex: 1; min-width: 0; padding-left: 4px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  main { max-width: 1240px; margin: 0 auto; padding: 24px 16px 48px; display: grid; gap: 16px;
    grid-template-columns: minmax(0, 1fr); }
  .muted { color: var(--secondary-text-color); font-size: 14px; }
  .card { background: var(--card-background-color); border: 1px solid var(--divider-color); border-radius: 16px; padding: 16px; }
  .row { display: flex; flex-wrap: wrap; gap: 8px 12px; align-items: center; }
  .spread { justify-content: space-between; }
  button, input, select { font: inherit; color: inherit; }
  button { cursor: pointer; }
  button:disabled { opacity: .5; cursor: default; }
  button:focus-visible, input:focus-visible, select:focus-visible, a:focus-visible, .sheet:focus-visible {
    outline: 3px solid var(--primary-color); outline-offset: 2px; }
  .run, .btn, .chip { display: inline-flex; align-items: center; justify-content: center; gap: 8px; min-height: 44px;
    padding: 0 18px; border-radius: 22px; font-weight: 500; --mdc-icon-size: 20px; }
  .home { display: grid; gap: 6px; padding: 10px 0; border-top: 1px solid var(--divider-color); } .home p { margin: 0; overflow-wrap: anywhere; } .home p:first-child { display: flex; align-items: center; gap: 8px; }
  .run, .btn, .chip { transition: transform .12s, background-color .2s, border-color .2s; }
  .run:active, .btn:active, .chip:active { transform: scale(.96); }
  .run { border: 0; background: color-mix(in srgb, var(--primary-color) 82%, #000); color: var(--text-primary-color, #fff); }
  .btn, .chip { border: 1px solid var(--divider-color); background: var(--card-background-color); }
  .chip { min-height: 40px; padding: 0 16px; font-weight: 400; }
  .chip[aria-pressed=true] { border-color: var(--primary-color); background: var(--soft); font-weight: 500;
    box-shadow: inset 0 0 0 1px var(--primary-color); }
  .danger { color: var(--bad); } .danger.full { border-color: var(--bad); background: var(--bad); color: #fff; }
  .switch { display: flex; align-items: center; gap: 12px; min-height: 44px; cursor: pointer; font-weight: 500; } .side .switch input { flex: none; width: 22px; min-width: 0; height: 22px; padding: 0; min-height: 0; margin: 0; accent-color: var(--primary-color); }
  .round { width: 44px; padding: 0; }
  input, select { min-height: 44px; padding: 0 16px; border-radius: 12px; border: 1px solid var(--divider-color);
    background: var(--card-background-color); min-width: 0; }
  a.btn, a.chip { color: inherit; text-decoration: none; }
  .views { display: inline-flex; justify-self: start; gap: 4px; padding: 4px; border: 1px solid var(--divider-color); border-radius: 24px;
    background: var(--card-background-color); }
  .views a, .views button { display: grid; place-items: center; min-height: 40px; padding: 0 22px; border: 0; border-radius: 20px;
    color: inherit; text-decoration: none; font-weight: 500; background: transparent; }
  .views [aria-current], .views [aria-pressed=true] { background: color-mix(in srgb, var(--primary-color) 82%, #000); color: var(--text-primary-color, #fff); }
  .plans { display: grid; gap: 8px; grid-template-columns: minmax(0, 1fr); }
  .units .chip { border-radius: 12px; }
  .empty input { width: min(100%, 320px); }
  .empty { display: grid; gap: 12px; padding: 28px 24px; justify-items: start; }
  .alert { display: flex; gap: 10px; align-items: center; border-color: var(--bad); }
  .alert ha-icon { flex: none; color: var(--bad); }

  .work { display: grid; gap: 16px; grid-template-columns: minmax(0, 1fr); align-items: start; }
  .wide .work.editing, .wide .work.beside { grid-template-columns: minmax(0, 1fr) clamp(250px, 34%, 320px); }
  /* Beside the plan the cards scroll on their own, so that the plan stays in view. */
  .wide .work.editing > .side, .wide .work.beside > .side, .wide .work.beside > .card { position: sticky; top: calc(var(--header-height, 56px) + 60px);
    max-height: max(300px, 100vh - var(--work-top, 300px) - 16px); max-height: max(300px, 100dvh - var(--work-top, 300px) - 16px); overflow-y: auto; overscroll-behavior: contain; scrollbar-width: thin; }
  .wide .work.editing .waiting, .wide .work.beside .waiting, .wide .work.editing .choices { max-height: none; overflow: visible; }
  /* The next step stays in reach while the names above it scroll. */
  .wide .work.editing > .side .actions { position: sticky; bottom: -1px; z-index: 1; margin: 0 -4px; padding: 10px 4px 4px; background: var(--card-background-color);
    box-shadow: 0 -10px 10px -10px rgb(0 0 0 / 25%); }
  main.editing { padding-top: 16px; padding-bottom: 16px; }
  main.editing .views.main, main.editing .intro, main.editing .units { display: none; }
  main.editing .floors-row { flex-wrap: nowrap; overflow-x: auto; padding: 3px; scrollbar-width: none; } main.editing .floors-row .chip { flex: none; }
  .stage { display: grid; gap: 12px; grid-template-columns: minmax(0, 1fr); }
  .frame { scroll-margin-top: calc(var(--header-height, 56px) + 130px); position: relative; isolation: isolate; overflow: auto; max-height: calc(max(var(--least, 380px), var(--steady) - var(--away, 350px)) + 14px); border-radius: 16px; border: 1px solid var(--divider-color);
    background: var(--card-background-color); }
  /* The value of a device at the lower wall reaches below the plan. */
  .tray { padding-bottom: 10px; overflow: visible clip; }
  .sheet:not(.open) { overflow: clip visible; }
  .sheet { position: relative; margin: 0 auto; overflow: hidden; touch-action: manipulation; container-type: inline-size; }
  .paper { position: absolute; }
  .sheet.blank .paper { background-color: var(--card-background-color);
    background-image: linear-gradient(var(--divider-color) 1px, transparent 1px), linear-gradient(90deg, var(--divider-color) 1px, transparent 1px);
    background-size: 5% 6.6667%; }
  .paper img { position: absolute; inset: 0; width: 100%; height: 100%; user-select: none; -webkit-user-drag: none; }
  .sheet.drawn { background: var(--card-background-color); }
  .paper > svg { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; pointer-events: none; }
  .home-walls { --wall: color-mix(in srgb, color-mix(in srgb, var(--primary-text-color) 74%, #4a7896) 84%, var(--card-background-color)); filter: drop-shadow(0 6px 9px rgb(0 0 0 / 26%)); }
  .walls { fill: var(--wall); stroke: var(--wall); stroke-linejoin: round; }
  .tone stop:first-child { stop-color: color-mix(in srgb, var(--room) 15%, var(--card-background-color)); }
  .tone stop:last-child { stop-color: color-mix(in srgb, var(--room) 34%, var(--card-background-color)); }
  .floors .shape { stroke: var(--wall); stroke-linejoin: round; }
  /* The garden, like the plan of a landscape architect. */
  .garden { --ink: color-mix(in srgb, var(--primary-text-color) 62%, var(--card-background-color)); stroke-linejoin: round; stroke-linecap: round; }
  .garden .ground { fill: color-mix(in srgb, #8fa67f 24%, var(--card-background-color)); }
  .garden .material { fill: color-mix(in srgb, var(--stuff) 46%, var(--card-background-color)); }
  .garden .grass { --stuff: #9db389; }
  .garden .bed { --stuff: #8d9f78; }
  .garden .road { --stuff: #b3b2ae; }
  .garden .paving { --stuff: #d3c4aa; }
  .garden .water { --stuff: #6d9db4; }
  .garden .roof { --stuff: #a9adb3; }
  .garden .rim { fill: none; stroke: color-mix(in srgb, var(--ink) 55%, transparent); }
  .garden .rim.grass, .garden .rim.bed { stroke: color-mix(in srgb, var(--ink) 26%, transparent); }
  .garden .rim.roof { stroke: var(--ink); stroke-width: 5; }
  .garden .structure path { fill: none; stroke: color-mix(in srgb, var(--ink) 20%, transparent); stroke-width: 1.1; }
  .garden .depth path { fill: none; stroke: color-mix(in srgb, #ffffff 13%, transparent); }
  .garden #waves path { stroke: color-mix(in srgb, #ffffff 42%, transparent); stroke-width: 1.6; }
  .garden .waves { animation: drift 9s linear infinite; }
  @keyframes drift { to { transform: translateX(60px); } }
  .garden .tree, .chosen path { transform-box: fill-box; transform-origin: center; }
  .pencil { opacity: 0; }
  .pencil path { fill: none; stroke: var(--primary-color); stroke-width: 2; stroke-dasharray: 1; vector-effect: none; }
  .garden .shade { fill: rgb(20 28 24 / 15%); }
  .garden .crown { fill: color-mix(in srgb, #7f9a70 62%, var(--card-background-color)); stroke: color-mix(in srgb, #3f5a3a 72%, var(--ink)); stroke-width: 1.8; }
  .garden .branches { fill: none; stroke: color-mix(in srgb, #3f5a3a 55%, var(--ink)); stroke-width: 1.1; opacity: .6; }
  .garden .trunk { fill: color-mix(in srgb, #3f5a3a 72%, var(--ink)); }
  .glow stop { stop-color: var(--tint); }
  .sheet .over { fill: color-mix(in srgb, var(--primary-color) 14%, transparent); stroke: var(--primary-color); }
  .sheet .label { position: absolute; padding: clamp(5px, 1.4cqw, 14px) 0 0 clamp(6px, 1.6cqw, 16px); overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
    pointer-events: none; font-size: clamp(11px, 2.3cqw, 20px); font-weight: 600;
    /* Still readable where a device is in the way. */
    z-index: 2; text-shadow: 0 0 3px var(--card-background-color), 0 0 3px var(--card-background-color), 0 0 3px var(--card-background-color); }
  .sheet .label.wide { width: auto !important; padding-left: 0; padding-right: 0; transform: translateX(-50%); overflow: visible; }
  .sheet .label.folded { white-space: normal; line-height: 1.15; hyphens: auto; }
  .sheet .label.covered { visibility: hidden; }
  .sheet .label.middle { padding: 0; transform: translate(-50%, -50%); }
  .sheet .label.under { padding-top: calc(clamp(32px, 6cqw, 50px) * .72 + 9px); }
  .sheet .label.far, .sheet.open.tight .label { display: none; }
  /* More of the room is a swipe away: that side fades out. */
  .frame.more-left { mask-image: linear-gradient(to right, transparent, #000 28px); }
  .frame.more-right { mask-image: linear-gradient(to left, transparent, #000 28px); }
  .frame.more-left.more-right { mask-image: linear-gradient(to right, transparent, #000 28px, #000 calc(100% - 28px), transparent); }
  /* An open room ends softly where its neighbours begin. */
  .sheet.open::after { content: ""; position: absolute; inset: 0; pointer-events: none;
    box-shadow: inset 0 0 clamp(10px, 3cqw, 26px) clamp(6px, 1.8cqw, 16px) var(--card-background-color); }
  .sheet .label.on { color: #04506b; text-shadow: 0 0 4px #fff, 0 0 4px #fff, 0 0 4px #fff; }
  .room { position: absolute; padding: 0; border: 0; background: none; border-radius: 0; }
  .room.marked { z-index: 1; background: color-mix(in srgb, var(--primary-color) 45%, transparent); box-shadow: inset 0 0 0 3px var(--primary-color); }
  .room.joins { background: color-mix(in srgb, var(--good) 32%, transparent); animation: joins 1.2s ease-in-out infinite alternate; }
  .room.apart { background: color-mix(in srgb, var(--card-background-color) 60%, transparent); }
  @keyframes joins { to { background: color-mix(in srgb, var(--good) 14%, transparent); } }
  @media (prefers-reduced-motion: reduce) { .room.joins { animation: none; } .window * { transition: none; } }
  .room[aria-pressed=true] { z-index: 2; cursor: move; touch-action: none; }
  .paper > svg.chosen { z-index: 2; }
  .chosen path { fill: color-mix(in srgb, var(--primary-color) 30%, transparent); stroke: var(--primary-color); stroke-width: 3; vector-effect: non-scaling-stroke;
    stroke-linejoin: round; }
  .handle { position: absolute; z-index: 3; width: 44px; height: 44px; margin: -22px; padding: 0; border: 0; background: none;
    touch-action: none; }
  .handle::after { content: ""; position: absolute; inset: 11px; border-radius: 50%; background: #fff; border: 4px solid var(--primary-color);
    box-shadow: 0 1px 4px rgb(0 0 0 / 40%); }
  .handle.x { cursor: ew-resize; } .handle.y { cursor: ns-resize; } .handle.slanted, .handle.corner { cursor: move; }
  .handle.corner { z-index: 4; width: 34px; height: 34px; margin: -17px; }
  .handle.corner::after { inset: 10px; border-radius: 3px; border-width: 3px; }
  .handle[aria-pressed=true]::after { background: var(--primary-color); box-shadow: 0 0 0 3px #fff, 0 1px 6px rgb(0 0 0 / 60%); }
  .handle.bow { z-index: 4; width: 34px; height: 34px; margin: -17px; cursor: move; }
  .handle.bow::after { inset: 4px; border: 0; background: var(--primary-color); z-index: -1; }
  .handle.bow svg { width: 14px; height: 14px; display: block; margin: auto; fill: none; stroke: #fff; stroke-width: 3; stroke-linecap: round; pointer-events: none; }
  /* A finger needs more than a mouse. */
  @media (pointer: coarse) { .handle.corner, .handle.bow { width: 44px; height: 44px; margin: -22px; } .handle.corner::after { inset: 14px; } .handle.bow::after { inset: 8px; } }
  .handle.dent { z-index: 5; cursor: pointer; display: grid; place-items: center; color: #fff; --mdc-icon-size: 18px; }
  .handle.dent::after { inset: 6px; border: 2px solid #fff; background: var(--near); z-index: -1; }
  @media (prefers-reduced-motion: no-preference) { .handle.dent::after { animation: dent 1.4s ease-in-out infinite alternate; } }
  @keyframes dent { to { transform: scale(1.2); } }
  .dotting { position: absolute; inset: 0; z-index: 5; padding: 0; border: 0; background: none; cursor: crosshair; touch-action: none; }
  .how-round { display: grid; } .how-round input { width: 100%; min-width: 0; min-height: 44px; padding: 0; margin: 0; accent-color: var(--primary-color); }
  .build summary { cursor: pointer; min-height: 44px; display: flex; align-items: center; font-weight: 600; }
  .build summary::before { content: ""; width: 8px; height: 8px; margin: 0 14px 0 4px; border: solid currentColor; border-width: 0 2px 2px 0; transform: rotate(-45deg); }
  .build[open] summary::before { transform: rotate(45deg); }
  .choices { display: flex; flex-wrap: wrap; gap: 8px; max-height: 40vh; overflow-y: auto; padding: 3px; }
  .sheet .hint { position: absolute; inset: 0; display: grid; place-items: center; padding: 16px; text-align: center; }
  .sheet.aiming { cursor: crosshair; }

  .good { --tint: var(--good); } .close { --tint: var(--near); } .relayed { --tint: var(--near); }
  .weak { --tint: var(--bad); } .none { --tint: var(--secondary-text-color); }
  .frame.whole-house { max-height: none; }
  .mark { position: absolute; width: 0; height: 0; padding: 0; border: 0; background: none; z-index: 1; }
  /* All as big as each other, in the wall as in the room, and big enough for a number. On a phone a room whose devices are too close is one circle. */
  .mark { --size: clamp(32px, 6cqw, 50px); }
  .mark.home { --size: clamp(38px, 7.4cqw, 60px); }
  /* A blind stands in the wall: a window with its switch in the middle. */
  .window .glass { fill: #cfeaf8; stroke: #fff; } .window .sill { stroke: rgb(255 255 255 / 75%); fill: none; }
  .window .leaf { fill: none; stroke: #546e7a; transition: transform .7s cubic-bezier(.3, 1.3, .5, 1), stroke .4s; } .window.sashes .leaf { stroke: #fff; }
  .window.open .leaf { stroke: #fb8c00; transform: rotate(38deg); } .window.open .leaf.right { transform: rotate(-38deg); }
  .window.tilted .leaf { stroke: #ffb74d; transform: rotate(12deg); } .window.tilted .leaf.right { transform: rotate(-12deg); }
  .window.doorway .glass { fill: #d7ccc8; } .window.doorway .leaf { stroke: #6d4c41; } .window.doorway.open .leaf { stroke: #fb8c00; transform: rotate(70deg); }
  .window.doorway.tilted .leaf { stroke: #ffb74d; transform: rotate(12deg); }
  .window .sill.unknown { stroke: #78909c; }
  .window.roof .glass { stroke: #607d8b; } .window .bar { stroke: rgb(255 255 255 / 85%); fill: none; }
  .window .swing { fill: none; stroke: #fb8c00; stroke-dasharray: 8 8; opacity: 0; transition: opacity .5s; } .window.doorway.open:not(.tilted) .swing { opacity: .8; }
  .mark.at-right .tag { left: auto; right: calc(var(--size) / -2); transform: none; } .mark.at-left .tag { left: calc(var(--size) / -2); transform: none; }
  .window .shutter { fill: #78909c; transition: transform .8s; } .window.moves .glass { stroke: var(--primary-color); }
  /* Small on a phone, but still easy to hit. */
  .mark::before { content: ""; position: absolute; width: 40px; height: 40px; left: -20px; top: -20px; }
  .mark .dot { position: absolute; left: calc(var(--size) / -2); top: calc(var(--size) / -2); width: var(--size); height: var(--size);
    display: grid; place-items: center; border-radius: 50%; background: var(--card-background-color); color: var(--primary-text-color);
    border: calc(var(--size) / 10) solid var(--tint); --mdc-icon-size: calc(var(--size) * .54); box-shadow: 0 2px 6px rgb(0 0 0 / 35%); }
  .mark.relayed .dot { border-style: dashed; }
  .mark.lost .dot { border: 2px dashed var(--bad); background: var(--card-background-color); color: var(--secondary-text-color); }
  .mark.home .dot { border: 0; background: var(--primary-color); color: var(--text-primary-color, #fff); }
  .mark .repeat { position: absolute; left: calc(var(--size) * .2); top: calc(var(--size) * -.72); width: 20px; height: 20px; display: grid; place-items: center;
    border-radius: 50%; background: #212121; color: #fff; --mdc-icon-size: 14px; }
  /* What is on: a lamp glows and lights its room, a socket is filled with blue. Red is left to alarms. The ring stays the reception. */
  .mark .dot { transition: background-color .4s, color .4s; }
  .mark.lit .dot { background: color-mix(in srgb, #ffc107 calc(12% + 70% * var(--level, 1)), #fff8e1); color: #7a4b00;
    box-shadow: inset 0 0 0 2px var(--card-background-color), 0 0 calc(3px + 20px * var(--level, 1)) rgb(255 193 7 / calc(35% + 45% * var(--level, 1))); }
  .mark.on .dot { background: var(--primary-color); color: var(--text-primary-color, #fff); box-shadow: inset 0 0 0 2px var(--card-background-color), 0 2px 6px rgb(0 0 0 / 35%); }
  /* Disabled in Home Assistant: grey, a dashed edge and a stroke through whatever symbol it has. Not the same as off. */
  .mark.disabled .dot { background: color-mix(in srgb, var(--primary-text-color) 9%, var(--card-background-color)); color: var(--secondary-text-color); border: 2px dashed var(--secondary-text-color); box-shadow: none; }
  .mark.disabled .dot::after { content: ""; position: absolute; inset: 0; border-radius: 50%; animation: none; box-shadow: none; background: linear-gradient(to bottom right, transparent calc(50% - 2px), var(--card-background-color) calc(50% - 2px) calc(50% - 1px), currentColor calc(50% - 1px) calc(50% + 1px), var(--card-background-color) calc(50% + 1px) calc(50% + 2px), transparent calc(50% + 2px)); }
  .mark .drawn { position: absolute; left: 14%; top: 14%; width: 72%; height: 72%; } .mark.moving .dot ha-icon, .mark.ajar .dot ha-icon { visibility: hidden; }
  .mark.moving .dot { color: var(--primary-color); box-shadow: 0 0 14px color-mix(in srgb, var(--primary-color) 55%, transparent); }
  .drawn .pane { fill: none; stroke: currentColor; stroke-width: 1.6; } .drawn .travel { fill: currentColor; animation: travels .9s linear infinite; } .mark.upward .drawn .travel { animation-direction: reverse; }
  /* Not closed is orange: strong and softly glowing when open, lighter and still when tilted. Blue stays what is switched on.
     Closed keeps its look with a green tick; without a report there is no tick. */
  .mark.ajar .dot { background: #fb8c00; color: #3e2723; box-shadow: inset 0 0 0 2px var(--card-background-color), 0 0 14px rgb(251 140 0 / 70%); }
  .mark.ajar:not(.tilted):not(.turned) .dot { animation: ajar 2.8s ease-in-out infinite; }
  @keyframes ajar { 50% { box-shadow: inset 0 0 0 2px var(--card-background-color), 0 0 22px 4px rgb(251 140 0 / 80%); } }
  .mark.ajar.tilted .dot { background: #ffcc80; color: #4e342e; box-shadow: inset 0 0 0 2px var(--card-background-color), 0 0 8px rgb(251 140 0 / 45%); }
  .mark .drawn.tick { left: auto; top: auto; right: -14%; bottom: -14%; width: 46%; height: 46%; display: grid; place-items: center; line-height: 0; border-radius: 50%; background: #2e7d32; color: #fff; box-shadow: 0 0 0 1.5px var(--card-background-color); }
  /* Nobody knows how this one is: neither off nor closed nor calm. */
  .mark .drawn.tick.doubt { background: #546e7a; } .mark.unsure .dot { border: 2px dashed var(--secondary-text-color); } .window.unsure .leaf, .window.unsure .glass { stroke: #78909c; stroke-dasharray: 5 5; }
  /* The tick of a window that was just closed comes with a little jump. */
  .mark.turned .drawn.tick { animation: ticks .45s cubic-bezier(.3, 1.6, .5, 1) both; } @keyframes ticks { from { transform: scale(0); } }
  .mark .drawn.tick ha-icon { --mdc-icon-size: calc(var(--size) * .3); display: flex; width: calc(var(--size) * .3); height: calc(var(--size) * .3); visibility: visible; }
  .drawn.window { left: 24%; top: 20%; width: 52%; height: 60%; box-sizing: border-box; border: 2px solid currentColor; border-radius: 2px; perspective: 60px; }
  .drawn.window.entry { left: 30%; top: 14%; width: 40%; height: 72%; } .drawn.entry .wing { background: #8d6e63; } .drawn.entry .wing::after { content: ""; position: absolute; right: 12%; top: 46%; width: 2.5px; height: 2.5px; border-radius: 50%; background: #fff; }
  .drawn .wing { position: absolute; inset: -2px; box-sizing: border-box; border: 2px solid currentColor; border-radius: 2px; background: rgb(255 255 255 / 75%); transform-origin: left; transform: rotateY(-38deg); animation: swing 2.6s ease-in-out infinite alternate; }
  .mark.tilted .wing { transform-origin: bottom; transform: rotateX(-28deg); animation-name: tilt; }
  .mark.turned .dot { animation: turned .5s cubic-bezier(.3, 1.6, .5, 1); }
  .mark.ajar.turned:not(.tilted) .dot { animation: turned .5s cubic-bezier(.3, 1.6, .5, 1), ajar 2.8s ease-in-out .5s infinite; }
  .lamplight { opacity: 0; transition: opacity .6s; } .lamplight.shines { opacity: calc(.15 + .7 * var(--level, 1)); }
  .crowd.lit .count { background: color-mix(in srgb, #ffc107 38%, var(--card-background-color)); } .crowd.lit small { color: inherit; } .crowd.lit .ring { box-shadow: 0 0 18px rgb(255 193 7 / 80%); }
  /* An alarm comes before everything else on the plan. */
  .mark.alarm, .crowd.alarm { z-index: 5; }
  .mark.alarm .dot { background: #d32f2f; color: #fff; border-color: #fff; box-shadow: 0 0 0 3px #d32f2f, 0 0 26px 8px rgb(211 47 47 / 65%); }
  .crowd.alarm .ring { box-shadow: 0 0 0 5px #d32f2f, 0 0 30px 10px rgb(211 47 47 / 60%); } .crowd.alarm .count { background: #d32f2f; color: #fff; } .crowd.alarm small { color: #fff; }
  .wave { position: absolute; left: calc(var(--size) / -2); top: calc(var(--size) / -2); width: var(--size); height: var(--size); box-sizing: border-box; border: 3px solid #d32f2f; border-radius: 50%; pointer-events: none; animation: wave 2.1s ease-out infinite; }
  /* A press of a button and news at the gateway: one wave, then it is quiet again. */
  .ping { position: absolute; left: calc(var(--size) / -2); top: calc(var(--size) / -2); width: var(--size); height: var(--size); box-sizing: border-box; border: 3px solid var(--primary-color); border-radius: 50%; pointer-events: none; animation: wave .9s ease-out both; }
  .ping.told { border-width: 2px; border-color: color-mix(in srgb, var(--primary-color) 70%, transparent); animation-name: told; }
  @keyframes told { from { transform: scale(1); opacity: .8; } to { transform: scale(1.9); opacity: 0; } }
  .ping.heard { animation: heard .8s ease-in both; }
  @keyframes heard { from { transform: scale(2.1); opacity: 0; } 60% { opacity: .85; } to { transform: scale(1); opacity: 0; } }
  .mark.draws .dot { color: #f9a825; } .mark.draws .dot ha-icon { animation: draws 1.6s ease-in-out infinite; }
  @keyframes draws { 50% { transform: scale(1.18); filter: drop-shadow(0 0 5px #ffc107); } }
  /* The gateway at work: a ring turns around it, the other way round while it is written to. */
  .mark.busy .dot::before { content: ""; position: absolute; inset: calc(var(--size) * -.2); border-radius: 50%; --work: var(--primary-color); background: conic-gradient(transparent 12%, var(--work)); mask: radial-gradient(farthest-side, transparent calc(100% - 5px), #000 calc(100% - 4px)); animation: turns 1.5s linear infinite; }
  .mark.busy .dot ha-icon { animation: draws 1.4s ease-in-out infinite; }
  .mark.writing .dot { background: #ef6c00; } .mark.writing .dot::before { --work: #ef6c00; animation-direction: reverse; }
  .mark.learning .dot { background: #43a047; } .mark.learning .dot::before { --work: #43a047; animation-duration: 3s; }
  .mark.offline .dot { background: #757575; } .mark.offline .dot::before { background: none; mask: none; border: 3px dashed var(--bad); animation: none; } .mark.offline .dot ha-icon { animation: none; }
  @keyframes turns { to { transform: rotate(360deg); } }
  /* Somebody moves: calm waves, as the detector would send them. */
  .mark.senses .dot { background: var(--primary-color); color: var(--text-primary-color, #fff); box-shadow: inset 0 0 0 2px var(--card-background-color), 0 0 16px color-mix(in srgb, var(--primary-color) 60%, transparent); }
  .crowd.senses .wave, .mark.senses .wave { border-width: 2px; border-color: var(--primary-color); }
  .fumes { position: absolute; left: calc(var(--size) * -.7); bottom: calc(var(--size) * .3); width: calc(var(--size) * 1.4); height: calc(var(--size) * 1.7); overflow: visible; pointer-events: none; }
  .fumes circle { fill: #59616b; opacity: 0; filter: blur(2px); transform-box: fill-box; transform-origin: center; animation: fumes 3.6s ease-out infinite; }
  @keyframes wave { from { transform: scale(1); opacity: .9; } to { transform: scale(3); opacity: 0; } }
  @keyframes fumes { 0% { opacity: 0; transform: translateY(0) scale(.5); } 25% { opacity: .75; } 100% { opacity: 0; transform: translate(6px, -34px) scale(1.7); } }
  .facts .live.alarm.alarm { background: #d32f2f; color: #fff; }
  /* The turning light of an alarm system. */
  .beam { position: absolute; left: calc(var(--size) * -1.6); top: calc(var(--size) * -1.6); width: calc(var(--size) * 3.2); height: calc(var(--size) * 3.2); border-radius: 50%; pointer-events: none; animation: turns 1.8s linear infinite;
    background: conic-gradient(rgb(255 23 23 / 75%), transparent 16% 34%, rgb(255 23 23 / 75%) 50%, transparent 66% 84%, rgb(255 23 23 / 75%)); -webkit-mask: radial-gradient(circle, #000 30%, transparent 70%); mask: radial-gradient(circle, #000 30%, transparent 70%); }
  @media (prefers-reduced-motion: reduce) { .wave, .beam { display: none; } .fumes circle { animation: none; } }
  :host([calm]) .wave, :host([calm]) .beam { display: none; }
  @keyframes travels { to { transform: translateY(6px); } }
  @keyframes swing { from { transform: rotateY(-28deg); } to { transform: rotateY(-58deg); } }
  @keyframes tilt { from { transform: rotateX(-14deg); } to { transform: rotateX(-34deg); } }
  @keyframes turned { 40% { transform: scale(1.16); } }
  @media (prefers-reduced-motion: reduce) { .mark .dot, .lamplight { transition: none; } .drawn .travel, .drawn .wing, .mark.turned .dot, .mark.turned .drawn.tick, .mark.ajar.ajar.ajar .dot, .mark.draws .dot ha-icon, .mark.busy .dot ha-icon, .mark.busy .dot::before { animation: none; } .ping { display: none; } }
  :host([calm]) *, :host([calm]) *::before, :host([calm]) *::after { transition: none !important; animation: none !important; }
  :host([calm]) .links .run { display: none; }
  /* The symbol tells what it is, so a number never takes its place: it sits small on the lower edge. */
  .mark .degrees, .mark .measured { position: absolute; left: 50%; bottom: calc(var(--size) * -.2); transform: translateX(-50%); padding: 0 calc(var(--size) * .1); border-radius: 99px; box-shadow: 0 0 0 1px color-mix(in srgb, var(--primary-text-color) 30%, transparent);
    background: var(--card-background-color); color: var(--primary-text-color); font-size: max(10px, calc(var(--size) * .27)); font-weight: 700; line-height: 1.35; white-space: nowrap; letter-spacing: -.02em; font-variant-numeric: tabular-nums; }
  .mark:not(.disabled) .dot:has(> .measured, > .degrees) > ha-icon { margin-bottom: calc(var(--size) * .16); }
  .mark.disabled .measured, .mark.disabled .degrees { display: none; }
  /* A blind has its slats as far down as they are. In the whole house it is too small for the number as well. */
  .house .mark.blind .measured { display: none; }
  .mark.blind .dot { background-image: repeating-linear-gradient(color-mix(in srgb, var(--primary-color) 38%, transparent) 0 2px, color-mix(in srgb, var(--primary-color) 16%, transparent) 2px 4px); background-size: 100% var(--shut); background-repeat: no-repeat; }
  .mark.alarm .degrees, .mark.alarm .dot:has(> .warns) > ha-icon { visibility: hidden; } .drawn.warns { display: grid; place-items: center; }
  /* The heating: warm air rises above a radiator, and the thermostat of its room glows with it. */
  .mark.calm .dot { color: var(--secondary-text-color); }
  /* Darker than the warmth around it, to stay readable. Only what heats itself is filled; a thermostat of the room just glows. */
  .mark.warm .dot { color: color-mix(in srgb, var(--warm) 60%, var(--primary-text-color)); }
  .mark.warm.heats .dot { background: color-mix(in srgb, var(--warm) calc(6% + 22% * var(--heat, 1)), var(--card-background-color)); }
  .mark .rising { position: absolute; left: calc(var(--size) * -.4); bottom: calc(var(--size) * .52); width: calc(var(--size) * .8); height: calc(var(--size) * .62); overflow: visible; pointer-events: none; }
  .mark .rising path { fill: none; stroke: var(--warm); stroke-width: 2.6; stroke-linecap: round; opacity: .9; animation: rising 2.4s ease-in-out infinite; animation-delay: calc(var(--since, 0ms) + var(--late, 0ms)); }
  .mark.warm .dot::after { content: ""; position: absolute; inset: calc(var(--size) / -10); border-radius: 50%; box-shadow: 0 0 calc(var(--size) * .4) calc(var(--size) * .12) color-mix(in srgb, var(--warm) calc(20% + 50% * var(--heat, 1)), transparent); animation: warmth 2.4s ease-in-out infinite; animation-delay: var(--since, 0ms); pointer-events: none; }
  @keyframes rising { 0% { opacity: 0; transform: translateY(7px); } 45% { opacity: .95; } 100% { opacity: 0; transform: translateY(-7px); } }
  @keyframes warmth { 0%, 100% { opacity: .35; } 50% { opacity: 1; } }
  .crowd .flame { position: absolute; left: calc(var(--size) * .2); top: calc(var(--size) * -.55); width: 24px; height: 24px; display: grid; place-items: center; border-radius: 50%; background: var(--warm); color: #fff; --mdc-icon-size: 16px; }
  .facts .live { justify-self: start; padding: 2px 12px; border-radius: 12px; font-size: 14px; font-weight: 500; background: var(--soft); } .facts .live[hidden] { display: none; }
  .facts .live.active { background: color-mix(in srgb, #ffc107 30%, transparent); }
  .facts .state.warm ha-icon { color: var(--warm); }
  @media (prefers-reduced-motion: reduce) { .mark .rising path, .mark.warm .dot::after { animation: none; } }
  .mark .tag { position: absolute; top: calc(var(--size) / 2 + 2px); left: 0; width: max-content; transform: translateX(-50%); display: grid; justify-items: center;
    padding: 1px 7px; border-radius: 9px; background: rgb(33 33 33 / 86%); color: #fff; font-size: 12px; line-height: 1.35;
    white-space: nowrap; font-variant-numeric: tabular-nums; }
  .mark:has(.measured, .degrees) .tag { top: calc(var(--size) * .7 + 2px); }
  .mark.above .tag { top: auto; bottom: calc(var(--size) / 2 + 2px); }
  .mark .tag .name { max-width: 130px; white-space: normal; text-align: center; overflow-wrap: break-word; hyphens: auto; } .tag.covered { visibility: hidden; }
  .mark:hover, .mark:focus-visible { z-index: 3; }
  .mark:focus-visible { outline: none; }
  .mark:focus-visible .dot { outline: 3px solid var(--primary-color); outline-offset: 2px; }
  .mark[aria-pressed=true] { z-index: 3; }
  .mark.mark[aria-pressed=true] .dot { box-shadow: 0 0 0 4px var(--primary-color); }
  .editing .mark { touch-action: none; cursor: grab; }
  .work:not(.editing) .mark { cursor: pointer; }

  /* A full room: how many devices, and on the ring how well they are heard. */
  .crowd { position: absolute; width: 0; height: 0; padding: 0; border: 0; background: none; z-index: 1; cursor: pointer; --size: clamp(46px, 10.5cqw, 88px); }
  .crowd .ring { position: absolute; left: calc(var(--size) / -2); top: calc(var(--size) / -2); width: var(--size); height: var(--size); display: grid;
    place-items: center; border-radius: 50%; box-shadow: 0 3px 10px rgb(0 0 0 / 28%); transition: transform .18s; }
  .crowd .count { display: grid; place-content: center; justify-items: center; width: calc(var(--size) * .87); height: calc(var(--size) * .87); border-radius: 50%;
    background: var(--card-background-color); color: var(--primary-text-color); font-size: calc(var(--size) * .34); font-weight: 600; line-height: 1; }
  .crowd small { font-size: max(9px, var(--size) * .15); font-weight: 400; color: var(--secondary-text-color); margin-top: min(2px, var(--size) * .03); }
  .crowd:hover .ring { transform: scale(1.06); }
  .crowd:focus-visible { outline: none; } .crowd:focus-visible .ring { outline: 3px solid var(--primary-color); outline-offset: 3px; }
  .sheet.whole { cursor: zoom-in; }
  .crumb { display: flex; align-items: center; gap: 12px; min-width: 0; }
  .crumb h2 { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .crumb .muted { flex: none; }
  .crumb .btn { flex: none; white-space: nowrap; }
  .open .mark { --size: clamp(34px, 7cqw, 58px); }
  .open.tight .mark .tag { padding: 1px 4px; font-size: 11px; }

  /* Direct links: solid and running where there is one, dashed where one is only planned. */
  .links { --link: #0b9bd6; --plan: #ef8300; z-index: 1; }
  .links path { fill: none; stroke-linecap: round; vector-effect: non-scaling-stroke; }
  .links .halo { stroke: var(--card-background-color); stroke-width: 9; opacity: .85; }
  .links .base { stroke: var(--link); stroke-width: 4; }
  .links .run { stroke: #fff; stroke-width: 7; stroke-dasharray: .1 52; filter: drop-shadow(0 0 3px var(--link)); animation: run 1s linear infinite; }
  .links .plan { stroke: var(--plan); stroke-width: 4; stroke-dasharray: 9 10; }
  .links .gone { stroke: var(--bad); stroke-width: 4; stroke-dasharray: 2 9; }
  @keyframes run { to { stroke-dashoffset: -52.1; } }
  .linking .mark, .linking .crowd { transition: opacity .25s; }
  .linking .mark.off { opacity: .25; } .linking:not(.picking) .crowd .ring { filter: grayscale(1) opacity(.55); }
  .linking:not(.picking) .crowd .count { color: var(--secondary-text-color); }
  .linking .glow { opacity: .35; }
  .door { position: absolute; z-index: 4; transform: translate(-50%, 0); box-sizing: border-box; display: flex; align-items: center; gap: 6px; min-height: 36px; padding: 0 12px; border: 2px solid #0b9bd6;
    border-radius: 20px; background: var(--card-background-color); color: var(--primary-text-color); font-size: 14px; font-weight: 500; cursor: pointer; box-shadow: 0 2px 10px rgb(0 0 0 / 18%); --mdc-icon-size: 18px; }
  .door.below { transform: translate(-50%, -100%); } .door ha-icon { flex: none; } .door span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .mark.mark.source .dot { box-shadow: 0 0 0 5px #0b9bd6, 0 0 22px 6px rgb(11 155 214 / 55%); }
  .mark.mark.linked .dot { box-shadow: 0 0 0 4px #0b9bd6; }
  .mark.mark.new .dot { box-shadow: 0 0 0 4px #ef8300, 0 0 18px 4px rgb(239 131 0 / 45%); }
  .mark.mark.gone .dot { box-shadow: 0 0 0 4px var(--bad); }
  .picking .mark.source { touch-action: none; cursor: grab !important; }
  .linkcard { display: grid; grid-template-columns: minmax(0, 1fr); gap: 14px; align-content: start; }
  .linkcard > .spread { flex-wrap: nowrap; align-items: flex-start; } .linkcard > .spread h2 { min-width: 0; overflow-wrap: anywhere; } .linkcard > .spread button { flex: none; }
  .linkcard ul { padding: 0; list-style: none; display: grid; gap: 8px; }
  .linkcard li { display: flex; align-items: center; gap: 10px; min-width: 0; --mdc-icon-size: 20px; }
  .linkcard li > span { flex: 1; min-width: 0; overflow-wrap: anywhere; }
  .linkcard li button { min-height: 40px; width: 40px; }
  .linkcard i { flex: none; width: 26px; border-top: 4px solid #0b9bd6; border-radius: 2px; }
  .linkcard i.new { border-top: 4px dashed #ef8300; border-radius: 0; } .linkcard i.gone { border-top: 4px dotted var(--bad); border-radius: 0; }
  .linkcard .chip { font-size: 15px; }
  .setting { display: grid; gap: 4px; } .setting input { width: 100%; box-sizing: border-box; } .setting input[aria-invalid=true] { border-color: var(--bad); }
  .linkcard .warn { display: flex; gap: 8px; align-items: flex-start; padding: 10px 12px; border-radius: 12px; background: color-mix(in srgb, var(--near) 16%, transparent); }
  .linkcard .warn ha-icon { flex: none; color: var(--near); }
  .linkcard .good { display: flex; gap: 8px; align-items: center; font-weight: 500; } .linkcard .good ha-icon { color: var(--good); }
  @media (prefers-reduced-motion: reduce) { .crowd .ring, .linking .mark, .linking .crowd { transition: none; } .links .run { display: none; }
    .run, .btn, .chip { transition: none; } .run:active, .btn:active, .chip:active { transform: none; } .garden .waves { animation: none; } }

  .legend { display: flex; flex-wrap: wrap; gap: 8px 18px; font-size: 14px; --mdc-icon-size: 20px; }
  .legend span { display: inline-flex; align-items: center; gap: 6px; }
  .legend ha-icon { color: var(--tint, inherit); }
  .prompt { position: sticky; top: calc(var(--header-height, 56px) + 52px); z-index: 1; display: flex; flex-wrap: wrap; gap: 8px 12px;
    align-items: center; padding: 10px 14px; border-radius: 14px; border: 1px solid var(--primary-color);
    background: var(--card-background-color); }
  .prompt p { flex: 1 1 180px; font-weight: 500; }
  .facts { display: grid; gap: 6px; }
  .facts .state { display: inline-flex; align-items: center; gap: 6px; font-weight: 500; --mdc-icon-size: 20px; }
  .facts .state ha-icon { color: var(--tint); }
  .facts .good, .facts .warn { display: flex; gap: 8px; align-items: flex-start; --mdc-icon-size: 20px; } .facts .good ha-icon { color: var(--good); } .facts .warn ha-icon { color: var(--near); }
  .facts > .btn, .facts > .row { justify-self: start; margin-top: 4px; }
  .house { position: relative; width: 100%; overflow: hidden; background: linear-gradient(color-mix(in srgb, var(--primary-color) 7%, transparent), transparent 60%); }
  .storeys, .house .links { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; }
  .house .links { pointer-events: none; z-index: 2; }
  .storeys .plate path, .storeys .plate rect { fill: #59626d; stroke: #59626d; stroke-width: 26; stroke-linejoin: round; }
  .storeys .plain rect { fill: var(--card-background-color); }
  .storeys .column { stroke: var(--secondary-text-color); stroke-width: 1; stroke-dasharray: 3 5; opacity: .55; }
  .storeys .room-name { font-size: 12px; font-weight: 500; text-anchor: middle; fill: var(--primary-text-color); paint-order: stroke; stroke: color-mix(in srgb, var(--card-background-color) 70%, transparent); stroke-width: 3px; }
  .house .mark, .house .crowd { --size: var(--dot); z-index: 3; }
  .house .crowd { --size: calc(var(--dot) * 1.25); } .house .crowd small { display: none; } .house .crowd .count { font-size: calc(var(--size) * .4); }
  .house .mark::before { width: 34px; height: 34px; left: -17px; top: -17px; }
  .house .mark .tag { font-size: 11px; }
  .storey-name { position: absolute; z-index: 3; display: flex; align-items: center; gap: 6px; min-height: 28px; padding: 0 4px; border: 0; background: none; color: var(--primary-text-color);
    font-size: 15px; font-weight: 600; cursor: pointer; --mdc-icon-size: 18px; }
  .storey-name:hover { text-decoration: underline; }
  .settings { display: grid; grid-template-columns: minmax(0, 1fr); }
  .settings > div { display: grid; grid-template-columns: minmax(0, 1fr); gap: 6px; padding: 10px 0; border-top: 1px solid var(--divider-color); }
  .settings .head { font-weight: 500; } .settings .tight { display: grid; gap: 2px; }
  .settings select, .settings input { width: 100%; min-width: 0; box-sizing: border-box; }
  .settings [hidden] { display: none; }
  .side { display: grid; gap: 16px; grid-template-columns: minmax(0, 1fr); }
  .side .card, .stage > .card { display: grid; gap: 12px; grid-template-columns: minmax(0, 1fr); }
  .side input { width: 100%; }
  .more summary { cursor: pointer; min-height: 32px; font-weight: 500; } .more .choices { padding-top: 6px; }
  .opening { position: absolute; z-index: 2; box-sizing: content-box; padding: 7px; border: 2px solid transparent; border-radius: 8px; background: none; transform: translate(-50%, -50%); cursor: grab; touch-action: none; }
  .opening:hover, .opening:focus-visible { border-color: var(--primary-color); } .opening[aria-pressed=true] { border-color: var(--primary-color); background: color-mix(in srgb, var(--primary-color) 22%, transparent); }
  @media (pointer: coarse) { .opening { padding: 16px; } }
  .maybe { position: absolute; inset: 0; z-index: 3; width: 100%; height: 100%; pointer-events: none; overflow: visible; }
  .maybe path { fill: color-mix(in srgb, var(--primary-color) 6%, transparent); stroke: var(--primary-color); stroke-width: 2; stroke-dasharray: 3 5; stroke-opacity: 0.55; vector-effect: non-scaling-stroke; }
  .maybe path.asked { fill: color-mix(in srgb, var(--primary-color) 24%, transparent); stroke-width: 3; stroke-dasharray: 9 6; stroke-opacity: 1; animation: maybe 1.1s linear infinite; }
  @keyframes maybe { to { stroke-dashoffset: -15; } } .maybe.still path { animation: none; }
  .question { position: absolute; z-index: 4; width: 30px; height: 30px; padding: 0; border: 2px dashed var(--primary-color); border-radius: 50%; background: var(--card-background-color); color: var(--primary-text-color); font: inherit; font-weight: 700; cursor: pointer; transform: translate(-50%, -50%); }
  .question[aria-pressed=true] { border-style: solid; background: color-mix(in srgb, var(--primary-color) 82%, #000); color: var(--text-primary-color, #fff); } @media (pointer: coarse) { .question { width: 40px; height: 40px; } }
  .openings h3 { margin: 0 0 4px; font-size: 1em; }
  .sign { position: absolute; z-index: 1; width: 26px; height: 26px; margin: -13px; padding: 0; display: grid; place-items: center; border: 1.5px dashed var(--secondary-text-color); border-radius: 50%;
    background: color-mix(in srgb, var(--card-background-color) 82%, transparent); color: var(--secondary-text-color); --mdc-icon-size: 15px; }
  .sign:hover, .sign[aria-pressed=true] { z-index: 3; border: 2px solid var(--primary-color); color: var(--primary-color); background: var(--card-background-color); }
  .counts { list-style: none; padding: 0; display: grid; gap: 4px; --mdc-icon-size: 18px; } .counts li { display: flex; gap: 8px; align-items: center; } .counts ha-icon { color: var(--secondary-text-color); }
  .pages { display: grid; gap: 12px; width: 100%; grid-template-columns: repeat(auto-fill, minmax(120px, 1fr)); }
  .page { display: grid; gap: 6px; justify-items: center; align-content: end; padding: 8px; border: 2px solid var(--divider-color); border-radius: 12px; background: var(--card-background-color); }
  .page canvas { max-width: 100%; height: auto; background: #fff; } .page[aria-pressed=true] { border-color: var(--primary-color); background: var(--soft); font-weight: 500; }
  .waiting { display: grid; gap: 6px; max-height: 60vh; overflow-y: auto; padding: 3px; }
  .waiting h3 { padding-top: 8px; }
  .waiting button { display: flex; align-items: center; gap: 10px; width: 100%; min-height: 44px; padding: 6px 12px; text-align: left;
    border: 1px solid transparent; border-radius: 12px; background: var(--soft); overflow-wrap: anywhere; --mdc-icon-size: 20px; }
  .carried { position: fixed; z-index: 9; width: 40px; height: 40px; margin: -20px; display: grid; place-items: center; border-radius: 50%; pointer-events: none;
    background: var(--card-background-color); color: var(--primary-color); box-shadow: 0 0 0 2px var(--primary-color), 0 4px 14px rgb(0 0 0 / 40%); }
  .waiting button ha-icon { flex: none; color: var(--primary-color); }
  .waiting button[aria-pressed=true] { border-color: var(--primary-color); font-weight: 500; }
  @media (max-width: 600px) {
    .views.main { width: 100%; } .views.main a { flex: 1 1 auto; padding: 0 8px; }
    .intro { display: none; }
    .tools { flex-wrap: nowrap; } .tools .views button { padding: 0 11px; } .tools > button { padding: 0 14px; }
    /* One line however many floors there are. */
    .crumb { gap: 8px; } .crumb .btn { padding: 0 12px; } .crumb h2 { font-size: 18px; }
    .floors-row { flex-wrap: nowrap; overflow-x: auto; margin: 0 -16px; padding: 3px 16px; } .floors-row .chip { flex: none; }
  }
`;
