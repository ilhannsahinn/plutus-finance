# -*- coding: utf-8 -*-
import os
import unittest
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import QEvent, Qt
from PyQt5.QtGui import QKeyEvent
from PyQt5.QtWidgets import QApplication, QPushButton, QWidget

from ui import theme
from ui.chat_widget import AIChatWidget
from ui.ocr_dialog import ScreenshotImportDialog


def _ensure_app():
    return QApplication.instance() or QApplication([])


class TestOcrDialogAndChatWidget(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _ensure_app()

    def tearDown(self):
        theme.set_active_theme("dark")

    def test_ocr_dialog_light_table_and_focus(self):
        theme.set_active_theme("light")
        with patch("ui.ocr_dialog.get_gemini_api_key", return_value="test-key"):
            dlg = ScreenshotImportDialog(MagicMock())
        try:
            table_qss = dlg.table.styleSheet()
            self.assertIn("#FFFFFF", table_qss)
            self.assertNotIn("#121721", table_qss)
            self.assertNotIn("#0B0E14", table_qss)
            self.assertIn("#0F172A", table_qss)
            self.assertTrue(all(b.focusPolicy() != Qt.NoFocus for b in dlg.findChildren(QPushButton)))
            self.assertGreaterEqual(dlg.btn_apply.minimumWidth(), 156)
            self.assertIn(":focus", dlg.btn_analyze.styleSheet())
        finally:
            dlg.close()
            dlg.deleteLater()

    def test_ai_chat_widget_theme_escape_reentrancy_and_esc(self):
        parent = QWidget()
        parent.resize(1024, 720)
        parent.show()
        chat = AIChatWidget(MagicMock(), lambda: "ctx", parent)
        try:
            safe = chat._format_safe_markdown("<script>alert(1)</script>")
            self.assertNotIn("<script>", safe)
            self.assertIn("&lt;script&gt;", safe)

            theme.set_active_theme("light")
            chat.apply_theme()
            self.assertIn("#FFFFFF", chat.chat_frame.styleSheet())
            self.assertIn("#DC2626", chat._btn_close.styleSheet())

            theme.set_active_theme("dark")
            chat.apply_theme()
            self.assertIn("#121721", chat.chat_frame.styleSheet())
            self.assertIn("#EF4444", chat._btn_close.styleSheet())
            self.assertIn(":focus", chat.btn_bubble.styleSheet())

            # Open drawer; mid-flight toggle reverses cleanly (interruptible)
            chat.toggle_drawer()
            self.assertTrue(chat._drawer_open)
            self.assertTrue(chat.chat_frame.isVisible())
            anim_open = chat._drawer_anim
            self.assertIsNotNone(anim_open)

            # Interrupt mid-flight to close
            chat.toggle_drawer()
            self.assertFalse(chat._drawer_open)
            self.assertIsNot(chat._drawer_anim, anim_open)

            # Interrupt again to re-open cleanly
            chat.toggle_drawer()
            self.assertTrue(chat._drawer_open)
            self.assertTrue(chat.chat_frame.isVisible())

            # Test Esc dismissal while open
            chat._drawer_anim.stop()
            chat.eventFilter(chat.chat_frame, QKeyEvent(QEvent.KeyPress, Qt.Key_Escape, Qt.NoModifier))
            self.assertFalse(chat._drawer_open)
            self.assertIsNotNone(chat._drawer_anim)
        finally:
            chat.shutdown()
            parent.close()
            parent.deleteLater()


if __name__ == "__main__":
    unittest.main()
