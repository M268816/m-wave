# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
Sort a table the way the MTL document sorts it, so both tables line up and
the appended MTL keeps its familiar order.

Three ways, chosen by the table's rules in mtl_config.json:

1. Element templates: a full hierarchy. Each template is followed by its
   attribute, analysis and notification templates, each analysis by its
   rules, each notification by its delivery formats and their properties.
2. Grouped tables (digital sets, enumeration sets, elements, ...): parent rows
   and their member rows are kept together using two helper columns,
       group_key        which parent a row belongs to
       group_key_order  parent first, then members (from group_key_order)
   Elements use their full path (Parent\\Name) as the group instead.
3. Everything else: a plain sort on ``sort_order``.

The sort is stable, so rows that compare equal keep their original order.
"""

from __future__ import annotations

import re

import pandas as pd

from m_wave.wavepacks.mtl.config import TableContext, TableType

GROUP_KEY = "group_key"
GROUP_KEY_ORDER = "group_key_order"
UNKNOWN_TYPE_RANK = 999


def sort_table(frame: pd.DataFrame, table: TableContext) -> pd.DataFrame:
    rules = table.rules
    if (
        rules.group_key_order is not None
        and table.table_type is TableType.ELEMENT_TEMPLATE
    ):
        return _sort_element_template_hierarchy(frame, rules.group_key_order)

    working = frame.copy()
    if rules.group_key_order is not None:
        working = _add_group_columns(working, table)

    working = working.sort_values(
        by=list(rules.sort_order),
        ascending=list(rules.sort_ascending),
        ignore_index=True,
        kind="stable",
    )
    if rules.group_key_order is not None:
        working = working.drop(columns=[GROUP_KEY_ORDER, GROUP_KEY])
    return working.reset_index(drop=True)


def _add_group_columns(frame: pd.DataFrame, table: TableContext) -> pd.DataFrame:
    rules = table.rules
    order = rules.group_key_order or {}
    frame[GROUP_KEY_ORDER] = frame[rules.group_key].map(order)

    if rules.use_path_sorting and rules.path_sorting_keys:
        # e.g. \\Site\Unit1 + Temp -> "\\Site\Unit1\Temp"
        frame[GROUP_KEY] = frame[list(rules.path_sorting_keys)].apply(
            lambda row: "\\".join(
                str(value)
                for value in row
                if pd.notna(value) and str(value).strip() != ""
            ),
            axis=1,
        )
    else:
        # A parent row groups under its own name; a member row under its parent.
        parent_type = next(iter(order))
        frame[GROUP_KEY] = frame.apply(
            lambda row: (
                row[rules.group_parent_key]
                if row[rules.group_key] == parent_type
                else row[rules.group_member_key]
            ),
            axis=1,
        )
    return frame


# ----------------------------------------------------------------------
# Element template hierarchy
# ----------------------------------------------------------------------
def _text(value: object) -> str:
    return "" if pd.isna(value) else str(value).strip()  # type: ignore[arg-type]


def _bracket_value(path: str, label: str) -> str:
    """'ElementTemplates[Pump]/NotificationRuleTemplates[Hi]' + 'ElementTemplates' -> 'Pump'."""
    match = re.search(re.escape(label) + r"\[([^\]]*)]", path)
    return match.group(1) if match else ""


def _hierarchy_sort_key(row: pd.Series, rank: dict[str, int]) -> tuple:
    object_type = _text(row.get("ObjectType", ""))
    parent = _text(row.get("Parent", ""))
    name = _text(row.get("Name", ""))

    if object_type == "ElementTemplate":
        return ((0, name),)

    if object_type in (
        "AttributeTemplate",
        "AnalysisTemplate",
        "NotificationRuleTemplate",
    ):
        template = parent.split("\\", 1)[0]
        return ((0, template), (rank[object_type], name))

    if object_type == "TemplateAnalysisRule":
        parts = parent.split("\\")
        return (
            (0, parts[0]),
            (rank["AnalysisTemplate"], parts[-1]),
            (rank["TemplateAnalysisRule"], name),
        )

    if object_type == "DeliveryFormat":
        return (
            (0, _bracket_value(parent, "ElementTemplates")),
            (
                rank["NotificationRuleTemplate"],
                _bracket_value(parent, "NotificationRuleTemplates"),
            ),
            (rank["DeliveryFormat"], name),
        )

    if object_type == "DeliveryFormatProperty":
        return (
            (0, _bracket_value(parent, "ElementTemplates")),
            (
                rank["NotificationRuleTemplate"],
                _bracket_value(parent, "NotificationRuleTemplates"),
            ),
            (rank["DeliveryFormat"], _bracket_value(parent, "DeliveryFormats")),
            (rank["DeliveryFormatProperty"], name),
        )

    # Unknown object types go last, in a predictable order.
    return (
        (UNKNOWN_TYPE_RANK, object_type),
        (UNKNOWN_TYPE_RANK, parent),
        (UNKNOWN_TYPE_RANK, name),
    )


def _sort_element_template_hierarchy(
    frame: pd.DataFrame, rank: dict[str, int]
) -> pd.DataFrame:
    # The original position is the final tie-breaker, so the sort is stable.
    positions = sorted(
        range(len(frame)),
        key=lambda position: (
            _hierarchy_sort_key(frame.iloc[position], rank),
            position,
        ),
    )
    return frame.iloc[positions].reset_index(drop=True)
