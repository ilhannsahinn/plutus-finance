# -*- coding: utf-8 -*-
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication, QLabel, QPushButton

from ui import theme
from ui.widgets import (
    ChatLineEdit,
    PlutusConfirmDialog,
    PlutusInputDialog,
    PlutusMenu,
    PlutusMessageDialog,
    StyledCard,
    SummaryCard,
)


def _ensure_app():
    return QApplication.instance() or QApplication([])


class TestBaseDialogsAndWidgets(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _ensure_app()

    def tearDown(self):
        theme.set_active_theme("dark")

    def test_danger_and_emerald_btn_builders(self):
        for mode, neg, pos in (
            ("dark", "#EF4444", "#10B981"),
            ("light", "#DC2626", "#059669"),
        ):
            dq = theme.build_danger_btn_qss(mode)
            eq = theme.build_emerald_btn_qss(mode)
            self.assertIn(neg, dq)
            self.assertIn("border-radius: 8px", dq)
            self.assertIn(":focus", dq)
            self.assertIn(pos, eq)
            self.assertIn("border-radius: 8px", eq)
            self.assertIn(":focus", eq)

    def test_frameless_dialogs_and_cards_light_parity_and_focus(self):
        theme.set_active_theme("light")
        for lvl in ("info", "success", "warning", "error"):
            m = PlutusMessageDialog("Başlık", "Mesaj", level=lvl)
            self.assertIn("#FFFFFF", m.shell.styleSheet())
            self.assertNotIn("#121721", m.shell.styleSheet())
            btns = m.findChildren(QPushButton)
            self.assertTrue(all(b.focusPolicy() != Qt.NoFocus for b in btns))
            m.deleteLater()

        c = PlutusConfirmDialog("Sil", "Emin misiniz?", danger=True)
        self.assertIn("#FFFFFF", c.shell.styleSheet())
        self.assertTrue(all(b.focusPolicy() != Qt.NoFocus for b in c.findChildren(QPushButton)))
        self.assertIn("#DC2626", c.shell.styleSheet())
        c.deleteLater()

        inp = PlutusInputDialog("Anahtar", "Girin:", password=True)
        self.assertIn("#FFFFFF", inp.shell.styleSheet())
        self.assertTrue(all(b.focusPolicy() != Qt.NoFocus for b in inp.findChildren(QPushButton)))
        inp.deleteLater()

        menu = PlutusMenu()
        self.assertIn("#FFFFFF", menu.styleSheet())
        menu.deleteLater()

        sc = StyledCard("Kart", QLabel("içerik"))
        self.assertIn("#475569", sc.findChildren(QLabel)[0].styleSheet())
        sc.deleteLater()

        val_lbl = QLabel("100 TL")
        sum_card = SummaryCard("TOPLAM", val_lbl, "#0284C7")
        self.assertIn("#FFFFFF", sum_card.styleSheet())
        self.assertIn("#0F172A", val_lbl.styleSheet())
        sum_card.deleteLater()

        cle = ChatLineEdit()
        cle.deleteLater()


if __name__ == "__main__":
    unittest.main()
