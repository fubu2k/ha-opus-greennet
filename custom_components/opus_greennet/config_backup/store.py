"""Backup files: names, reading and writing, and encryption with a password.

The files live in ``<config>/opus_greennet_backups``. That folder belongs to no
config entry and is not replaced by an update of the integration, so backups
survive deleting the gateway, and they are part of a full Home Assistant backup.
"""

from __future__ import annotations

import json
import logging
import os
import re
import secrets
import threading
import time
from collections.abc import Callable, Iterable, Iterator
from contextlib import suppress
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from homeassistant.util import dt as dt_util

from ..coordinator import gateway_mask
from ..wire import sendable
from . import gateway_engine, ha_engine, keys, undo_home
from .gateway_engine import as_object
from .keys import MIN_PASSWORD_LENGTH, BackupKey, SealingKey, password_key
from .saved_device import MAX_LINKS, SIDES
from .settings_templates import valid_template
from .texts import LANGUAGE, tr

_LOGGER = logging.getLogger(__name__)

type BackupKind = Literal["ha", "gateway"]
type Seal = Callable[[bytes], bytes]

FOLDER = "opus_greennet_backups"
SUFFIX: dict[BackupKind, str] = {"ha": ".json", "gateway": ".ogwp"}
# A Home Assistant backup made for the key pair. Those from before a password was set
# are plain JSON and stay readable.
SEALED = "-sealed"
SEALED_SUFFIX = ".ohap"
# An uploaded file whose name does not tell when it was made ends in "-upload".
UPLOADED = "-upload"
# The list cannot look into the file, so its name tells that it is incomplete.
PARTIAL = "-partial"
# Made by the page itself, right before it wrote something. Tidying up has to keep
# such a backup for so many days, see ``keep_until``.
SAFETY = "-before"
SAFETY_DAYS = 30
# Made at night after a change, see ``automatic``. Only such a backup is ever removed
# without asking. An uploaded one loses this mark: the user has put it here.
AUTOMATIC = "-auto"
# The same goes for the firmware the gateway had.
FIRMWARE = r"-v(\d{1,4}(?:\.\d{1,4}){1,3})"
# A gateway backup is always encrypted and has no "-sealed".
ID_RE = re.compile(
    rf"(?!gateway-.*{SEALED})(ha|gateway)-\d{{8}}-\d{{6}}-[0-9a-f]{{4}}(?:{FIRMWARE})?"
    rf"(?:{SEALED})?(?:{PARTIAL})?(?:{SAFETY})?(?:{AUTOMATIC})?(?:{UPLOADED})?",
    re.ASCII,
)
NAME_RE = re.compile(
    rf"(?:ha|gateway)-(\d{{8}}-\d{{6}})-[0-9a-f]{{4}}(?![0-9a-f]|[-.\w]*{UPLOADED})",
    re.ASCII,
)
FIRMWARE_NAME_RE = re.compile(
    rf"gateway-[\d-]+-[0-9a-f]{{4}}{FIRMWARE}(?![\d.]*\d)", re.ASCII
)
PARTIAL_NAME_RE = re.compile(
    rf"gateway-[\d-]+-[0-9a-f]{{4}}(?:{FIRMWARE})?{PARTIAL}", re.ASCII
)
SAFETY_NAME_RE = re.compile(
    rf"(?:ha|gateway)-[\d-]+-[0-9a-f]{{4}}(?:{FIRMWARE})?(?:{SEALED})?(?:{PARTIAL})?"
    rf"{SAFETY}"
    rf"(?:{UPLOADED})?(?![-\w])",
    re.ASCII,
)
STAMP = "%Y%m%d-%H%M%S"
KNOWN_YEARS = range(1970, 9999)
# A backup is named when it is finished, and one by radio takes a while.
NAME_TOLERANCE = timedelta(days=1)
# When the page is open: how long a check of a file counts.
CHECK_AGAIN = timedelta(days=1)
MAX_FILE_BYTES = 64 * 1024 * 1024
# What one file may hold, far more than any installation has. Each value takes many
# times its place in the file as memory, and the whole file is read into it.
MAX_VALUES = 3_000_000
MAX_ITEMS = 50_000
MAX_GATEWAYS = 200
MAX_DEVICES = 5_000
MAX_NAME = 10_000
# An unfinished file this old belongs to no running backup or upload any more.
PART = ".part"
PART_SECONDS = 3600

# A backup made with a password of its own, as before the key pair: magic,
# salt, nonce, AES-256-GCM ciphertext with its tag. The key comes from the
# password with scrypt. New backups use the key pair, see ``keys``.
MAGIC = b"OGWB-PASSWORD-1\n"
# In front of a Home Assistant backup that is encrypted like a gateway backup. It only
# tells the two apart; what a file really holds shows when it is opened.
HA_MAGIC = b"OPUS-HA-SEALED-1\n"
SALT_BYTES = 16
NONCE_BYTES = 12
TAG_BYTES = 16
type Encryption = Literal["key", "password"]
# What can be told about a file without its password: the signature fits the content,
# a plain backup is readable, or nothing, as with a password of its own.
type Check = Literal["signed", "readable", "unknown"]


# What the engine reads without asking, per list of a Home Assistant backup.
REQUIRED_FIELDS: dict[str, dict[str, type]] = {
    "gateways": {"title": str},
    "floors": {"floor_id": str, "name": str},
    "areas": {"area_id": str, "name": str},
    "labels": {"label_id": str, "name": str},
    "devices": {"id": str, "keys": list},
    "entities": {"entity_id": str},
    "entry_helpers": {
        "domain": str,
        "title": str,
        "entity_ids": list,
        "options": dict,
    },
    "storage_helpers": {"entity_id": str, "domain": str, "item": dict},
    "configs": {"entity_id": str, "kind": str, "key": str, "config": dict},
    "blueprints": {"domain": str, "path": str},
    "dashboards": {"config": dict},
}
# Names that are shown again and again, beside the required texts.
NAMES = ("name", "name_by_user", "original_name", "prefix", "title")
REQUIRED_LISTS = ("gateways", "areas", "devices", "entities")


class BackupFileError(Exception):
    """A backup file cannot be used; the text is meant for the user."""


def too_short() -> str:
    """Return the text for a password that is too short."""
    return tr(
        "The password needs at least {min_password_length} characters.",
        min_password_length=MIN_PASSWORD_LENGTH,
    )


def encrypt(data: bytes, password: str) -> bytes:
    """Encrypt with a password of its own; the header is authenticated as well."""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise BackupFileError(too_short())
    return sealer(password)(data)


def sealer(password: str) -> Seal:
    """Return what encrypts with a password, without keeping the password.

    For what is saved later than the password was entered. The key only opens what
    was encrypted with this very sealer, not the backup the password came with.
    """
    header = MAGIC + secrets.token_bytes(SALT_BYTES)
    cipher = AESGCM(password_key(password, header[len(MAGIC) :]))

    def seal(data: bytes) -> bytes:
        nonce = secrets.token_bytes(NONCE_BYTES)
        return header + nonce + cipher.encrypt(nonce, data, header)

    return seal


def encryption(data: bytes) -> Encryption | None:
    """Return how a file is encrypted; its first bytes are enough to tell."""
    if data.startswith((keys.MAGIC, HA_MAGIC)):
        return "key"
    return "password" if data.startswith(MAGIC) else None


def seal_ha(data: bytes, sealing: SealingKey) -> bytes:
    """Encrypt a Home Assistant backup for the key pair and sign it."""
    return HA_MAGIC + keys.seal(data, sealing)


def kind_of(data: bytes) -> BackupKind | None:
    """Return the kind of a file that is encrypted completely, else nothing."""
    if data.startswith(HA_MAGIC):
        return "ha" if keys.is_sealed(data[len(HA_MAGIC) :]) else None
    return "gateway" if _is_encrypted(data) else None


def check_encrypted(kind: BackupKind, data: bytes) -> Check:
    """Refuse an encrypted file that no password can open; return what is known."""
    if kind_of(data) != kind:
        raise BackupFileError(tr("The file is damaged."))
    sealed = data.removeprefix(HA_MAGIC)
    if not keys.is_sealed(sealed):
        return "unknown"
    if not keys.is_intact(sealed):
        raise BackupFileError(
            tr("The file is damaged or was changed. It cannot be opened any more.")
        )
    return "signed"


def check_plain(kind: BackupKind, data: bytes) -> None:
    """Refuse content, not encrypted yet, that could not be used when it is opened."""
    if kind == "ha":
        parse_ha_backup(data)
    else:
        _decode_gateway_backup(data)


def content_of(data: bytes) -> bytes:
    """Return what stays the same when a backup only gets another password."""
    front = HA_MAGIC if data.startswith(HA_MAGIC) else b""
    rest = data[len(front) :]
    return front + keys.without_lock(rest) if keys.is_sealed(rest) else data


def _is_encrypted(data: bytes) -> bool:
    if keys.is_sealed(data):
        return True
    return data.startswith(MAGIC) and len(data) >= (
        len(MAGIC) + SALT_BYTES + NONCE_BYTES + TAG_BYTES
    )


def decrypt(data: bytes, password: str) -> bytes:
    """Decrypt; a wrong password and a changed file look the same."""
    header_end = len(MAGIC) + SALT_BYTES
    body = header_end + NONCE_BYTES
    if not _is_encrypted(data):
        raise BackupFileError(tr("This is not an encrypted gateway backup."))
    try:
        if keys.is_sealed(data):
            return keys.unseal(data, password)
        header, nonce = data[:header_end], data[header_end:body]
        key = password_key(password, header[len(MAGIC) :])
        return AESGCM(key).decrypt(nonce, data[body:], header)
    except (InvalidTag, keys.WrongPasswordError) as err:
        raise BackupFileError(
            tr("Wrong password, or the backup is damaged or not genuine.")
        ) from err


def _check_size(data: bytes) -> None:
    """Refuse a file with more values than any backup has, before it is decoded.

    Each value in a list or an object needs one of these signs. Those in texts count
    as well, which only makes the limit a little lower.
    """
    if sum(map(data.count, (b",", b"[", b"{"))) > MAX_VALUES:
        raise BackupFileError(tr("The backup holds more values than can be read."))


def _check_list(name: str, items: list[Any], most: int = MAX_ITEMS) -> None:
    if len(items) > most:
        raise BackupFileError(
            tr(
                "The backup holds more than {count} entries of one kind ({key}).",
                count=most,
                key=name,
            )
        )


def _check_names(items: list[dict[str, Any]], names: Iterable[str]) -> None:
    names = tuple(names)
    for item in items:
        for name in names:
            if isinstance(text := item.get(name), str) and len(text) > MAX_NAME:
                raise BackupFileError(
                    tr("The backup holds a name that is too long ({key}).", key=name)
                )


def parse_ha_backup(data: bytes, password: str | None = None) -> dict[str, Any]:
    """Decode a Home Assistant backup and check what the engine relies on.

    ``password`` is only needed, and only used, for an encrypted one.
    """
    if data.startswith(HA_MAGIC):
        if not password:
            raise BackupFileError(tr("Enter the password of the backup."))
        data = decrypt(data[len(HA_MAGIC) :], password)
    _check_size(data)
    try:
        backup = json.loads(data)
    except (ValueError, RecursionError) as err:
        raise BackupFileError(tr("The file is not valid JSON.")) from err
    if not isinstance(backup, dict) or backup.get("format") != ha_engine.FORMAT_NAME:
        raise BackupFileError(tr("The file is not an OPUS backup."))
    version = backup.get("format_version")
    if not isinstance(version, int) or version > ha_engine.FORMAT_VERSION:
        raise BackupFileError(tr("The backup comes from a newer version."))
    if backup.get("integration") != ha_engine.DEFAULT_INTEGRATION:
        raise BackupFileError(tr("The backup belongs to another integration."))
    for key, fields in REQUIRED_FIELDS.items():
        if key not in backup and key not in REQUIRED_LISTS:
            continue
        if not _is_list_of(backup.get(key), fields):
            raise BackupFileError(tr("The backup is incomplete ({key}).", key=key))
        most = MAX_GATEWAYS if key == "gateways" else MAX_ITEMS
        _check_list(key, backup[key], most)
        texts = (name for name, kind in fields.items() if kind is str)
        _check_names(backup[key], dict.fromkeys((*texts, *NAMES)))
    categories = backup.get("categories", {})
    if not isinstance(categories, dict) or not all(
        _is_list_of(items, {"category_id": str, "name": str})
        for items in categories.values()
    ):
        raise BackupFileError(tr("The backup is damaged (categories)."))
    for key in ("skipped", "warnings", "present_helpers", "unread"):
        value = backup.get(key, [])
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise BackupFileError(tr("The backup is incomplete ({key}).", key=key))
        _check_list(key, value)
    if any(c["kind"] not in ha_engine.CONFIG_KINDS for c in backup.get("configs", [])):
        raise BackupFileError(tr("The backup is damaged (configs)."))
    if not all(_valid_blueprint(b) for b in backup.get("blueprints", [])):
        raise BackupFileError(tr("The backup is damaged (blueprints)."))
    templates = backup.get(ha_engine.TEMPLATES, [])
    if not isinstance(templates, list):
        raise BackupFileError(tr("The backup is damaged (setting_templates)."))
    usable = [t for t in templates if valid_template(t)]
    if ha_engine.TEMPLATES in backup:
        backup[ha_engine.TEMPLATES] = usable
    if left_out := len(templates) - len(usable):
        # One of them must not cost the whole backup.
        backup[ha_engine.TEMPLATES_LEFT_OUT] = left_out
    else:
        backup.pop(ha_engine.TEMPLATES_LEFT_OUT, None)
    if any(
        not ha_engine.valid_storage_helper(h)
        or not isinstance(h["item"].get("id"), str)
        for h in backup.get("storage_helpers", [])
    ):
        raise BackupFileError(tr("The backup is damaged (storage_helpers)."))
    return backup


def _valid_blueprint(record: dict[str, Any]) -> bool:
    return ha_engine.valid_blueprint_path(record["domain"], record["path"]) and all(
        isinstance(record.get(key), (str, type(None)))
        for key in ("content", "source_url")
    )


def _is_list_of(value: Any, fields: dict[str, type]) -> bool:
    """Whether ``value`` is a list of objects that all have ``fields``."""
    return isinstance(value, list) and all(
        isinstance(item, dict)
        and all(isinstance(item.get(name), kind) for name, kind in fields.items())
        for item in value
    )


def parse_gateway_backup(data: bytes, password: str) -> dict[str, Any]:
    """Decrypt and decode a gateway backup."""
    return _decode_gateway_backup(decrypt(data, password))


def _link_lists(backup: dict[str, Any]) -> Iterator[Any]:
    """Yield each list of links of a gateway backup."""
    written = as_object(as_object(backup.get("undo")).get("devices"))
    for device in (
        *backup["devices"],
        *(
            as_object(as_object(read).get("linkTables"))
            for read in as_object(backup.get("radio_reads")).values()
        ),
    ):
        tables = as_object(device.get("linkTables"))
        yield from (tables.get(side) for side in SIDES)
    for device in written.values():
        for lists in as_object(as_object(device).get("links")).values():
            yield from as_object(lists).values()


def _decode_gateway_backup(plain: bytes) -> dict[str, Any]:
    _check_size(plain)
    try:
        backup = gateway_engine.decode_backup(plain)
    except (gateway_engine.GatewayError, ValueError, RecursionError) as err:
        raise BackupFileError(tr("The content is not a gateway backup.")) from err
    if not _is_list_of(backup.get("devices"), {}) or not _is_list_of(
        backup.get("errors", []), {}
    ):
        raise BackupFileError(tr("The gateway backup is damaged."))
    _check_list("devices", backup["devices"], MAX_DEVICES)
    _check_list("errors", backup.get("errors", []))
    _check_names(backup["devices"], ("friendlyId", "location"))
    if any(
        isinstance(links, list) and len(links) > MAX_LINKS
        for links in _link_lists(backup)
    ):
        raise BackupFileError(
            tr(
                "The backup holds more than {count} links for one device. No device "
                "can have that many.",
                count=MAX_LINKS,
            )
        )
    return backup


def created_time(backup: dict[str, Any]) -> datetime | None:
    """Return when a Home Assistant backup was made."""
    try:
        time = dt_util.parse_datetime(str(backup.get("created_at")))
    except ValueError:
        return None
    return time if time and time.tzinfo else None


def describe_ha(backup: dict[str, Any]) -> dict[str, Any]:
    """Say what a Home Assistant backup holds, for the list and the open page.

    One value that cannot be sent would cost the page its whole list.
    """
    mask = gateway_mask(*ha_engine.gateway_ids(backup))
    described = {
        "created_at": gateway_engine.as_text(backup.get("created_at")),
        "ha_version": gateway_engine.as_text(backup.get("ha_version")),
        "gateways": [mask(str(g.get("title"))) for g in backup["gateways"]],
        "skipped": [str(part) for part in backup.get("skipped") or []],
        "counts": {
            "devices": len(backup["devices"]),
            "entities": len(backup["entities"]),
            "helpers": len(backup.get("entry_helpers") or [])
            + len(backup.get("storage_helpers") or []),
            "configs": len(backup.get("configs") or []),
            "dashboards": len(backup.get("dashboards") or []),
        },
    }
    return sendable(described)


def firmware_mark(firmware: str | None) -> str:
    """Return the part of a file name that tells the firmware."""
    return f"-v{firmware}" if firmware else ""


def _relocked(key: BackupKey, current: str, new: str) -> BackupKey | None:
    """Return the key with the new password, or nothing if it has another one.

    A key that the new password opens already is returned as it is: a change
    that was interrupted can simply be repeated.
    """
    try:
        return keys.relock(key, current, new)
    except keys.WrongPasswordError:
        pass
    try:
        keys.check_key(key, new)
    except keys.WrongPasswordError:
        return None
    return key


def _write_whole(target: Path, data: bytes) -> None:
    """Write a file completely or not at all; owner access only.

    It is read back before it gets its name, so a disk that damages it never costs
    the backup that was there before.
    """
    part = target.with_suffix(PART)
    fd = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
            if hasattr(os, "posix_fadvise"):
                # Else the check would only read what is still in memory.
                with suppress(OSError):
                    os.posix_fadvise(handle.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
        if part.read_bytes() != data:
            raise BackupFileError(
                tr(
                    "The backup was damaged while it was written, so it was not kept. "
                    "Please check the disk of Home Assistant."
                )
            )
        part.replace(target)
    except BaseException:
        part.unlink(missing_ok=True)
        raise


def is_encrypted_name(name: str) -> bool:
    """Return whether this is the file name of an encrypted backup."""
    stem, dot, suffix = name.rpartition(".")
    match = ID_RE.fullmatch(stem)
    if match is None:
        return False
    if match[1] == "ha":
        return SEALED in stem and dot + suffix == SEALED_SUFFIX
    return dot + suffix == SUFFIX["gateway"]


def made_at(backup_id: str) -> datetime:
    """Return the local time in a backup ID."""
    return datetime.strptime("-".join(backup_id.split("-")[1:3]), STAMP)


def is_ahead(made: datetime, now: datetime) -> bool:
    """Return whether a backup was made while the clock here was wrong.

    A day is left for another time zone.
    """
    return made - now > timedelta(days=1)


def other_time(backup_id: str, created: datetime | None) -> str | None:
    """Return when a backup was really made if its name tells something else.

    The signature covers the content, not the name: outside of Home Assistant an old
    backup can be given the name of a newer one. An uploaded one is named after its
    upload, which is no reason to keep its real time back.
    """
    if created is None or created.year not in KNOWN_YEARS:
        return None
    # Without a time zone, as in the name: that one may have changed since.
    try:
        named = made_at(backup_id)
    except ValueError:
        # No such day: then the name tells nothing.
        return created.isoformat()
    if abs(dt_util.as_local(created).replace(tzinfo=None) - named) <= NAME_TOLERANCE:
        return None
    return created.isoformat()


def keep_until(backup_id: str) -> datetime | None:
    """Return until when (local time) only the user may delete a backup.

    None if it was not made right before writing: then there is no such time.
    """
    if SAFETY not in backup_id:
        return None
    return made_at(backup_id) + timedelta(days=SAFETY_DAYS)


class BackupStore:
    """Synchronous access to the backup folder; call it in the executor."""

    def __init__(self, folder: Path) -> None:
        """Use ``folder``; it is created with the first backup."""
        self.folder = folder
        self._described: dict[tuple[str, int, int, str], dict[str, Any]] = {}
        # Held while the files are read for the list.
        self._describing = threading.Lock()

    def path(self, backup_id: str) -> Path:
        """Return the file of a backup ID; anything else than an ID is refused."""
        if (match := ID_RE.fullmatch(backup_id)) is None:
            raise BackupFileError(tr("Unknown backup."))
        kind: BackupKind = "ha" if match[1] == "ha" else "gateway"
        suffix = SEALED_SUFFIX if SEALED in backup_id else SUFFIX[kind]
        return self.folder / f"{backup_id}{suffix}"

    def exists(self, backup_id: str) -> bool:
        """Return whether a backup is still there."""
        return self.path(backup_id).is_file()

    def is_intact(self, backup_id: str) -> bool:
        """Return whether an encrypted backup is there and not damaged."""
        try:
            data = self.read(backup_id)
            check_encrypted("ha" if backup_id.startswith("ha-") else "gateway", data)
        except BackupFileError, OSError:
            # The page must not go on saying that it is fine.
            self._described = {
                key: b for key, b in self._described.items() if key[0] != backup_id
            }
            return False
        return True

    def read(self, backup_id: str) -> bytes:
        """Return the content of one backup."""
        path = self.path(backup_id)
        try:
            if path.is_symlink() or path.stat().st_size > MAX_FILE_BYTES:
                raise BackupFileError(tr("The backup cannot be read."))
            return path.read_bytes()
        except FileNotFoundError as err:
            raise BackupFileError(tr("The backup no longer exists.")) from err

    def write(
        self,
        kind: BackupKind,
        data: bytes,
        made: datetime | None = None,
        mark: str = "",
    ) -> str:
        """Store a new backup completely or not at all; owner access only."""
        if len(data) > MAX_FILE_BYTES:
            # It could not be opened again.
            raise BackupFileError(tr("The backup is too large to be stored."))
        self.folder.mkdir(mode=0o700, exist_ok=True)
        self._remove_unfinished()
        stamp = (made or dt_util.now()).strftime(STAMP)
        if encryption(data) is not None:
            check_encrypted(kind, data)
        if data.startswith(HA_MAGIC):
            mark = SEALED + mark
        while True:
            backup_id = f"{kind}-{stamp}-{secrets.token_hex(2)}{mark}"
            target = self.path(backup_id)
            if not target.exists():
                break
        _write_whole(target, data)
        return backup_id

    def replace(self, backup_id: str, data: bytes) -> None:
        """Give an existing backup another content, completely or not at all."""
        target = self.path(backup_id)
        if not target.exists():
            raise BackupFileError(tr("The backup no longer exists."))
        if (SEALED in backup_id) != data.startswith(HA_MAGIC):
            # Never plain text under a name that promises encryption.
            raise ValueError("another kind of file")
        # Left behind by a power cut. Nothing else writes this backup: it is there
        # already, and only one job runs at a time.
        target.with_suffix(PART).unlink(missing_ok=True)
        _write_whole(target, data)

    def relock_all(self, current: str, new: str) -> tuple[int, int]:
        """Give the backups that ``current`` opens the password ``new``.

        Only the locked private key in each file is replaced, the backup itself
        stays as it is. Returns how many files now have the new password and
        how many keep another one, which this password did not open or which could
        not be read. Backups
        with a password of their own, from before the key pair, are not counted.
        """
        if not self.folder.is_dir():
            return 0, 0
        self._remove_unfinished()
        # One slow password check per key, not per file.
        relocked: dict[BackupKey, BackupKey | None] = {}
        changed = kept = 0
        for path in sorted(self.folder.iterdir()):
            if (
                path.suffix not in (SUFFIX["gateway"], SEALED_SUFFIX)
                or not ID_RE.fullmatch(path.stem)
                or path.is_symlink()
            ):
                continue
            try:
                if path.stat().st_size > MAX_FILE_BYTES:
                    continue
                data = path.read_bytes()
            except FileNotFoundError:
                # Deleted just now: the others still get the password.
                continue
            except OSError as err:
                # It is still there and keeps the old password.
                _LOGGER.warning(
                    "%s cannot be read and keeps its password: %s",
                    path.name,
                    type(err).__name__,
                )
                kept += 1
                continue
            front = HA_MAGIC if data.startswith(HA_MAGIC) else b""
            data = data[len(front) :]
            if not keys.is_sealed(data):
                continue
            key = keys.key_of(data)
            if key not in relocked:
                relocked[key] = _relocked(key, current, new)
            if (fresh := relocked[key]) is None:
                kept += 1
            elif fresh != key:
                # Left over from a power cut: nothing else writes this file.
                path.with_suffix(PART).unlink(missing_ok=True)
                _write_whole(path, front + keys.with_key(data, fresh))
                changed += 1
            else:
                changed += 1
        return changed, kept

    def _remove_unfinished(self) -> None:
        """Remove what a power cut in the middle of writing has left behind."""
        for path in self.folder.glob(f"*{PART}"):
            if ID_RE.fullmatch(path.stem) and not path.is_symlink():
                with suppress(OSError):
                    if time.time() - path.stat().st_mtime > PART_SECONDS:
                        path.unlink()

    def import_file(self, data: bytes, name: str = "") -> str:
        """Store an uploaded backup after checking what it is.

        It keeps the time it was made: a Home Assistant backup holds it, the
        name of a gateway backup tells it. Without one it is marked as uploaded,
        so that an old backup does not pass for a new one.
        """
        encrypted = kind_of(data)
        if encrypted is None and encryption(data) is not None:
            raise BackupFileError(
                tr("The file is damaged.")
                if data.startswith(HA_MAGIC)
                else tr("This is not an encrypted gateway backup.")
            )
        kind = encrypted or "ha"
        found = FIRMWARE_NAME_RE.search(name) if kind == "gateway" else None
        mark = firmware_mark(found[1] if found else None)
        mark += PARTIAL if PARTIAL_NAME_RE.search(name) else ""
        if encrypted and SAFETY_NAME_RE.search(name):
            mark += SAFETY
        made: datetime | None = None
        if encrypted is None:
            backup = parse_ha_backup(data)
            mark += SAFETY if undo_home.KEY in backup else ""
            created_at = str(backup.get("created_at"))
            with suppress(ValueError):
                made = dt_util.parse_datetime(created_at)
        elif (match := NAME_RE.search(name)) is not None:
            with suppress(ValueError):
                made = datetime.strptime(match[1], STAMP)
        # The first and the last years cannot be converted to another time zone.
        if made is not None and made.year in KNOWN_YEARS:
            made = dt_util.as_local(made)
        else:
            made = None
        # One from before writing is always marked: an undo does more than a
        # restore, so the page says that this one did not come from here.
        if made is None or made > dt_util.now() or SAFETY in mark:
            return self.write(kind, data, mark=mark + UPLOADED)
        return self.write(kind, data, made, mark=mark)

    def adopt(self, backup_id: str, data: bytes) -> None:
        """Store a copy that comes back under the name it had here."""
        target = self.path(backup_id)
        check_encrypted("ha" if backup_id.startswith("ha-") else "gateway", data)
        self.folder.mkdir(mode=0o700, exist_ok=True)
        if target.exists():
            raise BackupFileError(tr("The backup is already here."))
        target.with_suffix(PART).unlink(missing_ok=True)
        _write_whole(target, data)

    def encrypted_files(self) -> dict[str, tuple[int, int]]:
        """Return time and size of every backup whose name says it is encrypted."""
        found = {}
        if self.folder.is_dir():
            for path in self.folder.iterdir():
                if not is_encrypted_name(path.name) or path.is_symlink():
                    continue
                with suppress(OSError):
                    stat = path.stat()
                    found[path.stem] = (stat.st_mtime_ns, stat.st_size)
        return found

    def delete(self, backup_id: str) -> None:
        """Delete one backup."""
        try:
            self.path(backup_id).unlink()
        except FileNotFoundError as err:
            raise BackupFileError(tr("The backup no longer exists.")) from err

    def describe_all(self) -> list[dict[str, Any]]:
        """Describe all backups, newest first.

        The page and the sensors ask at the same time. One after the other, only the
        first of them has to read and decode each file.
        """
        with self._describing:
            return self._describe_all()

    def _describe_all(self) -> list[dict[str, Any]]:
        if not self.folder.is_dir():
            return []
        found: dict[tuple[str, int, int, str], dict[str, Any]] = {}
        outdated = (dt_util.utcnow() - CHECK_AGAIN).isoformat(timespec="seconds")
        for path in self.folder.iterdir():
            if (match := ID_RE.fullmatch(path.stem)) is None or path.is_symlink():
                continue
            if path != self.path(path.stem):
                continue
            # An impossible date, or deleted just now: the others still count.
            with suppress(ValueError, OverflowError, OSError):
                stat = path.stat()
                key = (path.stem, stat.st_mtime_ns, stat.st_size, LANGUAGE.get())
                known = self._described.get(key)
                if known is None or known["check"]["at"] < outdated:
                    # A disk can damage a file without changing its time or size.
                    known = self._describe(path.stem, match[1], stat.st_size)
                found[key] = known
        # A failure can pass, e.g. of the disk, so it is looked at again.
        self._described = {k: b for k, b in found.items() if "error" not in b}
        return sorted(found.values(), key=lambda b: b["id"].split("-", 1)[1])[::-1]

    def _describe(self, backup_id: str, kind: str, size: int) -> dict[str, Any]:
        created = made_at(backup_id)
        kept = keep_until(backup_id)
        info: dict[str, Any] = {
            "id": backup_id,
            "kind": kind,
            "size": size,
            "stored_at": created.isoformat(),
            "uploaded": backup_id.endswith(UPLOADED),
            "partial": PARTIAL in backup_id,
            "automatic": AUTOMATIC in backup_id,
            # Made right before writing, and until when it is kept in any case.
            "safety": kept is not None,
            "keep_until": kept.isoformat() if kept else None,
        }
        checked = {"at": dt_util.utcnow().isoformat(timespec="seconds")}
        try:
            data = self.read(backup_id)
            if kind == "ha" and SEALED not in backup_id:
                backup = parse_ha_backup(data)
                return {
                    **info,
                    "encryption": None,
                    "check": {**checked, "result": "readable"},
                    **describe_ha(backup),
                }
            result = check_encrypted("ha" if kind == "ha" else "gateway", data)
        except (BackupFileError, OSError) as err:
            if not self.exists(backup_id):
                raise FileNotFoundError(backup_id) from err
            known = isinstance(err, BackupFileError)
            text = str(err) if known else tr("The backup cannot be read.")
            return {**info, "error": text}
        version = FIRMWARE_NAME_RE.match(backup_id)
        return {
            **info,
            "firmware": version[1] if version else None,
            # Tells which password opens it: the one set once, or its own.
            "encryption": encryption(data),
            "check": {**checked, "result": result},
        }
