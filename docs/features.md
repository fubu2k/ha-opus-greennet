# All features

The short version is in the [README](../README.md#features).

- **Local and fast.** One event stream from the gateway delivers every telegram
  within a fraction of a second, including wall switches, rocker presses and
  commands from the OPUS app or HomeKit. No cloud, no MQTT broker.
- **Automatic discovery** of the gateway in the local network and of all
  devices paired with it; newly paired devices appear without a restart.
  Devices the gateway has only found but not yet taken over are left out;
  each one appears under Repairs and can be taken over from there after a
  confirmation.
  Upgrades from the MQTT versions find the gateway on their own.
- **Lights, switches, blinds, heating areas, sensors and window handles**, with
  per-button rocker events for automations.
- **Reliable commands.** Every command waits for the gateway's acknowledgement
  and is confirmed with status checks.
- **Recovers on its own** after network outages or gateway restarts and
  resynchronises every device.
- **Diagnostics** with redacted downloads, plus actions for device
  configuration (ReCom) and [on-demand status queries](examples.md#request-a-device-status-update).
- **Gateway backup and restore.** Administrators can save encrypted backups
  and preview changes. Writing names, settings and links back to a device
  requires write access and confirmation. Start with **Thorough backup** off
  to avoid extra radio traffic. See the [backup page](backup-page.md). An opened
  backup can be printed as an emergency sheet with all actuators by room, or
  downloaded as a device list (CSV); both name the
  [article number](backup-page.md#article-numbers) of the actuators it is known for. A project file of the OPUS ConfigTool can be
  compared with the gateway. A new actuator can take the place
  of a broken one, with its settings, links and entity IDs.
  If you like, it runs [at night, but only after a change](backup-page.md#automatic-backup).
  It can also [warn you](backup-page.md#warning-about-unexpected-changes) if something
  was changed on the gateway that you have not confirmed.
- **Backup of what Home Assistant keeps around your devices:** names, areas,
  helpers, automations and dashboards, for when the gateway entry was deleted.
  Two backups of the same kind can be compared to see what changed.
- **Copy settings** from one actuator to others of the same type, or keep them as a
  template such as "Socket standard" and use it later. Old and new values are shown
  first.
- **A copy on your NAS.** Every encrypted backup can also go to a
  [network storage of Home Assistant](backup-page.md#copy-on-a-network-storage).
- **Set up a new actuator step by step:** learn it in, give it a name and a room, set
  it, check how well the gateway hears it, back up. Found devices are only taken over
  if you choose them, and every later step can wait; see
  [Backup page](backup-page.md#setting-up-a-new-actuator).
- **Undo for all of this.** The page saves the present state before it writes anything.
- **Rooms as areas.** The rooms stored on the gateway can be
  [taken over as areas](devices.md#gateway-rooms-as-areas); you choose the
  devices, nothing is assigned on its own.
- **Find an actuator:** on the page, or under Settings. It switches a chosen switch, socket or dimmer over for about
  two seconds and restores its previous state, after a confirmation that names it.
  See [docs/devices.md](devices.md#finding-an-actuator).
- **Start page.** The page in the sidebar opens with what waits for you and the
  things you can do, so nobody has to know which tab a task belongs to.
  Six tasks are in sight, the others fold out in groups. The page moves softly; a switch on it turns the animations off.
- **Devices and system check.** A tab of the page in the sidebar shows for every device whether all is
  right, something stands out or there is a problem, and what to do about it;
  see [System check](system-check.md). You can keep a note about each actuator there,
  and tick off what stands out but is fine for you. The list shows what each device is doing, as the floor plan does:
  a lamp glows, a blind tells how far it is open, an open window is orange.
- **A message when something is wrong.** Sensors tell how the installation and its backups are doing,
  and a ready-made blueprint sends a message to your phone; see
  [Sensors for automations](system-check.md#sensors-for-automations).
- **Reception over the last days.** The same tab shows how strongly each device was received
  on each day, directly and through a repeater, and suggests where a repeater may be worth it.
  It counts the telegrams that arrive anyway and sends nothing;
  see [Reception over the last days](system-check.md#reception-over-the-last-days).
- **Operating hours and switching.** Each light, switch and blind counts how long it was on
  and how often it switched, from the update on;
  see [Operating hours and switching](system-check.md#operating-hours-and-switching).
- **Who controls what.** Another tab shows which wall switch or sensor directly controls
  which actuator; the tab with the devices shows how well the gateway receives each of them. Press a wall
  switch to find it there, and give a name to one the gateway does not know. Nothing
  is sent to the gateway or over the radio; see [Link plan](link-plan.md).
- **What works without Home Assistant.** For every lamp, socket and blind the page tells which
  button still switches it when Home Assistant, or the gateway as well, is down, and which
  automations are missing then; see
  [When Home Assistant is down](link-plan.md#when-home-assistant-is-down).
- **Link wall switches, motion and smoke detectors** to actuators, also as *all off* for a
  whole floor. Such a link works without Home Assistant and without the gateway; see
  [Linking wall switches and sensors](backup-page.md#linking-wall-switches-and-sensors).
- **Floor plan.** Upload a picture of each floor. The page suggests the rooms, puts the
  devices into them and shows in colour how well each one is received. Rooms can have any shape,
  also with slanted walls and round corners. On the plan you see what a wall switch or sensor
  controls directly, and link more by drawing a line. Plans can be saved as a file, are part of the backup and are printed on the emergency sheet; see [Floor plan](floor-plan.md).
- **House dashboard.** Show the floor plan as a page of its own to switch lights, blinds and heating,
  also on a tablet at the wall, with a large display to read from afar. Without a floor plan it lists your rooms. It switches all lights off at once, for the house or a room, starts the
  scenes you choose, takes in devices of other brands and shows which automation switches
  what; nothing of OPUS can be changed there. See [House dashboard](house-dashboard.md).
- **Measuring blinds.** *Calibrate a blind* measures how long a blind really
  travels while you watch it, and stores the result after your yes; see
  [Measuring the travel time](blind-times.md).
- **Support package.** One report for the support of the manufacturer or your electrician:
  an overview in front, technical details for the developers of the gateway behind it,
  without passwords and keys. You look at it and pass it on yourself;
  see [Support package](support-package.md).
- **Testing a repeater.** *Test a repeater* switches the repeater of one device on and
  off by days, asks up to eight actuators once an hour and says in the end whether it
  helped. Afterwards the mode is as before; see [Testing a repeater](repeater-trial.md).
- **UI setup** with re-authentication and reconfiguration; English and German.
