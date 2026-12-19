# -*- coding: utf-8 -*-
import os
import unittest
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication, QWidget

from ui import theme
from ui.chart_dialog import ChartDialog


def _ensure_app():
    return QApplication.instance() or QApplication([])


class _StubWebPage:
    def __init__(self):
        self.bg_color = None

    def setBackgroundColor(self, color):
        self.bg_color = color


class _StubWebEngineView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._page = _StubWebPage()
        self.last_html = ""
        self.last_url = None

    def page(self):
        return self._page

    def setHtml(self, html):
        self.last_html = html

    def load(self, url):
        self.last_url = url

    def setUrl(self, url):
        self.last_url = url


def _sample_chart_data():
    return {
        "status": "success",
        "dates": ["2026-11-01", "2026-11-02", "2026-11-03", "2026-11-04"],
        "open": [290.0, 294.0, 298.0, 296.0],
        "high": [296.0, 300.0, 302.0, 305.0],
        "low": [288.0, 292.0, 295.0, 294.0],
        "close": [295.0, 299.0, 297.0, 304.0],
        "ma20": [290.0, 291.0, 292.5, 294.0],
        "ma50": [282.0, 283.0, 284.0, 285.0],
        "rsi": [52.0, 58.0, 55.0, 62.0],
        "summary": {
            "last_price": 304.0,
            "period_change_pct": 3.05,
            "period_high": 305.0,
            "period_low": 288.0,
            "last_rsi": 62.0,
        },
    }


class TestChartDialog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _ensure_app()

    def tearDown(self):
        theme.set_active_theme("dark")

    def _create_dialog(self, ticker="THYAO.IS"):
        cfg = {"default_chart_period": "1y", "default_chart_mode": "candlestick"}
        port_doc = {"portfolio": {"THYAO.IS": {"avg_cost": 280.0, "lot": 100}}}
        with (
            patch("ui.chart_dialog.QWebEngineView", _StubWebEngineView),
            patch("ui.chart_dialog.get_user_settings", return_value=cfg),
            patch("ui.chart_dialog.load_app_data", return_value=port_doc),
            patch.object(ChartDialog, "_load_period", lambda self, p: None),
        ):
            return ChartDialog(MagicMock(), ticker)

    def test_bist_rendering_theme_switch_focus_and_cleanup(self):
        dlg = self._create_dialog("THYAO.IS")
        temp_path = dlg._chart_html_path
        web = dlg.web
        try:
            self.assertEqual(dlg.unit_label, "TL")
            self.assertTrue(dlg.testAttribute(Qt.WA_DeleteOnClose))
            self.assertFalse(dlg.testAttribute(Qt.WA_TranslucentBackground))
            self.assertEqual(web.page().bg_color.name().upper(), "#0B0E14")

            for ctrl in (
                dlg.btn_mode_candle,
                dlg.btn_mode_area,
                *dlg.period_buttons.values(),
                dlg._btn_ext,
                dlg._btn_close,
            ):
                self.assertNotEqual(ctrl.focusPolicy(), Qt.NoFocus)
                self.assertIn(":focus", ctrl.styleSheet())
            self.assertIn("border: 1px solid transparent;", dlg._btn_close.styleSheet())

            # Stale response ignored
            dlg._request_seq = 5
            dlg._on_chart_data_ready(4, _sample_chart_data())
            self.assertIsNone(dlg.last_chart_data)

            # Current response renders Dark offline Plotly HTML
            data = _sample_chart_data()
            dlg._on_chart_data_ready(5, data)
            self.assertIsNotNone(dlg.last_chart_data)
            self.assertFalse(dlg.lbl_cost_badge.isHidden())
            self.assertTrue(os.path.exists(temp_path))
            with open(temp_path, "r", encoding="utf-8") as fh:
                html_dark = fh.read()
            self.assertIn("#10B981", html_dark)
            self.assertIn("#EF4444", html_dark)
            self.assertIn("insertRule", html_dark)

            # Switch to Light mode via apply_theme()
            theme.set_active_theme("light")
            dlg.apply_theme()
            self.assertEqual(web.page().bg_color.name().upper(), "#F1F5F9")
            self.assertIn("#FFFFFF", dlg._header.styleSheet())
            self.assertIn("#059669", dlg.lbl_price_summary.text())
            self.assertIn("#D97706", dlg.lbl_cost_badge.styleSheet())
            with open(temp_path, "r", encoding="utf-8") as fh:
                html_light = fh.read()
            self.assertIn("#059669", html_light)
            self.assertIn("#DC2626", html_light)
            self.assertIn("#F1F5F9", html_light)
        finally:
            dlg.close()

        self.assertFalse(os.path.exists(temp_path))
        self.assertEqual(web.last_url.toString(), "about:blank")

    def test_usd_commodity_hides_cost_badge(self):
        dlg = self._create_dialog("GC=F")
        temp_path = dlg._chart_html_path
        try:
            self.assertEqual(dlg.unit_label, "USD/ons")
            dlg._request_seq = 1
            dlg._on_chart_data_ready(1, _sample_chart_data())
            self.assertIn("USD/ons", dlg.lbl_price_summary.text())
            self.assertTrue(dlg.lbl_cost_badge.isHidden())
        finally:
            dlg.close()
        self.assertFalse(os.path.exists(temp_path))


if __name__ == "__main__":
    unittest.main()
