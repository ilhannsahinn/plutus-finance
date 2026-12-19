# -*- coding: utf-8 -*-
import ast
from pathlib import Path
import unittest

from ui import theme

_FORBIDDEN_STATIC_DARK_CONSTANTS = frozenset(
    {
        "BG_CANVAS",
        "BG_SIDEBAR",
        "BG_SURFACE",
        "BG_ELEVATED",
        "ROW_HOVER",
        "BORDER_HAIRLINE",
        "BORDER_DIVIDER",
        "BORDER_TOP_GLOW",
        "TEXT_PRIMARY",
        "TEXT_SECONDARY",
        "TEXT_MUTED",
        "MAIN_WINDOW_QSS",
        "DIALOG_FRAME_QSS",
        "INPUT_QSS",
        "PRIMARY_BTN_QSS",
        "EMERALD_BTN_QSS",
        "GHOST_BTN_QSS",
        "DANGER_BTN_QSS",
        "MENU_QSS",
        "SCROLLBAR_QSS",
        "SCROLLAREA_QSS",
    }
)


class TestThemeTokens(unittest.TestCase):
    def tearDown(self):
        theme.set_active_theme("dark")

    def test_dark_and_light_theme_share_all_tokens(self):
        self.assertEqual(set(theme.DARK_THEME.keys()), set(theme.LIGHT_THEME.keys()))
        self.assertEqual(len(theme.DARK_THEME), 32)

    def test_centralized_qss_builders_exist_and_respect_modes(self):
        for mode, expected_bg, expected_surface, expected_pos, expected_neg in (
            ("dark", "#0B0E14", "#121721", "#10B981", "#EF4444"),
            ("light", "#F1F5F9", "#FFFFFF", "#059669", "#DC2626"),
        ):
            focus_rule = theme.build_focus_ring_rule(mode)
            self.assertIn(":focus", focus_rule)
            self.assertIn(theme.get_theme(mode)["accent_cyan"], focus_rule)

            hero_qss = theme.build_hero_card_qss(mode, object_name="HeroCard")
            self.assertIn("QFrame#HeroCard", hero_qss)
            self.assertIn(expected_surface, hero_qss)
            self.assertIn("border-top:", hero_qss)
            self.assertIn("border-radius: 14px", hero_qss)

            ledger_qss = theme.build_ledger_card_qss(mode, object_name="LedgerCard")
            self.assertIn("QFrame#LedgerCard", ledger_qss)
            self.assertIn(expected_surface, ledger_qss)
            self.assertIn("border-radius: 14px", ledger_qss)

            primary_qss = theme.build_primary_btn_qss(mode)
            self.assertIn(theme.get_theme(mode)["accent_blue"], primary_qss)
            self.assertIn("border-radius: 8px", primary_qss)
            self.assertIn(":focus", primary_qss)
            self.assertIn(":disabled", primary_qss)

            ghost_qss = theme.build_ghost_btn_qss(mode)
            self.assertIn("border-radius: 8px", ghost_qss)
            self.assertIn(":focus", ghost_qss)

            search_qss = theme.build_search_trigger_qss(mode)
            self.assertIn(theme.get_theme(mode)["bg_input"], search_qss)
            self.assertIn("border-radius: 8px", search_qss)
            self.assertIn(":focus", search_qss)

            pos_pill = theme.build_pill_qss("positive", mode)
            neg_pill = theme.build_pill_qss("negative", mode)
            rnd_pill = theme.build_pill_qss("cyan", mode, rounded=True)
            neutral_pill = theme.build_pill_qss("neutral", mode)
            self.assertIn(expected_pos, pos_pill)
            self.assertIn(expected_neg, neg_pill)
            self.assertIn("border-radius: 6px", pos_pill)
            self.assertIn("border-radius: 999px", rnd_pill)
            self.assertIn(theme.get_theme(mode)["ghost_bg"], neutral_pill)
            self.assertIn(expected_bg, theme.build_main_window_qss(mode))

    def test_zero_static_dark_constants_imported_outside_theme(self):
        ui_dir = Path(__file__).resolve().parents[2] / "ui"
        offenders = []
        for py_file in sorted(ui_dir.glob("*.py")):
            if py_file.name == "theme.py":
                continue
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and (node.module or "").endswith("theme"):
                    for alias in node.names:
                        if alias.name in _FORBIDDEN_STATIC_DARK_CONSTANTS:
                            offenders.append(f"{py_file.name}:{node.lineno} imports {alias.name}")
        self.assertEqual(offenders, [], f"Forbidden static dark constant imports found: {offenders}")


if __name__ == "__main__":
    unittest.main()
