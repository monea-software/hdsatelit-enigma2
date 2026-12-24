# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Build a local Windows catalog. No upload operation exists in this tool.

Pure packages retain their original bytes and download URL. Native replacements
are explicitly supplied and repackaged; Python files are never patched here.
"""
import argparse
import copy
import gzip
import hashlib
import io
import json
import pathlib
import posixpath
import shutil
import sys
import tarfile
import time
from urllib.parse import urljoin
from urllib.request import urlopen


def ipk(control, payload, output):
    result = bytearray(b'!<arch>\n')
    for name, data in [('debian-binary', b'2.0\n'), ('control.tar.gz', control), ('data.tar.gz', payload)]:
        header = '%-16s%-12s%-6s%-6s%-8s%-10s`\n' % (name + '/', 0, 0, 0, '100644', len(data))
        result.extend(header.encode('ascii'))
        result.extend(data)
        if len(data) % 2:
            result.extend(b'\n')
    output.write_bytes(result)


def tar_bytes(files):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode='w') as archive:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size, info.mode, info.mtime = len(data), 0o644, 0
            archive.addfile(info, io.BytesIO(data))
    return gzip.compress(buffer.getvalue(), mtime=0)


def replace_native(payload, mapping, reader):
    buffer = io.BytesIO()
    found = set()
    with reader(payload) as source, tarfile.open(fileobj=buffer, mode='w') as destination:
        for original in source:
            member = copy.copy(original)
            key = member.name.removeprefix('./')
            member.mtime = 0
            if member.issym() or member.islnk():
                target = member.linkname.lstrip('/') if member.islnk() or member.linkname.startswith('/') else posixpath.normpath(posixpath.join(posixpath.dirname(key), member.linkname))
                if target in mapping:
                    renamed = posixpath.join(posixpath.dirname(target), pathlib.Path(mapping[target]).name)
                    member.linkname = renamed if member.islnk() else ('/' + renamed if member.linkname.startswith('/') else posixpath.relpath(renamed, posixpath.dirname(key)))
            data = None
            if member.isfile():
                if key in mapping:
                    replacement = pathlib.Path(mapping[key])
                    member.name = key.rsplit('/', 1)[0] + '/' + replacement.name
                    data = replacement.read_bytes()
                    member.size = len(data)
                    found.add(key)
                else:
                    data = source.extractfile(original).read()
            destination.addfile(member, io.BytesIO(data) if data is not None else None)
    if found != set(mapping):
        raise ValueError('Native replacement absent from payload: ' + ', '.join(set(mapping) - found))
    return gzip.compress(buffer.getvalue(), mtime=0)


def build(args):
    sys.path.insert(0, str(pathlib.Path(args.image) / 'lib/python'))
    from Components import HdsOpkgWindows as W
    output = pathlib.Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    catalog, urls = {}, {}
    for source in args.catalog:
        filename, url = source.split('=', 1)
        for item in W.records(pathlib.Path(filename).read_text(encoding='utf-8')):
            name = item['package']
            old = catalog.get(name)
            if old is None or W.version_compare(item['version'], old['version']) > 0:
                catalog[name], urls[name] = item, url
    cached = {}
    for directory in args.copies:
        for path in pathlib.Path(directory).rglob('*.ipk'):
            cached.setdefault(path.name, path)
    cache = output.parent / 'downloads'
    cache.mkdir(exist_ok=True)
    replacements = json.loads(pathlib.Path(args.replacements).read_text(encoding='utf-8')) if args.replacements else {}
    audit = []
    for name, original in sorted(catalog.items()):
        item = copy.deepcopy(original)
        item['filename'] = urljoin(urls[name].rstrip('/') + '/', item['filename'])
        reason = None
        if name.startswith('enigma2-plugin-hds-proba-'):
            reason = 'receiver-test'
        elif name.startswith('enigma2-plugin-') or name in replacements:
            filename = pathlib.Path(original['filename']).name
            path = cached.get(filename, cache / filename)
            if not path.exists():
                try:
                    print('Citesc ' + name, flush=True)
                    path.write_bytes(urlopen(item['filename'], timeout=60).read())
                    time.sleep(2)
                except Exception as error:
                    reason = 'archive: ' + str(error)
            if not reason:
                try:
                    data = path.read_bytes()
                    if original.get('sha256sum') and hashlib.sha256(data).hexdigest() != original['sha256sum']:
                        raise ValueError('SHA256 diferă de catalog')
                    if original.get('md5sum') and hashlib.md5(data).hexdigest() != original['md5sum']:
                        raise ValueError('MD5 diferă de catalog')
                    metadata, control, payload = W.read_ipk(path)
                    if not item.get('license') and metadata.get('license'):
                        item['license'] = metadata['license']
                    native = W.native_members(payload)
                    if name in replacements:
                        mapping = replacements[name]
                        payload = replace_native(payload, mapping, W.open_tar)
                        metadata['architecture'] = 'win-x64'
                        metadata['version'] += '.win1'
                        metadata['depends'] = ', '.join(d for d in metadata.get('depends', '').split(', ')
                                                       if not d.startswith('libc6 '))
                        if args.source_archive:
                            source_archive = pathlib.Path(args.source_archive)
                            shutil.copyfile(source_archive, output / source_archive.name)
                            metadata['description'] = metadata.get('description', '') + '\nSource archive: %s, next to this package in the feed.' % source_archive.name
                        control['control'] = W.serialize([metadata]).encode('utf-8')
                        if 'md5sums' in control:
                            with W.open_tar(payload) as archive:
                                control['md5sums'] = ''.join('%s  %s\n' % (hashlib.md5(archive.extractfile(m).read()).hexdigest(), m.name.removeprefix('./'))
                                                           for m in archive if m.isfile()).encode('utf-8')
                        if W.native_members(payload):
                            raise ValueError('ELF rămas după înlocuirea modulelor')
                        dest = output / ('%s_%s_win-x64.ipk' % (name, metadata['version']))
                        ipk(tar_bytes(control), payload, dest)
                        item = dict(metadata, filename=dest.name, size=str(dest.stat().st_size),
                                    sha256sum=hashlib.sha256(dest.read_bytes()).hexdigest(),
                                    md5sum=hashlib.md5(dest.read_bytes()).hexdigest())
                        audit.append({'package': name, 'kind': 'native', 'files': list(mapping), 'sha256': item['sha256sum']})
                    elif native:
                        reason = 'ELF: ' + ', '.join(native[:3])
                    else:
                        item['hds-windows-pure'] = 'yes'
                        audit.append({'package': name, 'kind': 'pure', 'sha256': hashlib.sha256(data).hexdigest(),
                                      'original': item['filename']})
                except Exception as error:
                    reason = 'archive: ' + str(error)
        elif item.get('architecture') not in W.ARCH:
            reason = 'native: ' + item.get('architecture', '')
        if reason:
            item['hds-windows-unavailable'] = reason
            audit.append({'package': name, 'kind': 'unavailable', 'reason': reason})
        catalog[name] = item
    if args.runtime:
        site = pathlib.Path(args.runtime) / 'lib/python3.14/site-packages'
        libraries = {'requests': ('requests', 'python3-urllib3, python3-certifi, python3-charset-normalizer, python3-idna'),
                     'urllib3': ('urllib3', ''), 'certifi': ('certifi', ''), 'charset-normalizer': ('charset_normalizer', ''),
                     'idna': ('idna', ''), 'six': ('six.py', '')}
        for package, (module, deps) in libraries.items():
            info = next(site.glob(module.removesuffix('.py') + '-*.dist-info'))
            metadata = W.records((info / 'METADATA').read_text(encoding='utf-8'))[0]
            files = {}
            paths = [site / module, info]
            for path in paths:
                for file in path.rglob('*') if path.is_dir() else [path]:
                    if file.is_file() and '__pycache__' not in file.parts:
                        files['usr/lib/enigma2/python/' + file.relative_to(site).as_posix()] = file.read_bytes()
            name = 'python3-' + package
            item = {'package': name, 'version': metadata['version'] + '-win1', 'architecture': 'win-x64',
                    'depends': deps, 'description': metadata.get('summary', module), 'license': metadata.get('license-expression', '')}
            dest = output / ('%s_%s_win-x64.ipk' % (name, item['version']))
            ipk(tar_bytes({'control': W.serialize([item]).encode()}), tar_bytes(files), dest)
            item.update(filename=dest.name, size=str(dest.stat().st_size),
                        sha256sum=hashlib.sha256(dest.read_bytes()).hexdigest())
            catalog[name] = item
            audit.append({'package': name, 'kind': 'runtime', 'version': item['version']})
        # EPGImport imports requests on startup although its receiver control omits it.
        name = 'enigma2-plugin-extensions-epgimport'
        if name in replacements:
            item = catalog[name]
            dest = output / item['filename']
            metadata, control, payload = W.read_ipk(dest)
            metadata['depends'] += ', python3-requests'
            control['control'] = W.serialize([metadata]).encode()
            ipk(tar_bytes(control), payload, dest)
            item.update(depends=metadata['depends'], size=str(dest.stat().st_size),
                        sha256sum=hashlib.sha256(dest.read_bytes()).hexdigest(),
                        md5sum=hashlib.md5(dest.read_bytes()).hexdigest())
    for row in audit:
        if row['kind'] == 'native':
            row['sha256'] = catalog[row['package']]['sha256sum']
    data = W.serialize(catalog.values()).encode('utf-8')
    (output / 'Packages').write_bytes(data)
    (output / 'Packages.gz').write_bytes(gzip.compress(data, mtime=0))
    (output / 'audit.json').write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding='utf-8')
    counts = {kind: sum(row['kind'] == kind for row in audit) for kind in ('pure', 'native', 'unavailable')}
    print(json.dumps(dict(records=len(catalog), **counts)), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--catalog', action='append', required=True, help='local Packages=feed URL')
    parser.add_argument('--copies', action='append', default=[])
    parser.add_argument('--replacements', help='JSON package -> original payload file -> Windows binary')
    parser.add_argument('--runtime', help='MSYS2 UCRT64 prefix with Python HTTP dependencies')
    parser.add_argument('--source-archive', help='Corresponding sources to ship alongside native builds')
    build(parser.parse_args())
