# House dashboard

The house dashboard shows your [floor plan](floor-plan.md) as a page of its own in the sidebar, to
look at and to switch from every day, for example on a tablet at the wall. Without a floor plan
it lists your rooms, see [Without a floor plan](#without-a-floor-plan). Rooms, devices, symbols
and animations are those of the floor plan.

## Switch it on

It is off at first. Tap **House dashboard** below the floor plan, which opens **Edit > Plan**, and tick **Show as a dashboard of its own**. Once it is on, the same button opens the dashboard.
Without a floor plan the same card is on the **Floor plan** page.
**My home** then appears in the sidebar; you can drag it to its place like any other entry.

All users of your Home Assistant see the page, with the plans and pictures. Only administrators can
switch it on or off and add devices.

## Without a floor plan

The page lists your rooms with what is going on in each of them. On a phone a tap opens a room, on a larger
screen all rooms are open. Lights and sockets have a switch beside their name, blinds have up, stop and down.
A tap on the name opens the rest: brightness, slats, temperature, and what controls the device. Garage doors, gates and
devices with several outputs are only operated there. Wall switches and disabled devices are not listed. As soon as there is
a floor plan, it takes the place of the list.

## Room, floor and whole house

- Tap a room to see only that room, with its devices, and their names unless **Names** is switched off. A name that would cover another device is left out; a tap on the device tells it.
- The button with the arrow above the plan leads back to the floor.
- With more than one plan, **Whole house** is the first button beside the floors (**House** on a phone): all floors above each other, the garden beside or below them. A tap on a floor opens it. Nothing is switched there, because the symbols are too small to hit the right one.
- On a phone a room fits on the screen. Only if two devices are too close for a finger, it gets wider, and you swipe sideways.

## Switch devices

- A tap on a lamp switches it. Hold it to only open its controls.
- Hold the symbol of a lamp that can be dimmed, a blind or a heating for half a second and pull up or down. A large
  slider shows the new value, and one command is sent when you let go. Let go at the old value, or press Escape, and
  nothing is sent. A heating changes by at most 6 degrees with one pull, and by less if its
  symbol is close to the edge of the screen; just pull again. The same sliders and buttons are on the card
  of the device. Garage doors, gates, locks and devices with several such outputs have no slider at the symbol.
- With a finger you feel it: when the slider appears, at every percent of a lamp or a blind and every step of a heating, stronger
  at both ends, when a command is sent and when Home Assistant refuses it. A short double pulse and a green ring
  tell that a lamp, socket or blind of the gateway reported what it was told, a different pulse and a dashed orange
  ring that it did not. For a lamp that takes up to half a minute, for a blind longer. The page then only tells
  you: it never repeats a command. The sliders on the card do the same. This needs the Home Assistant app on an iPhone or an Android phone with vibration, or
  a browser on Android with **Vibrate** switched on in your user profile. An iPad has no hardware for it.
- Everything else opens a card with buttons first, so that no fridge goes off by accident: blinds with
  up, stop, down and position, heating with its temperature, sockets with on and off.
- A blind of the gateway that is on its way to a position says so, for example **Moving to 39 %**, whoever
  sent it there. All the way up or down it says **Opening** or **Closing**. The gateway has to know its travel time.
- Locks, garage doors and gates ask once more.
- An output marked as an [alarm system](floor-plan.md#show-an-alarm-system-or-a-siren) shows its state
  and is never switched from here.
- The last button on the card of a device opens the window Home Assistant has for it: **Colour and more**
  for a lamp with colours, **Slats and more** for a blind with slats, **Mode and more** for a heating or an air
  conditioner, **See the picture** for a camera, and **History and more** for everything else, also for a
  sensor that only reports. Locks, garage doors, gates and alarm systems have no such button, because
  that window would open or switch them without asking.

## All lights off

Tap **Lights** in **In the house now**. The list tells which lamps are on, room by room, and a tap on one
leads to it. **All lights off** switches off every lamp that is on the plans, on all floors, **Off** beside a room those
of that room. A lamp that was not put on a plan is not switched.
Two lamps at one device are two lines, each in the room its entity has in Home Assistant.
Only lamps go off: a socket stays on, also one that is called a lamp, unless Home Assistant shows it as a light.

## Scenes

An administrator taps **Adjust the dashboard** below the list beside the plan, then **Choose scenes**, and ticks up to six scenes or scripts
of Home Assistant. Each gets a button above the plan, for example *Good night*. A tap starts it at once
and the button shows a tick; if the user may not start it, the page says so.

A scene does what was put into it in Home Assistant. If it switches the output of an alarm system, the
button does that too, so choose only what every user of the dashboard may start.

## Show only what matters

**In the house now** lists the devices in groups, each with how it is doing: lights, blinds, windows and doors,
heating, sockets, TV and music, safety, electricity, garden, and wall switches. A tap on a group lists what is on
or open in it. Groups that are not in the house are not listed. A coloured symbol says that something is on or
open in the group, a grey one that nothing is. Red is only used for an alarm. Devices whose state nobody knows are
counted as *not known* and named in the list; on the plan they have a dashed edge and a question mark.

**All good?** is for leaving the house or going to bed. It lists only what still needs a look: an alarm, open windows,
doors and water taps, locks that are not locked, lights, a running oven, coffee maker, TV or speaker. The lights go off
from there with one tap. Lights of the same name are listed with their room. What does not tell its
state is listed as not known, never as off, shut or quiet: windows, doors, locks, lights and detectors. After a
restart that can be the case until the device reports for the first time.
Sockets, blinds and heating are not judged. Only devices on your plans are checked, or all of them if there is no plan.

**What happened?** lists the last events of 24 hours from the history of Home Assistant: lights, blinds, windows, doors,
locks and alarms. What happens together, for example all lights going off, is one line, and so is a lamp or a blind that
changes again within 15 minutes each time. Two lamps or blinds at one device have a line each, with their own names. The six newest are there at once, the older ones by a tap. Every user of Home Assistant can
open it and sees the devices this user may see. Without the recorder of Home Assistant there is no list.

**Find a device** looks through the names, rooms, floors and kinds of the devices on your plans. **Show** opens the floor
with the device.

Whoever chooses a device there or in one of these lists sees it call from the plan: for six seconds rings spread from it and the
other devices step back. An alarm never steps back.

After **Show** in the search it calls for 15 seconds, and a finger can feel for it like a metal detector: hold it on the plan
for half a second, then move it. The nearer it comes, the faster it pulses, and right at the device one strong
pulse and **There it is!** tell so. A sign beside the finger shows the same for tablets and computers that cannot vibrate. Nothing is switched
or set while a finger feels, not even when it starts or ends on a lamp or a blind.

**Adjust the dashboard** below the list tells what the plan shows. Every group has an eye there: a tap hides its
devices on the plan or shows them again. Every user can do that; only administrators see the buttons for scenes
and devices of other brands below it. **Done** leads back to the list.

- At first the plan leaves out what only reports: safety, electricity, garden and weather, wall switches. Their line still tells their state.
- An alarm always shows its device, also when its group is hidden.
- **Names** are on from the size of a tablet and off on a phone, until you choose on that screen. **Automations** are off at first. The names are written in full and without the name of the room they stand in. Where there is no space for a name, it is left out instead of cut; a tap on the device tells it. On a narrow phone the same goes for the name of a room, which shows when the room is opened. A chosen device always shows both, also to devices whose group is hidden. An automation for the whole house is only told in its card.
- **Show everything** brings all groups back.
- The choice belongs to the screen: a phone can show something else than the tablet at the wall.

## What controls several devices

A wall switch or sensor that is linked with several devices without Home Assistant carries their number. Tap it, and
lines lead to everything it controls; the card names each device with its rocker, also on other floors. Tapping a
lamp shows its switches and what else they control. A wall switch that is no device in Home Assistant is only named in the card.
Where a device has several outputs, the card says which one the switch controls. Wall switches without a name are numbered.
Some blinds, lamps and sockets carry a rocker that controls something else. The line of the chosen device then says
**Switch** and the rocker, because the rocker controls the device, not the blind. Where there is no room for the word, the card tells it.

## Disabled devices

A device that is disabled in Home Assistant is grey, with a dashed edge and a stroke through its symbol, whatever kind
it is. So it does not look like one that is just switched off. An actuator also counts as disabled when all its
outputs are. The card says so and offers nothing to switch; administrators can open the device from there to
enable it again. **Disabled** in the list beside the plan counts them, and the other lines leave them out. A device that
does not answer is only pale instead.

## Devices of other brands

An administrator taps **Adjust the dashboard** below the list beside the plan, then **Devices of other brands**. The page lists what else Home Assistant has, each with the room that
fits its area or its name. Check the rooms and take them over with one click. If more than one room fits,
you choose. These devices have a square symbol, can be dragged to their place and can be taken off again.

They are only on this dashboard, not in the floor plan of OPUS and not in its links. The file from
[**Save as a file**](floor-plan.md#as-a-file-in-the-backup-and-on-paper) and the page **Backup** keep their places
only if you switch that on there. A backup of Home Assistant itself always holds them.

Each kind has a symbol of its own, and it moves only while something happens:

| Device | On the dashboard |
| --- | --- |
| Smoke, heat and water detectors, motion detectors, window and door contacts | As the devices of OPUS: red with rings on an alarm, waves on movement, orange when open |
| Robot vacuum, robot mower | Drives to and fro while it cleans, mows or returns |
| TV, speaker | Pulses while it plays |
| Camera | Waves while one of its sensors reports a person. Recording alone moves nothing |
| Doorbell | Pulses while it rings |
| Irrigation, water valve | Filled and swaying while the water runs; the card opens and closes the valve. A gas valve is left out |
| Wallbox, battery storage, solar system | Glows while energy flows, and the card tells the power |
| Heat pump, washing machine, dryer, dishwasher and other appliances | Trembles while it runs |
| Ventilation system, fan | Turns while it runs |
| Air conditioner | Sways while it cools or heats, and the card tells the temperatures |
| Gas and carbon monoxide detectors | Red with rings on an alarm, and the dashboard comes back from the dimmed screen |
| Air quality sensor (CO₂, fine dust, VOC) | Light orange when the room should be aired, orange when the air is bad; the card tells the value |
| Weather station | The sky as it is now, with the temperature on the card |
| Electricity meter, current clamp | Glows while energy flows, and the card tells the power |
| Brightness sensor | Moon, clouds or sun, and the fuller the yellow the brighter it is; in full sun the sun turns slowly |
| Awning | Slides out and back while it moves, otherwise shows how far it is out |
| Garage door | Orange while it is open, and it moves while it runs |
| Door lock | Orange while it is not locked, the key turns while it locks or unlocks, red if the bolt is jammed. **Unlock** and **Open the door** ask before they act. A lock that wants a code is only shown; open it in Home Assistant |
| Hot water, fridge, oven, coffee machine | Shows its state |

A wallbox, a heat pump, a ventilation system and a solar system are told by their name or by the integration they come from;
call the device accordingly if it gets the wrong symbol. The rain sensor of an irrigation is not offered,
because it would look like water in the house.

## Which automation switches what

Only administrators see this at first, as in Home Assistant itself. To show it to all users, for example
on a tablet at the wall, tick **Show all users which automation switches what** below
**Show as a dashboard of its own**.

**Automations** in the list beside the plan draws a dotted line from what starts an automation to what it switches. The card
of a device names them; administrators can open them from there. Automations are only read. If one works out its
targets in a template when it runs, the page says that it does not know all of them.

## On a tablet

- Held upright, the plan uses the whole width and the cards are below it. Held sideways, they are beside it.
- **Full screen** hides the sidebar. After three minutes without a touch the page dims and shows
  the time and the date; a tap or an alarm brings it back.
- Time and date follow your profile in Home Assistant: language, 12 or 24 hours, day or month first.
- **Large display** in **Adjust the dashboard** makes text, buttons and the symbols on the plan larger, to read them from
  across the room. It belongs to this screen only.
- Create a user without administrator rights for the tablet.
- Browsers only let a page keep the screen on over HTTPS. Otherwise use the setting of the tablet or its kiosk app.

## What it cannot do

Nothing of OPUS can be set up or changed from here: no plan, link, setting or name. Devices are
switched with the actions of Home Assistant, as from any other dashboard. Those of other
brands go on working while the gateway is not reachable.

The page keeps its settings in `.storage/opus_greennet.house`, which is part of the backups of Home
Assistant. Switching it off keeps the places of the added devices for the next time.
