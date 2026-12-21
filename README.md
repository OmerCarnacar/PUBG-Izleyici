# PUBG İzleyici

PUBG'de daha iyi oynaman için: maçlarından zayıf yönlerini bulan gelişim koçu, canlı performans izleme, ayar optimizasyonu, maç tekrarı ve koç raporu. Tek dosya, taşınabilir (`PUBG_Izleyici.exe`), harici program gerekmez.

**İndir:** [Son sürüm](../../releases/latest)

- **Gelişim:** maçlarından en çok geride olduğun 3 alan, çalışma adımları ve haftalık hedef; isabet, kafa vuruşu, erken ölüm, ilk çatışma, çatışma kazanma, verilen/alınan hasar; ayrıntılı rapor (gidişat, ölüm sebepleri, silahlar, oturumlar)
- Canlı FPS, 1% / 0.1% düşük, takılma tespiti ve sebebi (darboğaz: işlemci / ekran kartı / FPS limiti)
- İşlemci (çekirdek bazında) ve ekran kartı yük, saat, VRAM, sıcaklık; hepsi Windows'tan ve ekran kartı sürücüsünden
- Görev Yöneticisi sekmesi: Performans ekranının aynısı, aynı Windows sayaçları
- Ağ (ping, dalgalanma, kayıp) ve disk
- Donanım testi: işlemci stres ve ısıdan hız düşürme, RAM, PUBG diski
- PUBG ayar önerileri (global forumlardan derlenmiş) ve oyun kapanınca otomatik uygulama
- Takım Sesi: mikrofon, PUBG ve Discord ayar kontrolü
- Maç Tekrarı (pubg.sh benzeri), maç sonu koç raporu, iniş ve ölüm ısı haritası (resmî PUBG API, maç bittikten sonra)
- Tekrarı tek dosya olarak indir: arkadaşına gönder, telefonda izlenir
- Yayıncı karşılaşmaları: seni yayında gören yayıncılar ve Twitch kaydında o an ([PUBG Report](https://pubg.report))
- PUBG hesap istatistikleri, otomatik güncelleme

FPS ölçümü: [Intel PresentMon](https://github.com/GameTechDev/PresentMon) (MIT).

## Kaynak yapısı
```
run.py                     giriş noktası (python run.py); PyInstaller de bunu derler
pubg_izleyici/
  config.py                VERSION, CHANGES, yollar (DATA), ekran ölçeği
  app.py                   ana pencere ve uygulama yaşam döngüsü
  monitor.py  reports.py    ölçüm döngüsü ve oturum raporları
  jobs.py                  arka plan işleri ve arayüz sonuç kuyruğu
  history.py  storage.py    SQLite geçmişi, dosya yazma ve anahtar koruması
  recovery.py  profiles.py  ayarları yedekleme, geri alma ve donanım profilleri
  hardware.py              donanım bilgisi, ayar kontrolü ve önerilerin uygulanması
  hwtest.py  voice.py      donanım testi · takım sesi ayarları
  updater.py  winutil.py   otomatik güncelleme · kayıt defteri / INI yardımcıları
  winopt.py                Windows optimizasyonu (kontrol + yönetici izniyle uygulama)
  startup.py               başlangıç programları (listele, etkisini tahmin et, kapat / aç)
  sensors/                 runtime (kare, oturum ve kaynak ölçümleri), presentmon, pdh (Windows sayaçları), nativegpu (ADL/NVML), sharedmem, net, procs
  pubg/                    api (resmî API), replay (tekrar), coach (koç raporu), insights (haftalık gelişim ve olay eşleştirme), heatmap (ısı haritası), progress (gelişim), streams (yayıncılar)
  ui/                      sekme modülleri, widgets (arayüz parçaları), taskman (Windows sayaçları ve grafikler)
```

## v1.19.0 — Oyuncu gelişimi ve performans

- **Gelişim → Haftalık gelişim** yerel tarihe göre bugün dahil son 7 günü önceki 7 günle karşılaştırır. Hasar, öldürme, yaklaşık isabet, sonuçlanan çatışmalarda galibiyet ve ilk 10 oranı ayrı gösterilir. Her satırın çubukları kendi içinde ölçeklenir.
- **Gelişim → Haritaya göre performans** son 50 maçta harita başına hasarı, ortalama FPS’yi, çatışma FPS’sini ve dakikadaki takılmayı gösterir. Ölçülen maç sayısını kontrol ederek sonuçları değerlendir.
- **Gelişim → Silah gelişimi** isabet sayısını, kafa vuruşu oranını ve silahla isabet kaydedilen maç başına hasarı gösterir. İki dönemin hasar ortalamaları yan yanadır. Tüm satırlar Ayrıntılı rapor içinde bulunur.
- **Maç Tekrarı → Koç raporu** içindeki olaylardan birini seçerek üç saniye öncesine git. İniş, çatışma, devirme, devrilme, öldürme ve ölüm için en yakın ölçüm en fazla bir saniye uzakta olabilir. En düşük FPS ve takılma sayısı üç saniye öncesinden bir saniye sonrasına kadarki kayıtlardan gelir. Ölüm sonrasındaki seyirci verileri hesaba katılmaz. Ping, genel ağ bağlantısına aittir.
- **Analiz** son 120 ölçümde FPS’nin medyandan en az %25 aşağıya düştüğü anlarda GPU yükü, CPU veya oyun motoru, FPS sınırı ve belirsiz durumları sayar. Maç raporunda aynı inceleme kaydedilen oyun süresini kapsar. Bu belirtiler kesin bir neden göstermez.
- **Analiz → Ayar karşılaştır** iki 60 saniyelik testin ortalama FPS, %1 ve %0,1 düşük FPS, takılma, işlemci ve ekran kartı sıcaklıklarını kayıtlı grafik ayarlarıyla birlikte gösterir. Karşılaştırma için aynı sahnede tek ayarı değiştirerek test yap.
- **Ayar Kontrolü → Donanım profilleri** ekran kartı belleğine göre Dengeli ve Performans seçenekleri sunar. Mevcut yedi grafik kalite ayarını ad vererek yerelde saklayabilirsin. Uygulama öncesi farkları kontrol et ve PUBG’yi kapat. Geri al son değişikliği geri yükler. Otomatik öneriler açıksa sonraki oyun kapanışında ayarların değişebilir.

Gelişim için PUBG API anahtarı ve en az üç uygun maç gerekir. İlk analizde erişilebilir eski maçlar yeni ölçüler için tekrar işlenebilir. FPS ve ağ eşleştirmesi için İzleyici oyun sırasında çalışmalı. Maç performansı özeti en az 30 geçerli ölçüm gerektirir. Eksik ölçümler çizgiyle gösterilir.

## v1.18.0 — Performans ve mimari

- Analiz sekmesi İzleyici ana işleminin CPU ve RAM kullanımını iki saniyede bir gösterir. CPU yüzdesi tüm mantıksal işlemcilerin toplamına göredir. PresentMon ayrı bir işlemdir ve bu değerlere dahil değildir.
- Oyun veya test açıkken saniyelik sensör ölçümü sürer. Pencere küçültüldüğünde oyun ve test kapalıysa donanım ve ağ ölçüm aralığı beş saniyeye çıkar.
- Son on ölçümün kare süreleri tek seferde sıralanır. Gizli Canlı sekmesinin grafiklerini çizmeden üst bilgi çubuğu güncellenir.
- Oturum raporu, her saniyenin verisini bellekte tutmak yerine toplamları ve en yüksek değerleri kullanır. Saniyelik CSV kayıtları korunur.
- Son 200 oturum ve test sonucu SQLite’ta saklanır. İlk açılışta geçerli kayıtlar gecmis.json dosyasından gecmis.sqlite3 veritabanına aktarılır. Eski dosya korunur.
- Arka plan işleri üç çalışanlı ortak bir kuyrukta yürür. Sekmeler, ölçüm döngüsü ve raporlar ayrı modüllere taşındı.

## v1.17.0 — Kararlılık ve güvenlik

- Kesilen güncelleme bir sonraki saatlik kontrolde yeniden denenir. Oyun açıkken hazır olan güncelleme oyun kapandıktan sonra kurulur.
- Güncellemeler indirilirken ve kurulmadan önce SHA-256 ile doğrulanır. Yeni işlem başlatılamazsa eski EXE geri yüklenir.
- Veriler ve boyutu sınırlı hata.log dosyası %LOCALAPPDATA%\PUBGIzleyici altındadır. Eski API anahtarı ilk başarılı geçişte Windows DPAPI ile korunur. Farklı bir Windows hesabında anahtarı tekrar girmen gerekebilir.
- Otomatik ayarlar yeni kurulumlarda kapalıdır. Kayıtlı tercihler korunur. Etkinse yalnızca oyun kapandıktan sonra çalışır.
- **Ayarlar → Geri al** otomatik uygulamayı kapatır. Son değişiklik yapan öneri işleminden önceki Windows değerlerini ve değiştiyse PUBG ayar dosyasının tamamını geri getirir. Sonraki elle düzenlemeler kaybolabilir. Ayrı Windows optimizasyonu ve başlangıç programları bu kapsama girmez.
- Uygulama açılışta yönetici izni istemez. FPS görünmüyorsa veya GPU zamanlaması değiştirilemiyorsa yönetici olarak çalıştırmayı dene.
- PresentMon 2.6.0 doğrulanır. Oturum kare yüzdelikleri 0,01 ms çözünürlükte sabit bellek kullanır. Ortalama FPS ham süre toplamından hesaplanır.
- Ayarlar, geçmiş ve analiz verileri geçici dosya üzerinden kaydedilir.

## Geliştirme
```bash
pip install -e .[dev]
python run.py
python -m ruff check pubg_izleyici run.py tests
python -m unittest discover -v
python -m tests.benchmark_frames  # sentetik kare hesaplama karşılaştırması
```

## Yeni sürüm yayımlama
1. `pubg_izleyici/config.py` içinde `VERSION` ve `CHANGES` güncellenir, `RELEASE_NOTES.md` yazılır.
2. Değişiklik main dalına gönderilir. GitHub Actions kod denetimini ve testleri çalıştırır, sürüm numarasını okur, EXE'yi derleyip Releases'e koyar.
3. Kullanıcıların programı yeni sürümü saatte bir kontrol eder, indirir (SHA-256 doğrulamalı) ve PUBG kapalıyken kendini günceller.

Not: Otomatik güncelleme GitHub API'sini kimliksiz çağırır; bu yüzden depo **herkese açık** olmalıdır.

## Geliştiren
**Ömer Çarnaçar** · [LinkedIn](https://www.linkedin.com/in/omercarnacar)

Talep, öneri ve hata bildirimleri için LinkedIn üzerinden ulaşabilirsiniz (programda sol menüde "Talep / öneri bildir").
