#!/usr/bin/env python3
"""Plan a rotating handoff or export a reviewed full deck after structural checks."""

import argparse
import io
import json
import math
import sys
import zipfile
from pathlib import Path

import carousel
import motion as m
import orbit
import outline
import placement
import reading
import text_layout

PROFILE = Path(__file__).resolve().parents[1] / "references" / "handoff.json"


def subjects(cfg):
    m.require(isinstance(cfg, dict) and cfg.get("start", 1) == 1, "start at the cover")
    carousel.check_framing(cfg)
    cast = cfg.get("subjects")
    m.require(
        isinstance(cast, list) and len(cast) >= 2,
        "list the main subject on every slide",
    )
    for index, name in enumerate(cast):
        m.require(
            isinstance(name, str) and name.startswith("!!") and name[2:].strip(),
            "use stable !! subject names",
        )
        m.require(
            name not in cast[max(0, index - 5) : index],
            "give each nearby appearance a distinct !! name, even for repeated artwork",
        )
    return cast


def purposes(cfg, count):
    notes = cfg.get("purposes")
    m.require(
        isinstance(notes, list) and len(notes) == count - 1,
        "add one purpose per handoff in sequence.json (purposes). What should the viewer learn as each subject arrives?",
    )
    used = set()
    for i, note in enumerate(notes, 1):
        m.require(
            isinstance(note, str) and note.strip(),
            f"missing purpose for {i} -> {i + 1}",
        )
        key = " ".join(note.casefold().split())
        m.require(
            key not in used,
            f"handoff {i} -> {i + 1} repeats an earlier purpose. Explain what changes for the audience.",
        )
        used.add(key)
    return len(notes)


def plan(
    cfg,
    focus,
    mirror=False,
    ms=None,
    *,
    deck=None,
    canvas=None,
    lane=None,
    gap=None,
    isolate=None,
):
    cast = subjects(cfg)
    sample = json.loads(PROFILE.read_text(encoding="utf-8"))
    x, y, side = map(m.scalar, focus)
    duration = sample["ms"] if ms is None else ms
    m.duration(duration)
    m.require(side > 0, "focus size must be positive")
    sizes = cfg.get("sizes")
    if deck:
        measured, actual = placement.from_deck(deck, cast)
        m.require(
            canvas is None or tuple(canvas) == actual,
            "--canvas and the base deck disagree",
        )
        canvas = actual
        if sizes is None:
            sizes = measured
    outlines = outline.prepare(deck, cast, isolate) if isolate else {}
    if sizes is None:
        sizes = [[1, 1] for name in cast]
    m.require(
        isinstance(sizes, list) and len(sizes) == len(cast),
        "supply one [width, height] per subject",
    )
    sizes = [placement.dimensions(q) for q in sizes]
    profiles = [outlines.get(str(i), {}).get(n) for i, n in enumerate(cast, 1)]
    ink = [None] * len(cast)
    if deck:
        profiles = outline.existing(deck, cast, profiles, ink)
    stations = placement.arrange(
        sizes, canvas or [1280, 720], focus, sample, mirror, lane, gap, profiles, ink
    )
    pivot = stations["pivot"]
    diameter = 2 * math.dist(pivot, (x, y)) + stations["focus"][2] * 1.04 + 2

    def place(slot, index):
        cx, cy, length, angle = stations[slot]
        return placement.frame(
            cx, cy, length * stations["scales"][index], angle, sizes[index]
        )

    result = {}
    for i, name in enumerate(cast):
        poses = {name: place("focus", i)}
        row = {"poses": poses}
        if i:
            poses[cast[i - 1]] = place("exit", i - 1)
            row.update(
                transition={"type": "morph", "ms": duration},
                stationary=cfg.get("stationary", []),
            )
        if i + 1 < len(cast):
            poses[cast[i + 1]] = place("entry", i + 1)
        # A visible preview also needs a matching, fully off-canvas stop.
        # Keep edge poses separate so callers can still inspect the reading layout.
        edges, sources = {}, {}
        masks = outlines.get(str(i + 1), {}).copy()
        for j in range(max(0, i - 2), min(len(cast), i + 3)):
            key = cast[j]
            if j != i:
                sources[key] = j + 1
            if abs(j - i) == 2:
                angle = (j - i) * stations["entry"][3]
                px, py = placement.position(pivot, (x, y), angle)
                length = stations["focus"][2] * stations["scales"][j]
                edges[key] = placement.frame(px, py, length, angle, sizes[j])
            mask = outlines.get(str(j + 1), {}).get(key)
            if mask:
                masks[key] = mask
        if masks:
            row["outlines"] = masks
        row["orbit"] = {
            "pivot": pivot,
            "diameter": diameter,
            "subjects": [*poses, *edges],
            "edges": edges,
            "sources": sources,
        }
        if i:
            row["expect"] = cast[max(0, i - 2) : i + 2]
        result[str(i + 1)] = row
    if deck:
        reading.plan(deck, result, cfg, canvas, focus)
    return result


def template_review(z, part, page, cast, i, seen):
    """Flag possible occlusions. A rotated picture box may include transparent margins."""
    labels = dict(text_layout.template_labels(z, part, page))
    if not labels.keys() - seen:
        return
    focus, pivot, _, _ = orbit.read(m.resolve(page, cast[i]))
    for j in (i - 1, i + 1):
        if not 0 <= j < len(cast):
            continue
        _, _, w, h, turn = carousel.pose(page, cast[j])
        turn = math.remainder(turn, 360)
        for k in range(25):
            angle = turn * k / 24
            x, y = placement.position(pivot, focus[:2], angle)
            picture = (x, y, w, h, math.radians(angle))
            for key, label in labels.items():
                if key in seen:
                    continue
                a, b, u, v = label["box"]
                box = (a + u / 2, b + v / 2, u, v, math.radians(label["angle"]))
                if placement.gap(picture, box) < 0:
                    seen.add(key)
                    yield (
                        f"{min(i, j) + 1} -> {max(i, j) + 1}: check fixed text "
                        f"'{label['name']}' in {key[0]} for overlap during rotation"
                    )


def verify(z, cfg, slides):
    cast = subjects(cfg)
    files = m.order(z)
    m.require(
        len(files) == len(cast) == slides,
        "cover every slide, including chapter openers and closing",
    )
    sizes = cfg.get("sizes")
    if sizes is not None:
        m.require(
            isinstance(sizes, list) and len(sizes) == slides,
            "supply one [width, height] per subject",
        )
        sizes = [placement.dimensions(q) for q in sizes]
    m.require(z.testzip() is None, "damaged archive")
    m.require(len(z.namelist()) == len(set(z.namelist())), "duplicate package entries")
    m.require(
        not any(n.lower().endswith("vbaproject.bin") for n in z.namelist()),
        "VBA present",
    )
    size = m.read(z, "ppt/presentation.xml").find(m.P + "sldSz")
    m.require(size is not None, "missing slide dimensions")
    w, h = [int(size.get(k)) / 9525 for k in ("cx", "cy")]
    m.require(min(w, h) > 0, "invalid slide dimensions")
    # Limit alignment tolerances relative to the canvas. Cadence and scale can vary.
    cfg = dict(
        cfg, px=min(m.scalar(cfg.get("px", min(w, h) * 0.035)), min(w, h) * 0.06)
    )
    audit = carousel.check(z, cfg, adaptive=True)
    info, _ = m.run(z, {})
    m.check_playback(z, info, visible=slides)
    for row in info[:-1]:
        m.require(
            row.get("click", "1").lower() in ("1", "true", "on")
            or int(row.get("auto_ms") or 0) > 0,
            f"slide {row['slide']}: no click or positive timed advance",
        )
    directions = {}
    pictures = {}
    foreground = {}
    review = []
    flagged = set()
    for i, name in enumerate(cast):
        page = m.read(z, files[i])
        for index in range(max(0, i - 1), min(slides, i + 2)):
            n = cast[index]
            ref = m.resolve(page, n)
            m.require(
                ref.get("hidden", "0").lower() not in ("1", "true", "on"),
                f"hidden subject {n}",
            )
            x, y, bw, bh, angle = carousel.pose(page, n)
            if sizes is not None:
                ow, oh = sizes[index]
                m.require(
                    math.isclose(bw / bh, ow / oh, rel_tol=0.003),
                    f"slide {i + 1}: distorted proportions for {n}",
                )
            if n != name:
                _, _, aw, ah, _ = carousel.pose(m.read(z, files[index]), n)
                m.require(
                    math.isclose(bw / bh, aw / ah, rel_tol=0.003),
                    f"slide {i + 1}: inconsistent aspect ratio for {n}",
                )
            ref = orbit.body(ref)
            if m.kind(ref) == "pic":
                stamp = outline.fingerprint(z, files[i], ref)
                m.require(
                    pictures.setdefault(index, stamp) == stamp,
                    f"slide {i + 1}: picture or crop differs for {n}. Synchronize the copies",
                )
            m.require(
                placement.gap(
                    (x, y, bw, bh, math.radians(angle)), (w / 2, h / 2, w, h, 0)
                )
                < 0,
                f"off-stage subject {n}",
            )
            if n != name:
                # Reject effectively invisible swaps. This is a floor, not an art direction.
                r = math.radians(angle)
                rx = (abs(math.cos(r)) * bw + abs(math.sin(r)) * bh) / 2
                ry = (abs(math.sin(r)) * bw + abs(math.cos(r)) * bh) / 2
                margin = min(min(w, h) * 0.012, min(rx, ry) * 0.12)
                m.require(
                    max(bw, bh) >= 0.08 * max(aw, ah)
                    and min(x + rx, w - x + rx, y + ry, h - y + ry) >= margin,
                    f"slide {i + 1}: expose a recognizable preview of {n}",
                )
                if index not in foreground:
                    foreground[index] = outline.foreground(z, files[i], ref)
                m.require(
                    outline.exposure(
                        foreground[index], (x, y, bw, bh, angle), (w, h)
                    ) >= 0.03,
                    f"slide {i + 1}: little or no foreground in the preview of {n}",
                )
            if n == name:
                m.require(
                    0 <= x <= w and 0 <= y <= h and max(bw, bh) >= min(w, h) * 0.12,
                    f"slide {i + 1} needs a visible main subject",
                )
                inside = outline.focus_inside(
                    z, files[i], ref, (x, y, bw, bh, angle), (w, h)
                )
                m.require(
                    inside is not False,
                    f"slide {i + 1}: leave the entire focal object inside the frame",
                )
                if inside is None:
                    review.append(f"slide {i + 1}: inspect the focal picture's visible bounds")
                scale = min(bw, bh)
        review.extend(template_review(z, files[i], page, cast, i, flagged))
        if i == 0:
            continue
        row = audit["pairs"][i - 1]
        # The preview and exit occupy different positions. A direct swap on
        # the same track has no distinct waiting and departure stations.
        before = row["subject_in"]
        after = row["subject_out"]
        m.require(
            math.hypot(before[0] + after[0], before[1] + after[1]) > 0.04 * min(w, h),
            row["pair"] + " waiting and exit positions coincide",
        )
        for key in ("subject_in", "subject_out"):
            dx, dy, _, _, turn = row[key]
            m.require(
                abs(turn) >= 5
                and math.hypot(dx, dy) >= max(0.05 * min(w, h), 0.15 * scale),
                row["pair"] + " negligible turn or displacement",
            )
            m.require(
                directions.setdefault(key, turn) * turn > 0,
                row["pair"] + " reversed turn",
            )
    metrics = {}
    radius = orbit.verify_span(z, files, cast, metrics=metrics)
    return {
        **reading.verify(z, files, set(cast), (w, h)),
        "circular_handoffs": slides - 1,
        "continuous_handoffs": slides - 1,
        "edge_moves": metrics["edge_moves"],
        "radius_px": round(radius, 2),
        "slides": slides,
        "handoffs": len(audit["pairs"]),
        "purposes_recorded": purposes(cfg, slides),
        **({"review": review} if review else {}),
        "scope": "Review meaning, visual quality and playback separately.",
    }


def track(z, files, cast):
    """Use the saved axis, stops and timings, independent of product names and size."""
    size = m.read(z, "ppt/presentation.xml").find(m.P + "sldSz")
    info, _ = m.run(z, {})
    rows = []
    for i, part in enumerate(files):
        page = m.read(z, part)
        focus, pivot, _, _ = orbit.read(m.resolve(page, cast[i]))
        neighbor = cast[i + 1] if i + 1 < len(files) else cast[i - 1]
        edge = carousel.pose(page, neighbor)
        # Incoming Morph duration and the advance settings for leaving this slide
        # are independent. An omitted auto time differs from immediate advance.
        slide = info[i]
        ms, delay = slide.get("ms"), slide.get("auto_ms")
        click = slide.get("click", "1").lower()
        m.require(click in ("1", "true", "on", "0", "false", "off"), "invalid advClick")
        timing = (
            int(ms) if ms is not None else None,
            click in ("1", "true", "on"),
            int(delay) if delay is not None else None,
        )
        angle = math.remainder(edge[4], 360)
        rows.append((*pivot, *focus[:2], *edge[:2], angle, timing))
    return (size.get("cx"), size.get("cy")), rows


def match_motion(z, cast, reference):
    """Reject accidental motion changes when revising artwork on the same slides."""
    canvas, current = track(z, m.order(z), cast)
    with zipfile.ZipFile(reference) as ref:
        files = m.order(ref)
        m.require(len(files) == len(cast), "motion reference needs the same slide count")
        names = []
        for part in files:
            candidates = [
                node.get("name")
                for node in m.nodes(m.read(ref, part))
                if orbit.parts(node) and abs(math.remainder(orbit.read(node)[0][4], 360)) < 0.01
            ]
            m.require(len(candidates) == 1, "expected one focal orbit per reference slide")
            names.append(candidates[0])
        orbit.verify_span(ref, files, names)
        ref_canvas, expected = track(ref, files, names)
    m.require(canvas == ref_canvas, "motion reference needs the same canvas")
    for i, (a, b) in enumerate(zip(current, expected), 1):
        m.require(
            all(abs(x - y) < 0.01 for x, y in zip(a[:-1], b[:-1])) and a[-1] == b[-1],
            f"slide {i}: pivot, focus, step, duration or advance differs from the motion reference",
        )


def deliver(src, cfg, slides, out, *, reference=None):
    m.require(src.suffix.lower() == out.suffix.lower() == ".pptx", "use .pptx files")
    data = src.read_bytes()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        report = verify(z, cfg, slides)
        if reference is not None:
            match_motion(z, cfg["subjects"], reference)
            report["matched_motion"] = True
    with out.open("xb") as stream:
        try:
            stream.write(data)
            stream.flush()
        except OSError:
            stream.close()
            out.unlink(missing_ok=True)
            raise
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="action", required=True)
    layout = sub.add_parser("plan")
    layout.add_argument("sequence", type=Path)
    layout.add_argument(
        "--focus", type=float, nargs=3, required=True, metavar=("X", "Y", "SIZE")
    )
    layout.add_argument("--ms", type=int)
    layout.add_argument("--mirror", action="store_true")
    layout.add_argument(
        "--deck",
        type=Path,
        help="read focal subjects and slide size from the base PPTX",
    )
    layout.add_argument(
        "--isolate",
        nargs="+",
        metavar="NAME",
        help="native outline for selected isolated picture names or all subjects. Requires --deck",
    )
    layout.add_argument("--canvas", type=float, nargs=2, metavar=("WIDTH", "HEIGHT"))
    layout.add_argument(
        "--lane",
        type=float,
        nargs=2,
        metavar=("LEFT", "RIGHT"),
        help="horizontal limits of the subject area in pixels",
    )
    layout.add_argument("--gap", type=float, help="minimum sampled gap in pixels")
    release = sub.add_parser("deliver")
    release.add_argument("deck", type=Path)
    release.add_argument("sequence", type=Path)
    release.add_argument("--slides", type=int, required=True)
    release.add_argument(
        "--match-motion", type=Path, metavar="APPROVED.pptx",
        help="keep a previously reviewed carousel track and timings when changing artwork",
    )
    release.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    try:
        cfg = json.loads(
            args.sequence.read_text(encoding="utf-8-sig"), object_pairs_hook=m.unique
        )
        result = (
            plan(
                cfg,
                args.focus,
                args.mirror,
                args.ms,
                deck=args.deck,
                canvas=args.canvas,
                lane=args.lane,
                gap=args.gap,
                isolate=args.isolate,
            )
            if args.action == "plan"
            else deliver(args.deck, cfg, args.slides, args.out, reference=args.match_motion)
        )
        print(json.dumps(result, indent=2, allow_nan=False))
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        IndexError,
        RuntimeError,
        OverflowError,
        zipfile.BadZipFile,
        m.X.XMLSyntaxError,
    ) as exc:
        sys.exit(f"SpinShift blocked: {exc}")
