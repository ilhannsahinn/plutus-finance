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
import re
import threading
import time
import requests

from core.paths import get_logger

_MODEL_CACHE_LOCK = threading.Lock()
_MODEL_CACHE: dict = {}  # key_hash -> (expires_at, [model_names])
_MODEL_COOLDOWN: dict = {}  # (key_hash, model_path) -> expires_at_monotonic
_MODEL_CACHE_TTL_SEC = 1800  # 30 minutes
_RATE_LIMIT_COOLDOWN_SEC = 180  # 3 minutes for HTTP 429
_UNAVAILABLE_COOLDOWN_SEC = 1800  # 30 minutes for HTTP 404
_TIMEOUT_COOLDOWN_SEC = 60  # 1 minute for request timeouts
_MAX_IMAGE_BYTES = 10 * 1024 * 1024  # 10 MB safety cap
_MAX_FALLBACK_ATTEMPTS = 8
_SAFE_MODEL_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{1,79}$")
_VERSION_RE = re.compile(r"gemini-(\d+)(?:\.(\d+))?", re.IGNORECASE)
_EXCLUDED_MODEL_SUBSTRINGS = (
    "embedding",
    "aqa",
    "imagen",
    "image",
    "veo",
    "tts",
    "audio",
    "transcribe",
    "nano-banana",
    "customtools",
    "robotics",
    "computer-use",
    "deep-research",
    "vision",
)

# Offline-only fallback when ListModels is unreachable
_FALLBACK_MODELS = (
    "models/gemini-2.5-flash",
    "models/gemini-2.5-pro",
    "models/gemini-2.0-flash",
)


def _normalize_model_id(raw: str) -> str:
    """Normalizes and validates a Gemini model ID (strips optional 'models/' prefix)."""
    clean = str(raw or "").strip()
    if clean.startswith("models/"):
        clean = clean[7:].strip()
    if not clean or not _SAFE_MODEL_ID_RE.fullmatch(clean):
        return ""
    return clean


def _is_supported_chat_model(name: str, methods: list) -> bool:
    """Filters /v1beta/models entries to general-purpose generateContent Gemini models."""
    if not name or "generateContent" not in (methods or []):
        return False
    lname = name.lower()
    if "gemini" not in lname:
        return False
    return not any(bad in lname for bad in _EXCLUDED_MODEL_SUBSTRINGS)


def _model_rank_key(model_path: str) -> tuple:
    """Sorts newest major/minor Gemini versions first, preferring stable non-lite Flash for auto."""
    short = str(model_path or "").replace("models/", "").lower()
    m = _VERSION_RE.search(short)
    major = int(m.group(1)) if m else 0
    minor = int(m.group(2)) if (m and m.group(2) is not None) else 0
    is_lite = 1 if ("lite" in short or "8b" in short) else 0
    is_unstable = 1 if any(tag in short for tag in ("exp", "preview", "alpha", "beta", "latest")) else 0
    is_dated_snapshot = 1 if re.search(r"-\d{3,}$|-\d{2}-\d{2}", short) else 0
    if "flash" in short:
        tier_rank = 0
    elif "pro" in short:
        tier_rank = 1
    else:
        tier_rank = 2
    return (-major, -minor, is_lite, is_unstable, is_dated_snapshot, tier_rank, short)


class GeminiClient:
    """Thread-safe Gemini REST API client shared by stock analysis, chat, and OCR."""

    BASE_URL = "https://generativelanguage.googleapis.com/v1beta"

    def __init__(self):
        self.logger = get_logger("plutus.ai")

    @staticmethod
    def _is_valid_key(api_key: str) -> bool:
        k = (api_key or "").strip()
        return bool(k) and k != "YOUR_TOKEN"

    @staticmethod
    def _mark_model_cooldown(key_hash: str, model_path: str, seconds: int) -> None:
        now = time.monotonic()
        with _MODEL_CACHE_LOCK:
            if len(_MODEL_COOLDOWN) > 512:
                expired = [k for k, exp in _MODEL_COOLDOWN.items() if exp <= now]
                for k in expired:
                    _MODEL_COOLDOWN.pop(k, None)
            _MODEL_COOLDOWN[(key_hash, model_path)] = now + seconds

    @staticmethod
    def _is_model_in_cooldown(key_hash: str, model_path: str, now: float) -> bool:
        with _MODEL_CACHE_LOCK:
            exp = _MODEL_COOLDOWN.get((key_hash, model_path))
            if exp is None:
                return False
            if exp <= now:
                _MODEL_COOLDOWN.pop((key_hash, model_path), None)
                return False
            return True

    @staticmethod
    def _clear_model_cooldown(key_hash: str, model_path: str) -> None:
        with _MODEL_CACHE_LOCK:
            _MODEL_COOLDOWN.pop((key_hash, model_path), None)

    def _discover_models(self, api_key: str, force_refresh: bool = False) -> tuple:
        """
        Returns (models_list, auth_error_or_none) using a 30-minute TTL cache keyed by key SHA-256.
        Uses x-goog-api-key header so secrets never appear in URLs or tracebacks.
        Preserves the full ranked list returned by /v1beta/models (no 4-model truncation).
        """
        key_hash = hashlib.sha256(api_key.encode("utf-8")).hexdigest()
        now = time.monotonic()
        if not force_refresh:
            with _MODEL_CACHE_LOCK:
                cached = _MODEL_CACHE.get(key_hash)
                if cached and cached[0] > now:
                    return list(cached[1]), None

        dynamic_models = []
        seen = set()
        try:
            resp = requests.get(
                f"{self.BASE_URL}/models",
                headers={"x-goog-api-key": api_key},
                timeout=10,
            )
            if resp.status_code == 200:
                for m in resp.json().get("models", []):
                    name = str(m.get("name", "") or "").strip()
                    methods = m.get("supportedGenerationMethods", [])
                    if _is_supported_chat_model(name, methods):
                        clean_id = _normalize_model_id(name)
                        if clean_id:
                            full_path = f"models/{clean_id}"
                            if full_path not in seen:
                                seen.add(full_path)
                                dynamic_models.append(full_path)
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
            else:
                self.logger.error(f"ListModels unexpected status: HTTP {resp.status_code}")
        except requests.RequestException as e:
            self.logger.error(f"ListModels request error: {type(e).__name__}")

        if dynamic_models:
            ranked = sorted(dynamic_models, key=_model_rank_key)
            with _MODEL_CACHE_LOCK:
                _MODEL_CACHE[key_hash] = (now + _MODEL_CACHE_TTL_SEC, list(ranked))
            return ranked, None
        return list(_FALLBACK_MODELS), None

    def list_available_models(self, api_key: str, force_refresh: bool = False) -> tuple:
        """Returns (short_model_ids, error_or_none) ranked newest-first for UI selection."""
        clean = (api_key or "").strip()
        if not self._is_valid_key(clean):
            return [], "Geçerli bir Gemini API anahtarı girilmedi."
        models, err = self._discover_models(clean, force_refresh=force_refresh)
        if err:
            return [], err
        return [m.replace("models/", "") for m in models], None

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
    def _select_diverse_candidates(ordered: list, max_attempts: int = _MAX_FALLBACK_ATTEMPTS) -> list:
        """
        Keeps top-ranked models in order while reserving diversity slots so several
        deprecated/zero-quota variants of one family cannot starve flash-lite or stable flash fallbacks.
        """
        if len(ordered) <= max_attempts:
            return list(ordered)

        top_slots = max(1, max_attempts - 3)
        selected = list(ordered[:top_slots])
        selected_set = set(selected)
        remaining = [m for m in ordered[top_slots:] if m not in selected_set]

        def _pick(predicate):
            for candidate in remaining:
                if candidate not in selected_set and predicate(candidate.lower()):
                    selected.append(candidate)
                    selected_set.add(candidate)
                    return

        # 1. First remaining non-lite flash model
        _pick(lambda s: "flash" in s and "lite" not in s)
        # 2. First remaining lite model (flash-lite / lite)
        _pick(lambda s: "lite" in s)
        # 3. First remaining stable 2.5-flash or -latest flash/flash-lite model
        _pick(lambda s: "2.5-flash" in s or ("latest" in s and "flash" in s))

        for candidate in ordered:
            if len(selected) >= max_attempts:
                break
            if candidate not in selected_set:
                selected.append(candidate)
                selected_set.add(candidate)
        return selected[:max_attempts]

    @staticmethod
    def _order_models_for_tier(models: list, model_tier: str = "auto") -> list:
        """
        Orders live-discovered models for 'auto' (newest-first), legacy 'flash'/'pro',
        or an explicit validated model ID, returning a bounded family-diverse fallback chain.
        """
        base = list(models or _FALLBACK_MODELS)
        raw = str(model_tier or "auto").strip()
        lower = raw.lower()
        if lower in ("", "auto"):
            return GeminiClient._select_diverse_candidates(base, _MAX_FALLBACK_ATTEMPTS)
        if lower == "pro":
            pro_first = [m for m in base if "pro" in m.lower()]
            rest = [m for m in base if m not in pro_first]
            return GeminiClient._select_diverse_candidates(pro_first + rest, _MAX_FALLBACK_ATTEMPTS)
        if lower == "flash":
            flash_first = [m for m in base if "flash" in m.lower()]
            rest = [m for m in base if m not in flash_first]
            return GeminiClient._select_diverse_candidates(flash_first + rest, _MAX_FALLBACK_ATTEMPTS)
        clean_id = _normalize_model_id(raw)
        if clean_id:
            target = f"models/{clean_id}"
            rest = [m for m in base if m != target]
            return GeminiClient._select_diverse_candidates([target] + rest, _MAX_FALLBACK_ATTEMPTS)
        return GeminiClient._select_diverse_candidates(base, _MAX_FALLBACK_ATTEMPTS)

    def test_connection(self, api_key: str) -> tuple:
        """
        Performs a live Gemini ListModels check (bypassing TTL cache) to verify the API key
        and return (ok: bool, active_model_or_turkish_error: str).
        """
        clean = (api_key or "").strip()
        if not self._is_valid_key(clean):
            return False, "Geçerli bir Gemini API anahtarı girilmedi."
        models, err = self.list_available_models(clean, force_refresh=True)
        if err:
            return False, err
        active_short = models[0] if models else "gemini-2.5-flash"
        return True, active_short

    def generate_content(self, api_key: str, payload: dict, timeout: int = 25, model_tier: str = "auto") -> tuple:
        """
        Executes generateContent with bounded family-diverse model fallback and header auth.
        Short-circuits on 401/403 and falls back past 404/429/timeouts with per-model cooldown.
        Returns (success: bool, text_or_turkish_error: str).
        """
        if not self._is_valid_key(api_key):
            return False, "Plutus AI (Gemini) API anahtarı ayarlanmamış."

        clean_key = api_key.strip()
        models, auth_err = self._discover_models(clean_key)
        if auth_err:
            return False, auth_err

        key_hash = hashlib.sha256(clean_key.encode("utf-8")).hexdigest()
        now = time.monotonic()
        fresh = []
        cooled = []
        for m in models:
            if self._is_model_in_cooldown(key_hash, m, now):
                cooled.append(m)
            else:
                fresh.append(m)
        prioritized = fresh + cooled

        candidate_models = self._order_models_for_tier(prioritized, model_tier=model_tier)
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": clean_key,
        }
        last_error = ""
        saw_rate_limit = False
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
                        self._clear_model_cooldown(key_hash, model_path)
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
                if resp.status_code == 404:
                    self._mark_model_cooldown(key_hash, model_path, _UNAVAILABLE_COOLDOWN_SEC)
                    last_error = f"HTTP 404 ({model_path})"
                    continue
                if resp.status_code == 429:
                    saw_rate_limit = True
                    self._mark_model_cooldown(key_hash, model_path, _RATE_LIMIT_COOLDOWN_SEC)
                    last_error = f"HTTP 429 ({model_path})"
                    continue
                last_error = f"HTTP {resp.status_code} ({model_path})"
            except requests.Timeout:
                self._mark_model_cooldown(key_hash, model_path, _TIMEOUT_COOLDOWN_SEC)
                last_error = f"Zaman aşımı ({model_path})"
            except requests.RequestException as ex:
                self.logger.error(f"Gemini request error ({model_path}): {type(ex).__name__}")
                last_error = f"Bağlantı hatası ({model_path})"

        if saw_rate_limit:
            self.logger.error(f"All Gemini models failed (rate limited): {last_error}")
            return (
                False,
                "Gemini API hız limiti (HTTP 429) doldu. Kullanılabilir modellerin kotası tükendi; "
                "lütfen biraz sonra tekrar deneyin veya Ayarlar'dan farklı bir model seçin.",
            )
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
        model_tier: str = "auto",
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
        model_tier: str = "auto",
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

