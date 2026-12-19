# -*- coding: utf-8 -*-
import ast
import os
from pathlib import Path
import re
import unittest
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import QPoint
from PyQt5.QtWidgets import QApplication, QWidget

from ui import theme
from ui.auth_dialogs import LoginDialog, _SlideIndicatorPill
from ui.dialogs import AIReportDialog
from ui.performance_tab import PerformanceTab
from ui.portfolio_widgets import (
    AIStatusToast,
    AssetLedgerRow,
    FavoriteLedgerRow,
    StockLedgerRow,
)


def _ensure_app():
    return QApplication.instance() or QApplication([])


class TestMotionAndLayoutClarity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _ensure_app()

    def tearDown(self):
        theme.set_active_theme("dark")

    def test_zero_layout_reflow_size_property_animations(self):
        ui_dir = Path(__file__).resolve().parents[2] / "ui"
        forbidden = re.compile(
            r'QPropertyAnimation\s*\([^)]*b["\'](minimumWidth|maximumWidth|minimumHeight|maximumHeight)["\']'
        )
        offenders = []
        for py_file in sorted(ui_dir.glob("*.py")):
            text = py_file.read_text(encoding="utf-8")
            ast.parse(text, filename=str(py_file))
            for m in forbidden.finditer(text):
                line_no = text.count("\n", 0, m.start()) + 1
                offenders.append(f"{py_file.name}:{line_no} -> {m.group(1)}")
        self.assertEqual(offenders, [], f"Layout-reflow animations found: {offenders}")

    def test_slide_indicator_pill_fixed_footprint(self):
        pill = _SlideIndicatorPill(active=False)
        try:
            self.assertEqual(pill.width(), 40)
            pill.set_active(True, animate=True)
            self.assertEqual(pill.width(), 40)
            self.assertEqual(pill.minimumWidth(), 40)
            self.assertEqual(pill.maximumWidth(), 40)
            pill.set_active(False, animate=True)
            self.assertEqual(pill.width(), 40)
            pill.stop_animation()
        finally:
            pill.deleteLater()

    def test_login_dialog_shake_preserves_origin_when_interrupted(self):
        eng = MagicMock()
        eng.has_any_users.return_value = True
        eng.list_usernames.return_value = ["ilhan"]
        with (
            patch("ui.auth_dialogs.UserProfilesWorker", MagicMock()),
            patch("ui.widgets.WorkerManager.start", lambda self, w: w),
            patch("ui.widgets.WorkerManager.shutdown_all", lambda self, wait_ms=3500: None),
            patch(
                "ui.auth_dialogs.load_login_prefs",
                return_value={"remember_me": True, "last_username": "ilhan", "hidden_profiles": [], "theme_mode": "dark"},
            ),
        ):
            dlg = LoginDialog(eng)
        try:
            origin = QPoint(120, 90)
            dlg.move(origin)
            dlg._shake()
            self.assertEqual(dlg._shake_origin, origin)
            # Simulate mid-flight shifted position and re-trigger shake
            dlg.move(origin + QPoint(-6, 0))
            first_anim = dlg._shake_anim
            dlg._shake()
            self.assertIsNot(dlg._shake_anim, first_anim)
            self.assertEqual(dlg._shake_origin, origin)
            self.assertEqual(dlg._shake_anim.keyValueAt(1.0), origin)
        finally:
            dlg.close()
            dlg.deleteLater()

    def test_ai_status_toast_cancels_auto_hide_on_restart(self):
        parent = QWidget()
        parent.resize(1024, 720)
        toast = AIStatusToast(parent)
        try:
            toast.start_analysis("THYAO.IS")
            toast.finish_success("THYAO.IS")
            self.assertTrue(toast._auto_hide_timer.isActive())
            toast.start_analysis("ASELS.IS")
            self.assertFalse(toast._auto_hide_timer.isActive())
            self.assertEqual(toast._state, "running")
        finally:
            toast.shutdown()
            parent.close()
            parent.deleteLater()

    def test_ledger_rows_reserve_2px_transparent_left_border(self):
        stock = StockLedgerRow(
            ticker="THYAO.IS",
            clean_ticker="THYAO",
            subtitle_text="10 Lot • Ort: 280,00 TL",
            daily_text="+%1,50",
            daily_positive=True,
            value_text="3.000,00 TL",
            pl_text="+200,00 TL (+%7,14)",
            pl_positive=True,
            weight_pct=25.0,
            weight_color="#38BDF8",
            tooltip_text="THYAO.IS",
            show_divider=True,
        )
        fav = FavoriteLedgerRow(
            ticker="ASELS.IS",
            clean_ticker="ASELS",
            price_text="75,00 TL",
            change_text="+%1,20",
            change_positive=True,
            in_portfolio=False,
            yield_pct=1.5,
            show_divider=True,
        )
        asset = AssetLedgerRow(
            name="Gram Altın",
            subtitle_text="10 Adet • 3.000,00 TL",
            total_text="30.000,00 TL",
            mapped_symbol="GC=F",
            show_divider=True,
        )
        try:
            for row in (stock, fav, asset):
                self.assertIn("border-left: 2px solid transparent;", row._idle_qss)
                self.assertIn("border-left: 2px solid transparent;", row._hover_qss)
            self.assertIn("border-left: 2px solid ", stock._analyzing_qss)
            self.assertNotIn("border-left: 3px", stock._analyzing_qss)

            # Live quote flash must also preserve 2px transparent left border (0px jitter)
            stock.trigger_flash(1)
            self.assertIn("border-left: 2px solid transparent;", stock.styleSheet())
            fav.update_live_quote("76,00 TL", "+%2,00", True, flash_direction=1)
            self.assertIn("border-left: 2px solid transparent;", fav.styleSheet())
            asset.update_live_quote("10 Adet • 3.100,00 TL", "31.000,00 TL", flash_direction=-1)
            self.assertIn("border-left: 2px solid transparent;", asset.styleSheet())
        finally:
            for row in (stock, fav, asset):
                row.deleteLater()

    def test_portfolio_header_alignment_and_dialog_copy_width(self):
        from ui.main_window import FinanceApp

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
            ch_lay = win._col_hdr.layout()
            self.assertIs(ch_lay.itemAt(0).widget(), win._hdr_avatar_pad)
            self.assertEqual(win._hdr_avatar_pad.width(), 38)
            win._on_row_density_changed("compact")
            self.assertEqual(win._hdr_avatar_pad.width(), 32)
            self.assertIn(theme.get_theme()["text_secondary"], win._col_hdr_labels[0].styleSheet())
        finally:
            win.close()
            win.deleteLater()

        rep = AIReportDialog("THYAO.IS", "TEKNİK: Test\nKARAR: AL — Güçlü", metrics={"status": "success", "price": 300.0})
        try:
            self.assertGreaterEqual(rep.btn_copy.minimumWidth(), 108)
        finally:
            rep.close()
            rep.deleteLater()

    def test_performance_tab_win_ratio_mono_and_min_width(self):
        tab = PerformanceTab()
        try:
            self.assertGreaterEqual(tab.lbl_win_ratio.minimumWidth(), 80)
            self.assertIn(theme.MONO_FONT, tab.lbl_win_ratio.styleSheet())
            theme.set_active_theme("light")
            tab.apply_theme()
            self.assertIn(theme.MONO_FONT, tab.lbl_win_ratio.styleSheet())
        finally:
            tab.deleteLater()


if __name__ == "__main__":
    unittest.main()
