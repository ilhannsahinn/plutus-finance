# -*- coding: utf-8 -*-
"""
Pure Decimal financial arithmetic, Turkish/English number parsing, ticker & asset normalization,
technical indicator math, and portfolio summary/merge calculations.
Zero I/O — 100% unit-testable. Strict compliance with AGENTS.md Rules 4, 5, and 12.
"""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import math
import re
from datetime import datetime

Q2 = Decimal("0.01")
Q4 = Decimal("0.0001")
TROY_OUNCE_GRAMS = Decimal("31.1035")

CANONICAL_ASSET_MAP = {
    "cumhuriyet altini": "Cumhuriyet Altını",
    "cumhuriyet altını": "Cumhuriyet Altını",
    "cumhuriyet": "Cumhuriyet Altını",
    "ceyrek altin": "Çeyrek Altın",
    "çeyrek altın": "Çeyrek Altın",
    "ceyrek": "Çeyrek Altın",
    "çeyrek": "Çeyrek Altın",
    "yarim altin": "Yarım Altın",
    "yarım altın": "Yarım Altın",
    "yarim": "Yarım Altın",
    "yarım": "Yarım Altın",
    "tam altin": "Tam Altın",
    "tam altın": "Tam Altın",
    "ata altin": "Ata Altın",
    "ata altın": "Ata Altın",
    "resat altin": "Reşat Altın",
    "reşat altın": "Reşat Altın",
    "gremse altin": "Gremse Altın",
    "gremse altın": "Gremse Altın",
    "gram altin": "Gram Altın",
    "gram altın": "Gram Altın",
    "gram gumus": "Gram Gümüş",
    "gram gümüş": "Gram Gümüş",
    "amerikan dolari": "Dolar",
    "amerikan doları": "Dolar",
    "ingiliz sterlini": "Sterlin",
    "isvicre frangi": "İsviçre Frangı",
    "isviçre frangı": "İsviçre Frangı",
    "sterlin": "Sterlin",
    "dolar": "Dolar",
    "usd": "Dolar",
    "euro": "Euro",
    "eur": "Euro",
    "avro": "Euro",
    "altin": "Gram Altın",
    "altın": "Gram Altın",
    "xau": "Gram Altın",
    "gumus": "Gram Gümüş",
    "gümüş": "Gram Gümüş",
    "xag": "Gram Gümüş",
}

# Pre-sorted by descending key length so specific gold coins match BEFORE generic "altin"/"altın"
_SORTED_ASSET_KEYS = sorted(CANONICAL_ASSET_MAP.keys(), key=len, reverse=True)


def _turkish_lower(text: str) -> str:
    """Turkish-safe lowercasing without Python's combining dot-above artifact (U+0307)."""
    if not text:
        return ""
    s = str(text).replace("İ", "i").replace("I", "ı")
    s = s.lower().replace("\u0307", "")
    return " ".join(s.split())


def _turkish_ascii_fold(text: str) -> str:
    """Folds Turkish diacritics to ASCII for resilient matching."""
    tr_map = str.maketrans("çğıöşü", "cgiosu")
    return _turkish_lower(text).translate(tr_map)


def to_decimal(value, default: str = "0.00") -> Decimal:
    """Safely converts a numeric value to a finite Decimal, guarding against NaN/Inf/None."""
    fallback = Decimal(default)
    if value is None:
        return fallback
    if isinstance(value, bool):
        return fallback
    if isinstance(value, Decimal):
        return value if value.is_finite() else fallback
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return fallback
        try:
            d = Decimal(str(value))
            return d if d.is_finite() else fallback
        except InvalidOperation:
            return fallback
    try:
        s = str(value).strip()
        if not s or s.lower() in ("nan", "inf", "-inf", "+inf", "infinity", "none", "n/a", "-"):
            return fallback
        d = Decimal(s)
        return d if d.is_finite() else fallback
    except (InvalidOperation, ValueError, TypeError):
        return fallback


def normalize_ticker(ticker: str) -> str:
    """Normalizes BIST and global symbols safely."""
    t = (ticker or "").strip().upper()
    if not t:
        return ""
    if t.endswith(".IS") or "=" in t or "-" in t or t.startswith("^"):
        return t
    return f"{t}.IS"


def normalize_asset_name(raw_name: str):
    """
    Maps free-form Turkish/English FX & precious metal names to canonical Plutus asset names.
    Handles Turkish 'İ'/'I' case folding and checks longer specific names before generic 'altın'.
    """
    if not raw_name:
        return None
    norm = _turkish_lower(raw_name)
    folded = _turkish_ascii_fold(raw_name)

    if norm in CANONICAL_ASSET_MAP:
        return CANONICAL_ASSET_MAP[norm]
    if folded in CANONICAL_ASSET_MAP:
        return CANONICAL_ASSET_MAP[folded]

    for key in _SORTED_ASSET_KEYS:
        if key in norm or key in folded:
            return CANONICAL_ASSET_MAP[key]
    return None


def parse_tr_decimal(value, is_integer_lot: bool = False) -> Decimal:
    """
    Parses numeric inputs in Turkish (1.250,50) or English (1,250.50) format into a finite Decimal.
    - When is_integer_lot=False: preserves 3-decimal Turkish numbers like '0,500' -> 0.500
      and '12,500' -> 12.500 (never 1000x corruption!).
    - When is_integer_lot=True: treats single '1.250' or '1,250' thousands separators as 1250.
    - Extracts numeric token safely so strings like 'THYAO - 150,50 TL' parse as +150.50.
    """
    if value is None or isinstance(value, bool):
        return Decimal("0")
    if isinstance(value, Decimal):
        return value if value.is_finite() else Decimal("0")
    if isinstance(value, (int, float)):
        return to_decimal(value, "0")

    raw = str(value).strip()
    if not raw:
        return Decimal("0")

    # Match the first numeric token with optional leading sign directly attached to digits
    match = re.search(r"(?<![A-Za-z0-9])[-+]?\d[\d.,]*|\d[\d.,]*", raw)
    if not match:
        return Decimal("0")
    s = match.group(0).strip()
    # Strip trailing punctuation like "150."
    s = s.rstrip(".,")
    if not s or s in ("-", "+", ".", ","):
        return Decimal("0")

    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            # Turkish format: 1.250,50 -> 1250.50
            s = s.replace(".", "").replace(",", ".")
        else:
            # English format: 1,250.50 -> 1250.50
            s = s.replace(",", "")
    elif "," in s:
        parts = s.split(",")
        if len(parts) > 2:
            # Multiple commas: 1,250,000 -> thousands separator
            s = s.replace(",", "")
        elif is_integer_lot and len(parts) == 2 and len(parts[1]) == 3 and parts[0].lstrip("+-") != "0":
            # Integer lot count with thousands comma: 1,250 -> 1250
            s = s.replace(",", "")
        else:
            # Standard Turkish decimal comma (including 0,500 / 12,500 / 284,75)
            s = s.replace(",", ".")
    elif "." in s:
        parts = s.split(".")
        if len(parts) > 2:
            # Multiple dots: 1.250.000 -> thousands separator
            s = s.replace(".", "")
        elif is_integer_lot and len(parts) == 2 and len(parts[1]) == 3 and parts[0].lstrip("+-") != "0":
            # Integer lot count with Turkish thousands dot: 1.250 -> 1250
            s = s.replace(".", "")

    return to_decimal(s, "0")


def compute_technical_indicators(close_series):
    """
    Computes SMA20, SMA50, and RSI(14) from a pandas Series of close prices.
    Properly handles all-gain streaks (loss == 0, gain > 0 -> RSI = 100.0) and flat streaks (-> 50.0).
    """
    ma20 = close_series.rolling(window=20, min_periods=1).mean()
    ma50 = close_series.rolling(window=50, min_periods=1).mean()

    delta = close_series.diff()
    gain = delta.where(delta > 0, 0.0).rolling(window=14, min_periods=1).mean()
    loss = (-delta.where(delta < 0, 0.0)).rolling(window=14, min_periods=1).mean()

    rsi_vals = []
    for g, l in zip(gain.tolist(), loss.tolist()):
        g_ok = g is not None and not math.isnan(g) and math.isfinite(g)
        l_ok = l is not None and not math.isnan(l) and math.isfinite(l)
        if not g_ok or not l_ok:
            rsi_vals.append(50.0)
        elif l == 0.0 and g > 0.0:
            rsi_vals.append(100.0)
        elif l == 0.0 and g == 0.0:
            rsi_vals.append(50.0)
        else:
            rs = g / l
            rsi_vals.append(100.0 - (100.0 / (1.0 + rs)))

    return ma20, ma50, rsi_vals


def compute_metals_from_spot(usd_try, ons_gold, ons_silver) -> dict:
    """
    Computes Turkish precious metal prices in TRY from spot USD/TRY and troy-ounce prices
    using exact Decimal precision with finite / positive guards.
    """
    usd_d = to_decimal(usd_try, "0")
    gold_d = to_decimal(ons_gold, "0")
    silver_d = to_decimal(ons_silver, "0")

    if usd_d <= Decimal("0"):
        return {
            "Gram Altın": 0.0,
            "Çeyrek Altın": 0.0,
            "Yarım Altın": 0.0,
            "Tam Altın": 0.0,
            "Cumhuriyet Altını": 0.0,
            "Ata Altın": 0.0,
            "Reşat Altın": 0.0,
            "Gremse Altın": 0.0,
            "22 Ayar Bilezik (Gr)": 0.0,
            "Gram Gümüş": 0.0,
            "Ons Gümüş (TL)": 0.0,
        }

    gram_gold = (gold_d / TROY_OUNCE_GRAMS) * usd_d if gold_d > Decimal("0") else Decimal("0")
    gram_silver = (silver_d / TROY_OUNCE_GRAMS) * usd_d if silver_d > Decimal("0") else Decimal("0")
    ons_silver_tl = silver_d * usd_d if silver_d > Decimal("0") else Decimal("0")

    def _r2(d: Decimal) -> float:
        return float(d.quantize(Q2, rounding=ROUND_HALF_UP))

    return {
        "Gram Altın": _r2(gram_gold),
        "Çeyrek Altın": _r2(gram_gold * Decimal("1.75")),
        "Yarım Altın": _r2(gram_gold * Decimal("3.50")),
        "Tam Altın": _r2(gram_gold * Decimal("7.00")),
        "Cumhuriyet Altını": _r2(gram_gold * Decimal("7.21")),
        "Ata Altın": _r2(gram_gold * Decimal("7.21")),
        "Reşat Altın": _r2(gram_gold * Decimal("7.20")),
        "Gremse Altın": _r2(gram_gold * Decimal("17.50")),
        "22 Ayar Bilezik (Gr)": _r2(gram_gold * Decimal("0.916")),
        "Gram Gümüş": _r2(gram_silver),
        "Ons Gümüş (TL)": _r2(ons_silver_tl),
    }


def calculate_summary_data(results: dict) -> dict:
    """
    Calculates portfolio totals, P/L, daily change, and annual dividends using pure Decimal
    without mutating caller dictionaries. Emits both GUI and reporting.py summary keys.
    """
    total_value_dec = Decimal("0.00")
    previous_total_dec = Decimal("0.00")
    total_cost_dec = Decimal("0.00")
    total_dividend_dec = Decimal("0.00")
    total_daily_pl_dec = Decimal("0.00")
    processed_stocks = []

    for raw_item in results.get("stocks", []):
        if raw_item.get("status") != "success":
            continue
        item = dict(raw_item)
        price_dec = to_decimal(item.get("price", 0))
        prev_dec = to_decimal(item.get("previous_close", item.get("price", 0)))
        if prev_dec <= Decimal("0"):
            prev_dec = price_dec
        lot_dec = to_decimal(item.get("lot", 0))
        cost_dec = to_decimal(item.get("cost", 0))
        avg_div_dec = to_decimal(item.get("avg_dividend_per_share", 0))

        current_val_dec = (price_dec * lot_dec).quantize(Q2, rounding=ROUND_HALF_UP)
        prev_val_dec = (prev_dec * lot_dec).quantize(Q2, rounding=ROUND_HALF_UP)
        position_cost_dec = (cost_dec * lot_dec).quantize(Q2, rounding=ROUND_HALF_UP)
        pl_dec = ((price_dec - cost_dec) * lot_dec).quantize(Q2, rounding=ROUND_HALF_UP)
        daily_pl_dec = ((price_dec - prev_dec) * lot_dec).quantize(Q2, rounding=ROUND_HALF_UP)
        ann_div_dec = (avg_div_dec * lot_dec).quantize(Q2, rounding=ROUND_HALF_UP)

        if position_cost_dec > Decimal("0"):
            pl_pct_dec = ((pl_dec / position_cost_dec) * Decimal("100")).quantize(Q2, rounding=ROUND_HALF_UP)
        else:
            pl_pct_dec = Decimal("0.00")

        if prev_dec > Decimal("0"):
            daily_chg_pct_dec = (((price_dec - prev_dec) / prev_dec) * Decimal("100")).quantize(
                Q2, rounding=ROUND_HALF_UP
            )
        else:
            daily_chg_pct_dec = Decimal("0.00")

        total_value_dec += current_val_dec
        previous_total_dec += prev_val_dec
        total_cost_dec += position_cost_dec
        total_dividend_dec += ann_div_dec
        total_daily_pl_dec += daily_pl_dec

        item["profit_loss"] = float(pl_dec)
        item["profit_loss_pct"] = float(pl_pct_dec)
        item["daily_pl"] = float(daily_pl_dec)
        item["daily_change_pct"] = float(daily_chg_pct_dec)
        item["total_val"] = float(current_val_dec)
        item["annual_dividend"] = float(ann_div_dec)

        processed_stocks.append(item)

    total_pl_dec = (total_value_dec - total_cost_dec).quantize(Q2, rounding=ROUND_HALF_UP)
    total_pl_pct_dec = (
        ((total_pl_dec / total_cost_dec) * Decimal("100")).quantize(Q2, rounding=ROUND_HALF_UP)
        if total_cost_dec > Decimal("0")
        else Decimal("0.00")
    )
    daily_change_dec = total_daily_pl_dec.quantize(Q2, rounding=ROUND_HALF_UP)
    daily_change_pct_dec = (
        ((daily_change_dec / previous_total_dec) * Decimal("100")).quantize(Q2, rounding=ROUND_HALF_UP)
        if previous_total_dec > Decimal("0")
        else Decimal("0.00")
    )

    return {
        "summary": {
            "total_value": float(total_value_dec.quantize(Q2, rounding=ROUND_HALF_UP)),
            "previous_total": float(previous_total_dec.quantize(Q2, rounding=ROUND_HALF_UP)),
            "total_cost": float(total_cost_dec.quantize(Q2, rounding=ROUND_HALF_UP)),
            "total_pl": float(total_pl_dec),
            "total_pl_pct": float(total_pl_pct_dec),
            "daily_pl": float(daily_change_dec),
            "daily_change": float(daily_change_dec),
            "daily_change_pct": float(daily_change_pct_dec),
            "annual_dividend": float(total_dividend_dec.quantize(Q2, rounding=ROUND_HALF_UP)),
            "timestamp": results.get("timestamp", datetime.now().strftime("%H:%M:%S")),
        },
        "details": processed_stocks,
        "favorites_details": list(results.get("favorites_data", [])),
        "market": results.get("market", {"Döviz": {}, "Madenler": {}}),
    }


_FX_SYMBOL_TO_NAME = {
    "USDTRY=X": "Dolar",
    "EURTRY=X": "Euro",
    "GBPTRY=X": "Sterlin",
    "CHFTRY=X": "İsviçre Frangı",
}


def apply_live_quotes_to_snapshot(snapshot: dict, quotes: dict, fx_spot_cache: dict = None) -> tuple:
    """
    Applies a batch of live quote ticks ({symbol: {"price": ..., "change_percent": ...}})
    onto an existing portfolio snapshot using pure Decimal arithmetic.
    Recomputes stock P/L, portfolio totals, favorites, FX rates, all 11 derived precious metals,
    and total FX/metal asset value without mutating caller dicts.
    Returns (updated_snapshot, changed_keys_set).
    """
    if not snapshot or not quotes:
        return snapshot, set()

    # Normalize quote keys while preserving FX/metal symbols (=X, =F)
    norm_quotes = {}
    for raw_sym, qdata in quotes.items():
        if not isinstance(qdata, dict):
            continue
        p_dec = to_decimal(qdata.get("price", 0), "0")
        if p_dec <= Decimal("0"):
            continue
        sym_u = str(raw_sym or "").strip().upper()
        if not sym_u:
            continue
        if sym_u in _FX_SYMBOL_TO_NAME or sym_u in ("GC=F", "SI=F") or "=" in sym_u or "-" in sym_u:
            norm_quotes[sym_u] = qdata
        else:
            nt = normalize_ticker(sym_u)
            if nt:
                norm_quotes[nt] = qdata

    if not norm_quotes:
        return snapshot, set()

    changed_keys = set()

    # ── 1. Update FX & Spot Precious Metals ──
    old_market = snapshot.get("market") or {}
    fx_map = dict(old_market.get("Döviz") or {})
    mtl_map = dict(old_market.get("Madenler") or {})

    spot = dict(fx_spot_cache) if fx_spot_cache is not None else {}
    # Seed missing spot values from existing market snapshot so partial ticks preserve metals
    for fx_sym, fx_name in _FX_SYMBOL_TO_NAME.items():
        if fx_sym not in spot:
            existing_v = to_decimal(fx_map.get(fx_name, 0), "0")
            if existing_v > Decimal("0"):
                spot[fx_sym] = existing_v
    usd_seed = spot.get("USDTRY=X", Decimal("0"))
    if "GC=F" not in spot and usd_seed > Decimal("0"):
        gram_g = to_decimal(mtl_map.get("Gram Altın", 0), "0")
        if gram_g > Decimal("0"):
            spot["GC=F"] = (gram_g * TROY_OUNCE_GRAMS) / usd_seed
    if "SI=F" not in spot and usd_seed > Decimal("0"):
        gram_s = to_decimal(mtl_map.get("Gram Gümüş", 0), "0")
        if gram_s > Decimal("0"):
            spot["SI=F"] = (gram_s * TROY_OUNCE_GRAMS) / usd_seed

    metals_dirty = False
    for fx_sym, fx_name in _FX_SYMBOL_TO_NAME.items():
        if fx_sym in norm_quotes:
            new_rate = to_decimal(norm_quotes[fx_sym]["price"], "0")
            if new_rate > Decimal("0"):
                new_q4 = float(new_rate.quantize(Q4, rounding=ROUND_HALF_UP))
                old_v = fx_map.get(fx_name)
                spot[fx_sym] = new_rate
                if old_v is None or abs(float(old_v) - new_q4) > 1e-6:
                    fx_map[fx_name] = new_q4
                    changed_keys.add(fx_name)
                    if fx_sym == "USDTRY=X":
                        metals_dirty = True

    for metal_sym in ("GC=F", "SI=F"):
        if metal_sym in norm_quotes:
            new_spot = to_decimal(norm_quotes[metal_sym]["price"], "0")
            if new_spot > Decimal("0"):
                old_spot = spot.get(metal_sym, Decimal("0"))
                if abs(new_spot - old_spot) > Decimal("0.0001"):
                    spot[metal_sym] = new_spot
                    metals_dirty = True

    if fx_spot_cache is not None:
        fx_spot_cache.clear()
        fx_spot_cache.update(spot)

    if metals_dirty:
        usd_d = spot.get("USDTRY=X", Decimal("0"))
        gold_d = spot.get("GC=F", Decimal("0"))
        silver_d = spot.get("SI=F", Decimal("0"))
        if usd_d > Decimal("0") and (gold_d > Decimal("0") or silver_d > Decimal("0")):
            recomputed_metals = compute_metals_from_spot(usd_d, gold_d, silver_d)
            for m_name, m_val in recomputed_metals.items():
                if m_val > 0:
                    old_mv = mtl_map.get(m_name)
                    if old_mv is None or abs(float(old_mv) - m_val) > 1e-4:
                        mtl_map[m_name] = m_val
                        changed_keys.add(m_name)

    # ── 2. Update Portfolio Stocks & Recalculate Summary via Pure Decimal ──
    total_value_dec = Decimal("0.00")
    previous_total_dec = Decimal("0.00")
    total_cost_dec = Decimal("0.00")
    total_dividend_dec = Decimal("0.00")
    total_daily_pl_dec = Decimal("0.00")
    new_details = []

    for raw_item in snapshot.get("details") or []:
        item = dict(raw_item)
        raw_t = str(item.get("ticker", ""))
        nt = normalize_ticker(raw_t)
        old_price_d = to_decimal(item.get("price", 0), "0")
        price_d = old_price_d
        prev_d = to_decimal(item.get("previous_close", old_price_d), "0")

        if nt and nt in norm_quotes:
            qinfo = norm_quotes[nt]
            cand_d = to_decimal(qinfo.get("price", 0), "0")
            if cand_d > Decimal("0"):
                price_d = cand_d.quantize(Q2, rounding=ROUND_HALF_UP)
                if price_d != old_price_d.quantize(Q2, rounding=ROUND_HALF_UP):
                    changed_keys.add(nt)
                    changed_keys.add(raw_t)
                # Guard missing previous_close using WS change_percent when available
                if prev_d <= Decimal("0") and qinfo.get("change_percent") is not None:
                    chg_p = to_decimal(qinfo.get("change_percent"), "0")
                    denom = Decimal("1") + (chg_p / Decimal("100"))
                    if denom > Decimal("0"):
                        prev_d = (price_d / denom).quantize(Q2, rounding=ROUND_HALF_UP)

        if prev_d <= Decimal("0"):
            prev_d = price_d

        lot_d = to_decimal(item.get("lot", 0), "0")
        cost_d = to_decimal(item.get("cost", 0), "0")
        avg_div_d = to_decimal(item.get("avg_dividend_per_share", 0), "0")

        current_val_d = (price_d * lot_d).quantize(Q2, rounding=ROUND_HALF_UP)
        prev_val_d = (prev_d * lot_d).quantize(Q2, rounding=ROUND_HALF_UP)
        pos_cost_d = (cost_d * lot_d).quantize(Q2, rounding=ROUND_HALF_UP)
        pl_d = ((price_d - cost_d) * lot_d).quantize(Q2, rounding=ROUND_HALF_UP)
        daily_pl_d = ((price_d - prev_d) * lot_d).quantize(Q2, rounding=ROUND_HALF_UP)
        ann_div_d = (avg_div_d * lot_d).quantize(Q2, rounding=ROUND_HALF_UP)

        pl_pct_d = ((pl_d / pos_cost_d) * Decimal("100")).quantize(Q2, rounding=ROUND_HALF_UP) if pos_cost_d > Decimal("0") else Decimal("0.00")
        daily_chg_pct_d = (((price_d - prev_d) / prev_d) * Decimal("100")).quantize(Q2, rounding=ROUND_HALF_UP) if prev_d > Decimal("0") else Decimal("0.00")

        total_value_dec += current_val_d
        previous_total_dec += prev_val_d
        total_cost_dec += pos_cost_d
        total_dividend_dec += ann_div_d
        total_daily_pl_dec += daily_pl_d

        item["price"] = float(price_d)
        item["previous_close"] = float(prev_d)
        item["total_val"] = float(current_val_d)
        item["profit_loss"] = float(pl_d)
        item["profit_loss_pct"] = float(pl_pct_d)
        item["daily_pl"] = float(daily_pl_d)
        item["daily_change_pct"] = float(daily_chg_pct_d)
        item["annual_dividend"] = float(ann_div_d)
        new_details.append(item)

    # ── 3. Update Favorites Quotes ──
    new_favs = []
    for raw_fav in snapshot.get("favorites_details") or []:
        fav = dict(raw_fav)
        raw_t = str(fav.get("ticker", ""))
        nt = normalize_ticker(raw_t)
        if nt and nt in norm_quotes:
            cand_d = to_decimal(norm_quotes[nt].get("price", 0), "0")
            if cand_d > Decimal("0"):
                new_p = cand_d.quantize(Q2, rounding=ROUND_HALF_UP)
                old_p = to_decimal(fav.get("price", 0), "0").quantize(Q2, rounding=ROUND_HALF_UP)
                if new_p != old_p:
                    changed_keys.add(nt)
                    changed_keys.add(raw_t)
                fav["price"] = float(new_p)
        new_favs.append(fav)

    # ── 4. Recompute Total FX/Metal User Assets ──
    user_assets = snapshot.get("user_assets") or {}
    total_assets_dec = Decimal("0.00")
    for a_name, a_qty in user_assets.items():
        unit_d = to_decimal(fx_map.get(a_name, mtl_map.get(a_name, 0)), "0")
        total_assets_dec += to_decimal(a_qty, "0") * unit_d

    total_pl_dec = (total_value_dec - total_cost_dec).quantize(Q2, rounding=ROUND_HALF_UP)
    total_pl_pct_dec = (
        ((total_pl_dec / total_cost_dec) * Decimal("100")).quantize(Q2, rounding=ROUND_HALF_UP)
        if total_cost_dec > Decimal("0")
        else Decimal("0.00")
    )
    daily_change_dec = total_daily_pl_dec.quantize(Q2, rounding=ROUND_HALF_UP)
    daily_change_pct_dec = (
        ((daily_change_dec / previous_total_dec) * Decimal("100")).quantize(Q2, rounding=ROUND_HALF_UP)
        if previous_total_dec > Decimal("0")
        else Decimal("0.00")
    )

    updated = dict(snapshot)
    updated["details"] = new_details
    updated["favorites_details"] = new_favs
    updated["market"] = {"Döviz": fx_map, "Madenler": mtl_map}
    updated["total_assets_tl"] = float(total_assets_dec.quantize(Q2, rounding=ROUND_HALF_UP))
    updated["summary"] = {
        **(snapshot.get("summary") or {}),
        "total_value": float(total_value_dec.quantize(Q2, rounding=ROUND_HALF_UP)),
        "previous_total": float(previous_total_dec.quantize(Q2, rounding=ROUND_HALF_UP)),
        "total_cost": float(total_cost_dec.quantize(Q2, rounding=ROUND_HALF_UP)),
        "total_pl": float(total_pl_dec),
        "total_pl_pct": float(total_pl_pct_dec),
        "daily_pl": float(daily_change_dec),
        "daily_change": float(daily_change_dec),
        "daily_change_pct": float(daily_change_pct_dec),
        "annual_dividend": float(total_dividend_dec.quantize(Q2, rounding=ROUND_HALF_UP)),
        "timestamp": datetime.now().strftime("%H:%M:%S"),
    }
    return updated, changed_keys


def merge_portfolio_entries(
    existing_portfolio: dict,
    existing_assets: dict,
    imported_stocks: list,
    imported_assets: list,
    mode: str = "replace",
):
    """
    Merges or replaces portfolio stocks and FX/metal assets using exact Decimal math.
    Normalizes existing keys to avoid THYAO vs THYAO.IS duplicates and guards against 0-cost dilution.
    """
    # Normalize existing portfolio keys without losing metadata
    updated_port: dict = {}
    for k, v in (existing_portfolio or {}).items():
        norm_k = normalize_ticker(k)
        if not norm_k:
            continue
        entry = dict(v) if isinstance(v, dict) else {}
        if norm_k in updated_port:
            # Combine duplicate legacy keys safely
            old_l = to_decimal(updated_port[norm_k].get("lot", 0), "0")
            old_c = to_decimal(
                updated_port[norm_k]["avg_cost"]
                if "avg_cost" in updated_port[norm_k]
                else updated_port[norm_k].get("cost", 0),
                "0",
            )
            add_l = to_decimal(entry.get("lot", 0), "0")
            add_c = to_decimal(entry["avg_cost"] if "avg_cost" in entry else entry.get("cost", 0), "0")
            tot_l = old_l + add_l
            if tot_l > Decimal("0"):
                avg_c = ((old_l * old_c) + (add_l * add_c)) / tot_l
                updated_port[norm_k]["lot"] = int(tot_l.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
                updated_port[norm_k]["avg_cost"] = float(avg_c.quantize(Q2, rounding=ROUND_HALF_UP))
        else:
            updated_port[norm_k] = entry

    updated_assets = dict(existing_assets or {})
    stats = {"stocks_added": 0, "stocks_updated": 0, "assets_added": 0, "assets_updated": 0}

    for st in imported_stocks or []:
        raw_t = str(st.get("ticker", "")).strip().upper()
        if not raw_t:
            continue
        full_ticker = normalize_ticker(raw_t)
        lot_dec = parse_tr_decimal(st.get("lot", 0), is_integer_lot=True)
        lot_int = int(lot_dec.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        cost_dec = parse_tr_decimal(st.get("avg_cost", 0), is_integer_lot=False)
        if lot_int <= 0:
            continue
        if cost_dec < Decimal("0"):
            cost_dec = Decimal("0")

        if full_ticker in updated_port:
            old = dict(updated_port[full_ticker])
            old_lot = to_decimal(old.get("lot", 0), "0")
            raw_old_cost = old["avg_cost"] if "avg_cost" in old else old.get("cost", 0)
            old_cost = to_decimal(raw_old_cost, "0")

            if mode == "merge":
                new_lot = Decimal(str(lot_int))
                tot_lot = old_lot + new_lot
                if tot_lot > Decimal("0"):
                    if cost_dec > Decimal("0") and old_cost > Decimal("0"):
                        weighted_avg = ((old_lot * old_cost) + (new_lot * cost_dec)) / tot_lot
                    elif cost_dec > Decimal("0") and old_cost <= Decimal("0"):
                        weighted_avg = cost_dec
                    else:
                        weighted_avg = old_cost
                    old["lot"] = int(tot_lot.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
                    old["avg_cost"] = float(weighted_avg.quantize(Q2, rounding=ROUND_HALF_UP))
            else:
                final_cost = cost_dec if cost_dec > Decimal("0") else old_cost
                old["lot"] = lot_int
                old["avg_cost"] = float(final_cost.quantize(Q2, rounding=ROUND_HALF_UP))
            updated_port[full_ticker] = old
            stats["stocks_updated"] += 1
        else:
            updated_port[full_ticker] = {
                "lot": lot_int,
                "avg_cost": float(cost_dec.quantize(Q2, rounding=ROUND_HALF_UP)),
            }
            stats["stocks_added"] += 1

    # Aggregate duplicate asset names in the incoming batch before applying replace/merge
    aggregated_assets: dict = {}
    for ast_item in imported_assets or []:
        canon_name = normalize_asset_name(ast_item.get("name", ""))
        if not canon_name:
            continue
        qty_dec = parse_tr_decimal(ast_item.get("quantity", 0), is_integer_lot=False)
        if qty_dec <= Decimal("0"):
            continue
        aggregated_assets[canon_name] = aggregated_assets.get(canon_name, Decimal("0")) + qty_dec

    for canon_name, qty_dec in aggregated_assets.items():
        if canon_name in updated_assets:
            if mode == "merge":
                old_qty = to_decimal(updated_assets[canon_name], "0")
                final_qty = (old_qty + qty_dec).quantize(Q4, rounding=ROUND_HALF_UP)
            else:
                final_qty = qty_dec.quantize(Q4, rounding=ROUND_HALF_UP)
            updated_assets[canon_name] = float(final_qty)
            stats["assets_updated"] += 1
        else:
            updated_assets[canon_name] = float(qty_dec.quantize(Q4, rounding=ROUND_HALF_UP))
            stats["assets_added"] += 1

    return updated_port, updated_assets, stats

