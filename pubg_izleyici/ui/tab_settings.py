"""Ayar Kontrolü sekmesi: App sınıfına karışım (mixin) olarak eklenir."""
import time
import tkinter as tk
from ..hardware import HW, apply_recommended, check_input, check_settings, load_cfg, load_hw, save_cfg
from .widgets import C_ACC, C_CARD, C_LINE, C_SUB, C_TXT, F_UI, hover, setl


class SettingsTab:
    def build_settings_tab(self):
        top = tk.Frame(self.f_set, bg=self.BG); top.pack(fill='x', padx=12, pady=(8, 0))
        tk.Label(top, text='Fare DPI:', bg=self.BG, fg=self.FG, font=('Segoe UI', 10)).pack(side='left')
        self.e_dpi = tk.Entry(top, width=7, bg=C_CARD, fg=C_TXT, insertbackground=C_TXT, relief='flat',
                              highlightthickness=1, highlightbackground=C_LINE, highlightcolor=C_ACC, font=(F_UI, 10))
        self.e_dpi.pack(side='left', padx=6, ipady=2)
        self.e_dpi.insert(0, str(load_cfg().get('dpi', '')))
        tk.Label(top, text='(farenin yazılımında yazar, örn. 800)', bg=self.BG, fg=C_SUB, font=(F_UI, 8)).pack(side='left')
        self.v_auto = tk.IntVar(value=1 if load_cfg().get('auto', True) else 0)
        tk.Checkbutton(top, text='PUBG kapanınca önerilen ayarları otomatik uygula', variable=self.v_auto, command=self.toggle_auto,
                       bg=self.BG, fg=C_TXT, selectcolor=C_CARD, activebackground=self.BG, activeforeground=C_TXT,
                       font=(F_UI, 9, 'bold')).pack(side='right')
        self.txt = self.tab_textbox(self.f_set)
        bb = tk.Frame(self.f_set, bg=self.BG); bb.pack(fill='x', padx=12, pady=(0, 8))
        self.tab_btn(bb, '↻  Tekrar kontrol et', self.run_check).pack(side='left')
        self.tab_btn(bb, '✔  Önerilenleri uygula (yedek alır)', self.run_apply, '#047857').pack(side='right')

    # Ayar Kontrolü ve Sistem Bilgisi sekmelerinin ortak düğme ve metin kutusu
    def tab_btn(self, p, text, cmd, bg=C_CARD):
        return hover(tk.Button(p, text=text, command=cmd, bg=bg, fg=C_TXT, relief='flat', bd=0, font=(F_UI, 10, 'bold'),
                               padx=14, pady=6, cursor='hand2', activebackground=C_LINE, activeforeground=C_TXT))

    def tab_textbox(self, p):
        t = tk.Text(p, bg=C_CARD, fg=self.FG, font=(F_UI, 10), wrap='word', relief='flat', padx=12, pady=8,
                    highlightthickness=1, highlightbackground=C_LINE, highlightcolor=C_LINE)
        t.pack(fill='both', expand=True, padx=12, pady=(8, 4))
        for tag, col in (('ok', self.GRN), ('warn', self.YEL), ('bad', self.RED), ('info', C_ACC), ('dim', C_SUB),
                         ('h', C_TXT)):
            t.tag_config(tag, foreground=col)
        t.tag_config('h', font=(F_UI, 11, 'bold'))
        return t

    def auto_apply(self):
        if not load_cfg().get('auto', True) or self.game_running():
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
        c = load_cfg(); c['auto'] = bool(self.v_auto.get()); save_cfg(c)

    def run_check(self, then=None):
        if getattr(self, 'check_busy', False):
            return
        try:
            dpi = int(self.e_dpi.get().strip() or 0)
        except ValueError:
            dpi = 0
        if dpi:
            c = load_cfg(); c['dpi'] = dpi; save_cfg(c)  # eskiden tüm ayar dosyasını silip sadece DPI yazıyordu
        self.check_busy = True
        self._fill(self.txt, [('Kontrol ediliyor...\n', 'dim')])

        def work():
            if not HW:
                load_hw()
            return [('GRAFİK VE SİSTEM', check_settings()), ('FARE VE KLAVYE', check_input(dpi))]

        def done(groups, err):
            self.check_busy = False
            if err:
                self._fill(self.txt, [(f'Hata: {err}\n', 'bad')]); return
            self.show_check(groups)
            if then:
                then()
        self.bg(work, done)

    def show_check(self, groups, t=None):
        main = t is None
        t = t or self.txt
        t.config(state='normal'); t.delete('1.0', 'end')
        allr = [r for _, g in groups for r in g]
        bad = sum(1 for r in allr if r[0] in ('bad', 'warn'))
        t.insert('end', f'{len(allr)} ayar kontrol edildi, {bad} tanesi önerilenden farklı.\n', 'h')
        icon = {'ok': '✔', 'warn': '⚠', 'bad': '✖', 'info': 'ℹ'}
        for title, res in groups:
            t.insert('end', f'\n— {title} —\n', 'h')
            for st in ('bad', 'warn', 'info', 'ok'):
                for s, name, cur, reco, why in (r for r in res if r[0] == st):
                    t.insert('end', f'{icon[s]} {name}: {cur}', s)
                    if s in ('bad', 'warn'):
                        t.insert('end', f'   →  öneri: {reco}', 'h')
                    t.insert('end', '\n')
                    if s != 'ok':
                        t.insert('end', f'    {why}\n', 'dim')
        t.config(state='disabled')
        if main:
            self.set_done = True

    def run_apply(self):
        self._fill(self.txt, [('Ayarlar uygulanıyor...\n', 'dim')])

        def done(msgs, err):
            if err:
                self._fill(self.txt, [(f'Uygulanamadı: {err}\n', 'bad')]); return

            def show():
                t = self.txt
                t.config(state='normal')
                t.insert('1.0', 'UYGULANDI:\n' + '\n'.join('• ' + m for m in msgs) + '\n\n', 'info')
                t.config(state='disabled')
            self.run_check(then=show)
        self.bg(apply_recommended, done)
