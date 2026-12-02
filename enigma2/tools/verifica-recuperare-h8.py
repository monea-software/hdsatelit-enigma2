#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Read-only H8 recovery comparison. No extraction, execution or device access."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import stat
from zipfile import BadZipFile, ZipFile

PARTITIONS = {
    'fastboot.bin': 'mtd0-boot.bin', 'bootargs.bin': 'mtd1-bootargs.bin',
    'baseparam.img': 'mtd2-baseparam.bin', 'pqparam.bin': 'mtd3-pqparam.bin',
    'logo.img': 'mtd4-logo.bin', 'bootoptions.yaffs': 'mtd6-bootoptions.bin',
    'recovery.bin': 'mtd7-recovery.bin',
}
MAX_TOTAL = 1024 * 1024 * 1024


def _(text):
    return text


def sha(data):
    return hashlib.sha256(data).hexdigest()


def maps(data):
    return sorted(set(x.decode('ascii') for x in re.findall(
        rb'mtdparts=[A-Za-z0-9_:.(),=+-]+', data)))


def audit(archive, factory, model):
    if model not in ('h8', 'h8se'):
        raise ValueError(_('Unknown model.'))
    factory = Path(factory)
    result = {'model': model, 'files': [], 'comparison': [],
              'different_boot_payloads': [], 'format_requires_separate_check': [],
              'partition_maps_match': False, 'boot_identity_proven': False}
    digest = hashlib.sha256()
    with open(archive, 'rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    result['archive_sha256'] = digest.hexdigest()
    with ZipFile(archive) as z:
        entries = z.infolist()
        if len(entries) > 64 or sum(i.file_size for i in entries) > MAX_TOTAL:
            raise ValueError(_('Archive exceeds the verification limits.'))
        names = set()
        for i in entries:
            path = PurePosixPath(i.filename)
            mode = i.external_attr >> 16
            if (i.filename in names or path.is_absolute() or '..' in path.parts
                    or '\\' in i.filename or ':' in i.filename or stat.S_ISLNK(mode)):
                raise ValueError(_('Archive contains an unsafe or repeated path.'))
            names.add(i.filename)
        required = {model + '/' + n for n in PARTITIONS}
        required.update((model + '/uImage', model + '/rootfs.ubi', 'fastboot.bin', 'bootargs.bin'))
        if not required.issubset(names):
            raise ValueError(_('Recovery files for the selected model are missing.'))
        factory_maps = maps((factory / 'mtd1-bootargs.bin').read_bytes())
        result['factory_partition_maps'] = factory_maps
        archive_maps = {}
        for i in entries:
            if i.is_dir():
                continue
            # CRC is checked by ZipFile while reading. Nothing is extracted.
            data = z.read(i)
            result['files'].append({'path': i.filename, 'bytes': len(data), 'sha256': sha(data)})
            name = PurePosixPath(i.filename).name
            if name.startswith('update_bootargs_') or name == 'bootargs.bin':
                archive_maps[i.filename] = maps(data)
            dumpname = PARTITIONS.get(name)
            if not dumpname:
                continue
            saved = (factory / dumpname).read_bytes()
            tail = saved[len(data):]
            row = {'path': i.filename, 'partition': dumpname,
                   'payload_sha256': sha(data), 'dump_sha256': sha(saved),
                   'dump_bytes': len(saved), 'payload_bytes': len(data),
                   'prefix_identical': data == saved[:len(data)],
                   'exact_identical': data == saved,
                   'tail_kind': 'none' if not tail else ('ff' if tail == b'\xff' * len(tail)
                       else ('zero' if tail == b'\0' * len(tail) else 'mixed'))}
            result['comparison'].append(row)
            if name.endswith('.yaffs'):
                result['format_requires_separate_check'].append(i.filename)
            elif not row['prefix_identical']:
                result['different_boot_payloads'].append(i.filename)
        result['archive_partition_maps'] = archive_maps
        result['partition_maps_match'] = bool(factory_maps and archive_maps) and all(
            value == factory_maps for value in archive_maps.values())
        result['force_files'] = sorted(n for n in names if 'force' in PurePosixPath(n).name.lower())
        result['deviceinfo_payload_present'] = any('deviceinfo' in n.lower() for n in names)
        # A match in a short payload is not proof of a whole-partition match.
        result['boot_identity_proven'] = (bool(result['comparison'])
            and all(r['exact_identical'] for r in result['comparison'])
            and not result['format_requires_separate_check']
            and result['partition_maps_match'] and not result['deviceinfo_payload_present'])
    return result


def main():
    parser = argparse.ArgumentParser(description=_('Compare recovery files with saved partitions, using read-only access.'))
    parser.add_argument('archive', type=Path)
    parser.add_argument('factory', type=Path)
    parser.add_argument('--model', choices=('h8', 'h8se'), required=True)
    args = parser.parse_args()
    try:
        result = audit(args.archive, args.factory, args.model)
    except (OSError, ValueError, BadZipFile, RuntimeError) as error:
        parser.exit(2, str(error) + '\n')
    print(json.dumps(result, ensure_ascii=False, indent=2))
    # Success means the comparison completed, never permission to flash.
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
