"""End-to-end handoff tests with a generated ten-page package and no customer data."""

import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from test_motion import SCRIPTS, A, P, R, shape


class TestTurntable(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / "base.pptx"
        self.sequence = self.root / "sequence.json"
        self.scene = self.root / "stage.pptx"
        self.final = self.root / "delivery.pptx"
        self.cues = self.root / "cues.json"
        self.names = [f"!!subject{i}" for i in range(10)]
        self.sequence.write_text(
            json.dumps(
                {
                    "subjects": self.names,
                    "purposes": [
                        "Use a street poster to show how passersby find the date.",
                        "Enlarge the start time so the audience can judge if they can attend.",
                        "Compare two type weights to locate the strongest contrast.",
                        "Hold the type steady and show how crowding hides the time.",
                        "Move into the lobby and ask what guests now need to find.",
                        "Replace the time with the hall name as the visual priority.",
                        "See how an arrow connects the hall name with an entrance.",
                        "Test the same directions in a narrow sign format.",
                        "Choose a layout by matching the first visible fact to the setting.",
                    ],
                }
            )
        )
        with ZipFile(self.source, "w") as z:
            ids = "".join(f'<p:sldId id="{256 + i}" r:id="s{i}"/>' for i in range(10))
            rels = "".join(
                f'<Relationship Id="s{i}" Type="{R}/slide" Target="slides/slide{i + 1}.xml"/>'
                for i in range(10)
            )
            z.writestr(
                "ppt/presentation.xml",
                f'<p:presentation xmlns:p="{P}" xmlns:r="{R}"><p:sldIdLst>{ids}</p:sldIdLst><p:sldSz cx="12192000" cy="6858000"/></p:presentation>',
            )
            z.writestr(
                "ppt/_rels/presentation.xml.rels",
                f"<Relationships>{rels}</Relationships>",
            )
            for i in range(10):
                objects = "".join(
                    shape(j + 2, n, 0)
                    for j, n in enumerate(self.names)
                    if abs(i - j) <= 1
                )
                z.writestr(
                    f"ppt/slides/slide{i + 1}.xml",
                    f'<p:sld xmlns:p="{P}" xmlns:a="{A}"><p:cSld><p:spTree>{objects}</p:spTree></p:cSld></p:sld>',
                )
        self.plan = self.command("plan", self.sequence, "--focus", "350", "355", "662")

    def command(self, *args, script="turntable.py", error=None):
        result = subprocess.run(
            [sys.executable, "-B", SCRIPTS / script, *args],
            cwd=self.root,
            capture_output=True,
            text=True,
        )
        if error:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr)
            self.assertNotIn("Traceback", result.stderr)
            self.assertFalse(self.final.exists())
            return
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def build(self):
        self.cues.write_text(json.dumps(self.plan))
        self.command(
            "apply",
            self.source,
            "--plan",
            self.cues,
            "--out",
            self.scene,
            script="motion.py",
        )

    def deliver(self, error=None):
        return self.command(
            "deliver",
            self.scene,
            self.sequence,
            "--slides",
            "10",
            "--out",
            self.final,
            error=error,
        )

    def test_reference_and_delivery(self):
        first = self.plan["1"]["poses"]
        fx, fy, w, h = first[self.names[0]]["box"]
        self.assertEqual((fx + w / 2, fy + h / 2), (350, 355))
        pivot = self.plan["1"]["orbit"]["pivot"]
        self.assertLess(pivot[0], 350)
        radius = math.dist(pivot, (350, 355))
        for pose, sign in [
            (first[self.names[1]], 1),
            (self.plan["2"]["poses"][self.names[0]], -1),
        ]:
            x, y, bw, bh = pose["box"]
            self.assertEqual((w, h), (bw, bh))
            self.assertLess(x + bw / 2, 350)
            self.assertGreater(sign * (y + bh / 2 - 355), 300)
            self.assertAlmostEqual(math.dist(pivot, (x + bw / 2, y + bh / 2)), radius)
            self.assertGreater(sign * pose["angle"], 40)
        self.build()
        self.assertEqual(self.deliver()["handoffs"], 9)
        self.assertEqual(self.final.read_bytes(), self.scene.read_bytes())

    def test_mirror_scale_and_tempo(self):
        self.plan = self.command(
            "plan", self.sequence, "--focus", "930", "360", "560", "--mirror"
        )
        self.plan["5"]["transition"]["ms"] = 1050
        self.assertLess(self.plan["1"]["poses"][self.names[1]]["angle"], -40)
        self.assertGreater(self.plan["1"]["orbit"]["pivot"][0], 930)
        self.build()
        self.assertEqual(self.deliver()["handoffs"], 9)

    def test_missing_chapter_transition(self):
        self.plan["4"] = {
            "transition": {"type": "fade", "ms": 400},
            "poses": self.plan["4"]["poses"],
            "orbit": self.plan["4"]["orbit"],
        }
        self.build()
        self.deliver(error="3 -> 4 expected Morph")

    def test_translation_only(self):
        self.plan["1"]["poses"][self.names[1]]["angle"] = 0
        self.build()
        self.deliver(error="missing turn or displacement")

    def test_tiny_rotation(self):
        self.plan["1"]["poses"][self.names[1]]["angle"] = 0.1
        self.build()
        self.deliver(error="negligible turn")

    def test_partial_sequence(self):
        self.build()
        self.sequence.write_text(json.dumps({"subjects": self.names[:2]}))
        self.deliver(error="cover every slide")

    def test_no_carousel(self):
        self.scene = self.source
        self.deliver(error="expected Morph")

    def test_unseen_station(self):
        self.command(
            "plan",
            self.sequence,
            "--focus",
            "-1000",
            "355",
            "662",
            error="place the focus on the slide",
        )

    def test_wrong_focus(self):
        self.plan["6"]["poses"][self.names[5]]["box"][0] -= 160
        self.build()
        self.deliver(error="shifted focus")

    def test_same_entry_and_exit(self):
        self.plan["2"]["poses"][self.names[0]]["box"] = self.plan["1"]["poses"][
            self.names[1]
        ]["box"]
        self.build()
        self.deliver(error="positions coincide")

    def test_reversed_turn(self):
        self.plan["6"]["poses"][self.names[6]]["angle"] = -61
        self.build()
        self.deliver(error="reversed turn")

    def configure(self, **values):
        cfg = json.loads(self.sequence.read_text())
        cfg.update(values)
        self.sequence.write_text(json.dumps(cfg))

    def test_purpose_coverage(self):
        self.build()
        notes = json.loads(self.sequence.read_text())["purposes"]
        for values, error in [
            (None, "one purpose"),
            (notes[:-1], "one purpose"),
            (notes[:-1] + ["  "], "missing purpose"),
            (notes[:-1] + [" " + notes[0].upper()], "repeats"),
        ]:
            with self.subTest(error=error):
                self.configure(purposes=values)
                self.deliver(error=error)
        self.configure(purposes=notes)
        self.assertEqual(self.deliver()["purposes_recorded"], 9)

    def test_mixed_formats_preserve_all_three_poses(self):
        sizes = [[7, 10], [16, 9], [1, 1], [10, 3], [1, 6]] * 2
        self.configure(sizes=sizes)
        self.plan = self.command(
            "plan",
            self.sequence,
            "--focus",
            "945",
            "360",
            "580",
            "--lane",
            "660",
            "1280",
            "--mirror",
            "--gap",
            "12",
        )
        for slot, row in enumerate(self.plan.values()):
            for name, p in row["poses"].items():
                w, h = sizes[self.names.index(name)]
                self.assertAlmostEqual(p["box"][2] / p["box"][3], w / h)
                if self.names.index(name) == slot:
                    self.assertEqual(p["angle"], 0)
                else:
                    self.assertLess(p["angle"] * (self.names.index(name) - slot), 0)
        self.build()
        self.assertEqual(self.deliver()["handoffs"], 9)

    def test_read_proportions_from_deck(self):
        # A portrait base with no sizes in the sequence.
        path = self.root / "portrait.pptx"
        with ZipFile(self.source) as source, ZipFile(path, "w") as output:
            for name in source.namelist():
                output.writestr(
                    name,
                    source.read(name).replace(
                        b'cx="9525" cy="9525"', b'cx="66675" cy="95250"'
                    ),
                )
        self.plan = self.command(
            "plan",
            self.sequence,
            "--deck",
            path,
            "--focus",
            "335",
            "360",
            "578",
            "--lane",
            "0",
            "628",
        )
        self.source = path
        width, height = self.plan["1"]["poses"][self.names[0]]["box"][2:]
        self.assertAlmostEqual(width / height, 0.7)
        self.assertGreater(height, 400)
        self.assertLessEqual(height, 578)
        self.build()
        self.assertEqual(self.deliver()["handoffs"], 9)

    def test_reserve_reading_area_during_turn(self):
        import math

        self.configure(sizes=[[4, 5]] * 10)
        plan = self.command(
            "plan", self.sequence, "--focus", "290", "360", "530", "--lane", "0", "560"
        )
        for name in self.names[:2]:
            first, second = [plan[k]["poses"][name] for k in ("1", "2")]
            for step in range(121):
                t = step / 120
                cx, cy = plan["1"]["orbit"]["pivot"]
                w, h = first["box"][2:]
                angle = math.radians((1 - t) * first["angle"] + t * second["angle"])
                x = cx + (290 - cx) * math.cos(angle) - (360 - cy) * math.sin(angle)
                radius = (w * abs(math.cos(angle)) + h * abs(math.sin(angle))) / 2
                self.assertLessEqual(x + radius, 560 + 1e-6)
                if abs(angle) < 0.1:
                    self.assertGreaterEqual(x - radius, 0)

    def test_endpoint_rotation_without_a_pivot_fails(self):
        # Attractive stops on a circle still interpolate along chords without the native group.
        for row in self.plan.values():
            del row["orbit"]
        self.build()
        self.deliver(error="missing native circular orbit")

    def test_partial_edit_checks_the_actual_orbit(self):
        self.build()
        self.sequence.write_text(json.dumps({"subjects": self.names[2:4], "start": 3}))
        report = self.command(
            self.scene, self.sequence, "--require-orbit", script="carousel.py"
        )
        self.assertEqual((report["first"], report["last"]), (3, 4))
        self.assertGreater(report["radius_px"], 300)

    def test_reject_moving_axis_even_if_focus_is_unchanged(self):
        self.plan["4"]["orbit"]["pivot"][0] += 2
        self.build()
        self.deliver(error="orbit pivot or radius changed")

    def test_reject_changing_local_size(self):
        p = self.plan["2"]["poses"][self.names[0]]["box"]
        p[0] += p[2] * 0.05
        p[1] += p[3] * 0.05
        p[2] *= 0.9
        p[3] *= 0.9
        self.build()
        self.deliver(error="changing artwork size")

    def test_midpoint_bends_away_from_chord_in_the_real_file(self):
        self.build()
        from lxml import etree as et

        with ZipFile(self.scene) as z:

            def at(page):
                slide = et.fromstring(z.read("ppt/slides/slide%d.xml" % page))
                group = next(
                    g
                    for g in slide.iter("{" + P + "}grpSp")
                    if g.find("./*/*").get("name") == self.names[1]
                )
                xf = group.find("./{" + P + "}grpSpPr/{" + A + "}xfrm")

                def point(tag, x, y):
                    return complex(int(tag.get(x)), int(tag.get(y))) / 9525

                size = point(xf[1], "cx", "cy")
                pivot = point(xf[0], "x", "y") + size / 2
                child = group[-1].find("./{" + P + "}spPr/{" + A + "}xfrm")
                arm = (
                    point(child[0], "x", "y")
                    + point(child[1], "cx", "cy") / 2
                    - size / 2
                )
                return pivot, arm, math.radians(int(xf.get("rot")) / 60000)

            a, b, c = [at(i) for i in (1, 2, 3)]
            for u, v in ((a, b), (b, c)):
                self.assertAlmostEqual(abs(u[0] - v[0]), 0, places=3)
                self.assertAlmostEqual(abs(u[1] - v[1]), 0, places=3)
                import cmath

                def center(t):
                    return u[0] + u[1] * cmath.exp(1j * (u[2] + t * (v[2] - u[2])))

                self.assertGreater(abs(center(0.5) - (center(0) + center(1)) / 2), 30)
                self.assertLess(center(1).imag, center(0).imag)

    def test_reject_infeasible_or_malformed_layout(self):
        for sizes, options, error in [
            ([[1, 0]] * 10, [], "must be positive"),
            ([[3, 4]], [], "per subject"),
            ([[2, 3]] * 10, ["--lane", "301", "400"], "must contain"),
            ([[1, 1]] * 10, ["--lane", "298", "302"], "No clear carousel"),
        ]:
            self.configure(sizes=sizes)
            self.command(
                "plan",
                self.sequence,
                "--focus",
                "300",
                "360",
                "540",
                *options,
                error=error,
            )

    def test_reject_distorted_copy(self):
        self.plan["1"]["poses"][self.names[1]]["box"][2] *= 0.8
        self.build()
        self.deliver(error="inconsistent aspect ratio")

    def test_portrait_canvas_and_slender_artwork(self):
        self.configure(sizes=[[1, 12], [3, 2]] * 5)
        plan = self.command(
            "plan",
            self.sequence,
            "--focus",
            "360",
            "590",
            "620",
            "--canvas",
            "720",
            "1280",
        )
        self.assertGreater(plan["1"]["poses"][self.names[1]]["box"][1], 1000)
        # Check the projected top and bottom edges of each preview.
        import math

        for i, row in enumerate(plan.values()):
            for name, pose in row["poses"].items():
                if name == self.names[i]:
                    continue
                _, y, w, h = pose["box"]
                r = math.radians(pose["angle"])
                radius = (w * abs(math.sin(r)) + h * abs(math.cos(r))) / 2
                self.assertLessEqual(
                    abs(y + h / 2 - (0 if self.names.index(name) < i else 1280)),
                    0.701 * radius,
                )

    def test_preview_balanced_with_main_subject(self):
        self.configure(sizes=[[4, 3], [3, 4], [16, 9], [1, 1], [9, 16]] * 2)
        self.plan = self.command(
            "plan", self.sequence, "--focus", "326", "360", "580", "--lane", "0", "648"
        )
        poses = self.plan["2"]["poses"]
        main = max(poses[self.names[1]]["box"][2:])
        self.assertGreater(main, 400)
        for name in (self.names[0], self.names[2]):
            self.assertGreater(max(poses[name]["box"][2:]), 0.32 * main)
            self.assertGreater(abs(poses[name]["angle"]), 50)
        self.build()
        self.assertEqual(self.deliver()["handoffs"], 9)

    def test_release_blocks_token_preview(self):
        self.plan["1"]["poses"][self.names[1]]["box"] = [120, 560, 7, 7]
        self.build()
        self.deliver(error="recognizable preview")

    def test_isolation_is_explicit(self):
        self.command(
            "plan",
            self.sequence,
            "--focus",
            "310",
            "360",
            "540",
            "--isolate",
            "all",
            error="requires --deck",
        )
        self.command(
            "plan",
            self.sequence,
            "--focus",
            "310",
            "360",
            "540",
            "--deck",
            self.source,
            "--isolate",
            "!!unknown",
            error="specific subject",
        )
        self.command(
            "plan",
            self.sequence,
            "--focus",
            "310",
            "360",
            "540",
            "--deck",
            self.source,
            "--isolate",
            "all",
            error="standalone picture",
        )
