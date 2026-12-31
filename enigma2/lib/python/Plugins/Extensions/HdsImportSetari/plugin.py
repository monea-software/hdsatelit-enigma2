# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsImportSetari: the "Import channels and settings" screen (Scan menu, from data/menu.xml). It brings channels,
# bouquets, scheduled recordings, antenna settings, network and Wi-Fi, picons, safe general settings and access modules
# (their files copied as is, packages installed again, chosen module) from a copy and offers its plugins found in the
# receiver's sources (instaleaza_pluginuri, one by one, with confirmation from Extensions); skin
# does not. The copy comes: from a stick or disk (etc/enigma2 folder of
# another image, a flat copy, a .tar.gz archive), from another partition of the internal memory or from a receiver
# backup. Sources, decompression and import reside in Components/HdsImportSurse.py, also used by the web page
# /import (HdsWebControl/scanare_import_web.py).
#
# The screen: rows like in scanners (List source, two columns: label and value), in skin HDSatelit screen
# HdsImportSetariScreen, on other skins the scanner backup skin (Screens/ScanerCablu.skin_rezerva). The source is chosen
# with left/right or with OK from a list (AlegereDinLista, with the title of each medium); "Import now" and "Search
# again" are also rows, so everything works only with arrows and OK. Searching for sources and decompression run on a
# separate thread (a stick can be slow); import (a few small files and reloading the list) on the enigma2 thread.
# Before import: confirmation, with "No" chosen, and backup of current files (HdsImportSurse.import). Settings are
# not written to settings while enigma2 is running: they go to settings.from-copy (Components/HdsSetariDinCopie.py)
# and enter at the next interface start.

import threading

from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.Sources.List import List
from Components.Sources.StaticText import StaticText
from Screens.Screen import Screen
from Screens.MessageBox import MessageBox

from Components import HdsImportSurse as surse_import
from Components import HdsSetariDinCopie

ALEGERI = surse_import.ALEGERI
alegeri_efective = surse_import.alegeri_efective
# label column (480 to 1920, as in skin.xml); value has 632 px (HdsBold 30)
COTE = {"eticheta": 480}
LATIME_SURSA = 632


eticheta_alegere = surse_import.eticheta_alegere
ajutor_alegere = surse_import.ajutor_alegere


def _nota_surse(catalog):
	"""Note about package sources in confirmation (like on the extensions web page)."""
	from Components import HdsExtensiiLucru as L

	def nota(pachete):
		externe = ["%s (%s)" % (n, a) if a else n for n, a in L.surseExterne(catalog, pachete)]
		if not externe:
			return _("Verificat de HD Satelit.") if L.culoareNota(catalog, pachete) == "bun" else ""
		if len(externe) == 1:
			return _("Nu este verificat de HD Satelit. Vine din sursa %s.") % externe[0]
		return _("Nu sunt verificate de HD Satelit. Vin din sursele %s.") % ", ".join(externe)
	return nota


def deschide_cand_se_poate(session, la_inchidere, ecran, *argumente):
	"""Open `ecran` now if a screen is running on top, otherwise as soon as it is (queue in
	Components/HdsDeschidereAmanata, the one for foreign plugins). Why: the next plugin opens from the closing response of the
	previous one, and the window left underneath might be one marked for closing while it was covered (an announcement with an id
	replaced in the meantime, for example "channel not found"): Screen.execBegin closes it on the spot, the session remains without
	a running screen and session.open throws "modal open are allowed only from a screen which is modal!", meaning the
	interface crashed in the middle of plugin installation from the copy."""
	from Components import HdsDeschidereAmanata as A
	if A.poateDeschide(session):
		return session.openWithCallback(la_inchidere, ecran, *argumente)
	return A.amana(session, "HdsImportSetari", la_inchidere, ecran, argumente, {})


def instaleaza_pluginuri(session, nume, la_sfarsit=None):
	"""`nume` plugins (from the copy, located in the receiver sources), one by one, each with confirmation and work from
	Extensions (Screens/HdsExtensii.HdsExtensiiActiune); la_sfarsit() after the last one. The catalog
	is read on a thread (opkg files can be a few MB). Each screen opens with deschide_cand_se_poate."""
	from Components import HdsExtensiiLucru as L
	from Components import HdsPachete as P
	from Components.Ipkg import opkgArguments
	ramase = list(nume or [])
	pastrat = []

	def sfarsit():
		del pastrat[:]
		if la_sfarsit is not None:
			la_sfarsit()

	def urmatorul(catalog, *_a):
		while ramase:
			p = catalog.pachete.get(ramase.pop(0))
			if p is None or p.instalat or not p.se_poate_instala:
				continue
			if L.motivOcupat() is not None:
				break
			plan, _eroare = L.planInstalare(catalog, p, opkgArguments, _nota_surse(catalog))
			if plan is None:
				continue
			plan.setdefault("titluri", L.titluri(catalog))
			from Screens.HdsExtensii import HdsExtensiiActiune
			deschide_cand_se_poate(session, lambda *_r: urmatorul(catalog), HdsExtensiiActiune, plan)
			return
		sfarsit()

	def citit(catalog, eroare):
		if catalog is None:
			print("[HdsImportSetari] catalogul pachetelor: %s" % eroare)
			sfarsit()
			return
		urmatorul(catalog)

	pastrat.append(surse_import.Lucrare(P.incarca, citit))


def scurt(text, latime=LATIME_SURSA):
	"""Value in the "Source" row, based on measured width (Components/HdsLatimeText.py, HdsBold 30): full if it fits, otherwise
	without the trailing parenthesis, then only the last path name, then truncated to the right with "..." (the beginning
	of the backup name remains); full text is in the description below the list."""
	from Components.HdsLatimeText import incape, scurteaza
	if incape(text, latime, "HdsBold", 30):
		return text
	if text.endswith(")") and " (" in text:
		return scurt(text[:text.rindex(" (")], latime)
	if "/" in text.rstrip("/"):
		return scurt(text.rstrip("/").rsplit("/", 1)[1], latime)
	return scurteaza(text, latime, "HdsBold", 30)


def _nimic():
	pass


class HdsImportSetariScreen(Screen):
	"""Rows: Source, the eight choices (CHOICES: Yes / No, or "missing from backup"), "Import now",
	"Install plugins from backup" (after an import with plugins to offer), "Search again"."""

	def __init__(self, session):
		Screen.__init__(self, session)
		from Screens.ScanerCablu import (skin_rezerva, culoare_valoare, _culoare_skin, fonturi_texte, potriveste_textul,
			TASTE_RIDICATE)
		self.skin = skin_rezerva("HdsImportSetariScreen", COTE)
		self._fonturi = fonturi_texte("HdsImportSetariScreen")
		self._potriveste = potriveste_textul
		self._culoare = culoare_valoare()
		self._culoare_stinsa = _culoare_skin("hdsLabel")
		self._culoare_nota = _culoare_skin("hdsAmber")
		if self._culoare_stinsa is None:
			self._culoare_stinsa = 0x8A93A6
		if self._culoare_nota is None:
			self._culoare_nota = 0xF5B83D
		self.alegeri = dict(surse_import.ALEGERI_IMPLICITE)
		st = surse_import.stare()
		self.surse = list(st["surse"] or [])
		self.id_sursa = self.surse[0]["id"] if self.surse else None
		self._cand = st["cand"]
		self._cauta = True
		self._lucrare = None     # import started from this screen, until its end
		self._anulat = None      # threading.Event of that import: set at screen closure
		self._importat = False
		self._inchis = False
		self._stare_setari = {}
		self._rezultat = []    # messages of the last import, shown below the list until the next change
		self._oferite = []     # backup plugins found in receiver sources, after import
		self["lista"] = List([], enableWrapAround=True)
		self["preview"] = Label("")
		self["stare"] = Label("")
		self["key_red"] = StaticText(_("Înapoi"))
		self["key_green"] = StaticText("")
		self["key_yellow"] = StaticText(_("Caută din nou"))
		self["key_blue"] = StaticText("")
		actiuni = {
			"ok": self.ok,
			"cancel": self.close,
			"red": self.close,
			"green": self.importa,
			"yellow": self.cautaDinNou,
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
		self.setTitle(_("Import canale și setări"))
		self._arata()
		from enigma import eTimer
		self._ceas = eTimer()
		try:
			self._legatura = self._ceas.timeout.connect(self._verificaCautarea)
		except AttributeError:
			self._ceas.callback.append(self._verificaCautarea)
		self.onClose.append(self._laInchidere)
		self.onFirstExecBegin.append(self.cautaDinNou)
		self.onLayoutFinish.append(self._potrivesteTextele)

	# ---- sources ----
	def cautaDinNou(self):
		"""Starts the search (if one isn't already running, e.g., from web) and tracks the common state."""
		if self._lucrare is not None:
			return
		self._cauta = True
		self._rezultat = []
		surse_import.porneste_cautarea()
		self._arata()
		self._ceas.start(300, False)

	def _verificaCautarea(self):
		st = surse_import.stare()
		if st["cauta"]:
			return
		self._ceas.stop()
		self._cauta = False
		self.surse = list(st["surse"] or [])
		self._cand = st["cand"]
		if surse_import.sursa_dupa_id(self.id_sursa, self.surse) is None:
			self.id_sursa = self.surse[0]["id"] if self.surse else None
		self._arata()

	def sursa(self):
		return surse_import.sursa_dupa_id(self.id_sursa, self.surse)

	# ---- drawing ----
	def _randuri(self):
		s = self.sursa()
		if s is not None:
			# full: a row that doesn't fit scrolls (lib/gui/elabel.h)
			valoare, culoare = surse_import.text_sursa(s), self._culoare
		elif self._cauta:
			valoare, culoare = _("Se caută…"), self._culoare_stinsa
		else:
			valoare, culoare = _("nicio copie găsită"), self._culoare_nota
		randuri = [(_("Sursa"), "sursa", valoare, culoare)]
		for cheie, camp in ALEGERI:
			if s is not None and not s.get(camp):
				randuri.append((eticheta_alegere(cheie), cheie, _("lipsește din copie"), self._culoare_stinsa))
			else:
				randuri.append((eticheta_alegere(cheie), cheie, _("Yes") if self.alegeri[cheie] else _("No"),
					self._culoare))
		randuri.append((_("Importă acum"), "importa", "", self._culoare))
		if self._oferite:
			randuri.append((_("Instalează pluginurile din copie"), "pluginuri", str(len(self._oferite)), self._culoare))
		randuri.append((_("Caută din nou"), "cauta", "", self._culoare))
		if self._stare_setari.get("asteapta"):
			randuri.append((_("Repornește interfața acum"), "reporneste", "", self._culoare))
		return randuri

	def _citesteStareaSetarilor(self):
		"""Imported settings that apply only upon interface reboot (settings.din-copie), read once per draw."""
		try:
			self._stare_setari = HdsSetariDinCopie.stare()
		except Exception as eroare:
			print("[HdsImportSetari] setarile importate: %s" % eroare)
			self._stare_setari = {}

	def _textPreview(self):
		"""Text below the list; also reads the state of imported settings (once per draw, for the reboot row)."""
		self._citesteStareaSetarilor()
		if self._rezultat:
			return "\n".join(self._rezultat)
		s = self.sursa()
		if s is not None:
			text = surse_import.descriere_sursa(s)
		elif self._cauta:
			text = _("Se caută copiile pe stick-uri, discuri și în memoria receptorului…")
		else:
			text = surse_import.text_fara_surse()
		if not self._cauta:
			# backup archives skipped during search (cannot be read): the user finds out why their backup doesn't appear in the list
			try:
				necitite = surse_import.text_necitite(surse_import.stare().get("necitite"))
			except Exception as eroare:
				print("[HdsImportSetari] arhivele necitite: %s" % eroare)
				necitite = []
			if necitite:
				text = "\n".join([text] + necitite)
		try:
			randuri = HdsSetariDinCopie.texteStare(self._stare_setari) if self._stare_setari else []
		except Exception as eroare:
			print("[HdsImportSetari] starea setarilor importate: %s" % eroare)
			randuri = []
		return "\n".join([text] + randuri)

	def _ajutor(self):
		"""Status row: what the highlighted row means and what the keys do."""
		if self._cauta and not self.surse:
			return _("Se caută…")
		if not self.surse:
			return _("Pune stick-ul cu copia și alege „Caută din nou”.")
		cheie = self._cheie()
		if ajutor_alegere(cheie):
			return ajutor_alegere(cheie)
		if cheie == "pluginuri":
			return _("Câte unul, cu întrebarea de la Extensii.")
		if cheie == "reporneste":
			return _("Setările importate intră după repornirea interfeței: câteva secunde, apoi canalul pornește iar.")
		if len(self.surse) > 1:
			return _("%d copii găsite. Alege cu OK, stânga sau dreapta; importă cu „Importă acum”.") % len(self.surse)
		return _("Schimbă cu OK, stânga sau dreapta; importă cu „Importă acum”.")

	def _arata(self, stare=None):
		text = self._textPreview()
		lista = self["lista"]
		index = lista.getIndex() if lista.list else 0
		lista.setList(self._randuri())
		lista.setIndex(index or 0)
		self["preview"].setText(text)
		self["stare"].setText(stare or self._ajutor())
		self._potrivesteTextele()
		self["key_green"].setText(_("Importă") if self.sursa() is not None else "")

	# ---- keys ----
	def _cheie(self):
		curent = self["lista"].getCurrent()
		return curent[1] if curent else None

	def _potrivesteTextele(self, nume=("preview", "stare")):
		"""With enlarged fonts (OSD font size over 100%), text that no longer fits is written smaller."""
		for n in nume:
			self._potriveste(self[n], *self._fonturi[n])

	def sus(self):
		self["lista"].selectPrevious()
		self["stare"].setText(self._ajutor())
		self._potrivesteTextele(("stare",))

	def jos(self):
		self["lista"].selectNext()
		self["stare"].setText(self._ajutor())
		self._potrivesteTextele(("stare",))

	def _schimba(self, pas):
		self._rezultat = []
		cheie = self._cheie()
		if cheie == "sursa":
			ids = [s["id"] for s in self.surse]
			if not ids:
				return
			i = ids.index(self.id_sursa) if self.id_sursa in ids else -1
			self.id_sursa = ids[(i + pas) % len(ids)]
			self._arata()
		elif cheie in self.alegeri:
			s = self.sursa()
			camp = dict(ALEGERI)[cheie]
			if s is not None and not s.get(camp):
				self._arata(_("Copia aleasă nu are așa ceva."))
				return
			self.alegeri[cheie] = not self.alegeri[cheie]
			self._arata()

	def stanga(self):
		self._schimba(-1)

	def dreapta(self):
		self._schimba(1)

	def ok(self):
		cheie = self._cheie()
		if cheie == "sursa":
			if not self.surse:
				self.cautaDinNou()
				return
			from Screens.ScanerCablu import AlegereDinLista
			randuri = surse_import.alegeri_surse(self.surse)
			poz = [i for i, r in enumerate(randuri) if r[1] == self.id_sursa]
			self.session.openWithCallback(self._dupaAlegere, AlegereDinLista, title=_("Sursa"), list=randuri,
				selection=poz[0] if poz else 1)
		elif cheie in self.alegeri:
			self._schimba(1)
		elif cheie == "importa":
			self.importa()
		elif cheie == "cauta":
			self.cautaDinNou()
		elif cheie == "pluginuri":
			nume = [p[0] for p in self._oferite]
			self._oferite = []
			self._arata()
			instaleaza_pluginuri(self.session, nume)
		elif cheie == "reporneste":
			self.session.openWithCallback(self._dupaIntrebareRepornire, MessageBox,
				_("Interfața repornește acum, ca să intre setările importate. Continui?"), MessageBox.TYPE_YESNO,
				default=False)

	def _dupaIntrebareRepornire(self, da=False):
		if da:
			from Screens.Standby import TryQuitMainloop
			self.session.open(TryQuitMainloop, 3)

	def _dupaAlegere(self, rand=None):
		self._rezultat = []
		if rand and rand[1] is not None and surse_import.sursa_dupa_id(rand[1], self.surse) is not None:
			self.id_sursa = rand[1]
		self._arata()

	# ---- import ----
	def importa(self):
		s = self.sursa()
		if s is None:
			self._arata(_("Nu am găsit nicio copie."))
			return
		if not any(alegeri_efective(self.alegeri, s).values()):
			self._arata(_("Alege cel puțin un lucru de importat."))
			return
		if self._lucrare is not None or surse_import.ocupat():
			self._arata(_("Un import e deja în curs. Așteaptă să se termine."))
			return
		# message box has room for three rows: short backup name, full path is below the list
		text = _("Canalele și setările alese se înlocuiesc cu cele din „%s”. Cele de acum rămân într-o copie de "
			"siguranță pe receptor. Continui?") % scurt(surse_import.text_sursa(s))
		if alegeri_efective(self.alegeri, s).get("retea"):
			text += "\n" + _("Rețeaua se schimbă: legătura poate cădea câteva secunde.")
		if alegeri_efective(self.alegeri, s).get("acces"):
			text += "\n" + _("Modulele de acces vin din copie; fișierele lor de acum se păstrează.")
		self.session.openWithCallback(self._dupaConfirmare, MessageBox, text, MessageBox.TYPE_YESNO, default=False)

	def _dupaConfirmare(self, da=False):
		s = self.sursa()
		if not da or s is None:
			return
		alegeri = alegeri_efective(self.alegeri, s)
		self._anulat = threading.Event()
		# preparation, backup, and file writing run on the import thread; here remain the current settings
		# text (before) and channel list reload (after), in HdsImportSurse.porneste_importul
		self._importat = False
		lucrare = surse_import.porneste_importul(s, alegeri, self._dupaImport, self._anulat)
		if lucrare is None:
			self._arata(_("Un import e deja în curs. Așteaptă să se termine."))
		elif not self._importat:
			self._lucrare = lucrare
			self._arata(_("Se pregătește copia…"))

	def _dupaImport(self, rezultat):
		"""On the enigma2 thread, at the end of the import (lock is already released). A screen closed in the meantime
		draws nothing; result remains in the common state (and in /import)."""
		self._importat = True
		self._lucrare = None
		if self._inchis:
			return
		# messages (backup, files, settings) don't fit in a message box: they remain below the list
		self._rezultat = list(rezultat.get("mesaje") or [])
		self._oferite = list((rezultat.get("pachete") or {}).get("oferite") or [])
		if (rezultat.get("pachete") or {}).get("fara_lista"):
			self._rezultat.append(_("Lista surselor de pachete nu e descărcată încă: o descarci din Meniu, "
				"Extensii."))
		self._arata(_("Import terminat.") if rezultat.get("ok") else _("Importul nu s-a făcut."))

	def _laInchidere(self):
		"""Import thread does not stop halfway: if it was still preparing the backup, it writes nothing to the receiver (cancelled);
		if it was already writing, it finishes. The lock is released by the end of the thread (porneste_importul)."""
		self._inchis = True
		self._ceas.stop()
		if self._anulat is not None:
			self._anulat.set()


def main(session, **kwargs):
	session.open(HdsImportSetariScreen)


def Plugins(**kwargs):
	"""0.2.6: the screen belongs to the image and opens only from the menu, Scan > "Import
	channels and settings" (data/menu.xml, entryID hds_import_setari, via Screens/HdsImportSetari.py; in web /import). No
	descriptors: it no longer appears in the extensions list, on the blue button, or attached to the "scan" menu."""
	return []
