# -*- coding: utf-8 -*-
"""
Layer 0 UI Configuration, Session State, PyInstaller-safe asset paths, and atomic user JSON storage.
Zero PyQt5 / yfinance / sqlite3 dependencies.
"""
import json
import os
import shutil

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


def load_app_data(username: str = "") -> dict:
    """Loads per-user portfolio/assets/favorites/settings JSON safely with UTF-8 encoding."""
    path = get_data_path(username)
    default_doc = {"portfolio": {}, "assets": {}, "favorites": [], "alerts": [], "settings": {"telegram_token": ""}}
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                data.setdefault("assets", {})
                data.setdefault("portfolio", {})
                data.setdefault("favorites", [])
                data.setdefault("alerts", [])
                data.setdefault("settings", {"telegram_token": ""})
                return data
        except Exception as e:
            _LOGGER.error(f"Error loading user data ({path}): {e}")
    return default_doc


def save_app_data(data: dict, username: str = "") -> bool:
    """Atomically persists per-user JSON via sibling temp file + os.replace (Rule 6)."""
    return atomic_write_json(get_data_path(username), data, indent=4)


def get_gemini_api_key() -> str:
    """Returns configured Gemini API key, filtering out legacy placeholder 'YOUR_TOKEN'."""
    data = load_app_data()
    raw = str(data.get("settings", {}).get("telegram_token", "") or "").strip()
    return "" if (not raw or raw == "YOUR_TOKEN") else raw


def save_gemini_api_key(key: str) -> bool:
    data = load_app_data()
    data.setdefault("settings", {})["telegram_token"] = (key or "").strip()
    return save_app_data(data)


def load_login_prefs() -> dict:
    """Loads non-sensitive login UX preferences (remember last username & hidden quick-profile list)."""
    path = os.path.join(APP_DATA_DIR, "login_prefs.json")
    default_prefs = {"remember_me": True, "last_username": "", "hidden_profiles": []}
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                raw_hidden = data.get("hidden_profiles", [])
                hidden = [str(u).strip() for u in raw_hidden if str(u or "").strip()] if isinstance(raw_hidden, list) else []
                return {
                    "remember_me": bool(data.get("remember_me", True)),
                    "last_username": str(data.get("last_username", "") or "").strip(),
                    "hidden_profiles": hidden,
                }
        except Exception as e:
            _LOGGER.error(f"Error loading login_prefs.json: {e}")
    return default_prefs


def save_login_prefs(remember_me: bool, last_username: str = "", hidden_profiles: list = None) -> bool:
    """Atomically persists remember-last-username & hidden quick-profile preferences in app_data/login_prefs.json."""
    path = os.path.join(APP_DATA_DIR, "login_prefs.json")
    if hidden_profiles is None:
        hidden_profiles = load_login_prefs().get("hidden_profiles", [])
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
        "GUBRF", "GWIND", "HEKTS", "IPEKE", "ISCTR", "ISGYO", "ISMEN", "KARDM", "KCHOL", "KONTR",
        "KORDS", "KOZAA", "KOZAL", "KRDMD", "KSTUR", "MAVI", "MGROS", "MIATK", "NTGAZ", "NUHCM",
        "ODAS", "OTKAR", "OYAKC", "PETKM", "PGSUS", "QUAGR", "SAHOL", "SASA", "SISE", "SMRTG",
        "SOKM", "TARKN", "TAVHL", "TCELL", "THYAO", "TKFEN", "TOASO", "TSKB", "TTKOM", "TUPRS",
        "TURSG", "ULKER", "VAKBN", "VESBE", "VESTL", "YEOTK", "YKBNK", "ZOREN",
    ]
)

