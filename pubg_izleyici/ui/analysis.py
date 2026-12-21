import collections
import datetime
import logging
import os
import time
import tkinter as tk

import psutil

from ..pubg.api import gfx_snapshot
from .widgets import (
    C_ACC,
    C_BAD,
    C_BG,
    C_CARD,
    C_OK,
    C_SUB,
    C_TXT,
    C_WARN,
    F_UI,
    card,
    setl,
)


class AnalysisView:
    def build_analysis(self):
        A = self.f_an
        top = tk.Frame(A, bg=C_BG); top.pack(fill='x', padx=12, pady=(8, 4))
        mk = lambda t, c, bg=C_CARD: tk.Button(top, text=t, command=c, bg=bg, fg=C_TXT, relief='flat', bd=0,
                                              font=(F_UI, 10, 'bold'), padx=14, pady=6, cursor='hand2')
        mk('▶  60 sn performans testi', self.start_bench, '#0369a1').pack(side='left')
        mk('⚡  PUBG önceliği: Yüksek', self.boost).pack(side='left', padx=6)
        self.an_state = tk.Label(top, text='Ayar değiştirmeden önce ve sonra test yap, fark aşağıda yüzde olarak çıkar.',
                                 bg=C_BG, fg=C_SUB, font=(F_UI, 9))
        self.an_state.pack(side='left', padx=8)
        mid = tk.Frame(A, bg=C_BG); mid.pack(fill='both', expand=True, padx=12)
        mid.grid_columnconfigure(0, weight=3); mid.grid_columnconfigure(1, weight=2); mid.grid_rowconfigure(0, weight=1)

        def textcard(parent, title, r, c, cs=1):
            f = card(parent, title); f.grid(row=r, column=c, columnspan=cs, sticky='nsew', padx=4, pady=4)
            t = tk.Text(f, bg=C_CARD, fg=C_TXT, font=('Consolas', 9), relief='flat', wrap='none', height=10, padx=10, pady=6)
            t.pack(fill='both', expand=True)
            for tag, col in (('ok', C_OK), ('warn', C_WARN), ('bad', C_BAD), ('dim', C_SUB), ('acc', C_ACC)):
                t.tag_config(tag, foreground=col)
            t.config(state='disabled')
            return t

        self.t_ev = textcard(mid, 'Takılma kaydı (her takılma anı ve sebebi)', 0, 0)
        self.usage_label = tk.Label(mid, text='İzleyici kullanımı ölçülüyor…', bg=C_BG, fg=C_ACC, font=(F_UI, 9))
        self.usage_label.grid(row=1, column=1, sticky='w', padx=8)
        self.t_proc = textcard(mid, 'En çok kaynak kullanan programlar', 0, 1)
        bot = tk.Frame(A, bg=C_BG); bot.pack(fill='both', expand=True, padx=12, pady=(0, 10))
        bot.grid_columnconfigure(0, weight=1); bot.grid_rowconfigure(0, weight=1)
        self.t_hist = textcard(bot, 'Performans testi geçmişi', 0, 0)
        self.ev_dirty = True
        self.draw_hist()

    def refresh_analysis(self):
        if not self.f_an.winfo_ismapped():  # sekme kapalıyken metin kutularını boşuna doldurma
            return
        rows = [(f"{'Program':<26}{'İşlemci':>9}{'RAM':>10}\n", 'dim')]
        for c, nm, m in self.procs.get():
            rows.append((f"{nm[:25]:<26}{c:>8.1f}%{m:>8.0f} MB\n", 'bad' if c >= 15 else ('warn' if c >= 5 else None)))
        self._fill(self.t_proc, rows)
        if self.ev_dirty:
            self.ev_dirty = False
            rows = [(f"{'Saat':<10}{'Adet':>5}{'Süre':>8}{'CPU°':>6}{'Disk':>8}{'Ping':>6}   Sebep\n", 'dim')]
            for e in reversed(self.events[-120:]):
                tag = 'bad' if 'ısınma' in e['why'] else ('warn' if 'disk' in e['why'] or 'arka plan' in e['why'] else None)
                rows.append((f"{e['t']:<10}{e['n']:>5}{e['max']:>6.0f}ms{e['cpu_t'] or '-':>6}{e['dr']:>6.0f}MB"
                             f"{(e['ping'] if e['ping'] is not None else '-'):>6}   {e['why']}\n", tag))
                if e['top']:
                    rows.append((f"{'':<10}   o an: {e['top']}\n", 'dim'))
            if len(rows) == 1:
                rows.append(('Henüz takılma yok.\n', 'ok'))
            else:
                causes = collections.Counter(e['why'].split(' (')[0].split(':')[0] for e in self.events)
                rows.insert(1, ('Özet: ' + ', '.join(f'{k} ×{v}' for k, v in causes.most_common(4)) + '\n\n', 'acc'))
            self._fill(self.t_ev, rows)

    def start_bench(self):
        if not self.game_running():
            setl(self.an_state, text='Önce PUBG\'yi aç ve bir maça ya da Eğitim Modu\'na gir.', fg=C_BAD); return
        self.bench = {'start': time.time(), 'dur': 60, 'ft': [], 'st': 0, 'mx': {}}
        setl(self.an_state, text='Test başladı: 60 sn normal oyna (koş, etrafa bak, ateş et).', fg=C_WARN)

    def finish_bench(self):
        b, self.bench = self.bench, None
        a = b['ft']
        if len(a) < 300:
            setl(self.an_state, text='Yeterli kare yok, oyun ekranında test yap.', fg=C_BAD); return
        ordered = sorted(a)
        low1 = 1000 / ordered[int(len(a) * .99)]
        low01 = 1000 / ordered[int(len(a) * .999)]
        res = {'date': datetime.datetime.now().strftime('%d.%m %H:%M'), 'type': 'Test',
               'fps': len(a) / (sum(a) / 1000), 'low1': low1, 'low01': low01,
               'st': b['st'], 'cpu': b['mx'].get('cpu_t', 0), 'gpu': b['mx'].get('g_t', 0), 'hs': b['mx'].get('hs', 0),
               'gfx': gfx_snapshot()}
        h = self.history.recent()
        prev = next((x for x in reversed(h) if x.get('type') == 'Test'), None)
        try:
            self.history.append(res)
        except Exception:
            logging.exception('Test kaydedilemedi')
            setl(self.an_state, text='Performans testi geçmişe kaydedilemedi.', fg=C_BAD)
            return
        msg = f"Test bitti: ort {res['fps']:.0f} FPS, 1% {res['low1']:.0f}, takılma {res['st']}."
        if prev and prev['fps']:
            d = (res['fps'] - prev['fps']) / prev['fps'] * 100
            d1 = (res['low1'] - prev['low1']) / prev['low1'] * 100 if prev['low1'] else 0
            msg += f"  Öncekine göre: FPS {d:+.0f}%, 1% düşük {d1:+.0f}%."
        setl(self.an_state, text=msg, fg=C_OK)
        self.draw_hist()

    def draw_hist(self):
        h = self.history.recent()
        rows = [(f"{'Tarih':<13}{'Tür':<8}{'Ort FPS':>8}{'1%':>6}{'0.1%':>6}{'Tak.':>6}{'CPU°':>6}{'GPU°':>6}   Grafik ayarları\n", 'dim')]
        best = max((x['fps'] for x in h if x.get('type') == 'Test'), default=0)
        for x in reversed(h[-40:]):
            tag = 'ok' if x.get('type') == 'Test' and x['fps'] == best else None
            rows.append((f"{x['date']:<13}{x.get('type', ''):<8}{x['fps']:>8.0f}{x['low1']:>6.0f}{x['low01']:>6.0f}{x['st']:>6}"
                         f"{x.get('cpu') or '-':>6}{x.get('gpu') or '-':>6}   {x.get('gfx', '')}\n", tag))
        if len(rows) == 1:
            rows.append(('Henüz test yok. PUBG açıkken "60 sn performans testi"ne bas.\n', 'dim'))
        else:
            rows.append(('\nYeşil satır: en yüksek FPS veren test. ÇD=Çok Düşük D=Düşük O=Orta Y=Yüksek U=Ultra\n', 'dim'))
        self._fill(self.t_hist, rows)

    def boost(self):
        if not self.game_running():
            setl(self.an_state, text='PUBG açık değil.', fg=C_BAD); return
        try:
            psutil.Process(self.game_pid).nice(psutil.HIGH_PRIORITY_CLASS)
            setl(self.an_state, text='PUBG önceliği Yüksek yapıldı (oyun kapanınca sıfırlanır).', fg=C_OK)
        except Exception as e:
            setl(self.an_state, text=f'Öncelik değiştirilemedi: {e}', fg=C_BAD)

    def launch_pubg(self):
        if self.game_running():
            return
        try:
            os.startfile('steam://rungameid/578080')
        except OSError:
            pass
