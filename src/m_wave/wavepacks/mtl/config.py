# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
The MTL rules from ``mtl_config.json``, loaded and checked ONCE, then frozen.

    config = load_mtl_config()
    table = config.table_context("MTL GxP-VAL")   # everything one run needs
    table.rules.index_keys        -> ("Name", "ObjectType")
    table.worksheet.table_id      -> "Table2"
    table.columns.numeric         -> ("archiving", ...)

Which file is used:
    1. <writable folder>/user_config/mtl/mtl_config.json, if someone placed an
       override there (for example to add a worksheet without a rebuild), else
    2. the copy bundled with the app (assets/configurations/mtl_config.json).

The bundled copy is never copied out and never written to, so an upgrade
always brings the new rules (this fixes the old "stale working copy" problem).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

from m_wave.core.json_files import read_json_object
from m_wave.core.paths import APP_PATHS

BUNDLED_CONFIG_PATH = APP_PATHS.configs_dir / "mtl_config.json"
OVERRIDE_CONFIG_PATH = APP_PATHS.user_config_dir / "mtl" / "mtl_config.json"


class MtlConfigError(RuntimeError):
    """mtl_config.json is missing a value or has an invalid one."""


class TableType(str, Enum):
    """The kind of data a worksheet holds. Names match the JSON ``type`` values."""

    ANALYTICS = "analytics"
    DIGITAL_SET = "digital_set"
    GXP = "pi_tags"
    ENUM_SET = "enumeration_set"
    CATEGORIES = "categories"
    TABLES = "tables"
    EVENT_FRAME = "event_frame_templates"
    ELEMENT_TEMPLATE = "element_templates"
    ELEMENT = "elements"

    @property
    def is_pi_tag_table(self) -> bool:
        """PI tag tables keep one security matrix per security column."""
        return self in (TableType.GXP, TableType.ANALYTICS)


@dataclass(frozen=True)
class WorksheetInfo:
    name: str
    table_id: str  # the Excel table name on that worksheet, e.g. "Table2"
    table_type: TableType
    can_compare: bool
    # Elements and element templates often carry rights (r, x, s, so) that do
    # not matter for the comparison. They are removed before comparing.
    has_permeable_permissions: bool
    permeable_permission_values: tuple[str, ...]
    mtl_only_columns: tuple[str, ...]


@dataclass(frozen=True)
class TableRules:
    """How to key, filter and sort one kind of table."""

    index_keys: tuple[str, ...]  # the columns that identify a record
    filter_keys: tuple[str, ...]  # the columns the user's filter is matched on
    sort_order: tuple[str, ...]
    sort_ascending: tuple[bool, ...]
    group_key: str | None  # e.g. ObjectType: groups parent and member rows
    group_parent_key: str | None
    group_member_key: str | None
    group_key_order: dict[str, int] | None  # e.g. {"DigitalStateSet": 0, ...}
    use_path_sorting: bool
    path_sorting_keys: tuple[str, ...]
    # The security matrix: {principal: "A(r,w)"}; PI tag tables have one per column.
    security_matrix: dict[str, Any] | None


@dataclass(frozen=True)
class ColumnRules:
    """Column lists that apply to every table."""

    excluded: tuple[str, ...]  # never compared
    security_string: tuple[str, ...]
    configuration_string: tuple[str, ...]
    datetime: tuple[str, ...]
    numeric: tuple[str, ...]
    classic_gxp: tuple[str, ...]  # added (blank) to GxP input when missing


@dataclass(frozen=True)
class TableContext:
    """Everything one run needs to know about the chosen worksheet."""

    worksheet: WorksheetInfo
    rules: TableRules
    columns: ColumnRules
    canonical_permission_order: tuple[str, ...]
    known_servers: tuple[str, ...]  # VAL and PROD server names

    @property
    def table_type(self) -> TableType:
        return self.worksheet.table_type


@dataclass(frozen=True)
class MtlConfig:
    source_path: Path
    source_sha256: str
    document_number: str
    download_url: str
    val_server: str
    prod_server: str
    instructions_url: str
    help_video_url: str
    canonical_permission_order: tuple[str, ...]
    worksheets: dict[str, WorksheetInfo]
    table_rules: dict[TableType, TableRules]
    columns: ColumnRules

    @property
    def worksheet_names(self) -> list[str]:
        return list(self.worksheets)

    def table_context(self, worksheet_name: str) -> TableContext:
        try:
            worksheet = self.worksheets[worksheet_name]
        except KeyError:
            raise MtlConfigError(
                f"No worksheet named {worksheet_name!r} is configured."
            ) from None
        return TableContext(
            worksheet=worksheet,
            rules=self.table_rules[worksheet.table_type],
            columns=self.columns,
            canonical_permission_order=self.canonical_permission_order,
            known_servers=(self.val_server, self.prod_server),
        )


# ----------------------------------------------------------------------
# Loading
# ----------------------------------------------------------------------
def active_config_path() -> Path:
    return (
        OVERRIDE_CONFIG_PATH if OVERRIDE_CONFIG_PATH.is_file() else BUNDLED_CONFIG_PATH
    )


def load_mtl_config(path: Path | None = None) -> MtlConfig:
    """Read, check and freeze the MTL config. Raises MtlConfigError or JsonFileError."""
    path = path or active_config_path()
    data = read_json_object(path)
    try:
        return _parse_config(path, data)
    except KeyError as error:
        raise MtlConfigError(
            f"{path.name} is missing the value {error.args[0]!r}."
        ) from error


def _parse_config(path: Path, data: dict[str, Any]) -> MtlConfig:
    worksheets = {
        name: _parse_worksheet(name, entry)
        for name, entry in data["worksheet_metadata"].items()
    }
    table_rules = {
        _table_type(type_name, f"table_formatting.{type_name}"): _parse_rules(entry)
        for type_name, entry in data["table_formatting"].items()
    }
    missing = {ws.table_type for ws in worksheets.values()} - table_rules.keys()
    if missing:
        names = ", ".join(sorted(t.name for t in missing))
        raise MtlConfigError(f"No table_formatting is configured for: {names}.")

    columns = data["dataframe_formatting"]
    return MtlConfig(
        source_path=path,
        source_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        document_number=str(data["mtl_doc_num"]),
        download_url=data["mtl_dl_url"],
        val_server=data["val_server"],
        prod_server=data["prod_server"],
        instructions_url=data["mtl_instructions_git_url"],
        help_video_url=data["mtl_help_vid_url"],
        canonical_permission_order=tuple(data["canon_security_string_order"]),
        worksheets=worksheets,
        table_rules=table_rules,
        columns=ColumnRules(
            excluded=tuple(columns["exclude_columns"]),
            security_string=tuple(columns["security_string_columns"]),
            configuration_string=tuple(columns["configuration_string_columns"]),
            datetime=tuple(columns["datetime_columns"]),
            numeric=tuple(columns["numeric_columns"]),
            classic_gxp=tuple(columns["classic_gxp_columns"]),
        ),
    )


def _table_type(type_name: Any, where: str) -> TableType:
    try:
        return TableType[type_name]
    except (KeyError, TypeError):
        raise MtlConfigError(
            f"{where}: {type_name!r} is not a known table type."
        ) from None


def _parse_worksheet(name: str, entry: dict[str, Any]) -> WorksheetInfo:
    return WorksheetInfo(
        name=name,
        table_id=entry["table_id"],
        table_type=_table_type(entry.get("type"), f"worksheet {name!r}"),
        can_compare=bool(entry["can_compare"]),
        has_permeable_permissions=bool(entry["permeable_permissions"]),
        permeable_permission_values=tuple(entry["permeable_permission_values"] or ()),
        mtl_only_columns=tuple(entry["mtl_only_columns"] or ()),
    )


def _parse_rules(entry: dict[str, Any]) -> TableRules:
    sort_order = tuple(entry["sort_order"])
    sort_ascending = tuple(entry["sort_ascending"])
    if len(sort_order) != len(sort_ascending):
        raise MtlConfigError("sort_order and sort_ascending must have the same length.")
    return TableRules(
        index_keys=tuple(entry["index_keys"]),
        filter_keys=tuple(entry["filter_keys"]),
        sort_order=sort_order,
        sort_ascending=sort_ascending,
        group_key=entry.get("group_key"),
        group_parent_key=entry.get("group_parent_key"),
        group_member_key=entry.get("group_member_key"),
        group_key_order=entry.get("group_key_order"),
        use_path_sorting=bool(entry.get("use_path_sorting")),
        path_sorting_keys=tuple(entry.get("path_sorting_keys") or ()),
        security_matrix=entry.get("security_strings"),
    )
