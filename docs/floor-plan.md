# Floor plan

**Floor plan** shows your devices in their rooms, coloured by how well the gateway
hears them. Open it under **More tasks** on the start of the **Opus GreenNet Bridge** page in the
sidebar, or at the top of the tab **Devices**. It is for administrators.

## From a picture to the plan

1. **Choose a picture:** a scan, a screenshot or a photo of your floor plan. You can choose
   several at once; each becomes a floor. A PDF cannot be read, take a screenshot of it.
2. **Check the rooms:** the page looks for the walls and suggests all rooms. Tap a
   room to choose its name from your areas and the rooms of the gateway. Drag a wall that is in the
   wrong place; the room on its other side goes along.
3. **Arrange the devices:** devices whose area is drawn are already in their room.
   Drag each to its real place, by hand or with the arrow keys. The others wait in a list.

The picture is hidden then and a plain drawing remains. **Picture** shows it again.

You can also begin without a picture and draw the rooms yourself. An annexe that is on the same
picture can simply be drawn as a room next to the house.

## Floors and apartments

**Add a plan** is for another floor, a garage or an apartment.

- **No floor is required.** Take one of the suggested names, such as ground floor, attic or
  basement, or type your own. Several pictures chosen at once are named after their files where
  these tell the floor, for example `EG`, `Dachgeschoss` or `Keller`; the others are numbered.
- **Order:** under **Edit**, **Move forward** and **Move back** change the place of a floor.
- **Apartments:** **Add an apartment** starts the plans of a granny flat or of a rented
  apartment. Each apartment has its own floors, and two apartments may have a floor of the same
  name. The row of apartments only shows once there is a second one; a home without one sees
  nothing of this. The house and each apartment can be renamed under **Edit**.

### If a room is not right

- **Two rooms became one**, for example an open kitchen: **Split** cuts it in two.
- **A small room belongs to a larger one**, for example a toilet to the hall: tap it and choose
  **Make it a room of its own**.
- **A small room is missing** inside a large one: tap into it. It may lie on top of the large one.
- **An L-shaped room** consists of two or more parts with the same name.
- **A room is missing:** tap where it is.

The page recognises walls that are drawn dark or filled. With walls of
thin lines or a sketch it may find nothing; then you draw the rooms by tapping. A
photo should be taken from above, because all rooms have straight edges.

## What the colours mean

They are those of the [reception](link-plan.md#reception): now, or over the
[last 7 days](system-check.md#reception-over-the-last-days). Tap a device to see its values.

- The colour belongs to the device. It is not a measurement of the places around it.
- A device whose repeater is switched on has a small sign. The gateway does not tell which
  repeater passed a telegram on, so the plan shows no radio paths.
- Nothing is asked of the gateway or sent over the radio for the plan.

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

- **Save as a file** under **Edit** downloads all plans of the gateway with rooms, places and
  pictures. **Load from a file** brings them back, also in another Home Assistant. A plan with
  the same name in the same apartment is replaced or added as one more, as you choose. Devices
  that the gateway there does not know get no place. A picture from a file is drawn again like one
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

## Where it is kept

- The rooms are recognised in your browser. Pictures and places stay in Home Assistant, in
  `.storage/opus_greennet.floor_plan*`, and are sent only to signed-in administrators.
- The page makes a picture smaller before saving. This also removes what a photo tells about
  the place where it was taken.
- The files are part of the backups of Home Assistant. They are deleted with the floor or with the
  gateway's entry.
- When you replace an actuator through the page, the new one takes over its place on the plan.
- Up to 40 plans with 60 rooms each.
