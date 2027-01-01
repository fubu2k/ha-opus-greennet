"""WebSocket commands and the download/upload views of the backup page.

Every command and view is for administrators only.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from http import HTTPStatus
from typing import Any

import probatio as vol
from aiohttp import web
from homeassistant.components import websocket_api
from homeassistant.components.http import HomeAssistantView, require_admin
from homeassistant.core import HomeAssistant, callback

from ..admin_stream import async_still_admin
from ..const import DOMAIN, KEY_OPERATION_MODE
from ..page_log import logged, logged_async, safe_text
from .automatic import MAX_KEEP_LAST, MAX_KEEP_MONTHS
from .device_setup import DeviceSetup
from .errors import JobError
from .ha_engine import OPTIONAL_PARTS
from .history import Choice, async_history
from .link_edit import OPERATION_MODES, ROCKERS, ROLES, SWITCH_SETTINGS, Output
from .manager import BackupManager
from .project_file import async_compare_project
from .replace import async_candidates, async_replace_check
from .store import MAX_FILE_BYTES, BackupFileError
from .texts import set_language, tr

_LOGGER = logging.getLogger(__name__)

PREFIX = f"{DOMAIN}/config_backup"
VIEW_URL = f"/api/{DOMAIN}/config_backup"

type Handler = Callable[
    [websocket_api.ActiveConnection, dict[str, Any]], Awaitable[Any]
]


@callback
def async_register_api(hass: HomeAssistant, manager: BackupManager) -> None:
    """Register all commands and views."""

    def command(name: str, schema: dict[Any, Any], handler: Handler) -> None:
        @websocket_api.require_admin
        @websocket_api.async_response
        @logged_async
        async def handle(
            hass: HomeAssistant,
            connection: websocket_api.ActiveConnection,
            msg: dict[str, Any],
        ) -> None:
            # Runs in a task of its own, and a job inherits the language from it.
            set_language(msg.get("language"))
            try:
                result = await handler(connection, msg)
            except (JobError, BackupFileError) as err:
                connection.send_error(msg["id"], "backup_error", str(err))
            else:
                connection.send_result(msg["id"], result)

        type_ = f"{PREFIX}/{name}"
        websocket_api.async_register_command(
            hass,
            type_,
            handle,
            websocket_api.BASE_COMMAND_MESSAGE_SCHEMA.extend(
                {
                    vol.Required("type"): type_,
                    vol.Optional("language"): vol.All(str, vol.Length(max=35)),
                    **schema,
                }
            ),
        )

    setup = DeviceSetup(hass, manager)

    async def info(_: Any, msg: dict[str, Any]) -> Any:
        return await manager.async_info() | {"setups": await setup.async_count()}

    async def create(
        connection: websocket_api.ActiveConnection, msg: dict[str, Any]
    ) -> Any:
        return manager.async_create(
            connection.user,
            everything=msg["everything"],
            skip=msg["skip"],
            other_brands=msg["other_brands"],
        )

    async def create_all(
        connection: websocket_api.ActiveConnection, msg: dict[str, Any]
    ) -> Any:
        return manager.async_create_all(
            connection.user,
            await manager.async_backup_key(),
            everything=msg["everything"],
            skip=msg["skip"],
            other_brands=msg["other_brands"],
        )

    async def show(_: Any, msg: dict[str, Any]) -> Any:
        return await manager.async_show(msg["backup_id"], msg.get("password"))

    async def compare(
        connection: websocket_api.ActiveConnection, msg: dict[str, Any]
    ) -> Any:
        return manager.async_compare(
            connection.user, msg["backup_id"], msg.get("password")
        )

    async def restore(
        connection: websocket_api.ActiveConnection, msg: dict[str, Any]
    ) -> Any:
        return manager.async_restore(
            connection.user,
            msg["backup_id"],
            apply=msg["apply"],
            overwrite=msg["overwrite"],
            check_id=msg.get("check_id"),
            password=msg.get("password"),
        )

    async def delete(_: Any, msg: dict[str, Any]) -> Any:
        await manager.async_delete(msg["backup_id"])

    async def gateway_create(_: Any, msg: dict[str, Any]) -> Any:
        # Without a password the backup is made for the key pair.
        password = (
            msg["password"] if "password" in msg else await manager.async_backup_key()
        )
        return manager.async_gateway_create(
            msg["entry_id"], password, radio=msg["radio"]
        )

    async def automatic(_: Any, msg: dict[str, Any]) -> Any:
        await manager.automatic.async_set(
            msg["enabled"],
            at=msg["at"],
            keep_last=msg["keep_last"],
            keep_months=msg["keep_months"],
        )
        if not msg["enabled"]:
            # Nothing is compared any more.
            await manager.deviations.async_set(False)
        elif "warn" in msg:
            await manager.deviations.async_set(msg["warn"])

    async def confirm_changes(_: Any, msg: dict[str, Any]) -> Any:
        await manager.deviations.async_confirm(msg["entry_id"], msg["marks"])

    async def automatic_preview(_: Any, msg: dict[str, Any]) -> Any:
        return await manager.automatic.async_preview(
            keep_last=msg["keep_last"], keep_months=msg["keep_months"]
        )

    async def storages(_: Any, msg: dict[str, Any]) -> Any:
        return await manager.copies.async_options()

    async def storage_set(_: Any, msg: dict[str, Any]) -> Any:
        await manager.copies.async_set(msg["storage"])

    async def storage_copy(_: Any, msg: dict[str, Any]) -> Any:
        manager.copies.async_soon()

    async def storage_list(_: Any, msg: dict[str, Any]) -> Any:
        return await manager.copies.async_list()

    async def storage_fetch(_: Any, msg: dict[str, Any]) -> Any:
        await manager.copies.async_fetch(msg["backup_id"])

    async def key_set(_: Any, msg: dict[str, Any]) -> Any:
        await manager.async_key_set(msg["password"], replace=msg["replace"])

    async def key_change(_: Any, msg: dict[str, Any]) -> Any:
        return await manager.async_key_change(
            msg["current_password"], msg["new_password"]
        )

    async def gateway_show(_: Any, msg: dict[str, Any]) -> Any:
        return await manager.async_gateway_show(
            msg["backup_id"], msg["password"], msg.get("entry_id")
        )

    async def history(_: Any, msg: dict[str, Any]) -> Any:
        first, second = (
            Choice(backup["backup_id"], backup.get("password"))
            for backup in msg["backups"]
        )
        return await async_history(manager, (first, second))

    async def project_compare(_: Any, msg: dict[str, Any]) -> Any:
        return await async_compare_project(manager, msg["entry_id"], msg["project"])

    async def gateway_sheet(_: Any, msg: dict[str, Any]) -> Any:
        return await manager.async_gateway_sheet(msg["backup_id"], msg["password"])

    async def gateway_csv(_: Any, msg: dict[str, Any]) -> Any:
        return await manager.async_gateway_csv(msg["backup_id"], msg["password"])

    async def gateway_check(_: Any, msg: dict[str, Any]) -> Any:
        return manager.async_gateway_check(
            msg["entry_id"], msg["backup_id"], msg["password"], msg["devices"]
        )

    async def replace_candidates(_: Any, msg: dict[str, Any]) -> Any:
        return await async_candidates(
            manager, msg["entry_id"], msg["backup_id"], msg["password"], msg["device"]
        )

    async def replace_check(_: Any, msg: dict[str, Any]) -> Any:
        return async_replace_check(
            manager,
            msg["entry_id"],
            msg["backup_id"],
            msg["password"],
            msg["device"],
            msg["replacement"],
            entities=msg["entities"],
        )

    async def gateway_restore(_: Any, msg: dict[str, Any]) -> Any:
        return manager.async_gateway_restore(msg["check_id"])

    async def open_forget(_: Any, msg: dict[str, Any]) -> Any:
        await manager.async_open_forget(msg["backup_id"], msg["devices"])

    async def copy_devices(_: Any, msg: dict[str, Any]) -> Any:
        return await manager.async_copy_devices(msg["entry_id"])

    async def copy_read(_: Any, msg: dict[str, Any]) -> Any:
        return manager.async_copy_read(msg["entry_id"], msg["source"])

    async def copy_check(_: Any, msg: dict[str, Any]) -> Any:
        return manager.async_copy_check(msg["read_id"], msg["settings"], msg["targets"])

    async def copy_check_open(_: Any, msg: dict[str, Any]) -> Any:
        return await manager.async_copy_check_open(msg["entry_id"], msg["devices"])

    async def copy_forget(_: Any, msg: dict[str, Any]) -> Any:
        await manager.async_copy_forget(msg["entry_id"], msg["devices"])

    async def link_choice(_: Any, msg: dict[str, Any]) -> Any:
        return manager.async_link_choice(msg["entry_id"])

    async def link_check(_: Any, msg: dict[str, Any]) -> Any:
        add, remove, uncouple, couple = (
            [Output(chosen["device"], chosen["channel"]) for chosen in msg[side]]
            for side in ("add", "remove", "uncouple", "couple")
        )
        return manager.async_link_check(
            msg["entry_id"],
            sender=msg.get("sender"),
            address=msg.get("address"),
            rocker=msg["rocker"],
            roles=msg["roles"],
            add=add,
            remove=remove,
            settings=msg["settings"],
            tune=msg["tune"],
            uncouple=uncouple,
            couple=couple,
        )

    async def receiver_check(_: Any, msg: dict[str, Any]) -> Any:
        return manager.async_receiver_check(
            msg["entry_id"], msg["receiver"], msg["devices"]
        )

    async def template_save(_: Any, msg: dict[str, Any]) -> Any:
        return await manager.async_template_save(
            msg["read_id"], msg["name"], msg["settings"], msg.get("template_id")
        )

    async def template_open(_: Any, msg: dict[str, Any]) -> Any:
        return await manager.async_template_open(msg["template_id"])

    async def template_change(_: Any, msg: dict[str, Any]) -> Any:
        await manager.async_template_change(
            msg["template_id"], msg["name"], msg["parameters"]
        )

    async def template_delete(_: Any, msg: dict[str, Any]) -> Any:
        await manager.async_template_delete(msg["template_id"])

    async def template_check(_: Any, msg: dict[str, Any]) -> Any:
        return await manager.async_template_check(
            msg["entry_id"], msg["template_id"], msg["settings"], msg["targets"]
        )

    async def setup_state(_: Any, msg: dict[str, Any]) -> Any:
        return await setup.async_state(msg["entry_id"])

    async def setup_learn(_: Any, msg: dict[str, Any]) -> Any:
        await setup.async_learn(msg["entry_id"], active=msg["active"])

    async def setup_take(_: Any, msg: dict[str, Any]) -> Any:
        return await setup.async_take(
            msg["entry_id"],
            msg["device"],
            gateway_name=msg.get("gateway_name"),
            name=msg.get("name"),
            area_id=msg.get("area_id"),
            new_area=msg.get("new_area"),
            # Sent as null for "No room"; left out it changes nothing.
            no_area="area_id" in msg and msg["area_id"] is None,
        )

    async def setup_settings(_: Any, msg: dict[str, Any]) -> Any:
        return await setup.async_settings(msg["entry_id"], msg["device"])

    async def device_settings(_: Any, msg: dict[str, Any]) -> Any:
        return await setup.async_device_settings(msg["entry_id"], msg["device"])

    async def device_check(_: Any, msg: dict[str, Any]) -> Any:
        return await setup.async_device_check(
            msg["entry_id"], msg["device"], msg["parameters"]
        )

    async def setup_read(_: Any, msg: dict[str, Any]) -> Any:
        return await setup.async_read(msg["entry_id"], msg["device"], msg["source"])

    async def setup_check(_: Any, msg: dict[str, Any]) -> Any:
        return await setup.async_check(
            msg["entry_id"],
            msg["device"],
            settings=msg.get("settings"),
            template_id=msg.get("template_id"),
            read_id=msg.get("read_id"),
            parameters=msg.get("parameters"),
        )

    async def setup_write(_: Any, msg: dict[str, Any]) -> Any:
        return await setup.async_write(msg["entry_id"], msg["device"], msg["check_id"])

    async def setup_measure(_: Any, msg: dict[str, Any]) -> Any:
        return await setup.async_measure(msg["entry_id"], msg["device"])

    async def setup_backup(_: Any, msg: dict[str, Any]) -> Any:
        return await setup.async_backup(
            msg["entry_id"], msg["device"], radio=msg["radio"]
        )

    async def setup_finish(_: Any, msg: dict[str, Any]) -> Any:
        await setup.async_finish(msg["entry_id"], msg["device"])

    backup_id = {vol.Required("backup_id"): str}
    # Home Assistant masks the fields "password", "current_password" and
    # "new_password" in its own message log; no other name may carry one.
    secret = vol.All(str, vol.Length(max=1024))
    password = {vol.Required("password"): secret}
    # A Home Assistant backup is encrypted only if a password was set before.
    maybe_password = {vol.Optional("password"): secret}
    command("info", {}, info)
    parts: dict[Any, Any] = {
        vol.Optional("everything", default=False): bool,
        vol.Optional("skip", default=list): [vol.In(OPTIONAL_PARTS)],
        # Not part of OPUS: only if the user asks for it.
        vol.Optional("other_brands", default=False): bool,
    }
    command("create", parts, create)
    command("create_all", parts, create_all)
    command("show", {**backup_id, **maybe_password}, show)
    command("compare", {**backup_id, **maybe_password}, compare)
    command(
        "restore",
        {
            **backup_id,
            **maybe_password,
            vol.Required("apply"): bool,
            vol.Optional("overwrite", default=False): bool,
            vol.Optional("check_id"): str,
        },
        restore,
    )
    command("delete", backup_id, delete)
    command(
        "gateway_create",
        {
            vol.Required("entry_id"): str,
            vol.Optional("password"): secret,
            vol.Optional("radio", default=False): bool,
        },
        gateway_create,
    )
    keep = {
        vol.Required("keep_last"): vol.All(int, vol.Range(min=1, max=MAX_KEEP_LAST)),
        vol.Required("keep_months"): vol.All(
            int, vol.Range(min=0, max=MAX_KEEP_MONTHS)
        ),
    }
    command(
        "automatic",
        {
            vol.Required("enabled"): bool,
            vol.Required("at"): vol.All(
                str, vol.Match(r"^([01][0-9]|2[0-3]):[0-5][0-9]\Z")
            ),
            **keep,
            vol.Optional("warn"): bool,
        },
        automatic,
    )
    command(
        "confirm_changes",
        {
            vol.Required("entry_id"): str,
            vol.Required("marks"): vol.All([str], vol.Length(min=1)),
        },
        confirm_changes,
    )
    command("automatic_preview", keep, automatic_preview)
    command("storages", {}, storages)
    # Only a name from the list, no path: see ``storage``.
    command(
        "storage_set",
        {vol.Required("storage"): vol.Any(None, vol.All(str, vol.Length(max=64)))},
        storage_set,
    )
    command("storage_copy", {}, storage_copy)
    command("storage_list", {}, storage_list)
    command("storage_fetch", backup_id, storage_fetch)
    command(
        "key_set", {**password, vol.Optional("replace", default=False): bool}, key_set
    )
    command(
        "key_change",
        {
            vol.Required("current_password"): secret,
            vol.Required("new_password"): secret,
        },
        key_change,
    )
    command(
        "gateway_show",
        {**backup_id, **password, vol.Optional("entry_id"): str},
        gateway_show,
    )
    choice: dict[Any, Any] = {
        **backup_id,
        vol.Optional("password"): vol.All(str, vol.Length(max=1024)),
    }
    command(
        "history",
        {vol.Required("backups"): vol.All([choice], vol.Length(min=2, max=2))},
        history,
    )
    command(
        "project_compare",
        # Checked by the handler: an error here would be logged with what was sent.
        {vol.Required("entry_id"): str, vol.Required("project"): object},
        project_compare,
    )
    command("gateway_sheet", {**backup_id, **password}, gateway_sheet)
    command("gateway_csv", {**backup_id, **password}, gateway_csv)
    command(
        "gateway_check",
        {
            vol.Required("entry_id"): str,
            **backup_id,
            **password,
            vol.Required("devices"): [str],
        },
        gateway_check,
    )
    replaced = {
        vol.Required("entry_id"): str,
        **backup_id,
        **password,
        vol.Required("device"): str,
    }
    command("replace_candidates", replaced, replace_candidates)
    command(
        "replace_check",
        {
            **replaced,
            vol.Required("replacement"): str,
            vol.Optional("entities", default=True): bool,
        },
        replace_check,
    )
    # Writes what a check has shown, of a backup or of settings to be copied.
    command("gateway_restore", {vol.Required("check_id"): str}, gateway_restore)
    command("open_forget", {**backup_id, vol.Required("devices"): [str]}, open_forget)
    gateway = {vol.Required("entry_id"): str}
    command("copy_devices", gateway, copy_devices)
    command("copy_read", {**gateway, vol.Required("source"): str}, copy_read)
    command(
        "copy_check",
        {
            vol.Required("read_id"): str,
            vol.Required("settings"): [str],
            vol.Required("targets"): [str],
        },
        copy_check,
    )
    chosen = {**gateway, vol.Required("devices"): [str]}
    command("copy_check_open", chosen, copy_check_open)
    command("copy_forget", chosen, copy_forget)
    command("link_choice", gateway, link_choice)
    outputs = [
        {
            vol.Required("device"): str,
            # Counted from 0, None for a device with one output.
            vol.Required("channel"): vol.Any(
                None, vol.All(int, vol.Range(min=0, max=31))
            ),
        }
    ]
    command(
        "link_check",
        {
            **gateway,
            # One of the two: a device of the page, or an address from a label.
            vol.Exclusive("sender", "from"): str,
            vol.Exclusive("address", "from"): vol.All(str, vol.Length(max=40)),
            vol.Required("rocker"): vol.Any(None, vol.In(ROCKERS)),
            vol.Required("roles"): vol.All([vol.In(ROLES)], vol.Unique()),
            vol.Required("add"): outputs,
            vol.Required("remove"): outputs,
            vol.Optional("settings", default=dict): {
                vol.Optional(key): vol.All(int, vol.Range(min=low, max=high))
                for key, (low, high) in SWITCH_SETTINGS.items()
            }
            | {vol.Optional(KEY_OPERATION_MODE): vol.In(OPERATION_MODES)},
            vol.Optional("tune", default=list): [str],
            vol.Optional("uncouple", default=list): outputs,
            vol.Optional("couple", default=list): outputs,
        },
        link_check,
    )
    command(
        "receiver_check",
        {
            **gateway,
            vol.Required("receiver"): str,
            vol.Required("devices"): vol.All([str], vol.Length(max=1000)),
        },
        receiver_check,
    )
    template = {vol.Required("template_id"): str}
    command(
        "template_save",
        {
            vol.Required("read_id"): str,
            vol.Required("name"): str,
            vol.Required("settings"): [str],
            # Replaces this template instead of adding one.
            vol.Optional("template_id"): str,
        },
        template_save,
    )
    command("template_open", template, template_open)
    command(
        "template_change",
        {
            **template,
            vol.Required("name"): str,
            vol.Required("parameters"): {str: vol.Any(bool, int, float, str)},
        },
        template_change,
    )
    command("template_delete", template, template_delete)
    command(
        "template_check",
        {
            **gateway,
            **template,
            vol.Required("settings"): [str],
            vol.Required("targets"): [str],
        },
        template_check,
    )

    device = {**gateway, vol.Required("device"): str}
    text = vol.All(str, vol.Length(max=100))
    command("setup_state", gateway, setup_state)
    command("setup_learn", {**gateway, vol.Required("active"): bool}, setup_learn)
    command(
        "setup_take",
        {
            **device,
            # Left out, naming the device is done later.
            vol.Optional("gateway_name"): text,
            vol.Optional("name"): text,
            vol.Optional("area_id"): vol.Any(str, None),
            vol.Optional("new_area"): text,
        },
        setup_take,
    )
    command("setup_settings", device, setup_settings)
    # The same for a device that was set up long ago, from its card on the plan.
    # What the check has shown is written with "gateway_restore".
    values = {str: vol.Any(bool, int, float, str)}
    command("device_settings", device, device_settings)
    command(
        "device_check", {**device, vol.Required("parameters"): values}, device_check
    )
    command("setup_read", {**device, vol.Required("source"): str}, setup_read)
    command(
        "setup_check",
        {
            **device,
            # A template, an actuator that was read, own values, or none of
            # them for what was sent before and has not arrived.
            vol.Exclusive("template_id", "source"): str,
            vol.Exclusive("read_id", "source"): str,
            vol.Exclusive("parameters", "source"): values,
            vol.Optional("settings"): [str],
        },
        setup_check,
    )
    command("setup_write", {**device, vol.Required("check_id"): str}, setup_write)
    command("setup_measure", device, setup_measure)
    command(
        "setup_backup",
        {**device, vol.Optional("radio", default=False): bool},
        setup_backup,
    )
    command("setup_finish", device, setup_finish)

    @websocket_api.require_admin
    @websocket_api.websocket_command({vol.Required("type"): f"{PREFIX}/subscribe"})
    @callback
    @logged
    def subscribe(
        hass: HomeAssistant,
        connection: websocket_api.ActiveConnection,
        msg: dict[str, Any],
    ) -> None:
        """Send the current job, then only what is new."""
        sent_job: str | None = None
        sent_lines = 0

        @callback
        def send() -> None:
            nonlocal sent_job, sent_lines
            if not async_still_admin(connection, msg["id"]):
                return
            if (job := manager.job) is None:
                # After a restart an open page still shows the job of before.
                connection.send_event(msg["id"], None)
                return
            if job["id"] != sent_job:
                sent_job, sent_lines = job["id"], 0
            lines = job["lines"]
            event = {**job, "first_line": sent_lines, "lines": lines[sent_lines:]}
            sent_lines = len(lines)
            connection.send_event(msg["id"], event)

        connection.subscriptions[msg["id"]] = manager.async_listen(send)
        connection.send_result(msg["id"])
        send()

    websocket_api.async_register_command(hass, subscribe)
    hass.http.register_view(BackupDownloadView(manager))
    hass.http.register_view(BackupUploadView(manager))


class BackupDownloadView(HomeAssistantView):
    """Download one backup file."""

    url = VIEW_URL + "/{backup_id}"
    name = f"api:{DOMAIN}:config_backup:download"

    def __init__(self, manager: BackupManager) -> None:
        """Keep the manager."""
        self._manager = manager

    @require_admin
    async def get(self, request: web.Request, backup_id: str) -> web.Response:
        """Return the file as an attachment."""
        set_language(request.query.get("language"))
        store = self._manager.store
        try:
            data = await self._manager.async_executor(store.read, backup_id)
        except BackupFileError as err:
            _LOGGER.debug(
                "The backup to download was not read: %s",
                safe_text(self._manager.hass, err),
            )
            return self.json_message(str(err), HTTPStatus.NOT_FOUND)
        _LOGGER.debug("Backup downloaded, %d bytes", len(data))
        return web.Response(
            body=data,
            content_type="application/octet-stream",
            headers={
                "Content-Disposition": (
                    f'attachment; filename="opus-{store.path(backup_id).name}"'
                ),
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
            },
        )


class BackupUploadView(HomeAssistantView):
    """Take a backup file back in."""

    url = VIEW_URL
    name = f"api:{DOMAIN}:config_backup:upload"
    max_body_size = MAX_FILE_BYTES

    def __init__(self, manager: BackupManager) -> None:
        """Keep the manager."""
        self._manager = manager

    @require_admin
    async def post(self, request: web.Request) -> web.Response:
        """Check and store the request body."""
        set_language(request.query.get("language"))
        data = bytearray()
        async for chunk in request.content.iter_chunked(1024 * 1024):
            data.extend(chunk)
            if len(data) > MAX_FILE_BYTES:
                return self.json_message(
                    tr("The file is too large."), HTTPStatus.REQUEST_ENTITY_TOO_LARGE
                )
        try:
            backup_id = await self._manager.async_import(
                bytes(data), request.query.get("name", "")
            )
        except BackupFileError as err:
            _LOGGER.debug(
                "The uploaded file with %d bytes was refused: %s",
                len(data),
                safe_text(self._manager.hass, err),
            )
            return self.json_message(str(err), HTTPStatus.BAD_REQUEST)
        _LOGGER.debug("Backup uploaded, %d bytes", len(data))
        return self.json({"backup_id": backup_id})
