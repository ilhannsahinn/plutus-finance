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
            ai_service._MODEL_COOLDOWN.clear()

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

    def test_generate_content_falls_back_past_404_and_429_and_caches_cooldown(self):
        client = ai_service.GeminiClient()
        discovered = [
            "models/gemini-4-argon",
            "models/gemini-4-carbon",
            "models/gemini-4-helium",
        ]
        r404 = MagicMock(status_code=404, text="not found")
        r429 = MagicMock(status_code=429, text="quota exceeded")
        r200_1 = MagicMock(status_code=200)
        r200_1.json.return_value = {"candidates": [{"content": {"parts": [{"text": "Analiz hazır"}]}}]}
        r200_2 = MagicMock(status_code=200)
        r200_2.json.return_value = {"candidates": [{"content": {"parts": [{"text": "İkinci yanıt"}]}}]}

        with (
            patch.object(client, "_discover_models", return_value=(discovered, None)),
            patch("core.ai_service.requests.post", side_effect=[r404, r429, r200_1]) as mock_post,
        ):
            ok, text = client.generate_content("fake-key-cooldown", {"contents": []}, model_tier="auto")

        self.assertTrue(ok)
        self.assertEqual(text, "Analiz hazır")
        self.assertEqual(mock_post.call_count, 3)

        with (
            patch.object(client, "_discover_models", return_value=(discovered, None)),
            patch("core.ai_service.requests.post", return_value=r200_2) as mock_post2,
        ):
            ok2, text2 = client.generate_content("fake-key-cooldown", {"contents": []}, model_tier="auto")

        self.assertTrue(ok2)
        self.assertEqual(text2, "İkinci yanıt")
        self.assertEqual(mock_post2.call_count, 1)
        called_url = mock_post2.call_args.args[0]
        self.assertIn("/models/gemini-4-helium:generateContent", called_url)

    def test_generate_content_returns_turkish_429_when_all_models_rate_limited(self):
        client = ai_service.GeminiClient()
        discovered = [
            "models/gemini-4-carbon",
            "models/gemini-4-neon",
        ]
        r429 = MagicMock(status_code=429, text="quota exceeded")
        with (
            patch.object(client, "_discover_models", return_value=(discovered, None)),
            patch("core.ai_service.requests.post", return_value=r429) as mock_post,
        ):
            ok, msg = client.generate_content("fake-key-all-429", {"contents": []}, model_tier="auto")

        self.assertFalse(ok)
        self.assertIn("HTTP 429", msg)
        self.assertEqual(mock_post.call_count, 2)

    def test_generate_content_short_circuits_on_401_and_403(self):
        client = ai_service.GeminiClient()
        discovered = [
            "models/gemini-4-argon",
            "models/gemini-2.5-flash",
        ]
        for code in (401, 403):
            resp = MagicMock(status_code=code, text="denied")
            with (
                patch.object(client, "_discover_models", return_value=(discovered, None)),
                patch("core.ai_service.requests.post", return_value=resp) as mock_post,
            ):
                ok, _ = client.generate_content(f"fake-key-{code}", {"contents": []}, model_tier="auto")
            self.assertFalse(ok)
            self.assertEqual(mock_post.call_count, 1)

    def test_diverse_fallback_chain_includes_flash_lite_and_stable_flash(self):
        models = [
            "models/gemini-4-argon",
            "models/gemini-4-carbon",
            "models/gemini-4-helium",
            "models/gemini-4-hydrogen",
            "models/gemini-4-neon",
            "models/gemini-4-oxygen",
            "models/gemini-3.8-flash",
            "models/gemini-3.5-flash-lite",
            "models/gemini-3-flash-preview",
            "models/gemini-2.5-flash",
        ]
        chain = ai_service.GeminiClient._order_models_for_tier(models, "auto")
        self.assertLessEqual(len(chain), 8)
        self.assertEqual(chain[0], "models/gemini-4-argon")
        self.assertIn("models/gemini-3.5-flash-lite", chain)
        self.assertIn("models/gemini-2.5-flash", chain)


if __name__ == "__main__":
    unittest.main()
