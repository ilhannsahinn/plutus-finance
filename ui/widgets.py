# -*- coding: utf-8 -*-
"""
Layer 2 Reusable Frameless Widgets & Rule 11 Compliant Custom Dialogs.
Zero QGraphicsDropShadowEffect; uses layered obsidian surfaces + top-edge highlight borders.
Replaces all OS-native QMessageBox, QInputDialog, and unstyled QMenu instances.
"""
from datetime import datetime
import os

from PyQt5.QtCore import QPoint, Qt, pyqtSignal
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ui.config import APP_DATA_DIR
from ui.theme import (
    ACCENT_CYAN,
    BG_CANVAS,
    BG_ELEVATED,
    BG_SURFACE,
    DANGER_BTN_QSS,
    DIALOG_FRAME_QSS,
    GHOST_BTN_QSS,
    INPUT_QSS,
    MENU_QSS,
    MONO_FONT,
    PRIMARY_BTN_QSS,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)
from ui.workers import WorkerManager


class FramelessDialogBase(QDialog):
    """
    Base class for all Plutus frameless dialogs.
    Provides obsidian shell border, smooth drag, Esc close, and automatic WorkerManager teardown.
    """

    def __init__(self, parent=None, width: int = 420, height: int = 260, fixed: bool = False):
        super().__init__(parent)
        self.worker_manager = WorkerManager()
        self._drag_pos = None
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        if fixed:
            self.setFixedSize(width, height)
        else:
            self.resize(width, height)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self.shell = QFrame(self)
        self.shell.setObjectName("DialogShell")
        self.shell.setStyleSheet(DIALOG_FRAME_QSS)
        outer.addWidget(self.shell)

        self.body_layout = QVBoxLayout(self.shell)
        self.body_layout.setContentsMargins(20, 18, 20, 18)
        self.body_layout.setSpacing(12)

    def _build_header(self, title_text: str, accent: str = ACCENT_CYAN, subtitle: str = "") -> QHBoxLayout:
        h_lay = QHBoxLayout()
        h_lay.setSpacing(10)
        t_box = QVBoxLayout()
        t_box.setSpacing(2)
        lbl = QLabel(title_text)
        lbl.setStyleSheet(
            f"color: {accent}; font-size: 15px; font-weight: 800; letter-spacing: 0.8px; "
            "background: transparent; border: none;"
        )
        t_box.addWidget(lbl)
        if subtitle:
            sub = QLabel(subtitle)
            sub.setStyleSheet("color: #94A3B8; font-size: 11px; background: transparent; border: none;")
            t_box.addWidget(sub)

        btn_close = QPushButton("✕")
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setFixedSize(30, 30)
        btn_close.setStyleSheet(
            "QPushButton { background: transparent; color: #94A3B8; border: none; border-radius: 7px; font-size: 15px; font-weight: bold; } "
            "QPushButton:hover { background: #EF4444; color: #FFFFFF; }"
        )
        btn_close.clicked.connect(self.reject)

        h_lay.addLayout(t_box)
        h_lay.addStretch()
        h_lay.addWidget(btn_close)
        return h_lay

    def center_on_parent(self):
        parent = self.parentWidget()
        if parent:
            geo = parent.frameGeometry()
            target = geo.center() - QPoint(self.width() // 2, self.height() // 2)
            self.move(target)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_pos = event.globalPos() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.LeftButton and self._drag_pos is not None:
            self.move(event.globalPos() - self._drag_pos)

    def mouseReleaseEvent(self, event):
        self._drag_pos = None

    def done(self, result):
        self.worker_manager.shutdown_all()
        super().done(result)

    def closeEvent(self, event):
        self.worker_manager.shutdown_all()
        super().closeEvent(event)


class PlutusMessageDialog(FramelessDialogBase):
    """Rule 11 compliant frameless replacement for QMessageBox.information / warning / critical."""

    _ACCENTS = {
        "info": ("ℹ️", "#38BDF8"),
        "success": ("✅", "#10B981"),
        "warning": ("⚠️", "#FBBF24"),
        "error": ("❌", "#EF4444"),
    }

    def __init__(self, title: str, message: str, level: str = "info", parent=None):
        super().__init__(parent=parent, width=440, height=210, fixed=False)
        self.setMinimumWidth(420)
        icon, accent = self._ACCENTS.get(level, self._ACCENTS["info"])
        self.body_layout.addLayout(self._build_header(f"{icon}  {title}", accent=accent))

        lbl_msg = QLabel(message)
        lbl_msg.setWordWrap(True)
        lbl_msg.setStyleSheet(
            f"color: {TEXT_PRIMARY}; font-size: 13px; background: transparent; border: none; padding: 4px 0;"
        )
        self.body_layout.addWidget(lbl_msg, 1)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_ok = QPushButton("TAMAM")
        btn_ok.setCursor(Qt.PointingHandCursor)
        btn_ok.setFixedHeight(36)
        btn_ok.setMinimumWidth(110)
        btn_ok.setStyleSheet(PRIMARY_BTN_QSS)
        btn_ok.clicked.connect(self.accept)
        btn_row.addWidget(btn_ok)
        self.body_layout.addLayout(btn_row)
        self.adjustSize()
        self.center_on_parent()

    @classmethod
    def show_message(cls, parent, title: str, message: str, level: str = "info"):
        dlg = cls(title, message, level=level, parent=parent)
        dlg.exec_()


class PlutusConfirmDialog(FramelessDialogBase):
    """Rule 11 compliant frameless replacement for QMessageBox.question."""

    def __init__(
        self,
        title: str,
        message: str,
        confirm_text: str = "EVET",
        cancel_text: str = "İPTAL",
        danger: bool = False,
        parent=None,
    ):
        super().__init__(parent=parent, width=440, height=210, fixed=False)
        self.setMinimumWidth(420)
        accent = "#EF4444" if danger else "#38BDF8"
        icon = "🗑️" if danger else "❓"
        self.body_layout.addLayout(self._build_header(f"{icon}  {title}", accent=accent))

        lbl_msg = QLabel(message)
        lbl_msg.setWordWrap(True)
        lbl_msg.setStyleSheet(
            f"color: {TEXT_PRIMARY}; font-size: 13px; background: transparent; border: none; padding: 4px 0;"
        )
        self.body_layout.addWidget(lbl_msg, 1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        btn_row.addStretch()

        btn_no = QPushButton(cancel_text)
        btn_no.setCursor(Qt.PointingHandCursor)
        btn_no.setFixedHeight(36)
        btn_no.setStyleSheet(GHOST_BTN_QSS)
        btn_no.clicked.connect(self.reject)

        btn_yes = QPushButton(confirm_text)
        btn_yes.setCursor(Qt.PointingHandCursor)
        btn_yes.setFixedHeight(36)
        btn_yes.setStyleSheet(DANGER_BTN_QSS if danger else PRIMARY_BTN_QSS)
        btn_yes.clicked.connect(self.accept)

        btn_row.addWidget(btn_no)
        btn_row.addWidget(btn_yes)
        self.body_layout.addLayout(btn_row)
        self.adjustSize()
        self.center_on_parent()

    @classmethod
    def ask(
        cls,
        parent,
        title: str,
        message: str,
        confirm_text: str = "EVET",
        cancel_text: str = "İPTAL",
        danger: bool = False,
    ) -> bool:
        dlg = cls(title, message, confirm_text=confirm_text, cancel_text=cancel_text, danger=danger, parent=parent)
        return dlg.exec_() == QDialog.Accepted


class PlutusInputDialog(FramelessDialogBase):
    """Rule 11 compliant frameless replacement for QInputDialog with optional Password masking."""

    def __init__(
        self,
        title: str,
        prompt: str,
        default_text: str = "",
        password: bool = False,
        placeholder: str = "",
        parent=None,
    ):
        super().__init__(parent=parent, width=460, height=230, fixed=False)
        self.setMinimumWidth(440)
        self.body_layout.addLayout(self._build_header(f"🔑  {title}" if password else title))

        lbl = QLabel(prompt)
        lbl.setWordWrap(True)
        lbl.setStyleSheet(f"color: {TEXT_SECONDARY}; font-size: 12px; font-weight: 600; background: transparent; border: none;")
        self.body_layout.addWidget(lbl)

        input_row = QHBoxLayout()
        input_row.setSpacing(6)
        self.inp = QLineEdit()
        self.inp.setText(default_text)
        self.inp.setPlaceholderText(placeholder)
        self.inp.setStyleSheet(INPUT_QSS)
        if password:
            self.inp.setEchoMode(QLineEdit.Password)
        self.inp.returnPressed.connect(self.accept)
        input_row.addWidget(self.inp, 1)

        if password:
            btn_eye = QPushButton("👁")
            btn_eye.setCheckable(True)
            btn_eye.setFixedSize(38, 38)
            btn_eye.setCursor(Qt.PointingHandCursor)
            btn_eye.setStyleSheet(
                f"QPushButton {{ background: {BG_CANVAS}; color: {TEXT_SECONDARY}; border: 1px solid rgba(255,255,255,0.10); border-radius: 8px; }} "
                f"QPushButton:hover {{ color: {TEXT_PRIMARY}; border-color: {ACCENT_CYAN}; }}"
            )
            btn_eye.toggled.connect(
                lambda checked: (
                    self.inp.setEchoMode(QLineEdit.Normal if checked else QLineEdit.Password),
                    btn_eye.setText("🙈" if checked else "👁"),
                )
            )
            input_row.addWidget(btn_eye)

        self.body_layout.addLayout(input_row)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        btn_row.addStretch()

        btn_cancel = QPushButton("İptal")
        btn_cancel.setCursor(Qt.PointingHandCursor)
        btn_cancel.setFixedHeight(36)
        btn_cancel.setStyleSheet(GHOST_BTN_QSS)
        btn_cancel.clicked.connect(self.reject)

        btn_ok = QPushButton("KAYDET")
        btn_ok.setCursor(Qt.PointingHandCursor)
        btn_ok.setFixedHeight(36)
        btn_ok.setStyleSheet(PRIMARY_BTN_QSS)
        btn_ok.clicked.connect(self.accept)

        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(btn_ok)
        self.body_layout.addLayout(btn_row)
        self.adjustSize()
        self.center_on_parent()
        self.inp.setFocus()

    @classmethod
    def get_text(
        cls,
        parent,
        title: str,
        prompt: str,
        default_text: str = "",
        password: bool = False,
        placeholder: str = "",
    ) -> tuple:
        dlg = cls(title, prompt, default_text=default_text, password=password, placeholder=placeholder, parent=parent)
        if dlg.exec_() == QDialog.Accepted:
            return dlg.inp.text().strip(), True
        return "", False


class PlutusMenu(QMenu):
    """Dark obsidian QSS context menu (Rule 11)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet(MENU_QSS)


class StyledCard(QFrame):
    """Elevated obsidian container card with subtle hairline border."""

    def __init__(self, title: str, widget: QWidget, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(8)
        lbl = QLabel(title.upper())
        lbl.setStyleSheet(
            f"color: {TEXT_SECONDARY}; font-size: 11px; font-weight: 800; letter-spacing: 1px; background: transparent; border: none;"
        )
        layout.addWidget(lbl)
        layout.addWidget(widget)


class SummaryCard(QFrame):
    """KPI summary card with semantic accent top border and monospace value label."""

    def __init__(self, title_text: str, value_label: QLabel, border_color: str, parent=None):
        super().__init__(parent)
        self.setStyleSheet(
            f"""
            QFrame {{
                background: {BG_SURFACE};
                border: 1px solid rgba(255, 255, 255, 0.08);
                border-top: 3px solid {border_color};
                border-radius: 10px;
            }}
            """
        )
        lay = QVBoxLayout(self)
        lay.setContentsMargins(15, 12, 15, 12)
        lay.setSpacing(4)

        title = QLabel(title_text)
        title.setStyleSheet(
            f"color: {TEXT_SECONDARY}; font-size: 11px; font-weight: 800; letter-spacing: 1px; background: transparent; border: none;"
        )
        value_label.setStyleSheet(
            f"color: {TEXT_PRIMARY}; font-size: 16px; font-weight: 800; font-family: {MONO_FONT}; "
            "background: transparent; border: none; margin-top: 2px;"
        )
        value_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        lay.addWidget(title)
        lay.addWidget(value_label)
        lay.addStretch()


class ChatLineEdit(QLineEdit):
    """QLineEdit supporting Ctrl+V clipboard image paste into APP_DATA_DIR/temp/."""
    imagePasted = pyqtSignal(str)

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.Paste):
            if self.handle_paste():
                return
        super().keyPressEvent(event)

    def handle_paste(self) -> bool:
        clipboard = QApplication.clipboard()
        mime_data = clipboard.mimeData()
        if mime_data.hasImage():
            image = clipboard.image()
            if not image.isNull():
                temp_dir = os.path.join(APP_DATA_DIR, "temp")
                os.makedirs(temp_dir, exist_ok=True)
                file_path = os.path.join(temp_dir, f"chat_paste_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.png")
                if image.save(file_path, "PNG"):
                    self.imagePasted.emit(file_path)
                    return True
        return False


class CustomTitleBar(QWidget):
    """
    Frameless institutional title bar with Ctrl+K Command Palette pill.
    Fixes parent() shadowing bug and cleanly restores maximized window before dragging.
    """
    command_palette_requested = pyqtSignal()
    close_requested = pyqtSignal()

    def __init__(self, target_window: QWidget):
        super().__init__(target_window)
        self._window = target_window
        self._start_pos = None
        self.setFixedHeight(40)
        self.setStyleSheet("background: #0B0E14; border-bottom: 1px solid rgba(255, 255, 255, 0.08);")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 0, 8, 0)
        layout.setSpacing(10)

        self.lbl_icon = QLabel("👑")
        self.lbl_icon.setFixedSize(24, 24)
        self.lbl_icon.setAlignment(Qt.AlignCenter)
        self.lbl_icon.setStyleSheet(
            "font-size: 15px; background: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5, "
            "stop:0 rgba(251,191,36,0.35), stop:1 transparent); border-radius: 12px; color: #FFFFFF; border: none;"
        )

        self.lbl_title = QLabel("PLUTUS")
        self.lbl_title.setStyleSheet(
            "color: #F8FAFC; font-size: 13px; font-weight: 800; letter-spacing: 2.5px; "
            "background: transparent; border: none;"
        )

        layout.addWidget(self.lbl_icon)
        layout.addWidget(self.lbl_title)
        layout.addStretch()

        self.btn_cmd_palette = QPushButton("🔍  Hisse Ara veya Komut Çalıştır...    Ctrl+K")
        self.btn_cmd_palette.setCursor(Qt.PointingHandCursor)
        self.btn_cmd_palette.setFixedSize(330, 28)
        self.btn_cmd_palette.setStyleSheet(
            f"""
            QPushButton {{
                background-color: {BG_SURFACE};
                color: {TEXT_SECONDARY};
                border: 1px solid rgba(255, 255, 255, 0.09);
                border-radius: 7px;
                font-size: 11px;
                font-weight: 600;
                padding: 0 12px;
            }}
            QPushButton:hover {{
                background-color: {BG_ELEVATED};
                color: {TEXT_PRIMARY};
                border: 1px solid rgba(56, 189, 248, 0.45);
            }}
            """
        )
        self.btn_cmd_palette.clicked.connect(self.command_palette_requested)
        layout.addWidget(self.btn_cmd_palette)
        layout.addStretch()

        btn_style = (
            "QPushButton { background: transparent; border: none; font-size: 15px; color: #94A3B8; "
            "width: 34px; height: 32px; border-radius: 6px; } "
            "QPushButton:hover { background: #18202C; color: #F8FAFC; }"
        )
        self.btn_min = QPushButton("−")
        self.btn_min.setCursor(Qt.PointingHandCursor)
        self.btn_min.setStyleSheet(btn_style)
        self.btn_min.clicked.connect(self._window.showMinimized)

        self.btn_max = QPushButton("⛶")
        self.btn_max.setCursor(Qt.PointingHandCursor)
        self.btn_max.setStyleSheet(btn_style)
        self.btn_max.clicked.connect(self._toggle_max)

        self.btn_close = QPushButton("✕")
        self.btn_close.setCursor(Qt.PointingHandCursor)
        self.btn_close.setStyleSheet(btn_style + " QPushButton:hover { background: #EF4444; color: white; }")
        self.btn_close.clicked.connect(self.close_requested)

        layout.addWidget(self.btn_min)
        layout.addWidget(self.btn_max)
        layout.addWidget(self.btn_close)

    def _toggle_max(self):
        if self._window.isMaximized():
            self._window.showNormal()
            self.btn_max.setText("⛶")
        else:
            self._window.showMaximized()
            self.btn_max.setText("❐")

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._start_pos = event.globalPos()

    def mouseMoveEvent(self, event):
        if self._start_pos is not None and (event.buttons() & Qt.LeftButton):
            if self._window.isMaximized():
                # Restore maximized window cleanly anchored under cursor before moving
                rel_x = event.pos().x() / max(1, self.width())
                self._window.showNormal()
                self.btn_max.setText("⛶")
                new_x = int(event.globalPos().x() - self._window.width() * rel_x)
                new_y = int(event.globalPos().y() - 18)
                self._window.move(new_x, new_y)
                self._start_pos = event.globalPos()
                return
            delta = event.globalPos() - self._start_pos
            self._window.move(self._window.pos() + delta)
            self._start_pos = event.globalPos()

    def mouseReleaseEvent(self, event):
        self._start_pos = None

    def mouseDoubleClickEvent(self, event):
        self._toggle_max()

