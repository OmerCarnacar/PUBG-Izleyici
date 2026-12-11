# Yayıncı karşılaşmaları: seni yayında deviren/öldüren ya da senin devirdiğin yayıncılar (PUBG Report verisi)
# pubg.report yayıncıların maçlarını resmî PUBG API'siyle eşleştirir; her karşılaşma için Twitch kaydı ve dakikası verir.
import datetime
import json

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
