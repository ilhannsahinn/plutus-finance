# -*- coding: utf-8 -*-
"""
Thread-safe SQLite manager for user authentication and portfolio history.
Fixes legacy schema migrations (users.created_at, UNIQUE(user_id, date) on daily_portfolio_value),
eliminates cross-user data leaks, and upgrades legacy SHA-256 hashes transparently to PBKDF2-HMAC.
Strict compliance with AGENTS.md Rules 6 and 8.
"""
from contextlib import closing, contextmanager
from datetime import datetime
import hashlib
import hmac
import os
import secrets
import sqlite3
import threading

from core.paths import get_logger

_DB_LOCK = threading.RLock()
_INITIALIZED_PATHS: set = set()
_PBKDF2_PREFIX = "pbkdf2_sha256$"
_PBKDF2_ITERATIONS = 200_000


class SQLiteManager:
    """Thread-safe SQLite repository with WAL mode, guaranteed connection close, and safe migrations."""

    def __init__(self, db_path: str):
        self.db_path = os.path.abspath(db_path)
        self.logger = get_logger("plutus.db")
        self.ensure_initialized()

    @contextmanager
    def _connect(self):
        """Yields a SQLite connection guaranteed to commit/rollback AND close properly."""
        parent = os.path.dirname(self.db_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with closing(sqlite3.connect(self.db_path, timeout=10.0)) as conn:
            conn.execute("PRAGMA busy_timeout = 10000")
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise

    def ensure_initialized(self):
        """Runs setup_database once per db_path per process under a re-entrant lock."""
        norm = os.path.normcase(self.db_path)
        with _DB_LOCK:
            if norm not in _INITIALIZED_PATHS:
                if self.setup_database():
                    _INITIALIZED_PATHS.add(norm)

    def setup_database(self) -> bool:
        """Initializes tables and performs safe, transactional schema migrations."""
        with _DB_LOCK:
            try:
                with self._connect() as conn:
                    conn.execute("PRAGMA journal_mode = WAL")
                    cursor = conn.cursor()

                    # 1. Core tables
                    cursor.execute(
                        """
                        CREATE TABLE IF NOT EXISTS users (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            username TEXT UNIQUE NOT NULL,
                            password_hash TEXT NOT NULL,
                            created_at TEXT
                        )
                        """
                    )
                    cursor.execute(
                        """
                        CREATE TABLE IF NOT EXISTS portfolio_history (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            user_id INTEGER NOT NULL DEFAULT 0,
                            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                            total_value REAL,
                            annual_dividend REAL
                        )
                        """
                    )
                    cursor.execute(
                        """
                        CREATE TABLE IF NOT EXISTS daily_portfolio_value (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            user_id INTEGER NOT NULL DEFAULT 0,
                            date TEXT NOT NULL,
                            total_value REAL,
                            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                            UNIQUE(user_id, date)
                        )
                        """
                    )

                    # 2. Migrate portfolio_history: ensure user_id column exists
                    ph_cols = [r[1] for r in cursor.execute("PRAGMA table_info(portfolio_history)").fetchall()]
                    if "user_id" not in ph_cols:
                        cursor.execute("ALTER TABLE portfolio_history ADD COLUMN user_id INTEGER NOT NULL DEFAULT 0")

                    # 3. Migrate daily_portfolio_value: ensure user_id AND UNIQUE(user_id, date)
                    dpv_cols = [r[1] for r in cursor.execute("PRAGMA table_info(daily_portfolio_value)").fetchall()]
                    if "user_id" not in dpv_cols:
                        cursor.execute("ALTER TABLE daily_portfolio_value ADD COLUMN user_id INTEGER NOT NULL DEFAULT 1")

                    dpv_sql_row = cursor.execute(
                        "SELECT sql FROM sqlite_master WHERE type='table' AND name='daily_portfolio_value'"
                    ).fetchone()
                    dpv_sql = (dpv_sql_row[0] or "").upper() if dpv_sql_row else ""
                    needs_rebuild = "UNIQUE(USER_ID, DATE)" not in dpv_sql.replace(" ", "").replace("UNIQUE(USER_ID,DATE)", "UNIQUE(USER_ID, DATE)")
                    if needs_rebuild:
                        # Transactional table rebuild preserving existing snapshots safely
                        cursor.execute("DROP TABLE IF EXISTS daily_portfolio_value_new")
                        cursor.execute(
                            """
                            CREATE TABLE daily_portfolio_value_new (
                                id INTEGER PRIMARY KEY AUTOINCREMENT,
                                user_id INTEGER NOT NULL DEFAULT 0,
                                date TEXT NOT NULL,
                                total_value REAL,
                                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                                UNIQUE(user_id, date)
                            )
                            """
                        )
                        updated_col_expr = "updated_at" if "updated_at" in dpv_cols else "CURRENT_TIMESTAMP"
                        cursor.execute(
                            f"""
                            INSERT OR REPLACE INTO daily_portfolio_value_new (user_id, date, total_value, updated_at)
                            SELECT COALESCE(user_id, 1), date, total_value, {updated_col_expr}
                            FROM daily_portfolio_value
                            WHERE date IS NOT NULL
                            """
                        )
                        cursor.execute("DROP TABLE daily_portfolio_value")
                        cursor.execute("ALTER TABLE daily_portfolio_value_new RENAME TO daily_portfolio_value")

                    # 4. Migrate users.created_at AFTER daily_portfolio_value is guaranteed ready
                    user_cols = [r[1] for r in cursor.execute("PRAGMA table_info(users)").fetchall()]
                    if "created_at" not in user_cols:
                        # SQLite forbids non-constant DEFAULT CURRENT_TIMESTAMP in ALTER TABLE
                        cursor.execute("ALTER TABLE users ADD COLUMN created_at TEXT")

                    # Backfill any NULL created_at values cleanly
                    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    null_users = cursor.execute(
                        "SELECT id FROM users WHERE created_at IS NULL OR created_at = ''"
                    ).fetchall()
                    for (uid,) in null_users:
                        min_row = cursor.execute(
                            "SELECT MIN(date) FROM daily_portfolio_value WHERE user_id = ?",
                            (uid,),
                        ).fetchone()
                        fill_val = min_row[0] if (min_row and min_row[0]) else now_str
                        cursor.execute("UPDATE users SET created_at = ? WHERE id = ?", (fill_val, uid))

                return True
            except Exception as e:
                self.logger.error(f"Database setup/migration error: {e}")
                return False

    @staticmethod
    def hash_password(password: str) -> str:
        """Hashes password using salted PBKDF2-HMAC-SHA256."""
        salt = secrets.token_hex(16)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), _PBKDF2_ITERATIONS)
        return f"{_PBKDF2_PREFIX}{salt}${dk.hex()}"

    @staticmethod
    def legacy_sha256(password: str) -> str:
        """Legacy unsalted SHA-256 helper retained solely for transparent migration of existing accounts."""
        return hashlib.sha256(password.encode("utf-8")).hexdigest()

    @classmethod
    def verify_password(cls, password: str, stored_hash: str) -> tuple:
        """
        Verifies password against PBKDF2-HMAC or legacy SHA-256 hash.
        Returns (is_valid: bool, needs_upgrade: bool).
        """
        if not stored_hash:
            return False, False
        if stored_hash.startswith(_PBKDF2_PREFIX):
            try:
                _, salt, expected_hex = stored_hash.split("$", 2)
                dk = hashlib.pbkdf2_hmac(
                    "sha256", password.encode("utf-8"), salt.encode("utf-8"), _PBKDF2_ITERATIONS
                )
                return hmac.compare_digest(dk.hex(), expected_hex), False
            except ValueError:
                return False, False
        legacy_hex = cls.legacy_sha256(password)
        return hmac.compare_digest(legacy_hex, stored_hash), True

    def register_user(self, username: str, password: str):
        """Registers a new user. Returns None on success, or a Turkish error message."""
        clean_user = (username or "").strip()
        if not clean_user or not (password or "").strip():
            return "Kullanıcı adı ve şifre boş olamaz."
        with _DB_LOCK:
            try:
                now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                with self._connect() as conn:
                    conn.execute(
                        "INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
                        (clean_user, self.hash_password(password), now_str),
                    )
                return None
            except sqlite3.IntegrityError:
                return "Bu kullanıcı adı zaten alınmış."
            except Exception as e:
                self.logger.error(f"Registration error: {e}")
                return f"Kayıt hatası: {e}"

    def login_user(self, username: str, password: str):
        """Authenticates user and transparently upgrades legacy SHA-256 hashes. Returns user_id or None."""
        clean_user = (username or "").strip()
        if not clean_user or not password:
            return None
        with _DB_LOCK:
            try:
                with self._connect() as conn:
                    row = conn.execute(
                        "SELECT id, password_hash FROM users WHERE username = ?",
                        (clean_user,),
                    ).fetchone()
                    if not row:
                        return None
                    uid, stored_hash = row[0], row[1]
                    ok, needs_upgrade = self.verify_password(password, stored_hash)
                    if not ok:
                        return None
                    if needs_upgrade:
                        conn.execute(
                            "UPDATE users SET password_hash = ? WHERE id = ?",
                            (self.hash_password(password), uid),
                        )
                    return uid
            except Exception as e:
                self.logger.error(f"Login error: {e}")
                return None

    def has_any_users(self) -> bool:
        """Returns True if at least one user account exists."""
        try:
            with self._connect() as conn:
                row = conn.execute("SELECT 1 FROM users LIMIT 1").fetchone()
                return row is not None
        except Exception as e:
            self.logger.error(f"has_any_users error: {e}")
            return False

    def list_usernames(self, limit: int = 6) -> list:
        """Returns up to `limit` registered local usernames for quick profile selection."""
        safe_limit = max(1, min(int(limit or 6), 20))
        try:
            with self._connect() as conn:
                rows = conn.execute(
                    "SELECT username FROM users ORDER BY id ASC LIMIT ?",
                    (safe_limit,),
                ).fetchall()
            return [str(r[0]).strip() for r in rows if r and r[0] and str(r[0]).strip()]
        except Exception as e:
            self.logger.error(f"list_usernames error: {e}")
            return []

    def delete_user(self, username: str) -> tuple:
        """Permanently deletes a local user and their SQLite portfolio history (parameterized SQL)."""
        clean_user = (username or "").strip()
        if not clean_user:
            return False, "Geçersiz kullanıcı adı."
        with _DB_LOCK:
            try:
                with self._connect() as conn:
                    row = conn.execute(
                        "SELECT id FROM users WHERE username = ?",
                        (clean_user,),
                    ).fetchone()
                    if not row:
                        return False, "Kullanıcı bulunamadı."
                    uid = int(row[0])
                    conn.execute("DELETE FROM portfolio_history WHERE user_id = ?", (uid,))
                    conn.execute("DELETE FROM daily_portfolio_value WHERE user_id = ?", (uid,))
                    conn.execute("DELETE FROM users WHERE id = ?", (uid,))
                return True, None
            except Exception as e:
                self.logger.error(f"delete_user error ({clean_user}): {e}")
                return False, f"Profil silinirken hata oluştu: {e}"

    def change_password(self, user_id: int, current_password: str, new_password: str) -> tuple:
        """
        Verifies current_password against PBKDF2-HMAC (or legacy SHA-256) and updates to a fresh salted
        PBKDF2-HMAC hash. Returns (ok: bool, turkish_message: str).
        """
        uid = int(user_id or 0)
        if uid <= 0:
            return False, "Aktif kullanıcı oturumu bulunamadı."
        if not current_password:
            return False, "Lütfen mevcut şifrenizi girin."
        clean_new = (new_password or "").strip()
        if len(clean_new) < 4:
            return False, "Yeni şifre en az 4 karakter olmalıdır."
        with _DB_LOCK:
            try:
                with self._connect() as conn:
                    row = conn.execute(
                        "SELECT password_hash FROM users WHERE id = ?",
                        (uid,),
                    ).fetchone()
                    if not row:
                        return False, "Kullanıcı hesabı bulunamadı."
                    valid, _ = self.verify_password(current_password, row[0])
                    if not valid:
                        return False, "Mevcut şifreniz hatalı."
                    conn.execute(
                        "UPDATE users SET password_hash = ? WHERE id = ?",
                        (self.hash_password(new_password), uid),
                    )
                return True, "Hesap şifreniz başarıyla güncellendi."
            except Exception as e:
                self.logger.error(f"change_password error (uid={uid}): {e}")
                return False, f"Şifre güncellenirken hata oluştu: {e}"

    def export_user_history_snapshot(self, user_id: int) -> dict:
        """Exports per-user daily_portfolio_value and portfolio_history rows safely for .zip backup."""
        uid = int(user_id or 0)
        if uid <= 0 or not os.path.exists(self.db_path):
            return {"daily_values": [], "intraday_history": []}
        try:
            with self._connect() as conn:
                d_rows = conn.execute(
                    "SELECT date, total_value, updated_at FROM daily_portfolio_value WHERE user_id = ? ORDER BY date ASC",
                    (uid,),
                ).fetchall()
                p_rows = conn.execute(
                    "SELECT timestamp, total_value, annual_dividend FROM portfolio_history WHERE user_id = ? ORDER BY id ASC",
                    (uid,),
                ).fetchall()
            return {
                "daily_values": [
                    {"date": str(r[0]), "total_value": float(r[1]), "updated_at": str(r[2] or "")}
                    for r in d_rows
                    if r[0] and r[1] is not None
                ],
                "intraday_history": [
                    {"timestamp": str(r[0] or ""), "total_value": float(r[1]), "annual_dividend": float(r[2] or 0.0)}
                    for r in p_rows
                    if r[1] is not None
                ],
            }
        except Exception as e:
            self.logger.error(f"export_user_history_snapshot error (uid={uid}): {e}")
            return {"daily_values": [], "intraday_history": []}

    def import_user_history_snapshot(self, user_id: int, snapshot: dict) -> int:
        """Transactionally restores per-user daily_portfolio_value rows from a backup snapshot."""
        uid = int(user_id or 0)
        if uid <= 0 or not isinstance(snapshot, dict):
            return 0
        daily_rows = snapshot.get("daily_values") or []
        if not isinstance(daily_rows, list) or not daily_rows:
            return 0
        with _DB_LOCK:
            try:
                restored = 0
                with self._connect() as conn:
                    for item in daily_rows:
                        if not isinstance(item, dict):
                            continue
                        dt = str(item.get("date", "") or "").strip()[:10]
                        val = item.get("total_value")
                        if not dt or val is None:
                            continue
                        conn.execute(
                            """
                            INSERT INTO daily_portfolio_value (user_id, date, total_value, updated_at)
                            VALUES (?, ?, ?, CURRENT_TIMESTAMP)
                            ON CONFLICT(user_id, date) DO UPDATE SET
                                total_value = excluded.total_value,
                                updated_at = CURRENT_TIMESTAMP
                            """,
                            (uid, dt, float(val)),
                        )
                        restored += 1
                return restored
            except Exception as e:
                self.logger.error(f"import_user_history_snapshot error (uid={uid}): {e}")
                return 0

    def get_user_creation_date(self, user_id: int):
        """Returns the user's registration date (YYYY-MM-DD) or None."""
        try:
            with self._connect() as conn:
                row = conn.execute("SELECT created_at FROM users WHERE id = ?", (user_id,)).fetchone()
            if row and row[0]:
                return str(row[0]).split(" ")[0]
            return None
        except Exception as e:
            self.logger.error(f"Error getting user creation date: {e}")
            return None

    def save_to_db(self, total_value: float, annual_dividend: float, user_id: int = 0):
        """Persists portfolio snapshot and upserts today's per-user daily value safely."""
        with _DB_LOCK:
            try:
                today_str = datetime.now().strftime("%Y-%m-%d")
                with self._connect() as conn:
                    conn.execute(
                        "INSERT INTO portfolio_history (user_id, total_value, annual_dividend) VALUES (?, ?, ?)",
                        (user_id, float(total_value), float(annual_dividend)),
                    )
                    conn.execute(
                        """
                        INSERT INTO daily_portfolio_value (user_id, date, total_value, updated_at)
                        VALUES (?, ?, ?, CURRENT_TIMESTAMP)
                        ON CONFLICT(user_id, date) DO UPDATE SET
                            total_value = excluded.total_value,
                            updated_at = CURRENT_TIMESTAMP
                        """,
                        (user_id, today_str, float(total_value)),
                    )
            except Exception as e:
                self.logger.error(f"Data save error: {e}")

    def get_portfolio_history_data(self, user_id: int = 0) -> list:
        """
        Fetches chronological daily portfolio values strictly scoped to user_id
        (zero cross-user leakage).
        """
        try:
            if not os.path.exists(self.db_path):
                return []
            creation_date = self.get_user_creation_date(user_id)
            with self._connect() as conn:
                cursor = conn.cursor()
                if creation_date:
                    rows = cursor.execute(
                        "SELECT date, total_value FROM daily_portfolio_value WHERE user_id = ? AND date >= ? ORDER BY date ASC",
                        (user_id, creation_date),
                    ).fetchall()
                else:
                    rows = cursor.execute(
                        "SELECT date, total_value FROM daily_portfolio_value WHERE user_id = ? ORDER BY date ASC",
                        (user_id,),
                    ).fetchall()
                if not rows:
                    rows = cursor.execute(
                        "SELECT DATE(timestamp) as date, MAX(total_value) as total_value "
                        "FROM portfolio_history WHERE user_id = ? GROUP BY DATE(timestamp) ORDER BY date ASC",
                        (user_id,),
                    ).fetchall()
            return [
                {"date": str(r[0]), "total_value": float(r[1])}
                for r in rows
                if r[0] and r[1] is not None
            ]
        except Exception as e:
            self.logger.error(f"Portfolio history query error: {e}")
            return []

    def get_existing_history_dates(self, user_id: int) -> set:
        """Returns the set of YYYY-MM-DD dates already recorded for user_id."""
        try:
            with self._connect() as conn:
                rows = conn.execute(
                    "SELECT date FROM daily_portfolio_value WHERE user_id = ?",
                    (user_id,),
                ).fetchall()
            return {str(r[0]) for r in rows if r[0]}
        except Exception as e:
            self.logger.error(f"Error fetching existing history dates: {e}")
            return set()

    def insert_reconstructed_history(self, user_id: int, entries: list) -> int:
        """Inserts reconstructed historical snapshots without overwriting existing per-user rows."""
        if not entries:
            return 0
        with _DB_LOCK:
            try:
                count = 0
                with self._connect() as conn:
                    cursor = conn.cursor()
                    for entry in entries:
                        val = entry.get("total_value")
                        dt = entry.get("date")
                        if not dt or val is None:
                            continue
                        cursor.execute(
                            """
                            INSERT OR IGNORE INTO daily_portfolio_value (user_id, date, total_value)
                            VALUES (?, ?, ?)
                            """,
                            (user_id, str(dt), float(val)),
                        )
                        if cursor.rowcount > 0:
                            count += 1
                return count
            except Exception as e:
                self.logger.error(f"Insert reconstructed history error: {e}")
                return 0

