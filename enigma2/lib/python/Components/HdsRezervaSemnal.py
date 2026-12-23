# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Indicative margin and last observed quality before signal loss, on transponder."""
import json
import os
import threading
import time

PATH = os.environ.get('HDS_PRAG_SEMNAL', '/etc/enigma2/hds-prag-semnal.json')
FIELDS = ('orbital_position', 'frequency', 'symbol_rate', 'polarization', 'system', 'modulation',
          'fec_inner', 'is_id', 'pls_mode', 'pls_code')
# ETSI EN 302 307 V1.1.2, table 13: Ideal Es/No QEF in AWGN, normal frames.
# https://www.etsi.org/deliver/etsi_en/302300_302399/302307/01.01.02_60/en_302307v010102p.pdf Indices
# are eDVBFrontendParametersSatellite from frontendparms.h. Not a threshold measured on the receiver.
IDEAL = {1: {1: 1.00, 2: 3.10, 3: 4.03, 4: 5.18, 6: 6.20, 7: 2.23, 8: 4.68, 9: 6.42},
         2: {2: 6.62, 3: 7.91, 4: 9.35, 6: 10.69, 7: 5.50, 9: 10.98}}


def key(tp):
    if not isinstance(tp, dict) or not tp.get('frequency') or 'orbital_position' not in tp:
        return None
    normalized = dict(tp)
    normalized.setdefault('polarization', tp.get('polarisation', -1))
    normalized.setdefault('fec_inner', tp.get('fec', -1))
    try:
        return ':'.join(str(int(normalized.get(field, -1))) for field in FIELDS)
    except (TypeError, ValueError):
        return None


def native_db(value):
    # 0 and sentinel are frequencies on drivers without dB measurement. We do not estimate from an uncalibrated percentage.
    return round(value / 100.0, 2) if isinstance(value, (int, float)) and 0 < value <= 10000 else None


def _background(function):
    thread = threading.Thread(target=function, name='HdsPragSemnal', daemon=True)
    thread.start()


class Store:
    def __init__(self, path=PATH, launch=_background, clock=time.monotonic):
        self.path, self.launch, self.clock = path, launch, clock
        self.data, self.last = {}, {}
        self.lock = threading.RLock()
        self.loaded, self.writing, self.dirty = False, False, False
        self.next_write = 0
        self.launch(self._load)

    def _load(self):
        try:
            with open(self.path, encoding='utf-8') as stream:
                text = stream.read(1024 * 1024 + 1)
            value = json.loads(text) if len(text) <= 1024 * 1024 else {}
            rows = value.get('tp', {}) if value.get('version') == 1 else {}
            rows = {k: v for k, v in rows.items() if isinstance(k, str) and len(k) < 200
                    and isinstance(v, dict) and isinstance(v.get('percent'), (int, float))
                    and 0 < v['percent'] <= 100 and isinstance(v.get('at'), (int, float))}
        except (OSError, ValueError, AttributeError, TypeError):
            rows = {}
        with self.lock:
            rows.update(self.data)
            self.data, self.loaded = rows, True

    def sample(self, source, tp, status, moving=False):
        if not isinstance(status, dict):
            return
        ident, now = key(tp), self.clock()
        state = status.get('tuner_state', '')
        locked = state == 'LOCKED' if state else bool(status.get('tuner_locked'))
        lost = state in ('LOSTLOCK', 'FAILED') or (not state and 'tuner_locked' in status and not status['tuner_locked'])
        quality = status.get('tuner_signal_quality')
        percent = int(quality) * 100 // 65536 if isinstance(quality, (int, float)) and 0 <= quality <= 65536 else None
        with self.lock:
            previous = self.last.pop(source, None)
            if not ident or moving or state == 'TUNING':
                return
            if locked and percent is not None and percent > 0:
                self.last[source] = (ident, now, percent, native_db(status.get('tuner_signal_quality_db')))
            elif lost and previous and previous[0] == ident and now - previous[1] <= 6:
                self.data[ident] = {'percent': previous[2], 'db': previous[3], 'at': time.time()}
                if len(self.data) > 1000:
                    self.data = dict(sorted(self.data.items(), key=lambda item: item[1]['at'])[-1000:])
                self.dirty = True
            save = self.loaded and self.dirty and not self.writing and now >= self.next_write
            if save:
                self.writing, self.dirty, self.next_write = True, False, now + 60
                snapshot = dict(self.data)
        if save:
            self.launch(lambda: self._save(snapshot))

    def _save(self, snapshot):
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path + '.nou', 'w', encoding='ascii') as stream:
                json.dump({'version': 1, 'tp': snapshot}, stream, ensure_ascii=True)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(self.path + '.nou', self.path)
        except OSError:
            with self.lock:
                self.dirty = True
        finally:
            with self.lock:
                self.writing = False

    def info(self, tp, quality=None, db=None):
        ident, snr = key(tp), native_db(db)
        threshold = IDEAL.get(tp.get('modulation'), {}).get(tp.get('fec', tp.get('fec_inner'))) if tp and tp.get('system') == 1 else None
        with self.lock:
            learned = dict(self.data.get(ident) or {})
        return {'db': snr, 'ideal_db': threshold,
                'margin_db': round(snr - threshold, 2) if snr is not None and threshold is not None else None,
                'last_loss_percent': learned.get('percent'),
                'margin_percent': quality - learned['percent'] if quality is not None and learned else None}


_STORE = None


def store():
    global _STORE
    if _STORE is None:
        _STORE = Store()
    return _STORE
