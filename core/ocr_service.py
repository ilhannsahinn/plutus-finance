# -*- coding: utf-8 -*-
"""
AI Vision OCR service for extracting BIST stocks and FX/precious metal holdings from
Turkish brokerage & portfolio screenshots with strict Zero-Hallucination rules and Decimal math.
"""
import base64
from decimal import Decimal, ROUND_HALF_UP
import json
import mimetypes
import os
import re

from core.paths import get_logger
from core.portfolio_math import Q2, Q4, normalize_asset_name, parse_tr_decimal

_MAX_IMAGE_BYTES = 10 * 1024 * 1024  # 10 MB


class PortfolioOCRService:
    """Extracts and sanitizes structured holdings from brokerage screenshots via GeminiClient."""

    def __init__(self, ai_client):
        self.ai = ai_client
        self.logger = get_logger("plutus.ocr")

    @staticmethod
    def extract_json_object(raw_text: str):
        """Extracts a JSON object from LLM output, safely handling code fences and balanced braces."""
        if not raw_text:
            return None
        cleaned = raw_text.strip()
        # Strip outer markdown fence if the entire reply is fenced
        if cleaned.startswith("```"):
            first_nl = cleaned.find("\n")
            if first_nl != -1:
                cleaned = cleaned[first_nl + 1 :]
            if cleaned.rstrip().endswith("```"):
                cleaned = cleaned.rstrip()[:-3].strip()

        decoder = json.JSONDecoder()
        idx = 0
        while True:
            pos = cleaned.find("{", idx)
            if pos == -1:
                break
            try:
                obj, _ = decoder.raw_decode(cleaned, pos)
                if isinstance(obj, dict):
                    return obj
            except Exception:
                pass
            idx = pos + 1

        try:
            obj = json.loads(cleaned)
            return obj if isinstance(obj, dict) else None
        except Exception:
            return None

    @staticmethod
    def derive_unit_cost_decimal(st: dict, lot_int: int) -> Decimal:
        """
        Determines exact unit avg_cost in pure Decimal:
        1. Explicit avg_cost when directly visible on screenshot.
        2. Exact bank-screen derivation: (total_value - profit_loss) / lot.
        3. Fallback from last_price & profit_loss: last_price - (profit_loss / lot).
        4. Fallback from last_price & profit_loss_pct: last_price / (1 + pct / 100).
        """
        lot_d = Decimal(str(lot_int))
        if lot_d <= Decimal("0"):
            return Decimal("0")

        explicit_cost = parse_tr_decimal(st.get("avg_cost", 0), is_integer_lot=False)
        if explicit_cost > Decimal("0"):
            return explicit_cost.quantize(Q2, rounding=ROUND_HALF_UP)

        total_val = parse_tr_decimal(st.get("total_value", 0), is_integer_lot=False)
        last_price = parse_tr_decimal(st.get("last_price", 0), is_integer_lot=False)
        has_pl = st.get("profit_loss") not in (None, "", "null")
        pl_val = parse_tr_decimal(st.get("profit_loss", 0), is_integer_lot=False) if has_pl else None

        if total_val > Decimal("0") and pl_val is not None:
            total_cost = total_val - pl_val
            if total_cost > Decimal("0"):
                return (total_cost / lot_d).quantize(Q2, rounding=ROUND_HALF_UP)

        if last_price > Decimal("0") and pl_val is not None:
            unit_cost = last_price - (pl_val / lot_d)
            if unit_cost > Decimal("0"):
                return unit_cost.quantize(Q2, rounding=ROUND_HALF_UP)

        has_pct = st.get("profit_loss_pct") not in (None, "", "null")
        if last_price > Decimal("0") and has_pct:
            pct_val = parse_tr_decimal(st.get("profit_loss_pct", 0), is_integer_lot=False)
            denom = Decimal("1") + (pct_val / Decimal("100"))
            if denom > Decimal("0"):
                return (last_price / denom).quantize(Q2, rounding=ROUND_HALF_UP)

        return Decimal("0")

    def parse_portfolio_from_image(self, image_path: str, api_key: str) -> dict:
        """Parses BIST stocks and FX/precious-metal assets from an image with Decimal sanitization."""
        if not api_key or api_key.strip() == "YOUR_TOKEN":
            return {"status": "error", "message": "Plutus AI (Gemini) API anahtarı ayarlanmamış."}
        if not image_path or not os.path.exists(image_path):
            return {"status": "error", "message": "Görsel dosyası bulunamadı."}

        try:
            if os.path.getsize(image_path) > _MAX_IMAGE_BYTES:
                return {"status": "error", "message": "Görsel boyutu 10 MB sınırını aşıyor."}

            mime_type, _ = mimetypes.guess_type(image_path)
            if not mime_type or not mime_type.startswith("image/"):
                mime_type = "image/png"

            with open(image_path, "rb") as img_f:
                encoded_img = base64.b64encode(img_f.read()).decode("utf-8")

            prompt = (
                "You are a precision financial OCR parser for Turkish brokerage and portfolio screenshots "
                "(Midas, İşCep, Garanti BBVA, Ziraat Yatırım, Yapı Kredi, Akbank, Foreks, Excel, etc.).\n"
                "STRICT ZERO-HALLUCINATION RULES:\n"
                "1. Extract ONLY stocks and FX/precious-metal assets that are CLEARLY VISIBLE in the image.\n"
                "2. NEVER invent, guess, or hallucinate tickers, lots, or costs that are not shown.\n"
                "3. For BIST stocks: return the clean uppercase BIST ticker WITHOUT '.IS' (e.g. 'THYAO', 'ASELS', 'TUPRS').\n"
                "4. For 'lot': return the integer share count / adet. Parse Turkish thousands dots correctly (e.g., '1.250' lot = 1250).\n"
                "5. For 'avg_cost': return the average purchase cost per share in TL ONLY if explicitly shown "
                "('Maliyet', 'Ort. Maliyet', 'Alış Fiyatı', 'Birim Maliyet'). "
                "Parse Turkish decimals correctly (e.g., '284,50' = 284.50, '1.250,75' = 1250.75). "
                "DO NOT do mental division yourself when avg_cost is NOT printed (e.g. Akbank / Garanti / İşCep screens "
                "showing only 'Son fiyat', 'Toplam tutar' and '+/- Kâr/Zarar TL'): instead set avg_cost to 0 and "
                "accurately transcribe 'total_value', 'last_price', 'profit_loss' (signed +/- TL), and 'profit_loss_pct' (signed %) "
                "so Python Decimal computes the exact cost.\n"
                "6. For FX / Gold / Silver holdings, map 'name' strictly to one of: "
                "['Dolar', 'Euro', 'Gram Altın', 'Gram Gümüş', 'Çeyrek Altın', 'Yarım Altın', 'Tam Altın', 'Ata Altın', 'Cumhuriyet Altını'].\n"
                "7. Return ONLY valid JSON with no extra commentary outside the JSON object:\n"
                "{\n"
                '  "stocks": [{"ticker": "THYAO", "lot": 100, "avg_cost": 284.50, "total_value": 31200.00, "last_price": 312.00, "profit_loss": 2750.00, "profit_loss_pct": 9.67}],\n'
                '  "assets": [{"name": "Gram Altın", "quantity": 12.5}],\n'
                '  "notes": "Kısa Türkçe not (isteğe bağlı)"\n'
                "}"
            )

            payload = {
                "contents": [
                    {
                        "role": "user",
                        "parts": [
                            {"text": prompt},
                            {"inline_data": {"mime_type": mime_type, "data": encoded_img}},
                        ],
                    }
                ],
                "generationConfig": {"temperature": 0.0},
            }

            ok, reply = self.ai.generate_content(api_key, payload, timeout=30)
            if not ok:
                return {"status": "error", "message": reply}

            parsed = self.extract_json_object(reply)
            if not parsed:
                self.logger.error(f"OCR invalid JSON reply: {reply[:300]}")
                return {
                    "status": "error",
                    "message": "Görselden okunabilir tablo verisi ayrıştırılamadı. Daha net bir ekran görüntüsü deneyin.",
                }

            clean_stocks = []
            stock_index: dict = {}
            for st in parsed.get("stocks", []) or []:
                if not isinstance(st, dict):
                    continue
                raw_t = str(st.get("ticker", "")).strip().upper().replace(".IS", "")
                raw_t = re.sub(r"[^A-Z0-9]", "", raw_t)
                if not raw_t or len(raw_t) < 2 or len(raw_t) > 10:
                    continue
                lot_dec = parse_tr_decimal(st.get("lot", 0), is_integer_lot=True)
                lot_int = int(lot_dec.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
                if lot_int <= 0:
                    continue
                cost_dec = self.derive_unit_cost_decimal(st, lot_int)
                if cost_dec < Decimal("0"):
                    cost_dec = Decimal("0")
                cost_val = float(cost_dec.quantize(Q2, rounding=ROUND_HALF_UP))

                if raw_t in stock_index:
                    existing = stock_index[raw_t]
                    old_l = Decimal(str(existing["lot"]))
                    old_c = Decimal(str(existing["avg_cost"]))
                    new_l = Decimal(str(lot_int))
                    tot_l = old_l + new_l
                    if tot_l > Decimal("0"):
                        if cost_dec > Decimal("0") and old_c > Decimal("0"):
                            merged_c = ((old_l * old_c) + (new_l * cost_dec)) / tot_l
                        elif cost_dec > Decimal("0") and old_c <= Decimal("0"):
                            merged_c = cost_dec
                        else:
                            merged_c = old_c
                        existing["lot"] = int(tot_l)
                        existing["avg_cost"] = float(merged_c.quantize(Q2, rounding=ROUND_HALF_UP))
                else:
                    row_obj = {"ticker": raw_t, "lot": lot_int, "avg_cost": cost_val}
                    stock_index[raw_t] = row_obj
                    clean_stocks.append(row_obj)

            # Deduplicate repeated asset rows by summing Decimal quantities
            asset_totals: dict = {}
            for ast_item in parsed.get("assets", []) or []:
                if not isinstance(ast_item, dict):
                    continue
                canon_name = normalize_asset_name(ast_item.get("name", ""))
                if not canon_name:
                    continue
                qty_dec = parse_tr_decimal(ast_item.get("quantity", 0), is_integer_lot=False)
                if qty_dec <= Decimal("0"):
                    continue
                asset_totals[canon_name] = asset_totals.get(canon_name, Decimal("0")) + qty_dec

            clean_assets = [
                {"name": name, "quantity": float(qty.quantize(Q4, rounding=ROUND_HALF_UP))}
                for name, qty in asset_totals.items()
            ]

            return {
                "status": "success",
                "stocks": clean_stocks,
                "assets": clean_assets,
                "notes": str(parsed.get("notes", "") or "").strip(),
            }
        except Exception as e:
            self.logger.error(f"parse_portfolio_from_image exception: {e}")
            return {"status": "error", "message": f"Görsel okuma hatası: {e}"}
