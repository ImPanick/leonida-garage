#!/usr/bin/env python3
"""Check a guarded source ZIP and run its tests in a fresh extraction."""
import argparse
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tempfile
import tomllib
import zipfile

from check_public import ROOT, validate
from audit_history import check_secrets
from audit_packages import audit, report


def verify(path):
    report(audit(path, "source"))
    version=tomllib.loads((ROOT/'pyproject.toml').read_text())['project']['version']
    prefix=f'leonida-garage-{version}/'
    with zipfile.ZipFile(path) as archive:
        if archive.testzip() is not None: raise ValueError('Source ZIP CRC failed')
        seen=set()
        for item in archive.infolist():
            if not item.filename.startswith(prefix): raise ValueError('Unexpected archive root')
            name=item.filename.removeprefix(prefix)
            if name in seen or PurePosixPath(name).is_absolute() or '..' in PurePosixPath(name).parts: raise ValueError('Duplicate/unsafe source path')
            data=archive.read(item); validate(name,data,format(item.external_attr>>16,'o')); check_secrets(name,data); seen.add(name)
        with tempfile.TemporaryDirectory(prefix='garage-source-check-') as directory:
            archive.extractall(directory)
            extracted=Path(directory)/prefix.removesuffix('/')
            env={**os.environ}; env.pop('PYTHONPATH',None)
            subprocess.run([sys.executable,'-m','unittest','discover','-s','tests','-v'],cwd=extracted,env=env,check=True,timeout=120)
            subprocess.run([sys.executable,'-m','leonida_garage','--version'],cwd=extracted,env=env,check=True)
            if env.get('GARAGE_LUA'):
                subprocess.run([env['GARAGE_LUA'],'tests/lua/test_gameplay.lua'],cwd=extracted,env=env,check=True,timeout=30)
    print(f'Clean source: {len(seen)} guarded source files; extracted entry point and tests passed')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('--archive',required=True)
    verify(parser.parse_args().archive)
