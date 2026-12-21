# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
Where M-WAVE reads its bundled files and writes its output.

Two kinds of folder:

    Bundled, read-only   assets/ inside the package (configs, images, instructions).
                         In the packaged .exe these live in PyInstaller's
                         temporary extraction folder.
    Writable             reports/, logs/, user_prefs/, user_config/.
                         From source:  <project>/generated/
                         Packaged:     next to the .exe

Importing this module does NOT create any folder. ``main()`` calls
``APP_PATHS.create_writable_folders()`` once at start-up.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

# This file is m-wave/src/m_wave/core/paths.py
_PACKAGE_FOLDER = Path(__file__).resolve().parents[1]  # .../src/m_wave
_PROJECT_FOLDER = Path(__file__).resolve().parents[3]  # .../m-wave


def is_packaged_exe() -> bool:
    """True when running as the PyInstaller-built executable."""
    return bool(getattr(sys, "frozen", False))


@dataclass(frozen=True)
class AppPaths:
    # Bundled, read-only
    assets_dir: Path
    configs_dir: Path
    images_dir: Path
    instructions_dir: Path
    logo_path: Path
    logo_ts_path: Path

    # Large files shipped next to the .exe (not inside it), e.g. the demo video
    extras_dir: Path

    # Writable
    writable_root: Path
    logs_dir: Path
    reports_dir: Path
    user_prefs_dir: Path
    user_config_dir: Path

    @classmethod
    def detect(cls) -> AppPaths:
        """Work out every path for the way the app is running now."""
        if is_packaged_exe():
            resource_root = Path(getattr(sys, "_MEIPASS", "."))
            exe_folder = Path(sys.executable).resolve().parent
            writable_root = exe_folder
            extras_dir = exe_folder / "extras"
        else:
            resource_root = _PACKAGE_FOLDER
            writable_root = _PROJECT_FOLDER / "generated"
            extras_dir = _PACKAGE_FOLDER / "assets" / "extras"

        assets_dir = resource_root / "assets"
        return cls(
            assets_dir=assets_dir,
            configs_dir=assets_dir / "configurations",
            images_dir=assets_dir / "images",
            instructions_dir=assets_dir / "instruction_files",
            logo_path=assets_dir / "images" / "logo.png",
            logo_ts_path=assets_dir / "images" / "logo-transparent.ico",
            extras_dir=extras_dir,
            writable_root=writable_root,
            logs_dir=writable_root / "logs",
            reports_dir=writable_root / "reports",
            user_prefs_dir=writable_root / "user_prefs",
            user_config_dir=writable_root / "user_config",
        )

    def create_writable_folders(self) -> None:
        """Create the writable folders. Safe to call more than once."""
        for folder in (
            self.logs_dir,
            self.reports_dir,
            self.user_prefs_dir,
            self.user_config_dir,
        ):
            folder.mkdir(parents=True, exist_ok=True)


# The one shared instance. Nothing is created on disk until main() asks.
APP_PATHS = AppPaths.detect()
