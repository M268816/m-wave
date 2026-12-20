# Copyright 2026 Merck KGaA, Darmstadt, Germany and/or its affiliates.
# All rights reserved
# Author: Raymond Comeau, MilliporeSigma Data Systems Technician, Jaffrey NH
# This tool was created with the help of AI.

"""
The composition root: the one place that knows which WavePacks ship.

To add a WavePack, import its ``WAVEPACK`` and add it to INSTALLED_WAVEPACKS.
Nothing else in the app needs to change (see docs/WAVEPACK_PRIMER.md).
"""

from __future__ import annotations

from m_wave.core.app_info import APP_VERSION, CURRENT_USER
from m_wave.core.debug_log import DebugLog
from m_wave.core.paths import APP_PATHS, is_packaged_exe
from m_wave.core.wavepack import WavePackInfo, WavePackRegistry
from m_wave.wavepacks.csv_profile import WAVEPACK as CSV_PROFILE
from m_wave.wavepacks.mtl import WAVEPACK as MTL
from m_wave.wavepacks.tag_doc_gen import WAVEPACK as TAG_DOC_GEN

# The order here is the order on the launcher.
INSTALLED_WAVEPACKS: list[WavePackInfo] = [
    MTL,  # validated
    TAG_DOC_GEN,  # developer only
    CSV_PROFILE,  # developer only: the starter example from the primer
]


def build_registry() -> WavePackRegistry:
    registry = WavePackRegistry()
    for pack in INSTALLED_WAVEPACKS:
        registry.register(pack)
    return registry


def main() -> None:
    """Start M-WAVE. Used by ``python -m m_wave``, the console script and the exe."""
    APP_PATHS.create_writable_folders()
    DebugLog.setup(APP_PATHS.logs_dir, console=not is_packaged_exe())
    debug = DebugLog()
    debug.info("Starting M-WAVE %s for %s", APP_VERSION, CURRENT_USER)

    # Imported here so `import m_wave.app` (tests, tools) never loads flet.
    import flet as ft

    from m_wave.shell.main_window import MainWindow

    async def start_main_window(page: ft.Page) -> None:
        """Flet calls this once the window exists, on its event loop."""
        await MainWindow(page, build_registry(), APP_PATHS).start()

    try:
        # ft.run owns the event loop until the window is closed (Tk: mainloop).
        ft.run(start_main_window, assets_dir=str(APP_PATHS.assets_dir))
    except Exception as error:
        debug.error("Unhandled fatal error", error=error)
        raise
    debug.info("M-WAVE closed normally.")
