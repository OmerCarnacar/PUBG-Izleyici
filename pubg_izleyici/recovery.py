"""Yalnızca Önerilenleri uygula işleminin değiştirdiği değerleri geri al."""
import ctypes
import json
import os
import re
import threading
import winreg
from pathlib import Path

import psutil
from .config import DATA, GAME
from .storage import atomic_text, write_json
from .winutil import INI, powercfg

BACKUP = Path(DATA) / 'son_oneriler.json'
LOCK = threading.Lock()
HKCU = winreg.HKEY_CURRENT_USER
KEYS = {
    'AutoGameModeEnabled': (HKCU, r'Software\Microsoft\GameBar'),
    'GameDVR_Enabled': (HKCU, r'System\GameConfigStore'),
    'AppCaptureEnabled': (HKCU, r'Software\Microsoft\Windows\CurrentVersion\GameDVR'),
    'HwSchMode': (winreg.HKEY_LOCAL_MACHINE, r'SYSTEM\CurrentControlSet\Control\GraphicsDrivers'),
}
for name in ('StickyKeys', 'Keyboard Response', 'ToggleKeys'):
    KEYS[name + ':Flags'] = (HKCU, 'Control Panel\\Accessibility\\' + name)
# SPI_GET, SPI_SET, sayı adedi
INPUTS = {'mouse': (3, 4, 3), 'speed': (0x70, 0x71, 1), 'delay': (0x16, 0x17, 1), 'repeat': (10, 11, 1)}
GUID = r'[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}'


def game_open():
    return any((p.info['name'] or '').lower() == GAME.lower() for p in psutil.process_iter(['name']))


def snapshot():
    result = {}
    for item, (root, path) in KEYS.items():
        try:
            with winreg.OpenKey(root, path) as key:
                result[item] = list(winreg.QueryValueEx(key, item.split(':')[-1]))
        except FileNotFoundError:
            result[item] = None
    for name, (get, _, size) in INPUTS.items():
        values = (ctypes.c_int * size)()
        if not ctypes.windll.user32.SystemParametersInfoW(get, 0, values, 0):
            raise OSError('Giriş ayarları okunamadı')
        result[name] = list(values)
    plan = re.search(GUID, powercfg('/getactivescheme'))
    if not plan:
        raise OSError('Güç planı yedeklenemedi')
    result['plan'] = plan.group()
    if os.path.isfile(INI):
        result['ini'] = Path(INI).read_bytes().decode('utf-8')
    return result


def with_backup(work):
    with LOCK:
        if game_open():
            raise RuntimeError('Önce PUBG’yi kapat.')
        before = snapshot()
        previous = json.loads(BACKUP.read_text('utf8')) if BACKUP.exists() else {}
        write_json(BACKUP, before)
        try:
            return work()
        finally:
            after = snapshot()
            changed = {k: v for k, v in before.items() if after.get(k) != v}
            write_json(BACKUP, changed or previous)


def restore():
    with LOCK:
        if game_open():
            raise RuntimeError('Önce PUBG’yi kapat.')
        if not BACKUP.exists():
            raise RuntimeError('Yedek bulunamadı.')
        saved = json.loads(BACKUP.read_text('utf8'))
        if not saved:
            raise RuntimeError('Geri alınacak değişiklik yok.')
        current = snapshot()
        for item, value in saved.items():
            if current.get(item) == value:
                continue
            if item in KEYS:
                root, path = KEYS[item]
                name = item.split(':')[-1]
                with winreg.CreateKeyEx(root, path, 0, winreg.KEY_SET_VALUE) as key:
                    if value is None:
                        winreg.DeleteValue(key, name)
                    else:
                        winreg.SetValueEx(key, name, 0, value[1], value[0])
            elif item in INPUTS:
                _, action, size = INPUTS[item]
                arg = value[0] if item in ('delay', 'repeat') else 0
                ptr = (ctypes.c_int * size)(*value) if item == 'mouse' else ctypes.c_void_p(value[0]) if item == 'speed' else None
                if not ctypes.windll.user32.SystemParametersInfoW(action, arg, ptr, 3):
                    raise OSError('Giriş ayarı geri yüklenemedi')
            elif item == 'plan' and re.fullmatch(GUID, value):
                powercfg('/setactive', value)
            elif item == 'ini':
                with atomic_text(INI) as f:
                    f.write(value)
        restored = snapshot()
        if any(restored.get(k) != v for k, v in saved.items()):
            raise OSError('Bazı değerler geri yüklenemedi. Yedek korundu.')
        BACKUP.unlink()
