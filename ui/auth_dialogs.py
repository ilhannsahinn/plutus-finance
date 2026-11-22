# -*- coding: utf-8 -*-
"""
Layer 3 Authentication Dialogs & Premium Splash Screen (LoginDialog, LogoutDialog, PremiumSplashScreen).
Fixes:
- Async AuthWorker (zero SQLite blocking on GUI thread)
- sip.isdeleted guards on every QTimer callback (eliminates C++ use-after-free)
- Zero QGraphicsDropShadowEffect / QGraphicsOpacityEffect bloat
- Single intro chase execution (won't replay on minimize/restore)
- Fixed LogoutDialog Qt.Dialog centering (replaces Qt.Popup)
- Splash particle JS triggered cleanly on WebEngine loadFinished; skippable on click/key; uses QGuiApplication.primaryScreen()
"""
from PyQt5 import sip
from PyQt5.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QSequentialAnimationGroup, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QGuiApplication
from PyQt5.QtWebEngineWidgets import QWebEngineView
from PyQt5.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ui.theme import (
    ACCENT_CYAN,
    BG_CANVAS,
    DANGER_BTN_QSS,
    GHOST_BTN_QSS,
    INPUT_QSS,
    PRIMARY_BTN_QSS,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)
from ui.widgets import FramelessDialogBase
from ui.workers import AuthWorker


class LogoutDialog(FramelessDialogBase):
    """Centered frameless logout confirmation dialog (Qt.Dialog instead of Qt.Popup)."""

    def __init__(self, parent=None):
        super().__init__(parent=parent, width=390, height=250, fixed=True)
        self.body_layout.setContentsMargins(26, 24, 26, 24)
        self.body_layout.setSpacing(16)

        icon_lbl = QLabel("🚪")
        icon_lbl.setAlignment(Qt.AlignCenter)
        icon_lbl.setStyleSheet("font-size: 42px; color: white; background: transparent; border: none;")
        self.body_layout.addWidget(icon_lbl)

        title = QLabel("Hesaptan çıkış yapılsın mı?")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet(f"font-size: 16px; font-weight: 800; color: {TEXT_PRIMARY}; background: transparent; border: none;")
        self.body_layout.addWidget(title)

        btn_lay = QHBoxLayout()
        btn_lay.setSpacing(12)

        btn_no = QPushButton("HAYIR, KAL")
        btn_no.setFixedHeight(42)
        btn_no.setCursor(Qt.PointingHandCursor)
        btn_no.setStyleSheet(PRIMARY_BTN_QSS)
        btn_no.clicked.connect(self.reject)

        btn_yes = QPushButton("EVET, ÇIK")
        btn_yes.setFixedHeight(42)
        btn_yes.setCursor(Qt.PointingHandCursor)
        btn_yes.setStyleSheet(DANGER_BTN_QSS)
        btn_yes.clicked.connect(self.accept)

        btn_lay.addWidget(btn_no)
        btn_lay.addWidget(btn_yes)
        self.body_layout.addLayout(btn_lay)
        self.center_on_parent()


class LoginDialog(FramelessDialogBase):
    """Obsidian frameless login / registration screen with async AuthWorker and safe animation guards."""

    def __init__(self, engine, parent=None):
        super().__init__(parent=parent, width=420, height=500, fixed=True)
        self.engine = engine
        self.result_username = ""
        self.result_user_id = 0
        self._intro_played = False
        self._shake_anim = None

        self.setWindowTitle("Plutus — Giriş")
        self.setModal(True)
        self.body_layout.setContentsMargins(36, 18, 36, 28)
        self.body_layout.setSpacing(0)

        # Window controls row
        ctrl_row = QHBoxLayout()
        ctrl_row.addStretch()
        ctrl_qss = (
            "QPushButton { background: transparent; border: none; font-size: 15px; color: #94A3B8; border-radius: 6px; } "
            "QPushButton:hover { background: #18202C; color: #F8FAFC; }"
        )
        btn_min = QPushButton("−")
        btn_min.setFixedSize(30, 30)
        btn_min.setCursor(Qt.PointingHandCursor)
        btn_min.setStyleSheet(ctrl_qss)
        btn_min.clicked.connect(self.showMinimized)

        btn_close = QPushButton("✕")
        btn_close.setFixedSize(30, 30)
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setStyleSheet(ctrl_qss + " QPushButton:hover { background: #EF4444; color: white; }")
        btn_close.clicked.connect(self.reject)

        ctrl_row.addWidget(btn_min)
        ctrl_row.addWidget(btn_close)
        self.body_layout.addLayout(ctrl_row)

        # Branding Header
        self.logo = QLabel("👑")
        self.logo.setAlignment(Qt.AlignCenter)
        self.logo.setStyleSheet("font-size: 38px; background: transparent; border: none;")

        self.title_lbl = QLabel("PLUTUS")
        self.title_lbl.setAlignment(Qt.AlignCenter)
        self.title_lbl.setStyleSheet(
            f"color: {TEXT_PRIMARY}; font-size: 26px; font-weight: 800; letter-spacing: 5px; background: transparent; border: none;"
        )

        self.lbl_sub = QLabel("Akıllı Finansal Yönetim Terminali")
        self.lbl_sub.setAlignment(Qt.AlignCenter)
        self.lbl_sub.setStyleSheet(
            f"color: {TEXT_SECONDARY}; font-size: 11px; letter-spacing: 1px; background: transparent; border: none;"
        )

        self.body_layout.addWidget(self.logo)
        self.body_layout.addWidget(self.title_lbl)
        self.body_layout.addWidget(self.lbl_sub)
        self.body_layout.addSpacing(20)

        self.stack = QStackedWidget()
        self.stack.setStyleSheet("background: transparent;")
        self.stack.addWidget(self._build_login_panel())
        self.stack.addWidget(self._build_register_panel())
        self.body_layout.addWidget(self.stack, 1)

        # Center on active screen
        screen = QGuiApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            self.move(geo.center() - QPoint(self.width() // 2, self.height() // 2))

    def showEvent(self, event):
        super().showEvent(event)
        if not self._intro_played:
            self._intro_played = True
            self.setWindowOpacity(0.0)
            self._fade_anim = QPropertyAnimation(self, b"windowOpacity", self)
            self._fade_anim.setDuration(240)
            self._fade_anim.setEasingCurve(QEasingCurve.OutCubic)
            self._fade_anim.setStartValue(0.0)
            self._fade_anim.setEndValue(1.0)
            self._fade_anim.start()
            self.inp_user.setFocus()

    def _make_pass_row(self, inp: QLineEdit) -> QFrame:
        container = QFrame()
        container.setFixedHeight(44)
        container.setStyleSheet(
            f"QFrame {{ background: {BG_CANVAS}; border: 1px solid rgba(255,255,255,0.10); border-radius: 8px; }}"
        )
        h = QHBoxLayout(container)
        h.setContentsMargins(0, 0, 4, 0)
        h.setSpacing(0)

        inp.setStyleSheet(
            f"QLineEdit {{ background: transparent; color: {TEXT_PRIMARY}; border: none; padding: 10px 4px 10px 14px; font-size: 13px; }}"
        )
        inp.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        eye_btn = QPushButton("👁")
        eye_btn.setFixedSize(36, 36)
        eye_btn.setCursor(Qt.PointingHandCursor)
        eye_btn.setCheckable(True)
        eye_btn.setStyleSheet(
            "QPushButton { background: transparent; border: none; font-size: 14px; color: #64748B; } "
            "QPushButton:hover { color: #F8FAFC; }"
        )
        eye_btn.toggled.connect(
            lambda checked, f=inp, b=eye_btn: (
                f.setEchoMode(QLineEdit.Normal if checked else QLineEdit.Password),
                b.setText("🙈" if checked else "👁"),
            )
        )
        h.addWidget(inp, 1)
        h.addWidget(eye_btn)
        return container

    def _build_login_panel(self) -> QWidget:
        w = QWidget()
        w.setStyleSheet("background: transparent;")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        self.inp_user = QLineEdit()
        self.inp_user.setPlaceholderText("Kullanıcı Adı")
        self.inp_user.setStyleSheet(INPUT_QSS)
        self.inp_user.setFixedHeight(44)

        self.inp_pass = QLineEdit()
        self.inp_pass.setPlaceholderText("Şifre")
        self.inp_pass.setEchoMode(QLineEdit.Password)
        self.inp_pass.returnPressed.connect(self._do_login)
        pass_row = self._make_pass_row(self.inp_pass)

        self.lbl_login_err = QLabel("")
        self.lbl_login_err.setWordWrap(True)
        self.lbl_login_err.setAlignment(Qt.AlignCenter)
        self.lbl_login_err.setStyleSheet("color: #EF4444; font-size: 11px; font-weight: 600; background: transparent; border: none;")
        self.lbl_login_err.setVisible(False)

        self.btn_login = QPushButton("🔑  Giriş Yap")
        self.btn_login.setFixedHeight(44)
        self.btn_login.setCursor(Qt.PointingHandCursor)
        self.btn_login.setStyleSheet(PRIMARY_BTN_QSS)
        self.btn_login.clicked.connect(self._do_login)

        btn_to_reg = QPushButton("✨  Yeni Hesap Oluştur")
        btn_to_reg.setFixedHeight(38)
        btn_to_reg.setCursor(Qt.PointingHandCursor)
        btn_to_reg.setStyleSheet(GHOST_BTN_QSS)
        btn_to_reg.clicked.connect(lambda: self._switch(1))

        lay.addWidget(self.inp_user)
        lay.addWidget(pass_row)
        lay.addWidget(self.lbl_login_err)
        lay.addSpacing(4)
        lay.addWidget(self.btn_login)
        lay.addWidget(btn_to_reg)
        lay.addStretch()
        return w

    def _build_register_panel(self) -> QWidget:
        w = QWidget()
        w.setStyleSheet("background: transparent;")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        self.inp_reg_user = QLineEdit()
        self.inp_reg_user.setPlaceholderText("Kullanıcı Adı")
        self.inp_reg_user.setStyleSheet(INPUT_QSS)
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
        self.lbl_reg_msg.setStyleSheet("color: #EF4444; font-size: 11px; font-weight: 600; background: transparent; border: none;")
        self.lbl_reg_msg.setVisible(False)

        self.btn_register = QPushButton("✅  Hesap Oluştur")
        self.btn_register.setFixedHeight(44)
        self.btn_register.setCursor(Qt.PointingHandCursor)
        self.btn_register.setStyleSheet(PRIMARY_BTN_QSS)
        self.btn_register.clicked.connect(self._do_register)

        btn_back = QPushButton("← Giriş ekranına dön")
        btn_back.setFixedHeight(32)
        btn_back.setCursor(Qt.PointingHandCursor)
        btn_back.setStyleSheet("background: transparent; color: #94A3B8; border: none; font-size: 11px;")
        btn_back.clicked.connect(lambda: self._switch(0))

        lay.addWidget(self.inp_reg_user)
        lay.addWidget(pass_row1)
        lay.addWidget(pass_row2)
        lay.addWidget(self.lbl_reg_msg)
        lay.addWidget(self.btn_register)
        lay.addWidget(btn_back)
        lay.addStretch()
        return w

    def _switch(self, idx: int):
        if sip.isdeleted(self) or sip.isdeleted(self.stack):
            return
        self.lbl_login_err.setVisible(False)
        self.lbl_reg_msg.setVisible(False)
        subs = ["Akıllı Finansal Yönetim Terminali", "Yeni Hesap Oluştur"]
        self.lbl_sub.setText(subs[idx])
        self.stack.setCurrentIndex(idx)

    def _do_login(self):
        if self.worker_manager.has_running(AuthWorker):
            return
        u = self.inp_user.text().strip()
        p = self.inp_pass.text()
        if not u or not p:
            self._show_login_err("Kullanıcı adı veya şifre boş olamaz.")
            return
        self.btn_login.setEnabled(False)
        self.btn_login.setText("⏳ Doğrulanıyor...")
        w = AuthWorker(self.engine, "login", u, p, self)
        w.auth_result.connect(lambda act, ok, uid, msg, uname=u: self._on_auth_result(act, ok, uid, msg, uname))
        self.worker_manager.start(w)

    def _do_register(self):
        if self.worker_manager.has_running(AuthWorker):
            return
        u = self.inp_reg_user.text().strip()
        p = self.inp_reg_pass.text()
        p2 = self.inp_reg_pass2.text()
        if not u or not p:
            self._show_reg_msg("Kullanıcı adı ve şifre boş olamaz.", ok=False)
            return
        if p != p2:
            self._show_reg_msg("Şifreler eşleşmiyor!", ok=False)
            return
        self.btn_register.setEnabled(False)
        self.btn_register.setText("⏳ Oluşturuluyor...")
        w = AuthWorker(self.engine, "register", u, p, self)
        w.auth_result.connect(lambda act, ok, uid, msg, uname=u: self._on_auth_result(act, ok, uid, msg, uname))
        self.worker_manager.start(w)

    def _on_auth_result(self, action: str, ok: bool, uid, msg: str, username: str):
        if sip.isdeleted(self):
            return
        if action == "login":
            self.btn_login.setEnabled(True)
            self.btn_login.setText("🔑  Giriş Yap")
            if ok and uid is not None:
                self.result_username = username
                self.result_user_id = int(uid)
                self.accept()
            else:
                self._show_login_err(msg or "Kullanıcı adı veya şifre yanlış!")
                self.inp_pass.clear()
                self.inp_pass.setFocus()
        else:
            self.btn_register.setEnabled(True)
            self.btn_register.setText("✅  Hesap Oluştur")
            if ok:
                self._show_reg_msg(msg, ok=True)
                self.inp_user.setText(username)
                self.inp_pass.clear()
                QTimer.singleShot(1100, lambda: self._switch(0) if not sip.isdeleted(self) else None)
            else:
                self._show_reg_msg(msg, ok=False)

    def _show_login_err(self, msg: str):
        self.lbl_login_err.setText("⚠  " + msg)
        self.lbl_login_err.setVisible(True)
        self._shake()

    def _show_reg_msg(self, msg: str, ok: bool = False):
        clr = "#10B981" if ok else "#EF4444"
        self.lbl_reg_msg.setStyleSheet(f"color: {clr}; font-size: 11px; font-weight: 600; background: transparent; border: none;")
        self.lbl_reg_msg.setText(("✓  " if ok else "⚠  ") + msg)
        self.lbl_reg_msg.setVisible(True)
        if not ok:
            self._shake()

    def _shake(self):
        if self._shake_anim is not None:
            self._shake_anim.stop()
        orig = self.pos()
        anim = QPropertyAnimation(self, b"pos", self)
        anim.setDuration(260)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        dx = 7
        anim.setKeyValueAt(0.0, orig)
        anim.setKeyValueAt(0.2, orig + QPoint(-dx, 0))
        anim.setKeyValueAt(0.45, orig + QPoint(dx, 0))
        anim.setKeyValueAt(0.7, orig + QPoint(-dx // 2, 0))
        anim.setKeyValueAt(1.0, orig)
        self._shake_anim = anim
        anim.start()


class PremiumSplashScreen(QWidget):
    """Non-blocking, skippable Cornucopia splash screen with loadFinished particle sync."""
    animation_finished = pyqtSignal()

    def __init__(self, duration_ms: int = 2200):
        super().__init__()
        self._fading = False
        self._finished_emitted = False
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.resize(560, 460)

        screen = QGuiApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            self.move(geo.center() - QPoint(self.width() // 2, self.height() // 2))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.web = QWebEngineView()
        self.web.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.web.page().setBackgroundColor(Qt.transparent)
        layout.addWidget(self.web)

        html_doc = """
        <!DOCTYPE html>
        <html>
        <head><meta charset="utf-8"><style>
          body {
            background-color: transparent; margin: 0; overflow: hidden;
            display: flex; justify-content: center; align-items: center; height: 100vh;
            font-family: 'Segoe UI', sans-serif; user-select: none;
          }
          .main-container { position: relative; text-align: center; }
          .icon-container {
            position: relative; display: inline-block;
            animation: float 3.6s ease-in-out infinite; height: 290px; width: 260px;
          }
          .aura {
            position: absolute; top: 50%; left: 50%; width: 220px; height: 160px;
            background: radial-gradient(circle, rgba(251,191,36,0.28) 0%, transparent 70%);
            transform: translate(-50%, -50%); border-radius: 50%; z-index: -1; filter: blur(18px);
          }
          .crown {
            position: absolute; top: 24px; left: 152px; font-size: 32px;
            filter: drop-shadow(0 0 16px #FBBF24); z-index: 10;
          }
          .horn-svg { width: 100%; height: 100%; filter: drop-shadow(0 0 32px rgba(251,191,36,0.35)); display: block; }
          .wealth-item { fill: url(#wealthGrad); animation: wealth-fall 2.6s linear infinite; }
          .currency-sym { fill: #FBBF24; font-weight: bold; font-size: 16px; animation: wealth-fall 3.4s linear infinite; }
          @keyframes wealth-fall {
            0% { transform: translate(0, 0) rotate(0deg); opacity: 0; }
            15% { opacity: 1; }
            85% { opacity: 1; }
            100% { transform: translate(-36px, 130px) rotate(360deg); opacity: 0; }
          }
          .particles { position: absolute; width: 100%; height: 100%; top: 0; left: 0; z-index: -1; overflow: hidden; }
          .particle { position: absolute; background: #F8FAFC; border-radius: 50%; opacity: 0.2; animation: drift linear infinite; }
          @keyframes drift { from { transform: translateY(0); } to { transform: translateY(-100vh); } }
          @keyframes float { 0%, 100% { transform: translateY(0); } 50% { transform: translateY(-14px); } }
          .title {
            color: #F8FAFC; font-size: 42px; font-weight: 900; letter-spacing: 12px; margin-top: 12px;
            background: linear-gradient(90deg, #F8FAFC, #FBBF24, #F8FAFC); background-size: 200% auto;
            -webkit-background-clip: text; -webkit-text-fill-color: transparent;
            animation: shimmer 2.5s linear infinite;
          }
          @keyframes shimmer { to { background-position: 200% center; } }
          .subtitle { color: #94A3B8; font-size: 11px; letter-spacing: 4px; margin-top: 8px; }
          .loader { width: 180px; height: 2px; background: rgba(56,189,248,0.12); margin: 20px auto 0; border-radius: 1px; overflow: hidden; position: relative; }
          .loader-bar { position: absolute; left: -100%; width: 100%; height: 100%; background: linear-gradient(90deg, transparent, #38BDF8, transparent); animation: loading 1.8s infinite linear; }
          @keyframes loading { to { left: 100%; } }
        </style></head>
        <body>
          <div class="particles" id="particle-container"></div>
          <div class="main-container">
            <div class="icon-container">
              <div class="aura"></div>
              <div class="crown">👑</div>
              <svg class="horn-svg" viewBox="0 0 200 250">
                <defs>
                  <linearGradient id="hornGrad" x1="100%" y1="0%" x2="0%" y2="100%">
                    <stop offset="0%" style="stop-color:#FEF3C7" />
                    <stop offset="25%" style="stop-color:#FBBF24" />
                    <stop offset="65%" style="stop-color:#B45309" />
                    <stop offset="100%" style="stop-color:#451A03" />
                  </linearGradient>
                  <radialGradient id="wealthGrad" cx="50%" cy="50%" r="50%">
                    <stop offset="0%" style="stop-color:#FDE047" />
                    <stop offset="100%" style="stop-color:#92400E" />
                  </radialGradient>
                </defs>
                <path d="M190,40 C190,10 160,10 150,40 C140,80 160,110 120,130 C80,150 40,110 35,155 C30,200 80,215 120,185 C140,170 160,130 180,90 C185,75 190,65 190,40 Z" fill="url(#hornGrad)" />
                <ellipse cx="65" cy="180" rx="25" ry="30" fill="#2D1002" transform="rotate(35, 65, 180)" />
                <circle class="wealth-item" cx="72" cy="195" r="6" style="animation-delay:0.2s" />
                <circle class="wealth-item" cx="48" cy="205" r="5" style="animation-delay:1.0s" />
                <text class="currency-sym" x="30" y="155" style="animation-delay:0.4s">₺</text>
                <text class="currency-sym" x="90" y="145" style="animation-delay:1.1s">$</text>
              </svg>
            </div>
            <div class="title">PLUTUS</div>
            <div class="subtitle">CROWNED WEALTH</div>
            <div class="loader"><div class="loader-bar"></div></div>
          </div>
        </body>
        </html>
        """
        self.web.loadFinished.connect(self._inject_particles)
        self.web.setHtml(html_doc)

        self._auto_timer = QTimer(self)
        self._auto_timer.setSingleShot(True)
        self._auto_timer.timeout.connect(self.fade_out)
        self._auto_timer.start(duration_ms)

    def _inject_particles(self, ok: bool):
        if not ok or sip.isdeleted(self):
            return
        js = """
        const c = document.getElementById('particle-container');
        if (c && !c.dataset.ready) {
            c.dataset.ready = '1';
            for (let i = 0; i < 28; i++) {
                const p = document.createElement('div');
                p.className = 'particle';
                const size = Math.random() * 2.5 + 1;
                p.style.width = size + 'px'; p.style.height = size + 'px';
                p.style.left = Math.random() * 100 + '%'; p.style.top = Math.random() * 100 + '%';
                p.style.animationDuration = (Math.random() * 8 + 8) + 's';
                c.appendChild(p);
            }
        }
        """
        self.web.page().runJavaScript(js)

    def mousePressEvent(self, event):
        self.fade_out()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Escape, Qt.Key_Space, Qt.Key_Return):
            self.fade_out()

    def fade_out(self):
        if self._fading or sip.isdeleted(self):
            return
        self._fading = True
        self._auto_timer.stop()
        self._fade_anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade_anim.setDuration(420)
        self._fade_anim.setStartValue(self.windowOpacity())
        self._fade_anim.setEndValue(0.0)
        self._fade_anim.setEasingCurve(QEasingCurve.OutCubic)
        self._fade_anim.finished.connect(self._finish_splash)
        self._fade_anim.start()

    def _emit_finished_once(self):
        if not self._finished_emitted:
            self._finished_emitted = True
            self.animation_finished.emit()

    def _finish_splash(self):
        if not sip.isdeleted(self):
            self._emit_finished_once()
            self.close()

    def closeEvent(self, event):
        if hasattr(self, "_auto_timer"):
            self._auto_timer.stop()
        self._emit_finished_once()
        super().closeEvent(event)

