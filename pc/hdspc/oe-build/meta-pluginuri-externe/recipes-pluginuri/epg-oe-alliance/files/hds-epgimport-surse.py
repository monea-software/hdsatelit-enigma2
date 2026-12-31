# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Migrate only known retired EPG mirrors, preserving the user's other sources."""
import hashlib
import os
from pathlib import Path
import stat
import sys
import tempfile
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET

OLD = (('epgspot.com', '/rytec_epg/'), ('rytecepg.dyndns.tv', '/epg_data/'))


def migrate(path, canonical):
    original = path.read_bytes()
    tree = ET.fromstring(original, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True)))
    approved = {}
    for element in ET.parse(canonical).iter('url'):
        value = (element.text or '').strip()
        url = urlsplit(value)
        if url.scheme in ('http', 'https') and url.hostname and url.path:
            approved.setdefault(Path(url.path).name, []).append(value)
    changed = 0
    for element in tree.iter('url'):
        url = urlsplit((element.text or '').strip())
        for index, (host, prefix) in enumerate(OLD):
            candidates = approved.get(Path(url.path).name, [])
            if (url.hostname or '').removeprefix('www.') == host and url.path.startswith(prefix) and candidates and not url.query and not url.fragment:
                element.text = candidates[min(index, len(candidates) - 1)]
                changed += 1
                break
    if not changed:
        return 0
    backup = path.with_name(path.name + '.hds-before-' + hashlib.sha256(original).hexdigest()[:12])
    if not backup.exists():
        with backup.open('xb') as stream:
            stream.write(original)
    descriptor, temporary = tempfile.mkstemp(prefix=path.name + '.', dir=path.parent)
    try:
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(ET.tostring(tree, encoding='utf-8', xml_declaration=True))
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, stat.S_IMODE(path.stat().st_mode))
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return changed


def main(root='/'):
    root = Path(root)
    total = 0
    canonical = root / 'usr/share/hds-epgimport-surse'
    for source in sorted(canonical.glob('*.sources.xml')):
        path = root / 'etc/epgimport' / source.name
        if not path.is_file() or path.is_symlink():
            continue
        try:
            total += migrate(path, source)
        except (OSError, ValueError, ET.ParseError) as error:
            print('[EPGImport] source migration: ' + type(error).__name__)
    print('[EPGImport] retired mirror URLs replaced: %d' % total)
    return total


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) == 2 else '/')
