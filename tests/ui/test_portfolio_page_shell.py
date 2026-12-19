# -*- coding: utf-8 -*-
import os
import unittest
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication

from ui import theme
from ui.main_window import FinanceApp
from ui.theme import _ComboItemDelegate, _ObsidianComboView


def _ensure_app():
    return QApplication.instance() or QApplication([])


def _make_stub_engine():
    eng = MagicMock()
    eng.get_storage_and_cache_stats.return_value = {
        "user_data_bytes": 0,
        "cache_bytes": 0,
        "log_bytes": 0,
        "log_path": "",
        "user_data_dir": "",
    }
    eng.load_bist_dividends.return_value = []
    eng.get_portfolio_history_data.return_value = []
    return eng


class TestPortfolioPageShell(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _ensure_app()

    def tearDown(self):
        theme.set_active_theme("dark")

    def _create_window(self, settings=None):
        cfg = {
            "theme_mode": "dark",
            "default_currency": "TRY",
            "default_sort": "weight_desc",
            "row_density": "standard",
            "start_in_privacy_mode": False,
            "show_ai_bubble": True,
            "live_auto_start": False,
            "live_flash_enabled": True,
            "fallback_poll_sec": 30,
            "idle_lock_minutes": 0,
        }
        if settings:
            cfg.update(settings)
        eng = _make_stub_engine()
        with (
            patch("ui.main_window.get_user_settings", return_value=cfg),
            patch("ui.main_window.load_app_data", return_value={"portfolio": {}, "assets": {}, "favorites": [], "alerts": [], "settings": cfg}),
            patch("ui.settings_page.get_user_settings", return_value=cfg),
            patch("ui.settings_page.load_app_data", return_value={"portfolio": {}, "assets": {}, "favorites": [], "alerts": [], "settings": cfg}),
            patch.object(FinanceApp, "start_update", lambda self: None),
            patch.object(FinanceApp, "_start_live_stream", lambda self: None),
        ):
            win = FinanceApp(engine=eng)
            win._test_cfg = cfg
            return win

    def test_theme_switching_keyboard_focus_and_combo_view(self):
        win = self._create_window()
        try:
            self.assertIsInstance(win.combo_port_sort.view(), _ObsidianComboView)
            self.assertIsInstance(win.combo_port_sort.view().itemDelegate(), _ComboItemDelegate)
            self.assertEqual(win.combo_port_sort.view().itemDelegate()._row_height, 34)

            for ctrl in (
                win._btn_search,
                win.btn_live_toggle,
                win.btn_refresh,
                win.btn_settings,
                win.btn_logout,
                win._btn_ocr_port,
                win.btn_report_menu,
                win._btn_add_stock,
                win.btn_privacy,
                win.currency_buttons["TRY"],
                win.currency_buttons["USD"],
                win.currency_buttons["GOLD"],
            ):
                self.assertNotEqual(ctrl.focusPolicy(), Qt.NoFocus, f"Control lacks keyboard focus: {ctrl}")

            win.apply_theme("light")
            self.assertIn("#FFFFFF", win._hero_card.styleSheet())
            self.assertIn("#FFFFFF", win._ledger_card.styleSheet())
            self.assertIn("border-radius: 8px", win._btn_search.styleSheet())
            self.assertIn("border-radius: 8px", win._curr_pill.styleSheet())

            # Faz 1 hardening: live badge contrast, focus ring, min-width & currency pill border reservation
            self.assertGreaterEqual(win.btn_live_toggle.minimumWidth(), 98)
            win._apply_live_badge_style("live")
            self.assertIn("#059669", win.btn_live_toggle.styleSheet())
            self.assertIn(":focus", win.btn_live_toggle.styleSheet())
            win._apply_live_badge_style("fallback")
            self.assertIn("#D97706", win.btn_live_toggle.styleSheet())
            win._apply_live_badge_style("paused")
            self.assertIn("#475569", win.btn_live_toggle.styleSheet())
            win.set_base_currency("TRY")
            self.assertIn("border: 1px solid transparent;", win.currency_buttons["USD"].styleSheet())
            self.assertIn("border: 1px solid transparent;", win.currency_buttons["GOLD"].styleSheet())

            win.apply_theme("dark")
            self.assertIn("#121721", win._hero_card.styleSheet())
        finally:
            win.close()
            win.deleteLater()

    def test_privacy_mode_empty_filter_and_density(self):
        win = self._create_window()
        sample_data = {
            "details": [
                {
                    "ticker": "THYAO.IS",
                    "lot": 100,
                    "cost": 280.0,
                    "price": 300.0,
                    "previous_close": 295.0,
                    "total_value": 30000.0,
                    "profit_loss": 2000.0,
                    "annual_div": 500.0,
                    "daily_change_pct": 1.69,
                }
            ],
            "favorites": [],
            "market": {"Döviz": {"Dolar": 35.0}, "Madenler": {"Gram Altın": 3000.0}},
            "summary": {"total_value": 30000.0, "total_cost": 28000.0, "total_pl": 2000.0, "annual_dividend": 500.0},
            "user_assets": {},
            "total_assets_tl": 0.0,
            "news": [],
            "history_rows": [],
            "dividend_calendar": [],
        }
        try:
            win.last_portfolio_data = sample_data
            win._render_all_views(sample_data, is_live_refresh=False)
            self.assertEqual(len(win._stock_rows), 1)
            row = next(iter(win._stock_rows.values()))
            self.assertEqual(row.height(), 68)

            # Privacy mode persists across light/dark switch
            win.toggle_privacy_mode()
            self.assertTrue(win.privacy_mode)
            win.apply_theme("light")
            self.assertTrue(win.privacy_mode)
            self.assertIn("•••", win.lbl_info.text())

            # Live StockLedgerRow updated to light palette
            row = next(iter(win._stock_rows.values()))
            self.assertIn("#059669", row.lbl_daily.styleSheet())

            # Non-matching filter shows empty state without crash
            win.inp_port_filter.setText("ZZZZ_NONE")
            self.assertEqual(len(win._stock_rows), 0)
            win.inp_port_filter.setText("")

            # Compact density yields 52px rows
            win._on_row_density_changed("compact")
            row_compact = next(iter(win._stock_rows.values()))
            self.assertEqual(row_compact.height(), 52)
        finally:
            win.close()
            win.deleteLater()


if __name__ == "__main__":
    unittest.main()
