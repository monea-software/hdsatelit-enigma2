# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Import local al perechilor restaurate. Nicio cheie nu intra in jurnal sau in asistenta."""
import configparser
import hashlib
import io
import json
import os
import re
import subprocess
import tempfile
import threading
import xml.etree.ElementTree as ET

LOCK = threading.RLock()
ADDRESS = re.compile(r"(?:[0-9A-F]{2}:){5}[0-9A-F]{2}\Z")
LIMIT = 256 * 1024


def _path(root, name):
    p = os.path.join(root, name.lstrip('/'))
    if os.path.realpath(p) != os.path.abspath(p):
        raise ValueError('path')
    return p


def _read(path):
    with open(path, 'rb') as f:
        data = f.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError('size')
    return data


def _atomic(path, data):
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    if os.path.realpath(path) != os.path.abspath(path):
        raise ValueError('path')
    fd, tmp = tempfile.mkstemp(prefix='.hds-bt-', dir=os.path.dirname(path))
    try:
        os.chmod(tmp, 0o600)
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def _address(text):
    value = (text or '').strip(': \n\t').upper()
    if not ADDRESS.fullmatch(value):
        raise ValueError('address')
    return value


def _octets(device, tag, count):
    text = device.findtext(tag) or ''
    if re.sub(r'[0-9a-fA-F\s,:]', '', text):
        raise ValueError('octets')
    data = bytes.fromhex(re.sub(r'[\s,:]', '', text))
    if len(data) != count or (tag != "penc_rand" and not any(data)):
        raise ValueError('octets')
    return data


def _source(root):
    config = _read(_path(root, 'etc/enigma2/bt/bt_config.xml'))
    data = _read(_path(root, 'etc/enigma2/bt/bt_devices.xml'))
    adapter = _address(ET.fromstring(config).findtext('.//bd_addr'))
    # Adaptorul trebuie sa existe chiar in sistemul pornit, nu numai in copia restaurata.
    found = False
    base = _path(root, 'sys/class/bluetooth')
    try:
        nodes = os.listdir(base)
    except FileNotFoundError:
        nodes = []
    for node in nodes:
        if re.fullmatch(r'hci[0-9]+', node):
            try:
                with open(os.path.join(base, node, 'address'), encoding='ascii') as f:
                    found |= _address(f.read()) == adapter
            except (OSError, ValueError):
                continue
    if not found:
        return None
    devices = []
    for device in ET.fromstring(data).findall('.//device')[:32]:
        try:
            address = _address(device.findtext('bd_addr'))
            key = _octets(device, 'penc_ltk', 16)
            rand = _octets(device, 'penc_rand', 8)
            ediv = int(device.findtext('penc_ediv') or '-1')
            size = int(device.findtext('penc_key_size') or '0')
            level = int(device.findtext('penc_sec_level') or '1')
            kind = int(device.findtext('ble_addr_type') or '0')
            if not (0 <= ediv <= 65535 and 7 <= size <= 16 and kind in (0, 1)):
                raise ValueError('fields')
            name = ''.join(c for c in (device.findtext('device_name') or 'Bluetooth remote') if c.isprintable())[:128]
            item = {'address': address, 'name': name, 'type': 'random' if kind else 'public',
                'key': key.hex().upper(), 'rand': str(int.from_bytes(rand, 'little')),
                'ediv': str(ediv), 'size': str(size), 'authenticated': 'true' if level > 1 else 'false'}
            try:
                item['irk'] = _octets(device, 'prid_irk', 16).hex().upper()
            except ValueError:
                pass
            devices.append(item)
        except (ValueError, TypeError):
            continue
    return adapter, hashlib.sha256(config + b'\0' + data).hexdigest(), devices


def _state(root):
    path = _path(root, 'home/root/hds-bt-restaurate.json')
    try:
        value = json.loads(_read(path).decode('ascii'))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError, UnicodeError):
        return {}


def _save(root, state):
    _atomic(_path(root, 'home/root/hds-bt-restaurate.json'), json.dumps(state, sort_keys=True).encode('ascii'))


def perecheNoua(root='/'):
    """Dupa Pair intentionat, vechea sursa restaurata nu mai inlocuieste cheia noua."""
    with LOCK:
        try:
            source = _source(root)
            if source:
                adapter, digest, devices = source
                state = _state(root)
                state[adapter] = digest
                _save(root, state)
        except (OSError, ValueError, ET.ParseError):
            pass


def _serviciuImplicit(action):
    subprocess.run(['/etc/init.d/bluetooth', action], check=True,
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
    import time
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        alive = subprocess.run(['pidof', 'bluetoothd'], stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2).returncode == 0
        if alive == (action == 'start'):
            break
        time.sleep(0.1)
    else:
        raise OSError('bluetooth_service_transition_timeout')


def importa(root='/', fortat=False, service=None):
    """Restaurarea explicita poate reface cheia existenta; pornirea consuma sursa o singura data."""
    with LOCK:
        try:
            source = _source(root)
            if source is None:
                return 0
            adapter, digest, devices = source
            state = _state(root)
            if not fortat and state.get(adapter) == digest:
                return 0
            plan = []
            for item in devices:
                path = _path(root, 'var/lib/bluetooth/%s/%s/info' % (adapter, item['address']))
                cp = configparser.ConfigParser(interpolation=None)
                cp.optionxform = str
                try:
                    cp.read_string(_read(path).decode('utf-8'))
                except FileNotFoundError:
                    cp['General'] = {'Name': item['name'], 'AddressType': item['type'],
                        'SupportedTechnologies': 'LE;', 'Trusted': 'true', 'Blocked': 'false',
                        'Services': '00001800-0000-1000-8000-00805f9b34fb;00001801-0000-1000-8000-00805f9b34fb;00001812-0000-1000-8000-00805f9b34fb;'}
                cp['LongTermKey'] = {'Key': item['key'], 'Rand': item['rand'], 'EDiv': item['ediv'],
                    'EncSize': item['size'], 'Authenticated': item['authenticated']}
                if 'irk' in item:
                    cp['IdentityResolvingKey'] = {'Key': item['irk']}
                out = io.StringIO()
                cp.write(out, space_around_delimiters=False)
                plan.append((path, out.getvalue().encode('utf-8')))
            if not plan:
                return 0
            if service is None and root == '/':
                service = _serviciuImplicit
            stopped = False
            written = []
            try:
                if service:
                    stopped = True
                    service('stop')
                for path, data in plan:
                    try:
                        old = _read(path)
                    except FileNotFoundError:
                        old = None
                    backup = path + '.hds-inainte'
                    if old is not None and not os.path.exists(backup):
                        _atomic(backup, old)
                    written.append((path, old))
                    _atomic(path, data)
                state[adapter] = digest
                _save(root, state)
            except Exception:
                for path, old in reversed(written):
                    if old is None:
                        if os.path.exists(path):
                            os.unlink(path)
                    else:
                        _atomic(path, old)
                raise
            finally:
                if stopped:
                    service('start')
            return len(plan)
        except FileNotFoundError:
            return 0
        except (OSError, ValueError, configparser.Error, ET.ParseError, subprocess.SubprocessError):
            print('[HdsBluetooth] restored_pairing_import_failed')
            return 0
