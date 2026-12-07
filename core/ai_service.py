# -*- coding: utf-8 -*-
"""
Shared Gemini REST client with x-goog-api-key header auth (never leaks secrets in URLs),
TTL model discovery cache, bounded fallback attempts, Zero-Hallucination prompts, and Turkish errors.
Strict compliance with AGENTS.md Rules 7, 8, and 13.
"""
import base64
import hashlib
import mimetypes
import os
import threading
import time
import requests

from core.paths import get_logger

_MODEL_CACHE_LOCK = threading.Lock()
_MODEL_CACHE: dict = {}  # key_hash -> (expires_at, [model_names])
_MODEL_CACHE_TTL_SEC = 1800  # 30 minutes
_MAX_IMAGE_BYTES = 10 * 1024 * 1024  # 10 MB safety cap

_PREFERRED_MODELS = [
    "models/gemini-2.5-flash",
    "models/gemini-2.0-flash",
    "models/gemini-1.5-flash",
    "models/gemini-1.5-pro",
]


class GeminiClient:
    """Thread-safe Gemini REST API client shared by stock analysis, chat, and OCR."""

    BASE_URL = "https://generativelanguage.googleapis.com/v1beta"

    def __init__(self):
        self.logger = get_logger("plutus.ai")

    @staticmethod
    def _is_valid_key(api_key: str) -> bool:
        k = (api_key or "").strip()
        return bool(k) and k != "YOUR_TOKEN"

    def _discover_models(self, api_key: str) -> tuple:
        """
        Returns (models_list, auth_error_or_none) using a 30-minute TTL cache keyed by key SHA-256.
        Uses x-goog-api-key header so secrets never appear in URLs or tracebacks.
        """
        key_hash = hashlib.sha256(api_key.encode("utf-8")).hexdigest()
        now = time.monotonic()
        with _MODEL_CACHE_LOCK:
            cached = _MODEL_CACHE.get(key_hash)
            if cached and cached[0] > now:
                return list(cached[1]), None

        dynamic_models = []
        try:
            resp = requests.get(
                f"{self.BASE_URL}/models",
                headers={"x-goog-api-key": api_key},
                timeout=10,
            )
            if resp.status_code == 200:
                for m in resp.json().get("models", []):
                    name = m.get("name", "")
                    methods = m.get("supportedGenerationMethods", [])
                    lname = name.lower()
                    if (
                        "generateContent" in methods
                        and "gemini" in lname
                        and "embedding" not in lname
                        and "vision" not in lname
                    ):
                        dynamic_models.append(name)
            elif resp.status_code in (400, 401):
                return [], (
                    "Geçersiz Gemini API Anahtarı.\n\n"
                    "Yeni anahtar almak için:\n"
                    "1. https://aistudio.google.com/app/apikey adresine gidin\n"
                    "2. 'Create API key' ile anahtar oluşturun\n"
                    "3. Uygulamadaki Plutus AI ayarlarından kaydedin."
                )
            elif resp.status_code == 403:
                return [], "API anahtarınızın bu servise erişim yetkisi yok (HTTP 403)."
            elif resp.status_code == 429:
                return [], "Gemini API istek limiti (HTTP 429) aşıldı. Lütfen biraz bekleyip tekrar deneyin."
        except requests.RequestException as e:
            self.logger.error(f"ListModels request error: {e}")

        ordered = []
        for pm in _PREFERRED_MODELS:
            if pm in dynamic_models or not dynamic_models:
                ordered.append(pm)
        for dm in dynamic_models:
            if dm not in ordered:
                ordered.append(dm)

        result_models = ordered[:4] if ordered else list(_PREFERRED_MODELS)
        if dynamic_models:
            with _MODEL_CACHE_LOCK:
                _MODEL_CACHE[key_hash] = (now + _MODEL_CACHE_TTL_SEC, list(result_models))
        return result_models, None

    @staticmethod
    def _extract_candidate_text(rjson: dict):
        """Safely extracts text from Gemini generateContent JSON response."""
        candidates = rjson.get("candidates") or []
        if not candidates or not isinstance(candidates[0], dict):
            return None
        content = candidates[0].get("content") or {}
        parts = content.get("parts") or []
        texts = [p.get("text", "") for p in parts if isinstance(p, dict) and p.get("text")]
        return "\n".join(texts).strip() if texts else None

    @staticmethod
    def _order_models_for_tier(models: list, model_tier: str = "flash") -> list:
        base = list(models or _PREFERRED_MODELS)
        if (model_tier or "flash").lower() == "pro":
            pro_first = [m for m in base if "pro" in m.lower()]
            rest = [m for m in base if m not in pro_first]
            if not pro_first:
                pro_first = ["models/gemini-2.5-pro", "models/gemini-1.5-pro"]
            return (pro_first + rest)[:4]
        return base[:4]

    def test_connection(self, api_key: str) -> tuple:
        """
        Performs a live Gemini ListModels check (bypassing TTL cache) to verify the API key
        and return (ok: bool, active_model_or_turkish_error: str).
        """
        clean = (api_key or "").strip()
        if not self._is_valid_key(clean):
            return False, "Geçerli bir Gemini API anahtarı girilmedi."
        try:
            resp = requests.get(
                f"{self.BASE_URL}/models",
                headers={"x-goog-api-key": clean},
                timeout=10,
            )
            if resp.status_code == 200:
                avail = []
                for m in resp.json().get("models", []):
                    name = m.get("name", "")
                    methods = m.get("supportedGenerationMethods", [])
                    lname = name.lower()
                    if (
                        "generateContent" in methods
                        and "gemini" in lname
                        and "embedding" not in lname
                        and "vision" not in lname
                    ):
                        avail.append(name)
                ordered = []
                for pm in _PREFERRED_MODELS:
                    if pm in avail:
                        ordered.append(pm)
                for dm in avail:
                    if dm not in ordered:
                        ordered.append(dm)
                final_models = ordered[:4] if ordered else list(_PREFERRED_MODELS)
                key_hash = hashlib.sha256(clean.encode("utf-8")).hexdigest()
                with _MODEL_CACHE_LOCK:
                    _MODEL_CACHE[key_hash] = (time.monotonic() + _MODEL_CACHE_TTL_SEC, list(final_models))
                active_short = final_models[0].replace("models/", "") if final_models else "gemini-2.5-flash"
                return True, active_short
            if resp.status_code in (400, 401):
                return False, "Geçersiz Gemini API Anahtarı (HTTP 400/401)."
            if resp.status_code == 403:
                return False, "API anahtarının bu servise erişim yetkisi yok (HTTP 403)."
            if resp.status_code == 429:
                return False, "Gemini API istek limiti dolu (HTTP 429). Anahtar geçerli, lütfen biraz bekleyin."
            return False, f"Gemini sunucu yanıtı: HTTP {resp.status_code}"
        except requests.Timeout:
            return False, "Gemini sunucusuna bağlanırken zaman aşımı oluştu."
        except requests.RequestException as e:
            self.logger.error(f"test_connection error: {type(e).__name__}")
            return False, "İnternet bağlantısı kurulamadı. Lütfen ağ bağlantınızı kontrol edin."

    def generate_content(self, api_key: str, payload: dict, timeout: int = 25, model_tier: str = "flash") -> tuple:
        """
        Executes generateContent with bounded model fallback, header auth, and short-circuit on 401/403/429.
        Returns (success: bool, text_or_turkish_error: str).
        """
        if not self._is_valid_key(api_key):
            return False, "Plutus AI (Gemini) API anahtarı ayarlanmamış."

        models, auth_err = self._discover_models(api_key.strip())
        if auth_err:
            return False, auth_err

        candidate_models = self._order_models_for_tier(models, model_tier=model_tier)
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": api_key.strip(),
        }
        last_error = ""
        for model_path in candidate_models:
            try:
                resp = requests.post(
                    f"{self.BASE_URL}/{model_path}:generateContent",
                    headers=headers,
                    json=payload,
                    timeout=timeout,
                )
                if resp.status_code == 200:
                    rjson = resp.json()
                    text = self._extract_candidate_text(rjson)
                    if text:
                        return True, text
                    last_error = f"İçerik filtresi / boş yanıt ({model_path})"
                    continue
                if resp.status_code == 401:
                    return False, "Geçersiz Gemini API Anahtarı. Lütfen anahtarınızı kontrol edin."
                if resp.status_code == 400:
                    body = resp.text or ""
                    if "API_KEY_INVALID" in body or "API key not valid" in body:
                        return False, "Geçersiz Gemini API Anahtarı. Lütfen anahtarınızı kontrol edin."
                    last_error = f"HTTP 400 ({model_path})"
                    continue
                if resp.status_code == 403:
                    return False, "Gemini API erişim yetkisi reddedildi (HTTP 403)."
                if resp.status_code == 429:
                    return False, "Gemini API hız limiti (HTTP 429) doldu. Lütfen biraz sonra tekrar deneyin."
                last_error = f"HTTP {resp.status_code} ({model_path})"
            except requests.Timeout:
                last_error = f"Zaman aşımı ({model_path})"
            except requests.RequestException as ex:
                self.logger.error(f"Gemini request error ({model_path}): {type(ex).__name__}")
                last_error = f"Bağlantı hatası ({model_path})"

        self.logger.error(f"All Gemini models failed: {last_error}")
        return False, f"Yapay zeka modellerinden yanıt alınamadı ({last_error}). Lütfen internet bağlantınızı ve API anahtarınızı kontrol edin."

    @staticmethod
    def _perspective_instruction_tr(perspective: str) -> str:
        p = (perspective or "balanced").lower()
        if p == "dividend":
            return "Analiz Odağı: Uzun vadeli yatırım, temettü verimi sürdürülebilirliği ve nakit akışı disiplini."
        if p == "technical":
            return "Analiz Odağı: Kısa-orta vadeli teknik momentum, RSI(14) ve MA20 konumlanması."
        return "Analiz Odağı: Teknik göstergeler, temettü verimi ve risk dengesini bir arada gözeten dengeli bakış."

    def get_stock_recommendation(
        self,
        ticker: str,
        ticker_data: dict,
        news: list,
        api_key: str,
        model_tier: str = "flash",
        perspective: str = "balanced",
    ) -> str:
        """Produces a 5-line structured Turkish technical & news analysis strictly grounded in provided data."""
        if not self._is_valid_key(api_key):
            return "API anahtarı eksik. Lütfen Plutus AI ayarlarından Gemini API anahtarınızı girin."
        if not ticker_data or ticker_data.get("status") != "success":
            return f"{ticker} için güncel piyasa verisi çekilemediği için analiz oluşturulamadı."

        price = ticker_data.get("price")
        ma20 = ticker_data.get("ma20")
        rsi = ticker_data.get("rsi")
        yld = ticker_data.get("yield")
        price_str = f"{price:.2f} TL" if isinstance(price, (int, float)) else "N/A"
        ma20_str = f"{ma20:.2f} TL" if isinstance(ma20, (int, float)) else "N/A"
        rsi_str = f"{rsi:.2f}" if isinstance(rsi, (int, float)) else "N/A"
        yld_str = f"%{yld:.2f}" if isinstance(yld, (int, float)) else "N/A"
        news_txt = ", ".join([str(n.get("title", "")) for n in (news or [])[:3] if n.get("title")]) or "Güncel haber bulunamadı."
        focus_line = self._perspective_instruction_tr(perspective)

        prompt = (
            f"Sen deneyimli ve net bir Türk borsa analistisin.\n"
            f"KESİN SIFIR HALÜSİNASYON KURALI: Yalnızca aşağıda verilen gerçek verileri kullan. "
            f"Asla hayali hedef fiyat, temettü tarihi veya veride olmayan finansal oran uydurma.\n"
            f"{focus_line}\n\n"
            f"Hisse: {ticker}\n"
            f"Veriler: Fiyat={price_str} | MA20={ma20_str} | RSI={rsi_str} | 5Y Ort. Temettü Verimi={yld_str}\n"
            f"Son Haberler: {news_txt}\n\n"
            f"TAM OLARAK şu 5 satırlık formata uy (başlık kelimelerini değiştirme):\n"
            f"📊 TEKNİK: [RSI ve MA20 yorumu - 1-2 cümle]\n"
            f"📰 HABERLER: [haberlerin etkisi, yoksa 'Nötr' - 1 cümle]\n"
            f"📈 GÖRÜNÜM: [1-4 haftalık teknik görünüm - 1 cümle]\n"
            f"🎯 KARAR: AL / TUT / SAT — [tek cümlelik gerekçe]\n"
            f"⚠️ RİSK: [en önemli 1-2 risk - 1 cümle]\n\n"
            f"Tamamen Türkçe yaz."
        )
        payload = {"contents": [{"parts": [{"text": prompt}]}]}
        ok, text = self.generate_content(api_key, payload, timeout=25, model_tier=model_tier)
        return text if ok else f"Analiz oluşturulamadı:\n{text}"

    def ask_assistant(
        self,
        user_message: str,
        api_key: str,
        image_path: str = None,
        portfolio_context: str = None,
        model_tier: str = "flash",
        perspective: str = "balanced",
    ) -> str:
        """Conversational Plutus AI assistant enforcing Zero-Hallucination & image size safety."""
        if not self._is_valid_key(api_key):
            return "Lütfen Plutus AI API anahtarınızı girin."

        ctx_block = ""
        if portfolio_context:
            ctx_block = (
                f"\n\n[REAL-TIME USER PORTFOLIO & MARKET DATA FROM FINANCE_ENGINE]:\n"
                f"{portfolio_context}\n"
                f"[END OF REAL-TIME DATA]\n"
            )
        focus_line = self._perspective_instruction_tr(perspective)
        system_prompt = (
            "Your name is Plutus. You are an institutional financial AI assistant specializing in Borsa Istanbul (BIST), "
            "forex, precious metals (Gold/Silver), equities, and portfolio risk management. "
            "STRICT ZERO-HALLUCINATION POLICY: Rely ONLY on the real portfolio, cost basis, P/L, dividend, "
            "and market data provided in the context block or user message. NEVER fabricate stock prices, price targets, "
            "ex-dividend dates, or financial ratios. If live data for a requested symbol is not in the context, "
            "explicitly state in Turkish that live data for that symbol is not currently loaded rather than guessing. "
            "If the user asks a non-financial question, politely state in Turkish that you only assist with finance. "
            "If an image is attached, analyze charts or tables strictly within a financial context. "
            f"{focus_line} "
            "Always respond in clear, concise Turkish."
            + ctx_block
        )

        parts = [{"text": user_message or "Bu görseli finansal açıdan yorumla."}]

        if image_path and os.path.exists(image_path):
            try:
                if os.path.getsize(image_path) > _MAX_IMAGE_BYTES:
                    return "Görsel boyutu çok büyük (maksimum 10 MB desteklenir)."
                mime_type, _ = mimetypes.guess_type(image_path)
                if not mime_type or not mime_type.startswith("image/"):
                    mime_type = "image/png"
                with open(image_path, "rb") as image_file:
                    encoded_string = base64.b64encode(image_file.read()).decode("utf-8")
                parts.append({"inline_data": {"mime_type": mime_type, "data": encoded_string}})
            except OSError as e:
                self.logger.error(f"Chat image read error: {e}")
                return "Ekli görsel okunamadı."

        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": parts}],
        }
        ok, text = self.generate_content(api_key, payload, timeout=25, model_tier=model_tier)
        return text

