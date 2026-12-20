# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""Read JSON files, and write them so a crash can never leave half a file."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any


class JsonFileError(RuntimeError):
    """A JSON file could not be read or written. The message says which and why."""


def read_json_object(path: Path) -> dict[str, Any]:
    """Read ``path`` and return its top-level JSON object (a dict)."""
    try:
        with path.open("r", encoding="utf-8") as file:
            data = json.load(file)
    except (OSError, json.JSONDecodeError) as error:
        raise JsonFileError(f"Could not read {path}: {error}") from error

    if not isinstance(data, dict):
        raise JsonFileError(f"{path} must contain a JSON object ({{...}}).")
    return data


def write_json_atomic(path: Path, data: dict[str, Any]) -> None:
    """
    Write ``data`` to ``path``. The new content goes to a temporary file next
    to the target first, and only replaces the target once it is complete.
    """
    temp_path: Path | None = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as file:
            temp_path = Path(file.name)
            json.dump(data, file, indent=2, ensure_ascii=False)
            file.write("\n")
            file.flush()
            os.fsync(file.fileno())
        os.replace(temp_path, path)
    except (OSError, TypeError, ValueError) as error:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
        raise JsonFileError(f"Could not save {path}: {error}") from error
