"""Canlı sekmesi: App sınıfına karışım (mixin) olarak eklenir."""
import psutil
import tkinter as tk
from ..config import px
from ..hardware import HW, LIM
from .widgets import Bar, C_ACC, C_BAD, C_BG, C_CARD, C_LINE, C_OK, C_SUB, C_TXT, C_WARN, F_NUM, F_UI, Gauge, Spark, card, lvl_color, setl


class LiveTab:
    def build_live(self):
        L = self.live_in
        for i in range(2):
            L.grid_columnconfigure(i, weight=1, uniform='c')
        T = lambda p, txt='', size=10, col=C_TXT, bold=False, font=F_UI: tk.Label(
            p, text=txt, bg=C_CARD, fg=col, font=(font, size, 'bold' if bold else 'normal'), anchor='w', justify='left')

        # FPS
        f = card(L, 'FPS'); f.grid(row=1, column=0, sticky='nsew', padx=(12, 6), pady=6)
        top = tk.Frame(f, bg=C_CARD); top.pack(fill='x', padx=12)
        self.v_fps = T(top, '—', 40, C_TXT, True, F_NUM); self.v_fps.pack(side='left')
        sub = tk.Frame(top, bg=C_CARD); sub.pack(side='left', padx=14)
        self.v_low = T(sub, '1% düşük  —', 10, C_SUB); self.v_low.pack(anchor='w')
        self.v_low01 = T(sub, '0.1% düşük  —', 10, C_SUB); self.v_low01.pack(anchor='w')
        self.v_ftm = T(sub, 'kare süresi  —', 10, C_SUB); self.v_ftm.pack(anchor='w')
        self.sp_fps = Spark(f, 410, 70, C_ACC); self.sp_fps.c.pack(padx=12, pady=(2, 10), fill='x')

        # Durum
        f = card(L, 'Durum'); f.grid(row=1, column=1, sticky='nsew', padx=(6, 12), pady=6)
        self.v_bound = T(f, 'Darboğaz: —', 14, C_TXT, True); self.v_bound.pack(anchor='w', padx=12, pady=(6, 2))
        self.v_stut = T(f, 'Takılma: 0', 11, C_TXT); self.v_stut.pack(anchor='w', padx=12)
        self.v_gpuratio = T(f, '', 10, C_SUB); self.v_gpuratio.pack(anchor='w', padx=12)
        self.v_sess = T(f, '', 10, C_SUB); self.v_sess.pack(anchor='w', padx=12, pady=(0, 4))
        self.sp_ft = Spark(f, 410, 50, C_WARN); self.sp_ft.c.pack(padx=12, pady=(0, 2), fill='x')
        T(f, 'en uzun kare süresi (ms) — sıçramalar takılmadır', 8, C_SUB).pack(anchor='w', padx=12, pady=(0, 8))

        # CPU
        f = card(L, 'İşlemci'); f.grid(row=2, column=0, sticky='nsew', padx=(12, 6), pady=6)
        self.v_cpuname = T(f, '', 9, C_SUB); self.v_cpuname.pack(anchor='w', padx=12)
        row = tk.Frame(f, bg=C_CARD); row.pack(fill='x', padx=8)
        self.g_cpu = Gauge(row, 130, 'SICAKLIK', '°C', 100, 85, 92); self.g_cpu.c.pack(side='left')
        self.g_cpul = Gauge(row, 100, 'YÜK', '%', 100, 85, 97); self.g_cpul.c.pack(side='left', padx=4)
        info = tk.Frame(row, bg=C_CARD); info.pack(side='left', padx=6, fill='y')
        self.v_mhz = T(info, '— MHz', 16, C_TXT, True, F_NUM); self.v_mhz.pack(anchor='w', pady=(14, 0))
        self.v_cmax = T(info, 'en dolu çekirdek —', 9, C_SUB); self.v_cmax.pack(anchor='w')
        self.v_ccnt = T(info, '', 9, C_SUB); self.v_ccnt.pack(anchor='w')
        self.core_box = tk.Frame(f, bg=C_CARD); self.core_box.pack(fill='x', padx=12, pady=(2, 10))
        # Windows işlemci sıcaklığını hiçbir programa vermez (sadece sürücü kuran araçlar okuyabilir)
        self.v_ct = T(f, 'İşlemci sıcaklığını Windows vermez; diğer tüm değerler Windows\'tan canlı okunuyor.', 9, C_SUB)
        self.core_w = []

        # GPU
        f = card(L, 'Ekran kartı'); f.grid(row=2, column=1, sticky='nsew', padx=(6, 12), pady=6)
        self.v_gpuname = T(f, '', 9, C_SUB); self.v_gpuname.pack(anchor='w', padx=12)
        row = tk.Frame(f, bg=C_CARD); row.pack(fill='x', padx=8)
        self.g_gpu = Gauge(row, 130, 'SICAKLIK', '°C', 100, 80, 87); self.g_gpu.c.pack(side='left')
        self.g_hs = Gauge(row, 100, 'HOT SPOT', '°C', 115, 95, 105); self.g_hs.c.pack(side='left', padx=4)
        self.g_gl = Gauge(row, 100, 'YÜK', '%', 100, 101, 101); self.g_gl.c.pack(side='left')
        self.v_gpw = T(f, '', 10, C_TXT); self.v_gpw.pack(anchor='w', padx=12)
        self.v_vram = T(f, 'VRAM —', 9, C_SUB); self.v_vram.pack(anchor='w', padx=12)
        self.b_vram = Bar(f, 400); self.b_vram.c.pack(anchor='w', padx=12, pady=(2, 10))

        # RAM
        f = card(L, 'Bellek'); f.grid(row=3, column=0, sticky='nsew', padx=(12, 6), pady=6)
        self.v_ram = T(f, '—', 16, C_TXT, True, F_NUM); self.v_ram.pack(anchor='w', padx=12)
        self.b_ram = Bar(f, 400); self.b_ram.c.pack(anchor='w', padx=12, pady=(2, 4))
        self.v_ram2 = T(f, '', 9, C_SUB); self.v_ram2.pack(anchor='w', padx=12, pady=(0, 2))
        self.v_disk = T(f, 'Disk  —', 10, C_TXT); self.v_disk.pack(anchor='w', padx=12, pady=(0, 10))

        # Ağ
        f = card(L, 'Ağ (1.1.1.1)'); f.grid(row=3, column=1, sticky='nsew', padx=(6, 12), pady=6)
        row = tk.Frame(f, bg=C_CARD); row.pack(fill='x', padx=12)
        self.v_ping = T(row, '— ms', 22, C_TXT, True, F_NUM); self.v_ping.pack(side='left')
        self.v_net = T(row, '', 9, C_SUB); self.v_net.pack(side='left', padx=12)
        self.sp_ping = Spark(f, 410, 40, C_OK, n=60); self.sp_ping.c.pack(padx=12, pady=(2, 10), fill='x')

        # Sorun bandı
        self.ban = tk.Frame(L, bg=C_CARD, highlightthickness=1, highlightbackground=C_LINE)
        self.ban.grid(row=0, column=0, columnspan=2, sticky='nsew', padx=12, pady=(0, 4))  # uyarılar en üstte
        self.ban_strip = tk.Frame(self.ban, bg=C_OK, width=6); self.ban_strip.pack(side='left', fill='y')
        self.ban_txt = tk.Label(self.ban, text='Ölçüm başlıyor...', bg=C_CARD, fg=C_TXT, font=(F_UI, 11, 'bold'),
                                anchor='w', justify='left', wraplength=px(820))
        self.ban_txt.pack(side='left', fill='both', expand=True, padx=12, pady=10)

        bot = tk.Frame(L, bg=C_BG); bot.grid(row=4, column=0, columnspan=2, sticky='ew', padx=12, pady=(0, 8))
        self.l_state = tk.Label(bot, text='', bg=C_BG, fg=C_SUB, font=(F_UI, 8), anchor='w')
        self.l_state.pack(side='left')
        tk.Button(bot, text='Raporu aç', command=self.open_report, bg=C_CARD, fg=C_TXT, relief='flat', bd=0,
                  font=(F_UI, 9, 'bold'), padx=12, pady=3, cursor='hand2').pack(side='right')

    def render(self, v):
        n = v['net']
        # FPS
        if v['ft']:
            setl(self.v_fps, text=f"{v['fps']:.0f}", fg=C_TXT)
            setl(self.v_low, text=f"1% düşük   {v['low1']:.0f}")
            setl(self.v_low01, text=f"0.1% düşük   {v['low01']:.0f}")
            setl(self.v_ftm, text=f"kare süresi   {v['ftavg']:.1f} ms")
            self.sp_fps.push(v['fps'])
            self.sp_ft.push(v['ftmax'])
        else:
            setl(self.v_fps, text='—', fg=C_SUB)
            setl(self.v_low, text='oyuna geç' if v['game'] else 'PUBG kapalı')
            setl(self.v_low01, text=''); setl(self.v_ftm, text='')
        bmap = {'GPU': ('Ekran kartı', C_ACC), 'CPU': ('İşlemci / oyun motoru', C_WARN), 'Limit': ('Yok, FPS limitinde', C_OK),
                'Karışık': ('Karışık', C_TXT)}
        bt, bc = bmap.get(v['bound'], ('—', C_SUB))
        setl(self.v_bound, text=f'Darboğaz: {bt}', fg=bc)
        setl(self.v_stut, text=f"Takılma: son 10 sn {v['st10']}   ·   toplam {self.stut}",
                           fg=C_BAD if v['st10'] >= 3 else (C_WARN if v['st10'] else C_TXT))
        setl(self.v_gpuratio, text=f"Ekran kartının meşgul olduğu süre: %{v['ratio'] * 100:.0f}" if v['ratio'] is not None else '')
        # CPU
        c = HW.get('cpu') or {}
        if c and not self.v_cpuname.cget('text'):
            setl(self.v_cpuname, text=c.get('name', ''))
        self.g_cpu.warn, self.g_cpu.bad = LIM['hot'] - 7, LIM['hot']
        no_ct = not v['cpu_t'] and self.tick_n > 8  # birkaç saniye sonra hâlâ yoksa sıcaklık kaynağı yok
        self.g_cpu.set(v['cpu_t'] or None, '' if v['cpu_t'] else ('sensör yok' if no_ct else 'sensör başlıyor'))
        if no_ct != (self.v_ct.winfo_manager() == 'pack'):
            self.v_ct.pack(anchor='w', padx=12, pady=(0, 8)) if no_ct else self.v_ct.pack_forget()
        self.g_cpul.set(v['cpu_tot'] or 0.1)
        setl(self.v_mhz, text=f"{v['cpu_mhz']} MHz" if v['cpu_mhz'] else '— MHz')
        setl(self.v_cmax, text=f"en dolu çekirdek  %{v['core_max']}")
        per, temps = v['per'], v['cores']
        nphys = len(temps) or (c.get('cores') or 0) or len(per)
        setl(self.v_ccnt, text=f"{nphys} çekirdek · {len(per)} iş parçacığı")
        self.draw_cores(per, temps)
        # GPU
        g = HW.get('gpus') or []
        if g and not self.v_gpuname.cget('text'):
            gg = max(g, key=lambda x: x['vram'])
            setl(self.v_gpuname, text=f"{gg['name']}   ·   {gg['vram'] / 1024:.0f} GB   ·   sürücü {gg['driver']}")
        self.g_gpu.set(v['g_t'] or None, '' if v['gz'] else 'sensör yok')
        self.g_hs.set(v['hs'] or None)
        self.g_gl.set(v['g_load'] or 0.1)
        d = v.get('gdet') or {}
        parts = []
        if d.get('Clk'):
            parts.append(f"çekirdek {d['Clk']} MHz")
        if d.get('MClk'):
            parts.append(f"bellek {d['MClk']} MHz")
        if v['pwr']:
            parts.append(f"{v['pwr']} W")
        line2 = []
        if d.get('Fan') or d.get('RPM'):
            line2.append(f"fan %{d.get('Fan', 0)}" + (f" ({d['RPM']} RPM)" if d.get('RPM') else ''))
        if d.get('MemT'):
            line2.append(f"VRAM sıcaklığı {d['MemT']}°C")
        setl(self.v_gpw, text='  ·  '.join(parts) + ('\n' + '  ·  '.join(line2) if line2 else ''),
                          fg=C_BAD if d.get('MemT', 0) >= 95 else C_TXT)
        vt = max([x['vram'] for x in g] or [0])
        setl(self.v_vram, text=f"VRAM  {v['vram'] / 1024:.1f} / {vt / 1024:.0f} GB" if vt else f"VRAM  {v['vram'] / 1024:.1f} GB")
        self.b_vram.set(v['vram'] / vt if vt else 0, lvl_color(v['vram'] / vt * 100 if vt else 0, 85, 94))
        # RAM
        vm = psutil.virtual_memory()
        setl(self.v_ram, text=f"%{vm.percent:.0f}  ·  {vm.used / 1024 ** 3:.1f} / {vm.total / 1024 ** 3:.0f} GB")
        self.b_ram.set(vm.percent / 100, lvl_color(vm.percent, 80, 92))
        setl(self.v_ram2, text=f"boş {vm.available / 1024 ** 3:.1f} GB")
        setl(self.v_disk, text=f"Disk   okuma {v['dr']:.0f} MB/s   ·   yazma {v['dw']:.0f} MB/s",
                           fg=C_WARN if v['dr'] >= 150 else C_TXT)
        ping0 = f"{n['ping']} ms" if n.get('ping') is not None else '— ms'
        fcol = C_BAD if v['st10'] >= 3 else (C_WARN if v['ft'] and v['fps'] < LIM['cap'] * 0.6 else C_OK)
        setl(self.hud_fps, text=(f"{v['fps']:.0f} FPS" if v['ft'] else '— FPS'), fg=fcol if v['ft'] else C_SUB)
        setl(self.hud_rest, text=(f"1% {v['low1']:.0f}   ·   " if v['ft'] else ('PUBG kapalı   ·   ' if not v['game'] else 'oyuna geç   ·   ')) +
                             f"CPU {v['cpu_t'] or '—'}°C  %{v['cpu_tot']}   ·   GPU {v['g_t'] or '—'}°C  %{v['g_load']}   ·   "
                             f"VRAM {v['vram'] / 1024:.1f} GB   ·   ping {ping0}   ·   takılma {v['st10']}/10sn",
                             fg=C_BAD if v['cpu_t'] >= LIM['hot'] or v['hs'] >= 100 else C_SUB)
        self.render_mini(v)
        # Ağ
        if n['n']:
            pc = C_BAD if n['loss'] >= 10 or n['jit'] >= 20 else (C_WARN if n['loss'] or n['jit'] >= 8 else C_OK)
            setl(self.v_ping, text=f"{n['ping']} ms" if n['ping'] is not None else 'yanıt yok', fg=pc)
            setl(self.v_net, text=f"ort {n['avg']} · en fazla {n['max']} ms\ndalgalanma {n['jit']} ms · kayıp %{n['loss']}\n"
                                   f"↓ {n['down']:.1f}   ↑ {n['up']:.1f} Mbit/s")
            self.sp_ping.push(n['ping'])

    def render_mini(self, v):
        if not self.mini:
            return
        n = v['net']
        ping = f"{n['ping']} ms" if n.get('ping') is not None else '— ms'
        setl(self.mini_l, text=(f"{v['fps']:.0f} FPS" if v['ft'] else '— FPS') +
             f"   1% {v['low1']:.0f}   ·   CPU {v['cpu_t'] or '—'}°   ·   GPU {v['g_t'] or '—'}°   ·   {ping}",
             fg=C_BAD if v['st10'] >= 3 or v['cpu_t'] >= LIM['hot'] else C_TXT)

    def draw_cores(self, per, temps):
        nphys = len(temps) if temps else len(per)
        if not nphys or not self.core_box.winfo_viewable():
            return
        tpc = max(1, len(per) // nphys) if temps else 1
        # Çok çekirdekli işlemcide (ör. 24 iş parçacığı) en fazla 2 satır: kutular daralır, kart uzamaz
        cols = nphys if nphys <= 8 else (8 if nphys <= 16 else -(-nphys // 2))
        avail = max(px(400), self.core_box.winfo_width())
        W, H = min(px(48), avail // cols - 4), px(46)
        small = W < px(44)
        if len(self.core_w) != nphys:
            for w in self.core_box.winfo_children():
                w.destroy()
            self.core_w = []
            for i in range(nphys):
                cv = tk.Canvas(self.core_box, width=W, height=H, bg='#1f232c', highlightthickness=0)
                cv.grid(row=i // cols, column=i % cols, padx=2, pady=2)
                bar = cv.create_rectangle(0, H, W, H, fill='#24425a', outline='')
                cv.create_text(W / 2, px(9), text=f'Ç{i}', fill=C_SUB, font=(F_UI, 6 if small else 7, 'bold'))
                tt = cv.create_text(W / 2, px(24), text='', fill=C_OK, font=(F_NUM, 10 if small else 12, 'bold'))
                lt = cv.create_text(W / 2, px(38), text='', fill=C_TXT, font=(F_UI, 6 if small else 7))
                self.core_w.append((cv, bar, tt, lt, [None]))
        for i, (cv, bar, tt, lt, last) in enumerate(self.core_w):
            sl = per[i * tpc:(i + 1) * tpc]
            load = round(sum(sl) / len(sl)) if sl else 0
            t = temps[i] if i < len(temps) else None
            col = lvl_color(t, LIM['hot'] - 7, LIM['hot']) if t is not None else C_OK
            if last[0] == (load, t, col):
                continue
            last[0] = (load, t, col)
            cv.coords(bar, 0, H - H * min(1, load / 100), W, H)
            cv.itemconfig(tt, text=f'{t}°' if t is not None else '', fill=col)
            cv.itemconfig(lt, text=f'%{load}')
