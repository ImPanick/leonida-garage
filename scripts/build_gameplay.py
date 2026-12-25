#!/usr/bin/env python3
"""Build only original gameplay text files and license from a guarded clean commit."""
import argparse
from pathlib import Path
import subprocess
import tomllib
import zipfile

from check_public import ROOT
from audit_history import check_secrets
from audit_packages import MODULES, checked_source, gameplay_paths

MEMBERS = MODULES
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]


def build(output):
    subprocess.run(["git", "diff", "--quiet", "HEAD"], cwd=ROOT, check=True)
    if subprocess.check_output(["git", "ls-files", "--others", "--exclude-standard"], cwd=ROOT).strip():
        raise ValueError("Commit all public source before packaging")
    source = checked_source()
    paths = gameplay_paths(source)
    output = Path(output).resolve(); output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as handle, zipfile.ZipFile(handle, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, original in sorted(paths.items()):
            data = source[original]; check_secrets(original, data)
            info = zipfile.ZipInfo(f"leonida-garage-{VERSION}-gameplay/{name}", (2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED; info.external_attr = 0o100644 << 16; info.create_system = 3
            archive.writestr(info, data)
    print(f"Gameplay package: {output}; {len(paths)} reviewed text/SVG files including installed notices; no host binaries or sidecar data")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=f"dist/leonida-garage-{VERSION}-vicehook.zip")
    build(parser.parse_args().output)
