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
        m.require(len(names) == len(slides), "supply one subject for each slide of the base deck")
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


def samples(stations, size, steps=120):
    def between(p, q, t):
        x, y, d, angle = (i + (j - i) * t for i, j in zip(p, q))
        return x, y, d * size[0], d * size[1], math.radians(angle)

    for i in range(steps + 1):
        t = i / steps
        yield (
            between(stations["focus"], stations["exit"], t),
            between(stations["entry"], stations["focus"], t),
        )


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


def fit_outlines(sizes, profiles, padding, lane):
    """Project measured silhouettes on a separating axis through the whole handoff.

    For each candidate the center separation changes linearly. Bound the projected
    reach of each adjacent pair, scaling only the affected subjects as needed.
    """
    import cv2 as cv
    import numpy as np

    hulls = []
    for (w, h), data in zip(sizes, profiles):
        if data:
            points = (
                np.array(data["points"], dtype="float32") / np.array(data["size"], dtype="float32")
                - 0.5
            )
            hulls.append(cv.convexHull(points).reshape(-1, 2) * [w / max(w, h), h / max(w, h)])
        else:
            hulls.append(
                np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]])
                * [w / max(w, h) / 2, h / max(w, h) / 2]
            )

    t = np.linspace(0, 1, 121)

    def fit(stations):
        x, y, big, _ = stations["focus"]
        ix, iy, small, ra = stations["entry"]
        ox, oy, _, rb = stations["exit"]
        dx = (ix - x) * (1 - t) + (x - ox) * t
        dy = (iy - y) * (1 - t) + (y - oy) * t
        distance = np.hypot(dx, dy)
        theta = np.arctan2(dy, dx)

        def extent(angle, items):
            v = np.stack((np.cos(angle), np.sin(angle)))
            return np.array([(p @ v).max(axis=0) for p in items])

        old = extent(theta - np.radians(rb) * t, hulls[:-1]) * (big * (1 - t) + small * t)
        new = extent(theta + math.pi - np.radians(ra) * (1 - t), hulls[1:]) * (
            small * (1 - t) + big * t
        )
        # Stay conservative for artwork that lies entirely on one side of its frame.
        reach = np.maximum(old, 0) + np.maximum(new, 0)
        pairs = np.minimum(1, ((distance - padding) / np.maximum(reach, 0.00001)).min(axis=1))
        scales = np.minimum(np.r_[1, pairs], np.r_[pairs, 1])
        if min(scales) < 0.78:
            return None
        # Enforce the reading margin on projected edges rather than empty corners.
        for origin, angle, progress in ((ix, ra, 1 - t), (ox, rb, t)):
            radians = math.radians(angle) * progress
            center = x + (origin - x) * progress
            length = (big + (small - big) * progress) * scales[:, None]
            if np.any(center + extent(-radians, hulls) * length > lane[1]) or np.any(
                center - extent(math.pi - radians, hulls) * length < lane[0]
            ):
                return None
        for hull, scale in zip(hulls, scales):
            for center, angle, edge in ((iy, ra, iy + oy), (oy, rb, 0)):
                r = math.radians(angle)
                vertical = hull @ [math.sin(r), math.cos(r)] * small * scale
                visible = (
                    edge - center - vertical.min()
                    if center > edge
                    else center + vertical.max() - edge
                )
                if visible < 0.18 * np.ptp(vertical):
                    return None
        return scales.tolist()

    return fit


def arrange(sizes, canvas, focus, sample, mirror=False, lane=None, spacing=None, profiles=None):
    """Fit a legible main subject, with visibly staged incoming and exiting copies."""
    width, height = dimensions(canvas)
    x, y, side = map(m.scalar, focus)
    m.require(0 < x < width and 0 < y < height and side > 0, "place the focus on the slide")
    if lane is None:
        lane = (0, width)
    lo, hi = map(m.scalar, lane)
    m.require(0 <= lo < x < hi <= width, "--lane must contain the focus and fit the slide")
    padding = min(width, height) * 0.012 if spacing is None else m.scalar(spacing)
    m.require(padding >= 0, "--gap must be nonnegative")
    size = envelope(sizes)
    limit = min(side, 2 * min(x - lo, hi - x) / size[0], 2 * min(y, height - y) / size[1])
    sign = -1 if mirror else 1
    nominal = sample["entry"][2] / sample["focus"][2]
    # Score the entire handoff. A slightly smaller main object can leave
    # substantially more of its successor visible without reducing the turn.
    fit = fit_outlines(sizes, profiles, padding, lane) if profiles and any(profiles) else None
    best = None
    best_score = -1
    choices = []
    for shrink in (1, 0.96, 0.92, 0.88, 0.84, 0.8, 0.72, 0.64, 0.56):
        if limit * shrink < min(width, height) * 0.12:
            continue
        for turn in (1, 0.85, 0.70):
            for ratio in (nominal, 0.4, 0.35, 0.30, 0.25):
                for peek in (0.08, 0.03, 0.14, 0.2):
                    # Protect previews below two thirds of the reference scale,
                    # while allowing extra room for a long edge or very slim lane.
                    score = (
                        shrink * (1 + 0.49 * ratio / nominal * (1 - peek))
                        + 0.32 * turn
                        - max(0, nominal * 2 / 3 - ratio)
                    )
                    choices.append((score, shrink, turn, ratio, peek))
    for score, shrink, turn, ratio, peek in sorted(choices, reverse=True):
        if best_score >= score:
            break
        length = limit * shrink
        d = length * ratio
        r_in = sample["entry"][3] * sign * turn
        r_out = sample["exit"][3] * sign * turn
        offset = d * min(preview_limit(sizes, (r_in, r_out)), peek)
        for incoming, outgoing in (
            (0.22, -0.30),
            (0.15, -0.45),
            (0.30, -0.32),
            (0.05, -0.55),
            (0.38, -0.55),
            (0.25, -0.2),
            (0, -0.25),
        ):
            ix = x + sign * length * incoming
            ox = x + sign * length * outgoing
            stations = {
                "focus": (x, y, length, 0),
                "entry": (ix, height + offset, d, r_in),
                "exit": (ox, -offset, d, r_out),
            }
            margin = None if fit else padding
            if not fit and not clear(stations, size, lane, margin, 12):
                continue
            factors = fit(stations) if fit else [1.0] * len(sizes)
            if (
                not factors
                or min(factors) < 0.78
                or min(factors) * length < min(width, height) * 0.12
            ):
                continue
            value = score * (0.25 * min(factors) + 0.75 * sum(factors) / len(factors))
            if value <= best_score or (not fit and not clear(stations, size, lane, margin, 120)):
                continue
            best_score = value
            best = dict(stations, scales=factors)
            if value >= score:
                break
    if best:
        return best
    raise ValueError(
        "No clear carousel path in the available space. Move the focus away from an edge, widen the lane or change the composition."
    )
