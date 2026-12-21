# v1.18.0 — Performans ve mimari

- Analiz sekmesi İzleyici ana işleminin CPU ve RAM kullanımını iki saniyede bir gösterir. CPU yüzdesi tüm mantıksal işlemcilerin toplamına göredir. PresentMon ayrı bir işlemdir ve bu değerlere dahil değildir.
- Oyun veya test açıkken saniyelik sensör ölçümü sürer. Pencere küçültüldüğünde oyun ve test kapalıysa donanım ve ağ ölçüm aralığı beş saniyeye çıkar.
- Son on ölçümün kare süreleri tek seferde sıralanır. Gizli Canlı sekmesinin grafiklerini çizmeden üst bilgi çubuğu güncellenir.
- Oturum raporu, her saniyenin verisini bellekte tutmak yerine toplamları ve en yüksek değerleri kullanır. Saniyelik CSV kayıtları korunur.
- Son 200 oturum ve test sonucu SQLite’ta saklanır. İlk açılışta geçerli kayıtlar gecmis.json dosyasından gecmis.sqlite3 veritabanına aktarılır. Eski dosya korunur.
- Arka plan işleri üç çalışanlı ortak bir kuyrukta yürür. Sekmeler, ölçüm döngüsü ve raporlar ayrı modüllere taşındı.
