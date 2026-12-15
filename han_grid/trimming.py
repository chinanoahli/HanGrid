"""CJK-only pruning with layout closure, UVS retention and auditable provenance."""

import copy
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from fontTools import subset
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.ttLib import TTFont

from .geometry import audit_geometry, font_cell_policy
from .io import font_record, new_manifest, sha256, stamp_font, temporary_output, write_json
from .merge import variation_sequences
from .naming import filename
from .validation import check_base_font, coverage_digest, validate_identity, variation_advances
from .windows import ALIASES, is_cjk, load_whitelist, unicode_coverage


def cjk_selection(font, allowed):
    """Choose retained code points and UVS, and drop rejected UVS from cmap 14.

    Rejected sequences are removed before layout closure so they cannot pull
    unwanted glyphs back in.
    """
    keep = {cp for cp in unicode_coverage(font) if not is_cjk(cp) or cp in allowed}
    sequences = {
        pair: glyph for pair, glyph in variation_sequences(font).items() if not is_cjk(pair[0]) or pair[0] in allowed
    }
    for table in font["cmap"].tables:
        if table.format == 14:
            table.uvsDict = {
                selector: [(cp, glyph) for cp, glyph in entries if (cp, selector) in sequences]
                for selector, entries in table.uvsDict.items()
            }
    return keep, sequences


def retention_subsetter(keep, sequences, final=False):
    """Subsetter that keeps code points, UVS glyphs and their layout closure."""
    options = subset.Options(
        layout_features=["*"],
        layout_closure=True,
        name_IDs=["*"],
        name_languages=["*"],
        name_legacy=True,
        notdef_outline=True,
        recalc_average_width=False,
    )
    if final:
        options.legacy_cmap = True
        options.drop_tables += ["DSIG"]
    selection = subset.Subsetter(options=options)
    selection.populate(
        unicodes=keep | {selector for _, selector in sequences},
        glyphs=[glyph for glyph in sequences.values() if glyph is not None],
    )
    return selection


def drop_unkept_aliases(font, keep):
    """Remove ordinary cmap aliases that survived only through a kept UVS glyph."""
    for table in font["cmap"].tables:
        if table.isUnicode() and table.format != 14:
            table.cmap = {cp: glyph for cp, glyph in table.cmap.items() if cp in keep}


def trim_file(source, destination, allowed):
    with TTFont(source, recalcTimestamp=False) as font:
        before = unicode_coverage(font)
        before_tables = {
            (table.platformID, table.platEncID, table.language, table.format): table.cmap.copy()
            for table in font["cmap"].tables
            if table.isUnicode() and table.format != 14
        }
        sequence_widths_all = variation_advances(font)
        keep, sequences = cjk_selection(font, allowed)
        sequence_widths = {pair: width for pair, width in sequence_widths_all.items() if pair in sequences}
        metrics = {cp: font["hmtx"][glyph][0] for cp, glyph in font.getBestCmap().items() if cp in keep}
        glyphs = font.getGlyphSet()
        non_cjk_outlines = {}
        for cp in keep:
            if not is_cjk(cp) and cp in font.getBestCmap():
                pen = DecomposingRecordingPen(glyphs)
                glyphs[font.getBestCmap()[cp]].draw(pen)
                non_cjk_outlines[cp] = pen.value
        count = font["maxp"].numGlyphs
        retention_subsetter(keep, sequences, final=True).subset(font)
        # Explicit UVS glyph retention may retain ordinary cmap aliases of the
        # same glyph. Remove those aliases without removing the variation glyph.
        drop_unkept_aliases(font, keep)
        for table in font["cmap"].tables:
            key = table.platformID, table.platEncID, table.language, table.format
            if key in before_tables and table.format != 14:
                expected = {cp: glyph for cp, glyph in before_tables[key].items() if cp in keep}
                if table.cmap != expected:
                    raise ValueError(f"CJK trim changed retained mappings in cmap {key}")
        font["OS/2"].recalcUnicodeRanges(font)
        if "CFF2" in font and {"vhea", "vmtx"} <= set(font.keys()):
            from .merge import recalc_geometry

            recalc_geometry(font)
        with temporary_output(destination) as temporary:
            font.save(temporary)
            with TTFont(temporary) as result:
                if unicode_coverage(result) != keep:
                    raise ValueError(
                        f"CJK trim changed coverage: lost {sorted(keep - unicode_coverage(result))[:8]}, added {sorted(unicode_coverage(result) - keep)[:8]}"
                    )
                if set(variation_sequences(result)) != set(sequences):
                    raise ValueError("CJK trim changed retained variation sequences")
                if variation_advances(result) != sequence_widths:
                    raise ValueError("CJK trim changed variation advances")
                if any(result["hmtx"][result.getBestCmap()[cp]][0] != width for cp, width in metrics.items()):
                    raise ValueError("CJK trim changed character advances")
                glyphs = result.getGlyphSet()
                for cp, expected in non_cjk_outlines.items():
                    pen = DecomposingRecordingPen(glyphs)
                    glyphs[result.getBestCmap()[cp]].draw(pen)
                    if pen.value != expected:
                        raise ValueError(f"CJK trim changed non-CJK outline U+{cp:04X}")
                check_base_font(result, temporary, allow_filtered=True)
                return {
                    "before_glyphs": count,
                    "after_glyphs": result["maxp"].numGlyphs,
                    "removed_codepoints": len(before - keep),
                    "retained_codepoints": len(keep),
                }


def trim_identity(identity, catalog_info, summary, source_sha):
    identity = copy.deepcopy(identity)
    identity["windows_trim"] = {**catalog_info, **summary, "source_sha256": source_sha}
    if not identity["group"].endswith("-WinTrim"):
        identity["group"] += "-WinTrim"
    return identity


def trim_one(source, destination, identity, allowed, info, source_sha, output):
    """Subset, record and validate one font before publishing its destination."""
    with temporary_output(destination) as temporary:
        summary = trim_file(source, temporary, allowed)
        identity = trim_identity(identity, info, summary, source_sha)
        with TTFont(temporary) as font:
            identity["coverage_digest"] = coverage_digest(font)
            identity["glyph_geometry"] = audit_geometry(
                font,
                strict_quotes=identity.get("glyph_geometry", {}).get("strict_quotes", False),
                cell_policy=font_cell_policy(identity),
            )
        stamp_font(temporary, identity)
    return font_record(destination, output, identity), summary


def trim_fonts(paths, output, catalog, jobs=1):
    report = new_manifest("trim-windows")
    manifest = Path(output) / "trim-manifest.json"
    planned = []
    whitelists = {}
    sources = [Path(path).resolve() for path in paths]
    for source in sources:
        identity = validate_identity(source, require_subset=False)
        full = identity["coverage"] == "pan-cjk"
        key = () if full else tuple(sorted({ALIASES.get(region, region) for region in identity["languages"]}))
        if key not in whitelists:
            whitelists[key] = load_whitelist(catalog, identity["languages"], full)
        allowed, info = whitelists[key]
        source_sha = sha256(source)
        provisional = trim_identity(identity, info, {}, source_sha)
        extension = source.suffix.lower()
        destination = Path(output) / provisional["group"] / "base" / extension[1:] / filename(provisional, extension)
        from .io import check_destination, same_output

        check_destination(destination, output)
        if any(same_output(destination, original) for original in sources):
            raise ValueError("Trim requires a separate output path; input will not be overwritten")
        if any(same_output(destination, item[1]) for item in planned):
            raise ValueError("Duplicate trim destination; select one font per style and format")
        planned.append((source, destination, identity, allowed, info, source_sha))
    write_json(manifest, report)
    with ProcessPoolExecutor(max_workers=max(1, min(jobs, len(planned) or 1))) as pool:
        futures = {pool.submit(trim_one, *item, str(output)): item for item in planned}
        for future in as_completed(futures):
            source = futures[future][0]
            try:
                record, summary = future.result()
                report["fonts"].append(record)
                print(
                    f'Trimmed {source.name}: {summary["before_glyphs"]} -> {summary["after_glyphs"]} glyphs', flush=True
                )
            except Exception as error:  # Record every per-font failure and keep going.
                report["failures"].append({"input": str(source), "error": f"{type(error).__name__}: {error}"})
            report["fonts"].sort(key=lambda entry: entry["path"])
            write_json(manifest, report)
    # Retain upstream license text even when inputs were copied from their original directory.
    import shutil

    for name in ("OFL-SourceHanSans.txt", "OFL-SourceHanMono.txt"):
        target = Path(output) / name
        if not target.exists():
            shutil.copyfile(Path(__file__).parent / "licenses" / name, target)
    return report, manifest
