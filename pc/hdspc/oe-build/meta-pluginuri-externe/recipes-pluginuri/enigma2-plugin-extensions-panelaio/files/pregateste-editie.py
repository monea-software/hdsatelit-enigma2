#!/usr/bin/env python3
"""Reface editia publicata din sursa fixata, fara executarea codului autorului.

Suprapunerea contine numai cele 25 de fisiere care difera in IPK-ul autorului.
Fiecare intrare si fiecare rezultat sunt ancorate prin SHA256. Garda locala
ramane necesara: PR #1 nu era unit la verificarea din 10.12.2026.
"""
import argparse
import ast
import hashlib
import importlib.util
import json
from pathlib import Path, PurePosixPath
import shutil
import tarfile


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def safe(name):
    path = PurePosixPath(name)
    if path.is_absolute() or '..' in path.parts or not path.parts:
        raise ValueError('Cale nepermisa: '+name)
    return name


def prepare(source, resources, output):
    if output.exists():
        raise ValueError('Iesirea trebuie sa fie noua: '+str(output))
    baseline = json.loads((resources/'baza-18.2.3.json').read_text(encoding='utf-8'))
    overlay = {}
    with tarfile.open(resources/'editia-autor-18.2.3-hds2-r1.tar', 'r:') as archive:
        for member in archive:
            safe(member.name)
            if not member.isfile() or member.name not in baseline or member.name in overlay:
                raise ValueError('Intrare nepermisa in suprapunere: '+member.name)
            overlay[member.name] = archive.extractfile(member).read()
    expected = {}
    for line in (resources/'editia-autor-18.2.3.sha256').read_text(encoding='ascii').splitlines():
        checksum, name = line.split('  ', 1)
        expected[safe(name)] = checksum
    if set(expected) != set(baseline):
        raise ValueError('Manifestele difera')
    material = {}
    for name, checksum in baseline.items():
        safe(name)
        path = source/name
        if checksum is not None:
            if path.is_symlink() or sha(path.read_bytes()) != checksum:
                raise ValueError('Sursa nu corespunde: '+name)
        elif path.exists():
            raise ValueError('Fisier nou neasteptat in sursa: '+name)
        raw = overlay[name] if name in overlay else path.read_bytes()
        if sha(raw) != expected[name]:
            raise ValueError('Editia autorului nu corespunde: '+name)
        material[name] = raw
    spec = importlib.util.spec_from_file_location('hds_garda', resources/'hds-garda-ecran-inchis.py')
    local = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(local)
    material['runtime.py'] = local.apply(material['runtime.py'].decode('utf-8')).encode('utf-8')
    if sha(material['runtime.py']) != (resources/'runtime-18.2.3-hds.sha256').read_text().split()[0]:
        raise ValueError('Garda locala nu corespunde')
    for name, raw in sorted(material.items()):
        if name.endswith('.py'):
            ast.parse(raw, filename=name)
        path = output/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    names = sorted(name for name in material if not name.startswith('control/'))
    names.append('core/hds-package-files.txt')
    (output/'core/hds-package-files.txt').write_text(''.join(n+'\n' for n in sorted(names)), encoding='utf-8', newline='\n')
    print('BUN: 550 fisiere ale autorului verificate; garda locala si manifest propriu adaugate')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    parser.add_argument('resources', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    prepare(args.source, args.resources, args.output)
