# Windows optimizasyonu, başlangıç programları, yayıncı taraması ve parçalanan fonksiyonların testleri.
# Hiçbiri sistemi değiştirmez: kayıt defteri yazan testler sadece kendi geçici anahtarını kullanır, yönetici
# isteyen kısımlar PowerShell çalıştırılmadan denetlenir.
import json
import os
import subprocess
import tempfile
import types
import unittest
import winreg
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch

_sandbox = tempfile.TemporaryDirectory()
with patch.dict(os.environ, LOCALAPPDATA=_sandbox.name):
    from pubg_izleyici import app, hardware, monitor, startup, winopt
    from pubg_izleyici.ui import settings
    from pubg_izleyici.ui.replays import ReplayView
    from pubg_izleyici.pubg import coach, streams

LIM = {'hot': 90, 'vfull': 15000, 'hz': 165, 'cap': 157}
TEST_KEY = r'Software\PUBGIzleyiciTest'


def ps_parse_errors(script):
    """PowerShell betiğindeki yazım hataları (çalıştırmadan, sadece ayrıştırarak)."""
    with tempfile.NamedTemporaryFile('w', suffix='.ps1', delete=False, encoding='utf-8-sig') as f:
        f.write(script)
    try:
        r = subprocess.run(['powershell.exe', '-NoProfile', '-Command',
                            f"$e=$null; [void][System.Management.Automation.Language.Parser]::ParseFile('{f.name}',[ref]$null,[ref]$e); "
                            "$e | % { $_.Message }"], capture_output=True, text=True, timeout=60)
        return r.stdout.strip()
    finally:
        os.remove(f.name)


def net(**kw):
    return {'n': 10, 'loss': 0, 'jit': 0, 'down': 0, 'ping': 20, **kw}


class Diagnosis(unittest.TestCase):
    def test_bound(self):
        self.assertEqual(monitor.frame_bound([], 0, None, 0, 157), '-')
        self.assertEqual(monitor.frame_bound([6.0], 155, 0.5, 50, 157), 'Limit')
        self.assertEqual(monitor.frame_bound([6.0], 60, None, 50, 157), 'Limit')
        self.assertEqual(monitor.frame_bound([4.0], 250, 0.95, 99, 157), 'GPU')
        self.assertEqual(monitor.frame_bound([4.0], 250, 0.5, 50, 157), 'CPU')
        self.assertEqual(monitor.frame_bound([4.0], 250, 0.8, 50, 157), 'Karışık')
        self.assertEqual(monitor.frame_bound([4.0], 250, None, 97, 157), 'GPU')
        self.assertEqual(monitor.frame_bound([4.0], 250, None, 85, 157), '-')

    def test_stall_reason_order(self):
        top = [(30.0, 'chrome.exe')]
        self.assertIn('ısınması', monitor.stall_reason(95, 500, 16000, top, 100, LIM))
        self.assertIn('disk', monitor.stall_reason(60, 500, 16000, top, 100, LIM))
        self.assertEqual(monitor.stall_reason(60, 0, 16000, top, 100, LIM), 'VRAM dolu')
        self.assertIn('chrome.exe', monitor.stall_reason(60, 0, 0, top, 100, LIM))
        self.assertIn('çekirdeği', monitor.stall_reason(60, 0, 0, [(2.0, 'x')], 100, LIM))
        self.assertIn('donanım normal', monitor.stall_reason(60, 0, 0, [], 50, LIM))

    def base(self, **kw):
        return {'cpu_t': 60, 'g_t': 60, 'hs': 70, 'vram': 1000, 'net': net(), 'ram_free': 20000, 'st10': 0, 'core_max': 50,
                'game': True, 'fps': 150, 'bound': 'GPU', **kw}

    def test_no_issues(self):
        self.assertEqual(monitor.live_issues(self.base(), LIM), [])

    def test_issues(self):
        iss = monitor.live_issues(self.base(cpu_t=95, hs=105, st10=4, net=net(loss=12), fps=200, ram_free=1000), LIM)
        text = ' '.join(iss)
        for part in ('İşlemci 95°C', 'Ekran kartı çok sıcak', 'RAM dolu', '4 takılma', 'Ağ sorunu', 'ekran hızını'):
            self.assertIn(part, text)

    def test_light_loss_and_download(self):
        text = ' '.join(monitor.live_issues(self.base(net=net(loss=2, down=50)), LIM))
        self.assertIn('hafif paket kaybı', text)
        self.assertIn('indirme', text)
        self.assertEqual(monitor.live_issues(self.base(net=net(down=50), game=False), LIM), [])


class Coach(unittest.TestCase):
    def test_merge_fights(self):
        self.assertEqual(coach.merge_fights([]), [])
        self.assertEqual(coach.merge_fights([30, 5, 12, 50, 55]), [[5, 12], [30, 30], [50, 55]])


class RecommendedIni(unittest.TestCase):
    INI = ('[ScalabilityGroups]\nsg.ShadowQuality=4\nsg.TextureQuality=0\nsg.ResolutionQuality=80.000000\n'
           'FullscreenMode=1\nPreferredFullscreenMode=1\nLastConfirmedFullscreenMode=0\nFpsCameraFov=90.000000\n'
           'InGameFrameRateLimitType=Unlimited\nInGameCustomFrameRateLimit=0.000000\nFrameRateLimit=0.000000\n'
           'LobbyFrameRateLimitType=Unlimited\nEffectSoundVolume=50.000000\nbUseVSync=True\nbSharpen=False\nGraphicsAPI=DX12\n')

    def parse(self, txt):
        return dict(line.split('=', 1) for line in txt.splitlines() if '=' in line)

    def test_fixes_everything(self):
        d = self.parse(self.INI)
        txt, msgs = hardware.recommended_ini(self.INI, d, 16, 157)
        out = self.parse(txt)
        self.assertEqual(out['sg.ShadowQuality'], '0')
        self.assertEqual(out['sg.TextureQuality'], '3')
        self.assertEqual(out['sg.ResolutionQuality'], '100.000000')
        self.assertEqual(out['FullscreenMode'], '0')
        self.assertEqual(out['FpsCameraFov'], '103.000000')
        self.assertEqual(out['InGameFrameRateLimitType'], 'Customizable')
        self.assertEqual(out['InGameCustomFrameRateLimit'], '157.000000')
        self.assertEqual(out['LobbyFrameRateLimitType'], 'Fixed_60')
        self.assertEqual(out['bUseVSync'], 'False')
        self.assertEqual(out['bSharpen'], 'True')
        self.assertNotIn('GraphicsAPI', out)
        self.assertTrue(any('DirectX 12' in m for m in msgs))

    def test_idempotent(self):
        txt, _ = hardware.recommended_ini(self.INI, self.parse(self.INI), 16, 157)
        again, msgs = hardware.recommended_ini(txt, self.parse(txt), 16, 157)
        self.assertEqual(again, txt)
        self.assertEqual(msgs, [])

    def test_texture_by_vram(self):
        self.assertEqual(hardware._texture_range(16), (3, 3, 4))
        self.assertEqual(hardware._texture_range(8), (2, 2, 3))
        self.assertEqual(hardware._texture_range(4), (1, 0, 1))

    def test_keeps_crlf_and_unknown_keys(self):
        ini = 'MouseSensitivity=42\r\nbUseVSync=True\r\n'
        txt, _ = hardware.recommended_ini(ini, self.parse(ini), 16, 157)
        self.assertIn('MouseSensitivity=42\r\n', txt)
        self.assertIn('bUseVSync=False\r\n', txt)


class WindowsOptimization(unittest.TestCase):
    def check(self, regs, power=0, extra=None, crashes=0):
        def fake_reg(root, path, name):
            return regs.get(name, regs.get(path.rsplit('\\', 1)[-1]))
        with patch.object(winopt, 'reg', fake_reg), patch.object(winopt, '_power_ac', return_value=power), \
                patch.object(winopt, '_extra', return_value=extra or {}), patch.object(winopt, '_amd_crashes', return_value=crashes), \
                patch.object(winopt.os.path, 'exists', return_value=False):
            return {r[1]: r for r in winopt.check_windows()}

    def test_all_good(self):
        good = {'Start': 4, 'AllowTelemetry': 0, 'Enabled': 0, 'SilentInstalledAppsEnabled': 0, 'LetAppsRunInBackground': 2,
                'DODownloadMode': 0, 'CpuPriorityClass': 3, 'HibernateEnabled': 0}
        res = self.check(good, extra={'gpu': [{'n': 'AMD Radeon RX 9070 XT', 'v': '1', 'd': '01.01.2026'}]})
        bad = [r for r in res.values() if r[0] in ('warn', 'bad')]
        self.assertEqual(bad, [])

    def test_problems_found(self):
        res = self.check({'Start': 2}, power=1, crashes=2,
                         extra={'eee': 'Ethernet', 'apps': ['Microsoft.BingNews'],
                                'gpu': [{'n': 'MuMuPlayer Virtual Display Adapter', 'v': '1', 'd': ''},
                                        {'n': 'AMD Radeon RX 9070 XT', 'v': '1', 'd': ''}]})
        self.assertEqual(res["Telemetri (Microsoft'a veri gönderme)"][0], 'warn')
        self.assertEqual(res['USB seçmeli askıya alma'][0], 'warn')
        self.assertEqual(res['Ağ kartı enerji tasarrufu'][2], 'Ethernet')
        self.assertIn('Haberler', res['Gereksiz hazır uygulamalar'][2])
        self.assertEqual(res['Sanal ekran kartı'][0], 'warn')
        self.assertIn('2 kez', res['Ekran kartı sürücüsü (AMD Radeon RX 9070 XT)'][4])

    def test_script_parses(self):
        for vbs in (False, True):
            s = winopt._script(vbs)
            self.assertIn('Checkpoint-Computer', s)
            self.assertEqual('EnableVirtualizationBasedSecurity' in s, vbs)
            self.assertEqual(ps_parse_errors(s), '')

    def test_uac_cancelled(self):
        with patch.object(winopt.subprocess, 'run', return_value=types.SimpleNamespace(stdout='iptal')):
            self.assertEqual(winopt.apply_windows(), ['Yönetici izni verilmedi, hiçbir şey değiştirilmedi.'])


class Startup(unittest.TestCase):
    def setUp(self):
        self.p = patch.object(startup, 'APPROVED', TEST_KEY)
        self.p.start()

    def tearDown(self):
        self.p.stop()
        for sub in ('Run', ''):
            try:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, TEST_KEY + ('\\' + sub if sub else ''))
            except OSError:
                pass

    def test_advice(self):
        self.assertEqual(startup._advice('SecurityHealth C:\\x\\SecurityHealthSystray.exe')[0], 'dokunma')
        self.assertEqual(startup._advice('LGHUB lghub_system_tray.exe')[0], 'dokunma')
        self.assertEqual(startup._advice('OneDrive OneDrive.exe /background')[0], 'kapat')
        self.assertEqual(startup._advice('VirtualCloneDrive VCDDaemon.exe')[1], 'Sanal sürücü')
        self.assertEqual(startup._advice('Steam steam.exe -silent')[0], 'iste')
        self.assertEqual(startup._advice('Gizemli gizemli.exe')[1], 'Bilinmiyor')

    def test_exe(self):
        self.assertEqual(startup._exe('"C:\\A B\\x.exe" --min'), 'C:\\A B\\x.exe')
        self.assertEqual(startup._exe('C:\\A\\y.exe /s'), 'C:\\A\\y.exe')

    def test_blob(self):
        self.assertEqual(startup._blob(True), bytes([2] + [0] * 11))
        off = startup._blob(False)
        self.assertEqual(len(off), 12)
        self.assertTrue(off[0] & 1)

    def test_disable_enable_roundtrip(self):
        it = {'name': 'Deneme', 'admin': False, 'kind': 'run', 'sub': 'Run', 'key': 'Deneme'}
        self.assertTrue(startup._approved(winreg.HKEY_CURRENT_USER, 'Run', 'Deneme'))
        self.assertEqual(startup.set_startup([(it, False)]), ['Deneme kapatıldı'])
        self.assertFalse(startup._approved(winreg.HKEY_CURRENT_USER, 'Run', 'Deneme'))
        self.assertEqual(startup.set_startup([(it, True)]), ['Deneme açıldı'])
        self.assertTrue(startup._approved(winreg.HKEY_CURRENT_USER, 'Run', 'Deneme'))

    def test_admin_script(self):
        items = [({'name': "Sam's", 'admin': True, 'kind': 'task', 'tpath': '\\ASUS\\', 'key': 'Görev'}, False),
                 ({'name': 'VCD', 'admin': True, 'kind': 'run', 'sub': 'Run32', 'key': 'VirtualCloneDrive'}, True)]
        with patch.object(startup.subprocess, 'run', return_value=types.SimpleNamespace(stdout='iptal')):
            msgs = startup.set_startup(items)
        self.assertEqual(msgs, ['2 öğe için yönetici izni verilmedi, onlara dokunulmadı.'])
        with open(os.path.join(startup.DATA, 'baslangic.ps1'), encoding='utf-8-sig') as f:
            s = f.read()
        self.assertIn("Disable-ScheduledTask -TaskPath '\\ASUS\\' -TaskName 'Görev'", s)
        self.assertIn("Sam''s", s)
        self.assertIn('([byte[]](2,0,0,0,0,0,0,0,0,0,0,0))', s)
        self.assertEqual(ps_parse_errors(s), '')


class FakeReport:
    def __init__(self, data):
        self.data = data

    def get(self, aid):
        return self.data.get(aid, {})


class Streams(unittest.TestCase):
    def test_vod_url(self):
        self.assertEqual(streams._secs('01:02:03'), 3723)
        self.assertEqual(streams._secs(None), 0)
        self.assertEqual(streams.vod_url('v123', '00:20:27'), 'https://www.twitch.tv/videos/123?t=0h20m12s')
        self.assertEqual(streams.vod_url('5', '00:00:05'), 'https://www.twitch.tv/videos/5?t=0h0m0s')

    def match(self):
        t0 = datetime(2026, 12, 1, 20, 0, tzinfo=timezone.utc)

        def ev(sec, kind, **kw):
            return {'_T': kind, '_D': (t0 + timedelta(seconds=sec)).isoformat().replace('+00:00', 'Z'), **kw}

        def pos(sec, aid, name, x):
            return ev(sec, 'LogPlayerPosition', character={'accountId': aid, 'name': name, 'location': {'x': x, 'y': 0}})
        events = [ev(0, 'LogParachuteLanding', character={'accountId': 'me'}),
                  ev(0, 'LogParachuteLanding', character={'accountId': 'near'}),
                  ev(0, 'LogParachuteLanding', character={'accountId': 'tv'})]
        for s in range(0, 120, 10):
            events += [pos(s, 'me', 'Ben', 0), pos(s, 'near', 'Komsu', 5000), pos(s, 'tv', 'Yayinci', 20000 - s * 100),
                       pos(s, 'ai.1', 'Bot', 100)]
        # 'near' oyuncusunun PUBG Report kaydı: Yayinci onu devirmiş (karşı taraf = yayıncı)
        rec = {'m1': [{'VideoID': 'v99', 'Killer': 'Yayinci', 'Victim': 'Komsu', 'TwitchID': 7,
                       'TimeEvent': (t0 + timedelta(seconds=60)).isoformat().replace('+00:00', 'Z'), 'TimeDiff': '01:00:00'}]}
        m = {'id': 'm1', 'map': 'Baltic_Main', 'mode': 'squad-fpp'}
        return m, events, FakeReport({'near': rec})

    def test_scan_finds_streamer_on_other_side(self):
        m, events, rep = self.match()
        out = streams._scan_match(m, events, 'me', rep)
        self.assertEqual(len(out), 1)
        r = out[0]
        self.assertEqual(r['streamer'], 'Yayinci')
        self.assertEqual(r['dist'], 90)  # 110 sn'de 20000-11000 = 9000 cm
        # kayıt 60. saniyede 1:00:00, en yakın an 110. saniye → 1:00:50, 20 sn önceden
        self.assertTrue(r['url'].endswith('videos/99?t=1h0m30s'), r['url'])

    def test_scan_ignores_me(self):
        m, events, rep = self.match()
        rep.data['near']['m1'][0]['Killer'] = 'Ben'
        self.assertEqual(streams._scan_match(m, events, 'me', rep), [])

    def test_scan_without_my_track(self):
        m, events, rep = self.match()
        self.assertEqual(streams._scan_match(m, events, 'yok', rep), [])


class StreamCache(unittest.TestCase):
    """Derin taramanın önbelleği: eski, bozuk ve eksik sonuçlar kalıcı olmamalı."""
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        for p in (patch.object(streams, 'DEEPDIR', self.dir.name), patch.object(streams.time, 'sleep')):
            p.start()
            self.addCleanup(p.stop)

    def put(self, name, text):
        with open(os.path.join(self.dir.name, name), 'w', encoding='utf-8') as f:
            f.write(text)

    def test_load_skips_old_and_broken(self):
        self.put('a.json', json.dumps({'v': streams.DV - 1, 'found': [{'match': 'eski', 'streamer': 'yanlış'}]}))
        self.put('b.json', '{bozuk')
        self.put('c.json', json.dumps({'v': streams.DV, 'found': [{'match': 'yeni', 'streamer': 'doğru'}]}))
        self.assertEqual(list(streams.load_deep()), ['yeni'])

    def scan(self, http, hours_old=48, near=1):
        date = (datetime.now(timezone.utc) - timedelta(hours=hours_old)).isoformat()[:19] + 'Z'

        def fake_scan(m, events, me, rep):
            for i in range(near):
                rep.get(f'oyuncu{i}')
            return []

        def get(url, *a, **kw):
            return b'[]' if url == 'tel' else http()
        with patch.object(streams, 'http_bytes', get), patch.object(streams, '_scan_match', fake_scan), \
                patch('pubg_izleyici.pubg.replay.recent_matches', return_value=('me', 'Ben', ['m1'])), \
                patch('pubg_izleyici.pubg.replay.match_summary', return_value={'id': 'm1', 'tel': 'tel', 'date': date}):
            streams.deep_scan('anahtar')
        return os.listdir(self.dir.name)

    def test_old_match_is_cached(self):
        self.assertEqual(self.scan(lambda: b'{}'), ['m1.json'])

    def test_fresh_match_is_scanned_again(self):
        self.assertEqual(self.scan(lambda: b'{}', hours_old=2), [])

    def test_network_error_is_not_cached(self):
        self.assertEqual(self.scan(Mock(side_effect=OSError('ağ yok'))), [])

    def test_site_down_stops_scan(self):
        with self.assertRaises(ConnectionError):
            self.scan(Mock(side_effect=OSError('ağ yok')), near=streams.FAIL_MAX)


class MatchWatch(unittest.TestCase):
    def watch(self, polls, build):
        """polls: her sorguda görülen maç kimlikleri. Gösterilen raporların maç kimliklerini döndürür."""
        w = Mock(game_pid=1)
        w.jobs.stop.wait.side_effect = [False] * len(polls) + [True]
        with patch.object(app, 'load_cfg', return_value={'api': 'x'}), \
                patch.object(app, 'recent_matches', side_effect=[('a', 'Ben', ids) for ids in polls]), \
                patch.object(app, 'match_summary', side_effect=lambda mid, *a: {'id': mid}), \
                patch.object(app, 'build_replay', build), patch.object(app.logging, 'warning'), \
                patch.object(app.ctypes, 'windll', Mock()):
            app.App.match_watch(w)
        return [c.args[1]['id'] for c in w.jobs.post.call_args_list]

    def test_old_match_not_reported(self):
        ok = Mock(return_value=('o', 'i', 0, {}))
        self.assertEqual(self.watch([['eski'], ['eski'], ['yeni'], ['yeni']], ok), ['yeni'])

    def test_first_match_after_long_break(self):
        self.assertEqual(self.watch([[], ['ilk']], Mock(return_value=('o', 'i', 0, {}))), ['ilk'])

    def test_retry_after_temporary_error(self):
        build = Mock(side_effect=[OSError('veri yok'), ('o', 'i', 0, {})])
        self.assertEqual(self.watch([['eski'], ['yeni'], ['yeni'], ['yeni']], build), ['yeni'])

    def test_gives_up_after_five(self):
        build = Mock(side_effect=OSError('veri yok'))
        self.assertEqual(self.watch([['eski']] + [['yeni']] * 8, build), [])
        self.assertEqual(build.call_count, 5)


class Interface(unittest.TestCase):
    def test_startup_note(self):
        self.assertEqual(settings.startup_note(['Steam kapatıldı'], None), ('✔ Steam kapatıldı', settings.C_OK))
        text, col = settings.startup_note(['Steam kapatıldı', '2 öğe için yönetici izni verilmedi, onlara dokunulmadı.'], None)
        self.assertTrue(text.startswith('⚠ 2 öğe'))
        self.assertEqual(col, settings.C_WARN)
        self.assertEqual(settings.startup_note(['X: yapılamadı'], None)[1], settings.C_WARN)
        self.assertEqual(settings.startup_note(None, OSError('x'))[1], settings.C_BAD)

    def test_direct_streamer_not_repeated(self):
        w = Mock(rp_busy=False)
        w.rp_list.winfo_children.return_value = []
        w.bg = lambda work, done: work()
        w.near_item = lambda x: ReplayView.near_item(w, x)
        near = [{'match': 'm', 'streamer': s, 'dist': 50, 'url': '', 'when': '', 'map': '', 'mode': ''} for s in ('A', 'B')]
        mod = 'pubg_izleyici.ui.replays.'
        with patch(mod + 'load_cfg', return_value={'api': 'x'}), patch(mod + 'recent_matches', return_value=('a', 'Ben', [])), \
                patch(mod + 'streamer_encounters', return_value=[{'match': 'm', 'streamer': 'A'}]), \
                patch(mod + 'load_deep', return_value={'m': near}):
            ReplayView.load_matches(w)
        self.assertEqual([e['streamer'] for e in w.rp_streams['m']], ['A', 'B'])

    def test_update_error_band_hidden(self):
        w = Mock(upd_new=None)
        app.App.hide_upd(w)
        w.upd.pack_forget.assert_called_once()
        ready = Mock(upd_new='yeni.exe')
        app.App.hide_upd(ready)
        ready.upd.pack_forget.assert_not_called()

    def test_timer_restarts_with_game(self):
        w = Mock(prev_game=False, pending_update=False, start=1.0)
        w.pm.exe = None
        app.App._lifecycle(w, True)
        self.assertGreater(w.start, 1.0)

    def test_quote_in_user_folder(self):
        with patch.object(winopt, 'RESULT', "C:\\Users\\O'Neil\\s.json"):
            self.assertEqual(ps_parse_errors(winopt._script(False)), '')


if __name__ == '__main__':
    unittest.main()
