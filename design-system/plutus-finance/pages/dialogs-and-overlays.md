# Dialogs, Auth & Overlays UI Contract (`pages/dialogs-and-overlays.md`)

> **Override Scope:** Applies strictly to base frameless dialogs (`ui/widgets.py`), feature dialogs (`ui/dialogs.py`), screenshot OCR import (`ui/ocr_dialog.py`), auth & splash dialogs (`ui/auth_dialogs.py`), floating AI drawer (`ui/chat_widget.py`), and `AIStatusToast` (`ui/portfolio_widgets.py`). Inherits base rules from `../MASTER.md`.

---

## 1. Base Frameless Dialogs & Theme Builders (`ui/theme.py`, `ui/widgets.py`)

| Component | Contract |
| :--- | :--- |
| **QSS Builders** | `build_danger_btn_qss(mode)` and `build_emerald_btn_qss(mode)` added to `ui/theme.py` (`8px` radius, `1.5px` `accent_cyan` `:focus` ring, `:disabled` state, Light/Dark parity). |
| **Base Dialogs** | `PlutusMessageDialog`, `PlutusConfirmDialog`, `PlutusInputDialog`, `PlutusMenu`, `StyledCard`, and `SummaryCard` resolve all surfaces, borders, text, and button styles via `get_theme()` / `build_*_qss()`. Zero static dark constant imports remain in `ui/widgets.py`. |
| **Focus Parity** | All interactive dialog buttons use `Qt.TabFocus`. |

## 2. Feature Dialogs (`ui/dialogs.py`)

- **`AddStockDialog`, `EditStockDialog`, `AddAssetDialog`:** Primary save CTAs use `build_primary_btn_qss()`; inputs use `build_input_qss()`; labels use `get_theme()['text_secondary']`.
- **`AIReportDialog`:** `DialogShell` uses `t['bg_surface']`, `t['border_strong']`, `t['border_top_glow']`, and `14px` radius. Metric strip cards, verdict banner, Bento 2×2 cards, timestamp pill, and fallback frame adapt dynamically to Dark/Light modes. Scrollbars use `build_scrollbar_qss()`, action buttons use `build_ghost_btn_qss()` / `build_primary_btn_qss()`. Close (`btn_x`), `Kopyala`, `Grafiği Aç`, and `Kapat` all use `Qt.TabFocus`.
- **`DividendCalendarDialog`:** `DialogShell` uses `t['bg_surface']` (`14px` radius). KPI tiles, month-grouped rows (`DivRow` / `DivRowPaid`), filter chips, search input, and scrollbars are rendered dynamically via `get_theme()` / `build_scrollbar_qss()`. `btn_refresh`, `btn_close`, and filter chips use `Qt.TabFocus`.
- **`CommandPaletteDialog`:** 2-pane `DialogShell` uses `t['bg_surface']`, `accent_violet` / `accent_cyan` top highlight, and `14px` radius. Search bar, `ESC` badge, list rows, divider, preview pane, footer, and quick-action buttons (`btn_chart`, `btn_ai`, `btn_ed`, `btn_run`) all use theme tokens and `Qt.TabFocus`.

## 3. Screenshot OCR Import (`ui/ocr_dialog.py`)

- `ScreenshotImportDialog` tokenizes its 6-column `QTableWidget`, `QHeaderView::section`, `ScreenshotDropZone`, and buttons (`build_ghost_btn_qss()`, `build_emerald_btn_qss()`).
- All interactive buttons accept `Qt.TabFocus`. Zero static dark constant imports remain.

## 4. Auth & Splash Flows (`ui/auth_dialogs.py`)

- `LogoutDialog`, `_RemoveProfileDialog`, and `LoginDialog` shells use `t['bg_surface']`, `t['border_strong']`, and `accent_crimson` / `border_top_glow` accents (`14px`–`18px` radius).
- `_AuthInputRow`, `_ObsidianCheckBox`, `_ProfilePillButton`, `_EyeToggleButton`, password strength meter, dividers, and splash screen painter read `get_theme()` dynamically.
- All interactive buttons (`btn_no`, `btn_yes`, `btn_cancel`, `btn_hide`, `btn_del`, eye toggle, profile pills, carousel dots, window controls) use `Qt.TabFocus`.
- Existing `QPropertyAnimation` handles (`self._pill_anims`, `self._fade_anim`, `self._shake_anim`) remain retained on `self`.

## 5. Floating AI Drawer & Status Toast (`ui/chat_widget.py`, `ui/portfolio_widgets.py`)

- **`AIChatWidget`:** `apply_theme()` styles `self._btn_close` and `self._btn_rm_img` with `t['accent_crimson']` hover and `:focus` rings. `toggle_drawer()` guards against re-entrant animations while active; `Esc` closes the drawer via `eventFilter` on `self.chat_frame`.
- **`AIStatusToast`:** `btn_cancel` uses `Qt.TabFocus`, theme-aware `t['text_secondary']` / `t['accent_crimson']`, and a `1.5px` `accent_cyan` `:focus` ring.

## 6. Global Zero-Static-Import Regression Guard

- `tests/ui/test_theme_tokens.py::TestThemeTokens::test_zero_static_dark_constants_imported_outside_theme` parses every `ui/*.py` file (except `ui/theme.py`) with Python `ast` and fails if any of the 21 legacy static dark constants are imported from `theme`.
- Backward-compatible static constant definitions inside `ui/theme.py` remain untouched.
