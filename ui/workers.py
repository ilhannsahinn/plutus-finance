# -*- coding: utf-8 -*-
"""
Layer 1 Thread-Safe Background Workers & WorkerManager.
Guarantees zero QThread GC crashes ('QThread: Destroyed while thread is still running'),
reuses a single shared FinanceEngine instance, and offloads ALL network, SQLite, AI, OCR,
dividend scraping, and PDF/Excel report generation off the PyQt5 GUI thread (Rule 2).
"""
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import logging

from PyQt5 import sip
from PyQt5.QtCore import QThread, pyqtSignal

from core.paths import get_logger
from core.portfolio_math import to_decimal
from ui.config import BIST100_TICKERS, get_current_user_id, load_app_data
import reporting

_LOGGER = get_logger("plutus.ui.workers")


class WorkerManager:
    """
    Tracks active QThreads owned by a window or dialog so running threads are never prematurely
    garbage-collected or destroyed while still executing.
    """

    def __init__(self):
        self._workers: list = []

    def start(self, worker: QThread):
        """Registers a QThread, auto-removes it on completion, and starts it."""
        self._workers.append(worker)

        def _cleanup(w=worker):
            try:
                if w in self._workers:
                    self._workers.remove(w)
            except ValueError:
                pass
            w.deleteLater()

        worker.finished.connect(_cleanup)
        worker.start()
        return worker

    def has_running(self, worker_cls=None) -> bool:
        for w in list(self._workers):
            try:
                if sip.isdeleted(w):
                    continue
                if worker_cls is None or isinstance(w, worker_cls):
                    if w.isRunning():
                        return True
            except RuntimeError:
                pass
        return False

    def shutdown_all(self, wait_ms: int = 3500):
        """Requests interruption and cleanly waits/detaches running workers before widget close."""
        for w in list(self._workers):
            try:
                if sip.isdeleted(w):
                    continue
                # Disconnect receivers instead of blockSignals(True) so detached finished() still fires
                try:
                    w.disconnect()
                except TypeError:
                    pass
                if w.isRunning():
                    w.requestInterruption()
                    w.quit()
                    if not w.wait(wait_ms):
                        # Detach from dying parent dialog so Qt never aborts on parent destruction
                        w.setParent(None)
                        _DETACHED_WORKERS.append(w)
                        w.finished.connect(lambda ref=w: _prune_detached(ref))
                        if not w.isRunning():
                            _prune_detached(w)
            except RuntimeError:
                pass
        self._workers.clear()


_DETACHED_WORKERS: list = []


def _prune_detached(w):
    try:
        if w in _DETACHED_WORKERS:
            _DETACHED_WORKERS.remove(w)
        w.deleteLater()
    except (ValueError, RuntimeError):
        pass


class UpdateWorker(QThread):
    """Fetches market quotes, portfolio, favorites, news, fills history gaps, and loads DB history off GUI thread."""
    data_ready = pyqtSignal(dict)
    error_occurred = pyqtSignal(str)

    def __init__(self, engine, parent=None):
        super().__init__(parent)
        self.engine = engine

    def run(self):
        try:
            if not self.engine:
                self.error_occurred.emit("Finans motoru başlatılamadı.")
                return
            current_data = load_app_data()
            favs = current_data.get("favorites", [])
            portfolio = current_data.get("portfolio", {})
            assets = current_data.get("assets", {})
            user_id = get_current_user_id()

            with ThreadPoolExecutor(max_workers=2) as executor:
                data_future = executor.submit(self.engine.get_full_data_parallel, portfolio, favs)
                all_tickers = list(set(favs + list(portfolio.keys())))
                news_future = executor.submit(self.engine.fetch_and_cache_news, all_tickers)
                results = data_future.result()
                news = news_future.result()

            if self.isInterruptionRequested():
                return

            try:
                self.engine.fill_history_gaps(user_id, portfolio, assets, days=30)
            except Exception as ge:
                _LOGGER.error(f"Background history fill error: {ge}")

            # Compute asset total with Decimal so daily DB snapshot matches reconstructed history
            market = results.get("market", {})
            fx_map = market.get("Döviz", {})
            mtl_map = market.get("Madenler", {})
            total_assets_dec = Decimal("0.00")
            for name, qty in assets.items():
                unit_p = to_decimal(fx_map.get(name, mtl_map.get(name, 0)), "0")
                total_assets_dec += to_decimal(qty, "0") * unit_p

            summary = self.engine.calculate_summary(results, user_id=user_id, total_assets_tl=total_assets_dec)
            summary["news"] = news
            summary["user_assets"] = assets
            summary["total_assets_tl"] = float(total_assets_dec)
            summary["history_rows"] = self.engine.get_portfolio_history_data(user_id)
            summary["dividend_calendar"] = self.engine.load_bist_dividends()
            self.data_ready.emit(summary)
        except Exception as e:
            _LOGGER.error(f"UpdateWorker error: {e}")
            self.error_occurred.emit(str(e))


class QuickPriceWorker(QThread):
    """Fetches a single ticker's latest price off the main GUI thread."""
    price_ready = pyqtSignal(str, float)

    def __init__(self, engine, ticker: str, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.ticker = ticker

    def run(self):
        try:
            price = self.engine.get_quick_price(self.ticker) if self.engine else 0.0
            if not self.isInterruptionRequested():
                self.price_ready.emit(self.ticker, price)
        except Exception as e:
            _LOGGER.error(f"QuickPriceWorker error ({self.ticker}): {e}")
            if not self.isInterruptionRequested():
                self.price_ready.emit(self.ticker, 0.0)


class ChartDataWorker(QThread):
    """Fetches OHLCV and technical indicators in background with request_id stale-reply protection."""
    data_ready = pyqtSignal(int, dict)

    def __init__(self, engine, ticker: str, period: str = "1y", request_id: int = 0, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.ticker = ticker
        self.period = period
        self.request_id = request_id

    def run(self):
        try:
            if not self.engine:
                self.data_ready.emit(self.request_id, {"status": "error", "message": "Finans motoru başlatılamadı."})
                return
            res = self.engine.fetch_chart_data(self.ticker, self.period)
            if not self.isInterruptionRequested():
                self.data_ready.emit(self.request_id, res)
        except Exception as e:
            _LOGGER.error(f"ChartDataWorker error ({self.ticker}): {e}")
            if not self.isInterruptionRequested():
                self.data_ready.emit(self.request_id, {"status": "error", "message": str(e)})


class PortfolioOCRWorker(QThread):
    """Runs Gemini Vision portfolio screenshot parsing off the main GUI thread."""
    result_ready = pyqtSignal(dict)

    def __init__(self, engine, image_path: str, api_key: str, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.image_path = image_path
        self.api_key = api_key

    def run(self):
        try:
            if not self.engine:
                self.result_ready.emit({"status": "error", "message": "Finans motoru başlatılamadı."})
                return
            res = self.engine.parse_portfolio_from_image(self.image_path, self.api_key)
            if not self.isInterruptionRequested():
                self.result_ready.emit(res)
        except Exception as e:
            _LOGGER.error(f"PortfolioOCRWorker error: {e}")
            if not self.isInterruptionRequested():
                self.result_ready.emit({"status": "error", "message": f"Görsel analiz hatası: {e}"})


class AIChatWorker(QThread):
    """Runs floating AI chat completion off the main GUI thread using shared engine."""
    response_ready = pyqtSignal(str)

    def __init__(self, engine, message: str, api_key: str, image_path=None, portfolio_context=None, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.msg = message
        self.api_key = api_key
        self.image_path = image_path
        self.portfolio_context = portfolio_context

    def run(self):
        try:
            if not self.engine:
                self.response_ready.emit("Finans motoru başlatılamadı.")
                return
            res = self.engine.ask_ai_assistant(
                self.msg, self.api_key, self.image_path, portfolio_context=self.portfolio_context
            )
            if not self.isInterruptionRequested():
                self.response_ready.emit(res)
        except Exception as e:
            _LOGGER.error(f"AIChatWorker error: {e}")
            if not self.isInterruptionRequested():
                self.response_ready.emit(f"Sohbet hatası: {e}")


class _AnalysisCancelled(Exception):
    """Internal cooperative cancellation sentinel for AIAnalysisWorker."""


class AIAnalysisWorker(QThread):
    """Runs stock AI recommendation off the main GUI thread with real 3-stage progress, metrics & clean cancel."""
    stage_changed = pyqtSignal(int, str)
    report_ready = pyqtSignal(int, str, str, dict)  # request_id, ticker, report, metrics

    def __init__(self, engine, ticker: str, api_key: str, request_id: int = 0, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.ticker = ticker
        self.api_key = api_key
        self.request_id = int(request_id or 0)

    def _on_stage(self, step: int, message: str):
        if self.isInterruptionRequested():
            raise _AnalysisCancelled()
        self.stage_changed.emit(int(step), str(message))

    def run(self):
        try:
            if not self.engine:
                self.report_ready.emit(self.request_id, self.ticker, "Finans motoru başlatılamadı.", {})
                return
            bundle = self.engine.get_ai_recommendation_bundle(
                self.ticker, self.api_key, progress_cb=self._on_stage
            )
            if not self.isInterruptionRequested():
                self.report_ready.emit(
                    self.request_id,
                    self.ticker,
                    str(bundle.get("report", "")),
                    dict(bundle.get("metrics") or {}),
                )
        except _AnalysisCancelled:
            return
        except Exception as e:
            _LOGGER.error(f"AIAnalysisWorker error ({self.ticker}): {e}")
            if not self.isInterruptionRequested():
                self.report_ready.emit(self.request_id, self.ticker, f"Analiz hatası: {e}", {})


class ExportReportWorker(QThread):
    """Runs ReportLab PDF and openpyxl Excel generation off the main GUI thread (Rule 2)."""
    export_ready = pyqtSignal(str, bool, str)

    def __init__(self, mode: str, details: list, summary: dict, parent=None):
        super().__init__(parent)
        self.mode = mode
        self.details = list(details or [])
        self.summary = dict(summary or {})

    def run(self):
        try:
            if self.mode == "pdf":
                ok, msg = reporting.export_to_pdf(self.details, self.summary)
            else:
                ok, msg = reporting.export_to_excel(self.details, self.summary)
            if not self.isInterruptionRequested():
                self.export_ready.emit(self.mode, ok, msg)
        except Exception as e:
            _LOGGER.error(f"ExportReportWorker error ({self.mode}): {e}")
            if not self.isInterruptionRequested():
                self.export_ready.emit(self.mode, False, f"Rapor oluşturulamadı: {e}")


class AuthWorker(QThread):
    """Runs SQLite login/register authentication off the GUI thread."""
    auth_result = pyqtSignal(str, bool, object, str)  # action, ok, user_id_or_none, message

    def __init__(self, engine, action: str, username: str, password: str, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.action = action
        self.username = username
        self.password = password

    def run(self):
        try:
            if not self.engine:
                self.auth_result.emit(self.action, False, None, "Veritabanı motoru başlatılamadı.")
                return
            if self.action == "login":
                uid = self.engine.login_user(self.username, self.password)
                if uid is not None:
                    self.auth_result.emit("login", True, uid, "")
                else:
                    self.auth_result.emit("login", False, None, "Kullanıcı adı veya şifre yanlış!")
            else:
                err = self.engine.register_user(self.username, self.password)
                if err is None:
                    self.auth_result.emit("register", True, None, f"'{self.username}' hesabı oluşturuldu! Giriş yapabilirsiniz.")
                else:
                    self.auth_result.emit("register", False, None, err)
        except Exception as e:
            _LOGGER.error(f"AuthWorker error: {e}")
            self.auth_result.emit(self.action, False, None, f"İşlem hatası: {e}")


class UserProfilesWorker(QThread):
    """Fetches registered local usernames off the GUI thread for quick-select profile chips."""
    profiles_ready = pyqtSignal(list)

    def __init__(self, engine, limit: int = 6, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.limit = limit

    def run(self):
        try:
            names = self.engine.list_usernames(limit=self.limit) if self.engine else []
            if not self.isInterruptionRequested():
                self.profiles_ready.emit(names)
        except Exception as e:
            _LOGGER.error(f"UserProfilesWorker error: {e}")
            if not self.isInterruptionRequested():
                self.profiles_ready.emit([])


class DividendFetcherThread(QThread):
    """Thin worker delegating BIST100 dividend scraping entirely to FinanceEngine (Rule 1)."""
    dividends_ready = pyqtSignal(list)

    def __init__(self, engine, tickers=None, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.tickers = list(tickers or BIST100_TICKERS)

    def run(self):
        try:
            res = self.engine.fetch_bist_dividends(self.tickers) if self.engine else []
            if not self.isInterruptionRequested():
                self.dividends_ready.emit(res)
        except Exception as e:
            _LOGGER.error(f"DividendFetcherThread error: {e}")
            if not self.isInterruptionRequested():
                self.dividends_ready.emit([])

