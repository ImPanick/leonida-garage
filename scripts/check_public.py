#!/usr/bin/env python3
"""Validate the entire staged public tree; shared by hook and archive builder."""
from pathlib import Path, PurePosixPath
import subprocess
import sys
import re
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
FILES = {".gitignore", ".gitattributes", ".githooks/pre-commit", ".github/workflows/ci.yml", "README.md", "LICENSE", "NOTICE.md", "pyproject.toml", "requirements-ci.txt", "requirements-browser.txt"}
ASSETS = {"assets/" + name for name in ("banner.svg", "status-experimental.svg", "status-ci.svg", "status-runtime.svg", "status-sdk.svg")}
FILES |= ASSETS
DIRECTORIES = {"leonida_garage", "docs", "tests", "scripts", "gameplay"}
GAMEPLAY = {"gameplay/leonida-garage/" + name for name in ("main.lua", "core.lua", "schema.lua", "codec.lua", "vicehook.lua", "manifest.ini")}
PRIVATE_MARKER = b"PRIVATE_DEVELOPMENT_" + b"DOCUMENT"
FORBIDDEN_SUFFIXES = {
    ".db", ".sqlite", ".sqlite3", ".zip", ".bundle", ".pyc", ".log", ".whl", ".tar", ".gz", ".7z", ".rar",
    ".exe", ".dll", ".asi", ".so", ".dylib", ".a", ".lib", ".pdb", ".obj", ".o", ".luac",
    ".rpf", ".rsc", ".ytd", ".ydr", ".yft", ".ymap", ".ysc", ".xex", ".xvc", ".iso", ".img", ".pak", ".dat", ".bin",
}
TEXT_SUFFIXES = {"leonida_garage": {".py", ".html", ".js", ".css"}, "docs": {".md"}, "tests": {".py", ".lua"}, "scripts": {".py"}}


def validate_svg(name, data):
    """Only original, self-contained vector shapes/text; no active or remote content."""
    if len(data) > 128 * 1024 or b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper() or b"<?" in data:
        raise ValueError(f"Oversized or entity-bearing SVG: {name}")
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        raise ValueError(f"Invalid SVG: {name}") from None
    namespace = "{http://www.w3.org/2000/svg}"
    allowed = {namespace + tag for tag in ("svg", "title", "desc", "defs", "linearGradient", "stop", "clipPath", "g", "path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "text")}
    if root.tag != namespace + "svg" or root.get("role") != "img" or not root.findtext(namespace + "title"):
        raise ValueError(f"SVG needs a descriptive image title: {name}")
    for node in root.iter():
        if node.tag not in allowed:
            raise ValueError(f"Unsupported SVG element: {name}")
        for attr, value in node.attrib.items():
            key = attr.rsplit("}", 1)[-1].lower()
            if attr.startswith("{") or key.startswith("on") or key in {"href", "src", "style"}:
                raise ValueError(f"Active or linked SVG content: {name}")
            if key == "font-family" and value not in {"sans-serif", "serif", "monospace"}:
                raise ValueError(f"SVG uses an external/custom font: {name}")
            for target in re.findall(r"url\s*\((.*?)\)", value, re.I):
                if not re.fullmatch(r"#[A-Za-z][A-Za-z0-9_.-]*", target):
                    raise ValueError(f"External SVG resource: {name}")


def validate(name: str, data: bytes, mode: str = "100644") -> None:
    path = PurePosixPath(name)
    if (not name or path.as_posix() != name or path.is_absolute() or ".." in path.parts or "\\" in name or ":" in name
            or not (name in FILES or path.parts[0] in DIRECTORIES)):
        raise ValueError(f"Not a public source path: {name}")
    if any(part.startswith((".development", ".env", "__pycache__")) for part in path.parts):
        raise ValueError(f"Private/generated path: {name}")
    if name not in FILES and any(part.startswith(".") for part in path.parts):
        raise ValueError(f"Unapproved hidden source path: {name}")
    if path.name.lower().startswith(("garage-ledger", "garage-backup", "garage-quarantine", "garage-preupgrade", "garage-export", "garage-import", "store.json")):
        raise ValueError(f"Private gameplay sidecar file: {name}")
    if path.parts[0] == "gameplay" and name not in GAMEPLAY:
        raise ValueError(f"Not an original gameplay module: {name}")
    if path.suffix.lower() in FORBIDDEN_SUFFIXES or ".sqlite" in path.name.lower():
        raise ValueError(f"Unapproved data/archive/native binary: {name}")
    if path.parts[0] in TEXT_SUFFIXES and path.suffix not in TEXT_SUFFIXES[path.parts[0]]:
        raise ValueError(f"Unapproved source file class: {name}")
    if path.name.lower() in {"natives.h", "native_table.inc", "natives.lua", "luanatives.h", "native_table_full.json"}:
        raise ValueError(f"Unapproved generated SDK/NativeDB material: {name}")
    if mode not in {"100644", "100755"}:
        raise ValueError(f"Symlink or unsupported file mode: {name}")
    if PRIVATE_MARKER in data or data.startswith(b"SQLite format 3"):
        raise ValueError(f"Private document or database contents: {name}")
    if data.startswith((b"MZ", b"\x7fELF", b"PK\x03\x04", b"\x1f\x8b", b"Rar!", b"7z\xbc\xaf\x27\x1c")):
        raise ValueError(f"Renamed binary/archive payload: {name}")
    try:
        data.decode("utf-8")
    except UnicodeError:
        raise ValueError(f"Non-text file in public source: {name}") from None
    if b"\0" in data:
        raise ValueError(f"Binary contents in public source: {name}")
    if name in ASSETS:
        validate_svg(name, data)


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
