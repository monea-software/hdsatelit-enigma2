# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Offer shared software video when an external player exposes no video track."""
import json
import queue
import subprocess
import threading
from types import SimpleNamespace


def inspect(source):
    # Compressed routes already available on the supported boards, not a decoder list.
    board = ('h264', 'hevc', 'mpeg1video', 'mpeg2video', 'mpeg4', 'vc1', 'wmv3')
    try:
        result = subprocess.run(['/usr/libexec/hds-software-probe', '-v', 'error',
            '-threads', '1', '-probesize', '1048576', '-analyzeduration', '1000000',
            '-select_streams', 'v:0', '-show_entries', 'stream=codec_name,width,height',
            '-of', 'json', source], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=7, check=False)
        if result.returncode or len(result.stdout) > 4096:
            return None
        data = json.loads(result.stdout)
        if not isinstance(data, dict):
            return None
        streams = data.get('streams') or []
        if not isinstance(streams, list):
            return None
        stream = streams[0] if streams else {}
        if not isinstance(stream, dict):
            return None
        codec = stream.get('codec_name', '')
        width, height = int(stream.get('width', 0)), int(stream.get('height', 0))
        if not codec or codec in board or not (0 < width <= 8192 and 0 < height <= 8192):
            return None
        mime = 'h266' if codec == 'vvc' else codec
        return SimpleNamespace(fel='video', tehnic='video/x-%s,width=%d,height=%d' %
            (mime, width, height), external=True)
    except (OSError, ValueError, TypeError, subprocess.TimeoutExpired):
        return None


class Bridge:
    def __init__(self, session):
        from enigma import eTimer
        self.session = session
        self.results = queue.Queue(maxsize=1)
        self.generation = 0
        self.declined_key = None
        self.pending = None
        self.worker = None
        self.timer = eTimer()
        self.timer.callback.append(self._poll)
        session.nav.event.append(self._event)

    def decline(self, key):
        # A player can still report the old service while its screens close.
        # Leave any running worker to be drained by the next generation.
        self.declined_key = key
        self.pending = None
        self.timer.stop()

    def _event(self, event):
        from enigma import iPlayableService
        if event not in (iPlayableService.evStart, iPlayableService.evEnd):
            return
        self.generation += 1
        self.pending = None
        self.timer.stop()
        if event != iPlayableService.evStart:
            return
        self.declined_key = None
        from Components.HdsIptvReconectare import redaServiceApp
        ref = self.session.nav.getCurrentlyPlayingServiceReference()
        if ref is None or ref.getData(7) or not redaServiceApp(ref.type):
            return
        self.pending = (self.generation, ref.toString())
        self.timer.start(2000, True)

    def _poll(self):
        from enigma import iServiceInformation as I
        from Components import HdsSoftwareVideo as S
        if self.pending is None:
            return
        generation, serial = self.pending
        ref = self.session.nav.getCurrentlyPlayingServiceReference()
        if ref is None or ref.toString() != serial or generation != self.generation:
            self.pending = None
            return
        if self.worker is not None:
            try:
                completed, verdict = self.results.get_nowait()
            except queue.Empty:
                self.timer.start(100, True)
                return
            self.worker = None
            if completed != generation:
                self.timer.start(100, True)
                return
            self.pending = None
            if verdict is not None:
                service = self.session.nav.getCurrentService()
                info = service and service.info()
                if info is None or info.getInfo(I.sVideoWidth) <= 0:
                    S.propose(self.session, ref, None, verdict)
            return
        service = self.session.nav.getCurrentService()
        info = service and service.info()
        try:
            if info is not None and info.getInfo(I.sVideoWidth) > 0:
                self.pending = None
                return
        except (AttributeError, TypeError):
            pass
        source = ref.getPath()
        if not source or not source.startswith(('http://', 'https://', '/media/')):
            self.pending = None
            return
        def work():
            self.results.put((generation, inspect(source)))
        self.worker = threading.Thread(target=work, name='hds-codec-probe', daemon=True)
        try:
            self.worker.start()
        except (RuntimeError, MemoryError) as e:
            # LOT2212A: without a thread the codec of this channel is not looked for; the playback goes on.
            self.worker = self.pending = None
            print('[HdsCodecBridge] %r' % (e,))
            return
        self.timer.start(100, True)
