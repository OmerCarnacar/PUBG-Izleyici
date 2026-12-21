# Saniyelik performans kaydı + maç sonu koç raporu
import datetime
import glob
import os
import time
from ..config import DATA
from .insights import drop_report, drop_text, mean, timeline
from ..hardware import LIM, num
from ..pubg.replay import MAP_INFO, _ts, weapon_names

PERF = os.path.join(DATA, 'performans')


class PerfLog:
    """Oyun sırasında her saniyenin performansı, zaman damgasıyla (gün başına bir dosya, 15 gün saklanır).
    Maç raporu bu kaydı maçın telemetrisindeki anlarla (çatışma, ölüm) eşleştirir."""
    def __init__(self):
        self.f, self.day = None, None
        try:
            os.makedirs(PERF, exist_ok=True)
            cut = time.time() - 15 * 86400
            for fn in glob.glob(os.path.join(PERF, '*.csv')):
                if os.path.getmtime(fn) < cut:
                    os.remove(fn)
        except OSError:
            pass

    def write(self, row):
        try:
            day = time.strftime('%Y%m%d')
            if day != self.day:
                if self.f:
                    self.f.close()
                self.f = open(os.path.join(PERF, day + '.csv'), 'a', encoding='utf-8', buffering=1)
                self.day = day
            self.f.write(','.join('' if x is None else str(x) for x in row) + '\n')
        except OSError:
            pass

    def close(self):
        try:
            if self.f:
                self.f.close()
        except OSError:
            pass


PERF_COLS = ('ts', 'fps', 'low1', 'st', 'ftmax', 'cpu_t', 'cpu', 'core', 'gpu_t', 'gpu', 'ping', 'loss', 'bound')


def perf_rows(t_from, t_to):
    """[t_from, t_to] (epoch sn) arasındaki saniyelik kayıtlar."""
    out, d = [], datetime.date.fromtimestamp(t_from)
    while d <= datetime.date.fromtimestamp(t_to):
        try:
            with open(os.path.join(PERF, d.strftime('%Y%m%d') + '.csv'), encoding='utf-8') as f:
                for ln in f:
                    p = ln.rstrip('\n').split(',')
                    if len(p) < len(PERF_COLS):
                        continue
                    try:
                        ts = float(p[0])
                    except ValueError:
                        continue
                    if t_from <= ts <= t_to:
                        r = {k: (num(v) if k != 'bound' else v) for k, v in zip(PERF_COLS, p)}
                        out.append(r)
        except OSError:
            pass
        d += datetime.timedelta(days=1)
    return out


HEAL_ITEMS = ('Heal', 'Boost', 'FirstAid', 'MedKit', 'Bandage')


def _new_stats():
    return {'shots': {}, 'hits': 0, 'hs': 0, 'dmg': 0.0, 'dmg_taken': 0.0, 'blue_dmg': 0.0, 'knocks': 0, 'heals': 0,
            'by_w': {}, 'fights': [], 'landing': None, 'land_name': None, 'death': None, 'knocked_by': None, 'markers': []}


def _on_damage(s, e, t, aid, myteam, wn):
    a, v = e.get('attacker') or {}, e.get('victim') or {}
    cat, d = e.get('damageTypeCategory', ''), e.get('damage') or 0
    if a.get('accountId') == aid and v.get('teamId') != myteam and cat == 'Damage_Gun':
        head = e.get('damageReason') == 'HeadShot'
        s['hits'] += 1; s['dmg'] += d; s['fights'].append(t); s['hs'] += head
        w = wn.get(e.get('damageCauserName'), e.get('damageCauserName', '?'))
        b = s['by_w'].setdefault(w, {'w': w, 'hits': 0, 'dmg': 0.0, 'hs': 0})
        b['hits'] += 1; b['dmg'] += d; b['hs'] += head
    elif v.get('accountId') == aid:
        s['dmg_taken'] += d
        if cat == 'Damage_BlueZone':
            s['blue_dmg'] += d
        elif cat == 'Damage_Gun':
            s['fights'].append(t)


def _on_groggy(s, e, t, aid):
    if (e.get('attacker') or {}).get('accountId') == aid:
        s['knocks'] += 1
        s['markers'].append((t, 'Devirme'))
    if (e.get('victim') or {}).get('accountId') == aid:
        s['markers'].append((t, 'Devrilme'))
        s['knocked_by'] = s['knocked_by'] or (e.get('attacker') or {}).get('name')


def _on_my_death(s, e, t, wn):
    k = e.get('finisher') or e.get('killer') or {}
    info = e.get('finishDamageInfo') or e.get('killerDamageInfo') or {}
    cat = info.get('damageTypeCategory', '')
    s['death'] = {'t': t, 'by': k.get('name') or '', 'w': 'Mavi bölge' if cat == 'Damage_BlueZone' else
                  wn.get(info.get('damageCauserName'), info.get('damageCauserName', '?')),
                  'd': round((info.get('distance') or 0) / 100), 'hs': info.get('damageReason') == 'HeadShot',
                  'veh': bool((e.get('victim') or {}).get('isInVehicle')), 'knocked_by': s['knocked_by']}


def _zone_after_landing(e, aid):
    """İniş yerinin adı: inişten sonra bende görülen ilk bölge adı."""
    for f in ('character', 'attacker', 'victim'):
        c = e.get(f)
        if isinstance(c, dict) and c.get('accountId') == aid and c.get('zone'):
            return c['zone'][0].replace('_', ' ').title()
    return None


def _scan_events(events, aid, myteam, t0, wn):
    """Maç olaylarından benim istatistiklerim: atış, isabet, hasar, devirme, iniş, ölüm ve zaman işaretleri."""
    s = _new_stats()
    for e in events:
        typ = e['_T']
        t = _ts(e['_D']) - t0
        killer, victim = (e.get('killer') or {}).get('accountId'), (e.get('victim') or {}).get('accountId')
        if typ == 'LogPlayerKillV2' and killer == aid and victim != aid:
            s['markers'].append((t, 'Öldürme'))
        if s['landing'] is not None and s['land_name'] is None:
            s['land_name'] = _zone_after_landing(e, aid)
        mine = (e.get('character') or {}).get('accountId') == aid
        if typ == 'LogWeaponFireCount' and mine:
            s['shots'][e['weaponId']] = max(s['shots'].get(e['weaponId'], 0), e.get('fireCount', 0))
        elif typ == 'LogPlayerTakeDamage':
            _on_damage(s, e, t, aid, myteam, wn)
        elif typ == 'LogPlayerMakeGroggy':
            _on_groggy(s, e, t, aid)
        elif typ == 'LogItemUse' and mine and any(x in e['item'].get('itemId', '') for x in HEAL_ITEMS):
            s['heals'] += 1
        elif typ == 'LogParachuteLanding' and mine:
            s['landing'] = t
        elif typ == 'LogPlayerKillV2' and victim == aid:
            _on_my_death(s, e, t, wn)
    return s


def merge_fights(times, gap=10):
    """Vuruş anlarını çatışmalara birleştirir: aralarında en çok `gap` sn olanlar aynı çatışma. [[başlangıç, bitiş], ...]"""
    fw = []
    for t in sorted(times):
        if fw and t - fw[-1][1] <= gap:
            fw[-1][1] = t
        else:
            fw.append([t, t])
    return fw


def _enemies_near(data, me, myteam, landing, map_name, radius_cm=15000):
    """İniş anında 150 m içine inen düşman sayısı."""
    if landing is None or not me.get('pos'):
        return 0
    lp = next((a for a in me['pos'] if a[0] >= landing), None)
    if not lp:
        return 0
    r = radius_cm / MAP_INFO.get(map_name, ('', '', 816000))[2]
    n = 0
    for p in data['players'].values():
        if p['team'] == myteam:
            continue
        q = next((a for a in p['pos'] if a[0] >= landing), None)
        if q and abs(q[0] - landing) < 20 and (q[1] - lp[1]) ** 2 + (q[2] - lp[2]) ** 2 <= r * r:
            n += 1
    return n


def _perf_summary(rows, fw, death):
    """Maç süresince kaydedilen performans; 30 ölçümden azsa None."""
    if len(rows) < 30:
        return None
    fps = [r['fps'] for r in rows if r['fps']]
    avg = sum(fps) / len(fps) if fps else 0

    def win(a, b):
        return [r for r in rows if a <= r['t'] <= b]
    infight = [r for w in fw for r in win(w[0] - 2, w[1] + 2)]
    ff = [r['fps'] for r in infight if r['fps']]
    pd = {'samples': len(rows), 'fpsSum': sum(fps), 'avg': round(avg), 'avgRaw': avg,
          'low1': round(min(r['low1'] or avg for r in rows)), 'st': int(sum(r['st'] or 0 for r in rows)),
          'fightFps': round(sum(ff) / len(ff)) if ff else None, 'fightSt': int(sum(r['st'] or 0 for r in infight)),
          'cpuMax': max((r['cpu_t'] or 0) for r in rows), 'gpuMax': max((r['gpu_t'] or 0) for r in rows),
          'pingAvg': mean(r['ping'] for r in rows), 'pingMax': max((r['ping'] for r in rows if r['ping'] is not None), default=None),
          'lossMax': max((r['loss'] or 0) for r in rows),
          'series': [[round(r['t']), round(r['fps'] or 0), int(r['st'] or 0), round(r['ping'] or 0)] for r in rows]}
    if death:
        bd = win(death['t'] - 15, death['t'])
        if bd and death['t'] - bd[-1]['t'] <= 1:
            pd['beforeDeath'] = {'minFps': round(min(r['fps'] or 0 for r in bd)), 'st': int(sum(r['st'] or 0 for r in bd)),
                                 'pingMax': max((r['ping'] for r in bd if r['ping'] is not None), default=None),
                                 'lossMax': max(r['loss'] or 0 for r in bd), 'cpuT': max(r['cpu_t'] or 0 for r in bd)}
    return pd


def _perf_tips(pdd, death, tip):
    if pdd and death and pdd.get('beforeDeath'):
        b, avg = pdd['beforeDeath'], pdd['avgRaw']
        if b['st'] >= 2 or (avg and b['minFps'] < avg * 0.6):
            tip(('bad', f"Ölümünden önceki 15 saniyede {b['st']} takılma oldu, en düşük FPS {b['minFps']}. "
                        + ('Sebep işlemci ısınması olabilir ({}°C).'.format(b['cpuT']) if b['cpuT'] >= LIM['hot'] else
                           'Analiz sekmesindeki takılma kaydına bak.')))
        if b['lossMax'] >= 5 or (b['pingMax'] is not None and b['pingMax'] >= max(80, pdd['pingAvg'] * 2)):
            ping = f"{b['pingMax']:.0f} ms" if b['pingMax'] is not None else 'ölçülemedi'
            tip(('bad', f"Ölüm öncesinde genel ağ ölçümü · ping {ping} · en yüksek paket kaybı %{b['lossMax']:.0f}."))
    if pdd and pdd['fightFps'] and pdd['avg'] and pdd['fightFps'] < pdd['avg'] * 0.75:
        tip(('warn', f"Çatışmalarda FPS ortalaması {pdd['fightFps']}, maç ortalaması {pdd['avg']}. Efektleri bir kademe "
                     "azaltıp benzer bir sahnede tekrar ölç."))
    if pdd and pdd['fightSt'] >= 3:
        tip(('warn', f"Çatışma anlarında toplam {pdd['fightSt']} takılma oldu."))


def _play_tips(rep, tip):
    death, landing = rep['death'], rep['landing']
    if rep['blueDmg'] >= 15:
        tip(('warn', f"Mavi bölgeden {rep['blueDmg']} hasar aldın. Bir sonraki çemberin yerini erken düşün, araç bul."))
    if death and landing is not None and death['t'] - landing < 180:
        tip(('warn', f"İnişten {death['t'] - landing:.0f} saniye sonra öldün" +
             (f" ({rep['enemiesNear']} düşman 150 m içine indi)" if rep['enemiesNear'] else '') +
             '. Kalabalık inişlerde önce silah bulmaya odaklan ya da daha sakin bir yere in.'))
    elif rep['enemiesNear'] >= 4:
        tip(('info', f"İnişte 150 m içinde {rep['enemiesNear']} düşman vardı (sıcak iniş)."))
    if death and death['d'] >= 150 and death['w'] != 'Mavi bölge':
        tip(('info', f"{death['d']} m'den vuruldun ({death['w']}). Açık alanda koşarken siper ya da duman kullan."))
    if death and death['veh']:
        tip(('info', 'Araçtayken öldün: araçlar uzaktan kolay hedef olur, çatışma bölgesine yaklaşınca in.'))
    if rep['acc'] is not None and rep['fired'] >= 40 and rep['acc'] < 15:
        tip(('warn', f"İsabet oranın yaklaşık %{rep['acc']:.0f} ({rep['fired']} mermi). Uzun mesafede tek atış ya da kısa "
                     "seri atış dene; Eğitim Modu'nda sekme kontrolü çalış."))
    if not rep['fights'] and death:
        tip(('warn', 'Ölmeden önce hiç hasar veremedin: düşmanı ilk sen gör. Ses ayarların için Takım Sesi ve Ayar Kontrolü\'ne bak.'))


def _good_points(rep, good):
    pdd = rep['perf']
    if rep['kills'] >= 3:
        good(f"{rep['kills']} öldürme, {rep['dmg']} hasar.")
    if rep['acc'] is not None and rep['fired'] >= 40 and rep['acc'] >= 30:
        good(f"İsabet oranın yüksek: yaklaşık %{rep['acc']:.0f}.")
    if rep['hits'] >= 10 and rep['hsPct'] >= 20:
        good(f"Kafa vuruşu oranın %{rep['hsPct']}.")
    if rep['rank'] and rep['rank'] <= 10:
        good(f"İlk 10'a girdin (#{rep['rank']}).")
    if pdd and pdd['st'] == 0:
        good(f"Kaydedilen bölümde takılma olmadı (ortalama {pdd['avg']} FPS).")


def coach_report(events, m, data):
    """Maç sonu raporu: maçın olayları + o anki bilgisayar performansı. Bulgular ve öneriler (seviye, metin)."""
    aid = m['aid']
    t0 = _ts(next(e['_D'] for e in events if e['_T'] == 'LogMatchStart'))
    myteam = data.get('myTeam')
    s = _scan_events(events, aid, myteam, t0, weapon_names())
    hits, hs, death, landing = s['hits'], s['hs'], s['death'], s['landing']
    fired = sum(s['shots'].values())
    fw = merge_fights(s['fights'])
    alive = death['t'] if death else data['dur']
    rep = {'landing': landing, 'landName': s['land_name'] or '',
           'enemiesNear': _enemies_near(data, data['players'].get(aid) or {}, myteam, landing, m['map']),
           'firstFight': fw[0][0] if fw else None, 'fights': fw, 'fired': fired, 'hits': hits,
           'acc': round(100 * hits / max(fired, hits), 1) if fired or hits else None, 'hs': hs,
           'hsPct': round(100 * hs / hits) if hits else 0, 'dmg': round(m.get('dmg') or s['dmg']), 'gunDmg': round(s['dmg']),
           'dmgTaken': round(s['dmg_taken']), 'blueDmg': round(s['blue_dmg']), 'knocks': s['knocks'], 'heals': s['heals'],
           'kills': m.get('kills', 0), 'rank': m.get('rank'), 'alive': round(alive), 'death': death,
           'weapons': sorted(s['by_w'].values(), key=lambda b: -b['dmg']), 'perf': None, 'tips': [], 'good': []}

    # performans kaydıyla eşleştir
    markers = s['markers']
    if landing is not None:
        markers.append((landing, 'İniş'))
    markers.extend((a, 'Çatışma') for a, _ in fw)
    if death:
        markers.append((death['t'], 'Ölüm'))
    rows = [r for r in perf_rows(t0, t0 + alive) if 0 < (r.get('fps') or 0) < 10000]
    for r in rows:
        r['t'] = r['ts'] - t0
    rep['timeline'] = timeline(markers, rows)
    rep['diagnosis'] = drop_text(drop_report(rows))
    rep['perf'] = _perf_summary(rows, fw, death)

    # öneriler (önce sorunlar, sonra iyi gidenler)
    tip = rep['tips'].append
    _perf_tips(rep['perf'], death, tip)
    _play_tips(rep, tip)
    _good_points(rep, rep['good'].append)
    if not rep['perf']:
        tip(('info', 'Performans özeti için en az 30 geçerli ölçüm gerekli.'))
    if rep['perf']:
        rep['perf'].pop('avgRaw', None)
    return rep
