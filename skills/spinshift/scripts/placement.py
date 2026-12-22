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
        if gap(*pair) < padding:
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


def arrange(sizes, canvas, focus, sample, mirror=False, lane=None, spacing=None):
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
    # Search for the largest legible starting size before reducing the angle.
    for shrink in (1, 0.95, 0.88, 0.8, 0.7, 0.6):
        length = limit * shrink
        if length < min(width, height) * 0.12:
            break
        for turn in (1, 0.82, 0.65):
            r_in = sample["entry"][3] * sign * turn
            r_out = sample["exit"][3] * sign * turn
            maximum_offset = preview_limit(sizes, (r_in, r_out))
            for ratio in (nominal, 0.36, 0.30, 0.255, 0.21):
                d = length * ratio
                # Keep both previews partially visible even on a tall canvas.
                for peek in (0.16, 0.24, 0.08):
                    offset = d * min(maximum_offset, peek)
                    for incoming, outgoing in (
                        (0.15, -0.45),
                        (0.28, -0.38),
                        (0.05, -0.55),
                        (0.38, -0.55),
                        (0.25, -0.2),
                        (0, -0.25),
                    ):
                        ix = max(lo + 0.06 * d, min(hi - 0.06 * d, x + sign * length * incoming))
                        ox = max(lo + 0.06 * d, min(hi - 0.06 * d, x + sign * length * outgoing))
                        stations = {
                            "focus": (x, y, length, 0),
                            "entry": (ix, height + offset, d, r_in),
                            "exit": (ox, -offset, d, r_out),
                        }
                        if clear(stations, size, lane, padding, 12) and clear(
                            stations, size, lane, padding, 120
                        ):
                            return stations
    raise ValueError(
        "No clear carousel path in the available space. Move the focus away from an edge, widen the lane or change the composition."
    )
