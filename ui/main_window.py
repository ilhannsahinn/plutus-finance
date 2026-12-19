# -*- coding: utf-8 -*-
"""
Layer 4 Main Application Window (FinanceApp) — Obsidian Minimalist Ledger Edition.
Features slim vector-icon left sidebar navigation (zero clipped tab labels, zero broken emojis),
editorial hero balance card with Turkish number typography, serene hairline-separated stock/favorite/asset
ledgers with circular monograms and hover-reveal vector actions, base currency switching (TRY/USD/ALTIN),
Ctrl+H privacy mode, Ctrl+K command palette, async workers via WorkerManager, and floating AIChatWidget.
Zero yfinance/sqlite3/requests/QMessageBox/QInputDialog/QGraphicsDropShadowEffect.
"""
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
import os
import subprocess
import sys
import time
from urllib.parse import urlparse
import webbrowser

from PyQt5 import sip
from PyQt5.QtCore import QEvent, QPoint, Qt, QTimer
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import (
    QApplication,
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
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.portfolio_math import (
    apply_live_quotes_to_snapshot,
    merge_portfolio_entries as _merge_entries,
    normalize_ticker,
    to_decimal,
)
from ui.auth_dialogs import LogoutDialog
from ui.chart_dialog import ChartDialog
from ui.chat_widget import AIChatWidget
from ui.config import (
    BIST100_TICKERS,
    MARKET_TICKER_MAP,
    get_current_user,
    get_current_user_id,
    get_gemini_api_key,
    get_user_settings,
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
from ui.portfolio_widgets import (
    AIStatusToast,
    AssetLedgerRow,
    FavoriteLedgerRow,
    MonogramAvatar,
    PlutusCrestWidget,
    SidebarNavButton,
    StockLedgerRow,
    VectorIconButton,
)
from ui.settings_page import SettingsPage
from ui.theme import (
    ACCENT_CYAN,
    ACCENT_EMERALD,
    ACCENT_GOLD,
    MONO_FONT,
    SANS_FONT,
    apply_combo_view,
    build_ghost_btn_qss,
    build_hero_card_qss,
    build_ledger_card_qss,
    build_main_window_qss,
    build_pill_qss,
    build_primary_btn_qss,
    build_scrollarea_qss,
    build_scrollbar_qss,
    build_search_trigger_qss,
    get_theme,
    is_light_mode,
    set_active_theme,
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
    LivePricePollWorker,
    LiveQuoteStreamWorker,
    UpdateWorker,
    WorkerManager,
)


def _format_tr_decimal(val: float, decimals: int = 2) -> str:
    """Formats a float using clean Turkish thousands/decimal separators (e.g. 228.222,99)."""
    raw = f"{val:,.{decimals}f}"
    return raw.replace(",", "_").replace(".", ",").replace("_", ".")


class FinanceApp(QMainWindow):
    """Main institutional desktop terminal window for Plutus (Obsidian Minimalist Ledger)."""

    _NAV_ITEMS = (
        ("portfolio", "Portföyüm"),
        ("dividend", "Temettü & Hedefler"),
        ("star", "Favoriler"),
        ("news", "Haberler"),
        ("wallet", "Döviz & Maden"),
        ("market", "Piyasalar"),
        ("performance", "Performans"),
    )

    _GHOST_BTN_QSS = (
        "QPushButton { background: #161C28; color: #E2E8F0; border: 1px solid rgba(255, 255, 255, 0.10); "
        f"border-radius: 9px; padding: 0 14px; font-size: 12px; font-weight: 600; font-family: {SANS_FONT}; }} "
        "QPushButton:hover { background: #1C2434; border-color: rgba(56, 189, 248, 0.45); color: #FFFFFF; }"
    )

    _PRIMARY_CTA_QSS = (
        "QPushButton { "
        "background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0EA5E9, stop:1 #0284C7); "
        "color: #FFFFFF; border: 1px solid rgba(56, 189, 248, 0.55); border-radius: 9px; "
        f"padding: 0 18px; font-size: 12.5px; font-weight: 800; font-family: {SANS_FONT}; }} "
        "QPushButton:hover { "
        "background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #38BDF8, stop:1 #0EA5E9); "
        "border-color: #7DD3FC; } "
        "QPushButton:pressed { background: #0369A1; }"
    )

    @staticmethod
    def _ledger_scroll_qss() -> str:
        return f"QScrollArea {{ border: none; background: transparent; }} {build_scrollbar_qss()}"

    def __init__(self, engine=None):
        super().__init__()
        self.engine = engine
        self.worker_manager = WorkerManager()
        self.logged_out = False
        self._pending_update = False

        cfg = get_user_settings()
        set_active_theme(cfg.get("theme_mode", "dark"))
        self.base_currency = cfg.get("default_currency", "TRY")
        self.privacy_mode = bool(cfg.get("start_in_privacy_mode", False))
        self.portfolio_sort_mode = cfg.get("default_sort", "weight_desc")
        self._row_density = cfg.get("row_density", "standard")
        self.portfolio_filter_text = ""
        self._previous_prices: dict = {}
        self.last_portfolio_data: dict = {}
        self._nav_buttons: list = []
        self._last_non_settings_idx: int = 0
        self._analyzing_ticker: str = ""
        self._active_ai_worker = None
        self._ai_request_seq: int = 0
        self._all_news: list = []
        self._news_filter: str = "ALL"
        self._news_search: str = ""
        self._news_filter_btns: dict = {}
        self._stock_rows: dict = {}
        self._fav_rows: dict = {}
        self._asset_rows: dict = {}
        self._market_tile_labels: dict = {}
        self._hero_pl_style_key = None
        self._previous_market_prices: dict = {}
        self._fx_spot_cache: dict = {}
        self._live_enabled: bool = bool(cfg.get("live_auto_start", True))
        self._live_flash_enabled: bool = bool(cfg.get("live_flash_enabled", True))
        self._fallback_poll_sec: int = int(cfg.get("fallback_poll_sec", 30))
        self._live_state: str = "connecting" if self._live_enabled else "paused"
        self._live_stream_worker = None
        self._last_ws_tick_ts: float = 0.0
        self._last_poll_ts: float = 0.0
        self._last_db_save_ts: float = 0.0
        self._fallback_poll_timer = QTimer(self)
        self._fallback_poll_timer.setInterval(max(12_000, self._fallback_poll_sec * 1000))
        self._fallback_poll_timer.timeout.connect(self._on_fallback_poll_tick)

        self._idle_lock_minutes: int = int(cfg.get("idle_lock_minutes", 0))
        self._last_user_activity_ts: float = time.monotonic()
        self._idle_check_timer = QTimer(self)
        self._idle_check_timer.setInterval(15_000)
        self._idle_check_timer.timeout.connect(self._check_idle_lock)
        if self._idle_lock_minutes > 0:
            self._idle_check_timer.start()
        app_inst = QApplication.instance()
        if app_inst is not None:
            app_inst.installEventFilter(self)

        self.setWindowTitle("Plutus")
        self.setGeometry(100, 72, 1380, 860)
        self.setMinimumSize(1040, 680)
        self.setWindowFlags(Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, False)
        self.setStyleSheet(build_main_window_qss())

        self._init_ui()
        self.apply_theme(cfg.get("theme_mode", "dark"), initial=True)

        self.shortcut_cmd = QShortcut(QKeySequence("Ctrl+K"), self)
        self.shortcut_cmd.activated.connect(self.open_command_palette)

        self.shortcut_privacy = QShortcut(QKeySequence("Ctrl+H"), self)
        self.shortcut_privacy.activated.connect(self.toggle_privacy_mode)

        self.shortcut_settings = QShortcut(QKeySequence("Ctrl+,"), self)
        self.shortcut_settings.activated.connect(self.toggle_settings_page)

        self.start_update()

    # ── UI Construction ──

    def _init_ui(self):
        t = get_theme()
        central = QWidget()
        self.setCentralWidget(central)
        central.setStyleSheet(f"background: {t['bg_canvas']}; border-radius: 0;")
        root_lay = QVBoxLayout(central)
        root_lay.setContentsMargins(0, 0, 0, 0)
        root_lay.setSpacing(0)

        # Slim Frameless Window Drag Bar (brand lives cleanly in the left sidebar)
        self.title_bar = CustomTitleBar(self, show_cmd_pill=False, show_brand=False)
        self.title_bar.command_palette_requested.connect(self.open_command_palette)
        self.title_bar.close_requested.connect(self._exit_app)
        root_lay.addWidget(self.title_bar)

        # Main 2-Pane Split: Left Navigation Sidebar + Right Content Stage
        body_row = QHBoxLayout()
        body_row.setContentsMargins(0, 0, 0, 0)
        body_row.setSpacing(0)

        self._build_sidebar(body_row)

        self._stage_wrap = QWidget()
        self._stage_wrap.setStyleSheet(f"background: {t['bg_canvas']};")
        stage_lay = QVBoxLayout(self._stage_wrap)
        stage_lay.setContentsMargins(0, 0, 0, 0)
        stage_lay.setSpacing(0)

        self.pages = QStackedWidget()
        self.pages.setStyleSheet(f"background: {t['bg_canvas']};")
        stage_lay.addWidget(self.pages, 1)

        # Discrete bottom-right resize grip
        grip_row = QHBoxLayout()
        grip_row.setContentsMargins(0, 0, 4, 4)
        grip_row.addStretch()
        grip = QSizeGrip(self)
        grip.setFixedSize(12, 12)
        grip_row.addWidget(grip)
        stage_lay.addLayout(grip_row)

        body_row.addWidget(self._stage_wrap, 1)
        root_lay.addLayout(body_row, 1)

        # Build all 7 financial pages + hidden Settings Bento page (opened via gear icon or Ctrl+,)
        self._build_portfolio_page()
        self._build_dividends_page()
        self._build_favorites_page()
        self._build_news_page()
        self._build_assets_page()
        self._build_market_page()

        self._perf_wrap = QWidget()
        self._perf_wrap.setStyleSheet(f"background: {t['bg_canvas']};")
        perf_lay = QVBoxLayout(self._perf_wrap)
        perf_lay.setContentsMargins(24, 18, 24, 12)
        perf_lay.setSpacing(12)
        self._perf_hdr = QLabel("Performans Analizi")
        self._perf_hdr.setStyleSheet(
            f"color: {t['text_primary']}; font-size: 20px; font-weight: 800; font-family: {SANS_FONT}; "
            "background: transparent; border: none;"
        )
        perf_lay.addWidget(self._perf_hdr)
        self.performance_tab = PerformanceTab(self)
        perf_lay.addWidget(self.performance_tab, 1)
        self.pages.addWidget(self._perf_wrap)

        self.settings_page = SettingsPage(self.engine, self.worker_manager, self)
        self.settings_page.theme_changed.connect(self.apply_theme)
        self.settings_page.currency_changed.connect(self.set_base_currency)
        self.settings_page.sort_changed.connect(self._on_default_sort_setting_changed)
        self.settings_page.row_density_changed.connect(self._on_row_density_changed)
        self.settings_page.live_auto_changed.connect(self._on_live_auto_setting_changed)
        self.settings_page.live_flash_changed.connect(self._on_live_flash_setting_changed)
        self.settings_page.poll_interval_changed.connect(self._on_poll_interval_setting_changed)
        self.settings_page.ai_bubble_toggled.connect(self._on_ai_bubble_setting_changed)
        self.settings_page.idle_lock_changed.connect(self._on_idle_lock_setting_changed)
        self.settings_page.portfolio_restored.connect(self._on_backup_restored)
        self.settings_page.history_repaired.connect(self._on_history_repaired)
        self._settings_page_index = self.pages.addWidget(self.settings_page)

        self.switch_page(0)

        # Floating Plutus AI Chat Widget
        self.chat_widget = AIChatWidget(self.engine, self._build_portfolio_ai_context, central)
        self.chat_widget.request_api_key.connect(self.set_gemini_api_key)
        self.chat_widget.btn_bubble.setVisible(bool(get_user_settings().get("show_ai_bubble", True)))

        # Floating Dynamic AI Analysis Status Pill (non-blocking top-center)
        self.ai_toast = AIStatusToast(central, left_sidebar_width=224)
        self.ai_toast.cancel_requested.connect(self._cancel_ai_analysis)

    def _build_sidebar(self, parent_layout: QHBoxLayout):
        sidebar = QFrame()
        sidebar.setObjectName("LeftSidebar")
        sidebar.setFixedWidth(224)
        self._sidebar = sidebar
        sb_lay = QVBoxLayout(sidebar)
        sb_lay.setContentsMargins(14, 18, 14, 14)
        sb_lay.setSpacing(6)

        # Sidebar Brand Lockup
        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(6, 0, 6, 8)
        brand_row.setSpacing(10)
        brand_row.addWidget(PlutusCrestWidget(size=28, parent=sidebar))
        self._brand_lbl = QLabel("PLUTUS")
        brand_row.addWidget(self._brand_lbl)
        brand_row.addStretch()
        sb_lay.addLayout(brand_row)

        # Ctrl+K Search Trigger Pill
        self._btn_search = QPushButton()
        self._btn_search.setFixedHeight(36)
        self._btn_search.setCursor(Qt.PointingHandCursor)
        self._btn_search.setFocusPolicy(Qt.TabFocus)
        self._btn_search.clicked.connect(self.open_command_palette)
        s_lay = QHBoxLayout(self._btn_search)
        s_lay.setContentsMargins(10, 0, 8, 0)
        s_lay.setSpacing(6)
        s_ico = VectorIconButton(
            "search", "", 18, "#64748B", "#64748B", "rgba(0,0,0,0)",
            parent=self._btn_search, focus_policy=Qt.NoFocus,
        )
        s_ico.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._lbl_search_txt = QLabel("Ara...")
        self._lbl_search_txt.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._lbl_search_kbd = QLabel("Ctrl+K")
        self._lbl_search_kbd.setFixedHeight(20)
        self._lbl_search_kbd.setAlignment(Qt.AlignCenter)
        self._lbl_search_kbd.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        s_lay.addWidget(s_ico)
        s_lay.addWidget(self._lbl_search_txt)
        s_lay.addStretch()
        s_lay.addWidget(self._lbl_search_kbd, 0, Qt.AlignVCenter)
        sb_lay.addWidget(self._btn_search)
        sb_lay.addSpacing(10)

        # Navigation Buttons
        self._nav_buttons = []
        for idx, (icon_name, label) in enumerate(self._NAV_ITEMS):
            nav_btn = SidebarNavButton(icon_name, label, sidebar)
            nav_btn.clicked.connect(lambda _, i=idx: self.switch_page(i))
            self._nav_buttons.append(nav_btn)
            sb_lay.addWidget(nav_btn)

        sb_lay.addStretch(1)

        # Quiet Live Market Micro-Footer with 1-Click Live Stream Toggle
        self._rates_card = QFrame()
        r_lay = QVBoxLayout(self._rates_card)
        r_lay.setContentsMargins(11, 9, 11, 9)
        r_lay.setSpacing(5)

        live_top = QHBoxLayout()
        live_top.setContentsMargins(0, 0, 0, 0)
        live_top.setSpacing(6)

        self.btn_live_toggle = QPushButton("● CANLI")
        self.btn_live_toggle.setFixedHeight(20)
        self.btn_live_toggle.setMinimumWidth(98)
        self.btn_live_toggle.setCursor(Qt.PointingHandCursor)
        self.btn_live_toggle.setFocusPolicy(Qt.TabFocus)
        self.btn_live_toggle.setToolTip("Canlı fiyat akışını duraklatmak veya devam ettirmek için tıklayın")
        self.btn_live_toggle.clicked.connect(self._toggle_live_updates)

        self.lbl_live_clock = QLabel("—")
        self.lbl_live_clock.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        live_top.addWidget(self.btn_live_toggle)
        live_top.addStretch()
        live_top.addWidget(self.lbl_live_clock)

        self.lbl_live_rates = QLabel("USD: —  •  Altın: —")
        self.lbl_last_sync = QLabel("Senkronize ediliyor...")
        self.lbl_last_sync.setWordWrap(True)
        r_lay.addLayout(live_top)
        r_lay.addWidget(self.lbl_live_rates)
        r_lay.addWidget(self.lbl_last_sync)
        sb_lay.addWidget(self._rates_card)
        sb_lay.addSpacing(4)
        self._apply_live_badge_style(self._live_state)

        # Bottom Refresh + Gear Settings (⚙) + Logout Row
        util_row = QHBoxLayout()
        util_row.setSpacing(6)

        self.btn_refresh = QPushButton("Güncelle")
        self.btn_refresh.setFixedHeight(34)
        self.btn_refresh.setCursor(Qt.PointingHandCursor)
        self.btn_refresh.setFocusPolicy(Qt.TabFocus)
        self.btn_refresh.clicked.connect(self.start_update)

        self.btn_settings = VectorIconButton(
            "settings", "Ayarlar (Ctrl+,)", 34, "#94A3B8", ACCENT_CYAN, "rgba(56, 189, 248, 0.16)",
            border_color="rgba(255, 255, 255, 0.09)", parent=sidebar,
        )
        self.btn_settings.setCheckable(True)
        self.btn_settings.clicked.connect(self.toggle_settings_page)

        self.btn_logout = VectorIconButton(
            "logout", "Hesaptan Çıkış Yap", 34, "#94A3B8", "#EF4444", "rgba(239, 68, 68, 0.14)",
            border_color="rgba(255, 255, 255, 0.09)", parent=sidebar,
        )
        self.btn_logout.clicked.connect(self._logout)

        util_row.addWidget(self.btn_refresh, 1)
        util_row.addWidget(self.btn_settings)
        util_row.addWidget(self.btn_logout)
        sb_lay.addLayout(util_row)

        parent_layout.addWidget(sidebar)

    def _build_portfolio_page(self):
        page = QWidget()
        self._port_page = page
        lay = QVBoxLayout(page)
        lay.setContentsMargins(28, 22, 28, 12)
        lay.setSpacing(16)

        # ── 1. Hero Balance Card (Demo 1) ──
        hero = QFrame()
        hero.setObjectName("HeroCard")
        self._hero_card = hero
        hero_lay = QHBoxLayout(hero)
        hero_lay.setContentsMargins(26, 22, 24, 22)
        hero_lay.setSpacing(16)

        # Left Balance Block
        bal_col = QVBoxLayout()
        bal_col.setContentsMargins(0, 0, 0, 0)
        bal_col.setSpacing(4)

        self._lbl_hero_cap = QLabel("TOPLAM HİSSE BAKİYESİ")

        self.lbl_info = QLabel("Yükleniyor...")
        self.lbl_info.setTextFormat(Qt.RichText)

        sub_row = QHBoxLayout()
        sub_row.setContentsMargins(0, 2, 0, 0)
        sub_row.setSpacing(12)

        self.lbl_total = QLabel("Net Varlık —")
        self.lbl_total.setTextFormat(Qt.RichText)

        self.lbl_hero_pl = QLabel("")
        self.lbl_hero_pl.setVisible(False)

        sub_row.addWidget(self.lbl_total)
        sub_row.addWidget(self.lbl_hero_pl)
        sub_row.addStretch()

        bal_col.addWidget(self._lbl_hero_cap)
        bal_col.addWidget(self.lbl_info)
        bal_col.addLayout(sub_row)
        hero_lay.addLayout(bal_col, 1)

        # Right Action Block (2 clean stacked rows matching Demo 1)
        act_col = QVBoxLayout()
        act_col.setContentsMargins(0, 0, 0, 0)
        act_col.setSpacing(12)

        top_ctrl = QHBoxLayout()
        top_ctrl.setSpacing(8)
        top_ctrl.addStretch()

        # Currency Segmented Pill (TRY | USD | ALTIN — zero broken emojis)
        self._curr_pill = QFrame()
        self._curr_pill.setFixedSize(160, 34)
        cp_lay = QHBoxLayout(self._curr_pill)
        cp_lay.setContentsMargins(3, 3, 3, 3)
        cp_lay.setSpacing(2)
        self.currency_buttons = {}
        for c_code, c_label, c_w in (("TRY", "TRY", 44), ("USD", "USD", 44), ("GOLD", "ALTIN", 56)):
            b = QPushButton(c_label)
            b.setCursor(Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.TabFocus)
            b.setFixedSize(c_w, 26)
            b.clicked.connect(lambda _, cc=c_code: self.set_base_currency(cc))
            self.currency_buttons[c_code] = b
            cp_lay.addWidget(b)
        self._update_currency_button_styles()
        top_ctrl.addWidget(self._curr_pill)

        self._btn_ocr_port = QPushButton("Görselden Aktar")
        self._btn_ocr_port.setFixedHeight(34)
        self._btn_ocr_port.setCursor(Qt.PointingHandCursor)
        self._btn_ocr_port.setFocusPolicy(Qt.TabFocus)
        self._btn_ocr_port.setToolTip("Midas / Banka ekran görüntünüzü yapıştırıp hisseleri otomatik aktarın")
        self._btn_ocr_port.clicked.connect(self.open_screenshot_import)
        top_ctrl.addWidget(self._btn_ocr_port)

        self.btn_report_menu = QPushButton("Rapor ▾")
        self.btn_report_menu.setFixedHeight(34)
        self.btn_report_menu.setCursor(Qt.PointingHandCursor)
        self.btn_report_menu.setFocusPolicy(Qt.TabFocus)
        self.btn_report_menu.setToolTip("PDF veya Excel portföy raporu indir")
        self.btn_report_menu.clicked.connect(self._open_report_menu)
        top_ctrl.addWidget(self.btn_report_menu)

        self.btn_privacy = VectorIconButton(
            "eye_off" if self.privacy_mode else "eye", "Gizlilik Modu (Ctrl+H)", 34, "#94A3B8", ACCENT_CYAN,
            "rgba(56, 189, 248, 0.14)", border_color="rgba(255, 255, 255, 0.10)", parent=hero,
        )
        self.btn_privacy.setCheckable(True)
        self.btn_privacy.setChecked(self.privacy_mode)
        self.btn_privacy.clicked.connect(self.toggle_privacy_mode)
        top_ctrl.addWidget(self.btn_privacy)

        bot_ctrl = QHBoxLayout()
        bot_ctrl.setSpacing(8)
        bot_ctrl.addStretch()

        self._btn_add_stock = QPushButton("+  Hisse Ekle")
        self._btn_add_stock.setFixedHeight(38)
        self._btn_add_stock.setMinimumWidth(134)
        self._btn_add_stock.setCursor(Qt.PointingHandCursor)
        self._btn_add_stock.setFocusPolicy(Qt.TabFocus)
        self._btn_add_stock.setStyleSheet(build_primary_btn_qss())
        self._btn_add_stock.clicked.connect(self.add_stock_ui)
        bot_ctrl.addWidget(self._btn_add_stock)

        act_col.addLayout(top_ctrl)
        act_col.addLayout(bot_ctrl)
        hero_lay.addLayout(act_col)
        lay.addWidget(hero)

        # ── 2. Quiet Filter & Sort Bar ──
        util_bar = QHBoxLayout()
        util_bar.setContentsMargins(2, 0, 2, 0)
        util_bar.setSpacing(10)

        self.lbl_pos_count = QLabel("Pozisyonlar")

        self.inp_port_filter = QLineEdit()
        self.inp_port_filter.setPlaceholderText("Hisse filtrele...")
        self.inp_port_filter.setFixedWidth(185)
        self.inp_port_filter.setFixedHeight(32)
        self.inp_port_filter.textChanged.connect(self._on_portfolio_filter_changed)

        self.combo_port_sort = QComboBox()
        self.combo_port_sort.setFixedHeight(32)
        self.combo_port_sort.addItem("Sırala: Portföy Payı", "weight_desc")
        self.combo_port_sort.addItem("Sırala: Kâr / Zarar (Tutar)", "pl_desc")
        self.combo_port_sort.addItem("Sırala: Kâr / Zarar (%)", "pl_pct_desc")
        self.combo_port_sort.addItem("Sırala: Günlük Değişim (%)", "daily_desc")
        self.combo_port_sort.addItem("Sırala: Alfabetik (A → Z)", "alpha_asc")
        s_idx = self.combo_port_sort.findData(self.portfolio_sort_mode)
        if s_idx >= 0:
            self.combo_port_sort.setCurrentIndex(s_idx)
        apply_combo_view(self.combo_port_sort)
        self.combo_port_sort.currentIndexChanged.connect(self._on_portfolio_sort_changed)

        util_bar.addWidget(self.lbl_pos_count)
        util_bar.addStretch()
        util_bar.addWidget(self.inp_port_filter)
        util_bar.addWidget(self.combo_port_sort)
        lay.addLayout(util_bar)

        # ── 3. Serene Hairline Stock Ledger Card (Demo 1) ──
        ledger = QFrame()
        ledger.setObjectName("LedgerCard")
        self._ledger_card = ledger
        ledger_lay = QVBoxLayout(ledger)
        ledger_lay.setContentsMargins(0, 0, 0, 0)
        ledger_lay.setSpacing(0)

        # Column Header Row (pixel-matched with row's 2px left border + avatar width)
        self._col_hdr = QFrame()
        self._col_hdr.setFixedHeight(40)
        ch_lay = QHBoxLayout(self._col_hdr)
        ch_lay.setContentsMargins(20, 0, 16, 0)
        ch_lay.setSpacing(14)

        self._hdr_avatar_pad = QWidget()
        self._hdr_avatar_pad.setFixedWidth(32 if self._row_density == "compact" else 38)
        self._hdr_avatar_pad.setStyleSheet("background: transparent;")

        lbl_h1 = QLabel("HİSSE / POZİSYON")
        lbl_h2 = QLabel("DAĞILIM")
        lbl_h2.setFixedWidth(112)
        lbl_h3 = QLabel("DEĞER / KÂR-ZARAR")
        lbl_h3.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self._col_hdr_labels = [lbl_h1, lbl_h2, lbl_h3]
        lbl_h4 = QLabel("")
        lbl_h4.setFixedWidth(122)

        ch_lay.addWidget(self._hdr_avatar_pad)
        ch_lay.addWidget(lbl_h1, 3)
        ch_lay.addWidget(lbl_h2)
        ch_lay.addWidget(lbl_h3, 2)
        ch_lay.addWidget(lbl_h4)
        ledger_lay.addWidget(self._col_hdr)

        self.port_scroll = QScrollArea()
        self.port_scroll.setWidgetResizable(True)
        self.port_inner = QWidget()
        self.port_inner.setStyleSheet("background: transparent;")
        self.port_vbox = QVBoxLayout(self.port_inner)
        self.port_vbox.setContentsMargins(0, 0, 0, 0)
        self.port_vbox.setSpacing(0)
        self.port_vbox.addStretch()
        self.port_scroll.setWidget(self.port_inner)
        ledger_lay.addWidget(self.port_scroll, 1)

        lay.addWidget(ledger, 1)
        self.pages.addWidget(page)

    def _build_dividends_page(self):
        page = QWidget()
        self._div_page = page
        lay = QVBoxLayout(page)
        lay.setContentsMargins(28, 22, 28, 12)
        lay.setSpacing(16)

        hero = QFrame()
        hero.setObjectName("DivHero")
        self._div_hero = hero
        dh_lay = QHBoxLayout(hero)
        dh_lay.setContentsMargins(26, 20, 24, 20)

        left_col = QVBoxLayout()
        left_col.setSpacing(4)
        self._lbl_div_cap = QLabel("TAHMİNİ YILLIK PASİF GELİR")
        self.lbl_total_div_year = QLabel("0,00 TL")
        self.lbl_total_div_month = QLabel("Aylık Ortalama: 0,00 TL")
        left_col.addWidget(self._lbl_div_cap)
        left_col.addWidget(self.lbl_total_div_year)
        left_col.addWidget(self.lbl_total_div_month)
        dh_lay.addLayout(left_col, 1)

        self._btn_div_cal = QPushButton("BIST100 Temettü Takvimi  →")
        self._btn_div_cal.setFixedHeight(36)
        self._btn_div_cal.setCursor(Qt.PointingHandCursor)
        self._btn_div_cal.setFocusPolicy(Qt.TabFocus)
        self._btn_div_cal.clicked.connect(self.open_bist_calendar)
        dh_lay.addWidget(self._btn_div_cal, 0, Qt.AlignVCenter)
        lay.addWidget(hero)

        self._lbl_div_strip = QLabel("TAHMİNİ AYLIK DAĞILIM")
        lay.addWidget(self._lbl_div_strip)

        self.cal_scroll = QScrollArea()
        self.cal_scroll.setWidgetResizable(True)
        self.cal_scroll.setFixedHeight(92)
        self.cal_inner = QWidget()
        self.cal_inner.setStyleSheet("background: transparent;")
        self.cal_hbox = QHBoxLayout(self.cal_inner)
        self.cal_hbox.setSpacing(10)
        self.cal_hbox.setContentsMargins(0, 2, 0, 4)
        self.cal_hbox.addStretch()
        self.cal_scroll.setWidget(self.cal_inner)
        lay.addWidget(self.cal_scroll)

        self._div_card = QFrame()
        self._div_card.setObjectName("DivLedger")
        dc_lay = QVBoxLayout(self._div_card)
        dc_lay.setContentsMargins(0, 0, 0, 0)
        self.div_scroll = QScrollArea()
        self.div_scroll.setWidgetResizable(True)
        self.div_inner = QWidget()
        self.div_inner.setStyleSheet("background: transparent;")
        self.div_vbox = QVBoxLayout(self.div_inner)
        self.div_vbox.setSpacing(0)
        self.div_vbox.setContentsMargins(0, 0, 0, 0)
        self.div_vbox.addStretch()
        self.div_scroll.setWidget(self.div_inner)
        dc_lay.addWidget(self.div_scroll)
        lay.addWidget(self._div_card, 1)

        self.pages.addWidget(page)

    def _build_favorites_page(self):
        page = QWidget()
        self._fav_page = page
        lay = QVBoxLayout(page)
        lay.setContentsMargins(28, 22, 28, 12)
        lay.setSpacing(16)

        hdr = QHBoxLayout()
        hdr.setSpacing(10)
        self._lbl_fav_hdr = QLabel("Takip Listem")
        self.combo_fav_add = QComboBox()
        self.combo_fav_add.setEditable(True)
        self.combo_fav_add.setFixedHeight(36)
        self.combo_fav_add.setFixedWidth(160)
        self.combo_fav_add.addItems(BIST100_TICKERS)
        apply_combo_view(self.combo_fav_add)

        self._btn_fav_add = QPushButton("+  Ekle")
        self._btn_fav_add.setFixedHeight(36)
        self._btn_fav_add.setCursor(Qt.PointingHandCursor)
        self._btn_fav_add.setFocusPolicy(Qt.TabFocus)
        self._btn_fav_add.setStyleSheet(build_primary_btn_qss())
        self._btn_fav_add.clicked.connect(self.add_manual_favorite)

        hdr.addWidget(self._lbl_fav_hdr)
        hdr.addStretch()
        hdr.addWidget(self.combo_fav_add)
        hdr.addWidget(self._btn_fav_add)
        lay.addLayout(hdr)

        self._fav_card = QFrame()
        self._fav_card.setObjectName("FavLedger")
        cl = QVBoxLayout(self._fav_card)
        cl.setContentsMargins(0, 0, 0, 0)
        self.fav_scroll = QScrollArea()
        self.fav_scroll.setWidgetResizable(True)
        self.fav_inner = QWidget()
        self.fav_inner.setStyleSheet("background: transparent;")
        self.fav_vbox = QVBoxLayout(self.fav_inner)
        self.fav_vbox.setSpacing(0)
        self.fav_vbox.setContentsMargins(0, 0, 0, 0)
        self.fav_vbox.addStretch()
        self.fav_scroll.setWidget(self.fav_inner)
        cl.addWidget(self.fav_scroll)
        lay.addWidget(self._fav_card, 1)

        self.pages.addWidget(page)

    def _build_news_page(self):
        page = QWidget()
        self._news_page = page
        lay = QVBoxLayout(page)
        lay.setContentsMargins(28, 22, 28, 12)
        lay.setSpacing(14)

        hdr = QHBoxLayout()
        hdr.setSpacing(10)
        self._lbl_news_hdr = QLabel("Hisse Haberleri")
        self.lbl_news_count = QLabel("0")
        self.lbl_news_count.setVisible(False)

        self.inp_news_search = QLineEdit()
        self.inp_news_search.setPlaceholderText("Haber veya kaynak ara...")
        self.inp_news_search.setFixedSize(230, 34)
        self.inp_news_search.textChanged.connect(self._on_news_search_changed)

        hdr.addWidget(self._lbl_news_hdr)
        hdr.addWidget(self.lbl_news_count, 0, Qt.AlignVCenter)
        hdr.addStretch()
        hdr.addWidget(self.inp_news_search)
        lay.addLayout(hdr)

        self.news_filter_bar = QWidget()
        self.news_filter_bar.setStyleSheet("background: transparent;")
        self.news_filter_lay = QHBoxLayout(self.news_filter_bar)
        self.news_filter_lay.setContentsMargins(0, 0, 0, 0)
        self.news_filter_lay.setSpacing(6)
        self.news_filter_lay.addStretch()
        lay.addWidget(self.news_filter_bar)

        self.news_scroll = QScrollArea()
        self.news_scroll.setWidgetResizable(True)
        self.news_inner = QWidget()
        self.news_inner.setStyleSheet("background: transparent;")
        self.news_vbox = QVBoxLayout(self.news_inner)
        self.news_vbox.setSpacing(12)
        self.news_vbox.setContentsMargins(0, 2, 6, 12)
        self.news_vbox.addStretch()
        self.news_scroll.setWidget(self.news_inner)
        lay.addWidget(self.news_scroll, 1)

        self.pages.addWidget(page)

    def _build_assets_page(self):
        page = QWidget()
        self._asset_page = page
        lay = QVBoxLayout(page)
        lay.setContentsMargins(28, 22, 28, 12)
        lay.setSpacing(16)

        hdr = QHBoxLayout()
        hdr.setSpacing(10)
        self._lbl_asset_hdr = QLabel("Döviz ve Değerli Madenler")
        self._btn_ocr_asset = QPushButton("Görselden Aktar")
        self._btn_ocr_asset.setFixedHeight(36)
        self._btn_ocr_asset.setCursor(Qt.PointingHandCursor)
        self._btn_ocr_asset.setFocusPolicy(Qt.TabFocus)
        self._btn_ocr_asset.clicked.connect(self.open_screenshot_import)

        self._btn_add_asset = QPushButton("+  Varlık Ekle")
        self._btn_add_asset.setFixedHeight(36)
        self._btn_add_asset.setCursor(Qt.PointingHandCursor)
        self._btn_add_asset.setFocusPolicy(Qt.TabFocus)
        self._btn_add_asset.setStyleSheet(build_primary_btn_qss())
        self._btn_add_asset.clicked.connect(self.add_asset_ui)

        hdr.addWidget(self._lbl_asset_hdr)
        hdr.addStretch()
        hdr.addWidget(self._btn_ocr_asset)
        hdr.addWidget(self._btn_add_asset)
        lay.addLayout(hdr)

        self._asset_card = QFrame()
        self._asset_card.setObjectName("AssetLedger")
        cl = QVBoxLayout(self._asset_card)
        cl.setContentsMargins(0, 0, 0, 0)
        self.asset_scroll = QScrollArea()
        self.asset_scroll.setWidgetResizable(True)
        self.asset_inner = QWidget()
        self.asset_inner.setStyleSheet("background: transparent;")
        self.asset_vbox = QVBoxLayout(self.asset_inner)
        self.asset_vbox.setSpacing(0)
        self.asset_vbox.setContentsMargins(0, 0, 0, 0)
        self.asset_vbox.addStretch()
        self.asset_scroll.setWidget(self.asset_inner)
        cl.addWidget(self.asset_scroll)
        lay.addWidget(self._asset_card, 1)

        self.pages.addWidget(page)

    def _build_market_page(self):
        page = QWidget()
        self._mkt_page = page
        lay = QVBoxLayout(page)
        lay.setContentsMargins(28, 22, 28, 12)
        lay.setSpacing(14)

        self._lbl_mkt_hdr = QLabel("Canlı Piyasa Verileri")
        lay.addWidget(self._lbl_mkt_hdr)

        self._mkt_scroll = QScrollArea()
        self._mkt_scroll.setWidgetResizable(True)
        self._mkt_inner = QWidget()
        mkt_lay = QVBoxLayout(self._mkt_inner)
        mkt_lay.setContentsMargins(0, 4, 4, 10)
        mkt_lay.setSpacing(16)

        self._lbl_fx_sec = QLabel("DÖVİZ KURLARI")
        mkt_lay.addWidget(self._lbl_fx_sec)

        self.forex_grid_widget = QWidget()
        self.forex_grid_widget.setStyleSheet("background: transparent;")
        self.forex_grid = QGridLayout(self.forex_grid_widget)
        self.forex_grid.setContentsMargins(0, 0, 0, 0)
        self.forex_grid.setSpacing(10)
        mkt_lay.addWidget(self.forex_grid_widget)

        self._lbl_mt_sec = QLabel("ALTIN VE DEĞERLİ MADENLER")
        mkt_lay.addWidget(self._lbl_mt_sec)

        self.metals_grid_widget = QWidget()
        self.metals_grid_widget.setStyleSheet("background: transparent;")
        self.metals_grid = QGridLayout(self.metals_grid_widget)
        self.metals_grid.setContentsMargins(0, 0, 0, 0)
        self.metals_grid.setSpacing(10)
        mkt_lay.addWidget(self.metals_grid_widget)
        mkt_lay.addStretch()

        self._mkt_scroll.setWidget(self._mkt_inner)
        lay.addWidget(self._mkt_scroll, 1)
        self.pages.addWidget(page)

    # ── Navigation, Settings Gear, Theme Engine, Privacy Mode & Events ──

    def switch_page(self, idx: int):
        if 0 <= idx < self.pages.count():
            self.pages.setCurrentIndex(idx)
            is_settings = idx == getattr(self, "_settings_page_index", -1)
            if not is_settings:
                self._last_non_settings_idx = idx
            if hasattr(self, "btn_settings"):
                self.btn_settings.setChecked(is_settings)
                self.btn_settings.update()
            for i, btn in enumerate(self._nav_buttons):
                btn.set_active((not is_settings) and (i == idx))

    def open_settings(self):
        if hasattr(self, "settings_page"):
            self.settings_page.refresh_from_disk()
            self.switch_page(self._settings_page_index)

    def toggle_settings_page(self):
        if self.pages.currentIndex() == getattr(self, "_settings_page_index", -1):
            self.switch_page(self._last_non_settings_idx)
        else:
            self.open_settings()

    def apply_theme(self, mode: str = None, initial: bool = False):
        """Applies Dark ('dark') or Light ('light') color mode across the entire Plutus window live."""
        t = set_active_theme(mode or get_theme()["mode"])
        light = is_light_mode()

        self.setStyleSheet(build_main_window_qss())
        if self.centralWidget():
            self.centralWidget().setStyleSheet(f"background: {t['bg_canvas']}; border-radius: 0;")
        self.title_bar.apply_theme()

        self._sidebar.setStyleSheet(
            f"QFrame#LeftSidebar {{ background: {t['bg_sidebar']}; border: none; border-right: 1px solid {t['border_hairline']}; }}"
        )
        self._brand_lbl.setStyleSheet(
            f"color: {t['text_primary']}; font-size: 16px; font-weight: 900; letter-spacing: 3.2px; "
            f"font-family: {SANS_FONT}; background: transparent; border: none;"
        )
        self._btn_search.setStyleSheet(build_search_trigger_qss())
        self._lbl_search_txt.setStyleSheet(
            f"color: {t['text_muted']}; font-size: 12px; font-weight: 500; background: transparent; border: none;"
        )
        self._lbl_search_kbd.setStyleSheet(
            f"color: {t['text_secondary']}; background: {t['ghost_bg']}; border: 1px solid {t['border_strong']}; "
            f"border-radius: 6px; padding: 1px 6px; font-size: 9.5px; font-weight: 700; font-family: {MONO_FONT};"
        )
        self._rates_card.setStyleSheet(
            f"QFrame {{ background: {t['bg_input'] if light else 'rgba(255, 255, 255, 0.025)'}; "
            f"border: 1px solid {t['border_hairline']}; border-radius: 10px; }}"
        )
        self.lbl_live_clock.setStyleSheet(
            f"color: {t['text_muted']}; font-size: 9.5px; font-weight: 600; font-family: {MONO_FONT}; background: transparent; border: none;"
        )
        self.lbl_live_rates.setStyleSheet(
            f"color: {t['text_secondary']}; font-size: 10.5px; font-weight: 700; font-family: {MONO_FONT}; background: transparent; border: none;"
        )
        self.lbl_last_sync.setStyleSheet(
            f"color: {t['text_muted']}; font-size: 9.5px; font-weight: 600; font-family: {SANS_FONT}; background: transparent; border: none;"
        )

        ghost_btn_qss = build_ghost_btn_qss()
        self.btn_refresh.setStyleSheet(ghost_btn_qss)
        for nb in self._nav_buttons:
            nb.update()
        self.btn_settings.update()
        self.btn_logout.update()
        self._apply_live_badge_style(self._live_state)

        for pg in (
            self._stage_wrap, self.pages, self._port_page, self._div_page,
            self._fav_page, self._news_page, self._asset_page, self._mkt_page, self._perf_wrap,
        ):
            pg.setStyleSheet(f"background: {t['bg_canvas']};")

        # Portfolio Hero & Ledger
        self._hero_card.setStyleSheet(build_hero_card_qss(object_name="HeroCard"))
        self._lbl_hero_cap.setStyleSheet(
            f"color: {t['text_secondary']}; font-size: 10.5px; font-weight: 700; letter-spacing: 1.5px; "
            f"font-family: {SANS_FONT}; background: transparent; border: none;"
        )
        self.lbl_info.setStyleSheet(
            f"color: {t['text_primary']}; font-size: 32px; font-weight: 800; font-family: {MONO_FONT}; background: transparent; border: none;"
        )
        self.lbl_total.setStyleSheet(
            f"color: {t['text_secondary']}; font-size: 12.5px; font-weight: 600; font-family: {SANS_FONT}; background: transparent; border: none;"
        )
        if self._hero_pl_style_key is not None:
            self._apply_hero_pl_style(self._hero_pl_style_key[0])
        self._curr_pill.setStyleSheet(
            f"QFrame {{ background: {t['bg_input']}; border: 1px solid {t['border_strong']}; border-radius: 8px; }}"
        )
        self._update_currency_button_styles()
        self._btn_ocr_port.setStyleSheet(ghost_btn_qss)
        self.btn_report_menu.setStyleSheet(ghost_btn_qss)
        if hasattr(self, "_btn_add_stock"):
            self._btn_add_stock.setStyleSheet(build_primary_btn_qss())
        self.btn_privacy.update()

        self.lbl_pos_count.setStyleSheet(
            f"color: {t['text_secondary']}; font-size: 12px; font-weight: 700; font-family: {SANS_FONT}; background: transparent; border: none;"
        )
        inp_qss = (
            f"QLineEdit {{ background: {t['bg_surface']}; color: {t['text_primary']}; border: 1px solid {t['border_strong']}; "
            f"border-radius: 8px; padding: 0 12px; font-size: 12px; font-family: {SANS_FONT}; }} "
            f"QLineEdit:focus {{ border: 1.5px solid {t['accent_cyan']}; }}"
        )
        self.inp_port_filter.setStyleSheet(inp_qss)
        apply_combo_view(self.combo_port_sort)
        apply_combo_view(self.combo_fav_add)

        self._ledger_card.setStyleSheet(build_ledger_card_qss(object_name="LedgerCard"))
        self._div_card.setStyleSheet(build_ledger_card_qss(object_name="DivLedger"))
        self._fav_card.setStyleSheet(build_ledger_card_qss(object_name="FavLedger"))
        self._asset_card.setStyleSheet(build_ledger_card_qss(object_name="AssetLedger"))

        self._col_hdr.setStyleSheet(
            f"QFrame {{ background: transparent; border: none; border-bottom: 1px solid {t['border_divider']}; }}"
        )
        hdr_qss = (
            f"color: {t['text_secondary']}; font-size: 10px; font-weight: 700; letter-spacing: 1.2px; "
            f"font-family: {SANS_FONT}; background: transparent; border: none;"
        )
        for hl in self._col_hdr_labels:
            hl.setStyleSheet(hdr_qss)

        ledger_scroll_qss = f"QScrollArea {{ border: none; background: transparent; }} {build_scrollbar_qss()}"
        for sc in (self.port_scroll, self.div_scroll, self.fav_scroll, self.news_scroll, self.asset_scroll):
            sc.setStyleSheet(ledger_scroll_qss)
        self.cal_scroll.setStyleSheet(build_scrollarea_qss())
        self._mkt_scroll.setStyleSheet(build_scrollarea_qss())
        self._mkt_inner.setStyleSheet(f"background: {t['bg_canvas']};")

        # Dividends
        self._div_hero.setStyleSheet(
            f"QFrame#DivHero {{ background: {t['bg_surface']}; border: 1px solid rgba(16, 185, 129, 0.28); "
            "border-top: 1px solid rgba(16, 185, 129, 0.45); border-radius: 14px; }"
        )
        self._lbl_div_cap.setStyleSheet(
            f"color: {t['accent_emerald']}; font-size: 10.5px; font-weight: 700; letter-spacing: 1.5px; "
            f"font-family: {SANS_FONT}; background: transparent; border: none;"
        )
        self.lbl_total_div_year.setStyleSheet(
            f"color: {t['text_primary']}; font-size: 30px; font-weight: 800; font-family: {MONO_FONT}; background: transparent; border: none;"
        )
        self.lbl_total_div_month.setStyleSheet(
            f"color: {t['text_secondary']}; font-size: 12.5px; font-weight: 600; font-family: {MONO_FONT}; background: transparent; border: none;"
        )
        self._btn_div_cal.setStyleSheet(ghost_btn_qss)
        self._lbl_div_strip.setStyleSheet(
            f"color: {t['text_muted']}; font-size: 10.5px; font-weight: 700; letter-spacing: 1.4px; padding-left: 2px; background: transparent; border: none;"
        )

        page_hdr_qss = (
            f"color: {t['text_primary']}; font-size: 20px; font-weight: 800; font-family: {SANS_FONT}; background: transparent; border: none;"
        )
        for ph in (self._lbl_fav_hdr, self._lbl_news_hdr, self._lbl_asset_hdr, self._lbl_mkt_hdr, self._perf_hdr):
            ph.setStyleSheet(page_hdr_qss)

        self.lbl_news_count.setStyleSheet(build_pill_qss("cyan", rounded=True))
        self.inp_news_search.setStyleSheet(inp_qss)
        self._btn_ocr_asset.setStyleSheet(ghost_btn_qss)
        if hasattr(self, "_btn_fav_add"):
            self._btn_fav_add.setStyleSheet(build_primary_btn_qss())
        if hasattr(self, "_btn_add_asset"):
            self._btn_add_asset.setStyleSheet(build_primary_btn_qss())
        self._sync_news_filter_styles()

        sec_qss = f"color: {t['text_muted']}; font-size: 10.5px; font-weight: 700; letter-spacing: 1.4px; background: transparent; border: none;"
        self._lbl_fx_sec.setStyleSheet(sec_qss)
        self._lbl_mt_sec.setStyleSheet(sec_qss)

        self.performance_tab.apply_theme()
        self.settings_page.apply_theme()
        if hasattr(self, "chat_widget"):
            self.chat_widget.apply_theme()
        for row in self._stock_rows.values():
            if hasattr(row, "apply_theme"):
                row.apply_theme()
        for row in self._fav_rows.values():
            if hasattr(row, "apply_theme"):
                row.apply_theme()
        for row in self._asset_rows.values():
            if hasattr(row, "apply_theme"):
                row.apply_theme()

        if not initial and self.last_portfolio_data:
            m = self.last_portfolio_data.get("market") or {}
            self._render_all_views(self.last_portfolio_data, is_live_refresh=False)
            self.populate_news(self._all_news)
            self.populate_market(m.get("Döviz") or {}, m.get("Madenler") or {})

    # ── Settings Page Signal Receivers ──

    def _on_default_sort_setting_changed(self, sort_code: str):
        self.portfolio_sort_mode = sort_code or "weight_desc"
        idx = self.combo_port_sort.findData(self.portfolio_sort_mode)
        if idx >= 0 and idx != self.combo_port_sort.currentIndex():
            self.combo_port_sort.blockSignals(True)
            self.combo_port_sort.setCurrentIndex(idx)
            self.combo_port_sort.blockSignals(False)
        if self.last_portfolio_data:
            s = self.last_portfolio_data.get("summary", {})
            self.populate_portfolio(
                self.last_portfolio_data.get("details", []), s.get("total_value", 0), is_live_refresh=False
            )

    def _on_row_density_changed(self, density: str):
        self._row_density = density if density in ("standard", "compact") else "standard"
        if hasattr(self, "_hdr_avatar_pad"):
            self._hdr_avatar_pad.setFixedWidth(32 if self._row_density == "compact" else 38)
        if self.last_portfolio_data:
            s = self.last_portfolio_data.get("summary", {})
            m = self.last_portfolio_data.get("market", {})
            self.populate_portfolio(
                self.last_portfolio_data.get("details", []), s.get("total_value", 0), is_live_refresh=False
            )
            self.populate_favorites(self.last_portfolio_data.get("favorites_details", []))
            self.populate_assets(
                self.last_portfolio_data.get("user_assets", {}),
                m.get("Döviz", {}),
                m.get("Madenler", {}),
            )

    def _on_live_auto_setting_changed(self, enabled: bool):
        self._live_enabled = bool(enabled)
        if self._live_enabled:
            self._apply_live_badge_style("connecting")
            self._start_live_stream()
        else:
            self._stop_live_stream()
            self._apply_live_badge_style("paused")

    def _on_live_flash_setting_changed(self, enabled: bool):
        self._live_flash_enabled = bool(enabled)

    def _on_poll_interval_setting_changed(self, sec: int):
        self._fallback_poll_sec = int(sec or 30)
        self._fallback_poll_timer.setInterval(max(12_000, self._fallback_poll_sec * 1000))

    def _on_ai_bubble_setting_changed(self, visible: bool):
        if hasattr(self, "chat_widget"):
            self.chat_widget.btn_bubble.setVisible(bool(visible))
            if not visible and self.chat_widget.chat_frame.isVisible():
                self.chat_widget.chat_frame.hide()

    def _on_idle_lock_setting_changed(self, mins: int):
        self._idle_lock_minutes = int(mins or 0)
        self._last_user_activity_ts = time.monotonic()
        if self._idle_lock_minutes > 0:
            self._idle_check_timer.start()
        else:
            self._idle_check_timer.stop()

    def _on_backup_restored(self):
        cfg = get_user_settings()
        self.base_currency = cfg.get("default_currency", "TRY")
        self._row_density = cfg.get("row_density", "standard")
        self.apply_theme(cfg.get("theme_mode", "dark"))
        self.start_update()

    def _on_history_repaired(self, rows: list):
        if self.last_portfolio_data is not None:
            self.last_portfolio_data["history_rows"] = list(rows or [])
            div, sym = self._get_currency_divisor_and_symbol()
            self.performance_tab.update_history_chart(rows or [], div, sym, self.base_currency)

    def eventFilter(self, obj, event):
        if self._idle_lock_minutes > 0 and event.type() in (
            QEvent.MouseMove,
            QEvent.MouseButtonPress,
            QEvent.KeyPress,
            QEvent.Wheel,
        ):
            self._last_user_activity_ts = time.monotonic()
        return super().eventFilter(obj, event)

    def _check_idle_lock(self):
        if self._idle_lock_minutes <= 0 or not self.isVisible():
            return
        if (time.monotonic() - self._last_user_activity_ts) >= (self._idle_lock_minutes * 60.0):
            self._idle_check_timer.stop()
            self._stop_live_stream()
            self.logged_out = True
            self.close()

    def toggle_privacy_mode(self):
        self.privacy_mode = not self.privacy_mode
        self.btn_privacy.setChecked(self.privacy_mode)
        self.btn_privacy.set_icon_name("eye_off" if self.privacy_mode else "eye")
        if self.last_portfolio_data:
            self._render_all_views(self.last_portfolio_data, is_live_refresh=False)

    def _open_report_menu(self):
        menu = PlutusMenu(self)
        act_pdf = menu.addAction("PDF Portföy Raporu (.pdf)")
        act_xls = menu.addAction("Excel Tablosu (.xlsx)")
        res = menu.exec_(self.btn_report_menu.mapToGlobal(QPoint(0, self.btn_report_menu.height() + 4)))
        if res == act_pdf:
            self.export_portfolio("pdf")
        elif res == act_xls:
            self.export_portfolio("excel")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "chat_widget"):
            self.chat_widget.reposition()
        if hasattr(self, "ai_toast"):
            self.ai_toast.reposition()

    def _exit_app(self):
        self.logged_out = False
        self.close()

    def _logout(self):
        uname = get_current_user()
        dlg = LogoutDialog(self, username=uname)
        if dlg.exec_() == LogoutDialog.Accepted:
            self._stop_live_stream()
            self.logged_out = True
            self.close()

    def closeEvent(self, event):
        app_inst = QApplication.instance()
        if app_inst is not None:
            app_inst.removeEventFilter(self)
        if hasattr(self, "_idle_check_timer"):
            self._idle_check_timer.stop()
        self._stop_live_stream()
        for ch in self.findChildren(ChartDialog):
            ch.close()
        self.worker_manager.shutdown_all()
        if hasattr(self, "chat_widget"):
            self.chat_widget.shutdown()
        if hasattr(self, "ai_toast"):
            self.ai_toast.shutdown()
        super().closeEvent(event)

    # ── Command Palette & Currency Switcher ──

    def open_command_palette(self):
        dlg = CommandPaletteDialog(self, portfolio_data=self.last_portfolio_data)
        dlg.command_triggered.connect(self._handle_command_palette)
        dlg.exec_()

    def _handle_command_palette(self, action: str, val):
        if action == "chart":
            ChartDialog(self.engine, str(val), self)
        elif action == "ai":
            self.run_ai_analysis(str(val))
        elif action == "edit":
            self.edit_stock_by_ticker(str(val))
        elif action == "cmd":
            if val == "open_settings":
                self.open_settings()
            elif val == "import_screenshot":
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
            self.switch_page(int(val))

    def _update_currency_button_styles(self):
        t = get_theme()
        active_qss = (
            f"QPushButton {{ background: rgba(14, 165, 233, 0.18); color: {t['accent_cyan']}; "
            f"border: 1px solid rgba(56, 189, 248, 0.42); border-radius: 6px; "
            f"padding: 0px; font-size: 11px; font-weight: 800; font-family: {SANS_FONT}; }} "
            f"QPushButton:focus {{ border: 1.5px solid {t['accent_cyan']}; outline: none; }}"
        )
        idle_qss = (
            f"QPushButton {{ background: transparent; color: {t['text_secondary']}; border: 1px solid transparent; "
            f"border-radius: 6px; padding: 0px; font-size: 11px; font-weight: 700; font-family: {SANS_FONT}; }} "
            f"QPushButton:hover {{ background: {t['bg_elevated']}; color: {t['text_primary']}; }} "
            f"QPushButton:focus {{ border: 1.5px solid {t['accent_cyan']}; outline: none; }}"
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

    def format_currency(self, val_tl, decimals: int = 2, signed: bool = False, maskable: bool = True) -> str:
        div, sym = self._get_currency_divisor_and_symbol()
        if maskable and self.privacy_mode:
            return f"•••••• {sym}"
        val_d = to_decimal(val_tl, "0")
        div_d = to_decimal(div, "1")
        converted = (val_d / div_d) if div_d > Decimal("0") else Decimal("0")
        q = Decimal("1") if decimals == 0 else Decimal("1").scaleb(-decimals)
        rounded = float(converted.quantize(q, rounding=ROUND_HALF_UP))
        sign_prefix = "+" if (signed and rounded > 0) else ""
        return f"{sign_prefix}{_format_tr_decimal(rounded, decimals)} {sym}"

    def _format_hero_balance_html(self, val_tl) -> str:
        """Renders editorial bank-grade balance HTML with full-weight integer & muted smaller decimals."""
        t = get_theme()
        div, sym = self._get_currency_divisor_and_symbol()
        if self.privacy_mode:
            return f"<span style='color:{t['text_primary']};'>••••••</span><span style='font-size:18px; color:{t['text_secondary']}; font-weight:600;'> {sym}</span>"
        val_d = to_decimal(val_tl, "0")
        div_d = to_decimal(div, "1")
        converted = (val_d / div_d) if div_d > Decimal("0") else Decimal("0")
        rounded = float(converted.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
        formatted = _format_tr_decimal(rounded, 2)
        if "," in formatted:
            whole, frac = formatted.rsplit(",", 1)
            return (
                f"<span style='color:{t['text_primary']};'>{whole}</span>"
                f"<span style='font-size:18px; color:{t['text_secondary']}; font-weight:600;'>,{frac} {sym}</span>"
            )
        return f"<span style='color:{t['text_primary']};'>{formatted}</span><span style='font-size:18px; color:{t['text_secondary']};'> {sym}</span>"

    # ── Data Update & Rendering ──

    def start_update(self):
        if self.worker_manager.has_running(UpdateWorker):
            self._pending_update = True
            return
        self._pending_update = False
        self.lbl_last_sync.setText("Veriler güncelleniyor...")
        self.lbl_last_sync.setVisible(True)
        self.btn_refresh.setEnabled(False)
        self.btn_refresh.setText("Güncelleniyor...")
        w = UpdateWorker(self.engine, self)
        w.data_ready.connect(self._on_update_finished)
        w.error_occurred.connect(self._on_update_error)
        self.worker_manager.start(w)

    def _on_update_error(self, msg: str):
        self.btn_refresh.setEnabled(True)
        self.btn_refresh.setText("Güncelle")
        self.lbl_last_sync.setText(f"Hata: {msg[:36]}")
        self.lbl_last_sync.setVisible(True)
        if self._pending_update:
            self._pending_update = False
            self.start_update()

    def _on_update_finished(self, data: dict):
        self.btn_refresh.setEnabled(True)
        self.btn_refresh.setText("Güncelle")
        self.last_portfolio_data = data
        self._fx_spot_cache.clear()
        self._last_db_save_ts = time.monotonic()
        self._render_all_views(data, is_live_refresh=True)
        if self._live_enabled:
            self._start_live_stream()
        if self._pending_update:
            self._pending_update = False
            self.start_update()

    # ── Live Quote Stream & Zero-Flicker In-Place Updates ──

    def _apply_live_badge_style(self, state: str):
        self._live_state = state
        if not hasattr(self, "btn_live_toggle") or sip.isdeleted(self.btn_live_toggle):
            return
        t = get_theme()
        light = is_light_mode()
        specs = {
            "live": (
                "● CANLI",
                t["accent_emerald"],
                "rgba(5, 150, 105, 0.12)" if light else "rgba(16, 185, 129, 0.14)",
                "rgba(5, 150, 105, 0.36)" if light else "rgba(16, 185, 129, 0.36)",
            ),
            "connecting": (
                "● BAĞLANIYOR",
                t["accent_cyan"],
                "rgba(2, 132, 199, 0.12)" if light else "rgba(56, 189, 248, 0.14)",
                "rgba(2, 132, 199, 0.34)" if light else "rgba(56, 189, 248, 0.34)",
            ),
            "fallback": (
                "● OTO",
                t["accent_gold"],
                "rgba(217, 119, 6, 0.12)" if light else "rgba(251, 191, 36, 0.14)",
                "rgba(217, 119, 6, 0.36)" if light else "rgba(251, 191, 36, 0.36)",
            ),
            "paused": (
                "○ DURAKLAT",
                t["text_secondary"],
                "rgba(71, 85, 105, 0.10)" if light else "rgba(148, 163, 184, 0.10)",
                "rgba(71, 85, 105, 0.28)" if light else "rgba(148, 163, 184, 0.24)",
            ),
        }
        label, fg, bg, bd = specs.get(state, specs["connecting"])
        self.btn_live_toggle.setText(label)
        self.btn_live_toggle.setStyleSheet(
            f"QPushButton {{ color: {fg}; background: {bg}; border: 1px solid {bd}; border-radius: 6px; "
            f"padding: 0 7px; font-size: 9px; font-weight: 800; letter-spacing: 0.6px; font-family: {MONO_FONT}; }} "
            f"QPushButton:hover {{ border-color: {fg}; }} "
            f"QPushButton:focus {{ border: 1.5px solid {t['accent_cyan']}; outline: none; }}"
        )

    def _collect_live_symbols(self) -> list:
        syms = []
        seen = set()
        d = self.last_portfolio_data or {}
        for item in d.get("details") or []:
            nt = normalize_ticker(item.get("ticker", ""))
            if nt and nt not in seen:
                seen.add(nt)
                syms.append(nt)
        for item in d.get("favorites_details") or []:
            nt = normalize_ticker(item.get("ticker", ""))
            if nt and nt not in seen:
                seen.add(nt)
                syms.append(nt)
        for fx_sym in ("USDTRY=X", "EURTRY=X", "GBPTRY=X", "CHFTRY=X", "GC=F", "SI=F"):
            if fx_sym not in seen:
                seen.add(fx_sym)
                syms.append(fx_sym)
        return syms

    def _start_live_stream(self):
        if not self._live_enabled or not self.engine:
            return
        syms = self._collect_live_symbols()
        if (
            self._live_stream_worker is not None
            and not sip.isdeleted(self._live_stream_worker)
            and self._live_stream_worker.isRunning()
        ):
            self._live_stream_worker.update_symbols(syms)
        else:
            self._apply_live_badge_style("connecting")
            w = LiveQuoteStreamWorker(self.engine, syms, self)
            w.quotes_batch.connect(lambda q: self._on_live_quotes_received(q, from_stream=True))
            w.connection_state.connect(self._on_live_state_changed)
            self._live_stream_worker = w
            self.worker_manager.start(w)
        if not self._fallback_poll_timer.isActive():
            self._fallback_poll_timer.start()

    def _stop_live_stream(self):
        if hasattr(self, "_fallback_poll_timer"):
            self._fallback_poll_timer.stop()
        w = self._live_stream_worker
        self._live_stream_worker = None
        if w is not None and not sip.isdeleted(w):
            try:
                w.stop_stream()
            except RuntimeError:
                pass

    def _toggle_live_updates(self):
        self._live_enabled = not self._live_enabled
        if self._live_enabled:
            self._apply_live_badge_style("connecting")
            self._start_live_stream()
        else:
            self._stop_live_stream()
            self._apply_live_badge_style("paused")

    def _on_live_state_changed(self, state: str):
        if not self._live_enabled:
            return
        self._apply_live_badge_style(state)

    def _on_fallback_poll_tick(self):
        if not self._live_enabled or not self.engine or not self.last_portfolio_data:
            return
        if self.isMinimized():
            return
        if self.worker_manager.has_running(UpdateWorker) or self.worker_manager.has_running(LivePricePollWorker):
            return

        now_m = time.monotonic()
        # When WS is live, only run a quiet 60s sync for symbols that rarely push ticks (e.g. SI=F, CHFTRY=X)
        min_interval = 58.0 if self._live_state == "live" else max(12.0, float(self._fallback_poll_sec) - 2.0)
        if (now_m - self._last_poll_ts) < min_interval:
            return
        self._last_poll_ts = now_m

        # Throttled background SQLite daily snapshot (at most once every 5 minutes, off GUI thread)
        save_args = None
        if (now_m - self._last_db_save_ts) >= 300.0:
            s = self.last_portfolio_data.get("summary") or {}
            stock_d = to_decimal(s.get("total_value", 0), "0")
            asset_d = to_decimal(self.last_portfolio_data.get("total_assets_tl", 0), "0")
            grand_d = stock_d + asset_d
            if grand_d > Decimal("0"):
                save_args = (float(grand_d), float(to_decimal(s.get("annual_dividend", 0), "0")), get_current_user_id())
                self._last_db_save_ts = now_m

        syms = self._collect_live_symbols()
        pw = LivePricePollWorker(self.engine, syms, save_snapshot_args=save_args, parent=self)
        pw.quotes_ready.connect(lambda q: self._on_live_quotes_received(q, from_stream=False))
        self.worker_manager.start(pw)

    def _apply_hero_pl_style(self, pl_pos: bool):
        t = get_theme()
        style_key = (bool(pl_pos), t["mode"])
        if self._hero_pl_style_key == style_key:
            return
        self._hero_pl_style_key = style_key
        light = is_light_mode()
        pl_clr = t["accent_emerald"] if pl_pos else (t["accent_crimson"] if light else "#F87171")
        pl_bg = "rgba(16, 185, 129, 0.12)" if pl_pos else "rgba(239, 68, 68, 0.12)"
        self.lbl_hero_pl.setStyleSheet(
            f"color: {pl_clr}; background: {pl_bg}; border-radius: 6px; padding: 2px 8px; "
            f"font-size: 11px; font-weight: 700; font-family: {MONO_FONT}; border: none;"
        )

    def _on_live_quotes_received(self, quotes: dict, from_stream: bool = True):
        if not self._live_enabled or not quotes or not self.last_portfolio_data:
            return
        if from_stream:
            self._last_ws_tick_ts = time.monotonic()
            if self._live_state != "live":
                self._apply_live_badge_style("live")

        updated, changed_keys = apply_live_quotes_to_snapshot(
            self.last_portfolio_data, quotes, fx_spot_cache=self._fx_spot_cache
        )
        self.last_portfolio_data = updated

        s = updated.get("summary") or {}
        ts = s.get("timestamp", datetime.now().strftime("%H:%M:%S"))
        self.lbl_live_clock.setText(ts)
        self.lbl_last_sync.setVisible(False)

        if not changed_keys:
            return

        # 1. Patch Hero Balance Card & Sidebar Rates in-place (Decimal precision)
        details = updated.get("details") or []
        market = updated.get("market") or {}
        fx_map = market.get("Döviz") or {}
        mtl_map = market.get("Madenler") or {}
        user_assets = updated.get("user_assets") or {}

        total_hisse_dec = to_decimal(s.get("total_value", 0), "0")
        total_pl_dec = to_decimal(s.get("total_pl", 0), "0")
        total_pl_pct = float(to_decimal(s.get("total_pl_pct", 0), "0"))
        total_asset_dec = to_decimal(updated.get("total_assets_tl", 0), "0")

        usd_rate = float(to_decimal(fx_map.get("Dolar", 0), "0"))
        gold_rate = float(to_decimal(mtl_map.get("Gram Altın", 0), "0"))
        self.lbl_live_rates.setText(f"USD {_format_tr_decimal(usd_rate, 2)} ₺ • Gr {_format_tr_decimal(gold_rate, 0)} ₺")

        t = get_theme()
        self.lbl_info.setText(self._format_hero_balance_html(total_hisse_dec))
        net_val_txt = self.format_currency(total_hisse_dec + total_asset_dec)
        self.lbl_total.setText(
            f"<span style='color:{t['text_muted']};'>Net Varlık</span>&nbsp;&nbsp;"
            f"<span style='color:{t['text_primary']}; font-family:{MONO_FONT}; font-weight:700;'>{net_val_txt}</span>"
        )
        if details:
            pl_pos = total_pl_dec >= Decimal("0")
            pct_str = f"+%{_format_tr_decimal(abs(total_pl_pct), 2)}" if pl_pos else f"-%{_format_tr_decimal(abs(total_pl_pct), 2)}"
            pl_money = self.format_currency(total_pl_dec, signed=True)
            self.lbl_hero_pl.setText(f"{pl_money}  ({pct_str})")
            self._apply_hero_pl_style(pl_pos)
            self.lbl_hero_pl.setVisible(True)

        # 2. Patch StockLedgerRow widgets in-place (zero rebuild, preserves hover/scroll!)
        tot_hisse_d = total_hisse_dec
        for item in details:
            ticker = str(item.get("ticker", ""))
            nt = normalize_ticker(ticker)
            row = self._stock_rows.get(nt)
            if row is None or sip.isdeleted(row):
                continue
            price_d = to_decimal(item.get("price", 0), "0")
            lot = int(to_decimal(item.get("lot", 0), "0"))
            cost_d = to_decimal(item.get("cost", 0), "0")
            total_val_d = to_decimal(item.get("total_val", 0), "0")
            pl_d = to_decimal(item.get("profit_loss", 0), "0")
            pl_pct = float(to_decimal(item.get("profit_loss_pct", 0), "0"))
            daily_chg = float(to_decimal(item.get("daily_change_pct", 0), "0"))
            port_pct = float((total_val_d / tot_hisse_d) * Decimal("100")) if tot_hisse_d > Decimal("0") else 0.0

            price_f = float(price_d)
            prev_seen = self._previous_prices.get(ticker)
            flash_dir = 0
            if (
                self._live_flash_enabled
                and (nt in changed_keys or ticker in changed_keys)
                and prev_seen is not None
                and abs(price_f - prev_seen) > 1e-4
            ):
                flash_dir = 1 if price_f > prev_seen else -1
            self._previous_prices[ticker] = price_f

            lot_str = "••• Adet" if self.privacy_mode else f"{_format_tr_decimal(lot, 0)} Adet"
            subtitle = f"{lot_str}  •  Ort. {self.format_currency(cost_d, maskable=False)}  •  Son {self.format_currency(price_d, maskable=False)}"
            d_sign = "+" if daily_chg > 0 else ""
            daily_text = f"{d_sign}%{_format_tr_decimal(daily_chg, 2)}" if daily_chg >= 0 else f"-%{_format_tr_decimal(abs(daily_chg), 2)}"
            pl_pos = pl_d >= Decimal("0")
            pct_str = f"+%{_format_tr_decimal(abs(pl_pct), 2)}" if pl_pos else f"-%{_format_tr_decimal(abs(pl_pct), 2)}"
            pl_text = f"{self.format_currency(pl_d, signed=True)}  ({pct_str})"

            row.update_live_quote(
                subtitle_text=subtitle,
                daily_text=daily_text,
                daily_positive=(daily_chg >= 0),
                value_text=self.format_currency(total_val_d),
                pl_text=pl_text,
                pl_positive=pl_pos,
                weight_pct=port_pct,
                flash_direction=flash_dir,
            )

        # 3. Patch FavoriteLedgerRow widgets in-place
        for item in updated.get("favorites_details") or []:
            ticker = str(item.get("ticker", ""))
            nt = normalize_ticker(ticker)
            row = self._fav_rows.get(nt)
            if row is None or sip.isdeleted(row):
                continue
            if self.base_currency == "TRY" and nt not in changed_keys and ticker not in changed_keys:
                continue
            price_d = to_decimal(item.get("price", 0), "0")
            prev_d = to_decimal(item.get("previous_close", price_d), "0")
            change = float(((price_d - prev_d) / prev_d) * Decimal("100")) if prev_d > Decimal("0") else 0.0
            chg_txt = f"+%{_format_tr_decimal(abs(change), 2)}" if change >= 0 else f"-%{_format_tr_decimal(abs(change), 2)}"
            pf = float(price_d)
            prev_seen = self._previous_prices.get(f"fav:{nt}")
            fdir = (1 if pf > prev_seen else -1) if (self._live_flash_enabled and prev_seen is not None and abs(pf - prev_seen) > 1e-4) else 0
            self._previous_prices[f"fav:{nt}"] = pf
            row.update_live_quote(self.format_currency(price_d, maskable=False), chg_txt, change >= 0, flash_direction=fdir)

        # 4. Patch AssetLedgerRow widgets in-place when FX/metal rates move
        for a_name, qty in user_assets.items():
            if a_name not in changed_keys and self.base_currency == "TRY":
                continue
            row = self._asset_rows.get(a_name)
            if row is None or sip.isdeleted(row):
                continue
            unit_d = to_decimal(fx_map.get(a_name, mtl_map.get(a_name, 0)), "0")
            qty_d = to_decimal(qty, "0")
            total_d = qty_d * unit_d
            qty_txt = "•••" if self.privacy_mode else _format_tr_decimal(float(qty_d), 2)
            sub_txt = f"Miktar: {qty_txt}  •  Birim: {self.format_currency(unit_d, maskable=False)}"
            uf = float(unit_d)
            prev_u = self._previous_market_prices.get(a_name)
            fdir = (1 if uf > prev_u else -1) if (self._live_flash_enabled and prev_u is not None and abs(uf - prev_u) > 1e-6) else 0
            row.update_live_quote(sub_txt, self.format_currency(total_d), flash_direction=fdir)

        # 5. Patch Piyasalar live price tiles in-place
        all_mkt = {**fx_map, **mtl_map}
        for m_name, m_val in all_mkt.items():
            if m_name not in changed_keys:
                continue
            entry = self._market_tile_labels.get(m_name)
            if not entry:
                continue
            val_lbl, decs = entry
            if sip.isdeleted(val_lbl):
                continue
            mf = float(m_val)
            prev_m = self._previous_market_prices.get(m_name)
            val_lbl.setText(f"{_format_tr_decimal(mf, decs)} TL" if mf else "—")
            if self._live_flash_enabled and prev_m is not None and abs(mf - prev_m) > 1e-6:
                clr = t["accent_emerald"] if mf > prev_m else t["accent_crimson"]
                val_lbl.setStyleSheet(
                    f"color: {clr}; font-size: 15px; font-weight: 800; font-family: {MONO_FONT}; background: transparent; border: none;"
                )
                QTimer.singleShot(
                    450,
                    lambda lbl=val_lbl: (
                        lbl.setStyleSheet(
                            f"color: {get_theme()['text_primary']}; font-size: 15px; font-weight: 800; font-family: {MONO_FONT}; background: transparent; border: none;"
                        )
                        if not sip.isdeleted(lbl)
                        else None
                    ),
                )
            self._previous_market_prices[m_name] = mf

        # 6. Refresh Performance KPI strip in-place
        self.performance_tab.update_kpis(details, self.format_currency)

    def _render_all_views(self, data: dict, is_live_refresh: bool = False):
        s = data.get("summary", {})
        details = data.get("details", [])
        m = data.get("market", {})
        user_assets = data.get("user_assets", {})
        news = data.get("news", [])
        fav_details = data.get("favorites_details", [])
        total_hisse_dec = to_decimal(s.get("total_value", 0), "0")
        total_pl_dec = to_decimal(s.get("total_pl", 0), "0")
        total_pl_pct = float(to_decimal(s.get("total_pl_pct", 0), "0"))
        total_div_dec = to_decimal(s.get("annual_dividend", 0), "0")
        ts = s.get("timestamp", datetime.now().strftime("%H:%M:%S"))

        usd_rate = float(to_decimal(m.get("Döviz", {}).get("Dolar", 0), "0"))
        gold_rate = float(to_decimal(m.get("Madenler", {}).get("Gram Altın", 0), "0"))
        self.lbl_live_clock.setText(ts)
        self.lbl_last_sync.setVisible(False)
        self.lbl_live_rates.setText(f"USD {_format_tr_decimal(usd_rate, 2)} ₺ • Gr {_format_tr_decimal(gold_rate, 0)} ₺")

        # Compute total FX/metal assets via Decimal
        total_asset_dec = Decimal("0.00")
        fx_map = m.get("Döviz", {})
        mtl_map = m.get("Madenler", {})
        for name, qty in user_assets.items():
            unit_p = to_decimal(fx_map.get(name, mtl_map.get(name, 0)), "0")
            total_asset_dec += to_decimal(qty, "0") * unit_p

        t = get_theme()
        self.lbl_info.setText(self._format_hero_balance_html(total_hisse_dec))
        net_val_txt = self.format_currency(total_hisse_dec + total_asset_dec)
        self.lbl_total.setText(
            f"<span style='color:{t['text_muted']};'>Net Varlık</span>&nbsp;&nbsp;"
            f"<span style='color:{t['text_primary']}; font-family:{MONO_FONT}; font-weight:700;'>{net_val_txt}</span>"
        )

        if details:
            pl_pos = total_pl_dec >= Decimal("0")
            sign = "+" if pl_pos else ""
            pct_str = f"{sign}%{_format_tr_decimal(abs(total_pl_pct), 2)}" if pl_pos else f"-%{_format_tr_decimal(abs(total_pl_pct), 2)}"
            pl_money = self.format_currency(total_pl_dec, signed=True)
            self.lbl_hero_pl.setText(f"{pl_money}  ({pct_str})")
            self._apply_hero_pl_style(pl_pos)
            self.lbl_hero_pl.setVisible(True)
        else:
            self.lbl_hero_pl.setVisible(False)

        self.populate_portfolio(details, float(total_hisse_dec), is_live_refresh=is_live_refresh)
        self.populate_dividends(details, float(total_div_dec), data.get("dividend_calendar"))
        self.populate_favorites(fav_details)
        self.populate_assets(user_assets, fx_map, mtl_map)

        if is_live_refresh:
            self.populate_news(news)
            self.populate_market(fx_map, mtl_map)
            if hasattr(self, "settings_page"):
                self.settings_page.refresh_from_disk()

        div, sym = self._get_currency_divisor_and_symbol()
        self.performance_tab.update_kpis(details, self.format_currency)
        self.performance_tab.update_history_chart(data.get("history_rows", []), div, sym, self.base_currency)

    # ── Stock Portfolio Ledger Population ──

    @staticmethod
    def _clear_vbox(vbox: QVBoxLayout):
        while vbox.count() > 1:
            item = vbox.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

    def _on_portfolio_filter_changed(self, text: str):
        self.portfolio_filter_text = (text or "").strip().upper()
        if self.last_portfolio_data:
            s = self.last_portfolio_data.get("summary", {})
            self.populate_portfolio(
                self.last_portfolio_data.get("details", []), s.get("total_value", 0), is_live_refresh=False
            )

    def _on_portfolio_sort_changed(self, _idx: int):
        self.portfolio_sort_mode = self.combo_port_sort.currentData() or "weight_desc"
        if self.last_portfolio_data:
            s = self.last_portfolio_data.get("summary", {})
            self.populate_portfolio(
                self.last_portfolio_data.get("details", []), s.get("total_value", 0), is_live_refresh=False
            )

    def populate_portfolio(self, details: list, total_hisse_val: float, is_live_refresh: bool = False):
        self._clear_vbox(self.port_vbox)
        self._stock_rows = {}

        if not details:
            self.lbl_pos_count.setText("Pozisyonlar (0)")
            lbl = QLabel("Henüz hisse eklenmedi.\nSağ üstten '+ Hisse Ekle' veya 'Görselden Aktar' kullanabilirsiniz.")
            lbl.setStyleSheet(f"color: {get_theme()['text_muted']}; font-size: 13px; padding: 48px; background: transparent; border: none;")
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

        self.lbl_pos_count.setText(f"Pozisyonlar ({len(filtered)})")

        if not filtered:
            lbl = QLabel(f"'{q}' aramasıyla eşleşen portföy hissesi bulunamadı.")
            lbl.setStyleSheet(f"color: {get_theme()['text_muted']}; font-size: 13px; padding: 36px; background: transparent; border: none;")
            lbl.setAlignment(Qt.AlignCenter)
            self.port_vbox.insertWidget(0, lbl)
            return

        tot_hisse_d = to_decimal(total_hisse_val, "0")
        last_idx = len(filtered) - 1

        for idx, item in enumerate(filtered):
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

            price_f = float(price_d)
            prev_seen = self._previous_prices.get(ticker)
            flash_dir = 0
            if is_live_refresh and self._live_flash_enabled and prev_seen is not None and abs(price_f - prev_seen) > 1e-4:
                flash_dir = 1 if price_f > prev_seen else -1
            if is_live_refresh:
                self._previous_prices[ticker] = price_f

            lot_str = "••• Adet" if self.privacy_mode else f"{_format_tr_decimal(lot, 0)} Adet"
            cost_str = self.format_currency(cost_d, maskable=False)
            price_str = self.format_currency(price_d, maskable=False)
            subtitle = f"{lot_str}  •  Ort. {cost_str}  •  Son {price_str}"

            d_sign = "+" if daily_chg > 0 else ""
            daily_text = f"{d_sign}%{_format_tr_decimal(daily_chg, 2)}" if daily_chg >= 0 else f"-%{_format_tr_decimal(abs(daily_chg), 2)}"

            pl_pos = pl_d >= Decimal("0")
            pct_str = f"+%{_format_tr_decimal(abs(pl_pct), 2)}" if pl_pos else f"-%{_format_tr_decimal(abs(pl_pct), 2)}"
            pl_text = f"{self.format_currency(pl_d, signed=True)}  ({pct_str})"

            rsi_v = item.get("rsi", "N/A")
            yld_v = float(to_decimal(item.get("yield", 0), "0"))
            ann_div_str = self.format_currency(item.get("annual_dividend", 0))
            tooltip = (
                f"{clean}  •  RSI(14): {rsi_v}\n"
                f"5Y Ort. Temettü Verimi: %{_format_tr_decimal(yld_v, 2)}\n"
                f"Tahmini Yıllık Temettü: {ann_div_str}\n"
                "Çift tıklayarak teknik grafiği açabilirsiniz."
            )

            row = StockLedgerRow(
                ticker=ticker,
                clean_ticker=clean,
                subtitle_text=subtitle,
                daily_text=daily_text,
                daily_positive=(daily_chg >= 0),
                value_text=self.format_currency(total_val_d),
                pl_text=pl_text,
                pl_positive=pl_pos,
                weight_pct=port_pct,
                weight_color=get_theme()["accent_cyan"],
                tooltip_text=tooltip,
                show_divider=(idx < last_idx),
                flash_direction=flash_dir,
                compact=(self._row_density == "compact"),
                parent=self.port_inner,
            )
            row.chart_requested.connect(lambda t: ChartDialog(self.engine, t, self))
            row.ai_requested.connect(self.run_ai_analysis)
            row.edit_requested.connect(self.edit_stock_by_ticker)
            row.delete_requested.connect(self.remove_stock_by_ticker)
            row.context_menu_requested.connect(self.show_context_menu)
            if self._analyzing_ticker and normalize_ticker(ticker) == self._analyzing_ticker:
                row.set_analyzing(True)
            self._stock_rows[normalize_ticker(ticker)] = row
            self.port_vbox.insertWidget(self.port_vbox.count() - 1, row)

    # ── Dividends Page Population ──

    def populate_dividends(self, details: list, total_div: float, preloaded_calendar=None):
        tot_div_d = to_decimal(total_div, "0")
        self.lbl_total_div_year.setText(self.format_currency(tot_div_d))
        self.lbl_total_div_month.setText(f"Aylık Ortalama: {self.format_currency(tot_div_d / Decimal('12'))}")

        self._clear_vbox(self.div_vbox)
        while self.cal_hbox.count() > 1:
            it = self.cal_hbox.takeAt(0)
            w = it.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

        div_items = [d for d in (details or []) if to_decimal(d.get("annual_dividend", 0), "0") > Decimal("0")]
        div_items.sort(key=lambda x: float(to_decimal(x.get("annual_dividend", 0), "0")), reverse=True)

        if not div_items:
            lbl = QLabel("Portföyünüzde henüz temettü verisi bulunan hisse yok.")
            lbl.setStyleSheet(f"color: {get_theme()['text_muted']}; font-size: 13px; padding: 36px; background: transparent; border: none;")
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
                m_indices = [(sum(ord(ch) for ch in clean) % 5) + 2]
            per_tranche = ann_div_d / Decimal(str(len(m_indices)))
            for m_idx in m_indices:
                calendar_data[months[m_idx]].append({"name": clean, "val": per_tranche})

        t = get_theme()
        for m in months:
            items = calendar_data[m]
            if not items:
                continue
            total_m = sum((i["val"] for i in items), Decimal("0"))
            cal_card = QFrame()
            cal_card.setFixedSize(148, 76)
            cal_card.setStyleSheet(
                f"QFrame {{ background: {t['bg_surface']}; border: 1px solid {t['border_hairline']}; border-radius: 10px; }} "
                f"QFrame:hover {{ background: {t['bg_elevated']}; border-color: rgba(16,185,129,0.45); }}"
            )
            c_lay = QVBoxLayout(cal_card)
            c_lay.setContentsMargins(12, 9, 12, 9)
            c_lay.setSpacing(2)
            lbl_m = QLabel(m)
            lbl_m.setStyleSheet(f"color: {t['text_muted']}; font-size: 9.5px; font-weight: 700; letter-spacing: 1px; border: none; background: transparent;")
            lbl_val = QLabel(self.format_currency(total_m, decimals=0 if self.base_currency == "TRY" else 2))
            lbl_val.setStyleSheet(f"color: {t['accent_emerald']}; font-size: 13px; font-weight: 800; font-family: {MONO_FONT}; border: none; background: transparent;")
            comps = ", ".join(i["name"] for i in items[:2]) + (f" +{len(items) - 2}" if len(items) > 2 else "")
            lbl_c = QLabel(comps)
            lbl_c.setStyleSheet(f"color: {t['text_secondary']}; font-size: 10px; border: none; background: transparent;")
            c_lay.addWidget(lbl_m)
            c_lay.addWidget(lbl_val)
            c_lay.addWidget(lbl_c)
            self.cal_hbox.insertWidget(self.cal_hbox.count() - 1, cal_card)

        last_idx = len(div_items) - 1
        for idx, item in enumerate(div_items):
            clean = str(item.get("ticker", "")).replace(".IS", "")
            ann_div_d = to_decimal(item.get("annual_dividend", 0), "0")
            mon_div_d = ann_div_d / Decimal("12")
            yield_val = float(to_decimal(item.get("yield", 0), "0"))
            pay_pct = float((ann_div_d / tot_div_d) * Decimal("100")) if tot_div_d > Decimal("0") else 0.0

            row = QFrame()
            border_b = f"border-bottom: 1px solid {t['border_divider']};" if idx < last_idx else "border-bottom: none;"
            row.setFixedHeight(64)
            row.setStyleSheet(f"QFrame {{ background: transparent; border: none; {border_b} }} QFrame:hover {{ background: {t['row_hover']}; }}")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(18, 10, 18, 10)
            rl.setSpacing(14)

            rl.addWidget(MonogramAvatar(clean, size=36, parent=row))
            left_col = QVBoxLayout()
            left_col.setSpacing(2)
            left_col.addWidget(QLabel(clean, styleSheet=f"color: {t['text_primary']}; font-size: 13.5px; font-weight: 800; font-family: {SANS_FONT}; background: transparent; border: none;"))
            left_col.addWidget(QLabel(f"Temettü Verimi: %{_format_tr_decimal(yield_val, 2)}  •  Gelir Payı: %{_format_tr_decimal(pay_pct, 1)}", styleSheet=f"color: {t['text_secondary']}; font-size: 11px; background: transparent; border: none;"))
            rl.addLayout(left_col, 1)

            right_col = QVBoxLayout()
            right_col.setSpacing(2)
            lbl_y = QLabel(f"{self.format_currency(ann_div_d)} / yıl")
            lbl_y.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            lbl_y.setStyleSheet(f"color: {t['accent_emerald']}; font-size: 13.5px; font-weight: 800; font-family: {MONO_FONT}; background: transparent; border: none;")
            lbl_mo = QLabel(f"Aylık {self.format_currency(mon_div_d)}")
            lbl_mo.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            lbl_mo.setStyleSheet(f"color: {t['text_muted']}; font-size: 11px; font-family: {MONO_FONT}; background: transparent; border: none;")
            right_col.addWidget(lbl_y)
            right_col.addWidget(lbl_mo)
            rl.addLayout(right_col)

            self.div_vbox.insertWidget(self.div_vbox.count() - 1, row)

    # ── Favorites, Assets, Market & News Population ──

    def populate_favorites(self, fav_details: list):
        self._clear_vbox(self.fav_vbox)
        self._fav_rows = {}
        valid_favs = [f for f in (fav_details or []) if f.get("status") == "success"]
        if not valid_favs:
            lbl = QLabel("Henüz favori hisse eklenmedi.\nYukarıdan hisse seçip '+ Ekle' butonuna basabilirsiniz.")
            lbl.setStyleSheet(f"color: {get_theme()['text_muted']}; font-size: 13px; padding: 40px; background: transparent; border: none;")
            lbl.setAlignment(Qt.AlignCenter)
            self.fav_vbox.insertWidget(0, lbl)
            return

        port_norm = {normalize_ticker(k) for k in load_app_data().get("portfolio", {}).keys()}
        last_idx = len(valid_favs) - 1
        for idx, item in enumerate(valid_favs):
            ticker = str(item.get("ticker", "?"))
            clean = ticker.replace(".IS", "")
            price_d = to_decimal(item.get("price", 0), "0")
            prev_d = to_decimal(item.get("previous_close", price_d), "0")
            change = float(((price_d - prev_d) / prev_d) * Decimal("100")) if prev_d > Decimal("0") else 0.0
            yld = float(to_decimal(item.get("yield", 0), "0"))
            in_port = normalize_ticker(ticker) in port_norm
            chg_txt = f"+%{_format_tr_decimal(abs(change), 2)}" if change >= 0 else f"-%{_format_tr_decimal(abs(change), 2)}"

            row = FavoriteLedgerRow(
                ticker=ticker,
                clean_ticker=clean,
                price_text=self.format_currency(price_d, maskable=False),
                change_text=chg_txt,
                change_positive=(change >= 0),
                in_portfolio=in_port,
                yield_pct=yld,
                show_divider=(idx < last_idx),
                parent=self.fav_inner,
                compact=(self._row_density == "compact"),
            )
            row.chart_requested.connect(lambda t: ChartDialog(self.engine, t, self))
            row.ai_requested.connect(self.run_ai_analysis)
            row.remove_requested.connect(self.toggle_favorite)
            row.context_menu_requested.connect(self.show_context_menu)
            nt = normalize_ticker(ticker)
            self._fav_rows[nt] = row
            self._previous_prices[f"fav:{nt}"] = float(price_d)
            self.fav_vbox.insertWidget(self.fav_vbox.count() - 1, row)

    def populate_assets(self, user_assets: dict, forex: dict, metals: dict):
        self._clear_vbox(self.asset_vbox)
        self._asset_rows = {}
        active_items = [(n, q) for n, q in (user_assets or {}).items() if to_decimal(q, "0") > Decimal("0")]
        if not active_items:
            lbl = QLabel("Henüz döviz veya değerli maden varlığı eklenmedi.\n'+ Varlık Ekle' veya 'Görselden Aktar' kullanabilirsiniz.")
            lbl.setStyleSheet(f"color: {get_theme()['text_muted']}; font-size: 13px; padding: 40px; background: transparent; border: none;")
            lbl.setAlignment(Qt.AlignCenter)
            self.asset_vbox.insertWidget(0, lbl)
            return

        last_idx = len(active_items) - 1
        for idx, (name, qty) in enumerate(active_items):
            unit_price_d = to_decimal(forex.get(name, metals.get(name, 0)), "0")
            qty_d = to_decimal(qty, "0")
            total_d = qty_d * unit_price_d
            qty_txt = "•••" if self.privacy_mode else _format_tr_decimal(float(qty_d), 2)
            sub_txt = f"Miktar: {qty_txt}  •  Birim: {self.format_currency(unit_price_d, maskable=False)}"

            row = AssetLedgerRow(
                name=name,
                subtitle_text=sub_txt,
                total_text=self.format_currency(total_d),
                mapped_symbol=MARKET_TICKER_MAP.get(name),
                show_divider=(idx < last_idx),
                parent=self.asset_inner,
                compact=(self._row_density == "compact"),
            )
            row.chart_requested.connect(self._open_market_chart)
            row.delete_requested.connect(self.delete_asset_item)
            self._asset_rows[name] = row
            self.asset_vbox.insertWidget(self.asset_vbox.count() - 1, row)

    def _clear_grid(self, grid: QGridLayout):
        while grid.count():
            it = grid.takeAt(0)
            w = it.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

    def _make_price_tile(self, name: str, value, decimals: int, is_metal: bool) -> QFrame:
        t = get_theme()
        tile = QFrame()
        tile.setStyleSheet(
            f"QFrame {{ background: {t['bg_surface']}; border: 1px solid {t['border_hairline']}; border-radius: 12px; }} "
            f"QFrame:hover {{ background: {t['bg_elevated']}; border-color: {t['accent_cyan']}; }}"
        )
        lay = QHBoxLayout(tile)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(12)

        abbr, pair = AssetLedgerRow._ASSET_BADGES.get(
            name, ("Au" if is_metal else name[:2].upper(), ("#FBBF24", "#2B2314") if is_metal else ("#38BDF8", "#132536"))
        )
        lay.addWidget(MonogramAvatar(abbr, size=34, accent_pair=pair, parent=tile))

        v = QVBoxLayout()
        v.setSpacing(2)
        v.addWidget(QLabel(name, styleSheet=f"color: {t['text_secondary']}; font-size: 11.5px; font-weight: 600; background: transparent; border: none;"))
        val_txt = f"{_format_tr_decimal(float(value), decimals)} TL" if value else "—"
        val_lbl = QLabel(val_txt, styleSheet=f"color: {t['text_primary']}; font-size: 15px; font-weight: 800; font-family: {MONO_FONT}; background: transparent; border: none;")
        v.addWidget(val_lbl)
        lay.addLayout(v, 1)
        self._market_tile_labels[name] = (val_lbl, decimals)
        if value:
            self._previous_market_prices[name] = float(value)
        return tile

    def _open_market_chart(self, ticker: str) -> None:
        """Opens ChartDialog and explicitly returns None (safe for Qt void mousePressEvent)."""
        ChartDialog(self.engine, ticker, self)

    def populate_market(self, forex: dict, metals: dict):
        self._clear_grid(self.forex_grid)
        self._clear_grid(self.metals_grid)
        self._market_tile_labels = {}
        cols = 3
        for i, (name, val) in enumerate((forex or {}).items()):
            tile = self._make_price_tile(name, val, 4, is_metal=False)
            mapped = MARKET_TICKER_MAP.get(name)
            if mapped:
                tile.setCursor(Qt.PointingHandCursor)
                tile.setToolTip(f"{name} canlı grafiğini aç ({mapped})")
                tile.mousePressEvent = lambda e, t=mapped: (
                    self._open_market_chart(t) if e.button() == Qt.LeftButton else None
                )
            self.forex_grid.addWidget(tile, i // cols, i % cols)
        for i, (name, val) in enumerate((metals or {}).items()):
            tile = self._make_price_tile(name, val, 2, is_metal=True)
            mapped = MARKET_TICKER_MAP.get(name)
            if mapped:
                spot_lbl = "Ons Altın" if mapped == "GC=F" else "Ons Gümüş" if mapped == "SI=F" else name
                tile.setCursor(Qt.PointingHandCursor)
                tile.setToolTip(f"{spot_lbl} canlı grafiğini aç ({mapped})")
                tile.mousePressEvent = lambda e, t=mapped: (
                    self._open_market_chart(t) if e.button() == Qt.LeftButton else None
                )
            self.metals_grid.addWidget(tile, i // cols, i % cols)

    @staticmethod
    def _open_news_url(url: str) -> None:
        """Opens verified http(s) news links safely and returns None (Qt void mousePressEvent safe)."""
        clean = str(url or "").strip()
        if not clean or any(ch in clean for ch in ("\r", "\n", "\x00")):
            return
        parsed = urlparse(clean)
        if parsed.scheme in ("http", "https") and bool(parsed.netloc):
            webbrowser.open(clean)

    @staticmethod
    def _format_news_age_tr(pub_ts) -> str:
        if not pub_ts:
            return ""
        tr_months = {
            1: "Oca", 2: "Şub", 3: "Mar", 4: "Nis", 5: "May", 6: "Haz",
            7: "Tem", 8: "Ağu", 9: "Eyl", 10: "Eki", 11: "Kas", 12: "Ara",
        }
        try:
            pub_dt = datetime.fromtimestamp(pub_ts)
            age_h = (datetime.now() - pub_dt).total_seconds() / 3600.0
            if 0 <= age_h < 1:
                return f"{max(1, int(age_h * 60))} dk önce"
            if 0 <= age_h < 24:
                return f"{int(age_h)} saat önce"
            return f"{pub_dt.day:02d} {tr_months.get(pub_dt.month, '')} {pub_dt.year}"
        except (OSError, ValueError, TypeError):
            return ""

    @staticmethod
    def _news_ticker_colors(ticker: str) -> tuple:
        palette = [
            ("#38BDF8", "rgba(56, 189, 248, 0.15)"),
            ("#FDBA74", "rgba(253, 186, 116, 0.15)"),
            ("#C4B5FD", "rgba(196, 181, 253, 0.15)"),
            ("#6EE7B7", "rgba(110, 231, 183, 0.15)"),
            ("#93C5FD", "rgba(147, 197, 253, 0.15)"),
            ("#FDA4AF", "rgba(253, 164, 175, 0.15)"),
        ]
        idx = sum(ord(c) for c in (ticker or "X")) % len(palette)
        return palette[idx]

    def _on_news_search_changed(self, text: str):
        self._news_search = (text or "").strip().lower()
        self._render_filtered_news()

    def _set_news_filter(self, key: str):
        self._news_filter = key
        self._sync_news_filter_styles()
        self._render_filtered_news()

    def _sync_news_filter_styles(self):
        t = get_theme()
        light = is_light_mode()
        act_qss = (
            "QPushButton { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, "
            f"stop:0 {'rgba(2, 132, 199, 0.16)' if light else 'rgba(56, 189, 248, 0.22)'}, "
            f"stop:1 {'rgba(124, 58, 237, 0.16)' if light else 'rgba(139, 92, 246, 0.22)'}); "
            f"color: {t['text_primary']}; border: 1px solid rgba(139, 92, 246, 0.45); border-radius: 6px; "
            f"padding: 0 12px; font-size: 11px; font-weight: 800; font-family: {SANS_FONT}; }} "
            f"QPushButton:focus {{ border: 1.5px solid {t['accent_cyan']}; outline: none; }}"
        )
        idle_qss = (
            f"QPushButton {{ background: {t['bg_surface']}; color: {t['text_secondary']}; border: 1px solid {t['border_strong']}; "
            f"border-radius: 6px; padding: 0 12px; font-size: 11px; font-weight: 600; font-family: {SANS_FONT}; }} "
            f"QPushButton:hover {{ color: {t['text_primary']}; border-color: {t['accent_cyan']}; }} "
            f"QPushButton:focus {{ border: 1.5px solid {t['accent_cyan']}; outline: none; }}"
        )
        for k, b in self._news_filter_btns.items():
            b.setStyleSheet(act_qss if k == self._news_filter else idle_qss)

    def _rebuild_news_filter_chips(self):
        while self.news_filter_lay.count() > 1:
            it = self.news_filter_lay.takeAt(0)
            w = it.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._news_filter_btns = {}

        counts = {}
        for item in self._all_news:
            t = str(item.get("ticker", "")).replace(".IS", "").upper()
            if t:
                counts[t] = counts.get(t, 0) + 1
        top_tickers = [t for t, _ in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:7]]

        chips = [("ALL", "Tümü"), ("PORTFOLIO", "Portföyüm")] + [(t, t) for t in top_tickers]
        valid_keys = {k for k, _ in chips}
        if self._news_filter not in valid_keys:
            self._news_filter = "ALL"

        for idx, (key, label) in enumerate(chips):
            btn = QPushButton(label)
            btn.setFixedHeight(28)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFocusPolicy(Qt.TabFocus)
            btn.clicked.connect(lambda _, k=key: self._set_news_filter(k))
            self.news_filter_lay.insertWidget(idx, btn)
            self._news_filter_btns[key] = btn
        self._sync_news_filter_styles()

    def populate_news(self, news: list):
        self._all_news = list(news or [])
        self._rebuild_news_filter_chips()
        self._render_filtered_news()

    def _render_filtered_news(self):
        self._clear_vbox(self.news_vbox)
        if not self._all_news:
            lbl = QLabel("Henüz haber yüklenmedi. Sol menüden 'Güncelle' butonuna basabilirsiniz.")
            lbl.setStyleSheet(f"color: {get_theme()['text_muted']}; font-size: 13px; padding: 40px; background: transparent; border: none;")
            lbl.setAlignment(Qt.AlignCenter)
            self.news_vbox.insertWidget(0, lbl)
            self.lbl_news_count.setVisible(False)
            return

        port_tickers = {
            str(d.get("ticker", "")).replace(".IS", "").upper()
            for d in (self.last_portfolio_data or {}).get("details", [])
        }
        q = self._news_search
        filtered = []
        for item in self._all_news:
            tick = str(item.get("ticker", "?")).replace(".IS", "").upper()
            title = str(item.get("title", ""))
            source = str(item.get("publisher", "Google News") or "Google News")
            if self._news_filter == "PORTFOLIO" and port_tickers and tick not in port_tickers:
                continue
            elif self._news_filter not in ("ALL", "PORTFOLIO") and tick != self._news_filter:
                continue
            if q and (q not in title.lower() and q not in tick.lower() and q not in source.lower()):
                continue
            filtered.append(item)

        self.lbl_news_count.setText(f"{len(filtered)} haber")
        self.lbl_news_count.setVisible(True)

        if not filtered:
            lbl = QLabel("Seçili filtre veya aramayla eşleşen haber bulunamadı.")
            lbl.setStyleSheet(f"color: {get_theme()['text_muted']}; font-size: 13px; padding: 36px; background: transparent; border: none;")
            lbl.setAlignment(Qt.AlignCenter)
            self.news_vbox.insertWidget(0, lbl)
            return

        t = get_theme()
        light = is_light_mode()
        # ── Featured Top News Card ──
        feat = filtered[0]
        f_tick = str(feat.get("ticker", "?")).replace(".IS", "").upper()
        f_title = str(feat.get("title", ""))
        f_source = str(feat.get("publisher", "Google News") or "Google News")
        f_link = str(feat.get("link", "") or "")
        f_age = self._format_news_age_tr(feat.get("pub_timestamp", 0))
        f_fg, f_bg = self._news_ticker_colors(f_tick)
        if light:
            f_fg, f_bg = t["accent_cyan"], "rgba(2, 132, 199, 0.12)"

        feat_card = QFrame()
        feat_card.setObjectName("FeaturedNewsCard")
        feat_card.setCursor(Qt.PointingHandCursor)
        feat_card.setStyleSheet(
            f"QFrame#FeaturedNewsCard {{ "
            f"background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {t['bg_card_top']}, stop:1 {t['bg_card_bot']}); "
            f"border: 1px solid {t['border_hairline']}; "
            f"border-top: 1px solid {t['border_top_glow']}; "
            f"border-left: 3px solid {t['accent_cyan']}; border-radius: 13px; }} "
            f"QFrame#FeaturedNewsCard:hover {{ background: {t['bg_elevated']}; border-color: {t['accent_cyan']}; }}"
        )
        feat_card.mousePressEvent = lambda e, u=f_link: self._open_news_url(u) if e.button() == Qt.LeftButton else None
        fl = QVBoxLayout(feat_card)
        fl.setContentsMargins(18, 14, 18, 15)
        fl.setSpacing(8)

        ft_row = QHBoxLayout()
        ft_row.setSpacing(7)
        b_ft = QLabel(f_tick)
        b_ft.setStyleSheet(
            f"background: {f_bg}; color: {f_fg}; border-radius: 6px; padding: 2px 9px; "
            f"font-family: {MONO_FONT}; font-size: 10.5px; font-weight: 800; border: none;"
        )
        b_tag = QLabel("ÖNE ÇIKAN")
        b_tag.setStyleSheet(
            f"background: rgba(139, 92, 246, 0.16); color: {t['accent_violet']}; border-radius: 6px; padding: 2px 8px; "
            f"font-family: {SANS_FONT}; font-size: 9.5px; font-weight: 800; letter-spacing: 0.6px; border: none;"
        )
        f_meta = QLabel(f"{f_source}  •  {f_age}" if f_age else f_source)
        f_meta.setTextFormat(Qt.PlainText)
        f_meta.setStyleSheet(f"color: {t['text_muted']}; font-size: 11px; font-weight: 600; background: transparent; border: none;")
        ft_row.addWidget(b_ft)
        ft_row.addWidget(b_tag)
        ft_row.addStretch()
        ft_row.addWidget(f_meta)
        fl.addLayout(ft_row)

        f_head = QLabel(f_title)
        f_head.setTextFormat(Qt.PlainText)
        f_head.setWordWrap(True)
        f_head.setStyleSheet(
            f"color: {t['text_primary']}; font-size: 14.5px; font-weight: 800; font-family: {SANS_FONT}; "
            "background: transparent; border: none;"
        )
        fl.addWidget(f_head)

        f_foot = QHBoxLayout()
        f_foot.addStretch()
        lbl_f_go = QLabel("Habere Git  ↗")
        lbl_f_go.setStyleSheet(f"color: {t['accent_cyan']}; font-size: 11px; font-weight: 700; background: transparent; border: none;")
        f_foot.addWidget(lbl_f_go)
        fl.addLayout(f_foot)
        self.news_vbox.insertWidget(self.news_vbox.count() - 1, feat_card)

        # ── 2-Column Editorial Bento Grid ──
        rest = filtered[1:]
        if rest:
            grid_wrap = QWidget()
            grid_wrap.setStyleSheet("background: transparent;")
            grid = QGridLayout(grid_wrap)
            grid.setContentsMargins(0, 0, 0, 0)
            grid.setSpacing(12)
            grid.setColumnStretch(0, 1)
            grid.setColumnStretch(1, 1)

            card_qss = (
                f"QFrame#NewsBentoCard {{ "
                f"background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {t['bg_card_top']}, stop:1 {t['bg_card_bot']}); "
                f"border: 1px solid {t['border_hairline']}; "
                f"border-top: 1px solid {t['border_top_glow']}; "
                "border-radius: 12px; } "
                f"QFrame#NewsBentoCard:hover {{ background: {t['bg_elevated']}; border-color: {t['accent_cyan']}; }}"
            )

            for idx, item in enumerate(rest):
                tick = str(item.get("ticker", "?")).replace(".IS", "").upper()
                title = str(item.get("title", ""))
                source = str(item.get("publisher", "Google News") or "Google News")
                link = str(item.get("link", "") or "")
                age_str = self._format_news_age_tr(item.get("pub_timestamp", 0))
                t_fg, t_bg = self._news_ticker_colors(tick)
                if light:
                    t_fg, t_bg = t["accent_cyan"], "rgba(2, 132, 199, 0.12)"

                card = QFrame(grid_wrap)
                card.setObjectName("NewsBentoCard")
                card.setCursor(Qt.PointingHandCursor)
                card.setMinimumHeight(112)
                card.setStyleSheet(card_qss)
                card.mousePressEvent = lambda e, u=link: self._open_news_url(u) if e.button() == Qt.LeftButton else None

                cl = QVBoxLayout(card)
                cl.setContentsMargins(15, 12, 15, 12)
                cl.setSpacing(8)

                top = QHBoxLayout()
                top.setSpacing(6)
                tb = QLabel(tick)
                tb.setStyleSheet(
                    f"background: {t_bg}; color: {t_fg}; border-radius: 5px; padding: 2px 8px; "
                    f"font-family: {MONO_FONT}; font-size: 10px; font-weight: 800; border: none;"
                )
                ld = QLabel(age_str)
                ld.setStyleSheet(f"color: {t['text_muted']}; font-size: 10.5px; font-weight: 600; background: transparent; border: none;")
                top.addWidget(tb)
                top.addStretch()
                top.addWidget(ld)
                cl.addLayout(top)

                lt = QLabel(title)
                lt.setTextFormat(Qt.PlainText)
                lt.setWordWrap(True)
                lt.setStyleSheet(
                    f"color: {t['text_primary']}; font-size: 12.5px; font-weight: 700; font-family: {SANS_FONT}; "
                    "background: transparent; border: none;"
                )
                cl.addWidget(lt, 1)

                bot = QHBoxLayout()
                ls = QLabel(source)
                ls.setTextFormat(Qt.PlainText)
                ls.setStyleSheet(f"color: {t['text_muted']}; font-size: 10.5px; font-weight: 600; background: transparent; border: none;")
                lo = QLabel("Oku ↗")
                lo.setStyleSheet(f"color: {t['accent_cyan']}; font-size: 10.5px; font-weight: 700; background: transparent; border: none;")
                bot.addWidget(ls)
                bot.addStretch()
                bot.addWidget(lo)
                cl.addLayout(bot)

                grid.addWidget(card, idx // 2, idx % 2)

            self.news_vbox.insertWidget(self.news_vbox.count() - 1, grid_wrap)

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

    def _set_row_analyzing_state(self, norm_ticker: str = ""):
        """Updates inline '✦ Analiz ediliyor...' badge across all StockLedgerRow instances."""
        self._analyzing_ticker = normalize_ticker(norm_ticker) if norm_ticker else ""
        for i in range(self.port_vbox.count()):
            item = self.port_vbox.itemAt(i)
            w = item.widget() if item else None
            if isinstance(w, StockLedgerRow) and not sip.isdeleted(w):
                w.set_analyzing(bool(self._analyzing_ticker and normalize_ticker(w.ticker) == self._analyzing_ticker))

    def run_ai_analysis(self, ticker: str):
        if self.worker_manager.has_running(AIAnalysisWorker):
            if hasattr(self, "ai_toast") and self.ai_toast.isVisible():
                self.ai_toast.raise_()
                return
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

        self._ai_request_seq += 1
        req_id = self._ai_request_seq
        norm_t = normalize_ticker(ticker)
        clean = norm_t.replace(".IS", "")

        self.lbl_last_sync.setText(f"AI: {clean} analiz ediliyor...")
        self._set_row_analyzing_state(norm_t)
        self.ai_toast.start_analysis(clean)

        w = AIAnalysisWorker(self.engine, norm_t, api_key, request_id=req_id, parent=self)
        self._active_ai_worker = w
        w.stage_changed.connect(lambda step, msg, rid=req_id: self._on_ai_stage_changed(rid, step, msg))
        w.report_ready.connect(self._on_ai_analysis_ready)
        self.worker_manager.start(w)

    def _on_ai_stage_changed(self, request_id: int, step: int, message: str):
        if request_id != self._ai_request_seq:
            return
        self.ai_toast.update_stage(step, message)

    def _cancel_ai_analysis(self):
        self._ai_request_seq += 1
        if self._active_ai_worker is not None and not sip.isdeleted(self._active_ai_worker):
            try:
                self._active_ai_worker.requestInterruption()
            except RuntimeError:
                pass
        self._active_ai_worker = None
        self._set_row_analyzing_state("")
        self.ai_toast.cancel_and_hide()
        self.lbl_last_sync.setText("AI analizi iptal edildi")

    def _on_ai_analysis_ready(self, request_id: int, ticker: str, report: str, metrics: dict = None):
        if request_id != self._ai_request_seq:
            return
        self._active_ai_worker = None
        clean = ticker.replace(".IS", "")
        self._set_row_analyzing_state("")
        self.ai_toast.finish_success(clean)
        self.lbl_last_sync.setText(f"{clean} AI analizi hazır")
        dlg = AIReportDialog(ticker, report, parent=self, metrics=metrics)
        dlg.open_chart_requested.connect(lambda t: ChartDialog(self.engine, t, self))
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
            if hasattr(self, "settings_page"):
                self.settings_page.refresh_from_disk()
            PlutusMessageDialog.show_message(self, "Başarılı", "Plutus AI API anahtarınız güvenle kaydedildi.", level="success")

    def export_portfolio(self, mode: str):
        if not self.last_portfolio_data:
            PlutusMessageDialog.show_message(self, "Uyarı", "Veriler henüz yüklenmedi. Lütfen güncellemenin bitmesini bekleyin.", level="warning")
            return
        if self.worker_manager.has_running(ExportReportWorker):
            return
        label = "PDF" if mode == "pdf" else "Excel"
        self.lbl_last_sync.setText(f"{label} raporu hazırlanıyor...")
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
            self.lbl_last_sync.setText(f"{label} raporu hazır")
            PlutusMessageDialog.show_message(self, "Rapor Hazır", f"{label} raporu başarıyla oluşturuldu:\n{msg}", level="success")
            if get_user_settings().get("auto_open_exports", True):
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
            self.lbl_last_sync.setText(f"{label} rapor hatası")
            PlutusMessageDialog.show_message(self, "Rapor Hatası", f"Hata oluştu:\n{msg}", level="error")

    def show_context_menu(self, pos, ticker: str, widget: QWidget):
        if not ticker or not widget:
            return
        data = load_app_data()
        norm_t = normalize_ticker(ticker)
        favs_norm = {normalize_ticker(f) for f in data.get("favorites", [])}
        is_fav = norm_t in favs_norm

        menu = PlutusMenu(self)
        chart_act = menu.addAction("Teknik Analiz Grafiği")
        ai_act = menu.addAction("Plutus AI İncelemesi")
        edit_act = None
        if norm_t in {normalize_ticker(k) for k in data.get("portfolio", {}).keys()}:
            edit_act = menu.addAction("Lot / Maliyet Düzenle")
        menu.addSeparator()
        fav_act = menu.addAction("Favorilerden Çıkar" if is_fav else "Favorilere Ekle")

        res = menu.exec_(widget.mapToGlobal(pos))
        if res == ai_act:
            self.run_ai_analysis(norm_t)
        elif res == chart_act:
            ChartDialog(self.engine, norm_t, self)
        elif edit_act is not None and res == edit_act:
            self.edit_stock_by_ticker(norm_t)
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
            self.lbl_last_sync.setText(f"Aktarıldı: {total_s} hisse, {total_a} varlık")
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
