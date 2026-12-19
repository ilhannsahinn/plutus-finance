# Secondary Pages & Settings UI Contract (`pages/secondary-and-settings.md`)

> **Override Scope:** Applies strictly to `Dividends`, `Favorites`, `News`, `Assets`, `Market` pages (`ui/main_window.py`), `FavoriteLedgerRow`, `AssetLedgerRow`, `ObsidianToggleSwitch` (`ui/portfolio_widgets.py`), and `SettingsPage` / `SegmentedControl` (`ui/settings_page.py`). Inherits base rules from `../MASTER.md`.

---

## 1. Secondary Ledger Rows (`FavoriteLedgerRow`, `AssetLedgerRow`)

| Element | Contract |
| :--- | :--- |
| **Density Parity** | Optional `compact: bool = False` (`standard: 64px` / avatar `36px`, `compact: 52px` / avatar `32px`). `FinanceApp._on_row_density_changed()` refreshes `Portfolio`, `Favorites` (`favorites_details`), and `Assets` simultaneously. |
| **Dynamic Theme & Live Quotes** | Both rows expose `apply_theme()` and read `get_theme()` / `is_light_mode()`. `FavoriteLedgerRow` status badge uses `build_pill_qss("positive" | "neutral")` (`6px` radius) and change text uses `t['accent_emerald']` / `t['accent_crimson']`. Live quote flash adapts tint alpha for Light/Dark. |
| **Keyboard Accessibility** | Both rows accept `Qt.TabFocus` with a `2px` `accent_cyan` left focus bar. Pressing `Enter` / `Return` emits `chart_requested` (`ticker` on favorites, `mapped_symbol` on assets when available). |

## 2. Secondary Page Actions & Chips (`ui/main_window.py`)

- **Primary CTAs:** `_btn_fav_add` and `_btn_add_asset` use `build_primary_btn_qss()` (`8px` radius, `Qt.TabFocus`, `:focus` ring).
- **Secondary Actions:** `_btn_div_cal` and `_btn_ocr_asset` use `build_ghost_btn_qss()` (`8px` radius, `Qt.TabFocus`).
- **News Page:** `lbl_news_count` uses `build_pill_qss("cyan", rounded=True)` (`999px`). Filter chips use `border-radius: 6px`, `Qt.TabFocus`, and visible `1.5px` `accent_cyan` `:focus` outline.
- **Empty States:** `Favorites`, `Assets`, `Dividends`, `News`, and `Market` handle empty lists/dicts gracefully without raising.

## 3. `SettingsPage`, `SegmentedControl` & `ObsidianToggleSwitch`

- **Card Radii:** `#SettingsHero` and all 6 `#SettingsBento` cards use `border-radius: 12px` (no stray `13px`). `ErrorLogViewerDialog` text area uses `8px` (no stray `9px`).
- **Controls & Focus:**
  - `ObsidianToggleSwitch`: `Qt.TabFocus`, `Space` / `Return` / `Enter` toggle, `1.5px` `accent_cyan` focus ring.
  - `SegmentedControl`: `Qt.TabFocus`, `6px` inner buttons / `8px` outer wrapper, `1.5px` `accent_cyan` `:focus` ring.
  - `SettingsPage` buttons (`btn_hero_backup`, `btn_test_ai`, `_small_btns`, `_accent_btns`, `_link_buttons`) and `ChangePasswordDialog` actions all accept `Qt.TabFocus` with visible `:focus` rings.
  - Inline link buttons (`Değiştir`, `Düzenle`) read `t['accent_cyan']` (`#38BDF8` dark / `#0284C7` light) via `apply_theme()`.
