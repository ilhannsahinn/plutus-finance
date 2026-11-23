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
from decimal import Decimal
import os

from core.ai_service import GeminiClient
from core.db import SQLiteManager
from core.market import MarketDataService
from core.ocr_service import PortfolioOCRService
from core.paths import get_app_data_dir, get_logger, get_user_data_dir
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

    def save_to_db(self, total_value: float, annual_dividend: float, user_id: int = 0):
        self.db.save_to_db(total_value, annual_dividend, user_id=user_id)

    def get_portfolio_history_data(self, user_id: int = 0) -> list:
        return self.db.get_portfolio_history_data(user_id=user_id)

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

    def get_ai_recommendation_bundle(self, ticker: str, api_key: str, progress_cb=None) -> dict:
        """Fetches live ticker metrics + recent news and returns both the structured AI report and raw metrics."""
        if callable(progress_cb):
            progress_cb(1, "Piyasa ve teknik veriler (RSI / MA20) alınıyor...")
        data = self.market.fetch_single_ticker(ticker)
        if callable(progress_cb):
            progress_cb(2, "Güncel hisse haberleri taranıyor...")
        news = self.market.fetch_and_cache_news([ticker])
        if callable(progress_cb):
            progress_cb(3, "Plutus AI raporu oluşturuluyor...")
        report = self.ai.get_stock_recommendation(ticker, data, news, api_key)
        return {"report": report, "metrics": data if isinstance(data, dict) else {}}

    def get_ai_recommendation(self, ticker: str, api_key: str, progress_cb=None) -> str:
        return self.get_ai_recommendation_bundle(ticker, api_key, progress_cb=progress_cb)["report"]

    def ask_ai_assistant(
        self,
        user_message: str,
        api_key: str,
        image_path: str = None,
        portfolio_context: str = None,
    ) -> str:
        return self.ai.ask_assistant(
            user_message, api_key, image_path=image_path, portfolio_context=portfolio_context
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
