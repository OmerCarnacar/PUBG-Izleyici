"""Takım Sesi sekmesi: App sınıfına karışım (mixin) olarak eklenir."""
import os
import tkinter as tk
from ..voice import apply_voice, check_voice
from .widgets import C_ACC, C_BAD, C_BG, C_CARD, C_LINE, C_OK, C_SUB, C_TXT, C_WARN, F_UI, hover


class VoiceTab:
    def build_voice(self):
        A = self.f_vc
        self.vc_done = False
        tk.Label(A, text='Takım iletişimi: arka plan sesi gitmesin, Discord kalitesinde konuş', bg=C_BG, fg=C_TXT,
                 font=(F_UI, 12, 'bold'), anchor='w').pack(fill='x', padx=12, pady=(10, 0))
        tk.Label(A, text='Mikrofon, PUBG oyun içi ses ve Discord ayarları kontrol edilir. Sorunlu olanlar en üstte.',
                 bg=C_BG, fg=C_SUB, font=(F_UI, 9), anchor='w').pack(fill='x', padx=12, pady=(0, 4))
        t = self.vtxt = tk.Text(A, bg=C_CARD, fg=C_TXT, font=(F_UI, 10), wrap='word', relief='flat', padx=12, pady=8,
                                highlightthickness=1, highlightbackground=C_LINE, highlightcolor=C_LINE)
        t.pack(fill='both', expand=True, padx=12, pady=(4, 4))
        for tag, col in (('ok', C_OK), ('warn', C_WARN), ('bad', C_BAD), ('info', C_ACC), ('dim', C_SUB), ('h', C_TXT)):
            t.tag_config(tag, foreground=col)
        t.tag_config('h', font=(F_UI, 11, 'bold'))
        bb = tk.Frame(A, bg=C_BG); bb.pack(fill='x', padx=12, pady=(0, 8))
        mk = lambda txt, cmd, bg=C_CARD: hover(tk.Button(bb, text=txt, command=cmd, bg=bg, fg=C_TXT, relief='flat', bd=0,
                                                         font=(F_UI, 10, 'bold'), padx=14, pady=6, cursor='hand2',
                                                         activebackground=C_LINE, activeforeground=C_TXT))
        mk('↻  Tekrar kontrol et', self.run_voice).pack(side='left')
        mk('⚙  Windows ses ayarları', lambda: os.startfile('ms-settings:sound')).pack(side='left', padx=6)
        mk('✔  Önerilenleri uygula', self.apply_voice_ui, '#047857').pack(side='right')

    def run_voice(self, then=None):
        if getattr(self, 'vc_busy', False):
            return
        self.vc_busy = True
        self._fill(self.vtxt, [('Kontrol ediliyor...\n', 'dim')])

        def work():
            rows = check_voice()
            pub = [r for r in rows if r[1].startswith('PUBG')]
            dis = [r for r in rows if r[1].startswith('Discord')]
            mic = [r for r in rows if r not in pub and r not in dis]
            return [('MİKROFON (WINDOWS)', mic), ('PUBG OYUN İÇİ SES', pub), ('DISCORD', dis)]

        def done(groups, err):
            self.vc_busy = False
            if err:
                self._fill(self.vtxt, [(f'Hata: {err}\n', 'bad')]); return
            self.show_check([g for g in groups if g[1]], self.vtxt)
            self.vc_done = True
            if then:
                then()
        self.bg(work, done)

    def apply_voice_ui(self):
        def done(msgs, err):
            if err:
                self._fill(self.vtxt, [(f'Uygulanamadı: {err}\n', 'bad')]); return

            def show():
                t = self.vtxt
                t.config(state='normal')
                t.insert('1.0', 'UYGULANDI:\n' + '\n'.join('• ' + m for m in msgs) + '\n\n', 'info')
                t.config(state='disabled')
            self.run_voice(then=show)
        self.bg(apply_voice, done)
