#!/usr/bin/env python3
"""Look for cut ends on images intended to show one whole, isolated object.

Check source assets and their projected previews. Skip inset details, photographs of
scenes, posters and other intentional frames. Signals call for visual review.
A lack of signals does not establish completeness or verify slide cropping.
"""

import argparse
import io
import json
import math
import zipfile
from pathlib import Path


def coverage(points, pose, canvas):
    """Fraction of foreground inside the slide after the saved rotation."""
    x, y, w, h, angle = pose
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    u, v = points
    px = x + c * u * w - s * v * h
    py = y + s * u * w + c * v * h
    return float(((px >= 0) & (px < canvas[0]) & (py >= 0) & (py < canvas[1])).mean())


def inspect_image(path, ring=False, *, previews=None, canvas=None):
    try:
        import cv2 as cv
        import numpy as np
        from PIL import Image
    except (ImportError, OSError) as exc:
        raise ValueError(
            "Use the optional outline dependencies or inspect visually"
        ) from exc

    try:
        with Image.open(path) as image:
            if (
                image.width * image.height > 32_000_000
                or min(image.size) < 64
                or image.getexif().get(274, 1) != 1
                or getattr(image, "is_animated", False)
            ):
                raise ValueError("Use an upright, single image of moderate size")
            image.thumbnail((1200, 1200))
            pixels = np.asarray(image.convert("RGBA"))
    except Image.DecompressionBombError as exc:
        raise ValueError("Image too large for inspection") from exc

    # An alpha border can surround an opaque photo with its own white margin.
    mask = pixels[:, :, 3] >= 96
    x, y, w, h = cv.boundingRect(mask.astype("uint8"))
    if min(w, h) < 16:
        return {"review": ["no reliable silhouette"]}
    ox, oy = x, y
    mask = mask[y : y + h, x : x + w]
    if mask.mean() > 0.99:
        rgb = pixels[y : y + h, x : x + w, :3].astype("int16")
        edge = np.concatenate((rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]))
        ground = np.median(edge, axis=0)
        if np.mean(np.max(abs(edge - ground), axis=1) <= 24) < 0.50:
            return {"review": ["background is not uniform"]}
        mask = mask & (np.max(abs(rgb - ground), axis=2) > 36)

    # Examine the outline itself. Padding a severed arch must not silence the warning.
    n, labels, stats, _ = cv.connectedComponentsWithStats(mask.astype("uint8"))
    if n < 2:
        return {"review": ["no reliable silhouette"]}
    main = 1 + stats[1:, cv.CC_STAT_AREA].argmax()
    x, y, w, h, area = stats[main]
    if min(w, h) < 16 or area < mask.size * 0.01:
        return {"review": ["foreground too small"]}
    subject = labels[y : y + h, x : x + w] == main
    band = max(1, round(min(w, h) / 500))
    edges = {
        "top": subject[:band].any(axis=0),
        "bottom": subject[-band:].any(axis=0),
        "left": subject[:, :band].any(axis=1),
        "right": subject[:, -band:].any(axis=1),
    }
    # Count contact across disconnected tips as well as a single flat end.
    flat = [name for name, row in edges.items() if row.mean() >= 0.22]
    issues = ["flat ends at " + ", ".join(flat)] if flat else []
    if mask.sum() - area > area * 0.10:
        issues.append("multiple substantial foreground regions")
    if ring:
        # Count enclosed openings collectively, allowing a spoked wheel.
        contours, _ = cv.findContours(
            subject.astype("uint8"), cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE
        )
        enclosed = sum(map(cv.contourArea, contours)) - area
        if enclosed < w * h * 0.05:
            issues.append("no clear enclosed opening")
    report = {"review": issues}
    if previews:
        # Keep the original padding in the coordinate system, including transparent
        # borders. Only foreground pixels can establish a visible preview.
        yy, xx = np.nonzero(subject)
        points = (
            (xx + x + ox + 0.5) / pixels.shape[1] - 0.5,
            (yy + y + oy + 0.5) / pixels.shape[0] - 0.5,
        )
        report["preview_fraction"] = {}
        for slide, pose in previews.items():
            fraction = coverage(points, pose, canvas)
            report["preview_fraction"][slide] = round(fraction, 4)
            if fraction < 0.03:
                issues.append(f"slide {slide}: little or no foreground in the preview")
    return report


def inspect_deck(deck, sequence, ring=False):
    """Check each focal image and its adjacent positions, excluding detail insets."""
    import carousel
    import continuity
    import motion as m
    import orbit
    import outline
    import turntable

    cfg = json.loads(sequence.read_text(encoding="utf-8-sig"), object_pairs_hook=m.unique)
    names = turntable.subjects(cfg)
    rows = []
    with zipfile.ZipFile(deck) as z:
        files = m.order(z)
        size = m.read(z, "ppt/presentation.xml").find(m.P + "sldSz")
        m.require(size is not None, "missing slide dimensions")
        canvas = tuple(int(size.get(k)) / 9525 for k in ("cx", "cy"))
        m.require(len(files) == len(names), "supply one focal name per slide")
        for index, (part, name) in enumerate(zip(files, names), 1):
            try:
                node = orbit.body(m.resolve(m.read(z, part), name))
                data, fill, sp = outline.embedded(z, part, node)
                previews = {
                    j: continuity.picture_pose(
                        fill, carousel.pose(m.read(z, files[j - 1]), name)
                    )
                    for j in (index - 1, index + 1)
                    if 1 <= j <= len(files)
                }
                report = inspect_image(
                    io.BytesIO(data), ring, previews=previews, canvas=canvas
                )
                issues = report["review"]
                crop = fill.find(m.A + "srcRect")
                if crop is not None and any(int(v) for v in crop.attrib.values()):
                    issues.append("inspect the saved picture crop")
                geom = sp.find(m.A + "prstGeom")
                if geom is None or geom.get("prst") != "rect":
                    issues.append("inspect the native mask against the original")
            except (OSError, ValueError, AttributeError, KeyError, TypeError) as exc:
                report = {"review": [str(exc)]}
            rows.append({"slide": index, "subject": name, **report})
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", nargs="*", type=Path)
    parser.add_argument("--ring", action="store_true", help="expect an open center")
    parser.add_argument("--deck", nargs=2, type=Path, metavar=("PPTX", "SEQUENCE"))
    args = parser.parse_args()
    if bool(args.images) == bool(args.deck):
        parser.error("provide image files or --deck PPTX SEQUENCE")
    rows = []
    if args.deck:
        try:
            rows = inspect_deck(*args.deck, ring=args.ring)
        except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as exc:
            parser.error(str(exc))
    for image in args.images:
        try:
            result = inspect_image(image, args.ring)
        except (ValueError, OSError) as exc:
            result = {"review": [str(exc)]}
        rows.append({"image": str(image), **result})
    print(json.dumps(rows, indent=2, ensure_ascii=False))
    return int(any(row["review"] for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())
