#!/usr/bin/env python3
"""Build checksum-pinned official Lua outside the source tree; never shipped."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import tarfile
import urllib.request

VERSION = "5.4.7"
SHA256 = "9fbf5e28ef86c69858f6d3d34eccc32e911c1a28b4120ff3e84aaa70cfbf1e30"


def build(directory):
    target = Path(directory).resolve()
    source_root = Path(__file__).resolve().parents[1]
    if target == source_root or source_root in target.parents: raise ValueError("Build Lua outside the project source")
    target.mkdir(parents=True, exist_ok=True)
    archive = target / f"lua-{VERSION}.tar.gz"
    if not archive.exists():
        with urllib.request.urlopen(f"https://www.lua.org/ftp/lua-{VERSION}.tar.gz", timeout=45) as response:
            data = response.read(2_000_001)
        if len(data) > 2_000_000: raise ValueError("Unexpected Lua archive size")
        if hashlib.sha256(data).hexdigest() != SHA256: raise ValueError("Official Lua archive checksum differs")
        archive.write_bytes(data)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != SHA256: raise ValueError("Cached Lua archive checksum differs")
    # Checksum-pinned trusted distribution; data filter additionally rejects links/escapes.
    with tarfile.open(archive) as package: package.extractall(target, filter="data")
    source = target / f"lua-{VERSION}"
    subprocess.run(["make", "generic", "-j2"], cwd=source, check=True, stdout=subprocess.DEVNULL)
    executable = source / "src/lua"
    subprocess.run([str(executable), "-v"], check=True)
    print(executable)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", required=True, help="External build directory; use /tmp or runner temp")
    build(parser.parse_args().directory)
