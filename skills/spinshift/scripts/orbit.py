"""Encode an orbit as a native rotating group with a fixed pivot and a rigid child.

A changing box for the child makes PowerPoint crossfade two pictures. Only the
group's rotation changes. Its no-fill boundary holds the pivot during editing.
"""

import math

import motion as m

P, A, X = m.P, m.A, m.X
BOUND = "SpinShift pivot"


def rotate(x, y, degrees):
    a = math.radians(degrees)
    c, s = math.cos(a), math.sin(a)
    return x * c - y * s, x * s + y * c


def parts(node):
    if m.kind(node) != "grpSp":
        return None
    group = node.getparent().getparent()
    children = group.findall("*/*/" + P + "cNvPr")
    if len(children) == 2 and children[0].get("name") == BOUND:
        return children
    return None


def body(node):
    pair = parts(node)
    return pair[1] if pair else node


def read(node):
    """Recover the actual geometry from the native transforms, never the plan."""
    pair = parts(node)
    m.require(pair, "missing native circular orbit for " + node.get("name", ""))
    guard, child = pair
    group = m.transform(node)
    m.require(group is not None, "missing orbit transform")
    for n in (node, child, guard):
        m.require(n.get("hidden", "0") in ("0", "false"), "hidden orbit component")
        xf = m.transform(n)
        m.require(
            xf is not None
            and all(xf.get(k, "0") in ("0", "false") for k in ("flipH", "flipV")),
            "flipped or missing orbit transform",
        )

    def coords(parent, tag, keys):
        item = parent.find(A + tag)
        m.require(item is not None, "missing orbit " + tag)
        return tuple(int(item.get(k)) for k in keys)

    size = coords(group, "ext", ("cx", "cy"))
    m.require(
        min(size) > 0
        and size == coords(group, "chExt", ("cx", "cy"))
        and coords(group, "chOff", ("x", "y")) == (0, 0),
        "scaled or shifted orbit group",
    )
    m.require(
        coords(m.transform(guard), "off", ("x", "y")) == (0, 0)
        and coords(m.transform(guard), "ext", ("cx", "cy")) == size
        and guard.getparent().getparent().find(P + "spPr/" + A + "noFill") is not None,
        "damaged pivot boundary",
    )
    off = coords(group, "off", ("x", "y"))
    pivot = tuple((o + s / 2) / 9525 for o, s in zip(off, size))
    local = m.view(child)
    m.require(
        local.get("angle") == 0 and "box" in local, "orbit artwork must stay rigid"
    )
    x, y, w, h = local["box"]
    r = (x + w / 2 - size[0] / 19050, y + h / 2 - size[1] / 19050)
    angle = int(group.get("rot", "0")) / 60000
    dx, dy = rotate(*r, angle)
    return (pivot[0] + dx, pivot[1] + dy, w, h, angle), pivot, r, size


def wrap(page, node, pivot, diameter):
    name = node.get("name")
    m.require(not parts(node), "already on an orbit, use the unwrapped base")
    m.require(
        m.kind(node) in ("pic", "sp", "grpSp"),
        "use a picture, shape or group on the orbit",
    )
    m.require(
        not any(el.get("spid") == node.get("id") for el in page.iter()),
        "orbit target has separate timing",
    )
    x, y, w, h = m.view(node)["box"]
    angle = m.view(node)["angle"]
    cx, cy = pivot
    dx, dy = rotate(x + w / 2 - cx, y + h / 2 - cy, -angle)
    half = round(diameter * 9525 / 2)
    side = str(half * 2)
    origin = half / 9525
    m.require(
        abs(dx) + w / 2 < origin and abs(dy) + h / 2 < origin,
        "artwork outside orbit boundary",
    )
    obj = node.getparent().getparent()
    idx = max(int(i.get("id")) for i in m.allnodes(page)) + 1
    group = X.Element(P + "grpSp", nsmap={"p": P[1:-1], "a": A[1:-1]})
    nv = X.SubElement(group, P + "nvGrpSpPr")
    X.SubElement(nv, P + "cNvPr", id=str(idx), name=name)
    X.SubElement(nv, P + "cNvGrpSpPr")
    X.SubElement(nv, P + "nvPr")
    xf = X.SubElement(
        X.SubElement(group, P + "grpSpPr"), A + "xfrm", rot=str(round(angle * 60000))
    )
    X.SubElement(
        xf, A + "off", x=str(round(cx * 9525) - half), y=str(round(cy * 9525) - half)
    )
    X.SubElement(xf, A + "ext", cx=side, cy=side)
    X.SubElement(xf, A + "chOff", x="0", y="0")
    X.SubElement(xf, A + "chExt", cx=side, cy=side)
    guard = X.SubElement(group, P + "sp")
    nv = X.SubElement(guard, P + "nvSpPr")
    X.SubElement(nv, P + "cNvPr", id=str(idx + 1), name=BOUND)
    X.SubElement(nv, P + "cNvSpPr")
    X.SubElement(nv, P + "nvPr")
    sp = X.SubElement(guard, P + "spPr")
    xf = X.SubElement(sp, A + "xfrm")
    X.SubElement(xf, A + "off", x="0", y="0")
    X.SubElement(xf, A + "ext", cx=side, cy=side)
    X.SubElement(X.SubElement(sp, A + "prstGeom", prst="rect"), A + "avLst")
    X.SubElement(sp, A + "noFill")
    X.SubElement(X.SubElement(sp, A + "ln"), A + "noFill")
    obj.getparent().replace(obj, group)
    group.append(obj)
    node.set("name", "Artwork " + name.removeprefix("!!"))
    m.props(
        node,
        {"box": [origin + dx - w / 2, origin + dy - h / 2, w, h], "angle": 0},
        True,
    )


def apply(page, plan, write):
    spec = plan["orbit"]
    m.keys(spec, "pivot diameter subjects sources edges")
    names = spec["subjects"]
    pivot = tuple(map(m.scalar, spec["pivot"]))
    diameter = m.scalar(spec["diameter"])
    m.require(
        len(pivot) == 2
        and diameter > 0
        and isinstance(names, list)
        and len(set(names)) == len(names),
        "invalid orbit",
    )
    for name in names:
        node = m.resolve(page, name)
        if write:
            wrap(page, node, pivot, diameter)
        actual, center, _, _ = read(m.resolve(page, name))
        pose = spec.get("edges", {}).get(name) or plan["poses"][name]
        x, y, w, h = pose["box"]
        target = (x + w / 2, y + h / 2, w, h, pose["angle"])
        m.require(
            math.dist(target, actual) < 0.003 and math.dist(pivot, center) < 0.001,
            "orbit pose mismatch " + name,
        )


def check(page, name, reference, label):
    pose, pivot, vector, size = read(m.resolve(page, name))
    expected = reference.setdefault("pivot", pivot)
    v = reference.setdefault("arm", vector)
    m.require(
        math.dist(expected, pivot) < 0.01 and math.dist(vector, v) < 0.01,
        "orbit pivot or radius changed",
    )
    m.require(reference.setdefault("extent", size) == size, "rescaled orbit boundary")
    m.require(math.hypot(*vector) > 0, "empty orbit radius")
    delta = (pose[4] + 180) % 360 - 180
    if label == "focus":
        m.require(abs(delta) < 0.01, "orbit did not settle at focus")
    else:
        m.require(25 <= abs(delta) <= 105, "orbit too shallow or overshot focus")
        m.require(
            abs(vector[0]) > 0 and ((label == "entry") == (vector[0] * delta > 0)),
            "wrong direction around orbit",
        )
        dx, dy = rotate(*vector, delta)
        m.require(
            (dx - vector[0]) * vector[0] < 0
            and (dy - vector[1]) * (1 if label == "entry" else -1) > 0,
            "previews must bend to the same side of focus",
        )
    return pose


def verify_span(z, files, cast, *, metrics=None):
    """Validate the saved motion geometry of a whole deck or an approved span."""
    slides = len(files)
    reference = {}
    for i, part in enumerate(files):
        page = m.read(z, part)
        for j in range(max(0, i - 1), min(slides, i + 2)):
            name = cast[j]
            current = check(
                page,
                name,
                reference,
                "focus" if j == i else "entry" if j > i else "exit",
            )
            original = reference.setdefault(j, current)
            m.require(
                math.dist(current[2:4], original[2:4]) < 0.01,
                "changing artwork size can cause a crossfade",
            )
    import continuity

    crossings = continuity.verify(z, files, cast)
    if metrics is not None:
        metrics["edge_moves"] = crossings
    return math.hypot(*reference["arm"])
