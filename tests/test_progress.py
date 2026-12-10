# Gelişim analizi (pubg/progress.py): maç profili, ölçüler, odaklar, oyun planı, önbellek
import json

import pytest

from pubg_izleyici.pubg import progress
from pubg_izleyici.pubg.replay import _ts


# ---------------- Bir maçın profili ----------------
@pytest.mark.parametrize('info, expected', [
    ({'damageTypeCategory': 'Damage_Gun', 'distance': 2500}, ('close', 25)),
    ({'damageTypeCategory': 'Damage_Gun', 'distance': 8000}, ('mid', 80)),
    ({'damageTypeCategory': 'Damage_Gun', 'distance': 20000}, ('long', 200)),
    ({'damageTypeCategory': 'Damage_BlueZone'}, ('zone', 0)),
    ({'damageTypeCategory': 'Damage_Explosion_RedZone'}, ('redzone', 0)),
    ({'damageTypeCategory': 'Damage_Explosion_Grenade', 'distance': 1000}, ('explosive', 10)),
    ({'damageTypeCategory': 'Damage_VehicleHit'}, ('vehicle', 0)),
    ({'damageTypeCategory': 'Damage_Melee', 'distance': 150}, ('melee', 2)),
    ({'damageTypeCategory': 'Damage_Groggy'}, ('bleed', 0)),
    ({'damageTypeCategory': None, 'distance': None}, ('other', 0)),
    ({}, ('other', 0)),
])
def test_death_cause(info, expected):
    assert progress._death_cause(info) == expected


def test_fight_stats(events):
    t0 = _ts(events[0]['_D'])
    fw = progress.fight_stats(events, 'account.me', 1, t0)
    assert fw == [{'a': 130, 'b': 132, 'init': True, 'res': 'won'},    # ilk vuruş benim, rakibi devirdim
                  {'a': 600, 'b': 605, 'init': False, 'res': 'lost'}]  # önce vuruldum, devrildim


def test_fight_stats_ignores_team_damage(events):
    t0 = _ts(events[0]['_D'])
    for e in events:  # Dusman1'i takım arkadaşı yap: ona verilen hasar çatışma sayılmaz
        for f in ('victim', 'killer', 'attacker'):
            if (e.get(f) or {}).get('accountId') == 'account.e1':
                e[f]['teamId'] = 1
    fw = progress.fight_stats(events, 'account.me', 1, t0)
    assert len(fw) == 1 and fw[0]['a'] == 600


def test_match_profile(events, match):
    p = progress.match_profile(match, events)
    assert p['v'] == progress.PV and p['id'] == 'match-erangel-1' and p['aid'] == 'account.me'
    assert (p['rank'], p['kills'], p['dmg'], p['knocks']) == (12, 1, 130, 1)
    assert (p['fired'], p['hits'], p['hs']) == (25, 3, 2)
    assert (p['landing'], p['landName'], p['enemiesNear']) == (90, 'Pochinki', 1)
    assert (p['alive'], p['dur'], p['dmgTaken'], p['blueDmg'], p['heals']) == (620, 1500, 115, 20, 1)
    # ölüm sebebi: devirme vuruşu (25 m, yakın), bitiren değil
    assert p['death'] == {'t': 620, 'cause': 'close', 'd': 25, 'by': 'Dusman2', 'phase': 'mid', 'w': 'AKM'}
    assert (p['fights'], p['init'], p['won'], p['lost']) == (2, 1, 1, 1)
    assert (p['first'], p['firstInit'], p['firstT']) == ('won', True, 130)
    assert p['weapons'] == [{'w': 'M416', 'hits': 2, 'dmg': 70, 'hs': 1}, {'w': 'Kar98k', 'hits': 1, 'dmg': 60, 'hs': 1}]
    assert p['perf'] is None
    json.dumps(p)


def test_match_profile_death_without_knock(events, match):
    for e in events:
        if e['_T'] == 'LogPlayerKillV2' and e['victim']['accountId'] == 'account.me':
            # devrilmeden ölünce PUBG boş devirme kaydı gönderir: öldüren vuruş kullanılmalı
            e['dBNODamageInfo'] = {'damageTypeCategory': 'Damage_None', 'damageCauserName': 'None', 'distance': 0}
            e['killerDamageInfo'] = {'damageTypeCategory': 'Damage_Gun', 'damageCauserName': 'WeapKar98k_C', 'distance': 25000}
            del e['dBNOMaker']
    d = progress.match_profile(match, events)['death']
    assert (d['cause'], d['d'], d['w'], d['by']) == ('long', 250, 'Kar98k', 'Dusman2')


def test_match_profile_death_phases(events, match):
    kill = next(e for e in events if e['_T'] == 'LogPlayerKillV2' and e['victim']['accountId'] == 'account.me')
    kill['_D'] = '2026-12-01T20:03:00.000Z'  # inişten 90 sn sonra
    assert progress.match_profile(match, events)['death']['phase'] == 'early'
    kill['_D'] = '2026-12-01T20:20:00.000Z'
    assert progress.match_profile(dict(match, rank=5), events)['death']['phase'] == 'late'


@pytest.mark.parametrize('m, ok', [
    ({'tel': 'u', 'map': 'Baltic_Main', 'mode': 'squad-fpp'}, True),
    ({'tel': None, 'map': 'Baltic_Main', 'mode': 'squad-fpp'}, False),
    ({'tel': 'u', 'map': 'Range_Main', 'mode': 'squad-fpp'}, False),
    ({'tel': 'u', 'map': 'Unknown_Main', 'mode': 'squad-fpp'}, False),
    ({'tel': 'u', 'map': 'Baltic_Main', 'mode': 'tdm'}, False),
])
def test_usable(m, ok):
    assert bool(progress._usable(m)) is ok


# ---------------- Ölçüler ----------------
def test_metric_values(make_profile):
    ps = [make_profile(i) for i in range(10)]
    v = progress._metric_values(ps)
    assert v['rank'] == 20 and v['top10'] == 0 and v['dmg'] == 150 and v['kills'] == 1
    assert v['acc'] == 22 and v['hsPct'] == 18 and v['early'] == 0
    assert v['firstWin'] == 100 and v['fightWin'] == 50 and v['init'] == 67
    assert v['ratio'] == 0.94 and v['alive'] == 15.0


def test_metric_values_need_enough_samples(make_profile):
    v = progress._metric_values([make_profile(i) for i in range(4)])
    # maç başı ölçüler en az 5 maç, çatışma ölçüleri yeterli çatışma ister; isabet ölçüleri mermi/isabet sayısına bakar
    assert all(v[k] is None for k in ('rank', 'top10', 'dmg', 'kills', 'early', 'ratio', 'alive', 'firstWin', 'fightWin', 'init'))
    assert v['acc'] == 22 and v['hsPct'] == 18
    v = progress._metric_values([make_profile(i, fired=10, hits=2) for i in range(6)])
    assert v['acc'] is None and v['hsPct'] is None  # 200 mermi / 40 isabet yok
    assert v['rank'] == 20
    assert progress._metric_values([]) == {k[0]: None for k in progress.METRICS}


def test_gap_and_goal():
    assert progress._gap('acc', 10) == 0.5
    assert progress._gap('acc', 25) == 0
    assert progress._gap('rank', 24) == 1.0  # düşük iyi; en fazla 1
    assert progress._gap('rank', 6) == 0
    assert progress._gap('acc', None) == 0
    assert progress._goal('acc', 10) == 'İsabet oranı: %10 → %15'
    assert progress._goal('acc', 18) == 'İsabet oranı: %18 → %20'  # hedefi aşmaz
    assert progress._goal('rank', 20) == 'Ortalama sıra: #20 → #18'
    assert progress._goal('dmg', 120) == 'Maç başı hasar: 120 → 150'
    assert progress._goal('ratio', 0.8) == 'Verilen / alınan hasar: 0.8x → 0.95x'
    assert progress._goal('acc', None) == ''


@pytest.mark.parametrize('v, unit, s', [(None, '%', '—'), (12, '%', '%12'), (3, '#', '#3'), (1.2, 'x', '1.2x'),
                                        (15.5, 'dk', '15.5 dk'), (200, '', '200')])
def test_fmt_val(v, unit, s):
    assert progress.fmt_val(v, unit) == s


def test_sessions_split_by_two_hours(make_profile):
    ps = [make_profile(0, date='2026-12-01T20:00:00Z'), make_profile(1, date='2026-12-01T21:30:00Z'),
          make_profile(2, date='2026-12-01T23:20:00Z'), make_profile(3, date='2026-12-02T02:00:00Z')]
    ses = progress.sessions(list(reversed(ps)))
    assert [[p['id'] for p in s['ps']] for s in ses] == [['m0', 'm1', 'm2'], ['m3']]


def test_top_weapon(make_profile):
    ws = progress._top_weapon([make_profile(i) for i in range(3)])
    assert ws[0] == {'w': 'M416', 'hits': 45, 'dmg': 330, 'hs': 6, 'n': 3}
    assert ws[1]['w'] == 'Kar98k'


# ---------------- Analiz ----------------
def _sorted(ps):
    return sorted(ps, key=lambda p: p['date'], reverse=True)


def test_analysis_balanced_player(make_profile):
    an = progress.progress_analysis('Benim', _sorted([make_profile(i, dmgTaken=100) for i in range(20)]))
    assert an['name'] == 'Benim' and an['n'] == 20 and (an['recentN'], an['olderN']) == (10, 10)
    keys = [f['key'] for f in an['focus']]
    assert keys == ['top10', 'kills', 'alive']
    assert 'rank' not in keys  # ilk 10 ile aynı konu
    f = an['focus'][0]
    assert f['goal'] == 'İlk 10 oranı: %0 → %5' and f['steps'] and f['gap'] == 0.6
    assert any(s.startswith('İsabet oranı: %22') for s in an['strengths'])
    assert any(s.startswith('Erken ölüm') for s in an['strengths'])
    m = {x['key']: x for x in an['metrics']}
    assert m['dmg']['trend'] == 'flat' and m['dmg']['cur'] == m['dmg']['prev'] == 150
    assert an['causes'] == [{'k': 'mid', 'name': 'Orta mesafe (30–150 m)', 'n': 20, 'pct': 100}]
    assert an['killers'] == [{'w': 'AKM', 'n': 20}]
    assert an['weapons'][0] == {'w': 'M416', 'n': 20, 'dmg': 2200, 'hits': 300, 'hsPct': 13}
    assert len(an['series']) == 20 and an['series'][-1]['id'] == 'm19'  # eskiden yeniye
    assert len(an['sessions']) == 8
    g = an['guide']
    assert g['summary'].startswith('Genel tablo dengeli')
    assert [s['key'] for s in g['sections']] == ['gun', 'ses']  # konum ve ilk çatışma iyi: o bölümler yok
    assert g['week'] == [f['goal'] for f in an['focus'][:2]]
    json.dumps(an, ensure_ascii=False)


def test_analysis_trend_up_and_down(make_profile):
    ps = [make_profile(i, dmg=300 if i >= 10 else 150, rank=8 if i >= 10 else 20) for i in range(20)]
    m = {x['key']: x for x in progress.progress_analysis('Benim', _sorted(ps))['metrics']}
    assert m['dmg']['cur'] == 300 and m['dmg']['prev'] == 150 and m['dmg']['trend'] == 'up'
    assert m['rank']['trend'] == 'up'  # sıra düştü: iyileşme
    ps = [make_profile(i, kills=0 if i >= 10 else 2) for i in range(20)]
    m = {x['key']: x for x in progress.progress_analysis('Benim', _sorted(ps))['metrics']}
    assert m['kills']['trend'] == 'down'


def test_analysis_few_matches_no_comparison(make_profile):
    an = progress.progress_analysis('Benim', _sorted([make_profile(i) for i in range(8)]))
    assert (an['recentN'], an['olderN']) == (8, 0)
    assert all(m['trend'] is None and m['prev'] is None for m in an['metrics'])


def test_analysis_hot_drops_and_close_deaths(make_profile):
    early = {'t': 150, 'cause': 'close', 'd': 10, 'by': 'X', 'phase': 'early', 'w': 'UMP45'}
    ps = [make_profile(i, landName='Hot Drop', death=early, rank=60, dmg=40, dmgTaken=120, first='lost', init=0, won=0,
                       lost=1, fights=1) for i in range(10)]
    ps += [make_profile(10 + i, landName='Quiet Farm', rank=8) for i in range(6)]
    an = progress.progress_analysis('Benim', _sorted(ps))
    keys = [f['key'] for f in an['focus']]
    assert 'early' in keys
    early_focus = next(f for f in an['focus'] if f['key'] == 'early')
    assert 'Hot Drop (10)' in early_focus['why']
    g = an['guide']
    secs = {s['key']: s for s in g['sections']}
    assert {'land', 'close', 'pos', 'first'} <= set(secs)
    land_tips = ' '.join(secs['land']['tips'])
    assert 'Hot Drop (10 erken ölüm)' in land_tips and 'Quiet Farm (ort. #8)' in land_tips
    assert 'UMP45' in secs['close']['why']
    assert 'Sorun nişan değil' in g['summary']
    assert an['causes'][0]['k'] == 'close' and an['causes'][0]['pct'] == 62


def test_analysis_poor_aim_summary(make_profile):
    an = progress.progress_analysis('Benim', _sorted([make_profile(i, hits=6, hs=1) for i in range(20)]))
    assert an['guide']['summary'].startswith('Önce nişan: isabet oranın %6')
    assert an['focus'][0]['key'] == 'acc'
    assert 'M416' in an['focus'][0]['steps'][0]  # en çok hasar verdiğin silahla çalış


# ---------------- Toplama ve önbellek ----------------
def test_progress_collect_caches_profiles(fake_api, isolated):
    fake_api['ids'] = ['m1', 'm2', 'range']
    fake_api['maps'] = {'range': 'Range_Main'}
    nm, ps = progress.progress_collect('key')
    assert nm == 'Benim' and sorted(p['id'] for p in ps) == ['m1', 'm2']
    assert fake_api['calls']['tel'] == 2
    assert json.loads((isolated['gelisim'] / 'range.json').read_text())['skip'] is True
    # ısı haritası aynı telemetriyi tekrar indirmesin: önbelleğe yazıldı
    assert sorted(p.name for p in isolated['isi'].iterdir()) == ['m1.json', 'm2.json']
    progress.progress_collect('key')
    assert fake_api['calls']['tel'] == 2 and fake_api['calls']['summary'] == 3


def test_progress_collect_recomputes_old_versions(fake_api, isolated):
    fake_api['ids'] = ['m1']
    isolated['gelisim'].mkdir()
    (isolated['gelisim'] / 'm1.json').write_text(json.dumps({'v': progress.PV - 1, 'id': 'm1', 'aid': 'account.me'}))
    (isolated['gelisim'] / 'other.json').write_text(json.dumps({'v': progress.PV, 'id': 'other', 'aid': 'account.x',
                                                                'date': '2026-12-01T00:00:00Z'}))
    (isolated['gelisim'] / 'broken.json').write_text('{bozuk')
    _, ps = progress.progress_collect('key')
    assert [p['id'] for p in ps] == ['m1'] and ps[0]['v'] == progress.PV  # başka hesabın profili karışmaz
    assert fake_api['calls']['tel'] == 1


def test_build_progress_end_to_end(fake_api, isolated):
    fake_api['ids'] = ['m1', 'm2', 'm3']
    an, out = progress.build_progress('key')
    assert an['n'] == 3
    html = open(out, encoding='utf-8').read()
    assert '__DATA__' not in html and '"name":"Benim"' in html
    assert progress.load_last() == json.loads(json.dumps(an))


def test_build_progress_needs_three_matches(fake_api):
    fake_api['ids'] = ['m1', 'm2']
    with pytest.raises(ValueError, match='en az 3 maç'):
        progress.build_progress('key')
    assert progress.load_last() is None
