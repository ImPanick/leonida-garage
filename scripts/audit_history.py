#!/usr/bin/env python3
"""Audit every blob/path in fetched Git history without printing sensitive values."""
import re
import subprocess

from check_public import ROOT, validate

PATTERNS = {
    'GitHub token': re.compile(rb'(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})'),
    'private key': re.compile(rb'-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----'),
    'AWS access key': re.compile(rb'AKIA[A-Z0-9]{16}'),
}


def check_secrets(name, data):
    for label, pattern in PATTERNS.items():
        if pattern.search(data): raise ValueError(f'{label} pattern in {name}; value suppressed')


def audit():
    commits = subprocess.check_output(['git', 'rev-list', '--all'], cwd=ROOT, text=True).splitlines()
    if not commits: raise ValueError('No committed source to audit')
    checked, paths = set(), 0
    for commit in commits:
        entries = subprocess.check_output(['git','ls-tree','-r','-z',commit], cwd=ROOT).split(b'\0')
        for entry in filter(None, entries):
            metadata, raw_name = entry.split(b'\t',1)
            mode, kind, oid = metadata.decode().split()
            name = raw_name.decode('utf-8')
            if kind != 'blob': raise ValueError(f'Unsupported Git object at {name}')
            key = (oid, name, mode)
            if key in checked: continue
            data = subprocess.check_output(['git','cat-file','blob',oid], cwd=ROOT)
            validate(name, data, mode); check_secrets(name, data)
            checked.add(key); paths += 1
    print(f'History audit: {len(commits)} commits; {paths} distinct source blobs/paths; private-path and credential-pattern checks passed')


if __name__ == '__main__':
    try: audit()
    except (ValueError, subprocess.CalledProcessError) as error: raise SystemExit(str(error))
