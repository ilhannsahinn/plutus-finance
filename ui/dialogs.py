# -*- coding: utf-8 -*-
"""
Layer 3 Feature Dialogs: AddStockDialog, EditStockDialog, AddAssetDialog, AIReportDialog,
DividendCalendarDialog, and CommandPaletteDialog.
Zero yfinance/requests/sqlite3 imports; all blocking work delegated via ui.workers + WorkerManager.
"""
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
import html

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ui.config import ASSET_TYPES, BIST100_TICKERS, load_app_data
from ui.theme import (
    ACCENT_CYAN,
    ACCENT_EMERALD,
    ACCENT_GOLD,
    BG_CANVAS,
    BG_ELEVATED,
    BG_SURFACE,
    INPUT_QSS,
    MONO_FONT,
    PRIMARY_BTN_QSS,
    SCROLLAREA_QSS,
    SCROLLBAR_QSS,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    apply_combo_view,
)
from ui.widgets import FramelessDialogBase
from ui.workers import DividendFetcherThread, QuickPriceWorker


class AddStockDialog(FramelessDialogBase):
    """Frameless dialog for adding a BIST stock with validation and async quick-price preview."""

    def __init__(self, engine, parent=None):
        super().__init__(parent=parent, width=410, height=470, fixed=True)
        self.engine = engine
        self.body_layout.addLayout(self._build_header("➕  PORTFÖYE HİSSE EKLE"))

        self.body_layout.addWidget(QLabel("Hisse Kodu:", styleSheet="color: #CBD5E1; font-weight: 700; font-size: 12px; border: none; background: transparent;"))
        self.combo_ticker = QComboBox()
        self.combo_ticker.addItems(["Seçiniz..."] + BIST100_TICKERS)
        apply_combo_view(self.combo_ticker)
        self.combo_ticker.currentTextChanged.connect(self.update_current_price)
        self.body_layout.addWidget(self.combo_ticker)

        self.lbl_current_price = QLabel("Fiyat: Hisse seçiniz...")
        self.lbl_current_price.setStyleSheet(
            f"color: {ACCENT_EMERALD}; font-weight: 700; font-size: 12px; font-family: {MONO_FONT}; border: none; background: transparent;"
        )
        self.body_layout.addWidget(self.lbl_current_price)

        self.body_layout.addWidget(QLabel("Lot Miktarı:", styleSheet="color: #CBD5E1; font-weight: 700; font-size: 12px; border: none; background: transparent;"))
        self.spin_lot = QSpinBox()
        self.spin_lot.setRange(1, 10_000_000)
        self.spin_lot.setValue(1)
        self.spin_lot.setStyleSheet(INPUT_QSS)
        self.body_layout.addWidget(self.spin_lot)

        self.body_layout.addWidget(QLabel("Ortalama Maliyet (TL):", styleSheet="color: #CBD5E1; font-weight: 700; font-size: 12px; border: none; background: transparent;"))
        self.spin_cost = QDoubleSpinBox()
        self.spin_cost.setRange(0.01, 1_000_000.0)
        self.spin_cost.setValue(10.0)
        self.spin_cost.setDecimals(2)
        self.spin_cost.setStyleSheet(INPUT_QSS)
        self.body_layout.addWidget(self.spin_cost)

        self.lbl_err = QLabel("")
        self.lbl_err.setStyleSheet("color: #EF4444; font-size: 11px; font-weight: 600; border: none; background: transparent;")
        self.lbl_err.setVisible(False)
        self.body_layout.addWidget(self.lbl_err)

        self.body_layout.addStretch()

        self.btn_save = QPushButton("HİSSEYİ KAYDET")
        self.btn_save.setCursor(Qt.PointingHandCursor)
        self.btn_save.setFixedHeight(42)
        self.btn_save.setStyleSheet(PRIMARY_BTN_QSS)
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
            self.lbl_err.setText("⚠ Lütfen geçerli bir BIST hisse kodu seçin.")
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

        clean = ticker.replace(".IS", "")
        self.body_layout.addLayout(self._build_header(f"✏️  {clean} DÜZENLE"))

        lbl_current = QLabel(f"<b>Mevcut:</b> {self.current_lot:,} Lot @ {self.current_cost:,.2f} TL")
        lbl_current.setStyleSheet(
            f"color: #CBD5E1; font-size: 13px; font-family: {MONO_FONT}; border: none; background: transparent;"
        )
        self.body_layout.addWidget(lbl_current)

        self.body_layout.addWidget(QLabel("Yeni Alınan Lot:", styleSheet="color: #CBD5E1; font-weight: 700; font-size: 12px; border: none; background: transparent;"))
        self.spin_new_lot = QSpinBox()
        self.spin_new_lot.setRange(0, 10_000_000)
        self.spin_new_lot.setStyleSheet(INPUT_QSS)
        self.body_layout.addWidget(self.spin_new_lot)

        self.body_layout.addWidget(QLabel("Alış Fiyatı (TL):", styleSheet="color: #CBD5E1; font-weight: 700; font-size: 12px; border: none; background: transparent;"))
        self.spin_new_price = QDoubleSpinBox()
        self.spin_new_price.setRange(0.01, 1_000_000.0)
        self.spin_new_price.setDecimals(2)
        self.spin_new_price.setValue(max(0.01, self.current_cost))
        self.spin_new_price.setStyleSheet(INPUT_QSS)
        self.body_layout.addWidget(self.spin_new_price)

        self.lbl_result = QLabel(f"Yeni Ortalama: {self.current_cost:,.2f} TL")
        self.lbl_result.setStyleSheet(
            f"color: {ACCENT_CYAN}; font-weight: 800; font-size: 14px; font-family: {MONO_FONT}; margin-top: 6px; border: none; background: transparent;"
        )
        self.body_layout.addWidget(self.lbl_result)

        self.spin_new_lot.valueChanged.connect(self.calculate)
        self.spin_new_price.valueChanged.connect(self.calculate)

        self.body_layout.addStretch()
        self.btn_save = QPushButton("HESAPLA VE KAYDET")
        self.btn_save.setCursor(Qt.PointingHandCursor)
        self.btn_save.setFixedHeight(42)
        self.btn_save.setStyleSheet(PRIMARY_BTN_QSS)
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
        self.body_layout.addLayout(self._build_header("💱  VARLIK EKLE"))

        self.body_layout.addWidget(QLabel("Varlık Türü:", styleSheet="color: #CBD5E1; font-weight: 700; font-size: 12px; border: none; background: transparent;"))
        self.combo = QComboBox()
        self.combo.addItems(ASSET_TYPES)
        apply_combo_view(self.combo)
        self.body_layout.addWidget(self.combo)

        self.body_layout.addWidget(QLabel("Miktar (Adet / Gram):", styleSheet="color: #CBD5E1; font-weight: 700; font-size: 12px; border: none; background: transparent;"))
        self.spin = QDoubleSpinBox()
        self.spin.setRange(0.01, 10_000_000.0)
        self.spin.setValue(1.0)
        self.spin.setDecimals(2)
        self.spin.setStyleSheet(INPUT_QSS)
        self.body_layout.addWidget(self.spin)

        self.lbl_err = QLabel("")
        self.lbl_err.setStyleSheet("color: #EF4444; font-size: 11px; font-weight: 600; border: none; background: transparent;")
        self.lbl_err.setVisible(False)
        self.body_layout.addWidget(self.lbl_err)

        self.body_layout.addStretch()
        self.btn = QPushButton("VARLIĞI KAYDET")
        self.btn.setCursor(Qt.PointingHandCursor)
        self.btn.setFixedHeight(42)
        self.btn.setStyleSheet(PRIMARY_BTN_QSS)
        self.btn.clicked.connect(self._validate_and_accept)
        self.body_layout.addWidget(self.btn)
        self.center_on_parent()

    def _validate_and_accept(self):
        if self.spin.value() <= 0:
            self.lbl_err.setText("⚠ Miktar 0'dan büyük olmalıdır.")
            self.lbl_err.setVisible(True)
            return
        self.accept()


class AIReportDialog(FramelessDialogBase):
    """Frameless Plutus AI stock analysis report viewer with HTML escaping and Turkish header detection."""

    def __init__(self, ticker: str, report_text: str, parent=None):
        super().__init__(parent=parent, width=680, height=540, fixed=False)
        clean = str(ticker or "").replace(".IS", "")
        self.body_layout.addLayout(self._build_header(f"🤖  {clean} — Plutus AI Analiz Raporu"))

        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setStyleSheet("background-color: rgba(255,255,255,0.08); border: none; max-height: 1px;")
        self.body_layout.addWidget(sep)

        self.text_area = QTextEdit()
        self.text_area.setReadOnly(True)
        self.text_area.setHtml(self._to_html(report_text))
        self.text_area.setStyleSheet(
            f"""
            QTextEdit {{
                background-color: {BG_CANVAS};
                border: 1px solid rgba(255,255,255,0.08);
                border-radius: 10px;
                padding: 14px;
                font-size: 13px;
                color: {TEXT_PRIMARY};
            }}
            {SCROLLBAR_QSS}
            """
        )
        self.body_layout.addWidget(self.text_area, 1)

        btn_close = QPushButton("ANLADIM, KAPAT")
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setFixedHeight(40)
        btn_close.setStyleSheet(PRIMARY_BTN_QSS)
        btn_close.clicked.connect(self.accept)
        self.body_layout.addWidget(btn_close)
        self.center_on_parent()

    @staticmethod
    def _to_html(text) -> str:
        safe_raw = str(text or "Analiz içeriği oluşturulamadı.").strip()
        lines = safe_raw.split("\n")
        parts = [
            f"<html><body style='font-family:\"Segoe UI\",sans-serif; background:{BG_CANVAS}; "
            f"color:#E2E8F0; line-height:1.6; font-size:13px;'>"
        ]
        for raw_line in lines:
            line = raw_line.strip()
            if not line:
                parts.append("<br>")
                continue
            upper = line.replace("i", "İ").upper()
            escaped = html.escape(line)
            is_header = False
            header_color = TEXT_PRIMARY

            if line.startswith("📊") or "TEKNİK" in upper or "TEKNIK" in upper:
                header_color = "#38BDF8"
                is_header = True
            elif line.startswith("📰") or "HABERLER" in upper:
                header_color = "#A78BFA"
                is_header = True
            elif line.startswith("📈") or "GÖRÜNÜM" in upper or "GORUNUM" in upper:
                header_color = "#10B981"
                is_header = True
            elif line.startswith("🎯") or "KARAR" in upper:
                is_header = True
                if " SAT" in upper:
                    header_color = "#EF4444"
                elif " AL" in upper:
                    header_color = "#10B981"
                else:
                    header_color = "#FBBF24"
            elif "⚠" in line or "RİSK" in upper or "RISK" in upper:
                header_color = "#FBBF24"
                is_header = True

            if is_header:
                parts.append(
                    f"<div style='margin-top:12px; margin-bottom:4px;'>"
                    f"<b style='color:{header_color}; font-size:14px;'>{escaped}</b></div>"
                )
            else:
                parts.append(f"<div style='color:#E2E8F0; margin-bottom:5px;'>{escaped}</div>")

        parts.append("</body></html>")
        return "".join(parts)


class DividendCalendarDialog(FramelessDialogBase):
    """Frameless BIST100 dividend calendar dialog using FinanceEngine & safe WorkerManager."""

    def __init__(self, engine, parent=None):
        super().__init__(parent=parent, width=860, height=610, fixed=False)
        self.engine = engine

        hdr = QHBoxLayout()
        lbl = QLabel("📅  BIST100 TEMETTÜ TARİHLERİ")
        lbl.setStyleSheet(f"font-size: 16px; font-weight: 800; color: {ACCENT_CYAN}; background: transparent; border: none;")

        self.btn_refresh = QPushButton("🔄 Verileri Güncelle")
        self.btn_refresh.setCursor(Qt.PointingHandCursor)
        self.btn_refresh.setStyleSheet(PRIMARY_BTN_QSS)
        self.btn_refresh.clicked.connect(self.fetch_live_data)

        btn_close = QPushButton("✕")
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setFixedSize(32, 32)
        btn_close.setStyleSheet(
            "QPushButton { background: transparent; color: #94A3B8; font-size: 15px; font-weight: bold; border: none; border-radius: 6px; } "
            "QPushButton:hover { background: #EF4444; color: white; }"
        )
        btn_close.clicked.connect(self.reject)

        hdr.addWidget(lbl)
        hdr.addStretch()
        hdr.addWidget(self.btn_refresh)
        hdr.addSpacing(8)
        hdr.addWidget(btn_close)
        self.body_layout.addLayout(hdr)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setStyleSheet(SCROLLAREA_QSS)
        self.inner = QWidget()
        self.inner.setStyleSheet(f"background: {BG_CANVAS};")
        self.vbox = QVBoxLayout(self.inner)
        self.vbox.setSpacing(7)
        self.vbox.setContentsMargins(6, 6, 6, 6)
        self.scroll.setWidget(self.inner)
        self.body_layout.addWidget(self.scroll, 1)

        self.load_data()
        self.center_on_parent()

    def load_data(self, preloaded=None):
        while self.vbox.count():
            item = self.vbox.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        data = preloaded if preloaded is not None else (self.engine.load_bist_dividends() if self.engine else [])
        if not data:
            lbl = QLabel("Henüz açıklanan veya tahmin edilen temettü verisi bulunamadı.\nYukarıdan 'Verileri Güncelle' butonuna tıklayın.")
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setStyleSheet(f"color: {TEXT_SECONDARY}; font-size: 13px; padding: 32px; background: transparent; border: none;")
            self.vbox.addWidget(lbl)
            self.vbox.addStretch()
            return

        app_data = load_app_data()
        port_tickers = {k.replace(".IS", "").upper() for k in app_data.get("portfolio", {}).keys()}
        fav_tickers = {k.replace(".IS", "").upper() for k in app_data.get("favorites", [])}

        now = datetime.now()
        sorted_data = sorted(
            data,
            key=lambda x: ("z_" + str(x.get("ex_date", "9999-12-31"))) if x.get("status") == "Verildi" else str(x.get("ex_date", "9999-12-31")),
        )

        shown_paid_sep = False
        for item in sorted_data:
            p_tick = str(item.get("ticker", "") or "").upper()
            p_date = str(item.get("ex_date", "-") or "-")
            p_comp = str(item.get("name", "") or "")
            p_yield = item.get("yield_pct", 0)
            p_amt = item.get("amount_tl", 0)
            p_status = str(item.get("status", "") or "")

            is_port = p_tick in port_tickers
            is_fav = p_tick in fav_tickers
            is_paid = p_status == "Verildi"

            if not p_status and p_date != "-":
                try:
                    dt = datetime.strptime(p_date, "%Y-%m-%d")
                    p_status = "Açıklanan" if dt > now else "Tahmini"
                except ValueError:
                    pass

            if is_paid and not shown_paid_sep:
                shown_paid_sep = True
                sep = QLabel("─────────────── ✓ Ödenenler ───────────────")
                sep.setAlignment(Qt.AlignCenter)
                sep.setStyleSheet("color: #475569; font-size: 11px; padding: 6px 0; border: none; background: transparent;")
                self.vbox.addWidget(sep)

            if is_paid:
                border_clr = "#374151"
                bg_clr = "#0E131B"
                txt_clr = "#64748B"
            elif is_port:
                border_clr = ACCENT_EMERALD
                bg_clr = BG_SURFACE
                txt_clr = ACCENT_EMERALD
            elif is_fav:
                border_clr = ACCENT_GOLD
                bg_clr = BG_SURFACE
                txt_clr = ACCENT_GOLD
            else:
                border_clr = "#0EA5E9"
                bg_clr = BG_SURFACE
                txt_clr = TEXT_PRIMARY

            card = QFrame()
            card.setStyleSheet(
                f"QFrame {{ background: {bg_clr}; border: 1px solid rgba(255,255,255,0.06); "
                f"border-left: 4px solid {border_clr}; border-radius: 7px; }} "
                f"QFrame:hover {{ background: {BG_ELEVATED}; }}"
            )
            c_lay = QHBoxLayout(card)
            c_lay.setContentsMargins(12, 8, 12, 8)

            lbl_date = QLabel(f"{'✅' if is_paid else '📅'} {p_date}")
            lbl_date.setFixedWidth(122)
            lbl_date.setStyleSheet(
                f"color: {'#64748B' if is_paid else ACCENT_GOLD}; font-family: {MONO_FONT}; font-weight: 700; font-size: 12px; border: none; background: transparent;"
            )

            badges = (" 💼" if is_port else "") + (" ⭐" if is_fav else "")
            disp = f"<b>{html.escape(p_tick)}</b>{badges}"
            if p_comp and p_comp.upper() != p_tick:
                disp += f" - {html.escape(p_comp)}"
            if p_status:
                disp += f" <span style='color:#64748B; font-size:11px;'>({html.escape(p_status)})</span>"

            lbl_info = QLabel(disp)
            lbl_info.setStyleSheet(f"color: {txt_clr}; font-size: 13px; border: none; background: transparent;")

            lbl_det = QLabel(f"Verim: <b>%{p_yield}</b>  |  Hisse Başı: <b>{p_amt} TL</b>")
            lbl_det.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            lbl_det.setStyleSheet(
                f"color: {'#64748B' if is_paid else '#A7F3D0'}; font-family: {MONO_FONT}; font-size: 12px; border: none; background: transparent;"
            )

            c_lay.addWidget(lbl_date)
            c_lay.addWidget(lbl_info, 1)
            c_lay.addWidget(lbl_det)
            self.vbox.addWidget(card)
        self.vbox.addStretch()

    def fetch_live_data(self):
        if self.worker_manager.has_running(DividendFetcherThread):
            return
        self.btn_refresh.setText("⏳ Güncelleniyor...")
        self.btn_refresh.setEnabled(False)
        w = DividendFetcherThread(self.engine, BIST100_TICKERS, self)
        w.dividends_ready.connect(self._on_fetch_finished)
        self.worker_manager.start(w)

    def _on_fetch_finished(self, results: list):
        self.btn_refresh.setText("🔄 Verileri Güncelle")
        self.btn_refresh.setEnabled(True)
        self.load_data(results if results else None)


class CommandPaletteDialog(FramelessDialogBase):
    """
    Ctrl+K Institutional Quick Command & BIST Ticker Palette.
    Caches portfolio tickers once on open (zero per-keystroke disk I/O) and emits
    command_triggered(action, val) cleanly without circular imports.
    """
    command_triggered = pyqtSignal(str, object)

    def __init__(self, parent=None):
        super().__init__(parent=parent, width=560, height=430, fixed=True)
        self.shell.setStyleSheet(
            f"QFrame#DialogShell {{ background-color: {BG_SURFACE}; border: 1px solid rgba(56, 189, 248, 0.42); border-radius: 14px; }}"
        )
        self._port_tickers = {t.replace(".IS", "").upper() for t in load_app_data().get("portfolio", {}).keys()}

        self.inp_search = QLineEdit()
        self.inp_search.setPlaceholderText("🔍 Hisse kodu (THYAO, ASELS, TUPRS) veya komut yazın... (Esc)")
        self.inp_search.setFixedHeight(42)
        self.inp_search.setStyleSheet(INPUT_QSS)
        self.inp_search.textChanged.connect(self._populate_items)
        self.inp_search.returnPressed.connect(self._execute_selected)
        self.body_layout.addWidget(self.inp_search)

        self.list_widget = QListWidget()
        self.list_widget.setStyleSheet(
            f"""
            QListWidget {{
                background-color: {BG_CANVAS};
                border: 1px solid rgba(255, 255, 255, 0.06);
                border-radius: 9px;
                padding: 4px;
                outline: none;
                color: #E2E8F0;
                font-size: 13px;
            }}
            QListWidget::item {{ padding: 9px 12px; border-radius: 6px; margin: 2px 0; }}
            QListWidget::item:selected {{ background-color: rgba(14, 165, 233, 0.22); color: {ACCENT_CYAN}; font-weight: bold; }}
            QListWidget::item:hover {{ background-color: {BG_ELEVATED}; }}
            {SCROLLBAR_QSS}
            """
        )
        self.list_widget.itemActivated.connect(lambda _: self._execute_selected())
        self.body_layout.addWidget(self.list_widget, 1)

        hint = QLabel("↑↓ Seç   •   Enter Çalıştır   •   Esc Kapat")
        hint.setAlignment(Qt.AlignRight)
        hint.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 11px; border: none; background: transparent;")
        self.body_layout.addWidget(hint)

        self._populate_items("")
        self.center_on_parent()
        self.inp_search.setFocus()

    def _populate_items(self, query: str):
        self.list_widget.clear()
        q = (query or "").strip().upper()

        actions = [
            ("📸  Ekran Görüntüsünden Otomatik Portföy Aktar (AI OCR)", ("cmd", "import_screenshot")),
            ("➕  Portföye Yeni Hisse Ekle", ("cmd", "add_stock")),
            ("💱  Altın veya Döviz Varlığı Ekle", ("cmd", "add_asset")),
            ("📅  BIST100 Temettü Takvimini Aç", ("cmd", "bist_calendar")),
            ("🔄  Tüm Piyasa Verilerini Şimdi Güncelle", ("cmd", "refresh")),
            ("🔑  Plutus AI (Gemini) API Anahtarını Ayarla", ("cmd", "set_api_key")),
            ("💵  Baz Para Birimi: ₺ TRY Görünümü", ("currency", "TRY")),
            ("💵  Baz Para Birimi: $ USD Görünümü", ("currency", "USD")),
            ("🪙  Baz Para Birimi: Gram Altın Görünümü", ("currency", "GOLD")),
            ("📊  Sekme: Performans Analizi", ("tab", 6)),
            ("🏆  Sekme: Hedefler ve Temettü", ("tab", 1)),
        ]

        matched_tickers = [t for t in BIST100_TICKERS if not q or q in t]
        matched_tickers.sort(key=lambda t: (0 if t in self._port_tickers else 1, t))

        for tick in matched_tickers[:18]:
            in_p = " (Portföyde 💼)" if tick in self._port_tickers else ""
            item_chart = QListWidgetItem(f"📊  {tick}{in_p} — Teknik Analiz & Maliyet Grafiğini Aç")
            item_chart.setData(Qt.UserRole, ("chart", f"{tick}.IS"))
            self.list_widget.addItem(item_chart)
            if q and q in tick:
                item_ai = QListWidgetItem(f"🤖  {tick} — Plutus AI Analiz Raporu Oluştur")
                item_ai.setData(Qt.UserRole, ("ai", f"{tick}.IS"))
                self.list_widget.addItem(item_ai)

        for label, payload in actions:
            if not q or q in label.upper():
                it = QListWidgetItem(label)
                it.setData(Qt.UserRole, payload)
                self.list_widget.addItem(it)

        if self.list_widget.count() > 0:
            self.list_widget.setCurrentRow(0)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Down, Qt.Key_Up):
            self.list_widget.keyPressEvent(event)
            return
        super().keyPressEvent(event)

    def _execute_selected(self):
        item = self.list_widget.currentItem()
        if not item:
            return
        action, val = item.data(Qt.UserRole)
        self.accept()
        self.command_triggered.emit(action, val)

