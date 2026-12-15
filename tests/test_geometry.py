"""Regression checks for the previously observed quote and icon overlaps."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont

from han_grid.geometry import audit_geometry, outline_bounds, size_nerd_icons

from test_han_grid import make_font


def add_glyph(font, cp, left, right, width):
    name = f"uni{cp:04X}"
    pen = TTGlyphPen(None)
    pen.moveTo((left, 0))
    pen.lineTo((right, 0))
    pen.lineTo((right, 500))
    pen.lineTo((left, 500))
    pen.closePath()
    order = [*font.getGlyphOrder(), name]
    font["glyf"][name] = pen.glyph()
    font.setGlyphOrder(order)
    font["hmtx"][name] = width, left
    font["vmtx"][name] = 1000, 0
    for table in font["cmap"].tables:
        if table.isUnicode():
            table.cmap[cp] = name


class GeometryTests(unittest.TestCase):
    def test_quote_ink_outside_first_cell_rejects_a_valid_advance(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "input.ttf"
            make_font(path)
            with TTFont(path) as font:
                add_glyph(font, 0x201C, 624, 963, 500)
                result = audit_geometry(font)
                self.assertEqual(result["checked"], len(font.getGlyphOrder()))
                self.assertEqual(result["quote_cell"], 1)
                # The fixture also has a visible combining mark with zero advance.
                self.assertEqual(result["zero_advance_ink"], 1)
                with self.assertRaisesRegex(ValueError, "U\\+201C escapes"):
                    audit_geometry(font, strict_quotes=True)

    def test_resize_only_new_icons_keep_outline_and_connector(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "patched.ttf"
            make_font(path)
            with TTFont(path) as font:
                # Settings icon, typical narrow icon, Powerline, pre-existing PUA.
                for cp, left, right in (
                    (0xF013, 0, 872),
                    (0xF014, 10, 470),
                    (0xE0B0, -30, 500),
                    (0xE0C2, 1, 1025),
                    (0xE123, 0, 900),
                ):
                    add_glyph(font, cp, left, right, 500)
                # A new PUA alias must not give ordinary text a wider advance.
                for table in font["cmap"].tables:
                    table.cmap[0xE124] = "uni0041"
                font.save(path)
            result = size_nerd_icons(path, {0xE123, ord("A")})
            self.assertEqual(result["nerd_icons"]["adjusted"], 2)
            self.assertEqual(result["nerd_icons"]["separator_glyphs"], 1)
            with TTFont(path) as font:
                cmap = font.getBestCmap()
                for cp, expected in (
                    (0xF013, 1000),
                    (0xF014, 500),
                    (0xE0B0, 500),
                    (0xE0C2, 1000),
                    (0xE123, 500),
                    (ord("A"), 500),
                    (0xE124, 500),
                ):
                    self.assertEqual(font["hmtx"][cmap[cp]][0], expected)
                self.assertEqual(outline_bounds(font.getGlyphSet(), cmap[0xF013]), (0, 0, 872, 500))


class NewCharacterFittingTests(unittest.TestCase):
    def test_patcher_symbols_follow_the_cell_policy(self):
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / "Example.ttf"
            make_font(path)
            with TTFont(path) as font:
                original = set(font.getBestCmap())
                add_glyph(font, 0x276F, 256, 744, 1000)  # ❯ is neutral: one cell
                add_glyph(font, 0x2630, 50, 450, 500)  # ☰ is wide: two cells
                font.save(path)
            summary = size_nerd_icons(path, original, cell_policy="wide")
            self.assertEqual(summary["nerd_icons"]["fitted_new_characters"], 2)
            with TTFont(path) as font:
                cmap, glyphs = font.getBestCmap(), font.getGlyphSet()
                narrow, wide = cmap[0x276F], cmap[0x2630]
                self.assertEqual(font["hmtx"][narrow][0], 500)
                left, _, right, _ = outline_bounds(glyphs, narrow)
                self.assertTrue(0 <= left and right <= 500)
                self.assertAlmostEqual((left + right) / 2, 250, delta=2)
                self.assertEqual(font["hmtx"][wide][0], 1000)
                left, _, right, _ = outline_bounds(glyphs, wide)
                self.assertAlmostEqual((left + right) / 2, 500, delta=2)
