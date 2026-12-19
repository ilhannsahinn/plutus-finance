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
from ui.portfolio_widgets import PlutusCrestWidget, VectorIconBadge, VectorIconButton
from ui.theme import (
    ACCENT_CYAN,
    MONO_FONT,
    build_danger_btn_qss,
    build_dialog_frame_qss,
    build_ghost_btn_qss,
    build_input_qss,
    build_menu_qss,
    build_primary_btn_qss,
    get_theme,
    is_light_mode,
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
        self.shell.setStyleSheet(build_dialog_frame_qss())
        outer.addWidget(self.shell)

        self.body_layout = QVBoxLayout(self.shell)
        self.body_layout.setContentsMargins(20, 18, 20, 18)
        self.body_layout.setSpacing(12)

    def _build_header(self, title_text: str, accent: str = ACCENT_CYAN, subtitle: str = "") -> QHBoxLayout:
        t = get_theme()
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
            sub.setStyleSheet(f"color: {t['text_secondary']}; font-size: 11px; background: transparent; border: none;")
            t_box.addWidget(sub)

        btn_close = QPushButton("✕")
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setFixedSize(30, 30)
        btn_close.setStyleSheet(
            f"QPushButton {{ background: transparent; color: {t['text_secondary']}; border: none; border-radius: 7px; font-size: 15px; font-weight: bold; }} "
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
    """Rule 11 compliant Bento glass replacement for QMessageBox.information / warning / critical."""

    _LEVEL_SPEC = {
        "info": ("info", "#38BDF8", "rgba(56, 189, 248, 0.14)", "rgba(56, 189, 248, 0.34)"),
        "success": ("check", "#10B981", "rgba(16, 185, 129, 0.14)", "rgba(16, 185, 129, 0.34)"),
        "warning": ("warning", "#FBBF24", "rgba(251, 191, 36, 0.14)", "rgba(251, 191, 36, 0.34)"),
        "error": ("warning", "#EF4444", "rgba(239, 68, 68, 0.14)", "rgba(239, 68, 68, 0.34)"),
    }

    def __init__(self, title: str, message: str, level: str = "info", parent=None):
        super().__init__(parent=parent, width=452, height=196, fixed=False)
        self.setMinimumWidth(430)
        t = get_theme()
        light = is_light_mode()
        level_colors = {
            "info": ("info", t["accent_cyan"], "rgba(2, 132, 199, 0.12)" if light else "rgba(56, 189, 248, 0.14)", "rgba(2, 132, 199, 0.34)" if light else "rgba(56, 189, 248, 0.34)"),
            "success": ("check", t["accent_emerald"], "rgba(5, 150, 105, 0.12)" if light else "rgba(16, 185, 129, 0.14)", "rgba(5, 150, 105, 0.34)" if light else "rgba(16, 185, 129, 0.34)"),
            "warning": ("warning", t["accent_gold"], "rgba(217, 119, 6, 0.12)" if light else "rgba(251, 191, 36, 0.14)", "rgba(217, 119, 6, 0.34)" if light else "rgba(251, 191, 36, 0.34)"),
            "error": ("warning", t["accent_crimson"], "rgba(220, 38, 38, 0.12)" if light else "rgba(239, 68, 68, 0.14)", "rgba(220, 38, 38, 0.34)" if light else "rgba(239, 68, 68, 0.34)"),
        }
        icon_name, accent, bg_c, bd_c = level_colors.get(level, level_colors["info"])
        self.shell.setStyleSheet(
            f"QFrame#DialogShell {{ "
            f"background-color: {t['bg_surface']}; "
            f"border: 1px solid {t['border_strong']}; "
            f"border-top: 2px solid {accent}; "
            f"border-radius: 14px; }}"
        )
        self.body_layout.setContentsMargins(0, 0, 0, 0)
        self.body_layout.setSpacing(0)

        top_w = QWidget(self.shell)
        top_w.setStyleSheet("background: transparent;")
        top_lay = QHBoxLayout(top_w)
        top_lay.setContentsMargins(22, 20, 22, 18)
        top_lay.setSpacing(15)

        top_lay.addWidget(
            VectorIconBadge(icon_name, size=42, icon_color=accent, bg_color=bg_c, border_color=bd_c, radius=12, parent=top_w),
            0,
            Qt.AlignTop,
        )

        txt_col = QVBoxLayout()
        txt_col.setSpacing(6)
        lbl_title = QLabel(title)
        lbl_title.setStyleSheet(
            f"color: {t['text_primary']}; font-size: 15px; font-weight: 800; background: transparent; border: none;"
        )
        lbl_msg = QLabel(message)
        lbl_msg.setWordWrap(True)
        lbl_msg.setStyleSheet(
            f"color: {t['text_secondary']}; font-size: 12.5px; line-height: 1.4; background: transparent; border: none;"
        )
        txt_col.addWidget(lbl_title)
        txt_col.addWidget(lbl_msg)
        top_lay.addLayout(txt_col, 1)
        self.body_layout.addWidget(top_w, 1)

        footer = QFrame(self.shell)
        footer.setFixedHeight(56)
        footer.setStyleSheet(
            f"QFrame {{ background: {t['bg_footer']}; border: none; border-top: 1px solid {t['border_hairline']}; "
            "border-bottom-left-radius: 13px; border-bottom-right-radius: 13px; }"
        )
        f_lay = QHBoxLayout(footer)
        f_lay.setContentsMargins(20, 0, 20, 0)
        f_lay.addStretch()

        btn_ok = QPushButton("Tamam")
        btn_ok.setCursor(Qt.PointingHandCursor)
        btn_ok.setFocusPolicy(Qt.TabFocus)
        btn_ok.setFixedHeight(34)
        btn_ok.setMinimumWidth(104)
        btn_ok.setStyleSheet(build_primary_btn_qss())
        btn_ok.clicked.connect(self.accept)
        f_lay.addWidget(btn_ok)
        self.body_layout.addWidget(footer)
        self.adjustSize()
        self.center_on_parent()

    @classmethod
    def show_message(cls, parent, title: str, message: str, level: str = "info"):
        dlg = cls(title, message, level=level, parent=parent)
        dlg.exec_()


class PlutusConfirmDialog(FramelessDialogBase):
    """Rule 11 compliant Bento glass replacement for QMessageBox.question (zero emojis)."""

    def __init__(
        self,
        title: str,
        message: str,
        confirm_text: str = "Onayla",
        cancel_text: str = "İptal",
        danger: bool = False,
        parent=None,
    ):
        super().__init__(parent=parent, width=452, height=198, fixed=False)
        self.setMinimumWidth(430)
        t = get_theme()
        light = is_light_mode()
        accent = t["accent_crimson"] if danger else t["accent_cyan"]
        if danger:
            bg_c = "rgba(220, 38, 38, 0.12)" if light else "rgba(239, 68, 68, 0.14)"
            bd_c = "rgba(220, 38, 38, 0.34)" if light else "rgba(239, 68, 68, 0.34)"
        else:
            bg_c = "rgba(2, 132, 199, 0.12)" if light else "rgba(56, 189, 248, 0.14)"
            bd_c = "rgba(2, 132, 199, 0.34)" if light else "rgba(56, 189, 248, 0.34)"
        icon_name = "trash" if danger else "info"

        self.shell.setStyleSheet(
            f"QFrame#DialogShell {{ "
            f"background-color: {t['bg_surface']}; "
            f"border: 1px solid {t['border_strong']}; "
            f"border-top: 2px solid {accent}; "
            f"border-radius: 14px; }}"
        )
        self.body_layout.setContentsMargins(0, 0, 0, 0)
        self.body_layout.setSpacing(0)

        top_w = QWidget(self.shell)
        top_w.setStyleSheet("background: transparent;")
        top_lay = QHBoxLayout(top_w)
        top_lay.setContentsMargins(22, 20, 22, 18)
        top_lay.setSpacing(15)

        top_lay.addWidget(
            VectorIconBadge(icon_name, size=42, icon_color=accent, bg_color=bg_c, border_color=bd_c, radius=12, parent=top_w),
            0,
            Qt.AlignTop,
        )

        txt_col = QVBoxLayout()
        txt_col.setSpacing(6)
        lbl_title = QLabel(title)
        lbl_title.setStyleSheet(
            f"color: {t['text_primary']}; font-size: 15px; font-weight: 800; background: transparent; border: none;"
        )
        lbl_msg = QLabel(message)
        lbl_msg.setWordWrap(True)
        lbl_msg.setStyleSheet(
            f"color: {t['text_secondary']}; font-size: 12.5px; line-height: 1.4; background: transparent; border: none;"
        )
        txt_col.addWidget(lbl_title)
        txt_col.addWidget(lbl_msg)
        top_lay.addLayout(txt_col, 1)
        self.body_layout.addWidget(top_w, 1)

        footer = QFrame(self.shell)
        footer.setFixedHeight(56)
        footer.setStyleSheet(
            f"QFrame {{ background: {t['bg_footer']}; border: none; border-top: 1px solid {t['border_hairline']}; "
            "border-bottom-left-radius: 13px; border-bottom-right-radius: 13px; }"
        )
        f_lay = QHBoxLayout(footer)
        f_lay.setContentsMargins(20, 0, 20, 0)
        f_lay.setSpacing(8)

        esc_hint = QLabel("ESC  İptal")
        esc_hint.setFixedHeight(24)
        esc_hint.setAlignment(Qt.AlignCenter)
        esc_hint.setStyleSheet(
            f"color: {t['text_muted']}; font-size: 10px; font-weight: 700; font-family: {MONO_FONT}; "
            f"background: {t['ghost_bg']}; border: 1px solid {t['border_strong']}; "
            "border-radius: 5px; padding: 0 8px;"
        )
        f_lay.addWidget(esc_hint, 0, Qt.AlignVCenter)
        f_lay.addStretch()

        btn_no = QPushButton(cancel_text)
        btn_no.setCursor(Qt.PointingHandCursor)
        btn_no.setFocusPolicy(Qt.TabFocus)
        btn_no.setFixedHeight(34)
        btn_no.setStyleSheet(build_ghost_btn_qss())
        btn_no.clicked.connect(self.reject)

        btn_yes = QPushButton(confirm_text)
        btn_yes.setCursor(Qt.PointingHandCursor)
        btn_yes.setFocusPolicy(Qt.TabFocus)
        btn_yes.setFixedHeight(34)
        btn_yes.setStyleSheet(build_danger_btn_qss() if danger else build_primary_btn_qss())
        btn_yes.clicked.connect(self.accept)

        f_lay.addWidget(btn_no)
        f_lay.addWidget(btn_yes)
        self.body_layout.addWidget(footer)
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
    """Rule 11 compliant Bento glass replacement for QInputDialog with vector password visibility toggle."""

    def __init__(
        self,
        title: str,
        prompt: str,
        default_text: str = "",
        password: bool = False,
        placeholder: str = "",
        parent=None,
    ):
        super().__init__(parent=parent, width=480, height=230, fixed=False)
        self.setMinimumWidth(450)
        t = get_theme()
        self.shell.setStyleSheet(
            f"QFrame#DialogShell {{ "
            f"background-color: {t['bg_surface']}; "
            f"border: 1px solid {t['border_strong']}; "
            f"border-top: 2px solid {t['accent_cyan']}; "
            f"border-radius: 14px; }}"
        )
        self.body_layout.setContentsMargins(0, 0, 0, 0)
        self.body_layout.setSpacing(0)

        top_w = QWidget(self.shell)
        top_w.setStyleSheet("background: transparent;")
        top_lay = QVBoxLayout(top_w)
        top_lay.setContentsMargins(22, 18, 22, 18)
        top_lay.setSpacing(12)

        hdr = QHBoxLayout()
        hdr.setSpacing(12)
        hdr.addWidget(
            VectorIconBadge(
                "key" if password else "edit",
                size=36,
                icon_color=t["accent_cyan"],
                bg_color="rgba(56, 189, 248, 0.14)",
                border_color="rgba(56, 189, 248, 0.34)",
                radius=10,
                parent=top_w,
            )
        )
        lbl_t = QLabel(title)
        lbl_t.setStyleSheet(
            f"color: {t['text_primary']}; font-size: 15px; font-weight: 800; background: transparent; border: none;"
        )
        hdr.addWidget(lbl_t)
        hdr.addStretch()
        top_lay.addLayout(hdr)

        lbl = QLabel(prompt)
        lbl.setWordWrap(True)
        lbl.setStyleSheet(f"color: {t['text_secondary']}; font-size: 12px; font-weight: 500; background: transparent; border: none;")
        top_lay.addWidget(lbl)

        input_row = QHBoxLayout()
        input_row.setSpacing(6)
        self.inp = QLineEdit()
        self.inp.setText(default_text)
        self.inp.setPlaceholderText(placeholder)
        self.inp.setStyleSheet(build_input_qss())
        if password:
            self.inp.setEchoMode(QLineEdit.Password)
        self.inp.returnPressed.connect(self.accept)
        input_row.addWidget(self.inp, 1)

        if password:
            btn_eye = VectorIconButton(
                "eye",
                "Göster / Gizle",
                36,
                t["text_secondary"],
                t["accent_cyan"],
                "rgba(56, 189, 248, 0.14)",
                parent=top_w,
            )
            btn_eye.setCheckable(True)
            btn_eye.toggled.connect(
                lambda checked: (
                    self.inp.setEchoMode(QLineEdit.Normal if checked else QLineEdit.Password),
                    btn_eye.set_icon_name("eye_off" if checked else "eye"),
                )
            )
            input_row.addWidget(btn_eye)

        top_lay.addLayout(input_row)
        self.body_layout.addWidget(top_w, 1)

        footer = QFrame(self.shell)
        footer.setFixedHeight(56)
        footer.setStyleSheet(
            f"QFrame {{ background: {t['bg_footer']}; border: none; border-top: 1px solid {t['border_hairline']}; "
            "border-bottom-left-radius: 13px; border-bottom-right-radius: 13px; }"
        )
        f_lay = QHBoxLayout(footer)
        f_lay.setContentsMargins(20, 0, 20, 0)
        f_lay.setSpacing(8)
        f_lay.addStretch()

        btn_cancel = QPushButton("İptal")
        btn_cancel.setCursor(Qt.PointingHandCursor)
        btn_cancel.setFocusPolicy(Qt.TabFocus)
        btn_cancel.setFixedHeight(34)
        btn_cancel.setStyleSheet(build_ghost_btn_qss())
        btn_cancel.clicked.connect(self.reject)

        btn_ok = QPushButton("Kaydet")
        btn_ok.setCursor(Qt.PointingHandCursor)
        btn_ok.setFocusPolicy(Qt.TabFocus)
        btn_ok.setFixedHeight(34)
        btn_ok.setStyleSheet(build_primary_btn_qss())
        btn_ok.clicked.connect(self.accept)

        f_lay.addWidget(btn_cancel)
        f_lay.addWidget(btn_ok)
        self.body_layout.addWidget(footer)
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
    """Theme-aware QSS context menu (Rule 11)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet(build_menu_qss())


class StyledCard(QFrame):
    """Elevated theme-aware container card with subtle hairline border."""

    def __init__(self, title: str, widget: QWidget, parent=None):
        super().__init__(parent)
        t = get_theme()
        self.setObjectName("Card")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(8)
        lbl = QLabel(title.upper())
        lbl.setStyleSheet(
            f"color: {t['text_secondary']}; font-size: 11px; font-weight: 800; letter-spacing: 1px; background: transparent; border: none;"
        )
        layout.addWidget(lbl)
        layout.addWidget(widget)


class SummaryCard(QFrame):
    """KPI summary card with semantic accent top border and monospace value label."""

    def __init__(self, title_text: str, value_label: QLabel, border_color: str, parent=None):
        super().__init__(parent)
        t = get_theme()
        self.setStyleSheet(
            f"""
            QFrame {{
                background: {t['bg_surface']};
                border: 1px solid {t['border_hairline']};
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
            f"color: {t['text_secondary']}; font-size: 11px; font-weight: 800; letter-spacing: 1px; background: transparent; border: none;"
        )
        value_label.setStyleSheet(
            f"color: {t['text_primary']}; font-size: 16px; font-weight: 800; font-family: {MONO_FONT}; "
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
    Minimal frameless institutional title bar with geometric Plutus crest and window controls.
    Cleanly restores maximized window anchored under cursor before dragging.
    """
    command_palette_requested = pyqtSignal()
    close_requested = pyqtSignal()

    def __init__(self, target_window: QWidget, show_cmd_pill: bool = False, show_brand: bool = True):
        super().__init__(target_window)
        self._window = target_window
        self._start_pos = None
        self._show_brand = show_brand
        self._show_cmd_pill = show_cmd_pill
        self.setFixedHeight(32 if not show_brand else 36)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 0, 8, 0)
        layout.setSpacing(8)

        if show_brand:
            self.crest = PlutusCrestWidget(size=20, parent=self)
            self.lbl_title = QLabel("PLUTUS")
            layout.addWidget(self.crest)
            layout.addWidget(self.lbl_title)
        layout.addStretch()

        if show_cmd_pill:
            self.btn_cmd_palette = QPushButton("Ara veya Komut Çalıştır...    Ctrl+K")
            self.btn_cmd_palette.setCursor(Qt.PointingHandCursor)
            self.btn_cmd_palette.setFixedSize(300, 24)
            self.btn_cmd_palette.clicked.connect(self.command_palette_requested)
            layout.addWidget(self.btn_cmd_palette)
            layout.addStretch()

        self.btn_min = QPushButton("−")
        self.btn_min.setCursor(Qt.PointingHandCursor)
        self.btn_min.setFocusPolicy(Qt.NoFocus)
        self.btn_min.clicked.connect(self._window.showMinimized)

        self.btn_max = QPushButton("□")
        self.btn_max.setCursor(Qt.PointingHandCursor)
        self.btn_max.setFocusPolicy(Qt.NoFocus)
        self.btn_max.clicked.connect(self._toggle_max)

        self.btn_close = QPushButton("✕")
        self.btn_close.setCursor(Qt.PointingHandCursor)
        self.btn_close.setFocusPolicy(Qt.NoFocus)
        self.btn_close.clicked.connect(self.close_requested)

        layout.addWidget(self.btn_min)
        layout.addWidget(self.btn_max)
        layout.addWidget(self.btn_close)
        self.apply_theme()

    def apply_theme(self):
        t = get_theme()
        self.setStyleSheet(f"background: {t['bg_sidebar']}; border-bottom: 1px solid {t['border_divider']};")
        if hasattr(self, "lbl_title"):
            self.lbl_title.setStyleSheet(
                f"color: {t['text_secondary']}; font-size: 11px; font-weight: 800; letter-spacing: 2.8px; "
                "background: transparent; border: none;"
            )
        if hasattr(self, "btn_cmd_palette"):
            self.btn_cmd_palette.setStyleSheet(
                f"""
                QPushButton {{
                    background-color: {t['bg_surface']};
                    color: {t['text_secondary']};
                    border: 1px solid {t['border_hairline']};
                    border-radius: 6px;
                    font-size: 11px;
                    font-weight: 600;
                    padding: 0 12px;
                }}
                QPushButton:hover {{
                    background-color: {t['bg_elevated']};
                    color: {t['text_primary']};
                    border: 1px solid {t['accent_cyan']};
                }}
                """
            )
        btn_style = (
            f"QPushButton {{ background: transparent; border: none; font-size: 13px; color: {t['text_muted']}; "
            "width: 32px; height: 28px; border-radius: 6px; } "
            f"QPushButton:hover {{ background: {t['bg_elevated']}; color: {t['text_primary']}; }} "
            f"QPushButton:focus {{ border: 1.5px solid {t['accent_cyan']}; outline: none; }}"
        )
        self.btn_min.setStyleSheet(btn_style)
        self.btn_max.setStyleSheet(btn_style)
        self.btn_close.setStyleSheet(btn_style + f" QPushButton:hover {{ background: {t['accent_crimson']}; color: #FFFFFF; }}")

    def _toggle_max(self):
        if self._window.isMaximized():
            self._window.showNormal()
            self.btn_max.setText("□")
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
                self.btn_max.setText("□")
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

