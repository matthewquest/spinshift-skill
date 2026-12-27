"""Find a common path for subjects with different aspect ratios, in slide pixels.

Use oriented rectangles for planning, even for irregular artwork. A separating
axis at each sampled point is a conservative estimate, not a playback engine.
"""

import math
import zipfile

import motion as m


def dimensions(values):
    m.require(
        isinstance(values, (tuple, list)) and len(values) == 2,
        "use [width, height] for each subject",
    )
    w, h = map(m.scalar, values)
    m.require(w > 0 and h > 0, "width and height must be positive")
    return w, h


def from_deck(path, names):
    with zipfile.ZipFile(path) as z:
        slides = m.order(z)
        m.require(
            len(names) == len(slides),
            "supply one subject for each slide of the base deck",
        )
        size = m.read(z, "ppt/presentation.xml").find(m.P + "sldSz")
        m.require(size is not None, "missing slide dimensions")
        canvas = dimensions([int(size.get(k)) / 9525 for k in ("cx", "cy")])
        sizes = []
        for i, (part, name) in enumerate(zip(slides, names), 1):
            subject = m.view(m.resolve(m.read(z, part), name))
            m.require("box" in subject, f"slide {i}: give {name} explicit dimensions")
            sizes.append(dimensions(subject["box"][2:]))
        return sizes, canvas


def frame(x, y, long_edge, angle, size):
    w, h = dimensions(size)
    scale = long_edge / max(w, h)
    w, h = w * scale, h * scale
    return {"box": [x - w / 2, y - h / 2, w, h], "angle": angle}


def envelope(sizes):
    # Every normalized rectangle fits inside this one. Check it once per path.
    return tuple(max(pair[i] / max(pair) for pair in sizes) for i in (0, 1))


def gap(a, b):
    """Largest separating-axis gap for two (cx, cy, width, height, radians) tuples."""
    dx, dy = a[0] - b[0], a[1] - b[1]
    c = abs(math.cos(a[4] - b[4]))
    s = abs(math.sin(a[4] - b[4]))

    def separation(p, q):
        u, v = math.cos(p[4]), math.sin(p[4])
        return max(
            abs(dx * u + dy * v) - (p[2] + q[2] * c + q[3] * s) / 2,
            abs(dx * v - dy * u) - (p[3] + q[3] * c + q[2] * s) / 2,
        )

    return max(separation(a, b), separation(b, a))


def circle(x, y, height, offset, bend, sign):
    """Put the two previews on the same side. Angle zero is the reading pose."""
    # A horizontal arm gives both previews the same angular pitch even when
    # the designer locates the reading position above or below the midline.
    r = (height / 2 + offset) / math.sin(math.radians(bend))
    pivot = (x - sign * r, y)
    return pivot, position(pivot, (x, y), bend)[0], (sign * bend, -sign * bend)


def position(pivot, focus, degrees):
    angle = math.radians(degrees)
    x, y = focus[0] - pivot[0], focus[1] - pivot[1]
    c, s = math.cos(angle), math.sin(angle)
    return pivot[0] + x * c - y * s, pivot[1] + x * s + y * c


def samples(stations, size, steps=120):
    def at(slot, progress):
        focus = stations["focus"]
        target = stations[slot]
        d = focus[2] + (target[2] - focus[2]) * progress
        angle = target[3] * progress
        x, y = position(stations["pivot"], focus, angle)
        return x, y, d * size[0], d * size[1], math.radians(angle)

    for i in range(steps + 1):
        t = i / steps
        yield at("exit", t), at("entry", 1 - t)


def clear(stations, size, lane, padding, steps):
    for pair in samples(stations, size, steps):
        if padding is not None and gap(*pair) < padding:
            return False
        for x, _, w, h, r in pair:
            radius = (w * abs(math.cos(r)) + h * abs(math.sin(r))) / 2
            if x - radius < lane[0] or x + radius > lane[1]:
                return False
    return True


def preview_limit(sizes, angles):
    # Offset the center by at most 70% of the smallest rotated half-height.
    # A wide and a thin subject may share a large envelope but expose very different edges.
    return 0.35 * min(
        (w * abs(math.sin(r)) + h * abs(math.cos(r))) / max(w, h)
        for r in map(math.radians, angles)
        for w, h in sizes
    )


def visual_scales(hulls, ink):
    """Match centered, isolated artwork by visible long edge, within the frame cap."""
    import cv2 as cv
    import numpy as np

    edges = {}
    for i, hull in enumerate(hulls):
        if not ink or not ink[i] or ink[i].get("empty"):
            continue  # Custom frames and explicit outlines keep their sizing.
        lo, hi = hull.min(axis=0), hull.max(axis=0)
        edge = max(hi - lo)
        area = cv.contourArea(hull.astype("float32"))
        box = np.prod(hi - lo)
        # Ignore small or off-center marks, slivers and rectangular covers.
        if (
            edge >= 0.60
            and max(abs((hi + lo) / 2)) <= 0.10
            and 0.25 * box < area < 0.90 * box
        ):
            edges[i] = edge
    target = min(edges.values(), default=1.0)
    return [float(target / edges[i]) if i in edges else 1.0 for i in range(len(hulls))]


def fit_outlines(sizes, profiles, padding, lane, height, ink=None):
    """Project measured silhouettes on a separating axis through the whole handoff.

    Sample the actual rotating radii of both objects. Bound the projected
    reach of each adjacent pair, scaling only the affected subjects as needed.
    """
    import cv2 as cv
    import numpy as np

    hulls = []
    for (w, h), data in zip(sizes, profiles):
        if data:
            points = (
                np.array(data["points"], dtype="float32")
                / np.array(data["size"], dtype="float32")
                - 0.5
            )
            hulls.append(
                cv.convexHull(points).reshape(-1, 2) * [w / max(w, h), h / max(w, h)]
            )
        else:
            hulls.append(
                np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]])
                * [w / max(w, h) / 2, h / max(w, h) / 2]
            )

    # Opaque pictures have two boundaries. Their backgrounds may meet, but
    # neither picture's rectangular backing may cover the other subject.
    frames = [
        np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]]) * [w, h] / (2 * max(w, h))
        if data and data.get("opaque") else hull
        for (w, h), data, hull in zip(sizes, profiles, hulls)
    ]
    # Scale both boundaries before testing the sweep. Never enlarge a frame
    # after the collision, reading lane or edge checks have run.
    weights = visual_scales(hulls, ink)
    hulls = [hull * weight for hull, weight in zip(hulls, weights)]
    frames = [frame * weight for frame, weight in zip(frames, weights)]
    matte = any(d and d.get("opaque") for d in profiles)
    t = np.linspace(0, 1, 121)

    def fit(stations):
        x, y, big, _ = stations["focus"]
        ix, iy, small, ra = stations["entry"]
        ox, oy, _, rb = stations["exit"]
        cx, cy = stations["pivot"]

        def centers(radians):
            c, s = np.cos(radians), np.sin(radians)
            return cx + (x - cx) * c - (y - cy) * s, cy + (x - cx) * s + (y - cy) * c

        incoming = centers(math.radians(ra) * (1 - t))
        outgoing = centers(math.radians(rb) * t)
        dx, dy = (a - b for a, b in zip(incoming, outgoing))
        distance = np.hypot(dx, dy)
        theta = np.arctan2(dy, dx)

        def extent(angle, items):
            v = np.stack((np.cos(angle), np.sin(angle)))
            return np.array([(p @ v).max(axis=0) for p in items])

        old = extent(theta - np.radians(rb) * t, hulls[:-1]) * (
            big * (1 - t) + small * t
        )
        new = extent(theta + math.pi - np.radians(ra) * (1 - t), hulls[1:]) * (
            small * (1 - t) + big * t
        )
        # Stay conservative for artwork that lies entirely on one side of its frame.
        reach = np.maximum(old, 0) + np.maximum(new, 0)
        if matte:
            old_box = extent(theta - np.radians(rb) * t, frames[:-1]) * big
            new_box = extent(theta + math.pi - np.radians(ra) * (1 - t), frames[1:]) * big
            reach = np.maximum(reach, np.maximum(old_box + new, old + new_box))
        pairs = np.minimum(
            1, ((distance - padding) / np.maximum(reach, 0.00001)).min(axis=1)
        )
        scales = np.minimum(np.r_[1, pairs], np.r_[pairs, 1])
        if min(scales) < 0.78:
            return None
        # Enforce the reading margin on projected edges rather than empty corners.
        for center, angle, progress in ((incoming[0], ra, 1 - t), (outgoing[0], rb, t)):
            radians = math.radians(angle) * progress
            length = (big + (small - big) * progress) * scales[:, None]
            if np.any(center + extent(-radians, frames) * length > lane[1]) or np.any(
                center - extent(math.pi - radians, frames) * length < lane[0]
            ):
                return None
        for hull, scale in zip(hulls, scales):
            for center, angle, edge in ((iy, ra, height), (oy, rb, 0)):
                r = math.radians(angle)
                vertical = hull @ [math.sin(r), math.cos(r)] * small * scale
                visible = (
                    edge - center - vertical.min()
                    if edge == height
                    else center + vertical.max() - edge
                )
                if visible < 0.18 * np.ptp(vertical):
                    return None
        return scales.tolist()

    return fit, weights


def edges_clear(stations, factors, sizes, width, height, ink=None):
    """Check rotated corners at both the visible and fully hidden stops."""
    screen = (width / 2, height / 2, width, height, 0)
    focus = stations["focus"]
    for slot in ("entry", "exit"):
        delta = 1 if slot == "entry" else -1
        for step in (1, 2):
            angle = step * stations[slot][3]
            center = position(stations["pivot"], focus, angle)
            for j, (w, h) in enumerate(sizes):
                if not 0 <= j - delta * step < len(sizes):
                    continue  # this subject never reaches this stop
                scale = focus[2] * factors[j] / max(w, h)
                box = (*center, w * scale, h * scale, math.radians(angle))
                separation = gap(box, screen)
                if step == 1 and separation >= -min(width, height) * 0.012:
                    return False
                if step == 1 and ink and ink[j]:
                    import outline

                    pose = (*center, w * scale, h * scale, angle)
                    if outline.exposure(ink[j], pose, (width, height)) < 0.06:
                        return False
                if step == 2 and separation <= 0.01:
                    return False
    return True


def arrange(
    sizes, canvas, focus, sample, mirror=False, lane=None, spacing=None,
    profiles=None, ink=None, *, normalize=True,
):
    """Fit a legible main subject, with visibly staged incoming and exiting copies."""
    width, height = dimensions(canvas)
    x, y, side = map(m.scalar, focus)
    m.require(
        0 < x < width and 0 < y < height and side > 0, "place the focus on the slide"
    )
    if lane is None:
        lane = (0, width)
    lo, hi = map(m.scalar, lane)
    m.require(
        0 <= lo < x < hi <= width, "--lane must contain the focus and fit the slide"
    )
    padding = min(width, height) * 0.012 if spacing is None else m.scalar(spacing)
    m.require(padding >= 0, "--gap must be nonnegative")
    size = envelope(sizes)
    limit = min(
        side, 2 * min(x - lo, hi - x) / size[0], 2 * min(y, height - y) / size[1]
    )
    sign = -1 if mirror else 1
    # Clipping at a physical canvas edge is intentional. Never enter the reading lane.
    lane = (
        -math.inf if lo == 0 and sign == 1 else lo,
        math.inf if hi == width and sign == -1 else hi,
    )
    turn_goal = abs(sample["exit"][3] - sample["focus"][3])
    # Score the entire handoff. A slightly smaller main object can leave
    # substantially more of its successor visible without reducing the turn.
    fit, weights = None, [1.0] * len(sizes)
    if profiles and any(profiles):
        fit, weights = fit_outlines(
            sizes, profiles, padding, lane, height, ink if normalize else None
        )
    best = None
    best_score = -1
    choices = []
    for shrink in (
        1,
        0.97,
        0.94,
        0.9,
        0.86,
        0.82,
        0.78,
        0.74,
        0.70,
        0.66,
        0.62,
        0.58,
        0.54,
        0.50,
        0.44,
        0.38,
    ):
        if limit * shrink < min(width, height) * 0.12:
            continue
        for turn in (78, 72, 68, 64, 60, 58, 54, 50, 46, 42, 38, 34, 30, 26):
            for peek in (0.32, 0.28, 0.24, 0.20, 0.16, 0.12, 0.08):
                score = (
                    shrink
                    + 0.30 * min(turn, turn_goal) / turn_goal
                    - 0.55 * abs(peek - 0.26)
                )
                choices.append((score, shrink, turn, peek))
    for score, shrink, turn, peek in sorted(choices, reverse=True):
        if best_score >= score:
            break
        length = limit * shrink
        slack = length * preview_limit(sizes, (turn, -turn)) - abs(y - height / 2)
        if slack < 0:
            continue
        offset = min(length * peek, slack)
        pivot, sx, (r_in, r_out) = circle(x, y, height, offset, turn, sign)
        if not (lo + length * 0.025 < sx < hi - length * 0.025):
            continue
        stations = {
            "pivot": pivot,
            "focus": (x, y, length, 0),
            "entry": (sx, y + height / 2 + offset, length, r_in),
            "exit": (sx, y - height / 2 - offset, length, r_out),
        }
        margin = None if fit else padding
        if not fit and not clear(stations, size, lane, margin, 12):
            continue
        scales = fit(stations) if fit else weights
        if not scales or min(scales) < 0.78:
            continue
        factors = [s * w for s, w in zip(scales, weights)]
        if min(factors) * length < min(width, height) * 0.12:
            continue
        if not edges_clear(stations, factors, sizes, width, height, ink):
            continue
        value = score * (0.25 * min(scales) + 0.75 * sum(scales) / len(scales))
        if value <= best_score or (
            not fit and not clear(stations, size, lane, margin, 120)
        ):
            continue
        best_score = value
        best = dict(stations, scales=factors)
        if value >= score:
            break
    if best:
        return best
    if min(weights) < 1:
        # A tight layout may need the original framing to expose both previews.
        return arrange(
            sizes, canvas, focus, sample, mirror, (lo, hi), spacing, profiles, ink,
            normalize=False,
        )
    raise ValueError(
        "No clear carousel path in the available space. Move the focus away from an edge, widen the lane or change the composition."
    )
