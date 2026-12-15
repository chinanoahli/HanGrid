import json
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from han_grid.sources import UPSTREAM, load_sources, resolve_repository


def commit_files(repo, files):
    subprocess.run(["git", "init", "--quiet", str(repo)], check=True)
    for path, data in files.items():
        target = repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
    subprocess.run(
        [
            "git",
            "-C",
            str(repo),
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@example.invalid",
            "commit",
            "--quiet",
            "-m",
            "snapshot",
        ],
        check=True,
    )
    return subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()


class SourceResolutionTests(unittest.TestCase):
    def make_workspace(self, root, cache_only=()):
        lock = {"schema": 1}
        for key, (url, sample) in UPSTREAM.items():
            license_name = "LICENSE.txt" if key == "sans" else "LICENSE.md"
            preferred = f"Src/{key}"
            repo = root / (f".han-grid/upstream/{key}" if key in cache_only else preferred)
            commit = commit_files(repo, {sample: b"font", license_name: b"license"})
            lock[key] = {"repository": preferred, "url": url, "version": "1.000", "commit": commit}
        (root / "han-grid.lock.json").write_text(json.dumps(lock), encoding="utf-8")
        return lock

    def test_submodule_is_preferred(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.make_workspace(root)
            lock = load_sources(root)
            self.assertEqual(lock["sans"]["repository"], "Src/sans")
            self.assertEqual(lock["mono"]["repository"], "Src/mono")

    def test_fetch_cache_is_used_without_submodules(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            original = self.make_workspace(root, cache_only=("sans", "mono"))
            lock = load_sources(root)
            self.assertEqual(lock["sans"]["repository"], ".han-grid/upstream/sans")
            self.assertEqual(lock["sans"]["commit"], original["sans"]["commit"])
            # The lockfile itself keeps its preferred repository path.
            saved = json.loads((root / "han-grid.lock.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["sans"]["repository"], "Src/sans")

    def test_legacy_submodule_checkout_is_still_used(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            lock = self.make_workspace(root)
            for key, legacy in (("sans", "Src/SourceHanSans"), ("mono", "Src/SourceHanMonoOldVersion")):
                (root / "Src" / key).rename(root / legacy)
                lock[key]["repository"] = f".han-grid/upstream/{key}"
            (root / "han-grid.lock.json").write_text(json.dumps(lock), encoding="utf-8")
            resolved = load_sources(root)
            self.assertEqual(resolved["mono"]["repository"], "Src/SourceHanMonoOldVersion")

    def test_missing_objects_explain_fetch(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            lock = self.make_workspace(root)
            entry = dict(lock["mono"], commit="0" * 40)
            self.assertIsNone(resolve_repository(root, "mono", entry))
            lock["mono"] = entry
            (root / "han-grid.lock.json").write_text(json.dumps(lock), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "han-grid fetch"):
                load_sources(root)


if __name__ == "__main__":
    unittest.main()
