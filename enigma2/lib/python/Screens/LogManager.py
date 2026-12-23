# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""
LogManager.py: Log manager and viewer Enigma2.

STATUS: screen classes (LogManager,
LogManagerViewLog, LogInfo) were completely empty (just "pass", not even
inherited from Screen) -- inaccessible and non-functional.
Written now from scratch, own code.
Also, the old comment "config.logmanager is initialized in config.py" was false
-- config.logmanager didn't exist anywhere; now Components/HdsJurnale.initConfig() creates it, called on file
load (and by /system-logs web page). And
AutoLogManager/LogManagerPoller below are not called by anyone -- they remain
written, ready to use when someone adds them to mytest.py, but they don't
start automatically on actual receiver boot yet.
"""
import os
import time

from .Screen import Screen
from .MessageBox import MessageBox
from Components.ActionMap import ActionMap
from Components.MenuList import MenuList
from Components.Label import Label
from Components.Button import Button
from Components.ScrollLabel import ScrollLabel
from Components.config import config
from Components import HdsJurnale

# Logic (list, reading, deleting, config.logmanager settings) is in Components/HdsJurnale.py, also used by the
# /system-logs web page (HdsWebControl/jurnale_sistem_web.py).
CALE_JURNALE = HdsJurnale.CALE_JURNALE
MARIME_MAX_AFISATA = HdsJurnale.MARIME_MAX_AFISATA  # a larger log is read only on the last portion.

# config.logmanager is created on load, as before; HdsJurnale.initConfig checks in config.content.items
# (ConfigSubsection.__getattr__ throws KeyError, not AttributeError, for a missing key).
HdsJurnale.initConfig()


class AutoLogManager:
    """Starts the log poller automatically."""
    def __init__(self):
        try:
            LogManagerPoller()
        except Exception as e:
            print(f"[LogManager] AutoLogManager start error: {e}")


class LogManagerPoller:
    """Poller for periodic log cleaning."""
    def __init__(self):
        from enigma import eTimer
        self._trim_timer = eTimer()
        self._trim_timer.callback.append(self.TrimTimerJob)
        self._trim_timer.start(30000, True)  # 30s one-shot

        self._trash_timer = eTimer()
        self._trash_timer.callback.append(self.TrashTimerJob)
        self._trash_timer.start(35000, True)  # 35s one-shot

        print("[LogManager] Trim Poll Started")
        print("[LogManager] Trash Poll Started")

    def TrimTimerJob(self):
        try:
            self.JobTrim()
        except Exception as e:
            print(f"[LogManager] TrimTimerJob error: {e}")

    def TrashTimerJob(self):
        try:
            self.JobTrash()
        except Exception as e:
            print(f"[LogManager] TrashTimerJob error: {e}")

    def JobTrim(self):
        import re
        try:
            limit = int(config.logmanager.debugloglimit.value or 5)
        except Exception:
            limit = 5
        try:
            logs = sorted([f for f in os.listdir(CALE_JURNALE) if f.endswith('-enigma2-debug.log')], reverse=True)
            for old in logs[limit:]:
                try:
                    os.remove(os.path.join(CALE_JURNALE, old))
                    print(f"[LogManager] Trimmed: {old}")
                except Exception:
                    pass
        except Exception as e:
            print(f"[LogManager] JobTrim error: {e}")

    def JobTrash(self):
        try:
            days = int(config.logmanager.daysloglimit.value)
        except Exception:
            days = 14
        cutoff = time.time() - days * 86400
        try:
            for f in os.listdir(CALE_JURNALE):
                fp = os.path.join(CALE_JURNALE, f)
                if os.path.isfile(fp) and os.path.getmtime(fp) < cutoff:
                    try:
                        os.remove(fp)
                        print(f"[LogManager] Trashed old log: {f}")
                    except Exception:
                        pass
        except Exception as e:
            print(f"[LogManager] JobTrash error: {e}")


# ------------------------------------------------------------------ real screens.
def _listaJurnale():
    """Files from CALE_JURNALE, newest first (Components/HdsJurnale.listaJurnale)."""
    return HdsJurnale.listaJurnale()


class LogInfo(Screen):
    """General information: how many logs, how much space they occupy, automatic cleaning settings."""
    skin = """
    <screen name="LogInfo" resolution="1920,1080" position="center,center" size="900,420" title="Informații jurnale">
        <widget name="text" position="30,30" size="840,320" font="Regular;22" />
        <widget name="key_red" position="30,360" size="840,40" zPosition="1" font="Regular;20" halign="center" valign="center" backgroundColor="#9f1313" transparent="0" />
    </screen>
    """

    def __init__(self, session):
        Screen.__init__(self, session)
        self.setTitle(_("Informații jurnale"))
        dosar, numar, total_mb, pastrate, zile = HdsJurnale.informatii(_listaJurnale())
        text = _(
            "Director jurnale: %s\n"
            "Număr fișiere: %d\n"
            "Spațiu total: %.1f MB\n\n"
            "Păstrează cel mult %d jurnale de depanare, șterge tot ce e mai vechi de %d zile "
            "(curățare automată, rulează doar dacă AutoLogManager e pornit din codul principal)."
        ) % (dosar, numar, total_mb, pastrate, zile)
        # system log (where it is kept) and system services (the watchdog): extra rows, with pages (Up/Down).
        try:
            for eticheta, valoare in HdsJurnale.randuriInformatii():
                text += "\n\n%s: %s" % (eticheta, valoare)
        except Exception as e:
            print("[LogInfo] randurile in plus: %s" % e)
        self["text"] = ScrollLabel(text)
        self["key_red"] = Button(_("Înapoi"))
        self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions"],
            {"cancel": self.close, "red": self.close, "up": self["text"].pageUp, "down": self["text"].pageDown,
             "left": self["text"].pageUp, "right": self["text"].pageDown}, -2)


class HdsLogManagerViewLog(Screen):
    """Content of a single log file, with scrolling."""
    # HDSatelit (found during real, live testing in emulator -- real freeze reproduced, "main
    # thread is non-idle! display spinner!", trap already known in this repository --
    # see HdsSoftwareUpdate/TempFanControl): the class was named `LogManagerViewLog`, a name that COLLIDED
    # with `<screen name="LogManagerViewLog">` already existing in skin.xml (prepared for the equivalent
    # of other images, with a "list" widget, not "text") -- Enigma2 searches FIRST by class name in LOADED
    # skin.xml, before the `skin` attribute in the Python class (cf. `skin.py:readSkin()`). The screen opened
    # without Traceback, but the "text" widget didn't exist in the WRONG skin found ("warning, skin is missing
    # element text"), skinAttributes remained None, and ScrollLabel calculated a NEGATIVE pageHeight -> pagination
    # loop in ScrollLabel.setText() didn't stop (real freeze). Renamed `Hds...`, consistent with the rest
    # of the own code, so it no longer collides with anything in skin.xml.
    skin = """
    <screen name="HdsLogManagerViewLog" resolution="1920,1080" position="center,center" size="1600,900" title="Jurnal">
        <widget name="text" position="20,20" size="1560,820" font="Regular;20" scrollbarMode="showOnDemand" />
        <widget name="key_red" position="20,860" size="1560,30" zPosition="1" font="Regular;18" halign="center" valign="center" backgroundColor="#9f1313" transparent="0" />
    </screen>
    """

    def __init__(self, session, cale_fisier):
        Screen.__init__(self, session)
        self._cale = cale_fisier
        self.setTitle(_("Jurnal: %s") % os.path.basename(cale_fisier))
        # Content is read in the constructor and passed directly to ScrollLabel(), the pattern used by
        # `HdsAbout` (Information.py) as well -- simpler and more robust than empty text + setText() later.
        continut = self._citesteJurnal(cale_fisier)
        self["text"] = ScrollLabel(continut)
        self["key_red"] = Button(_("Înapoi"))
        # Up, Down, Left, Right page (and held down); releasing the key does nothing, but it is bound, so the
        # enigma2 log doesn't write "unknown action".
        text = self["text"]
        directii = {"up": text.pageUp, "down": text.pageDown, "left": text.pageUp, "right": text.pageDown}
        for s in ("up", "down", "left", "right"):
            directii[s + "Repeated"] = directii[s]
            directii[s + "Up"] = self._nimic
        directii.update({"cancel": self.close, "red": self.close})
        self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions"], directii, -2)
        # CH+ and CH- (and |<< >>|) also page, like in "System Information"; colored keys in the same context:
        # red closes, others nothing (otherwise the log writes "unknown action").
        self["pagini"] = ActionMap(["ChannelSelectBaseActions"], {
            "nextBouquet": text.pageUp,
            "prevBouquet": text.pageDown,
            "prevMarker": text.pageUp,
            "nextMarker": text.pageDown,
            "showAllServices": self.close,
            "showSatellites": self._nimic,
            "showProviders": self._nimic,
            "showFavourites": self._nimic,
        }, -2)

    def _nimic(self):
        pass

    def _citesteJurnal(self, cale_fisier):
        return HdsJurnale.citesteJurnal(cale_fisier)


# Name requested by plugins keeps the viewer's own class and skin.
LogManagerViewLog = HdsLogManagerViewLog


class HdsLogManager(Screen):
    """List of logs from CALE_JURNALE; OK opens the selected log, Green starts or stops "Detailed log"
    (config.crash.enabledebug, with the interface restart question), Yellow deletes, Blue shows info."""
    # HDSatelit: renamed from `LogManager` -- same reason as `HdsLogManagerViewLog` above,
    # `<screen name="LogManager">` already existed in skin.xml (widget "list"/"LogsSize", not "list"/own
    # buttons) -- without renaming, the screen would have taken the wrong skin just as silently.
    skin = """
    <screen name="HdsLogManager" resolution="1920,1080" position="center,center" size="1200,700" title="Manager jurnale">
        <widget name="lista" position="30,30" size="1140,560" font="Regular;22" itemHeight="40" scrollbarMode="showOnDemand" />
        <widget name="key_red" position="30,640" size="270,40" zPosition="1" font="Regular;20" halign="center" valign="center" backgroundColor="#9f1313" transparent="0" />
        <widget name="key_green" position="310,640" size="270,40" zPosition="1" font="Regular;20" halign="center" valign="center" backgroundColor="#1f771f" transparent="0" />
        <widget name="key_yellow" position="590,640" size="270,40" zPosition="1" font="Regular;20" halign="center" valign="center" backgroundColor="#a08000" transparent="0" />
        <widget name="key_blue" position="870,640" size="270,40" zPosition="1" font="Regular;20" halign="center" valign="center" backgroundColor="#185090" transparent="0" />
    </screen>
    """

    def __init__(self, session):
        Screen.__init__(self, session)
        self.setTitle(_("Manager jurnale"))
        self["key_red"] = Button(_("Înapoi"))
        self["key_green"] = Button(self._textVerde())
        self["key_yellow"] = Button(_("Șterge"))
        self["key_blue"] = Button(_("Informații"))
        self["actiuni"] = ActionMap(
            ["OkCancelActions", "ColorActions"],
            {
                "cancel": self.close,
                "red": self.close,
                "ok": self._deschide,
                "green": self._detaliat,
                "yellow": self._sterge,
                "blue": self._informatii,
            }, -2)
        # HDSatelit (found during test in emulator, with 2 false logs):
        # `MenuList` is created ONLY ONCE here, in the constructor; `_reincarca()` uses `.setList()`, NO LONGER
        # reassigns `self["list"]` to a new object. Reassigning after the screen is already built does not re-bind
        # the C++ widget -- the visible list remained UNCHANGED after a deletion (the log disappeared from disk, but
        # still appeared in the list, with the real risk that the next deletion would hit a different file than
        # the one shown to the user). The correct pattern is already used in HdsCrashlogAutoSubmit.
        self["lista"] = MenuList([])
        self._jurnale = []
        self._reincarca()

    def _reincarca(self):
        self._jurnale = _listaJurnale()
        randuri = [HdsJurnale.textRand(nume, marime, mtime) for mtime, nume, marime in self._jurnale]
        self["lista"].setList(randuri or [_("Niciun fișier de jurnal găsit în %s") % CALE_JURNALE])

    def _selectat(self):
        index = self["lista"].getSelectionIndex()
        if self._jurnale and 0 <= index < len(self._jurnale):
            return os.path.join(CALE_JURNALE, self._jurnale[index][1])
        return None

    def _deschide(self):
        cale = self._selectat()
        if cale:
            self.session.open(HdsLogManagerViewLog, cale)

    def _sterge(self):
        cale = self._selectat()
        if not cale:
            return
        # HDSatelit: added confirmation, which was missing (like in `HdsCrashlogAutoSubmit`/`CleanupWizard`, which
        # confirms). The pattern is identical.
        self.session.openWithCallback(
            lambda raspuns: self._dupaConfirmareStergere(raspuns, cale),
            MessageBox,
            _("Ștergi jurnalul „%s”?") % os.path.basename(cale),
            MessageBox.TYPE_YESNO,
            default=False,
        )

    def _dupaConfirmareStergere(self, raspuns, cale):
        if not raspuns:
            return
        HdsJurnale.stergeFisier(cale)
        self._reincarca()

    def _informatii(self):
        self.session.open(LogInfo)

    # ---- "Detailed log" (825 row in TODO, P4; web pair: /system-logs).
    @staticmethod
    def _textVerde():
        return _("Detaliat: Da") if HdsJurnale.jurnalDetaliat() else _("Detaliat: Nu")

    def _detaliat(self):
        pornit = HdsJurnale.puneJurnalDetaliat(not HdsJurnale.jurnalDetaliat())
        self["key_green"].setText(self._textVerde())
        if pornit == HdsJurnale.detaliatActiv():
            # current interface already writes like this (a reverted change): nothing to restart.
            return
        if pornit:
            text = _("Jurnalul detaliat scrie tot ce face interfața, pentru găsirea unei probleme, în %s "
                "(cel mult 8 MB, cele mai vechi rânduri se taie). Pornește după repornirea interfeței. "
                "Repornești interfața acum?") % HdsJurnale.CALE_DETALIAT
        else:
            text = _("Jurnalul detaliat se oprește după repornirea interfeței. Repornești interfața acum?")
        self.session.openWithCallback(self._dupaIntrebare, MessageBox, text, MessageBox.TYPE_YESNO, default=True)

    def _dupaIntrebare(self, raspuns):
        if raspuns:
            from Screens.Standby import TryQuitMainloop
            self.session.open(TryQuitMainloop, 3)
