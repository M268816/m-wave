# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
Read-only TDG rules, loaded from JSON and validated ONCE.

A bad config fails at load time with a message naming the missing keys,
instead of a KeyError half way through a run.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar

from m_wave.core.paths import APP_PATHS

CONFIG_PATH = APP_PATHS.configs_dir / "tdg_config.json"  # bundled, read-only
INSTRUCTIONS_PATH = APP_PATHS.instructions_dir / "tdg_instructions.txt"


class TDGConfigError(RuntimeError):
    """The TDG configuration file is missing, unreadable or incomplete."""


@dataclass(frozen=True)
class TDGConfig:
    filter_file_headers: list[str]
    tag_to_attribute_headers: list[str]
    kepware_to_pi_headers: list[str]
    kepware_to_pi_defaults: dict[str, Any]
    kepware_to_pi_auto_inputs: list[str]
    pi_data_conversion_map: dict[str, str]
    kepware_data_conversion_map: dict[str, str]
    kepware_export_headers: list[str]

    _KEYS: ClassVar[dict[str, str]] = {
        "filter_file_headers": "FILTER_FILE_HEADERS",
        "tag_to_attribute_headers": "TAG_TO_ATTRIBUTE_HEADERS",
        "kepware_to_pi_headers": "KEPWARE_TO_PI_HEADERS",
        "kepware_to_pi_defaults": "KEPWARE_TO_PI_DEFAULTS",
        "kepware_to_pi_auto_inputs": "KEPWARE_TO_PI_AUTO_INPUTS",
        "pi_data_conversion_map": "PI_DATA_CONVERSION_MAP",
        "kepware_data_conversion_map": "KEPWARE_DATA_CONVERSION_MAP",
        "kepware_export_headers": "KEPWARE_EXPORT_HEADERS",
    }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> TDGConfig:
        missing = [key for key in cls._KEYS.values() if key not in raw]
        if missing:
            raise TDGConfigError(f"TDG config is missing: {', '.join(missing)}")
        config = cls(**{field: raw[key] for field, key in cls._KEYS.items()})

        # Every PI header must come from either a default or an auto input,
        # otherwise building a PI tag row would fail on the first record.
        sources = set(config.kepware_to_pi_defaults) | set(
            config.kepware_to_pi_auto_inputs
        )
        unsourced = [h for h in config.kepware_to_pi_headers if h not in sources]
        if unsourced:
            raise TDGConfigError(
                "KEPWARE_TO_PI_HEADERS has columns with no default or auto input: "
                + ", ".join(unsourced)
            )
        return config


def load_config(path: Path = CONFIG_PATH) -> TDGConfig:
    try:
        with path.open("r", encoding="utf-8") as file:
            raw = json.load(file)
    except (OSError, json.JSONDecodeError) as error:
        raise TDGConfigError(f"Could not read the TDG config at {path}") from error
    if not isinstance(raw, dict):
        raise TDGConfigError(f"The TDG config at {path} must be a JSON object.")
    return TDGConfig.from_dict(raw)
