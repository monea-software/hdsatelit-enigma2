# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Check pinned vendor files and explicit replacements in the final rootfs."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import struct


def digest(path, algorithm='sha256'):
    value = hashlib.new(algorithm)
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(block)
    return value.hexdigest()


def in_root(root, name, follow_last=True):
    """The image path `name` resolved the way the image itself sees it, inside `root`: an absolute link target starts again at
    root, a relative one at the link's directory (the host is never followed). A link that climbs above root, or a loop, is
    refused as escaping. follow_last=False stops at the entry itself (for symlink rows and for absent rows)."""
    def parts(text):
        # '/' and '//' (PurePosixPath keeps exactly two leading slashes as their own part) both mean the image root here
        return [part for part in PurePosixPath(text).parts if part.strip('/') not in ('', '.')]

    rest = parts(name)
    current, hops = root, 0
    while rest:
        part = rest.pop(0)
        if part == '..':
            if current == root:
                raise ValueError('vendor path escapes rootfs: ' + name)
            current = current.parent
            continue
        candidate = current / part
        if not candidate.is_relative_to(root):
            raise ValueError('vendor path escapes rootfs: ' + name)
        if candidate.is_symlink() and (rest or follow_last):
            hops += 1
            if hops > 40:
                raise ValueError('vendor path escapes rootfs: ' + name)
            target = os.readlink(candidate)
            if target.startswith('/'):
                current = root
            rest = parts(target) + rest
            continue
        current = candidate
    return current


def installed(manifest):
    result = {}
    for line in manifest.read_text().splitlines():
        parts = line.split()
        if len(parts) != 3 or parts[0] in result:
            raise ValueError('invalid or duplicate package in image manifest')
        result[parts[0]] = parts[2]
    return result


def runtime_stack(path):
    """Inspect loadable ARM ELF files by content, including PIE and unnamed libraries.

    Kernel objects and the existing stack convention of other architectures are
    outside this ARM loader compatibility check. Only headers are read.
    """
    with path.open('rb') as stream:
        header = stream.read(64)
        if header[:4] != b'\x7fELF':
            return None
        if len(header) < 20 or header[4] not in (1, 2) or header[5] not in (1, 2):
            raise ValueError('invalid ELF header')
        endian = '<' if header[5] == 1 else '>'
        kind, machine = struct.unpack_from(endian + 'HH', header, 16)
        if kind not in (2, 3) or machine not in (40, 183):
            return None
        small = header[4] == 1
        minimum, entry_size = (52, 32) if small else (64, 56)
        if len(header) < minimum:
            raise ValueError('truncated ELF header')
        offset, = struct.unpack_from(endian + ('I' if small else 'Q'), header, 28 if small else 32)
        stride, count = struct.unpack_from(endian + 'HH', header, 42 if small else 54)
        length = os.fstat(stream.fileno()).st_size
        if count == 0xffff or (count and (stride < entry_size or offset < minimum or
                                         offset + count * stride > length)):
            raise ValueError('invalid ELF program headers')
        stacks = []
        for index in range(count):
            stream.seek(offset + index * stride)
            entry = stream.read(entry_size)
            if len(entry) != entry_size:
                raise ValueError('truncated ELF program header')
            tag, = struct.unpack_from(endian + 'I', entry)
            if tag == 0x6474e551:
                flags, = struct.unpack_from(endian + 'I', entry, 24 if small else 4)
                stacks.append(flags)
        if not stacks:
            return 'PT_GNU_STACK missing'
        if any(flags & 1 for flags in stacks):
            return 'PT_GNU_STACK executable'
        return None


def check_runtime_stacks(root, oem=frozenset()):
    """Check every regular image file; symlinks are never followed into the host.

    FIN1412A (15.12.2026): OEM files whose exact digest is pinned by the vendor catalog (oem) are reported, not refused:
    SF8008 /usr/lib/libhi_msp.so (octagon-libs, sha256 6f7c13b8...) has had an executable stack in every published image
    (0.8.0 included) and is linked at start (DT_NEEDED), where glibc still allows it; patching OEM stacks (as AS469/AS529 did
    for libcrypto) is for 0.8.2 (TODO). Any other ELF with an executable or missing stack is still refused."""
    warnings = []
    for folder, dirs, names in os.walk(root, followlinks=False):
        dirs.sort()
        # VAL2712A (28.12.2026): firmware is loaded into another processor, Linux never maps it: mediatek/mt8183/scp.img of linux-firmware is an
        # ELF of the MediaTek helper core, without a stack header (it stopped the X96 mini, whose Wi-Fi sticks need that package)
        if Path(folder).relative_to(root).as_posix() in ('lib', 'usr/lib') and 'firmware' in dirs:
            dirs.remove('firmware')
        for name in sorted(names):
            path = Path(folder) / name
            if not stat.S_ISREG(path.lstat().st_mode):
                continue
            try:
                error = runtime_stack(path)
            except (OSError, ValueError) as exc:
                raise ValueError('runtime ELF check failed: /%s: %s' % (path.relative_to(root).as_posix(), exc)) from exc
            if error:
                name = '/' + path.relative_to(root).as_posix()
                if name in oem:
                    warnings.append('%s: %s (OEM, suma din catalog)' % (name, error))
                    continue
                raise ValueError('runtime ELF stack differs: %s: %s' % (name, error))
    return warnings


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
        # every link on the way (and at the end) is resolved inside root, never on the host; one that leaves root is refused
        in_root(root, name)
        path = in_root(root, name, follow_last=False)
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
    oem = frozenset(row['path'] for row in rows if row['result'] == 'BUN' and not row['exception'])
    return rows, pins, check_runtime_stacks(root, oem)


def run(root, manifest, catalog, model, artifact, report, required=()):
    report, artifact = Path(report), Path(artifact)
    report.unlink(missing_ok=True)
    proof = dict(format=1, model=model, result='RESPINS')
    try:
        rows, pins, warnings = check(root, manifest, catalog, model)
        if warnings:
            print('AVERTISMENT stiva executabila OEM: ' + '; '.join(warnings))
        if set(required) - pins.keys():
            raise ValueError('catalog misses required vendor packages: ' + ', '.join(sorted(set(required) - pins.keys())))
        proof.update(result='BUN', catalog_sha256=digest(Path(catalog)), manifest_sha256=digest(Path(manifest)),
                     artifact_sha256=digest(artifact), packages=pins, files=rows, runtime_stack_warnings=warnings)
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
