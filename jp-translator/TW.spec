# -*- mode: python ; coding: utf-8 -*-

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

# ctranslate2 / sentencepiece はネイティブ DLL を動的に読むため明示的に集める。
binaries = collect_dynamic_libs("ctranslate2") + collect_dynamic_libs("sentencepiece")

# ひらがな変換（pykakasi）の読み辞書を同梱する。
datas = collect_data_files("pykakasi")


a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=["ctranslate2", "ctranslate2._ext", "sentencepiece",
                   "pykakasi", "jaconv", "deprecated", "wrapt"],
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
    name='TW',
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
