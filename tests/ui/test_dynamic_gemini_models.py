# -*- coding: utf-8 -*-
import os
import unittest
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtWidgets import QApplication

from core import ai_service
from ui import config as ui_config
from ui.settings_page import SettingsPage
from ui.theme import _ObsidianComboView
from ui.workers import WorkerManager


def _ensure_app():
    return QApplication.instance() or QApplication([])


class TestDynamicGeminiModels(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _ensure_app()

    def setUp(self):
        with ai_service._MODEL_CACHE_LOCK:
            ai_service._MODEL_CACHE.clear()

    def test_discovery_keeps_all_models_ranked_newest_first(self):
        sample_resp = MagicMock()
        sample_resp.status_code = 200
        sample_resp.json.return_value = {
            "models": [
                {"name": "models/gemini-2.0-flash", "supportedGenerationMethods": ["generateContent"]},
                {"name": "models/gemini-2.5-flash", "supportedGenerationMethods": ["generateContent"]},
                {"name": "models/gemini-2.5-pro", "supportedGenerationMethods": ["generateContent"]},
                {"name": "models/gemini-3-pro-preview", "supportedGenerationMethods": ["generateContent"]},
                {"name": "models/gemini-3-flash-preview", "supportedGenerationMethods": ["generateContent"]},
                {"name": "models/gemini-3.0-flash", "supportedGenerationMethods": ["generateContent"]},
                {"name": "models/gemini-2.5-flash-lite", "supportedGenerationMethods": ["generateContent"]},
                {"name": "models/text-embedding-004", "supportedGenerationMethods": ["embedContent"]},
                {"name": "models/gemini-2.5-flash-tts", "supportedGenerationMethods": ["generateContent"]},
                {"name": "models/gemini-3.5-transcribe", "supportedGenerationMethods": ["generateContent"]},
                {"name": "models/gemini-3.1-flash-image", "supportedGenerationMethods": ["generateContent"]},
                {"name": "models/gemini-nano-banana-3", "supportedGenerationMethods": ["generateContent"]},
                {"name": "models/imagen-3.0-generate-002", "supportedGenerationMethods": ["predict"]},
            ]
        }
        client = ai_service.GeminiClient()
        with patch("core.ai_service.requests.get", return_value=sample_resp):
            models, err = client.list_available_models("fake-test-key-1234", force_refresh=True)

        self.assertIsNone(err)
        self.assertGreater(len(models), 4)
        self.assertEqual(models[0], "gemini-3.0-flash")
        self.assertIn("gemini-3-pro-preview", models)
        self.assertIn("gemini-3-flash-preview", models)
        self.assertNotIn("text-embedding-004", models)
        self.assertNotIn("gemini-2.5-flash-tts", models)
        self.assertNotIn("gemini-3.5-transcribe", models)
        self.assertNotIn("gemini-3.1-flash-image", models)
        self.assertNotIn("gemini-nano-banana-3", models)
        self.assertNotIn("imagen-3.0-generate-002", models)

    def test_order_models_for_auto_explicit_legacy_and_invalid(self):
        live = [
            "models/gemini-3.0-flash",
            "models/gemini-3.0-pro",
            "models/gemini-2.5-flash",
            "models/gemini-2.5-pro",
            "models/gemini-2.0-flash",
        ]
        # Auto chooses newest first
        auto_chain = ai_service.GeminiClient._order_models_for_tier(live, "auto")
        self.assertEqual(auto_chain[0], "models/gemini-3.0-flash")

        # Explicit model ID goes first with live fallback behind it
        exp_chain = ai_service.GeminiClient._order_models_for_tier(live, "gemini-3.0-pro")
        self.assertEqual(exp_chain[0], "models/gemini-3.0-pro")
        self.assertIn("models/gemini-3.0-flash", exp_chain)

        # Legacy pro still works if passed directly
        pro_chain = ai_service.GeminiClient._order_models_for_tier(live, "pro")
        self.assertEqual(pro_chain[0], "models/gemini-3.0-pro")

        # Invalid path injection falls back safely to auto
        bad_chain = ai_service.GeminiClient._order_models_for_tier(live, "../evil/path")
        self.assertEqual(bad_chain[0], "models/gemini-3.0-flash")

    def test_config_sanitizes_and_migrates_ai_model_tier(self):
        self.assertEqual(ui_config._sanitize_settings({"ai_model_tier": "flash"})["ai_model_tier"], "auto")
        self.assertEqual(ui_config._sanitize_settings({"ai_model_tier": "pro"})["ai_model_tier"], "auto")
        self.assertEqual(ui_config._sanitize_settings({})["ai_model_tier"], "auto")
        self.assertEqual(
            ui_config._sanitize_settings({"ai_model_tier": "models/gemini-3.0-pro"})["ai_model_tier"],
            "gemini-3.0-pro",
        )
        self.assertEqual(
            ui_config._sanitize_settings({"ai_model_tier": "gemini-3-flash-preview"})["ai_model_tier"],
            "gemini-3-flash-preview",
        )
        self.assertEqual(
            ui_config._sanitize_settings({"ai_model_tier": "../hack"})["ai_model_tier"],
            "auto",
        )

    def test_settings_page_dynamic_combo_populates_and_saves(self):
        cfg = dict(ui_config.DEFAULT_USER_SETTINGS)
        cfg["ai_model_tier"] = "gemini-3.0-pro"
        eng = MagicMock()
        wm = WorkerManager()
        with (
            patch("ui.settings_page.get_user_settings", return_value=cfg),
            patch("ui.settings_page.load_app_data", return_value={"portfolio": {}, "assets": {}, "favorites": [], "alerts": [], "settings": cfg}),
            patch("ui.settings_page.get_gemini_api_key", return_value=""),
            patch("ui.settings_page.CacheMaintenanceWorker", MagicMock()),
            patch("ui.settings_page.GeminiModelsWorker", MagicMock()),
            patch("ui.settings_page.update_user_settings") as mock_save,
        ):
            page = SettingsPage(eng, wm)
            try:
                self.assertIsInstance(page.combo_ai_model.view(), _ObsidianComboView)
                page._on_ai_models_loaded(
                    True,
                    ["gemini-3.0-flash", "gemini-3.0-pro", "gemini-2.5-flash"],
                    "",
                    "hash123",
                )
                self.assertEqual(page.combo_ai_model.count(), 4)  # auto + 3 live models
                self.assertEqual(page.combo_ai_model.itemData(0), "auto")
                self.assertEqual(page.combo_ai_model.currentData(), "gemini-3.0-pro")

                idx = page.combo_ai_model.findData("gemini-3.0-flash")
                self.assertGreater(idx, 0)
                page.combo_ai_model.setCurrentIndex(idx)
                mock_save.assert_called_with({"ai_model_tier": "gemini-3.0-flash"})
            finally:
                page.deleteLater()


if __name__ == "__main__":
    unittest.main()
