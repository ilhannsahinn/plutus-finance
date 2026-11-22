# -*- coding: utf-8 -*-
"""
Layer 4 Main Application Window (FinanceApp).
Orchestrates all tabs, base currency switching (TRY / USD / Gram Altın), portfolio search & sort,
Ctrl+K command palette, async AI analysis/export/update workers via WorkerManager,
floating AIChatWidget, and graceful shutdown.
Zero yfinance/sqlite3/requests/QMessageBox/QInputDialog/QGraphicsDropShadowEffect.
"""
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
import os
import subprocess
import sys
import webbrowser

from PyQt5 import sip
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QShortcut,
    QSizeGrip,
    QSizePolicy,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.portfolio_math import merge_portfolio_entries as _merge_entries, normalize_ticker, to_decimal
from ui.auth_dialogs import LogoutDialog
from ui.chart_dialog import ChartDialog
from ui.chat_widget import AIChatWidget
from ui.config import (
    APP_DIR,
    BIST100_TICKERS,
    MARKET_TICKER_MAP,
    get_gemini_api_key,
    load_app_data,
    save_app_data,
    save_gemini_api_key,
)
from ui.dialogs import (
    AIReportDialog,
    AddAssetDialog,
    AddStockDialog,
    CommandPaletteDialog,
    DividendCalendarDialog,
    EditStockDialog,
)
from ui.ocr_dialog import ScreenshotImportDialog
from ui.performance_tab import PerformanceTab
from ui.theme import (
    ACCENT_CYAN,
    ACCENT_EMERALD,
    ACCENT_GOLD,
    BG_CANVAS,
    BG_ELEVATED,
    BG_SURFACE,
    FX_ICONS,
    MAIN_WINDOW_QSS,
    MONO_FONT,
    MTL_ICONS,
    SCROLLAREA_QSS,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    TICKER_COLORS,
    apply_combo_view,
)
from ui.widgets import (
    CustomTitleBar,
    PlutusConfirmDialog,
    PlutusInputDialog,
    PlutusMenu,
    PlutusMessageDialog,
)
from ui.workers import (
    AIAnalysisWorker,
    ExportReportWorker,
    UpdateWorker,
    WorkerManager,
)


class FinanceApp(QMainWindow):
    """Main institutional desktop terminal window for Plutus."""

    def __init__(self, engine=None):
        super().__init__()
        self.engine = engine
        self.worker_manager = WorkerManager()
        self.logged_out = False
        self._pending_update = False
        self.base_currency = "TRY"
        self.portfolio_sort_mode = "weight_desc"
        self.portfolio_filter_text = ""
        self._previous_prices: dict = {}
        self.last_portfolio_data: dict = {}

        self.setWindowTitle("Plutus")
        self.setGeometry(100, 80, 1420, 900)
        self.setMinimumSize(1040, 680)
        self.setWindowFlags(Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, False)
        self.setStyleSheet(MAIN_WINDOW_QSS)

        self._init_ui()

        self.shortcut_cmd = QShortcut(QKeySequence("Ctrl+K"), self)
        self.shortcut_cmd.activated.connect(self.open_command_palette)

        self.start_update()

    # ── UI Construction ──

    def _init_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        central.setStyleSheet(f"background: {BG_CANVAS}; border-radius: 0;")
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Frameless Title Bar
        self.title_bar = CustomTitleBar(self)
        self.title_bar.command_palette_requested.connect(self.open_command_palette)
        self.title_bar.close_requested.connect(self._exit_app)
        layout.addWidget(self.title_bar)

        content_w = QWidget()
        content_lay = QVBoxLayout(content_w)
        content_lay.setContentsMargins(16, 12, 16, 12)
        content_lay.setSpacing(10)

        # Top Summary Header
        header = QHBoxLayout()
        v_info = QVBoxLayout()
        v_info.setSpacing(2)

        top_meta = QHBoxLayout()
        top_meta.setSpacing(10)
        lbl_hdr = QLabel("PORTFÖY ÖZETİ")
        lbl_hdr.setStyleSheet("color: #94A3B8; font-size: 10px; font-weight: 800; letter-spacing: 2px;")
        self.lbl_last_sync = QLabel("• Senkronize ediliyor...")
        self.lbl_last_sync.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 10px; font-family: {MONO_FONT};")
        top_meta.addWidget(lbl_hdr)
        top_meta.addWidget(self.lbl_last_sync)
        top_meta.addStretch()

        vals_row = QHBoxLayout()
        vals_row.setSpacing(24)

        v_stock = QVBoxLayout()
        v_stock.setSpacing(1)
        lbl_st_t = QLabel("👑 HİSSE PORTFÖY DEĞERİ")
        lbl_st_t.setStyleSheet(f"color: {ACCENT_GOLD}; font-size: 10px; font-weight: 800; letter-spacing: 1.5px;")
        self.lbl_info = QLabel("Yükleniyor...")
        self.lbl_info.setStyleSheet(f"font-size: 22px; font-weight: 800; color: {ACCENT_EMERALD}; font-family: {MONO_FONT};")
        v_stock.addWidget(lbl_st_t)
        v_stock.addWidget(self.lbl_info)

        div = QLabel("|")
        div.setStyleSheet("color: rgba(255,255,255,0.10); font-size: 26px; padding: 0 4px;")
        div.setAlignment(Qt.AlignVCenter)

        v_total = QVBoxLayout()
        v_total.setSpacing(1)
        lbl_tot_t = QLabel("💰 NET TOPLAM VARLIĞIM (HİSSE + DÖVİZ/ALTIN)")
        lbl_tot_t.setStyleSheet("color: #64748B; font-size: 10px; font-weight: 800; letter-spacing: 1px;")
        self.lbl_total = QLabel("-")
        self.lbl_total.setStyleSheet(f"font-size: 22px; font-weight: 800; color: {ACCENT_CYAN}; font-family: {MONO_FONT};")
        v_total.addWidget(lbl_tot_t)
        v_total.addWidget(self.lbl_total)

        vals_row.addLayout(v_stock)
        vals_row.addWidget(div)
        vals_row.addLayout(v_total)

        v_info.addLayout(top_meta)
        v_info.addLayout(vals_row)
        header.addLayout(v_info)
        header.addStretch()

        # Base Currency Switcher
        curr_frame = QFrame()
        curr_frame.setStyleSheet(
            f"QFrame {{ background-color: {BG_SURFACE}; border: 1px solid rgba(255,255,255,0.08); border-radius: 8px; }}"
        )
        curr_lay = QHBoxLayout(curr_frame)
        curr_lay.setContentsMargins(4, 4, 4, 4)
        curr_lay.setSpacing(4)
        self.currency_buttons = {}
        for c_code, c_label in (("TRY", "₺ TRY"), ("USD", "$ USD"), ("GOLD", "🪙 ALTIN")):
            b = QPushButton(c_label)
            b.setCursor(Qt.PointingHandCursor)
            b.setFixedHeight(28)
            b.clicked.connect(lambda _, cc=c_code: self.set_base_currency(cc))
            self.currency_buttons[c_code] = b
            curr_lay.addWidget(b)
        self._update_currency_button_styles()
        header.addWidget(curr_frame)

        self.btn_refresh = QPushButton("🔄 VERİLERİ GÜNCELLE")
        self.btn_refresh.setObjectName("ActionBtn")
        self.btn_refresh.setCursor(Qt.PointingHandCursor)
        self.btn_refresh.clicked.connect(self.start_update)
        header.addWidget(self.btn_refresh)

        btn_logout = QPushButton("🚶 ÇIKIŞ")
        btn_logout.setObjectName("LogoutBtn")
        btn_logout.setCursor(Qt.PointingHandCursor)
        btn_logout.setStyleSheet(
            f"QPushButton#LogoutBtn {{ background: {BG_SURFACE}; color: #EF4444; border: 1px solid rgba(239,68,68,0.45); "
            "border-radius: 7px; padding: 8px 14px; font-size: 11px; font-weight: 700; } "
            "QPushButton#LogoutBtn:hover { background: rgba(239,68,68,0.16); border-color: #EF4444; }"
        )
        btn_logout.clicked.connect(self._logout)
        header.addWidget(btn_logout)

        content_lay.addLayout(header)
        self.tabs = QTabWidget()
        content_lay.addWidget(self.tabs, 1)

        # Frameless resize grip footer
        grip_row = QHBoxLayout()
        grip_row.setContentsMargins(0, 0, 0, 0)
        grip_row.addStretch()
        grip_row.addWidget(QSizeGrip(self))
        content_lay.addLayout(grip_row)
        layout.addWidget(content_w, 1)

        self._build_portfolio_tab()
        self._build_dividends_tab()
        self._build_favorites_tab()
        self._build_news_tab()
        self._build_assets_tab()
        self._build_market_tab()
        self.performance_tab = PerformanceTab(self)
        self.tabs.addTab(self.performance_tab, "📊 PERFORMANS ANALİZİ")

        # Floating Plutus AI Chat Widget
        self.chat_widget = AIChatWidget(self.engine, self._build_portfolio_ai_context, central)
        self.chat_widget.request_api_key.connect(self.set_gemini_api_key)

    def _build_portfolio_tab(self):
        self.stock_tab = QWidget()
        vbox = QVBoxLayout(self.stock_tab)
        vbox.setContentsMargins(0, 0, 0, 0)
        vbox.setSpacing(0)

        top_bar = QWidget()
        top_bar.setStyleSheet(f"background: {BG_SURFACE}; border-bottom: 1px solid rgba(255,255,255,0.07);")
        top_lay = QHBoxLayout(top_bar)
        top_lay.setContentsMargins(16, 10, 16, 10)
        top_lay.setSpacing(10)

        lbl_port = QLabel("📈  PORTFÖY DETAYLARI")
        lbl_port.setStyleSheet(f"color: {ACCENT_CYAN}; font-size: 13px; font-weight: 800; letter-spacing: 1px;")

        self.inp_port_filter = QLineEdit()
        self.inp_port_filter.setPlaceholderText("🔍 Hisse filtrele...")
        self.inp_port_filter.setFixedWidth(165)
        self.inp_port_filter.setFixedHeight(32)
        self.inp_port_filter.setStyleSheet(
            f"QLineEdit {{ background: {BG_CANVAS}; color: {TEXT_PRIMARY}; border: 1px solid rgba(255,255,255,0.09); "
            "border-radius: 7px; padding: 0 10px; font-size: 12px; } QLineEdit:focus { border-color: #38BDF8; }"
        )
        self.inp_port_filter.textChanged.connect(self._on_portfolio_filter_changed)

        self.combo_port_sort = QComboBox()
        self.combo_port_sort.setFixedHeight(32)
        self.combo_port_sort.addItem("Sırala: Portföy Payı (Yüksek → Düşük)", "weight_desc")
        self.combo_port_sort.addItem("Sırala: Toplam Kâr/Zarar (Yüksek → Düşük)", "pl_desc")
        self.combo_port_sort.addItem("Sırala: Kâr/Zarar % (Yüksek → Düşük)", "pl_pct_desc")
        self.combo_port_sort.addItem("Sırala: Günlük Değişim % (Yüksek → Düşük)", "daily_desc")
        self.combo_port_sort.addItem("Sırala: Alfabetik (A → Z)", "alpha_asc")
        apply_combo_view(self.combo_port_sort)
        self.combo_port_sort.currentIndexChanged.connect(self._on_portfolio_sort_changed)

        btn_ocr = QPushButton("📸 GÖRSELDEN EKLE")
        btn_ocr.setCursor(Qt.PointingHandCursor)
        btn_ocr.setToolTip("Midas / Banka ekran görüntünüzü Ctrl+V ile yapıştırıp hisseleri otomatik aktarın")
        btn_ocr.setStyleSheet(
            "QPushButton { background: rgba(139,92,246,0.20); color: #C4B5FD; border: 1px solid rgba(167,139,250,0.45); "
            "padding: 7px 14px; border-radius: 7px; font-weight: 800; font-size: 12px; } "
            "QPushButton:hover { background: #7C3AED; color: white; border-color: #A78BFA; }"
        )
        btn_ocr.clicked.connect(self.open_screenshot_import)

        btn_add = QPushButton("➕ YENİ HİSSE EKLE")
        btn_add.setCursor(Qt.PointingHandCursor)
        btn_add.setStyleSheet(
            "QPushButton { background: #0EA5E9; color: white; padding: 7px 14px; border-radius: 7px; font-weight: 700; font-size: 12px; } "
            "QPushButton:hover { background: #0284C7; }"
        )
        btn_add.clicked.connect(self.add_stock_ui)

        btn_pdf = QPushButton("📕 PDF RAPOR")
        btn_pdf.setCursor(Qt.PointingHandCursor)
        btn_pdf.setStyleSheet(
            "QPushButton { background: rgba(239,68,68,0.16); color: #EF4444; border: 1px solid rgba(239,68,68,0.4); "
            "padding: 7px 13px; border-radius: 7px; font-weight: 700; font-size: 12px; } "
            "QPushButton:hover { background: #EF4444; color: white; }"
        )
        btn_pdf.clicked.connect(lambda: self.export_portfolio("pdf"))

        btn_excel = QPushButton("📗 EXCEL ÇIKTI")
        btn_excel.setCursor(Qt.PointingHandCursor)
        btn_excel.setStyleSheet(
            "QPushButton { background: rgba(16,185,129,0.16); color: #10B981; border: 1px solid rgba(16,185,129,0.4); "
            "padding: 7px 13px; border-radius: 7px; font-weight: 700; font-size: 12px; } "
            "QPushButton:hover { background: #10B981; color: white; }"
        )
        btn_excel.clicked.connect(lambda: self.export_portfolio("excel"))

        top_lay.addWidget(lbl_port)
        top_lay.addSpacing(8)
        top_lay.addWidget(self.inp_port_filter)
        top_lay.addWidget(self.combo_port_sort)
        top_lay.addStretch()
        top_lay.addWidget(btn_pdf)
        top_lay.addWidget(btn_excel)
        top_lay.addWidget(btn_ocr)
        top_lay.addWidget(btn_add)
        vbox.addWidget(top_bar)

        self.port_scroll = QScrollArea()
        self.port_scroll.setWidgetResizable(True)
        self.port_scroll.setStyleSheet(SCROLLAREA_QSS)
        self.port_inner = QWidget()
        self.port_inner.setStyleSheet(f"background: {BG_CANVAS};")
        self.port_vbox = QVBoxLayout(self.port_inner)
        self.port_vbox.setSpacing(8)
        self.port_vbox.setContentsMargins(12, 12, 12, 12)
        self.port_vbox.addStretch()
        self.port_scroll.setWidget(self.port_inner)
        vbox.addWidget(self.port_scroll)
        self.tabs.addTab(self.stock_tab, "📈 HİSSE PORTFÖYÜ")

    def _build_dividends_tab(self):
        self.div_tab = QWidget()
        div_layout = QVBoxLayout(self.div_tab)
        div_layout.setContentsMargins(0, 0, 0, 0)
        div_layout.setSpacing(0)

        top_w = QWidget()
        top_lay = QVBoxLayout(top_w)
        top_lay.setContentsMargins(0, 0, 0, 0)
        top_lay.setSpacing(0)

        d_header = QWidget()
        d_header.setStyleSheet(
            "background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #065F46, stop:1 #10B981); border-radius: 10px; margin: 8px;"
        )
        d_header.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        dh_lay = QVBoxLayout(d_header)
        dh_lay.setContentsMargins(12, 10, 12, 10)
        dh_lay.setSpacing(2)

        lbl_dh = QLabel("💵 TAHMİNİ PASİF GELİR SAYACI")
        lbl_dh.setAlignment(Qt.AlignCenter)
        lbl_dh.setStyleSheet("color: #D1FAE5; font-size: 11px; font-weight: 800; letter-spacing: 1px; background: transparent;")

        self.lbl_total_div_year = QLabel("0.00 TL")
        self.lbl_total_div_year.setAlignment(Qt.AlignCenter)
        self.lbl_total_div_year.setStyleSheet(
            f"color: #FFFFFF; font-size: 25px; font-weight: 800; font-family: {MONO_FONT}; background: transparent;"
        )

        self.lbl_total_div_month = QLabel("Aylık Ortalama: 0.00 TL")
        self.lbl_total_div_month.setAlignment(Qt.AlignCenter)
        self.lbl_total_div_month.setStyleSheet(
            f"color: #A7F3D0; font-size: 12px; font-weight: 700; font-family: {MONO_FONT}; background: transparent;"
        )

        dh_lay.addWidget(lbl_dh)
        dh_lay.addWidget(self.lbl_total_div_year)
        dh_lay.addWidget(self.lbl_total_div_month)
        top_lay.addWidget(d_header)

        cal_box = QWidget()
        cal_box.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        cal_lay = QVBoxLayout(cal_box)
        cal_lay.setContentsMargins(8, 0, 8, 4)
        cal_lay.setSpacing(4)

        cal_hdr = QHBoxLayout()
        lbl_cal = QLabel("📅 TEMETTÜ TAKVİMİ (Tahmini Aylar)")
        lbl_cal.setStyleSheet("color: #CBD5E1; font-size: 11px; font-weight: 800; margin-left: 4px;")
        btn_cal = QPushButton("BIST100 Takvimini Aç 👆")
        btn_cal.setCursor(Qt.PointingHandCursor)
        btn_cal.setStyleSheet(
            "QPushButton { background: #0EA5E9; color: white; border-radius: 6px; padding: 5px 12px; font-weight: 700; font-size: 11px; } "
            "QPushButton:hover { background: #0284C7; }"
        )
        btn_cal.clicked.connect(self.open_bist_calendar)
        cal_hdr.addWidget(lbl_cal)
        cal_hdr.addStretch()
        cal_hdr.addWidget(btn_cal)
        cal_lay.addLayout(cal_hdr)

        self.cal_scroll = QScrollArea()
        self.cal_scroll.setWidgetResizable(True)
        self.cal_scroll.setFixedHeight(92)
        self.cal_scroll.setStyleSheet(SCROLLAREA_QSS)
        self.cal_inner = QWidget()
        self.cal_inner.setStyleSheet("background: transparent;")
        self.cal_hbox = QHBoxLayout(self.cal_inner)
        self.cal_hbox.setSpacing(8)
        self.cal_hbox.setContentsMargins(4, 2, 4, 4)
        self.cal_hbox.addStretch()
        self.cal_scroll.setWidget(self.cal_inner)
        cal_lay.addWidget(self.cal_scroll)

        top_lay.addWidget(cal_box)
        div_layout.addWidget(top_w)

        self.div_scroll = QScrollArea()
        self.div_scroll.setWidgetResizable(True)
        self.div_scroll.setStyleSheet(SCROLLAREA_QSS)
        self.div_inner = QWidget()
        self.div_inner.setStyleSheet(f"background: {BG_CANVAS};")
        self.div_vbox = QVBoxLayout(self.div_inner)
        self.div_vbox.setSpacing(8)
        self.div_vbox.setContentsMargins(10, 6, 10, 10)
        self.div_vbox.addStretch()
        self.div_scroll.setWidget(self.div_inner)
        div_layout.addWidget(self.div_scroll, 1)
        self.tabs.addTab(self.div_tab, "🏆 HEDEFLER VE TEMETTÜ")

    def _build_favorites_tab(self):
        self.fav_tab = QWidget()
        fav_layout = QVBoxLayout(self.fav_tab)
        fav_layout.setContentsMargins(0, 0, 0, 0)
        fav_layout.setSpacing(0)

        fav_header = QWidget()
        fav_header.setStyleSheet(f"background: {BG_SURFACE}; border: 1px solid rgba(255,255,255,0.07); border-radius: 10px; margin: 8px;")
        fh_lay = QHBoxLayout(fav_header)
        fh_lay.setContentsMargins(14, 9, 14, 9)
        lbl_fh = QLabel("⭐  TAKİP LİSTEM")
        lbl_fh.setStyleSheet(f"color: {ACCENT_GOLD}; font-size: 13px; font-weight: 800; letter-spacing: 1px; border: none;")
        self.combo_fav_add = QComboBox()
        self.combo_fav_add.setEditable(True)
        self.combo_fav_add.addItems(BIST100_TICKERS)
        apply_combo_view(self.combo_fav_add)
        btn_fav_add = QPushButton("⭐ EKLE")
        btn_fav_add.setObjectName("ActionBtn")
        btn_fav_add.setCursor(Qt.PointingHandCursor)
        btn_fav_add.clicked.connect(self.add_manual_favorite)
        fh_lay.addWidget(lbl_fh)
        fh_lay.addStretch()
        fh_lay.addWidget(QLabel("Ekle:", styleSheet="border: none; color: #94A3B8;"))
        fh_lay.addWidget(self.combo_fav_add)
        fh_lay.addWidget(btn_fav_add)
        fav_layout.addWidget(fav_header)

        self.fav_scroll = QScrollArea()
        self.fav_scroll.setWidgetResizable(True)
        self.fav_scroll.setStyleSheet(SCROLLAREA_QSS)
        self.fav_inner = QWidget()
        self.fav_inner.setStyleSheet(f"background: {BG_CANVAS};")
        self.fav_vbox = QVBoxLayout(self.fav_inner)
        self.fav_vbox.setSpacing(8)
        self.fav_vbox.setContentsMargins(10, 6, 10, 10)
        self.fav_vbox.addStretch()
        self.fav_scroll.setWidget(self.fav_inner)
        fav_layout.addWidget(self.fav_scroll, 1)
        self.tabs.addTab(self.fav_tab, "⭐ FAVORİLERİM")

    def _build_news_tab(self):
        self.news_tab = QWidget()
        n_layout = QVBoxLayout(self.news_tab)
        n_layout.setContentsMargins(0, 0, 0, 0)
        n_layout.setSpacing(0)

        n_header = QWidget()
        n_header.setStyleSheet(f"background: {BG_SURFACE}; border: 1px solid rgba(255,255,255,0.07); border-radius: 10px; margin: 8px;")
        nh_lay = QHBoxLayout(n_header)
        nh_lay.setContentsMargins(16, 10, 16, 10)
        lbl_nh = QLabel("📰  FAVORİ VE PORTFÖY HİSSELERİNDEN SON HABERLER")
        lbl_nh.setStyleSheet(f"color: {ACCENT_CYAN}; font-size: 13px; font-weight: 800; letter-spacing: 1px; border: none;")
        self.lbl_news_count = QLabel("")
        self.lbl_news_count.setStyleSheet("color: #94A3B8; font-size: 11px; border: none;")
        nh_lay.addWidget(lbl_nh)
        nh_lay.addStretch()
        nh_lay.addWidget(self.lbl_news_count)
        n_layout.addWidget(n_header)

        self.news_scroll = QScrollArea()
        self.news_scroll.setWidgetResizable(True)
        self.news_scroll.setStyleSheet(SCROLLAREA_QSS)
        self.news_inner = QWidget()
        self.news_inner.setStyleSheet(f"background: {BG_CANVAS};")
        self.news_vbox = QVBoxLayout(self.news_inner)
        self.news_vbox.setSpacing(8)
        self.news_vbox.setContentsMargins(10, 6, 10, 10)
        self.news_vbox.addStretch()
        self.news_scroll.setWidget(self.news_inner)
        n_layout.addWidget(self.news_scroll, 1)
        self.tabs.addTab(self.news_tab, "📰 HİSSE HABERLERİ")

    def _build_assets_tab(self):
        self.asset_tab = QWidget()
        a_layout = QVBoxLayout(self.asset_tab)
        a_layout.setContentsMargins(0, 0, 0, 0)
        a_layout.setSpacing(0)

        a_header = QWidget()
        a_header.setStyleSheet(f"background: {BG_SURFACE}; border: 1px solid rgba(255,255,255,0.07); border-radius: 10px; margin: 8px;")
        ah_lay = QHBoxLayout(a_header)
        ah_lay.setContentsMargins(16, 10, 16, 10)
        lbl_ah = QLabel("💰  ALTIN VE DÖVİZ VARLIKLARIM")
        lbl_ah.setStyleSheet(f"color: {ACCENT_CYAN}; font-size: 13px; font-weight: 800; letter-spacing: 1px; border: none;")

        btn_ocr = QPushButton("📸 GÖRSELDEN EKLE")
        btn_ocr.setCursor(Qt.PointingHandCursor)
        btn_ocr.setStyleSheet(
            "QPushButton { background: rgba(139,92,246,0.20); color: #C4B5FD; border: 1px solid rgba(167,139,250,0.45); "
            "padding: 7px 14px; border-radius: 7px; font-weight: 800; font-size: 12px; } "
            "QPushButton:hover { background: #7C3AED; color: white; border-color: #A78BFA; }"
        )
        btn_ocr.clicked.connect(self.open_screenshot_import)

        btn_add_a = QPushButton("➕ VARLIK EKLE")
        btn_add_a.setObjectName("ActionBtn")
        btn_add_a.setCursor(Qt.PointingHandCursor)
        btn_add_a.clicked.connect(self.add_asset_ui)

        ah_lay.addWidget(lbl_ah)
        ah_lay.addStretch()
        ah_lay.addWidget(btn_ocr)
        ah_lay.addWidget(btn_add_a)
        a_layout.addWidget(a_header)

        self.asset_scroll = QScrollArea()
        self.asset_scroll.setWidgetResizable(True)
        self.asset_scroll.setStyleSheet(SCROLLAREA_QSS)
        self.asset_inner = QWidget()
        self.asset_inner.setStyleSheet(f"background: {BG_CANVAS};")
        self.asset_vbox = QVBoxLayout(self.asset_inner)
        self.asset_vbox.setSpacing(8)
        self.asset_vbox.setContentsMargins(10, 6, 10, 10)
        self.asset_vbox.addStretch()
        self.asset_scroll.setWidget(self.asset_inner)
        a_layout.addWidget(self.asset_scroll, 1)
        self.tabs.addTab(self.asset_tab, "💱 DÖVİZ & DEĞERLİ MADEN")

    def _build_market_tab(self):
        self.market_tab = QWidget()
        m_layout = QVBoxLayout(self.market_tab)
        m_layout.setContentsMargins(0, 0, 0, 0)
        m_layout.setSpacing(0)

        mkt_header = QWidget()
        mkt_header.setStyleSheet(f"background: {BG_SURFACE}; border: 1px solid rgba(255,255,255,0.07); border-radius: 10px; margin: 8px;")
        mkh_lay = QHBoxLayout(mkt_header)
        mkh_lay.setContentsMargins(16, 10, 16, 10)
        lbl_mkh = QLabel("💵  CANLI PİYASA VERİLERİ")
        lbl_mkh.setStyleSheet(f"color: {ACCENT_CYAN}; font-size: 13px; font-weight: 800; letter-spacing: 1px; border: none;")
        mkh_lay.addWidget(lbl_mkh)
        mkh_lay.addStretch()
        m_layout.addWidget(mkt_header)

        mkt_scroll = QScrollArea()
        mkt_scroll.setWidgetResizable(True)
        mkt_scroll.setStyleSheet(SCROLLAREA_QSS)
        mkt_inner = QWidget()
        mkt_inner.setStyleSheet(f"background: {BG_CANVAS};")
        mkt_inner_lay = QVBoxLayout(mkt_inner)
        mkt_inner_lay.setContentsMargins(10, 8, 10, 10)
        mkt_inner_lay.setSpacing(14)

        lbl_fx = QLabel("💱  DÖVİZ KURLARI")
        lbl_fx.setStyleSheet("color: #94A3B8; font-size: 11px; font-weight: 800; letter-spacing: 1.5px; padding-left: 2px;")
        mkt_inner_lay.addWidget(lbl_fx)

        self.forex_grid_widget = QWidget()
        self.forex_grid_widget.setStyleSheet("background: transparent;")
        self.forex_grid = QGridLayout(self.forex_grid_widget)
        self.forex_grid.setSpacing(8)
        mkt_inner_lay.addWidget(self.forex_grid_widget)

        lbl_mt = QLabel("🪩  ALTIN & DEĞERLİ MADENLER")
        lbl_mt.setStyleSheet("color: #94A3B8; font-size: 11px; font-weight: 800; letter-spacing: 1.5px; padding-left: 2px;")
        mkt_inner_lay.addWidget(lbl_mt)

        self.metals_grid_widget = QWidget()
        self.metals_grid_widget.setStyleSheet("background: transparent;")
        self.metals_grid = QGridLayout(self.metals_grid_widget)
        self.metals_grid.setSpacing(8)
        mkt_inner_lay.addWidget(self.metals_grid_widget)
        mkt_inner_lay.addStretch()

        mkt_scroll.setWidget(mkt_inner)
        m_layout.addWidget(mkt_scroll, 1)
        self.tabs.addTab(self.market_tab, "💵 PİYASA VERİLERİ")

    # ── Events & Lifecycle ──

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "chat_widget"):
            self.chat_widget.reposition()

    def _exit_app(self):
        self.logged_out = False
        self.close()

    def _logout(self):
        dlg = LogoutDialog(self)
        if dlg.exec_() == LogoutDialog.Accepted:
            self.logged_out = True
            self.close()

    def closeEvent(self, event):
        for ch in self.findChildren(ChartDialog):
            ch.close()
        self.worker_manager.shutdown_all()
        if hasattr(self, "chat_widget"):
            self.chat_widget.shutdown()
        super().closeEvent(event)

    # ── Command Palette & Currency Switcher ──

    def open_command_palette(self):
        dlg = CommandPaletteDialog(self)
        dlg.command_triggered.connect(self._handle_command_palette)
        dlg.exec_()

    def _handle_command_palette(self, action: str, val):
        if action == "chart":
            ChartDialog(self.engine, str(val), self)
        elif action == "ai":
            self.run_ai_analysis(str(val))
        elif action == "cmd":
            if val == "import_screenshot":
                self.open_screenshot_import()
            elif val == "add_stock":
                self.add_stock_ui()
            elif val == "add_asset":
                self.add_asset_ui()
            elif val == "bist_calendar":
                self.open_bist_calendar()
            elif val == "refresh":
                self.start_update()
            elif val == "set_api_key":
                self.set_gemini_api_key()
        elif action == "currency":
            self.set_base_currency(str(val))
        elif action == "tab":
            idx = int(val)
            if 0 <= idx < self.tabs.count():
                self.tabs.setCurrentIndex(idx)

    def _update_currency_button_styles(self):
        active_qss = (
            "QPushButton { background: #0EA5E9; color: #FFFFFF; border: 1px solid #38BDF8; "
            "border-radius: 6px; padding: 0 10px; font-size: 11px; font-weight: 800; }"
        )
        idle_qss = (
            "QPushButton { background: transparent; color: #94A3B8; border: none; "
            "border-radius: 6px; padding: 0 10px; font-size: 11px; font-weight: 700; } "
            f"QPushButton:hover {{ background: {BG_ELEVATED}; color: #F8FAFC; }}"
        )
        for code, btn in self.currency_buttons.items():
            btn.setStyleSheet(active_qss if code == self.base_currency else idle_qss)

    def set_base_currency(self, currency_code: str):
        if currency_code not in ("TRY", "USD", "GOLD"):
            return
        self.base_currency = currency_code
        self._update_currency_button_styles()
        if self.last_portfolio_data:
            self._render_all_views(self.last_portfolio_data, is_live_refresh=False)

    def _get_currency_divisor_and_symbol(self) -> tuple:
        """Returns (divisor, symbol) — falls back cleanly to (1.0, 'TL') if FX/Gold rate is 0."""
        m = self.last_portfolio_data.get("market", {}) if self.last_portfolio_data else {}
        if self.base_currency == "USD":
            usd = to_decimal(m.get("Döviz", {}).get("Dolar", 0), "0")
            if usd > Decimal("0"):
                return float(usd), "USD"
            return 1.0, "TL"
        if self.base_currency == "GOLD":
            gold = to_decimal(m.get("Madenler", {}).get("Gram Altın", 0), "0")
            if gold > Decimal("0"):
                return float(gold), "Gr Altın"
            return 1.0, "TL"
        return 1.0, "TL"

    def format_currency(self, val_tl, decimals: int = 2, signed: bool = False) -> str:
        div, sym = self._get_currency_divisor_and_symbol()
        val_d = to_decimal(val_tl, "0")
        div_d = to_decimal(div, "1")
        converted = (val_d / div_d) if div_d > Decimal("0") else Decimal("0")
        q = Decimal("1") if decimals == 0 else Decimal("1").scaleb(-decimals)
        rounded = float(converted.quantize(q, rounding=ROUND_HALF_UP))
        sign_prefix = "+" if (signed and rounded > 0) else ""
        return f"{sign_prefix}{rounded:,.{decimals}f} {sym}"

    # ── Data Update & Rendering ──

    def start_update(self):
        if self.worker_manager.has_running(UpdateWorker):
            self._pending_update = True
            return
        self._pending_update = False
        self.lbl_last_sync.setText("• Piyasa verileri güncelleniyor...")
        self.btn_refresh.setEnabled(False)
        w = UpdateWorker(self.engine, self)
        w.data_ready.connect(self._on_update_finished)
        w.error_occurred.connect(self._on_update_error)
        self.worker_manager.start(w)

    def _on_update_error(self, msg: str):
        self.btn_refresh.setEnabled(True)
        self.lbl_last_sync.setText(f"• ⚠ Güncelleme hatası: {msg}")
        if self._pending_update:
            self._pending_update = False
            self.start_update()

    def _on_update_finished(self, data: dict):
        self.btn_refresh.setEnabled(True)
        self.last_portfolio_data = data
        self._render_all_views(data, is_live_refresh=True)
        if self._pending_update:
            self._pending_update = False
            self.start_update()

    def _render_all_views(self, data: dict, is_live_refresh: bool = False):
        s = data.get("summary", {})
        details = data.get("details", [])
        m = data.get("market", {})
        user_assets = data.get("user_assets", {})
        news = data.get("news", [])
        fav_details = data.get("favorites_details", [])
        total_hisse_dec = to_decimal(s.get("total_value", 0), "0")
        total_div_dec = to_decimal(s.get("annual_dividend", 0), "0")
        ts = s.get("timestamp", datetime.now().strftime("%H:%M:%S"))

        usd_rate = float(to_decimal(m.get("Döviz", {}).get("Dolar", 0), "0"))
        gold_rate = float(to_decimal(m.get("Madenler", {}).get("Gram Altın", 0), "0"))
        self.lbl_last_sync.setText(
            f"• Son Güncelleme: {ts}   |   USD: {usd_rate:,.2f} ₺   •   Gr Altın: {gold_rate:,.0f} ₺"
        )

        # Compute total assets via Decimal
        total_asset_dec = Decimal("0.00")
        fx_map = m.get("Döviz", {})
        mtl_map = m.get("Madenler", {})
        for name, qty in user_assets.items():
            unit_p = to_decimal(fx_map.get(name, mtl_map.get(name, 0)), "0")
            total_asset_dec += to_decimal(qty, "0") * unit_p

        self.lbl_info.setText(self.format_currency(total_hisse_dec))
        self.lbl_total.setText(self.format_currency(total_hisse_dec + total_asset_dec))

        self.populate_portfolio(details, float(total_hisse_dec), is_live_refresh=is_live_refresh)
        self.populate_dividends(details, float(total_div_dec), data.get("dividend_calendar"))
        self.populate_favorites(fav_details)
        self.populate_assets(user_assets, fx_map, mtl_map)

        if is_live_refresh:
            self.populate_news(news)
            self.populate_market(fx_map, mtl_map)

        div, sym = self._get_currency_divisor_and_symbol()
        self.performance_tab.update_kpis(details, self.format_currency)
        self.performance_tab.update_history_chart(data.get("history_rows", []), div, sym, self.base_currency)

    # ── Stock Portfolio Tab Population ──

    def _on_portfolio_filter_changed(self, text: str):
        self.portfolio_filter_text = (text or "").strip().upper()
        if self.last_portfolio_data:
            s = self.last_portfolio_data.get("summary", {})
            self.populate_portfolio(self.last_portfolio_data.get("details", []), s.get("total_value", 0), is_live_refresh=False)

    def _on_portfolio_sort_changed(self, _idx: int):
        self.portfolio_sort_mode = self.combo_port_sort.currentData() or "weight_desc"
        if self.last_portfolio_data:
            s = self.last_portfolio_data.get("summary", {})
            self.populate_portfolio(self.last_portfolio_data.get("details", []), s.get("total_value", 0), is_live_refresh=False)

    def populate_portfolio(self, details: list, total_hisse_val: float, is_live_refresh: bool = False):
        while self.port_vbox.count() > 1:
            item = self.port_vbox.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if not details:
            lbl = QLabel("📉 Henüz hiçbir hisse eklemediniz.\nYukarıdan 'Yeni Hisse Ekle', '📸 Görselden Ekle' veya Ctrl+K kullanabilirsiniz.")
            lbl.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 13px; padding: 32px;")
            lbl.setAlignment(Qt.AlignCenter)
            self.port_vbox.insertWidget(0, lbl)
            return

        q = self.portfolio_filter_text
        filtered = [it for it in details if not q or q in str(it.get("ticker", "")).replace(".IS", "").upper()]

        sort_mode = self.portfolio_sort_mode
        if sort_mode == "pl_desc":
            filtered.sort(key=lambda x: float(to_decimal(x.get("profit_loss", 0), "0")), reverse=True)
        elif sort_mode == "pl_pct_desc":
            filtered.sort(key=lambda x: float(to_decimal(x.get("profit_loss_pct", 0), "0")), reverse=True)
        elif sort_mode == "daily_desc":
            filtered.sort(key=lambda x: float(to_decimal(x.get("daily_change_pct", 0), "0")), reverse=True)
        elif sort_mode == "alpha_asc":
            filtered.sort(key=lambda x: str(x.get("ticker", "")))
        else:
            filtered.sort(key=lambda x: float(to_decimal(x.get("total_val", 0), "0")), reverse=True)

        if not filtered:
            lbl = QLabel(f"🔍 '{q}' aramasıyla eşleşen portföy hissesi bulunamadı.")
            lbl.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 13px; padding: 28px;")
            lbl.setAlignment(Qt.AlignCenter)
            self.port_vbox.insertWidget(0, lbl)
            return

        tot_hisse_d = to_decimal(total_hisse_val, "0")

        for item in filtered:
            ticker = str(item.get("ticker", ""))
            clean = ticker.replace(".IS", "")
            price_d = to_decimal(item.get("price", 0), "0")
            lot = int(to_decimal(item.get("lot", 0), "0"))
            cost_d = to_decimal(item.get("cost", 0), "0")
            total_val_d = to_decimal(item.get("total_val", 0), "0")
            pl_d = to_decimal(item.get("profit_loss", 0), "0")
            pl_pct = float(to_decimal(item.get("profit_loss_pct", 0), "0"))
            daily_chg = float(to_decimal(item.get("daily_change_pct", 0), "0"))
            port_pct = float((total_val_d / tot_hisse_d) * Decimal("100")) if tot_hisse_d > Decimal("0") else 0.0

            pl_clr = "#10B981" if pl_d >= Decimal("0") else "#EF4444"
            pl_sym = "+" if pl_d >= Decimal("0") else ""
            chg_clr = "#10B981" if daily_chg >= 0 else "#EF4444"
            chg_sym = "+" if daily_chg >= 0 else ""

            base_qss = (
                f"QFrame {{ background-color: {BG_SURFACE}; border: 1px solid rgba(255,255,255,0.07); "
                f"border-top: 1px solid rgba(255,255,255,0.12); border-left: 4px solid {pl_clr}; border-radius: 9px; }} "
                f"QFrame:hover {{ background-color: {BG_ELEVATED}; border-color: {pl_clr}; }}"
            )
            card = QFrame()
            card.setStyleSheet(base_qss)

            # Safe micro-flash with sip.isdeleted guard (fixes C++ use-after-free)
            price_f = float(price_d)
            prev_seen = self._previous_prices.get(ticker)
            if is_live_refresh and prev_seen is not None and abs(price_f - prev_seen) > 1e-4:
                flash_tint = "rgba(16, 185, 129, 0.18)" if price_f > prev_seen else "rgba(239, 68, 68, 0.18)"
                flash_b = "#10B981" if price_f > prev_seen else "#EF4444"
                card.setStyleSheet(
                    f"QFrame {{ background-color: {flash_tint}; border: 1px solid {flash_b}; "
                    f"border-left: 4px solid {flash_b}; border-radius: 9px; }}"
                )
                QTimer.singleShot(
                    260,
                    lambda c=card, qss=base_qss: c.setStyleSheet(qss) if not sip.isdeleted(c) else None,
                )
            if is_live_refresh:
                self._previous_prices[ticker] = price_f

            card_lay = QHBoxLayout(card)
            card_lay.setContentsMargins(16, 12, 16, 12)
            card_lay.setSpacing(14)

            badge = QLabel(clean)
            badge.setFixedSize(72, 34)
            badge.setAlignment(Qt.AlignCenter)
            badge.setStyleSheet(
                f"background: {pl_clr}1A; color: {pl_clr}; border: 1px solid {pl_clr}66; "
                f"border-radius: 7px; font-family: {MONO_FONT}; font-size: 12px; font-weight: 800; letter-spacing: 1px;"
            )

            det_lay = QVBoxLayout()
            det_lay.setContentsMargins(0, 0, 0, 0)
            det_lay.setSpacing(3)
            lbl_price = QLabel(
                f"Fiyat: <b style='color:#F8FAFC;'>{self.format_currency(price_d)}</b> "
                f"<span style='color:{chg_clr}; font-weight:800;'>({chg_sym}{daily_chg:.2f}%)</span>   •   "
                f"Maliyet: <b>{self.format_currency(cost_d)}</b>"
            )
            lbl_price.setStyleSheet(f"color: #94A3B8; font-size: 12px; font-family: {MONO_FONT}; background: transparent; border: none;")
            lbl_lot = QLabel(f"{lot:,} Lot   •   RSI: {item.get('rsi', 'N/A')}   •   Temettü Verimi: %{item.get('yield', 0):.2f}")
            lbl_lot.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 11px; font-weight: 600; font-family: {MONO_FONT}; background: transparent; border: none;")
            det_lay.addWidget(lbl_price)
            det_lay.addWidget(lbl_lot)

            val_lay = QVBoxLayout()
            val_lay.setContentsMargins(0, 0, 0, 0)
            val_lay.setSpacing(2)
            lbl_val = QLabel(self.format_currency(total_val_d))
            lbl_val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            lbl_val.setStyleSheet(f"color: {TEXT_PRIMARY}; font-size: 15px; font-weight: 800; font-family: {MONO_FONT}; background: transparent; border: none;")
            lbl_pl = QLabel(f"{self.format_currency(pl_d, signed=True)} ({pl_sym}{pl_pct:.2f}%)")
            lbl_pl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            lbl_pl.setStyleSheet(f"color: {pl_clr}; font-size: 12px; font-weight: 800; font-family: {MONO_FONT}; background: transparent; border: none;")
            val_lay.addWidget(lbl_val)
            val_lay.addWidget(lbl_pl)

            pct_lbl = QLabel(f"Ağırlık\n%{port_pct:.1f}")
            pct_lbl.setAlignment(Qt.AlignCenter)
            pct_lbl.setStyleSheet(f"color: {ACCENT_GOLD}; font-size: 11px; font-weight: 800; font-family: {MONO_FONT}; background: transparent; border: none;")

            btn_box = QHBoxLayout()
            btn_box.setSpacing(6)
            btn_chart = QPushButton("📊")
            btn_chart.setFixedSize(30, 30)
            btn_chart.setCursor(Qt.PointingHandCursor)
            btn_chart.setToolTip("Teknik Analiz ve Maliyet Çizgisi Grafiğini Aç")
            btn_chart.setStyleSheet(
                "QPushButton { background: rgba(56,189,248,0.12); color: #38BDF8; border: 1px solid rgba(56,189,248,0.3); border-radius: 6px; } "
                "QPushButton:hover { background: rgba(56,189,248,0.28); }"
            )
            btn_chart.clicked.connect(lambda _, t=ticker: ChartDialog(self.engine, t, self))

            btn_ai = QPushButton("🤖")
            btn_ai.setFixedSize(30, 30)
            btn_ai.setCursor(Qt.PointingHandCursor)
            btn_ai.setToolTip("Plutus AI Hisse Analiz Raporu")
            btn_ai.setStyleSheet(
                "QPushButton { background: rgba(167,139,250,0.12); color: #A78BFA; border: 1px solid rgba(167,139,250,0.3); border-radius: 6px; } "
                "QPushButton:hover { background: rgba(167,139,250,0.28); }"
            )
            btn_ai.clicked.connect(lambda _, t=ticker: self.run_ai_analysis(t))

            btn_edit = QPushButton("✏️")
            btn_edit.setFixedSize(30, 30)
            btn_edit.setCursor(Qt.PointingHandCursor)
            btn_edit.setToolTip("Hisse Maliyet/Lot Bilgisini Düzenle")
            btn_edit.setStyleSheet(
                "QPushButton { background: rgba(251,191,36,0.12); color: #FBBF24; border: 1px solid rgba(251,191,36,0.3); border-radius: 6px; } "
                "QPushButton:hover { background: rgba(251,191,36,0.28); }"
            )
            btn_edit.clicked.connect(lambda _, t=ticker: self.edit_stock_by_ticker(t))

            btn_del = QPushButton("✕")
            btn_del.setFixedSize(30, 30)
            btn_del.setCursor(Qt.PointingHandCursor)
            btn_del.setToolTip("Hisse Senedini Portföyden Sil")
            btn_del.setStyleSheet(
                "QPushButton { background: rgba(239,68,68,0.12); color: #EF4444; border: 1px solid rgba(239,68,68,0.3); border-radius: 6px; font-weight: bold; } "
                "QPushButton:hover { background: #EF4444; color: white; }"
            )
            btn_del.clicked.connect(lambda _, t=ticker: self.remove_stock_by_ticker(t))

            btn_box.addWidget(btn_chart)
            btn_box.addWidget(btn_ai)
            btn_box.addWidget(btn_edit)
            btn_box.addWidget(btn_del)

            card.setContextMenuPolicy(Qt.CustomContextMenu)
            card.customContextMenuRequested.connect(lambda pos, t=ticker, w=card: self.show_context_menu(pos, t, w))

            card_lay.addWidget(badge)
            card_lay.addLayout(det_lay, 3)
            card_lay.addLayout(val_lay, 2)
            card_lay.addWidget(pct_lbl, 1)
            card_lay.addLayout(btn_box)
            self.port_vbox.insertWidget(self.port_vbox.count() - 1, card)

    # ── Dividends Tab Population (currency-aware & deterministic) ──

    def populate_dividends(self, details: list, total_div: float, preloaded_calendar=None):
        tot_div_d = to_decimal(total_div, "0")
        self.lbl_total_div_year.setText(self.format_currency(tot_div_d))
        self.lbl_total_div_month.setText(f"Aylık Ortalama: {self.format_currency(tot_div_d / Decimal('12'))}")

        while self.div_vbox.count() > 1:
            it = self.div_vbox.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        while self.cal_hbox.count() > 1:
            it = self.cal_hbox.takeAt(0)
            if it.widget():
                it.widget().deleteLater()

        div_items = [d for d in (details or []) if to_decimal(d.get("annual_dividend", 0), "0") > Decimal("0")]
        div_items.sort(key=lambda x: float(to_decimal(x.get("annual_dividend", 0), "0")), reverse=True)

        if not div_items:
            lbl = QLabel("🏆 Portföyünüzde henüz temettü veren hisse senedi bulunmuyor.")
            lbl.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 13px; padding: 32px;")
            lbl.setAlignment(Qt.AlignCenter)
            self.div_vbox.insertWidget(0, lbl)
            return

        months = ["OCAK", "ŞUBAT", "MART", "NİSAN", "MAYIS", "HAZİRAN", "TEMMUZ", "AĞUSTOS", "EYLÜL", "EKİM", "KASIM", "ARALIK"]
        calendar_data = {m: [] for m in months}

        real_div_data = preloaded_calendar if preloaded_calendar is not None else (
            self.engine.load_bist_dividends() if self.engine else []
        )
        ticker_to_months: dict = {}
        for d in real_div_data or []:
            ex_d = str(d.get("ex_date", "") or "")
            t = str(d.get("ticker", "") or "").upper()
            parts = ex_d.split("-")
            if t and len(parts) >= 2:
                try:
                    m_idx = int(parts[1]) - 1
                    if 0 <= m_idx < 12:
                        ticker_to_months.setdefault(t, set()).add(m_idx)
                except ValueError:
                    pass

        for item in div_items:
            clean = str(item.get("ticker", "")).replace(".IS", "").upper()
            ann_div_d = to_decimal(item.get("annual_dividend", 0), "0")
            m_indices = sorted(ticker_to_months.get(clean, set()))
            if not m_indices:
                # Deterministic fallback month (no randomized hash())
                m_indices = [(sum(ord(ch) for ch in clean) % 5) + 2]
            per_tranche = ann_div_d / Decimal(str(len(m_indices)))
            for m_idx in m_indices:
                calendar_data[months[m_idx]].append({"name": clean, "val": per_tranche})

        for m in months:
            items = calendar_data[m]
            if not items:
                continue
            total_m = sum((i["val"] for i in items), Decimal("0"))
            cal_card = QFrame()
            cal_card.setFixedSize(140, 74)
            cal_card.setStyleSheet(
                f"QFrame {{ background: {BG_SURFACE}; border: 1px solid rgba(255,255,255,0.08); "
                f"border-top: 3px solid {ACCENT_EMERALD}; border-radius: 7px; }} "
                f"QFrame:hover {{ background: {BG_ELEVATED}; border-color: {ACCENT_EMERALD}; }}"
            )
            c_lay = QVBoxLayout(cal_card)
            c_lay.setContentsMargins(8, 6, 8, 6)
            c_lay.setSpacing(1)
            lbl_m = QLabel(m)
            lbl_m.setStyleSheet(f"color: {TEXT_SECONDARY}; font-size: 10px; font-weight: 800; border: none; background: transparent;")
            lbl_val = QLabel(self.format_currency(total_m, decimals=0 if self.base_currency == "TRY" else 2))
            lbl_val.setStyleSheet(f"color: {ACCENT_EMERALD}; font-size: 12px; font-weight: 800; font-family: {MONO_FONT}; border: none; background: transparent;")
            comps = ", ".join(i["name"] for i in items[:2]) + (f" +{len(items) - 2}" if len(items) > 2 else "")
            lbl_c = QLabel(comps)
            lbl_c.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 9px; border: none; background: transparent;")
            c_lay.addWidget(lbl_m)
            c_lay.addWidget(lbl_val)
            c_lay.addWidget(lbl_c)
            c_lay.addStretch()
            self.cal_hbox.insertWidget(self.cal_hbox.count() - 1, cal_card)

        for item in div_items:
            clean = str(item.get("ticker", "")).replace(".IS", "")
            ann_div_d = to_decimal(item.get("annual_dividend", 0), "0")
            mon_div_d = ann_div_d / Decimal("12")
            yield_val = float(to_decimal(item.get("yield", 0), "0"))
            pay_pct = float((ann_div_d / tot_div_d) * Decimal("100")) if tot_div_d > Decimal("0") else 0.0

            card = QFrame()
            card.setStyleSheet(
                f"QFrame {{ background: {BG_SURFACE}; border: 1px solid rgba(255,255,255,0.07); "
                f"border-left: 4px solid {ACCENT_GOLD}; border-radius: 9px; }} "
                f"QFrame:hover {{ background: {BG_ELEVATED}; border-color: {ACCENT_GOLD}; }}"
            )
            card_lay = QHBoxLayout(card)
            card_lay.setContentsMargins(16, 12, 16, 12)
            card_lay.setSpacing(16)

            left_lay = QVBoxLayout()
            left_lay.setSpacing(2)
            left_lay.addWidget(QLabel(clean, styleSheet=f"color: {TEXT_PRIMARY}; font-size: 15px; font-weight: 800; font-family: {MONO_FONT}; background: transparent; border: none;"))
            left_lay.addWidget(QLabel(f"Temettü Verimi: %{yield_val:.2f}", styleSheet=f"color: {TEXT_SECONDARY}; font-size: 11px; font-family: {MONO_FONT}; background: transparent; border: none;"))

            mid_lay = QVBoxLayout()
            mid_lay.setSpacing(2)
            mid_lay.addWidget(QLabel(f"Yıllık: {self.format_currency(ann_div_d)}", styleSheet=f"color: {ACCENT_EMERALD}; font-size: 13px; font-weight: 800; font-family: {MONO_FONT}; background: transparent; border: none;"))
            mid_lay.addWidget(QLabel(f"Aylık: {self.format_currency(mon_div_d)}", styleSheet=f"color: {ACCENT_CYAN}; font-size: 12px; font-weight: 700; font-family: {MONO_FONT}; background: transparent; border: none;"))

            pct_lbl = QLabel(f"Pay: %{pay_pct:.1f}")
            pct_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            pct_lbl.setStyleSheet(f"color: {ACCENT_GOLD}; font-size: 13px; font-weight: 800; font-family: {MONO_FONT}; background: transparent; border: none;")

            card_lay.addLayout(left_lay, 2)
            card_lay.addLayout(mid_lay, 2)
            card_lay.addWidget(pct_lbl, 1)
            self.div_vbox.insertWidget(self.div_vbox.count() - 1, card)

    # ── Favorites, Assets, Market & News Population ──

    def populate_favorites(self, fav_details: list):
        while self.fav_vbox.count() > 1:
            it = self.fav_vbox.takeAt(0)
            if it.widget():
                it.widget().deleteLater()

        valid_favs = [f for f in (fav_details or []) if f.get("status") == "success"]
        if not valid_favs:
            lbl = QLabel("⭐  Henüz favori hisse eklenmedi.\nSağ üstten hisse seçip 'Ekle' butonuna basın.")
            lbl.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 13px; padding: 32px;")
            lbl.setAlignment(Qt.AlignCenter)
            self.fav_vbox.insertWidget(0, lbl)
            return

        port_norm = {normalize_ticker(k) for k in load_app_data().get("portfolio", {}).keys()}
        for idx, item in enumerate(valid_favs):
            ticker = str(item.get("ticker", "?"))
            clean = ticker.replace(".IS", "")
            price_d = to_decimal(item.get("price", 0), "0")
            prev_d = to_decimal(item.get("previous_close", price_d), "0")
            change = float(((price_d - prev_d) / prev_d) * Decimal("100")) if prev_d > Decimal("0") else 0.0
            yld = float(to_decimal(item.get("yield", 0), "0"))
            in_port = normalize_ticker(ticker) in port_norm
            color = TICKER_COLORS[idx % len(TICKER_COLORS)]
            chg_clr = ACCENT_EMERALD if change >= 0 else "#EF4444"
            chg_sym = "▲" if change >= 0 else "▼"

            card = QFrame()
            card.setStyleSheet(
                f"QFrame {{ background: {BG_SURFACE}; border: 1px solid rgba(255,255,255,0.07); "
                f"border-left: 4px solid {color}; border-radius: 10px; }} "
                f"QFrame:hover {{ background: {BG_ELEVATED}; border-color: {color}; }}"
            )
            card_lay = QHBoxLayout(card)
            card_lay.setContentsMargins(14, 10, 14, 10)
            card_lay.setSpacing(12)

            badge = QLabel(clean)
            badge.setFixedSize(70, 32)
            badge.setAlignment(Qt.AlignCenter)
            badge.setStyleSheet(
                f"background: {color}1A; color: {color}; border: 1px solid {color}66; border-radius: 7px; "
                f"font-family: {MONO_FONT}; font-size: 12px; font-weight: 800;"
            )

            ctr = QVBoxLayout()
            ctr.setSpacing(2)
            ctr.addWidget(QLabel(self.format_currency(price_d), styleSheet=f"color: {TEXT_PRIMARY}; font-size: 15px; font-weight: 800; font-family: {MONO_FONT}; background: transparent; border: none;"))
            st_lbl = "📈 Portföyde" if in_port else "👁 Sadece Takip"
            st_clr = ACCENT_EMERALD if in_port else TEXT_SECONDARY
            ctr.addWidget(QLabel(f"{st_lbl}   •   Temettü: %{yld:.2f}", styleSheet=f"color: {st_clr}; font-size: 10px; background: transparent; border: none;"))

            chg_lbl = QLabel(f"{chg_sym} %{abs(change):.2f}")
            chg_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            chg_lbl.setStyleSheet(f"color: {chg_clr}; font-size: 13px; font-weight: 800; font-family: {MONO_FONT}; background: transparent; border: none;")

            btn_chart = QPushButton("📊")
            btn_chart.setFixedSize(30, 30)
            btn_chart.setCursor(Qt.PointingHandCursor)
            btn_chart.setStyleSheet(f"QPushButton {{ background: {color}20; color: {color}; border: 1px solid {color}44; border-radius: 6px; }} QPushButton:hover {{ background: {color}44; }}")
            btn_chart.clicked.connect(lambda _, t=ticker: ChartDialog(self.engine, t, self))

            card_lay.addWidget(badge)
            card_lay.addLayout(ctr, 1)
            card_lay.addWidget(chg_lbl)
            card_lay.addWidget(btn_chart)

            card.setContextMenuPolicy(Qt.CustomContextMenu)
            card.customContextMenuRequested.connect(lambda pos, t=ticker, w=card: self.show_context_menu(pos, t, w))
            self.fav_vbox.insertWidget(self.fav_vbox.count() - 1, card)

    def populate_assets(self, user_assets: dict, forex: dict, metals: dict):
        while self.asset_vbox.count() > 1:
            it = self.asset_vbox.takeAt(0)
            if it.widget():
                it.widget().deleteLater()

        if not user_assets:
            lbl = QLabel("💰 Henüz varlık eklenmedi.\n'Varlık Ekle' veya '📸 Görselden Ekle' butonunu kullanabilirsiniz.")
            lbl.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 13px; padding: 32px;")
            lbl.setAlignment(Qt.AlignCenter)
            self.asset_vbox.insertWidget(0, lbl)
            return

        for name, qty in user_assets.items():
            unit_price_d = to_decimal(forex.get(name, metals.get(name, 0)), "0")
            qty_d = to_decimal(qty, "0")
            total_d = qty_d * unit_price_d

            icon = FX_ICONS.get(name, MTL_ICONS.get(name, "🪙"))
            card = QFrame()
            card.setStyleSheet(
                f"QFrame {{ background: {BG_SURFACE}; border: 1px solid rgba(255,255,255,0.08); "
                f"border-top: 1px solid rgba(255,255,255,0.13); border-radius: 10px; }} "
                f"QFrame:hover {{ background: {BG_ELEVATED}; border-color: #0EA5E9; }}"
            )
            card_lay = QHBoxLayout(card)
            card_lay.setContentsMargins(16, 12, 16, 12)
            card_lay.setSpacing(14)

            card_lay.addWidget(QLabel(icon, styleSheet="font-size: 22px; background: transparent; border: none;"))
            info_lay = QVBoxLayout()
            info_lay.setSpacing(2)
            info_lay.addWidget(QLabel(name, styleSheet=f"color: {TEXT_PRIMARY}; font-size: 14px; font-weight: 800; background: transparent; border: none;"))
            info_lay.addWidget(
                QLabel(
                    f"Miktar: {float(qty_d):,.2f}  •  Birim Fiyat: {self.format_currency(unit_price_d)}",
                    styleSheet=f"color: {TEXT_SECONDARY}; font-size: 11px; font-family: {MONO_FONT}; background: transparent; border: none;",
                )
            )
            card_lay.addLayout(info_lay, 1)

            val_lbl = QLabel(self.format_currency(total_d))
            val_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            val_lbl.setStyleSheet(f"color: {ACCENT_CYAN}; font-size: 15px; font-weight: 800; font-family: {MONO_FONT}; background: transparent; border: none;")
            card_lay.addWidget(val_lbl)

            mapped_sym = MARKET_TICKER_MAP.get(name)
            if mapped_sym:
                btn_c = QPushButton("📊")
                btn_c.setFixedSize(30, 30)
                btn_c.setCursor(Qt.PointingHandCursor)
                btn_c.setStyleSheet("QPushButton { background: rgba(56,189,248,0.12); color: #38BDF8; border: 1px solid rgba(56,189,248,0.3); border-radius: 6px; } QPushButton:hover { background: rgba(56,189,248,0.28); }")
                btn_c.clicked.connect(lambda _, t=mapped_sym: ChartDialog(self.engine, t, self))
                card_lay.addWidget(btn_c)

            btn_d = QPushButton("🗑️")
            btn_d.setFixedSize(30, 30)
            btn_d.setCursor(Qt.PointingHandCursor)
            btn_d.setStyleSheet("QPushButton { background: rgba(239,68,68,0.12); color: #EF4444; border: 1px solid rgba(239,68,68,0.3); border-radius: 6px; } QPushButton:hover { background: rgba(239,68,68,0.28); }")
            btn_d.clicked.connect(lambda _, n=name: self.delete_asset_item(n))
            card_lay.addWidget(btn_d)

            self.asset_vbox.insertWidget(self.asset_vbox.count() - 1, card)

    def _clear_grid(self, grid: QGridLayout):
        while grid.count():
            it = grid.takeAt(0)
            if it.widget():
                it.widget().deleteLater()

    def _make_price_tile(self, icon: str, name: str, value, fmt: str, accent: str) -> QFrame:
        tile = QFrame()
        tile.setStyleSheet(
            f"QFrame {{ background: {BG_SURFACE}; border: 1px solid rgba(255,255,255,0.08); "
            f"border-left: 4px solid {accent}; border-radius: 8px; }} "
            f"QFrame:hover {{ background: {BG_ELEVATED}; border-color: {accent}; }}"
        )
        lay = QVBoxLayout(tile)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(6)
        top = QHBoxLayout()
        top.addWidget(QLabel(icon, styleSheet="font-size: 16px; background: transparent; border: none;"))
        top.addWidget(QLabel(name.upper(), styleSheet=f"color: {TEXT_SECONDARY}; font-size: 11px; font-weight: 800; letter-spacing: 0.5px; background: transparent; border: none;"))
        top.addStretch()
        val_txt = fmt.format(float(value)) if value else "—"
        lay.addLayout(top)
        lay.addWidget(QLabel(val_txt, styleSheet=f"color: {TEXT_PRIMARY}; font-size: 16px; font-weight: 800; font-family: {MONO_FONT}; background: transparent; border: none;"))
        return tile

    def populate_market(self, forex: dict, metals: dict):
        self._clear_grid(self.forex_grid)
        self._clear_grid(self.metals_grid)
        cols = 3
        for i, (name, val) in enumerate((forex or {}).items()):
            tile = self._make_price_tile(FX_ICONS.get(name, "💱"), name, val, "{:,.4f} TL", "#0EA5E9")
            mapped = MARKET_TICKER_MAP.get(name)
            if mapped:
                tile.setCursor(Qt.PointingHandCursor)
                tile.mousePressEvent = lambda e, t=mapped: ChartDialog(self.engine, t, self) if e.button() == Qt.LeftButton else None
            self.forex_grid.addWidget(tile, i // cols, i % cols)
        for i, (name, val) in enumerate((metals or {}).items()):
            tile = self._make_price_tile(MTL_ICONS.get(name, "🥇"), name, val, "{:,.2f} TL", "#F59E0B")
            mapped = MARKET_TICKER_MAP.get(name)
            if mapped:
                tile.setCursor(Qt.PointingHandCursor)
                tile.mousePressEvent = lambda e, t=mapped: ChartDialog(self.engine, t, self) if e.button() == Qt.LeftButton else None
            self.metals_grid.addWidget(tile, i // cols, i % cols)

    def populate_news(self, news: list):
        while self.news_vbox.count() > 1:
            it = self.news_vbox.takeAt(0)
            if it.widget():
                it.widget().deleteLater()

        if not news:
            lbl = QLabel("📭  Henüz haber yok. Verileri güncelle butonuna basın.")
            lbl.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 13px; padding: 24px;")
            lbl.setAlignment(Qt.AlignCenter)
            self.news_vbox.insertWidget(0, lbl)
            self.lbl_news_count.setText("")
            return

        tickers_seen = {}
        for n in news:
            t = str(n.get("ticker", "?")).replace(".IS", "")
            if t not in tickers_seen:
                tickers_seen[t] = TICKER_COLORS[len(tickers_seen) % len(TICKER_COLORS)]

        for item in news:
            ticker = str(item.get("ticker", "?")).replace(".IS", "")
            title = str(item.get("title", ""))
            source = str(item.get("publisher", "Google News") or "Google News")
            link = str(item.get("link", "") or "")
            pub_ts = item.get("pub_timestamp", 0)
            color = tickers_seen.get(ticker, "#38BDF8")

            age_str = ""
            if pub_ts:
                try:
                    pub_dt = datetime.fromtimestamp(pub_ts)
                    age_h = (datetime.now() - pub_dt).total_seconds() / 3600.0
                    if age_h < 1:
                        age_str = f"{max(1, int(age_h * 60))} dk önce"
                    elif age_h < 24:
                        age_str = f"{int(age_h)} saat önce"
                    else:
                        age_str = pub_dt.strftime("%d %b %Y")
                except (OSError, ValueError, TypeError):
                    age_str = ""

            card = QFrame()
            card.setStyleSheet(
                f"QFrame {{ background: {BG_SURFACE}; border: 1px solid rgba(255,255,255,0.07); "
                f"border-left: 4px solid {color}; border-radius: 9px; }} "
                f"QFrame:hover {{ background: {BG_ELEVATED}; border-color: {color}; }}"
            )
            card_lay = QHBoxLayout(card)
            card_lay.setContentsMargins(10, 8, 12, 8)
            card_lay.setSpacing(10)

            badge = QLabel(ticker)
            badge.setFixedSize(62, 28)
            badge.setAlignment(Qt.AlignCenter)
            badge.setStyleSheet(
                f"background: {color}20; color: {color}; border: 1px solid {color}66; border-radius: 6px; "
                f"font-family: {MONO_FONT}; font-size: 11px; font-weight: 800;"
            )

            content_lay = QVBoxLayout()
            content_lay.setSpacing(2)
            t_lbl = QLabel(title)
            t_lbl.setWordWrap(True)
            t_lbl.setStyleSheet("color: #E2E8F0; font-size: 13px; font-weight: 600; background: transparent; border: none;")
            m_lbl = QLabel(f"🗞 {source}   {'⏰ ' + age_str if age_str else ''}")
            m_lbl.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 10px; background: transparent; border: none;")
            content_lay.addWidget(t_lbl)
            content_lay.addWidget(m_lbl)

            def _open_safe(u: str):
                if u.startswith(("http://", "https://")):
                    webbrowser.open(u)

            btn = QPushButton("↗")
            btn.setFixedSize(30, 30)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setStyleSheet(f"QPushButton {{ background: {color}22; color: {color}; border: 1px solid {color}44; border-radius: 6px; font-weight: bold; }} QPushButton:hover {{ background: {color}44; }}")
            btn.clicked.connect(lambda _, u=link: _open_safe(u))

            card.setCursor(Qt.PointingHandCursor)
            card.mousePressEvent = lambda e, u=link: _open_safe(u) if e.button() == Qt.LeftButton else None

            card_lay.addWidget(badge)
            card_lay.addLayout(content_lay, 1)
            card_lay.addWidget(btn)
            self.news_vbox.insertWidget(self.news_vbox.count() - 1, card)

        self.lbl_news_count.setText(f"{len(news)} haber")

    # ── User Actions (All Frameless & Async) ──

    def _build_portfolio_ai_context(self) -> str:
        if not self.last_portfolio_data:
            return "Portföy verileri henüz yüklenmedi."
        try:
            d = self.last_portfolio_data
            s = d.get("summary", {})
            details = d.get("details", [])
            market = d.get("market", {})
            fx = market.get("Döviz", {})
            metals = market.get("Madenler", {})
            user_assets = d.get("user_assets", {})
            total_assets_tl = Decimal("0.00")
            asset_lines = []
            for a_name, a_qty in (user_assets or {}).items():
                qty_d = to_decimal(a_qty, "0")
                unit_d = to_decimal(fx.get(a_name, metals.get(a_name, 0)), "0")
                val_d = qty_d * unit_d
                total_assets_tl += val_d
                asset_lines.append(
                    f"- {a_name}: {float(qty_d):,.4f} adet/gr | Birim={float(unit_d):,.2f} TL | Toplam={float(val_d):,.2f} TL"
                )
            lines = [
                f"Toplam Hisse Portföy Değeri: {s.get('total_value', 0):,.2f} TL | "
                f"Toplam Döviz/Maden Değeri: {float(total_assets_tl):,.2f} TL | "
                f"Tüm Varlık Toplamı: {float(to_decimal(s.get('total_value', 0), '0') + total_assets_tl):,.2f} TL | "
                f"Toplam K/Z: {s.get('total_pl', 0):,.2f} TL (%{s.get('total_pl_pct', 0):.2f}) | "
                f"Yıllık Tahmini Temettü: {s.get('annual_dividend', 0):,.2f} TL",
                f"Canlı Kurlar: USD/TRY={fx.get('Dolar', 'N/A')} | EUR/TRY={fx.get('Euro', 'N/A')} | "
                f"Gram Altın={metals.get('Gram Altın', 'N/A')} TL",
                "Portföydeki Hisseler:",
            ]
            for it in details:
                lines.append(
                    f"- {str(it.get('ticker', '')).replace('.IS', '')}: {it.get('lot', 0)} Lot | "
                    f"Maliyet={it.get('cost', 0):.2f} TL | Güncel Fiyat={it.get('price', 0):.2f} TL | "
                    f"Toplam={it.get('total_val', 0):,.2f} TL | K/Z={it.get('profit_loss', 0):,.2f} TL "
                    f"| RSI={it.get('rsi', 'N/A')} | Temettü Verimi=%{it.get('yield', 0):.2f}"
                )
            if asset_lines:
                lines.append("Döviz ve Değerli Maden Varlıkları:")
                lines.extend(asset_lines)
            return "\n".join(lines)
        except Exception:
            return ""

    def run_ai_analysis(self, ticker: str):
        if self.worker_manager.has_running(AIAnalysisWorker):
            PlutusMessageDialog.show_message(self, "Plutus AI", "Devam eden bir AI analizi bulunuyor. Lütfen tamamlanmasını bekleyin.", level="info")
            return
        api_key = get_gemini_api_key()
        if not api_key:
            if PlutusConfirmDialog.ask(
                self, "Plutus AI Anahtarı", "Plutus AI (Gemini) API anahtarınız henüz ayarlanmamış. Şimdi ayarlamak ister misiniz?", confirm_text="AYARLA"
            ):
                self.set_gemini_api_key()
                api_key = get_gemini_api_key()
            if not api_key:
                return

        clean = ticker.replace(".IS", "")
        self.lbl_last_sync.setText(f"• 🤖 Plutus AI {clean} analiz raporunu hazırlıyor...")
        w = AIAnalysisWorker(self.engine, ticker, api_key, self)
        w.report_ready.connect(self._on_ai_analysis_ready)
        self.worker_manager.start(w)

    def _on_ai_analysis_ready(self, ticker: str, report: str):
        clean = ticker.replace(".IS", "")
        self.lbl_last_sync.setText(f"• ✅ {clean} AI analizi tamamlandı.")
        dlg = AIReportDialog(ticker, report, self)
        dlg.exec_()

    def set_gemini_api_key(self):
        current_key = get_gemini_api_key()
        key, ok = PlutusInputDialog.get_text(
            self,
            "Plutus AI Ayarları",
            "Google Gemini API Anahtarınızı girin (https://aistudio.google.com/app/apikey):",
            default_text=current_key,
            password=True,
            placeholder="AIza...",
        )
        if ok and key:
            save_gemini_api_key(key)
            PlutusMessageDialog.show_message(self, "Başarılı", "Plutus AI API anahtarınız güvenle kaydedildi.", level="success")

    def export_portfolio(self, mode: str):
        if not self.last_portfolio_data:
            PlutusMessageDialog.show_message(self, "Uyarı", "Veriler henüz yüklenmedi. Lütfen güncellemenin bitmesini bekleyin.", level="warning")
            return
        if self.worker_manager.has_running(ExportReportWorker):
            return
        label = "PDF" if mode == "pdf" else "Excel"
        self.lbl_last_sync.setText(f"• 📄 {label} portföy raporu arka planda oluşturuluyor...")
        w = ExportReportWorker(
            mode,
            self.last_portfolio_data.get("details", []),
            self.last_portfolio_data.get("summary", {}),
            self,
        )
        w.export_ready.connect(self._on_export_finished)
        self.worker_manager.start(w)

    def _on_export_finished(self, mode: str, success: bool, msg: str):
        label = "PDF" if mode == "pdf" else "Excel"
        if success:
            self.lbl_last_sync.setText(f"• ✅ {label} raporu hazırlandı.")
            PlutusMessageDialog.show_message(self, "Rapor Hazır", f"{label} raporu başarıyla oluşturuldu:\n{msg}", level="success")
            try:
                if sys.platform == "win32":
                    os.startfile(msg)
                elif sys.platform == "darwin":
                    subprocess.Popen(["open", msg])
                else:
                    subprocess.Popen(["xdg-open", msg])
            except Exception:
                pass
        else:
            self.lbl_last_sync.setText(f"• ⚠ {label} rapor hatası.")
            PlutusMessageDialog.show_message(self, "Rapor Hatası", f"Hata oluştu:\n{msg}", level="error")

    def show_context_menu(self, pos, ticker: str, widget: QWidget):
        if not ticker or not widget:
            return
        data = load_app_data()
        norm_t = normalize_ticker(ticker)
        favs_norm = {normalize_ticker(f) for f in data.get("favorites", [])}
        is_fav = norm_t in favs_norm

        menu = PlutusMenu(self)
        ai_act = menu.addAction("🤖  PLUTUS AI İNCELEMESİ")
        chart_act = menu.addAction("📊  Teknik Analiz Grafiği")
        menu.addSeparator()
        fav_act = menu.addAction("❌  Favorilerden Çıkar" if is_fav else "⭐  Favorilere Ekle")

        res = menu.exec_(widget.mapToGlobal(pos))
        if res == ai_act:
            self.run_ai_analysis(norm_t)
        elif res == chart_act:
            ChartDialog(self.engine, norm_t, self)
        elif res == fav_act:
            self.toggle_favorite(norm_t)

    def toggle_favorite(self, ticker: str):
        norm_t = normalize_ticker(ticker)
        if not norm_t:
            return
        data = load_app_data()
        favs = [normalize_ticker(f) for f in data.get("favorites", []) if normalize_ticker(f)]
        if norm_t in favs:
            favs = [f for f in favs if f != norm_t]
        else:
            favs.append(norm_t)
        data["favorites"] = favs
        save_app_data(data)
        self.start_update()

    def add_manual_favorite(self):
        raw = self.combo_fav_add.currentText().strip()
        if not raw or "seçiniz" in raw.lower():
            return
        norm_t = normalize_ticker(raw)
        data = load_app_data()
        favs = [normalize_ticker(f) for f in data.get("favorites", []) if normalize_ticker(f)]
        if norm_t and norm_t not in favs:
            favs.append(norm_t)
            data["favorites"] = favs
            save_app_data(data)
            self.start_update()

    def open_screenshot_import(self):
        dlg = ScreenshotImportDialog(self.engine, self)
        if dlg.exec_() == ScreenshotImportDialog.Accepted:
            stats = dlg.imported_stats or {}
            total_s = stats.get("stocks_added", 0) + stats.get("stocks_updated", 0)
            total_a = stats.get("assets_added", 0) + stats.get("assets_updated", 0)
            self.lbl_last_sync.setText(f"• ✅ Görselden aktarıldı: {total_s} hisse, {total_a} varlık güncelleniyor...")
            self.start_update()

    def add_stock_ui(self):
        dlg = AddStockDialog(self.engine, self)
        if dlg.exec_() == AddStockDialog.Accepted:
            ticker = normalize_ticker(dlg.combo_ticker.currentText())
            if not ticker:
                return
            data = load_app_data()
            merger = self.engine.merge_portfolio_entries if self.engine else _merge_entries
            updated_port, updated_assets, _ = merger(
                data.get("portfolio", {}),
                data.get("assets", {}),
                [{"ticker": ticker, "lot": dlg.spin_lot.value(), "avg_cost": dlg.spin_cost.value()}],
                [],
                mode="merge",
            )
            data["portfolio"] = updated_port
            data["assets"] = updated_assets
            save_app_data(data)
            self.start_update()

    def edit_stock_by_ticker(self, ticker: str):
        data = load_app_data()
        details = data.get("portfolio", {}).get(ticker)
        if details:
            raw_cost = details["avg_cost"] if "avg_cost" in details else details.get("cost", 0.0)
            dlg = EditStockDialog(self.engine, ticker, details.get("lot", 0), float(to_decimal(raw_cost, "0")), self)
            if dlg.exec_() == EditStockDialog.Accepted:
                data["portfolio"][ticker] = {"lot": dlg.final_lot, "avg_cost": dlg.final_avg}
                save_app_data(data)
                self.start_update()

    def remove_stock_by_ticker(self, ticker: str):
        clean = ticker.replace(".IS", "")
        if not PlutusConfirmDialog.ask(
            self,
            "Hisseyi Sil",
            f"<b>{clean}</b> hissesini portföyünüzden kalıcı olarak silmek istediğinize emin misiniz?",
            confirm_text="EVET, SİL",
            danger=True,
        ):
            return
        data = load_app_data()
        if ticker in data.get("portfolio", {}):
            del data["portfolio"][ticker]
            save_app_data(data)
            self.start_update()

    def add_asset_ui(self):
        dlg = AddAssetDialog(self)
        if dlg.exec_() == AddAssetDialog.Accepted:
            name = dlg.combo.currentText()
            qty = dlg.spin.value()
            data = load_app_data()
            merger = self.engine.merge_portfolio_entries if self.engine else _merge_entries
            _, updated_assets, _ = merger(
                data.get("portfolio", {}),
                data.get("assets", {}),
                [],
                [{"name": name, "quantity": qty}],
                mode="merge",
            )
            data["assets"] = updated_assets
            save_app_data(data)
            self.start_update()

    def delete_asset_item(self, name: str):
        if PlutusConfirmDialog.ask(
            self,
            "Varlığı Sil",
            f"<b>{name}</b> varlığını portföyünüzden silmek istediğinize emin misiniz?",
            confirm_text="EVET, SİL",
            danger=True,
        ):
            data = load_app_data()
            if name in data.get("assets", {}):
                del data["assets"][name]
                save_app_data(data)
                self.start_update()

    def open_bist_calendar(self):
        dlg = DividendCalendarDialog(self.engine, self)
        dlg.exec_()
