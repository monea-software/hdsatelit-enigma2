# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
import os
from enigma import eTimer
from Screens.Screen import Screen
from Components.ActionMap import ActionMap
from Components.MenuList import MenuList
from Components.Sources.StaticText import StaticText
from Components import HdsSetariAplicatie as A


class HdsSetariAplicatie(Screen):
    skin = """
    <screen name="HdsSetariAplicatie" resolution="1920,1080" position="center,center" size="1240,1000" backgroundColor="hdsPanelDialog" flags="wfNoBorder">
      <panel name="HdsCadru1240" />
      <widget name="lista" position="32,104" size="1176,648" itemHeight="60" font="HdsRegular;30" foregroundColor="hdsText" backgroundColor="hdsPanelDialog" backgroundColorSelected="hdsBrand" foregroundColorSelected="white" transparent="1" scrollbarMode="showOnDemand" textOffset="16,0" zPosition="2" />
      <eLabel position="32,768" size="1176,1" backgroundColor="hdsDivider" />
      <widget source="nota" render="Label" position="32,788" size="1176,110" font="HdsRegular;26" foregroundColor="hdsLabel" transparent="1" />
    </screen>"""

    def __init__(self, session):
        Screen.__init__(self, session)
        self.setTitle(A.text("Setările aplicației"))
        self["key_red"] = StaticText(A.text("Închide"))
        self["key_green"] = StaticText("")
        self["lista"] = MenuList([])
        self["nota"] = StaticText(A.text("M meniu · I info · E ghid · Backspace înapoi · F11 ecran întreg"))
        self["actions"] = ActionMap(["SetupActions", "ColorActions"], {
            "ok": self.alege, "left": lambda: self.schimba(-1), "right": lambda: self.schimba(1),
            "cancel": self.close, "red": self.close}, -2)
        self._semn = None
        self.ceas = eTimer()
        self.ceas.callback.append(self.reincarca)
        self.onClose.append(self.ceas.stop)
        self.onFirstExecBegin.append(self.incepe)

    def incepe(self):
        if not A.pe_pc():
            self.close()
            return
        self.reincarca()
        self.ceas.start(400, False)

    def reincarca(self):
        info = A.stare()
        semn = tuple(info.items())
        if semn == self._semn:
            return
        self._semn = semn
        self.info = info
        lista = self["lista"]
        index = lista.getSelectedIndex()
        da_nu = lambda b: A.text("Da" if b else "Nu")
        rows = [
            (A.text("Ecran întreg") + "    " + da_nu(info["fullscreen"]) + "   (F11)", "fullscreen"),
            (A.text("Pornește pe ecran întreg") + "    " + da_nu(info["porneste_fullscreen"]), "porneste_fullscreen"),
        ]
        if info["windows"]:
            rows.append((A.text("Pornire odată cu Windows") + "    " + da_nu(info["autostart"]), "autostart"))
        rows.extend([
            (A.text("Scara ferestrei") + "    %s%%" % info["scara"], "scara"),
            (A.text("Limba aplicației") + "    " + dict(A.limbi()).get(info["limba"], info["limba"]), "limba"),
            (A.text("Tunere PC și din rețea") + "    ›", "tunere"),
            (A.text("Dosarul de date") + "    " + info["date"], "date"),
            (A.text("Versiunea") + "    " + info["versiune"], "versiune"),
            (A.text("Caută actualizări") + "    ›", "actualizari"),
        ])
        lista.setList(rows)
        lista.moveToIndex(min(index, len(rows) - 1))
        self.setTitle(A.text("Setările aplicației"))
        self["key_red"].setText(A.text("Închide"))
        self["nota"].setText(A.text("M meniu · I info · E ghid · Backspace înapoi · F11 ecran întreg"))

    def _cheie(self):
        row = self["lista"].getCurrent()
        return row[1] if row else None

    def schimba(self, sens):
        key = self._cheie()
        if key in ("fullscreen", "porneste_fullscreen", "autostart"):
            self.aplica({key: "0" if self.info[key] else "1"})
        elif key == "scara":
            scari = A.SCARI
            self.aplica({key: str(scari[(scari.index(self.info[key]) + sens) % len(scari)])})
        elif key == "limba":
            self.alege_limba()

    def aplica(self, valori):
        try:
            A.seteaza(valori)
            self._semn = None
            self.reincarca()
        except Exception as e:
            from Screens.MessageBox import MessageBox
            self.session.open(MessageBox, A.text("Nu am putut salva setările: %s") % e, MessageBox.TYPE_ERROR)

    def alege_limba(self):
        from Screens.ChoiceBox import ChoiceBox
        self.session.openWithCallback(lambda row: self.aplica({"limba": row[1]}) if row else None,
            ChoiceBox, title=A.text("Limba aplicației"), list=[(nume, cod) for cod, nume in A.limbi()])

    def _cauta_linux(self):
        from twisted.internet.threads import deferToThread
        from Screens.MessageBox import MessageBox
        sesiune = self.session

        def gata(noua):
            text = (_("Versiunea %s") % noua + "\n" + A.PAGINA_PC) if noua else _("Ai cea mai nouă versiune.")
            sesiune.open(MessageBox, text, MessageBox.TYPE_INFO)

        def cazut(eroare):
            print("[HdsSetariAplicatie] versiunea noua: %s" % eroare.type.__name__)
            sesiune.open(MessageBox, _("Nu pot întreba serverul acum."), MessageBox.TYPE_INFO)
        self["nota"].setText(_("Întreb serverul..."))
        deferToThread(A.versiune_noua_linux, self.info["versiune"]).addCallbacks(gata, cazut)

    def alege(self):
        key = self._cheie()
        if key == "limba":
            self.alege_limba()
        elif key == "tunere":
            from Screens.Satconfig import NimSelection
            self.session.open(NimSelection)
        elif key == "actualizari":
            if self.info["windows"]:
                from Screens.HdsVersiuniWindows import HdsVersiuniWindows
                self.session.open(HdsVersiuniWindows)
            elif os.environ.get("HDS_PROGRAM") == "linux":
                self._cauta_linux()
            else:
                from Screens.HdsActualizari import HdsActualizari
                self.session.open(HdsActualizari)
        else:
            self.schimba(1)
