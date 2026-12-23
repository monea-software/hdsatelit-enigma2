# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsCopieSetari: "Settings Backup" screen (Menu > Settings > Software & Firmware, next to software update): settings
# backup to a stick or disk, daily automatic backup, found backups, and restoring them. Logic is in
# Components/HdsCopieSetari.py, same for the /settings-backup web page (HdsWebControl/copie_setari_web.py).
#
# Rows like scanners and import (List source, label and value), in skin HDSatelit screen HdsCopieSetariScreen,
# on other skins the fallback skin for scanners (Screens/ScanerCablu.skin_rezerva). Everything works only with arrows and OK;
# colored keys are shortcuts: GREEN makes the backup (with the list of locations refreshed automatically when the stick was
# inserted after opening), OK or YELLOW restores the highlighted backup, BLUE deletes it. Searching for backups and making the backup run on a separate thread (a stick can be slow); restoration is NOT done while the interface is
# running: the request is written, the interface restarts, and enigma2.sh restores the backup before it. Restoration and deletion
# ask for confirmation first, with "No" selected.

import os

from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.Sources.List import List
from Components.Sources.StaticText import StaticText
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen

from Components import HdsCopieSetari as C
from Components.HdsCursorLista import pune_randurile

# label column (480 to 1920, like HdsImportSetariScreen); value has 632 px (HdsBold 30).
COTE = {"eticheta": 480}
LATIME_VALOARE = 632


def _nimic():
	pass


def scurt(text, latime=LATIME_VALOARE):
	"""Value of a row, based on measured width (HdsBold 30): full if it fits, otherwise without the closing parenthesis,
	then truncated to the right with "..."; the full text is in the description below the list."""
	from Components.HdsLatimeText import incape, scurteaza
	if incape(text, latime, "HdsBold", 30):
		return text
	if text.endswith(")") and " (" in text:
		return scurt(text[:text.rindex(" (")], latime)
	return scurteaza(text, latime, "HdsBold", 30)


def eticheta_copie(c):
	return _("Copia din %s") % c["data_text"]


def valoare_copie(c):
	receptor = _("acest receptor") if c["acest"] else _("alt receptor")
	return "%s, %s" % (c["versiune"] or "?", receptor)


class HdsCopieSetariScreen(Screen):
	"""Rows: "Backup now", "Backup location", "Automatic backup", "Kept automatic backups", found backups, "Search again"
	(and "Cancel restoration" while waiting for a request)."""

	def __init__(self, session):
		Screen.__init__(self, session)
		from Screens.ScanerCablu import (skin_rezerva, culoare_valoare, _culoare_skin, fonturi_texte, potriveste_textul,
			TASTE_RIDICATE)
		self.skin = skin_rezerva("HdsCopieSetariScreen", COTE)
		self._fonturi = fonturi_texte("HdsCopieSetariScreen")
		self._potriveste = potriveste_textul
		self._culoare = culoare_valoare()
		self._culoare_stinsa = _culoare_skin("hdsLabel")
		self._culoare_nota = _culoare_skin("hdsAmber")
		if self._culoare_stinsa is None:
			self._culoare_stinsa = 0x8A93A6
		if self._culoare_nota is None:
			self._culoare_nota = 0xF5B83D
		self.cfg = C.config_copie()
		st = C.stare()
		self.medii = list(st["medii"] or [])
		self.copii = list(st["copii"] or [])
		implicit = C.mediu_implicit(self.medii)
		self.id_mediu = implicit["id"] if implicit else None
		self._cauta = True
		self._inchis = False
		self._recauta = False
		self._semnal_medii = None
		self._rezultat = []
		self["lista"] = List([], enableWrapAround=True)
		self["preview"] = Label("")
		self["stare"] = Label("")
		self["key_red"] = StaticText(_("Înapoi"))
		self["key_green"] = StaticText(_("Fă copia"))
		self["key_yellow"] = StaticText("")
		self["key_blue"] = StaticText("")
		actiuni = {
			"ok": self.ok,
			"cancel": self.close,
			"red": self.close,
			"green": self.verde,
			"yellow": self.puneLaLoc,
			"blue": self.sterge,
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
		self.setTitle(_("Copia setărilor"))
		from enigma import eTimer
		self._ceas = eTimer()
		try:
			self._legatura = self._ceas.timeout.connect(self._verifica)
		except AttributeError:
			self._ceas.callback.append(self._verifica)
		self._arata()
		try:
			from Components.Harddisk import harddiskmanager
			self._semnal_medii = harddiskmanager.on_partition_list_change
			self._semnal_medii.append(self._mediiSchimbate)
		except (ImportError, AttributeError):
			pass
		self.onClose.append(self._laInchidere)
		self.onFirstExecBegin.append(self.cautaDinNou)
		self.onLayoutFinish.append(self._potrivesteTextele)
		self._ceas.start(1000, False)

	# ---- common state (screen and web) ----
	def cautaDinNou(self):
		if self._inchis:
			return
		self._cauta = True
		C.porneste_cautarea()
		self._arata()
		self._ceas.start(300, False)

	def _mediiSchimbate(self, *args):
		if not self._inchis:
			self._recauta = True
			self._ceas.start(300, False)

	def _verifica(self):
		if self._inchis:
			return
		st = C.stare()
		if self._recauta and not st["cauta"] and not st["lucreaza"]:
			self._recauta = False
			if C.medii_schimbate():
				self._cauta = True
				C.porneste_cautarea()
			st = C.stare()
		if st["cauta"] or st["lucreaza"]:
			self._arata()
			return
		self._ceas.start(1000, False)
		st_module = self._stareModule()
		module_gata = self._module["module_lucreaza"] and not st_module["module_lucreaza"]
		# Periodic reading does not delete existing action messages.
		if not self._cauta and not self._asteapta_copia and not self._ocupat \
				and self.medii == list(st["medii"] or []) and self.copii == list(st["copii"] or []) \
				and self._spatiu == C.avertizare_spatiu() and self._module == st_module:
			return
		self._cauta = False
		self.medii = list(st["medii"] or [])
		self.copii = list(st["copii"] or [])
		if C.mediu_dupa_id(self.id_mediu, self.medii) is None:
			implicit = C.mediu_implicit(self.medii)
			self.id_mediu = implicit["id"] if implicit else None
		if st.get("ultimul") is not None and self._asteapta_copia:
			self._rezultat = list(st["ultimul"].get("mesaje") or [])
			self._asteapta_copia = False
		self._arata(st_module["module_mesaj"] if module_gata else None)

	_asteapta_copia = False

	def mediu(self):
		return C.mediu_dupa_id(self.id_mediu, self.medii)

	def copie(self):
		cheie = self._cheie()
		if cheie and cheie.startswith("copie:"):
			return C.copie_dupa_id(cheie[6:], self.copii)
		return None

	def _cerere(self):
		return C.cerere_in_asteptare()

	# ---- drawing ----
	def _randuri(self):
		automat = self.cfg.automat.value == "zilnic"
		m = self.mediu()
		if m is not None:
			# values remain intact: a row that does not fit scrolls (lib/gui/elabel.h).
			unde, culoare_unde = m["nume"], self._culoare
		elif self._cauta:
			unde, culoare_unde = _("Se caută…"), self._culoare_stinsa
		else:
			unde, culoare_unde = _("niciun stick sau disc"), self._culoare_nota
		randuri = [
			(_("Fă copia acum"), "fa", _("se face…") if C.stare()["lucreaza"] == "copie" else "", self._culoare_stinsa),
			(_("Locul copiei"), "mediu", unde, culoare_unde),
			(_("Copie automată"), "automat", _("Zilnic") if automat else _("Oprită"), self._culoare),
			(_("Copii automate păstrate"), "pastrate", self.cfg.pastrate.value,
				self._culoare if automat else self._culoare_stinsa),
		]
		if self._spatiu:
			randuri.append((_("Mută pe USB"), "spatiu", _("Memorie aproape plină"), self._culoare_nota))
		for c in self.copii:
			randuri.append((eticheta_copie(c), "copie:" + c["id"], valoare_copie(c),
				self._culoare if c["acest"] else self._culoare_stinsa))
		if not self.copii and not self._cauta:
			randuri.append((_("Nicio copie găsită"), "nimic", "", self._culoare_stinsa))
		# 0.7.4: what was last restored (after a new image and plugins), like the "Last restoration" row on the web
		# page; full text is below the list.
		if self._textPunere():
			c = (C.citeste_rezultat() or {}).get("copie") or {}
			randuri.append((_("Ultima punere la loc"), "punere", c.get("data_text") or "", self._culoare))
		st_module = self._module
		if st_module["module"] or st_module["module_lucreaza"] or st_module["module_mesaj"]:
			randuri.append((_("Pune modulul") if st_module["module"] else _("Modulul din copie"), "module", ", ".join(st_module["module"]), self._culoare_nota))
		if self._cerere():
			randuri.append((_("Renunță la punerea la loc"), "anuleaza", "", self._culoare_nota))
		randuri.append((_("Caută din nou"), "cauta", "", self._culoare))
		return randuri

	def _textPunere(self):
		try:
			return C.text_ultima_punere()
		except Exception:
			return ""

	def _stareModule(self):
		from Plugins.Extensions.HdsWebControl.copie_setari_web import stare_module
		return stare_module(C)

	def _mesajModule(self):
		st = self._module
		return st["module_mesaj"] if self._cheie() == "module" or st["module_lucreaza"] or st["module_eroare"] else ""

	def _textPreview(self):
		if self._rezultat:
			return "\n".join(self._rezultat)
		cheie = self._cheie()
		if cheie == "spatiu":
			return self._spatiu
		if cheie == "punere":
			return self._textPunere()
		if cheie == "module":
			st = self._module
			return st["module_mesaj"] or st["intrebare_module"]
		c = self.copie()
		if c is not None:
			return C.descriere_copie(c) + "\n" + C.text_avertisment()
		if C.stare()["lucreaza"] == "mutare":
			return C.stare()["mesaj_mutare"]
		if C.ocupat():
			return _("Se face copia. Nu scoate stickul până nu scrie „Copia e gata”.")
		if cheie in ("automat", "pastrate"):
			return C.text_automat() + "\n" + _("Copia automată merge pe stickul de actualizare, dacă e băgat, altfel pe "
				"primul stick sau disc găsit.")
		if cheie == "anuleaza":
			return _("O copie așteaptă să fie pusă la loc la repornirea interfeței.")
		m = self.mediu()
		if m is None:
			if self._cauta:
				return _("Se caută stickurile, discurile și copiile de pe ele…")
			return _("Bagă un stick USB sau un disc în receptor. Lista se reface singură.")
		return (_("Copia merge pe %s: canalele, buchetele, listele DAB+ și DVB-T2, listele, conturile și portalurile IPTV, "
			"favoritele și țara de la radio, pluginurile cu setările lor, setările, rețeaua și Wi-Fi, "
			"cheile SSH și modulele de acces condiționat.") % m["nume"]) + "\n" + C.text_avertisment()

	def _ajutor(self):
		cheie = self._cheie()
		if cheie == "spatiu":
			if C.stare()["lucreaza"] == "mutare":
				return C.stare()["mesaj_mutare"]
			return _("OK pentru mutarea pe USB.")
		if cheie == "fa":
			return _("OK sau VERDE: copia se face acum pe locul ales la „Locul copiei”.")
		if cheie == "mediu":
			return _("Schimbă cu stânga, dreapta sau OK.") if len(self.medii) > 1 else _("Numai acest loc e găsit.")
		if cheie == "automat":
			return _("Zilnic: o copie pe zi, singură, cât receptorul e pornit.")
		if cheie == "pastrate":
			return _("Câte copii automate rămân pe stick; cele făcute de mână nu se șterg singure.")
		if cheie and cheie.startswith("copie:"):
			return _("OK sau GALBEN: pune la loc. ALBASTRU: șterge.")
		if cheie == "anuleaza":
			return _("OK: copia nu se mai pune la loc.")
		if cheie == "module":
			return _("OK sau VERDE: pune modulul din copie din feed, cu setările păstrate.")
		if cheie == "punere":
			# row only displays (text is below the list); does nothing on OK.
			return ""
		return _("Caută din nou stickurile și copiile.")

	def _arata(self, stare=None):
		self._module = self._stareModule()
		self._spatiu = C.avertizare_spatiu()
		self._ocupat = C.ocupat()
		# cursor remains on its row after key: backup rows, "nothing" and "cancel" appear and disappear above the
		# "search" row, so the row number does not reach.
		pune_randurile(self["lista"], self._randuri())
		self["preview"].setText(self._textPreview())
		self["stare"].setText(stare or self._mesajModule() or self._ajutor())
		self._taste()
		self._potrivesteTextele()

	def _taste(self):
		c = self.copie()
		if self._cheie() == "module":
			st = self._module
			self["key_green"].setText(_("Pune modulul") if st["module"] and not st["module_lucreaza"] else "")
		else:
			self["key_green"].setText(_("Fă copia") if self.mediu() is not None and not C.ocupat() else "")
		self["key_yellow"].setText(_("Pune la loc") if c is not None else "")
		self["key_blue"].setText(_("Șterge") if c is not None else "")

	def _potrivesteTextele(self, nume=("preview", "stare")):
		for n in nume:
			self._potriveste(self[n], *self._fonturi[n])

	def _cheie(self):
		curent = self["lista"].getCurrent()
		return curent[1] if curent else None

	# ---- keys ----
	def _mutat(self):
		self._module = self._stareModule()
		self._rezultat = []
		self["preview"].setText(self._textPreview())
		self["stare"].setText(self._mesajModule() or self._ajutor())
		self._taste()
		self._potrivesteTextele()

	def sus(self):
		self["lista"].selectPrevious()
		self._mutat()

	def jos(self):
		self["lista"].selectNext()
		self._mutat()

	def _schimba(self, pas):
		cheie = self._cheie()
		self._rezultat = []
		if cheie == "mediu" and self.medii:
			ids = [m["id"] for m in self.medii]
			i = ids.index(self.id_mediu) if self.id_mediu in ids else -1
			self.id_mediu = ids[(i + pas) % len(ids)]
		elif cheie == "automat":
			ok, mesaj = C.seteaza_automat("oprita" if self.cfg.automat.value == "zilnic" else "zilnic")
			self._arata(mesaj)
			return
		elif cheie == "pastrate":
			n = (int(self.cfg.pastrate.value) - 1 + pas) % C.PASTRATE_MAXIM + 1
			ok, mesaj = C.seteaza_automat(pastrate=n)
			self._arata(mesaj)
			return
		self._arata()

	def stanga(self):
		self._schimba(-1)

	def dreapta(self):
		self._schimba(1)

	def ok(self):
		cheie = self._cheie()
		if cheie == "fa":
			self.faCopia()
		elif cheie == "spatiu":
			self._arata(C.porneste_mutarea()[1])
		elif cheie == "mediu":
			if len(self.medii) > 1:
				from Screens.ScanerCablu import AlegereDinLista
				randuri = [(m["nume"], m["id"]) for m in self.medii]
				poz = [i for i, r in enumerate(randuri) if r[1] == self.id_mediu]
				self.session.openWithCallback(self._dupaMediu, AlegereDinLista, title=_("Locul copiei"), list=randuri,
					selection=poz[0] if poz else 0)
			elif not self.medii:
				self.cautaDinNou()
		elif cheie in ("automat", "pastrate"):
			self._schimba(1)
		elif cheie and cheie.startswith("copie:"):
			# R10 ("keep it simple" analysis, 09.11.2026): OK on a backup directly requests restoration, with a single Yes
			# (previously a Restore / Delete list, then the question); deletion remains on BLUE, with its own question.
			self.puneLaLoc()
		elif cheie == "anuleaza":
			C.anuleaza_cererea()
			self._arata(_("Copia nu se mai pune la loc."))
		elif cheie == "module":
			self.puneModulul()
		elif cheie == "cauta":
			self.cautaDinNou()

	def _dupaMediu(self, rand=None):
		if rand and rand[1] is not None:
			self.id_mediu = rand[1]
		self._arata()

	def verde(self):
		if self._cheie() == "module":
			self.puneModulul()
		else:
			self.faCopia()

	def puneModulul(self):
		from Plugins.Extensions.HdsWebControl.copie_setari_web import module
		self._rezultat = []
		st = self._stareModule()
		if not st["module"] and not st["module_lucreaza"]:
			self._arata()
			return
		rez = module({}, C)
		self._arata(rez["message"])
		self._ceas.start(300, False)

	def faCopia(self):
		m = self.mediu()
		if m is None or not os.path.isdir(m.get("punct") or ""):
			# R10: a stick inserted after opening the screen (or removed) no longer asks for "Search again": the location list is
			# refreshed here, from /proc/mounts (without reading backups from disks), and the backup goes to the default location.
			self.medii = C.medii()
			if C.mediu_dupa_id(self.id_mediu, self.medii) is None:
				implicit = C.mediu_implicit(self.medii)
				self.id_mediu = implicit["id"] if implicit else None
			m = self.mediu()
		if m is None:
			self._arata(_("Bagă un stick sau un disc și apasă din nou „Fă copia”."))
			return
		self._rezultat = []
		pornit, mesaj = C.porneste_copia(m["id"])
		self._asteapta_copia = pornit
		self._arata(mesaj)
		if pornit:
			self._ceas.start(300, False)

	def puneLaLoc(self):
		c = self.copie()
		if c is None:
			return
		self.session.openWithCallback(lambda da: self._dupaIntrebarePunere(da, c), MessageBox,
			C.text_intrebare_punere(c), MessageBox.TYPE_YESNO, default=False)

	def _dupaIntrebarePunere(self, da, c):
		if not da:
			return
		self.session.openWithCallback(lambda acord: self._puneCuIptv(acord, c), MessageBox,
			_("Pui la loc și conturile și listele IPTV din copie?"), MessageBox.TYPE_YESNO, default=False)

	def _puneCuIptv(self, acord, c):
		if acord is None:
			return
		ok, mesaj = C.cere_punerea(c["id"], self.copii, cu_iptv=acord is True)
		if not ok:
			self._arata(mesaj)
			return
		from Screens.Standby import TryQuitMainloop
		self.session.open(TryQuitMainloop, 3)

	def sterge(self):
		c = self.copie()
		if c is None:
			return
		self.session.openWithCallback(lambda da: self._dupaIntrebareStergere(da, c), MessageBox,
			C.text_intrebare_stergere(c), MessageBox.TYPE_YESNO, default=False)

	def _dupaIntrebareStergere(self, da, c):
		if not da:
			return
		ok, mesaj = C.sterge_copia(c["id"], self.copii)
		self._rezultat = [mesaj]
		self.cautaDinNou()

	def _laInchidere(self):
		self._inchis = True
		self._ceas.stop()
		if self._semnal_medii is not None and self._mediiSchimbate in self._semnal_medii:
			self._semnal_medii.remove(self._mediiSchimbate)


def main(session, **kwargs):
	session.open(HdsCopieSetariScreen)
