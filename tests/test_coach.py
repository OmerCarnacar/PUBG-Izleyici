# Maç sonu koç raporu (pubg/coach.py) kayıtlı örnek maçla
import datetime

from pubg_izleyici.pubg import coach, replay
from pubg_izleyici.pubg.replay import _ts

T0 = _ts('2026-12-01T20:00:00.000Z')


def report(events, match):
    return coach.coach_report(events, match, replay.replay_data(events, match))


def test_match_summary_from_saved_api(match):
    assert match['id'] == 'match-erangel-1'
    assert match['map'] == 'Baltic_Main' and match['mode'] == 'squad-fpp'
    assert match['tel'].endswith('match-erangel-1.json')
    assert (match['rank'], match['kills'], match['dmg'], match['dur']) == (12, 1, 130.0, 1500)
    assert match['ranks']['account.e2'] == 1


def test_landing_and_shooting(events, match):
    rep = report(events, match)
    assert rep['landing'] == 90
    assert rep['landName'] == 'Pochinki'  # inişten sonra bende görülen ilk bölge adı
    assert rep['enemiesNear'] == 1  # Dusman1 150 m içine indi; Dusman2 o sırada yok, takım arkadaşı sayılmaz
    assert rep['fired'] == 25  # M416 için en büyük sayaç (20) + Kar98k (5)
    assert rep['hits'] == 3 and rep['hs'] == 2
    assert rep['acc'] == 12.0 and rep['hsPct'] == 67
    assert rep['gunDmg'] == 130 and rep['dmg'] == 130
    assert rep['knocks'] == 1
    assert rep['heals'] == 1  # mermi kullanımı sayılmaz


def test_damage_taken_and_death(events, match):
    rep = report(events, match)
    assert rep['dmgTaken'] == 115 and rep['blueDmg'] == 20
    assert rep['alive'] == 620
    d = rep['death']
    assert d['t'] == 620 and d['by'] == 'Dusman2' and d['w'] == 'AKM'
    assert d['d'] == 3  # bitiren vuruşun mesafesi (300 cm)
    assert d['knocked_by'] == 'Dusman2'
    assert d['hs'] is False and d['veh'] is False


def test_fights_and_weapons(events, match):
    rep = report(events, match)
    assert rep['fights'] == [[130, 132], [600, 605]]  # 10 sn içindeki vuruşlar tek çatışma
    assert rep['firstFight'] == 130
    assert [w['w'] for w in rep['weapons']] == ['M416', 'Kar98k']  # hasara göre
    assert rep['weapons'][0] == {'w': 'M416', 'hits': 2, 'dmg': 70.0, 'hs': 1}


def test_tips_without_perf_log(events, match):
    rep = report(events, match)
    assert rep['perf'] is None
    levels = [lvl for lvl, _ in rep['tips']]
    assert levels == ['warn', 'info']
    assert 'Mavi bölgeden 20 hasar' in rep['tips'][0][1]
    assert 'performans kaydı yok' in rep['tips'][1][1]
    assert rep['good'] == []


def _write_perf(dirs, rows):
    dirs['perf'].mkdir(exist_ok=True)
    by_day = {}
    for r in rows:
        by_day.setdefault(datetime.date.fromtimestamp(r[0]).strftime('%Y%m%d'), []).append(r)
    for day, rs in by_day.items():
        with open(dirs['perf'] / f'{day}.csv', 'w', encoding='utf-8') as f:
            for r in rs:
                f.write(','.join('' if x is None else str(x) for x in r) + '\n')


def perf_row(t, fps=140, st=0, ping=30, loss=0, cpu_t=70):
    # ts, fps, low1, st, ftmax, cpu_t, cpu, core, gpu_t, gpu, ping, loss, bound
    return [T0 + t, fps, fps * 0.7, st, 12, cpu_t, 50, 80, 65, 90, ping, loss, 'gpu']


def test_perf_rows_reads_window(isolated):
    _write_perf(isolated, [perf_row(t) for t in range(0, 100)] + [[T0 + 5, 'bozuk']])
    rows = coach.perf_rows(T0 + 10, T0 + 19)
    assert [round(r['ts'] - T0) for r in rows] == list(range(10, 20))
    assert rows[0]['fps'] == 140.0 and rows[0]['bound'] == 'gpu'


def test_perf_matched_to_fights_and_death(isolated, events, match):
    rows = []
    for t in range(0, 700, 2):
        if 590 <= t <= 620:  # son çatışma ve ölümden önceki 15 sn: düşük FPS, takılma, ping sıçraması
            rows.append(perf_row(t, fps=50, st=1, ping=150, loss=8))
        else:
            rows.append(perf_row(t))
    _write_perf(isolated, rows)
    rep = report(events, match)
    pd = rep['perf']
    assert pd is not None
    assert pd['fightFps'] < pd['avg']
    assert pd['beforeDeath']['minFps'] == 50 and pd['beforeDeath']['st'] >= 2
    assert pd['pingMax'] == 150
    bad = [txt for lvl, txt in rep['tips'] if lvl == 'bad']
    assert any('takılma' in t for t in bad)
    assert any('ağ bozuldu' in t for t in bad)
    assert not any('performans kaydı yok' in t for _, t in rep['tips'])


def test_good_notes_for_strong_match(events, match):
    match = dict(match, kills=4, rank=3)
    rep = report(events, match)
    assert any('4 öldürme' in g for g in rep['good'])
    assert any("İlk 10'a girdin (#3)" in g for g in rep['good'])


def test_early_death_tip(events, match):
    # ölümü inişten 2 dakika sonraya çek
    for e in events:
        if e['_T'] == 'LogPlayerKillV2' and e['victim']['accountId'] == 'account.me':
            e['_D'] = '2026-12-01T20:03:30.000Z'
    rep = report(events, match)
    assert any('İnişten 120 saniye sonra öldün' in t and '1 düşman' in t for _, t in rep['tips'])


def test_perf_log_writer(isolated, monkeypatch):
    monkeypatch.setattr(coach, 'PERF', str(isolated['perf']))
    log = coach.PerfLog()
    log.write([T0, 144, None, 0])
    log.close()
    files = list(isolated['perf'].glob('*.csv'))
    assert len(files) == 1
    assert files[0].read_text(encoding='utf-8') == f'{T0},144,,0\n'
