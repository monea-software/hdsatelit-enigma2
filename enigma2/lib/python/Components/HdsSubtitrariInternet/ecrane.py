# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# ecrane.py: screens for downloading subtitles from the internet for the currently playing movie. Since 0.3.2, they are part of the
# image (enigma2-hdsatelit package, Components/HdsSubtitrariInternet), no longer a separate plugin (what can be
# put directly into the image does not stay in the plugin list); previously they were the HdsSubtitleDownloader plugin.
# Without plugin descriptors:
# - settings, "Download subtitles", are opened from the audio menu ("Audio & Sound Tracks"), next to other subtitle
#   entries (data/menu.xml, entryID hds_descarcare_subtitrari, always in the image; Screens/HdsDescarcareSubtitrari.py
#   names the screen);
# - search, "Search for subtitles on the internet", is a row on the SUB key screen (Screens/AudioSelection.py, only
#   on the subtitle page and only for a movie from a file), which calls cautaPeInternet() below;
# - in web: /download-subtitles (HdsWebControl/descarcare_subtitrari_web.py).
#
# Sources: only services with official API and permission for applications, each a module in sources/ that can be removed
# quickly: OpenSubtitles.com (HD Satelit application key and each user's account), subs.ro and SubDL (each user's API key).
# The subtitle is searched at the user's request, for their file, and saved next to the movie; it does not pass through
# HD Satelit servers and is not kept anywhere else. Reading it is done by the image (Components/HdsSubtitrariFilm.py).
#
# Screens (only arrows and OK):
# - "Search for subtitles on the internet" (row on the SUB key screen, only for a movie from a file): rows
#   "Search again", "Searched text" (OK = keyboard), "Languages" (left/right), "Accounts" (OK = settings), then
#   results on two lines; OK on a result downloads it, puts it next to the movie, and starts it;
# - "Download subtitles" (menu, see above): accounts and keys (OK = keyboard; secret values are not shown, only
#   "written" is seen), "Verify sources", "Delete OpenSubtitles account", texts about rules.
# Accounts are kept encrypted in conturi.py; search and download in lucru.py (the same for the web page).

import threading

from Components.ActionMap import ActionMap
from Components.ConfigList import ConfigListScreen
from Components.config import ConfigElement, getConfigListEntry, KEY_LEFT, KEY_RIGHT, KEY_OK
from Components.Label import Label
from Components.Sources.List import List
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen

from . import lucru as LU
from . import limbi as LB
from .conturi import Conturi
from .surse import EroareSursa, module

def N_(text):
	"""Marker for xgettext (po/Makefile.am: --keyword=N_): texts in tables are translated only at display time, with _t()."""
	return text


NUME_PLUGIN = N_("Descărcare subtitrări")


def _t(text):
	return _(text)


# ------------------------------------------------------------------ settings (accounts and keys)

class _Camp(ConfigElement):
	"""A setting row that shows a text (the value is not shown when it is secret); OK changes it (screen)."""

	def __init__(self, cheie, secret, text):
		ConfigElement.__init__(self)
		self.cheie = cheie
		self.secret = secret
		self._value = text
		self.default = text
		self.save_disabled = True

	def handleKey(self, key):
		pass

	def getText(self):
		return self._value

	def getMulti(self, selected):
		return ("text", self._value)


# (key from accounts, label, secret)
CAMPURI = (
	("os_utilizator", N_("OpenSubtitles: nume de utilizator"), False),
	("os_parola", N_("OpenSubtitles: parola"), True),
	("os_cheie_aplicatie", N_("OpenSubtitles: cheia aplicației"), True),
	("subsro_cheie", N_("subs.ro: cheia API"), True),
	("subdl_cheie", N_("SubDL: cheia API"), True),
)
# keys that, once written, can also be deleted from the TV ("Delete key" option); the account password goes away with "Delete OpenSubtitles
# account"
CHEI_STERSE_DE_PE_TV = ("os_cheie_aplicatie", "subsro_cheie", "subdl_cheie")

DESCRIERI = {
	"telefon": N_("Scan the QR code to enter and save your account details from your phone."),
	"os_utilizator": N_("Numele de utilizator al contului tău OpenSubtitles.com (nu adresa de e-mail). Un cont gratuit dă 20 de descărcări pe zi."),
	"os_parola": N_("Folosește pentru OpenSubtitles o parolă pe care nu o mai folosești în altă parte. Parola stă criptată pe receptor și se vede după salvare."),
	"os_cheie_aplicatie": N_("Create an API key in your OpenSubtitles.com profile under API Consumers (https://www.opensubtitles.com/en/consumers). Enter it here if the image does not supply an application key."),
	"subsro_cheie": N_("Cheia API din profilul tău de pe subs.ro. Fiecare cheie are o cotă de cereri pe zi."),
	"subdl_cheie": N_("Cheia API din panoul contului tău SubDL. Parola contului SubDL nu se cere."),
	"automat": N_("Da: când pornește un film din fișier sau din lista IPTV, fără subtitrare în limba ta, receptorul o caută pe internet și o pune singur, dar numai dacă potrivirea e sigură. Nu: subtitrarea se caută numai la tasta SUB."),
	"verifica": N_("Încearcă fiecare sursă cu datele scrise și spune dacă merge și câte descărcări mai sunt azi."),
	"sterge": N_("Șterge numele, parola și autentificarea OpenSubtitles de pe receptor."),
}

NOTA = N_("Subtitrările se caută la cererea ta, pentru fișierul tău, și se salvează lângă film; nu "
	"trec prin serverele HD Satelit. Răspunzi de ce descarci. Pe contul gratuit, OpenSubtitles poate pune o reclamă "
	"a lor la începutul sau la sfârșitul subtitrării. Subtitrări de la OpenSubtitles.com, subs.ro și SubDL.")


class HdsDescarcareSetari(Screen, ConfigListScreen):
	"""Source accounts and keys; OK on a row opens the on-screen keyboard."""

	skin = """
	<screen name="HdsDescarcareSetari" position="center,center" size="1240,900" title="Descărcare subtitrări">
		<widget name="config" position="30,20" size="1180,378" itemHeight="54" scrollbarMode="showOnDemand" />
		<widget name="description" position="30,410" size="1180,176" font="Regular;28" />
		<widget name="footnote" position="30,600" size="1180,220" font="Regular;24" />
		<widget name="key_red" position="30,840" size="300,50" backgroundColor="#009f1313" font="Regular;28" halign="center" valign="center" />
	</screen>"""

	def __init__(self, session):
		Screen.__init__(self, session)
		self.setTitle(_t(NUME_PLUGIN))
		self.conturi = Conturi()
		self["description"] = Label("")
		self["footnote"] = Label(_t("Changes are saved immediately after you confirm each entry.") + "\n" + _t(NOTA))
		self["key_red"] = Label(_t("Închide"))
		ConfigListScreen.__init__(self, [], session=session)
		self["actiuni"] = ActionMap(["SetupActions", "ColorActions"], {
			"ok": self.ok,
			"cancel": self.close,
			"red": self.close,
		}, -2)
		self._verificare = None
		self._rezultatVerificare = None
		self._ceas = None
		self.onClose.append(self._opresteCeasul)
		self["config"].onSelectionChanged.append(self._descriere)
		self._faLista()

	def _opresteCeasul(self):
		if self._ceas is not None:
			self._ceas.stop()

	def _faLista(self):
		stare = self.conturi.stare()
		lista = [getConfigListEntry(_t("Set up from your phone (OK: QR code)"), _Camp("telefon", False, ""))]
		for cheie, eticheta, secret in CAMPURI:
			if secret:
				scrisa = stare.get(cheie) or (cheie == "os_cheie_aplicatie" and stare.get("os_cheie_aplicatie_imagine"))
				text = (stare.get("valori") or {}).get(cheie, "") or _t("nescrisă")
			else:
				text = stare.get("os_utilizator_text") or _t("nescris")
			lista.append(getConfigListEntry(_t(eticheta), _Camp(cheie, secret, text)))
		from . import automat as AU
		lista.append(getConfigListEntry(_t(AU.TEXT_OPTIUNE), _Camp("automat", False, _t("Da") if AU.pornit() else _t("Nu"))))
		lista.append(getConfigListEntry(_t("Verifică sursele"), _Camp("verifica", False, "")))
		lista.append(getConfigListEntry(_t("Remove the OpenSubtitles account from this receiver"), _Camp("sterge", False, "")))
		index = self["config"].getCurrentIndex() if self["config"].list else 0
		self["config"].list = lista
		self["config"].l.setList(lista)
		self["config"].setCurrentIndex(min(index, len(lista) - 1))
		self._descriere()

	def _descriere(self):
		c = self["config"].getCurrent()
		if c is not None:
			self["description"].setText(_t(DESCRIERI.get(c[1].cheie, "")))

	def ok(self):
		c = self["config"].getCurrent()
		if c is None:
			return
		cheie = c[1].cheie
		if cheie == "telefon":
			from Screens.HdsWebTelefon import HdsWebTelefon
			self.session.open(HdsWebTelefon, "/descarcare-subtitrari")
		elif cheie == "automat":
			from . import automat as AU
			if not AU.seteaza(not AU.pornit()):
				self.session.open(MessageBox, _t("Datele nu s-au putut scrie pe receptor."), MessageBox.TYPE_ERROR, timeout=8)
			self._faLista()
		elif cheie == "verifica":
			self._verifica()
		elif cheie == "sterge":
			self.session.openWithCallback(self._stergeConfirmat, MessageBox,
				_t("Ștergi contul OpenSubtitles de pe receptor?"), MessageBox.TYPE_YESNO, default=False)
		elif cheie in CHEI_STERSE_DE_PE_TV and self.conturi.stare().get(cheie):
			# a written key: write another or delete it (like for translation keys); same in web, with "Delete"
			from Screens.ChoiceBox import ChoiceBox
			self.session.openWithCallback(lambda alegere: self._alegereCheie(cheie, c[0], alegere), ChoiceBox,
				title=c[0], list=[(_t("Scrie cheia nouă"), "scrie"), (_t("Șterge cheia"), "sterge")])
		else:
			self._scrieCheia(cheie, c[0], c[1].secret)

	def _alegereCheie(self, cheie, titlu, alegere):
		if not alegere:
			return
		if alegere[1] == "sterge":
			self.session.openWithCallback(lambda da: self._stergeCheia(cheie, da), MessageBox,
				_t("Ștergi cheia acestui serviciu de pe receptor?"), MessageBox.TYPE_YESNO, default=False)
		else:
			self._scrieCheia(cheie, titlu, True)

	def _stergeCheia(self, cheie, da):
		if not da:
			return
		if cheie.startswith("os_"):
			self._iesireOpenSubtitles()		# like for writing and like in web (the old token no longer works)
		if not self.conturi.schimba(**{cheie: None}):
			self.session.open(MessageBox, _t("Datele nu s-au putut scrie pe receptor."), MessageBox.TYPE_ERROR, timeout=8)
		self._faLista()

	def _scrieCheia(self, cheie, titlu, secret):
		from Screens.VirtualKeyBoard import VirtualKeyBoard
		text = self.conturi.citeste().get(cheie, "")
		# hdsSecret: with assistance enabled, the first key of the password or key requires disabling it (in any language)
		self.session.openWithCallback(lambda valoare: self._scris(cheie, valoare), VirtualKeyBoard,
			title=titlu, text=text, hdsSecret=bool(secret))

	def _scris(self, cheie, valoare):
		if valoare is None:
			return
		valoare = valoare.strip()
		if not valoare:
			return
		if cheie.startswith("os_"):
			self._iesireOpenSubtitles()
		if not self.conturi.schimba(**{cheie: valoare}):
			self.session.open(MessageBox, _t("Datele nu s-au putut scrie pe receptor."), MessageBox.TYPE_ERROR, timeout=8)
		self._faLista()

	def _iesireOpenSubtitles(self):
		try:
			from .surse import opensubtitles
			date = self.conturi.citeste()
			fir = threading.Thread(target=opensubtitles.iesire, args=(date,), name="HdsSubtitrariInternet")
			fir.daemon = True
			fir.start()
		except Exception as e:
			print("[HdsSubtitrariInternet] iesirea din OpenSubtitles: %s" % e.__class__.__name__)

	def _stergeConfirmat(self, da):
		if not da:
			return
		self._iesireOpenSubtitles()
		self.conturi.schimba(os_utilizator=None, os_parola=None)
		self._faLista()

	def _verifica(self):
		if self._verificare is not None:
			return
		self["description"].setText(_t("Se verifică sursele..."))

		def lucreaza():
			# reading accounts (file, HMAC) and requests, all on the thread
			self._rezultatVerificare = "\n".join(LU.verificaSurse(self.conturi.citeste(), module()))
		self._rezultatVerificare = None
		self._verificare = threading.Thread(target=lucreaza)
		self._verificare.daemon = True
		self._verificare.start()
		from enigma import eTimer
		self._ceas = eTimer()
		self._ceas.callback.append(self._bateVerificare)
		self._ceas.start(300, False)

	def _bateVerificare(self):
		if self._rezultatVerificare is None:
			return
		self._ceas.stop()
		self._verificare = None
		self["description"].setText(self._rezultatVerificare)


# ------------------------------------------------------------------ search and download

# language choices (left / right on the "Languages" row): receiver preferences, then a few others
def _alegeriLimbi():
	implicite = LB.implicite()
	alegeri = [implicite]
	for c in (["ron"], ["eng"], ["ron", "eng"], ["fra"], ["deu"], ["ita"], ["spa"], ["hun"]):
		if c != implicite and c not in alegeri:
			alegeri.append(c)
	return alegeri


class HdsDescarcareCautare(Screen):
	"""Search for the currently playing movie and results; OK on a result downloads and starts it."""

	skin = """
	<screen name="HdsDescarcareCautare" position="center,center" size="1240,900" title="Caută subtitrări pe internet">
		<widget source="list" render="Listbox" position="30,20" size="1180,616" scrollbarMode="showOnDemand">
			<convert type="TemplatedMultiContent">{"template": [MultiContentEntryText(pos=(10, 4), size=(1130, 44), font=0, flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER, text=0), MultiContentEntryText(pos=(10, 48), size=(1130, 34), font=1, flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER, text=1)], "fonts": [gFont("Regular", 30), gFont("Regular", 24)], "itemHeight": 88}</convert>
		</widget>
		<widget name="description" position="30,650" size="1180,170" font="Regular;28" />
		<widget name="key_red" position="30,840" size="300,50" backgroundColor="#009f1313" font="Regular;28" halign="center" valign="center" />
		<widget name="key_yellow" position="350,840" size="300,50" backgroundColor="#00a08020" font="Regular;28" halign="center" valign="center" />
	</screen>"""

	RAND_CAUTA, RAND_TEXT, RAND_LIMBI, RAND_CONTURI = range(4)
	PRIMUL_REZULTAT = 4
	MAX_NUME = 56

	def __init__(self, session, cale_film):
		Screen.__init__(self, session)
		self.setTitle(_t("Caută subtitrări pe internet"))
		self.cale = cale_film
		self.lucrare = LU.lucrare()
		self.alegeriLimbi = _alegeriLimbi()
		self.limbi = 0
		self.text = None
		self["list"] = List([])
		self["description"] = Label("")
		self["key_red"] = Label(_t("Închide"))
		self["key_yellow"] = Label(_t("Conturi"))
		self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions"], {
			"ok": self.ok,
			"cancel": self.close,
			"red": self.close,
			"yellow": self.conturi,
			"left": lambda: self.stangaDreapta(-1),
			"right": lambda: self.stangaDreapta(1),
			"up": lambda: self["list"].selectPrevious(),
			"down": lambda: self["list"].selectNext(),
		}, -2)
		from enigma import eTimer
		self._ceas = eTimer()
		self._ceas.callback.append(self._bate)
		self._ultima = None
		self.onLayoutFinish.append(self._porneste)
		self.onClose.append(self._ceas.stop)

	def _porneste(self):
		self.cauta()
		self._ceas.start(300, False)

	def cauta(self):
		if not self.lucrare.cauta(self.cale, self.text, self.alegeriLimbi[self.limbi]):
			self["description"].setText(_t("O căutare sau o descărcare merge deja; așteaptă să se termine."))
		self._reface()

	def _textLimbi(self):
		return ", ".join(LB.nume(c) for c in self.alegeriLimbi[self.limbi])

	def _reface(self):
		s = self.lucrare.stare()
		info = s.get("film") or {}
		# each row on two lines: top is what it is, bottom is details (for results: source and flags, so they are always visible)
		randuri = [
			(_t("Caută din nou"), ""),
			(_t("Textul căutat: %s") % (self.text or info.get("titlu") or ""), ""),
			(_t("Limbile: %s") % self._textLimbi(), ""),
			(_t("Conturi"), ", ".join(m.NUME for m in self.lucrare.surse())),
		]
		for r in s["rezultate"]:
			semne = [r["sursa"]]
			if r["potrivire"]:
				semne.append(_t("potrivită cu fișierul"))
			if r["surzi"]:
				semne.append(_t("pentru surzi"))
			if r.get("descarcari"):
				semne.append(_t("%s descărcări") % r["descarcari"])
			randuri.append(("%s  %s" % (r["limba_text"], r["nume"][:self.MAX_NUME]), ", ".join(semne)))
		index = self["list"].getIndex() if self["list"].list else 0
		self["list"].setList(randuri)
		self["list"].setIndex(max(0, min(index or 0, len(randuri) - 1)))
		self["description"].setText(s["mesaj"])
		self._ultima = (s["faza"], len(s["rezultate"]), s["mesaj"])

	def _bate(self):
		s = self.lucrare.stare()
		if s["salvat"] and not s["aplicat"]:
			if self.lucrare.aplica(self.session):
				self._reface()
				self.session.open(MessageBox, self.lucrare.stare()["mesaj"], MessageBox.TYPE_INFO, timeout=6)
				self.close()
				return
		if (s["faza"], len(s["rezultate"]), s["mesaj"]) != self._ultima:
			self._reface()

	def stangaDreapta(self, directie):
		i = self["list"].getIndex() or 0
		if i == self.RAND_LIMBI:
			self.limbi = (self.limbi + directie) % len(self.alegeriLimbi)
			self._reface()
		else:
			# one page (7 rows) up or down
			self["list"].setIndex(max(0, min(i + 7 * directie, self["list"].count() - 1)))

	def ok(self):
		i = self["list"].getIndex() or 0
		if i == self.RAND_CAUTA:
			self.cauta()
		elif i == self.RAND_TEXT:
			from Screens.VirtualKeyBoard import VirtualKeyBoard
			info = self.lucrare.stare().get("film") or {}
			self.session.openWithCallback(self._textScris, VirtualKeyBoard, title=_t("Textul căutat"),
				text=self.text or info.get("titlu") or "")
		elif i == self.RAND_LIMBI:
			self.stangaDreapta(1)
		elif i == self.RAND_CONTURI:
			self.conturi()
		elif i >= self.PRIMUL_REZULTAT:
			if not self.lucrare.descarca(i - self.PRIMUL_REZULTAT):
				self["description"].setText(_t("O căutare sau o descărcare merge deja; așteaptă să se termine."))
			self._reface()

	def _textScris(self, text):
		if text and text.strip():
			self.text = text.strip()
			self.cauta()

	def conturi(self):
		self.session.open(HdsDescarcareSetari)


# ------------------------------------------------------------------ on a TV channel or a .ts recording (tv.py)

class RandTv(ConfigElement):
	"""A adjustment row (matching bar and SUB key): text from `text()`; left, right, and OK call the given functions
	(None = key does nothing)."""

	def __init__(self, text, stanga=None, dreapta=None, ok=None):
		ConfigElement.__init__(self)
		self._text = text
		self._fapte = {KEY_LEFT: stanga, KEY_RIGHT: dreapta, KEY_OK: ok}
		self._value = u""
		self.default = u""
		self.save_disabled = True

	def handleKey(self, key):
		fapta = self._fapte.get(key)
		if fapta is not None:
			fapta()

	def getText(self):
		try:
			return self._text() or u""
		except Exception:
			return u""

	def getMulti(self, selected):
		return ("text", self.getText())


def _scurt(text):
	"""Subtitle line on one row (without <i>, rows joined with " / "), entire: when it does not fit, it scrolls (lib/gui/elabel.h)."""
	return u" / ".join(r.replace(u"<i>", u"").replace(u"</i>", u"").strip() for r in (text or u"").split(u"\n") if r.strip())


class HdsPotrivireSubtitrare(Screen, ConfigListScreen):
	""""Subtitle matching" bar, above the image (top; subtitle remains visible): previous / next line
	(left / right: chosen line starts now), +/- 0.5s, Advertisement (and YELLOW key), speed, Movie starts
	now, stop. Bottom: next line, so the user knows which one they are waiting for. Same layout as subtitle quick
	settings (QuickSubtitlesConfigMenu from skin), so no new screen in the skin."""

	skin = """
	<screen name="HdsPotrivireSubtitrare" position="72,40" size="1000,520" title="Potrivirea subtitrării" flags="wfNoBorder" backgroundColor="#20101318">
		<widget source="Title" render="Label" position="32,14" size="936,56" font="Regular;36" transparent="1" valign="center" noWrap="1" />
		<widget name="config" position="32,80" size="936,360" itemHeight="60" font="Regular;32" secondfont="Regular;16" scrollbarMode="showOnDemand" transparent="1" />
		<widget name="videofps" position="32,452" size="600,48" font="Regular;28" transparent="1" valign="center" noWrap="1" />
		<widget name="key_red" position="640,452" size="328,48" font="Regular;28" transparent="1" halign="right" valign="center" noWrap="1" />
	</screen>"""

	def __init__(self, session):
		Screen.__init__(self, session)
		self.skinName = ["HdsPotrivireSubtitrare", "QuickSubtitlesConfigMenu"]
		self.setTitle(_t("Potrivirea subtitrării"))
		from . import tv as TV
		self.TV = TV
		self["videofps"] = Label("")
		self["key_red"] = Label(_t("GALBEN: reclamă"))
		randuri = [
			getConfigListEntry(_t("Replica: < dinainte, următoarea >"), RandTv(self._replica,
				lambda: self._fa(TV.salt(session, -1)), lambda: self._fa(TV.salt(session, 1)), lambda: self._fa(TV.salt(session, 1)))),
			getConfigListEntry(_t("Potrivire fină: < -0,5 s, +0,5 s >"), RandTv(self._pozitie,
				lambda: self._fa(TV.muta(session, -TV.PAS_MS)), lambda: self._fa(TV.muta(session, TV.PAS_MS)))),
			getConfigListEntry(_t("Reclamă"), RandTv(self._reclama, self.reclama, self.reclama, self.reclama)),
			getConfigListEntry(_t("Viteza"), RandTv(self._viteza, lambda: self._viteza_pas(-1), lambda: self._viteza_pas(1),
				lambda: self._viteza_pas(1))),
			getConfigListEntry(_t("Acum începe filmul"), RandTv(lambda: u"OK", None, None, lambda: self._fa(TV.acumIncepe(session)))),
			getConfigListEntry(_t("Oprește subtitrarea"), RandTv(lambda: u"OK", None, None, self.opreste)),
		]
		ConfigListScreen.__init__(self, randuri, session=session)
		self["actiuni"] = ActionMap(["SetupActions", "ColorActions"], {
			"cancel": self.close,
			"red": self.close,
			"yellow": self.reclama,
		}, -2)
		from enigma import eTimer
		self._st = {}
		self._ceas = eTimer()
		self._ceas.callback.append(self._bate)
		self.onLayoutFinish.append(self._porneste)
		self.onClose.append(self._ceas.stop)

	def _porneste(self):
		# once per second: position is written in seconds, and redrawing the bar is costly (measured in emulator)
		self._bate()
		self._ceas.start(1000, False)

	def _bate(self):
		self._st = self.TV.stare(self.session)
		if not self._st.get("tv") or not self._st.get("subtitrare"):
			self["videofps"].setText(_t("Acum nu merge o subtitrare de pe internet."))
		else:
			urm = _scurt(self._st.get("urmatoarea"))
			self["videofps"].setText((_t("Următoarea: %s") % urm) if urm else u"")
		try:
			self["config"].l.invalidate()
		except Exception:
			pass

	def _fa(self, reusit):
		self._bate()

	def _replica(self):
		return _scurt(self._st.get("replica")) or u"-"

	def _pozitie(self):
		return self._st.get("pozitie_text") or u""

	def _reclama(self):
		return _t("ceasul stă") if self._st.get("reclama") else _t("ceasul merge")

	def _viteza(self):
		return self._st.get("viteza_text") or u""

	def _viteza_pas(self, directie):
		cod = self._st.get("viteza_cod") or "auto"
		v = self.TV.VITEZE
		i = (v.index(cod) + directie) % len(v) if cod in v else 0
		self._fa(self.TV.alegeViteza(self.session, v[i]))

	def reclama(self):
		self._fa(self.TV.reclama(self.session))

	def opreste(self):
		self.TV.opreste(self.session)
		self.close()


class HdsDescarcareCautareTv(HdsDescarcareCautare):
	"""Search on a TV channel or a recording: movie from EPG (identified in Wikidata; OK on the first row = choice
	between multiple movies or manually written title), then subtitles already on the receiver and those found at sources.
	OK on a subtitle puts it on the channel; the screen closes and the matching bar opens. Same layout as
	HdsDescarcareCautare."""

	RAND_FILM, RAND_CAUTA, RAND_TEXT, RAND_LIMBI, RAND_CONTURI = range(5)
	PRIMUL_REZULTAT = 5

	def __init__(self, session, film):
		self.film = film
		self._locale = []
		self._cautat = False
		self._incarc = False
		HdsDescarcareCautare.__init__(self, session, film.caleSalvare())
		self.skinName = ["HdsDescarcareCautareTv", "HdsDescarcareCautare"]
		from . import tv as TV
		self.TV = TV

	def _porneste(self):
		st = self.film.stareIdentificare()
		if st["stare"] == "nepornita":
			self.TV.identificaPeFir(self.film)
		elif st["stare"] == "sigur" or st["ales"]:
			self.cauta()
		self._reface()
		self._ceas.start(300, False)

	def cauta(self):
		self._cautat = True
		if not self.lucrare.cauta(self.film.caleSalvare(), self.text, self.alegeriLimbi[self.limbi], film=self.film.pentruCautare()):
			self["description"].setText(_t("O căutare sau o descărcare merge deja; așteaptă să se termine."))
		self._reface()

	def _randFilm(self, st):
		info = self.film.info
		a = st.get("ales")
		if a:
			sus = u"%s (%s)" % (a.get("original") or a.get("titlu"), a.get("an") or info.get("an") or u"?")
			jos = u", ".join(x for x in (a.get("titlu") if a.get("titlu") != a.get("original") else u"",
				(_t("regia %s") % a["regizor"]) if a.get("regizor") else u"", u"IMDb %s" % a.get("imdb")) if x)
			return (_t("Filmul: %s") % sus, jos)
		titlu = st.get("text_om") or info.get("titlu") or self.film.eveniment.get("titlu") or u"?"
		sus = _t("Filmul: %s") % (u"%s (%s)" % (titlu, info["an"]) if info.get("an") else titlu)
		if st["stare"] == "cauta":
			return (sus, _t("Se caută filmul în Wikidata..."))
		if st["stare"] == "mai_multe":
			return (sus, _t("Mai multe filme: OK alege filmul."))
		return (sus, st.get("mesaj") or _t("OK: scrie titlul."))

	def _reface(self):
		if not hasattr(self, "film"):
			return HdsDescarcareCautare._reface(self)
		s = self.lucrare.stare()
		st = self.film.stareIdentificare()
		with self.film.lacat:
			self._locale = [dict(x) for x in self.film.locale]
		randuri = [
			self._randFilm(st),
			(_t("Caută din nou"), u""),
			(_t("Textul căutat: %s") % (self.text or self.film.pentruCautare().get("titlu") or u""), u""),
			(_t("Limbile: %s") % self._textLimbi(), u""),
			(_t("Conturi"), u", ".join(m.NUME for m in self.lucrare.surse())),
		]
		for x in self._locale:
			randuri.append((_t("Pe receptor: %s") % x["nume"][:self.MAX_NUME], _t("deja descărcată, fără cotă")))
		if self._cautat and s.get("film", {}) and (s.get("film") or {}).get("tv"):
			for r in s["rezultate"]:
				semne = [r["sursa"]]
				if r.get("fps"):
					semne.append(_t("%s cadre/s") % (u"%g" % r["fps"]).replace(u".", u","))
				if r.get("automata"):
					semne.append(_t("tradusă automat"))
				if r["surzi"]:
					semne.append(_t("pentru surzi"))
				if r.get("descarcari"):
					semne.append(_t("%s descărcări") % r["descarcari"])
				randuri.append(("%s  %s" % (r["limba_text"], r["nume"][:self.MAX_NUME]), ", ".join(semne)))
		index = self["list"].getIndex() if self["list"].list else 0
		self["list"].setList(randuri)
		self["list"].setIndex(max(0, min(index or 0, len(randuri) - 1)))
		mesaj = self.film.mesaj if self._incarc else (s["mesaj"] if self._cautat else st.get("mesaj") or u"")
		self["description"].setText(mesaj or u"")
		self._ultima = (s["faza"], len(s["rezultate"]), s["mesaj"], st["stare"], bool(st.get("ales")), len(self._locale),
			self.film.mesaj)

	def _bate(self):
		s = self.lucrare.stare()
		st = self.film.stareIdentificare()
		if not self._cautat and (st["stare"] == "sigur" or st.get("ales")) and not st.get("lucreaza"):
			self.cauta()
			return
		if s["salvat"] and not s["aplicat"] and (s.get("film") or {}).get("tv"):
			if self.lucrare.aplica(self.session):
				self._incarc = True
		if self._incarc and self.film.subtitrare is not None:
			self.close(True)
			return
		with self.film.lacat:
			n_locale = len(self.film.locale)
		if (s["faza"], len(s["rezultate"]), s["mesaj"], st["stare"], bool(st.get("ales")), n_locale,
				self.film.mesaj) != self._ultima:
			self._reface()

	def ok(self):
		i = self["list"].getIndex() or 0
		if i == self.RAND_FILM:
			st = self.film.stareIdentificare()
			if len(st["candidati"]) > 1:
				from Screens.ChoiceBox import ChoiceBox
				lista = [(u"%s (%s)%s" % (c.get("original") or c.get("titlu"), c.get("an") or u"?",
					(u", " + c["regizor"]) if c.get("regizor") else u""), k) for k, c in enumerate(st["candidati"])]
				self.session.openWithCallback(self._candidatAles, ChoiceBox, title=_t("Care film este?"), list=lista)
			else:
				self._scrieTitlu()
		elif i == self.RAND_TEXT:
			self._scrieTitlu()
		elif i >= self.PRIMUL_REZULTAT + len(self._locale):
			if not self.lucrare.descarca(i - self.PRIMUL_REZULTAT - len(self._locale)):
				self["description"].setText(_t("O căutare sau o descărcare merge deja; așteaptă să se termine."))
			self._reface()
		elif i >= self.PRIMUL_REZULTAT:
			x = self._locale[i - self.PRIMUL_REZULTAT]
			reusit, mesaj = self.TV.incarca(self.session, x["cale"], None)
			self._incarc = reusit
			self["description"].setText(mesaj)
		else:
			HdsDescarcareCautare.ok(self)

	def _candidatAles(self, ales):
		if ales is None:
			return
		if self.TV.alegeCandidat(self.film, ales[1]):
			self.cauta()

	def _scrieTitlu(self):
		from Screens.VirtualKeyBoard import VirtualKeyBoard
		self.session.openWithCallback(self._titluScris, VirtualKeyBoard, title=_t("Titlul filmului (original, dacă îl știi)"),
			text=self.film.pentruCautare().get("titlu") or u"")

	def _titluScris(self, text):
		if text and text.strip():
			self.text = None
			self._cautat = False
			self.TV.scrieTitlu(self.film, text)
			self._reface()

	def _textScris(self, text):
		# "Searched text" on TV: the written title also enters identification (ID changes with the movie)
		self._titluScris(text)


_CEAS_BARA = [None]


def _baraPesteImagine(session):
	"""Matching bar over the image: the SUB key screen (under search or under the "Subtitle matching..." row)
	closes first, otherwise it would cover the image and subtitle; the bar opens after closing (a screen opens
	only over one that is running)."""
	d = session.current_dialog
	if d is not None and d.__class__.__name__ in ("AudioSelection", "SubtitleSelection"):
		d.close(0)
	from enigma import eTimer
	if _CEAS_BARA[0] is None:
		_CEAS_BARA[0] = eTimer()
		_CEAS_BARA[0].callback.append(lambda: session.open(HdsPotrivireSubtitrare))
	_CEAS_BARA[0].start(150, True)


def _deschideBara(session, rezultat=None):
	if rezultat:
		_baraPesteImagine(session)


def potrivire(session, **kwargs):
	""""Subtitle matching..." row from the SUB key (like a plugin: runPlugin)."""
	_baraPesteImagine(session)


# ------------------------------------------------------------------ Settings
# entries (HdsDescarcareSetari) open from menu (data/menu.xml, hds_descarcare_subtitrari). Search starts from
# "Search subtitles on internet" row of SUB key screen (Screens/AudioSelection.py, only on subtitle page:
# on a movie from file, on a TV channel with image and on a .ts recording), in TV bar and movie player. From
# 0.3.2 without plugin descriptor: row is put directly by AudioSelection, in the place where descriptor WHERE_AUDIOMENU
# was, with the same text.

def cautaPeInternet(session, **kwargs):
	"""Opens search for the currently playing movie (from file, or from channel / recording: tv.py); otherwise a message.
	kwargs: what else the bar provides (servicelist)."""
	cale = LU.filmulDeAcum()
	if cale:
		session.open(HdsDescarcareCautare, cale)
		return
	from . import tv as TV
	f = TV.filmulDeAcum(session)
	if f is None:
		session.open(MessageBox, _t("Căutarea subtitrărilor merge în timpul unui film din fișier, pe un canal TV sau la o "
			"înregistrare."), MessageBox.TYPE_INFO, timeout=8)
		return
	session.openWithCallback(lambda r=None: _deschideBara(session, r), HdsDescarcareCautareTv, f)
