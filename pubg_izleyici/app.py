# Uygulama
from array import array
import collections
import ctypes
import datetime
import os
import psutil
import sys
import threading
import time
import tkinter as tk
from . import config
from .config import CHANGES, DEV, GAME, LINKEDIN, REPORT, SEC_CSV, VERSION, px
from .sensors.presentmon import PresentMon, get_presentmon
from .sensors.sharedmem import cpu_sensor, gpu_sensor, hwinfo_cpu
from .sensors.nativegpu import NativeGpu, pct
from .hardware import LIM, load_cfg, load_hw, save_cfg
from .sensors.net import NetMon
from .sensors.pdh import CpuPdh, GpuPdh, KmtGpu
from .sensors.procs import ProcMon
from .pubg.api import gfx_snapshot, load_hist, save_hist
from .updater import check_update, download_update, install_update
from .pubg.replay import MAP_INFO, build_replay, match_summary, recent_matches
from .pubg.coach import PerfLog
from .ui.widgets import C_BLUE, C_GOLD, C_INDIGO, C_ORG, C_PINK, C_TEAL, C_VIO, Banner, mix, C_ACC, C_BAD, C_BG, C_CARD, C_LINE, C_OK, C_SIDE, C_SUB, C_TXT, C_WARN, F_NUM, F_UI, NATIVE_GPU_OK, hover, scroll_area, setl, start_sensor_apps, style_window
from .ui.tab_live import LiveTab
from .ui.tab_analysis import AnalysisTab
from .ui.tab_settings import SettingsTab
from .ui.tab_sysinfo import SysInfoTab
from .ui.tab_voice import VoiceTab
from .ui.tab_hwtest import HwTestTab
from .ui.tab_progress import ProgressTab
from .ui.tab_replay import ReplayTab
from .ui.tab_taskman import TaskManTab
from .ui.tab_account import AccountTab


class App(LiveTab, AnalysisTab, SettingsTab, SysInfoTab, VoiceTab, HwTestTab, ProgressTab, ReplayTab, TaskManTab, AccountTab):
    BG, FG = C_BG, C_TXT
    RED, YEL, GRN = C_BAD, C_WARN, C_OK

    def __init__(self):
        self.pm = PresentMon(None)  # PresentMon arka planda hazırlanır (ilk açılışta indirme pencereyi bekletmesin)
        self.net = NetMon()
        self.kmt = KmtGpu()  # oyunun çalıştığı kart (en çok VRAM)
        self.gpdh = GpuPdh(self.kmt.luid)
        self.cpdh = CpuPdh()
        self.procs = ProcMon()
        self.ngpu = NativeGpu()
        self.prev_game = None
        self.dio, self.dio_t = psutil.disk_io_counters(), time.time()
        self.events = []
        self.bench = None
        self.mini = None
        self.mx = {}
        self.tick_n = 0
        self.all_ft = array('f')  # oturumun tüm kare süreleri; float listesine göre 8 kat az bellek
        self.win = collections.deque(maxlen=10)
        self.secs = []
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
        self.f_pg, self.pg_in = scroll_area(main)  # Gelişim sekmesi
        self.cur = None

        def show(f):
            for x in (self.f_pg, self.f_live, self.f_set, self.f_info, self.f_an, self.f_acc, self.f_hw, self.f_vc, self.f_rp, self.f_tm):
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
                ('▦', 'Sistem Bilgisi', self.f_info, C_TEAL, 'İşlemci, ekran kartı, bellek, disk ve ekran'),
                ('⚡', 'Donanım Testi', self.f_hw, C_PINK, 'İşlemci, RAM ve disk testi · önceki sonuçlarla karşılaştırma'),
                ('♪', 'Takım Sesi', self.f_vc, C_INDIGO, 'Mikrofon, PUBG ve Discord ses ayarları'),
                ('▷', 'Maç Tekrarı', self.f_rp, C_BLUE, 'Maçlarını haritada oynat · maç sonu koç raporu'),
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

        def lbl(size, bold=False, color=None, h=1, parent=None):
            l = tk.Label(parent or self.f_live, text='', bg=self.BG, fg=color or self.FG, anchor='w', justify='left',
                         font=('Segoe UI', size, 'bold' if bold else 'normal'), wraplength=550, height=h)
            l.pack(fill='x', padx=12)
            return l

        self.build_settings_tab()
        self.build_info_tab()
        self.build_live()
        self.build_analysis()
        self.build_account()
        self.build_hwtest()
        self.build_voice()
        self.build_replay_tab()
        self.build_tm_tab()
        self.build_progress_tab()
        show(self.f_pg)
        threading.Thread(target=load_hw, daemon=True).start()
        threading.Thread(target=self.prepare_presentmon, daemon=True).start()
        NATIVE_GPU_OK[0] = bool(self.ngpu.kind)
        threading.Thread(target=self.update_loop, daemon=True).start()
        threading.Thread(target=self.match_watch, daemon=True).start()  # maç bitince rapor
        c = load_cfg()
        if c.get('last_ver') and c.get('last_ver') != VERSION:
            r.after(1500, lambda: self.show_changes(updated=True))
        if c.get('last_ver') != VERSION:
            c['last_ver'] = VERSION; save_cfg(c)
        threading.Thread(target=start_sensor_apps, daemon=True).start()
        r.protocol('WM_DELETE_WINDOW', self.close)
        r.after(1000, self.tick)
        r.after(250, self.fast_tick)
        r.mainloop()

    def prepare_presentmon(self):
        try:
            exe = get_presentmon()
        except Exception:
            exe = None
        self.pm.exe = exe
        if not exe:
            self.pm_missing = True

    # ---------------- Güncelleme ----------------
    def side_status(self, text, col=C_SUB):
        self.root.after(0, lambda: setl(self.upd_side, text=text, fg=col))

    def update_loop(self):
        """Her açılışta hemen, sonra saatte bir yeni sürüm kontrol eder."""
        while True:
            self.side_status('↻  Güncelleme kontrol ediliyor…')
            try:
                info = check_update()
                if info and (not self.upd_info or info['ver'] != self.upd_info['ver']):
                    self.upd_info = info
                    self.side_status(f"⬇  v{info['ver']} indiriliyor…", C_ACC)
                    self.root.after(0, lambda: self.show_upd(f"⬇  Yeni sürüm v{info['ver']} indiriliyor..."))
                    path = download_update(info, lambda f: self.root.after(0, lambda: self.show_upd(
                        f"⬇  Yeni sürüm v{info['ver']} indiriliyor... %{f * 100:.0f}")))
                    self.upd_new = path
                    self.side_status(f"★  v{info['ver']} hazır, kuruluyor", C_ACC)
                    self.root.after(0, self.update_ready)
                elif not info:
                    self.side_status(f'✔  Güncel  ·  v{VERSION}\nson kontrol {datetime.datetime.now():%H:%M}', C_OK)
            except Exception:
                self.side_status(f'⚠  Güncelleme kontrol edilemedi\n(internet?)  ·  v{VERSION}', C_WARN)
            time.sleep(3600)

    def show_upd(self, text, button=False):
        if not self.upd.winfo_ismapped():
            self.upd.pack(fill='x', padx=12, pady=(10, 0), before=self.cur)
        setl(self.upd_txt, text=text)
        if button and not self.upd_btn.winfo_ismapped():
            self.upd_btn.pack(side='right', padx=10)

    def update_ready(self):
        notes = (self.upd_info.get('notes') or '').strip().splitlines()
        short = ' · '.join(x.strip('-*• ').strip() for x in notes if x.strip())[:220]
        self.show_upd(f"★  Yeni sürüm v{self.upd_info['ver']} hazır.  {short}", button=True)
        if not getattr(sys, 'frozen', False):
            return
        if not self.game_running():
            self.root.after(4000, self.apply_update)  # oyun kapalı: kendiliğinden güncellenir

    def apply_update(self):
        if not self.upd_new or not getattr(sys, 'frozen', False):
            return
        if self.game_running():
            self.show_upd('★  Güncelleme hazır. PUBG kapanınca otomatik kurulacak.', button=True)
            self.pending_update = True
            return
        self.show_upd(f"↻  v{self.upd_info['ver']} kuruluyor, program yeniden açılacak...")
        try:
            install_update(self.upd_new)
        except Exception as e:
            self.show_upd(f'✖  Güncelleme kurulamadı: {e}. Programı yönetici olarak açıp tekrar dene.', button=True)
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

    def bg(self, work, done=None):
        """work() arka planda çalışır, sonucu done(sonuç) ile arayüz iş parçacığında işlenir. Pencere donmaz."""
        def run():
            try:
                res, err = work(), None
            except Exception as e:
                res, err = None, e
            if done:
                self.root.after(0, lambda: done(res, err))
        threading.Thread(target=run, daemon=True).start()

    def _fill(self, t, rows):
        t.config(state='normal'); t.delete('1.0', 'end')
        for txt, tag in rows:
            t.insert('end', txt, tag) if tag else t.insert('end', txt)
        t.config(state='disabled')

    def launch_pubg(self):
        if self.game_running():
            return
        try:
            os.startfile('steam://rungameid/578080')
        except OSError:
            pass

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
            k.SetThreadPriority(k.GetCurrentThread(), -2)  # THREAD_PRIORITY_LOWEST
        except Exception:
            pass
        seen = None
        while True:
            time.sleep(120)
            c = load_cfg()
            key = c.get('api')
            if not key or not (self.game_pid or time.time() - getattr(self, 'game_end', 0) < 900):
                continue
            try:
                aid, nm, ids = recent_matches(key, c.get('name', ''), 1)
            except Exception:
                continue
            if not ids:
                continue
            if seen is None:  # ilk sorguda görülen maç, program açılmadan önce oynanmış: rapor gösterilmez
                seen = ids[0]
                continue
            if ids[0] == seen:
                continue
            seen = ids[0]
            try:
                m = match_summary(ids[0], key, aid)
                out, img, hd, rep = build_replay(m)
            except Exception:
                continue
            self.root.after(0, lambda m=m, out=out, rep=rep: self.show_report_band(m, out, rep))
            self.pg_dirty = True  # Gelişim sekmesi açılınca yeni maç da analize girsin

    def show_report_band(self, m, out, rep):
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
            mode = self.ui_mode()
            f = self.pm.fast_fps() if self.game_pid and mode else None
            if f is not None:
                col = C_OK if f >= LIM['cap'] * 0.6 else C_WARN
                if mode == 'full':
                    setl(self.hud_fps, text=f'{f:.0f} FPS', fg=col)
                    setl(self.v_fps, text=f'{f:.0f}', fg=C_TXT)
                if self.mini:
                    t = self.mini_l.cget('text')
                    setl(self.mini_l, text=f'{f:.0f} FPS' + (t[t.index('   1%'):] if '   1%' in t else ''))
        except Exception:
            pass
        self.root.after(250, self.fast_tick)

    def tick(self):
        try:
            self.update()
        except Exception as e:
            setl(self.l_state, text=f'Hata: {e}')
        self.root.after(1000, self.tick)

    def update(self):
        game = self.game_running()
        if self.prev_game is None and not game:
            self.root.after(2500, self.auto_apply)
        elif self.prev_game and not game:
            self.game_end = time.time()
            self.root.after(7000, self.auto_apply)
            if getattr(self, 'pending_update', False):
                self.root.after(12000, self.apply_update)
        self.prev_game = game
        if game:
            if self.pm.exe and not self.pm.running():
                self.pm.start()
            if self.start is None:
                self.start = time.time()

        # Kareler
        ft, gb = self.pm.take() if game else ([], 0.0)
        self.all_ft.extend(ft)
        self.win.append({'F': ft, 'St': 0})
        wa = [v for x in self.win for v in x['F']]
        med = pct(wa, 0.5)
        thr = max(3 * med, 20)
        st = sum(1 for v in ft if v > thr)
        self.win[-1]['St'] = st
        self.stut += st
        st10 = sum(x['St'] for x in self.win)
        sum_ft = sum(ft)
        fps = len(ft) / (sum_ft / 1000) if ft else 0
        low1 = 1000 / pct(wa, 0.99) if len(wa) >= 50 else 0
        low01 = 1000 / pct(wa, 0.999) if len(wa) >= 500 else 0
        ratio = min(1, gb / sum_ft) if gb > 0 and sum_ft > 0 else None

        # Sensörler
        cu = self.cpdh.read()  # Görev Yöneticisi ile aynı sayaç
        if cu:
            cpu_tot, per = round(cu[0]), cu[1]
        else:
            per = psutil.cpu_percent(percpu=True)
            cpu_tot = round(sum(per) / len(per)) if per else 0
        core_max = round(max(per)) if per else 0
        ram_free = round(psutil.virtual_memory().available / 1048576)
        # İşlemci sıcaklığı: önce HWiNFO'nun "CPU (Tctl/Tdie)" değeri (AMD Software/Adrenalin ve Ryzen Master'ın
        # gösterdiği değer), yoksa Core Temp'in en sıcak çekirdeği. İkisi farklı ölçümdür; Ryzen'de ~5°C fark olur.
        hwc, ctc = hwinfo_cpu(), cpu_sensor()
        if hwc and ctc:
            hwc.update(TJ=ctc.get('TJ'), MHz=ctc.get('MHz'), Name=ctc.get('Name'))
        cpu = hwc or ctc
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
        gpu = dict(gpu or {'T': 0, 'HS': 0, 'Load': 0, 'VRAM': 0, 'Pwr': 0})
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
        gz = bool(gpu.get('T'))
        if gsrc and not gpu.get('Clk') and not gpu.get('HS'):
            gsrc = ''
        n = self.net.stats()
        cpu_t = cpu['T'] if cpu else 0
        if cpu and cpu.get('TJ'):
            LIM['hot'] = int(cpu['TJ']) - 3
        cpu_mhz = (cpu or {}).get('MHz') or self.cpdh.mhz()  # Core Temp yoksa Windows sayacı
        g_t = gpu['T'] if gpu else 0
        hs = gpu['HS'] if gpu else 0
        g_load = gpu['Load'] if gpu else 0
        vram = gpu['VRAM'] if gpu else 0
        pwr = gpu['Pwr'] if gpu else 0

        # Darboğaz
        bound = '-'
        if ft:
            # Oyun içi sınır ya da lobi sınırı (30/60 sabit): darboğaz yok, FPS bilerek sınırlanıyor
            if LIM['cap'] - 10 <= fps <= LIM['cap'] + 4 or any(abs(fps - c) <= 2.5 for c in (30, 60)):
                bound = 'Limit'
            elif ratio is not None:
                bound = 'GPU' if ratio >= 0.9 else ('CPU' if ratio < 0.75 else 'Karışık')
            elif g_load >= 95:
                bound = 'GPU'
            elif 0 < g_load < 80:
                bound = 'CPU'

        # Disk
        io, tnow = psutil.disk_io_counters(), time.time()
        dt = max(0.2, tnow - self.dio_t)
        dr = (io.read_bytes - self.dio.read_bytes) / dt / 1048576 if io and self.dio else 0
        dw = (io.write_bytes - self.dio.write_bytes) / dt / 1048576 if io and self.dio else 0
        self.dio, self.dio_t = io, tnow

        # Takılma kaydı
        if st and ft:
            top = [x for x in self.procs.get() if x[1].lower() not in ('tslgame.exe', 'pubg_izleyici.exe', 'presentmon.exe')
                   and not x[1].lower().startswith('presentmon')][:3]
            if cpu_t >= LIM['hot']:
                why = f'işlemci ısınması ({cpu_t}°C)'
            elif dr >= 150:
                why = f'diskten yoğun okuma ({dr:.0f} MB/s): harita ya da eşya yüklemesi'
            elif vram >= LIM['vfull']:
                why = 'VRAM dolu'
            elif top and top[0][0] >= 10:
                why = f'arka plan programı: {top[0][1]} (%{top[0][0]:.0f} işlemci)'
            elif core_max >= 95:
                why = 'bir işlemci çekirdeği %100 dolu'
            else:
                why = 'oyun motoru / sürücü (donanım normal)'
            self.events.append({'t': datetime.datetime.now().strftime('%H:%M:%S'), 'n': st, 'max': max(ft), 'cpu_t': cpu_t,
                                'core': core_max, 'dr': dr, 'vram': vram, 'ping': n.get('ping'), 'why': why,
                                'top': ', '.join(f'{x[1]} %{x[0]:.0f}' for x in top)})
            self.events = self.events[-300:]
            self.ev_dirty = True

        # Performans testi
        if self.bench is not None:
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

        # Kayıt
        if ft:
            self.secs.append({'FPS': fps, 'St': st, 'CPU': cpu_tot, 'CoreMax': core_max, 'CPUSic': cpu_t,
                              'MHz': cpu_mhz, 'GPU': g_load, 'GPUSic': g_t, 'HotSpot': hs, 'VRAM': vram,
                              'RAMBos': ram_free, 'Bound': bound, 'Ping': n['ping'] or 0, 'Loss': n['loss'],
                              'Jit': n['jit']})
            self.csv.write(','.join(map(str, [datetime.datetime.now().strftime('%H:%M:%S'), round(fps), round(low1), st,
                                           cpu_tot, core_max, cpu_t, cpu_mhz, g_load, g_t, hs, vram, ram_free,
                                           '' if ratio is None else f'{ratio:.2f}', bound])) + '\n')
            self.perf.write([round(time.time(), 1), round(fps), round(low1), st, round(max(ft), 1), cpu_t, cpu_tot, core_max, g_t,
                             g_load, n['ping'], n['loss'], bound])

        # Ekran
        mode = self.ui_mode()
        rv = ({'ft': ft, 'fps': fps, 'low1': low1, 'low01': low01, 'ftavg': (sum_ft / len(ft)) if ft else 0,
                     'ftmax': max(ft) if ft else None, 'game': game, 'bound': bound, 'st10': st10, 'ratio': ratio,
                     'cpu_t': cpu_t, 'cpu_tot': cpu_tot, 'cpu_mhz': cpu_mhz, 'core_max': core_max, 'per': per,
                     'cores': cpu.get('Cores', []) if cpu else [], 'g_t': g_t, 'hs': hs, 'g_load': g_load, 'gz': gz,
                     'pwr': pwr, 'vram': vram, 'net': n, 'gdet': gpu if gz else {}, 'dr': dr, 'dw': dw})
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

        # Canlı teşhis
        iss = []
        if cpu_t >= LIM['hot']:
            iss.append(f'İşlemci {cpu_t}°C: ısınıp hızını düşürüyor, FPS düşüyor. Sebep soğutma.')
        if hs >= 100 or g_t >= 85:
            iss.append(f'Ekran kartı çok sıcak (GPU {g_t}°C, hot spot {hs}°C).')
        if vram >= LIM['vfull']:
            iss.append('VRAM dolu. Doku kalitesini bir kademe düşür.')
        if 0 < ram_free < 3000:
            iss.append('RAM dolu. Arka plandaki programları kapat.')
        if st10 >= 3:
            why = ('işlemci ısınması' if cpu_t >= LIM['hot'] else
                   'bir çekirdek %100 dolu (arka plan programı ya da oyun)' if core_max >= 95 else
                   'VRAM dolu' if vram >= LIM['vfull'] else
                   'oyunun anlık yüklemesi ya da sürücü (donanım normal)')
            iss.append(f"Son 10 sn'de {st10} takılma. Sebep: {why}.")
        if n['n'] >= 5 and (n['loss'] >= 10 or n['jit'] >= 20):
            iss.append(f"Ağ sorunu: kayıp %{n['loss']}, dalgalanma {n['jit']} ms. Oyunda geri ışınlanma ve gecikmeli vuruş yapar. "
                       "Wi-Fi yerine kablo kullan, modemi yeniden başlat.")
        elif n['n'] >= 5 and n['loss'] > 0:
            iss.append(f"Ağda hafif paket kaybı (%{n['loss']}).")
        if game and n['down'] >= 20:
            iss.append(f"Arka planda indirme var (↓ {n['down']:.0f} Mbit/s). Steam, Windows Update ya da tarayıcıyı kontrol et.")
        if game and LIM['hz'] and fps > LIM['hz'] + 5:
            iss.append(f"FPS ({fps:.0f}) ekran hızını ({LIM['hz']} Hz) aşıyor: FreeSync devre dışı kalıyor, gecikme ve yırtılma olur. "
                       f"Oyunda FPS sınırını Özel {LIM['cap']} yap.")
        if bound == 'CPU' and cpu_t < LIM['hot'] and fps < LIM['cap'] - 10:
            iss.append("FPS'yi işlemci / oyun motoru sınırlıyor, ekran kartı bekliyor. Görüş Mesafesi'ni düşürmek yardımcı olur.")
        if not iss and time.time() < getattr(self, 'auto_until', 0):
            txt, col = self.auto_msg, C_ACC
        elif not iss:
            txt = '✔  SORUN YOK'
            if bound == 'GPU':
                txt += '   ·   Ekran kartı tam çalışıyor. Daha fazla FPS için grafik ayarlarını düşür.'
            col = C_OK
        else:
            txt = '\n'.join('●  ' + x for x in iss[:3])
            col = C_BAD if (cpu_t >= LIM['hot'] or st10 >= 3 or hs >= 100) else C_WARN
        setl(self.ban_strip, bg=col)
        setl(self.ban_txt, text=txt, fg=col if not iss else C_TXT)
        if game and self.start:
            el = int(time.time() - self.start)
            setl(self.l_state, text=f'PUBG ölçümü: {el // 60} dk {el % 60} sn   |   kapatınca rapor açılır')
        else:
            setl(self.l_state, text='PresentMon indirilemedi: FPS ölçülemez, sensörler çalışır.' if getattr(self, 'pm_missing', False)
                 else 'PUBG kapalı: sistem ve ağ değerleri canlı. FPS ölçümü oyun açılınca kendiliğinden başlar.')

    # ---------------- Rapor ----------------
    def write_report(self):
        s, n, a = self.secs, len(self.secs), self.all_ft
        if n < 5 or len(a) < 100:
            with open(REPORT, 'w', encoding='utf-8-sig') as f:
                f.write('Yeterli veri yok (en az birkaç saniye oyun içinde ölçülmeli).\n')
            return
        o = [f'PUBG İzleyici Raporu - {datetime.datetime.now():%d.%m.%Y %H:%M}']
        avg = len(a) / (sum(a) / 1000)
        o.append(f'Süre: {n} sn | Ortalama FPS: {avg:.0f} | 1% düşük: {1000 / pct(a, 0.99):.0f} | '
                 f'0.1% düşük: {1000 / pct(a, 0.999):.0f} | Takılma: {self.stut}')
        mx = lambda k: max(x[k] for x in s)
        hi = [f'{name} {v}°C' for name, v in (('CPU', mx('CPUSic')), ('GPU', mx('GPUSic')), ('Hot spot', mx('HotSpot'))) if v]
        if mx('VRAM'):
            hi.append(f"VRAM {mx('VRAM') / 1024:.1f} GB")
        o.append('En yüksek: ' + (' | '.join(hi) if hi else 'sıcaklık ve VRAM ölçülemedi'))  # ölçülmeyen değer 0 diye yazılmasın
        pc = lambda f: round(100 * sum(1 for x in s if f(x)) / n)
        o.append(f"Darboğaz dağılımı: GPU %{pc(lambda x: x['Bound'] == 'GPU')} | İşlemci/oyun motoru %{pc(lambda x: x['Bound'] == 'CPU')} | "
                 f"FPS limitinde %{pc(lambda x: x['Bound'] == 'Limit')} | Karışık %{pc(lambda x: x['Bound'] == 'Karışık')}")
        o.append('')

        issues = []
        hot = pc(lambda x: x['CPUSic'] >= LIM['hot'])
        if hot:
            issues.append((hot * 2, f"İşlemci zamanın %{hot}'inde {LIM['hot']}°C ve üstündeydi. İşlemci ısınınca hızını düşürüyor, FPS de düşüyor. "
                                    "Çözüm: soğutucunun oturmasını ve macunu kontrol et, BIOS'ta PBO Thermal Limit'i 85 yap."))
        ghot = pc(lambda x: x['HotSpot'] >= 100 or x['GPUSic'] >= 85)
        if ghot:
            issues.append((ghot * 2, f"Ekran kartı zamanın %{ghot}'inde çok sıcaktı (hot spot ≥100°C ya da GPU ≥85°C). "
                                     "Kasanın hava akışını ve fan eğrisini kontrol et."))
        vf = pc(lambda x: x['VRAM'] >= LIM['vfull'])
        if vf:
            issues.append((vf * 2, f"Ekran kartı belleği zamanın %{vf}'inde doluydu. Doku kalitesini bir kademe düşür."))
        rl = pc(lambda x: 0 < x['RAMBos'] < 3000)
        if rl:
            issues.append((rl * 2, f"RAM zamanın %{rl}'inde doluydu. Arka plandaki programları kapat."))
        if self.stut:
            ss = [x for x in s if x['St'] > 0]
            k = len(ss)
            sh = round(100 * sum(1 for x in ss if x['CPUSic'] >= LIM['hot']) / k)
            sc = round(100 * sum(1 for x in ss if x['CoreMax'] >= 95) / k)
            sv = round(100 * sum(1 for x in ss if x['VRAM'] >= LIM['vfull']) / k)
            per_min = round(self.stut / (n / 60), 1)
            if sh >= 50:
                cause = f"Takılmaların %{sh}'i işlemci {LIM['hot']}°C'nin üstündeyken oldu, yani asıl sebep işlemcinin ısınması."
            elif sc >= 50:
                cause = (f"Takılmaların %{sc}'inde bir işlemci çekirdeği %95'in üstünde doluydu. Sebep arka planda çalışan bir program "
                         "ya da oyunun ana iş parçacığı. Takılma anında Görev Yöneticisi'ne bak.")
            elif sv >= 50:
                cause = f"Takılmaların %{sv}'i VRAM doluyken oldu. Doku kalitesini düşür."
            else:
                cause = ('Takılma anlarında sıcaklık, işlemci ve bellek normaldi. Bunlar oyunun anlık yüklemesi '
                         '(harita/eşya akışı, shader derleme) ya da sürücüden geliyor. Diskte veya donanımda sorun yok.')
            sev = 60 if per_min >= 3 else (30 if per_min >= 1 else 10)
            issues.append((sev, f'Takılma: toplam {self.stut}, dakikada {per_min}. {cause}'))
        nl = pc(lambda x: x.get('Loss', 0) >= 10 or x.get('Jit', 0) >= 20)
        if nl:
            pings = [x['Ping'] for x in s if x.get('Ping')]
            issues.append((nl * 2, f"Ağ zamanın %{nl}'inde sorunluydu (paket kaybı ya da ping sıçraması). Ortalama ping "
                                   f"{round(sum(pings) / len(pings)) if pings else '?'} ms. Wi-Fi yerine kablo kullan, arka plandaki indirmeleri durdur."))
        cb = pc(lambda x: x['Bound'] == 'CPU')
        if cb >= 40:
            issues.append((cb / 2, f"FPS'yi zamanın %{cb}'inde işlemci/oyun motoru sınırladı, ekran kartı boşta bekledi. PUBG'de sık görülür. "
                                   "Görüş Mesafesi'ni Orta ya da Düşük yap; işlemci ısınıyorsa önce onu çöz."))
        gbp = pc(lambda x: x['Bound'] == 'GPU')
        if gbp >= 40:
            issues.append((gbp / 3, f"Ekran kartı zamanın %{gbp}'inde tam yükteydi. Daha fazla FPS istiyorsan Gölgeler, Efektler ve Yeşillik ayarlarını düşür."))

        if not issues:
            o.append('SONUÇ: Belirgin bir sorun yok. FPS ve sıcaklıklar normal.')
        else:
            issues.sort(key=lambda t: t[0], reverse=True)
            o.append('ANA SORUN: ' + issues[0][1])
            if len(issues) > 1:
                o += ['', 'Diğer bulgular:'] + ['- ' + t for _, t in issues[1:]]
        if not any(x['CPUSic'] for x in s):
            o += ['', 'Not: İşlemci sıcaklığı ölçülmedi (Windows bu değeri vermez).']
        if not any(x['GPUSic'] for x in s):
            o.append('Not: Ekran kartı sıcaklığı okunamadı (sürücü bu değeri vermiyor).')
        if self.events:
            cz = collections.Counter(e['why'].split(' (')[0].split(':')[0] for e in self.events)
            o += ['', 'Takılma sebepleri (kayıttan):'] + [f'- {k}: {v} kez' for k, v in cz.most_common()]
        o += ['', f'Saniyelik veri: {SEC_CSV}']
        with open(REPORT, 'w', encoding='utf-8-sig') as f:
            f.write('\n'.join(o) + '\n')

    def open_report(self):
        self.write_report()
        os.startfile(REPORT)

    def close(self, report=True):
        try:
            self.csv.close()
            self.perf.close()
        except Exception:
            pass
        try:
            a = self.all_ft
            if len(a) > 3000:
                h = load_hist()
                h.append({'date': datetime.datetime.now().strftime('%d.%m %H:%M'), 'type': 'Oturum',
                          'fps': len(a) / (sum(a) / 1000), 'low1': 1000 / pct(a, 0.99), 'low01': 1000 / pct(a, 0.999),
                          'st': self.stut, 'cpu': max((x['CPUSic'] for x in self.secs), default=0),
                          'gpu': max((x['GPUSic'] for x in self.secs), default=0), 'gfx': gfx_snapshot()})
                save_hist(h)
        except Exception:
            pass
        try:
            self.write_report()
            self.pm.stop()
            if report and len(self.all_ft) >= 100:  # oyun hiç ölçülmediyse boş rapor açılmaz
                os.startfile(REPORT)
        except Exception:
            pass
        finally:
            self.root.destroy()

