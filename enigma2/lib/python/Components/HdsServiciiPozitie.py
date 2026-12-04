# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Coalesce native playback progress without doing file or HTTP I/O in the UI."""
import threading
import time


class Recorder:
    def __init__(self, report, clock=time.monotonic):
        self.report, self.clock = report, clock
        self.condition = threading.Condition()
        self.pending = None
        self.stopped = False
        self.last = clock()
        self.worker = threading.Thread(target=self._run, name="HdsNativeProgress", daemon=True)
        self.worker.start()

    def sample(self, position, duration, final=False, ended=False):
        with self.condition:
            if self.stopped:
                return
            now = self.clock()
            if final or ended or now - self.last >= 30:
                self.pending = (position, duration, ended)
                self.last = now
                self.condition.notify()
            if final:
                self.stopped = True
                self.condition.notify()

    def stop(self):
        with self.condition:
            self.stopped = True
            self.condition.notify()

    def _run(self):
        while True:
            with self.condition:
                self.condition.wait_for(lambda: self.pending is not None or self.stopped)
                value, self.pending = self.pending, None
                stopped = self.stopped
            if value is not None:
                try:
                    self.report(*value)
                except Exception:
                    # The next sample retries. Never expose private details.
                    pass
            if stopped:
                return


def player_class(base, timer_class):
    """Use the normal resume preference and prompt, with a stable account key."""
    class NativePlayer(base):
        skinName = "MoviePlayer"

        def __init__(self, session, reference, bridge):
            self.native_bridge = bridge
            self.native_recorder = Recorder(getattr(bridge, "report_progress", lambda *args: None))
            self.native_ended = False
            try:
                base.__init__(self, session, reference)
                self.skinName = "MoviePlayer"
            except Exception:
                self.native_recorder.stop()
                raise
            self.native_timer = timer_class()
            self.native_timer.callback.append(self.native_tick)
            self.native_timer.start(1000, True)
            self.onClose.insert(0, self.native_stop)

        def downloadCuesheet(self):
            position = getattr(self.native_bridge, "resume_position", 0)
            self.cut_list = [(int(position * 90000), self.CUT_TYPE_LAST)] if position >= 10 else []

        def uploadCuesheet(self):
            pass

        def native_sample(self, final=False):
            current = self.session.nav.getCurrentlyPlayingServiceReference()
            if current is None or current.toCompareString() != self.hdsRefFilm.toCompareString():
                if final:
                    self.native_recorder.stop()
                return
            service = self.session.nav.getCurrentService()
            seek = service.seek() if service else None
            if seek:
                position, duration = seek.getPlayPosition(), seek.getLength()
                if position and not position[0] and position[1] >= 0:
                    self.native_recorder.sample(position[1] / 90000,
                        duration[1] / 90000 if duration and not duration[0] and duration[1] >= 0 else 0,
                        final=final, ended=self.native_ended)
                    return
            if final:
                self.native_recorder.stop()

        def native_tick(self):
            if not self.native_ended:
                self.native_sample()
            self.native_timer.start(1000, True)

        def native_stop(self):
            self.native_timer.stop()
            self.native_sample(final=True)

        def doEofInternal(self, playing):
            if playing:
                self.native_ended = True
                self.native_sample()
            return base.doEofInternal(self, playing)

    return NativePlayer
