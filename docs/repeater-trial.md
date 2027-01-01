# Testing a repeater

**Test a repeater** under **More tasks** on the start of the **Opus GreenNet Bridge** page in the
sidebar (administrators only) finds out whether a repeater is worth it. One device
repeats on some days and not on others, and in the end the page compares them. A
weak device in the reception of the last days links to it as well.

## What happens

1. Choose the device that should repeat, up to eight actuators it should help, and
   1, 8 or 12 days. The page shows what will be written. Nothing is before you say yes.
2. Each day the repeater is on or off, in an order that a slow change of the
   reception does not favour: on, off, off, on, off, on, on, off. With 12 days the
   first four follow once more. It is switched at the time of day you started, or at 6:00
   if you started between 3:00 and 6:00.
3. Once an hour each chosen actuator is asked for its state. That switches nothing.
   Counted is whether an answer came within 10 seconds, how strongly, and whether a
   repeater passed it on.
4. In the end the repeater gets the mode back it had before. The page shows the
   result, and you decide whether to switch it on for good.

Asking pauses between 3:00 and 6:00, when the gateway restarts and reads its
actuators, and while a backup runs or a blind is measured. The mode is
*Level 1*, or *Level 2* if the device was set to that before.

**One day** does the same faster: ten parts of 110 minutes, in the order from above
with on and off once more at the end, and every chosen actuator is asked every 10
minutes. With the pause at night it takes a little more than 21 hours. The result
holds for this one day only, so prefer 8 or 12 days if there is time. Wherever this
page says day, read part.

## The result

| Result | When |
|---|---|
| The repeater helps | A device answered clearly more often, or a weak one was heard clearly stronger and more often through a repeater |
| The repeater makes it worse | A device answered clearly less often |
| It helps some devices and harms others | Both of the above |
| The repeater makes no difference | Less than 5 percentage points more or fewer answers, and no weak device 3 dB stronger |
| Not clear | There is a difference, but the days differ as much by themselves |
| Not enough data | Fewer than 3 days with and 3 without the repeater on which a device was asked at least 8 times |

Clearly means at least 5 percentage points more or fewer answers, or 3 dB, and a
difference that is larger than nearly all that come out when the same days are
divided in any other way (a permutation test over all devices together, at most
one chance in twenty). While the trial runs the page shows no result, because
single days say little.

## Good to know

- The gateway does not say which repeater passed a telegram on. So only one
  repeater is tested at a time, and the trial ends early when another one is
  switched, or when somebody else switches the tested one. Then that mode stays.
- The mode of the tested repeater is read each time the actuators are asked, so a change from outside
  Home Assistant is noticed too. If the gateway does not list the device for a while,
  the trial waits for it.
- Before the first change the device itself is asked for its mode, because the list of
  the gateway can be old. This mode is set again in the end.
- A gateway that accepts only the plain event stream leaves out answers that repeat
  what is known. There a trial cannot be started, and a running one pauses.
- A restart of Home Assistant only leaves a gap. What was set before is saved
  before the first change.
- If the device does not confirm that it was set back, Home Assistant tries again
  every 10 minutes and shows a notice in Repairs. Removing the gateway from Home
  Assistant during a trial does not set the repeater back.
- [Write access](../README.md#write-access-to-device-settings) to device settings has to be on.
  If you switch it off during a trial, the repeater stays as it is until it is on again.
- Blinds are not offered as a repeater, but they can be asked.
- The nightly backup and the warning about changes take the mode from before the
  trial. A backup you start yourself holds what is set at that moment and says so.
