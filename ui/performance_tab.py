# -*- coding: utf-8 -*-
"""
Layer 3 Portfolio Performance Tab (PerformanceTab) — Bento Pro Terminal Edition.
Encapsulates the 3-column Bento KPI strip (exact Decimal net return + win-rate progress bar,
daily change + historical peak, daily best/worst movers) and an interactive Matplotlib chart
supporting Değer / Getiri (%) modes, period filters (1A / 3A / 1Y / TÜM), gapless date spacing
(no 7-month dead horizontal flats), cost-basis reference line, Turkish month ticks, and hover tooltips.
Consumes pre-fetched history rows from UpdateWorker — ZERO SQLite queries on the GUI thread (Rule 1 & 2).
"""
from decimal import Decimal, ROUND_HALF_UP

from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter
import numpy as np
import pandas as pd

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from core.paths import get_logger
from core.portfolio_math import to_decimal
from ui.portfolio_widgets import MiniProgressBar
from ui.theme import (
    MONO_FONT,
    SANS_FONT,
    build_pill_qss,
    get_theme,
    is_light_mode,
)

_LOGGER = get_logger("plutus.ui.performance")

_TR_MONTHS = {
    1: "Oca", 2: "Şub", 3: "Mar", 4: "Nis", 5: "May", 6: "Haz",
    7: "Tem", 8: "Ağu", 9: "Eyl", 10: "Eki", 11: "Kas", 12: "Ara",
}


def _fmt_tr_num(val: float, decimals: int = 2) -> str:
    raw = f"{val:,.{decimals}f}"
    return raw.replace(",", "_").replace(".", ",").replace("_", ".")


def _fmt_tr_date(dt, include_year: bool = False) -> str:
    m = _TR_MONTHS.get(dt.month, str(dt.month))
    if include_year:
        return f"{dt.day:02d} {m} {dt.year}"
    return f"{dt.day:02d} {m}"


def _fmt_compact_axis(val: float, unit_sym: str, base_currency: str) -> str:
    if base_currency == "GOLD":
        return f"{_fmt_tr_num(val, 1)} {unit_sym}"
    abs_v = abs(val)
    if abs_v >= 1_000_000:
        return f"{_fmt_tr_num(val / 1_000_000, 2)}M"
    if abs_v >= 10_000:
        return f"{_fmt_tr_num(val / 1_000, 0)}B"
    if abs_v >= 1_000:
        return f"{_fmt_tr_num(val / 1_000, 1)}B"
    return f"{_fmt_tr_num(val, 0)}"


class PerformanceTab(QWidget):
    """Bento Pro Terminal performance analytics panel with interactive multi-mode chart."""

    def __init__(self, parent=None):
        super().__init__(parent)
        t = get_theme()
        self._hist_cid = None
        self._chart_mode = "value"   # "value" | "return"
        self._period = "ALL"         # "1M" | "3M" | "1Y" | "ALL"
        self._last_history_rows = []
        self._last_divisor = 1.0
        self._last_unit_sym = "TL"
        self._last_base_currency = "TRY"
        self._total_cost_tl = Decimal("0.00")
        self._format_currency_fn = None
        self._last_kpi_details = None
        self._last_pl_positive = True
        self._last_daily_positive = True
        self._last_win_ratio = 0.0

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        # ── Top 3-Column Bento KPI Strip ──
        kpi_grid = QGridLayout()
        kpi_grid.setContentsMargins(0, 0, 0, 0)
        kpi_grid.setSpacing(14)
        kpi_grid.setColumnStretch(0, 13)
        kpi_grid.setColumnStretch(1, 10)
        kpi_grid.setColumnStretch(2, 10)

        # Card 1: Hero Total Net Return + Win-Rate Progress Bar
        self.hero_pl_card = QFrame()
        self.hero_pl_card.setObjectName("PerfHeroCard")
        self.hero_pl_card.setMinimumHeight(106)
        self._set_hero_border_color(t["accent_emerald"])
        c1 = QVBoxLayout(self.hero_pl_card)
        c1.setContentsMargins(18, 14, 18, 14)
        c1.setSpacing(6)

        lbl_h1 = QLabel("TOPLAM NET GETİRİ")
        lbl_h1.setStyleSheet(
            f"color: {t['text_muted']}; font-size: 10px; font-weight: 800; letter-spacing: 1.2px; "
            f"font-family: {SANS_FONT}; background: transparent; border: none;"
        )
        c1.addWidget(lbl_h1)

        val_row = QHBoxLayout()
        val_row.setSpacing(8)
        self.lbl_total_pl = QLabel("Yükleniyor...")
        self.lbl_total_pl.setStyleSheet(
            f"color: {t['text_primary']}; font-size: 20px; font-weight: 800; font-family: {MONO_FONT}; "
            "background: transparent; border: none;"
        )
        self.lbl_total_pl_pct = QLabel("")
        self.lbl_total_pl_pct.setVisible(False)
        val_row.addWidget(self.lbl_total_pl)
        val_row.addWidget(self.lbl_total_pl_pct, 0, Qt.AlignVCenter)
        val_row.addStretch()
        c1.addLayout(val_row)

        win_row = QHBoxLayout()
        win_row.setSpacing(10)
        self.lbl_win_ratio = QLabel("Kârda 0/0")
        self.lbl_win_ratio.setMinimumWidth(84)
        self.lbl_win_ratio.setStyleSheet(
            f"color: {t['text_secondary']}; font-size: 11px; font-weight: 600; font-family: {MONO_FONT}; "
            "background: transparent; border: none;"
        )
        self.win_bar = MiniProgressBar(0.0, fg_color=t["accent_emerald"], height=5, parent=self.hero_pl_card)
        win_row.addWidget(self.lbl_win_ratio)
        win_row.addWidget(self.win_bar, 1)
        c1.addLayout(win_row)
        kpi_grid.addWidget(self.hero_pl_card, 0, 0)

        # Card 2: Daily Change + Historical Peak Value
        self.card_daily = QFrame()
        self.card_daily.setObjectName("PerfBento")
        self.card_daily.setMinimumHeight(106)
        c2 = QVBoxLayout(self.card_daily)
        c2.setContentsMargins(18, 14, 18, 14)
        c2.setSpacing(6)

        self.lbl_h1 = lbl_h1
        self.lbl_h2 = QLabel("GÜNLÜK DEĞİŞİM")
        self.lbl_h2.setStyleSheet(
            f"color: {t['text_muted']}; font-size: 10px; font-weight: 800; letter-spacing: 1.2px; "
            f"font-family: {SANS_FONT}; background: transparent; border: none;"
        )
        self.lbl_daily_pl = QLabel("Yükleniyor...")
        self.lbl_daily_pl.setStyleSheet(
            f"color: {t['text_primary']}; font-size: 19px; font-weight: 800; font-family: {MONO_FONT}; "
            "background: transparent; border: none;"
        )
        self.lbl_peak = QLabel("Zirve: —")
        self.lbl_peak.setStyleSheet(
            f"color: {t['text_secondary']}; font-size: 11px; font-weight: 600; font-family: {MONO_FONT}; "
            "background: transparent; border: none;"
        )
        c2.addWidget(self.lbl_h2)
        c2.addWidget(self.lbl_daily_pl)
        c2.addWidget(self.lbl_peak)
        kpi_grid.addWidget(self.card_daily, 0, 1)

        # Card 3: Daily Leader / Laggard Movers
        self.card_movers = QFrame()
        self.card_movers.setObjectName("PerfBento")
        self.card_movers.setMinimumHeight(106)
        c3 = QVBoxLayout(self.card_movers)
        c3.setContentsMargins(18, 14, 18, 14)
        c3.setSpacing(6)

        self.lbl_h3 = QLabel("GÜNÜN LİDER / DİP")
        self.lbl_h3.setStyleSheet(
            f"color: {t['text_muted']}; font-size: 10px; font-weight: 800; letter-spacing: 1.2px; "
            f"font-family: {SANS_FONT}; background: transparent; border: none;"
        )
        self.lbl_best = QLabel("▲  —")
        self.lbl_best.setStyleSheet(
            f"color: {t['text_primary']}; font-size: 13.5px; font-weight: 700; font-family: {MONO_FONT}; "
            "background: transparent; border: none;"
        )
        self.lbl_worst = QLabel("▼  —")
        self.lbl_worst.setStyleSheet(
            f"color: {t['text_primary']}; font-size: 13.5px; font-weight: 700; font-family: {MONO_FONT}; "
            "background: transparent; border: none;"
        )
        c3.addWidget(self.lbl_h3)
        c3.addWidget(self.lbl_best)
        c3.addWidget(self.lbl_worst)
        kpi_grid.addWidget(self.card_movers, 0, 2)

        layout.addLayout(kpi_grid)

        # ── Interactive Bento Chart Card ──
        self.chart_card = QFrame()
        self.chart_card.setObjectName("PerfBento")
        cc_lay = QVBoxLayout(self.chart_card)
        cc_lay.setContentsMargins(16, 14, 16, 12)
        cc_lay.setSpacing(10)

        # Controls Row: Left Mode Segmented Toggle + Right Period Segmented Toggle
        ctrl_row = QHBoxLayout()
        ctrl_row.setSpacing(10)

        self.mode_wrap = QFrame()
        self.mode_wrap.setFixedHeight(32)
        mw_lay = QHBoxLayout(self.mode_wrap)
        mw_lay.setContentsMargins(3, 3, 3, 3)
        mw_lay.setSpacing(2)

        self.btn_mode_val = QPushButton("Değer (TL)")
        self.btn_mode_val.setMinimumWidth(112)
        self.btn_mode_ret = QPushButton("Getiri (%)")
        for btn, mode in ((self.btn_mode_val, "value"), (self.btn_mode_ret, "return")):
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFocusPolicy(Qt.TabFocus)
            btn.setFixedHeight(24)
            btn.clicked.connect(lambda _, m=mode: self._set_chart_mode(m))
            mw_lay.addWidget(btn)
        ctrl_row.addWidget(self.mode_wrap)

        self.lbl_cost_pill = QLabel("")
        self.lbl_cost_pill.setVisible(False)
        ctrl_row.addWidget(self.lbl_cost_pill)
        ctrl_row.addStretch()

        self.period_wrap = QFrame()
        self.period_wrap.setFixedHeight(32)
        pw_lay = QHBoxLayout(self.period_wrap)
        pw_lay.setContentsMargins(3, 3, 3, 3)
        pw_lay.setSpacing(2)

        self._period_btns = {}
        for code, lbl_txt in (("1M", "1A"), ("3M", "3A"), ("1Y", "1Y"), ("ALL", "TÜM")):
            b = QPushButton(lbl_txt)
            b.setCursor(Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.TabFocus)
            b.setFixedHeight(24)
            b.clicked.connect(lambda _, c=code: self._set_period(c))
            pw_lay.addWidget(b)
            self._period_btns[code] = b
        ctrl_row.addWidget(self.period_wrap)
        cc_lay.addLayout(ctrl_row)

        self.hist_fig = Figure(figsize=(12, 4.8), facecolor=t["chart_bg"])
        self.hist_canvas = FigureCanvas(self.hist_fig)
        self.hist_canvas.setMinimumHeight(410)
        self.hist_canvas.setStyleSheet("background: transparent; border: none;")
        cc_lay.addWidget(self.hist_canvas, 1)

        layout.addWidget(self.chart_card, 1)
        self._hero_accent_hex = t["accent_emerald"]
        self.apply_theme()

    def _bento_qss(self) -> str:
        t = get_theme()
        return (
            f"QFrame#PerfBento {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, "
            f"stop:0 {t['bg_card_top']}, stop:1 {t['bg_card_bot']}); "
            f"border: 1px solid {t['border_hairline']}; border-top: 1px solid {t['border_top_glow']}; "
            "border-radius: 12px; }"
        )

    def _set_hero_border_color(self, accent_hex: str):
        self._hero_accent_hex = accent_hex
        t = get_theme()
        self.hero_pl_card.setStyleSheet(
            f"QFrame#PerfHeroCard {{ "
            f"background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {t['bg_card_top']}, stop:1 {t['bg_card_bot']}); "
            f"border: 1px solid {t['border_hairline']}; "
            f"border-top: 1px solid {t['border_top_glow']}; "
            f"border-left: 3px solid {accent_hex}; border-radius: 12px; }}"
        )

    def _sync_toggle_styles(self):
        t = get_theme()
        light = is_light_mode()
        act_qss = (
            "QPushButton { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, "
            f"stop:0 {'rgba(2, 132, 199, 0.16)' if light else 'rgba(56, 189, 248, 0.24)'}, "
            f"stop:1 {'rgba(124, 58, 237, 0.16)' if light else 'rgba(139, 92, 246, 0.24)'}); "
            f"color: {t['text_primary']}; border: 1px solid rgba(139, 92, 246, 0.48); border-radius: 6px; "
            f"padding: 0 11px; font-size: 11px; font-weight: 800; font-family: {SANS_FONT}; }} "
            f"QPushButton:focus {{ border: 1.5px solid {t['accent_cyan']}; outline: none; }}"
        )
        idle_qss = (
            f"QPushButton {{ background: transparent; color: {t['text_muted']}; border: 1px solid transparent; border-radius: 6px; "
            f"padding: 0 11px; font-size: 11px; font-weight: 700; font-family: {SANS_FONT}; }} "
            f"QPushButton:hover {{ color: {t['text_primary']}; background: {t['bg_elevated']}; }} "
            f"QPushButton:focus {{ border: 1.5px solid {t['accent_cyan']}; outline: none; }}"
        )
        self.btn_mode_val.setStyleSheet(act_qss if self._chart_mode == "value" else idle_qss)
        self.btn_mode_ret.setStyleSheet(act_qss if self._chart_mode == "return" else idle_qss)
        for code, btn in self._period_btns.items():
            btn.setStyleSheet(act_qss if code == self._period else idle_qss)

    def apply_theme(self):
        t = get_theme()
        bento = self._bento_qss()
        hero_clr = t["accent_emerald"] if self._last_pl_positive else t["accent_crimson"]
        self._set_hero_border_color(hero_clr)
        for card in (self.card_daily, self.card_movers, self.chart_card):
            card.setStyleSheet(bento)
        seg_wrap_qss = f"QFrame {{ background: {t['bg_input']}; border: 1px solid {t['border_strong']}; border-radius: 8px; }}"
        self.mode_wrap.setStyleSheet(seg_wrap_qss)
        self.period_wrap.setStyleSheet(seg_wrap_qss)
        self.lbl_cost_pill.setStyleSheet(build_pill_qss("gold"))
        for h in (self.lbl_h1, self.lbl_h2, self.lbl_h3):
            h.setStyleSheet(
                f"color: {t['text_muted']}; font-size: 10px; font-weight: 800; letter-spacing: 1.2px; "
                f"font-family: {SANS_FONT}; background: transparent; border: none;"
            )
        self.lbl_win_ratio.setStyleSheet(
            f"color: {t['text_secondary']}; font-size: 11px; font-weight: 600; font-family: {MONO_FONT}; "
            "background: transparent; border: none;"
        )
        self.lbl_peak.setStyleSheet(
            f"color: {t['text_secondary']}; font-size: 11px; font-weight: 600; font-family: {MONO_FONT}; "
            "background: transparent; border: none;"
        )
        self.win_bar._track_color.setNamedColor(t["chart_grid"])
        self.win_bar.update()
        self._sync_toggle_styles()
        if self._last_kpi_details is not None and self._format_currency_fn is not None:
            self.update_kpis(self._last_kpi_details, self._format_currency_fn)
        else:
            self.lbl_total_pl.setStyleSheet(
                f"color: {t['text_primary']}; font-size: 20px; font-weight: 800; font-family: {MONO_FONT}; "
                "background: transparent; border: none;"
            )
            self.lbl_daily_pl.setStyleSheet(
                f"color: {t['text_primary']}; font-size: 19px; font-weight: 800; font-family: {MONO_FONT}; "
                "background: transparent; border: none;"
            )
            self.lbl_best.setStyleSheet(
                f"color: {t['text_primary']}; font-size: 13.5px; font-weight: 700; font-family: {MONO_FONT}; "
                "background: transparent; border: none;"
            )
            self.lbl_worst.setStyleSheet(
                f"color: {t['text_primary']}; font-size: 13.5px; font-weight: 700; font-family: {MONO_FONT}; "
                "background: transparent; border: none;"
            )
        if self._last_history_rows:
            self._redraw_cached()
        else:
            self.hist_fig.patch.set_facecolor(t["chart_bg"])
            self.hist_canvas.draw_idle()

    def _set_chart_mode(self, mode: str):
        if mode == self._chart_mode:
            return
        self._chart_mode = mode
        self._sync_toggle_styles()
        self._redraw_cached()

    def _set_period(self, code: str):
        if code == self._period:
            return
        self._period = code
        self._sync_toggle_styles()
        self._redraw_cached()

    def _redraw_cached(self):
        self.update_history_chart(
            self._last_history_rows,
            self._last_divisor,
            self._last_unit_sym,
            self._last_base_currency,
        )

    def update_kpis(self, details: list, format_currency_fn):
        """Updates the 3 Bento KPI cards using exact Decimal arithmetic."""
        t = get_theme()
        light = is_light_mode()
        self._last_kpi_details = list(details or [])
        self._format_currency_fn = format_currency_fn
        total_pl = Decimal("0.00")
        total_cost = Decimal("0.00")
        daily_pl = Decimal("0.00")
        winners = 0
        total_count = 0
        best_stock = {"ticker": "-", "pct": None}
        worst_stock = {"ticker": "-", "pct": None}

        for item in details or []:
            pl_d = to_decimal(item.get("profit_loss", 0), "0")
            cost_d = to_decimal(item.get("cost", 0), "0")
            price_d = to_decimal(item.get("price", 0), "0")
            prev_d = to_decimal(item.get("previous_close", item.get("price", 0)), "0")
            lot_d = to_decimal(item.get("lot", 0), "0")

            total_pl += pl_d
            total_cost += cost_d * lot_d
            daily_pl += (price_d - prev_d) * lot_d
            total_count += 1
            if pl_d >= Decimal("0"):
                winners += 1

            if prev_d > Decimal("0"):
                pct = float(((price_d - prev_d) / prev_d) * Decimal("100"))
                clean = str(item.get("ticker", "")).replace(".IS", "")
                if best_stock["pct"] is None or pct > best_stock["pct"]:
                    best_stock = {"ticker": clean, "pct": pct}
                if worst_stock["pct"] is None or pct < worst_stock["pct"]:
                    worst_stock = {"ticker": clean, "pct": pct}

        self._total_cost_tl = total_cost

        # Hero Card 1: Total P/L + Return % Pill + Win-Rate Bar
        pl_pos = total_pl >= Decimal("0")
        self._last_pl_positive = pl_pos
        pl_clr = t["accent_emerald"] if pl_pos else t["accent_crimson"]
        self._set_hero_border_color(pl_clr)
        self.lbl_total_pl.setText(format_currency_fn(float(total_pl), signed=True))
        self.lbl_total_pl.setStyleSheet(
            f"color: {pl_clr}; font-size: 20px; font-weight: 800; font-family: {MONO_FONT}; "
            "background: transparent; border: none;"
        )

        if total_cost > Decimal("0"):
            ret_pct = float(((total_pl / total_cost) * Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
            sign = "+" if ret_pct >= 0 else "-"
            if ret_pct >= 0:
                pill_fg = t["accent_emerald"]
                bg_pill = "rgba(5, 150, 105, 0.14)" if light else "rgba(16, 185, 129, 0.16)"
            else:
                pill_fg = t["accent_crimson"] if light else "#F87171"
                bg_pill = "rgba(220, 38, 38, 0.14)" if light else "rgba(239, 68, 68, 0.16)"
            self.lbl_total_pl_pct.setText(f"{sign}%{_fmt_tr_num(abs(ret_pct), 2)}")
            self.lbl_total_pl_pct.setStyleSheet(
                f"color: {pill_fg}; background: {bg_pill}; border-radius: 999px; padding: 2px 9px; "
                f"font-size: 11px; font-weight: 800; font-family: {MONO_FONT}; border: none;"
            )
            self.lbl_total_pl_pct.setVisible(True)
        else:
            self.lbl_total_pl_pct.setVisible(False)

        self.lbl_win_ratio.setText(f"Kârda {winners}/{total_count}")
        ratio = (winners / total_count) if total_count > 0 else 0.0
        self._last_win_ratio = ratio
        self.win_bar.set_ratio(ratio, fg_color=t["accent_emerald"] if ratio >= 0.5 else t["accent_gold"])

        # Card 2: Daily P/L
        self._last_daily_positive = daily_pl >= Decimal("0")
        d_clr = t["accent_emerald"] if self._last_daily_positive else t["accent_crimson"]
        self.lbl_daily_pl.setText(format_currency_fn(float(daily_pl), signed=True))
        self.lbl_daily_pl.setStyleSheet(
            f"color: {d_clr}; font-size: 19px; font-weight: 800; font-family: {MONO_FONT}; "
            "background: transparent; border: none;"
        )

        # Card 3: Best / Worst Daily Movers
        def _fmt_mover(prefix: str, item_d: dict, icon_clr: str) -> str:
            if item_d["pct"] is None:
                return f"<span style='color:{t['text_muted']};'>{prefix}  —</span>"
            p = item_d["pct"]
            p_clr = t["accent_emerald"] if p >= 0 else t["accent_crimson"]
            p_sign = "+" if p >= 0 else "-"
            return (
                f"<span style='color:{icon_clr};'>{prefix}</span>&nbsp;&nbsp;"
                f"<span style='color:{t['text_primary']}; font-weight:800;'>{item_d['ticker']}</span>&nbsp;&nbsp;"
                f"<span style='color:{p_clr}; font-weight:700;'>{p_sign}%{_fmt_tr_num(abs(p), 2)}</span>"
            )

        self.lbl_best.setText(_fmt_mover("▲", best_stock, t["accent_emerald"]))
        self.lbl_worst.setText(_fmt_mover("▼", worst_stock, t["accent_crimson"]))

    def update_history_chart(self, history_rows: list, divisor: float, unit_sym: str, base_currency: str):
        """Renders pre-fetched daily portfolio history rows in the active mode, period, and currency."""
        self._last_history_rows = list(history_rows or [])
        self._last_divisor = float(divisor or 1.0)
        self._last_unit_sym = unit_sym or "TL"
        self._last_base_currency = base_currency or "TRY"
        self.btn_mode_val.setText(f"Değer ({self._last_unit_sym})")

        try:
            t = get_theme()
            self.hist_fig.clear()
            bg_plot = t["chart_bg"]
            grid_clr = t["chart_grid"]
            self.hist_fig.patch.set_facecolor(bg_plot)

            if not self._last_history_rows:
                ax = self.hist_fig.add_subplot(111, facecolor=bg_plot)
                ax.text(
                    0.5, 0.5,
                    "Grafik için yeterli geçmiş veri yok.\nPortföyünüz güncellendikçe performans eğrisi oluşacaktır.",
                    color=t["text_muted"], ha="center", va="center", fontsize=11, transform=ax.transAxes,
                )
                ax.axis("off")
                self.lbl_peak.setText("Zirve: —")
                self.lbl_cost_pill.setVisible(False)
                self.hist_canvas.draw_idle()
                return

            df = pd.DataFrame(self._last_history_rows)
            df["dt"] = pd.to_datetime(df["date"], errors="coerce")
            df = df.dropna(subset=["dt"]).sort_values("dt").reset_index(drop=True)
            if df.empty:
                return

            div = self._last_divisor if self._last_divisor > 0 else 1.0
            df["val"] = df["total_value"].astype(float) / div

            # Update Peak KPI from full history
            peak_val = float(df["val"].max())
            fmt_dec = 2 if self._last_base_currency == "GOLD" else 0
            self.lbl_peak.setText(f"Zirve: {_fmt_tr_num(peak_val, fmt_dec)} {self._last_unit_sym}")

            # Apply period window filter
            max_dt = df["dt"].iloc[-1]
            if self._period == "1M":
                win_df = df[df["dt"] >= max_dt - pd.Timedelta(days=31)]
            elif self._period == "3M":
                win_df = df[df["dt"] >= max_dt - pd.Timedelta(days=92)]
            elif self._period == "1Y":
                win_df = df[df["dt"] >= max_dt - pd.Timedelta(days=366)]
            else:
                win_df = df

            if len(win_df) < 2:
                win_df = df
            win_df = win_df.reset_index(drop=True)

            dates = win_df["dt"].tolist()
            raw_vals = win_df["val"].values.astype(float)
            prev_vals = pd.Series(raw_vals).shift(1)
            daily_pcts = ((pd.Series(raw_vals) - prev_vals) / prev_vals.replace(0, float("nan")) * 100.0).fillna(0.0).values

            if self._chart_mode == "return":
                base_v = raw_vals[0] if raw_vals[0] > 0 else 1.0
                y_vals = ((raw_vals - base_v) / base_v) * 100.0
            else:
                y_vals = raw_vals

            # Use gapless integer X coordinates so missing calendar months never create flat dead stretches
            x_idx = np.arange(len(y_vals), dtype=float)
            ax = self.hist_fig.add_subplot(111, facecolor=bg_plot)

            is_up = (y_vals[-1] >= y_vals[0]) if len(y_vals) >= 2 else True
            line_clr = t["accent_emerald"] if is_up else t["accent_crimson"]
            fill_top_clr = line_clr

            y_min_data = float(np.min(y_vals))
            y_max_data = float(np.max(y_vals))

            # Cost basis horizontal reference line (only in Value mode when valid)
            cost_in_unit = float(self._total_cost_tl) / div if self._total_cost_tl > Decimal("0") else 0.0
            show_cost_ref = self._chart_mode == "value" and cost_in_unit > 0.0
            if show_cost_ref:
                self.lbl_cost_pill.setText(f"Maliyet: {_fmt_tr_num(cost_in_unit, fmt_dec)} {self._last_unit_sym}")
                self.lbl_cost_pill.setVisible(True)
                y_min_data = min(y_min_data, cost_in_unit)
                y_max_data = max(y_max_data, cost_in_unit)
            else:
                self.lbl_cost_pill.setVisible(False)

            span_y = max(1e-6, y_max_data - y_min_data)
            pad_bot = span_y * 0.14
            pad_top = span_y * 0.16
            y_floor = y_min_data - pad_bot
            y_ceil = y_max_data + pad_top
            ax.set_ylim(y_floor, y_ceil)

            # Soft multi-layer gradient area fill
            for frac, alpha in ((1.0, 0.07), (0.68, 0.09), (0.36, 0.10)):
                band_base = y_floor + (y_vals - y_floor) * (1.0 - frac)
                ax.fill_between(x_idx, band_base, y_vals, color=fill_top_clr, alpha=alpha, linewidth=0, zorder=2)

            # Main smooth stroke + glowing latest-point dot
            ax.plot(x_idx, y_vals, color=line_clr, linewidth=2.3, solid_capstyle="round", zorder=4)
            ax.plot(
                [x_idx[-1]], [y_vals[-1]], "o",
                color=line_clr, markersize=7.5,
                markeredgecolor=bg_plot, markeredgewidth=2.0, zorder=6,
            )

            if show_cost_ref:
                ax.axhline(
                    y=cost_in_unit, color=t["accent_gold"], linewidth=1.2,
                    linestyle=(0, (5, 4)), alpha=0.68, zorder=3,
                )
            elif self._chart_mode == "return":
                ax.axhline(y=0.0, color=t["text_muted"], linewidth=1.0, linestyle="--", alpha=0.45, zorder=3)

            # Clean sparse Turkish X ticks (max 6 ticks, zero rotation overlap!)
            n_pts = len(dates)
            if n_pts <= 6:
                tick_idx = list(range(n_pts))
            else:
                tick_idx = sorted(set(int(round(v)) for v in np.linspace(0, n_pts - 1, 6)))
            ax.set_xticks(tick_idx)
            ax.set_xticklabels([_fmt_tr_date(dates[i]) for i in tick_idx], color=t["text_muted"], fontsize=9)

            if self._chart_mode == "return":
                ax.yaxis.set_major_formatter(FuncFormatter(lambda y, _: f"{'+' if y > 0 else ''}{_fmt_tr_num(y, 1)}%"))
            else:
                ax.yaxis.set_major_formatter(
                    FuncFormatter(lambda y, _: _fmt_compact_axis(y, self._last_unit_sym, self._last_base_currency))
                )

            ax.tick_params(axis="y", colors=t["text_muted"], labelsize=9, length=0, pad=8)
            ax.tick_params(axis="x", colors=t["text_muted"], labelsize=9, length=0, pad=8)
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)
            ax.spines["left"].set_visible(False)
            ax.spines["bottom"].set_color(grid_clr)
            ax.grid(axis="y", color=grid_clr, linewidth=0.75, linestyle="-", alpha=0.75)
            ax.set_xlim(-0.3, max(1.0, float(n_pts - 1) + 0.35))

            # Interactive Crosshair & Theme-Aware Tooltip
            annot = ax.annotate(
                "",
                xy=(x_idx[-1], y_vals[-1]),
                xytext=(14, 12), textcoords="offset points",
                ha="left", va="bottom",
                fontsize=9.2, fontweight="bold", color=t["text_primary"],
                bbox=dict(
                    boxstyle="round,pad=0.55",
                    facecolor=t["bg_surface"] if is_light_mode() else t["bg_elevated"],
                    edgecolor=t["accent_cyan"], linewidth=1.2, alpha=0.97,
                ),
                visible=False, zorder=10, annotation_clip=False,
            )
            vline = ax.axvline(x=x_idx[-1], color=t["accent_cyan"] + "66", linewidth=1.1, linestyle="--", visible=False, zorder=3)
            hl_dot, = ax.plot(
                [], [], "o", color=line_clr, markersize=8.5, zorder=7, visible=False,
                markeredgecolor=t["chart_bg"], markeredgewidth=1.8,
            )

            if self._hist_cid is not None:
                try:
                    self.hist_canvas.mpl_disconnect(self._hist_cid)
                except Exception:
                    pass

            hover_state = {"visible": False, "idx": -1}

            def on_hover(
                event, _ax=ax, _annot=annot, _vline=vline, _hl=hl_dot,
                _x=x_idx, _y=y_vals, _raw=raw_vals, _dates=dates, _dpct=daily_pcts,
                _canvas=self.hist_canvas, _state=hover_state,
                _sym=self._last_unit_sym, _dec=fmt_dec, _mode=self._chart_mode,
            ):
                if event.inaxes != _ax or event.xdata is None:
                    if _state["visible"]:
                        _annot.set_visible(False)
                        _vline.set_visible(False)
                        _hl.set_visible(False)
                        _state["visible"] = False
                        _state["idx"] = -1
                        _canvas.draw_idle()
                    return

                idx = int(round(event.xdata))
                idx = max(0, min(len(_x) - 1, idx))
                if _state["visible"] and _state["idx"] == idx:
                    return

                d = _dates[idx]
                yv = _y[idx]
                rv = _raw[idx]
                dp = _dpct[idx]
                dp_sign = "+" if dp >= 0 else "-"
                clr = t["accent_emerald"] if dp >= 0 else t["accent_crimson"]

                if _mode == "return":
                    r_sign = "+" if yv >= 0 else "-"
                    body_line = f"Getiri : {r_sign}%{_fmt_tr_num(abs(yv), 2)} ({_fmt_tr_num(rv, _dec)} {_sym})"
                else:
                    body_line = f"Değer  : {_fmt_tr_num(rv, _dec)} {_sym}"

                _annot.set_text(
                    f"{_fmt_tr_date(d, include_year=True)}\n"
                    f"{body_line}\n"
                    f"Günlük : {dp_sign}%{_fmt_tr_num(abs(dp), 2)}"
                )
                _annot.xy = (_x[idx], yv)
                _annot.get_bbox_patch().set_edgecolor(clr)

                on_left = idx < (len(_x) / 2.0)
                ymn, ymx = _ax.get_ylim()
                near_top = yv > (ymn + (ymx - ymn) * 0.62)
                _annot.set_ha("left" if on_left else "right")
                _annot.set_va("top" if near_top else "bottom")
                _annot.set_position((14 if on_left else -14, -14 if near_top else 14))

                _vline.set_xdata([_x[idx], _x[idx]])
                _vline.set_color(clr + "60")
                _vline.set_visible(True)
                _hl.set_data([_x[idx]], [yv])
                _hl.set_color(clr)
                _hl.set_visible(True)
                _annot.set_visible(True)
                _state["visible"] = True
                _state["idx"] = idx
                _canvas.draw_idle()

            self._hist_cid = self.hist_canvas.mpl_connect("motion_notify_event", on_hover)
            self.hist_fig.tight_layout(pad=1.2)
            self.hist_canvas.draw_idle()
        except Exception as e:
            _LOGGER.error(f"PerformanceTab chart error: {e}")
