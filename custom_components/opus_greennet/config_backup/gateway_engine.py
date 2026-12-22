#!/usr/bin/env python3
"""Read-only backup of an OPUS greenNet gateway (EnOcean over IP REST API).

Deleting a device on the gateway removes its name, room, EEP selection, keys,
cached settings and link tables there. A Home Assistant backup does not hold
any of that. This module reads what the gateway's REST API offers and keeps it
in one file:

* ``GET /system/info`` and ``GET /devices`` (one request each, no radio): every
  device with name, room, EEPs, keys, cached configuration and link tables
* ``GET /devices/states``: the last known function states
* with ``--radio`` additionally per actuator, one request at a time and never
  repeated: ``configuration``, ``linkTables`` and ``repeaterState`` (ReCom over
  the radio, several seconds each), and ``calendar`` of heating zones

Nothing is ever written to the gateway: the client only sends ``GET`` (plus
login and logout on WebUI 2026 gateways).

The file holds device keys. On Windows it is encrypted with DPAPI for the
current user, elsewhere it is refused unless ``--unencrypted`` is given (the
file is then created readable by the owner only). ``show`` prints a summary
with all keys masked.

Connection settings come from the environment: ``GW_URL`` (for example
``http://192.0.2.10:8080`` or ``https://192.0.2.10``), optional ``GW_USER`` and
``GW_PASSWORD``, and for HTTPS ``GW_FINGERPRINT`` (SHA-256 of the gateway's
self-signed certificate) or ``GW_CA_FILE``. A missing password is asked for
without echo.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import getpass
import json
import os
import re
import ssl
import sys
from collections import Counter
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

try:
    import aiohttp
except ImportError:  # pragma: no cover - only hit outside a prepared venv
    sys.stderr.write(
        "Das Paket 'aiohttp' fehlt. Installieren mit: python -m pip install aiohttp\n"
    )
    raise SystemExit(2) from None

FORMAT_NAME = "opus-gateway-backup"
FORMAT_VERSION = 1
FILE_MAGIC = b"OGWB-DPAPI-1\n"
PLAIN_MAGIC = b"{"
DPAPI_ENTROPY = b"opus-gateway-backup"

WEBUI_CORE_PREFIX = "/api/core"
LOGIN_PATH = "/auth/login"
LOGOUT_PATH = "/auth/logout"

REQUEST_TIMEOUT = 15.0
RADIO_TIMEOUT = 45.0
MAX_RESPONSE_BYTES = 16 * 1024 * 1024

DEVICE_ID_RE = re.compile(r"^[0-9A-Fa-f]{8}$")
FINGERPRINT_RE = re.compile(r"^[0-9A-Fa-f]{64}$")
# Fields that carry keys, PINs or setup codes. They stay in the encrypted file
# and are masked in everything this module prints.
SECRET_KEYS = frozenset(
    {
        "remanCode",
        "iotLabel",
        "securityCode",
        "psk",
        "nfcPin",
        "productKey",
        "homeKitSetupCode",
        "setupCode",
        "password",
        "token",
    }
)
SECRET_MARK = "***"
RADIO_PARTS = ("configuration", "linkTables", "repeaterState")


class GatewayError(Exception):
    """Raised when the gateway cannot be read."""


# --------------------------------------------------------------------------
# Connection
# --------------------------------------------------------------------------


def _pinned(fingerprint: str) -> aiohttp.Fingerprint:
    """Return the aiohttp pin for a SHA-256 fingerprint in hexadecimal text."""
    cleaned = fingerprint.replace(":", "").strip()
    if not FINGERPRINT_RE.fullmatch(cleaned):
        raise GatewayError(
            "GW_FINGERPRINT muss ein SHA-256-Wert (64 Hex-Zeichen) sein."
        )
    return aiohttp.Fingerprint(bytes.fromhex(cleaned))


def tls_option(
    url: str, fingerprint: str | None, ca_file: str | None
) -> aiohttp.Fingerprint | ssl.SSLContext | bool:
    """Choose certificate checking for ``url``; checking is never switched off.

    HTTP needs none. HTTPS uses the pinned fingerprint of the gateway's
    self-signed certificate, or a CA file, or the system trust store.
    """
    if not url.startswith("https://"):
        return True
    if fingerprint:
        return _pinned(fingerprint)
    context = ssl.create_default_context()
    if ca_file:
        context.load_verify_locations(cafile=ca_file)
    return context


def check_url(url: str) -> str:
    """Accept only http(s) URLs without path, query or embedded credentials."""
    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise GatewayError("GW_URL muss mit http:// oder https:// beginnen.")
    if parts.username or parts.password:
        raise GatewayError(
            "Zugangsdaten gehören nicht in GW_URL (GW_USER/GW_PASSWORD)."
        )
    if parts.path not in ("", "/") or parts.query or parts.fragment:
        raise GatewayError("GW_URL ohne Pfad angeben, z. B. http://192.0.2.10:8080")
    return f"{parts.scheme}://{parts.netloc}"


class GatewayClient:
    """Minimal read-only client: GET requests, login and logout only."""

    def __init__(
        self,
        url: str,
        username: str | None,
        password: str | None,
        tls: aiohttp.Fingerprint | ssl.SSLContext | bool,
    ) -> None:
        """Store settings; WebUI 2026 (https) uses /api/core and a token."""
        self._base = check_url(url)
        self._https = self._base.startswith("https://")
        self._core = self._base + (WEBUI_CORE_PREFIX if self._https else "")
        self._username = username or ""
        self._password = password or ""
        self._tls = tls
        self._token: str | None = None
        self._session: aiohttp.ClientSession | None = None

    async def __aenter__(self) -> GatewayClient:
        """Open the session; log in on HTTPS gateways."""
        self._session = aiohttp.ClientSession()
        if self._https:
            try:
                await self._login()
            except BaseException:
                await self._session.close()
                raise
        return self

    async def __aexit__(self, *exc: object) -> None:
        """Log out (best effort) and close the session."""
        try:
            if self._token is not None:
                await self._logout()
        finally:
            if self._session is not None:
                await self._session.close()

    def _headers(self) -> dict[str, str]:
        if self._https:
            return {"Authorization": f"Bearer {self._token}"} if self._token else {}
        if self._username or self._password:
            raw = f"{self._username}:{self._password}".encode()
            return {"Authorization": "Basic " + base64.b64encode(raw).decode()}
        return {}

    async def _login(self) -> None:
        assert self._session is not None
        try:
            async with self._session.post(
                self._base + LOGIN_PATH,
                json={"username": self._username, "password": self._password},
                ssl=self._tls,
                timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
            ) as resp:
                status = resp.status
                body = await _read_json(resp)
        except aiohttp.ServerFingerprintMismatch as err:
            raise GatewayError(
                "Das Zertifikat des Gateways hat sich geändert."
            ) from err
        except (aiohttp.ClientError, TimeoutError) as err:
            raise GatewayError(f"Anmeldung am Gateway fehlgeschlagen: {err}") from err
        if status in (401, 403):
            raise GatewayError("Anmeldung am Gateway abgelehnt (Benutzer/Passwort).")
        if status == 429:
            raise GatewayError("Das Gateway lässt gerade keine Anmeldung zu (429).")
        token = body.get("token") if isinstance(body, dict) else None
        if not 200 <= status < 300 or not isinstance(token, str) or not token:
            raise GatewayError(f"Anmeldung am Gateway ohne Token (HTTP {status}).")
        self._token = token

    async def _logout(self) -> None:
        assert self._session is not None
        token, self._token = self._token, None
        try:
            async with self._session.post(
                self._base + LOGOUT_PATH,
                headers={"Authorization": f"Bearer {token}"},
                ssl=self._tls,
                timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
            ):
                pass
        except (aiohttp.ClientError, TimeoutError):
            pass

    async def get(
        self, path: str, *, timeout: float = REQUEST_TIMEOUT, query: str = ""
    ) -> Any:
        """Send one GET, never repeated; return the decoded document."""
        assert self._session is not None
        url = self._core + path + (f"?{query}" if query else "")
        try:
            async with self._session.get(
                url,
                headers=self._headers(),
                ssl=self._tls,
                timeout=aiohttp.ClientTimeout(total=timeout),
            ) as resp:
                status = resp.status
                body = await _read_json(resp)
        except aiohttp.ServerFingerprintMismatch as err:
            raise GatewayError(
                "Das Zertifikat des Gateways hat sich geändert."
            ) from err
        except TimeoutError as err:
            raise GatewayError(f"{path}: keine Antwort in {timeout:g} s") from err
        except aiohttp.ClientError as err:
            raise GatewayError(f"{path}: {err}") from err
        if status in (401, 403):
            raise GatewayError(f"{path}: Zugriff abgelehnt (HTTP {status}).")
        doc_status = _header_status(body)
        if not 200 <= status < 300 or doc_status not in (None, 200, 201, 202):
            raise GatewayError(f"{path}: {_error_text(body, status)}")
        return body


async def _read_json(resp: aiohttp.ClientResponse) -> Any:
    """Read a bounded body and decode JSON; anything else is returned as None."""
    data = await resp.content.read(MAX_RESPONSE_BYTES + 1)
    if len(data) > MAX_RESPONSE_BYTES:
        raise GatewayError("Antwort des Gateways ist zu groß.")
    if not data.strip():
        return None
    try:
        return json.loads(data.decode("utf-8", errors="replace"))
    except json.JSONDecodeError:
        return None


def _header_status(body: Any) -> int | None:
    header = body.get("header") if isinstance(body, dict) else None
    value = header.get("httpStatus") if isinstance(header, dict) else None
    return value if isinstance(value, int) else None


def _error_text(body: Any, status: int) -> str:
    header = body.get("header") if isinstance(body, dict) else None
    if isinstance(header, dict):
        code = header.get("code")
        message = str(header.get("message") or "")[:200]
        return f"HTTP {status}, Code {code}: {message}".strip()
    return f"HTTP {status}"


# --------------------------------------------------------------------------
# Reading
# --------------------------------------------------------------------------


def device_id(device: Any) -> str | None:
    """Return a valid 8-digit hex device ID, or None."""
    value = device.get("deviceId") if isinstance(device, dict) else None
    return (
        value.upper()
        if isinstance(value, str) and DEVICE_ID_RE.fullmatch(value)
        else None
    )


def device_list(document: Any) -> list[dict[str, Any]]:
    """Return the device objects of a /devices answer with a valid ID."""
    devices = document.get("devices") if isinstance(document, dict) else None
    if not isinstance(devices, list):
        raise GatewayError("/devices: keine Geräteliste in der Antwort.")
    return [d for d in devices if device_id(d)]


def is_actuator(device: dict[str, Any]) -> bool:
    """Actuators carry a non-empty linkTables block; sensors list an empty one."""
    tables = device.get("linkTables")
    return isinstance(tables, dict) and bool(tables)


def strip_envelope(document: Any) -> Any:
    """Drop the response header; it carries only status and a timestamp."""
    if isinstance(document, dict):
        return {k: v for k, v in document.items() if k != "header"}
    return document


Progress = Callable[[str], None]


async def read_gateway(
    client: GatewayClient,
    *,
    radio: bool,
    progress: Progress = print,
    pause: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> dict[str, Any]:
    """Read everything the gateway offers; radio reads only with ``radio``."""
    errors: list[dict[str, str]] = []
    info = await client.get("/system/info")
    progress("Systeminformationen gelesen.")
    devices_doc = await client.get("/devices")
    devices = device_list(devices_doc)
    progress(f"Geräteliste gelesen: {len(devices)} Geräte.")
    try:
        states: Any = strip_envelope(await client.get("/devices/states"))
    except GatewayError as err:
        states = None
        errors.append({"path": "/devices/states", "error": str(err)})

    radio_data: dict[str, dict[str, Any]] = {}
    calendars: dict[str, Any] = {}
    if radio:
        actuators = [d for d in devices if is_actuator(d)]
        progress(
            f"Funkabfrage bei {len(actuators)} Aktoren, eine nach der anderen. "
            "Das dauert einige Minuten."
        )
        for number, device in enumerate(actuators, start=1):
            did = device_id(device)
            assert did is not None
            # Ask with the ID exactly as the gateway writes it.
            raw_id = quote(str(device["deviceId"]))
            name = str(device.get("friendlyId") or did)
            entry: dict[str, Any] = {}
            for part in RADIO_PARTS:
                if part == "repeaterState" and "repeaterState" not in device:
                    continue
                path = f"/devices/{raw_id}/{part}"
                try:
                    entry[part] = strip_envelope(
                        await client.get(path, timeout=RADIO_TIMEOUT)
                    )
                except GatewayError as err:
                    errors.append({"path": path, "error": str(err)})
                await pause(0.2)
            radio_data[did] = entry
            progress(
                f"  [{number}/{len(actuators)}] {name}: {len(entry)} Teile gelesen"
            )
        try:
            heating = device_list(
                await client.get("/devices", query="category=Heating")
            )
        except GatewayError as err:
            heating = []
            errors.append({"path": "/devices?category=Heating", "error": str(err)})
        for device in heating:
            did = device_id(device)
            assert did is not None
            path = f"/devices/{quote(str(device['deviceId']))}/calendar"
            try:
                calendars[did] = strip_envelope(
                    await client.get(path, timeout=RADIO_TIMEOUT)
                )
            except GatewayError as err:
                errors.append({"path": path, "error": str(err)})
        if heating:
            progress(f"Kalender von {len(calendars)} Heizzonen gelesen.")

    return {
        "format": FORMAT_NAME,
        "version": FORMAT_VERSION,
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "radio": radio,
        "system_info": strip_envelope(info),
        "gateway_header": (devices_doc.get("header") or {}).get("gateway"),
        "devices": devices,
        "states": states,
        "radio_reads": radio_data,
        "calendars": calendars,
        "errors": errors,
    }


# --------------------------------------------------------------------------
# Masking and summary
# --------------------------------------------------------------------------


def mask_secrets(value: Any) -> Any:
    """Return a copy with every key, PIN or setup code replaced."""
    if isinstance(value, dict):
        return {
            k: (
                SECRET_MARK
                if k in SECRET_KEYS and v not in (None, "")
                else mask_secrets(v)
            )
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [mask_secrets(v) for v in value]
    return value


def summary(backup: dict[str, Any]) -> list[str]:
    """Describe a backup in a few lines, without IDs or keys."""
    devices = backup.get("devices") or []
    eeps: Counter[str] = Counter()
    for device in devices:
        first = (device.get("eeps") or [{}])[0]
        eeps[str(first.get("eep") or "?")] += 1
    named = sum(1 for d in devices if d.get("friendlyId"))
    located = sum(1 for d in devices if d.get("location"))
    with_cfg = sum(
        1 for d in devices if (d.get("configuration") or {}).get("parameters")
    )
    lines = [
        f"Sicherung vom {backup.get('created')} "
        f"({backup.get('gateway_header') or 'Gateway'})",
        f"Geräte: {len(devices)} (mit Namen {named}, mit Raum {located}, "
        f"mit gespeicherten Parametern {with_cfg})",
        "Profile: " + ", ".join(f"{eep} ×{n}" for eep, n in eeps.most_common()),
        f"Zustände: {'ja' if backup.get('states') else 'nein'}",
    ]
    if backup.get("radio"):
        reads = backup.get("radio_reads") or {}
        complete = sum(
            1 for r in reads.values() if "configuration" in r and "linkTables" in r
        )
        lines.append(f"Funkabfrage: {complete} von {len(reads)} Aktoren vollständig")
        lines.append(f"Kalender: {len(backup.get('calendars') or {})}")
    else:
        lines.append("Funkabfrage: nicht ausgeführt (nur Gateway-Cache)")
    errors = backup.get("errors") or []
    lines.append(f"Fehler: {len(errors)}")
    lines.extend(f"  {e.get('path')}: {e.get('error')}" for e in errors[:20])
    return lines


# --------------------------------------------------------------------------
# Storage (DPAPI on Windows)
# --------------------------------------------------------------------------


def _dpapi(data: bytes, protect: bool) -> bytes:  # pragma: no cover - Windows only
    """Encrypt or decrypt with DPAPI for the current Windows user."""
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [
            ("cbData", wintypes.DWORD),
            ("pbData", ctypes.POINTER(ctypes.c_char)),
        ]

    def blob(raw: bytes) -> tuple[Blob, Any]:
        buffer = ctypes.create_string_buffer(raw, len(raw))
        return Blob(
            len(raw), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char))
        ), buffer

    crypt32 = ctypes.windll.crypt32  # type: ignore[attr-defined]
    kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
    source, keep1 = blob(data)
    entropy, keep2 = blob(DPAPI_ENTROPY)
    target = Blob()
    call = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    ok = call(
        ctypes.byref(source),
        None,
        ctypes.byref(entropy),
        None,
        None,
        0x1,
        ctypes.byref(target),
    )
    del keep1, keep2
    if not ok:
        raise GatewayError("DPAPI konnte die Sicherung nicht ver-/entschlüsseln.")
    try:
        return ctypes.string_at(target.pbData, target.cbData)
    finally:
        kernel32.LocalFree(target.pbData)


def encode_file(backup: dict[str, Any], *, encrypt: bool) -> bytes:
    """Serialise a backup; encrypted unless ``encrypt`` is False."""
    raw = json.dumps(backup, ensure_ascii=False, indent=1).encode("utf-8")
    if not encrypt:
        return raw
    if os.name != "nt":
        raise GatewayError(
            "Verschlüsseln geht nur unter Windows (DPAPI). Anderswo nur mit "
            "--unencrypted, die Datei enthält dann Geräteschlüssel im Klartext."
        )
    return FILE_MAGIC + _dpapi(raw, protect=True)


def decode_file(data: bytes) -> dict[str, Any]:
    """Read an encrypted or plain backup file."""
    if data.startswith(FILE_MAGIC):
        if os.name != "nt":
            raise GatewayError("Verschlüsselte Sicherung: nur unter Windows lesbar.")
        data = _dpapi(data[len(FILE_MAGIC) :], protect=False)
    elif not data.lstrip().startswith(PLAIN_MAGIC):
        raise GatewayError("Keine Gateway-Sicherung.")
    backup = json.loads(data.decode("utf-8"))
    if not isinstance(backup, dict) or backup.get("format") != FORMAT_NAME:
        raise GatewayError("Keine Gateway-Sicherung.")
    if backup.get("version") != FORMAT_VERSION:
        raise GatewayError(f"Unbekannte Version {backup.get('version')}.")
    return backup


def write_private(path: Path, data: bytes) -> None:
    """Create the file readable only by the owner (POSIX); never follow a link."""
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(data)


def default_name(encrypted: bool) -> str:
    """File name with a timestamp."""
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return f"gateway-backup-{stamp}." + ("ogwb" if encrypted else "json")


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse the command line."""
    parser = argparse.ArgumentParser(
        description="Sichert ein OPUS-greenNet-Gateway nur lesend (Geräte, "
        "Parameter, Linktabellen, Zustände)."
    )
    sub = parser.add_subparsers(dest="command", required=True)
    backup = sub.add_parser("backup", help="Gateway auslesen und Sicherung schreiben")
    backup.add_argument("-o", "--output", help="Zieldatei (Standard: mit Zeitstempel)")
    backup.add_argument(
        "--radio",
        action="store_true",
        help="zusätzlich jeden Aktor per Funk abfragen (Parameter, vollständige "
        "Linktabellen, Repeater) und Kalender der Heizzonen lesen; dauert Minuten",
    )
    backup.add_argument(
        "--unencrypted",
        action="store_true",
        help="unverschlüsselt speichern (enthält Geräteschlüssel im Klartext)",
    )
    show = sub.add_parser("show", help="Sicherung zusammenfassen (Schlüssel maskiert)")
    show.add_argument("file", help="Sicherungsdatei")
    show.add_argument(
        "--json", action="store_true", help="ganze Sicherung mit maskierten Schlüsseln"
    )
    return parser.parse_args(argv)


def connection_from_env() -> GatewayClient:
    """Build the client from GW_* variables; ask for a missing password."""
    url = os.environ.get("GW_URL", "").strip()
    if not url:
        raise GatewayError("Gateway-Adresse fehlt: GW_URL setzen.")
    user = os.environ.get("GW_USER", "").strip() or None
    password = os.environ.get("GW_PASSWORD")
    if user and password is None and sys.stdin.isatty():
        password = getpass.getpass("Gateway-Passwort (Eingabe unsichtbar): ")
    tls = tls_option(
        url,
        os.environ.get("GW_FINGERPRINT") or None,
        os.environ.get("GW_CA_FILE") or None,
    )
    if url.startswith("https://") and not user:
        raise GatewayError(
            "Für ein Gateway mit WebUI 2026 GW_USER und GW_PASSWORD setzen."
        )
    return GatewayClient(url, user, password, tls)


async def cmd_backup(args: argparse.Namespace) -> int:
    """Read the gateway and write the backup file."""
    encrypt = not args.unencrypted
    if encrypt and sys.platform != "win32":
        raise GatewayError(
            "Verschlüsseln geht nur unter Windows. Mit --unencrypted wird "
            "unverschlüsselt gespeichert."
        )
    target = Path(args.output or default_name(encrypt))
    async with connection_from_env() as client:
        backup = await read_gateway(client, radio=args.radio)
    write_private(target, encode_file(backup, encrypt=encrypt))
    for line in summary(backup):
        print(line)
    print(f"Gespeichert: {target}" + ("" if encrypt else " (UNVERSCHLÜSSELT)"))
    return 0 if not backup["errors"] else 3


def cmd_show(args: argparse.Namespace) -> int:
    """Print a summary or the masked backup."""
    backup = decode_file(Path(args.file).read_bytes())
    if args.json:
        print(json.dumps(mask_secrets(backup), ensure_ascii=False, indent=1))
    else:
        for line in summary(backup):
            print(line)
    return 0


def main(argv: list[str] | None = None) -> int:
    """Command line entry point."""
    args = parse_args(argv)
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    try:
        if args.command == "show":
            return cmd_show(args)
        return asyncio.run(cmd_backup(args))
    except (GatewayError, OSError) as err:
        print(f"Abbruch: {err}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
