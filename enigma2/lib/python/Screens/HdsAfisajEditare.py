# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
from Screens.Screen import Screen
from Components.ConfigList import ConfigListScreen
from Components.config import ConfigSelection, ConfigInteger, ConfigText, getConfigListEntry
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components import HdsAfisajPagini as P


class HdsAfisajEditare(Screen, ConfigListScreen):
	skin = """<screen name="HdsAfisajEditare" position="center,center" size="1000,620" title="">
	<widget name="config" position="20,30" size="960,490" scrollbarMode="showOnDemand" />
	<widget name="key_red" position="20,560" size="450,40" font="Regular;24" />
	<widget name="key_green" position="510,560" size="450,40" font="Regular;24" />
	</screen>"""

	def __init__(self, session, text="{}"):
		Screen.__init__(self, session)
		self.setTitle(_(P.TITLU))
		self.plan = P.valideaza(text)
		self.mod = ConfigSelection(default="pornit", choices=[(k, _(v)) for k, v in P.MODURI])
		self.pagina = ConfigSelection(default="0", choices=[(str(i), str(i + 1)) for i in range(9)])
		self.element = ConfigSelection(default="ora", choices=[(k, _(v)) for k, v in P.ELEMENTE])
		self.campuri = {k: ConfigInteger(default=v, limits=(1 if k in ("w", "h", "secunde") else 0,
			300 if k == "secunde" else 100)) for k, v in (("x", 0), ("y", 0), ("w", 100), ("h", 20), ("secunde", 10))}
		self.campuri["da"] = ConfigSelection(default="nu", choices=[("nu", _("No")), ("da", _("Yes"))])
		self.stil = {k: ConfigText(default=v, fixed_size=False) for k, v in P.STIL_IMPLICIT.items() if k in ("culoare", "fundal", "imagine")}
		self.stil["rotire"] = ConfigSelection(default="0", choices=[(str(v), str(v)) for v in (0, 90, 180, 270)])
		self.stil["font"] = ConfigInteger(default=0, limits=(0, 256))
		self.stil["aliniere"] = ConfigSelection(default="center", choices=[("left", _("Stânga")), ("center", _(P.ETICHETE["centru"])), ("right", _("Dreapta"))])
		self.anterior = None
		ConfigListScreen.__init__(self, [], session=session)
		self["key_red"] = Label(_(P.ETICHETE["renunta"]))
		self["key_green"] = Label(_(P.ETICHETE["salveaza"]))
		self["actions"] = ActionMap(["ColorActions", "OkCancelActions"],
			{"red": self.renunta, "cancel": self.renunta, "green": self.salveaza}, -2)
		for element in (self.mod, self.pagina, self.element):
			element.addNotifier(self.schimba, initial_call=False)
		self.schimba()

	def memoreaza(self):
		if self.anterior is None:
			return
		mod, nr, id_ = self.anterior
		p = self.plan[mod][nr]
		p["secunde"] = max(3, self.campuri["secunde"].value)
		e = dict(id=id_, da=self.campuri["da"].value == "da",
			**{k: self.campuri[k].value for k in ("x", "y", "w", "h")})
		e["x"], e["y"] = min(99, e["x"]), min(99, e["y"])
		e["w"], e["h"] = min(e["w"], 100 - e["x"]), min(e["h"], 100 - e["y"])
		e["stil"] = {k: int(c.value) if k == "rotire" else c.value for k, c in self.stil.items()}
		p["elemente"] = [v for v in p["elemente"] if v["id"] != id_] + [e]

	def schimba(self, element=None):
		self.memoreaza()
		mod, nr, id_ = self.mod.value, int(self.pagina.value), self.element.value
		while len(self.plan[mod]) <= nr:
			self.plan[mod].append(dict(secunde=10, elemente=[]))
		p = self.plan[mod][nr]
		e = next((v for v in p["elemente"] if v["id"] == id_), dict(x=0, y=0, w=100, h=20, da=False))
		for k in ("x", "y", "w", "h"):
			self.campuri[k].value = int(e[k])
		self.campuri["secunde"].value = p["secunde"]
		self.campuri["da"].value = "da" if e["da"] else "nu"
		stil = dict(P.STIL_IMPLICIT, **e.get("stil", {}))
		for k, c in self.stil.items():
			c.value = str(stil[k]) if k == "rotire" else stil[k]
		self.anterior = mod, nr, id_
		self["config"].setList([getConfigListEntry(_(P.ETICHETE[k]), c)
			for k, c in [("mod", self.mod), ("pagina", self.pagina), ("element", self.element)] +
			[(k, self.campuri[k]) for k in ("da", "x", "y", "w", "h", "secunde")]] +
			[getConfigListEntry(_(P.STILURI[k]), c) for k, c in self.stil.items()])

	def renunta(self):
		self.close(None)

	def salveaza(self):
		import json
		self.memoreaza()
		text = json.dumps(self.plan, ensure_ascii=False)
		try:
			P.valideaza(text)
		except ValueError:
			from Screens.MessageBox import MessageBox
			self.session.open(MessageBox, _(P.EROARE), type=MessageBox.TYPE_ERROR)
			return
		self.close(text)
