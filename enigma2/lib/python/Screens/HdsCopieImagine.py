# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsCopieImagine: "Full Image Backup" screen (Menu > Settings > Software & Firmware, next to "Settings Backup").
# Logic is in Components/HdsCopieImagine.py, same for the /image-backup web page (HdsWebControl/copie_imagine_web.py).
#
# As few steps as possible: the stick with the most space is chosen automatically, OK (or GREEN) on "Make backup now" starts it,
# without questions (backup only reads from the receiver). The backup runs on its own thread: step, percentage, and time remaining are
# visible here and on the web; EXIT closes the screen and the backup continues (at the end a message on the TV), YELLOW stops it. The
# backup is restored with "New image from stick", like any image from the site.
#
# Skin: the fallback for scanners (Screens/ScanerCablu.skin_rezerva), on any theme, like HdsCopieSetariScreen.

from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.Sources.List import List
from Components.Sources.StaticText import StaticText
from Screens.Screen import Screen

from Components import HdsCopieImagine as C
from Components.HdsCursorLista import pune_randurile

COTE = {"eticheta": 480}


def _nimic():
	pass


class HdsCopieImagineScreen(Screen):
	"""Rows: "Backup now", "Backup location", "Search again"."""

	def __init__(self, session):
		Screen.__init__(self, session)
		from Screens.ScanerCablu import (skin_rezerva, culoare_valoare, _culoare_skin, fonturi_texte, potriveste_textul,
			TASTE_RIDICATE)
		self.skin = skin_rezerva("HdsCopieImagineScreen", COTE)
		self._fonturi = fonturi_texte("HdsCopieImagineScreen")
		self._potriveste = potriveste_textul
		self._culoare = culoare_valoare()
		self._culoare_stinsa = _culoare_skin("hdsLabel")
		self._culoare_nota = _culoare_skin("hdsAmber")
		if self._culoare_stinsa is None:
			self._culoare_stinsa = 0x8A93A6
		if self._culoare_nota is None:
			self._culoare_nota = 0xF5B83D
		self.suport, self.motiv = C.suport()
		self.medii = []
		self._text_medii = ""
		self.id_mediu = None
		self.id_loc = ""
		self._inchis = False
		self._mesaj = ""
		self._semnal_medii = None
		self["lista"] = List([], enableWrapAround=True)
		self["preview"] = Label("")
		self["stare"] = Label("")
		self["key_red"] = StaticText(_("Înapoi"))
		self["key_green"] = StaticText("")
		self["key_yellow"] = StaticText("")
		self["key_blue"] = StaticText("")
		actiuni = {
			"ok": self.ok,
			"cancel": self.close,
			"red": self.close,
			"green": self.faCopia,
			"yellow": self.opreste,
			"blue": self.stergeCopii,
			"up": self.sus,
			"down": self.jos,
			"left": self.stanga,
			"right": self.dreapta,
			"upRepeated": self.sus,
			"downRepeated": self.jos,
			"leftRepeated": self.stanga,
			"rightRepeated": self.dreapta,
		}
		actiuni.update((nume, _nimic) for nume in TASTE_RIDICATE)
		self["actions"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions"], actiuni, -1)
		self.setTitle(_("Copia completă a imaginii"))
		from enigma import eTimer
		self._ceas = eTimer()
		try:
			self._legatura = self._ceas.timeout.connect(self._verifica)
		except AttributeError:
			self._ceas.callback.append(self._verifica)
		try:
			from Components.Harddisk import harddiskmanager
			self._semnal_medii = harddiskmanager.on_partition_list_change
			self._semnal_medii.append(self._mediiSchimbate)
		except (ImportError, AttributeError):
			pass
		self.onClose.append(self._laInchidere)
		self.onLayoutFinish.append(self._laInceput)
		C.ecrane.append(self)

	# ---- status ----
	def _laInceput(self):
		self.cautaDinNou()
		if C.ocupat() or self._surse().get("pending"):
			self._ceas.start(1000, False)

	def cautaDinNou(self):
		if self._inchis:
			return
		self.suport, self.motiv = C.suport()
		if self.motiv == getattr(C, "NU_DREAM_ASTEAPTA", None):
			self._ceas.start(1000, False)
		try:
			d = C.stareMedii()
			self.medii, self._text_medii = d["medii"], d["text"]
		except Exception as eroare:
			print("[HdsCopieImagine] medii: %r" % (eroare,))
			self.medii = []
			self._text_medii = _("Citirea discurilor a eșuat. Apasă „Caută din nou”.")
		implicit = C.mediuAles(self.medii, self.id_mediu)
		self.id_mediu = implicit["id"] if implicit else None
		self._arata()

	def _mediiSchimbate(self, *args):
		if not self._inchis and not C.ocupat():
			self.cautaDinNou()

	def _verifica(self):
		if self._inchis:
			return
		if self.motiv == getattr(C, "NU_DREAM_ASTEAPTA", None):
			self.cautaDinNou()
			if self.motiv == getattr(C, "NU_DREAM_ASTEAPTA", None):
				return
		if not C.ocupat():
			if self._surse().get("pending"):
				self._arata()
				return
			self._ceas.stop()
			r = C.stare()["rezultat"]
			if r is not None:
				self._mesaj = r["mesaj"]
			self.cautaDinNou()
			return
		self._arata()

	def mediu(self):
		for m in self.medii:
			if m["id"] == self.id_mediu:
				return m
		return None

	# ---- drawing ----
	def _surse(self):
		return getattr(C, "locuriCopie", lambda: {})()

	def _numeSursa(self, surse):
		loc = C.stare().get('loc', '') if C.ocupat() else self.id_loc
		return next((r['label'] for r in surse['rows'] if r['id'] == loc), _('Slot %s (unavailable)') % loc) if loc else surse['current']

	def _randuri(self):
		m = self.mediu()
		if C.ocupat():
			fa = (_("Fă copia acum"), "fa", _("se face…"), self._culoare_stinsa)
		else:
			fa = (_("Fă copia acum"), "fa", "", self._culoare if m is not None and self.suport else self._culoare_stinsa)
		if m is not None:
			unde, culoare = m["nume"], self._culoare
		else:
			unde, culoare = _("niciun stick sau disc USB"), self._culoare_nota
		rows = [fa, (_("Locul copiei"), "mediu", unde, culoare)]
		if not self.suport and C.setariLaRefuz(self.motiv) and not C.ocupat():
			rows.insert(0, (_("Copia setărilor"), "copie-setari", "", self._culoare))
		if m is not None and not C.ocupat() and C.copiiExistente(m["id"]):
			rows.append((_("Copii făcute aici"), "copii", _("șterge"), self._culoare))
		sources = self._surse()
		if sources.get('enabled'):
			rows.append((_('Source image'), 'sursa', self._numeSursa(sources), self._culoare))
		else:
			self.id_loc = ''
		rows.append((_("Use backup prefix in image copy names"), "backup", _("Yes") if C.backupName() else _("No"), self._culoare))
		rows.append((_("Caută din nou"), "cauta", "", self._culoare))
		return rows

	def _textPreview(self):
		if not self.suport:
			m = self.mediu()
			return C.textSuport(self.motiv) + "\n" + (m["nume"] + "\n" if m else "") + self._text_medii
		st = C.stare()
		if st["lucreaza"]:
			if st["oprit"]:
				return _("Copia se oprește…")
			return st["text"] + "\n" + _("Nu scoate stickul până nu scrie „Copia e gata”. Poți ieși din ecran: copia "
				"continuă, iar la sfârșit apare un mesaj.")
		if self._mesaj:
			return self._mesaj
		surse = self._surse()
		sursa = (_("Imaginea sursă: %s") % self._numeSursa(surse) + ". ") if surse.get('enabled') else ""
		if self.mediu() is None:
			return sursa + self._text_medii
		punere = C.textPunere()
		if self._text_medii:
			return ((punere + "\n" if punere else "") + self._text_medii + "\n" + C.textParole() + "\n" + sursa
				+ _("Copia merge pe %s.") % self.mediu()["nume"])
		despre = C.textDespre() + "\n" + C.textParole() + "\n"
		partitii = getattr(C, "textPartitii", lambda: "")()
		if partitii:
			despre += partitii + "\n"
		if punere:
			despre += punere + "\n"
		copii = C.textCopii(self.mediu()["id"])
		return despre + (copii + "\n" if copii else "") + sursa + _("Copia merge pe %s.") % self.mediu()["nume"]

	def _ajutor(self):
		if C.ocupat():
			return _("GALBEN: oprește copia. EXIT: ieși, copia continuă.")
		cheie = self._cheie()
		if cheie == "copie-setari":
			return _("OK: deschide copia setărilor.")
		if cheie == "fa":
			return _("OK sau VERDE: copia se face acum pe locul ales la „Locul copiei”.")
		if cheie in ("sursa", "backup"):
			return _("Change with left, right or OK.")
		if cheie == "copii":
			return _("OK sau ALBASTRU: șterge copiile făcute pe acest loc.")
		if cheie == "mediu":
			return _("Schimbă cu stânga, dreapta sau OK.") if len(self.medii) > 1 else _("Numai acest loc e găsit.")
		return _("Caută din nou stickurile și discurile.")

	def _arata(self, stare=None):
		pune_randurile(self["lista"], self._randuri())
		self["preview"].setText(self._textPreview())
		self["stare"].setText(stare or self._ajutor())
		lucreaza = C.ocupat()
		self["key_green"].setText(_("Fă copia") if self.mediu() is not None and self.suport and not lucreaza else "")
		self["key_yellow"].setText(_("Oprește copia") if lucreaza else "")
		m = self.mediu()
		self["key_blue"].setText(_("Șterge copiile") if m is not None and not lucreaza and C.copiiExistente(m["id"]) else "")
		for n in ("preview", "stare"):
			self._potriveste(self[n], *self._fonturi[n])

	def _cheie(self):
		curent = self["lista"].getCurrent()
		return curent[1] if curent else None

	# ---- keys ----
	def sus(self):
		self["lista"].selectPrevious()
		self._arata()

	def jos(self):
		self["lista"].selectNext()
		self._arata()

	def _schimba(self, pas):
		if self._cheie() == 'sursa' and not C.ocupat():
			s = self._surse()
			ids = [''] + [r['id'] for r in s.get('rows', [])]
			i = ids.index(self.id_loc) if self.id_loc in ids else 0
			self.id_loc = ids[(i + pas) % len(ids)]
			self._mesaj = ""
			self._arata()
			return
		elif self._cheie() == "backup" and not C.ocupat():
			C.setBackupName(not C.backupName())
			self._arata()
			return
		if self._cheie() == "mediu" and self.medii and not C.ocupat():
			ids = [m["id"] for m in self.medii]
			i = ids.index(self.id_mediu) if self.id_mediu in ids else -1
			self.id_mediu = ids[(i + pas) % len(ids)]
			self._mesaj = ""
			self._arata()

	def stanga(self):
		self._schimba(-1)

	def dreapta(self):
		self._schimba(1)

	def ok(self):
		cheie = self._cheie()
		if cheie == "copie-setari":
			if not self.suport and C.setariLaRefuz(self.motiv) and not C.ocupat():
				from Screens.HdsCopieSetari import HdsCopieSetariScreen
				self.session.open(HdsCopieSetariScreen)
		elif cheie == "fa":
			self.faCopia()
		elif cheie == "sursa":
			self._schimba(1)
		elif cheie in ("mediu", "backup"):
			self._schimba(1)
		elif cheie == "copii":
			self.stergeCopii()
		elif cheie == "cauta":
			self._mesaj = ""
			self.cautaDinNou()

	def stergeCopii(self):
		m = self.mediu()
		if m is None or C.ocupat():
			return
		ok, self._mesaj = C.stergeCopii(m["id"])
		self.cautaDinNou()

	def faCopia(self):
		if C.ocupat() or not self.suport:
			return
		if self.mediu() is None:
			self.cautaDinNou()
		m = self.mediu()
		if m is None:
			self._arata(self._text_medii)
			return
		try:
			from Components.config import configfile
			configfile.save()  # current settings are included in the backup.
		except Exception as eroare:
			print("[HdsCopieImagine] setarile: %r" % (eroare,))
		self._mesaj = ""
		loc = getattr(self, "id_loc", "")
		pornit, mesaj = C.porneste(m["id"], loc=loc) if loc else C.porneste(m["id"])
		if not pornit:
			self._mesaj = mesaj
		self._arata()
		if pornit:
			self._ceas.start(1000, False)

	def opreste(self):
		if C.opreste():
			self._arata()

	def _laInchidere(self):
		self._inchis = True
		self._ceas.stop()
		if self in C.ecrane:
			C.ecrane.remove(self)
		if self._semnal_medii is not None and self._mediiSchimbate in self._semnal_medii:
			self._semnal_medii.remove(self._mediiSchimbate)


def main(session, **kwargs):
	session.open(HdsCopieImagineScreen)
