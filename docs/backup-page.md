# Backup page

Administrators get an **Opus GreenNet Bridge** entry in the Home Assistant sidebar. It
opens with **Start**: whether the gateway is connected, whether a device stands
out, when the last backup was made, what waits for you, and the things you can do.
Six of them are in sight: set up a new device, replace a broken one, link wall switches,
find a device, look at the reception, back up. **More tasks** folds out the others in
groups: devices and radio (copy settings, calibrate a blind, test a repeater, floor plan),
wall switches (who controls what, what works without Home Assistant), emergency and help
(emergency sheet, [support package](support-package.md)). A task whose part is not
installed is left out. The other
tabs are **Devices** with the [system check](system-check.md), **Who controls what** with the
[link plan](link-plan.md), and **Backup**.

What you can do is there at once. The line at the top says **Still checking** until the
gateway and Home Assistant have answered, and tells you if an answer takes long, does
not come or the check fails. **Start** also names what is wrong with the backups: the
last one is damaged or incomplete, the automatic one did not work, or the copies do not
reach the network storage. That is the same as the sensor **Backup state** tells.

The page moves softly: the mark of the open tab and of a chosen view slides, folds
open gently and tiles answer to the finger. While a backup or a restore runs, dots
travel from where the data is to where it goes, for example from the gateway to the
backup, and a bar shows how many devices are done where the job counts them. **Animations** at the bottom of **Start**
switches all of that off for this browser; it is on by default. Whoever asked the
system for less motion sees none either way.

Whoever begins finds **First steps** at the top of **Start**: set a password, make the first
backup, switch on the automatic one, assign the devices to rooms. What is done gets a
tick. The list is gone for good once everything is done or you press **Hide**; Home
Assistant keeps that for each user.

The tab **Backup** saves and restores what Home Assistant and the gateway keep about your devices,
without a separate program and without an access token. Below the two backups and
the list, **How backups are made** holds the automatic backup and the password;
uploading a backup file and the comparison with a ConfigTool project are folded
away under **For advanced users**. Setting up a new actuator, copying settings and
replacing an actuator are described here, but are opened from **Start** or from a
device in **Devices**. Replacing starts with choosing the gateway backup that
still holds the old device.

The page follows the language in the user's Home Assistant profile: German for
German users, English for everyone else. That includes messages, warnings and the
log. Notes saved inside a backup stay in the language they were written in.

The entry is there as long as a gateway is set up, whether or not **write access
to device settings** is enabled. The page and its commands always need an
administrator.

- **Back up everything now**: Home Assistant and then every gateway in one go, with the
  choices of the Home Assistant card and without asking a device by radio. It asks for a
  password first if none is set. If one part fails, the others are saved and the page
  names what is missing. For a thorough gateway backup use the button on its card.
- **Save**: gateway entry, devices, entities, floors, areas and labels, and
  optionally helpers, automations/scripts/scenes (with blueprints) and
  dashboards. Templates for settings and [floor plans](floor-plan.md) are always in it. If
  devices of other brands have a place on the [house dashboard](house-dashboard.md), a switch adds
  these places. It is off at first, because they are not part of OPUS. A restore names devices of the plans that do not exist any more, OPUS and other brands apart; they get no place, and nothing is created or deleted for them. Devices of other brands that were placed after the backup stay where they are. Each optional part can be left out. The page shows what a backup
  holds.
  An automation belongs to it if it names an OPUS entity or device, or an area, a
  floor or a label with one in it. Helpers on a saved dashboard are included.
- **Compare**: what changed since a backup. Changes nothing.
- **What changed**: the differences between two stored backups of the same kind, see
  below. Asks neither the gateway nor any device.
- **Date and version**: the list, an opened backup and the question before a restore
  show when a backup was made and with which version of Home Assistant or, for a gateway
  backup, which firmware. The page says so if the present version is another one. The
  file name of a gateway backup holds the firmware, because the content is encrypted.
- **Settings and templates**: copy settings from one actuator to others of the same
  type, or keep them as a template, see below.
- **Link wall switches**: which wall switch or sensor controls an actuator directly, see
  below.
- **Set up a new actuator**: from learning in to the backup, step by step, see below.
- **Check, then restore**: a restore only runs within 15 minutes after its own
  check: same administrator, same file, same options. The check is repeated right
  before, and if it shows anything else, nothing is written. A restore continues when the browser is closed.
  For a restore of Home Assistant the check also lists what would come back and runs, such as
  actions of automations and, for dashboards, add-ons ("custom:") as well as web pages that
  buttons and web page cards show or open, web addresses written into text cards, and addresses pictures and styles are loaded from.
- **Save the gateway**: names, rooms, profiles, parameters, link tables and
  device keys, read only. An opened backup lists the saved values of each device.
  A linked device that neither the backup nor Home Assistant knows can be another
  gateway, whose ID is its password. The page then shows only the last four characters,
  unless it is a button or a sensor that no device reports to.
  A thorough one also asks every actuator by radio. What an actuator did not answer
  is asked again at the end, up to two times with half a minute in between, and
  listed as an error if that fails as well. If an actuator stays silent at the first
  part of such an attempt, its other parts are skipped until the next one, which then
  begins with one of them.
  What is still missing then comes from what the gateway itself had stored, usually
  from the last read that worked. The log and the opened backup name these devices and
  parts, and for settings the time of the stored values.
  The log also shows for each actuator how strong the last signal was that the gateway
  had received from it before the backup, and when. An actuator that often stays silent
  and is mostly near -85 dBm or below is probably at the edge of the gateway's range; a
  repeater in between can help.
  The last line of the log is the result. **Successful**: everything is there, read by
  radio or from settings the gateway had stored within the last 24 hours. **Successful,
  with a note**: stored values are older or of unknown age, which is always so for links
  and the repeater mode of a silent actuator. **Incomplete**: something is missing, or
  the gateway stopped answering. Only in the second case the list marks the backup as
  incomplete. For a backup without radio reads it only says whether
  the gateway delivered everything.
  The log names devices and rooms as in Home Assistant, and as on the gateway where
  Home Assistant does not know them. A different name on the gateway is added. In an opened backup the saved name and room come
  first, other ones in Home Assistant are shown beside them.
  After four failed reads in a row the page waits 10 seconds and checks that the
  gateway still answers. If the gateway leaves a read without any answer for 45
  seconds, the page waits a minute and does not ask that device again in this
  backup; the second time the backup ends.
  If the gateway stops answering meanwhile, the backup ends there and keeps what was
  read. The page calls such a backup **incomplete** and does not count it as the last
  one.
- **Write back to the gateway**: name, parameters and link tables of chosen
  devices, after a check.
- **Emergency sheet**: an opened gateway backup as a printed page, see below.
- **Automatic backup**: at night the page backs up the gateway if something was changed on
  it, see [Automatic backup](#automatic-backup). Off until you switch it on.
- **Undo**: the page saves the present state before every restore and before writing
  to the gateway, see [Undo](#undo).

The start page shows the state, one card per kind of backup and the list of
backups. Each backup opens as its own page (`/opus-backup/<id>`) that leads
through the steps. The help button explains the rest in a few sentences.

Start with **Thorough backup** switched off. The optional scan generates extra
radio traffic and can take several minutes. During an earlier experimental
scan a gateway went offline and its uptime reset. The cause is unknown.
If the gateway drops offline, wait for it to recover and check the log
before considering another scan.

## Automatic backup

**Automatic backup** on the gateway card switches it on. It needs the password for
gateway backups to be set, but never asks for it. It covers gateway backups only, not
those of Home Assistant.

Every night at 5:30 (adjustable) the page looks at what the gateway has stored and
compares it with the last backup. It makes a backup only if something is different:

- a device is new or was removed
- name, room, profile, settings, links or repeater mode of a device were changed
- the gateway has another firmware

If nothing is different, nothing is written. A backup you made by hand counts as the last
one as well, so its content is not saved again the night after. The first backup is made
when you switch it on, and one follows if the last backup was deleted or if you started
over with a new password.

**No radio query.** A gateway with firmware 1.21.30 was seen to read all its actuators by
itself every night from about 4:08 on. The page only reads the result: three requests to
the gateway, none to a device. Hence the time after 5 o'clock; times from 4:00 to 4:59
are refused. What you change during the day is backed up the night after. If something
writes to a device while the gateway is read, nothing is saved and it is tried again.

**What is no change:** states, reception, measured values and the order of links. An actuator that is out of
reach is not removed: the gateway still lists it with its older values. If the last
backup holds newer ones, the older ones do not count either. Nor does another value for a
setting that the gateway has not read again since. A change on such an actuator
is noticed once the gateway has read it again. The gateway gives no time for links and
the repeater mode, so the time of the settings is used for them. Devices the gateway only
found, but nobody has taken over, do not count either. If it is not known
which value is newer, or if the clock of the gateway is off by more than an hour, the page
rather makes one backup too many.

If Home Assistant was off at that time, the page looks about ten minutes after the next
start. A backup that was made while the clock was wrong and is dated in the future does not
count as the latest one and never takes the place of others when old ones are tidied up;
another one follows the next night.

An automatic backup holds what the gateway had stored, and no heating calendars. So also
back up by hand, best with **Thorough backup**: before an update of the gateway or of
Home Assistant, and before you delete a device or learn one in.

**If it does not work,** for example because the gateway is off or another job is running,
it tries again after 30 minutes, four times in all, but not between 4 and 5 o'clock.
After that a notice appears under Repairs, also if the backup stayed incomplete. In that
case the page looks again once every night until there is a complete one, even if nothing
else is changed. The notice goes as soon as it works again. The
gateway card shows the last look with its result and when the next one is due.

The sensors *Backup state* and *Last backup* of the gateway tell automations how it went,
see [Sensors for automations](system-check.md#sensors-for-automations).

**Tidying up.** The last 10 automatic backups stay, and the latest one of each month back
to six months ago. Both numbers are adjustable, and the page names what would be deleted
before you save them. Old ones are deleted only after a new backup was stored
completely. Incomplete backups are counted apart, so they never replace a complete one. The same goes
for a backup made while the gateway did not list some values it had before. Another one
follows once it lists them again.
If a backup holds far fewer devices than an earlier one (at least three and a quarter of
all are missing, e.g. because the gateway is set up anew), no automatic backup of this
gateway is deleted any more, neither here nor on the network storage. A notice under
**Settings > System > Repairs** names the fullest backup. Tidying up goes on once the gateway
has as many devices again, or after you deleted that backup.
Each deletion is in the log of the backup and in the log of Home Assistant. Backups
you made or uploaded, those from before writing and those with something not confirmed yet
are never deleted. Automatic backups are tagged, and their file name ends in `-auto`. After
you deleted a gateway in Home Assistant, its automatic backups stay as well.

Home Assistant cannot open its own backups. For the comparison it therefore keeps, in
`.storage/opus_greennet.automatic_backup`, the names of the devices and short hashes of
the other values. No device key and no gateway ID is in it.

Known limits: if Home Assistant stops in the moment between writing an automatic backup
and noting it, that one file is not tidied up later; delete it by hand. Whether the clock
of a gateway is already right when it reads its actuators after the nightly restart was
not measured; if it is not, a change can go unnoticed until the next one.

It was tested with the simulated gateway only, not on real hardware.

## Warning about unexpected changes

**Warn about unexpected changes** in the dialog of the automatic backup is off until you
switch it on. It needs the automatic backup, because it uses what that reads at night:
no further request to the gateway, no radio query and no password.

After each nightly look, also if no backup was needed, the page compares the gateway with
the state you confirmed last. At first that is what the gateway has stored when you switch
the warning on, for which it is read once more (without radio); if it does not answer
then, it is the last backup, and between 4 and 5 o'clock what the next look finds. So switching off and on again confirms everything. It reports, in
one notification for all devices:

- a device that is not on the gateway any more, and a new one
- another name, room or profile, other settings, links or repeater mode

The gateway card lists the same and has a button for each device and one for all to
confirm that a change is wanted. After that it is not reported again. The notification
comes when something else is open than the night before, and after a restart as long as
something is open. If everything is set back, it goes by itself.

**What the page writes** is wanted: writing back to the gateway and undoing it. The
exception are links: if somebody else had linked something to the device before, this is
still reported, although the page sends the whole table. A device you take over or name
with the guide for new devices is wanted too: a new one with everything the next nightly
look finds on it, one that was confirmed before only with its new name. Changes
from anywhere else are reported, also those made with the entities and actions of Home
Assistant, so that an automation that sets something by mistake is noticed too.

**A silent actuator is not missing:** the gateway still lists it. What it does not list at
the moment, or only with an older time, is compared once it does. If the gateway lists no
devices at all, that is a failed look and not a change.

Like every notification of Home Assistant, this one is shown to all its users, not only to
administrators. Home Assistant keeps names and short hashes only, in `.storage/opus_greennet.deviations`:
no device key, no password, no ID of a gateway that is set up here and no value in plain text. So the warning can name a setting,
but not its old and new value. **What changed** shows them, with your password, if there
is a backup from before and one from after. Switching the warning or the automatic backup
off deletes the content of this file.

Known limit: if a value the gateway had stored was already outdated when you confirmed it,
the right one is reported as a change once the gateway has read it. A device the gateway
lists as found but not taken over is not reported as missing: while it reads in a device
it looks the same.

It was tested with the simulated gateway only, not on real hardware.

## Copy on a network storage

The page can copy every encrypted backup to a network storage that is set up in Home
Assistant. It is off until you choose a storage.

1. In Home Assistant, open **Settings > System > Storage**, add the network storage and
   choose **Share** as its usage.
2. On the backup page, press **Choose storage** and pick it from the list.

The page only gets the names of the storages. Address, user and password stay with Home
Assistant. A storage with the usage **Backup** cannot be reached by an integration, and
one with the usage **Media** can be browsed by every user, so neither can be chosen. This
needs Home Assistant OS; without its Supervisor the card says that it is not available.

**What is copied.** Encrypted backups only, those already there included. Backups of Home
Assistant are encrypted once a password for backups is set, see
[below](#the-password-for-gateway-backups). Older plain ones stay readable here and are
never copied. The copies are in the folder `opus_greennet_backups` on the storage.

**A backup that is damaged here** is not copied, so it never takes the place of a good
copy. The card names it. Delete it here, then bring the copy back. If only the
locked key in a backup is another one, although you did not change the password, the copy
stays as it is too.

**Every copy is checked.** It is written under another name, read back and compared by its
SHA-256 checksum. Only then does it get its real name.

**Once a day** the page looks whether all copies are still there, also without a new
backup. **Check again** does that at once.

**If the storage is off,** the backup in Home Assistant is made and counts all the same.
The copy is made up for after 5 minutes, then after 30, then every hour. A notification
gives the reason, once per reason. The card also says what Home Assistant told about the
connection at that attempt: that it could not connect the storage, was just connecting
it, or saw it as connected or not connected. Home Assistant keeps an empty local folder
for a storage that is not connected. The page notices that and writes nothing there.

If the storage is full, the page still tidies up there and then tries again.

**Tidying up.** Old automatic backups go from the storage by the same numbers as here.
Only files the page has copied itself and that still have the same checksum are ever
replaced or removed. Backups made by hand and those from before writing stay there until
you delete them there. Deleting a backup on the page leaves its copy.

After a change of the password the copies get the new one too. If Home Assistant itself is
later set back to a state from before that change, the copies keep the newer password.
Where Home Assistant has no note of a copy, for example because the storage was added again
under another name, it cannot tell which password is the newer one. The page then names the
file and counts it as not copied. If the password here is the right one, delete the file on
the storage; it is then copied again. A copy also stays as it is, and the page names the
file, if the locked key in the file here is another one than the key stored in Home
Assistant: the file can be damaged then.

**Bring back from there** lists the backups that are only on the storage and copies one
back under its old name. It works on a fresh installation as well: set up the storage,
choose it, bring the backup back and open it with the password it was made with. A copy
whose content was changed on the storage since is refused, as long as Home Assistant still
has its note of the checksum.

Known limits:

- A copy that is only on the storage keeps its old password when you change the password.
  So does a backup here that cannot be read at that moment; the page counts it among those
  that keep another password.
- Whoever can write to the storage can delete the copies, or give an old backup the name
  of a newer one. If the date in the name is off by more than a day, the page says so when
  you open the backup, also for one that counts as uploaded. They cannot read a backup or make one that passes as yours.
- The file names show when a backup was made and the firmware of the gateway.
- Copying was tested with a made-up storage only, not with a real NAS.

**Network.** The connection goes from Home Assistant to the NAS, never the other way. If
both are in the same network, no rule is needed. Else allow exactly one:

| Storage | From | To | Port |
|---|---|---|---|
| Samba/Windows (SMB, recommended) | Home Assistant only | NAS only | TCP 445 |
| NFS version 4 | Home Assistant only | NAS only | TCP 2049 |

Replies need the usual rule for established and related connections. Give the NAS a user
of its own that can write to this one share and to nothing else. NFS has no password
here; allow only the address of Home Assistant in the export.

## What changed between two backups

**What changed** above the list of backups compares two of them, once there are two of
the same kind. It only reads the two files. The older one always counts as the state
before, in whichever order you pick them. Encrypted backups need their password, or both
passwords if they differ. The page clears the fields as soon as you start comparing.

For gateway backups it shows per device, with name and room, what is new, removed or
changed: name, room, profile, settings, links, repeater mode and heating calendar, with
the old and the new value. Of a heating calendar it only says that it changed. Device
keys, states and measured values are not compared.

- **Changed**: the newer value was read later than the older one. If neither backup
  asked the device, the gateway's own store has changed in between.
- **Maybe changed**: one of the values is only what the gateway had stored. Either the
  newer backup holds a value that can be older than the other one, or the value in the
  older backup was outdated already. The page gives the reason and, for settings, the
  time of the stored value. The gateway gives no time for links and the repeater mode,
  so they are listed here more often.
- **Not comparable**: one of the backups does not hold the value. That is never shown as
  removed.

For Home Assistant backups it lists the same differences as **Compare only**, with old
and new values where they fit in a line. Of fields that can hold a password or a key it
only says that they changed. What one of the backups was made without is not compared,
and what only a backup of everything holds is not shown. In a backup of what uses OPUS
devices, something can also be new or gone because it began or stopped using one. A
dashboard or the options of a helper that only one of the backups could read do not
count as changed, nor do helpers, scripts and blueprints that a backup only finds
through what it could not read. Both are listed under **Good to know**.

The ID of a gateway is never shown. A link to the gateway of a backup is called
"this gateway". Of any other linked device that the backups do not know, unless it is a
button or sensor, only the last four characters are shown, as it may be a gateway too. That
also holds for a button or sensor that a device reports to.

## Comparing a project file of the ConfigTool

The project file (`.viactp`) is the export of your installation from the OPUS ConfigTool,
the PC program for the USB radio stick. **Compare with ConfigTool project** on the gateway
card shows where it and a gateway differ. It only compares: nothing is written, and the
gateway answers from what it has stored, without radio.

The result starts with the number of devices per group; a click on a number opens the
group. Devices that are set up differently come first, with settings, repeater mode and
links of the file and the gateway side by side. Devices where only the name or room
differs follow, then those that are only in the file or only on the gateway. A device can
be only in the file on purpose, for example because it was hidden on the gateway or taken
out. A device of which the gateway has not stored everything the file holds counts as
"not fully comparable". If the file does not name this gateway or has an unknown format,
the page says so at the top.

The page names the date of the file. The file itself holds none, so this is when it was
last saved; copying or downloading it can make that later. If the gateway got a value
before that date, or does not say when, the page adds that to the difference.

What to know about the values:

- Settings are those entered in the ConfigTool, also if they were never sent to the
  device. Links and the functions of rocker B and the external input are those of the
  last transfer to the device.
- A setting is only compared if its meaning in the file is known. The page names the
  others. This includes the function of rocker A of switches, the ramp times of
  older dimmers and most settings of detectors.
- For the rocker of a button the file has only a number. If it does not fit, the page
  asks to check it in the ConfigTool. Which output of a two-channel switch a link
  belongs to is not compared.

The file holds device keys in clear text. **It is read in the browser and never sent,
stored or logged.** Home Assistant gets only names, rooms, device IDs, the compared
settings and link tables, and keeps none of it. If you have turned on debug logging for
Home Assistant's own `websocket_api`, it logs these messages like all others. Of a
linked address that is not a device of the file, only the last four characters leave the
browser, as it can be a gateway, whose ID is its password.

Only files up to 10 MiB with up to 2000 devices are read. A file with a document type or
entities is refused before it is parsed, as the ConfigTool writes none.

## Restoring the Home Assistant backup

An encrypted backup asks for its password when you open it; writing after the check does
not ask again.

**Check** counts what would change and lists what the automations,
scripts, scenes, helpers and dashboards to be written will run, including the events
they fire, embedded web pages and the web addresses they name or load pictures from,
also those of areas. An address that a template puts together is only known when it
runs: for text cards and helpers the list says so, for automations and scripts it does
not. Read that list before you restore a
file you did not create yourself. It is a list of names to look at, not a
security check.

Without **Overwrite what exists**, whatever is still there keeps its content, and the
check names what differs. Entities and devices are the exception: their names,
entity IDs, areas, labels and aliases are always set back. If an automation, script,
scene or dashboard that stays as it is still names an entity ID that moves this way,
the check lists it, because the ID can stand for another entity then. Their other settings,
such as icon, device class, category, hidden or disabled, are set back only if the
entity, device or gateway was added again since the backup. The same goes for the
title and the options of the gateway, and for the travel times of blinds that were
entered in Home Assistant. If the restore sets such times, it loads the gateway entry
again at the end: its entities are unavailable for a moment. The same goes for your
[notes about actuators](system-check.md#notes-about-actuators), without loading again; a
device without a note in the backup keeps the one it has.
With it, these are set back as well: all settings of entities, devices and the
gateway, helpers with their titles and options, blueprints, dashboards, floors,
areas with their sensors, labels, categories and whether an automation is on or
off. Options of an entity that were set after the backup are removed.
Write access to device settings is never switched on or off by a restore.
Actuators excluded from [finding an actuator](devices.md#finding-an-actuator) count
as a gateway option, but a restore only adds them back and never removes one.

- A new automation is on or off as in the backup. One that was off is never on in
  between, even if the restore stops halfway. The exception is an automation with
  `initial_state: true`: Home Assistant turns it on for a moment when it is written.
- An automation that does not work at the time of the backup is neither on nor off. The backup names it, and
  the restore asks you to check it.
- If a restore is interrupted, run **Check** and **Restore** again. What is missing is
  created. A helper that did not get all its options and an area that did not get its
  floor are named by the check, and **Overwrite what exists** sets them. After a power
  cut, an automation with `initial_state: true` that was off can be on until then.
  An interrupted restore can leave `initial_state: false` in an automation that was
  off. The next one takes it out, also without **Overwrite what exists**, and the
  check names it: if you set it yourself, set it again afterwards.
- What only looks like a saved item is not taken for it. If there is a helper with the
  same title and other options, or another area was given the saved name, the check
  leaves it to you.
- If an entity ID is taken by something else, the helper gets another one and the
  check says so.
- A helper that keeps its settings where Home Assistant shows them nowhere, such as
  a one-time password, is named and has to be created by hand.
- Automations, scripts, scenes and helpers in YAML files that Home Assistant does not
  edit are not backed up. The backup names those it knows about.
- With more than one gateway, a new one counts as the replacement only if it has at
  least one of the saved devices. Learn in a device first.
- The temperature and humidity sensors of an area are not compared. An existing area
  without them gets them back.

After a gateway was added again, its devices have new internal IDs. Existing
automations and dashboards that still name an ID that is gone are pointed to the
new device, also those that are not in the backup, and the check lists each one with
old and new name. The same goes for areas, floors and labels that get a new ID, also
as the input of a blueprint. An ID that still exists is never replaced. Automations
and scripts in YAML files are not changed; the check names the IDs to replace there.

Some blueprints are left to you, with a notice: those without content in the
backup (nothing is downloaded, neither for a backup nor for a restore; the notice
names the source), those that read other files, secrets or environment variables,
and those whose YAML cannot be checked. That includes lists and mappings that contain
themselves, the types `!!set`, `!!pairs` and `!!omap`, and blueprints with more than
200,000 values once repeated parts are written out. One that is there but that Home Assistant
cannot read is replaced only with **Overwrite what exists**.

In an installation in daily use only one entity name was restored. A full restore ran in
test installations: with the simulated gateway, and with a real one (firmware 1.21.30)
that was only read. The largest had 51 devices and 60 automations. Home Assistant was
also killed at several steps and the restore repeated.

An encrypted backup that you upload keeps the date in its file name
(`opus-gateway-<date>-…` or `opus-ha-<date>-…`). If you
renamed the file, the page shows it as uploaded and does not count it as the last
backup.

## A device was deleted on the gateway

| What | How it comes back |
|---|---|
| The device itself | You learn it in again. No backup can create it |
| Name, settings, links to buttons and sensors | The page writes them back after a check |
| Room, repeater mode | By hand, the page shows the saved value |
| Heating calendar | By hand. It is in the file after a thorough backup, but not shown on the page |
| Settings of battery sensors | By hand, they sleep and cannot be reached reliably |
| Settings a device keeps for each channel | By hand, the page shows the value and its channel |
| States | Not restored, the device reports them again |

If you delete a **host device**, all its associated devices are gone as well. Each
one has to be learned in again.

The page compares the backup with the gateway it came from. If that gateway is not
set up in Home Assistant, the page says that no comparison is possible and reports
no device as missing. You can then choose another gateway to compare with and to
write back to, for example a replacement.

1. Learn the device in again (**Start learn mode** at the gateway in Home
   Assistant, then the learn button on the device).
2. Open the gateway backup, press **It is learned in**, which selects the
   device, then **Check** (only reads).
3. **Write back**. Before anything is written, the page names the backup with its date
   and firmware and the gateway with its present one.
4. Check and restore the Home Assistant backup for areas, helpers and
   automations.

Rules for writing back:

- Write access to device settings has to be on, and only what the last check
  (at most 15 minutes old) showed is written. Each device is compared once more
  right before; if anything moved, nothing is written to it. A part that no longer
  answers then is left out.
- Settings changed in Home Assistant meanwhile wait until the device is done. Links
  are read again right before they are sent; if a button was linked in between, they
  are not sent.
- Settings and links are read by radio, each on its own. One that cannot be read is
  **not confirmed yet**: nothing of it is written, the name and the other one are. The
  page remembers this for each backup, also after a restart. Below the backup in the
  list it names the device and the parts and says why. Once the device answers again,
  press **See what is missing** there and open the backup. **Do not remind me** only
  removes the reminder and needs no password; nothing is written to the device. Only the
  device ID, the gateway entry and the parts are kept in Home Assistant, no saved values.
  A check alone is enough to note a part.
  After a failed device read, the page checks the gateway’s last remote
  management status with one extra gateway request, without a radio query.
  If the gateway reports *Wrong secure code*, waiting is unlikely to help.
  An HTTP 502 alone does not establish the cause.
- Before the first write, the page notes everything it is about to write as open, and
  takes a part off once it is read back. So after a restart, a power cut or a gateway
  that went away in the middle, the backup names what has not been confirmed. The same
  goes for a value a device refused. **Start** points to it as well. If you do not want
  a device to be named any more, press the cross next to it. Once you have undone all
  that a run has written, the page does not remind you of its backup any more.
- If the gateway fails or refuses access during the pre-write check, the
  device is skipped. A failure during writing can leave some changes applied.
- If the answer of a device does not name a list of links, it counts as empty only if
  the gateway has none stored either. Otherwise the links stay open.
- Every request is sent once and read back. What did not arrive is reported.
  After writing links, the whole list is compared: a link that is missing, new or
  there twice is reported as well. So is a name, a room or a setting that is
  different afterwards although it was not written.
- Parameters are written only if the device reports them and its catalog allows
  the value. If only one of two limits could be written and it would contradict the
  other one, both are left to you. Link tables are merged: present links stay exactly as they are
  (only an undo removes links, namely those the page added),
  saved links are added, and the link to the gateway of the backup is never
  copied. A saved link with unknown fields, or one that is present with other
  values, is left to you.
- A device that the gateway is still reading in (about a minute after learning it
  in) is left alone, with a notice to check again.
- An actuator can keep its settings and links while it is deleted on the gateway.
  The check then shows nothing to write for them.
- The device ID and profile must match the backup. A missing or invalid
  profile blocks writing. The gateway itself is never a restore target.
  For a new device in place of a broken one, see
  [Replacing an actuator](#replacing-an-actuator).

In [beta 2 hardware testing](https://github.com/kegelmeier/ha-opus-greennet/pull/257#issuecomment-8146162232)
on firmware 1.21.30, restoring a socket’s name and LED colour preserved its
settings and links. The beta 3 fixes were tested with a simulated gateway.
During earlier hardware tests on firmware 1.21.30, the name and one setting (LED colour) were
written back to one switch, also with the connection cut in the middle and
finished afterwards. Room, other settings and links stayed as they were. A wall
switch entry was added to the link table of another switch in the same way, also
with the connection cut before and after the write. The entries for the two
gateways stayed. The other switch was also deleted on the gateway and learned in again:
it had kept its settings and links, and its name and LED colour, changed by hand
afterwards, were written back. Other kinds of links and devices were not tried.

## Replacing an actuator

For a broken actuator with a new one in its place:

1. Install the new actuator and learn it in at the gateway.
2. Open a gateway backup that still holds the old one, press **Choose** at **Replace
   an actuator**, and select the old and the new actuator.
3. **Check** (only reads) and look at what would change.
4. **Replace**. The state before is saved first, and everything is read back.
5. Make a new gateway backup. The opened one still holds the old actuator.

Only an actuator of the same type is offered: all profiles have to be the same, and
the product as far as both devices name it. Another firmware, a replacement that was
already in use when the backup was made, and an old actuator that is still at the
gateway each give a warning.

**A dimmer that is no longer made.** The 1 channel dimmer from 2017 (563.035) can also be
replaced with its successor, the universal dimmer 563.076. It is marked as successor
model in the list. Name, links and the entities in Home Assistant go to it. Settings do
not, because it has other ones: the check lists the old values, and you set what fits.
Check its dimming principle and load limits against your lamps before you switch it on.
The rocker at the new dimmer uses another profile (F6-02-01 instead of F6-03-01), so
links that start from the old dimmer's own rocker are named for you to make by hand.
Entities for settings the new dimmer does not have are named, too. This was only tested
with the simulated gateway.

**What is transferred.** Name, settings and links go to the new actuator by the rules
[above](#a-device-was-deleted-on-the-gateway). Room and repeater mode are named for
you to set by hand. The device ID, keys and the learn-in code stay with the old one.

**Links of other actuators.** The check looks for actuators that may be linked to the
old one: as the gateway has stored it, as the backup has it, and those the old one was
linked to. It reads their links by radio and changes only the ones to the old device.
A link with unknown details, or one the new actuator already has with other values, is
left to you.

**Home Assistant.** The registry entries of the old actuator go on with the new one.
Entity IDs, names, areas, history, automations and helpers stay as they are, and so do
values set for it in the options, such as blind travel times, and its note. The entries made for the
new actuator in the meantime are removed. The gateway is loaded again for this, so its
entities are unavailable for a moment. You can switch this part off in the dialog.

- If a helper is built on an entity that would go, nothing is taken over: Home
  Assistant would delete the helper as well. Change it first, then check again.
- Automations and scripts that already use the new actuator are named; adjust them
  afterwards.
- Delete the old actuator at the gateway in the end. As long as it is there, it gets
  new entities.
- A switch or light entry from an earlier version gets the ID the new actuator
  uses. If it has no counterpart there, nothing is taken over until you delete it.
- If old and new actuator were linked with each other, that link is not transferred,
  and a link of the new one to the old one is named for you to remove.

**The name.** The gateway allows each name only once (seen on firmware 1.21.30:
"duplicated ID", status 400). As long as the old actuator, or another device, has the
name, the check says so and the rest is written without it. Delete the old actuator at
the gateway, then choose the same two actuators again: only the name is written then.

What cannot be read is **open** and not written. Choose the same two actuators again
later and only the rest is written. If nothing but the name arrives on the new actuator, also
because it refuses its settings and links, the others and Home Assistant are left alone. Not
so if it is in use from an earlier attempt, with a link or with the entities of the old one.

On real hardware (firmware 1.21.30) this was tried with two working switches: the LED
colour and all 36 entities went to the replacement, and an undo brought both back as
they were. The gateway refused the name, because the old switch still had it; the
check now says so before. Replacing a device that is really gone, links and other
types were tested with the simulated gateway only.

After an undo the replacement is a new device in Home Assistant, with its former
entity IDs, names, area and labels. A device automation made for it has to be chosen
again.

## Copying settings to other actuators

**Copy settings** under **More tasks** on the start page takes settings from one actuator to others on the
same gateway. A target must have the same profile, product ID and manufacturer.

1. Choose the actuator that is set up the way you want it. The page reads its settings
   by radio.
2. Choose the settings and the targets. Name, room, links, IDs and keys are not
   offered and are never copied. Travel time, slat rotation time and maximum
   holding time belong to one blind and its motor: they come with a warning and are not preselected.
3. **Check** reads every target and shows the old and the new value for each. Nothing
   is written yet.
4. **Write** saves the present state of the devices that change, writes one after
   another and reads each one back. **Undo** works as described below.

The rules for writing are those of a restore: write access has to be on, the write has
to follow within 15 minutes after the check, and only values the device accepts are
sent. The first check asks for a password for gateway backups if there is none,
because the state before writing is stored encrypted.

Once you press **Write**, or **Try again later** if no target could be reached, what
does not arrive is listed as **Not confirmed yet** with its values, also after a restart of
Home Assistant. A check alone remembers nothing. **See what is
missing** starts with a check again. A setting the device does not accept
stays on the list as well. The cross takes a device off the list; nothing is written to
it. If the gateway is deleted in Home Assistant, its list is gone too.

Settings that a device keeps for each channel separately cannot be copied, because a
write cannot name the channel. Settings the page does not know are not offered.

### Templates

**Save as template** keeps the selected settings under a name, for example "Socket
standard". A template holds the settings, their units and the type of device (profile,
product ID and manufacturer). It holds no name, room, link, ID or key of the device it
was made from, so it stays usable when that device or the gateway is replaced. Travel
time, slat rotation time and maximum holding time are only in it if you select them.

- **Use** offers the actuators of the same type on the selected gateway. From there on
  everything works as for copying: check, state saved before, values read back, **Undo**
  and **Not confirmed yet**. Measured values are not preselected here either.
- The pencil changes the name and the values and takes settings out. For this the page
  asks one device of the type by radio which values it accepts, a second one if the
  first is silent, and keeps the answer for 15 minutes. If none answers, only
  the name and the selection can be changed. While a job is running the pencil is off. To add settings, read an actuator and
  save them in place of the template.
- Changing or deleting a template writes nothing to a device. What is still open keeps
  the values that were checked.

Templates belong to Home Assistant, not to a gateway entry, and stay when the entry is
deleted. They are in `.storage/opus_greennet.setting_templates`, so Home Assistant's own
backup holds them, and in the Home Assistant backups of this page. A restore brings back
missing ones and replaces changed ones only with **Overwrite what exists**. An undo does not
delete a template that a restore created.

Copying and templates were tested with the simulated gateway only, not on real hardware.

## Linking wall switches and sensors

**Link wall switches** on the start page and in the tab **Who controls what** links a wall
switch, a motion detector or another sensor directly to actuators, or takes such a link
away. The link is stored in the actuator, so it works without Home Assistant and without
the gateway.

1. Choose the wall switch or sensor. **Find it by pressing** listens for a minute. Firmware
   1.21.30 often only reports the actuator that reacts; the page then offers the
   switches linked to that actuator. The address of a switch nothing is linked to yet is
   typed in from its label. The address of a gateway is refused.
2. Choose the rocker, then tap what it should do: switch on and off, move blinds up and
   down, *all off*, *all on* or, for blinds, *all up* and *all down* (the gateway calls the
   last four central off, on, up and down). Below each function is what the rocker controls
   with it now. A motion detector has no rocker; it can switch the devices on at motion and
   decide whether it is dark enough for that. Above the list of devices you can then enter
   below how many lux they switch on, for how many minutes they stay on and whether they go
   off by themselves (operation mode *timer* or *toggle*). **More settings**, also there for
   a wall switch that switches on and off, holds the warning before going off and the own
   rocker of the device: uncoupled (*inactive*), it no longer switches the device, only
   linked senders and Home Assistant do. An empty field changes nothing. All of these are
   settings of the switched device, so everything linked to it shares them. The time
   applies in the mode *timer* only, and in that mode the wall switch follows it too.
   A linked motion detector needs that mode: a double switch did not react to motion in the
   mode *toggle*, but did in the mode *timer*. The page warns if a chosen device is in
   another mode. Dimmers and blinds do not have these settings on the page. Dimmers accept no motion detector. A smoke or
   heat detector or a wind sensor can switch on or off or move the blinds up or down; the
   gateway accepts this. A link cannot lock
   the blinds at the top after a fire alarm; that takes an automation with the *Blockage*
   switch of the blind. The page says what
   happens and when, and only offers what the gateway can write. A door or window contact or
   a window handle keeps the wall switch from moving a blind down while it is open; commands
   from Home Assistant still move it down, and a tilted window does not count as open.
   Test every link after setting it up. The page asks for this once the link is written.
3. Tick the outputs. What is linked now is ticked already; taking a tick away removes the
   link. **Select all** leaves out the outputs that are excluded from *Find an actuator*,
   for example a siren.
4. **Next** reads the links of each device and what it accepts by radio, and shows what
   would change. **Write** saves the present state, writes, and reads back. **Undo** works
   as described below. The rules for writing are those of a restore.

A rocker has one function for each output: another one replaces it. All other links stay as
they are. The page says so if all places of a device are taken (14 on the devices
read so far) or if another sensor already decides on the brightness.

The page never writes an empty list, see [Undo](#undo). So it does not remove the
last link of a device, and it cannot take back the very first one. It says so before
writing.

If a device is silent, nothing is written to it and nothing is remembered: choose it
again later.

On a real gateway (firmware 1.21.30) a socket was linked to a rocker to switch on and off and
as *all off*, and undone, and a motion detector switched a light in the mode *timer*. The lux
value, blinds, dimmers and the other sensors were tested with the simulated gateway only.

### Removing a former gateway

An actuator reports its state to a few receivers, two on the devices read so far. A
gateway that was replaced can still take one of these places. **Former gateway in the
devices?** below the list of buttons shows every receiver that neither this gateway nor
Home Assistant knows, by the last four characters of its address. Nothing is ticked at
first: whether it is a second gateway that is still in use, or a service tool, is for you
to know.

**Next** reads the links of each chosen device by radio and shows what would change,
**Write** saves the present state, writes the list of receivers and reads it back. The
wall switches of the device are not sent. **Undo** adds the receiver again. A device is
left alone if it names no link to the gateway in use, because it could then no longer
report to anybody. If the gateway does not tell its base ID, the page offers no receiver:
one of them could be the gateway itself.

It was tested with the simulated gateway only, not on real hardware.

## Setting up a new actuator

**Set up a new actuator** on the start page leads through five steps. Only learning in
has to come first. Every other step can be skipped: the device stays under **Not finished
yet**, also after a restart, until you do what is open or press **Finish**.

1. **Learn in.** Starts the gateway's learn mode (firmware 1.21 or newer, write access on).
   Devices the gateway finds are listed with ID, type and signal strength. Nothing is sent
   for a device you do not choose, so one of your neighbours stays out. If the gateway takes
   over a device by itself, Home Assistant adds it too; the page then says so and how to
   delete it. What you do not choose stays on the gateway's list of
   new devices and in this one. Actuators that were learned in with the OPUS ConfigTool are under **Already on
   the gateway**.
2. **Name and room.** The name you type is the one in Home Assistant. The page derives the
   name for the gateway from it, without accents and spaces, and you can change it. A name
   another device has is refused before anything is sent. Taking over and naming is one
   request; learn mode ends before it. The room is an area in Home Assistant. Firmware
   1.21.30 does not accept a room, so it is not sent to the gateway.
3. **Settings.** From a template, from another actuator of the same type, or typed in.
   Everything works as for copying: check, state saved before, values read back, **Undo**
   and **Not confirmed yet**.
4. **Reception.** The page asks the actuator for its state three times, which switches
   nothing, and shows the strength of the answers in plain words. From -82 dBm down, or if an
   answer is missing, reception is called weak and a tip says what helps. For a sensor the
   page shows how the gateway heard it last. Without any answer the step stays open.
5. **Backup.** Makes a gateway backup. If something is missing in it, the step stays open.

Learn mode always ends. The gateway does it after three minutes. Home Assistant looks a
moment later, whether the page is open or not, and ends it if it is still on, also if write
access was turned off meanwhile. After a restart of Home Assistant in between only the gateway does.

What is open is in `.storage/opus_greennet.device_setups`.

What is known about firmware 1.21.30 from a real gateway: starting and ending learn mode,
giving a name (with the device ID in the request), writing settings, status queries with a
fresh signal strength, and backups. The steps after learning in were run there with one actuator
that was already on the gateway. In learn mode two wall switches were found: they waited with
`operable: false`, and stayed on the gateway's list of new devices after learn mode, as
nobody took them over. Learn mode was off again after three minutes; whether the gateway or
Home Assistant ended it was not told apart. Not tried there: taking over a found device.

## Emergency sheet

Choose **Print the emergency sheet** under **More tasks** on **Start** or open **Emergency sheet** in the tab
**Backup**, pick a gateway backup (the newest one is chosen already) and enter its
password. It is also in every opened gateway backup. Press **Show**, then **Print or save
as PDF**. It is laid out for A4 in black and white and holds:

- date of the backup, firmware of the gateway and the last four characters of its ID
- what to do after a total failure, in order, and two lines to note where the backup
  file and its password are kept
- for the family: how to switch each lamp, socket and blind [without Home Assistant and
  gateway](link-plan.md#when-home-assistant-is-down). This is not from the backup but as it is
  today, and is left out if the gateway of the backup is not set up or not connected here
- your [floor plans](floor-plan.md), if there are any: the drawn rooms with the devices as
  numbered points and a list of the numbers below. They are as they are today, and the picture
  you uploaded is never printed
- the rooms with the number of their actuators
- every actuator by room with a box to tick off, name, type, device ID,
  [article number](#article-numbers), settings and links; what was not read by radio is
  marked. Your [note about it](system-check.md#notes-about-actuators) is printed as it is today
- buttons, sensors and other devices with name, room, type, device ID and settings, valve
  drives also with their article number, because they have to be learned in again as well

Rooms are those of the gateway; where it has none, the area in Home Assistant is
used. Device keys and passwords are never on it. Of settings and link details only
known ones are printed, others are counted. A linked device that nothing here knows
can be another gateway, whose ID is a password: unless its link has the profile of a
button or sensor, only the last four characters are printed. The same goes for an
unknown device that actuators report to, even where it is linked like a button.
Heating calendars are not on it.

**Device list (CSV)** next to it downloads all devices as a table: name, room, type,
article number, product status, device ID, last message and signal strength at the time
of the backup, settings, links and your note. The same rules apply to what is left out. The file is made for Excel: a German
page writes semicolons, an English one commas. Device IDs, and names that Excel would take
for a number or a date, are written as `="05…"`; another program may show that as it is. A name that begins
like a formula gets an apostrophe in front, also behind a comma or semicolon in it.

Both files are named after the day of the backup and the gateway as it is called in
Home Assistant, for example `2026-12-24_Opus-GreenNet-C3D4_Emergency-sheet.pdf` and
`2026-12-24_Opus-GreenNet-C3D4_Device-list.csv`. Other characters than letters, digits
and `_` become `-`, and of a gateway ID in the title only the last four characters stay.
The browser suggests the name of the PDF when it is saved.

Home Assistant builds the sheet and the list for the open page and stores nothing. PDF and
CSV are not encrypted: they hold names, rooms and device IDs of your home. Printing needs a
browser; it was tried in Chromium. The Home Assistant app may not offer it.

### Article numbers

So that you can reorder a broken actuator, the sheet and the device list name its article
number. The gateway does not know it. It comes from a short list in the integration, by the product
ID the gateway reports, and says what the OPUS ConfigTool 3.0.5.54 (October 2026) says:

| Product status | Meaning |
| --- | --- |
| current | The product is still made. On the emergency sheet only the number is printed. |
| older version, the newer one has the same number and is set up by hand | Your version is no longer made, for example the 563.010 from 2016. Order the same number. |
| discontinued | No product with this number is made any more. |
| discontinued, successor 563.076 | The same, for the 1 channel dimmer 563.035, which can be [replaced with the universal dimmer](#replacing-an-actuator). |

A newer version with the same number reports another product ID. *Replacing an actuator*
takes only the same product or the successor above, so it does not offer the newer version
for the older one: set that one up by hand with the values on the sheet.

The status may have changed since, and it does not tell what is in stock. The list holds the
flush-mounted and plug-in actuators of OPUS and three valve drives. For any other device,
such as buttons, sensors and DIN rail modules, the number stays empty rather than guessed.

## Undo

Before the page writes to the gateway or restores Home Assistant, it saves the state
that is about to be overwritten. If that fails, nothing is written. The result then
offers **Undo**, and so does the list of backups. It opens that backup, checks first and
shows what would change. Right after writing or restoring the open page still has the
password and uses it once more; later it asks for it. An undo is saved beforehand as well,
so it can be undone too.

In the list these backups are tagged **before writing**, and their file name holds
`-before`. They do not count as the last backup. The page never deletes them on its own.
You can delete them yourself at any time, but then there is no undo.
One that is uploaded stays an undo backup only if its file name still holds `-before`,
and the page then warns that it was uploaded: an undo removes links and overwrites what
exists, which a restore never does. An uploaded gateway backup without `-before` in its name
is restored like a normal backup of those devices. One of Home Assistant stays an undo under
any name; the warning then appears as soon as it is open.

A backup of a gateway can also name a button or sensor that neither the gateway nor Home
Assistant knows. The check then says so and marks its name with "(according to the
backup)": once linked, it controls the device directly by radio. Only go on if you know it.

**Gateway.** The backup holds only the devices that were written to, with the values
the check has read. Like every gateway backup it is encrypted for your keys and
signed, so it opens with your password for gateway backups. Only while no such
password is set, it gets the password of the backup you wrote back.
Once the page is done, only what was really sent stays in it; if nothing was sent, it
is removed again. An undo touches only what the page wrote: it sets back the name and the settings, removes the links the page added
and leaves every other link alone. If one of the values was changed since, the check
says so. These stay with you, and the check names them:

- a name, if the device had none before: the page cannot remove one
- an added link that was changed since, or that was linked once more by hand
- the added links of a list that would be empty without them, see below
- a setting that is different now although the page did not write it
- a setting the device no longer accepts

After [replacing an actuator](#replacing-an-actuator), an undo also changes the links of
the other actuators back and gives the old one its entities in Home Assistant back. The
replacement gets new ones, with the names, area and labels it had before.

Links are removed by sending the list without them, which firmware 1.21.30 accepts.
The page reads the list back afterwards. If the gateway keeps the link, that is
reported as not accepted. Settings are written before a link is removed. If an actuator
should get its own rocker back and the settings fail, the link stays: else it could be left
without any button at the wall. If only other settings fail, the link is removed all the
same.

The gateway replaces the list it gets. So before anything is written, the page compares the
answer of the actuator with the list the gateway has stored (no radio). Only lists that are
sent count. If the answer lacks links the gateway lists, the actuator is read once more. The
same answer twice is taken as what it holds, for example after a reset: the check then names
the links that only the gateway lists, and they are not written. If the answers differ or the
second one fails, the links of this device are not written and stay open. Links that show up
only after the check stop the writing as well.

The page never writes an empty list of links. The manufacturer's ConfigTool avoids it as
well, because some actuators then send their answer to a wrong address. Whether this also
happens through the gateway is not known; one switch with firmware 1.21.30 of the gateway
took an empty list without trouble. So if an actuator had no button before and the page
added one, the undo leaves that link in place and names it. The actuator keeps following
that button until you remove the link by hand, for example with the ConfigTool. The same
goes for a replacement that had no links of its own: after an undo it still follows the
buttons of the old actuator, so with both in place one press moves both. A list that is
empty and stays empty is not sent.

**Home Assistant.** The page first saves everything, and once the restore is done
notes what it changed. An undo sets back exactly that, also if you changed it again
since, and leaves everything else alone. It never deletes: the check
lists what was added since, and you delete it by hand if you do not need it. Two
things Home Assistant or the page cannot set back are named by the check: an entity
that the integration itself had switched off or hidden, and a generated gateway title.
What cannot be read right before a restore is left alone, because it could not be
undone. If something cannot be read right after it, although it could be read before, the
whole state is kept as well. If a restore stops halfway, the whole state is kept. An undo then sets back everything
that is different, and the page warns about that.

On a real gateway (firmware 1.21.30) one undo was tested: the LED colour of one switch,
written and set back. Everything else was tested with the simulated gateway only.

## When something goes wrong

- If all radio reads fail for a device already marked *Wrong secure code*, the
  integration checks the gateway's status for that device without another radio
  request. If the gateway confirms the code problem, the backup skips retries,
  explains why and uses any values the gateway had stored.
- If the gateway cannot list its heating zones, the backup reports missing
  calendars unless every device profile rules out a heating zone. The extra
  profile D1-6C-00 counts next to a known blind profile, because Becker blinds
  list both. Unknown or
  malformed profiles keep the warning.
- Deleting a backup clears the finished banner of the job that made or checked it.
- Deleting a backup invalidates the last restore preview immediately. Wait for
  deletion to finish before starting another check. If deletion fails, run
  **Check** again before writing.
- A file that is not an encrypted gateway backup or a Home Assistant backup is refused
  on upload.
- So is a file with more than any installation holds: over 200 gateways, 5,000 devices in
  a gateway, 500 links in one direction of a device, 50,000 entries in a list or
  3 million values in all.
- A damaged Home Assistant backup is refused on upload. One already in the folder
  is listed with its error, the other backups stay usable. An encrypted one is refused
  if its signature does not fit, see [below](#every-backup-is-checked).
- A saved helper is created only if Home Assistant lists its integration as a
  helper. The check already names any other integration, or one that is not
  installed. Its entry is left out, the rest is restored.
- After a power or network interruption, wait for the gateway to recover. Open the
  backup again. For a gateway backup press **See what is missing**, for a Home Assistant
  backup check all of it. Verify the current values and review each remaining change
  before deciding whether to write again. Each run has its own undo; to get back to
  the very start, undo the newest one first.
- The gateway takes each name only once. A device whose name another one still has is
  reported and stays open; write it back once more when the other one has its own name
  again. If two devices have swapped their names, change one by hand first.
- If the gateway goes offline before it has delivered the device list, there is no
  backup. After that an incomplete one is saved, see above. A gateway that has
  restarted and is back already counts as gone offline too.
- A document that the gateway does not deliver is noted in the log, the rest is
  saved. Without the device list there is no backup. Entries without a valid
  device ID are counted there as well.
- If Home Assistant stops during a backup, start it again. After a power cut an
  unfinished `.part` file can be left; the page never shows it and removes it with a
  later backup.
- If the gateway is reloaded or removed in Home Assistant during a backup, the backup
  ends with an error and is not saved.
- A gateway that does not answer is named as such. Its devices are not reported
  as missing.
- With several gateways each saved gateway is matched to its own counterpart. A
  gateway that is not set up is left out with a notice.

## Deleting the gateway

| Situation | Page |
|---|---|
| Gateway deleted | gone, the backups stay |
| Gateway added again | back at once, with all backups; writing to devices needs write access |

A restore needs a connected gateway anyway, so the gap only affects looking at
and downloading backups. The files stay in the configuration folder.

## Files and protection

Backups are in `<config>/opus_greennet_backups`, readable by the owner only. An
update or removal of the integration does not touch them, and a full Home
Assistant backup includes them. After a deleted gateway was added again, the page
is back with all backups. A backup larger than 64 MiB is refused instead of stored,
because it could not be opened again.

- `ha-*-sealed.ohap` is a Home Assistant backup made after a password was set. It is
  encrypted and signed like a gateway backup, also the state saved before a restore.
- `ha-*.json` is a Home Assistant backup from before that and is not encrypted. It holds automations and dashboards as they
  are, including anything secret written into them. It also holds the gateway ID,
  which is the factory password of the gateway: keep the file as safe as a password.
  Without a password the state saved before a restore is such a file too. If the restore is interrupted,
  it holds all automations, helpers and dashboards, not only those of OPUS devices.
- `gateway-*.ogwp` holds device keys and is encrypted, see below.

### Every backup is checked

- **Before it is encrypted,** the content is read the way it is read when you open it. What
  could not be opened later is not saved, and the backup fails with the reason.
- **After it is written,** the file is read back from the disk and compared byte by byte.
  Only then does it get its name. If the disk damaged it, the file is removed and the
  backup counts as failed. The automatic backup then tries again and tells you under
  Repairs if it keeps failing.
- **In the list,** each file is read again when you open the page, at most once a day or when the
  file was changed. A damaged one is shown in red and cannot be opened. If
  the last automatic backup is damaged or gone, a new one is made the next night.

What the check can tell without your password:

| Backup | Checked | Not checked |
|---|---|---|
| Encrypted and signed | the signature fits the content, so the content is undamaged | whether your password opens it, and whether the signature is yours |
| Home Assistant, not encrypted | it can be read and its structure is right | whether a value was changed: it has no signature |
| With a password of its own (older) | only that the file can be read | whether it is undamaged |

The locked private key in the file is not covered by the signature. So the only full proof
is to open a backup with your password, which also confirms that it is genuine. Do
that once in a while. The check does not compare the backup with the gateway either: what
could not be read there is named in the log.

### The password for gateway backups

You set one password, once, with at least 12 characters. After that a gateway
backup needs no password; you type it to open a backup or to write one back.
From then on new backups of Home Assistant are encrypted the same way.

- Home Assistant makes a key pair. The public key, which can only encrypt, is
  stored as it is. The private key is stored locked with your password. The
  password itself is stored nowhere and is never logged. The keys are in
  `.storage/opus_greennet.backup_key`, readable by the owner only.
- **Every backup is signed.** Home Assistant also makes a key for signing and
  signs each backup with it, without the password. When you set the password, it
  confirms which signature is yours, and that confirmation is in every file. A
  backup that is not signed with it, or that was changed, does not open and so
  cannot be written back. An opened backup says that it is genuine.
- Whoever gets the folder, or a full Home Assistant backup, has encrypted
  backups and a locked key, and still has to guess the password. So choose one
  that cannot be guessed and that you use nowhere else.
- Every backup file carries what is needed to read and to check it, but not the
  key for signing. The file and the password are enough to open it and to tell
  that it is genuine, also on a fresh installation or after the gateway was deleted.
- **Without the password nothing can be opened again.** Nobody can reset it. The
  page says so when you set it and asks you to write it down first.
- **Change the password:** the backups in the folder that the old password opens
  get the new one, and new backups get a new key pair. Files you downloaded before
  keep the old password. If the change stops halfway, repeat it with the same passwords.
- **Forgot the password:** you can start over with a new one. Backups made before
  keep the old password and stay closed without it.
- **If the stored key cannot be read** (the file is damaged), the page says so and
  makes no backup until you set a new password. It does not take that for "no
  password yet". Backups made before keep the old password and still open with it.
- Backups made before this, each with a password of its own, stay readable with
  that password. The page says so when you open one.
- The key for signing is not protected by the password, because backups are
  signed without it. It is in Home Assistant's `.storage` folder and therefore in
  a full Home Assistant backup. Whoever gets that can make backups that pass as
  yours, but still cannot read one. The signature protects files that left Home
  Assistant: on a NAS, in a download, in a mail.

Methods, all from the Python library `cryptography`: HPKE (RFC 9180) with X25519,
HKDF-SHA256 and AES-256-GCM for the backup; Ed25519 for the signature; scrypt
(64 MiB) and AES-256-GCM for the lock of the private key. Any change to a file is noticed when it is opened.

Without HTTPS the password crosses the network unencrypted between browser and
Home Assistant; the page says so. Without a copy on a network storage no additional
ports or firewall rules are needed: the browser talks to Home Assistant, and Home Assistant uses its existing
connection to the gateway.
