#!/usr/bin/env python3
"""Check a locally built wheel offline in an isolated temporary environment."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile
from audit_packages import audit, report


def check(wheel):
    wheel = Path(wheel).resolve(strict=True)
    report(audit(wheel, "wheel"))
    with zipfile.ZipFile(wheel) as archive:
        if archive.testzip() is not None: raise ValueError('Wheel CRC check failed')
        for name in archive.namelist():
            data = archive.read(name)
            if '.development' in name or '.sqlite' in name or (b'PRIVATE_DEVELOPMENT_' + b'DOCUMENT') in data:
                raise ValueError('Private data found in wheel')
        for name in ('index.html','app.js','collector.js','style.css'):
            assert 'leonida_garage/static/' + name in archive.namelist(), name
    with tempfile.TemporaryDirectory(prefix='garage-wheel-check-') as folder:
        folder = Path(folder); venv, data = folder/'venv', folder/'personal-data'
        subprocess.run([sys.executable,'-m','venv',str(venv)], check=True, capture_output=True)
        python = venv/('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
        env = {**os.environ,'PIP_DISABLE_PIP_VERSION_CHECK':'1','PIP_NO_CACHE_DIR':'1'}
        env.pop('PYTHONPATH',None)
        def run(*args):
            result = subprocess.run([str(python),*map(str,args)], cwd=folder, env=env, text=True, capture_output=True, timeout=30)
            if result.returncode: raise RuntimeError(result.stderr)
            return result.stdout
        def cli(*args): return json.loads(run('-m','leonida_garage','--data-dir',data,*args))
        def fixture(name,value):
            path=folder/name; path.write_text(json.dumps(value),encoding='utf-8'); return path
        run('-m','pip','install','--no-index','--no-deps',wheel)
        garage=cli('resource-add','garage','--input',fixture('garage.json',{'name':'Installed original garage','capacity':2}))
        model=cli('resource-add','catalog','--input',fixture('model.json',{'name':'Installed original model'}))
        cli('add','--input',fixture('vehicle.json',{'name':'Installed original vehicle','state':'owned','garage_id':garage['id'],'garage_slot':1,'catalog_id':model['id']}))
        before=cli('list'); assert cli('status')['schema_version']==2
        assert int(run('-c','import importlib.resources as r; print(len(r.files("leonida_garage").joinpath("static/collector.js").read_bytes()))'))>1000
        run('-m','pip','install','--no-index','--no-deps','--force-reinstall',wheel)
        assert cli('list')==before
        run('-m','pip','uninstall','-y','leonida-garage')
        assert (data/'garage.sqlite3').is_file()
        assert run('-c','import importlib.util; print(importlib.util.find_spec("leonida_garage") is None)').strip()=='True'
    print('Package lifecycle: wheel privacy/static checks, installed CLI, reinstall and uninstall passed; separate collection data retained')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('--wheel',required=True)
    check(parser.parse_args().wheel)
