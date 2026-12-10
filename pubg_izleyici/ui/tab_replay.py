"""Maç Tekrarı sekmesi: App sınıfına karışım (mixin) olarak eklenir."""
import datetime
import os
import tkinter as tk
from ..config import px
from ..hardware import load_cfg, save_cfg
from ..pubg.replay import MAP_INFO, MODE_TR, build_hd_tiles, build_replay, match_summary, recent_matches
from ..pubg.heatmap import build_heatmap
from .widgets import Bar, C_ACC, C_BAD, C_BG, C_CARD, C_LINE, C_OK, C_SUB, C_TXT, C_WARN, F_NUM, F_UI, hover, scroll_area, setl


class ReplayTab:
    def build_replay_tab(self):
        A = self.f_rp
        self.rp_done, self.rp_busy, self.rp_rows = False, False, []
        tk.Label(A, text='Son maçlarını haritada oynat: herkesin hareketi, mavi bölge, atışlar ve öldürmeler. Resmî PUBG verisiyle, '
                         'maç bittikten ~1 dakika sonra hazır olur. Tekrar tarayıcıda açılır.',
                 bg=C_BG, fg=C_SUB, font=(F_UI, 9), anchor='w', justify='left', wraplength=px(900)).pack(fill='x', padx=12)
        top = tk.Frame(A, bg=C_BG); top.pack(fill='x', padx=12, pady=(8, 4))
        hover(tk.Button(top, text='↻  Son maçları getir', command=self.load_matches, bg='#0369a1', fg=C_TXT, relief='flat', bd=0,
                        font=(F_UI, 10, 'bold'), padx=14, pady=6, cursor='hand2', activebackground=C_LINE,
                        activeforeground=C_TXT)).pack(side='left')
        hover(tk.Button(top, text='◎  İniş ve ölüm haritası', command=self.open_heatmap, bg=C_CARD, fg=C_TXT, relief='flat', bd=0,
                        font=(F_UI, 10, 'bold'), padx=14, pady=6, cursor='hand2', activebackground=C_LINE,
                        activeforeground=C_TXT)).pack(side='left', padx=(6, 0))
        self.v_hd = tk.IntVar(value=1 if load_cfg().get('hd_map', True) else 0)
        tk.Checkbutton(top, text='Yüksek çözünürlüklü harita (harita başına bir kez ~100 MB indirir, ~20 MB yer kaplar)',
                       variable=self.v_hd, command=lambda: (lambda c: (c.update(hd_map=bool(self.v_hd.get())), save_cfg(c)))(load_cfg()),
                       bg=C_BG, fg=C_TXT, selectcolor=C_CARD, activebackground=C_BG, activeforeground=C_TXT,
                       font=(F_UI, 9)).pack(side='left', padx=12)
        self.rp_state = tk.Label(A, text='', bg=C_BG, fg=C_SUB, font=(F_UI, 9), anchor='w')
        self.rp_state.pack(fill='x', padx=12)
        self.rp_bar = Bar(A, 600, 6); self.rp_bar.c.pack(anchor='w', padx=12, pady=(4, 6))
        outer, self.rp_list = scroll_area(A)
        outer.pack(fill='both', expand=True, padx=12, pady=(0, 10))

    def open_heatmap(self):
        if self.rp_busy:
            return
        c = load_cfg()
        if not c.get('api'):
            self.rp_status('Önce PUBG Hesap sekmesinde ücretsiz API anahtarını gir.', 0, C_BAD); return
        self.rp_busy = True
        self.rp_status('Son maçlar toplanıyor (ilk seferde ~1 dk; sonra sadece yeni maçlar)…', 0)

        def work():
            out = build_heatmap(c['api'], c.get('name', ''), lambda txt, f=None: self.rp_status('⏳ ' + txt, f))
            os.startfile(out)
            return out

        def done(res, err):
            self.rp_busy = False
            if err:
                msg = {429: 'Çok sık istek: 1 dakika bekle.'}.get(getattr(err, 'code', 0), f'Isı haritası açılamadı: {err}')
                self.rp_status(msg, 0, C_BAD)
            else:
                self.rp_status('✔ İniş ve ölüm haritası tarayıcıda açıldı.', 1, C_OK)
        self.bg(work, done)

    def rp_status(self, text, frac=None, col=C_SUB):
        def f():
            setl(self.rp_state, text=text, fg=col)
            if frac is not None:
                self.rp_bar.set(frac, C_ACC if frac < 1 else C_OK)
        self.root.after(0, f)

    def load_matches(self):
        if self.rp_busy:
            return
        c = load_cfg()
        key, name = c.get('api', ''), c.get('name', '')
        if not key:
            self.rp_status('Önce PUBG Hesap sekmesinde ücretsiz API anahtarını gir.', 0, C_BAD); return
        self.rp_busy = True
        for w in self.rp_list.winfo_children():
            w.destroy()
        self.rp_status('Maç listesi alınıyor…', 0.05)

        def work():
            aid, nm, ids = recent_matches(key, name)
            out = []
            for i, mid in enumerate(ids):
                try:
                    m = match_summary(mid, key, aid)
                except Exception:
                    continue
                out.append(m)
                self.root.after(0, lambda m=m: self.rp_row(m))
                self.rp_status(f'{nm}: maçlar alınıyor… {i + 1}/{len(ids)}', (i + 1) / max(1, len(ids)))
            return nm, out

        def done(res, err):
            self.rp_busy = False
            if err:
                msg = {401: 'API anahtarı geçersiz.', 404: 'Oyuncu bulunamadı.', 429: 'Çok sık istek: 1 dakika bekle.'}.get(
                    getattr(err, 'code', 0), f'Hata: {err}')
                self.rp_status(msg, 0, C_BAD); return
            nm, ms = res
            self.rp_done = True
            self.rp_status(f'{nm}: son {len(ms)} maç (PUBG son 14 günü saklar). Bir maçın yanındaki "Tekrarı aç"a tıkla.', 1, C_OK)
            if not ms:
                tk.Label(self.rp_list, text='Son 14 günde maç yok.', bg=C_BG, fg=C_SUB, font=(F_UI, 10)).pack(anchor='w', pady=8)
        self.bg(work, done)

    def rp_row(self, m):
        f = tk.Frame(self.rp_list, bg=C_CARD, highlightthickness=1, highlightbackground=C_LINE)
        f.pack(fill='x', pady=3)
        mapn = MAP_INFO.get(m['map'], (m['map'],))[0]
        try:
            dt = datetime.datetime.fromisoformat(m['date'].rstrip('Z')).replace(tzinfo=datetime.timezone.utc).astimezone()
            when = dt.strftime('%d.%m %H:%M')
        except Exception:
            when = m['date'][:16]
        rk = m.get('rank') or 0
        col = C_OK if rk == 1 else (C_WARN if rk and rk <= 10 else C_TXT)
        tk.Label(f, text=f'#{rk}' if rk else '—', bg=C_CARD, fg=col, font=(F_NUM, 16, 'bold'), width=4).pack(side='left', padx=(10, 4), pady=6)
        info = tk.Frame(f, bg=C_CARD); info.pack(side='left', fill='x', expand=True)
        tk.Label(info, text=f"{mapn}  ·  {MODE_TR.get(m['mode'], m['mode'])}" + ('  ·  dereceli' if m['type'] == 'competitive' else ''),
                 bg=C_CARD, fg=C_TXT, font=(F_UI, 10, 'bold'), anchor='w').pack(fill='x')
        tk.Label(info, text=f"{when}  ·  {m['kills']} öldürme  ·  {m['dmg']:.0f} hasar  ·  {m['dur'] // 60} dk", bg=C_CARD, fg=C_SUB,
                 font=(F_UI, 9), anchor='w').pack(fill='x')
        b = hover(tk.Button(f, text='▶  Tekrarı aç', bg=C_ACC, fg='#0b0f17', relief='flat', bd=0, font=(F_UI, 10, 'bold'), padx=14,
                            pady=5, cursor='hand2', activebackground='#7dd3fc'), '#7dd3fc')
        b.config(command=lambda: self.open_replay(m, b))
        b.pack(side='right', padx=10)
        if not m.get('tel'):
            b.config(state='disabled', text='veri yok')

    def open_replay(self, m, btn):
        if self.rp_busy:
            return
        self.rp_busy = True
        btn.config(state='disabled')
        want_hd = bool(self.v_hd.get())

        def work():
            out, img, hd, _ = build_replay(m, lambda txt, f=None: self.rp_status('⏳ ' + txt, f))
            os.startfile(out)
            if want_hd and not hd:  # tekrar hemen açıldı; keskin harita arka planda hazırlanır, sonraki açılışta kullanılır
                self.rp_status('Tekrar açıldı. Yüksek çözünürlüklü harita hazırlanıyor (bir kerelik)…', 0)
                build_hd_tiles(img, lambda f: self.rp_status('Yüksek çözünürlüklü harita hazırlanıyor (bir kerelik)…', f))
                build_replay(m)  # sayfayı keskin haritayla yeniden yaz
                return 'hd'
            return 'ok'

        def done(res, err):
            self.rp_busy = False
            btn.config(state='normal')
            if err:
                self.rp_status(f'Tekrar açılamadı: {err}', 0, C_BAD)
            elif res == 'hd':
                self.rp_status('✔ Keskin harita hazır: sayfayı yenile (F5) ya da tekrarı yeniden aç.', 1, C_OK)
            else:
                self.rp_status('✔ Tekrar tarayıcıda açıldı.', 1, C_OK)
        self.bg(work, done)
