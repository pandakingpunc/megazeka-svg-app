# PyInstaller tanımı: tek klasör (onedir) Windows paketi.
#   .venv/Scripts/pyinstaller --noconfirm paket/megazeka-svg.spec
# Çıktı: dist/MegazekaSVG/MegazekaSVG.exe (+ _internal/). Modeller pakete girmez; ilk açılışta indirilir.
import os

from PyInstaller.utils.hooks import collect_dynamic_libs

binaries = collect_dynamic_libs("resvg_py")

# Arayüz yalnız QtCore/QtGui/QtWidgets kullanıyor; ağır Qt modüllerini dışarıda bırak.
QT_DISI = [
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick", "PySide6.QtWebChannel",
    "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuick3D", "PySide6.QtQuickWidgets", "PySide6.Qt3DCore",
    "PySide6.QtMultimedia", "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.QtPdf",
    "PySide6.QtPdfWidgets", "PySide6.QtSql", "PySide6.QtTest", "PySide6.QtDesigner", "PySide6.QtBluetooth",
    "PySide6.QtPositioning", "PySide6.QtLocation", "PySide6.QtSensors", "PySide6.QtSerialPort",
    "PySide6.QtGraphs", "PySide6.QtSpatialAudio", "PySide6.QtTextToSpeech", "PySide6.QtVirtualKeyboard",
]

a = Analysis(
    ["giris.py"],
    pathex=[os.path.join(SPECPATH, "..")],  # cwd ne olursa olsun repo kökü (dikte-app SPECPATH dersi)
    binaries=binaries,
    datas=[],
    hiddenimports=["megazeka_svg_app.arayuz", "resvg_py"],
    excludes=QT_DISI + ["tkinter", "matplotlib", "torch", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="MegazekaSVG",
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="MegazekaSVG")
