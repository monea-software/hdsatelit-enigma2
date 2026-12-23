# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Stop only network readers with explicit continuous failures, for one hour.

The worker uses the module's local API. Does not modify original lists,
does not replace accounts, does not consider missing ECMs a connection error.
Persistent state contains only fingerprints, never access data or labels.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import threading
import time
from datetime import datetime
from urllib.parse import unquote, urlencode

ORA = 3600.0
INTERVAL = 30
FISIER = '/etc/enigma2/hds-cititoare-oprite.json'
RELE = frozenset(('ERROR', 'FAILURE', 'LOGIN FAILED', 'LOGIN FAILED!', 'LOGINFAILED',
                  'CONNECTION REFUSED', 'REFUSED', 'TIMEOUT', 'TIMED OUT'))
BUNE = frozenset(('OK', 'CARDOK', 'CONNECTED', 'ACTIVE'))
_REFUZ = re.compile(r'connect(?:ion)?[^\n]*(?:fail|refus|timed? out|timeout)|login\s+(?:fail|error)|network is unreachable|no route to host', re.I)
_DATA_LOG = re.compile(r'^(\d{4}/\d\d/\d\d \d\d:\d\d:\d\d)')
_READER_LOG = re.compile(r'\(reader\)\s+(.*?)\s+\[[^]]+\]')


def _amprenta(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()


def identitati_server(path, server_id=None, etat=False):
    """Opaque identities of current blocks; enable does not change identity.

    Content is used only locally for the fingerprint, not returned or
    logged. Duplicate labels cannot be acted upon without ambiguity.
    """
    path = Path(path)
    with path.open('rb') as stream:
        before = os.fstat(stream.fileno())
        data = stream.read(1024 * 1024 + 1)
        after = os.fstat(stream.fileno())
    if len(data) > 1024 * 1024 or (before.st_mtime_ns, before.st_size) != (after.st_mtime_ns, after.st_size):
        raise ValueError('config-generation')
    rows, section, block = {}, '', {}
    def finish():
        if section == 'reader' and block.get('label'):
            label = block['label']
            identity_fields = {k: block.get(k, '') for k in ('label', 'protocol', 'device', 'user', 'password', 'key')}
            identity_fields['protocol'] = {'newcamd525': 'newcamd', 'cs357x': 'camd35',
                'cccam_ext': 'cccam'}.get(identity_fields['protocol'].lower(), identity_fields['protocol'].lower())
            identity_fields['device'] = ','.join(v.strip() for v in identity_fields['device'].split(','))
            identity_fields['key'] = ''.join(identity_fields['key'].split()).lower()
            identity = _amprenta([server_id or str(path.absolute()), identity_fields])
            rows[label] = None if label in rows else ((identity, block.get('enable', '1') != '0') if etat else identity)
    for line in data.decode('utf-8', 'strict').splitlines():
        line = line.strip()
        if not line or line.startswith(('#', ';')):
            continue
        if line.startswith('[') and line.endswith(']'):
            finish()
            section, block = line[1:-1].strip().lower(), {}
        elif section == 'reader' and '=' in line:
            key, value = line.split('=', 1)
            key = key.strip().lower()
            block[key] = value.strip()
    finish()
    return rows


class Stare:
    def __init__(self, path):
        self.path = Path(path)
        try:
            saved = json.loads(self.path.read_text(encoding='utf-8'))
            if not isinstance(saved, dict):
                saved = {}
            self.oprite = {v for v in saved.get('oprite', []) if isinstance(v, str) and
                           len(v) == 64 and all(c in '0123456789abcdef' for c in v)}
        except (OSError, ValueError, TypeError):
            self.oprite = set()
        self.interupe()

    def interupe(self):
        self.generatie, self.ultimul, self.rele, self.conectate = None, None, {}, set()

    def _salveaza(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix='.hds-cititoare-', dir=str(self.path.parent))
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as stream:
                json.dump({'versiune': 1, 'oprite': sorted(self.oprite)}, stream)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(tmp, self.path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

    def pas(self, generatie, rows, activ, acum, aplica, actual, known=None):
        if generatie != self.generatie or self.ultimul is None or not 0 <= acum - self.ultimul <= INTERVAL * 3:
            self.interupe()
            self.generatie = generatie
        self.ultimul = acum
        present = set(known) if known is not None else {r['id'] for r in rows}
        changed = bool(self.oprite - present)
        self.oprite.intersection_update(present)
        for row in rows:
            key = row['id']
            if row['enabled'] and key in self.oprite:
                self.oprite.remove(key)  # user/source already re-enabled it
                changed = True
            if not activ:
                self.rele.pop(key, None)
                if key in self.oprite and not row['enabled'] and actual():
                    if aplica(row, True):
                        self.oprite.remove(key)
                        self._salveaza()
                continue
            state = row['status'].strip().upper()
            if state in BUNE:
                self.conectate.add(key)
            if not row['network'] or not row['enabled'] or key in self.conectate or state not in RELE:
                self.rele.pop(key, None)
                continue
            start = self.rele.setdefault(key, acum)
            if acum - start < ORA or not actual():
                continue
            # Durable intent precedes the module's change, including crash recovery.
            self.oprite.add(key)
            try:
                self._salveaza()
            except Exception:
                self.oprite.discard(key)
                raise
            if not actual() or not aplica(row, False):
                self.oprite.discard(key)
                self._salveaza()
            self.rele.pop(key, None)
        if changed:
            self._salveaza()
        if not activ:
            self.rele.clear()
            self.conectate.clear()


class Client:
    def __init__(self, port, protocol, nume, server, viu, cere=None, server_id=None):
        from Components import HdsJurnalModul as J
        self.J, self.port, self.protocol, self.nume = J, port, protocol, nume
        self.server, self.viu = Path(server), viu
        self.server_id = server_id
        self.cere = cere or J.cere_http
        self.api, self.intrare, self.incercata = None, None, False
        self.auth_stop = False

    def _cerere(self, path):
        if self.auth_stop:
            raise ValueError('api-auth')
        response = self.cere(self.protocol, self.port, path, self.intrare, self.J.TERMEN)
        if response.cod == 401 and not self.incercata:
            self.incercata = True
            self.intrare = self.J._date_intrare(self.port)
            if self.intrare:
                response = self.cere(self.protocol, self.port, path, self.intrare, self.J.TERMEN)
        if response.cod == 401:
            self.auth_stop = True
        return response

    def _get(self, part, action=None, label=None):
        if self.auth_stop:
            raise ValueError('api-auth')
        if action and not self.viu():
            raise ValueError('generation')
        params = dict(part=part)
        if action:
            params.update(action=action, label=label)
        apis = (self.api,) if self.api else self.J.ordine_api(self.nume)
        for api in apis:
            path = '/%s.json?%s' % (api, urlencode(params))
            response = self._cerere(path)
            if response.cod == 404:
                continue
            if response.cod == 401:
                self.auth_stop = True
            if response.cod != 200 or len(response.date) >= self.J.OCTETI_MAXIM:
                raise ValueError('api-unavailable')
            data = self.J._radacina(json.loads(response.date))
            self.api = api
            return data
        raise ValueError('api-unsupported')

    def _refuzuri_recente(self, status, labels):
        """OFF alone also means unused. Require a recent explicit connection error.

        Compare the log clock to the CAM's clock, not the receiver's timezone.
        The log text never leaves this call or enters the persisted state.
        """
        result = set()
        try:
            now = datetime.strptime(status['curdate'] + ' ' + status['curtime'], '%Y-%m-%d %H:%M:%S')
            response = self._cerere('/%s.html?part=status&appendlog=1' % self.api)
            if response.cod != 200 or len(response.date) >= self.J.OCTETI_MAXIM:
                return result
            match = self.J._LOG.search(response.date.decode('utf-8', 'replace'))
            if not match:
                return result
            labels = set(labels)
            for line in match.group(1).splitlines():
                line = line.strip()
                stamp = _DATA_LOG.match(line)
                reader = _READER_LOG.search(line)
                if not stamp or not reader or reader[1] not in labels or not _REFUZ.search(line[reader.end():]):
                    continue
                when = datetime.strptime(stamp[1], '%Y/%m/%d %H:%M:%S')
                if 0 <= (now - when).total_seconds() <= INTERVAL * 3:
                    result.add(reader[1])
        except (KeyError, ValueError, UnicodeError):
            pass
        return result

    def fotografie(self):
        before = identitati_server(self.server, self.server_id)
        status = self._get('status')
        clients = status.get('status', {}).get('client', [])
        readers = self._get('readerlist').get('readers')
        if not isinstance(readers, list) or not isinstance(clients, list):
            raise ValueError('api-shape')
        if before != identitati_server(self.server, self.server_id) or not self.viu():
            raise ValueError('generation')
        states = {unquote(c.get('rname_enc') or ''): c for c in clients if isinstance(c, dict) and c.get('type') == 'p'}
        off = [label for label, c in states.items() if (c.get('connection') or {}).get('status') == 'OFF']
        failures = self._refuzuri_recente(status, off) if off else set()
        rows = []
        for item in readers:
            if not isinstance(item, dict):
                continue
            label = item.get('label') or ''
            identity = before.get(label)
            if not identity:
                continue
            client = states.get(label, {})
            rows.append({'id': identity, 'label': label, 'network': item.get('type') == 'p',
                'enabled': str(item.get('enabled')) == '1',
                'status': 'CONNECTION REFUSED' if label in failures else (client.get('connection') or {}).get('status') or ''})
        if before != identitati_server(self.server, self.server_id) or not self.viu():
            raise ValueError('generation')
        return before, rows

    def aplica(self, row, enabled):
        # Re-read identity, process and actual enabled state at the action boundary.
        if enabled:
            ids = identitati_server(self.server, self.server_id)
            current = self._get('readerlist').get('readers', [])
            if ids != identitati_server(self.server, self.server_id) or not self.viu():
                raise ValueError('generation')
            match = next((dict(id=ids.get(r.get('label')), enabled=str(r.get('enabled')) == '1')
                          for r in current if r.get('label') == row['label'] and ids.get(r.get('label')) == row['id']), None)
        else:
            _ids, current = self.fotografie()
            match = next((r for r in current if r['id'] == row['id'] and r['label'] == row['label']), None)
        if not match or match['enabled'] == enabled or not self.viu():
            return False
        if not enabled and (not match['network'] or match['status'].strip().upper() not in RELE):
            return False
        after = self._get('readerlist', 'enable' if enabled else 'disable', row['label']).get('readers', [])
        changed = any(r.get('label') == row['label'] and (str(r.get('enabled')) == '1') == enabled for r in after)
        if changed:
            saved = identitati_server(self.server, self.server_id, etat=True).get(row['label'])
            if saved != (row['id'], enabled) or not self.viu():
                raise OSError('reader-save-or-generation')
        return changed


def activata():
    from Components.config import config
    return bool(config.misc.hds_acces_paza_cititoare.value)


def _nastere(system, pid):
    if os.name == 'nt':
        from Components.HdsAccesWindows import identitate
        return identitate(pid)
    text = system.citeste('/proc/%d/stat' % pid, 4096)
    fields = text[text.rfind(')') + 1:].split()
    return fields[19] if len(fields) > 19 else None


class Lucrator:
    def __init__(self, ceas=None):
        from enigma import eTimer
        self.ceas = ceas or time.monotonic
        self.stari, self.clienti, self.ocupat = {}, {}, False
        self.timer = eTimer()
        self.timer.callback.append(self.pas)
        self.timer.start(INTERVAL * 1000, False)

    def pas(self):
        if not self.ocupat:
            self.ocupat = True
            threading.Thread(target=self._lucreaza, daemon=True).start()

    def _lucreaza(self):
        try:
            from Components import HdsModuleAcces as M
            system = M.SistemAcces()
            if M.in_curs() is not None or M._import_ocupat():
                for state in self.stari.values():
                    state.interupe()
                return
            stari = M.feluri_de_aratat(system, pregateste=False)
            # Only the selected, running module can participate in this check.
            from copy import copy
            selected = []
            for state in stari:
                live = [e for e in state.emulatoare if e.ales and e.pids]
                if live:
                    entry = copy(state)
                    entry.emulatoare = live
                    selected.append(entry)
            if not selected:
                for state in self.stari.values():
                    state.interupe()
                return
            folders = M.dosare_configurare(system, selected)
            for item in M.interfete_web(system, selected, externe=False):
                module = next((e for s in stari if s.fel == item.get('fel') for e in s.emulatoare
                               if e.sufix == item['sufix'] and e.pids and e.ales), None)
                folder = next((f['dosar'] for f in folders if f['fel'] == item.get('fel') and f['sufix'] == item['sufix']), '')
                if not module or not folder:
                    continue
                server = next((Path(system.cale(folder)) / (n + '.server') for n in ('ncam', 'oscam')
                               if (Path(system.cale(folder)) / (n + '.server')).is_file()), None)
                if not server:
                    continue
                # The private copy of OSCam gets a new directory name with every list; the readers stopped here
                # must still be found after that.
                server_id = re.sub(r'(/\.hds-import)/gen-[^/]+$', r'\1', folder.rstrip('/')) + '/' + server.name
                state_key = _amprenta(server_id)
                state = self.stari.get(state_key)
                if state is None:
                    state = Stare(system.cale(FISIER[:-5] + '-' + state_key[:16] + '.json'))
                    self.stari[state_key] = state
                pid = module.pids[0]
                birth = _nastere(system, pid)
                if birth is None:
                    continue
                chosen = activata()
                if not chosen and not state.oprite:
                    state.interupe()
                    return
                def current():
                    return (M.in_curs() is None and not M._import_ocupat() and activata() == chosen
                            and system.legatura('/etc/init.d/' + item['fel']) in (
                                item['fel'] + '.' + item['sufix'], '/etc/init.d/' + item['fel'] + '.' + item['sufix'])
                            and not M.oprit_de_om(system, item['fel'])
                            and _nastere(system, pid) == birth)
                key = (item['fel'], item['sufix'], pid, str(birth), item['port'])
                client = self.clienti.get(key)
                if client is None:
                    self.clienti = {key: Client(item['port'], item['protocol'], item['sufix'], server, current, server_id=server_id)}
                    client = self.clienti[key]
                client.viu = current
                ids, rows = client.fotografie()
                generation = _amprenta([key, ids])
                state.pas(generation, rows, chosen, self.ceas(), client.aplica, current, known=ids.values())
                return  # the selected/live CAM; never act on another process
            for state in self.stari.values():
                state.interupe()
        except Exception:
            # A broken/unauthenticated API is not evidence that a reader failed.
            for state in self.stari.values():
                state.interupe()
        finally:
            self.ocupat = False


_lucrator = None


def porneste():
    global _lucrator
    from Components.config import config
    if not hasattr(config.misc, 'hds_acces_paza_cititoare'):
        return None  # UsageConfig has not been initialized yet.
    if _lucrator is None:
        _lucrator = Lucrator()
    return _lucrator
