# -*- coding: utf-8 -*-
"""Plutus Core Backend Package."""

from core.paths import (
    atomic_write_json,
    get_app_data_dir,
    get_app_dir,
    get_logger,
    get_resource_dir,
    get_resource_path,
    get_user_data_dir,
)
from core.portfolio_math import (
    CANONICAL_ASSET_MAP,
    calculate_summary_data,
    compute_metals_from_spot,
    compute_technical_indicators,
    merge_portfolio_entries,
    normalize_asset_name,
    normalize_ticker,
    parse_tr_decimal,
    to_decimal,
)
from core.db import SQLiteManager
from core.ai_service import GeminiClient
from core.market import MarketDataService
from core.ocr_service import PortfolioOCRService

__all__ = [
    "atomic_write_json",
    "get_app_data_dir",
    "get_app_dir",
    "get_logger",
    "get_resource_dir",
    "get_resource_path",
    "get_user_data_dir",
    "CANONICAL_ASSET_MAP",
    "calculate_summary_data",
    "compute_metals_from_spot",
    "compute_technical_indicators",
    "merge_portfolio_entries",
    "normalize_asset_name",
    "normalize_ticker",
    "parse_tr_decimal",
    "to_decimal",
    "SQLiteManager",
    "GeminiClient",
    "MarketDataService",
    "PortfolioOCRService",
]

