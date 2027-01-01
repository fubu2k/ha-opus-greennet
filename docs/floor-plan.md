# Floor plan

**Floor plan** shows your devices in their rooms, coloured by how well the gateway
hears them. Open it under **More tasks** on the start of the **Opus GreenNet Bridge** page in the
sidebar, or at the top of the tab **Devices**. It is for administrators.

You change plans on a tablet or computer. On a phone, also a turned one, and in a narrow window the
plan is there to look at: devices that are close together become one circle for their room, and tapping it
shows the room large. Links and device settings can be opened there as everywhere else.

## From a picture to the plan

1. **Choose a picture:** a scan, a screenshot or a photo of your floor plan. You can choose
   several at once; each becomes a floor. A PDF works too: with several pages you choose the ones
   that show a plan. It is read in the browser, and only the picture of the page is kept.
   A plan that was scanned on its side is set upright with **Turn left** or **Turn right**: rooms,
   windows, doors and devices turn along, nothing has to be read again.
2. **Check the rooms:** the page looks for the walls and suggests all rooms. Tap a
   room to choose its name from your areas and the rooms of the gateway. Drag a wall that is in the
   wrong place by its round handle; the room on its other side goes along.
3. **Arrange the devices:** devices whose area is drawn are already in their room. Without an area
   the name decides, such as *Motion detector kitchen*. Small differences do not matter: *Living room*
   and *living-room*, or *Hall* and *Hallway*, are the same.
   Drag each to its real place, by hand or with the arrow keys. The others wait in a list; with
   the mouse you can pull them from there onto the plan.

Blinds, window handles and contacts are drawn as windows in the outer wall of their room, the front
door and other door contacts as doors. A blind shows how far it is closed, a window or door how it
stands. Drag them along the wall or to another one; a door can also be put into a wall between two
rooms. A contact counts as a door when its name says so, such as *Front door*, or when it is shown as a door in Home Assistant.

**Where do these belong?** asks when the room is not certain, for example because there is a hall on two
floors, or because a wall switch is only named after what it switches. Tap the room, or **Not now**.
Neither changes the area in Home Assistant, and devices you placed yourself stay where they are.

Switches, sockets, the heating, meters and modules for switch contacts are put against a wall, smoke
and motion detectors near the middle of the room and a wind sensor in front of the house. Temperature
sensors and water detectors begin at a wall, lamps and other sensors in the room. Near a
wall a device lies against it, anywhere else it stays where you let go, such as a glued-on switch
under a table. **Arrange the devices anew**, below the list, does all of this for a plan you arranged
earlier, also for devices you placed yourself; **Back to where they were** undoes it. A handle joins the blind
whose name shares a word with it, such as *Handle couch* and *Blind couch*.

**Windows and doors** drawn in the walls of your picture are found together with the rooms: a gap with
lines across it is a window, one with an arc a door. A window beside a switch for blinds in an
electrical plan becomes a window with a blind; other blinds cannot be told from a window, so choose
them yourself. Under **Edit > Rooms** you tap a window or door to say what it is or to remove it, drag
it along the walls, and draw missing ones. **Look for them in the picture** searches a plan whose rooms
are drawn already. Blinds, handles and contacts of the room take their place there. Clear plans with filled
walls work best; with hatched walls or walls of two thin lines more is missing, and in a pale picture
the page finds little. A garage door may be taken for a window. Look through the result once and correct it.

A **roof window** is in no wall, so the page does not find it. **Draw a roof window** and tap the room
below it; it lies over the room where you put it, and you can drag it. Choose **Roof window with blind**
if it has one. The blind of that room then shows on it how far it is down.

**One blind in front of several windows**, such as three patio doors side by side: draw each of them and put
the blind on one. It is shown over all that stand next to it in the same wall and have no blind of their own.

**When the page is not sure**, it asks instead of guessing. The place is dashed on the plan, and beside it
you read *Is this a room?*, *Is this a window?* or *Is this a door?*. Answer with one tap. For a room there may be
**Show another suggestion**, for example two rooms instead of one. Tap a question mark to answer that one
first, or **Leave out all the others**. Nothing is drawn without your answer, and there are at most five
questions for a picture. A clear plan often brings none.

The picture is hidden then and a plain drawing remains. **Picture** shows it again.

You can also begin without a picture, or draw by hand when the page makes nothing out. Under **Draw it
yourself** you tap what there is, such as the kitchen or, in the garden, the patio, the lawn and a
tree. It is put where there is still space, and you drag it to its place and size. An annexe that is on the same
picture can simply be drawn as a room next to the house.

## Electrical plans

An electrical plan already tells where lamps, wall switches, sockets and detectors are. Choose it
like any other picture, best as the PDF from the electrician. Besides the rooms the page looks for
the usual signs: lamp, wall switch, wireless switch, switch for blinds, socket, motion detector,
smoke detector, window handle and room thermostat.

- On a black and white sheet a square with a line from corner to corner can be a wireless switch or a smoke
  detector. At a wall it is taken for a switch, alone in the room for a detector.
- They wait under **Edit > Devices** as pale, dashed signs. Tap one and choose the device that is
  there; devices that fit are at the top, those of the same room first.
- **Put devices into their rooms** uses fitting signs first. Where a room has several, the name of
  the device decides: a lamp called "ceiling" or without a hint takes the lamp nearest the middle, one
  called "wall", "mirror" or "bed" the one farthest from it, a wall switch the sign beside a door, a
  switch called "blind" the sign at the window and an actuator called "socket" a socket. Without such
  a word the order of the plan decides, so check them.
- A PDF that was drawn on a computer also tells the names of the rooms. A room takes the name that is
  written in it, in the words of Home Assistant where they mean the same ("Kochen" becomes your
  "Küche"), so its devices find their room without naming it first. The names also help to find the
  rooms: where a plan names at least three, the page looks for one room around each name. A scanned
  plan has no writing that can be read, there you tap the names.
- **Is it something else?** corrects a sign. Signs without a device can be removed, one or all.
- Signs only show while you edit.

The page may miss signs or see some where there are none. Coloured plans at full size work best. On
a photo or a small screenshot it finds the rooms at most.

## Floors and apartments

**Add a plan** is for another floor, a garage or an apartment.

- **The garden:** a plan named *Garden* (or patio, outdoor area and the like) is for what is
  switched outside. It needs no rooms: choose a picture and put the devices straight onto it. Where
  a house has rooms, a garden has **Areas**. On a coloured picture from above the page makes out
  the patio, a pool or pond, paths, the driveway, the house, a garage or garden house and trees by their colours and draws
  them on a lawn. A plan from a garden planner works best: there it also finds beds, a house or
  garage with an anthracite roof and a patio of wood or terracotta, tells the patio from the path
  that leads onto it and takes what is paved in front of the garage for the driveway. It can be
  wrong, for example with shadows, a grey roof or a pond that is drawn dark green: tap an area to
  rename, move or delete it. A coloured drawing on paper works as well: buildings in red, beds in brown, the
  lawn in green or light blue, with lines around every area. A photo taken from the ground or without colours is only shown, and you can
  draw areas by hand. **Picture** switches between your picture and the drawing.
- **Movements:** a plan draws itself when it is opened. With *reduce motion* set on your device it
  simply appears.
- **Motion detectors outside** are placed and linked to lamps like anywhere else on the plan.
  With the link you can set below how many lux and for how many minutes the lamp switches on, and
  whether it goes off by itself. All of this is kept in the switched device and applies to everything linked to it.
- **Sockets outside:** the catalogue of the OPUS config tool has no outdoor socket of its own. A
  fixed socket behind a flush-mounted actuator is shown like any other switching actuator, a
  plug-in socket as a plug-in socket.

- **No floor is required.** Take one of the suggested names, such as ground floor, attic or
  basement, or type your own. Several pictures chosen at once are named after their files where
  these tell the floor, for example `EG`, `Dachgeschoss` or `Keller`; the others are numbered.
- **Order:** under **Edit > Plan**, **Move forward** and **Move back** change the place of a floor.
- **Apartments:** **Add an apartment** starts the plans of a granny flat or of a rented
  apartment. Each apartment has its own floors, and two apartments may have a floor of the same
  name. The row of apartments only shows once there is a second one; a home without one sees
  nothing of this. The house and each apartment can be renamed under **Edit > Plan**.

## The shape of a room

A room can have any shape. The page suggests rooms with corners by itself, such as an L. To change
one, tap it under **Edit > Rooms**:

- **Walls** have a round handle, **corners** a square one. Drag them, or move them with the arrow
  keys. They stick to the walls of other rooms and to right angles, so slanted walls are possible,
  but straight ones stay straight.
- **A round corner:** tap the corner, or choose **Round a corner**, and drag or tap the arc that
  appears. **All corners round** does the whole
  room; with the slider at its end a square room becomes a circle.
- **An L or a notch:** choose **Notch** and tap the corner or wall where it is. Then drag the inner
  corner of the notch until it fits; its walls stay straight. **Remove the notch** undoes it.
- **Set a point:** choose it, press on a wall and drag. The wall gets a new corner there.
- **Bend the wall** (tap its handle) makes two halves that can be dragged on their own.
- **Remove the corner** makes one wall of two.

A small room comes closer when you tap it, so that there is space for all handles.

Rooms drawn before, in older files and in older backups stay as they are. Two parts that touch
become one room when they get the same name.

### If a room is not right

- **Two rooms became one**, for example an open kitchen: **Split the room** cuts it in two, an L where it bends.
- **One room became two**, for example a hall in the shape of an L: tap one part, then **Join** and
  the other part. What can be joined lights up green. With a mouse you can also hold **Ctrl**
  (**Cmd** on a Mac), click all parts and then **Join**. They must touch along a
  straight wall; a thin gap is closed. Two parts with the same name are joined at once.
- **A small room belongs to a larger one**, for example a toilet to the hall: **Split the
  room**, or tap the part and choose **Make it a room of its own** if it is one.
- **A small room is missing** inside a large one: tap into it. It may lie on top of the large one.
- **A room is missing:** tap where it is.

The page recognises walls that are drawn dark or filled, also in a colour of their own, white walls
between coloured floors, and walls that are hatched or only two lines, and it copes with many scanned plans. It takes some seconds, on a phone or with a photo
longer; the page can be used meanwhile. With walls of
a single thin line or a sketch it may find nothing; then you draw the rooms by tapping. A
photo should be taken from above. A round room is recognised as a circle. Slanted and other round walls are not recognised, but can be drawn.

## Link across two plans

A wall switch in the house can control a lamp in the garden house. Choose the switch, tap **Link**, then
choose the other plan above the drawing and tap the lamp. A button at the edge of the plan shows where
the line comes from, or which plan it leads to, and takes you there.

## The whole house at once

With two or more plans, **Whole house** in front of the floors shows all of them from the side, one
above the other. The garden, the garage and a garden house stand next to it. A home with apartments
shows the chosen apartment.

Link across the floors here, for example a motion detector downstairs with a light upstairs: tap the
detector, then **Link**, then the light, or drag a line from one to the other. A room with many
devices is a ring with their number. Tap it to choose a device from a list. The name of a floor
leads to its own plan.

## Change the settings of a device

Tap an actuator on the plan and choose **Settings**. The page reads them from the device by radio, for
example the timer, the operating mode or the colour of the LED. Change what you like, then:

1. **Check** compares it with the device and shows what would change. Nothing is written yet.
2. **Write** saves the present settings first, writes the new ones and reads them back.
3. **Undo** leads to that backup.

Writing needs the write access to device settings and a password for the backups. Devices that keep
settings for each channel, and sensors, cannot be changed here.

## After an update

A browser keeps the old page while its tab stays open. If the page has changed in the meantime, a
line at the bottom says so and offers **Reload**. What you draw is saved at once, so nothing gets lost.
If two pages change the same plan at once, for example on a tablet and a computer, the second change is not
saved over the first: the page says so, reads the plan again, and you make the change once more.

## Rooms with many devices

A room with more devices than fit side by side shows their number, in a ring with the colours of
their reception. Tap the room and it grows until it fills the plan, with the names of its devices.
**Whole plan** leads back.

## Link wall switches and sensors on the plan

Tap a wall switch, a motion detector or another sensor in the normal view, not under **Edit**.
Lines run to everything it controls directly, without Home Assistant.

1. **Link**, then tap a device or drag a line to it. Devices that the gateway cannot link to it
   are pale. A planned link is a dashed orange line, one that will be removed a dotted red one.
2. Choose **what** should happen and, where there is a choice, **when**. The functions are those of
   [Linking wall switches and sensors](backup-page.md#linking-wall-switches-and-sensors), and so are the limits: dimmers and blinds, for example,
   accept no motion detector.
3. **Check** reads what the devices accept and shows what would change. Nothing is written yet.
4. **Write** saves the present links first, writes, reads back and turns the dashed line into a
   running one. **Undo** leads to the saved state.

Writing needs write access and a password for the backups, as on the backup page. The gateway does
not list every radio wall switch. One that is already linked to a device can be placed too, by the
last four characters of its address; press **Find it by pressing** in the tab **Who controls what**
to see which one it is. Such a place is part of the backup, but not of a downloaded file; the page says so when you save one, and
the place stays when you replace the plan with the file.

If your device is set to reduce motion, the lines stand still.

### What a device is doing

The ring around a device is always its reception. Inside the ring, and around it, the plan shows
what the device is doing, as soon as Home Assistant knows it:

The symbol always stays, so you can tell what a device is. A number, such as the brightness, the position of
a blind or a temperature, sits small on the lower edge of the circle.

| Device | On the plan |
| --- | --- |
| Lamp | Yellow while it is on, whatever colour its LED has. Glows and lights its room, brighter or darker with the dimmer. A dimmer shows its brightness as a number; several lamps at one device only while they are equally bright |
| Switching actuator, socket | Filled with blue while it is on, whatever colour its LED has. With two outputs and only one on it shows `1/2` |
| Smoke or heat detector | Red, with rings and smoke; the room is red too if its devices are shown as one number |
| Water detector | Red, with rings |
| Motion detector | Calm waves while it reports movement |
| Window handle, contact | Strong orange and softly glowing with an open window; a lighter orange and tilted if the handle says so; a green tick when closed. Without a report there is no tick |
| Blind | How far it is open as a number, 100 % is fully open; slats that travel up or down while it moves |
| Wall switch | One wave when it is pressed |
| Sensor for temperature, room panel, multisensor and others that only report | A small wave when a value changes; the text tells humidity and light. A multisensor with an open contact shows an open window, a temperature sensor that detects water raises the alarm of a water detector |
| Room shown as a circle | Shows an alarm, movement, and the waves of the devices in it |
| Actuator with an alarm system | Red with waves and a turning light while its output is on |
| Power meter, current clamp | The present power or current as a number, which pulses while power is drawn |
| A lamp, blind, contact or detector whose state is not known | Dashed edge and a question mark, for example after a restart until it reports |
| Any device that is disabled in Home Assistant | Grey, with a dashed edge and a stroke through its symbol. An actuator also counts as disabled when all its outputs are |
| Gateway | One wave for news from a device. A ring turns while it is backed up (down arrow), written to (orange, up arrow), checked, or ready to learn devices. Grey if it cannot be reached |

A wave at the gateway does not tell which way a message took. With several gateways a running backup
is not shown, because it does not name its gateway. The travel of a blind is worked out from its travel time, like in Home Assistant. Only devices of
the gateway are on the plan, so a smoke detector of another system does not show here. The plan
replaces no alarm. The switch *Animations* on the page *Start* stops all movement; the colours stay.

### Heating

Radiator thermostats, heating controls, room thermostats and temperature sensors have a place on the
plan too. A thermostat or sensor shows its temperature instead of a symbol.

- **While a radiator heats**, warm air rises above it, and the thermostats and sensors of its room glow.
  A radiator valve shows how far it is open as a number, and looks warmer the further it is open.
  Only a device that reports it moves: a radiator valve that is open, or an electric heating with
  power on. A heating mode alone moves nothing, because it only says that heating is allowed.
- Tap a device for the valve, the temperature and the temperature it is set to.
- **Link heating** is locked. The gateway joins sensors and valves in a heating zone, and creating
  one needs gateway firmware 2.1. Nothing is written for the heating from this page yet.

## Show an alarm system or a siren

An actuator does not tell what hangs on it. Tap it and choose **Alarm system or siren** under
**What is connected?**; an actuator with two outputs asks for each of them. It then gets a sign of
its own, and while the output is on the plan shows a red alarm with a turning light. With movements
switched off the red colour stays.

This only changes what is shown. Such an output is never switched by **Find an actuator** and never
chosen together with all others. Home Assistant backups contain the choice. It is kept when the
device is only removed in Home Assistant, and forgotten once the gateway has deleted it.

## Switch a repeater on the plan

Tap an actuator in the normal view. Its card offers **Switch the repeater on** or **off**, asks
once, writes to the device and reads back: the plan only shows the new setting once the device
has confirmed it. Blinds are left out, as in the repeater trial. Nothing is offered while writing
settings is switched off for the gateway, and nothing while a repeater trial is running, because
another change would end the trial. Switch on only as many repeaters as needed.

## What the colours mean

They are those of the [reception](link-plan.md#reception): now, or over the
[last 7 days](system-check.md#reception-over-the-last-days). Tap a device to see its values.

- The colour belongs to the device. It is not a measurement of the places around it.
- A device whose repeater is switched on has a small sign. The gateway does not tell which
  repeater passed a telegram on, so the plan shows no radio paths.
- Nothing is asked of the gateway or sent over the radio for the plan itself, only for checking and writing links.

## Symbols

Each device has the symbol of what it is: light, switching actuator for a lamp or socket,
plug-in socket, blind or shutter, radiator thermostat, heating control, room thermostat, wall
switch, time switch, motion detector, smoke or heat detector, temperature and humidity sensor,
window or door contact, window handle, water detector, wind sensor, module for contacts, current
clamp, consumption meter, sensor for several values and control unit in the distribution board.
A flush-mounted actuator does not tell whether it switches a lamp or a socket, so both have one
symbol; only a plug-in socket is known by its product. The symbols cover every product of the
OPUS config tool 3.0.5.54 that the gateway has a profile for.
Every profile the integration supports has one of them; a device that announces nothing known
gets a neutral one.

## As a file, in the backup and on paper

- **Save as a file** under **Edit > Plan** downloads all plans of the gateway with rooms, windows and doors,
  places and pictures, and which outputs of the devices on the plans an alarm system hangs on.
  [Devices of other brands](house-dashboard.md#devices-of-other-brands) are not part of OPUS: their places are only in
  the file if you tick **Also save the devices of other brands**. **Load from a file** brings the plans back, also in another Home Assistant. A plan with
  the same name in the same apartment is replaced or added as one more, as you choose. Devices
  that are not known there get no place, and the page names them. Devices of other brands that are not in the file stay where they are. A picture from a file is drawn again like one
  you upload, and a file with a broken plan loads nothing. The file holds your pictures, so pass it
  on only if that is fine with you.
- The [backup of Home Assistant](backup-page.md) holds the plans of each gateway with their
  pictures. A restore puts back plans that are missing; one that differs stays unless you choose
  **Overwrite**. Without it a device also stays on the plan it is on now, for example after you
  renamed a floor; the preview says how many. Plans added since the backup stay, and undoing a
  restore only sets back the plans it has changed. All pictures of a backup together can have about
  30 MB; beyond that the largest are left out, and the backup says of which plans.
- The [emergency sheet](backup-page.md#emergency-sheet) prints the drawn rooms with the devices
  as numbered points. The picture you uploaded is not printed.

### Devices that do not exist any more

A device that was removed from the gateway, or a device of another brand that was removed from Home
Assistant, is never taken off your plans by itself. While editing, **Not there any more** names them,
OPUS and other brands apart, and **Take off the plans** removes their places. Until then an OPUS
device that is taught in again is back where it was. A replacement has another ID: use
[Replace an actuator](backup-page.md#replacing-an-actuator), and it takes over the place.

A new file leaves such devices out and says which. An older file, or a backup, that still has them
loads everything else and names them. Nothing is created or deleted for them, neither in Home
Assistant nor on the gateway. While the gateway cannot be reached, nothing counts as removed.

## Where it is kept

- The rooms are recognised in your browser. Pictures and places stay in Home Assistant, in
  `.storage/opus_greennet.floor_plan*`, and are sent only to signed-in administrators.
  With the [house dashboard](house-dashboard.md) switched on, all signed-in users see the plans and pictures.
- The page makes a picture smaller before saving. This also removes what a photo tells about
  the place where it was taken.
- The files are part of the backups of Home Assistant. They are deleted with the floor or with the
  gateway's entry.
- When you replace an actuator through the page, the new one takes over its place on the plan.
- Up to 40 plans with 60 rooms each, and 24 corners per room.
