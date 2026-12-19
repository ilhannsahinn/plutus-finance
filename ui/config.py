# -*- coding: utf-8 -*-
"""
Layer 0 UI Configuration, Session State, PyInstaller-safe asset paths, and atomic user JSON storage.
Zero PyQt5 / yfinance / sqlite3 dependencies.
"""
import json
import os
import re
import shutil

_SAFE_MODEL_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{1,79}$")

from core.paths import (
    atomic_write_json,
    get_app_data_dir,
    get_app_dir,
    get_logger,
    get_resource_dir,
    get_resource_path,
    get_user_data_dir,
)

APP_DIR = get_app_dir()
BUNDLE_DIR = get_resource_dir()
USER_DATA_DIR = get_user_data_dir()
APP_DATA_DIR = get_app_data_dir()
_LOGGER = get_logger("plutus.ui.config")


class SessionState:
    """Process-local authenticated session holder."""
    username: str = ""
    user_id: int = 0


def set_current_session(username: str, user_id: int):
    SessionState.username = (username or "").strip()
    SessionState.user_id = int(user_id or 0)


def get_current_user() -> str:
    return SessionState.username


def get_current_user_id() -> int:
    return SessionState.user_id


def resource_path(*parts: str) -> str:
    """Resolves read-only bundled assets via sys._MEIPASS with APP_DIR fallback (Rule 10)."""
    return get_resource_path(*parts)


def ensure_app_dirs():
    """Ensures mutable directories and copies bundled seed dividend JSON on first run if absent."""
    os.makedirs(USER_DATA_DIR, exist_ok=True)
    os.makedirs(APP_DATA_DIR, exist_ok=True)
    os.makedirs(os.path.join(APP_DATA_DIR, "temp"), exist_ok=True)
    seed_div = resource_path("app_data", "bist100_temettu.json")
    target_div = os.path.join(APP_DATA_DIR, "bist100_temettu.json")
    if os.path.exists(seed_div) and not os.path.exists(target_div) and os.path.abspath(seed_div) != os.path.abspath(target_div):
        try:
            shutil.copy2(seed_div, target_div)
        except OSError as e:
            _LOGGER.error(f"Seed dividend copy error: {e}")


def get_data_path(username: str = "") -> str:
    name = (username or SessionState.username or "default").strip()
    return os.path.join(USER_DATA_DIR, f"{name}_data.json")


DEFAULT_USER_SETTINGS = {
    "telegram_token": "",
    "theme_mode": "dark",               # "dark" | "light"
    "default_currency": "TRY",          # "TRY" | "USD" | "GOLD"
    "default_sort": "weight_desc",      # "weight_desc" | "pl_desc" | "pl_pct_desc" | "daily_desc" | "alpha_asc"
    "row_density": "standard",          # "standard" | "compact"
    "start_in_privacy_mode": False,
    "ai_model_tier": "auto",            # "auto" | validated Gemini model ID
    "ai_perspective": "balanced",       # "balanced" | "dividend" | "technical"
    "show_ai_bubble": True,
    "live_auto_start": True,
    "live_flash_enabled": True,
    "fallback_poll_sec": 30,            # 15 | 30 | 60
    "default_chart_period": "1y",       # "1mo" | "3mo" | "6mo" | "1y"
    "default_chart_mode": "candlestick",# "candlestick" | "area"
    "idle_lock_minutes": 0,             # 0 | 15 | 30
    "report_title": "",
    "export_dir": "",
    "auto_open_exports": True,
}


def _sanitize_ai_model_tier(value) -> str:
    """Migrates legacy 'flash'/'pro' to 'auto' and validates explicit Gemini model IDs."""
    raw = str(value or "").strip()
    if raw.startswith("models/"):
        raw = raw[7:].strip()
    if raw.lower() in ("", "auto", "flash", "pro"):
        return "auto"
    if _SAFE_MODEL_ID_RE.fullmatch(raw):
        return raw
    return "auto"


def _sanitize_settings(raw: dict) -> dict:
    merged = dict(DEFAULT_USER_SETTINGS)
    if not isinstance(raw, dict):
        return merged
    merged["telegram_token"] = str(raw.get("telegram_token", "") or "").strip()
    merged["theme_mode"] = raw.get("theme_mode") if raw.get("theme_mode") in ("dark", "light") else "dark"
    merged["default_currency"] = (
        raw.get("default_currency") if raw.get("default_currency") in ("TRY", "USD", "GOLD") else "TRY"
    )
    valid_sorts = {"weight_desc", "pl_desc", "pl_pct_desc", "daily_desc", "alpha_asc"}
    merged["default_sort"] = raw.get("default_sort") if raw.get("default_sort") in valid_sorts else "weight_desc"
    merged["row_density"] = raw.get("row_density") if raw.get("row_density") in ("standard", "compact") else "standard"
    merged["start_in_privacy_mode"] = bool(raw.get("start_in_privacy_mode", False))
    merged["ai_model_tier"] = _sanitize_ai_model_tier(raw.get("ai_model_tier"))
    merged["ai_perspective"] = (
        raw.get("ai_perspective") if raw.get("ai_perspective") in ("balanced", "dividend", "technical") else "balanced"
    )
    merged["show_ai_bubble"] = bool(raw.get("show_ai_bubble", True))
    merged["live_auto_start"] = bool(raw.get("live_auto_start", True))
    merged["live_flash_enabled"] = bool(raw.get("live_flash_enabled", True))
    try:
        poll_v = int(raw.get("fallback_poll_sec", 30))
    except (TypeError, ValueError):
        poll_v = 30
    merged["fallback_poll_sec"] = poll_v if poll_v in (15, 30, 60) else 30
    merged["default_chart_period"] = (
        raw.get("default_chart_period") if raw.get("default_chart_period") in ("1mo", "3mo", "6mo", "1y") else "1y"
    )
    merged["default_chart_mode"] = (
        raw.get("default_chart_mode") if raw.get("default_chart_mode") in ("candlestick", "area") else "candlestick"
    )
    try:
        idle_v = int(raw.get("idle_lock_minutes", 0))
    except (TypeError, ValueError):
        idle_v = 0
    merged["idle_lock_minutes"] = idle_v if idle_v in (0, 15, 30) else 0
    merged["report_title"] = str(raw.get("report_title", "") or "").strip()[:90]
    merged["export_dir"] = str(raw.get("export_dir", "") or "").strip()
    merged["auto_open_exports"] = bool(raw.get("auto_open_exports", True))
    return merged


def load_app_data(username: str = "") -> dict:
    """Loads per-user portfolio/assets/favorites/settings JSON safely with UTF-8 encoding."""
    path = get_data_path(username)
    default_doc = {
        "portfolio": {},
        "assets": {},
        "favorites": [],
        "alerts": [],
        "settings": dict(DEFAULT_USER_SETTINGS),
    }
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                data.setdefault("assets", {})
                data.setdefault("portfolio", {})
                data.setdefault("favorites", [])
                data.setdefault("alerts", [])
                data["settings"] = _sanitize_settings(data.get("settings", {}))
                return data
        except Exception as e:
            _LOGGER.error(f"Error loading user data ({path}): {e}")
    return default_doc


def save_app_data(data: dict, username: str = "") -> bool:
    """Atomically persists per-user JSON via sibling temp file + os.replace (Rule 6)."""
    return atomic_write_json(get_data_path(username), data, indent=4)


def get_user_settings(username: str = "") -> dict:
    """Returns sanitized per-user settings merged with DEFAULT_USER_SETTINGS."""
    data = load_app_data(username)
    return _sanitize_settings(data.get("settings", {}))


def update_user_settings(updates: dict, username: str = "") -> dict:
    """Atomically updates one or more keys in per-user settings and returns sanitized settings."""
    data = load_app_data(username)
    cur = _sanitize_settings(data.get("settings", {}))
    if isinstance(updates, dict):
        cur.update(updates)
    clean = _sanitize_settings(cur)
    data["settings"] = clean
    save_app_data(data, username)
    if isinstance(updates, dict) and "theme_mode" in updates:
        prefs = load_login_prefs()
        save_login_prefs(
            prefs.get("remember_me", True),
            prefs.get("last_username", ""),
            hidden_profiles=prefs.get("hidden_profiles", []),
            theme_mode=clean["theme_mode"],
        )
    return clean


def get_default_export_dir(username: str = "") -> str:
    """Resolves user's configured export folder, falling back to Desktop or USER_DATA_DIR."""
    cfg_dir = get_user_settings(username).get("export_dir", "")
    if cfg_dir and os.path.isdir(cfg_dir):
        return cfg_dir
    desktop = os.path.join(os.path.expanduser("~"), "Desktop")
    if os.path.isdir(desktop):
        return desktop
    return USER_DATA_DIR


def get_gemini_api_key() -> str:
    """Returns configured Gemini API key, filtering out legacy placeholder 'YOUR_TOKEN'."""
    data = load_app_data()
    raw = str(data.get("settings", {}).get("telegram_token", "") or "").strip()
    return "" if (not raw or raw == "YOUR_TOKEN") else raw


def save_gemini_api_key(key: str) -> bool:
    data = load_app_data()
    settings = _sanitize_settings(data.get("settings", {}))
    settings["telegram_token"] = (key or "").strip()
    data["settings"] = settings
    return save_app_data(data)


def load_login_prefs() -> dict:
    """Loads non-sensitive login UX preferences (remember last username, hidden profiles & theme_mode)."""
    path = os.path.join(APP_DATA_DIR, "login_prefs.json")
    default_prefs = {"remember_me": True, "last_username": "", "hidden_profiles": [], "theme_mode": "dark"}
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                raw_hidden = data.get("hidden_profiles", [])
                hidden = [str(u).strip() for u in raw_hidden if str(u or "").strip()] if isinstance(raw_hidden, list) else []
                t_mode = data.get("theme_mode") if data.get("theme_mode") in ("dark", "light") else "dark"
                return {
                    "remember_me": bool(data.get("remember_me", True)),
                    "last_username": str(data.get("last_username", "") or "").strip(),
                    "hidden_profiles": hidden,
                    "theme_mode": t_mode,
                }
        except Exception as e:
            _LOGGER.error(f"Error loading login_prefs.json: {e}")
    return default_prefs


def save_login_prefs(
    remember_me: bool,
    last_username: str = "",
    hidden_profiles: list = None,
    theme_mode: str = None,
) -> bool:
    """Atomically persists remember-last-username, hidden profiles & theme_mode in app_data/login_prefs.json."""
    path = os.path.join(APP_DATA_DIR, "login_prefs.json")
    existing = load_login_prefs()
    if hidden_profiles is None:
        hidden_profiles = existing.get("hidden_profiles", [])
    if theme_mode not in ("dark", "light"):
        theme_mode = existing.get("theme_mode", "dark")
    clean_hidden = []
    seen = set()
    for u in hidden_profiles or []:
        s = str(u or "").strip()
        if s and s.lower() not in seen:
            seen.add(s.lower())
            clean_hidden.append(s)
    payload = {
        "remember_me": bool(remember_me),
        "last_username": (last_username or "").strip() if remember_me else "",
        "hidden_profiles": clean_hidden,
        "theme_mode": theme_mode,
    }
    return atomic_write_json(path, payload, indent=2)


def hide_login_profile(username: str) -> list:
    """Hides a profile from quick-select login pills without deleting local account data."""
    clean = (username or "").strip()
    prefs = load_login_prefs()
    hidden = list(prefs.get("hidden_profiles", []))
    if clean and clean.lower() not in {h.lower() for h in hidden}:
        hidden.append(clean)
    last_u = prefs.get("last_username", "")
    if clean and last_u.lower() == clean.lower():
        last_u = ""
    save_login_prefs(prefs.get("remember_me", True), last_u, hidden_profiles=hidden)
    return hidden


def unhide_login_profile(username: str) -> list:
    """Removes a username from hidden quick-select profiles (e.g., when user logs back in manually)."""
    clean = (username or "").strip()
    prefs = load_login_prefs()
    hidden = [h for h in prefs.get("hidden_profiles", []) if h.lower() != clean.lower()]
    if len(hidden) != len(prefs.get("hidden_profiles", [])):
        save_login_prefs(prefs.get("remember_me", True), prefs.get("last_username", ""), hidden_profiles=hidden)
    return hidden


def restore_hidden_profiles() -> bool:
    """Clears the hidden_profiles list so all local accounts appear on the login screen again."""
    prefs = load_login_prefs()
    return save_login_prefs(prefs.get("remember_me", True), prefs.get("last_username", ""), hidden_profiles=[])


ASSET_TYPES = [
    "Dolar",
    "Euro",
    "Sterlin",
    "İsviçre Frangı",
    "Gram Altın",
    "Gram Gümüş",
    "Çeyrek Altın",
    "Yarım Altın",
    "Tam Altın",
    "Ata Altın",
    "Cumhuriyet Altını",
]

MARKET_TICKER_MAP = {
    "Dolar": "USDTRY=X",
    "Euro": "EURTRY=X",
    "Sterlin": "GBPTRY=X",
    "İsviçre Frangı": "CHFTRY=X",
    "Gram Altın": "GC=F",
    "Çeyrek Altın": "GC=F",
    "Yarım Altın": "GC=F",
    "Tam Altın": "GC=F",
    "Cumhuriyet Altını": "GC=F",
    "Ata Altın": "GC=F",
    "Reşat Altın": "GC=F",
    "Gremse Altın": "GC=F",
    "22 Ayar Bilezik (Gr)": "GC=F",
    "Gram Gümüş": "SI=F",
    "Ons Gümüş (TL)": "SI=F",
}

USD_DENOMINATED_SYMBOLS = {"GC=F", "SI=F"}

BIST100_TICKERS = sorted(
    [
        "AEFES", "AGHOL", "AKBNK", "AKSA", "AKSEN", "ALARK", "ALBRK", "ARCLK", "ASELS", "ASTOR",
        "BERA", "BIMAS", "BRSAN", "BRYAT", "BUCIM", "CANTE", "CCOLA", "CIMSA", "CWENE",
        "DOAS", "DOHOL", "EGEEN", "EKGYO", "ENJSA", "ENKAI", "EREGL", "EUPWR", "FROTO", "GARAN",
        "GUBRF", "GWIND", "HEKTS", "ISCTR", "ISGYO", "ISMEN", "KCHOL", "KONTR",
        "KORDS", "KRDMD", "KSTUR", "MAVI", "MGROS", "MIATK", "NTGAZ", "NUHCM",
        "ODAS", "OTKAR", "OYAKC", "PETKM", "PGSUS", "QUAGR", "SAHOL", "SASA", "SISE", "SMRTG",
        "SOKM", "TARKM", "TAVHL", "TCELL", "THYAO", "TKFEN", "TOASO", "TRALT", "TRENJ", "TRMET",
        "TSKB", "TTKOM", "TUPRS", "TURSG", "ULKER", "VAKBN", "VESBE", "VESTL", "YEOTK", "YKBNK",
        "ZOREN",
    ]
)

