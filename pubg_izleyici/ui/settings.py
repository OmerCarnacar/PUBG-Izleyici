import datetime
import os
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from .. import profiles

from ..config import DATA, px
from ..hardware import HW, LIM, apply_recommended, check_input, check_settings, load_cfg, load_hw, save_cfg
from ..recovery import restore
from ..sensors.sharedmem import cpu_sensor, gpu_sensor
from ..startup import list_startup, set_startup
from ..winopt import apply_windows, check_windows
from .widgets import C_ACC, C_BAD, C_BG, C_CARD, C_LINE, C_OK, C_SUB, C_TXT, C_WARN, F_UI, cbtn, mix, scroll_area, setl, style_window


def startup_note(msgs, err):
    """Başlangıç değişikliğinin sonucu (metin, renk): başarısız olanlar önce yazılır ve ✔ ile gösterilmez."""
    if err:
        return f'Hata: {err}', C_BAD
    bad = [m for m in msgs if not m.endswith((' açıldı', ' kapatıldı'))]
    ordered = bad + [m for m in msgs if m not in bad]
    return ('⚠ ' if bad else '✔ ') + ' · '.join(ordered[:6]) + (' …' if len(ordered) > 6 else ''), C_WARN if bad else C_OK


class SettingsView:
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
            return [('GRAFİK VE SİSTEM', check_settings()), ('WINDOWS OPTİMİZASYONU', check_windows()), ('FARE VE KLAVYE', check_input(dpi))]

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

    def build_startup(self):
        A = self.f_st
        top = tk.Frame(A, bg=C_BG); top.pack(fill='x', padx=12, pady=(8, 0))
        tk.Label(top, text='Bilgisayar açılırken kendiliğinden başlayan programlar. Kapatmak programı silmez, sadece açılışta başlamasını '
                 'engeller; istediğinde "Aç" ile geri alırsın (Görev Yöneticisi\'ndeki Başlangıç ile aynı).',
                 bg=C_BG, fg=C_SUB, font=(F_UI, 9), anchor='w', justify='left', wraplength=1100).pack(fill='x')
        bb = tk.Frame(A, bg=C_BG); bb.pack(fill='x', padx=12, pady=(6, 0))
        cbtn(bb, '✔  Önerilenlerin hepsini kapat', self.st_off_all, C_OK).pack(side='left')
        cbtn(bb, '↻  Yenile', self.st_load, C_ACC, solid=False).pack(side='left', padx=(6, 0))
        self.st_state = tk.Label(A, text='', bg=C_BG, fg=C_SUB, font=(F_UI, 10, 'bold'), anchor='w')
        self.st_state.pack(fill='x', padx=12, pady=(6, 2))
        outer, self.st_list = scroll_area(A)
        outer.pack(fill='both', expand=True, padx=12, pady=(0, 10))
        self.st_items, self.st_busy = [], False

    def st_load(self, note=None):
        """Listeyi yeniler. note: (metin, renk) verilirse liste gelince özet yerine o gösterilir."""
        if self.st_busy:
            return
        self.st_busy = True
        setl(self.st_state, text='⏳ Başlangıç programları okunuyor…', fg=C_SUB)

        def done(items, err):
            self.st_busy = False
            if err:
                setl(self.st_state, text=f'Okunamadı: {err}', fg=C_BAD); return
            self.st_done = True
            self.st_items = items
            self.st_render()
            if note:
                setl(self.st_state, text=note[0], fg=note[1])
        self.bg(list_startup, done)

    def st_render(self):
        for w in self.st_list.winfo_children():
            w.destroy()
        items = self.st_items
        on = [x for x in items if x['on']]
        rec = [x for x in on if x['adv'] == 'kapat']
        ram = sum(x['ram'] for x in rec)
        setl(self.st_state, text=f"{len(on)} program açılışta başlıyor · {len(rec)} tanesinin kapatılması öneriliyor"
             + (f' (şu an ~{ram} MB RAM kullanıyorlar)' if ram else '') if rec else
             f'{len(on)} program açılışta başlıyor · kapatılması önerilen yok, açılış temiz ✔', fg=C_WARN if rec else C_OK)
        groups = (('Kapatılması önerilen: açılışı yavaşlatıyor, gerekince elle açarsın', C_WARN, [x for x in on if x['adv'] == 'kapat']),
                  ('İsteğe bağlı', C_ACC, [x for x in on if x['adv'] == 'iste']),
                  ('Dokunma: sürücü, güvenlik, fare ve kulaklık yazılımları', C_OK, [x for x in on if x['adv'] == 'dokunma']),
                  ('Kapalı olanlar', C_SUB, [x for x in items if not x['on']]))
        for title, col, rows in groups:
            if not rows:
                continue
            tk.Label(self.st_list, text=f'{title}  ({len(rows)})', bg=C_BG, fg=col, font=(F_UI, 10, 'bold'), anchor='w').pack(
                fill='x', pady=(10, 2))
            for it in rows:
                self.st_row(it, col)

    def st_row(self, it, col):
        f = tk.Frame(self.st_list, bg=C_CARD, highlightthickness=1, highlightbackground=C_LINE); f.pack(fill='x', pady=2)
        tk.Frame(f, bg=col if it['on'] else C_LINE, width=px(4)).pack(side='left', fill='y')
        info = tk.Frame(f, bg=C_CARD); info.pack(side='left', fill='x', expand=True, padx=10, pady=5)
        head = tk.Frame(info, bg=C_CARD); head.pack(fill='x')
        tk.Label(head, text=it['name'], bg=C_CARD, fg=C_TXT if it['on'] else C_SUB, font=(F_UI, 10, 'bold')).pack(side='left')
        imp = 'Düşük' if it['type'] == 'Otomatik güncelleme' else it['impact']
        ic = {'Yüksek': C_BAD, 'Orta': C_WARN, 'Düşük': C_OK}[imp]
        tk.Label(head, text=f' açılışa etkisi: {imp} ', bg=mix(C_CARD, ic, 0.2), fg=ic, font=(F_UI, 8, 'bold')).pack(side='left', padx=8)
        if it['ram'] and it['on']:
            tk.Label(head, text=f"şu an {it['ram']} MB RAM", bg=C_CARD, fg=C_SUB, font=(F_UI, 8)).pack(side='left')
        tk.Label(info, text=f"{it['type']} · {it['why']}", bg=C_CARD, fg=C_SUB, font=(F_UI, 9), anchor='w', justify='left',
                 wraplength=900).pack(fill='x')
        tk.Label(info, text=f"{it['scope']}{' · yönetici izni ister' if it['admin'] else ''} · {it['cmd'][:140]}", bg=C_CARD,
                 fg=mix(C_SUB, C_CARD, 0.35), font=(F_UI, 8), anchor='w').pack(fill='x')
        if it['on']:
            cbtn(f, '⏻  Kapat', lambda i=it: self.st_set([(i, False)]), C_BAD if it['adv'] == 'kapat' else C_SUB,
                 solid=it['adv'] == 'kapat').pack(side='right', padx=10)
        else:
            cbtn(f, '↺  Aç', lambda i=it: self.st_set([(i, True)]), C_OK, solid=False).pack(side='right', padx=10)

    def st_off_all(self):
        rec = [x for x in self.st_items if x['on'] and x['adv'] == 'kapat']
        if not rec:
            setl(self.st_state, text='Kapatılması önerilen program yok ✔', fg=C_OK); return
        names = '\n'.join('• ' + x['name'] for x in rec)
        if messagebox.askyesno('Başlangıç', f'Bu {len(rec)} program açılışta başlamayacak (silinmez, istediğinde geri açılır):\n\n{names}'
                               + ('\n\nBazıları için yönetici izni (UAC) istenecek.' if any(x['admin'] for x in rec) else ''),
                               parent=self.root):
            self.st_set([(x, False) for x in rec])

    def st_set(self, changes):
        if self.st_busy:
            return
        self.st_busy = True
        setl(self.st_state, text='⏳ Uygulanıyor…' + (' Yönetici izni penceresini onayla.' if any(i['admin'] for i, _ in changes) else ''),
             fg=C_SUB)

        def done(msgs, err):
            self.st_busy = False
            self.st_load(note=startup_note(msgs, err))
        self.bg(lambda: set_startup(changes), done)

    def run_winopt(self):
        if not messagebox.askyesno('Windows optimizasyonu', 'Şunlar yapılacak (önce geri yükleme noktası oluşturulur):\n\n'
                                   '• Telemetri ve gereksiz hizmetler (harita, faks, konum, demo…) kapatılır\n'
                                   '• Reklam kimliği ve Başlat önerileri kapatılır\n'
                                   '• Mağaza uygulamaları arka planda çalışmaz, güncelleme paylaşımı kapanır\n'
                                   '• PUBG işlemci önceliği Yüksek olur\n'
                                   '• USB askıya alma, PCIe ve ağ kartı güç tasarrufu kapanır\n'
                                   '• Hazırda bekletme kapanır (C:\'de yer açılır)\n'
                                   '• Haberler, Hava Durumu, Solitaire, Clipchamp gibi hazır uygulamalar kaldırılır\n\n'
                                   'Oyuna dokunulmaz. Yönetici izni (UAC) istenecek. Devam edilsin mi?', parent=self.root):
            return
        vbs = str(HW.get('vbs')) == '2' and messagebox.askyesno(
            'Bellek bütünlüğü (VBS)', 'VBS açık. Kapatmak oyunda %3-8 FPS kazandırır ama güvenliği bir miktar azaltır; '
            'sanal makine ya da bazı emülatörler buna ihtiyaç duyabilir.\n\nVBS de kapatılsın mı?', parent=self.root)
        self._fill(self.txt, [('Windows ayarları uygulanıyor, yönetici izni penceresini onayla...\n', 'dim')])

        def done(msgs, err):
            if err:
                self._fill(self.txt, [(f'Uygulanamadı: {err}\n', 'bad')]); return

            def show():
                t = self.txt
                t.config(state='normal')
                t.insert('1.0', 'WINDOWS:\n' + '\n'.join('• ' + m for m in msgs) + '\n\n', 'info')
                t.config(state='disabled')
            self.run_check(then=show)
        self.bg(lambda: apply_windows(vbs), done)

    def restore_settings(self):
        if not messagebox.askyesno('Ayarları geri al', 'Son öneri veya profil uygulamasının değiştirdiği Windows değerleri ve değiştiyse PUBG ayar dosyasının tamamı geri yüklenecek. Sonraki düzenlemeler kaybolabilir. Devam edilsin mi?'):
            return
        self.v_auto.set(0)
        if not self.toggle_auto():
            return

        def done(_, err):
            if err:
                messagebox.showerror('Geri al', str(err))
            else:
                messagebox.showinfo('Geri al', 'Ayarlar geri yüklendi. Bazı ayarlar için yeniden başlatma gerekebilir.')
                self.run_check()
        self.bg(restore, done)

    def run_apply(self):
        if not messagebox.askyesno('Önerileri uygula', 'PUBG grafikleri, Windows oyun ve kayıt ayarları, güç planı, fare, klavye ve erişilebilirlik kısayolları değişebilir. Devam edilsin mi?'):
            return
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

    def open_profiles(self):
        try:
            original = profiles.current()
            saved = profiles.saved()
        except (ValueError, OSError) as exc:
            messagebox.showerror('Donanım profilleri', str(exc))
            return
        if not HW:
            messagebox.showinfo('Donanım profilleri', 'Donanım bilgileri henüz yükleniyor. Birkaç saniye sonra tekrar dene.')
            return
        win = tk.Toplevel(self.root)
        win.title('Donanım profilleri')
        win.configure(bg=C_BG)
        win.transient(self.root)
        style_window(win)
        win.grab_set()
        hw = HW.copy()
        machine = profiles.machine(hw)
        choices = {k: dict(values=v, hardware=machine) for k, v in profiles.presets(hw).items()}
        choices.update({'Kayıt · ' + k: v for k, v in saved.items()})

        def label(text, color=C_TXT):
            widget = tk.Label(win, text=text, bg=C_BG, fg=color, font=(F_UI, 10), wraplength=px(630), justify='left', anchor='w')
            widget.pack(fill='x', padx=18, pady=6)
            return widget

        label('Donanım profilleri   /   ' + machine, C_ACC)
        label('Dengeli ve Performans profilleri ekran kartı belleğine göre hazırlanır. Kendi profilin için diskteki mevcut PUBG grafik ayarlarını kaydedebilirsin.', C_SUB)
        combo = ttk.Combobox(win, values=list(choices), state='readonly', font=(F_UI, 11))
        combo.pack(fill='x', padx=18, pady=8)
        source = label('', C_SUB)
        preview = label('')
        preview.configure(bg=C_CARD, padx=12, pady=10)
        label('Sadece listelenen kalite ayarları değişir. Ayar Kontrolü → Geri al son işlemi geri yükler.' +
              (' Otomatik öneriler açık. Oyun kapanınca profilin üzerine yazılabilir.' if self.v_auto.get() else ''), C_WARN)
        bar = tk.Frame(win, bg=C_BG)
        bar.pack(fill='x', padx=18, pady=14)

        def show(_=None):
            item = choices[combo.get()]
            source.config(text='Profil donanımı · ' + str(item.get('hardware', '—')))
            diff = profiles.changes(original, item['values'])
            preview.config(text='\n'.join(diff) or 'Mevcut ayarlarla fark yok.')
            apply_btn.config(state='normal' if diff else 'disabled')

        def save():
            name = simpledialog.askstring('Profil kaydet', 'Profil adı', parent=win)
            name = (name or '').strip()
            if not name:
                return
            if len(name) > 48 or not name.isprintable():
                messagebox.showerror('Profil adı', 'En fazla 48 yazdırılabilir karakter kullan.', parent=win)
                return
            key = 'Kayıt · ' + name
            if key in choices and not messagebox.askyesno('Profili güncelle', 'Kayıtlı profil değiştirilsin mi?', parent=win):
                return
            try:
                profiles.save(name, hw, original)
            except (ValueError, OSError) as exc:
                messagebox.showerror('Profil kaydedilemedi', str(exc), parent=win)
                return
            choices[key] = dict(hardware=machine, values=original)
            combo.configure(values=list(choices))
            combo.set(key)
            show()

        def apply():
            item = choices[combo.get()]
            warn = 'Profil başka bir donanımda kaydedilmiş.\n' if item.get('hardware') != machine else ''
            if not messagebox.askyesno('Grafik profilini uygula', warn + 'Gösterilen değişiklikler yedek alınarak uygulansın mı?', parent=win):
                return
            win.destroy()

            def done(_, err):
                if err:
                    messagebox.showerror('Profil uygulanamadı', str(err))
                else:
                    self.run_check()
                    messagebox.showinfo('Profil uygulandı', 'Sonucu karşılaştırmak için aynı sahnede 60 saniyelik testi tekrarla.')
            self.bg(lambda: profiles.apply_profile(item['values'], original), done)

        cbtn(bar, 'Mevcut ayarları kaydet', save, C_ACC, solid=False).pack(side='left')
        apply_btn = cbtn(bar, 'Profili uygula', apply, C_ACC)
        apply_btn.pack(side='right')
        combo.bind('<<ComboboxSelected>>', show)
        combo.current(0)
        show()
