"""Sistem Bilgisi sekmesi: App sınıfına karışım (mixin) olarak eklenir."""
import datetime
import os
import tkinter as tk
from ..config import DATA
from ..sensors.sharedmem import cpu_sensor, gpu_sensor
from ..hardware import LIM, load_hw


class SysInfoTab:
    def build_info_tab(self):
        self.itxt = self.tab_textbox(self.f_info)
        ib = tk.Frame(self.f_info, bg=self.BG); ib.pack(fill='x', padx=12, pady=(0, 8))
        self.tab_btn(ib, '↻  Yenile', self.run_info).pack(side='left')
        self.tab_btn(ib, '⤓  Dosyaya kaydet', self.save_info).pack(side='right')

    def run_info(self, then=None):
        if getattr(self, 'info_busy', False):
            return
        self.info_busy = True
        self._fill(self.itxt, [('Donanım okunuyor (birkaç saniye)...\n', 'dim')])

        def done(lines, err):
            self.info_busy = False
            if err:
                self._fill(self.itxt, [(f'Hata: {err}\n', 'bad')]); return
            self._fill(self.itxt, lines)
            self.info_lines = lines
            self.info_done = True
            if then:
                then()
        self.bg(self.info_lines_build, done)

    def info_lines_build(self):
        h = load_hw(force=self.info_done)  # ilk açılışta hazır bilgi, "Yenile"de baştan okunur
        lines = []  # (metin, etiket)

        def H(x): lines.append((f'\n{x}\n', 'h'))

        def L(x, tag=None): lines.append((x + '\n', tag))

        c = h.get('cpu') or {}
        H('İŞLEMCİ')
        L(f"{c.get('name', '?')}")
        L(f"{c.get('cores', '?')} çekirdek / {c.get('threads', '?')} iş parçacığı, temel hız {c.get('mhz', '?')} MHz", 'dim')
        cs = cpu_sensor()
        if cs:
            L(f"Şu an: {cs['T']}°C, {cs['MHz']} MHz (sıcaklık sınırı {cs['TJ']}°C)", 'dim')
        H('EKRAN KARTI')
        for g in h.get('gpus') or []:
            L(f"{g['name']}  —  {g['vram'] / 1024:.0f} GB VRAM" if g['vram'] else g['name'])
            L(f"Sürücü {g['driver']}  {g['date']}", 'dim')
        gs = gpu_sensor()
        if gs:
            L(f"Şu an: {gs['T']}°C, hot spot {gs['HS']}°C, yük %{gs['Load']}, {gs['Pwr']} W", 'dim')
        H('RAM')
        rams = h.get('ram') or []
        ddr = {34: 'DDR5', 26: 'DDR4', 24: 'DDR3'}.get(rams[0].get('type') if rams else 0, '')
        L(f"Toplam {h.get('ram_gb', '?')} GB {ddr}, {len(rams)} modül")
        for m in rams:
            L(f"{m.get('slot', '')}: {m.get('gb')} GB, çalışan hız {m.get('conf')} MT/s (modül {m.get('speed')})  {m.get('maker', '')} {m.get('part', '')}", 'dim')
        b = h.get('board') or {}
        H('ANAKART')
        L(f"{b.get('maker', '')} {b.get('model', '')}")
        L(f"BIOS {b.get('bios', '')}  ({b.get('biosdate', '')})", 'dim')
        H('DİSKLER')
        for d in h.get('disks') or []:
            L(f"{d['name']}  —  {d['gb']} GB  {d['bus']} {d['type']}  ({d['health']})")
        H('EKRANLAR')
        for d in h.get('disp') or []:
            tag = 'bad' if d['max'] and d['hz'] < d['max'] else None
            L(f"{d['name']}{'  (ana ekran)' if d['primary'] else ''}: {d['w']}x{d['h']} @ {d['hz']} Hz  (en fazla {d['max']} Hz)", tag)
        if h.get('mon'):
            L('Monitörler: ' + ', '.join(x for x in h['mon'] if x), 'dim')
        o = h.get('os') or {}
        H('WINDOWS')
        L(f"{o.get('name', '')} {o.get('ver', '')}  (derleme {o.get('build', '')}.{o.get('ubr', '')})")

        # PUBG için değerlendirme
        H('PUBG İÇİN DEĞERLENDİRME')
        th = c.get('threads') or 0
        nm = (c.get('name') or '').upper()
        if 'X3D' in nm:
            L('✔ İşlemci: çok güçlü. X3D işlemciler PUBG için en iyi seçeneklerden.', 'ok')
        elif th >= 12:
            L('✔ İşlemci: güçlü.', 'ok')
        elif th >= 8:
            L('⚠ İşlemci: yeterli. Yoğun çatışmalarda FPS düşebilir, Görüş Mesafesi Orta ya da Düşük olsun.', 'warn')
        else:
            L('✖ İşlemci: zayıf. FPS\'yi işlemci sınırlar. Görüş Mesafesi ve Efektler Çok Düşük olsun.', 'bad')
        v = max([g['vram'] for g in h.get('gpus') or []] or [0]) / 1024
        if v >= 12:
            L(f'✔ Ekran kartı belleği: {v:.0f} GB, çok iyi. Doku Ultra olabilir.', 'ok')
        elif v >= 8:
            L(f'✔ Ekran kartı belleği: {v:.0f} GB, iyi. Doku Yüksek olabilir.', 'ok')
        elif v >= 6:
            L(f'⚠ Ekran kartı belleği: {v:.0f} GB. Doku Orta olsun.', 'warn')
        elif v:
            L(f'✖ Ekran kartı belleği: {v:.0f} GB, az. Doku Düşük olsun.', 'bad')
        rg = h.get('ram_gb') or 0
        if rg >= 32:
            L(f'✔ RAM: {rg} GB, çok iyi. "Haritayı önceden yükle" açık olsun.', 'ok')
        elif rg >= 16:
            L(f'✔ RAM: {rg} GB, yeterli. Arka plan programlarını kapat.', 'ok')
        else:
            L(f'✖ RAM: {rg} GB, az. PUBG için en az 16 GB önerilir.', 'bad')
        if len(rams) == 1:
            L('✖ Tek RAM modülü: tek kanal çalışıyor, FPS belirgin düşer. İkinci modül ekle.', 'bad')
        if LIM['hz']:
            L(f"ℹ Ana ekran {LIM['hz']} Hz. Oyunda FPS sınırını {LIM['cap']} yap (FreeSync/G-Sync açıksa).", None)
        if not any('SSD' in (d.get('type') or '') or 'NVMe' in (d.get('bus') or '') for d in h.get('disks') or []):
            L('⚠ SSD bulunamadı. PUBG HDD\'de yüklemede ve harita akışında takılır.', 'warn')
        L('\nTüm değerler Windows\'tan ve ekran kartı sürücüsünden okunur; harici program gerekmez.', 'dim')
        return lines

    def save_info(self):
        if not getattr(self, 'info_lines', None):
            self.run_info(then=self.save_info); return
        pth = os.path.join(DATA, f'PC_Bilgisi_{datetime.datetime.now():%Y%m%d_%H%M%S}.txt')
        with open(pth, 'w', encoding='utf-8-sig') as f:
            f.write(''.join(x for x, _ in self.info_lines))
        os.startfile(pth)
