# Devices and the system check

The tab **Devices** of the **Opus GreenNet Bridge** page in the sidebar
(administrators only) lists every device by room, with what it is and the result
of the system check. Filters show only one result; **Device type** folds out the
filters by kind of device. A lamp that is on glows yellow, the more the brighter it is, and at a dimmer shows its brightness as a number, a
socket that is on is filled with blue, and a blind shows when it moves and
how far it is open, as a number on its sign (100 % is fully open; without a reported
position, or with several blinds on one device that differ, there is no number); the page reads this from Home Assistant and sends nothing. Whatever
colour the LED of a switch has, red on the page always means an alarm. A smoke
or water detector turns red while it raises the alarm, a motion detector sends waves
while somebody moves, an open window is strong orange and glows softly, a tilted one is a lighter orange, both with a wing that swings, while a closed one has a green tick, a contact or handle on a door shows a door, a current clamp pulses while
something draws power, and warm air rises above a radiator whose valve is open, which also shows how far. A heating actuator with
several circuits (CosiTherm) tells how many of them are on. An actuator
that the floor plan knows as an [alarm system](floor-plan.md#show-an-alarm-system-or-a-siren) turns red with a turning light while its output is on. A wall
switch shows a short wave when it is pressed, a sensor its values and a gentle wave when
one is new. The looks and words are those of the [floor plan](floor-plan.md). Opening
a device shows what stands out, what you can do with it (find it, copy its
settings, replace it, see who controls it, calibrate a blind), its note, its data,
its [reception over the last days](#reception-over-the-last-days) and its radio log. **Reception** at the top shows how well the gateway hears
every device, see [Link plan](link-plan.md#reception), and **Floor plan** next to it shows the same on a [plan of your home](floor-plan.md). **Set up a new device**
starts the [guide for a new actuator](backup-page.md#setting-up-a-new-actuator).

The system check gives every device one of these results:

| Result | Meaning |
|--------|---------|
| Problem | The device probably does not work as it should |
| Worth a look | It works, but something stands out |
| Too little data | The gateway knows nothing that could be rated |
| All right | Nothing stands out |

Each finding says in one sentence what to do. **Data and age** shows how old the
data is and what is not known yet.

## No radio, no changes

Opening the tab or pressing **Check again** reads the gateway's device list
once (`GET /devices`), the same request the integration sends every 30 minutes.
The gateway answers from memory: no device is asked over the radio and nothing
is written. The result is therefore as old as the gateway's data. Many gateways
read their actuators once a night, so a repaired link may only show the next day.

## Radio log

**Radio log** below a device lists what the gateway received from it and sent to it,
newest first: the time, the content in words, the way (direct or through one or two
repeaters) and the signal strength. Above the list stand the number of received
telegrams, the median and the weakest value for each way. That tells whether a
device needs its repeater, and how reliably it is heard directly.

The log is read from the gateway's memory when you open it or press **Read again**
(`GET /devices/{id}/telegrams`), for this device only. It sends nothing over the
radio. It reaches back to the last restart of the gateway, usually the one at night,
and shows at most the newest 500 telegrams. Status queries of the gateway are
hidden until you switch them on. The usual values of a blind (not blocked, no
reference run, angle unchanged) are left out next to other content. A sent telegram has no signal strength. A value of a
function the integration does not know is not shown, only its name.

## Operating hours and switching

Below each light, switch and blind, **Operating hours and switching** counts like the
odometer of a car, for each output:

| Device | Time | Count |
|--------|------|-------|
| Light, dimmer, switch, socket | How long it was switched on | How often it was switched on. One cycle is on and off again |
| Blind | About how long the motor ran: from the report that it moves to the report of its new position | Its runs. Turning only the slats counts as well |

- It does not matter who switched: Home Assistant, a wall switch or another app.
- Counting uses what the devices report anyway: no request to the gateway and no radio
  telegram. It starts with the version that brought this feature. What a device did
  before is not known.
- Time without a connection to the gateway is not counted, for example while Home
  Assistant restarts. If an output that was off is found on afterwards, or a blind elsewhere,
  that counts once; more than one change in between cannot be seen.
- If the report at the start or at the end of a blind's run is missed, the run counts
  without a time, or with the time until the blind answered a status query.
- The counts are kept in `.storage/opus_greennet.usage.<entry>`, written at most every
  15 minutes and when Home Assistant stops. A crash or power failure can lose up to
  about 45 minutes.
- They belong to the device ID: a device that is taught in again goes on counting, a
  replacement starts at zero. Deleting a device in Home Assistant deletes its counts,
  removing the gateway all of them.

## Reception over the last days

A single value says little: reception changes from hour to hour. Home Assistant
therefore counts every telegram that arrives, by day and signal strength, apart for
those heard directly and those a repeater passed on. **Reception over the last days**
shows this in two places:

- below each device in the list, as a chart with the typical value of each day (median)
  and a line from the weakest to the strongest telegram,
- on **Reception** at the top, for all devices. Those a repeater may help come first.

| Hint | When, over the last 7 days |
|------|----------------------------|
| A repeater may be worth it | The median of the direct telegrams is weak, and no repeater passes its telegrams on: not on at least 2 days, or not any more |
| A repeater closer to the gateway may be worth it | What a repeater passes on arrives weakly, and one of these: weak directly, never heard directly, or at least half of the telegrams came through the repeater |
| Reception varies | The median is fine, but on at least 2 days it was weak, and no repeater helped |
| A repeater helps | Good through a repeater, and one of these: weak directly, never heard directly, weak on at least 2 days, or at least half of the telegrams came through the repeater |
| No repeater needed | None of the above |
| Not enough data yet | Fewer than 5 telegrams, or fewer than 3 days with a telegram. Without a repeater that is still active only direct telegrams count |

*Weak* means the same as in the system check. The hints are suggestions. The gateway
does not say which repeater passed a telegram on, and the integration does not know
where the devices are. It names up to two devices in the same room that the gateway
hears well and whose repeater is known to be switched off. Without one it only
describes where to look. Nothing is switched on by itself: use *Repeater mode* of the
device in Home Assistant, which needs
[write access](../README.md#write-access-to-device-settings), or let
[Test a repeater](repeater-trial.md) find out whether it helps.

- Counting sends nothing over the radio and asks the gateway for nothing. It starts
  with the version that brought this feature, so the first hints take three days.
- 30 days are kept, in `.storage/opus_greennet.reception_days.<entry>`. The file is
  written at most every 6 hours and when Home Assistant stops, to spare an SD card. A
  crash or power failure can lose the telegrams since then. On a small screen the
  chart shows the last 14 days, the table below it all of them.
- Telegrams that arrive while Home Assistant is off are missing. Telegrams whose way the
  gateway does not tell are not counted.
- Deleting a device in Home Assistant or at the gateway deletes its days, removing the
  gateway all of them. A device that is only missing from the device list keeps them.
- The page asks anew when **Reception** is opened and after a lost connection. It names a
  gateway that is not connected and asks again for about two minutes.

## Ticking off what is fine

**Fine for me** on the start tab or below a device ticks off what stands out there. The
device then counts as *All right* and no longer waits on the start tab. The filter
**Ticked off** on this tab shows these devices; **Do not tick off any more** takes it back.

- It comes back by itself when something changes there: another unknown or deleted
  device in the links, other contradictory settings, a new silence after the device was
  heard again, or a clearly weaker reception than when it was ticked off: 5 dB between
  two medians of several telegrams, 11 dB while only a single telegram is known.
  The comparison is always with the values of the first tick: ticking off something else
  at the same device later does not move that line. A wall switch that was unknown when
  ticked off comes back if it was learned in and deleted since.
- Problems, low batteries and messages of the device itself cannot be ticked off. If a
  device has one of these too, nothing can be ticked off there until it is solved.
- It is kept in Home Assistant only (`.storage`), survives a restart and holds for all
  administrators. It is not part of the backup of the page. Deleting the device or the
  gateway entry in Home Assistant deletes it as well.
- Nothing is sent to the gateway or the device.

## Sensors for automations

The device of the gateway has three sensors, so that you hear of a problem without
opening the page. A [blueprint](examples.md#blueprints) sends their news to a phone.

| Sensor | Shows |
|--------|-------|
| System state | *All right*, *Worth a look*, *Problem* or *No connection to the gateway*. The attributes name the devices (`devices`, `problems`) and unexpected changes (`unexpected_changes`), and since when there is something new (`since`, `problem_since`). `devices_since`, `problems_since` and `changes_since` have the time of each |
| Backup state | *All right*, *Last backup damaged*, *Automatic backup failed*, *Last backup incomplete*, *No backup yet* or *Not copied to the network storage*. The attribute `problems` has all that apply, and since when |
| Last backup | When the last complete backup of the gateway was made. The attribute `home_assistant` has the same for Home Assistant |

- The system state comes from the same check as this tab, every 30 minutes and one
  minute after a start. It reads the gateway's device list once and sends nothing by
  radio.
- Something counts once two checks in a row found it, so it can show up to an hour
  later than on this tab. When it is gone, it is gone with the next check. If it comes
  back within a day, it is not new and the blueprint does not report it again.
- What you tick off no longer counts, at once. If Home Assistant cannot read what was
  ticked off, only what cannot be ticked off counts.
- A sensor that cannot find out anything keeps its last state at first. After three
  failed checks in a row, about 90 minutes after the last good one, it shows *Unknown*
  until a check works again. The blueprint sends no message for that.
- A failed automatic backup counts after its last attempt of the night, a network
  storage that is off after about 35 minutes.
- A lost connection that outlasts a restart of Home Assistant is reported once more. A
  message is sent once: if the phone cannot be reached then, it is not repeated.
- The names of the devices are attributes, which all users of Home Assistant can see.
- A backup file does not tell its gateway. With several gateways a backup made by hand
  counts for each of them.
- A backup you uploaded from a file does not count, it can be from another gateway.
- Without the page in the sidebar there is only the system state.

## Notes about actuators

**Add a note** below an actuator keeps up to 500 characters about it, for example
"socket behind the cupboard, switches the pump". The search on this tab finds it.

- The note is kept in Home Assistant, in the options of the gateway entry. Nothing is
  sent to the gateway or the actuator.
- It is printed on the [emergency sheet](backup-page.md#emergency-sheet) and stands in
  the device list (CSV). Both leave Home Assistant unencrypted, so do not write a
  password in a note.
- It is part of the Home Assistant backup of the page, and moves along when you
  [replace an actuator](backup-page.md#replacing-an-actuator).
- It stays while the gateway does not list the actuator. Deleting the device in Home
  Assistant deletes its note as well.
- Only administrators see and change notes. They are not in the log or in the
  diagnostics.

## What is checked

| Check | Devices | Result |
|-------|---------|--------|
| Reception: median of the direct telegrams, or the last known value while none arrived directly | all | -82 dBm or weaker (actuators) or below -85 dBm (others): worth a look. Below -95 dBm: problem, because the gateway then refuses to configure the device |
| No contact for more than 7 days | actuators (D2-01, D2-05) | worth a look |
| Link to the gateway is missing in the device | actuators | problem |
| Link to a deleted or unknown device, unless you named it in the [link plan](link-plan.md) | actuators and heating zones | worth a look |
| Contradictory settings, such as a holding time shorter than the travel time | actuators | worth a look |
| What the device reports itself | all | low battery (or 10 % and less), power failure, deactivated or missing temperature: worth a look. Any other fault: problem |
| The gateway no longer lists the device | all | problem |
| Home Assistant has not added the device yet | all | too little data; happens by itself within about 30 minutes |

- **Weak directly, good through a repeater** is named, but it is no fault and the
  device stays *All right*, as long as the repeater passed something on within a day
  of the last direct telegram. **Data and age** shows both values.
- **Rarely heard devices are normal.** Wall switches, sensors and battery
  devices are never rated by the time of their last telegram.
- **Unknown is not a fault.** A missing value is listed as not known.
- "Last contact" is the last telegram or the last time the settings were read,
  whichever is newer.
- The limit of -82 dBm comes from one installation with firmware 1.21.30: there
  only actuators with an average of -82 dBm or weaker failed to answer. One
  value is a snapshot; reception varies.
- Some devices always list an empty table of receivers. An empty table counts
  as a missing link only if another device of the same type names the gateway.
- A wall switch that was linked directly to an actuator may be unknown to the
  gateway. If it is in use, [tick the finding off](#ticking-off-what-is-fine).
- The gateway is recognised by its EURID and by the addresses of its base ID.
  While the base ID is not known, a table with other receivers is not rated.
- A link from an address in the range EnOcean keeps for base IDs (FF800000 and
  up) is never reported as unknown: it is this gateway, another one or a radio
  stick, not a wall switch.
- If the clocks of gateway and Home Assistant differ by more than an hour, the
  time of the last contact is not rated.
- A gateway that is still starting is asked again every few seconds; the others
  are read once.
- Battery warnings of heating units are not shown, because units without a
  battery send them too.
- Timer settings are only compared while the switch is in timer mode.
- Of an unknown linked device only the last four characters of the ID are shown,
  because it can be another gateway, whose ID is its first password.
