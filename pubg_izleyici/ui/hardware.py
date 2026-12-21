import datetime
import os
import shutil
import tkinter as tk

import psutil

from ..config import DATA
from ..hardware import LIM
from ..hwtest import cpu_test, disk_test, find_pubg_dir, load_hwtests, ram_test, save_hwtests
from ..sensors.pdh import CpuPdh
from ..sensors.sharedmem import cpu_sensor, hwinfo_cpu
from ..voice import apply_voice, check_voice
from .widgets import C_ACC, C_BAD, C_BG, C_CARD, C_LINE, C_OK, C_SUB, C_TXT, C_WARN, F_UI, Bar, hover, setl


class HardwareView:
    # ---------------- Takım sesi sekmesi ----------------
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

    # ---------------- Donanım testi sekmesi ----------------
    def build_hwtest(self):
        A = self.f_hw
        top = tk.Frame(A, bg=C_BG); top.pack(fill='x', padx=12, pady=(8, 4))

        def mk(text, kind, bg=C_CARD):
            b = hover(tk.Button(top, text=text, command=lambda: self.run_hwtest(kind), bg=bg, fg=C_TXT, relief='flat', bd=0,
                                font=(F_UI, 10, 'bold'), padx=14, pady=6, cursor='hand2', activebackground=C_LINE,
                                activeforeground=C_TXT))
            b.pack(side='left', padx=(0, 6))
            return b
        self.hw_btns = [mk('▶  Tam test (~1 dk)', 'all', '#0369a1'), mk('Sensör kontrolü', 'sensor'), mk('İşlemci', 'cpu'),
                        mk('RAM', 'ram'), mk('Disk', 'disk')]
        self.hw_state = tk.Label(A, text='Testler PUBG kapalıyken yapılır. Sensör kontrolü her zaman çalışır.',
                                 bg=C_BG, fg=C_SUB, font=(F_UI, 9), anchor='w')
        self.hw_state.pack(fill='x', padx=12)
        self.hw_bar = Bar(A, 600, 6); self.hw_bar.c.pack(anchor='w', padx=12, pady=(4, 6))
        t = self.hw_txt = tk.Text(A, bg=C_CARD, fg=C_TXT, font=(F_UI, 10), wrap='word', relief='flat', padx=12, pady=8,
                                  highlightthickness=1, highlightbackground=C_LINE, highlightcolor=C_LINE)
        t.pack(fill='both', expand=True, padx=12, pady=(0, 10))
        for tag, col in (('ok', C_OK), ('warn', C_WARN), ('bad', C_BAD), ('info', C_ACC), ('dim', C_SUB), ('h', C_TXT)):
            t.tag_config(tag, foreground=col)
        t.tag_config('h', font=(F_UI, 11, 'bold'))
        self.hw_busy = False
        rows = [('Donanım testi\n', 'h'),
                ('• Sensör kontrolü: her sensörün nereden okunduğunu ve değerinin doğru olup olmadığını gösterir.\n', 'dim'),
                ('• İşlemci: 5 sn tek çekirdek + 30 sn tüm çekirdekler tam yük. Sıcaklık ve ısıdan hız düşürme ölçülür.\n', 'dim'),
                ('• RAM: bellek hızı ve boş RAM\'in bir kısmında yaz-oku kontrolü.\n', 'dim'),
                ('• Disk: PUBG\'nin kurulu olduğu diskte 1 GB yazma/okuma ve 4K rastgele okuma (Windows önbelleği atlanır).\n', 'dim'),
                ('• Ekran kartı oyunda test edilir: Analiz → 60 sn performans testi.\n', 'dim')]
        self._fill(t, rows)

    def hw_add(self, rows):
        t = self.hw_txt
        t.config(state='normal')
        for x, tag in rows:
            t.insert('end', x, tag) if tag else t.insert('end', x)
        t.see('end')
        t.config(state='disabled')

    def sensor_rows(self):
        v = getattr(self, 'snap', None)
        if not v:
            return [('Sensörler henüz okunmadı, birkaç saniye sonra tekrar dene.\n', 'warn')]
        R = []

        def row(st, name, val, note=''):
            icon = {'ok': '✔', 'warn': '⚠', 'bad': '✖', 'info': 'ℹ'}[st]
            R.append((f'{icon} {name}: {val}\n', st))
            if note:
                R.append((f'    {note}\n', 'dim'))
        R.append(('\n— SENSÖR KONTROLÜ —\n', 'h'))
        if v['cpu_src']:
            hwi = v['cpu_src'] == 'HWiNFO'
            row('ok' if 20 <= v['cpu_t'] <= 105 else 'warn', 'İşlemci sıcaklığı',
                f"{v['cpu_t']}°C  ({'HWiNFO, CPU Tctl/Tdie' if hwi else 'Core Temp, en sıcak çekirdek'})",
                ('Açık olan HWiNFO\'dan okunuyor (AMD Software ile aynı ölçüm). İsteğe bağlı.' if hwi else
                 'Açık olan Core Temp\'ten okunuyor (çekirdek sensörü). İsteğe bağlı.')
                if 20 <= v['cpu_t'] <= 105 else 'Değer olağan dışı, kaynağı kontrol et.')
        else:
            row('bad', 'İşlemci sıcaklığı', 'okunamıyor',
                'Windows işlemci sıcaklığını hiçbir programa vermez; bunu okuyan araçlar kendi sürücülerini kurar. '
                'Program harici araç kullanmaz. Diğer tüm değerler Windows\'tan.')
        row('ok', 'İşlemci yükü', f"%{v['cpu_tot']}  ({v['load_src']})",
            'Görev Yöneticisi ile aynı sayaç.' if v['load_src'] == 'Windows sayacı' else '')
        row('ok' if v['cpu_mhz'] else 'warn', 'İşlemci hızı', f"{v['cpu_mhz']} MHz  ({v['mhz_src'] or 'yok'})" if v['cpu_mhz'] else 'okunamıyor')
        gn = v['gname'] or 'ekran kartı'
        if v['g_t']:
            row('ok' if 20 <= v['g_t'] <= 105 else 'warn', 'Ekran kartı sıcaklığı', f"{v['g_t']}°C  ({v['gt_src']}, {gn})",
                'Görev Yöneticisi ile aynı kaynak.' if 'D3DKMT' in v['gt_src'] else '')
        else:
            row('bad', 'Ekran kartı sıcaklığı', 'okunamıyor', 'Ekran kartı sürücüsünü güncelle (Windows bu değeri sürücüden alır).')
        row('ok', 'Ekran kartı yükü ve VRAM', f"%{v['g_load']} · {v['vram'] / 1024:.1f} GB  ({v['gl_src'] or 'yok'})",
            'Sadece oyunun çalıştığı kart sayılır.')
        if v['gdet_src']:
            row('ok', 'Hot spot, saat, güç', f"{v['hs']}°C · {v['clk']} MHz · {v['pwr']} W  ({v['gdet_src']})")
        else:
            row('info', 'Hot spot ve güç', 'Windows vermiyor', 'Çekirdek ve bellek saati Windows\'tan okunuyor (Görev Yöneticisi sekmesi).')
        row('ok' if v['net_n'] and v['ping'] is not None else 'warn', 'Ağ (ping)',
            f"{v['ping']} ms" if v['ping'] is not None else 'yanıt yok')
        if v['game']:
            row('ok' if v['fps'] else 'warn', 'FPS (PresentMon)', f"{v['fps']:.0f}" if v['fps'] else 'oyun açık ama kare gelmiyor',
                '' if v['fps'] else 'Programı yönetici olarak aç; oyunda bir maça ya da Eğitim Modu\'na gir.')
        else:
            row('ok' if self.pm.exe else 'bad', 'FPS (PresentMon)', 'hazır, oyun açılınca ölçer' if self.pm.exe else 'indirilemedi')
        return R

    def run_hwtest(self, kind):
        if self.hw_busy:
            return
        if kind == 'sensor':
            self.hw_add(self.sensor_rows()); return
        if self.game_running():
            setl(self.hw_state, text='PUBG açık: donanım testi oyun kapalıyken yapılır (oyun sonuçları bozar, test de oyunu).', fg=C_BAD)
            return
        self.hw_busy = True
        for b in self.hw_btns:
            b.config(state='disabled')
        steps = ['cpu', 'ram', 'disk'] if kind == 'all' else [kind]
        if kind == 'all':
            self.hw_add(self.sensor_rows())
        folder = find_pubg_dir()
        if folder and shutil.disk_usage(folder).free < (5 << 30):
            folder = None
        folder = folder or DATA
        avail = psutil.virtual_memory().available / 1048576
        cpdh = CpuPdh()  # testin kendi sayacı (ana döngüdekiyle çakışmasın)

        def sample():
            cpdh.read()
            cs = hwinfo_cpu() or cpu_sensor() or {}
            return {'T': cs.get('T', 0), 'MHz': cs.get('MHz') or cpdh.mhz()}

        def ui(fn):
            self.jobs.post(fn)

        def work():
            res = {'date': datetime.datetime.now().strftime('%d.%m.%Y %H:%M')}
            for i, st in enumerate(steps):
                name = {'cpu': 'İşlemci testi (35 sn, tam yük)', 'ram': 'RAM testi', 'disk': f'Disk testi ({folder[:2]})'}[st]
                ui(lambda name=name: setl(self.hw_state, text=f'⏳ {name} sürüyor…', fg=C_WARN))

                def prog(f, i=i):
                    ui(lambda: self.hw_bar.set((i + f) / len(steps), C_ACC))
                try:
                    if st == 'cpu':
                        res['cpu'] = cpu_test(prog, sample)
                    elif st == 'ram':
                        res['ram'] = ram_test(prog, avail)
                    else:
                        res['disk'] = disk_test(folder, prog)
                        res['disk']['drive'] = folder[:2]
                except Exception as e:
                    res[st] = {'error': str(e)}
            return res

        def done(res, err):
            self.hw_busy = False
            for b in self.hw_btns:
                b.config(state='normal')
            self.hw_bar.set(1, C_OK if not err else C_BAD)
            if err:
                setl(self.hw_state, text=f'Test hatası: {err}', fg=C_BAD); return
            h = load_hwtests()
            prev = {k: next((x[k] for x in reversed(h) if k in x and 'error' not in x[k]), None) for k in ('cpu', 'ram', 'disk')}
            h.append(res); save_hwtests(h)
            self.hw_add(self.hw_report(res, prev))
            setl(self.hw_state, text=f"✔ Test bitti ({res['date']}). Sonuçlar kaydedildi; sonraki testte karşılaştırılır.", fg=C_OK)
        self.bg(work, done)

    def hw_report(self, r, prev):
        R = []

        def row(st, name, val, note=''):
            icon = {'ok': '✔', 'warn': '⚠', 'bad': '✖', 'info': 'ℹ'}[st]
            R.append((f'{icon} {name}: {val}\n', st))
            if note:
                R.append((f'    {note}\n', 'dim'))

        def cmp(cur, old, unit=''):
            if not old:
                return ''
            d = (cur - old) / old * 100 if old else 0
            return f'   (önceki: {old:g}{unit}, {d:+.0f}%)'
        c = r.get('cpu')
        if c:
            R.append(('\n— İŞLEMCİ —\n', 'h'))
            if 'error' in c:
                row('bad', 'Test yapılamadı', c['error'])
            else:
                p = prev.get('cpu') or {}
                row('info', 'Tek çekirdek puanı', f"{c['single']}{cmp(c['single'], p.get('single'))}")
                row('info', 'Çok çekirdek puanı', f"{c['multi']}  (x{c['scale']}, {c['threads']} iş parçacığı){cmp(c['multi'], p.get('multi'))}")
                hot = LIM['hot']
                if c['t_max']:
                    st = 'bad' if c['t_max'] >= hot else ('warn' if c['t_max'] >= hot - 7 else 'ok')
                    row(st, 'Tam yükte en yüksek sıcaklık', f"{c['t_max']}°C  (boşta {c['t_idle']}°C)",
                        {'bad': f'{hot}°C sınırına dayandı. Soğutucu oturması, termal macun ve kasa hava akışını kontrol et.',
                         'warn': 'Yüksek ama sınırın altında. Yaz aylarında oyunda sınıra yaklaşabilir.', 'ok': ''}[st])
                else:
                    row('info', 'Tam yükte sıcaklık', 'ölçülemedi', 'Windows işlemci sıcaklığını vermiyor; hız düşüşü (aşağıda) yine ölçülür.')
                if c['mhz_first']:
                    st = 'bad' if c['drop'] >= 10 else ('warn' if c['drop'] >= 5 else 'ok')
                    row(st, 'Yük altında hız', f"{c['mhz_first']} → {c['mhz_last']} MHz  (düşüş %{max(0, c['drop'])})",
                        {'bad': 'İşlemci ısıdan ya da güç sınırından hız düşürüyor (throttling): oyunda FPS dalgalanır.',
                         'warn': 'Hafif hız düşüşü var.', 'ok': 'Hız düşüşü yok.'}[st])
        m = r.get('ram')
        if m:
            R.append(('\n— RAM —\n', 'h'))
            if 'error' in m:
                row('bad', 'Test yapılamadı', m['error'])
            else:
                p = prev.get('ram') or {}
                row('ok' if m['bw'] >= 12 else 'warn', 'Bellek kopyalama hızı', f"{m['bw']} GB/s{cmp(m['bw'], p.get('bw'), ' GB/s')}",
                    '' if m['bw'] >= 12 else 'Düşük: tek modül (tek kanal) ya da XMP/EXPO kapalı olabilir. Ayar Kontrolü\'nde RAM hızına bak.')
                row('ok' if not m['errors'] else 'bad', 'Yaz-oku kontrolü', f"{m['checked_mb']} MB, {m['errors']} hata",
                    'Hızlı kontrol; MemTest86 yerine geçmez.' if not m['errors'] else
                    'RAM HATASI! Oyun çökmeleri buradan olabilir. XMP/EXPO\'yu kapatıp tekrar dene, sonra MemTest86 ile test et.')
        d = r.get('disk')
        if d:
            R.append((f"\n— DİSK ({d.get('drive', '')}) —\n", 'h'))
            if 'error' in d:
                row('bad', 'Test yapılamadı', d['error'])
            else:
                p = prev.get('disk') or {}
                rd = d['read']
                st = 'ok' if rd >= 1500 else ('info' if rd >= 400 else 'bad')
                row(st, 'Sıralı okuma', f"{rd} MB/s{cmp(rd, p.get('read'), ' MB/s')}",
                    {'ok': 'NVMe SSD seviyesi.', 'info': 'SATA SSD seviyesi, PUBG için yeterli.',
                     'bad': 'HDD seviyesi: PUBG\'de harita yüklemesinde takılma olur. Oyunu SSD\'ye taşı.'}[st])
                row('ok' if d['write'] >= 300 else 'warn', 'Sıralı yazma', f"{d['write']} MB/s{cmp(d['write'], p.get('write'), ' MB/s')}")
                st = 'ok' if d['r4k'] >= 25 else ('warn' if d['r4k'] >= 5 else 'bad')
                row(st, '4K rastgele okuma', f"{d['r4k']} MB/s ({d['iops']} IOPS){cmp(d['r4k'], p.get('r4k'), ' MB/s')}",
                    {'ok': 'Oyun içi yüklemeler için iyi.', 'warn': 'Orta: dolu ya da eski SSD olabilir.',
                     'bad': 'Çok yavaş: eşya/harita yüklenirken takılma yapar.'}[st])
        return R
