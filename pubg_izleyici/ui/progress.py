import ctypes
import os
import time
import tkinter as tk

from ..config import px
from ..hardware import load_cfg
from ..pubg.progress import build_progress, fmt_val, load_last, write_progress_html
from .widgets import (
    C_ACC,
    C_BAD,
    C_BG,
    C_CARD,
    C_GOLD,
    C_INDIGO,
    C_LINE,
    C_OK,
    C_ORG,
    C_PINK,
    C_SUB,
    C_TEAL,
    C_TXT,
    C_VIO,
    C_WARN,
    F_NUM,
    F_UI,
    Bar,
    cbtn,
    mix,
    setl,
)


class ProgressView:
    # ---------------- Gelişim sekmesi ----------------
    def build_progress_tab(self):
        A = self.pg_in
        self.pg_busy, self.pg_dirty, self.pg_time = False, False, 0
        hd = tk.Frame(A, bg=C_BG); hd.pack(fill='x', padx=12, pady=(10, 0))
        self.pg_sub = tk.Label(hd, text='', bg=C_BG, fg=C_SUB, font=(F_UI, 9), anchor='w')
        self.pg_sub.pack(side='left')
        tk.Label(A, text='Maçlarından en çok geride olduğun alanları bulur ve her biri için çalışma planı verir. Resmî PUBG verisi, '
                         'maç bittikten sonra; oyuna dokunmaz. Her yeni maçla güncellenir.',
                 bg=C_BG, fg=C_SUB, font=(F_UI, 9), anchor='w', justify='left', wraplength=px(900)).pack(fill='x', padx=12)
        top = tk.Frame(A, bg=C_BG); top.pack(fill='x', padx=12, pady=(8, 4))

        cbtn(top, '↻  Maçlarımı analiz et', self.run_progress, C_GOLD).pack(side='left')
        cbtn(top, '▤  Ayrıntılı rapor', self.open_progress, C_ACC, solid=False).pack(side='left', padx=(8, 0))
        cbtn(top, '◎  İniş ve ölüm haritası', self.open_heatmap, C_VIO, solid=False).pack(side='left', padx=(8, 0))
        self.pg_state = tk.Label(A, text='', bg=C_BG, fg=C_SUB, font=(F_UI, 9), anchor='w')
        self.pg_state.pack(fill='x', padx=12)
        self.pg_bar = Bar(A, 600, 6, C_GOLD); self.pg_bar.c.pack(anchor='w', padx=12, pady=(4, 6))
        self.pg_body = tk.Frame(A, bg=C_BG); self.pg_body.pack(fill='both', expand=True, padx=12, pady=(0, 12))
        an = load_last()
        if an:
            self.render_progress(an)
        elif not load_cfg().get('api'):
            self.pg_msg('Başlamak için PUBG Hesap sekmesinde ücretsiz API anahtarını gir (developer.pubg.com), sonra buraya dön.')
        else:
            self.pg_msg('"Maçlarımı analiz et" ile başla. İlk seferde son 14 günün maçları incelenir (1–3 dakika).')

    def pg_msg(self, text):
        for w in self.pg_body.winfo_children():
            w.destroy()
        tk.Label(self.pg_body, text=text, bg=C_BG, fg=C_TXT, font=(F_UI, 11), anchor='w', justify='left',
                 wraplength=px(900)).pack(fill='x', pady=20)

    def pg_stale(self):
        """Sekme açılınca kendiliğinden yenilensin mi: yeni maç bittiyse ya da son analiz 1 saatten eskiyse."""
        old = not (getattr(self, 'pg_an', None) or {}).get('development')
        return bool(load_cfg().get('api')) and not self.pg_busy and (self.pg_dirty or old or time.time() - self.pg_time > 3600)

    def pg_status(self, text, frac=None, col=C_SUB):
        def f():
            setl(self.pg_state, text=text, fg=col)
            if frac is not None:
                self.pg_bar.set(frac, C_GOLD if frac < 1 else C_OK)
        self.jobs.post(f)

    def run_progress(self):
        if self.pg_busy:
            return
        c = load_cfg()
        if not c.get('api'):
            self.pg_status('Önce PUBG Hesap sekmesinde ücretsiz API anahtarını gir.', 0, C_BAD)
            return
        self.pg_busy, self.pg_dirty = True, False
        self.pg_status('Maçların inceleniyor (sadece yeni maçlar indirilir)…', 0.02)
        in_game = bool(self.game_pid)

        def work():
            if in_game:  # oyun açıkken en düşük öncelik: FPS'yi etkilemesin
                try:
                    k = ctypes.windll.kernel32
                    k.SetThreadPriority(ctypes.c_void_p(k.GetCurrentThread()), -2)
                except Exception:
                    pass
            return build_progress(c['api'], c.get('name', ''), lambda txt, f=None: self.pg_status('⏳ ' + txt, f))

        def done(res, err):
            self.pg_busy = False
            self.pg_time = time.time()
            if err:
                msg = {429: 'Çok sık istek: 1 dakika bekle.', 401: 'API anahtarı geçersiz.', 404: 'Oyuncu bulunamadı.'}.get(
                    getattr(err, 'code', 0), f'Analiz yapılamadı: {err}')
                self.pg_status(msg, 0, C_BAD)
                return
            an, _out = res
            self.pg_status(f"✔ {an['n']} maç incelendi.", 1, C_OK)
            self.render_progress(an)
        self.bg(work, done)

    def open_progress(self):
        an = load_last()
        if not an:
            self.run_progress()
            return
        os.startfile(write_progress_html(an))

    GUIDE_COLORS = {'land': C_BAD, 'close': C_ORG, 'pos': C_VIO, 'first': C_PINK, 'gun': C_TEAL, 'ses': C_INDIGO}

    def render_guide(self, B, secs, head):
        """'Nasıl oynamalısın': maç verinden çıkan oyun planı, iki sütun renkli kart."""
        head('NASIL OYNAMALISIN  ·  maçlarından çıkan oyun planı', 16)
        grid = tk.Frame(B, bg=C_BG); grid.pack(fill='x')
        for c in range(2):
            grid.grid_columnconfigure(c, weight=1, uniform='g')
        W2 = px(430)
        for i, sc in enumerate(secs):
            col = self.GUIDE_COLORS.get(sc['key'], C_ACC)
            bg = mix(C_CARD, col, 0.06)
            cell = tk.Frame(grid, bg=bg, highlightthickness=1, highlightbackground=mix(C_LINE, col, 0.3))
            cell.grid(row=i // 2, column=i % 2, sticky='nsew', padx=3, pady=3)
            tk.Frame(cell, bg=col, height=px(3)).pack(fill='x')
            inn = tk.Frame(cell, bg=bg); inn.pack(fill='both', expand=True, padx=12, pady=(8, 10))
            tk.Label(inn, text=f"{sc['icon']}  {sc['title']}", bg=bg, fg=col, font=(F_UI, 12, 'bold'), anchor='w').pack(fill='x')
            tk.Label(inn, text=sc['why'], bg=bg, fg=C_SUB, font=(F_UI, 9), anchor='w', justify='left',
                     wraplength=W2).pack(fill='x', pady=(2, 4))
            for t_ in sc['tips']:
                r_ = tk.Frame(inn, bg=bg); r_.pack(fill='x', pady=(2, 0))
                tk.Label(r_, text='›', bg=bg, fg=col, font=(F_UI, 10, 'bold')).pack(side='left', anchor='n')
                tk.Label(r_, text=t_, bg=bg, fg=C_TXT, font=(F_UI, 9), anchor='w', justify='left',
                         wraplength=W2).pack(side='left', fill='x', padx=(6, 0))

    def render_progress(self, an):
        self.pg_an = an
        B = self.pg_body
        for w in B.winfo_children():
            w.destroy()
        setl(self.pg_sub, text=f"{an['name']} · {an['n']} maç · {an['made']}")
        W = px(900)

        def head(text, top=12):
            tk.Label(B, text=text, bg=C_BG, fg=C_SUB, font=(F_UI, 8, 'bold'), anchor='w').pack(fill='x', pady=(top, 4))
        gd = an.get('guide')
        if gd:
            sb = mix(C_CARD, C_GOLD, 0.08)
            box = tk.Frame(B, bg=sb, highlightthickness=1, highlightbackground=mix(C_LINE, C_GOLD, 0.35)); box.pack(fill='x', pady=(6, 4))
            tk.Frame(box, bg=C_GOLD, width=px(5)).pack(side='left', fill='y')
            inn = tk.Frame(box, bg=sb); inn.pack(side='left', fill='both', expand=True, padx=14, pady=10)
            tk.Label(inn, text='★  ÖZET', bg=sb, fg=C_GOLD, font=(F_UI, 9, 'bold'), anchor='w').pack(fill='x')
            tk.Label(inn, text=gd['summary'], bg=sb, fg=C_TXT, font=(F_UI, 11, 'bold'), anchor='w', justify='left',
                     wraplength=W).pack(fill='x', pady=(2, 0))
            if gd.get('week'):
                wk = tk.Frame(inn, bg=sb); wk.pack(fill='x', pady=(8, 0))
                tk.Label(wk, text='Bu hafta sadece:', bg=sb, fg=C_SUB, font=(F_UI, 9, 'bold')).pack(side='left')
                for i, t_ in enumerate(gd['week']):
                    tk.Label(wk, text=f'{i + 1}.  {t_}', bg=mix(sb, C_ACC, 0.14), fg=C_ACC, font=(F_UI, 9, 'bold'),
                             padx=10, pady=3).pack(side='left', padx=(8, 0))
        if an.get('development'):
            self.render_development(B, an['development'])
        if an['focus']:
            head('BU HAFTA NEYE ÇALIŞMALISIN', 10)
        else:
            tk.Label(B, text='Tüm ölçülerde hedeftesin.', bg=C_BG, fg=C_OK, font=(F_UI, 12, 'bold'), anchor='w').pack(fill='x', pady=8)
        for i, f in enumerate(an['focus']):
            col = (C_BAD, C_ORG, C_WARN)[min(i, 2)]
            bg = mix(C_CARD, col, 0.07)
            box = tk.Frame(B, bg=bg, highlightthickness=1, highlightbackground=mix(C_LINE, col, 0.35)); box.pack(fill='x', pady=5)
            tk.Frame(box, bg=col, width=px(5)).pack(side='left', fill='y')
            badge = tk.Label(box, text=str(i + 1), bg=col, fg='#071018', font=(F_NUM, 16, 'bold'), width=2)
            badge.pack(side='left', anchor='n', padx=(14, 0), pady=12)
            inn = tk.Frame(box, bg=bg); inn.pack(side='left', fill='both', expand=True, padx=12, pady=10)
            tk.Label(inn, text=f['title'], bg=bg, fg=col, font=(F_UI, 13, 'bold'), anchor='w').pack(fill='x')
            tk.Label(inn, text=f['why'], bg=bg, fg=C_SUB, font=(F_UI, 10), anchor='w', justify='left', wraplength=W).pack(fill='x')
            for st in f['steps'][:3]:
                tk.Label(inn, text='›  ' + st, bg=bg, fg=C_TXT, font=(F_UI, 10), anchor='w', justify='left',
                         wraplength=W).pack(fill='x', pady=(3, 0))
            if f.get('goal'):
                g = tk.Frame(inn, bg=mix(bg, C_ACC, 0.12)); g.pack(anchor='w', pady=(8, 0))
                tk.Label(g, text='◎  Hedef   ' + f['goal'], bg=g.cget('bg'), fg=C_ACC, font=(F_UI, 10, 'bold'),
                         padx=10, pady=4).pack()
        if gd and gd['sections']:
            self.render_guide(B, gd['sections'], head)
        head('ÖLÇÜLER' + (f"  ·  son {an['recentN']} maç, önceki {an['olderN']} maça göre" if an['olderN'] else ''))
        grid = tk.Frame(B, bg=C_BG); grid.pack(fill='x')
        for c in range(4):
            grid.grid_columnconfigure(c, weight=1, uniform='m')
        for i, m in enumerate([m for m in an['metrics'] if m['cur'] is not None]):
            u = m['unit']

            def fmt(v, u=u):
                return fmt_val(v, u)
            v, g = m['cur'], m['goal']
            prog = (v / g if m['hi'] else g / max(v, 0.01)) if v else 0
            col = C_OK if prog >= 1 else (C_WARN if prog >= 0.75 else C_BAD)
            cbg = mix(C_CARD, col, 0.06)
            cell = tk.Frame(grid, bg=cbg, highlightthickness=1, highlightbackground=mix(C_LINE, col, 0.25))
            cell.grid(row=i // 4, column=i % 4, sticky='nsew', padx=3, pady=3)
            tk.Frame(cell, bg=col, height=px(3)).pack(fill='x')
            tk.Label(cell, text=m['name'], bg=cbg, fg=C_SUB, font=(F_UI, 8), anchor='w').pack(fill='x', padx=10, pady=(6, 0))
            row = tk.Frame(cell, bg=cbg); row.pack(fill='x', padx=10, pady=(0, 2))
            tk.Label(row, text=fmt(v), bg=cbg, fg=col, font=(F_NUM, 17, 'bold')).pack(side='left')
            tr = {'up': ('▲', C_OK), 'down': ('▼', C_BAD), 'flat': ('●', C_SUB)}.get(m['trend'])
            if tr:
                tk.Label(row, text=f"  {tr[0]} önce {fmt(m['prev'])}", bg=cbg, fg=tr[1], font=(F_UI, 9)).pack(side='left', pady=(4, 0))
            tk.Label(row, text=f"hedef {fmt(g)}", bg=cbg, fg=C_SUB, font=(F_UI, 8)).pack(side='right', pady=(6, 0))
            bar = Bar(cell, 220, 4, col); bar.c.config(bg=cbg); bar.c.pack(fill='x', padx=10, pady=(0, 8))
            bar.c.bind('<Configure>', lambda e, b=bar, p=min(1, prog), c=col: b.fill(e.width, p, c))
        if an['strengths']:
            head('İYİ GİDENLER')
            sg = tk.Frame(B, bg=C_BG); sg.pack(fill='x')
            for t_ in an['strengths']:
                tk.Label(sg, text='✔  ' + t_, bg=mix(C_BG, C_OK, 0.14), fg=C_OK, font=(F_UI, 10, 'bold'), padx=10, pady=4).pack(side='left', padx=(0, 6))
        if an['sessions']:
            s = an['sessions'][0]
            head('SON OTURUM')
            tk.Label(B, text=f"{s['start']} · {s['n']} maç · ort. sıra #{s['rank']} · {s['dmg']} hasar · {s['kills']} öldürme  —  "
                             + ('genel ortalamanın üstünde' if s['better'] else 'genel ortalamanın altında'),
                     bg=C_BG, fg=C_OK if s['better'] else C_WARN, font=(F_UI, 10), anchor='w').pack(fill='x')
        tk.Label(B, text='Silahlar, ölüm sebepleri, oturumlar ve maç maç gidişat için "Ayrıntılı rapor".', bg=C_BG, fg=C_SUB,
                 font=(F_UI, 9), anchor='w').pack(fill='x', pady=(12, 0))

    def render_development(self, parent, sections):
        panel = tk.Frame(parent, bg=C_CARD)
        panel.pack(fill='x', pady=8)
        tabs = tk.Frame(panel, bg=C_CARD)
        tabs.pack(fill='x', padx=8, pady=8)
        body = tk.Frame(panel, bg=C_CARD)
        body.pack(fill='x', padx=12, pady=(0, 10))
        buttons = []

        def select(i):
            for widget in body.winfo_children():
                widget.destroy()
            for index, button in enumerate(buttons):
                button.config(fg=C_BG if index == i else C_SUB, bg=C_ACC if index == i else C_CARD)
            block = sections[i]
            for j in range(max(len(b['cols']) for b in sections)):
                body.columnconfigure(j, weight=int(j < len(block['cols'])))
            for r, values in enumerate([block['cols'], *block['rows'][:8]]):
                for j, value in enumerate(values):
                    text = '—' if value is None else str(value)
                    color = C_SUB if not r else C_TXT
                    if r and i == 0 and j == 3 and value is not None:
                        color = C_OK if value > 0 else C_BAD if value < 0 else C_TXT
                        text = f'{value:+g}'
                    if i == 0 and r and j in (1, 2) and value is not None:
                        peak = max(values[1] or 0, values[2] or 0, 1)
                        cell = tk.Frame(body, bg=C_CARD)
                        cell.grid(row=r, column=j, sticky='ew', padx=6, pady=2)
                        tk.Label(cell, text=f'{value:g}', width=7, anchor='e', font=(F_UI, 9), bg=C_CARD, fg=C_TXT).pack(side='right')
                        bar = tk.Frame(cell, bg=C_LINE, height=px(6), width=px(75))
                        bar.pack(side='left', fill='x', expand=True)
                        tk.Frame(bar, bg=C_ACC if j == 1 else C_SUB).place(relwidth=value / peak, relheight=1)
                        continue
                    tk.Label(body, text=text, fg=color, bg=C_CARD, font=(F_UI, 9, 'bold' if not r else 'normal'),
                             anchor='w' if not j else 'e').grid(row=r, column=j, sticky='ew', padx=5, pady=2)
            note = block['note']
            if not block['rows']:
                note = 'Bu dönem için veri yok. ' + note
            if len(block['rows']) > 8:
                note += ' Tüm satırlar ayrıntılı raporda.'
            tk.Label(body, text=note, fg=C_SUB, bg=C_CARD, wraplength=px(800), justify='left',
                     font=(F_UI, 9)).grid(row=10, column=0, columnspan=len(block['cols']), sticky='w', padx=5, pady=5)

        for i, block in enumerate(sections):
            btn = tk.Button(tabs, text=block['title'], command=lambda i=i: select(i), relief='flat', bd=0,
                            font=(F_UI, 10, 'bold'), padx=12, pady=5, cursor='hand2')
            btn.pack(side='left', padx=2)
            buttons.append(btn)
        select(0)
