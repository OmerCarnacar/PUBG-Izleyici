import json
import random
import tempfile
import threading
import unittest
from unittest.mock import patch

from pubg_izleyici.history import History
from pubg_izleyici.jobs import Jobs
from pubg_izleyici.sensors.runtime import FrameWindow, SessionStats, needs_sample


class HistoryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.h = History(tmp.name)

    def test_migrate_once_and_retain(self):
        rows = [dict(date=str(i), type='Test', fps=90, low1=60, low01=40, gfx='Yüksek') for i in range(200)]
        raw = json.dumps(rows, ensure_ascii=False)
        self.h.legacy.write_text(raw, 'utf8')
        self.assertEqual(len(self.h.recent()), 200)
        self.h.append(dict(date='bugün', type='Oturum', fps=85))
        loaded = History(self.h.path.parent).recent()
        self.assertEqual(len(loaded), 200)
        self.assertEqual(loaded[0]['date'], '1')
        self.assertEqual(loaded[0]['gfx'], 'Yüksek')
        self.assertEqual(loaded[-1]['date'], 'bugün')
        self.assertEqual(self.h.legacy.read_text('utf8'), raw)

    def test_bad_record(self):
        self.h.legacy.write_text('[{}, {"date":"a","fps":"?"}, {"date":"b","fps":100}]')
        with self.assertLogs(level='WARNING'):
            self.assertEqual([r['date'] for r in self.h.recent()], ['b'])
        with self.assertRaises(ValueError):
            self.h.append(dict(date='test', fps=-1))
        self.assertEqual(len(self.h.recent()), 1)

    def test_concurrent_writes(self):
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(self.h.append, [dict(date=str(i)) for i in range(12)]))
        self.assertEqual({r['date'] for r in self.h.recent()}, {str(i) for i in range(12)})


class SamplingTests(unittest.TestCase):
    def test_rolling_equivalence(self):
        rng = random.Random(18)
        frames, counts, window = [], [], FrameWindow()
        for size in (0, 49, 1, 449, 1, 240, 240, 240, 120, 144, 360, 240, *([0] * 10)):
            batch = [rng.uniform(2, 9) if i % 31 else 38 for i in range(size)]
            frames.append(batch)
            ordered = sorted(x for chunk in frames[-10:] for x in chunk)
            n = len(ordered)
            median = ordered[int(n * .5)] if n else 0
            counts.append(sum(x > max(3 * median, 20) for x in batch))
            self.assertEqual(window.add(batch), (counts[-1], sum(counts[-10:]),
                                                1000 / ordered[int(n * .99)] if n >= 50 else 0,
                                                1000 / ordered[int(n * .999)] if n >= 500 else 0))

    def test_sampling_policy(self):
        for i in range(3):
            flags = [False] * 3
            flags[i] = True
            self.assertTrue(needs_sample(*flags, 1))
        self.assertFalse(needs_sample(False, False, False, 4))
        self.assertTrue(needs_sample(False, False, False, 5))

    def test_report_counts(self):
        stats = SessionStats()
        for i in range(10000):
            stats.add(cpu=85 if i % 2 else 60, gpu=70, hotspot=91, vram=5000, free=4000,
                      core=99, bound='GPU', network={'ping': 35, 'jit': 3, 'loss': 0},
                      stalls=i % 3 == 0, limits={'hot': 80, 'vfull': 6000})
        self.assertEqual(stats.peaks['CPUSic'], 85)
        self.assertEqual(stats.percent('GPU'), 100)
        self.assertEqual(stats.percent('hot'), 50)
        self.assertEqual(stats.stall_percent('core'), 100)
        self.assertEqual(stats.stall_percent('hot'), 50)
        self.assertEqual(stats.ping_sum / stats.ping_count, 35)
        self.assertEqual(stats.percent('network'), 0)


class QueueTests(unittest.TestCase):
    def test_thread_delivery(self):
        jobs = Jobs(workers=1)
        self.addCleanup(jobs.close)
        posted = threading.Event()
        got = []
        original = jobs.post

        def signal(*args):
            original(*args)
            posted.set()

        with patch.object(jobs, 'post', signal):
            jobs.submit(threading.get_ident, lambda result, err: got.append((result, threading.get_ident(), err)))
            self.assertTrue(posted.wait(3))
            self.assertFalse(got)
            jobs.dispatch()
        self.assertEqual(got[0][1], threading.get_ident())
        self.assertNotEqual(got[0][0], got[0][1])
        self.assertIsNone(got[0][2])

    def test_overload_and_stop(self):
        jobs = Jobs(workers=0, capacity=1)
        errors = []
        jobs.submit(lambda: None)
        with self.assertLogs(level='WARNING'):
            jobs.submit(lambda: None, lambda _, err: errors.append(err))
        jobs.dispatch()
        self.assertIsInstance(errors[0], RuntimeError)
        jobs.post(self.fail)
        jobs.close()
        jobs.dispatch()

    def test_worker_survives_failure(self):
        jobs = Jobs(workers=1)
        self.addCleanup(jobs.close)
        with self.assertLogs(level='ERROR'):
            jobs.submit(lambda: 1 / 0, print)
            _, args = jobs.results.get(timeout=3)
        self.assertIsInstance(args[1], ZeroDivisionError)
        jobs.submit(lambda: 42, print)
        _, args = jobs.results.get(timeout=3)
        self.assertEqual(args, (42, None))
