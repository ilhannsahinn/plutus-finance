# Plutus: Kronolojik Sohbet ve Geliştirme Geçmişi Arşivi

Bu belge, **Plutus (BorsaPanel)** projesinin Antigravity üzerinde gerçekleştirilen tüm geliştirme oturumlarını kronolojik olarak bir araya getirmektedir. Dağınık olarak bulunan `borsapanel`, `borsapanel 2` ve `borsapanel 3` oturumları ayıklanmış; Pokemon oyunu, zombi oyunu, web siteleri ve diğer bağımsız ödevler hariç tutularak yalnızca Plutus masaüstü uygulamasına ait gelişmeler tek bir arşivde toplanmıştır.

Her bir konuşmayı Antigravity içinde doğrudan açmak için başlıktaki veya detaydaki **Sohbeti Aç** bağlantısına tıklayabilirsiniz.

---

## 📌 Kronolojik Sohbet Listesi

### 1. [Plutus 01] Altın, Döviz ve Gemini Model Düzeltmeleri
- **Tarih:** 27 Şubat 2026
- **Konuşma ID:** `46b38079-26de-4ffe-a8b4-087378cf3ba0`
- **Bağlantı:** [Sohbeti Antigravity'de Aç](conversation://46b38079-26de-4ffe-a8b4-087378cf3ba0)
- **Yapılan Geliştirmeler:**
  - `finance_engine.py → fetch_market_data()` fonksiyonunda altın ve döviz isimlerinin Türkçe karakter uyumsuzluğu (`Gram Altin` -> `Gram Altın`) nedeniyle 0 dönmesi sorunu giderildi.
  - Kullanımdan kalkan eski Gemini modelleri yerine güncel `gemini-2.0-flash`, `gemini-1.5-flash` yapılandırması entegre edildi.
  - Haberlerin her açılışta silinmesini önlemek için 1 hafta ömürlü (TTL) kalıcı `news_cache.json` önbellek sistemi kuruldu.
- **Etkilenen Dosyalar:** `finance_engine.py`, `app_data/news_cache.json`

---

### 2. [Plutus 02] Temettü Hesaplamaları ve Performans Analizi
- **Tarih:** 27 Şubat 2026
- **Konuşma ID:** `e1d0f671-3643-4ed4-88f2-aefc7f928ff0`
- **Bağlantı:** [Sohbeti Antigravity'de Aç](conversation://e1d0f671-3643-4ed4-88f2-aefc7f928ff0)
- **Yapılan Geliştirmeler:**
  - "Performans Analizi" sekmesindeki dikey boşluklar ve tablo düzeni optimize edildi.
  - `QComboBox` açılır menüsü karanlık tema, yuvarlatılmış köşeler ve hover/seçim efektleriyle modernize edildi.
  - Son 5 yılın temettü geçmişi `stock.dividends` üzerinden analiz edilerek ortalama temettü verimi ve elde bulunan lota göre "Tahmini Yıllık Kazanç" hesabı eklendi.
- **Etkilenen Dosyalar:** `finance_engine.py`, `main_gui.py`

---

### 3. [Plutus 03] Çoklu Kullanıcı Girişi ve Modern Başlık Çubuğu
- **Tarih:** 01 Mart 2026
- **Konuşma ID:** `e5799bb3-b46c-443b-9424-439da0d9d2e9`
- **Bağlantı:** [Sohbeti Antigravity'de Aç](conversation://e5799bb3-b46c-443b-9424-439da0d9d2e9)
- **Yapılan Geliştirmeler:**
  - SQLite tabanlı, SHA-256 şifreli güvenli kullanıcı giriş sistemi (`LoginDialog`) kuruldu.
  - Standart Windows başlık çubuğu kaldırılarak pencereyi sürükleme ve çift tıkla büyütme destekli çerçevesiz `CustomTitleBar` entegre edildi.
  - Yüksek kontrastlı, mavi ve kırmızı butonlu `LogoutDialog` (Çıkış Yap) penceresi eklendi.
  - Portföy veri çekme kanalları 5'ten 10'a çıkarılarak paralel hızlandırma sağlandı.
- **Etkilenen Dosyalar:** `main_gui.py`, `finance_engine.py`

---

### 4. [Plutus 04] BIST100 Temettü ve Varlık Ekleme Dialogları
- **Tarih:** 01 Mart 2026
- **Konuşma ID:** `ba47bcb2-6bc9-4273-8d4f-5af888c94168`
- **Bağlantı:** [Sohbeti Antigravity'de Aç](conversation://ba47bcb2-6bc9-4273-8d4f-5af888c94168)
- **Yapılan Geliştirmeler:**
  - `DividendCalendarDialog` (BIST100 Temettü Takvimi) ve `AddAssetDialog` (Varlık Ekleme) dialogları tamamen çerçevesiz hale getirildi.
  - Pencerelere Drop Shadow (derinlik gölgesi), özel başlık, kapatma ikonu ve sürükleme özelliği eklendi.
  - Giriş kutuları (QSpinBox, QComboBox) uygulamanın koyu temasına uygun hale getirildi.
- **Etkilenen Dosyalar:** `main_gui.py`

---

### 5. [Plutus 05] Çift Dilli Kod Temizliği ve Yüzen AI Asistanı
- **Tarih:** 02 Mart 2026
- **Konuşma ID:** `c207f04b-ec7b-4ce4-8685-989f2892d36c`
- **Bağlantı:** [Sohbeti Antigravity'de Aç](conversation://c207f04b-ec7b-4ce4-8685-989f2892d36c)
- **Yapılan Geliştirmeler:**
  - Projenin kod içi yorum satırları ve dokümantasyonu Türkçe / İngilizce (TR/EN) çift dilli standarda geçirildi.
  - Yüzen AI Asistan widget'ı (`AIReportDialog`, `AIChatWorker`) entegre edildi.
  - Panodan ekran görüntüsü/grafik yapıştırma desteği (`ChatLineEdit` ve geçici görsel kaydı) eklendi.
  - Dosya karmaşası önlenerek veritabanı, log ve önbellekler `app_data/` ve `user_data/` klasörlerine ayrıştırıldı.
- **Etkilenen Dosyalar:** `main_gui.py`, `finance_engine.py`, `reporting.py`, `README.md`

---

### 6. [Plutus 06] Portföy Hisse Düzenleme Dialogu ve Modern İkon
- **Tarih:** 04 Mart 2026
- **Konuşma ID:** `16f92192-a96f-4ae0-b7f8-9185be0b25c9`
- **Bağlantı:** [Sohbeti Antigravity'de Aç](conversation://16f92192-a96f-4ae0-b7f8-9185be0b25c9)
- **Yapılan Geliştirmeler:**
  - `EditStockDialog` (Hisse Düzenleme) penceresi frameless, degrade butonlu ve koyu temaya tam uyumlu olarak yenilendi.
  - Plutus adına özel modern, Glassmorphism tarzında `app_icon.ico` üretildi ve uygulamaya bağlandı.
- **Etkilenen Dosyalar:** `main_gui.py`, `app_icon.ico`

---

### 7. [Plutus 07] Tek Dosya Plutus.exe PyInstaller Paketleme
- **Tarih:** 08 Mart 2026
- **Konuşma ID:** `827cc291-8e40-49c1-8c65-0442e52be1e4`
- **Bağlantı:** [Sohbeti Antigravity'de Aç](conversation://827cc291-8e40-49c1-8c65-0442e52be1e4)
- **Yapılan Geliştirmeler:**
  - Kullanıcının Python veya kütüphane kurmadan tek dosya halinde çalıştırabilmesi için `Plutus.spec` yapılandırması hazırlandı.
  - `app_data`, `user_data` ve ikon dosyaları otomatik paketlenecek şekilde uyarlandı.
- **Etkilenen Dosyalar:** `Plutus.spec`, `dist/Plutus.exe`

---

### 8. [Plutus 08] Cornucopia & Kuzgun Animasyonlu Açılış Ekranı
- **Tarih:** 11 Mart 2026
- **Konuşma ID:** `06b003cf-7de1-4f5e-94ec-1768dbebecb9` *(borsapanel 2 grubundan)*
- **Bağlantı:** [Sohbeti Antigravity'de Aç](conversation://06b003cf-7de1-4f5e-94ec-1768dbebecb9)
- **Yapılan Geliştirmeler:**
  - Premium açılış deneyimi için `PremiumSplashScreen` eklendi; parlayan auralar, yükleme barı ve animasyonlu logo geçişleri uygulandı.
  - Portföy performans grafiğindeki eksik veri noktaları sorunu çözülerek `daily_portfolio_value` SQLite tablosu oluşturuldu ve günlük otomatik kayıt sistemi kuruldu.
- **Etkilenen Dosyalar:** `main_gui.py`, `app_data/portfolio_history.db`

---

### 9. [Plutus 09] Portföy ve Kullanıcı Verisi İyileştirmeleri
- **Tarih:** 11 Mart 2026
- **Konuşma ID:** `a94b158e-4224-46ba-bb15-9c311ff4e499` *(borsapanel 2 grubundan)*
- **Bağlantı:** [Sohbeti Antigravity'de Aç](conversation://a94b158e-4224-46ba-bb15-9c311ff4e499)
- **Yapılan Geliştirmeler:**
  - Masaüstü Plutus uygulamasında kullanıcı profili ve veri dosyalarının (`user_data/*.json`) dinamik yüklenmesi, portföy temizliği ve sıfırlanma durumları normalize edildi.
- **Etkilenen Dosyalar:** `main_gui.py`, `user_data/`

---

### 10. [Plutus 10] Git Branch Birleştirme ve Yeni Proje Yapılandırması
- **Tarih:** 22 Kasım 2026
- **Konuşma ID:** `79dba42b-0acc-474b-9671-9b6a9c426a4a` (Mevcut Oturum)
- **Bağlantı:** [Sohbeti Antigravity'de Aç](conversation://79dba42b-0acc-474b-9671-9b6a9c426a4a)
- **Yapılan Geliştirmeler:**
  - Dağınık kalan tüm Plutus oturumları incelendi, doğrulamaları yapıldı.
  - İlgisiz oyun ve web projeleri ayıklanarak sadece masaüstü Plutus dosyaları `borsapanelyeni` dizininde ve branch'inde toplandı.
  - Antigravity IDE sohbet veritabanı güncellenerek tüm Plutus oturumları `borsapanelyeni` altına bağlandı.
- **Etkilenen Dosyalar:** `borsapanelyeni` deposu, `conversation_summaries.db`, `docs/PLUTUS_SOHBET_GECMISI.md`

---

## 🚫 Dışarıda Bırakılan (Ayıklanan) İlgisiz Projeler ve Oturumlar

Aşağıdaki projeler ve bunlara ait geçmiş sohbetler, kullanıcının talebi üzerine Plutus kapsamı dışında tutulmuş ve `borsapanelyeni` projesine **kesinlikle dahil edilmemiştir**:
1. **Pokemon Battle Game (`pokemon oyun`):** Python Pygame tabanlı Pokemon savaş oyunu oturumları.
2. **Zombie Game (`zombi oyun`):** 2.5D/3D Canvas ve C++ raycasting zombi oyunu geliştirme oturumları.
3. **Web Siteleri (`asırböreksite`, `sademaydinlatmasite`):** Börekçi web sitesi ve aydınlatma PDF katalog entegrasyonu.
4. **Arbitraj Sistemi (`yenifintech`):** BtcTurk/Binance kripto arbitraj botu.
5. **Plutus Web Dashboard (`plutus-web`):** Web/PWA tabanlı dashboard (kullanıcı isteğiyle hariç tutuldu).
6. **Diğer:** FIFA gamepad ayarları (x360ce), okul ödevleri ve CV düzenlemeleri.

