"""Opt-in native picture clipping for one isolated subject on a quiet background.

Keep all source pixels in the package. Analysis needs Pillow and OpenCV, but
applying an approved plan and checking its native crop use only lxml.
"""

import hashlib
import io
import posixpath
import zipfile
from urllib.parse import unquote

import motion as m

A, X = m.A, m.X


def embedded(z, part, node):
    m.require(m.kind(node) == "pic", "select a standalone picture")
    obj = node.getparent().getparent()
    fill = obj.find(m.P + "blipFill")
    blip = fill.find(A + "blip")
    rid = blip.get("{" + m.NS["r"] + "}embed")
    folder, file = posixpath.split(part)
    rels = m.read(z, posixpath.join(folder, "_rels", file + ".rels"))
    target = next(
        (
            r.get("Target")
            for r in rels
            if r.get("Id") == rid
            and r.get("TargetMode") != "External"
            and r.get("Type", "").endswith("/image")
        ),
        None,
    )
    m.require(
        target and blip.get("{" + m.NS["r"] + "}link") is None,
        "use an embedded picture without a link",
    )
    path = posixpath.normpath(posixpath.join("/" + folder, unquote(target))).lstrip("/")
    return z.read(path), fill, obj.find(m.P + "spPr")


def fingerprint(z, part, node):
    payload, fill, sp = embedded(z, part, node)
    # Relationship IDs differ from slide to slide. Compare actual content instead.
    state = tuple(
        (e.tag, tuple(sorted(e.attrib.items())))
        for parent in (fill, sp)
        for el in parent
        if el.tag
        in (A + "srcRect", A + "tile", A + "stretch", A + "custGeom", A + "prstGeom")
        for e in el.iter()
    )
    return hashlib.sha256(payload).digest(), state


def analyse(payload, *, measure=False):
    try:
        import cv2 as cv
        import numpy as np
        from PIL import Image
    except (ImportError, OSError) as ex:
        raise ValueError(
            "Native outlines need Pillow and opencv-python-headless. Keep the original or supply a transparent image."
        ) from ex
    try:
        image = Image.open(io.BytesIO(payload))
    except Image.DecompressionBombError as exc:
        raise ValueError("image too large for automatic outlines") from exc
    with image as im:
        w, h = im.size
        m.require(
            im.format in ("JPEG", "PNG")
            and (
                im.mode in ("RGB", "L")
                or (
                    measure
                    and im.mode in ("RGBA", "LA")
                    and im.getchannel("A").getextrema() == (255, 255)
                )
            )
            and "transparency" not in im.info
            and im.getexif().get(274, 1) == 1,
            "use upright opaque RGB or grayscale JPEG/PNG. Keep existing transparency intact",
        )
        m.require(
            min(w, h) >= 64 and w * h <= 32_000_000,
            "use a clear, moderately sized image",
        )
        im.thumbnail((1600, 1600))
        pixels = np.asarray(im.convert("RGB"))
    h, w = pixels.shape[:2]
    # Use border statistics and local texture. Retain fine tips anywhere, including the corners.
    border = np.concatenate(
        [pixels[0], pixels[-1], pixels[:, 0], pixels[:, -1]]
    ).astype("int16")
    ground = np.median(border, axis=0)
    deviation = np.max(abs(border - ground), axis=1)
    limit = float(np.percentile(deviation, 95))
    m.require(
        limit < 90,
        "varied background. Preserve the full scene or choose an isolated subject",
    )
    gray = cv.cvtColor(pixels, cv.COLOR_RGB2GRAY)
    gradient = sum(abs(cv.Sobel(gray, cv.CV_16S, *axis)) for axis in ((1, 0), (0, 1)))
    contrast = np.max(abs(pixels.astype("int16") - ground), axis=2)
    mask = ((gradient > 30) | (contrast > max(42, limit * 1.5 + 10))).astype("uint8")
    radius = max(1, round(min(w, h) * 0.005))
    kernel = cv.getStructuringElement(
        cv.MORPH_ELLIPSE, (2 * radius + 1, 2 * radius + 1)
    )
    closed = cv.morphologyEx(mask, cv.MORPH_CLOSE, kernel)
    contours = sorted(
        cv.findContours(closed, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE)[0],
        key=cv.contourArea,
        reverse=True,
    )
    m.require(
        contours and 0.025 * w * h < cv.contourArea(contours[0]) < 0.93 * w * h,
        "uncertain outline. Keep the full picture",
    )
    area = cv.contourArea(contours[0])
    m.require(
        sum(cv.contourArea(c) for c in contours[1:]) < 0.04 * area,
        "several foreground regions. Keep related pieces together",
    )
    # Expand only the selected region. Never erase a strip to remove a label or scale bar.
    component = cv.connectedComponents(closed)[1]
    x, y = contours[0][0, 0]
    region = cv.dilate((component == component[y, x]).astype("uint8"), kernel)
    boundary = max(
        cv.findContours(region, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE)[0],
        key=cv.contourArea,
    )
    x, y, bw, bh = cv.boundingRect(boundary)
    m.require(
        x > 0 and y > 0 and x + bw < w and y + bh < h,
        "subject reaches the frame. Inspect extremities or use the full image",
    )
    path = cv.approxPolyDP(boundary, max(0.55, radius * 0.24), True).reshape(-1, 2)
    m.require(3 <= len(path) <= 3000, "outline is too intricate. Keep the original")
    return dict(
        size=[w, h], points=path.tolist(), digest=hashlib.sha256(payload).hexdigest()
    )


def prepare(deck, cast, selected):
    m.require(deck is not None, "--isolate requires --deck")
    names = set(cast if selected == ["all"] else selected)
    m.require(
        names and names.issubset(set(cast)),
        "--isolate takes all or specific subject names",
    )
    outlines = {}
    with zipfile.ZipFile(deck) as z:
        parts = m.order(z)
        for part, name in zip(parts, cast):
            if name in names:
                node = m.resolve(m.read(z, part), name)
                try:
                    payload, fill, sp = embedded(z, part, node)
                    eligible(node, fill, sp)
                    data = analyse(payload)
                    m.require(
                        name not in outlines or data == outlines[name],
                        "reused name with different pictures",
                    )
                    outlines[name] = data
                except (ValueError, OSError) as exc:
                    raise ValueError(
                        f"{name}: {exc}. Exclude this object from --isolate and preserve its frame."
                    ) from exc
        # Include off-stage duplicates, even when they wait more than one slide.
        return {
            str(i): {
                n.get("name"): outlines[n.get("name")]
                for n in m.nodes(m.read(z, p))
                if n.get("name") in outlines
            }
            for i, p in enumerate(parts, 1)
        }


def eligible(node, fill, sp):
    geom = sp.find(A + "prstGeom")
    crop = fill.find(A + "srcRect")
    stretch = fill.find(A + "stretch")
    m.require(
        geom is not None
        and geom.get("prst") == "rect"
        and (crop is None or not any(int(v) for v in crop.attrib.values()))
        and stretch is not None
        and not any(int(v) for e in stretch for v in e.attrib.values())
        and all(
            m.transform(node).get(k, "0") in ("0", "false") for k in ("flipH", "flipV")
        ),
        "preserve existing crops, tiling, flips and custom frames",
    )


def geometry(data):
    w, h = data["size"]
    points = data["points"]
    m.require(
        all(type(v) is int and 0 < v <= 1600 for v in (w, h))
        and 3 <= len(points) <= 3000
        and all(
            type(x) is int and type(y) is int and 0 < x < w and 0 < y < h
            for x, y in points
        ),
        "invalid outline",
    )
    xs, ys = zip(*points)
    m.require(max(xs) > min(xs) and max(ys) > min(ys), "empty outline")
    bounds = (min(xs) / w, min(ys) / h, 1 - max(xs) / w, 1 - max(ys) / h)
    crop = {key: str(round(100000 * v)) for key, v in zip("ltrb", bounds)}
    geom = X.Element(A + "custGeom", nsmap={"a": A[1:-1]})
    for tag in ["avLst", "gdLst", "ahLst", "cxnLst"]:
        X.SubElement(geom, A + tag)
    X.SubElement(geom, A + "rect", l="l", t="t", r="r", b="b")
    path = X.SubElement(
        X.SubElement(geom, A + "pathLst"), A + "path", w=str(w), h=str(h), stroke="0"
    )
    for i, (x, y) in enumerate(points):
        segment = X.SubElement(path, A + ("moveTo" if i == 0 else "lnTo"))
        X.SubElement(segment, A + "pt", x=str(x), y=str(y))
    X.SubElement(path, A + "close")
    return crop, geom


def apply(z, part, page, items, write):
    for name, data in items.items():
        import orbit

        node = orbit.body(m.resolve(page, name))
        payload, fill, sp = embedded(z, part, node)
        m.require(
            hashlib.sha256(payload).hexdigest() == data["digest"],
            f"image changed for {name}. Rebuild the outline",
        )
        crop, geom = geometry(data)
        old = fill.find(A + "srcRect")
        if write:
            eligible(node, fill, sp)
            if old is not None:
                fill.remove(old)
            fill.insert(1, X.Element(A + "srcRect", crop, nsmap={"a": A[1:-1]}))
            sp.replace(sp.find(A + "prstGeom"), geom)
        else:
            actual = sp.find(A + "custGeom")
            m.require(
                old is not None
                and old.attrib == crop
                and actual is not None
                and [(p.tag, p.attrib) for p in actual.iter()]
                == [(p.tag, p.attrib) for p in geom.iter()],
                "native outline changed for " + name,
            )


def _expand_transparency(image):
    """Indexed PNGs and color-key PNGs can store transparency outside an alpha band."""
    if "transparency" in image.info and "A" not in image.getbands():
        return image.convert("RGBA")
    return image


def foreground(z, part, node):
    """Read a plain picture's visible pixels without changing its frame or clipping it."""
    if m.kind(node) != "pic":
        return None
    try:
        import numpy as np
        from PIL import Image
    except (ImportError, OSError):
        return None
    try:
        payload, fill, sp = embedded(z, part, node)
        eligible(node, fill, sp)
        with Image.open(io.BytesIO(payload)) as im:
            if im.width * im.height > 32_000_000 or im.getexif().get(274, 1) != 1:
                return None
            im = _expand_transparency(im)
            shape = None
            alpha = im.getchannel("A") if "A" in im.getbands() else None
            extrema = alpha.getextrema() if alpha is not None else (255, 255)
            if extrema != (255, 255):
                # Check the source first. Downsampling alone can erase fine details.
                if extrema[1] < 12:
                    return {"empty": True}
                alpha.thumbnail((192, 192))
                mask = np.asarray(alpha) >= 12
            else:
                # Only measure confidently isolated subjects. A photo, poster or
                # multi-part layout keeps its full rectangle. Never strip a matte.
                # Some opaque PNGs store a uniformly solid alpha channel.
                shape = analyse(payload, measure=True)
                import cv2 as cv

                contour = np.asarray(shape["points"], dtype="int32")
                _, _, cw, ch = cv.boundingRect(contour)
                # Flat rectangular plates (posters, book covers) retain their
                # corners for collision checks even on a light surround.
                rectangular = cv.contourArea(contour) >= 0.90 * cw * ch
                im.thumbnail((192, 192))
                rgb = np.asarray(im.convert("RGB"), dtype="int16")
                border = np.concatenate((rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]))
                ground = np.median(border, axis=0)
                if np.percentile(abs(border - ground), 95) > 18:
                    return None
                mask = np.max(abs(rgb - ground), axis=2) > 36
                if rectangular:
                    shape = None
        y, x = np.nonzero(mask)
        if not x.size:
            return None
        h, w = mask.shape
        return {
            "points": ((x + 0.5) / w - 0.5, (y + 0.5) / h - 0.5),
            "matte": shape,
        }
    except (ValueError, TypeError, OSError, AttributeError, Image.DecompressionBombError):
        return None


def exposure(data, pose, canvas):
    """Count only foreground pixels, including at the corners of mirrored slides."""
    if not data:
        return 1.0
    if data.get("empty"):
        return 0.0
    from whole import coverage

    return coverage(data["points"], pose, canvas)


def focus_inside(z, part, node, pose, canvas):
    """Allow transparent margins outside the frame, never trim the visible artwork."""
    x, y, w, h, _ = pose

    def inside(x0, y0, x1, y1):
        return min(x0, y0, canvas[0] - x1, canvas[1] - y1) >= -0.01

    left, top = x - w / 2, y - h / 2
    if inside(left, top, left + w, top + h):
        return True
    if m.kind(node) != "pic":
        return False
    payload, fill, sp = embedded(z, part, node)
    # Native vector artwork has no raster alpha bounds. Leave the outside margin
    # for the required visual check instead of treating the whole SVG as opaque.
    if b"<svg" in payload[:512] and b"http://www.w3.org/2000/svg" in payload[:512]:
        return None
    try:
        from PIL import Image
    except (ImportError, OSError):
        return None
    try:
        eligible(node, fill, sp)
        with Image.open(io.BytesIO(payload)) as im:
            if im.width * im.height > 32_000_000:
                return False
            im = _expand_transparency(im)
            if "A" not in im.getbands():
                return False
            box = im.getchannel("A").getbbox()
            if box is None:
                return False
            x0, y0, x1, y1 = box
            return inside(
                left + w * x0 / im.width, top + h * y0 / im.height,
                left + w * x1 / im.width, top + h * y1 / im.height,
            )
    except (ValueError, OSError, AttributeError, Image.DecompressionBombError):
        return False


def existing(deck, cast, profiles, ink=None):
    """Measure existing alpha or polygon masks without editing or cropping any art."""
    try:
        import cv2 as cv
        import numpy as np
        from PIL import Image
    except (ImportError, OSError):
        return profiles

    with zipfile.ZipFile(deck) as z:
        for i, (part, name) in enumerate(zip(m.order(z), cast)):
            if profiles[i]:
                continue
            node = m.resolve(m.read(z, part), name)
            if m.kind(node) != "pic":
                continue
            if ink is not None:
                ink[i] = foreground(z, part, node)
                if ink[i] and ink[i].get("matte"):
                    profiles[i] = dict(ink[i]["matte"], opaque=True)
                    continue
            try:
                payload, fill, sp = embedded(z, part, node)
                path = sp.find(A + "custGeom/" + A + "pathLst/" + A + "path")
                if (
                    path is not None
                    and len(sp.findall(".//" + A + "path")) == 1
                    and all(
                        p.tag in (A + "moveTo", A + "lnTo", A + "close") for p in path
                    )
                    and all(
                        m.transform(node).get(k, "0") in ("0", "false")
                        for k in ("flipH", "flipV")
                    )
                ):
                    size = [int(path.get(k)) for k in ("w", "h")]
                    pts = [
                        [int(n.get(k)) for k in ("x", "y")] for n in path.iter(A + "pt")
                    ]
                    if min(size) > 0 and len(pts) >= 3:
                        profiles[i] = {"size": size, "points": pts}
                    continue
                eligible(node, fill, sp)
                with Image.open(io.BytesIO(payload)) as im:
                    if im.width * im.height > 32_000_000:
                        continue
                    im = _expand_transparency(im)
                    if "A" not in im.getbands():
                        continue
                    im.thumbnail((800, 800))
                    y, x = np.nonzero(np.asarray(im.getchannel("A")) >= 12)
                    if len(x) > 3:
                        points = cv.convexHull(np.column_stack((x, y)).astype("int32"))
                        profiles[i] = {
                            "size": im.size,
                            "points": points.reshape(-1, 2).tolist(),
                        }
            except (
                ValueError,
                TypeError,
                AttributeError,
                OSError,
                Image.DecompressionBombError,
            ):
                continue  # Unknown frames retain the full conservative rectangle.
    return profiles
