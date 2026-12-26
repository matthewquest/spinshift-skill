"""Build the user ZIP from the same runtime files the installed diagnostic checks."""

import argparse
import io
import re
import runpy
import zipfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
SKILL = TOOLS.parent / "skills" / "spinshift"


def build(destination):
    doctor = runpy.run_path(str(SKILL / "scripts/doctor.py"))
    version = doctor["skill_version"](SKILL)
    if not re.fullmatch(r"\d+\.\d+\.\d+(?:-rc\.\d+)?", version):
        raise ValueError("Expected a release version in SKILL.md")
    name = f"SpinShift-{version}"
    content = {"START.txt": TOOLS / "START.txt"}
    for relative in sorted(doctor["RUNTIME_FILES"]):
        path = SKILL / relative
        if path.resolve() != path or not path.is_file():
            raise ValueError(f"Missing or linked runtime file: {relative}")
        content["spinshift/" + relative] = path
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for entry, path in content.items():
            info = zipfile.ZipInfo(f"{name}/{entry}")
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(
                info, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED
            )
    destination.mkdir(parents=True, exist_ok=True)
    output = destination / (name + ".zip")
    with output.open("xb") as handle:
        handle.write(buffer.getvalue())
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="Output directory")
    args = parser.parse_args()
    try:
        print(build(args.destination))
    except (OSError, ValueError) as error:
        parser.error(str(error))
