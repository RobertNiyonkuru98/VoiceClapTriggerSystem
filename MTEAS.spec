# -*- mode: python ; coding: utf-8 -*-
# Run scripts/get_speech_model.py first so the offline speech model is bundled.
from PyInstaller.utils.hooks import collect_dynamic_libs


a = Analysis(
    ['gui\\app.py'],
    pathex=['.'],
    binaries=collect_dynamic_libs('vosk'),
    datas=[('models', 'models')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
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
    name='MTEAS',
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
)
