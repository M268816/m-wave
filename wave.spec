# m-wave.spec — PyInstaller spec file for WAVE one-file executable
#
# Build command:
#   pyinstaller m-wave.spec
#
# Output: dist/m-wave.exe  (one-file, no console window)
# The exe will create logs/ and reports/ folders next to itself at runtime.

import os
from PyInstaller.building.build_main import Analysis, PYZ, EXE
from PyInstaller.utils.hooks import collect_data_files

# ── Paths ──────────────────────────────────────────────────────────────────────
# Assumes the spec file lives at the project root
#   m-wave/
ROOT        = os.path.abspath(".")
SRC_DIR     = os.path.join(ROOT, "src")
PACKAGE_DIR = os.path.join(SRC_DIR, "m_wave")
ASSETS_DIR  = os.path.join(PACKAGE_DIR, "assets")
ICON_PATH   = os.path.join(ASSETS_DIR, "images", "logo.ico")

EXCLUDED_ASSETS = {"mtl_process_demo.mp4"}
ASSET_DATAS = []

for current_dir, _, filenames in os.walk(ASSETS_DIR):
    for filename in filenames:
        if filename.lower() in EXCLUDED_ASSETS:
            continue

        source_path = os.path.join(current_dir, filename)
        relative_dir = os.path.relpath(current_dir, ASSETS_DIR)

        destination_dir = (
            "assets"
            if relative_dir == "."
            else os.path.join("assets", relative_dir)
        )

        ASSET_DATAS.append((source_path, destination_dir))

# ── Analysis ───────────────────────────────────────────────────────────────────
a = Analysis(
    # Entry point
    # package entry point lives at src/m_wave/__main__.py
    [os.path.join(PACKAGE_DIR, "__main__.py")],

    # Tell PyInstaller where to look for imports
    pathex=[SRC_DIR],

    # Binary dependencies (.dll / .so).  Add entries here if needed.
    binaries=[],

    # Static files to bundle into the exe's internal _MEIPASS temp folder.
    # This bundles: src/m_wave/assets into sys._MEIPASS/assets
    # paths.py should resolve as: path(sys._MEIPASS) / "assets"

    # paths.py reads these via get_temp_path() / sys._MEIPASS at runtime.
    # NOTE: ASSET_DATAS must be unpacked (*ASSET_DATAS) — passing it as a
    # single list element nests it inside `datas`, which PyInstaller cannot
    # parse as individual (source, dest) tuples.
    datas=[
        *ASSET_DATAS,
        *collect_data_files("ttkbootstrap"),
        *collect_data_files("datacompy"),
    ],

    # Modules PyInstaller cannot detect automatically (dynamic imports, etc.)
    hiddenimports=[
        # ── tkinter ────────────────────────────────────────────────────────────
        "tkinter",
        "tkinter.ttk",
        "tkinter.messagebox",
        "tkinter.filedialog",
        "tkinter.scrolledtext",

        # ── ttkbootstrap ───────────────────────────────────────────────────────
        "ttkbootstrap",
        "ttkbootstrap.dialogs",
        "ttkbootstrap.constants",
        "ttkbootstrap.style",
        "ttkbootstrap.themes",

        # ── pandas internals ───────────────────────────────────────────────────
        "pandas",
        "pandas._libs.tslibs.base",
        "pandas._libs.tslibs.nattype",
        "pandas._libs.tslibs.np_datetime",
        "pandas._libs.tslibs.timedeltas",
        "pandas._libs.tslibs.timestamps",
        "pandas._libs.tslibs.offsets",
        "pandas._libs.tslibs.period",
        "pandas._libs.tslibs.strptime",
        "pandas._libs.tslibs.vectorized",
        "pandas._libs.window.aggregations",
        "pandas._libs.window.indexers",
        "pandas.core.arrays.string_",
        "pandas.io.formats.style",

        # ── openpyxl  ──────────────────────────────────────────────────────────
        "openpyxl",
        "openpyxl.styles",
        "openpyxl.styles.differential",
        "openpyxl.styles.numbers",
        "openpyxl.utils",
        "openpyxl.utils.dataframe",
        "openpyxl.workbook",
        "openpyxl.reader.excel",
        "openpyxl.writer.excel",
        "openpyxl.chart",
        "openpyxl.chart.label",

        # ── xlwings ────────────────────────────────────────────────────────────
        "xlwings",

        # ── numpy ──────────────────────────────────────────────────────────────
        "numpy",
        "numpy.core._methods",
        "numpy.lib.format",

        # ── the wave package ───────────────────────────────────────────────────
        "m_wave.core",

        "m_wave.core.utils",

        "m_wave.core.config",
        "m_wave.core.config.context",
        "m_wave.core.config.paths",

        "m_wave.core.reporting",
        "m_wave.core.reporting.artifacts",
        "m_wave.core.reporting.debug_log",
        "m_wave.core.reporting.journal",
        "m_wave.core.reporting.notifier",
        "m_wave.core.reporting.reporter",

        "m_wave.core.reporting.pdf",
        "m_wave.core.reporting.pdf.builder",
        "m_wave.core.reporting.pdf.components",
        "m_wave.core.reporting.pdf.report",
        "m_wave.core.reporting.pdf.styles",
        "m_wave.core.reporting.pdf.utils",

        "m_wave.core.ui",
        "m_wave.core.ui.dispatcher",
        "m_wave.core.ui.events",
        "m_wave.core.ui.gui",

        "m_wave.core.wavepack",
        "m_wave.core.wavepack.controller",
        "m_wave.core.wavepack.gui_frame",
        "m_wave.core.wavepack.processor",

        "m_wave.launcher",
        "m_wave.launcher.gui",

        "m_wave.wavepacks",

        "m_wave.wavepacks.example",
        "m_wave.wavepacks.example.controller",
        "m_wave.wavepacks.example.gui_events",
        "m_wave.wavepacks.example.gui",
        "m_wave.wavepacks.example.paths",
        "m_wave.wavepacks.example.pdf_template",
        "m_wave.wavepacks.example.processor",


        "m_wave.wavepacks.mtl",
        "m_wave.wavepacks.mtl.controller",
        "m_wave.wavepacks.mtl.gui",
        "m_wave.wavepacks.mtl.pdf_template",
        "m_wave.wavepacks.mtl.processor",

        "m_wave.wavepacks.mtl.format",
        "m_wave.wavepacks.mtl.format.formatting",
        "m_wave.wavepacks.mtl.format.sorting",

        "m_wave.wavepacks.mtl.operations",
        "m_wave.wavepacks.mtl.operations.append",
        "m_wave.wavepacks.mtl.operations.compare",
        "m_wave.wavepacks.mtl.operations.extract",
        "m_wave.wavepacks.mtl.operations.security",

        "m_wave.wavepacks.mtl.utils",
        "m_wave.wavepacks.mtl.utils.metadata",
        "m_wave.wavepacks.mtl.utils.paths",
        "m_wave.wavepacks.mtl.utils.utils",

    ],

    hookspath=[],
    runtime_hooks=[],

    # Trim the exe by excluding packages you never use
    excludes=[
        "matplotlib",
        "scipy",
        "IPython",
        "notebook",
        "pytest",
        "_pytest",
        "setuptools",
        "pkg_resources",
        "xmlrunner",
    ],

    noarchive=False,
)

# ── PYZ ────────────────────────────────────────────────────────────────────────
pyz = PYZ(a.pure, a.zipped_data)

# ── EXE ────────────────────────────────────────────────────────────────────────
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],

    name="m-wave",

    # ── Appearance ─────────────────────────────────────────────────────────────
    icon=ICON_PATH,

    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],

    console=False,

    disable_windowed_traceback=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

