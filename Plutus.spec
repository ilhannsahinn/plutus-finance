# -*- mode: python ; coding: utf-8 -*-
import os
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

datas = [
    ('app_icon.ico', '.'),
]
if os.path.exists(os.path.join('app_data', 'bist100_temettu.json')):
    datas.append((os.path.join('app_data', 'bist100_temettu.json'), 'app_data'))
login_assets_dir = os.path.join('assets', 'login')
if os.path.isdir(login_assets_dir):
    for fname in sorted(os.listdir(login_assets_dir)):
        fpath = os.path.join(login_assets_dir, fname)
        if os.path.isfile(fpath) and fname.lower().endswith(('.jpg', '.jpeg', '.png', '.webp')):
            datas.append((fpath, os.path.join('assets', 'login')))

# Bundle TLS root certs & plotly assets for single-file frozen HTTPS & charting
datas += collect_data_files('certifi')
datas += collect_data_files('plotly')
try:
    datas += collect_data_files('curl_cffi')
except Exception:
    pass

hiddenimports = (
    collect_submodules('core')
    + collect_submodules('ui')
    + [
        'openpyxl',
        'openpyxl.styles',
        'openpyxl.cell._writer',
        'reportlab.pdfbase.ttfonts',
        'reportlab.platypus',
        'reportlab.graphics.barcode',
        'yfinance',
        'yfinance.live',
        'yfinance.pricing_pb2',
        'websockets',
        'websockets.sync',
        'websockets.sync.client',
        'google.protobuf',
        'google.protobuf.json_format',
        'curl_cffi',
        'curl_cffi.requests',
        'certifi',
        'sqlite3',
        'xml.etree.ElementTree',
        'PyQt5.QtWebEngineWidgets',
        'PyQt5.QtWebEngineCore',
        'PyQt5.QtWebChannel',
        'PyQt5.QtNetwork',
        'PyQt5.QtPrintSupport',
        'PyQt5.sip',
        'matplotlib.backends.backend_qt5agg',
        'matplotlib.backends.backend_agg',
        'plotly.graph_objects',
        'plotly.subplots',
    ]
)

a = Analysis(
    ['main_gui.py'],
    pathex=['.'],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter', 'pytest', 'IPython', 'PySide6', 'PyQt6', 'google.generativeai'],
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
    name='Plutus',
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
    icon=['app_icon.ico'],
)
