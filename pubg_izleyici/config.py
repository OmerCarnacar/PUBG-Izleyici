# Sabitler, yollar ve ortak yardımcılar
import ctypes
import datetime
import glob
import os
import sys

# PUBG Canlı İzleyici - anlık FPS, takılma, sıcaklık, darboğaz ve SORUN tespiti
# Çalıştırma: python run.py
# Harici program gerekmez: yük, saat, bellek, disk, ağ ve ekran kartı sıcaklığı Windows'tan ve ekran kartı sürücüsünden okunur.

# Yüksek DPI ekranlarda (125%, 150%) yazıların bulanık görünmesini önler. Tk penceresi oluşmadan önce çağrılmalı.
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass
S = 1.0  # ekran ölçeği (96 DPI = 1.0); pencere açılınca hesaplanır


def px(v):
    return int(round(v * S))

VERSION = '1.20.1'
REPO = 'OmerCarnacar/PUBG-Izleyici'
DEV = 'Ömer Çarnaçar'
LINKEDIN = 'https://www.linkedin.com/in/omercarnacar'  # talep, öneri ve hata bildirimleri buradan
# Her sürümde en üste eklenir; program güncellenince "Yenilikler" penceresinde gösterilir.
CHANGES = [
    ('1.20.1', [
        'Düzeltildi: yayıncı taramasında eski sürümden kalan yanlış isimler artık gösterilmiyor; "Yayıncılar" ile maçlar yeniden taranır',
        'Düzeltildi: yeni biten maçlar ve bağlantı hatası yaşanan maçlar "yayıncı yok" diye kalıcı kaydedilmiyor, sonraki taramada yeniden bakılıyor',
        'Düzeltildi: bozuk bir tarama dosyası maç listesinin açılmasını engellemiyor; doğrudan çatıştığın yayıncı iki kez yazılmıyor',
        'Düzeltildi: maç sonu raporu, veri geç geldiğinde kaybolmuyor (5 kez denenir); uzun aradan sonraki ilk maçın raporu da geliyor',
        'Düzeltildi: Başlangıç sekmesinde yönetici izni verilmeyince ya da işlem başarısız olunca ✔ yerine uyarı gösteriliyor',
        'Düzeltildi: "Güncelleme alınamadı" bandı bağlantı düzelince kalkıyor; PUBG süresi her oyun açılışında baştan sayılıyor',
        'Düzeltildi: geri yükleme noktası Windows tarafından atlanırsa oluşturuldu denmiyor; kullanıcı adında kesme işareti olan bilgisayarlarda Windows ayarları çalışıyor',
    ]),
    ('1.20.0', [
        'Kararlılık: canlı ölçüm döngüsü, maç sonu koç raporu ve önerilen ayarları uygulama küçük, ayrı parçalara bölündü; davranış aynı kaldı',
        'Gerçek maçlarla ve PUBG ayar dosyasının kopyalarıyla eski ve yeni sonuçların birebir aynı olduğu doğrulandı',
        '23 yeni test: Windows optimizasyonu, Başlangıç programları, yayıncı taraması, canlı teşhis ve önerilen ayarlar (toplam 55 test)',
        'Küçük düzeltme: sensör bazı ekran kartı değerlerini vermediğinde ölçüm döngüsü artık hata vermiyor',
    ]),
    ('1.19.0', [
        'Gelişim sekmesinde son 7 günü önceki 7 günle karşılaştır, silah ve harita performansını incele.',
        'Maç Tekrarı koç raporunda iniş, çatışma, devirme ve ölüm anlarını seçerek FPS ve ağ ölçümlerini gör.',
        'Analiz sekmesinde FPS düşüşlerine eşlik eden yükleri incele ve iki 60 saniyelik testi karşılaştır.',
        'Ayar Kontrolü altında donanımına göre grafik profilleri seç, kendi ayarlarını kaydet ve geri yükle.',
    ]),
    ('1.18.0', [
        'Analiz sekmesinde İzleyici ana işleminin CPU ve RAM kullanımı görünür.',
        'Canlı kare süreleri tek seferde sıralanır. Uzun oturumlarda rapor için yalnızca sayaçlar ve en yüksek değerler tutulur.',
        'Oyun ve test kapalıyken küçültülen pencerede sensörler daha seyrek okunur. Oyun sırasında saniyelik ölçüm sürer.',
        'Oturum ve test geçmişi SQLite’a aktarılır. Eski geçmiş dosyası korunur.',
        'Arka plan işleri ortak bir kuyruktan yönetilir. Kapalı sekmelerde gereksiz çizimler azaltıldı.',
    ]),
    ('1.17.0', [
        'Kararlılık ve güvenlik: indirme hatalarında yeniden deneme, zorunlu SHA-256 ve oyun kapanınca kurulum.',
        'API anahtarı Windows kullanıcı hesabıyla korunur. Ayarlar ve geçmiş kesintilere karşı güvenli yazılır.',
        'Otomatik ayarlar yeni kurulumlarda kapalı. Son önerileri Ayarlar sekmesinden geri alabilirsin.',
        'Oturum kare istatistikleri sabit bellek kullanır. FPS ölçümü izin gerektirirse yönetici olarak aç.',
    ]),
    ('1.16.0', [
        'Yeni sekme: Başlangıç. Bilgisayar açılırken başlayan bütün programlar (kayıt defteri, başlangıç klasörü, Mağaza uygulamaları, zamanlanmış görevler) tek listede',
        'Her program için açılışa etkisi (Yüksek / Orta / Düşük), şu an kullandığı RAM ve ne olduğu; kapatılması önerilen, isteğe bağlı ve dokunulmaması gerekenler (sürücü, güvenlik, fare/kulaklık yazılımı) ayrı gösterilir',
        '"Kapat" ve "Aç" ile tek tek, "Önerilenlerin hepsini kapat" ile topluca: program silinmez, Görev Yöneticisi\'ndeki gibi sadece açılışta başlaması engellenir ve istenince geri açılır',
        'Tüm kullanıcılar için olanlar ve zamanlanmış görevler için tek bir yönetici izni istenir',
    ]),
    ('1.15.0', [
        "Yeni: Ayar Kontrolü'nde Windows optimizasyonu: telemetri, gereksiz hizmetler, reklamlar, arka plan uygulamaları, güncelleme paylaşımı, USB/PCIe/ağ kartı güç tasarrufu, hazırda bekletme ve hazır uygulamalar kontrol edilir",
        '"Windows optimizasyonu (yönetici)" düğmesi hepsini tek tıkla uygular: önce geri yükleme noktası oluşturur, PUBG\'ye Yüksek işlemci önceliği verir; VBS kapatma ayrıca sorulur',
        'Sanal ekran kartı (MuMuPlayer vb.) uyarısı: oyunla çakışıp çökmeye yol açabilir',
        'Ekran kartı sürücüsü: son 30 günde PUBG sürücüde çöktüyse güncelleme / temiz kurulum önerilir',
        'Oyuna dokunulmaz; sadece Windows ayarları değişir',
    ]),
    ('1.14.0', [
        'Yeni: derin yayıncı taraması — "Yayıncılar" artık son maçlarının hepsinde yayında olan yayıncıları da bulur, sadece seninle çatışanları değil',
        'Her yayıncı için sana en yakın geldiği mesafe ve an: yanındaydı / yakınındaydı, görünmüş olabilirsin / uzaktaydı; Twitch kaydı tam o ana açılır',
        'Mesafe sadece ikiniz de yere indikten sonra ölçülür (uçak sayılmaz); maçta yakınından geçen oyuncuların PUBG Report kayıtlarından bulunur',
        'Taranan maçlar kaydedilir: ilk tarama birkaç dakika sürer, sonra sadece yeni maçlar taranır; sonuçlar maç listesinde ilgili maçın altında da görünür',
        'Tarama düşük öncelikte çalışır, oyunu yavaşlatmaz',
    ]),
    ('1.13.0', [
        'Yayıncı karşılaşmaları artık maç bazlı: maç listesinde yayıncıyla karşılaştığın maçın hemen altında pembe satır çıkar',
        '"Yayıncılar" listesi maç maç gruplanır (tarih, harita, mod)',
        'Her karşılaşmada Twitch linki görünür; tıklayınca açılır, "Linki kopyala" ile arkadaşına gönderebilirsin',
    ]),
    ('1.12.0', [
        'Yeni: Maç Tekrarı\'nda "Yayıncılar" — seni yayında deviren ya da öldüren, ya da senin devirdiğin yayıncılar listelenir',
        'Her karşılaşmada tarih, harita, silah ve mesafe; "Videoda izle" Twitch kaydını tam o ana açar',
        "Veri PUBG Report'tan (yayıncı maçlarını resmî PUBG verisiyle eşleştirir); karşılaşmalar maçtan birkaç saat sonra görünür, Twitch kayıtları birkaç hafta sonra silinebilir",
    ]),
    ('1.11.0', [
        'Yeni: Maç Tekrarı\'nda her maçın yanında "İndir" butonu — tekrar tek bir dosya olur (harita içinde, ~2 MB), İndirilenler klasörüne kaydedilir',
        'Dosyayı arkadaşına WhatsApp, Telegram ya da Discord ile gönder; telefonda tarayıcıda (Chrome / Safari) açılır ve izlenir',
        "İndirilen tekrar PUBG'nin 14 günlük sınırından sonra da açılır; maçını kalıcı saklarsın",
        'Tekrar sayfası telefona uyarlandı: küçük ekranda başlık, düğmeler ve zaman çubuğu sığar, dokunarak yakınlaştırılır',
    ]),
    ('1.10.0', [
        'Yeni: Gelişim sekmesinde "Nasıl oynamalısın" — maçlarından çıkan aşama aşama oyun planı: iniş, yakın mesafe, konum, ilk çatışma, silahların ve oyun oturumların',
        'En üstte özet: asıl sorunun ne olduğu tek cümlede ve bu haftanın iki hedefi',
        'İniş: en çok erken öldüğün yerler ve sende iyi giden iniş yerleri; silahlar: kafa vuruşunda en iyi olduğun silahlar ve öneri',
        'Oturumlar: en iyi ve son oturumun karşılaştırması, düşüş varsa ara verme uyarısı',
        'Aynı rehber ayrıntılı raporda (gelisim.html) da var',
    ]),
    ('1.9.0', [
        'Yeni görünüm: daha modern ve renkli arayüz; her sekmenin kendi rengi var',
        'Sol menü: renkli simgeler, seçili sekme kendi renginde vurgulanır, satırın tamamı tıklanabilir',
        'Her sekmenin üstünde renkli başlık bandı ve kısa açıklama',
        'Gelişim: odak alanları numaralı ve renkli kartlar; ölçüler hedefe göre yeşil / sarı / kırmızı, ilerleme çubuklu',
        'Kartlarda renkli üst şerit, renkli butonlar, yeni koyu lacivert tema; HTML raporları (gelişim, tekrar, ısı haritası) aynı renklerde',
    ]),
    ('1.8.0', [
        'Yeni: Gelişim sekmesi (ilk sekme) — maçlarından en çok geride olduğun 3 alanı bulur, her biri için somut çalışma adımları ve haftalık hedef verir',
        'Ölçülen: isabet, kafa vuruşu, erken ölüm, ilk çatışmayı kazanma, çatışma kazanma, ilk vuruşu kimin yaptığı, verilen/alınan hasar, sıra, hasar, hayatta kalma; son 10 maç önceki maçlarla karşılaştırılır',
        'Ayrıntılı rapor: gidişat grafikleri, nasıl öldüğün (mesafe, sebep), silahların, oturum özetleri ve maç maç ilk çatışma sonucu',
        'Maçların özeti bilgisayarında saklanır: PUBG maçları 14 gün tutsa da gelişimin aylarca izlenir. Yeni maç bitince Gelişim kendiliğinden güncellenir',
        'Düzeltme: ayarlarda değişiklik yokken her açılışta PUBG ayar dosyasının yeni yedeği alınıyordu; artık sadece değişiklik olunca, en fazla 5 yedek',
        'Düzeltme: oturum raporunda ölçülemeyen sıcaklık ve VRAM 0 olarak yazılıyordu',
        'Düzeltme: kurulmuş güncellemelerin indirme dosyaları (her biri ~19 MB) siliniyor',
    ]),
    ('1.7.2', [
        'İç yapı: tek dosya (5.600 satır) 19 modüllük pakete bölündü (sensörler, PUBG API, tekrar, koç raporu, arayüz); davranış aynı',
        'Her sürümde otomatik kod denetimi (ruff); geliştirici kurulumu için pyproject.toml',
    ]),
    ('1.7.1', [
        'Düzeltme: lobideki 60 FPS sınırı artık "İşlemci darboğazı" değil "Yok, FPS limitinde" olarak gösterilir',
    ]),
    ('1.7.0', [
        'Yeni: İniş ve ölüm haritası — son 14 günün maçlarından her harita için iniş ve ölüm yerlerin, ısı katmanı, çatışma noktaları',
        'Hangi bölgeye indiğinde daha iyi sonuç aldığın: en iyi ve kaçınman gereken iniş bölgeleri (ortalama sıra, ilk 10 oranı, erken ölüm)',
        'Maç listesi: seni kim, hangi silahla öldürdü; maça tıklayınca haritada iniş yerine gider',
        'Resmî PUBG API verisi, maç bittikten sonra: oyuna dokunmaz, ban riski yok. Maçlar bir kez indirilir, sonra saniyeler içinde açılır',
    ]),
    ('1.6.0', [
        'Yeni: Görev Yöneticisi sekmesi — Performans ekranının aynısı: CPU, Bellek, her disk, Ethernet/Wi-Fi ve GPU; 60 saniyelik grafikler, mantıksal işlemci grafikleri, GPU motorları (3D, Copy, Video Encode/Decode), aynı Windows sayaçları',
        "Harici program yok: HWiNFO, Core Temp ve GPU-Z artık başlatılmıyor ve ayarlarına dokunulmuyor; her şey Windows'tan ve ekran kartı sürücüsünden okunuyor",
        "Ekran kartı çekirdek ve bellek saati artık Windows'tan (Görev Yöneticisi ile aynı kaynak)",
        'Daha az işlemci: pencere simge durumundayken ya da oyun öndeyken ekran çizilmiyor (ortalama %0.1); Görev Yöneticisi sekmesi sadece açıkken ölçüm yapıyor',
        "Ana pencere artık 'her zaman üstte' değil: tam ekran oyunun özel modunu bozmasın (mini mod üstte kalır)",
    ]),
    ('1.5.1', [
        "Düzeltme: HWiNFO kuruluyken program onu başlatamıyordu (Windows'un özel izin kuralı), Core Temp'e dönüyordu; artık HWiNFO açılıyor ve işlemci sıcaklığı AMD Software ile aynı gösteriliyor",
    ]),
    ('1.5.0', [
        'Yeni: Maç sonu koç raporu — her maçın tekrarında Rapor sekmesi: sıra, hasar, isabet, kafa vuruşu, iniş, ilk çatışma, ölüm anı ve sebebi, silah tablosu, öneriler',
        'Rapor, maçın anlarını bilgisayarının o anki performansıyla eşleştirir: ölümünden önceki 15 saniyedeki FPS, takılma ve ping; çatışmalardaki FPS; FPS grafiği',
        'Program oyun sırasında her saniyenin performansını kaydeder (15 gün saklanır)',
        "Oyun açıkken yeni maç bitince rapor kendiliğinden hazırlanır ve 'Maç raporu hazır' bandı çıkar (oyunu etkilememek için en düşük öncelikte, büyük harita indirmeden)",
    ]),
    ('1.4.0', [
        'Yeni: Maç Tekrarı sekmesi (pubg.sh benzeri) — son maçlarını haritada oynat: tüm oyuncuların hareketi, mavi bölge / beyaz çember / kırmızı bölge, atış çizgileri, öldürme ve ölüm yerleri, kare paketler',
        'Tekrar sayfası: yakınlaştırma, zaman çizelgesi (öldürme ve ölüm işaretli), 1x-80x hız, takım listesi, öldürme akışı, oyuncu takibi, kısayol tuşları',
        'Resmî PUBG haritaları; yüksek çözünürlüklü harita bir kez indirilip döşemelere bölünür, yakınlaştırınca da keskin',
        "Veriler resmî PUBG API'sinden, maç bittikten sonra: oyun sırasında hiçbir şey okunmaz, hile değildir",
    ]),
    ('1.3.1', [
        "Düzeltme: oyun içi FPS sınırı hiç uygulanmıyordu — program PUBG'nin tanımadığı bir değer yazıyordu ve oyun sınırsıza dönüyordu",
        'Kenar yumuşatma önerisi Orta (profesyonellerin çoğu; Yüksek uzaktaki hedefi bulanıklaştırır)',
        'Yeni öneri: lobi FPS sınırı 60 (lobide ekran kartı boşuna %100 çalışmasın)',
        'Yeni öneri: efekt sesi %100 (ayak ve araç sesleri bu kanalda)',
    ]),
    ('1.3.0', [
        'Yeni: Takım Sesi sekmesi — mikrofon, PUBG oyun içi ses ve Discord ayarları kontrol edilir; arka plan sesi gitmesin diye öneriler (Krisp, bas-konuş, AMD Noise Suppression, Stereo Karışımı uyarısı) ve tek tıkla uygulama',
        "İşlemci sıcaklığı artık AMD Software (Adrenalin) ve Ryzen Master ile aynı: HWiNFO'nun CPU Tctl/Tdie değeri. HWiNFO kuruluysa program onu kendisi ayarlar ve arka planda başlatır",
        "Core Temp sadece HWiNFO yoksa kullanılır (çekirdek sensörü, Tctl/Tdie'den birkaç derece düşük çıkabilir)",
    ]),
    ('1.2.0', [
        'Yeni: Donanım Testi sekmesi — sensör kontrolü, işlemci stres ve ısıdan hız düşürme testi, RAM hız ve yaz-oku kontrolü, PUBG diskinde hız testi; sonuçlar önceki testle karşılaştırılır',
        "Ekran kartı sıcaklığı, yükü ve VRAM artık Windows'tan, Görev Yöneticisi ile aynı kaynaktan ve sadece oyunun çalıştığı karttan okunuyor",
        'Düzeltme: işlemcisinde grafik birimi olan bilgisayarlarda (ör. Ryzen 7000/9000 + NVIDIA) yanlış kartın sıcaklığı/yükü gösteriliyordu',
        "İşlemci yükü ve hızı Görev Yöneticisi'nin sayacından (eskisi ~10 puan düşük gösteriyordu)",
        'İşlemci sıcaklığı için Core Temp yoksa HWiNFO da okunuyor; ikisi de yoksa indirme bağlantısı gösteriliyor',
        'Düzeltme: çok çekirdekli işlemcilerde Canlı sekmesinde yazılar üst üste biniyordu; sekme artık kaydırılabilir, uyarılar en üstte',
    ]),
    ('1.1.2', ["Düzeltme: program çöker ya da Görev Yöneticisi'nden kapatılırsa FPS ölçüm aracı (PresentMon) arka planda kalmıyor"]),
    ('1.1.1', ['Yeni modern arayüz: sol menü, sekme göstergesi, daha geniş içerik alanı',
               'Talep / öneri bildir: tek tıkla LinkedIn üzerinden geliştiriciye ulaş',
               'Güncelleme durumu sol menüde: her açılışta kontrol edilir, "Güncel" ya da indirme durumu görünür',
               'Geliştirici bilgisi eklendi']),
    ('1.1.0', ['Çok daha akıcı: arayüz her saniye ~0.25 sn donuyordu, artık ~6 ms (yaklaşık 45 kat hızlı)',
               'Ayar Kontrolü, Sistem Bilgisi ve ayar uygulama artık pencereyi dondurmuyor',
               'Program anında açılıyor (FPS aracı arka planda hazırlanıyor)',
               'Modern görünüm: koyu başlık çubuğu, yüksek DPI ekranlarda net yazılar, butonlarda vurgu',
               'Güncelleme saatte bir kontrol ediliyor, indirilen dosya SHA-256 ile doğrulanıyor',
               'Düzeltme: Türkçe karakterli kullanıcı klasörlerinde otomatik güncelleme çalışmıyordu',
               'Düzeltme: DPI yazınca kayıtlı API anahtarı ve diğer ayarlar siliniyordu',
               'Düzeltme: PUBG Hesap sekmesinde bazı hatalar hiç gösterilmiyordu',
               'Uzun oturumlarda daha az bellek kullanımı']),
    ('1.0.0', ['İlk sürüm: canlı FPS (saniyede 4 güncelleme), 1% / 0.1% düşük, takılma tespiti ve sebebi',
               'İşlemci: sıcaklık, yük, saat hızı, her çekirdeğin anlık sıcaklığı ve yükü',
               'Ekran kartı: sıcaklık, hot spot, VRAM sıcaklığı, fan, saat hızları, güç (AMD/NVIDIA sürücüsünden)',
               'Ağ: ping, dalgalanma, paket kaybı, indirme/yükleme · Disk okuma/yazma',
               'Analiz: 60 sn performans testi ve karşılaştırma, takılma kaydı, en çok kaynak kullanan programlar',
               'Ayar Kontrolü: PUBG 2026 önerileri, Windows, fare ve klavye; PUBG kapanınca otomatik uygulama',
               'PUBG Hesap: resmi API ile dereceli, sezon, tüm zamanlar ve son maçlar',
               'Mini mod, her sekmede sabit FPS şeridi, otomatik güncelleme']),
]
DIR = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.environ.get('LOCALAPPDATA') or DIR, 'PUBGIzleyici')  # exe'nin yanına hiçbir şey yazılmaz
TOOLS = DATA
STAMP = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
SEC_CSV = os.path.join(DATA, f'Saniye_{STAMP}.csv')
REPORT = os.path.join(DATA, f'Rapor_{STAMP}.txt')
GAME = 'TslGame.exe'
os.makedirs(DATA, exist_ok=True)
for _old in sorted(glob.glob(os.path.join(DATA, 'Saniye_*.csv')))[:-30] + sorted(glob.glob(os.path.join(DATA, 'Rapor_*.txt')))[:-30]:
    try:
        os.remove(_old)
    except OSError:
        pass
for _old in glob.glob(os.path.join(DATA, 'PUBG_Izleyici_*.exe*')):  # kurulmuş ya da yarım kalmış güncelleme indirmeleri
    _v = os.path.basename(_old)[len('PUBG_Izleyici_'):].split('.exe')[0]
    if _old.endswith('.part') or tuple(int(x) for x in _v.split('.') if x.isdigit()) <= tuple(int(x) for x in VERSION.split('.')):
        try:
            os.remove(_old)
        except OSError:
            pass
if getattr(sys, 'frozen', False):  # güncellemeden kalan eski exe
    try:
        os.remove(sys.executable + '.old')
    except OSError:
        pass
NOWIN = 0x08000000  # CREATE_NO_WINDOW
