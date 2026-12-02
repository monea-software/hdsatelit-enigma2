# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Check pinned vendor files and explicit replacements in the final rootfs."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import stat


def digest(path, algorithm='sha256'):
    value = hashlib.new(algorithm)
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(block)
    return value.hexdigest()


def installed(manifest):
    result = {}
    for line in manifest.read_text().splitlines():
        parts = line.split()
        if len(parts) != 3 or parts[0] in result:
            raise ValueError('invalid or duplicate package in image manifest')
        result[parts[0]] = parts[2]
    return result


def check(root, manifest, catalog, model):
    root = Path(root).resolve()
    data = json.loads(Path(catalog).read_text())
    if data.get('format') != 1 or data.get('ready') is not True or data.get('model') != model:
        raise ValueError('no approved reference for this exact model')
    packages = installed(Path(manifest))
    pins = data.get('packages', {})
    if not pins or not data.get('files'):
        raise ValueError('empty reference')
    for package, pin in pins.items():
        if packages.get(package) != pin.get('version') or not re.fullmatch('[a-f0-9]{64}', pin.get('source_sha256', '')):
            raise ValueError('package revision/source pin differs: ' + package)
    # Catalog must cover every installed proprietary package declared by the build.
    rows, seen = [], set()
    for row in data['files']:
        name = row.get('path', '')
        parts = PurePosixPath(name)
        if not name.startswith('/') or str(parts) != name or '..' in parts.parts or '\\' in name or name in seen:
            raise ValueError('invalid/duplicate vendor path')
        seen.add(name)
        package = row.get('package')
        if package not in pins:
            raise ValueError('file lacks pinned package: ' + name)
        path = root / name.lstrip('/')
        if not path.resolve().is_relative_to(root):
            raise ValueError('vendor path escapes rootfs: ' + name)
        expected = row
        exception = row.get('exception')
        if exception:
            if not exception.get('reason') or not exception.get('decision'):
                raise ValueError('exception lacks reason/decision: ' + name)
            expected = exception
        kind = expected.get('kind', 'file')
        if kind == 'absent':
            good = not path.exists() and not path.is_symlink()
        elif kind == 'symlink':
            good = path.is_symlink() and path.readlink().as_posix() == expected.get('target')
        elif kind == 'file':
            algorithm = expected.get('algorithm', 'sha256')
            wanted = expected.get('hash', '')
            if algorithm not in ('md5', 'sha256') or not re.fullmatch('[a-f0-9]{%d}' % (32 if algorithm == 'md5' else 64), wanted):
                raise ValueError('invalid digest: ' + name)
            good = path.is_file() and not path.is_symlink() and digest(path, algorithm) == wanted
        else:
            raise ValueError('invalid expected file type: ' + name)
        rows.append(dict(path=name, package=package, exception=bool(exception), result='BUN' if good else 'RESPINS'))
    failed = [row['path'] for row in rows if row['result'] != 'BUN']
    if set(pins) - {row['package'] for row in rows}:
        raise ValueError('pinned vendor package has no file inventory')
    if failed:
        raise ValueError('vendor files differ or are missing: ' + ', '.join(failed))
    return rows, pins


def run(root, manifest, catalog, model, artifact, report, required=()):
    report, artifact = Path(report), Path(artifact)
    report.unlink(missing_ok=True)
    proof = dict(format=1, model=model, result='RESPINS')
    try:
        rows, pins = check(root, manifest, catalog, model)
        if set(required) - pins.keys():
            raise ValueError('catalog misses required vendor packages: ' + ', '.join(sorted(set(required) - pins.keys())))
        proof.update(result='BUN', catalog_sha256=digest(Path(catalog)), manifest_sha256=digest(Path(manifest)),
                     artifact_sha256=digest(artifact), packages=pins, files=rows)
    except Exception as error:
        proof['error'] = str(error)
        raise
    finally:
        report.write_text(json.dumps(proof, indent=2) + '\n')
    return proof


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('root', 'manifest', 'catalog', 'model', 'artifact', 'report'):
        parser.add_argument('--' + key, required=True)
    parser.add_argument('--required-package', action='append', default=[])
    args = parser.parse_args()
    print(json.dumps(run(args.root, args.manifest, args.catalog, args.model, args.artifact, args.report, args.required_package), indent=2))
