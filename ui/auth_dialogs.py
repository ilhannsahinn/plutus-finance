# -*- coding: utf-8 -*-
"""
Layer 3 Authentication Dialogs & Premium Splash Screen (LoginDialog, LogoutDialog, PremiumSplashScreen).
Fixes:
- Async AuthWorker (zero SQLite blocking on GUI thread)
- sip.isdeleted guards on every QTimer callback (eliminates C++ use-after-free)
- Zero QGraphicsDropShadowEffect / QGraphicsOpacityEffect bloat
- Single intro chase execution (won't replay on minimize/restore)
- Fixed LogoutDialog Qt.Dialog centering (replaces Qt.Popup)
- Splash particle JS triggered cleanly on WebEngine loadFinished; skippable on click/key; uses QGuiApplication.primaryScreen()
"""
import math
import os

from PyQt5 import sip
from PyQt5.QtCore import (
    QEasingCurve,
    QEvent,
    QPoint,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    QTimer,
    QVariantAnimation,
    pyqtProperty,
    pyqtSignal,
)
from PyQt5.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetrics,
    QGuiApplication,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PyQt5.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ui.config import (
    hide_login_profile,
    load_login_prefs,
    resource_path,
    restore_hidden_profiles,
    save_login_prefs,
    unhide_login_profile,
)
from ui.theme import (
    ACCENT_BLUE,
    ACCENT_CYAN,
    ACCENT_EMERALD,
    ACCENT_GOLD,
    MONO_FONT,
    SANS_FONT,
    build_danger_btn_qss,
    build_ghost_btn_qss,
    get_theme,
    is_light_mode,
)
from ui.portfolio_widgets import VectorIconBadge
from ui.widgets import FramelessDialogBase, PlutusMenu
from ui.workers import AuthWorker, DeleteProfileWorker, UserProfilesWorker


class LogoutDialog(FramelessDialogBase):
    """Bento Pro horizontal glass logout confirmation dialog with active username pill."""

    def __init__(self, parent=None, username: str = ""):
        super().__init__(parent=parent, width=448, height=196, fixed=True)
        t = get_theme()
        self.shell.setStyleSheet(
            f"QFrame#DialogShell {{ "
            f"background-color: {t['bg_surface']}; "
            f"border: 1px solid {t['border_strong']}; "
            f"border-top: 2px solid {t['accent_crimson']}; "
            "border-radius: 14px; }"
        )
        self.body_layout.setContentsMargins(0, 0, 0, 0)
        self.body_layout.setSpacing(0)

        # Top Content Body
        top_w = QWidget(self.shell)
        top_w.setStyleSheet("background: transparent;")
        top_lay = QHBoxLayout(top_w)
        top_lay.setContentsMargins(22, 22, 22, 20)
        top_lay.setSpacing(15)

        badge = VectorIconBadge(
            "logout",
            size=44,
            icon_color=t["accent_crimson"],
            bg_color="rgba(239, 68, 68, 0.14)",
            border_color="rgba(239, 68, 68, 0.34)",
            radius=12,
            parent=top_w,
        )
        top_lay.addWidget(badge, 0, Qt.AlignTop)

        txt_col = QVBoxLayout()
        txt_col.setSpacing(6)

        hdr_row = QHBoxLayout()
        hdr_row.setSpacing(8)
        title = QLabel("Oturumu Kapat")
        title.setStyleSheet(
            f"font-size: 15.5px; font-weight: 800; color: {t['text_primary']}; font-family: {SANS_FONT}; "
            "background: transparent; border: none;"
        )
        hdr_row.addWidget(title)
        hdr_row.addStretch()

        clean_user = (username or "").strip()
        if clean_user:
            user_pill = QLabel(f"@{clean_user}")
            user_pill.setFixedHeight(24)
            user_pill.setAlignment(Qt.AlignCenter)
            user_pill.setStyleSheet(
                f"background: rgba(56, 189, 248, 0.12); color: {t['accent_cyan']}; "
                "border: 1px solid rgba(56, 189, 248, 0.28); border-radius: 6px; "
                f"padding: 0 9px; font-size: 10.5px; font-weight: 700; font-family: {MONO_FONT};"
            )
            hdr_row.addWidget(user_pill, 0, Qt.AlignVCenter)
        txt_col.addLayout(hdr_row)

        desc = QLabel(
            "Hesabınızdan çıkış yapmak üzeresiniz. Tüm portföy ve hedef kayıtlarınız yerel veritabanında güvenle korunur."
        )
        desc.setWordWrap(True)
        desc.setStyleSheet(
            f"font-size: 12px; color: {t['text_secondary']}; font-family: {SANS_FONT}; line-height: 1.4; "
            "background: transparent; border: none;"
        )
        txt_col.addWidget(desc)
        top_lay.addLayout(txt_col, 1)
        self.body_layout.addWidget(top_w, 1)

        # Footer Bar
        footer = QFrame(self.shell)
        footer.setFixedHeight(58)
        footer.setStyleSheet(
            f"QFrame {{ background: {t['bg_footer']}; border: none; border-top: 1px solid {t['border_divider']}; "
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
            f"background: {t['bg_elevated']}; border: 1px solid {t['border_hairline']}; "
            "border-radius: 5px; padding: 0 8px;"
        )
        f_lay.addWidget(esc_hint, 0, Qt.AlignVCenter)
        f_lay.addStretch()

        btn_no = QPushButton("Hayır, Kal")
        btn_no.setFixedHeight(34)
        btn_no.setCursor(Qt.PointingHandCursor)
        btn_no.setFocusPolicy(Qt.TabFocus)
        btn_no.setStyleSheet(build_ghost_btn_qss())
        btn_no.clicked.connect(self.reject)

        btn_yes = QPushButton("Evet, Çıkış Yap")
        btn_yes.setFixedHeight(34)
        btn_yes.setCursor(Qt.PointingHandCursor)
        btn_yes.setFocusPolicy(Qt.TabFocus)
        btn_yes.setStyleSheet(build_danger_btn_qss())
        btn_yes.clicked.connect(self.accept)

        f_lay.addWidget(btn_no)
        f_lay.addWidget(btn_yes)
        self.body_layout.addWidget(footer)
        self.center_on_parent()


class _PlutusCrestWidget(QWidget):
    """Crisp geometric Plutus diamond-crown emblem painted with QPainter (zero raster blur)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(28, 28)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)

        # Outer obsidian-glass rounded square
        bg_rect = QRectF(1, 1, 26, 26)
        grad = QLinearGradient(0, 0, 28, 28)
        grad.setColorAt(0.0, QColor(56, 189, 248, 48))
        grad.setColorAt(1.0, QColor(251, 191, 36, 40))
        p.setBrush(QBrush(grad))
        p.setPen(QPen(QColor(255, 255, 255, 42), 1.0))
        p.drawRoundedRect(bg_rect, 7, 7)

        # Geometric stylized 'P' / diamond peak mark in gold-cyan gradient
        mark_grad = QLinearGradient(6, 5, 22, 23)
        mark_grad.setColorAt(0.0, QColor(ACCENT_GOLD))
        mark_grad.setColorAt(1.0, QColor(ACCENT_CYAN))
        pen = QPen(QBrush(mark_grad), 2.1, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)

        path = QPainterPath()
        path.moveTo(9.0, 20.5)
        path.lineTo(9.0, 8.0)
        path.lineTo(16.0, 8.0)
        path.cubicTo(20.0, 8.0, 20.0, 14.5, 16.0, 14.5)
        path.lineTo(9.5, 14.5)
        p.drawPath(path)

        # Accent spark dot
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(ACCENT_GOLD))
        p.drawEllipse(QPointF(19.0, 19.5), 1.9, 1.9)


class _EyeToggleButton(QPushButton):
    """Minimal vector eye / eye-off toggle button for password fields (no emoji clutter)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setFixedSize(36, 36)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")
        self._hovered = False

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        cx, cy = self.width() / 2.0, self.height() / 2.0
        clr = QColor(ACCENT_CYAN if self.isChecked() else ("#E2E8F0" if self._hovered else "#64748B"))
        pen = QPen(clr, 1.65, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)

        # Eye contour
        eye = QPainterPath()
        eye.moveTo(cx - 8.0, cy)
        eye.quadTo(cx, cy - 6.2, cx + 8.0, cy)
        eye.quadTo(cx, cy + 6.2, cx - 8.0, cy)
        p.drawPath(eye)

        # Pupil
        p.drawEllipse(QPointF(cx, cy), 2.3, 2.3)

        # Diagonal slash when hidden (unchecked = password masked)
        if not self.isChecked():
            p.drawLine(QPointF(cx - 6.5, cy + 5.8), QPointF(cx + 6.5, cy - 5.8))


class _ObsidianCheckBox(QCheckBox):
    """Custom HiDPI-sharp dark checkbox with cyan fill, painted vector checkmark, and exact sizeHint."""

    def __init__(self, text: str, parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(22)
        self._hovered = False
        self._label_font = QFont("Segoe UI")
        self._label_font.setPointSizeF(9.0)
        self._label_font.setWeight(60)
        self.setMinimumWidth(self.sizeHint().width())

    def sizeHint(self) -> QSize:
        fm = QFontMetrics(self._label_font)
        return QSize(int(16 + 10 + fm.horizontalAdvance(self.text()) + 6), 22)

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)

        box_size = 16.0
        y_off = (self.height() - box_size) / 2.0
        box = QRectF(1.0, y_off, box_size, box_size)

        if self.isChecked():
            grad = QLinearGradient(box.topLeft(), box.bottomRight())
            grad.setColorAt(0.0, QColor(ACCENT_CYAN))
            grad.setColorAt(1.0, QColor(ACCENT_BLUE))
            p.setBrush(QBrush(grad))
            p.setPen(QPen(QColor(56, 189, 248, 190), 1.0))
            p.drawRoundedRect(box, 4.5, 4.5)

            tick_pen = QPen(QColor("#0B0E14"), 2.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            p.setPen(tick_pen)
            p.drawLine(QPointF(box.left() + 4.0, box.top() + 8.2), QPointF(box.left() + 7.0, box.top() + 11.2))
            p.drawLine(QPointF(box.left() + 7.0, box.top() + 11.2), QPointF(box.left() + 12.2, box.top() + 5.2))
        else:
            p.setBrush(QColor("#0B0E14"))
            border_clr = QColor(ACCENT_CYAN) if self._hovered else QColor(255, 255, 255, 42)
            p.setPen(QPen(border_clr, 1.1))
            p.drawRoundedRect(box, 4.5, 4.5)

        t = get_theme()
        p.setPen(QColor(t["text_primary"] if self._hovered else t["text_secondary"]))
        p.setFont(self._label_font)
        text_rect = QRectF(box_size + 9.0, 0, self.width() - box_size - 9.0, self.height())
        p.drawText(text_rect, Qt.AlignVCenter | Qt.AlignLeft, self.text())


class _ProfilePillButton(QPushButton):
    """Sleek quick-select local profile button with painted circular monogram and hover-reveal remove (✕) button."""

    remove_requested = pyqtSignal(str)

    def __init__(self, username: str, accent_hex: str, parent=None):
        super().__init__(parent)
        self.username = username
        self._accent = QColor(accent_hex)
        self._active = False
        self._hovered = False
        self._close_hovered = False
        self.setFixedHeight(42)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setToolTip(f"'{username}' profilini seç (kaldırmak için sağdaki ✕ simgesine tıklayın)")
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)

    def _close_rect(self) -> QRectF:
        d = 18.0
        return QRectF(self.width() - d - 8.0, (self.height() - d) / 2.0, d, d)

    def _show_context_menu(self, pos: QPoint):
        menu = PlutusMenu(self)
        act_rm = menu.addAction(f"✕  '{self.username}' profilini kaldır...")
        res = menu.exec_(self.mapToGlobal(pos))
        if res == act_rm:
            self.remove_requested.emit(self.username)

    def set_active(self, active: bool):
        if self._active != active:
            self._active = active
            self.update()

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self._close_hovered = False
        self.update()
        super().leaveEvent(event)

    def mouseMoveEvent(self, event):
        in_close = self._close_rect().adjusted(-3, -3, 3, 3).contains(QPointF(event.pos()))
        if in_close != self._close_hovered:
            self._close_hovered = in_close
            self.update()
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self._hovered:
            if self._close_rect().adjusted(-3, -3, 3, 3).contains(QPointF(event.pos())):
                event.accept()
                self.remove_requested.emit(self.username)
                return
        super().mousePressEvent(event)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)

        rect = QRectF(0.75, 0.75, self.width() - 1.5, self.height() - 1.5)
        if self._active:
            bg = QColor(14, 165, 233, 38)
            border = QColor(ACCENT_CYAN)
            bw = 1.4
        elif self._hovered:
            bg = QColor("#1D2636")
            border = QColor(56, 189, 248, 128)
            bw = 1.1
        else:
            bg = QColor("#161C28")
            border = QColor(255, 255, 255, 24)
            bw = 1.0

        p.setBrush(bg)
        p.setPen(QPen(border, bw))
        p.drawRoundedRect(rect, 10.0, 10.0)

        # Centered content block: [22px circle monogram] + 9px gap + [elided username]
        font = p.font()
        font.setFamily("Segoe UI")
        font.setPointSizeF(9.5)
        font.setWeight(70 if self._active else 63)
        p.setFont(font)
        fm = p.fontMetrics()

        avatar_d = 22.0
        gap = 9.0
        right_reserve = 30 if self._hovered else 14
        max_text_w = max(24, int(self.width() - avatar_d - gap - 14 - right_reserve))
        elided = fm.elidedText(self.username, Qt.ElideRight, max_text_w)
        text_w = fm.horizontalAdvance(elided)
        total_w = avatar_d + gap + text_w
        usable_w = self.width() - (16.0 if self._hovered else 0.0)
        start_x = max(12.0, (usable_w - total_w) / 2.0)
        avatar_y = (self.height() - avatar_d) / 2.0

        # Circular monogram avatar
        av_rect = QRectF(start_x, avatar_y, avatar_d, avatar_d)
        av_bg = QColor(self._accent)
        av_bg.setAlpha(46)
        p.setBrush(av_bg)
        av_border = QColor(self._accent)
        av_border.setAlpha(185)
        p.setPen(QPen(av_border, 1.1))
        p.drawEllipse(av_rect)

        av_font = p.font()
        av_font.setPointSizeF(8.5)
        av_font.setWeight(75)
        p.setFont(av_font)
        p.setPen(self._accent)
        initial = self.username[0].upper() if self.username else "?"
        p.drawText(av_rect, Qt.AlignCenter, initial)

        # Username text
        p.setFont(font)
        p.setPen(QColor("#FFFFFF" if (self._active or self._hovered) else "#E2E8F0"))
        text_rect = QRectF(start_x + avatar_d + gap, 0, text_w + 4, self.height())
        p.drawText(text_rect, Qt.AlignVCenter | Qt.AlignLeft, elided)

        # Hover-reveal subtle remove (✕) button on right edge
        if self._hovered:
            cr = self._close_rect()
            if self._close_hovered:
                p.setBrush(QColor(239, 68, 68, 56))
                p.setPen(QPen(QColor(248, 113, 113, 160), 1.0))
                x_clr = QColor("#FCA5A5")
            else:
                p.setBrush(QColor(255, 255, 255, 14))
                p.setPen(Qt.NoPen)
                x_clr = QColor("#94A3B8")
            p.drawEllipse(cr)
            cx, cy = cr.center().x(), cr.center().y()
            d_x = 3.2
            p.setPen(QPen(x_clr, 1.5, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(cx - d_x, cy - d_x), QPointF(cx + d_x, cy + d_x))
            p.drawLine(QPointF(cx + d_x, cy - d_x), QPointF(cx - d_x, cy + d_x))


class _RemoveProfileDialog(FramelessDialogBase):
    """Frameless Bento confirmation dialog offering safe Hide-from-List vs Permanent Delete."""

    def __init__(self, username: str, parent=None):
        super().__init__(parent=parent, width=470, height=204, fixed=True)
        self.choice = "cancel"  # "cancel" | "hide" | "delete"
        t = get_theme()
        self.shell.setStyleSheet(
            f"QFrame#DialogShell {{ "
            f"background-color: {t['bg_surface']}; "
            f"border: 1px solid {t['border_strong']}; "
            f"border-top: 2px solid {t['accent_crimson']}; "
            "border-radius: 14px; }"
        )
        self.body_layout.setContentsMargins(0, 0, 0, 0)
        self.body_layout.setSpacing(0)

        top_w = QWidget(self.shell)
        top_w.setStyleSheet("background: transparent;")
        top_lay = QHBoxLayout(top_w)
        top_lay.setContentsMargins(22, 20, 22, 18)
        top_lay.setSpacing(15)

        top_lay.addWidget(
            VectorIconBadge(
                "trash",
                size=42,
                icon_color=t["accent_crimson"],
                bg_color="rgba(239, 68, 68, 0.14)",
                border_color="rgba(239, 68, 68, 0.34)",
                radius=12,
                parent=top_w,
            ),
            0,
            Qt.AlignTop,
        )

        txt_col = QVBoxLayout()
        txt_col.setSpacing(6)
        hdr_row = QHBoxLayout()
        hdr_row.setSpacing(8)
        lbl_t = QLabel("Profili Kaldır")
        lbl_t.setStyleSheet(
            f"font-size: 15px; font-weight: 800; color: {t['text_primary']}; font-family: {SANS_FONT}; "
            "background: transparent; border: none;"
        )
        pill_u = QLabel(f"@{username}")
        pill_u.setFixedHeight(22)
        pill_u.setAlignment(Qt.AlignCenter)
        pill_u.setStyleSheet(
            f"background: rgba(56, 189, 248, 0.12); color: {t['accent_cyan']}; "
            "border: 1px solid rgba(56, 189, 248, 0.28); border-radius: 6px; "
            f"padding: 0 9px; font-size: 10.5px; font-weight: 700; font-family: {MONO_FONT};"
        )
        hdr_row.addWidget(lbl_t)
        hdr_row.addStretch()
        hdr_row.addWidget(pill_u, 0, Qt.AlignVCenter)
        txt_col.addLayout(hdr_row)

        lbl_d = QLabel(
            "Bu profili yalnızca hızlı giriş listesinden gizleyebilir veya yerel hesap ile portföy kayıtlarını kalıcı olarak silebilirsiniz."
        )
        lbl_d.setWordWrap(True)
        lbl_d.setStyleSheet(
            f"font-size: 12px; color: {t['text_secondary']}; font-family: {SANS_FONT}; line-height: 1.4; "
            "background: transparent; border: none;"
        )
        txt_col.addWidget(lbl_d)
        top_lay.addLayout(txt_col, 1)
        self.body_layout.addWidget(top_w, 1)

        footer = QFrame(self.shell)
        footer.setFixedHeight(58)
        footer.setStyleSheet(
            f"QFrame {{ background: {t['bg_footer']}; border: none; border-top: 1px solid {t['border_divider']}; "
            "border-bottom-left-radius: 13px; border-bottom-right-radius: 13px; }"
        )
        f_lay = QHBoxLayout(footer)
        f_lay.setContentsMargins(18, 0, 18, 0)
        f_lay.setSpacing(8)

        btn_cancel = QPushButton("Vazgeç")
        btn_cancel.setFixedHeight(34)
        btn_cancel.setCursor(Qt.PointingHandCursor)
        btn_cancel.setFocusPolicy(Qt.TabFocus)
        btn_cancel.setStyleSheet(build_ghost_btn_qss())
        btn_cancel.clicked.connect(self.reject)

        btn_hide = QPushButton("Listeden Kaldır")
        btn_hide.setFixedHeight(34)
        btn_hide.setCursor(Qt.PointingHandCursor)
        btn_hide.setFocusPolicy(Qt.TabFocus)
        btn_hide.setStyleSheet(
            f"QPushButton {{ background: rgba(56, 189, 248, 0.14); color: {t['accent_cyan']}; "
            "border: 1px solid rgba(56, 189, 248, 0.36); border-radius: 8px; padding: 0 14px; "
            f"font-size: 11.5px; font-weight: 800; font-family: {SANS_FONT}; }} "
            f"QPushButton:hover {{ background: rgba(56, 189, 248, 0.24); color: {t['text_primary']}; }} "
            f"QPushButton:focus {{ border: 1.5px solid {t['accent_cyan']}; outline: none; }}"
        )
        btn_hide.clicked.connect(self._choose_hide)

        btn_del = QPushButton("Hesabı Sil")
        btn_del.setFixedHeight(34)
        btn_del.setCursor(Qt.PointingHandCursor)
        btn_del.setFocusPolicy(Qt.TabFocus)
        btn_del.setStyleSheet(build_danger_btn_qss())
        btn_del.clicked.connect(self._choose_delete)

        f_lay.addWidget(btn_cancel)
        f_lay.addStretch()
        f_lay.addWidget(btn_hide)
        f_lay.addWidget(btn_del)
        self.body_layout.addWidget(footer)
        self.center_on_parent()

    def _choose_hide(self):
        self.choice = "hide"
        self.accept()

    def _choose_delete(self):
        self.choice = "delete"
        self.accept()


class _AuthInputRow(QFrame):
    """Sleek elevated input field with smooth cyan focus border and optional password toggle."""

    _IDLE_QSS = (
        "QFrame#AuthInputRow { background: #161C28; border: 1px solid rgba(255, 255, 255, 0.09); border-radius: 10px; } "
        "QFrame#AuthInputRow:hover { background: #19202E; border-color: rgba(255, 255, 255, 0.16); }"
    )
    _FOCUS_QSS = (
        "QFrame#AuthInputRow { background: #0E131D; border: 1.5px solid #38BDF8; border-radius: 10px; }"
    )

    def __init__(self, line_edit: QLineEdit, is_password: bool = False, parent=None):
        super().__init__(parent)
        self.setObjectName("AuthInputRow")
        self.setFixedHeight(46)
        t = get_theme()
        self._idle_qss = (
            f"QFrame#AuthInputRow {{ background: {t['bg_input']}; border: 1px solid {t['border_strong']}; border-radius: 10px; }} "
            f"QFrame#AuthInputRow:hover {{ background: {t['bg_elevated']}; border-color: {t['border_top_glow']}; }}"
        )
        self._focus_qss = (
            f"QFrame#AuthInputRow {{ background: {t['bg_input']}; border: 1.5px solid {t['accent_cyan']}; border-radius: 10px; }}"
        )
        self.setStyleSheet(self._idle_qss)
        self._line_edit = line_edit

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 6 if is_password else 0, 0)
        lay.setSpacing(0)

        line_edit.setStyleSheet(
            f"QLineEdit {{ background: transparent; color: {t['text_primary']}; border: none; "
            f"padding: 10px 14px; font-size: 13px; font-weight: 500; font-family: {SANS_FONT}; "
            f"selection-background-color: {t['accent_blue']}; selection-color: #FFFFFF; }}"
        )
        line_edit.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        line_edit.installEventFilter(self)
        lay.addWidget(line_edit, 1)

        if is_password:
            line_edit.setEchoMode(QLineEdit.Password)
            eye_btn = _EyeToggleButton(self)
            eye_btn.setToolTip("Şifreyi göster / gizle")
            eye_btn.toggled.connect(
                lambda checked, f=line_edit: f.setEchoMode(QLineEdit.Normal if checked else QLineEdit.Password)
            )
            lay.addWidget(eye_btn)

    def eventFilter(self, obj, event):
        if obj is self._line_edit:
            if event.type() == QEvent.FocusIn:
                self.setStyleSheet(self._focus_qss)
            elif event.type() == QEvent.FocusOut:
                self.setStyleSheet(self._idle_qss)
        return super().eventFilter(obj, event)


class _SlideIndicatorPill(QPushButton):
    """Fixed-footprint slide indicator pill animating painted width only (zero layout shift)."""

    def __init__(self, active: bool = False, parent=None):
        super().__init__(parent)
        self._active = bool(active)
        self._hovered = False
        self._pill_width = 36.0 if self._active else 16.0
        self.setFixedSize(40, 12)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setStyleSheet(
            "QPushButton { background: transparent; border: none; border-radius: 4px; } "
            "QPushButton:focus { border: 1px solid #38BDF8; outline: none; }"
        )
        self._width_anim = QPropertyAnimation(self, b"pillWidth", self)
        self._width_anim.setDuration(150)
        self._width_anim.setEasingCurve(QEasingCurve.OutCubic)

    def _get_pill_width(self) -> float:
        return self._pill_width

    def _set_pill_width(self, val: float):
        self._pill_width = float(val)
        self.update()

    pillWidth = pyqtProperty(float, fget=_get_pill_width, fset=_set_pill_width)

    def set_active(self, active: bool, animate: bool = True):
        self._active = bool(active)
        target_w = 36.0 if self._active else 16.0
        self._width_anim.stop()
        if animate:
            self._width_anim.setStartValue(self._pill_width)
            self._width_anim.setEndValue(target_w)
            self._width_anim.start()
        else:
            self._pill_width = target_w
            self.update()

    def stop_animation(self):
        self._width_anim.stop()

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        bar_h = 4.0
        bar_w = max(8.0, min(float(self.width()), self._pill_width))
        x = (self.width() - bar_w) / 2.0
        y = (self.height() - bar_h) / 2.0
        if self._active:
            clr = QColor("#F8FAFC")
        elif self._hovered:
            clr = QColor(255, 255, 255, 140)
        else:
            clr = QColor(255, 255, 255, 76)
        p.setPen(Qt.NoPen)
        p.setBrush(clr)
        p.drawRoundedRect(QRectF(x, y, bar_w, bar_h), 2.0, 2.0)


class _LoginShowcasePanel(QWidget):
    """
    Left-side rounded atmospheric showcase panel with crossfading bespoke Plutus visuals,
    editorial Turkish taglines, and animated 3-slide pill indicators.
    """

    SLIDES = [
        (
            "slide_1.jpg",
            "Varlıklarını Tek Ekranda\nNetlikle Yönet",
            "BIST hisseleri, döviz ve değerli madenler tek yerel terminalde",
            "PORTFÖY TERMİNALİ",
        ),
        (
            "slide_2.jpg",
            "Canlı Fiyatlar ve\nAkıllı Temettü Takibi",
            "Teknik grafikler, maliyet çizgisi ve pasif gelir projeksiyonu",
            "BIST • FX • ALTIN",
        ),
        (
            "slide_3.jpg",
            "Yapay Zeka Destekli\nFinansal Asistan",
            "Ekran görüntüsünden hızlı aktarım ve anlık portföy yorumu",
            "PLUTUS AI",
        ),
    ]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedWidth(404)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        self._current_idx = 0
        self._prev_idx = 0
        self._fade_alpha = 1.0
        self._hovered = False
        self._pixmaps: list = []
        self._fade_anim = None

        self._load_pixmaps()
        self._build_overlay_ui()

        self._auto_timer = QTimer(self)
        self._auto_timer.setInterval(5200)
        self._auto_timer.timeout.connect(self._next_slide)
        self._auto_timer.start()

    def _load_pixmaps(self):
        self._pixmaps = []
        for fname, _, _, _ in self.SLIDES:
            path = resource_path("assets", "login", fname)
            pm = QPixmap(path)
            if pm.isNull():
                alt = resource_path("assets", "login", fname.replace(".jpg", ".png"))
                pm = QPixmap(alt)
            self._pixmaps.append(pm if not pm.isNull() else None)

    def _build_overlay_ui(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 24)
        lay.setSpacing(0)

        # Top bar: Plutus brand mark + translucent glass badge
        top_row = QHBoxLayout()
        top_row.setSpacing(9)

        crest = _PlutusCrestWidget(self)
        brand_lbl = QLabel("PLUTUS")
        brand_lbl.setStyleSheet(
            f"color: #F8FAFC; font-size: 15px; font-weight: 900; letter-spacing: 3.5px; "
            f"font-family: {SANS_FONT}; background: transparent; border: none;"
        )

        self.pill_badge = QLabel()
        self.pill_badge.setTextFormat(Qt.RichText)
        self.pill_badge.setText(f"<span style='color:{ACCENT_CYAN};'>●</span>&nbsp;&nbsp;PORTFÖY TERMİNALİ")
        self.pill_badge.setStyleSheet(
            "QLabel { background: rgba(11, 14, 20, 0.56); color: #CBD5E1; "
            "border: 1px solid rgba(255, 255, 255, 0.14); border-radius: 13px; "
            f"padding: 5px 12px; font-size: 10px; font-weight: 700; letter-spacing: 0.8px; font-family: {MONO_FONT}; }}"
        )

        top_row.addWidget(crest)
        top_row.addWidget(brand_lbl)
        top_row.addStretch()
        top_row.addWidget(self.pill_badge)
        lay.addLayout(top_row)

        lay.addStretch(1)

        # Bottom editorial tagline
        self.lbl_headline = QLabel(self.SLIDES[0][1])
        self.lbl_headline.setAlignment(Qt.AlignCenter)
        self.lbl_headline.setWordWrap(True)
        self.lbl_headline.setStyleSheet(
            f"color: #F8FAFC; font-size: 22px; font-weight: 700; font-family: {SANS_FONT}; "
            "background: transparent; border: none;"
        )

        self.lbl_caption = QLabel(self.SLIDES[0][2])
        self.lbl_caption.setAlignment(Qt.AlignCenter)
        self.lbl_caption.setWordWrap(True)
        self.lbl_caption.setStyleSheet(
            f"color: rgba(203, 213, 225, 0.84); font-size: 11.5px; font-weight: 500; "
            f"font-family: {SANS_FONT}; background: transparent; border: none;"
        )

        lay.addWidget(self.lbl_headline)
        lay.addSpacing(8)
        lay.addWidget(self.lbl_caption)
        lay.addSpacing(20)

        # 3-slide pill indicators (fixed-footprint, zero layout reflow)
        dots_row = QHBoxLayout()
        dots_row.setSpacing(6)
        dots_row.addStretch()
        self._pill_buttons = []
        for idx in range(len(self.SLIDES)):
            btn = _SlideIndicatorPill(active=(idx == 0), parent=self)
            btn.clicked.connect(lambda _, i=idx: self.go_to_slide(i, user_triggered=True))
            self._pill_buttons.append(btn)
            dots_row.addWidget(btn)
        dots_row.addStretch()
        lay.addLayout(dots_row)

        self._sync_pill_styles(animate=False)

    def _sync_pill_styles(self, animate: bool = True):
        for idx, btn in enumerate(self._pill_buttons):
            btn.set_active(idx == self._current_idx, animate=animate)

    def go_to_slide(self, idx: int, user_triggered: bool = False):
        if sip.isdeleted(self):
            return
        idx = idx % len(self.SLIDES)
        if idx == self._current_idx:
            if user_triggered:
                self._auto_timer.start()
            return

        self._prev_idx = self._current_idx
        self._current_idx = idx
        _, headline, caption, tag = self.SLIDES[idx]
        self.lbl_headline.setText(headline)
        self.lbl_caption.setText(caption)
        dot_clr = (ACCENT_CYAN, ACCENT_GOLD, "#A78BFA")[idx % 3]
        self.pill_badge.setText(f"<span style='color:{dot_clr};'>●</span>&nbsp;&nbsp;{tag}")
        self._sync_pill_styles(animate=True)

        if self._fade_anim is not None:
            self._fade_anim.stop()
        anim = QVariantAnimation(self)
        anim.setDuration(240)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.valueChanged.connect(self._on_fade_step)
        self._fade_anim = anim
        anim.start()

        if user_triggered:
            self._auto_timer.start()

    def _on_fade_step(self, val):
        self._fade_alpha = float(val)
        self.update()

    def _next_slide(self):
        if not self._hovered and not sip.isdeleted(self):
            self.go_to_slide(self._current_idx + 1, user_triggered=False)

    def enterEvent(self, event):
        self._hovered = True
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        super().leaveEvent(event)

    def stop_animations(self):
        if hasattr(self, "_auto_timer"):
            self._auto_timer.stop()
        if self._fade_anim is not None:
            self._fade_anim.stop()
        for btn in getattr(self, "_pill_buttons", ()):
            btn.stop_animation()

    def _draw_cover_pixmap(self, painter: QPainter, pm: QPixmap, rect: QRectF):
        tw, th = rect.width(), rect.height()
        if pm.width() <= 0 or pm.height() <= 0:
            return
        scale = max(tw / pm.width(), th / pm.height())
        sw = pm.width() * scale
        sh = pm.height() * scale
        dx = rect.x() + (tw - sw) / 2.0
        dy = rect.y() + (th - sh) / 2.0
        painter.drawPixmap(QRectF(dx, dy, sw, sh), pm, QRectF(0, 0, pm.width(), pm.height()))

    def _draw_fallback_art(self, painter: QPainter, rect: QRectF, slide_idx: int):
        """Procedural obsidian/cyan/gold dune fallback when external image assets are unavailable."""
        sky = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        palettes = [
            ("#0A1220", "#132238", "#0B0E14"),
            ("#0E111B", "#1C1B2E", "#0B0E14"),
            ("#09151E", "#102A3A", "#0B0E14"),
        ]
        c0, c1, c2 = palettes[slide_idx % len(palettes)]
        sky.setColorAt(0.0, QColor(c0))
        sky.setColorAt(0.52, QColor(c1))
        sky.setColorAt(1.0, QColor(c2))
        painter.fillRect(rect, QBrush(sky))

        # Subtle glowing orb near upper-mid horizon
        glow_x = rect.width() * (0.38 + 0.14 * slide_idx)
        glow_y = rect.height() * 0.42
        rad = QRadialGradient(glow_x, glow_y, rect.width() * 0.65)
        rad.setColorAt(0.0, QColor(56, 189, 248, 56 if slide_idx != 1 else 36))
        rad.setColorAt(0.45, QColor(251, 191, 36, 26 if slide_idx == 1 else 14))
        rad.setColorAt(1.0, QColor(11, 14, 20, 0))
        painter.fillRect(rect, QBrush(rad))

        # Smooth sculptural ridge waves
        w, h = rect.width(), rect.height()
        ridge1 = QPainterPath()
        ridge1.moveTo(0, h * 0.56)
        ridge1.cubicTo(w * 0.28, h * 0.41, w * 0.64, h * 0.60, w, h * 0.47)
        ridge1.lineTo(w, h)
        ridge1.lineTo(0, h)
        ridge1.closeSubpath()
        painter.fillPath(ridge1, QColor(15, 21, 33, 225))

        # Crisp luminous crest highlight
        crest = QPainterPath()
        crest.moveTo(0, h * 0.56)
        crest.cubicTo(w * 0.28, h * 0.41, w * 0.64, h * 0.60, w, h * 0.47)
        crest_grad = QLinearGradient(0, h * 0.45, w, h * 0.52)
        crest_grad.setColorAt(0.0, QColor(56, 189, 248, 25))
        crest_grad.setColorAt(0.45, QColor(56, 189, 248, 160))
        crest_grad.setColorAt(0.75, QColor(251, 191, 36, 120))
        crest_grad.setColorAt(1.0, QColor(251, 191, 36, 20))
        painter.setPen(QPen(QBrush(crest_grad), 1.6))
        painter.drawPath(crest)

        ridge2 = QPainterPath()
        ridge2.moveTo(0, h * 0.70)
        ridge2.cubicTo(w * 0.35, h * 0.58, w * 0.72, h * 0.72, w, h * 0.61)
        ridge2.lineTo(w, h)
        ridge2.lineTo(0, h)
        ridge2.closeSubpath()
        painter.fillPath(ridge2, QColor(11, 14, 20, 235))

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)

        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        clip = QPainterPath()
        clip.addRoundedRect(rect, 14.0, 14.0)
        p.setClipPath(clip)

        # Draw previous slide underneath during crossfade
        if self._fade_alpha < 1.0:
            prev_pm = self._pixmaps[self._prev_idx]
            if prev_pm is not None:
                self._draw_cover_pixmap(p, prev_pm, rect)
            else:
                self._draw_fallback_art(p, rect, self._prev_idx)

        # Draw active slide with crossfade opacity
        p.setOpacity(self._fade_alpha)
        cur_pm = self._pixmaps[self._current_idx]
        if cur_pm is not None:
            self._draw_cover_pixmap(p, cur_pm, rect)
        else:
            self._draw_fallback_art(p, rect, self._current_idx)
        p.setOpacity(1.0)

        # Top & bottom atmospheric scrims for effortless text legibility
        top_scrim = QLinearGradient(0, 0, 0, self.height() * 0.28)
        top_scrim.setColorAt(0.0, QColor(11, 14, 20, 165))
        top_scrim.setColorAt(1.0, QColor(11, 14, 20, 0))
        p.fillRect(rect, QBrush(top_scrim))

        bot_scrim = QLinearGradient(0, self.height() * 0.48, 0, self.height())
        bot_scrim.setColorAt(0.0, QColor(11, 14, 20, 0))
        bot_scrim.setColorAt(0.55, QColor(11, 14, 20, 195))
        bot_scrim.setColorAt(1.0, QColor(11, 14, 20, 242))
        p.fillRect(rect, QBrush(bot_scrim))

        # Subtle inner rim hairline
        p.setClipping(False)
        p.setPen(QPen(QColor(255, 255, 255, 28), 1.0))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(rect, 14.0, 14.0)


class LoginDialog(FramelessDialogBase):
    """
    Modern split-screen obsidian login / registration dialog with bespoke Plutus visual carousel,
    async AuthWorker & UserProfilesWorker, remember-last-user, and live password strength feedback.
    """

    _CTA_BTN_QSS = (
        "QPushButton { "
        "background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0EA5E9, stop:1 #0284C7); "
        "color: #FFFFFF; border: 1px solid rgba(56, 189, 248, 0.55); border-radius: 10px; "
        f"font-size: 13.5px; font-weight: 800; letter-spacing: 0.4px; font-family: {SANS_FONT}; }} "
        "QPushButton:hover { "
        "background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #38BDF8, stop:1 #0EA5E9); "
        "border-color: #7DD3FC; } "
        "QPushButton:pressed { background: #0369A1; } "
        "QPushButton:disabled { background: #18202C; color: #64748B; border-color: rgba(255,255,255,0.06); }"
    )

    _PROFILE_BTN_IDLE = (
        "QPushButton { background: #161C28; color: #E2E8F0; border: 1px solid rgba(255, 255, 255, 0.10); "
        f"border-radius: 10px; padding: 0 12px; font-size: 12.5px; font-weight: 700; font-family: {SANS_FONT}; }} "
        "QPushButton:hover { background: #1D2636; border-color: rgba(56, 189, 248, 0.50); color: #FFFFFF; }"
    )

    _PROFILE_BTN_ACTIVE = (
        "QPushButton { background: rgba(14, 165, 233, 0.16); color: #F8FAFC; border: 1.5px solid #38BDF8; "
        f"border-radius: 10px; padding: 0 12px; font-size: 12.5px; font-weight: 800; font-family: {SANS_FONT}; }}"
    )

    def __init__(self, engine, parent=None):
        super().__init__(parent=parent, width=880, height=564, fixed=True)
        self.engine = engine
        self.result_username = ""
        self.result_user_id = 0
        self._intro_played = False
        self._shake_anim = None
        self._shake_origin = None
        self._profile_buttons: dict = {}
        self._all_profiles: list = []

        self.setWindowTitle("Plutus — Giriş")
        self.setModal(True)

        # Refined 18px outer shell
        t = get_theme()
        self.shell.setStyleSheet(
            f"""
            QFrame#DialogShell {{
                background-color: {t['bg_surface']};
                border: 1px solid {t['border_strong']};
                border-top: 1px solid {t['border_top_glow']};
                border-radius: 18px;
            }}
            """
        )
        self.body_layout.setContentsMargins(14, 14, 14, 14)
        self.body_layout.setSpacing(0)

        split_row = QHBoxLayout()
        split_row.setContentsMargins(0, 0, 0, 0)
        split_row.setSpacing(0)

        # ── Left Visual Showcase Panel ──
        self.showcase = _LoginShowcasePanel(self)
        split_row.addWidget(self.showcase)

        # ── Right Auth Form Panel ──
        right_panel = QWidget(self)
        right_panel.setStyleSheet("background: transparent;")
        right_lay = QVBoxLayout(right_panel)
        right_lay.setContentsMargins(38, 6, 26, 20)
        right_lay.setSpacing(0)

        # Window controls row
        ctrl_row = QHBoxLayout()
        ctrl_row.setSpacing(4)
        ctrl_row.addStretch()
        ctrl_qss = (
            f"QPushButton {{ background: transparent; border: none; font-size: 14px; color: {t['text_muted']}; border-radius: 7px; }} "
            f"QPushButton:hover {{ background: {t['bg_elevated']}; color: {t['text_primary']}; }} "
            f"QPushButton:focus {{ border: 1.5px solid {t['accent_cyan']}; outline: none; }}"
        )
        btn_min = QPushButton("−")
        btn_min.setFixedSize(28, 28)
        btn_min.setCursor(Qt.PointingHandCursor)
        btn_min.setFocusPolicy(Qt.TabFocus)
        btn_min.setStyleSheet(ctrl_qss)
        btn_min.clicked.connect(self.showMinimized)

        btn_close = QPushButton("✕")
        btn_close.setFixedSize(28, 28)
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setFocusPolicy(Qt.TabFocus)
        btn_close.setStyleSheet(ctrl_qss + f" QPushButton:hover {{ background: {t['accent_crimson']}; color: white; }}")
        btn_close.clicked.connect(self.reject)

        ctrl_row.addWidget(btn_min)
        ctrl_row.addWidget(btn_close)
        right_lay.addLayout(ctrl_row)
        right_lay.addSpacing(14)

        # Editorial Form Heading & Inline Mode Switch
        self.lbl_heading = QLabel("Tekrar Hoş Geldiniz")
        self.lbl_heading.setStyleSheet(
            f"color: {t['text_primary']}; font-size: 27px; font-weight: 800; letter-spacing: -0.4px; "
            f"font-family: {SANS_FONT}; background: transparent; border: none;"
        )

        self.lbl_switch_hint = QLabel()
        self.lbl_switch_hint.setTextFormat(Qt.RichText)
        self.lbl_switch_hint.setOpenExternalLinks(False)
        self.lbl_switch_hint.setCursor(Qt.PointingHandCursor)
        self.lbl_switch_hint.setStyleSheet(
            f"color: {t['text_secondary']}; font-size: 12.5px; font-family: {SANS_FONT}; background: transparent; border: none;"
        )
        self.lbl_switch_hint.linkActivated.connect(self._on_mode_link)

        right_lay.addWidget(self.lbl_heading)
        right_lay.addSpacing(6)
        right_lay.addWidget(self.lbl_switch_hint)
        right_lay.addSpacing(26)

        # Stacked Login / Register Forms
        self.stack = QStackedWidget()
        self.stack.setStyleSheet("background: transparent;")
        self.stack.addWidget(self._build_login_panel())
        self.stack.addWidget(self._build_register_panel())
        right_lay.addWidget(self.stack, 1)

        split_row.addWidget(right_panel, 1)
        self.body_layout.addLayout(split_row, 1)

        # Load non-sensitive login prefs (remember last username)
        prefs = load_login_prefs()
        self.chk_remember.setChecked(prefs.get("remember_me", True))
        if prefs.get("remember_me", True) and prefs.get("last_username"):
            self.inp_user.setText(prefs["last_username"])

        self._update_mode_header(0)
        self._load_local_profiles()

        # Center on active screen
        screen = QGuiApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            self.move(geo.center() - QPoint(self.width() // 2, self.height() // 2))

    def showEvent(self, event):
        super().showEvent(event)
        if not self._intro_played:
            self._intro_played = True
            self.setWindowOpacity(0.0)
            self._fade_anim = QPropertyAnimation(self, b"windowOpacity", self)
            self._fade_anim.setDuration(220)
            self._fade_anim.setEasingCurve(QEasingCurve.OutCubic)
            self._fade_anim.setStartValue(0.0)
            self._fade_anim.setEndValue(1.0)
            self._fade_anim.start()
            if self.inp_user.text().strip():
                self.inp_pass.setFocus()
            else:
                self.inp_user.setFocus()

    def _make_divider(self, label_text: str) -> QHBoxLayout:
        t = get_theme()
        row = QHBoxLayout()
        row.setSpacing(12)
        for side in range(2):
            line = QFrame()
            line.setFixedHeight(1)
            line.setStyleSheet(f"background: {t['border_hairline']}; border: none;")
            if side == 0:
                row.addWidget(line, 1)
                lbl = QLabel(label_text)
                lbl.setStyleSheet(
                    f"color: {t['text_muted']}; font-size: 11px; font-weight: 600; font-family: {SANS_FONT}; "
                    "background: transparent; border: none;"
                )
                row.addWidget(lbl)
            else:
                row.addWidget(line, 1)
        return row

    def _build_login_panel(self) -> QWidget:
        w = QWidget()
        w.setStyleSheet("background: transparent;")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        self.inp_user = QLineEdit()
        self.inp_user.setPlaceholderText("Kullanıcı adınız")
        self.inp_user.returnPressed.connect(self.inp_pass_focus)
        self.inp_user.textChanged.connect(self._sync_active_profile_highlight)
        user_row = _AuthInputRow(self.inp_user, is_password=False, parent=w)

        self.inp_pass = QLineEdit()
        self.inp_pass.setPlaceholderText("Şifreniz")
        self.inp_pass.returnPressed.connect(self._do_login)
        pass_row = _AuthInputRow(self.inp_pass, is_password=True, parent=w)

        # Remember-me row
        opt_row = QHBoxLayout()
        opt_row.setContentsMargins(2, 0, 2, 0)
        self.chk_remember = _ObsidianCheckBox("Son kullanıcıyı hatırla", w)
        opt_row.addWidget(self.chk_remember)
        opt_row.addStretch()

        # Styled error alert banner
        self.lbl_login_err = QLabel("")
        self.lbl_login_err.setWordWrap(True)
        self.lbl_login_err.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.lbl_login_err.setStyleSheet(
            "QLabel { background: rgba(239, 68, 68, 0.12); color: #FCA5A5; "
            "border: 1px solid rgba(239, 68, 68, 0.34); border-radius: 8px; "
            "padding: 7px 11px; font-size: 11.5px; font-weight: 600; }"
        )
        self.lbl_login_err.setVisible(False)

        self.btn_login = QPushButton("Giriş Yap")
        self.btn_login.setFixedHeight(46)
        self.btn_login.setCursor(Qt.PointingHandCursor)
        self.btn_login.setStyleSheet(self._CTA_BTN_QSS)
        self.btn_login.clicked.connect(self._do_login)

        lay.addWidget(user_row)
        lay.addSpacing(12)
        lay.addWidget(pass_row)
        lay.addSpacing(14)
        lay.addLayout(opt_row)
        lay.addSpacing(12)
        lay.addWidget(self.lbl_login_err)
        lay.addSpacing(8)
        lay.addWidget(self.btn_login)
        lay.addSpacing(24)
        lay.addLayout(self._make_divider("kayıtlı profiller"))
        lay.addSpacing(14)

        # Quick-select profile pills container (populated asynchronously by UserProfilesWorker)
        self.profiles_box = QWidget(w)
        self.profiles_box.setStyleSheet("background: transparent;")
        self.profiles_row = QHBoxLayout(self.profiles_box)
        self.profiles_row.setContentsMargins(0, 0, 0, 0)
        self.profiles_row.setSpacing(10)

        lbl_loading = QLabel("Yerel profiller yükleniyor...")
        lbl_loading.setAlignment(Qt.AlignCenter)
        lbl_loading.setFixedHeight(42)
        lbl_loading.setStyleSheet(
            f"color: {get_theme()['text_muted']}; font-size: 11.5px; background: transparent; border: none;"
        )
        self.profiles_row.addWidget(lbl_loading)

        lay.addWidget(self.profiles_box)
        lay.addStretch(1)
        return w

    def _build_register_panel(self) -> QWidget:
        w = QWidget()
        w.setStyleSheet("background: transparent;")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        self.inp_reg_user = QLineEdit()
        self.inp_reg_user.setPlaceholderText("Kullanıcı adı belirleyin")
        self.inp_reg_user.returnPressed.connect(lambda: self.inp_reg_pass.setFocus())
        reg_user_row = _AuthInputRow(self.inp_reg_user, is_password=False, parent=w)

        self.inp_reg_pass = QLineEdit()
        self.inp_reg_pass.setPlaceholderText("Şifre oluşturun")
        self.inp_reg_pass.returnPressed.connect(lambda: self.inp_reg_pass2.setFocus())
        self.inp_reg_pass.textChanged.connect(self._update_password_strength)
        reg_pass1_row = _AuthInputRow(self.inp_reg_pass, is_password=True, parent=w)

        # Compact 3-segment live password strength indicator
        self.strength_wrap = QWidget(w)
        self.strength_wrap.setStyleSheet("background: transparent;")
        str_lay = QHBoxLayout(self.strength_wrap)
        str_lay.setContentsMargins(2, 4, 2, 0)
        str_lay.setSpacing(6)
        self._strength_bars = []
        for _ in range(3):
            bar = QFrame()
            bar.setFixedHeight(3)
            bar.setStyleSheet("background: rgba(255, 255, 255, 0.08); border-radius: 1.5px; border: none;")
            self._strength_bars.append(bar)
            str_lay.addWidget(bar, 1)
        self.lbl_strength = QLabel("")
        self.lbl_strength.setFixedWidth(56)
        self.lbl_strength.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.lbl_strength.setStyleSheet(
            f"color: {get_theme()['text_muted']}; font-size: 10.5px; font-weight: 700; background: transparent; border: none;"
        )
        str_lay.addWidget(self.lbl_strength)
        self.strength_wrap.setVisible(False)

        self.inp_reg_pass2 = QLineEdit()
        self.inp_reg_pass2.setPlaceholderText("Şifreyi onaylayın")
        self.inp_reg_pass2.returnPressed.connect(self._do_register)
        reg_pass2_row = _AuthInputRow(self.inp_reg_pass2, is_password=True, parent=w)

        self.lbl_reg_msg = QLabel("")
        self.lbl_reg_msg.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.lbl_reg_msg.setWordWrap(True)
        self.lbl_reg_msg.setVisible(False)

        self.btn_register = QPushButton("Hesap Oluştur")
        self.btn_register.setFixedHeight(46)
        self.btn_register.setCursor(Qt.PointingHandCursor)
        self.btn_register.setStyleSheet(self._CTA_BTN_QSS)
        self.btn_register.clicked.connect(self._do_register)

        lay.addWidget(reg_user_row)
        lay.addSpacing(12)
        lay.addWidget(reg_pass1_row)
        lay.addWidget(self.strength_wrap)
        lay.addSpacing(12)
        lay.addWidget(reg_pass2_row)
        lay.addSpacing(12)
        lay.addWidget(self.lbl_reg_msg)
        lay.addSpacing(8)
        lay.addWidget(self.btn_register)
        lay.addSpacing(20)
        lay.addLayout(self._make_divider("yerel güvenlik güvencesi"))
        lay.addSpacing(12)

        # Two crisp trust pills matching the balanced two-column bottom rhythm
        trust_row = QHBoxLayout()
        trust_row.setSpacing(10)
        for text in ("🔒  %100 Çevrimdışı Veri", "🛡️  PBKDF2-HMAC Koruması"):
            pill = QLabel(text)
            pill.setAlignment(Qt.AlignCenter)
            pill.setFixedHeight(40)
            pill.setStyleSheet(
                "QLabel { background: #161C28; color: #94A3B8; border: 1px solid rgba(255, 255, 255, 0.08); "
                f"border-radius: 10px; font-size: 11px; font-weight: 600; font-family: {SANS_FONT}; }}"
            )
            trust_row.addWidget(pill, 1)
        lay.addLayout(trust_row)
        lay.addStretch(1)
        return w

    def inp_pass_focus(self):
        self.inp_pass.setFocus()

    def _load_local_profiles(self):
        if not self.engine:
            self._populate_profile_buttons([])
            return
        w = UserProfilesWorker(self.engine, limit=8, parent=self)
        w.profiles_ready.connect(self._populate_profile_buttons)
        self.worker_manager.start(w)

    def _populate_profile_buttons(self, usernames: list):
        if sip.isdeleted(self) or sip.isdeleted(self.profiles_box):
            return
        self._raw_profiles = list(usernames or [])
        hidden_set = {h.lower() for h in load_login_prefs().get("hidden_profiles", [])}
        self._all_profiles = [u for u in self._raw_profiles if u.lower() not in hidden_set]
        self._hidden_count = len(self._raw_profiles) - len(self._all_profiles)
        self._profile_buttons.clear()
        while self.profiles_row.count():
            item = self.profiles_row.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

        if not self._all_profiles:
            if self._hidden_count > 0:
                btn_restore = QPushButton(f"Gizlenen Profilleri Göster ({self._hidden_count})")
                btn_restore.setFixedHeight(42)
                btn_restore.setCursor(Qt.PointingHandCursor)
                btn_restore.setStyleSheet(self._PROFILE_BTN_IDLE)
                btn_restore.clicked.connect(self._restore_all_hidden_profiles)
                self.profiles_row.addWidget(btn_restore, 1)
            else:
                btn_first = QPushButton("İlk Yerel Profilinizi Oluşturun  →")
                btn_first.setFixedHeight(42)
                btn_first.setCursor(Qt.PointingHandCursor)
                btn_first.setStyleSheet(self._PROFILE_BTN_IDLE)
                btn_first.clicked.connect(lambda: self._switch(1))
                self.profiles_row.addWidget(btn_first, 1)
            return

        visible = self._all_profiles[:2]
        profile_accents = (ACCENT_CYAN, ACCENT_GOLD)
        for idx, uname in enumerate(visible):
            dot_clr = profile_accents[idx % len(profile_accents)]
            btn = _ProfilePillButton(uname, dot_clr, self.profiles_box)
            btn.clicked.connect(lambda _, u=uname: self._select_profile(u))
            btn.remove_requested.connect(self._prompt_remove_profile)
            self._profile_buttons[uname.lower()] = btn
            self.profiles_row.addWidget(btn, 1)

        overflow_count = max(0, len(self._all_profiles) - 2)
        if overflow_count > 0 or self._hidden_count > 0:
            more_lbl = f"+{overflow_count}" if overflow_count > 0 else "•••"
            btn_more = QPushButton(more_lbl)
            btn_more.setFixedSize(46, 42)
            btn_more.setCursor(Qt.PointingHandCursor)
            btn_more.setToolTip("Diğer profilleri göster veya yönet")
            btn_more.setStyleSheet(self._PROFILE_BTN_IDLE)
            btn_more.clicked.connect(lambda _, b=btn_more: self._open_more_profiles_menu(b))
            self.profiles_row.addWidget(btn_more)

        self._sync_active_profile_highlight(self.inp_user.text())

    def _open_more_profiles_menu(self, anchor: QPushButton):
        menu = PlutusMenu(self)
        overflow = self._all_profiles[2:]
        for uname in overflow:
            act = menu.addAction(f"●  {uname}")
            act.triggered.connect(lambda _, u=uname: self._select_profile(u))
        if overflow:
            menu.addSeparator()
            for uname in overflow:
                act_rm = menu.addAction(f"✕  '{uname}' profilini kaldır...")
                act_rm.triggered.connect(lambda _, u=uname: self._prompt_remove_profile(u))
        if self._hidden_count > 0:
            if overflow:
                menu.addSeparator()
            act_rest = menu.addAction(f"↺  Gizlenen profilleri göster ({self._hidden_count})")
            act_rest.triggered.connect(self._restore_all_hidden_profiles)
        menu.exec_(anchor.mapToGlobal(QPoint(0, anchor.height() + 4)))

    def _prompt_remove_profile(self, username: str):
        dlg = _RemoveProfileDialog(username, self)
        if dlg.exec_() != _RemoveProfileDialog.Accepted:
            return
        if dlg.choice == "hide":
            hide_login_profile(username)
            if self.inp_user.text().strip().lower() == username.lower():
                self.inp_user.clear()
                self.inp_pass.clear()
            self._populate_profile_buttons(getattr(self, "_raw_profiles", self._all_profiles))
        elif dlg.choice == "delete":
            if not self.engine or self.worker_manager.has_running(DeleteProfileWorker):
                return
            w = DeleteProfileWorker(self.engine, username, self)
            w.delete_finished.connect(self._on_profile_deleted)
            self.worker_manager.start(w)

    def _on_profile_deleted(self, username: str, ok: bool, err_msg: str):
        if sip.isdeleted(self):
            return
        if ok:
            unhide_login_profile(username)
            prefs = load_login_prefs()
            if prefs.get("last_username", "").lower() == username.lower():
                save_login_prefs(prefs.get("remember_me", True), "")
            if self.inp_user.text().strip().lower() == username.lower():
                self.inp_user.clear()
                self.inp_pass.clear()
            self._load_local_profiles()
        elif err_msg:
            self._show_login_err(err_msg)

    def _restore_all_hidden_profiles(self):
        restore_hidden_profiles()
        self._populate_profile_buttons(getattr(self, "_raw_profiles", []))

    def _select_profile(self, username: str):
        self.inp_user.setText(username)
        self.lbl_login_err.setVisible(False)
        self.inp_pass.clear()
        self.inp_pass.setFocus()
        self._sync_active_profile_highlight(username)

    def _sync_active_profile_highlight(self, text: str):
        cur = (text or "").strip().lower()
        for uname_low, btn in list(self._profile_buttons.items()):
            if sip.isdeleted(btn):
                continue
            btn.set_active(bool(cur and cur == uname_low))

    def _update_password_strength(self, pw: str):
        if not pw:
            self.strength_wrap.setVisible(False)
            return
        self.strength_wrap.setVisible(True)
        score = 0
        if len(pw) >= 6:
            score += 1
        if len(pw) >= 8 and any(c.isdigit() for c in pw):
            score += 1
        if len(pw) >= 10 and any(c.isupper() for c in pw) and any(not c.isalnum() for c in pw):
            score += 1
        level = max(1, min(3, score)) if len(pw) >= 4 else 1
        colors = {1: "#EF4444", 2: "#FBBF24", 3: ACCENT_EMERALD}
        labels = {1: "Zayıf", 2: "Orta", 3: "Güçlü"}
        clr = colors[level]
        for idx, bar in enumerate(self._strength_bars):
            fill = clr if idx < level else "rgba(255, 255, 255, 0.08)"
            bar.setStyleSheet(f"background: {fill}; border-radius: 1.5px; border: none;")
        self.lbl_strength.setText(labels[level])
        self.lbl_strength.setStyleSheet(
            f"color: {clr}; font-size: 10.5px; font-weight: 700; background: transparent; border: none;"
        )

    def _on_mode_link(self, href: str):
        self._switch(1 if href == "register" else 0)

    def _update_mode_header(self, idx: int):
        if idx == 0:
            self.lbl_heading.setText("Tekrar Hoş Geldiniz")
            self.lbl_switch_hint.setText(
                "Henüz hesabınız yok mu? &nbsp;"
                "<a href='register' style='color:#38BDF8; text-decoration:none; font-weight:700;'>Hesap oluştur</a>"
            )
        else:
            self.lbl_heading.setText("Hesap Oluştur")
            self.lbl_switch_hint.setText(
                "Zaten hesabınız var mı? &nbsp;"
                "<a href='login' style='color:#38BDF8; text-decoration:none; font-weight:700;'>Giriş yap</a>"
            )

    def _switch(self, idx: int):
        if sip.isdeleted(self) or sip.isdeleted(self.stack):
            return
        self.lbl_login_err.setVisible(False)
        self.lbl_reg_msg.setVisible(False)
        self._update_mode_header(idx)
        self.stack.setCurrentIndex(idx)
        if idx == 0:
            if self.inp_user.text().strip():
                self.inp_pass.setFocus()
            else:
                self.inp_user.setFocus()
        else:
            self.inp_reg_user.setFocus()

    def _do_login(self):
        if self.worker_manager.has_running(AuthWorker):
            return
        u = self.inp_user.text().strip()
        p = self.inp_pass.text()
        if not u or not p:
            self._show_login_err("Kullanıcı adı ve şifre alanları boş bırakılamaz.")
            return
        self.lbl_login_err.setVisible(False)
        self.btn_login.setEnabled(False)
        self.btn_login.setText("Doğrulanıyor...")
        w = AuthWorker(self.engine, "login", u, p, self)
        w.auth_result.connect(lambda act, ok, uid, msg, uname=u: self._on_auth_result(act, ok, uid, msg, uname))
        self.worker_manager.start(w)

    def _do_register(self):
        if self.worker_manager.has_running(AuthWorker):
            return
        u = self.inp_reg_user.text().strip()
        p = self.inp_reg_pass.text()
        p2 = self.inp_reg_pass2.text()
        if not u or not p:
            self._show_reg_msg("Kullanıcı adı ve şifre boş bırakılamaz.", ok=False)
            return
        if p != p2:
            self._show_reg_msg("Girdiğiniz şifreler eşleşmiyor.", ok=False)
            return
        self.lbl_reg_msg.setVisible(False)
        self.btn_register.setEnabled(False)
        self.btn_register.setText("Hesap oluşturuluyor...")
        w = AuthWorker(self.engine, "register", u, p, self)
        w.auth_result.connect(lambda act, ok, uid, msg, uname=u: self._on_auth_result(act, ok, uid, msg, uname))
        self.worker_manager.start(w)

    def _on_auth_result(self, action: str, ok: bool, uid, msg: str, username: str):
        if sip.isdeleted(self):
            return
        if action == "login":
            self.btn_login.setEnabled(True)
            self.btn_login.setText("Giriş Yap")
            if ok and uid is not None:
                unhide_login_profile(username)
                save_login_prefs(self.chk_remember.isChecked(), username)
                self.result_username = username
                self.result_user_id = int(uid)
                self.accept()
            else:
                self._show_login_err(msg or "Kullanıcı adı veya şifre hatalı.")
                self.inp_pass.clear()
                self.inp_pass.setFocus()
        else:
            self.btn_register.setEnabled(True)
            self.btn_register.setText("Hesap Oluştur")
            if ok:
                self._show_reg_msg(msg, ok=True)
                self.inp_user.setText(username)
                self.inp_pass.clear()
                self.inp_reg_pass.clear()
                self.inp_reg_pass2.clear()
                self._load_local_profiles()
                QTimer.singleShot(1050, lambda: self._switch(0) if not sip.isdeleted(self) else None)
            else:
                self._show_reg_msg(msg, ok=False)

    def _show_login_err(self, msg: str):
        self.lbl_login_err.setText("⚠  " + msg)
        self.lbl_login_err.setVisible(True)
        self._shake()

    def _show_reg_msg(self, msg: str, ok: bool = False):
        if ok:
            self.lbl_reg_msg.setStyleSheet(
                "QLabel { background: rgba(16, 185, 129, 0.12); color: #6EE7B7; "
                "border: 1px solid rgba(16, 185, 129, 0.35); border-radius: 8px; "
                "padding: 7px 11px; font-size: 11.5px; font-weight: 600; }"
            )
            self.lbl_reg_msg.setText("✓  " + msg)
        else:
            self.lbl_reg_msg.setStyleSheet(
                "QLabel { background: rgba(239, 68, 68, 0.12); color: #FCA5A5; "
                "border: 1px solid rgba(239, 68, 68, 0.34); border-radius: 8px; "
                "padding: 7px 11px; font-size: 11.5px; font-weight: 600; }"
            )
            self.lbl_reg_msg.setText("⚠  " + msg)
        self.lbl_reg_msg.setVisible(True)
        if not ok:
            self._shake()

    def _shake(self):
        if self._shake_anim is not None and self._shake_anim.state() == QPropertyAnimation.Running:
            self._shake_anim.stop()
            orig = self._shake_origin if self._shake_origin is not None else self.pos()
        else:
            orig = self.pos()
            self._shake_origin = orig
        anim = QPropertyAnimation(self, b"pos", self)
        anim.setDuration(220)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        dx = 7
        anim.setKeyValueAt(0.0, orig)
        anim.setKeyValueAt(0.2, orig + QPoint(-dx, 0))
        anim.setKeyValueAt(0.45, orig + QPoint(dx, 0))
        anim.setKeyValueAt(0.7, orig + QPoint(-dx // 2, 0))
        anim.setKeyValueAt(1.0, orig)

        def _clear_origin(_a=anim):
            if self._shake_anim is _a:
                self._shake_origin = None

        anim.finished.connect(_clear_origin)
        self._shake_anim = anim
        anim.start()

    def done(self, result):
        if hasattr(self, "showcase") and not sip.isdeleted(self.showcase):
            self.showcase.stop_animations()
        super().done(result)

    def closeEvent(self, event):
        if hasattr(self, "showcase") and not sip.isdeleted(self.showcase):
            self.showcase.stop_animations()
        super().closeEvent(event)


class PremiumSplashScreen(QWidget):
    """
    Zero-Chromium, 60 FPS pure-QPainter Obsidian Glass splash screen featuring the real Plutus app icon
    with smooth entrance scale, expanding cyan/gold halo ring, diagonal glass sheen, shimmer wordmark,
    and progressive status bar. Skippable on click or Esc/Space/Enter.
    """
    animation_finished = pyqtSignal()

    def __init__(self, duration_ms: int = 2100):
        super().__init__()
        self._duration_ms = max(600, int(duration_ms or 2100))
        self._progress = 0.0
        self._fading = False
        self._finished_emitted = False
        self._fade_anim = None

        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.setFixedSize(460, 316)

        self._icon_pixmap = self._load_app_icon_pixmap()

        screen = QGuiApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            self.move(geo.center() - QPoint(self.width() // 2, self.height() // 2))

        self._timeline = QVariantAnimation(self)
        self._timeline.setDuration(self._duration_ms)
        self._timeline.setStartValue(0.0)
        self._timeline.setEndValue(1.0)
        self._timeline.setEasingCurve(QEasingCurve.Linear)
        self._timeline.valueChanged.connect(self._on_tick)
        self._timeline.finished.connect(self.fade_out)
        self._timeline.start()

    @staticmethod
    def _load_app_icon_pixmap():
        """Loads the crisp 256x256 frame of app_icon.ico via QIcon (never the 16x16 ICO entry)."""
        icon_path = resource_path("app_icon.ico")
        if os.path.exists(icon_path):
            ico = QIcon(icon_path)
            pm = ico.pixmap(256, 256)
            if not pm.isNull() and pm.width() >= 64:
                return pm
            pm_raw = QPixmap(icon_path)
            if not pm_raw.isNull():
                return pm_raw
        return None

    def _on_tick(self, value):
        if sip.isdeleted(self):
            return
        self._progress = float(value)
        self.update()

    @staticmethod
    def _clamp01(v: float) -> float:
        return 0.0 if v < 0.0 else (1.0 if v > 1.0 else v)

    @classmethod
    def _ease_out_cubic(cls, x: float) -> float:
        x = cls._clamp01(x)
        return 1.0 - (1.0 - x) ** 3

    @classmethod
    def _ease_out_back(cls, x: float) -> float:
        x = cls._clamp01(x)
        c1 = 1.45
        c3 = c1 + 1.0
        return 1.0 + c3 * ((x - 1.0) ** 3) + c1 * ((x - 1.0) ** 2)

    def _draw_fallback_emblem(self, p: QPainter, rect: QRectF):
        """Crisp geometric fallback if app_icon.ico is missing."""
        grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
        grad.setColorAt(0.0, QColor("#0E2238"))
        grad.setColorAt(1.0, QColor("#091320"))
        p.setBrush(QBrush(grad))
        p.setPen(QPen(QColor(56, 189, 248, 130), 1.5))
        p.drawRoundedRect(rect, 22.0, 22.0)

        mark_grad = QLinearGradient(rect.left() + 26, rect.top() + 20, rect.right() - 24, rect.bottom() - 20)
        mark_grad.setColorAt(0.0, QColor(ACCENT_CYAN))
        mark_grad.setColorAt(1.0, QColor(ACCENT_GOLD))
        p.setPen(QPen(QBrush(mark_grad), 5.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        cx, cy = rect.center().x(), rect.center().y()
        path = QPainterPath()
        path.moveTo(cx - 18, cy + 26)
        path.lineTo(cx - 18, cy - 26)
        path.lineTo(cx + 6, cy - 26)
        path.cubicTo(cx + 26, cy - 26, cx + 26, cy + 4, cx + 6, cy + 4)
        path.lineTo(cx - 16, cy + 4)
        p.drawPath(path)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)

        w, h = float(self.width()), float(self.height())
        t = self._progress
        card = QRectF(1.0, 1.0, w - 2.0, h - 2.0)

        # ── 1. Obsidian Glass Card Shell ──
        clip = QPainterPath()
        clip.addRoundedRect(card, 20.0, 20.0)
        p.setClipPath(clip)

        bg_grad = QLinearGradient(0, 0, 0, h)
        bg_grad.setColorAt(0.0, QColor("#121926"))
        bg_grad.setColorAt(0.55, QColor("#0D121C"))
        bg_grad.setColorAt(1.0, QColor("#090C12"))
        p.fillRect(card, QBrush(bg_grad))

        # Subtle atmospheric breathing cyan/gold aurora behind icon
        cx = w / 2.0
        icon_cy = 108.0
        breath = 0.72 + 0.28 * math.sin(t * math.pi)
        aura = QRadialGradient(cx, icon_cy, 155.0)
        aura.setColorAt(0.0, QColor(56, 189, 248, int(46 * breath)))
        aura.setColorAt(0.42, QColor(251, 191, 36, int(20 * breath)))
        aura.setColorAt(1.0, QColor(11, 14, 20, 0))
        p.fillRect(card, QBrush(aura))

        # Top glass edge luminance highlight
        top_glow = QLinearGradient(w * 0.15, 0, w * 0.85, 0)
        top_glow.setColorAt(0.0, QColor(255, 255, 255, 0))
        top_glow.setColorAt(0.5, QColor(255, 255, 255, 58))
        top_glow.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.setPen(QPen(QBrush(top_glow), 1.4))
        p.drawLine(QPointF(w * 0.14, 1.5), QPointF(w * 0.86, 1.5))

        # ── 2. Expanding Halo Pulse Ring (t in 0.20..0.85) ──
        if 0.20 <= t <= 0.86:
            ht = self._ease_out_cubic((t - 0.20) / 0.66)
            ring_sz = 104.0 + ht * 56.0
            ring_alpha = int((1.0 - ht) * 115)
            ring_rect = QRectF(cx - ring_sz / 2.0, icon_cy - ring_sz / 2.0, ring_sz, ring_sz)
            ring_grad = QLinearGradient(ring_rect.topLeft(), ring_rect.bottomRight())
            ring_grad.setColorAt(0.0, QColor(56, 189, 248, ring_alpha))
            ring_grad.setColorAt(1.0, QColor(251, 191, 36, ring_alpha))
            p.setPen(QPen(QBrush(ring_grad), 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(ring_rect, ring_sz * 0.22, ring_sz * 0.22)

        # ── 3. Animated Plutus App Icon + Diagonal Specular Sheen ──
        enter_t = self._clamp01(t / 0.24)
        scale = 0.82 + 0.18 * self._ease_out_back(enter_t)
        lift_y = (1.0 - self._ease_out_cubic(enter_t)) * 12.0
        float_y = -2.6 * math.sin(max(0.0, t - 0.24) * math.pi * 2.2) if t > 0.24 else 0.0
        icon_alpha = self._ease_out_cubic(enter_t)

        icon_sz = 104.0 * scale
        icon_rect = QRectF(cx - icon_sz / 2.0, icon_cy - icon_sz / 2.0 + lift_y + float_y, icon_sz, icon_sz)
        icon_radius = icon_sz * 0.22

        p.save()
        p.setOpacity(icon_alpha)
        icon_clip = QPainterPath()
        icon_clip.addRoundedRect(icon_rect, icon_radius, icon_radius)
        p.setClipPath(icon_clip)

        if self._icon_pixmap is not None:
            p.drawPixmap(icon_rect, self._icon_pixmap, QRectF(0, 0, self._icon_pixmap.width(), self._icon_pixmap.height()))
        else:
            self._draw_fallback_emblem(p, icon_rect)

        # Diagonal glass sheen sweeping across the icon (t in 0.26..0.72)
        if 0.26 <= t <= 0.72:
            st = self._ease_out_cubic((t - 0.26) / 0.46)
            sweep_x = icon_rect.left() - icon_sz * 0.8 + st * (icon_sz * 2.6)
            sheen = QLinearGradient(sweep_x - 28.0, icon_rect.top(), sweep_x + 28.0, icon_rect.bottom())
            sheen.setColorAt(0.0, QColor(255, 255, 255, 0))
            sheen.setColorAt(0.45, QColor(255, 255, 255, 86))
            sheen.setColorAt(0.62, QColor(56, 189, 248, 48))
            sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.fillRect(icon_rect, QBrush(sheen))

        p.setClipping(False)
        p.setClipPath(clip)
        p.setPen(QPen(QColor(255, 255, 255, 48), 1.1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(icon_rect, icon_radius, icon_radius)
        p.restore()

        # ── 4. Shimmer PLUTUS Wordmark & Subtitle ──
        text_t = self._ease_out_cubic((t - 0.10) / 0.26)
        text_dy = (1.0 - text_t) * 8.0
        p.save()
        p.setOpacity(text_t)

        title_font = QFont("Segoe UI")
        title_font.setPointSizeF(20.0)
        title_font.setWeight(85)
        title_font.setLetterSpacing(QFont.AbsoluteSpacing, 7.5)
        p.setFont(title_font)

        shimmer_cx = w * (0.15 + 0.70 * t)
        title_grad = QLinearGradient(shimmer_cx - 90.0, 0, shimmer_cx + 90.0, 0)
        title_grad.setColorAt(0.0, QColor("#E2E8F0"))
        title_grad.setColorAt(0.45, QColor("#FFFFFF"))
        title_grad.setColorAt(0.62, QColor(ACCENT_GOLD))
        title_grad.setColorAt(1.0, QColor("#E2E8F0"))
        p.setPen(QPen(QBrush(title_grad), 1.0))
        p.drawText(QRectF(0, 178.0 + text_dy, w, 34.0), Qt.AlignCenter, "PLUTUS")

        sub_font = QFont("Segoe UI")
        sub_font.setPointSizeF(8.2)
        sub_font.setWeight(65)
        sub_font.setLetterSpacing(QFont.AbsoluteSpacing, 2.8)
        p.setFont(sub_font)
        p.setPen(QColor(get_theme()["text_secondary"]))
        p.drawText(QRectF(0, 213.0 + text_dy, w, 20.0), Qt.AlignCenter, "FİNANSAL PORTFÖY TERMİNALİ")
        p.restore()

        # ── 5. Smooth Cyan-Gold Progress Bar & Phase Status ──
        bar_w = 216.0
        bar_h = 3.2
        bar_x = cx - bar_w / 2.0
        bar_y = 252.0
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 22))
        p.drawRoundedRect(QRectF(bar_x, bar_y, bar_w, bar_h), 1.6, 1.6)

        fill_w = max(8.0, bar_w * self._ease_out_cubic(t))
        bar_grad = QLinearGradient(bar_x, 0, bar_x + bar_w, 0)
        bar_grad.setColorAt(0.0, QColor(ACCENT_BLUE))
        bar_grad.setColorAt(0.68, QColor(ACCENT_CYAN))
        bar_grad.setColorAt(1.0, QColor(ACCENT_GOLD))
        p.setBrush(QBrush(bar_grad))
        p.drawRoundedRect(QRectF(bar_x, bar_y, fill_w, bar_h), 1.6, 1.6)

        if t < 0.38:
            status_txt = "Terminal başlatılıyor..."
        elif t < 0.78:
            status_txt = "Yerel portföy kasası hazırlanıyor..."
        else:
            status_txt = "Hazır"

        st_font = QFont("JetBrains Mono")
        st_font.setStyleHint(QFont.Monospace)
        st_font.setPointSizeF(8.0)
        p.setFont(st_font)
        p.setPen(QColor(get_theme()["text_muted"]))
        p.drawText(QRectF(0, 266.0, w, 20.0), Qt.AlignCenter, status_txt)

        # ── 6. Crisp Outer Hairline Border ──
        p.setClipping(False)
        p.setPen(QPen(QColor(255, 255, 255, 30), 1.0))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(card, 20.0, 20.0)

    def mousePressEvent(self, _event):
        self.fade_out()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Escape, Qt.Key_Space, Qt.Key_Return):
            self.fade_out()

    def fade_out(self):
        if self._fading or sip.isdeleted(self):
            return
        self._fading = True
        if hasattr(self, "_timeline"):
            self._timeline.stop()
        self._fade_anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade_anim.setDuration(240)
        self._fade_anim.setStartValue(self.windowOpacity())
        self._fade_anim.setEndValue(0.0)
        self._fade_anim.setEasingCurve(QEasingCurve.OutCubic)
        self._fade_anim.finished.connect(self._finish_splash)
        self._fade_anim.start()

    def _emit_finished_once(self):
        if not self._finished_emitted:
            self._finished_emitted = True
            self.animation_finished.emit()

    def _finish_splash(self):
        if not sip.isdeleted(self):
            self._emit_finished_once()
            self.close()

    def closeEvent(self, event):
        if hasattr(self, "_timeline"):
            self._timeline.stop()
        self._emit_finished_once()
        super().closeEvent(event)

