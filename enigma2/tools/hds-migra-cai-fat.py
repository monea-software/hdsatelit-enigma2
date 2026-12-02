#!/usr/bin/env python3
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Repair saved FAT path references before Enigma2 starts. Never rename media.

Only missing paths with one existing encoding counterpart on a mounted UTF-8
FAT filesystem qualify. All settings/timer/resume edits form one recoverable
transaction. An interrupted transaction restores its originals before retrying.
"""
import argparse
import ast
import base64
import hashlib
import io
import json
import os
import pickle
import re
import stat
import tempfile
import xml.etree.ElementTree as ET

FILES = ('settings', 'timers.xml', 'resumepoints.pkl')
KEYS = frozenset(('config.movielist.videodirs', 'config.movielist.last_videodir',
                  'config.usage.default_path', 'config.usage.timer_path',
                  'config.usage.instantrec_path', 'config.usage.timeshift_path'))
LIMIT = 4 * 1024 * 1024


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read(path, limit=LIMIT):
    if os.path.islink(path):
        raise ValueError('reference file symlink')
    fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0))
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError('not a regular reference file')
        with os.fdopen(fd, 'rb', closefd=False) as stream:
            data = stream.read(limit + 1)
        if len(data) > limit:
            raise ValueError('reference file size')
        return data
    finally:
        os.close(fd)


def atomic(path, data):
    fd, temp = tempfile.mkstemp(prefix='.hds-fat-', dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
        # Persist the rename as well as the data on the receiver's filesystem.
        if os.name == 'posix':
            directory = os.open(os.path.dirname(path), os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def mountpoints(source='/proc/self/mounts'):
    result = []
    for line in read(source, 1024 * 1024).decode('utf-8', 'surrogateescape').splitlines():
        fields = line.split()
        if len(fields) < 4 or fields[2] != 'vfat':
            continue
        options = fields[3].split(',')
        if not any(option in ('utf8', 'utf8=1') for option in options):
            continue
        path = re.sub(r'\\(040|011|134)', lambda m: chr(int(m[1], 8)), fields[1])
        result.append(os.path.realpath(path).rstrip('/') or '/')
    return sorted(set(result), key=len, reverse=True)


def counterpart(path, mounts):
    if not isinstance(path, str) or not os.path.isabs(path) or '\0' in path or len(path) > 4096:
        return path
    if os.path.exists(path):
        return path
    full = os.path.realpath(path)
    mount = next((point for point in mounts if full.startswith(point.rstrip(os.sep) + os.sep)), None)
    if mount is None:
        return path
    relative = os.path.relpath(full, mount)
    parts = relative.split(os.sep)
    if len(parts) > 64:
        return path
    candidates = [mount]
    for part in parts:
        forms = {part}
        for encode, decode in (('utf-8', 'latin-1'), ('latin-1', 'utf-8')):
            try:
                forms.add(part.encode(encode).decode(decode))
            except UnicodeError:
                pass
        following = []
        for parent in candidates:
            for form in forms:
                candidate = os.path.join(parent, form)
                if os.path.lexists(candidate) and not os.path.islink(candidate):
                    try:
                        if os.stat(candidate).st_dev == os.stat(mount).st_dev:
                            following.append(candidate)
                    except OSError:
                        pass
        candidates = list(set(following))
        if not candidates or len(candidates) > 8:
            return path
    if len(candidates) != 1:
        return path
    found = candidates[0]
    # Keep /media aliases when the relative suffix is unchanged by realpath.
    if path.rstrip('/').endswith(relative):
        prefix = path.rstrip('/')[:-len(relative)]
        found = prefix + os.path.relpath(found, mount)
    return found + ('/' if path.endswith('/') and not found.endswith('/') else '')


class PlainUnpickler(pickle.Unpickler):
    def find_class(self, module, name):
        raise ValueError('resume references must contain plain data')


def repair(name, data, resolve):
    if name == 'settings':
        lines = data.decode('utf-8', 'surrogateescape').splitlines(keepends=True)
        for index, line in enumerate(lines):
            key, equals, value = line.partition('=')
            if equals and key in KEYS:
                tail = value[len(value.rstrip('\r\n')):]
                value = value.rstrip('\r\n')
                if key == 'config.movielist.videodirs':
                    paths = ast.literal_eval(value)
                    if not isinstance(paths, list) or not all(isinstance(p, str) for p in paths):
                        raise ValueError('bookmark structure')
                    changed = [resolve(p) for p in paths]
                    new = repr(changed) if changed != paths else value
                else:
                    new = resolve(value)
                lines[index] = key + '=' + new + tail
        return ''.join(lines).encode('utf-8', 'surrogateescape')
    if name == 'timers.xml':
        if b'<!DOCTYPE' in data.upper() or b'<!ENTITY' in data.upper():
            raise ValueError('timer declarations')
        root = ET.fromstring(data)
        if root.tag != 'timers' or sum(1 for _ in root.iter()) > 30000:
            raise ValueError('timer structure')
        changed = False
        for timer in root.findall('timer'):
            raw = timer.get('location_raw')
            old = base64.b64decode(raw, validate=True).decode('utf-8', 'surrogateescape') if raw else timer.get('location')
            new = resolve(old)
            if new != old:
                safe = ''.join(c if ord(c) in (9, 10, 13) or 32 <= ord(c) <= 0xd7ff or
                               0xe000 <= ord(c) <= 0xfffd or 0x10000 <= ord(c) <= 0x10ffff else '?' for c in new)
                timer.set('location', safe)
                if raw or safe != new:
                    timer.set('location_raw', base64.b64encode(new.encode('utf-8', 'surrogateescape')).decode('ascii'))
                changed = True
        return ET.tostring(root, encoding='utf-8', xml_declaration=True) if changed else data
    positions = PlainUnpickler(io.BytesIO(data)).load()
    if not isinstance(positions, dict) or len(positions) > 10000:
        raise ValueError('resume structure')
    changed = {}
    for key, value in positions.items():
        if not isinstance(key, str):
            raise ValueError('resume key')
        fields = key.split(':', 10)
        new = ':'.join(fields[:10] + [resolve(fields[10])]) if len(fields) == 11 else key
        if new in changed:
            raise ValueError('resume collision')
        changed[new] = value
    return pickle.dumps(changed, pickle.HIGHEST_PROTOCOL) if changed != positions else data


def recover(etc, work):
    journal = os.path.join(work, 'plan.json')
    if not os.path.exists(journal):
        return False
    plan = json.loads(read(journal, 65536))
    if not isinstance(plan, list) or len(plan) > len(FILES):
        raise ValueError('recovery plan')
    originals = []
    names = set()
    for item in plan:
        name = item.get('name')
        if name not in FILES or name in names:
            raise ValueError('recovery name')
        names.add(name)
        old = read(os.path.join(work, name + '.old'))
        current = read(os.path.join(etc, name))
        if digest(old) != item.get('old') or digest(current) not in (item.get('old'), item.get('new')):
            raise ValueError('reference changed outside transaction')
        originals.append((name, old))
    for name, old in originals:
        atomic(os.path.join(etc, name), old)
    os.unlink(journal)
    return True


def migrate(etc='/etc/enigma2', mounts='/proc/self/mounts'):
    points = mountpoints(mounts)
    work = os.path.join(etc, '.hds-fat-referinte')
    if os.path.lexists(work) and (os.path.islink(work) or not os.path.isdir(work)):
        raise ValueError('unsafe recovery directory')
    if os.path.isdir(work):
        recover(etc, work)
    if not points:
        return 0
    changes = []
    for name in FILES:
        path = os.path.join(etc, name)
        if not os.path.lexists(path):
            continue
        old = read(path)
        new = repair(name, old, lambda path: counterpart(path, points))
        if new != old:
            changes.append((name, old, new))
    if not changes:
        return 0
    os.makedirs(work, mode=0o700, exist_ok=True)
    os.chmod(work, 0o700)
    plan = []
    for name, old, new in changes:
        atomic(os.path.join(work, name + '.old'), old)
        atomic(os.path.join(work, name + '.new'), new)
        plan.append({'name': name, 'old': digest(old), 'new': digest(new)})
    atomic(os.path.join(work, 'plan.json'), json.dumps(plan).encode())
    try:
        for name, old, new in changes:
            if digest(read(os.path.join(etc, name))) != digest(old):
                raise ValueError('reference changed before commit')
            atomic(os.path.join(etc, name), new)
    except Exception:
        recover(etc, work)
        raise
    os.unlink(os.path.join(work, 'plan.json'))
    return len(changes)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--etc', default='/etc/enigma2')
    parser.add_argument('--mounts', default='/proc/self/mounts')
    args = parser.parse_args()
    try:
        import fcntl
        with open('/run/hds-fat-referinte.lock', 'a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            count = migrate(args.etc, args.mounts)
        if count:
            print('[HdsFatReferinte] reference files repaired: %d' % count)
    except Exception as error:
        # Paths and file contents can be personal. Only the failure class is logged.
        print('[HdsFatReferinte] repair pending: ' + type(error).__name__)
