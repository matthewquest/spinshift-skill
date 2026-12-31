"""Compare the saved playback settings of synthetic carousel revisions."""

import shutil
import unittest

from lxml import etree as ET

import test_turntable
from test_motion import A, P


class TestMatchMotion(unittest.TestCase):
    def setUp(self):
        case = self.case = test_turntable.TestTurntable()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.plan["5"]["transition"].update(click=False, auto_ms=4000)
        case.build()
        self.reference = case.root / "approved.pptx"
        shutil.copyfile(case.scene, self.reference)

    def match(self, error=None):
        case = self.case
        return case.command(
            "deliver", case.scene, case.sequence, "--slides", "10",
            "--out", case.final, "--match-motion", self.reference, error=error,
        )

    def change_transition(self, slide, **settings):
        def update(parts):
            part = f"ppt/slides/slide{slide}.xml"
            page = ET.fromstring(parts[part])
            for transition in page.iter(f"{{{P}}}transition"):
                transition.attrib.update(settings)
            parts[part] = ET.tostring(page)

        self.case.rewrite(self.case.scene, update)

    def test_click_advance_changed(self):
        self.change_transition(4, advClick="0")
        self.match(error="slide 4:")

    def test_full_delivery_requires_a_way_to_advance_even_without_a_reference(self):
        self.change_transition(4, advClick="false")
        self.case.deliver(error="slide 4: no click")

    def test_instant_morph_is_not_a_handoff(self):
        self.change_transition(4, **{"{http://schemas.microsoft.com/office/powerpoint/2010/main}dur": "0"})
        self.case.deliver(error="3 -> 4 missing positive duration")

    def test_immediate_advance_added(self):
        self.change_transition(4, advTm="0")
        self.match(error="slide 4:")

    def test_auto_delay_changed(self):
        self.change_transition(5, advTm="4001")
        self.match(error="slide 5:")

    def test_equivalent_timings(self):
        def update(parts):
            part = "ppt/slides/slide5.xml"
            page = ET.fromstring(parts[part])
            for transition in page.iter(f"{{{P}}}transition"):
                duration = f"{{{transition.nsmap['p14']}}}dur"
                transition.set(duration, "0" + transition.get(duration))
                transition.set("advClick", "false")
                transition.set("advTm", "04000")
            parts[part] = ET.tostring(page)

        self.case.rewrite(self.case.scene, update)
        self.assertTrue(self.match()["matched_motion"])

    def test_equivalent_reference_rotations(self):
        def update(parts):
            part = "ppt/slides/slide10.xml"
            page = ET.fromstring(parts[part])
            for xf in page.findall(f".//{{{P}}}grpSpPr/{{{A}}}xfrm"):
                xf.set("rot", str(int(xf.get("rot", "0")) + 360 * 60000))
            parts[part] = ET.tostring(page)

        self.case.rewrite(self.reference, update)
        self.assertTrue(self.match()["matched_motion"])
