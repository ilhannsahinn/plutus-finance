# -*- coding: utf-8 -*-
"""
Centralized PyInstaller-safe path resolution, atomic UTF-8 JSON I/O, and UTF-8 logging.
Strict compliance with AGENTS.md Rules 6, 10, and 12.
"""
import json
import logging
import os
import sys
import threading

_FILE_LOCKS_GUARD = threading.Lock()
_FILE_LOCKS: dict = {}
_LOGGER_LOCK = threading.Lock()


def get_app_dir() -> str:
    """Returns mutable runtime directory (executable dir when frozen, repo root otherwise)."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def get_resource_dir() -> str:
    """Returns read-only bundled asset directory (sys._MEIPASS when frozen, repo root otherwise)."""
    return getattr(sys, "_MEIPASS", get_app_dir())


def get_resource_path(*parts: str) -> str:
    """Resolves a read-only bundled asset path, falling back to APP_DIR if absent in _MEIPASS."""
    candidate = os.path.join(get_resource_dir(), *parts)
    if os.path.exists(candidate):
        return candidate
    return os.path.join(get_app_dir(), *parts)


def get_app_data_dir() -> str:
    """Returns and ensures the mutable app_data/ directory under APP_DIR."""
    path = os.path.join(get_app_dir(), "app_data")
    os.makedirs(path, exist_ok=True)
    return path


def get_user_data_dir() -> str:
    """Returns and ensures the mutable user_data/ directory under APP_DIR."""
    path = os.path.join(get_app_dir(), "user_data")
    os.makedirs(path, exist_ok=True)
    return path


def _get_lock_for_path(path: str) -> threading.RLock:
    norm = os.path.normcase(os.path.abspath(path))
    with _FILE_LOCKS_GUARD:
        lock = _FILE_LOCKS.get(norm)
        if lock is None:
            lock = threading.RLock()
            _FILE_LOCKS[norm] = lock
        return lock


def atomic_write_json(path: str, data, indent: int = 2) -> bool:
    """
    Atomically writes JSON using UTF-8 encoding via a sibling temporary file and os.replace().
    Thread-safe per target path to prevent corruption under concurrent writes.
    """
    lock = _get_lock_for_path(path)
    with lock:
        parent = os.path.dirname(os.path.abspath(path))
        if parent:
            os.makedirs(parent, exist_ok=True)
        tmp_path = f"{path}.{threading.get_ident()}.tmp"
        try:
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=indent, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, path)
            return True
        except Exception as e:
            get_logger().error(f"Atomic JSON write error ({path}): {e}")
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
            return False


def get_logger(name: str = "plutus.finance") -> logging.Logger:
    """Returns an idempotent UTF-8 file logger writing to app_data/finance_errors.log."""
    logger = logging.getLogger(name)
    with _LOGGER_LOCK:
        log_path = os.path.abspath(os.path.join(get_app_data_dir(), "finance_errors.log"))
        has_target = any(
            isinstance(h, logging.FileHandler)
            and os.path.normcase(getattr(h, "baseFilename", "")) == os.path.normcase(log_path)
            for h in logger.handlers
        )
        if not has_target:
            handler = logging.FileHandler(log_path, encoding="utf-8")
            handler.setLevel(logging.ERROR)
            handler.setFormatter(logging.Formatter("%(asctime)s - %(levelname)s - %(message)s"))
            logger.addHandler(handler)
            logger.setLevel(logging.ERROR)
            logger.propagate = False
    return logger

