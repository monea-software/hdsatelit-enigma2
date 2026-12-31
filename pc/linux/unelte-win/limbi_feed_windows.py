# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Construieste local toate limbile imaginii si le adauga feedului Windows existent.

Nu descarca si nu publica. Lista LANGS si fisierele po vin din arborele imaginii.
Pachetele altor lucratori sunt pastrate. License descrie cataloagele HD Satelit.
"""
import argparse
import gettext
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from feed_pluginuri import ipk, tar_bytes


def build(image, feed, msgfmt='msgfmt', versiune='0.8.2'):
    image, feed = Path(image), Path(feed)
    sys.path.insert(0, str(image / 'lib/python'))
    from Components import HdsOpkgWindows as W
    langs = re.search(r'^LANGS\s*=\s*(.+)$',
                      (image / 'po/Makefile.am').read_text(encoding='utf-8'), re.M).group(1).split()
    if not langs or len(set(langs)) != len(langs):
        raise ValueError('LANGS lipseste sau contine dubluri')
    feed.mkdir(parents=True, exist_ok=True)
    index = feed / 'Packages'
    previous = W.records(index.read_text(encoding='utf-8')) if index.exists() else []
    rows = {r['package']: r for r in previous}
    revision = subprocess.check_output(['git', '-C', str(image), 'rev-list', '--count', 'HEAD'], text=True).strip()
    generated = []
    with tempfile.TemporaryDirectory(prefix='hds-limbi-') as tmp:
        for language in langs:
            mo = Path(tmp) / (language + '.mo')
            subprocess.run([str(msgfmt), '--check', '-o', str(mo),
                            str(image / ('po/%s.po' % language))], check=True,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            data = mo.read_bytes()
            with mo.open('rb') as stream:
                gettext.GNUTranslations(stream)
            digest = hashlib.sha256(data).hexdigest()
            item = {'package': 'enigma2-hdsatelit-po-' + language,
                    'version': '%s+git%s.win.%s' % (versiune, revision, digest[:16]), 'architecture': 'win-x64',
                    'license': 'GPL-2.0-only', 'section': 'translations',
                    'maintainer': 'Monea Software pentru HD Satelit',
                    'description': 'HD Satelit interface translations: ' + language,
                    'installed-size': str(len(data)), 'hds-catalog-sha256': digest}
            destination = feed / ('%s_%s_win-x64.ipk' % (item['package'], item['version']))
            path = 'usr/share/enigma2/po/%s/LC_MESSAGES/enigma2.mo' % language
            ipk(tar_bytes({'control': W.serialize([item]).encode('utf-8')}),
                tar_bytes({path: data}), destination)
            item.update(filename=destination.name, size=str(destination.stat().st_size),
                        sha256sum=hashlib.sha256(destination.read_bytes()).hexdigest())
            rows[item['package']] = item
            generated.append(item)
    output = W.serialize(rows.values()).encode('utf-8')
    W.atomic(index, output)
    W.atomic(feed / 'Packages.gz', gzip.compress(output, mtime=0))
    W.atomic(feed / 'limbi-audit.json', json.dumps(generated, ensure_ascii=False, indent=2))
    current = {r['filename'] for r in generated}
    generated_names = {r['package'] for r in generated}
    for old in previous:
        filename = old.get('filename', '')
        if (old['package'] in generated_names and old.get('hds-catalog-sha256') and
                filename not in current and Path(filename).name == filename and
                filename.startswith(old['package'] + '_') and filename.endswith('.ipk')):
            (feed / filename).unlink(missing_ok=True)
    return generated


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', required=True)
    parser.add_argument('--feed', required=True)
    parser.add_argument('--msgfmt', default='msgfmt')
    parser.add_argument('--versiune', default='0.8.2')
    args = parser.parse_args()
    rows = build(args.image, args.feed, args.msgfmt, args.versiune)
    print('%d pachete de limba in %s' % (len(rows), args.feed))
