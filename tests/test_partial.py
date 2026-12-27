"""Check an edited range using only unambiguous neighboring carousel context."""

import unittest

from lxml import etree as ET

import test_turntable
from test_motion import P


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
