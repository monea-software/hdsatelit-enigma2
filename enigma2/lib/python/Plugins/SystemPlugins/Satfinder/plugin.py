# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Signal finder adapter for feed plugins, implemented using the image's scanner and tuner ownership."""
from Screens.ScanSetup import ScanSetup
from Components.ActionMap import NumberActionMap
from Components.config import ConfigSelection, getConfigListEntry
from Components.NimManager import nimmanager
from Components.Sources.FrontendStatus import FrontendStatus
from Components.TuneTest import Tuner


class Satfinder(ScanSetup):
    skinName = ["Satfinder", "ScanSetup"]

    def __init__(self, session):
        self.initcomplete = False
        self.frontend = self.raw_channel = self.tuner = self.transponder = None
        self._luare = None
        ScanSetup.__init__(self, session)
        self.feid = int(self.scan_nims.value or 0)
        self["Frontend"] = FrontendStatus(frontend_source=lambda: self.frontend)
        self["actions"] = NumberActionMap(["OkCancelActions", "ColorActions"], {
            "ok": self.keyGoScan, "green": self.keyGoScan, "cancel": self.keyCancel, "red": self.keyCancel}, -2)
        self.initcomplete = True
        self.onClose.append(lambda: self._daDrumulTunerului(True))
        self.onLayoutFinish.append(self.prepareFrontend)
        self.setTitle(_("Signal finder"))

    def createConfig(self, frontendData):
        ScanSetup.createConfig(self, frontendData)
        self.satfinder_scan_nims = self.scan_nims
        self.tuning_type = ConfigSelection(default="predefined_transponder", choices=[
            ("predefined_transponder", _("Predefined transponder")), ("manual_transponder", _("Manual transponder"))])
        slot = int(self.scan_nims.value or 0)
        selections = getattr(self, "scan_satselection", [])
        self.tuning_sat = selections[slot] if slot < len(selections) else ConfigSelection(choices=[])
        self.preDefTransponders = []
        self.tuning_transponder = ConfigSelection(choices=[])
        self.predefinedTranspondersList()

    def _orbital(self):
        element = self.tuning_sat
        position = getattr(element, "orbital_position", None)
        if position is None:
            position = getattr(element, "value", None)
        try:
            return int(position) % 3600
        except (TypeError, ValueError):
            return None

    def predefinedTranspondersList(self):
        previous_position = getattr(self, "_predef_position", None)
        previous = getattr(getattr(self, "tuning_transponder", None), "value", None)
        self.preDefTransponders = []
        position = self._orbital()
        if position is not None:
            for row in getattr(nimmanager, "getTransponders", lambda p: [])(position):
                if len(row) >= 10 and row[0] == 0:
                    self.preDefTransponders.append((row[1] // 1000, row[2] // 1000, row[3], row[4],
                        row[7], position, row[5], row[6], row[8], row[9]))
        choices = [(str(i), "%d %s %d" % (tp[0], "HVLR"[tp[2]], tp[1]))
                   for i, tp in enumerate(self.preDefTransponders) if 0 <= tp[2] < 4]
        selected = previous if position == previous_position and previous in [x[0] for x in choices] else None
        self.tuning_transponder = ConfigSelection(choices=choices, default=selected)
        self._predef_position = position
        self.predefinedTransponder = self.tuning_transponder
        return choices

    def updatePreDefTransponders(self):
        if self._orbital() != getattr(self, "_predef_position", None):
            self.predefinedTranspondersList()

    def createSetup(self):
        ScanSetup.createSetup(self)
        if not hasattr(self, "tuning_type"):
            return
        rows = list(self["config"].list)
        rows.insert(1, getConfigListEntry(_("Transponder source"), self.tuning_type))
        if self.tuning_type.value == "predefined_transponder":
            rows = [getConfigListEntry(_("Tuner"), self.scan_nims),
                getConfigListEntry(_("Transponder source"), self.tuning_type),
                getConfigListEntry(_("Satellite"), self.tuning_sat),
                getConfigListEntry(_("Transponder"), self.tuning_transponder)]
        self.list = rows
        self["config"].setList(rows)

    def newConfig(self):
        if getattr(self, "initcomplete", False):
            slot = int(self.satfinder_scan_nims.value or 0)
            if slot != getattr(self, "feid", -1):
                self._daDrumulTunerului(False)
                self.feid = slot
                selections = getattr(self, "scan_satselection", [])
                if slot < len(selections):
                    self.tuning_sat = selections[slot]
            self.updatePreDefTransponders()
            self.createSetup()
            if getattr(self, "frontend", None) is None:
                self.prepareFrontend()
            else:
                self.retune()

    def _manual(self):
        p = self.scan_sat
        position = self._orbital()
        if position is None or not p.frequency.value or not p.symbolrate.value:
            return None
        return (p.frequency.value, p.symbolrate.value, p.polarization.value,
            p.fec_s2.value if p.system.value else p.fec.value, p.inversion.value, position,
            p.system.value, p.modulation.value, p.rolloff.value, p.pilot.value)

    def _selected(self):
        if self.tuning_type.value == "manual_transponder":
            return self._manual()
        try:
            return self.preDefTransponders[int(self.tuning_transponder.value)]
        except (AttributeError, ValueError, IndexError, TypeError):
            return getattr(self, "transponder", None)

    def prepareFrontend(self):
        if getattr(self, "frontend", None) is not None:
            return True
        try:
            from Components.HdsGasireSemnal import LuareTuner
            if getattr(self, "_luare", None) is None:
                self._luare = LuareTuner("Signal finder", la_cedare=lambda reason: self._ceded())
            if self._luare.asteapta():
                return False
            def acquired(ok, reason):
                if ok:
                    self.frontend, self.raw_channel = self._luare.frontend, self._luare.canal
                    self.tuner = Tuner(self.frontend)
                    self.retune()
                else:
                    print("[Satfinder] tuner acquisition failed: %s" % reason)
            self._luare.ia(self.feid, acquired, sesiune=self.session)
            return self.frontend is not None
        except Exception as error:
            print("[Satfinder] tuner: %s" % type(error).__name__)
            return False

    def _ceded(self):
        self.frontend = self.raw_channel = self.tuner = None

    def _daDrumulTunerului(self, reda=True):
        owner = getattr(self, "_luare", None)
        if owner is not None:
            owner.elibereaza(reda)
        self._ceded()
        return owner is not None

    def tune(self, transponder=None):
        tp = transponder if transponder is not None else self._selected()
        if tp is not None and self.tuner is not None:
            self.tuner.tune(tp)
            self.transponder = tp

    def retune(self, element=None):
        if not getattr(self, "initcomplete", False):
            return
        if self.tuner is not None:
            self.tune()

    def keyGoScan(self):
        # Fields may change while the tuner is being reacquired. Scan that choice.
        tp = self._selected()
        if tp is None:
            return
        parameters = []
        self.addSatTransponder(parameters, *tp[:10])
        self._daDrumulTunerului(False)
        self.startScan(parameters, self.feid)

    keyGo = keyGoScan

    def startScan(self, tlist, flags=0, feid=None):
        if feid is None:
            flags, feid = 0, flags
        self.hdsFel = "satelit/" + ("manual" if self.tuning_type.value == "manual_transponder" else "transponder")
        self.finished_cb = self.startScanCallback
        return ScanSetup.startScan(self, tlist, flags, feid)

    def startScanCallback(self, result=None):
        if result:
            self.close(True)
        else:
            self.prepareFrontend()

    def keyCancel(self):
        self._daDrumulTunerului(True)
        self.close(False)


def SatfinderMain(session, **kwargs):
    return session.open(Satfinder)


def Plugins(**kwargs):
    return []
