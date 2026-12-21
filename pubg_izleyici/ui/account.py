import os
import tkinter as tk
import urllib.error
import urllib.parse
import urllib.request
from tkinter import messagebox

from ..hardware import load_cfg, save_cfg
from ..pubg.api import MODES, fetch_account
from .widgets import C_ACC, C_BAD, C_CARD, C_OK, C_SUB, C_TXT, C_WARN, F_UI, card


class AccountView:
    # ---------------- PUBG hesap sekmesi ----------------
    def build_account(self):
        A = self.f_acc
        f = card(A, 'PUBG hesap istatistikleri (resmi PUBG API)'); f.pack(fill='x', padx=12, pady=(8, 4))
        row = tk.Frame(f, bg=C_CARD); row.pack(fill='x', padx=12, pady=8)
        cfg = load_cfg()
        tk.Label(row, text='API anahtarı:', bg=C_CARD, fg=C_TXT, font=(F_UI, 10)).grid(row=0, column=0, sticky='w')
        self.e_key = tk.Entry(row, width=52, show='•', bg='#11141a', fg='white', insertbackground='white', relief='flat',
                              font=(F_UI, 10))
        self.e_key.grid(row=0, column=1, padx=6, sticky='w'); self.e_key.insert(0, cfg.get('api', ''))
        tk.Label(row, text='Oyuncu adı:', bg=C_CARD, fg=C_TXT, font=(F_UI, 10)).grid(row=1, column=0, sticky='w', pady=(6, 0))
        self.e_name = tk.Entry(row, width=30, bg='#11141a', fg='white', insertbackground='white', relief='flat', font=(F_UI, 10))
        self.e_name.grid(row=1, column=1, padx=6, sticky='w', pady=(6, 0)); self.e_name.insert(0, cfg.get('name', ''))
        tk.Label(row, text='(boş bırakırsan bu bilgisayardaki PUBG hesabı kullanılır)', bg=C_CARD, fg=C_SUB,
                 font=(F_UI, 8)).grid(row=2, column=1, sticky='w', padx=6)
        tk.Button(row, text='Bilgileri getir', command=self.get_account, bg='#0369a1', fg=C_TXT, relief='flat', bd=0,
                  font=(F_UI, 10, 'bold'), padx=14, pady=5, cursor='hand2').grid(row=0, column=2, rowspan=2, padx=10)
        lk = tk.Label(f, text='Ücretsiz API anahtarı almak için: developer.pubg.com → Sign in (Steam) → Create App → API key  (tıkla)',
                      bg=C_CARD, fg=C_ACC, font=(F_UI, 9, 'underline'), cursor='hand2')
        lk.pack(anchor='w', padx=12, pady=(0, 8))
        lk.bind('<Button-1>', lambda e: os.startfile('https://developer.pubg.com/'))
        self.t_acc = tk.Text(A, bg=C_CARD, fg=C_TXT, font=('Consolas', 10), relief='flat', wrap='none', padx=12, pady=8)
        self.t_acc.pack(fill='both', expand=True, padx=12, pady=(0, 10))
        for tag, col in (('ok', C_OK), ('warn', C_WARN), ('bad', C_BAD), ('dim', C_SUB), ('acc', C_ACC)):
            self.t_acc.tag_config(tag, foreground=col)
        self.t_acc.tag_config('h', foreground='white', font=(F_UI, 12, 'bold'))
        self._fill(self.t_acc, [('API anahtarını yapıştır ve "Bilgileri getir"e bas.\n', 'dim')])

    def get_account(self):
        key, name = self.e_key.get().strip(), self.e_name.get().strip()
        if not key:
            self._fill(self.t_acc, [('Önce API anahtarını yapıştır.\n', 'bad')]); return
        c = load_cfg(); c['api'] = key; c['name'] = name
        if not save_cfg(c):
            messagebox.showerror('Hesap', 'Anahtar korunamadı veya ayarlar kaydedilemedi.')
            return
        self._fill(self.t_acc, [('Bilgiler alınıyor...\n', 'dim')])

        def work():
            try:
                res = fetch_account(key, name)
                self.jobs.post(lambda: self.show_account(res))
            except urllib.error.HTTPError as e:
                msg = {401: 'API anahtarı geçersiz.', 404: 'Oyuncu bulunamadı (adı büyük-küçük harf dahil tam yaz).',
                       429: 'Çok sık istek: 1 dakika bekleyip tekrar dene.'}.get(e.code, f'PUBG API hatası: {e.code}')
                self.jobs.post(lambda: self._fill(self.t_acc, [(msg + '\n', 'bad')]))
            except Exception as e:
                err = f'Hata: {e}\n'  # 'e' except bloğundan sonra silinir; lambda'ya metni ver
                self.jobs.post(lambda: self._fill(self.t_acc, [(err, 'bad')]))
        self.bg(work, lambda _, err: self._fill(self.t_acc, [(str(err), "bad")]) if err else None)

    def show_account(self, r):
        rows = [(f"{r['name']}\n", 'h'), (f"hesap: {r['id']}   ·   sezon: {r['season']}\n\n", 'dim')]

        def table(title, gms):
            rows.append((title + '\n', 'acc'))
            rows.append((f"{'Mod':<11}{'Maç':>6}{'Kazanma':>9}{'Top10':>8}{'K/D':>7}{'Ort hasar':>11}{'Kafa%':>7}{'En uzun':>9}\n", 'dim'))
            any_ = False
            for k, lab in MODES:
                g = gms.get(k) or {}
                rp = g.get('roundsPlayed', 0)
                if not rp:
                    continue
                any_ = True
                w, kl = g.get('wins', 0), g.get('kills', 0)
                kd = kl / max(1, g.get('losses', rp - w))
                rows.append((f"{lab:<11}{rp:>6}{w / rp * 100:>8.1f}%{g.get('top10s', 0) / rp * 100:>7.1f}%{kd:>7.2f}"
                             f"{g.get('damageDealt', 0) / rp:>11.0f}{(g.get('headshotKills', 0) / kl * 100 if kl else 0):>6.0f}%"
                             f"{g.get('longestKill', 0):>8.0f}m\n", 'ok' if kd >= 2 else None))
            if not any_:
                rows.append(('  (bu dönemde maç yok)\n', 'dim'))
            rows.append(('\n', None))

        if r['ranked']:
            rows.append(('Dereceli (bu sezon)\n', 'acc'))
            for k, g in r['ranked'].items():
                if not g.get('roundsPlayed'):
                    continue
                t = g.get('currentTier') or {}
                rows.append((f"{k:<11} {t.get('tier', '?')} {t.get('subTier', '')}  ·  {g.get('currentRankPoint', 0)} RP  ·  "
                             f"{g.get('roundsPlayed')} maç  ·  KDA {g.get('kda', 0):.2f}  ·  kazanma %{g.get('winRatio', 0) * 100:.1f}  ·  "
                             f"top10 %{g.get('top10Ratio', 0) * 100:.0f}  ·  ort hasar {g.get('damageDealt', 0) / max(1, g.get('roundsPlayed', 1)):.0f}\n", None))
            rows.append(('\n', None))
        table('Bu sezon (normal maçlar)', r['seas'])
        table('Tüm zamanlar', r['life'])
        rows.append(('Son maçlar\n', 'acc'))
        rows.append((f"{'Tarih (UTC)':<18}{'Harita':<12}{'Mod':<12}{'Sıra':>5}{'Öldürme':>9}{'Hasar':>7}{'Kafa':>6}{'Süre':>8}\n", 'dim'))
        for m in r['matches']:
            pl = m['place'] or 0
            rows.append((f"{m['date']:<18}{str(m['map'])[:11]:<12}{str(m['mode'])[:11]:<12}{pl:>5}{m['kills']:>9}{m['dmg']:>7.0f}"
                         f"{m['hs']:>6}{int(m['time'] // 60):>5} dk\n", 'ok' if pl == 1 else ('warn' if pl and pl <= 10 else None)))
        if not r['matches']:
            rows.append(('  (son 14 günde maç yok)\n', 'dim'))
        self._fill(self.t_acc, rows)
