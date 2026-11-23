# Plutus (`borsapanelyeni`) — Project Rules & Development Guidelines (AGENTS.md)

This file is automatically loaded (`always_on`) by Antigravity IDE and defines mandatory rules that all AI agents operating in this workspace **must follow without exception**.

---

## 1. Project Scope & Architecture Fundamentals

- **Project Name:** Plutus (Desktop Finance, Portfolio, and BIST/FX/Gold Analysis Platform)
- **Working Directory:** `C:\Users\Administrator\Desktop\projeler\borsapanelyeni`
- **Primary Git Branch:** `borsapanelyeni`
- **Scope Constraint:** This repository belongs **exclusively to the desktop Python/PyQt5 Plutus application**. No files from `plutus-web` or any unrelated projects, games, or websites may be added to this directory.

### Core File Structure
- `main_gui.py`: PyQt5-based main graphical user interface, custom frameless windows/dialogs, charts, portfolio tables, and the floating AI chat assistant.
- `finance_engine.py`: Market data fetching (Yahoo Finance, BIST, Gold, FX), portfolio calculations, dividend logic, SQLite database management (`portfolio_history.db`), and user authentication engine.
- `reporting.py`: ReportLab-based PDF portfolio report generator.
- `Plutus.spec` & `app_icon.ico`: PyInstaller single-file (`Plutus.exe`) packaging configuration and application icon.
- `app_data/`: Application database and persistent cache files (`portfolio_history.db`, `news_cache.json`, `bist100_temettu.json`).
- `user_data/`: Per-user portfolio JSON data files (`ilhan_data.json`, etc.).
- `docs/`: Project documentation and chronological conversation history archive (`PLUTUS_SOHBET_GECMISI.md`).

---

## 2. User-Defined Strict Rules

### A. Architecture & Separation of Concerns
1. **Strict Layering:** Never put raw SQLite queries, Yahoo Finance API calls, or heavy financial calculations inside `main_gui.py`. All data processing and financial logic must live in `finance_engine.py`, while `main_gui.py` strictly handles PyQt5 UI and user interaction.
2. **UI Thread Safety (PyQt5):** Never run network requests, AI chat generation, database writes, or ReportLab PDF generation (`reporting.py`) on the main GUI thread. Offload all blocking operations to `QThread` / `QRunnable` workers and show clear loading states in the UI.
3. **Minimal Diffs:** Only modify files and functions directly relevant to the requested task. Preserve existing PyQt5 layouts, themes, and working features unless explicitly asked to change them.

### B. Financial Precision & Data Integrity
4. **Monetary Precision (`Decimal`):** Never use standard IEEE 754 `float` for portfolio balances, cost basis, P/L, or dividend totals. Use Python's `decimal.Decimal` for all monetary arithmetic and convert to `float` only at the final charting or UI display boundary.
5. **Zero-Division & Missing Data Guards:** Guard all financial ratio calculations (P/E, P/B, dividend yield, return rates) against `ZeroDivisionError` and negative denominators. Display clean `"N/A"` or `"-"` placeholders instead of crashing on missing/invalid market data.
6. **Database & JSON Safety (`app_data/` & `user_data/`):** Always use parameterized SQL queries (`?`) and `with sqlite3.connect(...)` context managers for `portfolio_history.db`. When saving `user_data/*.json` files, write to a temporary file first and atomically replace the target file to prevent corruption.

### C. AI Assistant & Localization
7. **Zero Hallucination Policy:** System prompts for the floating AI chat assistant must strictly force the model to rely *only* on real portfolio and market data provided by `finance_engine.py` and `app_data/`. Forbid fabricating price targets, dividend dates, or financial figures.
8. **Resilience & Turkish UI:** Set explicit timeouts and `try-except` error handling on all external Yahoo Finance and AI API calls; log errors to `finance_errors.log` and show user-friendly Turkish alerts in the UI. Keep all user-facing labels, table headers, PDF reports, and messages in consistent Turkish, while keeping code identifiers and comments in English.

### D. Development Workflow & Packaging
9. **Plan, Execute & Verify:** Present a concise step-by-step plan before making multi-file changes. After edits, verify syntax/imports and ensure `main_gui.py` and `PyInstaller` (`Plutus.spec`) packaging compatibility remain intact.
10. **PyInstaller Path Resolution (`sys._MEIPASS` vs `APP_DIR`):** In single-file `Plutus.exe` builds (`Plutus.spec`), resolve read-only bundled assets (icons, fonts) via `sys._MEIPASS`, but always resolve mutable runtime data (`user_data/`, `app_data/`, `finance_errors.log`) relative to the executable's directory (`os.path.dirname(sys.executable)` when frozen) so user data never vanishes in temporary folders on exit.
11. **Frameless Dialog & Theme Consistency:** Plutus uses custom frameless windows (`Qt.FramelessWindowHint`, `CustomTitleBar`, and a dark obsidian/glassmorphism aesthetic). Never spawn default OS-bordered white `QMessageBox` or `QDialog` instances; all new dialogs and alerts must adhere to the custom frameless styling and the `plutus-ui-craft` skill.
12. **BIST Symbol Normalization & UTF-8/PDF Font Safety:** Enforce `.IS` suffixes for BIST equities, standardized keys for Gold/FX symbols, explicit `encoding="utf-8"` on all file I/O, and Turkish-compatible UTF-8 fonts (` İ, Ş, Ğ, Ü, Ö, Ç `) in all `reporting.py` PDF exports.
13. **API Caching & Rate-Limit Protection (Cache & TTL):** To prevent HTTP 429 rate-limiting from Yahoo Finance and Gemini APIs, bound concurrent requests (`ThreadPoolExecutor` with capped `max_workers`) and preserve the persistent TTL caching mechanism under `app_data/` (`news_cache.json`, `bist100_temettu.json`).
14. **Explicit Permission Required for GitHub Push:** Never run `git push`, force-push, or delete remote branches on GitHub unless the user explicitly instructs you to push. Always keep changes local until the user asks to push.

