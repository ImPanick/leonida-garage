#!/usr/bin/env python3
"""Build a deterministic public ZIP from a clean, committed, guarded source tree."""
import argparse
from pathlib import Path
import subprocess
import tomllib
import zipfile

from check_public import ROOT, staged_files
from audit_packages import checked_source
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]


def build(output):
    for command in (["git", "diff", "--quiet", "HEAD"], ["git", "diff", "--cached", "--quiet"],
                    ["git", "diff", "--quiet"]):
        subprocess.run(command, cwd=ROOT, check=True)
    untracked = subprocess.check_output(["git", "ls-files", "--others", "--exclude-standard"], cwd=ROOT)
    if untracked.strip():
        raise ValueError("Commit all public source files before building")
    entries = list(staged_files())  # Validate every byte before creating output.
    checked_source({name: data for name, data, _ in entries})
    output = Path(output).absolute()
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as handle, zipfile.ZipFile(handle, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data, mode in sorted(entries):
            info = zipfile.ZipInfo(f"leonida-garage-{VERSION}/" + name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (int(mode, 8) << 16)
            info.create_system = 3
            archive.writestr(info, data)
    print(f"Public archive: {output} ({len(entries)} checked source files)")


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--output", default=f"dist/leonida-garage-{VERSION}-source.zip")
    try:
        build(args.parse_args().output)
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        args.exit(1, f"Archive refused: {exc}\n")
