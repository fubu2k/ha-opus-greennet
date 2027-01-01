"""Files on a network storage that is set up in Home Assistant.

Only Home Assistant's Supervisor knows these storages and their credentials. It
mounts one with the usage "Share" as ``/share/<name>``, which an integration can write
to. One with the usage "Backup" is not reachable from here, and what is under
``/media`` shows up in the media browser of every user.

If a storage is not mounted, ``/share/<name>`` can still be there as an empty folder on
the disk of Home Assistant. Nothing may be written to it. So the folder is opened
first and compared with the disk ``/share`` is on. Every file is then reached through
the opened folder, never by its path again: a storage that goes away in between
leads to an error, not to a file in the wrong place.
"""

from __future__ import annotations

import errno
import hashlib
import os
import re
import stat
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path

from homeassistant.core import HomeAssistant
from homeassistant.helpers.hassio import is_hassio

from .store import FOLDER, MAX_FILE_BYTES, PART, content_of, is_encrypted_name
from .texts import tr

SHARE = Path("/share")
NAME_RE = re.compile(r"\w{1,64}", re.ASCII)
NETWORK_TYPES = ("cifs", "nfs")
# The storage works, but there is no room for this file.
FULL = (errno.ENOSPC, errno.EDQUOT, errno.EFBIG)
# The storage works, but this file cannot be read.
UNREADABLE = (errno.EACCES, errno.EPERM, errno.EIO)


class StorageError(Exception):
    """The storage cannot be used right now; the text is meant for the user.

    ``state`` is what Home Assistant told about its connection, if that was asked.
    """

    state: str | None = None


class StorageAwayError(StorageError):
    """The storage itself cannot be reached or opened."""


class StorageFileError(StorageError):
    """One file could not be copied; others still can."""


class StorageConflictError(StorageFileError):
    """One file on the storage is not what was written there."""


@dataclass(frozen=True)
class Storage:
    """A network storage as Home Assistant lists it, without its address."""

    name: str
    type: str
    usage: str
    read_only: bool
    state: str | None = None

    @property
    def usable(self) -> bool:
        """Return whether an integration can write to it."""
        return self.usage == "share" and not self.read_only

    def as_dict(self) -> dict[str, str | bool]:
        """Return what the page shows."""
        return {
            "name": self.name,
            "type": self.type,
            "usage": self.usage,
            "read_only": self.read_only,
            "usable": self.usable,
        }


def supported(hass: HomeAssistant) -> bool:
    """Return whether this installation has a Supervisor, which mounts storages."""
    return is_hassio(hass)


async def async_storages(hass: HomeAssistant) -> list[Storage]:
    """Ask the Supervisor for the network storages."""
    if not supported(hass):
        return []
    # Only importable where the Supervisor is.
    from aiohasupervisor import SupervisorError
    from homeassistant.components.hassio import get_supervisor_client

    try:
        info = await get_supervisor_client(hass).mounts.info()
    except SupervisorError as err:
        raise StorageError(
            tr("Home Assistant does not tell which network storages there are.")
        ) from err
    return [
        Storage(
            mount.name,
            str(mount.type),
            str(mount.usage),
            bool(mount.read_only),
            str(mount.state) if mount.state else None,
        )
        for mount in info.mounts
        if str(mount.type) in NETWORK_TYPES and NAME_RE.fullmatch(mount.name)
    ]


def state_text(state: str | None) -> str | None:
    """Return what the state of a storage in Home Assistant means, if that helps.

    In the past tense: the page shows it until the next attempt.
    """
    if state == "failed":
        return tr(
            "Home Assistant could not connect it. Check that the storage is switched "
            "on, and its address, user and password under Settings > System > Storage."
        )
    if state in ("inactive", "deactivating"):
        return tr(
            "Home Assistant reported it as not connected. Look at it under Settings > "
            "System > Storage."
        )
    if state in ("activating", "reloading"):
        return tr("Home Assistant was just connecting it.")
    if state == "active":
        return tr("Home Assistant itself reported it as connected.")
    return None


def reason(err: OSError) -> str:
    """Return the reason of a failure without any path."""
    return err.strerror or type(err).__name__


def _is_local(folder: int) -> bool:
    """Return whether an opened folder is on the disk of Home Assistant itself."""
    return os.fstat(folder).st_dev == SHARE.stat().st_dev


@contextmanager
def _folder(name: str, *, create: bool = False) -> Iterator[int | None]:
    """Open the backup folder on a storage; None if there is none yet."""
    if NAME_RE.fullmatch(name) is None:
        raise StorageError(tr("Unknown network storage."))
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    opened: list[int] = []
    try:
        # Opening it also makes Home Assistant connect a storage that is idle.
        root = os.open(SHARE / name, flags)
        opened.append(root)
        if _is_local(root):
            raise StorageAwayError(tr("The network storage is not connected."))
        if create:
            with suppress(FileExistsError):
                os.mkdir(FOLDER, 0o700, dir_fd=root)
        try:
            folder = os.open(FOLDER, flags, dir_fd=root)
        except FileNotFoundError:
            yield None
            return
        opened.append(folder)
        yield folder
    except OSError as err:
        kind = StorageFileError if err.errno in FULL else StorageAwayError
        raise kind(
            tr("The network storage cannot be used: {reason}", reason=reason(err))
        ) from err
    finally:
        for handle in opened:
            with suppress(OSError):
                os.close(handle)


def _read(folder: int, file: str) -> bytes | None:
    """Read one file, None if there is none; never follows a link."""
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    try:
        handle = os.open(file, flags, dir_fd=folder)
    except FileNotFoundError:
        return None
    except OSError as err:
        if err.errno in UNREADABLE:
            raise _refused(file, err) from err
        if err.errno != errno.ELOOP:
            raise
        raise _other_file(file) from err
    try:
        found = os.fstat(handle)
        regular = stat.S_ISREG(found.st_mode) and found.st_size <= MAX_FILE_BYTES
    except BaseException:
        os.close(handle)
        raise
    if not regular:
        # A folder cannot be wrapped below, and its handle would stay open.
        os.close(handle)
        raise _other_file(file)
    with os.fdopen(handle, "rb") as source:
        try:
            data = source.read(MAX_FILE_BYTES + 1)
        except OSError as err:
            if err.errno not in UNREADABLE:
                raise
            raise _refused(file, err) from err
    if len(data) > MAX_FILE_BYTES:
        raise _other_file(file)
    return data


def _other_file(file: str) -> StorageConflictError:
    return StorageConflictError(
        tr(
            "On the network storage there is another file with the name {file}. It "
            "was left alone.",
            file=file,
        )
    )


def _refused(file: str, err: OSError) -> StorageFileError:
    return StorageFileError(
        tr(
            "The network storage refuses access to {file}: {reason}",
            file=file,
            reason=reason(err),
        )
    )


def _remove(folder: int, file: str) -> None:
    try:
        os.unlink(file, dir_fd=folder)
    except FileNotFoundError:
        pass
    except (IsADirectoryError, PermissionError) as err:
        with suppress(OSError):
            found = os.stat(file, dir_fd=folder, follow_symlinks=False)
            if stat.S_ISDIR(found.st_mode):
                # A folder of that name: not ours.
                raise _other_file(file) from err
        # It may go another time.
        raise _refused(file, err) from err


def digest_of(data: bytes) -> str:
    """Return the checksum that tells whether a copy is the same."""
    return hashlib.sha256(data).hexdigest()


def content_digest(data: bytes) -> str:
    """Return the checksum that tells whether it is the same backup.

    It stays the same with another password. Else a copy would pass for a file of
    somebody else after Home Assistant itself was set back to an earlier state.
    """
    return digest_of(content_of(data))


def probe(name: str) -> None:
    """Make the folder and one empty file there, to see whether that is allowed."""
    file = f"probe{PART}"
    with _folder(name, create=True) as folder:
        if folder is None:
            raise StorageAwayError(tr("The network storage is not connected."))
        _remove(folder, file)
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
        os.close(os.open(file, flags, 0o600, dir_fd=folder))
        _remove(folder, file)


def listing(name: str) -> dict[str, int]:
    """Return the encrypted backups on the storage with their size."""
    found: dict[str, int] = {}
    with _folder(name) as folder:
        if folder is None:
            return found
        with os.scandir(folder) as entries:
            for entry in entries:
                if is_encrypted_name(entry.name) and entry.is_file(
                    follow_symlinks=False
                ):
                    # Gone since: the others still count.
                    with suppress(FileNotFoundError):
                        size = entry.stat(follow_symlinks=False).st_size
                        found[entry.name] = size
    return found


def read(name: str, file: str) -> bytes:
    """Return the content of one backup on the storage."""
    with _folder(name) as folder:
        data = None if folder is None else _read(folder, file)
    if data is None:
        raise StorageError(tr("The backup is no longer on the network storage."))
    return data


def write(name: str, file: str, data: bytes, replaces: str | None) -> str:
    """Copy one backup, read it back and return the checksum of the file there.

    Only the very file with the checksum ``replaces``, which was written from here
    before, is ever replaced. The same backup with another password stays as it is.
    If a copy was written from here it counts as copied: after Home Assistant was set
    back to an earlier state it is the newer one. Without a note of a copy nothing tells
    which password is the newer one, so the user is asked to decide. Until the copy is
    known to be right it has another name.
    """
    digest = digest_of(data)
    part = file + PART
    with _folder(name, create=True) as folder:
        if folder is None:
            raise StorageAwayError(tr("The network storage is not connected."))
        if (there := _read(folder, file)) is not None:
            if (found := digest_of(there)) == digest:
                return digest
            if found != replaces:
                if content_digest(there) != content_digest(data):
                    raise _other_file(file)
                if replaces is None:
                    raise StorageConflictError(
                        tr(
                            "{file} has another password on the network storage than "
                            "here. It was left alone. If the password here is the "
                            "right one, delete the file there: it is then copied "
                            "again.",
                            file=file,
                        )
                    )
                return found
        # Left behind by an interrupted copy of this very backup.
        _remove(folder, part)
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
        try:
            with os.fdopen(os.open(part, flags, 0o600, dir_fd=folder), "wb") as copy:
                copy.write(data)
                copy.flush()
                os.fsync(copy.fileno())
                # Else the check would only read what is still in memory here.
                with suppress(OSError):
                    os.posix_fadvise(copy.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
            if digest_of(_read(folder, part) or b"") != digest:
                raise StorageFileError(
                    tr("The copy on the network storage is damaged. It was removed.")
                )
            os.replace(part, file, src_dir_fd=folder, dst_dir_fd=folder)
        except BaseException:
            with suppress(OSError):
                _remove(folder, part)
            raise
    return digest


def remove(name: str, file: str, content: str) -> None:
    """Remove one backup, but only if it still is what was written from here."""
    with _folder(name) as folder:
        if folder is None or (data := _read(folder, file)) is None:
            return
        if content_digest(data) != content:
            raise _other_file(file)
        _remove(folder, file)
