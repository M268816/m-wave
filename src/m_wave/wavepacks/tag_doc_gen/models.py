# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
Plain data for the Tag Document Generator. No tkinter, no pandas, no I/O.
Findings use the shared ReportIssue, so every PDF lists them the same way.

The request is built on the UI thread from widget VALUES (strings and ints),
then handed to the worker thread. Tk variables never leave the view.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from m_wave.core.reporting.issues import ReportIssue

SITE_CODE = "USJA"


class TagFileType(str, Enum):
    NONE = "Select a file type"
    KEPWARE_TAGS = "Kepware Tags"
    PI_TAGS = "PI Tags (Doc# 20701076)"


class DocGeneratorType(str, Enum):
    NONE = "Select a Generator"
    ALL = "All Documents"
    KEPWARE_TAG_TO_ATTRIBUTE = "Kepware Tags to PI Attributes"
    KEPWARE_TO_FILTER = "Kepware Tags to Filter File"
    KEPWARE_TO_PI_TAGS = "Kepware Tags to PI Tags (20701076)"
    INSTRUMENT_TAGS = "Kepware Tags to Instrument Tags"
    PI_TAGS_TO_KEPWARE_TAGS = "Pi Tags to Kepware Tags"


class DocumentKind(str, Enum):
    """One output file. The value is the file name suffix."""

    FILTER_FILE = "Filter_File"
    PI_ATTRIBUTES = "PI_Attributes"
    INSTRUMENT_TAGS = "Instrument_Tags"
    PI_TAGS = "Pi_Tags"
    KEPWARE_TAGS = "Kepware_Tags"

    @property
    def label(self) -> str:
        return self.value.replace("_", " ")


# Which generators make sense for which input file (drives the GUI combobox).
GENERATORS_FOR_FILE: dict[TagFileType, list[DocGeneratorType]] = {
    TagFileType.NONE: [DocGeneratorType.NONE],
    TagFileType.KEPWARE_TAGS: [
        DocGeneratorType.NONE,
        DocGeneratorType.ALL,
        DocGeneratorType.KEPWARE_TAG_TO_ATTRIBUTE,
        DocGeneratorType.KEPWARE_TO_FILTER,
        DocGeneratorType.INSTRUMENT_TAGS,
        DocGeneratorType.KEPWARE_TO_PI_TAGS,
    ],
    TagFileType.PI_TAGS: [
        DocGeneratorType.NONE,
        DocGeneratorType.ALL,
        DocGeneratorType.PI_TAGS_TO_KEPWARE_TAGS,
    ],
}

# Which documents each choice produces, in the order they are written.
DOCUMENTS_FOR: dict[tuple[TagFileType, DocGeneratorType], list[DocumentKind]] = {
    (TagFileType.KEPWARE_TAGS, DocGeneratorType.ALL): [
        DocumentKind.FILTER_FILE,
        DocumentKind.PI_ATTRIBUTES,
        DocumentKind.INSTRUMENT_TAGS,
        DocumentKind.PI_TAGS,
    ],
    (TagFileType.KEPWARE_TAGS, DocGeneratorType.KEPWARE_TAG_TO_ATTRIBUTE): [
        DocumentKind.PI_ATTRIBUTES
    ],
    (TagFileType.KEPWARE_TAGS, DocGeneratorType.KEPWARE_TO_FILTER): [
        DocumentKind.FILTER_FILE
    ],
    (TagFileType.KEPWARE_TAGS, DocGeneratorType.INSTRUMENT_TAGS): [
        DocumentKind.INSTRUMENT_TAGS
    ],
    (TagFileType.KEPWARE_TAGS, DocGeneratorType.KEPWARE_TO_PI_TAGS): [
        DocumentKind.PI_TAGS
    ],
    # PI input: Kepware tags are made first; the rest are derived from them.
    (TagFileType.PI_TAGS, DocGeneratorType.ALL): [
        DocumentKind.KEPWARE_TAGS,
        DocumentKind.FILTER_FILE,
        DocumentKind.PI_ATTRIBUTES,
        DocumentKind.INSTRUMENT_TAGS,
    ],
    (TagFileType.PI_TAGS, DocGeneratorType.PI_TAGS_TO_KEPWARE_TAGS): [
        DocumentKind.KEPWARE_TAGS
    ],
}


@dataclass(frozen=True)
class TagSettings:
    """The form values that shape every generated name."""

    equipment_code: str
    kepware_channel: str
    kepware_device: str
    department_code: str
    node_id_prefix: str = "ns=2;s="
    tag_prefix_length: int = 15  # shown on the form; not used by any generator yet
    namespace_index: int = 2  # shown on the form; not used by any generator yet
    site_code: str = SITE_CODE

    def problems(self) -> list[ReportIssue]:
        """Everything wrong with the settings, empty when they are usable."""
        issues: list[ReportIssue] = []
        required = {
            "Equipment Code": self.equipment_code,
            "Kepware Channel": self.kepware_channel,
            "Kepware Device": self.kepware_device,
            "Department Code": self.department_code,
            "NodeId Prefix": self.node_id_prefix,
        }
        for label, value in required.items():
            if not value.strip():
                issues.append(ReportIssue("Missing setting", f"{label} is required."))
            elif value != value.strip():
                issues.append(
                    ReportIssue(
                        "Setting has spaces", f"{label} has leading/trailing spaces."
                    )
                )
        return issues

    def as_rows(self) -> list[tuple[str, str]]:
        return [
            ("Site code", self.site_code),
            ("Department code", self.department_code),
            ("Equipment code", self.equipment_code),
            ("Kepware channel", self.kepware_channel),
            ("Kepware device", self.kepware_device),
            ("NodeId prefix", self.node_id_prefix),
        ]


@dataclass(frozen=True)
class TagDocRequest:
    input_path: Path
    file_type: TagFileType
    generator: DocGeneratorType
    settings: TagSettings
    report_name: str = ""

    @property
    def title(self) -> str:
        return self.report_name.strip() or (
            f"{self.settings.kepware_channel}_{self.settings.kepware_device}"
        )

    @property
    def documents(self) -> list[DocumentKind]:
        return DOCUMENTS_FOR.get((self.file_type, self.generator), [])


@dataclass
class GeneratedDocument:
    kind: DocumentKind
    path: Path
    rows: int


@dataclass
class TagDocOutcome:
    """Everything the PDF needs. Built fresh for every run."""

    input_rows: int = 0
    documents: list[GeneratedDocument] = field(default_factory=list)
    issues: list[ReportIssue] = field(default_factory=list)
