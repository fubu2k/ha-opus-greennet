# Backup page

Administrators get an **Opus GreenNet Bridge** entry in the Home Assistant sidebar. It
saves and restores what Home Assistant and the gateway keep about your devices,
without a separate program and without an access token.

The page follows the language in the user's Home Assistant profile: German for
German users, English for everyone else. That includes messages, warnings and the
log. Notes saved inside a backup stay in the language they were written in.

The entry is there as long as a gateway is set up, whether or not **write access
to device settings** is enabled. The page and its commands always need an
administrator.

- **Save**: gateway entry, devices, entities, floors, areas and labels, and
  optionally helpers, automations/scripts/scenes (with blueprints) and
  dashboards. Each optional part can be left out. The page shows what a backup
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
- **Check, then restore**: a restore only runs within 15 minutes after its own
  check: same administrator, same file, same options. The check is repeated right
  before, and if it shows anything else, nothing is written. A restore continues when the browser is closed.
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
- **Undo**: the page saves the present state before every restore and before writing
  to the gateway, see [Undo](#undo).

The start page shows the state, one card per kind of backup and the list of
backups. Each backup opens as its own page (`/opus-backup/<id>`) that leads
through the steps. The help button explains the rest in a few sentences.

## What changed between two backups

**What changed** above the list of backups compares two of them, once there are two of
the same kind. It only reads the two files. The older one always counts as the state
before, in whichever order you pick them. Gateway backups need their password, or both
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

## Restoring the Home Assistant backup

**Check** counts what would change and lists what the automations,
scripts, scenes and dashboards to be written will run, including embedded web
pages. Read that list before you restore a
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
again at the end: its entities are unavailable for a moment.
With it, these are set back as well: all settings of entities, devices and the
gateway, helpers with their titles and options, blueprints, dashboards, floors,
areas with their sensors, labels, categories and whether an automation is on or
off. Options of an entity that were set after the backup are removed.
Write access to device settings is never switched on or off by a restore.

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
and those whose YAML cannot be checked. One that is there but that Home Assistant
cannot read is replaced only with **Overwrite what exists**.

Restoring one entity name was tested in a real installation. Everything else was
restored in test installations with the simulated gateway only. The largest one had 40
devices, 60 automations and 29 helpers, also with Home Assistant killed at several
steps and the restore repeated. Neither has been tested with a real gateway.

An uploaded backup keeps the date in its file name (`opus-gateway-<date>-…`). If you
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
- Settings and links are read by radio, each on its own. One that cannot be read stays
  **open**: nothing of it is written, the name and the other one are. The page
  remembers what is open for each backup, also after a restart. Once the device
  answers again, open the backup and press **Check what is open**. Only the device ID,
  the gateway entry and the open parts are kept in Home Assistant, no saved values.
  A check alone is enough to note a part as open. If the gateway itself fails or
  refuses access, that is an error and nothing is written to the device.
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
- Another profile under the same device ID stops the device. For a new device in
  place of a broken one, see [Replacing an actuator](#replacing-an-actuator).

On real hardware (firmware 1.21.30), the name and one setting (LED colour) were
written back to one switch, also with the connection cut in the middle and
finished afterwards. Room, other settings and links stayed as they were. A wall
switch entry was added to the link table of another switch in the same way, also
with the connection cut before and after the write. The entries for the two
gateways stayed. Other kinds of links and devices were not tried.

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
values set for it in the options, such as blind travel times. The entries made for the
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
later and only the rest is written. If nothing can be written to the new actuator, the
others and Home Assistant are left alone.

On real hardware (firmware 1.21.30) this was tried with two working switches: the LED
colour and all 36 entities went to the replacement, and an undo brought both back as
they were. The gateway refused the name, because the old switch still had it; the
check now says so before. Replacing a device that is really gone, links and other
types were tested with the simulated gateway only.

After an undo the replacement is a new device in Home Assistant, with its former
entity IDs, names, area and labels. A device automation made for it has to be chosen
again.

## Emergency sheet

Open a gateway backup and press **Show** at **Emergency sheet**, then **Print or save
as PDF**. It is laid out for A4 in black and white and holds:

- date of the backup, firmware of the gateway and the last four characters of its ID
- what to do after a total failure, in order, and two lines to note where the backup
  file and its password are kept
- the rooms with the number of their actuators
- every actuator by room with a box to tick off, name, type, device ID, settings and
  links; what was not read by radio is marked
- buttons, sensors and other devices with name, room, type, device ID and settings,
  because they have to be learned in again as well

Rooms are those of the gateway; where it has none, the area in Home Assistant is
used. Device keys and passwords are never on it. Of settings and link details only
known ones are printed, others are counted. A linked device that nothing here knows
can be another gateway, whose ID is a password: unless its link has the profile of a
button or sensor, only the last four characters are printed. The same goes for an
unknown device that actuators report to, even where it is linked like a button.
Heating calendars are not on it.

**Device list (CSV)** next to it downloads all devices as a table: name, room, type,
device ID, last message and signal strength at the time of the backup, settings and
links. The same rules apply to what is left out. The file is made for Excel: a German
page writes semicolons, an English one commas. Device IDs, and names that Excel would take
for a number or a date, are written as `="05…"`; another program may show that as it is. A name that begins
like a formula gets an apostrophe in front.

Both files are named after the day of the backup and the gateway as it is called in
Home Assistant, for example `2026-12-24_Opus-GreenNet-C3D4_Emergency-sheet.pdf` and
`2026-12-24_Opus-GreenNet-C3D4_Device-list.csv`. Other characters than letters, digits
and `_` become `-`, and of a gateway ID in the title only the last four characters stay.
The browser suggests the name of the PDF when it is saved.

Home Assistant builds the sheet and the list for the open page and stores nothing. PDF and
CSV are not encrypted: they hold names, rooms and device IDs of your home. Printing needs a
browser; it was tried in Chromium. The Home Assistant app may not offer it.

## Undo

Before the page writes to the gateway or restores Home Assistant, it saves the state
that is about to be overwritten. If that fails, nothing is written. The result then
offers **Undo**, and so does the list of backups. It opens that backup, checks first and
shows what would change. Right after writing to the gateway the open page still has the
password and uses it once more; later it asks for it. An undo is saved beforehand as well,
so it can be undone too.

In the list these backups are tagged **before writing**, and their file name holds
`-before`. They do not count as the last backup. The page does not delete backups on
its own today. Anything that tidies up later has to keep these for at least 30 days.
You can delete them yourself at any time, but then there is no undo.
One that is uploaded stays an undo backup only if its file name still holds `-before`,
and the page then warns that it was uploaded: an undo removes links and overwrites what
exists, which a restore never does. Renamed, it is a normal backup of those devices.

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
- a setting that is different now although the page did not write it
- a setting the device no longer accepts

After [replacing an actuator](#replacing-an-actuator), an undo also changes the links of
the other actuators back and gives the old one its entities in Home Assistant back. The
replacement gets new ones, with the names, area and labels it had before.

Links are removed by sending the list without them, which firmware 1.21.30 accepts.
The page reads the list back afterwards. If the gateway keeps the link, that is
reported as not accepted.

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

- A damaged Home Assistant backup is refused on upload. One already in the folder
  is listed with its error, the other backups stay usable. Of a gateway backup only
  the format is checked: whether it is intact shows when it is opened with the
  password.
- A saved helper is created only if Home Assistant lists its integration as a
  helper. The check already names any other integration, or one that is not
  installed. Its entry is left out, the rest is restored.
- Power or network loss during a write or restore: check again and run it once
  more. What already arrived is left alone, the rest is completed.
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

- `ha-*.json` is not encrypted. It holds automations and dashboards as they
  are, including anything secret written into them. It also holds the gateway ID,
  which is the factory password of the gateway: keep the file as safe as a password.
  The state saved before a restore is such a file too. If the restore is interrupted,
  it holds all automations, helpers and dashboards, not only those of OPUS devices.
- `gateway-*.ogwp` holds device keys and is encrypted, see below.

### The password for gateway backups

You set one password, once, with at least 12 characters. After that a gateway
backup needs no password; you type it to open a backup or to write one back.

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
Home Assistant; the page says so. No additional ports or firewall rules are
needed: the browser talks to Home Assistant, and Home Assistant uses its existing
connection to the gateway.
