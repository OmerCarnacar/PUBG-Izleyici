"""Kare zamanları ve izleyicinin kendi kaynak tüketimi."""
from collections import Counter, deque
from itertools import chain

import psutil


def frame_lows(ordered):
    size = len(ordered)
    return (1000 / ordered[int(size * .99)] if size >= 50 else 0,
            1000 / ordered[int(size * .999)] if size >= 500 else 0)


class FrameWindow:
    def __init__(self):
        self.frames = deque(maxlen=10)
        self.stalls = deque(maxlen=10)

    def add(self, frames):
        self.frames.append(frames)
        ordered = sorted(chain.from_iterable(self.frames))
        threshold = max(20, 3 * ordered[len(ordered) // 2]) if ordered else 20
        stalls = sum(ms > threshold for ms in frames)
        self.stalls.append(stalls)
        return stalls, sum(self.stalls), *frame_lows(ordered)


class AppUsage:
    """Ana işlemin CPU payı tüm mantıksal işlemcilerin toplamına göre hesaplanır."""
    def __init__(self):
        self.process = psutil.Process()
        self.cores = psutil.cpu_count() or 1
        self.process.cpu_percent()

    def sample(self):
        with self.process.oneshot():
            return self.process.cpu_percent() / self.cores, self.process.memory_info().rss / 1048576


def needs_sample(game, visible, testing, elapsed):
    return game or visible or testing or elapsed >= 5


class SessionStats:
    """Rapor için sadece sayaçlar ve en yüksek değerleri bellekte tut."""
    def __init__(self):
        self.seconds = self.ping_sum = self.ping_count = 0
        self.peaks = Counter()
        self.counts = Counter()
        self.stalls = Counter()

    def add(self, *, cpu, gpu, hotspot, vram, free, core, bound, network, stalls, limits):
        self.seconds += 1
        for key, value in (('CPUSic', cpu), ('GPUSic', gpu), ('HotSpot', hotspot), ('VRAM', vram)):
            self.peaks[key] = max(self.peaks[key], value)
        self.counts[bound] += 1
        hot = cpu >= limits['hot']
        full = vram >= limits['vfull']
        self.counts['hot'] += hot
        self.counts['gpu_hot'] += hotspot >= 100 or gpu >= 85
        self.counts['vram'] += full
        self.counts['ram'] += 0 < free < 3000
        self.counts['network'] += network['loss'] >= 10 or network['jit'] >= 20
        if network['ping']:
            self.ping_sum += network['ping']
            self.ping_count += 1
        if stalls:
            self.stalls['seconds'] += 1
            self.stalls['hot'] += hot
            self.stalls['core'] += core >= 95
            self.stalls['vram'] += full

    def percent(self, key):
        return round(100 * self.counts[key] / self.seconds) if self.seconds else 0

    def stall_percent(self, key):
        return round(100 * self.stalls[key] / self.stalls['seconds']) if self.stalls['seconds'] else 0
