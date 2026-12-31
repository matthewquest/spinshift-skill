"""End-to-end handoff tests with a generated ten-page package and no customer data."""

import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from lxml import etree as ET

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

    def test_legacy_framing_never_changes_the_carousel(self):
        for value in ("preview", "whole"):
            self.configure(framing=value)
            plan = self.command("plan", self.sequence, "--focus", "350", "355", "662")
            self.assertEqual(plan, self.plan)
        self.build()
        self.assertEqual(self.deliver()["edge_moves"], 16)

    def test_invisible_neighbors_fail_full_and_two_slide_checks(self):
        # Valid native groups, one pivot, equal steps, but both neighbors parked outside.
        self.configure(framing="whole")
        for i, page in enumerate(self.plan.values()):
            orbit = page["orbit"]
            orbit.update(pivot=[-550, 355], diameter=2600)
            for group in (page["poses"], orbit["edges"]):
                for name, pose in group.items():
                    angle = 60 * (self.names.index(name) - i)
                    t = math.radians(angle)
                    x, y = -550 + 900 * math.cos(t), 355 + 900 * math.sin(t)
                    _, _, w, h = pose["box"]
                    pose.update(box=[x - w / 2, y - h / 2, w, h], angle=angle)
        self.build()
        self.deliver(error="off-stage subject")
        self.configure(start=4, subjects=self.names[3:5])
        self.command(
            self.scene, self.sequence, "--require-orbit", script="carousel.py",
            error="off-stage or negligible carousel preview",
        )

    def test_complete_focus_still_required(self):
        for page in self.plan.values():
            page["orbit"]["pivot"][0] -= 200
            for group in (page["poses"], page["orbit"]["edges"]):
                for pose in group.values():
                    pose["box"][0] -= 200
        self.build()
        self.deliver(error="entire focal object")

    def test_match_motion_allows_new_art_sizes_but_rejects_drift(self):
        self.build()
        ref = self.root / "approved.pptx"
        self.scene.rename(ref)
        for page in self.plan.values():
            for group in (page["poses"], page["orbit"]["edges"]):
                for pose in group.values():
                    x, y, w, h = pose["box"]
                    pose["box"] = [x + 2, y + 2, w - 4, h - 4]
        self.build()
        args = (
            "deliver", self.scene, self.sequence, "--slides", "10",
            "--out", self.final, "--match-motion", ref,
        )
        self.assertTrue(self.command(*args)["matched_motion"])
        self.final.rename(self.root / "resized.pptx")
        for change in ("timing", "pivot"):
            self.scene.rename(self.root / (change + ".pptx"))
            if change == "timing":
                self.plan["5"]["transition"]["ms"] += 50
            else:
                self.plan = self.command("plan", self.sequence, "--focus", "360", "355", "662")
            self.build()
            self.command(*args, error="differs from the motion reference")

    def test_unknown_framing_is_not_silently_ignored(self):
        cfg = json.loads(self.sequence.read_text())
        cfg["framing"] = "clip"
        self.sequence.write_text(json.dumps(cfg))
        self.command("plan", self.sequence, "--focus", "340", "360", "508",
                     error="framing must be preview or whole")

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

    def rewrite(self, path, transform):
        with ZipFile(path) as z:
            data = {part: z.read(part) for part in z.namelist()}
        transform(data)
        with ZipFile(path, "w") as z:
            for part, value in data.items():
                z.writestr(part, value)

    def test_fixed_credit_in_the_middle_of_a_turn_prompts_review_only_once(self):
        self.build()

        def add_template(parts):
            for i in (1, 2, 3):
                parts[f"ppt/slides/_rels/slide{i}.xml.rels"] = (
                    f'<Relationships><Relationship Id="l" Type="{R}/slideLayout" '
                    'Target="../slideLayouts/l.xml"/></Relationships>'
                )
            parts["ppt/slideLayouts/l.xml"] = (
                f'<p:sldLayout xmlns:p="{P}"><p:cSld><p:spTree/></p:cSld></p:sldLayout>'
            )
            parts["ppt/slideLayouts/_rels/l.xml.rels"] = (
                f'<Relationships><Relationship Id="m" Type="{R}/slideMaster" '
                'Target="../slideMasters/m.xml"/></Relationships>'
            )
            # Clear of both endpoint frames. The incoming subject crosses the first label.
            labels = ""
            for i, name, x in ((2, "Credit", 335), (3, "Outside", 900)):
                labels += shape(i, name, x * 9525).replace('y="0"', f'y="{625 * 9525}"').replace(
                    "</p:sp>", "<p:txBody><a:p><a:r><a:t>By A</a:t></a:r></a:p></p:txBody></p:sp>"
                )
            parts["ppt/slideMasters/m.xml"] = (
                f'<p:sldMaster xmlns:p="{P}" xmlns:a="{A}"><p:cSld><p:spTree>'
                + labels + "</p:spTree></p:cSld></p:sldMaster>"
            )

        self.rewrite(self.scene, add_template)
        report = self.deliver()
        self.assertEqual(len(report["review"]), 1)
        self.assertIn("1 -> 2: check fixed text 'Credit'", report["review"][0])
        self.assertEqual(self.scene.read_bytes(), self.final.read_bytes())

    def edit_edge(self, slide, subject, change):
        def mutate(parts):
            part = f"ppt/slides/slide{slide}.xml"
            page = ET.fromstring(parts[part])
            node = page.find(f".//{{{P}}}cNvPr[@name='{self.names[subject]}']")
            self.assertIsNotNone(node)
            change(page, node.getparent().getparent())
            parts[part] = ET.tostring(page)

        self.rewrite(self.scene, mutate)

    def focus_only(self, parts):
        # Every original slide uses the same local relationship ID for a different image.
        for i, name in enumerate(self.names, 1):
            part = f"ppt/slides/slide{i}.xml"
            page = ET.fromstring(parts[part])
            tree = page.find(f".//{{{P}}}spTree")
            tree.clear()
            pic = ET.SubElement(tree, f"{{{P}}}pic")
            nv = ET.SubElement(pic, f"{{{P}}}nvPicPr")
            ET.SubElement(nv, f"{{{P}}}cNvPr", id="2", name=name)
            fill = ET.SubElement(pic, f"{{{P}}}blipFill")
            ET.SubElement(fill, f"{{{A}}}blip").set(f"{{{R}}}embed", "rId1")
            sp = ET.SubElement(pic, f"{{{P}}}spPr")
            xf = ET.SubElement(sp, f"{{{A}}}xfrm")
            ET.SubElement(xf, f"{{{A}}}off", x="0", y="0")
            ET.SubElement(xf, f"{{{A}}}ext", cx="19050", cy="9525")
            parts[part] = ET.tostring(page)
            parts[f"ppt/slides/_rels/slide{i}.xml.rels"] = (
                f'<Relationships><Relationship Id="rId1" Type="{R}/image" '
                f'Target="../media/{i}.svg"/></Relationships>'
            )
            parts[f"ppt/media/{i}.svg"] = (
                f'<svg xmlns="http://www.w3.org/2000/svg" width="100" height="50">'
                f'<circle cx="{i * 5}" cy="20" r="5"/></svg>'
            )

    def test_auto_stage_from_one_picture_per_slide(self):
        self.rewrite(self.source, self.focus_only)
        self.plan = self.command(
            "plan", self.sequence, "--deck", self.source, "--focus", "350", "355", "500"
        )
        self.build()
        report = self.deliver()
        self.assertEqual((report["continuous_handoffs"], report["edge_moves"]), (9, 16))
        with ZipFile(self.scene) as z:
            self.assertEqual(
                len([n for n in z.namelist() if n.startswith("ppt/media/")]), 10
            )
            previous = set()
            for i in range(10):
                page = ET.fromstring(z.read(f"ppt/slides/slide{i + 1}.xml"))
                groups = page.findall(f".//{{{P}}}spTree/{{{P}}}grpSp")
                names = {g.find(f".//{{{P}}}cNvPr").get("name") for g in groups}
                self.assertEqual(names, set(self.names[max(0, i - 2) : i + 3]))
                if i:
                    self.assertEqual(len(previous & names), 3 if i in (1, 9) else 4)
                previous = names

    def test_missing_incoming_edge_blocks_delivery_and_partial_edit(self):
        self.build()
        self.edit_edge(3, 4, lambda page, g: g.getparent().remove(g))
        self.deliver(error="missing continuous Morph pair")
        self.configure(start=3, subjects=self.names[2:4])
        self.command(
            self.scene,
            self.sequence,
            "--require-orbit",
            script="carousel.py",
            error="missing continuous Morph pair",
        )

    def test_missing_outgoing_edge_blocks_delivery(self):
        self.build()
        self.edit_edge(10, 7, lambda page, g: g.getparent().remove(g))
        self.deliver(error="missing continuous Morph pair")

    def test_edge_must_move_with_wheel(self):
        self.build()

        def lag(page, group):
            xf = group.find(f"{{{P}}}grpSpPr/{{{A}}}xfrm")
            xf.set("rot", str(int(xf.get("rot")) + 120000))

        self.edit_edge(1, 2, lag)
        self.deliver(error="unequal wheel step")

    def test_outer_copy_cannot_dissolve(self):
        self.rewrite(self.source, self.focus_only)
        self.build()

        def fade(page, group):
            ET.SubElement(
                group.find(f".//{{{A}}}blip"), f"{{{A}}}alphaModFix", amt="30000"
            )

        self.edit_edge(5, 6, fade)
        self.deliver(error="artwork or opacity changed")

    def test_reject_independent_exit_effect_on_nested_artwork(self):
        self.build()

        def animate(page, group):
            child = group.findall(f".//{{{P}}}cNvPr")[-1]
            timing = ET.SubElement(page, f"{{{P}}}timing")
            target = ET.SubElement(
                timing, f"{{{P}}}animEffect", transition="out", filter="fade"
            )
            ET.SubElement(target, f"{{{P}}}spTgt", spid=child.get("id"))

        self.edit_edge(6, 3, animate)
        self.deliver(error="separately animated artwork")

    def test_group_may_not_swap_artwork_at_frame_edge(self):
        self.rewrite(self.source, self.focus_only)
        self.build()

        def swap(page, group):
            group.find(f".//{{{A}}}blip").set(f"{{{R}}}embed", "rId1")

        self.edit_edge(5, 2, swap)
        self.deliver(error="artwork or opacity changed")

    def test_portrait_mixed_shapes_really_cross_the_canvas(self):
        # Axis-aligned bounds alone miss thin objects projected past a corner.
        def portrait(parts):
            page = ET.fromstring(parts["ppt/presentation.xml"])
            size = page.find(f"{{{P}}}sldSz")
            size.set("cx", str(720 * 9525))
            size.set("cy", str(1280 * 9525))
            parts["ppt/presentation.xml"] = ET.tostring(page)

        self.rewrite(self.source, portrait)
        self.configure(sizes=[[1, 12], [3, 2], [1, 1], [3, 4], [6, 1]] * 2)
        self.plan = self.command(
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
        self.build()
        self.assertEqual(self.deliver()["edge_moves"], 16)

    def test_equal_step_is_not_enough_if_outer_stops_remain_visible(self):
        for i, row in enumerate(self.plan.values()):
            row["orbit"]["pivot"] = [-50, 355]
            row["orbit"]["diameter"] = 1400
            for name, pose in {**row["poses"], **row["orbit"]["edges"]}.items():
                angle = 55 * (self.names.index(name) - i)
                a = math.radians(angle)
                # Only the incoming third object protrudes at its outer stop.
                half = 260 if name == self.names[2] else 96
                pose.update(
                    angle=angle,
                    box=[
                        -50 + 400 * math.cos(a) - half,
                        355 + 400 * math.sin(a) - half,
                        2 * half,
                        2 * half,
                    ],
                )
        self.build()
        self.deliver(error="next subject already on canvas")

    def test_endpoint_rotation_without_a_pivot_fails(self):
        # Attractive stops on a circle still interpolate along chords without the native group.
        for row in self.plan.values():
            del row["orbit"]
            row.pop("expect", None)  # emulate a legacy file without edge copies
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
