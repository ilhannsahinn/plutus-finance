# -*- coding: utf-8 -*-
"""
Layer 3 Bento Control Center Settings Page (ui/settings_page.py).
Implements Demo 1 ('Bento Kontrol Merkezi') accessed via the sidebar gear button (⚙) or Ctrl+,:
- Top Profile & System Status Hero Strip (@username, active session, Gemini AI status, backup/restore, password)
- 3x2 Bento Grid covering all 6 configurable subsystems + Dark / Light ('Karanlık / Aydınlık') color mode
- Strict Rule 1 & 2 compliance: all DB, AI test, zip archive, and cache/history tasks run on QThread workers
- Strict Rule 11 compliance: zero OS QMessageBox/QInputDialog chrome; custom frameless dialogs only
"""
from datetime import datetime
import hashlib
import os
import subprocess
import sys

from PyQt5 import sip
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ui.config import (
    USER_DATA_DIR,
    get_current_user,
    get_current_user_id,
    get_default_export_dir,
    get_gemini_api_key,
    get_user_settings,
    load_app_data,
    load_login_prefs,
    restore_hidden_profiles,
    save_gemini_api_key,
    save_login_prefs,
    update_user_settings,
)
from ui.portfolio_widgets import (
    MonogramAvatar,
    ObsidianToggleSwitch,
    VectorIconBadge,
    VectorIconButton,
)
from ui.theme import (
    MONO_FONT,
    SANS_FONT,
    apply_combo_view,
    build_ghost_btn_qss,
    build_input_qss,
    build_primary_btn_qss,
    build_scrollbar_qss,
    get_theme,
    is_light_mode,
)
from ui.widgets import FramelessDialogBase, PlutusConfirmDialog, PlutusInputDialog, PlutusMessageDialog
from ui.workers import (
    ApiKeyTestWorker,
    BackupRestoreWorker,
    CacheMaintenanceWorker,
    ChangePasswordWorker,
    GeminiModelsWorker,
    HistoryRepairWorker,
    WorkerManager,
)


def _format_bytes_tr(num_bytes: int) -> str:
    b = max(0, int(num_bytes or 0))
    if b < 1024:
        return f"{b} B"
    if b < 1024 * 1024:
        return f"{b / 1024.0:.0f} KB".replace(".", ",")
    return f"{b / (1024.0 * 1024.0):.1f} MB".replace(".", ",")


def _mask_api_key(key: str) -> str:
    k = (key or "").strip()
    if not k:
        return "Henüz API anahtarı girilmedi"
    if len(k) <= 10:
        return "•" * len(k)
    return f"{k[:6]}{'•' * 16}{k[-4:]}"


def _shorten_path(path: str, max_len: int = 32) -> str:
    p = (path or "").strip()
    if len(p) <= max_len:
        return p
    drive, tail = os.path.splitdrive(p)
    leaf = os.path.basename(p.rstrip("\\/")) or p[-14:]
    return f"{drive}\\...\\{leaf}" if drive else f".../{leaf}"


class SegmentedControl(QFrame):
    """Sleek theme-aware segmented pill bar emitting value_changed(value)."""

    value_changed = pyqtSignal(object)

    def __init__(self, options: list, initial_value=None, parent=None):
        super().__init__(parent)
        self._options = list(options)  # [(val, label), ...]
        self._value = initial_value if initial_value is not None else (options[0][0] if options else None)
        self._buttons: dict = {}
        self.setFixedHeight(28)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.setSpacing(2)

        for val, label in self._options:
            btn = QPushButton(str(label))
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFocusPolicy(Qt.TabFocus)
            btn.setFixedHeight(22)
            btn.clicked.connect(lambda _, v=val: self._on_clicked(v))
            self._buttons[val] = btn
            lay.addWidget(btn)

        self.apply_theme()

    def value(self):
        return self._value

    def set_value(self, val, emit_signal: bool = False):
        if val not in self._buttons or self._value == val:
            return
        self._value = val
        self.apply_theme()
        if emit_signal:
            self.value_changed.emit(val)

    def _on_clicked(self, val):
        if self._value == val:
            return
        self._value = val
        self.apply_theme()
        self.value_changed.emit(val)

    def apply_theme(self):
        t = get_theme()
        light = is_light_mode()
        self.setStyleSheet(
            f"QFrame {{ background: {t['bg_input']}; border: 1px solid {t['border_strong']}; border-radius: 8px; }}"
        )
        act_qss = (
            "QPushButton { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, "
            f"stop:0 {'rgba(2, 132, 199, 0.16)' if light else 'rgba(56, 189, 248, 0.24)'}, "
            f"stop:1 {'rgba(124, 58, 237, 0.16)' if light else 'rgba(139, 92, 246, 0.24)'}); "
            f"color: {t['text_primary']}; border: 1px solid {'rgba(2, 132, 199, 0.45)' if light else 'rgba(139, 92, 246, 0.46)'}; "
            f"border-radius: 6px; padding: 0 9px; font-size: 10.5px; font-weight: 800; font-family: {SANS_FONT}; }} "
            f"QPushButton:focus {{ border: 1.5px solid {t['accent_cyan']}; outline: none; }}"
        )
        idle_qss = (
            f"QPushButton {{ background: transparent; color: {t['text_muted']}; border: 1px solid transparent; border-radius: 6px; "
            f"padding: 0 9px; font-size: 10.5px; font-weight: 700; font-family: {SANS_FONT}; }} "
            f"QPushButton:hover {{ color: {t['text_primary']}; background: {t['bg_elevated']}; }} "
            f"QPushButton:focus {{ border: 1.5px solid {t['accent_cyan']}; outline: none; }}"
        )
        for v, btn in self._buttons.items():
            btn.setStyleSheet(act_qss if v == self._value else idle_qss)


class ChangePasswordDialog(FramelessDialogBase):
    """Rule 11 & Rule 2 compliant frameless PBKDF2-HMAC password update dialog."""

    def __init__(self, engine, user_id: int, username: str, parent=None):
        super().__init__(parent=parent, width=460, height=340, fixed=False)
        self.setMinimumWidth(460)
        self.engine = engine
        self.user_id = int(user_id or 0)
        t = get_theme()

        self.shell.setStyleSheet(
            f"QFrame#DialogShell {{ background-color: {t['bg_surface']}; "
            f"border: 1px solid {t['border_strong']}; border-top: 2px solid {t['accent_gold']}; border-radius: 14px; }}"
        )
        self.body_layout.setContentsMargins(0, 0, 0, 0)
        self.body_layout.setSpacing(0)

        top_w = QWidget(self.shell)
        top_w.setStyleSheet("background: transparent;")
        top_lay = QVBoxLayout(top_w)
        top_lay.setContentsMargins(22, 18, 22, 16)
        top_lay.setSpacing(10)

        hdr = QHBoxLayout()
        hdr.setSpacing(12)
        hdr.addWidget(
            VectorIconBadge(
                "lock", size=38, icon_color=t["accent_gold"],
                bg_color="rgba(251, 191, 36, 0.14)", border_color="rgba(251, 191, 36, 0.34)", radius=11, parent=top_w,
            )
        )
        h_col = QVBoxLayout()
        h_col.setSpacing(2)
        h_col.addWidget(
            QLabel(
                "Hesap Şifresini Güncelle",
                styleSheet=f"color: {t['text_primary']}; font-size: 15px; font-weight: 800; background: transparent; border: none;",
            )
        )
        h_col.addWidget(
            QLabel(
                f"@{username or 'kullanici'} • PBKDF2-HMAC yerel şifreleme",
                styleSheet=f"color: {t['text_muted']}; font-size: 11px; background: transparent; border: none;",
            )
        )
        hdr.addLayout(h_col, 1)
        top_lay.addLayout(hdr)

        self.inp_cur = self._add_pw_field(top_lay, "Mevcut Şifreniz", "Mevcut şifrenizi girin...")
        self.inp_new = self._add_pw_field(top_lay, "Yeni Şifre", "En az 4 karakter...")
        self.inp_rep = self._add_pw_field(top_lay, "Yeni Şifre (Tekrar)", "Yeni şifreyi tekrar girin...")
        self.inp_rep.returnPressed.connect(self._submit)

        self.lbl_err = QLabel("")
        self.lbl_err.setWordWrap(True)
        self.lbl_err.setVisible(False)
        self.lbl_err.setStyleSheet(f"color: {t['accent_crimson']}; font-size: 11.5px; font-weight: 600; background: transparent; border: none;")
        top_lay.addWidget(self.lbl_err)
        self.body_layout.addWidget(top_w, 1)

        footer = QFrame(self.shell)
        footer.setFixedHeight(56)
        footer.setStyleSheet(
            f"QFrame {{ background: {t['bg_footer']}; border: none; border-top: 1px solid {t['border_hairline']}; "
            "border-bottom-left-radius: 13px; border-bottom-right-radius: 13px; }"
        )
        f_lay = QHBoxLayout(footer)
        f_lay.setContentsMargins(20, 0, 20, 0)
        f_lay.setSpacing(8)
        f_lay.addStretch()

        self.btn_cancel = QPushButton("İptal")
        self.btn_cancel.setCursor(Qt.PointingHandCursor)
        self.btn_cancel.setFocusPolicy(Qt.TabFocus)
        self.btn_cancel.setFixedHeight(34)
        self.btn_cancel.setStyleSheet(build_ghost_btn_qss())
        self.btn_cancel.clicked.connect(self.reject)

        self.btn_save = QPushButton("Şifreyi Güncelle")
        self.btn_save.setCursor(Qt.PointingHandCursor)
        self.btn_save.setFocusPolicy(Qt.TabFocus)
        self.btn_save.setFixedHeight(34)
        self.btn_save.setStyleSheet(build_primary_btn_qss())
        self.btn_save.clicked.connect(self._submit)

        f_lay.addWidget(self.btn_cancel)
        f_lay.addWidget(self.btn_save)
        self.body_layout.addWidget(footer)
        self.adjustSize()
        self.center_on_parent()
        self.inp_cur.setFocus()

    def _add_pw_field(self, parent_lay: QVBoxLayout, label_text: str, placeholder: str) -> QLineEdit:
        t = get_theme()
        lbl = QLabel(label_text)
        lbl.setStyleSheet(f"color: {t['text_secondary']}; font-size: 11.5px; font-weight: 700; background: transparent; border: none;")
        parent_lay.addWidget(lbl)

        row = QHBoxLayout()
        row.setSpacing(6)
        inp = QLineEdit()
        inp.setPlaceholderText(placeholder)
        inp.setEchoMode(QLineEdit.Password)
        inp.setStyleSheet(build_input_qss())
        eye = VectorIconButton("eye", "Göster / Gizle", 34, t["text_secondary"], t["accent_cyan"], "rgba(56,189,248,0.14)", parent=self.shell)
        eye.setCheckable(True)
        eye.toggled.connect(
            lambda checked, field=inp, b=eye: (
                field.setEchoMode(QLineEdit.Normal if checked else QLineEdit.Password),
                b.set_icon_name("eye_off" if checked else "eye"),
            )
        )
        row.addWidget(inp, 1)
        row.addWidget(eye)
        parent_lay.addLayout(row)
        return inp

    def _show_err(self, text: str):
        self.lbl_err.setText(text)
        self.lbl_err.setVisible(True)
        self.adjustSize()

    def _submit(self):
        cur_pw = self.inp_cur.text()
        new_pw = self.inp_new.text()
        rep_pw = self.inp_rep.text()
        if not cur_pw:
            self._show_err("Lütfen mevcut şifrenizi girin.")
            return
        if len(new_pw.strip()) < 4:
            self._show_err("Yeni şifre en az 4 karakter olmalıdır.")
            return
        if new_pw != rep_pw:
            self._show_err("Yeni şifre ve şifre tekrarı birbiriyle eşleşmiyor.")
            return
        if self.worker_manager.has_running(ChangePasswordWorker):
            return

        self.lbl_err.setVisible(False)
        self.btn_save.setEnabled(False)
        self.btn_save.setText("Güncelleniyor...")
        w = ChangePasswordWorker(self.engine, self.user_id, cur_pw, new_pw, self)
        w.password_changed.connect(self._on_done)
        self.worker_manager.start(w)

    def _on_done(self, ok: bool, msg: str):
        self.btn_save.setEnabled(True)
        self.btn_save.setText("Şifreyi Güncelle")
        if ok:
            self.accept()
            PlutusMessageDialog.show_message(self.parentWidget(), "Şifre Güncellendi", msg, level="success")
        else:
            self._show_err(msg)


class ErrorLogViewerDialog(FramelessDialogBase):
    """Frameless diagnostic viewer for app_data/finance_errors.log (Rule 11)."""

    def __init__(self, engine, parent=None):
        super().__init__(parent=parent, width=740, height=480, fixed=False)
        self.engine = engine
        t = get_theme()
        self.shell.setStyleSheet(
            f"QFrame#DialogShell {{ background-color: {t['bg_surface']}; "
            f"border: 1px solid {t['border_strong']}; border-top: 2px solid #FB7185; border-radius: 14px; }}"
        )
        self.body_layout.addLayout(
            self._build_header("Hata Günlüğü (finance_errors.log)", accent="#FB7185", subtitle="Son 200 tanılama kaydı")
        )

        self.txt = QTextEdit(self.shell)
        self.txt.setReadOnly(True)
        self.txt.setStyleSheet(
            f"QTextEdit {{ background: {t['bg_input']}; color: {t['text_primary']}; border: 1px solid {t['border_strong']}; "
            f"border-radius: 8px; padding: 10px; font-family: {MONO_FONT}; font-size: 11.5px; }} "
            f"{build_scrollbar_qss()}"
        )
        self.txt.setPlainText(self.engine.read_error_log_tail(200) if self.engine else "Motor hazır değil.")
        self.body_layout.addWidget(self.txt, 1)

        foot = QHBoxLayout()
        foot.setSpacing(8)
        btn_clear = QPushButton("Günlüğü Temizle")
        btn_clear.setCursor(Qt.PointingHandCursor)
        btn_clear.setFixedHeight(34)
        btn_clear.setStyleSheet(build_ghost_btn_qss())
        btn_clear.clicked.connect(self._clear_log)

        btn_copy = QPushButton("Panoya Kopyala")
        btn_copy.setCursor(Qt.PointingHandCursor)
        btn_copy.setFixedHeight(34)
        btn_copy.setStyleSheet(build_ghost_btn_qss())
        btn_copy.clicked.connect(lambda: QApplication.clipboard().setText(self.txt.toPlainText()))

        btn_ok = QPushButton("Kapat")
        btn_ok.setCursor(Qt.PointingHandCursor)
        btn_ok.setFixedHeight(34)
        btn_ok.setStyleSheet(build_primary_btn_qss())
        btn_ok.clicked.connect(self.accept)

        foot.addWidget(btn_clear)
        foot.addWidget(btn_copy)
        foot.addStretch()
        foot.addWidget(btn_ok)
        self.body_layout.addLayout(foot)
        self.center_on_parent()

    def _clear_log(self):
        if not self.engine:
            return
        if PlutusConfirmDialog.ask(
            self, "Günlüğü Temizle", "Hata günlüğü (finance_errors.log) içeriğini sıfırlamak istiyor musunuz?",
            confirm_text="TEMİZLE", danger=True,
        ):
            self.engine.clear_error_log()
            self.txt.setPlainText("Hata günlüğü temiz (0 kayıt).")


class SettingsPage(QWidget):
    """
    Demo 1 'Bento Kontrol Merkezi' Settings Hub with live Dark/Light Color Mode switcher.
    """

    theme_changed = pyqtSignal(str)          # "dark" | "light"
    currency_changed = pyqtSignal(str)       # "TRY" | "USD" | "GOLD"
    sort_changed = pyqtSignal(str)
    row_density_changed = pyqtSignal(str)    # "standard" | "compact"
    live_auto_changed = pyqtSignal(bool)
    live_flash_changed = pyqtSignal(bool)
    poll_interval_changed = pyqtSignal(int)
    ai_bubble_toggled = pyqtSignal(bool)
    idle_lock_changed = pyqtSignal(int)
    portfolio_restored = pyqtSignal()
    history_repaired = pyqtSignal(list)

    def __init__(self, engine, worker_manager: WorkerManager, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.worker_manager = worker_manager
        self._bento_cards: list = []
        self._card_titles: list = []
        self._card_subs: list = []
        self._row_frames: list = []
        self._row_labels: list = []
        self._row_hints: list = []
        self._small_btns: list = []
        self._accent_btns: list = []
        self._link_buttons: list = []
        self._mock_boxes: list = []
        self._seg_controls: list = []
        self._switches: list = []
        self._user_data_bytes: int = 0
        self._cache_bytes: int = 0
        self._loaded_models_key_hash: str = ""
        self._available_ai_models: list = []

        self._build_ui()
        self.refresh_from_disk()
        self.apply_theme()

    # ── UI Construction ──

    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.scroll = QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.inner = QWidget()
        root = QVBoxLayout(self.inner)
        root.setContentsMargins(24, 18, 24, 14)
        root.setSpacing(14)

        # ── Top Hero Profile & System Status Strip ──
        self.hero_strip = QFrame()
        self.hero_strip.setObjectName("SettingsHero")
        hs_lay = QHBoxLayout(self.hero_strip)
        hs_lay.setContentsMargins(20, 14, 20, 14)
        hs_lay.setSpacing(14)

        uname = get_current_user() or "kullanici"
        self.avatar = MonogramAvatar(uname[:2].upper(), size=44, parent=self.hero_strip)
        hs_lay.addWidget(self.avatar)

        prof_col = QVBoxLayout()
        prof_col.setSpacing(3)
        top_badges = QHBoxLayout()
        top_badges.setSpacing(8)
        self.lbl_username = QLabel(f"@{uname}")
        self.lbl_session_badge = QLabel("Aktif Oturum")
        self.lbl_ai_badge = QLabel("AI Anahtarı Yok")
        top_badges.addWidget(self.lbl_username)
        top_badges.addWidget(self.lbl_session_badge)
        top_badges.addWidget(self.lbl_ai_badge)
        top_badges.addStretch()

        self.lbl_hero_meta = QLabel("Portföy istatistikleri hesaplanıyor...")
        prof_col.addLayout(top_badges)
        prof_col.addWidget(self.lbl_hero_meta)
        hs_lay.addLayout(prof_col, 1)

        self.btn_hero_pw = self._make_small_btn("Şifre Değiştir")
        self.btn_hero_pw.clicked.connect(self._open_change_password)

        self.btn_hero_restore = self._make_small_btn("Yedekten Geri Yükle")
        self.btn_hero_restore.clicked.connect(self._prompt_restore_backup)

        self.btn_hero_backup = QPushButton("Tam Yedek Al (.zip)")
        self.btn_hero_backup.setCursor(Qt.PointingHandCursor)
        self.btn_hero_backup.setFocusPolicy(Qt.TabFocus)
        self.btn_hero_backup.setFixedHeight(34)
        self.btn_hero_backup.clicked.connect(self._prompt_create_backup)

        hs_lay.addWidget(self.btn_hero_pw)
        hs_lay.addWidget(self.btn_hero_restore)
        hs_lay.addWidget(self.btn_hero_backup)
        root.addWidget(self.hero_strip)

        # ── 3x2 Bento Settings Grid ──
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(14)
        for c in range(3):
            grid.setColumnStretch(c, 1)
        grid.setRowStretch(0, 1)
        grid.setRowStretch(1, 1)

        grid.addWidget(self._build_card_ai(), 0, 0)
        grid.addWidget(self._build_card_live(), 0, 1)
        grid.addWidget(self._build_card_appearance(), 0, 2)
        grid.addWidget(self._build_card_security(), 1, 0)
        grid.addWidget(self._build_card_reporting(), 1, 1)
        grid.addWidget(self._build_card_maintenance(), 1, 2)

        root.addLayout(grid, 1)
        self.scroll.setWidget(self.inner)
        outer.addWidget(self.scroll, 1)

    # ── Card Builders ──

    def _create_bento_shell(self, icon_name: str, icon_clr: str, icon_bg: str, icon_bd: str, title: str, subtitle: str, right_widget: QWidget = None) -> tuple:
        card = QFrame()
        card.setObjectName("SettingsBento")
        card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._bento_cards.append(card)

        lay = QVBoxLayout(card)
        lay.setContentsMargins(17, 15, 17, 14)
        lay.setSpacing(6)

        hdr = QHBoxLayout()
        hdr.setSpacing(10)
        hdr.addWidget(
            VectorIconBadge(icon_name, size=32, icon_color=icon_clr, bg_color=icon_bg, border_color=icon_bd, radius=9, parent=card)
        )
        t_col = QVBoxLayout()
        t_col.setSpacing(1)
        lt = QLabel(title)
        ls = QLabel(subtitle)
        self._card_titles.append(lt)
        self._card_subs.append(ls)
        t_col.addWidget(lt)
        t_col.addWidget(ls)
        hdr.addLayout(t_col, 1)
        if right_widget is not None:
            hdr.addWidget(right_widget, 0, Qt.AlignVCenter)
        lay.addLayout(hdr)
        lay.addSpacing(2)
        return card, lay

    def _add_setting_row(self, card_lay: QVBoxLayout, title: str, hint: str, control: QWidget, is_last: bool = False) -> QLabel:
        row = QFrame()
        row.setProperty("is_last", bool(is_last))
        self._row_frames.append(row)
        rl = QHBoxLayout(row)
        rl.setContentsMargins(0, 6, 0, 0 if is_last else 6)
        rl.setSpacing(10)

        t_col = QVBoxLayout()
        t_col.setSpacing(1)
        lbl = QLabel(title)
        sub = QLabel(hint)
        self._row_labels.append(lbl)
        self._row_hints.append(sub)
        t_col.addWidget(lbl)
        t_col.addWidget(sub)
        rl.addLayout(t_col, 1)
        rl.addWidget(control, 0, Qt.AlignVCenter)
        card_lay.addWidget(row)
        return sub

    def _make_small_btn(self, text: str, accent: bool = False) -> QPushButton:
        b = QPushButton(text)
        b.setCursor(Qt.PointingHandCursor)
        b.setFocusPolicy(Qt.TabFocus)
        b.setFixedHeight(28)
        if accent:
            self._accent_btns.append(b)
        else:
            self._small_btns.append(b)
        return b

    def _build_card_ai(self) -> QFrame:
        self.btn_test_ai = QPushButton("Test Et")
        self.btn_test_ai.setCursor(Qt.PointingHandCursor)
        self.btn_test_ai.setFocusPolicy(Qt.TabFocus)
        self.btn_test_ai.setFixedHeight(24)
        self.btn_test_ai.setMinimumWidth(108)
        self.btn_test_ai.clicked.connect(self._test_api_key)

        card, lay = self._create_bento_shell(
            "ai", "#C4B5FD", "rgba(139, 92, 246, 0.16)", "rgba(167, 139, 250, 0.35)",
            "Plutus AI & Gemini", "API anahtarı, model ve analiz üslubu",
            right_widget=self.btn_test_ai,
        )

        lbl_k = QLabel("Gemini API Anahtarı")
        self._row_hints.append(lbl_k)
        lay.addWidget(lbl_k)

        key_box = QFrame()
        key_box.setFixedHeight(32)
        self._mock_boxes.append(key_box)
        kb_lay = QHBoxLayout(key_box)
        kb_lay.setContentsMargins(10, 0, 8, 0)
        kb_lay.setSpacing(6)
        self.lbl_masked_key = QLabel("Henüz API anahtarı girilmedi")
        btn_chg_k = QPushButton("Değiştir")
        btn_chg_k.setCursor(Qt.PointingHandCursor)
        btn_chg_k.setFocusPolicy(Qt.TabFocus)
        self._link_buttons.append(btn_chg_k)
        btn_chg_k.clicked.connect(self._edit_api_key)
        kb_lay.addWidget(self.lbl_masked_key, 1)
        kb_lay.addWidget(btn_chg_k)
        lay.addWidget(key_box)

        model_ctrl = QWidget()
        model_ctrl.setStyleSheet("background: transparent;")
        mc_lay = QHBoxLayout(model_ctrl)
        mc_lay.setContentsMargins(0, 0, 0, 0)
        mc_lay.setSpacing(6)

        self.combo_ai_model = QComboBox(model_ctrl)
        self.combo_ai_model.setFixedHeight(28)
        self.combo_ai_model.setMinimumWidth(168)
        self.combo_ai_model.setMaximumWidth(215)
        self.combo_ai_model.setFocusPolicy(Qt.TabFocus)
        self.combo_ai_model.addItem("Otomatik (En Yeni)", "auto")
        apply_combo_view(self.combo_ai_model)
        self.combo_ai_model.currentIndexChanged.connect(self._on_ai_model_changed)

        self.btn_refresh_models = VectorIconButton(
            "refresh",
            "Mevcut Gemini modellerini yenile",
            28,
            "#94A3B8",
            "#38BDF8",
            "rgba(56, 189, 248, 0.14)",
            border_color="rgba(255, 255, 255, 0.10)",
            parent=model_ctrl,
        )
        self.btn_refresh_models.clicked.connect(lambda: self._refresh_ai_models(force=True))

        mc_lay.addWidget(self.combo_ai_model)
        mc_lay.addWidget(self.btn_refresh_models)
        self._add_setting_row(lay, "Tercih Edilen Model", "Otomatik en yeni veya canlı liste", model_ctrl)

        self.seg_ai_persp = SegmentedControl(
            [("balanced", "Dengeli"), ("dividend", "Temettü"), ("technical", "Teknik")], "balanced"
        )
        self._seg_controls.append(self.seg_ai_persp)
        self.seg_ai_persp.value_changed.connect(lambda v: update_user_settings({"ai_perspective": v}))
        self._add_setting_row(lay, "Analiz Perspektifi", "AI rapor yorum odağı", self.seg_ai_persp)

        self.sw_ai_bubble = ObsidianToggleSwitch(True)
        self._switches.append(self.sw_ai_bubble)
        self.sw_ai_bubble.toggled.connect(self._on_ai_bubble_toggled)
        self._add_setting_row(lay, "Yüzen AI Sohbet Balonu", "Sağ alt hızlı asistan butonu", self.sw_ai_bubble, is_last=True)

        lay.addStretch(1)
        return card

    def _build_card_live(self) -> QFrame:
        card, lay = self._create_bento_shell(
            "activity", "#34D399", "rgba(16, 185, 129, 0.15)", "rgba(16, 185, 129, 0.34)",
            "Canlı Veri & Grafik", "WebSocket akışı ve grafik varsayılanları",
        )

        self.sw_live_auto = ObsidianToggleSwitch(True)
        self._switches.append(self.sw_live_auto)
        self.sw_live_auto.toggled.connect(self._on_live_auto_toggled)
        self._add_setting_row(lay, "Otomatik Canlı Fiyat Akışı", "Açılışta WebSocket anlık veri", self.sw_live_auto)

        self.sw_live_flash = ObsidianToggleSwitch(True)
        self._switches.append(self.sw_live_flash)
        self.sw_live_flash.toggled.connect(self._on_live_flash_toggled)
        self._add_setting_row(lay, "Fiyat Değişim Flash Efekti", "Yeşil / kırmızı anlık satır vurgusu", self.sw_live_flash)

        self.seg_poll = SegmentedControl([(15, "15sn"), (30, "30sn"), (60, "60sn")], 30)
        self._seg_controls.append(self.seg_poll)
        self.seg_poll.value_changed.connect(self._on_poll_changed)
        self._add_setting_row(lay, "Yedek Yenileme Sıklığı", "WS kesilirse otomatik sorgu", self.seg_poll)

        self.seg_chart_period = SegmentedControl(
            [("1mo", "1A"), ("3mo", "3A"), ("6mo", "6A"), ("1y", "1Y")], "1y"
        )
        self._seg_controls.append(self.seg_chart_period)
        self.seg_chart_period.value_changed.connect(lambda v: update_user_settings({"default_chart_period": v}))
        self._add_setting_row(lay, "Varsayılan Grafik Periyodu", "Teknik analiz açılış görünümü", self.seg_chart_period, is_last=True)

        lay.addStretch(1)
        return card

    def _build_card_appearance(self) -> QFrame:
        card, lay = self._create_bento_shell(
            "portfolio", "#38BDF8", "rgba(56, 189, 248, 0.15)", "rgba(56, 189, 248, 0.34)",
            "Görünüm & Portföy", "Renk modu, baz birim, sıralama ve yoğunluk",
        )

        self.seg_theme = SegmentedControl([("dark", "Karanlık"), ("light", "Aydınlık")], "dark")
        self._seg_controls.append(self.seg_theme)
        self.seg_theme.value_changed.connect(self._on_theme_changed)
        self._add_setting_row(lay, "Renk Modu", "Karanlık (Obsidian) veya Aydınlık tema", self.seg_theme)

        self.seg_currency = SegmentedControl([("TRY", "TRY"), ("USD", "USD"), ("GOLD", "ALTIN")], "TRY")
        self._seg_controls.append(self.seg_currency)
        self.seg_currency.value_changed.connect(self._on_currency_changed)
        self._add_setting_row(lay, "Açılış Baz Para Birimi", "Varsayılan portföy birimi", self.seg_currency)

        self.combo_sort = QComboBox()
        self.combo_sort.setFixedHeight(28)
        self.combo_sort.setFixedWidth(138)
        self.combo_sort.addItem("Portföy Payı", "weight_desc")
        self.combo_sort.addItem("Kâr/Zarar (TL)", "pl_desc")
        self.combo_sort.addItem("Kâr/Zarar (%)", "pl_pct_desc")
        self.combo_sort.addItem("Günlük (%)", "daily_desc")
        self.combo_sort.addItem("Alfabetik", "alpha_asc")
        apply_combo_view(self.combo_sort)
        self.combo_sort.currentIndexChanged.connect(self._on_sort_combo_changed)
        self._add_setting_row(lay, "Varsayılan Sıralama", "Portföy listesi dizilimi", self.combo_sort)

        self.seg_density = SegmentedControl([("standard", "Standart"), ("compact", "Kompakt")], "standard")
        self._seg_controls.append(self.seg_density)
        self.seg_density.value_changed.connect(self._on_density_changed)
        self._add_setting_row(lay, "Tablo Satır Yoğunluğu", "Çok hisseli portföyler için kompakt mod", self.seg_density)

        self.sw_privacy_start = ObsidianToggleSwitch(False)
        self._switches.append(self.sw_privacy_start)
        self.sw_privacy_start.toggled.connect(lambda v: update_user_settings({"start_in_privacy_mode": bool(v)}))
        self._add_setting_row(lay, "Gizlilik Moduyla Başlat (•••)", "Açılışta tutarları otomatik maskele", self.sw_privacy_start, is_last=True)

        lay.addStretch(1)
        return card

    def _build_card_security(self) -> QFrame:
        card, lay = self._create_bento_shell(
            "lock", "#FBBF24", "rgba(251, 191, 36, 0.15)", "rgba(251, 191, 36, 0.34)",
            "Hesap & Güvenlik", "Şifre yönetimi ve giriş tercihleri",
        )

        self.sw_remember = ObsidianToggleSwitch(True)
        self._switches.append(self.sw_remember)
        self.sw_remember.toggled.connect(self._on_remember_toggled)
        self._add_setting_row(lay, "Son Kullanıcıyı Hatırla", "Giriş ekranında son profili doldur", self.sw_remember)

        self.seg_idle_lock = SegmentedControl([(0, "Kapalı"), (15, "15 dk"), (30, "30 dk")], 0)
        self._seg_controls.append(self.seg_idle_lock)
        self.seg_idle_lock.value_changed.connect(self._on_idle_lock_changed)
        self._add_setting_row(lay, "Hareketsizlik Kilidi", "Belirli süre işlem yoksa oturumu kilitle", self.seg_idle_lock)

        self.btn_reset_hidden = self._make_small_btn("Sıfırla")
        self.btn_reset_hidden.clicked.connect(self._reset_hidden_profiles)
        self.lbl_hidden_hint = self._add_setting_row(
            lay, "Gizlenen Giriş Profilleri", "Giriş ekranından gizlenen hesaplar", self.btn_reset_hidden
        )

        btn_pw = self._make_small_btn("Değiştir →", accent=True)
        btn_pw.clicked.connect(self._open_change_password)
        self._add_setting_row(lay, "Hesap Şifresini Güncelle", "PBKDF2-HMAC yerel şifreleme", btn_pw, is_last=True)

        lay.addStretch(1)
        return card

    def _build_card_reporting(self) -> QFrame:
        card, lay = self._create_bento_shell(
            "document", "#818CF8", "rgba(99, 102, 241, 0.16)", "rgba(129, 140, 248, 0.35)",
            "PDF & Excel Raporlama", "Dışa aktarım klasörü ve rapor başlığı",
        )

        lbl_rt = QLabel("Özel Rapor Başlığı")
        self._row_hints.append(lbl_rt)
        lay.addWidget(lbl_rt)

        title_box = QFrame()
        title_box.setFixedHeight(32)
        self._mock_boxes.append(title_box)
        tb_lay = QHBoxLayout(title_box)
        tb_lay.setContentsMargins(10, 0, 8, 0)
        tb_lay.setSpacing(6)
        self.lbl_report_title = QLabel("Plutus Portföy Raporu (Varsayılan)")
        btn_ed_t = QPushButton("Düzenle")
        btn_ed_t.setCursor(Qt.PointingHandCursor)
        btn_ed_t.setFocusPolicy(Qt.TabFocus)
        self._link_buttons.append(btn_ed_t)
        btn_ed_t.clicked.connect(self._edit_report_title)
        tb_lay.addWidget(self.lbl_report_title, 1)
        tb_lay.addWidget(btn_ed_t)
        lay.addWidget(title_box)

        btn_dir = self._make_small_btn("Klasör Seç")
        btn_dir.clicked.connect(self._pick_export_dir)
        self.lbl_export_dir = self._add_setting_row(
            lay, "Varsayılan Kayıt Konumu", _shorten_path(get_default_export_dir()), btn_dir
        )

        self.sw_auto_open = ObsidianToggleSwitch(True)
        self._switches.append(self.sw_auto_open)
        self.sw_auto_open.toggled.connect(lambda v: update_user_settings({"auto_open_exports": bool(v)}))
        self._add_setting_row(
            lay, "Oluşturulduğunda Otomatik Aç", "PDF / Excel bittiğinde dosyayı başlat", self.sw_auto_open, is_last=True
        )

        lay.addStretch(1)
        return card

    def _build_card_maintenance(self) -> QFrame:
        card, lay = self._create_bento_shell(
            "database", "#FB7185", "rgba(244, 63, 94, 0.14)", "rgba(251, 113, 133, 0.32)",
            "Veri, Yedekleme & Bakım", "Cache temizliği, geçmiş onarımı ve loglar",
        )

        self.btn_clear_cache = self._make_small_btn("Temizle")
        self.btn_clear_cache.clicked.connect(self._clear_cache)
        self.lbl_cache_hint = self._add_setting_row(
            lay, "Haber & Grafik Önbelleği", "news_cache.json + temp HTML", self.btn_clear_cache
        )

        self.btn_repair_hist = self._make_small_btn("Şimdi Onar", accent=True)
        self.btn_repair_hist.clicked.connect(self._repair_history)
        self._add_setting_row(
            lay, "Performans Geçmişini Onar", "Eksik günleri son 30 güne göre tamamla", self.btn_repair_hist
        )

        btn_log = self._make_small_btn("Görüntüle")
        btn_log.clicked.connect(self._view_error_log)
        self._add_setting_row(lay, "Hata Günlüğü (finance_errors.log)", "Tanılama kayıtlarını incele", btn_log)

        btn_open_dir = self._make_small_btn("Klasörü Aç ↗")
        btn_open_dir.clicked.connect(self._open_user_data_folder)
        self._add_setting_row(lay, "Veri Klasörünü Aç", "Yerel user_data dizinine git", btn_open_dir, is_last=True)

        lay.addStretch(1)
        return card

    # ── Data Sync & Theme Application ──

    def refresh_from_disk(self):
        """Syncs all controls, badges, and storage metrics with current user settings."""
        cfg = get_user_settings()
        prefs = load_login_prefs()
        app_doc = load_app_data()
        uname = get_current_user() or "kullanici"

        self.lbl_username.setText(f"@{uname}")
        api_key = get_gemini_api_key()
        self.lbl_masked_key.setText(_mask_api_key(api_key))
        self._update_ai_status_badge(bool(api_key))

        self._set_combo_ai_model_value(cfg.get("ai_model_tier", "auto"))
        if api_key:
            self._refresh_ai_models(force=False)
        self.seg_ai_persp.set_value(cfg.get("ai_perspective", "balanced"), emit_signal=False)
        self.sw_ai_bubble.setChecked(bool(cfg.get("show_ai_bubble", True)), emit_signal=False)

        self.sw_live_auto.setChecked(bool(cfg.get("live_auto_start", True)), emit_signal=False)
        self.sw_live_flash.setChecked(bool(cfg.get("live_flash_enabled", True)), emit_signal=False)
        self.seg_poll.set_value(int(cfg.get("fallback_poll_sec", 30)), emit_signal=False)
        self.seg_chart_period.set_value(cfg.get("default_chart_period", "1y"), emit_signal=False)

        self.seg_theme.set_value(cfg.get("theme_mode", "dark"), emit_signal=False)
        self.seg_currency.set_value(cfg.get("default_currency", "TRY"), emit_signal=False)

        self.combo_sort.blockSignals(True)
        s_idx = self.combo_sort.findData(cfg.get("default_sort", "weight_desc"))
        self.combo_sort.setCurrentIndex(max(0, s_idx))
        self.combo_sort.blockSignals(False)

        self.seg_density.set_value(cfg.get("row_density", "standard"), emit_signal=False)
        self.sw_privacy_start.setChecked(bool(cfg.get("start_in_privacy_mode", False)), emit_signal=False)

        self.sw_remember.setChecked(bool(prefs.get("remember_me", True)), emit_signal=False)
        self.seg_idle_lock.set_value(int(cfg.get("idle_lock_minutes", 0)), emit_signal=False)

        hidden_cnt = len(prefs.get("hidden_profiles") or [])
        self.lbl_hidden_hint.setText(
            f"{hidden_cnt} gizli profil bulunuyor" if hidden_cnt else "Gizlenmiş profil yok"
        )
        self.btn_reset_hidden.setEnabled(hidden_cnt > 0)

        r_title = cfg.get("report_title", "").strip()
        self.lbl_report_title.setText(r_title if r_title else "Plutus Portföy Raporu (Varsayılan)")
        exp_dir = get_default_export_dir()
        self.lbl_export_dir.setText(_shorten_path(exp_dir))
        self.lbl_export_dir.setToolTip(exp_dir)
        self.sw_auto_open.setChecked(bool(cfg.get("auto_open_exports", True)), emit_signal=False)

        s_cnt = len(app_doc.get("portfolio") or {})
        a_cnt = len([k for k, v in (app_doc.get("assets") or {}).items() if v])
        self._update_hero_meta(s_cnt, a_cnt, self._user_data_bytes)
        self._request_storage_stats()

    def _update_hero_meta(self, stock_cnt: int, asset_cnt: int, data_bytes: int):
        sz = _format_bytes_tr(data_bytes) if data_bytes > 0 else "—"
        self.lbl_hero_meta.setText(
            f"{stock_cnt} Hisse Pozisyonu  •  {asset_cnt} Döviz/Maden Varlığı  •  Yerel Veri Boyutu: {sz}"
        )

    def _update_ai_status_badge(self, has_key: bool, model_label: str = ""):
        t = get_theme()
        if has_key:
            txt = f"Gemini AI Bağlı ✓ ({model_label})" if model_label else "Gemini AI Hazır ✓"
            self.lbl_ai_badge.setText(txt)
            self.lbl_ai_badge.setStyleSheet(
                f"color: {t['accent_violet']}; background: rgba(139, 92, 246, 0.16); "
                "border: 1px solid rgba(139, 92, 246, 0.35); border-radius: 6px; padding: 2px 8px; "
                "font-size: 10px; font-weight: 800;"
            )
        else:
            self.lbl_ai_badge.setText("AI Anahtarı Girilmedi")
            self.lbl_ai_badge.setStyleSheet(
                f"color: {t['text_muted']}; background: {t['ghost_bg']}; "
                f"border: 1px solid {t['border_strong']}; border-radius: 6px; padding: 2px 8px; "
                "font-size: 10px; font-weight: 700;"
            )

    def apply_theme(self):
        t = get_theme()
        light = is_light_mode()
        self.setStyleSheet(f"background: {t['bg_canvas']};")
        self.scroll.setStyleSheet(f"QScrollArea {{ border: none; background: {t['bg_canvas']}; }} {build_scrollbar_qss()}")
        self.inner.setStyleSheet(f"background: {t['bg_canvas']};")

        self.hero_strip.setStyleSheet(
            f"QFrame#SettingsHero {{ "
            f"background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {t['bg_card_top']}, stop:1 {t['bg_card_bot']}); "
            f"border: 1px solid {t['border_hairline']}; border-top: 1px solid {t['border_top_glow']}; "
            f"border-left: 3px solid {t['accent_cyan']}; border-radius: 12px; }}"
        )
        self.lbl_username.setStyleSheet(
            f"color: {t['text_primary']}; font-size: 16px; font-weight: 800; font-family: {SANS_FONT}; background: transparent; border: none;"
        )
        self.lbl_session_badge.setStyleSheet(
            f"color: {t['accent_emerald']}; background: rgba(16, 185, 129, 0.14); "
            "border-radius: 6px; padding: 2px 8px; font-size: 10px; font-weight: 800; border: none;"
        )
        self.lbl_hero_meta.setStyleSheet(
            f"color: {t['text_secondary']}; font-size: 11.5px; font-weight: 600; background: transparent; border: none;"
        )
        self._update_ai_status_badge(bool(get_gemini_api_key()))

        self.btn_hero_backup.setStyleSheet(
            "QPushButton { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0EA5E9, stop:1 #7C3AED); "
            "color: #FFFFFF; border: 1px solid rgba(167, 139, 250, 0.48); border-radius: 8px; padding: 0 14px; "
            f"font-size: 11.5px; font-weight: 800; font-family: {SANS_FONT}; }} "
            "QPushButton:hover { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #38BDF8, stop:1 #8B5CF6); } "
            f"QPushButton:focus {{ border: 1.5px solid {t['accent_cyan']}; outline: none; }}"
        )

        bento_qss = (
            f"QFrame#SettingsBento {{ "
            f"background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {t['bg_card_top']}, stop:1 {t['bg_card_bot']}); "
            f"border: 1px solid {t['border_hairline']}; border-top: 1px solid {t['border_top_glow']}; "
            "border-radius: 12px; }"
        )
        for c in self._bento_cards:
            c.setStyleSheet(bento_qss)

        for lt in self._card_titles:
            lt.setStyleSheet(
                f"color: {t['text_primary']}; font-size: 13.5px; font-weight: 800; font-family: {SANS_FONT}; background: transparent; border: none;"
            )
        for ls in self._card_subs:
            ls.setStyleSheet(
                f"color: {t['text_muted']}; font-size: 10.5px; font-weight: 600; background: transparent; border: none;"
            )
        for rf in self._row_frames:
            is_last = bool(rf.property("is_last"))
            bd = "none" if is_last else f"1px solid {t['border_divider']}"
            rf.setStyleSheet(f"QFrame {{ background: transparent; border: none; border-bottom: {bd}; }}")
        for rl in self._row_labels:
            rl.setStyleSheet(
                f"color: {t['text_primary']}; font-size: 12px; font-weight: 700; font-family: {SANS_FONT}; background: transparent; border: none;"
            )
        for rh in self._row_hints:
            rh.setStyleSheet(
                f"color: {t['text_muted']}; font-size: 10px; font-weight: 600; background: transparent; border: none;"
            )

        sm_qss = (
            f"QPushButton {{ background: {t['ghost_bg']}; color: {t['ghost_fg']}; border: 1px solid {t['border_strong']}; "
            f"border-radius: 6px; padding: 0 11px; font-size: 11px; font-weight: 700; font-family: {SANS_FONT}; }} "
            f"QPushButton:hover {{ background: {t['ghost_hover']}; color: {t['text_primary']}; border-color: {t['accent_cyan']}; }} "
            f"QPushButton:focus {{ border: 1.5px solid {t['accent_cyan']}; outline: none; }} "
            f"QPushButton:disabled {{ color: {t['text_muted']}; }}"
        )
        acc_qss = (
            f"QPushButton {{ background: {t['ghost_bg']}; color: {t['accent_cyan']}; border: 1px solid {t['border_strong']}; "
            f"border-radius: 6px; padding: 0 11px; font-size: 11px; font-weight: 800; font-family: {SANS_FONT}; }} "
            f"QPushButton:hover {{ background: rgba(14, 165, 233, 0.14); border-color: {t['accent_cyan']}; }} "
            f"QPushButton:focus {{ border: 1.5px solid {t['accent_cyan']}; outline: none; }}"
        )
        link_qss = (
            f"QPushButton {{ background: transparent; color: {t['accent_cyan']}; border: none; border-radius: 4px; "
            f"padding: 1px 4px; font-size: 11px; font-weight: 800; font-family: {SANS_FONT}; }} "
            f"QPushButton:hover {{ text-decoration: underline; }} "
            f"QPushButton:focus {{ border: 1px solid {t['accent_cyan']}; outline: none; }}"
        )
        for b in self._small_btns:
            b.setStyleSheet(sm_qss)
        for b in self._accent_btns:
            b.setStyleSheet(acc_qss)
        for b in self._link_buttons:
            b.setStyleSheet(link_qss)

        self.btn_test_ai.setStyleSheet(
            f"QPushButton {{ background: rgba(16, 185, 129, 0.12); color: {t['accent_emerald']}; "
            "border: 1px solid rgba(16, 185, 129, 0.32); border-radius: 6px; padding: 0 9px; "
            "font-size: 10px; font-weight: 800; } "
            "QPushButton:hover { background: rgba(16, 185, 129, 0.22); } "
            f"QPushButton:focus {{ border: 1.5px solid {t['accent_cyan']}; outline: none; }}"
        )

        mock_qss = (
            f"QFrame {{ background: {t['bg_input']}; border: 1px solid {t['border_strong']}; border-radius: 8px; }}"
        )
        for mb in self._mock_boxes:
            mb.setStyleSheet(mock_qss)

        self.lbl_masked_key.setStyleSheet(
            f"color: {t['text_primary']}; font-size: 11px; font-weight: 600; font-family: {MONO_FONT}; background: transparent; border: none;"
        )
        self.lbl_report_title.setStyleSheet(
            f"color: {t['text_primary']}; font-size: 11.5px; font-weight: 600; background: transparent; border: none;"
        )

        combo_qss = (
            f"QComboBox {{ background: {t['ghost_bg']}; color: {t['text_primary']}; border: 1px solid {t['border_strong']}; "
            "border-radius: 7px; padding: 2px 10px; font-size: 11px; font-weight: 700; min-width: 110px; } "
            f"QComboBox:hover {{ border-color: {t['accent_cyan']}; }} "
            f"QComboBox:focus {{ border: 1.5px solid {t['accent_cyan']}; outline: none; }}"
        )
        self.combo_sort.setStyleSheet(combo_qss)
        apply_combo_view(self.combo_sort)
        self.combo_ai_model.setStyleSheet(combo_qss)
        apply_combo_view(self.combo_ai_model)
        self.btn_refresh_models.update()

        for seg in self._seg_controls:
            seg.apply_theme()
        for sw in self._switches:
            sw.update()
        self.avatar.update()

    # ── Interactive Handlers ──

    def _on_theme_changed(self, mode: str):
        clean = "light" if str(mode) == "light" else "dark"
        update_user_settings({"theme_mode": clean})
        self.theme_changed.emit(clean)

    def _on_currency_changed(self, code: str):
        update_user_settings({"default_currency": code})
        self.currency_changed.emit(str(code))

    def _on_sort_combo_changed(self, _idx: int):
        code = self.combo_sort.currentData() or "weight_desc"
        update_user_settings({"default_sort": code})
        self.sort_changed.emit(str(code))

    def _on_density_changed(self, density: str):
        update_user_settings({"row_density": density})
        self.row_density_changed.emit(str(density))

    def _on_live_auto_toggled(self, checked: bool):
        update_user_settings({"live_auto_start": bool(checked)})
        self.live_auto_changed.emit(bool(checked))

    def _on_live_flash_toggled(self, checked: bool):
        update_user_settings({"live_flash_enabled": bool(checked)})
        self.live_flash_changed.emit(bool(checked))

    def _on_poll_changed(self, sec: int):
        update_user_settings({"fallback_poll_sec": int(sec)})
        self.poll_interval_changed.emit(int(sec))

    def _on_ai_bubble_toggled(self, checked: bool):
        update_user_settings({"show_ai_bubble": bool(checked)})
        self.ai_bubble_toggled.emit(bool(checked))

    def _on_remember_toggled(self, checked: bool):
        prefs = load_login_prefs()
        uname = get_current_user() if checked else ""
        save_login_prefs(bool(checked), uname, hidden_profiles=prefs.get("hidden_profiles", []))

    def _on_idle_lock_changed(self, mins: int):
        update_user_settings({"idle_lock_minutes": int(mins)})
        self.idle_lock_changed.emit(int(mins))

    def _reset_hidden_profiles(self):
        restore_hidden_profiles()
        self.lbl_hidden_hint.setText("Gizlenmiş profil yok")
        self.btn_reset_hidden.setEnabled(False)
        PlutusMessageDialog.show_message(
            self.window(),
            "Profiller Sıfırlandı",
            "Giriş ekranından gizlenen tüm yerel profiller tekrar görünür hale getirildi.",
            level="success",
        )

    def _edit_api_key(self):
        current_key = get_gemini_api_key()
        key, ok = PlutusInputDialog.get_text(
            self.window(),
            "Plutus AI (Gemini) API Anahtarı",
            "Google AI Studio üzerinden aldığınız Gemini API anahtarını girin:",
            default_text=current_key,
            password=True,
            placeholder="AIza...",
        )
        if ok:
            save_gemini_api_key(key)
            self.lbl_masked_key.setText(_mask_api_key(key))
            self._update_ai_status_badge(bool(key))
            self._loaded_models_key_hash = ""
            if key:
                self._refresh_ai_models(force=True)
            else:
                self._available_ai_models = []
                self._rebuild_ai_model_combo([])

    def _set_combo_ai_model_value(self, value: str):
        target = str(value or "auto").strip() or "auto"
        self.combo_ai_model.blockSignals(True)
        idx = self.combo_ai_model.findData(target)
        if idx < 0 and target != "auto":
            self.combo_ai_model.addItem(target, target)
            idx = self.combo_ai_model.findData(target)
        self.combo_ai_model.setCurrentIndex(max(0, idx))
        self.combo_ai_model.blockSignals(False)

    def _rebuild_ai_model_combo(self, models: list):
        saved = get_user_settings().get("ai_model_tier", "auto")
        self.combo_ai_model.blockSignals(True)
        self.combo_ai_model.clear()
        self.combo_ai_model.addItem("Otomatik (En Yeni)", "auto")
        for mid in models or []:
            self.combo_ai_model.addItem(str(mid), str(mid))
        self.combo_ai_model.blockSignals(False)
        self._set_combo_ai_model_value(saved)

    def _on_ai_model_changed(self):
        val = str(self.combo_ai_model.currentData() or "auto").strip() or "auto"
        update_user_settings({"ai_model_tier": val})

    def _refresh_ai_models(self, force: bool = False):
        api_key = get_gemini_api_key()
        if not api_key or not self.engine:
            return
        key_hash = hashlib.sha256(api_key.encode("utf-8")).hexdigest()
        if not force and self._loaded_models_key_hash == key_hash and self._available_ai_models:
            return
        if self.worker_manager.has_running(GeminiModelsWorker):
            return
        self.btn_refresh_models.setEnabled(False)
        w = GeminiModelsWorker(self.engine, api_key, force_refresh=force, parent=self)
        w.models_ready.connect(lambda ok, models, err, kh=key_hash: self._on_ai_models_loaded(ok, models, err, kh))
        self.worker_manager.start(w)

    def _on_ai_models_loaded(self, ok: bool, models: list, err: str, key_hash: str = ""):
        if sip.isdeleted(self):
            return
        self.btn_refresh_models.setEnabled(True)
        if ok and models:
            self._loaded_models_key_hash = key_hash
            self._available_ai_models = list(models)
            self._rebuild_ai_model_combo(self._available_ai_models)
            self._update_ai_status_badge(True, model_label=str(models[0]))
        elif err:
            self.btn_refresh_models.setToolTip(f"Model listesi yenilenemedi: {err}")

    def _test_api_key(self):
        api_key = get_gemini_api_key()
        if not api_key:
            PlutusMessageDialog.show_message(
                self.window(),
                "API Anahtarı Eksik",
                "Test edebilmek için önce 'Değiştir' butonundan Gemini API anahtarınızı kaydedin.",
                level="warning",
            )
            return
        if self.worker_manager.has_running(ApiKeyTestWorker):
            return
        self.btn_test_ai.setEnabled(False)
        self.btn_test_ai.setText("Test Ediliyor...")
        w = ApiKeyTestWorker(self.engine, api_key, self)
        w.test_finished.connect(self._on_api_test_done)
        self.worker_manager.start(w)

    def _on_api_test_done(self, ok: bool, msg: str):
        if sip.isdeleted(self):
            return
        self.btn_test_ai.setEnabled(True)
        self.btn_test_ai.setText("Test Et ✓" if ok else "Test Et")
        if ok:
            self._update_ai_status_badge(True, model_label=msg)
            self._refresh_ai_models(force=False)
            PlutusMessageDialog.show_message(
                self.window(),
                "Bağlantı Başarılı",
                f"Gemini API anahtarınız doğrulandı.\nAktif birincil model: {msg}",
                level="success",
            )
        else:
            PlutusMessageDialog.show_message(self.window(), "API Bağlantı Hatası", msg, level="error")

    def _open_change_password(self):
        dlg = ChangePasswordDialog(self.engine, get_current_user_id(), get_current_user(), parent=self.window())
        dlg.exec_()

    def _edit_report_title(self):
        cur = get_user_settings().get("report_title", "")
        text, ok = PlutusInputDialog.get_text(
            self.window(),
            "Özel Rapor Başlığı",
            "PDF ve Excel portföy raporlarının en üstünde yer alacak başlığı girin (varsayılan için boş bırakın):",
            default_text=cur,
            password=False,
            placeholder="Örn: İlhan — BIST Portföy Raporu",
        )
        if ok:
            clean = update_user_settings({"report_title": text}).get("report_title", "")
            self.lbl_report_title.setText(clean if clean else "Plutus Portföy Raporu (Varsayılan)")

    def _pick_export_dir(self):
        cur_dir = get_default_export_dir()
        chosen = QFileDialog.getExistingDirectory(self.window(), "Varsayılan Rapor Kayıt Klasörünü Seçin", cur_dir)
        if chosen:
            update_user_settings({"export_dir": chosen})
            self.lbl_export_dir.setText(_shorten_path(chosen))
            self.lbl_export_dir.setToolTip(chosen)

    def _prompt_create_backup(self):
        if self.worker_manager.has_running(BackupRestoreWorker):
            return
        uname = get_current_user() or "plutus"
        default_name = f"plutus_{uname}_yedek_{datetime.now().strftime('%Y%m%d_%H%M')}.zip"
        default_path = os.path.join(get_default_export_dir(), default_name)
        target, _ = QFileDialog.getSaveFileName(
            self.window(), "Tam Yedek Paketi Kaydet", default_path, "ZIP Yedek Arşivi (*.zip)"
        )
        if not target:
            return
        self.btn_hero_backup.setEnabled(False)
        self.btn_hero_backup.setText("Yedekleniyor...")
        w = BackupRestoreWorker(self.engine, "backup", uname, get_current_user_id(), target, self)
        w.operation_finished.connect(self._on_backup_restore_done)
        self.worker_manager.start(w)

    def _prompt_restore_backup(self):
        if self.worker_manager.has_running(BackupRestoreWorker):
            return
        src, _ = QFileDialog.getOpenFileName(
            self.window(), "Plutus Yedek Dosyası Seçin", get_default_export_dir(), "ZIP Yedek Arşivi (*.zip)"
        )
        if not src:
            return
        if not PlutusConfirmDialog.ask(
            self.window(),
            "Yedekten Geri Yükle",
            "Seçtiğiniz yedek dosyası mevcut hisse, varlık ve performans geçmişinizin üzerine yazılacaktır. Devam edilsin mi?",
            confirm_text="GERİ YÜKLE",
        ):
            return
        self.btn_hero_restore.setEnabled(False)
        self.btn_hero_restore.setText("Yükleniyor...")
        w = BackupRestoreWorker(self.engine, "restore", get_current_user() or "default", get_current_user_id(), src, self)
        w.operation_finished.connect(self._on_backup_restore_done)
        self.worker_manager.start(w)

    def _on_backup_restore_done(self, action: str, ok: bool, msg: str):
        if sip.isdeleted(self):
            return
        self.btn_hero_backup.setEnabled(True)
        self.btn_hero_backup.setText("Tam Yedek Al (.zip)")
        self.btn_hero_restore.setEnabled(True)
        self.btn_hero_restore.setText("Yedekten Geri Yükle")
        if action == "backup":
            if ok:
                PlutusMessageDialog.show_message(
                    self.window(), "Yedek Hazır", f"Tam yedek paketi başarıyla kaydedildi:\n{msg}", level="success"
                )
            else:
                PlutusMessageDialog.show_message(self.window(), "Yedekleme Hatası", msg, level="error")
        else:
            if ok:
                self.refresh_from_disk()
                self.portfolio_restored.emit()
                PlutusMessageDialog.show_message(self.window(), "Geri Yükleme Tamamlandı", msg, level="success")
            else:
                PlutusMessageDialog.show_message(self.window(), "Geri Yükleme Hatası", msg, level="error")

    def _request_storage_stats(self):
        if not self.engine or self.worker_manager.has_running(CacheMaintenanceWorker):
            return
        w = CacheMaintenanceWorker(self.engine, action="stats", username=get_current_user(), parent=self)
        w.stats_ready.connect(self._on_stats_ready)
        self.worker_manager.start(w)

    def _on_stats_ready(self, stats: dict):
        if sip.isdeleted(self):
            return
        self._user_data_bytes = int(stats.get("user_data_bytes", 0))
        self._cache_bytes = int(stats.get("cache_bytes", 0))
        app_doc = load_app_data()
        s_cnt = len(app_doc.get("portfolio") or {})
        a_cnt = len([k for k, v in (app_doc.get("assets") or {}).items() if v])
        self._update_hero_meta(s_cnt, a_cnt, self._user_data_bytes)
        self.lbl_cache_hint.setText(f"news_cache.json + temp HTML ({_format_bytes_tr(self._cache_bytes)})")

    def _clear_cache(self):
        if not self.engine or self.worker_manager.has_running(CacheMaintenanceWorker):
            return
        self.btn_clear_cache.setEnabled(False)
        self.btn_clear_cache.setText("Temizleniyor...")
        w = CacheMaintenanceWorker(self.engine, action="clear", username=get_current_user(), parent=self)
        w.cache_cleared.connect(self._on_cache_cleared)
        self.worker_manager.start(w)

    def _on_cache_cleared(self, ok: bool, freed: int, stats: dict):
        if sip.isdeleted(self):
            return
        self.btn_clear_cache.setEnabled(True)
        self.btn_clear_cache.setText("Temizle")
        self._on_stats_ready(stats or {})
        if ok:
            PlutusMessageDialog.show_message(
                self.window(),
                "Önbellek Temizlendi",
                f"Haber ve geçici grafik önbelleği temizlendi ({_format_bytes_tr(freed)} alan açıldı).",
                level="success",
            )

    def _repair_history(self):
        if not self.engine or self.worker_manager.has_running(HistoryRepairWorker):
            return
        doc = load_app_data()
        self.btn_repair_hist.setEnabled(False)
        self.btn_repair_hist.setText("Onarılıyor...")
        w = HistoryRepairWorker(
            self.engine,
            get_current_user_id(),
            doc.get("portfolio", {}),
            doc.get("assets", {}),
            self,
        )
        w.repair_finished.connect(self._on_history_repaired)
        self.worker_manager.start(w)

    def _on_history_repaired(self, added_days: int, rows: list):
        if sip.isdeleted(self):
            return
        self.btn_repair_hist.setEnabled(True)
        self.btn_repair_hist.setText("Şimdi Onar")
        self.history_repaired.emit(rows)
        PlutusMessageDialog.show_message(
            self.window(),
            "Performans Geçmişi Onarıldı",
            f"Son 30 günlük bakiye tarihçesi tarandı ({added_days} eksik gün tamamlandı, toplam {len(rows)} gün kayıtlı).",
            level="success",
        )

    def _view_error_log(self):
        dlg = ErrorLogViewerDialog(self.engine, parent=self.window())
        dlg.exec_()

    def _open_user_data_folder(self):
        target = os.path.abspath(USER_DATA_DIR)
        os.makedirs(target, exist_ok=True)
        try:
            if sys.platform == "win32":
                os.startfile(target)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", target])
            else:
                subprocess.Popen(["xdg-open", target])
        except Exception as e:
            PlutusMessageDialog.show_message(self.window(), "Klasör Açılamadı", str(e), level="error")
