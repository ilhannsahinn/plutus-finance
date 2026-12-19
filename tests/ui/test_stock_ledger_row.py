# -*- coding: utf-8 -*-
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import QEvent, Qt
from PyQt5.QtGui import QKeyEvent
from PyQt5.QtWidgets import QApplication, QGraphicsDropShadowEffect, QGraphicsOpacityEffect

from ui import theme
from ui.portfolio_widgets import SidebarNavButton, StockLedgerRow, VectorIconButton


def _ensure_app():
    return QApplication.instance() or QApplication([])


class TestStockLedgerRowAndNav(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _ensure_app()

    def tearDown(self):
        theme.set_active_theme("dark")

    def _make_row(self, daily_positive=True, pl_positive=True, compact=False):
        return StockLedgerRow(
            ticker="THYAO.IS",
            clean_ticker="THYAO",
            subtitle_text="100 lot • Ort: 280,00 TL",
            daily_text="+%2,10",
            daily_positive=daily_positive,
            value_text="30.000,00 TL",
            pl_text="+2.000,00 TL (+%7,14)",
            pl_positive=pl_positive,
            weight_pct=35.0,
            weight_color="#38BDF8",
            tooltip_text="THYAO.IS test",
            show_divider=True,
            flash_direction=0,
            compact=compact,
        )

    def test_stock_ledger_row_dynamic_theme_and_apply_theme(self):
        theme.set_active_theme("light")
        row = self._make_row(daily_positive=True, pl_positive=False)
        self.assertIn("#059669", row.lbl_daily.styleSheet())
        self.assertIn("border-radius: 6px", row.lbl_daily.styleSheet())
        self.assertIn("#DC2626", row.lbl_pl.styleSheet())

        row.set_analyzing(True)
        theme.set_active_theme("dark")
        row.apply_theme()
        self.assertIn("#10B981", row.lbl_daily.styleSheet())
        self.assertIn("#EF4444", row.lbl_pl.styleSheet())
        self.assertTrue(row._analyzing)
        self.assertEqual(row.ticker, "THYAO.IS")
        self.assertIn("rgba(139, 92, 246", row.styleSheet())
        row.deleteLater()

    def test_live_quote_updates_in_place_preserving_state(self):
        row = self._make_row(daily_positive=True, pl_positive=True)
        row._hovered = True
        row.set_analyzing(True)
        row.update_live_quote(
            subtitle_text="100 lot • Ort: 280,00 TL • Güncel: 270,00 TL",
            daily_text="-%1,50",
            daily_positive=False,
            value_text="27.000,00 TL",
            pl_text="-1.000,00 TL (-%3,57)",
            pl_positive=False,
            weight_pct=28.0,
            tooltip_text="Updated tooltip",
            flash_direction=0,
        )
        self.assertEqual(row.lbl_val.text(), "27.000,00 TL")
        self.assertEqual(row.lbl_daily.text(), "-%1,50")
        self.assertIn("#F87171", row.lbl_daily.styleSheet())
        self.assertIn("#EF4444", row.lbl_pl.styleSheet())
        self.assertTrue(row._hovered)
        self.assertTrue(row._analyzing)
        row.deleteLater()

    def test_keyboard_focus_and_enter_signal(self):
        nav = SidebarNavButton("portfolio", "Portföyüm")
        self.assertNotEqual(nav.focusPolicy(), Qt.NoFocus)

        icon_btn = VectorIconButton("settings", "Ayarlar")
        self.assertNotEqual(icon_btn.focusPolicy(), Qt.NoFocus)

        row = self._make_row()
        self.assertNotEqual(row.focusPolicy(), Qt.NoFocus)

        emitted = []
        row.chart_requested.connect(emitted.append)
        row.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Return, Qt.NoModifier))
        self.assertEqual(emitted, ["THYAO.IS"])

        # Confirm zero heavy graphics effects on row or children
        self.assertIsNone(row.graphicsEffect())
        for child in row.findChildren(object):
            if hasattr(child, "graphicsEffect"):
                eff = child.graphicsEffect()
                self.assertFalse(isinstance(eff, (QGraphicsDropShadowEffect, QGraphicsOpacityEffect)))

        nav.deleteLater()
        icon_btn.deleteLater()
        row.deleteLater()


if __name__ == "__main__":
    unittest.main()
