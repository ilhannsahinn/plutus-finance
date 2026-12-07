# Plutus — Masaüstü Portföy & Yatırım Terminali / Desktop Portfolio & Finance Terminal 📈🤖

**[TR]** **Plutus**, bireysel yatırımcılar için Python ve PyQt5 ile geliştirilmiş, **Obsidian Minimalist Ledger** tasarım diline sahip, çoklu iş parçacıklı (thread-safe) ve **%100 yerel** çalışan modern bir masaüstü finans terminalidir. BIST100 hisse portföyü, döviz ve değerli maden takibi, performans analizi, BIST100 temettü takvimi, canlı haber akışı, **Google Gemini AI finansal asistan**, **OCR ekran görüntüsü aktarımı** ve **PDF portföy raporlama** özelliklerini tek ekranda birleştirir.

**[EN]** **Plutus** is a sleek, thread-safe, and **100% local** Python/PyQt5 desktop finance terminal built with an **Obsidian Minimalist Ledger** design system. It combines BIST100 portfolio tracking, FX & precious metals monitoring, historical performance analytics, BIST100 dividend forecasting, live news feeds, a **Google Gemini AI financial assistant**, **OCR screenshot portfolio import**, and **one-click PDF reporting**.

---

## Ekran Görüntüleri / Screenshots 🖼️

![Plutus Portföy Görünümü](assets/screenshots/portfolio.png)

| Performans Analizi | Plutus AI Asistan | Temettü & Pasif Gelir |
| :---: | :---: | :---: |
| ![Performans](assets/screenshots/performance.png) | ![Plutus AI](assets/screenshots/ai_assistant.png) | ![Temettü](assets/screenshots/dividends.png) |

---

## Öne Çıkan Özellikler / Key Features ✨

- **Obsidian Minimalist Ledger Arayüzü (Koyu & Açık Tema)**
  - Çerçevesiz modern masaüstü deneyimi, koyu/açık tema geçişi, `Ctrl+K` hızlı komut paleti ve tek tuşla `Ctrl+H` gizlilik modu (bakiye maskeleme).
- **Canlı Fiyat Akışı & Çoklu Para Birimi (`TRY` / `USD` / `ALTIN`)**
  - WebSocket canlı fiyat akışı ve kademeli arka plan güncelleme mekanizması ile arayüzü dondurmadan BIST100, döviz ve değerli maden takibi; `Decimal` tabanlı hassas finansal hesaplama.
- **Performans & Büyüme Analizi**
  - Maliyet çizgisi, zirve takibi, kârda pozisyon oranı, günün lider/dip hisseleri ve `1A / 3A / 1Y / TÜM` dönem filtreli etkileşimli büyüme grafiği (Matplotlib & Plotly mum grafikleri).
- **Google Gemini AI Asistan & OCR Ekran Görüntüsü Aktarımı**
  - Portföy verilerinizi bağlam olarak okuyan yerleşik sohbet çekmecesi, tek tıkla hisse bazlı AI analizi ve aracı kurum ekran görüntüsünden otomatik portföy içe aktarma (OCR).
- **BIST100 Temettü Takvimi & Pasif Gelir Planlama**
  - Açıklanan ve tahmini temettü tarihleriyle yıllık/aylık ortalama pasif gelir ve aylık dağılım kartları.
- **Tek Tık PDF Portföy Raporu & Ayarlar Merkezi**
  - Özelleştirilebilir rapor başlığı, otomatik yedekleme/geri yükleme ve kullanıcı tercihleri yönetimi.
- **%100 Yerel & Güvenli Mimari**
  - Verileriniz hiçbir sunucuya gönderilmez; SHA-256 şifrelemeli yerel `SQLite3` veritabanı ve yerel JSON profil depolama kullanılır.

---

## Kurulum / Installation 🛠️

1. **Python 3.10+** yüklü olduğundan emin olun. / Ensure **Python 3.10+** is installed.
2. Depoyu klonlayın / Clone the repository:
   ```bash
   git clone https://github.com/ilhannsahinn/plutus-finance.git
   cd plutus-finance
   ```
3. Bağımlılıkları yükleyin / Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Uygulamayı başlatın / Run the application:
   ```bash
   python main_gui.py
   ```

---

## API Anahtarları / API Keys 🔑

- **[TR]** Plutus AI ve OCR özelliklerini kullanmak için [Google AI Studio](https://aistudio.google.com/) üzerinden alacağınız ücretsiz Gemini API anahtarını uygulama içindeki **Ayarlar** bölümünden kaydetmeniz yeterlidir. Anahtarınız yalnızca bilgisayarınızda saklanır.
- **[EN]** To enable Plutus AI and OCR import, add your Gemini API key from [Google AI Studio](https://aistudio.google.com/) inside the app's **Settings** page. Your key stays strictly local.

---

## Feragatname / Disclaimer

- **[TR]** *Bu proje yatırım tavsiyesi verme amacı taşımamaktadır. Yatırım kararlarınızı vermeden önce kendi araştırmanızı yapın.*
- **[EN]** *This project does not constitute financial advice. Please do your own research before making investment decisions.*
