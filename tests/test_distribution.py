"""Exercise the actual user ZIP and the installed folder outside the repository."""

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SKILL = REPO / "skills" / "spinshift"


def run(script, cwd, *args):
    return subprocess.run(
        [sys.executable, "-B", str(script), *args],
        cwd=cwd,
        capture_output=True,
        encoding="utf-8",
    )


class DistributionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="SpinShift demo ")
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.build = REPO / "tools" / "package.py"
        self.dest = self.home / "Release"
        result = run(self.build, self.home, self.dest)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.archive = Path(result.stdout.strip())
        with zipfile.ZipFile(self.archive) as z:
            self.assertIsNone(z.testzip())
            z.extractall(self.dest)
        self.expanded = self.dest / self.archive.stem
        self.local = self.home / "已安装技能" / "spinshift"
        shutil.copytree(self.expanded / "spinshift", self.local)

    def test_fresh_install(self):
        self.assertEqual(
            {p.name for p in self.expanded.iterdir()}, {"START.txt", "spinshift"}
        )
        self.assertGreater((self.expanded / "START.txt").stat().st_size, 0)
        for f in self.local.rglob("*"):
            if f.is_file():
                self.assertIn(f.suffix, {".md", ".py", ".json", ".txt", ".yaml"})
                self.assertEqual(
                    f.read_bytes(), (SKILL / f.relative_to(self.local)).read_bytes()
                )
        report = run(self.local / "scripts" / "doctor.py", self.home)
        self.assertEqual(report.returncode, 0, report.stderr + report.stdout)
        result = json.loads(report.stdout)
        self.assertTrue(result["native_write"])
        version = result["version"]
        self.assertEqual(self.archive.stem, f"SpinShift-{version}")
        # Local previews can be tested before the public tag exists. Both
        # install paths must still refer to the same documented release.
        releases = set()
        for readme in ("README.md", "README.zh-CN.md"):
            page = (REPO / readme).read_text(encoding="utf-8")
            header = page.splitlines()[2]
            versions = re.findall(r"\d+\.\d+\.\d+(?:-rc\.\d+)?", header)
            self.assertEqual(versions[0], version)
            if "local preview" not in header and "本地候选版" not in header:
                self.assertEqual(versions, [version])
            published = versions[-1]
            releases.add(published)
            self.assertIn(f"/tree/v{published}/skills/spinshift", page)
            self.assertIn(
                f"/releases/download/v{published}/SpinShift-{published}.zip", page
            )

        self.assertEqual(len(releases), 1)

    def test_damaged_install_reports_missing_runtime_resource(self):
        missing = "references/handoff.json"
        (self.local / missing).rename(self.home / "moved.json")
        report = run(self.local / "scripts" / "doctor.py", self.home)
        self.assertNotEqual(report.returncode, 0)
        result = json.loads(report.stdout)
        self.assertEqual(result["missing_files"], [missing])
        self.assertFalse(result["native_write"])
        self.assertTrue(result["action"])

    def test_reproducible_and_never_overwrites(self):
        original = self.archive.read_bytes()
        retry = run(self.build, self.home, self.dest)
        self.assertNotEqual(retry.returncode, 0)
        self.assertEqual(self.archive.read_bytes(), original)
        other = run(self.build, self.home, self.home / "second")
        self.assertEqual(other.returncode, 0, other.stderr)
        self.assertEqual(Path(other.stdout.strip()).read_bytes(), original)

    def test_install_checks_actual_caption_and_rotation_pipeline(self):
        for name, broken in (
            ("scripts/reading.py", "def plan(*args): pass\n"),
            ("references/handoff.json", "{}"),
        ):
            with self.subTest(name=name):
                path = self.local / name
                previous = path.read_bytes()
                path.write_text(broken, encoding="utf-8")
                report = run(self.local / "scripts" / "doctor.py", self.home)
                path.write_bytes(previous)
                self.assertNotEqual(report.returncode, 0)
                self.assertNotIn("Traceback", report.stderr)
                result = json.loads(report.stdout)
                self.assertFalse(result["native_write"])
                self.assertTrue(result["action"])

    def test_unrelated_files_do_not_ship(self):
        clone = self.home / "staging"
        skill = clone / "skills" / "spinshift"
        shutil.copytree(SKILL, skill)
        shutil.copytree(REPO / "tools", clone / "tools")
        (skill / "notes.md").write_text("Private draft", encoding="utf-8")
        (skill / "scripts" / "untracked.py").write_text(
            "raise Exception()", encoding="utf-8"
        )
        result = run(clone / "tools" / "package.py", self.home, clone / "release")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            Path(result.stdout.strip()).read_bytes(), self.archive.read_bytes()
        )
