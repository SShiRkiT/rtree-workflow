"""Exercise mother-repository asset tracking through real Git clones."""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from rtree_workflow import rtree_validate

_REPO = Path(__file__).resolve().parents[1]
_ASSET = ".rtree/.scratch/.gitignore"
_KEEP = ".rtree/.scratch/.gitkeep"
_MANIFEST = ".rtree/.manifest.json"
_NOTE = ".rtree/.scratch/notes.md"
_OUTPUT = ".rtree/.scratch/.tmp/output.txt"
_MISSING_ASSET = f"缺少受管资产：{_ASSET}"


@unittest.skipIf(shutil.which("git") is None, "Git executable not available")
class CumulativeAssetsTests(unittest.TestCase):
    """Verify the delivered ignore rules without committing this worktree."""

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory(prefix="rtree-assets-")
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.assertNotIn(_REPO, self.root.parents)
        self.source = self.root / "source"
        self.source.mkdir()
        self.clone = self.root / "clone"
        self.canonical = (_REPO / "templates" / _ASSET).read_bytes()
        self._git(self.source, "init", "--template=", "-b", "rtree-workflow")

    def _git(
        self, root: Path, *args: str, check: bool = True,
    ) -> subprocess.CompletedProcess[bytes]:
        """Run Git with local test identity, hooks, and stable checkout bytes."""
        return subprocess.run(
            [
                "git", "-C", str(root),
                "-c", "user.name=Rtree Asset Test",
                "-c", "user.email=assets@localhost",
                "-c", "commit.gpgsign=false",
                "-c", "core.hooksPath=.git/hooks",
                "-c", "core.autocrlf=false",
                *args,
            ],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            check=check,
        )

    def _prepare(self, *, legacy: bool) -> None:
        ignore = (_REPO / ".gitignore").read_bytes()
        if legacy:
            ignore = b"".join(
                line for line in ignore.splitlines(keepends=True)
                if line.rstrip(b"\r\n") != b"!.rtree/.scratch/.gitignore"
            )
        files = {
            ".gitignore": ignore,
            _MANIFEST: (_REPO / _MANIFEST).read_bytes(),
            _ASSET: self.canonical,
            _KEEP: b"",
            _NOTE: b"private scratch note\n",
            _OUTPUT: b"temporary output\n",
        }
        for name, content in files.items():
            target = self.source / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)

    def _clone_committed(self) -> set[str]:
        self._git(self.source, "commit", "-m", "Verify managed asset tracking")
        self._git(
            self.root, "clone", "--template=", "--no-hardlinks",
            str(self.source), str(self.clone),
        )
        return set(self._git(self.clone, "ls-files").stdout.decode().splitlines())

    def _assert_private_files_absent(self, tracked: set[str]) -> None:
        for name in (_NOTE, _OUTPUT):
            with self.subTest(path=name):
                ignored = self._git(
                    self.source, "check-ignore", "--quiet", name, check=False,
                )
                self.assertEqual(ignored.returncode, 0, ignored.stderr)
                self.assertNotIn(name, tracked)
                self.assertFalse((self.clone / name).exists())
        self.assertIn(_KEEP, tracked)
        self.assertEqual((self.clone / _KEEP).read_bytes(), b"")

    def test_legacy_rules_reject_asset_and_clone_loses_it(self) -> None:
        self._prepare(legacy=True)
        ignored = self._git(self.source, "check-ignore", "-v", _ASSET)
        self.assertIn(b".gitignore:2:.rtree/.scratch/*\t", ignored.stdout)
        rejected = self._git(self.source, "add", "--", _ASSET, check=False)
        self.assertEqual(rejected.returncode, 1, rejected.stderr)
        self.assertIn(b"ignored", rejected.stderr)
        self._git(self.source, "add", "--", ".gitignore", _MANIFEST, _KEEP)
        tracked = self._clone_committed()
        self.assertNotIn(_ASSET, tracked)
        self.assertFalse((self.clone / _ASSET).exists())
        self._assert_private_files_absent(tracked)
        errors = rtree_validate(self.clone)["errors"]
        self.assertIn(_MISSING_ASSET, errors, errors)
        print(
            "RED legacy: add exit=1; clone asset missing; "
            f"validator={_MISSING_ASSET}; "
            f"source={ignored.stdout.decode().strip()}",
            flush=True,
        )

    def test_delivered_rules_preserve_canonical_asset_in_clone(self) -> None:
        self.assertEqual((_REPO / _ASSET).read_bytes(), self.canonical)
        self._prepare(legacy=False)
        allowed = self._git(
            self.source, "check-ignore", "--quiet", _ASSET, check=False,
        )
        self.assertEqual(allowed.returncode, 1, allowed.stderr)
        sources = self._git(
            self.source, "check-ignore", "-v", _ASSET, _NOTE, _OUTPUT,
        )
        self._git(
            self.source, "add", "--", ".gitignore", _MANIFEST, _KEEP, _ASSET,
        )
        tracked = self._clone_committed()
        self.assertEqual(tracked, {".gitignore", _MANIFEST, _KEEP, _ASSET})
        self.assertEqual((self.clone / _ASSET).read_bytes(), self.canonical)
        self.assertEqual(
            (self.clone / _MANIFEST).read_bytes(),
            (_REPO / _MANIFEST).read_bytes(),
        )
        self._assert_private_files_absent(tracked)
        errors = rtree_validate(self.clone)["errors"]
        self.assertNotIn(_MISSING_ASSET, errors, errors)
        print(
            "GREEN delivered: add exit=0; clone bytes exact; "
            "gitkeep retained; notes/output untracked; required asset found; "
            f"sources={sources.stdout.decode().strip()}",
            flush=True,
        )
