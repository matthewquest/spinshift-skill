"""Small synthetic embedded picture tests. Never fetch customer assets."""

import io
import json
import sys
import unittest
from zipfile import ZipFile

import test_turntable
from test_motion import SCRIPTS, A, P, R

sys.path.insert(0, str(SCRIPTS))
import outline

try:
    import cv2
    import numpy as np
    from PIL import Image

    HAS_IMAGES = bool(cv2.__version__)
except (ImportError, OSError):
    HAS_IMAGES = False


@unittest.skipUnless(HAS_IMAGES, "optional image libraries")
class TestOutline(unittest.TestCase):
    def image(self, second=False, touch=False, light=False, transparent=False):
        # Non-square object with a thin off-axis extension near the lower corner.
        a = np.zeros((160, 230), dtype="uint8")
        a[32:122, 27:158] = 230
        a[105:115, 150:201] = 230
        a[113 : 160 if touch else 154, 196:201] = 230
        if second:
            a[21:68, 175:220] = 220
        im = Image.fromarray(255 - a if light else a)
        if transparent:
            im = im.convert("RGBA")
        out = io.BytesIO()
        im.save(out, "PNG")
        return out.getvalue()

    def test_edge_survives_at_either_polarity(self):
        for light in (True, False):
            item = outline.analyse(self.image(light=light))
            self.assertGreaterEqual(max(y for x, y in item["points"] if x >= 194), 153)
            crop, _ = outline.geometry(item)
            self.assertLess(int(crop["b"]), 4500)

    def test_ambiguous_photos_are_not_silently_clipped(self):
        for option in ["second", "touch", "transparent"]:
            with self.subTest(option=option), self.assertRaises(ValueError):
                outline.analyse(self.image(**{option: True}))

    def stage(self):
        case = test_turntable.TestTurntable()
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.source = case.root / "pictures.pptx"
        case.sequence.write_text(
            json.dumps(
                {
                    "subjects": case.names[:2],
                    "purposes": ["Reveal the longer tip on the second object."],
                }
            )
        )
        with ZipFile(case.source, "w") as z:
            z.writestr(
                "ppt/presentation.xml",
                f'<p:presentation xmlns:p="{P}" xmlns:r="{R}"><p:sldIdLst><p:sldId r:id="s1"/><p:sldId r:id="s2"/></p:sldIdLst><p:sldSz cx="12192000" cy="6858000"/></p:presentation>',
            )
            z.writestr(
                "ppt/_rels/presentation.xml.rels",
                "<Relationships>"
                + "".join(
                    f'<Relationship Id="s{i}" Type="{R}/slide" Target="slides/slide{i}.xml"/>'
                    for i in (1, 2)
                )
                + "</Relationships>",
            )
            for i in (1, 2):
                z.writestr(f"ppt/media/art{i}.png", self.image(light=i == 1))
                z.writestr(
                    f"ppt/slides/_rels/slide{i}.xml.rels",
                    "<Relationships>"
                    + "".join(
                        f'<Relationship Id="art{j}" Type="{R}/image" Target="../media/art{j}.png"/>'
                        for j in (1, 2)
                    )
                    + "</Relationships>",
                )
                pics = "".join(
                    f'<p:pic><p:nvPicPr><p:cNvPr id="{j}" name="{case.names[j - 1]}"/></p:nvPicPr><p:blipFill><a:blip r:embed="art{j}"/><a:stretch/></p:blipFill><p:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="2190750" cy="1524000"/></a:xfrm><a:prstGeom prst="rect"/></p:spPr></p:pic>'
                    for j in (1, 2)
                )
                z.writestr(
                    f"ppt/slides/slide{i}.xml",
                    f'<p:sld xmlns:p="{P}" xmlns:a="{A}" xmlns:r="{R}"><p:cSld><p:spTree>{pics}</p:spTree></p:cSld></p:sld>',
                )
        case.plan = case.command(
            "plan",
            case.sequence,
            "--deck",
            case.source,
            "--focus",
            "340",
            "360",
            "565",
            "--lane",
            "0",
            "670",
            "--isolate",
            case.names[1],
        )
        return case

    def test_native_clipping_and_source_integrity(self):
        c = self.stage()
        self.assertEqual(c.plan["1"]["outlines"], c.plan["2"]["outlines"])
        c.build()
        with ZipFile(c.scene) as z:
            self.assertEqual(z.read("ppt/media/art2.png"), self.image())
            for i in (1, 2):
                xml = z.read(f"ppt/slides/slide{i}.xml")
                self.assertEqual(xml.count(b"<a:custGeom"), 1)
                self.assertEqual(xml.count(b"<a:srcRect"), 1)
        c.command("deliver", c.scene, c.sequence, "--slides", "2", "--out", c.final)
        self.assertEqual(c.scene.read_bytes(), c.final.read_bytes())

    def test_changed_image_and_drift_are_rejected(self):
        c = self.stage()
        original = c.plan["1"].pop("outlines")
        c.build()
        c.command(
            "deliver",
            c.scene,
            c.sequence,
            "--slides",
            "2",
            "--out",
            c.final,
            error="picture or crop differs",
        )
        original[c.names[1]]["digest"] = "changed"
        c.plan["1"]["outlines"] = original
        c.cues.write_text(json.dumps(c.plan))
        c.command(
            "apply",
            c.source,
            "--plan",
            c.cues,
            "--out",
            c.final,
            script="motion.py",
            error="image changed",
        )
