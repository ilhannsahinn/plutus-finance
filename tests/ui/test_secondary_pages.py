# -*- coding: utf-8 -*-
import os
import unittest
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication

from ui import theme
from ui.main_window import FinanceApp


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


class TestSecondaryPages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _ensure_app()

    def tearDown(self):
        theme.set_active_theme("dark")

    def _create_window(self):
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
        eng = _make_stub_engine()
        with (
            patch("ui.main_window.get_user_settings", return_value=cfg),
            patch("ui.main_window.load_app_data", return_value={"portfolio": {"THYAO.IS": {"lot": 10}}, "assets": {"Dolar": 100}, "favorites": ["ASELS.IS"], "alerts": [], "settings": cfg}),
            patch("ui.settings_page.get_user_settings", return_value=cfg),
            patch("ui.settings_page.load_app_data", return_value={"portfolio": {}, "assets": {}, "favorites": [], "alerts": [], "settings": cfg}),
            patch.object(FinanceApp, "start_update", lambda self: None),
            patch.object(FinanceApp, "_start_live_stream", lambda self: None),
        ):
            return FinanceApp(engine=eng)

    def test_secondary_buttons_focus_and_theme_and_density(self):
        win = self._create_window()
        try:
            for btn in (win._btn_div_cal, win._btn_fav_add, win._btn_ocr_asset, win._btn_add_asset):
                self.assertNotEqual(btn.focusPolicy(), Qt.NoFocus)

            sample = {
                "details": [
                    {
                        "ticker": "THYAO.IS",
                        "lot": 10,
                        "cost": 280.0,
                        "price": 300.0,
                        "previous_close": 295.0,
                        "total_value": 3000.0,
                        "profit_loss": 200.0,
                        "annual_div": 120.0,
                        "daily_change_pct": 1.69,
                    }
                ],
                "favorites_details": [
                    {
                        "status": "success",
                        "ticker": "ASELS.IS",
                        "price": 72.0,
                        "previous_close": 70.0,
                        "yield": 2.1,
                    }
                ],
                "market": {"Döviz": {"Dolar": 35.0}, "Madenler": {"Gram Altın": 3000.0}},
                "summary": {"total_value": 3000.0, "total_cost": 2800.0, "total_pl": 200.0, "annual_dividend": 120.0},
                "user_assets": {"Dolar": 100.0},
                "total_assets_tl": 3500.0,
                "news": [{"ticker": "THYAO.IS", "title": "THYAO haber", "source": "Test", "link": "https://example.com"}],
                "history_rows": [],
                "dividend_calendar": [],
            }
            with patch("ui.main_window.load_app_data", return_value={"portfolio": {"THYAO.IS": {"lot": 10}}, "assets": {"Dolar": 100}, "favorites": ["ASELS.IS"], "alerts": [], "settings": {}}):
                win.last_portfolio_data = sample
                win._render_all_views(sample, is_live_refresh=False)
                win.populate_news(sample["news"])
                win.populate_market(sample["market"]["Döviz"], sample["market"]["Madenler"])

                self.assertEqual(len(win._fav_rows), 1)
                self.assertEqual(len(win._asset_rows), 1)
                self.assertEqual(next(iter(win._fav_rows.values())).height(), 64)
                self.assertEqual(next(iter(win._asset_rows.values())).height(), 64)

                # News filter chips are keyboard-focusable with :focus rule
                all_chip = win._news_filter_btns["ALL"]
                self.assertNotEqual(all_chip.focusPolicy(), Qt.NoFocus)
                self.assertIn(":focus", all_chip.styleSheet())

                # Live Light theme propagation across Fav & Asset rows + news count pill
                win.apply_theme("light")
                self.assertIn("#059669", next(iter(win._fav_rows.values())).lbl_change.styleSheet())
                self.assertIn("#0F172A", next(iter(win._asset_rows.values()))._lbl_name.styleSheet())
                self.assertIn("#0284C7", win.lbl_news_count.styleSheet())
                self.assertIn("border-radius: 999px", win.lbl_news_count.styleSheet())

                # Compact density applies across Favorites & Assets too
                win._on_row_density_changed("compact")
                self.assertEqual(next(iter(win._fav_rows.values())).height(), 52)
                self.assertEqual(next(iter(win._asset_rows.values())).height(), 52)

                # Empty states do not crash
                win.populate_favorites([])
                win.populate_assets({}, {}, {})
                win.populate_dividends([], 0.0, [])
                win.populate_news([])
                win.populate_market({}, {})
        finally:
            win.close()
            win.deleteLater()


if __name__ == "__main__":
    unittest.main()
