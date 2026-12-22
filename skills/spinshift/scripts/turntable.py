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

PROFILE = Path(__file__).resolve().parents[1] / "references" / "handoff.json"


def subjects(cfg):
    m.require(isinstance(cfg, dict) and cfg.get("start", 1) == 1, "start at the cover")
    cast = cfg.get("subjects")
    m.require(isinstance(cast, list) and len(cast) >= 2, "list the main subject on every slide")
    for index, name in enumerate(cast):
        m.require(
            isinstance(name, str) and name.startswith("!!") and name[2:].strip(),
            "use stable !! subject names",
        )
        m.require(
            name not in cast[max(0, index - 2) : index],
            "give adjacent, waiting and exiting subjects distinct identities",
        )
    return cast


def plan(cfg, focus, mirror=False, ms=None):
    cast = subjects(cfg)
    sample = json.loads(PROFILE.read_text(encoding="utf-8"))
    x, y, side = map(m.scalar, focus)
    ox, oy, base, _ = sample["focus"]
    duration = sample["ms"] if ms is None else ms
    m.duration(duration)
    m.require(side > 0, "focus size must be positive")
    k = side / base
    sign = -1 if mirror else 1

    def place(slot):
        u, v, size, angle = sample[slot]
        width = size * k
        return {
            "box": [
                x + sign * (u - ox) * k - width / 2,
                y + (v - oy) * k - width / 2,
                width,
                width,
            ],
            "angle": sign * angle,
        }

    result = {}
    for i, name in enumerate(cast):
        poses = {name: place("focus")}
        row = {"poses": poses}
        if i:
            poses[cast[i - 1]] = place("exit")
            row.update(
                transition={"type": "morph", "ms": duration},
                expect=[cast[i - 1], name],
                stationary=cfg.get("stationary", []),
            )
        if i + 1 < len(cast):
            poses[cast[i + 1]] = place("entry")
        result[str(i + 1)] = row
    return result


def verify(z, cfg, slides):
    cast = subjects(cfg)
    files = m.order(z)
    m.require(
        len(files) == len(cast) == slides,
        "cover every slide, including chapter openers and closing",
    )
    m.require(z.testzip() is None, "damaged archive")
    m.require(len(z.namelist()) == len(set(z.namelist())), "duplicate package entries")
    m.require(not any(n.lower().endswith("vbaproject.bin") for n in z.namelist()), "VBA present")
    size = m.read(z, "ppt/presentation.xml").find(m.P + "sldSz")
    m.require(size is not None, "missing slide dimensions")
    w, h = [int(size.get(k)) / 9525 for k in ("cx", "cy")]
    m.require(min(w, h) > 0, "invalid slide dimensions")
    # Limit alignment tolerances relative to the canvas. Cadence and scale can vary.
    cfg = dict(cfg, px=min(m.scalar(cfg.get("px", min(w, h) * 0.035)), min(w, h) * 0.06))
    audit = carousel.check(z, cfg, adaptive=True)
    info, _ = m.run(z, {})
    m.check_playback(z, info, visible=slides)
    directions = {}
    for i, name in enumerate(cast):
        page = m.read(z, files[i])
        for n in cast[max(0, i - 1) : i + 2]:
            ref = m.resolve(page, n)
            m.require(
                ref.get("hidden", "0").lower() not in ("1", "true", "on"), f"hidden subject {n}"
            )
            x, y, bw, bh, _ = carousel.pose(page, n)
            m.require(
                min(x + bw / 2, w - x + bw / 2, y + bh / 2, h - y + bh / 2) > 0,
                f"off-stage subject {n}",
            )
            if n == name:
                m.require(
                    0 <= x <= w and 0 <= y <= h and max(bw, bh) >= min(w, h) * 0.12,
                    f"slide {i + 1} needs a visible main subject",
                )
                scale = min(bw, bh)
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
                abs(turn) >= 5 and math.hypot(dx, dy) >= max(0.05 * min(w, h), 0.15 * scale),
                row["pair"] + " negligible turn or displacement",
            )
            m.require(directions.setdefault(key, turn) * turn > 0, row["pair"] + " reversed turn")
    return {
        "slides": slides,
        "handoffs": len(audit["pairs"]),
        "scope": "Structural checks only. Review actual playback.",
    }


def deliver(src, cfg, slides, out):
    m.require(src.suffix.lower() == out.suffix.lower() == ".pptx", "use .pptx files")
    data = src.read_bytes()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        report = verify(z, cfg, slides)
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
    layout.add_argument("--focus", type=float, nargs=3, required=True, metavar=("X", "Y", "SIZE"))
    layout.add_argument("--ms", type=int)
    layout.add_argument("--mirror", action="store_true")
    release = sub.add_parser("deliver")
    release.add_argument("deck", type=Path)
    release.add_argument("sequence", type=Path)
    release.add_argument("--slides", type=int, required=True)
    release.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    try:
        cfg = json.loads(args.sequence.read_text(encoding="utf-8-sig"), object_pairs_hook=m.unique)
        result = (
            plan(cfg, args.focus, args.mirror, args.ms)
            if args.action == "plan"
            else deliver(args.deck, cfg, args.slides, args.out)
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
