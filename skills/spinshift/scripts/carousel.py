#!/usr/bin/env python3
"""Check a continuous sequence of native object Morph handoffs against its first pair."""

import argparse
import json
import sys
import zipfile
from pathlib import Path

from motion import X, keys, order, read, require, resolve, run, scalar, unique, view


def pose(page, name):
    import orbit

    node = resolve(page, name)
    if orbit.parts(node):
        return orbit.read(node)[0]
    v = view(node)
    require("box" in v, name + " needs explicit geometry")
    x, y, w, h = v["box"]
    require(w > 0 and h > 0, name + " needs positive size")
    return (x + w / 2, y + h / 2, w, h, v["angle"])


def travel(a, b):
    return (
        b[0] - a[0],
        b[1] - a[1],
        b[2] / a[2],
        b[3] / a[3],
        (b[4] - a[4] + 180) % 360 - 180,
    )


def check_framing(cfg):
    """Legacy values describe the source artwork. Both require visible previews."""
    value = cfg.get("framing", "preview")
    require(value in ("preview", "whole"), "framing must be preview or whole")


def check(z, cfg, *, adaptive=False):
    keys(
        cfg,
        "start subjects captions stationary entry_axis caption_anchor px degrees ratio sizes purposes framing",
    )
    check_framing(cfg)
    start, cast = cfg.get("start", 1), cfg["subjects"]
    groups, fixed = cfg.get("captions"), cfg.get("stationary", [])
    axis = cfg.get("entry_axis")
    anchor = cfg.get("caption_anchor", "center")
    require(
        anchor in ("center", "left", "right", "independent"), "unknown caption_anchor"
    )
    require("caption_anchor" not in cfg or groups, "caption_anchor needs captions")
    require(type(start) is int and start > 0, "start must be a positive slide number")
    require(isinstance(cast, list) and len(cast) >= 2, "specify at least two subjects")
    require(
        groups is None or isinstance(groups, list) and len(groups) == len(cast),
        "one caption per subject",
    )
    require(
        axis is None or groups and axis in ("x", "y"),
        "entry_axis needs captions and x or y",
    )
    require(isinstance(fixed, list), "stationary must be a list")
    require(
        all(
            isinstance(n, str) and n.startswith("!!")
            for n in cast + (groups or []) + fixed
        ),
        "use !! names",
    )
    px, deg, ratio = [
        scalar(cfg.get(k, v)) for k, v in (("px", 2), ("degrees", 1), ("ratio", 0.015))
    ]
    require(min(px, deg, ratio) >= 0, "negative tolerance")
    files = order(z)
    end = start + len(cast) - 1
    require(end <= len(files), "sequence outside the presentation")
    plan = {str(s): {"stationary": fixed} for s in range(start + 1, end + 1)}
    info, _ = run(z, plan)
    previous = None
    reference = {}
    rows = []
    for i, n in enumerate(range(start, end + 1)):
        page = read(z, files[n - 1])
        require(not info[n - 1].get("hidden"), f"hidden slide {n}")
        if previous is not None:
            label = f"{n - 1} -> {n}"
            now = info[n - 1]
            require(now.get("transition") == "morph", label + " expected Morph")
            if not adaptive:
                require(
                    int(now.get("ms") or 0) == int(info[start].get("ms") or 0),
                    label + " changed duration",
                )
            require(
                now.get("ms") is not None and int(now["ms"]) > 0,
                label + " missing positive duration",
            )
            row = {"pair": label, "ms": now.get("ms")}
            for role, names in (("subject", cast), ("caption", groups)):
                if names is None:
                    continue
                require(names[i - 1] != names[i], label + " repeated " + role)
                for side, name in (("in", names[i]), ("out", names[i - 1])):
                    key = role + "_" + side
                    require(
                        name in now.get("matched", []), label + " missing pair " + name
                    )
                    a, b = pose(previous, name), pose(page, name)
                    d = travel(a, b)
                    if role == "subject":
                        require(
                            abs(d[4]) > 0.01 and max(abs(d[0]), abs(d[1])) > 0.01,
                            label + " missing turn or displacement " + name,
                        )
                    if role == "caption":
                        require(
                            max(abs(d[0]), abs(d[1])) > 0.01,
                            f"{label} missing movement for {key} {name}",
                        )
                    if key == "caption_in" and axis:
                        require(
                            abs(d[1 if axis == "x" else 0]) <= px,
                            label + " off-axis entry " + name,
                        )
                        require(
                            abs(d[0 if axis == "x" else 1]) > 0.01,
                            label + " no entry " + name,
                        )
                        require(
                            abs(d[4]) <= deg
                            and max(abs(d[2] - 1), abs(d[3] - 1)) <= ratio,
                            label + " caption tilts or rescales " + name,
                        )
                    focus = b if side == "in" else a
                    # A display title and a paragraph may share an edge but not a center.
                    point = focus[:2]
                    if role == "caption" and anchor != "center":
                        if anchor == "independent":
                            point = ()
                        else:
                            point = (
                                focus[0]
                                + (-0.5 if anchor == "left" else 0.5) * focus[2],
                            )
                    ref = reference.setdefault(role + "_focus", point)
                    require(
                        all(abs(x - y) <= px for x, y in zip(ref, point)),
                        label + " shifted focus " + name,
                    )
                    if not adaptive:
                        base = reference.setdefault(key, d)
                        for metric, x, y, tol in zip(
                            ("dx", "dy", "sx", "sy", "angle"),
                            d,
                            base,
                            (px, px, ratio, ratio, deg),
                        ):
                            require(
                                abs(x - y) <= tol,
                                f"{label} {name} changed {metric}: {x:.4g} vs {y:.4g}",
                            )
                    row[key] = [round(x, 5) for x in d]
            rows.append(row)
        previous = page
    return {"first": start, "last": end, "pairs": rows}


def adjacent_focus(page, boundary, subject, role):
    """Use an outside slide only if it previews the selected subject on this orbit."""
    import orbit
    from motion import nodes

    if page.get("show", "1").lower() in ("0", "false", "off"):
        return None
    track = {}
    orbit.check(boundary, subject, track, "focus")
    try:
        orbit.check(page, subject, track, role)
    except (ValueError, TypeError):
        return None  # A standalone handoff or a different carousel.
    candidates = []
    for node in nodes(page):
        name = node.get("name", "")
        if not name.startswith("!!") or not orbit.parts(node):
            continue
        try:
            orbit.check(page, name, track, "focus")
        except (ValueError, TypeError):
            continue
        candidates.append(name)
    return candidates[0] if len(candidates) == 1 else None


def check_boundaries(z, files, start, stop, cast):
    """Require both edge copies inside a linked span, even if both were removed."""
    import continuity
    import orbit
    import outline
    from motion import P

    dims = read(z, "ppt/presentation.xml").find(P + "sldSz")
    require(dims is not None, "missing slide dimensions")
    w, h = (int(dims.get(k)) / 9525 for k in ("cx", "cy"))
    screen = (w / 2, h / 2, w, h, 0)
    digests = {}
    subjects = dict(enumerate(cast, start))
    for outside, boundary, inner, subject, role in (
        (start - 1, start, start + 1, cast[0], "entry"),
        (stop, stop - 1, stop - 2, cast[-1], "exit"),
    ):
        if not 0 <= outside < len(files):
            continue
        name = adjacent_focus(
            read(z, files[outside]), read(z, files[boundary]), subject, role
        )
        if name is None:
            continue
        subjects[outside] = name
        # verify_span already checks the artwork and step for every visible copy.
        # Do not require additional transitions or inspect timing outside the edit.
        near = continuity.snapshot(z, files[boundary], screen, digests, False)
        far = continuity.snapshot(z, files[inner], screen, digests, False)
        require(
            name in near and name in far,
            f"slide {boundary + 1}: missing continuous Morph pair {name}",
        )
        require(
            near[name].gap < -0.012 * min(w, h) and far[name].gap > 0,
            f"slide {boundary + 1}: expected an edge crossing for {name}",
        )

    # A frame crossing the edge can still show only padding. Inspect the same
    # foreground as full delivery, including the two linked boundary previews.
    for i in range(start, stop):
        part = files[i]
        page = read(z, part)
        for j in (i, i - 1, i + 1):
            if j not in subjects:
                continue
            name = subjects[j]
            child = orbit.body(resolve(page, name))
            box = pose(page, name)
            if i == j:
                require(
                    outline.focus_inside(z, part, child, box, (w, h)) is not False,
                    f"slide {i + 1}: leave the entire focal object inside the frame",
                )
            else:
                ink = outline.foreground(z, part, child)
                require(
                    outline.exposure(ink, box, (w, h)) >= 0.03,
                    f"slide {i + 1}: little or no foreground in the preview of {name}",
                )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("deck", type=Path)
    parser.add_argument("sequence", type=Path)
    parser.add_argument(
        "--require-orbit",
        action="store_true",
        help="Check the native orbit, including partial edits",
    )
    args = parser.parse_args()
    try:
        cfg = json.loads(
            args.sequence.read_text(encoding="utf-8-sig"), object_pairs_hook=unique
        )
        with zipfile.ZipFile(args.deck) as z:
            result = check(z, cfg)
            if args.require_orbit:
                import orbit

                files = order(z)
                start, stop = result["first"] - 1, result["last"]
                parts = files[start:stop]
                result["radius_px"] = round(
                    orbit.verify_span(z, parts, cfg["subjects"]), 2
                )
                check_boundaries(z, files, start, stop, cfg["subjects"])
            print(json.dumps(result, indent=2))
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        IndexError,
        OverflowError,
        ZeroDivisionError,
        zipfile.BadZipFile,
        X.XMLSyntaxError,
    ) as exc:
        sys.exit(f"carousel: {exc}")
