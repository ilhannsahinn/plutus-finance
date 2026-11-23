# -*- coding: utf-8 -*-
"""
Layer 3 AI Vision Screenshot Portfolio Importer — Bento Pro 2-Panel AI Studio.
Features:
- Side-by-side 2-panel studio: Left Upload Dropzone + Mode Cards + AI Scan CTA | Right Live Editable Ledger
- Pure QPainter vector icon badges (zero Windows emojis), zero QGraphicsDropShadowEffect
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
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ui.config import APP_DATA_DIR, get_gemini_api_key, load_app_data, save_app_data, save_gemini_api_key
from ui.portfolio_widgets import VectorIconBadge
from ui.theme import (
    ACCENT_CYAN,
    ACCENT_EMERALD,
    ACCENT_GOLD,
    BG_CANVAS,
    BG_ELEVATED,
    GHOST_BTN_QSS,
    MONO_FONT,
    SANS_FONT,
    SCROLLBAR_QSS,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)
from ui.widgets import FramelessDialogBase
from ui.workers import PortfolioOCRWorker


class ScreenshotDropZone(QFrame):
    """Obsidian violet-cyan drag-and-drop & click-to-select image preview zone (zero emojis)."""
    file_selected = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(210)
        self._set_idle_style()

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 18, 16, 16)
        lay.setSpacing(8)
        lay.setAlignment(Qt.AlignCenter)

        self.icon_badge = VectorIconBadge(
            "image",
            size=44,
            icon_color="#C4B5FD",
            bg_color="rgba(139, 92, 246, 0.16)",
            border_color="rgba(167, 139, 250, 0.36)",
            radius=12,
            parent=self,
        )
        self.lbl_preview = QLabel("")
        self.lbl_preview.setAlignment(Qt.AlignCenter)
        self.lbl_preview.setVisible(False)
        self.lbl_preview.setStyleSheet("background: transparent; border: none;")

        self.lbl_title = QLabel("Sürükleyin veya Ctrl+V ile Yapıştırın")
        self.lbl_title.setAlignment(Qt.AlignCenter)
        self.lbl_title.setWordWrap(True)
        self.lbl_title.setStyleSheet(
            f"color: {TEXT_PRIMARY}; font-size: 13px; font-weight: 800; font-family: {SANS_FONT}; "
            "background: transparent; border: none;"
        )

        self.lbl_sub = QLabel("Akbank • Midas • İşCep • Garanti • Ziraat • Excel")
        self.lbl_sub.setAlignment(Qt.AlignCenter)
        self.lbl_sub.setWordWrap(True)
        self.lbl_sub.setStyleSheet(
            f"color: {TEXT_MUTED}; font-size: 10.5px; font-family: {SANS_FONT}; "
            "background: transparent; border: none;"
        )

        lay.addWidget(self.icon_badge, 0, Qt.AlignCenter)
        lay.addWidget(self.lbl_preview, 0, Qt.AlignCenter)
        lay.addWidget(self.lbl_title)
        lay.addWidget(self.lbl_sub)

    def _set_idle_style(self):
        self.setStyleSheet(
            """
            ScreenshotDropZone {
                background-color: #0E1320;
                border: 1.5px dashed rgba(139, 92, 246, 0.45);
                border-radius: 13px;
            }
            ScreenshotDropZone:hover {
                background-color: #13192B;
                border: 1.5px dashed #38BDF8;
            }
            """
        )

    def _set_drag_style(self):
        self.setStyleSheet(
            "ScreenshotDropZone { background-color: rgba(139, 92, 246, 0.14); border: 2px dashed #A78BFA; border-radius: 13px; }"
        )

    def set_image_preview(self, file_path: str):
        pix = QPixmap(file_path)
        if not pix.isNull():
            scaled = pix.scaled(290, 128, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.icon_badge.setVisible(False)
            self.lbl_preview.setPixmap(scaled)
            self.lbl_preview.setVisible(True)
            self.lbl_title.setText(os.path.basename(file_path))
            self.lbl_sub.setText("Değiştirmek için tıklayın veya tekrar Ctrl+V yapın")
        else:
            self.icon_badge.setVisible(True)
            self.lbl_preview.setVisible(False)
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
    """Bento Pro 2-Panel AI Studio for importing BIST stocks & FX/Gold holdings from screenshots."""

    _BENTO_PANEL_QSS = (
        "QFrame#OcrBento { "
        "background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #141A27, stop:1 #101520); "
        "border: 1px solid rgba(255, 255, 255, 0.08); "
        "border-top: 1px solid rgba(255, 255, 255, 0.14); "
        "border-radius: 13px; }"
    )

    def __init__(self, engine, parent=None):
        super().__init__(parent=parent, width=1020, height=660, fixed=False)
        self.setMinimumSize(880, 580)
        self.engine = engine
        self.current_image_path = None
        self.import_mode = "replace"
        self.imported_stats = None
        self._temp_files: list = []

        self.setWindowTitle("Plutus — AI Portföy Aktarım Stüdyosu")
        self.shell.setStyleSheet(
            "QFrame#DialogShell { "
            "background-color: #0E131D; "
            "border: 1px solid rgba(255, 255, 255, 0.11); "
            "border-top: 1px solid rgba(167, 139, 250, 0.35); "
            "border-radius: 16px; }"
        )
        self.body_layout.setContentsMargins(22, 18, 22, 18)
        self.body_layout.setSpacing(14)

        # ── Studio Header ──
        hdr = QHBoxLayout()
        hdr.setSpacing(12)
        hdr.addWidget(
            VectorIconBadge(
                "camera",
                size=38,
                icon_color="#C4B5FD",
                bg_color="rgba(139, 92, 246, 0.16)",
                border_color="rgba(167, 139, 250, 0.36)",
                radius=11,
                parent=self.shell,
            )
        )
        t_box = QVBoxLayout()
        t_box.setSpacing(2)
        t_row = QHBoxLayout()
        t_row.setSpacing(9)
        lbl_t = QLabel("AI Portföy Aktarım Stüdyosu")
        lbl_t.setStyleSheet(
            f"color: {TEXT_PRIMARY}; font-size: 16.5px; font-weight: 800; font-family: {SANS_FONT}; "
            "background: transparent; border: none;"
        )
        pill_ai = QLabel("Gemini Vision")
        pill_ai.setStyleSheet(
            "background: rgba(139, 92, 246, 0.18); color: #C4B5FD; "
            "border: 1px solid rgba(167, 139, 250, 0.34); border-radius: 6px; "
            f"padding: 2px 9px; font-size: 10px; font-weight: 800; font-family: {SANS_FONT};"
        )
        t_row.addWidget(lbl_t)
        t_row.addWidget(pill_ai, 0, Qt.AlignVCenter)
        t_row.addStretch()

        lbl_sub = QLabel("Portföy veya alım dekontu ekran görüntüsünü yapıştırın; hisseler, lotlar ve maliyetler otomatik çıkarılsın.")
        lbl_sub.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 11px; font-family: {SANS_FONT}; background: transparent; border: none;")
        t_box.addLayout(t_row)
        t_box.addWidget(lbl_sub)
        hdr.addLayout(t_box, 1)

        self.lbl_step = QLabel("Adım 1/2")
        self.lbl_step.setFixedHeight(26)
        self.lbl_step.setAlignment(Qt.AlignCenter)
        self.lbl_step.setStyleSheet(
            f"color: {TEXT_SECONDARY}; font-size: 11px; font-weight: 700; font-family: {MONO_FONT}; "
            "background: rgba(255,255,255,0.05); border: 1px solid rgba(255,255,255,0.09); "
            "border-radius: 7px; padding: 0 11px;"
        )
        btn_close = QPushButton("✕")
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setFocusPolicy(Qt.NoFocus)
        btn_close.setFixedSize(32, 32)
        btn_close.setStyleSheet(
            "QPushButton { background: transparent; color: #64748B; font-size: 14px; font-weight: bold; border: none; border-radius: 7px; } "
            "QPushButton:hover { background: #EF4444; color: white; }"
        )
        btn_close.clicked.connect(self.reject)
        hdr.addWidget(self.lbl_step, 0, Qt.AlignVCenter)
        hdr.addWidget(btn_close, 0, Qt.AlignVCenter)
        self.body_layout.addLayout(hdr)

        # ── Inline API Key Banner (only visible when key missing) ──
        self.api_banner = QFrame()
        self.api_banner.setStyleSheet(
            "QFrame { background-color: rgba(245, 158, 11, 0.11); border: 1px solid rgba(245, 158, 11, 0.36); border-radius: 10px; }"
        )
        ab_lay = QHBoxLayout(self.api_banner)
        ab_lay.setContentsMargins(12, 8, 12, 8)
        ab_lay.setSpacing(10)
        ab_lay.addWidget(
            VectorIconBadge(
                "key",
                size=28,
                icon_color="#FBBF24",
                bg_color="rgba(245, 158, 11, 0.16)",
                border_color="rgba(245, 158, 11, 0.36)",
                radius=7,
                pen_width=1.7,
                parent=self.api_banner,
            )
        )
        lbl_ab = QLabel("Görsel okuma için Google Gemini API anahtarı gerekli. Anahtarınızı buradan kaydedebilirsiniz:")
        lbl_ab.setStyleSheet(f"color: #FBBF24; font-size: 11.5px; font-weight: 600; font-family: {SANS_FONT}; background: transparent; border: none;")
        self.inp_inline_key = QLineEdit()
        self.inp_inline_key.setPlaceholderText("Gemini API Key yapıştırın...")
        self.inp_inline_key.setEchoMode(QLineEdit.Password)
        self.inp_inline_key.setFixedWidth(220)
        self.inp_inline_key.setStyleSheet(
            f"QLineEdit {{ background: {BG_CANVAS}; color: #F8FAFC; border: 1px solid rgba(255,255,255,0.12); border-radius: 7px; padding: 5px 9px; font-size: 11px; }}"
        )
        btn_save_key = QPushButton("Kaydet")
        btn_save_key.setCursor(Qt.PointingHandCursor)
        btn_save_key.setFocusPolicy(Qt.NoFocus)
        btn_save_key.setStyleSheet(
            "QPushButton { background: #F59E0B; color: #0B0E14; border: none; border-radius: 7px; padding: 6px 14px; font-size: 11px; font-weight: 800; } "
            "QPushButton:hover { background: #FBBF24; }"
        )
        btn_save_key.clicked.connect(self._save_inline_api_key)
        ab_lay.addWidget(lbl_ab, 1)
        ab_lay.addWidget(self.inp_inline_key)
        ab_lay.addWidget(btn_save_key)
        self.body_layout.addWidget(self.api_banner)
        self._refresh_api_banner()

        # ── Main 2-Panel Split Studio ──
        split = QHBoxLayout()
        split.setSpacing(14)

        # LEFT PANEL: Upload Dropzone + Quick Paste/Browse + Mode Card + Gradient AI Scan CTA
        left_col = QVBoxLayout()
        left_col.setSpacing(10)

        self.drop_zone = ScreenshotDropZone(self)
        self.drop_zone.file_selected.connect(self._on_image_loaded)
        left_col.addWidget(self.drop_zone, 1)

        src_btns = QHBoxLayout()
        src_btns.setSpacing(8)
        sec_qss = (
            "QPushButton { background: rgba(255,255,255,0.04); color: #CBD5E1; "
            "border: 1px solid rgba(255,255,255,0.10); border-radius: 8px; padding: 0 12px; "
            f"font-size: 11.5px; font-weight: 700; font-family: {SANS_FONT}; }} "
            "QPushButton:hover { background: #1A2334; border-color: rgba(56,189,248,0.45); color: #FFFFFF; }"
        )
        self.btn_paste = QPushButton("Panodan Yapıştır (Ctrl+V)")
        self.btn_paste.setFixedHeight(34)
        self.btn_paste.setCursor(Qt.PointingHandCursor)
        self.btn_paste.setFocusPolicy(Qt.NoFocus)
        self.btn_paste.setStyleSheet(sec_qss)
        self.btn_paste.clicked.connect(self._paste_from_clipboard)

        self.btn_browse = QPushButton("Dosya Seç")
        self.btn_browse.setFixedHeight(34)
        self.btn_browse.setCursor(Qt.PointingHandCursor)
        self.btn_browse.setFocusPolicy(Qt.NoFocus)
        self.btn_browse.setStyleSheet(sec_qss)
        self.btn_browse.clicked.connect(self._browse_file)

        src_btns.addWidget(self.btn_paste, 3)
        src_btns.addWidget(self.btn_browse, 2)
        left_col.addLayout(src_btns)

        # Mode Bento Card
        mode_card = QFrame()
        mode_card.setObjectName("OcrBento")
        mode_card.setStyleSheet(self._BENTO_PANEL_QSS)
        mc_lay = QVBoxLayout(mode_card)
        mc_lay.setContentsMargins(12, 11, 12, 11)
        mc_lay.setSpacing(6)

        lbl_m = QLabel("AKTARIM MODU")
        lbl_m.setStyleSheet(
            f"color: {TEXT_MUTED}; font-size: 9.5px; font-weight: 800; letter-spacing: 1.1px; "
            f"font-family: {SANS_FONT}; background: transparent; border: none;"
        )
        mc_lay.addWidget(lbl_m)

        self.btn_mode_replace = QPushButton("●  Portföy Özeti (Lot & Maliyet Güncelle)")
        self.btn_mode_merge = QPushButton("○  Yeni Alım (Ağırlıklı Ortalama Hesapla)")
        for b, m in ((self.btn_mode_replace, "replace"), (self.btn_mode_merge, "merge")):
            b.setCursor(Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.NoFocus)
            b.setFixedHeight(34)
            b.clicked.connect(lambda _, mode=m: self._set_import_mode(mode))
            mc_lay.addWidget(b)
        left_col.addWidget(mode_card)

        self.btn_analyze = QPushButton("✦  Görseli AI ile Tara")
        self.btn_analyze.setFixedHeight(40)
        self.btn_analyze.setCursor(Qt.PointingHandCursor)
        self.btn_analyze.setFocusPolicy(Qt.NoFocus)
        self.btn_analyze.setEnabled(False)
        self.btn_analyze.setStyleSheet(
            "QPushButton { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0EA5E9, stop:1 #7C3AED); "
            "color: #FFFFFF; border: 1px solid rgba(167, 139, 250, 0.48); border-radius: 10px; "
            f"font-size: 12.5px; font-weight: 800; font-family: {SANS_FONT}; }} "
            "QPushButton:hover { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #38BDF8, stop:1 #8B5CF6); } "
            "QPushButton:disabled { background: #1A2232; color: #475569; border-color: rgba(255,255,255,0.06); }"
        )
        self.btn_analyze.clicked.connect(self._start_ocr_analysis)
        left_col.addWidget(self.btn_analyze)

        left_wrap = QWidget()
        left_wrap.setStyleSheet("background: transparent;")
        left_wrap.setFixedWidth(348)
        left_wrap.setLayout(left_col)
        split.addWidget(left_wrap)

        # RIGHT PANEL: Live Extracted Records Bento Card
        right_card = QFrame()
        right_card.setObjectName("OcrBento")
        right_card.setStyleSheet(self._BENTO_PANEL_QSS)
        rc_lay = QVBoxLayout(right_card)
        rc_lay.setContentsMargins(16, 14, 16, 14)
        rc_lay.setSpacing(10)

        rc_hdr = QHBoxLayout()
        rc_hdr.setSpacing(8)
        lbl_det = QLabel("TESPİT EDİLEN KAYITLAR")
        lbl_det.setStyleSheet(
            f"color: {TEXT_SECONDARY}; font-size: 10px; font-weight: 800; letter-spacing: 1.1px; "
            f"font-family: {SANS_FONT}; background: transparent; border: none;"
        )
        self.lbl_ready_pill = QLabel("0 Hazır")
        self.lbl_ready_pill.setFixedHeight(22)
        self.lbl_ready_pill.setAlignment(Qt.AlignCenter)
        self.lbl_ready_pill.setStyleSheet(
            "background: rgba(16, 185, 129, 0.14); color: #34D399; border: 1px solid rgba(16, 185, 129, 0.30); "
            f"border-radius: 11px; padding: 0 9px; font-size: 10px; font-weight: 800; font-family: {MONO_FONT};"
        )
        btn_add_row = QPushButton("+ Satır Ekle")
        btn_add_row.setCursor(Qt.PointingHandCursor)
        btn_add_row.setFocusPolicy(Qt.NoFocus)
        btn_add_row.setFixedHeight(28)
        btn_add_row.setStyleSheet(
            f"QPushButton {{ background: {BG_CANVAS}; color: #94A3B8; border: 1px solid rgba(255,255,255,0.09); "
            f"border-radius: 7px; padding: 0 11px; font-size: 11px; font-weight: 700; font-family: {SANS_FONT}; }} "
            "QPushButton:hover { color: #F8FAFC; border-color: #38BDF8; }"
        )
        btn_add_row.clicked.connect(self._add_blank_row)

        rc_hdr.addWidget(lbl_det)
        rc_hdr.addWidget(self.lbl_ready_pill)
        rc_hdr.addStretch()
        rc_hdr.addWidget(btn_add_row)
        rc_lay.addLayout(rc_hdr)

        # Stacked Empty State <-> Editable Table
        self.right_stack = QStackedWidget()
        self.right_stack.setStyleSheet("background: transparent;")

        empty_w = QFrame()
        empty_w.setStyleSheet(
            f"QFrame {{ background: {BG_CANVAS}; border: 1px solid rgba(255,255,255,0.06); border-radius: 10px; }}"
        )
        ew_lay = QVBoxLayout(empty_w)
        ew_lay.setAlignment(Qt.AlignCenter)
        ew_lay.setSpacing(8)
        ew_lay.addWidget(
            VectorIconBadge(
                "ai",
                size=42,
                icon_color="#64748B",
                bg_color="rgba(255, 255, 255, 0.04)",
                border_color="rgba(255, 255, 255, 0.09)",
                radius=12,
                parent=empty_w,
            ),
            0,
            Qt.AlignCenter,
        )
        l_e1 = QLabel("Henüz analiz edilen kayıt yok")
        l_e1.setAlignment(Qt.AlignCenter)
        l_e1.setStyleSheet(f"color: {TEXT_SECONDARY}; font-size: 13px; font-weight: 700; background: transparent; border: none;")
        l_e2 = QLabel("Soldan ekran görüntüsü yüklediğinizde tespit edilen hisseler, lotlar ve\nmaliyetler burada düzenlenebilir olarak listelenir.")
        l_e2.setAlignment(Qt.AlignCenter)
        l_e2.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 11px; background: transparent; border: none;")
        ew_lay.addWidget(l_e1)
        ew_lay.addWidget(l_e2)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels([
            "Aktar", "Tür", "Sembol / Varlık", "Miktar", "Ort. Maliyet", "Durum"
        ])
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        hv = self.table.horizontalHeader()
        hv.setSectionResizeMode(0, QHeaderView.Fixed)
        self.table.setColumnWidth(0, 48)
        hv.setSectionResizeMode(1, QHeaderView.Fixed)
        self.table.setColumnWidth(1, 66)
        hv.setSectionResizeMode(2, QHeaderView.Stretch)
        hv.setSectionResizeMode(3, QHeaderView.Fixed)
        self.table.setColumnWidth(3, 78)
        hv.setSectionResizeMode(4, QHeaderView.Fixed)
        self.table.setColumnWidth(4, 102)
        hv.setSectionResizeMode(5, QHeaderView.Stretch)
        self.table.setStyleSheet(
            f"""
            QTableWidget {{
                background-color: {BG_CANVAS};
                color: #F8FAFC;
                border: 1px solid rgba(255, 255, 255, 0.07);
                border-radius: 10px;
                font-family: {MONO_FONT};
                font-size: 12px;
                outline: none;
            }}
            QTableWidget::item {{ padding: 6px 8px; border-bottom: 1px solid rgba(255, 255, 255, 0.05); }}
            QTableWidget::item:selected {{ background-color: rgba(56, 189, 248, 0.14); color: #F8FAFC; }}
            QHeaderView::section {{
                background-color: #121722;
                color: #94A3B8;
                padding: 8px 8px;
                border: none;
                border-bottom: 1px solid rgba(255, 255, 255, 0.08);
                font-family: 'Segoe UI', sans-serif;
                font-size: 10.5px;
                font-weight: 800;
            }}
            {SCROLLBAR_QSS}
            """
        )
        self.table.itemChanged.connect(self._update_ready_badge)

        self.right_stack.addWidget(empty_w)
        self.right_stack.addWidget(self.table)
        self.right_stack.setCurrentIndex(0)
        rc_lay.addWidget(self.right_stack, 1)

        # Right Panel Footer Bar
        r_foot = QHBoxLayout()
        r_foot.setSpacing(10)
        self.lbl_status = QLabel("Hazır: Ekran görüntüsü yapıştırın (Ctrl+V) veya sürükleyip bırakın.")
        self.lbl_status.setWordWrap(True)
        self.lbl_status.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 11.5px; font-family: {SANS_FONT}; background: transparent; border: none;")

        btn_cancel = QPushButton("İptal")
        btn_cancel.setCursor(Qt.PointingHandCursor)
        btn_cancel.setFocusPolicy(Qt.NoFocus)
        btn_cancel.setFixedHeight(36)
        btn_cancel.setStyleSheet(GHOST_BTN_QSS)
        btn_cancel.clicked.connect(self.reject)

        self.btn_apply = QPushButton("Portföye Aktar")
        self.btn_apply.setCursor(Qt.PointingHandCursor)
        self.btn_apply.setFocusPolicy(Qt.NoFocus)
        self.btn_apply.setFixedHeight(36)
        self.btn_apply.setEnabled(False)
        self.btn_apply.setStyleSheet(
            "QPushButton { background: #10B981; color: #041E15; border: none; border-radius: 9px; "
            f"padding: 0 18px; font-size: 12px; font-weight: 800; font-family: {SANS_FONT}; }} "
            "QPushButton:hover { background: #34D399; } "
            "QPushButton:disabled { background: #182328; color: #475569; }"
        )
        self.btn_apply.clicked.connect(self._apply_selected_to_portfolio)

        r_foot.addWidget(self.lbl_status, 1)
        r_foot.addWidget(btn_cancel)
        r_foot.addWidget(self.btn_apply)
        rc_lay.addLayout(r_foot)

        split.addWidget(right_card, 1)
        self.body_layout.addLayout(split, 1)

        self._update_mode_styles()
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
        self.lbl_status.setText("Gemini API anahtarı kaydedildi. Görsel analiz edilebilir.")
        self.lbl_status.setStyleSheet(f"color: {ACCENT_EMERALD}; font-size: 11.5px; font-weight: 600; background: transparent; border: none;")
        if self.current_image_path:
            self._start_ocr_analysis()

    def _set_import_mode(self, mode: str):
        self.import_mode = mode
        self._update_mode_styles()

    def _update_mode_styles(self):
        active_qss = (
            "QPushButton { background: rgba(56, 189, 248, 0.14); color: #38BDF8; "
            "border: 1px solid rgba(56, 189, 248, 0.42); border-radius: 8px; padding: 0 11px; "
            f"text-align: left; font-size: 11px; font-weight: 800; font-family: {SANS_FONT}; }}"
        )
        idle_qss = (
            "QPushButton { background: transparent; color: #94A3B8; "
            "border: 1px solid rgba(255, 255, 255, 0.06); border-radius: 8px; padding: 0 11px; "
            f"text-align: left; font-size: 11px; font-weight: 600; font-family: {SANS_FONT}; }} "
            f"QPushButton:hover {{ background: {BG_ELEVATED}; color: #F8FAFC; }}"
        )
        is_rep = self.import_mode == "replace"
        self.btn_mode_replace.setText(f"{'●' if is_rep else '○'}  Portföy Özeti (Lot && Maliyet Güncelle)")
        self.btn_mode_merge.setText(f"{'●' if not is_rep else '○'}  Yeni Alım (Ağırlıklı Ortalama Hesapla)")
        self.btn_mode_replace.setStyleSheet(active_qss if is_rep else idle_qss)
        self.btn_mode_merge.setStyleSheet(active_qss if not is_rep else idle_qss)

    def _update_ready_badge(self, _item=None):
        total = self.table.rowCount()
        checked = 0
        for r in range(total):
            chk = self.table.item(r, 0)
            if chk and chk.checkState() == Qt.Checked:
                checked += 1
        self.lbl_ready_pill.setText(f"{checked} Hazır")
        self.btn_apply.setText(f"Portföye Aktar ({checked})" if checked > 0 else "Portföye Aktar")
        self.btn_apply.setEnabled(checked > 0)
        self.right_stack.setCurrentIndex(1 if total > 0 else 0)
        self.lbl_step.setText("Adım 2/2" if total > 0 else "Adım 1/2")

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
        self.lbl_status.setText("Panoda ekran görüntüsü bulunamadı. Önce Win+Shift+S ile görüntü alın.")
        self.lbl_status.setStyleSheet(f"color: {ACCENT_GOLD}; font-size: 11.5px; font-weight: 600; background: transparent; border: none;")

    def _on_image_loaded(self, file_path: str):
        self.current_image_path = file_path
        self.drop_zone.set_image_preview(file_path)
        self.btn_analyze.setEnabled(True)
        if get_gemini_api_key():
            self._start_ocr_analysis()
        else:
            self._refresh_api_banner()
            self.lbl_status.setText("Görsel yüklendi. Analiz için yukarıdan Gemini API anahtarınızı kaydedin.")
            self.lbl_status.setStyleSheet(f"color: {ACCENT_GOLD}; font-size: 11.5px; background: transparent; border: none;")

    def _start_ocr_analysis(self):
        if not self.current_image_path or self.worker_manager.has_running(PortfolioOCRWorker):
            return
        api_key = get_gemini_api_key()
        if not api_key:
            self._refresh_api_banner()
            self.lbl_status.setText("Analiz için önce Gemini API anahtarınızı kaydedin.")
            self.lbl_status.setStyleSheet(f"color: {ACCENT_GOLD}; font-size: 11.5px; font-weight: 600; background: transparent; border: none;")
            return

        self.btn_analyze.setEnabled(False)
        self.btn_analyze.setText("Analiz Ediliyor...")
        self.btn_apply.setEnabled(False)
        self.lbl_status.setText("Plutus Vision ekran görüntüsündeki hisseleri, lotları ve maliyetleri okuyor...")
        self.lbl_status.setStyleSheet(f"color: {ACCENT_CYAN}; font-size: 11.5px; font-weight: 600; background: transparent; border: none;")

        w = PortfolioOCRWorker(self.engine, self.current_image_path, api_key, self)
        w.result_ready.connect(self._on_ocr_finished)
        self.worker_manager.start(w)

    def _on_ocr_finished(self, result: dict):
        self.btn_analyze.setEnabled(True)
        self.btn_analyze.setText("✦  Görseli Tekrar Tara")

        if result.get("status") != "success":
            self.lbl_status.setText(str(result.get("message", "Bilinmeyen hata.")))
            self.lbl_status.setStyleSheet("color: #EF4444; font-size: 11.5px; font-weight: 600; background: transparent; border: none;")
            return

        stocks = result.get("stocks", [])
        assets = result.get("assets", [])
        notes = result.get("notes", "")
        self._populate_preview_table(stocks, assets)

        if len(stocks) + len(assets) == 0:
            self.lbl_status.setText("Görselde okunabilir hisse veya varlık tespit edilemedi.")
            self.lbl_status.setStyleSheet(f"color: {ACCENT_GOLD}; font-size: 11.5px; font-weight: 600; background: transparent; border: none;")
            self._update_ready_badge()
            return

        note_suffix = f"  •  {notes}" if notes else ""
        self.lbl_status.setText(
            f"{len(stocks)} hisse, {len(assets)} varlık bulundu. Hücrelere çift tıklayarak düzeltebilirsiniz.{note_suffix}"
        )
        self.lbl_status.setStyleSheet(f"color: {ACCENT_EMERALD}; font-size: 11.5px; font-weight: 600; background: transparent; border: none;")
        self._update_ready_badge()

    def _populate_preview_table(self, stocks: list, assets: list):
        self.table.blockSignals(True)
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
                status_txt = f"Güncelle ({ex.get('lot', 0)} @ {float(ex_cost):,.2f})"
                status_clr = ACCENT_CYAN
            else:
                status_txt = "Yeni Eklenecek"
                status_clr = ACCENT_EMERALD
            self._insert_table_row("Hisse", ticker, str(lot), f"{cost:.2f}" if cost > 0 else "0.00", status_txt, status_clr)

        for ast_item in assets:
            name = ast_item["name"]
            qty = ast_item["quantity"]
            if name in existing_assets:
                status_txt = f"Güncelle ({float(existing_assets[name]):,.2f})"
                status_clr = ACCENT_CYAN
            else:
                status_txt = "Yeni Varlık"
                status_clr = ACCENT_EMERALD
            self._insert_table_row("Varlık", name, f"{qty:.2f}", "-", status_txt, status_clr)

        self.table.blockSignals(False)
        self._update_ready_badge()

    def _insert_table_row(self, kind: str, symbol: str, qty_str: str, cost_str: str, status_txt: str, status_clr: str):
        row = self.table.rowCount()
        self.table.insertRow(row)
        self.table.setRowHeight(row, 36)

        chk_item = QTableWidgetItem()
        chk_item.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
        chk_item.setCheckState(Qt.Checked)
        self.table.setItem(row, 0, chk_item)

        kind_item = QTableWidgetItem(kind)
        kind_item.setForeground(QColor(ACCENT_CYAN if kind == "Hisse" else ACCENT_GOLD))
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
        self.table.blockSignals(True)
        self._insert_table_row("Hisse", "THYAO", "1", "0.00", "Manuel Satır", ACCENT_CYAN)
        self.table.blockSignals(False)
        self._update_ready_badge()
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
            self.lbl_status.setText("Aktarılacak geçerli ve seçili satır bulunamadı.")
            self.lbl_status.setStyleSheet(f"color: {ACCENT_GOLD}; font-size: 11.5px; font-weight: 600; background: transparent; border: none;")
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
