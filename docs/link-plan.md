# Link plan

Wall switches and sensors can control an actuator directly, without the gateway
and without Home Assistant. The tab **Links** of the **Opus GreenNet Bridge** page
in the sidebar shows these links. It is for administrators.

- **Plan:** a tree from left to right: room, wall switch or sensor, rocker and
  the actuators it controls. An actuator with several wall switches appears at
  each of them. Tap a device or a line to highlight only what belongs to it;
  the channel and functions such as *central off* are named next to it.
- **List:** the same links as text, per actuator.
- **Reception:** how strongly each device was heard at the gateway, see
  [below](#reception).
- **Filter** by room, search for a name, a room or an address, or show only what
  needs a look. A filter also keeps the other end of each link.

Names and rooms are those of Home Assistant (the areas of the devices).

## Find a wall switch

**Find a wall switch** tells which switch you are holding. Start the search and
press it. The page shows its name and room, the pressed rocker, the actuators this
rocker controls directly, links whose rocker is unclear, and the actuators of
the other rockers. The search ends after 60 seconds, when you stop it, when you
leave the tab or when the connection to the gateway is interrupted.

- The switch works as usual: what it controls will switch, and automations react.
- If several switches are heard, each rocker is listed with the time of its last press.
- An actuator reports a press under its own name: a button on or wired to it, and
  on firmware 1.21.30 also the press of a wall switch that is linked to it but
  not known to the gateway. The page then shows the actuator and the wall
  switches its link table names for that rocker.
- If the gateway received only the release of a button, the switch is shown
  without its rocker.
- An unknown switch is shown as unknown with the [end of its
  address](#unknown-and-deleted-devices). The gateway may leave out the rocker.
  Firmware 1.21.30 did not report an unknown switch itself in one test, only the
  actuator it is linked to; other firmware was not tested. Without a rocker it can also be another
  device that sends in the same way, such as a window handle.
- Known motion detectors, window handles and other sensors are left out.

The search only listens to the event stream that is open anyway and sends nothing.
As always when an unknown device is heard, the integration may ask the gateway
once whether it knows it; that causes no radio traffic.

## What it does not show

- Automations in Home Assistant.
- Buttons on an actuator that are not in its link table. What they do is a setting of the actuator, see
  [Devices](devices.md#switches-and-dimmers-d2-01).
- The link between each actuator and the gateway.

## How current it is

The page uses the link tables in the device list the integration reads anyway,
at the start of every event stream and every 30 minutes. Opening or refreshing
it sends nothing to the gateway and causes no radio traffic.

The gateway reads the tables from the actuators itself, typically at night, and
usually does not say when. The page then shows the age as unknown: a link changed
a moment ago can still be missing. The action
[`get_device_link_tables`](devices.md#actions) reads one actuator over the radio.

*Links unknown* means that the gateway has no table for an actuator. It may still
be linked. *No direct link* means that there is a table and it names no device.

## Reception

The gateway, the rooms and their devices, weakest first. Colour, line style, icon
and text show the rating: *Good* above -75 dBm, *Close to the limit* from -75 dBm
and *Weak*, where messages can get lost. A switch, dimmer or blind is weak from
-82 dBm, any other device below -85 dBm. A device without a value is grey.

Switches, dimmers and blinds have the stricter limit because they also have to
answer the gateway. On one installation every failed radio read came from those
with an average of -82 dBm or weaker. The *Signal quality* sensor uses -85 dBm for
all devices, so it can still say *Sufficient* where this page says *Weak*.

The value belongs to the last message the gateway received from the device; next
to it stands how long ago that was. The lines are no radio paths: the gateway does
not say whether a repeater is in between.

## The rocker on an actuator

Some actuators have a rocker of their own that sends with a separate address. The
actuator lists it in its link table, but the gateway does not know it as a device,
so it looks like a wall switch that is missing. Press the rocker once, with or
without a search running: the gateway reports the press as a button of the
actuator. If the link table of the actuator names a single wall switch for that
rocker, and one nobody knows, the integration remembers it as *Rocker of* the
actuator, also after a restart. With a second wall switch on the same rocker
nothing tells which one was pressed, and the switch stays unknown. A recognised
rocker is shown in the room of the actuator and no longer needs a look, here and
in the [system check](system-check.md). Nothing is sent and no link is changed.

This rests on one observation with firmware 1.21.30. Should an actuator report the
press of a separate wall switch in the same way, that switch would be named a
rocker of the actuator too. If a second actuator reports the same switch, it
counts as unknown again and stays so. The note is dropped once the actuator is
gone or no longer lists the rocker; it is deleted together with the integration
entry of the gateway.

## Unknown and deleted devices

A dashed frame and line mark a link to a device the gateway does not list. It may
have been deleted, or it was never added to this gateway. If Home Assistant still
knows the device, its name is shown and it is marked as deleted.

Three cases need no look and are not marked. An address from FF800000 on belongs
to a gateway or a radio stick, for example that of the configuration tool, never
to a wall switch. A device that only receives status
reports can be a second or former gateway or a service tool. It is one card below
the plan instead of a line from every actuator; tap it to see which devices
report to it. A device the gateway has found
but nobody has added yet is named as such; add it under **Settings > Repairs**.

Unknown addresses are shortened to their last four characters, because one may be
that of another gateway, whose address is its factory password.

The page only shows links. Change them with the OPUS app or the configuration
tool.
