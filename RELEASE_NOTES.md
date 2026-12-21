# v1.17.0 — Kararlılık ve güvenlik

- Kesilen güncelleme bir sonraki saatlik kontrolde yeniden denenir. Oyun açıkken hazır olan güncelleme oyun kapandıktan sonra kurulur.
- Güncellemeler indirilirken ve kurulmadan önce SHA-256 ile doğrulanır. Yeni işlem başlatılamazsa eski EXE geri yüklenir.
- Veriler ve boyutu sınırlı hata.log dosyası %LOCALAPPDATA%\PUBGIzleyici altındadır. Eski API anahtarı ilk başarılı geçişte Windows DPAPI ile korunur. Farklı bir Windows hesabında anahtarı tekrar girmen gerekebilir.
- Otomatik ayarlar yeni kurulumlarda kapalıdır. Kayıtlı tercihler korunur. Etkinse yalnızca oyun kapandıktan sonra çalışır.
- **Ayarlar → Geri al** otomatik uygulamayı kapatır. Son değişiklik yapan öneri işleminden önceki Windows değerlerini ve değiştiyse PUBG ayar dosyasının tamamını geri getirir. Sonraki elle düzenlemeler kaybolabilir. Ayrı Windows optimizasyonu ve başlangıç programları bu kapsama girmez.
- Uygulama açılışta yönetici izni istemez. FPS görünmüyorsa veya GPU zamanlaması değiştirilemiyorsa yönetici olarak çalıştırmayı dene.
- PresentMon 2.6.0 doğrulanır. Oturum kare yüzdelikleri 0,01 ms çözünürlükte sabit bellek kullanır. Ortalama FPS ham süre toplamından hesaplanır.
- Ayarlar, geçmiş ve analiz verileri geçici dosya üzerinden kaydedilir.
