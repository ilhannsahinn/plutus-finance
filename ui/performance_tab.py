# -*- coding: utf-8 -*-
"""
Layer 3 Portfolio Performance Tab (PerformanceTab).
Encapsulates the 4 KPI summary cards (exact Decimal P/L) + Matplotlib daily portfolio chart.
Consumes pre-fetched history rows from UpdateWorker — ZERO SQLite queries on the GUI thread (Rule 1 & 2).
"""
from decimal import Decimal

import matplotlib.dates as mdates
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter
import pandas as pd

from PyQt5.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from core.paths import get_logger
from core.portfolio_math import to_decimal
from ui.theme import BG_CANVAS, BG_SURFACE, MONO_FONT
from ui.widgets import StyledCard, SummaryCard

_LOGGER = get_logger("plutus.ui.performance")


class PerformanceTab(QWidget):
    """Performance analytics panel with KPI cards and interactive Matplotlib daily value chart."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._hist_cid = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        h_cards = QHBoxLayout()
        h_cards.setSpacing(10)
        self.lbl_total_pl = QLabel("Yükleniyor...")
        self.lbl_daily_pl = QLabel("Yükleniyor...")
        self.lbl_best = QLabel("Yükleniyor...")
        self.lbl_worst = QLabel("Yükleniyor...")

        h_cards.addWidget(SummaryCard("📈 TOPLAM KÂR / ZARAR", self.lbl_total_pl, "#38BDF8"))
        h_cards.addWidget(SummaryCard("📊 GÜNLÜK KÂR / ZARAR", self.lbl_daily_pl, "#F59E0B"))
        h_cards.addWidget(SummaryCard("🚀 EN ÇOK KAZANDIRAN", self.lbl_best, "#10B981"))
        h_cards.addWidget(SummaryCard("📉 EN ÇOK KAYBETTİREN", self.lbl_worst, "#EF4444"))
        layout.addLayout(h_cards)

        self.hist_fig = Figure(figsize=(12, 5), facecolor=BG_CANVAS)
        self.hist_canvas = FigureCanvas(self.hist_fig)
        self.hist_canvas.setMinimumHeight(440)
        layout.addWidget(StyledCard("PORTFÖY PERFORMANSI — GÜNLÜK DEĞİŞİM", self.hist_canvas), 1)

    def update_kpis(self, details: list, format_currency_fn):
        """Updates the 4 KPI summary cards using Decimal arithmetic."""
        total_pl = Decimal("0.00")
        daily_pl = Decimal("0.00")
        best_stock = {"ticker": "-", "pct": None}
        worst_stock = {"ticker": "-", "pct": None}

        for item in details or []:
            total_pl += to_decimal(item.get("profit_loss", 0), "0")
            price_d = to_decimal(item.get("price", 0), "0")
            prev_d = to_decimal(item.get("previous_close", item.get("price", 0)), "0")
            lot_d = to_decimal(item.get("lot", 0), "0")
            daily_pl += (price_d - prev_d) * lot_d

            if prev_d > Decimal("0"):
                pct = float(((price_d - prev_d) / prev_d) * Decimal("100"))
                clean = str(item.get("ticker", "")).replace(".IS", "")
                if best_stock["pct"] is None or pct > best_stock["pct"]:
                    best_stock = {"ticker": clean, "pct": pct}
                if worst_stock["pct"] is None or pct < worst_stock["pct"]:
                    worst_stock = {"ticker": clean, "pct": pct}

        def _set_money(lbl: QLabel, val_d: Decimal):
            clr = "#10B981" if val_d >= Decimal("0") else "#EF4444"
            lbl.setText(format_currency_fn(float(val_d), signed=True))
            lbl.setStyleSheet(
                f"color: {clr}; font-size: 16px; font-weight: 800; font-family: {MONO_FONT}; "
                "background: transparent; border: none; margin-top: 2px;"
            )

        def _set_pct(lbl: QLabel, ticker: str, pct_val: float):
            clr = "#10B981" if pct_val >= 0 else "#EF4444"
            sign = "+" if pct_val >= 0 else ""
            lbl.setText(f"{ticker} ({sign}{pct_val:.2f}%)")
            lbl.setStyleSheet(
                f"color: {clr}; font-size: 16px; font-weight: 800; font-family: {MONO_FONT}; "
                "background: transparent; border: none; margin-top: 2px;"
            )

        _set_money(self.lbl_total_pl, total_pl)
        _set_money(self.lbl_daily_pl, daily_pl)

        if best_stock["pct"] is not None:
            _set_pct(self.lbl_best, best_stock["ticker"], best_stock["pct"])
        else:
            self.lbl_best.setText("-")

        if worst_stock["pct"] is not None:
            _set_pct(self.lbl_worst, worst_stock["ticker"], worst_stock["pct"])
        else:
            self.lbl_worst.setText("-")

    def update_history_chart(self, history_rows: list, divisor: float, unit_sym: str, base_currency: str):
        """Renders pre-fetched daily portfolio history rows in the active base currency."""
        try:
            self.hist_fig.clear()
            self.hist_fig.patch.set_facecolor(BG_CANVAS)

            if not history_rows:
                ax = self.hist_fig.add_subplot(111, facecolor=BG_CANVAS)
                ax.text(
                    0.5, 0.5,
                    "Grafik için yeterli veri yok.\n(Portföyünüz güncellendikçe dolacaktır)",
                    color="#94A3B8", ha="center", va="center", transform=ax.transAxes,
                )
                ax.axis("off")
                self.hist_canvas.draw_idle()
                return

            df = pd.DataFrame(history_rows)
            if divisor and divisor > 0:
                df["total_value"] = df["total_value"] / divisor

            df["prev"] = df["total_value"].shift(1)
            df["change_pct"] = ((df["total_value"] - df["prev"]) / df["prev"].replace(0, float("nan")) * 100).fillna(0)
            up_colors = ["#10B981" if v >= 0 else "#EF4444" for v in df["change_pct"]]

            ax1 = self.hist_fig.add_subplot(111, facecolor=BG_SURFACE)
            dates = pd.to_datetime(df["date"])
            vals = df["total_value"].values

            ax1.plot(
                dates, vals, color="#0EA5E9", linewidth=2.4, marker="o",
                markersize=6, markerfacecolor=BG_CANVAS, markeredgecolor="#38BDF8",
                markeredgewidth=1.6, zorder=3,
            )
            ax1.fill_between(dates, vals, alpha=0.14, color="#0EA5E9")
            for d, v, c in zip(dates, vals, up_colors):
                ax1.plot(d, v, "o", color=c, markersize=7, zorder=4)

            fmt_dec = 2 if base_currency == "GOLD" else 0
            ax1.yaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x:,.{fmt_dec}f} {unit_sym}"))
            ax1.tick_params(colors="#94A3B8", labelsize=9)
            ax1.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
            ax1.xaxis.set_major_locator(mdates.DayLocator(interval=max(1, len(dates) // 10)))
            for spine in ax1.spines.values():
                spine.set_edgecolor("#18202C")
            ax1.grid(axis="y", color="#18202C", linewidth=0.8)
            self.hist_fig.autofmt_xdate(rotation=30)

            annot = ax1.annotate(
                "",
                xy=(dates.iloc[-1], vals[-1]),
                xytext=(14, 14), textcoords="offset points",
                ha="left", va="bottom",
                fontsize=9.5, fontweight="bold", color="#FBBF24",
                bbox=dict(boxstyle="round,pad=0.5", facecolor=BG_SURFACE, edgecolor="#FBBF24", linewidth=1.3, alpha=0.96),
                arrowprops=dict(arrowstyle="->", color="#FBBF24", lw=1.2),
                visible=False, zorder=10, annotation_clip=False,
            )
            vline = ax1.axvline(x=dates.iloc[-1], color="#FBBF2440", linewidth=1.2, linestyle="--", visible=False, zorder=2)
            highlight, = ax1.plot(
                [], [], "o", color="#FBBF24", markersize=10, zorder=5, visible=False,
                markeredgecolor="#FBBF2480", markeredgewidth=2,
            )

            if self._hist_cid is not None:
                try:
                    self.hist_canvas.mpl_disconnect(self._hist_cid)
                except Exception:
                    pass

            dates_num = mdates.date2num(dates.tolist())
            hover_state = {"visible": False}

            def on_hover(event, _ax=ax1, _annot=annot, _vline=vline, _hl=highlight,
                         _dn=dates_num, _vals=vals, _dates=dates, _pct=df["change_pct"].values,
                         _canvas=self.hist_canvas, _state=hover_state, _sym=unit_sym, _dec=fmt_dec):
                if event.inaxes != _ax:
                    if _state["visible"]:
                        _annot.set_visible(False)
                        _vline.set_visible(False)
                        _hl.set_visible(False)
                        _state["visible"] = False
                        _canvas.draw_idle()
                    return
                if event.xdata is None:
                    return
                dists = [abs(event.xdata - xd) for xd in _dn]
                idx = min(range(len(dists)), key=lambda i: dists[i])
                span = (_dn[-1] - _dn[0]) if len(_dn) > 1 else 1
                if dists[idx] > span * 0.08 and span > 0:
                    if _state["visible"]:
                        _annot.set_visible(False)
                        _vline.set_visible(False)
                        _hl.set_visible(False)
                        _state["visible"] = False
                        _canvas.draw_idle()
                    return

                v = _vals[idx]
                pct = _pct[idx]
                d = _dates.iloc[idx]
                sign = "+" if pct >= 0 else ""
                clr = "#10B981" if pct >= 0 else "#EF4444"
                _annot.set_text(
                    f"Tarih  : {d.strftime('%d %b %Y')}\n"
                    f"Değer  : {v:,.{_dec}f} {_sym}\n"
                    f"Değişim: {sign}{pct:.2f}%"
                )
                _annot.xy = (d, v)
                _annot.get_bbox_patch().set_edgecolor(clr)
                _annot.set_color(clr)

                mid_x = (_dn[0] + _dn[-1]) / 2
                on_left = _dn[idx] < mid_x
                y_min, y_max = _ax.get_ylim()
                near_top = v > (y_min + (y_max - y_min) * 0.65)
                _annot.set_ha("left" if on_left else "right")
                _annot.set_va("top" if near_top else "bottom")
                _annot.set_position((14 if on_left else -14, -40 if near_top else 14))

                _vline.set_xdata([d, d])
                _vline.set_color(clr + "50")
                _vline.set_visible(True)
                _hl.set_data([d], [v])
                _hl.set_color(clr)
                _hl.set_visible(True)
                _annot.set_visible(True)
                _state["visible"] = True
                _canvas.draw_idle()

            self._hist_cid = self.hist_canvas.mpl_connect("motion_notify_event", on_hover)
            self.hist_fig.tight_layout(pad=1.5)
            self.hist_canvas.draw_idle()
        except Exception as e:
            _LOGGER.error(f"PerformanceTab chart error: {e}")
