# Uygulama
import ctypes
from collections import deque
import datetime
import logging
import os
import sys
import time
import tkinter as tk
from logging.handlers import RotatingFileHandler
from tkinter import messagebox

import psutil

from . import config
from .config import CHANGES, DATA, DEV, LINKEDIN, REPORT, SEC_CSV, VERSION, px
from .hardware import HW, apply_recommended, load_cfg, load_hw, save_cfg
from .history import History
from .jobs import Jobs
from .monitor import Monitor
from .pubg.api import gfx_snapshot
from .pubg.coach import PerfLog
from .pubg.replay import MAP_INFO, build_replay, match_summary, recent_matches
from .recovery import LOCK as recovery_lock
from .reports import Reports
from .sensors.nativegpu import NativeGpu
from .sensors.net import NetMon
from .sensors.pdh import CpuPdh, GpuPdh, KmtGpu
from .sensors.presentmon import FrameStats, PresentMon, get_presentmon
from .sensors.procs import ProcMon
from .sensors.runtime import AppUsage, FrameWindow, SessionStats
from .ui.account import AccountView
from .ui.analysis import AnalysisView
from .ui.hardware import HardwareView
from .ui.live import LiveView
from .ui.progress import ProgressView
from .ui.replays import ReplayView
from .ui.settings import SettingsView
from .ui.tasks import TaskView
from .ui.widgets import (
    C_ACC,
    C_BAD,
    C_BG,
    C_BLUE,
    C_CARD,
    C_GOLD,
    C_INDIGO,
    C_LINE,
    C_OK,
    C_ORG,
    C_PINK,
    C_SIDE,
    C_SUB,
    C_TEAL,
    C_TXT,
    C_VIO,
    C_WARN,
    F_NUM,
    F_UI,
    NATIVE_GPU_OK,
    Banner,
    hover,
    mix,
    scroll_area,
    setl,
    style_window,
)
from .updater import check_update, download_update, install_update


class App(LiveView, AnalysisView, HardwareView, ProgressView, ReplayView, TaskView, AccountView, SettingsView, Monitor, Reports):
    BG, FG = C_BG, C_TXT
    RED, YEL, GRN = C_BAD, C_WARN, C_OK

    def __init__(self):
        logging.basicConfig(level=logging.WARNING, format='%(asctime)s %(levelname)s %(message)s',
                            handlers=[RotatingFileHandler(os.path.join(DATA, 'hata.log'), maxBytes=512000, backupCount=2, encoding='utf-8')])
        self.jobs = Jobs()
        self.history = History(DATA)
        self.pm_retry = 0
        self.pm = PresentMon(None)  # PresentMon arka planda hazırlanır (ilk açılışta indirme pencereyi bekletmesin)
        self.net = NetMon(self.jobs)
        self.kmt = KmtGpu()  # oyunun çalıştığı kart (en çok VRAM)
        self.gpdh = GpuPdh(self.kmt.luid)
        self.cpdh = CpuPdh()
        self.procs = ProcMon(self.jobs)
        self.ngpu = NativeGpu()
        self.prev_game = None
        self.dio, self.dio_t = psutil.disk_io_counters(), time.time()
        self.events = []
        self.bench = None
        self.mini = None
        self.mx = {}
        self.tick_n = 0
        self.all_ft = FrameStats()
        self.window_stats = FrameWindow()
        self.usage = AppUsage()
        self.last_sample = self.last_usage = -10.0
        self.session = SessionStats()
        self.recent_perf = deque(maxlen=120)
        self.stut = 0
        self.start = None
        self.game_pid = None
        self.scan_t = 0
        self.pending_update = False
        psutil.cpu_percent(percpu=True)
        self.csv = open(SEC_CSV, 'w', encoding='utf-8-sig', buffering=1)
        self.perf = PerfLog()  # zaman damgalı saniyelik kayıt (maç raporu için)
        self.csv.write('Zaman,FPS,Low1,Takilma,CPU,MaxCekirdek,CPUSic,CPUMHz,GPUYuk,GPUSic,HotSpot,VRAMMB,RAMBosMB,GPUOrani,Darbogaz\n')

        r = self.root = tk.Tk()
        config.S = max(1.0, r.winfo_fpixels('1i') / 96)  # px() bu değeri kullanır
        r.title('PUBG Canlı İzleyici')
        r.configure(bg=self.BG)
        r.geometry(f'{px(1210)}x{px(820)}')
        r.minsize(px(1180), px(780))
        style_window(r)

        # ---- Sol menü ----
        side = tk.Frame(r, bg=C_SIDE, width=px(200)); side.pack(side='left', fill='y'); side.pack_propagate(False)
        tk.Frame(r, bg=C_LINE, width=1).pack(side='left', fill='y')
        head = tk.Frame(side, bg=C_SIDE); head.pack(fill='x', padx=18, pady=(18, 22))
        tk.Label(head, text='PUBG', bg=C_SIDE, fg=C_GOLD, font=(F_NUM, 24, 'bold')).pack(anchor='w')
        tk.Label(head, text=f'İZLEYİCİ  ·  v{VERSION}', bg=C_SIDE, fg=C_SUB, font=(F_UI, 8, 'bold')).pack(anchor='w')
        nav = tk.Frame(side, bg=C_SIDE); nav.pack(fill='x')
        foot = tk.Frame(side, bg=C_SIDE); foot.pack(side='bottom', fill='x', padx=12, pady=(0, 14))

        def sbtn(p, text, cmd, bg=C_SIDE, fg=C_TXT, over=C_CARD, font=(F_UI, 9, 'bold')):
            return hover(tk.Button(p, text=text, command=cmd, bg=bg, fg=fg, relief='flat', bd=0, font=font, anchor='w',
                                   padx=12, pady=6, cursor='hand2', activebackground=over, activeforeground=fg), over)

        self.upd_side = tk.Label(foot, text='↻  Güncelleme kontrol ediliyor…', bg=C_SIDE, fg=C_SUB, font=(F_UI, 8),
                                 anchor='w', justify='left', wraplength=px(170))
        for txt, cmd in (('▣   Mini mod', self.toggle_mini), ('▶   PUBG\'yi başlat', self.launch_pubg),
                         ('★   Yenilikler', self.show_changes)):
            sbtn(foot, txt, cmd).pack(fill='x', pady=1)
        tk.Frame(foot, bg=C_LINE, height=1).pack(fill='x', pady=10)
        sbtn(foot, 'in   Talep / öneri bildir', lambda: os.startfile(LINKEDIN), bg='#0a66c2', fg='white',
             over='#004182').pack(fill='x')
        tk.Label(foot, text='Talep, öneri ve hataları LinkedIn\'den iletebilirsin.', bg=C_SIDE, fg=C_SUB, font=(F_UI, 8),
                 anchor='w', justify='left', wraplength=px(170)).pack(fill='x', pady=(4, 10))
        dev = tk.Label(foot, text=f'Geliştiren\n{DEV}  ↗', bg=C_SIDE, fg=C_SUB, font=(F_UI, 9, 'bold'), anchor='w',
                       justify='left', cursor='hand2')
        dev.pack(fill='x')
        dev.bind('<Button-1>', lambda e: os.startfile(LINKEDIN))
        dev.bind('<Enter>', lambda e: dev.config(fg=C_ACC)); dev.bind('<Leave>', lambda e: dev.config(fg=C_SUB))
        self.upd_side.pack(fill='x', pady=(10, 0))

        # ---- İçerik alanı ----
        main = self.main = tk.Frame(r, bg=self.BG); main.pack(side='left', fill='both', expand=True)
        # Güncelleme bandı (yeni sürüm varsa görünür)
        self.rep_band = tk.Frame(main, bg='#1d2a1f', highlightthickness=1, highlightbackground='#2f5a3a')
        self.rep_txt = tk.Label(self.rep_band, text='', bg='#1d2a1f', fg=C_TXT, font=(F_UI, 10, 'bold'), anchor='w', justify='left',
                                wraplength=px(700))
        self.rep_txt.pack(side='left', padx=12, pady=6, fill='x', expand=True)
        tk.Button(self.rep_band, text='✕', command=lambda: self.rep_band.pack_forget(), bg='#1d2a1f', fg=C_SUB, relief='flat',
                  bd=0, font=(F_UI, 10), cursor='hand2', activebackground='#1d2a1f').pack(side='right', padx=(0, 8))
        self.rep_btn = hover(tk.Button(self.rep_band, text='▶  Raporu aç', bg=C_OK, fg='#0b0f17', relief='flat', bd=0,
                                       font=(F_UI, 10, 'bold'), padx=14, pady=4, cursor='hand2', activebackground='#6ee7b7'), '#6ee7b7')
        self.rep_btn.pack(side='right', padx=8)
        self.upd = tk.Frame(main, bg='#123247')
        self.upd_txt = tk.Label(self.upd, text='', bg='#123247', fg=C_TXT, font=(F_UI, 10, 'bold'), anchor='w', justify='left')
        self.upd_txt.pack(side='left', padx=12, pady=6, fill='x', expand=True)
        self.upd_btn = tk.Button(self.upd, text='Şimdi güncelle', command=self.apply_update, bg=C_ACC, fg='#0b0f17', relief='flat',
                                 bd=0, font=(F_UI, 10, 'bold'), padx=14, pady=4, cursor='hand2')
        self.upd_new = None
        self.upd_info = None
        hud = tk.Frame(main, bg=C_CARD, highlightthickness=1, highlightbackground=C_LINE)
        hud.pack(side='bottom', fill='x', padx=12, pady=(0, 10))
        self.hud_fps = tk.Label(hud, text='— FPS', bg=C_CARD, fg=C_TXT, font=(F_NUM, 16, 'bold'), padx=12, pady=3)
        self.hud_fps.pack(side='left')
        self.hud_rest = tk.Label(hud, text='', bg=C_CARD, fg=C_SUB, font=(F_UI, 10, 'bold'), padx=4)
        self.hud_rest.pack(side='left')
        self.tabs = {}
        self.banner = Banner(main)
        self.banner.c.pack(side='top', fill='x')
        self.f_live, self.live_in = scroll_area(main)  # Canlı sekmesi kaydırılabilir
        self.f_set = tk.Frame(main, bg=self.BG)
        self.f_info = tk.Frame(main, bg=self.BG)
        self.f_an = tk.Frame(main, bg=self.BG)
        self.f_acc = tk.Frame(main, bg=self.BG)
        self.f_hw = tk.Frame(main, bg=self.BG)
        self.f_vc = tk.Frame(main, bg=self.BG)
        self.f_rp = tk.Frame(main, bg=self.BG)
        self.f_tm = tk.Frame(main, bg=self.BG)
        self.f_st = tk.Frame(main, bg=self.BG)
        self.f_pg, self.pg_in = scroll_area(main)  # Gelişim sekmesi
        self.cur = None

        def show(f):
            for x in (self.f_pg, self.f_live, self.f_set, self.f_info, self.f_an, self.f_acc, self.f_hw, self.f_vc, self.f_rp, self.f_tm, self.f_st):
                x.pack_forget()
            f.pack(fill='both', expand=True, pady=(8, 0))
            self.cur = f
            for fr, (row, ind, ic, b, col, name, sub) in self.tabs.items():
                on = fr is f
                tint = mix(C_SIDE, col, 0.16) if on else C_SIDE
                for x in (row, ic, b):
                    x.config(bg=tint)
                ind.config(bg=col if on else C_SIDE)
                ic.config(fg=col if on else mix(col, C_SIDE, 0.35))
                b.config(fg=C_TXT if on else C_SUB, activebackground=tint)
                b._base = tint
                if on:
                    self.banner.set(name, sub, col)
            if f is self.f_set and not self.set_done:
                self.run_check()
            if f is self.f_st and not self.st_done:
                self.st_load()
            if f is self.f_info and not self.info_done:
                self.run_info()
            if f is self.f_vc and not self.vc_done:
                self.run_voice()
            if f is self.f_rp and not self.rp_done and load_cfg().get('api'):
                self.load_matches()
            if f is self.f_pg and self.pg_stale():
                self.run_progress()
            if f is self.f_tm:
                self.root.after(50, self.tm_start)
            if f is self.f_an:
                self.ev_dirty = True
                self.refresh_analysis()

        TABS = (('★', 'Gelişim', self.f_pg, C_GOLD, 'Zayıf yönlerin, çalışma planın ve hedeflerin · maçlarından otomatik'),
                ('◉', 'Canlı', self.f_live, C_OK, 'FPS, takılma, sıcaklık, yük ve ağ · oyun sırasında saniyede bir'),
                ('▤', 'Görev Yöneticisi', self.f_tm, C_ACC, 'İşlemci, bellek, disk, ağ ve ekran kartı · Windows sayaçları'),
                ('◧', 'Analiz', self.f_an, C_VIO, 'Performans testi, takılma kaydı ve kaynak kullanan programlar'),
                ('◈', 'Ayar Kontrolü', self.f_set, C_ORG, 'PUBG, Windows, fare ve klavye ayarların önerilenlerle karşılaştırılır'),
                ('⏻', 'Başlangıç', self.f_st, '#facc15', 'Bilgisayar açılırken başlayan programlar · açılışı yavaşlatanları kapat'),
                ('▦', 'Sistem Bilgisi', self.f_info, C_TEAL, 'İşlemci, ekran kartı, bellek, disk ve ekran'),
                ('⚡', 'Donanım Testi', self.f_hw, C_PINK, 'İşlemci, RAM ve disk testi · önceki sonuçlarla karşılaştırma'),
                ('♪', 'Takım Sesi', self.f_vc, C_INDIGO, 'Mikrofon, PUBG ve Discord ses ayarları'),
                ('▷', 'Maç Tekrarı', self.f_rp, C_BLUE, 'Maçlarını haritada oynat · indir, arkadaşına gönder · seni yayında gören yayıncılar'),
                ('◎', 'PUBG Hesap', self.f_acc, '#e879f9', 'API anahtarı, istatistikler ve son maçlar'))
        for icon, name, f, col, sub in TABS:
            row = tk.Frame(nav, bg=C_SIDE, cursor='hand2'); row.pack(fill='x', pady=1, padx=(0, 10))
            ind = tk.Frame(row, bg=C_SIDE, width=px(4)); ind.pack(side='left', fill='y')
            ic = tk.Label(row, text=icon, bg=C_SIDE, fg=col, font=(F_UI, 12, 'bold'), width=2, cursor='hand2')
            ic.pack(side='left', padx=(12, 2))
            b = tk.Button(row, text=name, command=lambda f=f: show(f), bg=C_SIDE, fg=C_SUB, relief='flat', bd=0,
                          font=(F_UI, 11, 'bold'), anchor='w', padx=6, pady=7, cursor='hand2', activeforeground=C_TXT)
            b.pack(side='left', fill='x', expand=True)
            for x in (row, ic):
                x.bind('<Button-1>', lambda e, f=f: show(f))

            def over(e, f=f, on=True):
                r_, _i, ic_, b_, col_, _n, _s = self.tabs[f]
                if self.cur is not f:
                    bg = mix(C_SIDE, col_, 0.08) if on else C_SIDE
                    for x in (r_, ic_, b_):
                        x.config(bg=bg)
            for x in (row, ic, b):
                x.bind('<Enter>', over, add='+')
                x.bind('<Leave>', lambda e, f=f: over(e, f, False), add='+')
            self.tabs[f] = (row, ind, ic, b, col, name, sub)
        self.set_done = False
        self.info_done = False
        self.st_done = False

        def lbl(size, bold=False, color=None, h=1, parent=None):
            l = tk.Label(parent or self.f_live, text='', bg=self.BG, fg=color or self.FG, anchor='w', justify='left',
                         font=('Segoe UI', size, 'bold' if bold else 'normal'), wraplength=550, height=h)
            l.pack(fill='x', padx=12)
            return l

        # Ayar kontrolü sekmesi
        top = tk.Frame(self.f_set, bg=self.BG); top.pack(fill='x', padx=12, pady=(8, 0))
        tk.Label(top, text='Fare DPI:', bg=self.BG, fg=self.FG, font=('Segoe UI', 10)).pack(side='left')
        self.e_dpi = tk.Entry(top, width=7, bg=C_CARD, fg=C_TXT, insertbackground=C_TXT, relief='flat',
                              highlightthickness=1, highlightbackground=C_LINE, highlightcolor=C_ACC, font=(F_UI, 10))
        self.e_dpi.pack(side='left', padx=6, ipady=2)
        self.e_dpi.insert(0, str(load_cfg().get('dpi', '')))
        tk.Label(top, text='(farenin yazılımında yazar, örn. 800)', bg=self.BG, fg=C_SUB, font=(F_UI, 8)).pack(side='left')
        self.v_auto = tk.IntVar(value=1 if load_cfg().get('auto', False) else 0)
        tk.Checkbutton(top, text='PUBG kapanınca önerilen ayarları otomatik uygula', variable=self.v_auto, command=self.toggle_auto,
                       bg=self.BG, fg=C_TXT, selectcolor=C_CARD, activebackground=self.BG, activeforeground=C_TXT,
                       font=(F_UI, 9, 'bold')).pack(side='right')
        def btn(p, text, cmd, bg=C_CARD):
            return hover(tk.Button(p, text=text, command=cmd, bg=bg, fg=C_TXT, relief='flat', bd=0, font=(F_UI, 10, 'bold'),
                                   padx=14, pady=6, cursor='hand2', activebackground=C_LINE, activeforeground=C_TXT))

        def textbox(p):
            t = tk.Text(p, bg=C_CARD, fg=self.FG, font=(F_UI, 10), wrap='word', relief='flat', padx=12, pady=8,
                        highlightthickness=1, highlightbackground=C_LINE, highlightcolor=C_LINE)
            t.pack(fill='both', expand=True, padx=12, pady=(8, 4))
            for tag, col in (('ok', self.GRN), ('warn', self.YEL), ('bad', self.RED), ('info', C_ACC), ('dim', C_SUB),
                             ('h', C_TXT)):
                t.tag_config(tag, foreground=col)
            t.tag_config('h', font=(F_UI, 11, 'bold'))
            return t

        profile_bar = tk.Frame(self.f_set, bg=self.BG)
        profile_bar.pack(fill='x', padx=12, pady=(6, 0))
        btn(profile_bar, 'Donanım profilleri', self.open_profiles, '#0369a1').pack(side='left')
        tk.Label(profile_bar, text='Grafik ayarlarını kaydet, karşılaştır ve oyun kapalıyken uygula.',
                 bg=self.BG, fg=C_SUB, font=(F_UI, 9)).pack(side='left', padx=10)
        self.txt = textbox(self.f_set)
        bb = tk.Frame(self.f_set, bg=self.BG); bb.pack(fill='x', padx=12, pady=(0, 8))
        btn(bb, '↻  Tekrar kontrol et', self.run_check).pack(side='left')
        btn(bb, 'Geri al', self.restore_settings).pack(side='left', padx=6)
        btn(bb, '✔  Önerilenleri uygula (yedek alır)', self.run_apply, '#047857').pack(side='right')
        btn(bb, '🛡  Windows optimizasyonu (yönetici)', self.run_winopt, '#1d4ed8').pack(side='right', padx=(0, 8))
        # Sistem bilgisi sekmesi
        self.itxt = textbox(self.f_info)
        ib = tk.Frame(self.f_info, bg=self.BG); ib.pack(fill='x', padx=12, pady=(0, 8))
        btn(ib, '↻  Yenile', self.run_info).pack(side='left')
        btn(ib, '⤓  Dosyaya kaydet', self.save_info).pack(side='right')
        self.build_live()
        self.build_analysis()
        self.build_account()
        self.build_hwtest()
        self.build_voice()
        self.build_startup()
        self.build_replay_tab()
        self.build_tm_tab()
        self.build_progress_tab()
        show(self.f_pg)
        self.bg(load_hw)
        self.bg(self.prepare_presentmon)
        NATIVE_GPU_OK[0] = bool(self.ngpu.kind)
        self.jobs.service('update_loop', self.update_loop)
        self.jobs.service('match_watch', self.match_watch)  # maç bitince rapor
        c = load_cfg()
        if c.get('last_ver') and c.get('last_ver') != VERSION:
            r.after(1500, lambda: self.show_changes(updated=True))
        if c.get('last_ver') != VERSION:
            c['last_ver'] = VERSION; save_cfg(c)
        self.dispatch_jobs()
        r.protocol('WM_DELETE_WINDOW', self.close)
        r.after(1000, self.tick)
        r.after(250, self.fast_tick)
        r.mainloop()

    def prepare_presentmon(self):
        try:
            exe = get_presentmon()
        except Exception:
            logging.exception('PresentMon hazırlanamadı')
            exe = None
        self.pm.exe = exe
        if not exe:
            self.pm_missing = True

    # ---------------- Güncelleme ----------------
    def side_status(self, text, col=C_SUB):
        self.jobs.post(lambda: setl(self.upd_side, text=text, fg=col))

    def update_loop(self):
        """Her açılışta hemen, sonra saatte bir yeni sürüm kontrol eder."""
        while True:
            self.side_status('↻  Güncelleme kontrol ediliyor…')
            try:
                info = check_update()
                if info and (not self.upd_info or info['ver'] != self.upd_info['ver']):
                    self.side_status(f"⬇  v{info['ver']} indiriliyor…", C_ACC)
                    self.jobs.post(lambda: self.show_upd(f"⬇  Yeni sürüm v{info['ver']} indiriliyor..."))
                    path = download_update(info, lambda f: self.jobs.post(lambda: self.show_upd(
                        f"⬇  Yeni sürüm v{info['ver']} indiriliyor... %{f * 100:.0f}")))
                    self.jobs.post(self.update_ready, info, path)
                    self.side_status(f"★  v{info['ver']} hazır", C_ACC)
                elif info:
                    self.side_status(f"★  v{info['ver']} hazır", C_ACC)
                elif not info:
                    self.jobs.post(self.hide_upd)  # önceki kontrolün hata bandı kalmasın
                    self.side_status(f'✔  Güncel  ·  v{VERSION}\nson kontrol {datetime.datetime.now():%H:%M}', C_OK)
            except Exception:
                logging.exception('Güncelleme kontrolü veya indirme başarısız')
                self.jobs.post(self.show_upd, 'Güncelleme alınamadı. Bir saat sonra yeniden denenecek.')
                self.side_status(f'⚠  Güncelleme kontrol edilemedi\n(internet?)  ·  v{VERSION}', C_WARN)
            if self.jobs.stop.wait(3600):
                return

    def hide_upd(self):
        if not self.upd_new:
            self.upd.pack_forget()

    def show_upd(self, text, button=False):
        if not self.upd.winfo_ismapped():
            self.upd.pack(fill='x', padx=12, pady=(10, 0), before=self.cur)
        setl(self.upd_txt, text=text)
        if button and not self.upd_btn.winfo_ismapped():
            self.upd_btn.pack(side='right', padx=10)

    def update_ready(self, info, path):
        self.upd_info, self.upd_new = info, path
        notes = (self.upd_info.get('notes') or '').strip().splitlines()
        short = ' · '.join(x.strip('-*• ').strip() for x in notes if x.strip())[:220]
        self.show_upd(f"★  Yeni sürüm v{self.upd_info['ver']} hazır.  {short}", button=True)
        if not getattr(sys, 'frozen', False):
            return
        self.pending_update = self.game_running()
        if not self.pending_update:
            self.root.after(4000, self.apply_update)  # oyun kapalı: kendiliğinden güncellenir

    def apply_update(self):
        if not self.upd_new or not getattr(sys, 'frozen', False):
            return
        if recovery_lock.locked():
            self.root.after(3000, self.apply_update)
            return
        if self.game_running():
            self.show_upd('★  Güncelleme hazır. PUBG kapanınca otomatik kurulacak.', button=True)
            self.pending_update = True
            return
        self.show_upd(f"↻  v{self.upd_info['ver']} kuruluyor, program yeniden açılacak...")
        try:
            install_update(self.upd_new, self.upd_info)
            self.upd_new = None
        except Exception as e:
            logging.exception('Güncelleme kurulamadı')
            self.upd_info = self.upd_new = None
            self.upd_btn.pack_forget()
            self.show_upd(f'✖ Güncelleme kurulamadı: {e}. Sonraki kontrolde tekrar denenecek.')
            return
        self.root.after(800, lambda: self.close(report=False))

    def show_changes(self, updated=False):
        w = tk.Toplevel(self.root)
        w.title('Yenilikler'); w.configure(bg=C_BG); w.attributes('-topmost', True); w.geometry(f'{px(620)}x{px(480)}')
        style_window(w)
        tk.Label(w, text=(f'✔  v{VERSION} sürümüne güncellendi' if updated else f'PUBG İzleyici v{VERSION}'), bg=C_BG, fg=C_OK if updated else C_ACC,
                 font=(F_NUM, 15, 'bold')).pack(anchor='w', padx=16, pady=(14, 6))
        t = tk.Text(w, bg=C_CARD, fg=C_TXT, font=(F_UI, 10), relief='flat', wrap='word', padx=12, pady=10)
        t.pack(fill='both', expand=True, padx=16, pady=(0, 10))
        t.tag_config('h', foreground=C_ACC, font=(F_UI, 11, 'bold'))
        for ver, items in CHANGES:
            t.insert('end', f'v{ver}\n', 'h')
            for it in items:
                t.insert('end', f'  •  {it}\n')
            t.insert('end', '\n')
        t.config(state='disabled')
        foot = tk.Frame(w, bg=C_BG); foot.pack(fill='x', padx=16, pady=(0, 12))
        tk.Label(foot, text=f'Geliştiren: {DEV}', bg=C_BG, fg=C_SUB, font=(F_UI, 9, 'bold')).pack(side='left')
        if LINKEDIN:
            hover(tk.Button(foot, text='in  LinkedIn', command=lambda: os.startfile(LINKEDIN), bg='#0a66c2', fg='white',
                            relief='flat', bd=0, font=(F_UI, 9, 'bold'), padx=12, pady=3, cursor='hand2',
                            activebackground='#004182', activeforeground='white'), '#004182').pack(side='left', padx=10)
        tk.Button(foot, text='Tamam', command=w.destroy, bg=C_ACC, fg='#0b0f17', relief='flat', bd=0, font=(F_UI, 10, 'bold'),
                  padx=18, pady=4).pack(side='right')

    def _fill(self, t, rows):
        t.config(state='normal'); t.delete('1.0', 'end')
        for txt, tag in rows:
            t.insert('end', txt, tag) if tag else t.insert('end', txt)
        t.config(state='disabled')

    def bg(self, work, done=None):
        self.jobs.submit(work, done)

    def dispatch_jobs(self):
        self.jobs.dispatch()
        if not self.jobs.stop.is_set():
            delay = 150 if self.root.state() in ('iconic', 'withdrawn') else 50
            self.root.after(delay if self.jobs.results.empty() else 5, self.dispatch_jobs)

    def auto_apply(self):
        if load_cfg().get('auto') is not True or self.game_running():
            return

        def work():
            if not HW:
                load_hw()
            return apply_recommended()

        def done(msgs, err):
            if err:
                setl(self.l_state, text=f'Otomatik ayar hatası: {err}'); return
            changed = [m for m in msgs if not m.startswith(('Değiştirilecek', 'Elle', 'PUBG yedeği'))]
            self.set_done = False
            if changed:
                self.last_auto = msgs
                self.auto_msg = '⚙  Ayarlar otomatik uygulandı:  ' + ' · '.join(changed[:6]) + (' …' if len(changed) > 6 else '')
                self.auto_until = time.time() + 15
        self.bg(work, done)

    def toggle_auto(self):
        c = load_cfg()
        if self.v_auto.get() and not messagebox.askyesno('Otomatik ayarlar', 'Her oyun kapanışında PUBG, Windows, güç planı, fare, klavye ve erişilebilirlik ayarları değişebilir. Etkinleştirilsin mi?'):
            self.v_auto.set(0)
        previous = c.get('auto', False)
        c['auto'] = bool(self.v_auto.get())
        if not save_cfg(c):
            self.v_auto.set(int(previous))
            messagebox.showerror('Ayarlar', 'Tercih kaydedilemedi.')
            return False
        return True

    def toggle_mini(self):
        if self.mini:
            self.mini.destroy(); self.mini = None; self.root.deiconify(); return
        m = self.mini = tk.Toplevel(self.root)
        m.overrideredirect(True); m.attributes('-topmost', True); m.attributes('-alpha', 0.88); m.configure(bg=C_BG)
        self.mini_l = tk.Label(m, text='...', bg=C_BG, fg=C_TXT, font=(F_NUM, 12, 'bold'), padx=14, pady=7)
        self.mini_l.pack()
        tk.Label(m, text='çift tık: büyük pencere · sürükle: taşı', bg=C_BG, fg=C_SUB, font=(F_UI, 7)).pack(pady=(0, 3))
        pos = load_cfg().get('mini', '+30+30')
        m.geometry(pos)

        def down(e):
            m._ox, m._oy = e.x_root - m.winfo_x(), e.y_root - m.winfo_y()

        def move(e):
            m.geometry(f'+{e.x_root - m._ox}+{e.y_root - m._oy}')

        def up(e):
            c = load_cfg(); c['mini'] = f'+{m.winfo_x()}+{m.winfo_y()}'; save_cfg(c)

        for w in (m, self.mini_l):
            w.bind('<ButtonPress-1>', down); w.bind('<B1-Motion>', move); w.bind('<ButtonRelease-1>', up)
            w.bind('<Double-Button-1>', lambda e: self.toggle_mini())
        self.root.withdraw()

    # ---------------- Maç bitince otomatik rapor ----------------
    def match_watch(self):
        """Oyun açıkken (ya da kapandıktan sonraki 15 dk) 2 dakikada bir son maçı sorar; yeni maç bittiyse raporunu
        hazırlar. En düşük öncelikte çalışır, oyun sırasında büyük harita indirmez (pingi etkilemesin)."""
        try:
            k = ctypes.windll.kernel32
            k.SetThreadPriority(ctypes.c_void_p(k.GetCurrentThread()), -2)  # THREAD_PRIORITY_LOWEST
        except Exception:
            pass
        seen, tries = None, 0
        while not self.jobs.stop.wait(120):
            c = load_cfg()
            key = c.get('api')
            if not key or not (self.game_pid or time.time() - getattr(self, 'game_end', 0) < 900):
                continue
            try:
                aid, nm, ids = recent_matches(key, c.get('name', ''), 1)
            except Exception:
                continue
            if seen is None:  # ilk sorguda görülen maç, program açılmadan önce oynanmış: rapor gösterilmez
                seen = ids[0] if ids else ''  # son 14 günde maç yoksa ilk biten maç yenidir
                continue
            if not ids or ids[0] == seen:
                continue
            try:
                m = match_summary(ids[0], key, aid)
                out, img, hd, rep = build_replay(m)
            except Exception:
                logging.warning('Maç raporu hazırlanamadı', exc_info=True)
                tries += 1
                if tries >= 5:  # veri geç gelebilir: 5 kez denenir, sonra bu maç bırakılır
                    seen, tries = ids[0], 0
                continue
            seen, tries = ids[0], 0
            self.jobs.post(self.show_report_band, m, out, rep)

    def show_report_band(self, m, out, rep):
        self.pg_dirty = True
        mapn = MAP_INFO.get(m['map'], (m['map'],))[0]
        top = ''
        if rep:
            t = next((x for x in rep['tips'] if x[0] in ('bad', 'warn')), None)
            top = ('   ·   ' + t[1]) if t else (('   ·   ' + rep['good'][0]) if rep['good'] else '')
        setl(self.rep_txt, text=f"★  Maç raporu hazır: #{m.get('rank') or '?'} {mapn} · {m.get('kills', 0)} öldürme · "
                                f"{m.get('dmg', 0):.0f} hasar{top}"[:260])
        self.rep_btn.config(command=lambda: os.startfile(out))
        if not self.rep_band.winfo_ismapped():
            self.rep_band.pack(fill='x', padx=12, pady=(10, 0), before=self.cur)

    def close(self, report=True):
        self.jobs.close()
        try:
            self.csv.close()
            self.perf.close()
        except Exception:
            pass
        try:
            a = self.all_ft
            if len(a) > 3000:
                self.history.append({'date': datetime.datetime.now().strftime('%d.%m %H:%M'), 'type': 'Oturum',
                          'fps': len(a) / (a.total / 1000), 'low1': 1000 / a.percentile(0.99), 'low01': 1000 / a.percentile(0.999),
                          'st': self.stut, 'cpu': self.session.peaks['CPUSic'],
                          'gpu': self.session.peaks['GPUSic'], 'gfx': gfx_snapshot()})
        except Exception:
            logging.exception("Oturum kaydedilemedi")
        try:
            self.pm.stop()
        except Exception:
            logging.exception('PresentMon durdurulamadı')
        try:
            self.write_report()
            if report and len(self.all_ft) >= 100:  # oyun hiç ölçülmediyse boş rapor açılmaz
                os.startfile(REPORT)
        except Exception:
            logging.exception('Oturum raporu oluşturulamadı')
        finally:
            self.root.destroy()

