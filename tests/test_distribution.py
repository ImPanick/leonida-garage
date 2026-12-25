import importlib.util
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("guard", ROOT / "scripts/check_public.py")
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)
sys.path.insert(0, str(ROOT / "scripts"))
from audit_history import check_secrets


class DistributionTests(unittest.TestCase):
    def test_public_guard_rejects_private_renamed_and_binary_files(self):
        marker = b"PRIVATE_DEVELOPMENT_" + b"DOCUMENT"
        cases = [(".development/vision.md", b"private", "100644"), ("docs/renamed.md", marker, "100644"),
                 ("docs/data.sqlite3-wal", b"data", "100644"), ("docs/alias.md", b"target", "120000"),
                 ("docs/data.txt", b"SQLite format 3", "100644"), ("docs/binary.txt", b"\0", "100644"),
                 ("docs/../outside.py", b"text", "100644"), ("docs/binary.txt", b"\xff", "100644"),
                 ("docs/history.bundle", b"bundle", "100644"), (".github/workflows/private.yml", b"private", "100644")]
        cases.append(("gameplay/another-mod/main.lua", b"print('other')", "100644"))
        cases.extend(("docs/" + name, b"ASCII payload", "100644") for name in
                     ("ViceHook.dll", "ViceMenu.asi", "game.exe", "pack.rpf", "car.ytd", "runtime.whl", "copied_sdk.tar.gz"))
        cases.append(("tests/lua/natives.lua", b"-- generated SDK table", "100644"))
        cases.extend(("docs/renamed.md", raw, "100644") for raw in (b"MZplain", b"PK\x03\x04archive", b"\x7fELFbinary"))
        cases.append(("docs/.git/config.md", b"private local metadata", "100644"))
        for body in (b'<script/>', b'<image href="https://example.invalid/picture.png"/>', b'<path fill="url(https://example.invalid/paint)"/>'):
            cases.append(("assets/banner.svg", b'<svg xmlns="http://www.w3.org/2000/svg" role="img"><title>Original</title>' + body + b'</svg>', "100644"))
        cases.append(("assets/banner.svg", b'<?xml-stylesheet href="https://example.invalid/style.css"?><svg/>', "100644"))
        cases.append(("assets/unknown.svg", b'<svg/>', "100644"))
        cases.extend(("gameplay/leonida-garage/" + name, b"{}", "100644") for name in
                     ("garage-ledger.json", "garage-import.json", "garage-export.json", "garage-backup.json", "garage-quarantine-test.json", "garage-preupgrade-test.json", "store.json.bad"))
        for name, data, mode in cases:
            with self.subTest(name=name), self.assertRaises(ValueError):
                guard.validate(name, data, mode)
        guard.validate("docs/USER_GUIDE.md", b"public user documentation")
        for name in guard.ASSETS:
            guard.validate(name, (ROOT / name).read_bytes())

    def test_public_credential_scan_rejects_known_token_and_key_shapes(self):
        for data in (b"ghp_" + b"A" * 36, b"github_pat_" + b"A" * 50, b"AKIA" + b"A" * 16,
                     b"-----BEGIN " + b"OPENSSH PRIVATE KEY-----"):
            with self.assertRaises(ValueError): check_secrets("synthetic-test", data)
        check_secrets("ordinary-source", b"Original synthetic data; no credentials.")

    def test_independent_source_install_update_remove_preserves_data(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); installed = root / "installation"; data = root / "personal-data"
            def copy_source():
                shutil.copytree(ROOT / "leonida_garage", installed / "leonida_garage", ignore=shutil.ignore_patterns("__pycache__"))
            def launch(*args):
                return subprocess.run([sys.executable, "-m", "leonida_garage", "--data-dir", str(data), *args],
                                      cwd=installed, capture_output=True, text=True, timeout=10, check=True)
            copy_source(); launch("init")
            original = (data / "garage.sqlite3").read_bytes()
            shutil.rmtree(installed); copy_source(); launch("status")
            self.assertEqual((data / "garage.sqlite3").read_bytes(), original)
            shutil.rmtree(installed)
            self.assertTrue((data / "garage.sqlite3").is_file())
