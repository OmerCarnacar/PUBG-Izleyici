# Gelişim: maçlarından zayıf yönlerini bulur, çalışma planı ve hedef verir (resmî PUBG API, maç bittikten sonra)
import datetime
import json
from ..storage import write_json
import os

from ..config import DATA
from .coach import coach_report
from .insights import development
from .heatmap import HEATDIR, heat_point
from .replay import MAP_INFO, MODE_TR, _ts, http_bytes, match_summary, recent_matches, replay_data, weapon_names

PROGDIR = os.path.join(DATA, 'gelisim')
LAST = os.path.join(PROGDIR, 'son_analiz.json')
PV = 3  # profil biçimi; hesaplama değişince artırılır, eski profiller yeniden hesaplanır


# ---------------- Bir maçın profili ----------------
def _death_cause(info):
    cat = info.get('damageTypeCategory', '') or ''
    d = round((info.get('distance') or 0) / 100)
    if cat == 'Damage_BlueZone':
        return 'zone', d
    if cat == 'Damage_Explosion_RedZone':
        return 'redzone', d
    if 'Explosion' in cat or 'Grenade' in cat:
        return 'explosive', d
    if 'Vehicle' in cat:
        return 'vehicle', d
    if cat == 'Damage_Gun':
        return ('close' if d < 30 else 'mid' if d < 150 else 'long'), d
    if cat == 'Damage_Melee':
        return 'melee', d
    if cat == 'Damage_Groggy':
        return 'bleed', d
    return 'other', d


def fight_stats(events, aid, myteam, t0):
    """Çatışmalar: 10 sn içindeki silah vuruşları bir çatışma. Her çatışmada ilk vuruşu kim yaptı, sonucu ne oldu."""
    hits, downs_me, downs_them = [], [], []
    for e in events:
        typ = e['_T']
        if typ == 'LogPlayerTakeDamage' and e.get('damageTypeCategory') == 'Damage_Gun':
            a, v = e.get('attacker') or {}, e.get('victim') or {}
            if a.get('accountId') == aid and v.get('teamId') != myteam:
                hits.append((_ts(e['_D']) - t0, 'out'))
            elif v.get('accountId') == aid and a.get('teamId') != myteam:
                hits.append((_ts(e['_D']) - t0, 'in'))
        elif typ in ('LogPlayerMakeGroggy', 'LogPlayerKillV2'):
            a = e.get('attacker') if typ == 'LogPlayerMakeGroggy' else (e.get('killer') or e.get('finisher'))
            a, v = a or {}, e.get('victim') or {}
            t = _ts(e['_D']) - t0
            if v.get('accountId') == aid:
                downs_me.append(t)
            elif a.get('accountId') == aid and v.get('teamId') != myteam:
                downs_them.append(t)
    hits.sort()
    wins = []
    for t, d in hits:
        if wins and t - wins[-1]['b'] <= 10:
            wins[-1]['b'] = t
        else:
            wins.append({'a': t, 'b': t, 'init': d == 'out'})
    for w in wins:
        lost = any(w['a'] <= t <= w['b'] + 3 for t in downs_me)
        won = any(w['a'] <= t <= w['b'] + 3 for t in downs_them)
        w['res'] = 'lost' if lost else ('won' if won else 'even')
    return wins


def match_profile(m, events):
    """Gelişim analizi için bir maçın küçük özeti (birkaç KB)."""
    aid = m['aid']
    data = replay_data(events, m)
    rep = coach_report(events, m, data)
    t0 = _ts(next(e['_D'] for e in events if e['_T'] == 'LogMatchStart'))
    fw = fight_stats(events, aid, data.get('myTeam'), t0)
    death = None
    for e in events:
        if e['_T'] == 'LogPlayerKillV2' and (e.get('victim') or {}).get('accountId') == aid:
            # nasıl kaybettim: devirme hasarı varsa o (bitiren değil), yoksa öldüren
            # devrilmeden ölünce PUBG boş bir devirme kaydı gönderir (Damage_None)
            info = e.get('dBNODamageInfo') or {}
            if info.get('damageTypeCategory') in (None, '', 'Damage_None'):
                info = e.get('killerDamageInfo') or e.get('finishDamageInfo') or {}
            cause, dist = _death_cause(info)
            k = e.get('dBNOMaker') or e.get('killer') or e.get('finisher') or {}
            t = _ts(e['_D']) - t0
            land = rep['landing']
            phase = 'early' if (land is not None and t - land < 180) or (land is None and t < 300) else \
                ('late' if m.get('rank') and m['rank'] <= 10 else 'mid')
            cn = info.get('damageCauserName') or ''
            death = {'t': round(t), 'cause': cause, 'd': dist, 'by': k.get('name') or '', 'phase': phase,
                     'w': '' if cn in ('', 'None') else weapon_names().get(cn, cn)}
            break
    pf = rep.get('perf') or None
    return {'v': PV, 'id': m['id'], 'aid': aid, 'date': m['date'], 'map': m['map'], 'mode': m['mode'], 'type': m['type'],
            'rank': m.get('rank'), 'kills': m.get('kills', 0), 'dmg': round(m.get('dmg') or 0), 'knocks': rep['knocks'],
            'fired': rep['fired'], 'hits': rep['hits'], 'hs': rep['hs'], 'landing': rep['landing'], 'landName': rep['landName'],
            'enemiesNear': rep['enemiesNear'], 'alive': rep['alive'], 'dur': round(data['dur']), 'dmgTaken': rep['dmgTaken'],
            'blueDmg': rep['blueDmg'], 'heals': rep['heals'], 'death': death,
            'fights': len(fw), 'init': sum(w['init'] for w in fw), 'won': sum(w['res'] == 'won' for w in fw),
            'lost': sum(w['res'] == 'lost' for w in fw), 'first': fw[0]['res'] if fw else None,
            'firstInit': fw[0]['init'] if fw else None, 'firstT': round(fw[0]['a']) if fw else None,
            'weapons': [{'w': w['w'], 'hits': w['hits'], 'dmg': round(w['dmg']), 'hs': w['hs']} for w in rep['weapons']],
            'perf': {'samples': pf['samples'], 'fpsSum': pf['fpsSum'], 'avg': pf['avg'], 'fightFps': pf['fightFps'], 'st': pf['st'], 'fightSt': pf['fightSt']} if pf else None}


def _usable(m):
    return m.get('tel') and m['map'] in MAP_INFO and m['map'] != 'Range_Main' and m['mode'] not in ('tdm', 'training')


def progress_collect(key, name='', limit=60, progress=None):
    """Son 14 günün maçlarını profiller (her maç bir kez indirilir) ve önbellekteki eski profillerle birleştirir.
    PUBG API maçları 14 gün tutar; önbellek sayesinde gelişim daha uzun süre izlenir."""
    pr = progress or (lambda txt, f=None: None)
    os.makedirs(PROGDIR, exist_ok=True)
    os.makedirs(HEATDIR, exist_ok=True)
    pr('Maç listesi alınıyor…', 0.02)
    aid, nm, ids = recent_matches(key, name, limit)
    todo = []
    for mid in ids:
        try:
            with open(os.path.join(PROGDIR, mid + '.json'), encoding='utf-8') as f:
                cached = json.load(f)
                if cached.get('v') == PV and cached.get('aid') == aid:
                    continue
        except Exception:
            pass
        todo.append(mid)
    for i, mid in enumerate(todo):
        pr(f'Yeni maç {i + 1}/{len(todo)} inceleniyor…', 0.05 + 0.9 * i / max(1, len(todo)))
        try:
            m = match_summary(mid, key, aid)
            if not _usable(m):
                prof = {'v': PV, 'id': mid, 'aid': aid, 'skip': True}
            else:
                events = json.loads(http_bytes(m['tel'], 120))
                prof = match_profile(m, events)
                hp = os.path.join(HEATDIR, mid + '.json')
                if not os.path.exists(hp):  # ısı haritası aynı telemetriyi tekrar indirmesin
                    write_json(hp, heat_point(m, events))
                del events
            write_json(os.path.join(PROGDIR, mid + '.json'), prof)
        except Exception:
            continue
    profs = []
    for fn in os.listdir(PROGDIR):
        if not fn.endswith('.json') or fn == os.path.basename(LAST):
            continue
        try:
            with open(os.path.join(PROGDIR, fn), encoding='utf-8') as f:
                p = json.load(f)
        except Exception:
            continue
        if p.get('aid') == aid and not p.get('skip') and p.get('v') in (2, PV):
            profs.append(p)
    profs.sort(key=lambda p: p['date'], reverse=True)
    return nm, profs


# ---------------- Analiz ----------------
def _sum(ps, k):
    return sum(p.get(k) or 0 for p in ps)


def _pct(a, b):
    return round(100 * a / b) if b else None


# Her ölçü: (anahtar, ad, birim, yüksek mi iyi, hedef, hesap, en az örnek)
# Hedefler "iyi bir oyuncunun" kabaca ulaştığı seviyeler; resmî ortalama değil, çalışma hedefi.
METRICS = [
    ('rank', 'Ortalama sıra', '#', False, 12, lambda ps: round(_sum(ps, 'rank') / len(ps), 1), 5),
    ('top10', 'İlk 10 oranı', '%', True, 35, lambda ps: _pct(sum(1 for p in ps if p['rank'] and p['rank'] <= 10), len(ps)), 5),
    ('dmg', 'Maç başı hasar', '', True, 200, lambda ps: round(_sum(ps, 'dmg') / len(ps)), 5),
    ('kills', 'Maç başı öldürme', '', True, 1.5, lambda ps: round(_sum(ps, 'kills') / len(ps), 2), 5),
    ('acc', 'İsabet oranı', '%', True, 20, lambda ps: _pct(_sum(ps, 'hits'), max(_sum(ps, 'fired'), _sum(ps, 'hits'))), 200),
    ('hsPct', 'Kafa vuruşu oranı', '%', True, 15, lambda ps: _pct(_sum(ps, 'hs'), _sum(ps, 'hits')), 40),
    ('early', 'Erken ölüm (inişten sonra 3 dk)', '%', False, 15,
     lambda ps: _pct(sum(1 for p in ps if p['death'] and p['death']['phase'] == 'early'), len(ps)), 5),
    ('firstWin', 'İlk çatışmayı kazanma', '%', True, 55,
     lambda ps: _pct(sum(1 for p in ps if p['first'] == 'won'), sum(1 for p in ps if p['first'] in ('won', 'lost'))), 8),
    ('fightWin', 'Çatışma kazanma', '%', True, 55, lambda ps: _pct(_sum(ps, 'won'), _sum(ps, 'won') + _sum(ps, 'lost')), 10),
    ('init', 'İlk vuruşu senin yapman', '%', True, 50, lambda ps: _pct(_sum(ps, 'init'), _sum(ps, 'fights')), 15),
    ('ratio', 'Verilen / alınan hasar', 'x', True, 1.2, lambda ps: round(_sum(ps, 'dmg') / max(1, _sum(ps, 'dmgTaken')), 2), 5),
    ('alive', 'Hayatta kalma süresi', 'dk', True, 18, lambda ps: round(_sum(ps, 'alive') / len(ps) / 60, 1), 5),
]
OUTCOME = {'rank', 'top10', 'kills', 'dmg', 'alive'}  # sonuçlar; odakta becerilerden sonra gelir
CAUSES = {'close': 'Yakın mesafe (<30 m)', 'mid': 'Orta mesafe (30–150 m)', 'long': 'Uzak mesafe (>150 m)',
          'zone': 'Mavi bölge', 'redzone': 'Kırmızı bölge', 'explosive': 'El bombası / patlayıcı', 'vehicle': 'Araç',
          'melee': 'Yakın dövüş', 'bleed': 'Yerde kan kaybı', 'other': 'Diğer'}


def _metric_values(ps):
    out = {}
    for key, _name, _u, _hi, _goal, fn, need in METRICS:
        n = _sum(ps, 'fired') if key == 'acc' else _sum(ps, 'hits') if key == 'hsPct' else \
            _sum(ps, 'fights') if key == 'init' else _sum(ps, 'won') + _sum(ps, 'lost') if key == 'fightWin' else \
            sum(1 for p in ps if p['first'] in ('won', 'lost')) if key == 'firstWin' else len(ps)
        out[key] = fn(ps) if ps and n >= need else None
    return out


def _gap(key, v):
    """Hedefin ne kadar gerisinde (0 = hedefte ya da üstünde, 1 = çok geride)."""
    m = next(x for x in METRICS if x[0] == key)
    hi, goal = m[3], m[4]
    if v is None:
        return 0
    g = (goal - v) / goal if hi else (v - goal) / goal
    return max(0.0, min(1.0, g))


def _top_weapon(ps):
    w = {}
    for p in ps:
        for x in p.get('weapons') or []:
            b = w.setdefault(x['w'], {'w': x['w'], 'hits': 0, 'dmg': 0, 'hs': 0, 'n': 0})
            b['hits'] += x['hits']; b['dmg'] += x['dmg']; b['hs'] += x['hs']; b['n'] += 1
    return sorted(w.values(), key=lambda b: -b['dmg'])


def _focus(key, v, ps, weapons):
    """Bir zayıf yön için başlık, neden ve somut çalışma adımları."""
    w = weapons[0]['w'] if weapons else 'en çok kullandığın tüfek'
    early_lands = {}
    for p in ps:
        if p['death'] and p['death']['phase'] == 'early' and p.get('landName'):
            early_lands[p['landName']] = early_lands.get(p['landName'], 0) + 1
    hot = ', '.join(f'{k} ({n})' for k, n in sorted(early_lands.items(), key=lambda kv: -kv[1])[:3])
    deaths = [p['death'] for p in ps if p['death']]
    long_d = sum(1 for d in deaths if d['cause'] == 'long')
    F = {
        'acc': ('Nişan ve sekme kontrolü', f'İsabet oranın: %{v}. Mermilerin çoğu boşa gidiyor.', [
            f"Eğitim Modu'nda {w} ile 50 m ve 100 m hedeflere her gün 10 şarjör: ilk 10 mermiyi dikey çizgide tutmaya çalış.",
            '100 m üstünde sürekli tarama yerine tek atış ya da 3–4 mermilik kısa seri.',
            'Silahına dikey tutamak ve kompansatör tak; dürbünü (4x/6x) tarama için değil, tek atış için kullan.',
            "Hassasiyetin çok yüksekse sekme kontrolü zorlaşır: Ayar Kontrolü'nde 'Etkin hassasiyet' satırına bak."]),
        'hsPct': ('Nişangâh yerleşimi (kafa hizası)', f'Kafaya isabet eden vuruş oranın: %{v}. Rakiplerin geç devriliyor, sen daha çok hasar alıyorsun.', [
            'Köşeye ve kapıya yaklaşırken nişangâhı göğüs değil kafa hizasında beklet; düşman göründüğünde fare az hareket etsin.',
            "Eğitim Modu'nda hareketli hedeflere sadece kafaya 5 dakika ısınma (her oyundan önce).",
            'Yakın mesafede ilk mermiyi kafaya hedefle, sonra sekmeyi aşağı çekerek gövdeye in.']),
        'early': ('İniş ve ilk 3 dakika', f'İnişten sonraki 3 dakikada ölme oranın: %{v}.'
                  + (f' En çok: {hot}.' if hot else ''), [
            'Kalabalık inişte önce silah ve zırh, sonra çatışma: ilk binaya tek başına değil takımla gir.',
            "Sıcak bölgeye inmek yerine yakınındaki sakin bir yere in, 2–3 dakika sonra savaş: 'İniş ve ölüm haritası'nda "
            'en iyi sonucu aldığın bölgeler yeşil.',
            'Paraşütte düşman sayısını say: 3 takımdan fazlaysa iniş yerini değiştir.']),
        'firstWin': ('İlk çatışma', f'Maçtaki ilk çatışmayı kazanma oranın: %{v}. Maçın çoğu zaman ilk çatışmada bitiyor.', [
            'Tam can ve en az 2. seviye zırh olmadan çatışma açma.',
            'Önce konum: siper ve yükseklik sende olsun; açık alanda karşılaşırsan önce siper, sonra ateş.',
            'Takımınla aynı anda vur: tek başına öne çıkıp ateş açma.']),
        'fightWin': ('Çatışma kararları', f'Çatışma kazanma oranın: %{v}.', [
            'Kaybettiğin çatışmaların çoğu kötü konumdan başlıyor: siperde değilsen önce siper al.',
            'Düşman devrildiğinde hemen koşma; takım arkadaşları seni bekliyor olabilir. Önce yeniden doldur, sonra ilerle.',
            'Rakip sayıca fazlaysa (2’ye 4) geri çekil ve konum değiştir.']),
        'init': ('Düşmanı önce görmek', f'Çatışmalarda ilk vuruşu yapma oranın: %{v}. Çoğu çatışmada önce sen vuruluyorsun.', [
            'Açık alanda koşmayı azalt: siperden sipere hareket et, sırt çizgisinin (tepe) üstünden geçme.',
            "Ses: Efekt sesi %100 ve iyi kulaklık; ayak sesini duymak için müziği kapat (Ayar Kontrolü ve Takım Sesi).",
            'Q/E ile eğilerek bak (peek); bütün vücudunu göstermeden önce düşmanı ara.',
            'Durduğunda 360° bak: bir yere varınca önce etrafı tara, sonra loot.']),
        'dmg': ('Çatışmaya katılım', f'Maç başı ortalama {v} hasar veriyorsun; çatışmalara az katılıyorsun.', [
            'Takımından uzaklaşma: arkadaşın vururken sen de aynı düşmana ateş et.',
            'Uzaktaki düşmana DMR/keskin nişancı tüfeğiyle baskı ateşi: hasar verir ve onları siperde tutar.',
            'Maç sonu raporunda "ilk çatışma" süresine bak: çok geç başlıyorsa daha aktif bölgelere in.']),
        'ratio': ('Konum seçimi', f'Verdiğin hasar aldığının {v} katı. Çoğu çatışmada daha çok hasar alıyorsun.', [
            'Çatışmayı sen seç: düşman seni görmeden önce siper ve yükseklik al.',
            'Uzun süre aynı yerden ateş etme; 2–3 seri sonra yer değiştir.',
            'Can 50 altına inince önce sağlık, sonra çatışma.']),
        'rank': ('Hayatta kalma ve döngü', f'Ortalama sıran #{v}.', [
            'Çember kapanmadan önce yol planla: bir sonraki çemberin kenarına erkenden yerleş.',
            'Son çemberlerde gereksiz çatışmaya girme: konum puandan önemli.',
            'Araç yakınında kal ama çatışma bölgesine araçla girme.']),
        'top10': ('İlk 10’a girme', f'İlk 10’a girme oranın: %{v}.', [
            'Orta oyunda (5.–15. dk) gereksiz çatışmalardan kaçın, çembere doğru güvenli konumlardan ilerle.',
            'Mavi bölge hasarını takip et: çok alıyorsan döngüyü erken başlat.']),
        'alive': ('Hayatta kalma süresi', f'Maçlarda ortalama {v} dakika hayatta kalıyorsun.', [
            'Erken çatışmaları seç: kazanma şansın düşükse ayrıl.',
            'Sağlık ve enerji içeceğini çatışmadan önce kullan.']),
        'kills': ('Çatışmayı bitirme', f'Maç başı {v} öldürme.', [
            'Devirdiğin düşmanı takımın bitirsin, sen diğer düşmanlara baskı yap.',
            "Eğitim Modu'nda yakın mesafe (10–30 m) hızlı hedef değiştirme çalış."]),
    }
    title, why, steps = F[key]
    if key in ('ratio', 'init') and deaths and long_d / len(deaths) >= 0.35:
        steps = steps + [f'Uzak mesafeden ölme oranın: %{_pct(long_d, len(deaths))}. Açık alanı geçerken duman kullan.']
    return {'key': key, 'title': title, 'why': why, 'steps': steps}


def _goal(key, v):
    m = next(x for x in METRICS if x[0] == key)
    hi, goal, unit = m[3], m[4], m[2]
    if v is None:
        return ''
    step = {'%': 5, '': 30 if key == 'dmg' else 0.3, 'x': 0.15, 'dk': 2, '#': 2}.get(unit, 1)
    tgt = min(goal, v + step) if hi else max(goal, v - step)
    tgt = round(tgt, 2) if isinstance(step, float) else round(tgt)
    return f'{m[1]}: {fmt_val(v, unit)} → {fmt_val(tgt, unit)}'


def fmt_val(v, unit):
    if v is None:
        return '—'
    return {'%': f'%{v}', '#': f'#{v}', 'x': f'{v}x', 'dk': f'{v} dk'}.get(unit, str(v))


def sessions(ps):
    """Oturumlar: aralarında 2 saatten az olan maçlar aynı oturum."""
    out = []
    for p in sorted(ps, key=lambda p: p['date']):
        t = datetime.datetime.fromisoformat(p['date'].rstrip('Z')).replace(tzinfo=datetime.timezone.utc)
        if out and (t - out[-1]['end']).total_seconds() < 7200:
            out[-1]['ps'].append(p); out[-1]['end'] = t
        else:
            out.append({'start': t, 'end': t, 'ps': [p]})
    return out


def _better(v, base):
    """Oturum genel ortalamanın üstünde mi: sıra ve hasar birlikte (biri çok iyi, diğeri biraz kötü olabilir)."""
    if not v['rank'] or not base['rank']:
        return (v['dmg'] or 0) >= (base['dmg'] or 0)
    return base['rank'] / v['rank'] + (v['dmg'] or 0) / max(1, base['dmg'] or 0) >= 2


def _local(t):
    return t.astimezone().strftime('%d.%m.%Y %H:%M')


def play_guide(ps, allv, cur, prev, causes, killers, weapons, ses, focus):
    """'Nasıl oynamalısın': maç verilerinden çıkan, aşama aşama oyun planı (iniş, yakın mesafe, konum, ilk çatışma,
    silahlar, oturumlar) ve haftanın hedefleri. Sadece verinin desteklediği bölümler eklenir."""
    v = allv
    solo = sum(1 for p in ps if 'solo' in (p.get('mode') or '')) > len(ps) / 2
    mate = 'tek başına' if solo else 'takım arkadaşınla'
    sec = []
    cp = {c['k']: c['pct'] for c in causes}
    close = cp.get('close') or 0

    # özet: asıl sorun ne
    nice = v['acc'] is not None and v['acc'] >= 20
    if nice and ((v['early'] or 0) > 30 or (v['ratio'] or 9) < 1 or close >= 50):
        summary = (f"Sorun nişan değil, nerede ve ne zaman savaştığın. İsabet oranın %{v['acc']}; hedefin üstünde. "
                   'Ama ' + ', '.join(x for x in (
                       f"maçlarının ilk 3 dakikada bitme oranı %{v['early']}" if (v['early'] or 0) > 30 else '',
                       f"30 metrenin altında ölme oranın %{close}" if close >= 50 else '',
                       f"verdiğin hasar aldığının {v['ratio']} katı" if (v['ratio'] or 9) < 1 else '') if x) + '.')
    elif v['acc'] is not None and v['acc'] < 15:
        summary = f"Önce nişan: isabet oranın %{v['acc']}. Kısa seriler ve sekmeme kontrolü ile başla, konum ikinci adım."
    else:
        summary = 'Genel tablo dengeli; aşağıdaki maddeler seni bir üst seviyeye taşır.'

    # 1. iniş
    if (v['early'] or 0) > 20:
        bad, good = {}, {}
        for p in ps:
            n = p.get('landName')
            if not n:
                continue
            if p['death'] and p['death']['phase'] == 'early':
                bad[n] = bad.get(n, 0) + 1
            else:
                g = good.setdefault(n, [0, 0]); g[0] += 1; g[1] += p['rank'] or 50
        hot = sorted(bad.items(), key=lambda kv: -kv[1])[:3]
        safe = sorted(((r / c, n, c) for n, (c, r) in good.items() if c >= 2 and n not in dict(hot)))[:3]
        tips = []
        if hot:
            tips.append('Bir süre bu yerlere inme: ' + ', '.join(f'{n} ({c} erken ölüm)' for n, c in hot) + '.')
        if safe:
            tips.append('Sende iyi giden iniş yerleri: ' + ', '.join(f'{n} (ort. #{round(r)})' for r, n, _c in safe) + '.')
        tips += ['Kalabalık bir bölgenin 300–500 m yanına in; 2–3 dakikada silah ve 2. seviye zırh topla, sonra savaşa git.',
                 'Paraşütte çevrendeki takımları say: 3 takımdan fazlaysa iniş yerini değiştir.']
        if not solo:
            tips.append('İlk binaya tek başına girme: takım arkadaşınla aynı ya da yan yana iki binaya in.')
        tips.append("'İniş ve ölüm haritası'nda iyi sonuç aldığın bölgeler yeşil; iniş yerini oradan seç.")
        sec.append({'key': 'land', 'icon': '⬇', 'title': 'İniş: en büyük kayıp',
                    'why': f"İnişten sonraki 3 dakikada ölme oranın: %{v['early']}"
                           + (f" (son {len(ps[:10])} maçta %{cur['early']})" if cur.get('early') is not None else '') + '.',
                    'tips': tips})

    # 2. yakın mesafe
    if close >= 40:
        kw = ', '.join(k['w'] for k in killers[:4])
        sec.append({'key': 'close', 'icon': '⌖', 'title': 'Yakın mesafe',
                    'why': f"30 metrenin altında ölme oranın: %{close}" + (f'; en çok {kw} ile öldürülüyorsun' if kw else '')
                           + '. Seni bina içinde ve köşelerde yakalıyorlar.',
                    'tips': ['Kapıya ve köşeye koşarak girme: yaklaşırken eğil, köşeyi açıyla yavaş yavaş aç (nişanı önceden kafa hizasında tut).',
                             'Düşmanı duyunca siper al ve onun gelmesini bekle; bekleyen taraf çoğu zaman kazanır.',
                             'Can 50 altındayken yeni çatışma açma; önce sağlık, sonra kavga.']})

    # 3. konum
    if v['ratio'] is not None and v['ratio'] < 1:
        sec.append({'key': 'pos', 'icon': '▲', 'title': 'Konum',
                    'why': f"Verdiğin hasar aldığının {v['ratio']} katı"
                           + (f" (son maçlarda {cur['ratio']})" if cur.get('ratio') is not None else '') + '. Çoğu çatışmada daha çok hasar alıyorsun.',
                    'tips': ['Açık alanda değil, siperin arkasından ve mümkünse yüksekten ateş et.',
                             '2–3 seri attıktan sonra yer değiştir; aynı pencerede durursan sana döner.',
                             'Açık alanı geçmen gerekiyorsa önce duman at.']})

    # 4. ilk çatışma
    fw, ini = v['firstWin'], v['init']
    if (fw is not None and fw < 50) or (ini is not None and ini < 50):
        why = []
        if fw is not None:
            why.append(f'İlk çatışmayı kazanma oranın: %{fw}')
        if ini is not None:
            why.append(f'Çatışmalarda ilk vuran olma oranın: %{ini}')
        sec.append({'key': 'first', 'icon': '⚔', 'title': 'İlk çatışma',
                    'why': '. '.join(why) + '. Maçın çoğu zaman ilk çatışmada bitiyor.',
                    'tips': ['Tam can ve en az 2. seviye zırh olmadan çatışma açma.',
                             f'{mate.capitalize()} aynı anda vur; biri öne çıkıp tek başına ateş açarsa ikiniz de kaybedersiniz.'
                             if not solo else 'Tek başınaysan çatışmayı sen seç: önce sen gör, önce sen vur.',
                             'Düşmanı ilk sen gördüysen hemen ateş etme: siperini ve kaçış yolunu ayarla, sonra başlat.']})

    # 5. silahlar
    ws = [w for w in weapons if w['hits'] >= 10]
    if ws:
        for w in ws:
            w['hp'] = _pct(w['hs'], w['hits']) or 0
        best = sorted(ws, key=lambda w: -w['hp'])[:3]
        most = max(ws, key=lambda w: w['n'])
        tips = ['Kafa vuruşu oranın en iyi olan silahlar: ' + ', '.join(f"{w['w']} %{w['hp']}" for w in best) + '.']
        if most['w'] not in [b['w'] for b in best] and most['hp'] < best[0]['hp']:
            tips.append(f"En çok {most['w']} kullanıyorsun ama kafa oranı %{most['hp']}. Yakın mesafe için "
                        f"{next((b['w'] for b in best if b['w'] not in ('M24', 'Kar98k', 'AWM', 'Mosin Nagant', 'Lynx AMR')), best[0]['w'])} dene.")
        if any(b['w'] in ('M24', 'Kar98k', 'AWM', 'Mosin Nagant') for b in best):
            tips.append('Keskin nişancı tüfeğinde iyisin: uzak mesafede onu yanında taşı.')
        if cur.get('hsPct') is not None and prev.get('hsPct') and cur['hsPct'] < prev['hsPct'] * 0.7:
            tips.append(f"Kafa vuruşu oranın son maçlarda %{prev['hsPct']} → %{cur['hsPct']} düştü: nişanı göğüs değil kafa hizasında tut.")
        sec.append({'key': 'gun', 'icon': '✦', 'title': 'Silahların', 'why': 'Son 50 maçta silah silah isabet ve kafa vuruşu.',
                    'tips': tips})

    # 6. oturumlar
    if len(ses) >= 3:
        bs = max(ses, key=lambda x: (x['top10'] or 0, -(x['rank'] or 99)))
        tips = [f"En iyi oturumun {bs['start']} ({bs['n']} maç): ilk 10 oranı %{bs['top10']}, ortalama sıra #{round(bs['rank'] or 0)}."]
        last = ses[0]
        if not last['better']:
            tips.append(f"Son oturumun ({last['start']}, {last['n']} maç) ortalamanın altında: sıra #{round(last['rank'] or 0)}, maç başı hasar {last['dmg']}.")
        down = sum(1 for k in ('dmg', 'kills', 'rank') if cur.get(k) is not None and prev.get(k)
                   and ((cur[k] < prev[k]) if k != 'rank' else (cur[k] > prev[k])))
        if down >= 2:
            tips.append(f"Son maçlarda düşüş var (hasar {prev['dmg']} → {cur['dmg']}); yorgunluk ya da sinir etkisi olabilir.")
        tips.append('Üst üste 2–3 kötü maç gelince ara ver; oturumları 6–8 maçla sınırla.')
        sec.append({'key': 'ses', 'icon': '◷', 'title': 'Oyun oturumları', 'why': 'Ne zaman ve ne kadar oynadığın da sonucu etkiliyor.',
                    'tips': tips})

    week = [f['goal'] for f in focus[:2] if f.get('goal')]
    return {'summary': summary, 'sections': sec, 'week': week}


def progress_analysis(nm, ps):
    """Tüm profillerden gelişim raporu: son 10 maç ile öncekiler, 3 odak, güçlü yanlar, oturum ve silah özetleri."""
    recent, older = ps[:10], ps[10:50]
    if len(ps) < 15:
        recent, older = ps, []
    cur, prev, allv = _metric_values(recent), _metric_values(older), _metric_values(ps[:50])
    weapons = _top_weapon(ps[:50])
    gaps = sorted(((_gap(k, allv[k]) * (0.6 if k in OUTCOME else 1.0), k) for k in allv if allv[k] is not None), reverse=True)
    # aynı konunun iki ölçüsü (ilk çatışma / çatışma kazanma, öldürme / hasar) birlikte seçilmesin
    same = {'firstWin': 'fightWin', 'fightWin': 'firstWin', 'kills': 'dmg', 'dmg': 'kills', 'rank': 'top10', 'top10': 'rank',
            'alive': 'rank'}
    focus, picked = [], set()
    for g, k in gaps:
        if g <= 0.05 or len(focus) == 3:
            break
        if same.get(k) in picked:
            continue
        picked.add(k)
        f = _focus(k, allv[k], ps[:50], weapons)
        f['goal'] = _goal(k, allv[k])
        f['gap'] = round(g, 2)
        focus.append(f)
    strengths = []
    for key, name, unit, _hi, goal, _fn, _n in METRICS:
        v = allv[key]
        if v is not None and _gap(key, v) == 0:
            strengths.append(f'{name}: {fmt_val(v, unit)} (hedef {fmt_val(goal, unit)})')
    metrics = []
    for key, name, unit, hi, goal, _fn, _n in METRICS:
        c, p = cur[key], prev[key]
        trend = None
        if c is not None and p is not None and p != 0:
            ch = (c - p) / abs(p)
            trend = 'up' if (ch > 0.05) == hi and abs(ch) > 0.05 else ('down' if abs(ch) > 0.05 else 'flat')
        metrics.append({'key': key, 'name': name, 'unit': unit, 'hi': hi, 'goal': goal, 'cur': c, 'prev': p, 'all': allv[key],
                        'trend': trend})
    deaths = [p['death'] for p in ps[:50] if p['death']]
    causes = {}
    for d in deaths:
        causes[d['cause']] = causes.get(d['cause'], 0) + 1
    causes = [{'k': k, 'name': CAUSES.get(k, k), 'n': n, 'pct': _pct(n, len(deaths))} for k, n in sorted(causes.items(), key=lambda kv: -kv[1])]
    killers = {}
    for d in deaths:
        if d['w']:
            killers[d['w']] = killers.get(d['w'], 0) + 1
    ses = []
    base = allv
    for s in sessions(ps)[-8:][::-1]:
        v = _metric_values(s['ps'])
        ses.append({'start': _local(s['start']), 'n': len(s['ps']), 'rank': v['rank'], 'dmg': v['dmg'], 'kills': v['kills'],
                    'top10': v['top10'], 'better': _better(v, base)})
    series = [{'d': _local(datetime.datetime.fromisoformat(p['date'].rstrip('Z')).replace(tzinfo=datetime.timezone.utc)),
               'map': MAP_INFO.get(p['map'], (p['map'],))[0], 'mode': MODE_TR.get(p['mode'], p['mode']), 'rank': p['rank'],
               'dmg': p['dmg'], 'kills': p['kills'], 'acc': _pct(p['hits'], max(p['fired'], p['hits'])) if p['fired'] >= 20 else None,
               'first': p['first'], 'death': CAUSES.get((p['death'] or {}).get('cause'), '') if p['death'] else '',
               'by': (p['death'] or {}).get('by', ''), 'id': p['id']} for p in reversed(ps[:50])]
    first = min((p['date'] for p in ps), default='')
    kl = sorted(({'w': k, 'n': n} for k, n in killers.items()), key=lambda x: -x['n'])[:6]
    guide = play_guide(ps[:50], allv, cur, prev, causes, kl, weapons[:8], ses, focus)
    return {'development': development(ps, MAP_INFO), 'guide': guide, 'name': nm, 'n': len(ps), 'since': first[:10], 'recentN': len(recent), 'olderN': len(older), 'focus': focus,
            'strengths': strengths, 'metrics': metrics, 'causes': causes,
            'killers': sorted(({'w': k, 'n': n} for k, n in killers.items()), key=lambda x: -x['n'])[:6],
            'weapons': [{'w': w['w'], 'n': w['n'], 'dmg': w['dmg'], 'hits': w['hits'], 'hsPct': _pct(w['hs'], w['hits'])}
                        for w in weapons[:8]],
            'sessions': ses, 'series': series, 'made': datetime.datetime.now().strftime('%d.%m.%Y %H:%M')}


def build_progress(key, name='', progress=None):
    """Maçları toplar, analiz eder, raporu kaydeder. (analiz, html yolu) döner."""
    pr = progress or (lambda txt, f=None: None)
    nm, ps = progress_collect(key, name, 60, pr)
    if len(ps) < 3:
        raise ValueError('Gelişim analizi için en az 3 maç gerekli (son 14 gün).')
    pr('Analiz ediliyor…', 0.96)
    an = progress_analysis(nm, ps)
    write_json(LAST, an)
    out = write_progress_html(an)
    pr('Hazır', 1)
    return an, out


def load_last():
    try:
        with open(LAST, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return None


def write_progress_html(an):
    from .replay import REPLAYS
    os.makedirs(REPLAYS, exist_ok=True)
    out = os.path.join(REPLAYS, 'gelisim.html')
    js = json.dumps(an, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
    with open(out, 'w', encoding='utf-8') as f:
        f.write(PROGRESS_HTML.replace('__DATA__', js))
    return out


PROGRESS_HTML = r'''<!doctype html>
<html lang="tr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Gelişim Raporu · PUBG İzleyici</title>
<style>
:root{--bg:#0b0f17;--card:#151b26;--card2:#1b2332;--line:#243044;--txt:#eef2f8;--sub:#8e9bb3;--acc:#38bdf8;--ok:#34d399;--warn:#fbbf24;--bad:#f87171}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--txt);font:14px/1.5 "Segoe UI",system-ui,sans-serif}
header{display:flex;align-items:baseline;gap:14px;padding:22px 28px;border-bottom:1px solid var(--line);flex-wrap:wrap;background:linear-gradient(90deg,rgba(242,169,0,.22),rgba(56,189,248,.08) 55%,var(--bg))}
header .logo{font:700 22px "Bahnschrift","Segoe UI";color:#f2a900}
header h1{font-size:18px;margin:0}
header .s{color:var(--sub);font-size:13px}
main{max-width:1180px;margin:0 auto;padding:22px 28px 60px}
h2{font-size:15px;margin:30px 0 10px;letter-spacing:.2px;display:flex;align-items:center;gap:8px}
h2::before{content:"";width:4px;height:16px;border-radius:2px;background:linear-gradient(#f2a900,#38bdf8)}
h2 .s{color:var(--sub);font-weight:400;font-size:13px;margin-left:6px}
.focus{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:12px}
.fc{--c:var(--warn);background:linear-gradient(160deg,color-mix(in srgb,var(--c) 14%,var(--card)),var(--card) 45%);border:1px solid color-mix(in srgb,var(--c) 35%,var(--line));border-top:3px solid var(--c);border-radius:14px;padding:14px 16px}
.fc:nth-child(1){--c:var(--bad)}.fc:nth-child(2){--c:#fb923c}.fc:nth-child(3){--c:var(--warn)}
.fc .no{color:var(--c)!important}
.fc .no{color:var(--sub);font:700 12px "Segoe UI";letter-spacing:1px;text-transform:uppercase}
.fc h3{margin:2px 0 6px;font-size:17px}
.fc .why{color:#cfd3da}
.fc ol{margin:10px 0 8px;padding-left:20px}.fc li{margin:4px 0}
.sum{background:linear-gradient(100deg,rgba(242,169,0,.16),var(--card) 60%);border:1px solid rgba(242,169,0,.35);border-left:5px solid #f2a900;border-radius:14px;padding:14px 18px;margin-top:18px}
.sum .k{color:#f2a900;font:700 12px "Segoe UI";letter-spacing:1px}.sum p{margin:4px 0 8px;font-size:16px;font-weight:600}
.sum .wk span{display:inline-block;background:rgba(56,189,248,.14);color:var(--acc);border-radius:8px;padding:4px 10px;margin:2px 6px 2px 0;font-weight:600;font-size:13px}
.guide{display:grid;grid-template-columns:repeat(auto-fit,minmax(380px,1fr));gap:12px}
.gc{background:linear-gradient(160deg,color-mix(in srgb,var(--c) 12%,var(--card)),var(--card) 50%);border:1px solid color-mix(in srgb,var(--c) 30%,var(--line));border-top:3px solid var(--c);border-radius:14px;padding:14px 16px}
.gc h3{margin:0 0 4px;font-size:16px;color:var(--c)}.gc .why{color:var(--sub);font-size:13px}
.gc ul{margin:8px 0 0;padding-left:0;list-style:none}.gc li{margin:5px 0;padding-left:16px;position:relative}
.gc li::before{content:"›";position:absolute;left:0;color:var(--c);font-weight:700}
.fc .goal{background:var(--card2);border-radius:8px;padding:7px 10px;font-weight:600;color:var(--acc)}
.good{background:var(--card);border:1px solid var(--line);border-left:4px solid var(--ok);border-radius:12px;padding:10px 16px}
.good li{margin:3px 0}
table{width:100%;border-collapse:collapse;background:var(--card);border:1px solid var(--line);border-radius:12px;overflow:hidden}
th,td{padding:8px 12px;text-align:left;border-bottom:1px solid #1e2738}
th{color:var(--sub);font-weight:600;font-size:12px;background:var(--card2)}
td.n{font:600 15px "Bahnschrift","Segoe UI";white-space:nowrap}
.up{color:var(--ok)}.down{color:var(--bad)}.flat{color:var(--sub)}
.bar{height:8px;border-radius:4px;background:#222c3d;overflow:hidden;min-width:80px}.bar i{display:block;height:100%;border-radius:4px}
.two{display:grid;grid-template-columns:1fr 1fr;gap:12px}
@media(max-width:860px){.two{grid-template-columns:1fr}}
.chart{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 14px}
.chart .t{display:flex;justify-content:space-between;color:var(--sub);font-size:12px;margin-bottom:6px}
canvas{width:100%;height:170px;display:block}
.note{color:var(--sub);font-size:12px;margin-top:8px}
.tag{display:inline-block;border-radius:999px;padding:1px 8px;font-size:12px;font-weight:600}
.tw{background:#173828;color:var(--ok)}.tl{background:#3a1c1f;color:var(--bad)}.te{background:#2a2f3a;color:var(--sub)}
</style>
</head>
<body>
<header><div class="logo">PUBG</div><h1>Gelişim Raporu</h1><div class="s" id="sub"></div></header>
<main>
  <div class="sum" id="sum" hidden></div>
  <section id="development"></section>
  <h2>Bu hafta neye çalışmalısın<span class="s">En çok geride olduğun 3 alan, sırayla</span></h2>
  <div class="focus" id="focus"></div>
  <div id="gwrap" hidden><h2>Nasıl oynamalısın<span class="s">Maçlarından çıkan oyun planı</span></h2>
  <div class="guide" id="guide"></div></div>
  <h2>İyi gidenler</h2>
  <div class="good"><ul id="good"></ul></div>
  <h2>Ölçüler<span class="s" id="cmp"></span></h2>
  <table><thead><tr><th>Ölçü</th><th>Son maçlar</th><th>Önceki</th><th>Değişim</th><th>Hedef</th><th style="width:22%">Hedefe uzaklık</th></tr></thead><tbody id="mt"></tbody></table>
  <h2>Gidişat<span class="s">Her nokta bir maç, çizgi 5 maçlık ortalama (soldan sağa eskiden yeniye)</span></h2>
  <div class="two">
    <div class="chart"><div class="t"><span>Hasar</span><span id="c1s"></span></div><canvas id="c1"></canvas></div>
    <div class="chart"><div class="t"><span>Sıra (yukarı daha iyi)</span><span id="c2s"></span></div><canvas id="c2"></canvas></div>
  </div>
  <div class="two">
    <div>
      <h2>Nasıl ölüyorsun</h2>
      <table><tbody id="causes"></tbody></table>
      <div class="note" id="killers"></div>
    </div>
    <div>
      <h2>Silahların<span class="s">Son 50 maç, silahla verilen hasar</span></h2>
      <table><thead><tr><th>Silah</th><th>Maç</th><th>Hasar</th><th>Vuruş</th><th>Kafa</th></tr></thead><tbody id="wp"></tbody></table>
    </div>
  </div>
  <h2>Oturumlar<span class="s">Aralarında 2 saatten az olan maçlar bir oturum</span></h2>
  <table><thead><tr><th>Başlangıç</th><th>Maç</th><th>Ort. sıra</th><th>Hasar</th><th>Öldürme</th><th>İlk 10</th><th></th></tr></thead><tbody id="ses"></tbody></table>
  <h2>Maçlar</h2>
  <table><thead><tr><th>Tarih</th><th>Harita</th><th>Sıra</th><th>Hasar</th><th>Öld.</th><th>İsabet</th><th>İlk çatışma</th><th>Ölüm</th></tr></thead><tbody id="ml"></tbody></table>
  <div class="note">Veriler resmî PUBG API'sinden, maç bittikten sonra alınır; oyuna dokunulmaz. PUBG maçları 14 gün saklar, program her maçın özetini kendisi saklar: gelişimin daha uzun süre izlenir. Hedefler resmî ortalama değil, iyi bir oyuncunun ulaştığı çalışma hedefleridir.</div>
</main>
<script>
const D = __DATA__;
const $ = id => document.getElementById(id), esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const U = (v, u) => v == null ? '—' : u === '#' ? '#' + v : u === '%' ? '%' + v : u === 'x' ? v + 'x' : u === 'dk' ? v + ' dk' : String(v);
$('sub').textContent = `${D.name} · ${D.n} maç (${D.since} tarihinden beri) · ${D.made}`;
for (const block of D.development || []) {
  const section = document.createElement('section');
  const cells = row => row.map(v => '<td>' + esc(v == null ? '—' : v) + '</td>').join('');
  section.innerHTML = '<h2>' + esc(block.title) + '</h2><div style="overflow:auto"><table><thead><tr>' +
    block.cols.map(c => '<th>' + esc(c) + '</th>').join('') + '</tr></thead><tbody>' +
    block.rows.map(row => '<tr>' + cells(row) + '</tr>').join('') + '</tbody></table></div>' +
    '<div class="note">' + (block.rows.length ? '' : 'Bu dönem için veri yok. ') + esc(block.note) + '</div>';
  if (block === D.development[0]) {
    section.querySelectorAll('tbody tr').forEach((row, index) => {
      const values = block.rows[index], peak = Math.max(values[1] || 0, values[2] || 0, 1);
      for (const j of [1, 2]) {
        if (values[j] == null) continue;
        const bar = document.createElement('div');
        bar.style.cssText = 'height:5px;margin-top:5px;border-radius:4px;background:' +
          (j === 1 ? 'var(--acc)' : 'var(--sub)') + ';width:' + (100 * values[j] / peak) + '%';
        row.cells[j].appendChild(bar);
      }
    });
  }
  $('development').appendChild(section);
}
$('focus').innerHTML = D.focus.length ? D.focus.map((f, i) => `<div class="fc"><div class="no">Odak ${i + 1}</div><h3>${esc(f.title)}</h3>
  <div class="why">${esc(f.why)}</div><ol>${f.steps.map(s => `<li>${esc(s)}</li>`).join('')}</ol>
  ${f.goal ? `<div class="goal">Hedef: ${esc(f.goal)}</div>` : ''}</div>`).join('')
  : '<div class="good">Tüm ölçülerde hedeftesin. Hedefleri yükseltmenin zamanı.</div>';
const G = D.guide, GC = {land: '#f87171', close: '#fb923c', pos: '#a78bfa', first: '#f472b6', gun: '#2dd4bf', ses: '#818cf8'};
if (G) {
  $('sum').hidden = false;
  $('sum').innerHTML = `<div class="k">★ ÖZET</div><p>${esc(G.summary)}</p>` +
    (G.week.length ? `<div class="wk">Bu hafta sadece: ${G.week.map((w, i) => `<span>${i + 1}. ${esc(w)}</span>`).join('')}</div>` : '');
  if (G.sections.length) {
    $('gwrap').hidden = false;
    $('guide').innerHTML = G.sections.map(g => `<div class="gc" style="--c:${GC[g.key] || 'var(--acc)'}"><h3>${esc(g.icon)}  ${esc(g.title)}</h3>
      <div class="why">${esc(g.why)}</div><ul>${g.tips.map(t => `<li>${esc(t)}</li>`).join('')}</ul></div>`).join('');
  }
}
$('good').innerHTML = (D.strengths.length ? D.strengths : ['Henüz hedefe ulaşan ölçü yok; odaklara çalıştıkça burası dolacak.']).map(s => `<li>${esc(s)}</li>`).join('');
$('cmp').textContent = D.olderN ? `Son ${D.recentN} maç ile önceki ${D.olderN} maç` : 'Karşılaştırma için en az 15 maç gerekli';
$('mt').innerHTML = D.metrics.map(m => {
  const v = m.all, g = m.goal;
  let p = v == null ? 0 : (m.hi ? v / g : g / Math.max(v, 0.01)); p = Math.max(0.05, Math.min(1, p));
  const col = p >= 1 ? 'var(--ok)' : p >= .75 ? 'var(--warn)' : 'var(--bad)';
  const tr = m.trend === 'up' ? '<span class="up">▲ iyileşti</span>' : m.trend === 'down' ? '<span class="down">▼ geriledi</span>' : m.trend === 'flat' ? '<span class="flat">● aynı</span>' : '<span class="flat">—</span>';
  return `<tr><td>${esc(m.name)}</td><td class="n">${U(m.cur, m.unit)}</td><td class="n" style="color:var(--sub)">${U(m.prev, m.unit)}</td><td>${tr}</td>
    <td class="n" style="color:var(--sub)">${U(g, m.unit)}</td><td><div class="bar"><i style="width:${p * 100}%;background:${col}"></i></div></td></tr>`;
}).join('');
function chart(id, key, invert, col) {
  const c = $(id), r = c.getBoundingClientRect(), dpr = devicePixelRatio || 1;
  c.width = r.width * dpr; c.height = r.height * dpr;
  const g = c.getContext('2d'); g.scale(dpr, dpr);
  const pts = D.series.map(s => s[key]), n = pts.length, w = r.width, h = r.height;
  const vals = pts.filter(v => v != null); if (!vals.length) return;
  const max = Math.max(...vals) * 1.08 || 1, min = invert ? 1 : 0;
  const X = i => 8 + i * (w - 16) / Math.max(1, n - 1), Y = v => invert ? 6 + (v - min) / (max - min) * (h - 14) : h - 8 - v / max * (h - 16);
  g.strokeStyle = '#1e2738'; g.lineWidth = 1;
  for (let i = 1; i < 4; i++) { g.beginPath(); g.moveTo(0, h * i / 4); g.lineTo(w, h * i / 4); g.stroke(); }
  g.fillStyle = col + '88';
  pts.forEach((v, i) => { if (v != null) { g.beginPath(); g.arc(X(i), Y(v), 2.6, 0, 7); g.fill(); } });
  g.strokeStyle = col; g.lineWidth = 2.2; g.beginPath(); let st = false;
  pts.forEach((v, i) => { const win = pts.slice(Math.max(0, i - 4), i + 1).filter(x => x != null); if (!win.length) return;
    const a = win.reduce((s, x) => s + x, 0) / win.length; st ? g.lineTo(X(i), Y(a)) : g.moveTo(X(i), Y(a)); st = true; });
  g.stroke();
  return vals;
}
const draw = () => {
  const a = chart('c1', 'dmg', false, '#38bdf8'), b = chart('c2', 'rank', true, '#34d399');
  if (a) $('c1s').textContent = 'ort. ' + Math.round(a.reduce((s, x) => s + x, 0) / a.length);
  if (b) $('c2s').textContent = 'ort. #' + (b.reduce((s, x) => s + x, 0) / b.length).toFixed(1);
};
draw(); addEventListener('resize', draw);
$('causes').innerHTML = D.causes.map(c => `<tr><td>${esc(c.name)}</td><td class="n">${c.n}</td><td style="width:40%"><div class="bar"><i style="width:${c.pct}%;background:var(--bad)"></i></div></td><td class="n">%${c.pct}</td></tr>`).join('');
$('killers').textContent = D.killers.length ? 'Seni en çok öldüren silahlar: ' + D.killers.map(k => `${k.w} (${k.n})`).join(', ') : '';
$('wp').innerHTML = D.weapons.map(w => `<tr><td>${esc(w.w)}</td><td class="n">${w.n}</td><td class="n">${w.dmg}</td><td class="n">${w.hits}</td><td class="n">${w.hsPct == null ? '—' : '%' + w.hsPct}</td></tr>`).join('');
$('ses').innerHTML = D.sessions.map(s => `<tr><td>${esc(s.start)}</td><td class="n">${s.n}</td><td class="n">${s.rank == null ? '—' : '#' + s.rank}</td>
  <td class="n">${s.dmg ?? '—'}</td><td class="n">${s.kills ?? '—'}</td><td class="n">${s.top10 == null ? '—' : '%' + s.top10}</td>
  <td>${s.better ? '<span class="up">ortalamanın üstünde</span>' : '<span class="down">ortalamanın altında</span>'}</td></tr>`).join('');
const FR = {won: '<span class="tag tw">kazandın</span>', lost: '<span class="tag tl">kaybettin</span>', even: '<span class="tag te">berabere</span>'};
$('ml').innerHTML = D.series.slice().reverse().map(s => `<tr><td>${esc(s.d)}</td><td>${esc(s.map)} <span style="color:var(--sub)">${esc(s.mode)}</span></td>
  <td class="n">#${s.rank ?? '?'}</td><td class="n">${s.dmg}</td><td class="n">${s.kills}</td><td class="n">${s.acc == null ? '—' : '%' + s.acc}</td>
  <td>${FR[s.first] || '<span style="color:var(--sub)">çatışma yok</span>'}</td><td style="color:var(--sub)">${esc(s.death)}${s.by ? ' · ' + esc(s.by) : ''}</td></tr>`).join('');
</script>
</body>
</html>
'''
