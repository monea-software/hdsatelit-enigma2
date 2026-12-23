# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Verify live terrestrial playback after a zap on the Dags dual board."""
import re
from threading import Thread
from time import monotonic


def _read(name):
    with open("/proc/msp/" + name, encoding="ascii", errors="replace") as source:
        return source.read(8192)


def _fields(name):
    return dict(re.findall(r"(?:^|[|\n])[ \t]*([\w ]+?)[ \t]*:[ \t]*([^|\s]+)", _read(name)))


def _matches(value, pid):
    return value is not None and 0 < pid < 0x1fff and int(value, 0) == pid


def _stopped(vpid, apid):
    # The live TS player on this board is 01. Require evidence that it
    # belongs to this service, even when its video PID is still the old one.
    av = _fields("avplay01")
    if av.get("Stream Type") != "TS" or av.get("CurStatus") not in ("PLAY", "STOP"):
        return None
    if av.get("Vid Enable") == "FALSE":
        if av.get("Aud Enable") == "TRUE":
            if _matches(av.get("DmxAudPid"), apid):
                return "video"
        elif _matches(av.get("VidPid"), vpid):
            return "video"
        return None
    if (av.get("CurStatus") != "PLAY" or av.get("Vid Enable") != "TRUE"
            or not _matches(av.get("VidPid"), vpid)):
        return None
    if av.get("Aud Enable") == "TRUE" or not 0 < apid < 0x1fff:
        return "playing"
    decoder = av.get("Adec ID", "")
    if av.get("Aud Enable") == "FALSE" and re.fullmatch(r"adec[0-9]{2}", decoder):
        adec = _fields(decoder)
        if adec.get("WorkState") == "stop" and adec.get("Channels") == "0":
            return "audio"
        if adec.get("WorkState") == "start":
            return "playing"
    return None


def _available(nav):
    from Screens.InfoBar import InfoBar
    from Screens.Standby import inStandby

    ib = InfoBar.instance
    return (not inStandby and ib and ib.session.current_dialog is ib
            and not getattr(ib.session, "pipshown", False) and not nav.getRecordings()
            and not getattr(nav, "_hdsShuttingDown", False) and not getattr(nav, "hdsKodiCedeaza", False))


def _context(nav):
    from enigma import iServiceInformation as I

    if not _available(nav):
        return None
    service = nav.getCurrentService()
    info = service and service.info()
    if not info or info.getInfo(I.sIsCrypted) != 0 or info.getInfo(I.sHdsServiceAudio) != 1:
        return None
    vpid, apid = info.getInfo(I.sVideoPID), info.getInfo(I.sAudioPID)
    if not 0 < vpid < 0x1fff:
        return None
    transponder = info.getInfoObject(I.sTransponderData) or {}
    if transponder.get("tuner_type") not in ("DVB-T", "DVB-T2"):
        return None
    shift = service.timeshift()
    if shift and (shift.isTimeshiftActive() or getattr(shift, "isTimeshiftEnabled", lambda: False)()):
        return None
    frontend = service.frontendInfo()
    status = frontend and frontend.getAll(True)
    if status and (status.get("tuner_locked") == 1 or status.get("tuner_state") == "LOCKED"):
        return info, (vpid, apid)
    return None


class Monitor:
    def __init__(self, nav):
        from enigma import eTimer

        self.nav = nav
        self.timer = eTimer()
        self.timer.callback.append(self.tick)
        self.worker = None
        self.cancel()

    def cancel(self):
        self.timer.stop()
        self.ref = self.sample = self.previous = None
        self.pending = False

    def watch(self, ref):
        self.cancel()
        self.ref = ref
        self.generation = self.nav.hdsGeneratieZap
        self.deadline = monotonic() + 45
        self.retry_at = None
        self.good = 0
        self.timer.start(8000, True)

    def read(self, generation, pids, started):
        # Only the blocking driver reads run outside the GUI thread.
        try:
            state = _stopped(*pids)
        except (OSError, ValueError, KeyError):
            state = None
        self.sample = generation, pids, started, state

    def tick(self):
        try:
            nav = self.nav
            if (self.ref is None or self.generation != nav.hdsGeneratieZap
                    or getattr(nav, "_hdsShuttingDown", False)):
                self.cancel()
                return
            current = nav.getCurrentlyPlayingServiceReference()
            if self.pending:
                ref, generation = self.ref, self.generation
                self.cancel()
                if current is None and _available(nav):
                    nav.playService(ref, forceRestart=True)
                    # A synchronous play arms watch() again. Keep the two
                    # attempts shared by both paths, even after the replay.
                    if nav.hdsGeneratieZap == generation + 1 and self.ref == ref:
                        self.cancel()
                return
            now = monotonic()
            if (current is None or current != self.ref or current.type != 1
                    or current.getPath() or now >= self.deadline):
                self.cancel()
                return
            self.timer.start(1000, True)
            context = _context(nav)
            if not context:
                self.previous = self.sample = None
                self.good = 0
                return
            info, pids = context
            sample, self.sample = self.sample, None
            state = None
            if sample and sample[:2] == (self.generation, pids) and now - sample[2] < 3:
                state = sample[3]
            self.good = self.good + 1 if state == "playing" else 0
            if self.good >= 3:
                self.cancel()
                return
            if state in ("video", "audio") and self.previous == (state, pids):
                if self.retry_at is None:
                    from enigma import iServiceInformation as I

                    self.previous = None
                    command = I.sHdsReapplyVideo if state == "video" else I.sHdsReapplyAudio
                    result = info.getInfoObject(command)
                    if result is None:
                        self.cancel()
                        return
                    self.retry_at = now + 15
                    print("[HdsQviartVideo] reapply %s PID, accepted=%s" % (state, result))
                    self.timer.start(8000, True)
                    return
                if now >= self.retry_at:
                    ref, generation = self.ref, self.generation
                    self.cancel()
                    nav.stopService()
                    if nav.hdsGeneratieZap == generation + 1 and nav.getCurrentlyPlayingServiceReference() is None:
                        self.pending = True
                        self.ref, self.generation = ref, nav.hdsGeneratieZap
                        self.timer.start(350, True)
                        print("[HdsQviartVideo] %s still stopped, retry same service" % state)
                    return
            self.previous = state, pids
            if self.worker is None or not self.worker.is_alive():
                self.worker = Thread(target=self.read, args=(self.generation, pids, now), daemon=True)
                self.worker.start()
        except Exception as error:
            self.cancel()
            print("[HdsQviartVideo] check skipped: %s" % type(error).__name__)
