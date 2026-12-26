# Yayıncı karşılaşmaları: seni yayında deviren/öldüren ya da senin devirdiğin yayıncılar (PUBG Report verisi)
# pubg.report yayıncıların maçlarını resmî PUBG API'siyle eşleştirir; her karşılaşma için Twitch kaydı ve dakikası verir.
import bisect
import collections
import datetime
import json
from ..storage import write_json
import math
import os
import time
import urllib.error

from ..config import DATA
from .replay import MAP_INFO, MODE_TR, http_bytes, weapon_names

API = 'https://api.pubg.report/v1/players/{}/streams'
EVENTS = {'LogPlayerMadeGroggy': 'devirdi', 'LogPlayerKillV2': 'öldürdü', 'LogPlayerKill': 'öldürdü'}


def _secs(diff):
    """'00:20:27' → 1227"""
    try:
        h, m, s = (int(x) for x in diff.split(':'))
        return h * 3600 + m * 60 + s
    except (ValueError, AttributeError):
        return 0


def vod_url(video_id, diff, lead=15):
    """Twitch kaydının o ana giden adresi; yayın gecikmesi için birkaç saniye önceden başlar."""
    vid = str(video_id).lstrip('v')
    t = max(0, _secs(diff) - lead)
    return f'https://www.twitch.tv/videos/{vid}?t={t // 3600}h{t % 3600 // 60}m{t % 60}s'


def streamer_encounters(aid, me=''):
    """Hesabın yayıncılarla karşılaşmaları, yeniden eskiye. Twitch kayıtları birkaç hafta sonra silinebilir."""
    data = json.loads(http_bytes(API.format(aid), 30, headers={'Accept': 'application/json'}) or b'{}') or {}
    wn = weapon_names()
    out = []
    for evs in data.values():
        for e in evs or []:
            if not e.get('VideoID'):
                continue
            mine_victim = (e.get('Victim') or '').lower() == me.lower() if me else True
            streamer = e.get('Killer') if mine_victim else e.get('Victim')
            act = EVENTS.get(e.get('Event'), 'vurdu')
            try:
                t = datetime.datetime.fromisoformat(e['TimeEvent'].rstrip('Z')).replace(tzinfo=datetime.timezone.utc).astimezone()
            except (KeyError, ValueError):
                t = None
            out.append({'streamer': streamer or '?', 'you_victim': mine_victim,
                        'what': f'{streamer} seni {act}' if mine_victim else f'Sen {streamer} adlı yayıncıyı {act.replace("dirdi", "dirdin").replace("dürdü", "dürdün")}',
                        'when': t.strftime('%d.%m.%Y %H:%M') if t else '', 'ts': e.get('TimeEvent', ''),
                        'map': MAP_INFO.get(e.get('Map'), (e.get('Map') or '',))[0], 'mode': MODE_TR.get(e.get('Mode'), e.get('Mode') or ''),
                        'weapon': wn.get(e.get('DamageCauser'), e.get('DamageCauser') or ''), 'dist': e.get('Distance'),
                        'url': vod_url(e['VideoID'], e.get('TimeDiff')), 'match': e.get('MatchID')})
    out.sort(key=lambda x: x['ts'], reverse=True)
    return out


# ---------------- Derin tarama: maçında yayında olan yayıncılar ve sana en çok yaklaştıkları an ----------------
# PUBG Report'ta "bu maçtaki yayıncılar" sorgusu yok. Bunun yerine her maçta sana yakın geçen oyuncuların kayıtlarına bakılır:
# bir yayıncı onlardan biriyle çatıştıysa o maçta yayındaydı demektir. Sonra yayıncının sana en yakın anı telemetriden bulunur
# (sadece ikiniz de yere indikten sonra; uçak ve başlangıç adası sayılmaz) ve Twitch kaydında o an hesaplanır.
DEEPDIR = os.path.join(DATA, 'yayinci')
DV = 5  # önbellek biçimi
NEAR_M = 500  # yerdeyken bu mesafeden yakın geçen oyuncuların kayıtlarına bakılır
FRESH_H = 24  # bu kadar saatten yeni maçlar önbelleğe yazılmaz: PUBG Report kayıtları maçtan saatler sonra gelir
FAIL_MAX = 5  # bir maçta bu kadar hesaba ulaşılamazsa tarama durur (site kapalı)
NEAR_MAX = 30  # maç başına en yakın bu kadar oyuncu (PUBG Report'u yormamak ve hızlı olmak için)


def _ts(s):
    return datetime.datetime.fromisoformat(s.replace('Z', '')[:19]).replace(tzinfo=datetime.timezone.utc)


class _Report:
    """PUBG Report oyuncu kayıtları; tarama boyunca önbellekli, siteyi yormamak için istekler arası kısa bekleme."""
    def __init__(self):
        self.c, self.busy, self.failed = {}, set(), set()

    def get(self, aid):
        if aid not in self.c and aid not in self.busy:
            self.busy.add(aid)
            self.c[aid] = {}
            for _ in range(3):
                try:
                    self.c[aid] = json.loads(http_bytes(API.format(aid), 30, headers={'Accept': 'application/json'}) or b'{}') or {}
                    break
                except urllib.error.HTTPError as e:
                    if e.code == 404:
                        break
                    time.sleep(3)
                except Exception:
                    time.sleep(3)
            else:
                self.failed.add(aid)  # ulaşılamadı: "kayıt yok" sayılmaz
            time.sleep(0.1)
        return self.c.get(aid, {})

    def take_failed(self):
        """Ulaşılamayan hesap sayısı; bunlar unutulur ki sonraki maçta yeniden sorulsun."""
        bad, self.failed = self.failed, set()
        for aid in bad:
            self.c.pop(aid, None)
            self.busy.discard(aid)
        return len(bad)


def _scan_match(m, events, me, rep):
    """Bir maçta yayında olanlar: [{streamer, dist, when, url, ...}], yayıncı başına bir kayıt."""
    land, dead, tr, ids = {}, {}, {}, {}
    for e in events:
        T = e.get('_T')
        if T == 'LogParachuteLanding':
            land.setdefault((e.get('character') or {}).get('accountId'), _ts(e['_D']))
        elif T == 'LogPlayerKillV2':
            dead.setdefault((e.get('victim') or {}).get('accountId'), _ts(e['_D']))
        elif T == 'LogPlayerPosition':
            ch = e.get('character') or {}
            a = ch.get('accountId') or ''
            if a and not a.startswith('ai.'):
                tr.setdefault(a, []).append((_ts(e['_D']), ch['location']['x'], ch['location']['y']))
                ids[ch.get('name')] = a
    mine = tr.get(me)
    if not mine:
        return []
    mt = [p[0] for p in mine]

    def closest(a, ground=True):
        """İkiniz de yerdeyken ve hayattayken en yakın mesafe (m) ve anı. ground=False: uçak dahil her an
        (sadece o maçta kimlerin kayıtlarına bakılacağını seçmek için; daha çok yayıncı bulunur)."""
        lo = max(land.get(a), land.get(me)) if ground and land.get(a) and land.get(me) else None
        hi = min(x for x in (dead.get(a), dead.get(me)) if x) if ground and (dead.get(a) or dead.get(me)) else None
        best = (1e9, None)
        for t, x, y in tr.get(a, []):
            if (lo and t < lo) or (hi and t > hi):
                continue
            i = bisect.bisect_left(mt, t)
            for j in (i - 1, i):
                if 0 <= j < len(mine) and abs((mine[j][0] - t).total_seconds()) <= 12:
                    d = math.dist((x, y), (mine[j][1], mine[j][2])) / 100
                    if d < best[0]:
                        best = (d, t)
        return best

    dist = sorted((closest(a)[0], a) for a in tr if a != me)
    near = [a for d, a in dist if d < NEAR_M][:NEAR_MAX]
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(rep.get, near))
    # PUBG Report'ta bir oyuncunun kaydı, o oyuncunun BAŞKA yayıncıların yayınında göründüğü anlardır:
    # kayıttaki karşı taraf yayıncıdır. Aynı yayından gelen kayıtlarda en çok geçen karşı taraf seçilir.
    name_of = {a: n for n, a in ids.items()}
    videos = {}
    for a in near:
        own = name_of.get(a)
        for e in rep.get(a).get(m['id'], []):
            if not e.get('VideoID'):
                continue
            other = e.get('Victim') if e.get('Killer') == own else e.get('Killer')
            if other in ids:
                videos.setdefault(e['VideoID'], {'e': e, 'n': collections.Counter()})['n'][other] += 1
    out = []
    for vid, v in videos.items():
        e, s = v['e'], v['n'].most_common(1)[0][0]
        if ids[s] == me:
            continue
        d, t = closest(ids[s])
        if t is None:
            continue
        off = _secs(e.get('TimeDiff')) + int((t - _ts(e['TimeEvent'])).total_seconds())
        lt = t.astimezone()
        out.append({'streamer': s, 'dist': round(d), 'when': lt.strftime('%d.%m.%Y %H:%M'), 'match': m['id'],
                    'map': MAP_INFO.get(m['map'], (m['map'],))[0], 'mode': MODE_TR.get(m['mode'], m['mode']),
                    'url': vod_url(vid, f'{off // 3600}:{off % 3600 // 60}:{off % 60}', 20), 'twitch': e.get('TwitchID')})
    return out


def _read_cache(path):
    """Taranmış maçın sonuçları; dosya yoksa, bozuksa ya da eski biçimdeyse None."""
    try:
        with open(path, encoding='utf-8') as f:
            c = json.load(f)
        return c['found'] if c.get('v') == DV else None
    except (OSError, ValueError, KeyError, AttributeError):
        return None


def _is_fresh(m):
    try:
        return (datetime.datetime.now(datetime.timezone.utc) - _ts(m['date'])).total_seconds() < FRESH_H * 3600
    except (KeyError, ValueError):
        return False


def deep_scan(key, name='', limit=100, progress=None):
    """Son maçlarında yayında olan yayıncılar. Taranmış maçlar diske yazılır; sonraki taramada sadece yeni maçlar indirilir."""
    from .replay import match_summary, recent_matches
    pr = progress or (lambda txt, f=None: None)
    os.makedirs(DEEPDIR, exist_ok=True)
    aid, nm, ids = recent_matches(key, name, limit)
    rep, res = _Report(), []
    for i, mid in enumerate(ids):
        pth = os.path.join(DEEPDIR, mid + '.json')
        cached = _read_cache(pth)
        if cached is not None:
            res += cached
            continue
        pr(f'Maç {i + 1}/{len(ids)} taranıyor (yakınındaki oyuncular)…', i / max(1, len(ids)))
        try:
            m = match_summary(mid, key, aid)
            if not m.get('tel'):
                continue
            events = json.loads(http_bytes(m['tel'], 120))
            found = _scan_match(m, events, aid, rep)
            del events
        except Exception:
            continue  # bu maç sonraki taramada yeniden denenir
        failed = rep.take_failed()
        if failed >= FAIL_MAX:
            raise ConnectionError('PUBG Report\'a ulaşılamıyor, biraz sonra tekrar dene. Taranan maçlar kaydedildi.')
        if not failed and not _is_fresh(m):
            write_json(pth, {'v': DV, 'found': found})
        res += found
    pr('Hazır', 1)
    return aid, nm, sorted(res, key=lambda x: x['dist'])


def load_deep():
    """Önceki derin taramaların sonuçları (internet gerekmez), maç kimliğine göre."""
    out = {}
    try:
        files = os.listdir(DEEPDIR)
    except OSError:
        return out
    for fn in files:
        for x in _read_cache(os.path.join(DEEPDIR, fn)) or []:
            out.setdefault(x['match'], []).append(x)
    return out
