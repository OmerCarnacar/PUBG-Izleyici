"""Yerel grafik profilleri. Yalnızca mevcut PUBG kalite anahtarları yazılır."""
import json
import re
from pathlib import Path

from .config import DATA
from .recovery import game_open, with_backup
from .storage import atomic_text, write_json
from .winutil import GFX, INI, QL

FILE = Path(DATA) / 'grafik_profilleri.json'
LABELS = {k: label for k, _, label, *_ in GFX}
KEY = re.compile(r'(?m)^(\ufeff?[ \t]*)(sg\.\w+)([ \t]*=[ \t]*)([0-4])([ \t]*)(?=\r?$)')


def machine(hw):
    gpu = max(hw.get('gpus') or [{}], key=lambda g: g.get('vram', 0))
    return ' · '.join([str((hw.get('cpu') or {}).get('name') or 'CPU bilinmiyor'),
                       str(gpu.get('name') or 'GPU bilinmiyor'), f"{hw.get('ram_gb', '?')} GB RAM"])


def presets(hw):
    vram = max((g.get('vram') or 0 for g in hw.get('gpus') or []), default=0)
    values = {k: reco for k, reco, *_ in GFX}
    values['sg.TextureQuality'] = 3 if vram >= 12288 else 2 if vram >= 8192 else 1
    fast = dict(values)
    fast.update({'sg.EffectsQuality': 0, 'sg.AntiAliasingQuality': 1, 'sg.TextureQuality': min(2, values['sg.TextureQuality'])})
    return {'Dengeli': values, 'Performans': fast}


def graphics(text):
    result = {}
    for match in KEY.finditer(text):
        key = match[2]
        if key in LABELS:
            if key in result:
                raise ValueError('Aynı grafik ayarı birden çok kez geçiyor. Dosya değiştirilmedi.')
            result[key] = int(match[4])
    if not result:
        raise ValueError('PUBG kalite ayarları bulunamadı. Oyunu bir kez açıp kapat.')
    return result


def current():
    return graphics(Path(INI).read_bytes().decode('utf8'))


def checked(values):
    if not isinstance(values, dict) or not values or any(
        k not in LABELS or type(v) is not int or v not in QL for k, v in values.items()
    ):
        raise ValueError('Profil geçerli PUBG kalite değerleri içermiyor.')
    return values


def saved():
    if not FILE.exists():
        return {}
    items = json.loads(FILE.read_text('utf8'))
    if not isinstance(items, dict):
        raise ValueError('Profil listesi okunamadı.')
    for item in items.values():
        if not isinstance(item, dict):
            raise ValueError('Bozuk profil.')
        checked(item.get('values'))
    return items


def save(name, hw, values):
    items = saved()
    items[name] = {'hardware': machine(hw), 'values': checked(values)}
    write_json(FILE, items)


def changes(original, target):
    checked(target)
    return [f'{LABELS[k]}   {QL[v]} → {QL[target[k]]}' for k, v in original.items() if k in target and v != target[k]]


def apply_profile(target, expected):
    checked(target)

    def apply():
        source = Path(INI).read_bytes().decode('utf8')
        if graphics(source) != expected or game_open():
            raise RuntimeError('Oyun açıldı veya ayarlar değişti. Profilleri tekrar aç.')
        def replace(m):
            if m[2] not in target:
                return m[0]
            return m[1] + m[2] + m[3] + str(target[m[2]]) + m[5]
        result = KEY.sub(replace, source)
        if result != source:
            with atomic_text(INI) as f:
                f.write(result)
    with_backup(apply)
