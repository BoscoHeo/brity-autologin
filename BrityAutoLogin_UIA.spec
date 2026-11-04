# -*- mode: python ; coding: utf-8 -*-
a = Analysis(['main.py'], pathex=[], binaries=[], datas=[],
    hiddenimports=['uia_login', 'instance_guard', 'startup_manager', 'update_engine', 'version', 'pywinauto.uia_defines',
        'comtypes.client', 'win32com.client', 'cryptography'],
    hookspath=[], hooksconfig={}, runtime_hooks=[], excludes=[], noarchive=False, optimize=0)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name='BrityAutoLogin',
    debug=False, bootloader_ignore_signals=False, strip=False, upx=True,
    console=False, disable_windowed_traceback=False)
