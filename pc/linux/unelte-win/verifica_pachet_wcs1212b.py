# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Verifica PE, sursele Python schimbate si metadata unui pachet Windows."""
import argparse
import json
import os
from pathlib import Path
import subprocess
from dependente_pe import imports

p = argparse.ArgumentParser()
p.add_argument('pachet', type=Path)
p.add_argument('imagine', type=Path)
p.add_argument('raport', type=Path)
a = p.parse_args()
base = a.pachet / 'versiuni/0.8.1'
files = [f for f in base.rglob('*') if f.is_file() and f.suffix.lower() in ('.exe', '.dll', '.pyd')]
known = {f.name.lower() for f in files}
known.update(f.name.lower() for f in (Path(os.environ['SystemRoot']) / 'System32').iterdir() if f.is_file())
missing = {}
for f in files:
    absent = [x for x in imports(f) if x.lower() not in known and not x.lower().startswith(('api-ms-win-', 'ext-ms-win-'))]
    if absent:
        missing[str(f.relative_to(base))] = absent
changes = subprocess.check_output(['git', '-C', str(a.imagine), 'diff', '--name-only', '0600c1ea1', 'HEAD'], text=True).splitlines()
sources = [s for s in changes if s.startswith('lib/python/') and s.endswith('.py')]
different = [s for s in sources if (a.imagine / s).read_bytes() != (base / 'usr/lib/enigma2/python' / s[len('lib/python/'):]).read_bytes()]
meta = json.loads((base / 'usr/share/hdsatelit/windows-build.json').read_text(encoding='utf-8'))
head = subprocess.check_output(['git', '-C', str(a.imagine), 'rev-parse', 'HEAD'], text=True).strip()
d = {'pe': len(files), 'missing': missing, 'python': len(sources), 'different': different,
     'metadata_matches': meta['source'] == head, 'csa': (base / 'bin/libdvbcsa-1.dll').is_file()}
a.raport.write_text(json.dumps(d, indent=2), encoding='utf-8')
print(json.dumps(d))
assert not missing and not different and d['metadata_matches'] and d['csa']
