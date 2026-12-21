# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
Build the one-file M-WAVE executable with ``flet pack``.

    uv run poe build-exe          (or: uv run python setup/build_exe.py)

Output: dist/m-wave.exe on Windows. The exe creates logs/ and reports/ next to
itself at runtime.

Why ``flet pack`` and not a hand-written PyInstaller spec (the old wave.spec)?
A Flet app has two halves: our Python code and the Flet desktop CLIENT (the
Flutter program that draws the window). ``flet pack`` runs PyInstaller for us
AND puts the client inside the exe, so the exe never needs to download it.
Everything M-WAVE-specific is in the lists below.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PACKAGE_DIR = PROJECT_ROOT / "src" / "m_wave"
ASSETS_DIR = PACKAGE_DIR / "assets"
ICON_PATH = (ASSETS_DIR / "images" / "logo.ico").resolve()

# Too big to put inside the exe; shipped next to it in extras/ instead.
EXCLUDED_ASSETS = {"mtl_process_demo.mp4"}

# Raw PyInstaller options that flet pack passes straight through.
PYINSTALLER_OPTIONS = [
    "--collect-data=datacompy",  # datacompy reads template files at runtime
    "--copy-metadata=m-wave",  # so the About box shows the real version
    "--collect-submodules=m_wave",  # every WavePack, even if imported lazily
    "--exclude-module=pytest",
    "--exclude-module=matplotlib",
    "--exclude-module=IPython",
]


def asset_arguments() -> list[str]:
    """One --add-data per bundled file, keeping the assets/ folder layout."""
    arguments = []
    for path in sorted(ASSETS_DIR.rglob("*")):
        if path.is_file() and path.name not in EXCLUDED_ASSETS:
            destination = Path("assets") / path.parent.relative_to(ASSETS_DIR)
            arguments += ["--add-data", f"{path}{os.pathsep}{destination}"]
    return arguments


def main() -> int:
    command = [
        "flet",
        "pack",
        "-D",
        str(PACKAGE_DIR / "__main__.py"),
        "--name",
        "m-wave",
        "--icon",
        str(ICON_PATH),
        "--product-name",
        "M-WAVE",
        "--yes",
        *asset_arguments(),
        # "=" attaches an option that starts with "-" (see flet pack --help).
        *(f"--pyinstaller-build-args={option}" for option in PYINSTALLER_OPTIONS),
    ]
    print("Running:", " ".join(command))
    return subprocess.call(command, cwd=PROJECT_ROOT)


if __name__ == "__main__":
    sys.exit(main())
