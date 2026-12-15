"""Build pinned source faces, retain requested formats, and emit integrity-checked manifests."""

import hashlib
import json
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from fontTools.ttLib import TTFont

from . import __version__ as tool_version
from .cells import POLICY_VERSION as CELL_POLICY_VERSION
from .cells import verify_cell_widths
from .geometry import audit_geometry
from .io import SCHEMA, check_destination, font_record, new_manifest, sha256, stamp_font, write_json
from .merge import FaceSpec, build_face, verify_terminal_grid
from .naming import filename as output_filename
from .regions import PUBLIC_REGIONS
from .sources import copy_licenses, load_sources
from .ttf import convert
from .validation import coverage_digest, default_region, group_name, normalize_regions


@dataclass(frozen=True)
class FaceTask:
    """One standalone face requested by ``han-grid build``."""

    workspace: Path
    lock: dict
    output: Path
    languages: list
    preferred: str
    full: bool
    weight: str
    italic: bool
    formats: str
    family_base: str
    version: str
    compare: bool = False
    trim_windows: bool = False
    catalog: Path | None = None
    braille: str = "circle"
    cell_policy: str = "wide"

    def failure(self, error):
        return {
            "languages": self.languages,
            "default_region": self.preferred,
            "weight": self.weight,
            "italic": self.italic,
            "error": str(error),
        }


def face_task(task):
    workspace, output, lock = Path(task.workspace), Path(task.output), task.lock
    languages, preferred, full = task.languages, task.preferred, task.full
    weight, italic, formats = task.weight, task.italic, task.formats
    family_base, version, trim_windows = task.family_base, task.version, task.trim_windows
    braille, cell_policy = task.braille, task.cell_policy
    coverage = "pan-cjk" if full else "subset"
    group = group_name(languages, preferred, coverage, family_base)
    if trim_windows:
        group += "-WinTrim"
    group_directory = output / group
    check_destination(group_directory, output)
    group_directory.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".face-", dir=group_directory) as temporary:
        temporary = Path(temporary)
        allowed = None
        if trim_windows:
            from .windows import load_whitelist

            allowed, catalog_info = load_whitelist(task.catalog, languages, full)
        spec = FaceSpec(
            sans_repo=workspace / lock["sans"]["repository"],
            sans_ref=lock["sans"]["commit"],
            mono_repo=workspace / lock["mono"]["repository"],
            mono_ref=lock["mono"]["commit"],
            region=PUBLIC_REGIONS[preferred],
            weight=weight,
            italic=italic,
            version=version,
            outline_format="cff2",
            compare_outlines=task.compare,
            regional_subset=not full,
            selected_regions=None if full else tuple(PUBLIC_REGIONS[region] for region in languages),
            family_name=family_base,
            capacity_whitelist=None if allowed is None else frozenset(allowed),
            cell_policy=cell_policy,
        )
        filename, summary = build_face(spec, temporary)
        source_summary = summary
        otf = temporary / filename
        formats = ("otf", "ttf") if formats == "both" else (formats,)
        metadata = {
            "schema": SCHEMA,
            "producer": "han-grid",
            "tool_version": tool_version,
            "coverage": coverage,
            "languages": languages,
            "default_region": preferred,
            "group": group,
            "family_base": family_base,
            "version": version,
            "nerd": False,
            "weight": weight,
            "italic": italic,
            "sources": lock,
            "cell_widths": {"policy": cell_policy, "version": CELL_POLICY_VERSION},
            "source_summary": {key: value for key, value in summary.items() if not isinstance(value, (list, dict))},
        }
        if trim_windows:
            from .trimming import trim_file

            source_sha = sha256(otf)
            summary = trim_file(otf, otf, allowed)
            summary["removed_codepoints"] += source_summary["capacity_trimmed_codepoints"]
            metadata["windows_trim"] = {**catalog_info, **summary, "source_sha256": source_sha}
        from .braille import apply

        apply(otf, braille)
        metadata["braille"] = braille
        identity_config = {
            key: metadata[key]
            for key in (
                "coverage",
                "languages",
                "default_region",
                "family_base",
                "version",
                "weight",
                "italic",
                "sources",
                "tool_version",
            )
        }
        metadata["build_id"] = hashlib.sha256(
            json.dumps(
                {
                    **identity_config,
                    "windows_trim": metadata.get("windows_trim"),
                    "braille": braille,
                    "cell_widths": metadata["cell_widths"],
                },
                sort_keys=True,
            ).encode("utf-8")
        ).hexdigest()
        with TTFont(otf) as font:
            metadata["family_name"] = font["name"].getDebugName(16)
            metadata["coverage_digest"] = coverage_digest(font)
            verify_terminal_grid(font, otf, allow_filtered=trim_windows, check_extended=True)
            verify_cell_widths(font, cell_policy, otf.name)

        # TTF conversion uses a transient OTF when only TTF was requested.
        paths = {"otf": otf}
        if "ttf" in formats:
            ttf = otf.with_suffix(".ttf")
            convert(otf, ttf, allow_filtered=trim_windows)
            paths["ttf"] = ttf

        differences = {key: value for key, value in source_summary.items() if isinstance(value, (list, dict))}
        if differences:
            artifact = group_directory / f"{metadata['build_id']}-source-differences.json"
            write_json(artifact, differences)
            metadata["source_differences"] = {
                "sha256": sha256(artifact),
                "counts": {key: len(value) for key, value in differences.items()},
            }
        prepared = []
        for extension in formats:
            path = paths[extension]
            with TTFont(path) as font:
                identity = {
                    **metadata,
                    "glyph_geometry": audit_geometry(font, strict_quotes=True, cell_policy=cell_policy),
                }
            stamp_font(path, identity)
            destination = group_directory / "base" / extension / output_filename(metadata, extension)
            check_destination(destination, output)
            destination.parent.mkdir(parents=True, exist_ok=True)
            record = font_record(path, output, identity)
            record["path"] = destination.relative_to(output).as_posix()
            if differences:
                record["source_differences"] = artifact.relative_to(output).as_posix()
            prepared.append((path, destination, record))
        # Finish conversions, metadata and integrity checks for both requested
        # formats before publishing either file.
        records = []
        for path, destination, record in prepared:
            path.replace(destination)
            records.append(record)
    return records


def build_fonts(args, workspace):
    lock = load_sources(workspace)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    languages = normalize_regions(args.languages or ["sc"])
    if args.full:
        if args.languages is not None or args.default_region:
            raise ValueError("--full uses --regions; --languages and --default-region select subset builds")
        regions = normalize_regions(args.regions or ["sc", "tw", "hk", "jp", "kr"])
        profiles = [([region], region) for region in regions]
    else:
        if args.regions:
            raise ValueError("--regions selects full-font default variants; use --languages for subset unions")
        profiles = [(languages, default_region(languages, args.default_region))]
    styles = {"both": (False, True), "upright": (False,), "italic": (True,)}[args.styles]
    weights = list(dict.fromkeys(args.weights))
    comparison_weight = "Regular" if "Regular" in weights else weights[0]
    report = new_manifest("build", lock)
    report["configuration"] = {
        "full": args.full,
        "profiles": profiles,
        "format": args.format,
        "weights": weights,
        "styles": args.styles,
        "family_name": args.family_name,
        "version": args.version,
        "trim_windows": args.trim_windows,
        "braille": args.braille,
        "ambiguous_width": args.ambiguous_width,
    }
    manifest_path = output / "build-manifest.json"
    # Snapshot this operation before publishing any new output, so an older
    # manifest cannot silently describe a partly rebuilt directory.
    write_json(manifest_path, report)
    tasks = [
        FaceTask(
            workspace,
            lock,
            output,
            regions,
            preferred,
            args.full,
            weight,
            italic,
            args.format,
            args.family_name,
            args.version,
            weight == comparison_weight and italic == styles[0],
            args.trim_windows,
            args.windows_catalog,
            args.braille,
            args.ambiguous_width,
        )
        for regions, preferred in profiles
        for weight in weights
        for italic in styles
    ]
    failures = []
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        futures = {pool.submit(face_task, task): task for task in tasks}
        for future in as_completed(futures):
            task = futures[future]
            try:
                report["fonts"].extend(future.result())
            except Exception as error:
                report["failures"].append(task.failure(error))
                failures.append(error)
            report["fonts"].sort(key=lambda entry: entry["path"])
            write_json(manifest_path, report)
    copy_licenses(workspace, lock, output)
    if failures and not getattr(args, "keep_going", False):
        raise ValueError(f"{len(failures)} face(s) failed. See {manifest_path}; completed fonts were retained")
    if failures:
        print(f"{len(failures)} face(s) failed; continuing with {len(report['fonts'])} built fonts", flush=True)
    print(f"Built {len(report['fonts'])} standalone fonts. Manifest: {manifest_path}", flush=True)
    return report, manifest_path
