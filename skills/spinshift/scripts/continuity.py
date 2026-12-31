"""Stage a rolling window of artwork and check the saved native Morph pairs."""

import copy
import hashlib
import math
import posixpath
from typing import NamedTuple
from urllib.parse import unquote

import motion as m
import orbit
import placement

P, A, X = m.P, m.A, m.X
R = "{" + m.NS["r"] + "}"
REL = "http://schemas.openxmlformats.org/package/2006/relationships"


def relfile(part):
    folder, leaf = posixpath.split(part)
    return posixpath.join(folder, "_rels", leaf + ".rels")


def media(z, part, key, rid):
    rel = next((r for r in m.read(z, relfile(part)) if r.get("Id") == rid), None)
    m.require(
        key == R + "embed"
        and rel is not None
        and rel.get("Type", "").endswith("/image")
        and rel.get("TargetMode", "Internal") == "Internal",
        "carousel artwork needs self-contained pictures without links or actions",
    )
    target = posixpath.join("/" + posixpath.dirname(part), unquote(rel.get("Target")))
    path = posixpath.normpath(target).lstrip("/")
    z.getinfo(path)
    return rel, path


class Overlay:
    """Let outline extraction read the new image references before saving."""

    def __init__(self, archive, changes):
        self.archive, self.changes = archive, changes

    def read(self, part):
        return self.changes[part] if part in self.changes else self.archive.read(part)


def stage(z, files, plan, page, number, changed):
    """Fill only absent copies. Existing objects stay available for fidelity checks."""
    spec = plan[str(number)]["orbit"]
    part = files[number - 1]
    existing = [n for n in m.nodes(page) if n.get("name") in spec["subjects"]]
    m.require(existing, "provide the main object on its own slide")
    first = existing[0].getparent().getparent()
    names = {n.get("name") for n in existing}
    uid = max(int(n.get("id")) for n in page.iter(P + "cNvPr")) + 1
    dest = relfile(part)
    rels = None
    for name, source in spec["sources"].items():
        if name in names:
            continue
        m.require(
            type(source) is int and 1 <= source <= len(files), "invalid artwork source"
        )
        donor = plan[str(source)]
        m.require(
            name in spec["subjects"]
            and name in donor["orbit"]["subjects"]
            and name not in donor["orbit"].get("sources", {}),
            "copy from the slide with this subject in focus",
        )
        src = files[source - 1]
        base = m.read(z, src)
        m.name_objects(base, donor, True)
        node = m.resolve(base, name)
        m.require(
            m.kind(node) in ("pic", "sp", "grpSp"), "use pictures, shapes or groups"
        )
        obj = copy.deepcopy(node.getparent().getparent())
        for el in obj.iter():
            if el.tag == P + "cNvPr":
                el.set("id", str(uid))
                uid += 1
            m.require(
                el.tag not in (P + "ph", P + "cxnSp", P + "graphicFrame")
                and el.get("spid") is None,
                "use standalone artwork without placeholders, charts or connectors",
            )
            for key, rid in list(el.attrib.items()):
                if not key.startswith(R):
                    continue
                rel, _ = media(z, src, key, rid)
                m.require(
                    posixpath.dirname(src) == posixpath.dirname(part),
                    "different slide folders",
                )
                if rels is None:
                    rels = (
                        m.read(z, dest)
                        if dest in z.namelist()
                        else X.Element("{" + REL + "}Relationships", nsmap={None: REL})
                    )
                match = next(
                    (
                        r
                        for r in rels
                        if r.get("Type") == rel.get("Type")
                        and r.get("Target") == rel.get("Target")
                        and r.get("TargetMode", "Internal") == "Internal"
                    ),
                    None,
                )
                if match is None:
                    match = copy.deepcopy(rel)
                    new = "rIdSpinShift" + str(len(rels) + 1)
                    while any(r.get("Id") == new for r in rels):
                        new += "a"
                    match.set("Id", new)
                    rels.append(match)
                el.set(key, match.get("Id"))
        first.addprevious(obj)
    if rels is not None:
        changed[dest] = X.tostring(
            rels, encoding="UTF-8", xml_declaration=True, standalone=True
        )
    return Overlay(z, changed)


def appearance(z, part, node, digests):
    """Compare artwork, crop, opacity and group contents independently of local IDs."""
    child = orbit.body(node)
    obj = child.getparent().getparent()
    xf = m.transform(child)
    state = []
    for el in obj.iter():
        if el is xf or el.getparent() is xf:
            continue  # root geometry is checked in slide coordinates
        if el.tag == P + "cNvPr" or X.QName(el).localname == "creationId":
            continue
        attrs = dict(el.attrib)
        for key, rid in list(attrs.items()):
            if key.startswith(R):
                _, path = media(z, part, key, rid)
                if path not in digests:
                    digests[path] = hashlib.sha256(z.read(path)).digest()
                attrs[key] = digests[path]
        state.append(
            (el.tag, sorted(attrs.items()), el.text if el.tag == A + "t" else None)
        )
    return state


class State(NamedTuple):
    pose: tuple
    pivot: tuple
    arm: tuple
    size: tuple
    gap: float
    artwork: list


def picture_pose(fill, pose):
    """Check direct image opacity and locate the stretched pixels within the frame."""
    def fraction(value):
        return float(value[:-1]) / 100 if value.endswith("%") else int(value) / 100000

    blip = fill.find(A + "blip")
    m.require(blip is not None, "missing carousel picture")
    opacity = 1.0
    for effect in blip:
        if effect.tag in (A + "alphaModFix", A + "alphaRepl"):
            key = "amt" if effect.tag == A + "alphaModFix" else "a"
            amount = fraction(effect.get(key, "100000"))
            m.require(amount > 0, "fully transparent carousel picture")
            opacity = amount if key == "a" else min(1.0, opacity * amount)
    # Apply the same visibility floor as the alpha channel in outline.foreground.
    m.require(opacity >= 12 / 255, "nearly transparent carousel picture")
    rect = fill.find(A + "stretch/" + A + "fillRect")
    if rect is None:
        return pose
    # A negative inset cannot expose pixels beyond the original picture frame.
    left, top, right, bottom = (max(0, fraction(rect.get(k, "0"))) for k in "ltrb")
    m.require(left + right < 1 and top + bottom < 1, "empty picture fill rectangle")
    x, y, w, h, angle = pose
    dx, dy = orbit.rotate(w * (left - right) / 2, h * (top - bottom) / 2, angle)
    return x + dx, y + dy, w * (1 - left - right), h * (1 - top - bottom), angle


def snapshot(z, part, screen, digests, incoming):
    page = m.read(z, part)
    if incoming:
        transition = page.find(".//" + P + "transition")
        morph = transition.find(m.MORPH) if transition is not None else None
        m.require(
            morph is not None and morph.get("option") == "byObject",
            "continuous carousel needs Morph by object",
        )
        m.check_morph_branch(transition)
    timed = {
        e.get("spid")
        for t in page.iter(P + "timing")
        for e in t.iter()
        if e.get("spid")
    }
    result = {}
    for node in m.nodes(page):
        if not orbit.parts(node):
            continue
        name = node.get("name")
        m.require(
            name and name.startswith("!!") and name not in result,
            "ambiguous carousel name",
        )
        group = node.getparent().getparent()
        m.require(
            not any(
                n.get("id") in timed or n.get("hidden", "0") not in ("0", "false")
                for n in group.iter(P + "cNvPr")
            ),
            "hidden or separately animated artwork " + name,
        )
        pose, pivot, arm, size = orbit.read(node)
        bounds = pose
        child = orbit.body(node)
        if m.kind(child) == "pic":
            fill = child.getparent().getparent().find(P + "blipFill")
            m.require(fill is not None, "missing carousel picture fill")
            bounds = picture_pose(fill, pose)
        gap = placement.gap((*bounds[:4], math.radians(bounds[4])), screen)
        props = group.find(P + "grpSpPr")
        effects = [m.fingerprint(e) for e in props if e.tag != A + "xfrm"]
        result[name] = State(
            pose, pivot, arm, size, gap, effects + appearance(z, part, node, digests)
        )
    return result


def verify(z, files, cast):
    """Reconstruct every visible handoff without trusting the generation plan."""
    dims = m.read(z, "ppt/presentation.xml").find(P + "sldSz")
    w, h = (int(dims.get(k)) / 9525 for k in ("cx", "cy"))
    screen = (w / 2, h / 2, w, h, 0)
    digests = {}
    crossings = 0
    margin = min(w, h) * 0.012
    left = snapshot(z, files[0], screen, digests, False)
    for i in range(len(files) - 1):
        right = snapshot(z, files[i + 1], screen, digests, True)
        label = f"{files[i]} -> {files[i + 1]}: "
        wanted = set(cast[max(0, i - 1) : i + 3])
        # Also check previews that belong to slides beyond a partial edit.
        wanted.update(
            n for side in (left, right) for n, state in side.items() if state.gap <= 0
        )
        focus = left[cast[i]]
        pitch = None
        for name in sorted(wanted):
            m.require(
                name in left and name in right,
                label + "missing continuous Morph pair " + name,
            )
            a, b = left[name], right[name]
            m.require(
                math.dist(a.pivot, b.pivot) < 0.01
                and math.dist(a.pivot, focus.pivot) < 0.01
                and math.dist(a.arm, focus.arm) < 0.01
                and math.dist(a.arm, b.arm) < 0.01
                and math.dist(a.pose[2:4], b.pose[2:4]) < 0.01
                and a.size == b.size == focus.size,
                label + "edge geometry changed " + name,
            )
            m.require(
                a.artwork == b.artwork, label + "artwork or opacity changed " + name
            )
            angle = (b.pose[4] - a.pose[4] + 180) % 360 - 180
            if pitch is None:
                pitch = angle
            m.require(abs(angle - pitch) < 0.01, label + "unequal wheel step " + name)
        # Also enforce both previews on two-slide spans, which have no outer pair.
        m.require(
            left[cast[i + 1]].gap < -margin and right[cast[i]].gap < -margin,
            label + "off-stage or negligible carousel preview",
        )
        if i:
            previous = cast[i - 1]
            m.require(left[previous].gap < -margin, label + "missing upper preview")
            m.require(right[previous].gap > 0, label + "previous subject still on canvas")
            crossings += 1
        if i + 2 < len(cast):
            upcoming = cast[i + 2]
            m.require(left[upcoming].gap > 0, label + "next subject already on canvas")
            m.require(right[upcoming].gap < -margin, label + "missing lower preview")
            crossings += 1
        left = right
    return crossings
