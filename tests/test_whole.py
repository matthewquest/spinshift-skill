"""Check synthetic source masks without customer files or network access."""

import io
import sys
import unittest
from pathlib import Path

from lxml import etree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/spinshift/scripts"))
import continuity
import whole

try:
    import cv2
    import numpy as np
    from PIL import Image

    HAS_IMAGES = bool(cv2.__version__)
except (ImportError, OSError):
    HAS_IMAGES = False


class TestPictureBounds(unittest.TestCase):
    def test_nearly_invisible_picture_effects_do_not_count_as_previews(self):
        a = continuity.A
        fill = ET.Element("fill")
        blip = ET.SubElement(fill, a + "blip")
        ET.SubElement(blip, a + "alphaModFix", amt="20%")
        pose = (200, 300, 100, 200, 90)
        self.assertEqual(continuity.picture_pose(fill, pose), pose)
        ET.SubElement(blip, a + "alphaModFix", amt="20000")
        with self.assertRaisesRegex(ValueError, "nearly transparent"):
            continuity.picture_pose(fill, pose)
        blip.clear()
        ET.SubElement(blip, a + "alphaRepl", a="1%")
        with self.assertRaisesRegex(ValueError, "nearly transparent"):
            continuity.picture_pose(fill, pose)

    def test_asymmetric_inset_turns_with_picture(self):
        a = continuity.A
        fill = ET.Element("fill")
        ET.SubElement(fill, a + "blip")
        stretch = ET.SubElement(fill, a + "stretch")
        ET.SubElement(stretch, a + "fillRect", l="10%", t="20000")
        pose = continuity.picture_pose(fill, (200, 300, 100, 200, 90))
        for actual, expected in zip(pose, (180, 305, 90, 160, 90)):
            self.assertAlmostEqual(actual, expected)


@unittest.skipUnless(HAS_IMAGES, "optional image libraries")
class TestWhole(unittest.TestCase):
    def setUp(self):
        y, x = np.ogrid[-100:101, -100:101]
        self.d2 = y * y + x * x
        self.ring = (self.d2 > 56**2) & (self.d2 <= 87**2)

    def audit(self, mask, alpha=False, ring=False):
        im = Image.fromarray(np.where(mask, 30, 255).astype("uint8"))
        if alpha:
            im = im.convert("RGBA")
            im.putalpha(Image.fromarray(mask.astype("uint8") * 255))
        stream = io.BytesIO()
        im.save(stream, "PNG")
        return whole.inspect_image(stream, ring)["review"]

    def test_padding_is_not_a_preview(self):
        # The slide includes the leftmost 30 pixels of a 401-pixel image.
        # The foreground is near its center, even after the preview rotates.
        mask = np.pad(self.ring, 100)
        for alpha in (False, True):
            im = Image.fromarray(np.where(mask, 25, 255).astype("uint8"))
            if alpha:
                im.putalpha(Image.fromarray(mask.astype("uint8") * 255))
            stream = io.BytesIO()
            im.save(stream, "PNG")
            report = whole.inspect_image(
                stream, True, canvas=(1280, 720),
                previews={1: (640, 890, 401, 401, 72), 3: (640, -25, 401, 401, -72)},
            )
            self.assertEqual(report["preview_fraction"][1], 0)
            self.assertGreater(report["preview_fraction"][3], 0.20)
            self.assertEqual(report["review"], ["slide 1: little or no foreground in the preview"])

    def test_whole_ring(self):
        for transparent in (False, True):
            self.assertFalse(self.audit(self.ring, transparent, True))

    def test_cut_arch_with_and_without_padding(self):
        for padding in (0, 17):
            for transparent in (False, True):
                arch = np.pad(self.ring[:101], padding)
                self.assertIn("flat ends at bottom", self.audit(arch, transparent))

    def test_strip_cut_at_two_sides(self):
        section = np.pad(self.ring[2:49, 68:133], 35)
        self.assertIn("left, right", " ".join(self.audit(section)))

    def test_ring_is_opt_in(self):
        disk = self.d2 < 87**2
        self.assertFalse(self.audit(disk))
        self.assertIn("no clear enclosed opening", self.audit(disk, ring=True))

    def test_ring_with_a_gap(self):
        broken = self.ring.copy()
        broken[129:140, 140:] = False
        self.assertIn("no clear enclosed opening", self.audit(broken, ring=True))

    def test_ambiguous_image(self):
        self.assertTrue(self.audit(np.zeros_like(self.ring)))

    def test_picture_effects_applied_to_every_copy(self):
        import test_outline

        fixture = test_outline.TestOutline()
        self.addCleanup(fixture.doCleanups)
        case = fixture.stage()
        case.plan = case.command(
            "plan", case.sequence, "--deck", case.source, "--focus", "340", "360", "565"
        )
        case.build()
        original = case.scene.read_bytes()
        a = continuity.A

        def modify(parts):
            for i in (1, 2):
                path = f"ppt/slides/slide{i}.xml"
                page = ET.fromstring(parts[path])
                for blip in page.iter(a + "blip"):
                    ET.SubElement(blip, a + "alphaModFix", amt=alpha)
                for stretch in page.iter(a + "stretch"):
                    ET.SubElement(stretch, a + "fillRect", **dict.fromkeys("ltrb", inset))
                parts[path] = ET.tostring(page)

        for alpha, inset, error, warning in (
            ("0", "0", "fully transparent", "fully transparent"),
            ("100000", "37500", "negligible carousel preview", "no foreground"),
            ("98000", "500", None, None),
        ):
            with self.subTest(alpha=alpha, inset=inset):
                case.scene.write_bytes(original)
                case.rewrite(case.scene, modify)
                case.command(
                    "deliver", case.scene, case.sequence, "--slides", "2",
                    "--out", case.final, error=error,
                )
                if warning:
                    for row in whole.inspect_deck(case.scene, case.sequence):
                        self.assertIn(warning, " ".join(row["review"]))

    def test_saved_orbit_reports_native_crop_even_for_intact_source(self):
        import test_outline

        fixture = test_outline.TestOutline()
        self.addCleanup(fixture.doCleanups)
        case = fixture.stage()
        case.build()
        rows = whole.inspect_deck(case.scene, case.sequence)
        self.assertEqual([r["subject"] for r in rows], case.names[:2])
        self.assertNotIn("inspect the saved picture crop", rows[0]["review"])
        self.assertIn("inspect the saved picture crop", rows[1]["review"])
        self.assertIn("inspect the native mask against the original", rows[1]["review"])
