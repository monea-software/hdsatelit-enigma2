# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Blocking PC/QEMU smoke bound to the exact rootfs and image archive."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def tree_digest(root):
    h = hashlib.sha256()
    for path in sorted(Path(root).rglob('*')):
        name = path.relative_to(root).as_posix().encode()
        if path.is_symlink():
            value = ('link:' + os.readlink(path)).encode()
        elif path.is_file():
            value = (oct(path.stat().st_mode & 0o7777) + ':' + digest(path)).encode()
        else:
            continue
        h.update(name + b'\0' + value + b'\0')
    return h.hexdigest()


def atomic_report(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as out:
        json.dump(data, out, sort_keys=True, indent=2)
        out.write('\n')
        out.flush()
        os.fsync(out.fileno())
        temporary = out.name
    os.replace(temporary, path)


def verify(report, artifact, revision, model):
    data = json.loads(Path(report).read_text())
    if (data.get('result') != 'BUN' or data.get('revision') != revision or data.get('model') != model
            or data.get('artifact_sha256') != digest(artifact)
            or len(data.get('checks', [])) != 2 or any(c.get('exit') != 0 for c in data.get('checks', []))
            or {c.get('kind') for c in data.get('checks', [])} != {'pc', 'qemu'}):
        raise ValueError('smoke report does not attest this artifact')
    return data


def run(root, artifact, pc_enigma, qemu, revision, model, report, timeout=90):
    root, artifact, pc_enigma = Path(root).resolve(), Path(artifact).resolve(), Path(pc_enigma).resolve()
    result = dict(format=1, result='RESPINS', revision=revision, model=model, checks=[])
    # Invalidate an old successful report before any prerequisite or process can fail.
    atomic_report(report, result)
    try:
        if not re.fullmatch('[a-f0-9]{40}', revision) or not re.fullmatch('[a-zA-Z0-9_-]{1,64}', model):
            raise ValueError('invalid source revision or model')
        target = root / 'usr/bin/enigma2'
        if not target.resolve().is_relative_to(root):
            raise ValueError('target executable leaves the rootfs')
        for binary in (target, pc_enigma):
            data = binary.read_bytes() if binary.is_file() else b''
            if not data.startswith(b'\x7fELF') or b'HDS-SMOKE BUN' not in data:
                raise ValueError('an executable with the explicit headless smoke mode is required')
        if (root / 'usr/share/hdsatelit/enigma-source').read_text().strip() != revision:
            raise ValueError('rootfs source revision differs')
        initial_tree = tree_digest(root)
        result['artifact_sha256'] = digest(artifact)
        result['rootfs_sha256'] = initial_tree
        result['pc_binary_sha256'] = digest(pc_enigma)
        result['target_binary_sha256'] = digest(target)
        base = dict(os.environ, HDS_SMOKE_ROOT=str(root), HDS_SMOKE_EXPECTED_REV=revision,
                    PYTHONPATH=str(root / 'usr/lib/enigma2/python'), PYTHONDONTWRITEBYTECODE='1', PSEUDO_UNLOAD='1')
        for kind, command in [('pc', [str(pc_enigma), '--hds-smoke']),
                              ('qemu', [str(qemu), '-L', str(root), '-E', 'LD_LIBRARY_PATH=' + str(root / 'usr/lib') + ':' + str(root / 'lib'), str(target), '--hds-smoke'])]:
            env = dict(base)
            if kind == 'qemu':
                env['PYTHONHOME'] = str(root / 'usr')
            else:
                env.pop('PYTHONHOME', None)
            completed = subprocess.run(command, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)
            passed = completed.returncode == 0 and ('HDS-SMOKE BUN ' + revision[:10]).encode() in completed.stdout
            result['checks'].append(dict(kind=kind, exit=completed.returncode if passed else 1,
                                         output_sha256=hashlib.sha256(completed.stdout).hexdigest()))
            if not passed:
                raise RuntimeError(kind + ' smoke failed')
        if tree_digest(root) != initial_tree or digest(artifact) != result['artifact_sha256']:
            raise ValueError('smoke changed the rootfs or image archive')
        result['result'] = 'BUN'
        return result
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        result['error'] = type(error).__name__ + ': ' + str(error).split('\n')[0][:180]
        raise
    finally:
        atomic_report(report, result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--artifact', required=True)
    parser.add_argument('--report', required=True)
    parser.add_argument('--revision', required=True)
    parser.add_argument('--model', required=True)
    parser.add_argument('--verify', action='store_true')
    parser.add_argument('--rootfs')
    parser.add_argument('--pc-enigma')
    parser.add_argument('--qemu')
    args = parser.parse_args()
    if args.verify:
        verify(args.report, args.artifact, args.revision, args.model)
    else:
        if not all((args.rootfs, args.pc_enigma, args.qemu)):
            parser.error('--rootfs, --pc-enigma and --qemu are required')
        run(args.rootfs, args.artifact, args.pc_enigma, args.qemu, args.revision, args.model, args.report)
    print('BUN: smoke PC/QEMU pentru artefactul exact')


if __name__ == '__main__':
    main()
