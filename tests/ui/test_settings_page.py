# -*- coding: utf-8 -*-
import os
import unittest
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication

from ui import theme
from ui.settings_page import SegmentedControl, SettingsPage
from ui.workers import WorkerManager


def _ensure_app():
    return QApplication.instance() or QApplication([])


class TestSettingsPageAndSegmented(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _ensure_app()

    def tearDown(self):
        theme.set_active_theme("dark")

    def test_segmented_control_keyboard_focus_and_signal(self):
        seg = SegmentedControl([("dark", "Koyu"), ("light", "Açık")], "dark")
        try:
            emitted = []
            seg.value_changed.connect(emitted.append)
            for btn in seg._buttons.values():
                self.assertNotEqual(btn.focusPolicy(), Qt.NoFocus)
                self.assertIn(":focus", btn.styleSheet())
            seg.set_value("light", emit_signal=True)
            self.assertEqual(seg.value(), "light")
            self.assertEqual(emitted, ["light"])
        finally:
            seg.deleteLater()

    def test_settings_page_theme_radii_link_tokens_and_focus(self):
        cfg = {
            "theme_mode": "light",
            "default_currency": "TRY",
            "default_sort": "weight_desc",
            "row_density": "standard",
            "start_in_privacy_mode": False,
            "ai_model_tier": "flash",
            "ai_perspective": "balanced",
            "show_ai_bubble": True,
            "live_auto_start": True,
            "live_flash_enabled": True,
            "fallback_poll_sec": 30,
            "default_chart_period": "1y",
            "default_chart_mode": "candlestick",
            "idle_lock_minutes": 0,
            "report_title": "",
            "export_dir": "",
            "auto_open_exports": True,
            "telegram_token": "",
        }
        eng = MagicMock()
        wm = WorkerManager()
        theme.set_active_theme("light")
        with (
            patch("ui.settings_page.get_user_settings", return_value=cfg),
            patch("ui.settings_page.load_app_data", return_value={"portfolio": {}, "assets": {}, "favorites": [], "alerts": [], "settings": cfg}),
            patch("ui.settings_page.get_gemini_api_key", return_value=""),
            patch("ui.settings_page.CacheMaintenanceWorker", MagicMock()),
            patch("ui.settings_page.GeminiModelsWorker", MagicMock()),
        ):
            page = SettingsPage(eng, wm)
            try:
                self.assertIn("border-radius: 12px", page.hero_strip.styleSheet())
                for card in page._bento_cards:
                    self.assertIn("border-radius: 12px", card.styleSheet())
                    self.assertNotIn("border-radius: 13px", card.styleSheet())

                for btn in (page.btn_hero_backup, page.btn_test_ai, *page._small_btns, *page._accent_btns, *page._link_buttons):
                    self.assertNotEqual(btn.focusPolicy(), Qt.NoFocus)
                    self.assertIn(":focus", btn.styleSheet())
                self.assertNotEqual(page.btn_refresh_models.focusPolicy(), Qt.NoFocus)
                self.assertNotEqual(page.combo_ai_model.focusPolicy(), Qt.NoFocus)
                self.assertIn(":focus", page.combo_ai_model.styleSheet())
                self.assertGreaterEqual(page.btn_test_ai.minimumWidth(), 108)
                self.assertIn("border: 1px solid transparent;", page.seg_currency._buttons["USD"].styleSheet())

                for lb in page._link_buttons:
                    self.assertIn("#0284C7", lb.styleSheet())
                    self.assertNotIn("#38BDF8", lb.styleSheet())

                theme.set_active_theme("dark")
                page.apply_theme()
                for lb in page._link_buttons:
                    self.assertIn("#38BDF8", lb.styleSheet())
            finally:
                page.deleteLater()


if __name__ == "__main__":
    unittest.main()
