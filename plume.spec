# -*- mode: python ; coding: utf-8 -*-
#
# PyInstaller spec for Plume.
#
# Build (from this folder, on Windows):
#     pip install pyinstaller
#     pyinstaller plume.spec
#
# The result is dist\Plume.exe. On first run the frozen executable writes its
# configuration to %LOCALAPPDATA%\Plume, not the temporary extraction folder.

import os
from PyInstaller.utils.hooks import collect_data_files

block_cipher = None

# CustomTkinter ships theme JSON and assets that must be bundled.
ctk_datas = collect_data_files("customtkinter")

# Bundle the icon alongside the executable too (handy for shortcuts).
icon_datas = [
    (os.path.join("icon", "icon-96.ico"), "icon"),
    (os.path.join("icon", "icon-96.png"), "icon"),
]

# Tray support (v1.16) must be bundled: a build without pystray would
# silently ship an exe with no tray icon (v1.90), so stop with a clear error
# instead. pystray picks its Windows backend at run time, so PyInstaller
# cannot see pystray._win32 on its own and it is named explicitly.
try:
    import pystray  # noqa: F401
    import PIL  # noqa: F401
except ImportError as exc:
    raise SystemExit(
        "plume.spec: pystray and Pillow must be installed to build Plume "
        "(pip install pystray pillow). Import failed: {}".format(exc)
    )

hiddenimports = ["customtkinter", "pystray", "pystray._win32", "PIL", "docx", "lxml", "lxml.etree", "lxml._elementpath"]

# Word (.docx) import and export (v1.97): bundle python-docx and its template
# XML files in the frozen executable, and stop clearly if it is not installed.
try:
    import docx  # noqa: F401
except ImportError as exc:
    raise SystemExit(
        "plume.spec: python-docx must be installed to build Plume "
        "(pip install python-docx). Import failed: {}".format(exc)
    )

docx_datas = collect_data_files("docx")

a = Analysis(
    ["plume.py"],
    pathex=[],
    binaries=[],
    datas=ctk_datas + icon_datas + docx_datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="Plume",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,                    # windowed app, no console
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=os.path.join("icon", "icon-96.ico"),
)
