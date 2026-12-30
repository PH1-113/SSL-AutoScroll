# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller 打包配置 for auto_scroll_gui.py（系统浏览器版）
"""

from PyInstaller.utils.hooks import collect_all

datas, binaries, hiddenimports = collect_all("playwright")

try:
    y_datas, y_binaries, y_hidden = collect_all("yaml")
    datas += y_datas
    binaries += y_binaries
    hiddenimports += y_hidden
except Exception:
    pass

a = Analysis(
    ["auto_scroll_gui.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "matplotlib", "numpy", "PIL", "IPython", "jupyter",
        "PyQt5", "PyQt6", "PySide2", "PySide6", "wx",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="AutoScroll",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)