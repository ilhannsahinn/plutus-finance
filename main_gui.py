# -*- coding: utf-8 -*-
import sys
import json
import os
import sqlite3
import webbrowser
import logging
from datetime import datetime

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QVBoxLayout, QHBoxLayout, QWidget,
    QTableWidget, QTableWidgetItem, QHeaderView, QLabel, QPushButton,
    QFrame, QTabWidget, QDialog, QGridLayout, QComboBox, QDoubleSpinBox, QSpinBox,
    QInputDialog, QMenu, QTextEdit, QTextBrowser, QMessageBox, QLineEdit, QScrollArea, QSizePolicy, QListView,
    QGraphicsDropShadowEffect, QGraphicsOpacityEffect, QFileDialog
)
from PyQt5.QtCore import QTimer, Qt, QThread, pyqtSignal, QUrl, QDate, QPropertyAnimation, QEasingCurve, QPoint
from PyQt5.QtGui import QColor, QFont, QPixmap, QKeySequence
from PyQt5.QtWebEngineWidgets import QWebEngineView

import plotly.graph_objects as go
from plotly.subplots import make_subplots
import yfinance as yf
import pandas as pd
import matplotlib
matplotlib.use('Qt5Agg')
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.ticker import FuncFormatter

try:
    from finance_engine import FinanceEngine
except ImportError:
    FinanceEngine = None

import reporting

if getattr(sys, 'frozen', False):
    APP_DIR = os.path.dirname(sys.executable)
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))
USER_DATA_DIR = os.path.join(APP_DIR, "user_data")
APP_DATA_DIR = os.path.join(APP_DIR, "app_data")
os.makedirs(USER_DATA_DIR, exist_ok=True)
os.makedirs(APP_DATA_DIR, exist_ok=True)
DB_PATH = os.path.join(APP_DATA_DIR, "portfolio_history.db")

# Aktif Oturum / Active Session
CURRENT_USER: str = ""
CURRENT_USER_ID: int = 0

def get_data_path(username: str = "") -> str:
    """
    Kullanıcıya özel veri dosyası yolunu döner.
    Returns the path to the user-specific data file.
    """
    name = username or CURRENT_USER or "default"
    return os.path.join(USER_DATA_DIR, f"{name}_data.json")

ASSET_TYPES = ["Dolar", "Euro", "Gram Altın", "Gram Gümüş", "Çeyrek Altın", "Yarım Altın", "Tam Altın", "Ata Altın", "Cumhuriyet Altını"]

BIST100_TICKERS = sorted([
    "AEFES", "AGHOL", "AKBNK", "AKSA", "AKSEN", "ALARK", "ALBRK", "ARCLK", "ASELS", "ASTOR",
    "BERA", "BIMAS", "BRSAN", "BRYAT", "BUCIM", "CANTE", "CCOLA", "CIMSA", "CWENE",
    "DOAS", "DOHOL", "EGEEN", "EKGYO", "ENJSA", "ENKAI", "EREGL", "EUPWR", "FROTO", "GARAN",
    "GUBRF", "GWIND", "HEKTS", "IPEKE", "ISCTR", "ISGYO", "ISMEN", "KARDM", "KCHOL", "KONTR",
    "KORDS", "KOZAA", "KOZAL", "KRDMD", "KSTUR", "MAVI", "MGROS", "MIATK", "NTGAZ", "NUHCM",
    "ODAS", "OTKAR", "OYAKC",
    "PETKM", "PGSUS", "QUAGR", "SAHOL", "SASA", "SISE", "SMRTG", "SOKM", "TARKN", "TAVHL",
    "TCELL", "THYAO", "TKFEN", "TOASO", "TSKB", "TTKOM", "TUPRS", "TURSG", "ULKER", "VAKBN",
    "VESBE", "VESTL", "YEOTK", "YKBNK", "ZOREN"
])

class DividendCalendarDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.resize(850, 600)
        
        main_lay = QVBoxLayout(self)
        main_lay.setContentsMargins(10, 10, 10, 10)
        
        self.bg_frame = QFrame(self)
        self.bg_frame.setStyleSheet("""
            QFrame#BgFrame {
                background: #0f172a;
                border: 1px solid #334155;
                border-radius: 12px;
            }
        """)
        self.bg_frame.setObjectName("BgFrame")
        
        # Glow Effect
        self.shadow = QGraphicsDropShadowEffect(self)
        self.shadow.setBlurRadius(20); self.shadow.setXOffset(0); self.shadow.setYOffset(0)
        self.shadow.setColor(QColor(0, 0, 0, 180))
        self.bg_frame.setGraphicsEffect(self.shadow)
        
        main_lay.addWidget(self.bg_frame)
        
        lay = QVBoxLayout(self.bg_frame)
        lay.setContentsMargins(15, 15, 15, 15)
        lay.setSpacing(10)
        
        # Header Layout
        h_lay = QHBoxLayout()
        lbl = QLabel("BIST100 Temettü Tarihleri")
        lbl.setStyleSheet("font-size:18px; font-weight:bold; color:#38bdf8; padding:5px 0px;")
        
        self.btn_refresh = QPushButton("🔄 Verileri YF'den Güncelle")
        self.btn_refresh.setCursor(Qt.PointingHandCursor)
        self.btn_refresh.setStyleSheet("""
            QPushButton {
                background: #3b82f6; color: white; border-radius: 6px; 
                padding: 6px 12px; font-weight: bold; border: none;
            }
            QPushButton:hover { background: #2563eb; }
        """)
        self.btn_refresh.clicked.connect(self.fetch_live_data)
        
        btn_close = QPushButton("✕")
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setFixedSize(32, 32)
        btn_close.setStyleSheet("""
            QPushButton { background: transparent; color: #94a3b8; font-size: 16px; border: none; border-radius: 6px; }
            QPushButton:hover { background: #ef4444; color: white; }
        """)
        btn_close.clicked.connect(self.reject)
        
        h_lay.addWidget(lbl)
        h_lay.addStretch()
        h_lay.addWidget(self.btn_refresh)
        h_lay.addSpacing(10)
        h_lay.addWidget(btn_close)
        
        # Sürükleme için / For dragging
        self._header_frame = QFrame()
        self._header_frame.setLayout(h_lay)
        lay.addWidget(self._header_frame)
        
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setStyleSheet("""
            QScrollArea { border: none; background: transparent; }
            QScrollBar:vertical {
                border: none;
                background: #0f172a;
                width: 12px; 
                margin: 0px;
                border-radius: 6px;
            }
            QScrollBar::handle:vertical {
                background: #475569;
                min-height: 30px;
                border-radius: 6px;
            }
            QScrollBar::handle:vertical:hover {
                background: #64748b;
            }
            QScrollBar::handle:vertical:pressed {
                background: #94a3b8;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                border: none; background: none; height: 0px;
            }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
                background: none;
            }
        """)
        self.inner = QWidget()
        self.inner.setStyleSheet("background:transparent;")
        self.vbox = QVBoxLayout(self.inner)
        self.vbox.setSpacing(8)
        self.vbox.setContentsMargins(10,10,10,10)
        
        self.load_data()
        self.vbox.addStretch()
        self.scroll.setWidget(self.inner)
        lay.addWidget(self.scroll)
        
    def load_data(self):
        # Mevcut öğeleri temizle / Clear existing items
        while self.vbox.count():
            item = self.vbox.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
                
        json_path = os.path.join(APP_DATA_DIR, "bist100_temettu.json")
        data = []
        if os.path.exists(json_path):
            try:
                with open(json_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except:
                pass
        
        if not data:
            lbl = QLabel("Henüz açıklanan veya tahmin edilen bir temettü verisi bulunamadı.\n(Lütfen 'Güncelle' butonuna basarak Yahoo Finance üzerinden verileri çekin.)")
            lbl.setStyleSheet("color:#cbd5e1; font-size:13px;")
            self.vbox.addWidget(lbl)
            self.vbox.addStretch()
            return
            
        # Portföy/favorileri vurgulamak için kullanıcı verilerini yükle / Load user data to highlight portfolio/favorites
        user_data_path = get_data_path()
        port_tickers = set()
        fav_tickers = set()
        if os.path.exists(user_data_path):
            try:
                with open(user_data_path, "r", encoding="utf-8") as f:
                    app_data = json.load(f)
                    port_tickers = set(k.replace(".IS", "") for k in app_data.get("portfolio", {}).keys())
                    fav_tickers = set(k.replace(".IS", "") for k in app_data.get("favorites", []))
            except:
                pass
                
        # Sıralama: gelecektekiler önce (Açıklanan/Tahmini), ödenenler en altta / Sort: future entries first (Açıklanan/Tahmini), paid entries at the bottom
        now = datetime.now()
        def sort_key(x):
            status = x.get("status", "")
            date_str = x.get("ex_date", "9999-12-31")
            # Ödenenler alta gider / Paid entries go to the bottom
            if status == "Verildi":
                return ("z_" + date_str)
            return date_str

        data.sort(key=sort_key)
        
        # İsteğe bağlı bölüm ayırıcı takibi / Optional separator tracking
        shown_paid_separator = False
        
        for item in data:
            p_tick = item.get("ticker", "")
            p_date = item.get("ex_date", "-")
            p_comp_name = item.get("name", "")
            p_yield = item.get("yield_pct", 0)
            p_amt = item.get("amount_tl", 0)
            p_status = item.get("status", "")
            
            is_port = p_tick in port_tickers
            is_fav = p_tick in fav_tickers
            is_paid = p_status == "Verildi"
            
            # Durum eksikse tarihten çıkarım yap / If status is missing, infer from date
            if not p_status and p_date != "-":
                try:
                    dt = datetime.strptime(p_date, "%Y-%m-%d")
                    p_status = "Açıklanan" if dt > now else "Tahmini"
                except:
                    pass
            
            # Ödenenler bölümünden önce görsel ayırıcı ekle / Add a visual divider before the paid section
            if is_paid and not shown_paid_separator:
                shown_paid_separator = True
                sep = QLabel("─────────────── ✓ Ödenenler ───────────────")
                sep.setStyleSheet("color:#475569; font-size:11px; padding:6px 0px;")
                sep.setAlignment(Qt.AlignCenter)
                self.vbox.addWidget(sep)
            
            card = QFrame()
            
            # Ödenenler için soluk, gelecektekiler için renkli stil / Dimmed style for paid, colored for upcoming
            if is_paid:
                card.setStyleSheet("QFrame{background:#111827; border-radius:6px; border-left:4px solid #374151; opacity:0.7;} QFrame:hover{background:#1a2433;}")
            elif is_port:
                card.setStyleSheet("QFrame{background:#1e293b; border-radius:6px; border-left:4px solid #10b981;} QFrame:hover{background:#263548;}")
            elif is_fav:
                card.setStyleSheet("QFrame{background:#1e293b; border-radius:6px; border-left:4px solid #fbbf24;} QFrame:hover{background:#263548;}")
            else:
                card.setStyleSheet("QFrame{background:#1e293b; border-radius:6px; border-left:4px solid #3b82f6;} QFrame:hover{background:#263548;}")
                
            c_lay = QHBoxLayout(card)
            
            lbl_date = QLabel(f"{'✅' if is_paid else '📅'} {p_date}")
            if is_paid:
                lbl_date.setStyleSheet("color:#6b7280; font-weight:bold; font-size:14px;")
            else:
                lbl_date.setStyleSheet("color:#fbbf24; font-weight:bold; font-size:14px;")
            lbl_date.setFixedWidth(120)
            
            # Rozetler / Badges
            badges = ""
            if is_port: badges += " 💼"
            if is_fav:  badges += " ⭐"
                
            # Görüntüleme metnini temizce oluştur / Cleanly build display text
            display_text = f"<b>{p_tick}</b>{badges}"
            if p_comp_name and p_comp_name != p_tick:
                display_text += f" - {p_comp_name}"
            if p_status:
                status_color = "#4b5563" if is_paid else "#94a3b8"
                display_text += f" <span style='color:{status_color}; font-size:12px;'>({p_status})</span>"
                
            lbl_info = QLabel(display_text)
            
            if is_paid:
                lbl_info.setStyleSheet("color:#6b7280; font-size:14px;")
            elif is_port:
                lbl_info.setStyleSheet("color:#10b981; font-size:14px;")
            elif is_fav:
                lbl_info.setStyleSheet("color:#fbbf24; font-size:14px;")
            else:
                lbl_info.setStyleSheet("color:#ffffff; font-size:14px;")
            
            det_color = "#4b5563" if is_paid else "#a7f3d0"
            lbl_det = QLabel(f"Verim: <b>%{p_yield}</b> | Hisse Başı: <b>{p_amt} TL</b>")
            lbl_det.setStyleSheet(f"color:{det_color}; font-size:13px;")
            lbl_det.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            
            c_lay.addWidget(lbl_date)
            c_lay.addWidget(lbl_info)
            c_lay.addStretch()
            c_lay.addWidget(lbl_det)
            
            self.vbox.addWidget(card)
        self.vbox.addStretch()

    def fetch_live_data(self):
        self.btn_refresh.setText("⏳ Güncelleniyor... (1-2 dk sürebilir)")
        self.btn_refresh.setEnabled(False)
        self.fetch_thread = DividendFetcherThread()
        self.fetch_thread.finished.connect(self.on_fetch_finished)
        self.fetch_thread.start()
        
    def on_fetch_finished(self):
        self.btn_refresh.setText("🔄 Verileri YF'den Güncelle")
        self.btn_refresh.setEnabled(True)
        self.load_data()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag_pos = e.globalPos() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if e.buttons() == Qt.LeftButton and hasattr(self, "_drag_pos"):
            self.move(e.globalPos() - self._drag_pos)

class DividendFetcherThread(QThread):
    finished = pyqtSignal()
    
    def run(self):
        current_year = datetime.now().year
        
        # Temiz isimlerin (örn. 'Tüpraş') üzerine yazılmaması için mevcut isimleri yükle / Load existing names to avoid overwriting clean names like "Tüpraş"
        existing_names = {}
        json_path = os.path.join(APP_DATA_DIR, "bist100_temettu.json")
        if os.path.exists(json_path):
            try:
                with open(json_path, "r", encoding="utf-8") as f:
                    old_data = json.load(f)
                    for item in old_data:
                        n = item.get("name", "")
                        if n and "(" in n: n = n.split("(")[0].strip()
                        existing_names[item.get("ticker", "")] = n
            except:
                pass

        # Canlı açıklanan temettüleri güvenilir Türk kaynağından çek / Fetch live announced dividends from reliable Turkish source
        # Sembol başına birden fazla taksit desteklemek için LİSTELER kullan / Use a dict of LISTS so we support multiple installments per ticker (e.g. TUPRS pays in 2 tranches)
        announced_dividends = {}  # ticker -> [list of installment dicts]
        try:
            import requests # var olduğundan emin ol / ensure available
            r = requests.get('https://temettuhisseleri.com/backend/getfuturedividends.php', headers={'User-Agent': 'Mozilla/5.0'}, timeout=10)
            if r.status_code == 200:
                for item in r.json():
                    # Ayın 100 olduğu girişleri atla (tarih bilinmiyor) / Skip entries with month==100 (date unknown)
                    if item.get("month") == 100:
                        continue
                    t = item.get("ticker", "")
                    if t not in announced_dividends:
                        announced_dividends[t] = []
                    announced_dividends[t].append(item)
        except Exception as e:
            print(f"Error fetching live dividends: {e}")

        results = []
        for tick in BIST100_TICKERS:
            try:
                base_name = existing_names.get(tick, tick)
                
                # Eğer sembolün canlı API'de bir veya daha fazla açıklanmış gelecek temettüsü varsa / If ticker has one or more announced future dividends in the live API
                if tick in announced_dividends:
                    installments = announced_dividends[tick]
                    
                    # Verim hesaplaması için fiyatı bir kez çek (taksitler arasında paylaşılır) / Fetch price once for yield calculation (shared across installments)
                    stock = yf.Ticker(tick + ".IS")
                    hist = stock.history(period="5d")
                    price = hist['Close'].iloc[-1] if not hist.empty else 0.0
                    
                    for idx, inst in enumerate(installments):
                        y, m, d = inst.get("year"), inst.get("month"), inst.get("day")
                        amount = float(inst.get("perstock", 0.0))
                        real_date_str = f"{y}-{int(m):02d}-{int(d):02d}"
                        yield_pct = round((amount / price) * 100, 2) if price > 0 else 0.0
                        
                        # Çok taksitli ödeyenler için taksit numarası son eki ekle / Add instalment number suffix for multi-tranche payers
                        name_label = base_name
                        if len(installments) > 1:
                            name_label = f"{base_name} ({idx+1}. Taksit)"
                        
                        results.append({
                            "ticker": tick,
                            "name": name_label,
                            "ex_date": real_date_str,
                            "amount_tl": round(amount, 2),
                            "yield_pct": yield_pct,
                            "status": "Açıklanan"
                        })
                    continue  # Bu sembol için YFinance geçmiş veri çekimini atla / Skip YFinance historic fetch for this ticker
                
                # Yedek: Tahmini için yfinance'te geçmişi kontrol et / Fallback: Check past history in yfinance for Tahmini
                stock = yf.Ticker(tick + ".IS")
                divs = stock.dividends
                
                if divs is not None and not divs.empty:
                    latest_date = divs.index[-1]
                    # Convert to naive datetime for comparison
                    if latest_date.tzinfo is not None:
                         latest_date = latest_date.tz_convert(None)
                    
                    if latest_date.year >= current_year - 1:
                        # Verimi hesaplamak için mevcut fiyatı çek / Fetch current price to calculate yield
                        hist = stock.history(period="5d")
                        price = hist['Close'].iloc[-1] if not hist.empty else 0.0
                        
                        amount = float(divs.iloc[-1])
                        yield_pct = round((amount / price) * 100, 2) if price > 0 else 0.0
                        
                        # Eğer tarih geçmiş bir yıldansa, bu yıla yansıt / Project the date to the current year (2026) if it's from a past year
                        # Bu, şirketin bir SONRAKİ ne zaman ödeyeceği konusunda gerçekçi bir tahmin verir / This gives a realistic estimate of when the company will pay NEXT
                        if latest_date.year < current_year:
                            try:
                                projected_date = latest_date.replace(year=current_year)
                            except ValueError:
                                # 29 Şubat durumunu idare et / Handle Feb 29 edge case
                                projected_date = latest_date.replace(year=current_year, day=28)
                        else:
                            projected_date = latest_date
                        
                        real_date_str = f"{projected_date.year}-{projected_date.month:02d}-{projected_date.day:02d}"
                        
                        # Eğer yansıtılan tarih bugünden önceyse 'Verildi', değilse 'Tahmini' olarak işaretle / If projected date is before today, mark as Verildi; otherwise Tahmini
                        if projected_date < datetime.now():
                            status_label = "Verildi"
                        else:
                            status_label = "Tahmini"
                        
                        base_name = existing_names.get(tick, tick)
                        
                        results.append({
                            "ticker": tick,
                            "name": base_name,
                            "ex_date": real_date_str,
                            "amount_tl": round(amount, 2),
                            "yield_pct": yield_pct,
                            "status": status_label
                        })
            except Exception as e:
                print(f"Error fetching div for {tick}: {e}")
                
        # JSON'a kaydet / Save to JSON
        json_path = os.path.join(APP_DATA_DIR, "bist100_temettu.json")
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(results, f, ensure_ascii=False, indent=4)
            
        self.finished.emit()

def load_app_data():
    path = get_data_path()
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
                if "assets" not in data: data["assets"] = {}
                if "portfolio" not in data: data["portfolio"] = {}
                if "favorites" not in data: data["favorites"] = []
                if "settings" not in data: data["settings"] = {"telegram_token": "YOUR_TOKEN"}
                return data
        except: pass
    return {"portfolio": {}, "assets": {}, "favorites": [], "alerts": [], "settings": {"telegram_token": "YOUR_TOKEN"}}

def save_app_data(data):
    with open(get_data_path(), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4)

class AIReportDialog(QDialog):
    def __init__(self, ticker, report_text, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.resize(680, 550)
        
        # Ana arka plan / Main background
        main_widget = QFrame()
        main_widget.setObjectName("MainFrame")
        main_widget.setStyleSheet("""
            QFrame#MainFrame {
                background-color: #0f172a;
                border: 1px solid #334155;
                border-radius: 16px;
            }
        """)
        
        main_lay = QVBoxLayout(self)
        main_lay.setContentsMargins(0, 0, 0, 0)
        main_lay.addWidget(main_widget)

        layout = QVBoxLayout(main_widget)
        layout.setSpacing(16)
        layout.setContentsMargins(24, 24, 24, 24)

        # Üst Başlık ve X Butonu / Header and X button
        header_lay = QHBoxLayout()
        header = QLabel(f"🤖  {ticker} — AI Analiz Raporu")
        header.setStyleSheet("color: #38bdf8; font-size: 18px; font-weight: bold; background: transparent; border: none;")
        
        btn_x = QPushButton("✕")
        btn_x.setFixedSize(32, 32)
        btn_x.setCursor(Qt.PointingHandCursor)
        btn_x.setStyleSheet("""
            QPushButton {
                background: transparent; color: #64748b; font-size: 16px; font-weight: bold; border: none; border-radius: 16px;
            }
            QPushButton:hover { background: #ef4444; color: white; }
        """)
        btn_x.clicked.connect(self.accept)
        
        header_lay.addWidget(header)
        header_lay.addStretch()
        header_lay.addWidget(btn_x)
        layout.addLayout(header_lay)

        # Ayraç / Separator
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setStyleSheet("background-color: #334155; border: none; max-height: 1px;")
        layout.addWidget(line)

        # Rapor Metni / Report Text
        self.text_area = QTextEdit()
        self.text_area.setReadOnly(True)
        self.text_area.setHtml(self._to_html(report_text))
        self.text_area.setStyleSheet("""
            QTextEdit {
                background-color: #1e293b; 
                border: 1px solid #334155;
                border-radius: 12px; 
                padding: 16px; 
                font-size: 14px;
                color: #f8fafc;
            }
            QScrollBar:vertical {
                border: none; background: #1e293b; width: 10px; border-radius: 5px; margin: 4px 2px 4px 2px;
            }
            QScrollBar::handle:vertical {
                background: #475569; min-height: 30px; border-radius: 3px;
            }
            QScrollBar::handle:vertical:hover { background: #64748b; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }
        """)
        layout.addWidget(self.text_area)

        # Alt Kapat Butonu / Bottom Close Button
        btn_close = QPushButton("ANLADIM, KAPAT")
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0284c7, stop:1 #0369a1);
                padding: 14px; font-weight: bold; border-radius: 10px; font-size: 14px; color: white; letter-spacing: 1px;
            }
            QPushButton:hover { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0369a1, stop:1 #075985); }
            QPushButton:pressed { background: #0c4a6e; }
        """)
        btn_close.clicked.connect(self.accept)
        layout.addWidget(btn_close)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._old_pos = e.globalPos()

    def mouseMoveEvent(self, e):
        if e.buttons() == Qt.LeftButton and hasattr(self, '_old_pos'):
            delta = e.globalPos() - self._old_pos
            self.move(self.x() + delta.x(), self.y() + delta.y())
            self._old_pos = e.globalPos()

    def _to_html(self, text):
        """
        Her satırı emoji başlığına göre renk kodlu HTML'e çevirir.
        Converts each line to color-coded HTML based on the emoji header.
        """
        lines = text.strip().split("\n")
        parts = [
            "<html><body style='font-family: \"Segoe UI\", sans-serif;"
            "background:#1e293b; color:#e2e8f0; line-height:1.6; font-size:14px;'>"
        ]
        for line in lines:
            line = line.strip()
            if not line:
                parts.append("<br>")
                continue
            color = "#f8fafc" # Varsayılan yazı rengi
            bold = False
            upper = line.upper()
            is_header = False
            header_color = ""
            
            if line.startswith("\U0001f4ca") or "TEKNiK" in upper or "TEKNİK" in upper:
                header_color = "#38bdf8"; is_header = True
                if not line.startswith("\U0001f4ca") and not line.startswith("📊"): line = f"📊 {line}"
            elif line.startswith("\U0001f4f0") or "HABERLER" in upper:
                header_color = "#a78bfa"; is_header = True
                if not line.startswith("\U0001f4f0") and not line.startswith("📰"): line = f"📰 {line}"
            elif line.startswith("\U0001f4c8") or "GÖRÜNÜM" in upper or "GORUNUM" in upper:
                header_color = "#34d399"; is_header = True
                if not line.startswith("\U0001f4c8") and not line.startswith("📈"): line = f"📈 {line}"
            elif line.startswith("\U0001f3af") or "KARAR" in upper:
                is_header = True
                if not line.startswith("\U0001f3af") and not line.startswith("🎯"): line = f"🎯 {line}"
                if " SAT" in upper:
                    header_color = "#ef4444"
                elif " AL" in upper:
                    header_color = "#10b981"
                else:
                    header_color = "#fbbf24"
            elif "\u26a0" in line or "RİSK" in upper or "RISK" in upper:
                header_color = "#fbbf24"; is_header = True
                if not "\u26a0" in line and not line.startswith("⚠️"): line = f"⚠️ {line}"

            if is_header:
                parts.append(
                    f"<div style='margin-top: 14px; margin-bottom: 4px;'>"
                    f"<b style='color:{header_color}; font-size:15px; letter-spacing: 0.5px;'>{line}</b>"
                    f"</div>"
                )
            else:
                parts.append(f"<div style='color:#e2e8f0; margin-bottom: 6px;'>{line}</div>")
                
        parts.append("</body></html>")
        return "".join(parts)

def apply_combo_view(combo):
    view = QListView()
    view.setStyleSheet("""
        QListView {
            background-color: #1e293b;
            color: #f8fafc;
            border: 1px solid #334155;
            selection-background-color: #0ea5e9;
            selection-color: white;
            outline: none;
            border-radius: 8px;
            padding: 2px;
        }
        QListView::item {
            min-height: 32px;
            padding: 4px 12px;
            border-radius: 6px;
            margin: 2px;
        }
        QListView::item:hover {
            background-color: #334155;
        }
        QScrollBar:vertical {
            border: none;
            background: #0f172a;
            width: 16px; 
            margin: 0px;
            border-radius: 8px;
        }
        QScrollBar::handle:vertical {
            background: #475569;
            min-height: 30px;
            border-radius: 8px;
        }
        QScrollBar::handle:vertical:hover {
            background: #64748b;
        }
        QScrollBar::handle:vertical:pressed {
            background: #94a3b8;
        }
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
            border: none;
            background: none;
            height: 0px;
        }
        QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
            background: none;
        }
    """)
    combo.setView(view)
    # Fix for QComboBox popup inheriting translucent background on frameless windows
    container = combo.view().parentWidget()
    if container:
        container.setWindowFlags(Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        container.setAttribute(Qt.WA_TranslucentBackground, True)
        container.setStyleSheet("background-color: transparent;")
        
    # Bug Fix: QListView scrolling on translucent windows causes pixels to erase (BitBlt bug).
    # Force the viewport to fully repaint items on scroll.
    view.verticalScrollBar().valueChanged.connect(lambda _: view.viewport().update())


class EditStockDialog(QDialog):
    def __init__(self, ticker, current_lot, current_cost, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedSize(380, 420)
        self.ticker = ticker
        self.current_lot = current_lot
        self.current_cost = current_cost
        self.final_lot = current_lot
        self.final_avg = current_cost
        
        main_lay = QVBoxLayout(self)
        main_lay.setContentsMargins(10, 10, 10, 10)
        
        self.bg_frame = QFrame(self)
        self.bg_frame.setStyleSheet("""
            QFrame#BgFrame {
                background: #0f172a;
                border: 1px solid #334155;
                border-radius: 12px;
            }
        """)
        self.bg_frame.setObjectName("BgFrame")
        
        # Glow Effect
        self.shadow = QGraphicsDropShadowEffect(self)
        self.shadow.setBlurRadius(20); self.shadow.setXOffset(0); self.shadow.setYOffset(0)
        self.shadow.setColor(QColor(0, 0, 0, 180))
        self.bg_frame.setGraphicsEffect(self.shadow)
        
        main_lay.addWidget(self.bg_frame)
        
        lay = QVBoxLayout(self.bg_frame)
        lay.setContentsMargins(20, 20, 20, 20)
        lay.setSpacing(15)
        
        # Header Layout
        h_lay = QHBoxLayout()
        lbl_title = QLabel(f"{ticker} Düzenle")
        lbl_title.setStyleSheet("font-size: 18px; font-weight: bold; color: #38bdf8;")
        
        btn_close = QPushButton("✕")
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setFixedSize(32, 32)
        btn_close.setStyleSheet("""
            QPushButton { background: transparent; color: #94a3b8; font-size: 16px; border: none; border-radius: 6px; }
            QPushButton:hover { background: #ef4444; color: white; }
        """)
        btn_close.clicked.connect(self.reject)
        
        h_lay.addWidget(lbl_title)
        h_lay.addStretch()
        h_lay.addWidget(btn_close)
        
        lay.addLayout(h_lay)
        lay.addSpacing(10)
        
        lbl_current = QLabel(f"<b>Mevcut:</b> {current_lot} Lot @ {current_cost:.2f} TL")
        lbl_current.setStyleSheet("color: #cbd5e1; font-size: 14px;")
        lay.addWidget(lbl_current)
        
        lay.addWidget(QLabel("Yeni Alınan Lot:", styleSheet="color: #cbd5e1; font-weight: bold;"))
        self.spin_new_lot = QSpinBox()
        self.spin_new_lot.setRange(0, 1000000)
        self.spin_new_lot.setStyleSheet("""
            QSpinBox {
                background: #1e293b; color: #f8fafc; border: 1px solid #334155; 
                border-radius: 6px; padding: 8px 12px; font-weight: bold;
            }
            QSpinBox:focus { border-color: #0ea5e9; }
        """)
        lay.addWidget(self.spin_new_lot)
        
        lay.addWidget(QLabel("Alış Fiyatı (TL):", styleSheet="color: #cbd5e1; font-weight: bold;"))
        self.spin_new_price = QDoubleSpinBox()
        self.spin_new_price.setRange(0.01, 100000.0)
        self.spin_new_price.setDecimals(2)
        self.spin_new_price.setStyleSheet("""
            QDoubleSpinBox {
                background: #1e293b; color: #f8fafc; border: 1px solid #334155; 
                border-radius: 6px; padding: 8px 12px; font-weight: bold;
            }
            QDoubleSpinBox:focus { border-color: #0ea5e9; }
            QDoubleSpinBox::up-button, QDoubleSpinBox::down-button { width: 0px; }
        """)
        lay.addWidget(self.spin_new_price)
        
        self.lbl_result = QLabel(f"Yeni Ortalama: {current_cost:.2f} TL")
        self.lbl_result.setStyleSheet("color: #0ea5e9; font-weight: bold; font-size: 15px; margin-top: 10px;")
        lay.addWidget(self.lbl_result)
        
        self.spin_new_lot.valueChanged.connect(self.calculate)
        self.spin_new_price.valueChanged.connect(self.calculate)
        
        lay.addStretch()
        self.btn_save = QPushButton("HESAPLA VE KAYDET")
        self.btn_save.setCursor(Qt.PointingHandCursor)
        self.btn_save.setFixedHeight(46)
        self.btn_save.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #0284c7, stop:1 #0ea5e9);
                color: #fff; border-radius: 8px; font-size: 14px; font-weight: bold; border: none;
            }
            QPushButton:hover  { background: #0369a1; }
            QPushButton:pressed{ background: #075985; }
        """)
        self.btn_save.clicked.connect(self.accept)
        lay.addWidget(self.btn_save)
        
        try:
            p = yf.Ticker(ticker).fast_info['last_price']
            self.spin_new_price.setValue(p)
        except: pass

    def calculate(self):
        new_lot = self.spin_new_lot.value()
        new_price = self.spin_new_price.value()
        total_lot = self.current_lot + new_lot
        if total_lot > 0:
            new_avg = ((self.current_lot * self.current_cost) + (new_lot * new_price)) / total_lot
            self.lbl_result.setText(f"Yeni Ortalama: {new_avg:.2f} TL")
            self.final_lot = total_lot; self.final_avg = new_avg

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag_pos = e.globalPos() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if e.buttons() == Qt.LeftButton and hasattr(self, "_drag_pos"):
            self.move(e.globalPos() - self._drag_pos)

class AddAssetDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedSize(380, 340)
        
        main_lay = QVBoxLayout(self)
        main_lay.setContentsMargins(10, 10, 10, 10)
        
        self.bg_frame = QFrame(self)
        self.bg_frame.setStyleSheet("""
            QFrame#BgFrame {
                background: #0f172a;
                border: 1px solid #334155;
                border-radius: 12px;
            }
        """)
        self.bg_frame.setObjectName("BgFrame")
        
        # Glow Effect
        self.shadow = QGraphicsDropShadowEffect(self)
        self.shadow.setBlurRadius(20); self.shadow.setXOffset(0); self.shadow.setYOffset(0)
        self.shadow.setColor(QColor(0, 0, 0, 180))
        self.bg_frame.setGraphicsEffect(self.shadow)
        
        main_lay.addWidget(self.bg_frame)
        
        lay = QVBoxLayout(self.bg_frame)
        lay.setContentsMargins(20, 20, 20, 20)
        lay.setSpacing(15)
        
        # Header Layout
        h_lay = QHBoxLayout()
        lbl_title = QLabel("VARLIK EKLE")
        lbl_title.setStyleSheet("font-size: 18px; font-weight: bold; color: #38bdf8;")
        
        btn_close = QPushButton("✕")
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setFixedSize(32, 32)
        btn_close.setStyleSheet("""
            QPushButton { background: transparent; color: #94a3b8; font-size: 16px; border: none; border-radius: 6px; }
            QPushButton:hover { background: #ef4444; color: white; }
        """)
        btn_close.clicked.connect(self.reject)
        
        h_lay.addWidget(lbl_title)
        h_lay.addStretch()
        h_lay.addWidget(btn_close)
        
        lay.addLayout(h_lay)
        lay.addSpacing(10)
        
        lay.addWidget(QLabel("Varlık Türü:", styleSheet="color: #cbd5e1; font-weight: bold;"))
        self.combo = QComboBox()
        self.combo.addItems(ASSET_TYPES)
        self.combo.setStyleSheet("""
            QComboBox {
                background: #1e293b; color: #f8fafc; border: 1px solid #334155; 
                border-radius: 6px; padding: 8px 12px; font-weight: bold;
            }
            QComboBox:focus { border-color: #0ea5e9; }
            QComboBox::drop-down { border: none; }
            QComboBox::down-arrow { image: none; }
        """)
        apply_combo_view(self.combo)
        lay.addWidget(self.combo)
        
        lay.addWidget(QLabel("Miktar (Adet/Gr):", styleSheet="color: #cbd5e1; font-weight: bold;"))
        self.spin = QDoubleSpinBox()
        self.spin.setRange(0, 1000000)
        self.spin.setDecimals(2)
        self.spin.setStyleSheet("""
            QDoubleSpinBox {
                background: #1e293b; color: #f8fafc; border: 1px solid #334155; 
                border-radius: 6px; padding: 8px 12px; font-weight: bold;
            }
            QDoubleSpinBox:focus { border-color: #0ea5e9; }
            QDoubleSpinBox::up-button, QDoubleSpinBox::down-button { width: 0px; }
        """)
        lay.addWidget(self.spin)
        
        lay.addStretch()
        self.btn = QPushButton("VARLIĞI KAYDET")
        self.btn.setCursor(Qt.PointingHandCursor)
        self.btn.setFixedHeight(46)
        self.btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #0284c7, stop:1 #0ea5e9);
                color: #fff; border-radius: 8px; font-size: 14px; font-weight: bold; border: none;
            }
            QPushButton:hover  { background: #0369a1; }
            QPushButton:pressed{ background: #075985; }
        """)
        self.btn.clicked.connect(self.accept)
        lay.addWidget(self.btn)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag_pos = e.globalPos() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if e.buttons() == Qt.LeftButton and hasattr(self, "_drag_pos"):
            self.move(e.globalPos() - self._drag_pos)

class UpdateWorker(QThread):
    finished = pyqtSignal(dict)
    error_occurred = pyqtSignal(str)

    def run(self):
        try:
            from concurrent.futures import ThreadPoolExecutor
            engine = FinanceEngine()
            current_data = load_app_data()
            favs = current_data.get("favorites", [])
            portfolio = current_data.get("portfolio", {})
            
            with ThreadPoolExecutor(max_workers=2) as executor:
                # Hem fiyat hem de haber çekimini aynı anda başlat / Start both price fetching and news fetching simultaneously
                data_future = executor.submit(engine.get_full_data_parallel, portfolio, favs)
                all_tickers = list(set(favs + list(portfolio.keys())))
                news_future = executor.submit(engine.fetch_and_cache_news, all_tickers)
                
                results = data_future.result()
                news = news_future.result()
            
            # --- Eksik geçmişi doldur (YENİ) / Fill missing history (NEW) ---
            try:
                assets = current_data.get("assets", {})
                user_id = globals().get("CURRENT_USER_ID", 0)
                filled_count = engine.fill_history_gaps(user_id, portfolio, assets, days=30)
                if filled_count > 0:
                    print(f"Filled {filled_count} historical gaps.")
            except Exception as ge:
                logging.error(f"Background history fill error: {ge}")

            summary = engine.calculate_summary(results)
            summary["news"] = news
            summary["user_assets"] = current_data.get("assets", {})
            self.finished.emit(summary)
        except Exception as e:
            import traceback
            traceback.print_exc()
            self.error_occurred.emit(str(e))

class AIChatWorker(QThread):
    finished = pyqtSignal(str)
    def __init__(self, message, api_key, image_path=None):
        super().__init__()
        self.msg = message
        self.api_key = api_key
        self.image_path = image_path
        self.engine = FinanceEngine()
    def run(self):
        try:
            res = self.engine.ask_ai_assistant(self.msg, self.api_key, self.image_path)
            self.finished.emit(res)
        except Exception as e:
            self.finished.emit(f"Hata: {e}")

class ChatLineEdit(QLineEdit):
    """Custom QLineEdit to handle image paste events."""
    imagePasted = pyqtSignal(str)

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.Paste):
            if self.handle_paste():
                return
        super().keyPressEvent(event)

    def handle_paste(self):
        clipboard = QApplication.clipboard()
        mime_data = clipboard.mimeData()
        if mime_data.hasImage():
            image = clipboard.image()
            if not image.isNull():
                temp_dir = os.path.join(os.getcwd(), "app_data", "temp")
                os.makedirs(temp_dir, exist_ok=True)
                file_path = os.path.join(temp_dir, f"paste_{datetime.now().strftime('%Y%p%M%S')}.png")
                if image.save(file_path, "PNG"):
                    self.imagePasted.emit(file_path)
                    return True
        return False

class StyledCard(QFrame):
    def __init__(self, title, widget):
        super().__init__()
        self.setObjectName("Card")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 15, 15, 15)
        lbl = QLabel(title.upper())
        lbl.setStyleSheet("color: #94a3b8; font-size: 11px; font-weight: bold; letter-spacing: 1px;")
        layout.addWidget(lbl)
        layout.addWidget(widget)

class AddStockDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedSize(400, 520)

        main_lay = QVBoxLayout(self)
        main_lay.setContentsMargins(10, 10, 10, 10)

        self.bg_frame = QFrame(self)
        self.bg_frame.setStyleSheet("""
            QFrame#BgFrame {
                background: #0f172a;
                border: 1px solid #334155;
                border-radius: 12px;
            }
        """)
        self.bg_frame.setObjectName("BgFrame")

        self.shadow = QGraphicsDropShadowEffect(self)
        self.shadow.setBlurRadius(20); self.shadow.setXOffset(0); self.shadow.setYOffset(0)
        self.shadow.setColor(QColor(0, 0, 0, 180))
        self.bg_frame.setGraphicsEffect(self.shadow)

        main_lay.addWidget(self.bg_frame)

        lay = QVBoxLayout(self.bg_frame)
        lay.setContentsMargins(20, 20, 20, 20)
        lay.setSpacing(15)

        # Header
        h_lay = QHBoxLayout()
        title_lbl = QLabel("PORTFÖYE HİSSE EKLE")
        title_lbl.setStyleSheet("color: #38bdf8; font-size: 16px; font-weight: bold;")
        h_lay.addWidget(title_lbl)
        h_lay.addStretch()
        
        btn_close = QPushButton("✕")
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setStyleSheet("""
            QPushButton { color: #94a3b8; font-weight: bold; font-size: 16px; border: none; background: transparent; }
            QPushButton:hover { color: #ef4444; }
        """)
        btn_close.clicked.connect(self.reject)
        h_lay.addWidget(btn_close)
        lay.addLayout(h_lay)

        # Form
        lay.addWidget(QLabel("Hisse Kodu:", styleSheet="color: #cbd5e1; font-weight: bold; font-size: 13px;"))
        self.combo_ticker = QComboBox()
        self.combo_ticker.addItems(["Seçiniz..."] + BIST100_TICKERS)
        self.combo_ticker.setStyleSheet("""
            QComboBox {
                background: #1e293b; color: white; border: 1px solid #334155; 
                border-radius: 6px; padding: 10px; font-weight: bold; font-size: 13px;
            }
            QComboBox:focus { border-color: #0ea5e9; }
            QComboBox::drop-down { border: none; }
            QComboBox::down-arrow { image: none; }
        """)
        apply_combo_view(self.combo_ticker)
        self.combo_ticker.currentTextChanged.connect(self.update_current_price)
        lay.addWidget(self.combo_ticker)

        self.lbl_current_price = QLabel("Fiyat: Bekleniyor...")
        self.lbl_current_price.setStyleSheet("color: #22c55e; font-weight: bold; font-size: 13px;")
        lay.addWidget(self.lbl_current_price)

        lay.addWidget(QLabel("Lot Miktarı:", styleSheet="color: #cbd5e1; font-weight: bold; font-size: 13px;"))
        self.spin_lot = QSpinBox()
        self.spin_lot.setRange(1, 1000000); self.spin_lot.setValue(1)
        self.spin_lot.setStyleSheet("""
            QSpinBox { background: #1e293b; color: white; border: 1px solid #334155; border-radius: 6px; padding: 10px; font-size: 13px; }
            QSpinBox:focus { border-color: #0ea5e9; }
            QSpinBox::up-button, QSpinBox::down-button { width: 0px; }
        """)
        lay.addWidget(self.spin_lot)

        lay.addWidget(QLabel("Maliyet (TL):", styleSheet="color: #cbd5e1; font-weight: bold; font-size: 13px;"))
        self.spin_cost = QDoubleSpinBox()
        self.spin_cost.setRange(0.01, 100000.0); self.spin_cost.setValue(10.0)
        self.spin_cost.setDecimals(2)
        self.spin_cost.setStyleSheet("""
            QDoubleSpinBox { background: #1e293b; color: white; border: 1px solid #334155; border-radius: 6px; padding: 10px; font-size: 13px; }
            QDoubleSpinBox:focus { border-color: #0ea5e9; }
            QDoubleSpinBox::up-button, QDoubleSpinBox::down-button { width: 0px; }
        """)
        lay.addWidget(self.spin_cost)

        lay.addStretch()

        self.btn_save = QPushButton("HİSSEYİ KAYDET")
        self.btn_save.setCursor(Qt.PointingHandCursor)
        self.btn_save.setFixedHeight(45)
        self.btn_save.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #0284c7, stop:1 #0ea5e9);
                color: #fff; border-radius: 8px; font-size: 14px; font-weight: bold; border: none;
            }
            QPushButton:hover  { background: #0369a1; }
            QPushButton:pressed{ background: #075985; }
        """)
        self.btn_save.clicked.connect(self.accept)
        lay.addWidget(self.btn_save)

        self.update_current_price(self.combo_ticker.currentText())

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag_pos = e.globalPos() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if e.buttons() == Qt.LeftButton and hasattr(self, "_drag_pos"):
            self.move(e.globalPos() - self._drag_pos)

    def update_current_price(self, ticker):
        try:
            full_ticker = ticker if ticker.endswith(".IS") else ticker + ".IS"
            stock = yf.Ticker(full_ticker)
            price = stock.fast_info['last_price']
            self.lbl_current_price.setText(f"Güncel Fiyat: {price:.2f} TL")
            self.spin_cost.setValue(price)
        except:
            self.lbl_current_price.setText("Fiyat: Veri alınamadı")

class ChartDialog(QDialog):
    def __init__(self, ticker, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"{ticker} - Analiz")
        self.resize(100, 100)
        self.plot_chart(ticker)

    def plot_chart(self, ticker):
        try:
            full_ticker = ticker if ticker.endswith(".IS") or "=" in ticker or "-" in ticker else ticker + ".IS"
            df = yf.Ticker(full_ticker).history(period="1y", interval="1d")
            if df.empty: 
                self.close(); return
            df['MA20'] = df['Close'].rolling(window=20).mean()
            delta = df['Close'].diff()
            gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
            loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
            df['RSI'] = 100 - (100 / (1 + (gain / loss)))
            fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.1, row_width=[0.3, 0.7])
            fig.add_trace(go.Candlestick(x=df.index, open=df['Open'], high=df['High'], low=df['Low'], close=df['Close'], name='Fiyat'), row=1, col=1)
            fig.add_trace(go.Scatter(x=df.index, y=df['MA20'], line=dict(color='#fbbf24', width=1.5), name='MA20'), row=1, col=1)
            fig.add_trace(go.Scatter(x=df.index, y=df['RSI'], line=dict(color='#f97316', width=2), name='RSI'), row=2, col=1)
            fig.update_layout(template="plotly_dark", xaxis_rangeslider_visible=False, paper_bgcolor="#0f172a", plot_bgcolor="#0f172a")
            path = os.path.join(APP_DATA_DIR, "temp_chart.html")
            fig.write_html(path, include_plotlyjs='inline')
            webbrowser.open(f"file:///{path}")
            self.close()
        except Exception as e: 
            print(f"Grafik Hatası: {e}"); self.close()

class CustomTitleBar(QWidget):
    """Modern frameless title bar for a unified look."""
    def __init__(self, parent):
        super().__init__(parent)
        self.parent = parent
        self.setFixedHeight(38)
        self.setStyleSheet("background: #1e293b; border-bottom: 1px solid #334155;")
        
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 0, 8, 0)
        layout.setSpacing(10)

        # Money icon + App name
        # Crowned Wealth Icon (Custom SVG-like styling)
        self.lbl_icon = QLabel("👑") # Fallback to crown if image is loading
        self.lbl_icon.setFixedSize(24, 24)
        self.lbl_icon.setAlignment(Qt.AlignCenter)
        self.lbl_icon.setStyleSheet("""
            font-size: 16px; 
            background: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5, stop:0 #fbbf24, stop:1 transparent);
            border-radius: 12px;
            color: #ffffff;
            border: none;
        """)
        
        self.lbl_title = QLabel("Plutus")
        self.lbl_title.setStyleSheet("""
            color: #f8fafc; font-size: 14px; font-weight: 800; 
            letter-spacing: 2px; font-family: 'Segoe UI Variable Display', 'Segoe UI Semibold';
            background: transparent; border: none;
        """)
        
        layout.addWidget(self.lbl_icon)
        layout.addWidget(self.lbl_title)
        layout.addStretch()

        # Window Controls
        btn_style = """
            QPushButton { 
                background: transparent; border: none; font-size: 16px; color: #94a3b8; 
                width: 32px; height: 38px; border-radius: 0;
            }
            QPushButton:hover { background: #334155; color: #f8fafc; }
        """
        self.btn_min = QPushButton("−")
        self.btn_min.setStyleSheet(btn_style)
        self.btn_min.clicked.connect(self.parent.showMinimized)
        
        self.btn_max = QPushButton("⛶")
        self.btn_max.setStyleSheet(btn_style)
        self.btn_max.clicked.connect(self._toggle_max)
        
        self.btn_close = QPushButton("✕")
        self.btn_close.setStyleSheet(btn_style + " QPushButton:hover { background: #ef4444; color: white; }")
        self.btn_close.clicked.connect(self.parent.close)

        layout.addWidget(self.btn_min)
        layout.addWidget(self.btn_max)
        layout.addWidget(self.btn_close)

        self._start_pos = None

    def _toggle_max(self):
        if self.parent.isMaximized():
            self.parent.showNormal()
            self.btn_max.setText("⛶")
        else:
            self.parent.showMaximized()
            self.btn_max.setText("❐")

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._start_pos = event.globalPos()

    def mouseMoveEvent(self, event):
        if self._start_pos is not None:
            delta = event.globalPos() - self._start_pos
            self.parent.move(self.parent.pos() + delta)
            self._start_pos = event.globalPos()

    def mouseReleaseEvent(self, event):
        self._start_pos = None

    def mouseDoubleClickEvent(self, event):
        self._toggle_max()

class FinanceApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.engine = FinanceEngine() if FinanceEngine else None
        self.setWindowTitle("Plutus")
        self.setGeometry(100, 100, 1400, 900)
        self.setWindowFlags(Qt.FramelessWindowHint) # Set frameless
        self.setAttribute(Qt.WA_TranslucentBackground, False)
        self.setStyleSheet(self.init_styles())
        self.init_ui()
        self._apply_global_animations()
        self.start_update()

    def _apply_global_animations(self):
        # 1. Action Buttons Hover (Scale + Shadow)
        buttons = self.findChildren(QPushButton, "ActionBtn")
        for btn in buttons:
            self._setup_hover_anim(btn, glow_color="#38bdf850")
            
        # Logout button specific
        logout = self.findChild(QPushButton, "LogoutBtn")
        if logout:
            self._setup_hover_anim(logout, glow_color="#ef444450")
            
    def _setup_hover_anim(self, widget, glow_color="#ffffff20"):
        # Shadow effect (invisible by default)
        shadow = QGraphicsDropShadowEffect(widget)
        shadow.setBlurRadius(0); shadow.setOffset(0, 0)
        shadow.setColor(QColor(glow_color))
        widget.setGraphicsEffect(shadow)
        
        def on_enter(e):
            if hasattr(widget, "_anim_glow"): widget._anim_glow.stop()
            # Glow
            a1 = QPropertyAnimation(shadow, b"blurRadius")
            a1.setDuration(250); a1.setStartValue(shadow.blurRadius()); a1.setEndValue(20)
            a1.setEasingCurve(QEasingCurve.OutCubic); widget._anim_glow = a1; a1.start()
            
        def on_leave(e):
            if hasattr(widget, "_anim_glow"): widget._anim_glow.stop()
            a1 = QPropertyAnimation(shadow, b"blurRadius")
            a1.setDuration(300); a1.setStartValue(shadow.blurRadius()); a1.setEndValue(0)
            a1.setEasingCurve(QEasingCurve.OutCubic); widget._anim_glow = a1; a1.start()
            
        widget.enterEvent = on_enter
        widget.leaveEvent = on_leave

    def init_styles(self):
        return """
            QMainWindow, QWidget { background-color: #0f172a; color: #f8fafc; font-family: 'Segoe UI Variable Display', 'Segoe UI', 'Inter', 'Outfit', 'sans-serif'; }
            QTabWidget::pane { border: 1px solid #1e293b; background: #0f172a; border-radius: 8px; margin-top: -1px; }
            QTabBar::tab {
                background: #1e293b; color: #94a3b8; padding: 12px 20px;
                border-top-left-radius: 8px; border-top-right-radius: 8px;
                margin-right: 4px; font-weight: bold; font-size: 11px;
            }
            QTabBar::tab:hover {
                background: #334155; color: #f8fafc;
            }
            QTabBar::tab:selected {
                background: #0ea5e9; color: white;
            }
            QFrame#Card { background-color: #1e293b; border-radius: 12px; border: 1px solid #334155; }
            QTableWidget { background-color: transparent; border: none; gridline-color: #334155; }
            QHeaderView::section { background-color: #1e293b; color: #38bdf8; padding: 10px; border: none; font-weight: bold; font-size: 11px; }
            QPushButton#ActionBtn { background-color: #0ea5e9; color: white; border-radius: 6px; padding: 10px; font-weight: bold; }
            QPushButton#DangerBtn { background-color: #ef4444; color: white; border-radius: 6px; padding: 10px; font-weight: bold; }
            QComboBox { 
                background-color: #0f172a; 
                color: #f8fafc; 
                border: 1px solid #334155; 
                border-radius: 8px; 
                padding: 6px 14px; 
                min-width: 120px;
                font-size: 13px;
                font-weight: 500;
            }
            QComboBox:hover {
                border-color: #38bdf8;
                background-color: #1e293b;
            }
            QComboBox::drop-down { 
                border: none; 
                width: 32px; 
                background: transparent;
            }
            QComboBox::down-arrow { 
                image: none; 
                border-left: 5px solid transparent;
                border-right: 5px solid transparent;
                border-top: 5px solid #94a3b8;
                margin-right: 8px;
            }
            QComboBox QAbstractItemView {
                background-color: #1e293b;
                color: #f8fafc;
                border: 1px solid #334155;
                selection-background-color: #0ea5e9;
                selection-color: white;
                outline: none;
                border-radius: 8px;
                padding: 6px;
                margin-top: 4px;
            }
            QComboBox QAbstractItemView::item {
                min-height: 32px;
                padding: 4px 12px;
                border-radius: 6px;
                margin: 2px;
            }
            QComboBox QAbstractItemView::item:hover {
                background-color: #334155;
            }
        """

    def init_ui(self):
        central = QWidget(); self.setCentralWidget(central)
        central.setStyleSheet("background: #0f172a; border-radius: 0;")
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0) # Remove outer margins for title bar
        layout.setSpacing(0)

        # Custom Title Bar
        self.title_bar = CustomTitleBar(self)
        layout.addWidget(self.title_bar)

        # Main Content Area
        content_w = QWidget()
        content_lay = QVBoxLayout(content_w)
        content_lay.setContentsMargins(15, 10, 15, 15)
        content_lay.setSpacing(10)
        
        header = QHBoxLayout()
        v_info = QVBoxLayout()
        v_info.setSpacing(0)
        lbl_header_title = QLabel("PORTFÖY ÖZETİ")
        lbl_header_title.setStyleSheet("color:#94a3b8; font-size:10px; font-weight:bold; letter-spacing:2px;")
        
        vals_row = QHBoxLayout()
        vals_row.setSpacing(24)
        
        # Block 1: My Portfolio Value
        v_stock = QVBoxLayout(); v_stock.setSpacing(1)
        lbl_stock_title = QLabel("👑 PLUTUS PORTFÖY")
        lbl_stock_title.setStyleSheet("""
            color:#fbbf24; font-size:10px; font-weight:bold; letter-spacing:2px;
            font-family: 'Segoe UI Variable Display', 'Segoe UI Semibold';
        """)
        self.lbl_info = QLabel("Yükleniyor...")
        self.lbl_info.setStyleSheet("font-size: 22px; font-weight: bold; color: #22c55e;")
        v_stock.addWidget(lbl_stock_title)
        v_stock.addWidget(self.lbl_info)
        
        # Divider
        div = QLabel("|")
        div.setStyleSheet("color:#334155; font-size:28px; padding: 0 4px;")
        div.setAlignment(Qt.AlignVCenter)
        
        # Block 2: Total Assets
        v_total = QVBoxLayout(); v_total.setSpacing(1)
        lbl_total_title = QLabel("💰 TÜM VARLIĞIM")
        lbl_total_title.setStyleSheet("color:#64748b; font-size:10px; font-weight:bold; letter-spacing:1px;")
        self.lbl_total = QLabel("-")
        self.lbl_total.setStyleSheet("font-size: 22px; font-weight: bold; color: #38bdf8;")
        v_total.addWidget(lbl_total_title)
        v_total.addWidget(self.lbl_total)
        
        vals_row.addLayout(v_stock)
        vals_row.addWidget(div)
        vals_row.addLayout(v_total)
        
        v_info.addWidget(lbl_header_title)
        v_info.addLayout(vals_row)
        header.addLayout(v_info); header.addStretch()

        btn_refresh = QPushButton("🔄 VERİLERİ GÜNCELLE"); btn_refresh.setObjectName("ActionBtn")
        btn_refresh.clicked.connect(self.start_update)
        header.addWidget(btn_refresh)

        btn_logout = QPushButton("🚶 ÇIKIŞ")
        btn_logout.setObjectName("LogoutBtn")
        btn_logout.setCursor(Qt.PointingHandCursor)
        btn_logout.setStyleSheet("""
            QPushButton#LogoutBtn {
                background: #1e293b; color: #ef4444; border: 1px solid #ef4444;
                border-radius: 4px; padding: 6px 12px; font-size: 11px; font-weight: bold;
            }
        """)
        btn_logout.clicked.connect(self._logout)
        header.addWidget(btn_logout)

        content_lay.addLayout(header)
        self.tabs = QTabWidget(); content_lay.addWidget(self.tabs)
        layout.addWidget(content_w)
        
        # 1. Stock Portfolio Tab
        self.stock_tab = QWidget(); vbox = QVBoxLayout(self.stock_tab); vbox.setContentsMargins(0, 0, 0, 0); vbox.setSpacing(0)
        
        # Top Tool Bar
        top_bar = QWidget(); top_bar.setStyleSheet("background:#1e293b; border-bottom: 1px solid #334155;")
        top_lay = QHBoxLayout(top_bar); top_lay.setContentsMargins(16, 12, 16, 12)
        lbl_port = QLabel("📈  PORTFÖY DETAYLARI")
        lbl_port.setStyleSheet("color:#38bdf8; font-size:14px; font-weight:bold; letter-spacing:1px;")
        
        btn_add = QPushButton("➕ YENİ HİSSE EKLE")
        btn_add.setCursor(Qt.PointingHandCursor)
        btn_add.setStyleSheet("background:#0ea5e9; color:white; padding:8px 16px; border-radius:6px; font-weight:bold;")
        btn_add.clicked.connect(self.add_stock_ui)
        
        btn_pdf = QPushButton("📕 PDF RAPOR")
        btn_pdf.setCursor(Qt.PointingHandCursor)
        btn_pdf.setStyleSheet("background:#ef4444; color:white; padding:8px 16px; border-radius:6px; font-weight:bold;")
        btn_pdf.clicked.connect(lambda: self.export_portfolio("pdf"))

        btn_excel = QPushButton("📗 EXCEL ÇIKTI")
        btn_excel.setCursor(Qt.PointingHandCursor)
        btn_excel.setStyleSheet("background:#22c55e; color:white; padding:8px 16px; border-radius:6px; font-weight:bold;")
        btn_excel.clicked.connect(lambda: self.export_portfolio("excel"))
        
        top_lay.addWidget(lbl_port); top_lay.addStretch()
        top_lay.addWidget(btn_pdf); top_lay.addWidget(btn_excel); top_lay.addWidget(btn_add)
        vbox.addWidget(top_bar)
        
        self.port_scroll = QScrollArea(); self.port_scroll.setWidgetResizable(True)
        self.port_scroll.setStyleSheet("QScrollArea{border:none; background:#0f172a;} QScrollBar:vertical{background:#1e293b; width:8px; border-radius:4px;} QScrollBar::handle:vertical{background:#334155; border-radius:4px;}")
        self.port_inner = QWidget(); self.port_inner.setStyleSheet("background:#0f172a;")
        self.port_vbox = QVBoxLayout(self.port_inner); self.port_vbox.setSpacing(10); self.port_vbox.setContentsMargins(12, 12, 12, 12)
        self.port_vbox.addStretch()
        self.port_scroll.setWidget(self.port_inner)
        vbox.addWidget(self.port_scroll)
        
        self.tabs.addTab(self.stock_tab, "📈 HİSSE PORTFÖYÜ")

        # 4. Dividends and Goals Tab
        self.div_tab = QWidget(); div_layout = QVBoxLayout(self.div_tab); div_layout.setContentsMargins(0, 0, 0, 0); div_layout.setSpacing(0)
        
        # Container for top tools (to prevent spacers from overlapping div_scroll)
        div_top_widget = QWidget()
        div_top_layout = QVBoxLayout(div_top_widget)
        div_top_layout.setContentsMargins(0,0,0,0)
        div_top_layout.setSpacing(0)
        
        # Top Panel: Passive Income Counter
        d_header = QWidget()
        d_header.setStyleSheet("background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #10b981, stop:1 #047857); border-radius:8px; margin:6px;")
        d_header.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        dh_lay = QVBoxLayout(d_header); dh_lay.setContentsMargins(10, 8, 10, 8); dh_lay.setSpacing(2)
        
        lbl_dh = QLabel("💵 TAHMİNİ PASİF GELİR SAYACI")
        lbl_dh.setStyleSheet("color:#d1fae5; font-size:11px; font-weight:bold; letter-spacing:1px; background:transparent;")
        lbl_dh.setAlignment(Qt.AlignCenter)
        
        self.lbl_total_div_year = QLabel("0.00 TL")
        self.lbl_total_div_year.setStyleSheet("color:#ffffff; font-size:26px; font-weight:bold; background:transparent;")
        self.lbl_total_div_year.setAlignment(Qt.AlignCenter)
        
        self.lbl_total_div_month = QLabel("Aylık Ortalama: 0.00 TL")
        self.lbl_total_div_month.setStyleSheet("color:#a7f3d0; font-size:12px; font-weight:bold; background:transparent;")
        self.lbl_total_div_month.setAlignment(Qt.AlignCenter)
        
        dh_lay.addWidget(lbl_dh)
        dh_lay.addWidget(self.lbl_total_div_year)
        dh_lay.addWidget(self.lbl_total_div_month)
        
        div_top_layout.addWidget(d_header)
        
        # Dividend Calendar (Horizontal Scroll)
        cal_container = QWidget(); cal_lay = QVBoxLayout(cal_container); cal_lay.setContentsMargins(6,0,6,0); cal_lay.setSpacing(2)
        cal_container.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        
        cal_header_lay = QHBoxLayout()
        cal_header_lay.setContentsMargins(0,0,0,0)
        lbl_cal = QLabel("📅 TEMETTÜ TAKVİMİ (Tahmini Aylar)"); lbl_cal.setStyleSheet("color:#cbd5e1; font-size:11px; font-weight:bold; margin-left:6px;")
        
        self.btn_bist_calendar = QPushButton("BIST100 Takvimini Aç 👆")
        self.btn_bist_calendar.setStyleSheet("QPushButton { background-color: #3b82f6; color: white; border-radius: 4px; padding: 4px 10px; font-weight: bold; font-size: 10px; } QPushButton:hover { background-color: #2563eb; }")
        self.btn_bist_calendar.setCursor(Qt.PointingHandCursor)
        self.btn_bist_calendar.clicked.connect(self.open_bist_calendar)
        
        cal_header_lay.addWidget(lbl_cal)
        cal_header_lay.addStretch()
        cal_header_lay.addWidget(self.btn_bist_calendar)
        cal_lay.addLayout(cal_header_lay)
        
        self.cal_scroll = QScrollArea(); self.cal_scroll.setWidgetResizable(True); self.cal_scroll.setFixedHeight(95)
        self.cal_scroll.setStyleSheet("QScrollArea{border:none; background:transparent;} QScrollBar:horizontal{background:#1e293b; height:6px; border-radius:3px;} QScrollBar::handle:horizontal{background:#334155; border-radius:3px;}")
        self.cal_inner = QWidget(); self.cal_inner.setStyleSheet("background:transparent;")
        self.cal_hbox = QHBoxLayout(self.cal_inner); self.cal_hbox.setSpacing(8); self.cal_hbox.setContentsMargins(6, 0, 6, 4)
        self.cal_hbox.addStretch()
        self.cal_scroll.setWidget(self.cal_inner)
        cal_lay.addWidget(self.cal_scroll)
        
        div_top_layout.addWidget(cal_container)
        div_layout.addWidget(div_top_widget)
        
        self.div_scroll = QScrollArea(); self.div_scroll.setWidgetResizable(True)
        self.div_scroll.setStyleSheet("QScrollArea{border:none; background:#0f172a;} QScrollBar:vertical{background:#1e293b; width:8px; border-radius:4px;} QScrollBar::handle:vertical{background:#334155; border-radius:4px;}")
        self.div_inner = QWidget(); self.div_inner.setStyleSheet("background:#0f172a;")
        self.div_vbox = QVBoxLayout(self.div_inner); self.div_vbox.setSpacing(10); self.div_vbox.setContentsMargins(10, 6, 10, 10)
        self.div_vbox.addStretch()
        self.div_scroll.setWidget(self.div_inner)
        div_layout.addWidget(self.div_scroll)
        
        self.tabs.addTab(self.div_tab, "🏆 HEDEFLER VE TEMETTÜ")
        
        # My Favorites - modern card scroll layout
        self.fav_tab = QWidget(); fav_layout = QVBoxLayout(self.fav_tab); fav_layout.setContentsMargins(0,0,0,0); fav_layout.setSpacing(0)
        fav_header = QWidget()
        fav_header.setStyleSheet("background:#1e293b; border-radius:10px; margin:8px;")
        fh_lay = QHBoxLayout(fav_header); fh_lay.setContentsMargins(14, 9, 14, 9)
        lbl_fh = QLabel("⭐  TAKİP LİSTEM")
        lbl_fh.setStyleSheet("color:#fbbf24; font-size:13px; font-weight:bold; letter-spacing:1px;")
        self.combo_fav_add = QComboBox(); self.combo_fav_add.setEditable(True); self.combo_fav_add.addItems(BIST100_TICKERS)
        apply_combo_view(self.combo_fav_add)
        btn_fav_add2 = QPushButton("⭐ EKLE"); btn_fav_add2.setObjectName("ActionBtn"); btn_fav_add2.clicked.connect(self.add_manual_favorite)
        fh_lay.addWidget(lbl_fh); fh_lay.addStretch(); fh_lay.addWidget(QLabel("Ekle:")); fh_lay.addWidget(self.combo_fav_add); fh_lay.addWidget(btn_fav_add2)
        fav_layout.addWidget(fav_header)

        # ── Hover glow on the entire Ekle bar ──
        _fh_shadow = QGraphicsDropShadowEffect()
        _fh_shadow.setBlurRadius(0)
        _fh_shadow.setColor(QColor("#fbbf24"))
        _fh_shadow.setOffset(0, 0)
        fav_header.setGraphicsEffect(_fh_shadow)
        fav_header._anim = None

        def _fh_hover(enter, s=_fh_shadow, w=fav_header):
            if w._anim: w._anim.stop()
            a = QPropertyAnimation(s, b"blurRadius", w)
            a.setDuration(180); a.setEasingCurve(QEasingCurve.OutCubic)
            a.setStartValue(s.blurRadius()); a.setEndValue(20 if enter else 0)
            w._anim = a; a.start()

        fav_header.enterEvent = lambda e: _fh_hover(True)
        fav_header.leaveEvent = lambda e: _fh_hover(False)

        # ── Pulse glow on ★ EKLE button ──
        _btn_shadow = QGraphicsDropShadowEffect()
        _btn_shadow.setBlurRadius(0)
        _btn_shadow.setColor(QColor("#f59e0b"))
        _btn_shadow.setOffset(0, 0)
        btn_fav_add2.setGraphicsEffect(_btn_shadow)
        btn_fav_add2._anim = None

        def _btn_hover(enter, s=_btn_shadow, w=btn_fav_add2):
            if w._anim: w._anim.stop()
            a = QPropertyAnimation(s, b"blurRadius", w)
            a.setDuration(150); a.setEasingCurve(QEasingCurve.OutCubic)
            a.setStartValue(s.blurRadius()); a.setEndValue(18 if enter else 0)
            w._anim = a; a.start()

        btn_fav_add2.enterEvent = lambda e: _btn_hover(True)
        btn_fav_add2.leaveEvent = lambda e: _btn_hover(False)

        self.fav_scroll = QScrollArea(); self.fav_scroll.setWidgetResizable(True)
        self.fav_scroll.setStyleSheet("QScrollArea{border:none; background:#0f172a;} QScrollBar:vertical{background:#1e293b; width:8px; border-radius:4px;} QScrollBar::handle:vertical{background:#334155; border-radius:4px;}")
        self.fav_inner = QWidget(); self.fav_inner.setStyleSheet("background:#0f172a;")
        self.fav_vbox = QVBoxLayout(self.fav_inner); self.fav_vbox.setSpacing(8); self.fav_vbox.setContentsMargins(10,6,10,10)
        self.fav_vbox.addStretch()
        self.fav_scroll.setWidget(self.fav_inner)
        fav_layout.addWidget(self.fav_scroll)
        self.tabs.addTab(self.fav_tab, "⭐ FAVORİLERİM")

        self.news_tab = QWidget(); n_layout = QVBoxLayout(self.news_tab); n_layout.setContentsMargins(0, 0, 0, 0); n_layout.setSpacing(0)
        n_header = QWidget(); n_header.setStyleSheet("background:#1e293b; border-radius:10px; margin:8px;")
        nh_lay = QHBoxLayout(n_header); nh_lay.setContentsMargins(16, 10, 16, 10)
        lbl_nh = QLabel("\U0001f4f0  FAVORİ HİSSELERDEN SON HABERLER")
        lbl_nh.setStyleSheet("color:#38bdf8; font-size:13px; font-weight:bold; letter-spacing:1px;")
        self.lbl_news_count = QLabel("")
        self.lbl_news_count.setStyleSheet("color:#94a3b8; font-size:11px;")
        nh_lay.addWidget(lbl_nh); nh_lay.addStretch(); nh_lay.addWidget(self.lbl_news_count)
        n_layout.addWidget(n_header)
        self.news_scroll = QScrollArea(); self.news_scroll.setWidgetResizable(True)
        self.news_scroll.setStyleSheet("QScrollArea{border:none; background:#0f172a;} QScrollBar:vertical{background:#1e293b; width:8px; border-radius:4px;} QScrollBar::handle:vertical{background:#334155; border-radius:4px;}")
        self.news_inner = QWidget(); self.news_inner.setStyleSheet("background:#0f172a;")
        self.news_vbox = QVBoxLayout(self.news_inner); self.news_vbox.setSpacing(8); self.news_vbox.setContentsMargins(10, 6, 10, 10)
        self.news_vbox.addStretch()
        self.news_scroll.setWidget(self.news_inner)
        n_layout.addWidget(self.news_scroll)
        self.tabs.addTab(self.news_tab, "\U0001f4f0 HİSSE HABERLERİ")


        self.asset_tab = QWidget(); a_layout = QVBoxLayout(self.asset_tab); a_layout.setContentsMargins(0, 0, 0, 0); a_layout.setSpacing(0)
        a_header = QWidget(); a_header.setStyleSheet("background:#1e293b; border-radius:10px; margin:8px;")
        ah_lay = QHBoxLayout(a_header); ah_lay.setContentsMargins(16, 10, 16, 10)
        lbl_ah = QLabel("💰  ALTIN VE DÖVİZ VARLIKLARIM")
        lbl_ah.setStyleSheet("color:#38bdf8; font-size:13px; font-weight:bold; letter-spacing:1px;")
        btn_add_a = QPushButton("➕ VARLIK EKLE"); btn_add_a.setObjectName("ActionBtn"); btn_add_a.clicked.connect(self.add_asset_ui)
        ah_lay.addWidget(lbl_ah); ah_lay.addStretch(); ah_lay.addWidget(btn_add_a)
        a_layout.addWidget(a_header)
        
        self.asset_scroll = QScrollArea(); self.asset_scroll.setWidgetResizable(True)
        self.asset_scroll.setStyleSheet("QScrollArea{border:none; background:#0f172a;} QScrollBar:vertical{background:#1e293b; width:8px; border-radius:4px;} QScrollBar::handle:vertical{background:#334155; border-radius:4px;}")
        self.asset_inner = QWidget(); self.asset_inner.setStyleSheet("background:#0f172a;")
        self.asset_vbox = QVBoxLayout(self.asset_inner); self.asset_vbox.setSpacing(10); self.asset_vbox.setContentsMargins(10, 6, 10, 10)
        self.asset_vbox.addStretch()
        self.asset_scroll.setWidget(self.asset_inner)
        a_layout.addWidget(self.asset_scroll)
        self.tabs.addTab(self.asset_tab, "💱 DÖVİZ & DEĞERLİ MADEN")

        self.market_tab = QWidget(); m_layout = QVBoxLayout(self.market_tab); m_layout.setContentsMargins(0,0,0,0); m_layout.setSpacing(0)
        mkt_header = QWidget(); mkt_header.setStyleSheet("background:#1e293b; border-radius:10px; margin:8px;")
        mkh_lay = QHBoxLayout(mkt_header); mkh_lay.setContentsMargins(16,10,16,10)
        lbl_mkh = QLabel("💵  CANLI PİYASA VERİLERİ")
        lbl_mkh.setStyleSheet("color:#38bdf8; font-size:13px; font-weight:bold; letter-spacing:1px;")
        mkh_lay.addWidget(lbl_mkh); mkh_lay.addStretch()
        m_layout.addWidget(mkt_header)
        mkt_scroll = QScrollArea(); mkt_scroll.setWidgetResizable(True)
        mkt_scroll.setStyleSheet("QScrollArea{border:none;background:#0f172a;} QScrollBar:vertical{background:#1e293b;width:8px;border-radius:4px;} QScrollBar::handle:vertical{background:#334155;border-radius:4px;}")
        mkt_inner = QWidget(); mkt_inner.setStyleSheet("background:#0f172a;")
        mkt_inner_lay = QVBoxLayout(mkt_inner); mkt_inner_lay.setContentsMargins(10,8,10,10); mkt_inner_lay.setSpacing(14)
        lbl_fx = QLabel("💱  DÖVİZ KURLARI")
        lbl_fx.setStyleSheet("color:#94a3b8; font-size:11px; font-weight:bold; letter-spacing:1.5px; padding-left:2px;")
        mkt_inner_lay.addWidget(lbl_fx)
        self.forex_grid_widget = QWidget(); self.forex_grid_widget.setStyleSheet("background:transparent;")
        self.forex_grid = QGridLayout(self.forex_grid_widget); self.forex_grid.setSpacing(8)
        mkt_inner_lay.addWidget(self.forex_grid_widget)
        lbl_mt = QLabel("🪩  ALTIN & DEĞLERLi MADENLER")
        lbl_mt.setStyleSheet("color:#94a3b8; font-size:11px; font-weight:bold; letter-spacing:1.5px; padding-left:2px;")
        mkt_inner_lay.addWidget(lbl_mt)
        self.metals_grid_widget = QWidget(); self.metals_grid_widget.setStyleSheet("background:transparent;")
        self.metals_grid = QGridLayout(self.metals_grid_widget); self.metals_grid.setSpacing(8)
        mkt_inner_lay.addWidget(self.metals_grid_widget)
        mkt_inner_lay.addStretch()
        mkt_scroll.setWidget(mkt_inner)
        m_layout.addWidget(mkt_scroll)
        self.tabs.addTab(self.market_tab, "💵 PİYASA VERİLERİ")

        self.history_tab = QWidget(); h_layout = QVBoxLayout(self.history_tab)
        
        # Top Section: 4 Summary Cards
        h_cards_lay = QHBoxLayout()
        self.lbl_perf_total_pl = QLabel("Yükleniyor...")
        self.lbl_perf_daily_pl = QLabel("Yükleniyor...")
        self.lbl_perf_best = QLabel("Yükleniyor...")
        self.lbl_perf_worst = QLabel("Yükleniyor...")

        h_cards_lay.addWidget(self._make_summary_card("📈 TOPLAM KÂR/ZARAR", self.lbl_perf_total_pl, "#38bdf8"))
        h_cards_lay.addWidget(self._make_summary_card("📊 GÜNLÜK KÂR/ZARAR", self.lbl_perf_daily_pl, "#f59e0b"))
        h_cards_lay.addWidget(self._make_summary_card("🚀 EN ÇOK KAZANDIRAN", self.lbl_perf_best, "#22c55e"))
        h_cards_lay.addWidget(self._make_summary_card("📉 EN ÇOK KAYBETTİREN", self.lbl_perf_worst, "#ef4444"))
        h_layout.addLayout(h_cards_lay)

        self.hist_fig = plt.figure(figsize=(12, 5), facecolor='#0f172a')
        self.hist_canvas = FigureCanvas(self.hist_fig)
        self.hist_canvas.setMinimumHeight(440)
        h_layout.addWidget(StyledCard("PORTFÖY PERFORMANSI — GÜNLÜK DEĞİŞİM", self.hist_canvas))
        self.tabs.addTab(self.history_tab, "📊 PERFORMANS ANALİZİ")
        
        # --- AI CHAT WIDGET INTEGRATION ---
        self._setup_chat_widget(central)

    def _setup_chat_widget(self, parent_widget):
        # 1. Chat Bubble Button (Floating)
        self.btn_chat_bubble = QPushButton("🤖\nAI", parent_widget)
        self.btn_chat_bubble.setCursor(Qt.PointingHandCursor)
        self.btn_chat_bubble.setFixedSize(60, 60)
        self.btn_chat_bubble.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #8b5cf6, stop:1 #6d28d9);
                color: white; border-radius: 30px; font-weight: bold; font-size: 16px; border: 2px solid #a78bfa;
            }
            QPushButton:hover { background: #7c3aed; }
        """)
        
        # Slight glow effect for the bubble
        shadow = QGraphicsDropShadowEffect(self.btn_chat_bubble)
        shadow.setBlurRadius(20); shadow.setColor(QColor("#8b5cf680")); shadow.setOffset(0, 0)
        self.btn_chat_bubble.setGraphicsEffect(shadow)

        self.btn_chat_bubble.clicked.connect(self._toggle_chat)

        # 2. Chat Window (Frame)
        self.chat_frame = QFrame(parent_widget)
        self.chat_frame.setFixedSize(360, 520)
        self.chat_frame.setStyleSheet("""
            QFrame {
                background: #1e293b; border-radius: 16px; border: 1px solid #334155;
            }
        """)
        self.chat_frame.hide()

        # Shadow (Softer and wider)
        fr_shadow = QGraphicsDropShadowEffect(self.chat_frame)
        fr_shadow.setBlurRadius(40); fr_shadow.setColor(QColor(0,0,0,180)); fr_shadow.setOffset(0, 5)
        self.chat_frame.setGraphicsEffect(fr_shadow)

        # Chat Content Layout
        chat_lay = QVBoxLayout(self.chat_frame)
        chat_lay.setContentsMargins(0,0,0,0)
        chat_lay.setSpacing(0)

        # Chat Top Bar
        chat_header = QWidget()
        chat_header.setFixedHeight(65)
        chat_header.setStyleSheet("background: #0f172a; border-top-left-radius: 16px; border-top-right-radius: 16px; border-bottom: 1px solid #1e293b;")
        ch_lay = QHBoxLayout(chat_header); ch_lay.setContentsMargins(18,0,12,0)
        
        lbl_ai = QLabel("🤖 Plutus AI")
        lbl_ai.setStyleSheet("color: #e9edef; font-family: 'Segoe UI', Arial; font-size: 16px; font-weight: 600; border: none;")
        
        img_ai_close = QPushButton("✕")
        img_ai_close.setFixedSize(32, 32)
        img_ai_close.setCursor(Qt.PointingHandCursor)
        img_ai_close.setStyleSheet("QPushButton { background: transparent; color: #64748b; border: none; font-size: 16px; } QPushButton:hover { color: #f87171; background: #1e293b; border-radius: 16px; }")
        img_ai_close.clicked.connect(self._toggle_chat)
        
        ch_lay.addWidget(lbl_ai); ch_lay.addStretch(); ch_lay.addWidget(img_ai_close)
        chat_lay.addWidget(chat_header)

        # Chat History Text Section
        self.chat_history = QTextBrowser()
        self.chat_history.setOpenExternalLinks(False)
        self.chat_history.anchorClicked.connect(self._handle_chat_link)
        self.chat_history.setReadOnly(True)
        self.chat_history.setStyleSheet("""
            QTextBrowser {
                background-color: #0f172a; color: #f8fafc; border: none; padding: 10px;
                font-family: 'Segoe UI', Arial; font-size: 14px;
            }
            QScrollBar:vertical {
                border: none; background: transparent; width: 4px; border-radius: 2px;
            }
            QScrollBar::handle:vertical {
                background: #334155; min-height: 20px; border-radius: 2px;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                border: none; background: none;
            }
        """)
        
        # Welcome message (Styled for QTextBrowser quirks)
        welcome_html = (
            "<table width='100%' style='margin-bottom:12px;'>"
            "<tr>"
            "<td style='background-color:#1e293b; padding:10px; border: 1px solid #334155; border-radius:8px;' width='80%'>"
            "<b style='color:#a78bfa; font-size:12px;'>Plutus AI</b><br/>"
            "<span style='color:#f8fafc; font-size:14px;'>Merhaba! Ben Plutus, finansal asistanınızım. Size borsa, hisse senetleri veya emtialar hakkında nasıl yardımcı olabilirim?</span>"
            "</td>"
            "<td width='20%'></td>"
            "</tr>"
            "</table>"
        )
        self.chat_history.setHtml(welcome_html)
        chat_lay.addWidget(self.chat_history)

        # Seçili Resim Önizleme (Varsayılan olarak gizli) / Selected Image Preview (Hidden by default)
        self.chat_img_preview = QWidget()
        self.chat_img_preview.setFixedHeight(70)
        self.chat_img_preview.setStyleSheet("background: #0b141a; border-radius: 8px; border: 1px solid #202c33;")
        self.chat_img_preview.hide()
        
        prv_lay = QHBoxLayout(self.chat_img_preview)
        prv_lay.setContentsMargins(10,5,10,5)
        
        self.lbl_chat_img_name = QLabel()
        self.lbl_chat_img_name.setStyleSheet("background: transparent; border: none;")
        self.lbl_chat_img_name.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        
        btn_rm_img = QPushButton("✕")
        btn_rm_img.setFixedSize(24,24)
        btn_rm_img.setCursor(Qt.PointingHandCursor)
        btn_rm_img.setStyleSheet("QPushButton { background: #334155; color: #ef4444; border-radius: 12px; font-weight: bold; } QPushButton:hover { background: #475569; color: #f87171; }")
        btn_rm_img.clicked.connect(self._clear_chat_image)
        
        prv_lay.addWidget(self.lbl_chat_img_name); prv_lay.addStretch(); prv_lay.addWidget(btn_rm_img)
        chat_lay.addWidget(self.chat_img_preview)
        
        # Sohbet Giriş Bölümü / Chat Input Section
        chat_input_w = QWidget()
        chat_input_w.setFixedHeight(75)
        chat_input_w.setStyleSheet("background: #0f172a; border-bottom-left-radius: 16px; border-bottom-right-radius: 16px; border-top: 1px solid #1e293b;")
        ci_lay = QHBoxLayout(chat_input_w); ci_lay.setContentsMargins(12,12,12,12); ci_lay.setSpacing(10)
        
        btn_attach = QPushButton("📎")
        btn_attach.setFixedSize(38, 38)
        btn_attach.setCursor(Qt.PointingHandCursor)
        btn_attach.setStyleSheet("QPushButton { background: transparent; color: #94a3b8; border-radius: 19px; border: none; font-size: 20px;} QPushButton:hover { color: white; background: #1e293b; }")
        btn_attach.clicked.connect(self._attach_chat_image)
        
        self.inp_chat = ChatLineEdit()
        self.inp_chat.setPlaceholderText("Mesaj yazın...")
        self.inp_chat.imagePasted.connect(self._handle_pasted_image)
        self.inp_chat.setStyleSheet("""
            QLineEdit {
                background: #1e293b; color: #f8fafc; border: 1px solid #334155; 
                border-radius: 19px; padding: 8px 16px; font-size: 14px;
            }
            QLineEdit:focus {
                border: 1px solid #38bdf8;
            }
        """)
        self.inp_chat.returnPressed.connect(self._send_chat_msg)
        
        btn_send = QPushButton("✈")
        btn_send.setFixedSize(38, 38)
        btn_send.setCursor(Qt.PointingHandCursor)
        btn_send.setStyleSheet("QPushButton { background: #00a884; color: white; border-radius: 19px; border: none; font-size: 16px; font-weight: bold; } QPushButton:hover { background: #017561; }")
        btn_send.clicked.connect(self._send_chat_msg)
        
        ci_lay.addWidget(btn_attach); ci_lay.addWidget(self.inp_chat); ci_lay.addWidget(btn_send)
        chat_lay.addWidget(chat_input_w)
        
        self._current_chat_image_path = None

        self._position_chat_elements()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._position_chat_elements()

    def _position_chat_elements(self):
        if hasattr(self, 'btn_chat_bubble'):
            # Sağ alt köşeye konumlandır
            bw, bh = 60, 60
            margin = 30
            self.btn_chat_bubble.move(self.width() - bw - margin, self.height() - bh - margin)
            
            # Formu balonun üstüne yerleştir
            fw, fh = 360, 520
            self.chat_frame.move(self.width() - fw - margin, self.height() - fh - bh - margin - 15)

    def _toggle_chat(self):
        is_vis = self.chat_frame.isVisible()
        if not is_vis:
            self.chat_frame.show()
            self.inp_chat.setFocus()
        else:
            self.chat_frame.hide()

    def _attach_chat_image(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Resim Seç", "", "Resim Dosyaları (*.png *.jpg *.jpeg)"
        )
        if file_path:
            self._display_chat_image_preview(file_path)

    def _handle_pasted_image(self, file_path):
        self._display_chat_image_preview(file_path)

    def _display_chat_image_preview(self, file_path):
        if file_path:
            self._current_chat_image_path = file_path
            
            # Resmi yükle ve boyutlandır / Load and scale the image
            pixmap = QPixmap(file_path)
            if not pixmap.isNull():
                pixmap = pixmap.scaledToHeight(58, Qt.SmoothTransformation)
                self.lbl_chat_img_name.setPixmap(pixmap)
            else:
                self.lbl_chat_img_name.setText("Resim yüklenemedi")

            self.chat_img_preview.show()
            self.inp_chat.setFocus()

    def _clear_chat_image(self):
        self._current_chat_image_path = None
        self.chat_img_preview.hide()
        self.lbl_chat_img_name.clear()
        self.inp_chat.setFocus()

    def _parse_markdown_to_html(self, text):
        import re
        # **kalın** / **bold**
        text = re.sub(r'\*\*(.*?)\*\*', r'<b>\1</b>', text)
        # *italik* / *italic*
        text = re.sub(r'\*(.*?)\*', r'<i>\1</i>', text)
        # Satır sonları / Line breaks
        text = text.replace('\n', '<br>')
        return text

    def _handle_chat_link(self, url):
        link = url.toString()
        if link == "action:set_api_key":
            self.set_gemini_api_key()

    def _send_chat_msg(self):
        msg = self.inp_chat.text().strip()
        has_image = bool(self._current_chat_image_path)
        
        if not msg and not has_image: return
        
        display_msg = msg
        if has_image:
            img_name = os.path.basename(self._current_chat_image_path)
            display_msg = f"<i>[Resim: {img_name}]</i><br>{msg}" if msg else f"<i>[Resim: {img_name}]</i>"
            
        # User message in WhatsApp bubble style (Simplified)
        user_html = (
            "<table width='100%' style='margin-bottom:12px;'>"
            "<tr>"
            "<td width='20%'></td>"
            "<td style='background-color:#0284c7; padding:10px; border-radius:8px;' width='80%' align='right'>"
            f"<div align='left'>"
            f"<b style='color:#bae6fd; font-size:11px;'>Siz</b><br/>"
            f"<span style='color:#f0f9ff; font-size:14px;'>{display_msg}</span>"
            "</div>"
            "</td>"
            "</tr>"
            "</table>"
        )
        self.chat_history.append(user_html)
        self.inp_chat.clear()
        
        # İşlem için mevcut resmi kaydet ve önizlemeyi temizle / Save current image for processing and clear preview
        img_path = self._current_chat_image_path
        self._clear_chat_image()
        
        current_data = load_app_data()
        api_key = current_data.get('settings', {}).get('telegram_token', '')

        if not api_key:
            err_html = (
                "<div style='margin-bottom:18px; display:flex;'>"
                "<div style='background-color:#7f1d1d; color:#fca5a5; padding:12px 16px; "
                "border-radius:14px; border-bottom-left-radius:4px; max-width:85%; display:inline-block; box-shadow: 0 1px 2px rgba(0,0,0,0.2);'>"
                "<b>Plutus AI</b><br/>Bana soru sorabilmeniz için API anahtarınızı girmeniz gerekiyor.<br/><br/>"
                "<a href='action:set_api_key' style='color:#60a5fa; font-weight:bold; text-decoration:none;'>👉 Buraya Tıklayarak Anahtarı Ayarlayın</a>"
                "</div></div>"
            )
            self.chat_history.append(err_html)
            return

        # 'Yazıyor' göstergesi ekle / Add 'typing' indicator
        typing_html = "<div id='typing_indicator' style='color:#94a3b8; margin-bottom:18px;'><i>Plutus AI is thinking...</i></div>"
        self.chat_history.append(typing_html)

        # İşçi iş parçacığını başlat (resim parametresiyle) / Start worker thread (with image parameter)
        self.chat_worker = AIChatWorker(msg, api_key, img_path)
        self.chat_worker.finished.connect(self._on_chat_response)
        self.chat_worker.start()

    def _on_chat_response(self, response):
        # 'Yazıyor' metnini temizlemek için geçici çözüm / Workaround to clear the 'typing' text:
        html = self.chat_history.toHtml()
        import re
        # Regex ile yazıyor göstergesini temizle / Clean up typing indicator with regex
        html = re.sub(r"<div id='typing_indicator'.*?Plutus AI is thinking\.\.\.</i></div>", "", html, flags=re.IGNORECASE)
        html = html.replace("Plutus AI is thinking...", "")
        self.chat_history.setHtml(html)
        
        # Yanıtı işle (Markdown'ı temizle ve HTML'e çevir) / Render response (clean Markdown and convert to HTML)
        styled_response = self._parse_markdown_to_html(response)
        
        # AI Response in WhatsApp bubble style (Simplified)
        ai_html = (
            "<table width='100%' style='margin-bottom:12px;'>"
            "<tr>"
            "<td style='background-color:#1e293b; padding:10px; border: 1px solid #334155; border-radius:8px;' width='80%'>"
            f"<b style='color:#a78bfa; font-size:11px;'>Plutus AI</b><br/>"
            f"<span style='color:#f8fafc; font-size:14px;'>{styled_response}</span>"
            "</td>"
            "<td width='20%'></td>"
            "</tr>"
            "</table>"
        )
        self.chat_history.append(ai_html)

        # Otomatik olarak en alta kaydır / Auto-scroll to bottom
        scrollbar = self.chat_history.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def _make_summary_card(self, title_text, value_label, border_color):
        card = QFrame()
        card.setStyleSheet(f"""
            QFrame {{
                background: #1e293b;
                border: 1px solid #334155;
                border-top: 3px solid {border_color};
                border-radius: 8px;
            }}
        """)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(15, 12, 15, 12)
        
        title = QLabel(title_text)
        title.setStyleSheet("color: #94a3b8; font-size: 11px; font-weight: bold; letter-spacing: 1px; border: none;")
        
        value_label.setStyleSheet("color: #f8fafc; font-size: 16px; font-weight: bold; border: none; margin-top: 4px;")
        value_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        
        lay.addWidget(title)
        lay.addWidget(value_label)
        lay.addStretch()
        return card

    def create_table(self, headers):
        """
        Tablo oluşturur ve başlıkları ayarlar.
        Creates a table and sets the headers.
        """
        t = QTableWidget(0, len(headers))
        t.setHorizontalHeaderLabels(headers); t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        t.setSelectionBehavior(QTableWidget.SelectRows); t.setEditTriggers(QTableWidget.NoEditTriggers)
        t.verticalHeader().setVisible(False); t.setShowGrid(False)
        return t

    def run_ai_analysis(self, ticker):
        data = load_app_data()
        api_key = data.get("settings", {}).get("telegram_token", "")
        if not api_key:
            reply = QMessageBox.question(self, "Plutus AI", "Plutus AI API anahtarınız henüz ayarlanmamış. Şimdi ayarlamak ister misiniz?", QMessageBox.Yes | QMessageBox.No)
            if reply == QMessageBox.Yes:
                self.set_gemini_api_key()
                data = load_app_data()
                api_key = data.get("settings", {}).get("telegram_token", "")
            if not api_key:
                return
        
        self.lbl_info.setText(f"🤖 Plutus AI {ticker} Analiz Ediyor...")
        QApplication.processEvents()
        
        report = self.engine.get_ai_recommendation(ticker, api_key)
        self.lbl_info.setText("Analiz Tamamlandı.")
        
        dialog = AIReportDialog(ticker, report, self)
        dialog.exec_()

    def set_gemini_api_key(self):
        data = load_app_data()
        current_key = data.get("settings", {}).get("telegram_token", "")
        key, ok = QInputDialog.getText(self, "Plutus AI Ayarları", "Google Gemini API Key Girin:", text=current_key)
        if ok and key:
            if "settings" not in data: data["settings"] = {}
            data["settings"]["telegram_token"] = key
            save_app_data(data)
            QMessageBox.information(self, "Başarılı", "Plutus AI Anahtarı kaydedildi.")

    def show_context_menu(self, pos, default_ticker=None, widget=None):
        if not default_ticker or not widget: return
        ticker = default_ticker
        data = load_app_data()
        is_fav = ticker in data.get("favorites", [])
        
        menu = QMenu()
        ai_action = menu.addAction("🔮 PLUTUS AI İNCELEMESİ")
        menu.addSeparator()
        action_text = "❌ Favorilerden Çıkar" if is_fav else "⭐ Favorilere Ekle"
        fav_action = menu.addAction(action_text)

        res = menu.exec_(widget.mapToGlobal(pos))

        if res == ai_action:
            self.run_ai_analysis(ticker)
        elif res == fav_action:
            self.toggle_favorite(ticker)

    def show_fav_context_menu(self, pos):
        row = self.table_fav_list.currentRow()
        if row < 0: return
        ticker = self.table_fav_list.item(row, 0).text()
        
        menu = QMenu()
        ai_action = menu.addAction("🔮 PLUTUS AI İNCELEMESİ")
        menu.addSeparator()
        remove_action = menu.addAction("🗑️ Favorilerden Kaldır")
        
        res = menu.exec_(self.table_fav_list.mapToGlobal(pos))
        if res == ai_action:
            self.run_ai_analysis(ticker)
        elif res == remove_action:
            self.toggle_favorite(ticker)

    def toggle_favorite(self, ticker):
        data = load_app_data()
        favs = data.get("favorites", [])
        if ticker in favs: favs.remove(ticker)
        else: favs.append(ticker)
        data["favorites"] = favs
        save_app_data(data); self.start_update()

    def add_manual_favorite(self):
        ticker = self.combo_fav_add.currentText()
        data = load_app_data(); favs = data.get("favorites", [])
        if ticker not in favs: self.toggle_favorite(ticker)

    def open_news_link(self, row, col):
        link = self.table_news.item(row, 3).text()
        if link and link.startswith("http"): webbrowser.open(link)

    def add_stock_ui(self):
        dialog = AddStockDialog(self)
        if dialog.exec_():
            ticker = dialog.combo_ticker.currentText()
            if not ticker.endswith(".IS"): ticker += ".IS"
            data = load_app_data()
            data["portfolio"][ticker] = {"lot": dialog.spin_lot.value(), "avg_cost": dialog.spin_cost.value()}
            save_app_data(data); self.start_update()

    def edit_stock_ui(self):
        pass # Not used directly by row selection anymore
    def remove_stock_ui(self):
        pass # Not used directly by row selection anymore

    def edit_stock_by_ticker(self, ticker):
        data = load_app_data(); details = data["portfolio"].get(ticker)
        if details:
            d = EditStockDialog(ticker, details['lot'], details['avg_cost'], self)
            if d.exec_():
                data["portfolio"][ticker] = {"lot": d.final_lot, "avg_cost": d.final_avg}
                save_app_data(data); self.start_update()

    def remove_stock_by_ticker(self, ticker):
        data = load_app_data()
        if ticker in data["portfolio"]:
            del data["portfolio"][ticker]; save_app_data(data); self.start_update()

    def add_asset_ui(self):
        d = AddAssetDialog(self)
        if d.exec_():
            data = load_app_data(); data["assets"][d.combo.currentText()] = d.spin.value()
            save_app_data(data); self.start_update()

    def delete_asset_item(self, name):
        reply = QMessageBox.question(self, 'Onay', f"{name} varlığını silmek istediğinize emin misiniz?", QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if reply == QMessageBox.Yes:
            data = load_app_data()
            if name in data["assets"]:
                del data["assets"][name]
                save_app_data(data)
                self.start_update()

    def open_chart(self, row, col):
        ticker = self.sender().item(row, 0).text(); ChartDialog(ticker, self)



    def update_history_chart(self, today_total=None):
        """
        Portföy performans grafiğini veritabanından çekerek günceller.
        Updates the portfolio performance chart by fetching data from the database.
        """
        try:
            # Önce temizle ki eski grafik kalmasın / Clear first so old chart doesn't stay
            self.hist_fig.clear()
            self.hist_fig.patch.set_facecolor("#0f172a")

            if not os.path.exists(DB_PATH):
                self.hist_canvas.draw_idle()
                return
            
            user_id = globals().get("CURRENT_USER_ID", 0)
            conn = sqlite3.connect(DB_PATH)

            # Kullanıcının kayıt tarihini al / Get user registration date
            creation_date = self.engine.get_user_creation_date(user_id) if hasattr(self, "engine") else None

            # 1) Verileri çek (Önce kullanıcıya özel dene) / Fetch data (Try user-specific first)
            query = "SELECT date, total_value FROM daily_portfolio_value WHERE user_id = ?"
            params = [user_id]
            
            if creation_date:
                query += " AND date >= ?"
                params.append(creation_date)
            
            query += " ORDER BY date ASC"
            
            df = pd.read_sql_query(query, conn, params=params)
            
            # 2) Eğer kullanıcıya özel veri yoksa, genel verilere bak / If no user data, look at global data
            if df.empty:
                df = pd.read_sql_query(
                    "SELECT date, total_value FROM daily_portfolio_value ORDER BY date ASC",
                    conn
                )
            
            # 3) Hala boşsa eski tabloya bak / If still empty, look at the old table
            if df.empty:
                df = pd.read_sql_query(
                    "SELECT DATE(timestamp) as date, MAX(total_value) as total_value "
                    "FROM portfolio_history GROUP BY DATE(timestamp) ORDER BY date ASC",
                    conn
                )
            conn.close()

            if df.empty:
                ax = self.hist_fig.add_subplot(111, facecolor="#0f172a")
                ax.text(0.5, 0.5, "Grafik için yeterli veri yok.\n(Portföyünüz güncellendikçe dolacaktır)", 
                        color="#94a3b8", ha='center', va='center', transform=ax.transAxes)
                ax.axis('off')
                self.hist_canvas.draw_idle()
                return

            df["prev"] = df["total_value"].shift(1)
            df["change_pct"] = ((df["total_value"] - df["prev"]) / df["prev"] * 100).fillna(0)
            up_colors = ["#22c55e" if v >= 0 else "#ef4444" for v in df["change_pct"]]

            # --- Matplotlib ile Çizim / Plot with Matplotlib ---
            self.hist_fig.clear()
            self.hist_fig.patch.set_facecolor("#0f172a")

            # Tek panel: değer grafiği / Single panel: value chart
            ax1 = self.hist_fig.add_subplot(111, facecolor="#111827")
            dates = pd.to_datetime(df["date"])
            vals = df["total_value"].values

            ax1.plot(dates, vals, color="#0ea5e9", linewidth=2.5, marker="o",
                     markersize=7, markerfacecolor="white", markeredgecolor="#0ea5e9", markeredgewidth=1.5, zorder=3)
            ax1.fill_between(dates, vals, alpha=0.18, color="#0ea5e9")

            # Renk göstergeleri (yeşil/kırmızı) / Color indicators (green/red)
            for d, v, c in zip(dates, vals, up_colors):
                ax1.plot(d, v, "o", color=c, markersize=8, zorder=4)

            ax1.yaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x:,.0f} TL"))
            ax1.tick_params(colors="#94a3b8", labelsize=9)
            ax1.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
            ax1.xaxis.set_major_locator(mdates.DayLocator(interval=max(1, len(dates)//10)))
            for spine in ax1.spines.values():
                spine.set_edgecolor("#1e293b")
            ax1.grid(axis="y", color="#1e293b", linewidth=0.8)
            self.hist_fig.autofmt_xdate(rotation=30)

            # ── Hover ipucu: fare hareketinde güncellenen gizli açıklama / Hover tooltip: hidden annotation updated on mouse move ──
            annot = ax1.annotate(
                "",
                xy=(dates.iloc[-1], vals[-1]),
                xytext=(14, 14), textcoords="offset points",
                ha="left", va="bottom",
                fontsize=10, fontweight="bold", color="#fbbf24",
                bbox=dict(boxstyle="round,pad=0.5", facecolor="#1e293b",
                          edgecolor="#fbbf24", linewidth=1.5, alpha=0.96),
                arrowprops=dict(arrowstyle="->", color="#fbbf24", lw=1.2),
                visible=False, zorder=10, annotation_clip=False
            )

            # Artı göstergesi - dikey kesikli çizgi / Crosshair - vertical dashed line
            vline = ax1.axvline(x=dates.iloc[-1], color="#fbbf2440",
                                linewidth=1.2, linestyle="--", visible=False, zorder=2)

            # Vurgu işareti (seçili nokta) / Highlight marker (selected point)
            highlight, = ax1.plot([], [], "o", color="#fbbf24",
                                  markersize=11, zorder=5, visible=False,
                                  markeredgecolor="#fbbf2480", markeredgewidth=2)

            # Önceki bağlantıları temizle / Clear previous connections
            if hasattr(self, "_hist_cid") and self._hist_cid:
                try: self.hist_canvas.mpl_disconnect(self._hist_cid)
                except Exception:
                    pass

            # Hover durumu / Hover state
            _dates_num = mdates.date2num(dates.tolist())
            _hover_state = {"visible": False}

            def on_hover(event,
                         _ax=ax1, _annot=annot, _vline=vline, _hl=highlight,
                         _dn=_dates_num, _vals=vals, _dates=dates,
                         _pct=df["change_pct"].values, _canvas=self.hist_canvas,
                         _state=_hover_state):
                if event.inaxes != _ax:
                    if _state["visible"]:
                        _annot.set_visible(False)
                        _vline.set_visible(False)
                        _hl.set_visible(False)
                        _state["visible"] = False
                        _canvas.draw_idle()
                    return

                x_mouse = event.xdata
                if x_mouse is None:
                    return

                # En yakın nokta / Nearest point
                dists = [abs(x_mouse - xd) for xd in _dn]
                idx = min(range(len(dists)), key=lambda i: dists[i])

                # Yeterince yakın mı? (%8 aralık) / Close enough? (8% of span)
                span = (_dn[-1] - _dn[0]) if len(_dn) > 1 else 1
                if dists[idx] > span * 0.08 and span > 0:
                    if _state["visible"]:
                        _annot.set_visible(False)
                        _vline.set_visible(False)
                        _hl.set_visible(False)
                        _state["visible"] = False
                        _canvas.draw_idle()
                    return

                v   = _vals[idx]
                pct = _pct[idx]
                d   = _dates.iloc[idx]
                sign = "+" if pct >= 0 else ""
                clr  = "#22c55e" if pct >= 0 else "#ef4444"

                # Açıklama içeriğini güncelle / Update annotation content
                _annot.set_text(
                    f"Tarih  : {d.strftime('%d %b %Y')}\n"
                    f"Deger  : {v:,.0f} TL\n"
                    f"Degisim: {sign}{pct:.2f}%"
                )
                _annot.xy = (d, v)
                _annot.get_bbox_patch().set_edgecolor(clr)
                _annot.set_color(clr)

                # Taşmayı önlemek için konumlandırmayı ayarla / Adjust positioning to prevent overflow
                mid_x = (_dn[0] + _dn[-1]) / 2
                on_left  = _dn[idx] < mid_x
                # Değer grafiğin üst yarısında mı? / Is the value in the top half of the chart?
                y_min, y_max = _ax.get_ylim()
                near_top = v > (y_min + (y_max - y_min) * 0.65)

                offset_x = 14 if on_left else -14
                offset_y = -40 if near_top else 14   # Üstteyse altına yerleştir / Place below if at the top

                _annot.set_ha("left" if on_left else "right")
                _annot.set_va("top" if near_top else "bottom")
                _annot.set_position((offset_x, offset_y))

                # Artı göstergesi + vurgu / Crosshair + highlight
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
            print(f"[CHART ERROR] {e}")
            import logging; logging.error(f"History chart error: {e}")

    def start_update(self):
        self.lbl_info.setText("Veriler Güncelleniyor...")
        self.worker = UpdateWorker(); self.worker.finished.connect(self.on_update_finished)
        self.worker.error_occurred.connect(lambda msg: self.lbl_info.setText(f"Hata: {msg}")); self.worker.start()

    def on_update_finished(self, data):
        self.last_portfolio_data = data
        s = data["summary"]; details = data["details"]; m = data["market"]; user_assets = data.get("user_assets", {}); news = data.get("news", [])
        fav_details = data.get("favorites_details", []); total_hisse_val = s.get("total_value", 0)
        total_div = s.get("annual_dividend", 0)
        
        self.populate_portfolio(details, total_hisse_val)
        self.populate_dividends(details, total_div)
        self.populate_favorites(fav_details)
        self.populate_news(news)

        total_asset_tl = 0
        for name, qty in user_assets.items():
            price = m.get("Döviz", {}).get(name, m.get("Madenler", {}).get(name, 0))
            total_asset_tl += qty * price
        
        self.populate_assets(user_assets, m.get("Döviz", {}), m.get("Madenler", {}))
        self.populate_market(m.get("Döviz", {}), m.get("Madenler", {}))
        
        self.lbl_info.setText(f"{total_hisse_val:,.2f} TL")
        self.lbl_total.setText(f"{total_hisse_val + total_asset_tl:,.2f} TL")
        self.update_history_chart(total_hisse_val + total_asset_tl)

        # ── Performans Özet Kartlarını Güncelle / Update Performance Summary Cards ──
        total_pl = 0
        daily_pl = 0
        best_stock = {"ticker": "-", "pct": -9999}
        worst_stock = {"ticker": "-", "pct": 9999}

        for item in details:
            pl = item.get("profit_loss", 0)
            total_pl += pl
            price = item.get("price", 0)
            prev = item.get("previous_close", price)
            lot = item.get("lot", 0)
            daily_pl += (price - prev) * lot

            if prev > 0:
                pct = ((price - prev) / prev) * 100
                if pct > best_stock["pct"]:
                    best_stock = {"ticker": item.get("ticker", ""), "pct": pct}
                if pct < worst_stock["pct"]:
                    worst_stock = {"ticker": item.get("ticker", ""), "pct": pct}

        def set_lbl(lbl, val, fmt, add_sign=True):
            color = "#22c55e" if val >= 0 else "#ef4444"
            sign = "+" if val >= 0 and add_sign else ""
            lbl.setText(f"{sign}{fmt.format(val)}")
            lbl.setStyleSheet(f"color: {color}; font-size: 16px; font-weight: bold; border: none; margin-top: 4px;")

        set_lbl(self.lbl_perf_total_pl, total_pl, "{:,.2f} TL")
        set_lbl(self.lbl_perf_daily_pl, daily_pl, "{:,.2f} TL")
        
        if best_stock["ticker"] != "-":
            set_lbl(self.lbl_perf_best, best_stock["pct"], f"{best_stock['ticker']} (%{{:.2f}})")
        else:
            self.lbl_perf_best.setText("-")
            
        if worst_stock["ticker"] != "-":
            set_lbl(self.lbl_perf_worst, worst_stock["pct"], f"{worst_stock['ticker']} (%{{:.2f}})")
        else:
            self.lbl_perf_worst.setText("-")

    def export_portfolio(self, mode):
        if not hasattr(self, "last_portfolio_data") or not self.last_portfolio_data:
            QMessageBox.warning(self, "Uyarı", "Veriler henüz yüklenmedi. Lütfen güncellemeyi bekleyin.")
            return
        
        details = self.last_portfolio_data.get("details", [])
        summary = self.last_portfolio_data.get("summary", {})
        
        if mode == "pdf":
            success, msg = reporting.export_to_pdf(details, summary)
        else:
            success, msg = reporting.export_to_excel(details, summary)
            
        if success:
            QMessageBox.information(self, "Rapor Hazır", f"Rapor başarıyla oluşturuldu:\n{msg}")
            try:
                if sys.platform == 'win32':
                    os.startfile(msg)
                elif sys.platform == 'darwin':
                    import subprocess
                    subprocess.call(['open', msg])
                else:
                    import subprocess
                    subprocess.call(['xdg-open', msg])
            except:
                pass
        else:
            QMessageBox.critical(self, "Rapor Hatası", f"Hata oluştu:\n{msg}")

    # ── My Total Assets Cards ────────────────────────────────────────────────
    def populate_assets(self, user_assets, forex, metals):
        while self.asset_vbox.count() > 1:
            item = self.asset_vbox.takeAt(0)
            if item.widget(): item.widget().deleteLater()
            
        if not user_assets:
            lbl = QLabel("💰 Henüz varlık eklenmedi.\n'Varlık Ekle' butonunu kullanabilirsiniz.")
            lbl.setStyleSheet("color:#64748b; font-size:13px; padding:32px;")
            lbl.setAlignment(Qt.AlignCenter)
            self.asset_vbox.insertWidget(0, lbl)
            return

        for name, qty in user_assets.items():
            price = forex.get(name, metals.get(name, 0))
            total = qty * price
            
            icon = "🪙"
            if name == "Euro": icon = "💶"
            elif name == "Dolar": icon = "💵"
            elif name == "İngiliz Sterlini": icon = "💷"
            elif "Altın" in name: icon = "🥇" 
            elif "Gümüş" in name: icon = "🥈"
            
            card = QFrame()
            card.setStyleSheet("""
                QFrame {
                    background:#1e293b;
                    border:1px solid #334155;
                    border-radius:12px;
                }
                QFrame:hover { background:#263548; border-color:#0ea5e9; }
            """)
            card_lay = QHBoxLayout(card); card_lay.setContentsMargins(16, 14, 16, 14); card_lay.setSpacing(16)
            
            icon_lbl = QLabel(icon)
            icon_lbl.setStyleSheet("font-size:24px; background:transparent;")
            name_lbl = QLabel(name)
            name_lbl.setStyleSheet("color:#f8fafc; font-size:15px; font-weight:bold; background:transparent;")
            
            info_lay = QVBoxLayout(); info_lay.setContentsMargins(0,0,0,0); info_lay.setSpacing(2)
            info_lay.addWidget(name_lbl)
            
            detail_lbl = QLabel(f"Miktar: {qty:,.2f}  •  Birim Fiyat: {price:,.2f} TL")
            detail_lbl.setStyleSheet("color:#94a3b8; font-size:12px; background:transparent;")
            info_lay.addWidget(detail_lbl)
            
            val_lbl = QLabel(f"{total:,.2f} TL")
            val_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            val_lbl.setStyleSheet("color:#0ea5e9; font-size:16px; font-weight:bold; background:transparent;")
            
            btn_chart = QPushButton("📊")
            btn_chart.setFixedSize(32, 32)
            btn_chart.setCursor(Qt.PointingHandCursor)
            btn_chart.setStyleSheet("QPushButton{background:#38bdf820; color:#38bdf8; border:1px solid #38bdf844; border-radius:6px; font-size:14px;} QPushButton:hover{background:#38bdf844;}")
            
            btn_del = QPushButton("🗑️")
            btn_del.setFixedSize(32, 32)
            btn_del.setCursor(Qt.PointingHandCursor)
            btn_del.setStyleSheet("QPushButton{background:#ef444420; color:#ef4444; border:1px solid #ef444444; border-radius:6px; font-size:14px;} QPushButton:hover{background:#ef444444;}")
            
            mapping = {"Dolar": "USDTRY=X", "Euro": "EURTRY=X", "Gram Altın": "GC=F", "Gram Gümüş": "SI=F"}
            ticker = mapping.get(name)
            if ticker:
                _t = ticker
                btn_chart.clicked.connect(lambda _, t=_t: ChartDialog(t, self))
            else:
                btn_chart.hide()
                
            _n = name
            btn_del.clicked.connect(lambda _, n=_n: self.delete_asset_item(n))
            
            card_lay.addWidget(icon_lbl)
            card_lay.addLayout(info_lay, 1)
            card_lay.addWidget(val_lbl)
            card_lay.addWidget(btn_chart)
            card_lay.addWidget(btn_del)
            
            self.asset_vbox.insertWidget(self.asset_vbox.count() - 1, card)

    def open_bist_calendar(self):
        diag = DividendCalendarDialog(self)
        diag.exec_()

    def populate_portfolio(self, details, total_hisse_val):
        """Lists stock details and allocations as modern scrollable cards."""
        while self.port_vbox.count() > 1:
            item = self.port_vbox.takeAt(0)
            if item.widget(): item.widget().deleteLater()
            
        if not details:
            lbl = QLabel("📉 Henüz hiçbir hisse eklemediniz.\nYukarıdan 'Yeni Hisse Ekle' butonunu kullanın.")
            lbl.setStyleSheet("color:#64748b; font-size:13px; padding:32px;")
            lbl.setAlignment(Qt.AlignCenter)
            self.port_vbox.insertWidget(0, lbl)
            return

        for idx, item in enumerate(details):
            ticker = item.get("ticker", "")
            clean = ticker.replace(".IS", "")
            price = item.get("price", 0)
            lot = item.get("lot", 0)
            cost = item.get("cost", 0)
            total_val = item.get("total_val", 0)
            pl = item.get("profit_loss", 0)
            
            port_pct = (total_val / total_hisse_val * 100) if total_hisse_val > 0 else 0
            
            pl_clr = "#22c55e" if pl >= 0 else "#ef4444"
            pl_sym = "+" if pl >= 0 else ""
            
            card = QFrame()
            card.setStyleSheet(f"""
                QFrame {{
                    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #1e293b, stop:1 #0f172a);
                    border: 1px solid #334155;
                    border-left: 4px solid {pl_clr};
                    border-radius: 8px;
                }}
                QFrame:hover {{ background: #263548; border-color:{pl_clr}; }}
            """)
            # ── Smooth hover shadow animation ──
            shadow = QGraphicsDropShadowEffect()
            shadow.setBlurRadius(0)
            shadow.setColor(QColor(pl_clr))
            shadow.setOffset(0, 0)
            card.setGraphicsEffect(shadow)
            card._shadow = shadow
            card._shadow_anim = None

            def _make_hover(c, s, clr, enter):
                """Create and start a shadow blur animation for the given card."""
                if c._shadow_anim is not None:
                    c._shadow_anim.stop()
                s.setColor(QColor(clr))
                anim = QPropertyAnimation(s, b"blurRadius", c)
                anim.setDuration(180)
                anim.setEasingCurve(QEasingCurve.OutCubic)
                anim.setStartValue(s.blurRadius())
                anim.setEndValue(22 if enter else 0)
                c._shadow_anim = anim
                anim.start()

            _pl_clr = pl_clr  # capture loop variable
            card.enterEvent = lambda e, c=card, s=shadow, clr=_pl_clr: _make_hover(c, s, clr, True)
            card.leaveEvent = lambda e, c=card, s=shadow, clr=_pl_clr: _make_hover(c, s, clr, False)
            card_lay = QHBoxLayout(card); card_lay.setContentsMargins(16, 14, 16, 14); card_lay.setSpacing(12)
            
            # Badge and Ticker
            badge = QLabel(clean); badge.setFixedSize(68, 32); badge.setAlignment(Qt.AlignCenter)
            badge.setStyleSheet(f"background:{pl_clr}20; color:{pl_clr}; border:1px solid {pl_clr}88; border-radius:8px; font-size:12px; font-weight:bold; letter-spacing:1px;")
            
            # Stock Details (Lot, Price, Cost)
            prev_close = item.get("previous_close", price)
            daily_change = ((price - prev_close) / prev_close * 100) if prev_close > 0 else 0
            chg_color = "#22c55e" if daily_change >= 0 else "#ef4444"
            chg_sign = "+" if daily_change >= 0 else ""
            
            det_lay = QVBoxLayout(); det_lay.setContentsMargins(0,0,0,0); det_lay.setSpacing(2)
            lbl_price = QLabel(f"Fiyat: {price:,.2f} TL <span style='color:{chg_color}; font-weight:bold;'>({chg_sign}{daily_change:.2f}%)</span> | Maliyet: {cost:,.2f} TL")
            lbl_price.setStyleSheet("color:#cbd5e1; font-size:11px; background:transparent; border:none;")
            lbl_lot = QLabel(f"{lot} Lot")
            lbl_lot.setStyleSheet("color:#64748b; font-size:11px; font-weight:bold; background:transparent; border:none;")
            det_lay.addWidget(lbl_price); det_lay.addWidget(lbl_lot)
            
            # Başlık ve İkon / Title and Icon
            val_lay = QVBoxLayout(); val_lay.setContentsMargins(0,0,0,0); val_lay.setSpacing(2)
            lbl_val = QLabel(f"{total_val:,.2f} TL")
            lbl_val.setStyleSheet("color:#f8fafc; font-size:15px; font-weight:bold; background:transparent; border:none;")
            lbl_pl = QLabel(f"{pl_sym}{pl:,.2f} TL")
            lbl_pl.setStyleSheet(f"color:{pl_clr}; font-size:13px; font-weight:bold; background:transparent; border:none;")
            val_lay.addWidget(lbl_val); val_lay.addWidget(lbl_pl)
            
            # Portfolio Allocation
            pct_lbl = QLabel(f"Pay:\n%{port_pct:.1f}")
            pct_lbl.setAlignment(Qt.AlignCenter)
            pct_lbl.setStyleSheet("color:#fbbf24; font-size:12px; font-weight:bold; background:transparent; border:none;")
            
            # Buttons
            btn_box = QHBoxLayout(); btn_box.setSpacing(6)
            btn_chart = QPushButton("📊"); btn_chart.setFixedSize(28,28); btn_chart.setCursor(Qt.PointingHandCursor)
            btn_chart.setToolTip("Hisse Fiyat Grafiğini Göster")
            btn_chart.setStyleSheet("QPushButton{background:#38bdf820; color:#38bdf8; border:1px solid #38bdf844; border-radius:6px;} QPushButton:hover{background:#38bdf844;}")
            btn_chart.clicked.connect(lambda _, t=ticker: ChartDialog(t, self))
            
            btn_edit = QPushButton("✏️"); btn_edit.setFixedSize(28,28); btn_edit.setCursor(Qt.PointingHandCursor)
            btn_edit.setToolTip("Hisse Maliyet/Lot Bilgisini Düzenle")
            btn_edit.setStyleSheet("QPushButton{background:#fbbf2420; color:#fbbf24; border:1px solid #fbbf2444; border-radius:6px;} QPushButton:hover{background:#fbbf2444;}")
            btn_edit.clicked.connect(lambda _, t=ticker: self.edit_stock_by_ticker(t))
            
            btn_del = QPushButton("❌"); btn_del.setFixedSize(28,28); btn_del.setCursor(Qt.PointingHandCursor)
            btn_del.setToolTip("Hisse Senedini Portföyden Kalıcı Olarak Sil")
            btn_del.setStyleSheet("QPushButton{background:#ef444420; color:#ef4444; border:1px solid #ef444444; border-radius:6px;} QPushButton:hover{background:#ef444444;}")
            btn_del.clicked.connect(lambda _, t=ticker: self.remove_stock_by_ticker(t))
            
            btn_box.addWidget(btn_chart); btn_box.addWidget(btn_edit); btn_box.addWidget(btn_del)
            
            # Sağ tık menüsü
            card.setContextMenuPolicy(Qt.CustomContextMenu)
            card.customContextMenuRequested.connect(lambda pos, t=ticker, w=card: self.show_context_menu(pos, t, w))
            
            card_lay.addWidget(badge)
            card_lay.addLayout(det_lay, 2)
            card_lay.addLayout(val_lay, 2)
            card_lay.addWidget(pct_lbl, 1)
            card_lay.addLayout(btn_box)
            
            self.port_vbox.insertWidget(self.port_vbox.count() - 1, card)

    def populate_dividends(self, details, total_div):
        self.lbl_total_div_year.setText(f"{total_div:,.2f} TL")
        self.lbl_total_div_month.setText(f"Aylık Ortalama: {total_div/12:,.2f} TL")
        
        # Clear Dividend Calendar and Cards
        while self.div_vbox.count() > 1:
            item = self.div_vbox.takeAt(0)
            if item.widget(): item.widget().deleteLater()
            
        while self.cal_hbox.count() > 1:
            item = self.cal_hbox.takeAt(0)
            if item.widget(): item.widget().deleteLater()
            
        div_items = [d for d in details if d.get("annual_dividend", 0) > 0]
        div_items.sort(key=lambda x: x.get("annual_dividend", 0), reverse=True)

        if not div_items:
            lbl = QLabel("🏆 Portföyünüzde henüz temettü veren hisse senedi bulunmuyor.")
            lbl.setStyleSheet("color:#64748b; font-size:13px; padding:32px;")
            lbl.setAlignment(Qt.AlignCenter)
            self.div_vbox.insertWidget(0, lbl)
            return
            
        # Dividend Calendar Logic (Projected Distribution)
        months = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
        calendar_data = {m: [] for m in months}
        
        # Load real dividend data for accurate calendar
        try:
            with open(os.path.join(APP_DATA_DIR, "bist100_temettu.json"), "r", encoding="utf-8") as f:
                real_div_data = json.load(f)
            ticker_to_dates: dict = {}
            for d in real_div_data:
                if "ex_date" in d:
                    t = d.get("ticker", "")
                    if t not in ticker_to_dates:
                        ticker_to_dates[t] = []
                    ticker_to_dates[t].append(d["ex_date"])
        except Exception as e:
            print(f"Error loading dividend data: {e}")
            ticker_to_dates = {}

        # Distribution based on real data (or fallback if not found)
        for idx, item in enumerate(div_items):
            ticker = item.get("ticker", "")
            clean = ticker.replace(".IS", "").upper()
            ann_div = item.get("annual_dividend", 0)
            
            ex_dates = ticker_to_dates.get(clean, [])
            if ex_dates:
                inst_div = ann_div / len(ex_dates)
                for ex_date in set(ex_dates): # Use set to avoid duplicates within same month
                    try:
                        month_idx = int(ex_date.split("-")[1]) - 1
                    except:
                        month_idx = (hash(clean) % 5) + 2
                    calendar_data[months[month_idx]].append({"name": clean, "val": inst_div})
            else:
                month_idx = (hash(clean) % 5) + 2 # Fallback
                calendar_data[months[month_idx]].append({"name": clean, "val": ann_div})
            
        # Creating Calendar UI
        for m in months:
            items = calendar_data[m]
            if not items: continue
            
            total_m = sum(i["val"] for i in items)
            cal_card = QFrame(); cal_card.setFixedSize(130, 75)
            cal_card.setStyleSheet("""
                QFrame { background:#1e293b; border:1px solid #334155; border-top:3px solid #10b981; border-radius:6px;}
                QFrame:hover { background:#263548; border-color:#10b981; }
            """)
            c_lay = QVBoxLayout(cal_card); c_lay.setContentsMargins(8, 6, 8, 6); c_lay.setSpacing(0)
            lbl_m = QLabel(m); lbl_m.setStyleSheet("color:#94a3b8; font-size:10px; font-weight:bold; text-transform:uppercase;")
            lbl_val = QLabel(f"{total_m:,.0f} TL"); lbl_val.setStyleSheet("color:#10b981; font-size:13px; font-weight:bold;")
            
            comps = ", ".join([i["name"] for i in items[:2]])
            if len(items) > 2: comps += f" +{len(items)-2}"
            lbl_comps = QLabel(comps); lbl_comps.setStyleSheet("color:#64748b; font-size:9px;")
            lbl_comps.setWordWrap(True)
            
            c_lay.addWidget(lbl_m); c_lay.addWidget(lbl_val); c_lay.addWidget(lbl_comps); c_lay.addStretch()
            self.cal_hbox.insertWidget(self.cal_hbox.count() - 1, cal_card)

        for idx, item in enumerate(div_items):
            ticker = item.get("ticker", "")
            clean = ticker.replace(".IS", "")
            ann_div = item.get("annual_dividend", 0)
            mon_div = ann_div / 12
            yield_val = item.get("yield", 0)
            pay_pct = (ann_div / total_div * 100) if total_div > 0 else 0
            
            card = QFrame()
            card.setStyleSheet("""
                QFrame {
                    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #1e293b, stop:1 #0f172a);
                    border: 1px solid #334155;
                    border-left: 4px solid #f59e0b;
                    border-radius: 8px;
                }
                QFrame:hover { background: #263548; border-color:#f59e0b; }
            """)
            card_lay = QHBoxLayout(card); card_lay.setContentsMargins(16, 14, 16, 14); card_lay.setSpacing(16)
            
            # Sol Taraf: Hisse Adı ve Temettü Verimi
            left_lay = QVBoxLayout(); left_lay.setContentsMargins(0,0,0,0); left_lay.setSpacing(4)
            name_lbl = QLabel(clean)
            name_lbl.setStyleSheet("color:#f8fafc; font-size:16px; font-weight:bold; background:transparent; border:none;")
            yield_lbl = QLabel(f"Temettü Verimi: %{yield_val:.2f}")
            yield_lbl.setStyleSheet("color:#94a3b8; font-size:12px; background:transparent; border:none;")
            left_lay.addWidget(name_lbl)
            left_lay.addWidget(yield_lbl)
            
            # Orta Taraf: Aylık ve Yıllık Tutar
            mid_lay = QVBoxLayout(); mid_lay.setContentsMargins(0,0,0,0); mid_lay.setSpacing(4)
            year_lbl = QLabel(f"Yıllık: {ann_div:,.2f} TL")
            year_lbl.setStyleSheet("color:#22c55e; font-size:14px; font-weight:bold; background:transparent; border:none;")
            month_lbl = QLabel(f"Aylık: {mon_div:,.2f} TL")
            month_lbl.setStyleSheet("color:#38bdf8; font-size:13px; font-weight:bold; background:transparent; border:none;")
            mid_lay.addWidget(year_lbl)
            mid_lay.addWidget(month_lbl)
            
            # Sağ Taraf: Portföy Payı ve İkon
            right_lay = QVBoxLayout(); right_lay.setContentsMargins(0,0,0,0); right_lay.setSpacing(4)
            pct_lbl = QLabel(f"Pay: %{pay_pct:.1f}")
            pct_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            pct_lbl.setStyleSheet("color:#fbbf24; font-size:14px; font-weight:bold; background:transparent; border:none;")
            right_lay.addWidget(pct_lbl)
            right_lay.addStretch()
            
            card_lay.addLayout(left_lay, 2)
            card_lay.addLayout(mid_lay, 2)
            card_lay.addLayout(right_lay, 1)
            
            self.div_vbox.insertWidget(self.div_vbox.count() - 1, card)

    # ── Favorilerim Kartları ──────────────────────────────────────────────────
    def populate_favorites(self, fav_details):
        """Favori hisseleri modern kart olarak fav_scroll alanına ekler."""
        while self.fav_vbox.count() > 1:
            item = self.fav_vbox.takeAt(0)
            if item.widget(): item.widget().deleteLater()
        if not fav_details:
            lbl = QLabel("⭐  Henüz favori hisse eklenmedi.\nSağ üstten hisse seçip 'Ekle' butonuna basın.")
            lbl.setStyleSheet("color:#64748b; font-size:13px; padding:32px;")
            lbl.setAlignment(Qt.AlignCenter)
            self.fav_vbox.insertWidget(0, lbl)
            return
        port_tickers = load_app_data().get("portfolio", {}).keys()
        for idx, item in enumerate(fav_details):
            ticker = item.get("ticker", "?")
            clean  = ticker.replace(".IS","")
            price  = item.get("price", 0)
            prev   = item.get("previous_close", price)
            change = ((price - prev) / prev * 100) if prev else 0
            yld    = item.get("yield", 0)
            in_port = ticker in port_tickers or ticker+".IS" in port_tickers
            color  = self._TICKER_COLORS[idx % len(self._TICKER_COLORS)]
            chg_clr = "#22c55e" if change >= 0 else "#ef4444"
            chg_sym = "▲" if change >= 0 else "▼"
            status_lbl = "📈 Portföyde" if in_port else "👁 Sadece Takip"
            status_clr = "#22c55e" if in_port else "#94a3b8"

            card = QFrame()
            card.setStyleSheet(f"""
                QFrame {{
                    background:#1e293b;
                    border:1px solid #334155;
                    border-left:5px solid {color};
                    border-radius:12px;
                }}
                QFrame:hover {{ background:#263548; border-color:{color}; }}
            """)
            card_lay = QHBoxLayout(card); card_lay.setContentsMargins(12,10,14,10); card_lay.setSpacing(12)

            # Badge
            badge = QLabel(clean); badge.setFixedSize(68, 32); badge.setAlignment(Qt.AlignCenter)
            badge.setStyleSheet(f"background:{color}20; color:{color}; border:1px solid {color}88; border-radius:8px; font-size:12px; font-weight:bold; letter-spacing:1px;")

            # Merkez: Fiyat + durum
            ctr = QWidget(); ctr.setStyleSheet("background:transparent;")
            ctr_lay = QVBoxLayout(ctr); ctr_lay.setContentsMargins(0,0,0,0); ctr_lay.setSpacing(2)
            price_lbl = QLabel(f"{price:,.2f} TL")
            price_lbl.setStyleSheet("color:#f8fafc; font-size:15px; font-weight:bold; background:transparent;")
            sub_lbl = QLabel(f"{status_lbl}   •   Temettü: %{yld:.2f}")
            sub_lbl.setStyleSheet(f"color:{status_clr}; font-size:10px; background:transparent;")
            ctr_lay.addWidget(price_lbl); ctr_lay.addWidget(sub_lbl)

            # Sağ: Değişim
            chg_lbl = QLabel(f"{chg_sym} %{abs(change):.2f}")
            chg_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            chg_lbl.setStyleSheet(f"color:{chg_clr}; font-size:14px; font-weight:bold; background:transparent;")

            # Grafik butonu
            btn_chart = QPushButton("📊"); btn_chart.setFixedSize(30,30)
            btn_chart.setStyleSheet(f"QPushButton{{background:{color}20;color:{color};border:1px solid {color}44;border-radius:6px;font-size:14px;}} QPushButton:hover{{background:{color}44;}}")
            _t = ticker
            btn_chart.clicked.connect(lambda _, t=_t: ChartDialog(t, self))

            card_lay.addWidget(badge)
            card_lay.addWidget(ctr, 1)
            card_lay.addWidget(chg_lbl)
            card_lay.addWidget(btn_chart)

            # Sağ tık menüsü
            card.setContextMenuPolicy(Qt.CustomContextMenu)
            def _ctx(pos, t=ticker, c=card):
                menu = QMenu()
                ai_act = menu.addAction("🤖 AI ANALİZ RAPORU AL")
                menu.addSeparator()
                rem_act = menu.addAction("🗑️ Favorilerden Kaldır")
                res = menu.exec_(c.mapToGlobal(pos))
                if res == ai_act: self.run_ai_analysis(t)
                elif res == rem_act: self.toggle_favorite(t)
            card.customContextMenuRequested.connect(_ctx)

            self.fav_vbox.insertWidget(idx, card)

    # ── Piyasa Verileri Tile'ları ─────────────────────────────────────────────
    _FX_ICONS  = {"Dolar":"🇺🇸","Euro":"🇪🇺","Sterlin":"🇬🇧","Yen":"🇯🇵","Ruble":"🇷🇺","Riyal":"🇸🇦","Frenk":"🇨🇭"}
    _MTL_ICONS = {"Gram Altın":"🟡","Gram Gümüş":"⚪","Çeyrek Altın":"🟡","Yarım Altın":"💛","Tam Altın":"🏅","Cumhuriyet Altını":"👑","Gümüş":"⚪","Platin":"💎","ONS Altın":"🌟","Gümüş/gr":"⚪"}

    def _clear_grid(self, grid):
        while grid.count():
            it = grid.takeAt(0)
            if it.widget(): it.widget().deleteLater()

    def _make_price_tile(self, icon, name, value, fmt="{:,.4f} TL", accent="#0ea5e9"):
        tile = QFrame()
        tile.setStyleSheet(f"""
            QFrame {{
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #1e293b, stop:1 #0f172a);
                border: 1px solid #334155;
                border-left: 4px solid {accent};
                border-radius: 8px;
            }}
            QFrame:hover {{
                background: #263548;
                border-color: {accent};
            }}
        """)
        lay = QVBoxLayout(tile); lay.setContentsMargins(16, 14, 16, 14); lay.setSpacing(6)
        
        top_layout = QHBoxLayout()
        icon_lbl = QLabel(icon)
        icon_lbl.setStyleSheet("font-size: 16px; background: transparent; border: none;")
        name_lbl = QLabel(name.upper())
        name_lbl.setStyleSheet("color: #94a3b8; font-size: 11px; font-weight: bold; letter-spacing: 0.5px; background: transparent; border: none;")
        top_layout.addWidget(icon_lbl)
        top_layout.addWidget(name_lbl)
        top_layout.addStretch()
        
        val_lbl = QLabel(fmt.format(value) if value else "—")
        val_lbl.setStyleSheet("color: #f8fafc; font-size: 16px; font-weight: bold; background: transparent; border: none;")
        
        lay.addLayout(top_layout)
        lay.addWidget(val_lbl)
        return tile

    def populate_market(self, forex, metals):
        """Döviz ve maden verilerini modern tile grid olarak yeniler."""
        self._clear_grid(self.forex_grid)
        self._clear_grid(self.metals_grid)
        COLS = 3
        for i, (name, val) in enumerate(forex.items()):
            icon = self._FX_ICONS.get(name, "💱")
            tile = self._make_price_tile(icon, name, val, "{:,.4f} TL", "#0ea5e9")
            tile.mousePressEvent = lambda e, n=name: self._open_market_tile_chart(n)
            tile.setCursor(Qt.PointingHandCursor)
            self.forex_grid.addWidget(tile, i // COLS, i % COLS)
        for i, (name, val) in enumerate(metals.items()):
            icon = self._MTL_ICONS.get(name, "🥇")
            tile = self._make_price_tile(icon, name, val, "{:,.2f} TL", "#f59e0b")
            tile.mousePressEvent = lambda e, n=name: self._open_market_tile_chart(n)
            tile.setCursor(Qt.PointingHandCursor)
            self.metals_grid.addWidget(tile, i // COLS, i % COLS)

    def _open_market_tile_chart(self, name):
        mapping = {"Dolar": "USDTRY=X", "Euro": "EURTRY=X", "Gram Altın": "GC=F", "Gram Gümüş": "SI=F"}
        ticker = mapping.get(name)
        if ticker: ChartDialog(ticker, self)



    # --- Haber Kartları ---
    # Hisse renk paleti
    _TICKER_COLORS = [
        "#0ea5e9","#8b5cf6","#f59e0b","#22c55e","#ef4444",
        "#06b6d4","#ec4899","#f97316","#a3e635","#14b8a6",
    ]
    def populate_news(self, news):
        """Haberleri modern kart olarak news_scroll alanına ekler."""
        # Önceki kartları temizle
        while self.news_vbox.count() > 1:          # son stretch kalsın
            item = self.news_vbox.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if not news:
            lbl = QLabel("📭  Henüz haber yok. Verileri güncelle butonuna basın.")
            lbl.setStyleSheet("color:#64748b; font-size:13px; padding:24px;")
            lbl.setAlignment(Qt.AlignCenter)
            self.news_vbox.insertWidget(0, lbl)
            self.lbl_news_count.setText("")
            return

        # Hisse → renk eşlemesi
        tickers_seen = {}
        for n in news:
            t = n.get("ticker", "?").replace(".IS", "")
            if t not in tickers_seen:
                tickers_seen[t] = self._TICKER_COLORS[len(tickers_seen) % len(self._TICKER_COLORS)]

        from datetime import datetime
        for idx, item in enumerate(news):
            ticker  = item.get("ticker", "?").replace(".IS", "")
            title   = item.get("title", "")
            source  = item.get("publisher", "Google News")
            link    = item.get("link", "")
            pub_ts  = item.get("pub_timestamp", 0)
            color   = tickers_seen.get(ticker, "#0ea5e9")

            # Yayın tarihi formatla
            if pub_ts:
                try:
                    pub_dt = datetime.fromtimestamp(pub_ts)
                    age_h = (datetime.now() - pub_dt).total_seconds() / 3600
                    if age_h < 1:
                        age_str = f"{int(age_h*60)} dk önce"
                    elif age_h < 24:
                        age_str = f"{int(age_h)} saat önce"
                    else:
                        age_str = pub_dt.strftime("%d %b %Y")
                except:
                    age_str = ""
            else:
                age_str = ""

            # Kart widget
            card = QFrame()
            card.setStyleSheet(f"""
                QFrame {{
                    background: #1e293b;
                    border: 1px solid #334155;
                    border-left: 4px solid {color};
                    border-radius: 10px;
                    padding: 2px;
                }}
                QFrame:hover {{
                    background: #263548;
                    border-color: {color};
                }}
            """)
            card_lay = QHBoxLayout(card); card_lay.setContentsMargins(10, 8, 12, 8); card_lay.setSpacing(10)

            # Hisse badge
            badge = QLabel(ticker)
            badge.setFixedSize(60, 28)
            badge.setAlignment(Qt.AlignCenter)
            badge.setStyleSheet(f"""
                background: {color}22;
                color: {color};
                border: 1px solid {color}66;
                border-radius: 6px;
                font-size: 11px;
                font-weight: bold;
                letter-spacing: 1px;
            """)

            # İçerik bölümü
            content_w = QWidget(); content_w.setStyleSheet("background:transparent;")
            content_lay = QVBoxLayout(content_w); content_lay.setContentsMargins(0,0,0,0); content_lay.setSpacing(2)

            title_lbl = QLabel(title)
            title_lbl.setWordWrap(True)
            title_lbl.setStyleSheet("color:#e2e8f0; font-size:13px; font-weight:600; background:transparent;")

            meta_lbl = QLabel(f"🗞 {source}   {'⏰ '+age_str if age_str else ''}")
            meta_lbl.setStyleSheet("color:#64748b; font-size:10px; background:transparent;")

            content_lay.addWidget(title_lbl)
            content_lay.addWidget(meta_lbl)

            # Aç butonu
            btn = QPushButton("↗")
            btn.setFixedSize(30, 30)
            btn.setStyleSheet(f"""
                QPushButton {{
                    background: {color}22;
                    color: {color};
                    border: 1px solid {color}44;
                    border-radius: 6px;
                    font-size: 14px;
                    font-weight: bold;
                }}
                QPushButton:hover {{
                    background: {color}44;
                }}
            """)
            _link = link
            btn.clicked.connect(lambda _, u=_link: webbrowser.open(u))
            # Kartın tamamına tıklanınca da açılsın
            def _open_card_link(e, u=_link):
                webbrowser.open(u)
            card.mousePressEvent = _open_card_link
            card.setCursor(Qt.PointingHandCursor)

            card_lay.addWidget(badge)
            card_lay.addWidget(content_w, 1)
            card_lay.addWidget(btn)

            self.news_vbox.insertWidget(idx, card)

        self.lbl_news_count.setText(f"{len(news)} haber")

    def _logout(self):
        """Hesaptan çıkış yapıp giriş ekranına döner."""
        dialog = LogoutDialog(self)
        if dialog.exec_() == QDialog.Accepted:
            self.close()



# ══════════════════════════════════════════════════════════════════════════════
#  LOGOUT DIALOG (CUSTOM & MODERN)
# ══════════════════════════════════════════════════════════════════════════════
class LogoutDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Popup)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(400, 280)
        
        # Main Container
        self.container = QFrame(self)
        self.container.setGeometry(10, 10, 380, 260)
        self.container.setStyleSheet("""
            QFrame {
                background: #1e293b;
                border: 2px solid #334155;
                border-radius: 20px;
            }
        """)
        
        # Glow Effect
        self.shadow = QGraphicsDropShadowEffect(self)
        self.shadow.setBlurRadius(25); self.shadow.setXOffset(0); self.shadow.setYOffset(0)
        self.shadow.setColor(QColor(0, 0, 0, 200))
        self.container.setGraphicsEffect(self.shadow)
        
        layout = QVBoxLayout(self.container)
        layout.setContentsMargins(30,30,30,30); layout.setSpacing(20)
        
        # Icon/Label
        # Explicit color and background to ensure visibility
        self.icon_lbl = QLabel("🚪 💨"); self.icon_lbl.setAlignment(Qt.AlignCenter)
        self.icon_lbl.setStyleSheet("font-size: 48px; color: white; background: transparent; border:none;")
        layout.addWidget(self.icon_lbl)
        
        self.title = QLabel("Çıkış Yapılsın mı?"); self.title.setAlignment(Qt.AlignCenter)
        self.title.setStyleSheet("font-size: 18px; font-weight: bold; color: #f8fafc; border:none; background:transparent;")
        layout.addWidget(self.title)
        
        # Buttons (Explicit styling for maximum visibility)
        btn_lay = QHBoxLayout(); btn_lay.setSpacing(15)
        
        self.btn_no = QPushButton("HAYIR, KAL")
        self.btn_no.setFixedHeight(45); self.btn_no.setCursor(Qt.PointingHandCursor)
        self.btn_no.setStyleSheet("""
            QPushButton {
                background-color: #0ea5e9;
                color: white;
                border-radius: 10px;
                font-weight: bold;
                font-size: 13px;
                border: 1px solid #0284c7;
            }
            QPushButton:hover {
                background-color: #0284c7;
                border-color: white;
            }
        """)
        self.btn_no.clicked.connect(self.reject)

        self.btn_yes = QPushButton("EVET, ÇIK")
        self.btn_yes.setFixedHeight(45); self.btn_yes.setCursor(Qt.PointingHandCursor)
        self.btn_yes.setStyleSheet("""
            QPushButton {
                background-color: #ef4444;
                color: white;
                border-radius: 10px;
                font-weight: bold;
                font-size: 13px;
                border: 1px solid #dc2626;
            }
            QPushButton:hover {
                background-color: #dc2626;
                border-color: white;
            }
        """)
        self.btn_yes.clicked.connect(self.accept)
        
        btn_lay.addWidget(self.btn_no); btn_lay.addWidget(self.btn_yes)
        layout.addLayout(btn_lay)

    def showEvent(self, e):
        super().showEvent(e)
        # Removed windowOpacity animation as it caused visibility issues on some systems

# ══════════════════════════════════════════════════════════════════════════════
#  LOGIN DIALOG
# ══════════════════════════════════════════════════════════════════════════════
class LoginDialog(QDialog):
    """Modern koyu temalı giriş / kayıt ekranı — iki panel."""

    # ── ortak stiller ──────────────────────────────────────────────────────
    _FIELD = """
        QLineEdit {
            background:#0f172a; color:#f8fafc;
            border:1px solid #334155; border-radius:8px;
            padding:10px 14px; font-size:13px;
        }
        QLineEdit:focus { border-color:#0ea5e9; }
    """
    _BTN_PRIMARY = """
        QPushButton {
            background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
                        stop:0 #0284c7, stop:1 #0ea5e9);
            color:#fff; border-radius:8px;
            font-size:13px; font-weight:bold; border:none;
        }
        QPushButton:hover  { background:#0369a1; }
        QPushButton:pressed{ background:#075985; }
    """
    _BTN_GHOST = """
        QPushButton {
            background:transparent; color:#94a3b8;
            border:1px solid #334155; border-radius:8px; font-size:12px;
        }
        QPushButton:hover { color:#f8fafc; border-color:#94a3b8; }
    """

    def __init__(self, engine, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.result_username = ""
        self.result_user_id  = 0

        self.setWindowTitle("Plutus")
        self.setFixedSize(420, 520)
        self.setModal(True)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        # Kart çerçeve
        card = QFrame()
        card.setStyleSheet("""
            QFrame {
                background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
                            stop:0 #1e293b, stop:1 #0f172a);
                border-radius:16px; border:1px solid #334155;
            }
        """)
        glow = QGraphicsDropShadowEffect()
        glow.setBlurRadius(45); glow.setColor(QColor("#0ea5e950")); glow.setOffset(0, 0)
        card.setGraphicsEffect(glow)

        card_lay = QVBoxLayout(card)
        card_lay.setContentsMargins(40, 30, 40, 30)
        card_lay.setSpacing(0)

        # ── Pencere Kontrolleri (Kapat / Küçült) ──
        btn_style = """
            QPushButton { 
                background: transparent; border: none; font-size: 16px; color: #94a3b8; 
                border-radius: 6px;
            }
            QPushButton:hover { background: #334155; color: #f8fafc; }
        """
        self.btn_close = QPushButton("✕", card)
        self.btn_close.setGeometry(370, 10, 32, 32)
        self.btn_close.setStyleSheet(btn_style + " QPushButton:hover { background: #ef4444; color: white; }")
        self.btn_close.setCursor(Qt.PointingHandCursor)
        self.btn_close.clicked.connect(self.reject)
        self.btn_close.raise_()
        
        self.btn_min = QPushButton("−", card)
        self.btn_min.setGeometry(338, 10, 32, 32)
        self.btn_min.setStyleSheet(btn_style)
        self.btn_min.setCursor(Qt.PointingHandCursor)
        self.btn_min.clicked.connect(self.showMinimized)
        self.btn_min.raise_()

        # Logo + başlık (sabit kalıyor) - BAŞLANGIÇTA GİZLİ
        self.logo = QLabel("💰")
        self.logo.setAlignment(Qt.AlignCenter)
        self.logo.setStyleSheet("font-size:40px; background:transparent; border:none;")
        self.logo_eff = QGraphicsOpacityEffect()
        self.logo_eff.setOpacity(0)
        self.logo.setGraphicsEffect(self.logo_eff)
        
        self.title = QLabel("Plutus")
        self.title.setAlignment(Qt.AlignCenter)
        self.title.setStyleSheet("""
            color: #f8fafc; font-size: 28px; font-weight: 800; 
            letter-spacing: 4px; background: transparent; border: none;
            font-family: 'Segoe UI Variable Display', 'Helvetica Neue', 'Arial';
        """)
        self.title_eff = QGraphicsOpacityEffect()
        self.title_eff.setOpacity(0)
        self.title.setGraphicsEffect(self.title_eff)
        
        # Başlığa hafif bir parlama (glow) efekti ekleyelim (opacity efektinden sonra eklenmeli veya birleştirilmeli)
        # Not: Birden fazla efekt için bir container widget kullanılabilir, ama burada basit tutalım.
        
        self.lbl_sub = QLabel("Akıllı Finansal Yönetim Portalı")
        self.lbl_sub.setAlignment(Qt.AlignCenter)
        self.lbl_sub.setStyleSheet("color:#94a3b8; font-size:12px; background:transparent; border:none; letter-spacing:1px;")
        self.sub_eff = QGraphicsOpacityEffect()
        self.sub_eff.setOpacity(0)
        self.lbl_sub.setGraphicsEffect(self.sub_eff)

        card_lay.addWidget(self.logo)
        card_lay.addWidget(self.title)
        card_lay.addWidget(self.lbl_sub)
        card_lay.addSpacing(18)

        # ── Stacked widget ────────────────────────────────────────────────
        from PyQt5.QtWidgets import QStackedWidget
        self.stack = QStackedWidget()
        self.stack.setStyleSheet("background:transparent;")

        self.stack.addWidget(self._build_login_panel())    # 0 → Giriş
        self.stack.addWidget(self._build_register_panel()) # 1 → Kayıt

        card_lay.addWidget(self.stack)
        outer.addWidget(card)
        self._card = card          # shake animasyonu için referans

        # ── Animasyon Katmanı ──────────────────────────────────────────────
        self.anim_container = QWidget(self)
        self.anim_container.setGeometry(0, 40, 420, 100)
        self.anim_container.setAttribute(Qt.WA_TranslucentBackground)
        self.anim_container.raise_()
        
        self.anim_money = QLabel("💰", self.anim_container)
        self.anim_money.setStyleSheet("font-size: 24px; background:transparent;")
        self.anim_money.move(-50, 30)
        
        self.anim_dust = QLabel("💨", self.anim_container)
        self.anim_dust.setStyleSheet("font-size: 16px; background:transparent;")
        self.anim_dust.move(-120, 35)
        self.anim_dust.hide()
        
        # Bobbing için iç içe container yapısı (X ve Y'yi bağımsız oynatmak için)
        self.anim_man_x_box = QWidget(self.anim_container)
        self.anim_man_x_box.setGeometry(-100, 30, 40, 40)
        self.anim_man_x_box.setStyleSheet("background:transparent;")
        
        self.anim_man_y_box = QWidget(self.anim_man_x_box)
        self.anim_man_y_box.setGeometry(0, 0, 40, 40)
        self.anim_man_y_box.setStyleSheet("background:transparent;")
        
        self.anim_man = QLabel("🏃", self.anim_man_y_box)
        self.anim_man.setStyleSheet("font-size: 24px; background:transparent;")
        self.anim_man.move(0, 0)

    # ── Açılış Animasyonları ──────────────────────────────────────────
    def showEvent(self, e):
        super().showEvent(e)
        # 1. Pencere fade-in
        self.setWindowOpacity(0)
        self._fade_anim = QPropertyAnimation(self, b"windowOpacity")
        self._fade_anim.setDuration(400); self._fade_anim.setStartValue(0); self._fade_anim.setEndValue(1); self._fade_anim.start()
        
        # 2. Kovalamaca başlat / Start introduction chase animation
        QTimer.singleShot(200, self._start_intro_chase)

    def _start_intro_chase(self):
        from PyQt5.QtCore import QParallelAnimationGroup, QSequentialAnimationGroup
        
        # 1. Para torbası (X) / Money bag (X)
        self.a_money = QPropertyAnimation(self.anim_money, b"pos")
        self.a_money.setDuration(1300)
        self.a_money.setStartValue(QPoint(-50, 35))
        self.a_money.setEndValue(QPoint(450, 35))
        
        # 2. Adam Yatay (X Box) / Man Horizontal (X Box)
        self.a_man_x = QPropertyAnimation(self.anim_man_x_box, b"pos")
        self.a_man_x.setDuration(1300)
        self.a_man_x.setStartValue(QPoint(-110, 35))
        self.a_man_x.setEndValue(QPoint(390, 35))
        
        # 3. Adam Dikey Sekme (Y Box) / Man Vertical Bounce (Y Box)
        self.a_man_y = QSequentialAnimationGroup()
        for _ in range(8):
            up = QPropertyAnimation(self.anim_man_y_box, b"pos")
            up.setDuration(80); up.setStartValue(QPoint(0, 0)); up.setEndValue(QPoint(0, -6))
            up.setEasingCurve(QEasingCurve.OutCubic)
            
            down = QPropertyAnimation(self.anim_man_y_box, b"pos")
            down.setDuration(80); down.setStartValue(QPoint(0, -6)); down.setEndValue(QPoint(0, 0))
            down.setEasingCurve(QEasingCurve.InCubic)
            
            self.a_man_y.addAnimation(up)
            self.a_man_y.addAnimation(down)
        
        # 4. Toz efekti / Dust effect
        self.anim_dust.show()
        self.a_dust = QPropertyAnimation(self.anim_dust, b"pos")
        self.a_dust.setDuration(1300)
        self.a_dust.setStartValue(QPoint(-120, 40))
        self.a_dust.setEndValue(QPoint(380, 40))
        
        self.a_money.start()
        self.a_man_x.start()
        self.a_man_y.start()
        self.a_dust.start()
        
        self.a_man_x.finished.connect(self._reveal_branding)

    def _reveal_branding(self):
        self.anim_container.hide()
        # Yazıları kademeli getir / Fade in labels sequentially
        self._anim_opacity(self.logo, 0, 1, 600)
        QTimer.singleShot(200, lambda: self._anim_opacity(self.title, 0, 1, 800))
        QTimer.singleShot(400, lambda: self._anim_opacity(self.lbl_sub, 0, 1, 800))
        
        # Başlığa glow efektini sonradan ekle (opacity çakışmaması için)
        def _add_glow():
            glow = QGraphicsDropShadowEffect()
            glow.setBlurRadius(15); glow.setColor(QColor("#0ea5e980")); glow.setOffset(0,0)
            self.title.setGraphicsEffect(glow)
        QTimer.singleShot(1200, _add_glow)

    # ── Opacity Yardımcısı (Hafif Geçişler) ──────────────────────────
    def _anim_opacity(self, widget, start, end, duration, finished_cb=None):
        from PyQt5.QtWidgets import QGraphicsOpacityEffect
        eff = QGraphicsOpacityEffect(widget)
        widget.setGraphicsEffect(eff)
        anim = QPropertyAnimation(eff, b"opacity")
        anim.setDuration(duration)
        anim.setStartValue(start)
        anim.setEndValue(end)
        anim.setEasingCurve(QEasingCurve.InOutQuad)
        
        def _on_finish():
            if end >= 1.0:
                widget.setGraphicsEffect(None) # Efekti kaldır (render performans)
            if finished_cb:
                finished_cb()

        anim.finished.connect(_on_finish)
        anim.start()
        if not hasattr(self, "_anims"): self._anims = []
        self._anims.append(anim)

    # ── GİRİŞ PANELİ ──────────────────────────────────────────────────────
    def _make_pass_row(self, inp: "QLineEdit") -> "QFrame":
        """Şifre alanını göz-ikonu butonu ile saran kapsayıcı oluşturur."""
        from PyQt5.QtWidgets import QSizePolicy
        container = QFrame()
        container.setStyleSheet(
            "QFrame { background:#0f172a; border:1px solid #334155;"
            "border-radius:8px; } "
            "QFrame:focus-within { border-color:#0ea5e9; }"
        )
        container.setFixedHeight(44)
        h = QHBoxLayout(container)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)

        inp.setStyleSheet(
            "QLineEdit { background:transparent; color:#f8fafc;"
            "border:none; padding:10px 4px 10px 14px; font-size:13px; }"
        )
        inp.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        eye_btn = QPushButton("👁")
        eye_btn.setFixedSize(36, 36)
        eye_btn.setCursor(Qt.PointingHandCursor)
        eye_btn.setCheckable(True)
        eye_btn.setStyleSheet(
            "QPushButton { background:transparent; border:none;"
            "font-size:14px; padding:0; color:#64748b; }"
            "QPushButton:hover { color:#f8fafc; }"
        )
        def _toggle(checked, field=inp, btn=eye_btn):
            if checked:
                field.setEchoMode(QLineEdit.Normal)
                btn.setText("🙈")
            else:
                field.setEchoMode(QLineEdit.Password)
                btn.setText("👁")
        eye_btn.toggled.connect(_toggle)

        h.addWidget(inp, 1)
        h.addWidget(eye_btn)
        h.addSpacing(4)
        return container


    def _build_login_panel(self):
        w = QWidget(); w.setStyleSheet("background:transparent;")
        lay = QVBoxLayout(w); lay.setContentsMargins(0,0,0,0); lay.setSpacing(12)

        self.inp_user = QLineEdit()
        self.inp_user.setPlaceholderText("Kullanıcı Adı")
        self.inp_user.setStyleSheet(self._FIELD)
        self.inp_user.setFixedHeight(44)

        self.inp_pass = QLineEdit()
        self.inp_pass.setPlaceholderText("Şifre")
        self.inp_pass.setEchoMode(QLineEdit.Password)
        self.inp_pass.returnPressed.connect(self._do_login)
        pass_row = self._make_pass_row(self.inp_pass)

        self.lbl_login_err = QLabel("")
        self.lbl_login_err.setWordWrap(True)
        self.lbl_login_err.setAlignment(Qt.AlignCenter)
        self.lbl_login_err.setStyleSheet("color:#ef4444; font-size:11px; background:transparent;")
        self.lbl_login_err.setVisible(False)

        btn_login = QPushButton("🔑  Giriş Yap")
        btn_login.setFixedHeight(46)
        btn_login.setCursor(Qt.PointingHandCursor)
        btn_login.setStyleSheet(self._BTN_PRIMARY)
        btn_login.clicked.connect(self._do_login)

        btn_to_reg = QPushButton("✨  Yeni Hesap Oluştur")
        btn_to_reg.setFixedHeight(40)
        btn_to_reg.setCursor(Qt.PointingHandCursor)
        btn_to_reg.setStyleSheet(self._BTN_GHOST)
        btn_to_reg.clicked.connect(lambda: self._switch(1))

        lay.addWidget(self.inp_user)
        lay.addWidget(pass_row)
        lay.addWidget(self.lbl_login_err)
        lay.addSpacing(4)
        lay.addWidget(btn_login)
        lay.addSpacing(6)
        lay.addWidget(btn_to_reg)
        lay.addStretch() # Widget'ları yukarı topla
        return w

    # ── KAYIT PANELİ ──────────────────────────────────────────────────────
    def _build_register_panel(self):
        w = QWidget(); w.setStyleSheet("background:transparent;")
        lay = QVBoxLayout(w); lay.setContentsMargins(0,0,0,0); lay.setSpacing(12)

        self.inp_reg_user = QLineEdit()
        self.inp_reg_user.setPlaceholderText("Kullanıcı Adı")
        self.inp_reg_user.setStyleSheet(self._FIELD)
        self.inp_reg_user.setFixedHeight(44)

        self.inp_reg_pass = QLineEdit()
        self.inp_reg_pass.setPlaceholderText("Şifre")
        self.inp_reg_pass.setEchoMode(QLineEdit.Password)
        pass_row1 = self._make_pass_row(self.inp_reg_pass)

        self.inp_reg_pass2 = QLineEdit()
        self.inp_reg_pass2.setPlaceholderText("Şifreyi Onayla")
        self.inp_reg_pass2.setEchoMode(QLineEdit.Password)
        self.inp_reg_pass2.returnPressed.connect(self._do_register)
        pass_row2 = self._make_pass_row(self.inp_reg_pass2)

        self.lbl_reg_msg = QLabel("")
        self.lbl_reg_msg.setAlignment(Qt.AlignCenter)
        self.lbl_reg_msg.setWordWrap(True)
        self.lbl_reg_msg.setStyleSheet("color:#ef4444; font-size:11px; background:transparent;")
        self.lbl_reg_msg.setVisible(False)

        btn_register = QPushButton("✅  Hesap Oluştur")
        btn_register.setFixedHeight(46)
        btn_register.setCursor(Qt.PointingHandCursor)
        btn_register.setStyleSheet(self._BTN_PRIMARY)
        btn_register.clicked.connect(self._do_register)

        # Geri butonu (Alt kısma, ghost stil ile eklemek daha güvenli/şık)
        btn_back = QPushButton("← Giriş ekranına dön")
        btn_back.setFixedHeight(32)
        btn_back.setStyleSheet("background:transparent; color:#94a3b8; border:none; font-size:11px;")
        btn_back.setCursor(Qt.PointingHandCursor)
        btn_back.clicked.connect(lambda: self._switch(0))

        lay.addWidget(self.inp_reg_user)
        lay.addWidget(pass_row1)
        lay.addWidget(pass_row2)
        lay.addWidget(self.lbl_reg_msg)
        lay.addSpacing(4)
        lay.addWidget(btn_register)
        lay.addSpacing(6)
        lay.addWidget(btn_back)
        lay.addStretch()
        return w

    # ── Panel çapraz geçişi / Panel crossfade transition ──
    def _switch(self, idx):
        self.lbl_login_err.setVisible(False)
        self.lbl_reg_msg.setVisible(False)
        subs = ["Kişisel Portföy Takip Sistemi", "Yeni Hesap Oluştur"]
        cur = self.stack.currentWidget()

        def _do_switch():
            self.lbl_sub.setText(subs[idx])
            self.stack.setCurrentIndex(idx)
            new_w = self.stack.currentWidget()
            self._anim_opacity(new_w, 0.0, 1.0, 200)

        self._anim_opacity(cur, 1.0, 0.0, 150, finished_cb=_do_switch)

    # ── Giriş yap / Login ──
    def _do_login(self):
        u = self.inp_user.text().strip()
        p = self.inp_pass.text()
        if not u or not p:
            self._show_login_err("Kullanıcı adı veya şifre boş olamaz.")
            return
        uid = self.engine.login_user(u, p)
        if uid is None:
            self._show_login_err("Kullanıcı adı veya şifre yanlış!")
            self.inp_pass.clear()
            self.inp_pass.setFocus()
            return
        self.result_username = u
        self.result_user_id  = uid
        self.accept()

    # ── Kayıt ol / Register ──
    def _do_register(self):
        u  = self.inp_reg_user.text().strip()
        p  = self.inp_reg_pass.text()
        p2 = self.inp_reg_pass2.text()
        if not u or not p:
            self._show_reg_msg("Kullanıcı adı ve şifre boş olamaz.", ok=False)
            return
        if p != p2:
            self._show_reg_msg("Şifreler eşleşmiyor!", ok=False)
            return
        err = self.engine.register_user(u, p)
        if err:
            self._show_reg_msg(err, ok=False)
            return
        # Başarılı → yeşil mesaj, 1.5sn sonra giriş paneline geç
        self._show_reg_msg(f"'{u}' hesabı oluşturuldu! Giriş yapabilirsiniz.", ok=True)
        self.inp_user.setText(u)       # Giriş formuna kullanıcı adını hazırla
        self.inp_pass.clear()
        QTimer.singleShot(1500, lambda: self._switch(0))

    def _show_login_err(self, msg):
        self.lbl_login_err.setText("⚠  " + msg)
        self.lbl_login_err.setVisible(True)
        self._shake()

    def _shake(self):
        """
        Hata bildirimi için hafif yatay sallama animasyonu ekler.
        Adds a slight horizontal shake animation for error notification.
        """
        orig = self.pos()
        anim = QPropertyAnimation(self, b"pos")
        anim.setDuration(380)
        anim.setEasingCurve(QEasingCurve.Linear)
        dx = 8
        anim.setKeyValueAt(0,    orig)
        anim.setKeyValueAt(0.1,  orig + QPoint(-dx, 0))
        anim.setKeyValueAt(0.25, orig + QPoint(dx, 0))
        anim.setKeyValueAt(0.4,  orig + QPoint(-dx // 2, 0))
        anim.setKeyValueAt(0.6,  orig + QPoint(dx // 2, 0))
        anim.setKeyValueAt(0.8,  orig + QPoint(-dx // 4, 0))
        anim.setKeyValueAt(1.0,  orig)
        anim.start()
        if not hasattr(self, "_anims"): self._anims = []
        self._anims.append(anim)

    def _show_reg_msg(self, msg, ok=False):
        clr = "#22c55e" if ok else "#ef4444"
        self.lbl_reg_msg.setStyleSheet(f"color:{clr}; font-size:11px;"
                                       "background:transparent; border:none;")
        self.lbl_reg_msg.setText(("✓  " if ok else "⚠  ") + msg)
        self.lbl_reg_msg.setVisible(True)
        self._shake()


    # ── Sürükle / Drag ──
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag_pos = e.globalPos() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if e.buttons() == Qt.LeftButton and hasattr(self, "_drag_pos"):

            self.move(e.globalPos() - self._drag_pos)


# ══════════════════════════════════════════════════════════════════════════════
#  PREMIUM SPLASH SCREEN (CROWNED WEALTH CONCEPT)
# ══════════════════════════════════════════════════════════════════════════════
class PremiumSplashScreen(QWidget):
    animation_finished = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(600, 500)
        
        qr = self.frameGeometry()
        cp = QApplication.desktop().availableGeometry().center()
        qr.moveCenter(cp)
        self.move(qr.topLeft())

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.web = QWebEngineView()
        self.web.page().setBackgroundColor(Qt.transparent)
        layout.addWidget(self.web)

        # CSS/SVG tabanlı "Taçlı Bereket Boynuzu" animasyonu
        html = """
        <!DOCTYPE html>
        <html>
        <head>
        <style>
          body {
            background-color: transparent; margin: 0; overflow: hidden;
            display: flex; justify-content: center; align-items: center; height: 100vh;
            font-family: 'Segoe UI', sans-serif;
          }
          .main-container { position: relative; text-align: center; }
          
          .icon-container {
            position: relative;
            display: inline-block;
            animation: float 4s ease-in-out infinite;
            height: 380px; width: 320px;
          }
          
          /* Golden Aura Glow */
          .aura {
            position: absolute;
            top: 50%; left: 50%;
            width: 250px; height: 180px;
            background: radial-gradient(circle, rgba(251,191,36,0.3) 0%, transparent 70%);
            transform: translate(-50%, -50%);
            border-radius: 50%;
            z-index: -1;
            filter: blur(20px);
            animation: glow-pulse 4s ease-in-out infinite alternate;
          }
          @keyframes glow-pulse {
            from { opacity: 0.4; transform: translate(-50%, -50%) scale(1); }
            to { opacity: 0.8; transform: translate(-50%, -50%) scale(1.3); }
          }
          
          .crown {
            position: absolute;
            top: 35px; left: 188px;
            font-size: 38px;
            filter: drop-shadow(0 0 20px #fbbf24);
            animation: crown-glow 2s ease-in-out infinite alternate;
            z-index: 10;
          }
          
          .horn-svg {
            width: 100%;
            height: 100%;
            filter: drop-shadow(0 0 40px rgba(251, 191, 36, 0.4));
            display: block;
          }
          .wealth-item {
            fill: url(#wealthGrad);
            animation: wealth-fall 3s linear infinite;
          }
          .diamond {
            fill: #bae6fd;
            filter: drop-shadow(0 0 5px #7dd3fc);
            animation: wealth-fall 3.5s linear infinite;
          }
          .currency-sym {
            fill: #fbbf24;
            font-family: 'Arial', sans-serif;
            font-weight: bold;
            font-size: 16px;
            filter: drop-shadow(0 0 8px rgba(251,191,36,0.6));
            animation: wealth-fall 4.5s linear infinite;
          }
          @keyframes wealth-fall {
            0% { transform: translate(0, 0) rotate(0deg); opacity: 0; }
            10% { opacity: 1; }
            85% { opacity: 1; }
            100% { transform: translate(-40px, 160px) rotate(450deg); opacity: 0; }
          }
          
          /* Background Particles (Dots) */
          .particles {
            position: absolute; width: 100%; height: 100%; top: 0; left: 0;
            z-index: -1; overflow: hidden;
          }
          .particle {
            position: absolute; background: white; border-radius: 50%;
            opacity: 0.2; animation: drift linear infinite;
          }
          @keyframes drift {
            from { transform: translateY(0) translateX(0); }
            to { transform: translateY(-100vh) translateX(50px); }
          }
          
          @keyframes float {
            0%, 100% { transform: translateY(0) rotate(0deg); }
            50% { transform: translateY(-20px) rotate(5deg); }
          }
          
          @keyframes crown-glow {
            from { filter: drop-shadow(0 0 10px #fbbf24); transform: scale(1); }
            to { filter: drop-shadow(0 0 25px #f59e0b); transform: scale(1.1); }
          }
          
          .title {
            color: #f8fafc; font-size: 48px; font-weight: 900;
            letter-spacing: 15px; margin-top: 20px;
            position: relative;
            background: linear-gradient(90deg, #f8fafc, #fbbf24, #f8fafc);
            background-size: 200% auto;
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            animation: shimmer-text 3s linear infinite;
            filter: drop-shadow(0 0 10px rgba(56, 189, 248, 0.3));
          }
          @keyframes shimmer-text {
            to { background-position: 200% center; }
          }
          
          .subtitle {
            color: #94a3b8; font-size: 12px; letter-spacing: 4px;
            margin-top: 10px; opacity: 0; animation: fadeIn 1.5s ease-out 1s forwards;
          }
          
          .loader {
            width: 200px; height: 2px; background: rgba(56, 189, 248, 0.1);
            margin: 30px auto; border-radius: 1px; overflow: hidden; position: relative;
          }
          .loader-bar {
            position: absolute; left: -100%; width: 100%; height: 100%;
            background: linear-gradient(90deg, transparent, #38bdf8, transparent);
            animation: loading 2.5s infinite linear;
          }
          
          @keyframes loading { to { left: 100%; } }
          @keyframes fadeIn { to { opacity: 1; transform: translateY(0); } }
        </style>
        </head>
        <body>
          <div class="particles" id="particle-container"></div>
          <div class="main-container">
            <div class="icon-container">
                <div class="aura"></div>
                <div class="crown">👑</div>
                <svg class="horn-svg" viewBox="0 0 200 250">
                    <defs>
                        <linearGradient id="hornGrad" x1="100%" y1="0%" x2="0%" y2="100%">
                            <stop offset="0%" style="stop-color:#fef3c7;stop-opacity:1" />
                            <stop offset="20%" style="stop-color:#fbbf24;stop-opacity:1" />
                            <stop offset="60%" style="stop-color:#b45309;stop-opacity:1" />
                            <stop offset="100%" style="stop-color:#451a03;stop-opacity:1" />
                        </linearGradient>
                        <radialGradient id="wealthGrad" cx="50%" cy="50%" r="50%">
                            <stop offset="0%" style="stop-color:#fde047" />
                            <stop offset="100%" style="stop-color:#92400e" />
                        </radialGradient>
                    </defs>
                    
                    <!-- ULTRA PREMIUM CORNUCOPIA V5 -->
                    
                    <!-- Floor Effects -->
                    <ellipse cx="80" cy="225" rx="80" ry="20" fill="rgba(251, 191, 36, 0.1)" filter="blur(8px)" />
                    <circle fill="#fbbf24" cx="50" cy="230" r="3" opacity="0.6" />
                    <circle fill="#fbbf24" cx="110" cy="225" r="4" opacity="0.4" />
                    <rect fill="#fbbf24" x="75" y="235" width="15" height="7" rx="1" opacity="0.5" />

                    <!-- Main Horn -->
                    <path d="M190,40 C190,10 160,10 150,40 C140,80 160,110 120,130 C80,150 40,110 35,155 C30,200 80,215 120,185 C140,170 160,130 180,90 C185,75 190,65 190,40 Z" fill="url(#hornGrad)" />
                    
                    <!-- Reflection Lines -->
                    <path d="M170,50 Q160,100 130,125" fill="none" stroke="rgba(255,255,255,0.15)" stroke-width="1" />
                    <path d="M180,60 Q170,110 140,135" fill="none" stroke="rgba(0,0,0,0.2)" stroke-width="0.5" />
                    
                    <!-- Horn Mouth -->
                    <ellipse cx="65" cy="180" rx="25" ry="30" fill="#2d1002" transform="rotate(35, 65, 180)" />
                    <path d="M42,170 C38,185 45,210 65,215" fill="none" stroke="#fbbf24" stroke-width="4" opacity="0.2" />
                    
                    <!-- Spilling Wealth -->
                    <rect class="wealth-item" x="55" y="175" width="20" height="10" rx="1.5" transform="rotate(25)" style="animation-delay: 0.1s" />
                    <rect class="wealth-item" x="35" y="190" width="22" height="12" rx="1.5" transform="rotate(-20)" style="animation-delay: 0.9s" />
                    
                    <circle class="wealth-item" cx="72" cy="195" r="6" style="animation-delay: 0.4s" />
                    <circle class="wealth-item" cx="48" cy="205" r="5" style="animation-delay: 1.5s" />
                    
                    <!-- Diamonds (V5) -->
                    <path class="diamond" d="M10,0 L15,5 L10,10 L5,5 Z" transform="translate(85, 170)" style="animation-delay: 0.3s" />
                    <path class="diamond" d="M10,0 L15,5 L10,10 L5,5 Z" transform="translate(45, 165)" style="animation-delay: 1.1s" />
                    
                    <!-- Symbols -->
                    <text class="currency-sym" x="30" y="155" style="animation-delay: 1.7s">$</text>
                    <text class="currency-sym" x="90" y="145" style="animation-delay: 2.5s">$</text>
                    <text class="currency-sym" x="105" y="195" style="animation-delay: 0.8s">₺</text>
                    <text class="currency-sym" x="65" y="215" style="animation-delay: 0.3s">₿</text>
                </svg>
            </div>
            <div class="title">PLUTUS</div>
            <div class="subtitle">CROWNED WEALTH...</div>
            <div class="loader"><div class="loader-bar"></div></div>
          </div>
        </body>
        </html>
        """
        self.web.setHtml(html)
        
        # Parçacıkları (dots) JavaScript ile oluştur
        js = """
        const container = document.getElementById('particle-container');
        for (let i = 0; i < 40; i++) {
            const p = document.createElement('div');
            p.className = 'particle';
            const size = Math.random() * 3 + 1;
            p.style.width = size + 'px';
            p.style.height = size + 'px';
            p.style.left = Math.random() * 100 + '%';
            p.style.top = Math.random() * 100 + '%';
            p.style.animationDuration = (Math.random() * 10 + 10) + 's';
            p.style.animationDelay = -(Math.random() * 20) + 's';
            container.appendChild(p);
        }
        """
        self.web.page().runJavaScript(js)

    def fade_out(self):
        self._fade_anim = QPropertyAnimation(self, b"windowOpacity")
        self._fade_anim.setDuration(1000)
        self._fade_anim.setStartValue(1.0)
        self._fade_anim.setEndValue(0.0)
        self._fade_anim.setEasingCurve(QEasingCurve.InOutQuad)
        self._fade_anim.finished.connect(self.close)
        self._fade_anim.finished.connect(self.animation_finished.emit)
        self._fade_anim.start()

# ══════════════════════════════════════════════════════════════════════════════
#  UYGULAMA BAŞLANGICI
# ══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import shutil
    from PyQt5.QtCore import QEventLoop

    app = QApplication(sys.argv)
    app.setApplicationName("Plutus Finance")

    # === 0) Premium Splash Screen (Crowned Wealth Animasyonu) ===
    splash = PremiumSplashScreen()
    splash.show()
    
    # Animasyon için bekleme (Yükleme süreci taklidi)
    _loop = QEventLoop()
    QTimer.singleShot(4000, _loop.quit)
    _loop.exec_()
    
    splash.fade_out()
    
    # Fade-out animasyonu bitene kadar bekle / Wait until fade-out animation finishes
    _fade_loop = QEventLoop()
    splash.animation_finished.connect(_fade_loop.quit)
    _fade_loop.exec_()

    # === 1) FinanceEngine başlat (DB tablolarını oluşturur) ===

    _engine = FinanceEngine() if FinanceEngine else None

    # === 2) Veri göçü: eski data.json → ilhan_data.json / Data migration: old data.json → ilhan_data.json ===
    old_data = os.path.join(APP_DIR, "data.json")
    new_data = os.path.join(USER_DATA_DIR, "ilhan_data.json")
    if os.path.exists(old_data) and not os.path.exists(new_data):
        shutil.copy2(old_data, new_data)

    # === 3) İlhan kullanıcısını otomatik oluştur (yoksa) / Automatically create 'ilhan' user (if not exists) ===
    if _engine:
        _engine.register_user("ilhan", "ilhan1903")   # Zaten varsa hata döner, görmezden gelinir

    while True:
        # === 4) Login Dialog ===
        if _engine:
            dlg = LoginDialog(_engine)
            if dlg.exec_() != QDialog.Accepted:
                sys.exit(0)   # Kullanıcı kapattı veya iptal etti
            globals()["CURRENT_USER"]    = dlg.result_username
            globals()["CURRENT_USER_ID"] = dlg.result_user_id
        else:
            # FinanceEngine yoksa, ilhan'ı varsayılan yap
            globals()["CURRENT_USER"]    = "ilhan"
            globals()["CURRENT_USER_ID"] = 1

        # === 5) Ana pencere ===
        win = FinanceApp()
        win.show()
        
        # Pencereler kapandığında (self.close()) app.exec_() biter.
        # Loop başa döner. sys.exit yapmıyoruz ki loop dönsün.
        app.exec_()