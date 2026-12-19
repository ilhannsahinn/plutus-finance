# -*- coding: utf-8 -*-
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtWidgets import QApplication

from ui import theme
from ui.portfolio_widgets import (
    AllocationBar,
    PortfolioDonutWidget,
    PortfolioSummaryPanel,
)


def _ensure_app():
    return QApplication.instance() or QApplication([])


class TestPortfolioWidgetsThemeParity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _ensure_app()

    def tearDown(self):
        theme.set_active_theme("dark")

    def test_summary_panel_uses_dynamic_light_and_dark_tokens(self):
        theme.set_active_theme("light")
        panel = PortfolioSummaryPanel()
        self.assertIn("#FFFFFF", panel.styleSheet())
        self.assertNotIn("#121721", panel.styleSheet())

        slices = [("THYAO", 60.0, "#38BDF8"), ("ASELS", 40.0, "#A78BFA")]
        panel.update_summary(
            slices=slices,
            stock_count=2,
            cost_text="100.000,00 TL",
            pl_text="+12.500,00 TL",
            pl_positive=True,
            div_text="4.200,00 TL",
            assets_text="25.000,00 TL",
        )
        self.assertIn("#059669", panel.lbl_pl.styleSheet())
        self.assertIn("#D97706", panel.lbl_div.styleSheet())

        panel.update_summary(
            slices=slices,
            stock_count=2,
            cost_text="100.000,00 TL",
            pl_text="-5.000,00 TL",
            pl_positive=False,
            div_text="4.200,00 TL",
            assets_text="25.000,00 TL",
        )
        self.assertIn("#DC2626", panel.lbl_pl.styleSheet())

        theme.set_active_theme("dark")
        panel.apply_theme()
        self.assertIn("#121721", panel.styleSheet())
        self.assertIn("#EF4444", panel.lbl_pl.styleSheet())
        self.assertIn("#FBBF24", panel.lbl_div.styleSheet())
        panel.deleteLater()

    def test_donut_and_allocation_bar_render_in_both_themes(self):
        donut = PortfolioDonutWidget()
        alloc = AllocationBar(145.0)
        self.assertEqual(alloc._pct, 100.0)
        alloc.set_weight(-10.0)
        self.assertEqual(alloc._pct, 0.0)
        alloc.set_weight(42.5)

        for mode in ("dark", "light"):
            theme.set_active_theme(mode)
            donut.set_data([], "0", "Hisse")
            self.assertFalse(donut.grab().isNull())
            donut.set_data([("THYAO", 55.0, "#38BDF8"), ("SISE", 45.0, "#10B981")], "2", "Hisse")
            self.assertFalse(donut.grab().isNull())
            alloc.apply_theme()
            self.assertFalse(alloc.grab().isNull())

        donut.deleteLater()
        alloc.deleteLater()


if __name__ == "__main__":
    unittest.main()
