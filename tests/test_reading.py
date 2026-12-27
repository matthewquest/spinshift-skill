"""Check the exported text separately from the orbit, with no existing template."""

import unittest
from zipfile import ZipFile

from lxml import etree as ET

import test_turntable
from test_motion import P, A, shape


class Reading(unittest.TestCase):
    def setUp(self):
        self.t = test_turntable.TestTurntable()
        self.t.setUp()
        self.addCleanup(self.t.doCleanups)

    def prepare(self, mirror=False, legacy=False):
        def add_labels(parts):
            for i in range(1, 11):
                part = f"ppt/slides/slide{i}.xml"
                root = ET.fromstring(parts[part])
                tree = root.find(f".//{{{P}}}spTree")
                for k, (name, text) in enumerate(
                    [
                        ("Heading", f"Title {i}"),
                        ("Body", f"Example {i}"),
                        ("Credit", "Collection"),
                        ("Section", "A" if i <= 5 else "B"),
                    ]
                ):
                    item = ET.fromstring(
                        (
                            f'<root xmlns:p="{P}" xmlns:a="{A}">'
                            + shape(20 + k, name, (70 if mirror else 700) * 9525)
                            + "</root>"
                        ).encode()
                    )[0]
                    item.find(f".//{{{A}}}off").set("y", str((110 + 100 * k) * 9525))
                    item.find(f".//{{{A}}}ext").attrib.update(
                        {"cx": str(480 * 9525), "cy": str(82 * 9525)}
                    )
                    body = ET.SubElement(item, f"{{{P}}}txBody")
                    p = ET.SubElement(body, f"{{{A}}}p")
                    ET.SubElement(
                        ET.SubElement(p, f"{{{A}}}r"), f"{{{A}}}t"
                    ).text = text
                    tree.append(item)
                parts[part] = ET.tostring(root)

        self.t.rewrite(self.t.source, add_labels)
        if not legacy:
            x = "930" if mirror else "350"
            self.t.plan = self.t.command(
                "plan",
                self.t.sequence,
                "--deck",
                self.t.source,
                "--focus",
                x,
                "360",
                "490",
                *(["--mirror"] if mirror else []),
            )
        self.t.build()

    def test_from_blank_with_constant_credit_and_section_change(self):
        self.prepare()
        result = self.t.deliver()
        self.assertEqual(
            [
                result[k]
                for k in (
                    "text_handoffs",
                    "text_entries",
                    "text_exits",
                    "continuous_handoffs",
                    "edge_moves",
                )
            ],
            [9, 19, 19, 9, 16],
        )
        with ZipFile(self.t.final) as z:
            root = ET.fromstring(z.read("ppt/slides/slide5.xml"))
            self.assertEqual(len(root.findall(f".//{{{P}}}cNvPr[@name='Credit']")), 1)

    def test_mirror_exits_away_from_the_pictures(self):
        self.prepare(mirror=True)
        old = [
            pose["box"]
            for key, pose in self.t.plan["2"]["poses"].items()
            if key.startswith("!!SpinShift text 1.20.")
        ]
        self.assertLess(old[0][0] + old[0][2], 0)
        self.assertEqual(self.t.deliver()["text_handoffs"], 9)

    def test_plain_fade_without_caption_declaration_is_blocked(self):
        self.prepare(legacy=True)
        self.t.deliver(error="missing text motion")

    def test_fixed_credit_splits_entry_corridor(self):
        self.prepare()
        poses = self.t.plan["5"]["poses"]
        high = poses["!!SpinShift text 6.20.6"]["box"]
        low = poses["!!SpinShift text 6.23.10"]["box"]
        self.assertLess(high[1] + high[3], 0)
        self.assertGreater(low[1], 720)

    def test_missing_visible_body_even_with_both_copies(self):
        self.prepare()

        def remove(parts):
            part = "ppt/slides/slide4.xml"
            root = ET.fromstring(parts[part])
            body = next(
                s for s in root.findall(f".//{{{P}}}sp") if "Example 4" in s.itertext()
            )
            body.getparent().remove(body)
            parts[part] = ET.tostring(root)

        self.t.rewrite(self.t.scene, remove)
        self.t.deliver(error="missing visible caption")

    def test_body_must_fit_at_rest_in_source_and_output(self):
        self.prepare()

        def clip(parts):
            part = "ppt/slides/slide4.xml"
            root = ET.fromstring(parts[part])
            body = next(
                s for s in root.findall(f".//{{{P}}}sp") if "Example 4" in s.itertext()
            )
            body.find(f".//{{{A}}}off").set("x", str(1279 * 9525))
            parts[part] = ET.tostring(root)

        self.t.rewrite(self.t.scene, clip)
        self.t.deliver(error="wrong text stop")
        self.t.rewrite(self.t.source, clip)
        self.t.command(
            "plan", self.t.sequence, "--deck", self.t.source,
            "--focus", "350", "360", "490", error="inside the slide",
        )

    def test_hidden_body_and_both_copies_are_not_ignored(self):
        self.prepare()

        def hide(parts):
            for i in (3, 4, 5):
                part = f"ppt/slides/slide{i}.xml"
                root = ET.fromstring(parts[part])
                body = root.find(f".//{{{P}}}cNvPr[@name='!!SpinShift text 4.21.4']")
                body.set("hidden", "1")
                parts[part] = ET.tostring(root)

        self.t.rewrite(self.t.scene, hide)
        self.t.deliver(error="hidden or empty caption")

    def damage_body(self, action, incoming=True):
        self.prepare()

        def mutate(parts):
            part = "ppt/slides/slide4.xml"
            root = ET.fromstring(parts[part])
            target = "Example 5" if incoming else "Example 3"
            body = next(
                s for s in root.findall(f".//{{{P}}}sp") if target in s.itertext()
            )
            action(body)
            parts[part] = ET.tostring(root)

        self.t.rewrite(self.t.scene, mutate)

    def test_missing_body_entry_with_moving_title(self):
        self.damage_body(lambda n: n.getparent().remove(n))
        self.t.deliver(error="missing text motion")

    def test_missing_body_exit_with_moving_title(self):
        self.damage_body(lambda n: n.getparent().remove(n), False)
        self.t.deliver(error="missing text motion")

    def test_stuck_body(self):
        self.damage_body(lambda n: n.find(f".//{{{A}}}off").set("y", "1800000"))
        self.t.deliver(error="wrong text stop")

    def test_shrunk_body(self):
        self.damage_body(lambda n: n.find(f".//{{{A}}}ext").set("cx", "70000"))
        self.t.deliver(error="formatting or size changed")
