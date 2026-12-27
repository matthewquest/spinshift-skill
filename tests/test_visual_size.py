"""Compare intact pictures with different amounts of empty surround."""

import io
import unittest
from zipfile import ZipFile

import test_outline


@unittest.skipUnless(test_outline.HAS_IMAGES, "optional image libraries")
class TestVisualSize(unittest.TestCase):
    def test_different_margins_match_at_focus(self):
        from PIL import Image, ImageDraw

        for transparent in (False, True):
            with self.subTest(transparent=transparent):
                fixture = test_outline.TestOutline()
                self.addCleanup(fixture.doCleanups)
                case = fixture.stage()
                pictures = {}
                radii = (105, 75)
                for i, radius in enumerate(radii, 1):
                    # Include an opaque PNG that happens to store an alpha channel.
                    bg = (0, 0, 0, 0 if transparent else 255)
                    im = Image.new("RGBA", (230, 160), bg)
                    x, y = radius, round(radius * 0.65)
                    ImageDraw.Draw(im).ellipse(
                        (115 - x, 80 - y, 115 + x, 80 + y), fill="white"
                    )
                    if not transparent and i == 1:
                        im = im.convert("RGB")
                    buf = io.BytesIO()
                    im.save(buf, "PNG")
                    pictures[f"ppt/media/art{i}.png"] = buf.getvalue()
                case.rewrite(case.source, lambda parts: parts.update(pictures))
                case.plan = case.command(
                    "plan",
                    case.sequence,
                    "--deck",
                    case.source,
                    "--focus",
                    "350",
                    "360",
                    "535",
                    "--lane",
                    "0",
                    "660",
                )
                visible = []
                for i, radius in enumerate(radii, 1):
                    name = case.names[i - 1]
                    row = case.plan[str(i)]
                    self.assertNotIn("outlines", row)
                    w, h = row["poses"][name]["box"][2:]
                    self.assertAlmostEqual(w / h, 230 / 160)
                    self.assertLessEqual(w, 535)
                    neighbor = case.plan[str(3 - i)]["poses"][name]
                    self.assertEqual(neighbor["box"][2:], [w, h])
                    visible.append((2 * radius + 1) * w / 230)
                self.assertAlmostEqual(visible[0] / visible[1], 1, delta=0.04)
                case.build()
                case.command(
                    "deliver",
                    case.scene,
                    case.sequence,
                    "--slides",
                    "2",
                    "--out",
                    case.final,
                )
                with ZipFile(case.final) as z:
                    for path, data in pictures.items():
                        self.assertEqual(z.read(path), data)

    def test_corners_covers_and_custom_frames_do_not_set_the_scale(self):
        import numpy as np
        import placement

        theta = np.arange(32) * np.pi / 16
        disc = np.stack((np.cos(theta), np.sin(theta)), axis=1)
        cover = np.array([[-0.2, -0.32], [0.2, -0.32], [0.2, 0.32], [-0.2, 0.32]])
        hulls = [disc * 0.45, disc * 0.36, disc * 0.04 + 0.4, cover, disc * 0.33]
        ink = [{"points": h.T} for h in hulls[:-1]] + [None]
        weights = placement.visual_scales(hulls, ink)
        np.testing.assert_allclose(weights, [0.8, 1, 1, 1, 1])

    def test_tight_focus_keeps_the_minimum_frame_size(self):
        import numpy as np
        import placement

        theta = np.arange(32) * np.pi / 16
        circle = np.stack((np.cos(theta), np.sin(theta)), axis=1)
        hulls = [circle * radius for radius in (0.45, 0.31)]
        profiles = [dict(size=(100, 100), points=(h + 0.5) * 100) for h in hulls]
        stations = placement.arrange(
            [(100, 100)] * 2,
            (1280, 720),
            (350, 360, 95),
            {"exit": (0, 0, 0, -72), "focus": (0, 0, 0, 0)},
            profiles=profiles,
            ink=[{"points": h.T} for h in hulls],
        )
        self.assertGreaterEqual(
            min(stations["scales"]) * stations["focus"][2], 720 * 0.12
        )
