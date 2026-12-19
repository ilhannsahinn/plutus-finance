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
import threading

from PyQt5 import sip
from PyQt5.QtCore import QThread, pyqtSignal

from datetime import datetime
from core.paths import get_logger
from core.portfolio_math import to_decimal
from ui.config import (
    BIST100_TICKERS,
    get_current_user_id,
    get_default_export_dir,
    get_user_settings,
    load_app_data,
)
import os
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
            cfg = get_user_settings()
            res = self.engine.ask_ai_assistant(
                self.msg,
                self.api_key,
                self.image_path,
                portfolio_context=self.portfolio_context,
                model_tier=cfg.get("ai_model_tier", "auto"),
                perspective=cfg.get("ai_perspective", "balanced"),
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
            cfg = get_user_settings()
            bundle = self.engine.get_ai_recommendation_bundle(
                self.ticker,
                self.api_key,
                progress_cb=self._on_stage,
                model_tier=cfg.get("ai_model_tier", "auto"),
                perspective=cfg.get("ai_perspective", "balanced"),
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

    def __init__(self, mode: str, details: list, summary: dict, parent=None, filepath: str = None, custom_title: str = None):
        super().__init__(parent)
        self.mode = mode
        self.details = list(details or [])
        self.summary = dict(summary or {})
        self.filepath = filepath
        self.custom_title = custom_title

    def run(self):
        try:
            cfg = get_user_settings()
            title = self.custom_title if self.custom_title is not None else cfg.get("report_title", "")
            target_path = self.filepath
            if not target_path:
                out_dir = get_default_export_dir()
                ext = "pdf" if self.mode == "pdf" else "xlsx"
                target_path = os.path.join(
                    out_dir,
                    f"plutus_portfoy_raporu_{datetime.now().strftime('%Y%m%d_%H%M')}.{ext}",
                )
            if self.mode == "pdf":
                ok, msg = reporting.export_to_pdf(self.details, self.summary, filepath=target_path, custom_title=title)
            else:
                ok, msg = reporting.export_to_excel(self.details, self.summary, filepath=target_path, custom_title=title)
            if not self.isInterruptionRequested():
                self.export_ready.emit(self.mode, ok, msg)
        except Exception as e:
            _LOGGER.error(f"ExportReportWorker error ({self.mode}): {e}")
            if not self.isInterruptionRequested():
                self.export_ready.emit(self.mode, False, f"Rapor oluşturulamadı: {e}")


class ApiKeyTestWorker(QThread):
    """Verifies Gemini API key connectivity off the GUI thread (Rule 2)."""
    test_finished = pyqtSignal(bool, str)

    def __init__(self, engine, api_key: str, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.api_key = (api_key or "").strip()

    def run(self):
        try:
            if not self.engine:
                self.test_finished.emit(False, "Finans motoru hazır değil.")
                return
            ok, msg = self.engine.test_gemini_api_key(self.api_key)
            if not self.isInterruptionRequested():
                self.test_finished.emit(bool(ok), str(msg or ""))
        except Exception as e:
            _LOGGER.error(f"ApiKeyTestWorker error: {e}")
            if not self.isInterruptionRequested():
                self.test_finished.emit(False, str(e))


class GeminiModelsWorker(QThread):
    """Fetches available generateContent Gemini models off the GUI thread (Rule 2)."""
    models_ready = pyqtSignal(bool, list, str)

    def __init__(self, engine, api_key: str, force_refresh: bool = False, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.api_key = (api_key or "").strip()
        self.force_refresh = bool(force_refresh)

    def run(self):
        try:
            if not self.engine:
                self.models_ready.emit(False, [], "Finans motoru hazır değil.")
                return
            models, err = self.engine.list_gemini_models(self.api_key, force_refresh=self.force_refresh)
            if not self.isInterruptionRequested():
                if err:
                    self.models_ready.emit(False, [], str(err))
                else:
                    self.models_ready.emit(True, list(models or []), "")
        except Exception as e:
            _LOGGER.error(f"GeminiModelsWorker error: {type(e).__name__}")
            if not self.isInterruptionRequested():
                self.models_ready.emit(False, [], str(e))


class ChangePasswordWorker(QThread):
    """Updates user password via PBKDF2-HMAC off the GUI thread (Rule 2)."""
    password_changed = pyqtSignal(bool, str)

    def __init__(self, engine, user_id: int, current_pw: str, new_pw: str, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.user_id = int(user_id or 0)
        self.current_pw = current_pw
        self.new_pw = new_pw

    def run(self):
        try:
            if not self.engine:
                self.password_changed.emit(False, "Finans motoru hazır değil.")
                return
            ok, msg = self.engine.change_password(self.user_id, self.current_pw, self.new_pw)
            if not self.isInterruptionRequested():
                self.password_changed.emit(bool(ok), str(msg or ""))
        except Exception as e:
            _LOGGER.error(f"ChangePasswordWorker error: {e}")
            if not self.isInterruptionRequested():
                self.password_changed.emit(False, str(e))


class BackupRestoreWorker(QThread):
    """Creates or restores a full per-user .zip backup off the GUI thread (Rule 2)."""
    operation_finished = pyqtSignal(str, bool, str)  # action ("backup"|"restore"), ok, path_or_msg

    def __init__(self, engine, action: str, username: str, user_id: int, zip_path: str, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.action = action
        self.username = username
        self.user_id = int(user_id or 0)
        self.zip_path = zip_path

    def run(self):
        try:
            if not self.engine:
                self.operation_finished.emit(self.action, False, "Finans motoru hazır değil.")
                return
            if self.action == "backup":
                ok, msg = self.engine.create_user_backup_zip(self.username, self.user_id, self.zip_path)
            else:
                ok, msg = self.engine.restore_user_backup_zip(self.username, self.user_id, self.zip_path)
            if not self.isInterruptionRequested():
                self.operation_finished.emit(self.action, bool(ok), str(msg or ""))
        except Exception as e:
            _LOGGER.error(f"BackupRestoreWorker error ({self.action}): {e}")
            if not self.isInterruptionRequested():
                self.operation_finished.emit(self.action, False, str(e))


class CacheMaintenanceWorker(QThread):
    """Reads storage/cache stats or clears caches off the GUI thread (Rule 2)."""
    stats_ready = pyqtSignal(dict)
    cache_cleared = pyqtSignal(bool, int, dict)

    def __init__(self, engine, action: str = "stats", username: str = "", parent=None):
        super().__init__(parent)
        self.engine = engine
        self.action = action
        self.username = username

    def run(self):
        try:
            if not self.engine:
                return
            if self.action == "clear":
                ok, freed = self.engine.clear_app_caches()
                stats = self.engine.get_storage_and_cache_stats(self.username)
                if not self.isInterruptionRequested():
                    self.cache_cleared.emit(bool(ok), int(freed), stats)
            else:
                stats = self.engine.get_storage_and_cache_stats(self.username)
                if not self.isInterruptionRequested():
                    self.stats_ready.emit(stats)
        except Exception as e:
            _LOGGER.error(f"CacheMaintenanceWorker error: {e}")


class HistoryRepairWorker(QThread):
    """Repairs 30-day portfolio history gaps and reloads history rows off the GUI thread (Rule 2)."""
    repair_finished = pyqtSignal(int, list)

    def __init__(self, engine, user_id: int, portfolio: dict, assets: dict, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.user_id = int(user_id or 0)
        self.portfolio = dict(portfolio or {})
        self.assets = dict(assets or {})

    def run(self):
        try:
            if not self.engine:
                self.repair_finished.emit(0, [])
                return
            added = self.engine.fill_history_gaps(self.user_id, self.portfolio, self.assets, days=30)
            rows = self.engine.get_portfolio_history_data(self.user_id)
            if not self.isInterruptionRequested():
                self.repair_finished.emit(int(added or 0), list(rows or []))
        except Exception as e:
            _LOGGER.error(f"HistoryRepairWorker error: {e}")
            if not self.isInterruptionRequested():
                self.repair_finished.emit(0, [])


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


class DeleteProfileWorker(QThread):
    """Permanently deletes a local user account off the GUI thread (Rule 2)."""
    delete_finished = pyqtSignal(str, bool, str)

    def __init__(self, engine, username: str, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.username = (username or "").strip()

    def run(self):
        try:
            if not self.engine:
                self.delete_finished.emit(self.username, False, "Finans motoru hazır değil.")
                return
            ok, err = self.engine.delete_user(self.username)
            if not self.isInterruptionRequested():
                self.delete_finished.emit(self.username, bool(ok), str(err or ""))
        except Exception as e:
            _LOGGER.error(f"DeleteProfileWorker error ({self.username}): {e}")
            if not self.isInterruptionRequested():
                self.delete_finished.emit(self.username, False, str(e))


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


class LiveQuoteStreamWorker(QThread):
    """
    Persistent background Yahoo Finance WebSocket push stream (Rule 2 thread safety).
    Supports dynamic symbol updates and sub-second clean shutdown via threading.Event.
    """

    quotes_batch = pyqtSignal(dict)
    connection_state = pyqtSignal(str)  # "connecting" | "live" | "fallback" | "paused"

    def __init__(self, engine, symbols: list, parent=None):
        super().__init__(parent)
        self.engine = engine
        self._sym_lock = threading.Lock()
        self._symbols = list(symbols or [])
        self._stop_event = threading.Event()

    def update_symbols(self, symbols: list):
        with self._sym_lock:
            self._symbols = list(symbols or [])

    def _get_symbols(self) -> list:
        with self._sym_lock:
            return list(self._symbols)

    def stop_stream(self):
        self._stop_event.set()
        self.requestInterruption()

    def requestInterruption(self):
        self._stop_event.set()
        super().requestInterruption()

    def run(self):
        if not self.engine:
            self.connection_state.emit("fallback")
            return
        try:
            def _on_batch(batch: dict):
                if batch and not self._stop_event.is_set():
                    self.quotes_batch.emit(batch)

            def _on_state(state: str):
                if not self._stop_event.is_set():
                    self.connection_state.emit(state)

            self.engine.stream_live_quotes(
                self._get_symbols,
                self._stop_event,
                _on_batch,
                on_state=_on_state,
                coalesce_sec=0.6,
            )
        except Exception as e:
            _LOGGER.error(f"LiveQuoteStreamWorker error: {e}")
            if not self._stop_event.is_set():
                self.connection_state.emit("fallback")


class LivePricePollWorker(QThread):
    """
    Lightweight 1-batch fallback/sync live quote poller (no news RSS, no 60d history, no dividend scrape).
    Optionally persists today's portfolio total to SQLite off the GUI thread when requested.
    """

    quotes_ready = pyqtSignal(dict)

    def __init__(self, engine, symbols: list, save_snapshot_args: tuple = None, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.symbols = list(symbols or [])
        self.save_snapshot_args = save_snapshot_args  # optional (grand_total, annual_div, user_id)

    def run(self):
        try:
            if not self.engine:
                return
            if self.save_snapshot_args is not None:
                try:
                    g_tot, ann_div, uid = self.save_snapshot_args
                    if g_tot and float(g_tot) > 0:
                        self.engine.save_to_db(float(g_tot), float(ann_div or 0.0), user_id=uid)
                except Exception as se:
                    _LOGGER.error(f"Live snapshot DB save error: {se}")

            if self.isInterruptionRequested():
                return
            quotes = self.engine.fetch_live_quotes_batch(self.symbols)
            if quotes and not self.isInterruptionRequested():
                self.quotes_ready.emit(quotes)
        except Exception as e:
            _LOGGER.error(f"LivePricePollWorker error: {e}")

