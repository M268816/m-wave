# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_data_files
from PyInstaller.utils.hooks import collect_submodules
from PyInstaller.utils.hooks import copy_metadata

datas = [('C:/dev/m-wave/src/m_wave/assets/configurations/mtl_config.json', 'assets/configurations'), ('C:/dev/m-wave/src/m_wave/assets/configurations/tdg_config.json', 'assets/configurations'), ('C:/dev/m-wave/src/m_wave/assets/images/logo.ico', 'assets/images'), ('C:/dev/m-wave/src/m_wave/assets/images/logo.png', 'assets/images'), ('C:/dev/m-wave/src/m_wave/assets/instruction_files/csv_profile_instructions.txt', 'assets/instruction_files'), ('C:/dev/m-wave/src/m_wave/assets/instruction_files/mtl_instructions.txt', 'assets/instruction_files'), ('C:/dev/m-wave/src/m_wave/assets/instruction_files/tdg_instructions.txt', 'assets/instruction_files')]
hiddenimports = []
datas += collect_data_files('datacompy')
datas += copy_metadata('m-wave')
hiddenimports += collect_submodules('m_wave')


a = Analysis(
    ['C:/dev/m-wave/src/m_wave/__main__.py'],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['pytest', 'matplotlib', 'IPython'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='m-wave',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    version='C:/Users/Ray/AppData/Local/Temp/088a7e27-8b03-41ab-800a-5d77bce6f444',
    icon=['C:/dev/m-wave/src/m_wave/assets/images/logo.ico'],
)
