# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
Document generators: input rows in, one DataFrame out. Pure pandas.

No file I/O, no journal, no GUI, no try/except. If something is wrong with the
input, run.py finds it BEFORE calling these (see `validate_input`), so a
generator either succeeds or raises a real bug.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Iterable, Mapping
from typing import Any

import pandas as pd

from m_wave.core.reporting.issues import ReportIssue
from m_wave.wavepacks.tag_doc_gen.config import TDGConfig
from m_wave.wavepacks.tag_doc_gen.models import (
    DocumentKind,
    TagFileType,
    TagSettings,
)
from m_wave.wavepacks.tag_doc_gen.operations import naming

Row = Mapping[Hashable, Any]  # one CSV row: {column name: value}

TAG_NAME = "Tag Name"
ADDRESS = "Address"
DATA_TYPE = "Data Type"
PI_NAME = "Name"
PI_POINT_TYPE = "pointtype"
PI_INSTRUMENT_TAG = "instrumenttag"


def filter_file(
    rows: Iterable[Row], settings: TagSettings, config: TDGConfig
) -> pd.DataFrame:
    """PI connector filter file: NodeId and CustomStreamId per Kepware tag."""
    out = []
    for row in rows:
        name = str(row[TAG_NAME])
        record: dict[str, Any] = dict.fromkeys(config.filter_file_headers)
        record["NodeId"] = naming.node_id(settings, name)
        record["CustomStreamId"] = naming.stream_id(settings, name)
        out.append(record)
    return pd.DataFrame(out, columns=config.filter_file_headers)


def pi_attributes(
    rows: Iterable[Row], settings: TagSettings, config: TDGConfig
) -> pd.DataFrame:
    """Tag-to-attribute helper table for building AF attributes."""
    prefix = naming.tag_prefix(settings)
    values = {
        "Prefix": lambda name: prefix,
        "Tags": lambda name: prefix + name,
        "Attributes": lambda name: name,
        "Config String": naming.config_string,
    }
    out = []
    for row in rows:
        name = str(row[TAG_NAME])
        out.append(
            {
                header: values[header](name) if header in values else None
                for header in config.tag_to_attribute_headers
            }
        )
    return pd.DataFrame(out, columns=config.tag_to_attribute_headers)


def instrument_tags(
    rows: Iterable[Row], settings: TagSettings, config: TDGConfig
) -> pd.DataFrame:
    _ = config
    return pd.DataFrame(
        {
            "Instrument Tag": [
                naming.instrument_tag(settings, str(row[TAG_NAME])) for row in rows
            ]
        }
    )


def pi_tags(
    rows: Iterable[Row], settings: TagSettings, config: TDGConfig
) -> pd.DataFrame:
    """
    PI points for document 20701076, from a Kepware export.

    Note (kept from the original): instrumenttag is built from the Kepware
    *Address*, while the filter file and instrument tag list use the *Tag Name*.
    Confirm this is intended; it is the only place the two differ.
    """
    out = []
    for row in rows:
        record = dict(config.kepware_to_pi_defaults)
        for header in config.kepware_to_pi_auto_inputs:
            if header == PI_NAME:
                record[header] = naming.pi_tag_name(settings, str(row[TAG_NAME]))
            elif header == PI_POINT_TYPE:
                record[header] = config.pi_data_conversion_map[
                    str(row[DATA_TYPE]).upper()
                ]
            elif header == PI_INSTRUMENT_TAG:
                record[header] = naming.instrument_tag(settings, str(row[ADDRESS]))
            else:
                record[header] = row.get(header)
        out.append({header: record[header] for header in config.kepware_to_pi_headers})
    frame = pd.DataFrame(out, columns=config.kepware_to_pi_headers)
    return frame.sort_values(PI_INSTRUMENT_TAG, kind="stable", ignore_index=True)


def kepware_tags(
    rows: Iterable[Row], settings: TagSettings, config: TDGConfig
) -> pd.DataFrame:
    """Kepware import file, from PI points (document 20701076)."""
    _ = settings
    fixed = {"Respect Data Type": 1, "Client Access": "<R/W or RO>", "Scan Rate": 100}
    out = []
    for row in rows:
        record: dict[str, Any] = {}
        for header in config.kepware_export_headers:
            if header == TAG_NAME:
                record[header] = row[PI_NAME]
            elif header == ADDRESS:
                record[header] = row[PI_INSTRUMENT_TAG]
            elif header == DATA_TYPE:
                record[header] = config.kepware_data_conversion_map[
                    str(row[PI_POINT_TYPE]).upper()
                ]
            elif header in fixed:
                record[header] = fixed[header]
            else:
                record[header] = row.get(header)
        out.append(record)
    frame = pd.DataFrame(out, columns=config.kepware_export_headers)
    return frame.sort_values(ADDRESS, kind="stable", ignore_index=True)


Generator = Callable[[Iterable[Row], TagSettings, TDGConfig], pd.DataFrame]

GENERATORS: dict[DocumentKind, Generator] = {
    DocumentKind.FILTER_FILE: filter_file,
    DocumentKind.PI_ATTRIBUTES: pi_attributes,
    DocumentKind.INSTRUMENT_TAGS: instrument_tags,
    DocumentKind.PI_TAGS: pi_tags,
    DocumentKind.KEPWARE_TAGS: kepware_tags,
}

# Columns each document reads from its source rows.
REQUIRED_COLUMNS: dict[DocumentKind, set[str]] = {
    DocumentKind.FILTER_FILE: {TAG_NAME},
    DocumentKind.PI_ATTRIBUTES: {TAG_NAME},
    DocumentKind.INSTRUMENT_TAGS: {TAG_NAME},
    DocumentKind.PI_TAGS: {TAG_NAME, DATA_TYPE, ADDRESS},
    DocumentKind.KEPWARE_TAGS: {PI_NAME, PI_INSTRUMENT_TAG, PI_POINT_TYPE},
}


def validate_input(
    frame: pd.DataFrame,
    file_type: TagFileType,
    documents: list[DocumentKind],
    config: TDGConfig,
) -> list[ReportIssue]:
    """
    Every problem with the input file, found before anything is generated.
    The old code discovered these one KeyError at a time, half way through.
    """
    issues: list[ReportIssue] = []
    if frame.empty:
        return [ReportIssue("Empty input", "The input file has no rows.")]

    # For PI input, only the first document reads the file; the rest read the
    # Kepware rows it produces, which always have the needed columns.
    direct = documents[:1] if file_type == TagFileType.PI_TAGS else documents
    needed = set().union(*(REQUIRED_COLUMNS[d] for d in direct)) if direct else set()
    missing = sorted(needed - set(frame.columns))
    if missing:
        issues.append(
            ReportIssue(
                "Missing columns",
                f"The {file_type.value} file is missing: {', '.join(missing)}. "
                "Check that the right file type is selected.",
            )
        )
        return issues

    key_column = PI_NAME if file_type == TagFileType.PI_TAGS else TAG_NAME
    blank = frame[key_column].astype(str).str.strip() == ""
    if blank.any():
        issues.append(
            ReportIssue(
                "Blank tag names", f"{int(blank.sum())} row(s) have no {key_column}."
            )
        )
    dupes = frame.loc[~blank, key_column].duplicated()
    if dupes.any():
        names = ", ".join(frame.loc[~blank, key_column][dupes].astype(str).head(5))
        issues.append(
            ReportIssue(
                "Duplicate tag names", f"{int(dupes.sum())} duplicate(s), e.g. {names}."
            )
        )

    def unknown(column: str, mapping: dict[str, str]) -> None:
        values = set(frame[column].astype(str).str.upper()) - set(mapping)
        if values:
            issues.append(
                ReportIssue(
                    "Unknown data types",
                    f"{column} values with no conversion in the config: "
                    + ", ".join(sorted(values)),
                )
            )

    if DocumentKind.PI_TAGS in documents:
        unknown(DATA_TYPE, config.pi_data_conversion_map)
    if DocumentKind.KEPWARE_TAGS in documents:
        unknown(PI_POINT_TYPE, config.kepware_data_conversion_map)
    return issues
