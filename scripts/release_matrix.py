"""Print the release build matrix: every combination of the five regions.

Each entry builds one regional union. The default region is the first of
tw, sc, hk, jp, kr that the combination contains. Nerd patching is enabled
unless the Windows-trimmed base font leaves no room for the Nerd glyphs.
"""

import argparse
import json
from itertools import combinations

REGIONS = ("sc", "tw", "hk", "jp", "kr")
DEFAULT_PRIORITY = ("tw", "sc", "hk", "jp", "kr")
# A complete Nerd patch adds up to about 10,630 glyphs, so a base font above
# roughly 54,900 glyphs cannot stay within 65,535. These Windows-trimmed
# unions exceed that in at least one weight and style (measured with Source
# Han Sans 2.005R and Source Han Mono 1.002); the build's capacity preflight
# still guards every other combination.
NO_NERD = {
    frozenset(regions.split())
    for regions in (
        "sc jp kr",  # 55,309 base glyphs
        "sc hk kr",  # 57,010
        "sc tw kr",  # 57,529
        "sc tw hk kr",  # 58,938
        "sc hk jp kr",  # 62,259
        "sc tw jp kr",  # 62,814
        "sc tw hk jp kr",  # 64,170
    )
}


def entries():
    for size in range(1, len(REGIONS) + 1):
        for combination in combinations(REGIONS, size):
            default = next(region for region in DEFAULT_PRIORITY if region in combination)
            yield {
                "languages": " ".join(combination),
                "default_region": default,
                "label": "+".join(region.upper() for region in combination),
                "nerd": frozenset(combination) not in NO_NERD,
            }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pretty", action="store_true")
    args = parser.parse_args()
    print(json.dumps({"include": list(entries())}, indent=2 if args.pretty else None))


if __name__ == "__main__":
    main()
