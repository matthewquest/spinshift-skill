#!/usr/bin/env python3
"""Patch native PowerPoint transitions and local loops without reauthoring the deck."""

import argparse
import copy
import hashlib
import itertools
import json
import math
import posixpath
import shutil
import sys
import zipfile
from pathlib import Path
from urllib.parse import unquote

try:
    from lxml import etree as X
except (ImportError, OSError):
    sys.exit(
        "SpinShift needs lxml. Run scripts/doctor.py using your presentation environment or use another Python with lxml."
    )

NS = dict(
    p="http://schemas.openxmlformats.org/presentationml/2006/main",
    a="http://schemas.openxmlformats.org/drawingml/2006/main",
    r="http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    mc="http://schemas.openxmlformats.org/markup-compatibility/2006",
    p14="http://schemas.microsoft.com/office/powerpoint/2010/main",
    p159="http://schemas.microsoft.com/office/powerpoint/2015/09/main",
)
P = "{" + NS["p"] + "}"
A = "{" + NS["a"] + "}"
MC = "{" + NS["mc"] + "}"
DUR = "{" + NS["p14"] + "}dur"
MORPH = "{" + NS["p159"] + "}morph"


def require(test, msg):
    if not test:
        raise ValueError(msg)


def keys(d, allowed):
    require(
        isinstance(d, dict) and set(d) <= set(allowed.split()),
        f"expected keys from {allowed}, got {list(d)}",
    )


def scalar(x):
    require(type(x) in (float, int) and math.isfinite(x), f"expected number, got {x}")
    return x


def duration(x):
    require(type(x) is int and 0 < x <= 2147483647, "ms must be a positive integer")
    return str(x)


def add(parent, tag, **attrs):
    return X.SubElement(parent, P + tag, {k: str(v) for k, v in attrs.items()})


def read(z, name):
    root = X.fromstring(
        z.read(name), X.XMLParser(resolve_entities=False, no_network=True, remove_blank_text=False)
    )
    require(not root.getroottree().docinfo.doctype, "unsupported XML document type")
    return root


def order(z):
    require(
        "ppt/presentation.xml" in z.namelist(),
        "not a PowerPoint presentation. Use an unlocked .pptx copy.",
    )
    main = read(z, "ppt/presentation.xml")
    rel = read(z, "ppt/_rels/presentation.xml.rels")
    files = {
        i.get("Id"): posixpath.normpath(posixpath.join("/ppt", unquote(i.get("Target")))).lstrip(
            "/"
        )
        for i in rel
        if i.get("Type", "").endswith("/slide") and i.get("TargetMode") != "External"
    }
    pages = [
        files[e.get("{" + NS["r"] + "}id")] for e in main.findall(P + "sldIdLst/" + P + "sldId")
    ]
    require(
        pages and len(set(pages)) == len(pages), "invalid slide list or unsupported strict OOXML"
    )
    return pages


def nodes(page):
    return page.findall(".//" + P + "spTree/*/*/" + P + "cNvPr")


def allnodes(page):
    return [n for n in page.iter(P + "cNvPr") if n.getparent().getparent().tag != P + "spTree"]


def kind(n):
    return X.QName(n.getparent().getparent()).localname


def resolve(page, ref):
    require(type(ref) is str and ref, "empty object reference")
    matches = [
        n
        for n in nodes(page)
        if ("#" + n.get("id") if ref.startswith("#") else n.get("name")) == ref
    ]
    require(len(matches) == 1, f"expected one top-level object for {ref!r}, found {len(matches)}")
    return matches[0]


def transform(n):
    obj = n.getparent().getparent()
    return obj.find(P + "xfrm") if kind(n) == "graphicFrame" else obj.find("*/" + A + "xfrm")


def view(n):
    t = transform(n)
    v = {"id": n.get("id"), "name": n.get("name"), "type": kind(n)}
    if t is not None:
        a, b = t.find(A + "off"), t.find(A + "ext")
        if a is not None and b is not None:
            v["box"] = [
                round(int(o.get(k)) / 9525, 4)
                for o, k in [(a, "x"), (a, "y"), (b, "cx"), (b, "cy")]
            ]
        v["angle"] = round(int(t.get("rot", "0")) / 60000, 5)
    if kind(n) == "grpSp":
        v["members"] = [
            k.get("name") for k in n.getparent().getparent().findall("*/*/" + P + "cNvPr")
        ]
    return v


def props(n, d, write):
    keys(d, "box angle")
    t = transform(n)
    require(t is not None, "explicit geometry required for " + n.get("name"))
    pairs = []
    if "box" in d:
        box = d["box"]
        require(len(box) == 4 and min(box[2:]) > 0, "box is [x,y,width,height] in px")
        a, b = t.find(A + "off"), t.find(A + "ext")
        for (o, k), value in zip([(a, "x"), (a, "y"), (b, "cx"), (b, "cy")], box):
            require(o is not None, "missing geometry")
            pairs.append((o, k, round(scalar(value) * 9525)))
    if "angle" in d:
        angle = round(scalar(d["angle"]) * 60000)
        require(-2147483648 <= angle < 2147483648, "rotation out of range")
        pairs.append((t, "rot", angle))
    for o, k, v in pairs:
        if write:
            o.set(k, str(v))
        require(int(o.get(k, "0")) == v, "pose mismatch " + n.get("name"))


def transition(d):
    keys(d, "type ms auto_ms click")
    require(d["type"] in ("morph", "fade", "cut"), "unsupported transition")
    require(type(d.get("click", True)) is bool, "click must be boolean")
    ms = duration(d["ms"]) if d["type"] != "cut" else "0"
    a = {
        "advClick": str(int(d.get("click", True))),
        "spd": "slow" if int(ms) > 750 else "fast",
        DUR: ms,
    }
    if "auto_ms" in d:
        a["advTm"] = duration(d["auto_ms"])
    ns = {k: NS[k] for k in ("mc", "p", "p159", "p14")}
    if d["type"] == "morph":
        node = X.Element(MC + "AlternateContent", nsmap=ns)
        choice = X.SubElement(node, MC + "Choice", Requires="p159")
        X.SubElement(X.SubElement(choice, P + "transition", a), MORPH, option="byObject")
        add(X.SubElement(X.SubElement(node, MC + "Fallback"), P + "transition", a), "fade")
    else:
        node = X.Element(P + "transition", a, nsmap={"p": NS["p"], "p14": NS["p14"]})
        if d["type"] == "fade":
            add(node, "fade")
    return node


def timing(page, loops):
    root = X.Element(P + "timing", nsmap={"p": NS["p"]})
    ids = itertools.count(1)

    def tn(parent, **attrs):
        return add(parent, "cTn", id=next(ids), **attrs)

    tr = tn(add(add(root, "tnLst"), "par"), dur="indefinite", restart="never", nodeType="tmRoot")
    seq = add(add(tr, "childTnLst"), "seq", concurrent=1, nextAc="seek")
    main = tn(seq, dur="indefinite", nodeType="mainSeq")
    block = tn(add(add(main, "childTnLst"), "par"), fill="hold")
    cond = add(block, "stCondLst")
    add(cond, "cond", delay="indefinite")
    add(add(cond, "cond", evt="onBegin", delay=0), "tn", val=main.get("id"))
    effects = add(block, "childTnLst")
    for direction in ("Prev", "Next"):
        c = add(add(seq, direction.lower() + "CondLst"), "cond", evt="on" + direction, delay=0)
        add(add(c, "tgtEl"), "sldTgt")
    build = add(root, "bldLst")
    seen = set()
    for s in loops:
        keys(s, "target ms opacity path scale ease")
        sid = resolve(page, s["target"]).get("id")
        require(sid not in seen, "combine channels on one loop per object")
        seen.add(sid)
        ms = duration(s["ms"])
        require(set(s) & {"path", "scale", "opacity"}, "empty loop")

        def channel(tag, attrs, fields):
            path = tag == "animMotion"
            par = tn(
                add(effects, "par"),
                presetID=0 if path else 6,
                presetClass="path" if path else "emph",
                fill="hold",
                nodeType="withEffect",
            )
            add(add(par, "stCondLst"), "cond", delay=0)
            anim = add(add(par, "childTnLst"), tag, **attrs)
            behavior = add(anim, "cBhvr", additive="base")
            leaf = tn(behavior, dur=ms, repeatCount="indefinite", fill="hold")
            if tag != "anim" and "ease" in s:
                u, v = map(scalar, s["ease"])
                require(min(u, v) >= 0 and u + v <= 1, "bad easing")
                leaf.set("accel", str(round(100000 * u)))
                leaf.set("decel", str(round(100000 * v)))
            add(add(behavior, "tgtEl"), "spTgt", spid=sid)
            names = add(behavior, "attrNameLst")
            for field in fields.split():
                add(names, "attrName").text = field
            return anim

        if "path" in s:
            commands = ["M 0 0"]
            for segment in s["path"]:
                require(len(segment) in (2, 6), "path segment must contain 2 or 6 coordinates")
                commands.append(
                    ("L " if len(segment) == 2 else "C ")
                    + " ".join(f"{scalar(i):.8f}" for i in segment)
                )
            require(len(commands) > 1, "empty path")
            mov = channel(
                "animMotion",
                dict(
                    origin="layout", path=" ".join(commands) + " E", pathEditMode="relative", rAng=0
                ),
                "ppt_x ppt_y",
            )
            add(mov, "rCtr", x=0, y=0)
        if "scale" in s:
            require(len(s["scale"]) == 2, "expected two scale pairs")
            scale = channel("animScale", dict(zoomContents=1), "ScaleX ScaleY")
            for tag, (x, y) in zip(("from", "to"), s["scale"]):
                require(min(scalar(x), scalar(y)) > 0, "scales must be positive")
                add(scale, tag, x=round(x * 100000), y=round(y * 100000))
        if "opacity" in s:
            taps = add(
                channel("anim", dict(calcmode="lin", valueType="num"), "style.opacity"), "tavLst"
            )
            times = []
            for t, v in s["opacity"]:
                require(0 <= scalar(v) <= 1, "opacity must be in [0,1]")
                tm = round(scalar(t) * 100000)
                times.append(tm)
                add(add(add(taps, "tav", tm=tm), "val"), "fltVal", val=v)
            require(
                times and times[0] == 0 and times[-1] == 100000 and times == sorted(set(times)),
                "opacity needs strictly increasing times from 0 to 1",
            )
        add(build, "bldP", spid=sid, grpId=0, animBg=1)
    return root


def parts(page, tag):
    return [
        i
        for i in page
        if i.tag == P + tag
        or (i.tag == MC + "AlternateContent" and i.find(".//" + P + tag) is not None)
    ]


def fingerprint(e):
    attrs = dict(e.attrib)
    if e.tag == P + "transition":
        attrs["advClick"] = "0" if attrs.get("advClick", "1") in ("0", "false", "off") else "1"
    return (e.tag, sorted(attrs.items()), (e.text or "").strip(), [fingerprint(i) for i in e])


def install(page, tag, new, write, replace):
    old = parts(page, tag)
    if not write:
        require(
            [fingerprint(i) for i in old] == ([fingerprint(new)] if new is not None else []),
            "saved " + tag + " differs from plan",
        )
        return
    if old and not replace:
        require(
            len(old) == 1 and new is not None and fingerprint(old[0]) == fingerprint(new),
            "existing " + tag + " protected. Review before setting replace_" + tag,
        )
        return
    for i in old:
        if i.tag == MC + "AlternateContent":
            require(
                all(child.tag == P + tag for branch in i for child in branch),
                "mixed compatibility branch",
            )
        page.remove(i)
    if new is not None:
        before = parts(page, "extLst") + (parts(page, "timing") if tag == "transition" else [])
        page.insert(min([page.index(i) for i in before] + [len(page)]), new)


def group(page, name, refs, write):
    require(type(refs) is list and len(refs) >= 2 and name.strip(), "group needs named members")
    if not write:
        import orbit

        item = orbit.body(resolve(page, name))
        require(
            kind(item) == "grpSp" and view(item)["members"] == refs, "group members or order differ"
        )
        return
    tree = page.find(P + "cSld/" + P + "spTree")
    require(all(n.get("name") != name for n in allnodes(page)), "group name in use")
    require(all(not k.startswith(("#", "!!")) for k in refs), "group members need ordinary names")
    members = [resolve(page, k) for k in refs]
    objects = [n.getparent().getparent() for n in members]
    idx = tree.index(objects[0])
    require(
        objects == list(tree)[idx : idx + len(objects)], "group only consecutive objects in z order"
    )
    rects = []
    for n, obj in zip(members, objects):
        require(
            kind(n) in ("sp", "pic") and obj.find(".//" + P + "ph") is None,
            "group only explicit shapes or pictures without placeholders",
        )
        require(
            not any(k.get("spid") == n.get("id") for k in page.iter() if isinstance(k.tag, str)),
            "member already has a timing reference",
        )
        require(
            not any(
                c.get("id") == n.get("id")
                for tag in ("stCxn", "endCxn")
                for c in page.iter(A + tag)
            ),
            "group member has a connector; preserve the original connection",
        )
        t = transform(n)
        require(
            t is not None and int(t.get("rot", "0")) == 0, "group members must have unrotated boxes"
        )
        off, ext = t.find(A + "off"), t.find(A + "ext")
        x, y = int(off.get("x")), int(off.get("y"))
        rects.append((x, y, x + int(ext.get("cx")), y + int(ext.get("cy"))))
    x, y, r, b = [f(c) for c, f in zip(zip(*rects), [min, min, max, max])]
    require(r > x and b > y, "group has empty bounds")
    g = X.Element(P + "grpSp")
    nv = add(g, "nvGrpSpPr")
    add(nv, "cNvPr", id=1 + max(int(i.get("id")) for i in page.iter(P + "cNvPr")), name=name)
    add(nv, "cNvGrpSpPr")
    add(nv, "nvPr")
    tr = X.SubElement(add(g, "grpSpPr"), A + "xfrm")
    for tag in ("off", "ext", "chOff", "chExt"):
        params = (
            {"x": str(x), "y": str(y)}
            if tag.lower().endswith("off")
            else {"cx": str(r - x), "cy": str(b - y)}
        )
        X.SubElement(tr, A + tag, params)
    for obj in objects:
        g.append(obj)
    tree.insert(idx, g)


def name_objects(page, spec, write):
    keys(
        spec,
        "rename groups poses transition loops replace_transition replace_timing expect stationary outlines orbit reading",
    )
    rename = spec.get("rename", {})
    if write:
        changes = [(resolve(page, k), v) for k, v in rename.items()]
        require(len({n for n, v in changes}) == len(changes), "same object renamed twice")
        for n, v in changes:
            require(type(v) is str and v.strip() and not v.startswith("#"), "invalid name")
            n.set("name", v)
    for v in rename.values():
        require(
            sum(n.get("name") == v for n in allnodes(page)) == 1,
            "renamed object missing or ambiguous",
        )
    for name, refs in spec.get("groups", {}).items():
        group(page, name, refs, write)


def patch(page, spec, write):
    poses = {**spec.get("poses", {}), **spec.get("orbit", {}).get("edges", {})}
    for name, d in poses.items():
        if write or name not in spec.get("orbit", {}).get("subjects", []):
            props(resolve(page, name), d, write)
    if "transition" in spec:
        val = spec["transition"]
        install(
            page,
            "transition",
            transition(val) if val is not None else None,
            write,
            spec.get("replace_transition") is True,
        )
    if "loops" in spec:
        arr = spec["loops"]
        require(type(arr) is list, "loops must be an array")
        install(
            page,
            "timing",
            timing(page, arr) if arr else None,
            write,
            spec.get("replace_timing") is True,
        )


def check_morph_branch(transition):
    # Validate the actual branch. An unrelated Choice elsewhere on the page
    # cannot prevent PowerPoint selecting a fallback fade here.
    choice = transition.getparent()
    required = choice.get("Requires", "").split()
    require(
        choice.tag == MC + "Choice"
        and choice.getparent().tag == MC + "AlternateContent"
        and [choice.nsmap.get(k) for k in required] == [NS["p159"]],
        "invalid Morph namespace in the transition choice",
    )


def audit(page, prev, spec, num, detail):
    ids = [n.get("id") for n in allnodes(page)]
    require(len(set(ids)) == len(ids), "duplicate shape ID")
    names = [n.get("name", "") for n in allnodes(page) if n.get("name", "").startswith("!!")]
    require(len(set(names)) == len(names), "duplicate !! object name")
    for t in page.iter(P + "timing"):
        for n in t.iter():
            if n.get("spid") is not None:
                require(n.get("spid") in ids, "animation refers to missing object " + n.get("spid"))
        ts = [n.get("id") for n in t.iter(P + "cTn")]
        require(len(set(ts)) == len(ts), "duplicate timing ID")
        for n in t.iter(P + "tn"):
            require(n.get("val") in ts, "broken timing reference")
    morph = page.find(".//" + P + "transition/" + MORPH)
    incoming = page.find(".//" + P + "transition")
    entry = {
        "slide": num,
        "objects": len(nodes(page)),
        "loops": sum(n.get("repeatCount") == "indefinite" for n in page.iter(P + "cTn")),
    }
    if page.get("show", "1").lower() in ("0", "false", "off"):
        entry["hidden"] = True
    if incoming is not None:
        entry["transition"] = X.QName(incoming[0]).localname if len(incoming) else "cut"
        entry["ms"] = incoming.get(DUR)
        entry["click"] = incoming.get("advClick", "1")
        entry["auto_ms"] = incoming.get("advTm")
    pairs = []
    if morph is not None:
        # PowerPoint's Apply to All may also mark the cover. Leave an existing
        # transition alone when inspecting or editing unrelated pages.
        if "transition" in spec:
            require(prev is not None, "first slide cannot have incoming Morph")
            check_morph_branch(morph.getparent())
        a = {n.get("name"): n for n in nodes(prev)} if prev is not None else {}
        for n in nodes(page):
            key = n.get("name", "")
            if key.startswith("!!") and key in a:
                require(kind(a[key]) == kind(n), "incompatible types for " + key)
                pairs.append(key)
        entry["matched"] = pairs
        if "transition" in spec:
            require(pairs, "new Morph needs at least one shared !! name")
    for key in spec.get("expect", []):
        require(key in pairs, "missing Morph pair " + key)
    if detail:
        entry["elements"] = [view(n) for n in nodes(page)]
    return entry


def fixed_state(z, part, page, name, digests):
    """Check only explicitly designated anchors. Do not infer roles from names."""
    node = resolve(page, name)
    obj = node.getparent().getparent()
    ids = {e.get("id") for e in obj.iter(P + "cNvPr")}
    require(
        not any(e.get("spid") in ids for t in page.iter(P + "timing") for e in t.iter()),
        "timing targets stationary object " + name,
    )
    t = transform(node)
    require(
        t is not None and "box" in view(node), "stationary object needs explicit geometry " + name
    )
    state = [(e.tag, sorted(e.attrib.items())) for e in t.iter()]
    if kind(node) in ("sp", "grpSp"):
        from reading import content

        state.append(content(node))
    if kind(node) == "pic":
        fill = obj.find(P + "blipFill")
        blip = fill.find(A + "blip") if fill is not None else None
        rid = blip.get("{" + NS["r"] + "}embed") if blip is not None else None
        require(rid, "stationary picture needs embedded media " + name)
        folder, base = posixpath.split(part)
        rels = read(z, posixpath.join(folder, "_rels", base + ".rels"))
        target = next(
            (
                r.get("Target")
                for r in rels
                if r.get("Id") == rid and r.get("TargetMode") != "External"
            ),
            None,
        )
        require(target, "missing embedded media for " + name)
        path = posixpath.normpath(posixpath.join("/" + folder, unquote(target))).lstrip("/")
        if path not in digests:
            digests[path] = hashlib.sha256(z.read(path)).digest()
        state.append(digests[path])
        state.extend(
            (e.tag, sorted(e.attrib.items()))
            for e in fill.iter()
            if e.tag in (A + "srcRect", A + "fillRect", A + "tile")
        )
    return state


def run(z, plan, write=False, detail=False):
    files = order(z)
    require(
        isinstance(plan, dict) and set(plan) <= set(map(str, range(1, len(files) + 1))),
        "use slide numbers in presentation order",
    )
    changed = {}
    report = []
    digests = {}
    prev = None
    for i, f in enumerate(files, 1):
        page = read(z, f)
        try:
            spec = plan.get(str(i), {})
            if spec:
                name_objects(page, spec, write)
                media = z
                if write and spec.get("orbit", {}).get("sources"):
                    import continuity

                    media = continuity.stage(z, files, plan, page, i, changed)
                if write and spec.get("reading"):
                    import reading

                    reading.stage(z, files, plan, page, i)
                patch(page, spec, write)
                if spec.get("outlines"):
                    import outline

                    outline.apply(media, f, page, spec["outlines"], write)
                if "orbit" in spec:
                    import orbit

                    orbit.apply(page, spec, write)
                if write:
                    changed[f] = X.tostring(
                        page, encoding="UTF-8", xml_declaration=True, standalone=True
                    )
            entry = audit(page, prev, spec, i, detail)
            fixed = spec.get("stationary", [])
            require(
                isinstance(fixed, list)
                and all(isinstance(k, str) and k.startswith("!!") for k in fixed),
                "stationary must list shared !! names",
            )
            for name in fixed:
                require(name in entry.get("matched", []), "missing stationary Morph pair " + name)
                before = fixed_state(z, files[i - 2], prev, name, digests)
                after = fixed_state(z, f, page, name, digests)
                require(before == after, "stationary object changed " + name)
            if fixed:
                entry["stationary"] = fixed
            report.append(entry)
        except (ValueError, KeyError, TypeError, AttributeError, IndexError) as e:
            raise ValueError(f"slide {i}: {e}") from e
        prev = page
    return report, changed


def unique(items):
    d = {}
    for k, v in items:
        require(k not in d, "duplicate JSON key " + k)
        d[k] = v
    return d


def check_playback(z, report, visible=None, advance=None):
    """Check saved slide flags. Cannot predict custom shows, triggers or viewer preferences."""
    if visible is None and advance is None:
        return
    pages = [r for r in report if not r.get("hidden")]
    if "ppt/presProps.xml" in z.namelist():
        show = read(z, "ppt/presProps.xml").find(P + "showPr")
        if show is not None:
            require(
                show.find(P + "sldRg") is None and show.find(P + "custShow") is None,
                "specific slide range or custom show selected. Check the intended show in PowerPoint.",
            )
            if advance == "auto":
                require(
                    show.get("useTimings", "1").lower() not in ("0", "false", "off"),
                    "show ignores timings",
                )
            if advance == "manual":
                require(show.find(P + "kiosk") is None, "kiosk mode selected; check navigation")
    if visible is not None:
        require(
            visible > 0 and len(pages) == visible,
            f"expected {visible} visible slides, found {len(pages)} of {len(report)}",
        )
    if advance:
        require(pages, "no visible slides")
        for r in pages[:-1]:
            click = r.get("click", "1").lower() not in ("0", "false", "off")
            delay = r.get("auto_ms")
            valid = (
                click and delay is None
                if advance == "manual"
                else delay is not None and int(delay) > 0
            )
            require(
                valid, f"slide {r['slide']}: expected {advance} advance to the next visible slide"
            )


def main():
    par = argparse.ArgumentParser(description=__doc__)
    par.add_argument("action", choices=["inspect", "apply", "check"])
    par.add_argument("deck", type=Path)
    par.add_argument("--plan", type=Path)
    par.add_argument("--out", type=Path)
    par.add_argument(
        "--expect-slides",
        type=int,
        metavar="N",
        help="check total slide count, including hidden slides",
    )
    par.add_argument(
        "--expect-visible",
        type=int,
        metavar="N",
        help="check non-hidden slides in the full presentation",
    )
    par.add_argument(
        "--advance",
        choices=["manual", "auto"],
        help="check advance flags up to the last visible slide",
    )
    args = par.parse_args()
    require(args.action == "apply" or not args.out, "--out is only for apply")
    plan = (
        json.loads(args.plan.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
        if args.plan
        else {}
    )
    write = args.action == "apply"
    if write:
        require(args.out and plan, "apply needs --out NEW.pptx and --plan PLAN.json")
        require(
            args.out.suffix.lower() == args.deck.suffix.lower() == ".pptx",
            "apply expects .pptx files",
        )
        require(not args.out.exists(), "output already exists")
    with args.deck.open("rb") as stream:
        require(
            not stream.read(8).startswith(bytes.fromhex("D0CF11E0A1B11AE1")),
            "legacy or encrypted presentation. Provide an unlocked .pptx copy, never a password.",
        )
    with zipfile.ZipFile(args.deck) as z:
        require(len(z.namelist()) == len(set(z.namelist())), "duplicate package entries")
        if write:
            require(
                not any(i.startswith("_xmlsignatures/") for i in z.namelist()), "signed package"
            )
        if write:
            require(
                not any(n.lower().endswith("vbaproject.bin") for n in z.namelist()),
                "VBA present. Provide a macro-free .pptx copy.",
            )
            require(
                not any(k.flag_bits & 1 for k in z.infolist()), "provide an unlocked .pptx copy"
            )
        report, changes = run(z, plan, write, args.action == "inspect")
        check_playback(z, report, args.expect_visible, args.advance)
        if args.expect_slides is not None:
            require(
                len(report) == args.expect_slides,
                f"expected {args.expect_slides} slides, found {len(report)}",
            )
        if write:
            import tempfile

            with tempfile.TemporaryDirectory(dir=args.out.parent) as tmp:
                temp = Path(tmp) / "patched.pptx"
                with zipfile.ZipFile(temp, "w") as out:
                    for item in z.infolist():
                        entry = copy.copy(item)
                        if item.filename in changes:
                            out.writestr(entry, changes[item.filename])
                        else:
                            with z.open(item) as source, out.open(entry, "w") as target:
                                shutil.copyfileobj(source, target, 1024 * 1024)
                    for name in sorted(set(changes) - set(z.namelist())):
                        out.writestr(name, changes[name])
                with zipfile.ZipFile(temp) as out:
                    require(out.testzip() is None, "archive checksum mismatch")
                    report, _ = run(out, plan)
                    check_playback(out, report, args.expect_visible, args.advance)
                # Exclusive creation prevents a concurrent save from being overwritten.
                with temp.open("rb") as src, args.out.open("xb") as dest:
                    try:
                        shutil.copyfileobj(src, dest, 1024 * 1024)
                        dest.flush()
                    except OSError:
                        dest.close()
                        args.out.unlink(missing_ok=True)
                        raise
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    try:
        main()
    except zipfile.BadZipFile:
        sys.exit("motion: invalid or damaged file. Export a new, unlocked .pptx copy.")
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        IndexError,
        OverflowError,
        RuntimeError,
        X.XMLSyntaxError,
    ) as exc:
        sys.exit(f"motion: {exc}")
