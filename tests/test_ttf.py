import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from fontTools.fontBuilder import FontBuilder
from fontTools.pens.t2CharStringPen import T2CharStringPen
from fontTools.ttLib import TTFont, newTable

from han_grid.ttf import DROPOUT_PREP, GASP_RANGES, convert

from test_han_grid import make_font


def make_cff2(path):
    """Turn the shared TrueType fixture into a static CFF2 font with VORG."""
    ttf = path.with_suffix(".source.ttf")
    make_font(ttf)
    with TTFont(ttf) as font:
        glyph_set = font.getGlyphSet()
        strings = {}
        for name in font.getGlyphOrder():
            pen = T2CharStringPen(None, glyph_set)
            glyph_set[name].draw(pen)
            strings[name] = pen.getCharString()
        del font["glyf"]
        del font["loca"]
        font.sfntVersion = "OTTO"
        builder = FontBuilder(font=font)
        builder.setupCFF2(strings)
        builder.setupMaxp()
        font["post"].formatType = 3.0
        vorg = font["VORG"] = newTable("VORG")
        vorg.majorVersion, vorg.minorVersion = 1, 0
        vorg.defaultVertOriginY = 880
        vorg.VOriginRecords = {}
        font.save(path)


class TrueTypeConversionTests(unittest.TestCase):
    def test_unhinted_output_declares_smoothing_and_dropout_control(self):
        with TemporaryDirectory() as temporary:
            source, output = Path(temporary) / "source.otf", Path(temporary) / "output.ttf"
            make_cff2(source)
            convert(source, output)
            with TTFont(output) as font:
                self.assertEqual(font["gasp"].gaspRange, GASP_RANGES)
                self.assertEqual(font["prep"].program.getBytecode(), DROPOUT_PREP)
                self.assertGreaterEqual(font["maxp"].maxStackElements, 2)
                self.assertNotIn("fpgm", font)


if __name__ == "__main__":
    unittest.main()
