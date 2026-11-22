---
name: plutus-ui-craft
description: Design modern, bespoke, smooth-animated fintech interfaces in PyQt5 (QSS + QPropertyAnimation) and HTML charts without generic AI templates or UI lag.
---

# Plutus Bespoke Fintech UI & Smooth Animation Standards

## 1. Anti-Generic ("No AI-Slop") Visual Direction
- **Aesthetic Inspiration:** Follow modern institutional fintech terminals (TradingView, Linear, Robinhood Web) — deep obsidian/slate surfaces (`#0B0E14`, `#121721`, `#18202C`) with subtle 1px hairline borders (`rgba(255, 255, 255, 0.07)`) instead of thick neon borders or muddy `#1e1e1e` gray boxes.
- **Typography & Numbers:** Always enforce monospace or tabular-nums (`font-variant-numeric: tabular-nums`, e.g., `JetBrains Mono`, `Consolas`, `Segoe UI`) for prices, percentages, and portfolio tables so numbers never jitter when updating live.
- **Semantic Financial Palette:** Use refined, desaturated emerald (`#10B981`) for gains and coral-crimson (`#EF4444`) for losses — never harsh `#00FF00` or `#FF0000`.
- **Custom Scrollbars & Controls:** Never leave default OS scrollbars, combo boxes, or table headers unstyled. Style thin, sleek QSS scrollbars (`6px` width) and borderless hover-highlight table rows.

## 2. Zero-Lag ("Kasmayan") PyQt5 Animation Rules
- **Avoid Heavy Graphics Effects:** NEVER attach `QGraphicsDropShadowEffect` or `QGraphicsOpacityEffect` to multiple cards, list items, or scrolling widgets (causes severe CPU repaint lag in PyQt5). Simulate elevation using layered background tones and top-edge highlight borders (`border-top: 1px solid rgba(255,255,255,0.12)`).
- **Smooth Native Transitions:** Use `QPropertyAnimation` with `QEasingCurve.OutCubic` or `QEasingCurve.OutQuart` (duration `180ms–260ms`) for sidebar expand/collapse, floating AI assistant drawer slide-in, tab indicator transitions, and hover micro-interactions.
- **Throttle & Batch Updates:** Never trigger full QSS repolishing (`style().unpolish()` / `polish()`) inside loops or live ticker callbacks. Update only changed cell values or chart datasets.

## 3. Charting (`temp_chart.html`) & Custom Titlebar
- Keep `temp_chart.html` background seamlessly matched to the PyQt5 container (`#0B0E14`) with smooth crosshair tooltips, subtle gradient area fills, and zero white flash on load (`QWebEngineView` background set to `Qt.transparent` or `#0B0E14`).
- Ensure custom frameless window controls (minimize, maximize, close) have smooth hover transitions and clean rounded corners.

