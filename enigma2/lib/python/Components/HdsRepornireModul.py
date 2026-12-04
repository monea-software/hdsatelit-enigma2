# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Comanda comuna de repornire din ecranele de informatii ale modulelor."""


def pornite(M):
	sistem = M.SistemCuMemorie(M.SistemAcces())
	return [(st.fel, e.sufix) for st in M.feluri_de_aratat(sistem, pregateste=False) for e in st.pornite()]


class Repornire:
	def __init__(self, session, owner=None):
		from Components import HdsModuleAcces as M
		self.M, self.session = M, session
		self.in_curs = True
		self.owner = owner
		self.cititor = M.CitirePeFir()
		if owner is not None:
			owner.onClose.append(self.cititor.opreste)
		self.operatie = None
		try:
			started = self.cititor.porneste(lambda: pornite(M), self.citit)
		except Exception:
			started = False
		if not started:
			self.mesaj(_("Lista modulelor nu a putut fi citită. Încearcă din nou."))

	def mesaj(self, text):
		self.in_curs = False
		if self.owner is not None and getattr(self.owner, "closing", True):
			return
		from Screens.MessageBox import MessageBox
		self.session.open(MessageBox, text, MessageBox.TYPE_INFO)

	def citit(self, lista, eroare):
		if self.owner is not None and getattr(self.owner, "closing", True):
			return
		if eroare is not None:
			self.mesaj(_("Lista modulelor nu a putut fi citită. Încearcă din nou."))
		elif not lista:
			self.mesaj(_("Niciun modul nu rulează."))
		elif len(lista) == 1:
			self.alege((lista[0][1], lista[0]))
		else:
			from Screens.ChoiceBox import ChoiceBox
			self.session.openWithCallback(self.alege, ChoiceBox, title=_("Modulul de repornit"),
				list=[(nume, (fel, nume)) for fel, nume in lista])

	def alege(self, ales):
		if not ales:
			self.in_curs = False
			return
		from Screens.MessageBox import MessageBox
		self.tinta = ales[1]
		self.session.openWithCallback(self.confirma, MessageBox,
			_("Repornești %s? Sunetul și imaginea se pot opri pentru câteva secunde.") % self.tinta[1],
			MessageBox.TYPE_YESNO, default=False)

	def confirma(self, da):
		if not da or (self.owner is not None and getattr(self.owner, "closing", True)):
			self.in_curs = False
			return
		if self.M.in_curs() is not None:
			self.mesaj(_("Așteaptă să se termine comanda de acum."))
			return
		fel, nume = self.tinta
		try:
			self.operatie = self.M.Operatie("reporneste", fel=fel, sufix=nume, la_final=self.gata)
			self.operatie.porneste()
		except Exception:
			self.gata({"ok": False, "motiv": "necunoscut", "nume": nume})

	def gata(self, rezultat):
		from Screens.CamSetup import text_rezultat
		self.operatie = None
		self.mesaj(text_rezultat(rezultat))


def deschide(ecran):
	curenta = getattr(ecran, "hdsRepornire", None)
	if curenta is None or not curenta.in_curs:
		ecran.hdsRepornire = Repornire(ecran.session, ecran)


def instaleaza(ecran):
	"""Extensia externa ramane intacta; comenzile existente isi pastreaza tastele."""
	cls = type(ecran)
	if cls.__name__ != "CCcamInfoMain" or not cls.__module__.startswith("Plugins.Extensions.CCcamInfo"):
		return
	if "hds_restart_actions" in ecran:
		return
	from Components.ActionMap import ActionMap
	from Components.Label import Label
	from enigma import ePoint, eSize, gFont, gRGB
	label = Label(_("HELP") + ": " + _("Repornește"))
	ecran["hds_restart_hint"] = label
	label.GUIcreate(ecran.instance)
	client = ecran.instance.child().size()
	w, h = client.width(), client.height()
	height = max(30, min(54, h // 10))
	label.instance.move(ePoint(16, h - height - 8))
	label.instance.resize(eSize(max(100, w - 32), height))
	label.instance.setFont(gFont("Regular", max(20, height * 3 // 5)))
	label.instance.setForegroundColor(gRGB(0xffffff))
	label.instance.setBackgroundColor(gRGB(0x22344a))
	label.instance.setHAlign(1)
	label.instance.setVAlign(1)
	label.instance.show()
	menu = ecran.get("menu")
	if menu is not None and getattr(menu, "instance", None) is not None:
		pos, size = menu.instance.position(), menu.instance.size()
		if pos.y() + size.height() > h - height - 16:
			menu.instance.resize(eSize(size.width(), max(40, h - height - 16 - pos.y())))
	ecran["hds_restart_actions"] = ActionMap(["HdsRestartModuleActions"], {"restartModule": lambda: deschide(ecran)}, -2)
