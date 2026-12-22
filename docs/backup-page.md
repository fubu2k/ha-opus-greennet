# Backup page (prototype)

Administrators get an **OPUS Sicherung** entry in the Home Assistant sidebar. It
does what [tools/ha_backup](../tools/ha_backup/README.md) does, without a
separate program and without an access token. The page is in German only.

- **Save**: devices, entities, areas, helpers, automations, scripts, scenes,
  blueprints and dashboards around the gateway.
- **Compare**: what changed since a backup. Changes nothing.
- **Check, then restore**: a restore only runs right after a check of the same
  file with the same options. It continues when the browser is closed.
- **Save the gateway**: names, rooms, profiles, parameters, link tables and
  device keys, read only. It helps when devices have to be learned again; the
  gateway has no way to import it.

## Deleting the gateway

The page belongs to the integration, not to a gateway entry:

| Situation | Page |
|---|---|
| Gateway deleted, Home Assistant still running | available |
| Gateway deleted, Home Assistant restarted | gone: Home Assistant only loads integrations with an entry |
| Gateway added again | back at once, with all backups |

A restore needs a connected gateway anyway, so the gap only affects looking at
and downloading backups. The files stay in the configuration folder.

## Files and protection

Backups are in `<config>/opus_greennet_backups`, readable by the owner only. An
update or removal of the integration does not touch them, and a full Home
Assistant backup includes them.

- `ha-*.json` is not encrypted. It holds automations and dashboards as they
  are, including anything secret written into them.
- `gateway-*.ogwp` holds device keys and is encrypted with a password of at
  least 12 characters (scrypt, AES-256-GCM). The password is not stored. Without
  it the content is lost.

Without HTTPS the password crosses the network unencrypted between browser and
Home Assistant; the page says so. No additional ports or firewall rules are
needed: the browser talks to Home Assistant, and Home Assistant uses its existing
connection to the gateway.
