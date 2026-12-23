# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
#
# HDSatelit 0.7.5: "Mount disks" screen (Menu > Recordings and storage). On each row a stick, a USB/SATA hard disk, or
# an SD card, with its location from /media. OK opens a single list: mount locations (Automatic, /media/hdd, /media/usb,
# /media/usb2.., /media/mmc, label name), then "Unmount" or "Remount". Nothing to confirm: the choice applies immediately
# and remains after restart. Logic (and web page /mount-disks) is in Components/HdsMontareDiscuri.py;
# disk reading runs on a thread, with timeout (HarddiskSetup.HdsDiscCitire). 0.7.8 (MDP): the disk from
# which the image starts has the Startup disk row, without choices; OK and the bottom note explain why it
# remains mounted and where recordings are saved.
from .Screen import Screen
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.MenuList import MenuList
from Components import HdsMontareDiscuri as M
from Screens.ChoiceBox import ChoiceBox
from Screens.MessageBox import MessageBox
from Tools.ScaledSkin import scaledSkin
from enigma import eTimer

SKIN = """
<screen name="HdsMontareDiscuri" position="center,center" size="1100,620" backgroundColor="hdsPanelDialog" title="Montarea discurilor">
	<widget name="list" position="24,20" size="1052,400" itemHeight="50" font="HdsRegular;24" foregroundColor="hdsText" backgroundColor="hdsPanelDialog" backgroundColorSelected="hdsBrand" foregroundColorSelected="white" transparent="1" />
	<eLabel position="24,432" size="1052,1" backgroundColor="hdsLine" />
	<widget name="detalii" position="24,444" size="1052,80" font="HdsRegular;20" foregroundColor="hdsText2" backgroundColor="hdsPanelDialog" transparent="1" />
	<widget name="nota" position="24,530" size="1052,70" font="HdsRegular;18" foregroundColor="hdsText2" backgroundColor="hdsPanelDialog" transparent="1" />
</screen>"""


class HdsMontareDiscuri(Screen):
	def __init__(self, session):
		self.skin = scaledSkin(SKIN)
		Screen.__init__(self, session)
		self.skinName = ["HdsMontareDiscuri"]
		self.setTitle(_("Montarea discurilor"))
		self.randuri = []
		self["list"] = MenuList([_("Se citesc datele discului...")])
		self["detalii"] = Label("")
		self.notaImplicita = _("OK: alege locul de montare (/media/hdd, /media/usb, /media/mmc...), demontează discul ca "
			"să-l scoți în siguranță sau montează-l la loc. Alegerea rămâne și după repornire.")
		self["nota"] = Label(self.notaImplicita)
		self["actions"] = ActionMap(["OkCancelActions", "DirectionActions"], {
			"ok": self.ok,
			"cancel": self.inchideSauOpreste,
			"up": self.sus,
			"down": self.jos,
		}, -1)
		self.ceas = eTimer()
		self.ceas.callback.append(self.urmareste)
		self.onClose.append(self.ceas.stop)
		# 0.7.7 (DRG): after a disk mounted, unknown to the manager, is put back in its list, the screen reads again
		self.ceasReparare = eTimer()
		self.ceasReparare.callback.append(self.dupaReparare)
		self.onClose.append(self.ceasReparare.stop)
		self.citind = False
		self.deAratat = None
		# reading is another window: it opens at first execution, not from onLayoutFinish (Session.open would refuse it)
		self.onFirstExecBegin.append(self.citeste)
		try:
			from Components.Harddisk import harddiskmanager
			harddiskmanager.on_partition_list_change.append(self.discuriSchimbate)
			self.onClose.append(lambda: harddiskmanager.on_partition_list_change.remove(self.discuriSchimbate))
		except (ImportError, ValueError):
			pass
		if M.inLucru():
			self.ceas.start(500, False)

	def sus(self):
		self["list"].up()
		self.arataDetalii()

	def jos(self):
		self["list"].down()
		self.arataDetalii()

	def discuriSchimbate(self, *argumente):
		if not M.inLucru() and not self.citind:
			self.citeste()

	def citeste(self):
		from Screens.HarddiskSetup import HdsDiscCitire
		self.citind = True
		self.session.openWithCallback(self.listaGata, HdsDiscCitire, M.lista)

	def listaGata(self, rez):
		self.citind = False
		if rez is None:
			return
		if rez["stare"] != "gata":
			self.randuri = []
			self["list"].setList([_("Discul nu răspunde la timp. Încearcă din nou.")])
			return
		self.randuri = rez["valoare"] or []
		if M.reparaNecunoscute(self.randuri):
			self.ceasReparare.start(3000, True)
		if not self.randuri:
			self["list"].setList([_("Niciun hard disk și niciun stick USB găsit.")])
		else:
			self["list"].setList([M.textStareAfisat(r) if r.get("loc_afisat") and r["loc_afisat"] != r.get("loc") else
				"%s   %s   %s" % (r["nume"], r["marime"], M.textStareAfisat(r)) for r in self.randuri])
		self.arataDetalii()
		l, self.deAratat = self.deAratat, None
		if l is not None:
			self.session.open(MessageBox, l["mesaj"], MessageBox.TYPE_INFO if l["stare"] == M.GATA else MessageBox.TYPE_ERROR,
				timeout=10)

	def dupaReparare(self):
		if not M.inLucru() and not self.citind:
			self.citeste()

	def randAles(self):
		i = self["list"].getSelectedIndex()
		if 0 <= i < len(self.randuri):
			return self.randuri[i]
		return None

	def arataDetalii(self):
		r = self.randAles()
		text = ""
		if r is not None:
			parti = [M.textStareAfisat(r)]
			if r.get("sistem"):
				parti.append(_("Sistemul de fișiere: %s") % r["sistem"])
			if r.get("ales"):
				parti.append(_("Locul ales: %s") % ("/media/" + r["ales"]))
			text = ". ".join(parti)
		l = M.stareLucru()
		if l is not None:
			if l["fel"] == M.RECUPERARE:
				# The diagnosis is already in the note; the result and path must fit.
				nota = M.notaRand(r) if r is not None else ""
				text = l["mesaj"][len(nota):].strip() if nota and l["mesaj"].startswith(nota) else l["mesaj"]
				if l["stare"] == M.IN_LUCRU:
					text += "\n" + _("OK sau EXIT: oprește recuperarea și păstrează starea.")
			else:
				text = (text + "\n" if text else "") + l["mesaj"]
		self["detalii"].setText(text)
		# startup disk: bottom note says why it has no choices (and where recordings go)
		self["nota"].setText((M.notaRand(r) if r is not None else "") or self.notaImplicita)

	def ok(self):
		r = self.randAles()
		if M.inLucru():
			l = M.stareLucru()
			if l and l["fel"] == M.RECUPERARE:
				M.porneste(M.OPRESTE_RECUPERARE, l["dispozitiv"])
			return
		if r is None:
			return
		if r.get("pornire"):
			self.session.open(MessageBox, M.notaRand(r) or M.textStareAfisat(r), MessageBox.TYPE_INFO, timeout=10)
			return
		alegeri = []
		for valoare, text in r["alegeri"]:
			eticheta = _("Montează în %s") % text if valoare else _("Automat (primul nume liber)")
			if valoare == r["ales"]:
				eticheta += "  " + _("(ales acum)")
			alegeri.append((eticheta, (M.LOC, valoare)))
		if r.get("schimb_hdd"):
			alegeri.append((M.textSchimbHdd(r), (M.SCHIMB_HDD, None)))
		if r["poate_demonta"]:
			alegeri.append((_("Demontează (poți scoate discul în siguranță)"), (M.DEMONTARE, None)))
		if r["poate_monta"]:
			alegeri.append((_("Montează la loc"), (M.MONTARE, None)))
		if r.get("poate_recupera"):
			for dest, nume in r.get("destinatii_recuperare", []):
				alegeri.append((_("Recuperează numai prin citire în %s") % nume, (M.RECUPERARE, dest)))
				alegeri.append((_("Copiază tot discul pe %s") % nume, (M.COPIE_INTEGRALA, dest)))
		if not alegeri:
			self.session.open(MessageBox, M.textStareAfisat(r), MessageBox.TYPE_INFO, timeout=8)
			return
		self.session.openWithCallback(lambda ales: self.ales(r, ales), ChoiceBox, title=r["nume"], list=alegeri)

	def ales(self, r, ales):
		if not ales:
			return
		fel, nume = ales[1]
		bun, mesaj = M.porneste(fel, r["dispozitiv"], nume, **({"oferta": r.get("oferta", "")} if fel == M.LOC else {}))
		if not bun:
			self.session.open(MessageBox, mesaj, MessageBox.TYPE_ERROR)
			return
		self.arataDetalii()
		self.ceas.start(500, False)

	def urmareste(self):
		l = M.stareLucru()
		if l is not None and l["stare"] == M.IN_LUCRU:
			self.arataDetalii()
			return
		self.ceas.stop()
		# first the new list, then the result message over it
		self.deAratat = l
		self.citeste()

	def inchideSauOpreste(self):
		l = M.stareLucru()
		if l and l["stare"] == M.IN_LUCRU and l["fel"] == M.RECUPERARE:
			M.porneste(M.OPRESTE_RECUPERARE, l["dispozitiv"])
		self.close()
