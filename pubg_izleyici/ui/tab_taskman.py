"""Görev Yöneticisi sekmesi: App sınıfına karışım (mixin) olarak eklenir."""
import collections
import psutil
import re
import socket
import tkinter as tk
from ..config import px
from ..hardware import HW
from .taskman import TmCounters, TmGraph, fmt_bits, fmt_bytes, fmt_rate
from .widgets import C_BG, C_CARD, C_SUB, C_TXT, F_UI, hover, setl


class TaskManTab:
    TM_COL = {'cpu': ('#38bdf8', '#13304a'), 'mem': ('#b57cff', '#2c1f45'), 'disk': ('#5ad17a', '#16331f'),
              'net': ('#e8a33d', '#3a2a12'), 'gpu': ('#38bdf8', '#13304a')}

    def build_tm_tab(self):
        A = self.f_tm
        self.tm, self.tm_running, self.tm_sel, self.tm_items, self.tm_hist, self.tm_last = None, False, 'cpu', {}, {}, None
        self.tm_left = tk.Frame(A, bg=C_BG, width=px(250))
        self.tm_left.pack(side='left', fill='y', padx=(12, 6), pady=10)
        self.tm_left.pack_propagate(False)
        self.tm_right = tk.Frame(A, bg=C_BG)
        self.tm_right.pack(side='left', fill='both', expand=True, padx=(6, 12), pady=10)
        tk.Label(self.tm_right, text='Yükleniyor…', bg=C_BG, fg=C_SUB, font=(F_UI, 10)).pack()

    def tm_start(self):
        if not self.tm_running:
            self.tm_running = True
            self.tm_tick()

    def tm_hist_push(self, key, v):
        d = self.tm_hist.setdefault(key, collections.deque([0.0] * 60, maxlen=60))
        d.append(max(0.0, float(v or 0)))

    def tm_tick(self):
        if not self.f_tm.winfo_ismapped():  # sekme kapalıyken hiç ölçüm yapılmaz
            self.tm_running = False
            return
        try:
            if self.tm is None:
                self.tm = TmCounters(self.kmt.luid)
                self.root.after(1000, self.tm_tick)
                return
            s = self.tm_last = self.tm.sample()
            vm = psutil.virtual_memory()
            s['memtotal'], s['memused'] = vm.total, vm.total - s['avail'] if s['avail'] else vm.used
            s['kmt'] = self.kmt.read() or {}
            self.tm_hist_push('cpu', s['cpu'])
            self.tm_hist_push('mem', s['memused'] / (1 << 30))
            for i, v in enumerate(s['percpu']):
                self.tm_hist_push(f'cpu{i}', v)
            for n, d in s['disks'].items():
                self.tm_hist_push('disk:' + n, d['active'])
            for n, d in s['net'].items():
                self.tm_hist_push('net:' + n, d.get('tx', 0) + d.get('rx', 0))
                self.tm_hist_push('nettx:' + n, d.get('tx', 0))
                self.tm_hist_push('netrx:' + n, d.get('rx', 0))
            self.tm_hist_push('gpu', s['gpu'])
            for t, v in s['gpu_eng'].items():
                self.tm_hist_push('eng:' + t, v)
            self.tm_hist_push('ded', s['ded'] / (1 << 30))
            self.tm_hist_push('shr', s['shr'] / (1 << 30))
            self.tm_update_list(s)
            self.tm_update_detail(s)
        except Exception as e:
            setl(self.l_state, text=f'Görev Yöneticisi görünümü: {e}')
        self.root.after(1000, self.tm_tick)

    # sol liste
    def tm_keys(self, s):
        keys = ['cpu', 'mem']
        keys += ['disk:' + n for n in sorted(s['disks'], key=lambda x: int(x.split()[0]) if x.split()[0].isdigit() else 99)]
        for n in s['net']:
            if re.search(r' _\d+$', n) or re.search(r'loopback|isatap|teredo|6to4|kernel debug', n, re.I):
                continue
            if sum(self.tm_hist.get('net:' + n, [0])) > 0:  # bağlı (trafiği olan) bağdaştırıcılar, Görev Yöneticisi gibi
                keys.append('net:' + n)
        keys.append('gpu')
        return keys

    def tm_label(self, key):
        if key == 'cpu':
            return 'CPU'
        if key == 'mem':
            return 'Bellek'
        if key == 'gpu':
            return 'GPU 0'
        if key.startswith('disk:'):
            n = key[5:].split()
            return f"Disk {n[0]} ({' '.join(n[1:])})" if len(n) > 1 else f'Disk {n[0]}'
        n = key[4:].lower()
        return 'Ethernet' if 'ethernet' in n or 'gbe' in n else ('Wi-Fi' if 'wi-fi' in n or 'wireless' in n or 'wlan' in n else key[4:][:18])

    def tm_update_list(self, s):
        keys = self.tm_keys(s)
        if list(self.tm_items) != keys:
            for w in self.tm_left.winfo_children():
                w.destroy()
            self.tm_items = {}
            for k in keys:
                kind = k.split(':')[0]
                col, fill = self.TM_COL[kind]
                f = tk.Frame(self.tm_left, bg=C_BG, cursor='hand2')
                f.pack(fill='x', pady=2)
                g = TmGraph(f, 68, 46, col, fill, 100.0 if kind in ('cpu', 'gpu', 'disk') else None, grid=False)
                g.c.pack(side='left', padx=(8, 8), pady=6)
                tx = tk.Frame(f, bg=C_BG); tx.pack(side='left', fill='x', expand=True)
                nl = tk.Label(tx, text=self.tm_label(k), bg=C_BG, fg=C_TXT, font=(F_UI, 11, 'bold'), anchor='w')
                nl.pack(fill='x')
                vl = tk.Label(tx, text='', bg=C_BG, fg=C_SUB, font=(F_UI, 9), anchor='w', justify='left')
                vl.pack(fill='x')
                for w in (f, g.c, tx, nl, vl):
                    w.bind('<Button-1>', lambda e, k=k: self.tm_select(k))
                self.tm_items[k] = (f, g, nl, vl, tx)
            if self.tm_sel not in self.tm_items:
                self.tm_sel = 'cpu'
            self.tm_select(self.tm_sel, force=True)
        for k, (f, g, nl, vl, tx) in self.tm_items.items():
            on = k == self.tm_sel
            for w in (f, tx, nl, vl):
                setl(w, bg=C_CARD if on else C_BG)
            hist = self.tm_hist.get('mem' if k == 'mem' else k)
            if hist:
                if k == 'mem':
                    g.vmax, g.auto = s['memtotal'] / (1 << 30), False
                g.d = collections.deque(hist, maxlen=60)
                g.draw()
            if k == 'cpu':
                txt = f"%{s['cpu']:.0f}  {HW.get('cpu', {}).get('mhz', 0) * s['perf'] / 100000:.2f} GHz"
            elif k == 'mem':
                txt = f"{s['memused'] / (1 << 30):.1f}/{s['memtotal'] / (1 << 30):.1f} GB (%{100 * s['memused'] / s['memtotal']:.0f})"
            elif k.startswith('disk:'):
                d = s['disks'].get(k[5:], {})
                info = self.tm_disk_info(k[5:])
                txt = f"{(info or {}).get('type', '')} ({(info or {}).get('bus', '')})\n%{d.get('active', 0):.0f}"
            elif k.startswith('net:'):
                d = s['net'].get(k[4:], {})
                txt = f"G: {fmt_bits(d.get('tx', 0))}  A: {fmt_bits(d.get('rx', 0))}"
            else:
                t = s['kmt'].get('T')
                txt = f"{(self.ngpu.main or '')[:26]}\n%{s['gpu']:.0f}" + (f"  ({t} °C)" if t else '')
            setl(vl, text=txt)

    def tm_disk_info(self, inst):
        num_ = inst.split()[0]
        return next((d for d in HW.get('disks') or [] if str(d.get('id')) == num_), None)

    # sağ ayrıntı
    def tm_select(self, key, force=False):
        if key == self.tm_sel and not force:
            return
        self.tm_sel = key
        R = self.tm_right
        for w in R.winfo_children():
            w.destroy()
        kind = key.split(':')[0]
        col, fill = self.TM_COL[kind]
        self.tm_dw, self.tm_graphs = {}, {}
        head = tk.Frame(R, bg=C_BG); head.pack(fill='x')
        title = {'cpu': 'CPU', 'mem': 'Bellek', 'gpu': 'GPU'}.get(kind) or self.tm_label(key)
        tk.Label(head, text=title, bg=C_BG, fg=C_TXT, font=(F_UI, 22, 'bold')).pack(side='left')
        sub = {'cpu': (HW.get('cpu') or {}).get('name', ''), 'mem': f"{HW.get('ram_gb', 0)} GB",
               'gpu': self.ngpu.main or ''}.get(kind, '')
        if kind == 'disk':
            sub = (self.tm_disk_info(key[5:]) or {}).get('name', '')
        elif kind == 'net':
            sub = key[4:]
        tk.Label(head, text=sub, bg=C_BG, fg=C_TXT, font=(F_UI, 12)).pack(side='right', pady=(10, 0))

        def caption(parent, left, right):
            r = tk.Frame(parent, bg=C_BG); r.pack(fill='x', pady=(6, 1))
            tk.Label(r, text=left, bg=C_BG, fg=C_SUB, font=(F_UI, 9)).pack(side='left')
            lab = tk.Label(r, text=right, bg=C_BG, fg=C_SUB, font=(F_UI, 9))
            lab.pack(side='right')
            return lab

        def graph(parent, key_, h, vmax, color=col, fl=fill):
            g = TmGraph(parent, 600, h, color, fl, vmax)
            g.c.pack(fill='both', expand=True)
            if key_ in self.tm_hist:
                g.d = collections.deque(self.tm_hist[key_], maxlen=60)
            self.tm_graphs[key_] = g
            return g
        if kind == 'cpu':
            self.tm_cpu_box = tk.Frame(R, bg=C_BG); self.tm_cpu_box.pack(fill='both', expand=True)
            caption(self.tm_cpu_box, '% Kullanım', '%100')
            graph(self.tm_cpu_box, 'cpu', 260, 100.0)
            self.tm_logical = False
            b = hover(tk.Button(R, text='▦  Mantıksal işlemciler', command=self.tm_toggle_logical, bg=C_CARD, fg=C_TXT, relief='flat',
                                bd=0, font=(F_UI, 9, 'bold'), padx=10, pady=3, cursor='hand2'))
            b.pack(anchor='e', pady=(4, 0))
        elif kind == 'mem':
            caption(R, 'Bellek kullanımı', f"{HW.get('ram_gb', 0)} GB")
            graph(R, 'mem', 220, psutil.virtual_memory().total / (1 << 30))
            tk.Label(R, text='Bellek bileşimi', bg=C_BG, fg=C_SUB, font=(F_UI, 9), anchor='w').pack(fill='x', pady=(8, 1))
            self.tm_comp = tk.Canvas(R, height=px(34), bg='#0f141d', highlightthickness=1, highlightbackground=col)
            self.tm_comp.pack(fill='x')
        elif kind == 'disk':
            caption(R, 'Etkin süre', '%100')
            graph(R, key, 200, 100.0)
            self.tm_disk_cap = caption(R, 'Disk aktarım hızı', '')
            graph(R, 'diskx:' + key[5:], 110, None)
        elif kind == 'net':
            self.tm_net_cap = caption(R, 'Aktarım hızı', '')
            graph(R, 'net:' + key[4:], 260, None)
        else:
            grid = tk.Frame(R, bg=C_BG); grid.pack(fill='both', expand=True)
            for i, (t, lab) in enumerate((('3d', '3D'), ('copy', 'Copy'), ('videoencode', 'Video Encode'), ('videodecode', 'Video Decode'))):
                cell = tk.Frame(grid, bg=C_BG)
                cell.grid(row=i // 2, column=i % 2, sticky='nsew', padx=(0 if i % 2 == 0 else 6, 0), pady=(0, 4))
                caption(cell, lab, '%100')
                g = TmGraph(cell, 300, 110, col, fill, 100.0)
                g.c.pack(fill='both', expand=True)
                g.d = collections.deque(self.tm_hist.get('eng:' + t, [0.0] * 60), maxlen=60)
                self.tm_graphs['eng:' + t] = g
            grid.grid_columnconfigure(0, weight=1); grid.grid_columnconfigure(1, weight=1)
            self.tm_ded_cap = caption(R, 'Ayrılmış GPU belleği kullanımı', '')
            graph(R, 'ded', 60, max([x['vram'] for x in HW.get('gpus') or []] or [1]) / 1024)
            self.tm_shr_cap = caption(R, 'Paylaşılan GPU belleği kullanımı', '')
            graph(R, 'shr', 60, psutil.virtual_memory().total / 2 / (1 << 30))
        tk.Frame(R, bg=C_BG, height=px(6)).pack()
        stats = tk.Frame(R, bg=C_BG); stats.pack(fill='x', pady=(6, 0))
        dyn = tk.Frame(stats, bg=C_BG); dyn.pack(side='left', anchor='n', fill='x', expand=True)
        sta = tk.Frame(stats, bg=C_BG); sta.pack(side='left', anchor='n', padx=(20, 0))
        names = {'cpu': ['Kullanım', 'Hız', 'İşlemler', 'İş parçacıkları', 'Tanıtıcılar', 'Çalışma süresi'],
                 'mem': ['Kullanımda', 'Kullanılabilir', 'Kaydedilen', 'Önbelleğe alınan', 'Disk belleğine alınan havuz',
                         'Disk belleğine alınmayan havuz'],
                 'disk': ['Etkin süre', 'Ortalama yanıt süresi', 'Okuma hızı', 'Yazma hızı'],
                 'net': ['Gönder', 'Al'],
                 'gpu': ['Kullanım', 'Ayrılmış GPU belleği', 'Paylaşılan GPU belleği', 'GPU sıcaklığı', 'Çekirdek saati',
                         'Bellek saati']}[kind]
        for i, n in enumerate(names):
            cell = tk.Frame(dyn, bg=C_BG)
            cell.grid(row=i // 3, column=i % 3, sticky='w', padx=(0, 26), pady=(0, 8))
            tk.Label(cell, text=n, bg=C_BG, fg=C_SUB, font=(F_UI, 9), anchor='w').pack(anchor='w')
            v = tk.Label(cell, text='—', bg=C_BG, fg=C_TXT, font=(F_UI, 15), anchor='w')
            v.pack(anchor='w')
            self.tm_dw[n] = v
        for i, (a, b) in enumerate(self.tm_static(key)):
            tk.Label(sta, text=a + ':', bg=C_BG, fg=C_SUB, font=(F_UI, 9), anchor='w').grid(row=i, column=0, sticky='w', pady=1)
            tk.Label(sta, text=b, bg=C_BG, fg=C_TXT, font=(F_UI, 9), anchor='w').grid(row=i, column=1, sticky='w', padx=(14, 0), pady=1)
        if self.tm_last:
            self.tm_update_detail(self.tm_last)

    def tm_toggle_logical(self):
        self.tm_logical = not self.tm_logical
        box = self.tm_cpu_box
        for w in box.winfo_children():
            w.destroy()
        for k in [k for k in self.tm_graphs if k.startswith('cpu')]:
            del self.tm_graphs[k]
        col, fill = self.TM_COL['cpu']
        if not self.tm_logical:
            r = tk.Frame(box, bg=C_BG); r.pack(fill='x', pady=(6, 1))
            tk.Label(r, text='% Kullanım', bg=C_BG, fg=C_SUB, font=(F_UI, 9)).pack(side='left')
            tk.Label(r, text='%100', bg=C_BG, fg=C_SUB, font=(F_UI, 9)).pack(side='right')
            g = TmGraph(box, 600, 260, col, fill, 100.0); g.c.pack(fill='both', expand=True)
            g.d = collections.deque(self.tm_hist.get('cpu', [0.0] * 60), maxlen=60)
            self.tm_graphs['cpu'] = g
            return
        n = len((self.tm_last or {}).get('percpu') or []) or (psutil.cpu_count() or 1)
        cols = 4 if n <= 16 else (6 if n <= 36 else 8)
        grid = tk.Frame(box, bg=C_BG); grid.pack(fill='both', expand=True, pady=(6, 0))
        for i in range(n):
            g = TmGraph(grid, 140, 70, col, fill, 100.0, grid=False)
            g.c.grid(row=i // cols, column=i % cols, sticky='nsew', padx=2, pady=2)
            g.d = collections.deque(self.tm_hist.get(f'cpu{i}', [0.0] * 60), maxlen=60)
            self.tm_graphs[f'cpu{i}'] = g
        for c_ in range(cols):
            grid.grid_columnconfigure(c_, weight=1)

    def tm_static(self, key):
        kind = key.split(':')[0]
        c = HW.get('cpu') or {}
        if kind == 'cpu':
            return [('Taban hız', f"{c.get('mhz', 0) / 1000:.2f} GHz"), ('Yuvalar', str(c.get('sockets') or 1)),
                    ('Çekirdekler', str(c.get('cores', '?'))), ('Mantıksal işlemciler', str(c.get('threads', '?'))),
                    ('Sanallaştırma', 'Etkin' if c.get('virt') else 'Devre dışı'),
                    ('L2 önbelleği', fmt_bytes((c.get('l2') or 0) * 1024, 0)), ('L3 önbelleği', fmt_bytes((c.get('l3') or 0) * 1024, 0))]
        if kind == 'mem':
            rams = HW.get('ram') or [{}]
            inst = sum(r.get('gb') or 0 for r in rams)
            res = inst * (1 << 30) - psutil.virtual_memory().total
            return [('Hız', f"{rams[0].get('conf') or rams[0].get('speed') or '?'} MT/s"),
                    ('Kullanılan yuvalar', f"{len(rams)}/{HW.get('ramslots') or '?'}"),
                    ('Form faktörü', {8: 'DIMM', 12: 'SODIMM'}.get(rams[0].get('ff'), 'DIMM')),
                    ('Donanıma ayrılmış', fmt_bytes(max(0, res), 0))]
        if kind == 'disk':
            d = self.tm_disk_info(key[5:]) or {}
            parts = key[5:].split()[1:]
            return [('Kapasite', f"{d.get('gb', 0)} GB"), ('Tür', f"{d.get('type', '')} ({d.get('bus', '')})"),
                    ('Sürücüler', ' '.join(parts) or '—'), ('Durum', {'Healthy': 'Sağlıklı'}.get(d.get('health'), d.get('health', '')))]
        if kind == 'net':
            n = key[4:].lower()
            want = 'ethernet' if 'ethernet' in n or 'gbe' in n else 'wi-fi'
            ip4 = ''
            for name, addrs in psutil.net_if_addrs().items():
                if want in name.lower():
                    ip4 = next((a.address for a in addrs if a.family == socket.AF_INET and not a.address.startswith('169.254')), '')
                    if ip4:
                        break
            return [('Bağdaştırıcı', key[4:][:40]), ('IPv4 adresi', ip4 or '—')]
        g = max(HW.get('gpus') or [{}], key=lambda x: x.get('vram', 0))
        return [('Sürücü sürümü', g.get('driver', '')), ('Sürücü tarihi', (g.get('date') or '')[:10]), ('DirectX sürümü', '12'),
                ('Ayrılmış GPU belleği', f"{(g.get('vram') or 0) / 1024:.1f} GB"),
                ('Paylaşılan GPU belleği', f"{psutil.virtual_memory().total / 2 / (1 << 30):.1f} GB")]

    def tm_update_detail(self, s):
        key, kind, W = self.tm_sel, self.tm_sel.split(':')[0], getattr(self, 'tm_dw', {})
        for k, g in getattr(self, 'tm_graphs', {}).items():
            src = k
            if k.startswith('diskx:'):  # disk aktarım: okuma + yazma
                d = s['disks'].get(k[6:], {})
                self.tm_hist_push(k, d.get('rd', 0) + d.get('wr', 0))
            if src in self.tm_hist:
                g.d = collections.deque(self.tm_hist[src], maxlen=60)
                top = g.draw()
                if k.startswith('diskx:') and hasattr(self, 'tm_disk_cap'):
                    setl(self.tm_disk_cap, text=fmt_rate(top))
                elif k.startswith('net:') and hasattr(self, 'tm_net_cap'):
                    setl(self.tm_net_cap, text=fmt_bits(top))
        set_ = lambda n, v: n in W and setl(W[n], text=v)
        if kind == 'cpu':
            up = int(s['up'])
            set_('Kullanım', f"%{s['cpu']:.0f}")
            set_('Hız', f"{(HW.get('cpu') or {}).get('mhz', 0) * s['perf'] / 100000:.2f} GHz")
            set_('İşlemler', f"{s['procs']:.0f}"); set_('İş parçacıkları', f"{s['threads']:.0f}")
            set_('Tanıtıcılar', f"{s['handles']:.0f}")
            set_('Çalışma süresi', f"{up // 86400}:{up % 86400 // 3600:02d}:{up % 3600 // 60:02d}:{up % 60:02d}")
        elif kind == 'mem':
            cache = s['sb1'] + s['sb2'] + s['sb3'] + s['modified']
            set_('Kullanımda', fmt_bytes(s['memused'])); set_('Kullanılabilir', fmt_bytes(s['avail']))
            set_('Kaydedilen', f"{s['commit'] / (1 << 30):.1f}/{s['climit'] / (1 << 30):.1f} GB")
            set_('Önbelleğe alınan', fmt_bytes(cache)); set_('Disk belleğine alınan havuz', fmt_bytes(s['paged']))
            set_('Disk belleğine alınmayan havuz', fmt_bytes(s['nonpaged']))
            c = getattr(self, 'tm_comp', None)
            if c is not None and c.winfo_exists():
                c.delete('all')
                w, h, tot = max(10, c.winfo_width()), max(10, c.winfo_height()), s['memtotal']
                used_ = s['memused'] - s['modified']
                x = 0
                for v, colr in ((used_, '#7d4fd1'), (s['modified'], '#a8323e'), (s['sb1'] + s['sb2'] + s['sb3'], '#4a3a6e'),
                                (tot - s['memused'] - (s['sb1'] + s['sb2'] + s['sb3']), '#0f141d')):
                    ww = w * max(0, v) / tot
                    c.create_rectangle(x, 0, x + ww, h, fill=colr, outline='#b57cff')
                    x += ww
        elif kind == 'disk':
            d = s['disks'].get(key[5:], {})
            set_('Etkin süre', f"%{d.get('active', 0):.0f}"); set_('Ortalama yanıt süresi', f"{d.get('resp', 0):.1f} ms")
            set_('Okuma hızı', fmt_rate(d.get('rd', 0))); set_('Yazma hızı', fmt_rate(d.get('wr', 0)))
        elif kind == 'net':
            d = s['net'].get(key[4:], {})
            set_('Gönder', fmt_bits(d.get('tx', 0))); set_('Al', fmt_bits(d.get('rx', 0)))
        else:
            k_ = s['kmt']
            tot = max([x['vram'] for x in HW.get('gpus') or []] or [0]) / 1024
            set_('Kullanım', f"%{s['gpu']:.0f}")
            set_('Ayrılmış GPU belleği', f"{s['ded'] / (1 << 30):.1f}/{tot:.1f} GB")
            set_('Paylaşılan GPU belleği', f"{s['shr'] / (1 << 30):.1f}/{psutil.virtual_memory().total / 2 / (1 << 30):.1f} GB")
            set_('GPU sıcaklığı', f"{k_.get('T')} °C" if k_.get('T') else '—')
            set_('Çekirdek saati', f"{k_.get('Clk')} MHz" if k_.get('Clk') else '—')
            set_('Bellek saati', f"{k_.get('MClk')} MHz" if k_.get('MClk') else '—')
            if hasattr(self, 'tm_ded_cap'):
                setl(self.tm_ded_cap, text=f'{tot:.1f} GB')
                setl(self.tm_shr_cap, text=f"{psutil.virtual_memory().total / 2 / (1 << 30):.1f} GB")
