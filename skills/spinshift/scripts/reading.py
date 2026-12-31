"""Stage changing slide text for object Morph, independently of the rotating art."""

import math
import zipfile
from collections import Counter

import motion as m
import orbit
import text_layout

A, P = m.A, m.P
PREFIX = "!!SpinShift text "


def content(node):
    shape = node.getparent().getparent()
    # PowerPoint can split the same words into different runs on each slide.
    lines = (
        "".join(
            "\n" if t.tag == A + "br" else t.text or ""
            for t in p.iter(A + "t", A + "br")
        )
        for p in shape.iter(A + "p")
    )
    return tuple(line for line in lines if line.strip())


def labels(page, subjects):
    """Leave the artwork, automatic page fields and non-text objects alone."""
    for n in m.nodes(page):
        if (
            m.kind(n) not in ("sp", "grpSp")
            or n.get("name") in subjects
            or orbit.parts(n)
        ):
            continue
        ph = n.getparent().find(P + "nvPr/" + P + "ph")
        if ph is not None and ph.get("type") in ("sldNum", "dt"):
            continue
        readable = n.get("hidden", "0").lower() not in ("1", "true", "on") and content(
            n
        )
        if n.get("name", "").startswith(PREFIX):
            m.require(readable, "hidden or empty caption " + n.get("name"))
        if readable:
            yield n


def bounds(node, z=None, part=None):
    box = m.view(node).get("box")
    if box is None and z is not None:
        box = text_layout.inherited_box(z, part, node)
    m.require(
        box and min(box[2:]) > 0,
        "resolve the reading layout for " + node.get("name", ""),
    )
    x, y, w, h = box
    return x, y, x + w, y + h


def visible(rect, canvas):
    x, y, r, b = rect
    return x < canvas[0] and y < canvas[1] and r > 0 and b > 0


def inside(rect, canvas):
    """A reading stop must fit, allowing only conversion rounding at the edges."""
    x, y, r, b = rect
    return min(x, y, canvas[0] - r, canvas[1] - b) >= -0.01


def shifts(rects, canvas, focus):
    """Keep both text blocks in the reading lane. Reserve clearance at mid-turn.

    On a side layout the outgoing block clears the horizontal span before
    the new block reaches it vertically. Transpose for a top/bottom layout.
    Use the same corridor for related slides, regardless of their line count.
    """
    w, h = canvas
    x, y, r, b = [op(col) for op, col in zip((min, min, max, max), zip(*rects))]
    pad = 0.025 * min(w, h)
    cx, cy = (x + r) / 2, (y + b) / 2

    def outside(lo, hi, span, positive):
        distance = max(span - lo if positive else hi, 2.1 * (hi - lo)) + pad
        return distance if positive else -distance

    if x >= focus[0] or r <= focus[0]:
        return (0, outside(y, b, h, cy > h / 2)), (outside(x, r, w, cx > focus[0]), 0)
    if y >= focus[1] or b <= focus[1]:
        return (outside(x, r, w, cx > w / 2), 0), (0, outside(y, b, h, cy > focus[1]))
    # A wide mixed layout uses a parallel push with no transverse crossing.
    return (0, h + pad), (0, -h - pad)


def clear_entry(entry, rect, fixed, canvas):
    """Enter from the opposite edge if a fixed caption divides the reading area."""
    axis = 0 if entry[0] else 1
    across = 1 - axis
    before = after = False
    for box in fixed:
        if box[across + 2] <= rect[across] or box[across] >= rect[across + 2]:
            continue
        before |= box[axis + 2] <= rect[axis]
        after |= box[axis] >= rect[axis + 2]
    if before and after:
        raise ValueError("fixed labels obstruct both entry edges. Pre-pair the text.")
    if (before and entry[axis] < 0) or (after and entry[axis] > 0):
        step = max(abs(entry[axis]), canvas[axis]) * (1 if before else -1)
        return (step, 0) if axis == 0 else (0, step)
    return entry


def standalone(z, part, page, n):
    m.require(m.kind(n) == "sp", "supply matched copies for custom text groups")
    obj = n.getparent().getparent()
    m.require(
        not any(
            key.startswith("{" + m.NS["r"] + "}")
            for el in obj.iter()
            for key in el.attrib
        ),
        "preserve linked captions as pre-paired objects",
    )
    m.require(
        not any(
            el.get("spid") == n.get("id")
            or (el.tag in (A + "stCxn", A + "endCxn") and el.get("id") == n.get("id"))
            for el in page.iter()
        ),
        "preserve timed or connected captions as pre-paired objects",
    )
    text_layout.materialize(z, part, n)
    m.require(m.view(n).get("angle") == 0, "pre-pair rotated captions")
    return bounds(n)


def plan(deck, result, cfg, canvas, focus):
    """Plan names and translations only. Text and formatting stay in the PPTX."""
    with zipfile.ZipFile(deck) as z:
        files = m.order(z)
        pages = [m.read(z, part) for part in files]
        exclude = set(cfg["subjects"])
        rows = [list(labels(page, exclude)) for page in pages]
        # Native !! captions may already have both stops. Preserve them.
        manual = {
            (n.get("name"), content(n))
            for row in rows
            for n in row
            if n.get("name", "").startswith("!!")
            and "box" in m.view(n)
            and not visible(bounds(n), canvas)
        }
        keys = [Counter((n.get("name"), content(n)) for n in row) for row in rows]
        # Equal repeated credits are fixed too, provided their count is stable.
        shared = {
            key
            for key, count in keys[0].items()
            if all(ks[key] == count for ks in keys[1:])
        }
        fixed = set()
        tracked = []
        rects = []
        previous = {}
        for i, row in enumerate(rows):
            current = {}
            for n in row:
                key = n.get("name"), content(n)
                if key in manual:
                    continue
                if key in shared:
                    fixed.add(bounds(n, z, files[i]))
                    continue
                rect = standalone(z, files[i], pages[i], n)
                m.require(
                    inside(rect, canvas),
                    "keep the reading position inside the slide or pre-pair off-slide text",
                )
                rects.append(rect)
                name = previous.get(key) if keys[i][key] == 1 else None
                if name is None:
                    name = PREFIX + str(i + 1) + "." + n.get("id")
                current[key] = name
                tracked.append((i, name, n.get("id"), rect))
            previous = {k: v for k, v in current.items() if keys[i][k] == 1}
    if not tracked:
        return
    entry, exit_ = shifts(rects, canvas, focus)
    spans = {}
    for i, name, _, _ in tracked:
        spans.setdefault(name, [i, i])[1] = i
    for i, name, uid, (x, y, r, b) in tracked:
        start, stop = spans[name]
        # Store the expected visible span in the Morph identity. The delivery
        # check can verify stops even if both copies were left on the slide.
        name = name + "." + str(stop + 1)
        incoming = (
            clear_entry(entry, (x, y, r, b), fixed, canvas)
            if i == start and i
            else entry
        )
        for j, (dx, dy) in ((i, (0, 0)), (i - 1, incoming), (i + 1, exit_)):
            if not 0 <= j < len(files) or (i != j and start <= j <= stop):
                continue
            row = result[str(j + 1)]
            row.setdefault("reading", {})[name] = [i + 1, uid]
            row["poses"][name] = {"box": [x + dx, y + dy, r - x, b - y], "angle": 0}
    for i in range(1, len(files)):
        row = result[str(i + 1)]
        common = set(row.get("reading", {})).intersection(
            result[str(i)].get("reading", {})
        )
        row["expect"].extend(sorted(common))


def stage(z, files, plan, page, number):
    """Materialize only the relevant placeholders and adjacent, editable copies."""
    tree = page.find(P + "cSld/" + P + "spTree")
    uid = max(int(n.get("id")) for n in page.iter(P + "cNvPr")) + 1
    for name, (source, ref) in plan[str(number)]["reading"].items():
        m.require(
            type(source) is int
            and 1 <= source <= len(files)
            and abs(source - number) <= 1
            and name.startswith(PREFIX)
            and plan[str(source)]["reading"][name] == [source, ref],
            "invalid caption source",
        )
        part = files[source - 1]
        donor = page if source == number else m.read(z, part)
        n = m.resolve(donor, "#" + ref)
        m.require(content(n), "empty caption")
        standalone(z, part, donor, n)
        n.set("name", name)
        if source != number:
            n.set("id", str(uid))
            uid += 1
            obj = n.getparent().getparent()
            ext = tree.find(P + "extLst")
            tree.insert(tree.index(ext) if ext is not None else len(tree), obj)


def verify_stop(name, node, rect, canvas, slide):
    start, _, stop = map(int, name[len(PREFIX) :].split("."))
    at_rest = start <= slide <= stop
    m.require(
        1 <= start <= stop
        and start - 1 <= slide <= stop + 1
        and (inside(rect, canvas) if at_rest else not visible(rect, canvas)),
        f"slide {slide}: wrong text stop for {name}",
    )
    shape = node.getparent().getparent()
    m.require(
        text_layout.visible_text(shape),
        f"slide {slide}: fully transparent caption {name}",
    )
    return start, stop


def verify(z, files, subjects, canvas):
    """Re-read both directions, even when the author omitted the captions list."""
    previous = None
    stops = Counter()
    spans = {}
    counts = {"text_handoffs": 0, "text_entries": 0, "text_exits": 0}
    for i, part in enumerate(files):
        page = m.read(z, part)
        row = {}
        for n in labels(page, subjects):
            name = n.get("name", "")
            if name.startswith("!!") and m.transform(n) is None:
                text_layout.materialize(z, part, n)
            rect = bounds(n, z, part)
            if name.startswith(PREFIX):
                spans[name] = verify_stop(name, n, rect, canvas, i + 1)
                stops[name] += int(visible(rect, canvas))
            key = (name, content(n))
            row.setdefault(key, []).append((n, rect))
        if previous is not None:
            moved = False
            for side, src, dst in (
                ("exits", previous, row),
                ("entries", row, previous),
            ):
                for key, items in src.items():
                    on = [p for p in items if visible(p[1], canvas)]
                    other = dst.get(key, [])
                    if not on or len(on) == sum(visible(r, canvas) for _, r in other):
                        continue
                    name = key[0]
                    why = f"{i} -> {i + 1}: missing text motion ({side}) for {name!r}"
                    m.require(
                        name.startswith("!!") and len(items) == len(other) == 1,
                        why + ". Use plan --deck or pre-pair all changing text.",
                    )
                    a, b = on[0][0], other[0][0]
                    m.require(
                        m.kind(a) == m.kind(b) and not visible(other[0][1], canvas), why
                    )
                    x, y, w, h = m.view(a)["box"]
                    u, v, bw, bh = m.view(b)["box"]
                    m.require(math.hypot(u - x, v - y) >= min(canvas) * 0.05, why)
                    if name.startswith(PREFIX):
                        m.require(
                            (w, h) == (bw, bh)
                            and m.view(a)["angle"] == m.view(b)["angle"]
                            and m.fingerprint(
                                a.getparent().getparent().find(P + "txBody")
                            )
                            == m.fingerprint(
                                b.getparent().getparent().find(P + "txBody")
                            ),
                            why + " (formatting or size changed)",
                        )
                    counts["text_" + side] += 1
                    moved = True
            counts["text_handoffs"] += int(moved)
        previous = row
    for name, (first, last) in spans.items():
        m.require(stops[name] == last - first + 1, f"missing visible caption {name}")
    return counts
