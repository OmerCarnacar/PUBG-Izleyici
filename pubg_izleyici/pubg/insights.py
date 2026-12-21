"""Maç zaman çizelgesi, haftalık gelişim ve karşılaştırılabilir ölçüler."""
from collections import Counter, defaultdict
from datetime import date, datetime
from statistics import median


def mean(values):
    items = [v for v in values if v is not None]
    return round(sum(items) / len(items), 1) if items else None


def ratio(n, d):
    return round(100 * n / d, 1) if d else None


def drop_report(rows):
    """Düşük FPS örneklerindeki eşzamanlı belirtileri say. Nedensellik çıkarma."""
    if len(rows) < 10:
        return None
    base = median(r['fps'] for r in rows)
    slow = [r for r in rows if r['fps'] <= base * .75]
    signs = Counter()
    for r in slow:
        if r.get('bound') == 'Limit':
            signs['FPS sınırı'] += 1
        elif r.get('bound') == 'GPU' or (r.get('gpu') or 0) >= 95:
            signs['GPU yükü'] += 1
        elif r.get('bound') == 'CPU' or (r.get('core') or 0) >= 95:
            signs['CPU / oyun motoru'] += 1
        else:
            signs['Belirsiz'] += 1
    return {'baseline': round(base, 1), 'samples': len(rows), 'drops': len(slow),
            'signs': dict(signs.most_common()), 'stalls': sum(int(r.get('st') or 0) for r in slow)}


def drop_text(report):
    if not report:
        return 'Darboğaz analizi için en az 10 geçerli ölçüm gerekli.'
    text = (f"Medyan {report['baseline']:g} FPS. {report['samples']} ölçümün {report['drops']} tanesinde "
            f"FPS medyanın en az %25 altındaydı.")
    if report['drops']:
        text += ' ' + ' · '.join(f'{name} ({count})' for name, count in report['signs'].items())
        text += f" · {report['stalls']} takılma. "
        text += {'GPU yükü': 'Efektleri bir kademe düşürüp aynı sahneyi tekrar ölç.',
                 'CPU / oyun motoru': 'Arka plan yükünü kontrol edip aynı sahnede tekrar ölç.',
                 'FPS sınırı': 'Lobi ve oyun içi FPS sınırlarını kontrol et.',
                 'Belirsiz': 'Baskın neden için yeterli veri yok.'}[next(iter(report['signs']))]
    return text


def timeline(markers, rows):
    """Yakın örnek yoksa önceki bir olaya ait veriyi gösterme."""
    result = []
    for t, kind in sorted(markers):
        entry = {'t': round(t, 1), 'kind': kind}
        nearby = [r for r in rows if t - 3 <= r['t'] <= t + 1]
        nearest = min(nearby, key=lambda r: abs(r['t'] - t), default=None)
        if nearest and abs(nearest['t'] - t) <= 1:
            entry.update(fps=nearest['fps'], offset=round(nearest['t'] - t, 1),
                         minimum=min(r['fps'] for r in nearby), stalls=sum(int(r.get('st') or 0) for r in nearby),
                         ping=nearest.get('ping'), loss=nearest.get('loss'), cpu=nearest.get('cpu'),
                         gpu=nearest.get('gpu'), bound=nearest.get('bound'))
        result.append(entry)
    return result


def _period(matches):
    fired = sum(max(m['fired'], m['hits']) for m in matches if m['fired'])
    hits = sum(m['hits'] for m in matches if m['fired'])
    return [mean(m['dmg'] for m in matches), mean(m['kills'] for m in matches),
            ratio(hits, fired), ratio(sum(m['won'] for m in matches), sum(m['won'] + m['lost'] for m in matches)),
            ratio(sum(0 < (m.get('rank') or 0) <= 10 for m in matches), sum(bool(m.get('rank')) for m in matches))]


def development(matches, names, today=None):
    today = today or date.today()
    weeks = [[], []]
    for m in matches:
        try:
            day = datetime.fromisoformat(m['date']).astimezone().date()
        except (TypeError, ValueError, KeyError):
            continue
        age = (today - day).days
        if 0 <= age < 14:
            weeks[age // 7].append(m)
    current, prior = weeks
    recent, old = _period(current), _period(prior)
    labels = ['Hasar / maç', 'Öldürme / maç', 'Yaklaşık isabet (%)', 'Çatışma galibiyeti (%)', 'İlk 10 (%)']
    weekly = [[label, a, b, round(a - b, 1) if None not in (a, b) else None]
              for label, a, b in zip(labels, recent, old)]
    guns = defaultdict(lambda: [[0, 0, 0, 0], [0, 0, 0, 0]])
    for i, group in enumerate(weeks):
        for m in group:
            for gun in m['weapons']:
                values = guns[gun['w']][i]
                for j, val in enumerate([1, gun['hits'], gun['dmg'], gun['hs']]):
                    values[j] += val
    weapons = []
    for name, (now, before) in sorted(guns.items(), key=lambda pair: -pair[1][0][1]):
        n, hits, dmg, head = now
        if n:
            prev = round(before[2] / before[0], 1) if before[0] else None
            weapons.append([name, n, hits, ratio(head, hits), round(dmg / n, 1), prev, before[0]])
    maps = defaultdict(list)
    for m in matches[:50]:
        maps[names.get(m['map'], (m['map'],))[0]].append(m)
    map_rows = []
    for name, group in sorted(maps.items(), key=lambda pair: -len(pair[1])):
        perf = [m['perf'] for m in group if (m.get('perf') or {}).get('samples')]
        secs = sum(p['samples'] for p in perf)
        map_rows.append([name, len(group), mean(m['dmg'] for m in group), len(perf),
                         round(sum(p['fpsSum'] for p in perf) / secs, 1) if secs else None,
                         mean(p.get('fightFps') for p in perf),
                         round(60 * sum(p['st'] for p in perf) / secs, 2) if secs else None])
    return [
        dict(title='Haftalık gelişim', cols=['Ölçü', f'Son 7 gün ({len(current)})', f'Önceki 7 gün ({len(prior)})', 'Fark'],
             rows=weekly, note=f"{today:%d.%m.%Y} dahil, yerel saat. Oran farkları yüzde puandır. Çizgi, ölçüm olmadığını gösterir."),
        dict(title='Haritaya göre performans', cols=['Harita', 'Maç', 'Hasar / maç', 'Ölçülen maç', 'FPS', 'Çatışma FPS', 'Takılma / dk'],
             rows=map_rows, note='Son 50 maç. FPS saniyelik kayıtlardan, çatışma FPS’si maç ortalamalarından hesaplanır. En az 30 örnek gerekir.'),
        dict(title='Silah gelişimi', cols=['Silah', 'Maç', 'İsabet sayısı', 'Kafa %', 'Hasar / maç', 'Önceki hasar / maç', 'Önceki maç'],
             rows=weapons, note='Son 7 gün ve önceki 7 gün. Yalnızca silahla isabet kaydedilen maçlar sayılır. Az maçta fark yanıltıcı olabilir.'),
    ]
