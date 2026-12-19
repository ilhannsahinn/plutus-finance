# Analytics & Chart Terminals UI Contract (`pages/analytics.md`)

> **Override Scope:** Applies strictly to `PerformanceTab` (`ui/performance_tab.py`) and `ChartDialog` (`ui/chart_dialog.py`). Inherits base color, typography, spacing, and motion rules from `../MASTER.md`.

---

## 1. `PerformanceTab` (Matplotlib `FigureCanvasQTAgg` Bento)

| Element | Contract |
| :--- | :--- |
| **KPI Cards (`#PerfHeroCard`, `#PerfBento`)** | `border-radius: 12px`, gradient stops `bg_card_top → bg_card_bot`, `border-top: border_top_glow`, zero drop shadows. Hero card uses `3px` left accent bound to `t['accent_emerald']` / `t['accent_crimson']`. |
| **Segmented Controls (`mode_wrap`, `period_wrap`)** | Outer `border-radius: 8px`, `32px` height; inner mode/period buttons `border-radius: 6px`, `24px` height, `Qt.TabFocus`, visible `1.5px` `accent_cyan` `:focus` ring. |
| **Cost Basis Pill (`lbl_cost_pill`)** | Uses `build_pill_qss("gold")` (`#FBBF24` dark / `#D97706` light). Visible only in `value` mode when cost basis > 0; hidden in `return` mode or empty history. |
| **KPI Arithmetic & Theme Refresh** | `Decimal` arithmetic boundary preserved. `apply_theme()` re-renders cached KPI details (`_last_kpi_details`) and Matplotlib figure (`_last_history_rows`) so Dark ↔ Light parity stays exact across all text, borders, progress bar track (`t['chart_grid']`), and plot series. |
| **Matplotlib Plot Tokens** | `facecolor=t['chart_bg']`, grid `t['chart_grid']`, line/fill `t['accent_emerald']` / `t['accent_crimson']`, cost ref `t['accent_gold']`, 0% ref & ticks `t['text_muted']`, tooltip surface `bg_surface` (light) / `bg_elevated` (dark), hover marker edge `t['chart_bg']`. |

## 2. `ChartDialog` (Plotly + `QWebEngineView` Terminal)

| Element | Contract |
| :--- | :--- |
| **Window Attributes** | `WA_TranslucentBackground=False`, `WA_DeleteOnClose=True`, `web.page().setBackgroundColor(QColor(t['bg_canvas']))` (zero white flash & Chromium compositing stability on Windows). |
| **Header Bar (`54px`)** | `bg_surface` + `border-bottom: border_hairline`. Symbol badge uses `build_pill_qss("cyan")`. Mode (`Mum`/`Alan`), period (`1A`/`3A`/`6A`/`1Y`), browser (`↗`), and close (`✕`) buttons use `border-radius: 6px`, `Qt.TabFocus`, and `1.5px` `accent_cyan` `:focus` ring. Close hover uses `t['accent_crimson']`. |
| **Plotly Trace Tokens** | Bullish/positive: `t['accent_emerald']`; Bearish/negative: `t['accent_crimson']`; SMA 20 & cost basis line: `t['accent_gold']`; SMA 50: `t['accent_cyan']`; RSI (14): `t['accent_violet']`; RSI 70/30 reference lines adapt alpha/tone for Light/Dark. |
| **Offline & Cleanup Safety** | `_CHROME83_PLOTLY_POLYFILL` + `include_plotlyjs="inline"` saved to unique `app_data/temp/chart_<slug>_<uuid>.html`. `_request_seq` discards stale period replies. `done()`/`closeEvent()` resets `about:blank` and deletes the temp HTML file. |
| **Unit & Accessibility Rules** | `GC=F` / `SI=F` render in `USD/ons` with cost badge hidden; BIST/TRY render in `TL`. Header summary always pairs colors with explicit `+`/`-` signs, high, low, and RSI values. |
| **Offscreen Testing Note** | Production uses real `QWebEngineView`. Automated headless `QT_QPA_PLATFORM=offscreen` unit tests stub `ui.chart_dialog.QWebEngineView` with a lightweight `QWidget` double because Chromium's offscreen compositor aborts (`0xC0000005`) on `show()`/`setHtml()`. |
