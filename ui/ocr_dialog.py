# -*- coding: utf-8 -*-
"""
Layer 3 AI Vision Screenshot Portfolio Importer (ScreenshotDropZone & ScreenshotImportDialog).
Fixes:
- Zero QGraphicsDropShadowEffect (uses FramelessDialogBase obsidian shell)
- Blocks concurrent OCR worker runs + safe WorkerManager shutdown on close
- Tracks and cleans up temporary pasted clipboard PNGs on dialog close
- Smart Ctrl+V handler (pastes text in QLineEdit, pastes image otherwise)
"""
from datetime import datetime
import os

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QColor, QKeySequence, QPixmap
from PyQt5.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QShortcut,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from ui.config import APP_DATA_DIR, get_gemini_api_key, load_app_data, save_app_data, save_gemini_api_key
from ui.theme import (
    BG_CANVAS,
    BG_ELEVATED,
    EMERALD_BTN_QSS,
    GHOST_BTN_QSS,
    MONO_FONT,
    PRIMARY_BTN_QSS,
    SCROLLBAR_QSS,
)
from ui.widgets import FramelessDialogBase
from ui.workers import PortfolioOCRWorker


class ScreenshotDropZone(QFrame):
    """Obsidian drag-and-drop & click-to-select image preview zone."""
    file_selected = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(162)
        self._set_idle_style()

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(6)
        lay.setAlignment(Qt.AlignCenter)

        self.lbl_preview = QLabel("📸")
        self.lbl_preview.setAlignment(Qt.AlignCenter)
        self.lbl_preview.setStyleSheet("font-size: 30px; background: transparent; border: none;")

        self.lbl_title = QLabel("Ekran Görüntüsünü Buraya Sürükleyin veya Ctrl+V ile Yapıştırın")
        self.lbl_title.setAlignment(Qt.AlignCenter)
        self.lbl_title.setStyleSheet("color: #E2E8F0; font-size: 13px; font-weight: 700; background: transparent; border: none;")

        self.lbl_sub = QLabel("Midas, İşCep, Garanti, Ziraat Yatırım, Yapı Kredi, Excel ekran görüntüleri • Tıklayarak dosya seçebilirsiniz")
        self.lbl_sub.setAlignment(Qt.AlignCenter)
        self.lbl_sub.setWordWrap(True)
        self.lbl_sub.setStyleSheet("color: #64748B; font-size: 11px; background: transparent; border: none;")

        lay.addWidget(self.lbl_preview)
        lay.addWidget(self.lbl_title)
        lay.addWidget(self.lbl_sub)

    def _set_idle_style(self):
        self.setStyleSheet(
            f"""
            ScreenshotDropZone {{
                background-color: {BG_CANVAS};
                border: 1.5px dashed rgba(56, 189, 248, 0.35);
                border-radius: 10px;
            }}
            ScreenshotDropZone:hover {{
                background-color: #101622;
                border: 1.5px dashed #38BDF8;
            }}
            """
        )

    def _set_drag_style(self):
        self.setStyleSheet(
            "ScreenshotDropZone { background-color: rgba(14, 165, 233, 0.12); border: 2px dashed #38BDF8; border-radius: 10px; }"
        )

    def set_image_preview(self, file_path: str):
        pix = QPixmap(file_path)
        if not pix.isNull():
            scaled = pix.scaled(520, 112, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.lbl_preview.setPixmap(scaled)
            self.lbl_title.setText(f"🖼  {os.path.basename(file_path)}")
            self.lbl_sub.setText("Yeni görsel için tekrar Ctrl+V yapabilir veya tıklayarak değiştirebilirsiniz")
        else:
            self.lbl_preview.setText("⚠")
            self.lbl_title.setText("Görsel önizlenemedi")

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            path, _ = QFileDialog.getOpenFileName(
                self, "Portföy Ekran Görüntüsü Seç", "", "Görsel Dosyaları (*.png *.jpg *.jpeg *.webp *.bmp)"
            )
            if path:
                self.file_selected.emit(path)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.toLocalFile().lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".bmp")):
                    self._set_drag_style()
                    event.acceptProposedAction()
                    return
        event.ignore()

    def dragLeaveEvent(self, event):
        self._set_idle_style()

    def dropEvent(self, event):
        self._set_idle_style()
        for url in event.mimeData().urls():
            path = url.toLocalFile()
            if path.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".bmp")):
                self.file_selected.emit(path)
                event.acceptProposedAction()
                return


class ScreenshotImportDialog(FramelessDialogBase):
    """Frameless institutional AI OCR dialog for importing BIST stocks & FX/Gold holdings from screenshots."""

    def __init__(self, engine, parent=None):
        super().__init__(parent=parent, width=900, height=670, fixed=False)
        self.engine = engine
        self.current_image_path = None
        self.import_mode = "replace"
        self.imported_stats = None
        self._temp_files: list = []

        self.setWindowTitle("Plutus — Görselden Portföy Aktar (AI OCR)")
        self.body_layout.addLayout(
            self._build_header(
                "📸  GÖRSELDEN PORTFÖY AKTAR (AI OCR)",
                subtitle="Portföy veya alım dekontu ekran görüntünüzü Ctrl+V ile yapıştırın; hisseler, lotlar ve maliyetler otomatik çıkarılsın.",
            )
        )

        # Inline API Key Banner
        self.api_banner = QFrame()
        self.api_banner.setStyleSheet(
            "QFrame { background-color: rgba(245, 158, 11, 0.12); border: 1px solid rgba(245, 158, 11, 0.40); border-radius: 8px; }"
        )
        ab_lay = QHBoxLayout(self.api_banner)
        ab_lay.setContentsMargins(12, 8, 12, 8)
        lbl_ab = QLabel("⚠  Görsel okuma için Google Gemini API anahtarı gerekli. Anahtarınızı buraya kaydedebilirsiniz:")
        lbl_ab.setStyleSheet("color: #FBBF24; font-size: 11px; font-weight: 600; background: transparent; border: none;")
        self.inp_inline_key = QLineEdit()
        self.inp_inline_key.setPlaceholderText("Gemini API Key yapıştırın...")
        self.inp_inline_key.setEchoMode(QLineEdit.Password)
        self.inp_inline_key.setFixedWidth(210)
        self.inp_inline_key.setStyleSheet(
            f"QLineEdit {{ background: {BG_CANVAS}; color: #F8FAFC; border: 1px solid rgba(255,255,255,0.12); border-radius: 6px; padding: 4px 8px; font-size: 11px; }}"
        )
        btn_save_key = QPushButton("🔑 Kaydet")
        btn_save_key.setCursor(Qt.PointingHandCursor)
        btn_save_key.setStyleSheet(
            "QPushButton { background: #F59E0B; color: #0B0E14; border: none; border-radius: 6px; padding: 5px 12px; font-size: 11px; font-weight: 800; } "
            "QPushButton:hover { background: #FBBF24; }"
        )
        btn_save_key.clicked.connect(self._save_inline_api_key)
        ab_lay.addWidget(lbl_ab, 1)
        ab_lay.addWidget(self.inp_inline_key)
        ab_lay.addWidget(btn_save_key)
        self.body_layout.addWidget(self.api_banner)
        self._refresh_api_banner()

        # Drop Zone
        self.drop_zone = ScreenshotDropZone(self)
        self.drop_zone.file_selected.connect(self._on_image_loaded)
        self.body_layout.addWidget(self.drop_zone)

        # Action Row
        action_row = QHBoxLayout()
        action_row.setSpacing(8)
        secondary_qss = (
            f"QPushButton {{ background: {BG_ELEVATED}; color: #E2E8F0; border: 1px solid rgba(255,255,255,0.10); "
            "border-radius: 7px; padding: 7px 14px; font-size: 12px; font-weight: 700; } "
            "QPushButton:hover { background: #1E293B; border-color: #38BDF8; color: #38BDF8; }"
        )
        self.btn_paste = QPushButton("📋 Panodan Yapıştır (Ctrl+V)")
        self.btn_paste.setCursor(Qt.PointingHandCursor)
        self.btn_paste.setStyleSheet(secondary_qss)
        self.btn_paste.clicked.connect(self._paste_from_clipboard)

        self.btn_browse = QPushButton("📁 Dosyadan Seç")
        self.btn_browse.setCursor(Qt.PointingHandCursor)
        self.btn_browse.setStyleSheet(secondary_qss)
        self.btn_browse.clicked.connect(self._browse_file)

        self.btn_analyze = QPushButton("✨ GÖRSELİ ANALİZ ET")
        self.btn_analyze.setCursor(Qt.PointingHandCursor)
        self.btn_analyze.setEnabled(False)
        self.btn_analyze.setStyleSheet(PRIMARY_BTN_QSS)
        self.btn_analyze.clicked.connect(self._start_ocr_analysis)

        action_row.addWidget(self.btn_paste)
        action_row.addWidget(self.btn_browse)
        action_row.addStretch()
        action_row.addWidget(self.btn_analyze)
        self.body_layout.addLayout(action_row)

        # Mode Row
        mode_row = QHBoxLayout()
        mode_row.setSpacing(8)
        lbl_mode = QLabel("Aktarım Modu:")
        lbl_mode.setStyleSheet("color: #94A3B8; font-size: 12px; font-weight: 700; background: transparent; border: none;")

        self.btn_mode_replace = QPushButton("🔄 Portföy Özeti (Lot & Maliyeti Güncelle)")
        self.btn_mode_merge = QPushButton("➕ Yeni Alım (Ağırlıklı Ortalama Hesapla)")
        for b, m in ((self.btn_mode_replace, "replace"), (self.btn_mode_merge, "merge")):
            b.setCursor(Qt.PointingHandCursor)
            b.setFixedHeight(30)
            b.clicked.connect(lambda _, mode=m: self._set_import_mode(mode))

        btn_add_row = QPushButton("+ Satır Ekle")
        btn_add_row.setCursor(Qt.PointingHandCursor)
        btn_add_row.setFixedHeight(30)
        btn_add_row.setStyleSheet(
            f"QPushButton {{ background: {BG_ELEVATED}; color: #94A3B8; border: 1px solid rgba(255,255,255,0.08); "
            "border-radius: 6px; padding: 0 10px; font-size: 11px; font-weight: 700; } "
            "QPushButton:hover { color: #F8FAFC; border-color: #38BDF8; }"
        )
        btn_add_row.clicked.connect(self._add_blank_row)

        mode_row.addWidget(lbl_mode)
        mode_row.addWidget(self.btn_mode_replace)
        mode_row.addWidget(self.btn_mode_merge)
        mode_row.addStretch()
        mode_row.addWidget(btn_add_row)
        self.body_layout.addLayout(mode_row)
        self._update_mode_styles()

        # Preview Table
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels([
            "Aktar", "Tür", "Sembol / Varlık", "Miktar (Lot / Adet)", "Ort. Maliyet (TL)", "Mevcut Durum"
        ])
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        hv = self.table.horizontalHeader()
        hv.setSectionResizeMode(0, QHeaderView.Fixed)
        self.table.setColumnWidth(0, 56)
        hv.setSectionResizeMode(1, QHeaderView.Fixed)
        self.table.setColumnWidth(1, 88)
        for col in (2, 3, 4, 5):
            hv.setSectionResizeMode(col, QHeaderView.Stretch)
        self.table.setStyleSheet(
            f"""
            QTableWidget {{
                background-color: {BG_CANVAS};
                color: #F8FAFC;
                border: 1px solid rgba(255, 255, 255, 0.08);
                border-radius: 10px;
                font-family: {MONO_FONT};
                font-size: 12px;
                outline: none;
            }}
            QTableWidget::item {{ padding: 6px 10px; border-bottom: 1px solid rgba(255, 255, 255, 0.05); }}
            QTableWidget::item:selected {{ background-color: rgba(14, 165, 233, 0.16); color: #F8FAFC; }}
            QHeaderView::section {{
                background-color: {BG_ELEVATED};
                color: #38BDF8;
                padding: 8px 10px;
                border: none;
                border-bottom: 1px solid rgba(255, 255, 255, 0.08);
                font-family: 'Segoe UI', sans-serif;
                font-size: 11px;
                font-weight: 800;
            }}
            {SCROLLBAR_QSS}
            """
        )
        self.body_layout.addWidget(self.table, 1)

        # Footer
        footer = QHBoxLayout()
        footer.setSpacing(10)
        self.lbl_status = QLabel("Hazır: Ekran görüntüsü yapıştırın (Ctrl+V) veya sürükleyip bırakın.")
        self.lbl_status.setStyleSheet("color: #94A3B8; font-size: 12px; background: transparent; border: none;")

        btn_cancel = QPushButton("İptal")
        btn_cancel.setCursor(Qt.PointingHandCursor)
        btn_cancel.setFixedHeight(38)
        btn_cancel.setStyleSheet(GHOST_BTN_QSS)
        btn_cancel.clicked.connect(self.reject)

        self.btn_apply = QPushButton("✅ SEÇİLENLERİ PORTFÖYE AKTAR")
        self.btn_apply.setCursor(Qt.PointingHandCursor)
        self.btn_apply.setFixedHeight(38)
        self.btn_apply.setEnabled(False)
        self.btn_apply.setStyleSheet(EMERALD_BTN_QSS)
        self.btn_apply.clicked.connect(self._apply_selected_to_portfolio)

        footer.addWidget(self.lbl_status, 1)
        footer.addWidget(btn_cancel)
        footer.addWidget(self.btn_apply)
        self.body_layout.addLayout(footer)

        self._paste_shortcut = QShortcut(QKeySequence.Paste, self)
        self._paste_shortcut.activated.connect(self._paste_from_clipboard)
        self.center_on_parent()

    def _refresh_api_banner(self):
        self.api_banner.setVisible(not bool(get_gemini_api_key()))

    def _save_inline_api_key(self):
        key = self.inp_inline_key.text().strip()
        if not key:
            return
        save_gemini_api_key(key)
        self.inp_inline_key.clear()
        self._refresh_api_banner()
        self.lbl_status.setText("✅ Gemini API anahtarı kaydedildi. Artık görseli analiz edebilirsiniz.")
        self.lbl_status.setStyleSheet("color: #10B981; font-size: 12px; font-weight: 600; background: transparent; border: none;")
        if self.current_image_path:
            self._start_ocr_analysis()

    def _set_import_mode(self, mode: str):
        self.import_mode = mode
        self._update_mode_styles()

    def _update_mode_styles(self):
        active_qss = (
            "QPushButton { background: rgba(14, 165, 233, 0.20); color: #38BDF8; border: 1px solid #38BDF8; "
            "border-radius: 6px; padding: 0 12px; font-size: 11px; font-weight: 800; }"
        )
        idle_qss = (
            f"QPushButton {{ background: {BG_CANVAS}; color: #94A3B8; border: 1px solid rgba(255,255,255,0.08); "
            "border-radius: 6px; padding: 0 12px; font-size: 11px; font-weight: 600; } "
            f"QPushButton:hover {{ background: {BG_ELEVATED}; color: #F8FAFC; }}"
        )
        self.btn_mode_replace.setStyleSheet(active_qss if self.import_mode == "replace" else idle_qss)
        self.btn_mode_merge.setStyleSheet(active_qss if self.import_mode == "merge" else idle_qss)

    def _browse_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Portföy Ekran Görüntüsü Seç", "", "Görsel Dosyaları (*.png *.jpg *.jpeg *.webp *.bmp)"
        )
        if path:
            self._on_image_loaded(path)

    def _paste_from_clipboard(self):
        clipboard = QApplication.clipboard()
        mime = clipboard.mimeData()
        if mime.hasImage():
            image = clipboard.image()
            if not image.isNull():
                temp_dir = os.path.join(APP_DATA_DIR, "temp")
                os.makedirs(temp_dir, exist_ok=True)
                file_path = os.path.join(temp_dir, f"ocr_paste_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.png")
                if image.save(file_path, "PNG"):
                    self._temp_files.append(file_path)
                    self._on_image_loaded(file_path)
                    return
        if mime.hasUrls():
            for url in mime.urls():
                local = url.toLocalFile()
                if local.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".bmp")):
                    self._on_image_loaded(local)
                    return
        focused = QApplication.focusWidget()
        if isinstance(focused, QLineEdit) and mime.hasText():
            focused.paste()
            return
        self.lbl_status.setText("⚠ Panoda ekran görüntüsü bulunamadı. Önce Win+Shift+S ile ekran görüntüsü alın.")
        self.lbl_status.setStyleSheet("color: #FBBF24; font-size: 12px; font-weight: 600; background: transparent; border: none;")

    def _on_image_loaded(self, file_path: str):
        self.current_image_path = file_path
        self.drop_zone.set_image_preview(file_path)
        self.btn_analyze.setEnabled(True)
        if get_gemini_api_key():
            self._start_ocr_analysis()
        else:
            self._refresh_api_banner()
            self.lbl_status.setText("Görsel yüklendi. Analiz için yukarıdan Gemini API anahtarınızı kaydedin.")
            self.lbl_status.setStyleSheet("color: #FBBF24; font-size: 12px; background: transparent; border: none;")

    def _start_ocr_analysis(self):
        if not self.current_image_path or self.worker_manager.has_running(PortfolioOCRWorker):
            return
        api_key = get_gemini_api_key()
        if not api_key:
            self._refresh_api_banner()
            self.lbl_status.setText("⚠ Analiz için önce Gemini API anahtarınızı kaydedin.")
            self.lbl_status.setStyleSheet("color: #FBBF24; font-size: 12px; font-weight: 600; background: transparent; border: none;")
            return

        self.btn_analyze.setEnabled(False)
        self.btn_analyze.setText("⏳ Analiz Ediliyor...")
        self.btn_apply.setEnabled(False)
        self.lbl_status.setText("🤖 Plutus Vision ekran görüntüsündeki hisseleri, lotları ve maliyetleri okuyor...")
        self.lbl_status.setStyleSheet("color: #38BDF8; font-size: 12px; font-weight: 600; background: transparent; border: none;")

        w = PortfolioOCRWorker(self.engine, self.current_image_path, api_key, self)
        w.result_ready.connect(self._on_ocr_finished)
        self.worker_manager.start(w)

    def _on_ocr_finished(self, result: dict):
        self.btn_analyze.setEnabled(True)
        self.btn_analyze.setText("✨ GÖRSELİ TEKRAR ANALİZ ET")

        if result.get("status") != "success":
            self.lbl_status.setText(f"❌ {result.get('message', 'Bilinmeyen hata.')}")
            self.lbl_status.setStyleSheet("color: #EF4444; font-size: 12px; font-weight: 600; background: transparent; border: none;")
            return

        stocks = result.get("stocks", [])
        assets = result.get("assets", [])
        notes = result.get("notes", "")
        self._populate_preview_table(stocks, assets)

        if len(stocks) + len(assets) == 0:
            self.lbl_status.setText("⚠ Görselde okunabilir hisse veya varlık tespit edilemedi.")
            self.lbl_status.setStyleSheet("color: #FBBF24; font-size: 12px; font-weight: 600; background: transparent; border: none;")
            self.btn_apply.setEnabled(False)
            return

        note_suffix = f"  •  {notes}" if notes else ""
        self.lbl_status.setText(
            f"✅ {len(stocks)} hisse ve {len(assets)} varlık bulundu. Hücrelere çift tıklayarak düzeltebilirsiniz.{note_suffix}"
        )
        self.lbl_status.setStyleSheet("color: #10B981; font-size: 12px; font-weight: 600; background: transparent; border: none;")
        self.btn_apply.setEnabled(True)

    def _populate_preview_table(self, stocks: list, assets: list):
        self.table.setRowCount(0)
        app_data = load_app_data()
        existing_port = app_data.get("portfolio", {})
        existing_assets = app_data.get("assets", {})

        for st in stocks:
            ticker = st["ticker"]
            lot = st["lot"]
            cost = st["avg_cost"]
            full_t = f"{ticker}.IS" if not ticker.endswith(".IS") else ticker
            if full_t in existing_port:
                ex = existing_port[full_t]
                ex_cost = ex["avg_cost"] if "avg_cost" in ex else ex.get("cost", 0)
                status_txt = f"Mevcut: {ex.get('lot', 0)} Lot @ {float(ex_cost):,.2f}"
                status_clr = "#FBBF24"
            else:
                status_txt = "Yeni Eklenecek"
                status_clr = "#10B981"
            self._insert_table_row("Hisse", ticker, str(lot), f"{cost:.2f}" if cost > 0 else "0.00", status_txt, status_clr)

        for ast_item in assets:
            name = ast_item["name"]
            qty = ast_item["quantity"]
            if name in existing_assets:
                status_txt = f"Mevcut: {float(existing_assets[name]):,.2f}"
                status_clr = "#FBBF24"
            else:
                status_txt = "Yeni Varlık"
                status_clr = "#10B981"
            self._insert_table_row("Varlık", name, f"{qty:.2f}", "-", status_txt, status_clr)

    def _insert_table_row(self, kind: str, symbol: str, qty_str: str, cost_str: str, status_txt: str, status_clr: str):
        row = self.table.rowCount()
        self.table.insertRow(row)
        self.table.setRowHeight(row, 34)

        chk_item = QTableWidgetItem()
        chk_item.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
        chk_item.setCheckState(Qt.Checked)
        self.table.setItem(row, 0, chk_item)

        kind_item = QTableWidgetItem(kind)
        kind_item.setForeground(QColor("#38BDF8" if kind == "Hisse" else "#FBBF24"))
        kind_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
        self.table.setItem(row, 1, kind_item)

        sym_item = QTableWidgetItem(symbol)
        sym_item.setForeground(QColor("#F8FAFC"))
        self.table.setItem(row, 2, sym_item)

        qty_item = QTableWidgetItem(qty_str)
        qty_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.table.setItem(row, 3, qty_item)

        cost_item = QTableWidgetItem(cost_str)
        cost_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        if kind == "Varlık":
            cost_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            cost_item.setForeground(QColor("#64748B"))
        self.table.setItem(row, 4, cost_item)

        st_item = QTableWidgetItem(status_txt)
        st_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
        st_item.setForeground(QColor(status_clr))
        self.table.setItem(row, 5, st_item)

    def _add_blank_row(self):
        self._insert_table_row("Hisse", "THYAO", "1", "0.00", "Manuel Satır", "#38BDF8")
        self.btn_apply.setEnabled(True)
        self.table.setCurrentCell(self.table.rowCount() - 1, 2)
        self.table.editItem(self.table.item(self.table.rowCount() - 1, 2))

    def _apply_selected_to_portfolio(self):
        if not self.engine:
            return
        imported_stocks = []
        imported_assets = []
        for row in range(self.table.rowCount()):
            chk = self.table.item(row, 0)
            if not chk or chk.checkState() != Qt.Checked:
                continue
            kind = (self.table.item(row, 1).text() if self.table.item(row, 1) else "Hisse").strip()
            sym = (self.table.item(row, 2).text() if self.table.item(row, 2) else "").strip()
            qty_txt = (self.table.item(row, 3).text() if self.table.item(row, 3) else "0").strip()
            cost_txt = (self.table.item(row, 4).text() if self.table.item(row, 4) else "0").strip()
            if not sym:
                continue
            if kind == "Varlık":
                imported_assets.append({"name": sym, "quantity": qty_txt})
            else:
                imported_stocks.append({"ticker": sym, "lot": qty_txt, "avg_cost": cost_txt})

        if not imported_stocks and not imported_assets:
            self.lbl_status.setText("⚠ Aktarılacak geçerli ve seçili satır bulunamadı.")
            self.lbl_status.setStyleSheet("color: #FBBF24; font-size: 12px; font-weight: 600; background: transparent; border: none;")
            return

        data = load_app_data()
        updated_port, updated_assets, stats = self.engine.merge_portfolio_entries(
            data.get("portfolio", {}), data.get("assets", {}), imported_stocks, imported_assets, mode=self.import_mode
        )
        data["portfolio"] = updated_port
        data["assets"] = updated_assets
        save_app_data(data)
        self.imported_stats = stats
        self.accept()

    def _cleanup_temp_files(self):
        for p in self._temp_files:
            try:
                if os.path.exists(p):
                    os.remove(p)
            except OSError:
                pass
        self._temp_files.clear()

    def done(self, result):
        self.worker_manager.shutdown_all()
        super().done(result)
        self._cleanup_temp_files()

