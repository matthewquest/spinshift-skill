"""Check an edited range using only unambiguous neighboring carousel context."""

import unittest

from lxml import etree as ET

import test_turntable
from test_motion import A, P


class TestPartial(unittest.TestCase):
    def setUp(self):
        self.t = test_turntable.TestTurntable()
        self.t.setUp()
        self.addCleanup(self.t.doCleanups)
        self.t.build()

    def check(self, first=4, last=5, error=None):
        t = self.t
        t.configure(start=first, subjects=t.names[first - 1 : last])
        original = t.scene.read_bytes()
        report = t.command(
            t.scene, t.sequence, "--require-orbit", script="carousel.py", error=error
        )
        self.assertEqual(t.scene.read_bytes(), original)
        if not error:
            self.assertEqual((report["first"], report["last"]), (first, last))
            self.assertEqual(len(report["pairs"]), last - first)

    def remove(self, slides, *subjects):
        for slide in slides:
            for index in subjects:
                self.t.edit_edge(slide, index, lambda p, g: g.getparent().remove(g))

    def test_previous_disappeared_from_both_pages(self):
        self.remove((4, 5), 2)
        self.check(error="missing continuous Morph pair !!subject2")

    def test_next_disappeared_from_both_pages(self):
        self.remove((4, 5), 5)
        self.check(error="missing continuous Morph pair !!subject5")

    def test_morph_choice_resolves_its_own_required_namespace(self):
        def misdirect(page, group):
            page.find(f".//{{{P}}}transition").getparent().set("Requires", "p14")

        self.t.edit_edge(5, 4, misdirect)
        self.t.deliver(error="invalid Morph namespace")
        self.check(error="invalid Morph namespace")

    def test_morph_choice_allows_an_equivalent_prefix(self):
        def rename(parts):
            key = "ppt/slides/slide5.xml"
            self.assertIn(b"p159", parts[key])
            parts[key] = parts[key].replace(b"p159", b"spin")

        self.t.rewrite(self.t.scene, rename)
        self.check()

    def test_clipped_focus_despite_rigid_pair(self):
        def widen(page, group):
            xf = group.findall(f"{{{P}}}sp")[-1].find(f".//{{{A}}}xfrm")
            off = xf.find(f"{{{A}}}off")
            ext = xf.find(f"{{{A}}}ext")
            off.set("x", str(int(off.get("x")) - 160 * 9525))
            ext.set("cx", str(int(ext.get("cx")) + 320 * 9525))

        for i in (4, 5):
            self.t.edit_edge(i, 3, widen)
        self.check(error="entire focal object")

    def test_missing_both_edges_in_middle_of_long_deck(self):
        self.remove((4, 5), 2, 5)
        self.check(error="missing continuous Morph pair")

    def test_longer_edit_and_open_ends(self):
        self.check(1, 4)
        self.check(7, 10)
        self.check(4, 7)
        self.remove((6, 7), 7)
        self.check(4, 7, error="missing continuous Morph pair !!subject7")

    def test_distinct_adjacent_sequences_do_not_expand_scope(self):
        self.remove((4, 5), 2, 5)
        self.remove((3,), 3)
        self.remove((6,), 4)
        self.check()

    def test_standalone_pair_among_plain_slides(self):
        def isolate(parts):
            for i in range(1, 11):
                key = f"ppt/slides/slide{i}.xml"
                root = ET.fromstring(parts[key])
                for g in root.findall(f".//{{{P}}}spTree/{{{P}}}grpSp"):
                    name = g.find(f".//{{{P}}}cNvPr").get("name")
                    if i not in (4, 5) or name not in self.t.names[3:5]:
                        g.getparent().remove(g)
                parts[key] = ET.tostring(root)

        self.t.rewrite(self.t.scene, isolate)
        self.check()
