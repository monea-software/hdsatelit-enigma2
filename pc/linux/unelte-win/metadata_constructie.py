# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Scrie identitatea constructiei Windows din sursa exacta, pentru TV si web."""
import argparse
import datetime
import json
from pathlib import Path
import re
import subprocess

p = argparse.ArgumentParser()
p.add_argument('imagine', type=Path)
p.add_argument('destinatie', type=Path)
p.add_argument('--versiune', default='0.8.1')
a = p.parse_args()
def git(*args):
    return subprocess.check_output(['git', '-C', str(a.imagine), *args], text=True).strip()
rev = git('rev-parse', 'HEAD')
dirty = bool(git('status', '--porcelain', '--untracked-files=no'))
version = re.search(r'AC_INIT\(\[enigma2\],\[([^]]+)\]', (a.imagine / 'configure.ac').read_text()).group(1)
date = git('show', '-s', '--format=%cs', 'HEAD')
d = {'version': a.versiune, 'build': rev[:10] + ('+local' if dirty else ''),
     'enigma': version + ' ' + date + ' (' + rev[:10] + ')', 'source': rev,
     'built_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(), 'platform': 'windows-x64'}
a.destinatie.parent.mkdir(parents=True, exist_ok=True)
a.destinatie.write_text(json.dumps(d, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
