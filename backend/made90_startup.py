"""Manage the current user's existing MADE90 Startup-folder shortcut."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import sys
import winreg

from comtypes import CoInitialize, CoUninitialize
from comtypes.client import CreateObject


LINK_NAME = 'MADE90 Lighting Studio.lnk'
ENGINE = 'MADE90-Lighting.exe'
APPROVAL_KEY = r'Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\StartupFolder'


def renderer_path():
    root = Path(os.environ['LOCALAPPDATA']) / 'Programs' / 'MADE90 Lighting Studio'
    try:
        record = json.loads((root/'installed.json').read_text(encoding='utf-8-sig'))
        folder = Path(record['path']).resolve()
        if folder.parent == root.resolve() and (folder/ENGINE).is_file():
            return folder/ENGINE
    except (OSError, ValueError, KeyError, TypeError):
        pass
    portable = Path(sys.executable).with_name(ENGINE)
    if getattr(sys, 'frozen', False) and portable.is_file():
        return portable
    return None


def windows_allows_startup():
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, APPROVAL_KEY) as key:
                data, kind = winreg.QueryValueEx(key, LINK_NAME)
        except FileNotFoundError:
            continue
        if kind != winreg.REG_BINARY or not data:
            raise ValueError('无法识别 Windows 启动项状态')
        if data[0] not in (2, 6):
            return False
    return True


@contextmanager
def shortcut_shell():
    # Each WebView bridge call may run on a different thread.
    initialized = False
    try:
        CoInitialize()
        initialized = True
    except OSError as error:
        if error.winerror != -2147417850:  # RPC_E_CHANGED_MODE: already initialized as MTA
            raise
    try:
        yield CreateObject('WScript.Shell', dynamic=True)
    finally:
        if initialized:
            CoUninitialize()


def startup_entry(shell, folder, target, enabled=None):
    link = folder/LINK_NAME
    if enabled is False:
        link.unlink(missing_ok=True)
    if target is None:
        return 'unavailable'
    if enabled is True:
        folder.mkdir(parents=True, exist_ok=True)
        item = shell.CreateShortcut(str(link))
        item.TargetPath = str(target)
        item.Arguments = ''
        item.WorkingDirectory = str(target.parent)
        item.Save()
    if not link.is_file():
        return 'off'
    item = shell.CreateShortcut(str(link))
    if not item.TargetPath or Path(item.TargetPath) != target or item.Arguments:
        return 'repair'
    return 'on' if windows_allows_startup() else 'blocked'


def startup_status(enabled=None):
    if enabled is not None and type(enabled) is not bool:
        raise ValueError('启动开关必须为布尔值')
    with shortcut_shell() as shell:
        folder = Path(shell.SpecialFolders.Item('Startup'))
        return startup_entry(shell, folder, renderer_path(), enabled)
