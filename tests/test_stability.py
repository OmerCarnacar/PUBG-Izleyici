import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

# config içe aktarılırken kullanıcının eski raporlarını temizlemesin.
_sandbox = tempfile.TemporaryDirectory()
with patch.dict(os.environ, LOCALAPPDATA=_sandbox.name):
    from pubg_izleyici import app, updater, recovery, storage
    from pubg_izleyici.sensors.presentmon import FrameStats


class Stability(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / 'ayar.json'
        self.info = dict(ver='1.18.0', url='https://example.invalid/file.exe', size=3,
                         digest='sha256:' + hashlib.sha256(b'new').hexdigest())

    def test_migrate(self):
        original = {'api': 'example-secret', 'dpi': 800}
        storage.write_json(self.path, original)
        self.assertEqual(storage.read_settings(self.path), original)
        self.assertNotIn('example-secret', self.path.read_text())
        self.assertEqual(storage.read_settings(self.path)['api'], original['api'])
        self.assertEqual(storage.read_settings(self.path)['dpi'], 800)

    def test_encryption_error(self):
        with patch.object(storage, '_dpapi', side_effect=OSError), self.assertRaises(OSError):
            storage.save_settings(self.path, {'api': 'secret'})
        self.assertFalse(self.path.exists())

    def test_atomic(self):
        storage.write_json(self.path, {'dpi': 800})
        with self.assertRaises(TypeError):
            storage.write_json(self.path, {'bad': object()})
        self.assertEqual(json.loads(self.path.read_text()), {'dpi': 800})
        self.assertEqual(list(self.root.iterdir()), [self.path])

    def test_download(self):
        for digest, data in [('', b'new'), ('sha256:abc', b'new'), (self.info['digest'], b'bad'), (self.info['digest'], b'n')]:
            with patch.object(updater, 'DATA', self.root), patch('urllib.request.urlopen', return_value=io.BytesIO(data)):
                with self.assertRaises((ValueError, OSError)):
                    updater.download_update(dict(self.info, digest=digest))
                self.assertEqual(list(self.root.iterdir()), [])
        with patch.object(updater, 'DATA', self.root), patch('urllib.request.urlopen', return_value=io.BytesIO(b'new')):
            self.assertEqual(Path(updater.download_update(self.info)).read_bytes(), b'new')

    def test_install_rollback(self):
        exe = self.root / 'test.exe'
        exe.write_bytes(b'old')
        with patch.object(sys, 'executable', str(exe)), patch('subprocess.Popen', side_effect=OSError) as launch:
            for data in (b'bad', b'new'):
                self.path.write_bytes(data)
                with self.assertRaises(OSError):
                    updater.install_update(self.path, self.info)
                self.assertEqual(exe.read_bytes(), b'old')
            launch.assert_called_once()

    def test_retry(self):
        window = Mock(upd_info=None)
        with patch.object(app, 'check_update', return_value=self.info), patch.object(app, 'download_update', side_effect=[OSError(), 'ok']) as get, \
                patch('time.sleep', side_effect=[None, StopIteration]), self.assertLogs(level='ERROR'), self.assertRaises(StopIteration):
            app.App.update_loop(window)
        self.assertEqual(get.call_count, 2)
        window.root.after.assert_called_with(0, window.update_ready, self.info, 'ok')

    def test_pending(self):
        window = Mock()
        window.game_running.return_value = True
        with patch.object(sys, 'frozen', True, create=True):
            app.App.update_ready(window, self.info, 'new.exe')
            self.assertIs(window.pending_update, True)
            window.root.after.assert_not_called()
            window.game_running.return_value = False
            app.App.update_ready(window, self.info, 'new.exe')
            window.root.after.assert_called_once_with(4000, window.apply_update)

    def test_restore(self):
        ini = self.root / 'game.ini'
        ini.write_bytes(b'after')
        before, after = {'ini': 'before\r\n', 'speed': [10]}, {'ini': 'after', 'speed': [10]}
        with patch.object(recovery, 'BACKUP', self.path), patch.object(recovery, 'INI', ini), \
                patch.object(recovery, 'game_open', return_value=False), \
                patch.object(recovery, 'snapshot', side_effect=[before, after, after, after, after, before]):
            recovery.with_backup(lambda: None)
            recovery.with_backup(lambda: None)
            self.assertEqual(json.loads(self.path.read_text()), {'ini': 'before\r\n'})
            recovery.restore()
            self.assertEqual(ini.read_bytes(), b'before\r\n')
            self.assertFalse(self.path.exists())

    def test_game_blocks_changes(self):
        with patch.object(recovery, 'game_open', return_value=True):
            with self.assertRaises(RuntimeError):
                recovery.restore()
            with self.assertRaises(RuntimeError):
                recovery.with_backup(self.fail)

    def test_frame_stats(self):
        stats = FrameStats()
        frames = [5.123] * 990 + [10.342] * 9 + [1999.999]
        stats.extend(frames)
        self.assertEqual(len(stats), 1000)
        self.assertAlmostEqual(stats.total, sum(frames))
        for p in (.5, .99, .999):
            self.assertAlmostEqual(stats.percentile(p), frames[int(p * len(frames))], delta=.005)

    def test_automatic_settings_off(self):
        window = Mock()
        with patch.object(app, 'load_cfg', return_value={}):
            app.App.auto_apply(window)
        window.bg.assert_not_called()

    def test_pending_scheduled_on_exit(self):
        window = Mock(prev_game=True, pending_update=True)
        window.game_running.return_value = False
        window.all_ft.extend.side_effect = StopIteration
        with self.assertRaises(StopIteration):
            app.App.update(window)
        window.root.after.assert_any_call(12000, window.apply_update)
        self.assertFalse(window.pending_update)

    def test_preserve_unreadable_key(self):
        storage.write_json(self.path, {'api_dpapi': 'bad!'})
        with self.assertLogs(level='WARNING'):
            cfg = storage.read_settings(self.path)
        cfg['dpi'] = 400
        storage.save_settings(self.path, cfg)
        self.assertEqual(json.loads(self.path.read_text())['api_dpapi'], 'bad!')

    def test_presentmon_reject_changed_binary(self):
        from pubg_izleyici.sensors import presentmon
        (self.root / presentmon.PM_NAME).write_bytes(b'wrong')
        with patch.object(sys, '_MEIPASS', self.root, create=True), self.assertRaises(ValueError):
            presentmon.get_presentmon()
