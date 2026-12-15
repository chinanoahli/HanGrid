"""Check HarfBuzz layout of base and NF faces from an SC+JP Regular build."""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from fontTools import unicodedata
from fontTools.pens.boundsPen import BoundsPen
from fontTools.ttLib import TTFont

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from han_grid.cells import target_advance  # noqa: E402
from han_grid.geometry import font_cell_policy  # noqa: E402
from han_grid.io import font_metadata  # noqa: E402

LANGUAGES = ("", "zh-Hans", "zh-Hant", "zh-HK", "ja", "ko")


def shape(path, text, *options):
    command = ["hb-shape", str(path), text, "--no-glyph-names", "-O", "json", *options]
    return json.loads(subprocess.check_output(command, text=True))


def cell_policy(path):
    with TTFont(path) as font:
        # Fonts built before the cell policy used one-cell curly quotes.
        return font_cell_policy(font_metadata(font)) or "narrow"


def check_cell_widths(path, policy=None):
    """Shape every encoded character alone, in each regional language."""
    policy = policy or cell_policy(path)
    with TTFont(path) as font:
        expected = {cp: target_advance(cp, policy) for cp in font.getBestCmap()}
    # A lone combining character gains a dotted circle from HarfBuzz.
    lines = [
        (cp, width)
        for cp, width in sorted(expected.items())
        if width not in (None, 0)
        and chr(cp) not in "\n\r\x0b\x0c\x85"
        and not unicodedata.category(chr(cp)).startswith("M")
    ]
    with TemporaryDirectory() as temporary:
        text = Path(temporary) / "characters.txt"
        text.write_text("\n".join(chr(cp) for cp, _ in lines) + "\n", encoding="utf-8")
        for language in LANGUAGES:
            command = [
                "hb-shape",
                str(path),
                f"--text-file={text}",
                "--no-glyph-names",
                "--no-clusters",
                "--show-extents",
                "-O",
                "json",
            ]
            if language:
                command.append(f"--language={language}")
            # The JSON output has one array per line, separated by newlines.
            output = subprocess.check_output(command, text=True).splitlines()
            if len(output) != len(lines):
                raise ValueError(f"{path.name}: hb-shape returned {len(output)} lines for {len(lines)}")
            problems = []
            for (cp, width), line in zip(lines, output):
                glyphs = json.loads(line)
                advance = sum(glyph["ax"] for glyph in glyphs)
                ink = [(glyph["xb"], glyph["xb"] + glyph["w"]) for glyph in glyphs if glyph["w"]]
                if advance != width:
                    problems.append(f"U+{cp:04X} {chr(cp)} advance {advance}, expected {width}")
                elif ink and policy == "wide" and width == 500 and max(right for _, right in ink) > 2 * width:
                    problems.append(f"U+{cp:04X} {chr(cp)} ink reaches the next character")
            if problems:
                raise ValueError(
                    f"{path.name} [{language or 'default'}]: {len(problems)} cell-width errors: "
                    + "; ".join(problems[:8])
                )
    return len(lines)


def check_curly_quotes(path):
    policy = cell_policy(path)
    with TTFont(path) as font:
        glyph_set = font.getGlyphSet()
        for quote in "“”‘’":
            cell = target_advance(ord(quote), policy)
            ordinary, following = shape(path, quote + "A")
            pen = BoundsPen(glyph_set)
            glyph_set[font.getGlyphName(ordinary["g"])].draw(pen)
            left, _, right, _ = pen.bounds
            if not (0 <= left + ordinary["dx"] < right + ordinary["dx"] <= cell):
                raise ValueError(f"{path.name}: U+{ord(quote):04X} ink [{left}, {right}] escapes its {cell}-unit cell")
            if (ordinary["ax"], following["ax"], following["dx"]) != (cell, 500, 0):
                raise ValueError(f"{path.name}: U+{ord(quote):04X} shifts the following letter")
            (halfwidth,) = shape(path, quote + "\ufe00")
            (fullwidth,) = shape(path, quote + "\ufe01")
            (featured,) = shape(path, quote, "--features=fwid")
            if (halfwidth["ax"], fullwidth["ax"], featured["ax"]) != (500, 1000, 1000):
                raise ValueError(f"{path.name}: U+{ord(quote):04X} has incorrect width variants")
            default = halfwidth if cell == 500 else fullwidth
            if (ordinary["g"], featured["g"]) != (default["g"], fullwidth["g"]):
                raise ValueError(f"{path.name}: U+{ord(quote):04X} selects the wrong variant")


def check(path):
    check_curly_quotes(path)
    checked = check_cell_widths(path)
    print(f"{path.name}: {checked} characters match the {cell_policy(path)} cell policy in {len(LANGUAGES)} languages")
    heart = target_advance(ord("♥"), cell_policy(path))
    tests = (
        ("x\u0304A", [500, 0, 500]),
        ("あて", [1000, 1000]),
        ("A♥B", [500, heart, 500]),
        ("\uffa1\u3131", [500, 1000]),
    )
    for text, expected in tests:
        advances = [glyph["ax"] for glyph in shape(path, text)]
        if advances != expected:
            raise ValueError(f"{path.name}: {text!r} advances {advances}, expected {expected}")
    letter, mark, _ = shape(path, "x\u0304A")
    with TTFont(path) as font:
        glyph_set = font.getGlyphSet()
        mark_pen = BoundsPen(glyph_set)
        glyph_set[font.getGlyphName(mark["g"])].draw(mark_pen)
        left, bottom, right, _ = mark_pen.bounds
        start = letter["ax"] + mark["dx"]
        letter_pen = BoundsPen(glyph_set)
        glyph_set[font.getGlyphName(letter["g"])].draw(letter_pen)
        if not (0 <= start + left < start + right <= 500 and bottom + mark["dy"] > letter_pen.bounds[3]):
            raise ValueError(f"{path.name}: combining macron is not above its base letter")
    glyphs = shape(path, "。骨", "--direction=ttb", "--language=ja")
    if [(glyph["dy"], glyph["ay"]) for glyph in glyphs] != [(-880, -1000)] * 2:
        raise ValueError(f"{path.name}: incorrect Japanese vertical positions")
    print(f"PASS {path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fonts", type=Path, nargs="+")
    parser.add_argument("--quotes-only", action="store_true")
    parser.add_argument("--widths-only", action="store_true", help="Only shape every character for its cell width")
    args = parser.parse_args()
    try:
        for font in args.fonts:
            if args.quotes_only:
                check_curly_quotes(font)
                print(f"PASS {font}")
            elif args.widths_only:
                checked = check_cell_widths(font)
                print(f"PASS {font} ({checked} characters)")
            else:
                check(font)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")
