# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Signal history, DVB-S2 reference and optional local alignment tone."""
from collections import deque
import math
import struct
import threading
import time

# ETSI EN 302 307, table 13: ideal Es/N0, normal frames, AWGN.
# frontendparms.h: FEC_5_6 = 4, FEC_4_5 = 8.
IDEAL = {1: {1: 1.00, 2: 3.10, 3: 4.03, 4: 5.18, 6: 6.20, 7: 2.23, 8: 4.68, 9: 6.42},
         2: {2: 6.62, 3: 7.91, 4: 9.35, 6: 10.69, 7: 5.50, 9: 10.98},
         4: {2: 8.97, 3: 10.21, 4: 11.61, 6: 12.89, 8: 11.03, 9: 13.13},
         5: {3: 12.73, 4: 14.28, 6: 15.69, 8: 13.64, 9: 16.05}}


def enabled(name):
    try:
        from Components.config import config
        return bool(getattr(config.usage, name).value)
    except (AttributeError, KeyError):
        return False


def reference(tp):
    if not isinstance(tp, dict) or tp.get('system') != 1 or not tp.get('hds_modcod_read'):
        return None
    return IDEAL.get(tp.get('modulation'), {}).get(tp.get('fec_inner'))


def network_info(sections, tsid, onid):
    from Components.HdsAnalizaFlux import citeste_nit, descriptori
    result = {}
    for section in sections:
        parsed = citeste_nit(section)
        if not parsed or section[0] != 0x40 or not section[5] & 1:
            continue
        result.update(name=parsed['nume'], network_id=parsed['retea_id'])
        start = 10 + ((section[8] & 15) << 8 | section[9])
        end = len(section) - 4
        if start + 2 > end:
            continue
        limit = min(end, start + 2 + ((section[start] & 15) << 8 | section[start + 1]))
        pos = start + 2
        while pos + 6 <= limit:
            size = (section[pos + 4] & 15) << 8 | section[pos + 5]
            if pos + 6 + size > limit:
                break
            transport = int.from_bytes(section[pos:pos + 2], 'big')
            original = int.from_bytes(section[pos + 2:pos + 4], 'big')
            if (transport, original) == (tsid, onid):
                for tag, data in descriptori(section, pos + 6, pos + 6 + size):
                    if tag == 0x43 and len(data) == 11:
                        digits = [(data[4] >> 4), data[4] & 15, data[5] >> 4, data[5] & 15]
                        if all(digit < 10 for digit in digits):
                            orbital = sum(digit * weight for digit, weight in zip(digits, (1000, 100, 10, 1)))
                            if orbital <= 1800:
                                result['orbital_position'] = orbital if data[6] & 128 or orbital == 0 else 3600 - orbital
            pos += 6 + size
    return result


class NetworkReader:
    def __init__(self, demux, callback, ids):
        from Components.HdsAnalizaFlux import SursaDemux
        from enigma import eTimer
        self.source, self.fd, self.rest = SursaDemux(demux), None, b''
        self.callback, self.ids, self.sections = callback, ids, {}
        self.timer, self.deadline = eTimer(), time.monotonic() + 12
        self.timer.callback.append(self.poll)
        try:
            self.fd = self.source.sectiuni(0x10, 0x40)
            self.timer.start(100, True)
        except Exception:
            self.stop()

    def stop(self):
        self.timer.stop()
        if self.fd is not None:
            self.source.inchide(self.fd)
            self.fd = None

    def poll(self):
        from Components.HdsAnalizaFlux import imparte, sectiune, antet
        try:
            for unused in range(16):
                data = self.source.citeste(self.fd)
                if not data:
                    break
                parts, self.rest = imparte(data, self.rest)
                for part in parts:
                    part = sectiune(part)
                    if part and part[0] == 0x40 and part[5] & 1:
                        key = antet(part)
                        # A changed network/version never leaves mixed sections in the result.
                        if self.sections and next(iter(self.sections))[1:3] != key[1:3]:
                            self.sections.clear()
                        self.sections[key] = part
            if self.sections:
                self.callback(network_info(self.sections.values(), *self.ids()))
            complete = self.sections and len(self.sections) == next(iter(self.sections))[4] + 1
            if complete or time.monotonic() >= self.deadline:
                self.stop()
            else:
                self.timer.start(100, True)
        except Exception as error:
            print('[HdsSignalNIT] %s' % error)
            self.stop()


class History:
    def __init__(self):
        self.reset()

    def reset(self):
        self.points, self.peak = deque(maxlen=61), None

    def sample(self, now, value):
        second = int(now)
        if value is not None:
            value = max(0, min(100, int(value)))
            self.peak = value if self.peak is None else max(self.peak, value)
        if self.points and self.points[-1][0] == second:
            self.points[-1] = (second, value)
        else:
            self.points.append((second, value))
        while self.points and self.points[0][0] <= second - 60:
            self.points.popleft()

    def values(self, now):
        points, end = dict(self.points), int(now)
        return [points.get(second) for second in range(end - 59, end + 1)]

    def graph(self, now):
        values = self.values(now)
        return ''.join(' ' if values[i] is None else '\u2581\u2582\u2583\u2584\u2585\u2586\u2587\u2588'[min(7, values[i] * 8 // 101)]
                       for i in range(0, 60, 3))


def pcm(quality, rate=16000):
    quality = max(0, min(100, int(quality or 0)))
    frequency, count = 220 + quality * 9, rate // 10
    return b''.join(struct.pack('<h', int(1800 * math.sin(2 * math.pi * frequency * i / rate)
                                         * min(1, i / 80.0, (count - i - 1) / 80.0))) for i in range(count))


class Tone:
    """The UI updates a number; a single worker owns the nonblocking ALSA device."""
    def __init__(self):
        self.worker, self.stop_event = None, threading.Event()
        self.quality, self.active, self.failed = 0, False, False

    def update(self, quality, active, alignment=False):
        self.quality = quality or 0
        if active and alignment:
            from enigma import eDVBVolumecontrol
            active = not eDVBVolumecontrol.getInstance().isMuted()
        self.active = bool(active and (alignment or enabled('hds_semnal_ton')))
        if self.active and not self.failed and (self.worker is None or not self.worker.is_alive()):
            self.stop_event = threading.Event()
            self.worker = threading.Thread(target=self._run, name='HdsSignalTone', daemon=True)
            self.worker.start()
        elif not self.active:
            self.stop_event.set()
            self.failed = False

    def _run(self):
        import ctypes as C
        handle, event = C.c_void_p(), self.stop_event
        try:
            lib = C.CDLL('libasound.so.2')
            lib.snd_pcm_open.argtypes = [C.POINTER(C.c_void_p), C.c_char_p, C.c_int, C.c_int]
            lib.snd_pcm_set_params.argtypes = [C.c_void_p, C.c_int, C.c_int, C.c_uint, C.c_uint, C.c_int, C.c_uint]
            lib.snd_pcm_writei.argtypes, lib.snd_pcm_writei.restype = [C.c_void_p, C.c_void_p, C.c_ulong], C.c_long
            lib.snd_pcm_close.argtypes = lib.snd_pcm_prepare.argtypes = [C.c_void_p]
            if lib.snd_pcm_open(C.byref(handle), b'default', 0, 1) < 0:
                raise OSError('sound device busy or unavailable')
            if lib.snd_pcm_set_params(handle, 2, 3, 1, 16000, 1, 100000) < 0:
                raise OSError('sound format unavailable')
            while self.active and not event.is_set():
                data = pcm(self.quality)
                buffer, offset, deadline = C.create_string_buffer(data), 0, time.monotonic() + 0.3
                while offset < len(data) and not event.is_set() and time.monotonic() < deadline:
                    result = lib.snd_pcm_writei(handle, C.byref(buffer, offset), (len(data) - offset) // 2)
                    if result > 0:
                        offset += result * 2
                    elif result == -32:
                        lib.snd_pcm_prepare(handle)
                    else:
                        event.wait(0.01)
                event.wait(max(0.15, 1.0 - self.quality * 0.008))
        except (OSError, AttributeError) as error:
            self.failed = True
            print('[HdsSignalTone] %s' % error)
        finally:
            if handle.value:
                lib.snd_pcm_close(handle)


_TONE = Tone()


def tone(quality, active, alignment=False):
    _TONE.update(quality, active, alignment)
