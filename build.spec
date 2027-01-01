# -*- mode: python ; coding: utf-8 -*-

from PyInstaller.utils.hooks import collect_all

datas, binaries, hiddenimports = collect_all("playwright")

a = Analysis(
    ["auto_scroll_gui.py"],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=[
        "matplotlib", "numpy", "PIL",
        "PyQt5", "PyQt6", "PySide2", "PySide6", "wx",
        "IPython", "jupyter",
    ],
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="AutoScroll",
    console=False,
    upx=False,
)