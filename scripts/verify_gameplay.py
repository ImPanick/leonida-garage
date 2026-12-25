#!/usr/bin/env python3
"""Validate a gameplay ZIP and exercise extracted install/update/remove with a fixture."""
import argparse
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import tempfile
import zipfile

from build_gameplay import MEMBERS, VERSION
from check_public import ASSETS, ROOT, validate
from audit_history import check_secrets
from audit_packages import audit, gameplay_paths, checked_source, report


def verify(path):
    lua = os.environ.get("GARAGE_LUA")
    if not lua: raise ValueError("Set GARAGE_LUA to Lua 5.4.7; gameplay tests cannot be inferred")
    report(audit(path, "gameplay"))
    paths = gameplay_paths(checked_source())
    prefix = f"leonida-garage-{VERSION}-gameplay/"
    with zipfile.ZipFile(path) as archive:
        if archive.testzip() is not None: raise ValueError("Gameplay ZIP CRC failed")
        seen = set()
        for item in archive.infolist():
            if not item.filename.startswith(prefix): raise ValueError("Unexpected package root")
            relative = item.filename.removeprefix(prefix)
            if relative in seen or PurePosixPath(relative).is_absolute() or ".." in PurePosixPath(relative).parts:
                raise ValueError("Duplicate or unsafe package path")
            source = paths.get(relative)
            if source is None:
                raise ValueError("Unexpected package member")
            raw = archive.read(item)
            validate(source, raw, format(item.external_attr >> 16, "o")); check_secrets(source, raw)
            if raw != (ROOT / source).read_bytes(): raise ValueError("Package differs from audited source")
            seen.add(relative)
        if not {"scripts/leonida-garage/" + name for name in MEMBERS} <= seen: raise ValueError("Incomplete mod package")
        if not ASSETS <= seen: raise ValueError("README artwork missing from mod package")
        with tempfile.TemporaryDirectory(prefix="garage-mod-lifecycle-") as directory:
            root = Path(directory); archive.extractall(root)
            mod = root / prefix / "scripts/leonida-garage"
            subprocess.run([lua, "tests/lua/package_lifecycle.lua", str(mod), "--shipped"], cwd=ROOT, check=True, timeout=30)
            subprocess.run([lua, "tests/lua/package_lifecycle.lua", str(mod)], cwd=ROOT, check=True, timeout=30)
            data = {p.name: p.read_bytes() for p in mod.glob("*.json")}
            if "garage-ledger.json" not in data or "garage-export.json" not in data: raise ValueError("Entry point did not persist/export")
            # Updating only owned code retains personal files exactly.
            for name in MEMBERS | {"LICENSE", "NOTICE.md"}:
                (mod / name).write_bytes(archive.read(prefix + "scripts/leonida-garage/" + name))
            subprocess.run([lua, "tests/lua/package_lifecycle.lua", str(mod), "--retained"], cwd=ROOT, check=True, timeout=30)
            if any((mod / name).read_bytes() != raw for name, raw in data.items()): raise ValueError("Update changed personal data")
            backup = root / "personal-backup"; backup.mkdir()
            for name in data: shutil.copy2(mod / name, backup / name)
            shutil.rmtree(mod)
            if any((backup / name).read_bytes() != raw for name, raw in data.items()): raise ValueError("Uninstall lost the independent backup")
    print(f"Gameplay ZIP: {len(seen)} guarded text files; extracted entry, update and backup/uninstall passed with synthetic host")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--archive", required=True)
    verify(parser.parse_args().archive)
