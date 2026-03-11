# Plutus - Kişisel Portföy ve Yatırım Takip Sistemi / Personal Portfolio & Investment Tracking System 📈🤖

[TR] Plutus, bireysel yatırımcılar için tasarlanmış, şık, modern ve iş parçacığı (thread) güvenli bir Python masaüstü uygulamasıdır. Portföy takibi, kâr/zarar analizi, BIST100 temettü tahminleri, makine öğrenimi tabanlı canlı haber akışı ve **Google Gemini AI destekli finansal asistan** özelliklerine sahiptir.

[EN] Plutus is a sleek, modern, and thread-safe Python desktop application designed for individual investors. It features portfolio tracking, profit/loss analysis, BIST100 dividend forecasts, machine learning-based live news feeds, and a **Google Gemini AI-powered financial assistant**.

---

## Kurulum / Installation 🛠️

1. **Python 3.10+** yüklü olduğundan emin olun. / Ensure **Python 3.10+** is installed.
2. Projeyi bilgisayarınıza indirin veya kopyalayın. / Download or clone the project.
3. Bağımlılıkları yükleyin: / Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Çalıştırın: / Run:
   ```bash
   python main_gui.py
   ```

## Özellikler / Features ✨
- **Modern Masaüstü Deneyimi / Modern Desktop Experience**: 
  - [TR] Çerçevesiz, modern "Glassmorphism" pencereler, akıcı animasyonlar (PyQt5 `QPropertyAnimation`) ve özel tasarım DropShadow efektleri.
  - [EN] Frameless, modern "Glassmorphism" windows, smooth animations (PyQt5 `QPropertyAnimation`), and custom-designed DropShadow effects.

- **Canlı Bakiye ve Fiyatlar / Live Balance & Prices**: 
  - [TR] YFinance ve çeşitli finansal API'ler aracılığıyla BIST100 hisseleri, döviz kurları ve değerli metallerin UI'ı dondurmadan (Multithreading) gerçek zamanlı çekilmesi.
  - [EN] Real-time fetching of BIST100 stocks, exchange rates, and precious metals via YFinance and various financial APIs without freezing the UI (Multithreading).

- **Teknik Grafikler / Technical Charts (Matplotlib & Plotly)**: 
  - [TR] Matplotlib kullanarak üzerine gelindiğinde detay gösteren portföy büyüme görselleştirmesi; detaylı hisse analizi için etkileşimli Plotly mum grafikleri.
  - [EN] Portfolio growth visualization with hover details using Matplotlib; interactive Plotly candlestick charts for detailed stock analysis.

- **Gelişmiş BIST100 Temettü Modülü / Advanced BIST100 Dividend Module**: 
  - [TR] Yahoo Finance verilerini işleyerek "Açıklanan" ve "Tahmini" gelecek temettü tarihlerini hesaplar.
  - [EN] Processes Yahoo Finance data to calculate "Announced" and "Estimated" future dividend dates.

- **Gemini AI Finansal Asistan / Gemini AI Financial Assistant**: 
  - [TR] Entegre ekran görüntüsü/görüntü analizi yeteneğine sahip modern sohbet sistemi.
  - [EN] Modern chat system with integrated screenshot/image analysis capabilities.

- **Güvenli ve Yerel / Secure & Local**: 
  - [TR] SHA-256 şifrelemeli `SQLite3` kullanarak güvenli yerel depolama. Verileriniz asla sunucuya yüklenmez.
  - [EN] Secure local storage using `SQLite3` with SHA-256 password hashing. Your data is never uploaded to a server.

---

## API Anahtarları / API Keys 🔑
[TR] Gemini AI özelliğini kullanmak için [Google AI Studio](https://aistudio.google.com/) üzerinden aldığınız API anahtarını uygulama içine girmeniz yeterlidir.
[EN] To use the Gemini AI feature, simply enter your API key from [Google AI Studio](https://aistudio.google.com/) into the application.

---

## Feragatname / Disclaimer
[TR] *Bu proje finansal danışmanlık verme amacı taşımamaktadır. Lütfen yatırım kararları vermeden önce kendi araştırmanızı yapın.*
[EN] *This project is not intended to provide financial advice. Please do your own research before making investment decisions.*
