import collections
import datetime
import os

from .config import REPORT, SEC_CSV
from .hardware import LIM


class Reports:
    # ---------------- Rapor ----------------
    def write_report(self):
        s, n, a = self.session, self.session.seconds, self.all_ft
        if n < 5 or len(a) < 100:
            with open(REPORT, 'w', encoding='utf-8-sig') as f:
                f.write('Yeterli veri yok (en az birkaç saniye oyun içinde ölçülmeli).\n')
            return
        o = [f'PUBG İzleyici Raporu - {datetime.datetime.now():%d.%m.%Y %H:%M}']
        avg = len(a) / (a.total / 1000)
        o.append(f'Süre: {n} sn | Ortalama FPS: {avg:.0f} | 1% düşük: {1000 / a.percentile(0.99):.0f} | '
                 f'0.1% düşük: {1000 / a.percentile(0.999):.0f} | Takılma: {self.stut}')
        mx = s.peaks.__getitem__
        hi = [f'{name} {v}°C' for name, v in (('CPU', mx('CPUSic')), ('GPU', mx('GPUSic')), ('Hot spot', mx('HotSpot'))) if v]
        if mx('VRAM'):
            hi.append(f"VRAM {mx('VRAM') / 1024:.1f} GB")
        o.append('En yüksek: ' + (' | '.join(hi) if hi else 'sıcaklık ve VRAM ölçülemedi'))  # ölçülmeyen değer 0 diye yazılmasın
        pc = s.percent
        o.append(f"Darboğaz dağılımı: GPU %{pc('GPU')} | İşlemci/oyun motoru %{pc('CPU')} | "
                 f"FPS limitinde %{pc('Limit')} | Karışık %{pc('Karışık')}")
        o.append('')

        issues = []
        hot = pc('hot')
        if hot:
            issues.append((hot * 2, f"İşlemci zamanın %{hot}'inde {LIM['hot']}°C ve üstündeydi. İşlemci ısınınca hızını düşürüyor, FPS de düşüyor. "
                                    "Çözüm: soğutucunun oturmasını ve macunu kontrol et, BIOS'ta PBO Thermal Limit'i 85 yap."))
        ghot = pc('gpu_hot')
        if ghot:
            issues.append((ghot * 2, f"Ekran kartı zamanın %{ghot}'inde çok sıcaktı (hot spot ≥100°C ya da GPU ≥85°C). "
                                     "Kasanın hava akışını ve fan eğrisini kontrol et."))
        vf = pc('vram')
        if vf:
            issues.append((vf * 2, f"Ekran kartı belleği zamanın %{vf}'inde doluydu. Doku kalitesini bir kademe düşür."))
        rl = pc('ram')
        if rl:
            issues.append((rl * 2, f"RAM zamanın %{rl}'inde doluydu. Arka plandaki programları kapat."))
        if self.stut:
            sh = s.stall_percent('hot')
            sc = s.stall_percent('core')
            sv = s.stall_percent('vram')
            per_min = round(self.stut / (n / 60), 1)
            if sh >= 50:
                cause = f"Takılmaların %{sh}'i işlemci {LIM['hot']}°C'nin üstündeyken oldu, yani asıl sebep işlemcinin ısınması."
            elif sc >= 50:
                cause = (f"Takılmaların %{sc}'inde bir işlemci çekirdeği %95'in üstünde doluydu. Sebep arka planda çalışan bir program "
                         "ya da oyunun ana iş parçacığı. Takılma anında Görev Yöneticisi'ne bak.")
            elif sv >= 50:
                cause = f"Takılmaların %{sv}'i VRAM doluyken oldu. Doku kalitesini düşür."
            else:
                cause = ('Takılma anlarında sıcaklık, işlemci ve bellek normaldi. Bunlar oyunun anlık yüklemesi '
                         '(harita/eşya akışı, shader derleme) ya da sürücüden geliyor. Diskte veya donanımda sorun yok.')
            sev = 60 if per_min >= 3 else (30 if per_min >= 1 else 10)
            issues.append((sev, f'Takılma: toplam {self.stut}, dakikada {per_min}. {cause}'))
        nl = pc('network')
        if nl:
            issues.append((nl * 2, f"Ağ zamanın %{nl}'inde sorunluydu (paket kaybı ya da ping sıçraması). Ortalama ping "
                                   f"{round(s.ping_sum / s.ping_count) if s.ping_count else '?'} ms. Wi-Fi yerine kablo kullan, arka plandaki indirmeleri durdur."))
        cb = pc('CPU')
        if cb >= 40:
            issues.append((cb / 2, f"FPS'yi zamanın %{cb}'inde işlemci/oyun motoru sınırladı, ekran kartı boşta bekledi. PUBG'de sık görülür. "
                                   "Görüş Mesafesi'ni Orta ya da Düşük yap; işlemci ısınıyorsa önce onu çöz."))
        gbp = pc('GPU')
        if gbp >= 40:
            issues.append((gbp / 3, f"Ekran kartı zamanın %{gbp}'inde tam yükteydi. Daha fazla FPS istiyorsan Gölgeler, Efektler ve Yeşillik ayarlarını düşür."))

        if not issues:
            o.append('SONUÇ: Belirgin bir sorun yok. FPS ve sıcaklıklar normal.')
        else:
            issues.sort(key=lambda t: t[0], reverse=True)
            o.append('ANA SORUN: ' + issues[0][1])
            if len(issues) > 1:
                o += ['', 'Diğer bulgular:'] + ['- ' + t for _, t in issues[1:]]
        if not mx('CPUSic'):
            o += ['', 'Not: İşlemci sıcaklığı ölçülmedi (Windows bu değeri vermez).']
        if not mx('GPUSic'):
            o.append('Not: Ekran kartı sıcaklığı okunamadı (sürücü bu değeri vermiyor).')
        if self.events:
            cz = collections.Counter(e['why'].split(' (')[0].split(':')[0] for e in self.events)
            o += ['', 'Takılma sebepleri (kayıttan):'] + [f'- {k}: {v} kez' for k, v in cz.most_common()]
        o += ['', f'Saniyelik veri: {SEC_CSV}']
        with open(REPORT, 'w', encoding='utf-8-sig') as f:
            f.write('\n'.join(o) + '\n')

    def open_report(self):
        self.write_report()
        os.startfile(REPORT)
