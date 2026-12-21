import json
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

_sandbox = tempfile.TemporaryDirectory()
with patch.dict(os.environ, LOCALAPPDATA=_sandbox.name):
    from pubg_izleyici import profiles, recovery
    from pubg_izleyici.pubg import coach, progress, replay
    from pubg_izleyici.pubg.insights import development, drop_report, drop_text, timeline


def sample_match():
    start = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(minutes=10)
    me = dict(accountId='a', name='Oyuncu', teamId=1, location=dict(x=1000, y=1000))
    enemy = dict(accountId='b', name='Rakip', teamId=2, location=dict(x=2000, y=2000))
    m = dict(aid='a', id='one', map='Baltic_Main', mode='solo', type='official', ranks={}, date=start.isoformat().replace('+00:00', 'Z'),
             rank=5, kills=1, dmg=90, dur=70)

    def event(t, kind, **fields):
        return dict(_T=kind, _D=(start + timedelta(seconds=t)).isoformat().replace('+00:00', 'Z'), **fields)

    events = [event(0, 'LogMatchStart'), event(5, 'LogParachuteLanding', character=me),
              event(12, 'LogPlayerTakeDamage', attacker=me, victim=enemy, damageTypeCategory='Damage_Gun',
                    damage=90, damageCauserName='TestGun', damageReason='HeadShot'),
              event(13, 'LogPlayerMakeGroggy', attacker=me, victim=enemy),
              event(14, 'LogPlayerKillV2', killer=me, victim=enemy),
              event(59, 'LogPlayerMakeGroggy', attacker=enemy, victim=me),
              event(60, 'LogPlayerKillV2', killer=enemy, victim=me), event(70, 'LogMatchEnd')]
    rows = [dict(ts=start.timestamp() + i, fps=50 if i == 59 else 120, low1=30, st=int(i == 59), ping=35 if i == 15 else None,
                 loss=0, cpu_t=70, gpu_t=75, cpu=30, core=65, gpu=99, bound='GPU') for i in range(1, 61)]
    return m, events, rows


class PlayerTests(unittest.TestCase):
    def test_timeline_gap(self):
        result = timeline([(0, 'İniş'), (9, 'Ölüm')], [dict(t=6.9, fps=15, st=1)])
        self.assertFalse(any('fps' in event for event in result))

    def test_drop_signals(self):
        rows = [dict(fps=100)] * 10 + [dict(fps=59, gpu=98, st=2), dict(fps=60, core=99), dict(fps=30, bound='Limit')]
        report = drop_report(rows)
        self.assertEqual(report['drops'], 3)
        self.assertEqual(report['stalls'], 2)
        self.assertEqual(report['signs']['FPS sınırı'], 1)
        self.assertIn('GPU', drop_text(report))
        self.assertIsNone(drop_report(rows[:9]))

    def test_week_boundaries(self):
        def match(age, dmg, samples=30):
            return dict(date=(datetime(2026, 5, 15, 12) - timedelta(days=age)).isoformat(), dmg=dmg, kills=1,
                        hits=2, fired=4, won=0, lost=0, rank=None, map='test',
                        weapons=[dict(w='AK', hits=2, hs=1, dmg=dmg)],
                        perf=dict(samples=samples, st=1, fpsSum=dmg * samples, fightFps=None))
        sections = development([match(0, 100), match(6, 200), match(7, 90), match(13, 70), match(14, 10)],
                               {}, date(2026, 5, 15))
        self.assertEqual(sections[0]['rows'][0][1:], [150, 80, 70])
        self.assertIsNone(sections[0]['rows'][3][1])
        self.assertEqual(sections[2]['rows'][0], ['AK', 2, 4, 50, 150, 80, 2])
        maps = development([match(2, 100), match(3, 200, 90)], {})[1]['rows']
        self.assertEqual(maps[0][4:], [175, None, 1])

    def test_missing_data(self):
        sections = development([], {})
        self.assertTrue(all(r[1:] == [None, None, None] for r in sections[0]['rows']))
        self.assertFalse(sections[1]['rows'])
        self.assertFalse(sections[2]['rows'])

    def test_coach_and_progress(self):
        m, events, rows = sample_match()
        with patch.object(coach, 'weapon_names', return_value={}), patch.object(replay, 'weapon_names', return_value={}), \
                patch.object(coach, 'perf_rows', return_value=rows) as get:
            rep = coach.coach_report(events, m, replay.replay_data(events, m))
            self.assertEqual(get.call_args.args[1], rows[-1]['ts'])
            self.assertEqual(rep['perf']['pingAvg'], 35)
            self.assertIsNone(rep['perf']['beforeDeath']['pingMax'])
            self.assertEqual([x['kind'] for x in rep['timeline']], ['İniş', 'Çatışma', 'Devirme', 'Öldürme', 'Devrilme', 'Ölüm'])
            self.assertEqual(rep['timeline'][-1]['minimum'], 50)
            self.assertEqual(rep['timeline'][-1]['stalls'], 1)
            prof = progress.match_profile(m, events)
            an = progress.progress_analysis('Test', [prof] * 3)
            self.assertEqual(an['development'][1]['rows'][0][3], 3)
            json.dumps(an, allow_nan=False)
            with tempfile.TemporaryDirectory() as folder, patch.object(replay, 'REPLAYS', folder):
                html = Path(progress.write_progress_html(an)).read_text('utf8')
                self.assertIn('Silah gelişimi', html)
                self.assertNotIn('__DATA__', html)


class ProfileTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ini = Path(tmp.name) / 'GameUserSettings.ini'
        self.ini.write_bytes(b'[ScalabilityGroups]\r\nsg.EffectsQuality=3\r\n; Test\r\nOther=4\r\n')
        for module, key, path in [(profiles, 'INI', self.ini), (recovery, 'INI', self.ini),
                                  (profiles, 'FILE', self.ini.with_suffix('.json')), (recovery, 'BACKUP', self.ini.with_suffix('.bak'))]:
            patcher = patch.object(module, key, path)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_backup_restore(self):
        previous = self.ini.read_bytes()

        def snapshot():
            return {'ini': self.ini.read_bytes().decode()}

        with patch.object(recovery, 'game_open', return_value=False), patch.object(profiles, 'game_open', return_value=False), \
                patch.object(recovery, 'snapshot', snapshot):
            profiles.apply_profile(profiles.presets({})['Performans'], profiles.current())
            self.assertEqual(self.ini.read_bytes(), previous.replace(b'Quality=3', b'Quality=0'))
            recovery.restore()
            self.assertEqual(self.ini.read_bytes(), previous)

    def test_validation(self):
        for values in ({'Other': 3}, {'sg.EffectsQuality': 8}, {'sg.EffectsQuality': True}, {'sg.EffectsQuality': '0\nOther=2'}):
            with self.assertRaises(ValueError):
                profiles.apply_profile(values, {})
        with self.assertRaises(ValueError):
            profiles.graphics('sg.EffectsQuality=1\nsg.EffectsQuality=3')

    def test_save_and_hardware(self):
        hw = {'gpus': [dict(name='Kart', vram=12288)]}
        profiles.save('Akşam', hw, profiles.current())
        self.assertEqual(profiles.saved()['Akşam']['values'], profiles.current())
        self.assertIn('Kart', profiles.saved()['Akşam']['hardware'])
        self.assertEqual(profiles.presets(hw)['Dengeli']['sg.TextureQuality'], 3)
        self.assertEqual(profiles.presets({})['Dengeli']['sg.TextureQuality'], 1)

    def test_game_open(self):
        with patch.object(recovery, 'game_open', return_value=True), self.assertRaises(RuntimeError):
            profiles.apply_profile(profiles.presets({})['Dengeli'], profiles.current())
        self.assertFalse(recovery.BACKUP.exists())
