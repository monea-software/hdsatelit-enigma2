#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-only
"""X-CYBER live guest installer. No device, partition or kernel operations."""
import hashlib
from xc_keys import merge
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

def check(ok, message):
    if not ok:
        raise RuntimeError(message)

def fingerprint(p):
    if p.is_symlink():
        return 'link:' + os.readlink(p)
    if not p.exists():
        return None
    check(p.is_file(), str(p))
    return hashlib.sha256(p.read_bytes()).hexdigest()

def copy(src, dst, content=None):
    dst.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dst.parent) as temp:
        t = Path(temp) / 'new'
        shutil.copy2(src, t, follow_symlinks=False)
        if content is not None:
            t.write_bytes(content)
        os.replace(t, dst)

def validate(root, kernel):
    version = (root/'etc/image-version').read_text().splitlines()
    model = (root/'etc/hdsatelit-model').read_text().splitlines()
    check('machine=xcyber' in model and 'distro=hdsatelit' in model and
          'box_type=xcyber' in version and 'imageversion=0.8.2' in version, 'Requires HD Satelit X-CYBER 0.8.2')
    check(kernel == '5.15.196', 'Requires kernel 5.15.196')
    slots = re.findall(r'(?:^|\s)rootsubdir=(\S+)', (root/'proc/cmdline').read_text())
    check(len(slots) == 1 and re.fullmatch(r'/?linuxrootfs(?:[2-9]|[1-9][0-9]+)', slots[0]), 'Requires a running guest slot (2 or higher)')

def target(root, name):
    p = root/name
    check(p.is_relative_to(root) and '..' not in p.parts and p.parent.resolve() == p.parent, 'Unsafe path ' + name)
    check(name.startswith(('etc/', 'usr/', 'lib/firmware/rtlbt/')), name)
    return p

def run(root, kit, action, kernel, update):
    validate(root, kernel)
    backup = root/'home/root/xc-radio-082-backup'
    check(backup.resolve() == backup, 'Unsafe backup path')
    journal = backup/'journal.json'
    def restore(entries):
        for name, old, new in reversed(entries):
            dst = target(root, name)
            if old is None:
                dst.unlink(missing_ok=True)
            else:
                copy(backup/'files'/name, dst)
        update()
        journal.rename(backup/'restored.json')
    if action == 'undo':
        entries = json.loads(journal.read_text())
        for name, old, new in entries:
            check(fingerprint(target(root,name)) in (old,new), 'Changed after install: ' + name)
            check(fingerprint(backup/'files'/name) == old, 'Invalid backup: ' + name)
        restore(entries)
        return
    check(action == 'install', 'Use install or undo')
    check(not journal.exists(), 'Already installed. Use undo first.')
    data = kit/'payload'
    manifest = json.loads((kit/'manifest.json').read_text())
    entries = []
    overrides = {}
    for name, new in manifest.items():
        src, dst = data/name, target(root,name)
        check(fingerprint(src) == new and new, 'Invalid file ' + name)
        old = fingerprint(dst)
        if old == new:
            continue
        if name.endswith('/xcyber.toml'):
            overrides[name] = merge(dst.read_text(),src.read_text()).encode()
            new = hashlib.sha256(overrides[name]).hexdigest()
        if name.endswith('/gtx-wireless'):
            check(old == (kit/'gtx.sha256').read_text().strip(), 'Custom gtx-wireless detected')
        check(not dst.is_symlink(), 'Existing symlink ' + name)
        entries.append([name,old,new])
    check(entries, 'No changes needed')
    if backup.exists():
        check((backup/'restored.json').exists(), 'Backup directory already exists')
        previous = backup.with_name(backup.name + '-' + str(os.stat(backup).st_mtime_ns))
        backup.rename(previous)
    backup.mkdir(mode=0o700)
    for name,old,new in entries:
        if old is not None:
            copy(root/name, backup/'files'/name)
            check(fingerprint(backup/'files'/name) == old, name)
    journal.write_text(json.dumps(entries))
    os.sync()
    try:
        for name,old,new in entries:
            copy(data/name, root/name, overrides.get(name))
            check(fingerprint(root/name) == new, name)
        update()
    except BaseException:
        restore(entries)
        raise

if __name__ == '__main__':
    check(os.geteuid() == 0, 'Run as root')
    run(Path('/'), Path(__file__).resolve().parent, sys.argv[1] if len(sys.argv)==2 else '', os.uname().release,
        lambda: subprocess.run(['/usr/bin/udevadm','hwdb','--update'], check=True))
    os.sync()
    print('OK. Restart the same guest slot to activate the change.')
