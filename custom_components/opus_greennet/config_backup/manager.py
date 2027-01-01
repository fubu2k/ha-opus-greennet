"""Runs one backup job at a time and keeps its output for the page."""

from __future__ import annotations

from time import monotonic

from . import keys
from .automatic import lacks_common_parts
from .emergency_sheet import emergency_sheet
from .errors import JobError
from .manager_parts.answers import BackupManager
from .manager_parts.common import (
    CATALOG_TRIES,
    CHECK_SECONDS,
    ENGINE_ERRORS,
    MAX_BLUEPRINT_PARTS,
    MAX_LINES,
    NOTIFY_SECONDS,
    OUTCOME_MARKS,
    RADIO_PATHS,
    SIGNAL_BACKUP_STATE,
    STORING_JOBS,
    GatewayCheck,
    JobResult,
    PlanOne,
    Replacement,
    RestoreCheck,
    Say,
    _BlueprintLoader,
    _confirmed,
    _contents,
    _GatewayReader,
    _hand_over,
    _input,
    _is_about,
    _is_waiting,
    _kept,
    _load_blueprint,
    _load_yaml,
    _masked,
    _not_saved,
    _not_stored,
    _open_lines,
    _replacement_failed,
    _say_checked,
    _say_home,
    _say_plan,
    _shown,
    _unread,
    _yaml_tags,
)
from .manager_parts.core import ManagerCore
from .manager_parts.jobs import Jobs
from .manager_parts.links import Links
from .manager_parts.night import NightlyBackup
from .manager_parts.passwords import BackupKeys
from .manager_parts.settings_copy import SettingsCopy
from .manager_parts.state import PageState
from .manager_parts.templates import Templates

__all__ = [
    "CATALOG_TRIES",
    "CHECK_SECONDS",
    "ENGINE_ERRORS",
    "MAX_BLUEPRINT_PARTS",
    "MAX_LINES",
    "NOTIFY_SECONDS",
    "OUTCOME_MARKS",
    "RADIO_PATHS",
    "SIGNAL_BACKUP_STATE",
    "STORING_JOBS",
    "BackupKeys",
    "BackupManager",
    "GatewayCheck",
    "JobError",
    "JobResult",
    "Jobs",
    "Links",
    "ManagerCore",
    "NightlyBackup",
    "PageState",
    "PlanOne",
    "Replacement",
    "RestoreCheck",
    "Say",
    "SettingsCopy",
    "Templates",
    "_BlueprintLoader",
    "_GatewayReader",
    "_confirmed",
    "_contents",
    "_hand_over",
    "_input",
    "_is_about",
    "_is_waiting",
    "_kept",
    "_load_blueprint",
    "_load_yaml",
    "_masked",
    "_not_saved",
    "_not_stored",
    "_open_lines",
    "_replacement_failed",
    "_say_checked",
    "_say_home",
    "_say_plan",
    "_shown",
    "_unread",
    "_yaml_tags",
    "emergency_sheet",
    "keys",
    "lacks_common_parts",
    "monotonic",
]
