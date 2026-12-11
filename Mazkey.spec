# -*- mode: python ; coding: utf-8 -*-

import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

spec_root = Path(SPECPATH)
is_windows = sys.platform.startswith("win")

datas = [
    (str(spec_root / "locales"), "locales"),
]
datas += collect_data_files("pynput")

hiddenimports = [
    "PySide6.QtCore",
    "PySide6.QtGui",
    "PySide6.QtWidgets",
    "pynput.keyboard",
    "pynput.mouse",
]
hiddenimports += collect_submodules("pynput._util")
if is_windows:
    hiddenimports += collect_submodules("pynput.keyboard._win32")
    hiddenimports += collect_submodules("pynput.mouse._win32")
else:
    hiddenimports += collect_submodules("pynput.keyboard._xorg")
    hiddenimports += collect_submodules("pynput.mouse._xorg")

a = Analysis(
    [str(spec_root / "main_qt.py")],
    pathex=[str(spec_root)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["main"],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Mazkey",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=not is_windows,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(spec_root / "mazkey.ico") if (spec_root / "mazkey.ico").exists() else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="Mazkey",
)