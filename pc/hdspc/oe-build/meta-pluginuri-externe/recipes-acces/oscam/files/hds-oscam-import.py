#!/usr/bin/python3
# Copyright (C) 2026 HD Satelit. SPDX-License-Identifier: GPL-2.0-only
"""Prepare private OSCam readers from native files and C/N lines, without changing sources."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import tempfile
import signal
from gettext import gettext as _

MAX = 1048576
DEFAULT_KEY = '0102030405060708091011121314'
AUX_NAMES = {'oscam.conf', 'oscam.user', 'oscam.dvbapi', 'oscam.services', 'oscam.srvid', 'oscam.srvid2',
             'oscam.provid', 'oscam.tiers', 'oscam.whitelist', 'oscam.ratelimit', 'oscam.guess', 'SoftCam.Key'}


def digest(value):
    return hashlib.sha256(value.encode('utf-8', 'surrogateescape')).hexdigest()


def read(path):
    try:
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NONBLOCK), 'rb') as f:
            if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
                raise ValueError('file type')
            data = f.read(MAX + 1)
    except FileNotFoundError:
        if path.is_symlink():
            raise ValueError('dangling source')
        return ''
    if len(data) > MAX or b'\x00' in data:
        raise ValueError('file size or format')
    return data.decode('utf-8', 'surrogateescape')


def sections(text):
    parts = re.split(r'(?m)(?=^[ \t]*\[[^]\r\n]+\])', text)
    return [p for p in parts if p]


def values(block):
    result = {}
    for line in block.splitlines():
        if line.lstrip().startswith(('#', ';')) or '=' not in line:
            continue
        key, value = line.split('=', 1)
        result[key.strip().lower()] = value.strip()
    return result


def semantic(text):
    return [(re.match(r'^\s*\[([^]]+)\]', b)[1].lower()
             if re.match(r'^\s*\[([^]]+)\]', b) else '', sorted(values(b).items())) for b in sections(text)
            if values(b)]


def is_reader(block):
    return bool(re.match(r'^\s*\[reader\]\s*(?:[#;][^\n]*)?(?:\n|$)', block, re.I))


def identity(block):
    v = values(block)
    proto = v.get('protocol', '').lower()
    proto = {'newcamd524': 'newcamd', 'newcamd525': 'newcamd',
             'cccam_ext': 'cccam', 'cs357x': 'camd35'}.get(proto, proto)
    device = re.sub(r'\s', '', v.get('device', '')).lower().split(',')
    if len(device) > 1:
        if device[1].isdigit():
            device[1] = str(int(device[1]))
        device = device[:2]
    return '|'.join((proto, ','.join(device), v.get('user', '')))


def replace(block, key, value):
    pattern = r'(?im)^[ \t]*' + re.escape(key) + r'[ \t]*=.*$'
    line = key + ' = ' + value
    if re.search(pattern, block):
        return re.sub(pattern, lambda m: line, block)
    return block.rstrip() + '\n' + line + '\n'


def short_timeout(block):
    """Only active CCcam readers with the one-second timeout from list imports."""
    opts = values(block)

    def option(key, default=''):
        return re.split(r'[#;]', opts.get(key, default), maxsplit=1)[0].strip().lower()

    return (option('inactivitytimeout') == '1' and option('enable', '1') == '1'
            and option('protocol') in ('cccam', 'cccam_ext', 'cccam_mcs'))


def native(path):
    # Older HDS joins marked their imports here. Do not circulate those imports again.
    taken = {}
    for line in read(path.parent / ('.hds-unite-' + path.name)).splitlines():
        a = line.split('\t')
        if len(a) >= 3:
            taken[a[0]] = a[2]
    for block in sections(read(path)):
        if is_reader(block) and taken.get(identity(block)) == values(block).get('label', '').lower():
            continue
        yield block


def groups(conf, user):
    account = ''
    for block in sections(conf):
        if re.match(r'^\s*\[dvbapi\]', block, re.I):
            account = values(block).get('user', '')
    for block in sections(user):
        if re.match(r'^\s*\[account\]', block, re.I) and values(block).get('user') == account:
            group = values(block).get('group', '')
            if re.fullmatch(r'\d+(?:\s*,\s*\d+)*', group) and all(1 <= int(x) <= 64 for x in group.split(',')):
                return re.sub(r'\s', '', group)
    return '1'


def stamp(path):
    st = path.stat()
    return [st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns]


def auxiliary(chosen, current, meta):
    result = {}
    for path in chosen.iterdir():
        if path.name.startswith('.') or path.name == 'oscam.server' or not path.is_file():
            continue
        active = current / path.name
        source_stamp = stamp(path)
        shadow = (active.is_file() and not active.is_symlink()
                  and meta.get('aux', {}).get(path.name) == source_stamp)
        result[path.name] = (active if shadow else path, source_stamp, shadow)
    return result


def lines(text, group):
    for line in text.splitlines():
        m = re.match(r'^\s*([CNLR]):\s*(.*?)\s*$', line, re.I)
        if not m:
            continue
        a = re.split(r'\s+', re.split(r'\s+[;#]', m[2], maxsplit=1)[0].strip())
        kind = m[1].upper()
        if len(a) < (2 if kind == 'R' else 4):
            continue
        host, port = a[:2]
        # radegast has no account
        user, password = ('', '') if kind == 'R' else a[2:4]
        if (not re.fullmatch(r'[A-Za-z0-9_.:\[\]%-]+', host) or not port.isascii()
                or not port.isdigit() or not 1 <= int(port) <= 65535
                or any(c in user + password for c in '#;={}')):
            continue
        proto = {'C': 'cccam', 'N': 'newcamd', 'L': 'camd35', 'R': 'radegast'}[kind]
        options = []
        tail = a[2 if kind == 'R' else 4:]
        if kind in 'LR':
            # [caid provid reshare], as oscam.fs of NCam; reshare has no meaning for these two protocols
            if len(tail) > 3 or not all(re.fullmatch(r'[a-fA-F0-9]{1,6}', x) for x in tail[:2]):
                continue
            caid, provid = (tail[:2] + ['0', '0'])[:2]
            if int(caid, 16):
                options.append('caid = %04X' % int(caid, 16))
                if int(provid, 16):
                    options.append('ident = %04X:%06X' % (int(caid, 16), int(provid, 16)))
        elif proto == 'newcamd':
            key = DEFAULT_KEY
            if tail:
                if re.fullmatch(r'[a-fA-F0-9]{28}', tail[0]):
                    key, tail = tail[0], tail[1:]
                elif len(tail) >= 14 and all(re.fullmatch(r'[a-fA-F0-9]{2}', x) for x in tail[:14]):
                    key, tail = ''.join(tail[:14]), tail[14:]
                else:
                    continue
            # Optional legacy flag: keepalive, not a reshare/hop limit.
            if tail:
                if len(tail) != 1 or tail[0] not in ('0', '1'):
                    continue
                options.append('keepalive = ' + tail[0])
            options.append('key = ' + key.upper())
        else:
            # The yes/no emulation request has no reader equivalent in OSCam.
            if tail and tail[0].lower() in ('yes', 'no'):
                tail = tail[1:]
            if tail:
                match = re.fullmatch(r'\{\s*0:0:(\d+)\s*\}', ' '.join(tail))
                if not match or not 0 <= int(match[1]) <= 10:
                    continue
                options.append('cccmaxhops = ' + match[1])
            options += ['cccversion = 2.3.2', 'ccckeepalive = 1']
        account = [] if kind == 'R' else ['user = ' + user, 'password = ' + password]
        block = ('[reader]\nprotocol = %s\ndevice = %s,%d\n%s\n'
                 % (proto, host.strip('[]'), int(port), '\n'.join(account + ['group = ' + group] + options)))
        label = 'hds_cn_' + digest(identity(block))[:24]
        yield replace(block, 'label', label)


def prefer_newer_shared_list(native_blocks, shared):
    """Refresh matching native readers in the private copy, never in the source files."""
    own, blocks = native_blocks[0]
    incoming = dict(native_blocks).get(shared)
    if not blocks or not incoming or shared == own:
        return
    try:
        if shared.stat().st_mtime_ns <= own.stat().st_mtime_ns:
            return
    except FileNotFoundError:
        return

    # Different labels can be intentional personal readers with separate groups.
    # As in the normal import, the first occurrence in the shared list wins.
    updates = {}
    for block in incoming:
        if is_reader(block):
            key = identity(block), values(block).get('label', '').lower()
            updates.setdefault(key, block)
    if not updates:
        return
    for index, block in enumerate(blocks):
        if is_reader(block):
            key = identity(block), values(block).get('label', '').lower()
            blocks[index] = updates.get(key, block)


def sources(args, current, meta):
    chosen = Path(args.confdir).resolve(strict=True)
    places = [chosen] + [Path(p) for p in args.places.split()]
    natives = []
    cfgs = []
    seen = set()
    for p in places:
        for name in ('oscam.server', 'ncam.server'):
            f = p / name
            if f.resolve() in seen:
                continue
            seen.add(f.resolve())
            natives.append(f)
    # Native readers, then CCcam.cfg (selected directory first), then oscam.fs.
    cfgs = [chosen / 'CCcam.cfg'] + [Path(p) for p in args.cfg.split()]
    legacy = getattr(args, 'legacy_cfg', None) if args.all else None
    if legacy:
        cfgs.insert(0, Path(legacy))
    cfgs += [p / 'oscam.fs' for p in places]
    if not args.all:
        natives, cfgs = [chosen / 'oscam.server'], []
    # Watch reader semantics, not log/stat files, comments or unrelated auxiliary data.
    native_blocks = [(p, list(native(p))) for p in natives]
    if args.all:
        # Sign the effective choice so --check notices a reversal but ignores a mere touch.
        prefer_newer_shared_list(native_blocks, Path(args.confdir).parent / 'oscam.server')
    snapshot = [(str(p), str(p.resolve()), semantic(''.join(blocks))) for p, blocks in native_blocks]
    aux = auxiliary(chosen, current, meta)
    group = groups(read(aux.get('oscam.conf', (chosen / 'oscam.conf',))[0]),
                   read(aux.get('oscam.user', (chosen / 'oscam.user',))[0]))
    cfg_blocks = [(p, list(lines(read(p), group))) for p in dict.fromkeys(cfgs)]
    snapshot += [(str(p), str(p.resolve()), semantic('\n'.join(blocks))) for p, blocks in cfg_blocks]
    snapshot += [('group', group)]
    if legacy:
        snapshot.append(('legacy', legacy))
    # Device availability is part of the generation: cron also notices a returning slot.
    snapshot += [('internal', values(b).get('device', ''), internal_absent(b))
                 for _, blocks in native_blocks for b in blocks if is_reader(b)]
    snapshot += [(name, str((chosen / name).resolve())) for name in sorted(aux) if name in AUX_NAMES]
    # A saved web configuration can replace a symlink. An external edit to its source wins.
    snapshot += [(name, item[1]) for name, item in aux.items() if item[2]]
    return chosen, native_blocks, cfg_blocks, digest(json.dumps([args.all, snapshot])), aux


def internal_device(block):
    if '/dev/sci' not in block:
        return ''
    v = values(block)
    device = v.get('device', '').split(',', 1)[0].strip()
    if v.get('protocol', '').lower() == 'internal' and re.fullmatch(r'/dev/sci[0-9]+', device):
        return device
    return ''


def internal_absent(block):
    device = internal_device(block)
    return bool(device) and not Path(device).exists()


def slots_changed(readers, prior):
    # Web edits live in the active copy, outside the native source signature.
    paused = {e['label'].lower(): e.get('paused_device') for e in prior.values()
              if e.get('internal_absent')}
    for label, block in readers.items():
        device = internal_device(block)
        if not device:
            continue
        if values(block).get('enable', '1') == '0':
            # Older manifests tracked automatic pauses without recording the path.
            if label in paused and paused[label] in (None, device) and Path(device).exists():
                return True
        elif not Path(device).exists():
            return True
    return False


def build(args):
    # Init already serializes start/stop. Also serialize direct helper callers and checks.
    import fcntl
    import time
    root = Path(args.runtime)
    if args.check and not root.exists():
        return 10
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if root.is_symlink() or root.stat().st_uid != os.geteuid():
        raise ValueError('private directory')
    root.chmod(0o700)
    fd = os.open(root / '.prepare-lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        os.fchmod(fd, 0o600)
        deadline = time.monotonic() + 25
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise TimeoutError('prepare lock')
                time.sleep(.05)
        return prepare(args, root)
    finally:
        os.close(fd)


def sync(directory):
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def cut(text):
    """OSCam saves its list over the old one without fsync: a power cut or a full memory leaves it empty or cut.

    It ends its own files with an empty line, and so do the ones made here: they can have its header, from the list of the user."""
    return not text.endswith('\n\n' if 'generated automatically' in text[:200] else '\n')


def copy_text(path):
    """The private list and whether it is damaged; after a power cut the end can also be zeros."""
    try:
        text = read(path)
    except ValueError:
        data = path.read_bytes()[:MAX]
        return data.split(b'\x00', 1)[0].decode('utf-8', 'surrogateescape'), True
    return text, cut(text)


def has_text(path):
    try:
        return bool(read(path))
    except (OSError, ValueError):
        return False


def gone(entries, present):
    """The entries whose reader is not in the private list any more, those renamed in the module web page aside."""
    known = {e['label'].lower() for e in entries.values()}
    renamed = tuple(identity(b) + '|' for label, b in present.items() if label not in known)
    return [token for token, e in entries.items()
            if e['label'].lower() not in present and not e.get('removed') and not (token + '|').startswith(renamed)]


def remember_deleted(generation, meta, present):
    """At a start with whole lists a missing reader was deleted by the user: written down, a later cut does not bring it back."""
    deleted = gone(meta['entries'], present)
    if not deleted:
        return
    for token in deleted:
        meta['entries'][token]['removed'] = True
    new = generation / '.manifest.new'
    try:
        with os.fdopen(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as f:
            json.dump(meta, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(new, generation / '.manifest.json')
    except OSError:
        pass  # a full memory: only the note is missing


def whole(text, entries):
    """The sections of a cut list that are not cut, with the changes made in the module web page.

    OSCam writes the readers one after the other, so only the last one can be cut: that one comes again from the lists,
    unless no list has it (added by hand at the end of the file, in the Files page). The entries of the readers that are gone
    leave the manifest, otherwise they would pass for readers deleted by the user."""
    parts = sections(text)
    if parts and is_reader(parts[-1]):
        v = values(parts[-1])
        listed = {token: e['label'].lower() for token, e in entries.items() if not e.get('local')}
        # Without a label (the ones made here have it last) the account can be cut too: only its beginning is compared.
        same = identity(parts[-1]) + '|' if v.get('label') else identity(parts[-1]).rstrip('|')
        if (not (v.get('protocol') and v.get('device')) or v.get('label', '').lower() in listed.values()
                or any((token + '|').startswith(same) for token in listed)):
            parts.pop()
    present = {values(b).get('label', '').lower(): b for b in parts if is_reader(b)}
    for token in gone(entries, present):
        del entries[token]
    return parts


def prepare(args, root):
    old_meta = {}
    old_readers = {}
    current = root / 'current'
    old_text = ''
    args.damaged = False
    if current.is_symlink():
        try:
            # Pin one generation before reading either file. Never combine two manifests.
            current = current.resolve(strict=True)
            old_meta = json.loads(read(current / '.manifest.json'))
            old_text, args.damaged = copy_text(current / 'oscam.server')
            old_parts = whole(old_text, old_meta['entries']) if args.damaged else sections(old_text)
            if args.damaged or not old_meta['signature']:
                args.damaged = True
                old_meta.pop('signature')  # made again
                # A file emptied at the same time comes from the user again.
                old_meta['aux'] = {name: s for name, s in old_meta['aux'].items() if has_text(current / name)}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            args.damaged = True
            old_meta, old_text, old_parts = {}, '', []  # made again whole from the lists of the user
        old_readers = {values(b).get('label', '').lower(): b for b in old_parts if is_reader(b)}
        if '/dev/sci' in old_text and slots_changed(old_readers, old_meta.get('entries', {})):
            # Invalidate reuse in memory only, including for a read-only check.
            old_meta.pop('signature', None)
    chosen, natives, cfgs, signature, aux = sources(args, current, old_meta)
    # A generation prepared before this fix may still match the source signature.
    reusable = (old_meta.get('signature') == signature and
                not any(short_timeout(b) for b in old_readers.values()))
    if args.check:
        return 0 if reusable else 10
    if reusable:
        remember_deleted(current, old_meta, old_readers)
        print(current.resolve())
        return 0
    output = []
    entries = {}
    seen = set()
    labels = set()
    emitted = set()
    prior = old_meta.get('entries', {})
    prior_labels = {e['label'].lower() for e in prior.values()}
    local_labels = {e['label'].lower() for e in prior.values() if e.get('local')}
    reserved_local = {label for label in old_readers if label not in prior_labels or label in local_labels}
    legacy = getattr(args, 'legacy_cfg', None) if args.all else None
    exact = set()

    def add(block, primary=False, local=False, separate=False):
        if not is_reader(block):
            if primary:
                output.append(block)
            return
        key = identity(block)
        if local and (key, values(block).get('label', '').lower()) in emitted:
            return
        if key == '||':
            return
        variant = ''
        if legacy:
            pair = (key, values(block).get('password', ''))
            if separate and pair not in exact and key in seen:
                # Keep the existing identity for normal imports and web edits.
                variant = '|cn|' + digest(pair[1])
        if key in seen and not primary and not local and not variant:
            return
        if legacy:
            exact.add(pair)
        seen.add(key)
        fingerprint = digest(json.dumps(semantic(block)))
        source_enable = values(block).get('enable', '1')
        token = (key + ('|native|' if primary else '|local|') + values(block).get('label', '').lower()
                 if primary or local else key + variant)
        old = prior.get(token, {})
        previous = old_readers.get(old.get('label', '').lower())
        if old and previous is None:
            renamed = [b for lab, b in old_readers.items() if lab not in prior_labels and identity(b) == key]
            if len(renamed) == 1:
                previous = renamed[0]
                local = True
        if (old.get('internal_absent') and previous and values(previous).get('enable', '1') == '0'
                and internal_device(previous) == (old.get('paused_device') or internal_device(block))):
            # A web-only reader has no native source. Its zero is our temporary pause.
            if local:
                source_enable = old.get('source_enable', '1')
            previous = replace(previous, 'enable', source_enable)
        if old.get('local') and previous:
            local = True
        if local and previous:
            block = previous
        if old.get('fingerprint') == fingerprint:
            if previous is None:
                # A reader removed in the module web page stays removed until its source changes.
                entries[token] = dict(old, removed=True)
                return
            if primary or local:
                block = previous
        # A web stop persists until the source changes its password or activation.
        password = digest(values(block).get('password', ''))
        same_enable = old.get('source_enable') == source_enable
        if 'source_enable' not in old:
            same_enable = old.get('fingerprint') == fingerprint
        if (not primary and not local and previous and old.get('password') == password
                and same_enable and values(previous).get('enable') == '0'):
            block = replace(block, 'enable', '0')
        label = values(block).get('label', '') or 'hds_reader_' + digest(key)[:24]
        if not primary and not local:
            label = re.sub(r'[^A-Za-z0-9_.-]', '_', label)[:55]
        base, n = label, 1
        while label.lower() in labels or (not primary and not local and label.lower() in reserved_local):
            n += 1
            label = base + '_' + str(n)
        if values(block).get('label') != label:
            block = replace(block, 'label', label)
        labels.add(label.lower())
        seen.add(identity(block))
        # A manual stop must never become an automatic restart on device return.
        absent = internal_absent(block) and values(block).get('enable', '1') != '0'
        if absent:
            block = replace(block, 'enable', '0')
        # Apply after merging saved edits. Keep the source and its fingerprint intact.
        if short_timeout(block):
            block = replace(block, 'inactivitytimeout', '0')
            block = replace(block, 'ccckeepalive', '1')
        entries[token] = {'internal_absent': absent, 'fingerprint': fingerprint, 'password': password, 'label': label, 'local': local,
                          'source_enable': source_enable}
        if absent:
            entries[token]['paused_device'] = internal_device(block)
        output.append(block)
        emitted.add((identity(block), label.lower()))

    for index, (path, blocks) in enumerate(natives):
        for block in blocks:
            add(block, primary=index == 0)
    for path, blocks in cfgs:
        for block in blocks:
            add(block, separate=str(path) == legacy)
    # Readers added in the module web page belong to the user as well.
    for label, block in old_readers.items():
        key = identity(block)
        if label not in prior_labels or label in local_labels:
            add(block, local=True)
    generation = Path(tempfile.mkdtemp(prefix='gen-', dir=root))
    pending = root / ('pending-' + str(os.getpid()))
    try:
        for name, (path, _, shadow) in aux.items():
            target = generation / name
            if shadow:
                shutil.copyfile(path, target)
                target.chmod(0o600)
            else:
                target.symlink_to(path.resolve())
        for name, content in [('oscam.server', '\n'.join(p.rstrip() for p in output) + '\n\n'),
                              ('.manifest.json', json.dumps({'signature': signature, 'entries': entries,
                                                             'aux': {name: item[1] for name, item in aux.items()}}))]:
            with (generation / name).open('x', encoding='utf-8', errors='surrogateescape') as f:
                os.chmod(f.name, 0o600)
                f.write(content)
                f.flush()
                os.fsync(f.fileno())
        # Reject a source changed during conversion; never commit a mixed snapshot.
        if (sources(args, current, old_meta)[3] != signature
                or (old_meta and copy_text(current / 'oscam.server')[0] != old_text)):
            raise ValueError('source changed')
        sync(generation)
        pending.symlink_to(generation.name)
        os.replace(pending, root / 'current')
    except BaseException:
        pending.unlink(missing_ok=True)
        # A signal may arrive just after rename committed the pointer. That generation is valid.
        pointer = root / 'current'
        if not pointer.is_symlink() or os.readlink(pointer) != generation.name:
            shutil.rmtree(generation)
        raise
    sync(root)  # the pointer reaches the disk before the old generation goes away
    if args.damaged and current != generation and current.is_dir() and not current.is_symlink():
        # Kept aside, one at most: it may hold changes made in the module web page.
        shutil.rmtree(root / 'damaged', ignore_errors=True)
        try:
            os.replace(current, root / 'damaged')
        except OSError:
            pass
    if args.damaged:
        import subprocess
        note = ('OSCam: the private copy of the readers was empty or cut. The whole ones stay as they were (%d), the others were '
                'taken again from the lists of the user; one deleted just before in the module web page is back. The old copy: %s'
                % (len(old_readers), root / 'damaged'))
        print(note, file=sys.stderr)
        try:
            subprocess.run(['logger', '-t', 'softcam', note], timeout=5)
        except (OSError, subprocess.SubprocessError):
            pass
    # Previous generations are no longer in use: init calls prepare only after stopping the module.
    for p in root.glob('gen-*'):
        if p != generation and p.is_dir() and not p.is_symlink():
            shutil.rmtree(p, ignore_errors=True)
    print(generation)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--confdir', required=True)
    parser.add_argument('--runtime', required=True)
    parser.add_argument('--places', default='')
    parser.add_argument('--cfg', default='')
    parser.add_argument('--legacy-cfg')
    parser.add_argument('--all', action='store_true')
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    os.umask(0o077)
    def cancelled(signum, frame):
        raise InterruptedError('cancelled')
    signal.signal(signal.SIGTERM, cancelled)
    signal.signal(signal.SIGINT, cancelled)
    try:
        return build(args)
    except (OSError, ValueError, KeyError, TypeError):
        # Exceptions can include source contents, including passwords. Never print them.
        print(_('OSCam: configurația derivată nu a putut fi pregătită.'), file=sys.stderr)
        return 3 if getattr(args, 'damaged', False) else 1  # 3: the copy in use is not to be started either


def lines_list(target, confdir, root=''):
    """Interface older than 0.8.2: the lines OSCam-emu used to read itself, as an oscam.server the r1 script joins.

    As there: of each name the first file that has lines. Written only when something changed, never a source."""
    chosen, target = Path(confdir), Path(target)
    group = '1'
    try:
        group = groups(read(chosen / 'oscam.conf'), read(chosen / 'oscam.user'))
    except (OSError, ValueError):
        pass
    blocks = []
    for name, more in (('CCcam.cfg', ('/etc', '/var/etc')), ('oscam.fs', ())):
        for place in (confdir, root + '/etc/tuxbox/config', root + '/var/tuxbox/config') + tuple(root + p for p in more):
            try:
                found = list(lines(read(Path(place) / name), group))
            except (OSError, ValueError):
                continue  # a broken list must not stop the module
            if found:
                blocks += found
                break
    text = '\n'.join(b.rstrip() for b in blocks)
    text = text + '\n' if text else ''
    try:
        if text == (read(target) if target.exists() else ''):
            return 0
        target.parent.mkdir(mode=0o700, exist_ok=True)
        new = target.with_name(target.name + '.new')
        with os.fdopen(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w',
                       encoding='utf-8', errors='surrogateescape') as f:
            f.write(text)
        os.replace(new, target)
    except (OSError, ValueError):
        return 1
    return 0


def locked_init():
    """Keep the kernel lock through shell cancellation; the daemon closes its inherited fd9."""
    import fcntl
    import subprocess
    import time
    os.umask(0o077)
    pidfile, script, action = sys.argv[2:]
    fd = os.open(pidfile + '.hds-lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        os.fchmod(fd, 0o600)
        deadline = time.monotonic() + 25
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    return 1
                time.sleep(.05)
        os.dup2(fd, 9, inheritable=True)
        env = dict(os.environ, HDS_OSCAM_INIT_LOCK=pidfile)
        child = subprocess.Popen(['/bin/sh', script, action], env=env, pass_fds=(9,))
        def terminate(signum, frame):
            child.send_signal(signum)
        signal.signal(signal.SIGTERM, terminate)
        signal.signal(signal.SIGINT, terminate)
        returncode = child.wait()
        return returncode if returncode >= 0 else 128 - returncode
    finally:
        if fd != 9:
            os.close(9)
        os.close(fd)


if __name__ == '__main__':
    if sys.argv[1:2] == ['--lock']:
        try:
            sys.exit(locked_init())
        except OSError:
            sys.exit(1)
    elif sys.argv[1:2] == ['--lines']:
        sys.exit(lines_list(*sys.argv[2:5]))
    else:
        sys.exit(main())
