# Plutus Finance — Master Tasarım Sistemi (`MASTER.md`)

> **Tek Doğru Kaynak (Global Source of Truth):** Bu belge, `borsapanelyeni` (Plutus Finance) masaüstü Python/PyQt5 uygulamasının gerçek bileşen mimarisine, `ui/theme.py` token sözlüklerine ve kod tabanı denetimine göre hazırlanmış kalıcı tasarım sistemidir.

---

## 1. Meta & Kaynak Doğrulaması

| Alan | Değer |
| :--- | :--- |
| **Ürün** | Plutus Finance (`borsapanelyeni`) — BIST, Döviz, Kıymetli Maden & Portföy Analiz Terminali |
| **UI Stack** | Python 3 + **PyQt5 (`>=5.15`)**, `QtWebEngineView` + **Plotly** (`chart_dialog.py`), **Matplotlib `FigureCanvasQTAgg`** (`performance_tab.py`), özel **`QPainter`** vektör bileşenleri (`portfolio_widgets.py`), **ReportLab PDF** (`reporting.py`, headless `FigureCanvasAgg`) |
| **Stil Mimarisi** | Harici `.qss` veya `.ui` dosyası **yoktur**. Tüm stiller Python içinden üretilir; merkezi tema motoru `ui/theme.py` dosyasındadır (`set_active_theme`, `get_theme`, `is_light_mode`, `build_*_qss`). |
| **Tasarım Dili** | Deep Obsidian Terminal (**Dark varsayılan**) + tam **Light Slate** tema eşliği, 1px hairline border, üst kenar parlaklığı (`border_top_glow`) ile sıfır-gölgeli yükseklik hiyerarşisi. |
| **CLI Kaynakları** | `ui-ux-pro-max` CLI (`--design-system --density 8 --persist`, `--stack pyside6-qss`, `--domain chart`, `--domain ux`, `--domain color`) + `design-system` 3 katmanlı token modeli (Primitive → Semantic → Component) + `AGENTS.md` + `.agents/skills/plutus-ui-craft/SKILL.md`. |
| **Öncelik & Override Kuralı** | Bir ekran üzerinde çalışırken önce bu `design-system/plutus-finance/MASTER.md` dosyasını oku. Eğer `design-system/plutus-finance/pages/<page>.md` mevcutsa yalnızca ilgili sayfa kuralları `MASTER.md` üzerine yazar; aksi halde tüm kararlarda `MASTER.md` esastır. |

---

## 2. App Shell Mimarisi & Yoğunluk (`Density: 8/10 — Dense / Dashboard`)

`ui-ux-pro-max` `--density 8` önerisiyle birebir örtüşen, pazarlama öğesi içermeyen, tarama hızı ve klavye kullanımına odaklı **çerçevesiz masaüstü terminal kabuğu** (`Qt.FramelessWindowHint`):

```text
┌──────────────────────────────────────────────────────────────────────────────┐
│ CustomTitleBar (sürükleme + küçült/büyüt/kapat; OS çerçevesi yok)           │
├─────────────────┬─────────────────────────────────────────────┬──────────────┤
│ LeftSidebar     │ QStackedWidget (8 sayfa)                    │ SummaryPanel │
│ 224px sabit     │                                             │ 296px sabit  │
│                 │  0. Portföyüm (StockLedgerRow listesi)      │ (Portföyüm)  │
│ • PlutusCrest   │  1. Temettüler                              │              │
│ • Ara... Ctrl+K │  2. Favoriler (FavoriteLedgerRow)           │ • Donut      │
│ • 7 Nav Butonu  │  3. Haberler (RSS + cache)                  │ • Legend     │
│ • (stretch)     │  4. Döviz & Altın (AssetLedgerRow)          │ • 2x2 KPI    │
│ • Live Footer   │  5. Piyasa Özeti                            │              │
│   ● CANLI/saat  │  6. Performans Analizi (Matplotlib Bento)   │              │
│   USD / Altın   │  7. Ayarlar (Ctrl+, — 6 Bento kart)         │              │
│                 │                                             │ [AI Toast]   │
│                 │                                             │ [AI Bubble]  │
├─────────────────┴─────────────────────────────────────────────┴──────────────┤
│ Alt sağ discrete QSizeGrip (12x12px)                                         │
└──────────────────────────────────────────────────────────────────────────────┘
```

### Yoğunluk & Tema Modları (`ui/config.py`)
- **`row_density`:** `"standard"` (varsayılan) | `"compact"` (`DEFAULT_USER_SETTINGS`).
- **`theme_mode`:** `"dark"` (varsayılan) | `"light"`. Tema tercihi kullanıcı JSON'u (`user_data/<user>_data.json`) ve giriş ekranı için `app_data/login_prefs.json` içinde saklanır.
- **Klavye Kısayolları:** `Ctrl+K` (`CommandPaletteDialog`), `Ctrl+,` (`SettingsPage`), `Ctrl+H` (Gizlilik modu), `Esc` (tüm diyalog ve overlay'leri kapatma).
- **Yüzen Overlay'ler:** `AIChatWidget` (`ui/chat_widget.py`, `show_ai_bubble` ayarına bağlı) ve `AIStatusToast` (`ui/portfolio_widgets.py`, üst-orta non-blocking 3 aşamalı AI analiz hapı, `left_sidebar_width=224`).

---

## 3. 3 Katmanlı Renk & Yüzey Token Sistemi (`Primitive → Semantic → Component`)

`ui/theme.py` içindeki **31 tema anahtarı**, iki mod (`DARK_THEME` ve `LIGHT_THEME`) için aşağıdaki gibi eşlenir. Yeni veya güncellenen tüm widget'lar renkleri `t = get_theme()` üzerinden okumalıdır; ham hex veya eski statik karanlık sabitler (`BG_SURFACE`, `TEXT_PRIMARY` vb.) kullanılmamalıdır.

### 3.1. Temel Yüzey, Kenarlık, Metin & Vurgu Tokenları (`ui/theme.py`)

| Token Anahtarı | Rol / Katman | `DARK_THEME` | `LIGHT_THEME` | Kullanım |
| :--- | :--- | :--- | :--- | :--- |
| `mode` | Meta | `"dark"` | `"light"` | Aktif tema tanımlayıcısı |
| `bg_canvas` | Surface L0 | `#0B0E14` | `#F1F5F9` | `QMainWindow`, `QStackedWidget`, `QScrollArea`, `ChartDialog` arka planı |
| `bg_sidebar` | Surface L1 | `#0E131D` | `#FFFFFF` | `LeftSidebar` ana zemini |
| `bg_footer` | Surface L1 | `#0D1119` | `#F8FAFC` | Kenar çubuğu canlı akış micro-footer ve alt şeritler |
| `bg_surface` | Surface L2 | `#121721` | `#FFFFFF` | `#Card`, `#DialogShell`, `#SummarySidePanel`, `QComboBox`, `QMenu` |
| `bg_card_top` | Surface L2 | `#141A27` | `#FFFFFF` | Gradient kartların üst durağı |
| `bg_card_bot` | Surface L2 | `#101520` | `#F8FAFC` | Gradient kartların alt durağı |
| `bg_elevated` | Surface L3 | `#18202C` | `#E2E8F0` | Hover yüzeyleri, yükseltilmiş buton/pill/input zemini |
| `bg_input` | Component | `#0B0E14` | `#F8FAFC` | `QLineEdit`, `QSpinBox`, `QDoubleSpinBox`, `SegmentedControl` zemini |
| `row_hover` | Component | `#171E2B` | `#F1F5F9` | `StockLedgerRow`, `FavoriteLedgerRow`, `AssetLedgerRow` hover zemini |
| `border_hairline` | Border | `rgba(255, 255, 255, 0.08)` | `#E2E8F0` | Standart 1px kart ve panel kenarlığı |
| `border_strong` | Border | `rgba(255, 255, 255, 0.12)` | `#CBD5E1` | Input, combo, menü, dialog ve ghost buton çerçevesi |
| `border_divider` | Border | `rgba(255, 255, 255, 0.06)` | `#EDF2F7` | Satır içi ve liste ayırıcı çizgiler |
| `border_top_glow` | Elevation | `rgba(255, 255, 255, 0.14)` | `#E2E8F0` | Gölgeli efekt yerine üst kenar parlaklık çizgisi (`border-top`) |
| `text_primary` | Text | `#F8FAFC` | `#0F172A` | Başlıklar, fiyatlar, birincil veri değerleri |
| `text_secondary` | Text | `#94A3B8` | `#475569` | Alt başlıklar, ikincil sütunlar, eksen etiketleri |
| `text_muted` | Text | `#64748B` | `#64748B` | Pasif etiketler, yer tutucular, kbd ipuçları |
| `accent_blue` | Accent | `#0EA5E9` | `#0284C7` | Birincil CTA, aktif sekme/periyot butonu (`#ActionBtn`) |
| `accent_cyan` | Accent | `#38BDF8` | `#0284C7` | Focus halkası, aktif combo/menü vurgusu, sembol rozeti |
| `accent_gold` | Accent | `#FBBF24` | `#D97706` | Maliyet çizgisi, kıymetli maden & uyarı vurgusu |
| `accent_emerald` | Semantic + | `#10B981` | `#059669` | Kâr, yükseliş mumu, başarı durumu (asla `#00FF00` değil) |
| `accent_crimson` | Semantic - | `#EF4444` | `#DC2626` | Zarar, düşüş mumu, tehlikeli işlem / kapat hover (asla `#FF0000` değil) |
| `accent_violet` | Accent | `#8B5CF6` | `#7C3AED` | AI asistan, RSI (14) eğrisi, aktif `SegmentedControl` degrade vurgusu |
| `scroll_track` | Scrollbar | `#0B0E14` | `#F1F5F9` | 6px özel scrollbar rayı |
| `scroll_handle` | Scrollbar | `#334155` | `#CBD5E1` | 6px scrollbar tutamacı |
| `scroll_hover` | Scrollbar | `#475569` | `#94A3B8` | Scrollbar tutamacı hover |
| `ghost_bg` | Component | `#161C28` | `#F8FAFC` | Ghost / ikincil buton zemini |
| `ghost_hover` | Component | `#1C2434` | `#E2E8F0` | Ghost / ikincil buton hover |
| `ghost_fg` | Component | `#E2E8F0` | `#1E293B` | Ghost / ikincil buton metni |
| `chart_bg` | Chart | `#111622` | `#FFFFFF` | Matplotlib `Figure` yüzeyi (`PerformanceTab`) |
| `chart_grid` | Chart | `#1E2634` | `#E2E8F0` | Grafik ızgara ve track çizgisi (`win_bar._track_color` dahil) |
| `plotly_template` | Chart | `"plotly_dark"` | `"plotly_white"` | `ChartDialog` Plotly şablonu |

### 3.2. Grafik Serisi Paleti (`TICKER_COLORS`)
`PortfolioDonutWidget` ve dağılım çubuklarında kullanılan 10 renkli sabit sıra:
```python
TICKER_COLORS = [
    "#38BDF8", "#A78BFA", "#FBBF24", "#10B981", "#EF4444",
    "#06B6D4", "#EC4899", "#F97316", "#84CC16", "#14B8A6",
]
```

### 3.3. Anlamsal Uyarı Tokenları (`PlutusMessageDialog._LEVEL_SPEC`, `ui/widgets.py`)

| Seviye | İkon | Vurgu (`fg`) | Arka Plan (`bg`) | Kenarlık (`border`) |
| :--- | :--- | :--- | :--- | :--- |
| `info` | `"info"` | `#38BDF8` | `rgba(56, 189, 248, 0.14)` | `rgba(56, 189, 248, 0.34)` |
| `success` | `"check"` | `#10B981` | `rgba(16, 185, 129, 0.14)` | `rgba(16, 185, 129, 0.34)` |
| `warning` | `"warning"` | `#FBBF24` | `rgba(251, 191, 36, 0.14)` | `rgba(251, 191, 36, 0.34)` |
| `error` | `"warning"` | `#EF4444` | `rgba(239, 68, 68, 0.14)` | `rgba(239, 68, 68, 0.34)` |

### 3.4. 5 Katmanlı Sıfır-Gölgeli Yükseklik Hiyerarşisi (Zero-Shadow Elevation)
PyQt5 CPU repaint gecikmesini önlemek için kart, liste ve kaydırılabilir alanlarda **`QGraphicsDropShadowEffect` ve `QGraphicsOpacityEffect` kesinlikle yasaktır**. Yükseklik yalnızca yüzey tonu ve üst kenar parlaklığıyla verilir:

1. **L0 — Canvas:** `bg_canvas` (pencere tabanı, scroll alanı).
2. **L1 — Chrome / Yan Panel:** `bg_sidebar` / `bg_footer` (ana navigasyon ve canlı durum şeridi).
3. **L2 — Kart / Panel:** `bg_surface` + `1px solid border_hairline` + `border-top: 1px solid border_top_glow`.
4. **L3 — Etkileşimli / Hover / Yükseltilmiş:** `bg_elevated` / `row_hover` / `ghost_bg`.
5. **L4 — Modal / Popup / Menü:** `bg_surface` + `1px solid border_strong` + `border-top: 1px solid border_top_glow` (`#DialogShell`, `QMenu`, `_ObsidianComboView`).

### 3.5. Kontrast & Erişilebilirlik Kuralları (`--domain ux` + `--domain chart`)
- **Metin kontrastı:** Hem Dark hem Light modda gövde ve ikincil metinler için minimum **4.5:1 (WCAG AA)**. `text_muted` (`#64748B`) yalnızca yardımcı etiketlerde/ipuçlarında kullanılır; kritik fiyat ve uyarı metinlerinde `text_primary` veya `text_secondary` tercih edilir.
- **Odak ve kenarlık kontrastı:** Aktif/odak durumlarında (`accent_cyan`) çevre yüzeyle minimum **3:1** ayrım sağlanır; klavye odağı görünmez yapılmaz.
- **Yalnızca renge güvenme:** Kâr/zarar, günlük değişim ve mum yönleri yalnızca yeşil/kırmızıyla anlatılmaz; mutlaka **`+` / `-` işareti ve sayısal değer** (veya mum gövde/fitil + OHLC/RSI metin özeti) eşlik eder.

---

## 4. Tipografi Tokenları

`ui/theme.py` içindeki gerçek yazı tipi yığınları korunur (web'e özgü `Fira Code` / `@import url(...)` kullanılmaz):

```python
SANS_FONT = "'Segoe UI Variable Display', 'Segoe UI', 'Inter', sans-serif"
MONO_FONT = "'JetBrains Mono', 'Consolas', 'Segoe UI Semibold', monospace"
```

### 4.1. Konsolide 8 Adımlı PyQt5 Piksel Ölçeği
Denetimde tespit edilen dağınık boyutların (`9.5px–16px` arası 12+ değer) yeni/düzenlenen kodda standardize edilmiş karşılığı:

| Token | Boyut | Ağırlık | Font Ailesi | Kullanım |
| :--- | :---: | :---: | :--- | :--- |
| `type-micro` | `9.5px` | `700` | `MONO_FONT` | `Ctrl+K` klavye ipucu, mikro rozetler |
| `type-caption` | `10.5px` | `700–800` | `SANS_FONT` / `MONO_FONT` | `SegmentedControl`, sütun başlıkları, alt etiketler |
| `type-meta` | `11px` | `600–700` | `SANS_FONT` / `MONO_FONT` | Alt başlıklar, rozetler, maliyet etiketi, küçük grafik kontrolleri |
| `type-control` | `12px` | `600–800` | `SANS_FONT` / `MONO_FONT` | Standart butonlar, `QComboBox`, `QMenu`, grafik üst fiyat özeti |
| `type-body` | `13px` | `600–800` | `SANS_FONT` / `MONO_FONT` | `QLineEdit` / `QSpinBox` girdileri, birincil satır metinleri |
| `type-heading` | `15px` | `800` | `SANS_FONT` | Diyalog ve bölüm başlıkları (`letter-spacing: 0.8px`) |
| `type-kpi` | `19px` | `800` | `MONO_FONT` | İkincil Bento KPI değerleri (`lbl_daily_pl`) |
| `type-hero` | `20px` | `800` | `MONO_FONT` / `SANS_FONT` | Ana sayfa başlığı (`Performans Analizi`), Hero KPI (`lbl_total_pl`) |

### 4.2. Rakam & Lokalizasyon Kuralları
- **Tabular hizalama:** Tüm fiyat, lot, maliyet, toplam değer, K/Z, yüzde, RSI ve tarih değerlerinde **`MONO_FONT`** zorunludur (`Live` güncellemelerde yatay titremeyi engeller).
- **Türkçe UTF-8 & sayı biçimi:** Tüm kullanıcı arayüzü metinleri Türkçe; ondalık biçim TR (`1.234,56 TL`, `%12,34`). PDF raporlarda (`reporting.py`) Türkçe glif uyumlu (`İ, Ş, Ğ, Ü, Ö, Ç`) TTF font çözümlemesi (`_resolve_turkish_ttf_fonts`) korunur.

---

## 5. Boşluk, Geometri, Yarıçap & Scrollbar Tokenları

### 5.1. Yerleşim & Aralık Ölçeği (Denetlenmiş Değerler)
| Token | Değer | Kullanıldığı Yer |
| :--- | :--- | :--- |
| `layout-sidebar-w` | `224px` | `LeftSidebar` sabit genişlik (`AIStatusToast` ofseti dahil) |
| `layout-summary-w` | `296px` | `PortfolioSummaryPanel` sabit genişlik |
| `layout-chart-hdr-h` | `54px` | `ChartDialog` üst kontrol çubuğu |
| `pad-page-wide` | `(28, 22, 28, 12)` | Ana ledger sayfaları (`main_window.py`) |
| `pad-page` | `(24, 18, 24, 12)` | `Performans Analizi` ve benzeri Bento sayfalar |
| `pad-dialog` | `(20, 18, 20, 18)` | `FramelessDialogBase` gövde boşluğu |
| `pad-card` | `(16, 13, 16, 13)` | Kompakt Bento / özet kartları |
| `pad-card-lg` | `(22, 18, 22, 18)` | Geniş form / ayar / iç kartlar |
| `pad-row-x` | `(20, 0, 20, 0)` | Ledger satır içi yatay hizalama |
| `gap-scale` | `4 / 6 / 8 / 10 / 12 / 14 / 16px` | Standart `setSpacing(...)` adımları (`8 / 10 / 12px` varsayılan) |

### 5.2. Kontrol Yükseklikleri (`setFixedHeight`)
- `20px` — Mikro durum toggle (`btn_live_toggle`, `Ctrl+K` rozeti)
- `22px` — `SegmentedControl` iç butonları
- `24–26px` — Rozetler ve maliyet çipleri (`lbl_cost_badge`)
- `28px` — Kompakt araç çubuğu ve grafik periyot/mod butonları (`SegmentedControl` dış kapsayıcı, `ChartDialog` butonları)
- `32–34px` — Standart aksiyon butonları, `QComboBox` açılır satır yüksekliği (`_ComboItemDelegate(row_height=34)`), `QLineEdit`
- `36px` — Sidebar arama tetiği (`_btn_search`)
- `40–42px` — Birincil form CTA ve geniş navigasyon satırları

### 5.3. Konsolide Köşe Yarıçapı (`border-radius`) Ölçeği
Denetimde görülen dağınık `5px`/`7px`/`9px`/`13px` sapmalarını azaltmak için yeni ve düzenlenen bileşenlerde şu 7 değer kullanılır:
- `3px` — `6px` genişliğindeki scrollbar rayı ve tutamacı
- `6px` — Küçük çip, `QMenu::item`, `SegmentedControl` iç buton, kompakt grafik butonu
- `8px` — `QLineEdit`, `QComboBox`, `SegmentedControl` dış çerçeve, standart buton, sekme başlığı (`QTabBar::tab`)
- `10px` — Sekme paneli (`QTabWidget::pane`)
- `12px` — `#Card`, Bento kartları, `StockLedgerRow` / `AssetLedgerRow` grupları
- `14px` — `#DialogShell` (`FramelessDialogBase`), `#SummarySidePanel`
- `999px` — Durum / getiri `%` hapları (`lbl_total_pl_pct`, `AIStatusToast`)

### 5.4. Özel Scrollbar (`build_scrollbar_qss()`)
- Dikey genişlik / yatay yükseklik: **`6px`**, yarıçap: **`3px`**.
- `add-line` / `sub-line`: `0px` (ok butonları gizli), `add-page` / `sub-page`: `none`.
- Renkler doğrudan `t['scroll_track']`, `t['scroll_handle']`, `t['scroll_hover']` tokenlarından gelir.

---

## 6. Bileşen Kuralları & Durum Matrisi (Gerçek Plutus Sınıfları)

### 6.1. Pencereler & Diyaloglar
- **`FinanceApp` (`ui/main_window.py`) & `CustomTitleBar` (`ui/widgets.py`):** Çerçevesiz ana pencere; tema değişiminde `apply_theme()` tüm alt sayfalara (`performance_tab`, `settings_page`, `chat_widget`, `title_bar`) yayılır.
- **`FramelessDialogBase` (`ui/widgets.py`):** Tüm özel diyalogların (`AddStockDialog`, `EditStockDialog`, `AddAssetDialog`, `AIReportDialog`, `DividendCalendarDialog`, `CommandPaletteDialog`, `ScreenshotImportDialog`, `ChartDialog`, `ChangePasswordDialog`, `ErrorLogViewerDialog`, `LoginDialog`, `LogoutDialog`, `_RemoveProfileDialog`) tek taban sınıfıdır. Sağladığı zorunlu davranışlar: sürüklenebilir başlık, `Esc` ile kapatma, kapanışta `worker_manager.shutdown_all()`.
- **OS Diyaloğu Yasağı (`AGENTS.md` Kural 11):** Standart beyaz `QMessageBox` / `QInputDialog` / çerçeveli `QDialog` asla açılmaz; yerine **`PlutusMessageDialog`**, **`PlutusConfirmDialog`**, **`PlutusInputDialog`** ve **`PlutusMenu`** kullanılır.

### 6.2. Navigasyon & Giriş Kontrolleri
- **`SidebarNavButton` (`ui/portfolio_widgets.py`):** Sol kenar çubuğunda ikon + metin, net hover ve aktif durum ayrımı.
- **`SegmentedControl` (`ui/settings_page.py`):** Tema, sıralama, periyot ve mod geçişleri için 28px dış / 22px iç pill çubuk; aktif öğe `accent_cyan` → `accent_violet` hafif degrade + çerçeve kullanır.
- **`ObsidianToggleSwitch` (`ui/portfolio_widgets.py`):** Boolean ayarlar için özel çizim anahtar.
- **`VectorIconButton` / `VectorIconBadge` (`ui/portfolio_widgets.py`):** UI chrome ikonlarında **emoji kullanılmaz**, `draw_vector_icon()` ile çizilir. (`FX_ICONS` / `MTL_ICONS` bayrak/madalya eşlemeleri yalnızca döviz/maden veri tanımlayıcıları olarak kalır.)
- **`QComboBox` Zorunluluğu (`ui/theme.py`):** Windows Qt5 QSS kaynaklı `17px vs 42px` satır çakışmasını ve scroll yırtılmasını engellemek için her `QComboBox` örneğinde **`apply_combo_view(combo)`** çağrılmalıdır (`_ObsidianComboView` + `_ComboItemDelegate(row_height=34)` + `setMaxVisibleItems(10)` + `ScrollPerPixel`).

### 6.3. Buton & Girdi Durum Matrisi

| Bileşen | Default | Hover | Active / Pressed | Focus | Disabled |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Primary (`accent_blue`)** | `bg: #0EA5E9`, `fg: #FFFFFF`, `bd: rgba(56,189,248,0.55)` | `bg: #0284C7` | `bg: #0369A1` | `1px accent_cyan` | `bg: bg_elevated`, `fg: text_muted` |
| **Emerald (`accent_emerald`)** | `bg: #10B981`, `fg: #0B0E14` | `bg: #34D399` | `#059669` | `1px accent_emerald` | `bg: bg_elevated`, `fg: text_muted` |
| **Ghost (`build_ghost_btn_qss`)** | `bg: ghost_bg`, `fg: ghost_fg`, `bd: border_strong` | `bg: ghost_hover`, `fg: text_primary`, `bd: accent_cyan` | `bg: bg_elevated` | `1px accent_cyan` | `opacity düşürmeden text_muted` |
| **Danger (`accent_crimson`)** | `bg: #EF4444`, `fg: #FFFFFF`, `bd: #DC2626` | `bg: #DC2626` | `#B91C1C` | `1px #FCA5A5` | `bg: bg_elevated`, `fg: text_muted` |
| **Input (`build_input_qss`)** | `bg: bg_input`, `fg: text_primary`, `bd: border_strong` | `bd: border_strong` | — | **`bd: 1px accent_cyan`** | `fg: text_muted` |

*Not:* `QSpinBox` ve `QDoubleSpinBox` varsayılan ok butonları gizlidir (`width: 0px`). Tüm tıklanabilir butonlarda `Qt.PointingHandCursor` ayarlanır.

### 6.4. Veri Satırları & Tablolar (`--stack pyside6-qss` uyumlu)
- **Ana sayfalarda kart/ledger düzeni:** `pyside6-qss` yoğunluk rehberi ile uyumlu olarak portföy, favori ve varlık listelerinde çok sütunlu tablo yerine `QScrollArea` içinde özel `QFrame` satırları kullanılır:
  - `StockLedgerRow` (`ui/portfolio_widgets.py`)
  - `FavoriteLedgerRow` (`ui/portfolio_widgets.py`)
  - `AssetLedgerRow` (`ui/portfolio_widgets.py`)
  - Her satırda belirgin `row_hover` geri bildirimi ve `standard` / `compact` yoğunluk uyumu zorunludur.
- **`QTableWidget` istisnası:** Yalnızca **`ScreenshotImportDialog`** (`ui/ocr_dialog.py`, 6 sütunlu OCR doğrulama/düzenleme tablosu).
- **`QListWidget` kullanımı:** Yalnızca **`CommandPaletteDialog`** (`ui/dialogs.py`).

### 6.5. Grafikler (3 Render Motoru)
1. **Plotly + `QWebEngineView` (`ChartDialog`, `ui/chart_dialog.py`):**
   - Windows WebEngine kararlılığı ve beyaz flaşı önleme: `WA_TranslucentBackground = False`, `WA_DeleteOnClose = True`, `web.page().setBackgroundColor(QColor(t["bg_canvas"]))`.
   - `_CHROME83_PLOTLY_POLYFILL` ve `include_plotlyjs="inline"` ile tamamen çevrimdışı çalışır; `app_data/temp/chart_<slug>_<uuid>.html` kapanışta temizlenir.
   - Hızlı periyot tıklamalarında eski yanıtlar `_request_seq` ile atılır.
   - Para birimi farkındalığı: `GC=F` / `SI=F` → `USD/ons`, BIST/TRY → `TL`.
   - Erişilebilirlik: Mum grafiğinde renk tek başına kullanılmaz; üst şeritte sayısal son fiyat, değişim `%`, Zirve, Dip, RSI ve Maliyet özeti gösterilir.
2. **Matplotlib `FigureCanvasQTAgg` (`PerformanceTab`, `ui/performance_tab.py`):**
   - `facecolor=t["chart_bg"]`, ızgara `t["chart_grid"]`.
   - `apply_theme()` çağrıldığında önbellekteki `_last_history_rows` üzerinden yeniden çizilir; tüm KPI toplamları `Decimal` ile hesaplanır.
3. **Özel `QPainter` Grafikleri (`ui/portfolio_widgets.py`):**
   - `PortfolioDonutWidget`, `AllocationBar`, `MiniProgressBar`.
   - `QPainter.Antialiasing` açık; hover hit-testing ve merkez KPI etiketi destekli.
   - **Zorunlu kural:** `paintEvent()` içinde statik `TEXT_PRIMARY` / `BG_SURFACE` yerine dinamik `get_theme()` renkleri okunmalıdır.

### 6.6. Overlay, Hareket & Qt İş Parçacığı Güvenliği (`pyside6-qss` + `plutus-ui-craft`)
- **Animasyon ömrü:** Her `QPropertyAnimation` mutlaka widget üzerinde bir instance özelliği (`self._anim`) olarak tutulmalıdır (yerel değişken olursa GC tarafından kesilir).
- **Re-entrancy koruması:** Yeni animasyon başlatmadan önce `if self._anim.isRunning(): return` (veya temiz yön çevrimi) kontrolü yapılır.
- **Süre & Eğri:** `180ms–260ms`, `QEasingCurve.OutCubic` veya `QEasingCurve.OutQuart`. Canlı fiyat flaşları `live_flash_enabled` ayarına saygı duyar.
- **Canlı güncelleme performansı:** Canlı WebSocket / poll callback'leri içinde asla `style().unpolish()` / `polish()` veya tüm QSS yeniden yüklemesi yapılmaz; yalnızca değişen hücre/etiket değerleri güncellenir.
- **UI Thread güvenliği:** GUI thread üzerinde asla `time.sleep`, ağ isteği, SQLite yazımı, AI/OCR çağrısı veya PDF/Excel üretimi yapılmaz (`WorkerManager` + `QThread`).
- **Odak engellememe:** Yüzen `AIChatWidget` ve `AIStatusToast` klavye odağını örtmemeli ve `Esc` ile yönetilebilmelidir.

---

## 7. Mevcut Kod Tabanı Sapma Denetimi (Gerçek Ölçümler)

Tasarım sistemi oluşturulurken `ui/` klasöründe tespit edilen mevcut borç/sapma haritası:

- **Toplam inline `setStyleSheet()` çağrısı:** `460` adet (en yoğun: `main_window.py` 98, `dialogs.py` 93, `auth_dialogs.py` 56, `ocr_dialog.py` 44, `portfolio_widgets.py` 42, `settings_page.py` 40, `widgets.py` 37, `performance_tab.py` 29, `chat_widget.py` 16, `chart_dialog.py` 13).
- **Ham hex renk sayısı (`#RRGGBB`):** `portfolio_widgets.py` (116), `theme.py` (114), `auth_dialogs.py` (90), `dialogs.py` (77), `ocr_dialog.py` (48), `chat_widget.py` (41), `main_window.py` (31), `chart_dialog.py` (21), `performance_tab.py` (19), `settings_page.py` (15), `widgets.py` (8).
- **`ui/theme.py` dışında statik karanlık sabit kullanımı (`BG_*`, `TEXT_*`, `*_QSS`):**
  - `dialogs.py` (`BG_CANVAS`, `BG_SURFACE`, `BG_ELEVATED`, `TEXT_PRIMARY`, `TEXT_SECONDARY`, `TEXT_MUTED`, `INPUT_QSS`, `SCROLLBAR_QSS`, `SCROLLAREA_QSS`)
  - `main_window.py` (`BG_CANVAS`, `BG_SIDEBAR`, `BG_SURFACE`, `BG_ELEVATED`, `TEXT_PRIMARY`, `TEXT_SECONDARY`, `TEXT_MUTED`, `MAIN_WINDOW_QSS`, `SCROLLBAR_QSS`, `SCROLLAREA_QSS`)
  - `auth_dialogs.py`, `ocr_dialog.py`, `performance_tab.py`, `portfolio_widgets.py`, `widgets.py`, `chat_widget.py`, `chart_dialog.py`.
- **Somut Light-tema riski:** `PortfolioDonutWidget` ve `PortfolioSummaryPanel` gibi bileşenlerde statik koyu sabitlerin kalması, Light tema geçişinde kontrast düşmesine yol açabilir.

### Migrasyon Kuralları (Kademeli & Minimal Diff)
1. **Yeni kod:** Asla statik `BG_*`, `TEXT_*`, `INPUT_QSS`, `GHOST_BTN_QSS`, `MENU_QSS`, `SCROLLBAR_QSS` import etme; her zaman `get_theme()` ve `build_*_qss()` kullan.
2. **Mevcut dosyaya dokunulduğunda:** Yalnızca değiştirilen bileşeni `t = get_theme()` tokenlarına ve `apply_theme()` metoduna taşı; ilgisiz dosyaları topluca yeniden yazma.
3. **Eski sabitler:** `ui/theme.py` içindeki statik sabitler yalnızca tüm tüketiciler taşındığında kaldırılır.

---

## 8. Teslim Öncesi Kontrol Listesi (Plutus PyQt5 Pre-Delivery)

- [ ] Tüm renkler, kenarlıklar ve grafik arka planları `get_theme()` / `build_*_qss()` üzerinden geliyor; yeni statik dark sabit veya ham hex yok.
- [ ] Hem **Dark** hem **Light** temada metin kontrastı `>= 4.5:1`, odak/sınır ayrımı `>= 3:1` kontrol edildi.
- [ ] Fiyat, lot, maliyet, K/Z, yüzde ve tarih alanları `MONO_FONT` ile tabular ve Türkçe biçimde (`1.234,56`) gösteriliyor; kâr/zarar yalnızca renkle değil `+`/`-` işaretiyle de ayrışıyor.
- [ ] `QGraphicsDropShadowEffect` veya `QGraphicsOpacityEffect` kart/liste/scroll üzerine eklenmedi; yükseklik `border_top_glow` ile sağlandı.
- [ ] Her `QComboBox` için `apply_combo_view(combo)` çağrıldı (`34px` uniform satır yüksekliği).
- [ ] Yeni diyaloglar `FramelessDialogBase` miras alıyor; OS çerçeveli `QMessageBox` / `QInputDialog` / `QDialog` yok.
- [ ] Tüm ikon chrome öğeleri `VectorIconButton` / `QPainter` ile çizildi; UI chrome'da emoji yok.
- [ ] `QPropertyAnimation` nesneleri `self._anim` üzerinde tutuluyor, re-entrancy korumalı (`180–260ms`, `OutCubic`/`OutQuart`), canlı döngüde `unpolish/polish` veya `time.sleep` yok.
- [ ] `ChartDialog` üzerinde `WA_TranslucentBackground=False`, `WA_DeleteOnClose=True`, `setBackgroundColor`, `_request_seq` ve kapanışta geçici HTML temizliği korundu.
- [ ] Tüm parasal hesaplamalar `Decimal` ile yapıldı; ağ/SQLite/AI/OCR/PDF işleri `WorkerManager` + `QThread` işçilerine devredildi.
- [ ] Dosya yolları `resource_path` (`sys._MEIPASS`) / `APP_DATA_DIR` / `USER_DATA_DIR` ayrımına uygun ve tüm dosya G/Ç'leri `encoding="utf-8"`.

---

## 9. Motion, Interruptibility & Zero-Layout-Shift (PyQt5)

`ui-animation` ilkelerinin PyQt5 masaüstü karşılığı:

- **Yasaklı Boyut / Reflow Animasyonları:** `QPropertyAnimation` asla `b"minimumWidth"`, `b"maximumWidth"`, `b"minimumHeight"` veya `b"maximumHeight"` hedeflemez. Göstergeler sabit kutu içinde `QPainter` ile boyanan bir `pyqtProperty(float)` (ör. `_SlideIndicatorPill.pillWidth`, `ObsidianToggleSwitch.thumbOffset`) kullanır.
- **Süre & Eğri Tokenları:**
  - **Mikro etkileşimler** (toggle, slide pill): `150ms`, `QEasingCurve.OutCubic`.
  - **Drawer / Toast / Modal / Crossfade** (giriş / çıkış): `170ms–240ms`, `QEasingCurve.OutCubic`.
- **Kesilebilirlik (Interruptibility) Kuralları:**
  - Durum tıklamada anında değişir (`_drawer_open`, `_state`), animasyon asla tıklamayı kilitlemez veya sıraya almaz.
  - Yön değişiminde çalışan animasyon `stop()` edilir ve yeni animasyon **mevcut konum/değerden** başlar (`pos()`, `_pill_width`, `_offset`).
  - `LoginDialog._shake()` kesildiğinde orijinal `_shake_origin` korunur; pencere asla kaymaz.
  - `finished` callback'leri ve tek seferlik zamanlayıcılar (`AIStatusToast._auto_hide_timer`) eski/stale durumu koruyacak şekilde guard edilir.
- **Sıfır Layout-Shift (Veri Yoğun Yüzeyler):**
  - `StockLedgerRow`, `FavoriteLedgerRow` ve `AssetLedgerRow` üzerinde `_idle_qss` / `_hover_qss` hallerinde `border-left: 2px solid transparent;` rezerve edilir (`_focus_qss` ve `_analyzing_qss` `2px` sol vurgu ile 0px yatay kayma üretir).
  - Portföy tablo başlığı (`_col_hdr`) satırın `2px` sol kenarlığı + aktif `compact/standard` avatar genişliğiyle (`32px`/`38px`) piksel hizalı `_hdr_avatar_pad` kullanır ve başlık kontrastı `t['text_secondary']` seviyesinde tutulur.
  - Canlı değişen etiketler (`PerformanceTab.lbl_win_ratio`) `MONO_FONT` + sabit minimum genişlik (`84px`), metin değiştiren aksiyon butonları (`AIReportDialog.btn_copy`) sabit minimum genişlik (`108px`) kullanır.

---

## 10. Tamamlanan Fazlar ve Korunan Kısıtlar

`706055e..HEAD` aralığındaki tüm UI/UX modernizasyonu tamamlanmış ve `borsapanelyeni` dalında birleştirilmiştir:

- **Faz 1 — Portföy Kabuğu & Merkezi Tokenlar (`pages/portfolio.md`, checkpoint `510d7e8`):** `ui/theme.py` merkezi QSS builder'ları, `LeftSidebar`, `CustomTitleBar`, `PortfolioDonutWidget`, `PortfolioSummaryPanel`, `AllocationBar`, `StockLedgerRow`, canlı akış rozeti (`minWidth=98`, Light-mod kontrast + `:focus`), para birimi pill (`border: 1px solid transparent`).
- **Faz 2 — Analitik & Grafikler (`pages/analytics.md`, checkpoint `bb7d2be`):** `PerformanceTab` (`btn_mode_val` `minWidth=112`, mod/periyot `border: 1px solid transparent`, Matplotlib tema uyumu) ve `ChartDialog` (`_btn_close` kenarlık rezervasyonu, `apply_theme()`, Plotly tema senkronu).
- **Faz 3 — İkincil Sayfalar & Ayarlar (`pages/secondary-and-settings.md`, checkpoint `c36ed35`):** Temettü, Favoriler, Haberler, Varlıklar, Piyasalar, `FavoriteLedgerRow`, `AssetLedgerRow`, `ObsidianToggleSwitch`, `SettingsPage` ve `SegmentedControl` (`border: 1px solid transparent`, `btn_test_ai` `minWidth=108`).
- **Faz 4 — Modallar, Auth, OCR & Overlay'ler (`pages/dialogs-and-overlays.md`, checkpoint `f55b555`):** Temel/özellik dialogları, `ScreenshotImportDialog` (`btn_apply` `minWidth=156`), `LoginDialog` / `_ProfilePillButton` / `_ObsidianCheckBox` Light-mod uyumu, `AIChatWidget` (`btn_bubble` `:focus`), `AIStatusToast`, ölü koyu sabit temizliği ve `ui/theme.py` dışı sıfır statik import AST guard'ı.
- **Motion, Layout-Shift & Güvenlik Sertleştirme (`974504e..995a2af`, `8367079`):** Sıfır boyut/reflow animasyonu (`_SlideIndicatorPill`), kesilebilir `AIChatWidget` / `LoginDialog._shake` / `AIStatusToast`, satır odak ve canlı flaşta `2px` sol kenarlık rezervasyonu, koyu tema zarar pill `#F87171` (WCAG AA `>= 4.5:1`), `ChartDialog` `html.escape`, haber URL `urlparse` + `Qt.PlainText` (RSS ve AI raporu), canlı tick `lbl_hero_pl` QSS önbelleği.

### Korunan Kısıtlar
- **Dokunulmayan katmanlar:** `finance_engine.py`, `core/*`, `reporting.py`, `ui/workers.py`, `ui/config.py`, SQLite şeması, `requirements*`/bağımlılıklar, `app_data/` ve `user_data/` (`NON_UI_COUNT=0`, SHA-256 `DATA_MUTATED_COUNT=0`).
- **Korunan mimari sözleşmeler:** Tüm sınıf adları, `pyqtSignal` imzaları, `Decimal` parasal hesaplamaları, `apply_combo_view()`, `ChartDialog` WebEngine yaşam döngüsü (`WA_TranslucentBackground=False`, `WA_DeleteOnClose=True`, `_request_seq`, geçici HTML temizliği) ve sıfır `QGraphicsDropShadowEffect`/`QGraphicsOpacityEffect` kuralı.
