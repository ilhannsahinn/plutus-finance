# -*- coding: utf-8 -*-
"""
Layer 3 Floating Plutus AI Assistant Drawer (AIChatWidget).
Fixes:
- Zero QGraphicsDropShadowEffect (uses obsidian layered border + elevation)
- Smooth 220ms QPropertyAnimation(QEasingCurve.OutCubic) slide-in/out drawer (plutus-ui-craft Rule 2)
- Dynamic height clamping + raise_() so drawer never clips on smaller windows
- HTML-escaped user & AI messages (fixes XSS/DOM break on '<' / '>')
- Clean stateful message rendering instead of broken toHtml() typing-indicator regex
- Turkish 'Plutus AI düşünüyor...' indicator + 'YOUR_TOKEN' guard via get_gemini_api_key()
- Single active AIChatWorker lock + automatic temp pasted PNG cleanup
"""
import html
import os
import re

from PyQt5.QtCore import QEasingCurve, QEvent, QPoint, QPropertyAnimation, Qt, pyqtSignal
from PyQt5.QtGui import QPixmap
from PyQt5.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ui.config import get_gemini_api_key
from ui.theme import build_scrollbar_qss, get_theme, is_light_mode
from ui.widgets import ChatLineEdit
from ui.workers import AIChatWorker, WorkerManager


class AIChatWidget(QWidget):
    """Floating Plutus AI assistant bubble and animated drawer owned by FinanceApp."""
    request_api_key = pyqtSignal()

    def __init__(self, engine, context_provider, parent_widget: QWidget):
        super().__init__(parent_widget)
        self.engine = engine
        self.context_provider = context_provider
        self._parent = parent_widget
        self.worker_manager = WorkerManager()
        self._current_image_path = None
        self._temp_images: list = []
        self._messages: list = []  # list of (role, html_body)
        self._is_thinking = False
        self._drawer_anim = None
        self._drawer_open = False

        # Hide container itself; bubble and drawer float directly on parent_widget
        self.hide()

        # 1. Floating Bubble Button (clean institutional obsidian-cyan AI pill, never clips corner grip)
        self.btn_bubble = QPushButton("✦ AI", parent_widget)
        self.btn_bubble.setCursor(Qt.PointingHandCursor)
        self.btn_bubble.setFixedSize(64, 42)
        self.btn_bubble.setToolTip("Plutus AI Finansal Asistanı Aç")
        self.btn_bubble.setStyleSheet(
            """
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #162133, stop:1 #1B1836);
                color: #F8FAFC; border-radius: 21px; font-weight: 800; font-size: 12px; letter-spacing: 0.6px;
                border: 1px solid rgba(56, 189, 248, 0.45);
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #0EA5E9, stop:1 #6366F1);
                border-color: #7DD3FC;
            }
            QPushButton:focus {
                border: 1.5px solid #38BDF8;
                outline: none;
            }
            """
        )
        self.btn_bubble.clicked.connect(self.toggle_drawer)

        # 2. Floating Drawer Frame
        self.chat_frame = QFrame(parent_widget)
        self.chat_frame.setFixedSize(370, 520)
        self.chat_frame.hide()

        chat_lay = QVBoxLayout(self.chat_frame)
        chat_lay.setContentsMargins(0, 0, 0, 0)
        chat_lay.setSpacing(0)

        # Drawer Header
        self.chat_header = QWidget()
        self.chat_header.setFixedHeight(54)
        ch_lay = QHBoxLayout(self.chat_header)
        ch_lay.setContentsMargins(16, 0, 12, 0)

        self.lbl_ai = QLabel("✦  Plutus AI")

        btn_close = QPushButton("✕")
        btn_close.setFixedSize(30, 30)
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setFocusPolicy(Qt.TabFocus)
        btn_close.clicked.connect(self.toggle_drawer)
        self._btn_close = btn_close

        ch_lay.addWidget(self.lbl_ai)
        ch_lay.addStretch()
        ch_lay.addWidget(btn_close)
        chat_lay.addWidget(self.chat_header)

        # Chat History Browser
        self.chat_history = QTextBrowser()
        self.chat_history.setOpenExternalLinks(False)
        self.chat_history.anchorClicked.connect(self._handle_link)
        self.chat_history.setReadOnly(True)
        chat_lay.addWidget(self.chat_history, 1)

        # Attached Image Preview
        self.img_preview = QWidget()
        self.img_preview.setFixedHeight(66)
        self.img_preview.hide()
        prv_lay = QHBoxLayout(self.img_preview)
        prv_lay.setContentsMargins(10, 4, 10, 4)

        self.lbl_img_thumb = QLabel()
        self.lbl_img_thumb.setStyleSheet("background: transparent; border: none;")

        btn_rm_img = QPushButton("✕")
        btn_rm_img.setFixedSize(24, 24)
        btn_rm_img.setCursor(Qt.PointingHandCursor)
        btn_rm_img.setFocusPolicy(Qt.TabFocus)
        btn_rm_img.clicked.connect(self._clear_image)
        self._btn_rm_img = btn_rm_img
        prv_lay.addWidget(self.lbl_img_thumb)
        prv_lay.addStretch()
        prv_lay.addWidget(btn_rm_img)
        chat_lay.addWidget(self.img_preview)

        # Input Row
        self.input_wrap = QWidget()
        self.input_wrap.setFixedHeight(66)
        ci_lay = QHBoxLayout(self.input_wrap)
        ci_lay.setContentsMargins(10, 10, 10, 10)
        ci_lay.setSpacing(8)

        self.btn_attach = QPushButton("📎")
        self.btn_attach.setFixedSize(36, 36)
        self.btn_attach.setCursor(Qt.PointingHandCursor)
        self.btn_attach.clicked.connect(self._attach_image)

        self.inp_chat = ChatLineEdit()
        self.inp_chat.setPlaceholderText("Portföy veya piyasa sorusu yazın...")
        self.inp_chat.imagePasted.connect(self._handle_pasted_image)
        self.inp_chat.returnPressed.connect(self._send_message)

        self.btn_send = QPushButton("✈")
        self.btn_send.setFixedSize(36, 36)
        self.btn_send.setCursor(Qt.PointingHandCursor)
        self.btn_send.setStyleSheet(
            "QPushButton { background: #10B981; color: #0B0E14; border-radius: 18px; border: none; font-size: 15px; font-weight: bold; } "
            "QPushButton:hover { background: #34D399; } QPushButton:disabled { background: #94A3B8; color: #E2E8F0; }"
        )
        self.btn_send.clicked.connect(self._send_message)

        ci_lay.addWidget(self.btn_attach)
        ci_lay.addWidget(self.inp_chat, 1)
        ci_lay.addWidget(self.btn_send)
        chat_lay.addWidget(self.input_wrap)

        self._messages.append(
            (
                "ai",
                "Merhaba! Ben <b>Plutus AI</b>, finansal asistanınızım. Portföyünüz, BIST hisseleri, altın veya döviz hakkında nasıl yardımcı olabilirim?",
            )
        )
        self.apply_theme()
        self._parent.installEventFilter(self)
        self.chat_frame.installEventFilter(self)
        self.reposition()

    def apply_theme(self):
        t = get_theme()
        light = is_light_mode()
        if light:
            self.btn_bubble.setStyleSheet(
                """
                QPushButton {
                    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #0284C7, stop:1 #6366F1);
                    color: #FFFFFF; border-radius: 21px; font-weight: 800; font-size: 12px; letter-spacing: 0.6px;
                    border: 1px solid rgba(2, 132, 199, 0.55);
                }
                QPushButton:hover {
                    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #0EA5E9, stop:1 #7C3AED);
                }
                QPushButton:focus {
                    border: 1.5px solid #0284C7;
                    outline: none;
                }
                """
            )
        else:
            self.btn_bubble.setStyleSheet(
                """
                QPushButton {
                    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #162133, stop:1 #1B1836);
                    color: #F8FAFC; border-radius: 21px; font-weight: 800; font-size: 12px; letter-spacing: 0.6px;
                    border: 1px solid rgba(56, 189, 248, 0.45);
                }
                QPushButton:hover {
                    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #0EA5E9, stop:1 #6366F1);
                    border-color: #7DD3FC;
                }
                QPushButton:focus {
                    border: 1.5px solid #38BDF8;
                    outline: none;
                }
                """
            )
        self.chat_frame.setStyleSheet(
            f"""
            QFrame {{
                background: {t['bg_surface']};
                border-radius: 14px;
                border: 1px solid {t['border_strong']};
                border-top: 1px solid {t['border_top_glow']};
            }}
            """
        )
        self.chat_header.setStyleSheet(
            f"background: {t['bg_footer']}; border-top-left-radius: 14px; border-top-right-radius: 14px; "
            f"border-bottom: 1px solid {t['border_hairline']};"
        )
        self.lbl_ai.setStyleSheet(
            f"color: {t['text_primary']}; font-size: 13.5px; font-weight: 800; letter-spacing: 0.4px; border: none; background: transparent;"
        )
        self.chat_history.setStyleSheet(
            f"""
            QTextBrowser {{
                background-color: {t['bg_canvas']}; color: {t['text_primary']}; border: none; padding: 10px;
                font-family: 'Segoe UI', sans-serif; font-size: 13px;
            }}
            {build_scrollbar_qss()}
            """
        )
        self.img_preview.setStyleSheet(f"background: {t['bg_elevated']}; border-top: 1px solid {t['border_hairline']};")
        self.input_wrap.setStyleSheet(
            f"background: {t['bg_footer']}; border-bottom-left-radius: 14px; border-bottom-right-radius: 14px; "
            f"border-top: 1px solid {t['border_hairline']};"
        )
        self.btn_attach.setStyleSheet(
            f"QPushButton {{ background: transparent; color: {t['text_secondary']}; border-radius: 18px; border: none; font-size: 18px; }} "
            f"QPushButton:hover {{ color: {t['text_primary']}; background: {t['bg_elevated']}; }}"
        )
        self.inp_chat.setStyleSheet(
            f"QLineEdit {{ background: {t['bg_surface']}; color: {t['text_primary']}; border: 1px solid {t['border_strong']}; "
            "border-radius: 18px; padding: 7px 14px; font-size: 13px; } "
            f"QLineEdit:focus {{ border: 1.5px solid {t['accent_cyan']}; }}"
        )
        self._btn_close.setStyleSheet(
            f"QPushButton {{ background: transparent; color: {t['text_secondary']}; border: none; font-size: 15px; border-radius: 15px; }} "
            f"QPushButton:hover {{ color: #FFFFFF; background: {t['accent_crimson']}; }} "
            f"QPushButton:focus {{ border: 1.5px solid {t['accent_cyan']}; outline: none; }}"
        )
        self._btn_rm_img.setStyleSheet(
            f"QPushButton {{ background: {t['bg_elevated']}; color: {t['accent_crimson']}; border-radius: 12px; font-weight: bold; border: none; }} "
            f"QPushButton:hover {{ background: {t['accent_crimson']}; color: #FFFFFF; }} "
            f"QPushButton:focus {{ border: 1.5px solid {t['accent_cyan']}; outline: none; }}"
        )
        self._render_messages()

    def eventFilter(self, obj, event):
        if obj is self._parent and event.type() in (QEvent.Resize, QEvent.Show):
            self.reposition()
        elif event.type() == QEvent.KeyPress and event.key() == Qt.Key_Escape and self._drawer_open:
            self.toggle_drawer()
            return True
        return super().eventFilter(obj, event)

    def reposition(self):
        pw = self._parent.width()
        ph = self._parent.height()
        bw, bh = self.btn_bubble.width(), self.btn_bubble.height()
        margin_x = 24
        margin_y = 26
        self.btn_bubble.move(max(8, pw - bw - margin_x), max(48, ph - bh - margin_y))
        self.btn_bubble.raise_()

        fw = 376
        fh = min(520, max(320, ph - bh - margin_y - 72))
        self.chat_frame.setFixedSize(fw, fh)
        target_x = max(8, pw - fw - margin_x)
        target_y = max(48, ph - fh - bh - margin_y - 12)
        if not self._drawer_anim or self._drawer_anim.state() != QPropertyAnimation.Running:
            self.chat_frame.move(target_x, target_y)
        if self.chat_frame.isVisible():
            self.chat_frame.raise_()

    def toggle_drawer(self):
        pw = self._parent.width()
        ph = self._parent.height()
        bw, bh = self.btn_bubble.width(), self.btn_bubble.height()
        margin_x, margin_y = 24, 26
        fw, fh = self.chat_frame.width(), self.chat_frame.height()
        end_pos = QPoint(max(8, pw - fw - margin_x), max(48, ph - fh - bh - margin_y - 12))
        start_pos = QPoint(end_pos.x(), end_pos.y() + 26)

        self._drawer_open = not self._drawer_open
        if self._drawer_anim is not None:
            self._drawer_anim.stop()

        if self._drawer_open:
            if not self.chat_frame.isVisible():
                self.chat_frame.move(start_pos)
                self.chat_frame.show()
            cur_pos = self.chat_frame.pos()
            self.chat_frame.raise_()
            self.btn_bubble.raise_()
            anim = QPropertyAnimation(self.chat_frame, b"pos", self)
            anim.setDuration(220)
            anim.setEasingCurve(QEasingCurve.OutCubic)
            anim.setStartValue(cur_pos)
            anim.setEndValue(end_pos)
            self._drawer_anim = anim
            anim.start()
            self.inp_chat.setFocus()
        else:
            anim = QPropertyAnimation(self.chat_frame, b"pos", self)
            anim.setDuration(170)
            anim.setEasingCurve(QEasingCurve.OutCubic)
            anim.setStartValue(self.chat_frame.pos())
            anim.setEndValue(start_pos)
            anim.finished.connect(
                lambda: self.chat_frame.hide()
                if (not sip.isdeleted(self.chat_frame) and not self._drawer_open)
                else None
            )
            self._drawer_anim = anim
            anim.start()

    def _attach_image(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self._parent, "Resim Seç", "", "Resim Dosyaları (*.png *.jpg *.jpeg *.webp)"
        )
        if file_path:
            self._show_image_preview(file_path)

    def _handle_pasted_image(self, file_path: str):
        self._temp_images.append(file_path)
        self._show_image_preview(file_path)

    def _show_image_preview(self, file_path: str):
        self._current_image_path = file_path
        pix = QPixmap(file_path)
        if not pix.isNull():
            self.lbl_img_thumb.setPixmap(pix.scaledToHeight(54, Qt.SmoothTransformation))
        else:
            self.lbl_img_thumb.setText("Görsel önizlenemedi")
        self.img_preview.show()
        self.inp_chat.setFocus()

    def _clear_image(self):
        self._current_image_path = None
        self.img_preview.hide()
        self.lbl_img_thumb.clear()
        self.inp_chat.setFocus()

    @staticmethod
    def _format_safe_markdown(text: str) -> str:
        safe = html.escape(str(text or ""))
        safe = re.sub(r"\*\*(.*?)\*\*", r"<b>\1</b>", safe)
        safe = re.sub(r"\*(.*?)\*", r"<i>\1</i>", safe)
        return safe.replace("\n", "<br>")

    def _render_messages(self):
        t = get_theme()
        light = is_light_mode()
        rows = []
        for role, body_html in self._messages:
            if role == "user":
                rows.append(
                    "<table width='100%' style='margin-bottom:10px;'><tr>"
                    "<td width='18%'></td>"
                    "<td style='background-color:#0284C7; padding:9px 11px; border-radius:8px;' width='82%'>"
                    "<b style='color:#BAE6FD; font-size:11px;'>Siz</b><br/>"
                    f"<span style='color:#F0F9FF; font-size:13px;'>{body_html}</span>"
                    "</td></tr></table>"
                )
            elif role == "error":
                err_bg = "#FEE2E2" if light else "#450A0A"
                err_hd = "#DC2626" if light else "#FCA5A5"
                err_tx = "#7F1D1D" if light else "#FECACA"
                rows.append(
                    f"<table width='100%' style='margin-bottom:10px;'><tr>"
                    f"<td style='background-color:{err_bg}; padding:10px; border:1px solid #EF4444; border-radius:8px;' width='86%'>"
                    f"<b style='color:{err_hd}; font-size:11px;'>Plutus AI</b><br/>"
                    f"<span style='color:{err_tx}; font-size:13px;'>{body_html}</span>"
                    "</td><td width='14%'></td></tr></table>"
                )
            else:
                ai_hd = "#7C3AED" if light else "#A78BFA"
                rows.append(
                    "<table width='100%' style='margin-bottom:10px;'><tr>"
                    f"<td style='background-color:{t['bg_surface']}; padding:9px 11px; border:1px solid {t['border_strong']}; border-radius:8px;' width='84%'>"
                    f"<b style='color:{ai_hd}; font-size:11px;'>Plutus AI</b><br/>"
                    f"<span style='color:{t['text_primary']}; font-size:13px;'>{body_html}</span>"
                    "</td><td width='16%'></td></tr></table>"
                )
        if self._is_thinking:
            rows.append(f"<div style='color:{t['text_secondary']}; font-size:12px; margin:6px 4px;'><i>⏳ Plutus AI düşünüyor...</i></div>")
        self.chat_history.setHtml("".join(rows))
        sb = self.chat_history.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _handle_link(self, url):
        if url.toString() == "action:set_api_key":
            self.request_api_key.emit()

    def _send_message(self):
        if self.worker_manager.has_running(AIChatWorker):
            return
        msg = self.inp_chat.text().strip()
        has_image = bool(self._current_image_path)
        if not msg and not has_image:
            return

        escaped_msg = html.escape(msg)
        if has_image:
            img_name = html.escape(os.path.basename(self._current_image_path))
            display_html = f"<i>[Görsel: {img_name}]</i><br/>{escaped_msg}" if escaped_msg else f"<i>[Görsel: {img_name}]</i>"
        else:
            display_html = escaped_msg

        self._messages.append(("user", display_html))
        self.inp_chat.clear()

        img_path = self._current_image_path
        self._clear_image()

        api_key = get_gemini_api_key()
        if not api_key:
            self._messages.append(
                (
                    "error",
                    "Soru sorabilmeniz için Google Gemini API anahtarınızı girmeniz gerekiyor.<br/><br/>"
                    "<a href='action:set_api_key' style='color:#38BDF8; font-weight:bold; text-decoration:none;'>"
                    "👉 Buraya Tıklayarak Anahtarı Ayarlayın</a>",
                )
            )
            self._render_messages()
            return

        self._is_thinking = True
        self.btn_send.setEnabled(False)
        self._render_messages()

        ctx = self.context_provider() if callable(self.context_provider) else ""
        w = AIChatWorker(self.engine, msg, api_key, image_path=img_path, portfolio_context=ctx, parent=self)
        w.response_ready.connect(lambda reply, ip=img_path: self._on_response(reply, ip))
        self.worker_manager.start(w)

    def _on_response(self, response: str, sent_img_path=None):
        self._is_thinking = False
        self.btn_send.setEnabled(True)
        self._messages.append(("ai", self._format_safe_markdown(response)))
        self._render_messages()
        if sent_img_path and sent_img_path in self._temp_images:
            try:
                if os.path.exists(sent_img_path):
                    os.remove(sent_img_path)
                self._temp_images.remove(sent_img_path)
            except OSError:
                pass

    def shutdown(self):
        self.worker_manager.shutdown_all()
        for p in list(self._temp_images):
            try:
                if os.path.exists(p):
                    os.remove(p)
            except OSError:
                pass
        self._temp_images.clear()

