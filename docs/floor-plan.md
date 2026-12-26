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

You can also begin without a picture and draw the rooms yourself. **Add a plan** is
for another floor, a garage or an annexe. An annexe that is on the same
picture can simply be drawn as a room next to the house.

### If a room is not right

- **Two rooms became one**, for example an open kitchen: **Split** cuts it in two.
- **A small room is missing** inside a large one: split the large one and give the parts their names.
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

## Where it is kept

- The rooms are recognised in your browser. Pictures and places stay in Home Assistant, in
  `.storage/opus_greennet.floor_plan*`, and are sent only to signed-in administrators.
- The page makes a picture smaller before saving. This also removes what a photo tells about
  the place where it was taken.
- The files are part of the backups of Home Assistant. They are deleted with the floor or with the
  gateway's entry.
- After replacing an actuator, put the new one on the plan again.
- Up to 12 floors with 60 rooms each.
