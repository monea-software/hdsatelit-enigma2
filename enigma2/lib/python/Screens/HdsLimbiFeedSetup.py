# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
from Screens.Screen import Screen
from Components.ConfigList import ConfigListScreen
from Components.ActionMap import ActionMap
from Components.Sources.StaticText import StaticText
from Components.config import getConfigListEntry, configfile
from Components.HdsLimbiFeed import initConfig


class HdsLimbiFeedSetup(Screen, ConfigListScreen):
    skin = """
    <screen name="HdsLimbiFeedSetup" resolution="1920,1080" position="center,center" size="1100,560" title="Descărcarea limbilor">
        <widget name="config" position="30,25" size="1040,130" font="Regular;25" itemHeight="55" />
        <widget source="descriere" render="Label" position="30,180" size="1040,230" font="Regular;25" />
        <widget source="taste" render="Label" position="30,455" size="1040,70" font="Regular;25" />
    </screen>"""

    def __init__(self, session):
        Screen.__init__(self, session)
        self.setTitle(_("Descărcarea limbilor"))
        self.campuri = initConfig()
        ConfigListScreen.__init__(self, [getConfigListEntry(_(text), e) for text, e in zip(
            ("Descarcă automat limba aleasă", "Descarcă ajutorul și modelul OCR al limbii"), self.campuri)], session=session)
        self["descriere"] = StaticText(_("Fără internet, alegerea se păstrează până la prima conexiune. "
            "Se descarcă numai limba aleasă și completările ei disponibile. "
            "Limbile instalate se pot șterge din Extensii, categoria Limbi. "
            "Limba aleasă, engleza și româna sunt protejate."))
        self["taste"] = StaticText(_("Roșu: Anulează   Verde: Salvează   Albastru: Extensii"))
        self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions"],
            {"cancel": self.anuleaza, "red": self.anuleaza, "green": self.salveaza,
             "ok": self.salveaza, "blue": self.extensii}, -2)

    def anuleaza(self):
        for e in self.campuri:
            e.cancel()
        self.close()

    def salveaza(self):
        for e in self.campuri:
            e.save()
        configfile.save()
        from Components import HdsLimbaRestaurare
        HdsLimbaRestaurare.cereAcum(self.session)
        self.close()

    def extensii(self):
        from Screens.HdsExtensii import HdsExtensii
        self.session.open(HdsExtensii)
