#!/usr/bin/env python3
"""Validate the entire staged public tree; shared by hook and archive builder."""
from pathlib import Path, PurePosixPath
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
FILES = {".gitignore", ".gitattributes", ".githooks/pre-commit", ".github/workflows/ci.yml", "README.md", "LICENSE", "pyproject.toml", "requirements-ci.txt", "requirements-browser.txt"}
DIRECTORIES = {"leonida_garage", "docs", "tests", "scripts", "gameplay"}
GAMEPLAY = {"gameplay/leonida-garage/" + name for name in ("main.lua", "core.lua", "schema.lua", "codec.lua", "vicehook.lua", "manifest.ini")}
PRIVATE_MARKER = b"PRIVATE_DEVELOPMENT_" + b"DOCUMENT"


def validate(name: str, data: bytes, mode: str = "100644") -> None:
    path = PurePosixPath(name)
    if (path.is_absolute() or ".." in path.parts or "\\" in name
            or not (name in FILES or path.parts[0] in DIRECTORIES)):
        raise ValueError(f"Not a public source path: {name}")
    if any(part.startswith((".development", ".env", "__pycache__")) for part in path.parts):
        raise ValueError(f"Private/generated path: {name}")
    if path.name.lower().startswith(("garage-ledger", "garage-backup", "garage-quarantine", "garage-preupgrade", "garage-export", "garage-import", "store.json")):
        raise ValueError(f"Private gameplay sidecar file: {name}")
    if path.parts[0] == "gameplay" and name not in GAMEPLAY:
        raise ValueError(f"Not an original gameplay module: {name}")
    if path.suffix.lower() in {".db", ".sqlite", ".sqlite3", ".zip", ".bundle", ".pyc", ".log"} or ".sqlite" in path.name.lower():
        raise ValueError(f"Data/archive file: {name}")
    if mode not in {"100644", "100755"}:
        raise ValueError(f"Symlink or unsupported file mode: {name}")
    if PRIVATE_MARKER in data or data.startswith(b"SQLite format 3"):
        raise ValueError(f"Private document or database contents: {name}")
    try:
        data.decode("utf-8")
    except UnicodeError:
        raise ValueError(f"Non-text file in public source: {name}") from None
    if b"\0" in data:
        raise ValueError(f"Binary contents in public source: {name}")


def staged_files():
    output = subprocess.check_output(["git", "ls-files", "--stage", "-z"], cwd=ROOT)
    for entry in output.split(b"\0"):
        if not entry:
            continue
        meta, raw_name = entry.split(b"\t", 1)
        mode, oid, stage = meta.decode().split()
        if stage != "0":
            raise ValueError("Unresolved merge in source tree")
        name = raw_name.decode("utf-8")
        data = subprocess.check_output(["git", "cat-file", "blob", oid], cwd=ROOT)
        validate(name, data, mode)
        yield name, data, mode


if __name__ == "__main__":
    try:
        count = sum(1 for _ in staged_files())
        print(f"Public source guard: {count} files checked")
    except (ValueError, subprocess.CalledProcessError) as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
