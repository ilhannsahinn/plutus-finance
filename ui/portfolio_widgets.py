# -*- coding: utf-8 -*-
"""
Layer 2 Bespoke Minimalist Portfolio & Navigation Widgets (plutus-ui-craft).
Pure QPainter monochrome vector icons, circular monogram avatars, hairline stock/favorite/asset
ledger rows with hover-reveal actions, interactive QPainter donut allocation chart, and
sleek sidebar navigation pills.
Zero QGraphicsDropShadowEffect / QGraphicsOpacityEffect, zero business logic, 60 FPS smooth.
"""
import math

from PyQt5 import sip
from PyQt5.QtCore import (
    QEasingCurve,
    QEvent,
    QPoint,
    QPointF,
    QPropertyAnimation,
    QRectF,
    Qt,
    QTimer,
    pyqtProperty,
    pyqtSignal,
)
from PyQt5.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PyQt5.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ui.theme import (
    ACCENT_BLUE,
    ACCENT_CYAN,
    ACCENT_EMERALD,
    ACCENT_GOLD,
    MONO_FONT,
    SANS_FONT,
    build_pill_qss,
    get_theme,
    is_light_mode,
)

# Tasteful muted institutional avatar & donut palette (no garish neon)
DONUT_PALETTE = [
    "#38BDF8",  # Ocean Cyan
    "#FBBF24",  # Warm Gold
    "#64748B",  # Cool Slate
    "#10B981",  # Desaturated Emerald
    "#818CF8",  # Soft Indigo
    "#0EA5E9",  # Deep Sky
    "#94A3B8",  # Silver Slate
    "#F59E0B",  # Amber
]

_AVATAR_PALETTE = [
    ("#38BDF8", "#132536"),  # Cyan on slate-blue
    ("#94A3B8", "#1E2634"),  # Silver on slate
    ("#FBBF24", "#2B2314"),  # Gold on dark amber
    ("#6EE7B7", "#112822"),  # Soft emerald on pine
    ("#FCA5A5", "#2C181C"),  # Soft coral on wine
    ("#C4B5FD", "#211B33"),  # Soft violet on indigo
]

_AVATAR_PALETTE_LIGHT = [
    ("#0284C7", "#E0F2FE"),  # Deep sky on ice blue
    ("#475569", "#E2E8F0"),  # Slate on cool mist
    ("#B45309", "#FEF3C7"),  # Amber on warm cream
    ("#047857", "#D1FAE5"),  # Emerald on mint
    ("#BE123C", "#FFE4E6"),  # Rose on blush
    ("#6D28D9", "#EDE9FE"),  # Violet on lavender
]


def draw_vector_icon(p: QPainter, name: str, rect: QRectF, color: QColor, pen_width: float = 1.6):
    """Draws crisp monochrome geometric 16-20px vector icons via QPainter (zero broken emojis)."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing, True)
    pen = QPen(color, pen_width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)

    cx, cy = rect.center().x(), rect.center().y()
    s = min(rect.width(), rect.height()) * 0.42  # half-span

    if name == "portfolio":
        # 2x2 rounded grid
        g = s * 0.18
        box = s - g
        for dx in (-s, g):
            for dy in (-s, g):
                p.drawRoundedRect(QRectF(cx + dx, cy + dy, box, box), 2.0, 2.0)

    elif name == "dividend":
        # Circle coin with crisp percentage slash & dots
        p.drawEllipse(QPointF(cx, cy), s, s)
        p.drawLine(QPointF(cx - s * 0.36, cy + s * 0.36), QPointF(cx + s * 0.36, cy - s * 0.36))
        p.setBrush(color)
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(cx - s * 0.32, cy - s * 0.32), 1.35, 1.35)
        p.drawEllipse(QPointF(cx + s * 0.32, cy + s * 0.32), 1.35, 1.35)

    elif name == "star":
        path = QPainterPath()
        for i in range(10):
            ang = math.radians(-90 + i * 36)
            r = s * 1.05 if i % 2 == 0 else s * 0.46
            pt = QPointF(cx + math.cos(ang) * r, cy + math.sin(ang) * r)
            if i == 0:
                path.moveTo(pt)
            else:
                path.lineTo(pt)
        path.closeSubpath()
        p.drawPath(path)

    elif name == "news":
        p.drawRoundedRect(QRectF(cx - s * 0.92, cy - s * 0.85, s * 1.84, s * 1.7), 2.2, 2.2)
        p.drawLine(QPointF(cx - s * 0.5, cy - s * 0.32), QPointF(cx + s * 0.5, cy - s * 0.32))
        p.drawLine(QPointF(cx - s * 0.5, cy + s * 0.05), QPointF(cx + s * 0.5, cy + s * 0.05))
        p.drawLine(QPointF(cx - s * 0.5, cy + s * 0.42), QPointF(cx + s * 0.15, cy + s * 0.42))

    elif name == "wallet":
        # Stacked layers / coins
        p.drawEllipse(QRectF(cx - s * 0.85, cy - s * 0.85, s * 1.7, s * 0.65))
        path = QPainterPath()
        path.moveTo(cx - s * 0.85, cy - s * 0.52)
        path.lineTo(cx - s * 0.85, cy + s * 0.48)
        path.arcTo(QRectF(cx - s * 0.85, cy + s * 0.16, s * 1.7, s * 0.65), 180, 180)
        path.lineTo(cx + s * 0.85, cy - s * 0.52)
        p.drawPath(path)
        mid = QPainterPath()
        mid.arcMoveTo(QRectF(cx - s * 0.85, cy - s * 0.34, s * 1.7, s * 0.65), 195)
        mid.arcTo(QRectF(cx - s * 0.85, cy - s * 0.34, s * 1.7, s * 0.65), 195, 150)
        p.drawPath(mid)

    elif name == "market":
        # Trending line with arrow head
        path = QPainterPath()
        path.moveTo(cx - s * 0.95, cy + s * 0.55)
        path.lineTo(cx - s * 0.25, cy - s * 0.15)
        path.lineTo(cx + s * 0.15, cy + s * 0.20)
        path.lineTo(cx + s * 0.90, cy - s * 0.55)
        p.drawPath(path)
        p.drawLine(QPointF(cx + s * 0.42, cy - s * 0.55), QPointF(cx + s * 0.90, cy - s * 0.55))
        p.drawLine(QPointF(cx + s * 0.90, cy - s * 0.55), QPointF(cx + s * 0.90, cy - s * 0.08))

    elif name == "performance":
        # Axis + 3 clean bars
        p.drawLine(QPointF(cx - s * 0.9, cy + s * 0.8), QPointF(cx + s * 0.95, cy + s * 0.8))
        p.drawLine(QPointF(cx - s * 0.55, cy + s * 0.8), QPointF(cx - s * 0.55, cy + s * 0.1))
        p.drawLine(QPointF(cx, cy + s * 0.8), QPointF(cx, cy - s * 0.45))
        p.drawLine(QPointF(cx + s * 0.55, cy + s * 0.8), QPointF(cx + s * 0.55, cy - s * 0.85))

    elif name == "chart":
        # Candlestick / line icon
        p.drawLine(QPointF(cx - s * 0.52, cy - s * 0.85), QPointF(cx - s * 0.52, cy + s * 0.85))
        p.drawRoundedRect(QRectF(cx - s * 0.78, cy - s * 0.35, s * 0.52, s * 0.85), 1.2, 1.2)
        p.drawLine(QPointF(cx + s * 0.52, cy - s * 0.95), QPointF(cx + s * 0.52, cy + s * 0.65))
        p.drawRoundedRect(QRectF(cx + s * 0.26, cy - s * 0.65, s * 0.52, s * 0.85), 1.2, 1.2)

    elif name == "ai":
        # Clean 4-point institutional AI sparkle
        path = QPainterPath()
        path.moveTo(cx, cy - s * 1.05)
        path.quadTo(cx, cy, cx + s * 1.05, cy)
        path.quadTo(cx, cy, cx, cy + s * 1.05)
        path.quadTo(cx, cy, cx - s * 1.05, cy)
        path.quadTo(cx, cy, cx, cy - s * 1.05)
        p.drawPath(path)

    elif name == "edit":
        # Minimal diagonal pencil
        p.drawLine(QPointF(cx - s * 0.75, cy + s * 0.75), QPointF(cx + s * 0.55, cy - s * 0.55))
        p.drawLine(QPointF(cx - s * 0.35, cy + s * 0.75), QPointF(cx + s * 0.80, cy - s * 0.40))
        p.drawLine(QPointF(cx + s * 0.30, cy - s * 0.80), QPointF(cx + s * 0.80, cy - s * 0.30))
        p.drawLine(QPointF(cx - s * 0.75, cy + s * 0.75), QPointF(cx - s * 0.35, cy + s * 0.75))

    elif name == "trash":
        p.drawLine(QPointF(cx - s * 0.8, cy - s * 0.52), QPointF(cx + s * 0.8, cy - s * 0.52))
        p.drawLine(QPointF(cx - s * 0.32, cy - s * 0.85), QPointF(cx + s * 0.32, cy - s * 0.85))
        p.drawRoundedRect(QRectF(cx - s * 0.62, cy - s * 0.52, s * 1.24, s * 1.38), 1.8, 1.8)
        p.drawLine(QPointF(cx - s * 0.22, cy - s * 0.18), QPointF(cx - s * 0.22, cy + s * 0.52))
        p.drawLine(QPointF(cx + s * 0.22, cy - s * 0.18), QPointF(cx + s * 0.22, cy + s * 0.52))

    elif name == "search":
        r = s * 0.66
        p.drawEllipse(QPointF(cx - s * 0.18, cy - s * 0.18), r, r)
        p.drawLine(QPointF(cx + s * 0.30, cy + s * 0.30), QPointF(cx + s * 0.88, cy + s * 0.88))

    elif name == "refresh":
        arc_r = QRectF(cx - s * 0.85, cy - s * 0.85, s * 1.7, s * 1.7)
        path = QPainterPath()
        path.arcMoveTo(arc_r, 35)
        path.arcTo(arc_r, 35, 295)
        p.drawPath(path)
        # Arrow tip near top-right
        p.drawLine(QPointF(cx + s * 0.42, cy - s * 0.86), QPointF(cx + s * 0.78, cy - s * 0.45))
        p.drawLine(QPointF(cx + s * 0.88, cy - s * 0.88), QPointF(cx + s * 0.78, cy - s * 0.45))

    elif name in ("eye", "eye_off"):
        eye = QPainterPath()
        eye.moveTo(cx - s * 1.0, cy)
        eye.quadTo(cx, cy - s * 0.76, cx + s * 1.0, cy)
        eye.quadTo(cx, cy + s * 0.76, cx - s * 1.0, cy)
        p.drawPath(eye)
        p.drawEllipse(QPointF(cx, cy), s * 0.28, s * 0.28)
        if name == "eye_off":
            p.drawLine(QPointF(cx - s * 0.82, cy + s * 0.72), QPointF(cx + s * 0.82, cy - s * 0.72))

    elif name == "logout":
        path = QPainterPath()
        path.moveTo(cx + s * 0.10, cy - s * 0.82)
        path.lineTo(cx - s * 0.75, cy - s * 0.82)
        path.lineTo(cx - s * 0.75, cy + s * 0.82)
        path.lineTo(cx + s * 0.10, cy + s * 0.82)
        p.drawPath(path)
        p.drawLine(QPointF(cx - s * 0.15, cy), QPointF(cx + s * 0.88, cy))
        p.drawLine(QPointF(cx + s * 0.48, cy - s * 0.38), QPointF(cx + s * 0.88, cy))
        p.drawLine(QPointF(cx + s * 0.48, cy + s * 0.38), QPointF(cx + s * 0.88, cy))

    elif name == "plus":
        p.drawLine(QPointF(cx - s * 0.75, cy), QPointF(cx + s * 0.75, cy))
        p.drawLine(QPointF(cx, cy - s * 0.75), QPointF(cx, cy + s * 0.75))

    elif name == "camera":
        # Minimal scan frame brackets
        d = s * 0.85
        arm = s * 0.42
        for sx in (-1, 1):
            for sy in (-1, 1):
                p.drawLine(QPointF(cx + sx * d, cy + sy * d), QPointF(cx + sx * (d - arm), cy + sy * d))
                p.drawLine(QPointF(cx + sx * d, cy + sy * d), QPointF(cx + sx * d, cy + sy * (d - arm)))
        p.drawEllipse(QPointF(cx, cy), s * 0.26, s * 0.26)

    elif name == "download":
        p.drawLine(QPointF(cx, cy - s * 0.82), QPointF(cx, cy + s * 0.42))
        p.drawLine(QPointF(cx - s * 0.42, cy + s * 0.02), QPointF(cx, cy + s * 0.45))
        p.drawLine(QPointF(cx + s * 0.42, cy + s * 0.02), QPointF(cx, cy + s * 0.45))
        p.drawLine(QPointF(cx - s * 0.78, cy + s * 0.82), QPointF(cx + s * 0.78, cy + s * 0.82))

    elif name == "warning":
        path = QPainterPath()
        path.moveTo(cx, cy - s * 0.92)
        path.lineTo(cx + s * 0.96, cy + s * 0.80)
        path.lineTo(cx - s * 0.96, cy + s * 0.80)
        path.closeSubpath()
        p.drawPath(path)
        p.drawLine(QPointF(cx, cy - s * 0.30), QPointF(cx, cy + s * 0.22))
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        p.drawEllipse(QPointF(cx, cy + s * 0.50), 1.35, 1.35)

    elif name == "compass":
        p.drawEllipse(QPointF(cx, cy), s * 0.92, s * 0.92)
        needle = QPainterPath()
        needle.moveTo(cx + s * 0.42, cy - s * 0.42)
        needle.lineTo(cx + s * 0.14, cy + s * 0.14)
        needle.lineTo(cx - s * 0.42, cy + s * 0.42)
        needle.lineTo(cx - s * 0.14, cy - s * 0.14)
        needle.closeSubpath()
        p.drawPath(needle)

    elif name == "more":
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        for dx in (-s * 0.65, 0.0, s * 0.65):
            p.drawEllipse(QPointF(cx + dx, cy), 1.6, 1.6)

    elif name == "calendar":
        p.drawRoundedRect(QRectF(cx - s * 0.88, cy - s * 0.70, s * 1.76, s * 1.56), 2.4, 2.4)
        p.drawLine(QPointF(cx - s * 0.88, cy - s * 0.18), QPointF(cx + s * 0.88, cy - s * 0.18))
        p.drawLine(QPointF(cx - s * 0.42, cy - s * 0.96), QPointF(cx - s * 0.42, cy - s * 0.50))
        p.drawLine(QPointF(cx + s * 0.42, cy - s * 0.96), QPointF(cx + s * 0.42, cy - s * 0.50))

    elif name == "image":
        p.drawRoundedRect(QRectF(cx - s * 0.90, cy - s * 0.82, s * 1.80, s * 1.64), 2.6, 2.6)
        p.drawEllipse(QPointF(cx - s * 0.34, cy - s * 0.28), s * 0.18, s * 0.18)
        mtn = QPainterPath()
        mtn.moveTo(cx - s * 0.72, cy + s * 0.64)
        mtn.lineTo(cx - s * 0.14, cy + s * 0.06)
        mtn.lineTo(cx + s * 0.18, cy + s * 0.34)
        mtn.lineTo(cx + s * 0.46, cy - s * 0.04)
        mtn.lineTo(cx + s * 0.78, cy + s * 0.64)
        p.drawPath(mtn)

    elif name == "check":
        p.drawLine(QPointF(cx - s * 0.72, cy + s * 0.06), QPointF(cx - s * 0.18, cy + s * 0.60))
        p.drawLine(QPointF(cx - s * 0.18, cy + s * 0.60), QPointF(cx + s * 0.78, cy - s * 0.52))

    elif name == "info":
        p.drawEllipse(QPointF(cx, cy), s * 0.92, s * 0.92)
        p.drawLine(QPointF(cx, cy - s * 0.08), QPointF(cx, cy + s * 0.48))
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        p.drawEllipse(QPointF(cx, cy - s * 0.44), 1.35, 1.35)

    elif name == "key":
        p.drawEllipse(QPointF(cx - s * 0.42, cy), s * 0.42, s * 0.42)
        p.drawLine(QPointF(cx, cy), QPointF(cx + s * 0.88, cy))
        p.drawLine(QPointF(cx + s * 0.52, cy), QPointF(cx + s * 0.52, cy + s * 0.34))
        p.drawLine(QPointF(cx + s * 0.84, cy), QPointF(cx + s * 0.84, cy + s * 0.28))

    elif name == "arrow_up_right":
        p.drawLine(QPointF(cx - s * 0.58, cy + s * 0.58), QPointF(cx + s * 0.58, cy - s * 0.58))
        p.drawLine(QPointF(cx - s * 0.12, cy - s * 0.58), QPointF(cx + s * 0.58, cy - s * 0.58))
        p.drawLine(QPointF(cx + s * 0.58, cy - s * 0.58), QPointF(cx + s * 0.58, cy + s * 0.12))

    elif name == "settings":
        # Crisp 8-tooth precision gear wheel (dişli çark)
        outer_r = s * 0.96
        root_r = s * 0.70
        inner_r = s * 0.34
        gear = QPainterPath()
        teeth = 8
        step_deg = 360.0 / teeth
        for i in range(teeth):
            base = i * step_deg
            angles = (
                (base - 8.5, root_r),
                (base - 5.0, outer_r),
                (base + 5.0, outer_r),
                (base + 8.5, root_r),
            )
            for j, (ang_d, rad) in enumerate(angles):
                ar = math.radians(ang_d)
                pt = QPointF(cx + math.cos(ar) * rad, cy + math.sin(ar) * rad)
                if i == 0 and j == 0:
                    gear.moveTo(pt)
                else:
                    gear.lineTo(pt)
        gear.closeSubpath()
        p.drawPath(gear)
        p.drawEllipse(QPointF(cx, cy), inner_r, inner_r)

    elif name == "activity":
        path = QPainterPath()
        path.moveTo(cx - s * 0.95, cy)
        path.lineTo(cx - s * 0.45, cy)
        path.lineTo(cx - s * 0.18, cy - s * 0.78)
        path.lineTo(cx + s * 0.22, cy + s * 0.78)
        path.lineTo(cx + s * 0.48, cy)
        path.lineTo(cx + s * 0.95, cy)
        p.drawPath(path)

    elif name == "lock":
        p.drawRoundedRect(QRectF(cx - s * 0.72, cy - s * 0.08, s * 1.44, s * 1.02), 2.2, 2.2)
        shackle = QPainterPath()
        shackle.moveTo(cx - s * 0.42, cy - s * 0.08)
        shackle.lineTo(cx - s * 0.42, cy - s * 0.46)
        shackle.arcTo(QRectF(cx - s * 0.42, cy - s * 0.88, s * 0.84, s * 0.84), 180, -180)
        shackle.lineTo(cx + s * 0.42, cy - s * 0.08)
        p.drawPath(shackle)

    elif name == "document":
        doc = QPainterPath()
        doc.moveTo(cx - s * 0.68, cy - s * 0.92)
        doc.lineTo(cx + s * 0.24, cy - s * 0.92)
        doc.lineTo(cx + s * 0.68, cy - s * 0.48)
        doc.lineTo(cx + s * 0.68, cy + s * 0.92)
        doc.lineTo(cx - s * 0.68, cy + s * 0.92)
        doc.closeSubpath()
        p.drawPath(doc)
        p.drawLine(QPointF(cx + s * 0.24, cy - s * 0.90), QPointF(cx + s * 0.24, cy - s * 0.48))
        p.drawLine(QPointF(cx + s * 0.24, cy - s * 0.48), QPointF(cx + s * 0.66, cy - s * 0.48))
        p.drawLine(QPointF(cx - s * 0.34, cy + s * 0.05), QPointF(cx + s * 0.34, cy + s * 0.05))
        p.drawLine(QPointF(cx - s * 0.34, cy + s * 0.42), QPointF(cx + s * 0.18, cy + s * 0.42))

    elif name == "database":
        p.drawEllipse(QRectF(cx - s * 0.78, cy - s * 0.88, s * 1.56, s * 0.56))
        side = QPainterPath()
        side.moveTo(cx - s * 0.78, cy - s * 0.60)
        side.lineTo(cx - s * 0.78, cy + s * 0.56)
        side.arcTo(QRectF(cx - s * 0.78, cy + s * 0.28, s * 1.56, s * 0.56), 180, 180)
        side.lineTo(cx + s * 0.78, cy - s * 0.60)
        p.drawPath(side)
        mid = QPainterPath()
        mid.arcMoveTo(QRectF(cx - s * 0.78, cy - s * 0.16, s * 1.56, s * 0.56), 180)
        mid.arcTo(QRectF(cx - s * 0.78, cy - s * 0.16, s * 1.56, s * 0.56), 180, 180)
        p.drawPath(mid)

    elif name == "sun":
        p.drawEllipse(QPointF(cx, cy), s * 0.44, s * 0.44)
        for i in range(8):
            ang = math.radians(i * 45)
            p.drawLine(
                QPointF(cx + math.cos(ang) * s * 0.66, cy + math.sin(ang) * s * 0.66),
                QPointF(cx + math.cos(ang) * s * 0.94, cy + math.sin(ang) * s * 0.94),
            )

    elif name == "moon":
        moon = QPainterPath()
        moon.addEllipse(QPointF(cx, cy), s * 0.82, s * 0.82)
        cut = QPainterPath()
        cut.addEllipse(QPointF(cx + s * 0.34, cy - s * 0.28), s * 0.70, s * 0.70)
        p.drawPath(moon.subtracted(cut))

    p.restore()


class ObsidianToggleSwitch(QWidget):
    """
    Zero-lag QPainter pill toggle switch with smooth 160ms OutCubic thumb animation.
    Theme-aware for both Dark (Obsidian) and Light (Daylight) color modes.
    """

    toggled = pyqtSignal(bool)

    def __init__(self, checked: bool = False, parent=None):
        super().__init__(parent)
        self._checked = bool(checked)
        self._hovered = False
        self._offset = 1.0 if self._checked else 0.0
        self.setFixedSize(40, 22)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)

        self._anim = QPropertyAnimation(self, b"thumbOffset", self)
        self._anim.setDuration(150)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)

    def _get_offset(self) -> float:
        return self._offset

    def _set_offset(self, val: float):
        self._offset = float(val)
        self.update()

    thumbOffset = pyqtProperty(float, fget=_get_offset, fset=_set_offset)

    def isChecked(self) -> bool:
        return self._checked

    def setChecked(self, checked: bool, emit_signal: bool = False):
        flag = bool(checked)
        if self._checked == flag:
            return
        self._checked = flag
        self._anim.stop()
        self._anim.setStartValue(self._offset)
        self._anim.setEndValue(1.0 if flag else 0.0)
        self._anim.start()
        if emit_signal:
            self.toggled.emit(flag)
        else:
            self.update()

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def focusInEvent(self, event):
        self.update()
        super().focusInEvent(event)

    def focusOutEvent(self, event):
        self.update()
        super().focusOutEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter) and self.isEnabled():
            self.setChecked(not self._checked, emit_signal=True)
            event.accept()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.isEnabled():
            self.setChecked(not self._checked, emit_signal=True)
            event.accept()
            return
        super().mousePressEvent(event)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        light = is_light_mode()
        w, h = float(self.width()), float(self.height())
        rect = QRectF(0.75, 0.75, w - 1.5, h - 1.5)
        r = rect.height() / 2.0

        if self._checked:
            track_bg = QColor(2, 132, 199, 52 if light else 88)
            track_bd = QColor("#0284C7" if light else "#38BDF8")
            thumb_clr = QColor("#0284C7" if light else "#38BDF8")
        else:
            track_bg = QColor("#E2E8F0" if light else "#1E293B")
            track_bd = QColor("#CBD5E1") if light else QColor(255, 255, 255, 32)
            thumb_clr = QColor("#64748B" if light else "#94A3B8")

        if self._hovered and not self._checked:
            track_bd = QColor("#94A3B8" if light else "#64748B")

        p.setBrush(track_bg)
        p.setPen(QPen(track_bd, 1.1))
        p.drawRoundedRect(rect, r, r)

        if self.hasFocus():
            t = get_theme()
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(t["accent_cyan"]), 1.5))
            p.drawRoundedRect(rect, r, r)

        thumb_d = h - 6.0
        min_x = 3.0
        max_x = w - thumb_d - 3.0
        tx = min_x + (max_x - min_x) * self._offset
        p.setPen(Qt.NoPen)
        p.setBrush(thumb_clr)
        p.drawEllipse(QRectF(tx, 3.0, thumb_d, thumb_d))


class VectorIconBadge(QWidget):
    """Crisp tonal rounded-square icon container painted purely with QPainter (zero emojis)."""

    def __init__(
        self,
        icon_name: str,
        size: int = 38,
        icon_color: str = ACCENT_CYAN,
        bg_color: str = "rgba(56, 189, 248, 0.14)",
        border_color: str = "rgba(56, 189, 248, 0.34)",
        radius: int = 11,
        pen_width: float = 1.8,
        parent=None,
    ):
        super().__init__(parent)
        self._icon_name = icon_name
        self._icon_color = QColor(icon_color)
        self._bg_color = self._parse_rgba(bg_color)
        self._border_color = self._parse_rgba(border_color)
        self._radius = float(radius)
        self._pen_width = float(pen_width)
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)

    @staticmethod
    def _parse_rgba(spec: str) -> QColor:
        s = (spec or "").strip()
        if s.startswith("rgba(") and s.endswith(")"):
            parts = [p.strip() for p in s[5:-1].split(",")]
            if len(parts) == 4:
                r, g, b = int(float(parts[0])), int(float(parts[1])), int(float(parts[2]))
                a = float(parts[3])
                alpha = int(a * 255) if a <= 1.0 else int(a)
                return QColor(r, g, b, max(0, min(255, alpha)))
        return QColor(s)

    def set_icon(self, icon_name: str, icon_color: str = None):
        self._icon_name = icon_name
        if icon_color:
            self._icon_color = QColor(icon_color)
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(0.75, 0.75, self.width() - 1.5, self.height() - 1.5)
        p.setBrush(self._bg_color)
        p.setPen(QPen(self._border_color, 1.0))
        p.drawRoundedRect(rect, self._radius, self._radius)
        pad = self.width() * 0.22
        icon_rect = QRectF(pad, pad, self.width() - pad * 2.0, self.height() - pad * 2.0)
        draw_vector_icon(p, self._icon_name, icon_rect, self._icon_color, pen_width=self._pen_width)


class MiniProgressBar(QWidget):
    """Slim 5-6px horizontal ratio bar painted with QPainter (zero QSS repolish)."""

    def __init__(
        self,
        ratio: float = 0.0,
        fg_color: str = ACCENT_EMERALD,
        fg_end_color: str = None,
        track_color: str = "#1E2634",
        height: int = 5,
        parent=None,
    ):
        super().__init__(parent)
        self._ratio = max(0.0, min(1.0, float(ratio)))
        self._fg_color = QColor(fg_color)
        self._fg_end_color = QColor(fg_end_color) if fg_end_color else None
        self._track_color = QColor(track_color)
        self.setFixedHeight(height)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set_ratio(self, ratio: float, fg_color: str = None, fg_end_color: str = None):
        self._ratio = max(0.0, min(1.0, float(ratio)))
        if fg_color:
            self._fg_color = QColor(fg_color)
        if fg_end_color is not None:
            self._fg_end_color = QColor(fg_end_color) if fg_end_color else None
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        r = h / 2.0
        p.setPen(Qt.NoPen)
        p.setBrush(self._track_color)
        p.drawRoundedRect(QRectF(0.0, 0.0, w, h), r, r)
        if self._ratio > 0.005:
            fw = max(h, w * self._ratio)
            if self._fg_end_color is not None:
                grad = QLinearGradient(0.0, 0.0, fw, 0.0)
                grad.setColorAt(0.0, self._fg_color)
                grad.setColorAt(1.0, self._fg_end_color)
                p.setBrush(QBrush(grad))
            else:
                p.setBrush(self._fg_color)
            p.drawRoundedRect(QRectF(0.0, 0.0, fw, h), r, r)


class PlutusCrestWidget(QWidget):
    """Crisp geometric Plutus diamond-crown emblem painted with QPainter (shared across Login & MainWindow)."""

    def __init__(self, size: int = 26, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        sc = w / 28.0

        bg_rect = QRectF(0.75, 0.75, w - 1.5, h - 1.5)
        grad = QLinearGradient(0, 0, w, h)
        grad.setColorAt(0.0, QColor(56, 189, 248, 52))
        grad.setColorAt(1.0, QColor(251, 191, 36, 42))
        p.setBrush(QBrush(grad))
        p.setPen(QPen(QColor(255, 255, 255, 44), 1.0))
        p.drawRoundedRect(bg_rect, 7.0 * sc, 7.0 * sc)

        mark_grad = QLinearGradient(6 * sc, 5 * sc, 22 * sc, 23 * sc)
        mark_grad.setColorAt(0.0, QColor(ACCENT_GOLD))
        mark_grad.setColorAt(1.0, QColor(ACCENT_CYAN))
        pen = QPen(QBrush(mark_grad), max(1.6, 2.1 * sc), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)

        path = QPainterPath()
        path.moveTo(9.0 * sc, 20.5 * sc)
        path.lineTo(9.0 * sc, 8.0 * sc)
        path.lineTo(16.0 * sc, 8.0 * sc)
        path.cubicTo(20.0 * sc, 8.0 * sc, 20.0 * sc, 14.5 * sc, 16.0 * sc, 14.5 * sc)
        path.lineTo(9.5 * sc, 14.5 * sc)
        p.drawPath(path)

        p.setPen(Qt.NoPen)
        p.setBrush(QColor(ACCENT_GOLD))
        p.drawEllipse(QPointF(19.0 * sc, 19.5 * sc), 1.9 * sc, 1.9 * sc)


class VectorIconButton(QPushButton):
    """Minimal monochrome vector icon button with crisp hover tint (replaces noisy emoji squares)."""

    def __init__(
        self,
        icon_name: str,
        tooltip: str = "",
        size: int = 30,
        idle_color: str = "#64748B",
        hover_color: str = "#F8FAFC",
        hover_bg: str = "rgba(255, 255, 255, 0.07)",
        border_color: str = "transparent",
        parent=None,
        focus_policy=Qt.TabFocus,
    ):
        super().__init__(parent)
        self._icon_name = icon_name
        self._idle_clr = QColor(idle_color)
        self._hover_clr = QColor(hover_color)
        self._hover_bg = QColor(hover_bg) if hover_bg.startswith("#") else self._parse_rgba(hover_bg)
        self._border_clr = QColor(border_color) if border_color != "transparent" else QColor(0, 0, 0, 0)
        self._hovered = False
        self.setFixedSize(size, size)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(focus_policy)
        if tooltip:
            self.setToolTip(tooltip)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")

    @staticmethod
    def _parse_rgba(spec: str) -> QColor:
        if spec.startswith("rgba(") and spec.endswith(")"):
            parts = [x.strip() for x in spec[5:-1].split(",")]
            if len(parts) == 4:
                r, g, b = int(parts[0]), int(parts[1]), int(parts[2])
                a = float(parts[3])
                alpha = int(a * 255) if a <= 1.0 else int(a)
                return QColor(r, g, b, max(0, min(255, alpha)))
        return QColor(255, 255, 255, 18)

    def set_icon_name(self, icon_name: str):
        self._icon_name = icon_name
        self.update()

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def focusInEvent(self, event):
        self.update()
        super().focusInEvent(event)

    def focusOutEvent(self, event):
        self.update()
        super().focusOutEvent(event)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        t = get_theme()
        light = is_light_mode()
        rect = QRectF(0.75, 0.75, self.width() - 1.5, self.height() - 1.5)
        if self.isChecked():
            p.setBrush(QColor(14, 165, 233, 34 if light else 42))
            p.setPen(QPen(QColor(t["accent_cyan"]), 1.15))
            p.drawRoundedRect(rect, 6.0, 6.0)
        elif self._hovered:
            p.setBrush(self._hover_bg)
            p.setPen(QPen(QColor(15, 23, 42, 26) if light else QColor(255, 255, 255, 24), 1.0))
            p.drawRoundedRect(rect, 6.0, 6.0)
        elif self._border_clr.alpha() > 0:
            p.setBrush(QColor(t["ghost_bg"] if light else t["bg_surface"]))
            p.setPen(QPen(QColor(t["border_strong"]) if light else self._border_clr, 1.0))
            p.drawRoundedRect(rect, 6.0, 6.0)

        if self.hasFocus():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(t["accent_cyan"]), 1.5))
            p.drawRoundedRect(rect, 6.0, 6.0)

        icon_rect = QRectF(self.width() * 0.22, self.height() * 0.22, self.width() * 0.56, self.height() * 0.56)
        if self.isChecked():
            clr = QColor(t["accent_cyan"])
        elif self._hovered:
            clr = self._hover_clr
        else:
            clr = QColor(t["text_secondary"]) if light else self._idle_clr
        if not self.isEnabled():
            clr = QColor(t["text_muted"] if light else "#334155")
        draw_vector_icon(p, self._icon_name, icon_rect, clr, pen_width=1.6)


class SidebarNavButton(QPushButton):
    """Sleek left-sidebar navigation item with vector icon, zero text clipping, and cyan active highlight."""

    def __init__(self, icon_name: str, label: str, parent=None):
        super().__init__(parent)
        self._icon_name = icon_name
        self._label = label
        self._active = False
        self._hovered = False
        self.setFixedHeight(40)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")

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
        self.update()
        super().leaveEvent(event)

    def focusInEvent(self, event):
        self.update()
        super().focusInEvent(event)

    def focusOutEvent(self, event):
        self.update()
        super().focusOutEvent(event)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        t = get_theme()
        light = is_light_mode()
        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)

        if self._active:
            p.setBrush(QColor(2, 132, 199, 24) if light else QColor(14, 165, 233, 30))
            p.setPen(QPen(QColor(2, 132, 199, 85) if light else QColor(56, 189, 248, 72), 1.0))
            p.drawRoundedRect(rect, 8.0, 8.0)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(t["accent_cyan"]))
            p.drawRoundedRect(QRectF(2.5, 10.0, 3.0, self.height() - 20.0), 1.5, 1.5)
        elif self._hovered:
            p.setBrush(QColor(15, 23, 42, 12) if light else QColor(255, 255, 255, 12))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(rect, 8.0, 8.0)

        if self.hasFocus():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(t["accent_cyan"]), 1.5))
            p.drawRoundedRect(rect, 8.0, 8.0)

        if self._active:
            icon_clr = QColor(t["accent_cyan"])
            txt_clr = QColor(t["text_primary"])
        elif self._hovered:
            icon_clr = QColor(t["text_primary"])
            txt_clr = QColor(t["text_primary"])
        else:
            icon_clr = QColor(t["text_muted"])
            txt_clr = QColor(t["text_secondary"])

        draw_vector_icon(p, self._icon_name, QRectF(14.0, (self.height() - 18.0) / 2.0, 18.0, 18.0), icon_clr, 1.55)

        font = QFont("Segoe UI")
        font.setPointSizeF(9.5)
        font.setWeight(68 if self._active else 55)
        p.setFont(font)
        p.setPen(txt_clr)
        text_rect = QRectF(42.0, 0.0, self.width() - 50.0, float(self.height()))
        p.drawText(text_rect, Qt.AlignVCenter | Qt.AlignLeft, self._label)


class MonogramAvatar(QWidget):
    """HiDPI-sharp circular 2-letter monogram avatar (TU, FR, AK, BI, SI) with muted institutional tint."""

    def __init__(self, code: str, size: int = 38, accent_pair: tuple = None, parent=None):
        super().__init__(parent)
        clean = (code or "?").strip().upper()
        self._clean = clean
        self._abbr = clean[:2] if len(clean) >= 2 else clean
        self._explicit_pair = accent_pair
        idx = sum(ord(ch) for ch in clean) % len(_AVATAR_PALETTE)
        self._palette_idx = idx
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(1.0, 1.0, self.width() - 2.0, self.height() - 2.0)

        if is_light_mode():
            fg_hex, bg_hex = _AVATAR_PALETTE_LIGHT[self._palette_idx]
        elif self._explicit_pair is not None:
            fg_hex, bg_hex = self._explicit_pair
        else:
            fg_hex, bg_hex = _AVATAR_PALETTE[self._palette_idx]

        fg = QColor(fg_hex)
        bg = QColor(bg_hex)
        p.setBrush(bg)
        border = QColor(fg)
        border.setAlpha(72)
        p.setPen(QPen(border, 1.1))
        p.drawEllipse(rect)

        font = QFont("Segoe UI")
        font.setPointSizeF(9.2 if len(self._abbr) <= 2 else 8.0)
        font.setWeight(75)
        p.setFont(font)
        p.setPen(fg)
        p.drawText(rect, Qt.AlignCenter, self._abbr)


class AllocationBar(QWidget):
    """Minimal 4px rounded allocation bar with smooth tabular percentage."""

    def __init__(self, pct: float, bar_color: str = ACCENT_CYAN, parent=None):
        super().__init__(parent)
        self._pct = max(0.0, min(100.0, float(pct or 0.0)))
        self._bar_clr = QColor(bar_color)
        self.setFixedSize(112, 22)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)

    def set_weight(self, pct: float):
        new_pct = max(0.0, min(100.0, float(pct or 0.0)))
        if abs(new_pct - self._pct) > 0.01:
            self._pct = new_pct
            self.update()

    def apply_theme(self):
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        t = get_theme()
        track_w = 56.0
        track_h = 4.5
        ty = (self.height() - track_h) / 2.0

        p.setPen(Qt.NoPen)
        p.setBrush(QColor(15, 23, 42, 22) if is_light_mode() else QColor(255, 255, 255, 20))
        p.drawRoundedRect(QRectF(0.0, ty, track_w, track_h), 2.25, 2.25)

        fill_w = max(3.5, track_w * (self._pct / 100.0)) if self._pct > 0 else 0.0
        if fill_w > 0:
            p.setBrush(QColor(t["accent_cyan"]) if is_light_mode() else self._bar_clr)
            p.drawRoundedRect(QRectF(0.0, ty, fill_w, track_h), 2.25, 2.25)

        font = QFont("JetBrains Mono")
        font.setStyleHint(QFont.Monospace)
        font.setPointSizeF(8.5)
        font.setWeight(60)
        p.setFont(font)
        p.setPen(QColor(t["text_secondary"]))
        txt = f"%{self._pct:.1f}".replace(".", ",")
        p.drawText(QRectF(track_w + 8.0, 0.0, self.width() - track_w - 8.0, float(self.height())), Qt.AlignVCenter | Qt.AlignLeft, txt)


class PortfolioDonutWidget(QWidget):
    """
    Zero-lag QPainter institutional Donut Allocation Chart with hover highlight and centered KPI label.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._slices: list = []  # [(label, pct, color_hex)]
        self._hovered_idx = -1
        self._center_count = "0"
        self._center_sub = "Hisse"
        self.setMinimumHeight(168)
        self.setFixedHeight(176)
        self.setMouseTracking(True)

    def set_data(self, slices: list, center_count: str, center_sub: str = "Hisse"):
        """Updates donut segments: slices = [(label, pct_float, color_hex), ...]."""
        self._slices = list(slices or [])
        self._center_count = str(center_count)
        self._center_sub = str(center_sub)
        self._hovered_idx = -1
        self.update()

    def mouseMoveEvent(self, event):
        if not self._slices:
            return
        cx, cy = self.width() / 2.0, self.height() / 2.0
        dx = event.x() - cx
        dy = event.y() - cy
        dist = math.hypot(dx, dy)
        outer_r = min(self.width(), self.height()) * 0.44
        inner_r = outer_r * 0.64

        new_hover = -1
        if inner_r - 4 <= dist <= outer_r + 6:
            # Qt angles start at 12 o'clock going clockwise
            deg = (math.degrees(math.atan2(dy, dx)) + 90.0) % 360.0
            acc = 0.0
            for idx, (_, pct, _) in enumerate(self._slices):
                span = (pct / 100.0) * 360.0
                if acc <= deg < acc + span:
                    new_hover = idx
                    break
                acc += span

        if new_hover != self._hovered_idx:
            self._hovered_idx = new_hover
            self.update()

    def leaveEvent(self, event):
        if self._hovered_idx != -1:
            self._hovered_idx = -1
            self.update()
        super().leaveEvent(event)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        t = get_theme()
        light = is_light_mode()
        cx, cy = self.width() / 2.0, self.height() / 2.0
        radius = min(self.width(), self.height()) * 0.42
        thickness = max(14.0, radius * 0.28)
        ring_rect = QRectF(cx - radius, cy - radius, radius * 2.0, radius * 2.0)

        if not self._slices:
            empty_clr = QColor(15, 23, 42, 24) if light else QColor(255, 255, 255, 18)
            p.setPen(QPen(empty_clr, thickness))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(ring_rect)
        else:
            start_deg = 90.0  # 12 o'clock in Qt (CCW positive, so subtract span for CW)
            gap_deg = 2.4 if len(self._slices) > 1 else 0.0
            for idx, (_, pct, color_hex) in enumerate(self._slices):
                span_deg = max(0.0, (pct / 100.0) * 360.0)
                draw_span = max(1.0, span_deg - gap_deg)
                is_hov = idx == self._hovered_idx
                clr = QColor(color_hex)
                if self._hovered_idx != -1 and not is_hov:
                    clr.setAlpha(115)
                pen = QPen(clr, thickness + (3.0 if is_hov else 0.0), Qt.SolidLine, Qt.FlatCap)
                p.setPen(pen)
                p.setBrush(Qt.NoBrush)
                # Qt drawArc uses 1/16th degrees; negative span draws clockwise
                p.drawArc(ring_rect, int(round((start_deg - gap_deg / 2.0) * 16)), int(round(-draw_span * 16)))
                start_deg -= span_deg

        # Centered label
        if 0 <= self._hovered_idx < len(self._slices):
            top_txt = self._slices[self._hovered_idx][0]
            sub_txt = f"%{self._slices[self._hovered_idx][1]:.1f}".replace(".", ",")
            top_clr = QColor(self._slices[self._hovered_idx][2])
        else:
            top_txt = self._center_count
            sub_txt = self._center_sub
            top_clr = QColor(t["text_primary"])

        f_big = QFont("Segoe UI")
        f_big.setPointSizeF(14.5 if len(top_txt) <= 3 else 11.5)
        f_big.setWeight(80)
        p.setFont(f_big)
        p.setPen(top_clr)
        p.drawText(QRectF(cx - 56, cy - 22, 112, 24), Qt.AlignCenter, top_txt)

        f_sub = QFont("Segoe UI")
        f_sub.setPointSizeF(8.5)
        f_sub.setWeight(60)
        p.setFont(f_sub)
        p.setPen(QColor(t["text_muted"]))
        p.drawText(QRectF(cx - 56, cy + 3, 112, 18), Qt.AlignCenter, sub_txt)


class PortfolioSummaryPanel(QFrame):
    """Right-side theme-aware summary panel with Donut Chart, aligned legend, and 2x2 KPI summary grid."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("SummarySidePanel")
        self.setFixedWidth(296)
        self._last_pl_positive = True
        self._kpi_titles: list = []
        self._legend_labels: list = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(12)

        self._lbl_title = QLabel("Portföy Dağılımı")
        lay.addWidget(self._lbl_title)

        self.donut = PortfolioDonutWidget(self)
        lay.addWidget(self.donut)

        # Compact 2-column legend
        self.legend_widget = QWidget(self)
        self.legend_widget.setStyleSheet("background: transparent;")
        self.legend_grid = QGridLayout(self.legend_widget)
        self.legend_grid.setContentsMargins(2, 0, 2, 0)
        self.legend_grid.setHorizontalSpacing(10)
        self.legend_grid.setVerticalSpacing(6)
        lay.addWidget(self.legend_widget)

        self._sep = QFrame()
        self._sep.setFixedHeight(1)
        lay.addWidget(self._sep)

        # 2x2 KPI mini-grid
        kpi_grid = QGridLayout()
        kpi_grid.setContentsMargins(0, 2, 0, 0)
        kpi_grid.setHorizontalSpacing(12)
        kpi_grid.setVerticalSpacing(12)

        self.lbl_cost = self._add_kpi_cell(kpi_grid, 0, 0, "Toplam Maliyet")
        self.lbl_pl = self._add_kpi_cell(kpi_grid, 0, 1, "Toplam K/Z")
        self.lbl_div = self._add_kpi_cell(kpi_grid, 1, 0, "Yıllık Temettü")
        self.lbl_assets = self._add_kpi_cell(kpi_grid, 1, 1, "Döviz / Altın")
        self._kpi_values = [self.lbl_cost, self.lbl_pl, self.lbl_div, self.lbl_assets]
        lay.addLayout(kpi_grid)
        lay.addStretch(1)
        self.apply_theme()

    def _add_kpi_cell(self, grid: QGridLayout, row: int, col: int, title: str) -> QLabel:
        box = QWidget()
        box.setStyleSheet("background: transparent;")
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(3)
        t_lbl = QLabel(title)
        val = QLabel("—")
        v.addWidget(t_lbl)
        v.addWidget(val)
        grid.addWidget(box, row, col)
        self._kpi_titles.append(t_lbl)
        return val

    def apply_theme(self):
        t = get_theme()
        self.setStyleSheet(
            f"""
            QFrame#SummarySidePanel {{
                background: {t['bg_surface']};
                border: 1px solid {t['border_hairline']};
                border-top: 1px solid {t['border_top_glow']};
                border-radius: 14px;
            }}
            """
        )
        self._lbl_title.setStyleSheet(
            f"color: {t['text_primary']}; font-size: 13.5px; font-weight: 700; font-family: {SANS_FONT}; "
            "background: transparent; border: none;"
        )
        self._sep.setStyleSheet(f"background: {t['border_divider']}; border: none;")

        title_qss = (
            f"color: {t['text_muted']}; font-size: 10.5px; font-weight: 600; font-family: {SANS_FONT}; "
            "background: transparent; border: none;"
        )
        for lbl_t in self._kpi_titles:
            lbl_t.setStyleSheet(title_qss)

        base_val_qss = (
            f"color: {t['text_primary']}; font-size: 12.5px; font-weight: 700; font-family: {MONO_FONT}; "
            "background: transparent; border: none;"
        )
        self.lbl_cost.setStyleSheet(base_val_qss)
        self.lbl_assets.setStyleSheet(base_val_qss)

        pl_clr = t["accent_emerald"] if self._last_pl_positive else t["accent_crimson"]
        self.lbl_pl.setStyleSheet(
            f"color: {pl_clr}; font-size: 12.5px; font-weight: 700; font-family: {MONO_FONT}; "
            "background: transparent; border: none;"
        )
        self.lbl_div.setStyleSheet(
            f"color: {t['accent_gold']}; font-size: 12.5px; font-weight: 700; font-family: {MONO_FONT}; "
            "background: transparent; border: none;"
        )

        name_qss = (
            f"color: {t['text_primary']}; font-size: 11px; font-weight: 700; font-family: {SANS_FONT}; "
            "background: transparent; border: none;"
        )
        pct_qss = (
            f"color: {t['text_muted']}; font-size: 10.5px; font-family: {MONO_FONT}; "
            "background: transparent; border: none;"
        )
        alive_pairs = []
        for lbl_name, lbl_pct in self._legend_labels:
            if not sip.isdeleted(lbl_name) and not sip.isdeleted(lbl_pct):
                lbl_name.setStyleSheet(name_qss)
                lbl_pct.setStyleSheet(pct_qss)
                alive_pairs.append((lbl_name, lbl_pct))
        self._legend_labels = alive_pairs
        self.donut.update()

    def update_summary(
        self,
        slices: list,
        stock_count: int,
        cost_text: str,
        pl_text: str,
        pl_positive: bool,
        div_text: str,
        assets_text: str,
    ):
        t = get_theme()
        self._last_pl_positive = bool(pl_positive)
        self.donut.set_data(slices, str(stock_count), "Hisse")

        while self.legend_grid.count():
            item = self.legend_grid.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._legend_labels = []

        for idx, (ticker, pct, clr) in enumerate(slices[:6]):
            cell = QWidget(self.legend_widget)
            cell.setStyleSheet("background: transparent;")
            h = QHBoxLayout(cell)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(6)
            dot = QLabel("●")
            dot.setStyleSheet(f"color: {clr}; font-size: 9px; background: transparent; border: none;")
            lbl = QLabel(f"{ticker}")
            lbl.setStyleSheet(
                f"color: {t['text_primary']}; font-size: 11px; font-weight: 700; font-family: {SANS_FONT}; "
                "background: transparent; border: none;"
            )
            pct_lbl = QLabel(f"%{pct:.1f}".replace(".", ","))
            pct_lbl.setStyleSheet(
                f"color: {t['text_muted']}; font-size: 10.5px; font-family: {MONO_FONT}; background: transparent; border: none;"
            )
            h.addWidget(dot)
            h.addWidget(lbl)
            h.addStretch()
            h.addWidget(pct_lbl)
            self.legend_grid.addWidget(cell, idx // 2, idx % 2)
            self._legend_labels.append((lbl, pct_lbl))

        self.lbl_cost.setText(cost_text)
        pl_clr = t["accent_emerald"] if self._last_pl_positive else t["accent_crimson"]
        self.lbl_pl.setText(pl_text)
        self.lbl_pl.setStyleSheet(
            f"color: {pl_clr}; font-size: 12.5px; font-weight: 700; font-family: {MONO_FONT}; "
            "background: transparent; border: none;"
        )
        self.lbl_div.setText(div_text)
        self.lbl_div.setStyleSheet(
            f"color: {t['accent_gold']}; font-size: 12.5px; font-weight: 700; font-family: {MONO_FONT}; "
            "background: transparent; border: none;"
        )
        self.lbl_assets.setText(assets_text)


class StockLedgerRow(QFrame):
    """
    Ultra-clean Akbank/Linear-inspired stock row with circular monogram, crisp typography,
    slim allocation bar, right-aligned tabular value/P&L, and hover-reveal monochrome vector actions.
    """

    chart_requested = pyqtSignal(str)
    ai_requested = pyqtSignal(str)
    edit_requested = pyqtSignal(str)
    delete_requested = pyqtSignal(str)
    context_menu_requested = pyqtSignal(object, str, object)

    def __init__(
        self,
        ticker: str,
        clean_ticker: str,
        subtitle_text: str,
        daily_text: str,
        daily_positive: bool,
        value_text: str,
        pl_text: str,
        pl_positive: bool,
        weight_pct: float,
        weight_color: str,
        tooltip_text: str,
        show_divider: bool = True,
        flash_direction: int = 0,  # +1 green flash, -1 red flash, 0 none
        compact: bool = False,
        parent=None,
    ):
        super().__init__(parent)
        t = get_theme()
        self.ticker = ticker
        self._show_divider = show_divider
        self._compact = bool(compact)
        self._hovered = False
        self._focused = False
        self._analyzing = False
        self._last_daily_positive = bool(daily_positive)
        self._last_pl_positive = bool(pl_positive)
        self.setObjectName("StockLedgerRow")
        self.setFixedHeight(52 if self._compact else 68)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setToolTip(tooltip_text)

        self._rebuild_row_qss(t)
        self.setStyleSheet(self._idle_qss)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 6 if self._compact else 11, 16, 6 if self._compact else 11)
        lay.setSpacing(14)

        # 1. Circular monogram avatar
        avatar = MonogramAvatar(clean_ticker, size=32 if self._compact else 38, parent=self)
        lay.addWidget(avatar)

        # 2. Ticker + Daily micro-pill + clean subtitle
        info_col = QVBoxLayout()
        info_col.setContentsMargins(0, 0, 0, 0)
        info_col.setSpacing(1 if self._compact else 3)

        top_line = QHBoxLayout()
        top_line.setContentsMargins(0, 0, 0, 0)
        top_line.setSpacing(8)

        self._lbl_ticker = QLabel(clean_ticker)
        self._lbl_ticker.setStyleSheet(
            f"color: {t['text_primary']}; font-size: {12.5 if self._compact else 13.5}px; font-weight: 800; letter-spacing: 0.4px; "
            f"font-family: {SANS_FONT}; background: transparent; border: none;"
        )
        top_line.addWidget(self._lbl_ticker)

        self._daily_positive = None
        self.lbl_daily = QLabel(daily_text or "")
        self._apply_daily_pill_style(daily_positive)
        self.lbl_daily.setVisible(bool(daily_text))
        top_line.addWidget(self.lbl_daily)

        self.lbl_analyzing_badge = QLabel("✦ Analiz ediliyor...")
        self.lbl_analyzing_badge.setStyleSheet(build_pill_qss("violet"))
        self.lbl_analyzing_badge.setVisible(False)
        top_line.addWidget(self.lbl_analyzing_badge)
        top_line.addStretch()

        self.lbl_sub = QLabel(subtitle_text)
        self.lbl_sub.setStyleSheet(
            f"color: {t['text_secondary']}; font-size: {10.8 if self._compact else 11.5}px; font-weight: 500; font-family: {SANS_FONT}; "
            "background: transparent; border: none;"
        )
        info_col.addLayout(top_line)
        info_col.addWidget(self.lbl_sub)
        lay.addLayout(info_col, 3)

        # 3. Slim allocation progress bar
        self.alloc_bar = AllocationBar(weight_pct, bar_color=weight_color, parent=self)
        lay.addWidget(self.alloc_bar)

        # 4. Right-aligned Value & Semantic P/L
        val_col = QVBoxLayout()
        val_col.setContentsMargins(0, 0, 0, 0)
        val_col.setSpacing(1 if compact else 2)

        self.lbl_val = QLabel(value_text)
        self.lbl_val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.lbl_val.setStyleSheet(
            f"color: {t['text_primary']}; font-size: {13 if compact else 14}px; font-weight: 800; font-family: {MONO_FONT}; "
            "background: transparent; border: none;"
        )

        self._pl_positive = None
        self.lbl_pl = QLabel(pl_text)
        self.lbl_pl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self._apply_pl_style(pl_positive)
        val_col.addWidget(self.lbl_val)
        val_col.addWidget(self.lbl_pl)
        lay.addLayout(val_col, 2)

        # 5. Quiet hover-reveal action icons (fixed width slot so numbers never jump on hover!)
        self.actions_slot = QWidget(self)
        self.actions_slot.setFixedWidth(122)
        self.actions_slot.setStyleSheet("background: transparent;")
        act_lay = QHBoxLayout(self.actions_slot)
        act_lay.setContentsMargins(6, 0, 0, 0)
        act_lay.setSpacing(2)

        self.btn_chart = VectorIconButton("chart", "Teknik Analiz Grafiği", 28, "#64748B", ACCENT_CYAN, "rgba(56,189,248,0.14)", parent=self.actions_slot)
        self.btn_ai = VectorIconButton("ai", "Plutus AI Analizi", 28, "#64748B", "#C4B5FD", "rgba(139,92,246,0.16)", parent=self.actions_slot)
        self.btn_edit = VectorIconButton("edit", "Lot / Maliyet Düzenle", 28, "#64748B", ACCENT_GOLD, "rgba(251,191,36,0.14)", parent=self.actions_slot)
        self.btn_del = VectorIconButton("trash", "Portföyden Sil", 28, "#64748B", "#EF4444", "rgba(239,68,68,0.14)", parent=self.actions_slot)

        self.btn_chart.clicked.connect(lambda: self.chart_requested.emit(self.ticker))
        self.btn_ai.clicked.connect(lambda: self.ai_requested.emit(self.ticker))
        self.btn_edit.clicked.connect(lambda: self.edit_requested.emit(self.ticker))
        self.btn_del.clicked.connect(lambda: self.delete_requested.emit(self.ticker))

        self._hover_btns = (self.btn_chart, self.btn_ai, self.btn_edit, self.btn_del)
        for b in self._hover_btns:
            b.setVisible(False)
            act_lay.addWidget(b)

        # Subtle resting '...' cue on far right when not hovered
        self.btn_more_hint = VectorIconButton("more", "İşlemler (Üzerine gelin veya sağ tıklayın)", 28, "#475569", "#94A3B8", "rgba(255,255,255,0.06)", parent=self.actions_slot)
        self.btn_more_hint.clicked.connect(
            lambda: self.context_menu_requested.emit(
                self.btn_more_hint.mapTo(self, self.btn_more_hint.rect().bottomLeft()),
                self.ticker,
                self,
            )
        )
        act_lay.addStretch()
        act_lay.addWidget(self.btn_more_hint)
        lay.addWidget(self.actions_slot)

        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(lambda pos: self.context_menu_requested.emit(pos, self.ticker, self))

        # Subtle live price-change flash
        if flash_direction != 0:
            self.trigger_flash(flash_direction)

    def _rebuild_row_qss(self, t: dict):
        border_bottom = f"border-bottom: 1px solid {t['border_divider']};" if self._show_divider else "border-bottom: none;"
        self._border_bottom = border_bottom
        self._idle_qss = (
            f"QFrame#StockLedgerRow {{ background: transparent; border: none; border-left: 2px solid transparent; {border_bottom} }}"
        )
        self._hover_qss = (
            f"QFrame#StockLedgerRow {{ background: {t['row_hover']}; border: none; border-left: 2px solid transparent; {border_bottom} }}"
        )
        self._focus_qss = (
            f"QFrame#StockLedgerRow {{ background: {t['row_hover']}; border: none; "
            f"border-left: 2px solid {t['accent_cyan']}; {border_bottom} }}"
        )
        self._analyzing_qss = (
            f"QFrame#StockLedgerRow {{ background: rgba(139, 92, 246, 0.09); border: none; "
            f"border-left: 2px solid {t['accent_violet']}; {border_bottom} }}"
        )

    def apply_theme(self):
        if sip.isdeleted(self):
            return
        t = get_theme()
        self._rebuild_row_qss(t)
        self._lbl_ticker.setStyleSheet(
            f"color: {t['text_primary']}; font-size: {12.5 if self._compact else 13.5}px; font-weight: 800; letter-spacing: 0.4px; "
            f"font-family: {SANS_FONT}; background: transparent; border: none;"
        )
        self.lbl_sub.setStyleSheet(
            f"color: {t['text_secondary']}; font-size: {10.8 if self._compact else 11.5}px; font-weight: 500; font-family: {SANS_FONT}; "
            "background: transparent; border: none;"
        )
        self.lbl_val.setStyleSheet(
            f"color: {t['text_primary']}; font-size: {13 if self._compact else 14}px; font-weight: 800; font-family: {MONO_FONT}; "
            "background: transparent; border: none;"
        )
        self.lbl_analyzing_badge.setStyleSheet(build_pill_qss("violet"))
        self._apply_daily_pill_style(self._last_daily_positive, force=True)
        self._apply_pl_style(self._last_pl_positive, force=True)
        self.alloc_bar.apply_theme()
        for b in (*self._hover_btns, self.btn_more_hint):
            b.update()
        self._restore_style()

    def _apply_daily_pill_style(self, daily_positive: bool, force: bool = False):
        flag = bool(daily_positive)
        self._last_daily_positive = flag
        if not force and self._daily_positive is flag:
            return
        self._daily_positive = flag
        self.lbl_daily.setStyleSheet(build_pill_qss("positive" if flag else "negative"))

    def _apply_pl_style(self, pl_positive: bool, force: bool = False):
        flag = bool(pl_positive)
        self._last_pl_positive = flag
        if not force and self._pl_positive is flag:
            return
        self._pl_positive = flag
        t = get_theme()
        pl_clr = t["accent_emerald"] if flag else t["accent_crimson"]
        self.lbl_pl.setStyleSheet(
            f"color: {pl_clr}; font-size: 11.5px; font-weight: 700; font-family: {MONO_FONT}; "
            "background: transparent; border: none;"
        )

    def trigger_flash(self, direction: int):
        """Briefly tints row background emerald (+1) or coral (-1) without tearing down widgets."""
        if direction == 0 or self._analyzing or sip.isdeleted(self):
            return
        light = is_light_mode()
        if direction > 0:
            tint = "rgba(5, 150, 105, 0.14)" if light else "rgba(16, 185, 129, 0.16)"
        else:
            tint = "rgba(220, 38, 38, 0.14)" if light else "rgba(239, 68, 68, 0.16)"
        self.setStyleSheet(f"QFrame#StockLedgerRow {{ background: {tint}; border: none; border-left: 2px solid transparent; {self._border_bottom} }}")
        QTimer.singleShot(360, self._restore_style)

    def update_live_quote(
        self,
        subtitle_text: str,
        daily_text: str,
        daily_positive: bool,
        value_text: str,
        pl_text: str,
        pl_positive: bool,
        weight_pct: float,
        tooltip_text: str = None,
        flash_direction: int = 0,
    ):
        """Zero-flicker in-place quote update preserving hover state, action buttons, and scroll position."""
        if sip.isdeleted(self):
            return
        self.lbl_sub.setText(subtitle_text)
        self.lbl_daily.setText(daily_text or "")
        self.lbl_daily.setVisible(bool(daily_text))
        self._apply_daily_pill_style(daily_positive)
        self.lbl_val.setText(value_text)
        self.lbl_pl.setText(pl_text)
        self._apply_pl_style(pl_positive)
        self.alloc_bar.set_weight(weight_pct)
        if tooltip_text is not None:
            self.setToolTip(tooltip_text)
        if flash_direction != 0:
            self.trigger_flash(flash_direction)

    def set_analyzing(self, active: bool):
        """Shows or hides the inline violet AI-analyzing pill badge & subtle left accent bar."""
        self._analyzing = bool(active)
        if not sip.isdeleted(self.lbl_analyzing_badge):
            self.lbl_analyzing_badge.setVisible(self._analyzing)
        self._restore_style()

    def _sync_actions_visibility(self):
        show_actions = self._hovered or self._focused
        self.btn_more_hint.setVisible(not show_actions)
        for b in self._hover_btns:
            b.setVisible(show_actions)

    def _restore_style(self):
        if not sip.isdeleted(self):
            if self._analyzing:
                self.setStyleSheet(self._analyzing_qss)
            elif self._focused:
                self.setStyleSheet(self._focus_qss)
            else:
                self.setStyleSheet(self._hover_qss if self._hovered else self._idle_qss)

    def enterEvent(self, event):
        self._hovered = True
        self._restore_style()
        self._sync_actions_visibility()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self._restore_style()
        self._sync_actions_visibility()
        super().leaveEvent(event)

    def focusInEvent(self, event):
        self._focused = True
        self._restore_style()
        self._sync_actions_visibility()
        super().focusInEvent(event)

    def focusOutEvent(self, event):
        self._focused = False
        self._restore_style()
        self._sync_actions_visibility()
        super().focusOutEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.chart_requested.emit(self.ticker)
            return
        super().keyPressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.chart_requested.emit(self.ticker)
        super().mouseDoubleClickEvent(event)


class FavoriteLedgerRow(QFrame):
    """Calm hairline watchlist row matching StockLedgerRow aesthetics."""

    chart_requested = pyqtSignal(str)
    ai_requested = pyqtSignal(str)
    remove_requested = pyqtSignal(str)
    context_menu_requested = pyqtSignal(object, str, object)

    def __init__(
        self,
        ticker: str,
        clean_ticker: str,
        price_text: str,
        change_text: str,
        change_positive: bool,
        in_portfolio: bool,
        yield_pct: float,
        show_divider: bool = True,
        parent=None,
        compact: bool = False,
    ):
        super().__init__(parent)
        self.ticker = ticker
        self._show_divider = show_divider
        self._compact = bool(compact)
        self._in_portfolio = bool(in_portfolio)
        self._hovered = False
        self._focused = False
        self._last_change_positive = bool(change_positive)
        self.setObjectName("FavoriteLedgerRow")
        self.setFixedHeight(52 if self._compact else 64)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)

        t = get_theme()
        self._rebuild_row_qss(t)
        self.setStyleSheet(self._idle_qss)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 6 if self._compact else 11, 16, 6 if self._compact else 11)
        lay.setSpacing(14)

        lay.addWidget(MonogramAvatar(clean_ticker, size=32 if self._compact else 36, parent=self))

        info = QVBoxLayout()
        info.setSpacing(1 if self._compact else 2)
        top = QHBoxLayout()
        top.setSpacing(8)
        self._lbl_ticker = QLabel(clean_ticker)
        top.addWidget(self._lbl_ticker)
        badge_txt = "Portföyde" if self._in_portfolio else "Takip"
        self._lbl_badge = QLabel(badge_txt)
        top.addWidget(self._lbl_badge)
        top.addStretch()
        info.addLayout(top)
        self._lbl_yield = QLabel(f"5Y Ort. Temettü Verimi: %{yield_pct:.2f}".replace(".", ","))
        info.addWidget(self._lbl_yield)
        lay.addLayout(info, 1)

        val_col = QVBoxLayout()
        val_col.setSpacing(1 if self._compact else 2)
        self.lbl_price = QLabel(price_text)
        self.lbl_price.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self._change_positive = None
        self.lbl_change = QLabel(change_text)
        self.lbl_change.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        val_col.addWidget(self.lbl_price)
        val_col.addWidget(self.lbl_change)
        lay.addLayout(val_col)

        act_slot = QWidget(self)
        act_slot.setFixedWidth(96)
        act_slot.setStyleSheet("background: transparent;")
        al = QHBoxLayout(act_slot)
        al.setContentsMargins(8, 0, 0, 0)
        al.setSpacing(2)
        self.btn_chart = VectorIconButton("chart", "Teknik Grafik", 28, "#64748B", ACCENT_CYAN, "rgba(56,189,248,0.14)", parent=act_slot)
        self.btn_ai = VectorIconButton("ai", "Plutus AI Analizi", 28, "#64748B", "#C4B5FD", "rgba(139,92,246,0.16)", parent=act_slot)
        self.btn_rm = VectorIconButton("trash", "Favorilerden Çıkar", 28, "#64748B", "#EF4444", "rgba(239,68,68,0.14)", parent=act_slot)
        self.btn_chart.clicked.connect(lambda: self.chart_requested.emit(self.ticker))
        self.btn_ai.clicked.connect(lambda: self.ai_requested.emit(self.ticker))
        self.btn_rm.clicked.connect(lambda: self.remove_requested.emit(self.ticker))
        for b in (self.btn_chart, self.btn_ai, self.btn_rm):
            al.addWidget(b)
        lay.addWidget(act_slot)

        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(lambda pos: self.context_menu_requested.emit(pos, self.ticker, self))
        self.apply_theme()

    def _rebuild_row_qss(self, t: dict):
        border_bottom = f"border-bottom: 1px solid {t['border_divider']};" if self._show_divider else "border-bottom: none;"
        self._border_bottom = border_bottom
        self._idle_qss = f"QFrame#FavoriteLedgerRow {{ background: transparent; border: none; border-left: 2px solid transparent; {border_bottom} }}"
        self._hover_qss = f"QFrame#FavoriteLedgerRow {{ background: {t['row_hover']}; border: none; border-left: 2px solid transparent; {border_bottom} }}"
        self._focus_qss = (
            f"QFrame#FavoriteLedgerRow {{ background: {t['row_hover']}; border: none; "
            f"border-left: 2px solid {t['accent_cyan']}; {border_bottom} }}"
        )

    def apply_theme(self):
        if sip.isdeleted(self):
            return
        t = get_theme()
        self._rebuild_row_qss(t)
        self._lbl_ticker.setStyleSheet(
            f"color: {t['text_primary']}; font-size: {12.5 if self._compact else 13.5}px; font-weight: 800; font-family: {SANS_FONT}; background: transparent; border: none;"
        )
        self._lbl_badge.setStyleSheet(build_pill_qss("positive" if self._in_portfolio else "neutral"))
        self._lbl_yield.setStyleSheet(
            f"color: {t['text_muted']}; font-size: {10.5 if self._compact else 11}px; font-family: {SANS_FONT}; background: transparent; border: none;"
        )
        self.lbl_price.setStyleSheet(
            f"color: {t['text_primary']}; font-size: {13 if self._compact else 14}px; font-weight: 800; font-family: {MONO_FONT}; background: transparent; border: none;"
        )
        self._apply_change_style(self._last_change_positive, force=True)
        for b in (self.btn_chart, self.btn_ai, self.btn_rm):
            b.update()
        self._restore_style()

    def _apply_change_style(self, change_positive: bool, force: bool = False):
        flag = bool(change_positive)
        self._last_change_positive = flag
        if not force and self._change_positive is flag:
            return
        self._change_positive = flag
        t = get_theme()
        chg_clr = t["accent_emerald"] if flag else t["accent_crimson"]
        self.lbl_change.setStyleSheet(
            f"color: {chg_clr}; font-size: 11.5px; font-weight: 700; font-family: {MONO_FONT}; background: transparent; border: none;"
        )

    def _restore_style(self):
        if not sip.isdeleted(self):
            if self._focused:
                self.setStyleSheet(self._focus_qss)
            else:
                self.setStyleSheet(self._hover_qss if self._hovered else self._idle_qss)

    def update_live_quote(self, price_text: str, change_text: str, change_positive: bool, flash_direction: int = 0):
        if sip.isdeleted(self):
            return
        self.lbl_price.setText(price_text)
        self.lbl_change.setText(change_text)
        self._apply_change_style(change_positive)
        if flash_direction != 0:
            light = is_light_mode()
            if flash_direction > 0:
                tint = "rgba(5, 150, 105, 0.14)" if light else "rgba(16, 185, 129, 0.16)"
            else:
                tint = "rgba(220, 38, 38, 0.14)" if light else "rgba(239, 68, 68, 0.16)"
            self.setStyleSheet(f"QFrame#FavoriteLedgerRow {{ background: {tint}; border: none; border-left: 2px solid transparent; {self._border_bottom} }}")
            QTimer.singleShot(360, self._restore_style)

    def enterEvent(self, event):
        self._hovered = True
        self._restore_style()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self._restore_style()
        super().leaveEvent(event)

    def focusInEvent(self, event):
        self._focused = True
        self._restore_style()
        super().focusInEvent(event)

    def focusOutEvent(self, event):
        self._focused = False
        self._restore_style()
        super().focusOutEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.chart_requested.emit(self.ticker)
            return
        super().keyPressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.chart_requested.emit(self.ticker)
        super().mouseDoubleClickEvent(event)


class AssetLedgerRow(QFrame):
    """Calm hairline FX / precious metal asset row with circular currency/metal monogram."""

    chart_requested = pyqtSignal(str)
    delete_requested = pyqtSignal(str)

    _ASSET_BADGES = {
        "Dolar": ("$", ("#38BDF8", "#132536")),
        "Euro": ("€", ("#818CF8", "#1D1E38")),
        "Sterlin": ("£", ("#C4B5FD", "#231B36")),
        "İsviçre Frangı": ("Fr", ("#94A3B8", "#1E2634")),
        "Gram Altın": ("Au", ("#FBBF24", "#2B2314")),
        "Çeyrek Altın": ("Çy", ("#FBBF24", "#2B2314")),
        "Yarım Altın": ("Yr", ("#FBBF24", "#2B2314")),
        "Tam Altın": ("Tm", ("#F59E0B", "#2B2112")),
        "Cumhuriyet Altını": ("Cm", ("#F59E0B", "#2B2112")),
        "Ata Altın": ("At", ("#F59E0B", "#2B2112")),
        "Reşat Altın": ("Rş", ("#F59E0B", "#2B2112")),
        "Gremse Altın": ("Gr", ("#F59E0B", "#2B2112")),
        "22 Ayar Bilezik (Gr)": ("22", ("#FBBF24", "#2B2314")),
        "Gram Gümüş": ("Ag", ("#CBD5E1", "#1E2530")),
        "Ons Gümüş (TL)": ("Ag", ("#CBD5E1", "#1E2530")),
    }

    def __init__(
        self,
        name: str,
        subtitle_text: str,
        total_text: str,
        mapped_symbol: str = None,
        show_divider: bool = True,
        parent=None,
        compact: bool = False,
    ):
        super().__init__(parent)
        self.asset_name = name
        self.mapped_symbol = mapped_symbol
        self._show_divider = show_divider
        self._compact = bool(compact)
        self._hovered = False
        self._focused = False
        self.setObjectName("AssetLedgerRow")
        self.setFixedHeight(52 if self._compact else 64)
        self.setFocusPolicy(Qt.TabFocus)

        t = get_theme()
        self._rebuild_row_qss(t)
        self.setStyleSheet(self._idle_qss)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 6 if self._compact else 11, 16, 6 if self._compact else 11)
        lay.setSpacing(14)

        abbr, pair = self._ASSET_BADGES.get(name, (name[:2].upper(), ("#FBBF24", "#2B2314")))
        lay.addWidget(MonogramAvatar(abbr, size=32 if self._compact else 36, accent_pair=pair, parent=self))

        info = QVBoxLayout()
        info.setSpacing(1 if self._compact else 2)
        self._lbl_name = QLabel(name)
        self.lbl_sub = QLabel(subtitle_text)
        info.addWidget(self._lbl_name)
        info.addWidget(self.lbl_sub)
        lay.addLayout(info, 1)

        self.lbl_val = QLabel(total_text)
        self.lbl_val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        lay.addWidget(self.lbl_val)

        act_slot = QWidget(self)
        act_slot.setFixedWidth(68)
        act_slot.setStyleSheet("background: transparent;")
        al = QHBoxLayout(act_slot)
        al.setContentsMargins(8, 0, 0, 0)
        al.setSpacing(2)
        al.addStretch()
        self._action_btns = []
        if mapped_symbol:
            btn_c = VectorIconButton("chart", "Canlı Grafik", 28, "#64748B", ACCENT_CYAN, "rgba(56,189,248,0.14)", parent=act_slot)
            btn_c.clicked.connect(lambda: self.chart_requested.emit(mapped_symbol))
            al.addWidget(btn_c)
            self._action_btns.append(btn_c)
        btn_d = VectorIconButton("trash", "Varlığı Sil", 28, "#64748B", "#EF4444", "rgba(239,68,68,0.14)", parent=act_slot)
        btn_d.clicked.connect(lambda: self.delete_requested.emit(name))
        al.addWidget(btn_d)
        self._action_btns.append(btn_d)
        lay.addWidget(act_slot)
        self.apply_theme()

    def _rebuild_row_qss(self, t: dict):
        border_bottom = f"border-bottom: 1px solid {t['border_divider']};" if self._show_divider else "border-bottom: none;"
        self._border_bottom = border_bottom
        self._idle_qss = f"QFrame#AssetLedgerRow {{ background: transparent; border: none; border-left: 2px solid transparent; {border_bottom} }}"
        self._hover_qss = f"QFrame#AssetLedgerRow {{ background: {t['row_hover']}; border: none; border-left: 2px solid transparent; {border_bottom} }}"
        self._focus_qss = (
            f"QFrame#AssetLedgerRow {{ background: {t['row_hover']}; border: none; "
            f"border-left: 2px solid {t['accent_cyan']}; {border_bottom} }}"
        )

    def apply_theme(self):
        if sip.isdeleted(self):
            return
        t = get_theme()
        self._rebuild_row_qss(t)
        self._lbl_name.setStyleSheet(
            f"color: {t['text_primary']}; font-size: {12.5 if self._compact else 13.5}px; font-weight: 700; font-family: {SANS_FONT}; background: transparent; border: none;"
        )
        self.lbl_sub.setStyleSheet(
            f"color: {t['text_secondary']}; font-size: {10.8 if self._compact else 11.5}px; font-family: {SANS_FONT}; background: transparent; border: none;"
        )
        self.lbl_val.setStyleSheet(
            f"color: {t['text_primary']}; font-size: {13 if self._compact else 14}px; font-weight: 800; font-family: {MONO_FONT}; background: transparent; border: none;"
        )
        for b in self._action_btns:
            b.update()
        self._restore_style()

    def _restore_style(self):
        if not sip.isdeleted(self):
            if self._focused:
                self.setStyleSheet(self._focus_qss)
            else:
                self.setStyleSheet(self._hover_qss if self._hovered else self._idle_qss)

    def update_live_quote(self, subtitle_text: str, total_text: str, flash_direction: int = 0):
        if sip.isdeleted(self):
            return
        self.lbl_sub.setText(subtitle_text)
        self.lbl_val.setText(total_text)
        if flash_direction != 0:
            light = is_light_mode()
            if flash_direction > 0:
                tint = "rgba(5, 150, 105, 0.14)" if light else "rgba(16, 185, 129, 0.16)"
            else:
                tint = "rgba(220, 38, 38, 0.14)" if light else "rgba(239, 68, 68, 0.16)"
            self.setStyleSheet(f"QFrame#AssetLedgerRow {{ background: {tint}; border: none; border-left: 2px solid transparent; {self._border_bottom} }}")
            QTimer.singleShot(360, self._restore_style)

    def enterEvent(self, event):
        self._hovered = True
        self._restore_style()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self._restore_style()
        super().leaveEvent(event)

    def focusInEvent(self, event):
        self._focused = True
        self._restore_style()
        super().focusInEvent(event)

    def focusOutEvent(self, event):
        self._focused = False
        self._restore_style()
        super().focusOutEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and self.mapped_symbol:
            self.chart_requested.emit(self.mapped_symbol)
            return
        super().keyPressEvent(event)


class AIStatusToast(QWidget):
    """
    Non-blocking floating Dynamic-Island-style AI status pill painted with 60 FPS QPainter.
    Shows an orbital cyan-violet spinner around a 4-point sparkle, live 3-step stage progress,
    shimmering bottom progress line, and a clean cancel button. Zero QGraphicsDropShadowEffect.
    """

    cancel_requested = pyqtSignal()

    def __init__(self, parent_widget: QWidget, left_sidebar_width: int = 224):
        super().__init__(parent_widget)
        self._parent = parent_widget
        self._sidebar_w = int(left_sidebar_width)
        self._ticker = ""
        self._step = 1
        self._status_msg = "Plutus AI başlatılıyor..."
        self._state = "idle"  # "running" | "done" | "idle"
        self._angle = 0.0
        self._shimmer = 0.0
        self._bar_fill = 0.12
        self._bar_target = 0.30
        self._slide_anim = None

        self.setFixedSize(416, 66)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.hide()

        self.btn_cancel = QPushButton("✕", self)
        self.btn_cancel.setFixedSize(26, 26)
        self.btn_cancel.setCursor(Qt.PointingHandCursor)
        self.btn_cancel.setFocusPolicy(Qt.TabFocus)
        self.btn_cancel.setToolTip("AI analizini iptal et")
        t = get_theme()
        self.btn_cancel.setStyleSheet(
            f"QPushButton {{ background: transparent; color: {t['text_secondary']}; border: none; border-radius: 7px; "
            "font-size: 13px; font-weight: 700; } "
            f"QPushButton:hover {{ background: rgba(239, 68, 68, 0.22); color: {t['accent_crimson']}; }} "
            f"QPushButton:focus {{ border: 1.5px solid {t['accent_cyan']}; outline: none; }}"
        )
        self.btn_cancel.move(self.width() - 36, 10)
        self.btn_cancel.clicked.connect(self.cancel_requested.emit)

        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(24)  # ~42 FPS smooth low-CPU spin & shimmer
        self._anim_timer.timeout.connect(self._on_frame)

        self._auto_hide_timer = QTimer(self)
        self._auto_hide_timer.setSingleShot(True)
        self._auto_hide_timer.timeout.connect(self._slide_out)

        self._parent.installEventFilter(self)

    def eventFilter(self, obj, event):
        if obj is self._parent and event.type() in (QEvent.Resize, QEvent.Show):
            self.reposition()
        return super().eventFilter(obj, event)

    def _target_pos(self) -> QPoint:
        pw = self._parent.width()
        # Center nicely over the right content area (excluding left sidebar)
        content_left = self._sidebar_w if pw > self._sidebar_w + self.width() + 40 else 0
        content_w = max(self.width(), pw - content_left)
        x = content_left + (content_w - self.width()) // 2
        y = 12
        return QPoint(max(12, x), y)

    def reposition(self):
        if sip.isdeleted(self):
            return
        if not self._slide_anim or self._slide_anim.state() != QPropertyAnimation.Running:
            self.move(self._target_pos())
        if self.isVisible():
            self.raise_()

    def start_analysis(self, clean_ticker: str):
        if sip.isdeleted(self):
            return
        self._ticker = str(clean_ticker or "").replace(".IS", "").upper()
        self._step = 1
        self._status_msg = "Adım 1/3 • Piyasa ve teknik veriler alınıyor..."
        self._state = "running"
        self._bar_fill = 0.08
        self._bar_target = 0.32
        self.btn_cancel.setVisible(True)

        end_pos = self._target_pos()
        start_pos = QPoint(end_pos.x(), end_pos.y() - 28)

        self._auto_hide_timer.stop()
        if self._slide_anim:
            self._slide_anim.stop()

        if self.isVisible():
            cur_start = self.pos()
        else:
            self.move(start_pos)
            cur_start = start_pos
            self.show()
        self.raise_()
        self._anim_timer.start()

        anim = QPropertyAnimation(self, b"pos", self)
        anim.setDuration(220)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.setStartValue(cur_start)
        anim.setEndValue(end_pos)
        self._slide_anim = anim
        anim.start()
        self.update()

    def update_stage(self, step: int, message: str):
        if sip.isdeleted(self) or self._state != "running":
            return
        self._step = max(1, min(3, int(step or 1)))
        self._status_msg = f"Adım {self._step}/3 • {message}"
        targets = {1: 0.34, 2: 0.66, 3: 0.90}
        self._bar_target = targets.get(self._step, 0.85)
        self.update()

    def finish_success(self, clean_ticker: str = ""):
        if sip.isdeleted(self):
            return
        if clean_ticker:
            self._ticker = str(clean_ticker).replace(".IS", "").upper()
        self._state = "done"
        self._status_msg = "Rapor hazırlandı, pencere açılıyor..."
        self._bar_fill = 1.0
        self._bar_target = 1.0
        self.btn_cancel.setVisible(False)
        self._anim_timer.stop()
        self.update()
        self._auto_hide_timer.start(520)

    def cancel_and_hide(self):
        if sip.isdeleted(self):
            return
        self._state = "idle"
        self._anim_timer.stop()
        self._auto_hide_timer.stop()
        self._slide_out()

    def _slide_out(self):
        if sip.isdeleted(self) or not self.isVisible():
            return
        self._auto_hide_timer.stop()
        cur = self.pos()
        end = QPoint(cur.x(), cur.y() - 26)
        if self._slide_anim:
            self._slide_anim.stop()
        anim = QPropertyAnimation(self, b"pos", self)
        anim.setDuration(180)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.setStartValue(cur)
        anim.setEndValue(end)
        anim.finished.connect(
            lambda: self.hide()
            if (not sip.isdeleted(self) and self._state != "running")
            else None
        )
        self._slide_anim = anim
        anim.start()

    def _on_frame(self):
        if sip.isdeleted(self) or not self.isVisible():
            self._anim_timer.stop()
            return
        self._angle = (self._angle + 6.5) % 360.0
        self._shimmer = (self._shimmer + 0.025) % 1.0
        if self._bar_fill < self._bar_target:
            self._bar_fill = min(self._bar_target, self._bar_fill + 0.012)
        self.update()

    def shutdown(self):
        if hasattr(self, "_auto_hide_timer"):
            self._auto_hide_timer.stop()
        if hasattr(self, "_anim_timer"):
            self._anim_timer.stop()
        if self._slide_anim:
            self._slide_anim.stop()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)

        w, h = float(self.width()), float(self.height())
        rect = QRectF(1.0, 1.0, w - 2.0, h - 2.0)
        clip = QPainterPath()
        clip.addRoundedRect(rect, 14.0, 14.0)
        p.setClipPath(clip)

        # 1. Obsidian-violet glass card surface
        bg = QLinearGradient(0, 0, w, h)
        if self._state == "done":
            bg.setColorAt(0.0, QColor("#0F1D1B"))
            bg.setColorAt(1.0, QColor("#111722"))
        else:
            bg.setColorAt(0.0, QColor("#131827"))
            bg.setColorAt(0.55, QColor("#15192B"))
            bg.setColorAt(1.0, QColor("#1C1732"))
        p.fillRect(rect, QBrush(bg))

        # Subtle radial aura behind the orbital spinner
        cx, cy = 34.0, (h - 3.0) / 2.0
        aura = QRadialGradient(cx, cy, 34.0)
        if self._state == "done":
            aura.setColorAt(0.0, QColor(16, 185, 129, 70))
        else:
            aura.setColorAt(0.0, QColor(139, 92, 246, 72))
            aura.setColorAt(0.55, QColor(56, 189, 248, 28))
        aura.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.fillRect(QRectF(0, 0, 80, h), QBrush(aura))

        # 2. Left Orbital Spinner / Done Checkmark
        ring_r = 16.5
        ring_rect = QRectF(cx - ring_r, cy - ring_r, ring_r * 2.0, ring_r * 2.0)
        if self._state == "done":
            p.setBrush(QColor(16, 185, 129, 42))
            p.setPen(QPen(QColor(ACCENT_EMERALD), 1.8))
            p.drawEllipse(ring_rect)
            p.setPen(QPen(QColor("#6EE7B7"), 2.1, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawLine(QPointF(cx - 5.5, cy + 0.5), QPointF(cx - 1.5, cy + 4.5))
            p.drawLine(QPointF(cx - 1.5, cy + 4.5), QPointF(cx + 6.0, cy - 4.0))
        else:
            # Base subtle ring
            p.setBrush(QColor(11, 14, 20, 140))
            p.setPen(QPen(QColor(255, 255, 255, 22), 1.4))
            p.drawEllipse(ring_rect)

            # Rotating cyan arc
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(ACCENT_CYAN), 2.2, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(ring_rect, int(-self._angle * 16), int(-115 * 16))

            # Opposite rotating violet arc
            p.setPen(QPen(QColor("#A78BFA"), 2.2, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(ring_rect, int((-self._angle + 180.0) * 16), int(-105 * 16))

            # Center crisp 4-point AI sparkle star
            sp = QPainterPath()
            r_out = 7.2
            sp.moveTo(cx, cy - r_out)
            sp.quadTo(cx, cy, cx + r_out, cy)
            sp.quadTo(cx, cy, cx, cy + r_out)
            sp.quadTo(cx, cy, cx - r_out, cy)
            sp.quadTo(cx, cy, cx, cy - r_out)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#F8FAFC"))
            p.drawPath(sp)

        # 3. Title & Live Stage Subtitle
        text_x = 64.0
        text_w = w - text_x - 42.0
        title_txt = f"{self._ticker} — Plutus AI Analizi" if self._ticker else "Plutus AI Analizi"

        f_title = QFont("Segoe UI")
        f_title.setPointSizeF(9.8)
        f_title.setWeight(75)
        p.setFont(f_title)
        p.setPen(QColor("#F8FAFC"))
        p.drawText(QRectF(text_x, 12.0, text_w, 20.0), Qt.AlignVCenter | Qt.AlignLeft, title_txt)

        f_sub = QFont("Segoe UI")
        f_sub.setPointSizeF(8.4)
        f_sub.setWeight(55)
        p.setFont(f_sub)
        p.setPen(QColor("#6EE7B7" if self._state == "done" else "#94A3B8"))
        elided_sub = p.fontMetrics().elidedText(self._status_msg, Qt.ElideRight, int(text_w))
        p.drawText(QRectF(text_x, 34.0, text_w, 18.0), Qt.AlignVCenter | Qt.AlignLeft, elided_sub)

        # 4. Bottom Progress Shimmer Bar
        bar_y = h - 4.0
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 16))
        p.drawRect(QRectF(0.0, bar_y, w, 4.0))

        fill_w = max(18.0, w * self._bar_fill)
        if self._state == "done":
            p.setBrush(QColor(ACCENT_EMERALD))
        else:
            bar_grad = QLinearGradient(0.0, 0.0, fill_w, 0.0)
            sh_pos = max(0.05, min(0.95, self._shimmer))
            bar_grad.setColorAt(0.0, QColor(ACCENT_BLUE))
            bar_grad.setColorAt(sh_pos, QColor("#A78BFA"))
            bar_grad.setColorAt(1.0, QColor(ACCENT_CYAN))
            p.setBrush(QBrush(bar_grad))
        p.drawRect(QRectF(0.0, bar_y, fill_w, 4.0))

        # 5. Luminous Outer Gradient Border
        p.setClipping(False)
        border_grad = QLinearGradient(0, 0, w, h)
        if self._state == "done":
            border_grad.setColorAt(0.0, QColor(16, 185, 129, 145))
            border_grad.setColorAt(1.0, QColor(56, 189, 248, 95))
        else:
            border_grad.setColorAt(0.0, QColor(56, 189, 248, 120))
            border_grad.setColorAt(0.55, QColor(139, 92, 246, 145))
            border_grad.setColorAt(1.0, QColor(167, 139, 250, 125))
        p.setPen(QPen(QBrush(border_grad), 1.25))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(rect, 14.0, 14.0)


