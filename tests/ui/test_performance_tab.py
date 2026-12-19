# -*- coding: utf-8 -*-
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication

from ui import theme
from ui.performance_tab import PerformanceTab


def _ensure_app():
    return QApplication.instance() or QApplication([])


def _fmt_curr(val, signed=False):
    sign = "+" if (signed and val >= 0) else ("-" if val < 0 else "")
    return f"{sign}{abs(val):,.2f} TL"


class TestPerformanceTab(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _ensure_app()

    def tearDown(self):
        theme.set_active_theme("dark")

    def test_light_and_dark_tokens_and_kpi_refresh(self):
        theme.set_active_theme("light")
        tab = PerformanceTab()
        try:
            self.assertIn("#FFFFFF", tab.card_daily.styleSheet())
            self.assertNotIn("#141A27", tab.card_daily.styleSheet())
            self.assertIn("border-radius: 12px", tab.card_daily.styleSheet())
            self.assertIn("border-radius: 8px", tab.mode_wrap.styleSheet())
            self.assertIn("border-radius: 8px", tab.period_wrap.styleSheet())
            self.assertIn("#D97706", tab.lbl_cost_pill.styleSheet())
            self.assertIn("border-radius: 6px", tab.lbl_cost_pill.styleSheet())

            for btn in (tab.btn_mode_val, tab.btn_mode_ret, *tab._period_btns.values()):
                self.assertNotEqual(btn.focusPolicy(), Qt.NoFocus)
                self.assertIn(":focus", btn.styleSheet())

            details = [
                {
                    "ticker": "THYAO.IS",
                    "profit_loss": 2500.0,
                    "cost": 280.0,
                    "price": 305.0,
                    "previous_close": 300.0,
                    "lot": 100,
                },
                {
                    "ticker": "ASELS.IS",
                    "profit_loss": -500.0,
                    "cost": 75.0,
                    "price": 70.0,
                    "previous_close": 72.0,
                    "lot": 100,
                },
            ]
            tab.update_kpis(details, _fmt_curr)
            self.assertIn("#059669", tab.lbl_total_pl.styleSheet())
            self.assertIn("#059669", tab.lbl_daily_pl.styleSheet())
            self.assertGreaterEqual(tab.btn_mode_val.minimumWidth(), 112)
            self.assertIn("border: 1px solid transparent;", tab.btn_mode_ret.styleSheet())

            history = [
                {"date": "2026-10-01", "total_value": 34000.0},
                {"date": "2026-11-01", "total_value": 36000.0},
                {"date": "2026-12-01", "total_value": 37500.0},
            ]
            tab.update_history_chart(history, 1.0, "TL", "TRY")
            self.assertFalse(tab.lbl_cost_pill.isHidden())
            self.assertEqual(tab.hist_fig.patch.get_facecolor()[:3], (1.0, 1.0, 1.0))

            # Switch to Dark mode and verify KPIs + Matplotlib figure update
            theme.set_active_theme("dark")
            tab.apply_theme()
            self.assertIn("#10B981", tab.lbl_total_pl.styleSheet())
            self.assertIn("#FBBF24", tab.lbl_cost_pill.styleSheet())
            r, g, b = tab.hist_fig.patch.get_facecolor()[:3]
            self.assertLess(r, 0.2)
            self.assertLess(g, 0.2)
            self.assertLess(b, 0.25)

            # Negative KPI check in light mode
            theme.set_active_theme("light")
            tab.update_kpis(
                [
                    {
                        "ticker": "ASELS.IS",
                        "profit_loss": -1200.0,
                        "cost": 75.0,
                        "price": 63.0,
                        "previous_close": 65.0,
                        "lot": 100,
                    }
                ],
                _fmt_curr,
            )
            self.assertIn("#DC2626", tab.lbl_total_pl.styleSheet())
            self.assertIn("#DC2626", tab.lbl_daily_pl.styleSheet())
        finally:
            tab.deleteLater()

    def test_empty_single_point_modes_and_periods(self):
        tab = PerformanceTab()
        try:
            tab.update_history_chart([], 1.0, "TL", "TRY")
            self.assertTrue(tab.lbl_cost_pill.isHidden())

            tab.update_history_chart([{"date": "2026-12-01", "total_value": 10000.0}], 1.0, "TL", "TRY")

            history = [
                {"date": "2025-11-01", "total_value": 20000.0},
                {"date": "2026-06-01", "total_value": 25000.0},
                {"date": "2026-11-01", "total_value": 27000.0},
                {"date": "2026-12-10", "total_value": 29000.0},
            ]
            tab.update_kpis(
                [{"ticker": "THYAO.IS", "profit_loss": 1000.0, "cost": 200.0, "price": 210.0, "previous_close": 205.0, "lot": 100}],
                _fmt_curr,
            )
            tab.update_history_chart(history, 1.0, "TL", "TRY")
            self.assertFalse(tab.lbl_cost_pill.isHidden())

            tab._set_chart_mode("return")
            self.assertTrue(tab.lbl_cost_pill.isHidden())

            for code in ("1M", "3M", "1Y", "ALL"):
                tab._set_period(code)

            tab._set_chart_mode("value")
            self.assertFalse(tab.lbl_cost_pill.isHidden())
        finally:
            tab.deleteLater()


if __name__ == "__main__":
    unittest.main()
