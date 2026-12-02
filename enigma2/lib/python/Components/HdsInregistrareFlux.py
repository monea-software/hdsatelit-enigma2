# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Inregistrare TS din proxy-ul propriu; discul si HTTP sunt lucrate numai pe fir."""
from collections import deque
import errno
import os
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import urlopen
from enigma import eTimer, iRecordableService

_PLAYLIST_LIMIT = 1024 * 1024
_SEGMENT_LIMIT = 64 * 1024 * 1024


class _MediaError(Exception):
    pass


class _Connection:
    def __init__(self, owner, callback):
        self.owner, self.callback = owner, callback

    def disconnect(self):
        if self.owner is not None:
            try:
                self.owner._listeners.remove(self.callback)
            except ValueError:
                pass
            self.owner = None

    def __del__(self):
        self.disconnect()


class InregistrareFlux:
    def __init__(self, navigation, reference, channel_id, source, simulated=False, on_result=None):
        self.navigation = navigation
        self.reference = reference
        self.channel_id = str(channel_id)
        self._source = source
        self.simulated = bool(simulated)
        self.filename = None
        self.begin = self.end = -1
        self.name = self.description = self.tags = ''
        self.error = 0
        self.error_description = ''
        self.written_seconds = 0.0
        self.bytes_written = 0
        self.complete = False
        self.started = False
        self.done = False
        self._cancel = threading.Event()
        self._lock = threading.Lock()
        self._events = deque()
        self._listeners = []
        self._worker = None
        self._timer = None
        self._disposed = False
        self._on_result = on_result
        self._result_sent = False
        self._created_file = None
        self._created_meta = None
        self._error_alerted = False

    def __deref__(self):
        return id(self)

    def prepare(self, filename, begTime=-1, endTime=-1, eit_event_id=-1, name='', descr='', tags='', descramble=True, record_ecm=False):
        if self.started or self.done:
            return iRecordableService.errMisconfiguration
        try:
            filename = os.fsdecode(filename)
            if not filename or '\x00' in filename or not os.path.isabs(filename):
                raise ValueError('cale de inregistrare nevalida')
            self.filename = filename
            self.begin, self.end = int(begTime), int(endTime)
            self.name, self.description, self.tags = str(name or ''), str(descr or ''), str(tags or '')
            if record_ecm:
                raise ValueError('fluxul HLS nu are ECM DVB')
            self.error = 0
            return 0
        except (TypeError, ValueError, OverflowError):
            self.error = iRecordableService.errMisconfiguration
            return self.error

    def prepareStreaming(self):
        return iRecordableService.errMisconfiguration

    def connectEvent(self, callback):
        self._listeners.append(callback)
        return _Connection(self, callback)

    def getError(self):
        return self.error

    def frontendInfo(self):
        return None

    def stream(self):
        return None

    def subServices(self):
        return None

    def setYieldsToZap(self, yields):
        return -1

    def setDecodareMaiTarziu(self, on, pe_televizor):
        return -1

    def isRunning(self):
        return self.started and not self.done and not self._cancel.is_set()

    def start(self, simulate=False):
        if simulate:
            return 0
        if self.started:
            return self.error if self.done else 0
        if not self.filename or self.error or self._disposed:
            return self.error or iRecordableService.errMisconfiguration
        try:
            url = self._source()
            parsed = urlsplit(url)
            if parsed.scheme != 'http' or parsed.hostname != '127.0.0.1' or not parsed.path.startswith('/auto/'):
                raise ValueError('sursa inregistrarii nu este proxy-ul local')
        except Exception:
            self.error = iRecordableService.errNoResources
            self.error_description = 'Serviciul de flux nu poate porni.'
            return self.error
        self.started = True
        self.simulated = False
        self._timer = eTimer()
        self._timer.callback.append(self._tick)
        self._timer.start(100)
        self._worker = threading.Thread(target=self._run, args=(url,), name='hds-inreg-flux', daemon=True)
        self._worker.start()
        return 0

    def _queue(self, event):
        with self._lock:
            self._events.append(event)

    def _tick(self):
        with self._lock:
            events = tuple(self._events)
            self._events.clear()
        if not self._disposed and not getattr(self.navigation, '_hdsShuttingDown', False):
            for event in events:
                listeners = tuple(getattr(self.navigation, 'record_event', ())) + tuple(self._listeners)
                for listener in listeners:
                    try:
                        listener(self, event)
                    except Exception:
                        from Components.Element import reportElementError
                        reportElementError(listener)
                if event in (iRecordableService.evRecordFailed, iRecordableService.evRecordWriteError) and not self._error_alerted:
                    self._error_alerted = True
                    try:
                        from Tools.Notifications import AddPopup
                        from Screens.MessageBox import MessageBox
                        AddPopup(text=self.error_description, type=MessageBox.TYPE_ERROR, timeout=0,
                            id='DiskFullMessage' if event == iRecordableService.evRecordWriteError else 'HdsFluxRecording')
                    except Exception:
                        print('[HdsInregistrareFlux] ' + self.error_description)
        with self._lock:
            finished = self.done and not self._events
        if finished and self._timer is not None:
            if not self._result_sent and not self._disposed and callable(self._on_result):
                self._result_sent = True
                self._on_result(self)
            self._timer.stop()
            if self._tick in self._timer.callback:
                self._timer.callback.remove(self._tick)
            self._timer = None
            self._listeners.clear()

    def _playlist(self, url, deadline):
        while not self._cancel.is_set():
            try:
                with urlopen(url, timeout=2) as response:
                    data = response.read(_PLAYLIST_LIMIT + 1)
                if len(data) > _PLAYLIST_LIMIT:
                    raise ValueError('lista HLS prea mare')
                text = data.decode('utf-8')
                if not text.startswith('#EXTM3U'):
                    raise ValueError('raspunsul nu este HLS')
                return text
            except (OSError, URLError, HTTPError):
                if time.monotonic() >= deadline:
                    raise _MediaError('fluxul nu raspunde')
                self._cancel.wait(0.3)
        return ''

    @staticmethod
    def _segments(text, base):
        segments, duration = [], None
        for line in text.splitlines():
            if line.startswith('#EXTINF:'):
                duration = float(line.split(':', 1)[1].split(',', 1)[0])
            elif line and not line.startswith('#'):
                url = urljoin(base, line)
                parsed, origin = urlsplit(url), urlsplit(base)
                if parsed.scheme != origin.scheme or parsed.netloc != origin.netloc or not parsed.path.startswith('/media/'):
                    raise ValueError('segment in afara proxy-ului local')
                if duration is None or not 0 <= duration <= 3600:
                    raise ValueError('durata HLS nevalida')
                segments.append((url, duration))
                duration = None
        return segments

    def _metadata(self):
        reference = self.reference.toString()
        clean = lambda text: str(text).replace('\r', ' ').replace('\n', ' ')
        value = '\n'.join((clean(reference), clean(self.name), clean(self.description), str(self.begin), clean(self.tags))) + '\n'
        with open(self.filename + '.meta', 'x', encoding='utf-8') as target:
            self._created_meta = (os.fstat(target.fileno()).st_dev, os.fstat(target.fileno()).st_ino)
            target.write(value)

    def _run(self, url):
        seen = set()
        first, last_progress = True, time.monotonic()
        ended = False
        try:
            # Niciun dosar fals si nicio suprascriere a unei inregistrari existente.
            with open(self.filename, 'xb') as output:
                self._created_file = (os.fstat(output.fileno()).st_dev, os.fstat(output.fileno()).st_ino)
                self._metadata()
                self._queue(iRecordableService.evStart)
                self._queue(iRecordableService.evTunedIn)
                self._queue(iRecordableService.evRecordRunning)
                while not self._cancel.is_set():
                    text = self._playlist(url, time.monotonic() + 25)
                    if not text:
                        break
                    segments = self._segments(text, url)
                    vod = '#EXT-X-PLAYLIST-TYPE:EVENT' in text or '#EXT-X-PLAYLIST-TYPE:VOD' in text or '#EXT-X-ENDLIST' in text
                    if first and not vod and len(segments) > 2:
                        seen.update(source for source, _ in segments[:-2])
                    first = False
                    for source, duration in segments:
                        if self._cancel.is_set():
                            break
                        if source in seen:
                            continue
                        total = 0
                        try:
                            response = urlopen(source, timeout=3)
                        except OSError as failure:
                            raise _MediaError('segment indisponibil') from failure
                        with response:
                            while not self._cancel.is_set():
                                try:
                                    data = response.read(65536)
                                except OSError as failure:
                                    raise _MediaError('segment intrerupt') from failure
                                if not data:
                                    break
                                total += len(data)
                                if total > _SEGMENT_LIMIT:
                                    raise ValueError('segment HLS prea mare')
                                output.write(data)
                                self.bytes_written += len(data)
                        if self._cancel.is_set():
                            break
                        if total == 0 or total % 188:
                            raise ValueError('segment TS incomplet')
                        output.flush()
                        self.written_seconds += duration
                        seen.add(source)
                        last_progress = time.monotonic()
                    if '#EXT-X-ENDLIST' in text and segments and self.bytes_written and all(source in seen for source, _ in segments) and not self._cancel.is_set():
                        ended = True
                        break
                    if time.monotonic() - last_progress > 45:
                        raise _MediaError('inregistrare fara progres')
                    if not vod:
                        # Inelul live nu lasa setul de segmente sa creasca fara limita.
                        seen.intersection_update(source for source, _ in segments)
                    self._cancel.wait(0.3)
                if self._cancel.is_set() and output.tell() % 188:
                    output.truncate(output.tell() - output.tell() % 188)
                output.flush()
        except OSError as failure:
            if not self._cancel.is_set():
                self.error = iRecordableService.errDiskFull if failure.errno in (errno.ENOSPC, errno.EFBIG) else iRecordableService.errOpenRecordFile
                self.error_description = 'Nu se poate scrie inregistrarea pe discul ales.'
                self._queue(iRecordableService.evRecordWriteError)
        except Exception:
            if not self._cancel.is_set():
                self.error = iRecordableService.errTuneFailed
                self.error_description = 'Fluxul inregistrarii nu este disponibil.'
                self._queue(iRecordableService.evRecordFailed)
        finally:
            empty = False
            if (self.error or self._cancel.is_set()) and not self.bytes_written and self._created_file is not None:
                try:
                    current = os.stat(self.filename, follow_symlinks=False)
                    empty = (current.st_dev, current.st_ino) == self._created_file and current.st_size == 0
                except OSError:
                    pass
            if empty:
                for filename, identity in ((self.filename, self._created_file), (self.filename + '.meta', self._created_meta)):
                    if identity is None:
                        continue
                    try:
                        current = os.stat(filename, follow_symlinks=False)
                        if (current.st_dev, current.st_ino) == identity:
                            os.unlink(filename)
                    except OSError:
                        pass
            with self._lock:
                self.complete = ended and not self.error
                self._events.extend((iRecordableService.evRecordStopped, iRecordableService.evEnd))
                self.done = True

    def stop(self):
        self._cancel.set()
        if self._worker is None:
            self.done = True
        return 0

    def destroy(self, wait=False):
        self._disposed = True
        self.stop()
        if wait and self._worker is not None and self._worker is not threading.current_thread():
            self._worker.join(4)
        if not self._result_sent and callable(self._on_result):
            self._result_sent = True
            self._on_result(self)
        if self._timer is not None:
            self._timer.stop()
            if self._tick in self._timer.callback:
                self._timer.callback.remove(self._tick)
            self._timer = None
        self._listeners.clear()
