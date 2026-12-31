"""Run the same commands a user runs, with a synthetic in-memory slide design."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from lxml import etree as ET

SKILL = Path(__file__).resolve().parents[1] / "skills" / "spinshift"
SCRIPTS = SKILL / "scripts"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
MORPH = "http://schemas.microsoft.com/office/powerpoint/2015/09/main"
SECOND = "ppt/slides/slide2.xml"


def shape(number, name, x, angle=0):
    return f"""<p:sp>
        <p:nvSpPr><p:cNvPr id="{number}" name="{name}"/></p:nvSpPr>
        <p:spPr><a:xfrm rot="{angle * 60000}">
            <a:off x="{x}" y="0"/><a:ext cx="9525" cy="9525"/>
        </a:xfrm></p:spPr>
    </p:sp>"""


def make_package(path, *, hidden=False, drift=False, turn=60, extra=None, labels=None):
    """Only the package parts exercised by the CLI. No real deck is needed."""
    with ZipFile(path, "w") as archive:
        archive.writestr(
            "ppt/presentation.xml",
            f"""
            <p:presentation xmlns:p="{P}" xmlns:r="{R}">
                <p:sldIdLst>
                    <p:sldId id="256" r:id="a"/><p:sldId id="257" r:id="b"/>
                </p:sldIdLst>
            </p:presentation>""",
        )
        archive.writestr(
            "ppt/_rels/presentation.xml.rels",
            f"""
            <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
                <Relationship Id="a" Type="{R}/slide" Target="slides/slide1.xml"/>
                <Relationship Id="b" Type="{R}/slide" Target="slides/slide2.xml"/>
            </Relationships>""",
        )
        for index in (1, 2):
            visible = int(not (hidden and index == 2))
            anchor = 9525 if drift and index == 2 else 0
            archive.writestr(
                f"ppt/slides/slide{index}.xml",
                f"""
                <p:sld xmlns:p="{P}" xmlns:a="{A}" show="{visible}">
                    <p:cSld><p:spTree>
                        {shape(2, "!!dial", 95250 * index, (1 - index) * turn)}
                        {shape(4, "!!second", 95250 * (index - 1), (2 - index) * turn)}
                        {shape(3, "!!marker", anchor)}
                        {labels(index) if labels else ""}
                    </p:spTree></p:cSld>
                </p:sld>""",
            )
        archive.writestr("ppt/notesSlides/notesSlide1.xml", "<notes>Sample</notes>")
        for name, data in (extra or {}).items():
            archive.writestr(name, data)


class TestMotion(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "input.pptx"
        self.plan = self.root / "plan.json"
        self.output = self.root / "new 演示.pptx"
        self.plan.write_text(
            json.dumps(
                {
                    "2": {
                        "transition": {"type": "morph", "ms": 800},
                        "expect": ["!!dial"],
                        "stationary": ["!!marker"],
                    }
                }
            ),
            encoding="utf-8",
        )
        make_package(self.source)

    def cli(self, *args, error=None, script="motion.py"):
        result = subprocess.run(
            [sys.executable, "-B", SCRIPTS / script, *args],
            cwd=self.root,
            capture_output=True,
            encoding="utf-8",
        )
        if error:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr)
            self.assertNotIn("Traceback", result.stderr)
            return
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def apply(self, *flags, error=None):
        source_bytes = self.source.read_bytes()
        result = self.cli(
            "apply", self.source, "--plan", self.plan, "--out", self.output, *flags, error=error
        )
        self.assertEqual(self.source.read_bytes(), source_bytes)
        return result

    def test_diagnostic(self):
        report = self.cli(script="doctor.py")
        self.assertTrue(report["native_write"])
        self.assertEqual(report["missing_files"], [])
        self.assertIn(report["version"], (SKILL / "SKILL.md").read_text(encoding="utf-8"))

    def test_morph_and_fallback(self):
        written = self.apply("--expect-visible", "2", "--advance", "manual")
        self.assertEqual(written, self.cli("check", self.output, "--plan", self.plan))
        self.assertEqual(written[1]["stationary"], ["!!marker"])
        self.assertIn("!!dial", written[1]["matched"])
        with ZipFile(self.source) as before, ZipFile(self.output) as after:
            self.assertEqual(before.namelist(), after.namelist())
            for name in before.namelist():
                if name != SECOND:
                    self.assertEqual(before.read(name), after.read(name))
            slide = ET.fromstring(after.read(SECOND))
            self.assertIsNotNone(slide.find(f".//{{{MORPH}}}morph"))
            self.assertIsNotNone(slide.find(f".//{{{P}}}fade"))

    def test_cover_morph_is_preserved_during_inspection_and_unrelated_edits(self):
        first = "ppt/slides/slide1.xml"
        with ZipFile(self.source) as z:
            parts = {key: z.read(key) for key in z.namelist()}
        parts[first] = parts[first].replace(
            b"</p:sld>",
            f'<p:transition><m:morph xmlns:m="{MORPH}" option="byObject"/></p:transition></p:sld>'.encode(),
        )
        with ZipFile(self.source, "w") as z:
            for key, data in parts.items():
                z.writestr(key, data)
        for action in ("inspect", "check"):
            self.assertEqual(self.cli(action, self.source)[0]["matched"], [])
        self.apply()
        with ZipFile(self.output) as z:
            self.assertEqual(z.read(first), parts[first])

    def test_new_morph_on_cover_still_rejected(self):
        self.plan.write_text(json.dumps({"1": {"transition": {"type": "morph", "ms": 900}}}))
        self.apply(error="first slide cannot have incoming Morph")
        self.assertFalse(self.output.exists())

    def test_non_latin_names_on_legacy_output_stream(self):
        with ZipFile(self.source) as z:
            parts = {key: z.read(key) for key in z.namelist()}
        with ZipFile(self.source, "w") as z:
            for key, data in parts.items():
                z.writestr(key, data.replace(b"!!dial", "!!硬币".encode()))
        self.plan.write_text(
            self.plan.read_text(encoding="utf-8").replace("!!dial", "!!硬币"), encoding="utf-8"
        )
        with patch.dict(os.environ, PYTHONIOENCODING="cp1252"):
            self.cli("inspect", self.source)
            self.assertIn("!!硬币", self.apply()[1]["matched"])
            self.cli("check", self.output, "--plan", self.plan)

    def test_carousel_changes_position_and_angle(self):
        self.apply()
        sequence = self.root / "sequence.json"
        sequence.write_text('{"subjects":["!!dial","!!second"],"stationary":["!!marker"]}')
        report = self.cli(self.output, sequence, script="carousel.py")
        pair = report["pairs"][0]
        for key in ("subject_in", "subject_out"):
            self.assertEqual(pair[key], [10, 0, 1, 1, -60])

    def test_stationary_label_cannot_silently_change_words(self):
        def labels(i):
            return shape(5, "!!credit", 0).replace(
                "</p:sp>",
                f"<p:txBody><a:p><a:r><a:t>Author {i}</a:t></a:r></a:p></p:txBody></p:sp>",
            )

        make_package(self.source, labels=labels)
        data = json.loads(self.plan.read_text(encoding="utf-8"))
        data["2"]["stationary"].append("!!credit")
        self.plan.write_text(json.dumps(data), encoding="utf-8")
        self.apply(error="stationary object changed !!credit")

    def test_caption_entry_and_exit_required_without_a_prescribed_axis(self):
        sequence = self.root / "sequence.json"
        sequence.write_text('{"subjects":["!!dial","!!second"],"captions":["!!before","!!after"]}')
        for side in ("in", "out"):
            def labels(i):
                entry = 95250 if side == "out" and i == 1 else 0
                exit_ = 95250 if side == "in" and i == 2 else 0
                return shape(5, "!!before", exit_) + shape(6, "!!after", entry)

            make_package(self.source, labels=labels)
            self.output = self.root / f"{side}.pptx"
            self.apply()
            self.cli(
                self.output, sequence, script="carousel.py", error="missing movement for caption_" + side
            )

    def test_translation_alone_is_not_rotation(self):
        make_package(self.source, turn=0)
        self.apply()
        sequence = self.root / "sequence.json"
        sequence.write_text('{"subjects":["!!dial","!!second"]}')
        self.cli(self.output, sequence, script="carousel.py", error="missing turn")

    def test_static_reference_must_stay_fixed(self):
        make_package(self.source, drift=True)
        self.apply(error="stationary object changed")
        self.assertFalse(self.output.exists())

    def test_hidden_slide_count(self):
        make_package(self.source, hidden=True)
        self.cli("check", self.source, "--expect-visible", "1", "--expect-slides", "2")
        self.apply("--expect-visible", "2", error="1 of 2")
        self.assertFalse(self.output.exists())

    def test_advance_mode(self):
        self.apply("--advance", "auto", error="expected auto")
        self.assertFalse(self.output.exists())

    def test_existing_output_is_untouched(self):
        self.output.write_bytes(b"existing work")
        self.apply(error="already exists")
        self.assertEqual(self.output.read_bytes(), b"existing work")

    def test_existing_transition_is_protected(self):
        self.apply()
        self.source = self.output
        self.output = self.root / "conflict.pptx"
        self.plan.write_text('{"2":{"transition":{"type":"fade","ms":400}}}')
        self.apply(error="protected")
        self.assertFalse(self.output.exists())

    def test_protected_files(self):
        for part, reason in (
            ("_xmlsignatures/sig1.xml", "signed package"),
            ("ppt/vbaProject.bin", "VBA present"),
        ):
            with self.subTest(part=part):
                make_package(self.source, extra={part: b"placeholder"})
                self.apply(error=reason)
                self.assertFalse(self.output.exists())

    def test_bad_input(self):
        self.source.write_bytes(b"bad input")
        self.apply(error="damaged")
        self.assertFalse(self.output.exists())

    def test_missing_pair(self):
        self.plan.write_text(self.plan.read_text().replace("!!dial", "!!unknown"))
        self.apply(error="missing Morph pair")
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
