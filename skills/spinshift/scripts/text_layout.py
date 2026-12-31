"""Detach native text slots before copying them between different slide layouts."""

import posixpath
from copy import deepcopy
from urllib.parse import unquote

import motion as m
from continuity import relfile

P, A, X = m.P, m.A, m.X
PH = P + "nvSpPr/" + P + "nvPr/" + P + "ph"
TX = P + "txBody/"

# DrawingML child order. Alternatives share a position so a slide override
# replaces the inherited choice (e.g. buNone replaces a master's buChar).
FILL = "noFill|solidFill|gradFill|blipFill|pattFill|grpFill"
RUN = (
    f"ln {FILL} effectLst|effectDag highlight uLnTx|uLn uFillTx|uFill "
    "latin ea cs sym hlinkClick hlinkMouseOver rtl extLst"
)
PAR = (
    "lnSpc spcBef spcAft buClrTx|buClr buSzTx|buSzPct|buSzPts "
    "buFontTx|buFont buNone|buAutoNum|buChar|buBlip tabLst defRPr extLst"
)
SHAPE = f"xfrm custGeom|prstGeom {FILL} ln effectLst|effectDag scene3d sp3d extLst"
BODY = "prstTxWarp noAutofit|normAutofit|spAutoFit scene3d sp3d|flatTx extLst"


def _merge(tag, order, layers):
    """Overlay partial properties, keeping only one child of each schema choice."""
    ranks = {
        A + k: i for i, group in enumerate(order.split()) for k in group.split("|")
    }
    result, children = X.Element(tag, nsmap={"a": m.NS["a"]}), {}
    for layer in layers:
        if layer is None:
            continue
        result.attrib.update(layer.attrib)
        for child in layer:
            m.require(child.tag in ranks, f"unsupported text property {child.tag}")
            key = ranks[child.tag]
            if child.tag == A + "defRPr" and key in children:
                child = _merge(child.tag, RUN, [children[key], child])
            children[key] = child
    result.extend(deepcopy(children[k]) for k in sorted(children))
    return result


def _parent(z, part, kind, *, optional=False):
    rels = relfile(part)
    entries = m.read(z, rels) if rels in z.namelist() else []
    links = [
        r.get("Target")
        for r in entries
        if r.get("Type", "").endswith("/" + kind) and r.get("TargetMode") != "External"
    ]
    if not links and (optional or kind == "slideMaster"):
        return None, X.Element(P + ("sldLayout" if kind == "slideLayout" else "sldMaster"))
    m.require(len(links) == 1 and links[0], f"cannot resolve {kind} for {part}")
    target = posixpath.join("/" + posixpath.dirname(part), unquote(links[0]))
    path = posixpath.normpath(target).lstrip("/")
    m.require(path in z.namelist(), f"missing {kind} part {path}")
    return path, m.read(z, path)


def template_labels(z, part, page):
    """Visible, explicitly positioned text on the layout or master, excluding placeholders."""
    for kind in ("slideLayout", "slideMaster"):
        if page.get("showMasterSp", "1").lower() in ("0", "off", "false"):
            return
        part, page = _parent(z, part, kind, optional=True)
        if not part:
            return
        for node in m.nodes(page):
            if (
                m.kind(node) != "sp"
                or node.get("hidden", "0").lower() in ("1", "on", "true")
                or node.getparent().find(P + "nvPr/" + P + "ph") is not None
                or not visible_text(node.getparent().getparent())
            ):
                continue
            view = m.view(node)
            if "box" in view and min(view["box"][2:]) > 0:
                yield (part, view["id"]), view


def _sources(z, part, ph):
    path, layout = _parent(z, part, "slideLayout")
    idx = ph.get("idx", "0")
    slots = [
        s
        for s in layout.findall(".//" + P + "spTree/" + P + "sp")
        if s.find(PH) is not None and s.find(PH).get("idx", "0") == idx
    ]
    m.require(len(slots) == 1, f"cannot resolve text placeholder {idx} in {path}")
    kind = slots[0].find(PH).get("type", "obj")
    role = "title" if kind in ("title", "ctrTitle") else "body"
    if kind in ("ftr", "hdr", "dt", "sldNum"):
        role = kind
    _, master = _parent(z, path, "slideMaster")
    parents = [
        s
        for s in master.findall(".//" + P + "spTree/" + P + "sp")
        if s.find(PH) is not None and s.find(PH).get("type") == role
    ]
    m.require(len(parents) <= 1, f"ambiguous {role} master placeholder")
    style = role if role in ("title", "body") else "other"
    return parents + slots, master.find(P + "txStyles/" + P + style + "Style")


def inherited_box(z, part, node):
    """Read a stationary placeholder's geometry without detaching its text."""
    ph = node.getparent().getparent().find(PH)
    if ph is not None:
        sources, _ = _sources(z, part, ph)
        for shape in reversed(sources):
            ref = shape.find(P + "nvSpPr/" + P + "cNvPr")
            if ref is not None and m.transform(ref) is not None:
                return m.view(ref).get("box")
    return None


def visible_text(shape):
    """Inspect the effective glyph fill, ignoring shadow and highlight opacity."""
    fills = {A + k for k in FILL.split("|")}
    body = shape.find(P + "txBody")
    if body is None:
        return False
    for p in body.findall(A + "p"):
        local = p.find(A + "pPr")
        level = int(local.get("lvl", "0")) + 1 if local is not None else 1
        defaults = [
            p.find(A + "pPr/" + A + "defRPr"),
            body.find(A + "lstStyle/" + A + f"lvl{level}pPr/" + A + "defRPr"),
            body.find(A + "lstStyle/" + A + "defPPr/" + A + "defRPr"),
        ]
        for run in p:
            if not (run.findtext(A + "t") or "").strip():
                continue
            fill = next(
                (
                    f
                    for style in [run.find(A + "rPr"), *defaults]
                    if style is not None
                    for f in style
                    if f.tag in fills
                ),
                None,
            )
            if fill is None:
                return True
            if fill.tag == A + "noFill":
                continue
            colors = fill.findall(A + "gsLst/" + A + "gs") or [fill]
            if all(
                any(
                    el.tag in (A + "alpha", A + "alphaMod")
                    and el.get("val") in ("0", "0%")
                    for el in color.iterdescendants()
                )
                for color in colors
            ):
                continue
            return True
    return False


def _bulleted(props):
    return any(props.find(A + k) is not None for k in ("buChar", "buAutoNum", "buBlip"))


def _paragraph(p, styles, name):
    local = p.find(A + "pPr")
    level = int(local.get("lvl", "0")) if local is not None else 0
    m.require(0 <= level <= 8, f"invalid paragraph level in {name}")

    def defaults(sources):
        return [
            s.find(A + k)
            for s in sources
            if s is not None
            for k in ("defPPr", f"lvl{level + 1}pPr")
        ]

    inherited = _merge(A + "pPr", PAR, defaults(styles[:-2]))
    direct = [*defaults(styles[-2:]), local]
    resolved = _merge(A + "pPr", PAR, [inherited, *direct])
    # A layout slot can turn bullets off without clearing the hanging indent
    # PowerPoint supplies for body placeholders. Respect authored margins.
    if not _bulleted(resolved):
        for key in ("marL", "indent"):
            authored = any(s is not None and key in s.attrib for s in direct)
            if key not in resolved.attrib or (_bulleted(inherited) and not authored):
                resolved.set(key, "0")
    if local is not None:
        p.remove(local)
    p.insert(0, resolved)
    for run in p:
        if run.tag not in (A + "r", A + "fld"):
            continue
        old = run.find(A + "rPr")
        font = _merge(A + "rPr", RUN, [resolved.find(A + "defRPr"), old])
        size = font.get("sz", "")
        m.require(
            size.isdecimal() and int(size) > 0 and any(f.get("typeface") for f in font),
            f"cannot resolve font and size for {name}",
        )
        if old is not None:
            run.remove(old)
        run.insert(0, font)


def _geometry(sp, name):
    for tag, attrs in (("off", ("x", "y")), ("ext", ("cx", "cy"))):
        item = sp.find(A + "xfrm/" + A + tag)
        m.require(item is not None, f"missing text geometry for {name}")
        for key in attrs:
            value = item.get(key, "")
            m.require(
                value.removeprefix("-").isdecimal()
                and (tag == "off" or int(value) > 0),
                f"invalid text geometry for {name}",
            )


def materialize(z, part, node):
    """Keep the original cNvPr and editable text. Commit only after resolution."""
    shape = node.getparent().getparent()
    name = node.get("name", part)
    body = shape.find(P + "txBody")
    m.require(
        shape.tag == P + "sp" and body is not None, f"expected a text shape: {name}"
    )
    original = shape.find(P + "spPr")
    m.require(original is not None, f"missing shape properties for {name}")
    ph = shape.find(PH)
    if ph is None:
        _geometry(original, name)
        return
    sources, master = _sources(z, part, ph)
    layers = [*sources, shape]
    sp = _merge(P + "spPr", SHAPE, [s.find(P + "spPr") for s in layers])
    _geometry(sp, name)
    text = deepcopy(body)
    text_props = _merge(A + "bodyPr", BODY, [s.find(TX + A + "bodyPr") for s in layers])
    if text.find(A + "bodyPr") is not None:
        text.remove(text.find(A + "bodyPr"))
    text.insert(0, text_props)
    styles = [master] + [s.find(TX + A + "lstStyle") for s in layers]
    for p in text.findall(A + "p"):
        _paragraph(p, styles, name)
    style = next((el for s in reversed(layers) for el in s.findall(P + "style")), None)
    m.require(
        not any(
            key.startswith("{" + m.NS["r"] + "}")
            for root in (sp, text, style)
            if root is not None
            for el in root.iter()
            for key in el.attrib
        ),
        f"pre-pair linked text and styles for {name}",
    )
    shape.replace(original, sp)
    if style is not None and shape.find(P + "style") is None:
        body.addprevious(deepcopy(style))
    shape.replace(body, text)
    ph.getparent().remove(ph)
    nv = node.getparent().find(P + "cNvSpPr")
    if nv is None:
        nv = X.Element(P + "cNvSpPr")
        node.addnext(nv)
    nv.set("txBox", "1")
