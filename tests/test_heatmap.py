# İniş ve ölüm ısı haritası (pubg/heatmap.py) kayıtlı örnek maçla
import json

import pytest

from pubg_izleyici.pubg import heatmap


def test_heat_point_from_saved_match(events, match):
    hp = heatmap.heat_point(match, events)
    assert hp['id'] == 'match-erangel-1' and hp['map'] == 'Baltic_Main'
    assert hp['land'] == [0.5, 0.5, 90]  # Erangel 816000 birim: koordinatlar 0-1
    x, y, t, by, w = hp['death']
    assert (round(x, 4), round(y, 4), t, by, w) == (0.5637, 0.5515, 620, 'Dusman2', 'AKM')
    assert (hp['rank'], hp['kills'], hp['dmg'], hp['dur']) == (12, 1, 130, 1500)
    # 5 silah vuruşunda (verdiğim + aldığım) benim konumum; her 3 noktadan biri tutulur
    assert hp['fights'] == [[0.5002, 0.5], [0.5637, 0.5515]]
    json.dumps(hp)  # önbelleğe yazılabilir olmalı


def test_heat_point_blue_zone_death(events, match):
    for e in events:
        if e['_T'] == 'LogPlayerKillV2' and e['victim']['accountId'] == 'account.me':
            e['finishDamageInfo'] = {'damageTypeCategory': 'Damage_BlueZone', 'damageCauserName': 'None', 'distance': 0}
    assert heatmap.heat_point(match, events)['death'][4] == 'Mavi bölge'


def test_heat_point_survived(events, match):
    events = [e for e in events if not (e['_T'] == 'LogPlayerKillV2' and e['victim']['accountId'] == 'account.me')]
    hp = heatmap.heat_point(match, events)
    assert hp['death'] is None and hp['land'][2] == 90


def _pt(x, y, rank, land_t=60, death_t=None, kills=0, dur=1500):
    return {'land': [x, y, land_t], 'death': None if death_t is None else [x, y, death_t, '', ''], 'rank': rank,
            'kills': kills, 'dur': dur}


def test_heat_areas_groups_landings():
    pts = [
        _pt(0.50, 0.50, 3, death_t=None, kills=4),        # Pochinki: hayatta kaldı, ilk 10
        _pt(0.51, 0.52, 25, death_t=150, kills=0),        # Pochinki: inişten 90 sn sonra öldü (erken)
        _pt(0.10, 0.90, None, death_t=900, kills=1),      # başka bölge, sırası bilinmiyor (50 sayılır)
        {'land': None, 'death': None, 'rank': 1, 'kills': 9, 'dur': 1500},  # inişi olmayan maç sayılmaz
    ]
    areas = heatmap.heat_areas(pts)
    assert len(areas) == 2
    a = next(a for a in areas if a['n'] == 2)
    assert a == {'x': 0.505, 'y': 0.51, 'n': 2, 'rank': 14.0, 'alive': round((1440 + 90) / 2), 'early': 50,
                 'kills': 2.0, 'top10': 50}
    b = next(a for a in areas if a['n'] == 1)
    assert b['rank'] == 50 and b['early'] == 0 and b['alive'] == 840 and b['top10'] == 0


def test_heat_areas_cell_size():
    pts = [_pt(0.05, 0.05, 10), _pt(0.07, 0.05, 10)]
    assert len(heatmap.heat_areas(pts)) == 2  # 0.06'lık hücre sınırının iki yanı
    assert len(heatmap.heat_areas(pts, cell=0.1)) == 1


def test_heat_collect_downloads_once(fake_api, isolated):
    fake_api['ids'] = ['m1', 'm2', 'range']
    fake_api['maps'] = {'range': 'Range_Main'}
    nm, pts = heatmap.heat_collect('key')
    assert nm == 'Benim'
    assert [p['id'] for p in pts] == ['m1', 'm2']
    assert fake_api['calls']['tel'] == 2  # eğitim alanı telemetrisi indirilmez
    assert json.loads((isolated['isi'] / 'range.json').read_text())['skip'] is True
    # ikinci açılış: her şey önbellekten
    nm, pts2 = heatmap.heat_collect('key')
    assert pts2 == pts
    assert fake_api['calls']['tel'] == 2 and fake_api['calls']['summary'] == 3


def test_heat_collect_skips_failed_match(fake_api, monkeypatch):
    fake_api['ids'] = ['ok', 'bad']

    def boom(*a, **k):
        raise OSError('ağ hatası')
    real = heatmap.match_summary
    monkeypatch.setattr(heatmap, 'match_summary', lambda mid, key, aid: boom() if mid == 'bad' else real(mid, key, aid))
    _, pts = heatmap.heat_collect('key')
    assert [p['id'] for p in pts] == ['ok']


def test_build_heatmap_writes_page(fake_api, isolated, monkeypatch, tmp_path):
    monkeypatch.setattr(heatmap, 'map_low', lambda img: str(tmp_path / 'low.jpg'))
    monkeypatch.setattr(heatmap, 'map_tiles', lambda img: (None, 0))
    fake_api['ids'] = ['m1', 'm2']
    out = heatmap.build_heatmap('key')
    html = open(out, encoding='utf-8').read()
    assert '__DATA__' not in html
    data = json.loads(html.split('const D = ', 1)[1].split(';\n', 1)[0])
    assert data['name'] == 'Benim'
    (mp,) = data['maps']
    assert (mp['name'], mp['n'], mp['avgRank'], mp['top10'], mp['km']) == ('Erangel', 2, 12.0, 0, 8.16)
    assert mp['tiles'] is None and len(mp['areas']) == 1 and mp['areas'][0]['n'] == 2


def test_build_heatmap_without_matches(fake_api):
    fake_api['ids'] = []
    with pytest.raises(ValueError):
        heatmap.build_heatmap('key')
