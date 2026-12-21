"""Sınırlı iş kuyruğu. Tk geri çağrıları yalnızca ana iş parçacığında çalışır."""
import ctypes
import logging
from queue import Empty, Full, Queue
from threading import Event, Thread


class Jobs:
    def __init__(self, workers=3, capacity=24):
        self.stop = Event()
        self.pending = Queue(maxsize=capacity)
        self.results = Queue()
        self.workers = workers
        for i in range(workers):
            self.service(f'iş-{i}', self._run)

    def service(self, name, target):
        def run():
            try:
                target()
            except Exception:
                logging.exception('Servis durdu: %s', name)
        Thread(target=run, name=name, daemon=True).start()

    def post(self, callback, *args):
        if not self.stop.is_set():
            self.results.put((callback, args))

    def dispatch(self, limit=32):
        for _ in range(limit):
            if self.stop.is_set():
                return
            try:
                callback, args = self.results.get_nowait()
            except Empty:
                return
            try:
                callback(*args)
            except Exception:
                logging.exception('Arayüz işlemi başarısız')

    def submit(self, work, done=None):
        if self.stop.is_set():
            return
        try:
            self.pending.put_nowait((work, done))
        except Full:
            logging.warning('İş kuyruğu dolu')
            if done:
                self.post(done, None, RuntimeError('İş kuyruğu dolu, tekrar dene.'))

    def _run(self):
        kernel = ctypes.windll.kernel32
        kernel.GetCurrentThread.restype = ctypes.c_void_p
        thread = ctypes.c_void_p(kernel.GetCurrentThread())
        priority = kernel.GetThreadPriority(thread)
        while not self.stop.is_set():
            item = self.pending.get()
            if item is None or self.stop.is_set():
                return
            work, done = item
            try:
                result = work()
            except Exception as exc:
                logging.error('Arka plan işlemi başarısız: %s (%s)', getattr(work, '__name__', '?'), type(exc).__name__)
                if done:
                    self.post(done, None, exc)
            else:
                if done:
                    self.post(done, result, None)
            finally:
                if kernel.GetThreadPriority(thread) != priority:
                    kernel.SetThreadPriority(thread, priority)
                del item, work, done
                result = None

    def close(self):
        self.stop.set()
        for _ in range(self.workers):
            try:
                self.pending.put_nowait(None)
            except Full:
                break
