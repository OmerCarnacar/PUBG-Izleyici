import ctypes
import datetime
import logging
import time

import psutil

from .config import GAME
from .hardware import LIM
from .sensors.runtime import needs_sample
from .sensors.sharedmem import cpu_sensor, gpu_sensor, hwinfo_cpu
from .ui.widgets import C_ACC, C_BAD, C_OK, C_TXT, C_WARN, setl


IGNORED_PROCS = ('tslgame.exe', 'pubg_izleyici.exe', 'presentmon.exe')


def frame_bound(ft, fps, ratio, g_load, cap):
    """Darboğaz: 'Limit' (FPS bilerek sınırlı), 'GPU', 'CPU', 'Karışık' ya da '-' (kare yok)."""
    if not ft:
        return '-'
    # Oyun içi sınır ya da lobi sınırı (30/60 sabit): darboğaz yok, FPS bilerek sınırlanıyor
    if cap - 10 <= fps <= cap + 4 or any(abs(fps - c) <= 2.5 for c in (30, 60)):
        return 'Limit'
    if ratio is not None:
        return 'GPU' if ratio >= 0.9 else ('CPU' if ratio < 0.75 else 'Karışık')
    if g_load >= 95:
        return 'GPU'
    if 0 < g_load < 80:
        return 'CPU'
    return '-'


def stall_reason(cpu_t, dr, vram, top, core_max, lim):
    """Bir takılmanın en olası sebebi (kayıt için)."""
    if cpu_t >= lim['hot']:
        return f'işlemci ısınması ({cpu_t}°C)'
    if dr >= 150:
        return f'diskten yoğun okuma ({dr:.0f} MB/s): harita ya da eşya yüklemesi'
    if vram >= lim['vfull']:
        return 'VRAM dolu'
    if top and top[0][0] >= 10:
        return f'arka plan programı: {top[0][1]} (%{top[0][0]:.0f} işlemci)'
    if core_max >= 95:
        return 'bir işlemci çekirdeği %100 dolu'
    return 'oyun motoru / sürücü (donanım normal)'


def live_issues(v, lim):
    """Canlı teşhis satırları. v: update()'in ölçtüğü değerler."""
    cpu_t, g_t, hs, vram, n = v['cpu_t'], v['g_t'], v['hs'], v['vram'], v['net']
    iss = []
    if cpu_t >= lim['hot']:
        iss.append(f'İşlemci {cpu_t}°C: ısınıp hızını düşürüyor, FPS düşüyor. Sebep soğutma.')
    if hs >= 100 or g_t >= 85:
        iss.append(f'Ekran kartı çok sıcak (GPU {g_t}°C, hot spot {hs}°C).')
    if vram >= lim['vfull']:
        iss.append('VRAM dolu. Doku kalitesini bir kademe düşür.')
    if 0 < v['ram_free'] < 3000:
        iss.append('RAM dolu. Arka plandaki programları kapat.')
    if v['st10'] >= 3:
        why = ('işlemci ısınması' if cpu_t >= lim['hot'] else
               'bir çekirdek %100 dolu (arka plan programı ya da oyun)' if v['core_max'] >= 95 else
               'VRAM dolu' if vram >= lim['vfull'] else
               'oyunun anlık yüklemesi ya da sürücü (donanım normal)')
        iss.append(f"Son 10 sn'de {v['st10']} takılma. Sebep: {why}.")
    if n['n'] >= 5 and (n['loss'] >= 10 or n['jit'] >= 20):
        iss.append(f"Ağ sorunu: kayıp %{n['loss']}, dalgalanma {n['jit']} ms. Oyunda geri ışınlanma ve gecikmeli vuruş yapar. "
                   "Wi-Fi yerine kablo kullan, modemi yeniden başlat.")
    elif n['n'] >= 5 and n['loss'] > 0:
        iss.append(f"Ağda hafif paket kaybı (%{n['loss']}).")
    if v['game'] and n['down'] >= 20:
        iss.append(f"Arka planda indirme var (↓ {n['down']:.0f} Mbit/s). Steam, Windows Update ya da tarayıcıyı kontrol et.")
    if v['game'] and lim['hz'] and v['fps'] > lim['hz'] + 5:
        iss.append(f"FPS ({v['fps']:.0f}) ekran hızını ({lim['hz']} Hz) aşıyor: FreeSync devre dışı kalıyor, gecikme ve yırtılma olur. "
                   f"Oyunda FPS sınırını Özel {lim['cap']} yap.")
    if v['bound'] == 'CPU' and cpu_t < lim['hot'] and v['fps'] < lim['cap'] - 10:
        iss.append("FPS'yi işlemci / oyun motoru sınırlıyor, ekran kartı bekliyor. Görüş Mesafesi'ni düşürmek yardımcı olur.")
    return iss



class Monitor:
    def game_running(self):
        if self.game_pid and psutil.pid_exists(self.game_pid):
            return True
        self.game_pid = None
        now = time.time()
        if now - self.scan_t < 3:  # oyun kapalıyken tüm süreç listesini saniyede bir taramak yerine 3 sn'de bir
            return False
        self.scan_t = now
        for p in psutil.process_iter(['name']):
            if (p.info['name'] or '').lower() == GAME.lower():
                self.game_pid = p.pid
                return True
        return False

    def ui_mode(self):
        """'full': ana pencere görünür, 'mini': sadece mini çubuk, None: kimse bakmıyor (simge durumunda ya da
        oyun öndeyken ana pencere çizilmez; veri toplanmaya devam eder). Böylece boşuna işlemci harcanmaz."""
        if self.mini:
            return 'mini'
        try:
            if self.root.state() in ('iconic', 'withdrawn'):
                return None
            fg = ctypes.windll.user32.GetForegroundWindow()
            pid = ctypes.c_ulong()
            ctypes.windll.user32.GetWindowThreadProcessId(fg, ctypes.byref(pid))
            if self.game_pid and pid.value == self.game_pid:
                return None
        except Exception:
            pass
        return 'full'

    def fast_tick(self):
        try:
            mode = self.ui_mode() if self.game_pid else None
            f = self.pm.fast_fps() if self.game_pid and mode else None
            if f is not None:
                col = C_OK if f >= LIM['cap'] * 0.6 else C_WARN
                if mode == 'full':
                    setl(self.hud_fps, text=f'{f:.0f} FPS', fg=col)
                    if self.cur is self.f_live:
                        setl(self.v_fps, text=f'{f:.0f}', fg=C_TXT)
                if self.mini:
                    t = self.mini_l.cget('text')
                    setl(self.mini_l, text=f'{f:.0f} FPS' + (t[t.index('   1%'):] if '   1%' in t else ''))
        except Exception:
            pass
        self.root.after(250 if self.game_pid else 1000, self.fast_tick)

    def tick(self):
        started = time.monotonic()
        try:
            self.update()
        except Exception as e:
            logging.exception('Ölçüm döngüsü hatası')
            setl(self.l_state, text=f'Hata: {e}')
        self.root.after(max(100, 1000 - int((time.monotonic() - started) * 1000)), self.tick)

    def update(self):
        game = self.game_running()
        self._lifecycle(game)
        mode = self.ui_mode()
        now = time.monotonic()
        testing = self.hw_busy or self.bench is not None
        self.net.interval = 1 if game or mode is not None or testing else 5
        self.procs.interval = 2 if game or (self.cur is self.f_an and mode == 'full') else 6
        if not needs_sample(game, mode is not None, testing, now - self.last_sample):
            return
        self.last_sample = now
        self._usage_line(mode, now)

        # Kareler
        ft, gb = self.pm.take() if game else ([], 0.0)
        self.all_ft.extend(ft)
        st, st10, low1, low01 = self.window_stats.add(ft)
        self.stut += st
        sum_ft = sum(ft)
        fps = len(ft) / (sum_ft / 1000) if ft else 0
        ratio = min(1, gb / sum_ft) if gb > 0 and sum_ft > 0 else None

        # Sensörler
        cu, cpu_tot, per = self._cpu_load()
        core_max = round(max(per)) if per else 0
        vm = psutil.virtual_memory()
        ram_free = round(vm.available / 1048576)
        cpu = self._cpu_sensor()
        gpu, gsrc, kt, pd = self._gpu_sensor()
        gz = bool(gpu.get('T'))
        n = self.net.stats()
        cpu_t = cpu['T'] if cpu else 0
        if cpu and cpu.get('TJ'):
            LIM['hot'] = int(cpu['TJ']) - 3
        cpu_mhz = (cpu or {}).get('MHz') or self.cpdh.mhz()  # Core Temp yoksa Windows sayacı
        g_t, hs, g_load, vram, pwr = gpu['T'], gpu['HS'], gpu['Load'], gpu['VRAM'], gpu['Pwr']
        bound = frame_bound(ft, fps, ratio, g_load, LIM['cap'])
        dr, dw = self._disk_rates()

        if st and ft:
            self._log_stall(st, ft, cpu_t, core_max, dr, vram, n)
        if self.bench is not None:
            self._bench_step(game, ft, st, cpu_t, g_t, hs, vram, n)
        if ft:
            self.recent_perf.append(dict(fps=fps, st=st, bound=bound, core=core_max, gpu=g_load))
            self.session.add(cpu=cpu_t, gpu=g_t, hotspot=hs, vram=vram, free=ram_free, core=core_max,
                             bound=bound, network=n, stalls=st, limits=LIM)
            self.csv.write(','.join(map(str, [datetime.datetime.now().strftime('%H:%M:%S'), round(fps), round(low1), st,
                                           cpu_tot, core_max, cpu_t, cpu_mhz, g_load, g_t, hs, vram, ram_free,
                                           '' if ratio is None else f'{ratio:.2f}', bound])) + '\n')
            self.perf.write([round(time.time(), 1), round(fps), round(low1), st, round(max(ft), 1), cpu_t, cpu_tot, core_max, g_t,
                             g_load, n['ping'], n['loss'], bound])

        # Ekran
        rv = {'vm': vm, 'ft': ft, 'fps': fps, 'low1': low1, 'low01': low01, 'ftavg': (sum_ft / len(ft)) if ft else 0,
              'ftmax': max(ft) if ft else None, 'game': game, 'bound': bound, 'st10': st10, 'ratio': ratio,
              'cpu_t': cpu_t, 'cpu_tot': cpu_tot, 'cpu_mhz': cpu_mhz, 'core_max': core_max, 'per': per,
              'cores': cpu.get('Cores', []) if cpu else [], 'g_t': g_t, 'hs': hs, 'g_load': g_load, 'gz': gz,
              'pwr': pwr, 'vram': vram, 'net': n, 'gdet': gpu if gz else {}, 'dr': dr, 'dw': dw}
        if mode == 'full':
            self.render(rv)
        elif mode == 'mini':
            self.render_mini(rv)
        self.snap = {'cpu_t': cpu_t, 'cpu_src': (cpu or {}).get('src', 'Core Temp') if cpu else '', 'cpu_mhz': cpu_mhz,
                     'mhz_src': 'Core Temp' if (cpu or {}).get('MHz') else ('Windows sayacı' if cpu_mhz else ''),
                     'cpu_tot': cpu_tot, 'load_src': 'Windows sayacı' if cu else 'psutil', 'g_t': g_t,
                     'gt_src': 'Windows (D3DKMT)' if kt and kt['T'] else (gsrc if g_t else ''), 'g_load': g_load,
                     'gl_src': 'Windows sayacı' if pd else gsrc, 'vram': vram, 'gdet_src': gsrc, 'hs': hs,
                     'clk': gpu.get('Clk') or 0, 'pwr': pwr, 'ping': n.get('ping'), 'net_n': n['n'],
                     'fps': fps if ft else None, 'game': game, 'gname': self.ngpu.main}
        self.tick_n += 1
        if self.tick_n % 2 == 0 and mode == 'full':
            self.refresh_analysis()
        if mode is not None:
            rv['ram_free'] = ram_free
            self._show_diagnosis(live_issues(rv, LIM), rv)

    def _lifecycle(self, game):
        """Oyun açıldı / kapandı geçişleri: PresentMon'u başlat, kapanınca ayarları ve bekleyen güncellemeyi uygula."""
        if game and not self.prev_game:
            self.recent_perf.clear()
            self.start = time.time()  # süre her oyun açılışında baştan sayılır
        if self.prev_game and not game:
            self.game_end = time.time()
            self.root.after(7000, self.auto_apply)
        if not game and self.pending_update:
            self.pending_update = False
            self.root.after(12000, self.apply_update)
        self.prev_game = game
        if game:
            if self.pm.exe and not self.pm.running() and time.monotonic() >= self.pm_retry:
                self.pm_retry = time.monotonic() + 15
                try:
                    self.pm.start()
                except OSError:
                    logging.exception('PresentMon başlatılamadı')

    def _usage_line(self, mode, now):
        if mode == 'full' and self.cur is self.f_an and now - self.last_usage >= 2:
            self.last_usage = now
            try:
                share, rss = self.usage.sample()
                setl(self.usage_label, text=f'İzleyici ana işlemi   ·   CPU %{share:.1f}   ·   RAM {rss:.0f} MB')
            except psutil.Error:
                setl(self.usage_label, text='İzleyici kullanımı okunamadı')

    def _cpu_load(self):
        """(Windows sayacı sonucu ya da None, toplam %, çekirdek başına %)."""
        cu = self.cpdh.read()  # Görev Yöneticisi ile aynı sayaç
        if cu:
            return cu, round(cu[0]), cu[1]
        per = psutil.cpu_percent(percpu=True)
        return None, round(sum(per) / len(per)) if per else 0, per

    @staticmethod
    def _cpu_sensor():
        # İşlemci sıcaklığı: önce HWiNFO'nun "CPU (Tctl/Tdie)" değeri (AMD Software/Adrenalin ve Ryzen Master'ın
        # gösterdiği değer), yoksa Core Temp'in en sıcak çekirdeği. İkisi farklı ölçümdür; Ryzen'de ~5°C fark olur.
        hwc, ctc = hwinfo_cpu(), cpu_sensor()
        if hwc and ctc:
            hwc.update(TJ=ctc.get('TJ'), MHz=ctc.get('MHz'), Name=ctc.get('Name'))
        return hwc or ctc

    def _gpu_sensor(self):
        """(değerler, ayrıntı kaynağı, D3DKMT okuması, PDH okuması). Değerlerde T/HS/Load/VRAM/Pwr her zaman var."""
        # Ekran kartı: ayrıntılar (hot spot, saat, güç) sürücüden ya da GPU-Z'den; sıcaklık, fan, yük ve VRAM
        # Windows'tan, oyunun çalıştığı kart için (Görev Yöneticisi ile birebir aynı).
        gpu = self.ngpu.read() if self.ngpu.kind else None
        gsrc = {'amd': 'AMD sürücüsü (ADL)', 'nv': 'NVIDIA sürücüsü (NVML)'}.get(self.ngpu.kind, '') if gpu else ''
        if not gpu:
            gpu = gpu_sensor()
            gsrc = 'GPU-Z' if gpu else ''
            main = self.ngpu.main.lower().replace('(tm)', '')
            gn = ((gpu or {}).get('Name') or '').lower().replace('(tm)', '')
            if gpu and main and gn and gn not in main and main not in gn:
                gpu = None  # GPU-Z başka kartı (ör. işlemcinin grafik birimini) gösteriyor
        gpu = {'T': 0, 'HS': 0, 'Load': 0, 'VRAM': 0, 'Pwr': 0, **(gpu or {})}
        kt = self.kmt.read()
        if kt and kt['T']:
            gpu['T'] = kt['T']
            for k_ in ('RPM', 'Clk', 'MClk'):  # sürücü/GPU-Z vermediyse Windows'un değeri
                if kt.get(k_) and not gpu.get(k_):
                    gpu[k_] = kt[k_]
        pd = self.gpdh.read()
        if pd:
            gpu['Load'] = pd['Load']
            if pd['VRAM']:
                gpu['VRAM'] = pd['VRAM']
        if gsrc and not gpu.get('Clk') and not gpu.get('HS'):
            gsrc = ''
        return gpu, gsrc, kt, pd

    def _disk_rates(self):
        io, tnow = psutil.disk_io_counters(), time.time()
        dt = max(0.2, tnow - self.dio_t)
        dr = (io.read_bytes - self.dio.read_bytes) / dt / 1048576 if io and self.dio else 0
        dw = (io.write_bytes - self.dio.write_bytes) / dt / 1048576 if io and self.dio else 0
        self.dio, self.dio_t = io, tnow
        return dr, dw

    def _log_stall(self, st, ft, cpu_t, core_max, dr, vram, n):
        top = [x for x in self.procs.get() if x[1].lower() not in IGNORED_PROCS
               and not x[1].lower().startswith('presentmon')][:3]
        self.events.append({'t': datetime.datetime.now().strftime('%H:%M:%S'), 'n': st, 'max': max(ft), 'cpu_t': cpu_t,
                            'core': core_max, 'dr': dr, 'vram': vram, 'ping': n.get('ping'),
                            'why': stall_reason(cpu_t, dr, vram, top, core_max, LIM),
                            'top': ', '.join(f'{x[1]} %{x[0]:.0f}' for x in top)})
        self.events = self.events[-300:]
        self.ev_dirty = True

    def _bench_step(self, game, ft, st, cpu_t, g_t, hs, vram, n):
        b = self.bench
        b['ft'] += ft
        b['st'] += st
        for k, val in (('cpu_t', cpu_t), ('g_t', g_t), ('hs', hs), ('vram', vram), ('ping', n.get('ping') or 0)):
            b['mx'][k] = max(b['mx'].get(k, 0), val)
        left = b['dur'] - (time.time() - b['start'])
        if not game:
            self.bench = None
            setl(self.an_state, text='Test iptal: PUBG kapandı.', fg=C_BAD)
        elif left <= 0:
            self.finish_bench()
        else:
            setl(self.an_state, text=f'Test sürüyor... {left:.0f} sn kaldı. Normal oyna.', fg=C_WARN)

    def _show_diagnosis(self, iss, v):
        if not iss and time.time() < getattr(self, 'auto_until', 0):
            txt, col = self.auto_msg, C_ACC
        elif not iss:
            txt = '✔  SORUN YOK'
            if v['bound'] == 'GPU':
                txt += '   ·   Ekran kartı tam çalışıyor. Daha fazla FPS için grafik ayarlarını düşür.'
            col = C_OK
        else:
            txt = '\n'.join('●  ' + x for x in iss[:3])
            col = C_BAD if (v['cpu_t'] >= LIM['hot'] or v['st10'] >= 3 or v['hs'] >= 100) else C_WARN
        setl(self.ban_strip, bg=col)
        setl(self.ban_txt, text=txt, fg=col if not iss else C_TXT)
        if v['game'] and self.start:
            el = int(time.time() - self.start)
            setl(self.l_state, text=f'PUBG ölçümü: {el // 60} dk {el % 60} sn   |   kapatınca rapor açılır')
        else:
            setl(self.l_state, text='PresentMon indirilemedi: FPS ölçülemez, sensörler çalışır.' if getattr(self, 'pm_missing', False)
                 else 'PUBG kapalı: sistem ve ağ değerleri canlı. FPS ölçümü oyun açılınca kendiliğinden başlar.')
