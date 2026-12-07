# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller specification for the TEKA EYE Windows host.

Windowed, one-dir build of host/main.py named TEKA_EYE. Build from the
repository root with:

    pyinstaller --clean --noconfirm packaging/teka_eye.spec \
        --distpath dist --workpath build

Result: dist/TEKA_EYE/ containing TEKA_EYE.exe and its support files.
"""

import os

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
ENTRY_POINT = os.path.join(ROOT, "host", "main.py")
ASSETS_DIR = os.path.join(ROOT, "assets")

datas = []
if os.path.isdir(ASSETS_DIR):
    datas.append((ASSETS_DIR, "assets"))

# uvicorn and anyio load protocol/loop implementations dynamically, so
# their submodules must be listed explicitly for frozen builds.
hiddenimports = [
    "uvicorn.logging",
    "uvicorn.loops",
    "uvicorn.loops.auto",
    "uvicorn.protocols",
    "uvicorn.protocols.http",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.websockets",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan",
    "uvicorn.lifespan.on",
    "anyio._backends._asyncio",
]

a = Analysis(
    [ENTRY_POINT],
    pathex=[ROOT],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="TEKA_EYE",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=os.path.join(ASSETS_DIR, "teka_eye_logo.png") if os.path.isdir(ASSETS_DIR) else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    name="TEKA_EYE",
)
