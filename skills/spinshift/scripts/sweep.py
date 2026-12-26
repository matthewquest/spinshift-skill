#!/usr/bin/env python3
"""Sample possible overlaps between named layers on two adjacent Morph slides."""

import argparse
import hashlib
import io
import itertools
import json
import math
import posixpath
import sys
import zipfile
from urllib.parse import unquote

try:
    from PIL import Image, ImageChops, UnidentifiedImageError
    from PIL.Image import Resampling
except (ImportError, OSError):
    sys.exit(
        "Optional overlap sampling requires Pillow 9.1+. Inspect the transition visually if it is unavailable."
    )

from motion import (
    MORPH,
    NS,
    A,
    P,
    X,
    kind,
    order,
    read,
    require,
    resolve,
    transform,
    view,
)


def picture(z, part, node):
    """Return a raster silhouette only for plain embedded pictures."""
    if kind(node) != "pic":
        return None
    pic = node.getparent().getparent()
    fill = pic.find(P + "blipFill")
    xf = transform(node)
    if fill is None or xf is None or fill.find(A + "tile") is not None:
        return None
    if any(xf.get(k, "0") not in ("0", "false") for k in ("flipH", "flipV")):
        return None
    if (
        any(e.get("prst") != "rect" for e in pic.iter(A + "prstGeom"))
        or pic.find(".//" + A + "custGeom") is not None
    ):
        return None
    for tag in ("srcRect", "fillRect"):
        for rect in fill.iter(A + tag):
            if any(v != "0" for v in rect.attrib.values()):
                return None
    blip = fill.find(A + "blip")
    if blip is None or any("alpha" in e.tag.lower() for e in blip):
        return None
    rid = blip.get("{" + NS["r"] + "}embed")
    folder, file = posixpath.split(part)
    rels = read(z, posixpath.join(folder, "_rels", file + ".rels"))
    for rel in rels:
        if rid and rel.get("Id") == rid and rel.get("TargetMode") != "External":
            path = posixpath.normpath(
                posixpath.join("/" + folder, unquote(rel.get("Target")))
            ).lstrip("/")
            raw = z.read(path)
            try:
                with Image.open(io.BytesIO(raw)) as image:
                    alpha = image.convert("RGBA").getchannel("A")
                    return hashlib.sha256(raw).digest(), alpha
            except UnidentifiedImageError:
                return None
    return None


def layer(z, parts, pages, name):
    require(not name.startswith("#"), "use names shared across slides, not numeric IDs")
    nodes = [resolve(p, name) for p in pages]
    require(kind(nodes[0]) == kind(nodes[1]), name + ": object type changed")
    import orbit

    poses = []
    for node in nodes:
        if orbit.parts(node):
            state, pivot, _, _ = orbit.read(node)
            poses.append((*state, pivot))
            continue
        item = view(node)
        require(
            "box" in item and min(item["box"][2:]) > 0,
            name + ": explicit positive size required",
        )
        x, y, w, h = item["box"]
        poses.append((x + w / 2, y + h / 2, w, h, item["angle"]))
    a, b = (picture(z, f, orbit.body(n)) for f, n in zip(parts, nodes))
    source = a[1] if a and b and a[0] == b[0] else None
    return poses, source


def footprint(layer, progress, size):
    (a, b), source = layer
    x, y, w, h = [u + (v - u) * progress for u, v in zip(a[:4], b[:4])]
    delta = (b[4] - a[4] + 180) % 360 - 180
    if len(a) == 6 and len(b) == 6:
        import orbit

        require(math.dist(a[5], b[5]) < 0.01, "pivot moves during handoff")
        cx, cy = a[5]
        dx, dy = orbit.rotate(a[0] - cx, a[1] - cy, delta * progress)
        x, y = cx + dx, cy + dy
    rad = math.radians(a[4] + delta * progress)
    c, s = math.cos(rad), math.sin(rad)
    if source is None:
        source = Image.new("L", (1, 1), 255)
    # Inverse mapping keeps memory bounded by the canvas, even for off-slide poses.
    u, v = source.width / w, source.height / h
    coef = (
        u * c,
        u * s,
        u * (w / 2 - c * x - s * y),
        -v * s,
        v * c,
        v * (h / 2 + s * x - c * y),
    )
    return source.transform(
        size, Image.Transform.AFFINE, coef, resample=Resampling.NEAREST
    ).point(lambda value: 255 if value >= 128 else 0)


def sample(z, start, names, steps):
    parts = order(z)
    require(1 <= start < len(parts), "start slide must have a following slide")
    require(len(set(names)) == len(names) >= 2, "choose at least two different names")
    require(steps > 0, "steps must be positive")
    parts = parts[start - 1 : start + 1]
    pages = [read(z, f) for f in parts]
    require(
        pages[1].find(".//" + P + "transition/" + MORPH) is not None,
        "no incoming Morph on next slide",
    )
    dims = read(z, "ppt/presentation.xml").find(P + "sldSz")
    require(dims is not None, "missing slide dimensions")
    size = tuple(round(int(dims.get(k)) / 9525) for k in ("cx", "cy"))
    require(min(size) > 0, "invalid slide dimensions")
    layers = {n: layer(z, parts, pages, n) for n in names}
    pairs = {
        (a, b): {"pair": [a, b], "peak_px": 0, "progress": None}
        for a, b in itertools.combinations(names, 2)
    }
    for i in range(steps + 1):
        t = i / steps
        masks = {n: footprint(obj, t, size) for n, obj in layers.items()}
        for (a, b), info in pairs.items():
            overlap = ImageChops.darker(masks[a], masks[b])
            bbox = overlap.getbbox()
            if bbox:
                count = overlap.crop(bbox).histogram()[255]
                if count > info["peak_px"]:
                    info.update(peak_px=count, progress=round(t, 6), bounds=list(bbox))
    return {
        "from": start,
        "to": start + 1,
        "canvas_px": size,
        "samples": steps + 1,
        "models": {
            n: "alpha" if obj[1] is not None else "box" for n, obj in layers.items()
        },
        "pairs": list(pairs.values()),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("deck")
    parser.add_argument("start", type=int)
    parser.add_argument("names", nargs="+")
    parser.add_argument(
        "--steps", type=int, default=40, help="number of progress intervals"
    )
    args = parser.parse_args()
    with zipfile.ZipFile(args.deck) as z:
        print(
            json.dumps(
                sample(z, args.start, args.names, args.steps),
                indent=2,
                ensure_ascii=False,
            )
        )


if __name__ == "__main__":
    try:
        main()
    except (
        KeyError,
        TypeError,
        ValueError,
        OSError,
        AttributeError,
        X.XMLSyntaxError,
        zipfile.BadZipFile,
        Image.DecompressionBombError,
    ) as error:
        sys.exit("sweep: " + str(error))
