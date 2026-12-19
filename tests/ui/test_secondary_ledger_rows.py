# -*- coding: utf-8 -*-
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import QEvent, Qt
from PyQt5.QtGui import QKeyEvent
from PyQt5.QtWidgets import QApplication

from ui import theme
from ui.portfolio_widgets import (
    AssetLedgerRow,
    FavoriteLedgerRow,
    ObsidianToggleSwitch,
)


def _ensure_app():
    return QApplication.instance() or QApplication([])


class TestSecondaryLedgerRowsAndToggle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _ensure_app()

    def tearDown(self):
        theme.set_active_theme("dark")

    def test_favorite_ledger_row_theme_density_and_keyboard(self):
        theme.set_active_theme("light")
        row = FavoriteLedgerRow(
            ticker="ASELS.IS",
            clean_ticker="ASELS",
            price_text="72,50 TL",
            change_text="+%1,20",
            change_positive=True,
            in_portfolio=True,
            yield_pct=2.15,
            show_divider=True,
            compact=False,
        )
        self.assertEqual(row.height(), 64)
        self.assertIn("#059669", row._lbl_badge.styleSheet())
        self.assertIn("border-radius: 6px", row._lbl_badge.styleSheet())
        self.assertIn("#059669", row.lbl_change.styleSheet())
        self.assertNotEqual(row.focusPolicy(), Qt.NoFocus)

        row.update_live_quote("70,00 TL", "-%2,10", False, flash_direction=0)
        self.assertIn("#DC2626", row.lbl_change.styleSheet())

        theme.set_active_theme("dark")
        row.apply_theme()
        self.assertIn("#10B981", row._lbl_badge.styleSheet())
        self.assertIn("#EF4444", row.lbl_change.styleSheet())

        emitted = []
        row.chart_requested.connect(emitted.append)
        row.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Return, Qt.NoModifier))
        self.assertEqual(emitted, ["ASELS.IS"])

        compact_row = FavoriteLedgerRow(
            ticker="ASELS.IS",
            clean_ticker="ASELS",
            price_text="72,50 TL",
            change_text="+%1,20",
            change_positive=True,
            in_portfolio=False,
            yield_pct=2.15,
            compact=True,
        )
        self.assertEqual(compact_row.height(), 52)
        row.deleteLater()
        compact_row.deleteLater()

    def test_asset_ledger_row_theme_density_and_keyboard(self):
        theme.set_active_theme("light")
        row = AssetLedgerRow(
            name="Gram Altın",
            subtitle_text="10 Adet • 3.000,00 TL",
            total_text="30.000,00 TL",
            mapped_symbol="GC=F",
            compact=False,
        )
        self.assertEqual(row.height(), 64)
        self.assertIn("#0F172A", row._lbl_name.styleSheet())
        self.assertNotEqual(row.focusPolicy(), Qt.NoFocus)

        theme.set_active_theme("dark")
        row.apply_theme()
        self.assertIn("#F8FAFC", row._lbl_name.styleSheet())

        emitted = []
        row.chart_requested.connect(emitted.append)
        row.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Enter, Qt.NoModifier))
        self.assertEqual(emitted, ["GC=F"])

        compact_row = AssetLedgerRow(
            name="Dolar",
            subtitle_text="100 USD • 35,00 TL",
            total_text="3.500,00 TL",
            mapped_symbol="USDTRY=X",
            compact=True,
        )
        self.assertEqual(compact_row.height(), 52)
        row.deleteLater()
        compact_row.deleteLater()

    def test_toggle_switch_keyboard_focus_and_space_toggle(self):
        sw = ObsidianToggleSwitch(checked=False)
        self.assertNotEqual(sw.focusPolicy(), Qt.NoFocus)
        toggled = []
        sw.toggled.connect(toggled.append)
        sw.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Space, Qt.NoModifier))
        self.assertTrue(sw.isChecked())
        self.assertEqual(toggled, [True])
        self.assertFalse(sw.grab().isNull())
        sw.deleteLater()


if __name__ == "__main__":
    unittest.main()
