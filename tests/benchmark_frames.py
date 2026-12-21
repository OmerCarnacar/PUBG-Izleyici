"""Çalıştırma: python -m tests.benchmark_frames. Yalnızca CPU tarafındaki kare hesabını ölçer."""
from collections import deque
from random import Random
from statistics import median
from timeit import repeat

from pubg_izleyici.sensors.runtime import FrameWindow


def previous(batches):
    window = deque(maxlen=10)
    results = []
    for batch in batches:
        window.append({'F': batch, 'St': 0})
        frames = [x for item in window for x in item['F']]

        def pct(p):
            return sorted(frames)[int(len(frames) * p)]

        threshold = max(3 * pct(.5), 20)
        stalls = sum(x > threshold for x in batch)
        window[-1]['St'] = stalls
        results.append((stalls, sum(item['St'] for item in window),
                        1000 / pct(.99) if len(frames) >= 50 else 0,
                        1000 / pct(.999) if len(frames) >= 500 else 0))
    return results


def current(batches):
    window = FrameWindow()
    return [window.add(batch) for batch in batches]


if __name__ == '__main__':
    rng = Random(18)
    for fps in (60, 144, 240, 360):
        batches = [[rng.uniform(800, 1200) / fps if rng.random() > .005 else 60 for _ in range(fps)] for _ in range(60)]
        assert previous(batches) == current(batches)
        old, new = [median(repeat(lambda: fn(batches), number=1, repeat=7)) * 1000 for fn in (previous, current)]
        print(f'{fps} FPS | {old:.2f} ms -> {new:.2f} ms | %{100 * (1 - new / old):.1f}')
