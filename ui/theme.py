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

DARK_THEME = {
    "mode": "dark",
    "bg_canvas": "#0B0E14",
    "bg_sidebar": "#0E131D",
    "bg_surface": "#121721",
    "bg_card_top": "#141A27",
    "bg_card_bot": "#101520",
    "bg_elevated": "#18202C",
    "bg_input": "#0B0E14",
    "bg_footer": "#0D1119",
    "row_hover": "#171E2B",
    "border_hairline": "rgba(255, 255, 255, 0.08)",
    "border_strong": "rgba(255, 255, 255, 0.12)",
    "border_divider": "rgba(255, 255, 255, 0.06)",
    "border_top_glow": "rgba(255, 255, 255, 0.14)",
    "text_primary": "#F8FAFC",
    "text_secondary": "#94A3B8",
    "text_muted": "#64748B",
    "accent_blue": "#0EA5E9",
    "accent_cyan": "#38BDF8",
    "accent_gold": "#FBBF24",
    "accent_emerald": "#10B981",
    "accent_crimson": "#EF4444",
    "accent_violet": "#8B5CF6",
    "scroll_track": "#0B0E14",
    "scroll_handle": "#334155",
    "scroll_hover": "#475569",
    "ghost_bg": "#161C28",
    "ghost_hover": "#1C2434",
    "ghost_fg": "#E2E8F0",
    "chart_bg": "#111622",
    "chart_grid": "#1E2634",
    "plotly_template": "plotly_dark",
}

LIGHT_THEME = {
    "mode": "light",
    "bg_canvas": "#F1F5F9",
    "bg_sidebar": "#FFFFFF",
    "bg_surface": "#FFFFFF",
    "bg_card_top": "#FFFFFF",
    "bg_card_bot": "#F8FAFC",
    "bg_elevated": "#E2E8F0",
    "bg_input": "#F8FAFC",
    "bg_footer": "#F8FAFC",
    "row_hover": "#F1F5F9",
    "border_hairline": "#E2E8F0",
    "border_strong": "#CBD5E1",
    "border_divider": "#EDF2F7",
    "border_top_glow": "#E2E8F0",
    "text_primary": "#0F172A",
    "text_secondary": "#475569",
    "text_muted": "#64748B",
    "accent_blue": "#0284C7",
    "accent_cyan": "#0284C7",
    "accent_gold": "#D97706",
    "accent_emerald": "#059669",
    "accent_crimson": "#DC2626",
    "accent_violet": "#7C3AED",
    "scroll_track": "#F1F5F9",
    "scroll_handle": "#CBD5E1",
    "scroll_hover": "#94A3B8",
    "ghost_bg": "#F8FAFC",
    "ghost_hover": "#E2E8F0",
    "ghost_fg": "#1E293B",
    "chart_bg": "#FFFFFF",
    "chart_grid": "#E2E8F0",
    "plotly_template": "plotly_white",
}

_ACTIVE_THEME_MODE = "dark"


def set_active_theme(mode: str) -> dict:
    """Sets process-wide active UI theme ('dark' or 'light') and returns its token palette."""
    global _ACTIVE_THEME_MODE
    _ACTIVE_THEME_MODE = "light" if str(mode or "").lower() == "light" else "dark"
    return get_theme()


def get_theme(mode: str = None) -> dict:
    """Returns the token dictionary for `mode` (defaults to current active theme)."""
    m = str(mode or _ACTIVE_THEME_MODE).lower()
    return LIGHT_THEME if m == "light" else DARK_THEME


def is_light_mode() -> bool:
    return _ACTIVE_THEME_MODE == "light"


def build_scrollbar_qss(mode: str = None) -> str:
    t = get_theme(mode)
    return f"""
    QScrollBar:vertical {{
        background: {t['scroll_track']}; width: 6px; border-radius: 3px; margin: 0px;
    }}
    QScrollBar::handle:vertical {{
        background: {t['scroll_handle']}; min-height: 24px; border-radius: 3px;
    }}
    QScrollBar::handle:vertical:hover {{ background: {t['scroll_hover']}; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; border: none; }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: none; }}
    QScrollBar:horizontal {{
        background: {t['scroll_track']}; height: 6px; border-radius: 3px; margin: 0px;
    }}
    QScrollBar::handle:horizontal {{
        background: {t['scroll_handle']}; min-width: 24px; border-radius: 3px;
    }}
    QScrollBar::handle:horizontal:hover {{ background: {t['scroll_hover']}; }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0px; border: none; }}
    QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{ background: none; }}
    """


def build_scrollarea_qss(mode: str = None) -> str:
    t = get_theme(mode)
    return f"QScrollArea {{ border: none; background: {t['bg_canvas']}; }} {build_scrollbar_qss(mode)}"


def build_main_window_qss(mode: str = None) -> str:
    t = get_theme(mode)
    return f"""
    QMainWindow {{
        background-color: {t['bg_canvas']};
        color: {t['text_primary']};
        font-family: {SANS_FONT};
    }}
    QFrame#Card {{
        background-color: {t['bg_surface']};
        border-radius: 12px;
        border: 1px solid {t['border_hairline']};
        border-top: 1px solid {t['border_top_glow']};
    }}
    QComboBox {{
        background-color: {t['bg_surface']};
        color: {t['text_primary']};
        border: 1px solid {t['border_strong']};
        border-radius: 8px;
        padding: 6px 14px;
        min-width: 120px;
        font-size: 12px;
        font-weight: 600;
    }}
    QComboBox:hover {{
        border-color: {t['accent_cyan']};
        background-color: {t['bg_elevated']};
    }}
    QComboBox::drop-down {{ border: none; width: 24px; background: transparent; }}
    QComboBox QAbstractItemView {{
        background-color: {t['bg_surface']};
        color: {t['text_primary']};
        border: 1px solid {t['border_strong']};
        outline: none;
    }}
    {build_scrollbar_qss(mode)}
    """


def build_dialog_frame_qss(mode: str = None) -> str:
    t = get_theme(mode)
    return f"""
    QFrame#DialogShell {{
        background-color: {t['bg_surface']};
        border: 1px solid {t['border_strong']};
        border-top: 1px solid {t['border_top_glow']};
        border-radius: 14px;
    }}
    """


def build_input_qss(mode: str = None) -> str:
    t = get_theme(mode)
    return f"""
    QLineEdit, QSpinBox, QDoubleSpinBox {{
        background-color: {t['bg_input']};
        color: {t['text_primary']};
        border: 1px solid {t['border_strong']};
        border-radius: 8px;
        padding: 9px 12px;
        font-size: 13px;
        font-weight: 600;
    }}
    QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
        border: 1px solid {t['accent_cyan']};
    }}
    QSpinBox::up-button, QSpinBox::down-button,
    QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{
        width: 0px;
    }}
    """


def build_focus_ring_rule(mode: str = None, selector: str = "") -> str:
    t = get_theme(mode)
    prefix = selector if selector else ""
    return f"{prefix}:focus {{ border: 1.5px solid {t['accent_cyan']}; outline: none; }}"


def build_hero_card_qss(mode: str = None, object_name: str = "HeroCard") -> str:
    t = get_theme(mode)
    return f"""
    QFrame#{object_name} {{
        background-color: {t['bg_surface']};
        border: 1px solid {t['border_hairline']};
        border-top: 1px solid {t['border_top_glow']};
        border-radius: 14px;
    }}
    """


def build_ledger_card_qss(mode: str = None, object_name: str = "LedgerCard") -> str:
    t = get_theme(mode)
    return f"""
    QFrame#{object_name} {{
        background-color: {t['bg_surface']};
        border: 1px solid {t['border_hairline']};
        border-radius: 14px;
    }}
    """


def build_primary_btn_qss(mode: str = None) -> str:
    t = get_theme(mode)
    light = str(t.get("mode", "dark")) == "light"
    hover_bg = "#0369A1" if light else "#0284C7"
    pressed_bg = "#075985" if light else "#0369A1"
    return f"""
    QPushButton {{
        background-color: {t['accent_blue']};
        color: #FFFFFF;
        border: 1px solid rgba(56, 189, 248, 0.55);
        border-radius: 8px;
        padding: 0 18px;
        font-size: 12px;
        font-weight: 800;
        font-family: {SANS_FONT};
    }}
    QPushButton:hover {{
        background-color: {hover_bg};
        border-color: {t['accent_cyan']};
    }}
    QPushButton:pressed {{
        background-color: {pressed_bg};
    }}
    QPushButton:focus {{
        border: 1.5px solid {t['accent_cyan']};
        outline: none;
    }}
    QPushButton:disabled {{
        background-color: {t['bg_elevated']};
        color: {t['text_muted']};
        border-color: {t['border_hairline']};
    }}
    """


def build_search_trigger_qss(mode: str = None) -> str:
    t = get_theme(mode)
    return f"""
    QPushButton {{
        background-color: {t['bg_input']};
        border: 1px solid {t['border_strong']};
        border-radius: 8px;
    }}
    QPushButton:hover {{
        background-color: {t['bg_elevated']};
        border-color: {t['accent_cyan']};
    }}
    QPushButton:focus {{
        border: 1.5px solid {t['accent_cyan']};
        outline: none;
    }}
    """


def build_pill_qss(semantic: str = "neutral", mode: str = None, rounded: bool = False) -> str:
    t = get_theme(mode)
    light = str(t.get("mode", "dark")) == "light"
    radius = "999px" if rounded else "6px"
    sem = str(semantic or "neutral").lower()
    if sem == "positive":
        fg = t["accent_emerald"]
        bg = "rgba(5, 150, 105, 0.12)" if light else "rgba(16, 185, 129, 0.12)"
        bd = "none"
    elif sem == "negative":
        fg = t["accent_crimson"] if light else "#F87171"
        bg = "rgba(220, 38, 38, 0.12)" if light else "rgba(239, 68, 68, 0.12)"
        bd = "none"
    elif sem == "violet":
        fg = t["accent_violet"]
        bg = "rgba(124, 58, 237, 0.12)" if light else "rgba(139, 92, 246, 0.16)"
        bd = "1px solid rgba(124, 58, 237, 0.35)" if light else "1px solid rgba(139, 92, 246, 0.45)"
    elif sem == "cyan":
        fg = t["accent_cyan"]
        bg = "rgba(2, 132, 199, 0.12)" if light else "rgba(56, 189, 248, 0.14)"
        bd = "1px solid rgba(2, 132, 199, 0.30)" if light else "1px solid rgba(56, 189, 248, 0.30)"
    elif sem == "gold":
        fg = t["accent_gold"]
        bg = "rgba(217, 119, 6, 0.12)" if light else "rgba(251, 191, 36, 0.12)"
        bd = "1px solid rgba(217, 119, 6, 0.30)" if light else "1px solid rgba(251, 191, 36, 0.30)"
    else:
        fg = t["text_secondary"]
        bg = t["ghost_bg"]
        bd = f"1px solid {t['border_strong']}"
    return (
        f"color: {fg}; background: {bg}; border: {bd}; border-radius: {radius}; "
        f"padding: 1px 8px; font-size: 10px; font-weight: 700; font-family: {MONO_FONT};"
    )


def build_ghost_btn_qss(mode: str = None) -> str:
    t = get_theme(mode)
    return f"""
    QPushButton {{
        background: {t['ghost_bg']};
        color: {t['ghost_fg']};
        border: 1px solid {t['border_strong']};
        border-radius: 8px;
        padding: 0 14px;
        font-size: 12px;
        font-weight: 600;
        font-family: {SANS_FONT};
    }}
    QPushButton:hover {{
        color: {t['text_primary']};
        border-color: {t['accent_cyan']};
        background: {t['ghost_hover']};
    }}
    QPushButton:focus {{
        border: 1.5px solid {t['accent_cyan']};
        outline: none;
    }}
    QPushButton:disabled {{
        color: {t['text_muted']};
        background: {t['bg_elevated']};
        border-color: {t['border_hairline']};
    }}
    """


def build_danger_btn_qss(mode: str = None) -> str:
    t = get_theme(mode)
    light = str(t.get("mode", "dark")) == "light"
    hover_bg = "#B91C1C" if light else "#DC2626"
    return f"""
    QPushButton {{
        background-color: {t['accent_crimson']};
        color: #FFFFFF;
        border: 1px solid {hover_bg};
        border-radius: 8px;
        padding: 0 16px;
        font-size: 12px;
        font-weight: 800;
        font-family: {SANS_FONT};
    }}
    QPushButton:hover {{ background-color: {hover_bg}; }}
    QPushButton:focus {{ border: 1.5px solid {t['accent_cyan']}; outline: none; }}
    QPushButton:disabled {{
        background-color: {t['bg_elevated']};
        color: {t['text_muted']};
        border-color: {t['border_hairline']};
    }}
    """


def build_emerald_btn_qss(mode: str = None) -> str:
    t = get_theme(mode)
    light = str(t.get("mode", "dark")) == "light"
    hover_bg = "#047857" if light else "#34D399"
    fg_clr = "#FFFFFF" if light else "#0B0E14"
    return f"""
    QPushButton {{
        background-color: {t['accent_emerald']};
        color: {fg_clr};
        border: none;
        border-radius: 8px;
        padding: 0 18px;
        font-size: 12px;
        font-weight: 800;
        font-family: {SANS_FONT};
    }}
    QPushButton:hover {{ background-color: {hover_bg}; }}
    QPushButton:focus {{ border: 1.5px solid {t['accent_cyan']}; outline: none; }}
    QPushButton:disabled {{
        background-color: {t['bg_elevated']};
        color: {t['text_muted']};
    }}
    """


def build_menu_qss(mode: str = None) -> str:
    t = get_theme(mode)
    return f"""
    QMenu {{
        background-color: {t['bg_surface']};
        color: {t['text_primary']};
        border: 1px solid {t['border_strong']};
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
        background-color: rgba(14, 165, 233, 0.18);
        color: {t['accent_cyan']};
    }}
    QMenu::separator {{
        height: 1px;
        background: {t['border_hairline']};
        margin: 4px 8px;
    }}
    """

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
        t = get_theme()

        rect = option.rect
        painter.fillRect(rect, QColor(t["bg_surface"]))

        is_selected = bool(option.state & QStyle.State_Selected)
        is_hovered = bool(option.state & QStyle.State_MouseOver)

        pill = QRectF(rect.adjusted(5, 2, -5, -2))
        if is_selected:
            painter.setBrush(QColor(14, 165, 233, 38 if is_light_mode() else 48))
            painter.setPen(QPen(QColor(56, 189, 248, 138), 1.0))
            painter.drawRoundedRect(pill, 6.0, 6.0)
        elif is_hovered:
            painter.setBrush(QColor(t["bg_elevated"]))
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(pill, 6.0, 6.0)

        text = str(index.data(Qt.DisplayRole) or "")
        font = QFont("Segoe UI")
        font.setPointSizeF(9.5)
        font.setWeight(68 if is_selected else 55)
        painter.setFont(font)
        painter.setPen(QColor(t["accent_cyan"] if is_selected else t["text_primary"]))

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
        self.sync_theme_palette()

    def sync_theme_palette(self):
        t = get_theme()
        vp = self.viewport()
        vp.setAutoFillBackground(True)
        pal = vp.palette()
        pal.setColor(QPalette.Base, QColor(t["bg_surface"]))
        pal.setColor(QPalette.Window, QColor(t["bg_surface"]))
        vp.setPalette(pal)

    def showEvent(self, event):
        self.sync_theme_palette()
        super().showEvent(event)

    def scrollContentsBy(self, dx: int, dy: int):
        super().scrollContentsBy(dx, dy)
        self.viewport().update()

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        self.viewport().update()


def apply_combo_view(combo):
    """Applies theme-aware plutus-ui-craft styling with guaranteed uniform row geometry & clean scrolling."""
    t = get_theme()
    view = combo.view()
    if not isinstance(view, _ObsidianComboView):
        view = _ObsidianComboView()
        view.setItemDelegate(_ComboItemDelegate(row_height=34, parent=view))
        combo.setView(view)
    else:
        view.sync_theme_palette()
    view.setStyleSheet(
        f"""
        QListView {{
            background-color: {t['bg_surface']};
            color: {t['text_primary']};
            border: 1px solid {t['border_strong']};
            outline: none;
            padding: 4px 0px;
        }}
        {build_scrollbar_qss()}
        """
    )
    combo.setMaxVisibleItems(10)
    container = combo.view().parentWidget()
    if container:
        container.setWindowFlags(Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        container.setAttribute(Qt.WA_TranslucentBackground, False)
        container.setStyleSheet(f"background-color: {t['bg_surface']}; border: none;")


