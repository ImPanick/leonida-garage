"""Actual archive corruption/provenance regressions, with no runtime downloads."""
import base64
import csv
import hashlib
import io
from pathlib import Path
import sys
import tempfile
import tomllib
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from audit_packages import ASSETS, MODULES, REQUIRED, audit, gameplay_paths


class PackagePolicyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        names = REQUIRED | ASSETS | {"gameplay/leonida-garage/" + name for name in MODULES}
        names |= {path.relative_to(ROOT).as_posix() for path in (ROOT / "docs").glob("*.md")}
        names |= {path.relative_to(ROOT).as_posix() for path in (ROOT / "leonida_garage").rglob("*")
                  if path.is_file() and path.suffix in {".py", ".html", ".js", ".css"}}
        cls.source = {name: (ROOT / name).read_bytes() for name in names}
        cls.version = tomllib.loads(cls.source["pyproject.toml"].decode())["project"]["version"]

    def entries(self, kind):
        if kind == "source":
            return {f"leonida-garage-{self.version}/" + name: raw for name, raw in self.source.items()}
        if kind == "gameplay":
            return {f"leonida-garage-{self.version}-gameplay/" + dest: self.source[original]
                    for dest, original in gameplay_paths(self.source).items()}
        dist = f"leonida_garage-{self.version}.dist-info/"
        entries = {name: raw for name, raw in self.source.items() if name.startswith("leonida_garage/")}
        entries |= {dist + "licenses/" + name: self.source[name] for name in ("LICENSE", "NOTICE.md")}
        entries[dist + "METADATA"] = (f"Metadata-Version: 2.4\nName: leonida-garage\nVersion: {self.version}\n"
                                      "License-Expression: MIT\nLicense-File: LICENSE\nLicense-File: NOTICE.md\n\n").encode() + self.source["README.md"]
        entries[dist + "WHEEL"] = b"Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
        entries[dist + "entry_points.txt"] = b"[console_scripts]\nleonida-garage = leonida_garage.__main__:main\n"
        entries[dist + "top_level.txt"] = b"leonida_garage\n"
        self.record(entries)
        return entries

    def record(self, entries):
        name = f"leonida_garage-{self.version}.dist-info/RECORD"
        stream = io.StringIO(); writer = csv.writer(stream)
        for path, raw in sorted(entries.items()):
            if path != name:
                digest = base64.urlsafe_b64encode(hashlib.sha256(raw).digest()).rstrip(b"=").decode()
                writer.writerow((path, "sha256=" + digest, str(len(raw))))
        writer.writerow((name, "", "")); entries[name] = stream.getvalue().encode()

    def inspect(self, entries, kind, mode=0o100644):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / ("fixture.whl" if kind == "wheel" else "fixture.zip")
            with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                pairs = entries.items() if isinstance(entries, dict) else entries
                for name, raw in pairs:
                    item = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
                    item.create_system = 3; item.external_attr = mode << 16
                    archive.writestr(item, raw)
            return audit(path, kind, self.source)

    def test_positive_manifests_and_canonical_notices_for_every_output(self):
        for kind in ("source", "gameplay", "wheel"):
            with self.subTest(kind=kind):
                entries = self.entries(kind); manifest = self.inspect(entries, kind)
                self.assertEqual({row["path"] for row in manifest["members"]}, entries.keys())
                self.assertEqual(len(manifest["notice_paths"]), 4 if kind == "gameplay" else 2)
                for name in manifest["notice_paths"]:
                    self.assertEqual(entries[name], self.source[Path(name).name])

    def test_any_missing_or_changed_notice_is_refused(self):
        for kind in ("source", "gameplay", "wheel"):
            original = self.entries(kind)
            for name in original:
                if Path(name).name not in {"LICENSE", "NOTICE.md"}:
                    continue
                for remove in (True, False):
                    with self.subTest(kind=kind, name=name, remove=remove):
                        entries = dict(original)
                        if remove: del entries[name]
                        else: entries[name] = b"Wrong license/attribution"
                        if kind == "wheel": self.record(entries)
                        with self.assertRaises(ValueError): self.inspect(entries, kind)

    def test_runtime_loader_game_data_and_nested_archives_are_not_admitted(self):
        names = ("ViceHook.dll", "ViceMenu.asi", "game.exe", "native_table.inc", "natives.lua", "native_table_full.json",
                 "pack.rpf", "car.yft", "copied_sdk.zip", "runtime.whl", "unreviewed.txt")
        for kind in ("source", "gameplay", "wheel"):
            for name in names:
                with self.subTest(kind=kind, name=name):
                    entries = self.entries(kind)
                    entries["scripts/leonida-garage/" + name] = b"ASCII payload still forbidden"
                    if kind == "wheel": self.record(entries)
                    with self.assertRaises(ValueError): self.inspect(entries, kind)

    def test_path_duplicate_and_symlink_contamination_is_refused(self):
        entries = self.entries("source")
        for name in ("../NOTICE.md", "/NOTICE.md", "a/../NOTICE.md", "a\\NOTICE.md", "C:/NOTICE.md", "a//NOTICE.md"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.inspect(entries | {name: b"text"}, "source")
        # The ZIP duplicate warning is expected for this intentionally corrupt fixture.
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            with self.assertRaises(ValueError): self.inspect(list(entries.items()) + [next(iter(entries.items()))], "source")
        with self.assertRaises(ValueError): self.inspect(entries, "source", mode=0o120777)

    def test_source_bytes_and_exact_member_inventory_cannot_drift(self):
        entries = self.entries("source"); target = next(name for name in entries if name.endswith("main.lua"))
        entries[target] += b"\n-- Unreviewed change\n"
        with self.assertRaises(ValueError): self.inspect(entries, "source")
        entries = self.entries("source"); del entries[target]
        with self.assertRaises(ValueError): self.inspect(entries, "source")

    def test_wheel_record_and_license_metadata_are_checked_beyond_filename(self):
        dist = f"leonida_garage-{self.version}.dist-info/"
        for name, raw in (("METADATA", b"License-Expression: Proprietary\n"),
                          ("WHEEL", b"Root-Is-Purelib: false\nTag: cp312-linux_x86_64\n"),
                          ("entry_points.txt", b"[console_scripts]\nother = other:main\n")):
            entries = self.entries("wheel"); entries[dist + name] = raw; self.record(entries)
            with self.subTest(name=name), self.assertRaises(ValueError): self.inspect(entries, "wheel")
        entries = self.entries("wheel"); entries[dist + "RECORD"] = b"wrong,,\n"
        with self.assertRaises(ValueError): self.inspect(entries, "wheel")
        entries = self.entries("wheel"); entries[dist + "RECORD"] = entries[dist + "RECORD"].replace(b"sha256=", b"sha512=", 1)
        with self.assertRaises(ValueError): self.inspect(entries, "wheel")

    def test_private_payload_cannot_enter_an_otherwise_valid_archive(self):
        for raw in (b"PRIVATE_DEVELOPMENT_" + b"DOCUMENT", b"binary\0payload", b"ghp_" + b"A" * 36):
            entries = self.entries("source"); target = next(name for name in entries if name.endswith("README.md"))
            entries[target] = raw
            with self.assertRaises(ValueError): self.inspect(entries, "source")

    def test_wheel_regular_modes_preserve_private_checkouts_but_never_allow_links(self):
        for mode in (0o100600, 0o100664):
            self.inspect(self.entries("wheel"), "wheel", mode=mode)
        for mode in (0o120777, 0o040755, 0o106644):
            with self.assertRaises(ValueError): self.inspect(self.entries("wheel"), "wheel", mode=mode)
