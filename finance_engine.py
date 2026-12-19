# -*- coding: utf-8 -*-
"""
100% backward-compatible FinanceEngine facade composing modular core/ services:
- core.paths: PyInstaller-safe directories, atomic UTF-8 JSON writes, UTF-8 logger
- core.portfolio_math: Pure Decimal monetary math, parsers, technical indicators, merge logic
- core.db: Thread-safe SQLiteManager with WAL, safe migrations, PBKDF2-HMAC auth
- core.ai_service: Shared GeminiClient with header auth and TTL model cache
- core.market: Bounded-concurrency MarketDataService (quotes, charts, news, BIST dividends, history)
- core.ocr_service: Zero-hallucination PortfolioOCRService
"""
from datetime import datetime
from decimal import Decimal
import json
import os
import zipfile

from core.ai_service import GeminiClient
from core.db import SQLiteManager
from core.market import MarketDataService
from core.ocr_service import PortfolioOCRService
from core.paths import atomic_write_json, get_app_data_dir, get_logger, get_user_data_dir
from core.portfolio_math import (
    CANONICAL_ASSET_MAP,
    calculate_summary_data,
    merge_portfolio_entries as _merge_portfolio_entries,
    normalize_asset_name,
    normalize_ticker,
    parse_tr_decimal,
    to_decimal,
)


class FinanceEngine:
    """Facade exposing all financial data, AI, OCR, and SQLite services."""

    _CANONICAL_ASSET_MAP = CANONICAL_ASSET_MAP

    def __init__(self, db_path: str = None):
        self.app_data_dir = get_app_data_dir()
        self.db_path = db_path or os.path.join(self.app_data_dir, "portfolio_history.db")
        self.logger = get_logger("plutus.finance")
        self.db = SQLiteManager(self.db_path)
        self.ai = GeminiClient()
        self.market = MarketDataService(self.db, self.app_data_dir)
        self.ocr = PortfolioOCRService(self.ai)

    # ── Static / Class Helpers (Backward Compatible) ──

    @staticmethod
    def _to_decimal(value, default: str = "0.00") -> Decimal:
        return to_decimal(value, default)

    @staticmethod
    def _normalize_ticker(ticker: str) -> str:
        return normalize_ticker(ticker)

    @classmethod
    def _normalize_asset_name(cls, raw_name: str):
        return normalize_asset_name(raw_name)

    @staticmethod
    def _parse_tr_decimal(value, is_integer_lot: bool = False) -> Decimal:
        return parse_tr_decimal(value, is_integer_lot=is_integer_lot)

    @staticmethod
    def _extract_json_object(raw_text: str):
        return PortfolioOCRService.extract_json_object(raw_text)

    @staticmethod
    def _hash_password(password: str) -> str:
        return SQLiteManager.hash_password(password)

    # ── Database & Auth Delegation ──

    def setup_database(self):
        self.db.setup_database()

    def register_user(self, username: str, password: str):
        return self.db.register_user(username, password)

    def login_user(self, username: str, password: str):
        return self.db.login_user(username, password)

    def has_any_users(self) -> bool:
        return self.db.has_any_users()

    def list_usernames(self, limit: int = 6) -> list:
        return self.db.list_usernames(limit=limit)

    def delete_user(self, username: str) -> tuple:
        """Deletes user from SQLite and removes their local user_data/<username>_data.json if present."""
        clean_user = (username or "").strip()
        ok, err = self.db.delete_user(clean_user)
        if ok and clean_user:
            json_path = os.path.join(get_user_data_dir(), f"{clean_user}_data.json")
            try:
                if os.path.exists(json_path):
                    os.remove(json_path)
            except OSError as e:
                self.logger.error(f"User JSON cleanup error ({clean_user}): {e}")
        return ok, err

    def get_user_creation_date(self, user_id: int):
        return self.db.get_user_creation_date(user_id)

    def change_password(self, user_id: int, current_password: str, new_password: str) -> tuple:
        return self.db.change_password(user_id, current_password, new_password)

    def save_to_db(self, total_value: float, annual_dividend: float, user_id: int = 0):
        self.db.save_to_db(total_value, annual_dividend, user_id=user_id)

    def get_portfolio_history_data(self, user_id: int = 0) -> list:
        return self.db.get_portfolio_history_data(user_id=user_id)

    # ── Storage, Backup (.zip), Cache & Diagnostics ──

    def get_storage_and_cache_stats(self, username: str = "") -> dict:
        """Computes local storage, cache, and error log sizes safely off the GUI thread."""
        user_dir = get_user_data_dir()
        clean_u = (username or "default").strip()
        user_json = os.path.join(user_dir, f"{clean_u}_data.json")
        user_bytes = os.path.getsize(user_json) if os.path.isfile(user_json) else 0
        if os.path.isfile(self.db_path):
            user_bytes += os.path.getsize(self.db_path)

        cache_bytes = 0
        news_cache = os.path.join(self.app_data_dir, "news_cache.json")
        if os.path.isfile(news_cache):
            cache_bytes += os.path.getsize(news_cache)
        temp_dir = os.path.join(self.app_data_dir, "temp")
        if os.path.isdir(temp_dir):
            for fname in os.listdir(temp_dir):
                fpath = os.path.join(temp_dir, fname)
                if os.path.isfile(fpath):
                    try:
                        cache_bytes += os.path.getsize(fpath)
                    except OSError:
                        pass

        log_path = os.path.join(self.app_data_dir, "finance_errors.log")
        log_bytes = os.path.getsize(log_path) if os.path.isfile(log_path) else 0
        return {
            "user_data_bytes": user_bytes,
            "cache_bytes": cache_bytes,
            "log_bytes": log_bytes,
            "log_path": log_path,
            "user_data_dir": user_dir,
        }

    def clear_app_caches(self) -> tuple:
        """Clears news_cache.json and temporary chart/paste files in app_data/temp/. Returns (ok, freed_bytes)."""
        freed = 0
        try:
            news_cache = os.path.join(self.app_data_dir, "news_cache.json")
            if os.path.isfile(news_cache):
                freed += os.path.getsize(news_cache)
                atomic_write_json(news_cache, {}, indent=2)
            temp_dir = os.path.join(self.app_data_dir, "temp")
            if os.path.isdir(temp_dir):
                for fname in os.listdir(temp_dir):
                    fpath = os.path.join(temp_dir, fname)
                    if os.path.isfile(fpath):
                        try:
                            sz = os.path.getsize(fpath)
                            os.remove(fpath)
                            freed += sz
                        except OSError:
                            pass
            return True, freed
        except Exception as e:
            self.logger.error(f"clear_app_caches error: {e}")
            return False, freed

    def create_user_backup_zip(self, username: str, user_id: int, target_zip_path: str) -> tuple:
        """Atomically exports user's JSON portfolio/settings and SQLite daily history into a UTF-8 .zip archive."""
        clean_u = (username or "").strip()
        if not clean_u:
            return False, "Aktif kullanıcı adı bulunamadı."
        try:
            user_json_path = os.path.join(get_user_data_dir(), f"{clean_u}_data.json")
            if os.path.isfile(user_json_path):
                with open(user_json_path, "r", encoding="utf-8") as f:
                    portfolio_doc = json.load(f)
            else:
                portfolio_doc = {"portfolio": {}, "assets": {}, "favorites": [], "alerts": [], "settings": {}}

            hist_snapshot = self.db.export_user_history_snapshot(user_id)
            manifest = {
                "app": "Plutus",
                "format_version": 1,
                "username": clean_u,
                "exported_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "stock_count": len((portfolio_doc.get("portfolio") or {})),
                "asset_count": len((portfolio_doc.get("assets") or {})),
                "history_days": len(hist_snapshot.get("daily_values") or []),
            }

            parent = os.path.dirname(os.path.abspath(target_zip_path))
            if parent:
                os.makedirs(parent, exist_ok=True)
            tmp_zip = f"{target_zip_path}.tmp"
            with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
                zf.writestr("user_portfolio.json", json.dumps(portfolio_doc, ensure_ascii=False, indent=2))
                zf.writestr("history_snapshot.json", json.dumps(hist_snapshot, ensure_ascii=False, indent=2))
            os.replace(tmp_zip, target_zip_path)
            return True, target_zip_path
        except Exception as e:
            self.logger.error(f"create_user_backup_zip error ({clean_u}): {e}")
            return False, f"Yedek oluşturulurken hata oluştu: {e}"

    def restore_user_backup_zip(self, username: str, user_id: int, source_zip_path: str) -> tuple:
        """Validates and atomically restores a Plutus .zip backup into the current user's JSON and SQLite history."""
        clean_u = (username or "").strip()
        if not clean_u:
            return False, "Aktif kullanıcı adı bulunamadı."
        if not source_zip_path or not os.path.isfile(source_zip_path):
            return False, "Seçilen yedek dosyası bulunamadı."
        try:
            with zipfile.ZipFile(source_zip_path, "r") as zf:
                names = set(zf.namelist())
                if "user_portfolio.json" not in names:
                    return False, "Geçersiz yedek paketi: 'user_portfolio.json' bulunamadı."
                info_p = zf.getinfo("user_portfolio.json")
                if info_p.file_size > 15 * 1024 * 1024:
                    return False, "Yedek dosyası boyutu güvenlik sınırını aşıyor."
                portfolio_doc = json.loads(zf.read("user_portfolio.json").decode("utf-8"))
                if not isinstance(portfolio_doc, dict):
                    return False, "Yedek verisi bozuk veya geçersiz formatta."

                hist_snapshot = {}
                if "history_snapshot.json" in names:
                    info_h = zf.getinfo("history_snapshot.json")
                    if info_h.file_size <= 25 * 1024 * 1024:
                        hist_snapshot = json.loads(zf.read("history_snapshot.json").decode("utf-8"))

            user_json_path = os.path.join(get_user_data_dir(), f"{clean_u}_data.json")
            # Preserve existing API key if backup had an empty token
            if os.path.isfile(user_json_path):
                try:
                    with open(user_json_path, "r", encoding="utf-8") as f:
                        cur_doc = json.load(f)
                    cur_tok = str((cur_doc.get("settings") or {}).get("telegram_token", "") or "").strip()
                    bak_tok = str((portfolio_doc.get("settings") or {}).get("telegram_token", "") or "").strip()
                    if cur_tok and not bak_tok:
                        portfolio_doc.setdefault("settings", {})["telegram_token"] = cur_tok
                except Exception:
                    pass

            if not atomic_write_json(user_json_path, portfolio_doc, indent=4):
                return False, "Kullanıcı veri dosyası yazılamadı."

            restored_days = self.db.import_user_history_snapshot(user_id, hist_snapshot)
            s_cnt = len(portfolio_doc.get("portfolio") or {})
            a_cnt = len(portfolio_doc.get("assets") or {})
            return True, f"{s_cnt} hisse, {a_cnt} varlık ve {restored_days} günlük performans geçmişi geri yüklendi."
        except zipfile.BadZipFile:
            return False, "Seçilen dosya geçerli bir .zip arşivi değil."
        except Exception as e:
            self.logger.error(f"restore_user_backup_zip error ({clean_u}): {e}")
            return False, f"Yedek geri yüklenemedi: {e}"

    def read_error_log_tail(self, max_lines: int = 200) -> str:
        log_path = os.path.join(self.app_data_dir, "finance_errors.log")
        if not os.path.isfile(log_path):
            return "Henüz kayıtlı bir hata günlüğü bulunmuyor."
        try:
            with open(log_path, "r", encoding="utf-8", errors="replace") as f:
                lines = f.readlines()
            if not lines:
                return "Hata günlüğü temiz (0 kayıt)."
            return "".join(lines[-max(10, int(max_lines)):]).strip()
        except OSError as e:
            return f"Günlük okunamadı: {e}"

    def clear_error_log(self) -> bool:
        log_path = os.path.join(self.app_data_dir, "finance_errors.log")
        try:
            with open(log_path, "w", encoding="utf-8") as f:
                f.write("")
            return True
        except OSError as e:
            self.logger.error(f"clear_error_log error: {e}")
            return False

    # ── Market, News, Dividends & History Delegation ──

    def get_quick_price(self, ticker: str) -> float:
        return self.market.get_quick_price(ticker)

    def fetch_chart_data(self, ticker: str, period: str = "1y") -> dict:
        return self.market.fetch_chart_data(ticker, period=period)

    def fetch_single_ticker(self, ticker_item) -> dict:
        return self.market.fetch_single_ticker(ticker_item)

    def fetch_market_data(self) -> dict:
        return self.market.fetch_market_data()

    def get_full_data_parallel(self, portfolio_dict: dict, favorites_list: list) -> dict:
        return self.market.get_full_data_parallel(portfolio_dict, favorites_list)

    def get_portfolio_parallel(self, portfolio_dict: dict) -> list:
        return self.market.get_portfolio_parallel(portfolio_dict)

    def get_favorites_parallel(self, favorites_list: list) -> list:
        return self.market.get_favorites_parallel(favorites_list)

    def fetch_and_cache_news(self, tickers: list) -> list:
        return self.market.fetch_and_cache_news(tickers)

    def reconstruct_portfolio_history(self, portfolio: dict, assets: dict, days: int = 30, user_id: int = 0) -> list:
        return self.market.reconstruct_portfolio_history(portfolio, assets, days=days, user_id=user_id)

    def fill_history_gaps(self, user_id: int, portfolio: dict, assets: dict, days: int = 30) -> int:
        return self.market.fill_history_gaps(user_id, portfolio, assets, days=days)

    def load_bist_dividends(self) -> list:
        return self.market.load_bist_dividends()

    def fetch_bist_dividends(self, tickers: list) -> list:
        return self.market.fetch_bist_dividends(tickers)

    def fetch_live_quotes_batch(self, symbols: list) -> dict:
        return self.market.fetch_live_quotes_batch(symbols)

    def stream_live_quotes(self, get_symbols_fn, stop_event, on_batch, on_state=None, coalesce_sec: float = 0.6):
        return self.market.stream_live_quotes(
            get_symbols_fn, stop_event, on_batch, on_state=on_state, coalesce_sec=coalesce_sec
        )

    # ── AI & OCR Delegation ──

    def test_gemini_api_key(self, api_key: str) -> tuple:
        return self.ai.test_connection(api_key)

    def list_gemini_models(self, api_key: str, force_refresh: bool = False) -> tuple:
        return self.ai.list_available_models(api_key, force_refresh=force_refresh)

    def get_ai_recommendation_bundle(
        self,
        ticker: str,
        api_key: str,
        progress_cb=None,
        model_tier: str = "auto",
        perspective: str = "balanced",
    ) -> dict:
        """Fetches live ticker metrics + recent news and returns both the structured AI report and raw metrics."""
        if callable(progress_cb):
            progress_cb(1, "Piyasa ve teknik veriler (RSI / MA20) alınıyor...")
        data = self.market.fetch_single_ticker(ticker)
        if callable(progress_cb):
            progress_cb(2, "Güncel hisse haberleri taranıyor...")
        news = self.market.fetch_and_cache_news([ticker])
        if callable(progress_cb):
            progress_cb(3, "Plutus AI raporu oluşturuluyor...")
        report = self.ai.get_stock_recommendation(
            ticker, data, news, api_key, model_tier=model_tier, perspective=perspective
        )
        return {"report": report, "metrics": data if isinstance(data, dict) else {}}

    def get_ai_recommendation(
        self,
        ticker: str,
        api_key: str,
        progress_cb=None,
        model_tier: str = "auto",
        perspective: str = "balanced",
    ) -> str:
        return self.get_ai_recommendation_bundle(
            ticker, api_key, progress_cb=progress_cb, model_tier=model_tier, perspective=perspective
        )["report"]

    def ask_ai_assistant(
        self,
        user_message: str,
        api_key: str,
        image_path: str = None,
        portfolio_context: str = None,
        model_tier: str = "auto",
        perspective: str = "balanced",
    ) -> str:
        return self.ai.ask_assistant(
            user_message,
            api_key,
            image_path=image_path,
            portfolio_context=portfolio_context,
            model_tier=model_tier,
            perspective=perspective,
        )

    def parse_portfolio_from_image(self, image_path: str, api_key: str) -> dict:
        return self.ocr.parse_portfolio_from_image(image_path, api_key)

    # ── Portfolio Summary & Merge ──

    def calculate_summary(self, results: dict, user_id: int = 0, total_assets_tl=None) -> dict:
        """
        Calculates summary via pure Decimal math and persists today's daily snapshot
        (including FX/metal assets when total_assets_tl is provided for chart consistency).
        """
        computed = calculate_summary_data(results)
        stock_total = to_decimal(computed["summary"]["total_value"], "0")
        asset_total = to_decimal(total_assets_tl, "0") if total_assets_tl is not None else Decimal("0")
        grand_total = stock_total + asset_total
        if grand_total > Decimal("0"):
            self.db.save_to_db(float(grand_total), computed["summary"]["annual_dividend"], user_id=user_id)
        return computed

    def merge_portfolio_entries(
        self,
        existing_portfolio: dict,
        existing_assets: dict,
        imported_stocks: list,
        imported_assets: list,
        mode: str = "replace",
    ):
        return _merge_portfolio_entries(
            existing_portfolio, existing_assets, imported_stocks, imported_assets, mode=mode
        )
