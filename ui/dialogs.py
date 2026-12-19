# -*- coding: utf-8 -*-
"""
Layer 3 Feature Dialogs: AddStockDialog, EditStockDialog, AddAssetDialog, AIReportDialog,
DividendCalendarDialog, and CommandPaletteDialog.
Zero yfinance/requests/sqlite3 imports; all blocking work delegated via ui.workers + WorkerManager.
"""
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
import html
import re

from PyQt5 import sip
from PyQt5.QtCore import QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QPainter
from PyQt5.QtWidgets import (
    QApplication,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.portfolio_math import to_decimal
from ui.config import ASSET_TYPES, BIST100_TICKERS, load_app_data
from ui.portfolio_widgets import MiniProgressBar, MonogramAvatar, VectorIconBadge, draw_vector_icon
from ui.theme import (
    ACCENT_CYAN,
    ACCENT_EMERALD,
    ACCENT_GOLD,
    MONO_FONT,
    SANS_FONT,
    apply_combo_view,
    build_ghost_btn_qss,
    build_input_qss,
    build_primary_btn_qss,
    build_scrollbar_qss,
    get_theme,
    is_light_mode,
)
from ui.widgets import FramelessDialogBase
from ui.workers import DividendFetcherThread, QuickPriceWorker


class AddStockDialog(FramelessDialogBase):
    """Frameless dialog for adding a BIST stock with validation and async quick-price preview."""

    def __init__(self, engine, parent=None):
        super().__init__(parent=parent, width=410, height=470, fixed=True)
        self.engine = engine
        t = get_theme()
        lbl_qss = f"color: {t['text_secondary']}; font-weight: 700; font-size: 12px; border: none; background: transparent;"
        inp_qss = build_input_qss()
        self.body_layout.addLayout(self._build_header("PORTFÖYE HİSSE EKLE", accent=t["accent_cyan"]))

        self.body_layout.addWidget(QLabel("Hisse Kodu:", styleSheet=lbl_qss))
        self.combo_ticker = QComboBox()
        self.combo_ticker.addItems(["Seçiniz..."] + BIST100_TICKERS)
        apply_combo_view(self.combo_ticker)
        self.combo_ticker.currentTextChanged.connect(self.update_current_price)
        self.body_layout.addWidget(self.combo_ticker)

        self.lbl_current_price = QLabel("Fiyat: Hisse seçiniz...")
        self.lbl_current_price.setStyleSheet(
            f"color: {t['accent_emerald']}; font-weight: 700; font-size: 12px; font-family: {MONO_FONT}; border: none; background: transparent;"
        )
        self.body_layout.addWidget(self.lbl_current_price)

        self.body_layout.addWidget(QLabel("Lot Miktarı:", styleSheet=lbl_qss))
        self.spin_lot = QSpinBox()
        self.spin_lot.setRange(1, 10_000_000)
        self.spin_lot.setValue(1)
        self.spin_lot.setStyleSheet(inp_qss)
        self.body_layout.addWidget(self.spin_lot)

        self.body_layout.addWidget(QLabel("Ortalama Maliyet (TL):", styleSheet=lbl_qss))
        self.spin_cost = QDoubleSpinBox()
        self.spin_cost.setRange(0.01, 1_000_000.0)
        self.spin_cost.setValue(10.0)
        self.spin_cost.setDecimals(2)
        self.spin_cost.setStyleSheet(inp_qss)
        self.body_layout.addWidget(self.spin_cost)

        self.lbl_err = QLabel("")
        self.lbl_err.setStyleSheet(f"color: {t['accent_crimson']}; font-size: 11px; font-weight: 600; border: none; background: transparent;")
        self.lbl_err.setVisible(False)
        self.body_layout.addWidget(self.lbl_err)

        self.body_layout.addStretch()

        self.btn_save = QPushButton("HİSSEYİ KAYDET")
        self.btn_save.setCursor(Qt.PointingHandCursor)
        self.btn_save.setFixedHeight(42)
        self.btn_save.setStyleSheet(build_primary_btn_qss())
        self.btn_save.clicked.connect(self._validate_and_accept)
        self.body_layout.addWidget(self.btn_save)
        self.center_on_parent()

    def update_current_price(self, ticker: str):
        self.lbl_err.setVisible(False)
        if not ticker or "seçiniz" in ticker.lower():
            self.lbl_current_price.setText("Fiyat: Hisse seçiniz...")
            return
        self.lbl_current_price.setText("Fiyat: Yükleniyor...")
        w = QuickPriceWorker(self.engine, ticker, self)
        w.price_ready.connect(self._on_price_loaded)
        self.worker_manager.start(w)

    def _on_price_loaded(self, ticker: str, price: float):
        if ticker != self.combo_ticker.currentText():
            return
        if price > 0:
            self.lbl_current_price.setText(f"Güncel Fiyat: {price:,.2f} TL")
            self.spin_cost.setValue(price)
        else:
            self.lbl_current_price.setText("Fiyat: Veri alınamadı")

    def _validate_and_accept(self):
        ticker = self.combo_ticker.currentText().strip()
        if not ticker or "seçiniz" in ticker.lower():
            self.lbl_err.setText("Lütfen geçerli bir BIST hisse kodu seçin.")
            self.lbl_err.setVisible(True)
            return
        self.accept()


class EditStockDialog(FramelessDialogBase):
    """Frameless stock addition / weighted average cost calculator using exact Decimal math."""

    def __init__(self, engine, ticker: str, current_lot: int, current_cost: float, parent=None):
        super().__init__(parent=parent, width=390, height=430, fixed=True)
        self.engine = engine
        self.ticker = ticker
        self.current_lot = int(current_lot)
        self.current_cost = float(current_cost)
        self.final_lot = self.current_lot
        self.final_avg = self.current_cost
        t = get_theme()
        lbl_qss = f"color: {t['text_secondary']}; font-weight: 700; font-size: 12px; border: none; background: transparent;"
        inp_qss = build_input_qss()

        clean = ticker.replace(".IS", "")
        self.body_layout.addLayout(self._build_header(f"{clean} DÜZENLE", accent=t["accent_cyan"]))

        lbl_current = QLabel(f"<b>Mevcut:</b> {self.current_lot:,} Lot @ {self.current_cost:,.2f} TL")
        lbl_current.setStyleSheet(
            f"color: {t['text_primary']}; font-size: 13px; font-family: {MONO_FONT}; border: none; background: transparent;"
        )
        self.body_layout.addWidget(lbl_current)

        self.body_layout.addWidget(QLabel("Yeni Alınan Lot:", styleSheet=lbl_qss))
        self.spin_new_lot = QSpinBox()
        self.spin_new_lot.setRange(0, 10_000_000)
        self.spin_new_lot.setStyleSheet(inp_qss)
        self.body_layout.addWidget(self.spin_new_lot)

        self.body_layout.addWidget(QLabel("Alış Fiyatı (TL):", styleSheet=lbl_qss))
        self.spin_new_price = QDoubleSpinBox()
        self.spin_new_price.setRange(0.01, 1_000_000.0)
        self.spin_new_price.setDecimals(2)
        self.spin_new_price.setValue(max(0.01, self.current_cost))
        self.spin_new_price.setStyleSheet(inp_qss)
        self.body_layout.addWidget(self.spin_new_price)

        self.lbl_result = QLabel(f"Yeni Ortalama: {self.current_cost:,.2f} TL")
        self.lbl_result.setStyleSheet(
            f"color: {t['accent_cyan']}; font-weight: 800; font-size: 14px; font-family: {MONO_FONT}; margin-top: 6px; border: none; background: transparent;"
        )
        self.body_layout.addWidget(self.lbl_result)

        self.spin_new_lot.valueChanged.connect(self.calculate)
        self.spin_new_price.valueChanged.connect(self.calculate)

        self.body_layout.addStretch()
        self.btn_save = QPushButton("HESAPLA VE KAYDET")
        self.btn_save.setCursor(Qt.PointingHandCursor)
        self.btn_save.setFixedHeight(42)
        self.btn_save.setStyleSheet(build_primary_btn_qss())
        self.btn_save.clicked.connect(self.accept)
        self.body_layout.addWidget(self.btn_save)
        self.center_on_parent()

        w = QuickPriceWorker(self.engine, ticker, self)
        w.price_ready.connect(self._on_quick_price)
        self.worker_manager.start(w)

    def _on_quick_price(self, _ticker: str, p: float):
        if p > 0:
            self.spin_new_price.setValue(p)

    def calculate(self):
        new_lot = self.spin_new_lot.value()
        new_price = self.spin_new_price.value()
        total_lot = self.current_lot + new_lot
        if total_lot > 0:
            cur_l = Decimal(str(self.current_lot))
            cur_c = Decimal(str(self.current_cost))
            add_l = Decimal(str(new_lot))
            add_p = Decimal(str(new_price))
            tot_l = Decimal(str(total_lot))
            new_avg_d = (((cur_l * cur_c) + (add_l * add_p)) / tot_l).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            self.final_lot = total_lot
            self.final_avg = float(new_avg_d)
            self.lbl_result.setText(f"Yeni Toplam: {total_lot:,} Lot  •  Ort: {self.final_avg:,.2f} TL")


class AddAssetDialog(FramelessDialogBase):
    """Frameless FX & Precious Metal addition dialog with positive quantity validation."""

    def __init__(self, parent=None):
        super().__init__(parent=parent, width=390, height=340, fixed=True)
        t = get_theme()
        lbl_qss = f"color: {t['text_secondary']}; font-weight: 700; font-size: 12px; border: none; background: transparent;"
        self.body_layout.addLayout(self._build_header("VARLIK EKLE", accent=t["accent_cyan"]))

        self.body_layout.addWidget(QLabel("Varlık Türü:", styleSheet=lbl_qss))
        self.combo = QComboBox()
        self.combo.addItems(ASSET_TYPES)
        apply_combo_view(self.combo)
        self.body_layout.addWidget(self.combo)

        self.body_layout.addWidget(QLabel("Miktar (Adet / Gram):", styleSheet=lbl_qss))
        self.spin = QDoubleSpinBox()
        self.spin.setRange(0.01, 10_000_000.0)
        self.spin.setValue(1.0)
        self.spin.setDecimals(2)
        self.spin.setStyleSheet(build_input_qss())
        self.body_layout.addWidget(self.spin)

        self.lbl_err = QLabel("")
        self.lbl_err.setStyleSheet(f"color: {t['accent_crimson']}; font-size: 11px; font-weight: 600; border: none; background: transparent;")
        self.lbl_err.setVisible(False)
        self.body_layout.addWidget(self.lbl_err)

        self.body_layout.addStretch()
        self.btn = QPushButton("VARLIĞI KAYDET")
        self.btn.setCursor(Qt.PointingHandCursor)
        self.btn.setFixedHeight(42)
        self.btn.setStyleSheet(build_primary_btn_qss())
        self.btn.clicked.connect(self._validate_and_accept)
        self.body_layout.addWidget(self.btn)
        self.center_on_parent()

    def _validate_and_accept(self):
        if self.spin.value() <= 0:
            self.lbl_err.setText("⚠ Miktar 0'dan büyük olmalıdır.")
            self.lbl_err.setVisible(True)
            return
        self.accept()


class _SectionIconWidget(QWidget):
    """Crisp 18x18 QPainter vector icon badge for Bento AI report cards (zero emojis)."""

    def __init__(self, icon_name: str, color_hex: str, size: int = 18, parent=None):
        super().__init__(parent)
        self._icon_name = icon_name
        self._color = QColor(color_hex)
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)

    def paintEvent(self, _event):
        p = QPainter(self)
        draw_vector_icon(p, self._icon_name, QRectF(0, 0, self.width(), self.height()), self._color, pen_width=1.65)


class AIReportDialog(FramelessDialogBase):
    """
    Modern Bento Analyst Report dialog with live metric strip, semantic executive verdict banner
    (AL / TUT / SAT), 2x2 structured obsidian cards, clipboard copy, and one-click ChartDialog launch.
    """

    open_chart_requested = pyqtSignal(str)

    _SECTION_PREFIX_RE = re.compile(
        r"^(?:[\W_\u2600-\u27BF\U0001F300-\U0001FAFF\s]*)"
        r"(TEKN[İI]K(?:\s+ANAL[İI]Z)?|HABERLER?|G[ÖO]R[ÜU]N[ÜU]M|KARAR|R[İI]SK(?:LER)?)"
        r"\s*[:\-—]\s*(.*)$",
        re.IGNORECASE,
    )

    _GHOST_BTN_QSS = (
        "QPushButton { background: #161C28; color: #E2E8F0; border: 1px solid rgba(255, 255, 255, 0.10); "
        f"border-radius: 8px; padding: 0 14px; font-size: 12px; font-weight: 700; font-family: {SANS_FONT}; }} "
        "QPushButton:hover { background: #1D2636; border-color: rgba(56, 189, 248, 0.45); color: #FFFFFF; }"
    )

    def __init__(self, ticker: str, report_text: str, parent=None, metrics: dict = None):
        super().__init__(parent=parent, width=764, height=604, fixed=False)
        self.setMinimumSize(680, 520)
        self.ticker = str(ticker or "")
        self.clean_ticker = self.ticker.replace(".IS", "").upper()
        self.raw_report = str(report_text or "Analiz içeriği oluşturulamadı.").strip()
        self.metrics = dict(metrics or {})
        t = get_theme()
        light = is_light_mode()
        ghost_qss = build_ghost_btn_qss()

        self.shell.setStyleSheet(
            f"""
            QFrame#DialogShell {{
                background-color: {t['bg_surface']};
                border: 1px solid {t['border_strong']};
                border-top: 1px solid {t['border_top_glow']};
                border-radius: 14px;
            }}
            """
        )
        self.body_layout.setContentsMargins(24, 20, 24, 18)
        self.body_layout.setSpacing(14)

        parsed = self.parse_report_sections(self.raw_report)

        # ── 1. Header with Circular Monogram + Timestamp Pill ──
        hdr = QHBoxLayout()
        hdr.setSpacing(12)
        hdr.addWidget(MonogramAvatar(self.clean_ticker, size=40, parent=self))

        title_col = QVBoxLayout()
        title_col.setContentsMargins(0, 0, 0, 0)
        title_col.setSpacing(4)
        lbl_t = QLabel(f"{self.clean_ticker} — Plutus AI Analiz Raporu")
        lbl_t.setStyleSheet(
            f"color: {t['text_primary']}; font-size: 17px; font-weight: 800; font-family: {SANS_FONT}; "
            "background: transparent; border: none;"
        )
        now_ts = datetime.now().strftime("%H:%M")
        meta_row = QHBoxLayout()
        meta_row.setContentsMargins(0, 0, 0, 0)
        lbl_pill = QLabel(f"Canlı Veri  •  {now_ts}")
        lbl_pill.setStyleSheet(
            f"color: {t['text_secondary']}; background: {t['bg_elevated']}; border: 1px solid {t['border_hairline']}; "
            f"border-radius: 5px; padding: 2px 8px; font-size: 10.5px; font-weight: 600; font-family: {MONO_FONT};"
        )
        meta_row.addWidget(lbl_pill)
        meta_row.addStretch()
        title_col.addWidget(lbl_t)
        title_col.addLayout(meta_row)
        hdr.addLayout(title_col, 1)

        btn_x = QPushButton("✕")
        btn_x.setFixedSize(30, 30)
        btn_x.setCursor(Qt.PointingHandCursor)
        btn_x.setFocusPolicy(Qt.TabFocus)
        btn_x.setStyleSheet(
            f"QPushButton {{ background: transparent; color: {t['text_muted']}; border: none; border-radius: 7px; font-size: 15px; font-weight: bold; }} "
            f"QPushButton:hover {{ background: {t['accent_crimson']}; color: #FFFFFF; }} "
            f"QPushButton:focus {{ border: 1.5px solid {t['accent_cyan']}; outline: none; }}"
        )
        btn_x.clicked.connect(self.reject)
        hdr.addWidget(btn_x, 0, Qt.AlignTop)
        self.body_layout.addLayout(hdr)

        # ── 2. Live Metric Strip (4 compact KPI cards) ──
        if self.metrics and self.metrics.get("status") == "success":
            self.body_layout.addLayout(self._build_metric_strip(self.metrics))

        # ── 3. Main Scrollable Bento Content ──
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet(f"QScrollArea {{ border: none; background: transparent; }} {build_scrollbar_qss()}")
        content = QWidget()
        content.setStyleSheet("background: transparent;")
        c_lay = QVBoxLayout(content)
        c_lay.setContentsMargins(0, 0, 2, 0)
        c_lay.setSpacing(12)

        if parsed["structured"]:
            if parsed["verdict"] or parsed["verdict_reason"]:
                c_lay.addWidget(self._build_verdict_banner(parsed["verdict"], parsed["verdict_reason"]))

            grid = QGridLayout()
            grid.setContentsMargins(0, 0, 0, 0)
            grid.setHorizontalSpacing(12)
            grid.setVerticalSpacing(12)

            bento_specs = (
                (0, 0, "market", "TEKNİK ANALİZ", parsed["technical"], t["accent_cyan"], "rgba(56, 189, 248, 0.24)", "#F0F9FF" if light else "#111724"),
                (0, 1, "news", "HABER ETKİSİ", parsed["news"], t["accent_violet"], "rgba(167, 139, 250, 0.24)", "#F5F3FF" if light else "#141427"),
                (1, 0, "compass", "1–4 HAFTA GÖRÜNÜM", parsed["outlook"], t["accent_emerald"], "rgba(16, 185, 129, 0.26)", "#ECFDF5" if light else "#0F1D1B"),
                (1, 1, "warning", "RİSK FAKTÖRLERİ", parsed["risk"], t["accent_gold"], "rgba(251, 191, 36, 0.28)", "#FFFBEB" if light else "#1E1912"),
            )
            for r, c, ico, title, body, accent, bdr, bg in bento_specs:
                card = self._build_bento_card(ico, title, body or "Belirtilmedi.", accent, bdr, bg)
                grid.addWidget(card, r, c)
            grid.setColumnStretch(0, 1)
            grid.setColumnStretch(1, 1)
            c_lay.addLayout(grid)
        else:
            # Clean fallback for error or unstructured responses
            fb = QFrame()
            fb.setStyleSheet(
                f"QFrame {{ background: {t['bg_input']}; border: 1px solid {t['border_hairline']}; border-radius: 12px; }}"
            )
            fl = QVBoxLayout(fb)
            fl.setContentsMargins(18, 16, 18, 16)
            lbl_fb = QLabel(self.raw_report)
            lbl_fb.setWordWrap(True)
            lbl_fb.setTextInteractionFlags(Qt.TextSelectableByMouse)
            lbl_fb.setStyleSheet(
                f"color: {t['text_primary']}; font-size: 13px; font-family: {SANS_FONT}; background: transparent; border: none;"
            )
            fl.addWidget(lbl_fb)
            c_lay.addWidget(fb)

        c_lay.addStretch(1)
        scroll.setWidget(content)
        self.body_layout.addWidget(scroll, 1)

        # ── 4. Action Footer ──
        sep = QFrame()
        sep.setFixedHeight(1)
        sep.setStyleSheet(f"background: {t['border_divider']}; border: none;")
        self.body_layout.addWidget(sep)

        ftr = QHBoxLayout()
        ftr.setSpacing(8)
        lbl_disc = QLabel("Yatırım tavsiyesi değildir")
        lbl_disc.setStyleSheet(
            f"color: {t['text_muted']}; font-size: 11px; font-weight: 500; font-family: {SANS_FONT}; "
            "background: transparent; border: none;"
        )
        ftr.addWidget(lbl_disc)
        ftr.addStretch()

        self.btn_copy = QPushButton("Kopyala")
        self.btn_copy.setFixedHeight(36)
        self.btn_copy.setMinimumWidth(108)
        self.btn_copy.setCursor(Qt.PointingHandCursor)
        self.btn_copy.setFocusPolicy(Qt.TabFocus)
        self.btn_copy.setStyleSheet(ghost_qss)
        self.btn_copy.clicked.connect(self._copy_report)
        ftr.addWidget(self.btn_copy)

        btn_chart = QPushButton("Grafiği Aç")
        btn_chart.setFixedHeight(36)
        btn_chart.setCursor(Qt.PointingHandCursor)
        btn_chart.setFocusPolicy(Qt.TabFocus)
        btn_chart.setStyleSheet(ghost_qss)
        btn_chart.clicked.connect(self._trigger_chart)
        ftr.addWidget(btn_chart)

        btn_close = QPushButton("Kapat")
        btn_close.setFixedHeight(36)
        btn_close.setMinimumWidth(96)
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setFocusPolicy(Qt.TabFocus)
        btn_close.setStyleSheet(build_primary_btn_qss())
        btn_close.clicked.connect(self.accept)
        ftr.addWidget(btn_close)

        self.body_layout.addLayout(ftr)
        self.center_on_parent()

    @staticmethod
    def _fmt_tr(val, decimals: int = 2) -> str:
        raw = f"{float(val):,.{decimals}f}"
        return raw.replace(",", "_").replace(".", ",").replace("_", ".")

    def _build_metric_strip(self, m: dict) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(10)

        price = m.get("price")
        ma20 = m.get("ma20")
        rsi = m.get("rsi")
        yld = m.get("yield")

        price_txt = f"{self._fmt_tr(price, 2)} TL" if isinstance(price, (int, float)) and price > 0 else "—"
        ma20_txt = f"{self._fmt_tr(ma20, 2)} TL" if isinstance(ma20, (int, float)) and ma20 > 0 else "—"
        rsi_txt = f"{self._fmt_tr(rsi, 1)}" if isinstance(rsi, (int, float)) else "—"
        yld_txt = f"%{self._fmt_tr(yld, 2)}" if isinstance(yld, (int, float)) else "—"

        t = get_theme()
        rsi_clr = t["text_primary"]
        if isinstance(rsi, (int, float)):
            if rsi <= 30.0:
                rsi_clr = t["accent_emerald"]
            elif rsi >= 70.0:
                rsi_clr = t["accent_crimson"]
        yld_clr = t["accent_emerald"] if isinstance(yld, (int, float)) and yld > 0 else t["text_primary"]

        cards = (
            ("GÜNCEL FİYAT", price_txt, t["text_primary"]),
            ("MA20", ma20_txt, t["text_secondary"]),
            ("RSI (14)", rsi_txt, rsi_clr),
            ("TEMETTÜ", yld_txt, yld_clr),
        )
        for label, val_txt, val_clr in cards:
            box = QFrame()
            box.setStyleSheet(
                f"QFrame {{ background: {t['bg_elevated']}; border: 1px solid {t['border_hairline']}; border-radius: 10px; }}"
            )
            bl = QVBoxLayout(box)
            bl.setContentsMargins(14, 10, 14, 10)
            bl.setSpacing(3)
            l_cap = QLabel(label)
            l_cap.setAlignment(Qt.AlignCenter)
            l_cap.setStyleSheet(
                f"color: {t['text_muted']}; font-size: 9.5px; font-weight: 700; letter-spacing: 1px; "
                f"font-family: {SANS_FONT}; background: transparent; border: none;"
            )
            l_val = QLabel(val_txt)
            l_val.setAlignment(Qt.AlignCenter)
            l_val.setStyleSheet(
                f"color: {val_clr}; font-size: 14.5px; font-weight: 800; font-family: {MONO_FONT}; "
                "background: transparent; border: none;"
            )
            bl.addWidget(l_cap)
            bl.addWidget(l_val)
            row.addWidget(box, 1)
        return row

    def _build_verdict_banner(self, verdict: str, reason: str) -> QFrame:
        styles = {
            "AL": ("#10B981", "#0B0E14", "rgba(16, 185, 129, 0.11)", "rgba(16, 185, 129, 0.42)"),
            "SAT": ("#EF4444", "#FFFFFF", "rgba(239, 68, 68, 0.11)", "rgba(239, 68, 68, 0.42)"),
            "TUT": ("#FBBF24", "#0B0E14", "rgba(251, 191, 36, 0.10)", "rgba(251, 191, 36, 0.42)"),
        }
        pill_bg, pill_fg, card_bg, card_bdr = styles.get(
            verdict, ("#38BDF8", "#0B0E14", "rgba(56, 189, 248, 0.10)", "rgba(56, 189, 248, 0.36)")
        )

        banner = QFrame()
        banner.setStyleSheet(
            f"QFrame {{ background: {card_bg}; border: 1px solid {card_bdr}; border-radius: 12px; }}"
        )
        hl = QHBoxLayout(banner)
        hl.setContentsMargins(16, 14, 18, 14)
        hl.setSpacing(14)

        pill_txt = f"KARAR: {verdict}" if verdict else "KARAR"
        pill = QLabel(pill_txt)
        pill.setFixedHeight(32)
        pill.setAlignment(Qt.AlignCenter)
        pill.setStyleSheet(
            f"background: {pill_bg}; color: {pill_fg}; border-radius: 16px; padding: 0 16px; "
            f"font-size: 12px; font-weight: 900; letter-spacing: 0.6px; font-family: {SANS_FONT}; border: none;"
        )
        hl.addWidget(pill, 0, Qt.AlignVCenter)

        t = get_theme()
        lbl_reason = QLabel(reason or "—")
        lbl_reason.setWordWrap(True)
        lbl_reason.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lbl_reason.setStyleSheet(
            f"color: {t['text_primary']}; font-size: 12.5px; font-weight: 500; font-family: {SANS_FONT}; "
            "background: transparent; border: none;"
        )
        hl.addWidget(lbl_reason, 1)
        return banner

    def _build_bento_card(
        self, icon_name: str, title: str, body: str, accent: str, border_rgba: str, bg_hex: str
    ) -> QFrame:
        card = QFrame()
        card.setStyleSheet(
            f"QFrame {{ background: {bg_hex}; border: 1px solid {border_rgba}; border-radius: 12px; }}"
        )
        vl = QVBoxLayout(card)
        vl.setContentsMargins(18, 15, 18, 16)
        vl.setSpacing(9)

        hdr = QHBoxLayout()
        hdr.setContentsMargins(0, 0, 0, 0)
        hdr.setSpacing(8)
        hdr.addWidget(_SectionIconWidget(icon_name, accent, size=17, parent=card))
        lbl_h = QLabel(title)
        lbl_h.setStyleSheet(
            f"color: {accent}; font-size: 10.5px; font-weight: 800; letter-spacing: 1.1px; "
            f"font-family: {SANS_FONT}; background: transparent; border: none;"
        )
        hdr.addWidget(lbl_h)
        hdr.addStretch()
        vl.addLayout(hdr)

        t = get_theme()
        lbl_b = QLabel(body)
        lbl_b.setWordWrap(True)
        lbl_b.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lbl_b.setStyleSheet(
            f"color: {t['text_primary']}; font-size: 12.5px; font-weight: 400; font-family: {SANS_FONT}; "
            "background: transparent; border: none;"
        )
        vl.addWidget(lbl_b)
        vl.addStretch(1)
        return card

    def _copy_report(self):
        QApplication.clipboard().setText(self.raw_report)
        self.btn_copy.setText("Kopyalandı ✓")
        QTimer.singleShot(
            1400,
            lambda: self.btn_copy.setText("Kopyala") if not sip.isdeleted(self.btn_copy) else None,
        )

    def _trigger_chart(self):
        self.open_chart_requested.emit(self.ticker)
        self.accept()

    @classmethod
    def parse_report_sections(cls, text: str) -> dict:
        """
        Parses Plutus AI 5-line structured output strictly by line-start headers so words like
        'teknik' inside KARAR or GÖRÜNÜM never corrupt section detection.
        """
        result = {
            "structured": False,
            "verdict": "",
            "verdict_reason": "",
            "technical": "",
            "news": "",
            "outlook": "",
            "risk": "",
            "raw": str(text or "").strip(),
        }
        active_key = None
        matched_count = 0

        for raw_line in result["raw"].splitlines():
            line = raw_line.strip()
            if not line:
                continue
            # Strip markdown bold/bullet wrappers around headers
            clean_line = re.sub(r"^[\*\-\•\s]+", "", line).replace("**", "")
            m = cls._SECTION_PREFIX_RE.match(clean_line)
            if m:
                hdr_upper = m.group(1).replace("i", "İ").upper()
                body = m.group(2).strip()
                if hdr_upper.startswith("TEKN"):
                    active_key = "technical"
                elif hdr_upper.startswith("HABER"):
                    active_key = "news"
                elif hdr_upper.startswith("GÖR") or hdr_upper.startswith("GOR"):
                    active_key = "outlook"
                elif hdr_upper.startswith("KARAR"):
                    active_key = "decision"
                elif hdr_upper.startswith("RİSK") or hdr_upper.startswith("RISK"):
                    active_key = "risk"
                else:
                    active_key = None

                if active_key:
                    matched_count += 1
                    if active_key == "decision":
                        vm = re.match(r"^(AL|TUT|SAT)\b\s*[—\-:]*\s*(.*)$", body, re.IGNORECASE)
                        if vm:
                            result["verdict"] = vm.group(1).upper()
                            result["verdict_reason"] = vm.group(2).strip()
                        else:
                            vm_any = re.search(r"\b(AL|TUT|SAT)\b", body, re.IGNORECASE)
                            result["verdict"] = vm_any.group(1).upper() if vm_any else ""
                            result["verdict_reason"] = body
                    else:
                        result[active_key] = body
            elif active_key:
                if active_key == "decision":
                    result["verdict_reason"] = (result["verdict_reason"] + " " + clean_line).strip()
                else:
                    result[active_key] = (result[active_key] + " " + clean_line).strip()

        result["structured"] = matched_count >= 2
        return result


_TR_MONTHS_SHORT = {
    1: "Oca", 2: "Şub", 3: "Mar", 4: "Nis", 5: "May", 6: "Haz",
    7: "Tem", 8: "Ağu", 9: "Eyl", 10: "Eki", 11: "Kas", 12: "Ara",
}

_TR_MONTHS_UPPER = {
    1: "OCAK", 2: "ŞUBAT", 3: "MART", 4: "NİSAN", 5: "MAYIS", 6: "HAZİRAN",
    7: "TEMMUZ", 8: "AĞUSTOS", 9: "EYLÜL", 10: "EKİM", 11: "KASIM", 12: "ARALIK",
}


def _fmt_tr_num_dlg(val: float, decimals: int = 2) -> str:
    raw = f"{val:,.{decimals}f}"
    return raw.replace(",", "_").replace(".", ",").replace("_", ".")


class DividendCalendarDialog(FramelessDialogBase):
    """Bento Pro BIST100 dividend calendar with 3 KPI tiles, live filters, and month-grouped yield bars."""

    _BENTO_QSS = (
        "QFrame#DivBento { "
        "background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #141A27, stop:1 #101520); "
        "border: 1px solid rgba(255, 255, 255, 0.08); "
        "border-top: 1px solid rgba(255, 255, 255, 0.14); "
        "border-radius: 11px; }"
    )
    _ROW_QSS = (
        "QFrame#DivRow { "
        "background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #141A27, stop:1 #101520); "
        "border: 1px solid rgba(255, 255, 255, 0.07); "
        "border-top: 1px solid rgba(255, 255, 255, 0.12); "
        "border-radius: 10px; } "
        "QFrame#DivRow:hover { background: #182132; border-color: rgba(56, 189, 248, 0.34); }"
    )
    _ROW_PAID_QSS = (
        "QFrame#DivRowPaid { "
        "background: #0D1119; "
        "border: 1px solid rgba(255, 255, 255, 0.05); "
        "border-radius: 10px; } "
        "QFrame#DivRowPaid:hover { background: #131926; }"
    )
    _CHIP_ACT_QSS = (
        "QPushButton { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, "
        "stop:0 rgba(56, 189, 248, 0.22), stop:1 rgba(139, 92, 246, 0.22)); "
        "color: #F8FAFC; border: 1px solid rgba(139, 92, 246, 0.45); border-radius: 7px; "
        f"padding: 0 12px; font-size: 11px; font-weight: 800; font-family: {SANS_FONT}; }}"
    )
    _CHIP_IDLE_QSS = (
        "QPushButton { background: #101520; color: #94A3B8; border: 1px solid rgba(255, 255, 255, 0.08); "
        f"border-radius: 7px; padding: 0 12px; font-size: 11px; font-weight: 600; font-family: {SANS_FONT}; }} "
        "QPushButton:hover { color: #F8FAFC; border-color: rgba(56, 189, 248, 0.35); }"
    )

    def __init__(self, engine, parent=None):
        super().__init__(parent=parent, width=920, height=650, fixed=False)
        self.engine = engine
        self._all_data: list = []
        self._active_filter = "all"  # "all" | "portfolio" | "favorites" | "announced"
        self._search_query = ""
        t = get_theme()
        light = is_light_mode()

        self.shell.setStyleSheet(
            f"QFrame#DialogShell {{ "
            f"background-color: {t['bg_surface']}; "
            f"border: 1px solid {t['border_strong']}; "
            f"border-top: 1px solid {t['border_top_glow']}; "
            "border-radius: 14px; }"
        )
        self.body_layout.setContentsMargins(22, 18, 22, 18)
        self.body_layout.setSpacing(13)

        # ── Header ──
        hdr = QHBoxLayout()
        hdr.setSpacing(12)
        hdr.addWidget(
            VectorIconBadge(
                "calendar",
                size=38,
                icon_color=t["accent_cyan"],
                bg_color="rgba(56, 189, 248, 0.14)",
                border_color="rgba(56, 189, 248, 0.34)",
                radius=11,
                parent=self.shell,
            )
        )
        t_col = QVBoxLayout()
        t_col.setSpacing(2)
        lbl = QLabel("BIST100 Temettü Takvimi")
        lbl.setStyleSheet(
            f"font-size: 16.5px; font-weight: 800; color: {t['text_primary']}; font-family: {SANS_FONT}; "
            "background: transparent; border: none;"
        )
        sub = QLabel("Açıklanan ve beklenen dağıtım tarihleri, verim oranları ve tahmini nakit akışı")
        sub.setStyleSheet(
            f"font-size: 11px; color: {t['text_muted']}; font-family: {SANS_FONT}; background: transparent; border: none;"
        )
        t_col.addWidget(lbl)
        t_col.addWidget(sub)
        hdr.addLayout(t_col, 1)

        self.btn_refresh = QPushButton("Verileri Güncelle")
        self.btn_refresh.setCursor(Qt.PointingHandCursor)
        self.btn_refresh.setFocusPolicy(Qt.TabFocus)
        self.btn_refresh.setFixedHeight(34)
        self.btn_refresh.setStyleSheet(
            "QPushButton { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0EA5E9, stop:1 #7C3AED); "
            "color: #FFFFFF; border: 1px solid rgba(167, 139, 250, 0.45); border-radius: 8px; padding: 0 15px; "
            f"font-size: 11.5px; font-weight: 800; font-family: {SANS_FONT}; }} "
            "QPushButton:hover { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #38BDF8, stop:1 #8B5CF6); } "
            f"QPushButton:focus {{ border: 1.5px solid {t['accent_cyan']}; outline: none; }} "
            "QPushButton:disabled { opacity: 0.6; }"
        )
        self.btn_refresh.clicked.connect(self.fetch_live_data)

        btn_close = QPushButton("✕")
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setFocusPolicy(Qt.TabFocus)
        btn_close.setFixedSize(32, 32)
        btn_close.setStyleSheet(
            f"QPushButton {{ background: transparent; color: {t['text_muted']}; font-size: 14px; font-weight: bold; border: none; border-radius: 7px; }} "
            f"QPushButton:hover {{ background: {t['accent_crimson']}; color: white; }} "
            f"QPushButton:focus {{ border: 1.5px solid {t['accent_cyan']}; outline: none; }}"
        )
        btn_close.clicked.connect(self.reject)

        hdr.addWidget(self.btn_refresh)
        hdr.addWidget(btn_close)
        self.body_layout.addLayout(hdr)

        # ── Top 3 Bento Summary KPI Tiles ──
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(10)
        self.lbl_kpi_upcoming = self._add_kpi_tile(kpi_row, "YAKLAŞAN", "0 Hisse", t["accent_cyan"])
        self.lbl_kpi_port = self._add_kpi_tile(kpi_row, "PORTFÖYÜNÜZDE", "0 Hisse", t["accent_emerald"])
        self.lbl_kpi_cash = self._add_kpi_tile(kpi_row, "TAHMİNİ NAKİT", "0,00 TL", t["accent_gold"])
        self.body_layout.addLayout(kpi_row)

        # ── Filter Pills & Search Row ──
        filt_row = QHBoxLayout()
        filt_row.setSpacing(6)
        self._filter_btns = {}
        for code, txt in (("all", "Tümü"), ("portfolio", "Portföyüm"), ("favorites", "Favoriler"), ("announced", "Açıklanan")):
            b = QPushButton(txt)
            b.setCursor(Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.TabFocus)
            b.setFixedHeight(28)
            b.clicked.connect(lambda _, c=code: self._set_filter(c))
            filt_row.addWidget(b)
            self._filter_btns[code] = b

        filt_row.addStretch()
        self.inp_filter = QLineEdit()
        self.inp_filter.setPlaceholderText("Hisse ara (TUPRS, FROTO)...")
        self.inp_filter.setFixedSize(210, 30)
        self.inp_filter.setStyleSheet(
            f"QLineEdit {{ background: {t['bg_input']}; color: {t['text_primary']}; border: 1px solid {t['border_strong']}; "
            f"border-radius: 8px; padding: 0 11px; font-size: 11.5px; font-family: {SANS_FONT}; }} "
            f"QLineEdit:focus {{ border-color: {t['accent_cyan']}; }}"
        )
        self.inp_filter.textChanged.connect(self._on_search_changed)
        filt_row.addWidget(self.inp_filter)
        self.body_layout.addLayout(filt_row)
        self._sync_filter_styles()

        # ── Scrollable Month-Grouped Yield Bar Ledger ──
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setStyleSheet(f"QScrollArea {{ border: none; background: transparent; }} {build_scrollbar_qss()}")
        self.inner = QWidget()
        self.inner.setStyleSheet("background: transparent;")
        self.vbox = QVBoxLayout(self.inner)
        self.vbox.setSpacing(7)
        self.vbox.setContentsMargins(0, 2, 4, 4)
        self.scroll.setWidget(self.inner)
        self.body_layout.addWidget(self.scroll, 1)

        self.load_data()
        self.center_on_parent()

    def _add_kpi_tile(self, parent_lay: QHBoxLayout, label: str, initial: str, accent: str) -> QLabel:
        t = get_theme()
        tile = QFrame()
        tile.setObjectName("DivBento")
        tile.setStyleSheet(
            f"QFrame#DivBento {{ background: {t['bg_card_top']}; border: 1px solid {t['border_hairline']}; "
            f"border-top: 1px solid {t['border_top_glow']}; border-radius: 11px; }}"
        )
        tl = QVBoxLayout(tile)
        tl.setContentsMargins(14, 10, 14, 10)
        tl.setSpacing(3)
        l_cap = QLabel(label)
        l_cap.setStyleSheet(
            f"color: {t['text_muted']}; font-size: 9.5px; font-weight: 800; letter-spacing: 1.1px; "
            f"font-family: {SANS_FONT}; background: transparent; border: none;"
        )
        l_val = QLabel(initial)
        l_val.setStyleSheet(
            f"color: {accent}; font-size: 16px; font-weight: 800; font-family: {MONO_FONT}; "
            "background: transparent; border: none;"
        )
        tl.addWidget(l_cap)
        tl.addWidget(l_val)
        parent_lay.addWidget(tile, 1)
        return l_val

    def _sync_filter_styles(self):
        t = get_theme()
        act_qss = (
            "QPushButton { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, "
            "stop:0 rgba(56, 189, 248, 0.22), stop:1 rgba(139, 92, 246, 0.22)); "
            f"color: {t['text_primary']}; border: 1px solid {t['accent_violet']}; border-radius: 7px; "
            f"padding: 0 12px; font-size: 11px; font-weight: 800; font-family: {SANS_FONT}; }} "
            f"QPushButton:focus {{ border: 1.5px solid {t['accent_cyan']}; outline: none; }}"
        )
        idle_qss = (
            f"QPushButton {{ background: {t['bg_card_bot']}; color: {t['text_secondary']}; border: 1px solid {t['border_hairline']}; "
            f"border-radius: 7px; padding: 0 12px; font-size: 11px; font-weight: 600; font-family: {SANS_FONT}; }} "
            f"QPushButton:hover {{ color: {t['text_primary']}; border-color: {t['accent_cyan']}; }} "
            f"QPushButton:focus {{ border: 1.5px solid {t['accent_cyan']}; outline: none; }}"
        )
        for code, btn in self._filter_btns.items():
            btn.setStyleSheet(act_qss if code == self._active_filter else idle_qss)

    def _set_filter(self, code: str):
        self._active_filter = code
        self._sync_filter_styles()
        self._render_filtered()

    def _on_search_changed(self, text: str):
        self._search_query = (text or "").strip().upper()
        self._render_filtered()

    def _clear_list(self):
        while self.vbox.count():
            item = self.vbox.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

    def load_data(self, preloaded=None):
        self._all_data = list(
            preloaded if preloaded is not None else (self.engine.load_bist_dividends() if self.engine else [])
        )
        self._render_filtered()

    def _render_filtered(self):
        self._clear_list()
        t = get_theme()
        row_qss = (
            f"QFrame#DivRow {{ background: {t['bg_card_top']}; border: 1px solid {t['border_hairline']}; "
            f"border-top: 1px solid {t['border_top_glow']}; border-radius: 10px; }} "
            f"QFrame#DivRow:hover {{ background: {t['row_hover']}; border-color: {t['accent_cyan']}; }}"
        )
        row_paid_qss = (
            f"QFrame#DivRowPaid {{ background: {t['bg_footer']}; border: 1px solid {t['border_divider']}; "
            f"border-radius: 10px; }} QFrame#DivRowPaid:hover {{ background: {t['bg_elevated']}; }}"
        )

        app_data = load_app_data()
        port_map = {k.replace(".IS", "").upper(): v for k, v in app_data.get("portfolio", {}).items()}
        fav_tickers = {k.replace(".IS", "").upper() for k in app_data.get("favorites", [])}

        if not self._all_data:
            self.lbl_kpi_upcoming.setText("0 Hisse")
            self.lbl_kpi_port.setText("0 Hisse")
            self.lbl_kpi_cash.setText("0,00 TL")
            lbl = QLabel("Henüz açıklanan veya tahmin edilen temettü verisi bulunamadı.\nYukarıdan 'Verileri Güncelle' butonuna tıklayın.")
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setStyleSheet(f"color: {t['text_secondary']}; font-size: 13px; padding: 40px; background: transparent; border: none;")
            self.vbox.addWidget(lbl)
            self.vbox.addStretch()
            return

        now = datetime.now()
        # Compute KPI summary across ALL records using exact Decimal
        upcoming_count = 0
        port_upcoming_tickers = set()
        est_cash_dec = Decimal("0.00")
        max_yield_f = 1.0

        for item in self._all_data:
            p_tick = str(item.get("ticker", "") or "").upper()
            p_status = str(item.get("status", "") or "")
            p_yield = float(to_decimal(item.get("yield_pct", 0), "0"))
            p_amt_d = to_decimal(item.get("amount_tl", 0), "0")
            if p_yield > max_yield_f:
                max_yield_f = p_yield
            if p_status != "Verildi":
                upcoming_count += 1
                if p_tick in port_map:
                    port_upcoming_tickers.add(p_tick)
                    lot_d = to_decimal(port_map[p_tick].get("lot", 0), "0")
                    if lot_d > Decimal("0") and p_amt_d > Decimal("0"):
                        est_cash_dec += lot_d * p_amt_d

        self.lbl_kpi_upcoming.setText(f"{upcoming_count} Hisse")
        self.lbl_kpi_port.setText(f"{len(port_upcoming_tickers)} Hisse")
        est_cash_rounded = float(est_cash_dec.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
        self.lbl_kpi_cash.setText(f"{_fmt_tr_num_dlg(est_cash_rounded, 2 if est_cash_rounded < 1000 else 0)} TL")

        sorted_data = sorted(
            self._all_data,
            key=lambda x: ("z_" + str(x.get("ex_date", "9999-12-31"))) if x.get("status") == "Verildi" else str(x.get("ex_date", "9999-12-31")),
        )

        # Apply active filter & search
        visible_items = []
        for item in sorted_data:
            p_tick = str(item.get("ticker", "") or "").upper()
            p_comp = str(item.get("name", "") or "")
            p_date = str(item.get("ex_date", "-") or "-")
            p_status = str(item.get("status", "") or "")
            if not p_status and p_date != "-":
                try:
                    dt = datetime.strptime(p_date, "%Y-%m-%d")
                    p_status = "Açıklanan" if dt > now else "Tahmini"
                except ValueError:
                    pass
            is_port = p_tick in port_map
            is_fav = p_tick in fav_tickers

            if self._active_filter == "portfolio" and not is_port:
                continue
            if self._active_filter == "favorites" and not is_fav:
                continue
            if self._active_filter == "announced" and p_status != "Açıklanan":
                continue
            if self._search_query and (self._search_query not in p_tick and self._search_query not in p_comp.upper()):
                continue
            visible_items.append((item, p_status, is_port, is_fav))

        if not visible_items:
            lbl = QLabel("Seçili filtre veya aramaya uyan temettü kaydı bulunamadı.")
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setStyleSheet(f"color: {t['text_muted']}; font-size: 13px; padding: 36px; background: transparent; border: none;")
            self.vbox.addWidget(lbl)
            self.vbox.addStretch()
            return

        last_group_header = None
        yield_cap = max(max_yield_f, 10.0)

        for item, p_status, is_port, is_fav in visible_items:
            p_tick = str(item.get("ticker", "") or "").upper()
            p_date = str(item.get("ex_date", "-") or "-")
            p_comp = str(item.get("name", "") or "")
            p_yield = float(to_decimal(item.get("yield_pct", 0), "0"))
            p_amt = float(to_decimal(item.get("amount_tl", 0), "0"))
            is_paid = p_status == "Verildi"

            # Parse Turkish short date & month group label
            short_date = p_date
            group_hdr = "ÖDENENLER" if is_paid else "DİĞER TARİHLER"
            if p_date != "-":
                try:
                    dt = datetime.strptime(p_date, "%Y-%m-%d")
                    short_date = f"{dt.day:02d} {_TR_MONTHS_SHORT.get(dt.month, '')}"
                    if not is_paid:
                        group_hdr = f"{_TR_MONTHS_UPPER.get(dt.month, '')} {dt.year}"
                except ValueError:
                    pass

            if group_hdr != last_group_header:
                last_group_header = group_hdr
                g_lbl = QLabel(group_hdr)
                g_lbl.setStyleSheet(
                    f"color: {t['text_muted']}; font-size: 10px; font-weight: 800; letter-spacing: 1.3px; "
                    f"font-family: {SANS_FONT}; padding: 6px 2px 2px 2px; background: transparent; border: none;"
                )
                self.vbox.addWidget(g_lbl)

            card = QFrame()
            card.setObjectName("DivRowPaid" if is_paid else "DivRow")
            card.setStyleSheet(row_paid_qss if is_paid else row_qss)
            card.setFixedHeight(52)
            c_lay = QHBoxLayout(card)
            c_lay.setContentsMargins(14, 6, 14, 6)
            c_lay.setSpacing(12)

            lbl_date = QLabel(short_date)
            lbl_date.setFixedWidth(60)
            date_clr = t["text_muted"] if is_paid else (t["accent_cyan"] if is_port else t["text_secondary"])
            lbl_date.setStyleSheet(
                f"color: {date_clr}; font-family: {MONO_FONT}; font-size: 11.5px; font-weight: 800; "
                "background: transparent; border: none;"
            )
            c_lay.addWidget(lbl_date)

            # Ticker + badges
            info_row = QHBoxLayout()
            info_row.setSpacing(7)
            lbl_t = QLabel(p_tick)
            lbl_t.setStyleSheet(
                f"color: {t['text_muted'] if is_paid else t['text_primary']}; font-size: 13px; font-weight: 800; "
                f"font-family: {SANS_FONT}; background: transparent; border: none;"
            )
            info_row.addWidget(lbl_t)

            if is_port:
                b_p = QLabel("Portföy")
                b_p.setStyleSheet(
                    f"background: rgba(16, 185, 129, 0.14); color: {t['accent_emerald']}; border-radius: 5px; "
                    "padding: 1px 7px; font-size: 9.5px; font-weight: 700; border: none;"
                )
                info_row.addWidget(b_p)
            if is_fav:
                b_f = QLabel("Favori")
                b_f.setStyleSheet(
                    f"background: rgba(251, 191, 36, 0.14); color: {t['accent_gold']}; border-radius: 5px; "
                    "padding: 1px 7px; font-size: 9.5px; font-weight: 700; border: none;"
                )
                info_row.addWidget(b_f)

            note_parts = []
            if p_comp and p_comp.upper() != p_tick:
                note_parts.append(p_comp)
            if p_status:
                note_parts.append(p_status)
            if note_parts:
                lbl_note = QLabel(" • ".join(note_parts))
                lbl_note.setStyleSheet(
                    f"color: {t['text_muted']}; font-size: 11px; font-family: {SANS_FONT}; "
                    "background: transparent; border: none;"
                )
                info_row.addWidget(lbl_note)
            info_row.addStretch()
            c_lay.addLayout(info_row, 1)

            # Yield progress meter column
            meter_wrap = QWidget(card)
            meter_wrap.setFixedWidth(134)
            meter_wrap.setStyleSheet("background: transparent;")
            ml = QVBoxLayout(meter_wrap)
            ml.setContentsMargins(0, 2, 0, 2)
            ml.setSpacing(4)

            m_top = QHBoxLayout()
            m_top.setContentsMargins(0, 0, 0, 0)
            l_vc = QLabel("Verim")
            l_vc.setStyleSheet(f"color: {t['text_muted']}; font-size: 9.5px; font-weight: 600; background: transparent; border: none;")
            if is_paid:
                y_clr, y_end = t["text_muted"], None
            elif p_yield >= 8.0:
                y_clr, y_end = t["accent_cyan"], t["accent_violet"]
            elif p_yield >= 5.0:
                y_clr, y_end = t["accent_cyan"], None
            else:
                y_clr, y_end = t["accent_emerald"], None
            l_vv = QLabel(f"%{_fmt_tr_num_dlg(p_yield, 2)}")
            l_vv.setStyleSheet(
                f"color: {t['text_muted'] if is_paid else (y_end or y_clr)}; font-family: {MONO_FONT}; "
                "font-size: 10.5px; font-weight: 800; background: transparent; border: none;"
            )
            m_top.addWidget(l_vc)
            m_top.addStretch()
            m_top.addWidget(l_vv)
            ml.addLayout(m_top)
            ml.addWidget(MiniProgressBar(min(1.0, p_yield / yield_cap), fg_color=y_clr, fg_end_color=y_end, height=5, parent=meter_wrap))
            c_lay.addWidget(meter_wrap)

            # Per-share amount column
            lbl_amt = QLabel(f"{_fmt_tr_num_dlg(p_amt, 2)} TL")
            lbl_amt.setFixedWidth(84)
            lbl_amt.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            lbl_amt.setStyleSheet(
                f"color: {t['text_muted'] if is_paid else t['text_primary']}; font-family: {MONO_FONT}; "
                "font-size: 12.5px; font-weight: 800; background: transparent; border: none;"
            )
            c_lay.addWidget(lbl_amt)

            self.vbox.addWidget(card)
        self.vbox.addStretch()

    def fetch_live_data(self):
        if self.worker_manager.has_running(DividendFetcherThread):
            return
        self.btn_refresh.setText("Güncelleniyor...")
        self.btn_refresh.setEnabled(False)
        w = DividendFetcherThread(self.engine, BIST100_TICKERS, self)
        w.dividends_ready.connect(self._on_fetch_finished)
        self.worker_manager.start(w)

    def _on_fetch_finished(self, results: list):
        self.btn_refresh.setText("Verileri Güncelle")
        self.btn_refresh.setEnabled(True)
        self.load_data(results if results else None)


class CommandPaletteDialog(FramelessDialogBase):
    """
    Ctrl+K 2-Pane Raycast-Style Quick Command & BIST Ticker Palette with Live Preview Card.
    Zero emojis, zero per-keystroke disk/network I/O, supports Chart / AI / Edit / Quick Commands.
    """
    command_triggered = pyqtSignal(str, object)

    def __init__(self, parent=None, portfolio_data: dict = None):
        super().__init__(parent=parent, width=700, height=456, fixed=True)
        t = get_theme()
        self.shell.setStyleSheet(
            f"QFrame#DialogShell {{ "
            f"background-color: {t['bg_surface']}; "
            f"border: 1px solid {t['accent_violet']}; "
            f"border-top: 1px solid {t['accent_cyan']}; "
            "border-radius: 14px; }"
        )
        self.body_layout.setContentsMargins(0, 0, 0, 0)
        self.body_layout.setSpacing(0)

        app_data = load_app_data()
        raw_port = app_data.get("portfolio", {})
        self._port_map = {t_k.replace(".IS", "").upper(): v for t_k, v in raw_port.items()}
        self._live_map = {}
        for item in (portfolio_data or {}).get("details", []):
            clean = str(item.get("ticker", "")).replace(".IS", "").upper()
            if clean:
                self._live_map[clean] = item
                if clean not in self._port_map:
                    self._port_map[clean] = {
                        "lot": item.get("lot", 0),
                        "avg_cost": item.get("cost", 0),
                    }

        # ── Top Search Header ──
        search_bar = QFrame(self.shell)
        search_bar.setFixedHeight(54)
        search_bar.setStyleSheet(
            f"QFrame {{ background: {t['bg_input']}; border: none; border-bottom: 1px solid {t['border_hairline']}; "
            "border-top-left-radius: 13px; border-top-right-radius: 13px; }"
        )
        sb_lay = QHBoxLayout(search_bar)
        sb_lay.setContentsMargins(16, 0, 14, 0)
        sb_lay.setSpacing(10)

        sb_lay.addWidget(
            VectorIconBadge(
                "search",
                size=28,
                icon_color=t["accent_violet"],
                bg_color="rgba(139, 92, 246, 0.14)",
                border_color="rgba(139, 92, 246, 0.30)",
                radius=8,
                pen_width=1.8,
                parent=search_bar,
            )
        )

        self.inp_search = QLineEdit()
        self.inp_search.setPlaceholderText("Hisse kodu (TUPRS, AKBNK) veya komut yazın...")
        self.inp_search.setStyleSheet(
            f"QLineEdit {{ background: transparent; color: {t['text_primary']}; border: none; "
            f"font-size: 13.5px; font-weight: 600; font-family: {SANS_FONT}; }}"
        )
        self.inp_search.textChanged.connect(self._populate_items)
        self.inp_search.returnPressed.connect(self._execute_selected)
        sb_lay.addWidget(self.inp_search, 1)

        esc_cap = QLabel("ESC")
        esc_cap.setFixedHeight(24)
        esc_cap.setAlignment(Qt.AlignCenter)
        esc_cap.setStyleSheet(
            f"color: {t['text_muted']}; font-size: 10px; font-weight: 800; font-family: {MONO_FONT}; "
            f"background: {t['bg_elevated']}; border: 1px solid {t['border_strong']}; "
            "border-radius: 5px; padding: 0 8px;"
        )
        sb_lay.addWidget(esc_cap, 0, Qt.AlignVCenter)
        self.body_layout.addWidget(search_bar)

        # ── 2-Pane Split Stage ──
        split_row = QHBoxLayout()
        split_row.setContentsMargins(0, 0, 0, 0)
        split_row.setSpacing(0)

        # Left Pane: Filterable Results List
        left_pane = QWidget(self.shell)
        left_pane.setStyleSheet("background: transparent;")
        lp_lay = QVBoxLayout(left_pane)
        lp_lay.setContentsMargins(10, 10, 10, 10)
        lp_lay.setSpacing(6)

        self.lbl_list_section = QLabel("EŞLEŞEN HİSSELER & KOMUTLAR")
        self.lbl_list_section.setStyleSheet(
            f"color: {t['text_muted']}; font-size: 9.5px; font-weight: 800; letter-spacing: 1.0px; "
            f"padding-left: 8px; font-family: {SANS_FONT}; background: transparent; border: none;"
        )
        lp_lay.addWidget(self.lbl_list_section)

        self.list_widget = QListWidget()
        self.list_widget.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list_widget.setStyleSheet(
            f"""
            QListWidget {{
                background: transparent;
                border: none;
                outline: none;
            }}
            QListWidget::item {{
                border-radius: 9px;
                margin: 2px 0px;
                padding: 0px;
            }}
            QListWidget::item:selected {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 rgba(56, 189, 248, 0.18), stop:1 rgba(139, 92, 246, 0.16));
                border: 1px solid rgba(56, 189, 248, 0.34);
            }}
            QListWidget::item:hover:!selected {{
                background: {t['row_hover']};
            }}
            {build_scrollbar_qss()}
            """
        )
        self.list_widget.itemActivated.connect(lambda _: self._execute_selected())
        self.list_widget.currentItemChanged.connect(self._on_selection_changed)
        lp_lay.addWidget(self.list_widget, 1)
        split_row.addWidget(left_pane, 12)

        # Vertical hairline divider
        v_div = QFrame(self.shell)
        v_div.setFixedWidth(1)
        v_div.setStyleSheet(f"background: {t['border_divider']}; border: none;")
        split_row.addWidget(v_div)

        # Right Pane: Live Contextual Preview Card
        self.preview_pane = QFrame(self.shell)
        self.preview_pane.setStyleSheet(f"QFrame {{ background: {t['bg_card_bot']}; border: none; }}")
        self.preview_lay = QVBoxLayout(self.preview_pane)
        self.preview_lay.setContentsMargins(16, 16, 16, 16)
        self.preview_lay.setSpacing(12)
        split_row.addWidget(self.preview_pane, 10)

        self.body_layout.addLayout(split_row, 1)

        # ── Bottom Shortcut Footer ──
        footer = QFrame(self.shell)
        footer.setFixedHeight(34)
        footer.setStyleSheet(
            f"QFrame {{ background: {t['bg_footer']}; border: none; border-top: 1px solid {t['border_divider']}; "
            "border-bottom-left-radius: 13px; border-bottom-right-radius: 13px; }"
        )
        fl = QHBoxLayout(footer)
        fl.setContentsMargins(16, 0, 16, 0)
        lbl_h = QLabel("↑↓ Gezin   •   Enter Çalıştır   •   Esc Kapat")
        lbl_h.setStyleSheet(f"color: {t['text_muted']}; font-size: 10.5px; font-family: {SANS_FONT}; background: transparent; border: none;")
        lbl_r = QLabel("Plutus Komut Paleti")
        lbl_r.setStyleSheet(f"color: {t['text_muted']}; font-size: 10.5px; font-weight: 700; font-family: {SANS_FONT}; background: transparent; border: none;")
        fl.addWidget(lbl_h)
        fl.addStretch()
        fl.addWidget(lbl_r)
        self.body_layout.addWidget(footer)

        self._populate_items("")
        self.center_on_parent()
        self.inp_search.setFocus()

    def _make_stock_row_widget(self, tick: str) -> QWidget:
        t = get_theme()
        w = QWidget()
        w.setStyleSheet("background: transparent;")
        lay = QHBoxLayout(w)
        lay.setContentsMargins(10, 6, 10, 6)
        lay.setSpacing(10)

        lay.addWidget(MonogramAvatar(tick, size=30, parent=w))

        in_port = tick in self._port_map
        live = self._live_map.get(tick)
        col = QVBoxLayout()
        col.setSpacing(1)
        l_t = QLabel(tick)
        l_t.setStyleSheet(
            f"color: {t['text_primary']}; font-size: 12.5px; font-weight: 800; font-family: {SANS_FONT}; background: transparent; border: none;"
        )
        if in_port:
            lot = int(to_decimal(self._port_map[tick].get("lot", 0), "0"))
            sub_txt = f"Portföy • {lot} Adet"
            sub_clr = t["accent_emerald"]
        else:
            sub_txt = "BIST100 Hissesi"
            sub_clr = t["text_muted"]
        l_s = QLabel(sub_txt)
        l_s.setStyleSheet(f"color: {sub_clr}; font-size: 10px; font-weight: 600; font-family: {SANS_FONT}; background: transparent; border: none;")
        col.addWidget(l_t)
        col.addWidget(l_s)
        lay.addLayout(col, 1)

        if live is not None:
            chg = float(to_decimal(live.get("daily_change_pct", 0), "0"))
            sign = "+" if chg >= 0 else "-"
            clr = t["accent_emerald"] if chg >= 0 else t["accent_crimson"]
            r_lbl = QLabel(f"{sign}%{_fmt_tr_num_dlg(abs(chg), 2)}")
            r_lbl.setStyleSheet(f"color: {clr}; font-family: {MONO_FONT}; font-size: 11px; font-weight: 700; background: transparent; border: none;")
        else:
            r_lbl = QLabel("Grafik")
            r_lbl.setStyleSheet(f"color: {t['text_muted']}; font-size: 10px; font-weight: 600; background: transparent; border: none;")
        lay.addWidget(r_lbl)
        return w

    def _make_cmd_row_widget(self, icon_name: str, title: str, tag: str, accent: str) -> QWidget:
        t = get_theme()
        w = QWidget()
        w.setStyleSheet("background: transparent;")
        lay = QHBoxLayout(w)
        lay.setContentsMargins(10, 6, 10, 6)
        lay.setSpacing(10)
        lay.addWidget(
            VectorIconBadge(
                icon_name,
                size=28,
                icon_color=accent,
                bg_color=t["bg_elevated"],
                border_color=t["border_hairline"],
                radius=8,
                pen_width=1.6,
                parent=w,
            )
        )
        l_t = QLabel(title)
        l_t.setStyleSheet(
            f"color: {t['text_primary']}; font-size: 12px; font-weight: 600; font-family: {SANS_FONT}; background: transparent; border: none;"
        )
        lay.addWidget(l_t, 1)
        l_tag = QLabel(tag)
        l_tag.setStyleSheet(
            f"color: {t['text_muted']}; font-size: 9.5px; font-weight: 700; background: {t['bg_elevated']}; "
            f"border: 1px solid {t['border_hairline']}; border-radius: 5px; padding: 2px 6px;"
        )
        lay.addWidget(l_tag)
        return w

    def _populate_items(self, query: str):
        self.list_widget.clear()
        q = (query or "").strip().upper()

        commands = [
            ("settings", "Uygulama Ayarlarını Aç (Ctrl+,)", "Ayarlar", ACCENT_CYAN, "Renk modu (Karanlık / Aydınlık), Plutus AI, canlı veri akışı, yedekleme ve güvenlik ayarlarını yönet.", ("cmd", "open_settings")),
            ("camera", "Görselden Portföy Aktar (AI OCR)", "AI OCR", "#C4B5FD", "Ekran görüntüsünden hisse, lot ve maliyetleri Gemini Vision ile otomatik çıkar.", ("cmd", "import_screenshot")),
            ("plus", "Portföye Yeni Hisse Ekle", "Ekle", ACCENT_CYAN, "BIST100 listesinden yeni bir hisse pozisyonu ekle.", ("cmd", "add_stock")),
            ("wallet", "Altın veya Döviz Varlığı Ekle", "Varlık", ACCENT_GOLD, "Dolar, Euro veya altın/gümüş varlıklarını portföyüne dahil et.", ("cmd", "add_asset")),
            ("calendar", "BIST100 Temettü Takvimini Aç", "Takvim", ACCENT_EMERALD, "Yaklaşan temettü tarihlerini, verim oranlarını ve tahmini nakit akışını incele.", ("cmd", "bist_calendar")),
            ("refresh", "Tüm Piyasa Verilerini Güncelle", "Yenile", ACCENT_CYAN, "Canlı BIST fiyatları, kurlar, madenler ve haber akışını yenile.", ("cmd", "refresh")),
            ("key", "Plutus AI (Gemini) API Anahtarını Ayarla", "Ayar", "#A78BFA", "AI analizi ve OCR servisi için Google Gemini API anahtarını yapılandır.", ("cmd", "set_api_key")),
            ("market", "Baz Para Birimi: TL Görünümü", "TRY", ACCENT_CYAN, "Tüm portföy tutarlarını Türk Lirası cinsinden göster.", ("currency", "TRY")),
            ("market", "Baz Para Birimi: USD Görünümü", "USD", ACCENT_EMERALD, "Tüm portföy tutarlarını canlı Dolar kuru üzerinden göster.", ("currency", "USD")),
            ("wallet", "Baz Para Birimi: Gram Altın Görünümü", "ALTIN", ACCENT_GOLD, "Tüm portföy tutarlarını Gram Altın cinsinden görüntüle.", ("currency", "GOLD")),
            ("performance", "Sekme: Performans Analizi", "Sekme", ACCENT_CYAN, "Portföy değer eğrisi, getiri yüzdesi ve günün liderlerini aç.", ("tab", 6)),
            ("dividend", "Sekme: Temettü & Hedefler", "Sekme", ACCENT_EMERALD, "Yıllık tahmini temettü akışı ve aylık dağılım ekranını aç.", ("tab", 1)),
        ]

        matched_tickers = [t for t in BIST100_TICKERS if not q or q in t]
        matched_tickers.sort(key=lambda t: (0 if t in self._port_map else 1, t))

        for tick in matched_tickers[:16]:
            it = QListWidgetItem()
            it.setSizeHint(QSize(0, 48))
            it.setData(Qt.UserRole, {"kind": "stock", "ticker": tick, "payload": ("chart", f"{tick}.IS")})
            self.list_widget.addItem(it)
            self.list_widget.setItemWidget(it, self._make_stock_row_widget(tick))

        for icon_name, label, tag, accent, desc, payload in commands:
            if not q or q in label.upper() or q in tag.upper():
                it = QListWidgetItem()
                it.setSizeHint(QSize(0, 44))
                it.setData(
                    Qt.UserRole,
                    {"kind": "cmd", "icon": icon_name, "title": label, "tag": tag, "accent": accent, "desc": desc, "payload": payload},
                )
                self.list_widget.addItem(it)
                self.list_widget.setItemWidget(it, self._make_cmd_row_widget(icon_name, label, tag, accent))

        if self.list_widget.count() > 0:
            self.list_widget.setCurrentRow(0)
        else:
            self._render_empty_preview()

    def _clear_preview(self):
        while self.preview_lay.count():
            it = self.preview_lay.takeAt(0)
            w = it.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
            elif it.layout() is not None:
                self._clear_sublayout(it.layout())

    def _clear_sublayout(self, lay):
        while lay.count():
            ch = lay.takeAt(0)
            w = ch.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
            elif ch.layout() is not None:
                self._clear_sublayout(ch.layout())

    def _render_empty_preview(self):
        t = get_theme()
        self._clear_preview()
        lbl = QLabel("Eşleşen sonuç bulunamadı.\nFarklı bir hisse kodu veya komut deneyin.")
        lbl.setAlignment(Qt.AlignCenter)
        lbl.setStyleSheet(f"color: {t['text_muted']}; font-size: 12px; background: transparent; border: none;")
        self.preview_lay.addStretch()
        self.preview_lay.addWidget(lbl)
        self.preview_lay.addStretch()

    def _emit_and_close(self, action: str, val):
        self.accept()
        self.command_triggered.emit(action, val)

    def _on_selection_changed(self, current: QListWidgetItem, _prev):
        if current is None:
            self._render_empty_preview()
            return
        t = get_theme()
        meta = current.data(Qt.UserRole) or {}
        self._clear_preview()

        grad_cta_qss = (
            "QPushButton { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0EA5E9, stop:1 #7C3AED); "
            "color: #FFFFFF; border: 1px solid rgba(167, 139, 250, 0.45); border-radius: 8px; "
            f"font-size: 11.5px; font-weight: 800; font-family: {SANS_FONT}; }} "
            "QPushButton:hover { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #38BDF8, stop:1 #8B5CF6); } "
            f"QPushButton:focus {{ border: 1.5px solid {t['accent_cyan']}; outline: none; }}"
        )
        ghost_act_qss = build_ghost_btn_qss()

        if meta.get("kind") == "stock":
            tick = meta["ticker"]
            full_t = f"{tick}.IS"
            in_port = tick in self._port_map
            live = self._live_map.get(tick)

            # Header
            hdr = QHBoxLayout()
            hdr.setSpacing(11)
            hdr.addWidget(MonogramAvatar(tick, size=40, parent=self.preview_pane))
            hc = QVBoxLayout()
            hc.setSpacing(2)
            lt = QLabel(tick)
            lt.setStyleSheet(f"color: {t['text_primary']}; font-size: 16px; font-weight: 800; font-family: {SANS_FONT}; background: transparent; border: none;")
            if live is not None:
                p_txt = f"{_fmt_tr_num_dlg(float(to_decimal(live.get('price', 0), '0')), 2)} TL"
                p_clr = t["accent_cyan"]
            else:
                p_txt = "BIST100 Pay Piyasası"
                p_clr = t["text_secondary"]
            lp = QLabel(p_txt)
            lp.setStyleSheet(f"color: {p_clr}; font-size: 12px; font-weight: 700; font-family: {MONO_FONT}; background: transparent; border: none;")
            hc.addWidget(lt)
            hc.addWidget(lp)
            hdr.addLayout(hc, 1)
            self.preview_lay.addLayout(hdr)

            # Stats Bento Card
            stats = QFrame(self.preview_pane)
            stats.setStyleSheet(
                f"QFrame {{ background: {t['bg_card_top']}; border: 1px solid {t['border_hairline']}; border-radius: 11px; }}"
            )
            sl = QVBoxLayout(stats)
            sl.setContentsMargins(13, 11, 13, 11)
            sl.setSpacing(7)

            def _add_kv(k_txt: str, v_txt: str, v_clr: str = None):
                r = QHBoxLayout()
                lk = QLabel(k_txt)
                lk.setStyleSheet(f"color: {t['text_muted']}; font-size: 11px; font-weight: 600; background: transparent; border: none;")
                lv = QLabel(v_txt)
                lv.setStyleSheet(f"color: {v_clr or t['text_primary']}; font-size: 11.5px; font-weight: 700; font-family: {MONO_FONT}; background: transparent; border: none;")
                r.addWidget(lk)
                r.addStretch()
                r.addWidget(lv)
                sl.addLayout(r)

            if in_port:
                port_entry = self._port_map[tick]
                lot = int(to_decimal(port_entry.get("lot", 0), "0"))
                avg_c = float(to_decimal(port_entry.get("avg_cost", port_entry.get("cost", 0)), "0"))
                if live is not None:
                    tot_v = float(to_decimal(live.get("total_val", 0), "0"))
                    pl_pct = float(to_decimal(live.get("profit_loss_pct", 0), "0"))
                    pl_sign = "+" if pl_pct >= 0 else "-"
                    pl_clr = t["accent_emerald"] if pl_pct >= 0 else t["accent_crimson"]
                    _add_kv("Pozisyon", f"{_fmt_tr_num_dlg(tot_v, 2)} TL")
                    _add_kv("Adet", f"{lot} Lot")
                    _add_kv("Ort. Maliyet", f"{_fmt_tr_num_dlg(avg_c, 2)} TL")
                    _add_kv("Kâr / Zarar", f"{pl_sign}%{_fmt_tr_num_dlg(abs(pl_pct), 2)}", pl_clr)
                else:
                    _add_kv("Durum", "Portföyünüzde", t["accent_emerald"])
                    _add_kv("Adet", f"{lot} Lot")
                    _add_kv("Ort. Maliyet", f"{_fmt_tr_num_dlg(avg_c, 2)} TL")
            else:
                _add_kv("Pazar", "Borsa İstanbul (BIST)")
                _add_kv("Sembol", full_t, t["accent_cyan"])
                _add_kv("Portföy Durumu", "Portföyde Değil", t["text_secondary"])

            self.preview_lay.addWidget(stats)
            self.preview_lay.addStretch()

            # Quick Actions
            lbl_qa = QLabel("HIZLI İŞLEMLER")
            lbl_qa.setStyleSheet(
                f"color: {t['text_muted']}; font-size: 9.5px; font-weight: 800; letter-spacing: 1.0px; "
                "background: transparent; border: none;"
            )
            self.preview_lay.addWidget(lbl_qa)

            btn_chart = QPushButton("Teknik Grafiği Aç  ↵")
            btn_chart.setFixedHeight(36)
            btn_chart.setCursor(Qt.PointingHandCursor)
            btn_chart.setFocusPolicy(Qt.TabFocus)
            btn_chart.setStyleSheet(grad_cta_qss)
            btn_chart.clicked.connect(lambda: self._emit_and_close("chart", full_t))
            self.preview_lay.addWidget(btn_chart)

            sub_acts = QHBoxLayout()
            sub_acts.setSpacing(7)
            btn_ai = QPushButton("✦  AI Analiz")
            btn_ai.setFixedHeight(32)
            btn_ai.setCursor(Qt.PointingHandCursor)
            btn_ai.setFocusPolicy(Qt.TabFocus)
            btn_ai.setStyleSheet(ghost_act_qss)
            btn_ai.clicked.connect(lambda: self._emit_and_close("ai", full_t))
            sub_acts.addWidget(btn_ai, 1)

            if in_port:
                btn_ed = QPushButton("Düzenle")
                btn_ed.setFixedHeight(32)
                btn_ed.setCursor(Qt.PointingHandCursor)
                btn_ed.setFocusPolicy(Qt.TabFocus)
                btn_ed.setStyleSheet(ghost_act_qss)
                btn_ed.clicked.connect(lambda: self._emit_and_close("edit", full_t))
                sub_acts.addWidget(btn_ed, 1)

            self.preview_lay.addLayout(sub_acts)
        else:
            # Command Preview
            icon_name = meta.get("icon", "ai")
            accent = meta.get("accent", t["accent_cyan"])
            payload = meta.get("payload", ("cmd", ""))

            self.preview_lay.addWidget(
                VectorIconBadge(
                    icon_name,
                    size=44,
                    icon_color=accent,
                    bg_color=t["bg_elevated"],
                    border_color=t["border_strong"],
                    radius=12,
                    parent=self.preview_pane,
                )
            )
            lt = QLabel(meta.get("title", ""))
            lt.setWordWrap(True)
            lt.setStyleSheet(f"color: {t['text_primary']}; font-size: 15px; font-weight: 800; font-family: {SANS_FONT}; background: transparent; border: none;")
            ld = QLabel(meta.get("desc", ""))
            ld.setWordWrap(True)
            ld.setStyleSheet(f"color: {t['text_secondary']}; font-size: 12px; line-height: 1.45; font-family: {SANS_FONT}; background: transparent; border: none;")
            self.preview_lay.addWidget(lt)
            self.preview_lay.addWidget(ld)
            self.preview_lay.addStretch()

            btn_run = QPushButton("Komutu Çalıştır  ↵")
            btn_run.setFixedHeight(36)
            btn_run.setCursor(Qt.PointingHandCursor)
            btn_run.setFocusPolicy(Qt.TabFocus)
            btn_run.setStyleSheet(grad_cta_qss)
            btn_run.clicked.connect(lambda: self._emit_and_close(payload[0], payload[1]))
            self.preview_lay.addWidget(btn_run)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Down, Qt.Key_Up):
            self.list_widget.keyPressEvent(event)
            return
        super().keyPressEvent(event)

    def _execute_selected(self):
        item = self.list_widget.currentItem()
        if not item:
            return
        meta = item.data(Qt.UserRole) or {}
        payload = meta.get("payload")
        if not payload:
            return
        action, val = payload
        self._emit_and_close(action, val)

