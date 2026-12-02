# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
from Screens.Screen import Screen
from Components.ConfigList import ConfigListScreen
from Components.config import getConfigListEntry
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components import HdsNoutatiSateliti as N

class HdsNoutatiSateliti(Screen, ConfigListScreen):
    skin = """<screen position="center,center" size="1100,510" title="SatBase">
      <widget name="config" position="30,35" size="1040,95" font="Regular;30" itemHeight="44" />
      <widget name="nota" position="30,155" size="1040,220" font="Regular;28" />
      <widget name="key_red" position="30,430" size="240,45" font="Regular;28" foregroundColor="#ff5555" />
      <widget name="key_green" position="300,430" size="300,45" font="Regular;28" foregroundColor="#55ff55" />
    </screen>"""
    def __init__(self, session):
        Screen.__init__(self, session)
        self.setTitle(_(N.TITLU))
        self.element = N.initConfig()
        ConfigListScreen.__init__(self, [getConfigListEntry(_(N.OPTIUNE), self.element)], session=session)
        self["nota"] = Label(_(N.NOTA))
        self["key_red"] = Label(_("Cancel"))
        self["key_green"] = Label(_("Deschide SatBase"))
        self["actions"] = ActionMap(["SetupActions", "ColorActions"], {
            "cancel": self.anuleaza, "red": self.anuleaza, "save": self.deschide,
            "green": self.deschide, "ok": self.deschide}, -2)
    def anuleaza(self):
        self.element.cancel()
        self.close()
    def deschide(self):
        from Components.config import configfile
        self.element.save()
        configfile.save()
        N.deschide(self.session, self.element)
