"""Explicit upstream updates and pinned, read-only build inputs."""

import os
import re
import subprocess
from pathlib import Path

from .io import read_json, temporary_output, write_json
from .merge import CMAP_LANGUAGES, REGIONS, WEIGHTS, git

UPSTREAM = {
    "sans": ("https://github.com/adobe-fonts/source-han-sans.git", "OTF/Japanese/SourceHanSans-Regular.otf"),
    "mono": ("https://github.com/adobe-fonts/source-han-mono.git", "Regular/OTC/SourceHanMono-Regular.otf"),
}


CACHE = Path(".han-grid") / "upstream"
LICENSES = {"sans": "LICENSE.txt", "mono": "LICENSE.md"}
# Checkouts from before 'han-grid fetch', when the sources were submodules.
LEGACY_CHECKOUTS = {"sans": Path("Src/SourceHanSans"), "mono": Path("Src/SourceHanMonoOldVersion")}


def has_objects(repo, commit, sample, key):
    """Return whether a local repository holds the locked font and license blobs."""
    if not (Path(repo) / ".git").exists():
        return False
    try:
        actual = git(repo, "rev-parse", f"{commit}^{{commit}}").decode().strip()
        git(repo, "cat-file", "-e", f"{commit}:{sample}")
        git(repo, "cat-file", "-e", f"{commit}:{LICENSES[key]}")
    except subprocess.CalledProcessError:
        return False
    return actual == commit


def resolve_repository(workspace, key, entry):
    """Prefer the lockfile's repository, then the fetch cache, then a legacy checkout."""
    workspace = Path(workspace)
    sample = UPSTREAM[key][1]
    candidates = [workspace / entry["repository"], workspace / CACHE / key, workspace / LEGACY_CHECKOUTS[key]]
    for repo in dict.fromkeys(path.resolve() for path in candidates):
        if has_objects(repo, entry["commit"], sample, key):
            return repo
    return None


def read_lock(workspace):
    path = Path(workspace) / "han-grid.lock.json"
    if not path.is_file():
        raise ValueError("Missing han-grid.lock.json. Run 'han-grid update' or use the project lockfile")
    lock = read_json(path)
    if lock.get("schema") != 1:
        raise ValueError(f"Unsupported source lockfile: {path}")
    for key in UPSTREAM:
        if not re.fullmatch(r"[0-9a-f]{40}", lock[key]["commit"]):
            raise ValueError(f"{key} must be pinned to an exact Git commit")
    return lock


def load_sources(workspace):
    """Return the lock with each repository resolved to a local object store."""
    workspace = Path(workspace).resolve()
    lock = read_lock(workspace)
    resolved = {"schema": lock["schema"]}
    for key in UPSTREAM:
        entry = dict(lock[key])
        repo = resolve_repository(workspace, key, entry)
        if repo is None:
            raise ValueError(f"Missing {key} source objects. Run 'han-grid fetch' to download the locked fonts")
        entry["repository"] = Path(os.path.relpath(repo, workspace)).as_posix()
        resolved[key] = entry
    return resolved


def latest_tag(url, name):
    output = subprocess.check_output(["git", "ls-remote", "--tags", "--refs", url], text=True, timeout=60)
    versions = []
    for line in output.splitlines():
        tag = line.split("\t", 1)[1].removeprefix("refs/tags/")
        match = re.fullmatch(r"v?(\d+)\.(\d+)(R?)", tag)
        if match:
            major, minor, release = match.groups()
            versions.append(((int(major), int(minor), bool(release)), tag))
    if not versions:
        raise ValueError(f"No version tags found for {name}; specify --{name}-version")
    if name == "sans":
        releases = [entry for entry in versions if entry[1].endswith("R")]
        if releases:
            versions = releases
    return max(versions)[1]


def required_paths(key):
    if key == "sans":
        paths = {"LICENSE.txt"}
        paths.update(
            f"OTF/{directory}/SourceHanSans{suffix}-{weight}.otf"
            for directory, suffix, _, _ in REGIONS.values()
            for weight in WEIGHTS
        )
        paths.update(
            f"SubsetOTF/{locale}/SourceHanSans{locale}-{weight}.otf"
            for locale in CMAP_LANGUAGES.values()
            for weight in WEIGHTS
        )
    else:
        paths = {"LICENSE.md"}
        paths.update(
            f"{weight}/OTC/SourceHanMono{suffix}-{weight}{style}.otf"
            for _, suffix, _, _ in REGIONS.values()
            for weight in WEIGHTS
            for style in ("", "It")
        )
    return paths


def prepare_cache(repo, url):
    repo.mkdir(parents=True, exist_ok=True)
    if not (repo / ".git").exists():
        subprocess.run(["git", "init", "--quiet", str(repo)], check=True, capture_output=True)
    # Fetch metadata first. A release also contains large variable fonts
    # and collections that this tool does not use.
    for option, value in (
        ("remote.origin.url", url),
        ("remote.origin.fetch", "+refs/heads/*:refs/remotes/origin/*"),
        ("remote.origin.promisor", "true"),
        ("remote.origin.partialclonefilter", "blob:none"),
    ):
        subprocess.run(["git", "-C", str(repo), "config", option, value], check=True)


def fetch_snapshot(repo, key, url, ref, label):
    """Partially fetch one commit or tag and only the font files this tool reads."""
    prepare_cache(repo, url)
    subprocess.run(
        [
            "git",
            "-C",
            str(repo),
            "fetch",
            "--quiet",
            "--depth=1",
            "--filter=blob:none",
            "--no-tags",
            "origin",
            ref,
        ],
        check=True,
        timeout=180,
    )
    commit = git(repo, "rev-parse", "FETCH_HEAD^{commit}").decode().strip()
    expected = required_paths(key)
    tree = {}
    for line in git(repo, "ls-tree", "-r", commit).decode().splitlines():
        info, path = line.split("\t", 1)
        tree[path] = info.split()[2]
    missing = expected - tree.keys()
    if missing:
        raise ValueError(f"{key} {label} is missing required files: {', '.join(sorted(missing)[:5])}")
    subprocess.run(
        ["git", "-C", str(repo), "fetch", "--quiet", "--no-tags", "origin", "--stdin"],
        input="\n".join(sorted({tree[path] for path in expected})) + "\n",
        text=True,
        stdout=subprocess.DEVNULL,
        check=True,
        timeout=600,
    )
    environment = {**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_TERMINAL_PROMPT": "0"}
    inventory = subprocess.run(
        ["git", "-C", str(repo), "cat-file", "--batch-check=%(objecttype)"],
        input="\n".join(f"{commit}:{path}" for path in sorted(expected)) + "\n",
        env=environment,
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    if inventory.stdout.splitlines() != ["blob"] * len(expected):
        raise ValueError(f"{key} {label} is missing required local font objects")
    # Keep the snapshot reachable so later Git maintenance cannot prune it.
    git(repo, "update-ref", f"refs/han-grid/{key}", commit)
    return commit


def fetch_sources(workspace):
    """Download the locked upstream snapshots that are not available locally."""
    workspace = Path(workspace)
    lock = read_lock(workspace)
    for key in UPSTREAM:
        entry = lock[key]
        repo = resolve_repository(workspace, key, entry)
        if repo is not None:
            print(f"{key}: {entry['version']} already available in {os.path.relpath(repo, workspace)}")
            continue
        repo = workspace / CACHE / key
        print(f"{key}: fetching {entry['version']} ({entry['commit'][:12]}) from {entry['url']}", flush=True)
        commit = fetch_snapshot(repo, key, entry["url"], entry["commit"], entry["version"])
        if commit != entry["commit"]:
            raise ValueError(f"Fetched {key} commit {commit} does not match the lockfile")
    return load_sources(workspace)


def update_sources(workspace, sans_version=None, mono_version=None):
    workspace = Path(workspace)
    lock = {"schema": 1}
    for key, requested in (("sans", sans_version), ("mono", mono_version)):
        url, _ = UPSTREAM[key]
        version = requested or latest_tag(url, key)
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", version):
            raise ValueError(f"Invalid {key} version tag")
        repo = workspace / CACHE / key
        commit = fetch_snapshot(repo, key, url, f"refs/tags/{version}", f"tag {version}")
        git(repo, "update-ref", f"refs/han-grid/releases/{version}", commit)
        lock[key] = {
            "repository": repo.relative_to(workspace).as_posix(),
            "url": url,
            "version": version,
            "commit": commit,
        }
    # Write only after both upstream snapshots have passed validation.
    write_json(workspace / "han-grid.lock.json", lock)
    return lock


def copy_licenses(workspace, lock, destination):
    for key, source, target in (
        ("sans", "LICENSE.txt", "OFL-SourceHanSans.txt"),
        ("mono", "LICENSE.md", "OFL-SourceHanMono.txt"),
    ):
        entry = lock[key]
        data = git(Path(workspace) / entry["repository"], "show", f"{entry['commit']}:{source}")
        with temporary_output(Path(destination) / target) as temporary:
            temporary.write_bytes(data)
