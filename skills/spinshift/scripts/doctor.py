#!/usr/bin/env python3
"""Offline diagnostic for SpinShift. No deck, account, external service or installation needed."""

import io
import json
import sys
import zipfile
from pathlib import Path

sys.dont_write_bytecode = True


RUNTIME_FILES = [
    "SKILL.md",
    "agents/openai.yaml",
    "requirements.txt",
    "requirements-outlines.txt",
    "scripts/doctor.py",
    "scripts/motion.py",
    "scripts/carousel.py",
    "scripts/turntable.py",
    "scripts/reading.py",
    "scripts/text_layout.py",
    "scripts/placement.py",
    "scripts/orbit.py",
    "scripts/continuity.py",
    "scripts/outline.py",
    "scripts/whole.py",
    "references/handoff.json",
    "scripts/sweep.py",
    *(
        "references/" + n + ".md"
        for n in ("movement", "rotation", "review", "native", "source", "story-design")
    ),
]


def skill_version(root):
    header = (root / "SKILL.md").read_text(encoding="utf-8").split("---", 2)[1]
    return next(
        (
            line.split(":", 1)[1].strip().strip('"')
            for line in header.splitlines()
            if line.strip().startswith("version:")
        ),
        "unknown",
    )


def probe():
    root = Path(__file__).resolve().parent.parent
    missing = [s for s in RUNTIME_FILES if not (root / s).is_file()]
    out = {
        "python": ".".join(map(str, sys.version_info[:3])),
        "missing_files": missing,
        "native_write": False,
        "optional_overlap_check": False,
        "optional_picture_outlines": False,
        "scope": "Local motion helpers only. Deck authoring, image tools and PowerPoint playback are separate.",
    }
    if not missing:
        out["version"] = skill_version(root)
    if missing:
        out["action"] = "Restore the complete skill directory from the release archive."
        return out
    if sys.version_info < (3, 9):
        out["action"] = "Use Python 3.9 or newer in the presentation environment."
        return out
    try:
        from PIL import Image, ImageChops  # noqa: F401 - exercise the sampler imports
        from PIL.Image import Resampling, Transform  # noqa: F401 - Pillow 9.1+

        out["optional_overlap_check"] = True
    except (ImportError, OSError):
        out["optional_note"] = (
            "Pillow 9.1+ unavailable. Check overlaps in rendered frames."
        )
    if out["optional_overlap_check"]:
        try:
            import cv2
            import numpy as np

            out["optional_picture_outlines"] = bool(
                cv2.convexHull(np.array([[0, 0], [0, 1], [1, 0]], dtype="float32")).size
            )
        except (ImportError, OSError, AttributeError):
            pass
    if not out["optional_picture_outlines"]:
        out["outline_note"] = (
            "Use transparent artwork or intact frames. For automatic outlines add Pillow and opencv-python-headless in an isolated environment."
        )
    try:
        from lxml import etree

        out["lxml"] = ".".join(map(str, etree.LXML_VERSION[:3]))
    except (ImportError, OSError):
        out["action"] = (
            "Try the presentation runtime's Python with lxml, or an isolated environment with lxml. No packages installed."
        )
        return out
    sys.path.insert(0, str(root / "scripts"))
    import motion as m

    import turntable

    # Use the shipped geometry, caption staging and delivery checks, in memory.
    def pair(changed):
        blob = io.BytesIO()
        with zipfile.ZipFile(blob, "w") as w:
            w.writestr(
                "ppt/presentation.xml",
                f'<p:presentation xmlns:p="{m.NS["p"]}" xmlns:r="{m.NS["r"]}">'
                '<p:sldIdLst><p:sldId r:id="A"/><p:sldId r:id="B"/></p:sldIdLst>'
                '<p:sldSz cx="12192000" cy="6858000"/></p:presentation>',
            )
            w.writestr(
                "ppt/_rels/presentation.xml.rels",
                '<Relationships><Relationship Id="A" Type="test/slide" Target="slides/slide1.xml"/>'
                '<Relationship Id="B" Type="test/slide" Target="slides/slide2.xml"/></Relationships>',
            )
            for i in (1, 2):
                name = f"ppt/slides/slide{i}.xml"
                page = f"""<p:sld xmlns:p="{m.NS["p"]}" xmlns:a="{m.NS["a"]}">
                  <p:cSld><p:spTree>
                    <p:sp><p:nvSpPr><p:cNvPr id="2" name="!!item{i}"/></p:nvSpPr>
                      <p:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="952500" cy="952500"/></a:xfrm></p:spPr>
                    </p:sp>
                    <p:sp><p:nvSpPr><p:cNvPr id="3" name="Title"/></p:nvSpPr>
                      <p:spPr><a:xfrm><a:off x="7620000" y="2857500"/><a:ext cx="2857500" cy="762000"/></a:xfrm></p:spPr>
                      <p:txBody><a:bodyPr/><a:p><a:r><a:t>Item {i}</a:t></a:r></a:p></p:txBody>
                    </p:sp>
                  </p:spTree></p:cSld></p:sld>"""
                w.writestr(name, changed.get(name, page))
        blob.seek(0)
        return blob

    cfg = {"subjects": ["!!item1", "!!item2"], "purposes": ["Compare two items."]}
    base = pair({})
    plan = turntable.plan(cfg, [350, 360, 520], deck=base, lane=[0, 660])
    with zipfile.ZipFile(base) as original:
        _, changed = m.run(original, plan, write=True)
    with zipfile.ZipFile(pair(changed)) as saved:
        rows, _ = m.run(saved, plan)
        m.check_playback(saved, rows, 2, "manual")
        result = turntable.verify(saved, cfg, 2)
        out["native_write"] = all(
            result[k] == 1
            for k in ("continuous_handoffs", "circular_handoffs", "text_entries", "text_exits")
        )
        if not out["native_write"]:
            out["action"] = "Restore a clean skill directory and check the motion helpers again."
    return out


if __name__ == "__main__":
    try:
        report = probe()
    except (Exception, SystemExit) as exc:
        report = {
            "native_write": False,
            "error": type(exc).__name__,
            "action": "Check Python and restore a clean skill directory. No user files were changed.",
        }
    print(json.dumps(report, indent=2))
    sys.exit(0 if report["native_write"] else 1)
