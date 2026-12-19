# Portfolio Page UI Contract (`pages/portfolio.md`)

> **Override Scope:** Applies strictly to `LeftSidebar`, `CustomTitleBar`, `_build_portfolio_page()`, `StockLedgerRow`, `AllocationBar`, `PortfolioDonutWidget`, and `PortfolioSummaryPanel`. Inherits all base color, typography, and motion rules from `../MASTER.md`.

---

## 1. Portfolio-Specific Geometry Overrides

| Surface / Element | Contract Value | Notes |
| :--- | :--- | :--- |
| **`HeroCard` Primary Balance (`lbl_info`)** | `32px`, `weight: 800`, `MONO_FONT` | Intentional focal exception above `MASTER.md`'s `20px` page-header scale. |
| **`HeroCard` Shell** | `build_hero_card_qss(object_name="HeroCard")` | `border-radius: 14px`, `border-top` glow, zero drop shadow. |
| **`LedgerCard` Shell** | `build_ledger_card_qss(object_name="LedgerCard")` | `border-radius: 14px`, `1px solid border_hairline`. |
| **Ledger Column Header Stride** | Avatar pad `52px`, `DAĞILIM` `112px`, Actions slot `122px` | Must stay locked to `StockLedgerRow` child widths so tabular numbers never jitter on hover/focus. |
| **`StockLedgerRow` Height — `standard`** | `68px` fixed, padding `(18, 10, 16, 10)` | `MonogramAvatar(size=38)`, ticker `13.5px`, value `14px`. |
| **`StockLedgerRow` Height — `compact`** | `52px` fixed, padding `(18, 5, 16, 5)` | `MonogramAvatar(size=32)`, ticker `12.5px`, value `13px`. |
| **Currency Pill (`_curr_pill`)** | `160x34px`, outer `border-radius: 8px`, inner buttons `6px` | `TRY` (`44px`), `USD` (`44px`), `ALTIN` (`56px`). |
| **Search Trigger (`_btn_search`)** | `build_search_trigger_qss()`, `height: 36px`, `border-radius: 8px` | `Ctrl+K` kbd badge uses `border-radius: 6px`, `9.5px`, `MONO_FONT`. |
| **`combo_port_sort`** | `apply_combo_view()` mandatory | `_ObsidianComboView` + `_ComboItemDelegate(row_height=34)`. |

## 2. Dynamic Theme & Zero-Flicker Live Quote Contract

- **No static dark constants:** `PortfolioDonutWidget`, `PortfolioSummaryPanel`, `AllocationBar`, `StockLedgerRow`, `SidebarNavButton`, and `VectorIconButton` MUST read `get_theme()` / `is_light_mode()` / `build_pill_qss()` at paint and theme-switch time.
- **Live `apply_theme()` propagation:** `FinanceApp.apply_theme()` invokes `row.apply_theme()` on every active widget in `self._stock_rows` without destroying rows or clearing `_analyzing` / `_hovered` state.
- **In-place live updates:** `StockLedgerRow.update_live_quote()` updates only text, pill semantics, weight, and optional `360ms` background flash; never calls `style().unpolish()` / `polish()`.
- **Privacy mode persistence:** `Ctrl+H` mask (`••••••`) remains enforced across `Dark ↔ Light` transitions.

## 3. Keyboard & Accessibility Contract

- **Focusable controls (`Qt.TabFocus`):** `_btn_search`, `SidebarNavButton`, `btn_live_toggle`, `btn_refresh`, `btn_settings`, `btn_logout`, `currency_buttons`, `_btn_ocr_port`, `btn_report_menu`, `_btn_add_stock`, `btn_privacy`, `StockLedgerRow`, and interactive `VectorIconButton` instances.
- **Decorative icons (`Qt.NoFocus`):** `s_ico` inside `_btn_search` remains non-focusable (`WA_TransparentForMouseEvents`).
- **Focus indicator:** Visible `1.5px` `accent_cyan` border/outline across both Dark and Light modes.
- **Row keyboard activation:** `StockLedgerRow` reveals action buttons on both hover and focus; pressing `Enter` / `Return` emits `chart_requested(ticker)`.
- **Non-color P/L cues:** Daily pills and P/L labels pair semantic emerald/crimson with explicit `+` / `-` signs.
