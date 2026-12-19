# -*- coding: utf-8 -*-
"""
Layer 3 Interactive Technical Analysis Chart Terminal (ChartDialog).
Fixes:
- WA_DeleteOnClose prevents Chromium QWebEngineView memory leaks
- Zero QGraphicsDropShadowEffect over QWebEngineView (60 FPS smooth rendering)
- Unique per-instance temp HTML in app_data/temp/ cleaned up on close
- Request-ID guard discards stale period responses
- Currency-aware labels ('USD/ons' for GC=F/SI=F vs 'TL' for TRY pairs/BIST)
- Offline-resilient Plotly HTML ('inline') + QUrl.fromLocalFile browser open
"""
import html
import os
import re
import uuid
import webbrowser

from PyQt5.QtCore import Qt, QUrl
from PyQt5.QtGui import QColor
from PyQt5.QtWebEngineWidgets import QWebEngineView
from PyQt5.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from core.paths import get_logger
from ui.config import APP_DATA_DIR, USD_DENOMINATED_SYMBOLS, get_user_settings, load_app_data
from ui.theme import MONO_FONT, build_pill_qss, get_theme, is_light_mode
from ui.widgets import FramelessDialogBase
from ui.workers import ChartDataWorker

_LOGGER = get_logger("plutus.ui.chart")


_CHROME83_PLOTLY_POLYFILL = """<style>
html, body, .plotly-graph-div {
  margin: 0 !important;
  padding: 0 !important;
  width: 100% !important;
  height: 100% !important;
  overflow: hidden !important;
  background: #0B0E14 !important;
}
</style>
<script>
(function() {
  var origInsert = CSSStyleSheet.prototype.insertRule;
  CSSStyleSheet.prototype.insertRule = function(rule, idx) {
    try {
      return origInsert.call(this, rule, idx);
    } catch (e) {
      if (typeof rule === 'string' && rule.indexOf(':focus-visible') !== -1) {
        try { return origInsert.call(this, rule.replace(/:focus-visible/g, ':focus'), idx); } catch (_) { return 0; }
      }
      return 0;
    }
  };
  if (!Object.hasOwn) {
    Object.hasOwn = function(obj, prop) { return Object.prototype.hasOwnProperty.call(obj, prop); };
  }
  if (!Array.prototype.at) {
    Array.prototype.at = function(n) {
      n = Math.trunc(n) || 0;
      if (n < 0) n += this.length;
      return (n < 0 || n >= this.length) ? undefined : this[n];
    };
  }
  if (!String.prototype.replaceAll) {
    String.prototype.replaceAll = function(search, repl) { return this.split(search).join(repl); };
  }
})();
</script>"""


class ChartDialog(FramelessDialogBase):
    """In-app frameless technical chart terminal with Candlestick/Area, SMA20/50, RSI14, and Cost Basis Line."""

    def __init__(self, engine, ticker: str, parent=None):
        super().__init__(parent=parent, width=1100, height=720, fixed=False)
        t = get_theme()
        cfg = get_user_settings()
        # Disable translucent window attribute for Chromium QWebEngineView compositing stability on Windows
        self.setAttribute(Qt.WA_TranslucentBackground, False)
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.setStyleSheet(f"QDialog {{ background: {t['bg_canvas']}; }}")
        self.shell.setStyleSheet(
            f"""
            QFrame#DialogShell {{
                background-color: {t['bg_canvas']};
                border: 1px solid {t['border_strong']};
                border-radius: 0px;
            }}
            """
        )
        self.engine = engine
        self.ticker = ticker
        self.clean_ticker = ticker.replace(".IS", "")
        self.is_usd_commodity = ticker.upper() in USD_DENOMINATED_SYMBOLS
        self.unit_label = "USD/ons" if self.is_usd_commodity else "TL"
        self.current_period = cfg.get("default_chart_period", "1y")
        self.chart_mode = cfg.get("default_chart_mode", "candlestick")
        self.last_chart_data = None
        self._request_seq = 0

        # Unique temp HTML file per chart dialog instance (prevents multi-chart races)
        temp_dir = os.path.join(APP_DATA_DIR, "temp")
        os.makedirs(temp_dir, exist_ok=True)
        safe_slug = re.sub(r"[^A-Za-z0-9_]", "_", self.clean_ticker)
        self._chart_html_path = os.path.join(temp_dir, f"chart_{safe_slug}_{uuid.uuid4().hex[:8]}.html")

        self.user_cost = 0.0
        self.user_lot = 0
        if not self.is_usd_commodity:
            try:
                port = load_app_data().get("portfolio", {})
                details = port.get(ticker) or port.get(f"{self.clean_ticker}.IS") or port.get(self.clean_ticker)
                if details:
                    self.user_cost = float(details.get("avg_cost") or details.get("cost") or 0.0)
                    self.user_lot = int(details.get("lot") or 0)
            except Exception:
                pass

        self.setWindowTitle(f"{self.clean_ticker} — Teknik Analiz Terminali")
        self.body_layout.setContentsMargins(0, 0, 0, 0)
        self.body_layout.setSpacing(0)

        # ── Header Bar ──
        header = QFrame()
        header.setFixedHeight(54)
        self._header = header
        h_lay = QHBoxLayout(header)
        h_lay.setContentsMargins(16, 0, 12, 0)
        h_lay.setSpacing(10)

        badge = QLabel(self.clean_ticker)
        badge.setFixedHeight(28)
        badge.setAlignment(Qt.AlignCenter)
        self._badge = badge
        h_lay.addWidget(badge)

        self.lbl_price_summary = QLabel("Veriler yükleniyor...")
        h_lay.addWidget(self.lbl_price_summary)

        self.lbl_cost_badge = QLabel("")
        self.lbl_cost_badge.setFixedHeight(26)
        self.lbl_cost_badge.setAlignment(Qt.AlignCenter)
        self.lbl_cost_badge.setVisible(False)
        h_lay.addWidget(self.lbl_cost_badge)
        h_lay.addStretch()

        self.btn_mode_candle = QPushButton("Mum")
        self.btn_mode_area = QPushButton("Alan")
        for b, mode in ((self.btn_mode_candle, "candlestick"), (self.btn_mode_area, "area")):
            b.setCursor(Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.TabFocus)
            b.setFixedHeight(28)
            b.clicked.connect(lambda _, m=mode: self._switch_mode(m))
            h_lay.addWidget(b)

        sep = QLabel("|")
        self._sep = sep
        h_lay.addWidget(sep)

        self.period_buttons = {}
        for label_tr, p_code in (("1A", "1mo"), ("3A", "3mo"), ("6A", "6mo"), ("1Y", "1y")):
            btn = QPushButton(label_tr)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFocusPolicy(Qt.TabFocus)
            btn.setFixedSize(38, 28)
            btn.clicked.connect(lambda _, pc=p_code: self._switch_period(pc))
            self.period_buttons[p_code] = btn
            h_lay.addWidget(btn)

        btn_ext = QPushButton("↗")
        btn_ext.setToolTip("Tarayıcıda Tam Ekran Aç")
        btn_ext.setCursor(Qt.PointingHandCursor)
        btn_ext.setFocusPolicy(Qt.TabFocus)
        btn_ext.setFixedSize(30, 28)
        btn_ext.clicked.connect(self._open_in_browser)
        self._btn_ext = btn_ext
        h_lay.addWidget(btn_ext)

        btn_close = QPushButton("✕")
        btn_close.setToolTip("Kapat (Esc)")
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setFocusPolicy(Qt.TabFocus)
        btn_close.setFixedSize(30, 28)
        btn_close.clicked.connect(self.reject)
        self._btn_close = btn_close
        h_lay.addWidget(btn_close)

        self.body_layout.addWidget(header)

        # ── Zero-White-Flash WebEngineView ──
        self.web = QWebEngineView(self.shell)
        self.web.page().setBackgroundColor(QColor(t["bg_canvas"]))
        self.web.setStyleSheet(f"background: {t['bg_canvas']}; border: none; border-bottom-left-radius: 14px; border-bottom-right-radius: 14px;")
        self.body_layout.addWidget(self.web, 1)

        self._apply_chrome_styles()
        self._show_loading_html()
        self.center_on_parent()
        self.show()
        self._load_period(self.current_period)

    def _apply_chrome_styles(self):
        t = get_theme()
        self.setStyleSheet(f"QDialog {{ background: {t['bg_canvas']}; }}")
        self.shell.setStyleSheet(
            f"""
            QFrame#DialogShell {{
                background-color: {t['bg_canvas']};
                border: 1px solid {t['border_strong']};
                border-radius: 0px;
            }}
            """
        )
        self._header.setStyleSheet(
            f"""
            QFrame {{
                background-color: {t['bg_surface']};
                border: none;
                border-bottom: 1px solid {t['border_hairline']};
            }}
            """
        )
        self._badge.setStyleSheet(build_pill_qss("cyan"))
        self.lbl_price_summary.setStyleSheet(
            f"color: {t['text_primary']}; font-family: {MONO_FONT}; font-size: 12px; font-weight: 600; border: none; background: transparent;"
        )
        self._sep.setStyleSheet(f"color: {t['border_strong']}; font-size: 15px; border: none; background: transparent;")
        self._btn_ext.setStyleSheet(
            f"QPushButton {{ background: {t['ghost_bg']}; color: {t['text_secondary']}; border: 1px solid {t['border_strong']}; "
            "border-radius: 6px; font-size: 13px; font-weight: bold; } "
            f"QPushButton:hover {{ background: rgba(56,189,248,0.20); color: {t['accent_cyan']}; }} "
            f"QPushButton:focus {{ border: 1.5px solid {t['accent_cyan']}; outline: none; }}"
        )
        self._btn_close.setStyleSheet(
            f"QPushButton {{ background: transparent; color: {t['text_secondary']}; border: 1px solid transparent; border-radius: 6px; font-size: 15px; font-weight: bold; }} "
            f"QPushButton:hover {{ background: {t['accent_crimson']}; color: #FFFFFF; }} "
            f"QPushButton:focus {{ border: 1.5px solid {t['accent_cyan']}; outline: none; }}"
        )
        self.web.page().setBackgroundColor(QColor(t["bg_canvas"]))
        self.web.setStyleSheet(
            f"background: {t['bg_canvas']}; border: none; border-bottom-left-radius: 14px; border-bottom-right-radius: 14px;"
        )
        self._update_button_styles()

    def apply_theme(self):
        self._apply_chrome_styles()
        if self.last_chart_data:
            self._render_chart(self.last_chart_data)
        else:
            self._show_loading_html()

    def _update_button_styles(self):
        t = get_theme()
        active_qss = (
            f"QPushButton {{ background: {t['accent_blue']}; color: #FFFFFF; border: 1px solid {t['accent_cyan']}; "
            "border-radius: 6px; padding: 0 10px; font-size: 11px; font-weight: 700; } "
            f"QPushButton:focus {{ border: 1.5px solid {t['accent_cyan']}; outline: none; }}"
        )
        idle_qss = (
            f"QPushButton {{ background: {t['ghost_bg']}; color: {t['text_secondary']}; border: 1px solid {t['border_strong']}; "
            "border-radius: 6px; padding: 0 10px; font-size: 11px; font-weight: 600; } "
            f"QPushButton:hover {{ background: {t['ghost_hover']}; color: {t['text_primary']}; }} "
            f"QPushButton:focus {{ border: 1.5px solid {t['accent_cyan']}; outline: none; }}"
        )
        self.btn_mode_candle.setStyleSheet(active_qss if self.chart_mode == "candlestick" else idle_qss)
        self.btn_mode_area.setStyleSheet(active_qss if self.chart_mode == "area" else idle_qss)
        for p_code, btn in self.period_buttons.items():
            btn.setStyleSheet(active_qss if p_code == self.current_period else idle_qss)

    def _show_loading_html(self):
        t = get_theme()
        html_doc = f"""
        <!DOCTYPE html>
        <html>
        <head><meta charset="utf-8"></head>
        <body style="background:{t['bg_canvas']}; color:{t['text_secondary']}; font-family:'Segoe UI',sans-serif;
                     display:flex; flex-direction:column; align-items:center; justify-content:center;
                     height:92vh; margin:0;">
            <div style="font-size:15px; font-weight:600; color:{t['accent_cyan']}; letter-spacing:1px;">
                {html.escape(self.clean_ticker)} Piyasa & Teknik İndikatör Verileri Hazırlanıyor...
            </div>
            <div style="font-size:12px; color:{t['text_muted']}; margin-top:8px;">
                OHLCV • SMA 20 • SMA 50 • RSI (14) • Portföy Maliyet Analizi
            </div>
        </body>
        </html>
        """
        self.web.setHtml(html_doc)

    def _switch_period(self, period_code: str):
        if self.current_period == period_code:
            return
        self.current_period = period_code
        self._update_button_styles()
        self._load_period(period_code)

    def _switch_mode(self, mode: str):
        if self.chart_mode == mode:
            return
        self.chart_mode = mode
        self._update_button_styles()
        if self.last_chart_data:
            self._render_chart(self.last_chart_data)

    def _load_period(self, period_code: str):
        self._request_seq += 1
        req_id = self._request_seq
        self.lbl_price_summary.setText("⏳ Güncelleniyor...")
        w = ChartDataWorker(self.engine, self.ticker, period_code, request_id=req_id, parent=self)
        w.data_ready.connect(self._on_chart_data_ready)
        self.worker_manager.start(w)

    def _on_chart_data_ready(self, request_id: int, data: dict):
        if request_id != self._request_seq:
            return  # Discard stale response from superseded period click
        if data.get("status") != "success":
            self.lbl_price_summary.setText(f"⚠ {data.get('message', 'Veri alınamadı.')}")
            return
        self.last_chart_data = data
        self._render_chart(data)

    def _render_chart(self, data: dict):
        try:
            t = get_theme()
            light = is_light_mode()
            s = data["summary"]
            last_price = s["last_price"]
            chg = s["period_change_pct"]
            chg_clr = t["accent_emerald"] if chg >= 0 else t["accent_crimson"]
            chg_sign = "+" if chg >= 0 else ""
            rsi_val = s["last_rsi"]

            self.lbl_price_summary.setText(
                f"{last_price:,.2f} {self.unit_label}  "
                f"<span style='color:{chg_clr}; font-weight:700;'>({chg_sign}{chg:.2f}%)</span>  "
                f"<span style='color:{t['text_muted']}; font-size:11px;'>|  Zirve: {s['period_high']:,.2f}  •  "
                f"Dip: {s['period_low']:,.2f}  •  RSI: {rsi_val:.1f}</span>"
            )

            if self.user_cost > 0 and not self.is_usd_commodity:
                cost_pl_pct = ((last_price - self.user_cost) / self.user_cost) * 100.0
                c_clr = t["accent_emerald"] if cost_pl_pct >= 0 else t["accent_crimson"]
                c_sign = "+" if cost_pl_pct >= 0 else ""
                gold_bg = "rgba(217, 119, 6, 0.10)" if light else "rgba(251, 191, 36, 0.11)"
                self.lbl_cost_badge.setText(
                    f"Maliyet: {self.user_cost:,.2f} TL ({c_sign}{cost_pl_pct:.2f}%)"
                )
                self.lbl_cost_badge.setStyleSheet(
                    f"background: {gold_bg}; color: {c_clr}; border: 1px solid {t['accent_gold']}; "
                    f"border-radius: 6px; padding: 0 10px; font-family: {MONO_FONT}; font-size: 11px; font-weight: 700;"
                )
                self.lbl_cost_badge.setVisible(True)

            dates = data["dates"]
            fig = make_subplots(
                rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.06, row_heights=[0.74, 0.26]
            )

            if self.chart_mode == "candlestick":
                fig.add_trace(
                    go.Candlestick(
                        x=dates, open=data["open"], high=data["high"], low=data["low"], close=data["close"],
                        name="Fiyat",
                        increasing_line_color=t["accent_emerald"], increasing_fillcolor=t["accent_emerald"],
                        decreasing_line_color=t["accent_crimson"], decreasing_fillcolor=t["accent_crimson"],
                    ),
                    row=1, col=1,
                )
            else:
                line_clr = t["accent_emerald"] if chg >= 0 else t["accent_crimson"]
                if chg >= 0:
                    fill_clr = "rgba(5, 150, 105, 0.12)" if light else "rgba(16, 185, 129, 0.14)"
                else:
                    fill_clr = "rgba(220, 38, 38, 0.12)" if light else "rgba(239, 68, 68, 0.14)"
                fig.add_trace(
                    go.Scatter(
                        x=dates, y=data["close"], mode="lines", name="Kapanış",
                        line=dict(color=line_clr, width=2.4), fill="tozeroy", fillcolor=fill_clr,
                    ),
                    row=1, col=1,
                )

            fig.add_trace(
                go.Scatter(x=dates, y=data["ma20"], mode="lines", name="SMA 20", line=dict(color=t["accent_gold"], width=1.5)),
                row=1, col=1,
            )
            fig.add_trace(
                go.Scatter(x=dates, y=data["ma50"], mode="lines", name="SMA 50", line=dict(color=t["accent_cyan"], width=1.5, dash="dot")),
                row=1, col=1,
            )

            if self.user_cost > 0 and not self.is_usd_commodity and len(dates) >= 2:
                fig.add_trace(
                    go.Scatter(
                        x=[dates[0], dates[-1]],
                        y=[self.user_cost, self.user_cost],
                        mode="lines",
                        name=f"Maliyetiniz ({self.user_cost:,.2f} TL)",
                        line=dict(color=t["accent_gold"], width=2, dash="dash"),
                    ),
                    row=1, col=1,
                )

            fig.add_trace(
                go.Scatter(x=dates, y=data["rsi"], mode="lines", name="RSI (14)", line=dict(color=t["accent_violet"], width=1.8)),
                row=2, col=1,
            )
            fig.add_hline(y=70, line_dash="dot", line_color="rgba(220, 38, 38, 0.45)" if light else "rgba(239, 68, 68, 0.45)", row=2, col=1)
            fig.add_hline(y=30, line_dash="dot", line_color="rgba(5, 150, 105, 0.45)" if light else "rgba(16, 185, 129, 0.45)", row=2, col=1)

            grid_rgba = "rgba(15, 23, 42, 0.08)" if light else "rgba(255, 255, 255, 0.05)"
            leg_bg = "rgba(255, 255, 255, 0.88)" if light else "rgba(18, 23, 33, 0.85)"
            leg_bd = "#E2E8F0" if light else "rgba(255,255,255,0.07)"
            fig.update_layout(
                template=t["plotly_template"],
                autosize=True,
                xaxis_rangeslider_visible=False,
                paper_bgcolor=t["bg_canvas"],
                plot_bgcolor=t["bg_canvas"],
                margin=dict(l=52, r=20, t=26, b=28),
                font=dict(family="JetBrains Mono, Consolas, Segoe UI", size=11, color=t["text_secondary"]),
                hovermode="x unified",
                legend=dict(
                    orientation="h", yanchor="bottom", y=1.01, xanchor="left", x=0,
                    bgcolor=leg_bg, bordercolor=leg_bd, borderwidth=1,
                ),
            )
            fig.update_xaxes(gridcolor=grid_rgba, zeroline=False)
            fig.update_yaxes(gridcolor=grid_rgba, zeroline=False)
            fig.update_yaxes(title_text=f"Fiyat ({self.unit_label})", row=1, col=1)
            fig.update_yaxes(title_text="RSI", range=[0, 100], row=2, col=1)

            polyfill = _CHROME83_PLOTLY_POLYFILL.replace("#0B0E14", t["bg_canvas"])
            html_str = fig.to_html(
                include_plotlyjs="inline",
                full_html=True,
                config={"displayModeBar": False, "responsive": True},
            )
            if "<head>" in html_str:
                html_str = html_str.replace("<head>", "<head>\n" + polyfill, 1)
            else:
                html_str = polyfill + html_str
            with open(self._chart_html_path, "w", encoding="utf-8") as fh:
                fh.write(html_str)
            self.web.load(QUrl.fromLocalFile(self._chart_html_path))
        except Exception as e:
            _LOGGER.error(f"Chart render error ({self.ticker}): {e}")

    def _open_in_browser(self):
        if os.path.exists(self._chart_html_path):
            webbrowser.open(QUrl.fromLocalFile(self._chart_html_path).toString())

    def _cleanup_temp_html(self):
        try:
            if hasattr(self, "web") and self.web is not None:
                self.web.setUrl(QUrl("about:blank"))
        except RuntimeError:
            pass
        try:
            if os.path.exists(self._chart_html_path):
                os.remove(self._chart_html_path)
        except OSError:
            pass

    def done(self, result):
        self._cleanup_temp_html()
        super().done(result)

    def closeEvent(self, event):
        self._cleanup_temp_html()
        super().closeEvent(event)

