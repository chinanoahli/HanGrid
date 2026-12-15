import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from fontTools.ttLib import TTFont

from han_grid.cells import target_advance, validate_policy, verify_cell_widths, width_mismatches

from test_han_grid import make_font


class CellPolicyTests(unittest.TestCase):
    def test_cjk_and_alphanumerics(self):
        for policy in ("wide", "narrow"):
            self.assertEqual(target_advance(ord("A"), policy), 500)
            self.assertEqual(target_advance(ord("中"), policy), 1000)
            self.assertEqual(target_advance(0x3001, policy), 1000)  # 、
            self.assertEqual(target_advance(0xFF01, policy), 1000)  # ！
            self.assertEqual(target_advance(0xFF71, policy), 500)  # ｱ
            self.assertEqual(target_advance(0x31B4, policy), 1000)  # Bopomofo extension
            self.assertEqual(target_advance(0x0301, policy), 0)
            self.assertIsNone(target_advance(0xE0A0, policy))  # Powerline
            self.assertIsNone(target_advance(0x1161, policy))  # conjoining jamo

    def test_ambiguous_punctuation_follows_policy(self):
        for char in "“”‘’—…•·※×°←①■●§":
            self.assertEqual(target_advance(ord(char), "wide"), 1000, char)
            self.assertEqual(target_advance(ord(char), "narrow"), 500, char)

    def test_ambiguous_letters_and_latin_numbers_stay_narrow(self):
        for char in "àéāαΩЖ²½":
            self.assertEqual(target_advance(ord(char), "wide"), 500, char)
        # Bopomofo tone marks are modifier letters used with CJK text.
        self.assertEqual(target_advance(0x02C7, "wide"), 1000)

    def test_neutral_symbols_are_one_cell(self):
        # Terminals always give these one column, whatever the font says.
        for char in "◦▪⌘⦿☀":
            self.assertEqual(target_advance(ord(char), "wide"), 500, char)

    def test_unknown_policy(self):
        with self.assertRaisesRegex(ValueError, "wide or narrow"):
            validate_policy("auto")

    def test_verification_reports_mismatches(self):
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / "Example.ttf"
            make_font(path)
            with TTFont(path) as font:
                verify_cell_widths(font, "wide")
                glyph = font.getBestCmap()[ord("A")]
                font["hmtx"][glyph] = (1000, 50)
                self.assertEqual(width_mismatches(font, "wide"), [(ord("A"), 1000, 500)])
                with self.assertRaisesRegex(ValueError, "U\\+0041 1000->500"):
                    verify_cell_widths(font, "wide")


if __name__ == "__main__":
    unittest.main()
