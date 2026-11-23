# -*- coding: utf-8 -*-
"""
Layer 1 Unified plutus-ui-craft Design System:
Deep obsidian/slate surfaces (#0B0E14, #121721, #18202C), 1px hairline borders,
top-edge luminance elevation (zero CPU-heavy QGraphicsDropShadowEffect), 6px sleek scrollbars,
desaturated emerald (#10B981) / coral-crimson (#EF4444), and tabular monospace typography.
"""
from PyQt5.QtCore import QRectF, QSize, Qt
from PyQt5.QtGui import QColor, QFont, QPainter, QPalette, QPen
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QListView,
    QStyle,
    QStyledItemDelegate,
)

BG_CANVAS = "#0B0E14"
BG_SIDEBAR = "#0E131D"
BG_SURFACE = "#121721"
BG_ELEVATED = "#18202C"
ROW_HOVER = "#171E2B"
BORDER_HAIRLINE = "rgba(255, 255, 255, 0.08)"
BORDER_DIVIDER = "rgba(255, 255, 255, 0.06)"
BORDER_TOP_GLOW = "rgba(255, 255, 255, 0.14)"
TEXT_PRIMARY = "#F8FAFC"
TEXT_SECONDARY = "#94A3B8"
TEXT_MUTED = "#64748B"
ACCENT_BLUE = "#0EA5E9"
ACCENT_CYAN = "#38BDF8"
ACCENT_GOLD = "#FBBF24"
ACCENT_EMERALD = "#10B981"
ACCENT_CRIMSON = "#EF4444"
ACCENT_VIOLET = "#8B5CF6"
MONO_FONT = "'JetBrains Mono', 'Consolas', 'Segoe UI Semibold', monospace"
SANS_FONT = "'Segoe UI Variable Display', 'Segoe UI', 'Inter', sans-serif"

TICKER_COLORS = [
    "#38BDF8", "#A78BFA", "#FBBF24", "#10B981", "#EF4444",
    "#06B6D4", "#EC4899", "#F97316", "#84CC16", "#14B8A6",
]

FX_ICONS = {
    "Dolar": "🇺🇸",
    "Euro": "🇪🇺",
    "Sterlin": "🇬🇧",
    "İsviçre Frangı": "🇨🇭",
    "Isvicre Frangi": "🇨🇭",
}

MTL_ICONS = {
    "Gram Altın": "🟡",
    "Gram Gümüş": "⚪",
    "Çeyrek Altın": "🟡",
    "Yarım Altın": "💛",
    "Tam Altın": "🏅",
    "Cumhuriyet Altını": "👑",
    "Ata Altın": "👑",
    "Reşat Altın": "🏅",
    "Gremse Altın": "🌟",
    "22 Ayar Bilezik (Gr)": "✨",
    "Ons Gümüş (TL)": "⚪",
}

SCROLLBAR_QSS = """
    QScrollBar:vertical {
        background: #0B0E14; width: 6px; border-radius: 3px; margin: 0px;
    }
    QScrollBar::handle:vertical {
        background: #334155; min-height: 24px; border-radius: 3px;
    }
    QScrollBar::handle:vertical:hover { background: #475569; }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; border: none; }
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }
    QScrollBar:horizontal {
        background: #0B0E14; height: 6px; border-radius: 3px; margin: 0px;
    }
    QScrollBar::handle:horizontal {
        background: #334155; min-width: 24px; border-radius: 3px;
    }
    QScrollBar::handle:horizontal:hover { background: #475569; }
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0px; border: none; }
    QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: none; }
"""

SCROLLAREA_QSS = f"QScrollArea {{ border: none; background: {BG_CANVAS}; }} {SCROLLBAR_QSS}"

MAIN_WINDOW_QSS = f"""
    QMainWindow, QWidget {{
        background-color: {BG_CANVAS};
        color: {TEXT_PRIMARY};
        font-family: {SANS_FONT};
    }}
    QTabWidget::pane {{
        border: 1px solid {BORDER_HAIRLINE};
        background: {BG_CANVAS};
        border-radius: 10px;
        margin-top: -1px;
    }}
    QTabBar::tab {{
        background: {BG_SURFACE};
        color: {TEXT_SECONDARY};
        padding: 11px 18px;
        border-top-left-radius: 8px;
        border-top-right-radius: 8px;
        border: 1px solid rgba(255, 255, 255, 0.05);
        border-bottom: none;
        margin-right: 4px;
        font-weight: 700;
        font-size: 11px;
        letter-spacing: 0.5px;
    }}
    QTabBar::tab:hover {{
        background: {BG_ELEVATED};
        color: {TEXT_PRIMARY};
    }}
    QTabBar::tab:selected {{
        background: {ACCENT_BLUE};
        color: #FFFFFF;
        border-color: {ACCENT_CYAN};
    }}
    QFrame#Card {{
        background-color: {BG_SURFACE};
        border-radius: 12px;
        border: 1px solid {BORDER_HAIRLINE};
        border-top: 1px solid {BORDER_TOP_GLOW};
    }}
    QPushButton#ActionBtn {{
        background-color: {ACCENT_BLUE};
        color: #FFFFFF;
        border: 1px solid rgba(255, 255, 255, 0.12);
        border-radius: 7px;
        padding: 8px 14px;
        font-weight: 700;
        font-size: 12px;
    }}
    QPushButton#ActionBtn:hover {{
        background-color: #0284C7;
        border-color: {ACCENT_CYAN};
    }}
    QPushButton#DangerBtn {{
        background-color: {ACCENT_CRIMSON};
        color: #FFFFFF;
        border-radius: 7px;
        padding: 8px 14px;
        font-weight: 700;
    }}
    QComboBox {{
        background-color: {BG_SURFACE};
        color: {TEXT_PRIMARY};
        border: 1px solid rgba(255, 255, 255, 0.09);
        border-radius: 8px;
        padding: 6px 14px;
        min-width: 120px;
        font-size: 12px;
        font-weight: 600;
    }}
    QComboBox:hover {{
        border-color: {ACCENT_CYAN};
        background-color: {BG_ELEVATED};
    }}
    QComboBox::drop-down {{ border: none; width: 28px; background: transparent; }}
    QComboBox::down-arrow {{
        image: none;
        border-left: 5px solid transparent;
        border-right: 5px solid transparent;
        border-top: 5px solid {TEXT_SECONDARY};
        margin-right: 8px;
    }}
    QComboBox QAbstractItemView {{
        background-color: {BG_SURFACE};
        color: {TEXT_PRIMARY};
        border: 1px solid rgba(255, 255, 255, 0.14);
        outline: none;
    }}
    {SCROLLBAR_QSS}
"""

DIALOG_FRAME_QSS = f"""
    QFrame#DialogShell {{
        background-color: {BG_SURFACE};
        border: 1px solid rgba(255, 255, 255, 0.12);
        border-top: 1px solid rgba(255, 255, 255, 0.20);
        border-radius: 14px;
    }}
"""

INPUT_QSS = f"""
    QLineEdit, QSpinBox, QDoubleSpinBox {{
        background-color: {BG_CANVAS};
        color: {TEXT_PRIMARY};
        border: 1px solid rgba(255, 255, 255, 0.10);
        border-radius: 8px;
        padding: 9px 12px;
        font-size: 13px;
        font-weight: 600;
    }}
    QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
        border: 1px solid {ACCENT_CYAN};
    }}
    QSpinBox::up-button, QSpinBox::down-button,
    QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{
        width: 0px;
    }}
"""

PRIMARY_BTN_QSS = """
    QPushButton {
        background-color: #0EA5E9;
        color: #FFFFFF;
        border: 1px solid rgba(56, 189, 248, 0.55);
        border-radius: 8px;
        padding: 9px 16px;
        font-size: 13px;
        font-weight: 800;
    }
    QPushButton:hover { background-color: #0284C7; }
    QPushButton:pressed { background-color: #0369A1; }
    QPushButton:disabled { background-color: #18202C; color: #64748B; border-color: rgba(255,255,255,0.06); }
"""

EMERALD_BTN_QSS = """
    QPushButton {
        background-color: #10B981;
        color: #0B0E14;
        border: none;
        border-radius: 8px;
        padding: 9px 18px;
        font-size: 12px;
        font-weight: 800;
    }
    QPushButton:hover { background-color: #34D399; }
    QPushButton:disabled { background-color: #18202C; color: #64748B; }
"""

GHOST_BTN_QSS = """
    QPushButton {
        background: transparent;
        color: #94A3B8;
        border: 1px solid rgba(255, 255, 255, 0.12);
        border-radius: 8px;
        padding: 8px 16px;
        font-size: 12px;
        font-weight: 700;
    }
    QPushButton:hover { color: #F8FAFC; border-color: #94A3B8; background: #18202C; }
"""

DANGER_BTN_QSS = """
    QPushButton {
        background-color: #EF4444;
        color: #FFFFFF;
        border: 1px solid #DC2626;
        border-radius: 8px;
        padding: 9px 16px;
        font-size: 12px;
        font-weight: 800;
    }
    QPushButton:hover { background-color: #DC2626; }
"""

MENU_QSS = f"""
    QMenu {{
        background-color: {BG_SURFACE};
        color: {TEXT_PRIMARY};
        border: 1px solid rgba(255, 255, 255, 0.14);
        border-radius: 8px;
        padding: 5px;
        font-size: 12px;
        font-weight: 600;
    }}
    QMenu::item {{
        padding: 7px 16px;
        border-radius: 6px;
        background: transparent;
    }}
    QMenu::item:selected {{
        background-color: rgba(14, 165, 233, 0.22);
        color: {ACCENT_CYAN};
    }}
    QMenu::separator {{
        height: 1px;
        background: rgba(255, 255, 255, 0.08);
        margin: 4px 8px;
    }}
"""


class _ComboItemDelegate(QStyledItemDelegate):
    """
    Fixed-height QPainter item delegate for QComboBox dropdowns.
    Prevents Qt5 QStyleSheetStyle row-stride (17px) vs painted-height (42px) overlap corruption
    when a QComboBox inherits font rules from MAIN_WINDOW_QSS.
    """

    def __init__(self, row_height: int = 34, parent=None):
        super().__init__(parent)
        self._row_height = int(row_height)

    def sizeHint(self, option, index) -> QSize:
        base = super().sizeHint(option, index)
        return QSize(max(120, base.width() + 24), self._row_height)

    def paint(self, painter: QPainter, option, index):
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)

        rect = option.rect
        # Always paint opaque obsidian base to eliminate Windows scroll/hover ghosting
        painter.fillRect(rect, QColor(BG_SURFACE))

        is_selected = bool(option.state & QStyle.State_Selected)
        is_hovered = bool(option.state & QStyle.State_MouseOver)

        pill = QRectF(rect.adjusted(5, 2, -5, -2))
        if is_selected:
            painter.setBrush(QColor(14, 165, 233, 48))
            painter.setPen(QPen(QColor(56, 189, 248, 128), 1.0))
            painter.drawRoundedRect(pill, 6.0, 6.0)
        elif is_hovered:
            painter.setBrush(QColor(BG_ELEVATED))
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(pill, 6.0, 6.0)

        text = str(index.data(Qt.DisplayRole) or "")
        font = QFont("Segoe UI")
        font.setPointSizeF(9.5)
        font.setWeight(68 if is_selected else 55)
        painter.setFont(font)
        painter.setPen(QColor(ACCENT_CYAN if is_selected else TEXT_PRIMARY))

        text_rect = rect.adjusted(14, 0, -12, 0)
        elided = painter.fontMetrics().elidedText(text, Qt.ElideRight, max(20, text_rect.width()))
        painter.drawText(text_rect, Qt.AlignVCenter | Qt.AlignLeft, elided)
        painter.restore()


class _ObsidianComboView(QListView):
    """
    Smooth pixel-scrolling QListView that forces full clean viewport repaints on scroll/hover
    to prevent Windows QAbstractScrollArea bitblt tearing or erased rows.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setUniformItemSizes(True)
        self.setSpacing(0)
        self.setFrameShape(QFrame.NoFrame)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setMouseTracking(True)

        vp = self.viewport()
        vp.setAutoFillBackground(True)
        pal = vp.palette()
        pal.setColor(QPalette.Base, QColor(BG_SURFACE))
        pal.setColor(QPalette.Window, QColor(BG_SURFACE))
        vp.setPalette(pal)

    def scrollContentsBy(self, dx: int, dy: int):
        super().scrollContentsBy(dx, dy)
        self.viewport().update()

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        self.viewport().update()


def apply_combo_view(combo):
    """Applies obsidian plutus-ui-craft styling with guaranteed uniform row geometry & clean scrolling."""
    view = _ObsidianComboView()
    view.setItemDelegate(_ComboItemDelegate(row_height=34, parent=view))
    view.setStyleSheet(
        f"""
        QListView {{
            background-color: {BG_SURFACE};
            color: {TEXT_PRIMARY};
            border: 1px solid rgba(255, 255, 255, 0.14);
            outline: none;
            padding: 4px 0px;
        }}
        {SCROLLBAR_QSS}
        """
    )
    combo.setView(view)
    combo.setMaxVisibleItems(10)
    container = combo.view().parentWidget()
    if container:
        container.setWindowFlags(Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        container.setAttribute(Qt.WA_TranslucentBackground, False)
        container.setStyleSheet(f"background-color: {BG_SURFACE}; border: none;")


