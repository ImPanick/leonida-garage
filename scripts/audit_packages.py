#!/usr/bin/env python3
"""Audit actual source/gameplay ZIPs and the pure-Python wheel; print their inventory."""
import argparse
import base64
import csv
from email.parser import BytesParser
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import tomllib
import zipfile

from audit_history import check_secrets
from check_public import ASSETS, ROOT, PRIVATE_MARKER, staged_files, validate

MODULES = {"main.lua", "core.lua", "schema.lua", "codec.lua", "vicehook.lua", "manifest.ini"}
NOTICES = {"LICENSE", "NOTICE.md"}
REQUIRED = NOTICES | {"README.md", "docs/RELEASE_POLICY.md", "pyproject.toml"}


def checked_source(source=None):
    source = dict(source) if source is not None else {name: data for name, data, _ in staged_files()}
    if not REQUIRED <= source.keys():
        raise ValueError("Source lacks required license, notice or release policy")
    for name, raw in source.items():
        validate(name, raw)
        check_secrets(name, raw)
    return source


def gameplay_paths(source):
    """Destination -> original source: notices also travel inside the installed folder."""
    modules = {"gameplay/leonida-garage/" + name for name in MODULES}
    if {name for name in source if name.startswith("gameplay/")} != modules:
        raise ValueError("Gameplay source differs from explicit six-module allowlist")
    paths = {"scripts/leonida-garage/" + name: "gameplay/leonida-garage/" + name for name in MODULES}
    paths.update({name: name for name in NOTICES | {"README.md"} | ASSETS})
    paths.update({name: name for name in source if name.startswith("docs/")})
    paths.update({"scripts/leonida-garage/" + name: name for name in NOTICES})
    if not set(paths.values()) <= source.keys():
        raise ValueError("Gameplay package lacks original art or notices")
    return paths


def _read(archive, kind):
    files, size = {}, 0
    if len(archive.infolist()) > 512:
        raise ValueError("Package member count exceeds reviewed bound")
    for item in archive.infolist():
        name, path = item.filename, PurePosixPath(item.filename)
        if (not name or name in files or path.as_posix() != name or path.is_absolute()
                or ".." in path.parts or "\\" in name or ":" in name or item.is_dir()):
            raise ValueError("Duplicate or unsafe package member")
        mode = item.external_attr >> 16
        # setuptools preserves a private checkout's 0600, while wheel's RECORD
        # writer uses 0664. These remain regular files, never symlinks/loaders.
        modes = {0o100644, 0o100755} | ({0o100600, 0o100664} if kind == "wheel" else set())
        if mode not in modes or item.flag_bits & 1:
            raise ValueError("Symlink, encrypted or unsupported package member")
        size += item.file_size
        if item.file_size > 2 * 1024 * 1024 or size > 8 * 1024 * 1024:
            raise ValueError("Package size exceeds reviewed bound")
        raw = archive.read(item)  # Includes ZIP CRC verification, within bounds above.
        try:
            raw.decode("utf-8")
        except UnicodeError:
            raise ValueError("Non-text package payload") from None
        if b"\0" in raw or PRIVATE_MARKER in raw:
            raise ValueError("Private or binary package payload")
        check_secrets(name, raw)
        files[name] = raw
    return files


def _same(actual, expected):
    if actual.keys() != expected.keys():
        raise ValueError("Package member inventory differs from positive allowlist")
    for name, raw in expected.items():
        if actual[name] != raw:
            raise ValueError(f"Package content differs from audited source: {name}")


def _wheel(files, source, version):
    dist = f"leonida_garage-{version}.dist-info/"
    runtime = {name: raw for name, raw in source.items() if name.startswith("leonida_garage/")}
    if not runtime or any(PurePosixPath(name).suffix not in {".py", ".html", ".js", ".css"} for name in runtime):
        raise ValueError("Unapproved runtime source")
    expected = runtime | {dist + "licenses/" + name: source[name] for name in NOTICES}
    expected[dist + "top_level.txt"] = b"leonida_garage\n"
    expected[dist + "entry_points.txt"] = b"[console_scripts]\nleonida-garage = leonida_garage.__main__:main\n"
    generated = {dist + name for name in ("METADATA", "WHEEL", "RECORD")}
    if files.keys() != expected.keys() | generated:
        raise ValueError("Wheel contains unexpected members or lacks license/notice")
    _same({name: files[name] for name in expected}, expected)
    meta = BytesParser().parsebytes(files[dist + "METADATA"])
    if (meta.get_all("Name") != ["leonida-garage"] or meta.get_all("Version") != [version]
            or meta.get_all("License-Expression") != ["MIT"]
            or sorted(meta.get_all("License-File", [])) != sorted(NOTICES)
            or meta.get_payload(decode=True).decode("utf-8").strip() != source["README.md"].decode().strip()):
        raise ValueError("Wheel license/project metadata differs from reviewed configuration")
    wheel = BytesParser().parsebytes(files[dist + "WHEEL"])
    if wheel.get_all("Root-Is-Purelib") != ["true"] or wheel.get_all("Tag") != ["py3-none-any"]:
        raise ValueError("Wheel is not the reviewed pure-Python output")
    record_name = dist + "RECORD"
    rows = list(csv.reader(io.StringIO(files[record_name].decode())))
    if len(rows) != len(files) or any(len(row) != 3 for row in rows) or {row[0] for row in rows} != files.keys():
        raise ValueError("Wheel RECORD inventory is incomplete or duplicated")
    for name, digest, length in rows:
        if name == record_name:
            if digest or length:
                raise ValueError("Wheel RECORD cannot attest its own digest")
        else:
            expected_hash = "sha256=" + base64.urlsafe_b64encode(hashlib.sha256(files[name]).digest()).rstrip(b"=").decode()
            if digest != expected_hash or length != str(len(files[name])):
                raise ValueError("Wheel RECORD digest/size mismatch")
    return [dist + "licenses/" + name for name in sorted(NOTICES)]


def audit(path, kind, source=None):
    source = checked_source(source)
    version = tomllib.loads(source["pyproject.toml"].decode())["project"]["version"]
    path = Path(path)
    with zipfile.ZipFile(path) as archive:
        files = _read(archive, kind)
    if kind == "source":
        prefix = f"leonida-garage-{version}/"
        _same(files, {prefix + name: raw for name, raw in source.items()})
        notice_paths = [prefix + name for name in sorted(NOTICES)]
    elif kind == "gameplay":
        prefix = f"leonida-garage-{version}-gameplay/"
        _same(files, {prefix + name: source[original] for name, original in gameplay_paths(source).items()})
        notice_paths = [prefix + folder + name for folder in ("", "scripts/leonida-garage/") for name in sorted(NOTICES)]
    elif kind == "wheel":
        notice_paths = _wheel(files, source, version)
    else:
        raise ValueError("Unknown reviewed package kind")
    return {"kind": kind, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "notice_paths": notice_paths,
            "members": [{"path": name, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()} for name, raw in sorted(files.items())]}


def report(manifest):
    print("Package audit: " + json.dumps(manifest, sort_keys=True, separators=(",", ":")), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kind", choices=("source", "gameplay", "wheel"), required=True)
    parser.add_argument("--archive", required=True)
    args = parser.parse_args()
    report(audit(args.archive, args.kind))
