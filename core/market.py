# -*- coding: utf-8 -*-
"""
Market data, technical chart data, news RSS caching, dividend scraping, and portfolio history
reconstruction service. Uses bounded ThreadPoolExecutor (no nested pools), TTL caching,
Decimal precision, finite/NaN guards, and atomic UTF-8 JSON persistence.
Strict compliance with AGENTS.md Rules 1, 4, 5, 6, 8, 12, and 13.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from email.utils import parsedate_to_datetime
import json
import logging
import math
import os
import threading
import time
import urllib.parse
import xml.etree.ElementTree as ET
import requests
import yfinance as yf

# Silence noisy yfinance stderr/stdout 404 & delisted warnings; errors are logged cleanly via self.logger
logging.getLogger("yfinance").setLevel(logging.CRITICAL)

# Legacy / renamed / typo BIST ticker aliases mapped to active Yahoo Finance symbols
_BIST_TICKER_ALIASES = {
    "IPEKE": "TRENJ",
    "KOZAA": "TRMET",
    "KOZAL": "TRALT",
    "KARDM": "KRDMD",
    "TARKN": "TARKM",
}


def _resolve_bist_symbol(ticker: str) -> str:
    clean = str(ticker or "").strip().upper()
    if not clean:
        return ""
    if clean.endswith(".IS"):
        base = clean[:-3]
        return f"{_BIST_TICKER_ALIASES.get(base, base)}.IS"
    return _BIST_TICKER_ALIASES.get(clean, clean)

try:
    import pandas as pd
except ImportError:
    pd = None

from core.paths import atomic_write_json, get_logger
from core.portfolio_math import (
    Q2,
    Q4,
    TROY_OUNCE_GRAMS,
    compute_metals_from_spot,
    compute_technical_indicators,
    normalize_ticker,
    to_decimal,
)

_MAX_WORKERS = 5
_QUOTE_TTL_SEC = 20.0
_NEWS_TTL_SEC = 900.0  # 15 minutes


def _is_finite_num(val) -> bool:
    if val is None or isinstance(val, bool):
        return False
    try:
        f = float(val)
        return math.isfinite(f)
    except (TypeError, ValueError):
        return False


def _safe_float(val, default: float = 0.0) -> float:
    return float(val) if _is_finite_num(val) else default


class MarketDataService:
    """Thread-safe Yahoo Finance, RSS news, and BIST dividend service with TTL caching."""

    def __init__(self, db_manager, app_data_dir: str):
        self.db = db_manager
        self.app_data_dir = app_data_dir
        self.logger = get_logger("plutus.market")
        self._quote_cache_lock = threading.Lock()
        self._quote_cache: dict = {}  # full_ticker -> (expires_at, base_data_dict)
        self._news_lock = threading.Lock()
        self._news_fetch_times: dict = {}  # clean_ticker -> monotonic_ts

    def get_quick_price(self, ticker: str) -> float:
        """Fetches the latest finite price for a ticker safely off the UI thread."""
        try:
            raw_clean = (ticker or "").strip()
            if not raw_clean or "seçiniz" in raw_clean.lower():
                return 0.0
            full_ticker = normalize_ticker(raw_clean)
            if not full_ticker:
                return 0.0

            stock = yf.Ticker(_resolve_bist_symbol(full_ticker))
            price = None
            try:
                fi_price = stock.fast_info.get("last_price")
                if _is_finite_num(fi_price) and float(fi_price) > 0:
                    price = float(fi_price)
            except Exception:
                price = None

            if price is None:
                hist = stock.history(period="5d")
                if hist is not None and not hist.empty:
                    closes = hist["Close"].dropna()
                    if not closes.empty and _is_finite_num(closes.iloc[-1]) and float(closes.iloc[-1]) > 0:
                        price = float(closes.iloc[-1])

            return round(price, 2) if price and price > 0 else 0.0
        except Exception as e:
            self.logger.error(f"Quick price error ({ticker}): {e}")
            return 0.0

    def fetch_chart_data(self, ticker: str, period: str = "1y") -> dict:
        """Fetches OHLCV, SMA20, SMA50, and RSI(14) data with finite/NaN filtering."""
        try:
            full_ticker = normalize_ticker(ticker)
            if not full_ticker:
                return {"status": "error", "message": "Geçersiz hisse sembolü."}
            valid_periods = {
                "1m": "1mo",
                "3m": "3mo",
                "6m": "6mo",
                "1y": "1y",
                "1mo": "1mo",
                "3mo": "3mo",
                "6mo": "6mo",
            }
            yf_period = valid_periods.get((period or "1y").lower(), "1y")
            df = yf.Ticker(_resolve_bist_symbol(full_ticker)).history(period=yf_period, interval="1d")
            if df is None or df.empty:
                return {"status": "error", "message": "Grafik verisi bulunamadı."}

            df = df[["Open", "High", "Low", "Close", "Volume"]].copy()
            df = df.dropna(subset=["Open", "High", "Low", "Close"])
            if df.empty:
                return {"status": "error", "message": "Geçerli fiyat verisi bulunamadı."}

            ma20, ma50, rsi_vals = compute_technical_indicators(df["Close"])

            last_close = _safe_float(df["Close"].iloc[-1], 0.0)
            first_close = _safe_float(df["Close"].iloc[0], last_close)
            period_change_pct = ((last_close - first_close) / first_close * 100.0) if first_close > 0 else 0.0
            high_val = _safe_float(df["High"].max(), last_close)
            low_val = _safe_float(df["Low"].min(), last_close)
            last_rsi = _safe_float(rsi_vals[-1] if rsi_vals else 50.0, 50.0)

            return {
                "status": "success",
                "ticker": ticker.replace(".IS", ""),
                "full_ticker": full_ticker,
                "period": yf_period,
                "dates": [d.strftime("%Y-%m-%d") for d in df.index],
                "open": [round(_safe_float(x, last_close), 2) for x in df["Open"]],
                "high": [round(_safe_float(x, last_close), 2) for x in df["High"]],
                "low": [round(_safe_float(x, last_close), 2) for x in df["Low"]],
                "close": [round(_safe_float(x, last_close), 2) for x in df["Close"]],
                "volume": [int(_safe_float(x, 0.0)) for x in df["Volume"].fillna(0)],
                "ma20": [round(_safe_float(x, last_close), 2) for x in ma20],
                "ma50": [round(_safe_float(x, last_close), 2) for x in ma50],
                "rsi": [round(_safe_float(x, 50.0), 2) for x in rsi_vals],
                "summary": {
                    "last_price": round(last_close, 2),
                    "period_change_pct": round(period_change_pct, 2),
                    "period_high": round(high_val, 2),
                    "period_low": round(low_val, 2),
                    "last_rsi": round(last_rsi, 1),
                },
            }
        except Exception as e:
            self.logger.error(f"Chart data error ({ticker}): {e}")
            return {"status": "error", "message": "Grafik verisi alınırken hata oluştu."}

    def _safe_dividend_yield_fallback(self, stock) -> float:
        """Isolated fallback reading stock.info dividendYield safely (guards None and scale)."""
        try:
            info = stock.info or {}
            raw = info.get("dividendYield")
            if not _is_finite_num(raw):
                return 0.0
            val = float(raw)
            if val <= 0.0:
                return 0.0
            # yfinance >=0.2.50 may return percentage directly (e.g. 3.45) or ratio (0.0345)
            # Heuristic: trailingAnnualDividendYield is always a decimal ratio when available
            t_ratio = info.get("trailingAnnualDividendYield")
            if _is_finite_num(t_ratio) and float(t_ratio) > 0:
                return round(float(t_ratio) * 100.0, 2)
            # If dividendYield is tiny (< 0.25), treat as ratio (e.g., 0.045 -> 4.5%), else already %
            return round(val * 100.0 if val < 0.25 else val, 2)
        except Exception:
            return 0.0

    def _fetch_base_ticker_data(self, raw_ticker: str) -> dict:
        """Fetches market quote & technicals with short in-memory TTL caching (deduplicated)."""
        full_ticker = normalize_ticker(raw_ticker)
        if not full_ticker:
            return {"status": "error"}

        now = time.monotonic()
        with self._quote_cache_lock:
            cached = self._quote_cache.get(full_ticker)
            if cached and cached[0] > now:
                return dict(cached[1])

        try:
            stock = yf.Ticker(_resolve_bist_symbol(full_ticker))
            history = stock.history(period="60d")
            if history is None or history.empty:
                return {"status": "error"}

            closes = history["Close"].dropna()
            if closes.empty or not _is_finite_num(closes.iloc[-1]):
                return {"status": "error"}

            price = float(closes.iloc[-1])
            prev_close = float(closes.iloc[-2]) if len(closes) > 1 and _is_finite_num(closes.iloc[-2]) else price
            ma20_s, _, rsi_vals = compute_technical_indicators(closes)
            ma20_val = _safe_float(ma20_s.iloc[-1], 0.0)
            rsi_val = _safe_float(rsi_vals[-1] if rsi_vals else 50.0, 50.0)

            avg_div = 0.0
            final_yield = 0.0
            try:
                divs = stock.dividends
                if divs is not None and not divs.empty:
                    idx = divs.index
                    if getattr(idx, "tz", None) is not None:
                        idx = idx.tz_convert(None)
                    cutoff_year = datetime.now().year - 5
                    recent_mask = idx.year >= cutoff_year
                    recent_divs = divs[recent_mask]
                    if not recent_divs.empty:
                        recent_years = idx[recent_mask].year
                        yearly_divs = recent_divs.groupby(recent_years).sum()
                        if len(yearly_divs) > 0:
                            avg_div = _safe_float(yearly_divs.mean(), 0.0)
                            final_yield = (avg_div / price) * 100.0 if price > 0 else 0.0
                if final_yield <= 0.0:
                    final_yield = self._safe_dividend_yield_fallback(stock)
            except Exception as de:
                self.logger.error(f"Dividend data error ({full_ticker}): {de}")
                final_yield = self._safe_dividend_yield_fallback(stock)
                avg_div = 0.0

            base = {
                "price": round(price, 2),
                "previous_close": round(prev_close, 2),
                "yield": round(_safe_float(final_yield, 0.0), 2),
                "avg_dividend_per_share": round(_safe_float(avg_div, 0.0), 4),
                "ma20": round(ma20_val, 2),
                "rsi": round(rsi_val, 2),
                "status": "success",
            }
            with self._quote_cache_lock:
                self._quote_cache[full_ticker] = (now + _QUOTE_TTL_SEC, dict(base))
            return base
        except Exception as e:
            self.logger.error(f"Fetch error ({full_ticker}): {e}")
            return {"status": "error"}

    def fetch_single_ticker(self, ticker_item) -> dict:
        """Fetches market data and attaches portfolio position metadata."""
        if isinstance(ticker_item, tuple):
            ticker, details = ticker_item
        else:
            ticker, details = ticker_item, {}

        base = self._fetch_base_ticker_data(ticker)
        if base.get("status") != "success":
            return {"ticker": ticker, "status": "error"}

        cost_val = details["avg_cost"] if "avg_cost" in details else details.get("cost", 0)
        return {
            "ticker": ticker,
            "price": base["price"],
            "previous_close": base["previous_close"],
            "yield": base["yield"],
            "avg_dividend_per_share": base["avg_dividend_per_share"],
            "lot": details.get("lot", 0),
            "cost": float(to_decimal(cost_val, "0")),
            "ma20": base["ma20"],
            "rsi": base["rsi"],
            "status": "success",
        }

    def fetch_market_data(self) -> dict:
        """Fetches live FX and precious metals prices using Decimal precision and NaN guards."""
        symbols = ["USDTRY=X", "EURTRY=X", "GBPTRY=X", "CHFTRY=X", "GC=F", "SI=F"]
        market_results = {"Döviz": {}, "Madenler": {}}
        try:
            data = yf.download(symbols, period="5d", interval="15m", progress=False, auto_adjust=True, timeout=10)
            if data is None or data.empty or "Close" not in data:
                data = yf.download(symbols, period="5d", interval="1d", progress=False, auto_adjust=True, timeout=10)
            if data is None or data.empty or "Close" not in data:
                return market_results

            close_df = data["Close"].ffill().bfill()
            if close_df.empty:
                return market_results
            last_prices = close_df.iloc[-1]

            def _get_rate(sym: str) -> Decimal:
                val = last_prices.get(sym) if hasattr(last_prices, "get") else None
                d = to_decimal(val, "0")
                return d if d > Decimal("0") else Decimal("0")

            usd_d = _get_rate("USDTRY=X")
            eur_d = _get_rate("EURTRY=X")
            gbp_d = _get_rate("GBPTRY=X")
            chf_d = _get_rate("CHFTRY=X")
            ons_gold_d = _get_rate("GC=F")
            ons_silver_d = _get_rate("SI=F")

            market_results["Döviz"] = {
                "Dolar": float(usd_d.quantize(Q4, rounding=ROUND_HALF_UP)),
                "Euro": float(eur_d.quantize(Q4, rounding=ROUND_HALF_UP)),
                "Sterlin": float(gbp_d.quantize(Q4, rounding=ROUND_HALF_UP)),
                "İsviçre Frangı": float(chf_d.quantize(Q4, rounding=ROUND_HALF_UP)),
            }
            market_results["Madenler"] = compute_metals_from_spot(usd_d, ons_gold_d, ons_silver_d)
            return market_results
        except Exception as e:
            self.logger.error(f"Market data error: {e}")
            return market_results

    def get_full_data_parallel(self, portfolio_dict: dict, favorites_list: list) -> dict:
        """
        Fetches deduplicated stocks, favorites, and FX/metal market data using a single flat
        bounded ThreadPoolExecutor (no nested executors, zero duplicate ticker calls).
        """
        port_items = list((portfolio_dict or {}).items())
        fav_items = list(favorites_list or [])

        unique_tickers = []
        seen = set()
        for t, _ in port_items:
            nt = normalize_ticker(t)
            if nt and nt not in seen:
                seen.add(nt)
                unique_tickers.append(nt)
        for t in fav_items:
            nt = normalize_ticker(t)
            if nt and nt not in seen:
                seen.add(nt)
                unique_tickers.append(nt)

        base_map = {}
        with ThreadPoolExecutor(max_workers=_MAX_WORKERS) as executor:
            market_future = executor.submit(self.fetch_market_data)
            ticker_futures = {nt: executor.submit(self._fetch_base_ticker_data, nt) for nt in unique_tickers}

            for nt, fut in ticker_futures.items():
                try:
                    base_map[nt] = fut.result()
                except Exception as e:
                    self.logger.error(f"Ticker future error ({nt}): {e}")
                    base_map[nt] = {"status": "error"}

            try:
                market = market_future.result()
            except Exception as e:
                self.logger.error(f"Market future error: {e}")
                market = {"Döviz": {}, "Madenler": {}}

        stocks_out = []
        for t, details in port_items:
            nt = normalize_ticker(t)
            base = base_map.get(nt, {"status": "error"})
            if base.get("status") == "success":
                cost_val = details["avg_cost"] if "avg_cost" in details else details.get("cost", 0)
                stocks_out.append(
                    {
                        "ticker": t,
                        "price": base["price"],
                        "previous_close": base["previous_close"],
                        "yield": base["yield"],
                        "avg_dividend_per_share": base["avg_dividend_per_share"],
                        "lot": details.get("lot", 0),
                        "cost": float(to_decimal(cost_val, "0")),
                        "ma20": base["ma20"],
                        "rsi": base["rsi"],
                        "status": "success",
                    }
                )
            else:
                stocks_out.append({"ticker": t, "status": "error"})

        favs_out = []
        for t in fav_items:
            nt = normalize_ticker(t)
            base = base_map.get(nt, {"status": "error"})
            if base.get("status") == "success":
                favs_out.append(
                    {
                        "ticker": t,
                        "price": base["price"],
                        "previous_close": base["previous_close"],
                        "yield": base["yield"],
                        "avg_dividend_per_share": base["avg_dividend_per_share"],
                        "lot": 0,
                        "cost": 0.0,
                        "ma20": base["ma20"],
                        "rsi": base["rsi"],
                        "status": "success",
                    }
                )
            else:
                favs_out.append({"ticker": t, "status": "error"})

        return {
            "stocks": stocks_out,
            "favorites_data": favs_out,
            "market": market,
            "timestamp": datetime.now().strftime("%H:%M:%S"),
        }

    def get_portfolio_parallel(self, portfolio_dict: dict) -> list:
        with ThreadPoolExecutor(max_workers=_MAX_WORKERS) as executor:
            return list(executor.map(self.fetch_single_ticker, (portfolio_dict or {}).items()))

    def get_favorites_parallel(self, favorites_list: list) -> list:
        with ThreadPoolExecutor(max_workers=_MAX_WORKERS) as executor:
            return list(executor.map(lambda x: self.fetch_single_ticker((x, {})), favorites_list or []))

    def fetch_and_cache_news(self, tickers: list) -> list:
        """
        Fetches and caches Google News RSS items per ticker with a 15-minute TTL and atomic JSON writes.
        """
        cache_path = os.path.join(self.app_data_dir, "news_cache.json")
        now_dt = datetime.now()
        thirty_days_ago = now_dt - timedelta(days=30)

        cached_news = []
        if os.path.exists(cache_path):
            try:
                with open(cache_path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                    if isinstance(loaded, list):
                        cached_news = loaded
            except Exception as e:
                self.logger.error(f"News cache read error: {e}")
                cached_news = []

        def is_fresh(n: dict) -> bool:
            pub_ts = n.get("pub_timestamp", 0)
            if pub_ts:
                try:
                    return datetime.fromtimestamp(pub_ts) > thirty_days_ago
                except (OSError, ValueError, TypeError):
                    return True
            return True

        cached_news = [n for n in cached_news if isinstance(n, dict) and is_fresh(n)]
        existing_links = {n.get("link", "") for n in cached_news}

        # Deduplicate tickers and respect 15-minute TTL
        now_mono = time.monotonic()
        clean_tickers = []
        seen_clean = set()
        for t in tickers or []:
            clean = str(t).replace(".IS", "").strip().upper()
            if clean and clean not in seen_clean:
                seen_clean.add(clean)
                clean_tickers.append(clean)

        with self._news_lock:
            tickers_to_fetch = [
                c
                for c in clean_tickers
                if (c not in self._news_fetch_times) or (now_mono - self._news_fetch_times[c]) >= _NEWS_TTL_SEC
            ]

        def fetch_one(clean_ticker: str) -> list:
            local_news = []
            query = f"{clean_ticker} hisse borsa"
            url = f"https://news.google.com/rss/search?q={urllib.parse.quote(query)}&hl=tr&gl=TR&ceid=TR:tr"
            try:
                resp = requests.get(url, timeout=6, headers={"User-Agent": "Mozilla/5.0"})
                if resp.status_code == 200:
                    root = ET.fromstring(resp.content)
                    for item in root.findall(".//item")[:8]:
                        title = (item.findtext("title") or "").strip()
                        link = (item.findtext("link") or "").strip()
                        pub_str = item.findtext("pubDate") or ""
                        src_el = item.find("source")
                        source = (src_el.text or "").strip() if (src_el is not None and src_el.text) else "Google News"

                        pub_ts = 0
                        if pub_str:
                            try:
                                pub_ts = int(parsedate_to_datetime(pub_str).timestamp())
                            except Exception:
                                pub_ts = 0

                        if title and link and link.startswith(("http://", "https://")) and link not in existing_links:
                            if not pub_ts or datetime.fromtimestamp(pub_ts) > thirty_days_ago:
                                local_news.append(
                                    {
                                        "ticker": f"{clean_ticker}.IS",
                                        "title": title,
                                        "publisher": source,
                                        "link": link,
                                        "date": now_dt.isoformat(),
                                        "pub_timestamp": pub_ts,
                                    }
                                )
                    with self._news_lock:
                        self._news_fetch_times[clean_ticker] = time.monotonic()
            except Exception as e:
                self.logger.error(f"RSS news fetch error ({clean_ticker}): {e}")
            return local_news

        if tickers_to_fetch:
            with ThreadPoolExecutor(max_workers=_MAX_WORKERS) as executor:
                all_results = list(executor.map(fetch_one, tickers_to_fetch))

            added_any = False
            for res_list in all_results:
                for item in res_list:
                    if item["link"] not in existing_links:
                        cached_news.append(item)
                        existing_links.add(item["link"])
                        added_any = True

            if added_any:
                atomic_write_json(cache_path, cached_news, indent=2)

        result = [
            n for n in cached_news if str(n.get("ticker", "")).replace(".IS", "").upper() in seen_clean
        ]
        result.sort(key=lambda x: x.get("pub_timestamp", 0), reverse=True)
        return result

    def reconstruct_portfolio_history(self, portfolio: dict, assets: dict, days: int = 30, user_id: int = 0) -> list:
        """Reconstructs missing daily portfolio valuations using pure Decimal and tz-naive index alignment."""
        try:
            if pd is None or days <= 0:
                return []

            existing_dates = self.db.get_existing_history_dates(user_id)
            today = datetime.now().date()
            required_dates = [(today - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(1, days + 1)]
            missing_dates = [d for d in required_dates if d not in existing_dates]
            if not missing_dates:
                return []

            all_tickers_set = {"USDTRY=X", "EURTRY=X", "GBPTRY=X", "CHFTRY=X", "GC=F", "SI=F"}
            for t in (portfolio or {}).keys():
                nt = normalize_ticker(t)
                if nt:
                    all_tickers_set.add(nt)
            all_tickers = sorted(all_tickers_set)

            start_date = (today - timedelta(days=days + 7)).strftime("%Y-%m-%d")
            data = yf.download(
                all_tickers, start=start_date, end=today.strftime("%Y-%m-%d"), progress=False, timeout=10
            )
            if data is None or data.empty or "Close" not in data:
                return []

            close_obj = data["Close"]
            if isinstance(close_obj, pd.Series):
                close_df = close_obj.to_frame(name=all_tickers[0])
            else:
                close_df = close_obj.copy()

            if close_df.empty:
                return []

            # Normalize timezone-aware indices to naive timestamps for safe date comparisons
            if getattr(close_df.index, "tz", None) is not None:
                close_df.index = close_df.index.tz_convert(None)
            close_df.index = pd.to_datetime(close_df.index).normalize()
            history = close_df.ffill().bfill()

            results = []
            for date_str in missing_dates:
                dt_obj = pd.Timestamp(date_str)
                if dt_obj in history.index:
                    prices = history.loc[dt_obj]
                else:
                    past_history = history[history.index <= dt_obj]
                    if past_history.empty:
                        continue
                    prices = past_history.iloc[-1]

                if isinstance(prices, pd.DataFrame):
                    prices = prices.iloc[-1]

                daily_total = Decimal("0.00")

                for tick, details in (portfolio or {}).items():
                    nt = normalize_ticker(tick)
                    if nt in prices.index:
                        p_dec = to_decimal(prices[nt], "0")
                        lot_dec = to_decimal(details.get("lot", 0), "0")
                        if p_dec > Decimal("0") and lot_dec > Decimal("0"):
                            daily_total += p_dec * lot_dec

                usd_d = to_decimal(prices.get("USDTRY=X"), "0") if "USDTRY=X" in prices.index else Decimal("0")
                eur_d = to_decimal(prices.get("EURTRY=X"), "0") if "EURTRY=X" in prices.index else Decimal("0")
                gbp_d = to_decimal(prices.get("GBPTRY=X"), "0") if "GBPTRY=X" in prices.index else Decimal("0")
                chf_d = to_decimal(prices.get("CHFTRY=X"), "0") if "CHFTRY=X" in prices.index else Decimal("0")
                ons_g = to_decimal(prices.get("GC=F"), "0") if "GC=F" in prices.index else Decimal("0")
                ons_s = to_decimal(prices.get("SI=F"), "0") if "SI=F" in prices.index else Decimal("0")

                fx_rates = {
                    "Dolar": usd_d,
                    "Euro": eur_d,
                    "Sterlin": gbp_d,
                    "İsviçre Frangı": chf_d,
                }
                metal_rates = compute_metals_from_spot(usd_d, ons_g, ons_s)

                for asset_name, amount in (assets or {}).items():
                    amt_d = to_decimal(amount, "0")
                    if amt_d <= Decimal("0"):
                        continue
                    if asset_name in fx_rates:
                        daily_total += amt_d * fx_rates[asset_name]
                    elif asset_name in metal_rates:
                        daily_total += amt_d * to_decimal(metal_rates[asset_name], "0")

                if daily_total > Decimal("0"):
                    results.append(
                        {"date": date_str, "total_value": float(daily_total.quantize(Q2, rounding=ROUND_HALF_UP))}
                    )
            return results
        except Exception as e:
            self.logger.error(f"History reconstruction failed: {e}")
            return []

    def fill_history_gaps(self, user_id: int, portfolio: dict, assets: dict, days: int = 30) -> int:
        """Detects missing dates since user registration and fills them safely."""
        try:
            creation_date = self.db.get_user_creation_date(user_id)
            if creation_date:
                try:
                    c_date = datetime.strptime(creation_date, "%Y-%m-%d")
                    days_since_reg = max(0, (datetime.now() - c_date).days)
                    days = min(days, days_since_reg)
                except ValueError:
                    pass
            if days <= 0:
                return 0
            reconstructed = self.reconstruct_portfolio_history(portfolio, assets, days, user_id)
            return self.db.insert_reconstructed_history(user_id, reconstructed)
        except Exception as e:
            self.logger.error(f"Gap filling error: {e}")
            return 0

    # ── BIST100 Dividend Calendar Service (moved out of main_gui.py per Rule 1) ──

    def load_bist_dividends(self) -> list:
        """Reads cached app_data/bist100_temettu.json safely using UTF-8."""
        json_path = os.path.join(self.app_data_dir, "bist100_temettu.json")
        if not os.path.exists(json_path):
            return []
        try:
            with open(json_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, list) else []
        except Exception as e:
            self.logger.error(f"Error reading bist100_temettu.json: {e}")
            return []

    def fetch_bist_dividends(self, tickers: list) -> list:
        """
        Fetches announced BIST dividends from temettuhisseleri.com with bounded parallel yfinance
        fallback, computes yields using Decimal, and atomically writes app_data/bist100_temettu.json.
        """
        current_year = datetime.now().year
        existing_names = {}
        for item in self.load_bist_dividends():
            n = str(item.get("name", "") or "")
            if n and "(" in n:
                n = n.split("(")[0].strip()
            t = str(item.get("ticker", "") or "").upper()
            if t and n:
                existing_names[t] = n

        announced_dividends: dict = {}
        try:
            resp = requests.get(
                "https://temettuhisseleri.com/backend/getfuturedividends.php",
                headers={"User-Agent": "Mozilla/5.0"},
                timeout=10,
            )
            if resp.status_code == 200:
                for item in resp.json():
                    if not isinstance(item, dict) or item.get("month") == 100:
                        continue
                    t = str(item.get("ticker", "") or "").strip().upper()
                    if t:
                        announced_dividends.setdefault(t, []).append(item)
        except Exception as e:
            self.logger.error(f"Error fetching live announced dividends: {e}")

        def _process_one(tick: str) -> list:
            local_entries = []
            clean_t = _resolve_bist_symbol(str(tick).replace(".IS", "").strip().upper())
            if not clean_t:
                return local_entries
            base_name = existing_names.get(clean_t, clean_t)
            try:
                stock = yf.Ticker(f"{clean_t}.IS")
                if clean_t in announced_dividends:
                    installments = announced_dividends[clean_t]
                    hist = stock.history(period="5d")
                    price_d = (
                        to_decimal(hist["Close"].dropna().iloc[-1], "0")
                        if (hist is not None and not hist.empty and not hist["Close"].dropna().empty)
                        else Decimal("0")
                    )
                    for idx, inst in enumerate(installments):
                        y, m, d = inst.get("year"), inst.get("month"), inst.get("day")
                        if y is None or m is None or d is None:
                            continue
                        try:
                            yi, mi, di = int(y), int(m), int(d)
                            if not (1 <= mi <= 12 and 1 <= di <= 31):
                                continue
                        except (TypeError, ValueError):
                            continue
                        amt_d = to_decimal(inst.get("perstock", 0), "0")
                        yld_d = (
                            ((amt_d / price_d) * Decimal("100")).quantize(Q2, rounding=ROUND_HALF_UP)
                            if price_d > Decimal("0")
                            else Decimal("0.00")
                        )
                        name_label = f"{base_name} ({idx + 1}. Taksit)" if len(installments) > 1 else base_name
                        local_entries.append(
                            {
                                "ticker": clean_t,
                                "name": name_label,
                                "ex_date": f"{yi}-{mi:02d}-{di:02d}",
                                "amount_tl": float(amt_d.quantize(Q2, rounding=ROUND_HALF_UP)),
                                "yield_pct": float(yld_d),
                                "status": "Açıklanan",
                            }
                        )
                    return local_entries

                divs = stock.dividends
                if divs is not None and not divs.empty:
                    latest_date = divs.index[-1]
                    if getattr(latest_date, "tzinfo", None) is not None:
                        latest_date = latest_date.tz_convert(None)
                    if latest_date.year >= current_year - 1:
                        hist = stock.history(period="5d")
                        price_d = (
                            to_decimal(hist["Close"].dropna().iloc[-1], "0")
                            if (hist is not None and not hist.empty and not hist["Close"].dropna().empty)
                            else Decimal("0")
                        )
                        amt_d = to_decimal(divs.iloc[-1], "0")
                        yld_d = (
                            ((amt_d / price_d) * Decimal("100")).quantize(Q2, rounding=ROUND_HALF_UP)
                            if price_d > Decimal("0")
                            else Decimal("0.00")
                        )
                        if latest_date.year < current_year:
                            try:
                                projected = latest_date.replace(year=current_year)
                            except ValueError:
                                projected = latest_date.replace(year=current_year, day=28)
                        else:
                            projected = latest_date
                        status_label = "Verildi" if projected < datetime.now() else "Tahmini"
                        local_entries.append(
                            {
                                "ticker": clean_t,
                                "name": base_name,
                                "ex_date": f"{projected.year}-{projected.month:02d}-{projected.day:02d}",
                                "amount_tl": float(amt_d.quantize(Q2, rounding=ROUND_HALF_UP)),
                                "yield_pct": float(yld_d),
                                "status": status_label,
                            }
                        )
            except Exception as e:
                self.logger.error(f"Dividend fetch error ({clean_t}): {e}")
            return local_entries

        results = []
        with ThreadPoolExecutor(max_workers=_MAX_WORKERS) as executor:
            for batch in executor.map(_process_one, tickers or []):
                results.extend(batch)

        json_path = os.path.join(self.app_data_dir, "bist100_temettu.json")
        atomic_write_json(json_path, results, indent=4)
        return results

    # ── Lightweight Live Quote Batch & Real-Time WebSocket Stream ──

    @staticmethod
    def _clean_live_symbols(symbols: list) -> list:
        """Deduplicates and normalizes BIST, FX (=X), and commodity (=F) symbols for live feeds."""
        out = []
        seen = set()
        for raw in symbols or []:
            s = str(raw or "").strip().upper()
            if not s:
                continue
            if "=" in s or "-" in s or "." in s:
                sym = s
            else:
                sym = normalize_ticker(s)
            if sym and sym not in seen:
                seen.add(sym)
                out.append(sym)
        return out

    def fetch_live_quotes_batch(self, symbols: list) -> dict:
        """
        Lightweight single-batch live price refresh (period=1d, interval=1m with 5d/1d fallback).
        Fetches ONLY latest prices — zero 60d history, zero dividend scraping, zero news RSS.
        Returns {symbol: {"price": float}}.
        """
        clean_syms = self._clean_live_symbols(symbols)
        if not clean_syms:
            return {}

        quotes = {}
        try:
            data = yf.download(
                clean_syms,
                period="1d",
                interval="1m",
                progress=False,
                auto_adjust=False,
                threads=True,
                timeout=8,
            )
            if data is None or data.empty or "Close" not in data:
                data = yf.download(
                    clean_syms,
                    period="5d",
                    interval="1d",
                    progress=False,
                    auto_adjust=False,
                    threads=True,
                    timeout=8,
                )
            if data is None or data.empty or "Close" not in data:
                return quotes

            close_obj = data["Close"]
            if len(clean_syms) == 1 and not hasattr(close_obj, "columns"):
                series = close_obj.dropna()
                if not series.empty and _is_finite_num(series.iloc[-1]):
                    val = float(series.iloc[-1])
                    if val > 0:
                        quotes[clean_syms[0]] = {"price": round(val, 4)}
            else:
                close_df = close_obj.ffill()
                if not close_df.empty:
                    last_row = close_df.iloc[-1]
                    for sym in clean_syms:
                        if sym in last_row and _is_finite_num(last_row[sym]):
                            val = float(last_row[sym])
                            if val > 0:
                                quotes[sym] = {"price": round(val, 4)}

            # Update short-lived in-memory quote cache prices so AI/single lookups stay fresh
            if quotes:
                now = time.monotonic()
                with self._quote_cache_lock:
                    for sym, qd in quotes.items():
                        cached = self._quote_cache.get(sym)
                        if cached and isinstance(cached[1], dict):
                            updated_base = dict(cached[1])
                            updated_base["price"] = round(float(qd["price"]), 2)
                            self._quote_cache[sym] = (max(cached[0], now + _QUOTE_TTL_SEC), updated_base)
        except Exception as e:
            self.logger.error(f"Live batch quote error: {e}")
        return quotes

    def stream_live_quotes(
        self,
        get_symbols_fn,
        stop_event: threading.Event,
        on_batch,
        on_state=None,
        coalesce_sec: float = 0.6,
    ):
        """
        Persistent real-time Yahoo Finance WebSocket push stream with:
        - Clean interruptible recv(timeout=0.5) loop (sub-second shutdown, zero tracebacks)
        - Dynamic re-subscription when user adds/removes portfolio or favorite symbols
        - 15s subscribe heartbeat keepalive
        - 600ms tick coalescing so fast FX ticks never flood the PyQt5 GUI thread
        - Exponential backoff reconnect (2s -> 30s) with state callbacks ('connecting', 'live', 'fallback')
        """
        import base64
        try:
            from google.protobuf.json_format import MessageToDict
            from websockets.sync.client import connect as ws_connect
            from yfinance.pricing_pb2 import PricingData
        except Exception as imp_err:
            self.logger.error(f"Live WebSocket dependencies unavailable: {imp_err}")
            if callable(on_state):
                on_state("fallback")
            return

        ws_url = "wss://streamer.finance.yahoo.com/?version=2"
        backoff = 2.0

        while not stop_event.is_set():
            syms = self._clean_live_symbols(get_symbols_fn() if callable(get_symbols_fn) else [])
            if not syms:
                stop_event.wait(1.0)
                continue

            if callable(on_state):
                on_state("connecting")

            ws = None
            try:
                ws = ws_connect(ws_url, open_timeout=8, close_timeout=2)
                subscribed = set(syms)
                ws.send(json.dumps({"subscribe": sorted(subscribed)}))
                last_heartbeat = time.monotonic()
                last_flush = time.monotonic()
                pending_batch = {}
                backoff = 2.0

                if callable(on_state):
                    on_state("live")

                while not stop_event.is_set():
                    # Check dynamic symbol additions/removals
                    desired = set(self._clean_live_symbols(get_symbols_fn() if callable(get_symbols_fn) else []))
                    added = desired - subscribed
                    removed = subscribed - desired
                    if added:
                        ws.send(json.dumps({"subscribe": sorted(added)}))
                        subscribed |= added
                    if removed:
                        ws.send(json.dumps({"unsubscribe": sorted(removed)}))
                        subscribed -= removed

                    now_m = time.monotonic()
                    if subscribed and (now_m - last_heartbeat) >= 15.0:
                        ws.send(json.dumps({"subscribe": sorted(subscribed)}))
                        last_heartbeat = now_m

                    try:
                        raw_msg = ws.recv(timeout=0.5)
                    except TimeoutError:
                        raw_msg = None

                    if raw_msg:
                        try:
                            payload = json.loads(raw_msg)
                            b64 = payload.get("message", "")
                            if b64:
                                pd_msg = PricingData()
                                pd_msg.ParseFromString(base64.b64decode(b64))
                                decoded = MessageToDict(pd_msg, preserving_proto_field_name=True)
                                sym_id = str(decoded.get("id", "") or "").strip().upper()
                                price_v = decoded.get("price")
                                if sym_id and _is_finite_num(price_v) and float(price_v) > 0:
                                    entry = {"price": round(float(price_v), 4)}
                                    chg_pct = decoded.get("change_percent")
                                    if _is_finite_num(chg_pct):
                                        entry["change_percent"] = round(float(chg_pct), 4)
                                    pending_batch[sym_id] = entry
                        except Exception:
                            pass

                    now_m = time.monotonic()
                    if pending_batch and (now_m - last_flush) >= coalesce_sec:
                        batch_copy = dict(pending_batch)
                        pending_batch.clear()
                        last_flush = now_m
                        if callable(on_batch) and not stop_event.is_set():
                            on_batch(batch_copy)

                # Flush any final pending tick if not stopping
                if pending_batch and callable(on_batch) and not stop_event.is_set():
                    on_batch(dict(pending_batch))
            except Exception as ws_err:
                if not stop_event.is_set():
                    self.logger.error(f"Live WebSocket stream interrupted: {ws_err}")
                    if callable(on_state):
                        on_state("fallback")
            finally:
                if ws is not None:
                    try:
                        ws.close()
                    except Exception:
                        pass

            if stop_event.is_set():
                break
            stop_event.wait(backoff)
            backoff = min(30.0, backoff * 2.0)


