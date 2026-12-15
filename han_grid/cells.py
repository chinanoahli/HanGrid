"""Terminal cell widths derived from Unicode East Asian Width.

Terminals choose column counts from Unicode data, not from the font, so the
font matches those counts everywhere. Ambiguous (A) characters depend on the
terminal's "ambiguous characters are wide" setting. The ``wide`` policy makes
CJK punctuation and symbols two cells, while letters and Latin numerals in the
ambiguous set stay one cell. The ``narrow`` policy keeps every ambiguous
character at one cell.
"""

from fontTools.unicodedata import category, east_asian_width

CELL = 500
POLICIES = ("wide", "narrow")
DEFAULT_POLICY = "wide"
POLICY_VERSION = 1

# Control, format, surrogate, private-use and unassigned code points keep the
# advance chosen by their producer. Nerd icons size themselves by their ink.
UNCHECKED_CATEGORIES = {"Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp"}
ZERO_WIDTH_CATEGORIES = {"Mn", "Me"}
# Conjoining Hangul vowels and finals compose with a preceding initial.
CONJOINING_JAMO = (range(0x1160, 0x1200), range(0xD7B0, 0xD800))


def validate_policy(policy):
    if policy not in POLICIES:
        raise ValueError(f"Unknown ambiguous-width policy {policy!r}; choose wide or narrow")
    return policy


def target_advance(cp, policy=DEFAULT_POLICY):
    """Return the required advance for a code point, or None when unchecked."""
    char = chr(cp)
    kind = category(char)
    if kind in UNCHECKED_CATEGORIES or any(cp in block for block in CONJOINING_JAMO):
        return None
    if kind in ZERO_WIDTH_CATEGORIES:
        return 0
    width = east_asian_width(char)
    if width in {"W", "F"}:
        return 2 * CELL
    if width != "A" or policy == "narrow":
        return CELL
    # Accented Latin, Greek and Cyrillic letters, and Latin-1 superscripts and
    # fractions, are alphanumerics. Modifier letters such as the Bopomofo tone
    # marks follow the CJK punctuation rule.
    if kind in {"Lu", "Ll", "Lt", "Lo"} or (kind[0] == "N" and cp < 0x2100):
        return CELL
    return 2 * CELL


def width_mismatches(font, policy, limit=None):
    """List encoded characters whose advance differs from the policy."""
    metrics = font["hmtx"].metrics
    problems = []
    for cp, glyph in sorted(font.getBestCmap().items()):
        expected = target_advance(cp, policy)
        if expected is not None and metrics[glyph][0] != expected:
            problems.append((cp, metrics[glyph][0], expected))
            if limit and len(problems) >= limit:
                break
    return problems


def verify_cell_widths(font, policy, name="font"):
    problems = width_mismatches(font, policy, limit=8)
    if problems:
        details = ", ".join(f"U+{cp:04X} {actual}->{expected}" for cp, actual, expected in problems)
        raise ValueError(f"Advances differ from the {policy} cell-width policy in {name}: {details}")


# Synthesized narrow forms keep a small side bearing inside the cell.
CELL_MARGIN = 20
EDGE = 10


def fit_matrix(bounds, width, target):
    """Affine transform that moves an outline from one advance into another.

    Widening keeps the design and centers its advance box. Narrowing keeps
    edge-touching glyphs such as box drawing joined to their neighbors, and
    scales other glyphs uniformly around their ink so circles stay round.
    """
    if bounds is None or target == width:
        return (1, 0, 0, 1, 0, 0)
    left, bottom, right, top = bounds
    if target == 0:
        # With no GPOS attachment, position a mark over the previous cell.
        return (1, 0, 0, 1, -CELL / 2 - (left + right) / 2, 0)
    if target > width:
        return (1, 0, 0, 1, (target - width) / 2, 0)
    if left <= EDGE or right >= width - EDGE:
        return (target / width, 0, 0, 1, 0, 0)
    ink = right - left
    scale = min(1, (target - 2 * CELL_MARGIN) / ink) if ink else 1
    center, middle = (left + right) / 2, (bottom + top) / 2
    half = scale * ink / 2
    position = min(max(center * target / width, CELL_MARGIN + half), target - CELL_MARGIN - half)
    return (scale, 0, 0, scale, position - scale * center, middle - scale * middle)
