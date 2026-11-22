# -*- coding: utf-8 -*-
"""
Plutus Desktop Finance Terminal — Thin Entrypoint (Layer 5).
Compatible with both `python main_gui.py` and single-file PyInstaller (`Plutus.spec`).
"""
import os
import shutil
import sys

from PyQt5 import sip
from PyQt5.QtCore import QEventLoop, Qt
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import QApplication

from finance_engine import FinanceEngine
from ui.auth_dialogs import LoginDialog, LogoutDialog, PremiumSplashScreen
from ui.chart_dialog import ChartDialog
from ui.config import (
    APP_DATA_DIR,
    APP_DIR,
    ASSET_TYPES,
    BIST100_TICKERS,
    USER_DATA_DIR,
    ensure_app_dirs,
    get_data_path,
    load_app_data,
    resource_path,
    save_app_data,
    set_current_session,
)
from ui.dialogs import (
    AIReportDialog,
    AddAssetDialog,
    AddStockDialog,
    CommandPaletteDialog,
    DividendCalendarDialog,
    EditStockDialog,
)
from ui.main_window import FinanceApp
from ui.ocr_dialog import ScreenshotDropZone, ScreenshotImportDialog
from ui.workers import (
    AIAnalysisWorker,
    AIChatWorker,
    AuthWorker,
    ChartDataWorker,
    DividendFetcherThread,
    ExportReportWorker,
    PortfolioOCRWorker,
    QuickPriceWorker,
    UpdateWorker,
)

__all__ = [
    "FinanceApp",
    "LoginDialog",
    "LogoutDialog",
    "PremiumSplashScreen",
    "ChartDialog",
    "ScreenshotDropZone",
    "ScreenshotImportDialog",
    "CommandPaletteDialog",
    "AddStockDialog",
    "EditStockDialog",
    "AddAssetDialog",
    "AIReportDialog",
    "DividendCalendarDialog",
    "UpdateWorker",
    "AIChatWorker",
    "AIAnalysisWorker",
    "ExportReportWorker",
    "QuickPriceWorker",
    "ChartDataWorker",
    "PortfolioOCRWorker",
    "DividendFetcherThread",
    "AuthWorker",
    "load_app_data",
    "save_app_data",
    "get_data_path",
    "APP_DIR",
    "APP_DATA_DIR",
    "USER_DATA_DIR",
    "ASSET_TYPES",
    "BIST100_TICKERS",
]


def main():
    QApplication.setAttribute(Qt.AA_ShareOpenGLContexts, True)
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

    app = QApplication(sys.argv)
    app.setApplicationName("Plutus Finance")

    icon_path = resource_path("app_icon.ico")
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))

    ensure_app_dirs()

    # Non-blocking skippable splash screen (WA_DeleteOnClose frees Chromium WebEngine)
    splash = PremiumSplashScreen(duration_ms=2200)
    splash.show()
    splash_loop = QEventLoop()
    splash.animation_finished.connect(splash_loop.quit)
    splash_loop.exec_()
    if not sip.isdeleted(splash):
        splash.deleteLater()
    del splash

    # Single shared FinanceEngine instance across the entire app lifecycle
    engine = FinanceEngine()

    # Legacy data migration: old data.json -> user_data/ilhan_data.json
    old_data = os.path.join(APP_DIR, "data.json")
    new_data = os.path.join(USER_DATA_DIR, "ilhan_data.json")
    if os.path.exists(old_data) and not os.path.exists(new_data):
        try:
            shutil.copy2(old_data, new_data)
        except OSError:
            pass

    # Clean login / main window session loop (✕ exits cleanly; Logout returns to Login)
    while True:
        dlg = LoginDialog(engine)
        if dlg.exec_() != LoginDialog.Accepted:
            break
        set_current_session(dlg.result_username, dlg.result_user_id)

        win = FinanceApp(engine=engine)
        win.show()
        app.exec_()

        if not win.logged_out:
            break

    sys.exit(0)


if __name__ == "__main__":
    main()
