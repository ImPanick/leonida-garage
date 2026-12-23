#!/usr/bin/env python3
"""Build only original gameplay text files and license from a guarded clean commit."""
import argparse
from pathlib import Path
import subprocess
import tomllib
import zipfile

from check_public import ASSETS, ROOT, staged_files
from audit_history import check_secrets

MEMBERS = {"main.lua", "core.lua", "schema.lua", "codec.lua", "vicehook.lua", "manifest.ini"}
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]


def build(output):
    subprocess.run(["git", "diff", "--quiet", "HEAD"], cwd=ROOT, check=True)
    if subprocess.check_output(["git", "ls-files", "--others", "--exclude-standard"], cwd=ROOT).strip():
        raise ValueError("Commit all public source before packaging")
    source = {name: data for name, data, _ in staged_files()}
    paths = {f"gameplay/leonida-garage/{name}": f"scripts/leonida-garage/{name}" for name in MEMBERS}
    paths.update({"LICENSE": "LICENSE", "README.md": "README.md"})
    paths.update({name: name for name in ASSETS})
    paths.update({name: name for name in source if name.startswith("docs/")})
    # Refuse unexpected files even if someone broadens the public source allowlist.
    gameplay = {name for name in source if name.startswith("gameplay/")}
    if gameplay != {"gameplay/leonida-garage/" + name for name in MEMBERS}: raise ValueError("Gameplay source differs from explicit package allowlist")
    output = Path(output).resolve(); output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as handle, zipfile.ZipFile(handle, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for original, name in sorted(paths.items()):
            data = source[original]; check_secrets(original, data)
            info = zipfile.ZipInfo(f"leonida-garage-{VERSION}-gameplay/{name}", (2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED; info.external_attr = 0o100644 << 16; info.create_system = 3
            archive.writestr(info, data)
    print(f"Gameplay package: {output}; {len(paths)} original text files; no host binaries or sidecar data")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=f"dist/leonida-garage-{VERSION}-vicehook.zip")
    build(parser.parse_args().output)
