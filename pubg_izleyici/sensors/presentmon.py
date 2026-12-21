# PresentMon (FPS ölçümü)
import collections
import ctypes
import hashlib
from array import array
from pathlib import Path
import struct
import subprocess
import sys
import threading
import time
import urllib.request, urllib.parse, urllib.error
from ..config import GAME, NOWIN, TOOLS

PM_NAME = 'PresentMon-2.6.0-x64.exe'
PM_HASH = 'b2a706bc6ad475749e3b7e3409263aa1e6906d45bdcf993f6dbc0f660188f1af'


def get_presentmon():
    bundled = getattr(sys, '_MEIPASS', None)
    path = Path(bundled or TOOLS) / PM_NAME
    if not path.exists() and not bundled:
        url = 'https://github.com/GameTechDev/PresentMon/releases/download/v2.6.0/' + PM_NAME
        with urllib.request.urlopen(url, timeout=30) as response:
            data = response.read(32 * 1024 * 1024)
        if hashlib.sha256(data).hexdigest() != PM_HASH:
            raise ValueError('PresentMon doğrulanamadı')
        tmp = path.with_suffix('.part')
        tmp.write_bytes(data)
        tmp.replace(path)
    with path.open('rb') as f:
        if hashlib.file_digest(f, 'sha256').hexdigest() != PM_HASH:
            raise ValueError('PresentMon doğrulanamadı')
    return str(path)


class FrameStats:
    """Oturum yüzdeliklerini 0,01 ms çözünürlükte, sabit bellekle hesaplar."""
    def __init__(self):
        self.bins = array('I', [0]) * 200001
        self.count = 0
        self.total = 0.0

    def __len__(self):
        return self.count

    def extend(self, frames):
        for ms in frames:
            self.bins[max(1, round(ms * 100))] += 1
        self.total += sum(frames)
        self.count += len(frames)

    def percentile(self, p):
        rank = int(self.count * p)
        for index, count in enumerate(self.bins):
            rank -= count
            if rank < 0:
                return index / 100
        return 0


_JOB = [None]


def kill_with_me(proc):
    """Alt süreci bir Windows iş nesnesine bağlar: program çökerse ya da Görev Yöneticisi'nden kapatılırsa
    işletim sistemi alt süreci de kapatır (yoksa PresentMon oyun kapanana kadar arka planda kalıyordu)."""
    try:
        k = ctypes.windll.kernel32
        if _JOB[0] is None:
            k.CreateJobObjectW.restype = ctypes.c_void_p
            k.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
            job = k.CreateJobObjectW(None, None)
            info = ctypes.create_string_buffer(144)  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION (64 bit)
            struct.pack_into('<I', info, 16, 0x2000)  # LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            if not job or not k.SetInformationJobObject(job, 9, info, 144):
                return
            _JOB[0] = job  # tutamak program ömrü boyunca açık kalır
        k.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        k.AssignProcessToJobObject(_JOB[0], int(proc._handle))
    except Exception:
        pass


class PresentMon:
    def __init__(self, exe):
        self.exe, self.proc, self.lock = exe, None, threading.Lock()
        self.ft, self.gb = [], 0.0
        self.recent = collections.deque(maxlen=4000)

    def fast_fps(self, window=0.5):
        now = time.time()
        with self.lock:
            v = []
            for t, x in reversed(self.recent):
                if now - t > window:
                    break
                v.append(x)
        return len(v) / (sum(v) / 1000) if len(v) >= 3 and sum(v) > 0 else None

    def running(self):
        return self.proc is not None and self.proc.poll() is None

    def start(self):
        if not self.exe:
            return
        args = [self.exe, '--process_name', GAME, '--output_stdout', '--session_name', 'PUBGIzleyici',
                '--stop_existing_session', '--terminate_on_proc_exit']
        self.proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     text=True, bufsize=1, creationflags=NOWIN)
        kill_with_me(self.proc)
        threading.Thread(target=self._read, args=(self.proc,), daemon=True).start()

    def _read(self, proc):
        icol = gcol = -1
        header = None
        for line in proc.stdout:
            c = line.rstrip('\r\n').split(',')
            if header is None:
                if 'MsBetweenPresents' not in c:
                    continue
                header = c
                icol = c.index('MsBetweenPresents')
                gcol = c.index('MsGPUBusy') if 'MsGPUBusy' in c else (c.index('MsGPUActive') if 'MsGPUActive' in c else -1)
                continue
            try:
                v = float(c[icol])
            except (ValueError, IndexError):
                continue
            if not 0 < v < 2000:
                continue
            g = 0.0
            if gcol >= 0:
                try:
                    g = float(c[gcol])
                except (ValueError, IndexError):
                    g = 0.0
            with self.lock:
                self.ft.append(v)
                self.gb += g
                self.recent.append((time.time(), v))

    def take(self):
        with self.lock:
            ft, gb = self.ft, self.gb
            self.ft, self.gb = [], 0.0
        return ft, gb

    def stop(self):
        if self.running():
            self.proc.kill()
        if self.exe:
            subprocess.run([self.exe, '--terminate_existing_session', '--session_name', 'PUBGIzleyici'],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NOWIN, timeout=10)
