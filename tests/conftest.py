# Testler için ortak hazırlık: kayıtlı örnek maç verisi, geçici veri klasörü, ağ erişimi yok.
import copy
import json
import os
import sys
import tempfile
import types
from pathlib import Path

import pytest

# config.py içe aktarılırken LOCALAPPDATA altında klasör açar ve eski dosyaları siler: testler gerçek klasöre dokunmasın.
os.environ['LOCALAPPDATA'] = tempfile.mkdtemp(prefix='pubg_izleyici_test_')
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

if sys.platform != 'win32':
    # hardware.py ve winutil.py Windows'a özgü (winreg, WinDLL). Windows dışında (geliştirici makinesi) test edilen
    # modüllerin kullandığı birkaç adı veren küçük yerine geçenler yüklenir. GitHub Actions (Windows) gerçeklerini kullanır.
    def _num(v, default=None):
        try:
            return float(v)
        except (TypeError, ValueError):
            return default

    _hw = types.ModuleType('pubg_izleyici.hardware')
    _hw.LIM = {'hot': 92, 'vfull': 10 ** 9, 'cap': 297, 'hz': 0}
    _hw.num = _num
    _wu = types.ModuleType('pubg_izleyici.winutil')
    _wu.INI = os.path.join(os.environ['LOCALAPPDATA'], 'GameUserSettings.ini')
    _wu.read_ini = lambda *a, **k: {}
    sys.modules['pubg_izleyici.hardware'] = _hw
    sys.modules['pubg_izleyici.winutil'] = _wu

from pubg_izleyici.pubg import coach, heatmap, progress, replay  # noqa: E402

DATA_DIR = Path(__file__).parent / 'data'
AID = 'account.me'


def load(name):
    with open(DATA_DIR / name, encoding='utf-8') as f:
        return json.load(f)


_TEL = load('telemetry.json')
_API = load('match_api.json')
_WEAPONS = load('weapons.json')


def _no_network(*a, **k):
    raise AssertionError('Testlerde ağ erişimi yok: ilgili fonksiyonu monkeypatch ile değiştir.')


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """Her test kendi geçici klasörünü kullanır; ağ çağrıları hata verir; silah adları kayıtlı sözlükten gelir."""
    dirs = {k: tmp_path / k for k in ('perf', 'gelisim', 'isi', 'tekrarlar')}
    monkeypatch.setattr(coach, 'PERF', str(dirs['perf']))
    monkeypatch.setattr(progress, 'PROGDIR', str(dirs['gelisim']))
    monkeypatch.setattr(progress, 'LAST', str(dirs['gelisim'] / 'son_analiz.json'))
    monkeypatch.setattr(progress, 'HEATDIR', str(dirs['isi']))
    monkeypatch.setattr(heatmap, 'HEATDIR', str(dirs['isi']))
    monkeypatch.setattr(replay, 'REPLAYS', str(dirs['tekrarlar']))
    monkeypatch.setattr(heatmap, 'REPLAYS', str(dirs['tekrarlar']))
    for mod in (replay, progress, heatmap):
        monkeypatch.setattr(mod, 'http_bytes', _no_network)
    monkeypatch.setattr(replay, 'pubg_get', _no_network)
    monkeypatch.setattr(replay, '_WEAPONS', dict(_WEAPONS))
    return dirs


@pytest.fixture
def events():
    """Kayıtlı örnek maçın telemetrisi (Erangel, squad-fpp): iniş, bir kazanılan ve bir kaybedilen çatışma, ölüm."""
    return copy.deepcopy(_TEL)


@pytest.fixture
def api_match():
    return copy.deepcopy(_API)


@pytest.fixture
def match(monkeypatch, api_match):
    """Örnek maçın özeti, gerçek match_summary ile kayıtlı API yanıtından üretilir."""
    monkeypatch.setattr(replay, 'pubg_get', lambda path, key: api_match)
    m = replay.match_summary('match-erangel-1', 'test-key', AID)
    monkeypatch.setattr(replay, 'pubg_get', _no_network)
    return m


@pytest.fixture
def fake_api(monkeypatch, api_match):
    """recent_matches / match_summary / telemetri indirmesini kayıtlı veriyle taklit eder ve indirmeleri sayar.
    maps: maç kimliği -> harita adı (Range_Main vb. ile atlanan maçlar denenebilir)."""
    calls = {'tel': 0, 'summary': 0}
    state = {'ids': ['match-erangel-1'], 'maps': {}}

    def recent(key, name='', limit=15):
        return AID, 'Benim', state['ids'][:limit]

    def summary(mid, key, aid):
        calls['summary'] += 1
        d = copy.deepcopy(api_match)
        d['data']['id'] = mid
        d['data']['attributes']['mapName'] = state['maps'].get(mid, 'Baltic_Main')
        monkeypatch.setattr(replay, 'pubg_get', lambda path, key: d)
        try:
            m = replay.match_summary(mid, key, aid)
        finally:
            monkeypatch.setattr(replay, 'pubg_get', _no_network)
        return m

    def tel(url, timeout=60, progress=None, headers=None):
        calls['tel'] += 1
        return json.dumps(_TEL).encode()

    for mod in (progress, heatmap):
        monkeypatch.setattr(mod, 'recent_matches', recent)
        monkeypatch.setattr(mod, 'match_summary', summary)
        monkeypatch.setattr(mod, 'http_bytes', tel)
    state['calls'] = calls
    return state


def _profile(i=0, **kw):
    """Gelişim analizi için bir maç profili (match_profile çıktısının biçiminde)."""
    p = {'v': progress.PV, 'id': f'm{i}', 'aid': AID, 'date': f'2026-12-{1 + i // 4:02d}T{12 + (i % 4) * 3:02d}:00:00Z',
         'map': 'Baltic_Main', 'mode': 'squad-fpp', 'type': 'official', 'rank': 20, 'kills': 1, 'dmg': 150, 'knocks': 1,
         'fired': 100, 'hits': 22, 'hs': 4, 'landing': 90, 'landName': 'Pochinki', 'enemiesNear': 1, 'alive': 900,
         'dur': 1500, 'dmgTaken': 160, 'blueDmg': 0, 'heals': 3,
         'death': {'t': 990, 'cause': 'mid', 'd': 80, 'by': 'Dusman', 'phase': 'mid', 'w': 'AKM'},
         'fights': 3, 'init': 2, 'won': 1, 'lost': 1, 'first': 'won', 'firstInit': True, 'firstT': 200,
         'weapons': [{'w': 'M416', 'hits': 15, 'dmg': 110, 'hs': 2}, {'w': 'Kar98k', 'hits': 7, 'dmg': 40, 'hs': 2}],
         'perf': None}
    p.update(kw)
    return p


@pytest.fixture
def make_profile():
    return _profile
