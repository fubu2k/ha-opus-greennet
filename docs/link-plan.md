# Link plan

Wall switches and sensors can control an actuator directly, without the gateway
and without Home Assistant. The tab **Who controls what** of the **Opus GreenNet Bridge** page
in the sidebar shows these links. It is for administrators.

- **Plan:** a tree from left to right: room, wall switch or sensor, rocker and
  the actuators it controls. An actuator with several wall switches appears at
  each of them. Tap a device or a line to highlight only what belongs to it;
  the channel and functions such as *all off* are named next to it.
- **List:** the same links as text, per actuator.
- **Filter** by room, search for a name, a room or an address, or show only what
  needs a look. A filter also keeps the other end of each link.

Names and rooms are those of Home Assistant (the areas of the devices). A device without an area
is shown in the room stored at the gateway, as in the device list.

## When Home Assistant is down

**What works without Home Assistant?** under **More tasks** on **Start**, also linked from this tab, tells for every
lamp, socket and blind how it can still be switched. Choose **Home Assistant is down** or **The
gateway is down too**. Each one is marked:

| Mark | Meaning |
|------|---------|
| Goes on working (green) | A wall switch, or the button of another actuator, is linked directly to it. |
| Only at the device (yellow) | No wall switch is linked, but the button on the actuator itself switches it. |
| Only by app (yellow) | Neither of them. The OPUS app or HomeKit can switch it while the gateway runs. |
| Only partly (yellow) | Only one direction is certain, for example *central off*, or only a sensor switches it. |
| Not certain (gray) | It is not known what the button does or whether the linked device still exists, or a blind is locked. |
| Stops working (red) | Neither of them, and the gateway is down as well. |

- Each button is named with the day it was **last pressed**. *No press seen yet* can mean that no
  button is mounted there or that it is hidden: press it once. The integration remembers one
  time per rocker in Home Assistant, from the telegrams that arrive anyway. A press of a wall
  switch the gateway does not know is usually not reported.
- **Automations** that name the device, a group with it or its *show as light* helper are listed if
  they are switched on, also those it only triggers. Automations that name only a room, a label
  or a script are not found.
- Wall switches that no actuator listens to need Home Assistant and are listed at the end.
- Heating zones are not listed. Outputs that are disabled in Home Assistant are left out.

The page only knows what is set up; whether a button really works shows when you press it. It
sends nothing. The same list is printed on the [emergency sheet](backup-page.md#emergency-sheet).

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
- Buttons on the actuator itself. What they do is a setting of the actuator, see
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

The reception is shown in the tab **Devices**, behind **Reception** at its top,
and from the start page.

The gateway, the rooms and their devices, weakest first. Colour, line style, icon
and text show the rating: *Good* above -75 dBm, *Close to the limit* from -75 dBm
and *Weak*, where messages can get lost. A switch, dimmer or blind is weak from
-82 dBm, any other device below -85 dBm. A device without a value is grey.

Devices with the same name in the same room also show the names of their outputs,
here and in the list of devices. A switch that Home Assistant shows as a light has
the symbol of a lamp.

Switches, dimmers and blinds have the stricter limit because they also have to
answer the gateway. On one installation every failed radio read came from those
with an average of -82 dBm or weaker. The *Signal quality* sensor uses -85 dBm for
all devices, so it can still say *Sufficient* where this page says *Weak*.

The rating uses what arrives directly from the device: the median of its latest
direct messages. As long as none has arrived since the start of Home Assistant, it
uses the last known value, whose path may be unknown. What arrived through a
repeater stands next to it. A device that is weak on its own but good through a
repeater is marked *Weak, good through a repeater*; leave the repeater switched on.

Next to the value stands how long ago the device was last heard. The lines are no
radio paths: the gateway does not say which repeater is in between.

## Unknown and deleted devices

A dashed frame and line mark a link to a device the gateway does not list. It may
have been deleted, or it was never added to this gateway. If Home Assistant still
knows the device, its name is shown and it is marked as deleted.

Three cases need no look and are not marked. An address from FF800000 on belongs
to a gateway or a radio stick, for example that of the configuration tool, never
to a wall switch. A device that only receives status
reports can be a second or former gateway or a service tool. It is one card below
the plan instead of a line from every actuator; tap it to see which devices
report to it. If it is no longer in use, it can be
[taken out of the devices](backup-page.md#removing-a-former-gateway). A device the gateway has found
but nobody has added yet is named as such; add it under **Settings > Repairs**.

If you know an unknown wall switch, tap it and give it a name. It then no longer
needs a look, here and in the [system check](system-check.md). The name is only
saved in Home Assistant, per gateway: nothing is sent and the link stays as it
is. An empty name removes it as long as the link exists, and so does deleting the integration entry of the
gateway. Battery free wall switches are typically not known to the gateway.

Unknown addresses are shortened to their last four characters, because one may be
that of another gateway, whose address is its factory password.

The plan only shows links. **Link wall switches** above it leads to the view that
changes them, see [Backup page](backup-page.md#linking-wall-switches-and-sensors).
