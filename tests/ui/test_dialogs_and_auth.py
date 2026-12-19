# -*- coding: utf-8 -*-
import os
import unittest
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication, QPushButton

from ui import theme
from ui.auth_dialogs import LoginDialog, LogoutDialog, _RemoveProfileDialog
from ui.dialogs import (
    AddAssetDialog,
    AddStockDialog,
    AIReportDialog,
    CommandPaletteDialog,
    DividendCalendarDialog,
    EditStockDialog,
)


def _ensure_app():
    return QApplication.instance() or QApplication([])


class TestDialogsAndAuth(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _ensure_app()

    def tearDown(self):
        theme.set_active_theme("dark")

    def test_dialogs_light_and_dark_and_focus(self):
        eng = MagicMock()
        eng.load_bist_dividends.return_value = []
        for mode, expected_surface in (("light", "#FFFFFF"), ("dark", "#121721")):
            theme.set_active_theme(mode)
            with (
                patch("ui.dialogs.DividendFetcherThread", MagicMock()),
                patch("ui.dialogs.QuickPriceWorker", MagicMock()),
                patch("ui.widgets.WorkerManager.start", lambda self, w: w),
                patch("ui.widgets.WorkerManager.shutdown_all", lambda self, wait_ms=3500: None),
            ):
                dialogs = [
                    AddStockDialog(eng),
                    EditStockDialog(eng, "THYAO.IS", 10, 280.0),
                    AddAssetDialog(),
                    AIReportDialog("THYAO.IS", "## Özet\nTest rapor.", metrics={"price": 300.0, "rsi": 55.0}),
                    DividendCalendarDialog(eng),
                    CommandPaletteDialog(portfolio_data={"details": [], "favorites_details": [], "market": {}}),
                ]
                for dlg in dialogs:
                    try:
                        if isinstance(dlg, DividendCalendarDialog):
                            self.assertGreaterEqual(dlg.btn_refresh.minimumWidth(), 134)
                        self.assertIn(expected_surface, dlg.shell.styleSheet())
                        for btn in dlg.findChildren(QPushButton):
                            self.assertNotEqual(btn.focusPolicy(), Qt.NoFocus, f"NoFocus on {dlg.__class__.__name__}: {btn.text()}")
                    finally:
                        dlg.close()
                        dlg.deleteLater()

    def test_auth_dialogs_light_and_dark_and_focus(self):
        eng = MagicMock()
        eng.has_any_users.return_value = True
        eng.list_usernames.return_value = ["ilhan"]
        for mode, expected_surface in (("light", "#FFFFFF"), ("dark", "#121721")):
            theme.set_active_theme(mode)
            with (
                patch("ui.auth_dialogs.UserProfilesWorker", MagicMock()),
                patch("ui.widgets.WorkerManager.start", lambda self, w: w),
                patch("ui.widgets.WorkerManager.shutdown_all", lambda self, wait_ms=3500: None),
                patch("ui.auth_dialogs.load_login_prefs", return_value={"remember_me": True, "last_username": "ilhan", "hidden_profiles": [], "theme_mode": mode}),
            ):
                auth_dlgs = [
                    LogoutDialog(username="ilhan"),
                    _RemoveProfileDialog("ilhan"),
                    LoginDialog(eng),
                ]
                for dlg in auth_dlgs:
                    try:
                        if isinstance(dlg, LoginDialog) and mode == "light":
                            from PyQt5.QtWidgets import QLabel
                            for lbl in dlg.findChildren(QLabel):
                                self.assertNotIn("#161C28", lbl.styleSheet())
                            from ui.auth_dialogs import _ProfilePillButton
                            pill = _ProfilePillButton("ilhan", "#0284C7")
                            pill.grab()
                            pill.deleteLater()
                        self.assertIn(expected_surface, dlg.shell.styleSheet())
                        for btn in dlg.findChildren(QPushButton):
                            self.assertNotEqual(btn.focusPolicy(), Qt.NoFocus, f"NoFocus on {dlg.__class__.__name__}: {btn.text()}")
                    finally:
                        dlg.close()
                        dlg.deleteLater()


if __name__ == "__main__":
    unittest.main()
