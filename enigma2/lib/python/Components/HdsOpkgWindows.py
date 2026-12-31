# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""IPK packages on the PC. Uses the same configuration, lists and status as opkg.

No receiver programs are executed. Packages and their scripts stay unchanged;
scripts run with the bundled shell and the virtual root as their current drive.
"""
import contextlib
import gzip
import hashlib
import importlib.util
import io
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urljoin
from urllib.request import Request, urlopen as _urlopen

def urlopen(address, timeout=30):
    # The public feed accepts the desktop web client user agent.
    request = Request(address, headers={'User-Agent':
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) HD-Satelit-Windows/0.8.1'})
    return _urlopen(request, timeout=timeout)


LINUX = sys.platform.startswith('linux') and os.environ.get('HDS_PROGRAM') == 'linux'
NATIVE_ARCH = ('x86_64', 'hdspc') if LINUX else ('win-x64', 'hdswin')
ARCH = ('all', 'noarch', 'any') + NATIVE_ARCH
SOURCES = (
    ('hds-pc-all', 'https://stb.hdsatelit.com/feed/public/0.8.0/all'),
    ('hds-pc-catalog', 'https://stb.hdsatelit.com/feed/public/0.8.0/cortexa15hf-neon-vfpv4'),
    ('hds-pc-external', 'https://stb.hdsatelit.com/feed/externe/feed-070/cortexa15hf-neon-vfpv4'),
    ('hds-pc-windows', 'https://stb.hdsatelit.com/feed/pc/0.8/win-x64'),
)
if LINUX:
    SOURCES = SOURCES[:3] + (
        ('hds-pc-x86_64', 'https://stb.hdsatelit.com/feed/public/0.8.0/x86_64'),
        ('hds-pc-hdspc', 'https://stb.hdsatelit.com/feed/public/0.8.0/hdspc'),)
NO_WINDOWS = 'Nu există încă pentru Linux x86_64.' if LINUX else 'Nu există încă pentru Windows.'
NAME = re.compile(r'^[a-z0-9][a-z0-9+.\-]{0,120}$')
CONTROL_FILES = frozenset(('control', 'conffiles', 'md5sums', 'preinst', 'postinst', 'prerm', 'postrm'))


def root_path():
    if LINUX:
        return Path(os.environ.get('HDS_DATA', str(Path.home() / '.local/share/hdsatelit'))) / 'root'
    # A drive root keeps POSIX absolute paths used by unmodified plugins valid.
    return Path(os.path.abspath(os.sep))


def records(text):
    result, item, last = [], {}, None
    for line in text.splitlines() + ['']:
        if not line.strip():
            if item:
                result.append(item)
            item, last = {}, None
        elif line[:1].isspace() and last:
            item[last] += '\n' + line[1:]
        elif ':' in line:
            key, value = line.split(':', 1)
            last = key.lower()
            item[last] = value.strip()
    return result


def serialize(items):
    return ''.join(''.join('%s: %s\n' % (k, str(v).replace('\n', '\n '))
                           for k, v in item.items()) + '\n' for item in items)


def atomic(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix='.hds-', dir=str(path.parent))
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data.encode('utf-8') if isinstance(data, str) else data)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def pending(root, path, data=None):
    """Loaded Windows modules can only be replaced or removed at the next start."""
    directory = root / 'var/lib/opkg/pending'
    directory.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(str(path).encode('utf-8')).hexdigest()
    record = {'path': str(path.relative_to(root)).replace('\\', '/'), 'delete': data is None}
    if data is not None:
        atomic(directory / (key + '.data'), data)
    atomic(directory / (key + '.json'), json.dumps(record))


def apply_pending(root):
    directory = root / 'var/lib/opkg/pending'
    for record in directory.glob('*.json'):
        item = json.loads(record.read_text(encoding='utf-8'))
        path = path_in(root, item['path'])
        data = record.with_suffix('.data')
        try:
            if item['delete']:
                path.unlink(missing_ok=True)
            else:
                atomic(path, data.read_bytes())
        except PermissionError:
            continue  # Another process still has this module loaded; keep it pending.
        data.unlink(missing_ok=True)
        record.unlink()


def prepare(root=None, refresh=False):
    root = Path(root) if root is not None and not (LINUX and str(root) == '/') else root_path()
    conf = root / 'etc/opkg/hds-pc.conf'
    if not conf.exists():
        atomic(conf, 'dest root /\narch all 1\narch noarch 1\narch any 1\n' +
               ''.join('arch %s 100\n' % a for a in NATIVE_ARCH) +
               ''.join('src/gz %s %s\n' % pair for pair in SOURCES))
    for directory in ('var/lib/opkg/info', 'var/lib/opkg/lists', 'var/cache/opkg', 'run'):
        (root / directory).mkdir(parents=True, exist_ok=True)
    feed = root / 'usr/share/hds-windows-feed'
    if (feed / 'Packages').is_file():
        # Both opkg and the TV/web inventory read this managed source and its seeded list.
        source = root / 'etc/opkg/hds-pc-bundled.conf'
        text = 'src/gz hds-pc-bundled %s\n' % feed.resolve().as_uri()
        if not source.exists() or source.read_text(encoding='utf-8') != text:
            atomic(source, text)
        index = root / 'var/lib/opkg/lists/hds-pc-bundled'
        data = (feed / 'Packages').read_bytes()
        if refresh or not index.exists() or index.read_bytes() != data:
            atomic(index, data)
    status = root / 'var/lib/opkg/status'
    if not status.exists():
        atomic(status, serialize(bundled()))
    register_languages(root)
    return root


def _catalog_order(version):
    m = re.match(r'([\d.]+)\+git(\d+)', version or '')
    return ([int(n) for n in m.group(1).split('.') if n], int(m.group(2))) if m else ([], 0)


def register_languages(root):
    """Give shipped catalogs removable package ownership once, without reviving deletions. A new version of the application brings new catalogs: a language that is
    installed takes the new one (WIN3012A). Until 0.8.2.1 restore() put the saved catalog of the old version over it, so every text added since stayed in English."""
    feed = root / 'usr/share/hds-windows-feed/Packages'
    if not feed.is_file():
        return
    base = root / 'var/lib/opkg'
    marker = base / 'languages-adopted.json'
    saved = json.loads(marker.read_text(encoding='utf-8')) if marker.exists() else {}
    signature = [feed.stat().st_size, feed.stat().st_mtime_ns]
    if saved.get('catalog') == signature:
        return
    handled = set(saved.get('names', []))
    installed = {p['package']: p for p in records((base / 'status').read_text(encoding='utf-8'))}
    changed = False
    for item in records(feed.read_text(encoding='utf-8')):
        name = item.get('package', '')
        if not re.fullmatch(r'enigma2-hdsatelit-po-[a-z]{2,3}', name) or not item.get('hds-catalog-sha256'):
            continue
        relative = 'usr/share/enigma2/po/%s/LC_MESSAGES/enigma2.mo' % name.rsplit('-', 1)[1]
        catalog = root / relative
        old = installed.get(name)
        newer = (old is not None and 'installed' in old.get('status', '').split() and old.get('hds-catalog-sha256') and catalog.is_file() and
                 old['hds-catalog-sha256'] != item['hds-catalog-sha256'] and _catalog_order(item.get('version')) >= _catalog_order(old.get('version')) and
                 hashlib.sha256(catalog.read_bytes()).hexdigest() == item['hds-catalog-sha256'])
        if name in handled and not newer:
            continue
        handled.add(name)
        changed = True
        if (name in installed and not newer) or not catalog.is_file():
            continue
        data = catalog.read_bytes()
        metadata = {k: v for k, v in item.items() if k not in ('filename', 'size', 'sha256sum', 'md5sum')}
        if hashlib.sha256(data).hexdigest() != item['hds-catalog-sha256']:
            metadata['version'] = '0+preinstalled'
        metadata['status'] = 'install ok installed'
        installed[name] = metadata
        atomic(base / 'info' / (name + '.control'), serialize([metadata]))
        atomic(base / 'info' / (name + '.list'), '/' + relative + '\n')
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode='w') as archive:
            info = tarfile.TarInfo(relative)
            info.size, info.mode, info.mtime = len(data), 0o644, 0
            archive.addfile(info, io.BytesIO(data))
        atomic(base / 'info' / (name + '.payload'), gzip.compress(buffer.getvalue(), mtime=0))
    if changed:
        atomic(base / 'status', serialize(installed.values()))
    atomic(marker, json.dumps({'catalog': signature, 'names': sorted(handled)}))


def _can_write(directory):
    try:
        fd, path = tempfile.mkstemp(prefix='.hds-write-', dir=str(directory))
        os.close(fd)
        os.unlink(path)
        return True
    except OSError:
        return False


def writable_usr(root, probe=_can_write):
    """Program Files installations keep a writable /usr mirror in the user's root."""
    usr = root / 'usr'
    if os.name != 'nt' or not usr.exists() or probe(usr):
        return
    if not os.path.isjunction(usr):
        raise PermissionError('/usr is not writable')
    source = usr.resolve()
    mirror = path_in(root, 'var/lib/opkg/usr-new')
    if mirror.exists():
        shutil.rmtree(mirror)
    def link_or_copy(src, dst):
        try:
            os.link(src, dst)
        except OSError:
            shutil.copyfile(src, dst)
        return dst
    shutil.copytree(source, mirror, copy_function=link_or_copy)
    atomic(mirror / '.hds-usr-versiune', source.parent.name)
    os.rmdir(usr)  # Only the junction, never its target.
    os.replace(mirror, usr)


def restore(root=None):
    """Restore installed /usr files when the launcher selects another application version."""
    root = prepare(root)
    if LINUX:
        return  # Linux keeps installed files in the persistent private root.
    writable_usr(root)
    apply_pending(root)
    # A new application mirror contains the factory catalogs again. Respect
    # removals recorded by package ownership, including same-version updates.
    languages = root / 'var/lib/opkg/languages-adopted.json'
    if languages.exists():
        installed = {p['package'] for p in records((root / 'var/lib/opkg/status').read_text(encoding='utf-8'))
                     if 'installed' in p.get('status', '').split()}
        for name in json.loads(languages.read_text(encoding='utf-8')).get('names', []):
            if re.fullmatch(r'enigma2-hdsatelit-po-[a-z]{2,3}', name) and name not in installed:
                (root / ('usr/share/enigma2/po/%s/LC_MESSAGES/enigma2.mo' % name.rsplit('-', 1)[1])).unlink(missing_ok=True)
    marker = root / 'var/lib/opkg/usr-target'
    target = str((root / 'usr').resolve())
    version = root / 'usr/.hds-usr-versiune'
    if version.exists():
        target += '|' + version.read_text(encoding='utf-8')
    if marker.exists() and marker.read_text(encoding='utf-8') == target:
        return
    for payload in (root / 'var/lib/opkg/info').glob('*.payload'):
        files, directories = payload_entries(root, payload.read_bytes())
        for path in directories:
            if str(path.relative_to(root)).replace('\\', '/').startswith('usr/'):
                path.mkdir(parents=True, exist_ok=True)
        for name, data in files.items():
            if name.startswith('/usr/'):
                atomic(path_in(root, name), data)
    atomic(marker, target)


def bundled():
    if LINUX and os.environ.get('HDS_ROOTFS'):
        status = Path(os.environ['HDS_ROOTFS']) / 'var/lib/opkg/status'
        if status.is_file():
            return [dict(p, **{'hds-bundled': 'yes'}) for p in records(status.read_text(encoding='utf-8'))
                    if 'installed' in p.get('status', '').split()]
    # These are actual runtime modules, not blanket aliases for missing packages.
    modules = {'core': 'sys', 'codecs': 'codecs', 'compression': 'gzip', 'ctypes': 'ctypes',
               'datetime': 'datetime', 'email': 'email', 'io': 'io', 'json': 'json',
               'math': 'math', 'misc': 'argparse', 'netclient': 'http.client', 'shell': 'subprocess',
               'threading': 'threading', 'xml': 'xml', 'sqlite3': 'sqlite3', 'urllib3': 'urllib3',
               'requests': 'requests', 'six': 'six', 'pillow': 'PIL', 'cryptography': 'cryptography',
               'twisted-core': 'twisted', 'twisted-web': 'twisted.web', 'fcntl': 'fcntl'}
    result = []
    distributions = {'urllib3': 'urllib3', 'requests': 'requests', 'six': 'six', 'pillow': 'Pillow',
                     'cryptography': 'cryptography', 'twisted-core': 'Twisted', 'twisted-web': 'Twisted'}
    for package, module in modules.items():
        try:
            found = importlib.util.find_spec(module) is not None
        except (ValueError, ModuleNotFoundError):
            found = module in sys.modules
        if found:
            version = '%s.%s.%s' % sys.version_info[:3]
            if package in distributions:
                try:
                    from importlib.metadata import version as distribution_version
                    version = distribution_version(distributions[package])
                except Exception:
                    continue  # Do not claim a version that has not been established.
            result.append({'package': 'python3-' + package, 'version': version,
                           'architecture': NATIVE_ARCH[0], 'status': 'install ok installed', 'hds-bundled': 'yes'})
    image_version = '0.8.1' if not LINUX else None
    if LINUX and os.environ.get('HDS_APP'):
        version_file = Path(os.environ['HDS_APP']) / 'usr/share/hdsatelit/seed/etc/image-version'
        if version_file.is_file():
            image_version = next((line.split('=', 1)[1] for line in version_file.read_text().splitlines()
                                  if line.startswith('imageversion=')), None)
    if image_version:
        result.append({'package': 'enigma2-hdsatelit', 'version': image_version, 'architecture': NATIVE_ARCH[0],
                       'status': 'install ok installed', 'hds-bundled': 'yes'})
    if LINUX:
        for package in ('wget',):
            if shutil.which(package):
                result.append({'package': package, 'version': '0', 'architecture': NATIVE_ARCH[0],
                               'status': 'install ok installed', 'hds-bundled': 'yes'})
        import ssl
        if ssl.create_default_context().cert_store_stats()['x509_ca']:
            result.append({'package': 'ca-certificates', 'version': '0', 'architecture': 'all',
                           'status': 'install ok installed', 'hds-bundled': 'yes'})
    return result


def parts(path):
    """Both ar (current IPK) and tar-wrapped IPK, including xz/zstd tar members."""
    data = Path(path).read_bytes()
    if data.startswith(b'!<arch>\n'):
        offset, result = 8, {}
        while offset < len(data):
            header = data[offset:offset + 60]
            if len(header) != 60 or header[58:60] != b'`\n':
                raise ValueError('IPK: antet ar incomplet')
            name, size = header[:16].decode('ascii').strip().rstrip('/'), int(header[48:58])
            if size < 0:
                raise ValueError('IPK: mărime ar negativă')
            offset += 60
            if offset + size > len(data):
                raise ValueError('IPK: membru ar incomplet')
            result[name] = data[offset:offset + size]
            offset += size + size % 2
        return result
    with tarfile.open(fileobj=io.BytesIO(data), mode='r:*') as archive:
        return {m.name.removeprefix('./'): archive.extractfile(m).read() for m in archive if m.isfile()}


def open_tar(data):
    if data.startswith(b'\x28\xb5\x2f\xfd'):
        try:
            from compression import zstd
            data = zstd.decompress(data)
        except ImportError:
            if LINUX:
                data = zstd_linux(data)
            else:
                import zstandard
                with zstandard.ZstdDecompressor().stream_reader(io.BytesIO(data)) as reader:
                    data = reader.read()
    return tarfile.open(fileobj=io.BytesIO(data), mode='r:*')


def zstd_linux(data):
    """Python < 3.14 uses the libzstd already carried by the Linux runtime."""
    import ctypes as C
    class Buffer(C.Structure):
        _fields_ = [('src', C.c_void_p), ('size', C.c_size_t), ('pos', C.c_size_t)]
    lib = C.CDLL('libzstd.so.1')
    lib.ZSTD_createDStream.restype = C.c_void_p
    lib.ZSTD_initDStream.argtypes = [C.c_void_p]
    lib.ZSTD_initDStream.restype = C.c_size_t
    lib.ZSTD_freeDStream.argtypes = [C.c_void_p]
    lib.ZSTD_decompressStream.argtypes = [C.c_void_p, C.POINTER(Buffer), C.POINTER(Buffer)]
    lib.ZSTD_decompressStream.restype = C.c_size_t
    lib.ZSTD_isError.argtypes = [C.c_size_t]
    lib.ZSTD_isError.restype = C.c_uint
    stream = lib.ZSTD_createDStream()
    if not stream:
        raise MemoryError('zstd')
    source = C.create_string_buffer(data)
    input_buffer = Buffer(C.cast(source, C.c_void_p), len(data), 0)
    result = bytearray()
    try:
        if lib.ZSTD_isError(lib.ZSTD_initDStream(stream)):
            raise ValueError('IPK: zstd init')
        while True:
            chunk = C.create_string_buffer(131072)
            output = Buffer(C.cast(chunk, C.c_void_p), len(chunk), 0)
            before = input_buffer.pos
            remaining = lib.ZSTD_decompressStream(stream, C.byref(output), C.byref(input_buffer))
            if lib.ZSTD_isError(remaining):
                raise ValueError('IPK: zstd deteriorat')
            result.extend(chunk.raw[:output.pos])
            if not remaining and input_buffer.pos == input_buffer.size:
                return bytes(result)
            if before == input_buffer.pos and not output.pos:
                raise ValueError('IPK: zstd incomplet')
    finally:
        lib.ZSTD_freeDStream(stream)


def read_ipk(path):
    members = parts(path)
    control_data = next(v for k, v in members.items() if k.startswith('control.tar'))
    payload = next(v for k, v in members.items() if k.startswith('data.tar'))
    with open_tar(control_data) as archive:
        control = {m.name.removeprefix('./'): archive.extractfile(m).read() for m in archive
                   if m.isfile() and m.name.removeprefix('./') in CONTROL_FILES}
    metadata = records(control['control'].decode('utf-8', 'replace'))[0]
    if not NAME.fullmatch(metadata.get('package', '')) or not metadata.get('version'):
        raise ValueError('IPK: Package sau Version nevalid')
    return metadata, control, payload


def path_in(root, name):
    name = name.replace('\\', '/').removeprefix('./').lstrip('/')
    if ':' in name or '..' in name.split('/'):
        raise ValueError('IPK: cale nevalidă: ' + name)
    path = root / name
    # The launcher deliberately maps /usr to the selected application version.
    boundary = (root / 'usr').resolve() if name == 'usr' or name.startswith('usr/') else root.resolve()
    if os.path.normcase(os.path.commonpath((str(boundary), str(path.resolve())))) != os.path.normcase(str(boundary)):
        raise ValueError('IPK: cale în afara rădăcinii: ' + name)
    return path


def link_name(member):
    link = member.linkname.replace('\\', '/')
    if member.islnk() or link.startswith('/'):
        return posixpath.normpath(link.lstrip('/'))
    return posixpath.normpath(posixpath.join(posixpath.dirname(member.name), link))


def payload_entries(root, payload):
    """Materialized files and directories; hardlinks use archive-relative targets."""
    files, links, directories = {}, {}, set()
    with open_tar(payload) as archive:
        for member in archive:
            path = path_in(root, member.name)
            name = '/' + member.name.removeprefix('./').lstrip('/')
            if member.isdir():
                directories.add(path)
            elif member.isfile():
                files[name] = archive.extractfile(member).read()
            elif member.issym() or member.islnk():
                target = link_name(member)
                path_in(root, target)
                links[name] = '/' + target.lstrip('/')
            else:
                raise ValueError('IPK: tip de fișier necunoscut: ' + member.name)
    def resolve(name, seen):
        if name in files:
            return files[name]
        if name in seen:
            raise ValueError('IPK: legături circulare')
        if name in links:
            target = links[name]
            try:
                files[name] = resolve(target, seen | {name})
            except IsADirectoryError:
                raise
            return files[name]
        path = path_in(root, name)
        if path.is_file():
            return path.read_bytes()
        if path.is_dir() or any(p.startswith(name.rstrip('/') + '/') for p in list(files) + list(links)):
            raise IsADirectoryError(name)
        raise ValueError('IPK: legătură lipsă ' + name)
    for name, target in list(links.items()):
        try:
            resolve(name, set())
        except IsADirectoryError:
            directories.add(path_in(root, name))
            children = [p for p in list(files) + list(links) if p.startswith(target.rstrip('/') + '/')]
            for child in children:
                files[name.rstrip('/') + child[len(target):]] = resolve(child, set())
            existing = path_in(root, target)
            if existing.is_dir():
                for child in existing.rglob('*'):
                    if child.is_file():
                        files[name.rstrip('/') + '/' + child.relative_to(existing).as_posix()] = child.read_bytes()
    return files, directories


def native_members(payload):
    result = []
    with open_tar(payload) as archive:
        for member in archive:
            if member.isfile():
                head = archive.extractfile(member).read(20)
                if LINUX:
                    # x86_64 ELF64 little endian. Reject ARM/MIPS and Windows binaries,
                    # including a native library incorrectly declared architecture all.
                    bad = head[:2] == b'MZ' or (head[:4] == b'\x7fELF' and
                          (len(head) < 20 or head[4:6] != b'\x02\x01' or head[18:20] != b'\x3e\x00'))
                else:
                    bad = head[:4] == b'\x7fELF' or (member.name.endswith('.so') and head[:2] != b'MZ')
                if bad:
                    result.append(member.name)
    return result


def payload_modes(root, payload):
    if not LINUX:
        return
    with open_tar(payload) as archive:
        for member in archive:
            if member.isfile():
                path = path_in(root, member.name)
                if path.is_file():
                    path.chmod(member.mode & 0o777)


def python_abi(payload):
    """Source packages work across Python versions; bytecode-only modules must match."""
    if not LINUX:
        return
    with open_tar(payload) as archive:
        names = {m.name.removeprefix('./') for m in archive if m.isfile()}
        for member in archive.getmembers():
            name = member.name.removeprefix('./')
            native_tag = re.search(r'\.cpython-(\d+)[-.]', name)
            if member.isfile() and native_tag and not name.endswith('.pyc') and \
                    native_tag.group(1) != '%d%d' % sys.version_info[:2]:
                raise RuntimeError('ABI Python incompatibil: ' + name + '; ' + sys.implementation.cache_tag)
            source = name[:-1]
            if name.startswith('__pycache__/') or '/__pycache__/' in name:
                directory, filename = name.rsplit('__pycache__/', 1)
                source = directory + filename.split('.cpython-', 1)[0] + '.py'
            if member.isfile() and name.endswith('.pyc') and source not in names:
                magic = archive.extractfile(member).read(4)
                if magic != importlib.util.MAGIC_NUMBER:
                    raise RuntimeError('ABI Python incompatibil: ' + name + '; ' + sys.implementation.cache_tag)


def version_compare(a, b):
    from Components.HdsPachete import compara_versiuni
    return compara_versiuni(a, b)


def matches(version, relation, wanted):
    c = version_compare(version, wanted)
    return {'=': c == 0, '>=': c >= 0, '<=': c <= 0, '>': c > 0, '>>': c > 0,
            '<': c < 0, '<<': c < 0}.get(relation, False)


class Manager:
    def __init__(self, root=None, emit=print, config=None):
        self.root = prepare(root)
        self.emit = emit
        self.base = self.root / 'var/lib/opkg'
        self.info = self.base / 'info'
        self.sources = []
        configurations = [Path(config)] if config else sorted((self.root / 'etc/opkg').glob('*.conf'))
        for path in configurations:
            for line in path.read_text(encoding='utf-8-sig').splitlines():
                fields = line.split()
                if len(fields) >= 3 and fields[0] in ('src', 'src/gz'):
                    self.sources.append((fields[1], fields[2]))
        self.installed = {p['package']: p for p in records((self.base / 'status').read_text(encoding='utf-8'))
                          if 'installed' in p.get('status', '').split()}
        self.available = {}
        for source, url in self.sources:
            path = self.base / 'lists' / source
            if not path.exists():
                continue
            for item in records(path.read_text(encoding='utf-8')):
                name = item.get('package', '')
                if not NAME.fullmatch(name):
                    continue
                item = dict(item, _url=url, _source=source)
                old = self.available.get(name)
                # Windows builds always win over the receiver catalog, even if its version is newer.
                rank = lambda p: (p.get('architecture') in NATIVE_ARCH,
                                  p.get('architecture') in ARCH if LINUX else
                                  bool(p.get('hds-windows-pure') or p.get('hds-windows-unavailable')))
                if old is None or rank(item) > rank(old) or (rank(item) == rank(old) and
                        version_compare(item.get('version', ''), old.get('version', '')) > 0):
                    self.available[name] = item

    @contextlib.contextmanager
    def locked(self):
        lock = self.root / 'run/opkg.lock'
        fd = os.open(lock, os.O_CREAT | os.O_RDWR, 0o600)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            raise RuntimeError('Could not lock /run/opkg.lock')
        try:
            os.lseek(fd, 0, os.SEEK_SET)
            os.ftruncate(fd, 0)
            os.write(fd, str(os.getpid()).encode('ascii'))
            self.installed = {p['package']: p for p in records((self.base / 'status').read_text(encoding='utf-8'))
                              if 'installed' in p.get('status', '').split()}
            yield
        finally:
            os.close(fd)  # OS releases the lock, including after a crash or forced termination.

    def save(self):
        atomic(self.base / 'status', serialize(self.installed.values()))

    def owners(self, exclude=None):
        result = {}
        for manifest in self.info.glob('*.list'):
            name = manifest.name[:-5]
            if name == exclude:
                continue
            for path in manifest.read_text(encoding='utf-8').splitlines():
                result.setdefault(path.replace('\\', '/'), []).append(name)
        return result

    @contextlib.contextmanager
    def transaction(self, paths):
        """Keep the old files and status if extraction or a maintainer script fails."""
        before = {}
        for path in paths:
            path = Path(path)
            before[path] = (path.read_bytes(), path.stat().st_mode & 0o777) if path.is_file() else None
        installed = {k: dict(v) for k, v in self.installed.items()}
        pending_dir = self.root / 'var/lib/opkg/pending'
        old_pending = {p: p.read_bytes() for p in pending_dir.glob('*') if p.is_file()}
        try:
            yield
        except BaseException:
            for path, saved in before.items():
                if saved is None:
                    if path.is_file():
                        path.unlink()
                else:
                    data, mode = saved
                    if not path.is_file() or path.read_bytes() != data:
                        atomic(path, data)
                    if LINUX:
                        path.chmod(mode)
            for path in pending_dir.glob('*'):
                if path not in old_pending:
                    path.unlink()
            for path, data in old_pending.items():
                atomic(path, data)
            self.installed = installed
            self.save()
            raise

    def update(self):
        errors, updated = [], 0
        for name, url in self.sources:
            self.emit('Downloading %s/Packages.gz' % url)
            try:
                try:
                    data = urlopen(url.rstrip('/') + '/Packages.gz', timeout=30).read()
                    data = gzip.decompress(data)
                except HTTPError as error:
                    if error.code != 404:
                        raise
                    data = urlopen(url.rstrip('/') + '/Packages', timeout=30).read()
                if data and not records(data.decode('utf-8')):
                    raise ValueError('Packages nevalid')
                atomic(self.base / 'lists' / name, data)
                self.emit("Updated source '%s'." % name)
                updated += 1
            except Exception as error:
                # The unpublished Windows feed is optional; the full catalog remains usable.
                if not (name in ('hds-pc-windows', 'hds-pc-x86_64', 'hds-pc-hdspc') and isinstance(error, HTTPError) and error.code == 404):
                    errors.append('%s: %s' % (name, error))
        for error in errors:
            self.emit('Failed to download ' + error)
        if errors or not updated:
            raise RuntimeError('opkg update: liste nedescărcate')

    def fetch(self, item):
        filename = item.get('filename', '')
        if not filename:
            raise RuntimeError('Filename lipsește: ' + item['package'])
        cache = self.root / 'var/cache/opkg' / Path(filename).name
        def good():
            if not cache.exists():
                return False
            data = cache.read_bytes()
            if item.get('size') and len(data) != int(item['size']):
                return False
            for field, algorithm in (('sha256sum', 'sha256'), ('md5sum', 'md5')):
                if item.get(field) and hashlib.new(algorithm, data).hexdigest() != item[field]:
                    return False
            return True
        if not good():
            url = urljoin(item['_url'].rstrip('/') + '/', filename)
            self.emit('Downloading ' + url)
            atomic(cache, urlopen(url, timeout=60).read())
        if not good():
            raise RuntimeError('Suma pachetului nu corespunde: ' + item['package'])
        return cache

    def plan(self, names):
        result, visited = [], set()
        def visit(item):
            name = item['package']
            if name in visited:
                return
            visited.add(name)
            if not LINUX and item.get('hds-windows-unavailable'):
                raise RuntimeError(NO_WINDOWS + ' ' + item['hds-windows-unavailable'])
            if item.get('architecture') not in ARCH and (LINUX or item.get('hds-windows-pure') != 'yes'):
                raise RuntimeError(NO_WINDOWS + ' ' + name)
            for dependency in re.split(r',\s*', item.get('pre-depends', '') + ',' + item.get('depends', '')):
                if not dependency.strip():
                    continue
                alternatives = []
                for choice in dependency.split('|'):
                    match = re.fullmatch(r'\s*([a-z0-9+.-]+)(?:\s*\(([^ ]+)\s+([^\)]+)\))?\s*', choice)
                    if not match:
                        raise RuntimeError('Depends nevalid: ' + dependency)
                    alternatives.append(match.groups())
                satisfied = False
                for dep, relation, wanted in alternatives:
                    installed = self.installed.get(dep)
                    if installed and (not relation or matches(installed['version'], relation, wanted)):
                        satisfied = True
                        break
                if not satisfied:
                    candidates = [self.available[dep] for dep, rel, ver in alternatives if dep in self.available and
                                  (not rel or matches(self.available[dep]['version'], rel, ver))]
                    if not candidates:
                        raise RuntimeError(NO_WINDOWS + ' ' + name + ': ' + dependency)
                    error = None
                    for candidate in candidates:
                        previous, length = set(visited), len(result)
                        try:
                            visit(candidate)
                            error = None
                            break
                        except RuntimeError as failure:
                            error = failure
                            visited.intersection_update(previous)
                            del result[length:]
                    if error is not None:
                        raise error
            result.append(item)
        for name in names:
            if name not in self.available:
                raise RuntimeError('Unknown package ' + name)
            visit(self.available[name])
        return result

    def script(self, name, kind, argument):
        path = self.info / (name + '.' + kind)
        if not path.exists():
            return
        data = path.read_text(encoding='utf-8', errors='replace')
        if not data.strip():
            return
        shell = shutil.which('sh') if LINUX else (shutil.which('sh.exe') or shutil.which('sh'))
        if not shell:
            raise RuntimeError('%s: lipsește interpretorul sh' % kind)
        env = dict(os.environ, IPKG_INSTROOT=str(self.root), OPKG_OFFLINE_ROOT=str(self.root),
                   D=str(self.root), HDS_RADACINA=str(self.root))
        # Native busybox-w32 interprets /usr, /etc against this virtual drive.
        process = subprocess.run([shell, str(path), argument], cwd=str(self.root), env=env,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        for line in process.stdout.decode('utf-8', 'replace').splitlines():
            self.emit(line)
        if process.returncode:
            raise RuntimeError('%s script returned status %d' % (kind, process.returncode))

    def install(self, names, options=()):
        # Also snapshot destinations before scripts: scripts may create these files themselves.
        local = [n for n in names if n.lower().endswith('.ipk') and Path(n).is_file()]
        for filename in local:
            metadata, _scripts, _payload = read_ipk(filename)
            self.available[metadata['package']] = dict(metadata, _local=filename)
        resolved = [read_ipk(n)[0]['package'] if n in local else n for n in names]
        paths = {self.base / 'status'}
        for item in self.plan(resolved):
            filename = item.get('_local') or self.fetch(item)
            metadata, scripts, payload = read_ipk(filename)
            name = metadata['package']
            files, _directories = payload_entries(self.root, payload)
            paths.update(path_in(self.root, name) for name in files)
            paths.update(self.info / (name + '.' + kind) for kind in scripts if '/' not in kind)
            paths.update(self.info / (name + '.' + kind) for kind in ('list', 'payload', 'preinst', 'postinst', 'prerm', 'postrm', 'conffiles'))
            manifest = self.info / (name + '.list')
            if manifest.exists():
                paths.update(path_in(self.root, p) for p in manifest.read_text(encoding='utf-8').splitlines())
        if '--noaction' in options or '--download-only' in options:
            return self._install(names, options)
        with self.transaction(paths):
            self._install(names, options)

    def _install(self, names, options=()):
        local = [n for n in names if n.lower().endswith('.ipk') and Path(n).is_file()]
        for filename in local:
            metadata, _scripts, _payload = read_ipk(filename)
            self.available[metadata['package']] = dict(metadata, _local=filename)
        names = [read_ipk(n)[0]['package'] if n in local else n for n in names]
        plan = self.plan(names)
        packages = []
        # Read all archives before the first write, including ELF hidden inside 'all'.
        for item in plan:
            filename = item.get('_local') or self.fetch(item)
            metadata, scripts, payload = read_ipk(filename)
            if metadata.get('package') != item['package'] or metadata.get('version') != item.get('version'):
                raise RuntimeError('IPK: metadatele diferă de catalog')
            if native_members(payload):
                raise RuntimeError(NO_WINDOWS + ' ' + item['package'] + ': ELF')
            python_abi(payload)
            payload_entries(self.root, payload)
            packages.append((item, metadata, scripts, payload))
        if '--noaction' in options or '--download-only' in options:
            return
        for item, metadata, scripts, payload in packages:
            name, old = item['package'], self.installed.get(item['package'])
            if old and old['version'] == metadata['version'] and '--force-reinstall' not in options:
                if name in names:
                    old.pop('auto-installed', None)
                    self.save()
                continue
            self.emit('Installing %s (%s) on root.' % (name, metadata['version']))
            owners = self.owners(exclude=name)
            previous = self.info / (name + '.list')
            oldfiles = previous.read_text(encoding='utf-8').splitlines() if previous.exists() else []
            for kind in ('preinst', 'postinst', 'prerm', 'postrm', 'conffiles'):
                (self.info / (name + '.' + kind)).unlink(missing_ok=True)
            for kind, data in scripts.items():
                if '/' not in kind and kind != 'control':
                    atomic(self.info / (name + '.' + kind), data)
            self.script(name, 'preinst', 'install')
            payload_files, directories = payload_entries(self.root, payload)
            files = list(payload_files)
            for path in directories:
                path.mkdir(parents=True, exist_ok=True)
            conffiles = scripts.get('conffiles', b'').decode('utf-8', 'replace').splitlines()
            for absolute, data in payload_files.items():
                path = path_in(self.root, absolute)
                if absolute in owners and '--force-overwrite' not in options:
                    raise RuntimeError('File already owned: %s (%s)' % (absolute, ', '.join(owners[absolute])))
                if absolute not in conffiles or not path.exists():
                    try:
                        atomic(path, data)
                    except PermissionError:
                        if path.suffix.lower() not in ('.pyd', '.dll', '.exe'):
                            raise
                        pending(self.root, path, data)
            atomic(self.info / (name + '.list'), '\n'.join(files) + '\n')
            atomic(self.info / (name + '.payload'), payload)
            payload_modes(self.root, payload)
            for obsolete in set(oldfiles) - set(files):
                path = path_in(self.root, obsolete)
                if path.is_file() and obsolete not in owners:
                    try:
                        path.unlink()
                    except PermissionError:
                        pending(self.root, path)
            metadata['status'] = 'install ok unpacked'
            if name not in names and (old is None or old.get('auto-installed') == 'yes'):
                metadata['auto-installed'] = 'yes'
            self.installed[name] = metadata
            self.save()
            self.emit('Configuring ' + name + '.')
            self.script(name, 'postinst', 'configure')
            metadata['status'] = 'install ok installed'
            self.save()
            if scripts.get('postinst') or metadata.get('hds-restart') == 'yes':
                self.emit('[HDS] Schimbările se văd după repornirea interfeței.')

    def remove(self, names, options=()):
        paths = {self.base / 'status'}
        backup_names = set(names)
        if '--autoremove' in options:
            backup_names.update(n for n, p in self.installed.items() if p.get('auto-installed') == 'yes')
        for name in backup_names:
            if not NAME.fullmatch(name):
                raise ValueError('Package nevalid')
            paths.update(self.info.glob(name + '.*'))
            manifest = self.info / (name + '.list')
            if manifest.exists():
                paths.update(path_in(self.root, p) for p in manifest.read_text(encoding='utf-8').splitlines())
        with self.transaction(paths):
            self._remove(names, options)

    def _remove(self, names, options=()):
        for name in names:
            if self.installed.get(name, {}).get('hds-bundled') == 'yes':
                raise RuntimeError('Pachet inclus în program: ' + name)
            for other, item in self.installed.items():
                if other not in names and any(re.match(r'\s*' + re.escape(name) + r'(?:\s|$)', dep)
                                              for dep in item.get('depends', '').split(',')):
                    raise RuntimeError('%s este cerut de %s' % (name, other))
        if '--noaction' in options:
            return
        for name in names:
            if name not in self.installed:
                continue
            self.emit('Removing package %s from root...' % name)
            self.script(name, 'prerm', 'remove')
            owners = self.owners(exclude=name)
            manifest = self.info / (name + '.list')
            conffile = self.info / (name + '.conffiles')
            conffiles = conffile.read_text(encoding='utf-8').splitlines() if conffile.exists() else []
            for filename in manifest.read_text(encoding='utf-8').splitlines() if manifest.exists() else ():
                if filename in conffiles:
                    continue
                path = path_in(self.root, filename)
                if path.is_file() and filename not in owners:
                    try:
                        path.unlink()
                    except PermissionError:
                        if path.suffix.lower() not in ('.pyd', '.dll', '.exe'):
                            raise
                        pending(self.root, path)
                        self.emit('[HDS] Schimbările se văd după repornirea interfeței.')
                parent = path.parent
                # A folder right under the root always stays; on Windows /usr is a junction, and rmdir removes a junction with a full target.
                while self.root not in (parent, parent.parent):
                    try:
                        parent.rmdir()
                    except OSError:
                        break
                    parent = parent.parent
            self.script(name, 'postrm', 'remove')
            del self.installed[name]
            self.save()
            for path in self.info.glob(name + '.*'):
                path.unlink()
        if '--autoremove' in options:
            required = set()
            for item in self.installed.values():
                for dep in item.get('depends', '').split(','):
                    for alternative in dep.split('|'):
                        required.add(alternative.strip().split(' ', 1)[0])
            orphaned = [n for n, p in self.installed.items() if p.get('auto-installed') == 'yes' and n not in required]
            if orphaned:
                self._remove(orphaned, options)


def main(argv=None):
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    args = list(sys.argv[1:] if argv is None else argv)
    root = None
    config = None
    if '--root' in args:
        i = args.index('--root')
        root = args[i + 1]
        del args[i:i + 2]
    for option in ('-f', '--conf'):
        if option in args:
            i = args.index(option)
            config = args[i + 1]
            del args[i:i + 2]
    args = [a for a in args if a != '--force-depends' and
            not a.startswith('--add-ignore-recommends=')]
    if not args:
        return 0
    command = args.pop(0)
    options, names = [a for a in args if a.startswith('--')], [a for a in args if not a.startswith('--')]
    manager = Manager(root, config=config)
    try:
        if command in ('list', 'list-installed', 'list_installed', 'list-upgradable'):
            items = manager.available if command == 'list' else manager.installed
            for name, item in sorted(items.items()):
                if command == 'list-upgradable':
                    new = manager.available.get(name)
                    if new and version_compare(new['version'], item['version']) > 0:
                        print('%s - %s - %s' % (name, item['version'], new['version']))
                else:
                    print('%s - %s - %s' % (name, item.get('version', ''), item.get('description', '').split('\n')[0]))
            return 0
        with manager.locked():
            if command == 'update':
                manager.update()
            elif command in ('install', 'upgrade'):
                if command == 'upgrade' and not names:
                    names = [n for n in manager.installed if n in manager.available and
                             manager.installed[n].get('hds-bundled') != 'yes']
                manager.install(names, options)
            elif command == 'remove':
                manager.remove(names, options)
            else:
                raise RuntimeError('Comandă necunoscută: ' + command)
        return 0
    except Exception as error:
        print('Collected errors:\n * ' + str(error), flush=True)
        return 1


if __name__ == '__main__':
    sys.exit(main())
