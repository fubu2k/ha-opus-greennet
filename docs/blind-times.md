# Measuring the travel time of a blind

**Calibrate a blind** under **More tasks** on the start of the **Opus GreenNet Bridge** page in the
sidebar (administrators only), or **Calibrate** at a blind in the tab **Devices**,
measures how long a blind really travels and stores the result. Positions in
between are only right when this time is right. Both are only there while a
gateway has a blind; they appear when the first one is paired.

A blind that stores its travel time cannot tell when it has arrived: it reports by
its own timer, which follows the stored time. So you watch it. You start each run and tap as soon as
the blind stands still at the end.

## What happens

1. Choose a blind. The page shows what will be raised: the stored travel time,
   and the maximum holding time with it. A time that is too short would end the
   run early. Nothing is written before you say yes.
2. Open the blind fully, or confirm that it is.
3. Close it and tap when it is fully closed. Then open it and tap when it is
   fully open. After each tap the blind ends the run by its own clock; the page
   counts down. That way the blind knows its position for the next run.
4. The page shows the old and the new value: the longer of both times plus
   0.5 seconds, rounded up to a tenth. It is written after your yes and read
   back from the blind.

**Becker tubular motors** (they list the profile D1-6C-00) store no travel time. They
switch off at their own end stops and report that themselves: in
[tests on two of them](https://github.com/kegelmeier/ha-opus-greennet/issues/187) the
report came at the real end of the run. The page then goes on by itself and takes the
time from sending the command to that report. Tap only if nothing happens although
the blind stands still. During such a run Home Assistant does not ask the motor for its
status, because a Becker motor would answer with its target long before it arrives. If
something else asks through the same gateway, or the connection to the gateway drops
during the run, only your tap counts. Home Assistant cannot see a query sent past this
gateway. If the page goes on while the blind is still moving, measure again. A run
that did not start at the other end is not counted and is measured again.

The maximum holding time is kept if it is at least 3 seconds longer than the new
travel time, otherwise it is raised to that. The OPUS app is reported to use the
same distance.

## Safety

- **Stop** is on the page during the whole measuring. It is sent up to three
  times if the blind does not confirm it. While a blind moves for the measuring,
  the integration holds back slow requests, such as reading settings, so that a
  stop does not wait for them. That applies to all devices and can take a few
  minutes. A request that is already on its way is finished first.
- A blind that stores its travel time ends every run by itself at the longest time
  you set at the start. If nobody has tapped 10 seconds later, a stop follows. For
  motors without a stored time only that stop ends a run that takes too long; most
  of them switch off at their own end stops.
- If Home Assistant sends the blind somewhere else meanwhile, for example up
  because of wind, the measuring does not stop that run: not when the longest time
  is over, and not when it is cancelled or interrupted. **Stop** always stops the
  blind.
- **The earlier values come back** when you cancel, when a step fails, when
  nothing is pressed for 10 minutes and when the gateway entry is reloaded or
  Home Assistant stops. They are saved on disk before anything is written, so a
  crash does not lose them: they are written back at the next start. If they
  cannot be saved, the measuring does not start.
- If the blind does not take them, Home Assistant tries again after one and
  after five minutes. The page and a notice in Repairs name the values until it
  worked. A value that somebody changed in the meantime is left alone; the blind
  is asked before that is decided.
- Only one blind is measured at a time, and never while something runs on the
  Backup tab. The other way round, the Backup tab starts nothing during a
  measuring: a backup would keep the raised times.
- As long as the earlier values could not be put back, a backup still works, but
  its log names the blinds whose times are too long. Settings cannot be copied
  from such a blind to others or into a template.
- A wall switch or an automation can still move the blind. The run is then
  wrong; measure it again.

## Which blinds

| Blind | Result |
|-------|--------|
| D2-05-02 with a stored travel time | Written to the blind. Needs [write access](devices.md#settings-entities-by-device-type) |
| Motors without a stored travel time, for example Becker | Kept in Home Assistant only, like the [time entered by hand](devices.md#travel-time-entered-in-home-assistant). Nothing is written to the blind. Becker motors can also be measured when the gateway cannot read their settings (`WrongSecureCode`). The number **Travel time (Home Assistant)** stays disabled, it is only needed to change or clear the time by hand |
| Other types that report a travel time | Shown, but cannot be changed |

**The turning time of slats is not measured.** Writing it has never been tried on
hardware, and the end of the turn is hard to see. It stays as it is.

## Tested on hardware

A tester measured three Becker roller shutters (D2-05-02 with D1-6C-00, firmware
1.21.31, write access off). In all nine runs the page went on by itself when the motor
reported its arrival. The saved times, 17.3 to 18.2 seconds, fitted the real runs. A
command to 50 % afterwards ended at the reported 50 %, and the two shutters that were
compared stopped at the same height. 50 % is half of the run, so a roller shutter then
covers more than half of the window.

On one blind (D2-05-02, firmware 1.21.30): raising both times in one request,
a full run down and up with the wait after each tap, and putting the earlier
values back on cancel. The blind reported the end of each run about 6.5 seconds
after the raised time, as expected. Nobody watched that blind, so no measured
time was saved: saving a new value is only tested with a simulated gateway.
