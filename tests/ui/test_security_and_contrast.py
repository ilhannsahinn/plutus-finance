# -*- coding: utf-8 -*-
import os
import unittest
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication, QLabel, QWidget

from ui import theme
from ui.chart_dialog import ChartDialog
from ui.dialogs import AIReportDialog
from ui.main_window import FinanceApp


def _ensure_app():
    return QApplication.instance() or QApplication([])


def _srgb_to_lin(c: int) -> float:
    x = c / 255.0
    return x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4


def _hex_to_rgb(h: str) -> tuple:
    h = h.lstrip("#")
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))


def _blend(fg: tuple, alpha: float, bg: tuple) -> tuple:
    return tuple(round(fg[i] * alpha + bg[i] * (1.0 - alpha)) for i in range(3))


def _contrast(rgb1: tuple, rgb2: tuple) -> float:
    def lum(rgb):
        r, g, b = (_srgb_to_lin(v) for v in rgb)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    l1, l2 = sorted((lum(rgb1), lum(rgb2)), reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)


class _StubPage:
    def setBackgroundColor(self, _color):
        pass


class _StubWeb(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._page = _StubPage()
        self.last_html = ""

    def page(self):
        return self._page

    def setHtml(self, html_doc, *_args):
        self.last_html = html_doc

    def setUrl(self, _url):
        pass


class TestSecurityAndContrast(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _ensure_app()

    def tearDown(self):
        theme.set_active_theme("dark")

    def test_dark_pl_pill_and_text_meet_wcag_aa(self):
        d = theme.DARK_THEME
        neg_pill_qss = theme.build_pill_qss("negative", "dark")
        self.assertIn("#F87171", neg_pill_qss)
        neg_fg = _hex_to_rgb("#F87171")
        pos_fg = _hex_to_rgb(d["accent_emerald"])
        for surf in ("bg_surface", "bg_card_top", "row_hover"):
            bg = _hex_to_rgb(d[surf])
            self.assertGreaterEqual(_contrast(pos_fg, bg), 4.5, f"Low emerald contrast on {surf}")
            for alpha in (0.12, 0.16):
                neg_comp = _blend(_hex_to_rgb("#EF4444"), alpha, bg)
                self.assertGreaterEqual(
                    _contrast(neg_fg, neg_comp), 4.5, f"Low dark neg pill contrast on {surf} alpha={alpha}"
                )

    def test_chart_loading_html_escapes_ticker(self):
        eng = MagicMock()
        with (
            patch("ui.chart_dialog.QWebEngineView", _StubWeb),
            patch("ui.chart_dialog.get_user_settings", return_value={"default_chart_period": "1y", "default_chart_mode": "candlestick"}),
            patch("ui.chart_dialog.load_app_data", return_value={"portfolio": {}}),
            patch("ui.widgets.WorkerManager.start", lambda self, w: w),
            patch("ui.widgets.WorkerManager.shutdown_all", lambda self, wait_ms=3500: None),
        ):
            dlg = ChartDialog(eng, "<img src=x onerror=alert(1)>")
            try:
                self.assertNotIn("<img src=x", dlg.web.last_html)
                self.assertIn("&lt;img", dlg.web.last_html)
            finally:
                dlg.close()

    def test_open_news_url_validates_scheme_host_and_control_chars(self):
        with patch("ui.main_window.webbrowser.open") as mock_open:
            for bad in (
                "",
                "file:///etc/passwd",
                "javascript:alert(1)",
                "https:///nohost",
                "https://example.com/ok\r\nInjected",
                "http://example.com/\x00bad",
            ):
                FinanceApp._open_news_url(bad)
            mock_open.assert_not_called()

            FinanceApp._open_news_url("  https://example.com/news?id=1  ")
            mock_open.assert_called_once_with("https://example.com/news?id=1")

    def test_ai_report_and_news_labels_use_plain_text(self):
        xss = "<img src=x onerror=alert(1)> Test"
        rep_unstruct = AIReportDialog("THYAO.IS", xss)
        rep_struct = AIReportDialog("THYAO.IS", f"TEKNİK: {xss}\nKARAR: AL — {xss}")
        try:
            for rep in (rep_unstruct, rep_struct):
                body_labels = [lbl for lbl in rep.findChildren(QLabel) if xss in lbl.text()]
                self.assertTrue(body_labels)
                for lbl in body_labels:
                    self.assertEqual(lbl.textFormat(), Qt.PlainText)
        finally:
            rep_unstruct.close()
            rep_unstruct.deleteLater()
            rep_struct.close()
            rep_struct.deleteLater()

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
        eng = MagicMock()
        eng.get_storage_and_cache_stats.return_value = {
            "user_data_bytes": 0, "cache_bytes": 0, "log_bytes": 0, "log_path": "", "user_data_dir": "",
        }
        eng.load_bist_dividends.return_value = []
        eng.get_portfolio_history_data.return_value = []
        with (
            patch("ui.main_window.get_user_settings", return_value=cfg),
            patch("ui.main_window.load_app_data", return_value={"portfolio": {}, "assets": {}, "favorites": [], "alerts": [], "settings": cfg}),
            patch("ui.settings_page.get_user_settings", return_value=cfg),
            patch("ui.settings_page.load_app_data", return_value={"portfolio": {}, "assets": {}, "favorites": [], "alerts": [], "settings": cfg}),
            patch.object(FinanceApp, "start_update", lambda self: None),
            patch.object(FinanceApp, "_start_live_stream", lambda self: None),
        ):
            win = FinanceApp(engine=eng)
        try:
            win._all_news = [
                {"ticker": "THYAO.IS", "title": xss, "publisher": f"<b>Pub</b>", "link": "https://example.com"},
                {"ticker": "ASELS.IS", "title": xss + " 2", "publisher": f"<b>Pub2</b>", "link": "https://example.com"},
            ]
            win._render_filtered_news()
            news_labels = [
                lbl for lbl in win.news_inner.findChildren(QLabel)
                if (xss in lbl.text() or "<b>Pub" in lbl.text())
            ]
            self.assertGreaterEqual(len(news_labels), 4)
            for lbl in news_labels:
                self.assertEqual(lbl.textFormat(), Qt.PlainText)

            # Live-tick zero redundant lbl_hero_pl.setStyleSheet calls
            win._live_enabled = True
            win.last_portfolio_data = {
                "details": [{"ticker": "THYAO.IS", "lot": 10, "cost": 280.0, "price": 270.0, "previous_close": 275.0, "total_val": 2700.0, "profit_loss": -100.0, "profit_loss_pct": -3.57, "daily_change_pct": -1.8}],
                "favorites_details": [],
                "user_assets": {},
                "total_assets_tl": 0.0,
                "market": {"Döviz": {"Dolar": 35.0}, "Madenler": {"Gram Altın": 3000.0}},
                "summary": {"total_value": 2700.0, "total_pl": -100.0, "total_pl_pct": -3.57},
            }
            fake_updated = (dict(win.last_portfolio_data), {"THYAO.IS"})
            with (
                patch("ui.main_window.apply_live_quotes_to_snapshot", return_value=fake_updated),
                patch.object(win.lbl_hero_pl, "setStyleSheet", wraps=win.lbl_hero_pl.setStyleSheet) as spy_css,
            ):
                win._on_live_quotes_received({"THYAO.IS": {"price": 270.0}}, from_stream=False)
                self.assertEqual(spy_css.call_count, 1)
                self.assertIn("#F87171", win.lbl_hero_pl.styleSheet())
                win._on_live_quotes_received({"THYAO.IS": {"price": 269.0}}, from_stream=False)
                self.assertEqual(spy_css.call_count, 1)
                win.apply_theme("light")
                self.assertIn("#DC2626", win.lbl_hero_pl.styleSheet())
                win.apply_theme("dark")
                self.assertIn("#F87171", win.lbl_hero_pl.styleSheet())
        finally:
            win.close()
            win.deleteLater()


if __name__ == "__main__":
    unittest.main()
